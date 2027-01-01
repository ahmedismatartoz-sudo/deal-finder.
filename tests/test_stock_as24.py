"""01/01: la valutazione di AutoScout24 nello stock (numeri veri di una CLA e di una RS Q3 di Gruppo ASC)."""
import json

from dealfinder.web import stock_as24 as AS

FASCE = [(None, 32600, 0), (32601, 36600, 1), (36601, 38900, 2), (38901, 42200, 3), (42201, 45300, 4), (45301, 50800, 5), (50801, None, 6)]


def pagina(prezzo=38950, cat=3, assente=False, desc="RS Q3<br />TAGLIANDI &amp; GARANZIA<br /><strong>dotata di:</strong>"):
    d = {"images": [f"https://prod.pictures.autoscout24.net/listing-images/f{i}.jpg/720x540.webp" for i in range(15)], "description": desc, "createdTimestampWithOffset": "2026-12-03T07:43:43.488Z", "dpvStatistics": {"interaction": 236, "favorites": 9},
         "prices": {"public": {"priceRaw": prezzo, "category": 0 if assente else cat, "isCategoryAbsent": assente, "median": None if assente else 39100,
                               "evaluationRanges": None if assente else [{"minimum": a, "maximum": b, "category": c} for a, b, c in FASCE]}},
         "vehicle": {"bodyColor": "Grigio", "bodyColorOriginal": None, "numberOfDoors": 5, "numberOfSeats": 5, "newDriverSuitable": False, "bodyType": "SUV/Fuoristrada/Pick-up",
                     "environmentEuDirective": {"formatted": "Euro 6"}, "equipment": {"comfort": [{"id": "Climatizzatore automatico"}, {"id": "Navigatore"}], "altro": [{"id": "Navigatore"}]}}}
    return '<script id="__NEXT_DATA__" type="application/json">' + json.dumps({"props": {"pageProps": {"listingDetails": d}}}) + "</script>"


def test_legge_tutto():
    x = AS.leggi_scheda(pagina())
    a, s = x["as24"], x["scheda"]
    assert (a["etichetta"], a["medio"], a["visite"], a["preferiti"], a["online_dal"], a["neopatentati"]) == ("Buon prezzo", 39100, 236, 9, "2026-12-03", False)
    assert s["descrizione"] == "RS Q3\nTAGLIANDI & GARANZIA\ndotata di:" and s["dotazioni"] == ["Climatizzatore automatico", "Navigatore"]
    assert (s["colore"], s["porte"], x["euro"]) == ("Grigio", 5, "Euro 6")


def test_senza_valutazione_non_inventa():
    a = AS.leggi_scheda(pagina(assente=True))["as24"]
    assert "etichetta" not in a and "medio" not in a and a["visite"] == 236
    assert AS.leggi_scheda("<html>niente</html>") is None and AS.per_stock(None, 1000) is None


def test_etichetta_segue_il_prezzo_di_skovo():
    a = AS.leggi_scheda(pagina())["as24"]
    assert (AS.per_stock(a, 38950)["etichetta"], AS.per_stock(a, 38950)["per_ottimo"]) == ("Buon prezzo", 38900)
    o = AS.per_stock(a, 38000)
    assert (o["etichetta"], o["fino_a"], o["differenza"]) == ("Ottimo prezzo", 38900, -1100) and "per_ottimo" not in o
    assert AS.per_stock(a, 30000)["etichetta"] == "Super prezzo" and AS.per_stock(a, 30000)["fino_a"] == 36600
    assert AS.per_stock(a, 60000)["etichetta"] == "Molto sopra la media" and "fino_a" not in AS.per_stock(a, 60000)
    assert AS.per_stock({"tolta": True}, 1) == {"tolta": True}


def test_settantuno_auto_arrivano_tutte_al_modello():
    from dealfinder.web.studio_cervello_strumenti import RISULTATO_MAX, risultato_json
    auto = [{"id": i, "stato": "bozza", "marca": "Volkswagen", "modello": "Golf", "versione": "2.0 tdi 150 CV Sport Edition DSG", "anno": 2017, "km": 125000 + i,
             "carburante": "diesel", "cambio": "automatico", "targa": None, "comprata_a": None, "prezzo": 14950 + i, "giorni": i, "costo_lavori": 0, "in_stock_dal": "2026-12-29",
             "foto": [f"/salone-foto/abcdefghijklmnop/{i}/{k}.webp" for k in range(12)],
             "autoscout24": AS.per_stock(AS.leggi_scheda(pagina())["as24"], 38950)} for i in range(71)]
    t = risultato_json({"auto": auto, "totale": 71})
    d = json.loads(t)
    assert len(d["auto"]["righe"]) == 71 and len(t) <= RISULTATO_MAX, len(t)


def test_giro_vero_riempie_solo_i_vuoti_e_si_ferma_se_bloccati():
    from contextlib import contextmanager

    from tests import pg_vero
    db = pg_vero.nuovo_db("stock_as24_prova")
    if db is None:
        return
    db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
    db.execute("INSERT INTO dealers (name) VALUES ('ASC')")
    pg_vero.migra_studio(db)
    for i, (desc, url) in enumerate((("la mia", "a"), (None, "b"), (None, "c"))):
        db.execute("INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, prezzo, descrizione, origine, origine_id, origine_url, creato, in_stock_dal) "
                   "VALUES (1,'bozza','Audi','RS Q3',38950,%s,'autoscout24',%s,%s, '2027-01-01', '2027-01-01')", (desc, str(i), "https://www.autoscout24.it/annunci/" + url))

    @contextmanager
    def connetti():
        yield db
    for i in range(12):
        db.execute("INSERT INTO gestionale_foto (auto_id, posizione, origine_url) SELECT min(id), %s, %s FROM gestionale_auto", (i, f"https://prod.pictures.autoscout24.net/listing-images/f{i}.jpg/1280x960.webp"))
    pagine = {"a": (200, pagina()), "b": (404, ""), "c": (403, "")}
    n = AS.aggiorna(1, connetti, lambda u: pagine[u[-1]], pausa=0)
    assert (n["lette"], n["sparite"]) == (1, 1)
    r = [dict(x) for x in db.execute("SELECT descrizione, colore, porte, carrozzeria, dotazioni, in_stock_dal::text AS dal, as24, as24_at FROM gestionale_auto ORDER BY id").fetchall()]
    assert (r[0]["descrizione"], r[0]["colore"], r[0]["porte"], r[0]["carrozzeria"], r[0]["dal"]) == ("la mia", "Grigio", 5, "suv", "2026-12-03")
    assert "Navigatore" in str(r[0]["dotazioni"]) and AS.per_stock(r[1]["as24"], 38950) == {"tolta": True} and r[2]["as24_at"] is None
    f = [x["origine_url"] for x in db.execute("SELECT origine_url FROM gestionale_foto ORDER BY posizione").fetchall()]
    assert len(f) == 15 == len(set(f)) and f[-1].endswith("f14.jpg/1280x960.webp")
    from dealfinder.web import studio_dati as D
    s = D.stock(db, 1, {"stato": "tutte"})
    assert next(x for x in s["auto"] if x.get("autoscout24", {}).get("medio"))["autoscout24"]["etichetta"] == "Buon prezzo"
    assert "3 auto" in D.stock(db, 1, {})["bozze_non_mostrate"]
