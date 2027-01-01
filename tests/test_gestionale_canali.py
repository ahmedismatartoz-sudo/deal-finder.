"""Canali del gestionale (28/11): scheda per l'estensione Chrome dei portali, stati per canale, ricevute firmate,
testi per mobile.de, vendita "togli ovunque" e coda "togli dagli altri portali", paletti dell'estensione.
Le API girano su un Postgres vero temporaneo (tests/pg_vero), come in test_gestionale."""
import io
import json
import zipfile

from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder.web import app as A
from dealfinder.web import gestionale as G
from dealfinder.web import gestionale_canali as GC
from tests.test_gestionale import NUOVA, _png, auto

_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("gestionale_canali_prova")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT)")
            db.execute("INSERT INTO dealers (name, email) VALUES ('Rossi', 'rossi@example.it'), ('Bianchi', 'b@example.it')")
            pg_vero.migra(db, "066_gestionale.sql", "120_stock_as24.sql")
            pg_vero.migra(db, "067_gestionale_canali.sql", "120_stock_as24.sql")
            pg_vero.migra(db, "067_gestionale_canali.sql", "120_stock_as24.sql")       # idempotente: due volte senza errori
            pg_vero.migra(db, "070_gestionale_comprata.sql", "120_stock_as24.sql")     # 29/11: doppio controllo (sospetto_il)
            pg_vero.migra(db, "068_gestionale_inserimento.sql", "070_gestionale_comprata.sql", "071_gestionale_annunci_rata.sql", "072_gestionale_pratica.sql", "073_foto_risparmio.sql", "120_stock_as24.sql")   # 29/11 unione: tutte le migrazioni del gestionale (idempotenti)
        _PG["db"] = db
    return _PG["db"]


class _Ambiente:
    """Client del gestionale (con le rotte dei canali) sul database di prova, come il commerciante `chi`."""
    def __init__(self, chi=1, accesso=True):
        self.chi, self.accesso = chi, accesso

    def __enter__(self):
        db = _db()
        self.prima = (A.connect, A.current_user)
        A.connect = lambda: db
        if self.accesso:
            A.current_user = lambda r, admin=False: {"id": self.chi, "role": "commerciante"}
        app = Starlette(routes=list(G.ROTTE) + list(GC.ROTTE), exception_handlers={A.HTTPError: A.http_error})
        return TestClient(app), db

    def __exit__(self, *a):
        A.connect, A.current_user = self.prima
        return False


def _pulisci_db(db):
    db.execute("DELETE FROM gestionale_auto")
    db.execute("DELETE FROM gestionale_saloni")
    db.execute("DELETE FROM gestionale_uso")


def test_scheda_portale_senza_targa_neanche_nei_testi():
    a = auto(id=9, mese=3, carrozzeria="berlina", porte=5, posti=5, telaio="WVWZZZ1KZAW000001",
             descrizione="Targa FZ 123 AB, tagliandi in sede.", titolo_annuncio="Golf FZ123AB come nuova")
    s = GC.scheda_portale(a, [{"id": 1, "url": "/salone-foto/1.jpg?s=aa"}, {"id": 2, "url": "/salone-foto/2.jpg?s=bb"}],
                         {"comune": "Monza", "provincia": "MB", "cap": "20900", "telefono": "039 1234567"})
    testo = json.dumps(s).upper()
    assert "FZ123AB" not in testo and "FZ 123 AB" not in testo and "WVWZZZ" not in testo
    assert "targa" not in s and "telaio" not in s and "telefono" not in s
    assert (s["marca"], s["modello"], s["anno"], s["mese"], s["km"], s["prezzo"]) == ("Volkswagen", "Golf", 2019, 3, 80000, 14000)
    assert (s["carburante_testo"], s["cambio_testo"], s["potenza_cv"], s["carrozzeria_testo"]) == ("Diesel", "Manuale", 116, "Berlina")
    assert (s["comune"], s["provincia"], s["cap"]) == ("Monza", "MB", "20900")
    assert s["foto"] == [{"url": "/salone-foto/1.jpg?s=aa", "nome": "01.jpg"}, {"url": "/salone-foto/2.jpg?s=bb", "nome": "02.jpg"}]
    assert s["descrizione"] == "tagliandi in sede." and s["titolo"] == "Golf come nuova"


def test_stato_dei_canali_e_requisiti():
    a = auto(prezzo=14000)
    righe = {"subito": {"stato": "pubblicato", "prezzo": 14000, "url": "https://www.subito.it/auto/x.htm", "aggiornato_il": None},
             "autoscout24": {"stato": "pubblicato", "prezzo": 15000, "url": "https://www.autoscout24.it/annunci/y", "aggiornato_il": None},
             "facebook": {"stato": "compilato", "prezzo": None, "url": None, "aggiornato_il": None}}
    st = GC.stato_canali(a, righe, True)
    assert list(st) == list(GC.CANALI) and len(GC.CANALI) == 7
    assert {k: v["stato"] for k, v in st.items()} == {
        "subito": "pubblicato", "autoscout24": "da_aggiornare", "facebook": "compilato", "automobile": "da_pubblicare",
        "autosupermarket": "da_pubblicare", "mobilede": "da_pubblicare", "google": "automatico"}
    venduta = GC.stato_canali({**a, "stato": "venduta"}, righe, False)
    assert venduta["subito"]["stato"] == venduta["autoscout24"]["stato"] == "da_togliere"
    assert venduta["google"]["stato"] == "fuori_feed"
    foto3 = [{"url": "x"}] * 3
    assert GC.mancanti_canale(a, foto3, {"comune": "Monza"}, "subito") == []
    assert GC.mancanti_canale({**a, "km": None}, foto3[:2], {}, "subito") == ["km", "almeno 3 foto", "comune del salone"]
    assert "mese di immatricolazione" in GC.mancanti_canale(a, foto3, {}, "mobilede")
    assert GC.url_annuncio_ammesso("subito", "https://www.subito.it/auto/golf-123.htm")
    assert not GC.url_annuncio_ammesso("subito", "https://www.autoscout24.it/annunci/x")
    assert not GC.url_annuncio_ammesso("subito", "http://www.subito.it/auto/x.htm")          # solo https
    assert not GC.url_annuncio_ammesso("subito", "https://subito.it.esempio.com/x")
    assert not GC.url_annuncio_ammesso("facebook", "javascript:alert(1)")


def test_testi_esteri_per_mobile_de():
    a = auto()
    fisso = GC.scrivi_estero(a, disponibile=lambda: False)
    assert set(fisso) == {"de", "en"} and "Erstzulassung 2019" in fisso["de"]["descrizione"]
    assert "116 hp" in fisso["en"]["descrizione"] and "FZ123AB" not in json.dumps(fisso)

    class R:
        data = {"de": {"titolo": "VW Golf Diesel", "descrizione": "Gepflegt."}, "en": {"titolo": "VW Golf", "descrizione": "Tidy."}}
    visti = []
    ai = GC.scrivi_estero(a, chiedi=lambda *x, **k: visti.append(x) or R(), disponibile=lambda: True)
    assert ai["de"]["scritto_da"] == "ai" and ai["en"]["descrizione"] == "Tidy."
    assert "FZ123AB" not in json.dumps(visti, default=str) and "14000" not in json.dumps(visti[0][3])   # niente targa né prezzo all'AI


def test_api_scheda_portale_solo_del_commerciante():
    if _db() is None:
        return
    with _Ambiente(accesso=False) as (c, db):
        assert c.get("/api/gestionale/auto/1/scheda_portale").status_code == 401
    with _Ambiente(chi=1) as (c, db):
        _pulisci_db(db)
        assert c.put("/api/gestionale/salone", json={"nome": "Rossi Auto", "comune": "Monza", "provincia": "MB",
                                                      "cap": "20900"}).status_code == 200
        assert c.put("/api/gestionale/salone", json={"nome": "Rossi Auto", "cap": "209"}).status_code == 400
        nuova = {**NUOVA, "mese": "4", "carrozzeria": "station wagon", "porte": 5, "posti": 5,
                 "descrizione": "Targa FZ123AB. Unico proprietario."}
        for cattiva, parola in (({**nuova, "mese": 13}, "Mese"), ({**nuova, "carrozzeria": "astronave"}, "Carrozzeria"),
                                ({**nuova, "porte": 12}, "Porte")):
            r = c.post("/api/gestionale/auto", json=cattiva)
            assert r.status_code == 400 and parola in r.json()["error"], r.text
        a = c.post("/api/gestionale/auto", json=nuova).json()["auto"]
        assert (a["mese"], a["carrozzeria"], a["porte"], a["posti"], a["targa"]) == (4, "station wagon", 5, 5, "FZ123AB")
        assert a["canali"]["subito"]["stato"] == "da_pubblicare" and "almeno 3 foto" in a["mancanti_canali"]["subito"]
        aid = a["id"]
        c.post(f"/api/gestionale/auto/{aid}/foto", json={"foto": _png()})
        GC.scrivi_estero = lambda r: {lg: GC.testo_modello_estero(r, lg) for lg in GC.LINGUE_ESTERE}
        try:
            r = c.get(f"/api/gestionale/auto/{aid}/scheda_portale?portali=subito,mobilede")
        finally:
            GC.scrivi_estero = _SCRIVI_ESTERO
        assert r.status_code == 200 and r.headers["cache-control"] == "no-store", r.text
        s = r.json()["scheda"]
        assert "FZ123AB" not in r.text and "targa" not in s and "telaio" not in s
        assert (s["portali"], s["auto_id"], s["mese"], s["carrozzeria_testo"], s["cap"], s["potenza_cv"]) == \
            (["subito", "mobilede"], aid, 4, "Station wagon", "20900", 116)
        assert set(s["lingue"]) == {"de", "en"} and set(s["ritorno"]["firme"]) == {"subito", "mobilede"}
        assert s["mancanti"]["subito"] == ["almeno 3 foto"]
        assert len(s["foto"]) == 1 and s["foto"][0]["nome"] == "01.jpg"
        assert c.get(s["foto"][0]["url"]).content[:2] == b"\xff\xd8"          # la foto si scarica dal nostro server
        assert c.get(f"/api/gestionale/auto/{aid}/scheda_portale?portali=ebay").status_code == 400
    with _Ambiente(chi=2) as (c, db):
        assert c.get(f"/api/gestionale/auto/{aid}/scheda_portale").status_code == 404     # auto di un altro salone
    _ = s


_SCRIVI_ESTERO = GC.scrivi_estero


def test_api_canali_ricevuta_dell_estensione_e_stati():
    if _db() is None:
        return
    with _Ambiente(chi=1) as (c, db):
        _pulisci_db(db)
        aid = c.post("/api/gestionale/auto", json=NUOVA).json()["auto"]["id"]
        rit = c.get(f"/api/gestionale/auto/{aid}/scheda_portale?portali=subito,autoscout24").json()["scheda"]["ritorno"]
    with _Ambiente(chi=1, accesso=False) as (c, db):          # l'estensione non ha il token: solo la ricevuta
        url = rit["url"]
        base = {"portale": "subito", "scade": rit["scade"], "firma": rit["firme"]["subito"]}
        assert c.post(url, json={**base, "stato": "compilato"}).status_code == 200
        assert c.post(url, json={**base, "firma": rit["firme"]["autoscout24"], "stato": "pubblicato"}).status_code == 403
        assert c.post(url, json={**base, "scade": rit["scade"] + 1, "stato": "pubblicato"}).status_code == 403
        assert c.post(url, json={**base, "stato": "tolto"}).status_code == 403
        assert c.post(url, json={**base, "stato": "pubblicato", "url": "https://evil.example/x"}).status_code == 400
        r = c.post(url, json={**base, "stato": "pubblicato", "url": "https://www.subito.it/auto/golf-1234.htm"})
        assert r.status_code == 200 and r.json()["canali"]["subito"] == {
            "stato": "pubblicato", "url": "https://www.subito.it/auto/golf-1234.htm", "aggiornato_il": r.json()["canali"]["subito"]["aggiornato_il"]}
        assert c.post(url, json={"portale": "subito", "stato": "pubblicato"}).status_code == 401     # senza niente
    with _Ambiente(chi=2) as (c, db):
        assert c.post(url, json={"portale": "subito", "stato": "tolto"}).status_code == 404       # auto di un altro
    with _Ambiente(chi=1) as (c, db):
        c.put(f"/api/gestionale/auto/{aid}", json={"prezzo": 13000})
        a = c.get("/api/gestionale").json()
        assert a["auto"][0]["canali"]["subito"]["stato"] == "da_aggiornare"
        assert a["canali"]["subito"]["da_aggiornare"] == 1 and a["canali"]["autoscout24"]["pubblicato"] == 0
        assert c.post(url, json={"portale": "subito", "stato": "aggiornato"}).json()["canali"]["subito"]["stato"] == "pubblicato"
        c.post(f"/api/gestionale/auto/{aid}/venduta")
        assert c.get("/api/gestionale").json()["auto"][0]["canali"]["subito"]["stato"] == "da_togliere"
        assert c.post(url, json={"portale": "subito", "stato": "tolto"}).json()["canali"]["subito"]["stato"] == "tolto"
        assert c.get(f"/api/gestionale/auto/{aid}/scheda_portale").status_code == 409            # venduta


def test_zip_dell_estensione_dal_gestionale():
    c = TestClient(Starlette(routes=list(GC.ROTTE)))
    r = c.get("/gestionale/estensione.zip")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    z = zipfile.ZipFile(io.BytesIO(r.content))
    nomi = z.namelist()
    assert "manifest.json" in nomi and "adapters/subito.js" in nomi and not any(n.startswith("prove/") for n in nomi)
    man = json.loads(z.read("manifest.json"))
    assert "localhost" not in json.dumps(man) and "127.0.0.1" not in json.dumps(man)      # versione per il negozio


def test_estensione_chrome_compila_e_non_pubblica():
    """Paletti dell'estensione (decisioni del cliente 28/11): Manifest V3, nessun permesso su tutti i siti, nessun
    indirizzo di terzi (niente tracciamento), su Facebook solo le pagine di Marketplace per creare l'annuncio, il
    gestionale le parla solo con postMessage dalla stessa origine."""
    import os
    import re
    radice = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "estensione_chrome")
    man = json.load(open(os.path.join(radice, "manifest.json"), encoding="utf-8"))
    assert man["manifest_version"] == 3
    # 1.4.0 «zero passi» (13/12, richiesta del proprietario): <all_urls> è tra gli host_permissions OBBLIGATORI, chiesto da
    # Chrome una volta all'installazione (prima era facoltativo e andava acceso a mano). Una voce sola, mai "*://*/*".
    assert "optional_host_permissions" not in man and man["host_permissions"][0] == "<all_urls>"
    assert "*://*/*" not in json.dumps(man)
    assert [h for h in man["host_permissions"] if "facebook" in h] == ["https://www.facebook.com/marketplace/*"]
    assert "https://scovo.onrender.com/*" in man["externally_connectable"]["matches"]
    assert set(man["permissions"]) <= {"storage", "scripting", "alarms", "notifications", "debugger", "tabGroups"}    # 1.4.0: clic veri di Jarvis
    codice = ""
    for cartella, _, nomi in os.walk(radice):
        if "prove" in cartella.split(os.sep):
            continue
        for n in nomi:
            if n.endswith((".js", ".html", ".json")):
                codice += open(os.path.join(cartella, n), encoding="utf-8").read()
    domini = set(re.findall(r"https?://([a-z0-9.*-]+)", codice))
    ammessi = re.compile(r"^(\*\.)?(scovo\.onrender\.com|(www\.)?skovo\.app|(www\.)?scovo\.it|(www\.)?scovo\.online|localhost|127\.0\.0\.1|"
                         r"([a-z]+\.)?(subito\.it|autoscout24\.(it|com)|automobile\.it|autosupermarket\.it|mobile\.de)|"
                         r"www\.facebook\.com|chromewebstore\.google\.com)$")
    assert all(ammessi.match(d) for d in domini), sorted(d for d in domini if not ammessi.match(d))
    js_est = "".join(open(os.path.join(c, n), encoding="utf-8").read() for c, _, nn in os.walk(radice)
                     if "prove" not in c.split(os.sep) for n in nn if n.endswith(".js")
                     and os.path.join(c, n) != os.path.join(radice, "lib", "mani.js"))
    for vietato in ("eval(", "new Function", "XMLHttpRequest", "google-analytics", "gtag(", "password", "document.cookie",
                    "input[type=password]"):
        assert vietato not in js_est, vietato          # nel codice: mai campi password, cookie, codice remoto
    # 1.2.0: le "mani" di Jarvis (lib/mani.js) nominano la password solo per RIFIUTARE i campi protetti e i login
    mani = open(os.path.join(radice, "lib", "mani.js"), encoding="utf-8").read()
    for vietato in ("eval(", "new Function", "XMLHttpRequest", "google-analytics", "gtag(", "document.cookie"):
        assert vietato not in mani, vietato
    assert "campo_protetto" in mani and "il login lo fa il titolare" in mani
    assert "PULSANTI_VIETATI" in codice and "isTrusted" in codice          # blocco dei clic sintetici su Pubblica
    js = open(os.path.join(os.path.dirname(radice), "dealfinder", "web", "static", "scovo", "gestionale_canali.js"),
              encoding="utf-8").read()
    i = js.index("async function pubblicaSui")
    assert "scheda_portale" in js and "postMessage" in js and "targa" not in js[i:i + 2500]
    for nome in ("Subito", "AutoScout24", "Facebook Marketplace", "Automobile.it", "Autosupermarket.it", "mobile.de", "Google"):
        assert nome in js, nome


# ------------------------------------------------------------------ vendita: togli ovunque (cliente, 28/11 20:34)
def _pubblica(c, aid, portali):
    """Come l'estensione: scheda con le ricevute, poi "pubblicato" con il link sul portale."""
    rit = c.get(f"/api/gestionale/auto/{aid}/scheda_portale?portali={','.join(portali)}").json()["scheda"]["ritorno"]
    link = {"subito": "https://www.subito.it/auto/golf-{}.htm", "autoscout24": "https://www.autoscout24.it/annunci/golf-{}",
            "facebook": "https://www.facebook.com/marketplace/item/{}", "automobile": "https://www.automobile.it/golf/{}"}
    for p in portali:
        r = c.post(rit["url"], json={"portale": p, "stato": "pubblicato", "url": link[p].format(aid),
                                     "firma": rit["firme"][p], "scade": rit["scade"]})
        assert r.status_code == 200, r.text
    return rit


def test_togli_ovunque_dal_gestionale():
    if _db() is None:
        return
    with _Ambiente() as (c, db):
        _pulisci_db(db)
        aid = c.post("/api/gestionale/auto", json=NUOVA).json()["auto"]["id"]
        _pubblica(c, aid, ["subito", "autoscout24", "facebook"])
        r = c.post(f"/api/gestionale/auto/{aid}/togli")
        assert r.status_code == 200
        lista = r.json()["annunci"]
        assert sorted(x["portale"] for x in lista) == ["autoscout24", "facebook", "subito"]
        assert all(x["firma"] and x["ritorno"] == f"/api/gestionale/auto/{aid}/canali" for x in lista)
        a = c.get("/api/gestionale").json()["auto"][0]
        assert a["stato"] == "venduta" and {a["canali"][p]["stato"] for p in ("subito", "autoscout24", "facebook")} == {"da_togliere"}
    with _Ambiente(accesso=False) as (c, db):                    # l'estensione segna "tolto" con la ricevuta
        for x in lista[:2]:
            assert c.post(x["ritorno"], json={"portale": x["portale"], "stato": "tolto", "firma": x["firma"],
                                              "scade": x["scade"]}).status_code == 200
        # la ricevuta "tolto" non vale per dire "pubblicato" (scopi diversi)
        x = lista[2]
        assert c.post(x["ritorno"], json={"portale": x["portale"], "stato": "pubblicato", "firma": x["firma"],
                                          "scade": x["scade"]}).status_code == 403
    with _Ambiente() as (c, db):
        a = c.get("/api/gestionale").json()["auto"][0]
        stati = {p: a["canali"][p]["stato"] for p in ("subito", "autoscout24", "facebook")}
        assert sorted(stati.values()) == ["da_togliere", "tolto", "tolto"] and a["togli_in_coda"]
    with _Ambiente(accesso=False) as (c, db):
        x = lista[2]
        c.post(x["ritorno"], json={"portale": x["portale"], "stato": "tolto", "firma": x["firma"], "scade": x["scade"]})
    with _Ambiente() as (c, db):
        a = c.get("/api/gestionale").json()["auto"][0]
        assert not a["togli_in_coda"] and a["stato"] == "venduta"          # tolta da tutti: coda chiusa


def test_annuncio_sparito_dal_server_coda_e_annulla():
    if _db() is None:
        return
    with _Ambiente() as (c, db):
        _pulisci_db(db)
        aid = c.post("/api/gestionale/auto", json=NUOVA).json()["auto"]["id"]
        _pubblica(c, aid, ["subito", "autoscout24", "facebook"])
        k = c.get("/api/gestionale").json()["estensione"]["chiave"]
        visti = []

        def controlla(r):
            visti.append(r["portale"])
            return "scomparso" if r["portale"] == "autoscout24" else "attivo"
        conti = GC.giro_canali(db, controlla=controlla)
        assert sorted(visti) == ["autoscout24", "subito"]             # Facebook mai letto dal server
        # 29/11: la prima volta è solo "sospetto", nessuna coda
        assert conti == {"controllati": 2, "spariti": 0, "in_coda": 0, "sospetti": 1, "riapparsi": 0}
        assert not c.get("/api/gestionale").json()["auto"][0]["togli_in_coda"]
        assert GC.giro_canali(db, controlla=controlla)["controllati"] == 0        # al massimo ogni 30 minuti
        db.execute("UPDATE gestionale_canali SET controllato_il = now() - interval '31 minutes', "
                   "sospetto_il = sospetto_il - interval '31 minutes'")
        conti = GC.giro_canali(db, controlla=controlla)               # secondo controllo, 31 minuti dopo: ancora via
        assert (conti["spariti"], conti["in_coda"]) == (1, 1)
        a = c.get("/api/gestionale").json()["auto"][0]
        assert a["togli_in_coda"] and a["togli_da"] == "autoscout24" and a["togli_tra_min"] == 10
        assert a["canali"]["autoscout24"]["stato"] == "tolto" and a["stato"] == "in_vendita"
        assert c.get(f"/api/gestionale/estensione/coda?k={k}").json()["annunci"] == []    # i 10 minuti per annullare
        db.execute("UPDATE gestionale_auto SET togli_ovunque_dal = now() - interval '11 minutes'")
        coda = c.get(f"/api/gestionale/estensione/coda?k={k}").json()["annunci"]
        assert sorted(x["portale"] for x in coda) == ["facebook", "subito"] and coda[0]["titolo"]
        assert c.get("/api/gestionale/estensione/coda?k=1.9999999999.0000").status_code == 401
        assert c.get(f"/api/gestionale/estensione/coda?k={k.replace('1.', '2.', 1)}").status_code == 401   # chiave di un altro
        # "Non era venduta"
        assert c.post(f"/api/gestionale/auto/{aid}/annulla_togli").status_code == 200
        a = c.get("/api/gestionale").json()["auto"][0]
        assert not a["togli_in_coda"] and a["stato"] == "in_vendita" and a["canali"]["subito"]["stato"] == "pubblicato"
        assert c.get(f"/api/gestionale/estensione/coda?k={k}").json()["annunci"] == []


def test_tolto_sul_portale_dall_estensione_e_impostazione_no():
    if _db() is None:
        return
    with _Ambiente() as (c, db):
        _pulisci_db(db)
        assert c.put("/api/gestionale/salone", json={"nome": "Rossi Auto", "togli_ovunque": False}).status_code == 200
        assert c.get("/api/gestionale").json()["estensione"]["togli_ovunque"] is False
        aid = c.post("/api/gestionale/auto", json=NUOVA).json()["auto"]["id"]
        _pubblica(c, aid, ["subito", "facebook"])
        ann = c.get("/api/gestionale").json()["estensione"]["annunci"]
        fb = next(x for x in ann if x["portale"] == "facebook")
        assert fb["url"].startswith("https://www.facebook.com/marketplace/item/")
    with _Ambiente(accesso=False) as (c, db):          # il commerciante lo toglie lui su Facebook: l'estensione lo vede
        r = c.post(fb["ritorno"], json={"portale": "facebook", "stato": "tolto_sul_portale", "firma": fb["firma"], "scade": fb["scade"]})
        assert r.status_code == 200 and r.json()["canali"]["facebook"]["stato"] == "tolto"
    with _Ambiente() as (c, db):
        a = c.get("/api/gestionale").json()["auto"][0]
        assert a["sparita_il"] and a["togli_da"] == "facebook" and not a["togli_in_coda"]   # impostazione "No": solo "Venduta?"
        assert a["canali"]["subito"]["stato"] == "pubblicato"
