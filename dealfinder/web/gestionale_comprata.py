"""29/11 (cliente, 00:07): tasto "L'ho comprata" sulla scheda di un'auto del sito degli affari.

POST /api/gestionale/da_sito/<listing_id> {"comprata_a"?: euro}: il commerciante ABBONATO (app.richiede "auto") che
ha comprato un'auto del sito la mette nel SUO stock del gestionale come bozza "da controllare", già compilata:
- dati del veicolo (marca, modello, versione, anno, km, alimentazione, cambio, potenza, colore, carrozzeria, porte,
  posti, optional) dalle colonne dell'annuncio e dai dati del veicolo letti dal sito (core/dati_auto.unisci);
- foto: quelle che il sito ha già salvato (photo_cache, le stesse di /api/foto) si copiano subito; le altre si
  scaricano in sottofondo con lo stesso scaricamento e gli stessi limiti del sito (web/foto: 15 MB per foto, ridotte);
- prezzo di acquisto ("comprata a") = prezzo dell'annuncio, modificabile; rivendita consigliata = la stessa
  "Rivendita" della scheda del sito (R della valutazione, mai sopra il mercato) SOLO se la valutazione è un valore
  prudente (commercianti o vendute) con abbastanza confronti (valore_base.N_MIN_SITO), altrimenti nessun numero; il
  prezzo di vendita della scheda parte da lì;
- titolo e testo dell'annuncio come nel gestionale (AI veloce entro i tetti, o modello fisso) con i SOLI dati del
  veicolo: niente descrizione del privato, quindi mai telefono, nome, targa o link dell'annuncio nei testi.
L'auto entra UNA sola volta per commerciante (origine 'skovo' + indice unico gestionale_auto_origine_idx): la seconda
volta risponde con la stessa scheda. Serve che l'auto sia sul sito PER QUEL commerciante (app._elenco_per: stesse
regole di visibilità della scheda), altrimenti 404; se l'aveva già importata la riapre anche se l'auto è uscita dal sito.
"Comprata da te": la stessa riga di "Com'è andata? → Comprata" (dealer_feedback 'comprata', con il prezzo). Sul sito
non esiste una logica "auto prenotata/presa" che la tolga agli altri: l'auto resta visibile agli altri commercianti.
Il link dell'annuncio del privato resta nel database (origine_url: serve a non confrontare l'auto con sé stessa nel
prezzo giusto) ma non esce mai dall'API del gestionale.
"""
from __future__ import annotations

import json
import logging
import re

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.routing import Route

from . import gestionale as G
from . import gestionale_import as GI
from . import gestionale_uscite as U

log = logging.getLogger("gestionale")

ORIGINE = "skovo"
OPTIONAL_MAX = 40

# ------------------------------------------------------------------ testi senza dati del privato
_RE_EMAIL = re.compile(r"\S+@\S+\.\w+")
_RE_URL = re.compile(r"(?i)\b(?:https?://|www\.)\S+|\b\S+\.(?:it|com|net|eu|org)/\S*")
_RE_TARGA = re.compile(r"(?i)\b[A-Z]{2}[\s.-]?\d{3}[\s.-]?[A-Z]{2}\b")
_RE_CIFRE = re.compile(r"(?<!\w)\+?\d[\d\s./-]{7,}\d(?!\w)")       # numeri lunghi (telefoni scritti in modi strani)


def pulito(testo, n: int = 160) -> str | None:
    """Testo del veicolo senza telefoni, email, link e targhe (per i campi che finiscono negli annunci)."""
    if testo in (None, ""):
        return None
    from .scovo import RE_LANDLINE, RE_MOBILE
    t = str(testo)
    t = RE_LANDLINE.sub(lambda m: m.group(0).replace(m.group(1), ""), t)
    for rx in (RE_MOBILE, _RE_EMAIL, _RE_URL, _RE_TARGA, _RE_CIFRE):
        t = rx.sub(" ", t)
    t = re.sub(r"(?i)\b(?:tel(?:efono)?|cell(?:ulare)?|whats\s?app|chiamare|contattare|targa)\b\W*$", "", t.strip())
    t = re.sub(r"\s{2,}", " ", t).strip(" ,.;:-/")
    return t[:n] or None


def senza_dati_privato(testo, n: int = 5000) -> str | None:
    """Come pulito() ma riga per riga (descrizioni su più righe)."""
    if not testo:
        return testo
    righe = [pulito(r, n) for r in str(testo).split("\n")]
    return "\n".join(r for r in righe if r)[:n] or None


# ------------------------------------------------------------------ dall'auto del sito alla scheda del gestionale
def _int(v, lo: int, hi: int) -> int | None:
    try:
        n = int(round(float(v)))
    except (TypeError, ValueError):
        return None
    return n if lo <= n <= hi else None


def _pv(it: dict) -> dict:
    pv = it.get("pv")
    if isinstance(pv, str):
        try:
            pv = json.loads(pv)
        except ValueError:
            pv = None
    return pv if isinstance(pv, dict) else {}


def rivendita_consigliata(it: dict) -> int | None:
    """29/11 (coordinatore, "non gonfiare i prezzi"): la STESSA "Rivendita" che la scheda del sito mostra al
    commerciante (valutazione: R_finale, o R se manca; app.js numeri()), così sito e gestionale coincidono. Solo se la
    valutazione ha un valore PRUDENTE (valore_base: commercianti o vendute) con almeno N_MIN_SITO confronti, e mai
    sopra il mercato M. Altrimenti None (stima di ripiego, allargata o pochi confronti: nessun numero)."""
    from ..pricing import valore_base as VB
    pv = _pv(it)
    m, n = pv.get("M"), pv.get("n")
    r = pv.get("R_finale") if pv.get("R_finale") is not None else pv.get("R")
    if pv.get("M_fonte") not in VB.FONTI_PRUDENTI or pv.get("pochi_confronti") or pv.get("stima_ripiego"):
        return None
    try:
        if not m or not r or int(n or 0) < VB.N_MIN_SITO:
            return None
        return min(int(round(float(r))), int(float(m))) or None
    except (TypeError, ValueError):
        return None


def prezzo_annuncio(it: dict) -> int | None:
    """Prezzo dell'annuncio del privato (non quello ribassato mostrato dal sito)."""
    return _int(it.get("prezzo_annuncio") or it.get("prezzo"), 100, 5_000_000)


def scheda_da_sito(it: dict, col: dict, comprata_a: int | None = None) -> dict:
    """Campi di gestionale_auto per l'auto del sito `it` (elemento dell'elenco) e la riga `col` di listings (colonne
    del veicolo e dati_auto). Mai descrizione, titolo, telefono, venditore o targa del privato."""
    from ..core import dati_auto as DA
    from ..core.normalize import norm_fuel, norm_gearbox
    from . import gestionale_canali as GC
    from . import gestionale_inserimento as GIN
    from .scovo import make_name, model_name
    d = DA.unisci(col, col.get("dati_auto"))
    carb = norm_fuel(col.get("fuel")) if col.get("fuel") else None
    cambio = norm_gearbox(d.get("cambio") or col.get("gearbox")) if (d.get("cambio") or col.get("gearbox")) else None
    carr = GIN.carrozzeria_scheda(d.get("carrozzeria")) if d.get("carrozzeria") else None
    riv = rivendita_consigliata(it)
    compra = comprata_a if comprata_a is not None else prezzo_annuncio(it)
    dot = []
    for x in d.get("optional") or []:
        x = pulito(x, 80) if isinstance(x, str) else None
        if x and x.lower() not in {v.lower() for v in dot}:
            dot.append(x)
    out = {
        "stato": "bozza",
        "marca": (make_name(col.get("make")) or it.get("marca") or "")[:60] or None,
        "modello": (model_name(col.get("model")) or it.get("modello") or "")[:80] or None,
        "versione": pulito(d.get("versione") or col.get("version_raw"), 160),
        "anno": _int(col.get("year") or it.get("anno"), 1950, 2100),
        "km": _int(col.get("mileage_km") if col.get("mileage_km") is not None else it.get("km"), 0, 1_500_000),
        "carburante": carb if carb in U.CARBURANTI else None,
        "cambio": cambio if cambio in U.CAMBI else None,
        "potenza_kw": _int(d.get("potenza_kw") or col.get("power_kw"), 1, 1500),
        "colore": pulito(d.get("colore"), 40),
        "carrozzeria": carr if carr in GC.CARROZZERIE else None,
        "porte": _int(d.get("porte"), 2, 6),
        "posti": _int(d.get("posti"), 1, 9),
        "dotazioni": json.dumps(dot[:OPTIONAL_MAX], ensure_ascii=False),
        "prezzo": riv,                         # prezzo di vendita: parte dalla rivendita consigliata (modificabile)
        "comprata_a": compra,
        "rivendita_consigliata": riv,
        "descrizione": None,                   # MAI la descrizione del privato (telefono, nome, targa, link)
        "origine": ORIGINE,
        "origine_id": str(int(it["id"])),
        "origine_url": str(col.get("url") or "")[:500] or None,
    }
    if not out["marca"] or not out["modello"]:
        G._err(409, "Di quest'auto mancano marca e modello: aggiungila a mano nel gestionale")
    return out


def margine(r: dict) -> dict | None:
    """"Comprata a X, rivendita consigliata Y, guadagno stimato Y−X" (solo per il commerciante). Y = rivendita della
    valutazione del sito o, se manca, il mercato del prezzo giusto del gestionale (stesse garanzie: mai sopra la
    mediana, nessun numero con pochi confronti)."""
    x = r.get("comprata_a")
    if x is None:
        return None
    y, da = r.get("rivendita_consigliata"), "sito"
    if y is None:
        m = r.get("mercato")
        if isinstance(m, str):
            try:
                m = json.loads(m)
            except ValueError:
                m = None
        y, da = ((m or {}).get("mercato"), "mercato") if isinstance(m, dict) else (None, None)
    return {"comprata_a": int(x), "rivendita": int(y) if y else None, "da": da if y else None,
            "guadagno": int(y) - int(x) if y else None}


# ------------------------------------------------------------------ foto
def _foto_del_sito(conn, lid: int) -> list:
    """[(posizione, contenuto già salvato dal sito o None, indirizzo originale)] in ordine, al massimo G.MAX_FOTO."""
    from . import foto as F
    righe = conn.execute("SELECT source_url FROM listing_photos WHERE listing_id=%s ORDER BY position LIMIT %s",
                         (lid, G.MAX_FOTO)).fetchall()
    out = []
    for pos, r in enumerate(righe):
        c = None
        if pos < F.MAX_PER_AUTO:
            try:
                trovata, c = F.cached(conn, lid, pos)
            except Exception:
                conn.rollback()
                c = None
        out.append((pos, c, r["source_url"]))
    return out


def scarica_foto(auto_id: int, lid: int, connetti=None, scarica=None) -> int:
    """In sottofondo: le foto dell'auto che il sito non aveva ancora salvato, con lo scaricamento del sito (web/foto:
    stessi indirizzi, stesso limite di 15 MB, ridotte). Le foto che non arrivano si tolgono (niente foto rotte)."""
    from . import foto as F
    connetti = connetti or G._app().connect
    scarica = scarica or F.download
    fatte = 0
    with connetti() as conn:
        righe = conn.execute("SELECT id, posizione, origine_url FROM gestionale_foto WHERE auto_id=%s AND contenuto IS NULL "
                             "ORDER BY posizione", (auto_id,)).fetchall()
        src = [r["source_url"] for r in conn.execute(
            "SELECT source_url FROM listing_photos WHERE listing_id=%s ORDER BY position LIMIT %s", (lid, G.MAX_FOTO)).fetchall()]
        for r in righe:
            pos = int(r["posizione"])
            c = None
            try:
                if pos < F.MAX_PER_AUTO:
                    trovata, c = F.cached(conn, lid, pos)
                if c is None and pos < len(src):
                    c = scarica(src[pos])
            except Exception:
                c = None
            if c:
                c = G.riduci(c) or c
                conn.execute("UPDATE gestionale_foto SET contenuto=%s, provata=now() WHERE id=%s", (c, r["id"]))
                fatte += 1
            else:
                conn.execute("DELETE FROM gestionale_foto WHERE id=%s", (r["id"],))
            conn.commit()
    log.info("GESTIONALE da sito: foto scaricate %d su %d (auto %s)", fatte, len(righe), auto_id)
    return fatte


# ------------------------------------------------------------------ API
def _riga_listing(conn, lid: int) -> dict | None:
    col = "id, make, model, version_raw, title, gearbox, power_kw, year, mileage_km, fuel, url, province"
    try:
        r = conn.execute(f"SELECT {col}, dati_auto FROM listings WHERE id=%s", (lid,)).fetchone()
    except Exception:
        conn.rollback()
        r = conn.execute(f"SELECT {col} FROM listings WHERE id=%s", (lid,)).fetchone()
    return dict(r) if r else None


def _gia(conn, dealer_id: int, lid: int) -> dict | None:
    return conn.execute("SELECT id FROM gestionale_auto WHERE dealer_id=%s AND origine=%s AND origine_id=%s",
                        (dealer_id, ORIGINE, str(lid))).fetchone()


def _testo(conn, dealer_id: int, a: dict) -> dict:
    """Titolo e testo come POST /api/gestionale/auto/<id>/annuncio (AI veloce entro i tetti o modello fisso)."""
    oggi = conn.execute("SELECT count(*) AS n FROM gestionale_uso WHERE dealer_id=%s AND cosa='annuncio_ai' "
                        "AND at > date_trunc('day', now())", (dealer_id,)).fetchone()["n"]
    t = (U.testo_modello(a) if oggi >= G.ANNUNCI_AI_GIORNO or not G.uso_globale_ok(conn, "annuncio_ai")
         else G.scrivi_annuncio(a))
    if t.pop("_tentata", False) or t["scritto_da"] == "ai":
        conn.execute("INSERT INTO gestionale_uso (dealer_id, cosa) VALUES (%s,'annuncio_ai')", (dealer_id,))
    return {"titolo": pulito(t["titolo"], 150), "descrizione": senza_dati_privato(t["descrizione"]),
            "scritto_da": t["scritto_da"]}


def _risposta(aid: int, gia: bool) -> dict:
    return {"auto_id": aid, "gia": gia, "link": f"/gestionale#auto={aid}"}


def importa(conn, user: dict, lid: int, comprata_a: int | None = None) -> tuple[dict, int]:
    """"L'ho comprata": l'auto del sito entra nel gestionale del commerciante (una volta sola). La usano la rotta
    POST /api/gestionale/da_sito/<id> e Skovo Studio (tasto "Comprata" e, a voce, dopo il sì del titolare)."""
    A = G._app()
    g = _gia(conn, user["id"], lid)
    if g:                                         # una sola volta: si riapre quella già importata
        return _risposta(g["id"], True), 200
    it = next((x for x in A._elenco_per(user["id"], user.get("role") == "admin") if x.get("id") == lid), None)
    col = _riga_listing(conn, lid) if it is not None else None
    if it is None or col is None:
        G._err(404, "Questa auto non è più disponibile")
    n = conn.execute("SELECT count(*) AS n FROM gestionale_auto WHERE dealer_id=%s", (user["id"],)).fetchone()["n"]
    if n >= G.MAX_AUTO:
        G._err(400, f"Hai già {G.MAX_AUTO} auto: elimina quelle vendute da tempo")
    v = scheda_da_sito(it, col, comprata_a)
    t = _testo(conn, user["id"], {**v, "dotazioni": json.loads(v["dotazioni"])})
    v.update(titolo_annuncio=t["titolo"], testo_annuncio=t["descrizione"], testo_da=t["scritto_da"])
    k = list(v)
    r = conn.execute(
        f"INSERT INTO gestionale_auto (dealer_id, {', '.join(k)}) VALUES (%s, {', '.join(['%s'] * len(k))}) "
        "ON CONFLICT (dealer_id, origine, origine_id) WHERE origine_id IS NOT NULL DO NOTHING RETURNING id",
        [user["id"]] + [v[x] for x in k]).fetchone()
    if not r:                                     # due clic insieme: vince il primo
        conn.rollback()
        return _risposta(_gia(conn, user["id"], lid)["id"], True), 200
    aid = r["id"]
    da_scaricare = 0
    for pos, c, src in _foto_del_sito(conn, lid):
        if c:
            conn.execute("INSERT INTO gestionale_foto (auto_id, posizione, contenuto, provata) "
                         "VALUES (%s,%s,%s,now())", (aid, pos, c))
        else:                  # la scarica il sottofondo (e, per Subito e AutoScout24, anche la prima richiesta)
            conn.execute("INSERT INTO gestionale_foto (auto_id, posizione, origine_url) VALUES (%s,%s,%s)",
                         (aid, pos, src if GI.foto_ammessa(src) else None))
            da_scaricare += 1
    # "comprata da te": la stessa riga di "Com'è andata? → Comprata" (resta visibile agli altri commercianti)
    conn.execute("INSERT INTO dealer_feedback (listing_id, dealer_id, status, reason, bought_eur) "
                 "VALUES (%s,%s,'comprata',%s,%s)", (lid, user["id"], "gestionale", v["comprata_a"]))
    conn.commit()
    if da_scaricare:
        G._in_sottofondo(scarica_foto, aid, lid)
    log.info("GESTIONALE da sito: commerciante %s, annuncio %s, auto %s, foto da scaricare %d", user["id"], lid, aid,
         da_scaricare)
    return _risposta(aid, False), 201


async def da_sito(request: Request):
    """POST /api/gestionale/da_sito/<listing_id>: "L'ho comprata"."""
    A = G._app()
    user = A.richiede(request, "auto")                   # accesso E abbonamento, come la scheda dell'auto
    lid = int(request.path_params["id"])
    try:
        data = await request.json()
        data = data if isinstance(data, dict) else {}
    except Exception:
        data = {}
    comprata_a = G._intero(data.get("comprata_a"), "Prezzo di acquisto", 100, 5_000_000)

    def lavoro():
        with A.connect() as conn:
            return importa(conn, user, lid, comprata_a)
    out, codice = await run_in_threadpool(lavoro)
    return A.jsonify(out, codice)


ROTTE = [Route("/api/gestionale/da_sito/{id:int}", da_sito, methods=["POST"])]

# le rotte entrano in quelle del gestionale (app.py le monta con *gestionale.ROTTE)
if not any(getattr(r, "endpoint", None) is da_sito for r in G.ROTTE):
    G.ROTTE.extend(ROTTE)
