"""Dati per il sito Scovo: schede compatte, lette direttamente dal database (veloci).

Per ogni auto il sito riceve solo quello che mostra:
  prezzo richiesto, riparazioni da–a (solo pezzi), prezzo medio di mercato.
La rivendita (mercato meno lo sconto scelto, 10% di default, da 0 a 10%) e il guadagno da–a
si calcolano sul telefono, così cambiando lo sconto tutto si aggiorna subito:
  guadagno = mercato × (1 − sconto) − prezzo − costi fissi (passaggio 90 + pulizia 50) − riparazioni

I dati personali dei venditori non si mostrano: i numeri di telefono vengono tolti
dalla descrizione; il commerciante chiama solo dal bottone "Parla col venditore",
che conta come apertura (dopo 7 commercianti diversi l'auto sparisce).
"""
from __future__ import annotations

import json
import os
import re

from . import foto
from ..pricing.policy_v2 import POLICY_VERSION, CATEGORIE

# Policy di valutazione (pricing/policy_v2.py). POLICY_SITO=pv2: sul sito vanno solo le auto che la nuova
# policy qualifica (categorie in POLICY_CATEGORIE_SITO) e si mostrano i suoi numeri (M, L, R, costi, margine).
# POLICY_SITO=v1 torna alla regola precedente (mercato −10% − 140 € − ricambi).
POLICY_SITO = os.environ.get("POLICY_SITO", "pv2")
CATEGORIE_SITO = set(os.environ.get("POLICY_CATEGORIE_SITO", "opportunita,candidato").split(","))
POLICY_PRONTA = {"ok": False}     # True quando il ricalcolo ha già valutato le auto (fino ad allora vale la regola v1)

COSTI_FISSI = {"passaggio": 90, "pulizia": 50}
SCONTO_DEFAULT = int(os.environ.get("SCONTO_RIVENDITA", "10"))   # rivendita: al massimo 10% sotto mercato
# guadagno minimo (caso peggiore, rivendita al 10% sotto mercato) per proporre un'auto,
# secondo il prezzo di acquisto: fino a 5.000 € → 1.500; 5.000–8.000 → 2.000; 8.000–12.000 → 3.000; oltre 12.000 → 4.000
# MODALITA_SITO=mille: sul sito vanno i migliori 1.000 per guadagno, con un minimo unico (GUADAGNO_MINIMO_MILLE,
# 500 €) al posto delle soglie per fascia. Con MODALITA_SITO=soglie si torna alle soglie per fascia qui sotto.
MODALITA = os.environ.get("MODALITA_SITO", "soglie")
MINIMO_MILLE = int(os.environ.get("GUADAGNO_MINIMO_MILLE", "500"))
# fino a 1.500 € basta 1.000 € di guadagno (auto da pochi soldi, sane o incidentate)
SOGLIE_FASCE = [(1500, int(os.environ.get("MARGINE_FINO_1500", "1000"))),
          (5000, int(os.environ.get("MARGINE_FINO_5000", "1500"))),
          (10**9, int(os.environ.get("MARGINE_OLTRE_5000", "2000")))]
SOGLIE = [(10**9, MINIMO_MILLE)] if MODALITA == "mille" else SOGLIE_FASCE
MARGINE_MINIMO = SOGLIE[0][1]


# Margini minimi (regole del cliente, 17/10): margine = rivendita prudente − prezzo, mai sotto 1.500 €.
# Prezzo d'acquisto fino a 7.000 € → 1.500 (dal 2/11 sera; prima 5.000); 7.000–10.000 → 2.200; 10.000–15.000 → 3.200; 15.000–20.000 → 4.000;
# 20.000–30.000 → 5.000; oltre → 6.000. Variabile SOGLIE_PV "5000:1500,10000:2200,..." per cambiarle.
def _soglie_pv(raw: str | None = None):
    raw = os.environ.get("SOGLIE_PV") if raw is None else raw
    if raw:
        try:
            # come prima: un pezzo vuoto o storto (anche una virgola finale) fa tornare al default
            fasce = [(int(a), int(b)) for a, b in (x.split(":") for x in raw.split(","))]
            # 16/11 (bug dell'impronta): la fascia "oltre" (10**9) si aggiunge SOLO se la variabile non la contiene già.
            # Su Render SOGLIE_PV finisce con "1000000000:5000": prima la tabella del sito aveva l'ultima fascia due
            # volte, l'impronta delle regole (regole.impronta, che include SOGLIE_PV) era diversa da quella del cron
            # col default e la guardia delle scritture vedeva "regole_cambiate". Le soglie effettive non cambiano:
            # soglia() prende la prima fascia che vale, e la copia in più non era mai raggiungibile.
            if fasce and fasce[-1][0] < 10**9:
                fasce.append((10**9, fasce[-1][1]))
            if fasce:
                return fasce
        except (ValueError, IndexError):
            pass
    # 2/11 sera (cliente: "abbassiamo fino ai 7k, va bene solo 1.500 € di margine"): 1.500 € fino a 7.000 €
    # 3/11 10:25 (cliente: "più basse, circa −20%", presentazione): 1.800 / 2.500 / 3.200 / 4.000 / 5.000
    return [(7000, 1500), (10000, 1800), (15000, 2500), (20000, 3200), (30000, 4000), (10**9, 5000)]


SOGLIE_PV = _soglie_pv()


# 16/11 (fond-auto): la stessa auto pubblicata su Subito E su AutoScout24 compariva due volte sul sito (9 coppie su 323
# privati il 16/11): pipeline/collect.doppione_altro_sito scatta solo sugli AutoScout24 NUOVI. Non è una regola nuova:
# nell'elenco già calcolato (dopo tutte le regole del sito, prima dei tetti) si tiene UNA sola auto per coppia.
# Stessa auto = siti diversi, stessa marca e modello, stesso anno, km entro ±3%, prezzo entro ±7%, stessa provincia,
# stessa alimentazione e cambio (se noti da tutte e due le parti), potenza entro ±5% (se nota).
# Si tiene quella con il numero, poi quella del privato (17/11), poi con più foto, poi col margine più alto, poi l'annuncio
# più vecchio (id più basso).
# Interruttore SITO_DOPPIONI ("0" = spento, come prima).
DOPPIONI_KM = .03
DOPPIONI_PREZZO = .07


def _provincia_auto(it: dict) -> str | None:
    p = ((it.get("_r") or {}).get("provincia") or "")
    if not p:
        m = re.search(r"\((\w\w)\)\s*$", str(it.get("zona") or ""))
        p = m.group(1) if m else ""
    return p.upper() or None


def _uguali_se_noti(a, b) -> bool:
    """Stesso valore se noto da tutte e due le parti (un dato mancante non separa due annunci)."""
    if a in (None, "") or b in (None, ""):
        return True
    return str(a).strip().lower() == str(b).strip().lower()


def _vicini(a, b, tol: float) -> bool:
    try:
        a, b = float(a), float(b)
    except (TypeError, ValueError):
        return False
    return abs(a - b) <= tol * max(a, b, 1.0)


def stessa_auto_due_siti(a: dict, b: dict) -> bool:
    if not a.get("fonte") or not b.get("fonte") or a.get("fonte") == b.get("fonte"):
        return False
    if a.get("supercar") or b.get("supercar"):
        return False
    if str(a.get("marca") or "").lower() != str(b.get("marca") or "").lower() or not a.get("marca"):
        return False
    if str(a.get("modello") or "").lower() != str(b.get("modello") or "").lower() or not a.get("modello"):
        return False
    if not a.get("anno") or a.get("anno") != b.get("anno"):
        return False
    if a.get("km") is None or b.get("km") is None or not _vicini(a["km"], b["km"], DOPPIONI_KM):
        return False
    pa = a.get("prezzo_annuncio") or a.get("prezzo")
    pb = b.get("prezzo_annuncio") or b.get("prezzo")
    if not pa or not pb or not _vicini(pa, pb, DOPPIONI_PREZZO):
        return False
    if not (_uguali_se_noti(a.get("carb"), b.get("carb")) and _uguali_se_noti(a.get("cambio"), b.get("cambio"))):
        return False
    # 17/11 (notte-09): la scheda dell'elenco non ha la potenza: si legge da _r["kw"] (caricamento, web/app._arricchisci).
    # Prima il controllo della potenza non scattava mai e due auto diverse (stesso modello, motori diversi) potevano
    # risultare "la stessa auto"
    ka = a.get("kw") or a.get("potenza") or (a.get("_r") or {}).get("kw")
    kb = b.get("kw") or b.get("potenza") or (b.get("_r") or {}).get("kw")
    if ka and kb and not _vicini(ka, kb, .05):
        return False
    pa_, pb_ = _provincia_auto(a), _provincia_auto(b)
    return bool(pa_ and pb_ and pa_ == pb_)


def _di_commerciante(it: dict) -> bool:
    return bool(str(it.get("_tipo") or "").startswith("comm_") or it.get("commerciante")
                or (it.get("_r") or {}).get("seller_type") == "commerciante")


def _preferenza(it: dict) -> tuple:
    marg = (it.get("pv") or {}).get("margine") if isinstance(it.get("pv"), dict) else None
    # 17/11 (notte-09): a parità di numero si tiene il PRIVATO. Prima poteva restare la copia del commerciante, che poi
    # il tetto dei commercianti (40 lontani / 60 in tutto) toglieva: l'auto spariva dal sito anche se la copia del
    # privato (i privati non hanno tetto) sarebbe rimasta.
    return (0 if (it.get("_r") or {}).get("tel") else 1, 1 if _di_commerciante(it) else 0, -int(it.get("n_foto") or 0),
            -int(marg or 0), it.get("id") if isinstance(it.get("id"), int) else 10**12)


def togli_doppioni(items: list[dict]) -> tuple[list[dict], dict]:
    """(elenco senza doppioni Subito/AutoScout24, {id tolto: id tenuto}). L'ordine dell'elenco non cambia."""
    if os.environ.get("SITO_DOPPIONI", "1").strip() == "0":
        return items, {}
    gruppi: dict = {}
    for it in items:
        k = (str(it.get("marca") or "").lower(), str(it.get("modello") or "").lower(), it.get("anno"))
        gruppi.setdefault(k, []).append(it)
    via: dict = {}
    for gr in gruppi.values():
        if len(gr) < 2:
            continue
        for it in sorted(gr, key=_preferenza):             # i preferiti per primi: tolgono i loro doppioni
            if it.get("id") in via:
                continue
            for altro in gr:
                if altro is it or altro.get("id") in via or altro.get("id") == it.get("id"):
                    continue
                if stessa_auto_due_siti(it, altro) and _preferenza(it) < _preferenza(altro):
                    via[altro.get("id")] = it.get("id")
    if not via:
        return items, {}
    return [it for it in items if it.get("id") not in via], via


def soglia(prezzo: int) -> int:
    if POLICY_SITO == "pv2":
        return next(m for limite, m in SOGLIE_PV if prezzo < limite or limite == 10**9)
    return next(m for limite, m in SOGLIE if prezzo <= limite)



# 10/11 (cliente: "riabbassa tutte le auto, per le più piccole togli poco, parti da 700 e sali fino a un massimo di
# 3.000 €; tra un'oretta rimettile"): il prezzo MOSTRATO al commerciante (elenco e scheda) è quello dell'annuncio meno
# il ribasso della sua fascia; il margine mostrato sale di altrettanto. Le regole del sito lavorano sempre sul prezzo
# vero: nessuna auto entra grazie al ribasso. Il prezzo vero resta in prezzo_annuncio.
#   SITO_RIBASSO       "da:euro,da:euro,..." (prezzo da cui parte la fascia : euro tolti); "0" = spento
#   SITO_RIBASSO_FINO  data e ora ISO dopo cui il ribasso si spegne da solo
RIBASSO_SCHEMA = "2000:700,6000:1000,10000:1500,15000:2000,20000:2500,30000:3000"
RIBASSO_FINO = "2026-11-12T11:50:00+01:00"   # 12/11 10:24 cliente: ribassi come ieri, per un'ora durante l'incontro


def _ribasso_fasce(ora=None) -> list[tuple[int, int]]:
    from datetime import datetime, timezone
    from . import impostazioni          # 12/11: dal pannello (/gestione → Sito), senza deploy; vince sul codice
    r = impostazioni.ribasso()
    if r is not None:
        return impostazioni.fasce_ribasso(r, ora)
    try:
        fino = os.environ.get("SITO_RIBASSO_FINO", RIBASSO_FINO).strip()
        # 12/11 (allineato al ramo pagamenti-sicurezza): senza impostazioni nel database, data vuota = SPENTO
        # (prima una variabile vuota su Render riaccendeva il ribasso per sempre)
        if not fino or (ora or datetime.now(timezone.utc)) >= datetime.fromisoformat(fino):
            return []
        # 1/12 (cliente: "toglili adesso e attivali a mezzogiorno e 25"): SITO_RIBASSO_DA = ora di accensione,
        # così si programma senza riavviare il sito all'ora giusta
        da = os.environ.get("SITO_RIBASSO_DA", "").strip()
        if da and (ora or datetime.now(timezone.utc)) < datetime.fromisoformat(da):
            return []
        raw = os.environ.get("SITO_RIBASSO", RIBASSO_SCHEMA)
        return sorted((int(a), max(0, min(3000, int(b)))) for a, b in (x.split(":") for x in raw.split(",") if x.strip()))
    except Exception:
        return []


def ribasso_per(prezzo: int, ora=None) -> int:
    eur = 0
    for da, e in _ribasso_fasce(ora):
        if prezzo >= da:
            eur = e
    return eur


def prezzo_sito(it: dict, ora=None) -> dict:
    """Copia dell'auto con il prezzo mostrato ribassato secondo la fascia; altrimenti l'auto com'è."""
    if it.get("supercar") or it.get("trattare") or it.get("prezzo_annuncio"):
        return it
    p = int(it.get("prezzo") or 0)
    eur = ribasso_per(p, ora)
    if not eur:
        return it
    out = dict(it, prezzo=p - eur, prezzo_annuncio=p)
    for k in ("pv", "valutazione"):
        v = out.get(k)
        if isinstance(v, dict) and v.get("margine") is not None:
            out[k] = dict(v, margine=v["margine"] + eur)
    return out



# 11/11 11:10 (cliente: "rimetti subito la Fiat 500 rossa, mettila per prima come ieri a 6.900"): auto messe in cima
# dal cliente, con il prezzo da mostrare. Riconosciute da marca + km + prezzo dell'annuncio.
IN_CIMA: list = []   # 13/11 12:00 cliente: Fiat 500 rossa di nuovo tolta dal sito


def in_cima(it: dict) -> dict:
    from . import impostazioni          # 12/11: elenco dal pannello (/gestione → Sito); se vuoto vale IN_CIMA
    voci = impostazioni.in_cima()
    for k, e in enumerate(IN_CIMA if voci is None else voci):
        vero = int(it.get("prezzo_annuncio") or it.get("prezzo") or 0)
        if impostazioni.corrisponde(e, it):
            if e.get("visto_dal"):      # 17/11 cliente: data da cui l'auto risulta in vendita (es. Fiat 500 rossa)
                it = dict(it, visto_dal=e["visto_dal"], nuova=e["visto_dal"])
            mostra = e.get("mostra")
            if not mostra or int(mostra) > vero:      # mai un prezzo più alto dell'annuncio: solo in cima
                return dict(it, vetrina=-100 + k)
            out = dict(it, prezzo=int(mostra), prezzo_annuncio=vero, vetrina=-100 + k)
            diff = int(it.get("prezzo") or vero) - int(mostra)
            for kk in ("pv", "valutazione"):
                v = out.get(kk)
                if isinstance(v, dict) and v.get("margine") is not None:
                    out[kk] = dict(v, margine=v["margine"] + diff)
            return out
    return it

def con_netto(it: dict) -> dict:
    """12/11 (margini precisi): `netto` e `costi_netto` (guadagno netto stimato, pricing/netto.py) calcolati sul
    prezzo MOSTRATO: da chiamare DOPO prezzo_sito/in_cima. Il margine lordo e le soglie non cambiano."""
    try:
        from ..pricing import netto as _NT
        return _NT.per_auto(it)
    except Exception:
        return it


def allestimento_auto(it: dict, extra: dict | None = None) -> dict | None:
    """Allestimento riconosciuto (pricing/allestimento.allestimento) per la scheda: dai dati dell'annuncio se ci sono
    (extra = riga completa), altrimenti dal nome mostrato."""
    try:
        from ..pricing.allestimento import allestimento
        e = extra or {}
        return allestimento({"make": e.get("make") or it.get("marca"), "model": e.get("model"),
                             "version_raw": e.get("version_raw"), "title": e.get("title") or it.get("nome"),
                             "description": e.get("description")})
    except Exception:
        return None


def guadagno_minimo(it: dict, sconto: int = SCONTO_DEFAULT) -> int:
    riv = round(it["mercato"] * (1 - sconto / 100))
    return riv - it["prezzo"] - sum(COSTI_FISSI.values()) - it["rip_hi"]


# Prezzo di mercato "realistico" (prudente) mostrato ai commercianti:
#  - meno annunci simili = stima meno sicura = mercato più basso (−5% / −8% / −12%);
#  - il mercato non può superare prezzo × 1,45 + 1.200 € (niente guadagni "folli" non giustificati);
#  - se la stima grezza è oltre prezzo × 2 + 2.500 € l'annuncio non si mostra: dati quasi certamente sbagliati o truffa.
REALISMO = os.environ.get("MERCATO_REALISTICO", "1") == "1"


def mercato_realistico(mercato: float, prezzo: int, confronti: int | None) -> int:
    if not REALISMO:
        return int(round(mercato))
    n = confronti or 0
    f = 0.95 if n >= 10 else 0.92 if n >= 5 else 0.88
    return int(round(min(mercato * f, prezzo * 1.45 + 1200)))


def troppo_bello(mercato: float, prezzo: int) -> bool:
    return REALISMO and mercato > prezzo * 2 + 2500


# auto più vecchie di questo anno non si propongono
ANNO_MINIMO = int(os.environ.get("ANNO_MINIMO", "2007"))
# regola del 12/10: niente auto oltre 180.000 km, né sul sito né nelle selezioni delle raccolte
KM_MASSIMO = int(os.environ.get("KM_MASSIMO", "180000"))


def troppi_km(km) -> bool:
    return km is not None and int(km) > KM_MASSIMO


# Sul sito restano le auto che superano la soglia con la stima di mercato di base (come prima del 12/10),
# ma i numeri mostrati sono quelli prudenti (mercato realistico o rivendita del controllo a mano).
# Il guadagno mostrato deve comunque essere almeno GUADAGNO_MOSTRATO_MINIMO (500 €).
MIN_MOSTRATO = int(os.environ.get("GUADAGNO_MOSTRATO_MINIMO", "500"))


def abbastanza(it: dict | None, policy: bool = True) -> bool:
    if not it:
        return False
    if it.get("anno") and it["anno"] < ANNO_MINIMO:
        return False
    if troppi_km(it.get("km")):
        return False
    if policy and POLICY_SITO == "pv2" and (POLICY_PRONTA["ok"] or it.get("pv")):
        pv = it.get("pv") or {}
        if pv.get("categoria") in CATEGORIE_SITO:
            return True
        # tra le migliori del ricalcolo completo (top_auto): margine vero, un po' sotto la soglia piena
        return bool(it.get("top")) and pv.get("categoria") == "non_conveniente" and pv.get("margine") is not None
    if guadagno_minimo(it) < MIN_MOSTRATO:
        return False
    if it.get("soglia_libera"):            # riammessa dopo il controllo a mano (audit a2): margini già abbassati
        return True
    base = dict(it, mercato=it.get("mercato_base") or it["mercato"])
    return guadagno_minimo(base) >= soglia(it["prezzo"])

# Copertura delle fasce di prezzo (richiesta del 16/10): se in una fascia di prezzo d'acquisto ci sono meno di
# COPERTURA_MIN auto qualificate, si aggiungono le migliori "non convenienti" per margine, purché il margine prudente
# (con tutti i costi) sia almeno COPERTURA_MARGINE_MIN € e almeno COPERTURA_QUOTA della soglia. Sul sito sono
# segnate "Margine sotto soglia": i numeri restano quelli veri, la soglia non viene cambiata.
COPERTURA_FASCE = [1500, 3000, 5000, 8000, 12000, 20000, 10**9]
COPERTURA_MIN = int(os.environ.get("COPERTURA_MIN", "0"))     # 17/10: niente auto sotto soglia per riempire le fasce
COPERTURA_MARGINE_MIN = int(os.environ.get("COPERTURA_MARGINE_MIN", "300"))
COPERTURA_QUOTA = float(os.environ.get("COPERTURA_QUOTA", "0.4"))


def _fascia(prezzo: int) -> int:
    return next(i for i, lim in enumerate(COPERTURA_FASCE) if prezzo < lim)


def di_riserva(it: dict | None) -> bool:
    if not it or not abbastanza(dict(it, pv=dict(it.get("pv") or {}, categoria="opportunita"))):
        return False                          # anno, km e altre regole di base valgono sempre
    pv = it.get("pv") or {}
    m = pv.get("margine")
    return (pv.get("categoria") == "non_conveniente" and m is not None and m >= COPERTURA_MARGINE_MIN
            and m >= COPERTURA_QUOTA * (pv.get("soglia") or 0) and not it.get("incidentata"))


def copri_fasce(items: list[dict], riserva: list[dict]) -> list[dict]:
    if not COPERTURA_MIN or POLICY_SITO != "pv2":
        return []
    conta: dict = {}
    for it in items:
        if not it.get("incidentata"):
            conta[_fascia(it["prezzo"])] = conta.get(_fascia(it["prezzo"]), 0) + 1
    extra = []
    for it in sorted(riserva, key=lambda x: -(x["pv"]["margine"])):
        f = _fascia(it["prezzo"])
        if conta.get(f, 0) < COPERTURA_MIN:
            conta[f] = conta.get(f, 0) + 1
            pv = dict(it["pv"], riempimento=True, etichetta="Margine sotto soglia")
            extra.append(dict(it, pv=pv))
    return extra


# 17/11 (notte-09, imbuto del sito): il motivo dello stadio si legge SENZA le note aggiunte dopo " | ".
# - pipeline/verify.mark aggiunge " | scomparso (404)" (o "venduto sito") quando un annuncio sparisce; se poi riappare
#   con un upsert che non lo rimette in 'nuovo' (pipeline/confronti_extra salva solo il confronto) torna 'attivo' ma
#   con stage_reason "opportunita | scomparso": prima non era più nell'elenco e nemmeno il ricalcolo (che rilegge
#   LIST_SQL) né le utilitarie (solo stage <> 'approfondito') lo rimettevano mai a posto;
# - il giro COMMERCIANTI_TOP (web/app.py) scriveva stage_reason='affidabile' (la fiducia della valutazione al posto
#   del motivo) per le auto "opportunita": mai nell'elenco. Da oggi scrive 'opportunita'; le righe già salvate
#   valgono come 'opportunita'.
# Le regole del sito non cambiano: queste auto passano da tutte le regole come le altre.
MOTIVI_ELENCO = ("opportunita", "affidabile", "da_verificare", "incidentata")


def motivo_stadio(stage_reason) -> str:
    """'opportunita | scomparso (404)' -> 'opportunita': le note dopo '|' non sono il motivo. Si taglia al PRIMO '|'
    (con o senza spazi intorno) e si tolgono gli spazi: stessa lettura di motivo_stadio_sql (LIST_SQL)."""
    return str(stage_reason or "").split("|")[0].strip()


def motivo_stadio_sql(col: str = "l.stage_reason") -> str:
    """Lo stesso taglio di motivo_stadio in SQL: btrim(split_part(col, '|', 1)). Da usare in OGNI confronto esatto
    sul motivo dello stadio (IN (...), = '...'), anche nelle query dei moduli che verranno."""
    return f"btrim(split_part(COALESCE({col}, ''), '|', 1))"


def motivo_elenco_sql(col: str = "l.stage_reason") -> str:
    """17/11 (unione, giudice): "il motivo è uno di quelli dell'elenco" in SQL, con il taglio di motivo_stadio_sql e
    TUTTI i MOTIVI_ELENCO (anche 'affidabile'). Da usare al posto delle liste scritte a mano nelle query."""
    return motivo_stadio_sql(col) + " IN (" + ",".join(f"'{m}'" for m in MOTIVI_ELENCO) + ")"


# 17/11 (notte-09, giudice, 2a revisione): se la valutazione ha salvato il prezzo d'acquisto (riassunto->'acquisto',
# policy_v2.riassunto da oggi) vale solo il confronto diretto: prezzo di oggi diverso da quello valutato = da
# rivalutare (niente corsa tra transazioni: price_events.at è il now() dell'INIZIO della transazione del collettore).
# Le righe salvate prima, senza 'acquisto', usano gli eventi come sotto (segnarle tutte svuoterebbe il sito fino al
# ricalcolo). Senza nessuna valutazione (ECO_SQL con LEFT JOIN vuota): falso.
# 17/11 (notte-09, giudice): prezzo cambiato DOPO la valutazione usata dal sito. upsert_listing (db.py) rimette
# status='attivo' e il prezzo nuovo senza toccare lo stadio: un'auto riapparsa (o col prezzo cambiato) resta
# 'approfondito' col margine pv.margine calcolato sul prezzo VECCHIO (gonfiato se il prezzo è salito). Vero se c'è un
# evento 'prezzo' dopo l'ultima valutazione (valutazioni_policy.computed_at; senza, valuations.created_at) E il prezzo
# di oggi è diverso da quello che l'auto aveva quando è stata valutata (ultimo evento con prezzo fino a quel momento;
# 'ripubblicato' no: porta il prezzo dell'annuncio nuovo). Una 'riapparso' allo stesso prezzo non cambia il margine (se
# il prezzo cambia, upsert_listing scrive anche 'prezzo'); un prezzo tornato com'era nemmeno. Senza storico prima
# della valutazione: vero (prudente). LIST_SQL NON filtra (il ricalcolo sceglie da LIST_SQL le auto da rivalutare e
# senza_invariate non salta mai un'auto con un 'prezzo' dopo la valutazione): l'auto esce dal sito alla regola
# "valutata" come prezzo_cambiato_da_rivalutare finché il ricalcolo non la rivaluta col prezzo nuovo.
PREZZO_DOPO_VALUTAZIONE_SQL = """(SELECT CASE WHEN w.acq IS NOT NULL THEN l.price_eur IS DISTINCT FROM w.acq ELSE
            COALESCE(EXISTS (SELECT 1 FROM price_events pe WHERE pe.listing_id=l.id
                         AND pe.event='prezzo' AND pe.at > w.at)
            AND l.price_eur IS DISTINCT FROM (SELECT pe.price_eur FROM price_events pe WHERE pe.listing_id=l.id
                         AND pe.event IN ('apparso','prezzo','riapparso','scomparso') AND pe.at <= w.at
                         AND pe.price_eur IS NOT NULL ORDER BY pe.at DESC, pe.id DESC LIMIT 1), false) END
        FROM (SELECT COALESCE(x.at, v.created_at) AS at, x.acq FROM (SELECT 1) d
              LEFT JOIN LATERAL (SELECT vp.computed_at AS at,
                       CASE WHEN (vp.riassunto->>'acquisto') ~ '^[0-9]+([.][0-9]+)?$'
                            THEN (vp.riassunto->>'acquisto')::numeric END AS acq
                     FROM valutazioni_policy vp WHERE vp.listing_id=l.id ORDER BY vp.computed_at DESC LIMIT 1) x ON true) w)"""


LIST_SQL = """
SELECT l.id, l.source, l.url, l.title, l.make, l.model, l.version_raw, l.year, l.mileage_km, l.fuel, l.gearbox,
       l.power_kw, l.city, l.province, l.price_eur, l.damage_class, l.stage_reason, l.first_seen_at, l.deep_at,
       v.private_median, v.resale_median_private, v.resale_median, v.parts_cost_low, v.parts_cost_high,
       v.n_comparables, v.confidence, v.engine_version,
       (SELECT riassunto FROM valutazioni_policy vp WHERE vp.listing_id=l.id ORDER BY vp.computed_at DESC LIMIT 1) AS pv,
       EXISTS (SELECT 1 FROM top_auto ta WHERE ta.listing_id=l.id) AS top,
       (SELECT count(*) FROM listing_opens o WHERE o.listing_id=l.id) AS opens,
       EXISTS (SELECT 1 FROM listing_opens o WHERE o.listing_id=l.id AND o.dealer_id=%(me)s) AS opened_by_me,
       (SELECT count(*) FROM listing_photos p WHERE p.listing_id=l.id) AS n_photos,
       """ + PREZZO_DOPO_VALUTAZIONE_SQL + """ AS prezzo_dopo_valutazione
FROM listings l
JOIN LATERAL (SELECT * FROM valuations WHERE listing_id=l.id ORDER BY created_at DESC LIMIT 1) v ON true
WHERE l.stage='approfondito' AND l.status='attivo'
  AND """ + motivo_stadio_sql("l.stage_reason") + """ IN ('opportunita','affidabile','da_verificare','incidentata')
  AND GREATEST(l.last_checked_at, l.last_seen_at) > now() - interval '""" + str(int(os.environ.get("FRESCHEZZA_ORE", "120"))) + """ hours'
"""
# 9/12 (P6/P8): default di riserva 120 ore come il valore in uso sul sito (FRESCHEZZA_ORE=120 su Render): il cron, che
# non ha la variabile, usava 48 e contava un elenco diverso da quello del sito. FRESCHEZZA_ORE=48 torna a prima.

# 9/12 (imbuto T1/A1, contatore "passo_0" del SITO_FUNNEL): le auto che LIST_SQL lascia fuori SOLO per la freschezza
# (stesse condizioni, ma non ricontrollate da più di FRESCHEZZA_ORE ore e da meno di %(giorni)s giorni). Prima
# sparivano in silenzio; ora si contano e le buone (categoria del sito o top, col numero non escluso) passano in testa
# al rinfresco (tempo_reale.giro_rinfresca, prioritari): tornano sul sito SOLO se l'annuncio risulta vivo e poi passano
# tutte le regole come sempre. Colonne leggere, niente pv intero.
FUORI_FRESCHEZZA_SQL = """
SELECT l.id, l.telefono_ok, l.seller_type, upper(coalesce(l.province, '')) AS prov, l.price_eur,
       c.categoria, c.margine, EXISTS (SELECT 1 FROM top_auto ta WHERE ta.listing_id=l.id) AS top
FROM listings l
LEFT JOIN LATERAL (SELECT vp.categoria, vp.margine FROM valutazioni_policy vp WHERE vp.listing_id=l.id
                   ORDER BY vp.computed_at DESC LIMIT 1) c ON true
WHERE l.stage='approfondito' AND l.status='attivo'
  AND """ + motivo_stadio_sql("l.stage_reason") + """ IN ('opportunita','affidabile','da_verificare','incidentata')
  AND EXISTS (SELECT 1 FROM valuations v WHERE v.listing_id=l.id)
  AND GREATEST(l.last_checked_at, l.last_seen_at) <= now() - interval '""" + str(int(os.environ.get("FRESCHEZZA_ORE", "120"))) + """ hours'
  AND GREATEST(l.last_checked_at, l.last_seen_at) > now() - %(giorni)s * interval '1 day'
"""


def prioritari_rinfresco(righe: list[dict], categorie, zona) -> tuple[list[int], dict]:
    """9/12 (imbuto T1): dalle righe di FUORI_FRESCHEZZA_SQL, gli id da mettere in testa al rinfresco e i conteggi del
    passo_0. Prioritarie = buone (categoria del sito o top), della zona del sito, col numero non escluso
    (telefono_ok non False); prima i privati col numero e margine sopra la soglia, poi per margine. Solo ordine e
    conteggi: nessuna regola del sito cambia."""
    cat = set(categorie or ())
    conti = {"fuori_freschezza": len(righe), "fuori_freschezza_buone": 0, "fuori_freschezza_prioritarie": 0,
             "fuori_freschezza_privati_sopra_soglia": 0}
    scelte = []
    for r in righe:
        buona = (r.get("categoria") in cat) or bool(r.get("top"))
        if not buona:
            continue
        conti["fuori_freschezza_buone"] += 1
        if r.get("telefono_ok") is False or (zona and r.get("prov") not in zona):
            continue
        p, m = int(r.get("price_eur") or 0), float(r.get("margine") or 0)
        sopra = bool(p and m >= soglia(p))
        privato_ok = r.get("seller_type") == "privato" and r.get("telefono_ok") is True and sopra
        conti["fuori_freschezza_prioritarie"] += 1
        conti["fuori_freschezza_privati_sopra_soglia"] += 1 if privato_ok else 0
        scelte.append(((0 if privato_ok else 1 if sopra else 2, -m), int(r["id"])))
    scelte.sort(key=lambda x: x[0])
    return [i for _k, i in scelte], conti

# Sezione "Sotto 1.000 €": tutte le auto di privati dal 2010 sotto i 1.000 €, senza soglia di guadagno
# (mercato dalla valutazione se c'è, altrimenti dalla stima del modello dei prezzi).
ECO_MAX = int(os.environ.get("ECONOMICHE_MAX", "1000"))
ECO_ANNO = int(os.environ.get("ECONOMICHE_ANNO", "2010"))
ECO_SQL = """
SELECT l.id, l.source, l.url, l.title, l.make, l.model, l.version_raw, l.year, l.mileage_km, l.fuel, l.gearbox,
       l.power_kw, l.city, l.province, l.price_eur, l.damage_class, l.stage_reason, l.first_seen_at,
       l.first_seen_at AS deep_at, l.model_p50,
       v.private_median, v.resale_median_private, v.resale_median, v.parts_cost_low, v.parts_cost_high,
       v.n_comparables, v.confidence,
       (SELECT riassunto FROM valutazioni_policy vp WHERE vp.listing_id=l.id ORDER BY vp.computed_at DESC LIMIT 1) AS pv,
       EXISTS (SELECT 1 FROM top_auto ta WHERE ta.listing_id=l.id) AS top,
       (SELECT count(*) FROM listing_opens o WHERE o.listing_id=l.id) AS opens,
       EXISTS (SELECT 1 FROM listing_opens o WHERE o.listing_id=l.id AND o.dealer_id=%(me)s) AS opened_by_me,
       (SELECT count(*) FROM listing_photos p WHERE p.listing_id=l.id) AS n_photos,
       """ + PREZZO_DOPO_VALUTAZIONE_SQL + """ AS prezzo_dopo_valutazione
FROM listings l
LEFT JOIN LATERAL (SELECT * FROM valuations WHERE listing_id=l.id ORDER BY created_at DESC LIMIT 1) v ON true
WHERE l.status='attivo' AND l.price_eur BETWEEN 300 AND %(eco_max)s AND l.year >= %(eco_anno)s
  AND COALESCE(l.seller_type, 'privato') <> 'commerciante'
  AND l.province = ANY(%(eco_prov)s)
  AND l.last_seen_at > now() - interval '5 days'
  AND """ + motivo_stadio_sql("l.stage_reason") + """ NOT IN ('doppione', 'truffa', 'dati_incoerenti', 'prezzo_finto')
"""


def eco_params(me: int) -> dict:
    from ..zone import PROVINCE_200KM, tutte
    # 28/11 (raggio 200 km, decisione del cliente): anche le province entro 200 km da Milano
    prov = list(tutte()) + ["MN", "SO"]
    return {"me": me, "eco_max": ECO_MAX, "eco_anno": ECO_ANNO, "eco_prov": prov + [p for p in PROVINCE_200KM if p not in prov]}


def item_eco(r: dict) -> dict | None:
    """Scheda per la sezione "Sotto 1.000 €": anche senza stima dei pezzi (si guarda dal vivo)."""
    price = r.get("price_eur")
    if not price:
        return None
    mercato = r.get("private_median") or r.get("resale_median_private") or r.get("resale_median") or r.get("model_p50")
    try:
        mercato = int(round(float(mercato))) if mercato else 0
    except (TypeError, ValueError):
        mercato = 0
    if mercato > price * 12:            # stima assurda (es. modello sbagliato): meglio non mostrarla
        mercato = 0
    pv = _pv(r)
    if pv and pv.get("M"):
        # 19/11 (cliente: "Mercato gonfiato"): come item(), il Mercato mostrato è quello della valutazione (valore
        # prudente di valore_base), non la mediana vecchia della tabella valuations
        mercato = int(round(float(pv["M"])))
    # margini prudenti: il mercato di un'auto economica non si gonfia oltre prezzo × 1,4 + 500 €
    if mercato:
        mercato = min(mercato, int(round(price * float(os.environ.get("ECO_CAP_X", "1.4"))
                                         + int(os.environ.get("ECO_CAP_PIU", "500")), -1)))
    lo, hi = r.get("parts_cost_low"), r.get("parts_cost_high")
    n_ph = int(r.get("n_photos") or 0)
    return {
        "id": r["id"], "marca": make_name(r.get("make")) or "Altro", "modello": model_name(r.get("model")) or None,
        "nome": nome(r),
        "anno": r.get("year"), "km": r.get("mileage_km"),
        "carb": FUEL_NAMES.get(r.get("fuel") or "", r.get("fuel")), "cambio": r.get("gearbox"),
        "zona": zona(r), "area": area(r), "geo": _geo(r),
        "fonte": SOURCE_NAMES.get(r.get("source"), r.get("source")),
        "prezzo": int(price), "mercato": mercato,
        "rip_lo": int(lo if lo is not None else (hi or 0)), "rip_hi": int(hi or 0),
        "danno": r.get("damage_class") or "sconosciuto",
        "verificare": True, "incidentata": False, "economica": True, "pv": pv,
        "prezzo_dopo_valutazione": bool(r.get("prezzo_dopo_valutazione")),   # 17/11: esce alla regola "valutata"
        "confronti": r.get("n_comparables"),
        "foto": foto.url_for(r["id"], 0) if n_ph else None,
        "n_foto": min(n_ph, foto.MAX_PER_AUTO),
        "nuova": r.get("first_seen_at"),
        "aperta": bool(r.get("opened_by_me")),
    }


DETAIL_EXTRA_SQL = """
SELECT l.description, l.seller_type, v.parts_detail, v.checks, v.motivation,
       (SELECT dati FROM valutazioni_policy vp WHERE vp.listing_id=l.id ORDER BY vp.computed_at DESC LIMIT 1) AS pv_dati
FROM listings l
LEFT JOIN LATERAL (SELECT * FROM valuations WHERE listing_id=l.id ORDER BY created_at DESC LIMIT 1) v ON true
WHERE l.id=%s
"""

MAKE_NAMES = {"bmw": "BMW", "mg": "MG", "ds": "DS", "alfa-romeo": "Alfa Romeo", "land-rover": "Land Rover",
              "mercedes": "Mercedes", "mercedes-benz": "Mercedes-Benz", "volkswagen": "Volkswagen", "citroen": "Citroën", "skoda": "Škoda",
              "mini": "MINI", "seat": "SEAT", "cupra": "Cupra", "byd": "BYD", "kia": "Kia"}
SOURCE_NAMES = {"subito": "Subito", "facebook": "Facebook Marketplace", "autoscout24": "AutoScout24"}
FUEL_NAMES = {"gpl": "GPL", "ibrida": "ibrida", "elettrica": "elettrica", "metano": "metano",
              "diesel": "diesel", "benzina": "benzina"}

# cellulari italiani (3xx xxx xxxx) e fissi solo se preceduti da "tel", "cell", "chiamare"...
_SEP = r"[\s.\-/]?"
RE_MOBILE = re.compile(r"(?<![\w.,])(?:\+|00)?(?:39[\s.\-]?)?(3\d{2}" + _SEP + r"(?:\d{3}" + _SEP + r"\d{3,4}|\d{4}" + _SEP
                       + r"\d{3}|\d{3}" + _SEP + r"\d{2}" + _SEP + r"\d{2}|\d{2}" + _SEP + r"\d{2}" + _SEP + r"\d{2,3}))(?![\d.,]*\d)")
RE_LANDLINE = re.compile(r"(?i)(?:tel(?:efono|efonare)?|cell(?:ulare)?|chiama(?:re|temi)?|numero|whats\s?app|wa)\W{0,6}"
                         r"((?:\+39[\s.\-]?)?0\d{1,3}[\s.\-/]?\d{5,8})(?!\d)")


def make_name(make: str | None) -> str:
    if not make:
        return ""
    return MAKE_NAMES.get(make, make.replace("-", " ").title())


def model_name(model: str | None) -> str:
    if not model:
        return ""
    if re.fullmatch(r"[a-z]{1,3}-\d{1,3}", model):      # mx-5, cx-30, c-3
        return model.upper()
    words = model.replace("-", " ").split()
    out = []
    for w in words:
        if re.fullmatch(r"[a-z]{1,3}\d*|\d+[a-z]*|[a-z]+\d+[a-z]*", w) and len(w) <= 4:
            out.append(w.upper())            # x1, cx, 3008, gti
        else:
            out.append(w.capitalize())
    return " ".join(out)


def version_short(v: str | None, model: str | None) -> str:
    if not v or re.fullmatch(r"(?i)\s*altr[oa] (allestimento|versione)\s*", v):
        return ""
    v = re.sub(r"\s+", " ", v).strip()
    if model:
        # toglie il modello ripetuto all'inizio della versione ("MX-5 Roadster" con modello "mx-5")
        key = re.sub(r"[^a-z0-9]", "", model.lower())
        i, acc = 0, ""
        while i < len(v) and len(acc) < len(key):
            if v[i].isalnum():
                acc += v[i].lower()
            i += 1
        if key and acc == key and (i == len(v) or not v[i].isalnum()):
            v = v[i:].strip(" -")
    return v[:28].rsplit(" ", 1)[0] if len(v) > 28 else v


def nome(r: dict) -> str:
    bits = [make_name(r.get("make")), model_name(r.get("model")), version_short(r.get("version_raw"), r.get("model"))]
    n = " ".join(b for b in bits if b).strip()
    return n or hide_phones(r.get("title") or "Auto")[:60]      # 12/11: titolo senza telefono


def find_phone(text: str | None) -> str | None:
    if not text:
        return None
    m = RE_MOBILE.search(text)
    if m:
        return "+39" + re.sub(r"\D", "", m.group(1))
    m = RE_LANDLINE.search(text)
    if m:
        digits = re.sub(r"\D", "", m.group(1))
        digits = digits[2:] if digits.startswith("39") and len(digits) > 10 else digits
        return "+39" + digits
    return None


def hide_phones(text: str) -> str:
    text = RE_MOBILE.sub("[numero col bottone]", text)
    return RE_LANDLINE.sub(lambda m: m.group(0).replace(m.group(1), "[numero col bottone]"), text)


def clean_desc(text: str | None, limit: int = 700) -> str:
    if not text:
        return ""
    t = re.sub(r"[ \t]+", " ", hide_phones(text)).strip()
    t = re.sub(r"\n{3,}", "\n\n", t)
    t = re.sub(r"\S+@\S+\.\w+", "[email nascosta]", t)
    if len(t) > limit:
        t = t[:limit].rsplit(" ", 1)[0] + "…"
    return t


def zona(r: dict) -> str:
    city, prov = r.get("city"), r.get("province")
    if city and prov:
        return f"{city} ({prov})"
    return city or prov or "Lombardia"


def _geo(r: dict):
    """[lat, lon] dell'auto per la distanza "a X km da te" (27/11 sera): coordinate dell'annuncio se la fonte le dà,
    altrimenti il comune (tabella di geo.COMUNI), altrimenti il capoluogo di provincia. Vedi geo.coords_auto."""
    from ..geo import coords_auto
    c, _ = coords_auto(r)
    return [c[0], c[1]] if c else None


def area(r: dict) -> str:
    """Zona di lavoro: "ravenna", "torino" (9/11) oppure "milano" (Milano e dintorni)."""
    from ..zone import MILANO, PROVINCE_200KM, RAVENNA, ROMA_SITO, ROMA_ZONA
    from .sito_regole import TORINO
    pv = (r.get("province") or "").upper()
    if pv in RAVENNA:
        return "ravenna"
    if pv in TORINO:
        return "torino"
    if pv in ROMA_ZONA or pv in ROMA_SITO:
        return "roma"
    # 28/11: anche le province entro 200 km da Milano (Verona, Savona, Modena...) sono "Milano e dintorni" nel filtro zona
    return "milano" if (not pv or pv in MILANO or pv in ("MN", "SO") or pv in PROVINCE_200KM) else "italia"


def visible(r: dict, max_opens: int) -> bool:
    return bool(r["opened_by_me"]) or (r["opens"] or 0) < max_opens


def _scheda_da_pv_on() -> bool:
    return os.environ.get("VB_SCHEDA_DA_PV", "1") != "0"


def motivo_senza_scheda(r: dict) -> str | None:
    """9/12 (imbuto T1/A3, contatore "passo_0" del SITO_FUNNEL): perché item(r) non fa la scheda. None = la fa.
    'senza_mercato' (vecchia riga valuations senza mediana E nessuna valutazione nuova pv.M), 'senza_prezzo',
    'danni_senza_stima' (auto con danni senza stima dei pezzi: zona grigia G3, resta fuori come prima)."""
    mercato = r.get("private_median") or r.get("resale_median_private") or r.get("resale_median")
    if not mercato and _scheda_da_pv_on():
        mercato = (_pv(r) or {}).get("M")
    if not r.get("price_eur"):
        return "senza_prezzo"
    if not mercato:
        return "senza_mercato"
    damaged = (r.get("damage_class") or "sconosciuto") not in ("nessuno", "sconosciuto")
    if r.get("parts_cost_high") is None and damaged:
        return "danni_senza_stima"
    return None


def item(r: dict) -> dict | None:
    mercato = r.get("private_median") or r.get("resale_median_private") or r.get("resale_median")
    price = r.get("price_eur")
    if not mercato and price and _scheda_da_pv_on():
        # 9/12 (imbuto T1/A3): la vecchia riga valuations senza mediana non scarta più un'auto con la valutazione nuova
        # (pv.M): la scheda usa già pv.M come mercato (sotto) e le regole del sito leggono solo pv. Senza pv.M = come
        # prima (nessuna scheda). Interruttore: VB_SCHEDA_DA_PV=0 = come prima.
        mercato = (_pv(r) or {}).get("M")
    if not mercato or not price:
        return None
    damaged = (r.get("damage_class") or "sconosciuto") not in ("nessuno", "sconosciuto")
    lo, hi = r.get("parts_cost_low"), r.get("parts_cost_high")
    if hi is None:
        if damaged:
            return None                       # danni senza stima dei pezzi: non si propone
        lo = hi = 0
    lo = int(lo if lo is not None else hi)
    n_ph = int(r.get("n_photos") or 0)
    grezzo = int(round(float(mercato)))
    ev = r.get("engine_version") or ""
    audit = "+manuale-v5-" in ev   # controllate a mano in una revisione (a1, a2, fb1, inc3...): rivendita già prudente
    pv = _pv(r)
    if pv and pv.get("M"):
        # 4/11: con la valutazione pv2 il mercato è quello della policy (niente "mercato realistico" in più: la prudenza
        # sta già nella rivendita R e nelle regole del sito)
        mercato = pv["M"]
    elif not audit:
        # stima automatica: si mostra prudente (anche quando sembra troppo bella: il mercato viene limitato)
        mercato = mercato_realistico(float(mercato), int(price), r.get("n_comparables"))
    return {
        "pv": pv,
        "top": bool(r.get("top")),
        "mercato_grezzo": grezzo,
        "mercato_base": grezzo,
        "soglia_libera": "-a2" in ev,
        "soglia_min": MIN_MOSTRATO,
        "id": r["id"],
        "marca": make_name(r.get("make")) or "Altro",
        "modello": model_name(r.get("model")) or None,
        "nome": nome(r),
        "anno": r.get("year"), "km": r.get("mileage_km"),
        "carb": FUEL_NAMES.get(r.get("fuel") or "", r.get("fuel")),
        "cambio": r.get("gearbox"),
        "zona": zona(r),
        "area": area(r),
        "geo": _geo(r),
        "fonte": SOURCE_NAMES.get(r.get("source"), r.get("source")),
        "prezzo": int(price),
        "mercato": int(round(float(mercato))),
        "rip_lo": lo, "rip_hi": int(hi),
        "danno": r.get("damage_class") or "sconosciuto",
        "verificare": motivo_stadio(r.get("stage_reason")) == "da_verificare",
        "incidentata": motivo_stadio(r.get("stage_reason")) == "incidentata",
        # 17/11 (giudice): prezzo cambiato dopo la valutazione → esce alla regola "valutata" (sito_regole.r_valutata)
        "prezzo_dopo_valutazione": bool(r.get("prezzo_dopo_valutazione")),
        "confronti": r.get("n_comparables"),
        "foto": foto.url_for(r["id"], 0) if n_ph else None,
        "n_foto": min(n_ph, foto.MAX_PER_AUTO),
        "nuova": r.get("deep_at"),
        "visto_dal": r.get("first_seen_at"),           # 4/11 sera: da quando l'annuncio è online (prima volta visto)
        "aperta": bool(r.get("opened_by_me")),
    }


def _j(v):
    return json.loads(v) if isinstance(v, str) else v


def _pv(r: dict) -> dict | None:
    if POLICY_SITO != "pv2" or not r.get("pv"):
        return None
    pv = dict(_j(r["pv"]))
    pv["etichetta"] = CATEGORIE.get(pv.get("categoria"), pv.get("categoria"))
    # 4/11: tolta l'etichetta "Tra le migliori · margine sotto soglia piena": sul sito vanno solo auto col margine minimo
    return pv


def parts_items(parts) -> list[dict]:
    parts = _j(parts) or {}
    out = []
    for p in parts.get("lines") or []:
        label = p.get("label") or p.get("part")
        hi = p.get("high")
        if not label or hi is None:
            continue
        label = str(label).replace("_", " ").strip()
        offer = ((p.get("offers") or [{}])[0] or {}).get("url")
        out.append({"pezzo": label[:1].upper() + label[1:], "da": int(p.get("low") if p.get("low") is not None else hi),
                    "a": int(hi), "link": offer if offer and str(offer).startswith("http") else None})
    return out


CHECK_SKIP = re.compile(r"(?i)margine|soglia|iva|riserva")


def detail(base: dict, extra: dict) -> dict:
    d = dict(base)
    d["descrizione"] = clean_desc(extra.get("description"))
    d["pezzi"] = parts_items(extra.get("parts_detail"))
    d["foto_tutte"] = [foto.url_for(base["id"], i) for i in range(base["n_foto"])]
    d["controlli"] = [c for c in (extra.get("checks") or []) if not CHECK_SKIP.search(c)][:6]
    d["privato"] = (extra.get("seller_type") or "privato") == "privato"
    d["tel"] = bool(find_phone(extra.get("description")))
    pv = _j(extra.get("pv_dati")) if POLICY_SITO == "pv2" else None
    if pv:
        d["valutazione"] = {k: pv.get(k) for k in (
            "policy", "categoria", "acquisto", "M", "L", "n", "livello", "campione", "riduzione", "riduzione_base", "fascia",
            "centrale_ridotto", "R", "R_da", "V", "perdita_storico_danno", "R_finale", "costi", "totale_costi", "riserva",
            "margine", "soglia", "mancanti", "ipotesi", "motivi", "confronti", "n_esclusi", "non_equivalenti", "venditori",
            "metodo", "modello", "M_confronti", "rivendita_commercianti", "giorni_vendita_commercianti",
            "n_dati_rivendita", "allestimento", "dispersione")}
        d["valutazione"]["etichetta"] = CATEGORIE.get(pv.get("categoria"))
        d["valutazione"]["esclusi_motivi"] = _conta_motivi(pv.get("esclusi") or [])
    # 12/11 (margini precisi): allestimento riconosciuto con il suo livello (dalla valutazione, o dal nome mostrato)
    d["allestimento"] = (pv or {}).get("allestimento") or allestimento_auto(base, {"description": extra.get("description")})
    stessi_numeri(d)
    return d


NUMERI_ELENCO = ("categoria", "M", "R", "R_finale", "totale_costi", "margine", "soglia", "n", "metodo")


def stessi_numeri(d: dict) -> dict:
    """4/11: la scheda mostra gli STESSI numeri dell'elenco (rivendita, costi, margine): quelli dell'auto del sito
    (base["pv"], già con il costo del difetto letto dall'AI) valgono sopra i dati completi dell'ultima valutazione."""
    pv = d.get("pv") if isinstance(d.get("pv"), dict) else None
    if not pv:
        return d
    val = d.get("valutazione")
    if isinstance(val, dict):
        for k in NUMERI_ELENCO:
            if pv.get(k) is not None:
                val[k] = pv[k]
        for k in ("difetto_costo", "difetto", "margine_calcolo"):
            if pv.get(k) is not None:
                val[k] = pv[k]
    return d


def _conta_motivi(esclusi: list[dict]) -> dict:
    out: dict = {}
    for e in esclusi:
        out[e.get("motivo")] = out.get(e.get("motivo"), 0) + 1
    return out


# 21/10 (cliente): fuori dal sito le auto vendute SOLO con leasing o finanziamento (prezzo vincolato, subentro, rate)
FIN_SOLO_RE = (r"((solo|esclusivamente|unicamente|vincolat\w*|valid\w*|previo|subordinat\w*|obbligatori\w*|necessari\w*)"
               r"\s+(solo\s+)?(con\s+|a\s+|al\s+|il\s+|un\s+|tramite\s+|in\s+)?(finanziament|leasing|noleggio|rate))"
               r"|(prezzo\s+(valido\s+)?(con|in|tramite)\s+(finanziament|leasing))"
               r"|(subentro|cessione)\s+(del\s+|di\s+)?(contratto\s+)?(leasing|noleggio|finanziament)"
               r"|leasing\s+in\s+corso|maxi\s*rata|rata\s+finale|riscatto\s+finale|canone\s+mensile"
               r"|(prezzo|importo)\s+finanziat|finanziamento\s+obbligatorio|non\s+si\s+vende\s+(in\s+)?contanti")
