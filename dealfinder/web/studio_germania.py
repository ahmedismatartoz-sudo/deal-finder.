"""Skovo Studio: motore di ricerca auto in Germania (AutoScout24, cy=D) con il conto dell'import in Italia.

Per ogni annuncio tedesco: prezzo in Germania + costi di import (trasporto, pratiche di nazionalizzazione, IPT dai kW)
confrontato con il prezzo giusto in Italia (il mercato raccolto da Skovo, assistente.prezzo_mercato).
Guadagno = prezzo giusto in Italia − prezzo in Germania − costi di import. Valori indicativi: l'assistente lo dice.

Costi predefiniti (cambiabili per salone in studio_impostazioni.germania):
  trasporto 900 €, nazionalizzazione (collaudo/omologazione, targhe, agenzia) 750 €, IPT secondo i kW
  (maggiorazione provinciale in germania.maggiorazione_ipt, predefinita quella tipica di gestionale_pratica).
IVA: se l'annuncio è di un commerciante con IVA esposta ("MwSt. ausweisbar"), un salone italiano compra senza IVA
tedesca (cessione intracomunitaria): lo segnaliamo, il conto resta sul prezzo pieno (prudente).
Il server legge AutoScout24 dal suo IP (come la raccolta di Skovo); nei test la lettura si sostituisce (leggi=...).

Regole fisse anche per la Germania: massimo 150.000 km, anno dal 2007, auto incidentate o con danni fuori, prezzi
simbolici fuori, prezzo sotto il 55% del prezzo giusto in Italia fuori (troppo bello: dati sbagliati o truffa).
"""
from __future__ import annotations

import logging
import os
import re
import time
import unicodedata

log = logging.getLogger("studio")

COSTI_PREDEFINITI = {"trasporto": 900, "nazionalizzazione": 750}
CACHE_ORE = 6                    # una stessa pagina di ricerca si rilegge al massimo ogni 6 ore (solo lettura vera)
CACHE_MAX = 500
TENUTA_GIORNI = 7                # le auto tedesche salvate per il dettaglio si tengono una settimana
PAGINE_MAX = 3
STIMA_S = 25.0                    # secondi al massimo per i prezzi in Italia di una ricerca
KM_MAX = 150000                  # regola fissa di Skovo
ANNO_MIN = 2007                  # regola fissa di Skovo
PREZZO_VERO_MIN = 500            # sotto: prezzo simbolico o "su richiesta"
TROPPO_BELLO = 0.55              # prezzo sotto il 55% del prezzo giusto in Italia: dati sbagliati o truffa
KW_PRUDENTE = 110                # potenza sconosciuta: IPT stimata su 110 kW (il conto resta prudente)
AVVISI_PER_GIRO = 5              # avvisi nuovi al massimo per caccia e per giro
CACCE_MAX = 20
CARBURANTI = {"benzina": "B", "diesel": "D", "gpl": "L", "metano": "C", "elettrica": "E", "ibrida": "2"}
CAMBI = {"manuale": "M", "automatico": "A"}
SINONIMI_MARCA = {"mercedes": "mercedes-benz", "mercedes benz": "mercedes-benz", "mb": "mercedes-benz",
                  "vw": "volkswagen", "land rover": "land-rover", "landrover": "land-rover", "range rover": "land-rover",
                  "alfa": "alfa-romeo", "alfa romeo": "alfa-romeo", "alfaromeo": "alfa-romeo",
                  "aston martin": "aston-martin", "rolls royce": "rolls-royce", "ds": "ds-automobiles",
                  "chevy": "chevrolet", "lambo": "lamborghini"}
_RE_SERIE_BMW = re.compile(r"^(?:serie|series|reihe)\s*-?\s*([1-8])$|^([1-8])\s*-?\s*(?:er|series|serie|reihe)$")
_RE_CLASSE_MB = re.compile(r"^(?:classe|class|klasse)\s*-?\s*([abcegsv])$|^([abcegsv])\s*-?\s*(?:klasse|class|classe)$")


# ------------------------------------------------------------------ testo, numeri, slug
def _senza_accenti(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def _n(v) -> int | None:
    """Numero intero da un valore scritto a mano o dall'assistente: 90000, "90.000", "90.000 km", "1.500 €", "2000.0"."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return int(v)
    s = str(v).strip()
    if re.fullmatch(r"-?\d+\.\d{1,2}", s):            # 2000.0 / 2000.50
        return int(float(s))
    s = s.split(",")[0]
    neg = s.lstrip().startswith("-")
    cifre = re.sub(r"\D", "", s)
    if not cifre:
        return None
    return -int(cifre) if neg else int(cifre)


def _slug_testo(s) -> str:
    """Slug semplice (senza sinonimi): per modelli e testi."""
    return re.sub(r"[^a-z0-9]+", "-", _senza_accenti(str(s or "")).lower()).strip("-")


def slug(s: str | None) -> str:
    """Slug della MARCA come lo usa AutoScout24 (sinonimi: Mercedes, VW, Alfa Romeo, Land Rover...)."""
    s = _senza_accenti(str(s or "")).strip().lower()
    s = re.sub(r"\s+", " ", s.replace("-", " ")).strip()
    s = SINONIMI_MARCA.get(s, s)
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def _modello_norm(modello: str | None) -> str:
    return re.sub(r"\s+", " ", _senza_accenti(str(modello or "")).strip().lower().replace("-", " "))


def slug_modello(marca: str | None, modello: str | None) -> str:
    """Slug del modello per l'indirizzo: sinonimi delle serie BMW ("3er", "Serie 3") e delle classi Mercedes."""
    m = _modello_norm(modello)
    x = _RE_SERIE_BMW.match(m)
    if x and slug(marca) == "bmw":
        return f"serie-{x.group(1) or x.group(2)}"
    x = _RE_CLASSE_MB.match(m)
    if x and slug(marca) == "mercedes-benz":
        return f"classe-{x.group(1) or x.group(2)}"
    return _slug_testo(m)


def famiglia(marca: str | None, modello: str | None):
    """Funzione testo -> bool: l'annuncio è del modello cercato? ("Serie 3" accetta 320d, 318i, M340i;
    "Classe C" accetta C 220 d, C200, C-Klasse, ma non CLA o GLC)."""
    m = _modello_norm(modello)
    if not m:
        return lambda testo: True
    x = _RE_SERIE_BMW.match(m)
    if x and slug(marca) == "bmw":
        n = x.group(1) or x.group(2)
        rx = re.compile(rf"(?<![a-z0-9])(?:serie\s*{n}|{n}\s*er|{n}er|m?{n}\d\d[a-z]*|m{n})(?![0-9])", re.I)
        return lambda testo: bool(rx.search(_senza_accenti(str(testo or "")).lower()))
    x = _RE_CLASSE_MB.match(m)
    if x and slug(marca) == "mercedes-benz":
        c = x.group(1) or x.group(2)
        rx = re.compile(rf"(?<![a-z0-9])(?:classe\s*{c}|{c}\s*-?\s*klasse|{c}\s*-?\s*class|{c}\s*-?\s*\d{{2,3}}[a-z]*)(?![a-z])", re.I)
        return lambda testo: bool(rx.search(_senza_accenti(str(testo or "")).lower().replace("-", " ")))
    cerca_ = _slug_testo(m).replace("-", "")
    return lambda testo: cerca_ in _slug_testo(testo).replace("-", "")


def carburante(s) -> str | None:
    """Carburante in italiano dal testo dell'annuncio (tedesco, italiano o inglese)."""
    t = _senza_accenti(str(s or "")).lower()
    if not t:
        return None
    if re.search(r"hybrid|ibrid", t) or (re.search(r"elektr|elettric|electric", t) and re.search(r"benzin|diesel|petrol", t)):
        return "ibrida"
    if re.search(r"elektr|elettric|electric|^e$", t):
        return "elettrica"
    if re.search(r"diesel|gasolio|^d$", t):
        return "diesel"
    if re.search(r"lpg|gpl|autogas|flussiggas", t):
        return "gpl"
    if re.search(r"cng|metano|erdgas|^c$", t):
        return "metano"
    if re.search(r"benzin|petrol|gasoline|super|^b$", t):
        return "benzina"
    return None


def cambio(s) -> str | None:
    t = _senza_accenti(str(s or "")).lower()
    if not t:
        return None
    if re.search(r"auto|dsg|tiptronic|steptronic|^a$", t):
        return "automatico"
    return "manuale"


def _detti_bene(a: dict) -> dict:
    """Carburante e cambio come li capisce la ricerca ("gasolio", "ibrido", "automatica"): prima quelli detti in un altro
    modo sparivano e arrivavano (o si avvisavano) auto con un'altra alimentazione o un altro cambio."""
    a = dict(a)
    if a.get("carburante") and str(a["carburante"]).strip().lower() not in CARBURANTI:
        a["carburante"] = carburante(a["carburante"]) or a["carburante"]
    c = str(a.get("cambio") or "").strip().lower()
    if c and c not in CAMBI and re.search(r"auto|dsg|tiptronic|steptronic|manual", c):
        a["cambio"] = cambio(re.sub(r"^cambio\s+", "", c))
    return a


# ------------------------------------------------------------------ indirizzo di ricerca
def url_ricerca(a: dict, pagina: int = 1, con_modello: bool = True) -> str:
    from ..collectors.autoscout import BASE
    percorso = "/lst/" + slug(a.get("marca"))
    if con_modello and a.get("modello"):
        percorso += "/" + slug_modello(a.get("marca"), a.get("modello"))
    q = ["atype=C", "cy=D", "ustate=N%2CU", "damaged_listing=exclude", "sort=price", "desc=0", f"page={pagina}"]
    vend = str(a.get("venditori") or "").upper()
    if vend in ("P", "D"):
        q.append(f"custtype={vend}")
    anno_min = max(ANNO_MIN, _n(a.get("anno_min")) or ANNO_MIN)           # mai prima del 2007
    q.append(f"fregfrom={anno_min}")
    if _n(a.get("anno_max")):
        q.append(f"fregto={_n(a.get('anno_max'))}")
    km = _n(a.get("km_max"))
    q.append(f"kmto={min(KM_MAX, km) if km and km > 0 else KM_MAX}")      # mai oltre 150.000 km
    if _n(a.get("prezzo_min")):
        q.append(f"pricefrom={_n(a['prezzo_min'])}")
    if _n(a.get("prezzo_max")):
        q.append(f"priceto={_n(a['prezzo_max'])}")
    if CARBURANTI.get(str(a.get("carburante") or "").lower()):
        q.append(f"fuel={CARBURANTI[str(a['carburante']).lower()]}")
    if CAMBI.get(str(a.get("cambio") or "").lower()):
        q.append(f"gear={CAMBI[str(a['cambio']).lower()]}")
    return f"{BASE}{percorso}?{'&'.join(q)}"


# ------------------------------------------------------------------ lettura (con cache)
_CACHE: dict = {}


_LETTURA = {"ok": True}                 # l'ultima lettura vera è arrivata? (per dire «il sito non risponde», non «0 auto»)


def _leggi_autoscout(url: str) -> list[dict]:
    if os.environ.get("PYTEST_CURRENT_TEST") and not os.environ.get("STUDIO_RETE_NEI_TEST"):
        # sotto pytest mai rete vera (automazioni/giro_cacce/assistente chiamati senza leggi= finto): nessun annuncio.
        # In produzione PYTEST_CURRENT_TEST non c'è e la lettura resta quella di sempre.
        return []
    from ..collectors.autoscout import AutoScoutCollector
    c = AutoScoutCollector()
    c.min_delay_s, c.max_delay_s = 0.2, 0.5
    c.interattivo = True                      # 15/12: una prova sola, nessuna attesa (prima: minuti fermo se il sito non va)
    try:
        import httpx
        c.client.timeout = httpx.Timeout(float(os.environ.get("STUDIO_GERMANIA_TIMEOUT", "12")))
    except Exception:
        pass
    items, _tot, ok = c._page(url)
    _LETTURA["ok"] = bool(ok)
    return items if ok else []


def _leggi_con_cache(url: str) -> list[dict]:
    """Lettura vera con cache di CACHE_ORE: più ricerche e più cacce sulla stessa pagina = una lettura sola.
    Le pagine vuote (o non lette) non si tengono: si riprova al giro dopo."""
    adesso = time.time()
    v = _CACHE.get(url)
    if v and adesso - v[0] < CACHE_ORE * 3600:
        return v[1]
    items = _leggi_autoscout(url)
    if items:
        if len(_CACHE) >= CACHE_MAX:
            for k in sorted(_CACHE, key=lambda k: _CACHE[k][0])[:CACHE_MAX // 5]:
                _CACHE.pop(k, None)
        _CACHE[url] = (adesso, items)
    return items


# ------------------------------------------------------------------ lettura dell'annuncio
_RE_IVA_NO = re.compile(r"(?:mwst|ust|iva|vat)\.?\s*(?:nicht|non|not)\s*(?:ausweisbar|deducibil|espost|deductible|reclaimable)"
                        r"|nicht\s+ausweisbar|differenzbesteuert|§\s*25\s*a|25a\s*ustg|regime\s+del\s+margine|"
                        r"margin\s+scheme|iva\s+non\s+deducibile|vat\s+not\s+deductible|senza\s+iva\s+esposta", re.I)
_RE_IVA_SI = re.compile(r"(?:mwst|ust)\.?\s*ausweisbar|ausweisbare\s+mwst|iva\s+(?:deducibile|esposta)|"
                        r"vat\s+(?:deductible|reclaimable)|netto(?:preis)?|nettopreis|"
                        r"(?:zzgl|inkl|incl)\.?\w*\s*(?:\d{1,2}\s*%\s*)?(?:mwst|ust|iva|vat)", re.I)
_CHIAVI_IVA_BOOL = ("isVatDeductible", "vatDeductible", "isVatReclaimable", "vatReclaimable", "vatReportable",
                    "isVatReportable")
_CHIAVI_IVA_TESTO = ("vatLabel", "vat", "vatType", "taxLabel", "priceFormatted", "netPriceLabel")
_CHIAVI_NETTO = ("netPrice", "priceNet", "netPriceFormatted", "netPriceValue")


def _bool(v) -> bool | None:
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    if s in ("true", "1", "yes", "ja", "si", "sì"):
        return True
    if s in ("false", "0", "no", "nein"):
        return False
    return None


def iva(it: dict) -> dict:
    """IVA dell'annuncio dai campi veri: {"esposta": bool, "netto": int | None}.
    Prima i campi sì/no (price.isVatDeductible...), poi il prezzo netto, poi i testi del prezzo ("MwSt. ausweisbar",
    "IVA deducibile"; "nicht ausweisbar", "§25a", "differenzbesteuert" = no). Mai dalle chiavi del JSON."""
    if not isinstance(it, dict):
        return {"esposta": False, "netto": None}
    price = it.get("price") if isinstance(it.get("price"), dict) else {}
    trk = it.get("tracking") if isinstance(it.get("tracking"), dict) else {}
    netto = None
    for d in (price, it, trk):
        for k in _CHIAVI_NETTO:
            v = _n(d.get(k)) if not isinstance(d.get(k), dict) else None
            if v and v >= PREZZO_VERO_MIN:
                netto = v
                break
        if netto:
            break
    esito = None
    for d in (price, it, trk):
        for k in _CHIAVI_IVA_BOOL:
            if k in d and _bool(d[k]) is not None:
                esito = _bool(d[k])
                break
        if esito is not None:
            break
    testi = " ".join(str(d.get(k)) for d in (price, it, trk) for k in _CHIAVI_IVA_TESTO
                     if isinstance(d.get(k), (str, int, float)) and not isinstance(d.get(k), bool))
    if esito is None:
        if _RE_IVA_NO.search(testi):
            esito = False
        elif netto or _RE_IVA_SI.search(testi):
            esito = True
    elif esito and _RE_IVA_NO.search(testi):
        esito = False                                   # campi in contrasto: vale il "no" (prudente)
    return {"esposta": bool(esito), "netto": netto if esito else None}


def _iva_esposta(it: dict) -> bool:
    return iva(it)["esposta"]


def _kw(l, it: dict) -> int | None:
    """kW dell'annuncio; se c'è solo PS/CV, convertiti. Valori fuori scala: sconosciuti."""
    kw = l.power_kw
    if not kw:
        testi = [str((d or {}).get("data") or "") for d in (it.get("vehicleDetails") or []) if isinstance(d, dict)]
        veh = it.get("vehicle") if isinstance(it.get("vehicle"), dict) else {}
        testi += [str(veh.get("power") or ""), str(veh.get("powerInHp") or ""), str(veh.get("powerInKw") or "")]
        for t in testi:
            m = re.search(r"(\d{2,4})\s*kw", t, re.I)
            if m:
                kw = int(m.group(1))
                break
            m = re.search(r"(\d{2,4})\s*(?:ps|cv|hp)\b", t, re.I)
            if m:
                kw = int(round(int(m.group(1)) * 0.7355))
                break
        if not kw and _n(veh.get("powerInKw")):
            kw = _n(veh.get("powerInKw"))
    return kw if kw and 15 <= kw <= 1200 else None


_RE_DANNI = re.compile(r"(?<![a-z])(?:unfall\s*wagen|unfall\s*fahrzeug|unfall\s*schaden|unfallsch[aä]den|hagelschaden|motorschaden|"
                       r"getriebeschaden|wasserschaden|brandschaden|totalschaden|rahmenschaden|defekt\w*|"
                       r"nicht\s+fahrbereit|nicht\s+fahrtauglich|fahrzeug\s+mit\s+schaden|besch[aä]digt\w*|bastler\w*|"
                       r"incidentat\w*|sinistrat\w*|danneggiat\w*|motore\s+rott\w*|grandinat\w*|alluvionat\w*|"
                       r"accident\s+damaged|damaged|non\s+marciante)", re.I)
_RE_NEGATO = re.compile(r"(?:kein\w*|ohne|nicht|frei\s+von|nie|mai|non|senza|no|nessun\w*|never|not)\s*\W*\s*(?:\w+\s+){0,1}$", re.I)


def danneggiata(it: dict, l=None) -> bool:
    """Auto incidentata o con danni (campi sì/no dell'annuncio o parole nel titolo/versione/descrizione): fuori.
    Le frasi negate ("unfallfrei", "kein Unfallschaden", "mai incidentata") non contano."""
    if not isinstance(it, dict):
        return False
    veh = it.get("vehicle") if isinstance(it.get("vehicle"), dict) else {}
    for d in (it, veh):
        for k in ("isDamaged", "damaged", "hasDamage", "accidentDamaged", "isAccidentVehicle", "hadAccident",
                  "unrepairedDamage", "isRoadworthy"):
            b = _bool(d.get(k)) if k in d else None
            if b is None:
                continue
            if (k == "isRoadworthy" and b is False) or (k != "isRoadworthy" and b):
                return True
    testo = " ".join(str(x) for x in (it.get("title"), it.get("description"), veh.get("modelVersionInput"),
                                       getattr(l, "title", None), getattr(l, "description", None)) if x)
    for m in _RE_DANNI.finditer(testo):
        if _RE_NEGATO.search(testo[max(0, m.start() - 25):m.start()]):
            continue
        return True
    return False


def _prezzo_finto(p: int | None) -> bool:
    return not p or p < PREZZO_VERO_MIN or bool(re.fullmatch(r"(\d)\1{4,}|12345\d*|1234|99999\d*", str(p)))


def _venditore(l) -> str:
    return {"privato": "P", "commerciante": "D"}.get(l.seller_type or "", "")


# ------------------------------------------------------------------ conti
def costi_import(kw, imp: dict | None = None) -> dict:
    """Trasporto + nazionalizzazione + IPT (gestionale_pratica.ipt sui kW, con la maggiorazione del salone).
    kW sconosciuti: IPT stimata su KW_PRUDENTE kW e segnata come stima (mai 0: il guadagno sarebbe gonfiato)."""
    from . import gestionale_pratica as P
    imp = imp if isinstance(imp, dict) else {}
    c = dict(COSTI_PREDEFINITI)
    for k in COSTI_PREDEFINITI:
        v = _n(imp.get(k))
        if v is not None and 0 <= v <= 20000:
            c[k] = v
    magg = imp.get("maggiorazione_ipt")
    magg = _n(magg) if magg not in (None, "") else None
    k = _n(kw)
    stimata = not k or k <= 0
    i = P.ipt(KW_PRUDENTE if stimata else k, P.IPT_MAGGIORAZIONE_TIPICA if magg is None else magg)
    ipt = float(i.get("importo") or 0)
    tot = int(round(float(c["trasporto"]) + float(c["nazionalizzazione"]) + ipt))
    out = {"trasporto": int(c["trasporto"]), "nazionalizzazione": int(c["nazionalizzazione"]), "ipt": int(round(ipt)),
           "totale": tot}
    if stimata:
        out["ipt_stimata"] = True
    return out


def _valore_italia(conn, l, tenuti: dict | None = None) -> dict | None:
    from . import assistente
    try:
        a = {"marca": l.make, "modello": l.model, "anno": l.year, "km": l.mileage_km,
             "carburante": carburante(l.fuel), "cambio": cambio(l.gearbox)}
        pr = assistente.prezzo_mercato(conn, {"tenuti": tenuti} if tenuti is not None else {}, a)
    except Exception as e:
        conn.rollback()
        log.info("STUDIO germania: prezzo Italia non calcolato (%s)", str(e)[:120])
        return None
    if not isinstance(pr, dict) or not pr.get("ok") or not _n(pr.get("giusto")) or _n(pr.get("giusto")) <= 0:
        return None
    return pr


def _rispetta(l, it: dict, a: dict) -> str | None:
    """Motivo per cui l'annuncio è fuori (regole fisse e filtri chiesti), o None. I filtri dell'indirizzo si
    ricontrollano qui: se AutoScout24 li ignora, il risultato non cambia."""
    if _prezzo_finto(l.price_eur):
        return "prezzo"
    if l.mileage_km is None or l.mileage_km > min(KM_MAX, _n(a.get("km_max")) or KM_MAX) or l.mileage_km < 0:
        return "km"
    if not l.year or l.year < max(ANNO_MIN, _n(a.get("anno_min")) or ANNO_MIN):
        return "anno"
    if _n(a.get("anno_max")) and l.year > _n(a["anno_max"]):
        return "anno"
    if _n(a.get("prezzo_min")) and l.price_eur < _n(a["prezzo_min"]):
        return "prezzo"
    if _n(a.get("prezzo_max")) and l.price_eur > _n(a["prezzo_max"]):
        return "prezzo"
    voluto = str(a.get("carburante") or "").lower()
    if voluto in CARBURANTI and carburante(l.fuel) and carburante(l.fuel) != voluto:
        return "carburante"
    voluto = str(a.get("cambio") or "").lower()
    if voluto in CAMBI and l.gearbox and cambio(l.gearbox) != voluto:
        return "cambio"
    vend = str(a.get("venditori") or "").upper()
    if vend in ("P", "D") and _venditore(l) and _venditore(l) != vend:
        return "venditore"
    if danneggiata(it, l):
        return "danni"
    return None


def cerca(conn, did: int, a: dict, leggi=None) -> dict:
    """Cerca in Germania e fa il conto. a: marca, modello, anno_min/max, km_max, prezzo_min/max, carburante, cambio,
    venditori (P privati | D commercianti | entrambi), guadagno_min, limite."""
    if not a.get("marca"):
        return {"errore": "dimmi almeno la marca"}
    a = _detti_bene(a)
    from . import studio_dati as D
    for k in _NUMERICHE:                               # q7: 'anno_min: nuova' = Errore chiaro (400), non ignorato
        if a.get(k) not in (None, "") and _n(a.get(k)) is None:
            raise D.Errore(f"{k.replace('_', ' ')} non valido")
    leggi = leggi or _leggi_con_cache
    from ..collectors.autoscout import parse_item
    imp = D.impostazioni(conn, did).get("germania") or {}
    items, modello_nel_percorso = [], True
    _LETTURA["ok"] = True
    for pagina in range(1, PAGINE_MAX + 1):
        lotto = leggi(url_ricerca(a, pagina, con_modello=modello_nel_percorso)) or []
        if not lotto and not _LETTURA["ok"]:
            if not items:
                # 15/12: sito giù o che blocca = lo si dice (prima: minuti di attesa e poi «0 auto trovate»)
                raise D.Errore("AutoScout24 in Germania non risponde in questo momento: riprova tra qualche minuto")
            break
        if pagina == 1 and not lotto and a.get("modello"):
            modello_nel_percorso = False                 # il nome del modello non è lo "slug" di AutoScout24: filtro dopo
            lotto = leggi(url_ricerca(a, 1, con_modello=False)) or []
        items += lotto
        if len(lotto) < 20:
            break
    del_modello = famiglia(a.get("marca"), a.get("modello"))
    letti, visti, scartate = [], set(), {}
    for it in items:
        l = parse_item(it)
        if not l or l.source_id in visti:
            continue
        visti.add(l.source_id)
        letti.append((l, it, del_modello(f"{l.model or ''} {l.version_raw or ''}")))
    if a.get("modello"):
        giusti = [x for x in letti if x[2]]
        # modello nell'indirizzo: se AutoScout24 ha ignorato lo slug (arrivano anche altri modelli) si tengono solo
        # quelli del modello; se nessuno corrisponde al nostro riconoscimento, ci si fida della ricerca del sito
        if not modello_nel_percorso or giusti:
            scartate["modello"] = len(letti) - len(giusti)
            letti = giusti
    risultati = []
    for l, it, _ok in letti:
        motivo = _rispetta(l, it, a)
        if motivo:
            scartate[motivo] = scartate.get(motivo, 0) + 1
            continue
        risultati.append((l, it))
    valori: dict = {}
    parte = time.monotonic()
    tenuti: dict = {}                       # 26/12: mercato e modello statistico letti una volta per ricerca (prima: a ogni auto, 185 s)
    out = []
    for l, it in risultati:
        chiave = (str(l.make).lower(), str(l.model).lower(), l.year, (l.mileage_km or 0) // 20000, carburante(l.fuel))
        if chiave not in valori:                             # chi chiede aspetta: oltre STIMA_S si risponde con quelle già stimate
            valori[chiave] = _valore_italia(conn, l, tenuti) if time.monotonic() - parte < STIMA_S else None
        pr = valori[chiave]
        kw = _kw(l, it)
        costi = costi_import(kw, imp)
        commerciante = l.seller_type == "commerciante"
        iv = iva(it) if commerciante else {"esposta": False, "netto": None}
        x = {"id": l.source_id, "titolo": l.title, "marca": l.make, "modello": l.model, "versione": l.version_raw,
             "anno": l.year, "km": l.mileage_km, "carburante": carburante(l.fuel) or l.fuel, "cambio": l.gearbox,
             "kw": kw, "prezzo_germania": l.price_eur, "citta": l.city, "venditore": l.seller_type, "link": l.url,
             "foto": (l.photos or [None])[0], "iva_esposta": iv["esposta"],
             "costi_import": costi, "costo_totale": l.price_eur + costi["totale"]}
        if iv["netto"]:
            x["prezzo_netto"] = iv["netto"]
        if pr:
            giusto = _n(pr["giusto"])
            if l.price_eur < TROPPO_BELLO * giusto:          # troppo bello: dati sbagliati, versione diversa o truffa
                scartate["troppo_bello"] = scartate.get("troppo_bello", 0) + 1
                continue
            x["prezzo_italia"] = giusto
            x["guadagno"] = int(giusto - l.price_eur - costi["totale"])
            x["confronti_italia"] = pr.get("n") or pr.get("confronti")
        out.append(x)
    from . import studio_su_misura as SM                  # 12/12 su misura: prudenza e filtri di QUESTO salone
    out, tolte = SM.correggi_germania(conn, did, out)
    if tolte:
        scartate["scelte_del_salone"] = tolte
    gmin = _n(a.get("guadagno_min"))
    if gmin is not None:
        prima = len(out)
        out = [x for x in out if x.get("guadagno") is not None and x["guadagno"] >= gmin]
        if prima - len(out):
            scartate["guadagno"] = prima - len(out)
    out.sort(key=lambda x: (x.get("guadagno") is None, -(x.get("guadagno") or 0), x["prezzo_germania"], str(x["id"])))
    _salva(conn, did, out[:60])
    limite = max(1, min(_n(a.get("limite")) or 8, 30))
    return {"trovate": len(out), "auto": out[:limite], "letti_in_germania": len(items), "scartate": scartate,
            "nota": "Guadagno indicativo: prezzo giusto in Italia meno prezzo in Germania meno trasporto, "
                    "nazionalizzazione e IPT. Verificare storico, chilometri e IVA prima di comprare."}


def _chiave(did: int, id_) -> str:
    """Le auto tedesche salvate sono del salone (il conto usa i SUOI costi di import): chiave salone:id."""
    return f"{int(did)}:{id_}"


def _salva(conn, did: int, auto: list) -> None:
    from . import studio_dati as D
    try:
        conn.execute("DELETE FROM studio_germania WHERE letto_il < now() - make_interval(days => %s)", (TENUTA_GIORNI,))
        if auto:
            valori = ", ".join(["(%s, %s, now())"] * len(auto))
            par = []
            for x in auto:
                par += [_chiave(did, x["id"]), D.J(x)]
            conn.execute(f"INSERT INTO studio_germania (id, dati, letto_il) VALUES {valori} "
                         "ON CONFLICT (id) DO UPDATE SET dati=EXCLUDED.dati, letto_il=now()", tuple(par))
        conn.commit()
    except Exception as e:
        conn.rollback()
        log.info("STUDIO germania: auto non salvate (%s)", str(e)[:120])


def dettaglio(conn, did: int, a: dict) -> dict:
    r = conn.execute("SELECT dati, letto_il FROM studio_germania WHERE id=%s", (_chiave(did, a.get("id")),)).fetchone()
    if not r:
        return {"errore": "auto tedesca non trovata: rifai la ricerca"}
    return {**r["dati"], "letto_il": str(r["letto_il"])[:16]}


# ------------------------------------------------------------------ cacce continue (Germania e Italia)
_CHIAVI_CACCIA = ("marca", "modello", "anno_min", "anno_max", "km_max", "prezzo_min", "prezzo_max", "carburante", "cambio",
                  "venditori", "guadagno_min")
_NUMERICHE = ("anno_min", "anno_max", "km_max", "prezzo_min", "prezzo_max", "guadagno_min")


def salva_caccia(conn, did: int, a: dict) -> dict:
    from . import studio_dati as D
    a = _detti_bene(a)
    paese = "IT" if str(a.get("paese") or "").strip().upper() in ("IT", "ITALIA", "ITALY") else "DE"
    filtri = {}
    for k in _CHIAVI_CACCIA:
        v = a.get(k)
        if v in (None, "") or (isinstance(v, str) and not v.strip()):
            continue
        if k in _NUMERICHE:
            v = _n(v)
            if v is None:
                continue
        else:
            v = str(v).strip()
        filtri[k] = v
    if not filtri.get("marca"):
        return {"errore": "per una ricerca continua serve almeno la marca"}
    filtri.setdefault("guadagno_min", 2000)
    if filtri.get("km_max") is not None and not 0 < filtri["km_max"] <= KM_MAX:
        filtri["km_max"] = KM_MAX                              # mai oltre 150.000 km
    if filtri.get("anno_min") is not None and filtri["anno_min"] < ANNO_MIN:
        filtri["anno_min"] = ANNO_MIN                          # mai prima del 2007
    nome = str(a.get("nome") or " ".join(str(filtri.get(k, "")) for k in ("marca", "modello")).strip())[:80]
    attive = conn.execute("SELECT id, paese, nome, filtri FROM studio_cacce WHERE dealer_id=%s AND attiva ORDER BY id",
                          (did,)).fetchall()
    for r in attive:                                           # la stessa ricerca due volte: una sola
        f = r["filtri"] if isinstance(r["filtri"], dict) else {}
        if r["paese"] == paese and _uguali(f, filtri):
            return {"ok": True, "id": r["id"], "gia_presente": True, "paese": "Germania" if paese == "DE" else "Italia",
                    "nome": r["nome"], "filtri": f, "nota": "questa ricerca c'era già: continuo con quella"}
    if len(attive) >= CACCE_MAX:
        return {"errore": f"hai già {CACCE_MAX} ricerche continue: togline una"}
    cid = conn.execute("INSERT INTO studio_cacce (dealer_id, paese, nome, filtri) VALUES (%s, %s, %s, %s) RETURNING id",
                       (did, paese, nome, D.J(filtri))).fetchone()["id"]
    conn.commit()
    return {"ok": True, "id": cid, "paese": "Germania" if paese == "DE" else "Italia", "nome": nome, "filtri": filtri,
            "nota": "ti avviso appena esce un'auto con questo guadagno"}


def _uguali(f1: dict, f2: dict) -> bool:
    def norma(f):
        out = {}
        for k in _CHIAVI_CACCIA:
            v = f.get(k)
            if v in (None, ""):
                continue
            out[k] = _n(v) if k in _NUMERICHE else (slug_modello(f.get("marca"), v) if k == "modello" else
                                                   slug(v) if k == "marca" else _slug_testo(v))
        return out
    return norma(f1) == norma(f2)


def cacce(conn, did: int, a: dict) -> dict:
    togli = _n(a.get("togli"))
    if togli and not 0 < togli < 2 ** 63:              # 30 cifre: mai al database (le API danno 400, vedi studio_api)
        togli = None
    if togli:
        conn.execute("UPDATE studio_cacce SET attiva=false WHERE id=%s AND dealer_id=%s", (togli, did))
        conn.commit()
    righe = conn.execute("SELECT id, paese, nome, filtri, ultimo_giro FROM studio_cacce WHERE dealer_id=%s AND attiva "
                         "ORDER BY id", (did,)).fetchall()
    return {"cacce": [{**dict(r), "ultimo_giro": str(r["ultimo_giro"])[:16] if r["ultimo_giro"] else None} for r in righe]}


def _diario(conn, did: int, trovate: list) -> None:
    """20/12 diario «mentre eri fuori»: le auto avvisate da questa caccia (dopo il commit, una riga ciascuna)."""
    if not trovate:
        return
    try:
        from . import studio_diario as DI
        for t in trovate:
            DI.affare(conn, did, t)
    except Exception:
        pass


def _euro(v) -> str:
    return f"{int(v or 0):,}".replace(",", ".")


def cacce_voce(conn, did: int, a: dict) -> dict:
    """23/12: «togli la ricerca della Golf» con un numero che non c'è non toglieva niente e tornava l'elenco come se fosse
    andata bene: Jarvis diceva «tolta» e gli avvisi continuavano ad arrivare."""
    a = a or {}
    if a.get("togli") in (None, "", 0):
        return cacce(conn, did, a)
    prima = {r["id"]: r["nome"] for r in cacce(conn, did, {})["cacce"]}
    n = _n(a.get("togli"))
    if n not in prima:
        return {"errore": "non trovo quella ricerca continua, non ho tolto niente. Attive: "
                          + ("; ".join(f"{i}: {x}" for i, x in list(prima.items())[:10]) or "nessuna")}
    return {"ok": True, **cacce(conn, did, a), "tolta": prima[n]}


def giro_cacce(conn, did: int, leggi=None, cerca_it=None, ore: float = 2.0) -> int:
    """Una passata sulle ricerche continue del salone (al massimo ogni `ore`): avvisi nuovi, uno per auto.
    Si guardano tutte le auto buone (non solo le prime 5): un'auto nuova sotto quelle già avvisate deve arrivare
    lo stesso; al massimo AVVISI_PER_GIRO avvisi nuovi per caccia e per giro."""
    from . import studio_dati as D
    nuovi = 0
    righe = conn.execute("SELECT * FROM studio_cacce WHERE dealer_id=%s AND attiva AND "
                         "(ultimo_giro IS NULL OR ultimo_giro < now() - make_interval(mins => %s)) ORDER BY ultimo_giro NULLS FIRST, id LIMIT 4",
                         (did, int(ore * 60))).fetchall()
    for c in righe:
        f = dict(c["filtri"] or {}) if isinstance(c["filtri"], dict) else {}
        n_caccia, trovate = 0, []
        try:
            if c["paese"] == "DE":
                f.setdefault("guadagno_min", 2000)
                res = cerca(conn, did, {**f, "limite": 30}, leggi=leggi)
                for x in res.get("auto") or []:
                    if n_caccia >= AVVISI_PER_GIRO:
                        break
                    if x.get("guadagno") is None:
                        continue
                    if D.avviso(conn, did, "affare_de", f"de:{x['id']}",
                                f"Germania: {x['titolo']} con guadagno di circa {_euro(x['guadagno'])} €",
                                f"{x['anno']}, {_euro(x['km']) if x.get('km') is not None else '?'} km, "
                                f"{_euro(x['prezzo_germania'])} € in Germania; in Italia vale {_euro(x.get('prezzo_italia'))} €",
                                dati=x, urgente=x["guadagno"] >= 4000):
                        n_caccia += 1
                        trovate.append(f"{x['titolo']} in Germania, guadagno di circa {_euro(x['guadagno'])} €")
            else:
                res = (cerca_it or _cerca_italia)(conn, did, f)
                for x in res.get("auto") or []:
                    if n_caccia >= AVVISI_PER_GIRO:
                        break
                    if not x.get("id"):
                        continue
                    g = x.get("guadagno_da")
                    if D.avviso(conn, did, "affare_it", f"it:{x['id']}",
                                f"Italia: {x.get('nome') or 'auto'} a {_euro(x.get('prezzo'))} €, sotto mercato",
                                (f"Guadagno da {_euro(g)} € ({x.get('zona') or ''})" if g else ""), dati=x,
                                urgente=bool(g and g >= 3000)):
                        n_caccia += 1
                        trovate.append(f"{x.get('nome') or 'auto'} a {_euro(x.get('prezzo'))} €, sotto mercato")
        except Exception as e:
            conn.rollback()
            trovate = []                                   # avvisi tornati indietro: niente nel diario
            log.warning("STUDIO caccia %s: %s", c["id"], str(e)[:160])
        nuovi += n_caccia
        conn.execute("UPDATE studio_cacce SET ultimo_giro=now() WHERE id=%s", (c["id"],))
        conn.commit()
        _diario(conn, did, trovate)
    return nuovi


def _cerca_italia(conn, did: int, f: dict) -> dict:
    from . import assistente
    u = conn.execute("SELECT * FROM dealers WHERE id=%s", (did,)).fetchone()
    f = _detti_bene(f)
    a = {"marca": f.get("marca"), "modello": f.get("modello"), "carburante": f.get("carburante"), "cambio": f.get("cambio"),
         "anno_max": f.get("anno_max"), "prezzo_min": f.get("prezzo_min"),
         "prezzo_max": f.get("prezzo_max"), "guadagno_min": f.get("guadagno_min"), "anno_min": f.get("anno_min"),
         "km_max": f.get("km_max"), "stato": "sane", "ordina": "nuove", "limite": 5}
    return assistente.cerca_affari(conn, dict(u or {"id": did}), {k: v for k, v in a.items() if v is not None})
