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
  "finto"    per i test e le prove locali (nessuna rete): OPENAPI_TOKEN="finto" o provider="finto".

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

log = logging.getLogger("gestionale.visura")

OPENAPI_URL = "https://automotive.openapi.com/IT-car/{targa}"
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
    return "finto" if t == "finto" else "openapi"


def crea_provider(nome: str | None = None) -> Provider | None:
    nome = nome or provider_attivo()
    if nome == "finto":
        return FintoProvider()
    if nome == "openapi":
        t = (os.environ.get("OPENAPI_TOKEN") or "").strip()
        return OpenapiProvider(t) if t else None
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


def dati_da_targa(targa, conn=None, provider: Provider | str | None = None) -> dict:
    """{"ok": bool, "dati": {...} | None, "motivo": None | "targa_non_valida" | "nessun_provider" | "non_trovata" |
    "errore", "messaggio", "provider", "da_cache"}. Non solleva mai e non scrive mai la targa nei log."""
    t = normalizza(targa)
    out = {"ok": False, "dati": None, "motivo": None, "messaggio": None, "provider": None, "da_cache": False}
    if not valida(t):
        return {**out, "motivo": "targa_non_valida", "messaggio": "Targa non valida (forma AB123CD)"}
    p = crea_provider(provider) if not isinstance(provider, Provider) else provider
    h = impronta(t) if conn is not None else None
    if h:
        try:
            c = _da_cache(conn, h)
        except Exception as e:
            log.warning("VISURA cache non leggibile: %s", type(e).__name__)
            c = None
        if c:
            nome, dati, esito = c
            if esito == "ok" and dati:
                return {**out, "ok": True, "dati": dati, "provider": nome, "da_cache": True}
            return {**out, "motivo": "non_trovata", "provider": nome, "da_cache": True,
                    "messaggio": "Il servizio targhe non conosce questa targa: scegli il modello dalla lista"}
    if p is None:
        return {**out, "motivo": "nessun_provider",
                "messaggio": "Servizio targhe non attivo: marca e modello dalle foto, versione da scegliere"}
    out["provider"] = p.nome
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
