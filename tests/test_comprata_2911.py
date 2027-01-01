"""29/11 (cliente, 00:07): tre richieste sul gestionale.

A) "L'ho comprata" dal sito: POST /api/gestionale/da_sito/<id> (web/gestionale_comprata.py) mette l'auto del sito
   nello stock del commerciante come bozza già compilata, una sola volta, senza dati del privato nei testi, solo per
   chi la vede sul sito (abbonamento, visibilità), separata tra commercianti.
B) doppio controllo prima del "togli ovunque" automatico (gestionale_canali._giro_canali): sparito una volta = solo
   sospetto; ancora sparito almeno 30 minuti dopo = coda; riapparso = annullato; dall'estensione = subito.
C) prezzo giusto del gestionale e prezzo consigliato dell'inserimento con il mercato per zona del sito
   (valore_base.catena_zone), stesse garanzie, interruttore automatismi "mercato_zona".
Le API girano su un Postgres vero temporaneo (tests/pg_vero), come in test_gestionale."""
import json
import os

from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder.pricing import valore_base as VBM
from dealfinder.web import app as A
from dealfinder.web import foto as F
from dealfinder.web import gestionale as G
from dealfinder.web import gestionale_canali as GC
from dealfinder.web import gestionale_comprata as GCO
from dealfinder.web import gestionale_inserimento as GIN
from dealfinder.web import gestionale_uscite as U
from tests.test_gestionale import NUOVA, OGGI, VB, _png, base

_PG: dict = {}
TEL = "333 123 4567"
TARGA = "AB123CD"
LINK = "https://www.subito.it/auto/golf-vendo-privato-milano-12345.htm"
NOME = "Mario Bianchi"


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("comprata_2911")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT)")
            db.execute("INSERT INTO dealers (name, email) VALUES ('Rossi', 'r@example.it'), ('Bianchi', 'b@example.it'), "
                       "('Verdi', 'v@example.it')")
            db.execute("CREATE TABLE listings (id BIGINT PRIMARY KEY, source TEXT, url TEXT, title TEXT, description TEXT, "
                       "make TEXT, model TEXT, version_raw TEXT, year INT, mileage_km INT, fuel TEXT, gearbox TEXT, "
                       "power_kw REAL, province TEXT, price_eur INT, status TEXT DEFAULT 'attivo', dati_auto JSONB)")
            db.execute("CREATE TABLE listing_photos (listing_id BIGINT, position INT, source_url TEXT)")
            db.execute("CREATE TABLE photo_cache (listing_id BIGINT, position INT, content BYTEA, "
                       "saved_at TIMESTAMPTZ NOT NULL DEFAULT now(), PRIMARY KEY (listing_id, position))")
            db.execute("CREATE TABLE dealer_feedback (id BIGSERIAL PRIMARY KEY, listing_id BIGINT, dealer_id BIGINT, "
                       "status TEXT, reason TEXT, bought_eur INT, sold_eur INT, days_to_sell INT, "
                       "at TIMESTAMPTZ NOT NULL DEFAULT now())")
            for m in ("066_gestionale.sql", "067_gestionale_canali.sql", "068_gestionale_inserimento.sql", "070_gestionale_comprata.sql", "071_gestionale_annunci_rata.sql", "072_gestionale_pratica.sql", "073_foto_risparmio.sql",
                      "070_gestionale_comprata.sql", "120_stock_as24.sql"):                    # idempotente: due volte senza errori
                pg_vero.migra(db, m)
        _PG["db"] = db
    return _PG["db"]


def _jpg(colore=(30, 90, 160)) -> bytes:
    import io
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", (640, 480), colore).save(out, "JPEG")
    return out.getvalue()


PV_BUONO = {"M": 14230, "R": 13600, "R_finale": 13480, "n": 9, "M_fonte": "commercianti", "categoria": "opportunita",
            "margine": 1650}


def _sul_sito(lid=501, prezzo=11500, pv=None):
    """Elemento dell'elenco del sito (come app._elenco_per)."""
    return {"id": lid, "marca": "Volkswagen", "modello": "Golf", "anno": 2018, "km": 98000, "prezzo": prezzo,
            "mercato": 14230, "pv": dict(PV_BUONO if pv is None else pv), "n_foto": 3}


def _listing(db, lid=501, prezzo=11500):
    db.execute("DELETE FROM listings WHERE id=%s", (lid,))
    db.execute("DELETE FROM listing_photos WHERE listing_id=%s", (lid,))
    db.execute("DELETE FROM photo_cache WHERE listing_id=%s", (lid,))
    dati = {"pagina": {"colore": "Grigio scuro", "carrozzeria": "Berlina", "porte": 5, "posti": 5,
                       "optional": ["Clima automatico", f"Chiamate {TEL}", "Sensori di parcheggio"]}}
    db.execute("INSERT INTO listings (id, source, url, title, description, make, model, version_raw, year, mileage_km, "
               "fuel, gearbox, power_kw, province, price_eur, dati_auto) VALUES (%s,'subito',%s,%s,%s,'volkswagen','golf',"
               "%s,2018,98000,'diesel','Manuale',85,'MI',%s,%s::jsonb)",
               (lid, LINK, f"Golf vendo {NOME}", f"Vendo Golf, chiamare {NOME} al {TEL}, targa {TARGA}. {LINK}",
                f"1.6 TDI Business {TEL} {TARGA} www.esempio.it/golf", prezzo, json.dumps(dati)))
    for i in range(3):
        db.execute("INSERT INTO listing_photos (listing_id, position, source_url) VALUES (%s,%s,%s)",
                   (lid, i, f"https://images.sbito.it/api/v1/sbt-ads-images-pro/images/ab/foto{i}.jpg"))
    for i in range(2):                                     # due foto già salvate dal sito, la terza no
        db.execute("INSERT INTO photo_cache (listing_id, position, content) VALUES (%s,%s,%s)", (lid, i, _jpg()))


class _Ambiente:
    """Client del gestionale sul database di prova, come il commerciante `chi` (abbonato se `abbonato`), che sul sito
    vede le auto `elenco`. Il sottofondo (foto) gira subito, con uno scaricamento finto."""
    def __init__(self, chi=1, elenco=(), abbonato=True):
        self.chi, self.elenco, self.abbonato = chi, list(elenco), abbonato
        self.scaricate = []

    def __enter__(self):
        db = _db()
        self.prima = (A.connect, A.current_user, A.richiede, A._elenco_per, G._in_sottofondo, G.scrivi_annuncio, F.download)
        A.connect = lambda: db
        A.current_user = lambda r, admin=False: {"id": self.chi, "role": "commerciante"}

        def richiede(r, permesso):
            if not self.abbonato:
                A.err(402, "Per vedere le auto serve l'abbonamento")
            return {"id": self.chi, "role": "commerciante"}
        A.richiede = richiede
        A._elenco_per = lambda dealer_id, admin=False: [dict(x) for x in self.elenco] if dealer_id == self.chi else []
        G._in_sottofondo = lambda fn, *a: fn(*a)
        F.download = lambda src, http=None: self.scaricate.append(src) or _jpg((200, 10, 10))
        # l'AI che scrive il testo "sbaglia" e ci mette telefono, targa e link: devono sparire lo stesso
        G.scrivi_annuncio = lambda a, chiedi=None, disponibile=None: {
            "titolo": f"{a['marca']} {a['modello']} {TARGA}",
            "descrizione": f"{a['marca']} {a['modello']} {a.get('versione') or ''}.\nInfo al {TEL} o su {LINK}\n"
                           "Visibile in salone su appuntamento.", "scritto_da": "ai"}
        app = Starlette(routes=list(G.ROTTE) + list(GC.ROTTE), exception_handlers={A.HTTPError: A.http_error})
        return TestClient(app), db

    def __exit__(self, *a):
        (A.connect, A.current_user, A.richiede, A._elenco_per, G._in_sottofondo, G.scrivi_annuncio,
         F.download) = self.prima
        return False


def _pulisci(db):
    for t in ("gestionale_auto", "gestionale_saloni", "gestionale_uso", "dealer_feedback"):
        db.execute(f"DELETE FROM {t}")


def _senza_privato(testo: str):
    t = str(testo).upper().replace(" ", "").replace("-", "").replace(".", "")
    assert "3331234567" not in t and TARGA not in t, testo
    assert "SUBITOIT" not in t and "ESEMPIOIT" not in t and "MARIO" not in t and "BIANCHI" not in t, testo


# ------------------------------------------------------------------ A) "L'ho comprata"
def test_importazione_bozza_compilata_con_foto_e_margine():
    if _db() is None:
        return
    with _Ambiente(elenco=[_sul_sito()]) as (c, db):
        _pulisci(db)
        _listing(db)
        r = c.post("/api/gestionale/da_sito/501", json={})
        assert r.status_code == 201, r.text
        out = r.json()
        assert out["gia"] is False and out["link"] == f"/gestionale#auto={out['auto_id']}"
        a = next(x for x in c.get("/api/gestionale").json()["auto"] if x["id"] == out["auto_id"])
        assert a["stato"] == "bozza" and a["da_sito"] is True and a["origine"] == "skovo"
        assert (a["marca"], a["modello"], a["anno"], a["km"], a["carburante"], a["cambio"], a["potenza_kw"]) == \
            ("Volkswagen", "Golf", 2018, 98000, "diesel", "manuale", 85)
        assert a["versione"].startswith("1.6 TDI Business") and a["colore"] == "Grigio scuro"
        assert a["carrozzeria"] == "berlina" and (a["porte"], a["posti"]) == (5, 5)
        assert "Clima automatico" in a["dotazioni"] and "Sensori di parcheggio" in a["dotazioni"]
        # comprata a = prezzo dell'annuncio; rivendita = la "Rivendita" della scheda del sito (R_finale); guadagno Y - X
        assert a["comprata_a"] == 11500 and a["prezzo"] == 13480
        assert a["margine"] == {"comprata_a": 11500, "rivendita": 13480, "da": "sito", "guadagno": 1980}
        # foto: le due salvate dal sito subito, la terza scaricata in sottofondo
        assert len(a["foto"]) == 3
        for f in a["foto"]:
            assert c.get(f["url"]).status_code == 200
        # testo come nel gestionale, già scritto
        assert a["titolo_annuncio"] and a["testo_annuncio"] and a["testo_da"] == "ai"
        # "comprata da te": la riga di "Com'è andata? → Comprata" con il prezzo
        fb = db.execute("SELECT dealer_id, status, bought_eur FROM dealer_feedback WHERE listing_id=501").fetchall()
        assert [(x["dealer_id"], x["status"], x["bought_eur"]) for x in fb] == [(1, "comprata", 11500)]
        # il link dell'annuncio del privato resta nel database ma non esce dall'API
        assert a["origine_url"] is None
        assert db.execute("SELECT origine_url FROM gestionale_auto WHERE id=%s", (a["id"],)).fetchone()["origine_url"] == LINK
        # "comprata a" modificabile; il guadagno si rifà
        a2 = c.put(f"/api/gestionale/auto/{a['id']}", json={"comprata_a": "10.900"}).json()["auto"]
        assert a2["margine"]["guadagno"] == 2580
        # "Controlla e pubblica": la bozza passa in vendita
        assert c.put(f"/api/gestionale/auto/{a['id']}", json={"stato": "in_vendita"}).json()["auto"]["stato"] == "in_vendita"


def test_comprata_a_dal_tasto_e_pochi_confronti_nessun_numero():
    if _db() is None:
        return
    pochi = {"M": 14230, "R": 13500, "n": 3, "M_fonte": "commercianti"}
    ripiego = {"M": 14230, "R": 13500, "n": 12, "M_fonte": "ripiego", "stima_ripiego": {"livello": "largo"}}
    with _Ambiente(elenco=[_sul_sito(601, pv=pochi), _sul_sito(602, pv=ripiego)]) as (c, db):
        _pulisci(db)
        _listing(db, 601)
        _listing(db, 602)
        a1 = c.post("/api/gestionale/da_sito/601", json={"comprata_a": 10800}).json()["auto_id"]
        a2 = c.post("/api/gestionale/da_sito/602", json={}).json()["auto_id"]
        auto_ = {x["id"]: x for x in c.get("/api/gestionale").json()["auto"]}
        for aid in (a1, a2):
            m = auto_[aid]["margine"]
            assert auto_[aid]["prezzo"] is None and m["rivendita"] is None and m["guadagno"] is None
        assert auto_[a1]["comprata_a"] == 10800
        assert c.post("/api/gestionale/da_sito/603", json={"comprata_a": 5}).status_code in (400, 404)


def test_rivendita_consigliata_e_la_rivendita_del_sito_mai_gonfiata():
    """Coordinatore 29/11: la rivendita consigliata è la "Rivendita" della scheda (app.js numeri: R_finale, se no R),
    mai sopra il mercato M, nessun numero senza valore prudente o con pochi confronti."""
    riv = GCO.rivendita_consigliata
    pv = {"M": 14230, "n": 9, "M_fonte": "commercianti"}
    assert riv({"pv": {**pv, "R": 13600, "R_finale": 13480}}) == 13480
    assert riv({"pv": {**pv, "R": 13600}}) == 13600
    assert riv({"pv": json.dumps({**pv, "R": 13600})}) == 13600
    assert riv({"pv": {**pv, "R": 15000}}) == 14230                                  # mai sopra il mercato
    assert riv({"pv": pv}) is None                                                     # senza R: nessun numero
    assert riv({"pv": {**pv, "R": 13600, "n": 4}}) is None                             # pochi confronti
    assert riv({"pv": {**pv, "R": 13600, "M_fonte": None}}) is None                    # non prudente
    assert riv({"pv": {**pv, "R": 13600, "pochi_confronti": True}}) is None
    assert riv({}) is None


def test_una_sola_volta_per_auto_e_commerciante():
    if _db() is None:
        return
    with _Ambiente(elenco=[_sul_sito()]) as (c, db):
        _pulisci(db)
        _listing(db)
        prima = c.post("/api/gestionale/da_sito/501", json={}).json()
        dopo = c.post("/api/gestionale/da_sito/501", json={"comprata_a": 9000})
        assert dopo.status_code == 200 and dopo.json() == {**prima, "gia": True}
        assert db.execute("SELECT count(*) AS n FROM gestionale_auto WHERE dealer_id=1").fetchone()["n"] == 1
        assert db.execute("SELECT count(*) AS n FROM dealer_feedback").fetchone()["n"] == 1
    # se l'aveva già importata la riapre anche quando l'auto non è più sul sito
    with _Ambiente(elenco=[]) as (c, db):
        r = c.post("/api/gestionale/da_sito/501", json={})
        assert r.status_code == 200 and r.json()["auto_id"] == prima["auto_id"]


def test_niente_dati_del_privato_nei_testi_ne_nelle_uscite():
    if _db() is None:
        return
    with _Ambiente(elenco=[_sul_sito()]) as (c, db):
        _pulisci(db)
        _listing(db)
        assert c.put("/api/gestionale/salone", json={"nome": "Auto Rossi", "comune": "Monza", "provincia": "MB"}).status_code == 200
        aid = c.post("/api/gestionale/da_sito/501", json={}).json()["auto_id"]
        a = next(x for x in c.get("/api/gestionale").json()["auto"] if x["id"] == aid)
        for k in ("titolo", "titolo_annuncio", "testo_annuncio", "versione", "colore"):
            _senza_privato(a[k] or "")
        for d in a["dotazioni"]:
            _senza_privato(d)
        assert a["descrizione"] is None and a["targa"] is None
        # anche l'API intera (niente descrizione del privato, niente link)
        _senza_privato(json.dumps(a, ensure_ascii=False))
        # e le uscite pubbliche dopo la messa in vendita
        c.put(f"/api/gestionale/auto/{aid}", json={"stato": "in_vendita", "prezzo": 13480})
        sal = c.get("/api/gestionale").json()["salone"]
        for u in (f"/salone/{sal['slug']}", f"/salone/{sal['slug']}/auto/{aid}", f"/feed/google/{sal['slug']}.xml"):
            r = c.get(u)
            assert r.status_code == 200, u
            _senza_privato(r.text)
            assert "11500" not in r.text.replace(".", "")          # il prezzo di acquisto non va in pubblico
        sch = c.get(f"/api/gestionale/auto/{aid}/scheda_portale?portali=subito").json()["scheda"]
        _senza_privato(json.dumps({k: sch[k] for k in ("titolo", "descrizione", "versione", "dotazioni")}))
    assert GCO.pulito(f"Golf {TEL} {TARGA} https://x.it/a mail@x.it") == "Golf"


def test_isolamento_tra_commercianti():
    if _db() is None:
        return
    with _Ambiente(chi=1, elenco=[_sul_sito()]) as (c, db):
        _pulisci(db)
        _listing(db)
        a1 = c.post("/api/gestionale/da_sito/501", json={}).json()["auto_id"]
    with _Ambiente(chi=2, elenco=[_sul_sito()]) as (c, db):
        assert all(x["id"] != a1 for x in c.get("/api/gestionale").json()["auto"])   # non vede l'auto dell'altro
        assert c.put(f"/api/gestionale/auto/{a1}", json={"comprata_a": 100}).status_code == 404
        r = c.post("/api/gestionale/da_sito/501", json={"comprata_a": 11000})       # la sua copia, separata
        assert r.status_code == 201 and r.json()["auto_id"] != a1
        assert [x["comprata_a"] for x in c.get("/api/gestionale").json()["auto"]] == [11000]
    with _Ambiente(chi=1, elenco=[_sul_sito()]) as (c, db):
        assert [x["comprata_a"] for x in c.get("/api/gestionale").json()["auto"]] == [11500]
        # l'auto resta sul sito per gli altri: nessuno stato dell'annuncio cambia
        assert db.execute("SELECT status FROM listings WHERE id=501").fetchone()["status"] == "attivo"


def test_auto_non_visibile_404_e_abbonamento():
    if _db() is None:
        return
    with _Ambiente(chi=3, elenco=[]) as (c, db):                  # sul sito non la vede (aperture finite, zona...)
        _pulisci(db)
        _listing(db)
        assert c.post("/api/gestionale/da_sito/501", json={}).status_code == 404
        assert db.execute("SELECT count(*) AS n FROM gestionale_auto").fetchone()["n"] == 0
    with _Ambiente(chi=3, elenco=[_sul_sito(999)]) as (c, db):     # sul sito ma non più nei dati: 404
        assert c.post("/api/gestionale/da_sito/999", json={}).status_code == 404
    with _Ambiente(chi=3, elenco=[_sul_sito()], abbonato=False) as (c, db):
        assert c.post("/api/gestionale/da_sito/501", json={}).status_code == 402
        assert db.execute("SELECT count(*) AS n FROM gestionale_auto").fetchone()["n"] == 0


def test_tasto_l_ho_comprata_nella_scheda_del_sito():
    here = os.path.dirname(os.path.abspath(__file__))
    js = open(os.path.join(here, "..", "dealfinder", "web", "static", "scovo", "app.js")).read()
    assert "L'ho comprata" in js and "/api/gestionale/da_sito/" in js and "/gestionale#auto=" in js
    g = open(os.path.join(here, "..", "dealfinder", "web", "static", "scovo", "gestionale.js")).read()
    assert "Controlla e pubblica" in g and "Guadagno stimato" in g and "Comprata a" in g
    assert any(getattr(r, "path", "") == "/api/gestionale/da_sito/{id:int}" for r in G.ROTTE)


# ------------------------------------------------------------------ B) doppio controllo prima del "togli ovunque"
def _pubblicata(c, db, portali=("subito", "autoscout24", "facebook")):
    db.execute("DELETE FROM gestionale_auto")
    aid = c.post("/api/gestionale/auto", json=NUOVA).json()["auto"]["id"]
    for f in range(3):
        c.post(f"/api/gestionale/auto/{aid}/foto", json={"foto": _png()})
    url = {"subito": "https://www.subito.it/auto/golf-1.htm", "autoscout24": "https://www.autoscout24.it/annunci/golf-1",
           "facebook": "https://www.facebook.com/marketplace/item/1"}
    for p in portali:
        assert c.post(f"/api/gestionale/auto/{aid}/canali", json={"portale": p, "stato": "pubblicato", "url": url[p]}).status_code == 200
    return aid


def _passano(db, minuti):
    """Il tempo passa: ultimo controllo e prima volta "sparito" spostati indietro di `minuti`."""
    db.execute(f"UPDATE gestionale_canali SET controllato_il = controllato_il - interval '{int(minuti)} minutes', "
               f"sospetto_il = sospetto_il - interval '{int(minuti)} minutes'")


def _auto(c):
    return c.get("/api/gestionale").json()["auto"][0]


def test_sparito_una_volta_non_toglie():
    if _db() is None:
        return
    with _Ambiente() as (c, db):
        _pulisci(db)
        _pubblicata(c, db)
        conti = GC.giro_canali(db, controlla=lambda r: "scomparso" if r["portale"] == "autoscout24" else "attivo")
        assert conti["sospetti"] == 1 and conti["in_coda"] == 0 and conti["spariti"] == 0
        a = _auto(c)
        assert not a["togli_in_coda"] and not a["sparita_il"] and a["canali"]["autoscout24"]["stato"] == "pubblicato"
        # un portale che non risponde al secondo giro non conferma nulla: il sospetto resta
        _passano(db, 31)
        GC.giro_canali(db, controlla=lambda r: "errore")
        assert not _auto(c)["togli_in_coda"]
        assert db.execute("SELECT count(*) AS n FROM gestionale_canali WHERE sospetto_il IS NOT NULL").fetchone()["n"] == 1


def test_sparito_due_volte_a_30_minuti_toglie_con_i_10_minuti():
    if _db() is None:
        return
    with _Ambiente() as (c, db):
        _pulisci(db)
        aid = _pubblicata(c, db)
        k = c.get("/api/gestionale").json()["estensione"]["chiave"]
        via = lambda r: "scomparso" if r["portale"] == "autoscout24" else "attivo"   # noqa: E731
        GC.giro_canali(db, controlla=via)
        # secondo controllo troppo presto (controllo forzato, sospetto di 5 minuti fa): ancora niente coda
        db.execute("UPDATE gestionale_canali SET controllato_il = now() - interval '40 minutes', "
                   "sospetto_il = now() - interval '5 minutes' WHERE sospetto_il IS NOT NULL")
        assert GC.giro_canali(db, controlla=via)["in_coda"] == 0 and not _auto(c)["togli_in_coda"]
        _passano(db, 31)
        conti = GC.giro_canali(db, controlla=via)
        assert conti["spariti"] == 1 and conti["in_coda"] == 1
        a = _auto(c)
        assert a["togli_in_coda"] and a["togli_da"] == "autoscout24" and a["togli_tra_min"] == GC.ANNULLA_MIN == 10
        assert c.get(f"/api/gestionale/estensione/coda?k={k}").json()["annunci"] == []    # i 10 minuti per annullare
        db.execute("UPDATE gestionale_auto SET togli_ovunque_dal = now() - interval '11 minutes'")
        coda = c.get(f"/api/gestionale/estensione/coda?k={k}").json()["annunci"]
        assert sorted(x["portale"] for x in coda) == ["facebook", "subito"]
        assert c.post(f"/api/gestionale/auto/{aid}/annulla_togli").status_code == 200       # "Non era venduta"
        assert not _auto(c)["togli_in_coda"]
    js = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dealfinder", "web", "static", "scovo",
                           "gestionale_canali.js")).read()
    assert "sembra venduta su" in js and "la togliamo da tutti tra" in js and "Non era venduta" in js


def test_riappare_annulla_il_sospetto():
    if _db() is None:
        return
    with _Ambiente() as (c, db):
        _pulisci(db)
        _pubblicata(c, db)
        GC.giro_canali(db, controlla=lambda r: "scomparso" if r["portale"] == "autoscout24" else "attivo")
        _passano(db, 31)
        conti = GC.giro_canali(db, controlla=lambda r: "attivo")             # riapparso
        assert conti["riapparsi"] == 1 and conti["in_coda"] == 0
        assert db.execute("SELECT count(*) AS n FROM gestionale_canali WHERE sospetto_il IS NOT NULL").fetchone()["n"] == 0
        # sparito di nuovo: si ricomincia da capo (di nuovo solo sospetto, non coda)
        _passano(db, 31)
        conti = GC.giro_canali(db, controlla=lambda r: "scomparso" if r["portale"] == "autoscout24" else "attivo")
        assert conti["sospetti"] == 1 and conti["in_coda"] == 0 and not _auto(c)["togli_in_coda"]


def test_estensione_tolto_dal_commerciante_resta_immediato():
    if _db() is None:
        return
    with _Ambiente() as (c, db):
        _pulisci(db)
        aid = _pubblicata(c, db, ("subito", "facebook"))
        fb = next(x for x in c.get("/api/gestionale").json()["estensione"]["annunci"] if x["portale"] == "facebook")
        r = c.post(fb["ritorno"], json={"portale": "facebook", "stato": "tolto_sul_portale", "firma": fb["firma"],
                                        "scade": fb["scade"]})
        assert r.status_code == 200
        a = _auto(c)
        assert a["id"] == aid and a["togli_in_coda"] and a["togli_da"] == "facebook" and a["togli_tra_min"] == 10


# ------------------------------------------------------------------ C) mercato per zona nel gestionale
def test_catena_del_salone_come_il_sito():
    assert G.catena({"provincia": "VR"}) == VBM.catena_zone("VR") == ["veneto_trentino", "vicine:VR", "milano"]
    assert G.catena({"provincia": "MI"}) == ["milano"] and G.catena(None) == ["milano"]
    assert G.catena({"provincia": "TO"}) == ["torino"]
    prima = os.environ.get("AUTOMATISMO_MERCATO_ZONA")
    os.environ["AUTOMATISMO_MERCATO_ZONA"] = "0"                     # interruttore spento: solo Milano, come il 28/11
    try:
        assert G.catena({"provincia": "VR"}) == ["milano"]
    finally:
        if prima is None:
            os.environ.pop("AUTOMATISMO_MERCATO_ZONA", None)
        else:
            os.environ["AUTOMATISMO_MERCATO_ZONA"] = prima


def test_prezzo_giusto_prima_zona_con_un_prezzo_mai_sopra_la_mediana():
    a = {"marca": "Volkswagen", "modello": "Golf", "anno": 2019, "km": 80000, "carburante": "diesel",
         "cambio": "manuale", "potenza_kw": 85, "prezzo": 14000}
    veneto = base([12000, 12200, 12300, 12400, 12500, 12600])
    milano = base([15000, 15200, 15300, 15400, 15500, 15600])
    pochi = base([11000, 11200])
    m = G.prezzo_giusto_zone(a, [("veneto_trentino", veneto), ("vicine:VR", milano), ("milano", milano)])
    assert m["zona"] == "veneto_trentino" and m["livello_zona"] == 1 and m["mercato"] <= 12400
    m = G.prezzo_giusto_zone(a, [("veneto_trentino", pochi), ("vicine:VR", veneto), ("milano", milano)])
    assert m["zona"] == "vicine:VR" and m["mercato"] <= 12400
    m = G.prezzo_giusto_zone(a, [("veneto_trentino", pochi), ("vicine:VR", pochi), ("milano", pochi)])
    assert m["zona"] == "milano" and m["mercato"] is None and m["consiglio"] == "dati_insufficienti"
    # una zona sola: identico a prima (nessun campo in più)
    assert G.prezzo_giusto_zone(a, [("milano", milano)]) == U.prezzo_giusto(a, milano)
    # inserimento automatico: stessa catena, stesse garanzie
    v = {"marca": "Volkswagen", "modello": "Golf", "anno": 2019, "carburante": "diesel", "cambio": "manuale",
         "potenza_kw": 85}
    p = GIN.prezzo_consigliato(v, 80000, [("veneto_trentino", pochi), ("vicine:VR", veneto), ("milano", milano)], VB, OGGI)
    assert p["stato"] == "ok" and p["zona"] == "vicine:VR" and p["consigliato"] <= p["mercato"] <= 12400
    p = GIN.prezzo_consigliato(v, 80000, [("veneto_trentino", pochi), ("milano", pochi)], VB, OGGI)
    assert p["stato"] == "dati_insufficienti" and "consigliato" not in p


def test_calcola_prezzi_provincia_lontana_usa_la_sua_zona():
    if _db() is None:
        return
    with _Ambiente() as (c, db):
        _pulisci(db)
        lette = []
        prima = (VBM.carica_zone, G._base_gruppo)

        def carica_zone(conn, make, model, fuel, nomi):
            lette.append(("zone", tuple(nomi)))
            return {"veneto_trentino": base([12000, 12200, 12300, 12400, 12500, 12600]),
                    "vicine:VR": base([13000] * 6), "milano": base([15000, 15200, 15300, 15400, 15500, 15600])}

        def base_gruppo(conn, make, model, fuel, zona):
            lette.append(("una", zona))
            return base([15000, 15200, 15300, 15400, 15500, 15600])
        VBM.carica_zone, G._base_gruppo = carica_zone, base_gruppo
        try:
            assert c.put("/api/gestionale/salone", json={"nome": "Auto Verona", "provincia": "VR"}).status_code == 200
            c.post("/api/gestionale/auto", json=NUOVA)
            assert c.post("/api/gestionale/prezzi", json={}).json()["calcolate"] == 1
            m = c.get("/api/gestionale").json()["auto"][0]["mercato"]
            assert lette == [("zone", ("veneto_trentino", "vicine:VR", "milano"))]       # una lettura per gruppo
            assert m["zona"] == "veneto_trentino" and m["mercato"] <= 12350 and m["consiglio"] == "alto"   # mediana 12.350
            # salone a Milano: una zona sola, come prima
            lette.clear()
            assert c.put("/api/gestionale/salone", json={"nome": "Auto Verona", "provincia": "MI"}).status_code == 200
            c.post("/api/gestionale/prezzi", json={})
            m = c.get("/api/gestionale").json()["auto"][0]["mercato"]
            assert lette == [("una", "milano")] and "zona" not in m and m["mercato"] <= 15350      # mai sopra la mediana
        finally:
            VBM.carica_zone, G._base_gruppo = prima
