"""Raccolta: esegue i collettori, pulisce, salva, registra lo storico.

Uso:
    python -m dealfinder.pipeline.collect opportunita   # zona Milano, ≤ 20.000 €
    python -m dealfinder.pipeline.collect mercato       # base di mercato, zona ampia
    python -m dealfinder.pipeline.collect facebook      # Facebook Marketplace via Bright Data
"""
from __future__ import annotations

import json
import logging
import os
import time
import re
import sys
from collections import Counter

from ..collectors.brightdata import BrightDataFacebookCollector
from ..collectors.subito import SubitoCollector
from ..config import settings
from ..core.normalize import normalize_fields
from ..db import connect, log_job, mark_disappeared, upsert_listing

log = logging.getLogger("collect")


def _recent_facebook() -> bool:
    """Facebook raccolto da poco? Contano solo i giri che hanno davvero portato annunci
    (un giro vuoto per credito finito non deve bloccare la ripresa)."""
    if os.environ.get("FB_FORZA") == "1":
        return False                     # raccolta voluta adesso (es. fb_grande su richiesta)
    from .ciclo import facebook_due
    return not facebook_due(max(1, int(os.environ.get("FACEBOOK_ORE", "23")) - 1))


def _backfill_done() -> bool:
    with connect() as conn:
        row = conn.execute("SELECT 1 FROM job_runs WHERE job='collect:fb_backfill:v2' AND ((ok AND started_at > now() - "
                           "interval '30 days') OR (finished_at IS NULL AND started_at > now() - interval '6 hours')) LIMIT 1").fetchone()
    return bool(row)


def _backfill_running() -> bool:
    with connect() as conn:
        row = conn.execute("SELECT 1 FROM job_runs WHERE job LIKE 'collect:fb_backfill%%' AND finished_at IS NULL "
                           "AND started_at > now() - interval '6 hours' LIMIT 1").fetchone()
    return bool(row)


class _ReadyImporter(BrightDataFacebookCollector):
    """Importa i lotti Facebook già pronti su Bright Data (avviati da un altro giro): nessuna nuova spesa."""

    def search(self, query: dict):
        if not self.configured():
            return
        sids = self.ready_snapshots(hours=int(os.environ.get("FB_IMPORTA_ORE", "48")))
        with connect() as conn:
            done = {r["sid"] for r in conn.execute("SELECT sid FROM fb_snapshots WHERE sid = ANY(%s)",
                                                   (sids,)).fetchall()} if sids else set()
        sids = [s for s in sids if s not in done]
        log.info("Facebook: %d lotti pronti da importare (%d già importati)", len(sids), len(done))
        yield from self.collect_snapshots(sids, query.get("max_price", 20_000), max_minutes=5)


def doppione_altro_sito(conn, l, lid) -> bool:
    """Stessa auto già presa da un altro sito (stessa marca, modello, anno, km e prezzo vicini):
    l'annuncio di AutoScout24 resta solo come dato di mercato, così sul sito non compare due volte."""
    if not (l.make and l.model and l.year and l.mileage_km is not None and l.price_eur):
        return False
    if os.environ.get("DOPPIONE_STRETTO", "1") == "1":
        # 12/11 (buchi della raccolta §3.7): il 43% dei nuovi AutoScout24 del tempo reale risultava "doppione" e saltava
        # la valutazione: con ~160.000 Subito attivi una Panda/500/Golf dello stesso anno, km ±1.500 e prezzo ±7% si
        # trova quasi sempre. Ora la stessa auto deve avere anche lo stesso carburante e cambio (se noti da tutte e
        # due le parti), la stessa regione (se nota) e km ±DOPPIONE_KM (500): lo stesso venditore scrive gli stessi km.
        dk = int(os.environ.get("DOPPIONE_KM", "500"))
        # 12/11 revisione: carburante e cambio normalizzati come nel database; per il luogo basta la stessa regione
        # (il CAP di AutoScout24 e il comune di Subito possono dare province vicine diverse)
        from ..core.normalize import PROVINCE_REGION, norm_fuel, norm_gearbox
        pv = (l.province or "").upper() or None
        reg = PROVINCE_REGION.get(pv) if pv else None
        stesse = sorted(p for p, r in PROVINCE_REGION.items() if r == reg) if reg else ([pv] if pv else None)
        row = conn.execute(
            """SELECT id FROM listings WHERE source <> 'autoscout24' AND status='attivo' AND make=%(make)s AND model=%(model)s
                 AND year=%(year)s AND mileage_km BETWEEN %(km0)s AND %(km1)s AND price_eur BETWEEN %(p0)s AND %(p1)s
                 AND (%(fuel)s::text IS NULL OR fuel IS NULL OR lower(fuel) = lower(%(fuel)s::text))
                 AND (%(gear)s::text IS NULL OR gearbox IS NULL OR lower(gearbox) = lower(%(gear)s::text))
                 AND (%(senza_prov)s OR province IS NULL OR upper(province) = ANY(%(prov)s))
               LIMIT 1""",
            {"make": l.make, "model": l.model, "year": l.year, "km0": l.mileage_km - dk, "km1": l.mileage_km + dk,
             "p0": int(l.price_eur * 0.93) - 200, "p1": int(l.price_eur * 1.07) + 200, "fuel": norm_fuel(l.fuel) or None,
             "gear": norm_gearbox(l.gearbox) or None, "senza_prov": not stesse, "prov": stesse or [""]}).fetchone()
    else:
        row = conn.execute(
            """SELECT id FROM listings WHERE source <> 'autoscout24' AND status='attivo' AND make=%s AND model=%s
                 AND year=%s AND mileage_km BETWEEN %s AND %s AND price_eur BETWEEN %s AND %s LIMIT 1""",
            (l.make, l.model, l.year, l.mileage_km - 1500, l.mileage_km + 1500,
             int(l.price_eur * 0.93) - 200, int(l.price_eur * 1.07) + 200)).fetchone()
    if not row:
        return False
    conn.execute("UPDATE listings SET stage='scartato', stage_reason='doppione' WHERE id=%s", (lid,))
    return True


from ..zone import tutte as _zone_tutte
ZONA = set(_zone_tutte())


class _Parole:
    """Adattatore: ricerca per parole su Subito come se fosse un collettore."""
    def __init__(self, sub, parole, bands):
        self.sub, self.parole, self.bands = sub, parole, bands
        self.source = "subito"

    def search(self, query):
        regione = os.environ.get("INC_REGIONE", "4") if os.environ.get("INC_MILANO") == "1" else None   # 4 = Lombardia
        yield from self.sub.search_parole(self.parole, self.bands, int(os.environ.get("INCIDENTATE_PAGINE", "50")),
                                          regione=regione)


class _Centri:
    """Stessa ricerca AutoScout24 ripetuta attorno a più città (CAP + raggio); i doppioni li salta il collettore."""
    def __init__(self, asc, centri, query):
        self.asc, self.centri, self.query = asc, centri, query
        self.source = asc.source

    @property
    def stop(self):
        return self.asc.stop

    @stop.setter
    def stop(self, v):
        self.asc.stop = v

    def search(self, _query):
        for cap, km in self.centri:
            if self.asc.stop or self.asc.blocked:
                break
            os.environ["AUTOSCOUT_CAP"], os.environ["AUTOSCOUT_RAGGIO"] = cap, km
            log.info("as5k: centro %s, raggio %s km", cap, km)
            yield from self.asc.search_massiva(self.query)


def _norm_city(c: str | None) -> str:
    import unicodedata
    c = unicodedata.normalize("NFKD", str(c or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]", "", c.split(",")[0])


def collector_is_fb(sources) -> bool:
    return any(getattr(c, "source", "") in ("facebook", "autoscout24") for c, _ in sources)


def city_provinces(conn) -> dict:
    """Comune -> provincia, imparato dagli annunci di Subito (che hanno sempre la provincia)."""
    rows = conn.execute("SELECT city, province, count(*) AS n FROM listings WHERE source='subito' "
                        "AND city IS NOT NULL AND province IS NOT NULL GROUP BY 1,2").fetchall()
    best: dict = {}
    for r in rows:
        k = _norm_city(r["city"])
        if k and r["n"] > best.get(k, ("", 0))[1]:
            best[k] = (r["province"], r["n"])
    out = {k: v[0] for k, v in best.items()}
    out.update({"milan": "MI", "milano": "MI", "monza": "MB", "bergamo": "BG", "brescia": "BS", "como": "CO",
                "varese": "VA", "pavia": "PV", "lecco": "LC", "lodi": "LO", "cremona": "CR", "novara": "NO"})
    return out


_PROV_COMUNE: dict = {"mappa": None, "at": 0.0}


def provincia_da_comune(conn, city: str | None) -> str | None:
    """3/11 (studio 4, P4): provincia dal comune (mappa imparata dagli annunci Subito, letta al massimo ogni 6 ore
    per processo). None se il comune non è noto."""
    import time as _t
    if not city:
        return None
    if _PROV_COMUNE["mappa"] is None or _t.time() - _PROV_COMUNE["at"] > 6 * 3600:
        try:
            _PROV_COMUNE.update(mappa=city_provinces(conn), at=_t.time())
        except Exception as e:
            try:
                conn.rollback()
            except Exception:
                pass
            log.warning("comuni -> province non letti: %s", str(e)[:120])
            _PROV_COMUNE.update(mappa={}, at=_t.time())
    return _PROV_COMUNE["mappa"].get(_norm_city(city))


RINORM_PEZZO = 2000


def rinormalizza_righe(righe: list[dict], con_tipo: bool = False) -> list[dict]:
    """Regole di normalizzazione di oggi su righe già salvate: ritorna SOLO le modifiche ({id, campo: valore}).
    Stesse funzioni della raccolta (canon_make, canon_model, norm_fuel, norm_gearbox, fuel_tipo); il flag
    'dati_incoerenti' si toglie se con le regole nuove la marca torna coerente (bug DS/Abarth). Idempotente."""
    from ..core import normalize as N
    from ..core.consistency import check
    from ..core.models import Listing
    out = []
    for r in righe:
        nuovo = {}
        mk = N.canon_make(N.slug(r.get("make"))) if r.get("make") else r.get("make")
        md = N.canon_model(mk, N.slug(r.get("model"))) if r.get("model") else r.get("model")
        # 17/11 (notte-04): "Altro modello" letto dal titolo anche nello storico (stessa regola della raccolta)
        md = N.modello_dal_titolo(mk, md, r.get("title"), r.get("version_raw")) or md
        testo = f"{r.get('version_raw') or ''} {r.get('title') or ''}"
        fu = N.norm_fuel(r.get("fuel")) if r.get("fuel") else r.get("fuel")
        if fu in ("benzina", "diesel") and N._RE_IBRIDA_TESTO.search(testo):
            fu = "ibrida"
        gb = N.norm_gearbox(r.get("gearbox")) if r.get("gearbox") else r.get("gearbox")
        for k, v in (("make", mk), ("model", md), ("fuel", fu), ("gearbox", gb)):
            if v != r.get(k):
                nuovo[k] = v
        if con_tipo and r.get("fuel"):
            ft = N.fuel_tipo(r.get("fuel"), testo)
            if ft != r.get("fuel_tipo") and ft is not None:
                nuovo["fuel_tipo"] = ft
        flags = list(r.get("price_flags") or [])
        if "dati_incoerenti" in flags:
            l = Listing(source=r.get("source") or "x", source_id=str(r["id"]), url="", make=mk, model=md,
                        year=r.get("year"), mileage_km=r.get("mileage_km"), title=r.get("title"),
                        description=r.get("descr"), version_raw=r.get("version_raw"))
            if not check(l, fix=True):
                nuovo["price_flags"] = [f for f in flags if f != "dati_incoerenti"]
        if nuovo:
            out.append({"id": r["id"], **nuovo})
    return out


def rinormalizza(conn, pezzo: int = RINORM_PEZZO, giorni: int = 180) -> dict:
    """3/11 (studio 4, P9/P13/P14): riapplica le regole di normalizzazione allo storico (annunci attivi e spariti da
    meno di `giorni`), a pezzi da `pezzo` righe in ordine di id. Riprende dall'ultimo id fatto (lavori_cursore):
    dopo un riavvio non si rifà da capo. Si scrivono solo le righe che cambiano. Solo nel cron (vedi
    lavoro_rinormalizza)."""
    from ..core.normalize import NORM_VERSIONE
    from ..db import ha_colonna
    job = f"rinormalizza:v{NORM_VERSIONE}"
    con_tipo = ha_colonna(conn, "fuel_tipo")
    r = conn.execute("SELECT ultimo_id FROM lavori_cursore WHERE job=%s", (job,)).fetchone()
    ultimo = int(r["ultimo_id"]) if r else 0
    st: Counter = Counter()
    while True:
        righe = conn.execute(
            "SELECT id, source, make, model, fuel, gearbox, title, version_raw, year, mileage_km, price_flags"
            + (", fuel_tipo" if con_tipo else "") +
            ", CASE WHEN 'dati_incoerenti' = ANY(price_flags) THEN left(description, 300) END AS descr "
            "FROM listings WHERE id > %s AND (status = 'attivo' OR disappeared_at > now() - make_interval(days => %s)) "
            "ORDER BY id LIMIT %s", (ultimo, giorni, pezzo)).fetchall()
        if not righe:
            break
        st["lette"] += len(righe)
        for m in rinormalizza_righe(righe, con_tipo):
            campi = [k for k in m if k != "id"]
            conn.execute("UPDATE listings SET " + ", ".join(f"{k}=%({k})s" for k in campi) + " WHERE id=%(id)s", m)
            st["cambiate"] += 1
            for k in campi:
                st[f"campo:{k}"] += 1
        ultimo = int(righe[-1]["id"])
        conn.execute("INSERT INTO lavori_cursore (job, ultimo_id) VALUES (%s,%s) ON CONFLICT (job) DO UPDATE "
                     "SET ultimo_id=EXCLUDED.ultimo_id, aggiornato=now()", (job, ultimo))
        conn.commit()                         # ogni pezzo salvato: un riavvio riparte da qui
        if len(righe) < pezzo:
            break
    st["ultimo_id"] = ultimo
    log.warning("RINORMALIZZA %s: %s", job, dict(st))
    return dict(st)


def lavoro_rinormalizza() -> dict | None:
    """Una volta per versione delle regole (NORM_VERSIONE), segnato fatto solo a lavoro finito (ciclo.inizia)."""
    from ..core.normalize import NORM_VERSIONE
    from .ciclo import inizia
    lav = inizia(f"rinormalizza:v{NORM_VERSIONE}")
    if not lav:
        return None
    try:
        with connect() as conn:
            st = rinormalizza(conn)
        lav.fatto(st)
        return st
    except Exception as e:
        lav.fallito(e)
        log.warning("RINORMALIZZA non finito (riprende al prossimo giro): %s", str(e)[:200])
        return None


def senza_numero(l) -> bool:
    """Subito senza numero: né nel testo né il bottone "Chiama" (advertiser.phone nella ricerca). Solo sì/no."""
    if l.source != "subito":
        return False
    from ..web import scovo
    from .tempo_reale import telefono_subito
    if telefono_subito(l.raw if isinstance(l.raw, dict) else None):
        return False
    t = f"{l.title or ''} {l.description or ''}"
    return not (scovo.RE_MOBILE.search(t) or scovo.RE_LANDLINE.search(t))


def _fuori_regole_raccolta(l) -> str | None:
    """Regole della raccolta completa: max 180.000 km, dal 2007. "regole" se fuori (l'auto si salva lo stesso,
    come solo confronto: stage 'mercato'), altrimenti None.
    3/11 (studio 4, P1): il numero di telefono non è più un motivo di scarto (prima si buttava circa metà degli
    annunci Subito senza numero nel testo, guardando solo il testo e non il bottone "Chiama"): si guarda solo
    alla pubblicazione."""
    if l.mileage_km and l.mileage_km > int(os.environ.get("FULL_KM", "180000")):
        return "regole"
    if l.year and l.year < int(os.environ.get("FULL_ANNO", "2007")):
        return "regole"
    return None


def _autohero_giornaliero(stats: Counter) -> None:
    """12/11 (cliente): una volta al giorno i prezzi di Autohero Italia (circa 3.100 auto, ~130 pagine a ritmo basso).
    Tabella separata autohero_prezzi; non tocca annunci né sito. AUTOHERO=0 la spegne. Mai blocca il giro."""
    if os.environ.get("AUTOHERO", "1") != "1":
        return
    try:
        from datetime import datetime, timezone
        from ..collectors import autohero
        with connect() as conn:
            r = conn.execute("SELECT max(ultimo_visto) AS u FROM autohero_prezzi").fetchone()
            if not (r and r["u"] is not None and r["u"].date() == datetime.now(timezone.utc).date()):
                st = autohero.raccogli(conn, int(os.environ.get("AUTOHERO_MAX", "10000")),
                                       int(os.environ.get("AUTOHERO_TEMPO_S", "1800")))
                stats["autohero_auto"] = st.get("auto_lette", 0)
            if os.environ.get("AUTOHERO_DETTAGLI", "1") == "1":        # pagina di ogni auto nuova: tutto l'annuncio
                d = autohero.dettagli(conn, int(os.environ.get("AUTOHERO_DETTAGLI_MAX", "800")),
                                      int(os.environ.get("AUTOHERO_DETTAGLI_TEMPO_S", "3000")))
                stats["autohero_dettagli"] = d.get("letti", 0)
            log.warning("AUTOHERO_RIEPILOGO %s", autohero.riepilogo(conn))
    except Exception as e:
        log.warning("AUTOHERO non riuscito: %s", str(e)[:300])


def run(mode: str) -> Counter:
    stats: Counter = Counter()
    if mode in ("as5k", "roma", "lombardia", "ravenna", "economiche", "incidentate", "massiva"):
        os.environ.setdefault("PASSI_JOB", f"collect:{mode}")     # dopo un riavvio si riprende da dove si era arrivati
    if mode == "opportunita":
        provinces, max_price = settings.opportunity_provinces, settings.max_purchase_eur
        from ..db import dati_auto_ricerca_processo
        dati_auto_ricerca_processo(True)         # 12/11: la parte "ricerca" della scheda tecnica solo in questo cron
        _autohero_giornaliero(stats)
    else:
        provinces, max_price = settings.market_provinces, settings.market_max_price_eur
        settings.max_pages_per_province = settings.market_max_pages

    # Subito ogni 3 ore (opportunità) e ogni notte (mercato). Facebook ha un lavoro a parte,
    # meno frequente, perché ogni annuncio scaricato da Bright Data ha un costo.
    if mode == "autoscout_massiva":
        # notte aggressiva: privati e poi concessionari (questi solo come prezzi di mercato, mai proposti),
        # fasce di prezzo che si dividono da sole, auto dal 2007, entro 100 km da Milano
        from ..collectors.autoscout import AutoScoutCollector
        asc = AutoScoutCollector()
        asc.min_delay_s = float(os.environ.get("AUTOSCOUT_PAUSA_MIN", "1.0"))
        asc.max_delay_s = float(os.environ.get("AUTOSCOUT_PAUSA_MAX", "2.4"))
        sources = [(asc, {"massiva": True, "min_price": 500, "max_price": int(os.environ.get("AUTOSCOUT_MAX_PREZZO", "40000"))})]
    elif mode == "mercato_nord":
        # 18/10: SOLO prezzi di mercato per il modello AI e per i confronti (mai auto da proporre): AutoScout24,
        # privati e concessionari, entro NORD_RAGGIO km da Milano, solo le province del Nord FUORI dalle nostre zone.
        from ..collectors.autoscout import AutoScoutCollector
        os.environ["AUTOSCOUT_CAP"], os.environ["AUTOSCOUT_RAGGIO"] = "20121", os.environ.get("NORD_RAGGIO", "350")
        os.environ["PASSI_JOB"] = chiave_ciclo_nord()     # 12/11 revisione: un ciclo finisce anche in più notti
        asc = AutoScoutCollector()
        asc.min_delay_s = float(os.environ.get("AUTOSCOUT_PAUSA_MIN", "1.0"))
        asc.max_delay_s = float(os.environ.get("AUTOSCOUT_PAUSA_MAX", "2.4"))
        # 12/11 (buchi della raccolta §2.3/§4.1, fuori memoria e 12 ore): già visti solo dentro la fascia, meno
        # commercianti ricordati, fasce da NORD_PASSO € (1.000: un'interruzione rilegge meno)
        asc.svuota_visti = True
        from ..collectors import autoscout as _as_mod
        _as_mod.GIA_SALVATI_MAX = min(_as_mod.GIA_SALVATI_MAX, int(os.environ.get("NORD_GIA_SALVATI_MAX", "50000")))
        sources = [(asc, {"massiva": True, "min_price": 500, "max_price": int(os.environ.get("NORD_MAX_PREZZO", "40000")),
                          "step": int(os.environ.get("NORD_PASSO", "1000"))})]
    elif mode == "lombardia":
        # Raccolta pesante di tutta la Lombardia: Subito in fasce strette (tutte le province) e AutoScout24 entro
        # LOMBARDIA_RAGGIO km da Milano (privati da proporre, concessionari come prezzi). Si ferma a LOMBARDIA_OBIETTIVO.
        bands = ([(p, p + 249) for p in range(0, 5000, 250)] + [(p, p + 499) for p in range(5000, 15000, 500)]
                 + [(p, p + 999) for p in range(15000, 40000, 1000)])
        sub = SubitoCollector(proxy=settings.scraper_proxy)
        sub.min_delay_s = float(os.environ.get("MASSIVA_PAUSA_MIN", "1.2"))
        sub.max_delay_s = float(os.environ.get("MASSIVA_PAUSA_MAX", "3.0"))
        from ..collectors.subito import PROVINCE_CODES
        lomb = [k for k, v in PROVINCE_CODES.items() if v in ("MI", "MB", "BG", "BS", "CO", "VA", "LC", "LO", "PV", "CR", "MN", "SO")]
        from ..collectors.autoscout import AutoScoutCollector
        os.environ["AUTOSCOUT_CAP"], os.environ["AUTOSCOUT_RAGGIO"] = "20121", os.environ.get("LOMBARDIA_RAGGIO", "120")
        asc = AutoScoutCollector()
        asc.min_delay_s = float(os.environ.get("AUTOSCOUT_PAUSA_MIN", "1.0"))
        asc.max_delay_s = float(os.environ.get("AUTOSCOUT_PAUSA_MAX", "2.4"))
        sources = [(sub, {"region": settings.region, "provinces": lomb, "max_price": 40000, "max_pages": 0,
                          "price_bands": bands, "band_pages": int(os.environ.get("MASSIVA_PAGINE", "100"))}),
                   (asc, {"massiva": True, "min_price": 500, "max_price": 40000})]
        if os.environ.get("LOMBARDIA_SOLO_AUTOSCOUT") == "1":      # Subito già letto in un giro interrotto
            sources = sources[1:]
    elif mode == "economiche":
        # Auto da pochi soldi in Lombardia (fino a ECONOMICHE_MAX_PREZZO, 1.500 €): Subito tutte le province in fasce
        # da 100 €, poi AutoScout24 entro LOMBARDIA_RAGGIO km da Milano (privati e concessionari, questi solo come prezzi).
        # Si ferma a ECONOMICHE_OBIETTIVO annunci letti.
        top = int(os.environ.get("ECONOMICHE_MAX_PREZZO", "1500"))
        bands = [(p, p + 99) for p in range(200, top, 100)]
        sub = SubitoCollector(proxy=settings.scraper_proxy)
        sub.min_delay_s = float(os.environ.get("MASSIVA_PAUSA_MIN", "1.2"))
        sub.max_delay_s = float(os.environ.get("MASSIVA_PAUSA_MAX", "3.0"))
        from ..collectors.subito import PROVINCE_CODES
        lomb = [k for k, v in PROVINCE_CODES.items() if v in ("MI", "MB", "BG", "BS", "CO", "VA", "LC", "LO", "PV", "CR", "MN", "SO")]
        from ..collectors.autoscout import AutoScoutCollector
        os.environ["AUTOSCOUT_CAP"], os.environ["AUTOSCOUT_RAGGIO"] = "20121", os.environ.get("LOMBARDIA_RAGGIO", "150")
        os.environ.setdefault("ANNO_MINIMO", "2007")
        asc = AutoScoutCollector()
        asc.min_delay_s = float(os.environ.get("AUTOSCOUT_PAUSA_MIN", "1.0"))
        asc.max_delay_s = float(os.environ.get("AUTOSCOUT_PAUSA_MAX", "2.4"))
        sources = [(sub, {"region": settings.region, "provinces": lomb, "max_price": top, "max_pages": 0,
                          "price_bands": bands, "band_pages": int(os.environ.get("MASSIVA_PAGINE", "100"))}),
                   (asc, {"massiva": True, "min_price": 200, "max_price": top, "step": 250})]
        fonti = os.environ.get("ECONOMICHE_FONTI", "subito,autoscout")       # AutoScout può girare a parte, in parallelo
        sources = [x for x in sources if (x[0] is sub and "subito" in fonti) or (x[0] is asc and "autoscout" in fonti)]
    elif mode == "roma":
        # Roma e dintorni: Subito (Lazio) provincia per provincia in fasce strette, poi AutoScout24 entro
        # ROMA_RAGGIO km da Roma (privati da proporre, concessionari come prezzi). Si ferma a ROMA_OBIETTIVO.
        from ..zone import ZONE
        z = ZONE["roma"]
        bands = ([(p, p + 249) for p in range(500, 5000, 250)] + [(p, p + 499) for p in range(5000, 15000, 500)]
                 + [(p, p + 999) for p in range(15000, 40000, 1000)])
        sub = SubitoCollector(proxy=settings.scraper_proxy)
        sub.min_delay_s = float(os.environ.get("MASSIVA_PAUSA_MIN", "1.2"))
        sub.max_delay_s = float(os.environ.get("MASSIVA_PAUSA_MAX", "3.0"))
        from ..collectors.autoscout import AutoScoutCollector
        asc = AutoScoutCollector()
        asc.min_delay_s = float(os.environ.get("AUTOSCOUT_PAUSA_MIN", "0.8"))
        asc.max_delay_s = float(os.environ.get("AUTOSCOUT_PAUSA_MAX", "2.0"))
        sources = [(sub, {"region": z["subito_regione"], "provinces": [p.lower() for p in z["province"]],
                          "max_price": 40000, "max_pages": 0, "price_bands": bands,
                          "band_pages": int(os.environ.get("MASSIVA_PAGINE", "100"))}),
                   (_Centri(asc, [[z["autoscout_cap"], z["autoscout_raggio"]]],
                            {"massiva": True, "min_price": 500, "max_price": 40000, "step": 1000}), {})]
    elif mode in ("milano_full", "full_as", "full_sub", "sub_extra", "sub_extra2", "as_extra"):
        # Milano entro 100 km, TUTTO: AutoScout24 privati (dal 2007, max 180.000 km) in fasce strette fino a
        # 60.000 €, poi Subito provincia per provincia (MI, MB, VA, CO, BG, CR, LO, LC, PV) tutte le pagine.
        os.environ["ANNO_MINIMO"] = os.environ.get("FULL_ANNO", "2007")
        os.environ["AUTOSCOUT_KM_MAX"] = os.environ.get("FULL_KM", "180000")
        os.environ["AUTOSCOUT_DANNEGGIATE"] = "include"
        from ..collectors.autoscout import AutoScoutCollector
        asc = AutoScoutCollector()
        asc.min_delay_s = float(os.environ.get("AUTOSCOUT_PAUSA_MIN", "0.7"))
        asc.max_delay_s = float(os.environ.get("AUTOSCOUT_PAUSA_MAX", "1.6"))
        venditori = [("P", "privato")] + ([("D", "commerciante")] if os.environ.get("FULL_CONCESSIONARI") == "1" else [])
        sub = SubitoCollector(proxy=settings.scraper_proxy)
        sub.min_delay_s = float(os.environ.get("MASSIVA_PAUSA_MIN", "0.8"))
        sub.max_delay_s = float(os.environ.get("MASSIVA_PAUSA_MAX", "1.8"))
        from ..collectors.subito import PROVINCE_CODES
        prov_full = os.environ.get("FULL_PROVINCE", "MI,MB,VA,CO,BG,CR,LO,LC,PV").split(",")
        bands = ([(p, p + 249) for p in range(0, 5000, 250)] + [(p, p + 499) for p in range(5000, 15000, 500)]
                 + [(p, p + 999) for p in range(15000, 40000, 1000)] + [(40000, 60000)])
        sources = [(_Centri(asc, [["20121", os.environ.get("FULL_RAGGIO", "100")]],
                            {"massiva": True, "min_price": 300, "max_price": 60000, "step": 1000,
                             "venditori": venditori}), {}),
                   (sub, {"region": settings.region, "provinces": [k for k, v in PROVINCE_CODES.items() if v in prov_full],
                          "max_price": 60000, "max_pages": 0, "price_bands": bands,
                          "band_pages": int(os.environ.get("FULL_PAGINE", "100"))})]
        if mode in ("full_as", "as_extra"):
            sources = sources[:1]
        elif mode == "full_sub":
            sources = sources[1:]
        if mode in ("sub_extra", "sub_extra2"):
            # sub_extra: Brescia (mai fatta) e di nuovo Como, Lecco e Bergamo, tutta la provincia, fino a 100.000 €.
            # sub_extra2: comuni entro 60 km in Piemonte (Novara, Alessandria, Vercelli) ed Emilia (Piacenza): si
            # leggono le province e si tengono solo i comuni della lista (zone.comune_ok)
            bande = bands[:-1] + [(40000, 60000), (60000, 100000)]
            if mode == "sub_extra":
                gruppi = [("lombardia", os.environ.get("SUB_EXTRA_PROVINCE", "BS,CO,LC,BG").split(","))]
            else:
                gruppi = [("piemonte", ["NO", "AL", "VC"]), ("emilia-romagna", ["PC"])]
            sources = []
            for reg, prov in gruppi:
                s2 = SubitoCollector(proxy=settings.scraper_proxy)
                s2.min_delay_s, s2.max_delay_s = sub.min_delay_s, sub.max_delay_s
                sources.append((s2, {"region": reg, "provinces": prov, "max_price": 100000, "max_pages": 0,
                                     "price_bands": bande, "band_pages": int(os.environ.get("FULL_PAGINE", "100"))}))
        if mode == "as_extra":
            # AutoScout24 privati entro 60 km: nuovi soprattutto i comuni di Novara, Piacenza, Alessandria, Vercelli
            os.environ.pop("FULL_CONCESSIONARI", None)
            sources = [(_Centri(asc, [["20121", os.environ.get("AS_EXTRA_RAGGIO", "60")]],
                                {"massiva": True, "min_price": 300, "max_price": 100000, "step": 1000,
                                 "venditori": [("P", "privato")]}), {})]
    elif mode == "nuovi":
        # annunci pubblicati da NUOVI_DAL (es. "2026-10-15 00:00"): Subito Lombardia + Novara, dal più recente
        dal = os.environ.get("NUOVI_DAL", "")
        from ..zone import MILANO

        class _Rec:
            source = "subito"

            def __init__(self, reg, prov):
                self.reg, self.prov, self.c = reg, prov, SubitoCollector(proxy=settings.scraper_proxy)
                self.c.min_delay_s, self.c.max_delay_s = 0.8, 1.6

            def search(self, q):
                yield from self.c.search_recenti(self.reg, self.prov, dal)
        sources = [(_Rec("lombardia", [p for p in MILANO if p not in ("NO", "AL", "VC", "PC")]), {}),
                   (_Rec("piemonte", ["NO", "AL", "VC"]), {})]
    elif mode == "as_nuovi":
        # AutoScout24 privati entro 100 km, solo annunci online da AUTOSCOUT_ADAGE giorni
        os.environ.setdefault("AUTOSCOUT_ADAGE", "2")
        os.environ["ANNO_MINIMO"] = "2007"
        os.environ["AUTOSCOUT_KM_MAX"] = "180000"
        os.environ["AUTOSCOUT_DANNEGGIATE"] = "include"
        from ..collectors.autoscout import AutoScoutCollector
        asc = AutoScoutCollector()
        asc.min_delay_s, asc.max_delay_s = 0.7, 1.6
        sources = [(_Centri(asc, [["20121", "100"]], {"massiva": True, "min_price": 300, "max_price": 100000,
                                                       "step": 2000, "venditori": [("P", "privato")]}), {})]
    elif mode == "modena_inc":
        # Incidentate di Modena e dintorni (MODENA_RAGGIO km), dal MODENA_ANNO in poi: AutoScout24 solo danneggiate
        # (privati e commercianti), Subito Emilia (MO, RE, BO, PR, FE) le più recenti e la ricerca per parole.
        from ..collectors.subito import REGION_CODES
        os.environ["ANNO_MINIMO"] = os.environ.get("MODENA_ANNO", "2018")
        os.environ["AUTOSCOUT_CAP"], os.environ["AUTOSCOUT_RAGGIO"] = "41121", os.environ.get("MODENA_RAGGIO", "100")
        os.environ["AUTOSCOUT_DANNEGGIATE"] = "only"
        os.environ.pop("AUTOSCOUT_KM_MAX", None)
        os.environ["INC_MILANO"], os.environ["INC_REGIONE"] = "1", str(REGION_CODES["emilia-romagna"])
        from ..collectors.autoscout import AutoScoutCollector
        asc = AutoScoutCollector()
        asc.min_delay_s, asc.max_delay_s = 0.7, 1.6
        sub = SubitoCollector(proxy=settings.scraper_proxy)
        sub.min_delay_s, sub.max_delay_s = 0.8, 1.8
        bands = ([(p, p + 999) for p in range(1000, 10000, 1000)] + [(p, p + 1999) for p in range(10000, 30000, 2000)]
                 + [(30000, 45000)])
        parole = ["incidentata", "incidentato", "sinistrata", "danneggiata", "da riparare", "non marciante",
                  "airbag esplosi", "grandinata", "tamponata", "motore da rifare", "carrozzeria da sistemare"]
        sources = [(asc, {"massiva": True, "min_price": 500, "max_price": 45000, "step": 2500,
                          "venditori": [("P", "privato")] + ([("D", "commerciante")]
                                        if os.environ.get("MODENA_CONCESSIONARI") == "1" else [])}),
                   (_Parole(sub, parole, [(500, 4999), (5000, 9999), (10000, 19999), (20000, 45000)]), {}),
                   (sub, {"region": "emilia-romagna", "provinces": ["mo", "re", "bo", "pr", "fe"], "max_price": 45000,
                          "max_pages": 0, "price_bands": bands,
                          "band_pages": int(os.environ.get("MODENA_PAGINE", "6"))})]
    elif mode == "stasera":
        # Milano, solo le novità (Subito e AutoScout24 ordinati dal più recente): poche pagine per fascia,
        # privati, auto con pochi km su AutoScout24 (AUTOSCOUT_KM_MAX). Veloce: serve entro poche ore.
        bands = ([(p, p + 499) for p in range(0, 5000, 500)] + [(p, p + 999) for p in range(5000, 15000, 1000)]
                 + [(15000, 19999), (20000, 30000)])
        sub = SubitoCollector(proxy=settings.scraper_proxy)
        sub.min_delay_s = float(os.environ.get("MASSIVA_PAUSA_MIN", "0.8"))
        sub.max_delay_s = float(os.environ.get("MASSIVA_PAUSA_MAX", "2.0"))
        from ..collectors.subito import PROVINCE_CODES
        vicine = os.environ.get("STASERA_PROVINCE", "MI,MB,LO,PV,CO,VA,LC,BG,NO,CR").split(",")
        prov = [k for k, v in PROVINCE_CODES.items() if v in vicine]
        from ..collectors.autoscout import AutoScoutCollector
        os.environ["AUTOSCOUT_CAP"], os.environ["AUTOSCOUT_RAGGIO"] = "20121", os.environ.get("STASERA_RAGGIO", "70")
        os.environ.setdefault("AUTOSCOUT_KM_MAX", "150000")
        asc = AutoScoutCollector()
        asc.min_delay_s = float(os.environ.get("AUTOSCOUT_PAUSA_MIN", "0.8"))
        asc.max_delay_s = float(os.environ.get("AUTOSCOUT_PAUSA_MAX", "2.0"))
        centri = [c.split(":") for c in os.environ.get("STASERA_CENTRI", "20121:" + os.environ.get("STASERA_RAGGIO", "70")).split(",")]
        sources = [(_Centri(asc, centri, {"massiva": True, "min_price": 500, "max_price": 30000, "step": 1000,
                                          "venditori": [("P", "privato")]}), {}),
                   (sub, {"region": settings.region, "provinces": prov, "max_price": 30000, "max_pages": 0,
                          "price_bands": bands, "band_pages": int(os.environ.get("STASERA_PAGINE", "4"))})]
    elif mode == "as5k":
        # AutoScout24 aggressivo sopra i 5.000 € attorno a Milano, Bergamo e Brescia (AS5K_CENTRI "cap:km,..."),
        # privati (da proporre) e poi concessionari (prezzi di mercato). Si ferma a AS5K_OBIETTIVO annunci letti.
        from ..collectors.autoscout import AutoScoutCollector
        asc = AutoScoutCollector()
        asc.min_delay_s = float(os.environ.get("AUTOSCOUT_PAUSA_MIN", "0.8"))
        asc.max_delay_s = float(os.environ.get("AUTOSCOUT_PAUSA_MAX", "2.0"))
        centri = [c.split(":") for c in os.environ.get("AS5K_CENTRI", "20121:60,24121:45,25121:50").split(",")]
        q = {"massiva": True, "min_price": int(os.environ.get("AS5K_MIN", "5000")),
             "max_price": int(os.environ.get("AS5K_MAX", "40000")), "step": 1000}
        sources = [(_Centri(asc, centri, q), {})]
    elif mode == "incidentate":
        # Auto incidentate in TUTTA Italia (sezione Incidentate): Subito con le parole tipiche, AutoScout24 solo
        # annunci "danneggiati" di privati. Obiettivo INCIDENTATE_OBIETTIVO annunci da filtrare.
        bands = ([(p, p + 499) for p in range(0, 5000, 500)] + [(p, p + 999) for p in range(5000, 15000, 1000)]
                 + [(15000, 19999), (20000, 30000)])
        sub = SubitoCollector(proxy=settings.scraper_proxy)
        sub.min_delay_s = float(os.environ.get("MASSIVA_PAUSA_MIN", "1.2"))
        sub.max_delay_s = float(os.environ.get("MASSIVA_PAUSA_MAX", "3.0"))
        parole = [p.strip() for p in os.environ.get("INCIDENTATE_PAROLE", "incidentata,incidentato,sinistrata,"
                  "danneggiata,danneggiato,da riparare,non marciante,airbag,botta,urto,grandinata,"
                  "carrozzeria da sistemare,da sistemare,frontale,tamponata,ricambi").split(",") if p.strip()]
        from ..collectors.autoscout import AutoScoutCollector
        if os.environ.get("INC_MILANO") == "1":
            # solo Milano: AutoScout24 entro 100 km, Subito solo Lombardia
            os.environ["AUTOSCOUT_CAP"], os.environ["AUTOSCOUT_RAGGIO"] = "20121", os.environ.get("INC_RAGGIO", "100")
        else:
            os.environ["AUTOSCOUT_CAP"] = ""
        os.environ["AUTOSCOUT_DANNEGGIATE"] = "only"
        asc = AutoScoutCollector()
        asc.min_delay_s = float(os.environ.get("AUTOSCOUT_PAUSA_MIN", "1.0"))
        asc.max_delay_s = float(os.environ.get("AUTOSCOUT_PAUSA_MAX", "2.4"))
        sources = [(asc, {"massiva": True, "min_price": 300, "max_price": 30000, "venditori": [("P", "privato")]}),
                   (_Parole(sub, parole, bands), {})]
    elif mode == "ravenna":
        # Ravenna e dintorni (cliente in Romagna): Subito provincia per provincia in fasce strette,
        # poi AutoScout24 entro RAVENNA_RAGGIO km da Ravenna (privati da proporre, concessionari come prezzi)
        from ..zone import ZONE
        z = ZONE["ravenna"]
        bands = ([(p, p + 249) for p in range(0, 5000, 250)] + [(p, p + 499) for p in range(5000, 15000, 500)]
                 + [(p, p + 999) for p in range(15000, 30000, 1000)])
        sub = SubitoCollector(proxy=settings.scraper_proxy)
        sub.min_delay_s = float(os.environ.get("MASSIVA_PAUSA_MIN", "1.5"))
        sub.max_delay_s = float(os.environ.get("MASSIVA_PAUSA_MAX", "3.5"))
        from ..collectors.autoscout import AutoScoutCollector
        os.environ["AUTOSCOUT_CAP"], os.environ["AUTOSCOUT_RAGGIO"] = z["autoscout_cap"], z["autoscout_raggio"]
        asc = AutoScoutCollector()
        asc.min_delay_s = float(os.environ.get("AUTOSCOUT_PAUSA_MIN", "1.0"))
        asc.max_delay_s = float(os.environ.get("AUTOSCOUT_PAUSA_MAX", "2.4"))
        sources = [(sub, {"region": z["subito_regione"], "provinces": [p.lower() for p in z["province"]],
                          "max_price": 30000, "max_pages": 0, "price_bands": bands,
                          "band_pages": int(os.environ.get("MASSIVA_PAGINE", "100"))})]
        if os.environ.get("RAVENNA_SOLO_SUBITO") != "1":
            sources.append((asc, {"massiva": True, "min_price": 500, "max_price": 30000}))
    elif mode == "torino":
        # 9/11 Torino e dintorni (presentazione a un commerciante di Torino): Subito Piemonte provincia per
        # provincia in fasce strette, poi AutoScout24 entro TORINO_RAGGIO km da Torino
        from ..zone import ZONE
        z = ZONE["torino"]
        bands = ([(p, p + 249) for p in range(500, 5000, 250)] + [(p, p + 499) for p in range(5000, 15000, 500)]
                 + [(p, p + 999) for p in range(15000, 40000, 1000)])
        sub = SubitoCollector(proxy=settings.scraper_proxy)
        sub.min_delay_s = float(os.environ.get("MASSIVA_PAUSA_MIN", "1.2"))
        sub.max_delay_s = float(os.environ.get("MASSIVA_PAUSA_MAX", "3.0"))
        from ..collectors.autoscout import AutoScoutCollector
        asc = AutoScoutCollector()
        asc.min_delay_s = float(os.environ.get("AUTOSCOUT_PAUSA_MIN", "0.8"))
        asc.max_delay_s = float(os.environ.get("AUTOSCOUT_PAUSA_MAX", "2.0"))
        sources = [(sub, {"region": z["subito_regione"], "provinces": [p.lower() for p in z["province"]],
                          "max_price": 40000, "max_pages": 0, "price_bands": bands,
                          "band_pages": int(os.environ.get("MASSIVA_PAGINE", "100"))}),
                   (_Centri(asc, [[z["autoscout_cap"], z["autoscout_raggio"]]],
                            {"massiva": True, "min_price": 500, "max_price": 40000, "step": 1000}), {})]
    elif mode == "autoscout":
        from ..collectors.autoscout import AutoScoutCollector
        bands = ([(p, p + 499) for p in range(500, 5000, 500)] + [(p, p + 999) for p in range(5000, 12000, 1000)]
                 + [(p, p + 1999) for p in range(12000, 20000, 2000)])
        sources = [(AutoScoutCollector(), {"price_bands": bands, "pages": int(os.environ.get("AUTOSCOUT_PAGINE", "20"))})]
    elif mode == "massiva":
        # raccolta aggressiva: TUTTA la Lombardia, tutte le fasce di prezzo fino a 40.000 € in fasce strette,
        # così si leggono quasi tutti gli annunci attivi (i doppioni li scarta il salvataggio)
        bands = ([(p, p + 249) for p in range(0, 5000, 250)] + [(p, p + 499) for p in range(5000, 15000, 500)]
                 + [(p, p + 999) for p in range(15000, 40000, 1000)])
        sub = SubitoCollector(proxy=settings.scraper_proxy)
        sub.min_delay_s = float(os.environ.get("MASSIVA_PAUSA_MIN", "1.5"))
        sub.max_delay_s = float(os.environ.get("MASSIVA_PAUSA_MAX", "3.5"))
        from ..collectors.subito import PROVINCE_CODES
        sources = [(sub, {"region": settings.region, "provinces": list(PROVINCE_CODES), "max_price": 40000,
                          "max_pages": 0, "price_bands": bands,
                          "band_pages": int(os.environ.get("MASSIVA_PAGINE", "100"))})]
    elif mode == "profondo":
        bands = [(p, p + 500) for p in range(500, 5000, 500)] + [(p, p + 1000) for p in range(5000, 20000, 1000)]
        sources = [(SubitoCollector(proxy=settings.scraper_proxy),
                    {"region": settings.region, "provinces": list(settings.opportunity_provinces),
                     "max_price": settings.max_purchase_eur, "max_pages": 0, "price_bands": bands,
                     "band_pages": int(os.environ.get("BAND_PAGES", "30"))})]
    elif mode == "fb_importa":
        from ..collectors.brightdata import bright_keys
        sources = [(_ReadyImporter(key=k), {"max_price": settings.max_purchase_eur}) for k in (bright_keys() or [None])]
    elif mode in ("facebook", "fb_backfill", "fb_importa"):
        if mode == "facebook" and _backfill_running():
            # una raccolta grande è ancora in corso in un altro giro: si importano subito i lotti già pronti
            mode = "fb_importa"
            log.info("Facebook: raccolta di partenza in corso altrove, importo i lotti già pronti")
        elif mode == "facebook" and os.environ.get("FB_BACKFILL") == "1" and not _backfill_done():
            mode = "fb_backfill"          # "Trigger Run" sul lavoro Facebook avvia subito la raccolta di partenza
            log.info("Facebook: raccolta di partenza (ultimi 30 giorni)")
        if mode == "facebook" and _recent_facebook():
            log.info("Facebook raccolto da poco (altro lavoro): salto per non pagare due volte gli stessi annunci")
            return stats
        if mode == "fb_importa":
            from ..collectors.brightdata import bright_keys
            sources = [(_ReadyImporter(key=k), {"max_price": settings.max_purchase_eur}) for k in (bright_keys() or [None])]
        else:
            # dopo una pausa (più di 3 giorni senza annunci Facebook) si recupera l'ultima settimana, poi solo il giorno
            from .ciclo import facebook_due
            if mode == "facebook" and "FB_GIORNI" not in os.environ and facebook_due(72):
                os.environ["FB_GIORNI"] = "7"
                log.info("Facebook: ripresa dopo una pausa, recupero gli annunci dell'ultima settimana")
            from ..collectors.brightdata import bright_keys
            keys = bright_keys() or [None]
            sources = [(BrightDataFacebookCollector(key=k, backfill=(mode == "fb_backfill"), part=(i, len(keys))),
                        {"max_price": settings.max_purchase_eur}) for i, k in enumerate(keys)]
            log.info("Facebook: %d account Bright Data (chiavi che finiscono con %s), ricerche divise tra loro",
                     len(keys), ", ".join("…" + (k or "")[-4:] for k in keys))
    else:
        subito = SubitoCollector(proxy=settings.scraper_proxy)
        q = {"region": settings.region, "provinces": provinces,
             "max_price": max_price, "max_pages": settings.max_pages_per_province}
        if mode == "opportunita":
            q.update(problem_keywords=list(settings.problem_keywords), problem_pages=settings.problem_pages,
                     cheap_pages=int(os.environ.get("CHEAP_PAGES", "5")))
        sources = [(subito, q)]
        if mode == "opportunita" and os.environ.get("ZONA_RAVENNA", "1") == "1":
            # Ravenna e dintorni: ogni giro anche gli annunci più recenti dell'Emilia-Romagna
            from ..zone import ZONE
            z = ZONE["ravenna"]
            sources.append((SubitoCollector(proxy=settings.scraper_proxy),
                            {"region": z["subito_regione"], "provinces": [p.lower() for p in z["province"]],
                             "max_price": max_price, "max_pages": int(os.environ.get("RAVENNA_PAGINE", "8")),
                             "cheap_pages": 2}))

        if mode == "opportunita" and os.environ.get("ZONA_TORINO", "1") == "1":
            # 9/11 Torino e dintorni: ogni giro anche gli annunci più recenti del Piemonte (TO, AT, CN, BI, VC)
            from ..zone import ZONE
            z = ZONE["torino"]
            sources.append((SubitoCollector(proxy=settings.scraper_proxy),
                            {"region": z["subito_regione"], "provinces": [p.lower() for p in z["province"]],
                             "max_price": max_price, "max_pages": int(os.environ.get("TORINO_PAGINE", "10")),
                             "cheap_pages": 2}))

        if mode == "opportunita" and os.environ.get("ZONA_ROMA", "1") == "1":
            # 30/11 (cliente: tutte le auto buone entro 100 km da CG Auto Roma Group): ogni giro anche gli annunci più
            # recenti di Roma e dintorni (zone.ROMA_SUBITO: Lazio, Terni, L'Aquila)
            from ..zone import ROMA_SUBITO, SITO_ROMA
            if SITO_ROMA:
                for reg, prov in ROMA_SUBITO.items():
                    sources.append((SubitoCollector(proxy=settings.scraper_proxy),
                                    {"region": reg, "provinces": [p.lower() for p in prov], "max_price": max_price,
                                     "max_pages": int(os.environ.get("ROMA_PAGINE", "10")), "cheap_pages": 2}))

    with connect() as conn:
        from .ciclo import fb_job
        # 12/11 ricontrollo: mercato_nord registra il GIRO con un nome suo; "collect:mercato_nord" (quello che lo rende
        # fatto per 6 giorni e fa avanzare il ciclo dei passi) lo scrive solo fase_mercato_nord, a giro finito
        finish = log_job(conn, "collect:fb_backfill:v2" if mode == "fb_backfill"
                         else fb_job() if mode == "facebook" else "collect:mercato_nord:giro" if mode == "mercato_nord"
                         else os.environ.get("COLLECT_JOB") or f"collect:{mode}")
        from ..pricing.model import prescreen
        from ..pricing.train import load_active
        model = load_active(conn)          # caricato UNA volta: nessuna ricerca nel catalogo per annuncio
        if model is None:
            log.info("nessun modello dei prezzi attivo: filtro rapido con i confronti")
        prov_of = city_provinces(conn) if collector_is_fb(sources) else {}
        if prov_of:
            # provincia anche per gli annunci Facebook già salvati
            n = 0
            for r in conn.execute("SELECT id, city FROM listings WHERE source='facebook' AND province IS NULL "
                                  "AND city IS NOT NULL").fetchall():
                pv = prov_of.get(_norm_city(r["city"]))
                if pv:
                    conn.execute("UPDATE listings SET province=%s WHERE id=%s", (pv, r["id"]))
                    n += 1
            conn.commit()
            stats["facebook:provincia_aggiunta"] += n
        from ..core.dal_testo import completa
        from ..db import db_pieno
        from .tempo_reale import ha_numero_testo, salva_telefono, telefono_subito
        modi_full = ("milano_full", "full_as", "full_sub", "sub_extra", "sub_extra2", "as_extra")
        from . import copertura_lettura as _CL        # 25/11: riga COPERTURA_LETTURA a fine raccolta (solo conteggi)
        _misura = _CL.apri("collect:" + mode)
        for collector, query in sources:
            try:
                for listing in collector.search(query):
                    stats[f"letti:{listing.source}"] += 1
                    if mode == "mercato_nord" and stats[f"letti:{listing.source}"] % 200 == 0 and nord_da_fermare(stats):
                        collector.stop = True            # 12/11: memoria o tempo finiti: si riprende la notte dopo
                        break
                    try:
                        # 3/11 (studio 4, P12): anche qui alimentazione, anno, km, cambio e kW dal testo, come in _salva
                        for k, v in completa({"fuel": listing.fuel, "year": listing.year, "mileage_km": listing.mileage_km,
                                              "gearbox": listing.gearbox, "power_kw": listing.power_kw,
                                              "version_raw": listing.version_raw}, listing.title, listing.description).items():
                            setattr(listing, k, v)
                        normalize_fields(listing)
                    except Exception as e:          # un testo strano non ferma tutta la raccolta
                        stats[f"{collector.source}:scartato_dati"] += 1
                        stats["scarto:dati"] += 1
                        log.warning("annuncio %s non normalizzato: %r", listing.url, e)
                        continue
                    solo_confronto = False
                    if mode in modi_full:
                        if senza_numero(listing):
                            stats["subito:senza_numero_letti"] += 1          # solo contato: si salva sempre
                        if _fuori_regole_raccolta(listing) == "regole":
                            # 3/11 (P5): fuori km/anno si salva lo stesso come confronto (stage 'mercato'), tranne
                            # con il database oltre CE_DB_MAX_GB
                            if db_pieno(conn):
                                stats[f"{listing.source}:fuori_regole_db_pieno"] += 1
                                stats["scarto:db_pieno"] += 1
                                continue
                            stats[f"{listing.source}:fuori_regole"] += 1
                            solo_confronto = True
                    if listing.source in ("facebook", "autoscout24"):
                        # posizione giusta: provincia dal comune; fuori da Milano e dintorni non si salva
                        pv = prov_of.get(_norm_city(listing.city))
                        if pv and not listing.province:
                            listing.province = pv
                        pv = listing.province or pv
                        if mode == "mercato_nord":
                            from ..pricing.ricalcolo import NORD
                            from ..zone import PROVINCE_200KM
                            # 29/11 (mercato per zona): anche le province dei 200 km fuori da NORD (Massa-Carrara):
                            # i suoi commercianti fanno da confronti nella zona Liguria (valore_base.ZONE_MERCATO)
                            if not pv or (pv not in NORD and pv not in PROVINCE_200KM) or pv in ZONA:
                                stats["mercato_nord:fuori"] += 1
                                stats["scarto:fuori_nord"] += 1
                                continue
                        elif mode not in ("incidentate", "modena_inc") and ((pv and pv not in ZONA) or (listing.source == "autoscout24" and not pv)):
                            stats[f"{listing.source}:fuori_zona"] += 1
                            stats["scarto:senza_provincia" if not pv else "scarto:fuori_zona"] += 1
                            continue
                        if listing.province and not listing.region:
                            from ..core.normalize import PROVINCE_REGION
                            listing.region = PROVINCE_REGION.get(listing.province)
                    from ..zone import comune_ok
                    if not comune_ok(listing.province, listing.city):
                        stats[f"{listing.source}:fuori_60km"] += 1
                        stats["scarto:fuori_60km"] += 1
                        continue
                    try:
                        lid, event = upsert_listing(conn, listing)
                    except Exception as e:          # un annuncio con dati assurdi non ferma la raccolta
                        conn.rollback()
                        stats[f"{collector.source}:scartato_dati"] += 1
                        stats["scarto:non_salvato"] += 1
                        log.warning("annuncio %s non salvato: %s", listing.url, str(e)[:120])
                        continue
                    stats["salvati"] += 1
                    if mode == "mercato_nord" and nord_proponibile(listing):
                        # 28/11 (lontane, decisione del cliente): un PRIVATO di una provincia entro 200 km da Milano
                        # (Verona, Vicenza, Trento, Modena, Savona, Imperia, La Spezia, Aosta...) non è più "solo
                        # prezzo": resta un annuncio normale (valutazione e sito come quelli letti dal tempo reale)
                        stats["mercato_nord:privati_200km"] += 1
                    elif mode == "mercato_nord":           # solo prezzo di riferimento: mai proposta
                        conn.execute("UPDATE listings SET stage='mercato', stage_reason='mercato_nord' WHERE id=%s", (lid,))
                    elif solo_confronto:
                        conn.execute("UPDATE listings SET stage='mercato', stage_reason='fuori_regole' "
                                     "WHERE id=%s AND stage IS DISTINCT FROM 'approfondito'", (lid,))
                    if listing.source == "subito":       # sì/no del telefono stabile (mai il numero)
                        salva_telefono(conn, lid, True if (telefono_subito(listing.raw if isinstance(listing.raw, dict) else None)
                                                           or ha_numero_testo(listing.title, listing.description)) else None)
                    if model is not None and event in ("nuovo", "prezzo", "riapparso"):
                        ps = prescreen(model, listing)
                        conn.execute("UPDATE listings SET model_p50=%s, model_p25=%s, prescreen=%s, "
                                     "prescreen_potential=%s WHERE id=%s",
                                     (ps.get("model_p50"), ps.get("model_p25"), ps["esito"],
                                      ps.get("potenziale"), lid))
                        stats[f"prescreen:{ps['esito']}"] += 1
                        if ps["esito"] == "non_interessante":
                            conn.execute("UPDATE listings SET stage='mercato', stage_reason='modello_prezzi' "
                                         "WHERE id=%s AND stage='nuovo'", (lid,))
                    if event in ("prezzo", "riapparso") and not solo_confronto:
                        # prezzo cambiato: l'annuncio va rivalutato
                        conn.execute("UPDATE listings SET stage='nuovo' WHERE id=%s AND stage<>'nuovo'", (lid,))
                        conn.commit()
                        from .tempo_reale import coda_rivaluta    # 9/12: subito nella coda (prima fino a ~24 ore)
                        coda_rivaluta(conn, lid, event)
                    elif event == "nuovo" and listing.seller_type == "privato" and not solo_confronto \
                            and mode not in ("incidentate", "modena_inc"):
                        # 9/12 (B2/P3): anche i NUOVI privati del cron nella coda del tempo reale (prima aspettavano
                        # il giro della zona o le utilitarie). Tetto per ora e controlli (stadio 'nuovo', anno, km,
                        # niente danni) in coda_letture; TR_CODA_LETTURE=0 spegne. Mai le incidentate.
                        conn.commit()
                        from .tempo_reale import coda_letture
                        coda_letture(conn, [(lid, "nuovo")], f"cron:{mode}", stats)
                    stats[f"{collector.source}:{event}"] += 1
                    if listing.source == "autoscout24" and event == "nuovo" and listing.seller_type == "privato" \
                            and doppione_altro_sito(conn, listing, lid):
                        stats["autoscout24:doppione_altro_sito"] += 1
                    conn.commit()
                    obiettivo = int(os.environ.get("AUTOSCOUT_OBIETTIVO", "30000"))
                    if mode == "autoscout_massiva" and stats["autoscout24:nuovo"] >= obiettivo:
                        collector.stop = True
                        log.info("autoscout: obiettivo di %d annunci nuovi raggiunto", obiettivo)
                        break
                    if mode == "roma":
                        letti = sum(v for k, v in stats.items() if k.split(":")[0] == collector.source)
                        if letti >= int(os.environ.get("ROMA_OBIETTIVO", "60000")) // 2:
                            collector.stop = True
                            log.info("roma: %s, obiettivo raggiunto (%d annunci letti)", collector.source, letti)
                            break
                    if mode == "as5k" and sum(v for k, v in stats.items() if k.startswith("autoscout24:")) \
                            >= int(os.environ.get("AS5K_OBIETTIVO", "60000")):
                        collector.stop = True
                        log.info("as5k: obiettivo raggiunto")
                        break
                    if mode == "economiche" and sum(v for k, v in stats.items() if ":" in k and k.split(":")[0] in ("subito", "autoscout24")) \
                            >= int(os.environ.get("ECONOMICHE_OBIETTIVO", "20000")):
                        collector.stop = True
                        log.info("economiche: obiettivo raggiunto")
                        break
                    if mode == "lombardia":
                        # metà dell'obiettivo per ciascun sito, così ci sono sia Subito sia AutoScout24
                        letti = sum(v for k, v in stats.items() if k.split(":")[0] == collector.source)
                        if letti >= int(os.environ.get("LOMBARDIA_OBIETTIVO", "60000")) // 2:
                            collector.stop = True
                            log.info("lombardia: %s, obiettivo raggiunto (%d annunci letti)", collector.source, letti)
                            break
                    if event == "nuovo" and stats[f"{collector.source}:nuovo"] % 1000 == 0:
                        log.info("raccolta %s: %d annunci nuovi finora", mode, stats[f"{collector.source}:nuovo"])
            except Exception:
                log.exception("collettore %s fallito", collector.source)
                stats[f"{collector.source}:errore"] += 1
            for sid, n in getattr(collector, "done_sids", []):   # lotti Facebook importati: non si riscaricano
                conn.execute("INSERT INTO fb_snapshots (sid, rows) VALUES (%s,%s) ON CONFLICT (sid) DO NOTHING", (sid, n))
            conn.commit()
        _CL.chiudi(_misura, nuovi={f: int(stats.get(f + ":nuovo", 0)) for f in ("subito", "autoscout24")
                                   if any(k.startswith(f + ":") or k == "letti:" + f for k in stats)})
        # Si segnano gli scomparsi solo se la raccolta è andata a buon fine,
        # altrimenti un blocco del sito farebbe "sparire" tutto.
        # 3/11: e solo con una PROVA per ogni annuncio (pagina aperta: 404/410, rimando alla ricerca, "scaduto").
        # Prima tutti quelli non visti da 36 ore diventavano 'scomparso' (= venduti per i prezzi), ma la ricerca
        # della notte legge solo gli annunci più recenti: migliaia di auto ancora in vendita risultavano vendute.
        seen = sum(v for k, v in stats.items() if k.startswith("subito:") and k != "subito:errore")
        if mode == "mercato" and not stats["subito:errore"] and seen > 200:
            try:
                from .verify import scomparsi_con_prova
                esito = scomparsi_con_prova(conn, "subito", not_seen_hours=36)
                stats["subito:scomparsi"] = int(esito.get("scomparso", 0))
                stats["subito:scomparsi_controllati"] = sum(v for k, v in esito.items() if k in ("attivo", "scomparso", "errore"))
            except Exception as e:          # nessuno segnato senza prova
                conn.rollback()
                log.warning("scomparsi Subito non controllati: %s", str(e)[:200])
        conn.commit()
        # Riepilogo della qualità dei dati raccolti nell'ultima ora (visibile nei log)
        for q in conn.execute(
                """SELECT source, count(*) AS n,
                          round(100.0*avg((make IS NOT NULL)::int)) AS marca,
                          round(100.0*avg((model IS NOT NULL)::int)) AS modello,
                          round(100.0*avg((year IS NOT NULL)::int)) AS anno,
                          round(100.0*avg((mileage_km IS NOT NULL)::int)) AS km,
                          round(100.0*avg((price_eur IS NOT NULL)::int)) AS prezzo,
                          round(100.0*avg((province IS NOT NULL OR city IS NOT NULL)::int)) AS zona,
                          round(100.0*avg((seller_type='privato')::int)) AS privati,
                          round(100.0*avg((EXISTS (SELECT 1 FROM listing_photos p WHERE p.listing_id=listings.id))::int)) AS foto
                   FROM listings WHERE last_seen_at > now() - interval '1 hour' GROUP BY source""").fetchall():
            log.info("QUALITA %s: %s annunci | %% presenti: marca %s, modello %s, anno %s, km %s, prezzo %s, "
                     "zona %s, foto %s | privati %s%%", q["source"], q["n"], q["marca"], q["modello"], q["anno"],
                     q["km"], q["prezzo"], q["zona"], q["foto"], q["privati"])
        finish(not any(k.endswith(":errore") for k in stats) and not stats.get("mercato_nord:interrotto"), dict(stats))
        if os.environ.get("PASSI_JOB") and not any(k.endswith(":errore") for k in stats) \
                and not stats.get("mercato_nord:interrotto"):          # 12/11: i passi fatti restano per la ripresa
            from . import passi
            passi.finito(os.environ["PASSI_JOB"])
    log.info("raccolta %s: %s", mode, dict(stats))
    log.warning("RACCOLTA_SCARTI %s", json.dumps(riepilogo_scarti(stats)))
    return stats


def nord_proponibile(listing) -> bool:
    """28/11 (lontane e Subito 200 km, decisione del cliente: "far arrivare alla valutazione e al sito le auto già
    lette delle province lontane"). Prima mercato_nord segnava OGNI annuncio letto fuori dalla zona (zone.tutte(): Milano
    a 150 km e Torino) come stage 'mercato' / 'mercato_nord' ("mai proposta", valutazione.NON_PROPOSTE), a ogni ciclo
    e senza condizioni: i privati di Verona, Vicenza, Trento, Modena, Savona, Imperia, La Spezia e Aosta, già nel
    database da lì, restavano "solo prezzo" anche dopo il raggio di 200 km (la lettura li trovava "invariati" e non
    toccava lo stadio; utilitarie e promozione li escludono). Ora un privato di una provincia che la lettura tiene
    (zone.province_lettura, 200 km) è un annuncio normale; i commercianti restano prezzi di riferimento."""
    from ..zone import province_lettura
    pv = str(getattr(listing, "province", "") or "").upper()
    return getattr(listing, "seller_type", None) == "privato" and pv in province_lettura()


NORD_RSS_MB = 420          # MB: oltre si ferma (512 MB del cron mercato, margine per il salvataggio)
NORD_ORE_MAX = 9.5         # ore dall'avvio del cron: poi c'è il modello AI dei prezzi (entro 10,5) e il limite di 12


def chiave_ciclo_nord(conn=None) -> str:
    """Chiave dei passi di mercato_nord = numero del CICLO (giri finiti finora): i passi fatti valgono finché il giro
    non è finito, anche se servono più notti o si passa a un'altra settimana (prima la chiave cambiava ogni settimana e
    un giro lungo ripartiva da zero). Finito il ciclo (riga 'collect:mercato_nord'), il prossimo riparte da capo.
    Senza database: chiave del mese."""
    try:
        if conn is None:
            from ..db import connect as _cn
            with _cn() as c:
                return chiave_ciclo_nord(c)
        r = conn.execute("SELECT count(*) AS n FROM job_runs WHERE job='collect:mercato_nord' AND ok").fetchone()
        return f"collect:mercato_nord:ciclo{int(r['n']) + 1}"
    except Exception:
        return "collect:mercato_nord:" + time.strftime("%Y-%m")


def nord_da_fermare(stats, ora: float | None = None, rss=None) -> bool:
    """12/11 (buchi della raccolta §2.3/§4.1): mercato_nord si ferma DA SOLO, pulito, prima che Render lo uccida
    (fuori memoria l'11/11 e il 4/11, 12 ore il 10/11): passi fatti salvati, ripresa la notte dopo, modello AI dei
    prezzi addestrato comunque. Memoria: prima si prova a restituirla (gc + malloc_trim)."""
    import time as _t
    from .. import memoria
    t0 = float(os.environ.get("CRON_T0") or _t.time())
    ore = ((ora if ora is not None else _t.time()) - t0) / 3600
    if ore >= float(os.environ.get("NORD_ORE_MAX") or NORD_ORE_MAX):
        stats["mercato_nord:interrotto"] = stats["mercato_nord:interrotto_tempo"] = 1
        log.warning("MERCATO_NORD fermato: già %.1f ore dall'avvio del cron (si riprende la notte dopo)", ore)
        return True
    limite = float(os.environ.get("NORD_RSS_MB") or NORD_RSS_MB)
    mis = rss or memoria.rss_mb
    if mis() >= limite:
        memoria.rilascia("mercato_nord", forza=True)
        if mis() >= limite:
            stats["mercato_nord:interrotto"] = stats["mercato_nord:interrotto_memoria"] = 1
            log.warning("MERCATO_NORD fermato: memoria %.0f MB (limite %.0f), si riprende la notte dopo", mis(), limite)
            return True
    return False


def fase_mercato_nord() -> dict:
    """mercato_nord + riga 'collect:mercato_nord' (quella che lo rende "fatto" per 6 giorni) SOLO se finito davvero."""
    from ..db import connect as _cn
    st_n = run("mercato_nord")
    if not st_n.get("mercato_nord:interrotto") and not any(k.endswith(":errore") for k in st_n):
        with _cn() as _c:
            _c.execute("INSERT INTO job_runs (job, finished_at, ok, stats) VALUES (%s, now(), true, %s)",
                       ("collect:mercato_nord", json.dumps(dict(st_n), default=str)))
            _c.commit()
    log.warning("MERCATO_NORD %s", dict(st_n))
    return dict(st_n)


def riepilogo_scarti(stats) -> dict:
    """3/11 (studio 4 §4.1): una riga per giro con letti, salvati e ogni scarto (letti = salvati + scarti)."""
    letti = sum(v for k, v in stats.items() if k.startswith("letti:") and isinstance(v, int))
    scarti = {k.split(":", 1)[1]: v for k, v in stats.items() if k.startswith("scarto:") and isinstance(v, int) and v}
    return {"letti": letti, "salvati": int(stats.get("salvati", 0)), "scarti": scarti,
            "non_contati": letti - int(stats.get("salvati", 0)) - sum(scarti.values())}


ZC_PROVINCE_DEFAULT = "MI,MB,BG,BS,CO,CR,LC,LO,MN,PV,SO,VA,NO,PC"


def province_zona(lista: str | None = None) -> list[str]:
    """15/11 (punto 2): province del giro della zona = quelle della lista (ZC_PROVINCE, altrimenti il default) PIÙ
    sempre quelle del sito (sito_regole.PROVINCE_100KM, Novara e Piacenza comprese), senza dipendere da Render.
    Le extra già presenti (Mantova, Sondrio, ...) restano, nello stesso ordine. ZC_PROVINCE_SITO=0 torna alla sola lista."""
    pv = []
    for p in (lista if lista is not None else os.environ.get("ZC_PROVINCE", ZC_PROVINCE_DEFAULT)).split(","):
        p = p.strip().upper()
        if p and p not in pv:
            pv.append(p)
    if os.environ.get("ZC_PROVINCE_SITO", "1") == "1":
        from ..web.sito_regole import PROVINCE_100KM
        pv += [p for p in sorted(PROVINCE_100KM) if p not in pv]
    return pv


def lavori_zona(esito: dict, nome: str = "zona_cron:giro") -> None:
    """3/11 (studio 4): dopo il giro della zona. 1) il giro si registra in job_runs ('zona_cron:giro', con i
    contatori degli scarti); 2) AutoScout24: gli annunci non visti nelle ultime riletture si controllano uno per uno
    e diventano 'scomparso' solo con una prova (pagine gratuite; prima le AutoScout sparite restavano attive per
    sempre e non erano mai vendute). Solo se il giro ha letto davvero AutoScout24 (un blocco non fa sparire nulla)."""
    from ..db import connect as _cn, log_job as _lj
    try:
        with _cn() as c:
            _lj(c, nome)(True, {k: v for k, v in esito.items() if isinstance(v, (int, float, str))})
    except Exception as e:
        log.warning("ZONA_CRON non registrata: %s", str(e)[:200])
    letti_as = sum(v for k, v in esito.items() if k.startswith("letti_autoscout") and isinstance(v, int))
    if os.environ.get("AS_SCOMPARSI", "1") != "1" or letti_as < int(os.environ.get("AS_SCOMPARSI_MIN_LETTI", "200")):
        return
    ore_non_visti = int(os.environ.get("AS_NON_VISTI_ORE", "8"))
    if esito.get("lettura_incrementale"):
        # 12/11 revisione: anche dopo un giro incrementale, ma SOLO gli annunci non visti dall'inizio dell'ultimo giro
        # completo (quelli dopo l'incrementale non li rilegge apposta). Senza giro completo registrato: niente.
        if not esito.get("incr_ore_dal_completo"):
            return
        ore_non_visti = max(ore_non_visti, int(esito["incr_ore_dal_completo"]))
    try:
        from .benzina_mi import PROVINCE_100
        from .verify import scomparsi_con_prova
        zona = list(PROVINCE_100)
        if nome.startswith("zona_cron"):          # 15/11 (punto 2): il controllo delle sparite sempre sulle province del sito
            zona += [p for p in province_zona(",".join(PROVINCE_100)) if p not in zona]
            # 15/11 (revisione): anche le province extra del giro di Torino (AL, NO): Torino dopo la zona non legge più
            # AutoScout24, quindi le sue sparite si controllano qui
            if torino_dopo_zona():
                zona += [p for p in (x.strip().upper() for x in os.environ.get("TORINO_PROVINCE_EXTRA", "AL,NO").split(","))
                         if p and p not in zona]
        with _cn() as c:
            fin = _lj(c, "scomparsi:autoscout24")
            st = scomparsi_con_prova(c, "autoscout24", not_seen_hours=ore_non_visti,
                                     limite=int(os.environ.get("AS_SCOMPARSI_MAX", "600")),
                                     minuti=float(os.environ.get("AS_SCOMPARSI_MINUTI", "20")),
                                     pausa=(0.5, 1.2), zona=zona)
            fin(not st.get("eccezione"), dict(st))
    except Exception as e:
        log.warning("SCOMPARSI autoscout24 non controllati (nessuno segnato senza prova): %s", str(e)[:200])


def lavori_cron() -> None:
    """3/11 (studio 4): lavori di qualità dei dati, solo nel cron (mai nel sito, 512 MB), ognuno indipendente:
    indice su vehicle_id per le ripubblicazioni (CONCURRENTLY), rinormalizzazione dello storico (una volta per
    versione delle regole, riprende dopo un riavvio), rilettura settimanale di Subito (gratuita, a pezzi)."""
    if os.environ.get("ZONA_CRON") != "1":
        return
    if os.environ.get("INDICE_VEICOLO", "1") == "1":
        try:
            from ..db import assicura_indice_veicolo
            esito = assicura_indice_veicolo()
            if esito != "pronto":
                log.warning("INDICE_VEICOLO %s", esito)
        except Exception as e:
            log.warning("INDICE_VEICOLO non riuscito: %s", str(e)[:200])
    if os.environ.get("RINORMALIZZA", "1") == "1":
        try:
            lavoro_rinormalizza()
        except Exception as e:
            log.warning("RINORMALIZZA non riuscito: %s", str(e)[:200])
    if os.environ.get("RILETTURA_SUBITO", "1") == "1":
        try:
            from .ciclo import _due
            if _due("rilettura_subito", int(os.environ.get("RS_ORE", str(24 * 7)))):
                from .tempo_reale import rilettura_subito
                rilettura_subito()
        except Exception as e:
            log.warning("RILETTURA_SUBITO non riuscita: %s", str(e)[:200])


def tempo_ok(fase: str, entro_ore: float, t0: float, ora: float | None = None) -> bool:
    """4/11: il cron "opportunità" andava oltre le 12 ore di Render (zona 4 h + Subito 1,5 h + confronti + supercar
    1,5 h + ricalcolo ~4 h) e veniva fermato a metà, ogni volta. Ogni fase parte solo se c'è ancora tempo
    (CRON_ORE_<FASE> da Render): quello che resta fuori lo fa il giro dopo (le fasi hanno già il loro _due)."""
    import time as _t
    limite = float(os.environ.get("CRON_ORE_" + fase.upper(), str(entro_ore)))
    passate = ((ora if ora is not None else _t.time()) - t0) / 3600
    if passate < limite:
        return True
    log.warning("TEMPO_CRON %s rimandata al prossimo giro: già %.1f ore (limite %.1f)", fase, passate, limite)
    return False


def ore_confronti() -> float:
    """15/11 (punto 5): i confronti extra (1-2 ore) partono solo entro 3 ore dall'avvio del cron (prima 6): nei giri
    lunghi (giro completo della zona) passano al run dopo, che è più corto. Il limite torna a 6 se non girano da
    CE_ATTESA_MAX_ORE (36) ore o se la città letta meno di recente è oltre CE_ORE + 24 ore (confronti_extra.in_ritardo),
    così il turno resta lontano dai 10 giorni di freschezza dei confronti. CRON_ORE_CONFRONTI su Render vince sempre."""
    try:
        from .ciclo import _due
        if _due("confronti_extra", int(os.environ.get("CE_ATTESA_MAX_ORE", "36"))):
            return 6.0
        from . import confronti_extra as CE              # 15/11 revisione: una città oltre CE_ORE + 24 ore: 6 ore
        if CE.in_ritardo():
            return 6.0
    except Exception:
        return 6.0
    return 3.0


def tempo_schede_pagine(t0: float, ora: float | None = None) -> float:
    """12/11: secondi concessi alla lettura delle pagine (scheda tecnica) a fine giro opportunità. Il giro dura 6–10
    ore: la fase parte fino a 10 ore (CRON_ORE_SCHEDE_PAGINE) e dura al massimo 20 minuti, mai oltre 10,3 ore dall'avvio
    (poi c'è _ai_prezzi entro 10,5 e il limite di Render a 12). 0 = non parte."""
    import time as _t
    ora = ora if ora is not None else _t.time()
    if not tempo_ok("schede_pagine", 10, t0, ora):
        return 0.0
    resto = 10.3 * 3600 - (ora - t0)
    return max(0.0, min(1200.0, resto)) if resto >= 60 else 0.0


def _schede_pagine(t0: float, giro=None) -> None:
    """Scheda tecnica (pagina dell'annuncio) delle auto sul sito e candidate; SCHEDA_PAGINE=0 la spegne.
    16/11: col giro corto mai oltre il tetto del giro (meno 5 minuti)."""
    secondi = tempo_schede_pagine(t0)
    if giro is not None:
        secondi = min(secondi, max(0.0, (giro.resto_min() - 5) * 60))
    if secondi <= 0:
        return
    from . import schede_auto
    schede_auto.giornaliero(tempo_s=secondi)


def _ai_prezzi():
    """Dopo la raccolta (ogni 3 ore e ogni notte): il modello AI dei prezzi si riaddestra su tutti gli annunci e
    riscrive le stime (tabella stima_ai). Gira qui, nel lavoro programmato, per non pesare sulla memoria del sito."""
    if os.environ.get("AI_PREZZI", "1") != "1":
        return
    try:
        # il processo della raccolta viene SOSTITUITO da quello dell'AI: la memoria usata dalla raccolta si libera
        # tutta (contenitore da 512 MB). Dopo questa riga non si torna più qui.
        sys.stdout.flush()
        sys.stderr.flush()
        os.execv(sys.executable, [sys.executable, "-m", "dealfinder.pricing.ai_prezzi"])
    except Exception as e:
        log.warning("AI_PREZZI non avviato: %s", str(e)[:300])


def giro_zona(completo: bool | None = None) -> bool:
    """Giro della zona (raccolta + scelta sulla base di tutte le auto + valutazione e pubblicazione), estratto dal blocco
    del cron opportunità il 16/11 (fond-server) senza cambiare nulla dentro. completo=None: come prima (completo ogni
    ZC_COMPLETO_ORE ore); False: solo lettura incrementale (giro ogni 3 ore); True: giro completo (passo notturno).
    Ritorna True se la lettura è finita senza blocchi (per il giro di Torino dopo la zona)."""
    _zona_letta = False
    try:
        from .ciclo import _due
        if _due("zona_cron", int(os.environ.get("ZC_ORE", "3"))):
            for k, v in {"BENZ_CAP": os.environ.get("ZC_CAP", "20121"), "BENZ_RAGGIO": os.environ.get("ZC_RAGGIO", "130"), "BENZ_CAP_EXTRA": os.environ.get("ZC_CAP_EXTRA", "25121:90"),
                         "BENZ_MIN": os.environ.get("ZC_MIN", "1000"), "BENZ_PMAX": os.environ.get("ZC_MAX", "70000"),   # 31/10: anche 50-70k (prima nessuno le guardava)
                         "BENZ_PROVINCE": ",".join(province_zona()),   # 15/11: sempre anche quelle del sito
                         "BENZ_SOLO_PRIVATI": "1", "BENZ_RACCOLTA_TUTTI": os.environ.get("ZC_RACCOLTA_TUTTI", "1"), "BENZ_SUB_PROFONDA": os.environ.get("ZC_SUB_PROFONDA", "0"), "BENZ_SUB_PASSO": os.environ.get("ZC_SUB_PASSO", "1000"), "BENZ_SUB_PAG_FASCIA": os.environ.get("ZC_SUB_PAG_FASCIA", "10"), "BENZ_TUTTI_CARB": "1",
                         "BENZ_DAL": os.environ.get("ZC_DAL", "2026-10-01 00:00"), "BENZ_SUB_PAGINE": os.environ.get("ZC_SUB_PAGINE", "200"),
                         "BENZ_MAX": os.environ.get("ZC_CANDIDATE", "2500"), "BENZ_SOGLIA": os.environ.get("ZC_SOGLIA", "0.92"),
                         "BENZ_PARALLELI": os.environ.get("ZC_PARALLELI", "3"), "BENZ_SOLO_VALUTA": os.environ.get("ZC_SOLO_VALUTA", "0"),
                         "BENZ_VAL_PEZZO": os.environ.get("ZC_VAL_PEZZO", "80"), "BENZ_TEL_PARALLELI": os.environ.get("ZC_TEL_PARALLELI", "3"),
                         "BENZ_G_MAX": os.environ.get("ZC_G_MAX", "400000")}.items():
                os.environ[k] = v
            if os.environ.get("ZONA_TORINO", "1") == "1":
                # 9/11 (cliente: presentazione a Torino): nel giro della zona anche Torino e dintorni, con una
                # ricerca AutoScout24 in più centrata su Torino (Milano + 130 km arriva appena a Torino)
                from ..zone import TORINO
                pv = [p for p in os.environ["BENZ_PROVINCE"].split(",") if p.strip()]
                os.environ["BENZ_PROVINCE"] = ",".join(pv + [p for p in TORINO if p not in pv])
                # 9/12 (P4): le province aggiunte per Torino hanno posti SEPARATI tra le candidate (benzina_mi.
                # parametri_posti, BENZ_POSTI_SECONDE, default 10% del tetto): prima prendevano i posti della Lombardia
                # nello stesso LIMIT, pur avendo il loro giro (giro_torino, 1.500 posti). La lettura resta uguale.
                os.environ["BENZ_PROVINCE_SECONDE"] = ",".join(p for p in TORINO if p not in pv)
                extra = os.environ.get("BENZ_CAP_EXTRA", "")
                if "10121:" not in extra:
                    os.environ["BENZ_CAP_EXTRA"] = ",".join(x for x in (extra, os.environ.get("ZC_TORINO_CAP", "10121:100")) if x)
            from . import benzina_mi as B
            from . import incrementale as INC                 # 12/11: giro completo solo ogni ZC_COMPLETO_ORE ore
            _completo = INC.completo_dovuto("zona_cron") if completo is None else bool(completo)
            os.environ["BENZ_INCREMENTALE"] = "0" if _completo else "1"
            os.environ["BENZ_INCR_NOME"] = "zona_cron"
            try:
                esito = B.giro()
            finally:
                os.environ.pop("BENZ_INCREMENTALE", None)
                os.environ.pop("BENZ_INCR_NOME", None)
                os.environ.pop("BENZ_PROVINCE_SECONDE", None)   # 9/12 (P4): solo per il giro della zona
            # 15/11: lettura finita senza blocchi (letture con errori: il giro di Torino rilegge da sé)
            _zona_letta = not esito.get("lettura_errori") and bool(esito.get("letti_subito") or esito.get("letti_autoscout"))
            if _completo:
                INC.segna_completo("zona_cron", esito)
            log.warning("ZONA_CRON fatta (%s): %s", "completa" if _completo else "incrementale",
                        {k: v for k, v in esito.items() if isinstance(v, int)})
            lavori_zona(esito)
            return _zona_letta
    except Exception as e:
        log.warning("ZONA_CRON non riuscita: %s", str(e)[:300])
    return _zona_letta


def esegui_voce(voce: str, _t0_loop: float) -> dict | None:
    """Una voce di COLLECT_PRIMA (lead, ricalcolo, benzina, ...): stesso codice di prima, estratto il 16/11 (fond-server)
    per poterla fare a turno. Ritorna l'esito, None se la voce non è conosciuta."""
    import time
    from ..db import connect
    if voce.startswith("lusso60"):                                 # 20/10: auto 60-200k di continuo
        from . import lusso as L
        os.environ.setdefault("LUSSO_LOG", "0")
        anno = os.environ.get("ANNO_MINIMO")
        os.environ["ANNO_MINIMO"] = os.environ.get("LUSSO_ANNO_MIN", "1990")     # anche auto d'epoca e youngtimer
        try:
            esito = {"tenute": L.raccolta_60k()}
        finally:
            if anno is None:
                os.environ.pop("ANNO_MINIMO", None)
            else:
                os.environ["ANNO_MINIMO"] = anno
    elif voce.startswith("privlusso"):                             # 20/10: privati 60-200k contro la base prezzi
        from . import privati_lusso as P
        esito = P.giro()
    elif voce.startswith("leadsub"):                               # 21/10: alta gamma da Subito
        from . import lusso as L
        esito = {"trovati": L.lead_subito_alta()}
    elif voce.startswith("leadsp"):
        from . import lusso as L
        esito = {"trovati": L.lead_sportive()}
    elif voce.startswith("leadtutti"):                             # 23/10: tutti i commercianti con cellulare (riprende)
        from . import lead_tutti as LT
        os.environ.setdefault("LEADT_GIRO", voce.split(":")[1].split("@")[0] if ":" in voce else "1")
        esito = LT.giro()
    elif voce.startswith("leadeexp"):                              # 27/10: consegna email commercianti (una volta)
        from . import lead_email as LE
        esito = {"esportati": LE.esporta()}
    elif voce.startswith("leademail"):                             # 27/10: email aziendali dei commercianti
        from . import lead_email as LE
        esito = LE.giro()
    elif voce.startswith("leadmaps"):                              # 26/10 notte: commercianti da Google Maps via Apify
        from . import lead_maps as LM
        esito = LM.giro()
    elif voce.startswith("simulamargini"):                         # 12/11: vecchio contro nuovo, solo log
        from ..pricing import simula                               # "simulamargini:1500" = quante valutazioni
        q = voce.split(":")[1].split("@")[0] if ":" in voce else ""
        with connect() as conn:
            esito = simula.esegui(conn, quante=int(q) if q.isdigit() else 1500)
            conn.rollback()
        esito = {k: esito.get(k) for k in ("auto", "sul_sito", "sopra_soglia_solo_grazie_ai_commercianti")}
    elif voce.startswith("provacorrezione"):                       # 4/11: prova correzione anno/km sulle vendute
        from ..pricing import prova_correzione
        with connect() as conn:
            r = prova_correzione.esegui(conn)
        esito = {"usate": r.get("usate"), "decisione": r.get("decisione")}
    elif voce.startswith("ricalcolo"):                             # 24/10 sera: ricalcolo policy qui, non sul sito (512 MB)
        from ..pricing import ricalcolo
        with connect() as conn:
            pol = ricalcolo.esegui(conn)
        with connect() as conn:
            # 9/12 (P5/B4): con le utilitarie a fette (turno utilitarie_fetta, UTIL_FETTE) tutte fatte nelle ultime
            # ore il blocco intero non si rifà (il turno del ricalcolo diventa corto e ci sta nel giro). Se una fetta
            # manca o è vecchia, il blocco intero come prima.
            from . import turni as _tu
            if ricalcolo.fette_tutte_fresche(_tu.ore_dall_ultimo):
                log.warning("UTILITARIE blocco intero saltato: tutte le %d fette fatte nelle ultime ore",
                            ricalcolo.fette_utilitarie())
            else:
                ricalcolo.utilitarie(conn, pubblica=os.environ.get("UTIL_PUBBLICA", "1") == "1")
        try:
            from . import tempo_reale as tr
            tr.con_lucchetto("telefoni", tr.controlla_telefoni)
        except Exception as e:
            log.warning("RICALCOLO telefoni non riuscito: %s", str(e)[:200])
        esito = {k: v for k, v in (pol or {}).items() if isinstance(v, (int, float, str))} or {"fatto": True}
    elif voce.startswith("benzloop"):                              # 21/10 sera: raccolta benzina senza fermarsi
        import subprocess
        from . import benzina_mi as B
        fine_loop = _t0_loop + int(os.environ.get("BENZ_LOOP_MIN", "165")) * 60
        giri, esito = 0, {}
        while time.time() < fine_loop - 20 * 60:
            giri += 1
            esito[f"giro{giri}"] = {k: v for k, v in B.giro().items()
                                    if k in ("letti_subito", "letti_autoscout", "candidate", "pubblicate")}
            if time.time() < fine_loop - 10 * 60:          # modello riaddestrato sui nuovi annunci
                sys.stdout.flush()
                subprocess.run([sys.executable, "-m", "dealfinder.pricing.ai_prezzi"], timeout=1800)
            log.warning("BENZ_LOOP giro %d fatto: %s", giri, esito[f"giro{giri}"])
    elif voce.startswith("benzval"):                               # 21/10: rivaluta la base benzina col modello nuovo
        from . import benzina_mi as B
        vecchi = {k: os.environ.get(k) for k in ("BENZ_SOLO_VALUTA", "BENZ_MAX", "BENZ_SOGLIA")}
        os.environ["BENZ_SOLO_VALUTA"] = "1"
        os.environ["BENZ_MAX"] = os.environ.get("BENZ_VAL_MAX", "15000")
        os.environ["BENZ_SOGLIA"] = os.environ.get("BENZ_VAL_SOGLIA", "0.95")
        try:
            esito = B.giro()
        finally:
            for k, v in vecchi.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
    elif voce.startswith("benzina_mi"):
        from . import benzina_mi as B
        esito = B.giro()
    elif voce.startswith("aiprezzi"):                              # 21/10: modello AI prezzi su tutta la base letta
        import subprocess                                          # processo a parte: memoria pulita a fine giro
        sys.stdout.flush()
        rc = subprocess.run([sys.executable, "-m", "dealfinder.pricing.ai_prezzi"],
                            timeout=int(os.environ.get("AI_PREZZI_TIMEOUT", "5400"))).returncode
        esito = {"codice_uscita": rc}
    else:
        return None
    return esito


def fase_confronti(_t0_loop: float, sempre: bool = False) -> dict:
    """Confronti extra (annunci fuori zona solo come confronti di prezzo): stesso codice di prima, estratto il 16/11.
    sempre=True: senza il controllo CE_ORE_GIRO (lo decide il turno)."""
    from .ciclo import _due
    _ce: dict = {}
    if sempre or _due("confronti_extra:v3", int(os.environ.get("CE_ORE_GIRO", "0"))):   # 1/11: a ogni giro, le città a turno
        from ..db import connect as _cn, log_job as _lj
        from . import confronti_extra as CE
        with _cn() as _c:
            _fin = _lj(_c, "confronti_extra")
            _ce = CE.giro()
            _fin(True, _ce)
        # 1/11 (cliente: "appena entrano le auto nuove della Lombardia sfruttale per fare più confronti"):
        # se sono entrati tanti confronti nuovi o con prezzo cambiato, il ricalcolo dei prezzi parte in questo giro
        _nuovi = sum(v for k, v in (_ce or {}).items() if isinstance(v, int) and (k.endswith(":nuovo") or k.endswith(":prezzo")))
        if _nuovi >= int(os.environ.get("CE_RICALCOLA_DA", "1000")) and tempo_ok("ricalcolo", 4, _t0_loop):
            os.environ["RICALCOLO_SUBITO"] = "1"
            log.warning("CONFRONTI_EXTRA %d confronti nuovi: ricalcolo dei prezzi in questo giro", _nuovi)
    return dict(_ce or {})


def supercar_raccolta() -> dict:
    from . import supercar_eu as SE
    return SE.raccolta()


def supercar_valuta() -> dict:
    from . import supercar_eu as SE
    return SE.valuta()


# ------------------------------------------------------------------ 16/11 (fond-server): giro corto e lavori a turno
# Vedi pipeline/turni.py e FOND_SERVER.md. GIRO_LEGGERO=0 torna al giro di prima (tutto in fila).

def _completo_scaduto(nome: str) -> bool:
    """Nessun giro completo di `nome` ('zona_cron', 'torino_cron') da più di COMPLETO_MAX_ORE ore: il passo notturno non
    sta riuscendo, quindi il giro ogni 3 ore torna a decidere da sé (completo ogni ZC_COMPLETO_ORE, come prima)."""
    from . import turni
    h = turni.ore_dall_ultimo(nome + ":completo")
    lim = float(os.environ.get("COMPLETO_MAX_ORE") or turni.COMPLETO_MAX_ORE)
    return h is None or h > lim


def zona_del_giro(giro=None) -> bool:
    """Giro della zona nel cron ogni 3 ore: solo lettura INCREMENTALE (il completo lo fa il passo notturno), con il
    lucchetto 'zona_cron:lettura' (se la notte sta leggendo tutta la zona, questo giro la salta: i nuovi arrivano anche
    dal tempo reale)."""
    from . import turni
    if not turni.giro_leggero():
        return giro_zona()
    completo = None if _completo_scaduto("zona_cron") else False
    if completo is None:
        log.warning("GIRO zona: nessun giro completo da oltre %s ore, lo decide il giro (come prima)",
                    os.environ.get("COMPLETO_MAX_ORE") or turni.COMPLETO_MAX_ORE)
    with turni.lucchetto("zona_cron:lettura") as preso:
        if not preso:
            log.warning("GIRO zona saltata: la lettura della zona è in corso in un altro processo (notte)")
            return False
        if giro is not None:
            giro.fase("zona")
        return giro_zona(completo)


def torino_del_giro(giro=None, **kw) -> None:
    """Giro di Torino nel cron ogni 3 ore: incrementale (il completo va a turno), lucchetto 'torino_cron:lettura'."""
    from . import turni
    if not turni.giro_leggero() or kw.get("torino_ora"):
        return giro_torino(**kw)
    kw.setdefault("completo", None if _completo_scaduto("torino_cron") else False)
    with turni.lucchetto("torino_cron:lettura") as preso:
        if not preso:
            log.warning("GIRO Torino saltato: lettura di Torino in corso in un altro processo")
            return None
        if giro is not None:
            giro.fase("torino")
        return giro_torino(**kw)


def _voce_e_registra(voce: str, _t0_loop: float) -> dict:
    """Voce di COLLECT_PRIMA + la sua riga di sempre (job = voce, letta da _due), come prima."""
    from ..db import connect, log_job
    if voce.startswith("ricalcolo"):
        os.environ.pop("RICALCOLO_SUBITO", None)
    esito = esegui_voce(voce, _t0_loop)
    if esito is None:
        return {"sconosciuta": True}
    with connect() as conn:
        log_job(conn, voce)(True, esito)
    log.warning("PRIMA %s fatto: %s", voce, esito)
    return esito if isinstance(esito, dict) else {"esito": str(esito)[:200]}


def voci_prima() -> list[str]:
    return [v.strip() for v in (os.environ.get("COLLECT_PRIMA") or "").split(",") if v.strip()]


def ore_voce(voce: str) -> int:
    return int(voce.split("@")[1]) if "@" in voce and voce.split("@")[1].isdigit() else 10000


def turni_dovuti(_t0_loop: float, fatti: set | None = None) -> list:
    """I lavori pesanti dovuti ADESSO, con la stima e il ritardo (pipeline/turni.py sceglie quale far partire)."""
    from . import turni
    from .turni import Turno
    fatti = fatti or set()
    out: list = []

    def metti(nome, ritardo, fn, priorita=0):
        if nome in fatti or ritardo is None:
            return
        out.append(Turno(nome, turni.stima(nome), float(ritardo), fn, priorita))

    if os.environ.get("CONFRONTI_EXTRA") == "1":
        rit = turni.ritardo("turno:confronti_extra", float(os.environ.get("CE_TURNO_ORE") or 24))
        try:
            from . import confronti_extra as CE
            if rit is None and CE.in_ritardo():          # una città oltre la sua freschezza: subito
                rit = 0.0
        except Exception:
            pass
        metti("confronti_extra", rit, lambda: fase_confronti(_t0_loop, sempre=True))
    if os.environ.get("SUPERCAR_EU_CRON") == "1":
        ore_sc = float(os.environ.get("SUPERCAR_EU_ORE") or 24)
        metti("supercar_raccolta", turni.ritardo("turno:supercar_raccolta", ore_sc), supercar_raccolta)
        h_r = turni.ore_dall_ultimo("turno:supercar_raccolta")
        h_v = turni.ore_dall_ultimo("turno:supercar_valuta")
        if "supercar_raccolta" in fatti or (h_r is not None and (h_v is None or h_r < h_v)):
            metti("supercar_valuta", 0.0, supercar_valuta)          # una sola valutazione dopo ogni raccolta
        else:
            metti("supercar_valuta", turni.ritardo("turno:supercar_valuta", ore_sc), supercar_valuta)
    for voce in voci_prima():
        nome = "prima:" + voce
        if voce.startswith("ricalcolo"):
            # 16/11: il ricalcolo una volta al giorno (lo fa anche il cron mercato): conta qualsiasi ricalcolo riuscito
            subito = os.environ.get("RICALCOLO_SUBITO") == "1"
            ore = max(ore_voce(voce), float(os.environ.get("RICALCOLO_ORE_MIN") or 24))
            h = turni.ore_dall_ultimo("ricalcolo", prefisso=True)
            rit = 0.0 if subito else (1000.0 if h is None else (h - ore if h >= ore else None))
            metti(nome, rit, (lambda v=voce: _voce_e_registra(v, _t0_loop)), priorita=1)
        else:
            metti(nome, turni.ritardo(voce, ore_voce(voce)), (lambda v=voce: _voce_e_registra(v, _t0_loop)))
    _rit_f = ritardo_utilitarie_fetta()
    if _rit_f is not None:
        # 9/12 (P5/B4): una fetta delle utilitarie a ogni giro (corta: ~1/8 del blocco), così la rete generale gira
        # davvero anche quando il ricalcolo del giorno non entra nel tempo libero del giro
        metti("utilitarie_fetta", _rit_f, utilitarie_fetta, priorita=1)
    if os.environ.get("ZONA_CRON") == "1" and os.environ.get("TORINO_GIRO", "1") == "1" and turni.giro_leggero():
        # Torino completo (50-72 min) a turno nei giri, una volta al giorno (prima ogni TORINO_COMPLETO_ORE ore)
        ore_tc = float(os.environ.get("TORINO_COMPLETO_TURNO_ORE") or 24)
        h = turni.ore_dall_ultimo("torino_cron:completo")
        rit = 1000.0 if h is None else (h - ore_tc if h >= ore_tc else None)

        def _torino_completo():
            torino_del_giro(None, completo=True, solo_subito=torino_dopo_zona())
            return {"fatto": True}
        metti("torino_completo", rit, _torino_completo)
    return out


def ritardo_utilitarie_fetta() -> float | None:
    """9/12 (P5/B4): ritardo del turno 'utilitarie_fetta' (None = non dovuto o spento). Solo se il ricalcolo è tra le
    voci del cron (le utilitarie girano lì) e UTIL_FETTE > 1. Cadenza 24/n ore × 0,8 (il giro dopo, 3 ore più tardi,
    la trova sempre dovuta)."""
    from ..pricing.ricalcolo import fette_utilitarie
    from . import turni
    n = fette_utilitarie()
    if not n or not any(v.startswith("ricalcolo") for v in voci_prima()):
        return None
    return turni.ritardo("turno:utilitarie_fetta", 24.0 / n * 0.8)


def utilitarie_fetta() -> dict:
    """9/12 (P5/B4): la fetta delle utilitarie fatta da più tempo (ricalcolo.prossima_fetta), con la sua riga in
    job_runs ('utilitarie:fettaKdiN') che dice quando è stata fatta. Stessa funzione e stessa pubblicazione del
    blocco intero."""
    from ..db import connect as _cn, log_job as _lj
    from ..pricing import ricalcolo as RC
    from . import turni
    n = RC.fette_utilitarie()
    k = RC.prossima_fetta(turni.ore_dall_ultimo, n)
    if k is None:
        return {"spento": True}
    with _cn() as c:
        fin = _lj(c, RC.nome_fetta(k, n))
        out: dict = {}
        try:
            with _cn() as conn:
                out = RC.utilitarie(conn, pubblica=os.environ.get("UTIL_PUBBLICA", "1") == "1", fetta=k, fette=n) or {}
        finally:
            fin(bool(out), {kk: v for kk, v in out.items() if isinstance(v, (int, float, str))})
    return {"fetta": k, "fette": n, **{kk: v for kk, v in out.items() if isinstance(v, (int, float, str))}}


AFFAMATO_ORE = 24          # un lavoro in ritardo di oltre un giorno parte anche se la stima supera di poco il tempo


def lavori_a_turno(giro, _t0_loop: float, mode: str) -> None:
    """Lavori pesanti: a turno nel tempo che resta al giro (GIRO_LEGGERO=1), oppure in fila come prima."""
    from . import turni
    if giro is None or not turni.giro_leggero() or mode != "opportunita":
        return _lavori_in_fila(_t0_loop)
    fatti: set = set()
    riserva = float(os.environ.get("GIRO_RISERVA_MIN") or turni.RISERVA_MIN)
    while True:
        cand = turni_dovuti(_t0_loop, fatti)
        if not cand:
            break
        resto = giro.resto_min() - riserva
        t = turni.scegli(cand, resto)
        if t is None:
            primo = turni.ordina(cand)[0]
            if primo.ritardo_ore >= AFFAMATO_ORE and primo.stima_min * 0.85 <= resto:
                t = primo
            else:
                for c in cand:
                    if c.nome not in giro.rimandati:
                        giro.rimandati.append(c.nome)
                log.warning("GIRO lavori rimandati al prossimo giro (restano %.0f min): %s", resto,
                            ", ".join(f"{c.nome} ~{c.stima_min:.0f} min" for c in turni.ordina(cand)))
                break
        giro.fase("turno:" + t.nome)
        turni.esegui(t.nome, t.fn)
        fatti.add(t.nome)
    giro.fase("dopo_turni")


def _lavori_in_fila(_t0_loop: float) -> None:
    """Il giro di prima (GIRO_LEGGERO=0): confronti, COLLECT_PRIMA (ricalcolo per primo), supercar, in fila."""
    if os.environ.get("CONFRONTI_EXTRA") == "1" and tempo_ok("confronti", ore_confronti(), _t0_loop):
        try:
            fase_confronti(_t0_loop)
        except Exception as e:
            log.warning("CONFRONTI_EXTRA non riuscito: %s", str(e)[:300])
    from .ciclo import _due
    for voce in sorted(voci_prima(), key=lambda v: 0 if v.startswith("ricalcolo") else 1):
        try:
            if not _due(voce, ore_voce(voce)) and not (voce.startswith("ricalcolo") and os.environ.get("RICALCOLO_SUBITO") == "1"):
                continue
            if not tempo_ok("ricalcolo" if voce.startswith("ricalcolo") else "prima", 5 if voce.startswith("ricalcolo") else 8, _t0_loop):
                continue
            _voce_e_registra(voce, _t0_loop)
        except Exception as e:
            log.warning("PRIMA %s non riuscito: %s", voce, str(e)[:300])
    if os.environ.get("SUPERCAR_EU_CRON") == "1" and tempo_ok("supercar", 7, _t0_loop):
        try:
            if _due("supercar_eu", int(os.environ.get("SUPERCAR_EU_ORE", "24"))):
                from ..db import connect as _cn, log_job as _lj
                with _cn() as _c:
                    fin = _lj(_c, "supercar_eu")     # 16/11: prima mai scritta, quindi supercar a OGNI giro
                    st = {"raccolta": supercar_raccolta(), "valuta": supercar_valuta()}
                    fin(True, {k: len(v) if isinstance(v, dict) else v for k, v in st.items()})
        except Exception as e:
            log.warning("SUPERCAR nel cron non riuscito: %s", str(e)[:300])


NOTTE_FINE_ORE = 10.0      # ore dall'avvio del cron mercato entro cui la zona completa deve finire (poi ai_prezzi)
NOTTE_ZONA_ORE = 14        # zona completa dovuta se l'ultima è INIZIATA da oltre 14 ore: ogni notte, mai oltre 24 ore
RENDER_ORE_MAX = 11.5      # margine dentro le 12 ore dei cron di Render: oltre non parte nessun lavoro
STIMA_ZONA_COMPLETA_MIN = 285
_TURNO_COMPLETO = {"zona_cron": "turno:zona_completo", "torino_cron": "turno:torino_completo"}


def ore_dal_completo(nome: str) -> float | None:
    """Ore dall'INIZIO dell'ultima lettura completa di `nome` ('zona_cron', 'torino_cron').
    Correzione del giudice (16/11): '<nome>:completo' si scrive a FINE lettura (zona ~09:45 UTC), quindi la notte dopo
    (~04:50) risultavano ~19 ore < 20 e la zona completa saltava una notte su due (~43 ore). Ora conta l'inizio del
    turno notturno ('turno:zona_completo'); se dopo c'è stato un completo più recente (ripiego del giro ogni 3 ore,
    fine registrata oltre 8 ore dopo l'inizio del turno) conta quello."""
    from . import turni
    h_inizio = turni.ore_dall_ultimo(_TURNO_COMPLETO[nome])
    h_fine = turni.ore_dall_ultimo(nome + ":completo")
    if h_inizio is None:
        return h_fine
    if h_fine is not None and h_fine < h_inizio - 8:
        return h_fine
    return h_inizio


def _completo_dovuto_oggi(nome: str) -> bool:
    h = ore_dal_completo(nome)
    return h is None or h >= float(os.environ.get("NOTTE_ZONA_ORE") or NOTTE_ZONA_ORE)


def notte_dovuta(t0: float, ora: float | None = None) -> bool:
    """Il cron mercato fa il passo notturno? Sì se tocca alla zona completa o se ci sono lavori lunghi in coda."""
    if os.environ.get("NOTTE", "1") == "0":
        return False
    if zona_notte_ok(t0, ora):
        return True
    try:
        from . import coda_lavori
        with coda_lavori._connetti() as c:
            coda_lavori.assicura(c)
            r = c.execute("SELECT count(*) AS n FROM coda_lavori WHERE stato = 'in_coda' AND lungo").fetchone()
        return bool(r and int(r["n"]))
    except Exception:
        return False


def zona_notte_ok(t0: float, ora: float | None = None) -> bool:
    """Il passo notturno fa stanotte la zona completa? Sì se è dovuta (ultima iniziata da oltre NOTTE_ZONA_ORE ore) e
    c'è tempo per finirla entro NOTTE_FINE_ORE dall'avvio del cron. Non cede più il posto a mercato_nord (che riprende
    da dove era arrivato, anche in più notti): così la zona completa c'è almeno una volta ogni 24 ore.
    NOTTE_CEDE_A_NORD=1 torna a cedere (al massimo 36 ore senza zona completa)."""
    import time as _t
    from . import turni
    if os.environ.get("NOTTE", "1") == "0" or not turni.giro_leggero():
        return False
    if not _completo_dovuto_oggi("zona_cron"):
        return False
    h = ore_dal_completo("zona_cron")
    if os.environ.get("NOTTE_CEDE_A_NORD") == "1":
        try:
            from .ciclo import _due
            nord = os.environ.get("MERCATO_NORD", "1") == "1" and _due("collect:mercato_nord", 24 * 6)
        except Exception:
            nord = False
        if nord and h is not None and h < 36:
            log.warning("NOTTE: stanotte tocca a mercato_nord, zona completa domani (ultima %.0f ore fa)", h)
            return False
    passate = ((ora if ora is not None else _t.time()) - t0) / 3600
    stima = turni.stima("zona_completo", STIMA_ZONA_COMPLETA_MIN) / 60
    if passate + stima > float(os.environ.get("NOTTE_FINE_ORE") or NOTTE_FINE_ORE):
        log.warning("NOTTE: zona completa non parte, già %.1f ore dall'avvio + stima %.1f ore (ripiego: il giro ogni "
                    "3 ore la fa da sé dopo %s ore senza)", passate, stima, os.environ.get("COMPLETO_MAX_ORE") or turni.COMPLETO_MAX_ORE)
        return False
    return True


def avvia_notte(t0: float) -> None:
    """Dal cron mercato: passo notturno in un processo NUOVO (os.execve) il cui ambiente è già quello giusto PRIMA di
    ogni import: variabili copiabili del cron opportunità (fotografia), senza quelle che ha solo il mercato, segreti e
    variabili di processo del mercato. Senza fotografia: ambiente del mercato e solo i lavori in coda. Non ritorna."""
    from . import turni
    info = turni.carica_config() if zona_notte_ok(t0) else None
    if info:
        env = turni.ambiente_notte(dict(os.environ), info[0])
        env["NOTTE_CONFIG"], env["NOTTE_IMPRONTA_ATTESA"] = "1", info[1]
    else:
        env = dict(os.environ)
        env["MERCATO_ENV_PRIMA"] = json.dumps(turni.variabili_da_copiare(os.environ))
    env["MERCATO_NOTTE_FASE"] = "1"
    sys.stdout.flush()
    sys.stderr.flush()
    os.execve(sys.executable, [sys.executable, "-m", "dealfinder.pipeline.collect", "mercato"], env)


def lavori_in_coda_lunghi() -> int:
    try:
        from . import coda_lavori
        with coda_lavori._connetti() as c:
            coda_lavori.assicura(c)
            r = c.execute("SELECT count(*) AS n FROM coda_lavori WHERE lungo AND stato IN ('in_coda', 'errore')").fetchone()
        return int(r["n"]) if r else 0
    except Exception:
        return 0


def avvia_lavori_notte() -> None:
    """Dal processo notturno, finita la zona: i lavori lunghi in coda in un processo NUOVO (os.execve, ambiente del
    mercato), così in nessun momento convivono due processi pesanti (cron a 512 MB). Non ritorna se ci sono lavori."""
    if not lavori_in_coda_lunghi():
        return
    env = dict(os.environ)
    env["MERCATO_LAVORI_FASE"] = "1"
    sys.stdout.flush()
    sys.stderr.flush()
    os.execve(sys.executable, [sys.executable, "-m", "dealfinder.pipeline.collect", "mercato"], env)


def fase_lavori_notte(t0: float) -> dict:
    """Processo pulito e leggero: esegue i lavori lunghi in coda, ognuno in un suo processo, solo se la durata prevista
    sta nel tempo, sempre entro RENDER_ORE_MAX (11,5) ore dall'avvio del cron. 29/11: fino a
    coda_lavori.CRON_PARALLELI_MAX (2) insieme invece che uno alla volta; la seconda parte solo se TUTTO il container
    (cgroup) è sotto CRON_MEMORIA_QUOTA del limite (512 MB), altrimenti aspetta che la prima finisca."""
    import time as _t
    from .. import memoria
    from . import coda_lavori, turni
    giro = turni.Giro("notte_lavori", t0, ore=float(os.environ.get("RENDER_ORE_MAX") or RENDER_ORE_MAX)).apri()
    esito: dict = {}
    try:
        giro.fase("lavori_lunghi")
        resto = min(float(os.environ.get("NOTTE_FINE_ORE") or NOTTE_FINE_ORE) * 60 + 60 - giro.passate_min(),
                    giro.resto_min())
        from . import lavori_parallelo as _lp
        posti = _lp.Posti(coda_lavori.CRON_PARALLELI_MAX)
        esito = coda_lavori.esegui_coda(
            lunghi=True, budget_min=max(0.0, resto), separato=True, posti=posti,
            memoria_alta=lambda: posti.attivi > 0 and memoria.container_alto(coda_lavori.CRON_MEMORIA_QUOTA))
    except Exception as e:
        log.warning("NOTTE lavori in coda non fatti: %s", str(e)[:200])
    finally:
        giro.chiudi(True, lavori=json.dumps(esito, default=str)[:300])
    log.warning("NOTTE lavori fatti in %.0f min dall'avvio del cron: %s", (_t.time() - t0) / 60,
                json.dumps(esito, default=str)[:400])
    return esito


CONFRONTI_NOTTE_AVVIO_ORE = 9.75     # ore dall'avvio del cron: oltre non parte (la riprende la notte dopo). 20/11 revisione 2: sopra NORD_ORE_MAX (9,5) perché i confronti partono dopo mercato_nord
CONFRONTI_NOTTE_FINE_ORE = 10.0      # ore dall'avvio del cron entro cui la raccolta dei confronti smette di cercare
CONFRONTI_NOTTE_SCADENZA_ORE = 10.35  # scadenza DURA di tutto (raccolta, riapertura, rivalutazione): poi c'è ai_prezzi (10,5)


def nord_dovuto() -> bool:
    """mercato_nord è attivo e dovuto (non finito negli ultimi 6 giorni)? Mai un errore: se non si legge, no."""
    try:
        if os.environ.get("MERCATO_NORD", "1") != "1":
            return False
        from .ciclo import _due as _due_job
        return bool(_due_job("collect:mercato_nord", 24 * 6))
    except Exception as e:
        log.warning("MERCATO_NORD dovuto non letto: %s", type(e).__name__)
        return False


def confronti_notte(fase: str, ora=None) -> None:
    """19/11 (cliente: "più auto senza sistemare a mano ogni giorno"): una volta per notte la raccolta dei confronti
    mirati per le auto dati_insufficienti:pochi_confronti della zona del sito, poi la loro rivalutazione
    (pricing/confronti_mirati.notte). Si prova da più punti del cron mercato (processo pulito): la riga job_runs
    "confronti_mirati:notte" la fa partire una volta sola. Con la memoria già alta si salta (la riprende il punto dopo).
    Non solleva mai."""
    try:
        from .. import memoria
        from ..pricing import confronti_mirati as CM
        if not CM.notte_attiva():
            return
        if memoria.alta(0.6):
            log.warning("CONFRONTI_MIRATI_NOTTE rimandata (%s): memoria %.0f MB su %.0f", fase, memoria.rss_mb(),
                        memoria.limite_container()[0])
            return
        ora = ora or time.time
        t0 = float(os.environ.get("CRON_T0") or ora())
        if not tempo_ok("confronti_notte", CONFRONTI_NOTTE_AVVIO_ORE, t0, ora=ora()):
            return
        # 20/11 (revisione B1): mai tempo rubato a mercato_nord e ad ai_prezzi. La raccolta smette di cercare a 10 ore
        # dall'avvio del cron e TUTTO (anche riapertura e rivalutazione) si ferma alla scadenza dura di 10,35 ore: il
        # modello AI dei prezzi (tempo_ok("ai_prezzi", 10.5)) trova sempre ancora tempo. Il resto la notte dopo.
        resto_min = (CONFRONTI_NOTTE_FINE_ORE * 3600 - (ora() - t0)) / 60
        esito = CM.notte_nel_cron(minuti_max=max(1, int(resto_min)),
                                  scadenza=t0 + CONFRONTI_NOTTE_SCADENZA_ORE * 3600)
        if esito is not None:
            log.warning("CONFRONTI_MIRATI_NOTTE fatta (%s)", fase)
    except Exception as e:
        log.warning("CONFRONTI_MIRATI_NOTTE non avviata (%s): %s", fase, type(e).__name__)


def fase_nord_processo() -> None:
    """Seconda parte del cron mercato (processo pulito): PRIMA mercato_nord (ha il suo limite NORD_ORE_MAX), POI i
    confronti mirati della notte se non già fatti e se resta tempo, infine il modello AI dei prezzi (entro 10,5 ore).
    20/11 (revisione B1): i confronti stavano prima di mercato_nord e gli toglievano fino a due ore."""
    try:
        fase_mercato_nord()
    except Exception as e:
        log.warning("MERCATO_NORD non riuscito: %s", str(e)[:300])
    confronti_notte("nord")
    if tempo_ok("ai_prezzi", 10.5, float(os.environ["CRON_T0"])):
        _ai_prezzi()


def dopo_notte() -> None:
    """Fine del cron mercato dopo la notte: mercato_nord se dovuto (processo pulito) oppure il modello AI dei prezzi."""
    # 19/11: confronti mirati della notte (una volta al giorno). 20/11 (revisione B1): con mercato_nord dovuto NON
    # qui: li fa il processo "nord" DOPO mercato_nord (fase_nord_processo), così non gli tolgono tempo
    nord = nord_dovuto() and os.environ.get("NORD_PROCESSO", "1") == "1"
    if not nord:
        confronti_notte("dopo_notte")
    try:
        if nord:
            os.environ["MERCATO_NORD_FASE"] = "1"
            sys.stdout.flush()
            sys.stderr.flush()
            os.execv(sys.executable, [sys.executable, "-m", "dealfinder.pipeline.collect", "mercato"])
    except Exception as e:
        log.warning("MERCATO_NORD dopo la notte non avviato: %s", str(e)[:300])
    if tempo_ok("ai_prezzi", 10.5, float(os.environ["CRON_T0"])):
        _ai_prezzi()


def modo_notte(t0: float) -> dict:
    """Passo notturno (processo nuovo del cron mercato, ambiente dato da avvia_notte): giro COMPLETO della zona e, se
    resta tempo, Torino completo, solo se l'impronta delle regole è UGUALE a quella del cron opportunità; poi si torna
    all'ambiente del mercato e i lavori una tantum lunghi partono ognuno in un processo nuovo, solo se la loro durata
    prevista sta nel tempo (sempre dentro le 12 ore di Render)."""
    import time as _t
    from . import turni
    esito: dict = {}
    giro = turni.Giro("notte", t0, ore=float(os.environ.get("NOTTE_FINE_ORE") or NOTTE_FINE_ORE)).apri()
    try:
        attesa = os.environ.get("NOTTE_IMPRONTA_ATTESA")
        if os.environ.get("NOTTE_CONFIG") != "1":
            log.warning("NOTTE: niente zona completa (non dovuta, o fotografia del cron opportunità assente/vecchia)")
            esito["zona"] = "non_dovuta_o_senza_config"
        else:
            qui = turni.impronta_regole()
            if not attesa or qui != attesa:
                log.warning("NOTTE: impronta delle regole DIVERSA dal cron opportunità (attesa %s, qui %s): zona completa "
                            "e Torino completo saltati (servizi su versioni diverse? si riprova la notte dopo; dopo %s "
                            "ore senza completo lo fa il giro ogni 3 ore)", attesa, qui,
                            os.environ.get("COMPLETO_MAX_ORE") or turni.COMPLETO_MAX_ORE)
                esito["zona"] = "impronta_diversa"
            else:
                with turni.lucchetto("zona_cron:lettura", attesa_s=int(os.environ.get("NOTTE_ATTESA_S") or 2700)) as preso:
                    if preso:
                        giro.fase("zona_completa")
                        esito["zona"] = turni.esegui("zona_completo", lambda: {"letta": giro_zona(True)})
                    else:
                        esito["zona"] = "occupata"
                if os.environ.get("TORINO_GIRO", "1") == "1" and _completo_dovuto_oggi("torino_cron") \
                        and giro.tempo_per("torino_completo", turni.stima("torino_completo")):
                    giro.fase("torino_completo")
                    esito["torino"] = turni.esegui("torino_completo", lambda: (
                        torino_del_giro(None, completo=True, solo_subito=torino_dopo_zona()), {"fatto": True})[1])
        # i lavori in coda NON partono da qui: questo processo ha appena fatto ore di zona completa e non restituisce
        # la memoria (correzione del giudice). Li fa un processo pulito (fase_lavori_notte, avviato con os.execve).
    finally:
        if "MERCATO_ENV_PRIMA" in os.environ:
            turni.applica_ambiente(turni.ambiente_mercato(dict(os.environ)))
        giro.chiudi(True, **{k: str(v)[:200] for k, v in esito.items()})
    log.warning("NOTTE fatta in %.0f min: %s", (_t.time() - t0) / 60, json.dumps(esito, default=str)[:500])
    return esito


def torino_dopo_zona() -> bool:
    """15/11 (punto 5, letture doppie): con ZONA_CRON=1 e ZONA_TORINO=1 il giro della zona legge già AutoScout24 intorno
    a Torino (10121:100, da 1.000 a 70.000 €, focus), cioè tutto l'AutoScout24 del giro di Torino (4.000-45.000 €).
    Il giro di Torino allora parte DOPO la zona e, se la zona ha letto davvero in questo run, salta SOLO AutoScout24:
    Subito Piemonte resta (TORINO_SUB_PAGINE pagine, profonda nel giro completo), perché la zona legge il Piemonte solo
    con le prime pagine recenti (revisione: Novara perdeva i ribassi degli annunci vecchi). TORINO_DOPO_ZONA=0 = prima."""
    return (os.environ.get("TORINO_DOPO_ZONA", "1") == "1" and os.environ.get("ZONA_CRON") == "1"
            and os.environ.get("ZONA_TORINO", "1") == "1" and os.environ.get("ZC_SOLO_VALUTA", "0") != "1")


def giro_torino(torino_ora: bool = False, novara_ora: bool = False, solo_subito: bool = False,
                completo: bool | None = None) -> None:
    """Giro di Torino (9/11; NOVARA_ORA 11/11): stessa raccolta + valutazione + pubblicazione del giro della zona,
    centrato su Torino. solo_subito=True (15/11): niente AutoScout24 (già letto dalla zona), Subito sì (torino_dopo_zona).
    completo (16/11, fond-server): None come prima; False solo incrementale (giro ogni 3 ore); True completo (notte)."""
    try:
        from .ciclo import _due
        if torino_ora or completo or _due("torino_cron", int(os.environ.get("TORINO_ORE", "6"))):
            from ..zone import TORINO
            vecchie = {k: os.environ.get(k) for k in list(os.environ) if k.startswith("BENZ_")}
            os.environ.pop("BENZ_PROVINCE_SECONDE", None)   # 9/12 (P4): i posti separati valgono solo per la zona
            prov = TORINO + [p for p in os.environ.get("TORINO_PROVINCE_EXTRA", "AL,NO").split(",") if p.strip()]
            cap, raggio = "10121", os.environ.get("TORINO_RAGGIO_KM", "100")
            if novara_ora:
                prov = [p for p in os.environ.get("NOVARA_PROVINCE", "NO,VC,BI,VA").split(",") if p.strip()]
                cap, raggio = "28100", os.environ.get("NOVARA_RAGGIO_KM", "60")
            for k, v in {"BENZ_CAP": cap, "BENZ_RAGGIO": raggio, "BENZ_CAP_EXTRA": "",
                         "BENZ_MIN": os.environ.get("TORINO_MIN", "4000"), "BENZ_PMAX": os.environ.get("TORINO_MAX", "45000"),
                         "BENZ_PROVINCE": ",".join(prov), "BENZ_SOLO_PRIVATI": "1", "BENZ_RACCOLTA_TUTTI": "1",
                         "BENZ_SUB_PROFONDA": os.environ.get("TORINO_SUB_PROFONDA", "1"), "BENZ_SUB_PASSO": "1000",
                         "BENZ_SUB_PAG_FASCIA": os.environ.get("TORINO_PAG_FASCIA", "8"), "BENZ_TUTTI_CARB": "1",
                         "BENZ_DAL": os.environ.get("TORINO_DAL", "2026-10-10 00:00"), "BENZ_SUB_PAGINE_ALTRE": os.environ.get("TORINO_SUB_PAGINE", "150"),
                         "BENZ_MAX": os.environ.get("TORINO_CANDIDATE", "1500"), "BENZ_SOGLIA": os.environ.get("ZC_SOGLIA", "0.92"),
                         "BENZ_PARALLELI": "3", "BENZ_SOLO_VALUTA": "0", "BENZ_SALTA_AUTOSCOUT": "1" if solo_subito else "0", "BENZ_VAL_PEZZO": os.environ.get("ZC_VAL_PEZZO", "80"),
                         "BENZ_TEL_PARALLELI": "3", "BENZ_G_MAX": os.environ.get("ZC_G_MAX", "400000")}.items():
                os.environ[k] = v
            from . import incrementale as INC                 # 12/11: giro completo solo ogni TORINO_COMPLETO_ORE ore
            _completo = torino_ora or (INC.completo_dovuto("torino_cron", var_ore="TORINO_COMPLETO_ORE")
                                       if completo is None else bool(completo))
            os.environ["BENZ_INCREMENTALE"] = "0" if _completo else "1"
            os.environ["BENZ_INCR_NOME"] = "novara_ora" if novara_ora else "torino_cron"
            try:
                from . import benzina_mi as B
                esito = B.giro()
                if _completo and not torino_ora:
                    INC.segna_completo("torino_cron", esito)
                log.warning("%s fatta%s: %s", "NOVARA_ORA" if novara_ora else "TORINO_CRON",
                            " (AutoScout24 letto dal giro della zona)" if solo_subito else "", {k: v for k, v in esito.items() if isinstance(v, int)})
                if not novara_ora:
                    lavori_zona(esito, nome="torino_cron")    # 9/11 revisione: registrato col nome che legge _due
            finally:
                for k in [k for k in os.environ if k.startswith("BENZ_")]:
                    del os.environ[k]
                os.environ.update({k: v for k, v in vecchie.items() if v is not None})
    except Exception as e:
        log.warning("TORINO_CRON non riuscita: %s", str(e)[:300])


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    mode = sys.argv[1] if len(sys.argv) > 1 else "opportunita"
    from .. import regole_log as _rl                 # 3/11 fase 1: impronta delle regole usate da questo cron
    _rl.registra("cron:" + (os.environ.get("COLLECT_MODO") or mode))
    import os
    if not os.environ.get("DATABASE_URL"):
        log.info("DATABASE_URL non impostata: servizio non configurato, nulla da fare")
        sys.exit(0)
    import time
    os.environ.setdefault("CRON_T0", str(time.time()))      # 12/11: avvio del cron, anche dopo os.execv
    if os.environ.pop("MERCATO_NORD_FASE", None) == "1":
        # 12/11: seconda parte del cron mercato, in un processo pulito: prezzi del Nord, poi il modello AI dei prezzi
        # 20/11 (revisione B1): i confronti mirati della notte DOPO mercato_nord, mai prima
        fase_nord_processo()
        sys.exit(0)
    if os.environ.pop("MERCATO_NOTTE_FASE", None) == "1":
        # 16/11 (fond-server): passo notturno del cron mercato in un processo pulito (zona completa, Torino completo,
        # lavori lunghi in coda), poi mercato_nord se dovuto (altro processo pulito) oppure il modello AI dei prezzi
        try:
            modo_notte(float(os.environ["CRON_T0"]))
        except Exception as e:
            log.warning("NOTTE non riuscita: %s", str(e)[:300])
        try:
            avvia_lavori_notte()              # lavori lunghi in coda: processo pulito (non ritorna se ce ne sono)
        except Exception as e:
            log.warning("NOTTE lavori in coda non avviati: %s", str(e)[:300])
        dopo_notte()
        sys.exit(0)
    if os.environ.pop("MERCATO_LAVORI_FASE", None) == "1":
        # 16/11 (correzione del giudice): lavori lunghi in coda in un processo pulito, poi la fine del cron mercato
        try:
            fase_lavori_notte(float(os.environ["CRON_T0"]))
        except Exception as e:
            log.warning("NOTTE lavori non riusciti: %s", str(e)[:300])
        dopo_notte()
        sys.exit(0)
    # 1/11 (regola del cliente: niente raccolta da Facebook): i giri Facebook non partono più, salvo FACEBOOK_ATTIVO=1
    if mode in ("facebook", "fb_backfill", "fb_importa") and os.environ.get("FACEBOOK_ATTIVO") != "1":
        log.warning("Facebook spento (regola del cliente): niente raccolta")
        sys.exit(0)
    # COLLECT_MODO (da Render) cambia il lavoro di un servizio senza toccare il comando di avvio
    mode = os.environ.get("COLLECT_MODO") or mode
    if mode == "uso_cliente":                        # 2/12: resoconto d'uso di un cliente (solo lettura), poi stop
        from . import uso_cliente as _uc
        _uc.main()
        sys.exit(0)
    if mode == "dividi_lista":                       # 2/12 notte: una lista Brevo divisa in N gruppi, poi stop
        from ..marketing import dividi_lista as _dl
        _dl.main()
        sys.exit(0)
    # 16/11 (fond-server): righe "in corso" con il battito fermo (processi morti) chiuse come interrotte (prima della sentinella:
    # così non le conta come allarmi)
    try:
        from ..db import chiudi_interrotti as _ci, connect as _cn0
        with _cn0() as _c0:
            _chiuse = _ci(_c0)
        if _chiuse:
            log.warning("INTERROTTI chiusi %d lavori con il battito fermo: %s", len(_chiuse),
                        ", ".join(sorted({r["job"] for r in _chiuse}))[:400])
    except Exception as e:
        log.warning("INTERROTTI non controllati: %s", str(e)[:200])
    try:                                             # 3/11 sentinella: impronta delle regole + controlli, una volta per giro
        from .. import sentinella as _sent           # (solo lettura, mai eccezioni; salta se fatti < 30 min fa)
        _sent.salva_impronta("cron:" + mode)
        _sent.esegui("cron:" + mode)
    except Exception:
        pass
    _giro = None
    if mode == "opportunita":
        from . import turni as _turni
        # fotografia della configurazione PRIMA di ogni cambio dell'ambiente: la usa il passo notturno del cron mercato.
        # Solo dal servizio dealfinder-opportunita, mai con COLLECT_SOLO_PRIMA / TORINO_ORA / NOVARA_ORA.
        _serv = os.environ.get("RENDER_SERVICE_NAME") or "(assente)"
        if _turni.fotografia_ammessa(mode):
            log.warning("FOTOGRAFIA servizio %s: salvo la configurazione per il passo notturno (%d variabili)",
                        _serv, _turni.salva_config())
        else:
            log.warning("FOTOGRAFIA servizio %s: configurazione NON salvata (solo da %s, mai con COLLECT_SOLO_PRIMA, "
                        "TORINO_ORA, NOVARA_ORA)", _serv, _turni.SERVIZIO_FOTOGRAFIA)
        if _turni.giro_leggero():
            _giro = _turni.inizia_giro("opportunita", float(os.environ["CRON_T0"]))
            try:                                     # lavori una tantum brevi passati dal sito al cron (coda_lavori.py)
                from . import coda_lavori as _cl
                _giro.fase("lavori_in_coda")
                _cl.esegui_coda(lunghi=False, budget_min=min(30.0, _giro.resto_min() - 60))
            except Exception as e:
                log.warning("LAVORI in coda non fatti: %s", str(e)[:200])
            try:                                     # 25/11: giro giornaliero dei contatti dai siti dei saloni
                from . import raccolta_contatti as _rc          # (interruttore raccolta_contatti, spento di default)
                if _giro.resto_min() > 90:
                    _giro.fase("raccolta_contatti")
                    _rc.giro_periodico()
            except Exception as e:
                log.warning("RACCOLTA giro non fatto: %s", type(e).__name__)
    # COLLECT_PRIMA (da Render), es. "leadsp:3,benzina_mi:5": giri pesanti una tantum fatti qui, in un processo
    # tutto loro, invece che dentro il sito (512 MB: il sito andava in crash). Ognuno una volta sola.
    import time
    _t0_loop = time.time()
    # 9/11 16:20 (cliente: "lo scraper deve andare proprio su Torino e 100 km intorno, ci serve un'auto entro domani,
    # soprattutto fascia medio-alta, senza gonfiare i prezzi"): giro dedicato a Torino PRIMA della zona di Milano, ogni
    # TORINO_ORE ore. Stessa raccolta + valutazione + pubblicazione del giro di zona (stesse regole di prezzo e margine:
    # niente di diverso nel calcolo), ma centrato su Torino, raggio 100 km, auto da TORINO_MIN a TORINO_MAX euro.
    # TORINO_ORA=1 (9/11 16:25, cliente: "fallo partire adesso"): su un cron lanciato a mano fa SOLO il giro di Torino
    # e si ferma (niente altro lavoro di quel cron). Da togliere da Render dopo il giro.
    _torino_ora = os.environ.get("TORINO_ORA") == "1"
    # 11/11 10:45 (cliente: "incontro un cliente di Novara, fammi entrare tante auto di Novara"): NOVARA_ORA=1 fa lo
    # stesso giro, centrato su Novara (CAP 28100, raggio NOVARA_RAGGIO_KM), poi il cron si ferma. Stesse regole di prezzo.
    _novara_ora = os.environ.get("NOVARA_ORA") == "1"
    if _novara_ora:
        os.environ.setdefault("TORINO_PROVINCE_EXTRA", "")
        _torino_ora = True
    _torino_dopo = not _torino_ora and torino_dopo_zona()
    _zona_letta = False
    if _torino_ora or (os.environ.get("ZONA_CRON") == "1" and os.environ.get("TORINO_GIRO", "1") == "1" and not _torino_dopo):
        torino_del_giro(_giro, torino_ora=_torino_ora, novara_ora=_novara_ora)
        if _torino_ora:
            log.warning("TORINO_ORA: giro di Torino finito, il cron si ferma qui")
            sys.exit(0)
    # 28/10 22:08 (cliente: "300 auto medie e basse, supercar a parte, base di tutte le auto e quelle nuove"): raccolta
    # degli annunci nuovi della zona + scelta sulla base di TUTTE le auto del database + valutazione e pubblicazione,
    # qui nel cron (prima girava sul sito e lo mandava in crash per memoria). Impostazioni ZC_* (fascia media e bassa).
    if os.environ.get("ZONA_CRON") == "1":
        _zona_letta = zona_del_giro(_giro)
        if _torino_dopo and os.environ.get("TORINO_GIRO", "1") == "1":
            torino_del_giro(_giro, solo_subito=_zona_letta)
        if _giro is not None:
            _giro.fase("lavori_cron")
        lavori_cron()
        if mode == "opportunita":
            # 13/11: con ZONA_CRON il cron non arriva a run(): Autohero non girava mai. Una volta al giorno.
            _autohero_giornaliero(Counter())
    lavori_a_turno(_giro, _t0_loop, mode)
    if os.environ.get("COLLECT_SOLO_PRIMA") == "1":           # 21/10 sera: solo i giri di COLLECT_PRIMA (benzina senza sosta)
        try:                                                  # 6/11: il giro è riuscito anche così (la sentinella lo
            from ..db import connect as _cn                   # aspetta come collect:<modo>, prima allarme falso fisso)
            with _cn() as _c:
                _c.execute("INSERT INTO job_runs (job, finished_at, ok, stats) VALUES (%s, now(), true, %s)",
                           ("collect:" + mode, json.dumps({"solo_prima": True, "ore": round((time.time() - _t0_loop) / 3600, 2)})))
                _c.commit()
        except Exception as e:
            log.warning("COLLECT_SOLO_PRIMA registro non riuscito: %s", str(e)[:200])
        log.warning("COLLECT_SOLO_PRIMA: fine giro")
        if _giro is not None:
            _giro.chiudi(True)
        sys.exit(0)
    if mode == "sito":
        # Accelerazione: mette subito sul sito le auto già controllate a mano, poi prepara la selezione
        # dei migliori di Subito (stessa del ciclo: se la fa prima questo lavoro, il ciclo la salta)
        from . import manuale, mille
        from .ciclo import _due
        log.info("SITO analisi_manuale: %s", manuale.run())
        from . import recheck
        log.info("SITO verifica: %s", recheck.run())
        if _due(mille.job_name(), 24 * 365):
            mille.run(fonte="subito")
        log.info("SITO analisi_manuale (dopo la selezione): %s", manuale.run())
        from . import recheck
        log.info("SITO verifica: %s", recheck.run())          # senza verifica recente le auto non si mostrano
        sys.exit(0)
    if mode == "roma":
        from . import manuale, mille, recheck
        from .ciclo import _due
        from ..zone import ROMA_ZONA as ROMA
        versione = os.environ.get("ROMA_VERSIONE", "roma-v1")
        if _due("collect:roma", int(os.environ.get("ROMA_ORE", "20"))):
            run("roma")
        if _due(f"mille:{versione}", 24 * 365):
            mille.run(versione=versione, province=list(ROMA), quanti=int(os.environ.get("ROMA_QUANTI", "1000")),
                      promettenti=True)
        log.info("ROMA analisi_manuale: %s", manuale.run(solo_nuove=True))
        log.info("ROMA verifica: %s", recheck.run())
        sys.exit(0)
    if mode == "as5k":
        from . import manuale, mille, recheck
        from .ciclo import _due
        versione = os.environ.get("AS5K_VERSIONE", "as5k-v1")
        if _due("collect:as5k", int(os.environ.get("AS5K_ORE", "20"))):
            run("as5k")
        if _due(f"mille:{versione}", 24 * 365):
            # auto da 5.000 € in su di Milano, Bergamo, Brescia e dintorni (tutte le fonti), con i nostri margini
            mille.run(versione=versione, province=["MI", "MB", "BG", "BS", "CO", "VA", "LC", "LO", "PV", "CR"],
                      min_prezzo=int(os.environ.get("AS5K_MIN", "5000")), promettenti=True)
        log.info("AS5K analisi_manuale: %s", manuale.run(solo_nuove=True))
        log.info("AS5K verifica: %s", recheck.run())
        sys.exit(0)
    if mode == "selezioni":
        # niente raccolta: si scelgono subito i migliori da quello che Roma, as5k e Ravenna hanno già raccolto,
        # uno dopo l'altro (un solo processo: memoria limitata)
        from . import manuale, mille, recheck
        from .ciclo import _due
        from ..zone import ROMA_ZONA as ROMA, ZONE
        lavori = [
            (os.environ.get("ROMA_VERSIONE", "roma-v1"),
             dict(province=list(ROMA), quanti=int(os.environ.get("ROMA_QUANTI", "1000")), promettenti=True)),
            (os.environ.get("AS5K_VERSIONE", "as5k-v1"),
             dict(province=["MI", "MB", "BG", "BS", "CO", "VA", "LC", "LO", "PV", "CR"],
                  min_prezzo=int(os.environ.get("AS5K_MIN", "5000")), promettenti=True)),
            (os.environ.get("RAVENNA_SEL_VERSIONE", "ra-v3"), dict(province=ZONE["ravenna"]["province"])),
        ]
        for versione, kw in lavori:
            if _due(f"mille:{versione}", 24 * 365):
                try:
                    mille.run(versione=versione, **kw)
                except Exception as e:
                    log.error("SELEZIONI %s non riuscita: %s", versione, e)
        log.info("SELEZIONI analisi_manuale: %s", manuale.run(solo_nuove=True))
        log.info("SELEZIONI verifica: %s", recheck.run())
        sys.exit(0)
    if mode == "lead_compro":
        from . import lead
        from .ciclo import _due
        job = "lead:compro:" + os.environ.get("LEAD_GIRO", "1")
        if _due(job, 20):
            with connect() as conn:
                fin = log_job(conn, job)
                fin(True, {"trovati": lead.compro_auto()})
        sys.exit(0)
    if mode == "lead_dintorni":
        # 19/10: commercianti di Milano e dintorni che dichiarano di comprare dai privati (LEADN nei log), una tantum
        from . import lead
        from .ciclo import _due
        job = "lead:dintorni_cron:" + os.environ.get("LEAD_GIRO", "1")
        if _due(job, 10000):
            with connect() as conn:
                fin = log_job(conn, job)
                fin(True, {"trovati": lead.compra_dintorni()})
        sys.exit(0)
    if mode == "lead_privati":
        from . import lead
        from .ciclo import _due
        job = "lead:privati:" + os.environ.get("LEAD_GIRO", "1")
        if _due(job, 20):
            with connect() as conn:
                fin = log_job(conn, job)
                fin(True, {"trovati": lead.compra_da_privati()})
        sys.exit(0)
    if mode == "lead_commercianti":
        # lista commercianti di Milano e province per il commerciale (LEAD nei log), una volta al giorno
        from . import lead
        from .ciclo import _due
        job = "lead:commercianti:" + os.environ.get("LEAD_GIRO", "1")
        if _due(job, 20):
            with connect() as conn:
                fin = log_job(conn, job)
                fin(True, {"venditori": lead.dal_sito()})
        sys.exit(0)
    if mode == "filtra":
        # 1) media dei prezzi: nuovo modello con tutti gli annunci raccolti; 2) stima rifatta per ogni auto
        # di Milano e dintorni; 3) selezione larga (tutte le fasce di prezzo, marche popolari prima, pochi km,
        # benzina) + incidentate, con le foto per il controllo una per una
        from . import mille
        from ..pricing.train import run as train_run
        from ..pricing.train import load_active
        from ..pricing.model import prescreen
        from ..store import LIGHT_COLS, row_to_listing
        from ..zone import MILANO
        from .ciclo import _due, _in_corso
        job_filtra = "collect:filtra" + os.environ.get("FILTRA_GIRO", "")
        if not _due(job_filtra, int(os.environ.get("FILTRA_ORE_RIPETI", "12"))):
            log.info("FILTRA già fatto nelle ultime ore: niente da fare")
            sys.exit(0)
        attesa = [j for j in ("sub_meta", "sub_extra", "sub_extra2", "as_extra", "nuovi", "as_nuovi")
                  if j in os.environ.get("LAVORO_SUBITO", "").split(";")]
        time.sleep(120 if attesa else 0)        # il tempo che la raccolta registri il suo inizio
        for _ in range(120 if attesa else 0):   # prima finisce Subito (prezzi e annunci più completi)
            if not any(_in_corso(f"collect:{j}", 3) for j in attesa):
                break
            log.info("FILTRA aspetta la fine di %s", attesa)
            time.sleep(60)
        if os.environ.get("FILTRA_SALTA_MODELLO") != "1":
            log.info("FILTRA modello prezzi: %s", train_run(force=True))
            with connect() as conn:
                model = load_active(conn)
            ultimo, n, cnt = 0, 0, Counter()
            while True:
                with connect() as conn:
                    rows = conn.execute(
                        f"""SELECT {LIGHT_COLS} FROM listings WHERE id > %s AND status='attivo'
                            AND COALESCE(seller_type,'') <> 'commerciante'
                            AND (province = ANY(%s) OR (province IS NULL AND source='facebook'))
                            AND (year IS NULL OR year >= 2007) AND (mileage_km IS NULL OR mileage_km <= 180000)
                            ORDER BY id LIMIT 2000""", (ultimo, list(MILANO))).fetchall()
                    if not rows:
                        break
                    for r in rows:
                        ps = prescreen(model, row_to_listing(r))
                        cnt[ps["esito"]] += 1
                        conn.execute("UPDATE listings SET model_p50=%s, model_p25=%s, prescreen=%s, "
                                     "prescreen_potential=%s WHERE id=%s",
                                     (ps.get("model_p50"), ps.get("model_p25"), ps["esito"], ps.get("potenziale"), r["id"]))
                    conn.commit()
                ultimo = rows[-1]["id"]
                n += len(rows)
                log.info("FILTRA stima rifatta: %d auto %s", n, dict(cnt))
        largo = int(os.environ.get("FILTRA_MIN", "500"))
        ore = int(os.environ.get("FILTRA_ORE", "72"))
        tot = 0
        tel = True if os.environ.get("FILTRA_TEL") == "1" else ("fb" if os.environ.get("FB_SENZA_NUMERO", "1") != "1" else False)
        bmax = int(os.environ.get("FILTRA_BASSO_MAX", "5000"))
        for (pmin, pmax, q) in ((int(os.environ.get("FILTRA_BASSO_MIN", "400")), bmax, int(os.environ.get("FILTRA_BASSO", "500"))),
                                (bmax + 1, 12000, int(os.environ.get("FILTRA_MEDIO", "450"))),
                                (12001, 40000, int(os.environ.get("FILTRA_ALTO", "300")))):
            if q > 0:
                tot += mille.lampo(q, fonte=None, ore=ore, telefono=tel, prezzo_min=pmin, prezzo_max=pmax, largo=largo,
                                   primo_dal=os.environ.get("FILTRA_PRIMO_DAL") or None,
                                   versione=f"filtra{os.environ.get('FILTRA_GIRO', '')}-{pmin}")
        if int(os.environ.get("FILTRA_INC", "300")) > 0:
            tot += mille.lampo(int(os.environ.get("FILTRA_INC", "300")), fonte=None, ore=ore, danneggiate=True,
                               anche_parole=True, danno_dal_testo=os.environ.get("FILTRA_INC_TESTO", "1") == "1",
                               telefono=tel, largo=0, versione=f"filtra{os.environ.get('FILTRA_GIRO', '')}-inc",
                               primo_dal=os.environ.get("FILTRA_PRIMO_DAL") or None,
                               prezzo_max=int(os.environ.get("FILTRA_INC_MAX", "40000")))
        log.info("FILTRA fine: %d auto esportate per il controllo", tot)
        if os.environ.get("FILTRA_REPORT"):
            from . import cerca
            cerca.report_mercato(os.environ["FILTRA_REPORT"])
        with connect() as conn:
            conn.execute("INSERT INTO job_runs (job, finished_at, ok, stats) VALUES (%s, now(), true, %s)",
                         (job_filtra, json.dumps({"esportate": tot})))
            conn.commit()
        sys.exit(0)
    if mode == "spazio":
        from . import spazio
        log.info("SPAZIO fine: %s", spazio.run())
        sys.exit(0)
    if mode in ("nuovi", "as_nuovi"):
        os.environ["COLLECT_JOB"] = f"collect:{mode}"
        os.environ["PASSI_JOB"] = f"collect:{mode}:" + time.strftime("%Y%m%d%H")
        run(mode)
        sys.exit(0)
    if mode in ("full_as", "full_sub", "sub_meta", "sub_extra", "sub_extra2", "as_extra"):
        # metà della raccolta completa (AutoScout24 o Subito), si possono far girare insieme.
        # sub_meta: Subito di nuovo, oggi stesso, con la metà migliore degli annunci senza numero
        from .ciclo import _due
        os.environ["PASSI_JOB"] = f"collect:{mode}:" + time.strftime("%Y%m%d")
        if _due(f"collect:{mode}", int(os.environ.get("FULL_ORE", "18"))):
            os.environ["COLLECT_JOB"] = f"collect:{mode}"
            run("full_sub" if mode == "sub_meta" else mode)
            if mode in ("sub_extra", "sub_extra2", "as_extra") and os.environ.get("ALLENA_DOPO") == mode:
                from ..pricing.train import run as train_run
                log.info("SUB_EXTRA modello prezzi: %s", train_run(force=True))
        sys.exit(0)
    if mode == "milano_full":
        # raccolta completa di Milano entro 100 km (una al giorno), poi la selezione con le foto per il controllo
        from . import mille
        from .ciclo import _due
        os.environ["PASSI_JOB"] = "collect:milano_full:" + time.strftime("%Y%m%d")
        if _due("collect:milano_full", int(os.environ.get("FULL_ORE", "18"))):
            os.environ["COLLECT_JOB"] = "collect:milano_full"
            run("milano_full")
            from ..pricing.train import run as train_run
            log.info("MILANO_FULL modello prezzi: %s", train_run())
        mille.lampo(int(os.environ.get("FULL_QUANTI", "600")), fonte=None, ore=30, telefono=True,
                    versione="full-" + time.strftime("%Y%m%d"))
        sys.exit(0)
    if mode == "conta_sub":
        # quanti annunci auto ha Subito nelle province entro ~100 km da Milano (totali del sito)
        from ..collectors.subito import SubitoCollector, API_SEARCH, API_HEADERS
        sub = SubitoCollector()
        prov = {"MI": 8, "MB": 9, "LO": 6, "PV": 10, "CO": 3, "VA": 12, "LC": 5, "BG": 1, "CR": 4, "BS": 2}
        for sigla, ci in prov.items():
            for nome, extra in (("tutti", {}), ("privati", {"advt": 0}), ("aziende", {"advt": 1})):
                try:
                    r = sub.client.get(API_SEARCH, headers=API_HEADERS,
                                       params={"c": 2, "r": 4, "ci": ci, "t": "s", "lim": 1, **extra})
                    j = r.json() if r.status_code == 200 else {}
                    num = {k: v for k, v in j.items() if isinstance(v, (int, float))}
                    pv = (((j.get("ads") or [{}])[0].get("geo") or {}).get("city") or {}).get("short_name")
                    log.info("CONTA_SUB %s (ci=%s, prov annuncio=%s) %s: %s", sigla, ci, pv, nome, num)
                except Exception as e:
                    log.info("CONTA_SUB %s %s errore %s", sigla, nome, str(e)[:100])
                time.sleep(1)
        sys.exit(0)
    if mode == "conta_as":
        # quanti annunci ha AutoScout24 entro CONTA_RAGGIO km da Milano (totali del sito, non raccolti da noi)
        from ..collectors.autoscout import AutoScoutCollector
        os.environ["AUTOSCOUT_CAP"], os.environ["AUTOSCOUT_RAGGIO"] = "20121", os.environ.get("CONTA_RAGGIO", "100")
        os.environ["AUTOSCOUT_DANNEGGIATE"] = "include"
        asc = AutoScoutCollector()
        for nome, anno, km in (("tutti", "1900", None), ("regole (dal 2007, max 180000 km)", "2007", "180000")):
            os.environ["ANNO_MINIMO"] = anno
            if km:
                os.environ["AUTOSCOUT_KM_MAX"] = km
            else:
                os.environ.pop("AUTOSCOUT_KM_MAX", None)
            for ct, chi in (("P", "privati"), ("D", "concessionari")):
                _, tot, ok = asc._page(asc.search_url(1, 10_000_000, 1, ct))
                log.info("CONTA_AS %s km %s %s: %s", os.environ["AUTOSCOUT_RAGGIO"], nome, chi, tot if ok else "errore")
        sys.exit(0)
    if mode == "ora200":
        # selezione subito dagli annunci già raccolti: Milano, Bergamo, Brescia, solo con numero di telefono
        from . import mille
        mille.lampo(int(os.environ.get("ORA_QUANTI", "600")), fonte=None, ore=int(os.environ.get("ORA_ORE", "120")),
                    telefono=True, versione="ora200-" + os.environ.get("ORA_GIRO", "a"))
        sys.exit(0)
    if mode == "pulizia":
        # verifica TUTTE le auto del sito (Subito e AutoScout24): quelle che non esistono più si tolgono subito
        from .verify import verify_rows
        from collections import Counter as _C
        from ..web.scovo import motivo_elenco_sql as _mel   # tutti i motivi dell'elenco, anche 'affidabile'
        tot = _C()
        with connect() as conn:
            rows = conn.execute(f"""SELECT id, source, url, price_eur FROM listings
                                   WHERE status='attivo' AND source IN ('subito','autoscout24')
                                     AND stage='approfondito' AND {_mel('stage_reason')}
                                   ORDER BY id""").fetchall()
            log.info("PULIZIA da verificare: %d", len(rows))
            for k in range(0, len(rows), 200):
                tot.update(verify_rows(conn, rows[k:k + 200]))
                conn.commit()
                log.info("PULIZIA %d/%d %s", min(k + 200, len(rows)), len(rows), dict(tot))
        log.info("PULIZIA_FINE %s", dict(tot))
        sys.exit(0)
    if mode == "modena_inc":
        # incidentate di Modena e dintorni dal 2018: raccolta, poi i migliori con le foto per il controllo
        from . import mille
        from .ciclo import _due
        os.environ["PASSI_JOB"] = "collect:modena_inc:" + os.environ.get("MODENA_GIRO", "1")
        if _due("collect:modena_inc", int(os.environ.get("MODENA_ORE", "10"))):
            os.environ["COLLECT_JOB"] = "collect:modena_inc"
            run("modena_inc")
        mille.lampo(int(os.environ.get("MODENA_QUANTI", "400")), max_diesel=0.6, fonte=None, ore=24 * 20,
                    danneggiate=True, ovunque=False, versione="modena-inc", province=["MO", "RE", "BO", "PR", "FE", "MN"],
                    anno=int(os.environ.get("MODENA_ANNO", "2018")), commercianti=True, anche_parole=True,
                    danno_dal_testo=True)
        sys.exit(0)
    if mode == "inc_milano":
        # incidentate di Milano e dintorni già raccolte e mai guardate: subito al controllo foto (una volta al giorno)
        from . import mille
        from .ciclo import _due
        if _due("lampo:inc-milano", 20):
            with connect() as conn:
                finish = log_job(conn, "lampo:inc-milano")
            n = mille.lampo(int(os.environ.get("INC_MILANO_QUANTI", "200")), max_diesel=0.45, fonte=None,
                            ore=24 * 14, danneggiate=True, ovunque=False, versione="inc-milano")
            with connect() as conn:
                conn.execute("UPDATE job_runs SET finished_at=now(), ok=true WHERE job='lampo:inc-milano' AND finished_at IS NULL")
                conn.commit()
        sys.exit(0)
    if mode == "inc_lampo":
        # incidentate già raccolte (ultimi 10 giorni, tutta Italia) mai guardate: subito al controllo foto
        from . import mille
        mille.lampo(int(os.environ.get("STASERA_QUANTI", "250")), max_diesel=0.45, fonte=None, ore=24 * 10,
                    danneggiate=True, ovunque=True, versione="inc-lampo")
        sys.exit(0)
    if mode in ("stasera", "inc_stasera", "fb_stasera"):
        # Lavori "entro stasera" (Milano): raccolta delle novità, poi selezione lampo con le stime già salvate
        # (preferite le auto con pochi km, niente moto), MILLE/MILLEFOTO nei log per il controllo uno per uno
        from . import mille
        from .ciclo import _due
        quanti = int(os.environ.get("STASERA_QUANTI", "250"))
        if mode == "stasera":
            if _due("collect:stasera", int(os.environ.get("STASERA_ORE", "6"))):
                os.environ["PASSI_JOB"] = "collect:stasera:" + os.environ.get("STASERA_GIRO", "1")
                run("stasera")
            mille.lampo(quanti, fonte=None, ore=36, versione="stasera", telefono=True)
        elif mode == "inc_stasera":
            if _due("collect:inc_stasera", int(os.environ.get("STASERA_ORE", "6"))):
                os.environ["PASSI_JOB"] = "collect:inc_stasera:" + os.environ.get("STASERA_GIRO", "1")
                os.environ.setdefault("INCIDENTATE_PAGINE", "8")
                os.environ["COLLECT_JOB"] = "collect:inc_stasera"
                run("incidentate")
            mille.lampo(quanti, max_diesel=0.45, fonte=None, ore=24 * 10, danneggiate=True,
                        ovunque=os.environ.get("INC_MILANO") != "1", versione="inc-stasera")
        else:
            os.environ["FB_FORZA"] = "1"
            os.environ.setdefault("FB_GIORNI", "7")
            if _due("collect:fb_stasera", int(os.environ.get("STASERA_ORE", "6"))):
                os.environ["COLLECT_JOB"] = "collect:fb_stasera"
                run("facebook")
            mille.lampo(quanti, fonte="facebook", ore=48, versione="fb-stasera")
        sys.exit(0)
    if mode == "fb_lampo":
        from . import mille
        mille.lampo(int(os.environ.get("FB_QUANTI", "200")))
        sys.exit(0)
    if mode == "fb_veloce":
        # selezione veloce di Facebook: solo gli annunci "interessanti" del primo filtro, i migliori con le foto
        from . import mille
        os.environ["MILLE_SOLO_INTERESSANTI"] = "1"
        mille.MAX_DIESEL = float(os.environ.get("MILLE_MAX_DIESEL", "0.3"))
        mille.run(fonte="facebook", versione=os.environ.get("FB_VELOCE_VERSIONE", "fbv-v1"),
                  quanti=int(os.environ.get("FB_QUANTI", "300")))
        sys.exit(0)
    if mode == "fb_grande":
        # raccolta grande Facebook (Milano, ultimi FB_GIORNI giorni, fino a FB_RIGHE_PER_GIRO righe), poi i migliori
        # con le foto per il controllo uno per uno (MILLE / MILLEFOTO nei log)
        from . import manuale, mille, recheck
        from .ciclo import _due
        versione = os.environ.get("FB_VERSIONE", "fb50-v1")
        os.environ.setdefault("FB_GIORNI", "30")
        os.environ["FB_FORZA"] = "1"
        if os.environ.get("FB_ALLENA") == "1" and _due("train", 6):
            # prima si riaddestra l'agente dei prezzi su tutta la base raccolta
            from ..pricing.train import run as train_run
            log.info("FB_GRANDE addestramento prezzi: %s", train_run(force=True))
        if _due("collect:fb_grande", int(os.environ.get("FB_GRANDE_ORE", "20"))):
            os.environ["COLLECT_JOB"] = "collect:fb_grande"
            run("facebook")
        if _due(f"mille:{versione}", 24 * 365):
            mille.run(fonte="facebook", versione=versione, quanti=int(os.environ.get("FB_QUANTI", "600")))
        log.info("FB_GRANDE analisi_manuale: %s", manuale.run(solo_nuove=True))
        log.info("FB_GRANDE verifica: %s", recheck.run())
        sys.exit(0)
    if mode == "cerca":
        # ricerca su richiesta (CERCA_JSON), risultati nei log (CERCA / CERCAFOTO)
        from . import cerca
        cerca.run()
        sys.exit(0)
    if mode == "economiche_as":
        # solo AutoScout24 fino a 1.500 € (in parallelo alla parte Subito), poi le auto già controllate sul sito
        from . import manuale
        os.environ["ECONOMICHE_FONTI"] = "autoscout"
        from .ciclo import _due
        if _due("collect:economiche_as", 20):
            os.environ["COLLECT_JOB"] = "collect:economiche_as"
            run("economiche")
        log.info("ECONOMICHE_AS analisi_manuale: %s", manuale.run(solo_nuove=True))
        sys.exit(0)
    if mode == "economiche" or mode.startswith("economiche,"):
        # poi, se indicato (es. "economiche,lombardia"), riprende l'altro lavoro
        from . import manuale, mille, recheck
        from .ciclo import _due
        versione = os.environ.get("ECONOMICHE_VERSIONE", "eco-v1")
        if _due("collect:economiche", int(os.environ.get("ECONOMICHE_ORE", "20"))):
            if "economiche_as" in os.environ.get("LAVORO_SUBITO", ""):
                os.environ["ECONOMICHE_FONTI"] = "subito"        # AutoScout lo fa l'altro processo
            run("economiche")
        if "economiche_as" in os.environ.get("LAVORO_SUBITO", ""):
            # la selezione aspetta che finisca anche AutoScout (al massimo 40 minuti)
            import time
            from .ciclo import _in_corso
            for _ in range(80):
                if not _in_corso("collect:economiche_as", 3):
                    break
                time.sleep(30)
        if _due(f"mille:{versione}", 24 * 365):
            # fino a 1.500 €, almeno 1.000 € di guadagno prima dei pezzi, sane o incidentate, Lombardia
            mille.run(versione=versione, province=["MI", "MB", "BG", "BS", "CO", "VA", "LC", "LO", "PV", "CR", "MN", "SO"],
                      max_prezzo=int(os.environ.get("ECONOMICHE_MAX_PREZZO", "1500")), min_prezzo=300,
                      anche_scartate=True)
        log.info("ECONOMICHE analisi_manuale: %s", manuale.run(solo_nuove=True))
        log.info("ECONOMICHE verifica: %s", recheck.run())
        mode = mode.split(",", 1)[1] if "," in mode else ""
        if not mode:
            sys.exit(0)
    if mode == "lombardia":
        from . import manuale, mille, recheck
        from .ciclo import _due
        versione = os.environ.get("LOMBARDIA_VERSIONE", "v6")
        if _due("collect:lombardia", int(os.environ.get("LOMBARDIA_ORE", "20"))):
            if os.environ.get("LOMBARDIA_SALTA_SUBITO") == "1":
                os.environ["LOMBARDIA_SOLO_AUTOSCOUT"] = "1"
            run("lombardia")
        if _due(f"mille:{versione}", 24 * 365):
            mille.run(versione=versione)          # i migliori di Milano e dintorni, con le foto
        log.info("LOMBARDIA analisi_manuale: %s", manuale.run(solo_nuove=True))
        log.info("LOMBARDIA verifica: %s", recheck.run())
        sys.exit(0)
    if mode == "incidentate":
        from . import manuale, mille, recheck
        from .ciclo import _due
        versione = os.environ.get("INCIDENTATE_VERSIONE", "inc-v1")
        if _due("collect:incidentate", int(os.environ.get("INCIDENTATE_ORE", "20"))):
            run("incidentate")
        if _due(f"mille:{versione}", 24 * 365):
            # le incidentate migliori di tutta Italia con le foto, per il controllo uno per uno (pezzi da stimare)
            mille.run(versione=versione, ovunque=True, danneggiate=True)
        log.info("INCIDENTATE analisi_manuale: %s", manuale.run())
        log.info("INCIDENTATE verifica: %s", recheck.run())
        if os.environ.get("POI_RAVENNA", "1") == "1":
            mode = "ravenna"                       # poi completa la raccolta di Ravenna
        else:
            sys.exit(0)
    if mode == "ravenna":
        from . import manuale, mille, recheck
        from ..zone import ZONE
        from .ciclo import _due
        versione = os.environ.get("RAVENNA_VERSIONE", "ra-v1")
        if _due("collect:ravenna", int(os.environ.get("RAVENNA_ORE", "20"))):
            run("ravenna")
        if _due(f"mille:{versione}", 24 * 365):
            # i migliori di Ravenna e dintorni (Subito e AutoScout24) con le foto, per il controllo uno per uno
            mille.run(versione=versione, province=ZONE["ravenna"]["province"])
        log.info("RAVENNA analisi_manuale: %s", manuale.run())
        log.info("RAVENNA verifica: %s", recheck.run())
        sys.exit(0)
    if mode in ("autoscout_massiva", "autoscout"):
        from .ciclo import _due
        if mode == "autoscout_massiva" and not _due("collect:autoscout_massiva", 24 * 365):
            mode = "autoscout"            # la notte aggressiva è già fatta: da qui solo le novità
        run(mode)
        from . import mille
        versione = "as-" + os.environ.get("AUTOSCOUT_MILLE_VERSIONE", "v2")
        if _due(f"mille:{versione}", 24 * 365):
            # i migliori di AutoScout24 con le foto, per il controllo uno per uno
            mille.run(fonte="autoscout24", versione=versione)
        sys.exit(0)
    if os.environ.get("SUBITO_PROBE") == "1":
        # Diagnostica di accesso: nessuna raccolta finché la variabile è attiva
        from ..collectors.probe import run as probe_run
        probe_run()
        sys.exit(0)
    if mode == "facebook":
        # una raccolta Facebook al giorno basta (ogni riga si paga, anche i doppioni): se il ciclo
        # o un altro lavoro l'ha già fatta nelle ultime ore, questo giro non riscarica
        from .ciclo import facebook_due
        if not facebook_due(int(os.environ.get("FACEBOOK_ORE", "23"))):
            log.info("Facebook già raccolto nelle ultime %s ore: niente da fare", os.environ.get("FACEBOOK_ORE", "23"))
            sys.exit(0)
    if os.environ.get("CICLO_COMPLETO") == "1" and mode == "opportunita":
        from .ciclo import run as ciclo_run
        ciclo_run()
        _ai_prezzi()
        sys.exit(0)
    if tempo_ok("raccolta", 10, _t0_loop) and (_giro is None or _giro.tempo_per("raccolta", 30)):
        if _giro is not None:
            _giro.fase("raccolta")
        run(mode)
    if mode == "mercato" and tempo_ok("modello", 10, _t0_loop):
        # dopo la raccolta notturna: riaddestra il modello se ha più di 7 giorni
        from ..pricing.train import run as train_run
        train_run()
        # 16/11 (fond-server): passo notturno (zona completa con la configurazione del cron opportunità) in un processo
        # nuovo: la memoria dell'addestramento si libera tutta. Da lì poi mercato_nord (se dovuto) e il modello AI.
        try:
            if notte_dovuta(float(os.environ["CRON_T0"])):
                avvia_notte(float(os.environ["CRON_T0"]))
        except Exception as e:
            log.warning("NOTTE non avviata: %s", str(e)[:300])
        # 19/11: notte non dovuta (avvia_notte è tornata): confronti mirati qui, se la memoria dell'addestramento lo
        # permette (altrimenti la notte dopo). 20/11 (revisione B1): con mercato_nord dovuto NON qui ma DOPO
        # mercato_nord (processo "nord", fase_nord_processo; senza processo a parte, subito dopo qui sotto)
        _nord = nord_dovuto()
        if not _nord:
            confronti_notte("mercato")
        # una volta a settimana: prezzi di mercato da tutto il Nord (AutoScout24) per il modello AI e i confronti
        if _nord:
            if os.environ.get("NORD_PROCESSO", "1") == "1":
                # 12/11: in un processo NUOVO (la memoria dell'addestramento, ~270 MB, si libera tutta), che poi fa
                # anche il modello AI dei prezzi. Dopo questa riga non si torna più qui.
                os.environ["MERCATO_NORD_FASE"] = "1"
                sys.stdout.flush()
                sys.stderr.flush()
                os.execv(sys.executable, [sys.executable, "-m", "dealfinder.pipeline.collect", "mercato"])
            fase_mercato_nord()
            confronti_notte("mercato_dopo_nord")
    # L'analisi parte se non è esclusa dal comando, oppure se ANALISI_ATTIVA=1 (impostabile da Render)
    analisi = "--senza-analisi" not in sys.argv or os.environ.get("ANALISI_ATTIVA") == "1"
    if mode in ("opportunita", "facebook") and analisi and (_giro is None or _giro.tempo_per("analisi", 10)):
        if _giro is not None:
            _giro.fase("analisi")
        from .process import run as process_run
        process_run("tutto")
    if mode == "opportunita":
        if _giro is not None:
            _giro.fase("schede_pagine")
        _schede_pagine(_t0_loop, _giro)
    if mode in ("opportunita", "mercato") and tempo_ok("ai_prezzi", 10.5, _t0_loop) \
            and (_giro is None or _giro.tempo_per("ai_prezzi", _turni.stima("ai_prezzi", float(
                os.environ.get("AI_PREZZI_STIMA_MIN") or 30)))):
        if _giro is not None:
            try:                           # 16/11: dentro il tetto del giro, con un tempo massimo (non ritorna)
                _turni.ai_prezzi_nel_giro(_giro)
            except Exception as e:
                log.warning("GIRO ai_prezzi nel giro non avviato: %s", str(e)[:200])
            _giro.chiudi(True)
        _ai_prezzi()                       # ultimo passo: sostituisce il processo (memoria pulita)
    if _giro is not None:
        _giro.chiudi(True)
