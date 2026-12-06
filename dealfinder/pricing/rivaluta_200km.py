"""28/11 (lontane e Subito 200 km, decisione del cliente 28/11 11:09, "ti autorizzo con il sì"): far arrivare alla
valutazione e al sito le auto GIÀ LETTE delle province entro 200 km da Milano (zone.PROVINCE_200KM), prima le
lontane (Verona, Modena, Vicenza, Trento, Massa, La Spezia, Savona, Imperia, Aosta, Genova, Parma, Reggio Emilia),
senza cambiare nessuna regola di margine.

Perché non arrivavano (diagnosi del 28/11):
- mercato_nord (pipeline/collect.py, cron mercato, AutoScout24 entro 350 km) salvava ogni annuncio del Nord fuori da
  zone.tutte() come stage 'mercato' / motivo 'mercato_nord' ("mai proposta", valutazione.NON_PROPOSTE): Verona,
  Vicenza, Trento, Modena, Savona, Imperia, La Spezia, Aosta. La lettura dei 200 km li ha trovati già nel database
  ("invariati": 38 nuovi su 47.430 salvati) e il salvataggio degli invariati non tocca lo stadio; la promozione
  (ricalcolo.promuovi_utilitarie, valutazione.PROMUOVI_SQL) esclude i "solo confronto": mai in scovo.LIST_SQL.
- il giro della zona (benzina_mi, province_zona = 100 km + Torino) non sceglie mai queste province e la lettura
  (lettura_completa, lettura_200km) salva senza valutare: restava solo il ricalcolo delle utilitarie, una volta al
  giorno, che le valutava ma non poteva pubblicarle.

Lavoro una tantum: BREVO_IMPORT_LISTE=rivaluta_200km:<etichetta>[:<ore>] (coda_lavori, SOLO_SITO, _lungo). Per ogni
provincia (prima le lontane):
1. i PRIVATI attivi segnati 'mercato_nord' tornano annunci normali (stage 'nuovo'): solo quelli, i commercianti restano
   prezzi di riferimento;
2. si valutano (valutazione.valuta_e_scrivi, lo stesso calcolo di tutti: pricing/valore_base) i privati attivi con le
   condizioni delle utilitarie (ricalcolo.UTIL_SQL: visti negli ultimi 14 giorni, anno e km del sito, auto sane, mai
   gli scarti fissi né l'analisi manuale) e prezzo fino a 200.000 € (il tetto del sito), NON valutati nelle ultime
   <ore> ore (24), più quelli appena sbloccati e le buone ancora fuori dal sito;
3. le buone (margine almeno alla soglia del sito, numero non escluso) vanno sul sito con la promozione delle
   utilitarie (ricalcolo.promuovi_utilitarie, stesse istruzioni): il numero lo controlla il sito, come sempre.
A blocchi di gruppi interi (marca/modello/alimentazione) con una pausa a ogni gruppo: gira nel processo del sito.
Lucchetto: quello delle utilitarie (ricalcolo._UTIL_LOCK, mai due calcoli completi insieme nello stesso processo; si
aspetta fino a ATTESA_MIN minuti) e la riga di _lungo (mai due processi). Le province finite si ricordano (passi, job
"rivaluta_200km:<etichetta>"): dopo un riavvio si riprende dalla provincia successiva.
Log: RIVALUTA_200KM {per_provincia: {letti, sbloccati, valutati, con_margine, promosse, dati_insufficienti}, ...}.

Mercato (non gonfiare i prezzi): il 28/11 il valore era quello di valore_base.zona_di, cioè per le province lontane i
commercianti e le vendute delle 16 province della zona di Milano (PROVINCE_100KM). Dal 29/11 (decisione del cliente
28/11 23:41, "prezzo di mercato per zona") le 12 province lontane hanno il mercato della loro zona con ripiego graduale
(valore_base.catena_zone: zona propria -> vicine entro 100 km -> Milano), stesse regole del valore prudente.

29/11, modo "zona" (rivalutazione LEGGERA delle sole 12 province lontane col mercato per zona):
    BREVO_IMPORT_LISTE=rivaluta_200km:<etichetta>:0:zona
- solo le province di LONTANE (Milano, Torino e Ravenna non cambiano: non si rifanno);
- <ore> = 0: tutte le auto delle condizioni di IDS_SQL, anche quelle valutate di recente col mercato di Milano;
- nessuno sblocco (SBLOCCA_SQL è già stato fatto dal lavoro del 28/11 e mercato_nord non segna più i privati);
- LEGGERO sul database (la notte del 28-29/11 una rivalutazione completa l'ha rallentato fino a impedire il deploy):
  blocchi di BLOCCO_LEGGERO (40) auto, PAUSA_BLOCCO_S (3 s) tra un blocco e l'altro, PAUSA_GRUPPO_LEGGERO (0,2 s) a
  ogni gruppo, statement_timeout STATEMENT_TIMEOUT_S (20 s) su ogni connessione del lavoro (una query lenta si ferma,
  il blocco si salta e si conta in blocchi_errore; RESET a fine blocco: la connessione torna al pool pulita).
Stima: ~1.500-3.000 privati attivi nelle 12 province (dati SITO_PROVINCE/RIVALUTA_200KM del 28/11), ~40-75 blocchi; un
blocco da 40 auto ~10-20 s (una query per gruppo e zona) + 3 s di pausa: circa 15-30 minuti in tutto, al massimo
ORE_MAX ore (poi si ferma e riprende dalla provincia dopo).
"""
from __future__ import annotations

import json
import logging
import time
from collections import Counter

log = logging.getLogger("valutazione")

# prima le province lontane (fuori dalla zona del giro e dal mercato di Milano), poi le altre dei 200 km
LONTANE = ("VR", "MO", "VI", "TN", "MS", "SP", "SV", "IM", "AO", "GE", "PR", "RE")
ORE_DEFAULT = 24
PREZZO_MAX = 200000            # tetto del sito (lettura_completa.PREZZO_MAX)
PREZZO_MIN = 500               # come le utilitarie
FONTE = "rivaluta-200km"
PAUSA_GRUPPO_S = 0.05          # come valore_base.rivaluta: il sito resta reattivo
BLOCCO = 200
ORE_MAX = 5                    # oltre: si ferma e solleva (_lungo riprende dalla provincia dopo al prossimo avvio)
ATTESA_MIN = 40                # minuti di attesa al massimo se le utilitarie stanno girando nello stesso processo
# 29/11 modo "zona" (leggero): vedi sopra
BLOCCO_LEGGERO = 40
PAUSA_BLOCCO_S = 3.0
PAUSA_GRUPPO_LEGGERO = 0.2
STATEMENT_TIMEOUT_S = 20
IDS_TIMEOUT_S = 900            # solo la scelta delle auto della provincia: all'avvio il database è carico (29/11: 20 e 120 s non bastavano)
ATTESA_AVVIO_S = 1800          # modo zona: aspetta 30 min dall'avvio (fine del primo ELENCO) prima di partire

_MOT = "btrim(split_part(COALESCE(l.stage_reason, ''), '|', 1))"
# 1. privati "solo prezzo" di mercato_nord: annunci normali (solo il motivo mercato_nord, mai fuori_regole)
SBLOCCA_SQL = ("UPDATE listings l SET stage = 'nuovo', stage_reason = NULL "
               "WHERE l.status = 'attivo' AND l.seller_type = 'privato' AND l.province = %(p)s "
               "AND l.stage = 'mercato' AND " + _MOT + " = 'mercato_nord' RETURNING l.id")
# 2. le auto da valutare: condizioni di ricalcolo.UTIL_SQL, prezzo fino al tetto del sito
IDS_SQL = ("SELECT l.id, l.make, l.model, l.fuel FROM listings l "
           "WHERE l.status = 'attivo' AND l.seller_type = 'privato' AND l.province = %(p)s "
           "AND l.price_eur BETWEEN %(lo)s AND %(hi)s AND l.year >= %(anno)s AND COALESCE(l.mileage_km, 0) <= %(km)s "
           "AND l.last_seen_at > now() - interval '14 days' AND l.source IN ('subito','autoscout24','facebook') "
           "AND COALESCE(l.damage_class, 'sconosciuto') IN ('nessuno','sconosciuto') AND NOT COALESCE(l.problem_search, false) "
           "AND " + _MOT + " NOT IN ('doppione','truffa','prezzo_finto','dati_incoerenti') "
           "AND COALESCE(l.stage_reason, '') NOT LIKE 'analisi_manuale%%' "
           "AND NOT (l.stage = 'mercato' AND " + _MOT + " IN ('mercato_nord','fuori_regole')) "
           "AND (l.id = ANY(%(sbloccati)s) "
           "     OR NOT EXISTS (SELECT 1 FROM valutazioni_policy vp WHERE vp.listing_id = l.id "
           "                    AND vp.computed_at > now() - make_interval(hours => %(ore)s)) "
           "     OR (l.stage IS DISTINCT FROM 'approfondito' AND EXISTS (SELECT 1 FROM valutazioni_policy vp "
           "         WHERE vp.listing_id = l.id AND vp.categoria = ANY(%(buone)s)))) "
           "ORDER BY lower(COALESCE(l.make, '')), lower(COALESCE(l.model, '')), COALESCE(l.fuel, ''), l.id")
# 6/12: con <ore> = 0 si rifanno TUTTE le auto della provincia: le condizioni sulle valutazioni salvate (EXISTS per
# riga) non escludono niente ma rendevano la scelta lentissima (Bergamo: statement timeout dopo 15 minuti)
IDS_SQL_TUTTE = IDS_SQL.split("AND (l.id = ANY(%(sbloccati)s)")[0] + \
    "ORDER BY lower(COALESCE(l.make, '')), lower(COALESCE(l.model, '')), COALESCE(l.fuel, ''), l.id"


def province() -> list:
    """Le 33 province entro 200 km, prima le lontane."""
    from ..zone import PROVINCE_200KM, ROMA
    tutte = [p for p in PROVINCE_200KM if p not in ROMA]
    return [p for p in LONTANE if p in tutte] + [p for p in tutte if p not in LONTANE]


def leggi_modo(spec: str) -> str:
    """rivaluta_200km:<etichetta>:<ore>:zona -> "zona" (leggero, solo le lontane); altrimenti "" (il lavoro del 28/11)."""
    parti = (spec or "").split(":")
    m = parti[3].strip().lower() if len(parti) > 3 else ""
    return m if m in ("zona", "roma", "locali") else ""


def province_modo(modo: str) -> list:
    """Province del lavoro: modo "zona" = solo le 12 lontane (quelle col mercato per zona), altrimenti le 33."""
    if modo == "zona":
        from .valore_base import PROPRIA
        return [p for p in LONTANE if p in PROPRIA]
    if modo == "locali":        # 6/12 (cliente: "far ricalcolare le auto lontane più in fretta"): le 14 province
        # lontane della zona di Milano col mercato locale (valore_base.LOCALE), prima Lombardia est (Sergnano), poi
        # laghi, Lombardia sud, Piemonte nord. Solo privati (IDS_SQL): i commercianti restano solo confronti
        from .valore_base import LOCALE, LOCALI
        ordine = ["lombardia_est", "laghi", "lombardia_sud", "piemonte_nord"]
        return sorted(LOCALE, key=lambda p: (ordine.index(LOCALE[p]) if LOCALE[p] in ordine else 9, p))
    if modo == "roma":          # 30/11: Roma e dintorni entro 100 km da CG Auto Roma Group (zone.ROMA_SITO), leggero
        from ..zone import ROMA_SITO
        # 1/12 (cliente: le auto di Roma subito): prima la provincia di Roma, che ha quasi tutte le auto
        return sorted(ROMA_SITO, key=lambda p: (p != "RM", p))
    return province()


def _leggera(connetti, secondi: int):
    """Connessione del modo leggero: statement_timeout di sessione, tolto (RESET) prima di tornare al pool."""
    from contextlib import contextmanager

    @contextmanager
    def cm():
        with connetti() as conn:
            conn.execute(f"SET statement_timeout = '{int(secondi)}s'")
            try:
                yield conn
            finally:
                try:
                    conn.rollback()
                    conn.execute("RESET statement_timeout")
                    conn.commit()
                except Exception:
                    pass
    return cm


def leggi_spec(spec: str) -> tuple[str, int]:
    """rivaluta_200km:<etichetta>[:<ore>] -> (etichetta, ore)."""
    parti = (spec or "").split(":")
    etichetta = (parti[1] if len(parti) > 1 else "") or "ora"
    ore = ORE_DEFAULT
    if len(parti) > 2 and parti[2].strip().isdigit():
        ore = max(0, int(parti[2]))
    return etichetta[:40], ore


def lavoro(spec: str = "", connetti=None, ves=None, fatto=None, segna=None, finito=None, lucchetto=None,
           adesso=time.time, dormi=None) -> dict:
    """BREVO_IMPORT_LISTE=rivaluta_200km:<etichetta>[:<ore>]. Tutto sostituibile nei test."""
    from .. import regole as RG
    from ..pipeline import passi
    from ..web import scovo
    from . import ricalcolo as R
    from .valore_base import _blocchi
    from .valutazione import valuta_e_scrivi
    if connetti is None:
        from ..db import connect as connetti
    ves = ves or valuta_e_scrivi
    lucchetto = lucchetto if lucchetto is not None else R._UTIL_LOCK
    etichetta, ore = leggi_spec(spec)
    modo = leggi_modo(spec)
    leggero = modo in ("zona", "roma", "locali")
    job = f"rivaluta_200km:{etichetta}"
    t0 = adesso()
    esito: dict = {"job": job, "ore": ore, "per_provincia": {}, "fermata": None}
    if leggero:
        esito["modo"] = modo
        connetti = _leggera(connetti, STATEMENT_TIMEOUT_S)
    blocco = BLOCCO_LEGGERO if leggero else BLOCCO
    pausa_g = PAUSA_GRUPPO_LEGGERO if leggero else PAUSA_GRUPPO_S
    dormi = dormi or time.sleep
    if leggero and dormi is time.sleep:          # 29/11: non partire insieme al primo ELENCO dopo l'avvio
        dormi(300 if modo in ("roma", "locali") else ATTESA_AVVIO_S)   # 1/12: Roma urgente, 5 minuti bastano
    if not lucchetto.acquire(timeout=ATTESA_MIN * 60):
        esito["fermata"] = "utilitarie_in_corso"
        log.warning("RIVALUTA_200KM %s", json.dumps(esito, ensure_ascii=False))
        raise RuntimeError("utilitarie in corso nello stesso processo: si riprova al prossimo avvio")
    try:
        with passi.locale(job):
            fatto = fatto or passi.fatto
            segna = segna or passi.segna
            a = RG.regole().ammissione
            for p in province_modo(modo):
                if fatto(f"prov:{p}"):
                    continue
                if adesso() - t0 > ORE_MAX * 3600:
                    esito["fermata"] = "tempo"
                    break
                st: Counter = Counter()
                with connetti() as conn:
                    sbloccati = [] if leggero else [r["id"] for r in conn.execute(SBLOCCA_SQL, {"p": p}).fetchall()]
                    conn.commit()
                    if leggero:                               # 29/11 03:46: la scelta delle auto (una query per
                        conn.execute(f"SET LOCAL statement_timeout = '{IDS_TIMEOUT_S}s'")   # provincia) all'avvio
                    righe = [dict(r) for r in conn.execute(IDS_SQL_TUTTE if int(ore) == 0 and not sbloccati else IDS_SQL, {
                        "p": p, "lo": PREZZO_MIN, "hi": PREZZO_MAX, "anno": int(a.anno_min), "km": int(a.km_max),
                        "ore": int(ore), "sbloccati": sbloccati, "buone": sorted(scovo.CATEGORIE_SITO)}).fetchall()]
                    conn.commit()
                st["sbloccati"] = len(sbloccati)
                st["letti"] = len(righe)
                for n_b, pezzo in enumerate(_blocchi(righe, blocco)):
                    if adesso() - t0 > ORE_MAX * 3600:
                        esito["fermata"] = "tempo"
                        break
                    if leggero and n_b:
                        dormi(PAUSA_BLOCCO_S)                 # il database respira tra un blocco e l'altro
                    try:
                        with connetti() as conn:
                            es = ves(conn, pezzo, FONTE, pubblica=False, pausa_gruppo=pausa_g)
                            conn.commit()
                            buone = R.scelte_utilitarie(es)
                            n, promosse = R.promuovi_utilitarie(conn, buone)
                            conn.commit()
                    except Exception as e:
                        st["blocchi_errore"] += 1
                        log.warning("RIVALUTA_200KM %s blocco di %d auto non riuscito: %s", p, len(pezzo),
                                    type(e).__name__)
                        continue
                    st["valutati"] += len(es.valutazioni)
                    st["con_margine"] += n
                    st["promosse"] += promosse
                    st["dati_insufficienti"] += sum(1 for v in es.valutazioni.values()
                                                    if v.get("categoria") == "dati_insufficienti")
                    st["errori"] += int(es.stats.get("errore", 0))
                    for k, n in es.stats.items():               # 29/11: zona di mercato usata (mercato_zona:<zona>)
                        if str(k).startswith("mercato_zona:"):
                            st[k] += int(n)
                esito["per_provincia"][p] = {k: int(st.get(k, 0)) for k in (
                    "letti", "sbloccati", "valutati", "con_margine", "promosse", "dati_insufficienti")}
                if st.get("blocchi_errore"):
                    esito["per_provincia"][p]["blocchi_errore"] = int(st["blocchi_errore"])
                zz = {k.split(":", 1)[1]: int(n) for k, n in st.items() if str(k).startswith("mercato_zona:")}
                if zz:
                    esito["per_provincia"][p]["mercato_zona"] = zz
                if esito["fermata"]:
                    break
                segna(f"prov:{p}")
                log.warning("RIVALUTA_200KM provincia %s %s", p, json.dumps(esito["per_provincia"][p]))
    finally:
        lucchetto.release()
    tot: Counter = Counter()
    for v in esito["per_provincia"].values():
        tot.update({k: n for k, n in v.items() if isinstance(n, int)})
        tot.update({"mercato_zona:" + z: n for z, n in (v.get("mercato_zona") or {}).items()})
    esito["totale"] = dict(tot)
    esito["minuti"] = round((adesso() - t0) / 60)
    log.warning("RIVALUTA_200KM %s", json.dumps(esito, ensure_ascii=False))
    if esito["fermata"]:
        raise RuntimeError(f"rivalutazione 200 km fermata ({esito['fermata']}): si riprende al prossimo avvio")
    try:
        (finito or passi.finito)(job)
    except Exception as e:
        log.warning("RIVALUTA_200KM passi non cancellati: %s", type(e).__name__)
    return esito
