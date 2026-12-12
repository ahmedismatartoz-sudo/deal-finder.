"""Skovo Studio, modulo "prezzi" (12/12): piano dei prezzi, una sola conferma, coda dei portali come il gestionale,
annullamento entro 10 minuti, controllo del mattino, isolamento tra saloni, simulazioni di 3 mesi di stock.

Calcolo senza database; il resto con Postgres vero (tests/pg_vero): se non c'è, quei test non fanno nulla."""
from __future__ import annotations

import json
import random
import types
from datetime import date, datetime, timedelta

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder.web import app as A
from dealfinder.web import gestionale_canali as GC
from dealfinder.web import studio_api as SA
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_moduli as M
from dealfinder.web import studio_prezzi as P

P.AGGIORNA_MERCATO = False             # niente confronti dal database del sito nei test
REG = {"margine_min": 500, "max_ribasso_pct": 10, "mattina": True}
_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_prezzi_prova")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra(db, "066_gestionale.sql", "067_gestionale_canali.sql", "068_gestionale_inserimento.sql",
                          "070_gestionale_comprata.sql", "071_gestionale_annunci_rata.sql", "072_gestionale_pratica.sql",
                          "073_foto_risparmio.sql", "074_studio.sql", "075_studio_venduta_a.sql", "077_studio_prezzi.sql")
            pg_vero.migra(db, "077_studio_prezzi.sql")               # idempotente
        _PG["db"] = db
    return _PG["db"]


def _pulisci(db):
    for t in ("studio_prezzi_piani", "studio_prezzi_regole", "studio_avvisi", "studio_azioni", "studio_conversazioni",
              "studio_righe", "studio_lavori", "gestionale_canali", "gestionale_foto", "gestionale_auto"):
        db.execute(f"DELETE FROM {t}")


def _mercato(m, fonte="commercianti", n=12):
    return json.dumps({"mercato": m, "confronti": n, "fonte": fonte, "consiglio": "in_linea"})


def _auto(db, did=1, marca="Volkswagen", modello="Golf", anno=2019, prezzo=14900, mercato=None, comprata=None, giorni=10,
          foto=3, descrizione="Tagliandata", km=80000):
    aid = db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, anno, km, carburante, cambio, potenza_kw, prezzo, "
                     "comprata_a, mercato, mercato_at, in_stock_dal, descrizione) VALUES (%s,%s,%s,%s,%s,'diesel','manuale',85,%s,%s,"
                     "%s::jsonb, now(), CURRENT_DATE - %s, %s) RETURNING id",
                     (did, marca, modello, anno, km, prezzo, comprata, _mercato(mercato) if mercato else None, giorni,
                      descrizione)).fetchone()["id"]
    for i in range(foto):
        db.execute("INSERT INTO gestionale_foto (auto_id, posizione, origine_url) VALUES (%s,%s,'https://x.example/f.jpg')", (aid, i))
    return aid


def _pubblica(db, aid, portale, prezzo, did=1):
    db.execute("INSERT INTO gestionale_canali (auto_id, dealer_id, portale, stato, url, prezzo) VALUES (%s,%s,%s,'pubblicato',%s,%s)",
               (aid, did, portale, {"autoscout24": "https://www.autoscout24.it/annunci/x-%s" % aid,
                                    "subito": "https://www.subito.it/auto/x-%s.htm" % aid}.get(portale, "https://www.automobile.it/x"), prezzo))


def _prezzo(db, aid):
    return db.execute("SELECT prezzo FROM gestionale_auto WHERE id=%s", (aid,)).fetchone()["prezzo"]


def _canali(db, aid, did=1):
    r = db.execute("SELECT stato, prezzo FROM gestionale_auto WHERE id=%s", (aid,)).fetchone()
    return {p: v["stato"] for p, v in GC.stato_canali(r, GC.canali_di(db, did, aid).get(aid, {}), True).items()}


U1 = {"id": 1, "role": "commerciante"}
U2 = {"id": 2, "role": "commerciante"}


# ================================================================== 1. arrotondamento commerciale (senza database)
VALORI = [301, 455, 799, 990, 1000, 1234, 1890, 2537, 2990, 2999, 3000, 3499, 3501, 4100, 5555, 7999, 8000, 9499, 9500,
          9999, 10000, 10400, 11111, 12345, 12900, 12901, 13480, 14999, 15500, 18760, 19999, 23450, 29999, 31000, 45200,
          57890, 64999, 79999, 99999, 123456]


def _e_commerciale(x):
    return (x % 1000) in (500, 900) or (x < 5000 and x % 100 == 90)


@pytest.mark.parametrize("p", VALORI)
def test_commerciale_verso_il_basso(p):
    x = P.commerciale(p)
    assert x <= p and _e_commerciale(x)
    assert p - x < (1000 if p >= 5000 else 100)                                         # il più vicino da sotto, mai un salto inutile


@pytest.mark.parametrize("p", VALORI)
def test_commerciale_verso_l_alto(p):
    x = P.commerciale(p, su=True)
    assert x >= p and _e_commerciale(x)
    assert x - p < (100 if x < 5000 else 1000)


@pytest.mark.parametrize("p,atteso", [(12345, 11900), (13480, 12900), (12900, 12900), (12500, 12500), (2537, 2490),
                                      (3000, 2990), (3499, 3490), (4999, 4990), (5100, 4990), (45200, 44900), (9999, 9900), (10600, 10500), (850, 790)])
def test_commerciale_esempi(p, atteso):
    assert P.commerciale(p) == atteso


# ================================================================== 2. regola 30/60/90
@pytest.mark.parametrize("giorni,sc", [(0, 0), (1, 0), (29, 0), (30, 30), (45, 30), (59, 30), (60, 60), (75, 60), (89, 60),
                                       (90, 90), (120, 90), (400, 90), (None, 0)])
def test_scaglioni(giorni, sc):
    assert P.scaglione(giorni)[0] == sc


# ================================================================== 3. comandi
@pytest.mark.parametrize("a,modo", [({}, "sistema"), ({"modo": "ferme"}, "ferme"), ({"percentuale": 3}, "percentuale"),
                                    ({"percentuale": "3%"}, "percentuale"), ({"euro": 500}, "importo"),
                                    ({"euro": "1.000"}, "importo"), ({"modo": "mercato"}, "mercato"),
                                    ({"modo": "SISTEMA"}, "sistema"), ({"importo": "500 €"}, "importo")])
def test_comandi_capiti(a, modo):
    assert P.leggi_comando(a)["modo"] == modo


@pytest.mark.parametrize("a", [{"modo": "boh"}, {"modo": "percentuale"}, {"percentuale": 0}, {"percentuale": 50},
                               {"percentuale": "abc"}, {"euro": 0}, {"euro": 99999}, {"modo": "importo", "euro": "xyz"},
                               {"percentuale": -45}])
def test_comandi_sbagliati(a):
    with pytest.raises(D.Errore):
        P.leggi_comando(a)


def test_comandi_dettagli():
    assert P.leggi_comando({"euro": "1.000"})["euro"] == 1000
    assert P.leggi_comando({"percentuale": "2,5"})["pct"] == 2.5
    assert P.leggi_comando({"modo": "ferme"})["giorni_min"] == 30
    assert P.leggi_comando({"modo": "ferme", "giorni_min": 60})["giorni_min"] == 60
    assert P.leggi_comando({"modo": "importo", "euro": 500, "testo": "la Golf"})["testo"] == "la Golf"


# ================================================================== 4. il consiglio, caso per caso
def _c(prezzo, giorni=10, mercato=None, comprata=None, lavori=0, modo="sistema", fatto=0, regole=None, **cmd):
    a = {"id": 1, "titolo": "VW Golf 2019", "prezzo": prezzo, "giorni": giorni, "mercato": mercato,
         "comprata_a": comprata, "costo_lavori": lavori}
    return P.consiglia(a, {"modo": modo, **cmd}, regole or REG, fatto)


def test_fresca_sopra_il_mercato_scende_al_mercato():
    r = _c(15800, giorni=5, mercato=14700, comprata=11000)
    assert r["cambia"] and r["dopo"] == 14500 and "sopra il mercato" in r["motivo"]


def test_fresca_in_linea_resta():
    r = _c(14900, giorni=5, mercato=14800, comprata=11000)
    assert not r["cambia"] and "in linea" in r["motivo"]


def test_fresca_sotto_il_mercato_si_alza_ma_mai_sopra():
    r = _c(12500, giorni=3, mercato=14200, comprata=10000)
    assert r["cambia"] and r["differenza"] > 0 and r["dopo"] <= 14200 and r["dopo"] == 13900


def test_ferma_sotto_il_mercato_non_si_alza():
    assert not _c(12500, giorni=40, mercato=14200, comprata=10000)["cambia"]


@pytest.mark.parametrize("giorni,atteso", [(35, P.commerciale(20000 * 0.97)), (65, P.commerciale(20000 * 0.94)),
                                           (95, P.commerciale(20000 * 0.90)), (200, P.commerciale(20000 * 0.90))])
def test_ferme_30_60_90(giorni, atteso):
    r = _c(20900, giorni=giorni, mercato=20000, comprata=12000)
    assert r["cambia"] and r["dopo"] == atteso and f"{giorni} giorni" in r["motivo"]


def test_mai_sotto_costo_piu_margine():
    r = _c(13900, giorni=100, mercato=12000, comprata=11500, lavori=300)
    assert r["cambia"] and r["dopo"] >= 11500 + 300 + 500 and r["dopo"] == 12500 and "minimo" in r["motivo"]


def test_gia_al_minimo_non_scende():
    r = _c(12400, giorni=100, mercato=11000, comprata=11800)
    assert not r["cambia"] and "minimo" in r["motivo"]


def test_sotto_il_minimo_si_segnala_e_non_scende():
    r = _c(11000, giorni=100, mercato=10000, comprata=11000)
    assert not r["cambia"] and r.get("sotto_minimo")


def test_margine_minimo_impostabile():
    r = _c(13900, giorni=100, mercato=12000, comprata=11000, regole={**REG, "margine_min": 2000})
    assert r["dopo"] >= 13000 and r["dopo"] == 13500
    r0 = _c(13900, giorni=100, mercato=12000, comprata=11000, regole={**REG, "margine_min": 0})
    assert r0["dopo"] == P.commerciale(12000 * 0.9) or r0["dopo"] >= 11000


def test_senza_mercato_ribasso_una_volta_per_scaglione():
    r = _c(10000, giorni=65, comprata=6000)
    assert r["cambia"] and r["dopo"] == P.commerciale(9600) and r["scaglione"] == 61
    assert not _c(10000, giorni=65, comprata=6000, fatto=61)["cambia"]
    assert _c(10000, giorni=95, comprata=6000, fatto=61)["cambia"]
    assert not _c(10000, giorni=10, comprata=6000)["cambia"]


def test_senza_prezzo_acquisto_ribasso_limitato():
    r = _c(20000, giorni=120, mercato=15000)
    assert r["cambia"] and r["dopo"] >= 18000 and "al massimo" in r["motivo"]


def test_senza_prezzo_acquisto_niente_ribassi_a_cascata():
    r = _c(20000, giorni=120, mercato=15000)
    assert r["scaglione"] == 91
    assert not _c(r["dopo"], giorni=125, mercato=15000, fatto=91)["cambia"]
    assert _c(20000, giorni=40, mercato=15000, fatto=1)["cambia"]                  # periodo nuovo: un altro passo


def test_ferma_poco_sopra_il_consigliato_resta():
    assert not _c(15000, giorni=40, mercato=15200, comprata=9000)["cambia"]        # 14.744 + 2%
    assert _c(15200, giorni=40, mercato=15200, comprata=9000)["cambia"]


def test_percentuale():
    r = _c(12900, modo="percentuale", pct=3, comprata=8000)
    assert r["dopo"] == P.commerciale(12900 * 0.97) == 12500


def test_percentuale_negativa_alza():
    r = _c(12000, modo="percentuale", pct=-5, comprata=8000)
    assert r["differenza"] > 0 and r["dopo"] == 12500


def test_importo_esatto():
    r = _c(13400, modo="importo", euro=500, comprata=8000)
    assert r["dopo"] == 12900 and r["differenza"] == -500


def test_importo_fermato_al_minimo():
    r = _c(13400, modo="importo", euro=3000, comprata=12000)
    assert r["dopo"] == 12500 and "minimo" in r["motivo"]


def test_mercato_porta_su_e_giu():
    assert _c(16000, mercato=14800, modo="mercato", comprata=9000)["dopo"] == 14500
    up = _c(12000, giorni=80, mercato=14800, modo="mercato", comprata=9000)
    assert up["differenza"] > 0 and up["dopo"] == 14500
    assert not _c(12000, modo="mercato")["cambia"]                  # senza mercato niente


def test_differenza_piccola_non_si_propone():
    assert not _c(14950, giorni=40, mercato=15200, comprata=9000)["cambia"]
    assert _c(13400, modo="importo", euro=100, comprata=9000)["cambia"]
    assert not _c(13400, modo="importo", euro=30, comprata=9000)["cambia"]


def test_ferme_solo_dopo_30_giorni():
    assert not _c(20000, giorni=20, mercato=15000, comprata=9000, modo="ferme", giorni_min=30)["cambia"]
    assert _c(20000, giorni=31, mercato=15000, comprata=9000, modo="ferme", giorni_min=30)["cambia"]


def test_senza_prezzo():
    assert not _c(0)["cambia"]


def test_prezzo_minimo_assoluto():
    r = _c(600, modo="percentuale", pct=30)
    assert r["dopo"] >= D.PREZZO_MIN


def test_riassunto_e_piano():
    st = [{"id": i, "titolo": f"Auto {i}", "prezzo": 15900, "giorni": 70, "mercato": 15000, "comprata_a": 10000,
           "costo_lavori": 0} for i in range(9)]
    p = P.piano_da_stock(st, {"modo": "sistema"}, REG)
    assert len(p["righe"]) == 9 and p["differenza"] == sum(r["differenza"] for r in p["righe"]) < 0
    t = P.riassunto(p)
    assert t.startswith("cambio il prezzo di 9 auto") and "e altre 3" in t and "15.900 € → 13.900 €" in t


def test_mercato_con_prezzo():
    m = P.mercato_con_prezzo({"mercato": 14000, "confronti": 9, "fonte": "commercianti"}, 15500)
    assert m["consiglio"] == "alto" and m["differenza"] == 1500 and m["mercato"] == 14000
    assert P.mercato_con_prezzo({"mercato": 14000}, 14000)["consiglio"] == "in_linea"
    assert P.mercato_con_prezzo({"mercato": 14000}, 12000)["consiglio"] == "basso"
    assert P.mercato_con_prezzo(None, 1) is None and P.mercato_con_prezzo('{"consiglio": "x"}', 1) == {"consiglio": "x"}


# ================================================================== 5. stock realistici: invarianti su ogni auto
MODELLI = [("Volkswagen", "Golf", 14000), ("Fiat", "Panda", 7500), ("BMW", "Serie 1", 19000), ("Toyota", "Yaris", 11000),
           ("Audi", "A3", 21000), ("Renault", "Clio", 9000), ("Jeep", "Renegade", 17000), ("Ford", "Fiesta", 6000),
           ("Mercedes", "Classe A", 23000), ("Dacia", "Sandero", 8500), ("Fiat", "500", 4500), ("Porsche", "Macan", 52000)]


def stock_finto(seed, n=30):
    rng = random.Random(seed)
    out = []
    for i in range(n):
        marca, modello, base = rng.choice(MODELLI)
        mercato = int(base * rng.uniform(0.7, 1.3)) // 50 * 50 if rng.random() > 0.2 else None
        rif = mercato or base
        prezzo = int(rif * rng.uniform(0.85, 1.2)) // 100 * 100
        comprata = int(prezzo * rng.uniform(0.6, 0.97)) // 100 * 100 if rng.random() > 0.25 else None
        out.append({"id": seed * 1000 + i, "titolo": f"{marca} {modello}", "prezzo": prezzo, "mercato": mercato,
                    "giorni": rng.randint(0, 150), "comprata_a": comprata, "costo_lavori": rng.choice([0, 0, 150, 400, 900])})
    return out


def _invarianti(a, r, cmd, reg):
    mn = P.minimo(a, reg)
    if not r["cambia"]:
        assert r["dopo"] == r["prima"]
        return
    assert r["dopo"] != r["prima"]
    esplicito = cmd["modo"] in ("percentuale", "importo")
    assert abs(r["differenza"]) >= (P.MIN_CAMBIO_ESPLICITO if esplicito else P.MIN_CAMBIO)
    if r["differenza"] < 0:
        assert r["dopo"] >= D.PREZZO_MIN
        if mn:
            assert r["dopo"] >= mn, (a, r)                           # MAI sotto costo + margine
        elif not esplicito:
            assert r["dopo"] >= a["prezzo"] * (1 - reg["max_ribasso_pct"] / 100) - 0.5   # senza costo: ribasso limitato
    if cmd["modo"] != "importo" and not (mn is None and "al massimo" in r["motivo"]):
        assert _e_commerciale(r["dopo"]), r
    if cmd["modo"] == "ferme":
        assert r["differenza"] < 0 and a["giorni"] >= 30
    if cmd["modo"] == "sistema" and r["differenza"] > 0:
        assert a["giorni"] < 30 and a["mercato"] and r["dopo"] <= a["mercato"]
    if cmd["modo"] in ("sistema", "ferme") and r["differenza"] < 0 and a["mercato"]:
        _sc, sconto, _r = P.scaglione(a["giorni"])
        assert r["dopo"] <= a["mercato"] * (1 - sconto) or "minimo" in r["motivo"] or "al massimo" in r["motivo"]
    if cmd["modo"] in ("sistema", "ferme") and not a["mercato"]:
        assert r["differenza"] >= -a["prezzo"] * 0.06 - 1000    # senza mercato: ribasso piccolo
    assert r["motivo"]


@pytest.mark.parametrize("seed", range(30))
@pytest.mark.parametrize("cmd", [{"modo": "sistema"}, {"modo": "ferme", "giorni_min": 30}, {"modo": "mercato"},
                                 {"modo": "percentuale", "pct": 3}, {"modo": "importo", "euro": 500}])
def test_stock_realistici_invarianti(seed, cmd):
    st = stock_finto(seed)
    p = P.piano_da_stock(st, cmd, REG)
    assert len(p["righe"]) + len(p["invariate"]) == len(st)
    per_id = {a["id"]: a for a in st}
    for r in p["righe"] + p["invariate"]:
        _invarianti(per_id[r["auto_id"]], r, cmd, REG)
    assert p["totale_dopo"] - p["totale_prima"] == p["differenza"]


@pytest.mark.parametrize("margine", [0, 300, 500, 1000, 2500])
def test_margini_diversi_mai_sotto(margine):
    reg = {**REG, "margine_min": margine}
    for seed in range(5):
        for a in stock_finto(100 + seed):
            for cmd in ({"modo": "sistema"}, {"modo": "percentuale", "pct": 25}, {"modo": "importo", "euro": 5000}):
                r = P.consiglia(a, cmd, reg)
                if r["cambia"] and r["differenza"] < 0 and a["comprata_a"]:
                    assert r["dopo"] >= a["comprata_a"] + a["costo_lavori"] + margine


# ================================================================== 6. simulazione di 3 mesi (senza database)
def _simula(seed, giorni=92, ogni=1, cmd=None):
    """Ogni giorno: le auto invecchiano, il mercato si muove un po', qualcuna si vende, ne arrivano di nuove; ogni `ogni`
    giorni si applica il piano. Ritorna la storia dei cambi."""
    rng = random.Random(seed)
    st = stock_finto(seed, 25)
    fatti, cambi, minimi_violati, nid = {}, {}, [], 10 ** 6
    cmd = cmd or {"modo": "sistema"}
    for g in range(giorni):
        for a in st:
            a["giorni"] += 1
            if a["mercato"]:
                a["mercato"] = max(1000, int(a["mercato"] * rng.uniform(0.996, 1.003)) // 50 * 50)
        venduta = [a for a in st if rng.random() < (0.02 if not a["mercato"] else
                                                     max(0.003, 0.03 - 0.1 * (a["prezzo"] - a["mercato"]) / a["mercato"]))]
        st = [a for a in st if a not in venduta]
        for _ in range(rng.choice([0, 0, 1])):
            nid += 1
            nuovo = stock_finto(seed * 7 + g, 1)[0]
            st.append({**nuovo, "id": nid, "giorni": 0})
        if g % ogni:
            continue
        p = P.piano_da_stock(st, cmd, REG, fatti)
        per_id = {a["id"]: a for a in st}
        for r in p["righe"]:
            a = per_id[r["auto_id"]]
            _invarianti(a, r, cmd, REG)
            a["prezzo"] = r["dopo"]
            mn = P.minimo(a, REG)
            if mn and r["differenza"] < 0 and r["dopo"] < mn:
                minimi_violati.append(r)
            if r["scaglione"]:
                fatti[a["id"]] = max(fatti.get(a["id"], 0), r["scaglione"])
            cambi.setdefault(a["id"], []).append((g, r["differenza"], bool(a["mercato"])))
    return {"cambi": cambi, "violati": minimi_violati, "stock": st}


@pytest.mark.parametrize("seed", range(12))
def test_simulazione_tre_mesi_ogni_giorno(seed):
    s = _simula(seed)
    assert not s["violati"]
    for aid, lista in s["cambi"].items():
        senza_mercato = [x for x in lista if not x[2] and x[1] < 0]
        assert len(senza_mercato) <= 3, lista                        # 30/60/90: mai a cascata
        assert len(lista) <= 12, (aid, lista)                        # niente annunci da rifare tutti i giorni


@pytest.mark.parametrize("seed", range(6))
def test_simulazione_tre_mesi_ferme_ogni_settimana(seed):
    s = _simula(seed, ogni=7, cmd={"modo": "ferme", "giorni_min": 30})
    assert not s["violati"]
    for lista in s["cambi"].values():
        assert all(d < 0 for _g, d, _m in lista)                     # "abbassa le ferme" non alza mai


@pytest.mark.parametrize("seed", range(4))
def test_simulazione_piano_rifatto_subito_non_cambia_niente(seed):
    st = stock_finto(seed)
    fatti = {}
    p = P.piano_da_stock(st, {"modo": "sistema"}, REG, fatti)
    per_id = {a["id"]: a for a in st}
    for r in p["righe"]:
        per_id[r["auto_id"]]["prezzo"] = r["dopo"]
        if r["scaglione"]:
            fatti[r["auto_id"]] = r["scaglione"]
    p2 = P.piano_da_stock(st, {"modo": "sistema"}, REG, fatti)
    assert p2["righe"] == []                                         # idempotente: il secondo "sistema" non tocca nulla


# ================================================================== 7. registro dei moduli
def test_modulo_registrato():
    M.ricarica()
    assert "prezzi" in M.MODULI and P in M.moduli()
    nomi = {t[0] for t in C.tutti_strumenti()}
    assert {"piano_prezzi", "applica_piano", "annulla_ultimo_piano", "controlla_stock"} <= nomi
    assert "applica_piano" in C.conferme() and "piano_prezzi" not in C.conferme() and "annulla_ultimo_piano" not in C.conferme()
    assert C.sezione("applica_piano") == "prezzi"
    assert "studio_prezzi.js" in M.script()
    assert any(n == "prezzi" for n, _f in M.controlli())
    assert "sistemami i prezzi" in C.system_per.__globals__["SYSTEM"] or "sistemami" in M.prompt()
    for t in C.tools():
        for k, v in t["input_schema"].get("properties", {}).items():
            assert isinstance(v.get("type"), str), (t["name"], k)
    paths = {getattr(r, "path", None) for r in SA.ROTTE}
    assert {"/api/studio/prezzi", "/api/studio/prezzi/prepara", "/api/studio/prezzi/annulla"} <= paths


def test_js_esc_e_link():
    from pathlib import Path
    js = (Path(__file__).resolve().parents[1] / "dealfinder/web/static/scovo/studio_prezzi.js").read_text()
    assert "registraTab(\"prezzi\"" in js and "esc(x.titolo)" in js and "https:" in js
    assert "innerHTML" not in js                                     # solo html dal render, tutto passato da esc


def test_esiti():
    s = P.esito_applica({"cambiate": 2, "differenza": -1000, "per_portale": {"AutoScout24": 2, "Subito": 1}})
    assert "2 prezzi cambiati" in s and "-1.000 €" in s and "AutoScout24 2" in s and "annulla" in s and "Google" in s
    assert P.esito_applica({"cambiate": 0, "saltate": [{"perche": "x"}]}).startswith("Non ho cambiato")
    assert "1 prezzo come prima" in P.esito_annulla({"tornate": 1})


# ================================================================== 8. con il database: piano, una conferma, portali
class _B(types.SimpleNamespace):
    def model_dump(self):
        return dict(self.__dict__)


def _risp(blocchi, stop):
    return types.SimpleNamespace(content=blocchi, stop_reason=stop, usage=types.SimpleNamespace(input_tokens=10, output_tokens=5))


def test_sistemami_i_prezzi_con_un_solo_si():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    golf = _auto(db, prezzo=15900, mercato=15000, comprata=11000, giorni=70)
    panda = _auto(db, marca="Fiat", modello="Panda", prezzo=8900, mercato=8000, comprata=6000, giorni=95)
    yaris = _auto(db, marca="Toyota", modello="Yaris", prezzo=11000, mercato=11200, comprata=8000, giorni=5)
    _pubblica(db, golf, "autoscout24", 15900)
    _pubblica(db, golf, "subito", 15900)
    _pubblica(db, panda, "autoscout24", 8900)
    copione = [_risp([_B(type="tool_use", id="t1", name="applica_piano", input={"modo": "sistema"})], "tool_use"),
               _risp([_B(type="text", text="Ho preparato il piano.")], "end_turn")]
    out = C.chiedi(db, U1, "sistemami i prezzi delle auto", crea=lambda **kw: copione.pop(0))
    assert out["azione"] and "cambio il prezzo di 2 auto" in out["azione"]["riassunto"] and out["risposta"].endswith("confermi?")
    assert _prezzo(db, golf) == 15900 and _prezzo(db, panda) == 8900            # niente prima del sì
    assert _canali(db, golf)["autoscout24"] == "pubblicato"
    # UN sì per tutto il piano
    si = C.chiedi(db, U1, "sì", crea=lambda **kw: (_ for _ in ()).throw(AssertionError("niente AI per il sì")))
    assert si["ok"] and "2 prezzi cambiati" in si["risposta"] and "AutoScout24 2" in si["risposta"]
    assert _prezzo(db, golf) == 13900 and _prezzo(db, panda) == 6900 and _prezzo(db, yaris) == 11000
    # sincronizzazione come il gestionale: canali pubblicati "da aggiornare", Google automatico
    c = _canali(db, golf)
    assert c["autoscout24"] == "da_aggiornare" and c["subito"] == "da_aggiornare" and c["google"] == "automatico"
    assert c["facebook"] == "da_pubblicare"
    assert si["aggiorna"] == ["prezzi"]
    e = si["esito"]
    assert {x["portale"] for x in e["portali_da_aggiornare"] if x["auto_id"] == golf} == {"autoscout24", "subito"}
    assert all(x["url"].startswith("https://") for x in e["portali_da_aggiornare"])
    # il mercato salvato resta (con il consiglio rifatto sul prezzo nuovo)
    m = db.execute("SELECT mercato FROM gestionale_auto WHERE id=%s", (golf,)).fetchone()["mercato"]
    assert m["mercato"] == 15000 and m["differenza"] == 13900 - 15000
    # registro
    reg = P.registro(db, 1)["registro"]
    assert reg[0]["stato"] == "applicato" and reg[0]["annullabile"] and len(reg[0]["auto"]) == 2
    # un secondo sì non rifà niente
    assert C.chiedi(db, U1, "sì", crea=lambda **kw: _risp([_B(type="text", text="Dimmi pure.")], "end_turn"))["risposta"] == "Dimmi pure."
    # "Fatto: aggiornato" dal gestionale (come canali_salva): il canale torna pubblicato con il prezzo nuovo
    db.execute("UPDATE gestionale_canali SET prezzo=13900 WHERE auto_id=%s AND portale='autoscout24'", (golf,))
    assert _canali(db, golf)["autoscout24"] == "pubblicato"


def test_annulla_entro_10_minuti_e_ri_sincronizza():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    golf = _auto(db, prezzo=15900, mercato=15000, comprata=11000, giorni=70)
    clio = _auto(db, marca="Renault", modello="Clio", prezzo=9900, mercato=9000, comprata=6000, giorni=70)
    _pubblica(db, golf, "autoscout24", 15900)
    _pubblica(db, clio, "subito", 9900)
    p = P.crea_piano(db, 1, {"modo": "ferme"})
    out = P.applica_piano(db, U1, {"piano_id": p["piano_id"]})
    assert out["cambiate"] == 2 and _canali(db, golf)["autoscout24"] == "da_aggiornare"
    # sul portale della Clio il commerciante aveva già aggiornato il prezzo
    db.execute("UPDATE gestionale_canali SET prezzo=%s WHERE auto_id=%s", (_prezzo(db, clio), clio))
    a = P.annulla_ultimo_piano(db, U1)
    assert a["ok"] and a["tornate"] == 2 and _prezzo(db, golf) == 15900 and _prezzo(db, clio) == 9900
    assert _canali(db, golf)["autoscout24"] == "pubblicato"                     # mai toccato sul portale: a posto da solo
    assert _canali(db, clio)["subito"] == "da_aggiornare"                       # lì va rimesso il prezzo di prima
    assert [x["auto_id"] for x in a["portali_da_aggiornare"]] == [clio]
    m = db.execute("SELECT mercato FROM gestionale_auto WHERE id=%s", (golf,)).fetchone()["mercato"]
    assert m["mercato"] == 15000 and m["consiglio"] == "in_linea"               # mercato di prima
    assert not P.annulla_ultimo_piano(db, U1)["ok"]                            # una volta sola
    assert P.registro(db, 1)["registro"][0]["stato"] == "annullato"
    # dopo 10 minuti non si annulla più
    p = P.crea_piano(db, 1, {"modo": "ferme"})
    P.applica_piano(db, U1, {"piano_id": p["piano_id"]})
    db.execute("UPDATE studio_prezzi_piani SET applicato_il = now() - interval '11 minutes' WHERE id=%s", (p["piano_id"],))
    r = P.annulla_ultimo_piano(db, U1)
    assert not r["ok"] and "10 minuti" in r["motivo"] and _prezzo(db, golf) == 13900


def test_annulla_non_tocca_un_prezzo_cambiato_dopo():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    golf = _auto(db, prezzo=15900, mercato=15000, comprata=11000, giorni=70)
    p = P.crea_piano(db, 1, {"modo": "sistema"})
    P.applica_piano(db, U1, {"piano_id": p["piano_id"]})
    D.cambia_prezzo(db, 1, {"id": golf, "prezzo": 13500})                      # il titolare lo cambia a mano
    a = P.annulla_ultimo_piano(db, U1)
    assert a["tornate"] == 0 and len(a["lasciate"]) == 1 and _prezzo(db, golf) == 13500


def test_prezzo_cambiato_tra_piano_e_si():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    golf = _auto(db, prezzo=15900, mercato=15000, comprata=11000, giorni=70)
    panda = _auto(db, marca="Fiat", modello="Panda", prezzo=8900, mercato=8000, comprata=6000, giorni=95)
    az = C.prepara_azione(db, 1, "applica_piano", {"modo": "sistema"})
    assert az["in_attesa_conferma"]
    D.cambia_prezzo(db, 1, {"id": golf, "prezzo": 14900})
    db.execute("UPDATE gestionale_auto SET comprata_a=8000 WHERE id=%s", (panda,))   # il minimo sale: 8.500 > 7.500
    out = C.decidi(db, U1, az["azione_id"], True)
    assert _prezzo(db, golf) == 14900 and _prezzo(db, panda) == 8900
    assert out["ok"] is False and out["risposta"].startswith("Nessun prezzo cambiato"), out["risposta"]
    assert {x["titolo"] for x in out["esito"]["saltate"]} == {"Volkswagen Golf 2019", "Fiat Panda 2019"}


def test_niente_da_cambiare_non_chiede_il_si():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    _auto(db, prezzo=14900, mercato=15000, comprata=11000, giorni=5)
    az = C.prepara_azione(db, 1, "applica_piano", {"modo": "sistema"})
    assert "niente da cambiare" in az["errore"]
    assert db.execute("SELECT count(*) AS n FROM studio_azioni").fetchone()["n"] == 0


def test_abbassa_la_golf_di_500_e_del_3_per_cento():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    golf = _auto(db, prezzo=13400, comprata=9000, giorni=10)
    panda = _auto(db, marca="Fiat", modello="Panda", prezzo=8900, comprata=6000, giorni=10)
    az = C.prepara_azione(db, 1, "applica_piano", {"modo": "importo", "euro": 500, "testo": "golf"})
    assert "Golf" in az["riassunto"] and "13.400 € → 12.900 €" in az["riassunto"] and "Panda" not in az["riassunto"]
    C.decidi(db, U1, az["azione_id"], True)
    assert _prezzo(db, golf) == 12900 and _prezzo(db, panda) == 8900
    az = C.prepara_azione(db, 1, "applica_piano", {"percentuale": 3})
    assert "2 auto" in az["riassunto"]
    C.decidi(db, U1, az["azione_id"], True)
    assert _prezzo(db, golf) == 12500 and _prezzo(db, panda) == 8500
    # testo che non c'è, o che trova più auto per un importo
    assert "non trovo" in C.prepara_azione(db, 1, "applica_piano", {"euro": 500, "testo": "ferrari"})["errore"]
    _auto(db, prezzo=15000, comprata=9000, giorni=10)
    assert "più auto" in C.prepara_azione(db, 1, "applica_piano", {"euro": 500, "testo": "golf"})["errore"]


def test_piano_prezzi_non_cambia_niente_e_poi_si_applica_quello():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    golf = _auto(db, prezzo=15900, mercato=15000, comprata=11000, giorni=70)
    out = C.esegui(db, U1, "piano_prezzi", {"modo": "sistema"})
    assert out["da_cambiare"] == 1 and out["righe"][0]["dopo"] == 13900 and _prezzo(db, golf) == 15900
    az = C.prepara_azione(db, 1, "applica_piano", {"piano_id": out["piano_id"]})
    assert "15.900 € → 13.900 €" in az["riassunto"]
    assert C.decidi(db, U1, az["azione_id"], True)["ok"]
    assert _prezzo(db, golf) == 13900
    # lo stesso piano non si riapplica
    assert "già applicato" in C.prepara_azione(db, 1, "applica_piano", {"piano_id": out["piano_id"]})["errore"]
    # un piano vecchio non si applica
    out = C.esegui(db, U1, "piano_prezzi", {"modo": "percentuale", "percentuale": 5})
    db.execute("UPDATE studio_prezzi_piani SET creato = now() - interval '40 minutes' WHERE id=%s", (out["piano_id"],))
    assert "vecchio" in C.prepara_azione(db, 1, "applica_piano", {"piano_id": out["piano_id"]})["errore"]


def test_isolamento_tra_saloni():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    mia = _auto(db, did=1, prezzo=15900, mercato=15000, comprata=11000, giorni=70)
    sua = _auto(db, did=2, prezzo=15900, mercato=15000, comprata=11000, giorni=70)
    _pubblica(db, sua, "autoscout24", 15900, did=2)
    p1 = P.crea_piano(db, 1, {"modo": "sistema"})
    assert [r["auto_id"] for r in p1["righe"]] == [mia]
    # l'altro salone non vede né applica il mio piano
    assert "non trovato" in C.prepara_azione(db, 2, "applica_piano", {"piano_id": p1["piano_id"]})["errore"]
    assert C.esegui(db, U2, "applica_piano", {"piano_id": p1["piano_id"]})["errore"] == "piano non trovato"
    az = C.prepara_azione(db, 1, "applica_piano", {"piano_id": p1["piano_id"]})
    assert C.decidi(db, U2, az["azione_id"], True)["ok"] is False                # il sì di un altro salone non vale
    assert _prezzo(db, mia) == 15900
    C.decidi(db, U1, az["azione_id"], True)
    assert _prezzo(db, mia) == 13900 and _prezzo(db, sua) == 15900
    assert not P.annulla_ultimo_piano(db, U2)["ok"] and _prezzo(db, mia) == 13900
    assert P.registro(db, 2)["registro"] == []
    c2 = P.controllo(db, 2)
    assert c2["auto_in_vendita"] == 1 and c2["portali_da_aggiornare"] == []
    P.salva_regole(db, 2, {"margine_min": 3000})
    assert P.regole(db, 1)["margine_min"] == 500 and P.regole(db, 2)["margine_min"] == 3000


def test_vendute_e_bozze_fuori_dal_piano():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    v = _auto(db, prezzo=15900, mercato=15000, comprata=11000, giorni=70)
    b = _auto(db, prezzo=15900, mercato=15000, comprata=11000, giorni=70)
    db.execute("UPDATE gestionale_auto SET stato='venduta' WHERE id=%s", (v,))
    db.execute("UPDATE gestionale_auto SET stato='bozza' WHERE id=%s", (b,))
    assert P.crea_piano(db, 1, {"modo": "sistema"})["righe"] == []
    # venduta tra il piano e il sì: si salta
    g = _auto(db, prezzo=15900, mercato=15000, comprata=11000, giorni=70)
    p = P.crea_piano(db, 1, {"modo": "sistema"})
    db.execute("UPDATE gestionale_auto SET stato='venduta' WHERE id=%s", (g,))
    out = P.applica_piano(db, U1, {"piano_id": p["piano_id"]})
    assert out["cambiate"] == 0 and out["saltate"][0]["perche"] == "non è più in vendita"


def test_mai_sotto_il_minimo_con_lavori_di_officina():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    g = _auto(db, prezzo=13900, mercato=11000, comprata=11000, giorni=100)
    lav = db.execute("INSERT INTO studio_lavori (dealer_id, numero, descrizione, gestionale_auto_id) VALUES (1, 1, 'Preparazione', %s) "
                     "RETURNING id", (g,)).fetchone()["id"]
    db.execute("INSERT INTO studio_righe (lavoro_id, dealer_id, tipo, descrizione, quantita, prezzo_unit, costo_unit) "
               "VALUES (%s, 1, 'ricambio', 'Gomme', 1, 600, 450)", (lav,))
    p = P.crea_piano(db, 1, {"modo": "ferme"})
    assert p["righe"][0]["dopo"] >= 11000 + 450 + 500 and p["righe"][0]["dopo"] == 12500
    P.applica_piano(db, U1, {"piano_id": p["piano_id"]})
    assert _prezzo(db, g) == 12500
    assert P.crea_piano(db, 1, {"modo": "percentuale", "percentuale": 20})["righe"] == []    # già al minimo


def test_controllo_dello_stock():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    alta = _auto(db, prezzo=17900, mercato=15000, comprata=11000, giorni=10)
    _auto(db, marca="Fiat", modello="Panda", prezzo=8000, mercato=8000, comprata=6000, foto=1)
    _auto(db, marca="Fiat", modello="Tipo", prezzo=9000, comprata=9500, descrizione=None)
    _pubblica(db, alta, "autoscout24", 18900)
    c = C.esegui(db, U1, "controlla_stock", {})
    assert [x["auto_id"] for x in c["fuori_mercato"]] == [alta] and c["fuori_mercato"][0]["come"] == "alto"
    assert len(c["portali_da_aggiornare"]) == 1 and c["portali_da_aggiornare"][0]["prezzo_portale"] == 18900
    assert c["per_portale"] == {"AutoScout24": 1}
    assert [x["titolo"] for x in c["senza_foto"]] == ["Fiat Panda 2019"]
    assert [x["titolo"] for x in c["senza_descrizione"]] == ["Fiat Tipo 2019"]
    assert [x["titolo"] for x in c["sotto_minimo"]] == ["Fiat Tipo 2019"]
    assert c["senza_mercato"] == 1 and "non legge i prezzi dai portali" in c["nota_portali"]


def test_controllo_del_mattino_rispetta_il_silenzio_e_non_cambia_prezzi():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    g = _auto(db, prezzo=15900, mercato=15000, comprata=11000, giorni=70, foto=1)
    ieri = D.ora() - timedelta(days=3)                       # avvisi con "quando" già passato (si vedono subito)
    notte = ieri.replace(hour=6, minute=30)
    assert P.controllo_mattina(db, 1, notte) == 0
    assert SA.automazioni(db, 1, ieri.replace(hour=23, minute=0), cacce=False) == 0
    assert db.execute("SELECT count(*) AS n FROM studio_prezzi_piani").fetchone()["n"] == 0
    mattina = ieri.replace(hour=8, minute=5)
    n = SA.automazioni(db, 1, mattina, cacce=False)
    assert n >= 2
    av = {x["titolo"]: x for x in D.avvisi_nuovi(db, 1) if x["tipo"] == "prezzi"}
    piano = [x for t, x in av.items() if t.startswith("Prezzi: 1 auto")]
    assert piano and piano[0]["dati"]["piano_id"]
    assert any(t.startswith("Stock da sistemare") for t in av)
    assert _prezzo(db, g) == 15900                                              # nessun prezzo senza sì
    # un giro dopo, lo stesso giorno: niente doppioni e nessun piano nuovo
    assert P.controllo_mattina(db, 1, mattina + timedelta(minutes=5)) == 0
    assert db.execute("SELECT count(*) AS n FROM studio_prezzi_piani WHERE origine='mattina'").fetchone()["n"] == 1
    # il piano del mattino si applica con un sì
    az = C.prepara_azione(db, 1, "applica_piano", {"piano_id": piano[0]["dati"]["piano_id"]})
    C.decidi(db, U1, az["azione_id"], True)
    assert _prezzo(db, g) == 13900
    # il giorno dopo: niente da sistemare -> nessun avviso di piano, solo il marcatore del giorno
    dopo = mattina + timedelta(days=1)
    P.controllo_mattina(db, 1, dopo)
    assert db.execute("SELECT stato FROM studio_prezzi_piani WHERE origine='mattina' AND giorno=%s",
                      (dopo.date(),)).fetchone()["stato"] == "vuoto"
    # piano del mattino spento: niente piano
    P.salva_regole(db, 1, {"mattina": False, "margine_min": 500})
    _auto(db, prezzo=19900, mercato=15000, comprata=11000, giorni=70)
    P.controllo_mattina(db, 1, mattina + timedelta(days=2))
    assert db.execute("SELECT count(*) AS n FROM studio_prezzi_piani WHERE stato='proposto' AND origine='mattina'").fetchone()["n"] == 0


def test_regole():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    assert P.regole(db, 1) == {"margine_min": 500, "max_ribasso_pct": 10, "mattina": True}
    assert C.esegui(db, U1, "regole_prezzi", {"margine_min": "1.000"})["regole"]["margine_min"] == 1000
    assert C.esegui(db, U1, "regole_prezzi", {})["regole"]["margine_min"] == 1000
    for sbagliato in ({"margine_min": -1}, {"margine_min": 50000}, {"max_ribasso_pct": 0}, {"max_ribasso_pct": 90}):
        assert "errore" in C.esegui(db, U1, "regole_prezzi", sbagliato)
    g = _auto(db, prezzo=13900, mercato=11000, comprata=11000, giorni=100)
    assert P.crea_piano(db, 1, {"modo": "ferme"})["righe"][0]["dopo"] == 12500          # 11.000 + 1.000 -> 12.500
    assert _prezzo(db, g) == 13900


def test_rotte_della_scheda_prezzi():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    golf = _auto(db, prezzo=15900, mercato=15000, comprata=11000, giorni=70)
    _pubblica(db, golf, "subito", 15900)
    prima = (A.connect, A.richiede)
    chi = {"id": 1}

    def richiede(request, permesso):
        assert permesso == "studio"
        return {"id": chi["id"], "role": "commerciante"}
    A.connect, A.richiede = (lambda: db), richiede
    try:
        c = TestClient(Starlette(routes=list(SA.ROTTE), exception_handlers={A.HTTPError: A.http_error}))
        r = c.get("/api/studio/prezzi")
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["anteprima"]["da_cambiare"] == 1 and d["anteprima"]["piano_id"] is None and d["regole"]["margine_min"] == 500
        assert db.execute("SELECT count(*) AS n FROM studio_prezzi_piani").fetchone()["n"] == 0      # l'anteprima non salva
        p = c.post("/api/studio/prezzi/piano", json={"modo": "sistema"}).json()
        assert p["piano_id"] and p["righe"][0]["dopo"] == 13900
        az = c.post("/api/studio/prezzi/prepara", json={"piano_id": p["piano_id"]}).json()
        assert az["in_attesa_conferma"] and _prezzo(db, golf) == 15900
        out = c.post(f"/api/studio/azioni/{az['azione_id']}/conferma").json()
        assert out["ok"] and _prezzo(db, golf) == 13900 and out["esito"]["portali_da_aggiornare"][0]["portale"] == "subito"
        assert c.get("/api/studio/prezzi/registro").json()["registro"][0]["annullabile"]
        assert c.get("/api/studio/prezzi/controllo").json()["per_portale"] == {"Subito": 1}
        a = c.post("/api/studio/prezzi/annulla", json={}).json()
        assert a["ok"] and _prezzo(db, golf) == 15900 and "come prima" in a["risposta"]
        assert c.post("/api/studio/prezzi/regole", json={"margine_min": 800}).json()["regole"]["margine_min"] == 800
        assert c.post("/api/studio/prezzi/regole", json={"margine_min": -5}).status_code == 400
        assert c.post("/api/studio/prezzi/piano", json={"modo": "boh"}).status_code == 400
        assert c.post("/api/studio/prezzi/prepara", json={"piano_id": 999999}).status_code == 400
        # "_origine" e simili dall'esterno non passano
        assert c.post("/api/studio/prezzi/piano", json={"modo": "sistema", "_origine": "mattina"}).status_code == 200
        assert db.execute("SELECT count(*) AS n FROM studio_prezzi_piani WHERE origine='mattina'").fetchone()["n"] == 0
        chi["id"] = 2
        assert c.get("/api/studio/prezzi").json()["anteprima"]["da_cambiare"] == 0
        assert c.post("/api/studio/prezzi/prepara", json={"piano_id": p["piano_id"]}).status_code == 400
        assert not c.post("/api/studio/prezzi/annulla", json={}).json()["ok"]
    finally:
        A.connect, A.richiede = prima


@pytest.mark.parametrize("passo", range(4))
def test_simulazione_tre_mesi_sul_database(passo):
    """Stock vero sul database: ogni 2 settimane (oggi simulato) "sistemami i prezzi" con il sì, vendite e arrivi.
    Mai sotto il minimo, ribassi senza mercato al massimo uno per scaglione, coda dei portali sempre coerente."""
    db = _db()
    if db is None:
        return
    _pulisci(db)
    rng = random.Random(passo)
    ids = []
    for a in stock_finto(500 + passo, 8):
        ids.append(_auto(db, prezzo=a["prezzo"], mercato=a["mercato"], comprata=a["comprata_a"], giorni=a["giorni"] % 40,
                         marca=a["titolo"].split()[0], modello=a["titolo"].split()[1]))
    for aid in ids[:4]:
        _pubblica(db, aid, "autoscout24", _prezzo(db, aid))
    oggi = date.today()
    ribassi_senza = {}
    for settimana in range(0, 13, 2):
        giorno = oggi + timedelta(days=7 * settimana)
        p = P.crea_piano(db, 1, {"modo": "sistema"}, oggi=giorno)
        if p["righe"]:
            out = P.applica_piano(db, U1, {"piano_id": p["piano_id"]})
            for r in p["righe"]:
                if not r["mercato"] and r["differenza"] < 0:
                    ribassi_senza[r["auto_id"]] = ribassi_senza.get(r["auto_id"], 0) + 1
            assert out["cambiate"] == len(p["righe"])
        reg = P.regole(db, 1)
        for a in P._stock(db, 1, giorno):
            mn = P.minimo(a, reg)
            cambiata = any(r["auto_id"] == a["id"] and r["differenza"] < 0 for r in p["righe"])
            if mn and cambiata:
                assert a["prezzo"] >= mn
            stati = _canali(db, a["id"])
            pubblicata = db.execute("SELECT prezzo FROM gestionale_canali WHERE auto_id=%s", (a["id"],)).fetchone()
            if pubblicata:
                assert stati["autoscout24"] == ("pubblicato" if pubblicata["prezzo"] == a["prezzo"] else "da_aggiornare")
        # vendite e arrivi
        vendibili = [a["id"] for a in P._stock(db, 1, giorno)]
        if vendibili and rng.random() < 0.6:
            db.execute("UPDATE gestionale_auto SET stato='venduta', venduta_il=now() WHERE id=%s", (rng.choice(vendibili),))
        if rng.random() < 0.5:
            n = stock_finto(900 + settimana, 1)[0]
            _auto(db, prezzo=n["prezzo"], mercato=n["mercato"], comprata=n["comprata_a"], giorni=0)
    assert all(v <= 3 for v in ribassi_senza.values())
