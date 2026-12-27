"""Simulatore di Jarvis per girare i video (docs/jarvis2.md, in fondo).

  GET /studio/jarvis/simulatore        la pagina: quella vera (jarvis2.html) più i file jarvis2_sim_*
  GET /api/studio/j2/simulatore        ha il permesso? (stesso accesso di Jarvis) e la voce vera è accesa?

Qui non c'è altro, apposta: copioni, foto e audio stanno nel browser di chi scrive; nessun modello, nessuna tabella, nessun invio. L'unica
rotta che la pagina usa in più è quella della voce (POST /api/studio/j2/voce), per preparare le frasi prima di girare.
Il file autonomo lo fa scripts/simulatore_jarvis.py con gli stessi pezzi (compone).
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

from starlette.requests import Request
from starlette.responses import HTMLResponse
from starlette.routing import Route

# l'ordine conta: «avvio» prima di jarvis2.js (accende il simulatore), gli altri dopo
PRIMA = ("jarvis2_sim_avvio.js",)
DOPO = ("jarvis2_sim_schede.js", "jarvis2_sim_ascolto.js", "jarvis2_sim_memoria.js", "jarvis2_sim_esempio.js", "jarvis2_sim_marco.js", "jarvis2_sim_motore.js", "jarvis2_sim_regia.js")
FILE = ("jarvis2.html", "jarvis2.css", "jarvis2.js", "studio_nuovo_sfera.js", "jarvis2_sim.css", *PRIMA, *DOPO)


def compone(cartella: Path) -> str:
    """La pagina vera di Jarvis con in più i file del simulatore: se la pagina vera cambia, cambia anche questa."""
    html = (cartella / "jarvis2.html").read_text(encoding="utf-8")

    def script(nomi) -> str:
        return "".join(f'<script src="/static/scovo/{n}?v=__V__" defer></script>\n' for n in nomi)
    css = '<link rel="stylesheet" href="/static/scovo/jarvis2.css?v=__V__">\n'
    sfera, fine = '<script src="/static/scovo/studio_nuovo_sfera.js', "</head>"
    for pezzo in ("<title>Jarvis</title>", css, sfera, fine):
        if html.count(pezzo) != 1:
            raise ValueError(f"jarvis2.html è cambiata: non trovo {pezzo!r}")
    return (html.replace("<title>Jarvis</title>", "<title>Simulatore di Jarvis</title>")
            .replace(css, css + '<link rel="stylesheet" href="/static/scovo/jarvis2_sim.css?v=__V__">\n')
            .replace(sfera, script(PRIMA) + sfera).replace(fine, script(DOPO) + fine))


def pagina(request: Request):
    from . import app as A
    ver = hashlib.sha256(b"".join((A.SITE / f).read_bytes() for f in FILE)).hexdigest()[:10]
    A.versione_statica(ver)
    return HTMLResponse(compone(A.SITE).replace("__V__", ver), headers={"Cache-Control": "no-cache", "X-Robots-Tag": "noindex, nofollow"})


def accesso(request: Request):
    """401 senza accesso, 403 a chi non ha Jarvis: la pagina resta chiusa."""
    from . import studio_api as SA
    from . import studio_voce_live as VL
    VL._utente(request)
    return SA._json({"ok": True, "voce": VL.chiave() or bool(os.environ.get("GOOGLE_TTS_KEY"))})


ROTTE = [Route("/studio/jarvis/simulatore", pagina), Route("/api/studio/j2/simulatore", accesso)]
