"""Gestionale Skovo v1 (26/11): consiglio di prezzo, esportazioni CSV/XML, feed Google, mini-sito, importazione e API
dello stock. Le parti senza database girano sempre; le API girano su un Postgres vero temporaneo (tests/pg_vero): se
Postgres non è installato quei test non fanno nulla, come gli altri test su pg_vero."""
import base64
import csv
import datetime
import io
import json
import xml.etree.ElementTree as ET
import zipfile

from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder import regole as RG
from dealfinder.web import app as A
from dealfinder.web import gestionale as G
from dealfinder.web import gestionale_import as GI
from dealfinder.web import gestionale_uscite as U

OGGI = datetime.date(2026, 11, 26)
VB = RG.regole().valore_base
GNS = "{http://base.google.com/ns/1.0}"
BASE = "https://skovo.example"


def auto(**kw):
    a = {"id": 7, "stato": "in_vendita", "marca": "Volkswagen", "modello": "Golf", "versione": "1.6 TDI Business",
         "anno": 2019, "km": 80000, "carburante": "diesel", "cambio": "manuale", "potenza_kw": 85, "prezzo": 14000,
         "colore": "Grigio", "descrizione": "Tagliandi in sede.", "targa": "FZ123AB", "telaio": None,
         "dotazioni": ["Clima automatico", "Sensori & camera <post>"], "titolo_annuncio": None, "testo_annuncio": None,
         "origine_url": None, "in_stock_dal": "2026-10-01",
         "foto": ["/salone-foto/1.jpg?s=aa", "/salone-foto/2.jpg?s=bb"]}
    a.update(kw)
    return a


def confronto(prezzo, i=0, anno=2019, km=80000, **kw):
    c = {"id": 1000 + i, "url": f"https://www.autoscout24.it/annunci/x-{i}", "year": anno, "mileage_km": km,
         "price_eur": float(prezzo), "power_kw": 85.0, "gearbox": "manuale", "seller_type": "commerciante"}
    c.update(kw)
    return c


def base(prezzi, vendute=()):
    return {"D": [confronto(p, i) for i, p in enumerate(prezzi)],
            "V": [confronto(p, 100 + i) for i, p in enumerate(vendute)]}


SALONE = {"dealer_id": 1, "slug": "auto-rossi", "nome": "Auto Rossi & Figli", "indirizzo": "Via Roma 1",
          "comune": "Monza", "provincia": "MB", "telefono": "039 123456", "descrizione": None, "codice_negozio": "ROSSI-1",
          "sito_attivo": True, "indicizzabile": False}


# ------------------------------------------------------------------ 2. prezzo giusto
def test_prezzo_alto_in_linea_basso_con_i_confronti():
    b = base([13000, 13400, 13500, 13500, 13600, 14000])
    alto = U.prezzo_giusto(auto(prezzo=15000), b, VB, OGGI)
    assert alto["consiglio"] == "alto" and alto["mercato"] == 13500 and alto["confronti"] == 6
    assert alto["differenza"] == 1500 and alto["fonte"] == "commercianti" and "6 confronti" in alto["testo"]
    linea = U.prezzo_giusto(auto(prezzo=13900), b, VB, OGGI)
    assert linea["consiglio"] == "in_linea" and linea["confronti"] == 6
    basso = U.prezzo_giusto(auto(prezzo=12000), b, VB, OGGI)
    assert basso["consiglio"] == "basso" and basso["differenza"] == -1500
    assert "alza" not in basso["testo"].lower() and "aument" not in basso["testo"].lower()


def test_prezzo_soglia_del_cinque_per_cento():
    b = base([10000] * 6)
    assert U.prezzo_giusto(auto(prezzo=10500), b, VB, OGGI)["consiglio"] == "in_linea"
    assert U.prezzo_giusto(auto(prezzo=10550), b, VB, OGGI)["consiglio"] == "alto"
    assert U.prezzo_giusto(auto(prezzo=9500), b, VB, OGGI)["consiglio"] == "in_linea"
    assert U.prezzo_giusto(auto(prezzo=9450), b, VB, OGGI)["consiglio"] == "basso"


def test_prezzo_mai_gonfiato():
    """Il mercato non supera mai la mediana dei confronti (arrotondato in giù) e un annuncio fuori scala non lo alza."""
    prezzi = [12910, 13040, 13180, 13270, 13390, 13460, 13999]
    m = U.prezzo_giusto(auto(prezzo=13000), base(prezzi), VB, OGGI)
    assert m["mercato"] <= sorted(prezzi)[len(prezzi) // 2] and m["mercato"] % 50 == 0
    con_finto = U.prezzo_giusto(auto(prezzo=13000), base(prezzi + [39000]), VB, OGGI)
    assert con_finto["mercato"] <= 13300


def test_prezzo_pochi_confronti_nessun_numero():
    m = U.prezzo_giusto(auto(), base([13000, 13500, 14000]), VB, OGGI)
    assert m["consiglio"] == "dati_insufficienti" and m["mercato"] is None and m["confronti"] == 0
    assert "non inventiamo" in m["testo"]
    assert U.prezzo_giusto(auto(), None, VB, OGGI)["consiglio"] == "dati_insufficienti"


def test_prezzo_con_le_sole_vendute_e_senza_prezzo():
    m = U.prezzo_giusto(auto(prezzo=12000), base([], vendute=[11800, 12000, 12000, 12100, 12200, 12300]), VB, OGGI)
    assert m["fonte"] == "vendute" and m["confronti"] == 6 and m["consiglio"] == "in_linea"
    s = U.prezzo_giusto(auto(prezzo=None), base([10000] * 6), VB, OGGI)
    assert s["consiglio"] == "senza_prezzo" and s["mercato"] == 10000 and s["confronti"] == 6


def test_prezzo_non_si_confronta_con_il_proprio_annuncio():
    b = base([10000] * 5)
    mio = b["D"][0]["url"]
    assert U.prezzo_giusto(auto(prezzo=10000), b, VB, OGGI)["confronti"] == 5
    assert U.prezzo_giusto(auto(prezzo=10000, origine_url=mio), b, VB, OGGI)["consiglio"] == "dati_insufficienti"


def test_prezzo_dati_incompleti_e_confronti_solo_simili():
    assert U.prezzo_giusto(auto(km=None), base([10000] * 6), VB, OGGI)["motivo"] == "dati_auto_incompleti"
    assert U.prezzo_giusto(auto(carburante=None), base([10000] * 6), VB, OGGI)["motivo"] == "dati_auto_incompleti"
    lontane = {"D": [confronto(9000, i, anno=2012, km=220000) for i in range(8)], "V": []}
    assert U.prezzo_giusto(auto(), lontane, VB, OGGI)["consiglio"] == "dati_insufficienti"


def test_riga_valutazione_normalizza_come_gli_annunci():
    t = U.riga_valutazione(auto(marca="VW", modello="Golf", carburante="diesel"))
    assert (t["make"], t["model"], t["fuel"], t["gearbox"]) == ("volkswagen", "golf", "diesel", "manuale")
    assert U.riga_valutazione(auto(marca="Mercedes", modello="Classe A"))["make"] == "mercedes-benz"


def test_avviso_auto_ferma():
    assert U.avviso_ferma(29) is None and U.avviso_ferma(None) is None
    assert U.avviso_ferma(30)["livello"] == 30 and U.avviso_ferma(59)["livello"] == 30
    assert U.avviso_ferma(60)["livello"] == 60 and "rete Skovo" in U.avviso_ferma(75)["testo"]


# ------------------------------------------------------------------ 4. esportazioni
def test_csv_colonne_e_valori():
    testo = U.esporta_csv([auto(), auto(id=8, prezzo=None, dotazioni=[], foto=[])], BASE, "auto-rossi")
    assert testo.startswith("﻿")
    righe = list(csv.reader(io.StringIO(testo.lstrip("﻿")), delimiter=";"))
    assert tuple(righe[0]) == U.COLONNE_CSV and len(righe) == 3
    r = dict(zip(righe[0], righe[1]))
    assert r["marca"] == "Volkswagen" and r["km"] == "80000" and r["prezzo"] == "14000" and r["potenza_cv"] == "116"
    assert r["dotazioni"] == "Clima automatico | Sensori & camera <post>"
    assert r["foto"] == f"{BASE}/salone-foto/1.jpg?s=aa | {BASE}/salone-foto/2.jpg?s=bb"
    assert r["link"] == f"{BASE}/salone/auto-rossi/auto/7" and r["titolo"] == "Volkswagen Golf 1.6 TDI Business 2019"
    assert dict(zip(righe[0], righe[2]))["prezzo"] == ""


def test_csv_targa_solo_se_chiesta_e_niente_formule():
    assert "FZ123AB" not in U.esporta_csv([auto()], BASE, "auto-rossi") and "targa" not in U.COLONNE_CSV
    ris = list(csv.reader(io.StringIO(U.esporta_csv([auto(telaio="WVWZZZ1KZAW000001")], BASE, "x", riservati=True)
                                      .lstrip("﻿")), delimiter=";"))
    r = dict(zip(ris[0], ris[1]))
    assert r["targa"] == "FZ123AB" and r["telaio"] == "WVWZZZ1KZAW000001"
    cattiva = U.esporta_csv([auto(versione="=HYPERLINK(\"http://x\")", descrizione="riga 1\nriga; 2")], BASE, "x")
    r = dict(zip(*list(csv.reader(io.StringIO(cattiva.lstrip("﻿")), delimiter=";"))[:2]))
    assert r["versione"].startswith("'=") and r["descrizione"] == "riga 1\nriga; 2"


def test_xml_generico():
    testo = U.esporta_xml([auto(), auto(id=8, stato="venduta", foto=[])], SALONE, BASE, generato="2026-11-26T10:00:00Z")
    radice = ET.fromstring(testo.split("\n", 1)[1])
    assert radice.tag == "stock" and radice.get("salone") == "Auto Rossi & Figli" and radice.get("versione") == "1"
    a, b = radice.findall("auto")
    assert a.get("id") == "7" and a.get("stato") == "in_vendita" and b.get("stato") == "venduta"
    assert a.findtext("marca") == "Volkswagen" and a.findtext("km") == "80000" and a.findtext("prezzo") == "14000"
    assert [d.text for d in a.find("dotazioni")] == ["Clima automatico", "Sensori & camera <post>"]
    assert [(u.get("posizione"), u.text) for u in a.find("foto")] == [("1", f"{BASE}/salone-foto/1.jpg?s=aa"),
                                                                      ("2", f"{BASE}/salone-foto/2.jpg?s=bb")]
    assert a.findtext("link") == f"{BASE}/salone/auto-rossi/auto/7"
    assert a.find("targa") is None and "FZ123AB" not in testo
    assert ET.fromstring(U.esporta_xml([auto()], SALONE, BASE, riservati=True).split("\n", 1)[1]).find("auto").findtext("targa") == "FZ123AB"
    assert "\x0b" not in U.esporta_xml([auto(descrizione="a\x0bb")], SALONE, BASE)


# ------------------------------------------------------------------ 5. feed Google
def _voci(xml: str) -> list:
    radice = ET.fromstring(xml.split("\n", 1)[1])
    assert radice.tag == "rss" and radice.get("version") == "2.0"
    return radice.find("channel").findall("item")


def test_feed_google_campi_dei_vehicle_ads():
    xml = U.feed_google(SALONE, [auto(telaio="wvwzzz1kzaw000001", testo_annuncio="Golf tenuta bene.")], BASE)
    assert 'xmlns:g="http://base.google.com/ns/1.0"' in xml
    (it,) = _voci(xml)

    def g(nome):
        return it.findtext(GNS + nome)
    assert g("id") == "7" and g("title") == "Volkswagen Golf 1.6 TDI Business 2019"
    assert g("description") == "Golf tenuta bene."
    assert g("link") == f"{BASE}/salone/auto-rossi/auto/7"
    assert g("link_template") == f"{BASE}/salone/auto-rossi/auto/7?negozio={{store_code}}"
    assert g("store_code") == "ROSSI-1"
    assert g("image_link") == f"{BASE}/salone-foto/1.jpg?s=aa"
    assert [e.text for e in it.findall(GNS + "additional_image_link")] == [f"{BASE}/salone-foto/2.jpg?s=bb"]
    assert g("price") == "14000.00 EUR" and g("condition") == "used"
    assert g("brand") == "Volkswagen" and g("model") == "Golf" and g("trim") == "1.6 TDI Business"
    assert g("year") == "2019" and g("mileage") == "80000 KM" and g("color") == "Grigio"
    assert g("VIN") == "WVWZZZ1KZAW000001" and g("engine") == "diesel" and g("google_product_category") == "916"
    vf = it.find(GNS + "vehicle_fulfillment")
    assert vf.findtext(GNS + "option") == "in_store" and vf.findtext(GNS + "store_code") == "ROSSI-1"
    assert g("vehicle_option") == "Clima automatico, Sensori & camera <post>"
    assert "FZ123AB" not in xml and "039 123456" not in xml         # mai targa né telefono nel feed


def test_feed_google_solo_auto_in_vendita_complete():
    tutte = [auto(id=1), auto(id=2, stato="venduta"), auto(id=3, stato="bozza"), auto(id=4, prezzo=None),
             auto(id=5, foto=[]), auto(id=6, km=None), auto(id=9, km=0, telaio="CORTO", colore=None)]
    voci = _voci(U.feed_google(SALONE, tutte, BASE))
    assert [v.findtext(GNS + "id") for v in voci] == ["1", "9"]
    ultima = voci[1]
    assert ultima.findtext(GNS + "mileage") == "0 KM" and ultima.find(GNS + "VIN") is None
    assert ultima.find(GNS + "color") is None
    assert U.mancanti_google(auto(colore=None, foto=[]), {**SALONE, "codice_negozio": ""}) == ["colore", "foto",
                                                                                                "codice negozio Google"]
    assert U.mancanti_google(auto(), SALONE) == []


def test_feed_google_senza_codice_negozio_e_troppe_foto():
    molte = [f"/salone-foto/{i}.jpg?s=x" for i in range(1, 16)]
    (it,) = _voci(U.feed_google({**SALONE, "codice_negozio": None}, [auto(foto=molte, carburante="gpl")], BASE))
    assert it.find(GNS + "link_template") is None and it.find(GNS + "store_code") is None
    assert len(it.findall(GNS + "additional_image_link")) == U.FOTO_EXTRA_GOOGLE == 10
    assert it.findtext(GNS + "engine") == "lpg"
    assert it.find(GNS + "vehicle_fulfillment").findtext(GNS + "option") == "in_store"


# ------------------------------------------------------------------ 6. mini-sito
def test_mini_sito_noindex_di_default_e_senza_targa():
    pagina = U.pagina_salone(SALONE, [auto(), auto(id=8, stato="venduta"), auto(id=9, stato="bozza")], BASE)
    assert '<meta name="robots" content="noindex,nofollow">' in pagina
    assert "Auto Rossi &amp; Figli" in pagina and "1 auto in vendita" in pagina
    assert 'href="/salone/auto-rossi/auto/7"' in pagina and "/auto/8" not in pagina and "/auto/9" not in pagina
    assert "FZ123AB" not in pagina and "<script" not in pagina
    scelta = U.pagina_salone({**SALONE, "indicizzabile": True}, [auto()], BASE)
    assert '<meta name="robots" content="index,follow">' in scelta and "noindex" not in scelta


def test_scheda_pubblica_dell_auto():
    pagina = U.pagina_auto(SALONE, auto(descrizione='<img src=x onerror="alert(1)">'), BASE)
    assert "Rif. 7" in pagina and "14.000 €" in pagina and "80.000 km" in pagina and "116 CV" in pagina
    assert "noindex,nofollow" in pagina and f'<link rel="canonical" href="{BASE}/salone/auto-rossi/auto/7">' in pagina
    assert "<img src=x" not in pagina and "&lt;img src=x" in pagina
    assert "Sensori &amp; camera &lt;post&gt;" in pagina and "FZ123AB" not in pagina
    assert 'href="tel:039123456"' in pagina


# ------------------------------------------------------------------ 4. testi
def test_testo_modello_e_dati_per_l_ai_senza_targa():
    t = U.testo_modello(auto())
    assert t["scritto_da"] == "modello" and t["titolo"] == "Volkswagen Golf 1.6 TDI Business 2019"
    assert "80.000 km" in t["descrizione"] and "Clima automatico" in t["descrizione"] and "FZ123AB" not in t["descrizione"]
    d = U.dati_per_ai(auto(telaio="WVWZZZ1KZAW000001"))
    assert "targa" not in d and "telaio" not in d and "prezzo" not in d
    assert "FZ123AB" not in json.dumps(d) and "WVWZZZ1KZAW000001" not in json.dumps(d)


def test_annuncio_dall_ai_e_ripiego_sul_modello():
    class R:
        data = {"titolo": "Golf 1.6 TDI Business, unico proprietario", "descrizione": "Riga 1\nRiga 2"}
    chiamate = []

    def chiedi(task, modello, sistema, contenuto, max_tokens=0):
        chiamate.append((task, modello, contenuto[0]["text"]))
        return R()
    from dealfinder.ai import client as ai
    t = G.scrivi_annuncio(auto(), chiedi=chiedi, disponibile=lambda: True)
    assert t == {"titolo": R.data["titolo"], "descrizione": "Riga 1\nRiga 2", "scritto_da": "ai"}
    assert chiamate[0][0] == "gestionale_annuncio" and chiamate[0][1] == ai.MODEL_FAST and "FZ123AB" not in chiamate[0][2]

    def rotto(*a, **k):
        raise RuntimeError("credito finito")
    assert G.scrivi_annuncio(auto(), chiedi=rotto, disponibile=lambda: True)["scritto_da"] == "modello"
    assert G.scrivi_annuncio(auto(), chiedi=chiedi, disponibile=lambda: False)["scritto_da"] == "modello"
    assert len(chiamate) == 1


# ------------------------------------------------------------------ 1. importazione
def test_link_del_salone_solo_autoscout_e_subito():
    assert GI.riconosci("https://www.autoscout24.it/concessionari/auto-rossi-srl/chi-siamo?x=1") == \
        ("autoscout24", "https://www.autoscout24.it/concessionari/auto-rossi-srl")
    assert GI.riconosci("autoscout24.it/concessionari/auto-rossi")[0] == "autoscout24"
    assert GI.riconosci("https://impresapiu.subito.it/shops/1234-auto-rossi") == \
        ("subito", "https://impresapiu.subito.it/shops/1234-auto-rossi")
    for cattivo in ("http://169.254.169.254/latest", "https://evil.example/concessionari/auto-rossi",
                    "https://www.autoscout24.it/lst?custtype=D", "https://www.autoscout24.it:8443/concessionari/abc",
                    "https://utente:pw@www.autoscout24.it/concessionari/abc", "file:///etc/passwd", "",
                    "https://www.autoscout24.it/concessionari/regioni/lombardia",
                    "https://www.autoscout24.it.evil.example/concessionari/abc"):
        try:
            GI.riconosci(cattivo)
        except GI.LinkNonValido:
            continue
        raise AssertionError(cattivo)


def test_foto_importate_solo_dai_due_portali():
    assert GI.foto_ammessa("https://prod.pictures.autoscout24.net/listing-images/a.jpg/720x540.webp")
    assert GI.foto_ammessa("https://images.sbito.it/api/v1/sbt-ads-images-pro/images/ab/abc?rule=gallery")
    for no in ("http://prod.pictures.autoscout24.net/a.jpg", "https://evil.example/autoscout24.net/a.jpg",
               "https://autoscout24.net.evil.example/a.jpg", "https://127.0.0.1/a.jpg", "", None,
               "https://u:p@images.sbito.it/a.jpg", "https://images.sbito.it:8080/a.jpg"):
        assert not GI.foto_ammessa(no), no


def test_lettura_autoscout_con_il_lettore_esistente():
    chieste = []

    def leggi(slug):
        chieste.append(slug)
        return [{"id": "abc-1", "marca": "Fiat", "modello": "Panda", "versione": "1.2 Easy", "prezzo": 7900,
                 "anno": 2017, "km": 91000, "carburante": "Benzina", "cambio": "Manuale", "kw": 51,
                 "foto": ["https://prod.pictures.autoscout24.net/a/1280x960.webp", "http://insicura/x.jpg"],
                 "link": "https://www.autoscout24.it/annunci/fiat-panda-abc-1"},
                {"id": "abc-2", "marca": "", "modello": "senza marca"},
                {"id": "abc-3", "marca": "Kia", "modello": "Niro", "carburante": "Elettrica/Benzina",
                 "cambio": "Automatico (DCT)", "km": 99_999_999, "anno": 1700, "prezzo": 21000, "foto": []}]
    schede = GI.leggi_autoscout("https://www.autoscout24.it/concessionari/auto-rossi", leggi=leggi)
    assert chieste == ["auto-rossi"] and [s["origine_id"] for s in schede] == ["abc-1", "abc-3"]
    a, b = schede
    assert (a["marca"], a["anno"], a["km"], a["carburante"], a["cambio"], a["potenza_kw"], a["prezzo"]) == \
        ("Fiat", 2017, 91000, "benzina", "manuale", 51, 7900)
    assert a["foto"] == ["https://prod.pictures.autoscout24.net/a/1280x960.webp"] and a["origine"] == "autoscout24"
    assert (b["carburante"], b["cambio"], b["km"], b["anno"]) == ("ibrida", "automatico", None, None)


def test_lettura_subito_senza_servizi_che_aggirano_i_blocchi():
    annuncio = {"urn": "id:ad:1", "subject": "Fiat Panda", "body": "Bella.", "urls": {"default": "https://www.subito.it/auto/panda-1.htm"},
                "advertiser": {"company": True},
                "features": [{"type": "pack", "uri": "/car", "values": [{"label": "Marca", "value": "FIAT"},
                                                                         {"label": "Modello", "value": "Panda"}]},
                             {"label": "Prezzo", "uri": "/price", "values": [{"key": "7500", "value": "7500 €"}]},
                             {"label": "Km", "uri": "/mileage", "values": [{"value": "80000"}]},
                             {"label": "Immatricolazione", "uri": "/year", "values": [{"value": "2018"}]},
                             {"label": "Carburante", "uri": "/fuel", "values": [{"value": "Benzina"}]}],
                "images": [{"cdnBaseUrl": "https://images.sbito.it/api/v1/sbt-ads-images-pro/images/ab/abc"}]}

    class Risposta:
        def __init__(self, items, status=200):
            self.status_code = status
            self.text = ('<script id="__NEXT_DATA__" type="application/json">'
                         + json.dumps({"props": {"pageProps": {"shop": {"ads": items}}}}) + "</script>")

    class Lettore:
        unlocker_zone = unlocker_key = "x"

        def __init__(self):
            self.viste = []

        def _get(self, url):
            self.viste.append(url)
            return Risposta([annuncio] if len(self.viste) == 1 else [annuncio])
    lettore = Lettore()
    schede = GI.leggi_subito("https://impresapiu.subito.it/shops/1-rossi", collector=lettore)
    assert len(schede) == 1 and len(lettore.viste) == 2          # la seconda pagina non ha auto nuove: ci si ferma
    s = schede[0]
    assert (s["marca"], s["modello"], s["origine"], s["origine_id"]) == ("Fiat", "Panda", "subito", "id:ad:1")
    assert s["foto"] and all(GI.foto_ammessa(f) for f in s["foto"])
    # il lettore vero viene creato senza Web Unlocker (sola lettura diretta delle pagine pubbliche)
    from dealfinder.collectors import subito as S
    creati = []

    class Finto(Lettore):
        def __init__(self, *a, **k):
            super().__init__()
            creati.append(self)
    vero, S.SubitoCollector = S.SubitoCollector, Finto
    try:
        GI.leggi_subito("https://impresapiu.subito.it/shops/1-rossi")
    finally:
        S.SubitoCollector = vero
    assert creati and creati[0].unlocker_zone is None and creati[0].unlocker_key is None


# ------------------------------------------------------------------ API su Postgres vero
_PG: dict = {}
CHI = {"id": 1, "role": "commerciante"}
PNG = None


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("gestionale_prova")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT)")
            db.execute("INSERT INTO dealers (name, email) VALUES ('Rossi', 'rossi@example.it'), ('Bianchi', 'b@example.it')")
            pg_vero.migra(db, "066_gestionale.sql", "120_stock_as24.sql")
            pg_vero.migra(db, "066_gestionale.sql", "120_stock_as24.sql")              # idempotente: due volte senza errori
            pg_vero.migra(db, "067_gestionale_canali.sql", "120_stock_as24.sql")       # 28/11: canali (gestionale_canali.py)
            pg_vero.migra(db, "070_gestionale_comprata.sql", "120_stock_as24.sql")     # 29/11: "L'ho comprata", doppio controllo
            pg_vero.migra(db, "068_gestionale_inserimento.sql", "070_gestionale_comprata.sql", "071_gestionale_annunci_rata.sql", "072_gestionale_pratica.sql", "073_foto_risparmio.sql", "120_stock_as24.sql")   # 29/11 unione: tutte le migrazioni del gestionale (idempotenti)
        _PG["db"] = db
    return _PG["db"]


class _Ambiente:
    """Client del gestionale sul database di prova, come il commerciante `chi`; alla fine rimette tutto com'era."""
    def __init__(self, chi=1, accesso=True):
        self.chi, self.accesso = chi, accesso

    def __enter__(self):
        db = _db()
        self.prima = (A.connect, A.current_user, G._in_sottofondo, G._base_gruppo, G.scrivi_annuncio, GI.leggi)
        A.connect = lambda: db
        if self.accesso:
            A.current_user = lambda r, admin=False: {"id": self.chi, "role": "commerciante"}
        app = Starlette(routes=list(G.ROTTE), exception_handlers={A.HTTPError: A.http_error})
        return TestClient(app), db

    def __exit__(self, *a):
        A.connect, A.current_user, G._in_sottofondo, G._base_gruppo, G.scrivi_annuncio, GI.leggi = self.prima
        return False


def _pulisci_db(db):
    db.execute("DELETE FROM gestionale_auto")
    db.execute("DELETE FROM gestionale_saloni")
    db.execute("DELETE FROM gestionale_import")
    db.execute("DELETE FROM gestionale_uso")


def _png() -> str:
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", (1600, 1200), (180, 40, 40)).save(out, "PNG")
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()


NUOVA = {"marca": "Volkswagen", "modello": "Golf", "versione": "1.6 TDI", "anno": "2019", "km": "80.000",
         "carburante": "diesel", "cambio": "manuale", "potenza_kw": 85, "prezzo": "14.000 €", "colore": "Grigio",
         "targa": "fz 123 ab", "dotazioni": ["Clima", "Cruise"], "descrizione": "Unico proprietario."}


def test_api_senza_accesso_401():
    if _db() is None:
        return
    with _Ambiente(accesso=False) as (c, db):
        assert c.get("/api/gestionale").status_code == 401
        assert c.post("/api/gestionale/auto", json=NUOVA).status_code == 401
        assert c.get("/api/gestionale/esporta.csv").status_code == 401
        assert c.post("/api/gestionale/import", json={"link": "https://www.autoscout24.it/concessionari/x-y"}).status_code == 401


def test_api_stock_aggiungi_modifica_venduta_elimina():
    if _db() is None:
        return
    with _Ambiente() as (c, db):
        _pulisci_db(db)
        r = c.post("/api/gestionale/auto", json=NUOVA)
        assert r.status_code == 201, r.text
        a = r.json()["auto"]
        assert (a["marca"], a["anno"], a["km"], a["prezzo"], a["targa"], a["stato"]) == \
            ("Volkswagen", 2019, 80000, 14000, "FZ123AB", "in_vendita")
        assert a["dotazioni"] == ["Clima", "Cruise"] and a["giorni"] == 0 and a["avviso"] is None
        assert "foto" in a["google_manca"] and "codice negozio Google" in a["google_manca"]
        aid = a["id"]
        r = c.put(f"/api/gestionale/auto/{aid}", json={"prezzo": 13500, "in_stock_dal": "2026-01-10"})
        assert r.status_code == 200 and r.json()["auto"]["prezzo"] == 13500 and r.json()["auto"]["versione"] == "1.6 TDI"
        assert r.json()["auto"]["avviso"]["livello"] == 60 and r.json()["auto"]["giorni"] >= 60
        stato = c.get("/api/gestionale").json()
        assert stato["salone"] is None and len(stato["auto"]) == 1
        assert stato["conteggi"] == {"in_vendita": 1, "bozze": 0, "vendute": 0, "ferme": 1, "nel_feed": 0}
        assert stato["limiti"]["ferma_giorni"] == [30, 60]
        assert c.post(f"/api/gestionale/auto/{aid}/venduta").status_code == 200
        v = c.get("/api/gestionale").json()["auto"][0]
        assert v["stato"] == "venduta" and v["venduta_il"] and v["avviso"] is None
        assert c.put(f"/api/gestionale/auto/{aid}", json={"stato": "in_vendita"}).json()["auto"]["venduta_il"] is None
        assert c.delete(f"/api/gestionale/auto/{aid}").status_code == 200
        assert c.delete(f"/api/gestionale/auto/{aid}").status_code == 404
        assert c.get("/api/gestionale").json()["auto"] == []


def test_api_dati_non_validi():
    if _db() is None:
        return
    with _Ambiente() as (c, db):
        _pulisci_db(db)
        for cattiva, parola in (({**NUOVA, "marca": ""}, "marca"), ({**NUOVA, "targa": "ABC"}, "Targa"),
                                ({**NUOVA, "anno": 1800}, "Anno"), ({**NUOVA, "km": "tanti"}, "Km"),
                                ({**NUOVA, "carburante": "vapore"}, "Alimentazione"),
                                ({**NUOVA, "telaio": "CORTO"}, "telaio"), ({**NUOVA, "prezzo": 5}, "Prezzo")):
            r = c.post("/api/gestionale/auto", json=cattiva)
            assert r.status_code == 400 and parola in r.json()["error"], (cattiva, r.text)
        assert c.get("/api/gestionale").json()["auto"] == []
        assert c.post("/api/gestionale/auto", json={"marca": "Fiat", "modello": "Panda"}).status_code == 201


def test_api_ogni_commerciante_vede_solo_le_sue_auto():
    if _db() is None:
        return
    with _Ambiente(chi=1) as (c, db):
        _pulisci_db(db)
        aid = c.post("/api/gestionale/auto", json=NUOVA).json()["auto"]["id"]
        fid = c.post(f"/api/gestionale/auto/{aid}/foto", json={"foto": _png()}).json()["id"]
    with _Ambiente(chi=2) as (c, db):
        assert c.get("/api/gestionale").json()["auto"] == []
        assert c.put(f"/api/gestionale/auto/{aid}", json={"prezzo": 1000}).status_code == 404
        assert c.delete(f"/api/gestionale/auto/{aid}").status_code == 404
        assert c.post(f"/api/gestionale/auto/{aid}/venduta").status_code == 404
        assert c.post(f"/api/gestionale/auto/{aid}/proponi").status_code == 404
        assert c.post(f"/api/gestionale/auto/{aid}/annuncio").status_code == 404
        assert c.post(f"/api/gestionale/auto/{aid}/foto", json={"foto": _png()}).status_code == 404
        assert c.get(f"/api/gestionale/auto/{aid}/foto.zip").status_code == 404
        assert c.delete(f"/api/gestionale/foto/{fid}").status_code == 404
        assert "Volkswagen" not in c.get("/api/gestionale/esporta.csv").text
    with _Ambiente(chi=1) as (c, db):
        a = c.get("/api/gestionale").json()["auto"][0]
        assert a["prezzo"] == 14000 and len(a["foto"]) == 1


def test_api_foto_caricate_ordinate_pubbliche_e_zip():
    if _db() is None:
        return
    with _Ambiente() as (c, db):
        _pulisci_db(db)
        aid = c.post("/api/gestionale/auto", json=NUOVA).json()["auto"]["id"]
        assert c.post(f"/api/gestionale/auto/{aid}/foto", json={"foto": "data:text/html;base64,PGI+"}).status_code == 400
        assert c.post(f"/api/gestionale/auto/{aid}/foto",
                      json={"foto": "data:image/png;base64," + base64.b64encode(b"non una foto").decode()}).status_code == 400
        f1 = c.post(f"/api/gestionale/auto/{aid}/foto", json={"foto": _png()}).json()
        f2 = c.post(f"/api/gestionale/auto/{aid}/foto", json={"foto": _png()}).json()
        assert [f["id"] for f in f2["foto"]] == [f1["id"], f2["id"]]
        url = f2["foto"][0]["url"]
        assert url.startswith(f"/salone-foto/{f1['id']}.jpg?s=") and not url.startswith("/api/")
        r = c.get(url)
        assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg" and r.content[:2] == b"\xff\xd8"
        from PIL import Image
        assert max(Image.open(io.BytesIO(r.content)).size) == G.FOTO_LATO          # ridotta dal server
        assert c.get(f"/salone-foto/{f1['id']}.jpg?s=0000000000000000").status_code == 404
        assert c.get(f"/salone-foto/{f1['id']}.jpg").status_code == 404
        girate = c.put(f"/api/gestionale/auto/{aid}/foto", json={"ordine": [f2["id"], f1["id"]]}).json()["foto"]
        assert [f["id"] for f in girate] == [f2["id"], f1["id"]]
        z = c.get(f"/api/gestionale/auto/{aid}/foto.zip")
        assert z.status_code == 200 and z.headers["content-type"] == "application/zip"
        with zipfile.ZipFile(io.BytesIO(z.content)) as zf:
            assert zf.namelist() == ["01.jpg", "02.jpg"] and zf.read("01.jpg")[:2] == b"\xff\xd8"
        assert [f["id"] for f in c.delete(f"/api/gestionale/foto/{f2['id']}").json()["foto"]] == [f1["id"]]
        vecchio, G.MAX_FOTO = G.MAX_FOTO, 1
        try:
            assert c.post(f"/api/gestionale/auto/{aid}/foto", json={"foto": _png()}).status_code == 400
        finally:
            G.MAX_FOTO = vecchio


def test_api_prezzo_giusto_salvato_con_i_confronti():
    if _db() is None:
        return
    with _Ambiente() as (c, db):
        _pulisci_db(db)
        chiesti = []

        def base_finta(conn, make, model, fuel, zona):
            chiesti.append((make, model, fuel, zona))
            return base([12000, 12400, 12500, 12500, 12600, 13000])
        G._base_gruppo = base_finta
        a1 = c.post("/api/gestionale/auto", json=NUOVA).json()["auto"]
        c.post("/api/gestionale/auto", json={**NUOVA, "prezzo": 12500, "targa": ""})
        c.post("/api/gestionale/auto", json={"marca": "Fiat", "modello": "Panda"})          # dati incompleti
        assert a1["mercato"] is None and a1["mercato_vecchio"] is True
        r = c.post("/api/gestionale/prezzi", json={}).json()
        assert r == {"calcolate": 3, "restano": 0} and chiesti == [("volkswagen", "golf", "diesel", "milano")]
        auto_ = {a["prezzo"]: a for a in c.get("/api/gestionale").json()["auto"]}
        m = auto_[14000]["mercato"]
        assert (m["consiglio"], m["mercato"], m["confronti"], m["differenza"]) == ("alto", 12500, 6, 1500)
        assert auto_[12500]["mercato"]["consiglio"] == "in_linea" and auto_[14000]["mercato_vecchio"] is False
        assert auto_[None]["mercato"]["consiglio"] == "dati_insufficienti"
        assert c.post("/api/gestionale/prezzi", json={}).json() == {"calcolate": 0, "restano": 0} and len(chiesti) == 1
        # cambia il prezzo: il consiglio salvato non vale più e si rifà
        dopo = c.put(f"/api/gestionale/auto/{a1['id']}", json={"prezzo": 12400}).json()["auto"]
        assert dopo["mercato"] is None and dopo["mercato_vecchio"] is True
        assert c.post("/api/gestionale/prezzi", json={}).json()["calcolate"] == 1
        assert {a["id"]: a for a in c.get("/api/gestionale").json()["auto"]}[a1["id"]]["mercato"]["consiglio"] == "in_linea"
        # un cambio che non tocca il prezzo di mercato non lo azzera
        assert c.put(f"/api/gestionale/auto/{a1['id']}", json={"colore": "Nero"}).json()["auto"]["mercato"] is not None


def test_api_proponi_alla_rete_salva_la_richiesta():
    if _db() is None:
        return
    with _Ambiente() as (c, db):
        _pulisci_db(db)
        aid = c.post("/api/gestionale/auto", json={**NUOVA, "in_stock_dal": "2026-08-01"}).json()["auto"]["id"]
        r = c.post(f"/api/gestionale/auto/{aid}/proponi")
        assert r.status_code == 200 and r.json()["proposta"]
        assert c.post(f"/api/gestionale/auto/{aid}/proponi").status_code == 200           # una sola richiesta aperta
        righe = db.execute("SELECT dealer_id, giorni, prezzo, stato FROM gestionale_proposte WHERE auto_id=%s", (aid,)).fetchall()
        assert len(righe) == 1 and righe[0]["dealer_id"] == 1 and righe[0]["prezzo"] == 14000 and righe[0]["stato"] == "nuova"
        assert righe[0]["giorni"] >= 60
        assert c.get("/api/gestionale").json()["auto"][0]["proposta"]
        c.post(f"/api/gestionale/auto/{aid}/venduta")
        assert db.execute("SELECT stato FROM gestionale_proposte WHERE auto_id=%s", (aid,)).fetchone()["stato"] == "ritirata"
        assert c.post(f"/api/gestionale/auto/{aid}/proponi").status_code == 400            # venduta: non si propone


def test_api_annuncio_scritto_salvato_e_tetto_giornaliero():
    if _db() is None:
        return
    with _Ambiente() as (c, db):
        _pulisci_db(db)
        aid = c.post("/api/gestionale/auto", json=NUOVA).json()["auto"]["id"]
        G.scrivi_annuncio = lambda a: {"titolo": "Golf 1.6 TDI curata", "descrizione": "Testo dell'AI.", "scritto_da": "ai"}
        r = c.post(f"/api/gestionale/auto/{aid}/annuncio").json()
        assert r == {"titolo": "Golf 1.6 TDI curata", "descrizione": "Testo dell'AI.", "scritto_da": "ai"}
        a = c.get("/api/gestionale").json()["auto"][0]
        assert (a["titolo_annuncio"], a["testo_annuncio"], a["testo_da"], a["titolo"]) == \
            ("Golf 1.6 TDI curata", "Testo dell'AI.", "ai", "Golf 1.6 TDI curata")
        a = c.put(f"/api/gestionale/auto/{aid}", json={"testo_annuncio": "Corretto a mano."}).json()["auto"]
        assert a["testo_annuncio"] == "Corretto a mano." and a["testo_da"] == "mano"
        vecchio, G.ANNUNCI_AI_GIORNO = G.ANNUNCI_AI_GIORNO, 1
        try:
            assert c.post(f"/api/gestionale/auto/{aid}/annuncio").json()["scritto_da"] == "modello"   # tetto raggiunto
        finally:
            G.ANNUNCI_AI_GIORNO = vecchio
        assert db.execute("SELECT count(*) AS n FROM gestionale_uso WHERE dealer_id=1").fetchone()["n"] == 1


def test_api_salone_esportazioni_feed_e_mini_sito():
    if _db() is None:
        return
    with _Ambiente() as (c, db):
        _pulisci_db(db)
        # 29/11: feed Google 2026, senza telaio (VIN) l'auto resta fuori (gestionale_annunci)
        aid = c.post("/api/gestionale/auto", json={**NUOVA, "telaio": "WVWZZZ1KZAW000001"}).json()["auto"]["id"]
        venduta = c.post("/api/gestionale/auto", json={**NUOVA, "modello": "Polo", "targa": ""}).json()["auto"]["id"]
        c.post(f"/api/gestionale/auto/{venduta}/venduta")
        c.post(f"/api/gestionale/auto/{aid}/foto", json={"foto": _png()})
        assert c.get("/feed/google/auto-rossi.xml").status_code == 404 and c.get("/salone/auto-rossi").status_code == 404
        assert c.put("/api/gestionale/salone", json={"nome": ""}).status_code == 400
        assert c.put("/api/gestionale/salone", json={"nome": "Auto Rossi", "telefono": "chiamami"}).status_code == 400
        r = c.put("/api/gestionale/salone", json={"nome": "Auto Rossi", "comune": "Monza", "provincia": "mb",
                                                  "telefono": "039 123456", "codice_negozio": "ROSSI-1"})
        assert r.status_code == 200, r.text
        s = r.json()["salone"]
        assert s["slug"] == "auto-rossi" and s["provincia"] == "MB" and s["indicizzabile"] is False and s["sito_attivo"] is True
        assert s["link_feed"].endswith("/feed/google/auto-rossi.xml") and s["link_sito"].endswith("/salone/auto-rossi")
        # file dello stock
        r = c.get("/api/gestionale/esporta.csv")
        assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
        righe = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig")), delimiter=";"))
        assert len(righe) == 2 and "FZ123AB" not in r.text and dict(zip(righe[0], righe[1]))["modello"] == "Golf"
        assert "/salone-foto/" in dict(zip(righe[0], righe[1]))["foto"]
        tutte = list(csv.reader(io.StringIO(c.get("/api/gestionale/esporta.csv?vendute=1&riservati=1").content.decode("utf-8-sig")),
                                delimiter=";"))
        assert len(tutte) == 3 and "FZ123AB" in tutte[1]
        x = ET.fromstring(c.get("/api/gestionale/esporta.xml").content)
        assert [a.findtext("modello") for a in x.findall("auto")] == ["Golf"] and x.get("salone") == "Auto Rossi"
        assert c.get("/api/gestionale/esporta.pdf").status_code == 404
        # feed pubblico
        r = c.get("/feed/google/auto-rossi.xml")
        assert r.status_code == 200 and r.headers["content-type"].startswith("application/xml")
        (it,) = _voci(r.text)
        assert it.findtext(GNS + "id") == str(aid) and it.findtext(GNS + "price") == "14000.00 EUR"
        assert it.findtext(GNS + "store_code") == "ROSSI-1" and "/salone-foto/" in it.findtext(GNS + "image_link")
        assert it.findtext(GNS + "link").endswith(f"/salone/auto-rossi/auto/{aid}")
        assert "FZ123AB" not in r.text and "039 123456" not in r.text and "example.it" not in r.text
        assert c.get("/api/gestionale").json()["conteggi"]["nel_feed"] == 1
        # mini-sito: noindex di default
        r = c.get("/salone/auto-rossi")
        assert r.status_code == 200 and r.headers["x-robots-tag"] == "noindex, nofollow"
        assert "noindex,nofollow" in r.text and "Golf" in r.text and "Polo" not in r.text and "FZ123AB" not in r.text
        r = c.get(f"/salone/auto-rossi/auto/{aid}")
        assert r.status_code == 200 and f"Rif. {aid}" in r.text and "FZ123AB" not in r.text
        assert r.headers["x-robots-tag"] == "noindex, nofollow"
        assert c.get(f"/salone/auto-rossi/auto/{venduta}").status_code == 404
        assert c.get("/salone/altro-salone").status_code == 404 and c.get("/salone/A'--").status_code == 404
        # il commerciante sceglie di farsi trovare
        c.put("/api/gestionale/salone", json={"nome": "Auto Rossi", "slug": "auto-rossi", "provincia": "MB",
                                              "indicizzabile": True})
        r = c.get("/salone/auto-rossi")
        assert "x-robots-tag" not in r.headers and "index,follow" in r.text and "noindex" not in r.text
        # spento: né pagina né feed
        c.put("/api/gestionale/salone", json={"nome": "Auto Rossi", "slug": "auto-rossi", "sito_attivo": False})
        assert c.get("/salone/auto-rossi").status_code == 404 and c.get("/feed/google/auto-rossi.xml").status_code == 404
    with _Ambiente(chi=2) as (c, db):
        r = c.put("/api/gestionale/salone", json={"nome": "Auto Rossi"})                    # indirizzo già preso
        assert r.status_code == 409


def test_api_importa_lo_stock_una_volta_senza_doppioni():
    if _db() is None:
        return
    with _Ambiente() as (c, db):
        _pulisci_db(db)
        letti = []

        def leggi(fonte, indirizzo):
            letti.append((fonte, indirizzo))
            return [{"origine": "autoscout24", "origine_id": f"as-{i}", "origine_url": f"https://www.autoscout24.it/annunci/{i}",
                     "marca": "Fiat", "modello": "Panda", "versione": None, "anno": 2018, "km": 70000 + i,
                     "carburante": "benzina", "cambio": "manuale", "potenza_kw": 51, "prezzo": 8000 + i,
                     "descrizione": None,
                     "foto": ["https://prod.pictures.autoscout24.net/a/1.webp", "https://evil.example/x.jpg"]}
                    for i in range(3)]
        GI.leggi = leggi
        G._in_sottofondo = lambda fn, *a: fn(*a, connetti=lambda: db) if fn is G.importa else None     # 01/01: poi parte stock_as24, provato a parte
        assert c.post("/api/gestionale/import", json={"link": "https://evil.example/concessionari/x"}).status_code == 400
        assert c.post("/api/gestionale/import", json={"link": "http://localhost:5432/"}).status_code == 400
        assert letti == []
        r = c.post("/api/gestionale/import", json={"link": "www.autoscout24.it/concessionari/auto-rossi/"})
        assert r.status_code == 202 and letti == [("autoscout24", "https://www.autoscout24.it/concessionari/auto-rossi")]
        imp = c.get("/api/gestionale/import").json()["importazione"]
        assert (imp["stato"], imp["trovate"], imp["nuove"]) == ("fatto", 3, 3)
        stato = c.get("/api/gestionale").json()
        assert [a["stato"] for a in stato["auto"]] == ["bozza"] * 3 and stato["conteggi"]["bozze"] == 3
        assert all(len(a["foto"]) == 1 and a["origine"] == "autoscout24" for a in stato["auto"])   # solo la foto ammessa
        assert db.execute("SELECT count(*) AS n FROM gestionale_foto WHERE origine_url LIKE %s", ("%evil%",)).fetchone()["n"] == 0
        # le bozze non sono pubbliche finché il commerciante non le conferma
        c.put("/api/gestionale/salone", json={"nome": "Auto Rossi"})
        assert _voci(c.get("/feed/google/auto-rossi.xml").text) == [] and "Panda" not in c.get("/salone/auto-rossi").text
        # subito dopo: una pausa tra un'importazione e l'altra
        assert c.post("/api/gestionale/import", json={"link": "https://www.autoscout24.it/concessionari/auto-rossi"}).status_code == 429
        vecchia, G.IMPORT_PAUSA_MIN = G.IMPORT_PAUSA_MIN, 0
        try:
            assert c.post("/api/gestionale/import", json={"link": "https://www.autoscout24.it/concessionari/auto-rossi"}).status_code == 202
        finally:
            G.IMPORT_PAUSA_MIN = vecchia
        imp = c.get("/api/gestionale/import").json()["importazione"]
        assert (imp["trovate"], imp["nuove"]) == (3, 0) and len(c.get("/api/gestionale").json()["auto"]) == 3
        # la foto importata si copia alla prima richiesta, solo dai portali ammessi
        f = db.execute("SELECT f.id, f.auto_id, f.posizione, f.origine_url, f.contenuto, true AS da_provare "
                       "FROM gestionale_foto f ORDER BY id LIMIT 1").fetchone()
        scaricate = []
        assert G._contenuto_foto(db, f, scarica=lambda u: scaricate.append(u) or b"\xff\xd8finta") == b"\xff\xd8finta"
        assert scaricate == ["https://prod.pictures.autoscout24.net/a/1.webp"]
        assert c.get(G.url_foto(f["id"])).content == b"\xff\xd8finta"
        assert G._contenuto_foto(db, {**f, "contenuto": None, "origine_url": "https://evil.example/x.jpg"},
                                 scarica=lambda u: scaricate.append(u)) is None and len(scaricate) == 1


def test_api_importazione_non_riuscita_lo_dice():
    if _db() is None:
        return
    with _Ambiente() as (c, db):
        _pulisci_db(db)

        def rotto(fonte, indirizzo):
            raise RuntimeError("HTTP 403")
        GI.leggi = rotto
        G._in_sottofondo = lambda fn, *a: fn(*a, connetti=lambda: db)
        assert c.post("/api/gestionale/import", json={"link": "https://impresapiu.subito.it/shops/1-rossi"}).status_code == 202
        imp = c.get("/api/gestionale/import").json()["importazione"]
        assert imp["stato"] == "errore" and "riprova" in imp["messaggio"] and c.get("/api/gestionale").json()["auto"] == []
        GI.leggi = lambda fonte, indirizzo: []
        assert c.post("/api/gestionale/import", json={"link": "https://impresapiu.subito.it/shops/1-rossi"}).status_code == 202
        assert "non abbiamo trovato auto" in c.get("/api/gestionale/import").json()["importazione"]["messaggio"]


def test_rotte_del_gestionale_nel_sito_e_pagina():
    percorsi = [getattr(r, "path", "") for r in A.routes]
    for p in ("/gestionale", "/api/gestionale", "/feed/google/{slug}.xml", "/salone/{slug}", "/salone-foto/{id:int}.jpg"):
        assert p in percorsi, p
    c = TestClient(Starlette(routes=list(G.ROTTE)))
    r = c.get("/gestionale")
    assert r.status_code == 200 and "gestionale.js?v=" in r.text and "__V__" not in r.text
    assert r.headers["x-robots-tag"] == "noindex, nofollow" and "<script>" not in r.text      # CSP: niente script in pagina


def test_nessun_accesso_ai_portali_con_le_credenziali_dei_commercianti():
    """Paletto del progetto: nel gestionale non esiste codice che pubblica sui portali o che chiede le loro password."""
    import inspect
    import re
    for modulo in (G, GI, U):
        codice = inspect.getsource(modulo)
        senza_commenti = re.sub(r'"""[\s\S]*?"""', "", codice)
        for vietato in ("selenium", "playwright", "pyppeteer", "webdriver", ".post(", "BRIGHTDATA", "SCRAPER_PROXY"):
            assert vietato not in senza_commenti, (modulo.__name__, vietato)
        if modulo is not GI:           # lì "password" compare solo per RIFIUTARE i link con credenziali dentro
            assert "password" not in senza_commenti and "login" not in senza_commenti, modulo.__name__
    tabella = open(__file__.replace("tests/test_gestionale.py", "db/migrations/066_gestionale.sql")).read().lower()
    assert "password" not in tabella and "credenzial" not in tabella
