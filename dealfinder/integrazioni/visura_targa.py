"""Dati tecnici del veicolo dalla targa (28/11, inserimento automatico del gestionale).

    dati_da_targa(targa, conn=None) -> {"ok", "dati", "motivo", "provider", "da_cache"}

Solo dati TECNICI per riconoscere il modello esatto (marca, modello, versione, motore, anno): mai il proprietario.
Regola "targa mai in pubblico": la targa non va nei log, nelle eccezioni, nei messaggi d'errore né nella cache (che
usa solo l'impronta HMAC). Nei log si scrivono solo fornitore, esito e codice HTTP.

Fornitori (si sceglie dal codice in base alla chiave presente, nessuna variabile di scelta):
  "openapi"  Openapi.com Automotive, chiave OPENAPI_TOKEN (token Bearer creato su console.openapi.com/it/oauth con lo
             scope dell'API automotive). Documentazione letta il 28/11:
                 GET https://automotive.openapi.com/IT-car/{targa}      (sandbox: https://test.automotive.openapi.com)
                 Authorization: Bearer <token>
                 200 {"data": {"LicensePlate", "Description", "RegistrationYear", "CarMake", "CarModel", "EngineSize",
                      "FuelType", "MakeDescription", "ModelDescription", "NumberOfDoors", "Version", "Vin", "KType",
                      "PowerCV", "PowerKW", "PowerFiscal", "TimeStamp", ...}, "success": true, "message": "", "error": null}
                 402 credito finito, 404 targa non trovata, 406/417/428 richiesta non accettata.
             Con OPENAPI_TOKEN che comincia con "test:" si usa la sandbox (dati finti di openapi), senza il prefisso.
             DA VERIFICARE alla prima prova vera: (1) che il token di produzione abbia lo scope "automotive" (GET
             /IT-car); (2) i nomi reali dei campi: la documentazione NON elenca cambio, classe Euro, posti, carrozzeria
             né la data completa di immatricolazione, quindi qui si leggono con nomi possibili (Gearbox, EuroClass,
             Seats, BodyType, RegistrationDate...) e se non arrivano restano vuoti e li stima l'AI dalle foto
             ("da controllare"); (3) il formato di EngineSize (cm³ o litri) e di PowerKW (numero o testo); (4) il
             costo per richiesta sulla pagina prezzi della console.
  "infotarga" InfoTarga (29/11, nessun contratto né verifica d'identità), dalla STESSA variabile: OPENAPI_TOKEN=
             "infotarga:<chiave>". Documentazione letta il 29/11 (infotarga.com/docs/v3):
                 POST https://api.infotarga.com/v3/query, header x-api-key: <chiave>, Content-Type: application/json,
                 body {"plate": "<TARGA>", "type": "car", "services": ["details"]}
                 Risposta {"success", "timestamp", "code", "message", "data": {...}}; esito di ogni servizio in
                 data.services.<nome> (completed | partial | empty | failed | unavailable | unsupported). Campi noti:
                 data.vehicle.engine.energySources (petrol, diesel, electricity, lpg, methane, hydrogen,
                 lpg-or-methane, other), .powertrain (combustion, hybrid, electric, fuel-cell, other), powerKw,
                 powerMetricHp, fiscalHp, displacementCc, emissions.euroClass.stage.
             DA VERIFICARE alla prima chiamata vera: i NOMI ESATTI di marca, modello, allestimento, immatricolazione,
             cambio (non documentati): da_infotarga li cerca in modo difensivo (make/brand/marca, model/modello,
             version/trim/allestimento, registrationDate/firstRegistration, gearbox/transmission...) anche annidati
             sotto data.vehicle, e alla prima risposta scrive nei log SOLO I NOMI dei campi ricevuti (mai valori né
             targa) per aggiustarli. Prezzo: piano Flex 0,32 EUR a richiesta, senza canone.
  "finto"    per i test e le prove locali (nessuna rete): OPENAPI_TOKEN="finto" o provider="finto".

RISPARMIO (29/11): la cache gestionale_visure è per impronta della targa (non per commerciante) e dura CACHE_GIORNI =
365: una targa già cercata da chiunque non si paga più. Chi chiama (gestionale_inserimento) legge prima la sola cache
(solo_cache=True, gratis) e paga la chiamata solo se mancano versione, kW o alimentazione e la targa è sicura
(letta con confidenza alta o confermata dal commerciante). Nei log solo conteggi: chiamate_pagate, da_cache, saltate.

Nota: dealfinder/ai/plate.py (servizi Vendi e Ricambi) legge già OPENAPI_TOKEN con un indirizzo configurabile; questo
modulo è separato per non cambiare quei servizi e ha una cache sua (gestionale_visure, impronta HMAC con SECRET_KEY
invece di PLATE_SALT, così funziona anche dove PLATE_SALT non c'è).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import re
import time

log = logging.getLogger("gestionale.visura")

OPENAPI_URL = "https://automotive.openapi.com/IT-car/{targa}"
INFOTARGA_URL = "https://api.infotarga.com/v3/query"
# 15/12 (titolare: «il servizio targhe dovrebbe dare anche l'annata e l'ultima revisione con i km»): oltre ai dati tecnici
# si chiede lo storico delle revisioni. InfoTarga lo dà dal piano Starter in su: con il piano Flex torna
# services.inspection = "unavailable" e il resto arriva lo stesso (stesso prezzo a richiesta).
INFOTARGA_SERVIZI = ("details", "inspection")
COSTO_EUR = {"openapi": 0.40, "infotarga": 0.32}        # per richiesta (openapi 0,18 con abbonamento), verificati 29/11
COSTO_EUR_ALTRI = 0.40                                   # stima per il finto e i fornitori senza prezzo noto
OPENAPI_URL_TEST = "https://test.automotive.openapi.com/IT-car/{targa}"
CACHE_GIORNI = 365            # i dati tecnici di una targa non cambiano: una visura vale un anno
NON_TROVATA_GIORNI = 7        # una targa non trovata si riprova dopo una settimana
RE_TARGA = re.compile(r"^[A-Z]{2}\d{3}[A-Z]{2}$")
CARBURANTI = ("benzina", "diesel", "gpl", "metano", "ibrida", "elettrica")


# ------------------------------------------------------------------ targa: forma, cifratura, impronta
def normalizza(targa) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(targa or "").upper())


def valida(targa) -> bool:
    """Targhe italiane dal 1994 (AB123CD)."""
    return bool(RE_TARGA.match(normalizza(targa)))


def _segreto() -> bytes:
    from ..web.auth import _secret
    return _secret()


def impronta(targa: str) -> str:
    """Chiave della cache: HMAC della targa, mai la targa."""
    return hmac.new(_segreto(), b"gestionale-targa:" + normalizza(targa).encode(), hashlib.sha256).hexdigest()[:40]


def _chiave_aes() -> bytes:
    return hashlib.sha256(b"gestionale-targa-aes:" + _segreto()).digest()


def cifra(targa: str) -> str | None:
    """AES-GCM con una chiave derivata da SECRET_KEY: nel database la targa non è mai leggibile in chiaro."""
    t = normalizza(targa)
    if not t:
        return None
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = os.urandom(12)
    return base64.b64encode(nonce + AESGCM(_chiave_aes()).encrypt(nonce, t.encode(), b"targa")).decode()


def decifra(blob: str | None) -> str | None:
    if not blob:
        return None
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        raw = base64.b64decode(blob)
        return AESGCM(_chiave_aes()).decrypt(raw[:12], raw[12:], b"targa").decode()
    except Exception:
        return None                    # SECRET_KEY cambiata: la targa si rilegge dalle foto o si riscrive


def maschera(targa: str | None) -> str | None:
    """Per i messaggi che non devono mostrarla intera: AB***CD."""
    t = normalizza(targa)
    return f"{t[:2]}***{t[-2:]}" if len(t) >= 5 else None


# ------------------------------------------------------------------ lettura dei dati del fornitore
def carburante(v) -> str | None:
    t = str(v or "").strip().lower()
    if not t:
        return None
    if "elettr" in t or t in ("ev", "bev", "electric"):
        return "elettrica"
    if "ibrid" in t or "hybrid" in t or "phev" in t:
        return "ibrida"
    if "gpl" in t or "lpg" in t:
        return "gpl"
    if "metano" in t or "cng" in t:
        return "metano"
    if "diesel" in t or "gasolio" in t:
        return "diesel"
    if "benzin" in t or "petrol" in t or "gasoline" in t:
        return "benzina"
    return None


def cambio(v) -> str | None:
    t = str(v or "").strip().lower()
    if not t:
        return None
    if any(k in t for k in ("autom", "dsg", "cvt", "sequenz", "robot", "tiptronic", "steptronic", "dct", "edc")):
        return "automatico"
    if "manual" in t or "mecc" in t:
        return "manuale"
    return None


def _num(v) -> float | None:
    if v in (None, "", 0, "0"):
        return None
    m = re.search(r"\d+(?:[.,]\d+)?", str(v))
    if not m:
        return None
    try:
        return float(m.group(0).replace(",", "."))
    except ValueError:
        return None


def _primo(d: dict, *nomi):
    for n in nomi:
        v = d.get(n)
        if isinstance(v, dict):
            v = v.get("CurrentTextValue") or v.get("value") or v.get("Description")
        if v not in (None, "", [], {}):
            return v
    return None


def da_openapi(risposta: dict) -> dict | None:
    """Risposta di Openapi.com IT-car → i nostri campi. None se mancano marca o modello."""
    if not isinstance(risposta, dict):
        return None
    d = risposta.get("data") if isinstance(risposta.get("data"), dict) else risposta
    marca = _primo(d, "CarMake", "MakeDescription", "make")
    modello = _primo(d, "CarModel", "ModelDescription", "model")
    if not marca or not modello:
        return None
    kw = _num(_primo(d, "PowerKW", "PowerKw", "KW"))
    cv = _num(_primo(d, "PowerCV", "PowerCv", "CV"))
    if kw is None and cv:
        kw = round(cv * 0.7355)
    if cv is None and kw:
        cv = round(kw / 0.7355)
    cil = _num(_primo(d, "EngineSize", "Cilindrata", "EngineCapacity"))
    if cil is not None and cil < 20:                        # in litri ("1.6"): in cm³
        cil = cil * 1000
    data_imm = _primo(d, "RegistrationDate", "FirstRegistrationDate", "ImmatricolationDate", "DataImmatricolazione")
    anno = _num(_primo(d, "RegistrationYear"))
    if not anno and data_imm:
        m = re.search(r"(19|20)\d{2}", str(data_imm))
        anno = float(m.group(0)) if m else None
    prima = None
    if data_imm:
        m = re.search(r"((?:19|20)\d{2})-(\d{2})-(\d{2})", str(data_imm))
        m2 = re.search(r"(\d{1,2})/(\d{1,2})/((?:19|20)\d{2})", str(data_imm))
        prima = (f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else
                 f"{m2.group(3)}-{int(m2.group(2)):02d}-{int(m2.group(1)):02d}" if m2 else None)
    if not prima and anno:
        prima = str(int(anno))
    versione = _primo(d, "Version", "Description")
    out = {
        "marca": str(marca).strip().title() if str(marca).isupper() else str(marca).strip(),
        "modello": str(modello).strip(),
        "versione": str(versione).strip() if versione else None,
        "descrizione": str(_primo(d, "Description") or "").strip() or None,
        "cilindrata_cc": int(round(cil)) if cil else None,
        "potenza_kw": int(round(kw)) if kw else None,
        "potenza_cv": int(round(cv)) if cv else None,
        "carburante": carburante(_primo(d, "FuelType", "Alimentazione")),
        "cambio": cambio(_primo(d, "Gearbox", "Transmission", "GearboxType", "Cambio")),
        "prima_immatricolazione": prima,
        "anno": int(anno) if anno else None,
        "euro": (str(_primo(d, "EuroClass", "Euro", "EmissionClass", "ClasseEuro") or "").strip() or None),
        "porte": int(_num(_primo(d, "NumberOfDoors", "Doors")) or 0) or None,
        "posti": int(_num(_primo(d, "NumberOfSeats", "Seats", "Posti")) or 0) or None,
        "carrozzeria": (str(_primo(d, "BodyType", "BodyStyle", "Carrozzeria") or "").strip().lower() or None),
    }
    return out


# ------------------------------------------------------------------ fornitori
class Errore(Exception):
    """Errore del fornitore. Il messaggio non contiene MAI la targa."""
    def __init__(self, motivo: str, status: int | None = None):
        super().__init__(motivo)
        self.motivo, self.status = motivo, status


class Provider:
    nome = "astratto"

    def cerca(self, targa: str) -> dict | None:         # None = targa non trovata
        raise NotImplementedError


class OpenapiProvider(Provider):
    nome = "openapi"

    def __init__(self, token: str, http=None):
        self.sandbox = token.startswith("test:")
        self.token = token[5:] if self.sandbox else token
        self.http = http

    def cerca(self, targa: str) -> dict | None:
        import httpx
        http = self.http or httpx.Client(timeout=20)
        url = (OPENAPI_URL_TEST if self.sandbox else OPENAPI_URL).format(targa=targa)
        try:
            r = http.get(url, headers={"Authorization": f"Bearer {self.token}", "Accept": "application/json"})
        except Exception as e:
            raise Errore(f"rete: {type(e).__name__}") from None
        if r.status_code == 404:
            return None
        if r.status_code == 402:
            raise Errore("credito finito sul servizio targhe", 402)
        if r.status_code in (401, 403) and not self.sandbox and self.http is None:
            # 13/12 sera: chiave InfoTarga incollata senza «infotarga:» davanti: openapi.com la rifiuta, si prova lì
            return InfotargaProvider(self.token).cerca(targa)
        if r.status_code in (401, 403):
            raise Errore("chiave del servizio targhe non valida", r.status_code)
        if r.status_code >= 400:
            raise Errore(f"servizio targhe: HTTP {r.status_code}", r.status_code)
        try:
            corpo = r.json()
        except ValueError:
            raise Errore("risposta non leggibile") from None
        if isinstance(corpo, dict) and corpo.get("success") is False:
            return None
        return da_openapi(corpo)


ENERGIA = {"petrol": "benzina", "diesel": "diesel", "electricity": "elettrica", "lpg": "gpl", "methane": "metano",
           "lpg-or-methane": None, "hydrogen": None, "other": None}


def _cerca(d, nomi: tuple, profondita: int = 3):
    """Primo valore non vuoto con uno dei `nomi` (senza maiuscole), anche in dizionari annidati."""
    if not isinstance(d, dict) or profondita < 0:
        return None
    basso = {str(k).lower(): v for k, v in d.items()}
    for n in nomi:
        v = basso.get(n.lower())
        if isinstance(v, dict):
            v = v.get("description") or v.get("name") or v.get("value") or v.get("label") or v.get("text")
        if v not in (None, "", [], {}):
            return v
    for v in d.values():
        if isinstance(v, dict):
            r = _cerca(v, nomi, profondita - 1)
            if r not in (None, "", [], {}):
                return r
    return None


def _nomi_campi(d, prefisso: str = "", profondita: int = 4) -> list[str]:
    """Solo i NOMI dei campi (mai i valori): per aggiustare il parser alla prima risposta vera."""
    out = []
    if isinstance(d, dict) and profondita >= 0:
        for k, v in d.items():
            nome = f"{prefisso}{k}"
            out.append(nome)
            out += _nomi_campi(v, nome + ".", profondita - 1)
    return out


_DATA_RE = re.compile(r"((?:19|20)\d{2})-(\d{2})-(\d{2})|(\d{1,2})[/.](\d{1,2})[/.]((?:19|20)\d{2})")
_ANNO_RE = re.compile(r"^(?:19|20)\d{2}$")


def _data_iso(v) -> str | None:
    """Una data qualsiasi (2019-03-21, 21/03/2019, 2019-03-21T00:00:00Z, secondi o millisecondi) -> AAAA-MM-GG."""
    if isinstance(v, bool) or v in (None, ""):
        return None
    if isinstance(v, (int, float)) and v > 10 ** 8:
        from datetime import datetime, timezone
        try:
            return datetime.fromtimestamp(v / 1000 if v > 10 ** 11 else v, tz=timezone.utc).date().isoformat()
        except (ValueError, OverflowError, OSError):
            return None
    m = _DATA_RE.search(str(v))
    if not m:
        return None
    if m.group(1):
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    return f"{m.group(6)}-{int(m.group(5)):02d}-{int(m.group(4)):02d}"


def _immatricolazione(d) -> tuple[str | None, int | None]:
    """(prima immatricolazione AAAA-MM-GG, anno): si guardano TUTTI i campi il cui nome parla di immatricolazione
    (registration, firstRegistration, immatricolazione...), anche annidati, e si tiene la data più vecchia (un'auto
    importata ha due date: la prima all'estero e quella italiana; l'annata è la prima)."""
    date, anni = [], []

    def dentro(x, vale: bool, liv: int):
        if liv > 5:
            return
        if isinstance(x, dict):
            for k, v in x.items():
                n = str(k).lower()
                ok = vale or any(t in n for t in ("registr", "immatric", "firstreg"))
                if any(t in n for t in ("inspect", "revision", "insur", "assicur", "theft", "furt", "expir", "scaden", "due")):
                    continue                                   # revisioni, assicurazione, scadenze: non sono l'annata
                if isinstance(v, (dict, list)):
                    dentro(v, ok, liv + 1)
                elif ok or n in ("year", "anno", "modelyear", "registrationyear"):
                    g = _data_iso(v)
                    if g:
                        date.append(g)
                    elif _ANNO_RE.match(str(v).strip()):
                        anni.append(int(str(v).strip()))
        elif isinstance(x, list):
            for v in x[:20]:
                dentro(v, vale, liv + 1)
    dentro(d, False, 0)
    prima = min(date) if date else None
    anno = int(prima[:4]) if prima else (min(anni) if anni else None)
    return prima, anno


def _km(v) -> int | None:
    """148200, "148.200 km", "148,200", "148200.0" -> 148200."""
    if isinstance(v, bool) or v in (None, ""):
        return None
    if isinstance(v, (int, float)):
        return int(v) if v > 0 else None
    t = str(v)
    m = re.search(r"\d{1,3}(?:[.,\s]\d{3})+(?!\d)", t)
    if m:
        return int(re.sub(r"\D", "", m.group(0)))
    n = _num(t)
    return int(n) if n else None


def _revisioni(d) -> dict | None:
    """Lo storico delle revisioni (servizio inspection) -> {"ultima": data, "km": n, "esito": .., "scadenza": data,
    "storico": [{"data", "km", "esito"}]}. I nomi dei campi non sono documentati: si cercano in modo difensivo."""
    blocco = None
    if isinstance(d, dict):
        basso = {str(k).lower(): v for k, v in d.items()}
        for n in ("inspection", "inspections", "revisione", "revisioni", "mot"):
            if isinstance(basso.get(n), (dict, list)) and basso.get(n):
                blocco = basso[n]
                break
        if blocco is None:
            for v in d.values():
                if isinstance(v, dict):
                    r = _revisioni(v)
                    if r:
                        return r
    if blocco is None:
        return None
    voci = []

    def una(x):
        if not isinstance(x, dict):
            return
        b = {str(k).lower(): v for k, v in x.items()}
        data = next((_data_iso(v) for k, v in b.items() if any(t in k for t in ("date", "data", "performed", "on")) and _data_iso(v)
                     and not any(t in k for t in ("next", "due", "expir", "scaden", "prossim", "deadline"))), None)
        km = next((_km(v) for k, v in b.items() if any(t in k for t in ("odometer", "mileage", "km", "chilometr")) and _km(v)), None)
        esito = next((str(v)[:40] for k, v in b.items() if any(t in k for t in ("result", "outcome", "esito")) and isinstance(v, (str, bool))), None)
        if data:
            voci.append({"data": data, **({"km": int(km)} if km else {}), **({"esito": esito} if esito else {})})

    def gira(x, liv=0):
        if liv > 4:
            return
        if isinstance(x, list):
            for v in x[:40]:
                una(v)
                gira(v, liv + 1) if isinstance(v, list) else None
        elif isinstance(x, dict):
            una(x)
            for v in x.values():
                if isinstance(v, (list, dict)):
                    gira(v, liv + 1)
    gira(blocco)
    voci = sorted({(v["data"], v.get("km"), v.get("esito")) for v in voci}, key=lambda t: t[0], reverse=True)
    storico = [{"data": a, **({"km": b} if b else {}), **({"esito": c} if c else {})} for a, b, c in voci][:12]
    scadenza = None
    if isinstance(blocco, dict):
        piatto = {}

        def spiana(x, liv=0):
            if isinstance(x, dict) and liv < 3:
                for k, v in x.items():
                    if isinstance(v, dict):
                        spiana(v, liv + 1)
                    elif not isinstance(v, list):
                        piatto.setdefault(str(k).lower(), v)
        spiana(blocco)
        scadenza = next((_data_iso(v) for k, v in piatto.items()
                         if any(t in k for t in ("next", "due", "expir", "scaden", "prossim", "deadline")) and _data_iso(v)), None)
    if not storico and not scadenza:
        return None
    out = {"storico": storico}
    if storico:
        out["ultima"] = storico[0]["data"]
        con_km = next((v for v in storico if v.get("km")), None)
        if con_km:
            out["km"], out["km_del"] = con_km["km"], con_km["data"]
        if storico[0].get("esito"):
            out["esito"] = storico[0]["esito"]
    if scadenza:
        out["scadenza"] = scadenza
    return out


def da_infotarga(risposta: dict) -> dict | None:
    """Risposta di InfoTarga v3 (servizio details) → i nostri campi. Difensivo: i nomi di marca, modello, versione e
    immatricolazione non sono documentati (DA VERIFICARE). None se mancano marca o modello."""
    if not isinstance(risposta, dict):
        return None
    d = risposta.get("data") if isinstance(risposta.get("data"), dict) else risposta
    veic = d.get("vehicle") if isinstance(d.get("vehicle"), dict) else d
    motore = veic.get("engine") if isinstance(veic.get("engine"), dict) else {}
    marca = _cerca(veic, ("make", "brand", "marca", "manufacturer", "makeDescription", "carMake")) or \
        _cerca(d, ("make", "brand", "marca"))
    modello = _cerca(veic, ("model", "modello", "modelName", "modelDescription", "carModel")) or \
        _cerca(d, ("model", "modello"))
    if isinstance(marca, (dict, list)) or isinstance(modello, (dict, list)) or not marca or not modello:
        return None
    fonti = motore.get("energySources") or _cerca(veic, ("energySources", "fuel", "fuelType", "alimentazione"))
    fonti = fonti if isinstance(fonti, list) else [fonti] if fonti else []
    treno = str(motore.get("powertrain") or _cerca(veic, ("powertrain",)) or "").lower()
    carb = None
    if treno == "electric":
        carb = "elettrica"
    elif treno == "hybrid":
        carb = "ibrida"
    else:
        for f in fonti:
            f = str(f or "").lower()
            if f in ENERGIA and ENERGIA[f]:
                carb = ENERGIA[f]
                break
        carb = carb or (carburante(fonti[0]) if fonti else None)
        if carb == "benzina" and any(str(f).lower() in ("lpg", "lpg-or-methane") for f in fonti):
            carb = "gpl"
        elif carb == "benzina" and any(str(f).lower() == "methane" for f in fonti):
            carb = "metano"
    kw = _num(motore.get("powerKw") or _cerca(veic, ("powerKw", "kw")))
    cv = _num(motore.get("powerMetricHp") or _cerca(veic, ("powerMetricHp", "powerHp", "cv")))
    if kw is None and cv:
        kw = round(cv * 0.7355)
    if cv is None and kw:
        cv = round(kw / 0.7355)
    cil = _num(motore.get("displacementCc") or _cerca(veic, ("displacementCc", "displacement", "engineSize")))
    if cil is not None and cil < 20:
        cil *= 1000
    em = motore.get("emissions") if isinstance(motore.get("emissions"), dict) else (veic.get("emissions") or {})
    euro = None
    if isinstance(em, dict):
        ec = em.get("euroClass")
        euro = ec.get("stage") if isinstance(ec, dict) else ec
    data_imm = _cerca(veic, ("registrationDate", "firstRegistration", "firstRegistrationDate", "immatricolazione",
                             "dataImmatricolazione", "registration"))
    anno = _num(_cerca(veic, ("registrationYear", "year", "anno", "modelYear")))
    if isinstance(data_imm, (dict, list)):
        data_imm = None
    if not anno and data_imm:
        m = re.search(r"(19|20)\d{2}", str(data_imm))
        anno = float(m.group(0)) if m else None
    prima = None
    if data_imm:
        m = re.search(r"((?:19|20)\d{2})-(\d{2})-(\d{2})", str(data_imm))
        m2 = re.search(r"(\d{1,2})/(\d{1,2})/((?:19|20)\d{2})", str(data_imm))
        prima = (f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else
                 f"{m2.group(3)}-{int(m2.group(2)):02d}-{int(m2.group(1)):02d}" if m2 else None)
    # 15/12: la data di immatricolazione sta spesso in un blocco annidato (registration: {...}) che _cerca non apre:
    # si guardano tutti i campi che parlano di immatricolazione e si tiene la data più vecchia
    prima2, anno2 = _immatricolazione(d)
    if prima2 and (not prima or prima2 < prima):
        prima = prima2
    if anno2 and (not anno or anno2 < anno):
        anno = anno2
    if not prima and anno:
        prima = str(int(anno))
    servizi = d.get("services") if isinstance(d.get("services"), dict) else {}
    stato_rev = servizi.get("inspection")
    stato_rev = stato_rev.get("status") if isinstance(stato_rev, dict) else stato_rev
    revisione = _revisioni(d)
    versione = _cerca(veic, ("version", "trim", "allestimento", "versione", "variant", "trimLevel"))
    descr = _cerca(veic, ("description", "descrizione", "fullName"))
    euro_t = str(euro).strip() if euro not in (None, "") else None
    if euro_t and euro_t.isdigit():
        euro_t = f"Euro {euro_t}"
    return {
        "marca": str(marca).strip().title() if str(marca).isupper() else str(marca).strip(),
        "modello": str(modello).strip(),
        "versione": str(versione).strip() if versione and not isinstance(versione, (dict, list)) else None,
        "descrizione": str(descr).strip() if descr and not isinstance(descr, (dict, list)) else None,
        "cilindrata_cc": int(round(cil)) if cil else None,
        "potenza_kw": int(round(kw)) if kw else None,
        "potenza_cv": int(round(cv)) if cv else None,
        "carburante": carb,
        "cambio": cambio(_cerca(veic, ("gearbox", "transmission", "gearboxType", "cambio"))),
        "prima_immatricolazione": prima,
        "anno": int(anno) if anno else None,
        "euro": euro_t,
        "porte": int(_num(_cerca(veic, ("doors", "numberOfDoors", "porte"))) or 0) or None,
        "posti": int(_num(_cerca(veic, ("seats", "numberOfSeats", "posti"))) or 0) or None,
        "carrozzeria": (str(_cerca(veic, ("bodyType", "body", "bodyStyle", "carrozzeria")) or "").strip().lower() or None),
        "revisione": revisione,
        "revisione_stato": str(stato_rev) if stato_rev else None,
    }


# 01/01: con la chiave o l'abbonamento che non vanno InfoTarga risponde sempre no: per un'ora non si richiama (chiave -> (fino a, motivo))
_FERMO: dict = {}
FERMO_S = 3600


def _senza_prefisso(chiave: str) -> str:
    k = (chiave or "").strip().strip('"\'').strip()
    while k.lower().startswith("infotarga:"):
        k = k[len("infotarga:"):].strip().strip('"\'').strip()
    return k


def fermo() -> str | None:
    """Se il servizio targhe è fermo: cosa manca e cosa si può fare lo stesso (per il titolare e per Jarvis). None = funziona."""
    fino, motivo = _FERMO.get(_senza_prefisso(os.environ.get("OPENAPI_TOKEN") or ""), (0, ""))
    if time.time() >= fino:
        return None
    return (f"{motivo}. Non riprovare con la targa finché non è sistemato. Intanto si può fare lo stesso: dalla foto del libretto, o con marca, modello, "
            "anno e km, l'auto si riconosce, si valuta e si mette in stock.")


class InfotargaProvider(Provider):
    nome = "infotarga"
    _NOMI_SCRITTI = False                 # i nomi dei campi si scrivono nei log solo alla prima risposta

    def __init__(self, chiave: str, http=None):
        # 13/12 notte: chiave ripulita (spazi, virgolette, «infotarga:» scritto due volte o con lo spazio)
        self.chiave, self.http = _senza_prefisso(chiave), http

    def cerca(self, targa: str) -> dict | None:
        fino, motivo = _FERMO.get(self.chiave, (0, ""))
        if self.http is None and time.time() < fino:
            raise Errore(motivo)
        try:
            return self._cerca(targa)
        except Errore as e:
            if self.http is None and e.status in (401, 402, 403, 429):
                _FERMO[self.chiave] = (time.time() + FERMO_S, e.motivo)
            raise

    def _cerca(self, targa: str) -> dict | None:
        import httpx
        http = self.http or httpx.Client(timeout=25)
        try:
            r = http.post(INFOTARGA_URL, headers={"x-api-key": self.chiave, "Content-Type": "application/json",
                                                  "Accept": "application/json"},
                          json={"plate": targa, "type": "car", "services": list(INFOTARGA_SERVIZI)})
        except Exception as e:
            raise Errore(f"rete: {type(e).__name__}") from None
        if r.status_code == 404:
            return None
        if r.status_code == 402:
            raise Errore("credito finito sul servizio targhe", 402)
        if r.status_code in (401, 403, 429):
            # InfoTarga (docs/v3/errors): 401 = chiave sbagliata o revocata; 403 = abbonamento non attivo, non
            # completato o non pagato; 429 = limite o quota finiti. Nel log il codice, MAI la chiave (solo lunghezza).
            try:
                c = r.json()
                e = c.get("error")
                codice = str((e if isinstance(e, str) else None) or c.get("code")
                             or (e.get("code") if isinstance(e, dict) else None) or c.get("message") or "")[:80]
            except Exception:
                codice = ""
            log.warning("VISURA infotarga rifiutata: HTTP %s codice=%s chiave_lunga=%s", r.status_code, codice or "?",
                        len(self.chiave))
            if r.status_code == 403:
                raise Errore("InfoTarga: abbonamento non attivo (va attivato un piano nel pannello InfoTarga)", 403)
            if r.status_code == 429:
                raise Errore("InfoTarga: limite o quota del piano finiti", 429)
            raise Errore("InfoTarga: chiave non valida o revocata", 401)
        if r.status_code >= 400:
            raise Errore(f"servizio targhe: HTTP {r.status_code}", r.status_code)
        try:
            corpo = r.json()
        except ValueError:
            raise Errore("risposta non leggibile") from None
        if not InfotargaProvider._NOMI_SCRITTI and isinstance(corpo, dict):
            InfotargaProvider._NOMI_SCRITTI = True
            # 15/12: a livello WARNING (gli INFO di questo modulo non arrivano nei log): SOLO i nomi dei campi, mai valori
            log.warning("VISURA infotarga: campi ricevuti (solo nomi): %s", ", ".join(_nomi_campi(corpo.get("data"))[:160]))
        if not isinstance(corpo, dict) or corpo.get("success") is False:
            return None
        d = corpo.get("data") if isinstance(corpo.get("data"), dict) else {}
        esito = ((d.get("services") or {}).get("details") if isinstance(d.get("services"), dict) else None)
        esito = esito.get("status") if isinstance(esito, dict) else esito
        if esito in ("empty", "unsupported"):
            return None
        if esito in ("failed", "unavailable"):
            raise Errore(f"servizio targhe: dettagli {esito}")
        return da_infotarga(corpo)


# Visure finte: per i test e per provare la pagina senza pagare. Targhe di fantasia.
FINTE = {
    "FZ123AB": {"data": {"CarMake": "VOLKSWAGEN", "CarModel": "Golf", "Version": "1.6 TDI 115 CV Business BlueMotion",
                         "Description": "VOLKSWAGEN Golf 1.6 TDI 115 CV 5p. Business", "EngineSize": "1598",
                         "FuelType": "Diesel", "PowerKW": "85", "PowerCV": "115", "RegistrationYear": "2019",
                         "NumberOfDoors": "5", "Gearbox": "Manuale", "EuroClass": "Euro 6", "Seats": "5",
                         "BodyType": "Berlina"}},
    "GA456CD": {"data": {"CarMake": "FIAT", "CarModel": "Panda", "Version": "1.0 FireFly S&S Hybrid City Life",
                         "EngineSize": "999", "FuelType": "Ibrida/Benzina", "PowerKW": "51", "RegistrationYear": "2021",
                         "NumberOfDoors": "5"}},
}


class FintoProvider(Provider):
    nome = "finto"

    def __init__(self, dati: dict | None = None):
        self.dati = FINTE if dati is None else dati
        self.chiamate = 0

    def cerca(self, targa: str) -> dict | None:
        self.chiamate += 1
        r = self.dati.get(targa)
        return da_openapi(r) if r else None


def provider_attivo() -> str | None:
    """Nome del fornitore che si userebbe ora (None = nessuna chiave: si va avanti con foto e scelta a mano)."""
    t = (os.environ.get("OPENAPI_TOKEN") or "").strip()
    if not t:
        return None
    if t == "finto":
        return "finto"
    return "infotarga" if t.lower().startswith("infotarga:") else "openapi"


def crea_provider(nome: str | None = None) -> Provider | None:
    nome = nome or provider_attivo()
    if nome == "finto":
        return FintoProvider()
    t = (os.environ.get("OPENAPI_TOKEN") or "").strip()
    if nome == "infotarga":
        k = t[len("infotarga:"):].strip() if t.lower().startswith("infotarga:") else ""
        return InfotargaProvider(k) if k else None
    if nome == "openapi":
        return OpenapiProvider(t) if t and not t.lower().startswith("infotarga:") else None
    return None


# ------------------------------------------------------------------ funzione principale (con cache)
def _da_cache(conn, h: str):
    r = conn.execute(
        "SELECT provider, dati, esito FROM gestionale_visure WHERE targa_impronta=%s AND "
        "creato > now() - make_interval(days => CASE WHEN esito = 'ok' THEN %s ELSE %s END)",
        (h, CACHE_GIORNI, NON_TROVATA_GIORNI)).fetchone()
    if not r:
        return None
    d = r["dati"]
    if isinstance(d, str):
        try:
            d = json.loads(d)
        except ValueError:
            d = None
    return r["provider"], d, r["esito"]


CONTATORI = {"chiamate_pagate": 0, "da_cache": 0, "saltate": 0}


def conta(cosa: str) -> None:
    """Solo conteggi nei log (mai la targa)."""
    CONTATORI[cosa] = CONTATORI.get(cosa, 0) + 1
    log.info("VISURA conteggi: chiamate_pagate=%d da_cache=%d saltate=%d", CONTATORI["chiamate_pagate"],
             CONTATORI["da_cache"], CONTATORI["saltate"])


def costo_eur(nome: str | None) -> float:
    return COSTO_EUR.get(nome or "", COSTO_EUR_ALTRI)


def dati_da_targa(targa, conn=None, provider: Provider | str | None = None, solo_cache: bool = False) -> dict:
    """{"ok": bool, "dati": {...} | None, "motivo": None | "targa_non_valida" | "nessun_provider" | "non_trovata" |
    "errore" | "non_in_cache", "messaggio", "provider", "da_cache", "costo_eur"}. Non solleva mai e non scrive mai
    la targa nei log. La cache (impronta HMAC, uguale per tutti i commercianti) vale CACHE_GIORNI. Con
    solo_cache=True non si paga mai: o la cache o "non_in_cache"."""
    t = normalizza(targa)
    out = {"ok": False, "dati": None, "motivo": None, "messaggio": None, "provider": None, "da_cache": False,
           "costo_eur": 0.0}
    if not valida(t):
        return {**out, "motivo": "targa_non_valida", "messaggio": "Targa non valida (forma AB123CD)"}
    h = impronta(t) if conn is not None else None
    if h:
        try:
            c = _da_cache(conn, h)
        except Exception as e:
            log.warning("VISURA cache non leggibile: %s", type(e).__name__)
            try:
                conn.rollback()
            except Exception:
                pass
            c = None
        if c:
            conta("da_cache")
            nome, dati, esito = c
            if esito == "ok" and dati:
                return {**out, "ok": True, "dati": dati, "provider": nome, "da_cache": True}
            return {**out, "motivo": "non_trovata", "provider": nome, "da_cache": True,
                    "messaggio": "Il servizio targhe non conosce questa targa: scegli il modello dalla lista"}
    if solo_cache:
        return {**out, "motivo": "non_in_cache"}
    p = crea_provider(provider) if not isinstance(provider, Provider) else provider
    if p is None:
        return {**out, "motivo": "nessun_provider",
                "messaggio": "Servizio targhe non attivo: marca e modello dalle foto, versione da scegliere"}
    out["provider"] = p.nome
    if getattr(p, "http", p) is None and fermo():
        return {**out, "motivo": "errore", "messaggio": fermo()}     # si sa già che non va: niente chiamata né costo
    out["costo_eur"] = costo_eur(p.nome)                   # la richiesta si paga anche se va male
    conta("chiamate_pagate")
    try:
        dati = p.cerca(t)
    except Errore as e:
        log.warning("VISURA %s non riuscita: %s", p.nome, e.motivo)
        return {**out, "motivo": "errore", "messaggio": f"Servizio targhe non disponibile ({e.motivo})"}
    except Exception as e:                                # mai il testo dell'eccezione: potrebbe contenere l'URL
        log.warning("VISURA %s non riuscita: %s", p.nome, type(e).__name__)
        return {**out, "motivo": "errore", "messaggio": "Servizio targhe non disponibile"}
    if h:
        try:
            conn.execute("INSERT INTO gestionale_visure (targa_impronta, provider, dati, esito) VALUES (%s,%s,%s::jsonb,%s) "
                         "ON CONFLICT (targa_impronta) DO UPDATE SET provider=EXCLUDED.provider, dati=EXCLUDED.dati, "
                         "esito=EXCLUDED.esito, creato=now()",
                         (h, p.nome, json.dumps(dati, ensure_ascii=False) if dati else None, "ok" if dati else "non_trovata"))
            conn.commit()
        except Exception as e:
            log.warning("VISURA cache non scritta: %s", type(e).__name__)
    log.info("VISURA %s: %s", p.nome, "trovata" if dati else "non trovata")
    if not dati:
        return {**out, "motivo": "non_trovata",
                "messaggio": "Il servizio targhe non conosce questa targa: scegli il modello dalla lista"}
    return {**out, "ok": True, "dati": dati}
