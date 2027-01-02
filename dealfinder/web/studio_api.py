"""Skovo Studio: pagina /studio e API /api/studio/* (assistente a voce + officina + agenda + magazzino + stock + Germania).

Accesso: utente con il permesso "studio" (dato dal pannello; gli amministratori hanno tutto). Ogni chiamata lavora solo
sui dati del salone dell'utente. Le azioni fatte dai tasti della pagina sono già "confermate" (il titolare ha premuto);
quelle chieste a voce passano dalla conferma (studio_cervello).
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import logging
import math
import os
import re
import threading
import time
from datetime import timedelta

from starlette.requests import Request
from starlette.responses import HTMLResponse, Response
from starlette.routing import Route

from . import studio_cervello as C
from . import studio_dati as D
from . import studio_germania as G

log = logging.getLogger("studio")
PERMESSO = "studio"
STUDIO_LIMITE_GIORNO = int(os.environ.get("STUDIO_LIMITE_GIORNO", "400"))
STUDIO_LIBRETTO_GIORNO = int(os.environ.get("STUDIO_LIBRETTO_GIORNO", "80"))      # letture del libretto con l'AI
STUDIO_GERMANIA_GIORNO = int(os.environ.get("STUDIO_GERMANIA_GIORNO", "120"))     # ricerche su AutoScout24.de
FOTO_MAX = 8 * 1024 * 1024
TESTO_MAX = 5000                       # un campo di testo (la foto del libretto ha il suo limite)
NUMERO_MAX = 10 ** 15
# campi che non sono un valore semplice: il loro tipo (il contenuto lo controlla studio_dati)
STRUTTURATI = {"dati": dict, "letti": (list, str), "operatori": list, "orari": dict, "fornitori": list, "germania": dict,
               "clip": list, "reti": (list, str),      # 12/12 video-social: video da montare (id), social dove pubblicare
               # 15/12 simulazioni: «Salva orari» del calendario social manda {slot: {"1": ["12:30"], ...}}: senza questa
               # riga il tasto rispondeva sempre «Campo non valido: slot» (gli orari li controlla studio_planner.salva_orari)
               "slot": dict,
               "ct_campi": dict, "ct_opzioni": dict, "ct_cliente_dati": dict, "ct_auto_dati": dict, "ct_permuta": dict, "ct_voci": list}      # 02/01: contratto e vendita


def _app():
    from . import app
    return app


def _utente(request: Request) -> dict:
    return _app().richiede(request, PERMESSO)


async def _corpo(request: Request) -> dict:
    """Parametri: dalla query (GET, DELETE) o dal JSON. 12/12 q7: JSON non valido o non oggetto -> 400 chiaro (prima
    diventava {} in silenzio: la richiesta partiva senza i dati); corpo vuoto = nessun parametro."""
    if request.method in ("GET", "HEAD", "DELETE"):
        return dict(request.query_params)
    raw = await request.body()
    if not raw.strip():
        return {}
    try:
        import json
        d = json.loads(raw)
    except (ValueError, UnicodeDecodeError, RecursionError):
        _app().err(400, "Richiesta non valida: JSON non leggibile")
    if not isinstance(d, dict):
        _app().err(400, "Richiesta non valida: serve un oggetto JSON")
    return d


def _semplice(k: str, v) -> bool:
    if v is None or isinstance(v, bool):
        return True
    if isinstance(v, int):
        return abs(v) <= NUMERO_MAX
    if isinstance(v, float):
        return math.isfinite(v) and abs(v) <= NUMERO_MAX
    if isinstance(v, str):
        return len(v) <= (16 * 1024 * 1024 if k == "foto" else TESTO_MAX)      # la foto: limite preciso in _libretto
    return False


def _valida(a: dict) -> dict:
    """12/12 q7: ogni campo è un valore semplice (testo, numero, sì/no) tranne quelli strutturati noti; le chiavi che
    iniziano con "_" sono interne (_id, _lavoro: prima "_lavoro" dall'esterno legava un appuntamento alla scheda di un
    altro salone) e non si accettano dall'esterno."""
    out = {}
    for k, v in a.items():
        k = str(k)
        if k.startswith("_"):
            continue
        tipo = STRUTTURATI.get(k)
        if tipo is not None:
            if v is not None and not isinstance(v, tipo):
                _app().err(400, f"Campo non valido: {k[:40]}")
            if isinstance(v, dict) and (len(v) > 100 or not all(_semplice(str(x), y) for x, y in v.items())
                                        and k not in ("orari", "slot")):
                _app().err(400, f"Campo non valido: {k[:40]}")
            if isinstance(v, list) and len(v) > 200:
                _app().err(400, f"Campo non valido: {k[:40]}")
        elif not _semplice(k, v):
            _app().err(400, f"Campo non valido: {k[:40]}")
        out[k] = v
    return out


def _id_percorso(v: int) -> int:
    """Id dal percorso ({id:int}): oltre il BIGINT il database darebbe errore (500); qui è "non trovato"."""
    if not (0 < v <= D.ID_MAX):
        _app().err(404, "Non trovato")
    return v


try:                                   # errori del database dovuti ai dati (numero fuori misura, testo non numerico)
    from psycopg.errors import DataError as _DataError
except Exception:                      # pragma: no cover - senza psycopg (test)
    class _DataError(Exception):
        pass
ERRORI_DATI = (ValueError, TypeError, OverflowError, _DataError)


def _json(data, status=200):
    return _app().jsonify(data, status)


# ------------------------------------------------------------------ ondata4-velocita: letture ripetute in una richiesta
# Il «buongiorno» (/api/studio/giornata) e il briefing passano da molti moduli e ognuno rilegge le stesse righe piccole
# (impostazioni, regole b2b, esistenza delle tabelle, ore delle stesse schede...): 91 query, ~40 ripetute. Sul database
# di Render ogni andata e ritorno costa ~1 ms. Per le sole rotte GET la connessione passa da LetturaMemo: la STESSA
# SELECT con gli STESSI parametri nella stessa richiesta torna la risposta di prima (copia), finché non arriva una
# scrittura (INSERT/UPDATE/..., commit o rollback: si svuota tutto). Mai le SELECT con effetti (FOR UPDATE, nextval,
# advisory lock, random...) né i risultati grandi. Le POST (azioni, conferme) non lo usano.
_MEMO_NO = re.compile(r"(?is)\bfor\s+(?:update|share|no\s+key|key)\b|\binto\b|\b(?:nextval|setval|set_config|pg_notify|"
                      r"pg_advisory\w*|pg_try_advisory\w*|random|clock_timestamp|timeofday|txid_current|gen_random_uuid|"
                      r"pg_sleep|pg_terminate_backend|pg_cancel_backend)\s*\(")
MEMO_RIGHE_MAX = 500


class _RisMemo:
    __slots__ = ("_r", "rowcount")

    def __init__(self, righe):
        self._r, self.rowcount = righe, len(righe)

    def fetchone(self):
        return self._r[0] if self._r else None

    def fetchall(self):
        return list(self._r)

    def __iter__(self):
        return iter(self._r)


def _copia_righe(righe):
    import copy
    return [copy.deepcopy(r) if isinstance(r, dict) else r for r in righe]


class LetturaMemo:
    """Connessione per una richiesta GET: SELECT identiche ripetute = una sola andata al database (vedi sopra)."""

    def __init__(self, conn):
        self._c = conn
        self._memo: dict = {}
        self.risparmiate = 0

    @staticmethod
    def _chiave(sql, params):
        if not isinstance(sql, str) or not sql.lstrip()[:6].upper() == "SELECT" or _MEMO_NO.search(sql):
            return None
        try:
            p = repr(params)
        except Exception:
            return None
        return (sql, p)

    def execute(self, sql, params=None, *a, **k):
        chiave = None if (a or k) else self._chiave(sql, params)
        if chiave is None:
            self._memo.clear()                   # scrittura (o SELECT con effetti): quello letto prima può essere cambiato
            return self._c.execute(sql, params, *a, **k)
        if chiave in self._memo:
            self.risparmiate += 1
            return _RisMemo(_copia_righe(self._memo[chiave]))
        righe = self._c.execute(sql, params).fetchall()
        if len(righe) <= MEMO_RIGHE_MAX:
            self._memo[chiave] = _copia_righe(righe)
        return _RisMemo(righe)

    def commit(self):
        self._memo.clear()
        return self._c.commit()

    def rollback(self):
        self._memo.clear()
        return self._c.rollback()

    def __getattr__(self, nome):
        return getattr(self._c, nome)


def api(fn, chiavi_path=()):
    """Rotta: autentica, legge parametri (query o JSON) + parametri del percorso, esegue fn(conn, dealer_id, a) in un
    thread con la connessione, trasforma D.Errore in 400 con la frase per l'utente."""
    from starlette.concurrency import run_in_threadpool

    async def rotta(request: Request):
        u = _utente(request)                    # prima l'accesso: chi non ha il permesso non sa nulla dei parametri
        a = _valida(await _corpo(request))
        for k in chiavi_path:
            a[k] = _id_percorso(request.path_params[k])
        sola_lettura = request.method in ("GET", "HEAD")      # ondata4-velocita

        def lavoro():
            tok = C.UTENTE.set(u)              # ondata4-giornata: chi chiede (la sua sessione) per le conferme
            try:
                return _lavoro()
            finally:
                C.UTENTE.reset(tok)

        def _lavoro():
            with _app().connect() as conn_vera:
                conn = LetturaMemo(conn_vera) if sola_lettura else conn_vera
                try:
                    return fn(conn, u["id"], a), 200
                except D.Errore as e:
                    conn.rollback()
                    # "ok": false anche qui: la pagina (e i test di q7) leggono ok sia sui rifiuti sia sugli errori
                    return {"errore": str(e), "error": str(e), "ok": False}, 400
                except ERRORI_DATI as e:       # 12/12 q7: dati di tipo sbagliato -> 400 chiaro, non 500
                    conn.rollback()
                    log.warning("STUDIO %s %s: dati non validi (%s)", request.method, request.url.path,
                                type(e).__name__)
                    return {"errore": "dati non validi", "error": "Dati non validi"}, 400
        out, st = await run_in_threadpool(lavoro)
        return _json(out, st)
    return rotta


# ------------------------------------------------------------------ pagina
_cache: dict = {}


NUOVI = ("studio_nuovo_sfera", "studio_nuovo", "studio_nuovo_jarvis", "studio_nuovo_sezioni", "studio_nuovo_comodo", "studio_nuovo_moto", "studio_nuovo_palco",
         "studio_nuovo_guscio", "studio_scene_officina", "studio_scene_auto", "studio_scene_clienti", "studio_scene_vetrina",
         "studio_telefono")          # sempre l'ultimo: le regole che tengono fluido il telefono


def aspetto_nuovo(html: str) -> str:
    """La stessa pagina con i file studio_nuovo*.css/js al posto di studio_argento.css/js (stessi moduli, stessi dati)."""
    import re
    html = html.replace("<html ", '<html class="nx" ', 1)
    css = re.search(r'<link rel="stylesheet" href="/static/scovo/studio_argento\.css[^>]*>', html)
    js = re.search(r'<script src="/static/scovo/studio_argento\.js[^>]*></script>', html)
    for m in (css, js):
        if m:
            html = html.replace(m.group(0), "".join(m.group(0).replace("studio_argento", n) for n in NUOVI), 1)
    return html


_LINK_CSS = r'<link rel="stylesheet" href="/static/scovo/([\w.]+\.css)\?v=[^"]*">\n?'
_TAG_JS = r'<script src="/static/scovo/([\w.]+\.js)\?v=[^"]*" defer></script>\n?'


def impacca(html: str, cartella, ver: str) -> tuple[str, dict]:
    """21/12 "rendi il sito molto più veloce": tutti i CSS e tutti gli script della pagina nuova in due file soli, nello stesso ordine e
    già compressi (una quarantina di richieste in meno a ogni prima apertura). Un modulo che si rompe non ferma gli altri: ognuno sta
    nel suo try, tranne studio.js che dichiara i nomi comuni a tutti."""
    import gzip
    import re
    css, js = re.findall(_LINK_CSS, html), re.findall(_TAG_JS, html)
    if not css or "studio.js" not in js:
        return html, {}
    foglio = "\n".join(re.sub(r"/\*.*?\*/", "", (cartella / n).read_text(), flags=re.S) for n in css)
    pezzi, dopo = ['"use strict";'], ['"use strict";']          # dopo: le animazioni del palco, un file a parte che la pagina non aspetta
    for n in js:
        t = (cartella / n).read_text()
        (dopo if n.startswith("studio_scene_") else pezzi).append(f"/* {n} */\n{t}" if n == "studio.js" else f"/* {n} */\ntry {{\n{t}\n}} catch (e) {{ setTimeout(() => {{ throw e; }}); }}")
    dentro = {"css": foglio.encode(), "js": "\n;\n".join(pezzi).encode(), "scene": "\n;\n".join(dopo).encode()}
    primo = {"css": True, "js": True}

    def uno(tipo, tag):
        def f(_m):
            if not primo[tipo]:
                return ""
            primo[tipo] = False
            return tag + "\n"
        return f
    html = re.sub(_LINK_CSS, uno("css", f'<link rel="preload" href="/static/scovo/studio-inter.woff2" as="font" type="font/woff2" crossorigin><link rel="stylesheet" href="/studio/pacco.css?v={ver}">'), html)
    html = re.sub(_TAG_JS, uno("js", f'<script src="/studio/pacco.js?v={ver}" defer></script>\n<script src="/studio/pacco.scene?v={ver}" defer fetchpriority="low"></script>'), html)
    return html, {k: (v, gzip.compress(v, 9)) for k, v in dentro.items()}


def pacco(request: Request):
    """/studio/pacco.css e /studio/pacco.js: vedi impacca()."""
    from starlette.responses import Response
    pagina(None)                                                     # prepara (o aggiorna) la memoria
    tipo = request.path_params["tipo"]
    v = (_cache.get("pacco") or {}).get(tipo)
    if not v:
        return Response(status_code=404)
    zip_ok = "gzip" in (request.headers.get("accept-encoding") or "")
    giusta = request.query_params.get("v") == _cache.get("ver")      # versione di un altro rilascio: mai tenuta per un anno
    h = {"Cache-Control": "public, max-age=31536000, immutable" if giusta else "no-cache", "Vary": "Accept-Encoding"}
    if zip_ok:
        h["Content-Encoding"] = "gzip"
    return Response(v[1] if zip_ok else v[0], media_type="text/css" if tipo == "css" else "text/javascript", headers=h)


def pagina(request: Request):
    cartella = _app().SITE
    from . import studio_moduli as M
    extra = [cartella / n for n in M.script() if (cartella / n).exists()]
    from . import studio_stile as SS
    files = [cartella / "studio.html", cartella / "studio.js", cartella / "studio.css", cartella / "app.css", cartella / "studio_scene.js", cartella / "studio_scene.css",
             *(cartella / n for n in ("studio_jarvis_stato.js", "studio_voce_classica.js", "studio_voce_live.js", "studio_jarvis2_porta.js", "studio_argento.js", "studio_argento.css",
                                       *(f"{n}.{e}" for n in NUOVI for e in ("js", "css")))), *extra]
    # ondata 3 manuale: la versione copre anche studio_base.css e tutti i file da cui si ricava (cache lunga sicura)
    tutti = list(dict.fromkeys([*files, cartella / SS.FILE, *SS.file_studio(cartella)]))
    tutti = [f for f in tutti if f.exists()]
    chiave = tuple(f.stat().st_mtime_ns for f in tutti)
    if _cache.get("chiave") != chiave:
        ver = hashlib.sha256(b"".join(f.read_bytes() for f in tutti[1:])).hexdigest()[:10]
        tag = "".join(f'<script src="/static/scovo/{f.name}?v={ver}" defer></script>' for f in extra)
        html = files[0].read_text().replace("__V__", ver).replace("</head>", tag + "</head>", 1)
        if not SS.aggiornato(cartella):         # studio_base.css non rigenerato dopo un cambio: app.css intero (giusto)
            log.warning("STUDIO %s non aggiornato: carico app.css intero (python -m dealfinder.web.studio_stile)", SS.FILE)
            html = html.replace(f"/static/scovo/{SS.FILE}?v=", "/static/scovo/app.css?v=")
        nuova, pacchi = impacca(aspetto_nuovo(html), cartella, ver)
        _cache.update(chiave=chiave, html=html, ver=ver, nuova=nuova, pacco=pacchi)
        _app().versione_statica(ver)
    # 23/12 (titolare: «cancella quello vecchio, lascia solo il design nuovo»): la pagina è sempre quella nuova, per tutti.
    # Il parametro ?aspetto= dei vecchi collegamenti non cambia più nulla. Senza richiesta (prove interne) resta la base.
    nuovo = request is not None
    r = HTMLResponse(_cache["nuova"] if nuovo else _cache["html"],
                     headers={"Cache-Control": "no-cache", "X-Robots-Tag": "noindex, nofollow"})
    return r


# ------------------------------------------------------------------ assistente
async def chiedi(request: Request):
    from starlette.concurrency import run_in_threadpool
    u = _utente(request)
    a = _valida(await _corpo(request))
    testo = str(a.get("testo") or "").strip()
    allegati = []
    if a.get("foto"):                       # 12/12 "tutto": foto mandata in chat (per aggiungi_foto), ridotta come nel gestionale
        import base64
        import re as _re
        from . import gestionale as G
        m = _re.match(r"^data:image/(?:jpeg|png|webp);base64,([A-Za-z0-9+/=\s]+)$", str(a["foto"]))
        raw = base64.b64decode(m.group(1), validate=False) if m else b""
        if len(raw) > G.FOTO_BYTE_MAX:
            _app().err(413, "Foto troppo grande")
        jpg = await run_in_threadpool(G.riduci, raw) if raw else None
        if not jpg:
            _app().err(400, "La foto non si legge: usa un JPEG, PNG o WebP")
        allegati.append(jpg)
        testo = testo or "Ti ho mandato una foto"
    if not testo:
        _app().err(400, "Dimmi qualcosa")

    def lavoro():
        with _app().connect() as conn:
            n = conn.execute("SELECT count(*) AS n FROM service_usage WHERE dealer_id=%s AND service='studio' "
                             "AND at > date_trunc('day', now())", (u["id"],)).fetchone()["n"]
            if n >= STUDIO_LIMITE_GIORNO:
                _app().err(429, "Hai fatto moltissime richieste oggi: riprova domani")
            try:
                from . import assistente
                assistente.ELENCO = _app()._elenco_per
            except Exception:
                pass
            from .studio_scene import attiva
            token_scene = attiva.set(request.headers.get("x-studio-scene") == "1")
            from .studio_carattere import DA_VOCE_LIVE
            token_live = DA_VOCE_LIVE.set(request.headers.get("x-voce-live") == "1")
            try:
                out = C.chiedi(conn, u, testo, _app()._service_gate, _app()._service_log, allegati=allegati or None)
            finally:
                attiva.reset(token_scene)
                DA_VOCE_LIVE.reset(token_live)
            _app()._service_log(conn, u, "studio", not out.get("errore"))
            return out
    return _json(await run_in_threadpool(lavoro))


async def decidi(request: Request):
    from starlette.concurrency import run_in_threadpool
    u = _utente(request)
    aid = _id_percorso(int(request.path_params["id"]))
    si = request.url.path.endswith("/conferma")

    def lavoro():
        with _app().connect() as conn:
            from .studio_scene import attiva
            token_scene = attiva.set(request.headers.get("x-studio-scene") == "1")
            try:
                out = C.decidi_da_tasto(conn, u, aid, si, _app()._service_gate, _app()._service_log)
            finally:
                attiva.reset(token_scene)
            if not out.get("ok") and "niente da confermare" in str(out.get("risposta") or ""):
                # 14/12: già decisa (dalla chat o con un doppio tocco): niente «niente da confermare» detto a voce
                g = conn.execute("SELECT stato FROM studio_azioni WHERE id=%s AND dealer_id=%s AND deciso_il > now() - "
                                 "interval '15 minutes'", (aid, u["id"])).fetchone()
                if g and g["stato"] == ("fatta" if si else "annullata"):       # lo stesso tasto premuto due volte
                    return {"ok": True, "risposta": "", "azioni_chiuse": [aid], "gia_decisa": True}
            return out
    return _json(await run_in_threadpool(lavoro))


def _briefing(conn, did, a):
    return C.briefing(conn, did)


def _giornata(conn, did, a):
    # comodo jarvis-presente: la giornata a passi {frase, elementi} (la pagina la dice e la fa comparire insieme)
    return C.giornata(conn, did, a)


def _avvisi(conn, did, a):
    if a.get("letti"):
        D.segna_letti(conn, did, a["letti"] if isinstance(a["letti"], list) else str(a["letti"]).split(",")[:200])
    att = C.azione_in_attesa(conn, did, C.apparecchio())   # ondata4-giornata: solo quella di questo apparecchio
    # q9: "silenzio" = dalle 22 alle 8 la pagina non legge ad alta voce gli avvisi (regola del cliente)
    az = {"id": att["id"], "riassunto": att["riassunto"]} if att else None
    if att and att["strumento"] == "piano":                 # 12/12 "tutto": il piano si rilegge come elenco
        arg = att["argomenti"] if isinstance(att["argomenti"], dict) else {}
        az["passi"] = [C._passo_testo(p.get("riassunto")) for p in arg.get("passi") or []]
    return {"avvisi": D.avvisi_nuovi(conn, did), "azione": az,
            "silenzio": D.in_silenzio()}


def _dimentica(conn, did, a):
    C.dimentica(conn, did)
    return {"ok": True}


def _seguiti(conn, did, a):
    """15/12: i lavori lunghi partiti dal pannello piccolo di Jarvis o a voce (rotellina, poi l'esito da solo): quelli
    di questo apparecchio in corso o finiti da poco e non ancora visti (studio_chat.seguiti_pannello)."""
    from . import studio_chat as CH
    return CH.seguiti_pannello(conn, did, C.apparecchio())


def _seguiti_visti(conn, did, a):
    from . import studio_chat as CH
    return CH.seguiti_visti(conn, did, C.apparecchio(), a.get("letti"))


# ------------------------------------------------------------------ voce (Cartesia; ripiego sulla voce del telefono)
_voce_uso: dict = {}


_tetti_lock = threading.Lock()


def _tetto(uid: int, kind: str, lim: int, msg: str) -> None:
    """Tetto giornaliero per salone (in memoria): voce, libretto, Germania costano o leggono siti esterni."""
    oggi = time.strftime("%Y%m%d")
    k = (uid, kind, oggi)
    with _tetti_lock:
        for vecchia in [x for x in _voce_uso if x[2] != oggi]:     # 12/12 q7: i giorni passati non restano in memoria
            del _voce_uso[vecchia]
        _voce_uso[k] = _voce_uso.get(k, 0) + 1
        n = _voce_uso[k]
    if n > lim:
        _app().err(429, msg)


def _tetto_voce(uid: int, kind: str) -> None:
    _tetto(uid, kind, int(os.environ.get("STUDIO_VOCE_GIORNO", "600")), "Voce: limite di oggi raggiunto")


async def voce(request: Request):
    from starlette.concurrency import run_in_threadpool
    from . import voce as V
    u = _utente(request)
    a = _valida(await _corpo(request))
    prov = V.provider_studio()
    if not prov:
        _app().err(503, "Voce non configurata: uso quella del telefono")
    if not V.clean(a.get("testo") or ""):
        _app().err(400, "Niente da leggere")             # prima: 502 "la voce non risponde" (e un uso del tetto)
    _tetto_voce(u["id"], "tts")
    imp = await run_in_threadpool(lambda: _con(lambda conn: D.impostazioni(conn, u["id"])))
    try:
        audio = await run_in_threadpool(V.tts, str(a.get("testo") or ""), prov, imp.get("voce"))
    except Exception as e:
        log.warning("STUDIO voce: %s", str(e)[:160])
        _app().err(502, "La voce non risponde: uso quella del telefono")
    return Response(audio, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


async def trascrivi(request: Request):
    from starlette.concurrency import run_in_threadpool
    from . import voce as V
    u = _utente(request)
    prov = V.provider_studio()
    if not prov:
        _app().err(503, "Trascrizione non configurata")
    try:
        dichiarato = int(request.headers.get("content-length") or 0)
    except ValueError:
        dichiarato = 0
    if dichiarato > V.MAX_AUDIO:
        _app().err(413, "Registrazione troppo lunga")
    audio = bytearray()
    async for pezzo in request.stream():                 # 12/12 q7: si legge al massimo MAX_AUDIO (+1), non tutto
        audio += pezzo
        if len(audio) > V.MAX_AUDIO:
            _app().err(413, "Registrazione troppo lunga")
    audio = bytes(audio)
    if not audio:
        _app().err(400, "Registrazione vuota")
    _tetto_voce(u["id"], "stt")
    try:
        testo = await run_in_threadpool(V.stt, audio, request.headers.get("content-type", "audio/webm"), prov)
    except Exception as e:
        log.warning("STUDIO trascrizione: %s", str(e)[:160])
        _app().err(502, "Non ho capito: riprova")
    if _FANTASMA.match(str(testo or "")):              # 14/12: «Grazie.» & c. inventati dalla trascrizione sul silenzio
        log.info("STUDIO trascrizione: scartata una frase da silenzio (%s byte)", len(audio))
        testo = ""
    return _json({"testo": testo})


import re as _re
_FANTASMA = _re.compile(r"^\s*(?:grazie(?:\s+a\s+tutti|\s+per\s+(?:la\s+visione|l'attenzione|aver\s+guardato))?|sottotitoli.*|"
                        r"amara\.org.*|buona\s+visione|\.+|…)\s*[.!…]*\s*$", _re.I)


def _con(fn):
    with _app().connect() as conn:
        return fn(conn)


def _info(conn, did, a):
    from . import voce as V
    sal = conn.execute("SELECT name FROM dealers WHERE id=%s", (did,)).fetchone()
    return {"salone": (sal or {}).get("name"), "voce": bool(V.provider_studio()), "ai": bool(os.environ.get("ANTHROPIC_API_KEY")),
            "impostazioni": D.impostazioni(conn, did), "estensione": _estensione(conn, did),
            "nome": C.nome_titolare(conn, did)}


def _estensione(conn, did) -> bool:
    """comodo-primo-uso: l'estensione Chrome si è fatta viva di recente? (lista «Da completare» della prima volta)"""
    try:
        from . import estensione_prezzi as EP
        return bool(EP.estensione_attiva(conn, did))
    except Exception:
        return False


# ------------------------------------------------------------------ libretto / foto -> dati (accettazione senza scrivere)
LIBRETTO_SYSTEM = """Leggi la foto di un documento di un veicolo italiano (carta di circolazione/libretto, oppure una foto della targa o del cruscotto).
Rispondi SOLO con un JSON: {"targa": "AB123CD"|null, "telaio": "..."|null, "marca": ""|null, "modello": ""|null, "versione": ""|null,
"anno": 2018|null, "immatricolazione": "AAAA-MM-GG"|null, "kw": 0|null, "cilindrata": 0|null, "carburante": "benzina|diesel|gpl|metano|ibrida|elettrica"|null,
"km": 0|null (solo se si legge il contachilometri), "intestatario": "Nome Cognome"|null, "codice_fiscale": ""|null, "indirizzo": ""|null,
"comune": ""|null, "provincia": "XX"|null, "cap": ""|null, "revisione": "AAAA-MM-GG"|null}.
Campi: A targa, B prima immatricolazione, C.2.1/C.2.2 intestatario, D.1 marca, D.3 modello, E telaio, P.1 cilindrata, P.2 kW, P.3 alimentazione.
Non inventare: se un campo non si legge, null."""


def _libretto(conn, did, a):
    from ..ai import client as ai
    foto = a.get("foto")
    if not isinstance(foto, str) or len(foto) > FOTO_MAX * 4 // 3 + 200:
        raise D.Errore("foto non valida (JPEG, PNG o WebP)" if not isinstance(foto, str) else "foto troppo grande")
    m = re.fullmatch(r"data:image/(jpeg|png|webp);base64,([A-Za-z0-9+/=\s]+)", foto)
    if not m:
        raise D.Errore("foto non valida (JPEG, PNG o WebP)")
    try:
        raw = base64.b64decode(re.sub(r"\s+", "", m.group(2)), validate=True)
    except (binascii.Error, ValueError):
        raise D.Errore("foto non valida (JPEG, PNG o WebP)")
    if len(raw) > FOTO_MAX:
        raise D.Errore("foto troppo grande")
    from .gestionale import riduci
    jpg = riduci(raw)
    if not jpg:                                          # 12/12 q7: non un'immagine -> niente chiamata all'AI
        raise D.Errore("la foto non si apre: rifalla")
    _tetto(did, "libretto", STUDIO_LIBRETTO_GIORNO, "Hai letto moltissimi libretti oggi: riprova domani")
    blocco = {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                          "data": base64.b64encode(jpg).decode()}}
    try:
        r = ai.ask_json("studio_libretto", ai.MODEL_DEEP, LIBRETTO_SYSTEM, [blocco, {"type": "text", "text": "Leggi i dati."}],
                        max_tokens=700, usage_sink=ai.db_usage_sink(conn))
    except Exception as e:                               # prima: errore 500 se l'AI non risponde
        conn.rollback()
        log.warning("STUDIO libretto: lettura non riuscita (%s)", type(e).__name__)
        raise D.Errore("non riesco a leggere la foto adesso: scrivi i dati a mano")
    conn.commit()
    d = r.data if isinstance(r.data, dict) else {}
    d = {k: v for k, v in d.items() if isinstance(k, str) and _semplice(k, v)}     # solo valori semplici
    for k in ("targa", "telaio", "marca", "modello", "versione", "intestatario", "codice_fiscale", "indirizzo", "comune",
              "provincia", "cap", "carburante"):
        if d.get(k) is not None:
            d[k] = D.testo(d[k], 200)
    if d.get("targa"):
        d["targa"] = D.targa_pulita(d["targa"])
    log.info("STUDIO libretto letto: commerciante %s, campi %d", did, sum(1 for v in d.values() if v))
    # il veicolo è già noto? (stessa targa)
    if d.get("targa"):
        v = conn.execute("SELECT v.id, c.nome FROM studio_veicoli v LEFT JOIN studio_clienti c ON c.id=v.cliente_id "
                         "WHERE v.dealer_id=%s AND upper(v.targa)=%s", (did, d["targa"])).fetchone()
        if v:
            d["gia_cliente"] = v["nome"]
    return {"dati": d}


def _accetta(conn, did, a):
    """Accettazione da libretto letto + lavoro: cliente (con dati fiscali), veicolo, scheda e, se dato, appuntamento."""
    d = a.get("dati") or {}
    if not isinstance(d, dict):
        raise D.Errore("dati del libretto non validi")
    d = {k: v for k, v in d.items() if not str(k).startswith("_")}
    nome = D.testo(a.get("cliente"), 200) or D.testo(d.get("intestatario"), 200)
    c = D.cliente(conn, did, nome, a.get("telefono"), codice_fiscale=d.get("codice_fiscale"), indirizzo=d.get("indirizzo"),
                  comune=d.get("comune"), provincia=d.get("provincia"), cap=d.get("cap"), email=a.get("email"))
    v = D.veicolo(conn, did, d.get("targa"), c["id"] if c else None, marca=d.get("marca"), modello=d.get("modello"),
                  versione=d.get("versione"), anno=d.get("anno"), km=a.get("km") or d.get("km"), telaio=d.get("telaio"),
                  carburante=d.get("carburante"), dati={k: d[k] for k in ("kw", "cilindrata", "immatricolazione") if d.get(k)})
    if v and d.get("revisione"):
        try:                                             # data letta male dal libretto: si ignora (prima: errore 500)
            rev = D.quando(d["revisione"]).date()
        except D.Errore:
            rev = None
        if rev:
            conn.execute("UPDATE studio_veicoli SET revisione_entro=%s WHERE id=%s AND dealer_id=%s", (rev, v["id"], did))
    conn.commit()
    out = {"cliente": c and c["nome"], "veicolo": D.nome_veicolo(v)}
    if a.get("descrizione"):
        out["lavoro"] = D.apri_lavoro(conn, did, {"descrizione": a["descrizione"], "cliente": c and c["nome"], "_cliente_id": c and c["id"],
                                                  "telefono": a.get("telefono"), "targa": d.get("targa"), "km": a.get("km")})
    if a.get("quando"):
        out["appuntamento"] = D.crea_appuntamento(conn, did, {"quando": a["quando"], "tipo": "officina",
                                                              "titolo": a.get("descrizione") or "Officina",
                                                              "cliente": c and c["nome"], "_cliente_id": c and c["id"],
                                                              "targa": d.get("targa"),
                                                              "_lavoro": (out.get("lavoro") or {}).get("id")})
    return out


# ------------------------------------------------------------------ adattatori REST
def _lavoro_get(conn, did, a):
    return D.lavoro(conn, did, {"_id": a["id"]})


def _con_lavoro(f):
    return lambda conn, did, a: f(conn, did, {**{k: v for k, v in a.items() if k not in ("id", "lavoro_id", "targa", "cliente")},
                                              "_id": a["id"]})


def _ordine(f):
    return lambda conn, did, a: f(conn, did, {**a, "ordine_id": a["id"]})


def _apri_lavoro(conn, did, a):
    # dalla pagina i km sono un campo: testo che non è un numero ('tanti') è un 400 chiaro; a voce (assistente)
    # D.apri_lavoro tiene 'non lo so' come km sconosciuti
    D.intero_voce(a.get("km"), "km", 0, 3_000_000)
    return D.apri_lavoro(conn, did, a)


def _agenda_post(conn, did, a):
    if a.get("id"):
        return D.sposta_appuntamento(conn, did, a)
    return D.crea_appuntamento(conn, did, a)


def _togli_valido(a):
    # dalla pagina 'togli' è l'id di una ricerca: 'abc' o 30 cifre = 400 chiaro (G.cacce, a voce, lo ignora)
    if a.get("togli") not in (None, ""):
        v = G._n(a.get("togli"))
        D.intero(v if v is not None else a.get("togli"), "ricerca")


def _cacce(conn, did, a):
    _togli_valido(a)
    return G.cacce(conn, did, a)


def _cacce_post(conn, did, a):
    """Nuova ricerca continua (solo POST: prima anche un GET con ?marca= la creava) o "togli"."""
    if a.get("marca"):
        return G.salva_caccia(conn, did, a)
    _togli_valido(a)
    return G.cacce(conn, did, a)


def _germania(conn, did, a):
    if not a.get("marca"):
        return G.cerca(conn, did, a)
    _tetto(did, "germania", STUDIO_GERMANIA_GIORNO, "Hai fatto moltissime ricerche in Germania oggi: riprova domani")
    return G.cerca(conn, did, a)


def fattura_xml(request: Request):
    u = _utente(request)
    lid = _id_percorso(int(request.path_params["id"]))
    with _app().connect() as conn:
        x = D.fattura_xml(conn, u["id"], lid)
    if not x:
        _app().err(404, "Fattura non trovata")
    xml, nome = x
    nome = re.sub(r"[^A-Za-z0-9_.-]", "_", str(nome or "fattura.xml"))[:100]
    return Response(xml.encode("utf-8"), media_type="application/xml",
                    headers={"Content-Disposition": f'attachment; filename="{nome}"', "Cache-Control": "no-store",
                             "X-Content-Type-Options": "nosniff"})


def _auto_stock(conn, did: int, a: dict) -> dict:
    """01/01: toccando un'auto dello Stock si vede quello che Jarvis ci ha segnato: costi, soldi del cliente, documenti."""
    from . import studio_documenti as DOC, studio_incassi as INC, studio_stock as ST
    u = {"id": did, "role": "commerciante"}
    return {"costi": ST.spese_auto(conn, u, {"id": a["id"]}), "soldi": INC.pagamenti_auto(conn, u, {"id": a["id"]}),
            "documenti": DOC.documenti(conn, u, {"auto_id": a["id"]})["documenti"]}


ROTTE = [
    Route("/studio", pagina),
    Route("/studio/pacco.{tipo:str}", pacco),
    Route("/api/studio/info", api(_info)),
    Route("/api/studio/chiedi", chiedi, methods=["POST"]),
    Route("/api/studio/azioni/{id:int}/conferma", decidi, methods=["POST"]),
    Route("/api/studio/azioni/{id:int}/annulla", decidi, methods=["POST"]),
    Route("/api/studio/briefing", api(_briefing)),
    Route("/api/studio/giornata", api(_giornata)),
    Route("/api/studio/avvisi", api(_avvisi), methods=["GET", "POST"]),
    Route("/api/studio/dimentica", api(_dimentica), methods=["POST"]),
    Route("/api/studio/seguiti", api(_seguiti)),
    Route("/api/studio/seguiti/visto", api(_seguiti_visti), methods=["POST"]),
    Route("/api/studio/voce", voce, methods=["POST"]),
    Route("/api/studio/trascrivi", trascrivi, methods=["POST"]),
    Route("/api/studio/riepilogo", api(D.riepilogo)),
    Route("/api/studio/libretto", api(_libretto), methods=["POST"]),
    Route("/api/studio/accetta", api(_accetta), methods=["POST"]),
    # officina
    Route("/api/studio/lavori", api(D.lavori)),
    Route("/api/studio/lavori", api(_apri_lavoro), methods=["POST"]),
    Route("/api/studio/lavori/{id:int}", api(_lavoro_get, ("id",))),
    Route("/api/studio/lavori/{id:int}/righe", api(_con_lavoro(D.aggiungi_riga), ("id",)), methods=["POST"]),
    Route("/api/studio/righe/{riga_id:int}", api(D.togli_riga, ("riga_id",)), methods=["DELETE"]),
    Route("/api/studio/lavori/{id:int}/stato", api(_con_lavoro(D.cambia_stato_lavoro), ("id",)), methods=["POST"]),
    Route("/api/studio/lavori/{id:int}/ore/inizia", api(_con_lavoro(D.ore_inizia), ("id",)), methods=["POST"]),
    Route("/api/studio/lavori/{id:int}/ore/ferma", api(_con_lavoro(D.ore_ferma), ("id",)), methods=["POST"]),
    Route("/api/studio/lavori/{id:int}/fattura", api(_con_lavoro(D.fattura_lavoro), ("id",)), methods=["POST"]),
    Route("/api/studio/lavori/{id:int}/fattura.xml", fattura_xml),
    Route("/api/studio/lavori/{id:int}/messaggio", api(_con_lavoro(D.messaggio_cliente), ("id",)), methods=["POST"]),
    # agenda e clienti
    Route("/api/studio/agenda", api(D.agenda)),
    Route("/api/studio/agenda", api(_agenda_post), methods=["POST"]),
    Route("/api/studio/clienti", api(D.cerca_clienti)),
    Route("/api/studio/clienti", api(D.salva_cliente), methods=["POST"]),
    # ondata 3 manuale: il mini-modulo della fattura bloccata (solo i dati fiscali che mancano, controllati)
    Route("/api/studio/clienti/{id:int}/fiscali", api(D.salva_fiscali, ("id",)), methods=["POST"]),
    Route("/api/studio/messaggio", api(D.messaggio_cliente), methods=["POST"]),
    # magazzino e ordini
    Route("/api/studio/magazzino", api(D.magazzino)),
    Route("/api/studio/magazzino", api(D.carica_ricambio), methods=["POST"]),
    Route("/api/studio/ordini", api(D.ordini)),
    Route("/api/studio/ordini", api(D.prepara_ordine), methods=["POST"]),
    Route("/api/studio/ordini/{id:int}/invia", api(_ordine(D.invia_ordine), ("id",)), methods=["POST"]),
    Route("/api/studio/ordini/{id:int}/arrivato", api(_ordine(D.ordine_arrivato), ("id",)), methods=["POST"]),
    # stock, conti, Germania
    Route("/api/studio/stock/{id:int}", api(_auto_stock, ("id",))),
    Route("/api/studio/stock", api(lambda conn, did, a: D.stock(conn, did, {**a, "stato": a.get("stato") or "visibili"}))),
    Route("/api/studio/conti", api(D.conti)),
    Route("/api/studio/germania", api(_germania), methods=["GET", "POST"]),
    Route("/api/studio/cacce", api(_cacce)),
    Route("/api/studio/cacce", api(_cacce_post), methods=["POST"]),
    Route("/api/studio/impostazioni", api(lambda conn, did, a: D.impostazioni(conn, did))),
    Route("/api/studio/impostazioni", api(D.salva_impostazioni), methods=["POST"]),
]


def _rotte_moduli() -> list:
    from . import studio_moduli as M
    return M.rotte()


ROTTE += _rotte_moduli()                # moduli aggiuntivi (studio_moduli.MODULI)


def _rotte_voce_live() -> list:
    from . import studio_voce_live as VL         # 20/12: voce dal vivo, strada separata (/studio/voce)
    return VL.ROTTE


ROTTE += _rotte_voce_live()


def _rotte_jarvis2() -> list:
    from . import jarvis2 as J2                  # 26/12: Jarvis 2, una testa sola (/studio/jarvis, docs/jarvis2.md)
    return J2.ROTTE


ROTTE += _rotte_jarvis2()


def _rotte_runway() -> list:
    from . import studio_runway as RW            # 21/12: ponte verso Runway per i video di Skovo (chiave solo sul server)
    return RW.ROTTE


ROTTE += _rotte_runway()


# ------------------------------------------------------------------ automazioni in sottofondo (avvisi proattivi)
SOTTOFONDO_S = int(os.environ.get("STUDIO_SOTTOFONDO_S", "300"))


def _controlli(conn, did: int, adesso):
    """I controlli di un giro, uno per tipo di avviso: (nome, funzione che ritorna quanti avvisi nuovi).
    q9: tutti usano lo stesso orologio `adesso` (anche nelle query, al posto di now()/CURRENT_DATE del server, che
    di solito è in UTC) e chiavi stabili, così lo stesso fatto non dà mai due avvisi."""
    oggi = adesso.date()

    def nuove(righe, chiave):
        """Solo le righe il cui avviso non c'è ancora: UNA query per controllo invece di un INSERT per oggetto a ogni giro."""
        righe = [(chiave(r), r) for r in righe]
        if not righe:
            return []
        gia = {x["chiave"] for x in conn.execute("SELECT chiave FROM studio_avvisi WHERE dealer_id=%s AND chiave = ANY(%s::text[])",
                                                  (did, [k for k, _ in righe])).fetchall()}
        return [(k, r) for k, r in righe if k not in gia]

    def agenda_2_ore():
        n = 0
        righe = conn.execute("SELECT g.id, g.tipo, g.titolo, g.inizio, c.nome, c.telefono FROM studio_agenda g "
                             "LEFT JOIN studio_clienti c ON c.id=g.cliente_id WHERE g.dealer_id=%s AND g.stato='fissato' "
                             "AND g.inizio > %s AND g.inizio <= %s ORDER BY g.inizio",
                             (did, adesso, adesso + timedelta(hours=2))).fetchall()
        # chiave sull'istante (secondi UTC): uguale con qualunque fuso del server; appuntamento spostato = avviso nuovo
        for k, g in nuove(righe, lambda g: f"agenda:{g['id']}:{int(D.dt(g['inizio']).timestamp())}"):
            ini = D.dt(g["inizio"])
            dati = {"whatsapp": D.link_whatsapp(g["telefono"], D.testo_promemoria(g["titolo"], ini, None, g.get("tipo")))} if g["telefono"] else {}
            n += D.avviso(conn, did, "agenda", k,
                          f"Alle {ini.astimezone(D.ROMA).strftime('%H:%M')}: {g['titolo']}",
                          (f"con {g['nome']}" if g["nome"] else ""), dati=dati, urgente=True, quando_=adesso)
        return n

    def sera_prima():
        # promemoria ai clienti di domani: un avviso unico la sera prima, dalle 17 (alle 22 comincia il silenzio).
        # "Domani" è il giorno di calendario di Roma: un appuntamento alle 00:30 non scivola sul giorno prima (UTC).
        if adesso.hour < 17:
            return 0
        domani = conn.execute("SELECT count(*) AS n FROM studio_agenda g JOIN studio_clienti c ON c.id=g.cliente_id "
                              "WHERE g.dealer_id=%s AND g.stato='fissato' AND g.promemoria_il IS NULL AND c.telefono IS NOT NULL "
                              "AND (g.inizio AT TIME ZONE 'Europe/Rome')::date = %s::date", (did, oggi + timedelta(days=1))).fetchone()["n"]
        if not domani:
            return 0
        return D.avviso(conn, did, "agenda", f"domani:{oggi.isoformat()}",
                        f"Domani hai {domani} client{'e' if domani == 1 else 'i'} in agenda: i promemoria sono pronti da mandare", "",
                        quando_=adesso)

    def pronti():
        # lavori pronti da più di 2 ore: solo con un cliente da avvisare (le auto del salone non hanno nessuno da chiamare)
        n = 0
        righe = conn.execute("SELECT l.id, l.numero, l.pronto_il, c.nome FROM studio_lavori l JOIN studio_clienti c ON c.id=l.cliente_id "
                             "WHERE l.dealer_id=%s AND l.stato='pronto' AND l.pronto_il < %s", (did, adesso - timedelta(hours=2))).fetchall()
        for k, l in nuove(righe, lambda l: f"pronto:{l['id']}"):
            if D.gia_avvisato(conn, did, l["nome"], l["pronto_il"]):       # 23/12 caccia: già avvisato, non si ripropone (mai più)
                D.avviso(conn, did, "lavoro", k, f"Scheda {l['numero']}: cliente già avvisato", "", dati={"_id": l["id"]}, quando_=adesso)
                conn.execute("UPDATE studio_avvisi SET letto_il=now() WHERE dealer_id=%s AND chiave=%s", (did, k))
                continue
            n += D.avviso(conn, did, "lavoro", k, f"La scheda {l['numero']} è pronta: avvisiamo il cliente?",
                          "", dati={"_id": l["id"]}, quando_=adesso)
        return n

    def ore_dimenticate():
        n = 0
        righe = conn.execute("SELECT o.id, l.numero, o.operatore FROM studio_ore o JOIN studio_lavori l ON l.id=o.lavoro_id "
                             "WHERE o.dealer_id=%s AND o.fine IS NULL AND o.inizio < %s",
                             (did, adesso - timedelta(hours=10))).fetchall()
        for k, o in nuove(righe, lambda o: f"ore:{o['id']}"):
            n += D.avviso(conn, did, "lavoro", k, f"Le ore della scheda {o['numero']} corrono da più di 10 ore",
                          "Forse qualcuno ha dimenticato di fermarle.", urgente=True, quando_=adesso)
        return n

    def scorta():
        s = conn.execute("SELECT count(*) AS n FROM studio_ricambi WHERE dealer_id=%s AND quantita <= scorta_min AND scorta_min > 0",
                         (did,)).fetchone()["n"]
        if not s:
            return 0
        return D.avviso(conn, did, "ricambi", f"scorta:{oggi.isoformat()}", f"{s} ricambi sotto scorta",
                        "Dimmi \"prepara l'ordine\" e lo faccio io.", quando_=adesso)

    def ordini_in_ritardo():
        n = 0
        # 23/12 caccia: con la data d'arrivo detta dal titolare vale quella (l'avviso lo dà controllo_arrivi quando passa):
        # prima dopo 3 giorni diceva «non è ancora arrivato» anche di un ordine atteso per la settimana dopo
        righe = conn.execute("SELECT o.id, o.fornitore FROM studio_ordini o WHERE o.dealer_id=%s AND o.stato='inviato' AND o.inviato_il < %s "
                             "AND o.arrivo_previsto IS NULL AND NOT EXISTS (SELECT 1 FROM studio_righe r WHERE r.dealer_id=o.dealer_id "
                             "AND r.arrivo_previsto IS NOT NULL AND r.id::text IN (SELECT x->>'riga_id' FROM jsonb_array_elements(o.righe) x))",
                             (did, adesso - timedelta(days=3))).fetchall()
        for k, o in nuove(righe, lambda o: f"ordine:{o['id']}"):
            n += D.avviso(conn, did, "ricambi", k,
                          f"L'ordine {o['id']} a {o['fornitore'] or 'fornitore'} non è ancora arrivato", "", quando_=adesso)
        return n

    def ferme():
        n = 0
        righe = conn.execute("SELECT id, marca, modello, prezzo FROM gestionale_auto WHERE dealer_id=%s AND stato='in_vendita' "
                             "AND in_stock_dal < %s::date", (did, oggi - timedelta(days=60))).fetchall()
        for k, g in nuove(righe, lambda g: f"ferma60:{g['id']}"):
            n += D.avviso(conn, did, "ferma", k, f"La {g['marca']} {g['modello']} è ferma da più di 60 giorni",
                          "Vuoi che ti proponga un prezzo nuovo?", dati={"auto_id": g["id"]}, quando_=adesso)
        return n

    def revisioni():
        # chiave sulla data della revisione (non sull'anno di oggi: a capodanno la stessa scadenza tornava come nuova)
        n = 0
        righe = conn.execute("SELECT v.id, v.targa, v.marca, v.modello, v.revisione_entro, c.nome FROM studio_veicoli v "
                             "JOIN studio_clienti c ON c.id=v.cliente_id WHERE v.dealer_id=%s "
                             "AND v.revisione_entro BETWEEN %s::date AND %s::date",
                             (did, oggi, oggi + timedelta(days=30))).fetchall()
        from .studio_officina import revisione_fatta
        for k, v in nuove(righe, lambda v: f"revisione:{v['id']}:{str(v['revisione_entro'])[:10]}"):
            if revisione_fatta(conn, did, v["id"], v["revisione_entro"]):  # 23/12 caccia: fatta da noi, non «in scadenza»
                continue
            n += D.avviso(conn, did, "revisione", k,
                          " ".join(f"Revisione in scadenza: {v['marca'] or ''} {v['modello'] or ''} di {v['nome']}".split()),
                          "Vuoi che prepari il messaggio per fissarla?", quando_=adesso)
        return n

    from . import studio_moduli as M
    extra = [(nome, (lambda f: (lambda: f(conn, did, adesso)))(f)) for nome, f in M.controlli()]
    return [("agenda", agenda_2_ore), ("domani", sera_prima), ("pronti", pronti), ("ore", ore_dimenticate),
            ("scorta", scorta), ("ordini", ordini_in_ritardo), ("ferme", ferme), ("revisioni", revisioni)] + extra


def automazioni(conn, did: int, adesso=None, cacce: bool = True) -> int:
    """Un giro di controlli per un salone: crea avvisi (una volta per cosa). Ritorna quanti avvisi nuovi.

    q9: dalle 22:00 alle 08:00 (ora di Roma) non crea niente: quello che è ancora vero alle 8 si avvisa alle 8 (niente
    avvisi vecchi accumulati nella notte, niente doppioni a mezzanotte). Ogni controllo è a sé: se uno sbaglia, gli altri
    vanno avanti."""
    adesso = (adesso or D.ora()).astimezone(D.ROMA)
    if D.in_silenzio(adesso):
        return 0
    n = 0
    for nome, f in _controlli(conn, did, adesso):
        try:
            n += f()
            conn.commit()
        except Exception as e:
            conn.rollback()
            log.warning("STUDIO automazioni %s %s: %s", did, nome, str(e)[:160])
    if cacce:
        try:
            n += G.giro_cacce(conn, did)
        except Exception as e:
            conn.rollback()
            log.warning("STUDIO cacce %s: %s", did, str(e)[:160])
    return n


# dealers.permessi è TEXT[] (017_permessi.sql); gli amministratori hanno tutti i permessi (app.permessi_di)
SALONI_SQL = ("SELECT id FROM dealers WHERE active AND (role = 'admin' OR 'studio' = ANY(COALESCE(permessi, '{}'::text[]))) "
              "ORDER BY id")


def giro(conn, adesso=None, fai=None) -> dict:
    """Un giro su tutti i saloni con Studio. L'errore di un salone non ferma gli altri."""
    adesso = (adesso or D.ora()).astimezone(D.ROMA)
    out = {"saloni": 0, "avvisi": 0, "errori": []}
    if D.in_silenzio(adesso):
        return out
    for s in conn.execute(SALONI_SQL).fetchall():
        out["saloni"] += 1
        try:
            out["avvisi"] += (fai or automazioni)(conn, s["id"], adesso)
        except Exception as e:
            conn.rollback()
            out["errori"].append(s["id"])
            log.warning("STUDIO automazioni %s: %s", s["id"], str(e)[:200])
    return out


def _ciclo():
    time.sleep(60)
    while True:
        try:
            with _app().connect() as conn:
                giro(conn)
        except Exception as e:
            log.warning("STUDIO ciclo: %s", str(e)[:200])
        time.sleep(SOTTOFONDO_S)


_avviato: dict = {}


def avvia_sottofondo() -> bool:
    """Il giro degli avvisi: solo con il database vero, mai nei test (pytest), una volta sola per processo."""
    if os.environ.get("STUDIO_SOTTOFONDO", "1") != "1" or not os.environ.get("DATABASE_URL"):
        return False
    if os.environ.get("PYTEST_CURRENT_TEST") or _avviato.get("thread"):
        return False
    _avviato["thread"] = threading.Thread(target=_ciclo, daemon=True, name="studio-automazioni")
    _avviato["thread"].start()
    from . import studio_moduli as M
    for f in M.avvii():                 # moduli con un giro proprio (es. notifiche: promemoria ogni 30 s)
        try:
            f()
        except Exception as e:
            log.warning("STUDIO avvio modulo: %s", str(e)[:200])
    return True
