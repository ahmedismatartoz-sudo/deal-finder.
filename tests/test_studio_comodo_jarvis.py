"""Skovo Studio, comodità "jarvis-presente": l'assistente c'è sempre, come una persona.

Appena si apre /studio ascolta da solo (niente tasto da tenere premuto: il premi-e-parla resta come riserva), si
riavvia quando il riconoscimento si ferma, non sente se stesso mentre parla ma si ferma con «basta», «aspetta», «ok» o
un tocco. «Buongiorno» (ciao, buonasera, eccomi, cosa c'è oggi, Jarvis) -> la giornata detta a frasi corte, e sullo
schermo compaiono una alla volta le cose che nomina (GET /api/studio/giornata: passi {frase, elementi}, ogni elemento
con il punto della frase in cui viene nominato). Il saluto parte da solo la prima volta del giorno (se l'audio è
permesso, altrimenti una schermata "tocca ovunque"), mai dalle 22 alle 8.

Qui: la giornata costruita dal server sui dati veri (Postgres vero, tests/pg_vero; senza, quei test saltano) e la
pagina nel browser (tests/studio_comodo_jarvis_sim.js: riconoscimento vocale e sintesi finti; senza node o playwright
quei test saltano). Più controlli statici su HTML/JS/CSS.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D

RADICE = Path(__file__).resolve().parent.parent
SIM = RADICE / "tests" / "studio_comodo_jarvis_sim.js"
STATICO = RADICE / "dealfinder" / "web" / "static" / "scovo"
NODE = shutil.which("node")


# ================================================================== server: la giornata a passi
_PG: dict = {}
TABELLE = ("studio_ore", "studio_righe", "studio_ordini", "studio_agenda", "studio_lavori", "studio_veicoli", "studio_clienti",
           "studio_ricambi", "studio_avvisi", "studio_azioni", "studio_conversazioni", "studio_impostazioni", "studio_memoria",
           "studio_promemoria", "gestionale_auto")


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        from tests.test_studio_q6 import _conn_veloce
        db = pg_vero.nuovo_db("studio_jarvis")
        if db is not None:
            db = _conn_veloce(db)
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)
        _PG["db"] = db
    return _PG["db"]


MATTINA = datetime.now(D.ROMA).replace(hour=8, minute=30, second=0, microsecond=0)


@pytest.fixture
def db(monkeypatch):
    d = _db()
    if d is None:
        pytest.skip("Postgres vero non disponibile (tests/pg_vero)")
    d.execute("; ".join(f"DELETE FROM {t}" for t in TABELLE))
    monkeypatch.setattr(D, "ora", lambda: MATTINA)
    return d


def _giornata_piena(db):
    oggi = MATTINA.date().isoformat()
    for ora_, chi, cosa in (("10:00", "Mario Rossi", "Tagliando Panda"), ("11:30", "Luca Verdi", "Freni Clio"),
                            ("15:00", "Sara Neri", "Gomme"), ("17:00", "Pino Gialli", "Revisione")):
        D.crea_appuntamento(db, 1, {"quando": f"{oggi} {ora_}", "titolo": cosa, "cliente": chi})
    l = D.apri_lavoro(db, 1, {"descrizione": "Freni", "cliente": "Anna Bianchi", "telefono": "348 111 2222", "targa": "CD456EF",
                              "marca": "Volkswagen", "modello": "Golf"})
    D.cambia_stato_lavoro(db, 1, {"lavoro_id": l["numero"], "stato": "pronto"})
    for marca, modello, giorni, prezzo in (("Fiat", "500", 75, 9900), ("Fiat", "Punto", 64, 5900), ("BMW", "320d", 10, 21000)):
        db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, anno, km, prezzo, comprata_a, in_stock_dal, stato) "
                   "VALUES (1, %s, %s, 2018, 90000, %s, 5000, CURRENT_DATE - %s, 'in_vendita')", (marca, modello, prezzo, giorni))
    db.execute("INSERT INTO studio_ricambi (dealer_id, descrizione, quantita, scorta_min, costo, prezzo) VALUES "
               "(1, 'Filtro olio', 1, 4, 5, 12)")
    D.avviso(db, 1, "affare_it", "it:1", "Golf 2019 sotto mercato", "a Milano, 14.500 €", dati={"guadagno_da": 1800})
    return l


def test_giornata_passi_in_ordine_con_elementi_agganciati(db):
    _giornata_piena(db)
    g = C.giornata(db, 1)
    chiavi = [p["chiave"] for p in g["passi"]]
    assert chiavi[0] == "saluto" and chiavi[-1] == "domanda"
    # 20/12 priorità: prima quello che ha trovato il sistema (occasioni), poi quello che aspetta lui, poi il resto
    assert chiavi.index("occasioni") < chiavi.index("pronte") < chiavi.index("ferme") < chiavi.index("agenda")
    assert {"occasioni", "scorta"} <= set(chiavi)
    dette = [p["chiave"] for p in g["passi"] if p.get("detta", True)]
    assert dette == ["saluto", "occasioni", "pronte", "ferme", "domanda"]           # a voce al massimo 3 cose
    assert "Oggi hai 4 appuntamenti" not in g["risposta"] and "Oggi hai 4 appuntamenti" in g["dettaglio"]
    assert g["passi"][0]["frase"].startswith("Buongiorno")
    ag = next(p for p in g["passi"] if p["chiave"] == "agenda")
    assert ag["frase"].startswith("Oggi hai 4 appuntamenti: alle 10 con Mario, alle 11:30 con Luca, alle 15 con Sara e un altro più tardi.")
    assert len(ag["elementi"]) == 4 and [e["titolo"][:5] for e in ag["elementi"]] == ["10:00", "11:30", "15:00", "17:00"]
    # ogni elemento entra quando la voce lo nomina: le ancore crescono e cadono sul pezzo giusto della frase
    anc = [e["ancora"] for e in ag["elementi"]]
    assert anc == sorted(anc) and ag["frase"][anc[0]:].startswith("alle 10") and ag["frase"][anc[1]:].startswith(", alle 11:30")
    assert ag["frase"][anc[3]:].startswith("e un altro")             # il quarto entra su "e un altro più tardi"
    pr = next(p for p in g["passi"] if p["chiave"] == "pronte")
    assert pr["frase"] == "La Golf di Anna è pronta da riconsegnare."
    assert pr["elementi"][0]["evidenza"] and pr["elementi"][0]["lavoro"] and pr["elementi"][0]["stato"] == "pronto"
    fe = next(p for p in g["passi"] if p["chiave"] == "ferme")
    assert fe["frase"] == "Hai 2 auto ferme da più di 60 giorni: la 500 e la Punto." and len(fe["elementi"]) == 2
    # la domanda finale è la cosa più utile: chiamare chi ha l'auto pronta (con il tasto per chiamare davvero)
    assert g["domanda"]["frase"] == "Vuoi che chiamiamo Anna per la Golf?"
    assert g["passi"][-1]["frase"] == g["domanda"]["frase"]
    assert any(t["link"].startswith("tel:+39348") for t in g["domanda"]["tasti"])
    assert "Anna" in g["domanda"]["si"]
    assert g["giorno"] == MATTINA.date().isoformat() and g["silenzio"] is False
    json.dumps(g)                                                 # tutto serializzabile


def test_giornata_frasi_corte(db):
    _giornata_piena(db)
    for p in C.giornata(db, 1)["passi"]:
        assert len(p["frase"]) <= 160, p["frase"]


def test_giornata_vuota_tranquilla(db):
    g = C.giornata(db, 1)
    assert [p["chiave"] for p in g["passi"]] == ["saluto", "agenda", "domanda"]
    assert g["passi"][1]["frase"] == "Oggi l'agenda è libera."
    assert g["domanda"]["si"] is None


def test_giornata_saluta_per_nome_se_lo_sa(db):
    D.ricorda_fatto(db, 1, {"testo": "Il titolare si chiama Marco"})
    assert C.giornata(db, 1)["passi"][0]["frase"].startswith("Buongiorno Marco!")


def test_giornata_altro_salone_non_si_vede(db):
    _giornata_piena(db)
    g = C.giornata(db, 2)
    assert [p["chiave"] for p in g["passi"]] == ["saluto", "agenda", "domanda"]


def test_giornata_un_pezzo_rotto_non_ferma_gli_altri(db, monkeypatch):
    _giornata_piena(db)

    def rotto(*a, **k):
        raise RuntimeError("tabella sparita")
    monkeypatch.setattr(D, "stock", rotto)
    chiavi = [p["chiave"] for p in C.giornata(db, 1)["passi"]]
    assert "ferme" not in chiavi and "pronte" in chiavi and "agenda" in chiavi


def test_giornata_di_sera_e_notte(db, monkeypatch):
    monkeypatch.setattr(D, "ora", lambda: MATTINA.replace(hour=23))
    g = C.giornata(db, 1)
    assert g["silenzio"] is True and g["passi"][0]["frase"].startswith("Buonasera")


def test_rotta_giornata_registrata():
    from dealfinder.web import studio_api as A
    testo = Path(A.__file__).read_text()
    assert 'Route("/api/studio/giornata", api(_giornata))' in testo and "return C.giornata(conn, did, a)" in testo
    assert '"nome": C.nome_titolare(conn, did)' in testo              # il saluto per nome anche sulla schermata d'ingresso


# ================================================================== pagina nel browser
def _elenco() -> list[str]:
    if not NODE:
        return []
    try:
        if subprocess.run([NODE, "-e", "require('playwright')"], cwd=RADICE, capture_output=True, timeout=60).returncode:
            return []
        r = subprocess.run([NODE, str(SIM), "--elenco"], cwd=RADICE, capture_output=True, text=True, timeout=60)
        return json.loads(r.stdout) if r.returncode == 0 else []
    except Exception:
        return []


NOMI = _elenco()
salta = pytest.mark.skipif(not NOMI, reason="node o playwright non disponibili")


@pytest.fixture(scope="module")
def risultati(tmp_path_factory):
    out = tmp_path_factory.mktemp("studio_jarvis") / "jarvis.json"
    for _ in range(2):
        r = subprocess.run([NODE, str(SIM), str(out)], cwd=RADICE, capture_output=True, text=True, timeout=900)
        if out.exists():
            break
    if not out.exists():
        if "Executable doesn't exist" in r.stderr:
            pytest.skip("Chromium per playwright non installato")
        pytest.fail(f"simulazione non finita (codice {r.returncode}): {r.stderr[-1500:]}")
    return {x["nome"]: x for x in json.loads(out.read_text())["scenari"]}


@salta
@pytest.mark.parametrize("nome", NOMI or ["-"])
def test_scenario(risultati, nome):
    x = risultati.get(nome)
    assert x is not None, f"scenario {nome} non eseguito"
    assert x["ok"], f"{nome}: " + " ; ".join(x["errori"])


# ================================================================== statici
def test_pagina_ha_porta_e_palco():
    html = (STATICO / "studio.html").read_text()
    for id_ in ("st-porta", "st-gio", "st-gio-frase", "st-gio-lista", "st-libere"):
        assert f'id="{id_}"' in html, id_
    assert "Tocca ovunque per iniziare" in html
    assert re.search(r'id="st-libere"[^>]*checked', html)          # ascolto sempre acceso è il modo predefinito


def test_js_storage_protetto_e_notte():
    # 21/12 riordino: la porta d'ingresso e la voce letta sono della voce classica (studio_voce_classica.js)
    js = (STATICO / "studio.js").read_text() + (STATICO / "studio_voce_classica.js").read_text()
    assert "sessionStorage" in js and re.search(r"try \{[^}]*sessionStorage", js)
    assert "/api/studio/giornata" in js
    assert re.search(r"silenzio", js)
    for ev in ("onend", "onboundary", "visibilitychange"):
        assert ev in js, ev


def test_css_blocco_jarvis_presente():
    css = (STATICO / "studio.css").read_text()
    blocco = css[css.index("/* comodo-jarvis-presente"):]
    assert "@keyframes st-entra" in blocco and "prefers-reduced-motion" in blocco
    assert ".st-porta" in blocco and ".st-gio" in blocco
