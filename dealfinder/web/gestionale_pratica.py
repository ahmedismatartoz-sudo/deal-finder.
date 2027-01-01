"""Gestionale, "Pratica completa" (29/11, decisione del cliente 00:27): dalla scheda dell'auto venduta il commerciante
prepara contratto, firma, fattura elettronica e promemoria del passaggio di proprietà.

1. Contratto di vendita: dati del salone (dati fiscali: gestionale_pratica_saloni, precompilati dal salone pubblico),
   acquirente, auto, prezzo, caparra/acconto, pagamento, permuta, consegna, garanzia (24 mesi, riducibile per l'usato
   fino a 12 per accordo scritto: art. 133, comma 4, Codice del Consumo), clausole. PDF con reportlab
   (gestionale_pratica_pdf.py). Modello da far verificare al legale del commerciante.
2. Firma elettronica: integrazioni/firma.py (Yousign o finto, chiave FIRMA_API_KEY). Senza chiave il commerciante
   scarica il PDF, lo fa firmare a mano e può caricare la scansione firmata.
3. Fattura elettronica: integrazioni/fattura_sdi.py (XML FatturaPA; regime del margine N5 o IVA ordinaria; invio con
   Fatture in Cloud o finto, chiave FATTURA_API_KEY). Senza chiave si scarica l'XML. Numero progressivo per
   commerciante e anno (gestionale_pratica_numeri).
4. Registro: documenti dell'auto (contratto, firmato, fattura XML, ricevuta SDI) e promemoria del passaggio di
   proprietà con i costi indicativi (101,20 euro fissi + IPT per kW, calcolatore con le tariffe base nazionali).

Dati personali (acquirente, permuta, targa e telaio scritti qui): SOLO del commerciante proprietario (ogni query filtra
per dealer_id), cifrati nel database (AES-GCM, chiave derivata da SECRET_KEY), MAI nei log (solo id e conteggi).
Documenti nel database come le foto; si leggono uno alla volta (l'elenco non legge mai i contenuti).
Agganci nel gestionale: rotte aggiunte a gestionale.ROTTE (fondo del file), JS/CSS nella pagina, pulsante
"Contratto e documenti" nella riga dell'auto (gestionale.js, "aggancio pratica").
"""
from __future__ import annotations

import base64
import datetime
import hashlib
import json
import logging
import os
import re
from decimal import Decimal

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from ..integrazioni import fattura_sdi as SDI
from ..integrazioni import firma as FIRMA
from . import gestionale as G
from . import carte_modelli as MODELLI
from . import gestionale_pratica_pdf as PDF
from .auth import _secret

log = logging.getLogger("gestionale.pratica")

DOC_BYTE_MAX = 8_000_000          # scansione del contratto firmato a mano (il sito accetta richieste fino a 12 MB)
DOC_PER_PRATICA = 30              # oltre, si tolgono le versioni vecchie più antiche
GARANZIA_MIN, GARANZIA_MAX = 12, 24
TIPI_DOC = {"contratto": "Contratto da firmare", "contratto_firmato": "Contratto firmato",
            "fattura_xml": "Fattura elettronica (XML)", "ricevuta_sdi": "Ricevuta SDI",
            "proposta": "Proposta d'acquisto", "consegna": "Scheda di consegna",        # 18/12: da Jarvis (studio_pratiche)
            "contratto_bozza": "Contratto preparato da Jarvis", "caparra": "Prenotazione con caparra", "acquisto": "Contratto di acquisto",
            "conto_vendita": "Conto vendita o incarico", "procura": "Procura a vendere", "ricevuta": "Ricevuta"}   # 23/12: studio_carte

# Passaggio di proprietà (costi indicativi, da verificare sul sito ACI/STA prima di comunicarli):
COSTI_FISSI = (("Imposta di bollo per la trascrizione al PRA", Decimal("32.00")),
               ("Emolumenti ACI", Decimal("27.00")),
               ("Diritti della Motorizzazione", Decimal("10.20")),
               ("Imposta di bollo per il documento unico", Decimal("16.00")),
               ("Marca da bollo per l'autentica della firma", Decimal("16.00")))
TOTALE_FISSI = sum((v for _, v in COSTI_FISSI), Decimal("0"))       # 101,20
IPT_BASE_FISSA = Decimal("150.81")        # tariffa base nazionale (D.M. 435/1998) fino a 53 kW
IPT_BASE_KW = Decimal("3.5119")           # oltre 53 kW: per ogni kW di potenza
IPT_SOGLIA_KW = 53
IPT_MAGGIORAZIONE_MAX = 30                # le province possono maggiorare la tariffa base fino al 30%
IPT_MAGGIORAZIONE_TIPICA = 30             # la maggior parte delle province applica il massimo


def _app():
    return G._app()


def _err(status: int, msg: str):
    G._err(status, msg)


def oggi() -> datetime.date:
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo("Europe/Rome")).date()
    except Exception:
        return datetime.date.today()


# ------------------------------------------------------------------ cifratura dei dati personali
def _chiave_aes() -> bytes:
    return hashlib.sha256(b"gestionale-pratica-aes:" + _secret()).digest()


def cifra(d: dict | None) -> str | None:
    if not d:
        return None
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = os.urandom(12)
    raw = json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode()
    return base64.b64encode(nonce + AESGCM(_chiave_aes()).encrypt(nonce, raw, b"pratica")).decode()


def decifra(blob: str | None) -> dict | None:
    """None se manca; {"_illeggibile": True} se SECRET_KEY è cambiata (i dati vanno riscritti)."""
    if not blob:
        return None
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        raw = base64.b64decode(blob)
        return json.loads(AESGCM(_chiave_aes()).decrypt(raw[:12], raw[12:], b"pratica"))
    except Exception:
        return {"_illeggibile": True}


# ------------------------------------------------------------------ passaggio di proprietà
def ipt(kw, maggiorazione_pct=IPT_MAGGIORAZIONE_TIPICA) -> dict:
    """IPT per il passaggio di proprietà di un'autovettura: fino a 53 kW la tariffa fissa (150,81 euro), oltre
    3,5119 euro per ogni kW; la provincia può maggiorare fino al 30%. Valori indicativi."""
    try:
        k = int(float(str(kw).replace(",", ".")))
    except (TypeError, ValueError, OverflowError):     # 12/12 (audit q10): kw=inf dava 500
        k = 0
    try:
        m = Decimal(str(maggiorazione_pct if maggiorazione_pct not in (None, "") else IPT_MAGGIORAZIONE_TIPICA))
        if not m.is_finite():                          # 12/12 (audit q10): "nan" dava 500 nel confronto
            raise ValueError
    except Exception:
        m = Decimal(IPT_MAGGIORAZIONE_TIPICA)
    m = max(Decimal("0"), min(Decimal(IPT_MAGGIORAZIONE_MAX), m))
    if k <= 0:
        return {"kw": None, "maggiorazione_pct": float(m), "base": None, "importo": None,
                "nota": "Scrivi la potenza in kW per calcolare l'IPT"}
    base = IPT_BASE_FISSA if k <= IPT_SOGLIA_KW else (IPT_BASE_KW * k)
    imp = (base * (100 + m) / 100).quantize(Decimal("0.01"))
    return {"kw": k, "maggiorazione_pct": float(m), "base": float(base.quantize(Decimal("0.01"))), "importo": float(imp),
            "formula": (f"fino a {IPT_SOGLIA_KW} kW: {IPT_BASE_FISSA} € fissi" if k <= IPT_SOGLIA_KW
                        else f"{k} kW × {IPT_BASE_KW} €") + (f" + {m}% della provincia" if m else ""),
            "nota": "Tariffe base nazionali: ogni provincia può maggiorarle fino al 30% (verifica la tua sul sito "
                    "ACI). Riduzioni per veicoli storici, elettrici o in casi particolari non sono considerate."}


def promemoria_passaggio(kw=None, maggiorazione_pct=IPT_MAGGIORAZIONE_TIPICA, carico: str = "acquirente") -> dict:
    i = ipt(kw, maggiorazione_pct)
    tot = float(TOTALE_FISSI + Decimal(str(i["importo"] or 0)))
    return {"fissi": [{"voce": v, "importo": float(x)} for v, x in COSTI_FISSI], "totale_fissi": float(TOTALE_FISSI),
            "ipt": i, "totale": tot if i["importo"] else None, "a_carico": carico,
            "passi": ["Autentica della firma del venditore sull'atto di vendita (STA, agenzia di pratiche auto, "
                      "Comune o ACI)",
                      "Presentazione allo Sportello Telematico dell'Automobilista entro 60 giorni dall'autentica",
                      "Nuovo documento unico intestato all'acquirente: consegnarlo con l'auto o appena emesso",
                      "Conservare copia dell'atto e la ricevuta della pratica nei documenti dell'auto"],
            "nota": "Costi indicativi: 101,20 € fissi più l'IPT della provincia di residenza dell'acquirente. Le "
                    "agenzie aggiungono il loro compenso."}


# ------------------------------------------------------------------ pulizia dei dati
_t = G._testo


def _soldi(v, nome: str, lo=0, hi=5_000_000) -> float | None:
    if v in (None, ""):
        return None
    s = str(v).replace("€", "").replace(" ", "")
    if "," in s:                                   # 12.500,50 → 12500.50
        s = s.replace(".", "").replace(",", ".")
    elif s.count(".") > 1 or re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    try:
        n = round(float(s), 2)
    except ValueError:
        _err(400, f"{nome}: scrivi un importo")
    if not lo <= n <= hi:
        _err(400, f"{nome}: importo non credibile")
    return n


def _data(v, nome: str) -> str | None:
    if not v:
        return None
    g = str(v)[:10]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", g):
        _err(400, f"{nome}: data non valida")
    try:
        datetime.date.fromisoformat(g)
    except ValueError:
        _err(400, f"{nome}: data non valida")
    return g


def _cf(v) -> str | None:
    return re.sub(r"[^A-Z0-9]", "", str(v or "").upper())[:16] or None


def _prov(v) -> str | None:
    return re.sub(r"[^A-Z]", "", str(v or "").upper())[:2] or None


def _cap(v) -> str | None:
    c = re.sub(r"\D", "", str(v or ""))
    if c and len(c) != 5:
        _err(400, "Il CAP ha 5 cifre")
    return c or None


def _email(v, nome: str) -> str | None:
    e = _t(v, 120)
    if e and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", e):
        _err(400, f"{nome}: email non valida")
    return e


def _tel(v, nome: str) -> str | None:
    t = re.sub(r"[\s./-]", "", str(v or ""))
    if not t:
        return None
    if t.startswith("00"):
        t = "+" + t[2:]
    if not t.startswith("+"):
        t = "+39" + t
    if not re.fullmatch(r"\+\d{8,15}", t):
        _err(400, f"{nome}: telefono non valido")
    return t


def pulisci_salone(d: dict) -> dict:
    piva = re.sub(r"\D", "", str(d.get("piva") or "")) or None
    if piva and not SDI.partita_iva_valida(piva):
        _err(400, "Partita IVA del salone non valida")
    cf = _cf(d.get("codice_fiscale"))
    if cf and not SDI.codice_fiscale_valido(cf):
        _err(400, "Codice fiscale del salone non valido")
    reg = str(d.get("regime_fiscale") or "RF01").upper()
    if not re.fullmatch(r"RF(0[1-9]|1[0-9])", reg):
        _err(400, "Regime fiscale non valido (di solito RF01, ordinario)")
    return {"ragione_sociale": _t(d.get("ragione_sociale"), 80), "piva": piva, "codice_fiscale": cf,
            "regime_fiscale": reg, "indirizzo": _t(d.get("indirizzo"), 60), "civico": _t(d.get("civico"), 8),
            "cap": _cap(d.get("cap")), "comune": _t(d.get("comune"), 60), "provincia": _prov(d.get("provincia")),
            "pec": _email(d.get("pec"), "PEC"), "legale_rappresentante": _t(d.get("legale_rappresentante"), 80),
            "nome_firma": _t(d.get("nome_firma"), 60), "cognome_firma": _t(d.get("cognome_firma"), 60),
            "email_firma": _email(d.get("email_firma"), "Email di chi firma"),
            "telefono_firma": _tel(d.get("telefono_firma"), "Telefono di chi firma")}


def pulisci_acquirente(a: dict) -> dict:
    tipo = "azienda" if a.get("tipo") == "azienda" else "privato"
    cf = _cf(a.get("codice_fiscale"))
    if cf and not SDI.codice_fiscale_valido(cf):
        _err(400, "Codice fiscale dell'acquirente non valido: controllalo")
    piva = re.sub(r"\D", "", str(a.get("piva") or "")) or None
    if piva and not SDI.partita_iva_valida(piva):
        _err(400, "Partita IVA dell'acquirente non valida")
    cd = re.sub(r"[^A-Z0-9]", "", str(a.get("codice_destinatario") or "").upper()) or None
    if cd and len(cd) != 7:
        _err(400, "Il codice destinatario ha 7 caratteri")
    return {"tipo": tipo, "nome": _t(a.get("nome"), 60), "cognome": _t(a.get("cognome"), 60),
            "denominazione": _t(a.get("denominazione"), 80), "codice_fiscale": cf, "piva": piva,
            "indirizzo": _t(a.get("indirizzo"), 60), "civico": _t(a.get("civico"), 8), "cap": _cap(a.get("cap")),
            "comune": _t(a.get("comune"), 60), "provincia": _prov(a.get("provincia")),
            "documento_tipo": _t(a.get("documento_tipo"), 40), "documento_numero": _t(a.get("documento_numero"), 30),
            "documento_rilasciato_da": _t(a.get("documento_rilasciato_da"), 80),
            "documento_scadenza": _data(a.get("documento_scadenza"), "Scadenza del documento"),
            "email": _email(a.get("email"), "Email dell'acquirente"),
            "telefono": _tel(a.get("telefono"), "Telefono dell'acquirente"),
            "codice_destinatario": cd, "pec": _email(a.get("pec"), "PEC dell'acquirente")}


def pulisci_pratica(d: dict) -> tuple[dict, dict]:
    """(contratto: dati non personali, privati: acquirente, permuta, targa e telaio, da cifrare)."""
    acq = pulisci_acquirente(d.get("acquirente") or {})
    p = d.get("permuta") or {}
    perm = {"presente": bool(p.get("presente")), "marca": _t(p.get("marca"), 60), "modello": _t(p.get("modello"), 80),
            "targa": re.sub(r"[^A-Z0-9]", "", str(p.get("targa") or "").upper())[:10] or None,
            "telaio": re.sub(r"[^A-Z0-9]", "", str(p.get("telaio") or "").upper())[:17] or None,
            "km": G._intero(p.get("km"), "Km della permuta", 0, 1_500_000),
            "valore": _soldi(p.get("valore"), "Valore della permuta")}
    a = d.get("auto") or {}
    targa = re.sub(r"[^A-Z0-9]", "", str(a.get("targa") or "").upper())[:10] or None
    telaio = re.sub(r"[^A-Z0-9]", "", str(a.get("telaio") or "").upper()) or None
    if telaio and len(telaio) != 17:
        _err(400, "Il numero di telaio ha 17 caratteri")
    mesi = G._intero(d.get("garanzia_mesi"), "Durata della garanzia", 1, 60) or GARANZIA_MAX
    if acq["tipo"] == "privato" and not GARANZIA_MIN <= mesi <= GARANZIA_MAX:
        _err(400, "Per un privato la garanzia sull'usato va da 12 a 24 mesi (art. 133 Codice del Consumo)")
    pag = str(d.get("pagamento") or "") or None
    if pag and pag not in PDF.PAGAMENTI:
        _err(400, "Modalità di pagamento non valida")
    regime = "ordinaria" if d.get("regime") == "ordinaria" else "margine"
    contratto = {
        "prezzo": _soldi(d.get("prezzo"), "Prezzo", 1), "caparra": _soldi(d.get("caparra"), "Caparra o acconto"),
        "caparra_tipo": "confirmatoria" if d.get("caparra_tipo") == "confirmatoria" else "acconto",
        "pagamento": pag, "pagamento_note": _t(d.get("pagamento_note"), 200),
        "data_contratto": _data(d.get("data_contratto"), "Data del contratto"),
        "data_consegna": _data(d.get("data_consegna"), "Data di consegna"),
        "luogo_consegna": _t(d.get("luogo_consegna"), 120), "luogo_firma": _t(d.get("luogo_firma"), 60),
        "garanzia_mesi": mesi, "passaggio_carico": "venditore" if d.get("passaggio_carico") == "venditore" else "acquirente",
        "ipt_maggiorazione": float(_soldi(d.get("ipt_maggiorazione"), "Maggiorazione IPT", 0, 30) if d.get("ipt_maggiorazione") not in (None, "") else IPT_MAGGIORAZIONE_TIPICA),
        "stato_note": _t(d.get("stato_note"), 1500), "clausole_extra": _t(d.get("clausole_extra"), 3000),
        "foro": _t(d.get("foro"), 60), "regime": regime,
        "km": G._intero(a.get("km"), "Km", 0, 1_500_000), "immatricolazione": _t(a.get("immatricolazione"), 20),
    }
    tot = (contratto["caparra"] or 0) + ((perm["valore"] or 0) if perm["presente"] else 0)
    if contratto["prezzo"] and tot > contratto["prezzo"]:
        _err(400, "Caparra e permuta superano il prezzo")
    return contratto, {"acquirente": acq, "permuta": perm, "targa": targa, "telaio": telaio}


# ------------------------------------------------------------------ database
def salone_fiscale(conn, dealer_id: int) -> dict:
    """Dati fiscali del salone; se mancano, precompilati dal salone pubblico (nome, indirizzo, comune...)."""
    r = conn.execute("SELECT * FROM gestionale_pratica_saloni WHERE dealer_id=%s", (dealer_id,)).fetchone()
    if r:
        return {k: v for k, v in dict(r).items() if k not in ("dealer_id", "creato", "aggiornato")} | {"salvato": True}
    s = G._salone(conn, dealer_id) or {}
    return {"ragione_sociale": s.get("nome"), "piva": None, "codice_fiscale": None, "regime_fiscale": "RF01",
            "indirizzo": s.get("indirizzo"), "civico": None, "cap": s.get("cap"), "comune": s.get("comune"),
            "provincia": s.get("provincia"), "pec": None, "legale_rappresentante": None, "nome_firma": None,
            "cognome_firma": None, "email_firma": None, "telefono_firma": None, "salvato": False}


def _pratica(conn, dealer_id: int, auto_id: int, crea: bool = False) -> dict | None:
    r = conn.execute("SELECT * FROM gestionale_pratiche WHERE auto_id=%s AND dealer_id=%s", (auto_id, dealer_id)).fetchone()
    if r or not crea:
        return dict(r) if r else None
    conn.execute("INSERT INTO gestionale_pratiche (dealer_id, auto_id) VALUES (%s, %s) ON CONFLICT (auto_id) DO NOTHING",
                 (dealer_id, auto_id))
    conn.commit()
    r = conn.execute("SELECT * FROM gestionale_pratiche WHERE auto_id=%s AND dealer_id=%s", (auto_id, dealer_id)).fetchone()
    if not r:
        _err(404, "Auto non trovata")
    return dict(r)


def _contratto(p: dict | None) -> dict:
    c = (p or {}).get("contratto") or {}
    return json.loads(c) if isinstance(c, str) else dict(c)


def prossimo_numero(conn, dealer_id: int, cosa: str, anno: int) -> int:
    for _ in range(5000):
        r = conn.execute(
            "INSERT INTO gestionale_pratica_numeri (dealer_id, cosa, anno, ultimo) VALUES (%s, %s, %s, 1) "
            "ON CONFLICT (dealer_id, cosa, anno) DO UPDATE SET ultimo = gestionale_pratica_numeri.ultimo + 1 "
            "RETURNING ultimo", (dealer_id, cosa, anno)).fetchone()
        n = int(r["ultimo"])
        if cosa != "fattura" or not _numero_usato(conn, dealer_id, anno, n):
            break
    conn.commit()
    return n


def _numero_usato(conn, dealer_id: int, anno: int, n: int) -> bool:
    """Il numero è già di una fattura emessa fatta con un altro programma e caricata in Studio (XML o a mano)? Prima la
    fattura dell'officina usciva con lo stesso numero (doppia, scartata dallo SDI)."""
    c = conn.execute("SELECT to_regclass('studio_fatture') IS NOT NULL AS c").fetchone()
    if not c or not c["c"]:                              # un sito senza le tabelle di Studio: si numera come prima
        return False
    return bool(conn.execute("SELECT 1 FROM studio_fatture WHERE dealer_id=%s AND chiave=%s LIMIT 1",
                             (dealer_id, f"E:{n}:{anno}:F")).fetchone())


def imposta_partenza(conn, dealer_id: int, cosa: str, anno: int, prossimo: int) -> None:
    """Il prossimo numero sarà almeno `prossimo` (per continuare la numerazione del proprio programma). Mai indietro:
    due fatture con lo stesso numero sarebbero scartate."""
    conn.execute(
        "INSERT INTO gestionale_pratica_numeri (dealer_id, cosa, anno, ultimo) VALUES (%s, %s, %s, %s) "
        "ON CONFLICT (dealer_id, cosa, anno) DO UPDATE SET ultimo = GREATEST(gestionale_pratica_numeri.ultimo, EXCLUDED.ultimo)",
        (dealer_id, cosa, anno, max(0, int(prossimo) - 1)))
    conn.commit()


def documenti(conn, dealer_id: int, pratica_id: int) -> list:
    """Elenco senza contenuti (mai tutti i PDF in memoria insieme)."""
    righe = conn.execute(
        "SELECT id, tipo, nome, mime, byte, attuale, creato FROM gestionale_pratica_documenti "
        "WHERE pratica_id=%s AND dealer_id=%s ORDER BY creato DESC, id DESC", (pratica_id, dealer_id)).fetchall()
    return [{**dict(r), "titolo": TIPI_DOC.get(r["tipo"], r["tipo"]), "url": f"/api/gestionale/pratica/documento/{r['id']}"}
            for r in righe]


def salva_documento(conn, dealer_id: int, pratica_id: int, tipo: str, nome: str, mime: str, contenuto: bytes) -> int:
    conn.execute("UPDATE gestionale_pratica_documenti SET attuale=false WHERE pratica_id=%s AND dealer_id=%s AND tipo=%s",
                 (pratica_id, dealer_id, tipo))
    r = conn.execute(
        "INSERT INTO gestionale_pratica_documenti (pratica_id, dealer_id, tipo, nome, mime, contenuto, byte) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (pratica_id, dealer_id, tipo, nome, mime, contenuto, len(contenuto))).fetchone()
    # registro limitato: si tolgono le versioni vecchie più antiche
    conn.execute("DELETE FROM gestionale_pratica_documenti WHERE id IN (SELECT id FROM gestionale_pratica_documenti "
                 "WHERE pratica_id=%s AND dealer_id=%s AND NOT attuale ORDER BY creato DESC, id DESC OFFSET %s)",
                 (pratica_id, dealer_id, DOC_PER_PRATICA))
    conn.commit()
    return int(r["id"])


def _ultimo_doc(conn, dealer_id: int, pratica_id: int, tipo: str) -> dict | None:
    return conn.execute("SELECT id, nome, mime, contenuto FROM gestionale_pratica_documenti WHERE pratica_id=%s "
                        "AND dealer_id=%s AND tipo=%s AND attuale ORDER BY id DESC LIMIT 1",
                        (pratica_id, dealer_id, tipo)).fetchone()


# ------------------------------------------------------------------ dati per contratto e fattura
def dati_contratto(sal: dict, auto: dict, p: dict, privati: dict) -> dict:
    c = _contratto(p)
    acq = privati.get("acquirente") or {}
    ven = dict(sal)
    a = {"marca": auto.get("marca"), "modello": auto.get("modello"), "versione": auto.get("versione"),
         "telaio": privati.get("telaio") or auto.get("telaio"), "targa": privati.get("targa") or auto.get("targa"),
         "anno": auto.get("anno"), "km": c.get("km") if c.get("km") is not None else auto.get("km"),
         "immatricolazione": c.get("immatricolazione") or (f"{int(auto['mese']):02d}/{auto['anno']}" if auto.get("mese") and auto.get("anno") else auto.get("anno")),
         "carburante": auto.get("carburante"), "potenza_kw": auto.get("potenza_kw"), "colore": auto.get("colore")}
    prezzo = c.get("prezzo") if c.get("prezzo") is not None else auto.get("prezzo")
    regime = c.get("regime") or "margine"
    pp = promemoria_passaggio(auto.get("potenza_kw"), c.get("ipt_maggiorazione"), c.get("passaggio_carico") or "acquirente")
    return {"numero": f"{p['contratto_numero']}/{(c.get('data_contratto') or str(oggi()))[:4]}" if p.get("contratto_numero") else None,
            "data_contratto": c.get("data_contratto") or str(oggi()), "venditore": ven, "acquirente": acq, "auto": a,
            "economico": {"prezzo": prezzo, "caparra": c.get("caparra"), "caparra_tipo": c.get("caparra_tipo"),
                          "pagamento": c.get("pagamento"), "pagamento_note": c.get("pagamento_note")},
            "permuta": privati.get("permuta") or {}, "data_consegna": c.get("data_consegna"),
            "luogo_consegna": c.get("luogo_consegna"), "luogo_firma": c.get("luogo_firma"),
            "garanzia_mesi": c.get("garanzia_mesi") or GARANZIA_MAX, "passaggio_carico": c.get("passaggio_carico"),
            "costo_passaggio": pp["totale"], "stato_note": c.get("stato_note"), "clausole_extra": c.get("clausole_extra"),
            "foro": c.get("foro"), "regime": regime,
            "dicitura_iva": MODELLI.dicitura_iva(regime, c.get("data_contratto") or str(oggi()))}


def mancanze_contratto(c: dict) -> list[str]:
    out = []
    v, a, au = c["venditore"], c["acquirente"], c["auto"]
    if not v.get("ragione_sociale"):
        out.append("ragione sociale del salone")
    if not v.get("piva"):
        out.append("partita IVA del salone")
    if not (v.get("indirizzo") and v.get("comune")):
        out.append("sede del salone")
    if a.get("tipo") == "azienda":
        if not a.get("denominazione"):
            out.append("ragione sociale dell'acquirente")
        if not a.get("piva"):
            out.append("partita IVA dell'acquirente")
    else:
        if not (a.get("nome") and a.get("cognome")):
            out.append("nome e cognome dell'acquirente")
        if not a.get("codice_fiscale"):
            out.append("codice fiscale dell'acquirente")
    if not (a.get("indirizzo") and a.get("comune")):
        out.append("indirizzo dell'acquirente")
    if not au.get("telaio"):
        out.append("numero di telaio")
    if not c["economico"].get("prezzo"):
        out.append("prezzo")
    return out


def mancanze_fattura(c: dict) -> list[str]:
    out = [m for m in mancanze_contratto(c) if m not in ("numero di telaio",)]
    v, a = c["venditore"], c["acquirente"]
    if not v.get("cap"):
        out.append("CAP del salone")
    if not a.get("cap"):
        out.append("CAP dell'acquirente")
    if a.get("tipo") != "azienda" and a.get("codice_fiscale") and len(a["codice_fiscale"]) != 16:
        out.append("codice fiscale dell'acquirente (16 caratteri)")
    return out


def descrizione_veicolo(c: dict) -> str:
    a = c["auto"]
    parti = [f"Autoveicolo usato {a.get('marca') or ''} {a.get('modello') or ''} {a.get('versione') or ''}".strip()]
    if a.get("telaio"):
        parti.append(f"telaio {a['telaio']}")
    if a.get("targa"):
        parti.append(f"targa {a['targa']}")
    if a.get("immatricolazione"):
        parti.append(f"immatricolazione {a['immatricolazione']}")
    if a.get("km") not in (None, ""):
        parti.append(f"km {a['km']}")
    return ", ".join(parti)


def documento_fattura(c: dict, numero: int, anno: int, data: str) -> tuple[dict, dict, dict]:
    v, a = c["venditore"], c["acquirente"]
    cedente = {"denominazione": v.get("ragione_sociale"), "piva": v.get("piva"), "codice_fiscale": v.get("codice_fiscale"),
               "regime_fiscale": v.get("regime_fiscale") or "RF01", "indirizzo": v.get("indirizzo"),
               "civico": v.get("civico"), "cap": v.get("cap"), "comune": v.get("comune"), "provincia": v.get("provincia")}
    cess = dict(a)
    causali = []
    perm = c.get("permuta") or {}
    if perm.get("presente") and perm.get("valore"):
        causali.append(f"Parte del corrispettivo regolata con permuta di veicolo usato per EUR {perm['valore']:.2f}")
    doc = {"numero": str(numero), "anno": anno, "data": data, "regime": c.get("regime") or "margine",
           "righe": [{"descrizione": descrizione_veicolo(c), "importo": c["economico"]["prezzo"]}],
           "causale": causali, "pagamento": c["economico"].get("pagamento"),
           "progressivo": SDI.progressivo(anno, numero)}
    return cedente, cess, doc


# ------------------------------------------------------------------ risposta
def _privati(p: dict | None) -> dict:
    d = decifra((p or {}).get("acquirente_cifrato")) or {}
    return d


def _stato_json(conn, dealer_id: int, auto: dict, p: dict | None) -> dict:
    sal = salone_fiscale(conn, dealer_id)
    priv = _privati(p)
    illeggibili = bool(priv.pop("_illeggibile", False))
    c = _contratto(p)
    dati = dati_contratto(sal, auto, p or {}, priv)
    docs = documenti(conn, dealer_id, p["id"]) if p else []
    pp = promemoria_passaggio(auto.get("potenza_kw"), c.get("ipt_maggiorazione"), c.get("passaggio_carico") or "acquirente")
    return {
        "auto": {k: auto.get(k) for k in ("id", "stato", "marca", "modello", "versione", "anno", "km", "prezzo",
                                          "telaio", "targa", "potenza_kw", "venduta_il")},
        "salone": sal,
        "pratica": {"contratto": c, "acquirente": priv.get("acquirente") or {"tipo": "privato"},
                    "permuta": priv.get("permuta") or {"presente": False},
                    "targa": priv.get("targa"), "telaio": priv.get("telaio"),
                    "contratto_numero": (p or {}).get("contratto_numero"),
                    "dati_illeggibili": illeggibili},
        "firma": {"provider": (p or {}).get("firma_provider"), "stato": (p or {}).get("firma_stato"),
                  "inviata": (p or {}).get("firma_inviata"), "aggiornata": (p or {}).get("firma_aggiornata")},
        "fattura": {"regime": (p or {}).get("fattura_regime"), "numero": (p or {}).get("fattura_numero"),
                    "anno": (p or {}).get("fattura_anno"), "data": (p or {}).get("fattura_data"),
                    "sdi_provider": (p or {}).get("sdi_provider"), "sdi_stato": (p or {}).get("sdi_stato"),
                    "sdi_inviata": (p or {}).get("sdi_inviata"), "dicitura_margine": SDI.DICITURA_MARGINE},
        "documenti": docs,
        "passaggio": pp,
        "mancano": {"contratto": mancanze_contratto(dati), "fattura": mancanze_fattura(dati)},
        "fornitori": {"firma": FIRMA.provider_attivo(), "sdi": SDI.provider_attivo()},
        "nota_legale": PDF.NOTA_LEGALE,
        "nota_fiscale": "Regime del margine o IVA ordinaria: la scelta dipende da come hai comprato l'auto. In caso di "
                        "dubbio chiedi al tuo commercialista prima di emettere la fattura.",
    }


def _auto(conn, dealer_id: int, auto_id: int) -> dict:
    return dict(G._mia(conn, dealer_id, auto_id))


# ------------------------------------------------------------------ API
def stato_pratica(request: Request):
    """GET /api/gestionale/auto/<id>/pratica"""
    u = G._utente(request)
    aid = int(request.path_params["id"])
    with _app().connect() as conn:
        auto = _auto(conn, u["id"], aid)
        p = _pratica(conn, u["id"], aid)
        out = _stato_json(conn, u["id"], auto, p)
    return _app().jsonify(out)


async def salva_pratica(request: Request):
    """PUT /api/gestionale/auto/<id>/pratica: dati del contratto (acquirente cifrato)."""
    u = G._utente(request)
    aid = int(request.path_params["id"])
    data = await _app().body(request)
    contratto, privati = pulisci_pratica(data)
    with _app().connect() as conn:
        auto = _auto(conn, u["id"], aid)
        p = _pratica(conn, u["id"], aid, crea=True)
        if p.get("sdi_stato") in ("inviata", "consegnata", "mancata_consegna") and \
                (_contratto(p).get("prezzo") != contratto["prezzo"] or _contratto(p).get("regime") != contratto["regime"]):
            _err(409, "La fattura è già stata inviata allo SDI: prezzo e regime non si cambiano più (serve una nota di credito)")
        conn.execute("UPDATE gestionale_pratiche SET contratto=%s, acquirente_cifrato=%s, aggiornato=now() "
                     "WHERE id=%s AND dealer_id=%s",
                     (json.dumps(contratto, ensure_ascii=False), cifra(privati), p["id"], u["id"]))
        conn.commit()
        p = _pratica(conn, u["id"], aid)
        out = _stato_json(conn, u["id"], auto, p)
    log.info("PRATICA salvata: commerciante %s, auto %s", u["id"], aid)
    return _app().jsonify(out)


async def salva_salone(request: Request):
    """PUT /api/gestionale/pratica/salone: dati fiscali del salone (+ numero di partenza delle fatture)."""
    u = G._utente(request)
    data = await _app().body(request)
    v = pulisci_salone(data)
    partenza = G._intero(data.get("fattura_prossimo"), "Prossimo numero di fattura", 1, 999_999)
    with _app().connect() as conn:
        col = list(v)
        conn.execute(
            f"INSERT INTO gestionale_pratica_saloni (dealer_id, {', '.join(col)}) VALUES (%s, {', '.join(['%s'] * len(col))}) "
            f"ON CONFLICT (dealer_id) DO UPDATE SET {', '.join(f'{k}=EXCLUDED.{k}' for k in col)}, aggiornato=now()",
            [u["id"]] + [v[k] for k in col])
        conn.commit()
        if partenza:
            imposta_partenza(conn, u["id"], "fattura", oggi().year, partenza)
        sal = salone_fiscale(conn, u["id"])
    return _app().jsonify({"salone": sal})


def _richiesta_pratica(conn, u, aid):
    auto = _auto(conn, u["id"], aid)
    p = _pratica(conn, u["id"], aid)
    if not p:
        _err(400, "Prima compila e salva i dati del contratto")
    from . import studio_societa as SOC                       # 30/12: mai un contratto o una fattura con la partita IVA dell'altra società
    altra = SOC.altrui(conn, u["id"], aid)
    if altra:
        _err(409, f"Quest'auto è di {altra}: qui contratti e fatture escono con i dati dell'altra società. Falla da Aruba con l'account di {altra}")
    priv = _privati(p)
    if priv.get("_illeggibile"):
        _err(409, "I dati dell'acquirente non sono più leggibili: riscrivili e salva")
    return auto, p, dati_contratto(salone_fiscale(conn, u["id"]), auto, p, priv)


def _nome_contratto(c: dict) -> str:
    """contratto-7-2026-Fiat-Panda-Rossi.pdf: due contratti si distinguono già dal nome."""
    from . import carte_modelli as CM
    from .jarvis2_documenti import nome_pulito
    auto, a = c.get("auto") or {}, c.get("acquirente") or {}
    chi = a.get("cognome") or CM.nome_di(a)
    return nome_pulito(" ".join(str(x) for x in ("contratto", c["numero"], auto.get("marca"), auto.get("modello"), chi) if x)[:90] + ".pdf")


def genera_contratto(request: Request):
    """POST /api/gestionale/auto/<id>/pratica/contratto: PDF da firmare (numero progressivo alla prima volta)."""
    u = G._utente(request)
    aid = int(request.path_params["id"])
    with _app().connect() as conn:
        auto, p, c = _richiesta_pratica(conn, u, aid)
        manca = mancanze_contratto(c)
        if manca:
            _err(400, "Per il contratto manca: " + ", ".join(manca))
        if p.get("firma_stato") in ("firmato", "inviato"):
            _err(409, "Il contratto è già firmato o in firma: non si rigenera")
        if not p.get("contratto_numero"):
            anno = int((c["data_contratto"] or str(oggi()))[:4])
            n = prossimo_numero(conn, u["id"], "contratto", anno)
            conn.execute("UPDATE gestionale_pratiche SET contratto_numero=%s WHERE id=%s AND dealer_id=%s", (n, p["id"], u["id"]))
            conn.commit()
            p["contratto_numero"] = n
            c = dati_contratto(salone_fiscale(conn, u["id"]), auto, p, _privati(p))
        pdf, firme = PDF.contratto_pdf(c)
        contratto = _contratto(p)
        contratto["firme"] = firme
        conn.execute("UPDATE gestionale_pratiche SET contratto=%s, firma_stato=NULL, firma_id=NULL, firma_provider=NULL, "
                     "aggiornato=now() WHERE id=%s AND dealer_id=%s",
                     (json.dumps(contratto, ensure_ascii=False), p["id"], u["id"]))
        did = salva_documento(conn, u["id"], p["id"], "contratto", _nome_contratto(c),
                              "application/pdf", pdf)
        out = _stato_json(conn, u["id"], auto, _pratica(conn, u["id"], aid))
    log.info("PRATICA contratto generato: commerciante %s, auto %s, documento %s, %d byte", u["id"], aid, did, len(pdf))
    return _app().jsonify(out)


def firmatari(c: dict, firme: list) -> list:
    v, a = c["venditore"], c["acquirente"]
    campi = {}
    for f in firme or []:
        chi = "acquirente" if f["ruolo"].startswith("acquirente") else f["ruolo"]
        campi.setdefault(chi, []).append(f)
    return [{"ruolo": "venditore", "nome": v.get("nome_firma"), "cognome": v.get("cognome_firma"),
             "email": v.get("email_firma"), "telefono": v.get("telefono_firma"), "campi": campi.get("venditore")},
            {"ruolo": "acquirente", "nome": a.get("nome"), "cognome": a.get("cognome"), "email": a.get("email"),
             "telefono": a.get("telefono"), "campi": campi.get("acquirente")}]


def invia_firma(request: Request):
    """POST /api/gestionale/auto/<id>/pratica/firma: invio del contratto alla firma elettronica (OTP SMS o email)."""
    u = G._utente(request)
    aid = int(request.path_params["id"])
    if not FIRMA.provider_attivo():
        _err(400, "Firma elettronica non attiva: scarica il contratto, fallo firmare a mano e carica la scansione")
    with _app().connect() as conn:
        auto, p, c = _richiesta_pratica(conn, u, aid)
        doc = _ultimo_doc(conn, u["id"], p["id"], "contratto")
        if not doc:
            _err(400, "Prima prepara il contratto")
        if p.get("firma_stato") in ("inviato", "firmato"):
            _err(409, "Il contratto è già stato inviato alla firma")
        pdf = G._bytes(doc["contenuto"])
        try:
            r = FIRMA.invia(pdf, firmatari(c, _contratto(p).get("firme")), nome=f"Contratto {c['numero'] or ''}".strip())
        except FIRMA.Errore as e:
            _err(e.status if e.status in (400, 409) else 502, e.motivo)
        conn.execute("UPDATE gestionale_pratiche SET firma_provider=%s, firma_id=%s, firma_stato='inviato', "
                     "firma_inviata=now(), firma_aggiornata=now(), aggiornato=now() WHERE id=%s AND dealer_id=%s",
                     (r["provider"], r["id"], p["id"], u["id"]))
        conn.commit()
        out = _stato_json(conn, u["id"], auto, _pratica(conn, u["id"], aid))
    return _app().jsonify(out)


def aggiorna_firma_pratica(conn, p: dict) -> str | None:
    """Rilegge lo stato dal fornitore; se firmato scarica e salva il PDF firmato. Ritorna lo stato."""
    if not p.get("firma_id") or p.get("firma_provider") in (None, "mano"):
        return p.get("firma_stato")
    st = FIRMA.stato(p["firma_id"], provider=p["firma_provider"])["stato"]
    if st == "firmato" and p.get("firma_stato") != "firmato":
        pdf = FIRMA.scarica_firmato(p["firma_id"], provider=p["firma_provider"])
        salva_documento(conn, p["dealer_id"], p["id"], "contratto_firmato",
                        f"contratto-firmato-{p.get('contratto_numero') or p['id']}.pdf", "application/pdf", pdf)
    conn.execute("UPDATE gestionale_pratiche SET firma_stato=%s, firma_aggiornata=now() WHERE id=%s AND dealer_id=%s",
                 (st, p["id"], p["dealer_id"]))
    conn.commit()
    log.info("PRATICA firma: pratica %s, stato %s", p["id"], st)
    return st


def aggiorna_firma(request: Request):
    """POST /api/gestionale/auto/<id>/pratica/firma/aggiorna"""
    u = G._utente(request)
    aid = int(request.path_params["id"])
    with _app().connect() as conn:
        auto = _auto(conn, u["id"], aid)
        p = _pratica(conn, u["id"], aid)
        if not p or not p.get("firma_id"):
            _err(400, "Il contratto non è stato inviato alla firma")
        try:
            aggiorna_firma_pratica(conn, p)
        except FIRMA.Errore as e:
            _err(502, e.motivo)
        out = _stato_json(conn, u["id"], auto, _pratica(conn, u["id"], aid))
    return _app().jsonify(out)


async def webhook_firma(request: Request):
    """POST /api/gestionale/pratica/firma/webhook (Yousign). Non ci si fida del contenuto: si prende solo l'id della
    richiesta e si rilegge lo stato dalla API con la nostra chiave. Risponde sempre 200 (niente informazioni)."""
    try:
        data = await request.json()
    except Exception:
        return _app().jsonify({"ok": True})
    rid = str((((data or {}).get("data") or {}).get("signature_request") or {}).get("id") or "")[:80]
    if not re.fullmatch(r"[A-Za-z0-9_-]{6,80}", rid):
        return _app().jsonify({"ok": True})

    def lavoro():
        with _app().connect() as conn:
            p = conn.execute("SELECT * FROM gestionale_pratiche WHERE firma_id=%s", (rid,)).fetchone()
            if p:
                try:
                    aggiorna_firma_pratica(conn, dict(p))
                except FIRMA.Errore as e:
                    log.warning("PRATICA webhook firma: pratica %s, %s", p["id"], e.motivo)
    await run_in_threadpool(lavoro)
    return _app().jsonify({"ok": True})


async def carica_firmato(request: Request):
    """POST /api/gestionale/auto/<id>/pratica/firmato {"file": data URL}: scansione del contratto firmato a mano."""
    u = G._utente(request)
    aid = int(request.path_params["id"])
    data = await _app().body(request)
    s = str(data.get("file") or "")
    m = re.match(r"data:(application/pdf|image/jpeg|image/png);base64,", s)
    if not m:
        _err(400, "Carica un PDF o una foto (JPG, PNG) del contratto firmato")
    try:
        raw = base64.b64decode(s[m.end():], validate=False)
    except Exception:
        _err(400, "File non leggibile")
    if not raw or len(raw) > DOC_BYTE_MAX:
        _err(400, "File troppo grande: al massimo 8 MB")
    mime = m.group(1)
    if (mime == "application/pdf" and raw[:4] != b"%PDF") or (mime == "image/jpeg" and raw[:2] != b"\xff\xd8") \
            or (mime == "image/png" and raw[:8] != b"\x89PNG\r\n\x1a\n"):
        _err(400, "Il file non corrisponde al tipo dichiarato")
    est = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png"}[mime]
    with _app().connect() as conn:
        auto = _auto(conn, u["id"], aid)
        p = _pratica(conn, u["id"], aid, crea=True)
        salva_documento(conn, u["id"], p["id"], "contratto_firmato",
                        f"contratto-firmato-{p.get('contratto_numero') or p['id']}.{est}", mime, raw)
        conn.execute("UPDATE gestionale_pratiche SET firma_provider='mano', firma_stato='firmato', firma_aggiornata=now(), "
                     "aggiornato=now() WHERE id=%s AND dealer_id=%s", (p["id"], u["id"]))
        conn.commit()
        out = _stato_json(conn, u["id"], auto, _pratica(conn, u["id"], aid))
    log.info("PRATICA firmato a mano caricato: commerciante %s, auto %s, %d byte", u["id"], aid, len(raw))
    return _app().jsonify(out)


def genera_fattura(request: Request):
    """POST /api/gestionale/auto/<id>/pratica/fattura: XML FatturaPA (numero progressivo alla prima volta)."""
    u = G._utente(request)
    aid = int(request.path_params["id"])
    with _app().connect() as conn:
        auto, p, c = _richiesta_pratica(conn, u, aid)
        manca = mancanze_fattura(c)
        if manca:
            _err(400, "Per la fattura manca: " + ", ".join(manca))
        if p.get("sdi_stato") in ("inviata", "consegnata", "mancata_consegna"):
            _err(409, "La fattura è già stata inviata allo SDI")
        if p.get("fattura_numero"):
            anno, numero = int(p["fattura_anno"]), int(p["fattura_numero"])
        else:
            anno = oggi().year
            numero = prossimo_numero(conn, u["id"], "fattura", anno)
        data_f = str(oggi())
        ced, cess, doc = documento_fattura(c, numero, anno, data_f)
        xml, nome = SDI.genera_xml(ced, cess, doc)
        errori = SDI.valida_struttura(xml)
        if errori:
            log.warning("PRATICA fattura non valida: commerciante %s, auto %s, %d errori", u["id"], aid, len(errori))
            _err(400, "La fattura non supera i controlli: " + "; ".join(errori[:3]))
        conn.execute("UPDATE gestionale_pratiche SET fattura_regime=%s, fattura_anno=%s, fattura_numero=%s, "
                     "fattura_data=%s, sdi_stato=NULL, sdi_id=NULL, sdi_provider=NULL, aggiornato=now() "
                     "WHERE id=%s AND dealer_id=%s", (doc["regime"], anno, numero, data_f, p["id"], u["id"]))
        conn.commit()
        salva_documento(conn, u["id"], p["id"], "fattura_xml", nome, "application/xml", xml.encode())
        out = _stato_json(conn, u["id"], auto, _pratica(conn, u["id"], aid))
    log.info("PRATICA fattura generata: commerciante %s, auto %s, numero %s/%s, regime %s", u["id"], aid, numero, anno,
             doc["regime"])
    return _app().jsonify(out)


def invia_fattura(request: Request):
    """POST /api/gestionale/auto/<id>/pratica/fattura/invia: invio allo SDI tramite il fornitore."""
    u = G._utente(request)
    aid = int(request.path_params["id"])
    if not SDI.provider_attivo():
        _err(400, "Invio allo SDI non attivo: scarica l'XML e caricalo nel tuo programma di fatturazione")
    with _app().connect() as conn:
        auto = _auto(conn, u["id"], aid)
        p = _pratica(conn, u["id"], aid)
        doc = _ultimo_doc(conn, u["id"], p["id"], "fattura_xml") if p else None
        if not doc:
            _err(400, "Prima prepara la fattura")
        if p.get("sdi_stato") in ("inviata", "consegnata", "mancata_consegna"):
            _err(409, "La fattura è già stata inviata allo SDI")
        try:
            r = SDI.invia(G._bytes(doc["contenuto"]).decode())
        except SDI.Errore as e:
            _err(e.status if e.status in (400, 409) else 502, e.motivo)
        conn.execute("UPDATE gestionale_pratiche SET sdi_provider=%s, sdi_id=%s, sdi_stato=%s, sdi_inviata=now(), "
                     "sdi_aggiornata=now(), aggiornato=now() WHERE id=%s AND dealer_id=%s",
                     (r["provider"], r["id"], r["stato"], p["id"], u["id"]))
        conn.commit()
        out = _stato_json(conn, u["id"], auto, _pratica(conn, u["id"], aid))
    return _app().jsonify(out)


def aggiorna_fattura(request: Request):
    """POST /api/gestionale/auto/<id>/pratica/fattura/aggiorna: esito dello SDI (ricevuta nei documenti)."""
    u = G._utente(request)
    aid = int(request.path_params["id"])
    with _app().connect() as conn:
        auto = _auto(conn, u["id"], aid)
        p = _pratica(conn, u["id"], aid)
        if not p or not p.get("sdi_id"):
            _err(400, "La fattura non è stata inviata allo SDI")
        try:
            r = SDI.stato(p["sdi_id"], provider=p["sdi_provider"])
        except SDI.Errore as e:
            _err(502, e.motivo)
        if r.get("ricevuta") and r["stato"] != p.get("sdi_stato"):
            salva_documento(conn, u["id"], p["id"], "ricevuta_sdi", r.get("nome_ricevuta") or "ricevuta-sdi.xml",
                            "application/xml", r["ricevuta"])
        conn.execute("UPDATE gestionale_pratiche SET sdi_stato=%s, sdi_aggiornata=now() WHERE id=%s AND dealer_id=%s",
                     (r["stato"], p["id"], u["id"]))
        conn.commit()
        out = _stato_json(conn, u["id"], auto, _pratica(conn, u["id"], aid))
    log.info("PRATICA esito SDI: commerciante %s, auto %s, stato %s", u["id"], aid, r["stato"])
    return _app().jsonify(out)


def scarica_documento(request: Request):
    """GET /api/gestionale/pratica/documento/<id>[?inline=1]: un documento alla volta, solo del proprietario."""
    u = G._utente(request)
    did = int(request.path_params["id"])
    with _app().connect() as conn:
        r = conn.execute("SELECT nome, mime, contenuto FROM gestionale_pratica_documenti WHERE id=%s AND dealer_id=%s",
                         (did, u["id"])).fetchone()
    if not r:
        _err(404, "Documento non trovato")
    modo = "inline" if request.query_params.get("inline") == "1" else "attachment"
    nome = re.sub(r"[^A-Za-z0-9._-]", "_", r["nome"])[:120]
    return Response(G._bytes(r["contenuto"]), media_type=r["mime"],
                    headers={"Content-Disposition": f'{modo}; filename="{nome}"', "Cache-Control": "private, no-store",
                             "X-Robots-Tag": "noindex, nofollow", "X-Content-Type-Options": "nosniff"})


def calcola_ipt(request: Request):
    """GET /api/gestionale/pratica/ipt?kw=&maggiorazione="""
    G._utente(request)
    q = request.query_params
    return _app().jsonify(promemoria_passaggio(q.get("kw"), q.get("maggiorazione"), q.get("carico") or "acquirente"))


def salone_get(request: Request):
    u = G._utente(request)
    with _app().connect() as conn:
        sal = salone_fiscale(conn, u["id"])
        r = conn.execute("SELECT ultimo FROM gestionale_pratica_numeri WHERE dealer_id=%s AND cosa='fattura' AND anno=%s",
                         (u["id"], oggi().year)).fetchone()
    return _app().jsonify({"salone": sal, "fattura_prossimo": (int(r["ultimo"]) if r else 0) + 1})


ROTTE = [
    Route("/api/gestionale/pratica/salone", salone_get, methods=["GET"]),
    Route("/api/gestionale/pratica/salone", salva_salone, methods=["PUT"]),
    Route("/api/gestionale/pratica/ipt", calcola_ipt),
    Route("/api/gestionale/pratica/documento/{id:int}", scarica_documento),
    Route("/api/gestionale/pratica/firma/webhook", webhook_firma, methods=["POST"]),
    Route("/api/gestionale/auto/{id:int}/pratica", stato_pratica, methods=["GET"]),
    Route("/api/gestionale/auto/{id:int}/pratica", salva_pratica, methods=["PUT"]),
    Route("/api/gestionale/auto/{id:int}/pratica/contratto", genera_contratto, methods=["POST"]),
    Route("/api/gestionale/auto/{id:int}/pratica/firma", invia_firma, methods=["POST"]),
    Route("/api/gestionale/auto/{id:int}/pratica/firma/aggiorna", aggiorna_firma, methods=["POST"]),
    Route("/api/gestionale/auto/{id:int}/pratica/firmato", carica_firmato, methods=["POST"]),
    Route("/api/gestionale/auto/{id:int}/pratica/fattura", genera_fattura, methods=["POST"]),
    Route("/api/gestionale/auto/{id:int}/pratica/fattura/invia", invia_fattura, methods=["POST"]),
    Route("/api/gestionale/auto/{id:int}/pratica/fattura/aggiorna", aggiorna_fattura, methods=["POST"]),
]

# le rotte entrano in quelle del gestionale (app.py le monta con *gestionale.ROTTE), come l'inserimento automatico
if not any(getattr(r, "endpoint", None) is stato_pratica for r in G.ROTTE):
    G.ROTTE.extend(ROTTE)
