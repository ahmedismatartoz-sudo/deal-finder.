"""29/11 (cliente, Sesto San Giovanni: "molti più cellulari di commercianti entro 20-50 km"): i CELLULARI dei saloni
scritti negli annunci che abbiamo GIÀ nel database (tabella listings), lavoro lungo una tantum, nessuna richiesta in rete.

Voce della coda del cron notturno (come raccolta_numeri): BREVO_IMPORT_LISTE=cell_annunci:<etichetta> (es.
cell_annunci:2911). Che cosa fa:
  1) scorre listings a blocchi di id (BLOCCO_ID id per query, chiave primaria: ogni query legge al massimo quelle righe,
     mai tutta la tabella in memoria), con statement_timeout prudente (TIMEOUT_QUERY) e una pausa tra i blocchi
     (PAUSA_S): il database è carico. Solo annunci di COMMERCIANTI (seller_type 'commerciante'; per AutoScout24 anche
     quelli senza tipo ma con l'id del venditore commerciante in commercianti_as24_annunci; mai 'privato'), Subito e
     AutoScout24, attivi o visti negli ultimi GIORNI giorni, nelle PROVINCE e nel raggio delle raccolte di contatti
     (raccolta60.RAGGIO_KM, 50 km da Milano; MI e MB tutte);
  2) cellulari italiani 3xx validi dal titolo e dalla descrizione (raccolta_numeri.telefoni: lead.TEL +
     lead_comuni.cell_validi, senza partite IVA). I "campi venditore" in listings NON ci sono: seller_info non è scritto
     da nessun collettore e raw si salva solo per Facebook; per AutoScout24 il venditore (id e ragione sociale) viene da
     commercianti_as24_annunci / commercianti_as24 (lì i cellulari non si salvano più dal 3/11). Un numero che compare
     su più di 3 saloni diversi (TEL_COMUNE) non è di un salone: fuori. Fuori sempre Loconte, Officine Mulino,
     Cosvalauto, Auto e Auto Varese, SR Auto, GT Automobili, Privacar, Vroom (raccolta_numeri._re_esclusi, sul nome del
     venditore e sul testo dell'annuncio), anche i loro numeri negli altri annunci;
  3) un salone = un venditore AutoScout24 (id) oppure, per Subito (l'id del negozio non è salvato), gli annunci che
     hanno un cellulare in comune; righe "CELL_ANN" in lead_consegne (/api/admin/lead.csv?tipo=CELL_ANN) con nome
     (solo AutoScout24), comune, prov, km, cellulare, altri_cellulari, cellulari_nuovi, annunci, fonte, link, nuovo
     (almeno un cellulare che non è in nessuna altra fonte: lead_tutti_dealer, commercianti_as24, lead_maps,
     lead_contatti, lead_consegne R60/R60T/RNUM/RACC_CELL). Le righe dell'etichetta si riscrivono in una transazione;
  4) nel log solo conteggi: "CELL_ANNUNCI {json}" (annunci letti, saloni, cellulari trovati, nuovi, per provincia).
Parametri nel codice (niente variabili d'ambiente nuove: Render è al limite).
"""
from __future__ import annotations

import json
import logging
import time
from collections import Counter, defaultdict

from .raccolta60 import comuni_zona, nel_raggio, slug

log = logging.getLogger("lead")

TIPO = "CELL_ANN"
PROVINCE = ("MI", "MB", "VA", "CO", "LC", "BG", "LO", "PV", "CR", "NO")
FONTI = ("subito", "autoscout24")
GIORNI = 90                     # attivi o visti negli ultimi 90 giorni
BLOCCO_ID = 2500                # id per query (8/12: era 5000, 11 blocchi su 303 andavano in timeout il 7/12)
PAUSA_S = 0.3                   # pausa tra due blocchi
TIMEOUT_QUERY = "25s"           # statement_timeout di ogni query (SET LOCAL; 8/12: era 15s)
TEL_COMUNE = 4                  # un numero su 4 o più saloni diversi (cioè più di 3) non è di un salone
TEMPO_MAX_MIN = 50              # oltre: il lavoro si ferma senza consegnare (si riprova, al massimo 3 volte)
DESCR_MAX = 6000                # caratteri della descrizione letti per annuncio
TIPI_NOTI = ("R60", "R60T", "RNUM", "RACC_CELL")


# --- funzioni pure -------------------------------------------------------------------------------------------------
def cellulari(*testi) -> list[str]:
    """Cellulari 3xx validi (10 cifre) dai testi, senza partite IVA e codici. Funzione pura."""
    from .raccolta_numeri import telefoni
    return telefoni("\n".join(str(t or "") for t in testi))[0]


_RE_ESCL: dict = {}


def escluso(*testi) -> bool:
    """Nome del venditore o testo dell'annuncio di un commerciante escluso sempre. Funzione pura."""
    if "re" not in _RE_ESCL:
        from .raccolta_numeri import _re_esclusi
        _RE_ESCL["re"] = _re_esclusi()
    return any(_RE_ESCL["re"].search(str(t or "").lower()) for t in testi if t)


def cell_da_testo(t: str) -> set[str]:
    """Cellulari normalizzati (10 cifre, senza +39) da un testo qualsiasi (righe JSON delle altre raccolte)."""
    from .lead import TEL, _cellulari
    return {c for c in _cellulari(TEL.findall(str(t or ""))) if len(c) == 10}


class Raccolta:
    """Accumula gli annunci letti (solo quelli con un cellulare restano in memoria) e li unisce in saloni."""

    def __init__(self, zona: dict | None = None):
        self.zona = zona if zona is not None else comuni_zona()
        self.st = Counter()
        self.prov = defaultdict(Counter)
        self.pezzi: list[dict] = []
        self.saloni_per_num: dict = defaultdict(set)
        self.num_esclusi: set = set()
        self.sid_esclusi: set = set()

    def aggiungi(self, r: dict, sid: str | None = None, nome: str | None = None) -> None:
        """Un annuncio (dict con source, source_id, url, title, descr, city, province, seller_type)."""
        if (r.get("seller_type") or "") == "privato":
            self.st["privati_scartati"] += 1               # non dovrebbe arrivare (filtro nella query): mai privati
            return
        if r.get("seller_type") != "commerciante" and not sid:
            self.st["senza_venditore_commerciante"] += 1
            return
        z = nel_raggio(r.get("city"), r.get("province"), self.zona)
        if not z:
            self.st["fuori_raggio"] += 1
            return
        pv = z[1] or (r.get("province") or "").upper()
        self.st["annunci_letti"] += 1
        self.prov[pv]["annunci"] += 1
        if (r.get("descr") or "").strip():
            self.st[f"con_testo_{r.get('source')}"] += 1
        cell = cellulari(r.get("title"), r.get("descr"))
        if escluso(nome, r.get("title"), r.get("descr")):
            self.st["annunci_esclusi"] += 1
            self.num_esclusi |= set(cell)
            if sid:
                self.sid_esclusi.add(sid)
            return
        if not cell:
            return
        self.st["annunci_con_cell"] += 1
        self.st[f"con_cell_{r.get('source')}"] += 1
        self.prov[pv]["annunci_con_cell"] += 1
        chiave = f"as24:{sid}" if sid else f"sub:{slug(z[0] or '')}:{pv}"
        for c in cell:
            self.saloni_per_num[c].add(chiave)
        self.pezzi.append({"sid": sid, "nome": nome, "comune": z[0], "prov": pv, "km": z[2], "cell": cell[:6],
                           "fonte": r.get("source"), "url": r.get("url")})

    def saloni(self, noti: set | None = None, etichetta: str | None = None) -> list[dict]:
        """Righe finali, una per salone. nuovo = almeno un cellulare non in `noti`. Funzione pura (sullo stato)."""
        noti = noti or set()
        comuni = {c for c, s in self.saloni_per_num.items() if len(s) >= TEL_COMUNE}
        self.st["numeri_su_tanti_saloni"] = len(comuni)
        via = comuni | self.num_esclusi
        pezzi = []
        for p in self.pezzi:
            if p["sid"] and p["sid"] in self.sid_esclusi:
                continue
            cell = [c for c in p["cell"] if c not in via]
            if cell:
                pezzi.append({**p, "cell": cell})
        # unione: stesso venditore AutoScout24 o un cellulare in comune
        padre = list(range(len(pezzi)))

        def radice(i):
            while padre[i] != i:
                padre[i] = padre[padre[i]]
                i = padre[i]
            return i
        primo: dict = {}
        for i, p in enumerate(pezzi):
            for k in ([f"sid:{p['sid']}"] if p["sid"] else []) + [f"c:{c}" for c in p["cell"]]:
                if k in primo:
                    a, b = radice(i), radice(primo[k])
                    if a != b:
                        padre[a] = b
                else:
                    primo[k] = i
        gruppi: dict = defaultdict(list)
        for i, p in enumerate(pezzi):
            gruppi[radice(i)].append(p)
        out = []
        for g in gruppi.values():
            conta = Counter(c for p in g for c in p["cell"])
            cell = [c for c, _ in conta.most_common()]
            nuovi = [c for c in cell if c not in noti]
            if nuovi:                                   # il cellulare principale: il più ripetuto tra i nuovi
                cell = nuovi[:1] + [c for c in cell if c != nuovi[0]]
            capo = next((p for p in g if p["sid"]), g[0])
            out.append({"etichetta": etichetta, "nome": next((p["nome"] for p in g if p["nome"]), None),
                        "comune": capo["comune"], "prov": capo["prov"],
                        "km": round(capo["km"], 1) if isinstance(capo["km"], (int, float)) else None,
                        "cellulare": "+39" + cell[0], "altri_cellulari": " ".join("+39" + c for c in cell[1:4]),
                        "cellulari_nuovi": " ".join("+39" + c for c in nuovi[:4]), "nuovo": bool(nuovi),
                        "annunci": len(g), "fonte": "+".join(sorted({p["fonte"] for p in g if p["fonte"]})),
                        "seller_id_autoscout": capo["sid"], "link": capo["url"]})
        out.sort(key=lambda x: (x["km"] if x["km"] is not None else (5 if x["prov"] == "MI" else 20), x["prov"] or "",
                                x["comune"] or "", x["nome"] or ""))
        return out


# --- database ------------------------------------------------------------------------------------------------------
class Archivio:
    """Letture a blocchi e scrittura delle righe. _c() è la connessione (nei test un Postgres di prova)."""

    def _c(self):
        from ..db import connect
        return connect()

    def _timeout(self, c) -> None:
        c.execute(f"SET LOCAL statement_timeout = '{TIMEOUT_QUERY}'")

    def estremi(self) -> tuple[int, int]:
        with self._c() as c:
            self._timeout(c)
            r = c.execute("SELECT min(id) AS a, max(id) AS b FROM listings").fetchone()
        return int((r or {}).get("a") or 0), int((r or {}).get("b") or 0)

    def blocco(self, da: int, a: int) -> list[dict]:
        """Annunci con id in (da, a]: commercianti (o AutoScout24 senza tipo, da controllare con l'id del venditore),
        Subito e AutoScout24, province della zona, attivi o visti negli ultimi GIORNI giorni."""
        with self._c() as c:
            self._timeout(c)
            return c.execute(
                "SELECT id, source, source_id, url, title, left(description, %s) AS descr, city, province, seller_type "
                "FROM listings WHERE id > %s AND id <= %s AND source = ANY(%s) AND province = ANY(%s) "
                "AND (seller_type = 'commerciante' OR (source = 'autoscout24' AND seller_type IS DISTINCT FROM 'privato')) "
                "AND (status = 'attivo' OR last_seen_at > now() - make_interval(days => %s))",
                (DESCR_MAX, da, a, list(FONTI), list(PROVINCE), GIORNI)).fetchall()

    def venditori_as24(self, pausa: float = PAUSA_S) -> tuple[dict, dict]:
        """({id annuncio AutoScout24: id venditore}, {id venditore: ragione sociale}) dei commercianti della zona, letti a
        blocchi sulla chiave primaria di commercianti_as24_annunci (mai privati: la tabella ha solo commercianti)."""
        mappa: dict = {}
        ultimo = ("", "")
        try:
            while True:
                with self._c() as c:
                    self._timeout(c)
                    righe = c.execute(
                        "SELECT seller_id, listing_id, prov FROM commercianti_as24_annunci WHERE (seller_id, listing_id) > "
                        "(%s, %s) ORDER BY seller_id, listing_id LIMIT 5000", ultimo).fetchall()
                if not righe:
                    break
                for r in righe:
                    if (r.get("prov") or "").upper() in PROVINCE or not r.get("prov"):
                        mappa[str(r["listing_id"])] = str(r["seller_id"])
                ultimo = (righe[-1]["seller_id"], righe[-1]["listing_id"])
                if len(righe) < 5000:
                    break
                time.sleep(pausa)
        except Exception as e:
            log.warning("CELL_ANNUNCI venditori AutoScout24 non letti tutti: %s", type(e).__name__)
        nomi: dict = {}
        ids = sorted(set(mappa.values()))
        for i in range(0, len(ids), 1000):
            try:
                with self._c() as c:
                    self._timeout(c)
                    for r in c.execute("SELECT seller_id, nome FROM commercianti_as24 WHERE seller_id = ANY(%s::text[])",
                                       (ids[i:i + 1000],)).fetchall():
                        nomi[str(r["seller_id"])] = r.get("nome")
            except Exception as e:
                log.warning("CELL_ANNUNCI nomi AutoScout24 non letti: %s", type(e).__name__)
                break
        return mappa, nomi

    def noti(self, candidati: set, etichetta: str, pausa: float = PAUSA_S) -> set:
        """Tra i candidati, i cellulari già in un'altra fonte. Ogni tabella letta a blocchi sulla sua chiave; in memoria
        solo i numeri che sono anche candidati. Una tabella che manca non ferma il lavoro."""
        out: set = set()
        if not candidati:
            return out
        fonti = (
            ("lead_tutti_dealer", "chiave", "array_to_string(cell, ' ')", ""),
            ("commercianti_as24", "seller_id", "array_to_string(cellulari, ' ')", ""),
            ("lead_maps", "place_id", "coalesce(tel, '')", ""),
            ("lead_contatti", "dominio", "array_to_string(cell, ' ') || ' ' || array_to_string(cell_nuovi, ' ')", ""),
            ("lead_consegne", "id", "dati::text", "AND tipo = ANY(%s::text[]) "),
        )
        for tab, chiave, campo, extra in fonti:
            ultimo = 0 if chiave == "id" else ""
            try:
                while True:
                    par = (ultimo, list(TIPI_NOTI)) if extra else (ultimo,)
                    with self._c() as c:
                        self._timeout(c)
                        righe = c.execute(f"SELECT {chiave} AS k, {campo} AS t FROM {tab} WHERE {chiave} > %s {extra}"
                                          f"ORDER BY {chiave} LIMIT 2000", par).fetchall()
                    for r in righe:
                        out |= cell_da_testo(r.get("t")) & candidati
                    if len(righe) < 2000:
                        break
                    ultimo = righe[-1]["k"]
                    time.sleep(pausa)
            except Exception as e:
                log.warning("CELL_ANNUNCI confronto con %s non fatto: %s", tab, type(e).__name__)
        return out

    def salva(self, etichetta: str, righe: list[dict]) -> None:
        """Righe CELL_ANN dell'etichetta riscritte in UNA transazione (un lavoro ripreso non le raddoppia)."""
        with self._c() as c:
            c.execute("DELETE FROM lead_consegne WHERE tipo = %s AND dati->>'etichetta' = %s", (TIPO, etichetta))
            for r in righe:
                c.execute("INSERT INTO lead_consegne (tipo, dati) VALUES (%s, %s)",
                          (TIPO, json.dumps(r, ensure_ascii=False, default=str)))
            c.commit()


# --- il lavoro -----------------------------------------------------------------------------------------------------
def lavoro(etichetta: str, archivio: Archivio | None = None, zona: dict | None = None, pausa: float = PAUSA_S,
           tempo_max_min: float = TEMPO_MAX_MIN) -> dict:
    """Il giro completo; ritorna l'esito (solo conteggi). Oltre tempo_max_min si ferma con TimeoutError (nessuna
    consegna a metà)."""
    A = archivio or Archivio()
    R = Raccolta(zona)
    t0 = time.time()
    mappa, nomi = A.venditori_as24(pausa)
    R.st["venditori_as24_zona"] = len(set(mappa.values()))
    lo, hi = A.estremi()
    log.warning("CELL_ANNUNCI parte (%s): %d annunci AutoScout24 con venditore noto, %d blocchi da leggere", etichetta,
                len(mappa), max(0, (hi - lo) // BLOCCO_ID + 1))
    da = lo - 1
    n = 0
    while da < hi:
        if (time.time() - t0) / 60 > tempo_max_min:
            raise TimeoutError(f"oltre {tempo_max_min:.0f} minuti")
        a = min(da + BLOCCO_ID, hi)
        righe = None
        for prova in range(1):                  # 8/12: una prova sola, poi subito a pezzi (prima due prove uguali)
            try:
                righe = A.blocco(da, a)
                break
            except Exception as e:
                R.st["errori_query"] += 1
                log.warning("CELL_ANNUNCI blocco non letto (prova %d): %s", prova + 1, type(e).__name__)
                time.sleep(max(pausa, 0) * 10)
        if righe is None:                       # due volte di fila: a pezzi più piccoli, poi si va avanti
            righe = []
            passo = max(1, (a - da) // 5)
            for x in range(da, a, passo):
                try:
                    righe += A.blocco(x, min(x + passo, a))
                except Exception:
                    R.st["pezzi_saltati"] += 1
        for r in righe:
            sid = mappa.get(str(r.get("source_id"))) if r.get("source") == "autoscout24" else None
            R.aggiungi(r, sid, nomi.get(sid) if sid else None)
        R.st["blocchi"] += 1
        n += 1
        if n % 100 == 0:
            log.warning("CELL_ANNUNCI avanzamento: %d blocchi, %d annunci letti, %d con cellulare", n,
                        R.st["annunci_letti"], R.st["annunci_con_cell"])
        da = a
        if pausa:
            time.sleep(pausa)
    candidati = {c for p in R.pezzi for c in p["cell"]}
    noti = A.noti(candidati, etichetta, pausa)
    righe = R.saloni(noti, etichetta)
    A.salva(etichetta, righe)
    per_prov: dict = {}
    for pv, c in R.prov.items():
        per_prov[pv] = {"annunci": c["annunci"], "annunci_con_cell": c["annunci_con_cell"]}
    for r in righe:
        d = per_prov.setdefault(r["prov"] or "?", {"annunci": 0, "annunci_con_cell": 0})
        d["saloni"] = d.get("saloni", 0) + 1
        d["cellulari"] = d.get("cellulari", 0) + 1 + len([x for x in r["altri_cellulari"].split() if x])
        d["saloni_nuovi"] = d.get("saloni_nuovi", 0) + int(r["nuovo"])
        d["cellulari_nuovi"] = d.get("cellulari_nuovi", 0) + len([x for x in r["cellulari_nuovi"].split() if x])
    esito = {"etichetta": etichetta, **{k: int(v) for k, v in sorted(R.st.items())},
             "saloni": len(righe), "cellulari_trovati": len(candidati - R.num_esclusi),
             "cellulari_nei_saloni": sum(1 + len(r["altri_cellulari"].split()) for r in righe),
             "saloni_nuovi": sum(1 for r in righe if r["nuovo"]),
             "cellulari_nuovi": sum(len(r["cellulari_nuovi"].split()) for r in righe),
             "minuti": round((time.time() - t0) / 60, 1), "per_provincia": dict(sorted(per_prov.items()))}
    log.warning("CELL_ANNUNCI %s", json.dumps(esito, ensure_ascii=False))
    return esito
