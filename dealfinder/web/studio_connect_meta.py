"""Connect: i messaggi privati di Instagram e Messenger con le API UFFICIALI di Meta (14/12).

Stessa app Meta della pubblicazione (studio_social: META_APP_ID, META_APP_SECRET, Facebook Login for Business), con
in più i permessi dei messaggi: pages_messaging (Messenger), instagram_manage_messages (Instagram), pages_manage_metadata
(per iscrivere la Pagina al webhook). Meta li concede ai saloni solo dopo la revisione dell'app (App Review); prima
funzionano per chi ha un ruolo nell'app (amministratori, tester).

Giro:
  - collegamento (dopo l'OAuth di Meta in studio_social._ritorno_meta): si leggono i permessi DAVVERO concessi
    (/me/permissions); con quelli dei messaggi la Pagina si iscrive al webhook (POST /{page}/subscribed_apps
    subscribed_fields=messages) e Messenger e Instagram diventano profili Connect (lettura + risposta). Senza, niente:
    la pubblicazione funziona come prima;
  - webhook /api/studio/meta/webhook: GET di verifica (hub.verify_token = verify_token(), da copiare nel pannello Meta),
    POST firmato X-Hub-Signature-256 (HMAC-SHA256 del corpo con META_APP_SECRET). object 'page' = Messenger (entry.id =
    Pagina), object 'instagram' = Instagram (entry.id = account Instagram): i messaggi vanno nella Inbox Connect; gli
    echi (is_echo) e i messaggi senza testo né allegati si scartano; Meta riprova: i doppioni si riconoscono dal mid;
  - risposte (rispondi_cliente, dopo il sì): POST /{page}/messages con il token della Pagina, recipient = id del
    cliente sul canale, messaging_type RESPONSE. Solo entro 24 ore dall'ultimo messaggio del cliente (regola di Meta).
Token e id dei clienti: cifrati o nel database, mai nei log.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import threading
from datetime import datetime, timedelta, timezone

from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse
from starlette.routing import Route

from . import studio_dati as D

log = logging.getLogger("studio")

PERMESSI_DM = {"facebook": "pages_messaging", "instagram": "instagram_manage_messages"}
FINESTRA_ORE = 24                          # Meta: si risponde entro 24 ore dall'ultimo messaggio del cliente
TESTO_MAX_BYTE = 1000                      # Instagram: 1000 byte per messaggio
CORPO_MAX = 512 * 1024
PERCORSO = "/api/studio/meta/webhook"


def _S():
    from . import studio_social as S
    return S


def verify_token() -> str:
    """Il «Verify Token» da scrivere nel pannello Meta (Webhooks): ricavato dal segreto del sito, sempre uguale."""
    from .auth import _secret
    try:
        k = _secret()
    except Exception:
        return ""
    return hmac.new(k, b"skovo-meta-webhook-v1", hashlib.sha256).hexdigest()[:32] if k else ""


def firma_valida(intestazione: str, corpo: bytes) -> bool:
    seg = os.environ.get("META_APP_SECRET") or ""
    m = re.fullmatch(r"sha256=([0-9a-fA-F]{64})", str(intestazione or "").strip())
    if not seg or not m:
        return False
    atteso = hmac.new(seg.encode(), corpo or b"", hashlib.sha256).hexdigest()
    return hmac.compare_digest(atteso, m.group(1).lower())


# ------------------------------------------------------------------ collegamento (dopo l'OAuth di studio_social)
def concessi(token_utente: str) -> set:
    S = _S()
    st, j = S._get(f"{S.GRAFO}/{S._ver()}/me/permissions", {"access_token": token_utente})
    if st != 200:
        return set()
    return {str(p.get("permission")) for p in (j.get("data") or []) if isinstance(p, dict) and p.get("status") == "granted"}


def dopo_collegamento(conn, did: int, token_utente: str, pagina: dict) -> dict:
    """Con i permessi dei messaggi: Pagina iscritta al webhook e profili Connect per Messenger e Instagram."""
    from . import studio_connect as C
    S = _S()
    p_id, p_tok = str(pagina.get("id") or ""), str(pagina.get("access_token") or "")
    if not (p_id and p_tok):
        return {"messaggi": False}
    dati = concessi(token_utente)
    canali = {}
    ig = pagina.get("instagram_business_account") or {}
    if PERMESSI_DM["facebook"] in dati:
        canali["facebook"] = (p_id, (pagina.get("name") or "Pagina Facebook")[:80])
    if PERMESSI_DM["instagram"] in dati and ig.get("id"):
        canali["instagram"] = (str(ig["id"]), ("@" + str(ig.get("username") or "").lstrip("@"))[:80])
    if not canali:
        return {"messaggi": False, "motivo": "permessi"}
    if "pages_manage_metadata" in dati:
        st, j = S._post_form(f"{S.GRAFO}/{S._ver()}/{p_id}/subscribed_apps",
                             {"subscribed_fields": "messages", "access_token": p_tok})
        if st != 200 or not j.get("success"):
            log.warning("META dm: Pagina non iscritta al webhook (%s) salone=%s", st, did)
    vecchi = conn.execute("SELECT id, canale, remoto FROM studio_connect_account WHERE dealer_id=%s AND canale IN "
                          "('facebook','instagram') AND attivo", (did,)).fetchall()
    for canale, (remoto, nome) in canali.items():
        C.collega(conn, did, canale, remoto, nome, ["lettura", "risposta"], {"page_token": p_tok, "page_id": p_id})
    for v in vecchi:                                   # profili di un'altra Pagina: spenti
        if canali.get(v["canale"], (None,))[0] != v["remoto"]:
            C.scollega(conn, did, v["id"])
    conn.commit()
    log.info("META dm collegati salone=%s canali=%s", did, ",".join(sorted(canali)))
    return {"messaggi": True, "canali": sorted(canali)}


# ------------------------------------------------------------------ messaggi in arrivo
def _testo(m: dict) -> str:
    t = str(m.get("text") or "").strip()
    if not t and m.get("attachments"):
        tipi = {str(a.get("type") or "file") for a in m["attachments"] if isinstance(a, dict)}
        t = "[" + ("foto" if tipi <= {"image"} else "video" if tipi <= {"video"} else "vocale" if tipi <= {"audio"} else "allegato") + "]"
    return t[:16000]


def elabora(conn, j: dict) -> dict:
    """Una consegna firmata di Meta -> messaggi nella Inbox Connect. -> conteggi (niente id dei clienti)."""
    from . import studio_connect as C
    canale = {"page": "facebook", "instagram": "instagram"}.get(str(j.get("object") or ""))
    out = {"ricevuti": 0, "ignorati": 0, "doppioni": 0}
    if not canale:
        out["ignorati"] = 1
        return out
    for e in (j.get("entry") or [])[:50]:
        if not isinstance(e, dict):
            continue
        r = conn.execute("SELECT id, dealer_id FROM studio_connect_account WHERE canale=%s AND remoto=%s AND attivo",
                         (canale, str(e.get("id") or ""))).fetchone()
        for ev in (e.get("messaging") or [])[:100]:
            m = ev.get("message") if isinstance(ev, dict) and isinstance(ev.get("message"), dict) else None
            chi = str(((ev or {}).get("sender") or {}).get("id") or "")
            if not r or not m or m.get("is_echo") or m.get("is_deleted") or not re.fullmatch(r"\d{5,30}", chi) \
                    or chi == str(e.get("id")):
                out["ignorati"] += 1
                continue
            testo, mid = _testo(m), str(m.get("mid") or "")[:255]
            if not testo or not mid:
                out["ignorati"] += 1
                continue
            x = C.ricevi(conn, int(r["dealer_id"]), int(r["id"]), chi, mid, testo)
            conn.commit()
            if x.get("duplicato"):
                out["doppioni"] += 1
            else:
                out["ricevuti"] += 1
                _notifica(int(r["dealer_id"]), canale)
                try:                                     # 14/12: l'assistente clienti, se acceso, risponde da solo
                    from . import studio_bot as BOT
                    BOT.nuovo_messaggio(int(r["dealer_id"]), x["chat_id"], "")
                except Exception as e:
                    log.info("META dm: assistente non avvisato (%s)", type(e).__name__)
    return out


def _notifica(did: int, canale: str) -> None:
    if not 8 <= datetime.now(D.ROMA).hour < 22:
        return

    def manda():
        try:
            from . import studio_notifiche as N
            from .studio_posta import _app
            with _app().connect() as conn:
                N.manda(conn, did, {"titolo": {"instagram": "Instagram", "tiktok": "TikTok"}.get(canale, "Messenger"), "tipo": "messaggio",
                                    "tag": "dm-" + canale, "testo": "Nuovo messaggio di un cliente", "url": "/studio?vai=inbox"})
        except Exception as e:
            log.info("META dm: notifica non mandata (%s)", type(e).__name__)
    threading.Thread(target=manda, daemon=True).start()


# ------------------------------------------------------------------ risposte (adattatore di Connect)
def consegna(conn, did: int, chat: dict, testo: str) -> tuple[bool, str | None, str]:
    from .studio_connect import RIFIUTATA, rifiuto_certo
    from .studio_posta import Cifra
    S = _S()
    nome = "Instagram" if chat["canale"] == "instagram" else "Messenger"
    r = conn.execute("SELECT credenziali, attivo FROM studio_connect_account WHERE dealer_id=%s AND id=%s",
                     (did, chat["account_id"])).fetchone()
    cred = (Cifra.togli(r["credenziali"]) or {}) if r and r["attivo"] else {}
    if cred.get("zernio"):                       # 14/12: profilo collegato tramite Zernio (app già approvate)
        from . import studio_zernio as ZE
        return ZE.consegna(conn, did, chat, testo, cred)
    if not cred.get("page_token") or not cred.get("page_id"):
        return False, RIFIUTATA, f"{nome} va ricollegato da Social."
    ultimo = conn.execute("SELECT max(creato) AS t FROM studio_connect_eventi WHERE dealer_id=%s AND chat_id=%s",
                          (did, chat["id"])).fetchone()
    t = ultimo["t"] if ultimo else None
    if t is not None and t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    if not t or datetime.now(timezone.utc) - t > timedelta(hours=FINESTRA_ORE):
        return False, RIFIUTATA, (f"Su {nome} si può rispondere solo entro 24 ore dall'ultimo messaggio del cliente (regola di "
                             "Meta): scrivigli tu dall'app.")
    if chat["canale"] == "instagram" and len(testo.encode()) > TESTO_MAX_BYTE:
        return False, RIFIUTATA, "Su Instagram il messaggio dev'essere più corto: accorcialo."
    st, b, _h = S.HTTP("POST", f"{S.GRAFO}/{S._ver()}/{cred['page_id']}/messages",
                       {"Authorization": f"Bearer {cred['page_token']}", "Content-Type": "application/json"},
                       json.dumps({"recipient": {"id": chat["contatto"]}, "message": {"text": testo},
                                   "messaging_type": "RESPONSE"}).encode())
    j = S._j(b)
    if st == 200 and j.get("message_id"):
        log.info("META dm risposta inviata salone=%s canale=%s", did, chat["canale"])
        return True, str(j["message_id"])[:255], f"Risposta mandata su {nome}."
    log.warning("META dm risposta non partita salone=%s canale=%s (%s)", did, chat["canale"], st)
    if st in (401, 403) or (j.get("error") or {}).get("code") in (190, 200, 10):
        return False, RIFIUTATA, f"{nome} non mi lascia rispondere: ricollegalo da Social (servono i permessi dei messaggi)."
    if rifiuto_certo(st):
        return False, RIFIUTATA, f"{nome} ha rifiutato il messaggio ({st}): non è partito."
    return False, None, f"{nome} non ha confermato l'invio: controlla dall'app prima di riscrivere."


# ------------------------------------------------------------------ rotta del webhook
async def webhook(request: Request):
    from starlette.concurrency import run_in_threadpool
    if request.method == "GET":
        q = request.query_params
        tok = verify_token()
        if q.get("hub.mode") == "subscribe" and tok and hmac.compare_digest(str(q.get("hub.verify_token") or ""), tok):
            return PlainTextResponse(str(q.get("hub.challenge") or "")[:100])
        return JSONResponse({"ok": False}, status_code=403)
    corpo = await request.body()
    if len(corpo) > CORPO_MAX:
        return JSONResponse({"ok": False}, status_code=413)
    if not firma_valida(request.headers.get("x-hub-signature-256") or "", corpo):
        log.warning("META dm webhook con firma non valida")
        return JSONResponse({"ok": False}, status_code=401)
    try:
        j = json.loads(corpo)
    except ValueError:
        return JSONResponse({"ok": False}, status_code=400)

    def lavoro():
        from .studio_posta import _app
        with _app().connect() as conn:
            try:
                return elabora(conn, j if isinstance(j, dict) else {})
            except Exception as e:
                conn.rollback()
                log.warning("META dm webhook: %s", type(e).__name__)
                return None
    out = await run_in_threadpool(lavoro)
    if out is None:
        return JSONResponse({"ok": False}, status_code=500)     # Meta riprova: i doppioni si scartano dal mid
    return JSONResponse({"ok": True, **out})


ROTTE = [Route(PERCORSO, webhook, methods=["GET", "POST"])]
