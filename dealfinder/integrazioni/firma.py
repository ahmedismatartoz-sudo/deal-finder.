"""Firma elettronica dei contratti di vendita del gestionale (29/11, servizio "Pratica completa").

    invia(pdf, firmatari, nome="Contratto", provider=None) -> {"provider", "id", "stato", "firmatari"}
    stato(id_richiesta, provider=None)                     -> {"stato": inviato|firmato|rifiutato|scaduto|annullato}
    scarica_firmato(id_richiesta, provider=None)           -> bytes PDF firmato

`firmatari` = [{"nome", "cognome", "email", "telefono" (facoltativo, +39...), "campo": {"pagina", "x", "y", "larghezza",
"altezza"}} (o "campi": [...] se firma in più punti)]: "campo" è il riquadro della firma nel PDF (lo restituisce
il generatore del contratto), coordinate in punti dall'ANGOLO IN ALTO A SINISTRA della pagina (come le vuole Yousign).

Fornitori: una sola chiave, FIRMA_API_KEY (il servizio web è al limite di variabili: nessuna variabile in più). Il
fornitore si deduce dalla chiave, come FOTO_AI_KEY in foto_ai.py:
  "yousign:<chiave>"            → Yousign produzione (https://api.yousign.app/v3)
  "yousign-sandbox:<chiave>"    → Yousign sandbox (https://api-sandbox.yousign.app/v3), per le prove
  "finto"                       → finto (prove locali e test: nessuna rete)
  qualsiasi altra chiave        → Yousign produzione
Senza chiave: nessun invio, il commerciante scarica il PDF, lo fa firmare a mano e (se vuole) carica la scansione.

Yousign API v3 (lette il 29/11 su developers.yousign.com, ora developers.youtrust.com):
  POST /signature_requests                         {"name", "delivery_mode": "email", "timezone": "Europe/Rome"}
  POST /signature_requests/{id}/documents          multipart: file (PDF), nature=signable_document
  POST /signature_requests/{id}/signers            {"info": {first_name, last_name, email, phone_number, locale},
                                                    "signature_level": "electronic_signature",
                                                    "signature_authentication_mode": "otp_sms" | "otp_email",
                                                    "fields": [{"document_id", "type": "signature", "page", "x", "y",
                                                                "width", "height"}]}
  POST /signature_requests/{id}/activate           (manda le email ai firmatari)
  GET  /signature_requests/{id}                    status: draft | ongoing | done | declined | expired | canceled ...
  GET  /signature_requests/{id}/documents/download (PDF firmato; con più documenti uno zip)
  Autenticazione: header "Authorization: Bearer <chiave>".
  Webhook (configurato nel pannello Yousign, non con una variabile): eventi signature_request.done, signer.done,
  signature_request.declined, signature_request.expired. Il gestionale NON si fida del contenuto del webhook (servirebbe
  un segreto in più per verificarne la firma): lo usa solo come avviso e rilegge lo stato con GET dalla API.
  OTP: otp_sms richiede il telefono; senza telefono si usa otp_email.
DA VERIFICARE alla prima prova vera (sandbox): che "locale": "it" sia accettato; che x/y/width/height dei campi siano in
punti dall'alto a sinistra (altrimenti correggere _campo); che con un solo documento download restituisca il PDF e non
uno zip; i costi per firma con OTP SMS.

Dati personali (nomi, email, telefoni dei firmatari): mai nei log. Nei log solo fornitore, id della richiesta, esito.
"""
from __future__ import annotations

import logging
import os
import secrets
import threading

log = logging.getLogger("gestionale.firma")

TIMEOUT_S = 60
STATI = ("inviato", "firmato", "rifiutato", "scaduto", "annullato")
BASI = {"yousign": "https://api.yousign.app/v3", "yousign-sandbox": "https://api-sandbox.yousign.app/v3"}


class Errore(Exception):
    def __init__(self, motivo: str, status: int | None = None):
        super().__init__(motivo)
        self.motivo, self.status = motivo, status


def _chiave() -> str:
    return (os.environ.get("FIRMA_API_KEY") or "").strip()


def provider_da_chiave(chiave: str | None) -> tuple[str | None, str]:
    """(nome del fornitore, chiave senza prefisso) dalla forma della chiave."""
    k = (chiave or "").strip()
    if not k:
        return None, ""
    if k == "finto":
        return "finto", ""
    for nome in ("yousign-sandbox", "yousign", "finto"):
        if k.lower().startswith(nome + ":"):
            return nome, k[len(nome) + 1:].strip()
    return "yousign", k


def provider_attivo() -> str | None:
    """Nome del fornitore attivo o None (senza chiave: si firma a mano)."""
    return provider_da_chiave(_chiave())[0]


def controlla_firmatari(firmatari: list) -> list[str]:
    """Problemi che impediscono l'invio (in italiano, senza ripetere i dati)."""
    out = []
    if not firmatari:
        return ["Nessun firmatario"]
    for i, f in enumerate(firmatari, 1):
        chi = f.get("ruolo") or f"firmatario {i}"
        if not (f.get("nome") and f.get("cognome")):
            out.append(f"Manca nome o cognome del {chi}")
        if not f.get("email") or "@" not in str(f.get("email")):
            out.append(f"Manca l'email del {chi} (serve per ricevere il link di firma)")
        if not (f.get("campi") or f.get("campo")):
            out.append(f"Manca il riquadro della firma del {chi}")
    return out


# ------------------------------------------------------------------ fornitori
class FintoProvider:
    """Per i test e le prove locali: nessuna rete. firma(id) simula la firma di tutti i firmatari."""
    nome = "finto"

    def __init__(self):
        self.richieste: dict = {}
        self._lock = threading.Lock()

    def invia(self, pdf: bytes, firmatari: list, nome: str) -> dict:
        rid = "finto_" + secrets.token_hex(6)
        with self._lock:
            self.richieste[rid] = {"pdf": pdf, "n": len(firmatari), "stato": "inviato", "nome": nome}
        return {"id": rid, "stato": "inviato"}

    def firma(self, rid: str) -> None:
        self.richieste[rid]["stato"] = "firmato"

    def rifiuta(self, rid: str) -> None:
        self.richieste[rid]["stato"] = "rifiutato"

    def stato(self, rid: str) -> dict:
        r = self.richieste.get(rid)
        if not r:
            raise Errore("Richiesta di firma non trovata", 404)
        return {"stato": r["stato"]}

    def scarica_firmato(self, rid: str) -> bytes:
        r = self.richieste.get(rid)
        if not r or r["stato"] != "firmato":
            raise Errore("Documento non ancora firmato", 409)
        # stesso PDF con un segno in coda (un commento dopo %%EOF: il file resta un PDF valido)
        return r["pdf"] + b"\n% FIRMATO (finto) " + rid.encode() + b"\n"


_STATO_YOUSIGN = {"draft": "inviato", "ongoing": "inviato", "approval": "inviato", "done": "firmato",
                  "declined": "rifiutato", "expired": "scaduto", "canceled": "annullato", "deleted": "annullato",
                  "rejected": "rifiutato"}


class YousignProvider:
    def __init__(self, chiave: str, base: str = BASI["yousign"], client=None):
        self.chiave, self.base, self._client = chiave, base.rstrip("/"), client
        self.nome = "yousign-sandbox" if "sandbox" in base else "yousign"

    def _http(self):
        if self._client is None:
            import httpx
            self._client = httpx.Client(timeout=TIMEOUT_S)
        return self._client

    def _req(self, metodo: str, percorso: str, **kw):
        h = {"Authorization": f"Bearer {self.chiave}"}
        try:
            r = self._http().request(metodo, self.base + percorso, headers=h, **kw)
        except Exception as e:                      # rete: mai il corpo della richiesta nei messaggi
            raise Errore(f"Yousign non raggiungibile ({type(e).__name__})") from None
        if r.status_code >= 400:
            raise Errore(f"Yousign ha risposto {r.status_code}", r.status_code)
        return r

    @staticmethod
    def _campo(c: dict, doc_id: str) -> dict:
        return {"document_id": doc_id, "type": "signature", "page": int(c.get("pagina") or 1),
                "x": int(c.get("x") or 0), "y": int(c.get("y") or 0),
                "width": int(c.get("larghezza") or 180), "height": int(c.get("altezza") or 60)}

    def invia(self, pdf: bytes, firmatari: list, nome: str) -> dict:
        sr = self._req("POST", "/signature_requests",
                       json={"name": nome[:120], "delivery_mode": "email", "timezone": "Europe/Rome"}).json()
        rid = sr["id"]
        doc = self._req("POST", f"/signature_requests/{rid}/documents",
                        files={"file": ("contratto.pdf", pdf, "application/pdf")},
                        data={"nature": "signable_document"}).json()
        for f in firmatari:
            tel = (f.get("telefono") or "").replace(" ", "")
            info = {"first_name": f["nome"], "last_name": f["cognome"], "email": f["email"], "locale": "it"}
            if tel:
                info["phone_number"] = tel
            self._req("POST", f"/signature_requests/{rid}/signers", json={
                "info": info, "signature_level": "electronic_signature",
                "signature_authentication_mode": "otp_sms" if tel else "otp_email",
                "fields": [self._campo(c, doc["id"]) for c in (f.get("campi") or [f["campo"]])]})
        self._req("POST", f"/signature_requests/{rid}/activate")
        return {"id": rid, "stato": "inviato"}

    def stato(self, rid: str) -> dict:
        r = self._req("GET", f"/signature_requests/{rid}").json()
        return {"stato": _STATO_YOUSIGN.get(str(r.get("status") or ""), "inviato")}

    def scarica_firmato(self, rid: str) -> bytes:
        r = self._req("GET", f"/signature_requests/{rid}/documents/download")
        dati = r.content
        if dati[:2] == b"PK":                       # più documenti: zip, si prende il primo PDF
            import io
            import zipfile
            with zipfile.ZipFile(io.BytesIO(dati)) as z:
                for n in z.namelist():
                    if n.lower().endswith(".pdf"):
                        return z.read(n)
            raise Errore("Nessun PDF firmato nella risposta di Yousign")
        if dati[:4] != b"%PDF":
            raise Errore("Yousign non ha restituito un PDF")
        return dati


_FINTO = FintoProvider()          # uno solo per processo: lo stato delle richieste finte resta tra le chiamate


def fornitore(provider=None):
    """L'oggetto fornitore: quello passato (test), o quello della chiave. None senza chiave."""
    if provider is not None and not isinstance(provider, str):
        return provider
    nome, k = provider_da_chiave(_chiave()) if provider is None else (provider, provider_da_chiave(_chiave())[1])
    if nome is None:
        return None
    if nome == "finto":
        return _FINTO
    return YousignProvider(k, BASI.get(nome, BASI["yousign"]))


def invia(pdf: bytes, firmatari: list, nome: str = "Contratto di vendita", provider=None) -> dict:
    if not pdf or pdf[:4] != b"%PDF":
        raise Errore("Il documento da firmare non è un PDF")
    p = fornitore(provider)
    if p is None:
        raise Errore("Firma elettronica non attiva: scarica il PDF e fallo firmare a mano", 400)
    problemi = controlla_firmatari(firmatari)
    if problemi:
        raise Errore("; ".join(problemi), 400)
    r = p.invia(pdf, firmatari, nome)
    log.info("FIRMA inviata: fornitore %s, richiesta %s, firmatari %d", p.nome, r["id"], len(firmatari))
    return {"provider": p.nome, "id": r["id"], "stato": r["stato"], "firmatari": len(firmatari)}


def stato(id_richiesta: str, provider=None) -> dict:
    p = fornitore(provider)
    if p is None:
        raise Errore("Firma elettronica non attiva", 400)
    return p.stato(id_richiesta)


def scarica_firmato(id_richiesta: str, provider=None) -> bytes:
    p = fornitore(provider)
    if p is None:
        raise Errore("Firma elettronica non attiva", 400)
    return p.scarica_firmato(id_richiesta)
