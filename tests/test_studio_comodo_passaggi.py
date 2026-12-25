"""Skovo Studio, comodità "passaggi" (12/12): le cose di tutti i giorni con meno tocchi.

- la rotta /api/studio/passaggi/prepara prepara SOLO cambia_prezzo e vendi_auto, con gli stessi controlli dell'assistente,
  e non cambia niente finché non arriva il sì (/api/studio/azioni/{id}/conferma): UNA conferma, come a voce;
- la pagina: modulo registrato, tasti rapidi, ricerca unica, piano prezzi senza il passo "Applica";
- nel browser (Postgres vero + Playwright, se ci sono): i compiti quotidiani con i tocchi contati.
Con Postgres vero (tests/pg_vero): se non c'è, i test con il database non fanno nulla."""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

from starlette.applications import Starlette
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles
from starlette.testclient import TestClient

from dealfinder.web import app as A
from dealfinder.web import studio_api as SA
from dealfinder.web import studio_moduli as M
from dealfinder.web import studio_passaggi as P

RADICE = Path(__file__).resolve().parent.parent
STATICO = RADICE / "dealfinder" / "web" / "static" / "scovo"
_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_comodo_passaggi")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)
        _PG["db"] = db
    return _PG["db"]


class _Con:
    """A.connect e A.richiede puntati sul database di prova (dealer 1), rimessi a posto all'uscita."""
    def __init__(self, db, chi=1):
        self.db, self.chi = db, chi

    def __enter__(self):
        self.prima = (A.connect, A.richiede)
        A.connect = lambda: self.db
        A.richiede = lambda request, permesso: {"id": self.chi, "role": "commerciante"}
        return Starlette(routes=list(SA.ROTTE) + [Mount("/static", StaticFiles(directory=str(A.STATIC)), name="static")],
                         exception_handlers={A.HTTPError: A.http_error})

    def __exit__(self, *a):
        A.connect, A.richiede = self.prima


def _auto(db, marca, modello, prezzo, targa, giorni=40, dealer=1):
    return db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, anno, km, prezzo, comprata_a, targa, in_stock_dal) "
                      "VALUES (%s, %s, %s, 2019, 60000, %s, %s, %s, CURRENT_DATE - %s) RETURNING id",
                      (dealer, marca, modello, prezzo, int(prezzo * 0.8), targa, giorni)).fetchone()["id"]


# ------------------------------------------------------------------ senza database
def test_modulo_registrato_e_file():
    assert "passaggi" in M.MODULI
    assert P.JS == "studio_passaggi.js" and (STATICO / P.JS).exists()
    # ondata4-comodita-finale: in più la ricerca unica dei moduli nuovi (solo lettura)
    assert {getattr(r, "path", "") for r in P.ROTTE} == {"/api/studio/passaggi/prepara", "/api/studio/passaggi/cerca"}
    assert set(P.DAL_TASTO) == {"cambia_prezzo", "vendi_auto"}        # le altre azioni hanno già il loro tasto con il sì
    paths = {getattr(r, "path", None) for r in SA.ROTTE}
    assert "/api/studio/passaggi/prepara" in paths


def test_pagina_ritocchi_mirati():
    js = (STATICO / "studio.js").read_text()
    assert "Object.assign(window.Studio, {finestraAccetta, apriLavoro})" in js
    assert 'data-pg-auto="${esc(a.id)}"' in js and 'data-pg-targa=' in js
    pz = (STATICO / "studio_prezzi.js").read_text()
    assert '"/api/studio/prezzi/prepara"' in pz and "senza il passo \"Applica\"" in pz
    css = (STATICO / "studio.css").read_text()
    assert "/* comodo-passaggi" in css
    pg = (STATICO / "studio_passaggi.js").read_text()
    # il sì resta: Prezzo/Venduta passano da prepara + conferma, la fattura dalla riga chiede "Sì, emetti"
    assert "/api/studio/passaggi/prepara" in pg and "/conferma`" in pg and "Sì, emetti" in pg
    assert "Sì, cambia il prezzo" in pg and "Sì, segna venduta" in pg
    # mai invii da soli: solo link wa.me preparati dal server, aperti dal tocco dell'utente
    assert "window.open" not in pg and "location.href =" not in pg
    if shutil.which("node"):
        r = subprocess.run(["node", "--check", str(STATICO / "studio_passaggi.js")], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr


# ------------------------------------------------------------------ rotta prepara (Postgres vero)
def test_prepara_dal_tasto_una_conferma():
    db = _db()
    if db is None:
        return
    for t in ("studio_azioni", "gestionale_auto"):
        db.execute(f"DELETE FROM {t}")
    golf = _auto(db, "Volkswagen", "Golf", 16500, "FX456DE")
    clio = _auto(db, "Renault", "Clio", 12900, "GD987MN")
    altro = _auto(db, "Fiat", "Tipo", 9000, "ZZ999ZZ", dealer=2)
    with _Con(db) as app:
        c = TestClient(app)
        # solo le due azioni dello stock
        for s in ("fattura_lavoro", "invia_ordine", "applica_piano", "", None):
            r = c.post("/api/studio/passaggi/prepara", json={"strumento": s, "id": golf, "prezzo": 15000})
            assert r.status_code == 400, (s, r.text)
        # prepara: non cambia niente, resta in attesa del sì
        r = c.post("/api/studio/passaggi/prepara", json={"strumento": "cambia_prezzo", "id": golf, "prezzo": 15900})
        assert r.status_code == 200, r.text
        o = r.json()
        assert o["ok"] and "16.500" in o["riassunto"] and "15.900" in o["riassunto"]
        assert db.execute("SELECT prezzo FROM gestionale_auto WHERE id=%s", (golf,)).fetchone()["prezzo"] == 16500
        assert db.execute("SELECT stato FROM studio_azioni WHERE id=%s", (o["azione_id"],)).fetchone()["stato"] == "attesa"
        # il sì (uno) la fa; un secondo sì non la rifà
        r = c.post(f"/api/studio/azioni/{o['azione_id']}/conferma")
        assert r.json()["ok"], r.text
        assert db.execute("SELECT prezzo FROM gestionale_auto WHERE id=%s", (golf,)).fetchone()["prezzo"] == 15900
        # 21/12 (analisi delle fondamenta): dal 14/12 (commit 1b8de9d) lo stesso «Sì» toccato due volte non risponde più
        # «niente da confermare»: risponde ok con gia_decisa e NON rifà l'azione (studio_api.decidi)
        r2 = c.post(f"/api/studio/azioni/{o['azione_id']}/conferma").json()
        assert r2.get("gia_decisa") is True and r2["risposta"] == "" and "esito" not in r2, r2
        assert db.execute("SELECT prezzo FROM gestionale_auto WHERE id=%s", (golf,)).fetchone()["prezzo"] == 15900
        # stessi controlli dell'assistente: stesso prezzo, prezzo assurdo, auto di un altro salone
        assert c.post("/api/studio/passaggi/prepara", json={"strumento": "cambia_prezzo", "id": golf, "prezzo": 15900}).status_code == 400
        assert c.post("/api/studio/passaggi/prepara", json={"strumento": "cambia_prezzo", "id": golf, "prezzo": 5}).status_code == 400
        assert c.post("/api/studio/passaggi/prepara", json={"strumento": "cambia_prezzo", "id": golf}).status_code == 400
        assert c.post("/api/studio/passaggi/prepara", json={"strumento": "cambia_prezzo", "id": altro, "prezzo": 8000}).status_code == 400
        assert c.post("/api/studio/passaggi/prepara", json={"strumento": "cambia_prezzo", "id": "abc", "prezzo": 8000}).status_code == 400
        # venduta: "No" non tocca niente; il sì la vende una volta sola
        o = c.post("/api/studio/passaggi/prepara", json={"strumento": "vendi_auto", "id": clio, "prezzo_vendita": 12500}).json()
        assert "Clio" in o["riassunto"] and "portali" in o["riassunto"]
        assert c.post(f"/api/studio/azioni/{o['azione_id']}/annulla").json()["ok"]
        assert db.execute("SELECT stato FROM gestionale_auto WHERE id=%s", (clio,)).fetchone()["stato"] == "in_vendita"
        o = c.post("/api/studio/passaggi/prepara", json={"strumento": "vendi_auto", "id": clio, "prezzo_vendita": 12500}).json()
        assert c.post(f"/api/studio/azioni/{o['azione_id']}/conferma").json()["ok"]
        assert db.execute("SELECT stato FROM gestionale_auto WHERE id=%s", (clio,)).fetchone()["stato"] == "venduta"
        assert c.post("/api/studio/passaggi/prepara", json={"strumento": "vendi_auto", "id": clio, "prezzo_vendita": 12500}).status_code == 400


# ------------------------------------------------------------------ nel browser (Postgres vero + Playwright)
def _porta() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _playwright() -> bool:
    if not shutil.which("node"):
        return False
    r = subprocess.run(["node", "-e", "require('playwright')"], cwd=RADICE, capture_output=True, timeout=60)
    return r.returncode == 0


def test_browser_compiti_quotidiani(tmp_path):
    """I compiti di tutti i giorni nella pagina vera: tocchi contati e controllati (tests/studio_passaggi_sim.js)."""
    db = _db()
    if db is None or not _playwright():
        return
    import uvicorn
    from tests import studio_passaggi_dati
    with _Con(db) as app:
        studio_passaggi_dati.semina(db, TestClient(app))
        porta = _porta()
        srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=porta, log_level="warning"))
        th = threading.Thread(target=srv.run, daemon=True)
        th.start()
        try:
            for _ in range(100):
                if srv.started:
                    break
                time.sleep(0.1)
            out = tmp_path / "r.json"
            r = subprocess.run(["node", str(RADICE / "tests" / "studio_passaggi_sim.js"), str(porta), str(out)], cwd=RADICE,
                               capture_output=True, text=True, timeout=600)
            if "Executable doesn't exist" in r.stderr:
                return
            assert out.exists(), r.stderr[-2000:]
            d = json.loads(out.read_text())
        finally:
            srv.should_exit = True
            th.join(timeout=10)
    print("\n".join(f"{x['nome']}: {x['tocchi']} tocchi, {x['campi']} campi" for x in d["compiti"]))
    assert not d["errori"], d["errori"]
    tocchi = {x["nome"]: x for x in d["compiti"]}
    guasti = {nome: x["errore"] for nome, x in tocchi.items() if x.get("errore")}
    assert not guasti, guasti
    for nome, x in tocchi.items():
        assert not x.get("errore"), (nome, x)
        assert x["tocchi"] <= x["massimo"], (nome, x)
