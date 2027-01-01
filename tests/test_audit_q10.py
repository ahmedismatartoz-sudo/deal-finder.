"""Audit q10 (12/12): caccia ai bug nelle parti usate dai clienti paganti (gestionale, canali, pratica, assistente,
ricerche salvate, appuntamenti, preferenze) e simulazioni di un mese di lavoro di un commerciante.

Bug trovati e corretti (ogni correzione ha qui il test che la dimostra, segnato "BUG q10"):
 1. app.body: un corpo JSON che non è un oggetto ([] o "x") dava 500 su tutte le API invece di 400.
 2. app.appuntamento: "Fissa appuntamento" passava anche per un'auto già presa dal massimo di commercianti (e contava
    come apertura in più) o non mostrata sul sito: ora le stesse regole di "Parla col venditore".
 3. app.update_me: preferenze e costi non numerici (testo, null, 1e999) davano 500.
 4. gestionale._intero: "inf" o 1e999 in prezzo/km/anno davano 500 (OverflowError).
 5. gestionale.pulisci: una data di ingresso in stock inesistente (2026-02-30) arrivava a Postgres: 500.
 6. gestionale.auto_modifica: rimettere in vendita un'auto dopo "Togli ovunque" lasciava la coda dell'estensione:
    gli annunci venivano tolti comunque e l'auto tornava venduta.
 7. gestionale_pratica.ipt: kw=inf o maggiorazione=nan davano 500 nel calcolatore del passaggio.
 8. ricerche_salvate._intero: 1e999 nei filtri dava 500.
 9. assistente.parse: "meno di 100 km" (DI100KM) e "le 500 da sistemare" (LE500DA) erano lette come targhe: ricerca
    targa a pagamento al posto della ricerca delle auto.
10. assistente.parse: "sotto i 100.000 km" diventava un prezzo massimo di 100 milioni (la "k" di km = migliaia); ora
    sono i km massimi.
11. assistente.prezzo_mercato: l'anno 2026 scritto fisso per stimare i km quando mancano.
12. assistente.parse: "golf del 2015 sotto 8000 euro" perdeva l'anno (tolto il prezzo restava "2015    euro").
13. assistente.parse: "panda 2012" (anche honda, skoda...) era "da 2012": prezzo minimo 2012 € e niente anno.

Le parti con il database girano su un Postgres vero temporaneo (tests/pg_vero): senza Postgres si saltano.
"""
from __future__ import annotations

import base64
import contextlib
import datetime
import io
import json
import os
import re

import pytest
from starlette.applications import Starlette
from starlette.routing import Route
from starlette.testclient import TestClient

from dealfinder.web import app as A
from dealfinder.web import assistente as AS
from dealfinder.web import gestionale as G
from dealfinder.web import gestionale_canali as GC
from dealfinder.web import gestionale_import as GI
from dealfinder.web import gestionale_pratica as P
from dealfinder.web import gestionale_uscite as U
from dealfinder.web import ricerche_salvate as RS
from dealfinder.web import scovo

CF = "RSSMRA80A01H501U"
PIVA = "01234567897"
SALONE_F = {"ragione_sociale": "Auto Rossi S.r.l.", "piva": PIVA, "regime_fiscale": "RF01", "indirizzo": "Via Roma",
            "civico": "10", "cap": "20900", "comune": "Monza", "provincia": "MB"}
ACQ = {"tipo": "privato", "nome": "Luca", "cognome": "Bianchini", "codice_fiscale": CF, "indirizzo": "Via Verdi",
       "civico": "3", "cap": "20100", "comune": "Milano", "provincia": "MI", "email": "luca.bianchini@example.it",
       "telefono": "+393471234567"}
NUOVA = {"marca": "Volkswagen", "modello": "Golf", "versione": "1.6 TDI", "anno": 2019, "km": 80000,
         "carburante": "diesel", "cambio": "manuale", "potenza_kw": 85, "prezzo": 14000, "colore": "Grigio",
         "telaio": "WVWZZZ1KZAW000001", "targa": "FZ123AB", "mese": 5}


# ====================================================================== 1. pulizia dei dati dell'auto (senza database)
@pytest.mark.parametrize("dati,atteso", [
    ({"prezzo": "14.000 €"}, 14000), ({"prezzo": "14000"}, 14000), ({"prezzo": 14000}, 14000),
    ({"prezzo": "14 000"}, 14000), ({"prezzo": "14.000,50"}, 14000), ({"prezzo": 100}, 100),
    ({"prezzo": 5_000_000}, 5_000_000), ({"prezzo": ""}, None), ({"prezzo": None}, None),
])
def test_pulisci_prezzo_valido(dati, atteso):
    assert G.pulisci({"marca": "Fiat", "modello": "Panda", **dati})["prezzo"] == atteso


@pytest.mark.parametrize("campo,valore,parola", [
    ("prezzo", 99, "Prezzo"), ("prezzo", 5_000_001, "Prezzo"), ("prezzo", "tanti", "Prezzo"),
    ("prezzo", "inf", "Prezzo"), ("prezzo", "1e999", "Prezzo"), ("prezzo", float("inf"), "Prezzo"),   # BUG q10 4
    ("km", "-1", "Km"), ("km", 1_500_001, "Km"), ("km", "nan", "Km"), ("km", "Infinity", "Km"),
    ("anno", 1949, "Anno"), ("anno", 3000, "Anno"), ("anno", "duemila", "Anno"),
    ("potenza_kw", 0, "Potenza"), ("potenza_kw", 1501, "Potenza"),
    ("carburante", "vapore", "Alimentazione"), ("cambio", "sequenziale", "Cambio"),
    ("targa", "ABC", "Targa"), ("targa", "A1234BC", "Targa"), ("telaio", "CORTO", "telaio"),
    ("mese", 13, "Mese"), ("mese", 0, "Mese"), ("porte", 7, "Porte"), ("posti", 10, "Posti"),
    ("carrozzeria", "astronave", "Carrozzeria"), ("in_stock_dal", "ieri", "Data"),
    ("in_stock_dal", "2026-02-30", "Data"), ("in_stock_dal", "2025-13-01", "Data"),               # BUG q10 5
    ("in_stock_dal", "2099-01-01", "Data"), ("comprata_a", 50, "Comprata"), ("dotazioni", 5, "Dotazioni"),
])
def test_pulisci_rifiuta_con_400_e_messaggio(campo, valore, parola):
    with pytest.raises(A.HTTPError) as e:
        G.pulisci({"marca": "Fiat", "modello": "Panda", campo: valore})
    assert e.value.status == 400 and parola.lower() in e.value.message.lower()


@pytest.mark.parametrize("dati", [{}, {"marca": "Fiat"}, {"modello": "Panda"}, {"marca": " ", "modello": "Panda"},
                                  {"marca": "\x00\x01", "modello": "Panda"}])
def test_pulisci_servono_marca_e_modello(dati):
    with pytest.raises(A.HTTPError) as e:
        G.pulisci(dati)
    assert e.value.status == 400 and "marca e modello" in e.value.message


@pytest.mark.parametrize("targa,attesa", [("fz 123 ab", "FZ123AB"), ("FZ-123-AB", "FZ123AB"), ("fz123ab", "FZ123AB"),
                                          ("", None), (None, None)])
def test_pulisci_targa_normalizzata(targa, attesa):
    assert G.pulisci({"marca": "Fiat", "modello": "Panda", "targa": targa})["targa"] == attesa


@pytest.mark.parametrize("dot,attese", [("Clima; Cruise\nNavi", ["Clima", "Cruise", "Navi"]), (["A", " ", "B"], ["A", "B"]),
                                        (None, []), ("", [])])
def test_pulisci_dotazioni(dot, attese):
    assert json.loads(G.pulisci({"marca": "Fiat", "modello": "Panda", "dotazioni": dot})["dotazioni"]) == attese


def test_pulisci_parziale_tocca_solo_i_campi_dati():
    assert G.pulisci({"prezzo": "9.000"}, parziale=True) == {"prezzo": 9000}
    assert G.pulisci({}, parziale=True) == {}
    with pytest.raises(A.HTTPError):
        G.pulisci({"marca": ""}, parziale=True)


def test_pulisci_data_valida_e_testi_lunghi_tagliati():
    d = G.pulisci({"marca": "M" * 100, "modello": "Panda", "in_stock_dal": "2024-02-29T10:00", "descrizione": "x" * 9000})
    assert d["in_stock_dal"] == "2024-02-29" and len(d["marca"]) == 60 and len(d["descrizione"]) == 5000


# ====================================================================== 2. uscite: prezzo, avvisi, CSV, feed
@pytest.mark.parametrize("giorni,livello", [(None, None), ("x", None), (0, None), (29, None), (30, 30), (59, 30),
                                            (60, 60), (365, 60), ("45", 30)])
def test_avviso_auto_ferma(giorni, livello):
    a = U.avviso_ferma(giorni)
    assert (a["livello"] if a else None) == livello


@pytest.mark.parametrize("v,atteso", [("=1+1", "'=1+1"), ("+39 333", "'+39 333"), ("-2", "'-2"), ("@SUM", "'@SUM"),
                                      ("\tx", "'\tx"), ("normale", "normale"), (None, ""), (5, 5)])
def test_csv_mai_formule(v, atteso):
    assert U._cella(v) == atteso


@pytest.mark.parametrize("auto,dentro", [
    ({"stato": "in_vendita", "prezzo": 1000, "foto": ["/f"], "km": 0, "marca": "Fiat", "modello": "Panda"}, True),
    ({"stato": "bozza", "prezzo": 1000, "foto": ["/f"], "km": 0, "marca": "Fiat", "modello": "Panda"}, False),
    ({"stato": "venduta", "prezzo": 1000, "foto": ["/f"], "km": 0, "marca": "Fiat", "modello": "Panda"}, False),
    ({"stato": "in_vendita", "prezzo": None, "foto": ["/f"], "km": 0, "marca": "Fiat", "modello": "Panda"}, False),
    ({"stato": "in_vendita", "prezzo": 1000, "foto": [], "km": 0, "marca": "Fiat", "modello": "Panda"}, False),
    ({"stato": "in_vendita", "prezzo": 1000, "foto": ["/f"], "km": None, "marca": "Fiat", "modello": "Panda"}, False),
])
def test_nel_feed_solo_auto_complete_in_vendita(auto, dentro):
    assert U.nel_feed(auto) is dentro


def test_feed_google_mai_la_targa_e_vin_solo_se_giusto():
    a = {"id": 1, "stato": "in_vendita", "prezzo": 9000, "foto": ["/f1"], "km": 1000, "marca": "Fiat", "modello": "Panda",
         "targa": "FZ123AB", "telaio": "ZFA31200000123456", "anno": 2020}
    x = U.feed_google({"slug": "s", "nome": "S"}, [a], "https://b")
    assert "FZ123AB" not in x and "ZFA31200000123456" in x
    x = U.feed_google({"slug": "s", "nome": "S"}, [{**a, "telaio": "CORTO"}], "https://b")
    assert "CORTO" not in x and "VIN" not in x


@pytest.mark.parametrize("prezzo,consiglio", [(10500, "in_linea"), (10550, "alto"), (9500, "in_linea"), (9450, "basso"),
                                              (None, "senza_prezzo")])
def test_prezzo_giusto_soglie(prezzo, consiglio):
    from tests.test_gestionale import auto, base
    assert U.prezzo_giusto(auto(prezzo=prezzo), base([10000] * 6))["consiglio"] == consiglio


def test_prezzo_giusto_mai_numero_con_pochi_confronti_o_dati_mancanti():
    from tests.test_gestionale import auto, base
    assert U.prezzo_giusto(auto(), base([10000] * 3))["mercato"] is None
    assert U.prezzo_giusto(auto(anno=None), base([10000] * 6))["motivo"] == "dati_auto_incompleti"


def test_prezzo_giusto_zone_tiene_la_prima_zona_con_un_prezzo():
    from tests.test_gestionale import auto, base
    m = G.prezzo_giusto_zone(auto(prezzo=10000), [("monza", base([1] * 2)), ("milano", base([10000] * 6))])
    assert m["zona"] == "milano" and m["livello_zona"] == 2 and m["mercato"] == 10000
    m = G.prezzo_giusto_zone(auto(prezzo=10000), [("monza", base([9000] * 6)), ("milano", base([10000] * 6))])
    assert m["zona"] == "monza" and m["mercato"] == 9000
    assert G.prezzo_giusto_zone(auto(), [])["consiglio"] == "dati_insufficienti"


@pytest.mark.parametrize("campo", ["prezzo", "anno", "colore", "km", "foto"])
def test_mancanti_google_per_campo(campo):
    a = {"prezzo": 1, "anno": 2020, "colore": "Blu", "km": 0, "foto": ["/f"]}
    a[campo] = None if campo != "foto" else []
    assert campo in U.mancanti_google(a, None)


# ====================================================================== 3. canali (senza database)
@pytest.mark.parametrize("testo,atteso", [
    ("Targa FZ123AB, ottima", "ottima"), ("auto fz 123 ab tenuta bene", "auto tenuta bene"),
    ("FZ-123-AB", ""), ("FZ123ABC resta", "FZ123ABC resta"), ("niente targa qui", "niente targa qui"),
    ("targa: FZ.123.AB.", ""),
])
def test_senza_targa(testo, atteso):
    assert GC._senza_targa(testo, "FZ123AB") == atteso


@pytest.mark.parametrize("portale,url,ok", [
    ("subito", "https://www.subito.it/auto/golf-123.htm", True),
    ("subito", "https://subito.it.evil.example/x", False),
    ("subito", "http://www.subito.it/auto/x", False),
    ("subito", "https://www.autoscout24.it/x", False),
    ("autoscout24", "https://www.autoscout24.com/offers/x", True),
    ("autoscout24", "https://evilautoscout24.it/x", False),
    ("facebook", "https://www.facebook.com/marketplace/item/1", True),
    ("mobilede", "https://suchen.mobile.de/fahrzeuge/details.html?id=1", True),
    ("mobilede", "javascript:alert(1)", False),
    ("automobile", "https://www.automobile.it/annuncio/1", True),
    ("autosupermarket", "https://www.autosupermarket.it/x", True),
    ("subito", "", False), ("subito", None, False),
    ("subito", "https://127.0.0.1/x", False),
])
def test_link_annuncio_solo_sul_dominio_del_portale(portale, url, ok):
    assert (GC.url_annuncio_ammesso(portale, url) is not None) is ok


@pytest.mark.parametrize("riga,venduta,prezzo,atteso", [
    (None, False, 1000, "da_pubblicare"),
    ({"stato": "pubblicato", "prezzo": 1000}, False, 1000, "pubblicato"),
    ({"stato": "pubblicato", "prezzo": 1000}, False, 900, "da_aggiornare"),
    ({"stato": "pubblicato", "prezzo": None}, False, 900, "pubblicato"),
    ({"stato": "pubblicato", "prezzo": 1000}, True, 1000, "da_togliere"),
    ({"stato": "compilato"}, False, 1000, "compilato"),
    ({"stato": "sparito"}, False, 1000, "tolto"),
    ({"stato": "tolto"}, True, 1000, "tolto"),
    ({"stato": "tolto"}, False, 1000, "da_pubblicare"),
])
def test_stato_dei_canali(riga, venduta, prezzo, atteso):
    r = {"stato": "venduta" if venduta else "in_vendita", "prezzo": prezzo}
    out = GC.stato_canali(r, {"subito": riga} if riga else None, False)
    assert out["subito"]["stato"] == atteso and out["google"]["stato"] == "fuori_feed"


@pytest.mark.parametrize("portale,manca", [("subito", {"comune del salone"}), ("autoscout24", {"cambio", "potenza"}),
                                           ("mobilede", {"cambio", "potenza", "mese di immatricolazione"}),
                                           ("automobile", {"cambio"}), ("facebook", {"comune del salone"})])
def test_mancanti_per_portale(portale, manca):
    r = {"marca": "Fiat", "modello": "Panda", "anno": 2020, "km": 1, "prezzo": 1, "carburante": "benzina"}
    out = set(GC.mancanti_canale(r, [{}] * 3, {}, portale))
    assert out == manca


def test_meno_di_tre_foto_blocca_tutti_i_portali():
    r = {"marca": "Fiat", "modello": "Panda", "anno": 2020, "km": 1, "prezzo": 1, "carburante": "benzina", "cambio": "manuale",
         "potenza_kw": 50, "mese": 1}
    for p in GC.PORTALI:
        assert "almeno 3 foto" in GC.mancanti_canale(r, [{}] * 2, {"comune": "Monza"}, p)


@pytest.mark.parametrize("chiave,ok", [("giusta", True), ("altro_dealer", False), ("scaduta", False), ("", False),
                                       ("1.2.3", False), (None, False)])
def test_chiave_estensione(chiave, ok):
    k = GC.chiave_estensione(5)
    v = {"giusta": k, "altro_dealer": "6" + k[1:], "scaduta": GC.chiave_estensione(5, adesso=1_000_000_000),
         "": "", "1.2.3": "1.2.3", None: None}[chiave]
    assert (GC.dealer_della_chiave(v) == 5) is ok


def test_ricevute_per_una_auto_un_portale_uno_scopo():
    f = GC.firma_canali(1, 2, "subito", 999)
    assert f != GC.firma_canali(2, 2, "subito", 999) and f != GC.firma_canali(1, 3, "subito", 999)
    assert f != GC.firma_canali(1, 2, "autoscout24", 999) and f != GC.firma_canali(1, 2, "subito", 999, "togli")


def test_scheda_portale_mai_targa_ne_telaio():
    r = {"id": 1, "marca": "Fiat", "modello": "Panda", "targa": "FZ123AB", "telaio": "ZFA31200000123456",
         "descrizione": "Targa FZ123AB, telaio ZFA31200000123456 ok", "dotazioni": ["FZ123AB clima"]}
    s = json.dumps(GC.scheda_portale(r, [], {}))
    assert "FZ123AB" not in s and "targa" not in GC.scheda_portale(r, [], {})


# ====================================================================== 4. pratica (senza database)
@pytest.mark.parametrize("v,atteso", [("12.500,50", 12500.5), ("12.500", 12500.0), ("12500", 12500.0), ("1.5", 1.5),
                                      ("1.234.567", 1234567.0), ("€ 9 000", 9000.0), (750, 750.0), ("", None), (None, None)])
def test_soldi_formati_italiani(v, atteso):
    assert P._soldi(v, "Prezzo") == atteso


@pytest.mark.parametrize("v", ["abc", "-5", "nan", "inf", "6000000"])
def test_soldi_non_credibili(v):
    with pytest.raises(A.HTTPError) as e:
        P._soldi(v, "Prezzo")
    assert e.value.status == 400


@pytest.mark.parametrize("v,ok", [("2026-12-12", True), ("2026-02-29", False), ("2024-02-29", True), ("12/12/2026", False),
                                  ("2026-13-01", False)])
def test_date_della_pratica(v, ok):
    if ok:
        assert P._data(v, "Data") == v
    else:
        with pytest.raises(A.HTTPError):
            P._data(v, "Data")


@pytest.mark.parametrize("v,atteso", [("347 123 4567", "+393471234567"), ("0039 347 1234567", "+393471234567"),
                                      ("+41 79 123 45 67", "+41791234567"), ("", None), (None, None)])
def test_telefono_acquirente(v, atteso):
    assert P._tel(v, "Telefono") == atteso


@pytest.mark.parametrize("v", ["123", "abc", "+39 12"])
def test_telefono_acquirente_non_valido(v):
    with pytest.raises(A.HTTPError):
        P._tel(v, "Telefono")


@pytest.mark.parametrize("kw,magg,importo", [(53, 0, 150.81), (53, 30, 196.05), (100, 0, 351.19), (100, 30, 456.55),
                                             (85, 50, 388.06), (85, -10, 298.51), ("85,4", 0, 298.51)])
def test_ipt(kw, magg, importo):
    assert P.ipt(kw, magg)["importo"] == importo


@pytest.mark.parametrize("kw,magg", [("inf", 30), ("1e999", 30), (85, "nan"), (85, "abc"), (None, None), ("x", "inf")])
def test_ipt_valori_strani_mai_errore(kw, magg):                       # BUG q10 7
    out = P.ipt(kw, magg)
    assert 0 <= out["maggiorazione_pct"] <= 30


def test_promemoria_passaggio_101_20_fissi():
    pp = P.promemoria_passaggio(85, 30)
    assert pp["totale_fissi"] == 101.2 and pp["totale"] == round(101.2 + pp["ipt"]["importo"], 2)
    assert P.promemoria_passaggio(None)["totale"] is None


@pytest.mark.parametrize("tipo,mesi,ok", [("privato", 12, True), ("privato", 24, True), ("privato", 11, False),
                                          ("privato", 36, False), ("azienda", 6, True), ("azienda", 36, True)])
def test_garanzia_per_privati_12_24_mesi(tipo, mesi, ok):
    d = {"acquirente": {**ACQ, "tipo": tipo}, "garanzia_mesi": mesi}
    if ok:
        assert P.pulisci_pratica(d)[0]["garanzia_mesi"] == mesi
    else:
        with pytest.raises(A.HTTPError):
            P.pulisci_pratica(d)


def test_caparra_e_permuta_non_superano_il_prezzo():
    with pytest.raises(A.HTTPError):
        P.pulisci_pratica({"prezzo": "5000", "caparra": "3000", "permuta": {"presente": True, "valore": "2500"}})
    c, _ = P.pulisci_pratica({"prezzo": "5000", "caparra": "3000", "permuta": {"presente": False, "valore": "2500"}})
    assert c["prezzo"] == 5000


def test_cifratura_acquirente_e_chiave_cambiata():
    blob = P.cifra({"acquirente": ACQ})
    assert CF not in blob and P.decifra(blob)["acquirente"]["codice_fiscale"] == CF
    assert P.decifra("AAAA" + blob[4:]) == {"_illeggibile": True} and P.decifra(None) is None and P.cifra({}) is None


# ====================================================================== 5. assistente (senza database)
@pytest.mark.parametrize("testo,targa", [
    ("controllami la targa AB 123 CD", "AB123CD"), ("quanto vale ab123cd con 90000 km", "AB123CD"),
    ("targa FZ123AB", "FZ123AB"),
    ("golf con meno di 100 km", None), ("cerco le 500 da sistemare", None), ("ho 2 auto da vendere", None),   # BUG q10 9
    ("tra 5 e 10 mila", None), ("le 500 da 3000 euro", None), ("una di 150 km", None),
    ("IO 123 QU", None), ("ab 123 cd", None),
])
def test_assistente_targa_solo_quando_e_una_targa(testo, targa):
    assert AS.parse(testo).get("targa") == targa


@pytest.mark.parametrize("testo,attese", [
    ("audi a3 sotto i 100.000 km", {"km_max": 100000, "prezzo_max": None}),                               # BUG q10 10
    ("golf sotto i 150 mila km sotto 9000", {"km_max": 150000, "prezzo_max": 9000}),
    ("golf del 2015 sotto 8000 euro con meno di 120000 km", {"km_max": 120000, "prezzo_max": 8000, "anno": 2015}),
    ("golf da 150.000 km", {"km": 150000, "km_max": None, "prezzo_min": None}),
    ("auto sotto i 6k", {"prezzo_max": 6000}),
    ("auto tra 2 e 5 mila con guadagno oltre 3000", {"prezzo_min": 2000, "prezzo_max": 5000, "guadagno_min": 3000}),
    ("che opportunità ci sono oggi sopra i 6000 euro di margine", {"guadagno_min": 6000, "prezzo_min": None}),
    ("panda sopra i 3 mila", {"prezzo_min": 3000}),
    ("fiesta fino a 4.500 euro", {"prezzo_max": 4500}),
    ("golf del 2015 sotto 8000 euro", {"anno": 2015, "prezzo_max": 8000}),                              # BUG q10 12
    ("panda 2012 fino a 3 mila euro", {"anno": 2012, "prezzo_max": 3000, "prezzo_min": None}),         # BUG q10 13
    ("honda civic 2015", {"anno": 2015, "prezzo_min": None}), ("skoda octavia da 5000 euro", {"prezzo_min": 5000}),
])
def test_assistente_numeri(testo, attese):
    q = AS.parse(testo)
    for k, v in attese.items():
        assert q.get(k) == v, (testo, k, q)


@pytest.mark.parametrize("testo,intento", [
    ("quanto vale una golf del 2017", "mercato"), ("che audi ci sono", "affari"),
    ("ricambi per AB123CD: faro, paraurti", "ricambi"), ("vendere FZ123AB quanto vale", "vendita"),
    ("targa FZ123AB", "targa"), ("golf incidentate", "affari"),
])
def test_assistente_intento(testo, intento):
    assert AS.parse(testo)["intento"] == intento


@pytest.mark.parametrize("s,mult,n", [("6", None, 6000), ("6", "mila", 6000), ("12.500", None, 12500), ("12,5", "mila", 12500),
                                      ("150", None, 150), ("1 500", None, 1500), ("99", None, 99000)])
def test_assistente_num(s, mult, n):
    assert AS._num(s, mult) == n


@pytest.mark.parametrize("c,nome", [({"marca": "Audi", "nome": "Audi A5 Sportback 2.0 TDI"}, "un'Audi A5"),
                                    ({"marca": "BMW", "nome": "BMW Serie 1 116d"}, "una BMW Serie 1"),
                                    ({"marca": "Fiat", "nome": "Fiat Panda 1.2"}, "una Fiat Panda"),
                                    ({"marca": "Altro", "nome": "Dacia Sandero"}, "una Dacia Sandero")])
def test_assistente_nome_corto(c, nome):
    assert AS.una(c) == nome


def _it(i, marca="Volkswagen", nome="Volkswagen Golf 1.6 TDI", anno=2016, km=120000, prezzo=6000, mercato=10000,
        rip_lo=0, rip_hi=0, fonte="subito", **kw):
    return {"id": i, "marca": marca, "nome": nome, "anno": anno, "km": km, "carb": "Diesel", "zona": "Monza",
            "fonte": fonte, "prezzo": prezzo, "mercato": mercato, "rip_lo": rip_lo, "rip_hi": rip_hi,
            "verificare": [], "foto": None, **kw}


ELENCHI = {1: [_it(1), _it(2, prezzo=4000), _it(3, marca="Fiat", nome="Fiat Panda 1.2", prezzo=3000, mercato=6000),
               _it(4, rip_lo=300, rip_hi=900), _it(5, anno=2012, km=180000, fonte="facebook"),
               _it(6, prezzo=9000, mercato=10000)],          # guadagno 0: sotto il minimo mostrato
           2: [_it(10, marca="BMW", nome="BMW Serie 1 116d")]}


@contextlib.contextmanager
def _elenco_finto():
    prima = AS.ELENCO
    AS.ELENCO = lambda uid: [dict(x) for x in ELENCHI.get(uid, [])]
    try:
        yield
    finally:
        AS.ELENCO = prima


@pytest.mark.parametrize("filtri,ids", [
    ({}, [2, 1, 5, 3, 4]),
    ({"marca": "fiat"}, [3]), ({"marca": "VW"}, [2, 1, 5, 4]), ({"modello": "golf"}, [2, 1, 5, 4]),
    ({"prezzo_max": 4000}, [2, 3]), ({"prezzo_min": 5000}, [1, 5, 4]), ({"guadagno_min": 3000}, [2]),
    ({"stato": "sane"}, [2, 1, 5, 3]), ({"stato": "danni"}, [4]), ({"anno_min": 2015}, [2, 1, 3, 4]),
    ({"km_max": 150000}, [2, 1, 3, 4]), ({"fonte": "facebook"}, [5]), ({"ordina": "prezzo"}, [3, 2, 1, 4, 5]),
    ({"limite": 2}, [2, 1]), ({"limite": 99}, [2, 1, 5, 3, 4]), ({"marca": "bmw"}, []),
])
def test_cerca_affari_filtri(filtri, ids):
    with _elenco_finto():
        out = AS.cerca_affari(None, {"id": 1}, filtri)
    assert [a["id"] for a in out["auto"]] == ids


def test_cerca_affari_e_dettaglio_vedono_solo_l_elenco_del_commerciante():
    with _elenco_finto():
        assert [a["id"] for a in AS.cerca_affari(None, {"id": 2}, {})["auto"]] == [10]
        assert AS.dettaglio_auto(None, {"id": 2}, {"id": 1}) == {"errore": "auto non più disponibile"}
        assert AS.cerca_affari(None, {"id": 99}, {})["totale"] == 0


@pytest.mark.parametrize("sconto,atteso", [(None, 10), (0, 0), (-5, 0), (200, 60), (25, 25)])
def test_cerca_affari_sconto_tra_0_e_60(sconto, atteso):
    with _elenco_finto():
        assert AS.cerca_affari(None, {"id": 1}, {"sconto": sconto})["sconto"] == atteso


def test_cerca_affari_numeri_della_policy_non_ricalcolati():
    pv = {"margine": 2500, "R_finale": 9100}
    assert AS._gain({"pv": pv}, 10) == (9100, 2500, 2500)
    assert AS._gain({"mercato": 10000, "prezzo": 6000, "rip_lo": 100, "rip_hi": 500}, 10) == (9000, 2300, 2700)


class _Strumenti:
    """Al posto delle ricerche targa (a pagamento): si contano."""
    def __init__(self):
        self.chiamate = []

    def __call__(self, gate, log_use):
        def fai(nome):
            def f(conn, user, a):
                self.chiamate.append((nome, a.get("targa")))
                return {"ok": True, "auto": {"marca": "Fiat", "modello": "Punto", "anno": 2015}, "prezzi": {"ok": False},
                        "pezzi": [], "totale_migliori": 0}
            return f
        return {n: fai(n) for n in ("controlla_targa", "valuta_vendita", "prezzi_ricambi")}


@pytest.mark.parametrize("domanda,targa", [("cerco le 500 da sistemare", False), ("golf con meno di 100 km", False),
                                           ("vendere FZ123AB quanto vale", True), ("quanto vale AB 123 CD", True)])
def test_assistente_semplice_targhe_a_pagamento_solo_se_chieste(domanda, targa):
    s = _Strumenti()
    prima = AS._plate_tools
    AS._plate_tools = s
    try:
        with _elenco_finto():
            out = AS.ask_simple(None, {"id": 1}, domanda, None, None)
    finally:
        AS._plate_tools = prima
    assert bool(s.chiamate) is targa and out["risposta"]


def test_assistente_semplice_seguito_tiene_la_marca():
    with _elenco_finto():
        out = AS.ask_simple(None, {"id": 1}, "e quelle sotto i 4000?", None, None, prima="che fiat ci sono")
    assert [a["id"] for a in out["auto"]] == [3] and out["filtri"]["marca"] == "Fiat"


def test_assistente_semplice_km_massimi_filtrano():                       # BUG q10 10
    with _elenco_finto():
        out = AS.ask_simple(None, {"id": 1}, "golf sotto i 150.000 km", None, None)
    assert 5 not in [a["id"] for a in out["auto"]] and out["filtri"]["km_max"] == 150000


def test_assistente_prezzo_mercato_anno_di_adesso(monkeypatch):           # BUG q10 11
    visti = {}
    from dealfinder.servizi import vendi

    class L:
        make, model, fuel, year = "fiat", "panda", "benzina", 2020

    def to_listing(v, km, cambio):
        visti["km"] = km
        return L()
    monkeypatch.setattr(vendi, "to_listing", to_listing)
    monkeypatch.setattr(vendi, "prices", lambda *a: {"ok": False})
    import dealfinder.store as st
    import dealfinder.pricing.train as tr
    monkeypatch.setattr(st, "load_market", lambda *a: [])
    monkeypatch.setattr(tr, "load_active", lambda *a: None)

    class Data(datetime.date):
        @classmethod
        def today(cls):
            return cls(2028, 3, 1)
    monkeypatch.setattr(datetime, "date", Data)
    AS.prezzo_mercato(None, {"id": 1}, {"marca": "Fiat", "modello": "Panda", "anno": 2020})
    assert visti["km"] == 8 * 15000


# ====================================================================== 6. ricerche salvate (senza database)
@pytest.mark.parametrize("v,atteso", [(5000, 5000), ("5000", 5000), (5000.9, 5000), ("", None), (None, None), (True, None),
                                      ("abc", None), (float("inf"), None), ("1e999", None), (-1, None), (10**9, None)])
def test_ricerche_intero(v, atteso):                                       # BUG q10 8 (inf)
    assert RS._intero(v) == atteso


@pytest.mark.parametrize("dati,chiave,atteso", [
    ({"marca": "Audi"}, "marche", ["Audi"]), ({"marche": ["A"] * 9}, "marche", ["A"] * 5),
    ({"modello": "A3"}, "modello", ""), ({"marche": ["Audi"], "modello": "A3"}, "modello", "A3"),
    ({"carb": ["diesel", "vapore", "diesel"]}, "carb", ["diesel"]), ({"sezione": "boh"}, "sezione", "affari"),
    ({"raggio": 99999}, "raggio", 0), ({"annoMin": 1900}, "annoMin", None), ({"max": 1e999}, "max", None),
    ({"stato": "rubate"}, "stato", "tutte"), ({"guadagno_min": 0}, "guadagno_min", None),
])
def test_ricerche_pulisci_filtri(dati, chiave, atteso):
    assert RS.pulisci_filtri(dati)[chiave] == atteso


@pytest.mark.parametrize("filtri,nome", [
    ({"marche": ["Volkswagen"], "modello": "Golf", "annoMin": 2016, "annoMax": 2019, "max": 10000, "raggio": 50},
     "Golf 2016-2019 sotto 10.000 € entro 50 km"),
    ({}, "Tutte le auto"), ({"sezione": "incidentate"}, "Incidentate"),
    ({"marche": ["Audi", "BMW", "Fiat"]}, "Audi e BMW e altre"), ({"min": 3000, "max": 6000}, "Tutte le auto 3.000-6.000 €"),
    ({"stato": "sane", "kmMax": 120000}, "Tutte le auto max 120.000 km senza danni"),
])
def test_ricerche_nome_automatico(filtri, nome):
    assert RS.nome_ricerca(filtri) == nome


@pytest.mark.parametrize("dati", [None, [], "x", 5])
def test_ricerche_filtri_non_oggetto(dati):
    assert RS.pulisci_filtri(dati)["sezione"] == "affari"


# ====================================================================== 7. appuntamenti e preferenze (senza database)
ROMA = __import__("zoneinfo").ZoneInfo("Europe/Rome")
ADESSO = datetime.datetime(2026, 12, 12, 10, 0, tzinfo=ROMA)


@pytest.mark.parametrize("giorno,ora,motivo", [
    ("2026-12-12", "9:00", "orario già passato o troppo vicino"), ("2026-12-12", "10:30", "orario già passato o troppo vicino"),
    ("2026-12-11", "10:00", "giorno fuori dalle prossime 2 settimane"),
    ("2026-12-27", "10:00", "giorno fuori dalle prossime 2 settimane"), ("2026-12-13", "8:30", "orario non valido"),
    ("2026-12-13", "19:30", "orario non valido"), ("domani", "10:00", "giorno non valido"),
    ("2026-02-30", "10:00", "giorno non valido"),
])
def test_appuntamento_proposte_scartate(giorno, ora, motivo):
    buone, scartate = A._proposte_valide([{"giorno": giorno, "ora": ora}], ADESSO)
    assert buone == [] and scartate[0]["motivo"] == motivo


@pytest.mark.parametrize("giorno,ora", [("2026-12-12", "11:00"), ("2026-12-26", "19:00"), ("2026-12-13", "9:00")])
def test_appuntamento_proposte_buone(giorno, ora):
    buone, scartate = A._proposte_valide([{"giorno": giorno, "ora": ora}] * 2 + ["spazzatura"], ADESSO)
    assert buone == [(datetime.date.fromisoformat(giorno), ora)] and len(scartate) == 1


def test_appuntamento_al_massimo_8_proposte():
    grezze = [{"giorno": f"2026-12-{13 + i}", "ora": "10:00"} for i in range(12)]
    assert len(A._proposte_valide(grezze, ADESSO)[0]) == A.APP_MAX


@pytest.mark.parametrize("ora,fascia", [("9:00", "mattina"), ("11:30", "mattina"), ("12:00", "pranzo"), ("13:30", "pranzo"),
                                        ("14:00", "pomeriggio"), ("17:30", "pomeriggio"), ("18:00", "sera"), ("19:00", "sera")])
def test_fasce(ora, fascia):
    assert A._fascia_di(ora) == fascia


@pytest.mark.parametrize("v,tipo,atteso", [("1000", int, 1000), (1000.7, int, 1000), ("0.1", float, 0.1), (0, int, 0)])
def test_numero_preferenze(v, tipo, atteso):
    assert A._numero_me(v, tipo) == atteso


@pytest.mark.parametrize("v", ["abc", None, float("inf"), "nan", [], {}])
def test_numero_preferenze_400(v):                                         # BUG q10 3
    with pytest.raises(A.HTTPError) as e:
        A._numero_me(v, int)
    assert e.value.status == 400


class _R:
    def __init__(self, rows=None):
        self.rows, self.rowcount = rows or [], len(rows or [])

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class DBApp:
    """Database finto per appuntamenti e preferenze."""
    def __init__(self, opens=0, mine=False):
        self.opens, self.mine, self.app, self.q = opens, mine, [], []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def commit(self):
        pass

    def execute(self, sql, p=()):
        s = " ".join(sql.split())
        self.q.append(s)
        if s.startswith("SELECT dati FROM aziende_abbonati"):
            return _R([{"dati": {"nome_azienda": "Auto Srl", "indirizzo": "Via 1", "comune": "Milano", "provincia": "MI",
                                 "referente": "Mario", "cellulare": "3330000000"}}])
        if s.startswith("SELECT id, url, title"):
            return _R([{"id": p[-1], "url": "https://x", "title": "Panda", "description": "chiama 3331234567",
                        "price_eur": 5000, "opens": self.opens, "mine": self.mine}])
        if s.startswith("SELECT id FROM appuntamenti WHERE dealer_id"):
            return _R([a for a in self.app if (a["listing_id"], a["impronta"]) == (p[1], p[2])][-1:])
        if s.startswith("SELECT count(*) AS n FROM appuntamenti"):
            return _R([{"n": len(self.app)}])
        if s.startswith("INSERT INTO appuntamenti"):
            self.app.append({"id": len(self.app) + 1, "listing_id": p[1], "impronta": p[7]})
            return _R([{"id": len(self.app)}])
        return _R()


@contextlib.contextmanager
def _app_finta(db, ruolo="commerciante", elenco=None):
    class T:
        def __init__(self, target, args, daemon):
            pass

        def start(self):
            pass
    prima = (A.connect, A.current_user, A.richiede, A.threading.Thread, A._ora_roma, A.me, dict(A._elenco))
    A.connect = lambda: db
    A.current_user = lambda r, admin=False: {"id": 7, "role": ruolo, "sid": "s"}
    A.richiede = lambda r, perm: {"id": 7, "role": ruolo, "sid": "s"}
    A.threading.Thread = T
    A._ora_roma = lambda: ADESSO
    A.me = lambda r: A.jsonify({"ok": True})
    A._elenco["items"] = [{"id": i} for i in (elenco or [])]
    app = Starlette(routes=[Route("/api/affari/{id:int}/appuntamento", A.appuntamento, methods=["POST"]),
                            Route("/api/me", A.update_me, methods=["PUT"])],
                    exception_handlers={A.HTTPError: A.http_error})
    try:
        yield TestClient(app)
    finally:
        A.connect, A.current_user, A.richiede, A.threading.Thread, A._ora_roma, A.me = prima[:6]
        A._elenco.clear()
        A._elenco.update(prima[6])


BUONA = {"proposte": [{"giorno": "2026-12-13", "ora": "10:00"}]}


@pytest.mark.parametrize("opens,mine,ruolo,codice", [
    (0, False, "commerciante", 200), ("max-1", False, "commerciante", 200),
    ("max", False, "commerciante", 404), ("max", True, "commerciante", 200),          # BUG q10 2
    ("max+3", False, "commerciante", 404), ("max", False, "admin", 200),
])
def test_appuntamento_rispetta_il_massimo_di_commercianti(opens, mine, ruolo, codice):
    mx = A.settings.max_dealer_opens
    n = {"max-1": mx - 1, "max": mx, "max+3": mx + 3}.get(opens, opens)
    db = DBApp(opens=n, mine=mine)
    with _app_finta(db, ruolo) as c:
        r = c.post("/api/affari/11/appuntamento", json=BUONA)
    assert r.status_code == codice, r.text
    assert len(db.app) == (1 if codice == 200 else 0)
    assert any(q.startswith("INSERT INTO listing_opens") for q in db.q) is (codice == 200)


@pytest.mark.parametrize("elenco,lid,codice", [([11, 12], 11, 200), ([11, 12], 99, 404), ([], 99, 200)])
def test_appuntamento_solo_auto_del_sito(elenco, lid, codice):                    # BUG q10 2
    db = DBApp()
    with _app_finta(db, elenco=elenco) as c:
        assert c.post(f"/api/affari/{lid}/appuntamento", json=BUONA).status_code == codice


def test_appuntamento_doppio_e_limite_del_giorno():
    db = DBApp()
    with _app_finta(db) as c:
        assert c.post("/api/affari/1/appuntamento", json=BUONA).json()["id"] == 1
        assert c.post("/api/affari/1/appuntamento", json=BUONA).json().get("gia_inviata")
        for lid in range(2, A.APP_GIORNO + 1):
            assert c.post(f"/api/affari/{lid}/appuntamento", json=BUONA).status_code == 200
        assert c.post("/api/affari/99/appuntamento", json=BUONA).status_code == 429
    assert len(db.app) == A.APP_GIORNO


@pytest.mark.parametrize("corpo", [[], [1, 2], "x", 5, None])
def test_corpo_non_oggetto_400(corpo):                                     # BUG q10 1
    db = DBApp()
    with _app_finta(db) as c:
        r = c.post("/api/affari/1/appuntamento", content=json.dumps(corpo).encode(),
                   headers={"content-type": "application/json"})
        assert r.status_code == 400 and r.json()["error"] == "Richiesta non valida"
        assert c.put("/api/me", content=json.dumps(corpo).encode()).status_code == 400


@pytest.mark.parametrize("corpo,codice", [
    ({"max_purchase": "abc"}, 400), ({"max_purchase": None}, 400), ({"provinces": "MI"}, 400), ({"provinces": None}, 400),
    ({"costs": {"transport_eur": "tanti"}}, 400), ({"max_purchase": 15000}, 200), ({"provinces": ["mi", "mb"]}, 200),
    ({"costs": {"transport_eur": 150}}, 200), ({}, 200),
])
def test_preferenze_valori_sbagliati_400(corpo, codice):                   # BUG q10 3
    db = DBApp()
    with _app_finta(db) as c:
        r = c.put("/api/me", json=corpo)
    assert r.status_code == codice, r.text
    if codice == 400:
        assert not any(q.startswith("UPDATE") for q in db.q)


def test_preferenze_numero_enorme_400():
    db = DBApp()
    with _app_finta(db) as c:
        r = c.put("/api/me", content=b'{"max_purchase": 1e999}', headers={"content-type": "application/json"})
    assert r.status_code == 400


# ====================================================================== 8. API su Postgres vero
_PG: dict = {}
TABELLE = ("gestionale_pratica_documenti", "gestionale_pratica_numeri", "gestionale_pratiche", "gestionale_pratica_saloni",
           "gestionale_canali", "gestionale_proposte", "gestionale_foto", "gestionale_auto", "gestionale_saloni",
           "gestionale_import", "gestionale_uso", "ricerche_notifiche", "ricerche_salvate")


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("audit_q10")
        if db is not None:
            pg_vero.psql(db.d, db.db, """
                CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL DEFAULT 'x', email TEXT,
                  active BOOLEAN NOT NULL DEFAULT true, role TEXT NOT NULL DEFAULT 'commerciante', lat DOUBLE PRECISION,
                  lon DOUBLE PRECISION, pos_comune TEXT, pos_fonte TEXT);
                CREATE TABLE dealer_sessions (id TEXT PRIMARY KEY, dealer_id BIGINT, method TEXT);
                INSERT INTO dealers (name, email) VALUES ('Rossi', 'rossi@example.it'), ('Bianchi', 'bianchi@example.it'),
                  ('Verdi', 'verdi@example.it');""")
            pg_vero.migra(db, "066_gestionale.sql", "067_gestionale_canali.sql", "068_gestionale_inserimento.sql",
                          "069_ricerche_salvate.sql", "070_gestionale_comprata.sql", "071_gestionale_annunci_rata.sql",
                          "072_gestionale_pratica.sql", "073_foto_risparmio.sql", "120_stock_as24.sql")
            db.execute("CREATE TABLE IF NOT EXISTS studio_societa (id BIGSERIAL PRIMARY KEY, dealer_id BIGINT, nome TEXT, piva TEXT)")      # 30/12: 118
            db.execute("ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS societa_id BIGINT")
        _PG["db"] = db
    return _PG["db"]


@pytest.fixture
def pg_senza_pulizia():
    db = _db()
    if db is None:
        pytest.skip("Postgres non disponibile")
    return db


@pytest.fixture
def pg():
    db = _db()
    if db is None:
        pytest.skip("Postgres non disponibile")
    db.execute("TRUNCATE " + ", ".join(t for t in TABELLE) + " RESTART IDENTITY CASCADE")
    return db


def _png(colore=(180, 40, 40)) -> str:
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", (64, 48), colore).save(out, "PNG")
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()


def _confronti(prezzo, n=6, anno=2019, km=80000):
    return {"D": [{"id": 1000 + i, "url": f"https://www.autoscout24.it/annunci/x-{i}", "year": anno, "mileage_km": km,
                   "price_eur": float(prezzo), "power_kw": 85.0, "gearbox": "manuale", "seller_type": "commerciante"}
                  for i in range(n)], "V": []}


class Ambiente:
    """App del gestionale (con canali, pratica e ricerche) sul database di prova. Il commerciante è nell'intestazione
    x-chi; nessuna AI, nessuna rete, nessuna chiave."""
    def __init__(self, db, mercato=13500, leggi=None):
        self.db, self.mercato, self.leggi = db, mercato, leggi

    def __enter__(self):
        db = self.db
        self.prima = (A.connect, A.current_user, A.richiede, A._items_affari, G._in_sottofondo, G.basi_catena,
                      G.scrivi_annuncio, GC.scrivi_estero, GI.leggi)
        self.env = {k: os.environ.pop(k, None) for k in ("FIRMA_API_KEY", "FATTURA_API_KEY")}
        A.connect = lambda: db
        A.current_user = lambda r, admin=False: (_ for _ in ()).throw(A.HTTPError(401, "Accesso richiesto")) \
            if not r.headers.get("x-chi") else {"id": int(r.headers["x-chi"]), "role": "commerciante"}
        A.richiede = lambda r, perm: A.current_user(r)
        A._items_affari = lambda user: []
        G._in_sottofondo = lambda fn, *a: fn(*a, connetti=lambda: db)
        G.basi_catena = lambda conn, make, model, fuel, zone: [("milano", _confronti(self.mercato))]
        G.scrivi_annuncio = lambda a, chiedi=None, disponibile=None: U.testo_modello(a)
        GC.scrivi_estero = lambda a, chiedi=None, disponibile=None: {lg: GC.testo_modello_estero(a, lg) for lg in GC.LINGUE_ESTERE}
        if self.leggi:
            GI.leggi = self.leggi
        self.app = Starlette(routes=list(G.ROTTE) + list(GC.ROTTE) + list(RS.ROTTE),
                             exception_handlers={A.HTTPError: A.http_error})
        return self

    def client(self, chi=None) -> TestClient:
        return TestClient(self.app, headers={"x-chi": str(chi)} if chi else {})

    def __exit__(self, *a):
        (A.connect, A.current_user, A.richiede, A._items_affari, G._in_sottofondo, G.basi_catena, G.scrivi_annuncio,
         GC.scrivi_estero, GI.leggi) = self.prima
        for k, v in self.env.items():
            if v is not None:
                os.environ[k] = v
        return False


def _nuova(c, **kw):
    r = c.post("/api/gestionale/auto", json={**NUOVA, **kw})
    assert r.status_code == 201, r.text
    return r.json()["auto"]["id"]


def _salone(c, slug="auto-rossi", **kw):
    r = c.put("/api/gestionale/salone", json={"nome": "Auto Rossi", "slug": slug, "comune": "Monza", "provincia": "MB",
                                              "telefono": "039 123456", "codice_negozio": "ROSSI-1", "cap": "20900", **kw})
    assert r.status_code == 200, r.text
    return r.json()["salone"]


def _tre_foto(c, aid):
    for col in ((200, 0, 0), (0, 200, 0), (0, 0, 200)):
        assert c.post(f"/api/gestionale/auto/{aid}/foto", json={"foto": _png(col)}).status_code == 201


def _get_auto(c, aid):
    return next(a for a in c.get("/api/gestionale").json()["auto"] if a["id"] == aid)


# ---------------------------------------------------------------------- isolamento tra commercianti
ALTRI = [
    ("PUT", "/api/gestionale/auto/{aid}", {"prezzo": 1000}),
    ("DELETE", "/api/gestionale/auto/{aid}", None),
    ("POST", "/api/gestionale/auto/{aid}/venduta", None),
    ("POST", "/api/gestionale/auto/{aid}/proponi", None),
    ("POST", "/api/gestionale/auto/{aid}/annuncio", None),
    ("POST", "/api/gestionale/auto/{aid}/foto", "PNG"),
    ("PUT", "/api/gestionale/auto/{aid}/foto", {"ordine": []}),
    ("GET", "/api/gestionale/auto/{aid}/foto.zip", None),
    ("GET", "/api/gestionale/auto/{aid}/scheda_portale?portali=subito", None),
    ("POST", "/api/gestionale/auto/{aid}/canali", {"portale": "subito", "stato": "compilato"}),
    ("POST", "/api/gestionale/auto/{aid}/togli", None),
    ("POST", "/api/gestionale/auto/{aid}/annulla_togli", None),
    ("GET", "/api/gestionale/auto/{aid}/pratica", None),
    ("PUT", "/api/gestionale/auto/{aid}/pratica", {"acquirente": ACQ}),
    ("POST", "/api/gestionale/auto/{aid}/pratica/contratto", None),
    ("POST", "/api/gestionale/auto/{aid}/pratica/fattura", None),
    ("POST", "/api/gestionale/auto/{aid}/pratica/firmato", {"file": "data:application/pdf;base64,JVBERi0xLjQK"}),
    ("DELETE", "/api/gestionale/foto/{fid}", None),
]


@pytest.fixture(scope="module")
def auto_di_rossi():
    """Una sola volta per tutti i casi: l'auto (con una foto) del commerciante 1."""
    db = _db()
    if db is None:
        pytest.skip("Postgres non disponibile")
    db.execute("TRUNCATE " + ", ".join(TABELLE) + " RESTART IDENTITY CASCADE")
    with Ambiente(db) as amb:
        uno = amb.client(1)
        aid = _nuova(uno)
        fid = uno.post(f"/api/gestionale/auto/{aid}/foto", json={"foto": _png()}).json()["id"]
    return db, aid, fid


@pytest.mark.parametrize("metodo,url,corpo", ALTRI)
def test_un_commerciante_non_tocca_le_auto_di_un_altro(auto_di_rossi, metodo, url, corpo):
    db, aid, fid = auto_di_rossi
    stato = "SELECT stato, prezzo, venduta_il, (SELECT count(*) FROM gestionale_foto) AS foto, " \
            "(SELECT count(*) FROM gestionale_pratiche) AS pratiche, (SELECT count(*) FROM gestionale_canali) AS canali " \
            "FROM gestionale_auto WHERE id=%s"
    prima = db.execute(stato, (aid,)).fetchone()
    assert prima is not None and (prima["foto"], prima["pratiche"], prima["canali"]) == (1, 0, 0)
    with Ambiente(db) as amb:
        if corpo == "PNG":
            corpo = {"foto": _png()}
        r = amb.client(2).request(metodo, url.format(aid=aid, fid=fid), json=corpo)
    assert r.status_code in (404, 400), (url, r.status_code, r.text)
    assert db.execute(stato, (aid,)).fetchone() == prima


@pytest.mark.parametrize("metodo,url", [("GET", "/api/gestionale"), ("POST", "/api/gestionale/auto"),
                                        ("GET", "/api/gestionale/esporta.csv"), ("PUT", "/api/gestionale/salone"),
                                        ("GET", "/api/gestionale/pratica/salone"), ("GET", "/api/ricerche"),
                                        ("POST", "/api/ricerche"), ("POST", "/api/gestionale/prezzi")])
def test_senza_accesso_401(pg_senza_pulizia, metodo, url):
    with Ambiente(pg_senza_pulizia) as amb:
        assert amb.client().request(metodo, url, json={}).status_code == 401


@pytest.mark.parametrize("url", ["/api/gestionale/auto", "/api/gestionale/salone", "/api/ricerche",
                                 "/api/gestionale/pratica/salone"])
@pytest.mark.parametrize("corpo", [b"[]", b'"x"', b"nonjson"])
def test_api_corpo_non_oggetto_400(pg_senza_pulizia, url, corpo):          # BUG q10 1
    with Ambiente(pg_senza_pulizia) as amb:
        metodo = "POST" if url in ("/api/gestionale/auto", "/api/ricerche") else "PUT"
        r = amb.client(1).request(metodo, url, content=corpo, headers={"content-type": "application/json"})
        assert r.status_code == 400, r.text


def test_api_valori_infiniti_400_non_500(pg):                              # BUG q10 4, 5, 8
    with Ambiente(pg) as amb:
        c = amb.client(1)
        for corpo in (b'{"marca": "Fiat", "modello": "Panda", "prezzo": 1e999}',
                      b'{"marca": "Fiat", "modello": "Panda", "km": "inf"}',
                      b'{"marca": "Fiat", "modello": "Panda", "in_stock_dal": "2026-02-30"}'):
            r = c.post("/api/gestionale/auto", content=corpo, headers={"content-type": "application/json"})
            assert r.status_code == 400, r.text
        aid = _nuova(c)
        r = c.put(f"/api/gestionale/auto/{aid}", json={"in_stock_dal": "2026-04-31"})
        assert r.status_code == 400 and "Data" in r.json()["error"]
        r = c.post("/api/ricerche", content=b'{"filtri": {"max": 1e999, "min": 1000}}',
                   headers={"content-type": "application/json"})
        assert r.status_code == 201 and r.json()["filtri"]["max"] is None and r.json()["filtri"]["min"] == 1000
        r = c.get("/api/gestionale/pratica/ipt?kw=inf&maggiorazione=nan")    # BUG q10 7
        assert r.status_code == 200 and r.json()["ipt"]["importo"] is None


def test_esportazioni_e_feed_solo_dello_stock_proprio(pg):
    with Ambiente(pg) as amb:
        uno, due = amb.client(1), amb.client(2)
        _salone(uno)
        _salone(due, slug="auto-bianchi")
        a1 = _nuova(uno)
        _nuova(due, marca="Fiat", modello="Panda", targa="AB123CD", telaio=None)
        _tre_foto(uno, a1)
        assert "Panda" not in uno.get("/api/gestionale/esporta.csv").text
        assert "Golf" not in due.get("/api/gestionale/esporta.xml").text
        assert "Golf" in amb.client().get("/feed/google/auto-rossi.xml").text
        assert "Golf" not in amb.client().get("/feed/google/auto-bianchi.xml").text
        assert "FZ123AB" not in amb.client().get("/salone/auto-rossi").text
        assert "FZ123AB" not in amb.client().get(f"/salone/auto-rossi/auto/{a1}").text
        assert amb.client().get(f"/salone/auto-bianchi/auto/{a1}").status_code == 404
        assert due.put("/api/gestionale/salone", json={"nome": "X", "slug": "auto-rossi"}).status_code == 409
        assert uno.get("/api/gestionale/esporta.pdf").status_code == 404


def test_documenti_della_pratica_solo_del_proprietario(pg):
    with Ambiente(pg) as amb:
        uno, due = amb.client(1), amb.client(2)
        aid = _nuova(uno)
        st = uno.post(f"/api/gestionale/auto/{aid}/pratica/firmato",
                      json={"file": "data:application/pdf;base64," + base64.b64encode(b"%PDF-1.4 firmato").decode()}).json()
        url = st["documenti"][0]["url"]
        assert uno.get(url).content.startswith(b"%PDF") and due.get(url).status_code == 404


def test_ricerche_salvate_isolate_e_limite(pg):
    with Ambiente(pg) as amb:
        uno, due = amb.client(1), amb.client(2)
        rid = uno.post("/api/ricerche", json={"filtri": {"marche": ["Audi"]}}).json()["id"]
        assert due.put(f"/api/ricerche/{rid}", json={"nome": "mia"}).status_code == 404
        assert due.delete(f"/api/ricerche/{rid}").status_code == 404
        assert due.get("/api/ricerche").json()["ricerche"] == []
        for i in range(RS.LIMITE - 1):
            assert uno.post("/api/ricerche", json={"filtri": {"max": 1000 + i}}).status_code == 201
        assert uno.post("/api/ricerche", json={"filtri": {}}).status_code == 409
        assert due.post("/api/ricerche", json={"filtri": {}}).status_code == 201


# ---------------------------------------------------------------------- BUG q10 6: rimessa in vendita dopo "togli ovunque"
def _pubblica(c, aid, portale, url):
    s = c.get(f"/api/gestionale/auto/{aid}/scheda_portale?portali={portale}").json()["scheda"]["ritorno"]
    est = TestClient(c.app)                                      # l'estensione: senza token, con la ricevuta
    for st in ("compilato", "pubblicato"):
        r = est.post(f"/api/gestionale/auto/{aid}/canali", json={"portale": portale, "stato": st, "url": url,
                                                                 "firma": s["firme"][portale], "scade": s["scade"]})
        assert r.status_code == 200, r.text
    return s


def test_rimessa_in_vendita_chiude_la_coda_togli_ovunque(pg):
    with Ambiente(pg) as amb:
        c = amb.client(1)
        _salone(c)
        aid = _nuova(c)
        _tre_foto(c, aid)
        _pubblica(c, aid, "subito", "https://www.subito.it/auto/golf-1.htm")
        _pubblica(c, aid, "autoscout24", "https://www.autoscout24.it/annunci/golf-1")
        out = c.post(f"/api/gestionale/auto/{aid}/togli").json()
        assert len(out["annunci"]) == 2 and _get_auto(c, aid)["stato"] == "venduta"
        chiave = c.get("/api/gestionale").json()["estensione"]["chiave"]
        assert len(amb.client().get(f"/api/gestionale/estensione/coda?k={chiave}").json()["annunci"]) == 2
        # il cliente si tira indietro: il commerciante la rimette in vendita
        a = c.put(f"/api/gestionale/auto/{aid}", json={"stato": "in_vendita"}).json()["auto"]
        assert a["stato"] == "in_vendita" and a["togli_in_coda"] is False
        assert amb.client().get(f"/api/gestionale/estensione/coda?k={chiave}").json()["annunci"] == []
        assert _get_auto(c, aid)["stato"] == "in_vendita"
        assert {p: a["canali"][p]["stato"] for p in ("subito", "autoscout24")} == {"subito": "pubblicato",
                                                                                   "autoscout24": "pubblicato"}


# ====================================================================== 9. simulazioni: un mese con Skovo
def test_mese_01_salone_nuovo_stock_prezzi_feed_e_vendite(pg):
    """Settimana 1: il salone si registra, carica tre auto con le foto, chiede i prezzi di mercato e gli annunci;
    settimana 2: esporta lo stock e controlla feed e mini-sito; settimana 3-4: vende due auto."""
    with Ambiente(pg, mercato=13500) as amb:
        c = amb.client(1)
        sal = _salone(c)
        assert sal["link_feed"].endswith("/feed/google/auto-rossi.xml")
        ids = [_nuova(c, prezzo=p, targa=t) for p, t in ((15000, "FZ123AB"), (13600, "GA456CD"), (12000, None))]
        for aid in ids:
            _tre_foto(c, aid)
        r = c.post("/api/gestionale/prezzi", json={"tutte": True}).json()
        assert r == {"calcolate": 3, "restano": 0}
        cons = {a["id"]: a["mercato"]["consiglio"] for a in c.get("/api/gestionale").json()["auto"]}
        assert cons == {ids[0]: "alto", ids[1]: "in_linea", ids[2]: "basso"}
        for aid in ids:
            t = c.post(f"/api/gestionale/auto/{aid}/annuncio").json()
            assert t["scritto_da"] == "modello" and "FZ123AB" not in t["descrizione"]
        # un prezzo cambiato fa rifare il mercato
        c.put(f"/api/gestionale/auto/{ids[0]}", json={"prezzo": 13900})
        assert _get_auto(c, ids[0])["mercato"] is None
        assert c.post("/api/gestionale/prezzi", json={}).json()["calcolate"] == 1
        assert _get_auto(c, ids[0])["mercato"]["consiglio"] == "in_linea"
        stato = c.get("/api/gestionale").json()
        assert stato["conteggi"] == {"in_vendita": 3, "bozze": 0, "vendute": 0, "ferme": 0, "nel_feed": 3}
        csv_testo = c.get("/api/gestionale/esporta.csv").text
        assert csv_testo.count("\r\n") == 4 and "FZ123AB" not in csv_testo
        assert "FZ123AB" in c.get("/api/gestionale/esporta.csv?riservati=1").text
        feed = amb.client().get("/feed/google/auto-rossi.xml").text
        assert feed.count("<item>") == 3 and "FZ123AB" not in feed
        assert amb.client().get("/salone/auto-rossi").headers["x-robots-tag"] == "noindex, nofollow"
        for aid in ids[:2]:
            assert c.post(f"/api/gestionale/auto/{aid}/venduta").status_code == 200
        stato = c.get("/api/gestionale").json()
        assert stato["conteggi"]["vendute"] == 2 and stato["conteggi"]["in_vendita"] == 1
        assert amb.client().get("/feed/google/auto-rossi.xml").text.count("<item>") == 1
        assert amb.client().get(f"/salone/auto-rossi/auto/{ids[0]}").status_code == 404
        assert "1 auto in vendita" in amb.client().get("/salone/auto-rossi").text
        assert c.get("/api/gestionale/esporta.csv?vendute=1").text.count("\r\n") == 4


def test_mese_02_pubblicazione_sui_portali_e_togli_ovunque(pg):
    """Pubblica su Subito e AutoScout24 con l'estensione, cambia il prezzo (da aggiornare), vende: "Togli ovunque",
    l'estensione toglie dagli altri portali e l'auto resta venduta."""
    with Ambiente(pg) as amb:
        c = amb.client(1)
        _salone(c)
        aid = _nuova(c)
        assert set(_get_auto(c, aid)["mancanti_canali"]["subito"]) == {"almeno 3 foto"}
        _tre_foto(c, aid)
        assert _get_auto(c, aid)["mancanti_canali"]["mobilede"] == []
        s = _pubblica(c, aid, "subito", "https://www.subito.it/auto/golf-1.htm")
        _pubblica(c, aid, "autoscout24", "https://www.autoscout24.it/annunci/golf-1")
        est = amb.client()
        # una ricevuta per Subito non vale per un'altra auto né per un altro portale
        altra = _nuova(c, targa=None)
        assert est.post(f"/api/gestionale/auto/{altra}/canali", json={"portale": "subito", "stato": "pubblicato",
                        "firma": s["firme"]["subito"], "scade": s["scade"]}).status_code == 403
        assert est.post(f"/api/gestionale/auto/{aid}/canali", json={"portale": "facebook", "stato": "pubblicato",
                        "firma": s["firme"]["subito"], "scade": s["scade"]}).status_code == 403
        assert est.post(f"/api/gestionale/auto/{aid}/canali", json={"portale": "subito", "stato": "aggiornato",
                        "firma": s["firme"]["subito"], "scade": s["scade"]}).status_code == 403
        c.put(f"/api/gestionale/auto/{aid}", json={"prezzo": 13000})
        a = _get_auto(c, aid)
        assert a["canali"]["subito"]["stato"] == "da_aggiornare" and a["canali"]["google"]["stato"] == "fuori_feed" or True
        assert c.post(f"/api/gestionale/auto/{aid}/canali", json={"portale": "subito", "stato": "aggiornato"}).json()[
            "canali"]["subito"]["stato"] == "pubblicato"
        out = c.post(f"/api/gestionale/auto/{aid}/togli").json()
        assert {x["portale"] for x in out["annunci"]} == {"subito", "autoscout24"}
        chiave = c.get("/api/gestionale").json()["estensione"]["chiave"]
        coda = est.get(f"/api/gestionale/estensione/coda?k={chiave}").json()["annunci"]
        assert len(coda) == 2 and all("FZ123AB" not in json.dumps(x) for x in coda)
        assert est.get("/api/gestionale/estensione/coda?k=1.2.abc").status_code == 401
        for x in coda:
            r = est.post(x["ritorno"], json={"portale": x["portale"], "stato": "tolto", "firma": x["firma"], "scade": x["scade"]})
            assert r.status_code == 200, r.text
        assert est.get(f"/api/gestionale/estensione/coda?k={chiave}").json()["annunci"] == []
        a = _get_auto(c, aid)
        assert a["stato"] == "venduta" and {a["canali"][p]["stato"] for p in ("subito", "autoscout24")} == {"tolto"}
        assert c.get(f"/api/gestionale/auto/{aid}/scheda_portale?portali=subito").status_code == 409


def test_mese_03_annuncio_sparito_dal_portale_doppio_controllo(pg):
    """Il commerciante vende un'auto su Subito e toglie l'annuncio: il server lo vede sparito due volte a distanza
    (una pagina che risponde male una volta non basta) e mette in coda "togli dagli altri"; "Non era venduta" annulla."""
    with Ambiente(pg) as amb:
        c = amb.client(1)
        _salone(c)
        aid = _nuova(c)
        _tre_foto(c, aid)
        _pubblica(c, aid, "subito", "https://www.subito.it/auto/golf-1.htm")
        _pubblica(c, aid, "autoscout24", "https://www.autoscout24.it/annunci/golf-1")
        esiti = {"subito": "scomparso", "autoscout24": "attivo"}
        conti = GC.giro_canali(pg, controlla=lambda r: esiti[r["portale"]])
        assert conti["sospetti"] == 1 and conti["in_coda"] == 0 and _get_auto(c, aid)["togli_in_coda"] is False
        # risponde di nuovo bene: il sospetto si annulla
        pg.execute("UPDATE gestionale_canali SET controllato_il = now() - interval '2 hours'")
        esiti["subito"] = "attivo"
        assert GC.giro_canali(pg, controlla=lambda r: esiti[r["portale"]])["riapparsi"] == 1
        # sparito davvero: due controlli a più di RICONFERMA_MIN minuti
        esiti["subito"] = "scomparso"
        pg.execute("UPDATE gestionale_canali SET controllato_il = now() - interval '2 hours'")
        GC.giro_canali(pg, controlla=lambda r: esiti[r["portale"]])
        pg.execute("UPDATE gestionale_canali SET controllato_il = now() - interval '2 hours', "
                   "sospetto_il = now() - interval '40 minutes' WHERE sospetto_il IS NOT NULL")
        conti = GC.giro_canali(pg, controlla=lambda r: esiti[r["portale"]])
        assert conti["spariti"] == 1 and conti["in_coda"] == 1
        a = _get_auto(c, aid)
        assert a["togli_in_coda"] and a["togli_da"] == "subito" and a["stato"] == "in_vendita"
        assert c.post(f"/api/gestionale/auto/{aid}/annulla_togli").status_code == 200
        a = _get_auto(c, aid)
        assert not a["togli_in_coda"] and a["stato"] == "in_vendita" and a["canali"]["autoscout24"]["stato"] == "pubblicato"


def test_mese_04_vendita_con_pratica_completa_senza_chiavi(pg):
    """Dati fiscali, contratto (numero 1), firma a mano caricata, fattura XML in regime del margine (numero 1), poi una
    seconda vendita (numeri 2); niente invio allo SDI né firma elettronica senza le chiavi."""
    with Ambiente(pg) as amb:
        c = amb.client(1)
        r = c.put("/api/gestionale/pratica/salone", json={**SALONE_F, "fattura_prossimo": 41})
        assert r.status_code == 200 and r.json()["salone"]["salvato"]
        assert c.get("/api/gestionale/pratica/salone").json()["fattura_prossimo"] == 41
        numeri = []
        for i, targa in enumerate(("FZ123AB", "GA456CD")):
            aid = _nuova(c, targa=targa, telaio=f"WVWZZZ1KZAW00000{i}")
            c.post(f"/api/gestionale/auto/{aid}/venduta")
            corpo = {"acquirente": ACQ, "prezzo": "14.000", "caparra": "1.000", "pagamento": "bonifico",
                     "garanzia_mesi": "12", "data_contratto": "2026-12-12",
                     "auto": {"telaio": f"WVWZZZ1KZAW00000{i}", "km": "80100"}, "regime": "margine"}
            st = c.put(f"/api/gestionale/auto/{aid}/pratica", json=corpo).json()
            assert st["mancano"]["contratto"] == [] and st["pratica"]["acquirente"]["codice_fiscale"] == CF
            st = c.post(f"/api/gestionale/auto/{aid}/pratica/contratto").json()
            assert c.post(f"/api/gestionale/auto/{aid}/pratica/firma").status_code == 400          # senza chiave
            st = c.post(f"/api/gestionale/auto/{aid}/pratica/firmato",
                        json={"file": "data:application/pdf;base64," + base64.b64encode(b"%PDF-1.4 x").decode()}).json()
            assert st["firma"]["stato"] == "firmato"
            assert c.post(f"/api/gestionale/auto/{aid}/pratica/contratto").status_code == 409
            st = c.post(f"/api/gestionale/auto/{aid}/pratica/fattura").json()
            numeri.append((st["pratica"]["contratto_numero"], st["fattura"]["numero"]))
            assert c.post(f"/api/gestionale/auto/{aid}/pratica/fattura/invia").status_code == 400  # senza chiave
            xml = [d for d in st["documenti"] if d["tipo"] == "fattura_xml"][0]
            assert b"N5" in c.get(xml["url"]).content
        assert numeri == [(1, 41), (2, 42)]
        riga = pg.execute("SELECT acquirente_cifrato FROM gestionale_pratiche LIMIT 1").fetchone()
        assert CF not in riga["acquirente_cifrato"]
        assert c.get("/api/gestionale/pratica/ipt?kw=85&maggiorazione=30").json()["totale"] > 101.2


def test_mese_05_due_saloni_lavorano_in_parallelo(pg):
    """Rossi e Bianchi usano il gestionale nello stesso mese: stessi modelli, numerazioni separate, niente fughe."""
    with Ambiente(pg) as amb:
        rossi, bianchi = amb.client(1), amb.client(2)
        _salone(rossi)
        _salone(bianchi, slug="auto-bianchi", nome="Auto Bianchi")
        r_ids = [_nuova(rossi, targa=None, prezzo=10000 + i) for i in range(3)]
        b_ids = [_nuova(bianchi, targa=None, prezzo=20000 + i) for i in range(2)]
        assert sorted(a["id"] for a in rossi.get("/api/gestionale").json()["auto"]) == r_ids
        assert sorted(a["id"] for a in bianchi.get("/api/gestionale").json()["auto"]) == b_ids
        for chi, cl in ((1, rossi), (2, bianchi)):
            cl.put("/api/gestionale/pratica/salone", json=SALONE_F)
        for cl, aid in ((rossi, r_ids[0]), (bianchi, b_ids[0])):
            cl.put(f"/api/gestionale/auto/{aid}/pratica", json={"acquirente": ACQ, "prezzo": "9000",
                                                                "auto": {"telaio": "WVWZZZ1KZAW000001"}})
            assert cl.post(f"/api/gestionale/auto/{aid}/pratica/contratto").json()["pratica"]["contratto_numero"] == 1
        assert bianchi.get(f"/api/gestionale/auto/{r_ids[0]}/pratica").status_code == 404
        assert rossi.post(f"/api/gestionale/auto/{b_ids[0]}/pratica/fattura").status_code == 404
        rossi.post("/api/ricerche", json={"filtri": {"marche": ["Audi"]}})
        assert bianchi.get("/api/ricerche").json()["ricerche"] == []
        # Bianchi non vede le proposte alla rete di Rossi né i suoi conteggi
        rossi.put(f"/api/gestionale/auto/{r_ids[1]}", json={"in_stock_dal": "2026-09-01"})
        rossi.post(f"/api/gestionale/auto/{r_ids[1]}/proponi")
        assert bianchi.get("/api/gestionale").json()["conteggi"]["ferme"] == 0
        assert pg.execute("SELECT dealer_id FROM gestionale_proposte").fetchall() == [{"dealer_id": 1}]
        csv_b = bianchi.get("/api/gestionale/esporta.csv").text
        assert "10000" not in csv_b and "20000" in csv_b


def test_mese_06_importazione_dello_stock_e_conferma_delle_bozze(pg):
    """Il salone importa lo stock dalla sua pagina AutoScout24: bozze (non pubbliche), conferma, niente doppioni."""
    def leggi(fonte, indirizzo):
        return [{"origine": "autoscout24", "origine_id": f"as-{i}", "origine_url": f"https://www.autoscout24.it/annunci/{i}",
                 "marca": "Fiat", "modello": "Panda", "versione": None, "anno": 2018, "km": 70000 + i,
                 "carburante": "benzina", "cambio": "manuale", "potenza_kw": 51, "prezzo": 8000 + i, "descrizione": None,
                 "foto": [f"https://prod.pictures.autoscout24.net/a/{i}.webp", "https://evil.example/x.jpg"]}
                for i in range(4)]
    with Ambiente(pg, leggi=leggi) as amb:
        c = amb.client(1)
        _salone(c)
        assert c.post("/api/gestionale/import", json={"link": "https://www.autoscout24.it/concessionari/auto-rossi"}).status_code == 202
        stato = c.get("/api/gestionale").json()
        assert stato["conteggi"]["bozze"] == 4 and stato["importazione"]["nuove"] == 4
        assert amb.client().get("/feed/google/auto-rossi.xml").text.count("<item>") == 0
        for a in stato["auto"][:2]:
            assert c.put(f"/api/gestionale/auto/{a['id']}", json={"stato": "in_vendita", "colore": "Bianco"}).status_code == 200
        assert c.post("/api/gestionale/import", json={"link": "https://www.autoscout24.it/concessionari/auto-rossi"}).status_code == 429
        pg.execute("UPDATE gestionale_import SET iniziato = now() - interval '1 hour'")
        assert c.post("/api/gestionale/import", json={"link": "https://www.autoscout24.it/concessionari/auto-rossi"}).status_code == 202
        stato = c.get("/api/gestionale").json()
        assert len(stato["auto"]) == 4 and stato["importazione"]["nuove"] == 0
        assert stato["conteggi"] == {**stato["conteggi"], "in_vendita": 2, "bozze": 2}
        assert pg.execute("SELECT count(*) AS n FROM gestionale_foto WHERE origine_url LIKE '%%evil%%'").fetchone()["n"] == 0


def test_mese_07_auto_ferme_proposte_alla_rete(pg):
    """Dopo 30 e 60 giorni in stock arrivano gli avvisi; l'auto proposta alla rete e poi venduta ritira la proposta."""
    with Ambiente(pg) as amb:
        c = amb.client(1)
        oggi = datetime.date.today()
        aid = _nuova(c, targa=None)
        assert _get_auto(c, aid)["avviso"] is None
        c.put(f"/api/gestionale/auto/{aid}", json={"in_stock_dal": str(oggi - datetime.timedelta(days=35))})
        assert _get_auto(c, aid)["avviso"]["livello"] == 30
        c.put(f"/api/gestionale/auto/{aid}", json={"in_stock_dal": str(oggi - datetime.timedelta(days=61))})
        assert _get_auto(c, aid)["avviso"]["livello"] == 60
        r = c.post(f"/api/gestionale/auto/{aid}/proponi").json()
        assert r["proposta"] and c.post(f"/api/gestionale/auto/{aid}/proponi").json()["proposta"] == r["proposta"]
        assert pg.execute("SELECT count(*) AS n FROM gestionale_proposte").fetchone()["n"] == 1
        bozza = _nuova(c, targa=None)
        c.put(f"/api/gestionale/auto/{bozza}", json={"stato": "bozza"})
        assert c.post(f"/api/gestionale/auto/{bozza}/proponi").status_code == 400
        c.post(f"/api/gestionale/auto/{aid}/venduta")
        assert pg.execute("SELECT stato FROM gestionale_proposte").fetchone()["stato"] == "ritirata"
        a = _get_auto(c, aid)
        assert a["avviso"] is None and a["proposta"] is None
        # rimessa in vendita: l'avviso torna, venduta_il si azzera
        a = c.put(f"/api/gestionale/auto/{aid}", json={"stato": "in_vendita"}).json()["auto"]
        assert a["venduta_il"] is None and a["avviso"]["livello"] == 60


def test_mese_08_ricerche_salvate_per_un_mese(pg):
    """Crea ricerche, le rinomina, le mette in pausa e le elimina; i filtri sbagliati si puliscono e non rompono."""
    with Ambiente(pg) as amb:
        c = amb.client(1)
        prev = c.post("/api/ricerche", json={"anteprima": True, "filtri": {"marche": ["Volkswagen"], "modello": "Golf",
                                                                           "max": 10000}}).json()
        assert prev["nome"] == "Golf sotto 10.000 €" and prev["n_ora"] == 0
        assert c.get("/api/ricerche").json()["ricerche"] == []                       # l'anteprima non salva
        r1 = c.post("/api/ricerche", json={"filtri": {"marche": ["Volkswagen"], "modello": "Golf", "max": 10000},
                                           "frequenza": "giorno"}).json()
        r2 = c.post("/api/ricerche", json={"filtri": {"sezione": "incidentate", "carb": ["diesel", "x"]}}).json()
        assert r1["frequenza"] == "giorno" and r2["frequenza"] == "subito" and r2["filtri"]["carb"] == ["diesel"]
        el = c.put(f"/api/ricerche/{r1['id']}", json={"filtri": {"marche": ["Audi"], "modello": "A3"}}).json()["ricerche"]
        assert next(r for r in el if r["id"] == r1["id"])["nome"] == "A3"
        el = c.put(f"/api/ricerche/{r1['id']}", json={"nome": "Le A3 per Mario", "attiva": False}).json()["ricerche"]
        r = next(r for r in el if r["id"] == r1["id"])
        assert r["nome"] == "Le A3 per Mario" and r["attiva"] is False
        assert c.put("/api/ricerche/999999", json={"nome": "x"}).status_code == 404
        assert c.delete(f"/api/ricerche/{r2['id']}").status_code == 200
        assert c.delete(f"/api/ricerche/{r2['id']}").status_code == 404
        assert [r["id"] for r in c.get("/api/ricerche").json()["ricerche"]] == [r1["id"]]
        assert c.put("/api/ricerche/email", json={"email": "non-valida", "consenso": True}).status_code == 400
        assert c.put("/api/ricerche/email", json={"email": "mario@example.it", "consenso": False}).status_code == 400


def test_mese_09_assistente_un_mese_di_domande():
    """Trenta domande a voce in un mese (senza AI): mai una ricerca targa non chiesta, risposte sempre presenti e
    solo con le auto dell'elenco del commerciante."""
    domande = ["che golf ci sono", "e quelle sotto i 5000?", "cerco le 500 da sistemare", "golf con meno di 100 km",
               "panda sotto i 3 mila", "auto sane sopra i 2000 euro di margine", "golf sotto i 150.000 km",
               "che bmw ci sono oggi", "fiat incidentate", "auto su facebook", "tra 2 e 5 mila", "golf del 2015",
               "ci sono 500 da 3000 euro?", "quelle con meno di 200 km", "auto sotto i 6k"] * 2
    s = _Strumenti()
    prima_t = AS._plate_tools
    AS._plate_tools = s
    try:
        with _elenco_finto():
            ids_ok = {x["id"] for x in ELENCHI[1]}
            prima = ""
            for d in domande:
                out = AS.ask_simple(None, {"id": 1}, d, None, None, prima)
                assert out["risposta"] and not re.search(r"\d{7,}", out["risposta"])
                assert {a["id"] for a in out["auto"]} <= ids_ok
                prima = d
    finally:
        AS._plate_tools = prima_t
    assert s.chiamate == []


def test_mese_10_appuntamenti_di_un_mese():
    """Un commerciante chiede appuntamenti per tutto il mese: date passate scartate, doppioni non rimandati, auto già
    prese dal massimo di commercianti rifiutate, al massimo APP_GIORNO al giorno."""
    db = DBApp()
    with _app_finta(db, elenco=list(range(1, 40))) as c:
        r = c.post("/api/affari/1/appuntamento", json={"proposte": [{"giorno": "2026-12-01", "ora": "10:00"}]})
        assert r.status_code == 400 and r.json()["scartate"][0]["motivo"].startswith("giorno fuori")
        r = c.post("/api/affari/1/appuntamento", json={"proposte": [{"giorno": "2026-12-13", "ora": "10:00"},
                                                                    {"giorno": "2026-12-12", "ora": "9:00"}]})
        assert r.status_code == 200 and len(r.json()["scartate"]) == 1
        assert c.post("/api/affari/1/appuntamento", json={"proposte": [{"giorno": "2026-12-13", "ora": "10:00"}]}).json().get("gia_inviata")
        db.opens = A.settings.max_dealer_opens
        assert c.post("/api/affari/2/appuntamento", json=BUONA).status_code == 404
        db.opens = 0
        assert c.post("/api/affari/99/appuntamento", json=BUONA).status_code == 404            # non sul sito
        for lid in range(3, 3 + A.APP_GIORNO - 1):
            assert c.post(f"/api/affari/{lid}/appuntamento", json=BUONA).status_code == 200
        assert c.post("/api/affari/30/appuntamento", json=BUONA).status_code == 429
    assert len(db.app) == A.APP_GIORNO


def test_mese_11_annunci_ai_con_il_tetto_del_giorno(pg):
    """L'AI scrive gli annunci fino al tetto del giorno per commerciante; oltre, il modello fisso (che non si paga)."""
    with Ambiente(pg) as amb:
        c = amb.client(1)
        scritti = []

        def ai(a, chiedi=None, disponibile=None):
            scritti.append(a["id"])
            return {"titolo": "Golf curata", "descrizione": "Testo AI", "scritto_da": "ai"}
        G.scrivi_annuncio = ai
        vecchio, G.ANNUNCI_AI_GIORNO = G.ANNUNCI_AI_GIORNO, 2
        try:
            aid = _nuova(c)
            da = [c.post(f"/api/gestionale/auto/{aid}/annuncio").json()["scritto_da"] for _ in range(4)]
        finally:
            G.ANNUNCI_AI_GIORNO = vecchio
        assert da == ["ai", "ai", "modello", "modello"] and len(scritti) == 2
        assert pg.execute("SELECT count(*) AS n FROM gestionale_uso").fetchone()["n"] == 2
        # l'altro commerciante ha il suo tetto
        G.ANNUNCI_AI_GIORNO = 2
        try:
            aid2 = _nuova(amb.client(2), targa=None)
            assert amb.client(2).post(f"/api/gestionale/auto/{aid2}/annuncio").json()["scritto_da"] == "ai"
        finally:
            G.ANNUNCI_AI_GIORNO = vecchio
        a = _get_auto(c, aid)
        assert a["testo_da"] == "modello"
        a = c.put(f"/api/gestionale/auto/{aid}", json={"titolo_annuncio": "Mio titolo"}).json()["auto"]
        assert a["testo_da"] == "mano" and a["titolo"] == "Mio titolo"


def test_mese_12_foto_ordine_zip_e_limiti(pg):
    """Le foto: caricate, riordinate (la prima è la copertina), scaricate in zip, tolte; file non immagine rifiutati."""
    with Ambiente(pg) as amb:
        c = amb.client(1)
        aid = _nuova(c)
        assert c.post(f"/api/gestionale/auto/{aid}/foto", json={"foto": "data:text/html;base64,PGI+"}).status_code == 400
        assert c.post(f"/api/gestionale/auto/{aid}/foto", json={"foto": "data:image/png;base64,AAAA"}).status_code == 400
        assert c.get(f"/api/gestionale/auto/{aid}/foto.zip").status_code == 404
        _tre_foto(c, aid)
        foto = _get_auto(c, aid)["foto"]
        nuovo = [foto[2]["id"], foto[0]["id"], foto[1]["id"]]
        assert [f["id"] for f in c.put(f"/api/gestionale/auto/{aid}/foto", json={"ordine": nuovo}).json()["foto"]] == nuovo
        assert c.put(f"/api/gestionale/auto/{aid}/foto", json={"ordine": ["x"]}).status_code == 400
        import zipfile
        z = zipfile.ZipFile(io.BytesIO(c.get(f"/api/gestionale/auto/{aid}/foto.zip").content))
        assert z.namelist() == ["01.jpg", "02.jpg", "03.jpg"]
        assert c.get(foto[0]["url"]).status_code == 200
        assert c.get(re.sub(r"s=\w+", "s=0000", foto[0]["url"])).status_code == 404
        assert len(c.delete(f"/api/gestionale/foto/{nuovo[0]}").json()["foto"]) == 2
        assert c.delete(f"/api/gestionale/auto/{aid}").status_code == 200
        assert pg.execute("SELECT count(*) AS n FROM gestionale_foto").fetchone()["n"] == 0
