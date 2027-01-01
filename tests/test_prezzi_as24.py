"""01/01: il prezzo di mercato è quello di AutoScout24, non il sistema interno. Pagine finte, niente rete."""
from contextlib import contextmanager

import pytest

from dealfinder.web import prezzi_as24 as PA
from dealfinder.web import stock_as24 as AS

BMW = {"marca": "BMW", "modello": "318", "anno": 2015, "km": 120000, "carburante": "diesel", "cambio": "automatico", "potenza_kw": 110}


def ann(i, prezzo, km=120000, anno=2015, modello="318", kw=110, fuel="Diesel", cambio="Automatico", tipo="Dealer"):
    return {"id": str(i), "url": f"/annunci/{i}", "vehicle": {"make": "BMW", "model": modello, "modelVersionInput": "d Touring", "fuel": fuel, "transmission": cambio},
            "tracking": {"price": str(prezzo), "mileage": str(km), "firstRegistration": f"03-{anno}"}, "seller": {"type": tipo}, "location": {"zip": "20100", "city": "Milano"},
            "vehicleDetails": [{"iconName": "speedometer", "data": f"{kw} kW (150 CV)"}]}


@pytest.fixture(autouse=True)
def pulita():
    PA._CACHE.clear()


TRE = [ann(1, 10900), ann(2, 10500, 125000), ann(3, 11400, 110000)]


def test_media_di_autoscout_sulle_auto_davvero_uguali():
    altre = [ann(4, 25000, modello="330", kw=190), ann(5, 7000, anno=2011), ann(6, 5000, 240000), ann(7, 9000, fuel="Benzina"), ann(8, 8000, cambio="Manuale"), ann(9, 7500, tipo="private")]
    visti = []
    medie = {"1": 10700, "2": 10600, "3": 11000}

    def apri(u):
        visti.append(u)
        return {"medio": medie[u[-1]], "fasce": [{"da": 1, "a": 10000, "etichetta": "Ottimo prezzo"}, {"da": 10001, "a": 11500, "etichetta": "Buon prezzo"}]}
    m = PA.cerca(BMW, lambda url: visti.append(url) or TRE + altre, apri)
    assert (m["mercato"], m["confronti"], m["fonte"], m["veloce"], m["alto"], m["da"], m["a"]) == (10700, 3, "autoscout24", 10000, 11500, 10500, 11400)
    assert "/lst/bmw/318?" in visti[0] and "cy=I" in visti[0] and "custtype=D" in visti[0] and len(visti) == 4
    PA.cerca(BMW, lambda url: 1 / 0, apri)                                   # un giorno in memoria: il sito non si rilegge


def test_senza_media_vale_la_mediana_dei_prezzi_e_con_poche_auto_niente():
    assert PA.cerca(BMW, lambda u: TRE, lambda u: {})["mercato"] == 10900
    PA._CACHE.clear()
    giri = []
    assert PA.cerca(BMW, lambda u: giri.append(u) or TRE[:2], lambda u: {"medio": 1}) is None and len(giri) == 2     # prima stretta, poi larga
    assert PA.cerca({"marca": "BMW", "modello": "318"}, lambda u: TRE) is None
    assert PA.cerca({**BMW, "origine_url": "https://www.autoscout24.it/annunci/1"}, lambda u: TRE, lambda u: {}) is None   # mai confrontata con sé stessa


def test_jarvis_usa_autoscout_e_se_manca_lo_dice(monkeypatch):
    from dealfinder.web import assistente
    monkeypatch.setattr(assistente, "prezzo_mercato", lambda c, u, a: {"ok": True, "giusto": 7700})
    monkeypatch.setattr(PA, "cerca", lambda v: {"mercato": 10700, "confronti": 3, "metodo": "prezzo medio di AutoScout24", "veloce": None, "alto": 11500})
    r = PA.strumento(None, {"id": 1}, {"marca": "BMW", "modello": "318", "anno": 2015})
    assert r["giusto"] == 10700 and "AutoScout24" in r["fonte"] and "veloce" not in r and "non_e_autoscout24" not in r
    monkeypatch.setattr(PA, "cerca", lambda v: None)
    r = PA.strumento(None, {"id": 1}, {"marca": "BMW", "modello": "318", "anno": 2015})
    assert r["giusto"] == 7700 and "stima di Skovo" in r["non_e_autoscout24"]
    from dealfinder.web import studio_cervello_strumenti as ST
    t = next(x for x in ST._scovo() if x["name"] == "prezzo_mercato") if hasattr(ST, "_scovo") else None
    assert t is None or "AutoScout24" in t["description"]


def test_lo_stock_usa_autoscout_ovunque():
    from tests import pg_vero
    db = pg_vero.nuovo_db("prezzi_as24_prova")
    if db is None:
        return
    db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
    db.execute("INSERT INTO dealers (name) VALUES ('Prova')")
    pg_vero.migra_studio(db)
    from dealfinder.web import gestionale as G
    from dealfinder.web import studio_dati as D
    from tests.test_stock_as24 import pagina
    for o, url in (("autoscout24", "https://www.autoscout24.it/annunci/a"), ("manuale", None)):
        db.execute("INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, anno, km, carburante, prezzo, origine, origine_url) "
                   "VALUES (1,'in_vendita','BMW','318',2015,120000,'diesel',9000,%s,%s)", (o, url))

    @contextmanager
    def connetti():
        yield db
    cercate = []
    n = AS.aggiorna(1, connetti, lambda u: (200, pagina()), pausa=0,
                    cerca=lambda v: cercate.append(v["id"]) or {"mercato": 10700, "confronti": 6, "metodo": "prezzo medio di AutoScout24"})
    assert n["lette"] == 1 and n["simili"] == 1 and cercate == [2]
    for aid, atteso in ((1, 39100), (2, 10700)):
        G._salva_mercato(db, aid, {"mercato": 7700, "fonte": "commercianti"})                 # il sistema interno non vince più
        m = db.execute("SELECT mercato FROM gestionale_auto WHERE id=%s", (aid,)).fetchone()["mercato"]
        assert D.prezzo_giusto(m) == atteso and "AutoScout24" in str(m)
    a = next(x for x in D.stock(db, 1, {"stato": "tutte"})["auto"] if x["id"] == 2)["autoscout24"]
    assert (a["medio"], a["differenza"], a["medio_da"]) == (10700, -1700, "6 auto uguali")
    AS.cerca_simili(1, connetti, lambda v: 1 / 0, 0)                                           # già cercata: non si rifà ogni giorno


def test_permuta_e_targa_partono_da_autoscout(monkeypatch):
    from dealfinder.web import studio_permuta as P
    monkeypatch.setattr(PA, "cerca", lambda v: {"mercato": 10700, "confronti": 3, "fonte": "autoscout24", "metodo": "prezzo medio di AutoScout24", "veloce": 10000, "alto": 11500})
    m = P.mercato_per(None, 1, BMW)
    assert m["mercato"] == 10700 and P.mercato_affidabile(m)
    out = PA.dalla_targa(lambda c, u, a: {"ok": True, "auto": BMW, "prezzi": {"ok": True, "giusto": 7700}})(None, {"id": 1}, {"targa": "AB123CD", "km": 120000})
    assert out["prezzi"]["giusto"] == 10700 and out["prezzi"]["veloce"] == 10000 and "AutoScout24" in out["prezzi"]["fonte"]
    monkeypatch.setattr(PA, "cerca", lambda v: None)
    out = PA.dalla_targa(lambda c, u, a: {"ok": True, "auto": BMW, "prezzi": {"ok": True, "giusto": 7700}})(None, {"id": 1}, {})
    assert out["prezzi"]["giusto"] == 7700 and "stima di Skovo" in out["prezzi"]["non_e_autoscout24"]
