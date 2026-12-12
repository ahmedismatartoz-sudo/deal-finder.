"""Ondata 3, area "auto": permute (studio_permuta).

Lettura della voce (targhe, km e anni detti in tanti modi, senza punteggiatura come esce dalla trascrizione, difetti
negati, quantità di pannelli), conto SEMPRE <= 80% della rivendita (anche con regole vecchie salvate), nessun numero
senza auto simili vere, prudenza di «Su misura», aggiorna / voci / cliente su una permuta già ritirata, ritiro nello
stock una sola volta (anche due sì), prezzo massimo mai nella frase per il cliente, isolamento tra saloni.
Postgres vero tramite i fixture di test_studio_comodo_permuta (senza Postgres quei test si saltano)."""
from __future__ import annotations

import json
import random
from datetime import date

import pytest

from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_permuta as P
from tests.test_studio_comodo_permuta import _db, _finti, _pulisci, _via_finti

OGGI = date(2026, 12, 12)
U1, U2 = {"id": 1, "role": "commerciante"}, {"id": 2, "role": "commerciante"}


# ================================================================== 1. voce (senza database, senza AI)
@pytest.mark.parametrize("detto,km", [
    ("golf del 2015 140.000 km", 140000), ("è del 2015 140000 km", 140000), ("ha 140 mila", 140000),
    ("ha fatto 140mila chilometri", 140000), ("targa ab123cd km 85000", 85000), ("km: 92.500", 92500),
    ("con 95 mila e la frizione da fare", 95000), ("del 2019 con 30 mila km", 30000), ("ha 1.200 km", 1200),
    ("immatricolata nel 2018, 60.000km", 60000), ("140 000 km", 140000), ("85,5 mila km", 85500)])
def test_km_detti_in_tanti_modi(detto, km):
    assert P.leggi_voce(detto).get("km") == km


@pytest.mark.parametrize("detto", ["ha 0 km", "la vuole 8 mila euro", "costa 12 mila €", "del 2015"])
def test_niente_km_inventati(detto):
    assert "km" not in P.leggi_voce(detto)


@pytest.mark.parametrize("detto,anno", [("del 2015", 2015), ("anno 2019", 2019), ("immatricolata nel 2012", 2012),
                                        ("è del 2021 diesel", 2021), ("anno 2030, ma è del 2015", 2015)])
def test_anni(detto, anno):
    assert P.leggi_voce(detto).get("anno") == anno


@pytest.mark.parametrize("detto", ["anno 2049", "del 1949", "del 15"])
def test_anni_impossibili_scartati(detto):
    assert "anno" not in P.leggi_voce(detto)


@pytest.mark.parametrize("detto,targa", [("la targa è FA 001 AA", "FA001AA"), ("a b 1 2 3 c d", "AB123CD"),
                                         ("targa ee-000-ee", "EE000EE"), ("Targa: gh 456 jk, 90 mila km", "GH456JK")])
def test_targhe_dette(detto, targa):
    assert P.leggi_voce(detto).get("targa") == targa


@pytest.mark.parametrize("detto", ["non ha graffi", "nessuna ammaccatura", "senza ruggine", "niente graffi",
                                   "la frizione non è da fare", "le gomme non sono da cambiare", "zero bozzi"])
def test_difetti_negati_non_contano(detto):
    assert P.leggi_voce(detto)["difetti"] == []


@pytest.mark.parametrize("detto,voci", [
    ("senza graffi ma con una botta", ["ammaccatura"]), ("frizione che non stacca", ["frizione"]),
    ("non ha graffi, ha il parabrezza crepato", ["parabrezza"]),
    ("ha fatto 95 mila e la cinghia è da fare", ["distribuzione"])])
def test_difetti_veri_accanto_a_quelli_negati(detto, voci):
    assert [d["voce"] for d in P.leggi_voce(detto)["difetti"]] == voci


@pytest.mark.parametrize("detto,q", [("graffi su tre pannelli", 3), ("due ammaccature", 2), ("3 graffi", 3),
                                     ("ammaccature su due portiere", 2), ("un graffio", 1)])
def test_quantita_dei_pannelli(detto, q):
    d = P.leggi_voce(detto)["difetti"]
    assert len(d) == 1 and d[0]["quantita"] == q and d[0]["costo"] == d[0]["unitario"] * q


def test_voce_strana_non_rompe():
    for t in ("<script>alert(1)</script>", "🚗💥", "a" * 5000, "km km km 2015 del del", "\n\n\t", "1" * 40 + " km"):
        r = P.leggi_voce(t)
        assert isinstance(r["difetti"], list) and (r.get("km") is None or 0 < r["km"] <= 1_500_000)


# ================================================================== 2. conto (senza database)
def _conto(R=15000, reg=None, danni=(), conf=14, fonte="commercianti", v=None):
    return P.calcola(v or {"anno": 2018, "km": 90000, "carburante": "diesel"},
                     {"mercato": R, "confronti": conf, "fonte": fonte}, {"giorni_vendita": 30}, list(danni), [], reg, oggi=OGGI)


@pytest.mark.parametrize("sconto", [0, 5, 10, 15, 19.5])
def test_sempre_almeno_20_per_cento_sotto_anche_con_regole_vecchie(sconto):
    """Una regola salvata prima (sconto minimo 5%) non porta il ritiro oltre l'80% della rivendita."""
    reg = {"sconto_minimo_pct": sconto, "margine_min": 0, "margine_pct": 0, "passaggio": 0, "preparazione": 0,
           "garanzia_min": 0, "garanzia_pct": 0, "pubblicita": 0, "trattativa_pct": 0, "iva_margine": False}
    c = _conto(20000, reg, v={"anno": 2024, "km": 10000, "carburante": "benzina"}, conf=30)
    assert c["prezzo_max"] <= 16000 and c["al_tetto"] and c["sotto_mercato_pct"] >= 20
    assert any(v["chiave"] == "tetto" and "20%" in v["nome"] for v in c["voci"])


@pytest.mark.parametrize("seed", range(4))
def test_conto_casuale_mai_sopra_80_per_cento_e_offerta_sotto_il_massimo(seed):
    rnd = random.Random(seed)
    tab = P.costi_tabella({})
    for _ in range(250):
        R = rnd.randint(1500, 90000)
        reg = {k: rnd.uniform(lo, hi) for k, (lo, hi) in P.LIMITI.items()}
        reg["garanzia_max"] = max(reg["garanzia_max"], reg["garanzia_min"])
        danni = [P.voce_danno(rnd.choice(list(P.RIPRISTINO)), rnd.randint(1, 3), tabella=tab) for _ in range(rnd.randint(0, 4))]
        v = {"anno": rnd.randint(2005, 2026), "km": rnd.randint(1000, 320000), "carburante": rnd.choice(P.CARBURANTI)}
        c = _conto(R, reg, danni, conf=rnd.randint(1, 30), v=v)
        assert 0 <= c["prezzo_max"] <= R * 0.8 and c["prezzo_max"] % 100 == 0
        assert 0 <= c["offerta"] <= c["prezzo_max"] and c["offerta"] % 100 == 0
        assert c["non_conviene"] == (c["prezzo_max"] <= 0)


def test_limite_della_regola_parte_da_20():
    assert P.LIMITI["sconto_minimo_pct"][0] == 20 == P.SCONTO_MINIMO_ASSOLUTO


@pytest.mark.parametrize("m,ok", [({"mercato": 12000, "confronti": 1, "fonte": "commercianti"}, True),
                                  ({"mercato": 12000, "confronti": 0, "fonte": "commercianti"}, False),
                                  ({"mercato": 12000, "confronti": 2, "fonte": "stima"}, False),
                                  ({"mercato": 12000, "confronti": 3, "fonte": "stima"}, True),
                                  ({"mercato": 120, "confronti": 20, "fonte": "commercianti"}, False),
                                  ({"mercato": 9_000_000, "confronti": 20, "fonte": "commercianti"}, False),
                                  ({"mercato": "abc", "confronti": 20}, False), (None, False), ("12000", False)])
def test_nessun_numero_senza_auto_simili(m, ok):
    assert bool(P.mercato_affidabile(m)) is ok


def test_frase_per_la_voce_dice_massimo_e_offerta():
    c = _conto(15000, danni=[P.voce_danno("frizione")])
    f = P.frase(c)
    assert f.startswith(f"Ritirala al massimo a {P.eur(c['prezzo_max'])}, parti offrendo {P.eur(c['offerta'])}")
    assert "la frizione da fare (900 €)" in f


# ================================================================== 3. con il database
def _pronto(mercato=15000):
    db = _db()
    if db is None:
        pytest.skip("Postgres non disponibile")
    _pulisci(db)
    db.execute("DELETE FROM studio_su_misura")
    _finti(mercato)
    return db


@pytest.fixture(autouse=True)
def _dopo():
    yield
    _via_finti()


def _valutata(db, testo="Golf diesel del 2018, 90.000 km, graffio sulla portiera", **kw):
    out = C.esegui(db, U1, "valuta_permuta", {"testo": testo, "marca": "Volkswagen", "modello": "Golf", "nuova": True, **kw})
    assert not out.get("errore"), out
    return out


def test_valuta_e_conto_sotto_80_per_cento():
    db = _pronto()
    out = _valutata(db)
    assert out["km"] == 90000 and out["PREZZO_MASSIMO_DI_RITIRO_riservato_al_salone"] <= 12000
    assert out["offerta_di_partenza"] < out["PREZZO_MASSIMO_DI_RITIRO_riservato_al_salone"]


def test_senza_auto_simili_nessun_numero():
    db = _pronto()
    P.MERCATO = lambda conn, did, v: {"mercato": 14000, "confronti": 0, "fonte": "commercianti"}
    out = _valutata(db)
    assert "PREZZO_MASSIMO_DI_RITIRO_riservato_al_salone" not in out and "non me lo invento" in out["nota"]
    P.MERCATO = lambda conn, did, v: {"mercato": 14000, "confronti": 2, "fonte": "stima"}
    out = _valutata(db)
    assert "PREZZO_MASSIMO_DI_RITIRO_riservato_al_salone" not in out
    r = db.execute("SELECT prezzo_max, calcolo FROM studio_permute WHERE id=%s", (out["permuta_id"],)).fetchone()
    assert r["prezzo_max"] is None and r["calcolo"] is None
    P.MERCATO = lambda conn, did, v: {"mercato": 14000, "confronti": 6, "fonte": "stima"}
    assert _valutata(db)["PREZZO_MASSIMO_DI_RITIRO_riservato_al_salone"] > 0


def test_prudenza_del_salone_abbassa_il_ritiro():
    db = _pronto()
    senza = _valutata(db)["PREZZO_MASSIMO_DI_RITIRO_riservato_al_salone"]
    db.execute("INSERT INTO studio_su_misura (dealer_id, parametri) VALUES (1, %s::jsonb)", (json.dumps({"prudenza_stime_pct": 10}),))
    con = _valutata(db)
    assert con["rivendita_in_zona"] == 13500 and con["PREZZO_MASSIMO_DI_RITIRO_riservato_al_salone"] < senza
    assert "10% più prudente" in con["frase"]
    calc = db.execute("SELECT calcolo FROM studio_permute WHERE id=%s", (con["permuta_id"],)).fetchone()["calcolo"]
    calc = calc if isinstance(calc, dict) else json.loads(calc)
    assert calc["prudenza_pct"] == 10
    # l'altro salone non ha la prudenza
    out2 = C.esegui(db, U2, "valuta_permuta", {"testo": "Golf diesel del 2018, 90.000 km, graffio sulla portiera",
                                              "marca": "Volkswagen", "modello": "Golf", "nuova": True})
    assert out2.get("rivendita_in_zona") == 15000, out2


def test_regola_vecchia_salvata_al_5_per_cento_resta_sotto_80():
    db = _pronto(20000)
    db.execute("INSERT INTO studio_permute_regole (dealer_id, parametri) VALUES (1, %s::jsonb)",
               (json.dumps({"sconto_minimo_pct": 5, "margine_min": 0, "margine_pct": 0}),))
    out = _valutata(db, "Golf benzina del 2025, 5.000 km, tagliandi fatti", carburante="benzina")
    assert out["PREZZO_MASSIMO_DI_RITIRO_riservato_al_salone"] <= 16000
    with pytest.raises(D.Errore):
        P.salva_regole(db, 1, {"sconto_minimo_pct": 10})
    assert P.salva_regole(db, 1, {"sconto_minimo_pct": "25%"})["regole"]["sconto_minimo_pct"] == 25


def test_aggiorna_su_permuta_ritirata_non_cambia_niente():
    db = _pronto()
    out = _valutata(db)
    pid = out["permuta_id"]
    az = C.prepara_azione(db, 1, "ritira_permuta", {"permuta_id": pid, "prezzo": 7000})
    assert C.decidi(db, U1, az["azione_id"], True)["ok"]
    note = db.execute("SELECT note, danni FROM studio_permute WHERE id=%s", (pid,)).fetchone()
    res = C.esegui(db, U1, "aggiorna_permuta", {"permuta_id": pid, "testo": "ha anche il parabrezza crepato"})
    assert "già stata ritirata" in res["errore"]
    res = C.esegui(db, U1, "valuta_permuta", {"permuta_id": pid, "testo": "e la frizione"})
    assert "già stata ritirata" in res["errore"]
    with pytest.raises(D.Errore):
        P._danno(db, 1, {"id": pid, "indice": 0, "tolto": True})
    with pytest.raises(D.Errore):
        P._cliente_post(db, 1, {"id": pid, "cliente": "Mario Bianchi"})
    assert db.execute("SELECT note, danni FROM studio_permute WHERE id=%s", (pid,)).fetchone() == note


def test_ritiro_due_si_una_sola_auto_nello_stock():
    db = _pronto()
    pid = _valutata(db)["permuta_id"]
    a1 = C.prepara_azione(db, 1, "ritira_permuta", {"permuta_id": pid, "prezzo": "6.500"})
    assert a1["in_attesa_conferma"] and "6.500" in a1["riassunto"]
    # due ritiri insieme (tasto e voce): vince il primo
    r1 = P.ritira(db, U1, {"permuta_id": pid, "prezzo": 6500})
    r2 = P.ritira(db, U1, {"permuta_id": pid, "prezzo": 6500})
    assert r1["ok"] and r2["ok"] is False and "già nello stock" in r2["motivo"]
    assert db.execute("SELECT count(*) AS n FROM gestionale_auto WHERE origine='permuta'").fetchone()["n"] == 1
    fine = C.decidi(db, U1, a1["azione_id"], True)                         # il sì arrivato dopo
    assert "già nello stock" in fine["risposta"]
    assert db.execute("SELECT count(*) AS n FROM gestionale_auto WHERE origine='permuta'").fetchone()["n"] == 1
    assert db.execute("SELECT count(*) AS n FROM studio_lavori").fetchone()["n"] == 1


def test_ritiro_prezzo_assurdo_o_detto_male():
    db = _pronto()
    pid = _valutata(db)["permuta_id"]
    for p in ("50", "9.000.000", "boh"):
        out = C.prepara_azione(db, 1, "ritira_permuta", {"permuta_id": pid, "prezzo": p})
        assert out.get("errore"), (p, out)
    out = C.prepara_azione(db, 1, "ritira_permuta", {"permuta_id": pid, "prezzo": "13 mila"})
    assert "sopra il tuo massimo" in out["riassunto"]


def test_frase_cliente_mai_il_prezzo_massimo():
    db = _pronto()
    out = _valutata(db, cliente="Mario Rossi", telefono="3331112222")
    mx = out["PREZZO_MASSIMO_DI_RITIRO_riservato_al_salone"]
    f = C.esegui(db, U1, "frase_permuta_cliente", {"permuta_id": out["permuta_id"]})
    assert P.eur(out["offerta_di_partenza"]) in f["frase"] and P.eur(mx) not in f["frase"]
    assert str(mx) not in f["whatsapp"].replace(".", "") or mx == out["offerta_di_partenza"]
    assert "Buongiorno Mario" in f["frase"]


def test_permuta_di_un_altro_salone_invisibile():
    db = _pronto()
    pid = _valutata(db)["permuta_id"]
    for nome, a in (("aggiorna_permuta", {"permuta_id": pid, "testo": "graffio"}), ("frase_permuta_cliente", {"permuta_id": pid}),
                    ("ritira_permuta", {"permuta_id": pid, "prezzo": 5000})):
        assert C.esegui(db, U2, nome, a)["errore"] == "permuta non trovata"
    assert P.elenco(db, 2)["permute"] == []


def test_aggiorna_dice_la_differenza():
    db = _pronto()
    out = _valutata(db)
    agg = C.esegui(db, U1, "aggiorna_permuta", {"permuta_id": out["permuta_id"], "testo": "ha anche il parabrezza crepato"})
    assert agg["differenza"] < 0 and agg["prima"] == out["PREZZO_MASSIMO_DI_RITIRO_riservato_al_salone"]
    agg2 = C.esegui(db, U1, "aggiorna_permuta", {"permuta_id": out["permuta_id"], "testo": "non ha graffi"})
    assert not agg2.get("errore") and "differenza" not in agg2                 # negato: il conto non cambia
