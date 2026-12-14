"""14/12: Jarvis cerca sul web IN BACKGROUND, dal server, senza aprire il PC del titolare.

«Cercami sette Mercedes su AutoScout», «quanto costa un faro di una Golf 7», «chi vende la Classe A più economica in
Lombardia»: sono ricerche, non azioni. Le fa il modello con la ricerca web (server di Anthropic, la stessa che usano i
ricambi): niente browser, niente estensione, niente account del salone. Il PC del titolare (usa_browser nel suo Chrome)
resta per le cose che hanno bisogno dei suoi account: pubblicare, rispondere, caricare foto, carrello, aree riservate.

Solo letture: questo modulo non scrive a nessuno e non compila niente, quindi niente sì.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time

from . import studio_dati as D

log = logging.getLogger("studio")

RICERCHE_MAX = int(os.environ.get("STUDIO_RICERCHE_WEB", "3"))   # 15/12 velocità: erano 6 (ogni ricerca sono secondi)
RISULTATI_MAX = 15
CHIEDI = None                     # i test mettono qui il modello finto: f(system, utente, strumento_web) -> (dict, fonti, n)

# siti noti: «su AutoScout» -> autoscout24.it (la ricerca resta su quel sito)
SITI = {
    "autoscout": "autoscout24.it", "subito": "subito.it", "automobile.it": "automobile.it", "autosupermarket": "autosupermarket.it",
    "mobile.de": "mobile.de", "mobile": "mobile.de", "facebook": "facebook.com", "ebay": "ebay.it", "amazon": "amazon.it",
    "autohero": "autohero.com", "aramis": "aramisauto.it", "carvana": "carvana.com", "quattroruote": "quattroruote.it",
}
_DOMINIO_RE = re.compile(r"^(?:https?://)?(?:www\.)?([a-z0-9.-]+\.[a-z]{2,})", re.I)

PROMPT_RICERCA = """Sei il ricercatore di Jarvis, l'assistente di un autosalone italiano di auto usate (Nord Italia).
Cerca sul web quello che chiede il titolare e rispondi SOLO con dati che hai trovato nelle pagine (mai inventati).
Per gli annunci d'auto: un risultato per annuncio, con il link diretto all'annuncio (non alla pagina di ricerca se puoi),
prezzo, anno, km, carburante, città e venditore (privato/concessionario) quando li vedi. Rispetta la quantità chiesta.
Se non trovi abbastanza, dillo. Prezzi in euro.
Rispondi SOLO con JSON:
{"sintesi": "2-3 frasi in italiano semplice", "risultati": [{"titolo": "...", "url": "https://...", "prezzo": 0,
 "anno": 0, "km": 0, "carburante": "", "luogo": "", "venditore": "", "nota": ""}]}
Campi che non conosci: null."""


def siti_da(testo: str, sito: str | None = None) -> list[str]:
    """Domini su cui restare: quello indicato o i siti nominati nella richiesta («su AutoScout»)."""
    out = []
    if sito:
        m = _DOMINIO_RE.match(str(sito).strip())
        nome = str(sito).strip().lower()
        out.append(m.group(1).lower() if m else SITI.get(nome, nome))
    t = str(testo or "").lower()
    for k, d in SITI.items():
        if re.search(r"\b" + re.escape(k) + r"\b", t) and d not in out:
            out.append(d)
    return [d for d in out if re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", d)][:5]


CREA = None                       # i test mettono qui la chiamata finta al modello: f(**kw) -> risposta


def leggi_risposta(testo: str) -> dict:
    """15/12: quello che il modello ha scritto -> {"sintesi", "risultati"}, SEMPRE. Con la ricerca web a volte risponde a
    parole, o con il JSON tagliato a metà o con una frase prima: prima questo era un errore («la ricerca non ha
    risposto», dopo 25 secondi persi) e Jarvis riprovava a vuoto. Adesso: JSON buono se c'è; se è rotto si recuperano i
    risultati interi; se non c'è, il testo vale come sintesi."""
    from ..ai import client as ai
    testo = str(testo or "").strip()
    try:
        d = ai.extract_json(testo)
        if isinstance(d, dict):
            return d
        if isinstance(d, list):
            return {"sintesi": "", "risultati": d}
    except Exception:
        pass
    risultati = []
    for m in re.finditer(r"\{[^{}]*\"(?:titolo|url)\"[^{}]*\}", testo, re.S):     # i risultati scritti per intero
        try:
            x = json.loads(m.group(0))
            if isinstance(x, dict):
                risultati.append(x)
        except ValueError:
            continue
    m = re.search(r'"sintesi"\s*:\s*"((?:[^"\\]|\\.)*)"', testo, re.S)
    if m:
        try:
            sintesi = json.loads('"' + m.group(1) + '"')
        except ValueError:
            sintesi = m.group(1)
    else:
        sintesi = re.sub(r"```.*?```|[{}\[\]]", " ", testo, flags=re.S)
        sintesi = re.sub(r"\s+", " ", sintesi).strip()
    return {"sintesi": str(sintesi)[:800], "risultati": risultati}


def modelli_ricerca() -> list[str]:
    """15/12 velocità: la ricerca la fa il modello veloce (col forte erano ~25 s a ricerca); se non risponde, il forte.
    STUDIO_RICERCA_MODEL ne impone uno solo."""
    from ..ai import client as ai
    fisso = (os.environ.get("STUDIO_RICERCA_MODEL") or "").strip()
    if fisso:
        return [fisso]
    forte = os.environ.get("STUDIO_MODEL") or ai.MODEL_DEEP
    veloce = (os.environ.get("STUDIO_MODEL_VELOCE") or ai.MODEL_FAST or "").strip()
    return [m for m in dict.fromkeys([veloce, forte]) if m]


def _chiedi(domanda: str, siti: list[str], conn=None) -> tuple[dict, list[dict], int]:
    strumento = {"max_uses": RICERCHE_MAX,
                 "user_location": {"type": "approximate", "country": "IT", "region": "Lombardia", "city": "Milano",
                                   "timezone": "Europe/Rome"}}
    if siti:
        strumento["allowed_domains"] = siti
    if CHIEDI:
        return CHIEDI(PROMPT_RICERCA, domanda, strumento)
    from ..ai import client as ai
    if CREA is None and not os.environ.get("ANTHROPIC_API_KEY"):
        raise D.Errore("La ricerca sul web non è configurata (manca la chiave di Anthropic).")
    crea = CREA or ai.crea
    ultimo = None
    for modello in modelli_ricerca():
        t0 = time.time()
        try:
            resp = crea(model=modello, max_tokens=3000, system=PROMPT_RICERCA,
                        tools=[{"type": ai.WEB_SEARCH_TOOL, "name": "web_search", **strumento}],
                        messages=[{"role": "user", "content": [{"type": "text", "text": "Richiesta del titolare: " + domanda
                                   + (f"\nCerca solo su: {', '.join(siti)}" if siti else "")}]}])
        except Exception as e:
            ultimo = e
            log.warning("STUDIO ricerca web: il modello %s non ha risposto (%s %s)", modello, type(e).__name__, str(e)[:120])
            continue
        testi, fonti = [], []
        for b in getattr(resp, "content", None) or []:
            if getattr(b, "type", "") == "text":
                testi.append(getattr(b, "text", "") or "")
                for c in getattr(b, "citations", None) or []:
                    if getattr(c, "url", None):
                        fonti.append({"url": c.url, "title": getattr(c, "title", None)})
        testo = "".join(testi)
        uso = getattr(resp, "usage", None)
        n = getattr(getattr(uso, "server_tool_use", None), "web_search_requests", 0) or 0
        if conn is not None and uso is not None:
            try:                                                # consumi in ai_usage, come gli altri lavori AI
                ai.db_usage_sink(conn)("studio_ricerca_web", ai.AIResult(
                    data=None, model=modello, input_tokens=getattr(uso, "input_tokens", 0) or 0,
                    output_tokens=getattr(uso, "output_tokens", 0) or 0, web_searches=n, raw_text="", sources=[]), None)
            except Exception:
                conn.rollback()
        d = leggi_risposta(testo)
        log.warning("STUDIO_RICERCA modello=%s secondi=%.1f ricerche=%s risultati=%s json=%s", modello, time.time() - t0, n,
                    len(d.get("risultati") or []), "si" if testo.lstrip().startswith(("{", "```")) else "no")
        if d.get("sintesi") or d.get("risultati"):
            return d, fonti, n
        ultimo = RuntimeError("risposta vuota")
    raise ultimo or RuntimeError("nessun modello per la ricerca")


def _num(x):
    try:
        v = float(str(x).replace(".", "").replace(",", ".")) if isinstance(x, str) else float(x)
        return int(v) if v == int(v) else v
    except (TypeError, ValueError):
        return None


def _pulisci(r: dict, siti: list[str]) -> dict | None:
    if not isinstance(r, dict):
        return None
    url = str(r.get("url") or "").strip()
    if not re.match(r"^https://[^\s\"'<>]+$", url):
        url = ""
    if url and siti and not any((_DOMINIO_RE.match(url).group(1).lower() if _DOMINIO_RE.match(url) else "").endswith(s)
                                for s in siti):
        url = ""                                             # fuori dal sito chiesto: il link non si mostra
    titolo = str(r.get("titolo") or "").strip()[:160]
    if not titolo and not url:
        return None
    out = {"titolo": titolo or url, "url": url or None}
    for k in ("prezzo", "anno", "km"):
        v = _num(r.get(k))
        if v is not None and v > 0:
            out[k] = v
    for k in ("carburante", "luogo", "venditore", "nota"):
        v = str(r.get(k) or "").strip()
        if v and v.lower() not in ("null", "none"):
            out[k] = v[:160]
    return out


def t_cerca_web(conn, user: dict, a: dict) -> dict:
    domanda = str(a.get("cosa") or a.get("domanda") or "").strip()
    if len(domanda) < 3:
        raise D.Errore("Dimmi cosa cercare.")
    siti = siti_da(domanda, a.get("sito"))
    quanti = _num(a.get("quanti"))
    if quanti:
        domanda += f"\nQuantità chiesta: {int(min(max(quanti, 1), RISULTATI_MAX))} risultati."
    try:
        d, fonti, n = _chiedi(domanda[:1500], siti, conn)
    except D.Errore:
        raise
    except Exception as e:
        log.warning("STUDIO ricerca web salone=%s: %s", user.get("id"), type(e).__name__)
        raise D.Errore("La ricerca sul web non ha risposto: riprova tra poco.")
    ris = [x for x in (_pulisci(r, siti) for r in (d.get("risultati") or [])) if x][:RISULTATI_MAX]
    viste, fonti_ok = set(), []
    for f in fonti or []:
        u = str((f or {}).get("url") or "")
        if u.startswith("https://") and u not in viste:
            viste.add(u)
            fonti_ok.append({"titolo": str(f.get("title") or "")[:120], "url": u})
    log.info("STUDIO ricerca web salone=%s: %s risultati, %s ricerche, siti=%s", user.get("id"), len(ris), n, siti or "-")
    return {"ok": True, "dove": "in background sul server (il tuo PC non serve)", "siti": siti,
            "sintesi": str(d.get("sintesi") or "")[:800], "risultati": ris, "fonti": fonti_ok[:10],
            "frase": (f"Ho trovato {len(ris)} risultati" + (f" su {', '.join(siti)}" if siti else "") + ".") if ris
            else "Non ho trovato risultati affidabili."}


STRUMENTI = [
    ("cerca_web", "Cerca sul web IN BACKGROUND, dal server, SENZA aprire il PC o il Chrome del titolare: annunci d'auto "
                  "(«cercami 7 Mercedes su AutoScout»), prezzi, ricambi, informazioni, aziende, notizie, confronti. "
                  "Restituisce risultati con link e fonti. È la scelta giusta per OGNI ricerca o lettura su siti pubblici.",
     {"cosa": {"type": "string", "description": "cosa cercare, con tutti i dettagli (marca, modello, anni, km, prezzo, zona)"},
      "sito": {"type": "string", "description": "sito su cui restare se il titolare lo dice (es. autoscout24.it)"},
      "quanti": {"type": "integer", "description": "quanti risultati vuole (es. 7)"}},
     ["cosa"], False),
]
GESTORI = {"cerca_web": t_cerca_web}
PREPARA: dict = {}
SEZIONE: dict = {}
PROMPT = ("Ricerche: per cercare, leggere o confrontare qualcosa sul web (annunci, prezzi, ricambi, informazioni) usa "
          "SEMPRE cerca_web: lavora in background e NON apre il PC del titolare. Per auto sotto mercato da comprare c'è "
          "anche cerca_affari (il deal finder). usa_browser (il Chrome del titolare) SOLO quando serve un suo account o "
          "un'azione: pubblicare, rispondere, caricare foto/video, carrello, aree riservate, o se lui dice «dal mio Chrome». "
          "Mostra i risultati di cerca_web con i link.")
ROTTE: list = []
