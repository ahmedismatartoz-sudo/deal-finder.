"""01/01: stock collegato ad AutoScout24 e a Carmove. Postgres vero dei test, pagine e browser finti."""
from contextlib import contextmanager
from datetime import timedelta
from types import SimpleNamespace

import pytest

from dealfinder.web import studio_collegato as CO
from dealfinder.web import studio_dati as D


def s(i, prezzo=10000, marca="BMW", modello="318", anno=2015, km=120000):
    return {"origine": "autoscout24", "origine_id": str(i), "origine_url": f"https://www.autoscout24.it/annunci/{i}", "marca": marca, "modello": modello, "versione": "d Touring",
            "anno": anno, "km": km, "carburante": "diesel", "cambio": "automatico", "potenza_kw": 110, "prezzo": prezzo, "descrizione": None, "foto": []}


PAGINA = [s(1), s(2, 15000, "Audi", "A3", 2018, 80000), s(3, 20000, "Audi", "Q3", 2019, 60000)]


@pytest.fixture
def db():
    from tests import pg_vero
    d = pg_vero.nuovo_db("collegato_prova")
    if d is None:
        pytest.skip("niente Postgres")
    d.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}', lat FLOAT, lon FLOAT, pos_comune TEXT, pos_fonte TEXT, pos_at TIMESTAMPTZ)")
    d.execute("INSERT INTO dealers (name) VALUES ('Prova')")
    pg_vero.migra_studio(d)
    CO._salva(d, 1, {"as24": "https://www.autoscout24.it/concessionari/prova", "carmove": True, "dal": (D.ora() - timedelta(hours=1)).isoformat()})
    return d


def stock(db):
    return [dict(r) for r in db.execute("SELECT id, stato, modello, prezzo, origine_id FROM gestionale_auto ORDER BY id").fetchall()]


def avvisi(db):
    return [r["titolo"] for r in db.execute("SELECT titolo FROM studio_avvisi ORDER BY id").fetchall()]


def test_auto_nuova_compare_prezzo_segue_sparita_si_chiede(db):
    db.execute("INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, anno, km, prezzo, origine, origine_id) VALUES (1,'bozza','BMW','318',2015,120000,10000,'autoscout24','1')")
    db.execute("INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, anno, km, prezzo) VALUES (1,'in_vendita','Audi','A3',2018,80050,15000)")      # messa a mano: si aggancia
    out = CO.allinea(db, 1, PAGINA, prima_volta=True)
    assert [x["auto"] for x in out["nuove"]] == ["Audi Q3 2019"] and avvisi(db) == []
    assert [(x["stato"], x["origine_id"]) for x in stock(db)] == [("in_vendita", "1"), ("in_vendita", "2"), ("in_vendita", "3")]
    db.execute("UPDATE gestionale_auto SET prezzo=19000 WHERE origine_id='3'")                        # cambiato solo in Skovo: resta
    out = CO.allinea(db, 1, [s(1, 9500), PAGINA[1], PAGINA[2], s(4, 7000, "Fiat", "Panda", 2016, 50000)])
    assert [x["prezzo"] for x in stock(db)] == [9500, 15000, 19000, 7000] and len(out["nuove"]) == 1
    assert CO.allinea(db, 1, PAGINA[1:] + [s(4, 7000, "Fiat", "Panda", 2016, 50000)])["sparite"] == []                       # una volta può essere un caso
    out = CO.allinea(db, 1, PAGINA[1:] + [s(4, 7000, "Fiat", "Panda", 2016, 50000)])
    assert [x["auto"] for x in out["sparite"]] == ["BMW 318 2015"] and stock(db)[0]["stato"] == "in_vendita"          # mai venduta da sola
    assert any("non è più su AutoScout24" in t for t in avvisi(db)) and any("Nuova da AutoScout24" in t for t in avvisi(db))


def test_ripubblicata_con_un_altro_numero_niente_doppione_e_pagina_a_meta(db):
    CO.allinea(db, 1, PAGINA, prima_volta=True)
    CO.allinea(db, 1, [s(99), PAGINA[1], PAGINA[2]])
    assert len(stock(db)) == 3 and stock(db)[0]["origine_id"] == "99"
    for _ in range(3):
        assert CO.allinea(db, 1, [s(99)])["sparite"] == []                                            # una su tre: pagina a metà
    db.execute("UPDATE gestionale_auto SET stato='venduta', venduta_il=now() WHERE origine_id='2'")
    CO.allinea(db, 1, [s(99), s(77, 15000, "Audi", "A3", 2018, 80000), PAGINA[2]])
    assert len(stock(db)) == 3                                                                        # venduta e ancora online con un altro numero: non rinasce


def test_venduta_parte_carmove_una_alla_volta(db):
    CO.allinea(db, 1, PAGINA, prima_volta=True)
    db.execute("UPDATE gestionale_auto SET stato='venduta', venduta_il=now() - interval '5 minutes' WHERE origine_id IN ('1','2')")
    db.execute("UPDATE gestionale_auto SET stato='venduta', venduta_il=now() - interval '3 days' WHERE origine_id='3'")        # venduta prima del collegamento: non si tocca
    fatti = []

    def parti(o):
        fatti.append(o)
        return SimpleNamespace(carmove=None)
    assert CO.togli_vendute(db, 1, parti=parti) == 1 and CO.togli_vendute(db, 1, parti=parti) == 0 and "BMW 318" in fatti[0] and "120000 km" in fatti[0]
    CO._finito(db, 1, 1, True, "Segnata venduta")
    assert CO.togli_vendute(db, 1, parti=parti) == 1 and "Audi A3" in fatti[1] and len(fatti) == 2
    CO._finito(db, 1, 2, False, "due auto uguali")
    assert CO.togli_vendute(db, 1, parti=parti) == 0 and "Audi A3 2018: non tolta da Carmove" in avvisi(db)
    r = CO.stock_collegato(db, {"id": 1}, {"azione": "riprova_carmove"})
    assert r["vendute_da_togliere"] == 1 and CO.togli_vendute(db, 1, parti=parti) == 1


def test_appena_venduta_aspetta_e_chrome_chiuso_lo_dice(db, monkeypatch):
    from dealfinder.web import studio_browser as B
    CO.allinea(db, 1, PAGINA, prima_volta=True)
    db.execute("UPDATE gestionale_auto SET stato='venduta', venduta_il=now() WHERE origine_id='1'")
    monkeypatch.setattr(B, "prontezza", lambda c, d: {"stato": "chiuso"})
    assert CO.togli_vendute(db, 1) == 0 and avvisi(db) == []
    assert CO.togli_vendute(db, 1, D.ora() + timedelta(minutes=3)) == 0 and "appena posso" in avvisi(db)[0]
    visti = []
    monkeypatch.setattr(B, "prontezza", lambda c, d: {"stato": "pronta"})
    monkeypatch.setattr(B, "_parti", lambda c, d, o, sito, auto, r, preautorizzato: visti.append((sito, r, preautorizzato)) or (SimpleNamespace(), "", ""))
    assert CO.togli_vendute(db, 1, D.ora() + timedelta(minutes=3)) == 1 and visti == [("app.carmove.it", "estensione", True)]


def test_collega_a_voce_e_giro(db, monkeypatch):
    partiti = []
    monkeypatch.setattr(CO, "sincronizza", lambda d, **k: partiti.append((d, k)))
    with pytest.raises(D.Errore):
        CO.stock_collegato(db, {"id": 1}, {"azione": "collega", "link": "https://www.google.it/x"})
    r = CO.stock_collegato(db, {"id": 1}, {"azione": "collega", "link": "https://www.autoscout24.it/concessionari/gruppo-santacroce", "carmove": True})
    assert r["autoscout24"].endswith("gruppo-santacroce") and r["carmove"] is True
    assert CO.stock_collegato(db, {"id": 1}, {"azione": "collega", "zona": "Cuneo"})["zona_affari"] == "100 km da Cuneo"
    from dealfinder.geo import km, PROVINCE
    from dealfinder.zone import province_lettura
    p = db.execute("SELECT lat, lon FROM dealers WHERE id=1").fetchone()
    vicine = {k for k, c in PROVINCE.items() if km((p["lat"], p["lon"]), c) <= 100}
    assert vicine == {"CN", "TO", "AT", "SV", "IM"} and vicine <= province_lettura()               # tutte già lette dal deal finder
    giri = []
    giorno = D.ora().replace(hour=11)
    assert CO.giro(db, giorno, sincro=giri.append, vendute=lambda c, d, q: 0) == 1 and giri == [1]
    CO._salva(db, 1, {"letto": giorno.isoformat()})
    assert CO.giro(db, giorno + timedelta(minutes=5), sincro=giri.append, vendute=lambda c, d, q: 0) == 0
    assert CO.giro(db, giorno.replace(hour=23), sincro=giri.append, vendute=lambda c, d, q: 0) == 0
    CO.stock_collegato(db, {"id": 1}, {"azione": "scollega"})
    assert CO.giro(db, giorno + timedelta(hours=2), sincro=giri.append) == 0


def test_lettura_intera_finta(db):
    @contextmanager
    def connetti():
        yield db
    assert len(CO.sincronizza(1, connetti, lambda u: PAGINA, prima_volta=True)["nuove"]) == 3
    assert CO.sincronizza(1, connetti, lambda u: [])["errore"] and len(stock(db)) == 3 and CO.leggi(db, 1)["errore"]
