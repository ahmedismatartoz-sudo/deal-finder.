"""Server delle prove dell'estensione (non va nello zip, non va in produzione).

    python3 estensione_chrome/prove/server_prova.py      (dalla radice del repo)

- http://localhost:8811  = "Skovo": il gestionale VERO (rotte di gestionale.py e gestionale_canali.py, pagina e file
  statici veri) su un Postgres temporaneo (tests/pg_vero) con un salone e due auto con foto. L'accesso è finto
  (commerciante 1) e i link degli annunci sono ammessi anche su 127.0.0.1 (le pagine finte).
- http://127.0.0.1:8822 = i 6 portali FINTI: /finto/<portale>/inserisci (modulo, vedi portale_finto.js), conferma
  dopo "Pubblica", pagina "il mio annuncio" con Elimina + conferma (+ motivo "Venduto"), /finto/stato (JSON).
Si ferma con Ctrl+C. Scrive "PRONTO" quando i due server rispondono.
"""
from __future__ import annotations

import base64
import io
import json
import os
import sys
import threading
import time

RADICE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, RADICE)
QUI = os.path.dirname(os.path.abspath(__file__))

from starlette.applications import Starlette  # noqa: E402
from starlette.requests import Request  # noqa: E402
from starlette.responses import HTMLResponse, JSONResponse, Response  # noqa: E402
from starlette.routing import Mount, Route  # noqa: E402
from starlette.staticfiles import StaticFiles  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

PORTA_SKOVO, PORTA_PORTALI = 8811, 8822
PORTALI = ("subito", "autoscout24", "facebook", "automobile", "autosupermarket", "mobilede")

# ------------------------------------------------------------------ campi dei moduli finti (etichette diverse per portale)
MARCHE = ["Volkswagen", "Fiat", "BMW"]
CARB_IT, CARB_DE = ["Benzina", "Diesel", "GPL", "Metano", "Ibrida", "Elettrica"], ["Benzin", "Diesel", "Autogas (LPG)", "Erdgas (CNG)", "Hybrid", "Elektro"]
MESI_IT = ["Gennaio", "Febbraio", "Marzo", "Aprile", "Maggio", "Giugno", "Luglio", "Agosto", "Settembre", "Ottobre", "Novembre", "Dicembre"]
COMUNI = ["Milano", "Monza", "Monterosso", "Bergamo", "Brescia"]
MODULI = {
    "subito": {"lang": "it", "pubblica": "Pubblica annuncio", "campi": [
        {"chiave": "categoria", "etichetta": "Categoria", "tipo": "select", "opzioni": ["Auto", "Moto e scooter"]},
        {"chiave": "titolo", "etichetta": "Titolo", "tipo": "testo"},
        {"chiave": "marca", "etichetta": "Marca", "tipo": "select", "opzioni": MARCHE},
        {"chiave": "modello", "etichetta": "Modello", "tipo": "select", "opzioni": "modelli", "dopo": "marca"},
        {"chiave": "anno", "etichetta": "Anno di immatricolazione", "tipo": "select", "opzioni": "anni"},
        {"chiave": "mese", "etichetta": "Mese di immatricolazione", "tipo": "select", "opzioni": MESI_IT},
        # senza etichetta: il compilatore non lo trova, il commerciante lo insegna con "Impara"
        {"chiave": "km", "senza_etichetta": True, "placeholder": "es. 50000", "tipo": "testo", "numero": True},
        {"chiave": "carburante", "etichetta": "Carburante", "tipo": "combo", "opzioni": CARB_IT},
        {"chiave": "cambio", "etichetta": "Cambio", "tipo": "radio", "opzioni": ["Manuale", "Automatico"]},
        {"chiave": "descrizione", "etichetta": "Descrizione", "tipo": "textarea"},
        {"chiave": "prezzo", "etichetta": "Prezzo (€)", "tipo": "testo", "numero": True},
        {"chiave": "comune", "etichetta": "Comune", "tipo": "combo", "opzioni": COMUNI},
        {"chiave": "foto", "etichetta": "Aggiungi foto", "tipo": "file"}]},
    "autoscout24": {"lang": "it", "pubblica": "Pubblica l'annuncio", "campi": [
        {"chiave": "marca", "etichetta": "Marca", "tipo": "combo", "opzioni": MARCHE, "come": "aria"},
        {"chiave": "modello", "etichetta": "Modello", "tipo": "combo", "opzioni": "modelli", "dopo": "marca", "come": "aria"},
        {"chiave": "mese", "etichetta": "Mese", "tipo": "select", "opzioni": [f"{i:02d}" for i in range(1, 13)]},
        {"chiave": "anno", "etichetta": "Anno", "tipo": "select", "opzioni": "anni"},
        {"chiave": "km", "etichetta": "Chilometraggio (km)", "tipo": "testo", "come": "placeholder", "numero": True},
        {"chiave": "carburante", "etichetta": "Carburante", "tipo": "select", "opzioni": CARB_IT},
        {"chiave": "cambio", "etichetta": "Tipo di cambio", "tipo": "select", "opzioni": ["Manuale", "Automatico", "Semiautomatico"]},
        {"chiave": "potenza", "etichetta": "Potenza (kW)", "tipo": "testo", "numero": True},
        {"chiave": "prezzo", "etichetta": "Prezzo (€)", "tipo": "testo", "come": "placeholder", "numero": True},
        {"chiave": "descrizione", "etichetta": "Descrizione del veicolo", "tipo": "textarea", "come": "aria"},
        {"chiave": "foto", "etichetta": "Carica foto", "tipo": "file"}]},
    "facebook": {"lang": "it", "pubblica": "Pubblica", "bozza": "Avanti", "campi": [
        {"chiave": "foto", "etichetta": "Aggiungi foto", "tipo": "file"},
        {"chiave": "luogo", "etichetta": "Luogo", "tipo": "combo", "opzioni": COMUNI, "come": "vicino"},
        {"chiave": "anno", "etichetta": "Anno", "tipo": "combo", "opzioni": "anni", "come": "vicino"},
        {"chiave": "marca", "etichetta": "Marca", "tipo": "testo", "come": "vicino"},
        {"chiave": "modello", "etichetta": "Modello", "tipo": "testo", "come": "vicino"},
        {"chiave": "km", "etichetta": "Chilometraggio", "tipo": "testo", "come": "vicino", "numero": True},
        {"chiave": "prezzo", "etichetta": "Prezzo", "tipo": "testo", "come": "vicino", "numero": True},
        {"chiave": "carburante", "etichetta": "Tipo di carburante", "tipo": "combo", "opzioni": CARB_IT, "come": "vicino"},
        {"chiave": "descrizione", "etichetta": "Descrizione", "tipo": "textarea", "come": "vicino"}]},
    "automobile": {"lang": "it", "pubblica": "Pubblica annuncio", "campi": [
        {"chiave": "marca", "etichetta": "Marca", "tipo": "select", "opzioni": MARCHE},
        {"chiave": "modello", "etichetta": "Modello", "tipo": "select", "opzioni": "modelli", "dopo": "marca"},
        {"chiave": "anno", "etichetta": "Anno", "tipo": "select", "opzioni": "anni"},
        {"chiave": "km", "etichetta": "Km", "tipo": "testo", "numero": True},
        {"chiave": "carburante", "etichetta": "Alimentazione", "tipo": "select", "opzioni": CARB_IT},
        {"chiave": "cambio", "etichetta": "Cambio", "tipo": "select", "opzioni": ["Manuale", "Automatico"]},
        {"chiave": "prezzo", "etichetta": "Prezzo", "tipo": "testo", "numero": True},
        {"chiave": "descrizione", "etichetta": "Descrizione", "tipo": "textarea"},
        {"chiave": "foto", "etichetta": "Foto", "tipo": "file"}]},
    "autosupermarket": {"lang": "it", "pubblica": "Inserisci annuncio", "campi": [
        {"chiave": "marca", "etichetta": "Marca *", "tipo": "select", "opzioni": MARCHE},
        {"chiave": "modello", "etichetta": "Modello *", "tipo": "select", "opzioni": "modelli", "dopo": "marca"},
        {"chiave": "anno", "etichetta": "Immatricolazione *", "tipo": "select", "opzioni": "anni"},
        {"chiave": "km", "etichetta": "Chilometri percorsi", "tipo": "testo", "numero": True},
        {"chiave": "carburante", "etichetta": "Carburante", "tipo": "radio", "opzioni": CARB_IT},
        {"chiave": "cambio", "etichetta": "Cambio", "tipo": "radio", "opzioni": ["Manuale", "Automatico"]},
        {"chiave": "prezzo", "etichetta": "Prezzo (€) *", "tipo": "testo", "numero": True},
        {"chiave": "descrizione", "etichetta": "Note", "tipo": "textarea"},
        {"chiave": "foto", "etichetta": "Carica foto", "tipo": "file"}]},
    "mobilede": {"lang": "de", "pubblica": "Inserat veröffentlichen", "bozza": "Entwurf speichern", "campi": [
        {"chiave": "marca", "etichetta": "Marke", "tipo": "select", "opzioni": MARCHE},
        {"chiave": "modello", "etichetta": "Modell", "tipo": "select", "opzioni": "modelli", "dopo": "marca"},
        {"chiave": "mese", "etichetta": "Monat", "tipo": "select", "opzioni": ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]},
        {"chiave": "anno", "etichetta": "Jahr", "tipo": "select", "opzioni": "anni"},
        {"chiave": "km", "etichetta": "Kilometerstand", "tipo": "testo", "numero": True},
        {"chiave": "carburante", "etichetta": "Kraftstoffart", "tipo": "select", "opzioni": CARB_DE},
        {"chiave": "cambio", "etichetta": "Getriebe", "tipo": "select", "opzioni": ["Schaltgetriebe", "Automatik"]},
        {"chiave": "potenza", "etichetta": "Leistung (kW)", "tipo": "testo", "numero": True},
        {"chiave": "prezzo", "etichetta": "Preis (€)", "tipo": "testo", "numero": True},
        {"chiave": "descrizione", "etichetta": "Fahrzeugbeschreibung", "tipo": "textarea"},
        {"chiave": "foto", "etichetta": "Bilder", "tipo": "file"}]},
}
CONFERMA = {"subito": "Il tuo annuncio è stato inserito ed è in fase di revisione.", "autoscout24": "Il tuo annuncio è online!",
            "facebook": "", "automobile": "Il tuo annuncio è stato pubblicato.", "autosupermarket": "Il tuo annuncio è stato pubblicato.",
            "mobilede": "Ihr Inserat ist jetzt online."}
ELIMINA = {"mobilede": ("Inserat löschen", "Verkauft", "Löschen", "Inserat wurde gelöscht"),
           "facebook": ("Segna come venduto", "Venduto su Facebook", "Conferma", "Annuncio eliminato")}
ANNUNCI: dict = {}          # id -> {"portale", "stato", "dati"}
_ID = [1000]

STILE = """<style>body{font:15px/1.4 system-ui,sans-serif;margin:0;background:#f4f4f6;color:#222}
header{display:flex;justify-content:space-between;padding:12px 20px;background:#333;color:#fff}header a{color:#fff;margin-left:14px}
main{max-width:640px;margin:20px auto;background:#fff;padding:20px 24px;border-radius:10px}
.riga{margin:12px 0;display:flex;flex-direction:column;gap:4px}label,.lab{font-weight:600}.r{font-weight:400}
input,select,textarea{font:inherit;padding:8px;border:1px solid #bbb;border-radius:6px}textarea{min-height:90px}
.combo{position:relative}[role=listbox]{position:absolute;z-index:5;left:0;right:0;background:#fff;border:1px solid #999;list-style:none;margin:2px 0;padding:0}
[role=option]{padding:6px 10px;cursor:pointer}[role=option]:hover{background:#eef}
.drop{display:block;border:2px dashed #999;padding:18px;text-align:center;border-radius:10px;cursor:pointer}
.fine{display:flex;gap:10px;justify-content:flex-end;margin-top:18px}button{font:inherit;padding:10px 16px;border-radius:8px;border:0;background:#0a58ca;color:#fff}
button.sec{background:#ddd;color:#222}dialog{border:0;border-radius:12px;padding:20px}</style>"""


def _testa(portale: str, titolo: str, lang: str = "it") -> str:
    esci = "Abmelden" if lang == "de" else "Esci"
    miei = "Meine Inserate" if lang == "de" else "I miei annunci"
    return (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><title>{titolo} · {portale} (finto)</title>{STILE}</head>'
            f'<body><header><b>{portale.upper()} · pagina finta di prova</b><nav><a href="#">{miei}</a><a href="#">{esci}</a></nav></header>')


def modulo(request: Request):
    p = request.path_params["portale"]
    m = MODULI[p]
    return HTMLResponse(_testa(p, "Inserisci annuncio", m["lang"]) +
                        f'<main><h1>{"Fahrzeug inserieren" if m["lang"] == "de" else "Inserisci il tuo annuncio"}</h1>'
                        f'<form id="modulo"></form></main><script>window.__MODULO = {json.dumps(m)};</script>'
                        f'<script src="/finto/portale_finto.js"></script></body></html>')


def modulo_fb(request: Request):
    request.path_params["portale"] = "facebook"
    return modulo(request)


async def pubblica(request: Request):
    p = request.path_params.get("portale", "facebook")
    _ID[0] += 1
    n = _ID[0]
    ANNUNCI[n] = {"portale": p, "stato": "online", "dati": await request.json()}
    conferma = (f"/finto/facebook/marketplace/item/{n}" if p == "facebook" else
                f"/finto/subito/annuncio-inserito?id={n}" if p == "subito" else f"/finto/{p}/fatto?id={n}")
    return JSONResponse({"id": n, "conferma": conferma})


def fatto(request: Request):
    p = request.path_params.get("portale", "subito")
    n = int(request.query_params["id"])
    lang = MODULI[p]["lang"]
    return HTMLResponse(_testa(p, "Fatto", lang) + f'<main><h1>{CONFERMA[p]}</h1>'
                        f'<p><a href="/finto/{p}/annuncio/{n}.htm">{"Inserat ansehen" if lang == "de" else "Vedi il tuo annuncio"}</a></p></main></body></html>')


def annuncio(request: Request):
    """Pagina "il mio annuncio": Elimina, motivo, conferma (in un dialogo)."""
    p = request.path_params.get("portale", "facebook")
    n = int(request.path_params["n"])
    a = ANNUNCI.get(n)
    lang = MODULI[p]["lang"]
    comando, motivo, conferma, fatto_t = ELIMINA.get(p, ("Elimina annuncio", "Venduto", "Conferma", "Annuncio eliminato"))
    if not a or a["stato"] != "online":
        via = "Dieses Inserat ist nicht mehr verfügbar" if lang == "de" else "Questo annuncio non è più disponibile"
        return HTMLResponse(_testa(p, "Annuncio", lang) + f"<main><h1>{via}</h1></main></body></html>", status_code=410)
    d = a["dati"]
    pagina = _testa(p, "Il mio annuncio", lang) + f"""<main><h1>{d.get('titolo') or d.get('marca', '')} {d.get('modello', '')}</h1>
      <p>{d.get('prezzo', '')} € · {d.get('km', '')} km</p>
      <button id="via">{comando}</button><button class="sec">{"Bearbeiten" if lang == "de" else "Modifica"}</button>
      <dialog id="dlg" aria-modal="true"><p>{"Warum löschen Sie das Inserat?" if lang == "de" else "Perché lo togli?"}</p>
        <label class="r"><input type="radio" name="m" value="venduto"> {motivo}</label><br>
        <label class="r"><input type="radio" name="m" value="altro"> {"Anderer Grund" if lang == "de" else "Altro motivo"}</label>
        <p><button class="sec" id="no">{"Abbrechen" if lang == "de" else "Annulla"}</button> <button id="si">{conferma}</button></p></dialog>
      <p id="esito"></p></main>
      <script>
        document.getElementById("via").onclick = () => document.getElementById("dlg").showModal();
        document.getElementById("no").onclick = () => document.getElementById("dlg").close();
        document.getElementById("si").onclick = async () => {{
          const m = document.querySelector("input[name=m]:checked");
          if (!m) {{ alert("Scegli un motivo"); return; }}
          await fetch("/finto/{p}/elimina/{n}?motivo=" + m.value, {{method: "POST"}});
          document.getElementById("dlg").close();
          document.querySelector("main").innerHTML = "<h1>{fatto_t}</h1>";
        }};
      </script></body></html>"""
    return HTMLResponse(pagina)


def annuncio_fb(request: Request):
    request.path_params["portale"] = "facebook"
    return annuncio(request)


def elimina(request: Request):
    n = int(request.path_params["n"])
    if n in ANNUNCI:
        ANNUNCI[n]["stato"] = "eliminato"
        ANNUNCI[n]["motivo"] = request.query_params.get("motivo")
    return JSONResponse({"ok": True})


def stato(request: Request):
    return JSONResponse({str(k): v for k, v in ANNUNCI.items()})


def js(request: Request):
    return Response(open(os.path.join(QUI, "portale_finto.js"), "rb").read(), media_type="application/javascript")


from starlette.middleware import Middleware  # noqa: E402
from starlette.middleware.cors import CORSMiddleware  # noqa: E402

app_portali = Starlette(middleware=[Middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])], routes=[
    Route("/finto/portale_finto.js", js),
    Route("/finto/stato", stato),
    Route("/finto/facebook/marketplace/create/vehicle", modulo_fb),
    Route("/finto/facebook/marketplace/item/{n:int}", annuncio_fb),
    Route("/finto/{portale}/inserisci", modulo),
    Route("/finto/{portale}/pubblica", pubblica, methods=["POST"]),
    Route("/finto/facebook/marketplace/create/pubblica", pubblica, methods=["POST"]),
    Route("/finto/subito/annuncio-inserito", fatto),
    Route("/finto/{portale}/fatto", fatto),
    Route("/finto/{portale}/annuncio/{n:int}.htm", annuncio),
    Route("/finto/{portale}/elimina/{n:int}", elimina, methods=["POST"]),
])


# ------------------------------------------------------------------ "Skovo": il gestionale vero su un Postgres temporaneo
def app_skovo():
    from dealfinder.web import app as A
    from dealfinder.web import gestionale as G
    from dealfinder.web import gestionale_canali as GC
    from tests import pg_vero
    db = pg_vero.nuovo_db("estensione_prova")
    if db is None:
        raise SystemExit("Postgres non disponibile per le prove")
    db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT)")
    db.execute("INSERT INTO dealers (name, email) VALUES ('Rossi', 'rossi@example.it'), ('Bianchi', 'b@example.it')")
    pg_vero.migra_studio(db)                          # gestionale 066-073 + Studio/estensione 074-08x (tutte, idempotenti)
    A.connect = lambda: db
    A.current_user = lambda r, admin=False: {"id": 1, "role": "commerciante"}
    GC.scrivi_estero = lambda r: {lg: GC.testo_modello_estero(r, lg) for lg in GC.LINGUE_ESTERE}   # niente AI nelle prove
    for p in GC.DOMINI_PORTALI:                       # i link degli annunci finti stanno su 127.0.0.1
        GC.DOMINI_PORTALI[p] = GC.DOMINI_PORTALI[p] + ("127.0.0.1",)
    def anticipa(request):            # solo prove: i 10 minuti per "Non era venduta" sono passati
        db.execute("UPDATE gestionale_auto SET togli_ovunque_dal = now() - interval '11 minutes' WHERE togli_ovunque_dal IS NOT NULL")
        return JSONResponse({"ok": True})
    app = Starlette(routes=list(G.ROTTE) + list(GC.ROTTE) + [Route("/prova/anticipa", anticipa, methods=["POST"]),
                                                              Mount("/static/scovo", StaticFiles(directory=str(A.SITE)))],
                    exception_handlers={A.HTTPError: A.http_error})
    c = TestClient(app)
    c.put("/api/gestionale/salone", json={"nome": "Rossi Auto", "comune": "Monza", "provincia": "MB", "cap": "20900",
                                         "codice_negozio": "rossi-monza"})        # Google: codice negozio obbligatorio
    from PIL import Image, ImageDraw

    def foto(i, colore):
        im = Image.new("RGB", (1280, 960), colore)
        d = ImageDraw.Draw(im)
        d.rectangle((300, 420, 980, 700), fill=(40, 40, 40))
        d.text((40, 40), f"Foto di prova {i}", fill=(255, 255, 255))
        out = io.BytesIO()
        im.save(out, "JPEG", quality=85)
        return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()
    auto = [
        {"marca": "Volkswagen", "modello": "Golf", "versione": "1.6 TDI 115 CV Business", "anno": 2019, "mese": 3, "km": 80000,
         "carburante": "diesel", "cambio": "manuale", "potenza_kw": 85, "prezzo": 14900, "colore": "Grigio", "carrozzeria": "berlina",
         "porte": 5, "posti": 5, "targa": "FZ123AB", "telaio": "WVWZZZAUZKW123456", "dotazioni": ["Clima automatico", "Cruise control", "Sensori di parcheggio"],
         "descrizione": "Unico proprietario, tagliandi in sede. Targa FZ123AB."},
        {"marca": "Fiat", "modello": "Panda", "versione": "1.2 Easy", "anno": 2018, "km": 61000, "carburante": "benzina",
         "cambio": "manuale", "potenza_kw": 51, "prezzo": 7900, "colore": "Bianco"},
    ]
    for i, a in enumerate(auto):
        aid = c.post("/api/gestionale/auto", json=a).json()["auto"]["id"]
        for j in range(4 if i == 0 else 2):
            c.post(f"/api/gestionale/auto/{aid}/foto", json={"foto": foto(j + 1, [(160, 40, 40), (40, 90, 160), (60, 130, 70), (150, 120, 40)][j])})
    return app


def main():
    import uvicorn
    os.chdir(RADICE)
    skovo = app_skovo()
    for app, host, porta in ((skovo, "localhost", PORTA_SKOVO), (app_portali, "127.0.0.1", PORTA_PORTALI)):
        cfg = uvicorn.Config(app, host=host, port=porta, log_level="warning")
        threading.Thread(target=uvicorn.Server(cfg).run, daemon=True).start()
    import urllib.request
    for _ in range(60):
        try:
            urllib.request.urlopen(f"http://localhost:{PORTA_SKOVO}/gestionale", timeout=2)
            urllib.request.urlopen(f"http://127.0.0.1:{PORTA_PORTALI}/finto/stato", timeout=2)
            break
        except Exception:
            time.sleep(0.5)
    print("PRONTO", flush=True)
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
