"""Accesso all'AI (Claude API) con risposte JSON e registro dei consumi.

I nomi dei modelli e la versione dello strumento di ricerca web sono
configurabili da variabili d'ambiente, per aggiornarli senza toccare il codice.
"""
from __future__ import annotations

import base64
import io
import json
import logging
import os
import re
from dataclasses import dataclass, field

log = logging.getLogger(__name__)

MODEL_FAST = os.environ.get("AI_MODEL_FAST", "claude-haiku-5-5")      # filtro veloce, testo
MODEL_DEEP = os.environ.get("AI_MODEL_DEEP", "claude-sonnet-5-5")     # foto approfondite, ricambi
WEB_SEARCH_TOOL = os.environ.get("AI_WEB_SEARCH_TOOL", "web_search_20250305")
MAX_IMAGE_SIDE = int(os.environ.get("AI_FOTO_LATO", "1024"))         # foto approfondite
SCREEN_IMAGE_SIDE = int(os.environ.get("AI_FOTO_LATO_FILTRO", "768"))  # filtro: foto più piccole, costano meno

# Prezzi in dollari per milione di token (entrata, uscita) e per ricerca web: servono a calcolare
# la spesa del giorno e a fermarsi al tetto AI_BUDGET_GIORNO. Aggiornabili con AI_PREZZI (JSON).
# 13/11 (giudice, ramo piu-auto): prezzi veri di listino (prima haiku 0,10/0,50 e sonnet 2/10: la spesa contata era
# circa un decimo di quella vera e il tetto AI_BUDGET_GIORNO non proteggeva).
# 26/12: listino di dicembre 2026 (platform.claude.com/docs, pricing): i modelli 5.5 e 5.6 costano meno e la cache riletta è scontata di più.
# Vale il primo nome che sta nel modello: i nuovi prima delle famiglie vecchie. Haiku 5.5 oggi è a 0,10/0,50 (0,50/2,50 oltre 100.000 token)
# ma resta contato 1/5: contarlo meno allarga di dieci volte il tetto AI_BUDGET_GIORNO, e quella è una scelta del titolare (AI_PREZZI).
PREZZI = {"gpt-6.2-sol": (2.0, 10.0), "sonnet-5-5": (2.0, 10.0), "sonnet-5-6": (2.0, 10.0), "opus-5": (4.0, 20.0),
          "haiku": (1.0, 5.0), "sonnet": (3.0, 15.0), "opus": (5.0, 25.0), "gemini": (0.0, 0.0)}
# quanto costa rileggere dalla cache, in frazione del prezzo d'entrata (scrivere: 1,25 volte per 5 minuti, 2 per un'ora)
CACHE_RILETTA = {"gpt-6.2-sol": 0.05, "sonnet-5-5": 0.05, "sonnet-5-6": 0.05, "opus-5": 0.05}
PREZZO_RICERCA_WEB = 0.01
try:
    PREZZI.update({k: tuple(v) for k, v in json.loads(os.environ.get("AI_PREZZI", "{}")).items()})
except Exception:
    pass


def token_equivalenti(model: str, usage) -> int:
    """I token d'entrata di una risposta contati al prezzo pieno, cache compresa: è il numero che si registra in ai_usage."""
    g = lambda o, k: int(getattr(o, k, 0) or 0)      # noqa: E731
    scritti, letti = g(usage, "cache_creation_input_tokens"), g(usage, "cache_read_input_tokens")
    un_ora = min(scritti, g(getattr(usage, "cache_creation", None), "ephemeral_1h_input_tokens"))
    riletta = next((v for k, v in CACHE_RILETTA.items() if k in (model or "").lower()), 0.1)
    return g(usage, "input_tokens") + round((scritti - un_ora) * 1.25) + un_ora * 2 + round(letti * riletta)


def costo(model: str, input_tokens: int, output_tokens: int, web_searches: int = 0) -> float:
    m = (model or "").lower()
    fam = next((k for k in PREZZI if k in m), "sonnet")
    pin, pout = PREZZI[fam]
    return input_tokens / 1e6 * pin + output_tokens / 1e6 * pout + web_searches * PREZZO_RICERCA_WEB


# Lavori con un budget SEPARATO (non contano nel tetto comune AI_BUDGET_GIORNO, così perizia, lettore, difetti e
# giudice non si fermano per colpa loro): il controllo delle auto al posto di Jev (ai/controllo_auto.py,
# CONTROLLO_BUDGET_USD).
TASK_BUDGET_SEPARATO = ("controllo_auto", "controllo_auto_rinnovo")


def spesa_oggi(conn) -> float:
    """Dollari spesi oggi (ora italiana) in AI, dal registro ai_usage (senza i lavori con budget separato)."""
    rows = conn.execute("SELECT model, sum(input_tokens) AS i, sum(output_tokens) AS o, sum(web_searches) AS w "
                        "FROM ai_usage WHERE at > date_trunc('day', now() AT TIME ZONE 'Europe/Rome') AT TIME ZONE 'Europe/Rome' "
                        "AND task <> ALL(%s) GROUP BY model", (list(TASK_BUDGET_SEPARATO),)).fetchall()
    return round(sum(costo(r["model"], int(r["i"] or 0), int(r["o"] or 0), int(r["w"] or 0)) for r in rows), 4)


# 18/11 18:31 (cliente, decisione esplicita: "togli qualsiasi tipo di budget al sistema, non voglio budget"): nessun
# tetto di SPESA AI, né giornaliero (AI_BUDGET_GIORNO) né mensile (budget_mese), e le variabili d'ambiente rimaste su
# Render non li riaccendono. Restano i limiti TECNICI di ogni lavoro (auto per giro, pause su errori di credito/limite
# 402/429/529, niente doppie chiamate sulla stessa auto allo stesso prezzo) e la spesa si continua a REGISTRARE
# (ai_usage) e a scrivere nei log: SPESA_AI_GIORNO una riga all'ora con giorno e mese (prezzi di listino).
def budget_giorno() -> float:
    return float("inf")


def budget_mese() -> float:
    return float("inf")


def spesa_mese(conn) -> float:
    """Dollari spesi nel mese in corso (ora italiana), TUTTI i lavori AI."""
    rows = conn.execute("SELECT model, sum(input_tokens) AS i, sum(output_tokens) AS o, sum(web_searches) AS w "
                        "FROM ai_usage WHERE at > date_trunc('month', now() AT TIME ZONE 'Europe/Rome') AT TIME ZONE 'Europe/Rome' "
                        "GROUP BY model").fetchall()
    return round(sum(costo(r["model"], int(r["i"] or 0), int(r["o"] or 0), int(r["w"] or 0)) for r in rows), 4)


def spesa_tutta_oggi(conn) -> float:
    """Dollari spesi oggi (ora italiana) da TUTTI i lavori AI (anche quelli che prima avevano un budget separato)."""
    rows = conn.execute("SELECT model, sum(input_tokens) AS i, sum(output_tokens) AS o, sum(web_searches) AS w "
                        "FROM ai_usage WHERE at > date_trunc('day', now() AT TIME ZONE 'Europe/Rome') AT TIME ZONE 'Europe/Rome' "
                        "GROUP BY model").fetchall()
    return round(sum(costo(r["model"], int(r["i"] or 0), int(r["o"] or 0), int(r["w"] or 0)) for r in rows), 4)


_BUDGET_LOG = {"giorno": None, "t": 0.0}


def registra_spesa_log(conn, ogni_s: float = 3600) -> None:
    """Una riga SPESA_AI_GIORNO al massimo ogni ora per processo: quanto si è speso oggi e nel mese (nessun tetto)."""
    import time as _t
    if _t.time() - _BUDGET_LOG.get("t", 0.0) < ogni_s:
        return
    _BUDGET_LOG["t"] = _t.time()
    try:
        log.warning("SPESA_AI_GIORNO oggi %.2f $ (tutti i lavori), mese %.2f $: nessun tetto di spesa (cliente 18/11)",
                    spesa_tutta_oggi(conn), spesa_mese(conn))
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass


def mese_finito(conn) -> bool:
    """Nessun tetto mensile (18/11): sempre False. Resta per chi la chiama; scrive la spesa nei log."""
    registra_spesa_log(conn)
    return False


def budget_finito(conn) -> bool:
    """Nessun tetto giornaliero (18/11): sempre False. Resta per chi la chiama; scrive la spesa nei log."""
    registra_spesa_log(conn)
    return False


@dataclass
class AIResult:
    data: dict | list | None
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    web_searches: int = 0
    raw_text: str = ""
    sources: list[dict] = field(default_factory=list)


class AIError(RuntimeError):
    pass


_client = None


def client():
    global _client
    if _client is None:
        import anthropic
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise AIError("ANTHROPIC_API_KEY non impostata")
        _client = anthropic.Anthropic()
    return _client


_CREDITO = {"fino": 0.0, "errore": None}


def _credito_finito(e) -> bool:
    """402, o 400 con il messaggio sul credito (stessa lettura di perizia.tipo_errore, senza importarla)."""
    st = next((x for x in (getattr(e, "status_code", None), getattr(getattr(e, "response", None), "status_code", None))
               if isinstance(x, int)), None)
    if st == 402:
        return True
    if st == 400:
        body = getattr(e, "body", None)
        err = body.get("error") if isinstance(body, dict) else None
        msg = ((err.get("message") if isinstance(err, dict) else "") or "").lower()
        return "credit balance" in msg or "billing" in msg
    return False


def crea(**kwargs):
    """28/10: i modelli nuovi "ragionano" prima di rispondere (blocchi thinking): per letture brevi è tempo e denaro
    sprecato e a volte finiscono i token prima della risposta. Si spegne (AI_THINKING=off); se il modello non
    accetta l'opzione si richiama senza.
    18/11 (giudice, senza più tetti di spesa): dopo un errore di credito finito (402) TUTTE le chiamate del processo
    (giudice, difetti, lettore, perizia, controllo...) si fermano per AI_PAUSA_CREDITO_S secondi (600): si rilancia lo
    stesso errore senza chiamare, così ogni lavoro reagisce come a un 402 vero (le sue pause) e nessuno martella."""
    import time as _t
    if _t.time() < _CREDITO["fino"] and _CREDITO["errore"] is not None:
        raise _CREDITO["errore"].with_traceback(None)
    try:
        return _crea(**kwargs)
    except Exception as e:
        if _credito_finito(e):
            _CREDITO.update(fino=_t.time() + float(os.environ.get("AI_PAUSA_CREDITO_S", "600")), errore=e)
            log.warning("AI_CREDITO_FINITO: tutte le chiamate AI ferme per %s s (%s)",
                        os.environ.get("AI_PAUSA_CREDITO_S", "600"), str(e)[:160])
        raise


def crea_viva(**kwargs):
    """Come crea, per chi sta aspettando una risposta (Jarvis, assistente dei clienti): col credito finito risponde la riserva."""
    try:
        return crea(**kwargs)
    except Exception as e:
        if not _credito_finito(e):
            raise
        return dalla_riserva(e, **kwargs)


def dalla_riserva(e: Exception, **kwargs):
    """Il credito è finito (errore e): risponde la riserva; se non c'è o non riesce vale l'errore di prima."""
    from . import riserva
    if riserva.attiva():
        try:
            return riserva.crea(**kwargs)
        except Exception as e2:
            log.warning("AI_RISERVA non riuscita: %s %s", type(e2).__name__, str(e2)[:160])
    raise e.with_traceback(None)


SENZA_SPEGNERE: set = set()        # 26/12: i modelli che rifiutano thinking "disabled", ricordati dopo il primo 400


def da_spegnere(model) -> bool:
    """Mandare thinking "disabled" a questo modello? Prima si riprovava a OGNI giro: una richiesta buttata (e il suo tempo)
    per ogni giro di Jarvis."""
    return os.environ.get("AI_THINKING", "off") == "off" and str(model or "") not in SENZA_SPEGNERE


def rifiuta_spegnere(model, e: Exception) -> bool:
    """Il modello non accetta thinking "disabled"? Lo ricorda (si dice nei registri una volta sola) e si richiama senza."""
    if "thinking" not in str(e).lower():
        return False
    if str(model or "") not in SENZA_SPEGNERE:
        SENZA_SPEGNERE.add(str(model or ""))
        log.warning("AI: thinking disabled non accettato da %s (%s): da adesso lo chiamo senza", model, str(e)[:120])
    return True


def _crea(**kwargs):
    if "thinking" not in kwargs and da_spegnere(kwargs.get("model")):
        try:
            return client().messages.create(thinking={"type": "disabled"}, **kwargs)
        except Exception as e:
            if not rifiuta_spegnere(kwargs.get("model"), e):
                raise
    if "thinking" not in kwargs and str(kwargs.get("model") or "") in SENZA_SPEGNERE:         # 01/01: ragiona comunque, e con 500 token finiva prima di rispondere
        kwargs["max_tokens"] = int(kwargs.get("max_tokens") or 0) + 2000
    return client().messages.create(**kwargs)


def extract_json(text: str):
    """Estrae il primo oggetto/array JSON dalla risposta."""
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1)
    starts = [i for i in (text.find("{"), text.find("[")) if i >= 0]
    if not starts:
        raise AIError("nessun JSON nella risposta")
    start = min(starts)
    end = max(text.rfind("}"), text.rfind("]"))
    return json.loads(text[start:end + 1])


def image_block(url: str, http=None, side: int | None = None) -> dict | None:
    """Scarica una foto, la riduce e la passa come base64 (più affidabile dei link diretti).
    Le foto di Subito salvate come "imgid:..." vengono trasformate nel link vero."""
    try:
        import httpx
        from PIL import Image
        from ..web.foto import UA, candidate_urls
        http = http or httpx.Client(timeout=20, follow_redirects=True, headers={"User-Agent": UA})
        content = None
        for u in candidate_urls(url) or [url]:
            headers = {"Referer": "https://www.subito.it/"} if "sbito.it" in u or "subito.it" in u else {}
            r = http.get(u, headers=headers)
            if r.status_code == 200 and r.content:
                content = r.content
                break
        if content is None:
            raise ValueError("foto non scaricabile")
        img = Image.open(io.BytesIO(content)).convert("RGB")
        lato = side or MAX_IMAGE_SIDE
        img.thumbnail((lato, lato))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=82)
        return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                            "data": base64.b64encode(buf.getvalue()).decode()}}
    except Exception as e:  # una foto rotta non deve fermare l'analisi
        log.warning("foto non scaricabile %s: %s", url, e)
        return None


def image_url_block(src: str) -> dict | None:
    """13/11: foto passata per INDIRIZZO (la scarica Anthropic, niente base64 nella memoria del sito). Le foto di
    Subito salvate come "imgid:..." diventano il link vero. None se l'indirizzo non è utilizzabile.
    Nota: l'API scarica la foto alla grandezza originale (fino a ~1.600 token per foto) e alcuni siti vogliono il
    Referer: chi chiama deve saper ripiegare su image_block (base64, foto rimpicciolita) se il download fallisce."""
    try:
        from ..web.foto import candidate_urls
        urls = candidate_urls(src)
    except Exception:
        urls = [src] if str(src or "").startswith("http") else []
    if not urls or not urls[0].startswith("https://"):
        return None
    return {"type": "image", "source": {"type": "url", "url": urls[0]}}


def errore_immagine(e) -> bool:
    """La richiesta è stata rifiutata per una foto (indirizzo non scaricabile, formato, grandezza): si riprova con le
    foto in base64 o senza foto."""
    t = str(e).lower()
    return any(k in t for k in ("image", "url", "download", "fetch", "media_type", "media type"))


# ---------------------------------------------------------------------------
# Fornitore AI: Anthropic (predefinito) oppure Google Gemini (ha un livello gratuito).
# Si sceglie da solo in base alla chiave presente, o con AI_PROVIDER=anthropic|gemini.
# ---------------------------------------------------------------------------
GEMINI_MODEL_FAST = os.environ.get("GEMINI_MODEL_FAST", "gemini-2.5-flash")
GEMINI_MODEL_DEEP = os.environ.get("GEMINI_MODEL_DEEP", "gemini-2.5-flash")
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
_GEMINI_LAST = 0.0


def provider() -> str | None:
    forced = os.environ.get("AI_PROVIDER")
    if forced:
        return forced
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    if os.environ.get("GEMINI_API_KEY"):
        return "gemini"
    return None


def available() -> bool:
    return provider() is not None


def _gemini(task, model, system, content, max_tokens, web_search, usage_sink, listing_id) -> AIResult:
    import httpx
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise AIError("GEMINI_API_KEY non impostata")
    gmodel = GEMINI_MODEL_DEEP if model == MODEL_DEEP else GEMINI_MODEL_FAST
    parts = []
    for b in content:
        if b.get("type") == "text":
            parts.append({"text": b["text"]})
        elif b.get("type") == "image" and b.get("source", {}).get("type") == "base64":
            parts.append({"inline_data": {"mime_type": b["source"]["media_type"], "data": b["source"]["data"]}})
        # (le foto per indirizzo, image_url_block, Gemini non le scarica: si saltano)
    body = {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"maxOutputTokens": max(max_tokens, 2048), "temperature": 0.2}}
    if web_search is not None:
        body["tools"] = [{"google_search": {}}]
    else:
        body["generationConfig"]["responseMimeType"] = "application/json"
    # ritmo: il livello gratuito ha limiti di richieste al minuto
    import time
    global _GEMINI_LAST
    wait = float(os.environ.get("GEMINI_MIN_INTERVAL", "7")) - (time.time() - _GEMINI_LAST)
    if wait > 0:
        time.sleep(wait)
    _GEMINI_LAST = time.time()
    last = None
    for attempt in range(4):
        # ondata4-sicurezza: la chiave nell'intestazione, non nell'indirizzo (gli indirizzi finiscono nei log di httpx)
        r = httpx.post(GEMINI_URL.format(model=gmodel), headers={"x-goog-api-key": key}, json=body, timeout=180)
        if r.status_code == 429 or r.status_code >= 500:
            last = r.status_code
            import time
            time.sleep(15 * (attempt + 1))
            continue
        if r.status_code >= 400:
            raise AIError(f"Gemini HTTP {r.status_code}: {r.text[:300]}")
        data = r.json()
        break
    else:
        raise AIError(f"Gemini non disponibile (HTTP {last}) dopo vari tentativi")
    cand = (data.get("candidates") or [{}])[0]
    text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []))
    sources = [{"url": c.get("web", {}).get("uri"), "title": c.get("web", {}).get("title")}
               for c in (cand.get("groundingMetadata") or {}).get("groundingChunks", []) if c.get("web")]
    um = data.get("usageMetadata") or {}
    result = AIResult(data=None, model=gmodel, input_tokens=um.get("promptTokenCount", 0),
                      output_tokens=um.get("candidatesTokenCount", 0),
                      web_searches=len((cand.get("groundingMetadata") or {}).get("webSearchQueries", []) or []),
                      raw_text=text, sources=sources)
    if usage_sink:
        usage_sink(task, result, listing_id)
    result.data = extract_json(text)
    return result


def ask_json(task: str, model: str, system: str, content: list[dict], max_tokens: int = 1500,
             web_search: dict | None = None, usage_sink=None, listing_id: int | None = None) -> AIResult:
    """Chiama il modello e restituisce JSON. `web_search` attiva la ricerca web
    (es. {"max_uses": 5, "user_location": {...}})."""
    if provider() == "gemini":
        return _gemini(task, model, system, content, max_tokens, web_search, usage_sink, listing_id)
    kwargs = dict(model=model, max_tokens=max_tokens, system=system,
                  messages=[{"role": "user", "content": content}])
    if web_search is not None:
        kwargs["tools"] = [{"type": WEB_SEARCH_TOOL, "name": "web_search", **web_search}]
    resp = crea(**kwargs)

    texts, sources = [], []
    for block in resp.content:
        btype = getattr(block, "type", "")
        if btype == "text":
            texts.append(block.text)
            for c in getattr(block, "citations", None) or []:
                url = getattr(c, "url", None)
                if url:
                    sources.append({"url": url, "title": getattr(c, "title", None)})
    text = "".join(texts)
    usage = resp.usage
    searches = 0
    stu = getattr(usage, "server_tool_use", None)
    if stu is not None:
        searches = getattr(stu, "web_search_requests", 0) or 0
    result = AIResult(data=None, model=model, input_tokens=usage.input_tokens,
                      output_tokens=usage.output_tokens, web_searches=searches,
                      raw_text=text, sources=sources)
    if usage_sink:
        usage_sink(task, result, listing_id)
    result.data = extract_json(text)
    return result


def db_usage_sink(conn):
    """Registra i consumi nella tabella ai_usage."""
    def sink(task: str, r: AIResult, listing_id: int | None):
        conn.execute("INSERT INTO ai_usage (task, model, input_tokens, output_tokens, web_searches, listing_id) "
                     "VALUES (%s,%s,%s,%s,%s,%s)",
                     (task, r.model, r.input_tokens, r.output_tokens, r.web_searches, listing_id))
    return sink
