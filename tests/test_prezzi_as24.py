"""01/01: il prezzo di mercato è quello di AutoScout24, non il sistema interno. Pagine finte, niente rete."""
from contextlib import contextmanager

import pytest

from dealfinder.web import prezzi_as24 as PA
from dealfinder.web import stock_as24 as AS

BMW = {"marca": "BMW", "modello": "318", "anno": 2015, "km": 120000, "carburante": "diesel", "cambio": "automatico", "potenza_kw": 110}


def ann(i, prezzo, km=120000, anno=2015, modello="318", kw=110, fuel="Diesel", cambio="Automatico", tipo="Dealer", marca="BMW", ver="d Touring"):
    return {"id": str(i), "url": f"/annunci/{i}", "vehicle": {"make": marca, "model": modello, "modelVersionInput": ver, "fuel": fuel, "transmission": cambio},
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
    monkeypatch.setattr(PA, "trova", lambda v: {"mercato": 10700, "confronti": 3, "metodo": "prezzo medio di AutoScout24", "veloce": None, "alto": 11500})
    r = PA.strumento(None, {"id": 1}, {"marca": "BMW", "modello": "318", "anno": 2015})
    assert r["giusto"] == 10700 and "AutoScout24" in r["fonte"] and "veloce" not in r and "non_e_autoscout24" not in r
    monkeypatch.setattr(PA, "trova", lambda v: None)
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


def _quante(v, *annunci):
    return len(PA._uguali([ann(i, 10000 + i, v["km"] + 1000, v["anno"], **a) for i, a in enumerate(annunci)], PA._forma(v), False, ""))


@pytest.mark.parametrize("v, marca, si, no", [
    ({"marca": "BMW", "modello": "Serie 3", "versione": "318d Touring 150cv"}, "BMW", ("318", "d"), ("330", "d xDrive")),
    ({"marca": "Mercedes", "modello": "Classe C", "versione": "C 220 d 170cv"}, "Mercedes-Benz", ("C 220", "d Sport"), ("C 180", "d Sport")),
    ({"marca": "Mercedes", "modello": "Classe C"}, "Mercedes-Benz", ("C 200", "d"), ("CLA 200", "d")),
    ({"marca": "BMW", "modello": "X3", "versione": "xDrive20d 190"}, "BMW", ("X3", "xdrive20d xLine 190"), ("X1", "xdrive20d")),
    ({"marca": "Volkswagen", "modello": "Golf", "versione": "1.5 TSI"}, "Volkswagen", ("Golf", "1.5 TSI R-Line"), ("Golf GTI", "2.0 TSI")),
    ({"marca": "Volkswagen", "modello": "Golf", "versione": "GTI"}, "Volkswagen", ("Golf GTI", "2.0 TSI Performance"), ("Golf", "1.0 TSI")),
    ({"marca": "Toyota", "modello": "Yaris"}, "Toyota", ("Yaris", "1.5"), ("Yaris Cross", "1.5")),
    ({"marca": "Fiat", "modello": "500"}, "Fiat", ("500", "1.2 Lounge"), ("500L", "1.3")),
    ({"marca": "Mercedes", "modello": "Classe A", "versione": "A 180 d AMG Line"}, "Mercedes-Benz", ("A 180", "d Sport"), ("A 45 AMG", "4Matic"))])
def test_modelli_difficili(v, marca, si, no):
    v = {"anno": 2018, "km": 90000, **v}
    assert _quante(v, {"marca": marca, "modello": si[0], "ver": si[1]}) == 1, si
    assert _quante(v, {"marca": marca, "modello": no[0], "ver": no[1]}) == 0, no


def test_indirizzi_come_li_scrive_autoscout():
    url = lambda **v: PA._indirizzo(PA._forma({"anno": 2018, "km": 90000, **v}), False).split("/lst/")[1].split("?")[0]          # noqa: E731
    assert url(marca="BMW", modello="Serie 3") == "bmw/serie-3-(tutto)" and url(marca="BMW", modello="Serie 3", versione="320d") == "bmw/320"
    assert url(marca="Mercedes", modello="Classe C") == "mercedes-benz/classe-c-(tutto)" and url(marca="Mercedes", modello="Classe C", versione="C220 d") == "mercedes-benz/c-220"
    assert url(marca="Audi", modello="A4") == "audi/a4" and "fregfrom=2017" in PA._indirizzo(PA._forma({"marca": "Audi", "modello": "A4", "anno": "2018", "km": 320000}), False)


def test_nome_sconosciuto_li_si_cerca_nella_marca_e_motori_diversi_si_chiede():
    giri = []
    m = PA.cerca({**BMW, "modello": "Serie 3"}, lambda u: giri.append(u) or ([] if "serie-3" in u else TRE), lambda u: {})
    assert m["mercato"] == 10900 and len(giri) == 3 and "/lst/bmw?" in giri[2]
    vaga = {"marca": "BMW", "modello": "Serie 3", "anno": 2015, "km": 120000, "carburante": "diesel"}
    misti = [ann(1, 9000), ann(2, 10900), ann(3, 19900, modello="330", kw=190)]
    PA._CACHE.clear()
    assert PA.trova(vaga, lambda u: misti)["incerto"] is True and PA.cerca(vaga, lambda u: misti) is None


def test_cavalli_scritti_nella_versione_st_e_integrali():
    fiesta = {"marca": "Ford", "modello": "Fiesta", "versione": "1.1 75 CV manuale", "anno": 2019, "km": 65000, "carburante": "benzina", "cambio": "manuale"}
    assert PA._forma(fiesta)["kw"] == 55 and "powerfrom=49" in PA._indirizzo(PA._forma(fiesta), False)
    f = {"marca": "Ford", "modello": "Fiesta", "fuel": "Benzina", "cambio": "Manuale"}
    assert _quante(fiesta, {**f, "kw": 55, "ver": "1.1 75 CV ST-Line"}) == 1 and _quante(fiesta, {**f, "kw": 147, "ver": "1.5 ST"}) == 0
    assert _quante({**fiesta, "versione": "Titanium"}, {**f, "kw": 147, "ver": "1.5 ST"}) == 0
    golf = {"marca": "Volkswagen", "modello": "Golf", "versione": "2.0 TDI 150 CV DSG", "anno": 2021, "km": 80000, "potenza_kw": 110}
    g = {"marca": "Volkswagen", "modello": "Golf"}
    assert _quante(golf, {**g, "ver": "2.0 TDI 4Motion"}) == 0 and _quante(golf, {**g, "ver": "2.0 TDI Life"}) == 1
    assert _quante({**golf, "versione": None}, {**g, "ver": "2.0 TDI 4Motion"}) == 1                       # non si sa: non si scarta


def test_due_motori_diversi_non_si_scambiano_il_prezzo_in_memoria():
    base = {"marca": "BMW", "modello": "Serie 3", "anno": 2015, "km": 120000}
    assert PA.cerca({**base, "versione": "318d"}, lambda u: TRE, lambda u: {})["mercato"] == 10900
    trenta = [ann(i, 20000 + i, modello="330", kw=190) for i in range(3)]
    assert PA.cerca({**base, "versione": "330d"}, lambda u: trenta, lambda u: {})["mercato"] == 20000
