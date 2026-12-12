"""Skovo Studio, "Valuta permuta" (12/12, modulo studio_permuta).

- voce -> targa, km, anno, difetti e pregi (regole fisse, senza AI); foto -> targa, km, danni (AI finta);
- calcolo con numeri verificati a mano: rivendita - sconto in vendita - ripristino - costi fissi - margine - rischio -
  IVA sul margine, sempre ben sotto il mercato (tetto sconto_minimo_pct), offerta di partenza ancora più bassa;
- con Postgres vero (tests/pg_vero): scheda, foto, note, visura finta, aggiorna ("parabrezza crepato"), storico, CRM,
  isolamento tra saloni, ritiro nello stock con UN sì (auto in bozza con costo = prezzo di ritiro, lavori in officina);
- Playwright (se c'è): il flusso dal telefono con foto e voce finte, screenshot in scratchpad/comodo/permuta_*.png.
"""
from __future__ import annotations

import io
import json
import os
import random
import shutil
import socket
import subprocess
import threading
import time
import types
from datetime import date
from pathlib import Path

from starlette.applications import Starlette
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles
from starlette.testclient import TestClient

from dealfinder.integrazioni import visura_targa as VT
from dealfinder.web import app as A
from dealfinder.web import gestionale_inserimento as GIN
from dealfinder.web import studio_api as SA
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_moduli as M
from dealfinder.web import studio_permuta as P

RADICE = Path(__file__).resolve().parent.parent
STATICO = RADICE / "dealfinder" / "web" / "static" / "scovo"
OGGI = date(2026, 12, 12)
_PG: dict = {}


# ================================================================== 1. voce (regole fisse)
def test_voce_targa_km_difetti_pregi():
    r = P.leggi_voce("questa è la targa AB 123 CD, ha 140.000 km, graffio sulla portiera destra, frizione che slitta, "
                     "tagliandi fatti, un solo proprietario")
    assert r["targa"] == "AB123CD" and r["km"] == 140000
    assert [(d["voce"], d["costo"]) for d in r["difetti"]] == [("graffio", 150), ("frizione", 900)]
    assert set(r["pregi"]) == {"Un solo proprietario", "Tagliandi documentati"}
    r = P.leggi_voce("a b 1 2 3 c d, 95 mila km, del 2016 diesel, due gomme da cambiare e il parabrezza crepato. "
                     "la distribuzione è già fatta")
    assert r["targa"] == "AB123CD" and r["km"] == 95000 and r["anno"] == 2016 and r["carburante"] == "diesel"
    assert [d["voce"] for d in r["difetti"]] == ["pneumatici_2", "parabrezza"]          # distribuzione fatta = pregio
    assert "Distribuzione già fatta" in r["pregi"]
    r = P.leggi_voce("frizione nuova, gomme nuove, cambio automatico")
    assert r["difetti"] == [] and r["cambio"] == "automatico"
    assert P.leggi_voce("")["difetti"] == []


# ================================================================== 2. calcolo verificato a mano
def _c(v, R, conf, giorni, danni=(), pregi=(), reg=None):
    return P.calcola(v, {"mercato": R, "confronti": conf, "fonte": "commercianti"}, {"giorni_vendita": giorni} if giorni else None,
                     list(danni), list(pregi), reg, oggi=OGGI)


def test_calcolo_a_mano_golf():
    """R 12.000, diesel 2016, 140.000 km, graffio 150 + frizione 900, tagliandi e un proprietario, 14 confronti, 40 giorni.
    sconto in vendita 3% = 360; fissi 180 + 300 + garanzia 180 (1,5%) + 150 = 810; margine max(1.000, 10%) = 1.200;
    rischio km 3 + età 10 anni 4 - tagliandi 1 - proprietario 1 = 5% = 600; X = 1.050 + 810 + 1.200 + 600 = 3.660;
    IVA = 3.660 x 0,22 = 805; P = 12.000 - 360 - 3.660 - 805 = 7.175 -> 7.100; offerta 7.100 x 0,88 = 6.248 -> 6.200."""
    d = [P.voce_danno("graffio"), P.voce_danno("frizione")]
    c = _c({"anno": 2016, "km": 140000, "carburante": "diesel"}, 12000, 14, 40, d, ["Tagliandi documentati", "Un solo proprietario"])
    assert (c["sconto_vendita"], c["ripristino"], sum(c["fissi"].values()), c["margine"]) == (360, 1050, 810, 1200)
    assert (c["rischio_pct"], c["rischio"], c["iva"], c["teorico"]) == (5.0, 600, 805, 7175)
    assert (c["prezzo_max"], c["offerta"]) == (7100, 6200)
    # margine atteso = 12.000 - 360 - 7.100 - 1.050 - 810 - IVA vera (4.540 x 22/122 = 819) = 1.861
    assert c["margine_atteso"] == 1861 and c["giorni_previsti"] == 50 and c["sotto_mercato_pct"] == 41
    assert sum(v["euro"] for v in c["voci"]) == c["prezzo_max"]                          # il conto torna voce per voce
    f = P.frase(c)
    assert f.startswith("Ritirala al massimo a 7.100 €, parti offrendo 6.200 €") and "la frizione da fare (900 €)" in f


def test_calcolo_a_mano_diesel_vecchio_e_mercato_lento():
    """R 5.000, diesel 2012, 230.000 km, 5 confronti, 95 giorni: rischio 7 + 4 + 4 + 6 + 4 = 25% = 1.250;
    fissi 180 + 300 + 150 (garanzia minima) + 150 = 780; margine 1.000 (minimo); X = 3.030; IVA 667;
    P = 5.000 - 150 - 3.030 - 667 = 1.153 -> 1.100; offerta 968 -> 900."""
    c = _c({"anno": 2012, "km": 230000, "carburante": "diesel"}, 5000, 5, 95)
    assert (c["rischio_pct"], c["rischio"], c["iva"], c["prezzo_max"], c["offerta"]) == (25.0, 1250, 667, 1100, 900)


def test_sempre_ben_sotto_il_mercato():
    """Auto quasi nuova senza difetti: il conto darebbe 24.122, ma il tetto (20% sotto il mercato) lo ferma a 24.000."""
    c = _c({"anno": 2025, "km": 10000, "carburante": "benzina"}, 30000, 20, 20)
    assert c["teorico"] == 24122 and c["al_tetto"] and c["prezzo_max"] == 24000 and c["offerta"] == 21100
    rng = random.Random(7)
    for _ in range(300):
        R = rng.randint(1500, 60000)
        d = [P.voce_danno(rng.choice(list(P.RIPRISTINO))) for _ in range(rng.randint(0, 4))]
        c = _c({"anno": rng.randint(2005, 2026), "km": rng.randint(0, 300000), "carburante": rng.choice(P.CARBURANTI)},
               R, rng.randint(0, 40), rng.choice([None, 10, 40, 80, 120]), d)
        assert 0 <= c["offerta"] <= c["prezzo_max"] <= R * 0.8 and c["prezzo_max"] % 100 == 0
        assert c["non_conviene"] == (c["prezzo_max"] == 0)
    c = _c({"anno": 2008, "km": 260000, "carburante": "diesel"}, 2500, 3, 120, [P.voce_danno("cambio"), P.voce_danno("turbo")])
    assert c["prezzo_max"] == 0 and P.frase(c).startswith("Non conviene ritirarla")


def test_regole_del_salone_cambiano_il_conto():
    v = {"anno": 2019, "km": 60000, "carburante": "benzina"}
    base = _c(v, 15000, 20, 30)
    piu = _c(v, 15000, 20, 30, reg={"margine_pct": 15, "rischio_extra_pct": 3})
    assert piu["prezzo_max"] < base["prezzo_max"]
    tab = P.costi_tabella({"costi": {"frizione": 1200}})
    assert P.voce_danno("frizione", tabella=tab)["costo"] == 1200
    # danni detti e visti: la stessa portiera non si conta due volte, un pannello in più nelle foto sì
    voce = [P.voce_danno("graffio", 1, "graffio portiera", "voce")]
    foto = [P.voce_danno("graffio", 2, "portiera e parafango", "foto"), P.voce_danno("frizione", 1, "x", "foto")]
    u = P.unisci_danni(voce, foto)
    assert [(d["voce"], d["quantita"], d["da"]) for d in u] == [("graffio", 1, "voce"), ("graffio", 1, "foto"), ("frizione", 1, "foto")]


def test_domanda_e_controlli():
    assert P.domanda({}, None).startswith("Che auto è")
    assert P.domanda({"marca": "Fiat", "modello": "Panda"}, None) == "Quanti km ha e di che anno è?"
    assert P.domanda({"marca": "Fiat", "modello": "Panda", "anno": 2018}, None) == "Quanti km ha?"
    assert P.domanda({"marca": "Fiat", "modello": "Panda", "anno": 2018, "km": 5, "carburante": "gpl"}, None) is None
    ctrl = P.da_controllare({"anno": 2016, "km": 140000}, None, [], [], {"km": "voce"}, P.costi_tabella({}), oggi=OGGI)
    assert "Verifica la cinghia di distribuzione: se non è fatta, -600 €" in ctrl and any("frizione" in x for x in ctrl)


def test_normalizza_foto_ai():
    a = P.normalizza_foto_ai({"targa": {"testo": "fz 123 ab", "confidenza": 0.9, "foto": 0}, "km": {"valore": "152.000", "confidenza": 0.8},
                              "danni": [{"voce": "graffio", "dove": "portiera destra", "quantita": 1, "foto": 1, "confidenza": 0.9},
                                        {"voce": "ammaccatura", "confidenza": 0.2},
                                        {"voce": "boh", "dove": "antenna", "costo": 99999}],
                              "foto": [{"n": 0, "tipo": "anteriore"}, {"n": 1, "tipo": "laterale_dx"}]}, 2, P.costi_tabella({}))
    assert a["targa"]["testo"] == "FZ123AB" and a["km"]["v"] == 152000 and a["foto"][1]["tipo"] == "laterale_dx"
    assert [(d["voce"], d["costo"]) for d in a["danni"]] == [("graffio", 150), ("altro", P.ALTRO_MAX)]


def test_modulo_registrato_e_js():
    M.ricarica()
    assert "permuta" in M.MODULI and P in M.moduli()
    nomi = {t[0] for t in C.tutti_strumenti()}
    assert {"valuta_permuta", "aggiorna_permuta", "permute", "ritira_permuta", "frase_permuta_cliente"} <= nomi
    assert "ritira_permuta" in C.conferme() and "valuta_permuta" not in C.conferme()
    assert C.sezione("valuta_permuta") == "permuta" and "studio_permuta.js" in M.script()
    for t in C.tools():
        for k, v in t["input_schema"].get("properties", {}).items():
            assert isinstance(v.get("type"), str), (t["name"], k)
    assert "/api/studio/permuta/{id:int}/foto" in {getattr(r, "path", None) for r in SA.ROTTE}
    js = (STATICO / "studio_permuta.js").read_text()
    assert 'registraTab("permuta"' in js and "innerHTML =" in js and "esc(o.frase)" in js and "window.open" not in js
    # unione 12/12: niente evento a parte ("studio:risposta"): la scheda si apre dal canale schermo unico
    # (_schermo {"permuta": id} -> studio.js mostraSchermo -> window.StudioSchermi.permuta)
    assert "studio:risposta" not in (STATICO / "studio.js").read_text() and "StudioSchermi" in (STATICO / "studio.js").read_text()
    assert "StudioSchermi.permuta" in js and "studio:risposta" not in js
    if shutil.which("node"):
        r = subprocess.run(["node", "--check", str(STATICO / "studio_permuta.js")], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr


# ================================================================== 3. con il database (AI e visura finte)
def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_comodo_permuta")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)                      # 066-073 + 074-09x (anche 091_studio_permuta)
            pg_vero.migra(db, "091_studio_permuta.sql")   # idempotente
        _PG["db"] = db
    return _PG["db"]


FOTO_AI = {"targa": {"testo": "FZ123AB", "confidenza": 0.95, "foto": 0}, "km": {"valore": 152000, "confidenza": 0.9, "foto": 2},
           "marca": "Volkswagen", "modello": "Golf", "confidenza_modello": 0.9, "carburante": "diesel", "colore": "Grigio",
           "foto": [{"n": 0, "tipo": "anteriore"}, {"n": 1, "tipo": "laterale_dx"}, {"n": 2, "tipo": "cruscotto"}],
           "danni": [{"voce": "graffio", "dove": "portiera destra", "quantita": 1, "foto": 1, "confidenza": 0.9}]}
CHIAMATE: list = []


def chiedi_finto(task, model, system, content, max_tokens=0, usage_sink=None, **kw):
    CHIAMATE.append(task)
    if task == "studio_permuta_foto":
        return types.SimpleNamespace(data=FOTO_AI)
    testo = " ".join(c.get("text", "") for c in content if isinstance(c, dict)).lower()
    d = {"difetti": [], "pregi": []}
    if "frizione" in testo:
        d["difetti"].append({"voce": "frizione", "descrizione": "frizione che slitta", "quantita": 1})
    if "portiera" in testo:
        d["difetti"].append({"voce": "graffio", "descrizione": "graffio portiera destra", "quantita": 1})
    if "parabrezza" in testo:
        d["difetti"].append({"voce": "parabrezza", "descrizione": "parabrezza crepato", "quantita": 1})
    if "sportello" in testo:          # una frase strana che le regole non capiscono: l'AI sì
        d["difetti"].append({"voce": "altro", "descrizione": "sportello serbatoio rotto", "costo": 90})
    if "tagliandi" in testo:
        d["pregi"].append("Tagliandi documentati")
    return types.SimpleNamespace(data=d)


def _finti(mercato=15000):
    P.CHIEDI, P.DISPONIBILE = chiedi_finto, (lambda: True)
    P.MERCATO = lambda conn, did, v: {"mercato": mercato, "confronti": 14, "fonte": "commercianti"} if v.get("marca") else None
    P.TEMPI = lambda v: {"giorni_vendita": 40, "giorni_veloci": 18}
    GIN.VISURA = VT.FintoProvider()


def _via_finti():
    P.CHIEDI = P.DISPONIBILE = P.MERCATO = P.TEMPI = None
    GIN.VISURA = None


def _jpeg(colore=(120, 130, 140)) -> str:
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (640, 480), colore).save(b, "JPEG")
    import base64
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()


def _pulisci(db):
    for t in ("studio_permute_storico", "studio_permute_foto", "studio_permute", "studio_permute_regole", "studio_crm_eventi",
              "studio_trattative", "studio_azioni", "studio_righe", "studio_lavori", "studio_veicoli", "studio_clienti",
              "gestionale_uso", "gestionale_visure", "gestionale_auto"):
        db.execute(f"DELETE FROM {t}")


class _Con:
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


def test_flusso_completo_foto_voce_aggiorna_ritiro():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    _finti()
    try:
        with _Con(db) as app:
            c = TestClient(app)
            # cliente con la trattativa della sua auto nuova
            cid = db.execute("INSERT INTO studio_clienti (dealer_id, nome, telefono) VALUES (1, 'Mario Rossi', '3331112222') RETURNING id").fetchone()["id"]
            tid = db.execute("INSERT INTO studio_trattative (dealer_id, cliente_id, tipo, stato) VALUES (1, %s, 'acquisto', 'in_corso') RETURNING id", (cid,)).fetchone()["id"]
            s = c.post("/api/studio/permuta", json={"cliente": "Mario Rossi"}).json()
            pid = s["id"]
            assert s["stato"] == "bozza" and s["cliente"]["nome"] == "Mario Rossi" and s["trattativa_id"] == tid
            for col in ((200, 30, 30), (30, 200, 30), (30, 30, 200)):
                s = c.post(f"/api/studio/permuta/{pid}/foto", json={"foto": _jpeg(col)}).json()
            assert len(s["foto"]) == 3 and s["foto"][0]["mini"].startswith("data:image/jpeg;base64,")
            assert c.post(f"/api/studio/permuta/{pid}/foto", json={"foto": "data:image/png;base64,AAAA"}).status_code == 400
            # parla mentre scatta
            s = c.post(f"/api/studio/permuta/{pid}/nota", json={"testo": "ha 140.000 km, graffio sulla portiera destra, "
                                                                        "frizione che slitta, tagliandi fatti"}).json()
            assert s["capito"]["capito"]["km"] == 140000 and s["calcolo"] is None
            s = c.post(f"/api/studio/permuta/{pid}/valuta", json={}).json()
            assert s["stato"] == "valutata" and s["targa"] == "FZ123AB"               # targa dalla foto
            v = s["veicolo"]
            assert (v["marca"], v["modello"], v["anno"], v["km"]) == ("Volkswagen", "Golf", 2019, 140000)  # visura + voce
            assert s["provenienza"]["anno"] == "targa" and s["provenienza"]["km"] == "voce"
            # graffio detto e visto: una volta sola; frizione dalla voce
            danni = [(d["voce"], d["quantita"]) for d in s["danni"] if not d.get("tolto")]
            assert sorted(danni) == [("frizione", 1), ("graffio", 1)]
            ca = s["calcolo"]
            atteso = P.calcola(v, {"mercato": 15000, "confronti": 14, "fonte": "commercianti"}, {"giorni_vendita": 40},
                               [d for d in s["danni"]], s["pregi"], P.REGOLE)
            assert ca["prezzo_max"] == atteso["prezzo_max"] and ca["prezzo_max"] <= 15000 * 0.8 and ca["offerta"] < ca["prezzo_max"]
            assert any("cruscotto 152.000" in x for x in s["da_controllare"])        # km detti diversi da quelli letti
            assert any("distribuzione" in x for x in s["da_controllare"])
            assert CHIAMATE.count("studio_permuta_foto") == 1
            # rifare il conto senza foto nuove non rilegge le foto (costa)
            c.post(f"/api/studio/permuta/{pid}/valuta", json={})
            assert CHIAMATE.count("studio_permuta_foto") == 1
            # "aggiorna la valutazione: ha anche il parabrezza crepato" (a voce, dall'assistente)
            prima = ca["prezzo_max"]
            o = C.esegui(db, {"id": 1}, "aggiorna_permuta", {"testo": "ha anche il parabrezza crepato"})
            assert o["permuta_id"] == pid and o["differenza"] < 0 and "Parabrezza da cambiare (450 €)" in o["danni"]
            assert o["PREZZO_MASSIMO_DI_RITIRO_riservato_al_salone"] == o["prima"] + o["differenza"]
            assert o["prima"] == prima
            # l'AI capisce anche le frasi strane (voce "altro" con un costo prudente)
            o = C.esegui(db, {"id": 1}, "aggiorna_permuta", {"testo": "e lo sportello del serbatoio non chiude"})
            assert any("sportello" in x.lower() for x in o["danni"])
            s = c.get(f"/api/studio/permuta/{pid}").json()
            assert len(s["storico"]) >= 3
            ev = db.execute("SELECT count(*) AS n FROM studio_crm_eventi WHERE cliente_id=%s AND tipo='permuta'", (cid,)).fetchone()["n"]
            assert ev >= 1
            # togliere una voce rifà il conto
            i = next(d["indice"] for d in s["danni"] if d["voce"] == "altro")
            s2 = c.post(f"/api/studio/permuta/{pid}/danno", json={"indice": i, "tolto": True}).json()
            assert s2["prezzo_max"] >= s["prezzo_max"]
            # frase per il cliente: solo l'offerta, mai il massimo
            f = c.post(f"/api/studio/permuta/{pid}/frase", json={}).json()
            assert P.eur(s2["offerta"]) in f["frase"] and P.eur(s2["prezzo_max"]) not in f["frase"]
            assert f["whatsapp"].startswith("https://wa.me/")
            # isolamento: un altro salone non vede né tocca
            with _Con(db, chi=2) as app2:
                c2 = TestClient(app2)
                assert c2.get(f"/api/studio/permuta/{pid}").status_code == 400
                assert c2.post(f"/api/studio/permuta/{pid}/nota", json={"testo": "x"}).status_code == 400
                assert c2.post(f"/api/studio/permuta/{pid}/ritira", json={"prezzo": 5000}).status_code == 400
                assert c2.get("/api/studio/permuta").json()["permute"] == []
            assert C.esegui(db, {"id": 2}, "ritira_permuta", {"permuta_id": pid, "prezzo": 5000})["errore"] == "permuta non trovata"
            # ritiro: senza prezzo chiede quanto; con il prezzo UN sì
            assert "a quanto l'hai ritirata" in c.post(f"/api/studio/permuta/{pid}/ritira", json={}).json()["errore"]
            az = c.post(f"/api/studio/permuta/{pid}/ritira", json={"prezzo": "7.000"}).json()
            assert "ritiro la Volkswagen Golf 2019 a 7.000 €" in az["riassunto"] and "scheda d'officina" in az["riassunto"]
            assert db.execute("SELECT count(*) AS n FROM gestionale_auto").fetchone()["n"] == 0          # niente prima del sì
            out = c.post(f"/api/studio/azioni/{az['azione_id']}/conferma").json()
            assert out["ok"] and "nello stock" in out["risposta"], out
            g = db.execute("SELECT * FROM gestionale_auto WHERE dealer_id=1").fetchone()
            assert (g["stato"], g["comprata_a"], g["origine"], g["origine_id"], g["targa"]) == ("bozza", 7000, "permuta", str(pid), "FZ123AB")
            assert g["rivendita_consigliata"] == 15000 and g["km"] == 140000
            righe = db.execute("SELECT r.descrizione, r.costo_unit FROM studio_righe r JOIN studio_lavori l ON l.id=r.lavoro_id "
                               "WHERE l.gestionale_auto_id=%s", (g["id"],)).fetchall()
            assert {r["descrizione"] for r in righe} >= {"Frizione", "Parabrezza da cambiare"}
            s = c.get(f"/api/studio/permuta/{pid}").json()
            assert s["stato"] == "ritirata" and s["ritirata_a"] == 7000 and s["gestionale_auto_id"] == g["id"]
            # una volta sola
            assert "già nello stock" in c.post(f"/api/studio/permuta/{pid}/ritira", json={"prezzo": 7000}).json()["errore"]
            assert c.post(f"/api/studio/permuta/{pid}/nota", json={"testo": "graffio"}).status_code == 400
            assert db.execute("SELECT count(*) AS n FROM gestionale_auto").fetchone()["n"] == 1
            # regole del salone (e solo del salone)
            r = c.post("/api/studio/permuta/regole", json={"margine_pct": 12, "costo_frizione": 1100}).json()
            assert r["regole"]["margine_pct"] == 12 and r["regole"]["costi"] == {"frizione": 1100}
            assert c.post("/api/studio/permuta/regole", json={"margine_pct": 90}).status_code == 400
            assert P.regole(db, 2)["margine_pct"] == 10
    finally:
        _via_finti()


def test_a_voce_con_jarvis_senza_foto_e_domanda():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    _finti()
    try:
        # solo "valutami questa permuta": scheda nuova e UNA domanda
        o = C.esegui(db, {"id": 1}, "valuta_permuta", {})
        assert o["domanda"].startswith("Che auto è") and o["stato"] == "bozza"
        # poi dice tutto: la stessa scheda (quella di adesso), conto fatto dalla targa (visura finta) e dai km
        o2 = C.esegui(db, {"id": 1}, "valuta_permuta", {"testo": "targa FZ 123 AB, 98.000 km, frizione che slitta"})
        assert o2["permuta_id"] == o["permuta_id"] and o2["auto"] == "Volkswagen Golf 2019"
        assert o2["offerta_di_partenza"] < o2["PREZZO_MASSIMO_DI_RITIRO_riservato_al_salone"] <= 12000
        assert o2["frase"].startswith("Ritirala al massimo a") and o2["motivi"]
        # un'altra targa = un'altra auto
        o3 = C.esegui(db, {"id": 1}, "valuta_permuta", {"targa": "GA456CD", "km": 30000})
        assert o3["permuta_id"] != o["permuta_id"] and o3["auto"].startswith("Fiat Panda")
        assert len(C.esegui(db, {"id": 1}, "permute", {})["permute"]) == 2
        # con l'assistente vero (modello finto): valuta_permuta passa dai suoi strumenti
        risp = lambda b, s: types.SimpleNamespace(content=b, stop_reason=s, usage=types.SimpleNamespace(input_tokens=1, output_tokens=1))
        B = lambda **k: types.SimpleNamespace(**k, model_dump=lambda: k)
        copione = [risp([B(type="tool_use", id="t1", name="aggiorna_permuta", input={"testo": "ha anche il parabrezza crepato"})], "tool_use"),
                   risp([B(type="text", text="Fatto, adesso il massimo è più basso.")], "end_turn")]
        out = C.chiedi(db, {"id": 1, "role": "commerciante"}, "aggiorna la valutazione: ha anche il parabrezza crepato",
                       crea=lambda **kw: copione.pop(0))
        assert out["passi"] == ["aggiorna_permuta"] and "permuta" in out["aggiorna"]
        # senza marca riconoscibile il mercato non dà numeri: nessun prezzo inventato
        P.MERCATO = lambda conn, did, v: None
        o4 = C.esegui(db, {"id": 1}, "valuta_permuta", {"nuova": True, "testo": "Fiat Multipla del 2004, 200.000 km, benzina",
                                                       "marca": "Fiat", "modello": "Multipla"})
        assert "PREZZO_MASSIMO_DI_RITIRO_riservato_al_salone" not in o4 and "non me lo invento" in o4["nota"]
    finally:
        _via_finti()


# ================================================================== 4. nel browser (telefono): foto + voce finte
def _playwright() -> bool:
    if not shutil.which("node"):
        return False
    return subprocess.run(["node", "-e", "require('playwright')"], cwd=RADICE, capture_output=True, timeout=60).returncode == 0


def _porta() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def test_browser_flusso_telefono(tmp_path):
    db = _db()
    if db is None or not _playwright():
        return
    import uvicorn
    from PIL import Image
    _pulisci(db)
    _finti()
    foto = []
    for i, col in enumerate(((180, 40, 40), (40, 40, 160), (60, 60, 60))):
        f = tmp_path / f"f{i}.jpg"
        Image.new("RGB", (1200, 900), col).save(f, "JPEG")
        foto.append(str(f))
    shots = os.environ.get("PERMUTA_SCREENSHOT") or str(tmp_path)
    try:
        with _Con(db) as app:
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
                r = subprocess.run(["node", str(RADICE / "tests" / "studio_permuta_sim.js"), str(porta), str(out), shots, *foto],
                                   cwd=RADICE, capture_output=True, text=True, timeout=600)
                if "Executable doesn't exist" in r.stderr:
                    return
                assert out.exists(), r.stderr[-3000:]
                d = json.loads(out.read_text())
            finally:
                srv.should_exit = True
                th.join(timeout=10)
        assert not d["errori"], d["errori"]
        for x in d["passi"]:
            assert not x.get("errore"), x
        g = db.execute("SELECT comprata_a, origine FROM gestionale_auto WHERE dealer_id=1").fetchone()
        assert g and g["origine"] == "permuta"
    finally:
        _via_finti()


def test_unione_prudenza_e_schede():
    """Unione 12/12: la prudenza delle stime (su misura, CORREGGI) NON si applica alla permuta, che ha le sue regole
    (rischio_extra_pct): applicarla anche qui la conterebbe due volte. Le sezioni nuove sono nel registro SCHEDE."""
    from dealfinder.web import studio_su_misura as SM
    M.ricarica()
    corr = M.correttori()
    assert "valuta_permuta" not in corr and "aggiorna_permuta" not in corr and "prezzo_mercato" in corr
    schede = dict(SM.SCHEDE)
    assert schede["permuta"] == "Permute" and schede["social"] == "Social" and schede["sito"] == "Il tuo sito"
    assert schede["commercianti"] == "Vendita commercianti"
    assert "subito.permuta" in {p["id"] for p in SM.PUNTI}
    assert any(f.__module__.endswith("studio_permuta") for f in M.giornata())


def test_unione_permuta_aperta_nella_giornata_e_canale_schermo():
    """Unione 12/12: una permuta valutata e non chiusa entra nel «buongiorno» (passo "permute" con l'offerta, MAI il
    prezzo massimo, né a voce né a schermo) e valuta_permuta apre la scheda dal canale schermo unico."""
    db = _db()
    if db is None:
        return
    db.execute("DELETE FROM studio_permute")
    v = {"marca": {"v": "Volkswagen", "da": "mano"}, "modello": {"v": "Polo", "da": "mano"}, "km": {"v": 112000, "da": "mano"}}
    pid = db.execute("INSERT INTO studio_permute (dealer_id, stato, veicolo, prezzo_max, offerta) VALUES (1,'valutata',%s,7100,6200) "
                     "RETURNING id", (json.dumps(v),)).fetchone()["id"]
    db.execute("INSERT INTO studio_permute (dealer_id, stato, veicolo, prezzo_max, offerta) VALUES (2,'valutata',%s,1,1)", (json.dumps(v),))
    p = P.passo_giornata(db, 1)
    assert p["chiave"] == "permute" and "Polo" in p["frase"] and "7.100" not in json.dumps(p, ensure_ascii=False)
    assert p["elementi"][0]["permuta"] == pid and p["elementi"][0]["valore"] == "offerta 6.200 €" and p["dopo"] == "ferme"
    g = C.giornata(db, 1)
    assert "permute" in [x["chiave"] for x in g["passi"]] and "7.100" not in g["risposta"]
    sch = M.estrai_schermo("valuta_permuta", P._uscita(P.scheda(db, 1, pid)))[1]
    assert sch == {"permuta": pid}
    db.execute("UPDATE studio_permute SET stato='ritirata' WHERE id=%s", (pid,))
    assert P.passo_giornata(db, 1) is None
