"""Tutte le rotte GET del sito vero, da commerciante: stato e tempo. Segna 500, lente e risposte rotte."""
import json, os, re, sys, time, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
os.environ.setdefault("SECRET_KEY", "sim-segreto-di-prova-0123456789")
os.environ.pop("DATABASE_URL", None)
S = json.load(open(os.path.join(os.path.dirname(__file__), "server.json")))
BASE = f"http://127.0.0.1:{S['porta']}"
TOK = S["token"]["1"]
IDS = S["ids"]
from dealfinder.web import app as A
from starlette.routing import Route, Mount


def tutte(rotte, prefisso=""):
    for r in rotte:
        if isinstance(r, Mount):
            yield from tutte(r.routes or [], prefisso + r.path)
        elif isinstance(r, Route):
            yield prefisso + r.path, sorted(r.methods or [])


PARAM = {"id": IDS.get("golf", 1), "aid": IDS.get("golf", 1), "auto_id": IDS.get("golf", 1), "lid": 1, "cid": 1, "fid": 1, "jid": 1,
         "slug": "wrc-auto", "numero": 1, "pid": 1, "rid": 1, "n": 1, "nome": "x", "token": "x", "chiave": "x", "portale": "subito",
         "tipo": "x", "anno": 2026, "mese": 12, "file_id": 1, "foto_id": 1, "lavoro_id": 1, "codice": "x", "path": "x", "sid": "x"}
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
ris = []
visti = set()
for path, metodi in tutte(A.app.routes):
    if "GET" not in metodi or path in visti:
        continue
    visti.add(path)
    url = re.sub(r"\{(\w+)(?::\w+)?\}", lambda m: str(PARAM.get(m.group(1), 1)), path)
    if any(x in url for x in ("/esci", "/logout", "/stream", "/sse", "/eventi/flusso", "/oauth/", "/collega/avvia", "/ritorno")):
        continue
    req = urllib.request.Request(BASE + url, headers={"Authorization": "Bearer " + TOK, "Cookie": "scovo_t=" + TOK})
    t = time.time()
    try:
        with op.open(req, timeout=20) as r:
            st, corpo, tipo = r.status, r.read(200000), r.headers.get("content-type", "")
    except urllib.error.HTTPError as e:
        st, corpo, tipo = e.code, e.read(2000), e.headers.get("content-type", "")
    except Exception as e:
        st, corpo, tipo = 0, str(e).encode(), ""
    ris.append((path, url, st, round(time.time() - t, 3), len(corpo), tipo.split(";")[0], corpo[:160].decode("utf-8", "replace")))
print("rotte GET provate:", len(ris))
per = {}
for r in ris:
    per[r[2]] = per.get(r[2], 0) + 1
print("stati:", dict(sorted(per.items())))
print("--- 500 e errori di rete")
for r in ris:
    if r[2] >= 500 or r[2] == 0:
        print(r[2], r[1], "|", r[6][:140].replace("\n", " "))
print("--- lente (> 0.4 s)")
for r in sorted(ris, key=lambda x: -x[3])[:15]:
    if r[3] > 0.4:
        print(r[3], r[2], r[1])
json.dump(ris, open(os.path.join(os.path.dirname(__file__), "rotte.json"), "w"))
