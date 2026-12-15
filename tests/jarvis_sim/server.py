"""Il sito vero in locale, sul database delle simulazioni già pieno di dati (stock, officina, clienti, chat, bot).

    PYTHONPATH=tests/jarvis_sim python tests/jarvis_sim/server.py 8765     # scrive server.json (porta, accessi di prova)
    python tests/jarvis_sim/rotte.py                 # tutte le rotte GET: stato e tempo
    python tests/jarvis_sim/estensione_sim.py        # l'estensione di Chrome recitata via HTTP, dal sì a «è online»
    node tests/jarvis_sim/tasti.js /studio tel       # ogni scheda, ogni tasto: errori JS, tasti morti o coperti, ecc.
Il modello è finto.py (a regole): serve a provare la pagina, non l'intelligenza di Jarvis."""
import json, os, sys, importlib, logging
import base, semina, motore
PORTA = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
os.environ["PUBLIC_URL"] = f"http://127.0.0.1:{PORTA}"
base.crea_db()
c = base.conn(); motore.IDS.update(semina.tutto(c)); c.close()
for nome in ("s_officina", "s_stock", "s_resto", "s_chat", "s_bot"):
    try:
        importlib.import_module(nome).giro()
    except Exception as e:
        print("semina", nome, "fermata:", type(e).__name__, str(e)[:200], flush=True)
print("semina: simulazioni", len(motore.RIS), "con problemi", sum(1 for r in motore.RIS if r["problemi"]), flush=True)
from dealfinder.web import sessions, auth
c = base.conn()
tok = {}
for did in (1, 2):
    sid = sessions.open_session(c, did, "sim", "simulazione")
    c.commit()
    tok[str(did)] = auth.make_token(did, "commerciante", sid)
c.close()
json.dump({"token": tok, "porta": PORTA, "ids": {k: v for k, v in motore.IDS.items() if isinstance(v, (int, str))}},
          open(os.path.join(os.path.dirname(__file__), "server.json"), "w"))
# il modello a regole, per provare la pagina vera (Jarvis e Chat) senza chiave
import finto
from dealfinder.ai import client as _ai
from dealfinder.web import studio_chat as _CH
os.environ["ANTHROPIC_API_KEY"] = "finta-solo-locale"
_ai.crea = lambda **kw: finto.crea(**kw)
_ai.provider = lambda: "anthropic"
_CH.CREA = finto.crea
logging.getLogger().removeHandler(base.CATTURA)
logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s %(message)s")
import uvicorn
print("server pronto", flush=True)
uvicorn.run("dealfinder.web.app:app", host="127.0.0.1", port=PORTA, log_level="warning", access_log=False)
