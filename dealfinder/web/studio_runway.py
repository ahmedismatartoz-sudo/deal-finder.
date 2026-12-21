"""Skovo: ponte verso Runway (21/12, titolare: «automatica»).

Serve a Claude per generare voce, musica, effetti sonori, immagini e scene video (video pubblicitari di Jarvis/Skovo)
SENZA che la chiave di Runway esca dal server:
  * la chiave vera è RUNWAYML_API_SECRET nel gruppo «skovo chiavi» di Render e non viene mai restituita;
  * chi chiama deve mandare l'intestazione X-Skovo-Media con il gettone nostro: qui c'è solo la sua impronta SHA-256
    (IMPRONTA, pubblicabile; il servizio web ha già 300 variabili, il massimo di Render). SKOVO_MEDIA_TOKEN, se c'è,
    vale al suo posto. Per cambiare gettone si cambia IMPRONTA. Senza RUNWAYML_API_SECRET il ponte è spento (404);
  * si possono chiamare solo le generazioni dell'elenco PERCORSI (niente progetti, chiavi, avatar o altro);
  * si scarica solo un file che è nell'uscita di un compito Runway (niente indirizzi a scelta di chi chiama);
  * tetto: RUNWAY_GIORNO generazioni al giorno (predefinito 60).
Rotte (pubbliche per scelta, protette dal gettone):
  POST /api/studio/runway/genera          {"percorso": "text_to_speech", "corpo": {...}}  → risposta di Runway (id)
  GET  /api/studio/runway/compito/{tid}   → stato del compito (output = elenco di indirizzi temporanei)
  GET  /api/studio/runway/scarica/{tid}/{n:int} → il file n del compito, scaricato dal server
"""
from __future__ import annotations

import hmac
import logging
import os
import re
import threading
import time

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

log = logging.getLogger(__name__)

BASE = "https://api.dev.runwayml.com/v1/"
VERSIONE = "2024-11-06"
PERCORSI = {"text_to_video", "image_to_video", "video_to_video", "text_to_image", "image_upscale", "video_upscale",
            "sound_effect", "video_to_audio", "text_to_speech", "speech_to_speech", "text_to_music",
            "voice_isolation"}
IMPRONTA = "d744ebef7627d06d9a4954505d6d84b76c8afb919f2b2fb712f90d3f489b1d3c"
_ID = re.compile(r"^[0-9a-fA-F-]{8,64}$")
_lock = threading.Lock()
_uso: dict[str, int] = {}


def _acceso() -> bool:
    return bool(os.environ.get("RUNWAYML_API_SECRET")) and os.environ.get("SKOVO_MEDIA_TOKEN", "x") != ""


def _controlla(request: Request) -> JSONResponse | None:
    if not _acceso():
        return JSONResponse({"errore": "non trovato"}, status_code=404)
    import hashlib
    dato = request.headers.get("x-skovo-media", "")
    tok = os.environ.get("SKOVO_MEDIA_TOKEN")
    ok = (hmac.compare_digest(dato.encode(), tok.encode()) if tok
          else hmac.compare_digest(hashlib.sha256(dato.encode()).hexdigest(), IMPRONTA))
    if not dato or not ok:
        return JSONResponse({"errore": "non autorizzato"}, status_code=401)
    return None


def _tetto() -> bool:
    oggi = time.strftime("%Y%m%d")
    lim = int(os.environ.get("RUNWAY_GIORNO", "60"))
    with _lock:
        for k in [k for k in _uso if k != oggi]:
            del _uso[k]
        _uso[oggi] = _uso.get(oggi, 0) + 1
        return _uso[oggi] <= lim


def _http(metodo: str, url: str, **kw):
    import httpx
    with httpx.Client(timeout=httpx.Timeout(60, connect=10)) as c:
        return c.request(metodo, url, headers={"Authorization": "Bearer " + os.environ["RUNWAYML_API_SECRET"],
                                               "X-Runway-Version": VERSIONE}, **kw)


async def _esegui(fn):
    from starlette.concurrency import run_in_threadpool
    return await run_in_threadpool(fn)


def _risposta(r) -> JSONResponse:
    try:
        dati = r.json()
    except Exception:
        dati = {"testo": r.text[:500]}
    return JSONResponse(dati, status_code=r.status_code)


async def genera(request: Request):
    no = _controlla(request)
    if no:
        return no
    try:
        dati = await request.json()
    except Exception:
        return JSONResponse({"errore": "JSON non valido"}, status_code=400)
    percorso, corpo = (dati or {}).get("percorso"), (dati or {}).get("corpo")
    if percorso not in PERCORSI or not isinstance(corpo, dict):
        return JSONResponse({"errore": "percorso non consentito", "consentiti": sorted(PERCORSI)}, status_code=400)
    if not _tetto():
        return JSONResponse({"errore": "limite di oggi raggiunto"}, status_code=429)
    r = await _esegui(lambda: _http("POST", BASE + percorso, json=corpo))
    log.info("RUNWAY genera %s → %s", percorso, r.status_code)
    return _risposta(r)


def _compito(tid: str):
    return _http("GET", BASE + "tasks/" + tid)


async def compito(request: Request):
    no = _controlla(request)
    if no:
        return no
    tid = request.path_params["tid"]
    if not _ID.match(tid):
        return JSONResponse({"errore": "id non valido"}, status_code=400)
    return _risposta(await _esegui(lambda: _compito(tid)))


async def scarica(request: Request):
    no = _controlla(request)
    if no:
        return no
    tid, n = request.path_params["tid"], request.path_params["n"]
    if not _ID.match(tid):
        return JSONResponse({"errore": "id non valido"}, status_code=400)

    def lavoro():
        r = _compito(tid)
        if r.status_code != 200:
            return None, r.status_code, ""
        uscite = (r.json() or {}).get("output") or []
        if not (0 <= n < len(uscite)) or not str(uscite[n]).startswith("https://"):
            return None, 404, ""
        import httpx
        with httpx.Client(timeout=httpx.Timeout(120, connect=10), follow_redirects=True) as c:
            f = c.get(uscite[n])
        return f.content, f.status_code, f.headers.get("content-type", "application/octet-stream")
    corpo, stato, tipo = await _esegui(lavoro)
    if corpo is None or stato != 200:
        return JSONResponse({"errore": "file non disponibile"}, status_code=stato if stato != 200 else 404)
    return Response(corpo, media_type=tipo)


ROTTE = [
    Route("/api/studio/runway/genera", genera, methods=["POST"]),
    Route("/api/studio/runway/compito/{tid}", compito),
    Route("/api/studio/runway/scarica/{tid}/{n:int}", scarica),
]
