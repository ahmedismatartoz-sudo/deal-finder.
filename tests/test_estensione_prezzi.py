"""Aggiorna prezzo sui portali (12/12): coda "prezzo" per canale, stati, ricevute firmate per auto/portale/prezzo,
tentativi, esiti, ritmi (orario 8-22 di Roma, tetto al giorno per portale), gestionale e Studio ("aggiornato da solo" /
"da fare a mano" con link), paletti dell'estensione e prove JS (service worker finto e pagine finte dei portali con
Playwright). Le API girano su un Postgres vero temporaneo (tests/pg_vero), come test_gestionale_canali."""
import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timedelta, timezone

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder.web import app as A
from dealfinder.web import estensione_prezzi as EP
from dealfinder.web import gestionale as G
from dealfinder.web import gestionale_canali as GC
from tests.test_gestionale import NUOVA, auto

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EST = os.path.join(RADICE, "estensione_chrome")
UTC = timezone.utc
ADESSO = datetime(2026, 12, 12, 10, 0, tzinfo=UTC)
_PG: dict = {}


def riga(**kw):
    r = {"id": 1, "auto_id": 5, "portale": "subito", "stato": "pubblicato", "url": "https://www.subito.it/auto/golf-5.htm",
         "prezzo": 14000, "prezzo_stato": None, "prezzo_chiesto": None, "prezzo_tentativi": 0, "prezzo_motivo": None,
         "prezzo_il": None}
    r.update(kw)
    return r


def fa(minuti):
    return ADESSO - timedelta(minutes=minuti)


# ------------------------------------------------------------------ orario di lavoro (ora di Roma)
@pytest.mark.parametrize("quando, si", [
    (datetime(2026, 12, 12, 6, 59, tzinfo=UTC), False),      # 07:59 a Roma (inverno, UTC+1)
    (datetime(2026, 12, 12, 7, 0, tzinfo=UTC), True),        # 08:00
    (datetime(2026, 12, 12, 12, 0, tzinfo=UTC), True),
    (datetime(2026, 12, 12, 20, 59, tzinfo=UTC), True),      # 21:59
    (datetime(2026, 12, 12, 21, 0, tzinfo=UTC), False),      # 22:00
    (datetime(2026, 12, 12, 23, 30, tzinfo=UTC), False),
    (datetime(2026, 12, 13, 2, 0, tzinfo=UTC), False),
    (datetime(2026, 7, 12, 5, 59, tzinfo=UTC), False),       # 07:59 in estate (UTC+2)
    (datetime(2026, 7, 12, 6, 0, tzinfo=UTC), True),
    (datetime(2026, 7, 12, 19, 59, tzinfo=UTC), True),
    (datetime(2026, 7, 12, 20, 0, tzinfo=UTC), False),
    (datetime(2026, 3, 29, 6, 30, tzinfo=UTC), True),        # giorno del cambio d'ora: 08:30 CEST
    (datetime(2026, 10, 25, 6, 30, tzinfo=UTC), False),      # 07:30 CET
    (datetime(2026, 12, 12, 10, 0, tzinfo=timezone(timedelta(hours=5))), False),   # 05:00 UTC = 06:00 a Roma
    (datetime(2026, 12, 12, 13, 0, tzinfo=timezone(timedelta(hours=5))), True),    # 08:00 UTC = 09:00 a Roma
])
def test_ora_ammessa(quando, si):
    assert EP.ora_ammessa(quando) is si


def test_ora_ammessa_senza_fuso_e_orologio():
    assert EP.ora_ammessa(datetime(2026, 12, 12, 10, 0)) is True           # senza fuso = UTC
    prima = EP._orologio
    try:
        EP._orologio = lambda: datetime(2026, 12, 12, 22, 30, tzinfo=UTC)
        assert EP.ora_ammessa() is False
        EP._orologio = lambda: datetime(2026, 12, 12, 9, 30, tzinfo=UTC)
        assert EP.ora_ammessa() is True
    finally:
        EP._orologio = prima


# ------------------------------------------------------------------ ricevuta firmata (auto, portale, prezzo)
BASE_FIRMA = (1, 5, "subito", 12500, 1999999999)


@pytest.mark.parametrize("i, nuovo", [(0, 2), (1, 6), (2, "autoscout24"), (3, 12600), (4, 1999999998)])
def test_firma_cambia_con_ogni_dato(i, nuovo):
    altra = list(BASE_FIRMA)
    altra[i] = nuovo
    assert EP.firma_prezzo(*BASE_FIRMA) != EP.firma_prezzo(*altra)


def test_firma_stabile_e_diversa_da_quella_dei_canali():
    f = EP.firma_prezzo(*BASE_FIRMA)
    assert f == EP.firma_prezzo(*BASE_FIRMA) and re.fullmatch(r"[0-9a-f]{32}", f)
    assert f not in (GC.firma_canali(1, 5, "subito", 1999999999), GC.firma_canali(1, 5, "subito", 1999999999, "togli"))


# ------------------------------------------------------------------ numeri e testi
@pytest.mark.parametrize("v, atteso", [
    (12500, 12500), ("12500", 12500), (12500.0, 12500), ("12500.0", 12500), (None, None), ("", None), ("abc", None),
    (True, None), (12500.5, None), (float("nan"), None), ([1], None),
])
def test_intero(v, atteso):
    assert EP._intero(v) == atteso


@pytest.mark.parametrize("quando, minuti", [
    (None, None), ("", None), ("non una data", None),
    (fa(30), 30.0), (fa(0), 0.0), (ADESSO + timedelta(minutes=5), 0.0),
    ("2026-12-12T09:00:00+00:00", 60.0), ("2026-12-12 09:30:00+00:00", 30.0), ("2026-12-12T09:45:00", 15.0),
])
def test_minuti_da(quando, minuti):
    assert EP.minuti_da(quando, ADESSO) == minuti


@pytest.mark.parametrize("m, atteso", [
    (None, ""), ("  captcha  ", "captcha"), ("riga\nnuova\t tab", "riga nuova tab"), ("<b>x</b>", "bx/b"), ("a" * 500, "a" * 200),
])
def test_motivo_pulito(m, atteso):
    assert EP.motivo_pulito(m) == atteso


# ------------------------------------------------------------------ stato effettivo della coda
@pytest.mark.parametrize("r, prezzo_auto, venduta, atteso", [
    (None, 12500, False, None),
    (riga(stato="compilato"), 12500, False, None),                        # non pubblicato: niente da aggiornare
    (riga(stato="tolto"), 12500, False, None),
    (riga(url=None), 12500, False, None),
    (riga(prezzo=None), 12500, False, None),                              # pubblicato prima del prezzo: niente
    (riga(), None, False, None),
    (riga(), 12500, True, None),                                          # venduta: si toglie, non si aggiorna
    (riga(), 14000, False, None),                                         # stesso prezzo, mai toccato
    (riga(prezzo_stato="aggiornato"), 14000, False, "aggiornato"),
    (riga(prezzo_stato="manuale"), 14000, False, "manuale"),
    (riga(prezzo_stato="errore"), 14000, False, None),                     # prezzo rimesso com'era: niente da fare
    (riga(), 12500, False, "in_coda"),
    (riga(prezzo_stato="aggiornato", prezzo_chiesto=13000), 12500, False, "in_coda"),    # cambiato ancora
    (riga(prezzo_stato="in_corso", prezzo_chiesto=12500, prezzo_tentativi=1, prezzo_il=fa(5)), 12500, False, "in_corso"),
    (riga(prezzo_stato="in_corso", prezzo_chiesto=12500, prezzo_tentativi=1, prezzo_il=fa(20)), 12500, False, "in_corso"),
    (riga(prezzo_stato="in_corso", prezzo_chiesto=12500, prezzo_tentativi=1, prezzo_il=fa(21)), 12500, False, "in_coda"),
    (riga(prezzo_stato="in_corso", prezzo_chiesto=12500, prezzo_tentativi=3, prezzo_il=fa(25)), 12500, False, "a_mano"),
    (riga(prezzo_stato="in_corso", prezzo_chiesto=12500, prezzo_tentativi=1, prezzo_il=None), 12500, False, "in_coda"),
    (riga(prezzo_stato="in_corso", prezzo_chiesto=13000, prezzo_tentativi=1, prezzo_il=fa(1)), 12500, False, "in_coda"),
    (riga(prezzo_stato="errore", prezzo_chiesto=12500, prezzo_tentativi=1, prezzo_il=fa(10)), 12500, False, "attesa"),
    (riga(prezzo_stato="errore", prezzo_chiesto=12500, prezzo_tentativi=1, prezzo_il=fa(59)), 12500, False, "attesa"),
    (riga(prezzo_stato="errore", prezzo_chiesto=12500, prezzo_tentativi=1, prezzo_il=fa(60)), 12500, False, "in_coda"),
    (riga(prezzo_stato="errore", prezzo_chiesto=12500, prezzo_tentativi=2, prezzo_il=fa(90)), 12500, False, "in_coda"),
    (riga(prezzo_stato="errore", prezzo_chiesto=12500, prezzo_tentativi=3, prezzo_il=fa(90)), 12500, False, "a_mano"),
    (riga(prezzo_stato="errore", prezzo_chiesto=12500, prezzo_tentativi=1, prezzo_il=None), 12500, False, "in_coda"),
    (riga(prezzo_stato="a_mano", prezzo_chiesto=12500, prezzo_tentativi=1, prezzo_il=fa(5)), 12500, False, "a_mano"),
    (riga(prezzo_stato="a_mano", prezzo_chiesto=12500, prezzo_tentativi=1, prezzo_il=fa(5000)), 12500, False, "a_mano"),
    (riga(prezzo_stato="a_mano", prezzo_chiesto=12500), 11000, False, "in_coda"),          # prezzo nuovo: si riprova
    (riga(prezzo_stato="manuale"), 12500, False, "in_coda"),
    (riga(prezzo_stato="sconosciuto", prezzo_chiesto=12500), 12500, False, "in_coda"),
])
def test_stato_effettivo(r, prezzo_auto, venduta, atteso):
    assert EP.stato_effettivo(r, prezzo_auto, venduta, ADESSO) == atteso


@pytest.mark.parametrize("r, prezzo_auto, stato, da_solo, fatto, parola", [
    (riga(), 12500, "in_coda", True, False, "da solo"),
    (riga(prezzo_stato="in_corso", prezzo_chiesto=12500, prezzo_tentativi=1, prezzo_il=fa(1)), 12500, "in_corso", True, False, "adesso"),
    (riga(prezzo_stato="errore", prezzo_chiesto=12500, prezzo_tentativi=1, prezzo_il=fa(1), prezzo_motivo="pagina lenta"), 12500,
     "attesa", True, False, "pagina lenta"),
    (riga(prezzo_stato="a_mano", prezzo_chiesto=12500, prezzo_tentativi=1, prezzo_motivo="captcha"), 12500, "a_mano", False, False, "captcha"),
    (riga(prezzo_stato="aggiornato"), 14000, "aggiornato", True, True, "Aggiornato da solo"),
    (riga(prezzo_stato="manuale"), 14000, "manuale", False, True, "a mano"),
])
def test_info_prezzo(r, prezzo_auto, stato, da_solo, fatto, parola):
    i = EP.info_prezzo(r, {"prezzo": prezzo_auto, "stato": "in_vendita"}, ADESSO)
    assert (i["stato"], i["da_solo"], i["fatto"]) == (stato, da_solo, fatto)
    assert parola in i["testo"] and i["url"] == r["url"] and i["prezzo"] == prezzo_auto and i["sul_portale"] == r["prezzo"]


def test_info_prezzo_niente_e_venduta():
    assert EP.info_prezzo(riga(), {"prezzo": 14000, "stato": "in_vendita"}, ADESSO) is None
    assert EP.info_prezzo(riga(), {"prezzo": 12500, "stato": "venduta"}, ADESSO) is None
    assert EP.info_prezzo(riga(prezzo_motivo="vecchio"), {"prezzo": 12500, "stato": "in_vendita"}, ADESSO)["motivo"] is None


# ------------------------------------------------------------------ scelta della coda (tetto per portale)
def _coda(portale, n, **kw):
    return [riga(id=i, auto_id=100 + i, portale=portale, prezzo_auto=12500, stato_auto="in_vendita", **kw) for i in range(n)]


@pytest.mark.parametrize("righe, fatti, massimo, attesi", [
    (_coda("subito", 3), {}, 12, 3),
    (_coda("subito", 3), {"subito": 14}, 12, 1),                       # tetto 15: ne resta uno
    (_coda("subito", 3), {"subito": 15}, 12, 0),
    (_coda("facebook", 10), {}, 12, 6),                                # Facebook: tetto 6
    (_coda("autoscout24", 30), {}, 12, 12),                            # massimo per lettura
    (_coda("subito", 2) + _coda("autoscout24", 2), {"subito": 15}, 12, 2),
    (_coda("ebay", 3), {}, 12, 0),                                     # portale sconosciuto
    ([{**r, "stato_auto": "venduta"} for r in _coda("subito", 2)], {}, 12, 0),
    (_coda("subito", 2, prezzo_stato="a_mano", prezzo_chiesto=12500), {}, 12, 0),
    (_coda("subito", 2, prezzo_stato="in_corso", prezzo_chiesto=12500, prezzo_tentativi=1, prezzo_il=fa(1)), {}, 12, 0),
    (_coda("subito", 2, prezzo_stato="errore", prezzo_chiesto=12500, prezzo_tentativi=1, prezzo_il=fa(120)), {}, 12, 2),
])
def test_scegli_coda(righe, fatti, massimo, attesi):
    assert len(EP.scegli_coda(righe, fatti, ADESSO, massimo)) == attesi


def test_tetti_ragionevoli():
    assert set(EP.TETTO_GIORNO) == set(GC.PORTALI)
    assert all(1 <= n <= 25 for n in EP.TETTO_GIORNO.values()) and EP.TETTO_GIORNO["facebook"] <= 8
    assert (EP.ORA_INIZIO, EP.ORA_FINE) == (8, 22) and EP.TENTATIVI_MAX == 3


# ------------------------------------------------------------------ stato dei canali nel gestionale
def test_stato_canali_con_prezzo():
    a = auto(prezzo=12500)
    righe = {"subito": riga(), "autoscout24": riga(portale="autoscout24", url="https://www.autoscout24.it/annunci/y",
                                                   prezzo_stato="a_mano", prezzo_chiesto=12500, prezzo_motivo="captcha"),
             "facebook": riga(portale="facebook", url="https://www.facebook.com/marketplace/item/1", prezzo=12500,
                              prezzo_stato="aggiornato", aggiornato_il=None)}
    st = GC.stato_canali(a, righe, True)
    assert st["subito"]["stato"] == "da_aggiornare" and st["subito"]["prezzo"]["stato"] == "in_coda"
    assert st["autoscout24"]["prezzo"]["stato"] == "a_mano" and "captcha" in st["autoscout24"]["prezzo"]["testo"]
    assert st["facebook"]["stato"] == "pubblicato" and st["facebook"]["prezzo"]["testo"] == "Aggiornato da solo"
    assert "prezzo" not in st["automobile"] and "prezzo" not in st["google"]


def test_stato_canali_senza_colonne_nuove_e_venduta():
    vecchia = {"stato": "pubblicato", "prezzo": 14000, "url": "https://www.subito.it/auto/x.htm", "aggiornato_il": None}
    st = GC.stato_canali(auto(prezzo=14000), {"subito": vecchia}, True)
    assert st["subito"] == {"stato": "pubblicato", "url": vecchia["url"], "aggiornato_il": None}
    v = GC.stato_canali(auto(prezzo=12500, stato="venduta"), {"subito": riga()}, False)
    assert v["subito"]["stato"] == "da_togliere" and "prezzo" not in v["subito"]


@pytest.mark.parametrize("portali, frase", [
    ([], ""),
    ([{"nome": "Subito", "stato": "da_solo"}], "Sui portali: si aggiorna da solo su Subito."),
    ([{"nome": "Subito", "stato": "da_solo"}, {"nome": "Facebook Marketplace", "stato": "a_mano"}],
     "Sui portali: si aggiorna da solo su Subito; da fare a mano su Facebook Marketplace (link sullo schermo)."),
    ([{"nome": "Subito", "stato": "fatto"}], ""),
])
def test_frase_portali(portali, frase):
    assert EP.frase_portali(portali) == frase


def test_link_studio_per_gli_annunci_a_mano():
    from dealfinder.web import studio_cervello as C
    out = {"ok": True, "portali": [{"nome": "Subito", "stato": "da_solo"},
                                   {"nome": "AutoScout24", "stato": "a_mano", "apri": "https://www.autoscout24.it/annunci/x"},
                                   {"nome": "Finto", "stato": "a_mano", "apri": "javascript:alert(1)"}]}
    assert C.link_da(out) == [{"tipo": "apri", "url": "https://www.autoscout24.it/annunci/x", "testo": "AutoScout24"}]
    frase = C.frase_esito("cambia_prezzo", {**out, "auto": "Volkswagen Golf", "adesso": 12500})
    assert frase.startswith("Fatto: Volkswagen Golf adesso a") and "da fare a mano su AutoScout24, Finto" in frase
    assert C.frase_esito("cambia_prezzo", {"ok": True, "auto": "Golf", "adesso": 12500}).endswith("a 12.500 €.") or \
        "Sui portali" not in C.frase_esito("cambia_prezzo", {"ok": True, "auto": "Golf", "adesso": 12500})


# ------------------------------------------------------------------ estensione: file e paletti
def _js(nome):
    return open(os.path.join(EST, nome), encoding="utf-8").read()


def test_versione_dell_estensione_alzata():
    man = json.load(open(os.path.join(EST, "manifest.json"), encoding="utf-8"))
    assert man["version"] == "1.4.4" and 'versione: "1.4.4"' in _js("config.js")          # 1.4.0: zero passi
    assert tuple(map(int, man["version"].split("."))) > (1, 0, 0)
    assert set(man["permissions"]) <= {"storage", "scripting", "alarms", "notifications", "debugger", "tabGroups"}   # 1.4.0: debugger (clic veri di Jarvis)
    assert [h for h in man["host_permissions"] if "facebook" in h] == ["https://www.facebook.com/marketplace/*"]


def test_service_worker_usa_ritmi_e_prezzo():
    bg = _js("background.js")
    assert 'importScripts("config.js", "lib/ritmo.js"' in bg
    assert '"lib/prezzo.js"' in bg and "/api/gestionale/estensione/prezzi?k=" in bg
    assert "R.oraAmmessa" in bg and "R.tettoRaggiunto" in bg and "R.pausaUmana" in bg and "prezzoInCorso" in bg
    assert '"inizio"' in bg                                  # il gestionale ricontrolla prima di aprire


@pytest.mark.parametrize("parola", ["pubblica", "elimina", "paga", "promuovi", "evidenza", "löschen", "publish", "€"])
def test_prezzo_js_non_preme_pulsanti_vietati(parola):
    js = _js("lib/prezzo.js")
    m = re.search(r"const MAI = /(.+)/i;", js)
    assert m and re.search(m.group(1).replace("\\b", r"\b"), parola, re.I), parola


def test_prezzo_js_si_ferma_con_captcha_e_accesso():
    js = _js("lib/prezzo.js")
    assert "recaptcha" in js and "hcaptcha" in js and "intervento" in js and "accesso_url" in js
    for vietato in ("password", "document.cookie", "eval(", "new Function", "XMLHttpRequest"):
        assert vietato not in js and vietato not in _js("lib/ritmo.js")
    cfg = _js("config.js")
    assert cfg.count("prezzo: {tetto:") == 6 and "non sono un robot" in cfg


def test_zip_contiene_i_file_nuovi():
    import importlib.util
    spec = importlib.util.spec_from_file_location("crea_zip_prova", os.path.join(EST, "crea_zip.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    nomi = mod.file_da_mettere()
    assert "lib/prezzo.js" in nomi and "lib/ritmo.js" in nomi
    assert not any(n.startswith("prove/") for n in nomi)


def test_istruzioni_per_il_commerciante():
    guida = _js("guida.html")
    assert "Cambi il prezzo?" in guida and "22 alle 8" in guida and "Riprova" in guida
    readme = _js("README.md")
    assert "aggiorna prezzo" in readme.lower() and "1.1.0" in readme
    assert "prezzi-auto" in _js("opzioni.html") and "prezzi_auto" in _js("opzioni.js")


def test_gestionale_e_studio_mostrano_da_solo_o_a_mano():
    js = open(os.path.join(RADICE, "dealfinder", "web", "static", "scovo", "gestionale_canali.js"), encoding="utf-8").read()
    assert "gsc-riprova" in js and "prezzo_riprova" in js and "Da fare a mano" in js and "Si aggiorna da solo" in js
    st = open(os.path.join(RADICE, "dealfinder", "web", "static", "scovo", "studio.js"), encoding="utf-8").read()
    assert "portaliPrezzo" in st and "Aggiorna a mano su" in st


def _node_con_playwright():
    if not shutil.which("node"):
        return False
    r = subprocess.run(["node", "-e", "require('playwright')"], cwd=RADICE, capture_output=True)
    return r.returncode == 0


def test_js_service_worker_ritmi():
    """background.js con chrome, orologio e gestionale finti: notte, uno alla volta, pausa, tetto, esiti."""
    if not shutil.which("node"):
        pytest.skip("node non c'è")
    r = subprocess.run(["node", os.path.join(EST, "prove", "prova_prezzi_sw.js")], cwd=RADICE, capture_output=True,
                       text=True, timeout=120)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-2000:]
    assert ", 0 non tornano" in r.stdout


def test_js_pagine_finte_dei_portali():
    """lib/prezzo.js sulle pagine finte dei 6 portali (Playwright, chromium.launch()): campo trovato, prezzo cambiato,
    salvataggio verificato; stop con captcha, accesso, annuncio sbagliato, errore, solo «Pubblica»."""
    if not _node_con_playwright():
        pytest.skip("node o playwright non ci sono")
    r = subprocess.run(["node", os.path.join(EST, "prove", "prova_prezzi.js")], cwd=RADICE, capture_output=True,
                       text=True, timeout=900)
    assert r.returncode == 0, r.stdout[-4000:] + r.stderr[-2000:]
    assert ", 0 non tornano" in r.stdout


# ------------------------------------------------------------------ API sul Postgres vero
def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("estensione_prezzi_prova")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('Rossi', 'rossi@example.it'), ('Bianchi', 'b@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)                 # 12/12: tutte le migrazioni di gestionale e Studio (074-084)
            pg_vero.migra(db, "084_estensione_prezzi.sql")             # idempotente
        _PG["db"] = db
    return _PG["db"]


@pytest.fixture()
def pg():
    db = _db()
    if db is None:
        pytest.skip("Postgres vero non disponibile")
    for t in ("gestionale_prezzi_portali", "gestionale_estensione", "gestionale_auto", "gestionale_saloni", "gestionale_uso"):
        db.execute(f"DELETE FROM {t}")
    prima = (A.connect, A.current_user, EP._orologio)
    A.connect = lambda: db
    EP._orologio = lambda: datetime.now(UTC).replace(hour=10, minute=0)          # di giorno (Roma)
    stato = {"chi": 1, "accesso": True}

    def utente(r, admin=False):
        if not stato["accesso"]:
            raise A.HTTPError(401, "Accesso richiesto")
        return {"id": stato["chi"], "role": "commerciante"}
    A.current_user = utente
    app = Starlette(routes=list(G.ROTTE) + list(GC.ROTTE), exception_handlers={A.HTTPError: A.http_error})
    yield {"db": db, "c": TestClient(app), "stato": stato}
    A.connect, A.current_user, EP._orologio = prima


def _pubblicata(c, portali=("subito", "autoscout24"), prezzo=None):
    aid = c.post("/api/gestionale/auto", json=NUOVA).json()["auto"]["id"]
    rit = c.get(f"/api/gestionale/auto/{aid}/scheda_portale?portali={','.join(portali)}").json()["scheda"]["ritorno"]
    link = {"subito": "https://www.subito.it/auto/golf-{}.htm", "autoscout24": "https://www.autoscout24.it/annunci/golf-{}",
            "facebook": "https://www.facebook.com/marketplace/item/{}", "automobile": "https://www.automobile.it/golf/{}",
            "autosupermarket": "https://www.autosupermarket.it/golf/{}", "mobilede": "https://suchen.mobile.de/details.html?id={}"}
    for p in portali:
        r = c.post(rit["url"], json={"portale": p, "stato": "pubblicato", "url": link[p].format(aid), "firma": rit["firme"][p],
                                     "scade": rit["scade"]})
        assert r.status_code == 200, r.text
    if prezzo:
        assert c.put(f"/api/gestionale/auto/{aid}", json={"prezzo": prezzo}).status_code == 200
    return aid


def _chiave(c):
    return c.get("/api/gestionale").json()["estensione"]["chiave"]


def _coda(c, k=None):
    r = c.get("/api/gestionale/estensione/prezzi?k=" + (k or _chiave(c)) + "&v=1.1.0")
    assert r.status_code == 200, r.text
    return r.json()


def _manda(c, v, esito, **kw):
    corpo = {k: v[k] for k in ("auto_id", "portale", "prezzo", "firma", "scade")}
    corpo.update(esito=esito, **kw)
    return c.post(v["ritorno"], json=corpo)


def _canale(c, aid, p):
    a = next(x for x in c.get("/api/gestionale").json()["auto"] if x["id"] == aid)
    return a["canali"][p]


def test_api_chiave_obbligatoria(pg):
    c = pg["c"]
    assert c.get("/api/gestionale/estensione/prezzi").status_code == 401
    assert c.get("/api/gestionale/estensione/prezzi?k=1.9999999999." + "0" * 32).status_code == 401
    assert c.post("/api/gestionale/estensione/prezzo", json={"portale": "subito", "esito": "inizio", "auto_id": 1,
                                                             "prezzo": 12500, "firma": "x", "scade": 1}).status_code == 403


def test_api_niente_in_coda_se_il_prezzo_non_cambia(pg):
    c = pg["c"]
    aid = _pubblicata(c)
    q = _coda(c)
    assert q["annunci"] == [] and q["pausa"] is None and q["ore"] == [8, 22] and q["tetto"]["subito"] == 15
    assert _canale(c, aid, "subito") == {"stato": "pubblicato", "url": f"https://www.subito.it/auto/golf-{aid}.htm",
                                         "aggiornato_il": _canale(c, aid, "subito")["aggiornato_il"]}
    assert pg["db"].execute("SELECT versione FROM gestionale_estensione WHERE dealer_id=1").fetchone()["versione"] == "1.1.0"


def test_api_prezzo_cambiato_aggiornato_da_solo(pg):
    c, db = pg["c"], pg["db"]
    aid = _pubblicata(c, prezzo=12500)
    ch = _canale(c, aid, "subito")
    assert ch["stato"] == "da_aggiornare" and ch["prezzo"]["stato"] == "in_coda" and ch["prezzo"]["da_solo"]
    q = _coda(c)
    assert sorted(v["portale"] for v in q["annunci"]) == ["autoscout24", "subito"]
    v = next(x for x in q["annunci"] if x["portale"] == "subito")
    assert (v["auto_id"], v["prezzo"], v["prezzo_prima"], v["ritorno"]) == (aid, 12500, 14000, "/api/gestionale/estensione/prezzo")
    assert v["url"].startswith("https://www.subito.it/") and v["titolo"] and re.fullmatch(r"[0-9a-f]{32}", v["firma"])
    assert "targa" not in json.dumps(q).lower() and "FZ123AB" not in json.dumps(q)
    pg["stato"]["accesso"] = False                         # l'estensione non ha il token: solo la ricevuta
    r = _manda(c, v, "inizio")
    assert r.status_code == 200 and r.json() == {"ok": True, "prezzo_prima": 14000, "tentativo": 1}
    assert _manda(c, v, "inizio").status_code == 409                    # già in corso: non due volte
    r = _manda(c, v, "aggiornato", visto=12500)
    assert r.status_code == 200 and r.json()["prezzo"]["stato"] == "aggiornato"
    pg["stato"]["accesso"] = True
    ch = _canale(c, aid, "subito")
    assert ch["stato"] == "pubblicato" and ch["prezzo"]["testo"] == "Aggiornato da solo" and ch["prezzo"]["fatto"]
    assert _canale(c, aid, "autoscout24")["stato"] == "da_aggiornare"
    assert [x["portale"] for x in _coda(c)["annunci"]] == ["autoscout24"]
    log = db.execute("SELECT esito FROM gestionale_prezzi_portali WHERE auto_id=%s ORDER BY id", (aid,)).fetchall()
    assert [x["esito"] for x in log] == ["inizio", "aggiornato"]
    tot = c.get("/api/gestionale").json()["estensione"]["prezzi"]
    assert tot["per_portale"]["subito"]["aggiornato"] == 1 and tot["per_portale"]["autoscout24"]["in_coda"] == 1
    assert _manda(c, v, "aggiornato").status_code == 409                # già finito


@pytest.mark.parametrize("cambia, codice", [
    ({"prezzo": 12600}, 403), ({"portale": "autoscout24"}, 403), ({"scade": 1}, 403), ({"firma": "0" * 32}, 403),
    ({"firma": ""}, 403), ({"portale": "ebay"}, 400), ({"esito": "pubblicato"}, 400), ({"prezzo": "molto"}, 400),
    ({"prezzo": 50}, 400), ({"auto_id": 0}, 400),
])
def test_api_ricevuta_non_valida(pg, cambia, codice):
    c = pg["c"]
    _pubblicata(c, portali=("subito",), prezzo=12500)
    v = _coda(c)["annunci"][0]
    corpo = {k: v[k] for k in ("auto_id", "portale", "prezzo", "firma", "scade")}
    corpo.update(esito="inizio")
    corpo.update(cambia)
    assert c.post(v["ritorno"], json=corpo).status_code == codice


def test_api_ricevuta_di_un_altro_commerciante(pg):
    c = pg["c"]
    aid = _pubblicata(c, portali=("subito",), prezzo=12500)
    v = _coda(c)["annunci"][0]
    sbagliata = {**v, "firma": EP.firma_prezzo(2, aid, "subito", 12500, v["scade"])}
    assert _manda(c, sbagliata, "inizio").status_code == 403
    pg["stato"]["chi"] = 2
    assert c.post(f"/api/gestionale/auto/{aid}/prezzo_riprova", json={}).status_code == 404     # auto di un altro
    assert _coda(c)["annunci"] == []                                    # la coda del commerciante 2 è vuota


def test_api_esito_senza_inizio(pg):
    c = pg["c"]
    _pubblicata(c, portali=("subito",), prezzo=12500)
    v = _coda(c)["annunci"][0]
    for e in ("aggiornato", "errore", "intervento"):
        assert _manda(c, v, e).status_code == 409


def test_api_errori_tentativi_poi_a_mano_e_riprova(pg):
    c, db = pg["c"], pg["db"]
    aid = _pubblicata(c, portali=("subito",), prezzo=12500)
    for n in (1, 2, 3):
        v = _coda(c)["annunci"][0]
        r = _manda(c, v, "inizio")
        assert r.json()["tentativo"] == n
        r = _manda(c, v, "errore", motivo="il portale non ha risposto in tempo")
        assert r.status_code == 200
        if n < 3:
            assert r.json()["prezzo"]["stato"] == "attesa" and "in tempo" in r.json()["prezzo"]["testo"]
            assert _coda(c)["annunci"] == []                            # si riprova dopo un'ora
            db.execute("UPDATE gestionale_canali SET prezzo_il = now() - interval '61 minutes' WHERE auto_id=%s", (aid,))
    ch = _canale(c, aid, "subito")
    assert ch["prezzo"]["stato"] == "a_mano" and "3 tentativi" in ch["prezzo"]["testo"]
    assert ch["prezzo"]["url"] == f"https://www.subito.it/auto/golf-{aid}.htm" and not ch["prezzo"]["da_solo"]
    assert _coda(c)["annunci"] == []
    r = c.post(f"/api/gestionale/auto/{aid}/prezzo_riprova", json={"portale": "subito"})
    assert r.status_code == 200 and r.json()["canali"]["subito"]["prezzo"]["stato"] == "in_coda"
    v = _coda(c)["annunci"][0]
    assert _manda(c, v, "inizio").json()["tentativo"] == 1              # tentativi azzerati


def test_api_intervento_subito_a_mano(pg):
    c = pg["c"]
    aid = _pubblicata(c, portali=("subito", "autoscout24"), prezzo=12500)
    v = next(x for x in _coda(c)["annunci"] if x["portale"] == "autoscout24")
    _manda(c, v, "inizio")
    r = _manda(c, v, "intervento", motivo="il portale chiede una verifica anti-robot (captcha)")
    assert r.json()["prezzo"]["stato"] == "a_mano"
    ch = _canale(c, aid, "autoscout24")
    assert "captcha" in ch["prezzo"]["testo"] and ch["stato"] == "da_aggiornare"
    assert [x["portale"] for x in _coda(c)["annunci"]] == ["subito"]
    assert c.post(f"/api/gestionale/auto/{aid}/prezzo_riprova", json={"portale": "ebay"}).status_code == 400
    assert c.post(f"/api/gestionale/auto/{aid}/prezzo_riprova", json={}).status_code == 200      # tutti i portali
    assert sorted(x["portale"] for x in _coda(c)["annunci"]) == ["autoscout24", "subito"]


def test_api_intervento_motivo_vuoto(pg):
    c = pg["c"]
    aid = _pubblicata(c, portali=("subito",), prezzo=12500)
    v = _coda(c)["annunci"][0]
    _manda(c, v, "inizio")
    _manda(c, v, "intervento")
    assert "serve il tuo intervento" in _canale(c, aid, "subito")["prezzo"]["testo"]


def test_api_prezzo_visto_diverso_e_errore(pg):
    c = pg["c"]
    aid = _pubblicata(c, portali=("subito",), prezzo=12500)
    v = _coda(c)["annunci"][0]
    _manda(c, v, "inizio")
    r = _manda(c, v, "aggiornato", visto=14000)
    assert r.json()["prezzo"]["stato"] == "attesa" and "14000" in r.json()["prezzo"]["testo"]
    assert _canale(c, aid, "subito")["stato"] == "da_aggiornare"


def test_api_prezzo_cambiato_di_nuovo_durante_l_aggiornamento(pg):
    c = pg["c"]
    aid = _pubblicata(c, portali=("subito",), prezzo=12500)
    v = _coda(c)["annunci"][0]
    _manda(c, v, "inizio")
    c.put(f"/api/gestionale/auto/{aid}", json={"prezzo": 11900})
    assert _canale(c, aid, "subito")["prezzo"]["stato"] == "in_coda"          # prezzo nuovo: si ricomincia
    assert _manda(c, v, "aggiornato", visto=12500).status_code == 200          # il portale ora mostra 12.500
    ch = _canale(c, aid, "subito")
    assert ch["stato"] == "da_aggiornare" and ch["prezzo"]["sul_portale"] == 12500 and ch["prezzo"]["prezzo"] == 11900
    nuovi = _coda(c)["annunci"]
    assert [(x["prezzo"], x["prezzo_prima"]) for x in nuovi] == [(11900, 12500)]
    assert _manda(c, v, "inizio").status_code == 409                    # la ricevuta del 12.500 non vale più


def test_api_inizio_con_prezzo_vecchio(pg):
    c = pg["c"]
    aid = _pubblicata(c, portali=("subito",), prezzo=12500)
    v = _coda(c)["annunci"][0]
    c.put(f"/api/gestionale/auto/{aid}", json={"prezzo": 11900})
    r = _manda(c, v, "inizio")
    assert r.status_code == 409 and "cambiato" in r.json()["error"]


def test_api_prezzo_rimesso_com_era(pg):
    c = pg["c"]
    aid = _pubblicata(c, portali=("subito",), prezzo=12500)
    v = _coda(c)["annunci"][0]
    c.put(f"/api/gestionale/auto/{aid}", json={"prezzo": 14000})
    assert _canale(c, aid, "subito")["stato"] == "pubblicato" and _coda(c)["annunci"] == []
    assert _manda(c, v, "inizio").status_code == 409


def test_api_notte_niente(pg):
    c = pg["c"]
    _pubblicata(c, portali=("subito",), prezzo=12500)
    v = _coda(c)["annunci"][0]
    EP._orologio = lambda: datetime(2026, 12, 12, 22, 15, tzinfo=UTC)          # 23:15 a Roma
    q = _coda(c)
    assert q["annunci"] == [] and q["pausa"] == "notte"
    r = _manda(c, v, "inizio")
    assert r.status_code == 423 and "22" in r.json()["error"]
    EP._orologio = lambda: datetime(2026, 12, 12, 6, 30, tzinfo=UTC)           # 07:30 a Roma
    assert _coda(c)["pausa"] == "notte"
    EP._orologio = lambda: datetime(2026, 12, 12, 7, 5, tzinfo=UTC)            # 08:05
    assert len(_coda(c)["annunci"]) == 1


def test_api_tetto_del_giorno(pg):
    c, db = pg["c"], pg["db"]
    aid = _pubblicata(c, portali=("facebook", "subito"), prezzo=12500)
    for _ in range(EP.TETTO_GIORNO["facebook"]):
        EP._registra(db, 1, aid, "facebook", 13000, "inizio")
    q = _coda(c)
    assert [x["portale"] for x in q["annunci"]] == ["subito"] and q["fatti_oggi"]["facebook"] == 6
    db.execute("UPDATE gestionale_prezzi_portali SET creato = now() - interval '2 days'")      # giorni passati: non contano
    assert sorted(x["portale"] for x in _coda(c)["annunci"]) == ["facebook", "subito"]
    v = next(x for x in _coda(c)["annunci"] if x["portale"] == "facebook")
    for _ in range(EP.TETTO_GIORNO["facebook"]):
        EP._registra(db, 1, aid, "facebook", 13000, "inizio")
    r = _manda(c, v, "inizio")
    assert r.status_code == 429 and "domani" in r.json()["error"]
    q = _coda(c)
    assert [x["portale"] for x in q["annunci"]] == ["subito"]


def test_api_tetto_pausa_quando_tutto_al_tetto(pg):
    c, db = pg["c"], pg["db"]
    aid = _pubblicata(c, portali=("facebook",), prezzo=12500)
    for _ in range(EP.TETTO_GIORNO["facebook"]):
        EP._registra(db, 1, aid, "facebook", 13000, "inizio")
    q = _coda(c)
    assert q["annunci"] == [] and q["pausa"] == "tetto"


def test_api_venduta_non_si_aggiorna(pg):
    c = pg["c"]
    aid = _pubblicata(c, portali=("subito",), prezzo=12500)
    v = _coda(c)["annunci"][0]
    c.post(f"/api/gestionale/auto/{aid}/venduta")
    assert _coda(c)["annunci"] == []
    assert _manda(c, v, "inizio").status_code == 409
    assert "prezzo" not in _canale(c, aid, "subito")


def test_api_tolto_non_si_aggiorna(pg):
    c = pg["c"]
    aid = _pubblicata(c, portali=("subito",), prezzo=12500)
    v = _coda(c)["annunci"][0]
    assert c.post(f"/api/gestionale/auto/{aid}/canali", json={"portale": "subito", "stato": "tolto"}).status_code == 200
    assert _coda(c)["annunci"] == []
    r = _manda(c, v, "inizio")
    assert r.status_code == 409 and "pubblicato" in r.json()["error"]


def test_api_aggiornato_a_mano_dal_gestionale(pg):
    c = pg["c"]
    aid = _pubblicata(c, portali=("subito",), prezzo=12500)
    v = _coda(c)["annunci"][0]
    _manda(c, v, "inizio")
    _manda(c, v, "intervento", motivo="captcha")
    r = c.post(f"/api/gestionale/auto/{aid}/canali", json={"portale": "subito", "stato": "aggiornato"})
    assert r.status_code == 200 and r.json()["canali"]["subito"]["stato"] == "pubblicato"
    assert r.json()["canali"]["subito"]["prezzo"]["stato"] == "manuale"
    assert _coda(c)["annunci"] == []
    c.put(f"/api/gestionale/auto/{aid}", json={"prezzo": 11000})                   # di nuovo: torna in coda
    assert _canale(c, aid, "subito")["prezzo"]["stato"] == "in_coda"


def test_api_ripubblicato_azzera_la_coda(pg):
    c, db = pg["c"], pg["db"]
    aid = _pubblicata(c, portali=("subito",), prezzo=12500)
    v = _coda(c)["annunci"][0]
    _manda(c, v, "inizio")
    _manda(c, v, "intervento", motivo="captcha")
    r = c.post(f"/api/gestionale/auto/{aid}/canali", json={"portale": "subito", "stato": "pubblicato",
                                                            "url": "https://www.subito.it/auto/golf-nuovo-1.htm"})
    assert r.status_code == 200 and r.json()["canali"]["subito"]["stato"] == "pubblicato"
    assert "prezzo" not in r.json()["canali"]["subito"]
    x = db.execute("SELECT prezzo, prezzo_stato, prezzo_tentativi FROM gestionale_canali WHERE auto_id=%s", (aid,)).fetchone()
    assert x == {"prezzo": 12500, "prezzo_stato": None, "prezzo_tentativi": 0}


def test_api_solo_annunci_pubblicati_con_link(pg):
    c = pg["c"]
    aid = c.post("/api/gestionale/auto", json=NUOVA).json()["auto"]["id"]
    rit = c.get(f"/api/gestionale/auto/{aid}/scheda_portale?portali=subito").json()["scheda"]["ritorno"]
    c.post(rit["url"], json={"portale": "subito", "stato": "compilato", "firma": rit["firme"]["subito"], "scade": rit["scade"]})
    c.put(f"/api/gestionale/auto/{aid}", json={"prezzo": 12500})
    assert _coda(c)["annunci"] == []                                     # compilato, non pubblicato
    assert _canale(c, aid, "subito")["stato"] == "compilato"


def test_api_in_corso_scaduto_torna_in_coda(pg):
    c, db = pg["c"], pg["db"]
    aid = _pubblicata(c, portali=("subito",), prezzo=12500)
    v = _coda(c)["annunci"][0]
    _manda(c, v, "inizio")
    assert _coda(c)["annunci"] == [] and _canale(c, aid, "subito")["prezzo"]["stato"] == "in_corso"
    db.execute("UPDATE gestionale_canali SET prezzo_il = now() - interval '25 minutes' WHERE auto_id=%s", (aid,))
    v2 = _coda(c)["annunci"][0]
    assert _manda(c, v2, "inizio").json()["tentativo"] == 2


def test_api_coda_di_tanti_annunci_massimo(pg):
    c, db = pg["c"], pg["db"]
    aid = _pubblicata(c, portali=("subito", "autoscout24", "facebook", "automobile", "autosupermarket", "mobilede"), prezzo=12500)
    q = _coda(c)
    assert len(q["annunci"]) == 6 and len({x["firma"] for x in q["annunci"]}) == 6
    assert all(GC.url_annuncio_ammesso(x["portale"], x["url"]) or "127.0.0.1" in x["url"] for x in q["annunci"])
    _ = aid, db


# ------------------------------------------------------------------ Studio: cambia_prezzo e stock
def test_studio_cambia_prezzo_dice_portale_per_portale(pg):
    from dealfinder.web import studio_cervello as C
    from dealfinder.web import studio_dati as D
    c, db = pg["c"], pg["db"]
    aid = _pubblicata(c, portali=("subito", "facebook"))
    out = D.cambia_prezzo(db, 1, {"id": aid, "prezzo": 12900})
    # estensione mai vista: tutto a mano, con i link
    assert [(p["portale"], p["stato"]) for p in out["portali"]] == [("facebook", "a_mano"), ("subito", "a_mano")]
    assert all(p["apri"].startswith("https://") for p in out["portali"]) and "estensione non attiva" in out["portali"][0]["testo"]
    _coda(c)                                                             # l'estensione legge la coda: attiva
    out = D.cambia_prezzo(db, 1, {"id": aid, "prezzo": 12800})
    assert [p["stato"] for p in out["portali"]] == ["da_solo", "da_solo"] and "apri" not in out["portali"][0]
    assert out["nota"] == "Sui portali: si aggiorna da solo su Facebook Marketplace, Subito."
    assert "si aggiorna da solo su Facebook Marketplace, Subito" in C.frase_esito("cambia_prezzo", out)
    # un portale chiede intervento: in Studio "a mano" con il link
    v = next(x for x in _coda(c)["annunci"] if x["portale"] == "facebook")
    _manda(c, v, "inizio")
    _manda(c, v, "intervento", motivo="captcha")
    st = D.stock(db, 1, {})
    a = next(x for x in st["auto"] if x["id"] == aid)
    fb = next(p for p in a["portali"] if p["portale"] == "facebook")
    assert fb["stato"] == "a_mano" and fb["apri"].startswith("https://www.facebook.com/") and "captcha" in fb["testo"]
    sb = next(p for p in a["portali"] if p["portale"] == "subito")
    assert sb["stato"] == "in_coda" and "da solo" in sb["testo"]
    assert C.link_da({"x": a["portali"]}) == [{"tipo": "apri", "url": fb["apri"], "testo": "Facebook Marketplace"}]


def test_studio_senza_portali_nessuna_nota(pg):
    from dealfinder.web import studio_dati as D
    c, db = pg["c"], pg["db"]
    aid = c.post("/api/gestionale/auto", json=NUOVA).json()["auto"]["id"]
    out = D.cambia_prezzo(db, 1, {"id": aid, "prezzo": 12900})
    assert "portali" not in out and "nota" not in out and out["adesso"] == 12900
    assert "portali" not in next(x for x in D.stock(db, 1, {})["auto"] if x["id"] == aid)


def test_esito_studio_con_portali():
    from dealfinder.web import studio_cervello as C
    out = {"ok": True, "auto": "Volkswagen Golf", "adesso": 12500,
           "portali": [{"nome": "Subito", "stato": "da_solo"}, {"nome": "Facebook Marketplace", "stato": "a_mano"},
                       {"nome": "AutoScout24", "stato": "fatto"}]}
    f = C.frase_esito("cambia_prezzo", out)
    assert "Sui portali: si aggiorna da solo su Subito; da fare a mano su Facebook Marketplace (link sullo schermo)." in f
    assert "AutoScout24" not in f


def test_migrazione_idempotente_e_colonne(pg):
    from tests import pg_vero
    db = pg["db"]
    pg_vero.migra(db, "084_estensione_prezzi.sql")
    assert EP.colonne_pronte(db)
    cols = {r["column_name"] for r in db.execute("SELECT column_name FROM information_schema.columns "
                                                 "WHERE table_name='gestionale_canali'").fetchall()}
    assert {"prezzo_stato", "prezzo_chiesto", "prezzo_tentativi", "prezzo_motivo", "prezzo_il"} <= cols


def test_import_senza_giro_circolare():
    """Studio (stock, cambia_prezzo) importa estensione_prezzi prima di gestionale_canali: deve funzionare in tutti e due
    gli ordini e le rotte dei prezzi devono stare una volta sola tra quelle dei canali."""
    import subprocess
    import sys as _sys
    for primo, secondo in (("estensione_prezzi", "gestionale_canali"), ("gestionale_canali", "estensione_prezzi")):
        r = subprocess.run([_sys.executable, "-c",
                            f"from dealfinder.web import {primo}, {secondo}\n"
                            "from dealfinder.web import gestionale_canali as GC\n"
                            "p = [getattr(x, 'path', '') for x in GC.ROTTE]\n"
                            "assert p.count('/api/gestionale/estensione/prezzi') == 1, p\n"],
                           capture_output=True, text=True, timeout=120)
        assert r.returncode == 0, (primo, r.stderr[-800:])
