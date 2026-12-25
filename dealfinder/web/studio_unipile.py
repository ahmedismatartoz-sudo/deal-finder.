"""Skovo Studio, Posta con la casella del salone collegata tramite Unipile (13/12): Gmail, Outlook e IMAP (Aruba, Libero...).

Il salone fa solo: Studio -> Posta -> «Collega email» -> sceglie la casella sulla pagina di Unipile -> Consenti.
Unipile (servizio esterno con l'app Google già verificata) legge la casella e ci manda ogni email nuova; Studio la mette
in Posta (studio_posta.ricevi: riassunto, «cosa ha capito», azioni interne reversibili, bozza) come Gmail e Bird, e la
risposta parte DALLA CASELLA DEL SALONE nello stesso filo (reply_to) SOLO con il tocco «Invia» + «Sì» (o il «sì» a
Jarvis, anche dentro un piano): niente parte mai da solo, e ogni messaggio si risponde una volta sola (studio_posta_invii,
più l'intestazione Idempotency-Key verso Unipile per i ritentativi dopo un errore di rete).

API di Unipile usate (developer.unipile.com), tutte con l'intestazione X-API-KEY su https://<DSN>:
  POST   /api/v1/hosted/accounts/link   link "hosted" (type create|reconnect, providers, api_url, expiresOn, notify_url,
                                        name, success_redirect_url, failure_redirect_url) -> {"object", "url"}
         notify_url riceve {"status": "CREATION_SUCCESS"|"RECONNECTED", "account_id", "name"}
  GET    /api/v1/accounts?limit=1       «Prova» (sola lettura)
  GET    /api/v1/accounts/{id}          l'indirizzo della casella (connection_params.mail.username | imap_user)
  DELETE /api/v1/accounts/{id}          «Scollega» (anche lato Unipile)
  GET/POST/DELETE /api/v1/webhooks      il webhook source=email, events=[mail_received], con l'intestazione segreta
                                        Unipile-Auth (headers [{key, value}]): lo registra da sé «Prova» o il primo «Collega»
  GET    /api/v1/emails/{id}?account_id=...                 corpo dell'email se il webhook non lo porta
  GET    /api/v1/emails/{id}/attachments/{att}?account_id=  allegati (byte grezzi)
  POST   /api/v1/emails (multipart: account_id, to, subject, body, reply_to) + Idempotency-Key   l'invio

Sicurezza:
  * il collegamento si attiva solo con DUE conferme: Unipile (notify_url firmata + name firmato con un nonce monouso
    del salone, mai indovinabile) e il browser del titolare che torna su Studio con il suo accesso e il cookie del link.
    Un link girato a un altro non collega la sua casella al salone sbagliato: senza la seconda conferma l'account si
    cancella anche su Unipile (controllo di pulizia).
  * webhook: intestazione Unipile-Auth = UNIPILE_WEBHOOK_SECRET (se manca, un segreto ricavato da SECRET_KEY), confronto
    a tempo costante; account_id -> salone; doppioni scartati; le email scritte dal salone stesso non sono richieste nuove.
  * nei log solo id e conteggi: mai testi, nomi o indirizzi. La chiave di Unipile va SOLO a *.unipile.com.
UNIPILE v2 (14/12, strada principale: dashboardv2.unipile.com, niente DSN). Base https://api.unipile.com/v2, stessa
intestazione X-API-KEY. Si usa la v2 quando UNIPILE_DSN manca o la chiave ha la forma v2 (xxxx.app_...). Serve una
SERVICE KEY: solo lei può creare i webhook (una Account key no). Differenze, tutte dalla documentazione v2.0:
  POST   /v2/auth/link {providers|account_id, expires_on, redirect_uri, state} -> {"object": "HostedAuthLink", "link"}
         il browser torna su redirect_uri con ?account_id=&provider=&state= (o error_type=...); la conferma di Unipile è
         l'evento firmato account.add / account.reconnect {payload: {account, state}} (al posto della notify_url)
  GET    /v2/accounts/?limit=1   GET|DELETE /v2/accounts/{acc_...}   (l'indirizzo è nel campo name)
  GET|POST /v2/webhooks/endpoints/  DELETE /v2/webhooks/endpoints/{we_...}   {url, trigger_events, description} -> secret
         le consegne sono FIRMATE: intestazione unipile-signature "t=<secondi>,v0=<hex>" = HMAC-SHA256(secret, "t.corpo");
         il secret lo dà Unipile e si salva cifrato in studio_segreti (riga UNIPILE_V2_WEBHOOK, mai in os.environ)
  evento email.new {account_id, payload: {folder_id, email}} (anche per le email inviate: si scartano)
  GET    /v2/{acc}/emails/{id}   GET /v2/{acc}/emails/{id}/attachments/{att}   GET /v2/{acc}/folders
  POST   /v2/{acc}/emails/send {to: [{email, display_name}], subject, html, plain_text, reply_to_provider_id}
Variabili (anche dall'archivio cifrato di Gestione -> Collegamenti, studio_segreti): UNIPILE_API_KEY, UNIPILE_DSN,
UNIPILE_WEBHOOK_SECRET (facoltativa, solo v1). UNIPILE_DSN serve solo agli account Unipile v1. Tabelle: db/migrations/095_studio_unipile.sql.
"""
from __future__ import annotations

import hashlib
import hmac
import html as _html
import json
import logging
import os
import re
import secrets
import time
import urllib.parse
from datetime import datetime, timedelta, timezone

from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse
from starlette.routing import Route

from . import studio_dati as D
from . import studio_posta as P

log = logging.getLogger("studio")

PERCORSO = "/api/studio/posta/unipile"
HEADER_AUTH = "Unipile-Auth"
COOKIE = "scovo_posta_email"
LINK_ORE = 2                         # un link "hosted" vale 2 ore (Unipile li fa scadere comunque al riavvio giornaliero)
PROVIDERS = ["GOOGLE", "OUTLOOK", "MAIL"]
ALLEGATI_MAX = 10
GIORNI_VECCHIE = 2                   # email più vecchie del collegamento (sincronizzazione dello storico): non sono richieste
TESTO_INVIO_MAX = 5000
NON_PRONTO = "La posta del salone non è ancora attiva su Skovo: lo completa l'amministratore in Gestione, Collegamenti, voce Email (Unipile)."
_RE_ID = re.compile(r"[A-Za-z0-9_\-=.:+@<>]{1,250}")      # v2: gli id sono quelli del provider (anche Message-ID)


# ------------------------------------------------------------------ rete (sostituibile nei test: HTTP(metodo, url, headers, dati))
def _http(metodo: str, url: str, headers: dict | None = None, dati: bytes | None = None, timeout: int = 25):
    if os.environ.get("PYTEST_CURRENT_TEST") and not os.environ.get("STUDIO_RETE_NEI_TEST"):
        return 0, b"", {}                                                      # nei test mai la rete vera
    return P._http(metodo, url, headers, dati, timeout)


HTTP = _http


def chiave() -> str:
    return (os.environ.get("UNIPILE_API_KEY") or "").strip()


def dsn() -> str | None:
    """Il DSN del pannello (es. api1.unipile.com:13111), anche incollato con https:// o con un percorso. Solo
    *.unipile.com: la chiave non parte mai verso un altro indirizzo."""
    v = (os.environ.get("UNIPILE_DSN") or "").strip().lower()
    v = re.sub(r"^https?://", "", v).split("/")[0].split("?")[0].strip()
    return v if re.fullmatch(r"[a-z0-9][a-z0-9\-]{0,40}\.unipile\.com(?::\d{2,5})?", v) else None


API_V2 = "https://api.unipile.com"
FIRMA_V2 = "unipile-signature"
TOLLERANZA_FIRMA_S = 300
EVENTI_V2 = ["email.new", "message.new", "account.add", "account.reconnect", "account.status.disconnected", "account.remove"]
PROVIDERS_V2 = ["google", "outlook", "imap"]
NOME_SEGRETO_V2 = "UNIPILE_V2_WEBHOOK"          # riga di studio_segreti (cifrata): il secret che Unipile dà al webhook


def v2() -> bool:
    """Unipile v2 (niente DSN): la chiave ha la forma v2 (xxxx.app_...) oppure il DSN non è stato messo."""
    k = chiave()
    return bool(k) and (".app_" in k or k.startswith("app_") or not (os.environ.get("UNIPILE_DSN") or "").strip())


def base_api() -> str | None:
    if v2():
        return API_V2
    d = dsn()
    return f"https://{d}" if d else None


def disponibile() -> bool:
    return bool(chiave() and base_api())


def _p(v1: str, due: str) -> str:
    return due if v2() else v1


def segreto_webhook() -> str:
    """UNIPILE_WEBHOOK_SECRET se c'è (Gestione -> Collegamenti -> «Genera»), se no uno ricavato da SECRET_KEY."""
    s = (os.environ.get("UNIPILE_WEBHOOK_SECRET") or "").strip()
    if len(s) >= 16:
        return s
    from .auth import _secret
    return hmac.new(_secret(), b"skovo-unipile-webhook-v1", hashlib.sha256).hexdigest()


def _firma(testo: str) -> str:
    from .auth import _secret
    return hmac.new(_secret(), b"skovo-unipile-link-v1:" + testo.encode(), hashlib.sha256).hexdigest()[:32]


def _j(b) -> dict:
    try:
        x = json.loads(b or b"{}")
        return x if isinstance(x, dict) else {}
    except (ValueError, UnicodeDecodeError):
        return {}


def _multipart(campi: dict) -> tuple[bytes, str]:
    conf = "----skovo" + secrets.token_hex(16)
    parti = []
    for k, v in campi.items():
        if v is None:
            continue
        parti.append(f'--{conf}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n'.encode() + str(v).encode("utf-8") + b"\r\n")
    parti.append(f"--{conf}--\r\n".encode())
    return b"".join(parti), f"multipart/form-data; boundary={conf}"


def _api(metodo: str, percorso: str, q: dict | None = None, json_: dict | None = None, form: dict | None = None,
         headers: dict | None = None, grezzo: bool = False):
    """-> (stato, dict) oppure (stato, bytes) con grezzo=True. Stato 0 = rete o configurazione mancante."""
    b = base_api()
    if not (b and chiave()):
        return 0, (b"" if grezzo else {})
    url = b + percorso + ("?" + urllib.parse.urlencode(q) if q else "")
    h = {"X-API-KEY": chiave(), "accept": "application/json", **(headers or {})}
    dati = None
    if json_ is not None:
        dati = json.dumps(json_).encode()
        h["content-type"] = "application/json"
    elif form is not None:
        dati, h["content-type"] = _multipart(form)
    st, corpo, _h = HTTP(metodo, url, h, dati)
    return st, ((corpo or b"") if grezzo else _j(corpo))


def _id(v) -> str | None:
    s = str(v or "").strip()
    return s if _RE_ID.fullmatch(s) else None


# ------------------------------------------------------------------ webhook su Unipile (registrato da solo)
_WH: dict = {"pronto": 0.0}


def url_webhook() -> str:
    return f"{P._base_url()}{PERCORSO}/webhook"


def _ha_segreto(w: dict, seg: str) -> bool:
    for x in w.get("headers") or []:
        if isinstance(x, dict) and str(x.get("key") or "").lower() == HEADER_AUTH.lower():
            return hmac.compare_digest(str(x.get("value") or "").encode(), seg.encode())
    return False


def _segreto_v2(conn=None) -> str | None:
    """Il secret del webhook v2 (dato da Unipile): dalla memoria, se no dalla riga cifrata di studio_segreti."""
    if _WH.get("seg2"):
        return _WH["seg2"]
    try:
        from . import studio_segreti as SG

        def leggi(c):
            r = c.execute("SELECT cifrato FROM studio_segreti WHERE nome=%s", (NOME_SEGRETO_V2,)).fetchone()
            return SG.decifra(NOME_SEGRETO_V2, r["cifrato"]) if r else None
        if conn is not None:
            v = leggi(conn)
        else:
            with P._app().connect() as c:
                v = leggi(c)
    except Exception as e:
        log.warning("POSTA unipile segreto v2 non letto: %s", type(e).__name__)
        return None
    if v:
        _WH["seg2"] = v
    return v


def _salva_segreto_v2(seg: str) -> bool:
    if not seg:
        return False
    _WH["seg2"] = seg
    try:
        from . import studio_segreti as SG
        with P._app().connect() as c:
            c.execute("INSERT INTO studio_segreti (nome, cifrato, kid, salvato_il) VALUES (%s, %s, %s, now()) "
                      "ON CONFLICT (nome) DO UPDATE SET cifrato=EXCLUDED.cifrato, kid=EXCLUDED.kid, salvato_il=now()",
                      (NOME_SEGRETO_V2, SG.cifra(NOME_SEGRETO_V2, seg), SG.kid()))
            c.commit()
        return True
    except Exception as e:
        log.warning("POSTA unipile segreto v2 non salvato: %s", type(e).__name__)
        return False


def _motivo_api(j) -> str:
    """Il motivo che Unipile scrive nell'errore (tipo, titolo, dettaglio): mai chiavi né dati, al massimo 300 caratteri."""
    if not isinstance(j, dict):
        return "?"
    return " | ".join(str(j.get(k))[:120] for k in ("type", "title", "detail", "message", "error", "code") if j.get(k))[:300] or "?"


def _assicura_webhook_v2() -> dict:
    """v2: un endpoint verso Skovo con gli eventi che servono; il secret della firma lo dà Unipile e si salva cifrato.
    401/403 = la chiave non può gestire i webhook (è una Account key: serve una Service Key)."""
    url = url_webhook()
    st, j = _api("GET", "/v2/webhooks/endpoints/", q={"limit": "100"})
    if st in (401, 403):
        log.warning("POSTA unipile webhook v2 GET rifiutato (%s): %s", st, _motivo_api(j))
        return {"ok": False, "stato": st, "permessi": True}
    if st != 200:
        return {"ok": False, "stato": st}
    nostri = [w for w in (j.get("data") or []) if isinstance(w, dict) and str(w.get("url") or "").rstrip("/") == url]
    buoni = [w for w in nostri if set(EVENTI_V2) <= set(w.get("trigger_events") or []) and w.get("enabled", True) is not False
             and w.get("secret")]
    for w in nostri:
        if (not buoni or w is not buoni[0]) and _id(w.get("id")):
            _api("DELETE", f"/v2/webhooks/endpoints/{urllib.parse.quote(str(w['id']))}")
    if buoni:
        salvato = _salva_segreto_v2(str(buoni[0]["secret"]))
        _WH["pronto"] = time.time() if salvato else 0.0
        return {"ok": salvato, "gia": True, "stato": st}
    st, j = _api("POST", "/v2/webhooks/endpoints/", json_={"url": url, "trigger_events": EVENTI_V2, "description": "skovo-posta"})
    if st in (401, 403):
        log.warning("POSTA unipile webhook v2 POST rifiutato (%s): %s", st, _motivo_api(j))
        return {"ok": False, "stato": st, "permessi": True}
    if st in (200, 201) and j.get("secret") and _salva_segreto_v2(str(j["secret"])):
        _WH["pronto"] = time.time()
        log.info("POSTA unipile webhook v2 creato")
        return {"ok": True, "creato": True, "stato": st}
    log.warning("POSTA unipile webhook v2 non creato (%s)", st)
    return {"ok": False, "stato": st}


def verifica_firma_v2(seg: str | None, intestazione: str, corpo: bytes, adesso: float | None = None) -> bool:
    """unipile-signature: "t=<secondi>,v0=<hex>" con v0 = HMAC-SHA256(secret, "<t>.<corpo grezzo>"); oltre 5 minuti no."""
    if not seg or not intestazione:
        return False
    parti = dict(x.strip().split("=", 1) for x in str(intestazione).split(",") if "=" in x)
    t, v0 = parti.get("t", ""), parti.get("v0", "")
    if not re.fullmatch(r"\d{9,12}", t) or not re.fullmatch(r"[0-9a-fA-F]{64}", v0):
        return False
    if abs((adesso if adesso is not None else time.time()) - int(t)) > TOLLERANZA_FIRMA_S:
        return False
    atteso = hmac.new(seg.encode(), t.encode() + b"." + (corpo or b""), hashlib.sha256).hexdigest()
    return hmac.compare_digest(atteso, v0.lower())


def assicura_webhook(forza: bool = False) -> dict:
    """C'è il webhook email (mail_received) verso Skovo con il segreto giusto? Se no lo crea (e toglie i nostri vecchi
    con un altro segreto). Tocca solo i webhook con il NOSTRO indirizzo. -> {"ok", "creato"|"gia", "stato"}."""
    if not disponibile():
        return {"ok": False, "stato": 0}
    if not forza and time.time() - _WH.get("pronto", 0.0) < 3600:
        return {"ok": True, "gia": True}
    if v2():
        return _assicura_webhook_v2()
    url = url_webhook()
    st, j = _api("GET", "/api/v1/webhooks", q={"limit": 250})
    if st != 200:
        return {"ok": False, "stato": st}
    seg = segreto_webhook()
    nostri = [w for w in (j.get("items") or []) if isinstance(w, dict) and str(w.get("request_url") or "").rstrip("/") == url]
    buoni = [w for w in nostri if _ha_segreto(w, seg) and "mail_received" in (w.get("events") or ["mail_received"])
             and w.get("enabled", True) is not False]
    for w in nostri:
        if (not buoni or w is not buoni[0]) and _id(w.get("id")):
            _api("DELETE", f"/api/v1/webhooks/{urllib.parse.quote(str(w['id']))}")
    if buoni:
        _WH["pronto"] = time.time()
        return {"ok": True, "gia": True, "stato": st}
    corpo = {"request_url": url, "source": "email", "name": "skovo-posta", "format": "json", "events": ["mail_received"],
             "headers": [{"key": "Content-Type", "value": "application/json"}, {"key": HEADER_AUTH, "value": seg}]}
    st, j = _api("POST", "/api/v1/webhooks", json_=corpo)
    if st in (200, 201):
        _WH["pronto"] = time.time()
        log.info("POSTA unipile webhook creato")
        return {"ok": True, "creato": True, "stato": st}
    log.warning("POSTA unipile webhook non creato (%s)", st)
    return {"ok": False, "stato": st}


def _cancella_account(acc: str) -> bool:
    if not (_id(acc) and disponibile()):
        return False
    st, _j2 = _api("DELETE", _p("/api/v1/accounts/", "/v2/accounts/") + urllib.parse.quote(acc))
    return st in (200, 204, 404)


# ------------------------------------------------------------------ collegare la casella (link hosted, doppia conferma)
def _nome_firmato(did: int, nonce: str) -> str:
    return f"skovo.{int(did)}.{nonce}.{_firma(f'{int(did)}.{nonce}')}"


def link(conn, did: int, a: dict | None = None) -> dict:
    """Il link di Unipile per collegare (o ricollegare) la casella del salone. -> {"ok", "url", "nonce"}."""
    if not disponibile():
        raise D.Errore(NON_PRONTO)
    canale = "whatsapp" if str((a or {}).get("canale") or "") == "whatsapp" else "email"
    if canale == "whatsapp" and not v2():
        raise D.Errore("WhatsApp con il QR si collega solo con Unipile v2: controlla Collegamenti -> Unipile")
    w = assicura_webhook()
    if not w.get("ok"):
        log.warning("POSTA unipile: webhook non pronto (%s)", w.get("stato"))
    c = P._coll(conn, did, "unipile") if canale == "email" else None
    tipo = "reconnect" if c and c.get("stato") == "errore" and _id(c.get("chiave")) else "create"
    nonce = secrets.token_urlsafe(24)
    base = P._base_url()
    scade = (datetime.now(timezone.utc) + timedelta(hours=LINK_ORE)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    if v2():        # v2: un solo indirizzo di ritorno (account_id, provider, state nella query); la conferma è account.add
        corpo = {"expires_on": scade, "redirect_uri": f"{base}{PERCORSO}/ritorno", "state": _nome_firmato(did, nonce)}
        corpo.update({"account_id": c["chiave"]} if tipo == "reconnect" else {"providers": PROVIDERS_V2})
        if canale == "whatsapp":          # 14/12: WhatsApp del salone con il QR (studio_whatsapp_unipile)
            corpo.update({"providers": ["whatsapp"], "config": {"whatsapp": {"allow_methods": ["qr"]}}})
    else:
        corpo = {"type": tipo, "api_url": base_api(), "expiresOn": scade,
                 "notify_url": f"{base}{PERCORSO}/notifica?t={_firma('notifica:' + nonce)}",
                 "name": _nome_firmato(did, nonce),
                 "success_redirect_url": f"{base}{PERCORSO}/ritorno?n={nonce}",
                 "failure_redirect_url": f"{base}/studio#posta-email-errore"}
        if tipo == "reconnect":
            corpo["reconnect_account"] = c["chiave"]
        else:
            corpo["providers"] = PROVIDERS
    conn.execute("DELETE FROM studio_posta_unipile_link WHERE dealer_id=%s AND account_id IS NULL AND creato < now() - interval '1 day'",
                 (did,))
    conn.execute("INSERT INTO studio_posta_unipile_link (nonce, dealer_id, tipo, canale) VALUES (%s, %s, %s, %s)",
                 (nonce, did, tipo, canale))
    conn.commit()
    st, j = _api("POST", _p("/api/v1/hosted/accounts/link", "/v2/auth/link"), json_=corpo)
    url = str(j.get("link") or j.get("url") or "")
    if st not in (200, 201) or not url.startswith("https://"):
        conn.execute("DELETE FROM studio_posta_unipile_link WHERE nonce=%s", (nonce,))
        conn.commit()
        log.warning("POSTA unipile link salone=%s: %s", did, st)
        raise D.Errore("Unipile non risponde in questo momento: riprova tra poco" if st in (0, 500, 502, 503, 504)
                       else "Unipile ha rifiutato la richiesta: avvisa l'assistenza di Skovo")
    return {"ok": True, "url": url, "nonce": nonce, "tipo": tipo}


def _indirizzo_account(j: dict) -> str | None:
    mail = ((j.get("connection_params") or {}).get("mail") or {}) if isinstance(j.get("connection_params"), dict) else {}
    for v in (mail.get("username"), mail.get("imap_user"), mail.get("smtp_user"), mail.get("email"), j.get("name"), j.get("email")):
        s = str(v or "").strip().lower()
        if P._EMAIL_RE.fullmatch(s):
            return s[:200]
    return None


def _link(conn, did: int, nonce: str) -> dict | None:
    r = conn.execute("SELECT * FROM studio_posta_unipile_link WHERE nonce=%s AND dealer_id=%s "
                     "AND creato > now() - make_interval(hours => %s)", (nonce, did, LINK_ORE)).fetchone()
    return dict(r) if r else None


def attiva(conn, did: int, nonce: str, acc: str) -> dict:
    """Le due conferme ci sono: la casella diventa il collegamento 'unipile' del salone (una per salone). Un link
    WhatsApp (14/12) diventa invece il profilo WhatsApp del salone (studio_whatsapp_unipile)."""
    lk = _link(conn, did, nonce)
    if lk and lk.get("canale") == "whatsapp":
        from . import studio_whatsapp_unipile as WU
        out = WU.attiva(conn, did, acc)
        conn.execute("UPDATE studio_posta_unipile_link SET attivato_il=now() WHERE nonce=%s AND dealer_id=%s", (nonce, did))
        conn.commit()
        return out
    if conn.execute("SELECT 1 FROM studio_posta_collegamenti WHERE tipo='unipile' AND chiave=%s AND dealer_id<>%s",
                    (acc, did)).fetchone():
        raise D.Errore("questa casella è già collegata a un altro salone")
    st, j = _api("GET", _p("/api/v1/accounts/", "/v2/accounts/") + urllib.parse.quote(acc))
    if st != 200:
        raise D.Errore("Unipile non trova la casella appena collegata: riprova")
    ind = _indirizzo_account(j)
    vecchio = P._coll(conn, did, "unipile")
    conn.execute("INSERT INTO studio_posta_collegamenti (dealer_id, tipo, chiave, indirizzo) VALUES (%s, 'unipile', %s, %s) "
                 "ON CONFLICT (dealer_id, tipo) DO UPDATE SET chiave=EXCLUDED.chiave, indirizzo=EXCLUDED.indirizzo, stato='attivo', "
                 "errore=NULL, aggiornato=now(), creato=CASE WHEN studio_posta_collegamenti.chiave IS DISTINCT FROM EXCLUDED.chiave "
                 "THEN now() ELSE studio_posta_collegamenti.creato END", (did, acc, ind))
    conn.execute("UPDATE studio_posta_unipile_link SET attivato_il=now() WHERE nonce=%s AND dealer_id=%s", (nonce, did))
    conn.commit()
    if vecchio and vecchio.get("chiave") and vecchio["chiave"] != acc:
        _cancella_account(vecchio["chiave"])                  # la casella di prima non legge più niente
    log.info("POSTA unipile collegato salone=%s", did)
    return {"ok": True, "indirizzo": ind}


def notifica(conn, t: str, j: dict) -> tuple[dict, int]:
    """notify_url: Unipile dice che la casella è collegata. Valida solo con name e t firmati, nonce del salone ancora
    valido; si attiva se il browser del titolare è già tornato, se no lo aspetta."""
    x = _nome_valido(j.get("name"))
    if not x or not hmac.compare_digest(str(t or ""), _firma("notifica:" + x[1])):
        log.warning("POSTA unipile notifica con firma non valida")
        return {"ok": False, "error": "non valido"}, 403
    if str(j.get("status") or "") not in ("CREATION_SUCCESS", "RECONNECTED"):
        return {"ok": True, "ignorato": "stato"}, 200
    return _collegata(conn, x[0], x[1], _id(j.get("account_id")))


def _nome_valido(v) -> tuple[int, str] | None:
    """name (v1) / state (v2) firmato da noi -> (salone, nonce), None se non è nostro."""
    m = re.fullmatch(r"skovo\.(\d{1,12})\.([A-Za-z0-9_\-]{20,64})\.([0-9a-f]{32})", str(v or ""))
    if not m or not hmac.compare_digest(m.group(3), _firma(f"{int(m.group(1))}.{m.group(2)}")):
        return None
    return int(m.group(1)), m.group(2)


def _collegata(conn, did: int, nonce: str, acc: str | None) -> tuple[dict, int]:
    """Unipile conferma (notify_url v1 o evento firmato account.add v2) che il link del salone ha collegato acc."""
    if not acc:
        return {"ok": False, "error": "account mancante"}, 400
    r = _link(conn, did, nonce)
    if not r:
        return {"ok": False, "error": "scaduto"}, 410
    if r.get("account_id") and r["account_id"] != acc:
        return {"ok": False, "error": "già usato"}, 409
    conn.execute("UPDATE studio_posta_unipile_link SET account_id=%s, notificato_il=now() WHERE nonce=%s AND dealer_id=%s",
                 (acc, nonce, did))
    conn.commit()
    if r.get("attivato_il"):
        return {"ok": True, "gia": True}, 200
    if r.get("confermato_il"):
        try:
            attiva(conn, did, nonce, acc)
        except D.Errore as e:
            conn.rollback()
            return {"ok": False, "error": str(e)}, 409
        return {"ok": True, "attivato": True}, 200
    return {"ok": True, "in_attesa": True}, 200


def conferma_browser(conn, did: int, nonce: str) -> str:
    """Il titolare è tornato su Studio (suo accesso + cookie del link) -> "ok" | "attesa" (Unipile non ha ancora
    notificato: si attiva da sola quando arriva) | "errore"."""
    r = _link(conn, did, nonce)
    if not r:
        return "errore"
    conn.execute("UPDATE studio_posta_unipile_link SET confermato_il=coalesce(confermato_il, now()) WHERE nonce=%s AND dealer_id=%s",
                 (nonce, did))
    conn.commit()
    if r.get("attivato_il"):
        return "ok"
    if r.get("account_id"):
        try:
            attiva(conn, did, nonce, r["account_id"])
            return "ok"
        except D.Errore:
            conn.rollback()
            return "errore"
    return "attesa"


def in_attesa(conn, did: int) -> bool:
    """C'è un collegamento notificato da Unipile che aspetta la conferma del titolare (ultime 2 ore)."""
    try:
        return bool(conn.execute("SELECT 1 FROM studio_posta_unipile_link WHERE dealer_id=%s AND account_id IS NOT NULL "
                                 "AND canale='email' AND attivato_il IS NULL AND confermato_il IS NULL AND creato > now() - make_interval(hours => %s) "
                                 "LIMIT 1", (did, LINK_ORE)).fetchone())
    except Exception:
        conn.rollback()
        return False


def scollega(conn, did: int, a: dict) -> dict:
    """Scollega la casella (anche su Unipile: l'account si cancella) e, con cancella=true, cancella le sue email."""
    c = P._coll(conn, did, "unipile")
    revocato = None
    if c and c.get("chiave"):
        revocato = _cancella_account(c["chiave"])
    for r in conn.execute("SELECT account_id FROM studio_posta_unipile_link WHERE dealer_id=%s AND account_id IS NOT NULL "
                          "AND attivato_il IS NULL AND canale='email'", (did,)).fetchall():
        if not c or r["account_id"] != c.get("chiave"):
            _cancella_account(r["account_id"])
    conn.execute("DELETE FROM studio_posta_collegamenti WHERE dealer_id=%s AND tipo='unipile'", (did,))
    conn.execute("DELETE FROM studio_posta_unipile_link WHERE dealer_id=%s AND canale='email'", (did,))
    conn.commit()
    out = {"ok": True, "scollegato": "unipile", "revocato": revocato}
    if D._si(a.get("cancella")):
        n = conn.execute("DELETE FROM studio_posta WHERE dealer_id=%s AND id_esterno LIKE %s RETURNING id", (did, "unipile:%")).fetchall()
        conn.commit()
        out["cancellati"] = len(n)
    log.info("POSTA unipile scollegato salone=%s cancellati=%s", did, out.get("cancellati", 0))
    return out


# ------------------------------------------------------------------ email in arrivo (webhook mail_received)
def _attendee(v) -> tuple[str | None, str | None]:
    if isinstance(v, dict):
        e = str(v.get("identifier") or "").strip().lower()
        return (e if P._EMAIL_RE.fullmatch(e) else None), (P._t(v.get("display_name"), 200))
    return None, None


_CARTELLE: dict = {}                  # v2: account -> (quando, {folder_id: ruolo})


def _ruolo_cartella(acc: str, fid) -> str:
    """v2: il ruolo (RFC 6154: SENT, DRAFTS, TRASH...) della cartella dove è arrivata l'email; "" se non si sa."""
    if not fid:
        return ""
    quando, mappa = _CARTELLE.get(acc, (0.0, {}))
    if str(fid) not in mappa and time.time() - quando > 600:
        st, j = _api("GET", f"/v2/{urllib.parse.quote(acc)}/folders", q={"limit": "100"})
        if st == 200:
            mappa = {str(f.get("id")): str(f.get("role") or "") for f in (j.get("data") or j.get("items") or []) if isinstance(f, dict)}
        _CARTELLE[acc] = (time.time(), mappa)
    return mappa.get(str(fid), "").upper().lstrip("\\")


def _persona(v) -> dict:
    v = v[0] if isinstance(v, list) and v else v
    return {"identifier": v.get("email"), "display_name": v.get("display_name")} if isinstance(v, dict) else {}


def da_v2(ev: dict) -> dict:
    """Evento v2 email.new -> la stessa forma del webhook v1 (così smista/messaggio/elabora restano uguali)."""
    pay = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
    e = pay.get("email") if isinstance(pay.get("email"), dict) else {}
    allegati = [{"id": a.get("id"), "name": a.get("filename") or "allegato", "size": a.get("file_size"), "mime": a.get("mimetype"),
                 "inline": a.get("is_inline"), "content": a.get("content"), "non_disponibile": a.get("is_unavailable")}
                for a in (e.get("attachments") or []) if isinstance(a, dict)]
    return {"event": "mail_received", "v2": True, "email_id": e.get("id"), "account_id": ev.get("account_id"),
            "from_attendee": _persona(e.get("from")), "subject": e.get("subject"), "body": e.get("body"),
            "body_plain": e.get("body_plain"), "date": e.get("date"), "message_id": e.get("message_id"),
            "thread_id": e.get("thread_id"), "attachments": allegati, "folder_id": pay.get("folder_id")}


def evento_v2(conn, ev: dict) -> tuple[dict, tuple | None, dict | None]:
    """Una consegna v2 già verificata -> (risposta, da elaborare, email in forma v1)."""
    tipo = str(ev.get("type") or "")
    pay = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
    if tipo == "email.new":
        j = da_v2(ev)
        out, dopo = smista(conn, j)
        return out, dopo, j
    if tipo == "message.new":          # 14/12: messaggi WhatsApp del salone (le email arrivano con email.new)
        if str(ev.get("account_provider") or pay.get("provider") or "").lower() != "whatsapp":
            return {"ok": True, "ignorato": "canale"}, None, None
        from . import studio_whatsapp_unipile as WU
        return WU.messaggio_nuovo(conn, ev), None, None
    if tipo in ("account.add", "account.reconnect"):
        x = _nome_valido(pay.get("state"))
        acc = _id((pay.get("account") or {}).get("id") if isinstance(pay.get("account"), dict) else None) or _id(ev.get("account_id"))
        if not x:
            return {"ok": True, "ignorato": "stato"}, None, None       # collegata da fuori Skovo: non è di nessun salone
        out, _st = _collegata(conn, x[0], x[1], acc)
        return {**out, "ok": True}, None, None
    if tipo in ("account.status.disconnected", "account.remove"):
        acc = _id(ev.get("account_id")) or _id((pay.get("account") or {}).get("id") if isinstance(pay.get("account"), dict) else None)
        if acc:
            conn.execute("UPDATE studio_posta_collegamenti SET stato='errore', errore=%s, aggiornato=now() WHERE tipo='unipile' AND chiave=%s",
                         ("Email da ricollegare", acc))
            conn.commit()
            from . import studio_whatsapp_unipile as WU
            WU.disconnesso(conn, acc)
        return {"ok": True, "stato_account": True}, None, None
    return {"ok": True, "ignorato": "evento"}, None, None


def smista(conn, j: dict) -> tuple[dict, tuple | None]:
    """Controlli veloci prima di rispondere a Unipile: -> (risposta, (dealer_id, collegamento) da elaborare | None)."""
    if str(j.get("event") or "mail_received") != "mail_received":
        return {"ok": True, "ignorato": "evento"}, None
    eid, acc = _id(j.get("email_id")), _id(j.get("account_id"))
    if not (eid and acc):
        return {"ok": True, "ignorato": "dati"}, None
    c = conn.execute("SELECT * FROM studio_posta_collegamenti WHERE tipo='unipile' AND chiave=%s AND stato='attivo'", (acc,)).fetchone()
    if not c:
        log.info("POSTA unipile webhook senza salone")
        return {"ok": True, "ignorato": "account"}, None
    c = dict(c)
    did = c["dealer_id"]
    if conn.execute("SELECT 1 FROM studio_posta WHERE dealer_id=%s AND canale='email' AND id_esterno=%s",
                    (did, "unipile:" + eid)).fetchone():
        return {"ok": True, "doppione": True}, None
    da, _nome = _attendee(j.get("from_attendee"))
    ruolo = str(j.get("role") or "").lower()
    cartelle = " ".join(str(x).lower() for x in (j.get("folders") or []) if isinstance(x, str))
    if (da and c.get("indirizzo") and da == str(c["indirizzo"]).lower()) or ruolo in ("sent", "drafts", "draft") \
            or re.search(r"\b(sent|inviat|draft|bozz)", cartelle):
        return {"ok": True, "ignorato": "del_salone"}, None
    if j.get("v2"):          # v2: email.new arriva anche per le email INVIATE (cartella Sent) e per quelle mandate da Studio
        if conn.execute("SELECT 1 FROM studio_posta_invii WHERE dealer_id=%s AND esterno_id=%s", (did, eid)).fetchone() \
                or _ruolo_cartella(acc, j.get("folder_id")) in ("SENT", "DRAFTS", "TRASH", "JUNK"):
            return {"ok": True, "ignorato": "del_salone"}, None
    quando = P._ricevuto(j.get("date")) if j.get("date") else None
    inizio = D.dt(c.get("creato"))
    if quando and inizio and quando < inizio - timedelta(days=GIORNI_VECCHIE):
        return {"ok": True, "ignorato": "vecchia"}, None
    return {"ok": True, "ricevuto": True}, (did, c)


def messaggio(j: dict, acc: str) -> dict:
    """Payload mail_received (+ email e allegati scaricati da Unipile se servono) -> messaggio normalizzato di Posta."""
    eid = _id(j.get("email_id"))
    due = bool(j.get("v2"))
    q = None if due else {"account_id": acc}
    pe = f"/v2/{urllib.parse.quote(acc)}/emails/" if due else "/api/v1/emails/"
    testo = str(j.get("body_plain") or "").strip() or P._testo_html(str(j.get("body") or ""))
    oggetto = j.get("subject")
    allegati_meta = j.get("attachments") if isinstance(j.get("attachments"), list) else []
    if (not testo or j.get("is_complete") is False) and eid:
        st, m = _api("GET", pe + urllib.parse.quote(eid, safe=""), q=q)
        if st == 200:
            testo = str(m.get("body_plain") or "").strip() or P._testo_html(str(m.get("body") or "")) or testo
            oggetto = oggetto or m.get("subject")
            if isinstance(m.get("attachments"), list) and not allegati_meta:
                allegati_meta = da_v2({"payload": {"email": m}})["attachments"] if due else m["attachments"]
    allegati = []
    for a in allegati_meta[:ALLEGATI_MAX]:
        if not isinstance(a, dict) or a.get("inline"):
            continue
        aid, dim, dati = _id(a.get("id")), int(D.num(a.get("size")) or 0), b""
        if a.get("content") and dim <= P.ALLEGATO_MAX:                    # v2: a volte il contenuto è già lì (base64)
            dati = _da_base64(str(a["content"]).encode()) or b""
        elif aid and eid and dim <= P.ALLEGATO_MAX and not a.get("non_disponibile"):
            st, b = _api("GET", pe + urllib.parse.quote(eid, safe="") + "/attachments/" + urllib.parse.quote(aid, safe=""), q=q, grezzo=True)
            dati = b if st == 200 and len(b) <= P.ALLEGATO_MAX * 2 else b""
            if due and dati:                                              # v2: byte grezzi, base64 o JSON {content}: non è detto
                jj = _j(dati) if dati[:1] == b"{" else {}
                dati = (_da_base64(str(jj["content"]).encode()) or b"") if jj.get("content") else (_da_base64(dati) or dati)
            dati = dati if len(dati) <= P.ALLEGATO_MAX else b""
        allegati.append({"nome": a.get("name") or "allegato", "tipo": str(a.get("mime") or ""), "dati": dati, "dimensione": dim or len(dati)})
    da, nome = _attendee(j.get("from_attendee"))
    return {"canale": "email", "id_esterno": "unipile:" + str(eid), "mittente": da, "mittente_nome": nome, "oggetto": oggetto,
            "testo": testo, "allegati": allegati, "ricevuto": j.get("date")}


def _da_base64(b: bytes) -> bytes | None:
    import base64
    import binascii
    try:
        t = b.strip()
        return base64.b64decode(t, validate=True) if t and len(t) % 4 == 0 else None
    except (binascii.Error, ValueError):
        return None


_IN_CORSO: set = set()


def elabora(conn, did: int, c: dict, j: dict, ia=None) -> dict:
    eid = _id(j.get("email_id"))
    chiave_ = f"{did}:{eid}"
    if chiave_ in _IN_CORSO:                              # ritentativo di Unipile mentre la prima consegna lavora
        return {"ok": True, "doppione": True}
    _IN_CORSO.add(chiave_)
    try:
        msg = messaggio(j, c["chiave"])
        if not (msg.get("testo") or msg.get("allegati")):
            return {"ok": True, "ignorato": "vuoto"}
        out = P.ricevi(conn, did, msg, ia)
        if out.get("id") and not out.get("doppione"):
            extra = {"unipile": {"account_id": c["chiave"], "email_id": eid, "message_id": P._t(j.get("message_id"), 300),
                                 "thread_id": P._t(j.get("thread_id"), 200)}}
            conn.execute("UPDATE studio_posta SET dati = coalesce(dati, '{}'::jsonb) || %s::jsonb WHERE id=%s AND dealer_id=%s",
                         (D.J(extra), out["id"], did))
            conn.commit()
        log.info("POSTA unipile salone=%s id=%s doppione=%s", did, out.get("id"), bool(out.get("doppione")))
        return out
    finally:
        _IN_CORSO.discard(chiave_)


def _elabora_dopo(did: int, c: dict, j: dict) -> None:
    try:
        with P._app().connect() as conn:
            elabora(conn, did, c, j)
    except Exception as e:
        log.warning("POSTA unipile elaborazione salone=%s: %s", did, type(e).__name__)


# ------------------------------------------------------------------ INVIO dalla casella del salone (solo dopo il sì)
def _destinatario(r: dict) -> str | None:
    from .studio_bot_email import indirizzo_vero
    for v in (r.get("mittente"), (r.get("dati") or {}).get("email")):
        s = str(v or "").strip().lower()
        if P._EMAIL_RE.fullmatch(s) and indirizzo_vero(s):   # 14/12: mai a un noreply o al portale (contatti AutoScout...)
            return s
    return None


def _oggetto(r: dict) -> str:
    if (r.get("dati") or {}).get("in_uscita"):                # 25/12: un'email nuova, non una risposta
        return str(r.get("oggetto") or "").strip()[:250] or "Un messaggio dal salone"
    o = str(r.get("oggetto") or "").strip() or "La sua richiesta"
    return (o if re.match(r"(?i)re:\s", o) else "Re: " + o)[:250]


def _invio(conn, did: int, pid: int) -> dict | None:
    try:
        x = conn.execute("SELECT *, creato < now() - interval '10 minutes' AS vecchio FROM studio_posta_invii WHERE posta_id=%s "
                         "AND dealer_id=%s", (pid, did)).fetchone()
        x = dict(x) if x else None
        if x and x.pop("vecchio", False) and x["stato"] == "in_corso":
            x["stato"] = "incerto"        # 23/12: il server è ripartito a metà invio: prima restava «la sto già mandando» per sempre
        return x
    except Exception:
        conn.rollback()
        return None


def _da_rispondere(conn, did: int, a: dict) -> dict:
    pid = a.get("id") or a.get("messaggio_id")
    if pid in (None, ""):
        r = conn.execute("SELECT * FROM studio_posta WHERE dealer_id=%s AND chi='cliente' AND stato='nuovo' AND bozza IS NOT NULL "
                         "ORDER BY ricevuto DESC LIMIT 1", (did,)).fetchone()
        if not r:
            raise D.Errore("non c'è un messaggio di un cliente a cui rispondere")
        return dict(r)
    return P._messaggio(conn, did, {"id": pid})


def _chi_e(conn, did: int, chi: str) -> tuple[str, str, int | None, bool]:
    """«manda un'email a Rossi» / «a mario@ditta.it» -> (indirizzo, nome, cliente, già conosciuto?). D.Errore con la domanda
    giusta se sono in due o se l'indirizzo manca."""
    chi = re.sub(r"\s+", " ", str(chi or "")).strip()
    diretto = re.search(r"[^\s<>,;]+@[^\s<>,;]+\.[a-zA-Z]{2,}", chi)
    if diretto:
        ind = diretto[0].lower()
        if not P._EMAIL_RE.fullmatch(ind):
            raise D.Errore(f"«{ind}» non mi sembra un indirizzo giusto: me lo ridici?")
        cl = conn.execute("SELECT id, nome FROM studio_clienti WHERE dealer_id=%s AND lower(email)=%s LIMIT 1", (did, ind)).fetchone()
        nota = cl or conn.execute("SELECT 1 AS x FROM studio_posta WHERE dealer_id=%s AND lower(mittente)=%s LIMIT 1", (did, ind)).fetchone()
        return ind, (cl["nome"] if cl else ind), (cl["id"] if cl else None), bool(nota)
    if not chi:
        raise D.Errore("a chi la mando?")
    trovati = (D.cerca_clienti(conn, did, {"testo": chi}) or {}).get("clienti") or []
    ids = [int(x["id"]) for x in trovati if x.get("id")]
    righe = [dict(x) for x in conn.execute("SELECT id, nome, email FROM studio_clienti WHERE dealer_id=%s AND id = ANY(%s)",
                                           (did, ids)).fetchall()] if ids else []
    uguali = [x for x in righe if str(x["nome"] or "").strip().lower() == chi.lower()]
    righe = uguali or righe
    con = [x for x in righe if P._EMAIL_RE.fullmatch(str(x.get("email") or "").strip().lower())]
    if len(con) == 1:
        return str(con[0]["email"]).strip().lower(), con[0]["nome"], con[0]["id"], True
    if len(con) > 1:
        raise D.Errore(f"di {chi} ne ho {len(con)}: " + ", ".join(str(x["nome"]) for x in con[:4]) + ". Quale?")
    vecchio = conn.execute("SELECT mittente, mittente_nome FROM studio_posta WHERE dealer_id=%s AND mittente LIKE '%%@%%' AND "
                           "mittente_nome ILIKE %s ORDER BY ricevuto DESC LIMIT 1", (did, f"%{chi[:60]}%")).fetchone()
    if vecchio and P._EMAIL_RE.fullmatch(str(vecchio["mittente"]).lower()):
        return str(vecchio["mittente"]).lower(), vecchio["mittente_nome"], None, True
    raise D.Errore(f"di {chi} non ho l'email: dimmela e la mando" if righe else f"non ho nessun {chi} con un'email: dammi l'indirizzo e la mando")


def prepara_nuova(conn, did: int, a: dict) -> tuple[dict, str, dict]:
    """25/12 (titolare: «gli chiedo manda un'email a X, lui la fa subito»): un'email NUOVA, non la risposta a un messaggio."""
    c = P._coll(conn, did, "unipile")
    if not c or c.get("stato") != "attivo":
        raise D.Errore("la tua casella email non è ancora collegata: si fa una volta sola, in Posta > Collega email")
    testo = str(a.get("testo") or "").strip()[:TESTO_INVIO_MAX]
    if not testo:
        raise D.Errore("cosa gli scrivo?")
    ind, nome, cid, noto = _chi_e(conn, did, a.get("a"))
    oggetto = re.sub(r"\s+", " ", str(a.get("oggetto") or "")).strip()[:250] or "Un messaggio dal salone"
    impronta = hashlib.sha256(f"{ind}\n{oggetto}\n{testo}\n{datetime.now(timezone.utc):%Y%m%d%H}".encode()).hexdigest()[:24]
    r = conn.execute(                                         # la stessa email nella stessa ora è la stessa riga: mai due invii
        "INSERT INTO studio_posta (dealer_id, canale, id_esterno, mittente, mittente_nome, oggetto, testo, chi, stato, dati, cliente_id, "
        "riassunto, gestito_il) VALUES (%s, 'email', %s, %s, %s, %s, '', 'cliente', 'gestito', %s, %s, %s, now()) "
        "ON CONFLICT (dealer_id, canale, id_esterno) DO UPDATE SET dati=studio_posta.dati RETURNING id",
        (did, f"uscita:{impronta}", ind, nome, oggetto, D.J({"in_uscita": True}), cid, f"Email scritta da te a {nome}")).fetchone()
    conn.commit()
    breve = re.sub(r"\s+", " ", testo)
    riassunto = f"mando un'email a {nome}" + (f" ({ind})" if nome != ind else "") + f": «{breve[:160]}{'…' if len(breve) > 160 else ''}»"
    mostra = {"tipo": "email", "posta_id": r["id"], "a": ind, "da": c.get("indirizzo"), "oggetto": oggetto, "testo": testo,
              **({} if noto else {"sconosciuto": True})}
    return {"id": int(r["id"]), "testo": testo}, riassunto, mostra


def prepara_invio(conn, did: int, a: dict) -> tuple[dict, str, dict]:
    """PREPARA di invia_email (Jarvis, tasto «Invia» di Posta): controlla tutto e prepara la domanda del sì. Non manda."""
    r = _da_rispondere(conn, did, a)
    c = P._coll(conn, did, "unipile")
    if not c or c.get("stato") != "attivo":
        raise D.Errore("per mandarla dalla tua casella collega prima l'email in Posta (intanto c'è «Rispondi per email»)")
    if r.get("stato") == "annullato" or r.get("chi") != "cliente":
        raise D.Errore("a questo messaggio non si risponde da qui")
    dest = _destinatario(r)
    if not dest:
        raise D.Errore("non ho l'indirizzo email di chi ha scritto")
    gia = _invio(conn, did, r["id"])
    if gia and gia["stato"] in ("inviato", "in_corso"):
        raise D.Errore("a questo messaggio hai già risposto da Studio")
    testo = D.testo(a.get("testo"), TESTO_INVIO_MAX) or ((r.get("bozza") or {}).get("testo") if isinstance(r.get("bozza"), dict) else None)
    if gia and gia["stato"] == "incerto":                     # stesso testo: Unipile riconosce il ritentativo (Idempotency-Key)
        testo = gia["testo"] or testo
    if not testo or not str(testo).strip():
        raise D.Errore("scrivimi il testo della risposta")
    testo = str(testo).strip()[:TESTO_INVIO_MAX]
    oggetto = _oggetto(r)
    chi = r.get("mittente_nome") or (r.get("dati") or {}).get("nome") or dest
    breve = re.sub(r"\s+", " ", testo)
    riassunto = f"mando l'email a {chi} ({dest}) dalla tua casella {c.get('indirizzo') or ''}: «{breve[:160]}{'…' if len(breve) > 160 else ''}»"
    mostra = {"tipo": "email", "posta_id": r["id"], "a": dest, "da": c.get("indirizzo"), "oggetto": oggetto, "testo": testo}
    return {"id": int(r["id"]), "testo": testo}, riassunto, mostra


def _confermato(conn, did: int, pid: int) -> bool:
    """Il «sì» c'è: un'azione invia_email (o un piano che la contiene) per QUESTO messaggio appena presa in carico da
    studio_cervello.decidi. Senza, niente parte (anche se qualcuno chiamasse lo strumento da un'altra strada)."""
    passo = json.dumps([{"strumento": "invia_email", "argomenti": {"id": int(pid)}}])
    r = conn.execute("SELECT 1 FROM studio_azioni WHERE dealer_id=%s AND stato='fatta' AND deciso_il > now() - interval '5 minutes' "
                     "AND ((strumento='invia_email' AND argomenti->>'id' = %s) OR (strumento='piano' AND argomenti->'passi' @> %s::jsonb)) "
                     "LIMIT 1", (did, str(int(pid)), passo)).fetchone()
    return bool(r)


def _corpo_html(testo: str) -> str:
    return "<div>" + "<br>".join(_html.escape(r) for r in str(testo).split("\n")) + "</div>"


def invia(conn, did: int, pid: int, testo: str) -> dict:
    """Manda la risposta dalla casella del salone (una volta sola per messaggio). Da chiamare SOLO dopo il sì."""
    r = P._messaggio(conn, did, {"id": pid})
    c = P._coll(conn, did, "unipile")
    if not c or c.get("stato") != "attivo" or not _id(c.get("chiave")):
        return {"ok": False, "motivo": "la casella email non è collegata: non ho mandato niente"}
    dest = _destinatario(r)
    if not dest or r.get("chi") != "cliente" or r.get("stato") == "annullato":
        return {"ok": False, "motivo": "a questo messaggio non si risponde da qui: non ho mandato niente"}
    gia = _invio(conn, did, pid)
    if gia and gia["stato"] == "inviato":
        return {"ok": True, "gia_inviata": True, "a": dest, "da": c.get("indirizzo")}
    if gia and gia["stato"] == "in_corso":
        return {"ok": False, "motivo": "la sto già mandando: un'email parte una volta sola"}
    if gia and gia["stato"] == "incerto":
        testo = gia["testo"] or testo
    testo = str(testo or "").strip()[:TESTO_INVIO_MAX]
    if not testo:
        return {"ok": False, "motivo": "manca il testo: non ho mandato niente"}
    oggetto = _oggetto(r)
    chiave_ = f"skovo-{did}-{pid}-" + hashlib.sha256(f"{dest}\n{oggetto}\n{testo}".encode()).hexdigest()[:20]
    presa = conn.execute(
        "INSERT INTO studio_posta_invii (dealer_id, posta_id, stato, destinatario, oggetto, testo, chiave) "
        "VALUES (%s, %s, 'in_corso', %s, %s, %s, %s) ON CONFLICT (posta_id) DO UPDATE SET stato='in_corso', "
        "destinatario=EXCLUDED.destinatario, oggetto=EXCLUDED.oggetto, testo=EXCLUDED.testo, chiave=EXCLUDED.chiave, errore=NULL, "
        "creato=now() WHERE (studio_posta_invii.stato IN ('errore', 'incerto') OR (studio_posta_invii.stato='in_corso' AND "
        "studio_posta_invii.creato < now() - interval '10 minutes')) AND studio_posta_invii.dealer_id=EXCLUDED.dealer_id "
        "RETURNING id", (did, pid, dest, oggetto, testo, chiave_)).fetchone()
    conn.commit()
    if not presa:                                             # doppio tocco: l'altro invio l'ha già preso
        return {"ok": False, "motivo": "la sto già mandando: un'email parte una volta sola"}
    nome = P._t(r.get("mittente_nome"), 120)
    u = (r.get("dati") or {}).get("unipile") or {}
    filo = u["email_id"] if (str(r.get("id_esterno") or "").startswith("unipile:") and u.get("account_id") == c["chiave"]
                             and _id(u.get("email_id"))) else None
    if v2():                 # v2: JSON, account nel percorso, risposta nello stesso filo con reply_to_provider_id
        campi = {"to": [{"email": dest, "display_name": nome or dest}], "subject": oggetto, "html": _corpo_html(testo),
                 "plain_text": testo}
        if filo:
            campi["reply_to_provider_id"] = filo
        st, j = _api("POST", f"/v2/{urllib.parse.quote(c['chiave'])}/emails/send", json_=campi)
    else:
        campi = {"account_id": c["chiave"], "to": json.dumps([{"display_name": nome or dest, "identifier": dest}]),
                 "subject": oggetto, "body": _corpo_html(testo)}
        if filo:
            campi["reply_to"] = filo                          # risposta nello stesso filo (id Unipile dell'email ricevuta)
        st, j = _api("POST", "/api/v1/emails", form=campi, headers={"Idempotency-Key": chiave_})
    if 200 <= st < 300:
        est = P._t(j.get("id") if v2() else (j.get("tracking_id") or j.get("provider_id") or j.get("id")), 200)
        conn.execute("UPDATE studio_posta_invii SET stato='inviato', inviato_il=now(), esterno_id=%s WHERE posta_id=%s AND dealer_id=%s",
                     (est, pid, did))
        bz = r.get("bozza") if isinstance(r.get("bozza"), dict) else {}
        conn.execute("UPDATE studio_posta SET stato=CASE WHEN stato='nuovo' THEN 'gestito' ELSE stato END, "
                     "gestito_il=coalesce(gestito_il, now()), bozza=%s WHERE id=%s AND dealer_id=%s",
                     (D.J({**bz, "testo": testo, "inviata": True, "inviata_il": datetime.now(timezone.utc).isoformat()}), pid, did))
        conn.execute("UPDATE studio_avvisi SET letto_il=now() WHERE dealer_id=%s AND chiave IN (%s, %s) AND letto_il IS NULL",
                     (did, f"posta:{pid}", f"posta_ricorda:{pid}"))
        conn.commit()
        log.info("POSTA unipile invio salone=%s id=%s esito=inviato", did, pid)
        return {"ok": True, "inviata": True, "a": dest, "da": c.get("indirizzo"), "stesso_filo": bool(filo)}
    if st in (0, 408, 502, 504):               # 23/12: anche i tempi scaduti del loro server: l'email può essere partita
        stato, motivo = "incerto", ("Unipile non ha risposto: guarda PRIMA nella posta inviata. Solo se non c'è, tocca di nuovo «Invia»"
                                    + ("" if v2() else " (lo stesso messaggio non parte due volte)"))
    elif st == 403 and v2() and "disconnect" in json.dumps(j).lower():
        stato, motivo = "errore", "la casella va ricollegata in Posta. Non ho mandato niente"
        conn.execute("UPDATE studio_posta_collegamenti SET stato='errore', errore=%s, aggiornato=now() WHERE dealer_id=%s AND tipo='unipile'",
                     ("Email da ricollegare", did))
    elif st in (401, 403):
        stato, motivo = "errore", "Unipile non accetta la chiave di Skovo: non ho mandato niente, avvisa l'assistenza"
    elif st == 404:
        stato, motivo = "errore", "la casella non risulta più collegata: ricollegala in Posta. Non ho mandato niente"
        conn.execute("UPDATE studio_posta_collegamenti SET stato='errore', errore=%s, aggiornato=now() WHERE dealer_id=%s AND tipo='unipile'",
                     ("Email da ricollegare", did))
    elif st == 409:
        stato, motivo = "errore", "Unipile ha già ricevuto un invio diverso per questo messaggio: controlla nella posta inviata"
    else:
        stato, motivo = "errore", f"Unipile ha risposto con un errore ({st}): non ho mandato niente, riprova tra poco"
    conn.execute("UPDATE studio_posta_invii SET stato=%s, errore=%s WHERE posta_id=%s AND dealer_id=%s", (stato, motivo[:300], pid, did))
    conn.commit()
    log.warning("POSTA unipile invio salone=%s id=%s esito=%s (%s)", did, pid, stato, st)
    return {"ok": False, "motivo": motivo, "incerto": stato == "incerto"}


def _st_invia(conn, user, a):
    did = user["id"]
    pid = D.intero(a.get("id") or a.get("messaggio_id"), "messaggio")
    if not pid:
        return {"ok": False, "motivo": "dimmi a quale messaggio rispondere"}
    if not _confermato(conn, did, pid):
        log.warning("POSTA unipile invio senza conferma salone=%s id=%s", did, pid)
        return {"ok": False, "motivo": "serve il tuo sì: non ho mandato niente"}
    return invia(conn, did, pid, a.get("testo") or "")


def _esito_invio(out: dict) -> str:
    if out.get("gia_inviata"):
        return "Questa risposta era già partita: non l'ho mandata di nuovo."
    if out.get("inviata"):
        return f"Fatto: email mandata a {out.get('a')} dalla tua casella" + (" (nello stesso filo)." if out.get("stesso_filo") else ".")
    return "Non l'ho mandata: " + str(out.get("motivo") or "qualcosa non va").rstrip(".") + "."


# ------------------------------------------------------------------ per Posta (studio_posta): stato e tasti
def arricchisci(out: dict, email_stato: str | None) -> dict:
    """elenco() di Posta (che legge già lo stato della casella e degli invii, senza query in più): se la casella è
    collegata e, per ogni messaggio, se la risposta si può mandare da qui («Invia») o resta il mailto."""
    attiva_ = email_stato == "attivo"
    out["email_collegata"] = attiva_
    for m in out.get("messaggi") or []:
        i = m.get("invio") or {}
        m["puo_inviare"] = bool(attiva_ and m.get("chi") == "cliente" and m.get("stato") not in ("annullato", "spam")
                                and P._EMAIL_RE.fullmatch(str(m.get("mittente") or "")) and m.get("bozza")
                                and i.get("stato") not in ("inviato", "in_corso"))
    return out


def stato_collegamenti(conn, did: int, out: dict) -> dict:
    out["unipile_disponibile"] = disponibile()
    out["unipile_attesa"] = in_attesa(conn, did) if not out.get("unipile") else False
    out["wa_server_disponibile"] = bool(out["unipile_disponibile"] and v2())       # 14/12: WhatsApp col QR
    if out["wa_server_disponibile"]:
        from . import studio_whatsapp_unipile as WU
        out["wa_server"] = WU.stato(conn, did)
    return out


# ------------------------------------------------------------------ Jarvis
def _st_collega_email(conn, user, a):
    c = P._coll(conn, user["id"], "unipile")
    if c and c.get("stato") == "attivo":
        return {"ok": True, "gia_collegato": True, "indirizzo": c.get("indirizzo")}
    if not disponibile():
        return {"ok": False, "motivo": "il collegamento della posta non è ancora attivo su Skovo: lo completa l'assistenza"}
    return {"ok": True, "link": "/studio#posta-email",
            "istruzioni": "tocca il link (o Posta > Collega email), scegli la casella del salone (Gmail, Outlook, Aruba, Libero...) e tocca Consenti"}


STRUMENTI = [
    ("invia_email", "Manda un'email DALLA CASELLA DEL SALONE. Email NUOVA («manda un'email a Rossi»): a = nome del cliente o "
                    "indirizzo, oggetto, testo completo scritto da te (saluto, contenuto, firma del salone). RISPOSTA a un "
                    "messaggio di Posta: messaggio_id (vuoto senza a: l'ultimo cliente con la risposta pronta), testo solo se il "
                    "titolare la detta o la cambia. Ogni email parte una volta sola. AZIONE IMPORTANTE: chiede conferma.",
     {"a": {"type": "string", "description": "email nuova: nome del cliente o indirizzo"}, "oggetto": {"type": "string"},
      "messaggio_id": {"type": "integer"}, "testo": {"type": "string"}}, [], True),
    ("collega_email", "Dà il link per collegare la casella email del salone (Gmail, Outlook, Aruba, Libero...) o dice se è già collegata.",
     {}, [], False),
]


def _prepara_jarvis(conn, did, a):
    if str(a.get("a") or "").strip() and not (a.get("messaggio_id") or a.get("id")):
        return prepara_nuova(conn, did, a)
    return prepara_invio(conn, did, {"id": a.get("messaggio_id") or a.get("id"), "testo": a.get("testo")})


GESTORI = {"invia_email": _st_invia, "collega_email": _st_collega_email}
PREPARA = {"invia_email": _prepara_jarvis}
ESITO = {"invia_email": _esito_invio}
SEZIONE = {"invia_email": "posta", "collega_email": "posta"}
PROMPT = ("Email dalla casella del salone = invia_email: nuova («manda un'email a Rossi e digli…») o risposta («mandala», "
          "«rispondigli»). Il testo lo scrivi tu, completo e nel tono del salone. Se la casella non è collegata: collega_email. "
          "È partita solo quando lo dice lo strumento.")


# ------------------------------------------------------------------ controllo: collegamenti mai confermati dal titolare
def controllo_pulizia(conn, did: int, adesso: datetime) -> int:
    righe = conn.execute("SELECT nonce, account_id FROM studio_posta_unipile_link WHERE dealer_id=%s AND attivato_il IS NULL "
                         "AND creato < now() - make_interval(hours => %s)", (did, LINK_ORE)).fetchall()
    attivo = (P._coll(conn, did, "unipile") or {}).get("chiave")
    try:                                  # 14/12: anche il WhatsApp collegato (Connect) non si cancella
        wa = {x["remoto"] for x in conn.execute("SELECT remoto FROM studio_connect_account WHERE dealer_id=%s AND canale='whatsapp' "
                                                "AND attivo", (did,)).fetchall()}
    except Exception:
        conn.rollback()
        wa = None
    for r in righe:
        if r["account_id"] and r["account_id"] != attivo and wa is not None and r["account_id"] not in wa:
            _cancella_account(r["account_id"])                # collegata da un link mai confermato: via anche da Unipile
        conn.execute("DELETE FROM studio_posta_unipile_link WHERE nonce=%s AND dealer_id=%s", (r["nonce"], did))
    conn.commit()
    return 0


CONTROLLI = [("posta_unipile_pulizia", controllo_pulizia)]


# ------------------------------------------------------------------ rotte
def _api_rotta(fn, chiavi=()):
    async def rotta(request: Request):
        from . import studio_api as SA
        return await SA.api(fn, chiavi)(request)
    return rotta


async def collega(request: Request, canale: str = "email"):
    """Con l'accesso di Studio: il link di Unipile + il cookie che lega il collegamento a questo browser (canale email o,
    da /api/studio/whatsapp/collega, whatsapp)."""
    from starlette.concurrency import run_in_threadpool
    from . import studio_api as SA
    u = SA._utente(request)

    def lavoro():
        with P._app().connect() as conn:
            try:
                return link(conn, u["id"], {"canale": canale}), 200
            except D.Errore as e:
                conn.rollback()
                return str(e), 400
    out, st = await run_in_threadpool(lavoro)
    if st != 200:
        return JSONResponse({"ok": False, "error": out, "errore": out}, status_code=st)
    r = JSONResponse({"ok": True, "url": out["url"]})
    r.set_cookie(COOKIE, out["nonce"], max_age=LINK_ORE * 3600, httponly=True, secure=P._base_url().startswith("https"),
                 samesite="lax", path=PERCORSO)
    return r


async def ritorno(request: Request):
    """success_redirect_url di Unipile: il titolare torna su Studio (suo accesso + cookie del link) = seconda conferma."""
    from starlette.concurrency import run_in_threadpool
    from . import studio_api as SA
    n = str(request.query_params.get("n") or "")
    stato_v2 = _nome_valido(request.query_params.get("state"))      # v2: lo state firmato porta il nonce
    if not n and stato_v2:
        n = stato_v2[1]
    cookie = request.cookies.get(COOKIE) or ""

    dove = "whatsapp" if str(request.query_params.get("provider") or "").lower() == "whatsapp" else "email"

    def esito(v):
        r = RedirectResponse(f"/studio#posta-{dove}-{v}", status_code=303)
        if v != "accedi":
            r.delete_cookie(COOKIE, path=PERCORSO)
        return r
    # 13/12 notte: al ritorno da Unipile l'accesso di Studio non c'è (viaggia nell'intestazione, non in un cookie): in
    # produzione finiva sempre su «Entra in Studio». Nel v2 il salone è nello state FIRMATO da noi e il cookie del link
    # lega il ritorno a questo browser: bastano loro (la casella la conferma sempre e solo l'evento firmato). Nel v1 serve l'accesso.
    try:
        did = int(SA._utente(request)["id"])
    except Exception:
        if not stato_v2:
            return esito("accedi")
        did = int(stato_v2[0])
    if stato_v2 and int(stato_v2[0]) != did:
        return esito("errore")
    if not (n and cookie and re.fullmatch(r"[A-Za-z0-9_\-]{20,64}", n) and hmac.compare_digest(cookie.encode(), n.encode())):
        return esito("errore")

    def lavoro():
        with P._app().connect() as conn:
            try:
                return conferma_browser(conn, did, n)
            except Exception as e:
                conn.rollback()
                log.warning("POSTA unipile ritorno: %s", type(e).__name__)
                return "errore"
    return esito(await run_in_threadpool(lavoro))


async def conferma(request: Request):
    """Come il ritorno, dalla pagina (se Unipile non ha rimandato il titolare su Studio): accesso + cookie."""
    from starlette.concurrency import run_in_threadpool
    from . import studio_api as SA
    u = SA._utente(request)
    SA._valida(await SA._corpo(request))                    # come le altre rotte: JSON non valido -> 400 chiaro
    cookie = request.cookies.get(COOKIE) or ""
    if not re.fullmatch(r"[A-Za-z0-9_\-]{20,64}", cookie):
        return JSONResponse({"ok": False, "error": "Apri il collegamento da questo telefono o computer: tocca di nuovo «Collega email»"},
                            status_code=400)

    def lavoro():
        with P._app().connect() as conn:
            return conferma_browser(conn, u["id"], cookie)
    v = await run_in_threadpool(lavoro)
    r = JSONResponse({"ok": v != "errore", "esito": v}, status_code=200 if v != "errore" else 400)
    if v != "attesa":
        r.delete_cookie(COOKIE, path=PERCORSO)
    return r


async def notifica_rotta(request: Request):
    from starlette.concurrency import run_in_threadpool
    corpo = await request.body()
    if len(corpo) > 65536:
        return JSONResponse({"ok": False}, status_code=413)
    j = _j(corpo)
    if not j:
        try:                                                  # "format": "form" (per prudenza)
            j = {k: v[0] for k, v in urllib.parse.parse_qs(corpo.decode("utf-8", "ignore")).items()}
        except Exception:
            j = {}
    t = str(request.query_params.get("t") or "")

    def lavoro():
        with P._app().connect() as conn:
            try:
                return notifica(conn, t, j)
            except Exception as e:
                conn.rollback()
                log.warning("POSTA unipile notifica: %s", type(e).__name__)
                return {"ok": False, "error": "errore"}, 500
    out, st = await run_in_threadpool(lavoro)
    return JSONResponse(out, status_code=st)


async def webhook(request: Request):
    from starlette.background import BackgroundTask
    from starlette.concurrency import run_in_threadpool
    corpo = await request.body()
    if len(corpo) > P.CORPO_MAX:
        return JSONResponse({"ok": False, "error": "troppo grande"}, status_code=413)
    if not disponibile():
        return JSONResponse({"ok": False, "error": "non configurato"}, status_code=503)
    due = v2()
    if due:                 # v2: consegna firmata da Unipile (HMAC del corpo grezzo con il secret dell'endpoint)
        firma_ = request.headers.get(FIRMA_V2) or ""
        ok = bool(firma_) and await run_in_threadpool(lambda: verifica_firma_v2(_segreto_v2(), firma_, corpo))
    else:
        h = request.headers.get(HEADER_AUTH) or ""
        ok = bool(h) and hmac.compare_digest(h.encode(), segreto_webhook().encode())
    if not ok:
        log.warning("POSTA unipile webhook senza segreto valido")
        return JSONResponse({"ok": False, "error": "non autorizzato"}, status_code=401)
    j = _j(corpo)
    if not j:
        return JSONResponse({"ok": False, "error": "JSON non valido"}, status_code=400)

    def lavoro():
        nonlocal j
        with P._app().connect() as conn:
            try:
                if due:
                    out, dopo, mail = evento_v2(conn, j)
                    j = mail or j
                    return out, dopo
                return smista(conn, j)
            except Exception as e:
                conn.rollback()
                log.warning("POSTA unipile webhook: %s", type(e).__name__)
                return {"ok": False, "error": "errore"}, None
    out, dopo = await run_in_threadpool(lavoro)
    if out.get("ok") is False:
        return JSONResponse(out, status_code=500)              # Unipile riprova: il doppione si scarta
    # Unipile vuole un 200 entro 30 secondi: si risponde subito, la lettura (IA, allegati) si fa dopo
    return JSONResponse(out, background=BackgroundTask(_elabora_dopo, dopo[0], dopo[1], j) if dopo else None)


def _r_prepara_invio(conn, did, a):
    """Tasto «Invia» di Posta: prepara l'azione che aspetta il «Sì» (stessa strada dei sì di Jarvis). Non manda."""
    from . import studio_cervello as C
    out = C.prepara_azione(conn, did, "invia_email", {"messaggio_id": a.get("id"), "testo": a.get("testo")})
    if out.get("errore"):
        raise D.Errore(out["errore"])
    return {"ok": True, "azione_id": out["azione_id"], "riassunto": out["riassunto"], "mostra": out.get("mostra")}


ROTTE = [
    Route(f"{PERCORSO}/collega", collega),
    Route(f"{PERCORSO}/ritorno", ritorno),
    Route(f"{PERCORSO}/conferma", conferma, methods=["POST"]),
    Route(f"{PERCORSO}/notifica", notifica_rotta, methods=["POST"]),
    Route(f"{PERCORSO}/webhook", webhook, methods=["POST"]),
    Route(f"{PERCORSO}/scollega", _api_rotta(scollega), methods=["POST"]),
    Route("/api/studio/posta/{id:int}/invia", _api_rotta(_r_prepara_invio, ("id",)), methods=["POST"]),
]
