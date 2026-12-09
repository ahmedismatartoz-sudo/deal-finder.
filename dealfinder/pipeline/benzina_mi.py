"""20/10 (cliente): più auto a BENZINA da 3.000 a 15.000 € in provincia di MILANO sul sito, con buon margine.

Giro una tantum (BENZ_GIRO=n):
1. raccoglie tutto il nuovo di Subito (provincia di Milano) e di AutoScout24 (entro 30 km da Milano, privati e
   commercianti) da 3.000 a 15.000 €;
2. sceglie le auto a benzina della provincia di Milano molto sotto il prezzo delle auto uguali;
3. per quelle AutoScout24 controlla se l'annuncio mostra il numero del venditore;
4. le valuta con la policy prudente di sempre (nessuna regola allentata): quelle buone vanno sul sito.
Nei log: BENZ {...} e BENZ_FINE.
"""
from __future__ import annotations
import re

import json
import logging
import os
import time
from collections import Counter

log = logging.getLogger("benzina_mi")


def km_max_scelta() -> int:
    """12/11: km massimi delle auto da valutare = regola del sito (regole.ammissione.km_max, 150.000). Prima 180.000:
    ~2.300 delle 5.000 candidate a giro erano auto oltre 150.000 km, scartate subito dopo, che toglievano il posto a
    auto buone. BENZ_KM_MAX su Render può solo abbassare il limite, mai superare la regola."""
    from ..regole import regole
    tetto = regole().ammissione.km_max
    try:
        return min(int(os.environ.get("BENZ_KM_MAX") or tetto), tetto)
    except ValueError:
        return tetto
# entro circa 100 km da Milano (cliente 20/10)
PMIN, PMAX, SOLO_P = 3000, 15000, False
PROVINCE_100 = [p.strip() for p in os.environ.get("BENZ_PROVINCE", "MI,MB,VA,CO,LC,BG,LO,PV,CR,NO,VB,PC,AL,VC,BS").split(",")]

CANDIDATI_SQL = """
WITH g AS (                     -- prezzo mediano per marca, modello, alimentazione e anno: una sola passata
  SELECT make, model, fuel, year, count(*) AS n, percentile_cont(.5) WITHIN GROUP (ORDER BY price_eur) AS med
  FROM listings
  WHERE price_eur BETWEEN 800 AND %(gmax)s AND year >= 2005 AND make IS NOT NULL AND model IS NOT NULL
  GROUP BY make, model, fuel, year
), c AS (
SELECT t.id, t.source, t.url, t.price_eur, t.telefono_ok, t.make, t.model, g.n, g.med, upper(t.province) AS provincia,
       (upper(t.province) = ANY(%(seconde)s::text[])) AS seconda,
       -- 9/12 (P4): posti SEPARATI per le province "seconde" (Torino e dintorni, che hanno il loro giro): prima le
       -- auto di Torino prendevano i posti della Lombardia nello stesso LIMIT
       ROW_NUMBER() OVER (PARTITION BY (upper(t.province) = ANY(%(seconde)s::text[])) ORDER BY
         (t.price_eur > %(util)s) ASC,   -- 22/10: utilitarie per prime (BENZ_UTIL_PRIMA)
         -- 9/12 (P4, BENZ_ORDINE_MARGINE): le "esche" sotto il 55%% della mediana in fondo (non escluse), poi le auto
         -- viste nelle ultime 24 ore, poi il margine possibile piu' alto (mediana x 0,94 - prezzo - soglia del sito).
         -- Prima: prezzo/mediana dal piu' basso, cioe' le "troppo belle" (truffe, esche, danni) per prime e le auto
         -- vere tra l'80 e il 92%% della mediana per ultime (le prime tagliate)
         CASE WHEN %(ordine_nuovo)s THEN (t.price_eur < g.med * %(esca)s)::int ELSE 0 END ASC,
         CASE WHEN %(ordine_nuovo)s THEN (GREATEST(t.last_seen_at, t.last_checked_at) > now() - interval '24 hours')::int
              ELSE 0 END DESC,
         CASE WHEN %(ordine_nuovo)s THEN -(g.med * 0.94 - t.price_eur - ({soglia}))
              ELSE t.price_eur / g.med END ASC,
         t.id DESC) AS rn
FROM listings t
JOIN g ON g.make=t.make AND g.model=t.model AND g.fuel IS NOT DISTINCT FROM t.fuel AND g.year=t.year
WHERE t.status='attivo' AND upper(t.province) = ANY(%(prov)s)
  AND (%(tutti_carb)s OR t.fuel ILIKE 'benzina%%')   -- 23/10: con BENZ_TUTTI_CARB=1 tutte le alimentazioni (tetto diesel 30 per cento sul sito)
  AND t.price_eur BETWEEN %(pmin)s AND %(pmax)s AND t.year >= 2007
  AND (%(solo_privati)s = false OR t.seller_type = 'privato') AND coalesce(t.mileage_km, 0) <= %(kmmax)s
  AND (t.mileage_km IS NOT NULL OR NOT %(km_obblig)s) AND t.fuel IS NOT NULL   -- 12/11: scarti sicuri prima del LIMIT
  AND coalesce(t.damage_class,'') NOT IN ('grave','alto_rischio','medio')
  AND t.stage IS DISTINCT FROM 'approfondito'
  AND COALESCE(t.stage_reason, '') NOT IN ('doppione', 'truffa', 'prezzo_finto', 'dati_incoerenti')  -- 17/11
  AND COALESCE(t.stage_reason, '') NOT LIKE 'analisi_manuale%%'
  AND g.n >= 5 AND t.price_eur < g.med * %(soglia)s
  -- 9/12 (P4, BENZ_FRESCHE): solo auto viste o controllate nella finestra dell'elenco del sito (FRESCHEZZA_ORE):
  -- un annuncio non visto da giorni non puo' entrare nell'elenco e prendeva il posto di uno vivo
  AND (NOT %(fresche)s OR GREATEST(t.last_seen_at, t.last_checked_at) > now() - make_interval(hours => %(fresc_ore)s))
  AND (NOT %(solo_nuove)s OR NOT EXISTS (SELECT 1 FROM valutazioni_policy vp WHERE vp.listing_id = t.id
                                          AND vp.computed_at > now() - interval '3 days'))   -- 2/11: solo mai valutate di recente
  AND NOT {invariate}   -- 12/11: valutate da poco e invariate: il posto va alla prossima (scelta_candidate)
)
SELECT * FROM c WHERE rn <= CASE WHEN seconda THEN %(lim_seconde)s ELSE %(lim_prime)s END
ORDER BY seconda ASC, rn ASC
LIMIT %(lim)s"""


def _soglia_sql(col: str = "t.price_eur") -> str:
    """9/12 (P4): la soglia del sito (scovo.soglia, tabella SOGLIE_PV) come CASE SQL, solo per l'ORDINE delle candidate
    (margine possibile). Le regole non cambiano: la soglia vera la applica la valutazione come sempre."""
    from ..web import scovo
    if getattr(scovo, "POLICY_SITO", "pv2") == "pv2":
        fasce, op = scovo.SOGLIE_PV, "<"
    else:
        fasce, op = scovo.SOGLIE, "<="
    pezzi = [f"WHEN {col} {op} {int(lim)} THEN {int(m)}" for lim, m in fasce if lim < 10**9]
    ultimo = int(fasce[-1][1]) if fasce else 1500
    return ("CASE " + " ".join(pezzi) + f" ELSE {ultimo} END") if pezzi else str(ultimo)


def posti_separati_attivi() -> bool:
    """9/12 (P4): interruttore dei posti separati per le province "seconde" (BENZ_POSTI_SEPARATI=0 = un solo LIMIT)."""
    return os.environ.get("BENZ_POSTI_SEPARATI", "1") != "0"


def ordine_margine_attivo() -> bool:
    """9/12 (P4): interruttore dell'ordine per margine possibile (BENZ_ORDINE_MARGINE=0 = prezzo/mediana come prima)."""
    return os.environ.get("BENZ_ORDINE_MARGINE", "1") != "0"


def fresche_attive() -> bool:
    """9/12 (P4): interruttore del filtro di freschezza delle candidate (BENZ_FRESCHE=0 = come prima)."""
    return os.environ.get("BENZ_FRESCHE", "1") != "0"


def freschezza_ore() -> int:
    """Le ore della finestra dell'elenco del sito (scovo.LIST_SQL, FRESCHEZZA_ORE): solo lette."""
    try:
        return max(1, int(os.environ.get("FRESCHEZZA_ORE", "120")))
    except ValueError:
        return 120


def parametri_posti(province: list, tetto: int, sovra: float = 1.0) -> dict:
    """9/12 (P4): parametri SQL dei posti. Province "seconde" = BENZ_PROVINCE_SECONDE (le mette il giro della zona:
    Torino e dintorni, aggiunte con ZONA_TORINO) che sono tra le province del giro. Le seconde hanno al massimo
    BENZ_POSTI_SECONDE posti (default il 10% del tetto), le altre (la Lombardia) il resto: prima un solo LIMIT
    condiviso. Spento (o senza seconde): un solo gruppo con tutto il tetto, come prima."""
    lim = int(tetto * sovra)
    pv = {p.upper() for p in province}
    seconde = [p.strip().upper() for p in os.environ.get("BENZ_PROVINCE_SECONDE", "").split(",")
               if p.strip() and p.strip().upper() in pv] if posti_separati_attivi() else []
    if not seconde:
        return {"seconde": [], "lim_prime": lim, "lim_seconde": 0, "lim": lim, "tetto_prime": tetto, "tetto_seconde": 0}
    try:
        t_sec = int(os.environ.get("BENZ_POSTI_SECONDE") or round(tetto * 0.10))
    except ValueError:
        t_sec = round(tetto * 0.10)
    t_sec = max(0, min(tetto, t_sec))
    t_pri = tetto - t_sec
    return {"seconde": seconde, "lim_prime": int(t_pri * sovra), "lim_seconde": int(t_sec * sovra), "lim": lim,
            "tetto_prime": t_pri, "tetto_seconde": t_sec}


def parametri_ordine() -> dict:
    """9/12 (P4): parametri SQL di ordine e freschezza delle candidate."""
    try:
        esca = float(os.environ.get("BENZ_ESCA", "0.55"))
    except ValueError:
        esca = 0.55
    return {"ordine_nuovo": ordine_margine_attivo(), "esca": esca, "fresche": fresche_attive(),
            "fresc_ore": freschezza_ore()}


# 15/11 (ramo piu-auto, punto 1): COMMERCIANTI della fascia richiesta (sito_regole.tipo_venditore -> "comm_fascia",
# senza tetto) nelle province del sito (sito_regole.PROVINCE_100KM). Il giro della zona sceglieva solo privati
# (BENZ_SOLO_PRIVATI=1): questi commercianti erano letti e salvati ma valutati solo quando l'annuncio era nuovo (tempo
# reale) e mai più rivalutati; commercianti_top (app.py) prende solo i commercianti FUORI provincia di Milano.
# Stessa mediana, stessa soglia (BENZ_SOGLIA) e stessa condizione delle auto invariate dei privati; fascia richiesta
# presa da regole.ammissione (prezzo, km, carburanti, diesel dal); in più due filtri che il sito applica comunque
# dopo: niente prezzo "esca" (sotto il 70% della mediana; il sito scarta sotto il 75% di M) e niente
# promo/leasing segnati nei flag, niente commercianti esclusi (sito_regole.COMMERCIANTI_ESCLUSI). Quota SEPARATA (BENZ_COMM_FASCIA_MAX, 300): non
# toglie posti ai privati. BENZ_COMM_FASCIA=0 la spegne.
COMM_FASCIA_MAX = 300
COMM_FASCIA_ESCA = 0.70
COMM_FLAG_PROMO = ["leasing_o_rata", "prezzo_civetta", "importazione", "dati_incoerenti"]   # = app._FLAG_PROMO

COMM_FASCIA_SQL = """
WITH g AS (
  SELECT make, model, fuel, year, count(*) AS n, percentile_cont(.5) WITHIN GROUP (ORDER BY price_eur) AS med
  FROM listings
  WHERE price_eur BETWEEN 800 AND %(gmax)s AND year >= 2005 AND make IS NOT NULL AND model IS NOT NULL
  GROUP BY make, model, fuel, year
)
SELECT t.id, t.source, t.url, t.price_eur, t.telefono_ok, t.make, t.model, g.n, g.med
FROM listings t
JOIN g ON g.make=t.make AND g.model=t.model AND g.fuel IS NOT DISTINCT FROM t.fuel AND g.year=t.year
WHERE t.status='attivo' AND t.seller_type = 'commerciante' AND upper(t.province) = ANY(%(prov)s)
  AND t.price_eur >= %(pmin)s AND t.price_eur < %(fascia_prezzo)s
  AND t.mileage_km IS NOT NULL AND t.mileage_km < %(fascia_km)s AND t.year >= %(anno_min)s
  AND (lower(coalesce(t.fuel, '')) ~ %(carb_re)s OR (lower(coalesce(t.fuel, '')) LIKE '%%diesel%%' AND t.year >= %(diesel_dal)s))
  AND coalesce(t.damage_class,'') NOT IN ('grave','alto_rischio','medio')
  AND t.stage IS DISTINCT FROM 'approfondito'
  AND COALESCE(t.stage_reason, '') NOT IN ('doppione', 'truffa', 'prezzo_finto', 'dati_incoerenti')  -- 17/11
  AND COALESCE(t.stage_reason, '') NOT LIKE 'analisi_manuale%%'
  AND g.n >= 5 AND t.price_eur < g.med * %(soglia)s AND t.price_eur >= g.med * %(esca)s
  AND NOT (coalesce(t.price_flags, '{{}}'::text[]) && %(flag)s::text[])
  AND NOT ((coalesce(t.title,'') || ' ' || coalesce(t.description,'')) ~* %(nomi)s)
  AND NOT {invariate}
ORDER BY t.price_eur / g.med ASC
LIMIT %(lim)s"""


def comm_fascia_attiva() -> bool:
    return os.environ.get("BENZ_COMM_FASCIA", "1") == "1"


def comm_fascia_quota() -> int:
    try:
        return max(0, int(os.environ.get("BENZ_COMM_FASCIA_MAX") or COMM_FASCIA_MAX))
    except ValueError:
        return COMM_FASCIA_MAX


def comm_fascia_province(prov: list) -> list:
    """Solo le province del sito (Milano e dintorni): mai Torino, Ravenna o altre zone del giro."""
    from ..web.sito_regole import PROVINCE_100KM
    return [p for p in (x.strip().upper() for x in prov) if p in PROVINCE_100KM]


def comm_fascia_parametri(prov: list, pmin: int, soglia: float, gmax: int, lim: int) -> dict:
    """Parametri di COMM_FASCIA_SQL dalle regole del cliente (regole.ammissione): nessun valore nuovo."""
    from ..regole import regole
    rg = regole()
    a = rg.ammissione
    from ..web.sito_regole import nomi_esclusi_re       # stessa lista del sito (Loconte, Officine Mulino, ...)
    return {"prov": comm_fascia_province(prov), "pmin": max(int(pmin), 1), "fascia_prezzo": int(a.richiesta_prezzo_max),
            "fascia_km": int(a.richiesta_km_max), "anno_min": int(a.anno_min), "diesel_dal": int(a.richiesta_diesel_dal),
            "carb_re": "(" + "|".join(re.escape(c) for c in a.richiesta_carburanti) + ")", "soglia": float(soglia),
            "esca": COMM_FASCIA_ESCA, "flag": COMM_FLAG_PROMO, "nomi": nomi_esclusi_re(), "gmax": int(gmax),
            "lim": int(lim)}


def candidate_comm_fascia(conn, prov: list, pmin: int, soglia: float, gmax: int, st: Counter) -> list:
    """Commercianti della fascia richiesta da valutare in questo giro (quota separata). [] se spento o fuori zona."""
    from ..regole import regole
    if not comm_fascia_attiva() or not regole().fascia_richiesta:
        return []
    quota = comm_fascia_quota()
    par = comm_fascia_parametri(prov, pmin, soglia, gmax, 0)
    if quota <= 0 or not par["prov"]:
        return []
    from . import scelta_candidate as SC
    par.update(SC.parametri_invariate(), lim=int(quota * SC.sovra()))
    righe = conn.execute(COMM_FASCIA_SQL.format(invariate=SC.condizione_invariate(conn)), par).fetchall()
    st["comm_fascia_lette"] = len(righe)
    tenute = SC.filtra_sicuri(conn, [dict(r) for r in righe], quota, st)
    st["comm_fascia"] = len(tenute)
    return tenute


_RE_ANNO = [re.compile(p, re.I) for p in (
    r"immatricolat\w*\s*(?:il|nel|a|ad|in)?\s*(?:\d{1,2}\s*[/.-]\s*)?((?:19|20)\d{2})\b",
    r"\banno\s*(?:di\s*)?(?:immatricolazione)?\s*[:\-]?\s*((?:19|20)\d{2})\b",
    r"\b(?:0?[1-9]|1[0-2])\s*/\s*((?:19|20)\d{2})\b",
    r"\bdel\s+((?:19|20)\d{2})\b")]
_RE_ANNO_TIT = re.compile(r"\b((?:19[89]|20[0-2])\d)\b(?!\s*(?:cc|cm|km|kw|cv|euro|€|\.\d))", re.I)
_RE_KM = re.compile(r"\b(\d{1,3}(?:[.\s]\d{3})+|\d{4,6})\s*(?:km|chilometri)\b|\b(?:km|chilometri|chilometraggio)\s*(?:percorsi|reali|totali)?\s*[:.]?\s*(\d{1,3}(?:[.\s]\d{3})+|\d{4,6})\b", re.I)


def _anno_dal_testo(titolo: str, testo: str) -> int | None:
    import datetime as _dt
    hi = _dt.date.today().year
    for r in _RE_ANNO:
        m = r.search(testo or "")
        if m and 1985 <= int(m.group(1)) <= hi:
            return int(m.group(1))
    m = _RE_ANNO_TIT.search(titolo or "")
    if m and 1985 <= int(m.group(1)) <= hi:
        return int(m.group(1))
    return None


def _km_dal_testo(testo: str, anno) -> int | None:
    for m in _RE_KM.finditer(testo or ""):
        v = int(re.sub(r"\D", "", m.group(1) or m.group(2)))
        if 100 <= v <= 400000 and not (anno and abs(v - int(anno)) <= 3):
            return v
    return None


def completa_dati(conn, prov: list, pmax: int) -> list[int]:
    """2/11 (cliente: "si perdono auto nei calcoli"): anno o km mancanti (o anno scritto nei km) letti dal titolo e dal
    testo dell'annuncio, per le auto di privati della zona. Ritorna gli id corretti, da rivalutare."""
    rows = conn.execute(
        """SELECT id, title, description, version_raw, year, mileage_km FROM listings
           WHERE status='attivo' AND COALESCE(seller_type,'privato') <> 'commerciante' AND upper(province) = ANY(%s)
             AND price_eur BETWEEN 500 AND %s
             AND (year IS NULL OR mileage_km IS NULL OR (mileage_km BETWEEN 1990 AND 2035 AND abs(mileage_km - COALESCE(year,0)) <= 3))""",
        (prov, pmax)).fetchall()
    fatti = []
    for r in rows:
        tit = f"{r['title'] or ''} {r['version_raw'] or ''}"
        txt = f"{tit} {r['description'] or ''}"
        anno, km = r["year"], r["mileage_km"]
        nuovo = {}
        if anno is None:
            a = _anno_dal_testo(tit, txt)
            if a:
                nuovo["year"] = anno = a
        if km is None or (anno and 1990 <= km <= 2035 and abs(km - anno) <= 3):
            k = _km_dal_testo(txt, anno)
            if k:
                nuovo["mileage_km"] = k
        if nuovo:
            conn.execute("UPDATE listings SET " + ", ".join(f"{c}=%s" for c in nuovo) + " WHERE id=%s",
                         (*nuovo.values(), r["id"]))
            fatti.append(r["id"])
    conn.commit()
    log.warning("BENZ dati completati dal testo: %d su %d auto con anno/km mancanti", len(fatti), len(rows))
    return fatti


def regioni_zona(province: list) -> list[tuple[str, list]]:
    """Regioni di Subito da leggere per le province della zona (Lombardia sempre per prima)."""
    from .tempo_reale import REGIONI
    voluti = {p.upper() for p in province}
    return [(reg, [p for p in provs if p in voluti]) for reg, provs in REGIONI.items() if voluti & set(provs)]


def giro() -> dict:
    from ..db import connect
    from . import tempo_reale as tr
    from ..collectors.subito import SubitoCollector
    from ..collectors.autoscout import AutoScoutCollector
    st: Counter = Counter()
    global PMIN, PMAX, SOLO_P, PROVINCE_100
    PROVINCE_100 = [p.strip() for p in os.environ.get("BENZ_PROVINCE", ",".join(PROVINCE_100)).split(",") if p.strip()]
    PMIN, PMAX = int(os.environ.get("BENZ_MIN", "3000")), int(os.environ.get("BENZ_PMAX", "15000"))
    SOLO_P = os.environ.get("BENZ_SOLO_PRIVATI") == "1"
    # 21/10 sera (cliente): si raccolgono TUTTI gli annunci (anche concessionari) per la base prezzi del modello;
    # sul sito vanno comunque solo i privati (le candidate restano filtrate con SOLO_P)
    # 3/11 (studio 4, P2): nel giro della zona (ZONA_CRON) BENZ_RACCOLTA_TUTTI=1 di default: anche i commercianti
    # come confronti. Le candidate restano dei soli privati (SOLO_P in CANDIDATI_SQL).
    racc_p = SOLO_P and os.environ.get("BENZ_RACCOLTA_TUTTI", "1") != "1"
    # salvataggio a pacchetti: in memoria non resta mai più di un pacchetto di annunci (512 MB di memoria)
    with connect() as conn:
        from ..db import db_pieno
        if not racc_p and SOLO_P and db_pieno(conn):
            racc_p = True                      # database oltre CE_DB_MAX_GB: i commercianti (solo confronti) no
            st["commercianti_saltati_db_pieno"] = 1
        pacco: list = []

        def tieni(l, pmin=None, pmax=None) -> bool:
            """Filtro prima del salvataggio, con un contatore per ogni scarto (letti = salvati + scarti)."""
            if l.price_eur and (pmin or PMIN) <= l.price_eur <= (pmax or PMAX) \
                    and (not racc_p or l.seller_type == "privato"):
                return True
            st[f"letti:{l.source}"] += 1
            st["scarto:fuori_prezzo" if not (l.price_eur and (pmin or PMIN) <= l.price_eur <= (pmax or PMAX))
               else "scarto:commerciante"] += 1
            return False

        def salva(forza=False):
            if pacco and (forza or len(pacco) >= 150):
                INC.conta_ribassi(conn, pacco, st)           # 12/11: ribassi trovati da questo giro (riga INCREMENTALE)
                tr._salva(conn, pacco, st)
                tr.coda_dopo_lettura(conn, pacco, "zona", st)   # 9/12 (B2): privati da valutare in coda
                conn.commit()
                pacco.clear()

        solo_valuta = os.environ.get("BENZ_SOLO_VALUTA") == "1"   # annunci già raccolti: si passa subito alla scelta
        from . import incrementale as INC
        from datetime import datetime as _dt, timezone as _tz
        nome_giro = os.environ.get("BENZ_INCR_NOME", "zona_cron")
        inizio_giro = _dt.now(_tz.utc)
        from . import copertura_lettura as _CL        # 25/11: riga COPERTURA_LETTURA a fine lettura (solo conteggi)
        _misura = _CL.apri(nome_giro + (":incrementale" if os.environ.get("BENZ_INCREMENTALE") == "1" else ":completo"))
        # 2/11: prima di tutto le auto con anno/km mancanti: dati letti dal testo e subito rivalutate (pochi minuti)
        if os.environ.get("BENZ_SOLO_INSUFF") == "mai":
            try:
                subito_ids = completa_dati(conn, PROVINCE_100, PMAX)
                for i in range(0, len(subito_ids), 25):
                    tr.valuta_e_pubblica(conn, subito_ids[i:i + 25], st)
                    conn.commit()
                log.warning("BENZ dati completati rivalutate %d, pubblicate finora %d", len(subito_ids), st.get("pubblicate", 0))
            except Exception as e:
                conn.rollback()
                log.warning("BENZ dati completati (inizio) non riuscito: %s", str(e)[:200])
        # 12/11 (buchi della raccolta §0.1): lettura INCREMENTALE (BENZ_INCREMENTALE=1, deciso da collect.py: il giro
        # completo solo ogni ZC_COMPLETO_ORE ore): ogni ricerca si ferma a K pagine di fila già viste e invariate
        noti = None
        prec = INC.inizio_precedente(conn, nome_giro) if not solo_valuta else None
        if os.environ.get("BENZ_INCREMENTALE") == "1" and not solo_valuta and prec is None:
            log.warning("BENZ lettura incrementale: nessun giro precedente registrato per %s, giro completo", nome_giro)
        elif os.environ.get("BENZ_INCREMENTALE") == "1" and not solo_valuta:
            try:
                from ..zone import MILANO, TORINO
                # 12/11 revisione: "noto" = già nel database PRIMA dell'inizio del giro precedente (vedi Noti.carica)
                noti = INC.Noti.carica(conn, list(MILANO) + list(TORINO) + PROVINCE_100,
                                       rilevante=INC.zona_rilevante(PROVINCE_100, PMIN, PMAX), visti_prima_di=prec)
                conn.commit()
                st["lettura_incrementale"] = 1
                st["incr_noti"] = len(noti)
                completo_at = INC.inizio_precedente(conn, nome_giro, "completo")
                if completo_at is not None:   # per il controllo degli spariti AutoScout24 nel giro incrementale
                    st["incr_ore_dal_completo"] = int((inizio_giro - completo_at).total_seconds() // 3600) + 1
                log.warning("BENZ lettura incrementale: %d annunci già noti, fermata a %d pagine note di fila", len(noti), noti.k)
            except Exception as e:
                conn.rollback()
                noti = None
                log.warning("BENZ lettura incrementale non disponibile (giro completo): %s", str(e)[:200])
        # 1a. Subito: tutte le regioni della zona (3/11, studio 4 P3: prima solo la Lombardia, quindi Novara e
        # Piacenza, dentro i 100 km, non arrivavano mai da questo giro), dal più recente
        sub = SubitoCollector(proxy=os.environ.get("SCRAPER_PROXY") or None)
        sub.min_delay_s, sub.max_delay_s = 0.4, 0.9
        sub.noti = noti
        esito_as: dict = {}
        _es_as = {"esito": esito_as}         # 12/11 ricontrollo: fasce AutoScout24 bloccate o incomplete
        n = 0
        for reg, provs in regioni_zona(PROVINCE_100):
            try:
                for l in ([] if solo_valuta else sub.search_recenti(reg, provs, os.environ.get("BENZ_DAL", "2026-08-01 00:00"),
                                            max_pages=int(os.environ.get("BENZ_SUB_PAGINE", "300")) if reg == "lombardia"
                                            else int(os.environ.get("BENZ_SUB_PAGINE_ALTRE", "60")))):
                    if tieni(l):
                        pacco.append(l); n += 1
                        salva()
            except Exception as e:
                log.warning("BENZ subito %s: %s", reg, str(e)[:200])
                st["lettura_errori"] += 1
            salva(True)
        # 1a-bis (21/10 sera, cliente: "tutti gli annunci del mercato, solo privati, a benzina"): raccolta profonda
        # di Subito provincia per provincia e fascia di prezzo per fascia (la ricerca per data si ferma prima),
        # in Lombardia, Piemonte ed Emilia entro il raggio
        if not solo_valuta and os.environ.get("BENZ_SUB_PROFONDA") == "1" and noti is None:   # 12/11: solo nel completo
            passo = int(os.environ.get("BENZ_SUB_PASSO", "500"))
            fasce = [(a, min(a + passo, PMAX)) for a in range(PMIN, PMAX, passo)]
            regioni = [(4, ["MI", "MB", "VA", "CO", "LC", "BG", "LO", "PV", "CR", "BS", "SO", "MN"]),
                       (2, ["NO", "VB", "VC", "BI", "AL", "AT", "TO", "CN"]), (8, ["PC", "PR", "RE"]),
                       (int(os.environ.get("SUBITO_CODICE_LIGURIA", "3")), ["GE"])]   # 23/10: zona 150 km del sito
            for reg, provs in regioni:
                provs = [p for p in provs if p in PROVINCE_100]
                if not provs:
                    continue
                try:
                    for l in sub._deep({"price_bands": fasce, "band_pages": int(os.environ.get("BENZ_SUB_PAG_FASCIA", "30"))},
                                       set(provs), reg, 100):
                        if tieni(l) and (os.environ.get("BENZ_TUTTI_CARB", "1") == "1" or "benzina" in (l.fuel or "").lower()):
                            pacco.append(l); n += 1
                            salva()
                except Exception as e:
                    log.warning("BENZ subito profonda regione %s: %s", reg, str(e)[:200])
                    st["lettura_errori"] += 1
                salva(True)
                log.warning("BENZ subito profonda regione %s: letti finora %d", reg, n)
        st["letti_subito"] = n
        log.warning("BENZ subito letti %d (%d-%d €)", n, PMIN, PMAX)
        # 1b. AutoScout24: entro 100 km da Milano, a fasce di 500 €, più fasce insieme
        # (12/11: in lettura incrementale fasce larghe ZC_INCR_PASSO: si leggono solo le prime pagine di ognuna)
        passo_as = int(os.environ.get("BENZ_PASSO", "500"))
        if noti is not None:
            from .incrementale import passo_as as _passo_incr
            passo_as = max(passo_as, _passo_incr())
        from .lusso import bande_parallele
        # 15/11 (revisione): BENZ_SALTA_AUTOSCOUT=1 (giro di Torino dopo la zona): niente AutoScout24 (già letto dalla
        # zona), Subito sì (recenti, profonda nel completo, focus Subito)
        salta_as = solo_valuta or os.environ.get("BENZ_SALTA_AUTOSCOUT") == "1"
        if salta_as and not solo_valuta:
            st["autoscout_saltato"] = 1
        os.environ["AUTOSCOUT_CAP"], os.environ["AUTOSCOUT_RAGGIO"] = os.environ.get("BENZ_CAP", "20121"), os.environ.get("BENZ_RAGGIO", "100")   # 28/10: BENZ_CAP (es. 24064 Grumello)
        os.environ.pop("PASSI_JOB", None)
        n = 0
        try:
            for l in ([] if salta_as else bande_parallele(PMIN, PMAX, passo_as, [("P", "privato")] if racc_p else [("P", "privato"), ("D", "commerciante")], workers=int(os.environ.get("BENZ_PARALLELI", "4")), **({"noti": noti} if noti is not None else {}), **_es_as)):
                pacco.append(l); n += 1
                salva()
        except Exception as e:
            log.warning("BENZ autoscout: %s", str(e)[:200])
            st["lettura_errori"] += 1
        salva(True)
        # 31/10 (cliente: "più a fondo sul mercato, senza cambiare regole"): Milano + 130 km non copre tutta la zona
        # (Mantova e la bassa bresciana sono oltre): ricerche AutoScout24 in più da altri centri (BENZ_CAP_EXTRA,
        # "cap:raggio,..."). Stesse fasce, stessi venditori; gli annunci fuori zona vengono comunque scartati al salvataggio.
        for voce in [v.strip() for v in os.environ.get("BENZ_CAP_EXTRA", "").split(",") if ":" in v]:
            cap, rag = voce.split(":", 1)
            os.environ["AUTOSCOUT_CAP"], os.environ["AUTOSCOUT_RAGGIO"] = cap.strip(), rag.strip()
            n0 = n
            try:
                for l in ([] if salta_as else bande_parallele(PMIN, PMAX, passo_as, [("P", "privato")] if racc_p else [("P", "privato"), ("D", "commerciante")], workers=int(os.environ.get("BENZ_PARALLELI", "4")), **({"noti": noti} if noti is not None else {}), **_es_as)):
                    pacco.append(l); n += 1
                    salva()
            except Exception as e:
                log.warning("BENZ autoscout %s: %s", voce, str(e)[:200])
                st["lettura_errori"] += 1
            salva(True)
            st[f"letti_autoscout_{cap.strip()}"] = n - n0
            log.warning("BENZ autoscout centro %s letti %d", voce, n - n0)
        st["letti_autoscout"] = n
        log.warning("BENZ autoscout letti %d", n)
        # 2/11 (cliente: "concentra gli scraper sulle auto che ti ho detto"): giro mirato sulle BENZINA economiche con pochi
        # km (BENZ_FOCUS=1): AutoScout24 solo benzina, fino a FOCUS_KM km, fasce di prezzo strette (più pagine lette),
        # raggio FOCUS_RAGGIO da Sesto; poi Subito profondo nelle stesse fasce. Solo privati. Le regole di margine non cambiano.
        if not solo_valuta and os.environ.get("BENZ_FOCUS") == "1":
            # 2/11: senza FOCUS_* espliciti segue il giro (BENZ_PMAX fino a 30.000, BENZ_KM_MAX, BENZ_TUTTI_CARB)
            fmin = int(os.environ.get("FOCUS_MIN", "1000"))
            fmax = int(os.environ.get("FOCUS_MAX") or min(PMAX, 30000))
            fkm = int(os.environ.get("FOCUS_KM") or os.environ.get("BENZ_KM_MAX") or "100000")
            if "FOCUS_CARB" not in os.environ:
                os.environ["FOCUS_CARB"] = "" if os.environ.get("BENZ_TUTTI_CARB", "1") == "1" else "B"
            salvati = {k: os.environ.get(k) for k in ("AUTOSCOUT_CAP", "AUTOSCOUT_RAGGIO", "AUTOSCOUT_KM_MAX", "AUTOSCOUT_CARB", "PASSI_JOB")}
            os.environ.update({"AUTOSCOUT_CAP": os.environ.get("FOCUS_CAP", "20099"), "AUTOSCOUT_RAGGIO": os.environ.get("FOCUS_RAGGIO", "200"),
                               "AUTOSCOUT_KM_MAX": str(fkm), "AUTOSCOUT_CARB": os.environ.get("FOCUS_CARB", "B"),
                               "PASSI_JOB": "focus:" + time.strftime("%Y%m%d") + str(int(time.strftime("%H")) // 6)})
            nf = 0
            try:
                for l in ([] if salta_as else bande_parallele(fmin, fmax, passo_as if noti is not None else int(os.environ.get("FOCUS_PASSO", "250")),
                                         [("P", "privato")], workers=int(os.environ.get("BENZ_PARALLELI", "3")), **({"noti": noti} if noti is not None else {}), **_es_as)):
                    pacco.append(l); nf += 1
                    salva()
            except Exception as e:
                log.warning("BENZ focus autoscout: %s", str(e)[:200])
                st["lettura_errori"] += 1
            salva(True)
            st["focus_autoscout"] = nf
            log.warning("BENZ focus AutoScout benzina %d-%d €, <= %d km: letti %d", fmin, fmax, fkm, nf)
            ns = 0
            if os.environ.get("FOCUS_SUBITO", "1") == "1" and noti is None:      # 12/11: Subito profondo solo nel completo
                passo_s = int(os.environ.get("FOCUS_SUB_PASSO", "500"))
                fasce = [(a, min(a + passo_s, fmax)) for a in range(fmin, fmax, passo_s)]
                regioni = [(4, ["MI", "MB", "VA", "CO", "LC", "BG", "LO", "PV", "CR", "BS", "SO", "MN"]),
                           (2, ["NO", "VB", "VC", "BI", "AL", "AT", "TO", "CN"]), (8, ["PC", "PR", "RE", "MO"]),
                           (int(os.environ.get("SUBITO_CODICE_LIGURIA", "3")), ["GE", "SV", "SP"])]
                for reg, provs in regioni:
                    provs = [p for p in provs if p in PROVINCE_100]
                    if not provs:
                        continue
                    try:
                        for l in sub._deep({"price_bands": fasce, "band_pages": int(os.environ.get("FOCUS_SUB_PAGINE", "20"))},
                                           set(provs), reg, 100):
                            if (l.seller_type == "privato" and (os.environ.get("FOCUS_CARB", "B") == "" or "benzina" in (l.fuel or "").lower())
                                    and (l.mileage_km or 0) <= fkm and l.price_eur and fmin <= l.price_eur <= fmax):
                                pacco.append(l); ns += 1
                                salva()
                    except Exception as e:
                        log.warning("BENZ focus subito regione %s: %s", reg, str(e)[:200])
                        st["lettura_errori"] += 1
                    salva(True)
            st["focus_subito"] = ns
            log.warning("BENZ focus Subito benzina: tenuti %d", ns)
            for k, v in salvati.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

        if not solo_valuta:
            _CL.chiudi(_misura, nuovi={f: int(st.get(f + ":nuovo", 0)) for f in ("subito", "autoscout24")},
                       extra={"letture_con_errori": int(st.get("lettura_errori", 0)) + int(getattr(sub, "errori", 0) or 0)
                              + int(esito_as.get("fasce_non_complete", 0))})
        if noti is not None:
            st.update({f"incr_{k}": v for k, v in noti.stats.items()})
        st["lettura_errori"] += int(getattr(sub, "errori", 0) or 0) + int(esito_as.get("fasce_non_complete", 0))
        if not st["lettura_errori"]:
            del st["lettura_errori"]
        if not solo_valuta and st.get("lettura_errori"):
            # 12/11 ricontrollo: lettura con errori o blocchi: il "già visto" NON avanza (il prossimo giro rilegge da qui)
            log.warning("INCREMENTALE inizio del giro non salvato: %d letture con errori o blocchi", st["lettura_errori"])
        elif not solo_valuta:
            # 12/11 revisione: l'inizio di questo giro diventa il "già visto" del prossimo, solo a lettura finita
            INC.segna_inizio(conn, nome_giro, inizio_giro)
            if noti is None:
                INC.segna_inizio(conn, nome_giro, inizio_giro, "completo")
            log.warning("INCREMENTALE %s", json.dumps({"giro": nome_giro, "modo": "incrementale" if noti is not None else "completo",
                                                       "ribassi": st.get("ribassi", 0),
                                                       "minuti_lettura": round((_dt.now(_tz.utc) - inizio_giro).total_seconds() / 60),
                                                       **{k: v for k, v in st.items() if k.startswith("incr_")}}))
        sub.noti = noti = None
        # 2. candidate: benzina, provincia di Milano, molto sotto il prezzo delle auto uguali
        conn.execute("SET statement_timeout = '900s'")
        # 12/11 (buchi della raccolta §3.1): scarti sicuri e auto invariate fuori PRIMA del tetto (scelta_candidate)
        from . import scelta_candidate as SC
        tetto = int(os.environ.get("BENZ_MAX", "500"))
        posti = parametri_posti(PROVINCE_100, tetto, SC.sovra())        # 9/12 (P4): posti separati per Torino
        cand = conn.execute(CANDIDATI_SQL.format(invariate=SC.condizione_invariate(conn), soglia=_soglia_sql()), {
                                            **SC.parametri_invariate(), "km_obblig": SC.km_obbligatori(),
                                            **{k: v for k, v in posti.items() if not k.startswith("tetto_")},
                                            **parametri_ordine(),
                                            "prov": PROVINCE_100, "soglia": float(os.environ.get("BENZ_SOGLIA", "0.85")),
                                            "pmin": PMIN, "pmax": PMAX, "solo_privati": SOLO_P,
                                            "gmax": int(os.environ.get("BENZ_G_MAX", "60000")),
                                            "util": int(os.environ.get("BENZ_UTIL_PRIMA", "1000000")),
                                            "tutti_carb": os.environ.get("BENZ_TUTTI_CARB", "1") == "1",
                                            "kmmax": km_max_scelta(),
                                            "solo_nuove": os.environ.get("BENZ_SOLO_NUOVE") == "1"}).fetchall()
        st["candidate_lette"] = len(cand)
        if posti["seconde"]:
            # 9/12 (P4): scarti sicuri e tetto separati: la Lombardia tiene i suoi posti anche se Torino ne ha di piu'
            prime = [r for r in cand if not r.get("seconda")]
            sec = [r for r in cand if r.get("seconda")]
            st["candidate_lette_seconde"] = len(sec)
            cand = SC.filtra_sicuri(conn, prime, posti["tetto_prime"], st) + \
                SC.filtra_sicuri(conn, sec, posti["tetto_seconde"], st)
            st["candidate_seconde"] = sum(1 for r in cand if r.get("seconda"))
        else:
            cand = SC.filtra_sicuri(conn, cand, tetto, st)
        # 15/11 (punto 1): commercianti della fascia richiesta nelle province del sito, quota separata (vedi sopra)
        if SOLO_P and not solo_valuta and comm_fascia_attiva():
            try:
                gia = {r["id"] for r in cand}
                comm = candidate_comm_fascia(conn, PROVINCE_100, PMIN, float(os.environ.get("BENZ_SOGLIA", "0.85")),
                                             int(os.environ.get("BENZ_G_MAX", "60000")), st)
                cand = list(cand) + [r for r in comm if r["id"] not in gia]
                log.warning("BENZ commercianti fascia richiesta da valutare: %d (lette %d)", st.get("comm_fascia", 0),
                            st.get("comm_fascia_lette", 0))
            except Exception as e:
                conn.rollback()
                conn.execute("SET statement_timeout = '900s'")
                log.warning("BENZ commercianti fascia richiesta non letti: %s", str(e)[:200])
        # 1/11 (cliente: "il software può fare di più"): le auto della zona che hanno CAMBIATO PREZZO nelle ultime ore
        # (di solito un ribasso) si rivalutano subito in questo giro, anche se non sono tra le prime BENZ_MAX candidate
        if os.environ.get("BENZ_CAMBI_PREZZO", "1") == "1":
            try:
                gia = {r["id"] for r in cand}
                # 12/11 (§3.2): tutti i cambi letti, poi in ordine (ribassi grandi e auto vicine alla soglia per prime)
                # 15/11 (punto 6): finestra almeno dall'inizio del giro precedente (prec, letto prima della lettura)
                prec_c = prec if prec is not None else INC.inizio_precedente(conn, nome_giro)
                ore_c = SC.finestra_cambi(int(os.environ.get("BENZ_CAMBI_ORE", "8")), prec_c)
                st["cambi_finestra_ore"] = ore_c
                cambi = SC.cambi_prezzo(conn, PROVINCE_100, PMAX, km_max_scelta(),
                                        os.environ.get("BENZ_TUTTI_CARB", "1") == "1",
                                        ore_c,
                                        int(os.environ.get("BENZ_CAMBI_MAX", "1500")), st)
                nuovi_c = [r for r in cambi if r["id"] not in gia]
                cand = nuovi_c + list(cand)
                st["cambi_prezzo"] = len(cambi)
                st["cambi_prezzo_aggiunti"] = len(nuovi_c)
                log.warning("BENZ cambi di prezzo nelle ultime ore: %d (aggiunti alle candidate %d)", len(cambi), len(nuovi_c))
            except Exception as e:
                conn.rollback()
                log.warning("BENZ cambi di prezzo non letti: %s", str(e)[:200])
        # 1/11 (cliente: "prendi le auto con il super prezzo e verifica se sono davvero opportunità"): le auto di
        # privati della zona che AutoScout24 giudica "super prezzo" o "prezzo molto basso" e che il nostro calcolo non ha
        # mai valutato (erano 2.572 + 525) passano sempre dal calcolo prudente. Decidono le nostre regole, non AutoScout.
        if os.environ.get("BENZ_AS24_TOP", "1") == "1":
            try:
                gia = {r["id"] for r in cand}
                top = conn.execute(
                    """SELECT t.id, t.source, t.url, t.price_eur, t.telefono_ok, t.make, t.model, NULL::int AS n, NULL::float AS med
                       FROM listings t
                       WHERE t.source = 'autoscout24' AND t.status = 'attivo' AND t.seller_type = 'privato'
                         AND upper(t.province) = ANY(%(prov)s)
                         AND (t.price_flags && ARRAY['as24_prezzo:top-price', 'as24_prezzo:toolow-price']::text[])
                         AND t.price_eur BETWEEN 1000 AND %(pmax)s AND coalesce(t.year, 2007) >= 2007
                         AND coalesce(t.mileage_km, 0) <= %(kmmax)s
                         AND (%(tutti_carb)s OR t.fuel ILIKE 'benzina%%')
                         AND coalesce(t.damage_class,'') NOT IN ('grave','alto_rischio','medio')
                         AND t.stage IS DISTINCT FROM 'approfondito'
                         AND COALESCE(t.stage_reason, '') NOT IN ('doppione', 'truffa', 'prezzo_finto', 'dati_incoerenti')  -- 17/11
                         AND COALESCE(t.stage_reason, '') NOT LIKE 'analisi_manuale%%'
                         AND NOT EXISTS (SELECT 1 FROM valutazioni_policy vp WHERE vp.listing_id = t.id
                                         AND vp.computed_at > t.last_seen_at - interval '3 days')
                       ORDER BY t.first_seen_at DESC
                       LIMIT %(lim)s""",
                    {"prov": PROVINCE_100, "pmax": PMAX, "lim": int(os.environ.get("BENZ_AS24_MAX", "1500")),
                     "kmmax": km_max_scelta(), "tutti_carb": os.environ.get("BENZ_TUTTI_CARB", "1") == "1"}).fetchall()
                agg = [r for r in top if r["id"] not in gia]
                cand = agg + list(cand)
                st["as24_super_prezzo"] = len(top)
                st["as24_super_prezzo_aggiunte"] = len(agg)
                log.warning("BENZ AutoScout 'super prezzo' mai valutate: %d (aggiunte %d)", len(top), len(agg))
            except Exception as e:
                conn.rollback()
                log.warning("BENZ super prezzo non lette: %s", str(e)[:200])
        # 2/11 (cliente: "confronti allargati"): BENZ_SOLO_INSUFF=1 rivaluta SOLO le auto della zona rimaste in
        # "dati insufficienti" (ultima valutazione), ora che la policy ammette i confronti ampliati (anno ±2, km ±30.000)
        if os.environ.get("BENZ_SOLO_INSUFF") == "1":
            try:
                cand = conn.execute(
                    """SELECT t.id, t.source, t.url, t.price_eur, t.telefono_ok, t.make, t.model, NULL::int AS n, NULL::float AS med
                       FROM listings t
                       JOIN LATERAL (SELECT categoria FROM valutazioni_policy vp WHERE vp.listing_id = t.id
                                     ORDER BY computed_at DESC LIMIT 1) v ON true
                       WHERE v.categoria = 'dati_insufficienti' AND t.status = 'attivo' AND t.seller_type = 'privato'
                         AND upper(t.province) = ANY(%(prov)s) AND t.price_eur BETWEEN %(pmin)s AND %(pmax)s
                         AND coalesce(t.year, 2007) >= 2007 AND coalesce(t.mileage_km, 0) <= %(kmmax)s
                         AND (%(tutti_carb)s OR t.fuel ILIKE 'benzina%%')
                         AND coalesce(t.damage_class,'') NOT IN ('grave','alto_rischio','medio')
                       ORDER BY t.price_eur ASC LIMIT %(lim)s""",
                    {"prov": PROVINCE_100, "pmin": PMIN, "pmax": PMAX, "lim": int(os.environ.get("BENZ_MAX", "2000")),
                     "kmmax": km_max_scelta(),
                     "tutti_carb": os.environ.get("BENZ_TUTTI_CARB", "1") == "1"}).fetchall()
                log.warning("BENZ dati insufficienti da rivalutare con i confronti ampliati: %d", len(cand))
            except Exception as e:
                conn.rollback()
                log.warning("BENZ dati insufficienti non letti: %s", str(e)[:200])
        # 2/11 (cliente: "100 auto benzina sotto 10k da privati"): BENZ_SOLO_INSUFF=mai valuta TUTTE le auto della zona
        # mai valutate (erano 3.436 benzina <=10k <=100k km), senza il pre-filtro sul prezzo mediano. Niente Facebook.
        if os.environ.get("BENZ_SOLO_INSUFF") == "mai":
            try:
                corretti = completa_dati(conn, PROVINCE_100, PMAX)
            except Exception as e:
                conn.rollback(); corretti = []
                log.warning("BENZ dati completati non riuscito: %s", str(e)[:200])
            try:
                cand = conn.execute(
                    """SELECT t.id, t.source, t.url, t.price_eur, t.telefono_ok, t.make, t.model, NULL::int AS n, NULL::float AS med
                       FROM listings t
                       WHERE (NOT EXISTS (SELECT 1 FROM valutazioni_policy vp WHERE vp.listing_id = t.id) OR t.id = ANY(%(corr)s))
                         AND t.status = 'attivo' AND COALESCE(t.seller_type, 'privato') <> 'commerciante'
                         AND t.source IN ('subito', 'autoscout24')
                         AND upper(t.province) = ANY(%(prov)s) AND t.price_eur BETWEEN %(pmin)s AND %(pmax)s
                         AND coalesce(t.mileage_km, 0) <= %(kmmax)s
                         AND (%(tutti_carb)s OR t.fuel ILIKE '%%benzin%%')
                         AND coalesce(t.damage_class,'') NOT IN ('grave','alto_rischio','medio')
                       ORDER BY (t.id = ANY(%(corr)s)) DESC, t.last_seen_at DESC NULLS LAST LIMIT %(lim)s""",
                    {"prov": PROVINCE_100, "pmin": PMIN, "pmax": PMAX, "lim": int(os.environ.get("BENZ_MAX", "4000")), "corr": corretti,
                     "kmmax": km_max_scelta(),
                     "tutti_carb": os.environ.get("BENZ_TUTTI_CARB", "1") == "1"}).fetchall()
                log.warning("BENZ mai valutate da valutare: %d", len(cand))
            except Exception as e:
                conn.rollback()
                log.warning("BENZ mai valutate non lette: %s", str(e)[:200])
        conn.execute("SET statement_timeout = 0")
        st["candidate"] = len(cand)
        log.warning("BENZ candidate %d", len(cand))
        # 3. numero del venditore sugli annunci AutoScout24 non ancora controllati
        from concurrent.futures import ThreadPoolExecutor
        da_fare = [r for r in cand if r["source"] == "autoscout24" and r["telefono_ok"] is None]

        def numero(r):
            cl = tr._client_as()
            stato, det = tr._as_dettaglio(cl, r["url"])
            return r["id"], stato, (tr.telefono_autoscout(det) if det is not None else None)

        with ThreadPoolExecutor(int(os.environ.get("BENZ_TEL_PARALLELI", "6"))) as ex:
            for lid, stato, tel in ex.map(numero, da_fare):
                if stato == "scomparso":
                    st["autoscout_sparite"] += 1
                elif tel is not None:             # 3/11: mai più NULL su un valore già noto
                    tr.salva_telefono(conn, lid, tel, controllato=True)
                    st[f"autoscout_telefono_{tel}"] += 1
        conn.commit()
        # 4. valutazione prudente e pubblicazione
        # 28/10: a pezzi (stessa marca/modello insieme), memoria liberata a ogni pezzo: con 1.500 candidate
        # in un colpo solo il web (512 MB) andava fuori memoria e ripartiva da capo
        import gc
        cand = sorted(cand, key=lambda r: (str(r.get("make") or ""), str(r.get("model") or "")))
        ids = [r["id"] for r in cand]
        del cand
        pezzo = int(os.environ.get("BENZ_VAL_PEZZO", "0")) or len(ids) or 1
        for i in range(0, len(ids), pezzo):
            tr.valuta_e_pubblica(conn, ids[i:i + pezzo], st)
            conn.commit()
            gc.collect()
            if pezzo < len(ids):
                log.warning("BENZ valutate %d/%d, pubblicate finora %d", min(i + pezzo, len(ids)), len(ids), st.get("pubblicate", 0))
    from .collect import riepilogo_scarti
    log.warning("RACCOLTA_SCARTI zona %s", json.dumps(riepilogo_scarti(st)))
    log.warning("BENZ_FINE %s", json.dumps(dict(st)))
    return dict(st)
