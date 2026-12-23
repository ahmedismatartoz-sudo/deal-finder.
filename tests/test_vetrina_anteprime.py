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
