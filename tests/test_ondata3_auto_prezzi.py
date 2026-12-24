"""Ondata 3, area "auto": prezzi dello stock (studio_prezzi) e stock del salone (studio_dati.stock / cambia_prezzo /
vendi_auto).

Casi limite: numeri detti a parole ("tre per cento", "mille"), prezzi assurdi (1 €, 900.000 € per una Golf, mercato
di 1 €), pavimento costo + 500 su stock casuali, arrotondamenti commerciali, annulla dopo una vendita, due sì sullo
stesso piano, controllo del mattino di notte, portali da aggiornare, auto vendute due volte, isolamento tra saloni.
Postgres vero tramite i fixture di test_studio_prezzi (senza Postgres quei test non fanno nulla)."""
from __future__ import annotations

import random
from datetime import datetime

import pytest

from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_prezzi as P
from tests.test_studio_prezzi import REG, U1, U2, _auto, _db, _prezzo, _pubblica, _pulisci

P.AGGIORNA_MERCATO = False


def _e_commerciale(x):
    return (x % 1000) in (500, 900) or (x < 5000 and x % 100 == 90)


# ================================================================== 1. numeri detti a voce (senza database)
@pytest.mark.parametrize("detto,n", [("tre", 3), ("mille", 1000), ("cinquecento", 500), ("duemilacinquecento", 2500),
                                     ("tre e mezzo", 3.5), ("3 per cento", 3), ("ventotto", 28), ("novecento", 900),
                                     ("ottocento", 800), ("quindicimila", 15000), ("meno tre", -3), ("1.500", 1500),
                                     ("2,5", 2.5), ("12k", 12000), ("trentuno", 31)])
def test_numero_detto(detto, n):
    assert P.numero_detto(detto) == n


@pytest.mark.parametrize("detto", ["boh", "tanti", "", "tre mele", "<b>3</b>", None])
def test_numero_detto_senza_senso(detto):
    assert P.numero_detto(detto) is None


@pytest.mark.parametrize("a,atteso", [({"percentuale": "tre per cento"}, ("percentuale", "pct", 3.0)),
                                      ({"percentuale": "3 percento"}, ("percentuale", "pct", 3.0)),
                                      ({"percentuale": "meno cinque"}, ("percentuale", "pct", -5.0)),
                                      ({"euro": "mille"}, ("importo", "euro", 1000)),
                                      ({"euro": "cinquecento euro"}, ("importo", "euro", 500)),
                                      ({"importo": "duemila"}, ("importo", "euro", 2000))])
def test_comando_a_parole(a, atteso):
    c = P.leggi_comando(a)
    assert (c["modo"], atteso[1], c[atteso[1]]) == atteso


@pytest.mark.parametrize("a", [{"percentuale": "cinquanta"}, {"euro": "trentamila"}, {"percentuale": "tante"}])
def test_comando_a_parole_fuori_limite(a):
    with pytest.raises(D.Errore):
        P.leggi_comando(a)


# ================================================================== 2. prezzi assurdi (senza database)
S = {"modo": "sistema"}


@pytest.mark.parametrize("prima,mercato", [(1, 15000), (250, None), (2_500_000, None), (900_000, 15000), (12000, 1),
                                           (3000, 15000), (60000, 15000)])
def test_prezzo_assurdo_non_si_tocca(prima, mercato):
    for cmd in (S, {"modo": "mercato"}, {"modo": "ferme", "giorni_min": 30}):
        r = P.consiglia({"id": 1, "prezzo": prima, "mercato": mercato, "giorni": 95}, cmd, REG)
        if mercato == 1:                                                        # mercato di 1 €: come se non ci fosse
            assert r["mercato"] is None and (not r["cambia"] or r["dopo"] >= prima * 0.9)
        else:
            assert not r["cambia"] and r.get("da_controllare") and "controllare" in r["motivo"]


def test_prezzo_normale_dentro_la_scala_si_sistema():
    r = P.consiglia({"id": 1, "prezzo": 16900, "mercato": 15000, "giorni": 5, "comprata_a": 9000}, S, REG)
    assert r["cambia"] and r["dopo"] == 14900 and not r.get("da_controllare")
    r = P.consiglia({"id": 1, "prezzo": 16900, "mercato": 15000, "giorni": 5}, S, REG)   # senza costo: al massimo -10%
    assert r["cambia"] and r["dopo"] == 15500


def test_piano_conta_le_assurde_tra_quelle_che_non_cambiano():
    st = [{"id": 1, "titolo": "Golf", "prezzo": 1, "mercato": 14000, "giorni": 10},
          {"id": 2, "titolo": "Panda", "prezzo": 8900, "mercato": 7000, "giorni": 10}]
    p = P.piano_da_stock(st, S, REG)
    assert [r["auto_id"] for r in p["righe"]] == [2]
    assert [r["auto_id"] for r in p["invariate"]] == [1] and "controllare" in p["invariate"][0]["motivo"]


# ================================================================== 3. pavimento, arrotondamenti, alzare (senza database)
CMDS = [S, {"modo": "ferme", "giorni_min": 30}, {"modo": "mercato"}, {"modo": "percentuale", "pct": 8},
        {"modo": "percentuale", "pct": -6}, {"modo": "importo", "euro": 1500}, {"modo": "importo", "euro": -700}]


@pytest.mark.parametrize("seed", range(6))
def test_pavimento_costo_piu_500_su_stock_casuali(seed):
    rnd = random.Random(seed)
    for _ in range(300):
        prezzo = rnd.randint(300, 60000)
        comprata = rnd.choice([None, int(prezzo * rnd.uniform(0.5, 1.1))])
        a = {"id": 1, "prezzo": prezzo, "mercato": rnd.choice([None, int(prezzo * rnd.uniform(0.6, 1.4))]),
             "giorni": rnd.randint(0, 200), "comprata_a": comprata, "costo_lavori": rnd.choice([0, 300, 1200])}
        for cmd in CMDS:
            r = P.consiglia(a, cmd, REG)
            if not r["cambia"]:
                assert r["dopo"] == prezzo
                continue
            if r["dopo"] < prezzo:                                              # abbassando: mai sotto costo + 500
                mn = P.minimo(a, REG)
                assert r["dopo"] >= max(mn or 0, D.PREZZO_MIN), (a, cmd, r)
            if cmd["modo"] in ("sistema", "ferme", "mercato", "percentuale") and "al massimo" not in r["motivo"]:
                # 23/12: «alza del 6%» che l'arrotondamento commerciale annullava va ai 50 € più vicini
                alza50 = cmd["modo"] == "percentuale" and r["dopo"] > prezzo and r["dopo"] % 50 == 0
                assert _e_commerciale(r["dopo"]) or alza50, (a, cmd, r)        # arrotondamento commerciale
            if cmd["modo"] in ("sistema", "mercato") and r["dopo"] > prezzo and a["mercato"]:
                assert r["dopo"] <= a["mercato"], (a, cmd, r)                  # alzando mai sopra il mercato
            assert abs(r["differenza"]) >= (P.MIN_CAMBIO_ESPLICITO if cmd["modo"] in ("percentuale", "importo") else P.MIN_CAMBIO)


def test_ferme_non_alza_mai():
    rnd = random.Random(7)
    for _ in range(500):
        p = rnd.randint(2000, 40000)
        a = {"id": 1, "prezzo": p, "mercato": int(p * rnd.uniform(0.7, 1.4)), "giorni": rnd.randint(30, 200)}
        r = P.consiglia(a, {"modo": "ferme", "giorni_min": 30}, REG)
        assert r["dopo"] <= p


def test_riassunto_con_tante_auto():
    righe = [{"titolo": f"Auto {i}", "prima": 10000 + i, "dopo": 9500} for i in range(9)]
    t = P.riassunto({"righe": righe, "differenza": -4536})
    assert t.startswith("cambio il prezzo di 9 auto (-4.536 € in totale)") and t.endswith("e altre 3")


def test_esito_annulla_dice_quelle_lasciate():
    t = P.esito_annulla({"tornate": 1, "lasciate": [{"titolo": "Golf"}], "per_portale": {}})
    assert "1 prezzo come prima" in t and "non la ho toccata" in t


# ================================================================== 4. con il database
def _pronto():
    db = _db()
    if db is None:
        pytest.skip("Postgres non disponibile")
    _pulisci(db)
    return db


def test_annulla_non_rimette_il_prezzo_a_un_auto_venduta():
    db = _pronto()
    golf = _auto(db, prezzo=16900, mercato=15000, comprata=9000)
    panda = _auto(db, marca="Fiat", modello="Panda", prezzo=8900, mercato=7500, comprata=5000)
    p = P.crea_piano(db, 1, {"modo": "sistema"})
    out = P.applica_piano(db, U1, {"piano_id": p["piano_id"]})
    assert out["cambiate"] == 2 and _prezzo(db, golf) == 14900
    D.vendi_auto(db, 1, {"id": golf, "prezzo_vendita": 14500})
    a = P.annulla_ultimo_piano(db, U1)
    assert a["ok"] and a["tornate"] == 1 and _prezzo(db, golf) == 14900 and _prezzo(db, panda) == 8900
    assert "venduta" in a["lasciate"][0]["perche"]
    assert db.execute("SELECT stato, venduta_a FROM gestionale_auto WHERE id=%s", (golf,)).fetchone() == \
        {"stato": "venduta", "venduta_a": 14500}


def test_due_si_sullo_stesso_piano_una_volta_sola():
    db = _pronto()
    golf = _auto(db, prezzo=16900, mercato=15000, comprata=9000)
    p = P.crea_piano(db, 1, {"modo": "sistema"})
    uno = P.applica_piano(db, U1, {"piano_id": p["piano_id"]})
    due = P.applica_piano(db, U1, {"piano_id": p["piano_id"]})
    assert uno["cambiate"] == 1 and due["ok"] is False and "già applicato" in due["motivo"]
    assert _prezzo(db, golf) == 14900
    assert db.execute("SELECT count(*) AS n FROM studio_prezzi_piani WHERE stato='applicato'").fetchone()["n"] == 1


def test_piano_di_un_altro_salone_non_si_applica_ne_si_annulla():
    db = _pronto()
    golf = _auto(db, prezzo=16900, mercato=15000, comprata=9000)
    p = P.crea_piano(db, 1, {"modo": "sistema"})
    with pytest.raises(D.Errore):
        P.applica_piano(db, U2, {"piano_id": p["piano_id"]})
    assert P.annulla_ultimo_piano(db, U2)["ok"] is False
    assert _prezzo(db, golf) == 16900


def test_auto_assurda_nello_stock_resta_e_si_segnala():
    db = _pronto()
    strana = _auto(db, prezzo=149000, mercato=14900)                     # uno zero in più
    golf = _auto(db, prezzo=16900, mercato=15000, comprata=9000)
    p = P._uscita_piano(P.crea_piano(db, 1, {"modo": "sistema"}))
    assert [r["auto_id"] for r in p["righe"]] == [golf]
    assert any(x["auto_id"] == strana and "controllare" in x["motivo"] for x in p["non_cambiano"])
    assert any(x["auto_id"] == strana for x in P.controllo(db, 1)["fuori_mercato"])


def test_abbassa_di_mille_a_parole_con_un_si():
    db = _pronto()
    golf = _auto(db, prezzo=14900, mercato=None, comprata=9000)
    az = C.prepara_azione(db, 1, "applica_piano", {"modo": "importo", "euro": "mille", "testo": "golf"})
    assert az["in_attesa_conferma"] and "14.900 € → 13.900 €" in az["riassunto"]
    assert _prezzo(db, golf) == 14900                                     # niente prima del sì
    C.decidi(db, U1, az["azione_id"], True)
    assert _prezzo(db, golf) == 13900


def test_abbassa_sotto_costo_si_ferma_al_pavimento():
    db = _pronto()
    golf = _auto(db, prezzo=10900, mercato=None, comprata=10000)          # pavimento 10.500
    az = C.prepara_azione(db, 1, "applica_piano", {"modo": "importo", "euro": 2000, "testo": "golf"})
    assert "10.900 € → 10.500 €" in az["riassunto"]
    C.decidi(db, U1, az["azione_id"], True)
    assert _prezzo(db, golf) == 10500


def test_portali_da_aggiornare_dopo_il_piano():
    db = _pronto()
    golf = _auto(db, prezzo=16900, mercato=15000, comprata=9000)
    _pubblica(db, golf, "autoscout24", 16900)
    _pubblica(db, golf, "subito", 16900)
    p = P.crea_piano(db, 1, {"modo": "sistema"})
    out = P.applica_piano(db, U1, {"piano_id": p["piano_id"]})
    assert out["per_portale"] == {"AutoScout24": 1, "Subito": 1}
    assert all(x["prezzo"] == 14900 and x["prezzo_portale"] == 16900 for x in out["portali_da_aggiornare"])
    t = P.esito_applica(out)
    assert "AutoScout24 1" in t and "annulla" in t


def test_controllo_mattino_mai_di_notte_e_una_volta_al_giorno():
    db = _pronto()
    _auto(db, prezzo=16900, mercato=15000, foto=1, descrizione="")
    notte = datetime(2026, 12, 14, 23, 10, tzinfo=D.ROMA)
    assert P.controllo_mattina(db, 1, notte) == 0
    assert db.execute("SELECT count(*) AS n FROM studio_prezzi_piani").fetchone()["n"] == 0
    giorno = datetime(2026, 12, 14, 9, 0, tzinfo=D.ROMA)
    assert P.controllo_mattina(db, 1, giorno) == 2
    assert P.controllo_mattina(db, 1, giorno) == 0
    t = [r["titolo"] for r in db.execute("SELECT titolo FROM studio_avvisi ORDER BY id").fetchall()]
    assert t[0].startswith("Prezzi: 1 auto da sistemare") and t[1].startswith("Stock da sistemare")


def test_controllo_mattino_senza_auto():
    db = _pronto()
    assert P.controllo_mattina(db, 1, datetime(2026, 12, 14, 9, 0, tzinfo=D.ROMA)) == 0


def test_regole_prezzi_a_parole_e_limiti():
    db = _pronto()
    assert P.salva_regole(db, 1, {"margine_min": "mille", "max_ribasso_pct": "otto"})["regole"] == \
        {"margine_min": 1000, "max_ribasso_pct": 8, "mattina": True}
    assert P.salva_regole(db, 1, {"margine_min": "1.000"})["regole"]["margine_min"] == 1000
    for v in ("-5", "30000", "boh"):
        with pytest.raises(D.Errore):
            P.salva_regole(db, 1, {"margine_min": v})
    assert P.regole(db, 2)["margine_min"] == P.MARGINE_MIN                  # l'altro salone non cambia
    db.execute("DELETE FROM studio_prezzi_regole")


# ------------------------------------------------------------------ stock
def test_stock_auto_senza_prezzo_e_senza_costo():
    db = _pronto()
    aid = _auto(db, prezzo=None, mercato=None)
    out = D.stock(db, 1, {})
    x = [a for a in out["auto"] if a["id"] == aid][0]
    assert x["margine_previsto"] is None and out["valore_vendita"] == 0


def test_stock_isolato_tra_saloni():
    db = _pronto()
    _auto(db, did=2, prezzo=9900)
    assert D.stock(db, 1, {})["totale"] == 0 and D.stock(db, 2, {})["totale"] == 1


def test_auto_venduta_due_volte():
    db = _pronto()
    golf = _auto(db, prezzo=14900, comprata=11000)
    uno = D.vendi_auto(db, 1, {"id": golf, "prezzo_vendita": "14.500"})
    quando = db.execute("SELECT venduta_il FROM gestionale_auto WHERE id=%s", (golf,)).fetchone()["venduta_il"]
    due = D.vendi_auto(db, 1, {"id": golf})
    assert uno["margine"] == 3500 and due.get("gia_venduta") and due["venduta_a"] == 14500
    r = db.execute("SELECT venduta_il, venduta_a FROM gestionale_auto WHERE id=%s", (golf,)).fetchone()
    assert r["venduta_il"] == quando and r["venduta_a"] == 14500           # data e prezzo restano


def test_cambia_prezzo_auto_venduta_o_assurdo():
    db = _pronto()
    golf = _auto(db, prezzo=14900, comprata=11000)
    for p in ("50", "3.000.000", "boh"):
        with pytest.raises(D.Errore):
            D.prepara_cambio_prezzo(db, 1, {"id": golf, "prezzo": p})
    out = D.cambia_prezzo(db, 1, {"id": golf, "prezzo": "10.900"})
    assert out["adesso"] == 10900 and "sotto quanto ti è costata" in out["attenzione"]
    D.vendi_auto(db, 1, {"id": golf, "prezzo_vendita": 10900})
    with pytest.raises(D.Errore):
        D.prepara_cambio_prezzo(db, 1, {"id": golf, "prezzo": 12000})


def test_cambia_prezzo_auto_di_un_altro_salone():
    db = _pronto()
    altra = _auto(db, did=2, prezzo=9900)
    with pytest.raises(D.Errore):
        D.cambia_prezzo(db, 1, {"id": altra, "prezzo": 5000})
    assert _prezzo(db, altra) == 9900
