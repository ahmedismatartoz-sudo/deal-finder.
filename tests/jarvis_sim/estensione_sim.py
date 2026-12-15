"""L'estensione di Chrome recitata via HTTP sul server vero: dal «sì» di Jarvis fino a «è online» e a «tolta»."""
import json, os, sys, time, urllib.request, urllib.error, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
os.environ.setdefault("SECRET_KEY", "sim-segreto-di-prova-0123456789")
S = json.load(open(os.path.join(os.path.dirname(__file__), "server.json")))
BASE, TOK = f"http://127.0.0.1:{S['porta']}", S["token"]["1"]
from dealfinder.web import gestionale_canali as GC
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
KO = []


def http(metodo, url, corpo=None, token=True):
    h = {"Content-Type": "application/json"}
    if token:
        h["Authorization"] = "Bearer " + TOK
    req = urllib.request.Request(BASE + url, data=json.dumps(corpo).encode() if corpo is not None else None, headers=h, method=metodo)
    t = time.time()
    try:
        with op.open(req, timeout=40) as r:
            return r.status, json.loads(r.read() or b"{}"), time.time() - t
    except urllib.error.HTTPError as e:
        b = e.read()
        try:
            return e.code, json.loads(b), time.time() - t
        except Exception:
            return e.code, {"grezzo": b[:200].decode("utf-8", "replace")}, time.time() - t


def passo(nome, ok, dettaglio=""):
    print(("ok  " if ok else "KO  ") + nome + ("" if ok else " | " + str(dettaglio)[:400]))
    if not ok:
        KO.append(nome)


def chiedi(frase):
    st, d, sec = http("POST", "/api/studio/chiedi", {"testo": frase})
    return st, d, sec


k = GC.chiave_estensione(1)
q = urllib.parse.quote
# 1) Jarvis: «pubblica la golf su subito» -> piano -> sì dal tasto
st, d, sec = chiedi("pubblica la golf su subito")
passo("Jarvis prepara la pubblicazione e chiede il sì", st == 200 and d.get("azione"), d)
aid_azione = (d.get("azione") or {}).get("id")
st2, d2, _ = http("POST", f"/api/studio/azioni/{aid_azione}/conferma", {})
passo("tasto «Sì, fallo»", st2 == 200 and d2.get("ok"), d2)
st3, d3, _ = http("POST", f"/api/studio/azioni/{aid_azione}/conferma", {})
passo("secondo tocco sul «Sì»: niente errore a schermo", st3 == 200 and (d3.get("gia_decisa") or d3.get("ok")), d3)
# 2) l'estensione legge la coda
st, coda, sec = http("GET", f"/api/studio/portali/coda?k={q(k)}&v=1.4.4&entrato=subito,autoscout24", token=False)
passo("l'estensione legge la coda", st == 200 and coda.get("pubblica"), coda)
passo("di notte la coda non è in pausa (blocco orari tolto)", coda.get("pausa") is None, coda.get("pausa"))
pubblicati = 0
for voce in coda.get("pubblica") or []:
    sch = voce["scheda"]
    rit = sch["ritorno"]
    passo(f"auto {sch.get('id')}: pubblica da sola dopo il sì", voce.get("pubblica_da_sola") is True, voce.get("pubblica_da_sola"))
    passo(f"auto {sch.get('id')}: la scheda per il portale ha titolo, prezzo e foto", bool(sch.get("titolo") or sch.get("marca")) and bool(sch.get("prezzo")) and len(sch.get("foto") or []) >= 3,
          {x: sch.get(x) for x in ("titolo", "marca", "prezzo")} | {"foto": len(sch.get("foto") or [])})
    passo(f"auto {sch.get('id')}: nella scheda non c'è la targa né il prezzo d'acquisto", "comprata_a" not in sch and "prezzo_acquisto" not in sch and not sch.get("note"), list(sch)[:40])
    for p in voce["portali"]:
        url = {"subito": "https://www.subito.it/auto/annuncio-prova-%s.htm", "autoscout24": "https://www.autoscout24.it/annunci/prova-%s",
               "automobile": "https://www.automobile.it/annunci/prova-%s", "facebook": "https://www.facebook.com/marketplace/item/%s",
               "autosupermarket": "https://www.autosupermarket.it/annuncio/prova-%s", "mobilede": "https://suchen.mobile.de/fahrzeuge/details.html?id=%s"}[p] % (sch.get("id") or 1)
        st, r, _ = http("POST", rit["url"], {"portale": p, "stato": "compilato", "firma": rit["firme"][p], "scade": rit["scade"]}, token=False)
        passo(f"auto {sch.get('id')} {p}: modulo compilato", st == 200, r)
        st, r, _ = http("POST", rit["url"], {"portale": p, "stato": "pubblicato", "url": url, "firma": rit["firme"][p], "scade": rit["scade"]}, token=False)
        passo(f"auto {sch.get('id')} {p}: pubblicato con il link", st == 200, r)
        pubblicati += st == 200
        st, r, _ = http("POST", rit["url"], {"portale": p, "stato": "pubblicato", "url": url, "firma": "0" * 32, "scade": rit["scade"]}, token=False)
        passo(f"auto {sch.get('id')} {p}: una ricevuta falsa viene rifiutata", st == 403, (st, r))
passo("almeno un annuncio pubblicato dall'estensione", pubblicati >= 1, pubblicati)
st, coda2, _ = http("GET", f"/api/studio/portali/coda?k={q(k)}&v=1.4.4&entrato=subito,autoscout24", token=False)
passo("la coda dopo: gli annunci pubblicati non tornano", not any(v for v in coda2.get("pubblica") or [] if set(v["portali"]) & {"subito"} and v["scheda"].get("id") == S["ids"].get("golf")), coda2.get("pubblica"))
st, d, _ = http("GET", "/api/studio/portali/stato")
passo("stato portali: estensione accesa e portali collegati", st == 200 and (d.get("estensione") or {}).get("accesa"), d.get("estensione"))
st, d, _ = http("GET", "/api/studio/avvisi")
tit = " | ".join(str(a.get("titolo")) for a in (d.get("avvisi") or []))[:600] if isinstance(d, dict) else str(d)[:300]
passo("il titolare viene avvisato che l'annuncio è online", "online" in tit.lower() or "pubblicat" in tit.lower(), tit)
# 3) chiave sbagliata e chiave di un altro
st, r, _ = http("GET", "/api/studio/portali/coda?k=1.9999999999.abcdef", token=False)
passo("chiave dell'estensione falsa: rifiutata", st == 401, (st, r))
# 4) togli: Jarvis -> sì -> l'estensione toglie
st, d, _ = chiedi("togli la jaguar da tutti i portali")
aid_azione = (d.get("azione") or {}).get("id")
if aid_azione:
    http("POST", f"/api/studio/azioni/{aid_azione}/conferma", {})
    st, coda3, _ = http("GET", f"/api/studio/portali/coda?k={q(k)}&v=1.4.4&entrato=subito,autoscout24", token=False)
    tg = coda3.get("togli") or []
    passo("l'estensione riceve gli annunci da togliere", st == 200 and len(tg) >= 1, coda3)
    for t in tg:
        st, r, _ = http("POST", t["ritorno"], {"portale": t["portale"], "stato": "tolto", "firma": t["firma"], "scade": t["scade"]}, token=False)
        passo(f"tolto da {t['portale']}", st == 200, r)
else:
    passo("Jarvis prepara il «togli» (la jaguar è su qualche portale)", False, d.get("risposta"))
# 5) tempi delle risposte di Jarvis senza il modello vero
for f in ("apri lo stock", "cerca la golf nello stock", "stock", "agenda", "mostrami le foto"):
    st, d, sec = chiedi(f)
    passo(f"«{f}»: {sec * 1000:.0f} ms (server, senza il tempo del modello)", st == 200 and sec < 1.5, (st, sec, str(d)[:200]))
print("\nKO:", len(KO), KO)
