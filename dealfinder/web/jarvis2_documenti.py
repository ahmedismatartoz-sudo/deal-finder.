"""I documenti che Jarvis fa aprire (27/12): PDF, contratti, fatture, foto. Un link toccato sulla scheda si apre fuori dalla pagina (un'altra
scheda, il visore dell'iPhone, chi scarica i file) e lì l'accesso di Studio non c'è: sta nel telefono e viaggia solo nelle richieste della pagina.

Perciò sulla scheda il link diventa /documento/<gettone>/<nome>: vale al massimo mezz'ora, per QUEL documento e per chi l'ha chiesto. Il gettone
porta indirizzo, salone, apparecchio (l'impronta, mai la sessione) e scadenza, firmati con il segreto dell'app. All'apertura si rifanno TUTTI i
controlli di prima, con la stessa funzione della rotta vera: sessione ancora aperta, permessi, documento di quel salone. Uscito dall'account, il
link non apre più niente.

  GET  /documento/{gettone}/{nome}     il documento, o una paginetta che dice perché no (mai JSON)
  POST /api/studio/documento/apri             {percorso} -> {link} firmato: il documento aperto in una scheda nuova dal gestionale
  POST /api/studio/j2/documento        {link} -> {link} rinnovato: la scheda può restare aperta ore
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import time
import unicodedata
from urllib.parse import unquote

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import HTMLResponse
from starlette.routing import Route

DURA_S, PASSO_S = 1800, 300            # fra 25 e 30 minuti: la scadenza va a passi di 5, così la stessa scheda ha lo stesso link


def _app():
    from . import app as A
    return A


def _chat(request):
    from . import studio_chat as M
    return M._file_risposta(request, False)


def _pratica(request):
    from . import gestionale_pratica as M
    return M.scarica_documento(request)


def _foto(request):
    from . import gestionale as M
    return M.foto_zip(request)


def _fattura(request):
    from . import studio_api as M
    return M.fattura_xml(request)


def _archivio(request):
    from . import studio_squadra as M
    return M._documento(request)


def _nota(request):
    from . import studio_officina as M
    return M._nota_xml(request)


# SOLO questi indirizzi si possono firmare: ognuno apre un documento, e chi risponde è la funzione della rotta vera. Il resto resta com'è
APRE = [(re.compile(p), f, nome) for p, f, nome in (
    (r"/api/studio/chat/file/(\d{1,18})", _chat, "documento"),
    (r"/api/studio/squadra/documento/(\d{1,18})", _archivio, "documento"),
    (r"/api/gestionale/pratica/documento/(\d{1,18})(?:\?inline=1)?", _pratica, "documento"),
    (r"/api/gestionale/auto/(\d{1,18})/foto\.zip", _foto, "foto.zip"),
    (r"/api/studio/lavori/(\d{1,18})/fattura\.xml", _fattura, "fattura.xml"),
    (r"/api/studio/officina/lavori/(\d{1,18})/nota_credito\.xml", _nota, "nota-di-credito.xml"))]
SI_VEDONO = ("application/pdf", "image/jpeg", "image/png")      # si aprono sullo schermo; gli altri (Word, Excel, zip) si scaricano


def _quale(percorso):
    for modello, apri, nome in APRE:
        m = modello.fullmatch(percorso) if isinstance(percorso, str) else None
        if m:
            return int(m.group(1)), apri, nome
    return None


def nome_pulito(nome) -> str:
    """«Preventivo Golf Rossi 27-12.pdf» -> «Preventivo-Golf-Rossi-27-12.pdf»: un nome che ogni telefono salva com'è."""
    n = unicodedata.normalize("NFKD", str(nome or "")).encode("ascii", "ignore").decode()
    return re.sub(r"-*\.-*", ".", re.sub(r"[^A-Za-z0-9.]+", "-", n)).strip("-.")[-100:] or "documento"


def _in_vista(nome, scorta: str) -> str:
    """Il nome nell'indirizzo finisce nei registri del server: solo che cos'è («Preventivo.pdf»), mai il cliente. Quello intero lo dà il documento."""
    m = re.match(r"(?i)(preventivo|proposta|contratto|fattura|lettera|dichiarazione|procura|ricevuta|garanzia|foto)?.*?(\.(?:pdf|docx|xlsx|csv|pptx|xml|zip|jpe?g|png|txt|mp3))?$", nome_pulito(nome))
    return ((m.group(1) or "documento").capitalize() + m.group(2).lower()) if m and m.group(2) else scorta


def _firma(carico: str) -> str:
    from .auth import _secret
    return hmac.new(_secret(), b"jarvis-documento:" + carico.encode(), hashlib.sha256).hexdigest()


def link(u: dict, percorso: str, nome: str = "", adesso: float | None = None) -> str:
    """L'indirizzo firmato di un documento; quello che non è un documento torna com'era. Non serve sapere qui se il documento è suo:
    lo controlla chi lo apre, con il salone e l'apparecchio scritti nel gettone."""
    q = _quale(percorso)
    if not q:
        return percorso
    from . import studio_cervello as C
    scade = int((adesso or time.time()) // PASSO_S * PASSO_S) + DURA_S
    carico = base64.urlsafe_b64encode(json.dumps([percorso, int(u["id"]), C.apparecchio(u) or "", scade], separators=(",", ":")).encode()).decode().rstrip("=")
    return f"/documento/{carico}.{_firma(carico)}/{_in_vista(nome, q[2])}"


def _leggi(gettone: str) -> tuple | None:
    """(percorso, salone, apparecchio, scade) se la firma è nostra, scaduto o no."""
    carico, _, firma = str(gettone or "").partition(".")
    if not hmac.compare_digest(firma.encode(), _firma(carico).encode()):
        return None
    try:
        p, did, da, scade = json.loads(base64.urlsafe_b64decode(carico + "=" * (-len(carico) % 4)))
    except Exception:
        return None
    return (p, did, da, scade) if _quale(p) else None


def firma_esito(u: dict, out: dict, adesso: float | None = None) -> dict:
    """La risposta per la pagina, con i link dei documenti firmati. È una copia: nel database restano gli indirizzi veri, che non scadono."""
    c = out.get("carta") if isinstance(out, dict) else None
    if not isinstance(c, dict) or not any(isinstance(r, dict) and _quale(r.get("link")) for r in c.get("righe") or []):
        return out
    righe = [{**r, "link": link(u, r["link"], str(r.get("testo") or ""), adesso)} if isinstance(r, dict) and r.get("link") else r for r in c["righe"]]
    return {**out, "carta": {**c, "righe": righe}}


# ------------------------------------------------------------------ aprire
def paginetta(titolo: str, testo: str, tasto: str, dove: str, stato: int) -> HTMLResponse:
    from html import escape
    return HTMLResponse(
        "<!doctype html><html lang='it'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><meta name='robots' content='noindex'>"
        f"<title>{escape(titolo)}</title><style>:root{{color-scheme:light dark}}body{{font:17px/1.45 system-ui,sans-serif;margin:0;min-height:100vh;display:grid;place-items:center;text-align:center}}"
        "main{padding:24px;max-width:340px}h1{font-size:22px;margin:0 0 8px}p{margin:0 0 24px;opacity:.75}"
        "a{display:block;padding:15px 24px;border-radius:14px;background:#0a66ff;color:#fff;text-decoration:none;font-weight:600}</style>"
        f"<main><h1>{escape(titolo)}</h1><p>{escape(testo)}</p><a href='{escape(dove)}'>{escape(tasto)}</a></main></html>",
        status_code=stato, headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"})


def errore(stato: int, messaggio: str) -> HTMLResponse:
    """Un errore di accesso su una pagina aperta dal browser."""
    if stato == 401:
        return paginetta("Entra per continuare", "Per aprire questa pagina devi entrare nel tuo account.", "Entra", "/#/entra", 401)
    return paginetta("Non si apre", messaggio or "Riprova tra poco.", "Torna a Skovo", "/studio", stato)


def apro(percorso: str) -> HTMLResponse | None:
    """30/12: «Scarica PDF» dal gestionale apre l'indirizzo vero in una scheda nuova, senza l'accesso (sta nella memoria del telefono, non nel
    cookie): usciva «Entra» e si finiva su Affari. Qui la pagina chiede il link firmato con l'accesso già salvato e il documento si apre."""
    if not _quale(percorso):
        return None
    r = paginetta("Apro il documento…", "Un attimo.", "Entra", "/#/entra", 401)
    corpo = r.body.decode().replace("<a href=", "<a hidden href=").replace("a{display:block;", "a[hidden]{display:none!important}a{display:block;")
    corpo = corpo.replace("</main>", '</main><script src="/static/scovo/documento.js?v=1"></script><noscript><a href="/#/entra">Entra</a></noscript>')
    return HTMLResponse(corpo, status_code=401, headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"})


def naviga(request: Request) -> bool:
    """Un indirizzo aperto dal browser (un link toccato, l'indirizzo scritto a mano), non una richiesta fatta dalla pagina."""
    h = request.headers
    return request.method in ("GET", "HEAD") and not h.get("authorization") and (h.get("sec-fetch-mode") == "navigate" or "text/html" in h.get("accept", ""))


SCADUTO = ("Il link è scaduto", "Riapri Jarvis e tocca di nuovo il documento.", "Apri Jarvis", "/studio/jarvis")


def _sessione(did: int, da: str) -> str | None:
    """La sessione aperta con quell'impronta: nel link c'è solo l'impronta."""
    from . import studio_cervello as C
    with _app().connect() as conn:
        righe = conn.execute("SELECT id FROM dealer_sessions WHERE dealer_id=%s AND revoked_at IS NULL", (did,)).fetchall()
    return next((str(r["id"]) for r in righe if da and hmac.compare_digest(C.apparecchio({"sid": str(r["id"])}) or "", da)), None)


def _apri(request: Request):
    A = _app()
    letto = _leggi(request.path_params["gettone"])
    if not letto or not time.time() < letto[3] <= time.time() + DURA_S + PASSO_S:
        return paginetta(*SCADUTO, 403)
    percorso, did, da, _ = letto
    sid = _sessione(did, da)
    if not sid:
        return errore(401, "")
    n, apri, _nome = _quale(percorso)
    dentro = Request({**request.scope, "path": percorso.partition("?")[0], "path_params": {"id": n}, "query_string": b"", A.UTENTE_FIRMATO: {"id": did, "sid": sid}})
    try:
        r = apri(dentro)
    except A.HTTPError as e:
        return errore(e.status, e.message)
    come = r.headers.get("content-disposition", "")
    detto = re.search(r"filename\*=UTF-8''(\S+)", come) or re.search(r'filename="([^"]+)"', come)
    mostra = r.headers.get("content-type", "").split(";")[0] in SI_VEDONO
    r.headers["Content-Disposition"] = f'{"inline" if mostra else "attachment"}; filename="{nome_pulito(unquote(detto.group(1)) if detto else _nome)}"'
    r.headers["Cache-Control"] = "private, no-store"
    r.headers["X-Robots-Tag"] = "noindex, nofollow"
    if mostra and "content-security-policy" in r.headers:       # «sandbox» spegne il lettore di PDF di Chrome; un PDF o una foto non eseguono niente nel sito
        del r.headers["content-security-policy"]
    return r


async def documento(request: Request):
    return await run_in_threadpool(_apri, request)


async def rinnova(request: Request):
    """La scheda è aperta da un po': lo stesso documento con una scadenza nuova, solo a chi è entrato ed è dello stesso salone."""
    from . import studio_api as SA
    from . import studio_voce_live as VL
    u = VL._utente(request)
    a = SA._valida(await SA._corpo(request))
    m = re.fullmatch(r"(?:https?://[^/]+)?/documento/([^/?#]+)/([^/?#]*)", str(a.get("link") or ""))
    letto = _leggi(m.group(1)) if m else None
    if not letto or letto[1] != u["id"]:
        _app().err(400, "Documento non riconosciuto")
    return SA._json({"ok": True, "link": link(u, letto[0], m.group(2))})


async def firma(request: Request):
    """Dal vero indirizzo di un documento al link firmato, per chi è entrato. Se il documento è suo lo controlla chi lo apre."""
    from . import studio_api as SA
    u = await run_in_threadpool(SA._utente, request)
    percorso = str(SA._valida(await SA._corpo(request)).get("percorso") or "")
    if not _quale(percorso):
        _app().err(400, "Documento non riconosciuto")
    return SA._json({"ok": True, "link": link(u, percorso)})


ROTTE = [Route("/documento/{gettone}/{nome}", documento), Route("/api/studio/documento/apri", firma, methods=["POST"]), Route("/api/studio/j2/documento", rinnova, methods=["POST"])]
