"""Pubblicità (feed Google vehicle ads 2026 e catalogo Meta) e simulatore di rata / prenotazione (29/11, decisioni del
cliente 00:27, punti 7 e 9). Le parti senza database girano sempre; le API girano su un Postgres vero temporaneo
(tests/pg_vero): se Postgres non c'è quei test non fanno nulla, come gli altri."""
import csv
import datetime
import io
import itertools
import xml.etree.ElementTree as ET

from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder.web import app as A
from dealfinder.web import gestionale as G
from dealfinder.web import gestionale_annunci as GA
from dealfinder.web import gestionale_rata as GR
from dealfinder.web import gestionale_uscite as U

GNS = "{http://base.google.com/ns/1.0}"
BASE = "https://skovo.example"
VIN = "WVWZZZ1KZAW000001"
TARGA = "FZ123AB"
SALONE = {"dealer_id": 1, "slug": "auto-rossi", "nome": "Auto Rossi", "indirizzo": "Via Roma 1", "comune": "Monza",
          "provincia": "MB", "cap": "20900", "telefono": "039 123456", "codice_negozio": "ROSSI-1",
          "sito_attivo": True, "indicizzabile": False}
FIN = {"fin_attivo": True, "fin_nome": "Banca Esempio", "fin_tan": 7.49, "fin_spese_istruttoria": 300,
       "fin_spese_incasso": 2, "fin_imposta_bollo": 16, "fin_durate": [24, 36, 48, 60, 72, 84], "fin_anticipo_pct": 20}


def auto(**kw):
    a = {"id": 7, "stato": "in_vendita", "marca": "Volkswagen", "modello": "Golf", "versione": "1.6 TDI Business",
         "anno": 2019, "mese": 3, "km": 80000, "carburante": "diesel", "cambio": "manuale", "potenza_kw": 85,
         "prezzo": 14000, "colore": "Grigio", "descrizione": "Tagliandi in sede.", "targa": None, "telaio": VIN,
         "carrozzeria": "berlina", "dotazioni": ["Clima automatico"], "titolo_annuncio": None, "testo_annuncio": None,
         "foto": ["/salone-foto/1.jpg?s=aa", "/salone-foto/2.jpg?s=bb"]}
    a.update(kw)
    return a


def _voci(xml):
    return ET.fromstring(xml.split("\n", 1)[1]).find("channel").findall("item")


# ------------------------------------------------------------------ feed Google 2026
def test_feed_google_campi_obbligatori_per_l_usato_in_italia():
    xml = GA.feed_google(SALONE, [auto()], BASE)
    (it,) = _voci(xml)

    def g(n):
        return it.findtext(GNS + n)
    for campo in ("id", "link", "link_template", "store_code", "image_link", "price", "condition", "brand", "model",
                  "year", "date_first_registered", "mileage", "color", "VIN", "google_product_category"):
        assert g(campo), campo
    assert g("price") == "14000.00 EUR" and g("condition") == "used" and g("mileage") == "80000 KM"
    assert g("date_first_registered") == "2019-03" and g("VIN") == VIN and g("year") == "2019"
    assert g("link_template").endswith("/auto/7?negozio={store_code}") and g("store_code") == "ROSSI-1"
    assert g("body_style") == "sedan" and g("engine") == "diesel" and g("google_product_category") == "916"
    vf = it.find(GNS + "vehicle_fulfillment")
    assert vf.findtext(GNS + "option") == "in_store" and vf.findtext(GNS + "store_code") == "ROSSI-1"
    assert it.find(GNS + "installment") is None and "rata" not in xml.lower()       # mai rate nel feed
    assert GA.data_immatricolazione(auto(mese=None)) == "2019"                     # "YYYY" ammesso senza mese


def test_feed_google_esclude_e_dice_perche():
    tutte = [auto(id=1), auto(id=2, telaio=None), auto(id=3, telaio="WVWZZZ1KZAW00000O"), auto(id=4, colore=""),
             auto(id=5, foto=[]), auto(id=6, prezzo=None), auto(id=8, stato="venduta"), auto(id=9, anno=None)]
    assert [v.findtext(GNS + "id") for v in _voci(GA.feed_google(SALONE, tutte, BASE))] == ["1"]
    q = GA.qualita(SALONE, tutte)
    m = {r["id"]: r["motivi_google"] for r in q["auto"]}
    assert m[1] == [] and m[2] == ["telaio (VIN)"] and m[3] == ["telaio (VIN) mancante o non valido"]
    assert m[4] == ["colore"] and m[5] == ["foto"] and m[6] == ["prezzo"] and m[9] == ["anno"]
    assert q["google"] == 1 and q["salone_google"] == []
    # senza codice negozio del Profilo dell'attività: feed vuoto e il motivo è del salone
    senza = {**SALONE, "codice_negozio": ""}
    assert _voci(GA.feed_google(senza, tutte, BASE)) == []
    assert GA.qualita(senza, tutte)["salone_google"] == ["codice negozio Google"]
    assert GA.mancanti_google(auto(telaio=None), senza) == ["telaio (VIN)", "codice negozio Google"]
    assert not GA.nel_feed(auto(telaio=None), SALONE) and GA.nel_feed(auto(), SALONE)


# ------------------------------------------------------------------ catalogo Meta
RICHIESTI_META = ("vehicle_id", "title", "description", "url", "make", "model", "year", "price", "exterior_color",
                  "state_of_vehicle", "body_style", "latitude", "longitude")


def test_feed_meta_xml_valido():
    xml = GA.feed_meta_xml(SALONE, [auto(), auto(id=8, colore=None)], BASE)
    assert xml.startswith('<?xml version="1.0" encoding="UTF-8"?>')
    radice = ET.fromstring(xml.split("\n", 1)[1])
    assert radice.tag == "listings"
    (el,) = radice.findall("listing")
    for k in RICHIESTI_META:
        assert el.findtext(k), k
    assert el.findtext("mileage/value") == "80000" and el.findtext("mileage/unit") == "KM"
    assert [i.findtext("url") for i in el.findall("image")] == [BASE + "/salone-foto/1.jpg?s=aa", BASE + "/salone-foto/2.jpg?s=bb"]
    assert el.findtext("price") == "14000 EUR" and el.findtext("state_of_vehicle") == "Used"
    assert el.findtext("body_style") == "SEDAN" and el.findtext("fuel_type") == "DIESEL" and el.findtext("vin") == VIN
    ad = {c.get("name"): c.text for c in el.find("address").findall("component")}
    assert ad == {"addr1": "Via Roma 1", "city": "Monza", "region": "Lombardia", "postal_code": "20900", "country": "IT"}
    assert 45 < float(el.findtext("latitude")) < 46 and 9 < float(el.findtext("longitude")) < 10
    assert TARGA not in xml and "039 123456" not in xml


def test_feed_meta_csv_valido_e_salone_incompleto():
    testo = GA.feed_meta_csv(SALONE, [auto(), auto(id=9, foto=["/salone-foto/3.jpg?s=c"], descrizione="-uno, \"due\"")], BASE)
    righe = list(csv.DictReader(io.StringIO(testo)))
    assert len(righe) == 2
    for k in RICHIESTI_META + ("mileage.value", "mileage.unit", "image[0].url", "address.city", "address.region",
                               "address.country"):
        assert righe[0][k], k
    assert righe[0]["image[1].url"].endswith("/2.jpg?s=bb") and righe[1]["image[1].url"] == ""
    assert righe[1]["description"] == "'-uno, \"due\""                  # niente formule e virgolette giuste
    assert righe[0]["mileage.value"] == "80000" and righe[0]["vin"] == VIN
    # senza indirizzo del salone il catalogo resta vuoto e la pagina lo dice
    senza = {**SALONE, "indirizzo": None}
    assert list(csv.DictReader(io.StringIO(GA.feed_meta_csv(senza, [auto()], BASE)))) == []
    assert GA.qualita(senza, [auto()])["salone_meta"] == ["via e numero del salone"]
    assert GA.avvisi_meta(auto(foto=["/x.jpg"], km=100)) == ["almeno 2 foto per Marketplace", "Marketplace vuole più di 500 km"]


# ------------------------------------------------------------------ TAEG
def _taeg_indipendente(credito, rata, n, ultima=None):
    """Altro metodo: tasso MENSILE r col metodo di Newton (credito = somma rata_k/(1+r)^k), TAEG = (1+r)^12 - 1."""
    p = [rata] * (n - 1) + [rata if ultima is None else ultima]
    r = 0.01
    for _ in range(100):
        f = sum(x / (1 + r) ** k for k, x in enumerate(p, 1)) - credito
        d = sum(-k * x / (1 + r) ** (k + 1) for k, x in enumerate(p, 1))
        r -= f / d
    return round(((1 + r) ** 12 - 1) * 100, 2)


def _rata_indipendente(capitale, tan, n):
    """Piano di ammortamento: la rata costante che porta il debito a zero (bisezione)."""
    lo, hi = 0.0, capitale
    for _ in range(100):
        mid = (lo + hi) / 2
        debito = capitale
        for _ in range(n):
            debito = debito * (1 + tan / 1200) - mid
        lo, hi = (mid, hi) if debito > 0 else (lo, mid)
    return round((lo + hi) / 2, 2)


def _imp(**kw):
    return GR.impostazioni({**FIN, **kw})


def test_taeg_casi_noti():
    e = GR.esempio(13000, 1000, 60, _imp(fin_tan=0, fin_spese_istruttoria=0, fin_spese_incasso=0, fin_imposta_bollo=0))
    assert e["taeg"] == 0 and e["rata"] == 200.0 and e["dovuto"] == 12000 and e["costo"] == 0
    e = GR.esempio(13000, 1000, 60, _imp(fin_tan=6, fin_spese_istruttoria=0, fin_spese_incasso=0, fin_imposta_bollo=0))
    assert e["rata"] == 231.99 and e["taeg"] == 6.17                      # (1 + 0,06/12)^12 - 1 = 6,168%
    # con le spese il TAEG sale sopra il TAN
    e = GR.esempio(15000, 3000, 60, _imp())
    assert e["finanziato"] == 12316 and e["rata"] == round(_rata_indipendente(12316, 7.49, 60) + 2, 2)
    assert e["taeg"] == _taeg_indipendente(12000, e["rata"], 60, e["ultima"]) and e["taeg"] > 7.49
    assert abs(e["ultima"] - e["rata"]) < 0.5 and e["dovuto"] == round(e["rata"] * 59 + e["ultima"], 2)
    assert e["costo"] == round(e["dovuto"] - 12000, 2)
    # tasso zero con una rata che non torna al centesimo: l'ultima chiude il debito, TAEG e costo restano zero
    e = GR.esempio(11800, 2000, 84, _imp(fin_tan=0, fin_spese_istruttoria=0, fin_spese_incasso=0, fin_imposta_bollo=0))
    assert (e["rata"], e["ultima"], e["dovuto"], e["costo"], e["taeg"]) == (116.67, 116.39, 9800, 0, 0)
    assert "84 rate mensili da 116,67 € (ultima 116,39 €)" in e["testo"]


def test_taeg_uguale_al_calcolo_indipendente_su_molti_casi():
    for tan, ist, inc, bollo, n, credito in itertools.product((0, 3.9, 7.49, 12.5), (0, 350), (0, 3.5), (0, 16),
                                                              GR.DURATE_AMMESSE, (1500, 9800, 42000)):
        imp = _imp(fin_tan=tan, fin_spese_istruttoria=ist, fin_spese_incasso=inc, fin_imposta_bollo=bollo)
        e = GR.esempio(credito + 2000, 2000, n, imp)
        assert abs(e["rata_netta"] - _rata_indipendente(credito + ist + bollo, tan, n)) <= 0.01, (tan, ist, bollo, n, credito)
        if tan == 0 and ist == 0 and inc == 0 and bollo == 0:
            assert e["taeg"] == 0
        else:
            assert abs(e["taeg"] - _taeg_indipendente(credito, e["rata"], n, e["ultima"])) <= 0.005, (tan, ist, inc, bollo, n, credito)


# ------------------------------------------------------------------ esempio rappresentativo sempre presente
FRASI = ("Messaggio pubblicitario con finalità promozionale", "Esempio rappresentativo", "prezzo in contanti",
         "anticipo", "importo totale del credito", "rate mensili da", "TAN fisso", "TAEG", "spese di istruttoria",
         "imposta di bollo", "spese di incasso", "importo totale dovuto", "costo totale del credito",
         "salvo approvazione della finanziaria", "Banca Esempio", "prendere in prestito denaro costa denaro")


def test_esempio_rappresentativo_sempre_con_la_rata():
    sal = {**SALONE, **FIN}
    for anticipo, durata in itertools.product((None, "0", "5000", "99999", "abc"), (None, "24", "84", "90")):
        html = GR.blocco_scheda(sal, auto(), {"anticipo": anticipo, "durata": durata})
        assert "Rata <b>" in html
        for f in FRASI:
            assert f in html, (f, anticipo, durata)
        assert html.count("Rata <b>") == html.count("Esempio rappresentativo") == 1
    e = GR.esempio(14000, 2800, 60, GR.impostazioni(sal), "Auto Rossi", "Golf")
    for f in FRASI:
        assert f in e["testo"], f
    assert GR.esc(e["testo"]) in GR._risultato_html(e)
    # simulatore spento, condizioni incomplete o auto senza prezzo: nessuna rata, nessun tasso (resta la prenotazione)
    for s, a in (({**sal, "fin_attivo": False}, auto()), ({**sal, "fin_tan": None}, auto()), ({**sal, "fin_nome": ""}, auto()),
                 (sal, auto(prezzo=None)), (sal, auto(prezzo=900))):
        html = GR.blocco_scheda(s, a)
        assert "Rata <b>" not in html and "TAEG" not in html and "Prenota una visita / prova" in html
    assert GR.blocco_scheda({**sal, "fin_attivo": False, "prenota_attivo": False}, auto()) == ""
    # la scheda pubblica intera: blocco prima del riferimento, script del sito (CSP: niente script in pagina)
    pagina = GR.inserisci(U.pagina_auto(sal, auto(), BASE), GR.blocco_scheda(sal, auto()))
    assert pagina.index("Calcola la rata") < pagina.index('<p class="rif">') and "/static/scovo/salone_rata.js?v=" in pagina
    assert "<script>" not in pagina and VIN not in pagina and "Chiedi informazioni al salone sul finanziamento" in pagina


def test_contatto_solo_con_il_consenso():
    imp, oggi = GR.impostazioni({**SALONE, **FIN}), datetime.date(2026, 11, 29)
    base = {"tipo": "finanziamento", "nome": "Mario Rossi", "telefono": "333 1234567"}
    for consenso in (None, "", False, "0", "no"):
        try:
            GR.pulisci_richiesta({**base, "consenso": consenso}, imp, oggi)
            raise AssertionError("senza consenso")
        except ValueError as e:
            assert "consenso" in str(e)
    assert GR.pulisci_richiesta({**base, "consenso": True}, imp, oggi)["tipo"] == "finanziamento"
    p = {"tipo": "prova", "nome": "Mario Rossi", "telefono": "333 1234567", "consenso": "1", "giorno": "2026-12-02", "ora": "10:30"}
    assert GR.pulisci_richiesta(p, imp, oggi)["giorno"] == "2026-12-02"
    for cattiva in ({"giorno": "2026-11-28"}, {"giorno": "2027-06-01"}, {"ora": "03:00"}, {"telefono": "abc"},
                    {"nome": ""}, {"email": "non-email"}, {"tipo": "mutuo"}):
        try:
            GR.pulisci_richiesta({**p, **cattiva}, imp, oggi)
            raise AssertionError(cattiva)
        except ValueError:
            pass
    try:
        GR.pulisci_richiesta({**base, "consenso": True}, GR.impostazioni({**SALONE, "fin_attivo": False}), oggi)
        raise AssertionError("finanziamento spento")
    except ValueError:
        pass
    assert GR.link_caparra_ok("https://buy.stripe.com/abc") == "https://buy.stripe.com/abc"
    for no in ("http://buy.stripe.com/x", "javascript:alert(1)", "https://user:pw@evil.example/x", "https://x"):
        assert GR.link_caparra_ok(no) is False, no


# ------------------------------------------------------------------ API su Postgres vero
_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("annunci_rata_prova")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT)")
            db.execute("INSERT INTO dealers (name, email) VALUES ('Rossi', 'rossi@example.it'), ('Bianchi', 'b@example.it')")
            pg_vero.migra(db, "066_gestionale.sql", "067_gestionale_canali.sql", "071_gestionale_annunci_rata.sql", "120_stock_as24.sql")
            pg_vero.migra(db, "071_gestionale_annunci_rata.sql", "120_stock_as24.sql")              # idempotente
            pg_vero.migra(db, "068_gestionale_inserimento.sql", "070_gestionale_comprata.sql", "071_gestionale_annunci_rata.sql", "072_gestionale_pratica.sql", "073_foto_risparmio.sql", "120_stock_as24.sql")   # 29/11 unione: tutte le migrazioni del gestionale (idempotenti)
        _PG["db"] = db
    return _PG["db"]


class _Ambiente:
    def __init__(self, chi=1):
        self.chi = chi

    def __enter__(self):
        db = _db()
        self.prima = (A.connect, A.current_user, GR._in_sottofondo, GR.invia_email)
        self.email = []
        A.connect = lambda: db
        A.current_user = lambda r, admin=False: {"id": self.chi, "role": "commerciante"}
        GR._in_sottofondo = lambda fn, *a: fn(*a)
        GR.invia_email = lambda a, ogg, html, testo: self.email.append((a, ogg, testo)) or True
        GR._ip_richieste.clear()
        app = Starlette(routes=list(G.ROTTE), exception_handlers={A.HTTPError: A.http_error})
        return TestClient(app), db

    def __exit__(self, *a):
        A.connect, A.current_user, GR._in_sottofondo, GR.invia_email = self.prima
        GR._ip_richieste.clear()
        return False


def _png():
    import base64
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", (800, 600), (40, 90, 160)).save(out, "PNG")
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()


NUOVA = {"marca": "Volkswagen", "modello": "Golf", "versione": "1.6 TDI", "anno": 2019, "mese": 3, "km": 80000,
         "carburante": "diesel", "cambio": "manuale", "prezzo": 14000, "colore": "Grigio", "targa": TARGA,
         "telaio": VIN, "carrozzeria": "berlina"}


def _prepara(c, db):
    for t in ("gestionale_richieste", "gestionale_auto", "gestionale_saloni"):
        db.execute(f"DELETE FROM {t}")
    r = c.put("/api/gestionale/salone", json={"nome": "Auto Rossi", "indirizzo": "Via Roma 1", "comune": "Monza",
                                              "provincia": "MB", "cap": "20900", "codice_negozio": "ROSSI-1"})
    assert r.status_code == 200, r.text
    aid = c.post("/api/gestionale/auto", json=NUOVA).json()["auto"]["id"]
    assert c.post(f"/api/gestionale/auto/{aid}/foto", json={"foto": _png()}).status_code == 201
    return aid


def test_api_feed_e_pagine_pubbliche_mai_targa_ne_telaio():
    if _db() is None:
        return
    with _Ambiente() as (c, db):
        aid = _prepara(c, db)
        senza = c.post("/api/gestionale/auto", json={**NUOVA, "telaio": "", "targa": "", "modello": "Polo"}).json()["auto"]["id"]
        c.post(f"/api/gestionale/auto/{senza}/foto", json={"foto": _png()})
        r = c.get("/feed/google/auto-rossi.xml")
        assert r.status_code == 200 and VIN in r.text and TARGA not in r.text
        assert [i.findtext(GNS + "id") for i in _voci(r.text)] == [str(aid)]
        assert _voci(r.text)[0].findtext(GNS + "date_first_registered") == "2019-03"
        mx = c.get("/feed/meta/auto-rossi.xml")
        assert mx.status_code == 200 and len(ET.fromstring(mx.content).findall("listing")) == 2 and VIN in mx.text
        mc = c.get("/feed/meta/auto-rossi.csv")
        assert mc.status_code == 200 and mc.headers["content-type"].startswith("text/csv") and len(list(csv.DictReader(io.StringIO(mc.text)))) == 2
        assert TARGA not in mx.text + mc.text
        c.put("/api/gestionale/rata", json={**FIN})
        for p in ("/salone/auto-rossi", f"/salone/auto-rossi/auto/{aid}", f"/salone/auto-rossi/auto/{aid}?anticipo=1000&durata=84",
                  f"/salone/auto-rossi/auto/{aid}/rata?anticipo=2000&durata=36"):
            r = c.get(p)
            assert r.status_code == 200, p
            assert VIN not in r.text and TARGA not in r.text, p
        pagina = c.get(f"/salone/auto-rossi/auto/{aid}?anticipo=1000&durata=84").text
        assert "84 mesi</span>" in pagina and "anticipo 1.000,00 €" in pagina
        j = c.get(f"/salone/auto-rossi/auto/{aid}/rata?anticipo=2000&durata=36").json()
        assert j["durata"] == 36 and j["anticipo"] == 2000 and all(f in j["testo"] for f in FRASI) and "TAEG" in j["html"]
        assert c.get(f"/salone/auto-rossi/auto/{senza}/rata?anticipo=2000").status_code == 200
        # quality check del gestionale
        q = c.get("/api/gestionale/pubblicita").json()
        assert q["google"] == 1 and q["meta"] == 2 and q["link"]["meta_csv"].endswith("/feed/meta/auto-rossi.csv")
        assert {a["id"]: a["motivi_google"] for a in q["auto"]}[senza] == ["telaio (VIN)"]
        assert c.get("/api/gestionale").json()["conteggi"]["nel_feed"] == 1
        assert c.put("/api/gestionale/pubblicita", json={"codice_negozio": ""}).json()["salone_google"] == ["codice negozio Google"]
        assert _voci(c.get("/feed/google/auto-rossi.xml").text) == []
        assert c.put("/api/gestionale/pubblicita", json={"codice_negozio": "<x>"}).status_code == 400
        assert c.put("/api/gestionale/pubblicita", json={"codice_negozio": "ROSSI-1"}).json()["google"] == 1
        # simulatore spento: nessuna rata sulla scheda, endpoint 404
        c.put("/api/gestionale/rata", json={**FIN, "fin_attivo": False})
        pagina = c.get(f"/salone/auto-rossi/auto/{aid}").text
        assert "TAEG" not in pagina and "Rata <b>" not in pagina and "Prenota una visita / prova" in pagina
        assert c.get(f"/salone/auto-rossi/auto/{aid}/rata").status_code == 404


def test_api_impostazioni_della_rata():
    if _db() is None:
        return
    with _Ambiente() as (c, db):
        _prepara(c, db)
        for cattiva, parola in (({"fin_tan": None}, "TAN"), ({"fin_tan": 30}, "TAN"), ({"fin_durate": [90]}, "durata"),
                                ({"fin_durate": []}, "durata"), ({"fin_nome": ""}, "finanziaria"),
                                ({"caparra_link": "http://x.example/pay"}, "caparra"),
                                ({"fin_spese_incasso": "tanti"}, "incasso"), ({"email_richieste": "x"}, "Email")):
            r = c.put("/api/gestionale/rata", json={**FIN, **cattiva})
            assert r.status_code == 400 and parola.lower() in r.json()["error"].lower(), (cattiva, r.text)
        r = c.put("/api/gestionale/rata", json={**FIN, "fin_tan": "7,49", "fin_durate": [84, 24, 60],
                                                "caparra_link": "https://buy.stripe.com/abc"})
        assert r.status_code == 200, r.text
        i = r.json()["impostazioni"]
        assert i["tan"] == 7.49 and i["durate"] == [24, 60, 84] and i["caparra_link"] == "https://buy.stripe.com/abc"
        assert r.json()["pronto"] is True
        s = c.post("/api/gestionale/rata/simula", json={"prezzo": "15.000", "anticipo": 3000, "durata": 60}).json()
        assert s["credito"] == 12000 and all(f in s["testo"] for f in FRASI)
        # il salone salvato dalla scheda Salone non cancella le condizioni della rata
        c.put("/api/gestionale/salone", json={"nome": "Auto Rossi", "indirizzo": "Via Roma 1", "comune": "Monza", "provincia": "MB"})
        assert c.get("/api/gestionale/rata").json()["impostazioni"]["tan"] == 7.49


def test_api_contatto_e_prenotazione_solo_con_consenso():
    if _db() is None:
        return
    amb = _Ambiente()
    with amb as (c, db):
        aid = _prepara(c, db)
        c.put("/api/gestionale/rata", json={**FIN, "caparra_link": "https://buy.stripe.com/abc"})
        url = f"/salone/auto-rossi/auto/{aid}/richiesta"
        fin = {"tipo": "finanziamento", "nome": "Mario Bianchi", "telefono": "333 1234567", "anticipo": 3000, "durata": 48}
        r = c.post(url, json=fin)
        assert r.status_code == 400 and "consenso" in r.json()["error"]
        r = c.post(url, data={k: str(v) for k, v in fin.items()})             # modulo senza JavaScript, senza consenso
        assert r.status_code == 400 and "consenso" in r.text
        assert db.execute("SELECT count(*) AS n FROM gestionale_richieste").fetchone()["n"] == 0 and amb.email == []
        r = c.post(url, json={**fin, "consenso": True})
        assert r.status_code == 201 and r.json()["caparra_link"] is None, r.text
        riga = db.execute("SELECT * FROM gestionale_richieste").fetchone()
        assert riga["tipo"] == "finanziamento" and riga["rata"]["durata"] == 48 and riga["rata"]["anticipo"] == 3000
        assert "salvo approvazione della finanziaria" in riga["rata"]["testo"] and riga["consenso_testo"] and riga["email_inviata"]
        (dest, ogg, testo), = amb.email
        assert dest == "rossi@example.it" and "Golf" in ogg and "333 1234567" in testo and "TAEG" in testo
        # prenotazione: con il modulo normale e con lo script; dopo, il link della caparra del commerciante
        giorno = (datetime.date.today() + datetime.timedelta(days=3)).isoformat()
        pre = {"tipo": "prova", "nome": "Mario Bianchi", "telefono": "333 1234567", "giorno": giorno, "ora": "10:30"}
        r = c.post(url, data={**pre, "consenso": "1"})
        assert r.status_code == 201 and 'href="https://buy.stripe.com/abc"' in r.text and "Skovo non incassa" not in r.text
        r = c.post(url, json={**pre, "tipo": "visita", "consenso": True})
        assert r.status_code == 201 and r.json()["caparra_link"] == "https://buy.stripe.com/abc"
        assert c.post(url, json={**pre, "consenso": False}).status_code == 400
        assert c.post(url, json={**pre, "consenso": True, "sito": "robot"}).status_code == 201       # trappola: niente riga
        assert db.execute("SELECT count(*) AS n FROM gestionale_richieste").fetchone()["n"] == 3 and len(amb.email) == 3
        stato = c.get("/api/gestionale/rata").json()
        assert stato["nuove"] == 3 and {r["tipo"] for r in stato["richieste"]} == {"finanziamento", "prova", "visita"}
        rid = stato["richieste"][0]["id"]
        assert c.put(f"/api/gestionale/richieste/{rid}", json={"stato": "gestita"}).status_code == 200
        assert c.get("/api/gestionale/rata").json()["nuove"] == 2
        # troppe richieste dallo stesso indirizzo
        for _ in range(GR.RICHIESTE_IP_ORA):
            c.post(url, json={**pre, "consenso": True})
        assert c.post(url, json={**pre, "consenso": True}).status_code == 429
        # prenotazioni spente; auto venduta
        GR._ip_richieste.clear()
        c.put("/api/gestionale/rata", json={**FIN, "prenota_attivo": False})
        assert c.post(url, json={**pre, "consenso": True}).status_code == 400
        c.post(f"/api/gestionale/auto/{aid}/venduta")
        assert c.post(url, json={**fin, "consenso": True}).status_code == 404


def test_api_isolamento_tra_commercianti():
    if _db() is None:
        return
    with _Ambiente(chi=1) as (c, db):
        aid = _prepara(c, db)
        c.put("/api/gestionale/rata", json={**FIN})
        c.post(f"/salone/auto-rossi/auto/{aid}/richiesta",
               json={"tipo": "finanziamento", "nome": "Mario Bianchi", "telefono": "333 1234567", "consenso": True})
        rid = c.get("/api/gestionale/rata").json()["richieste"][0]["id"]
    with _Ambiente(chi=2) as (c, db):
        r = c.get("/api/gestionale/rata").json()
        assert r["richieste"] == [] and r["salone"] is False and r["impostazioni"]["tan"] is None
        assert c.put(f"/api/gestionale/richieste/{rid}", json={"stato": "gestita"}).status_code == 404
        assert c.delete(f"/api/gestionale/richieste/{rid}").status_code == 404
        assert c.put("/api/gestionale/rata", json={**FIN}).status_code == 400          # senza salone
        assert c.post("/api/gestionale/rata/simula", json={"auto_id": aid}).status_code in (400, 404)
        assert c.get("/api/gestionale/pubblicita").json()["auto"] == []
        assert c.put("/api/gestionale/pubblicita", json={"codice_negozio": "X"}).status_code == 400
        c.put("/api/gestionale/salone", json={"nome": "Bianchi Car", "comune": "Milano", "provincia": "MI"})
        c.put("/api/gestionale/rata", json={**FIN, "fin_tan": 3})
        assert c.post("/api/gestionale/rata/simula", json={"auto_id": aid}).status_code == 404
        assert c.get("/api/gestionale/pubblicita").json()["auto"] == []
        assert "Golf" not in c.get("/feed/meta/bianchi-car.csv").text
    with _Ambiente(chi=1) as (c, db):
        r = c.get("/api/gestionale/rata").json()
        assert r["impostazioni"]["tan"] == 7.49 and [x["id"] for x in r["richieste"]] == [rid]
        assert c.delete(f"/api/gestionale/richieste/{rid}").status_code == 200


def test_rotte_e_agganci():
    percorsi = [getattr(r, "path", "") for r in A.routes]
    for p in ("/feed/meta/{slug}.xml", "/feed/meta/{slug}.csv", "/api/gestionale/pubblicita", "/api/gestionale/rata",
              "/salone/{slug}/auto/{id:int}/richiesta", "/salone/{slug}/auto/{id:int}/rata"):
        assert p in percorsi, p
    c = TestClient(Starlette(routes=list(G.ROTTE)))
    r = c.get("/gestionale")
    assert "gestionale_annunci.js?v=" in r.text and "gestionale_rata.js?v=" in r.text and "<script>" not in r.text
    import inspect
    import re
    for modulo in (GA, GR):
        codice = re.sub(r'"""[\s\S]*?"""', "", inspect.getsource(modulo))
        for vietato in ("selenium", "playwright", "webdriver", "password", "access_token", "oauth"):
            assert vietato not in codice.lower(), (modulo.__name__, vietato)
