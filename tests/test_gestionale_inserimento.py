"""Inserimento automatico del gestionale (28/11): AI finta e fornitori finti, nessuna rete. Le parti pure girano
sempre; le API su un Postgres vero temporaneo (tests/pg_vero), come i test del gestionale v1 (senza Postgres non fanno
nulla). Coperti: targa mai in output pubblici né nei log, km obbligatori, prezzo mai sopra la mediana, nessun prezzo
con pochi confronti, funzionamento senza chiavi esterne."""
import base64
import contextlib
import datetime
import io
import json
import logging
import os
import statistics

from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder import regole as RG
from dealfinder.integrazioni import foto_ai as FA
from dealfinder.integrazioni import visura_targa as VT
from dealfinder.web import app as A
from dealfinder.web import gestionale as G
from dealfinder.web import gestionale_inserimento as GI

OGGI = datetime.date(2026, 11, 28)
VB = RG.regole().valore_base
TARGA = "FZ123AB"


def confronto(prezzo, i=0, anno=2019, km=80000, kw=85.0, versione="1.6 TDI 115 CV Business", **kw_):
    c = {"id": 1000 + i, "url": f"https://www.autoscout24.it/annunci/x-{i}", "year": anno, "mileage_km": km,
         "price_eur": float(prezzo), "power_kw": kw, "gearbox": "manuale", "seller_type": "commerciante",
         "version_raw": versione}
    c.update(kw_)
    return c


def base(prezzi, **kw):
    return {"D": [confronto(p, i, **kw) for i, p in enumerate(prezzi)], "V": []}


GOLF = {"marca": "Volkswagen", "modello": "Golf", "versione": "1.6 TDI", "anno": 2019, "carburante": "diesel",
        "cambio": "manuale", "potenza_kw": 85}


class Risposta:
    def __init__(self, data):
        self.data = data


class AIFinta:
    """Al posto di ai.client.ask_json: risponde per compito e conta le chiamate (e le foto ricevute)."""
    def __init__(self, visione=None, versione=None, testi=None):
        self.chiamate, self.visione, self.versione, self.testi = [], visione, versione, testi

    def __call__(self, task, model, system, content, max_tokens=1500, usage_sink=None, **kw):
        foto = sum(1 for b in content if b.get("type") == "image")
        testo = " ".join(b.get("text", "") for b in content if b.get("type") == "text")
        self.chiamate.append((task, foto, testo))
        if task == "gestionale_inserimento_foto":
            return Risposta(self.visione)
        if task == "gestionale_inserimento_versione":
            return Risposta(self.versione)
        return Risposta(self.testi)


VISIONE = {"targa": {"testo": "FZ 123 AB", "confidenza": 0.95, "foto": 0},
           "foto": [{"n": 0, "tipo": "posteriore", "problemi": [], "targa_box": [0.4, 0.6, 0.6, 0.7]},
                    {"n": 1, "tipo": "tre_quarti_anteriore", "problemi": ["scura"], "targa_box": [0.45, 0.7, 0.62, 0.78]},
                    {"n": 2, "tipo": "interni", "problemi": []}],
           "ordine": [1, 0, 2], "colore": "Grigio metallizzato", "carrozzeria": "berlina", "marca": "Volkswagen",
           "modello": "Golf", "confidenza_modello": 0.9, "anno_stimato": 2019, "carburante": "diesel",
           "cambio": "manuale", "difetti_visibili": ["Graffio sul paraurti posteriore"],
           "dotazioni_viste": ["Navigatore", "Cerchi in lega"]}


@contextlib.contextmanager
def ganci(chiedi=None, disponibile=None, visura=None, foto=None, foto_attivo=None, env=None):
    prima = (GI.CHIEDI, GI.DISPONIBILE, GI.VISURA, GI.FOTO, GI.FOTO_ATTIVO)
    env_prima = {k: os.environ.get(k) for k in ("OPENAPI_TOKEN", "FOTO_AI_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY",
                                                 "AI_PROVIDER")}
    try:
        for k in env_prima:
            os.environ.pop(k, None)
        for k, v in (env or {}).items():
            os.environ[k] = v
        GI.CHIEDI, GI.DISPONIBILE, GI.VISURA, GI.FOTO, GI.FOTO_ATTIVO = chiedi, disponibile, visura, foto, foto_attivo
        GI._BASI.clear()
        yield
    finally:
        GI.CHIEDI, GI.DISPONIBILE, GI.VISURA, GI.FOTO, GI.FOTO_ATTIVO = prima
        for k, v in env_prima.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        GI._BASI.clear()


class Registro(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.righe = []

    def emit(self, record):
        try:
            self.righe.append(record.getMessage())
        except Exception:
            self.righe.append(str(record.msg))


@contextlib.contextmanager
def log_catturati():
    h = Registro()
    radice = logging.getLogger()
    vecchio = radice.level
    radice.addHandler(h)
    radice.setLevel(logging.DEBUG)
    try:
        yield h
    finally:
        radice.removeHandler(h)
        radice.setLevel(vecchio)


def _jpeg(colore=(120, 120, 130), w=1200, h=900) -> bytes:
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", (w, h), colore).save(out, "JPEG")
    return out.getvalue()


def _data_url(colore=(120, 120, 130)) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(_jpeg(colore)).decode()


# ------------------------------------------------------------------ analisi delle foto
def test_analisi_normalizzata_tipi_targa_e_riquadri():
    a = GI.normalizza_analisi({**VISIONE, "foto": VISIONE["foto"] + [{"n": 9, "tipo": "x"}, {"n": 2, "tipo": "boh",
                                                                                              "problemi": ["strana"]}]}, 3)
    assert a["targa"] == {"testo": TARGA, "confidenza": 0.95, "foto": 0}
    assert [f["tipo"] for f in a["foto"]] == ["posteriore", "tre_quarti_anteriore", "altro"]
    assert a["foto"][2]["problemi"] == [] and a["foto"][0]["targa_box"] == [0.4, 0.6, 0.6, 0.7]
    assert GI.normalizza_analisi({"targa": {"testo": "AB12", "confidenza": 0.99}}, 1)["targa"]["testo"] is None
    assert GI.normalizza_analisi("non json", 2)["foto"][1]["tipo"] == "altro"


def test_una_sola_chiamata_ai_per_tutte_le_foto_e_ordine_consigliato():
    ai = AIFinta(visione=VISIONE)
    with ganci(chiedi=ai):
        a = GI.analizza_foto([_jpeg() for _ in range(3)])
    assert len(ai.chiamate) == 1 and ai.chiamate[0][1] == 3 and a["messaggio"] is None
    assert GI.ordine_consigliato([f["tipo"] for f in a["foto"]], a["ordine"]) == [1, 0, 2]
    av = GI.avvisi_foto(a, 3)
    assert any("almeno 8" in x for x in av) and any("Foto 2: scura" in x for x in av)
    assert any("cruscotto" in x for x in av) and not any("posteriore" in x for x in av)


def test_analisi_senza_ai_non_si_blocca():
    with ganci(disponibile=lambda: False):
        a = GI.analizza_foto([_jpeg()])
    assert a["messaggio"] and "lista" in a["messaggio"] and a["targa"]["testo"] is None


# ------------------------------------------------------------------ targa: cifratura, visura, cache
def test_targa_cifrata_impronta_e_maschera():
    c = VT.cifra("fz 123 ab")
    assert TARGA not in c and VT.decifra(c) == TARGA and VT.cifra(TARGA) != c          # nonce diverso ogni volta
    assert VT.impronta("FZ123AB") == VT.impronta("fz-123-ab") and TARGA not in VT.impronta(TARGA)
    assert VT.maschera(TARGA) == "FZ***AB" and VT.decifra("rotta") is None


def test_visura_openapi_letta_nei_nostri_campi():
    d = VT.da_openapi(VT.FINTE["FZ123AB"])
    assert (d["marca"], d["modello"], d["potenza_kw"], d["potenza_cv"], d["cilindrata_cc"]) == ("Volkswagen", "Golf", 85, 115, 1598)
    assert (d["carburante"], d["cambio"], d["anno"], d["porte"], d["posti"], d["euro"]) == ("diesel", "manuale", 2019, 5, 5, "Euro 6")
    p = VT.da_openapi(VT.FINTE["GA456CD"])
    assert p["carburante"] == "ibrida" and p["cambio"] is None and p["potenza_cv"] == 69
    assert VT.da_openapi({"data": {"CarMake": "", "CarModel": "X"}}) is None
    assert VT.da_openapi({"data": {"CarMake": "Fiat", "CarModel": "Punto", "EngineSize": "1.2"}})["cilindrata_cc"] == 1200


class HttpFinto:
    def __init__(self, status=200, corpo=None):
        self.status, self.corpo, self.richieste = status, corpo, []

    def get(self, url, headers=None, **kw):
        self.richieste.append((url, headers))
        st, corpo = self.status, self.corpo

        class R:
            status_code = st

            def json(self):
                return corpo
        return R()


def test_visura_openapi_indirizzo_token_ed_errori_senza_targa_nei_log():
    http = HttpFinto(corpo=VT.FINTE["FZ123AB"])
    p = VT.OpenapiProvider("tok123", http=http)
    assert p.cerca(TARGA)["modello"] == "Golf"
    assert http.richieste[0] == ("https://automotive.openapi.com/IT-car/FZ123AB",
                                 {"Authorization": "Bearer tok123", "Accept": "application/json"})
    sb = HttpFinto(corpo=VT.FINTE["FZ123AB"])
    VT.OpenapiProvider("test:abc", http=sb).cerca(TARGA)
    assert sb.richieste[0][0].startswith("https://test.automotive.openapi.com/") and sb.richieste[0][1]["Authorization"] == "Bearer abc"
    assert VT.OpenapiProvider("t", http=HttpFinto(404)).cerca(TARGA) is None
    with log_catturati() as reg:
        r = VT.dati_da_targa(TARGA, None, VT.OpenapiProvider("t", http=HttpFinto(402)))
    assert r["motivo"] == "errore" and "credito" in r["messaggio"]
    assert reg.righe and not any(TARGA in x for x in reg.righe) and TARGA not in json.dumps(r)
    assert VT.dati_da_targa("XX", None, VT.FintoProvider())["motivo"] == "targa_non_valida"


def test_visura_senza_chiave_e_provider_dalla_chiave():
    with ganci():
        assert VT.provider_attivo() is None and VT.crea_provider() is None
        assert VT.dati_da_targa(TARGA)["motivo"] == "nessun_provider"
    with ganci(env={"OPENAPI_TOKEN": "abc"}):
        assert VT.provider_attivo() == "openapi"
    with ganci(env={"OPENAPI_TOKEN": "finto"}):
        assert VT.dati_da_targa(TARGA)["dati"]["modello"] == "Golf"


# ------------------------------------------------------------------ foto migliorate
def test_fornitore_foto_dalla_forma_della_chiave():
    assert FA.provider_da_chiave("") == (None, "")
    assert FA.provider_da_chiave("abc123") == ("claid", "abc123")
    assert FA.provider_da_chiave("sk_pr_default_xyz") == ("photoroom", "sk_pr_default_xyz")
    assert FA.provider_da_chiave("sandbox_sk_pr_x")[0] == "photoroom"
    assert FA.provider_da_chiave("photoroom:k1") == ("photoroom", "k1") and FA.provider_da_chiave("claid:k2") == ("claid", "k2")
    assert FA.provider_da_chiave("finto")[0] == "finto"
    with ganci():
        assert FA.provider_attivo() is None


def test_richieste_ai_fornitori_non_ridisegnano_l_auto():
    op = FA.ClaidProvider("k").operazioni(FA.SFONDI["grigio"], 3840)
    assert op["operations"]["background"] == {"remove": {"category": "cars"}, "color": "#CFD1D4"}
    assert "polish" not in json.dumps(op) and "generative" not in json.dumps(op)
    campi = FA.PhotoroomProvider("k").campi(FA.SFONDI["showroom"], 1150)
    assert campi["referenceBox"] == "originalImage" and campi["outputSize"] == "originalImage"
    assert campi["lighting.mode"] == "ai.preserve-hue-and-saturation" and "showroom" in campi["background.prompt"]
    assert campi["background.prompt"].startswith("empty ")                         # il prompt descrive solo l'ambiente
    assert FA.PhotoroomProvider("k").campi(FA.SFONDI["bianco"], 4000).get("background.color") == "F7F7F5"
    assert "difetti" in FA.VINCOLO_ETICO and "L'auto resta com'è" in FA.VINCOLO_ETICO


def test_copri_targa_e_migliora_con_fornitore_finto():
    from PIL import Image
    j = _jpeg((200, 200, 200), 1000, 750)
    coperta = Image.open(io.BytesIO(FA.copri_targa(j, [0.4, 0.6, 0.6, 0.7], "Auto Rossi"))).convert("RGB")
    assert sum(coperta.getpixel((500, 487))) < 200 and sum(coperta.getpixel((50, 50))) > 500
    assert FA.copri_targa(j, [0.1, 0.1, 0.95, 0.9]) == j and FA.copri_targa(j, None) == j     # riquadri non credibili
    p = FA.FintoProvider()
    out = Image.open(io.BytesIO(FA.migliora_foto(j, "scuro", p, [0.4, 0.6, 0.6, 0.7], "Auto Rossi")))
    assert p.chiamate == 1 and max(out.size) == 2000
    try:
        with ganci():
            FA.migliora_foto(j)
        assert False, "senza fornitore deve fallire"
    except FA.Errore:
        pass


# ------------------------------------------------------------------ versione esatta
def test_versione_dalla_targa_tra_i_nostri_confronti():
    b = {"D": [confronto(14000, 0, versione="1.6 TDI 115 CV Business"), confronto(14100, 1, versione="1.6 TDI 115cv Business"),
               confronto(17000, 2, kw=110, versione="2.0 TDI 150 CV Highline"), confronto(15000, 3, kw=110, versione="2.0 TDI DSG")],
         "V": []}
    dati = {**GOLF, "versione": "1.6 TDI 115 CV Business BlueMotion", "cilindrata_cc": 1598, "_da_targa": True}
    cand = GI.candidati_versione(b, dati)
    assert all("2.0" not in c["versione"] for c in cand) and len(cand) == 1 and cand[0]["n"] == 2
    with ganci(disponibile=lambda: False):
        v = GI.scegli_versione(dati, cand)
    assert v["sicura"] is True and v["scelta"].startswith("1.6 TDI 115") and v["da"] == "dati"
    with ganci(disponibile=lambda: False):
        assert GI.scegli_versione({**dati, "_da_targa": False}, cand)["sicura"] is False   # senza targa: da confermare


def test_versione_con_piu_candidati_arbitro_ai_o_da_confermare():
    b = {"D": [confronto(14000, 0, versione="1.6 TDI Business"), confronto(14200, 1, versione="1.6 TDI Highline"),
               confronto(14100, 2, versione="1.6 TDI Comfortline")], "V": []}
    dati = {**GOLF, "versione": "1.6 TDI", "_da_targa": True}
    cand = GI.candidati_versione(b, dati)
    assert len(cand) == 3
    ai = AIFinta(versione={"indice": 1, "confidenza": 0.9})
    with ganci(chiedi=ai):
        v = GI.scegli_versione(dati, cand)
    assert ai.chiamate[0][0] == "gestionale_inserimento_versione" and v["scelta"] == cand[1]["versione"]
    assert v["sicura"] is True and v["da"] == "ai" and len(v["alternative"]) == 2
    with ganci(chiedi=AIFinta(versione={"indice": 0, "confidenza": 0.5})):
        assert GI.scegli_versione(dati, cand)["sicura"] is False
    with ganci(disponibile=lambda: False):
        v = GI.scegli_versione(dati, cand)
    assert v["sicura"] is False and v["alternative"] and "confermare" in v["testo"]
    assert GI.scegli_versione({**GOLF, "versione": None}, [])["scelta"] is None


# ------------------------------------------------------------------ km e prezzo
def test_km_tipici_mai_un_valore_solo_un_aiuto():
    k = GI.km_tipici(2021, None, OGGI)
    assert k["fonte"] == "media" and k["testo"].startswith("tipico per quest'età: ") and k["min"] < k["max"]
    b = {"D": [confronto(10000, i, anno=2019, km=60000 + i * 5000) for i in range(9)], "V": []}
    k = GI.km_tipici(2019, b, OGGI)
    assert k == {"min": 70000, "max": 95000, "fonte": "confronti", "testo": "tipico per quest'età: 70-95.000 km"}
    assert GI.km_tipici(None) is None


def test_prezzo_consigliato_mai_sopra_la_mediana():
    import random
    rnd = random.Random(28)
    for _ in range(40):
        prezzi = [rnd.randint(9000, 16000) for _ in range(rnd.randint(5, 14))]
        p = GI.prezzo_consigliato(GOLF, 80000, base(prezzi), VB, OGGI)
        if p["stato"] != "ok":
            continue
        assert p["consigliato"] <= p["mercato"] <= statistics.median(prezzi), (prezzi, p)
        assert p["consigliato"] % 100 == 0 and p["fasce"]["veloce_fino"] < p["consigliato"] <= p["fasce"]["alto_oltre"]
    p = GI.prezzo_consigliato(GOLF, 80000, base([13000, 13200, 13400, 13500, 13600, 39000]), VB, OGGI)
    assert p["stato"] == "ok" and p["consigliato"] <= 13500 and p["confronti"] >= 5    # un annuncio fuori scala non alza
    assert GI.fascia(p["fasce"]["veloce_fino"], p) == "veloce" and GI.fascia(p["consigliato"], p) == "in_linea"
    assert GI.fascia(p["fasce"]["alto_oltre"] + 100, p) == "alto"


def test_nessun_prezzo_con_pochi_confronti_o_senza_km():
    p = GI.prezzo_consigliato(GOLF, 80000, base([13000, 13500, 14000]), VB, OGGI)
    assert p["stato"] == "dati_insufficienti" and "consigliato" not in p and "non inventiamo" in p["testo"]
    assert GI.prezzo_consigliato(GOLF, 80000, None, VB, OGGI)["stato"] == "dati_insufficienti"
    assert GI.prezzo_consigliato(GOLF, None, base([13000] * 8), VB, OGGI)["stato"] == "servono_km"
    lontane = {"D": [confronto(9000, i, anno=2012, km=220000) for i in range(8)], "V": []}
    assert GI.prezzo_consigliato(GOLF, 80000, lontane, VB, OGGI)["stato"] == "dati_insufficienti"
    assert GI.prezzo_consigliato({**GOLF, "carburante": None}, 80000, base([13000] * 8))["stato"] == "dati_insufficienti"


# ------------------------------------------------------------------ testi
def test_testi_senza_targa_e_con_i_difetti():
    ai = AIFinta(testi={k: {"titolo": f"Golf {TARGA}", "descrizione": "Targa FZ 123 AB. Bella auto."} for k in ("it", "de", "en")})
    with ganci(chiedi=ai):
        t = GI.scrivi_testi(GOLF, 80000, ["Clima"], None, ["Graffio sul paraurti"], TARGA)
    assert t["da"] == "ai" and all(TARGA not in json.dumps(t[k]) and "FZ 123 AB" not in json.dumps(t[k]) for k in ("it", "de", "en"))
    inviati = ai.chiamate[0][2]
    assert TARGA not in inviati and "Graffio sul paraurti" in inviati and "prezzo" not in json.loads(inviati.split(": ", 1)[1])
    with ganci(disponibile=lambda: False):
        m = GI.scrivi_testi(GOLF, 80000, ["Clima"], "Tagliandi in sede", ["Graffio sul paraurti"], TARGA)
    assert m["da"] == "modello" and "Segni d'uso: Graffio sul paraurti" in m["it"]["descrizione"]
    assert "Gebrauchsspuren" in m["de"]["descrizione"] and "Signs of use" in m["en"]["descrizione"]
    assert "80.000 km" in m["it"]["descrizione"] and "Tagliandi in sede" in m["it"]["descrizione"]
    assert GI.togli_targa("auto ab-123-cd ok", None) == "auto ok"


def test_nomi_marche_e_carrozzerie():
    assert GI.nome_marca("VOLKSWAGEN") == "Volkswagen" and GI.nome_marca("vw") == "Volkswagen"
    assert GI.nome_marca("bmw") == "BMW" and GI.nome_marca("Mercedes") == "Mercedes-Benz"
    assert GI.nome_modello("GOLF") == "Golf" and GI.nome_modello("X3") == "X3" and GI.nome_modello("classe-a") == "Classe A" and GI.nome_modello("golf") == "Golf"
    assert GI.carrozzeria("Station Wagon") == "station_wagon" and GI.carrozzeria("SUV") == "suv" and GI.carrozzeria("?") is None
    assert any(m["v"] == "Alfa Romeo" for m in GI.marche())


# ------------------------------------------------------------------ API su Postgres vero
_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("gestionale_ins_prova")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT)")
            db.execute("INSERT INTO dealers (name, email) VALUES ('Rossi', 'rossi@example.it'), ('Bianchi', 'b@example.it')")
            pg_vero.migra(db, "066_gestionale.sql", "067_gestionale_canali.sql", "068_gestionale_inserimento.sql", "120_stock_as24.sql")
            pg_vero.migra(db, "068_gestionale_inserimento.sql", "120_stock_as24.sql")          # idempotente
            pg_vero.migra(db, "070_gestionale_comprata.sql", "120_stock_as24.sql")             # 29/11: comprata_a, rivendita_consigliata
            pg_vero.migra(db, "068_gestionale_inserimento.sql", "070_gestionale_comprata.sql", "071_gestionale_annunci_rata.sql", "072_gestionale_pratica.sql", "073_foto_risparmio.sql", "120_stock_as24.sql")   # 29/11 unione: tutte le migrazioni del gestionale (idempotenti)
        _PG["db"] = db
    return _PG["db"]


@contextlib.contextmanager
def ambiente(chi=1, accesso=True, base_finta=None):
    db = _db()
    prima = (A.connect, A.current_user, GI._in_sottofondo, G._base_gruppo)
    A.connect = lambda: db
    if accesso:
        A.current_user = lambda r, admin=False: {"id": chi, "role": "commerciante"}
    GI._in_sottofondo = lambda fn, *a: fn(*a)                       # il lavoro "in sottofondo" subito, nel test
    G._base_gruppo = base_finta or (lambda conn, mk, md, fu, z: base([13000, 13200, 13400, 13500, 13600, 13800, 14000]))
    try:
        yield TestClient(Starlette(routes=list(G.ROTTE), exception_handlers={A.HTTPError: A.http_error})), db
    finally:
        A.connect, A.current_user, GI._in_sottofondo, G._base_gruppo = prima


def _pulisci(db):
    for t in ("gestionale_inserimenti", "gestionale_auto", "gestionale_saloni", "gestionale_uso", "gestionale_visure",
              "gestionale_loghi"):
        db.execute(f"DELETE FROM {t}")


def _bozza_con_foto(c, n=3):
    ins = c.post("/api/gestionale/inserimento", json={}).json()
    for i in range(n):
        r = c.post(f"/api/gestionale/inserimento/{ins['id']}/foto", json={"foto": _data_url((100 + i * 30, 90, 80))})
        assert r.status_code == 201, r.text
    return ins["id"]


def test_api_flusso_completo_targa_mai_in_pubblico():
    if _db() is None:
        return
    visura = VT.FintoProvider()
    ai = AIFinta(visione=VISIONE, testi={k: {"titolo": f"VW Golf {TARGA}", "descrizione": f"Ottima. Targa {TARGA}."}
                                         for k in ("it", "de", "en")})
    with ganci(chiedi=ai, visura=visura, foto=FA.FintoProvider()), ambiente() as (c, db), log_catturati() as reg:
        _pulisci(db)
        c.put("/api/gestionale/salone", json={"nome": "Auto Rossi", "provincia": "MB", "codice_negozio": "R1"})
        ins = _bozza_con_foto(c)
        st = c.get(f"/api/gestionale/inserimento/{ins}").json()
        assert len(st["foto"]) == 3 and st["possibilita"] == {"ai": True, "visura": "finto", "foto_ai": "finto"}
        assert c.post(f"/api/gestionale/inserimento/{ins}/analizza").status_code == 202
        st = c.get(f"/api/gestionale/inserimento/{ins}").json()
        assert st["analisi"]["stato"] == "fatta" and [f["tipo"] for f in st["foto"]] == ["tre_quarti_anteriore", "posteriore", "interni"]
        assert st["targa"]["testo"] == TARGA and st["targa"]["da"] == "foto" and st["analisi"]["visura"]["ok"]
        cm = st["campi"]
        assert (cm["marca"]["v"], cm["marca"]["da"], cm["potenza_kw"]["v"], cm["potenza_kw"]["da"]) == ("Volkswagen", "targa", 85, "targa")
        assert cm["colore"] == {"v": "Grigio metallizzato", "da": "foto", "controlla": False}
        assert st["versione"]["sicura"] is True and st["versione"]["scelta"].startswith("1.6 TDI")
        assert st["km"] is None and st["km_tipici"]["testo"].startswith("tipico") and st["prezzo"] is None
        assert any("scura" in a for a in st["analisi"]["avvisi"])
        assert len([x for x in ai.chiamate if x[0] == "gestionale_inserimento_foto"]) == 1 and visura.chiamate == 1
        # km obbligatori: niente salvataggio né prezzo senza
        r = c.post(f"/api/gestionale/inserimento/{ins}/salva", json={"prezzo": 13000})
        assert r.status_code == 400 and "km" in r.json()["error"]
        assert c.post(f"/api/gestionale/inserimento/{ins}/prezzo", json={}).status_code == 400
        p = c.post(f"/api/gestionale/inserimento/{ins}/prezzo", json={"km": "80.000"}).json()["prezzo"]
        assert p["stato"] == "ok" and p["consigliato"] <= 13500 and p["confronti"] == 7
        # foto migliorate in coda (fornitore finto), prima/dopo, scelta
        r = c.post(f"/api/gestionale/inserimento/{ins}/migliora", json={"sfondo": "grigio"})
        assert r.status_code == 202 and r.json()["in_coda"] == 2                       # solo le esterne
        st = c.get(f"/api/gestionale/inserimento/{ins}").json()
        est = [f for f in st["foto"] if f["esterna"]]
        assert all(f["migliora_stato"] == "fatta" and f["url_migliorata"] and f["scelta"] == "migliorata" for f in est), est
        assert st["foto"][2]["migliora_stato"] == "no" and st["opzioni"]["sfondo"] == "grigio"
        assert c.get(est[0]["url_migliorata"]).status_code == 200 and c.get(est[0]["url"]).status_code == 200
        assert c.get(est[0]["url"].replace("s=", "s=0")).status_code == 404               # senza firma giusta niente foto
        st = c.put(f"/api/gestionale/inserimento/foto/{est[1]['id']}", json={"scelta": "originale"}).json()
        assert [f["scelta"] for f in st["foto"] if f["esterna"]] == ["migliorata", "originale"]
        t = c.post(f"/api/gestionale/inserimento/{ins}/testi", json={"dotazioni": ["Navigatore"]}).json()["testi"]
        assert t["da"] == "ai" and TARGA not in json.dumps(t)
        r = c.post(f"/api/gestionale/inserimento/{ins}/salva", json={"km": "80.000", "prezzo": 13400, "testi": t,
                                                                     "dotazioni": ["Navigatore"], "note": "Tagliandata"})
        assert r.status_code == 201, r.text
        a = r.json()["auto"]
        assert (a["marca"], a["modello"], a["km"], a["prezzo"], a["targa"], a["stato"]) == ("Volkswagen", "Golf", 80000, 13400, TARGA, "in_vendita")
        assert len(a["foto"]) == 3 and a["mercato"]["consiglio"] == "in_linea" and r.json()["fascia"] == "in_linea"
        riga = db.execute("SELECT carrozzeria, cilindrata_cc, euro, provenienza, testi_lingue, inserimento_id FROM gestionale_auto "
                          "WHERE id=%s", (a["id"],)).fetchone()
        assert riga["cilindrata_cc"] == 1598 and riga["provenienza"]["marca"] == "targa" and riga["inserimento_id"] == ins
        assert set(riga["testi_lingue"]) == {"de", "en"}
        # la bozza è chiusa e svuotata: niente targa cifrata, niente foto doppie
        b = db.execute("SELECT stato, targa_cifrata, auto_id FROM gestionale_inserimenti WHERE id=%s", (ins,)).fetchone()
        assert b["stato"] == "salvato" and b["targa_cifrata"] is None and b["auto_id"] == a["id"]
        assert db.execute("SELECT count(*) AS n FROM gestionale_inserimento_foto WHERE inserimento_id=%s AND "
                          "(contenuto IS NOT NULL OR migliorata IS NOT NULL)", (ins,)).fetchone()["n"] == 0
        assert c.post(f"/api/gestionale/inserimento/{ins}/salva", json={"km": 1}).status_code == 409
        # targa MAI in pubblico: mini-sito, scheda, feed, esportazioni standard, testi
        db.execute("UPDATE gestionale_auto SET telaio='WVWZZZ1KZAW000001' WHERE id=%s", (a["id"],))  # 29/11: VIN per il feed Google
        uscite = [c.get("/salone/auto-rossi").text, c.get(f"/salone/auto-rossi/auto/{a['id']}").text,
                  c.get("/feed/google/auto-rossi.xml").text, c.get("/api/gestionale/esporta.csv").text,
                  c.get("/api/gestionale/esporta.xml").text]
        assert "Golf" in uscite[0] and "Golf" in uscite[2]
        assert not any(TARGA in u or "FZ 123 AB" in u for u in uscite)
        assert TARGA not in (a["testo_annuncio"] or "") + (a["titolo_annuncio"] or "")
        # né nel database in chiaro (fuori dalla colonna riservata), né nella cache delle visure, né nei log
        for tab in ("gestionale_inserimenti", "gestionale_visure", "gestionale_inserimento_foto"):
            righe = db.execute(f"SELECT * FROM {tab}").fetchall()
            assert TARGA not in json.dumps(righe, default=str), tab
        assert not any(TARGA in x or "FZ 123 AB" in x for x in reg.righe), [x for x in reg.righe if TARGA in x]
        # la visura della stessa targa non si paga due volte
        assert VT.dati_da_targa(TARGA, db, visura)["da_cache"] is True and visura.chiamate == 1


def test_api_senza_chiavi_esterne_scelta_a_mano():
    if _db() is None:
        return
    with ganci(disponibile=lambda: False), ambiente() as (c, db):
        _pulisci(db)
        ins = _bozza_con_foto(c, 2)
        st = c.get(f"/api/gestionale/inserimento/{ins}").json()
        assert st["possibilita"] == {"ai": False, "visura": None, "foto_ai": None}
        c.post(f"/api/gestionale/inserimento/{ins}/analizza")
        st = c.get(f"/api/gestionale/inserimento/{ins}").json()
        assert st["analisi"]["stato"] == "fatta" and "lista" in st["analisi"]["messaggio"] and st["targa"]["testo"] is None
        assert c.post(f"/api/gestionale/inserimento/{ins}/migliora", json={}).status_code == 404    # niente pulsante
        assert "Volkswagen" in c.get("/api/gestionale/inserimento/catalogo").json()["marche"]
        st = c.put(f"/api/gestionale/inserimento/{ins}", json={"campi": {"marca": "vw", "modello": "Golf",
                                                                        "carburante": "diesel", "anno": "2019",
                                                                        "potenza_kw": "85", "cambio": "manuale"}}).json()
        assert st["campi"]["marca"] == {"v": "Volkswagen", "da": "mano", "controlla": False}
        assert st["versione"]["scelta"] and st["versione"]["sicura"] is False                   # dai confronti, da confermare
        st = c.put(f"/api/gestionale/inserimento/{ins}", json={"versione": "1.6 TDI 115 CV Business"}).json()
        assert st["versione"]["sicura"] is True and st["campi"]["versione"]["da"] == "mano"
        r = c.put(f"/api/gestionale/inserimento/{ins}", json={"targa": "fz123ab"}).json()
        assert r["targa"]["da"] == "mano" and r["analisi"]["visura"]["motivo"] == "nessun_provider"
        assert c.put(f"/api/gestionale/inserimento/{ins}", json={"targa": "123"}).status_code == 400
        assert c.put(f"/api/gestionale/inserimento/{ins}", json={"campi": {"carburante": "vapore"}}).status_code == 400
        p = c.post(f"/api/gestionale/inserimento/{ins}/prezzo", json={"km": 80000}).json()["prezzo"]
        assert p["stato"] == "ok"
        t = c.post(f"/api/gestionale/inserimento/{ins}/testi", json={}).json()["testi"]
        assert t["da"] == "modello" and t["de"]["descrizione"]
        r = c.post(f"/api/gestionale/inserimento/{ins}/salva", json={"km": 80000, "prezzo": p["consigliato"]})
        assert r.status_code == 201 and r.json()["auto"]["targa"] == TARGA and len(r.json()["auto"]["foto"]) == 2


def test_api_pochi_confronti_nessun_prezzo_e_bozze_separate():
    if _db() is None:
        return
    with ganci(disponibile=lambda: False), ambiente(base_finta=lambda *a: base([13000, 14000])) as (c, db):
        _pulisci(db)
        ins = _bozza_con_foto(c, 1)
        c.put(f"/api/gestionale/inserimento/{ins}", json={"campi": {"marca": "Fiat", "modello": "Panda",
                                                                    "carburante": "benzina", "anno": 2020}})
        p = c.post(f"/api/gestionale/inserimento/{ins}/prezzo", json={"km": 50000}).json()["prezzo"]
        assert p["stato"] == "dati_insufficienti" and "consigliato" not in p
        assert c.post("/api/gestionale/inserimento", json={}).json()["id"] == ins                # si riprende la bozza
    with ganci(disponibile=lambda: False), ambiente(chi=2) as (c, db):
        assert c.get(f"/api/gestionale/inserimento/{ins}").status_code == 404                     # non è sua
        assert c.post(f"/api/gestionale/inserimento/{ins}/foto", json={"foto": _data_url()}).status_code == 404
    with ambiente(accesso=False) as (c, db):
        assert c.post("/api/gestionale/inserimento", json={}).status_code == 401


def test_migrazione_068_solo_aggiunte():
    sql = open(os.path.join(os.path.dirname(__file__), "..", "db", "migrations", "068_gestionale_inserimento.sql")).read().lower()
    assert "drop " not in sql and "alter column" not in sql and "delete from" not in sql
    assert "targa_cifrata" in sql and "targa text" not in sql.split("gestionale_inserimenti")[1].split(");")[0]
