"""29/11 (cliente, Sesto San Giovanni: "molti più cellulari di autosaloni entro 20-50 km"): giro FITTO su Google Maps.

Voce una tantum di BREVO_IMPORT_LISTE (coda_lavori, lunga, nel passo notturno del cron):

    leadmaps_fitto:<etichetta>:<max_posti>[:<posti_per_ricerca>]      es. leadmaps_fitto:2911:3000

- Stesso attore Apify di lead_maps (compass~crawler-google-places, chiave APIFY_TOKEN/APIFY_TOKENS su Render), stessa
  tabella lead_maps (place_id chiave), stessa ripresa (lead_maps_fatte: una ricerca già fatta, anche dal giro "leadmaps"
  del cron con la stessa stringa, non si ripete e non si paga due volte).
- Dove: OGNI comune entro 50 km da Sesto (data/comuni_coord_maps.json) e i quartieri di Milano (NIL_MILANO, gli 88 NIL
  del PGT; i 5 che sono solo parchi si saltano). Ordine: prima tutto entro 30 km, poi da 30 a 50 km; in ogni fascia
  una parola alla volta (PAROLE_FITTO, "autosalone" per prima) su tutti i luoghi, dal più vicino a Sesto al più
  lontano. Così con un tetto basso si coprono prima tutti i comuni vicini.
- Tetto: <max_posti> posti letti in tutto il lavoro (default 1000), contati anche sulle notti successive (tabella
  lead_maps_fitto_giri): il cliente decide quanto spendere. Costo stimato nei log con PREZZO_1000_POSTI_USD.
- Filtri: categorie di lead_maps (CATEGORIE_OK / CATEGORIE_NO: niente noleggi, ricambi, moto, camper, demolitori) più
  CATEGORIE_NO_FITTO (officine/carrozzerie/gommisti senza vendita); ESCLUSI sempre (nome o sito).
- Salva telefono, cell sì/no e sito come lead_maps.giro; la provincia, se l'indirizzo non la dice, è quella del comune
  cercato (così raccolta_contatti, che legge lead_maps.sito filtrando per provincia, prende anche questi siti).
- Log: solo conteggi, "LEADMAPS_FITTO {json}". Niente nomi, telefoni o chiavi.
- Tempo: ORE_GIRO per notte; a tempo finito il lavoro si RIMANDA e la notte dopo riprende dalle ricerche non fatte.
"""
from __future__ import annotations

import json
import logging
import math
import os
import re
import time
from pathlib import Path

from . import lead_maps as LM

log = logging.getLogger("lead")

SESTO = (45.5350, 9.2310)            # Sesto San Giovanni (centro)
KM_VICINI = 30.0                     # prima fascia
KM_MAX = 50.0                        # fin dove si cerca
TETTO_DEFAULT = 1000                 # posti letti nel lavoro se la voce non dice il terzo campo
PER_RICERCA = 20                     # posti per ricerca (quarto campo facoltativo della voce)
PER_RICERCA_MILANO = 30              # i quartieri di Milano sono più fitti
ORE_GIRO = 3.0                       # tempo massimo per notte, poi si rimanda
TENTATIVI = 3

# Prezzo dell'attore compass~crawler-google-places (listino Apify "pay per event" visto a fine 2025): circa 4 USD ogni
# 1000 posti letti senza i dettagli della scheda (scrapePlaceDetailPage false, come qui), più un piccolo costo di avvio
# per ogni esecuzione (qui una per ricerca). NON verificato oggi (la sandbox non ha rete): controllare sul listino Apify
# prima di scegliere il tetto; la stima nei log usa questi due numeri.
PREZZO_1000_POSTI_USD = 4.0
PREZZO_AVVIO_USD = 0.007

PRINCIPALI = ["autosalone", "auto usate", "concessionaria auto"]
ALTRE = ["compravendita auto", "rivenditore auto usate", "vendita auto", "auto km 0", "car dealer"]
PAROLE_FITTO = PRINCIPALI + ALTRE

# officine pure, carrozzerie, gommisti (lead_maps.CATEGORIE_OK le lascerebbe passare per "auto"): fuori, salvo che la
# categoria dica anche vendita/concessionaria/usato
CATEGORIE_NO_FITTO = re.compile(r"officin|autofficin|carrozzer|elettrauto|gommist|autolavaggio|lavaggio|soccorso|"
                                r"autodemoli|rottam|scuola guida|autoscuola|pratiche auto|agenzia pratiche|"
                                r"motocicl|scooter|camper|caravan|noleggio|rental", re.I)
CATEGORIE_VENDITA = re.compile(r"concessionari|dealer|usat|vendita|rivendit|compravendit|autosalon", re.I)

# esclusi SEMPRE (cliente): confronto su nome e sito ridotti a lettere e cifre
ESCLUSI = ("loconte", "officinemulino", "cosvalauto", "autoeautovarese", "srauto", "gtautomobili", "privacar", "vroom")

# 88 NIL di Milano (PGT 2030): (nome per la ricerca, lat, lon) del centro del quartiere, approssimato (~500 m)
NIL_MILANO = [
    ("Duomo", 45.464, 9.190), ("Brera", 45.472, 9.187), ("Porta Venezia", 45.474, 9.200), ("Guastalla", 45.460, 9.203),
    ("Vigentina", 45.449, 9.198), ("Ticinese", 45.452, 9.180), ("Magenta San Vittore", 45.464, 9.172),
    ("Parco Sempione", 45.473, 9.175), ("Porta Garibaldi Porta Nuova", 45.482, 9.188),
    ("Stazione Centrale Ponte Seveso", 45.487, 9.203), ("Isola", 45.489, 9.190), ("Maciachini Maggiolina", 45.497, 9.190),
    ("Greco Segnano", 45.508, 9.212), ("Niguarda Ca' Granda Prato Centenaro Fulvio Testi", 45.515, 9.193),
    ("Bicocca", 45.517, 9.212), ("Viale Monza", 45.500, 9.222), ("Adriano", 45.512, 9.245),
    ("Cimiano Rottole Feltre", 45.497, 9.243), ("Padova Turro Crescenzago", 45.502, 9.232),
    ("Loreto Casoretto NoLo", 45.488, 9.220), ("Buenos Aires Porta Monforte", 45.478, 9.210), ("Città Studi", 45.476, 9.228),
    ("Lambrate Ortica", 45.478, 9.250), ("Forlanini Cavriano", 45.465, 9.255), ("Corsica", 45.462, 9.235),
    ("XXII Marzo", 45.460, 9.218), ("Porta Romana", 45.450, 9.208), ("Umbria Molise Calvairate", 45.452, 9.225),
    ("Ortomercato", 45.448, 9.240), ("Taliedo Morsenchio Forlanini", 45.450, 9.255), ("Monlué Ponte Lambro", 45.438, 9.262),
    ("Triulzo Superiore", 45.428, 9.252), ("Rogoredo Santa Giulia", 45.435, 9.238), ("Chiaravalle", 45.418, 9.232),
    ("Lodi Corvetto", 45.440, 9.220), ("Scalo Romana", 45.443, 9.208), ("Morivione", 45.440, 9.195),
    ("Vigentino Fatima", 45.430, 9.205), ("Quintosole", 45.400, 9.210), ("Ronchetto delle Rane", 45.410, 9.183),
    ("Gratosoglio Missaglia Terrazze", 45.413, 9.175), ("Stadera Chiesa Rossa Torretta Conca Fallata", 45.433, 9.175),
    ("Tibaldi", 45.442, 9.175), ("Porta Ticinese Conca del Naviglio", 45.452, 9.170),
    ("Moncucco San Cristoforo", 45.440, 9.155), ("Barona", 45.432, 9.153), ("Cantalupa", 45.418, 9.150),
    ("Ronchetto sul Naviglio Lodovico il Moro", 45.430, 9.135), ("Giambellino", 45.449, 9.145),
    ("Porta Genova", 45.453, 9.165), ("Washington", 45.462, 9.155), ("Bande Nere", 45.455, 9.137),
    ("Lorenteggio", 45.448, 9.127), ("Muggiano", 45.443, 9.083), ("Baggio Olmi Valsesia", 45.460, 9.090),
    ("Forze Armate", 45.465, 9.110), ("San Siro", 45.475, 9.130), ("De Angeli Monte Rosa", 45.470, 9.145),
    ("Tre Torri", 45.478, 9.155), ("Stadio Ippodromi", 45.483, 9.125), ("Quarto Cagnino", 45.472, 9.100),
    ("Quinto Romano", 45.478, 9.083), ("Figino", 45.493, 9.077), ("Trenno", 45.495, 9.100),
    ("Gallaratese San Leonardo Lampugnano", 45.497, 9.115), ("QT8", 45.487, 9.137), ("Portello", 45.488, 9.150),
    ("Pagano", 45.470, 9.158), ("Sarpi", 45.482, 9.175), ("Ghisolfa", 45.493, 9.162),
    ("Villapizzone Cagnola Boldinasco", 45.500, 9.148), ("Musocco Certosa", 45.508, 9.130),
    ("Cascina Triulza Expo", 45.520, 9.100), ("Roserio", 45.517, 9.120), ("Stephenson", 45.510, 9.115),
    ("Quarto Oggiaro Vialba", 45.518, 9.140), ("Bovisa", 45.505, 9.162), ("Farini", 45.495, 9.175),
    ("Dergano", 45.505, 9.177), ("Affori", 45.517, 9.172), ("Bovisasca", 45.523, 9.157), ("Comasina", 45.530, 9.165),
    ("Bruzzano", 45.528, 9.178), ("Parco Nord", 45.528, 9.200), ("Parco delle Abbazie", 45.410, 9.250),
    ("Parco dei Navigli", 45.410, 9.130), ("Assiano", 45.465, 9.060), ("Parco Bosco in Città", 45.483, 9.105),
]
NIL_SOLO_PARCO = {"Parco Sempione", "Parco Nord", "Parco delle Abbazie", "Parco dei Navigli", "Parco Bosco in Città"}

SQL_GIRI = """CREATE TABLE IF NOT EXISTS lead_maps_fitto_giri (
    etichetta TEXT PRIMARY KEY, letti INTEGER NOT NULL DEFAULT 0, ricerche INTEGER NOT NULL DEFAULT 0,
    nuovi INTEGER NOT NULL DEFAULT 0, aggiornato TIMESTAMPTZ NOT NULL DEFAULT now()
)"""


def km(a: tuple[float, float], b: tuple[float, float]) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def _comuni() -> list[list]:
    f = Path(__file__).resolve().parents[2] / "data" / "comuni_coord_maps.json"
    return json.loads(f.read_text(encoding="utf-8"))["comuni"]


def luoghi(km_max: float = KM_MAX, comuni: list | None = None) -> list[dict]:
    """Comuni (tranne Milano) e quartieri di Milano entro km_max da Sesto, dal più vicino."""
    out = []
    for c, pv, la, lo in (comuni if comuni is not None else _comuni()):
        if c == "Milano":
            continue
        d = km(SESTO, (la, lo))
        if d <= km_max:
            out.append({"nome": c, "pv": pv, "km": round(d, 1), "milano": False})
    for q, la, lo in NIL_MILANO:
        if q in NIL_SOLO_PARCO:
            continue
        d = km(SESTO, (la, lo))
        if d <= km_max:
            out.append({"nome": q, "pv": "MI", "km": round(d, 1), "milano": True})
    out.sort(key=lambda x: (x["km"], x["nome"]))
    return out


def testo_ricerca(parola: str, luogo: dict) -> str:
    return f"{parola} Milano {luogo['nome']}" if luogo["milano"] else f"{parola} {luogo['nome']} {luogo['pv']}"


def ricerche(per_ricerca: int = PER_RICERCA, comuni: list | None = None) -> list[dict]:
    """Tutte le ricerche nell'ordine del giro: fascia 0-30 km, poi 30-50 km; in ogni fascia una parola alla volta
    (PAROLE_FITTO in ordine) su tutti i luoghi dal più vicino a Sesto, così ogni comune vicino ha almeno una ricerca
    prima che si ripeta con un'altra parola."""
    tutti = luoghi(KM_MAX, comuni)
    out = []
    for vicini in (True, False):
        fascia = [x for x in tutti if (x["km"] <= KM_VICINI) == vicini]
        for p in PAROLE_FITTO:
            for x in fascia:
                    out.append({"ricerca": testo_ricerca(p, x), "km": x["km"], "pv": x["pv"],
                                "quanti": PER_RICERCA_MILANO if x["milano"] and per_ricerca == PER_RICERCA else per_ricerca})
    return out


def _piatto(s: str | None) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)


def escluso(p: dict) -> bool:
    testo = _piatto(p.get("title")) + " " + _piatto(p.get("website"))
    return any(e in testo for e in ESCLUSI)


def categoria_ok(p: dict) -> bool:
    cat = " ".join([p.get("categoryName") or ""] + [str(x) for x in (p.get("categories") or [])])
    if not cat.strip():
        return True                   # come lead_maps: senza categoria si tiene
    if LM.CATEGORIE_NO.search(cat) or not LM.CATEGORIE_OK.search(cat):
        return False
    if CATEGORIE_NO_FITTO.search(cat) and not CATEGORIE_VENDITA.search(cat):
        return False
    return True


def fascia(d: float) -> str:
    a = min(int(d // 10) * 10, 40)
    return f"{a}-{a + 10}"


def costo_usd(letti: int, ricerche_fatte: int) -> float:
    return round(letti / 1000 * PREZZO_1000_POSTI_USD + ricerche_fatte * PREZZO_AVVIO_USD, 2)


class Fermo(Exception):
    """Apify non accetta più (credito finito, chiave rifiutata): il giro si ferma."""


def apify(tok: str, ricerca: str, quanti: int) -> list[dict]:
    """Una ricerca sull'attore Apify (stesso corpo di lead_maps.giro)."""
    import httpx
    corpo = {"searchStringsArray": [ricerca], "locationQuery": "Lombardia, Italia", "language": "it",
             "maxCrawledPlacesPerSearch": quanti, "skipClosedPlaces": True, "scrapePlaceDetailPage": False}
    r = httpx.post(f"https://api.apify.com/v2/acts/{LM.ATTORE}/run-sync-get-dataset-items",
                   headers={"Authorization": f"Bearer {tok}"}, json=corpo, timeout=330)
    if r.status_code == 402:
        raise Fermo("credito Apify finito (402)")
    if r.status_code in (401, 403):
        raise Fermo(f"Apify rifiuta ({r.status_code})")
    r.raise_for_status()
    dati = r.json()
    return dati if isinstance(dati, list) else []


class Archivio:
    """Il database: lead_maps, lead_maps_fatte, lead_maps_fitto_giri (sostituibile nei test)."""

    def _c(self):
        from ..db import connect
        return connect()

    def prepara(self) -> None:
        with self._c() as c:
            for q in LM.SQL.split(";"):
                if q.strip():
                    c.execute(q)
            c.execute(SQL_GIRI)
            c.commit()

    def fatte(self) -> set:
        with self._c() as c:
            return {r["ricerca"] for r in c.execute("SELECT ricerca FROM lead_maps_fatte").fetchall()}

    def giri(self, etichetta: str) -> dict:
        with self._c() as c:
            r = c.execute("SELECT letti, ricerche, nuovi FROM lead_maps_fitto_giri WHERE etichetta=%s",
                          (etichetta,)).fetchone()
        return dict(r) if r else {"letti": 0, "ricerche": 0, "nuovi": 0}

    def salva(self, etichetta: str, ricerca: str, trovati: int, righe: list[tuple]) -> list[tuple]:
        """Inserisce i posti nuovi (place_id già presenti: non si toccano), segna la ricerca fatta e somma i letti.
        Ritorna le righe davvero inserite."""
        inseriti = []
        with self._c() as c:
            for t in righe:
                if c.execute(
                        "INSERT INTO lead_maps (place_id,nome,indirizzo,comune,cap,prov,tel,cell,sito,categoria,voto,"
                        "recensioni,ricerca) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                        "ON CONFLICT (place_id) DO NOTHING RETURNING place_id", t).fetchone():
                    inseriti.append(t)
            nuovi = len(inseriti)
            c.execute("INSERT INTO lead_maps_fatte (ricerca, trovati) VALUES (%s,%s) ON CONFLICT DO NOTHING",
                      (ricerca, trovati))
            c.execute("INSERT INTO lead_maps_fitto_giri (etichetta, letti, ricerche, nuovi) VALUES (%s,%s,1,%s) "
                      "ON CONFLICT (etichetta) DO UPDATE SET letti = lead_maps_fitto_giri.letti + EXCLUDED.letti, "
                      "ricerche = lead_maps_fitto_giri.ricerche + 1, nuovi = lead_maps_fitto_giri.nuovi + EXCLUDED.nuovi, "
                      "aggiornato = now()", (etichetta, trovati, nuovi))
            c.commit()
        return inseriti


def riga(p: dict, ricerca: str, pv: str) -> tuple:
    tel = p.get("phoneUnformatted") or p.get("phone")
    ind = p.get("address") or ""
    stato = p.get("state") if re.fullmatch(r"[A-Z]{2}", str(p.get("state") or "")) else None
    return (p["placeId"], p.get("title"), ind, p.get("city"), p.get("postalCode"), LM._prov(ind) or stato or pv,
            tel, LM._cell(tel), p.get("website"), p.get("categoryName"), p.get("totalScore"), p.get("reviewsCount"),
            ricerca)


def lavoro(etichetta: str, massimo: int = TETTO_DEFAULT, per_ricerca: int = PER_RICERCA, archivio=None,
           cerca=None, ore: float = ORE_GIRO, comuni: list | None = None, pausa: float = 5.0) -> dict:
    """Il giro. cerca(ricerca, quanti) -> posti (Apify); archivio come Archivio. Ritorna i conteggi; da_riprendere
    se il tempo della notte è finito prima del tetto e restano ricerche."""
    arch = archivio or Archivio()
    if cerca is None:
        tok = (os.environ.get("APIFY_TOKENS") or os.environ.get("APIFY_TOKEN") or "").split(",")[0].strip()
        if not tok:
            raise RuntimeError("APIFY_TOKEN mancante")
        cerca = lambda r, q: apify(tok, r, q)       # noqa: E731
    arch.prepara()
    fatte = arch.fatte()
    prima = arch.giri(etichetta)
    letti_tot = int(prima.get("letti") or 0)
    tutte = ricerche(per_ricerca, comuni)
    st = {"etichetta": etichetta, "tetto": massimo, "ricerche_previste": len(tutte),
          "gia_fatte": sum(1 for r in tutte if r["ricerca"] in fatte), "ricerche": 0, "letti": 0, "nuovi": 0,
          "con_cellulare": 0, "solo_fisso": 0, "senza_telefono": 0, "con_sito": 0, "esclusi": 0, "scartati_categoria": 0,
          "chiusi": 0, "errori": 0, "per_fascia_km": {}, "letti_prima": letti_tot}
    t0 = time.time()
    motivo = "finite"
    for r in tutte:
        if r["ricerca"] in fatte:
            continue
        if letti_tot >= massimo:
            motivo = "tetto"
            break
        if time.time() - t0 > ore * 3600:
            motivo = "tempo"
            break
        quanti = max(1, min(r["quanti"], massimo - letti_tot))
        try:
            posti = cerca(r["ricerca"], quanti) or []
        except Fermo as e:
            motivo = "apify:" + str(e)[:60]
            break
        except Exception as e:
            st["errori"] += 1
            log.warning("LEADMAPS_FITTO ricerca non riuscita: %s", type(e).__name__)
            if pausa:
                time.sleep(pausa)
            continue
        righe = []
        for p in posti:
            if not isinstance(p, dict) or not p.get("placeId"):
                continue
            if p.get("permanentlyClosed"):
                st["chiusi"] += 1
                continue
            if escluso(p):
                st["esclusi"] += 1
                continue
            if not categoria_ok(p):
                st["scartati_categoria"] += 1
                continue
            righe.append(riga(p, r["ricerca"], r["pv"]))
        inseriti = arch.salva(etichetta, r["ricerca"], len(posti), righe)
        nuovi = len(inseriti)
        fatte.add(r["ricerca"])
        st["ricerche"] += 1
        st["letti"] += len(posti)
        letti_tot += len(posti)
        st["nuovi"] += nuovi
        info = _tipi(inseriti)
        for k in ("con_cellulare", "solo_fisso", "senza_telefono", "con_sito"):
            st[k] += info.get(k, 0)
        if nuovi:
            f = fascia(r["km"])
            st["per_fascia_km"][f] = st["per_fascia_km"].get(f, 0) + nuovi
        if st["ricerche"] % 25 == 0:
            log.warning("LEADMAPS_FITTO avanzamento %s", json.dumps({k: st[k] for k in ("ricerche", "letti", "nuovi",
                                                                                         "con_cellulare")}))
    st["motivo"] = motivo
    st["letti_totali"] = letti_tot
    st["costo_stimato_usd"] = costo_usd(st["letti"], st["ricerche"])
    st["costo_totale_stimato_usd"] = costo_usd(letti_tot, int(prima.get("ricerche") or 0) + st["ricerche"])
    st["restano"] = sum(1 for r in tutte if r["ricerca"] not in fatte)
    st["da_riprendere"] = motivo == "tempo" and st["restano"] > 0
    log.warning("LEADMAPS_FITTO %s", json.dumps(st, ensure_ascii=False))
    return st


def _tipi(righe: list[tuple]) -> dict:
    out = {"con_cellulare": 0, "solo_fisso": 0, "senza_telefono": 0, "con_sito": 0}
    for t in righe:
        tel, cell, sito = t[6], t[7], t[8]
        if cell:
            out["con_cellulare"] += 1
        elif tel:
            out["solo_fisso"] += 1
        else:
            out["senza_telefono"] += 1
        if sito:
            out["con_sito"] += 1
    return out


def leggi_voce(v: str) -> tuple[str, int, int]:
    """'leadmaps_fitto:<etichetta>:<max_posti>[:<per_ricerca>]' -> (etichetta, max_posti, per_ricerca)."""
    parti = v.split(":")
    et = re.sub(r"[^A-Za-z0-9-]", "", parti[1] if len(parti) > 1 else "")[:20] or "2911"

    def _n(i, base, lo, hi):
        try:
            return max(lo, min(hi, int(re.sub(r"\D", "", parti[i]) or base)))
        except (IndexError, ValueError):
            return base
    return et, _n(2, TETTO_DEFAULT, 1, 100000), _n(3, PER_RICERCA, 1, 200)


def esegui_voce(v: str) -> bool | None:
    """Ramo della coda (coda_lavori.esegui). Fatta a tetto raggiunto o ricerche finite; a tempo finito si rimanda;
    Apify che rifiuta (credito, chiave) o errore = tentativo fallito (al massimo TENTATIVI)."""
    from .ciclo import inizia
    etichetta, massimo, per_ricerca = leggi_voce(v)
    chiave = f"leadmaps_fitto:{etichetta}"
    lav = inizia(chiave, tentativi_max=TENTATIVI)
    if not lav:
        log.warning("LEADMAPS_FITTO %s già fatto (o in corso in un altro processo)", chiave)
        return None
    try:
        esito = lavoro(etichetta, massimo, per_ricerca)
    except Exception as e:
        lav.fallito(e)
        log.warning("LEADMAPS_FITTO non riuscito: %s", type(e).__name__)
        return False
    numeri = {k: x for k, x in esito.items() if isinstance(x, (int, float, bool))}
    if esito.get("da_riprendere"):
        lav.rimanda(numeri)
        return False
    if str(esito.get("motivo", "")).startswith("apify:"):
        lav.fallito(RuntimeError(esito["motivo"]))
        return False
    lav.fatto(numeri)
    return True
