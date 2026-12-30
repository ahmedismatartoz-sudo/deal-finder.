"""Studio "Portali" (12/12, comodità): collegare i portali senza password, pubblicare e togliere a voce.

- parole: portali detti a voce, tempi, frasi oneste ("parte appena il tuo Chrome con l'estensione è acceso");
- Postgres vero (tests/pg_vero): pubblica/togli passano dalle righe di gestionale_canali (stati richiesto/togliere),
  la coda dell'estensione le dà UNA volta con le ricevute firmate, l'estensione le chiude con canali_salva;
- mobile.de con la chiave ufficiale (API finta): prova della chiave, chiave cifrata, pubblica e togli subito;
- Jarvis: un sì per frase (prepara -> decidi), feed privato dello stock, isolamento tra saloni;
- pagina: Playwright con API finte (tests/studio_portali_sim.js), telefono e computer, niente XSS."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder.web import app as A
from dealfinder.web import estensione_prezzi as EP
from dealfinder.web import gestionale as G
from dealfinder.web import gestionale_canali as GC
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_moduli as M
from dealfinder.web import studio_portali as SP

RADICE = Path(__file__).resolve().parents[1]
_PG: dict = {}
U1, U2 = {"id": 1, "role": "commerciante"}, {"id": 2, "role": "commerciante"}


# ================================================================== senza database
def test_registrato_e_nomi_unici():
    assert "portali" in M.MODULI
    M.ricarica()
    nomi = [s[0] for s in C.STRUMENTI] + [s[0] for s in M.strumenti()]
    assert len(nomi) == len(set(nomi))
    for n in ("pubblica_auto", "togli_auto", "stato_portali", "dove_e_pubblicata"):
        assert n in nomi
    conf = {s[0]: s[4] for s in M.strumenti()}
    assert conf["pubblica_auto"] and conf["togli_auto"] and not conf["stato_portali"] and not conf["dove_e_pubblicata"]
    assert set(SP.PREPARA) == {"pubblica_auto", "togli_auto"}
    assert "studio_portali.js" in M.script()


@pytest.mark.parametrize("detto,atteso", [
    (["AutoScout", "subito"], ["autoscout24", "subito"]), ("autoscout e subito", ["autoscout24", "subito"]),
    ("Facebook, mobile.de", ["facebook", "mobilede"]), ("marketplace", ["facebook"]), ("tutti", []), (None, []),
    (["google", "sito", "instagram"], ["google", "sito", "meta"]), (["subito", "Subito.it"], ["subito"])])
def test_portali_detti(detto, atteso):
    assert SP.portali_detti(detto) == atteso


def test_portale_sconosciuto():
    with pytest.raises(D.Errore, match="non conosco"):
        SP.portali_detti(["ebay"])


@pytest.mark.parametrize("m,t", [(0, "un minuto"), (5, "5 minuti"), (61, "un'ora"), (130, "2 ore"), (3000, "2 giorni")])
def test_durata(m, t):
    assert SP.durata(m) == t


def test_frase_onesta_con_estensione_spenta():
    out = {"auto": "VW Golf 2019", "fatto": ["mini-sito", "Google"], "api": [], "in_coda": ["AutoScout24", "Subito"], "gia": [],
           "mancano": {}, "errori": {}, "fuori": {}, "estensione": {"stato": "spenta", "accesa": False, "min": 125}}
    f = SP.frase_pubblica(out)
    assert f == ("Fatto su mini-sito e Google; su AutoScout24 e Subito parte appena il tuo Chrome con l'estensione è acceso "
                 "(ora è spento da 2 ore): compilo e premo io Pubblica.")


def test_frase_estensione_accesa_mancanti_ed_errori():
    out = {"fatto": [], "api": ["mobile.de"], "in_coda": ["Subito"], "gia": ["AutoScout24"], "mancano": {"Automobile.it": ["foto (almeno 3)"]},
           "errori": {}, "fuori": {"Google": "telaio (VIN)"}, "estensione": {"stato": "accesa", "accesa": True, "min": 1}}
    f = SP.frase_pubblica(out)
    assert f.startswith("Fatto su mobile.de; su Subito lo preparo adesso nel tuo Chrome: compilo e premo io Pubblica")
    assert "su AutoScout24 c'era già" in f and "su Automobile.it manca foto (almeno 3)" in f and "su Google non entra: telaio (VIN)" in f


def test_frase_mai_vista_e_notte():
    base = {"fatto": [], "api": [], "in_coda": ["Subito"], "gia": [], "mancano": {}, "errori": {}, "fuori": {}}
    assert "non ho ancora visto l'estensione" in SP.frase_pubblica({**base, "estensione": {"stato": "mai", "min": None}})
    assert "domattina dalle 8" in SP.frase_pubblica({**base, "estensione": {"stato": "accesa", "accesa": True, "notte": True}})
    t = SP.frase_togli({"tolta": [], "annullata": [], "in_coda": ["AutoScout24"], "non_cera": ["Subito"], "errori": {},
                        "automatici": ["mini-sito"], "estensione": {"stato": "spenta", "min": 30}})
    assert t == ("Da AutoScout24 esce appena il tuo Chrome con l'estensione è acceso (ora è spento da 30 minuti); "
                 "su Subito non c'era; da mini-sito esce quando la segni venduta.")


def test_passi_corti_e_senza_password():
    for p in SP.ORDINE:
        x = SP.passi(p, {"sito_attivo": True})
        assert 1 <= len(x["passi"]) <= 3
        assert len(x.get("ufficiale") or []) <= 3
        testo = " ".join(x["passi"] + (x.get("ufficiale") or [])).lower()
        assert "dammi la password" not in testo and "la tua password" not in testo


def test_mobilede_annuncio():
    s = {"marca": "Volkswagen", "modello": "Golf", "versione": "2.0 TDI", "anno": 2019, "mese": 3, "km": 80000, "prezzo": 14900,
         "carburante": "diesel", "cambio": "manuale", "potenza_kw": 110, "carrozzeria": "berlina", "descrizione": "x",
         "lingue": {"de": {"descrizione": "Gepflegt"}}}
    ad = SP.MobileDe("u", "p", "123").annuncio(s)
    assert ad["make"] == "VOLKSWAGEN" and ad["firstRegistration"] == "201903" and ad["fuel"] == "DIESEL"
    assert ad["gearbox"] == "MANUAL_GEAR" and ad["price"]["consumerPriceGross"] == "14900" and ad["description"] == "Gepflegt"


def test_estensione_cerca_la_coda_dei_portali():
    js = (RADICE / "estensione_chrome" / "background.js").read_text()
    assert "/api/studio/portali/coda?k=" in js and "guardaPortali()" in js
    # mai "Pubblica" da sola: si apre il modulo con avviaGiro (compila e si ferma), il resto è la coda "togli" di sempre
    assert "avviaGiro(scheda" in js and "accoda(togli)" in js
    if shutil.which("node"):
        for f in ("estensione_chrome/background.js", "dealfinder/web/static/scovo/studio_portali.js"):
            assert subprocess.run(["node", "--check", str(RADICE / f)], capture_output=True).returncode == 0, f


# ================================================================== Postgres vero
def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_portali_prova")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)
        _PG["db"] = db
    return _PG["db"]


class ApiFinta:
    """mobile.de finto: risponde come la Seller-API e si ricorda le chiamate."""

    def __init__(self, ok=True):
        self.chiamate, self.ok, self.n = [], ok, 900

    def __call__(self, metodo, url, headers=None, dati=None, timeout=25):
        self.chiamate.append((metodo, url, (headers or {}).get("Authorization", ""), dati))
        if not self.ok:
            return 401, b'{"errors":[{"key":"unauthorized"}]}', {}
        if metodo == "GET":
            return 200, b'{"ads":[]}', {}
        if metodo == "POST" and url.endswith("/ads"):
            self.n += 1
            return 201, b"", {"Location": f"https://services.mobile.de/seller-api/sellers/123/ads/{self.n}"}
        return 204, b"", {}


@pytest.fixture()
def pg(monkeypatch):
    db = _db()
    if db is None:
        pytest.skip("Postgres vero non disponibile")
    for t in ("studio_azioni", "gestionale_prezzi_portali", "gestionale_estensione", "studio_posta_collegamenti",
              "gestionale_canali", "gestionale_foto", "gestionale_auto", "gestionale_saloni"):
        db.execute(f"DELETE FROM {t}")
    monkeypatch.setenv("POSTA_CHIAVE", "chiave-di-prova-lunga-abbastanza-1234")
    monkeypatch.setattr(A, "connect", lambda: db)
    monkeypatch.setattr(EP, "_orologio", lambda: datetime.now(UTC).replace(hour=10, minute=0))
    api = ApiFinta()
    monkeypatch.setattr(SP, "HTTP", api)
    stato = {"chi": 1}
    monkeypatch.setattr(A, "current_user", lambda r, admin=False: {"id": stato["chi"], "role": "commerciante"})
    monkeypatch.setattr(A, "richiede", lambda r, permesso: {"id": stato["chi"], "role": "commerciante"})
    db.execute("INSERT INTO gestionale_saloni (dealer_id, slug, nome, comune, provincia, cap, indirizzo, sito_attivo) "
               "VALUES (1, 'wrc-auto', 'WRC Auto', 'Torino', 'TO', '10100', 'Via Roma 1', true)")
    app = Starlette(routes=list(G.ROTTE) + list(GC.ROTTE) + list(SP.ROTTE), exception_handlers={A.HTTPError: A.http_error})
    yield {"db": db, "c": TestClient(app), "api": api, "stato": stato}


def _auto(db, did=1, marca="Volkswagen", modello="Golf", anno=2019, prezzo=14900, foto=3, stato="in_vendita", targa="AB123CD"):
    aid = db.execute("INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, anno, mese, km, carburante, cambio, potenza_kw, "
                     "prezzo, colore, targa, telaio, descrizione) VALUES (%s,%s,%s,%s,%s,3,80000,'diesel','manuale',110,%s,'bianco',"
                     "%s,'WVWZZZ1KZAW000001','Tagliandata, unico proprietario') RETURNING id",
                     (did, stato, marca, modello, anno, prezzo, targa)).fetchone()["id"]
    for i in range(foto):
        db.execute("INSERT INTO gestionale_foto (auto_id, posizione, origine_url) VALUES (%s,%s,'https://x.example/f.jpg')", (aid, i))
    return aid


def _canali(db, aid):
    return {r["portale"]: r["stato"] for r in db.execute("SELECT portale, stato FROM gestionale_canali WHERE auto_id=%s", (aid,)).fetchall()}


def _spenta_da(db, minuti, did=1):
    db.execute("INSERT INTO gestionale_estensione (dealer_id, prezzi_visto_il, versione) VALUES (%s, now() - make_interval(mins => %s), '1.4.5') "
               "ON CONFLICT (dealer_id) DO UPDATE SET prezzi_visto_il=EXCLUDED.prezzi_visto_il", (did, minuti))
    db.execute("INSERT INTO studio_posta_collegamenti (dealer_id, tipo, stato, ultimo_giro) VALUES (%s, 'portale:estensione', 'attivo', "
               "now() - make_interval(mins => %s)) ON CONFLICT (dealer_id, tipo) DO UPDATE SET ultimo_giro=EXCLUDED.ultimo_giro", (did, minuti))


def test_pubblica_con_estensione_spenta_dice_la_verita(pg):
    db = pg["db"]
    aid = _auto(db)
    _spenta_da(db, 125)
    out = SP.pubblica(db, 1, {"testo": "golf", "portali": ["autoscout24", "subito", "sito", "google"]})
    assert out["fatto"] == ["mini-sito"] and set(out["in_coda"]) == {"AutoScout24", "Subito"}
    assert "Google" in out["fuori"]                                   # manca il codice negozio: lo si dice
    assert "parte appena il tuo Chrome con l'estensione è acceso (ora è spento da 2 ore): compilo e premo io Pubblica" in out["frase"]
    assert _canali(db, aid) == {"autoscout24": "richiesto", "subito": "richiesto"}
    # nel gestionale si vede "da pubblicare" (nessuno stato nuovo da capire)
    r = db.execute("SELECT stato, prezzo FROM gestionale_auto WHERE id=%s", (aid,)).fetchone()
    st = GC.stato_canali(r, GC.canali_di(db, 1, aid).get(aid, {}), True)
    assert st["subito"]["stato"] == "da_pubblicare"
    # detto a voce = portale usato: compare tra i collegati
    assert {"autoscout24", "subito"} <= set(SP.collegamenti(db, 1))


def test_mancano_dati_niente_coda(pg):
    db = pg["db"]
    aid = _auto(db, foto=1)
    out = SP.pubblica(db, 1, {"id": aid, "portali": ["subito"]})
    assert out["in_coda"] == [] and "Subito" in out["mancano"] and out["frase"].startswith("Su Subito manca almeno 3 foto")
    assert _canali(db, aid) == {}


def test_coda_estensione_una_volta_con_ricevute(pg):
    db, c = pg["db"], pg["c"]
    aid = _auto(db)
    SP.pubblica(db, 1, {"id": aid, "portali": ["subito", "autoscout24"]})
    k = GC.chiave_estensione(1)
    assert c.get("/api/studio/portali/coda?k=sbagliata").status_code == 401
    r = c.get(f"/api/studio/portali/coda?k={k}&v=1.4.5&entrato=subito,ebay&fuori=autoscout24")
    assert r.status_code == 200, r.text
    d = r.json()
    assert len(d["pubblica"]) == 1 and sorted(d["pubblica"][0]["portali"]) == ["autoscout24", "subito"]
    s = d["pubblica"][0]["scheda"]
    assert s["auto_id"] == aid and "AB123CD" not in json.dumps(s) and "targa" not in s
    assert s["foto"][0]["url"].startswith("/salone-foto/")
    # seconda lettura subito dopo: niente doppioni (l'estensione la sta già compilando)
    assert c.get(f"/api/studio/portali/coda?k={k}").json()["pubblica"] == []
    # l'estensione la segna pubblicata con la ricevuta firmata (canali_salva del gestionale)
    rit = s["ritorno"]
    r = c.post(rit["url"], json={"portale": "subito", "stato": "pubblicato", "url": f"https://www.subito.it/auto/golf-{aid}.htm",
                                 "firma": rit["firme"]["subito"], "scade": rit["scade"]})
    assert r.status_code == 200, r.text
    assert _canali(db, aid) == {"subito": "pubblicato", "autoscout24": "richiesto"}
    # ultimo contatto e accessi: Subito "sei entrato", AutoScout24 "non sei entrato" (solo sì/no)
    coll = SP.collegamenti(db, 1)
    assert coll["subito"]["errore"] is None and coll["subito"]["ultimo_giro"]
    assert "non sei entrato" in (coll["autoscout24"]["errore"] or "")
    est = SP.estensione(db, 1)
    assert est["accesa"] and not est["vecchia"]
    d = SP.dove_e_pubblicata(db, 1, {"id": aid})
    assert d["frase"] == "La Volkswagen Golf 2019 è su mini-sito, Facebook e Instagram (pubblicità) e Subito; in attesa su AutoScout24."


def test_notte_niente_coda(pg, monkeypatch):
    db, c = pg["db"], pg["c"]
    aid = _auto(db)
    SP.pubblica(db, 1, {"id": aid, "portali": ["subito"]})
    monkeypatch.setattr(EP, "_orologio", lambda: datetime.now(UTC).replace(hour=23, minute=30))
    d = c.get(f"/api/studio/portali/coda?k={GC.chiave_estensione(1)}").json()
    assert d["pausa"] == "notte" and d["pubblica"] == []


def test_togli_non_venduta_passa_dalla_coda_togli(pg):
    db, c = pg["db"], pg["c"]
    aid = _auto(db)
    for p, u in (("subito", f"https://www.subito.it/auto/x-{aid}.htm"), ("autoscout24", f"https://www.autoscout24.it/annunci/x-{aid}")):
        db.execute("INSERT INTO gestionale_canali (auto_id, dealer_id, portale, stato, url, prezzo) VALUES (%s,1,%s,'pubblicato',%s,14900)", (aid, p, u))
    db.execute("INSERT INTO gestionale_canali (auto_id, dealer_id, portale, stato) VALUES (%s,1,'facebook','richiesto')", (aid,))
    args, frase = SP.prepara_togli(db, 1, {"testo": "golf bianco"})
    assert "Tolgo la Volkswagen Golf 2019 da" in frase and "resta in vendita" in frase
    out = SP.togli(db, 1, args)
    assert out["in_coda"] == ["Subito", "AutoScout24"] or set(out["in_coda"]) == {"Subito", "AutoScout24"}
    assert out["annullata"] == ["Facebook Marketplace"]
    assert _canali(db, aid) == {"subito": "togliere", "autoscout24": "togliere"}
    r = db.execute("SELECT stato, prezzo FROM gestionale_auto WHERE id=%s", (aid,)).fetchone()
    assert r["stato"] == "in_vendita"
    assert GC.stato_canali(r, GC.canali_di(db, 1, aid).get(aid, {}), True)["subito"]["stato"] == "da_togliere"
    d = c.get(f"/api/studio/portali/coda?k={GC.chiave_estensione(1)}").json()
    assert {x["portale"] for x in d["togli"]} == {"subito", "autoscout24"}
    v = next(x for x in d["togli"] if x["portale"] == "subito")
    r = c.post(v["ritorno"], json={"portale": "subito", "stato": "tolto", "firma": v["firma"], "scade": v["scade"]})
    assert r.status_code == 200, r.text
    assert _canali(db, aid)["subito"] == "tolto"
    assert db.execute("SELECT stato FROM gestionale_auto WHERE id=%s", (aid,)).fetchone()["stato"] == "in_vendita"


def test_mobilede_chiave_ufficiale(pg):
    db, api = pg["db"], pg["api"]
    aid = _auto(db)
    api.ok = False
    with pytest.raises(D.Errore, match="non accetta la chiave"):
        SP.salva_chiave(db, 1, {"portale": "mobilede", "utente": "wrc-api", "password": "segreta-api", "cliente": "123"})
    assert "mobilede" not in SP.collegamenti(db, 1)
    api.ok = True
    out = SP.salva_chiave(db, 1, {"portale": "mobilede", "utente": "wrc-api", "password": "segreta-api", "cliente": "123"})
    assert out["ok"]
    riga = db.execute("SELECT segreto, indirizzo FROM studio_posta_collegamenti WHERE dealer_id=1 AND tipo='portale:mobilede'").fetchone()
    assert riga["indirizzo"] == "123" and "segreta-api" not in riga["segreto"]          # cifrata
    with pytest.raises(D.Errore, match="estensione"):
        SP.salva_chiave(db, 1, {"portale": "subito", "utente": "x", "password": "y", "cliente": "1"})
    out = SP.pubblica(db, 1, {"id": aid, "portali": ["mobilede"]})
    assert out["api"] == ["mobile.de"] and out["frase"].startswith("Fatto su mobile.de")
    post = [x for x in api.chiamate if x[0] == "POST"]
    assert post and post[0][1] == "https://services.mobile.de/seller-api/sellers/123/ads" and post[0][2].startswith("Basic ")
    assert b"AB123CD" not in post[0][3]
    url = db.execute("SELECT url, stato FROM gestionale_canali WHERE auto_id=%s AND portale='mobilede'", (aid,)).fetchone()
    assert url["stato"] == "pubblicato" and url["url"] == "https://suchen.mobile.de/fahrzeuge/details.html?id=901"
    out = SP.togli(db, 1, {"id": aid, "portali": ["mobilede"]})
    assert out["tolta"] == ["mobile.de"] and ("DELETE", "https://services.mobile.de/seller-api/sellers/123/ads/901") == api.chiamate[-1][:2]
    assert _canali(db, aid)["mobilede"] == "tolto"
    # la posta non vede le righe dei portali
    from dealfinder.web import studio_posta as PO
    assert not any(str(k).startswith("portale") for k in PO.collegamenti(db, 1))


def test_jarvis_un_si_per_frase(pg):
    db = pg["db"]
    aid = _auto(db)
    _spenta_da(db, 180)
    p = C.prepara_azione(db, 1, "pubblica_auto", {"testo": "golf", "portali": ["autoscout24", "subito"]})
    assert p.get("in_attesa_conferma"), p
    # 15/12: se Chrome è spento lo dice PRIMA del sì (prima lo si scopriva dopo); la domanda resta quella
    assert p["riassunto"].startswith("Metto la Volkswagen Golf 2019 su AutoScout24 e Subito") and p["riassunto"].endswith("?")
    assert _canali(db, aid) == {}                                      # niente prima del sì
    out = C.decidi(db, U1, p["azione_id"], True)
    assert out["ok"], out
    assert out["risposta"] == ("Su AutoScout24 e Subito parte appena il tuo Chrome con l'estensione è acceso (ora è spento da 3 ore): "
                               "compilo e premo io Pubblica.")
    assert _canali(db, aid) == {"autoscout24": "richiesto", "subito": "richiesto"}
    s = C.esegui(db, U1, "stato_portali", {})
    # 15/12: con Chrome spento i portali restano «collegati, ma fermi» (non «da collegare»)
    assert s["frase"].startswith("Estensione: spenta da 3 ore: accendi il computer con Chrome. Collegati, ma fermi finché Chrome "
                                 "con l'estensione è spento: Subito e AutoScout24."), s["frase"]


def test_tutti_senza_portali_collegati(pg):
    db = pg["db"]
    aid = _auto(db)
    args, frase = SP.prepara_pubblica(db, 1, {"id": aid})
    assert args["tutti"] and frase.startswith("Metto la Volkswagen Golf 2019 su mini-sito, Google e Facebook e Instagram")
    out = SP.pubblica(db, 1, args)
    assert out["fatto"] == ["mini-sito", "Facebook e Instagram (pubblicità)"] and out["in_coda"] == []
    assert out["frase"].startswith("Fatto su mini-sito e Facebook e Instagram (pubblicità); su Google non entra: codice negozio Google")


def test_isolamento_tra_saloni(pg):
    db, c, stato = pg["db"], pg["c"], pg["stato"]
    aid = _auto(db, did=1)
    with pytest.raises(D.Errore):
        SP.pubblica(db, 2, {"id": aid, "portali": ["subito"]})
    with pytest.raises(D.Errore):
        SP.togli(db, 2, {"id": aid, "portali": ["subito"]})
    SP.pubblica(db, 1, {"id": aid, "portali": ["subito"]})
    assert c.get(f"/api/studio/portali/coda?k={GC.chiave_estensione(2)}").json()["pubblica"] == []
    stato["chi"] = 2
    d = c.get("/api/studio/portali").json()
    assert d["auto"] == [] and all(not p.get("pubblicate") for p in d["portali"])


def test_pagina_stato_e_feed_privato(pg):
    db, c = pg["db"], pg["c"]
    aid = _auto(db)
    SP.pubblica(db, 1, {"id": aid, "portali": ["subito"]})
    d = c.get("/api/studio/portali").json()
    assert [p["id"] for p in d["portali"]] == list(SP.ORDINE)
    sub = next(p for p in d["portali"] if p["id"] == "subito")
    # 15/12: senza Chrome acceso il portale è collegato ma «fermo» (prima: «collegato» anche con l'estensione spenta)
    assert (sub["collegato"] or sub.get("fermo")) and sub["in_coda"] == 1 and sub["modo"] == "estensione" and len(sub["passi"]) == 3
    assert d["estensione"]["stato"] == "mai" and d["link"]["stock_xml"] is None
    assert d["auto"][0]["id"] == aid and any(x["portale"] == "subito" and x["stato"] == "richiesto" for x in d["auto"][0]["dove"])
    f = c.post("/api/studio/portali/feed", json={}).json()
    tok = f["stock_xml"].rsplit("/", 1)[1][:-4]
    r = c.get(f"/api/studio/portali/feed/{tok}.xml")
    assert r.status_code == 200 and "<marca>Volkswagen</marca>" in r.text and "AB123CD" not in r.text and "WVWZZZ" not in r.text
    assert c.get(f"/api/studio/portali/feed/{tok}.csv").status_code == 200
    assert c.get("/api/studio/portali/feed/" + "x" * 30 + ".xml").status_code == 404
    nuovo = c.post("/api/studio/portali/feed", json={}).json()["stock_xml"].rsplit("/", 1)[1][:-4]
    assert c.get(f"/api/studio/portali/feed/{tok}.xml").status_code == 404 and c.get(f"/api/studio/portali/feed/{nuovo}.xml").status_code == 200
    assert c.post("/api/studio/portali/usa", json={"portale": "automobile"}).json()["ok"]
    assert "automobile" in SP.collegamenti(db, 1)
    assert c.post("/api/studio/portali/scollega", json={"portale": "automobile"}).json()["ok"]
    assert "automobile" not in SP.collegamenti(db, 1)


def test_venduta_dopo_togliere_va_nella_coda_togli_ovunque(pg):
    db = pg["db"]
    aid = _auto(db)
    db.execute("INSERT INTO gestionale_canali (auto_id, dealer_id, portale, stato, url, prezzo) VALUES (%s,1,'subito','togliere',%s,14900)",
               (aid, f"https://www.subito.it/auto/x-{aid}.htm"))
    assert [x["portale"] for x in GC._da_togliere(db, 1, aid)] == ["subito"]


# ================================================================== pagina (Playwright, API finte)
def _node_con_playwright():
    if not shutil.which("node"):
        return False
    r = subprocess.run(["node", "-e", "require('playwright')"], cwd=RADICE, capture_output=True)
    return r.returncode == 0


def test_pagina_portali_nel_browser(tmp_path):
    if not _node_con_playwright():
        pytest.skip("node o playwright non ci sono")
    foto = os.environ.get("PORTALI_FOTO", "")
    r = subprocess.run(["node", str(RADICE / "tests" / "studio_portali_sim.js"), str(tmp_path / "esito.json"), foto],
                       cwd=RADICE, capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    esito = json.loads((tmp_path / "esito.json").read_text())
    falliti = {k: v for k, v in esito.items() if v != "ok"}
    assert not falliti, falliti
    assert len(esito) >= 6


# ================================================================== 30/12: l'annuncio lo fa il pilota (Claude guarda la pagina)
@pytest.fixture()
def pilota(pg, monkeypatch):
    from dealfinder.web import studio_browser as B
    monkeypatch.setenv("ANTHROPIC_API_KEY", "prova")
    monkeypatch.setattr(B, "prontezza", lambda conn, did: {"stato": "pronta", "versione": "1.4.3"})
    monkeypatch.setattr(B, "_connetti", lambda: pg["db"])
    monkeypatch.setattr(SP, "foto_stock", lambda conn, did, fid: b"jpeg")
    for d in (B._COMPITI, B._STORICO):
        d.clear()
    yield B
    for d in (B._COMPITI, B._STORICO):
        d.clear()


def _compiti(B):
    return [B.compito(i) for i in B._STORICO.get(1, [])]


def test_pilota_pubblica_da_solo(pg, pilota):
    db, B = pg["db"], pilota
    aid = _auto(db)
    out = SP.pubblica(db, 1, {"id": aid, "portali": ["subito"]})
    assert out["pilota"] == ["Subito"] and "la sto mettendo adesso su Subito dal tuo Chrome" in out["frase"].lower().replace("subito", "Subito").replace("chrome", "Chrome")
    c, = _compiti(B)
    testo = c.messaggi[0]["content"]
    assert c.preautorizzato and len(c.documenti) == 3 and "14900" in testo and "80000" in testo and "doc_3" in testo
    assert "AB123CD" not in testo and "WVWZZZ" not in testo, "mai targa o telaio"
    assert _canali(db, aid) == {"subito": "compilato"}, "la coda del vecchio compilatore non lo prende: niente doppioni"
    SP.pubblica(db, 1, {"id": aid, "portali": ["subito"]})
    assert len(_compiti(B)) == 1, "detto due volte: un annuncio solo"
    c.premuti = 1
    B._chiudi(c, "finito", esito="Pubblicata: https://www.subito.it/auto/volkswagen-golf-torino-612345678.htm")
    r = db.execute("SELECT stato, url FROM gestionale_canali WHERE auto_id=%s", (aid,)).fetchone()
    assert r["stato"] == "pubblicato" and r["url"].endswith("612345678.htm")


@pytest.mark.parametrize("stato,premuti", [("errore", 0), ("errore", 1), ("fermato", 0), ("finito", 0)])
def test_pilota_non_riuscito_non_dice_online(pg, pilota, stato, premuti):
    db = pg["db"]
    aid = _auto(db)
    SP.pubblica(db, 1, {"id": aid, "portali": ["subito"]})
    c, = _compiti(pilota)
    c.premuti = premuti
    pilota._chiudi(c, stato, "non riesco", esito="non riesco")
    assert _canali(db, aid) == {"subito": "compilato"}
    SP.pubblica(db, 1, {"id": aid, "portali": ["subito"]})
    assert len(_compiti(pilota)) == 2, "richiesto di nuovo: riparte"


def test_pilota_link_di_un_altro_sito_mai(pg, pilota):
    db = pg["db"]
    aid = _auto(db)
    SP.pubblica(db, 1, {"id": aid, "portali": ["subito"]})
    c, = _compiti(pilota)
    c.premuti = 1
    pilota._chiudi(c, "finito", esito="Fatto https://truffa.example/612345678")
    r = db.execute("SELECT stato, url FROM gestionale_canali WHERE auto_id=%s", (aid,)).fetchone()
    assert r["stato"] == "pubblicato" and r["url"] is None


def test_pilota_spento_usa_la_coda(pg, pilota, monkeypatch):
    monkeypatch.setenv("STUDIO_PORTALI_PILOTA", "no")
    aid = _auto(pg["db"])
    SP.pubblica(pg["db"], 1, {"id": aid, "portali": ["subito"]})
    assert _canali(pg["db"], aid) == {"subito": "richiesto"} and not _compiti(pilota)


def test_foto_dello_stock_solo_del_salone(pg):
    db = pg["db"]
    aid = _auto(db, foto=0)
    fid = db.execute("INSERT INTO gestionale_foto (auto_id, posizione, contenuto) VALUES (%s, 0, %s) RETURNING id", (aid, b"\xff\xd8jpeg")).fetchone()["id"]
    assert SP.foto_stock(db, 1, fid) == b"\xff\xd8jpeg" and SP.foto_stock(db, 2, fid) is None


def test_col_pilota_potenza_e_cambio_non_fermano(pg, pilota):
    db = pg["db"]
    aid = _auto(db)
    db.execute("UPDATE gestionale_auto SET potenza_kw=NULL, cambio=NULL WHERE id=%s", (aid,))
    out = SP.pubblica(db, 1, {"id": aid, "portali": ["autoscout24"]})
    assert out["pilota"] == ["AutoScout24"] and not out["mancano"] and "mai inventarli" in _compiti(pilota)[0].messaggi[0]["content"]
    db.execute("UPDATE gestionale_auto SET prezzo=NULL WHERE id=%s", (aid,))
    assert SP.pubblica(db, 1, {"id": aid, "portali": ["subito"]})["mancano"] == {"Subito": ["prezzo"]}
