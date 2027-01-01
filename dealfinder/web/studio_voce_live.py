"""Skovo Studio: la voce dal vivo di Jarvis (20/12, titolare: «il modello più umano, ma che pensi a fondo»).

Strada SEPARATA dalla voce di oggi (studio.js + /api/studio/voce, /api/studio/trascrivi restano come sono):
  * pagina /studio/voce: scelta della voce (campioni), velocità, tono, interruttore, e il tasto «Parla con Jarvis";
  * il telefono parla direttamente con OpenAI Realtime (WebRTC) con una chiave usa-e-getta creata qui
    (POST /api/studio/voce-live/sessione): la chiave vera resta sul server;
  * la voce fa solo «bocca e orecchie»: per tutto il lavoro chiama lo strumento chiedi_a_jarvis, che la pagina gira a
    /api/studio/chiedi (il cervello di Jarvis di sempre, con le sue regole e le conferme); le azioni importanti si
    confermano solo se l'ultima frase trascritta del titolare è un sì (controllo nella pagina) e il server decide;
  * spenta di partenza: la usa solo l'amministratore finché non si accende per un salone (voce_live.attiva + elenco
    VOCE_LIVE_SALONI, numeri dei saloni separati da virgole).
Variabili (gruppo «skovo chiavi»): OPENAI_API_KEY; facoltative VOCE_LIVE_MODEL (predefinito gpt-realtime),
VOCE_LIVE_SALONI, VOCE_LIVE_GIORNO (sessioni al giorno per salone, predefinito 80).
"""
from __future__ import annotations

import json
import re
import logging
import os
import threading
import time
from pathlib import Path

from starlette.requests import Request
from starlette.responses import FileResponse, Response
from starlette.routing import Route

from .studio_carattere import CARATTERE, REGOLA_NUMERI

log = logging.getLogger("studio")

VOCI = [  # (id, descrizione) — voci di OpenAI Realtime; marin e cedar sono le più naturali
    ("marin", "Femminile, naturale e calda"), ("cedar", "Maschile, naturale e calma"),
    ("coral", "Femminile, solare"), ("sage", "Femminile, pacata"), ("shimmer", "Femminile, luminosa"),
    ("ash", "Maschile, decisa"), ("verse", "Maschile, espressiva"), ("echo", "Maschile, morbida"),
    ("ballad", "Maschile, teatrale"), ("alloy", "Neutra"),
]
ID_VOCI = {v for v, _ in VOCI}
TONI = {"calmo": "Parla con calma, tono rassicurante.", "normale": "Tono naturale e cordiale.",
        "energico": "Tono energico e positivo, ritmo un po' più vivace."}
CAMPIONE = "Ciao! Ho guardato l'agenda: domani alle dieci c'è la Golf di Rossi, e la Polo è pronta da consegnare."
_campioni: dict[str, bytes] = {}
_lock = threading.Lock()
_uso: dict[tuple, int] = {}

# 21/12 riordino: le istruzioni della voce si montano a SEZIONI, come il prompt del cervello (studio_cervello_prompt).
# Come parla sta in UN posto solo, la scheda CARATTERE (prima la prima riga qui lo ripeteva con altre parole: «sveglio
# e simpatico, frasi corte, mai elenchi, una domanda alla volta»); la regola sui numeri è la stessa frase del cervello.
RUOLO_VOCE = "Sei Jarvis, l'assistente vocale di {salone}. Parli in italiano con il titolare. {tono}"
REGOLE_VOCE = """REGOLA PIÙ IMPORTANTE: tu sei solo la voce. Per QUALSIASI cosa di lavoro (auto, prezzi, clienti, agenda, officina,
conti, banca, messaggi, ricerche, consigli, calcoli, documenti) chiami SEMPRE lo strumento chiedi_a_jarvis con la
richiesta del titolare detta per intero, anche se pensi di saperlo. Prima di chiamarlo di' solo due o tre parole
naturali («allora, vediamo…», «un attimo che controllo»). Quando arriva la risposta, dilla con parole tue, più corta,
ma numeri, prezzi, orari, nomi e targhe ESATTAMENTE come li ha dati Jarvis, mai arrotondati.
Da solo rispondi solo a saluti, «ok», «grazie», «ripeti» e chiacchiere brevi.
Quello che ti chiede di fare passalo subito a Jarvis, senza «confermi?»: lui lo fa. Solo se la risposta dice che c'è
un'azione da confermare, chiedi al titolare se conferma e aspetta. Solo dopo un sì chiaro
chiama decidi_azione con si=true; dopo un no, si=false. Mai confermare da solo.
Di' l'essenziale, come una persona: una o due frasi, la cosa che conta per prima. Se la risposta di Jarvis è lunga scegli tu
le due o tre cose che servono a decidere; il resto lo dici solo se lo chiede («dimmi tutto», «e poi?»). Mai «il resto è
sullo schermo», mai leggere un elenco di dati, mai ripetere la domanda.
INTERRUZIONI, come una persona vera: se il titolare ti interrompe con un commento breve («sì», «ok», «aha», «vai»,
«e poi?», «continua») riprendi da dove eri, senza ricominciare. Se dice «ok grazie», «basta così», «va bene così»,
«ho capito», «a posto» o cambia argomento, fermati e non riprendere. Se fa una domanda nuova, rispondi a quella."""
# le sezioni, nell'ordine in cui entrano: (nome, testo); il carattere è lo stesso del cervello (studio_carattere)
SEZIONI_VOCE = (("ruolo", RUOLO_VOCE), ("regole", REGOLE_VOCE), ("numeri", REGOLA_NUMERI),
                ("carattere", CARATTERE.replace("{", "{{").replace("}", "}}")))
ISTRUZIONI = "\n".join(t for _n, t in SEZIONI_VOCE)

STRUMENTI = [
    {"type": "function", "name": "chiedi_a_jarvis",
     "description": "Passa la richiesta del titolare al cervello di Jarvis (dati veri del salone, strumenti, regole): fa preventivi e "
                    "file PDF/Word/Excel consegnati in chat, messaggi ai clienti, appuntamenti, ricerche, conti. "
                    "Da usare per qualsiasi cosa di lavoro.",
     "parameters": {"type": "object", "properties": {"richiesta": {"type": "string",
                                                                    "description": "la richiesta detta per intero"}},
                    "required": ["richiesta"]}},
    {"type": "function", "name": "decidi_azione",
     "description": "Conferma o annulla l'azione in attesa, SOLO dopo che il titolare ha detto chiaramente sì o no.",
     "parameters": {"type": "object", "properties": {"si": {"type": "boolean"}}, "required": ["si"]}},
]


def _app():
    from . import app as A
    return A


def _modello(predefinito: str = "gpt-realtime") -> str:
    return (os.environ.get("VOCE_LIVE_MODEL") or predefinito).strip()


def chiave() -> bool:
    """01/01: una chiave di un altro servizio (sk-ant-…) messa qui per sbaglio faceva partire la voce dal vivo, che restava su «Mi collego…» e cadeva."""
    k = (os.environ.get("OPENAI_API_KEY") or "").strip()
    return bool(k) and not k.startswith("sk-ant-")


def permesso(u: dict) -> bool:
    """Solo l'amministratore, più i saloni messi a mano in VOCE_LIVE_SALONI."""
    if (u or {}).get("role") == "admin":
        return True
    saloni = {x.strip() for x in (os.environ.get("VOCE_LIVE_SALONI") or "").split(",") if x.strip()}
    return str((u or {}).get("id")) in saloni


def scelte(conn, did: int) -> dict:
    from . import studio_dati as D
    D.impostazioni(conn, did)
    r = conn.execute("SELECT voce_live FROM studio_impostazioni WHERE dealer_id=%s", (did,)).fetchone()
    v = (r or {}).get("voce_live") or {}
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            v = {}
    return pulisci(v)


def pulisci(v: dict) -> dict:
    v = v if isinstance(v, dict) else {}
    voce = v.get("voce") if v.get("voce") in ID_VOCI else "marin"
    try:
        vel = min(1.3, max(0.8, float(v.get("velocita") or 1.0)))
    except (TypeError, ValueError):
        vel = 1.0
    tono = v.get("tono") if v.get("tono") in TONI else "normale"
    return {"attiva": bool(v.get("attiva")), "voce": voce, "velocita": round(vel, 2), "tono": tono}


def salva(conn, did: int, a: dict) -> dict:
    v = {**scelte(conn, did), **{k: a[k] for k in ("attiva", "voce", "velocita", "tono") if k in a}}
    v = pulisci(v)
    conn.execute("UPDATE studio_impostazioni SET voce_live=%s, aggiornato=now() WHERE dealer_id=%s",
                 (json.dumps(v), did))
    conn.commit()
    return v


def _nome_salone(conn, did: int) -> str:
    try:
        from .studio_social import _info_salone
        return _info_salone(conn, did).get("nome") or "il salone"
    except Exception:
        conn.rollback()
        return "il salone"


def _nome_titolare(conn, did: int) -> str | None:
    try:
        from . import studio_cervello as C
        return C.nome_titolare(conn, did)
    except Exception:
        return None


def quadro(conn, did: int) -> str:
    """20/12 sera (titolare: «il modello voce gestisca un po' tutto in modo fluido, come ChatGPT»): i dati di oggi del
    salone già dentro la voce, così alle domande semplici risponde subito da sola, senza passare dal cervello."""
    from .voce import clean
    righe = []
    try:
        from . import studio_bot as B
        auto = B._auto(conn, did)[:25]
        if auto:
            righe.append(f"AUTO IN VENDITA ({len(auto)}): " + "; ".join(
                " ".join(str(x) for x in (a.get("marca"), a.get("modello"), a.get("anno"),
                                          f"{a['km']} km" if a.get("km") else None, a.get("carburante"),
                                          f"{a['prezzo']} euro" if a.get("prezzo") else None) if x) for a in auto))
        else:
            righe.append("AUTO IN VENDITA: nessuna.")
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
    try:
        from . import studio_dati as D
        ag = D.agenda(conn, did, {"da": "oggi", "a": "domani"}).get("appuntamenti") or []
        if ag:
            righe.append("AGENDA OGGI E DOMANI: " + "; ".join(
                " ".join(str(v) for v in (x.get("quando") or x.get("inizio") or x.get("giorno"), x.get("ora"),
                                          x.get("titolo") or x.get("cosa"), x.get("cliente")) if v)[:120] for x in ag[:12]))
        else:
            righe.append("AGENDA OGGI E DOMANI: niente in agenda.")
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
    testo = "\n".join(righe)
    try:
        testo = "\n".join(clean(r) if len(r) < 650 else r for r in righe)      # numeri in parole dove ci sta
    except Exception:
        pass
    return (testo + ultimi_discorsi(conn, did))[:8000]


def ultimi_discorsi(conn, did: int) -> str:
    """21/12 (titolare: «sono uscito e rientrato e non sapeva più di che preventivo parlavo»): la voce riparte da capo a
    ogni conversazione; qui riceve le ultime cose dette con Jarvis (la memoria del cervello), così riprende il filo."""
    from datetime import timedelta
    from . import studio_dati as D
    try:
        r = conn.execute("SELECT messaggi, aggiornato FROM studio_conversazioni WHERE dealer_id=%s", (did,)).fetchone()
        mess = (r or {}).get("messaggi") or []
        # 23/12: come la memoria del cervello (8 ore): il discorso di ieri non è «poco fa», «mandalo» non parla di quello
        from .studio_cervello_memoria import MEMORIA_ORE
        quando = (r or {}).get("aggiornato")
        if quando and D.dt(quando) < D.ora() - timedelta(hours=MEMORIA_ORE):
            return ""
        if isinstance(mess, str):
            mess = json.loads(mess)
        righe = []
        for m in mess[-14:]:
            if not isinstance(m, dict) or m.get("role") not in ("user", "assistant"):
                continue
            c = m.get("content")
            if isinstance(c, list):
                c = " ".join(str(b.get("text") or "") for b in c if isinstance(b, dict) and b.get("type") == "text")
            c = " ".join(str(c or "").split())
            # i vecchi «non riesco» non si riportano: la voce li ripeteva senza nemmeno provare
            if c and m["role"] == "assistant" and re.search(r"(?i)\bnon (?:riesco|posso|sono in grado|è possibile)\b", c):
                continue
            if c:
                righe.append(("Titolare: " if m["role"] == "user" else "Jarvis: ") + c[:300])
        if not righe:
            return ""
        return ("\n\nULTIMA CONVERSAZIONE CON IL TITOLARE (poco fa; riprendi da qui: se dice «il preventivo», «quello», "
                "«mandalo» parla di queste cose, non chiedere di nuovo di cosa si tratta):\n" + "\n".join(righe[-10:]))
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        return ""


# 22/12 (titolare: «non prende ordini»): il modello decideva da solo se passare la frase al cervello, e spesso non lo faceva.
# Con turni="pagina" OpenAI non risponde da sola: la pagina manda la frase trascritta al cervello e poi chiede di dirla.
# La pagina lo chiede nella richiesta: una pagina vecchia rimasta aperta continua con i turni di prima.
TURNI_PAGINA = """

CHI PASSA LE RICHIESTE: di solito la richiesta del titolare la passa a Jarvis direttamente l'app. Quando trovi un messaggio
«RISPOSTA DI JARVIS da dire adesso», quella è la risposta all'ultima richiesta: dilla al titolare con le regole di sopra,
senza chiamare strumenti e senza dire «un attimo». Se ce n'è più di una non ancora detta, dille tutte."""


def configurazione(salone: str, s: dict, nome: str | None = None, dati: str | None = None, turni_pagina: bool = False) -> dict:
    """La sessione Realtime: istruzioni, voce, velocità, trascrizione in italiano, turni «semantici», strumenti.
    nome: come si chiama il titolare (20/12 carattere: lo chiama per nome), se lo sa."""
    istr = ("LINGUA: il titolare parla ITALIANO. Capisci e rispondi SEMPRE e SOLO in italiano, anche se una parola ti "
            "sembra spagnola o di un'altra lingua: è italiano. La richiesta che passi a chiedi_a_jarvis scrivila in "
            "italiano, con le parole del titolare.\n"
            "Non dire MAI di tua iniziativa «non posso» o «non riesco»: per qualsiasi cosa da fare (mandare un messaggio "
            "su Instagram o WhatsApp, preparare un preventivo o un file, fissare, cercare) chiama chiedi_a_jarvis con la "
            "richiesta completa (chi, cosa, quale auto, il testo se l'ha dettato) e riporta quello che risponde.\n"
            "FILE: Jarvis SA creare file (PDF del preventivo, Word, Excel) e li consegna nella chat con il tasto per "
            "scaricarli. «Passamelo in chat», «mandami il file», «fammi il PDF» = chiama SUBITO chiedi_a_jarvis con "
            "«prepara il PDF di <cosa> e passamelo in chat», dicendo di quale preventivo o documento si parla (prendilo "
            "dall'ultima conversazione). Se in passato è stato detto che non si poteva, non vale più.\n") + ISTRUZIONI.format(salone=salone, tono=TONI[s["tono"]])
    if nome:
        istr += f"\nIl titolare si chiama {nome}: chiamalo {nome}."
    if dati:
        istr += ("\n\nDATI DEL SALONE ADESSO (veri, aggiornati a inizio conversazione). ECCEZIONE alla regola sopra: se la "
                 "domanda si risponde con questi dati (che auto ho, quanto costa la tale, cosa ho in agenda) rispondi "
                 "SUBITO tu, senza chiamare chiedi_a_jarvis, in modo naturale e veloce. Per tutto il resto (fare, "
                 "preparare, mandare, cercare occasioni, clienti, conti, officina, o se il dato qui non c'è) chiama "
                 "chiedi_a_jarvis. Se non hai capito bene una frase, chiedi «scusa, puoi ripetere?»: non tirare a "
                 "indovinare e non ripetere quello che hai già detto.\n" + dati)
    # «low» poteva aspettare fino a 8 secondi di silenzio prima di chiudere la frase (sembrava muto); «auto» al massimo 4
    turni = {"type": "semantic_vad", "eagerness": "auto"}
    if turni_pagina:
        istr += TURNI_PAGINA
        turni.update(create_response=False, interrupt_response=True)
    return {"type": "realtime", "model": _modello(),
            "instructions": istr,
            "audio": {"input": {"transcription": {"model": "gpt-4o-transcribe", "language": "it",
                                                  "prompt": "Conversazione in italiano in un autosalone: auto usate, "
                                                            "preventivo, tagliando, permuta, appuntamento, Golf, Audi, "
                                                            "Panda, Jarvis."},
                                "noise_reduction": {"type": "near_field"},
                                "turn_detection": turni},
                      "output": {"voice": s["voce"], "speed": s["velocita"]}},
            "tools": STRUMENTI, "tool_choice": "auto"}


def _http(metodo: str, url: str, **kw):
    import httpx                                   # 20/12: requests non è installato sul server (come voce.py)
    with httpx.Client(timeout=httpx.Timeout(20, connect=8)) as c:
        return c.request(metodo, url, headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"],
                                               **kw.pop("headers", {})}, **kw)


def chiave_usa_e_getta(cfg: dict) -> dict:
    r = _http("POST", "https://api.openai.com/v1/realtime/client_secrets",
              headers={"Content-Type": "application/json"},
              json={"expires_after": {"anchor": "created_at", "seconds": 600}, "session": cfg})
    if r.status_code >= 300:
        log.warning("VOCELIVE sessione rifiutata da OpenAI: %s %s", r.status_code, r.text[:300])
        raise RuntimeError("credito" if "insufficient_quota" in r.text else "OpenAI non ha aperto la sessione")
    d = r.json()
    val = d.get("value") or (d.get("client_secret") or {}).get("value")
    if not val:
        raise RuntimeError("risposta di OpenAI senza chiave")
    return {"chiave": val, "scade": d.get("expires_at"), "modello": cfg.get("model")}


def campione(voce: str) -> bytes:
    with _lock:
        if voce in _campioni:
            return _campioni[voce]
    r = _http("POST", "https://api.openai.com/v1/audio/speech", headers={"Content-Type": "application/json"},
              json={"model": "gpt-4o-mini-tts", "voice": voce, "input": CAMPIONE, "response_format": "mp3",
                    "instructions": "Parla in italiano, tono naturale e cordiale."})
    if r.status_code >= 300:
        log.warning("VOCELIVE campione %s: %s %s", voce, r.status_code, r.text[:200])
        raise RuntimeError("campione non disponibile")
    with _lock:
        _campioni[voce] = r.content
    return r.content


def _tetto(did: int) -> None:
    oggi = time.strftime("%Y%m%d")
    lim = int(os.environ.get("VOCE_LIVE_GIORNO", "80"))
    with _lock:
        for k in [k for k in _uso if k[1] != oggi]:
            del _uso[k]
        _uso[(did, oggi)] = _uso.get((did, oggi), 0) + 1
        n = _uso[(did, oggi)]
    if n > lim:
        _app().err(429, "Voce dal vivo: limite di oggi raggiunto")


# ------------------------------------------------------------------ rotte
def _utente(request: Request, u: dict | None = None) -> dict:
    from . import studio_api as SA
    u = u or SA._utente(request)
    if not permesso(u):
        _app().err(403, "La voce dal vivo non è ancora attiva per questo account")
    return u


async def _esegui(fn):
    from starlette.concurrency import run_in_threadpool
    return await run_in_threadpool(fn)


def porta_jarvis2() -> bool:
    """La pagina di Jarvis da sola (/studio/jarvis). 29/12, titolare: «tutta quella pagina via, devo entrare e vedere subito Jarvis normale
    con le cose attorno»: spenta di base, si sta nel gestionale. JARVIS2_PORTA=si la riapre."""
    return (os.environ.get("JARVIS2_PORTA") or "").strip().lower() == "si"


async def stato(request: Request):
    from . import studio_api as SA
    u = SA._utente(request)
    if not permesso(u):
        return SA._json({"permesso": False})

    def lavoro():
        with _app().connect() as conn:
            return scelte(conn, u["id"])
    s = await _esegui(lavoro)
    return SA._json({"permesso": True, "jarvis2": porta_jarvis2(), "chiave": chiave(), "modello": _modello(), **s,
                     "voci": [{"id": v, "descrizione": d} for v, d in VOCI],
                     "toni": [{"id": k, "nome": k.capitalize()} for k in TONI]})


async def impostazioni(request: Request):
    from . import studio_api as SA
    u = SA._utente(request)
    a = SA._valida(await SA._corpo(request))      # prima il JSON (400 chiaro), poi il permesso della voce dal vivo
    _utente(request, u)

    def lavoro():
        with _app().connect() as conn:
            return salva(conn, u["id"], a)
    return SA._json({"ok": True, **await _esegui(lavoro)})


async def campione_rotta(request: Request):
    _utente(request)
    voce = request.query_params.get("voce") or ""
    if voce not in ID_VOCI:
        _app().err(400, "Voce sconosciuta")
    if not chiave():
        _app().err(503, "Manca la chiave di OpenAI")
    try:
        audio = await _esegui(lambda: campione(voce))
    except Exception:
        _app().err(502, "Il campione di questa voce non è disponibile: provala parlando")
    return Response(audio, media_type="audio/mpeg", headers={"Cache-Control": "private, max-age=86400"})


async def sessione(request: Request):
    from . import studio_api as SA
    u = SA._utente(request)
    a = SA._valida(await SA._corpo(request))
    _utente(request, u)
    if not chiave():
        _app().err(503, "Manca la chiave di OpenAI")
    _tetto(u["id"])

    def lavoro():
        with _app().connect() as conn:
            return configurazione(_nome_salone(conn, u["id"]), scelte(conn, u["id"]), _nome_titolare(conn, u["id"]),
                                  quadro(conn, u["id"]), a.get("turni") == "pagina")
    cfg = await _esegui(lavoro)
    try:
        out = await _esegui(lambda: chiave_usa_e_getta(cfg))
    except Exception as e:
        log.warning("VOCELIVE salone=%s: %s", u["id"], str(e)[:200])
        _app().err(502, "La voce dal vivo non risponde: riprova tra poco")
    log.warning("VOCELIVE sessione aperta salone=%s modello=%s voce=%s", u["id"], cfg["model"],
                cfg["audio"]["output"]["voice"])
    return SA._json(out)


async def errore(request: Request):
    """Il telefono manda qui l'errore di OpenAI (WebRTC): finisce nei log, niente di più."""
    from . import studio_api as SA
    u = SA._utente(request)
    a = SA._valida(await SA._corpo(request))
    log.warning("VOCELIVE errore salone=%s: %s", u["id"], " ".join(str(a.get("testo") or "").split())[:500])
    return SA._json({"ok": True})


def _parola(v) -> str:
    """Solo parole singole minuscole (stati, codici): nei log dei turni non può finire una frase detta."""
    v = str(v or "")
    return v if re.fullmatch(r"[a-z_-]{1,30}", v) else "?"


async def turno(request: Request):
    """Una riga di log per ogni passo della voce (aperta, turno, ripiego, chiusa): connessione, canale, parlato rilevato,
    trascrizione, strumento, stato della risposta, audio partito, millisecondi. Mai il testo detto."""
    from . import studio_api as SA
    u = SA._utente(request)
    a = SA._valida(await SA._corpo(request))
    ms = a.get("ms")
    log.warning("VOCELIVE turno salone=%s %s ms=%s", u["id"],
                " ".join([f"{k}={_parola(a.get(k))}" for k in ("fase", "conn", "canale", "strumento", "stato")]
                         + [f"{k}={'si' if a.get(k) is True else 'no'}" for k in ("parlato", "trascritto", "audio")]),
                int(ms) if isinstance(ms, (int, float)) and 0 <= ms < 1e7 else "?")
    return SA._json({"ok": True})


def pagina(request: Request):
    return FileResponse(_app().SITE / "studio_voce_live.html", headers={"Cache-Control": "no-cache"})


ROTTE = [
    Route("/studio/voce", pagina),
    Route("/api/studio/voce-live/stato", stato),
    Route("/api/studio/voce-live/impostazioni", impostazioni, methods=["POST"]),
    Route("/api/studio/voce-live/campione", campione_rotta),
    Route("/api/studio/voce-live/sessione", sessione, methods=["POST"]),
    Route("/api/studio/voce-live/errore", errore, methods=["POST"]),
    Route("/api/studio/voce-live/turno", turno, methods=["POST"]),
]
