"""23/12: siti di anteprima collegati ad AutoScout24 (web/vetrina)."""
from dealfinder.web import vetrina as V


def test_scheda_senza_numeri():
    d = {"props": {"pageProps": {"dealerInfoPage": {
        "customerName": "Prova Srl", "customerAddress": {"street": "Via Roma 1", "zipCode": "24050", "city": "Prova"},
        "callPhoneNumbers": ["+393331234567"], "aboutUs": "Dal 1985, chiamaci al 333 123 4567 o scrivi a a@b.it. A presto",
        "ratings": {"ratingAverage": 4.6, "ratingCount": 10, "recommendPercentage": 96, "reviews": [
            {"stars": 5, "reviewText": "Gentili e molto precisi", "name": "Mario Rossi", "created": "01.12.2026"},
            {"stars": 2, "reviewText": "Non mi sono trovato bene", "name": "X", "created": "01.12.2026"}]}}}}}
    s = V._scheda_salone(d)
    assert s["nome"] == "Prova Srl" and s["voto"] == 4.6 and len(s["commenti"]) == 1 and s["commenti"][0]["nome"] == "Mario"
    t = str(s)
    assert "4567" not in t and "@" not in t and "1985" in t


def test_scheda_assente():
    assert V._scheda_salone({}) is None and V._scheda_salone(None) is None


def test_anteprime_e_breve():
    assert "automobili-sirauto-srl" in V._anteprime()
    b = V._breve("x", [{"marca": "Fiat", "modello": "Panda", "versione": "1.2", "prezzo": 5000, "anno": 2015, "km": 90000, "foto": ["a", "b"]}])
    assert b["quante"] == 1 and "Fiat | Panda" in b["auto"][0] and b["auto"][0].endswith("| 2")


def test_annuncio_asm():
    import json
    d = {"@type": ["Product", "Car"], "name": "Fiat Panda", "brand": {"name": "Fiat"}, "model": "Panda", "vehicleConfiguration": "1.2",
         "vehicleTransmission": "Manuale", "itemCondition": "https://schema.org/UsedCondition", "bodyType": "Berlina",
         "image": ["https://cdn.autosupermarket.it/photos/prod/1/a.jpg", "https://altro.it/x.jpg"],
         "offers": {"price": 9500, "seller": {"telephone": "3331234567"}}, "dateVehicleFirstRegistered": "2019-11-01",
         "mileageFromOdometer": {"value": 45989}, "vehicleEngine": [{"enginePower": {"value": 51}, "fuelType": "Benzina"}]}
    a = V._auto_asm('<script type="application/ld+json">' + json.dumps(d) + "</script>", "fiat-panda-08c9bdfb405c852f")
    assert a["prezzo"] == 9500 and a["km"] == 45989 and a["immatricolazione"] == "11/2019" and a["potenza"] == "51 kW (69 CV)"
    assert a["foto"] == ["https://cdn.autosupermarket.it/photos/prod/1/a.jpg"] and "333" not in str(a)
    assert V._auto_asm("<html></html>", "x-1") is None


def test_elenco_saloni(monkeypatch, tmp_path):
    """24/12: dall'annuncio al salone; riga nei log senza numeri; salvati solo i saloni senza sito e con abbastanza auto."""
    import json
    from dealfinder.web import vetrina_elenco as E
    assert E.slug_da_annuncio('a /concessionari/rossi-auto" b /concessionari/rossi-auto?x /concessionari/altro') == "rossi-auto"
    assert E.slug_da_annuncio("") is None
    f = tmp_path / "e.json"
    f.write_text(json.dumps({"versione": "p", "saloni": [[0, ["uno"], None], [1, ["due"], None], [2, ["tre"], "https://www.autoscout24.it/annunci/x"]]}))
    monkeypatch.setattr(E, "FILE", f)
    monkeypatch.setattr(E, "PAUSA", 0)
    monkeypatch.setattr(E, "gia_letti", dict)
    fin = []
    monkeypatch.setattr(E, "_salva", lambda v: fin.append(json.loads(json.dumps(v))))
    monkeypatch.setattr(E, "riassunto", lambda s, d: {"slug": s, "sito": "x.it" if s == "due" else None, "quante": 9})
    monkeypatch.setattr(E, "guarda_sito", lambda u: (False, []))      # «due» ha un sito buono: si salta
    import httpx

    class R:
        status_code, text = 200, "pagina /concessionari/tre-srl"

    class C:
        def __init__(self, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get(self, u): return R()
    monkeypatch.setattr(httpx, "Client", C)
    E.leggi_tutti()
    assert fin[-1]["slug"] == ["uno", "tre-srl"] and fin[-1]["finito"] and fin[-1]["fatti"] == 3
    R.status_code = 429
    E.leggi_tutti()
    assert fin[-1]["fatti"] == 0 and not fin[-1]["finito"]


def test_sito_scadente(monkeypatch):
    from dealfinder.web import studio_web_leggi as W
    from dealfinder.web import vetrina_elenco as E
    buono = '<html><meta name="viewport" content="x"><title>A</title>' + "<p>Auto usate, veicoli km 0, automobili usate € 9.900</p>" * 20
    assert E.giudizio_sito(buono, "https://www.rossi.it/") == (False, [])
    assert E.giudizio_sito(buono, "http://www.rossi.it/") == (False, ["collegamento non sicuro"])
    assert E.giudizio_sito(buono.replace('<meta name="viewport" content="x">', ""), "https://rossi.it/") == (True, ["non si adatta al telefono"])
    assert E.giudizio_sito(buono + "<p>&copy; 2014 Rossi</p>", "http://rossi.it/")[0]
    assert E.giudizio_sito(buono, "https://www.facebook.com/rossi")[0]
    assert E.totale_auto({"props": {"pageProps": {"a": {"numberOfResults": 34}, "page": 1}}}, 20) == 34 and E.totale_auto({}, 7) == 7

    def rotto(codice):
        def f(u):
            raise W.NonLetta(codice, "x")
        return f
    monkeypatch.setattr(W, "scarica", rotto("non_risponde"))
    assert E.guarda_sito("http://rossi.it") == (True, ["non si apre"])
    monkeypatch.setattr(W, "scarica", rotto("chiusa"))
    assert E.guarda_sito("http://rossi.it") == (False, ["non leggibile"])


def test_elenco_nuovo_tiene_i_saloni_di_prima(monkeypatch, tmp_path):
    import json
    from dealfinder.web import vetrina_elenco as E
    f = tmp_path / "e.json"
    f.write_text(json.dumps({"versione": "nuova", "saloni": [[0, ["bello"], None, "https://bello.it"], [1, ["brutto"], None, "http://brutto.it"],
                                                             [2, ["grande"], None, None]]}))
    monkeypatch.setattr(E, "FILE", f)
    monkeypatch.setattr(E, "PAUSA", 0)
    monkeypatch.setattr(E, "gia_letti", lambda: {"versione": "vecchia", "slug": ["ieri"], "finito": True})
    monkeypatch.setattr(E, "guarda_sito", lambda u: ("brutto" in u, ["x"]))
    monkeypatch.setattr(E, "riassunto", lambda s, d: {"slug": s, "sito": None, "quante": 9, "totale": 300 if s == "grande" else 9})
    fin = []
    monkeypatch.setattr(E, "_salva", lambda v: fin.append(json.loads(json.dumps(v))))
    import httpx

    class C:
        def __init__(self, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get(self, u): return type("R", (), {"status_code": 200, "text": "pagina"})()
    monkeypatch.setattr(httpx, "Client", C)
    E.leggi_tutti()
    assert fin[-1]["slug"] == ["brutto"] and fin[-1]["prima"] == ["ieri"] and fin[-1]["finito"] and fin[-1]["fatti"] == 3
