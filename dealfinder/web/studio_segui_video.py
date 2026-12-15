"""Skovo Studio, i video seguiti dalla Chat (15/12).

Titolare: «quando do un compito a Jarvis nella Chat (fai il video) lui non mi avvisa finché non gli scrivo io di nuovo.
Se sta lavorando ci deve essere la rotellina e quando finisce mi deve avvisare da solo: fatto / fallito».

Un video va in coda in studio_video_lavori e lo monta il worker dei video, che è un ALTRO processo: da qui lo stato si
legge solo dal database. `segui` (chiamata dai gestori dopo crea_lavoro) apre in chat il messaggio con la rotellina
tramite studio_chat.segui_in_chat e gli passa `leggi_lavoro`, che a ogni giro fa una SELECT sola e dice:
  None / "video · montaggio 55%"  -> ancora in corso (testo accanto alla rotellina)
  (testo, extra)                  -> finito: «Il video X è pronto» con anteprima e link, oppure «non è riuscito: motivo».
Fuori dalla Chat grande segui_in_chat non fa nulla e resta tutto come prima (avviso quando è pronto).
"""
from __future__ import annotations

import logging
import re

from . import studio_dati as D

log = logging.getLogger(__name__)

USCITE_IN_CHAT = 2                     # formati mostrati nel messaggio finale (9:16 e 16:9): «Guarda» + «Scarica» l'uno
FRASE_MODELLO = ("Il video «{titolo}» è in coda: in chat c'è già il messaggio con la rotellina, che diventa DA SOLO "
                 "«pronto» (con il video da guardare) oppure «non riuscito» (con il motivo). Intanto il titolare può "
                 "chiederti altro: NON dire che è fatto, non promettere tempi e non aspettare.")


def _pulito(v, lungo: int = 200) -> str:
    return re.sub(r"\s+", " ", str(v or "")).strip()[:lungo]


def _in_corso(x: dict, davanti) -> str:
    """Il testo accanto alla rotellina: «video · in coda (2 prima)», «video · montaggio 55%»."""
    if x.get("stato") == "in_coda":
        n = D._intero(davanti) or 0
        return "video · in coda" + (f" ({n} prima)" if n else "")
    fase = _pulito(x.get("fase"), 40) or "in preparazione"
    av = x.get("avanzamento")
    return f"video · {fase}" + (f" {int(av)}%" if isinstance(av, (int, float)) else "")


def _pronto(x: dict, nome: str) -> tuple[str, dict]:
    link = []
    if x.get("anteprima"):
        link.append({"tipo": "foto", "url": x["anteprima"], "testo": "Anteprima"})
    uscite = sorted(x.get("uscite") or [], key=lambda u: u.get("formato") != "9:16")[:USCITE_IN_CHAT]
    for u in uscite:
        f = f" ({u['formato']})" if u.get("formato") and len(uscite) > 1 else ""
        link.append({"tipo": "scarica", "url": u["url"], "testo": f"▶ Guarda il video{f}"})
        link.append({"tipo": "scarica", "url": u["scarica"], "testo": f"⬇ Scarica{f}"})
    try:
        durata = round(float(uscite[0].get("durata") or 0)) if uscite else 0
    except (TypeError, ValueError):
        durata = 0
    testo = f"Il video «{nome}» è pronto" + (f" (dura {durata} secondi)" if durata else "") + ". "
    testo += "Guardalo qui sotto o nella sezione Video." if uscite else "Lo trovi nella sezione Video."
    note = [_pulito(n, 160) for n in (x.get("note") or []) if _pulito(n)][:1]
    if note:
        testo += f" Nota: {note[0].rstrip('.')}."
    return testo, ({"link": link} if link else {})


def leggi_lavoro(did: int, lid: int, titolo: str = ""):
    """Il `leggi(conn)` di studio_chat.segui_in_chat per un lavoro video: una SELECT filtrata per salone e lavoro (più
    quella dei file, una volta sola, quando è pronto). Mai eccezioni: se la lettura non riesce si riprova al giro dopo."""
    did, lid = int(did), int(lid)

    def leggi(conn):
        from . import studio_video as SV
        nome = _pulito(titolo, 60) or "richiesto"
        try:
            r = conn.execute(
                "SELECT l.id, l.tipo, l.stato, l.titolo, l.fase, l.errore, l.esito, l.creato, l.iniziato, l.finito, "
                "(SELECT count(*) FROM studio_video_lavori c WHERE c.stato='in_coda' AND (c.creato, c.id) < (l.creato, l.id)) "
                "AS davanti FROM studio_video_lavori l WHERE l.id=%s AND l.dealer_id=%s", (lid, did)).fetchone()
            if not r:
                return f"Il video «{nome}» non c'è più: è stato cancellato dalla sezione Video.", {}
            r = dict(r)
            nome = _pulito(r.get("titolo"), 60) or nome
            stato = r.get("stato")
            if stato in ("in_coda", "in_corso"):
                return _in_corso(SV._lavoro_json(conn, r), r.get("davanti"))
            if stato == "errore":
                motivo = _pulito(r.get("errore"), 300).rstrip(".") or "c'è stato un problema tecnico"
                return (f"Il video «{nome}» non è riuscito: {motivo}. Chiedimelo di nuovo o tocca «Rifai» nella sezione "
                        "Video."), {}
            if stato == "annullato":
                return f"Il video «{nome}» è stato annullato.", {}
            us = [dict(u) for u in conn.execute(
                "SELECT id, lavoro_id, tipo, formato, durata_s, byte, larghezza, altezza, nome FROM studio_video_file "
                "WHERE dealer_id=%s AND lavoro_id=%s AND completo ORDER BY id", (did, lid)).fetchall()]
            return _pronto(SV._lavoro_json(conn, r, us), nome)
        except Exception as e:
            try:
                conn.rollback()
            except Exception:
                pass
            log.info("STUDIO video seguito: lettura non riuscita (lavoro %s, %s)", lid, type(e).__name__)
            return None
    return leggi


def segui(did: int, out: dict) -> dict:
    """Dopo crea_lavoro: se siamo nella Chat grande il video si segue in chat (rotellina, poi pronto / non riuscito) e
    al modello torna una frase che non promette nulla di vago; altrove l'esito resta com'era."""
    lid = D._intero(out.get("lavoro_id")) if isinstance(out, dict) and out.get("ok") else None
    if not lid:
        return out
    titolo = _pulito(out.get("titolo"), 60) or "richiesto"
    try:
        from . import studio_chat as CH
        mid = CH.segui_in_chat(f"il video «{titolo}»", leggi_lavoro(did, lid, titolo))
    except Exception as e:                       # il video è già in coda: senza messaggio resta l'avviso di sempre
        log.warning("STUDIO video seguito: messaggio in chat non creato (lavoro %s, %s)", lid, type(e).__name__)
        mid = None
    if not mid:
        return out
    frase = FRASE_MODELLO.format(titolo=titolo)
    return {**out, "in_sottofondo": True, "messaggio_id": mid, "messaggio": frase, "frase": frase}
