"""Skovo Studio, controllo q4 (12/12): stock e conti e il loro legame con il gestionale.

Cosa si prova: stato e giorni dello stock, margine previsto con i lavori di officina, prezzo giusto dal JSON del
mercato, ricerca dell'auto (testo ambiguo, targa, vendute escluse), cambia_prezzo (limiti, mercato azzerato),
vendi_auto (come "Venduta / Togli ovunque" del gestionale, prezzo vero, proposte ritirate, margine, vendita ripetuta),
periodi e conti (mese scorso a gennaio, settimana, anno, lavori interni non contati due volte, ore), isolamento per
dealer_id e simulazioni di mesi tipo di un salone.

I test con il database usano il Postgres VERO di tests/pg_vero: se non c'è, saltano.
"""
from __future__ import annotations

import asyncio
import random
from datetime import date, datetime, timedelta

import pytest

from dealfinder.web import gestionale_canali as GC
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D

ROMA = D.ROMA
_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_q4")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra(db, "066_gestionale.sql", "067_gestionale_canali.sql", "068_gestionale_inserimento.sql",
                          "070_gestionale_comprata.sql", "071_gestionale_annunci_rata.sql", "072_gestionale_pratica.sql",
                          "073_foto_risparmio.sql", "074_studio.sql", "075_studio_venduta_a.sql")
            pg_vero.migra(db, "075_studio_venduta_a.sql")                 # idempotente
        _PG["db"] = db
    return _PG["db"]


@pytest.fixture
def db():
    d = _db()
    if d is None:
        pytest.skip("Postgres vero non disponibile")
    return d


def _salone(db, nome="Salone") -> int:
    return db.execute("INSERT INTO dealers (name) VALUES (%s) RETURNING id", (nome,)).fetchone()["id"]


def _sql_auto(did, marca, modello, anno=2019, prezzo=10000, comprata=7000, giorni=10, stato="in_vendita", targa=None,
              colore=None, versione=None, mercato=None, km=60000, venduta_giorni_fa=None, venduta_a=None):
    """Valori di una riga di gestionale_auto (per un INSERT con più righe)."""
    import json
    from tests.pg_vero import _lit
    vend = f"now() - interval '{int(venduta_giorni_fa)} days'" if venduta_giorni_fa is not None else \
        ("now()" if stato == "venduta" else "NULL")
    return (f"({did}, {_lit(stato)}, {_lit(marca)}, {_lit(modello)}, {_lit(versione)}, {_lit(anno)}, {_lit(km)}, "
            f"{_lit(prezzo)}, {_lit(comprata)}, CURRENT_DATE - {int(giorni)}, {_lit(targa)}, {_lit(colore)}, "
            f"{_lit(json.dumps(mercato) if mercato is not None else None)}::jsonb, {vend}, {_lit(venduta_a)})")


_COL = "(dealer_id, stato, marca, modello, versione, anno, km, prezzo, comprata_a, in_stock_dal, targa, colore, mercato, venduta_il, venduta_a)"


def _auto(db, did, marca="Fiat", modello="Panda", **kw) -> int:
    return db.execute(f"INSERT INTO gestionale_auto {_COL} VALUES {_sql_auto(did, marca, modello, **kw)} RETURNING id").fetchone()["id"]


def _molte_auto(db, did, righe: list[dict]) -> list[int]:
    valori = ", ".join(_sql_auto(did, **r) for r in righe)
    return [r["id"] for r in db.execute(f"INSERT INTO gestionale_auto {_COL} VALUES {valori} RETURNING id").fetchall()]


def _lavoro_interno(db, did, auto_id, righe, stato="in_lavorazione", cliente_id=None) -> int:
    """Scheda sull'auto del salone con le righe [(tipo, quantita, prezzo_unit, costo_unit)] (SQL diretto: veloce)."""
    lid = db.execute("INSERT INTO studio_lavori (dealer_id, numero, gestionale_auto_id, descrizione, stato, cliente_id) "
                     "VALUES (%s, (SELECT COALESCE(max(numero),0)+1 FROM studio_lavori WHERE dealer_id=%s), %s, 'Preparazione', %s, %s) "
                     "RETURNING id", (did, did, auto_id, stato, cliente_id)).fetchone()["id"]
    if righe:
        from tests.pg_vero import _lit
        val = ", ".join(f"({lid}, {did}, {_lit(t)}, 'riga', {_lit(q)}, {_lit(p)}, {_lit(c)})" for t, q, p, c in righe)
        db.execute(f"INSERT INTO studio_righe (lavoro_id, dealer_id, tipo, descrizione, quantita, prezzo_unit, costo_unit) VALUES {val}")
    return lid


def _ora_finta(monkeypatch, y, m, d, h=10, mi=0):
    monkeypatch.setattr(D, "ora", lambda: datetime(y, m, d, h, mi, tzinfo=ROMA))


# ====================================================================== senza database
# ---------------------------------------------------------------- prezzo di un'auto detto all'italiana
@pytest.mark.parametrize("v, atteso", [
    (13500, 13500), (13500.0, 13500), ("13500", 13500), ("13.500", 13500), ("13.500 €", 13500), ("€ 13.500", 13500),
    ("13 500", 13500), ("13 500 €", 13500), ("13.500,00", 13500), ("13.500,5", 13500.5), ("1.234.567", 1234567),
    ("13,5 mila", 13500), ("13 mila", 13000), ("14k", 14000), ("14 K", 14000), ("9900 euro", 9900),
    ("13,500", 13500), ("12345.6", 12345.6), ("13.5", 13.5), ("13,50", 13.5), ("-5", -5), ("abc", None),
    ("", None), (None, None), (True, None), ("  7.900  ", 7900),
])
def test_importo_auto(v, atteso):
    r = D.importo_auto(v)
    assert (r is None and atteso is None) or abs(r - atteso) < 1e-6, (v, r)


@pytest.mark.parametrize("v, atteso", [
    (300, 300), (2_000_000, 2_000_000), ("13.900", 13900), ("13,9 mila", 13900), (12345.6, 12346), ("14k", 14000),
    (299, None), (0, None), (-5, None), (None, None), ("", None), ("abc", None), (2_000_001, None), ("13,9", None),
    ("13.5", None), (True, None),
])
def test_prezzo_auto_valido(v, atteso):
    if atteso is None:
        with pytest.raises(D.Errore):
            D.prezzo_auto_valido(v)
    else:
        assert D.prezzo_auto_valido(v) == atteso


# ---------------------------------------------------------------- prezzo giusto dal JSON del mercato (gestionale_uscite)
@pytest.mark.parametrize("m, atteso", [
    ({"consiglio": "in_linea", "mercato": 12350, "confronti": 14, "fonte": "commercianti"}, 12350),   # formato del gestionale
    ('{"mercato": 9800, "consiglio": "alto"}', 9800),                                                # JSON come testo
    ({"consiglio": "dati_insufficienti", "mercato": None, "motivo": "pochi_confronti"}, None),       # nessun prezzo
    ({"giusto": 11000}, 11000), ({"prezzo_giusto": 10500}, 10500),                                   # dati vecchi
    ({"mercato": "12000"}, 12000), ({"mercato": 0}, None), ({}, None), (None, None), ("non json", None),
    ([1, 2], None), ({"mercato": {"x": 1}}, None), ({"mercato": True}, None),
])
def test_prezzo_giusto_dal_json(m, atteso):
    assert D.prezzo_giusto(m) == atteso


# ---------------------------------------------------------------- periodi dei conti
def _periodo_atteso(oggi: date, p: str) -> tuple[date, date]:
    if p == "oggi":
        return oggi, oggi
    if p == "settimana":
        return oggi - timedelta(days=oggi.weekday()), oggi
    if p == "anno":
        return date(oggi.year, 1, 1), oggi
    if p == "mese_scorso":
        y, m = (oggi.year - 1, 12) if oggi.month == 1 else (oggi.year, oggi.month - 1)
        fine = date(oggi.year, oggi.month, 1) - timedelta(days=1)
        return date(y, m, 1), fine
    return date(oggi.year, oggi.month, 1), oggi


_GIORNI = [date(2026, 1, 1), date(2026, 1, 31), date(2026, 3, 1), date(2024, 3, 15), date(2026, 12, 31),
           date(2026, 12, 14), date(2026, 12, 13), date(2027, 1, 4), date(2026, 7, 1)]


@pytest.mark.parametrize("oggi", _GIORNI, ids=str)
@pytest.mark.parametrize("p", ["oggi", "settimana", "mese", "mese_scorso", "anno"])
def test_periodo(monkeypatch, oggi, p):
    _ora_finta(monkeypatch, oggi.year, oggi.month, oggi.day)
    da, a, nome = D._periodo({"periodo": p})
    assert (da, a) == _periodo_atteso(oggi, p)
    assert da <= a and nome


@pytest.mark.parametrize("scritto, come", [
    ("Mese Scorso", "mese_scorso"), ("mese scorso", "mese_scorso"), ("mese-scorso", "mese_scorso"), (" MESE ", "mese"),
    (None, "mese"), ("", "mese"), ("boh", "mese"), ("ANNO", "anno"), ("Settimana", "settimana"), ("OGGI", "oggi"),
])
def test_periodo_scritto_a_voce(monkeypatch, scritto, come):
    _ora_finta(monkeypatch, 2027, 1, 7)
    assert D._periodo({"periodo": scritto})[:2] == D._periodo({"periodo": come})[:2]


def test_mese_scorso_a_gennaio_e_marzo(monkeypatch):
    _ora_finta(monkeypatch, 2027, 1, 1, 0, 5)
    assert D._periodo({"periodo": "mese_scorso"})[:2] == (date(2026, 12, 1), date(2026, 12, 31))
    _ora_finta(monkeypatch, 2028, 3, 31)                                # bisestile
    assert D._periodo({"periodo": "mese_scorso"})[:2] == (date(2028, 2, 1), date(2028, 2, 29))


# ---------------------------------------------------------------- filtro di testo (senza wildcard dell'utente)
@pytest.mark.parametrize("t", ["", "   ", "%", "_", "%%__", "'"])
def test_filtro_testo_vuoto(t):
    assert D._filtro_testo(t) == ("FALSE", [])


def test_filtro_testo_targa_e_parole():
    f, p = D._filtro_testo("ab 123 cd")
    assert p[-1] == "AB123CD" and f.count("~*") == 3
    f, p = D._filtro_testo("golf")
    assert p == ["\\mgolf", "%GOLF%"]
    f, p = D._filtro_testo("a3")
    assert p == ["\\ma3"]                                               # parole corte: niente targa


# ---------------------------------------------------------------- frasi dell'assistente
@pytest.mark.parametrize("out, dentro", [
    ({"ok": True, "auto": "Fiat Panda", "margine": 2500, "annunci_da_togliere": 2}, ["2.500", "2 portali"]),
    ({"ok": True, "auto": "Fiat Panda", "annunci_da_togliere": 0}, ["Panda venduta."]),
    ({"ok": True, "auto": "Fiat Panda", "margine": -300}, ["rimesso circa 300 €"]),     # frase di q6
    ({"errore": "prezzo di vendita non valido"}, ["Non ci sono riuscito", "non valido"]),
])
def test_frase_vendita(out, dentro):
    f = C.frase_esito("vendi_auto", out)
    for d in dentro:
        assert d in f, f


# ====================================================================== con il database
# ---------------------------------------------------------------- un parco auto da leggere (uno per modulo)
@pytest.fixture(scope="module")
def parco():
    db = _db()
    if db is None:
        pytest.skip("Postgres vero non disponibile")
    p, q = _salone(db, "Parco"), _salone(db, "Vicino")
    nomi = ["panda19", "panda21", "golf", "golf_var", "serie1", "serie3", "audi_venduta", "classe_c", "yaris_bozza",
            "clio", "clio_venduta", "p208", "giulietta"]
    ids = _molte_auto(db, p, [
        dict(marca="Fiat", modello="Panda", anno=2019, colore="bianca", targa="AB123CD", prezzo=9000, comprata=7000, giorni=10),
        dict(marca="Fiat", modello="Panda", anno=2021, colore="rossa", targa="EF456GH", prezzo=11500, comprata=9000, giorni=70),
        dict(marca="Volkswagen", modello="Golf", versione="1.6 TDI", anno=2018, colore="grigia", targa="GG111HH", prezzo=14000,
             comprata=11000, giorni=60),
        dict(marca="Volkswagen", modello="Golf Variant", anno=2020, colore="nera", prezzo=17000, comprata=14000, giorni=59),
        dict(marca="BMW", modello="Serie 1", anno=2017, colore="blu", targa="BM111AA", prezzo=13000, comprata=10000, giorni=61),
        dict(marca="BMW", modello="Serie 3", anno=2017, colore="bianca", targa="BM333CC", prezzo=19000, comprata=15500, giorni=5),
        dict(marca="Audi", modello="A3", anno=2018, colore="nera", targa="AU300AA", prezzo=15000, comprata=12000, giorni=100,
             stato="venduta", venduta_giorni_fa=40, venduta_a=14500),
        dict(marca="Mercedes-Benz", modello="Classe C", anno=2019, colore="grigia", targa="MB200CC", prezzo=26000, comprata=22000,
             giorni=20, mercato={"consiglio": "alto", "mercato": 25500, "confronti": 9}),
        dict(marca="Toyota", modello="Yaris", anno=2020, targa="YA100RS", prezzo=12000, comprata=9500, giorni=1, stato="bozza"),
        dict(marca="Renault", modello="Clio", anno=2016, prezzo=7500, comprata=None, giorni=30),
        dict(marca="Renault", modello="Clio", anno=2016, prezzo=7000, comprata=5000, giorni=90, stato="venduta",
             venduta_giorni_fa=3),
        dict(marca="Peugeot", modello="208", anno=2022, prezzo=None, comprata=12000, giorni=2),
        dict(marca="Alfa Romeo", modello="Giulietta", versione="1.6 JTDm", anno=2015, colore="rossa", targa="FA312XX",
             prezzo=8900, comprata=6500, giorni=45),
    ])
    a = dict(zip(nomi, ids))
    qa = dict(zip(["panda_q", "ypsilon_q"], _molte_auto(db, q, [
        dict(marca="Fiat", modello="Panda", anno=2019, colore="bianca", targa="AB123CD", prezzo=8800, comprata=6000, giorni=80),
        dict(marca="Lancia", modello="Ypsilon", anno=2018, prezzo=8000, comprata=6000, giorni=3)])))
    # lavori di preparazione sulla Golf: ricambi al costo, "altro" senza costo (al prezzo), ricambio senza costo (al
    # prezzo), manodopera (fuori), scheda annullata (fuori); un lavoro di un cliente sulla stessa auto (fuori)
    _lavoro_interno(db, p, a["golf"], [("ricambio", 2, 260, 200), ("altro", 1, 150, None), ("ricambio", 1, 80, None),
                                       ("manodopera", 3, 45, None)])
    _lavoro_interno(db, p, a["golf"], [("ricambio", 1, 999, 999)], stato="annullato")
    db.execute("INSERT INTO studio_lavori (dealer_id, numero, descrizione, stato) VALUES (%s, 99, 'Cliente', 'consegnato')", (p,))
    # lo stesso numero di gestionale_auto_id da un altro salone non deve mai pesare (non può succedere, ma si prova)
    _lavoro_interno(db, q, a["serie1"], [("ricambio", 1, 5000, 5000)])
    return {"db": db, "p": p, "q": q, **a, **qa}


@pytest.mark.parametrize("testo, atteso", [
    ("panda 2019", "panda19"), ("2019 panda", "panda19"), ("fiat panda rossa", "panda21"), ("panda bianca", "panda19"),
    ("AB123CD", "panda19"), ("ab 123 cd", "panda19"), ("ab-123-cd", "panda19"), ("ab123cd", "panda19"),
    ("Panda AB123CD", "panda19"), ("golf variant", "golf_var"), ("golf 1.6", "golf"), ("golf tdi", "golf"),
    ("golf grigia", "golf"), ("serie 1", "serie1"), ("bmw serie 3", "serie3"), ("bmw blu", "serie1"),
    ("classe c", "classe_c"), ("mercedes", "classe_c"), ("merc", "classe_c"), ("yaris", "yaris_bozza"),
    ("clio", "clio"), ("giulietta", "giulietta"), ("FA312XX", "giulietta"), ("312xx", "giulietta"),
    ("alfa romeo", "giulietta"), ("Alfa 1.6 jtdm", "giulietta"), ("peugeot 208", "p208"), ("208", "p208"),
    ("PANDA 2021", "panda21"), ("ef456gh", "panda21"),
])
def test_auto_salone_per_testo(parco, testo, atteso):
    g = D._auto_salone(parco["db"], parco["p"], {"testo": testo})
    assert g["id"] == parco[atteso], (testo, g["marca"], g["modello"])


@pytest.mark.parametrize("testo, errore", [
    ("panda", "più auto"), ("golf", "più auto"), ("bmw", "più auto"), ("serie", "più auto"), ("fiat", "più auto"),
    ("audi a3", "non trovata"), ("AU300AA", "non trovata"), ("lancia", "non trovata"), ("ypsilon", "non trovata"),
    ("", "non trovata"), ("%", "non trovata"), ("_", "non trovata"), ("anda", "non trovata"), ("panda 2020", "non trovata"),
    ("golf'; drop table gestionale_auto", "non trovata"), ("ferrari", "non trovata"),
])
def test_auto_salone_ambigua_o_assente(parco, testo, errore):
    with pytest.raises(D.Errore) as e:
        D._auto_salone(parco["db"], parco["p"], {"testo": testo})
    assert errore in str(e.value)


def test_auto_salone_ambigua_dice_quali(parco):
    with pytest.raises(D.Errore) as e:
        D._auto_salone(parco["db"], parco["p"], {"testo": "panda"})
    assert "2019" in str(e.value) and "2021" in str(e.value) and "AB123CD" in str(e.value)


@pytest.mark.parametrize("chiave, ok", [
    ("audi_venduta", True), ("panda19", True), ("yaris_bozza", True), ("panda_q", False), ("ypsilon_q", False),
])
def test_auto_salone_per_id(parco, chiave, ok):
    a = {"id": parco[chiave]}
    if ok:
        assert D._auto_salone(parco["db"], parco["p"], a)["id"] == parco[chiave]
        assert D._auto_salone(parco["db"], parco["p"], {"id": str(parco[chiave])})["id"] == parco[chiave]
    else:
        with pytest.raises(D.Errore):
            D._auto_salone(parco["db"], parco["p"], a)


@pytest.mark.parametrize("v", ["abc", 99999999, -1, "1.5", [1]])
def test_auto_salone_id_strano(parco, v):
    with pytest.raises(D.Errore):
        D._auto_salone(parco["db"], parco["p"], {"id": v})


def test_auto_salone_chiave_auto_e_targa_dell_altro(parco):
    assert D._auto_salone(parco["db"], parco["p"], {"auto": "yaris"})["id"] == parco["yaris_bozza"]
    # stessa targa in due saloni: ognuno trova la sua
    assert D._auto_salone(parco["db"], parco["q"], {"testo": "AB123CD"})["id"] == parco["panda_q"]
    assert D._auto_salone(parco["db"], parco["p"], {"testo": "AB123CD"})["id"] == parco["panda19"]


# ---------------------------------------------------------------- stock
@pytest.mark.parametrize("a, n", [
    ({}, 10), ({"stato": "in_vendita"}, 10), ({"stato": "tutte"}, 13), ({"stato": "venduta"}, 2), ({"stato": "bozza"}, 1),
    ({"ferme_da_giorni": 60}, 3), ({"ferme_da_giorni": "60"}, 3), ({"ferme_da_giorni": 61}, 2), ({"ferme_da_giorni": 0}, 10),
    ({"ferme_da_giorni": 71}, 0), ({"testo": "panda"}, 2), ({"testo": "ab 123 cd"}, 1), ({"testo": "golf"}, 2),
    ({"testo": "serie 1"}, 1), ({"testo": "audi"}, 0), ({"testo": "audi", "stato": "venduta"}, 1),
    ({"testo": "clio", "stato": "tutte"}, 2), ({"testo": "%"}, 0), ({"stato": "venduta", "ferme_da_giorni": 61}, 1),
    ({"stato": "venduta", "ferme_da_giorni": 60}, 2), ({"stato": "venduta", "ferme_da_giorni": 88}, 0),
])
def test_stock_filtri(parco, a, n):
    st = D.stock(parco["db"], parco["p"], a)
    assert st["totale"] == n == len(st["auto"]), [(x["marca"], x["modello"], x["giorni"]) for x in st["auto"]]


def _per_id(st):
    return {x["id"]: x for x in st["auto"]}


@pytest.mark.parametrize("chiave, margine", [
    ("panda19", 2000), ("panda21", 2500), ("golf", 14000 - 11000 - (400 + 150 + 80)), ("serie1", 3000),
    ("classe_c", 4000), ("clio", None), ("p208", None), ("audi_venduta", 14500 - 12000),
    ("clio_venduta", 7000 - 5000), ("yaris_bozza", 2500),
])
def test_stock_margine_previsto(parco, chiave, margine):
    x = _per_id(D.stock(parco["db"], parco["p"], {"stato": "tutte"}))[parco[chiave]]
    assert x["margine_previsto"] == margine


def test_stock_costo_lavori_e_isolamento(parco):
    x = _per_id(D.stock(parco["db"], parco["p"], {"stato": "tutte"}))
    assert x[parco["golf"]]["costo_lavori"] == 630                     # niente manodopera, niente scheda annullata
    assert x[parco["serie1"]]["costo_lavori"] == 0                     # la scheda di un altro salone non pesa
    assert D.costo_lavori(parco["db"], parco["q"], parco["golf"]) == 0  # l'altro salone non vede i costi


def test_stock_prezzo_giusto_giorni_e_totali(parco):
    st = D.stock(parco["db"], parco["p"], {"stato": "tutte"})
    x = _per_id(st)
    assert x[parco["classe_c"]]["prezzo_giusto"] == 25500 and x[parco["panda19"]]["prezzo_giusto"] is None
    assert x[parco["audi_venduta"]]["giorni"] == 60                    # venduta: i giorni si fermano alla vendita
    assert x[parco["clio_venduta"]]["giorni"] == 87
    assert x[parco["golf"]]["giorni"] == 60
    assert "mercato" not in x[parco["classe_c"]]
    iv = D.stock(parco["db"], parco["p"], {})
    assert iv["valore_vendita"] == 9000 + 11500 + 14000 + 17000 + 13000 + 19000 + 26000 + 7500 + 8900
    assert iv["ferme_oltre_60"] == 3                                    # 60 giorni contano, come nel gestionale
    assert D.stock(parco["db"], parco["q"], {})["totale"] == 2


# ---------------------------------------------------------------- cambia prezzo
@pytest.fixture(scope="module")
def prezzi():
    db = _db()
    if db is None:
        pytest.skip("Postgres vero non disponibile")
    return {"db": db, "p": _salone(db, "Prezzi"), "q": _salone(db, "Altro prezzi")}


@pytest.mark.parametrize("v, atteso", [
    (13900, 13900), ("13.900", 13900), ("13 900 €", 13900), ("13.900,00", 13900), ("13,9 mila", 13900), ("14k", 14000),
    (300, 300), (2_000_000, 2_000_000), (12345.6, 12346), ("€ 9.990", 9990),
])
def test_cambia_prezzo_valido(prezzi, v, atteso):
    db, p = prezzi["db"], prezzi["p"]
    g = _auto(db, p, "Kia", "Rio", prezzo=15000, mercato={"mercato": 14000})
    out = D.cambia_prezzo(db, p, {"id": g, "prezzo": v})
    assert out["ok"] and out["prima"] == 15000 and out["adesso"] == atteso
    r = db.execute("SELECT prezzo, mercato, mercato_at FROM gestionale_auto WHERE id=%s", (g,)).fetchone()
    assert r == {"prezzo": atteso, "mercato": None, "mercato_at": None}  # il mercato salvato non vale più


@pytest.mark.parametrize("v", [299, 0, -5, None, "", "abc", 2_000_001, "13,9", "13.5", True])
def test_cambia_prezzo_non_valido(prezzi, v):
    db, p = prezzi["db"], prezzi["p"]
    g = _auto(db, p, "Kia", "Picanto", prezzo=9000, mercato={"mercato": 8800})
    with pytest.raises(D.Errore):
        D.cambia_prezzo(db, p, {"id": g, "prezzo": v})
    r = db.execute("SELECT prezzo, mercato FROM gestionale_auto WHERE id=%s", (g,)).fetchone()
    assert r["prezzo"] == 9000 and r["mercato"]["mercato"] == 8800


def test_cambia_prezzo_venduta_rifiutato(prezzi):
    db, p = prezzi["db"], prezzi["p"]
    g = _auto(db, p, "Kia", "Ceed", prezzo=12000, stato="venduta", venduta_a=11500)
    with pytest.raises(D.Errore) as e:
        D.cambia_prezzo(db, p, {"id": g, "prezzo": 9000})
    assert "già venduta" in str(e.value)
    assert db.execute("SELECT prezzo FROM gestionale_auto WHERE id=%s", (g,)).fetchone()["prezzo"] == 12000
    # e l'assistente lo dice subito, senza preparare un'azione da confermare
    n = db.execute("SELECT count(*) AS n FROM studio_azioni WHERE dealer_id=%s", (p,)).fetchone()["n"]
    assert "errore" in C.prepara_azione(db, p, "cambia_prezzo", {"id": g, "prezzo": 9000})
    assert db.execute("SELECT count(*) AS n FROM studio_azioni WHERE dealer_id=%s", (p,)).fetchone()["n"] == n


def test_cambia_prezzo_sotto_costo_avvisa(prezzi):
    db, p = prezzi["db"], prezzi["p"]
    g = _auto(db, p, "Kia", "Stonic", prezzo=15000, comprata=12000)
    _lavoro_interno(db, p, g, [("ricambio", 1, 600, 500)])
    assert "attenzione" not in D.cambia_prezzo(db, p, {"id": g, "prezzo": 12600})
    out = D.cambia_prezzo(db, p, {"id": g, "prezzo": 12400})
    assert "12.500" in out["attenzione"]


def test_cambia_prezzo_per_targa_e_isolamento(prezzi):
    db, p, q = prezzi["db"], prezzi["p"], prezzi["q"]
    g = _auto(db, p, "Kia", "Sportage", prezzo=20000, targa="KI777AA")
    assert D.cambia_prezzo(db, p, {"testo": "ki 777 aa", "prezzo": "19.500"})["adesso"] == 19500
    with pytest.raises(D.Errore):
        D.cambia_prezzo(db, q, {"id": g, "prezzo": 100})
    with pytest.raises(D.Errore):
        D.cambia_prezzo(db, q, {"id": g, "prezzo": 15000})
    assert db.execute("SELECT prezzo FROM gestionale_auto WHERE id=%s", (g,)).fetchone()["prezzo"] == 19500


@pytest.mark.parametrize("nome, a, dentro", [
    ("cambia_prezzo", {"prezzo": "13.900"}, "a 13.900 €"),
    ("cambia_prezzo", {"prezzo": 13900}, "da 15.000 € a 13.900 €"),                       # formato di q6 (_eur)
    ("vendi_auto", {"prezzo_vendita": "12.500"}, "a 12.500 €"),
    ("vendi_auto", {"prezzo_vendita": "12,5 mila"}, "a 12.500 €"),
    ("vendi_auto", {}, "segno venduta la Kia Niro e la tolgo"),
])
def test_riassunto_conferma_con_prezzo_vero(prezzi, nome, a, dentro):
    db, p = prezzi["db"], prezzi["p"]
    g = _auto(db, p, "Kia", "Niro", prezzo=15000)
    r = C.prepara_azione(db, p, nome, {"id": g, **a})
    assert r.get("in_attesa_conferma") and dentro in r["riassunto"], r


@pytest.mark.parametrize("nome, a", [
    ("cambia_prezzo", {"prezzo": 50}), ("cambia_prezzo", {"prezzo": "13,9"}), ("vendi_auto", {"prezzo_vendita": 50}),
    ("vendi_auto", {"prezzo_vendita": "abc"}), ("vendi_auto", {"prezzo_vendita": -12000}),
])
def test_riassunto_conferma_rifiuta_subito(prezzi, nome, a):
    db, p = prezzi["db"], prezzi["p"]
    g = _auto(db, p, "Kia", "XCeed", prezzo=15000)
    assert "errore" in C.prepara_azione(db, p, nome, {"id": g, **a})


# ---------------------------------------------------------------- vendi auto
@pytest.mark.parametrize("v, atteso", [(12500, 12500), ("12.500", 12500), ("12 500 €", 12500), ("12,5 mila", 12500),
                                       ("12.500,00", 12500), (12499.6, 12500)])
def test_vendi_prezzo_vero(prezzi, v, atteso):
    db, p = prezzi["db"], prezzi["p"]
    g = _auto(db, p, "Seat", "Ibiza", prezzo=13000, comprata=10000)
    out = D.vendi_auto(db, p, {"id": g, "prezzo_vendita": v})
    assert out["venduta_a"] == atteso and out["margine"] == atteso - 10000
    r = db.execute("SELECT stato, venduta_a, venduta_il IS NOT NULL AS il FROM gestionale_auto WHERE id=%s", (g,)).fetchone()
    assert r == {"stato": "venduta", "venduta_a": atteso, "il": True}


@pytest.mark.parametrize("v", [50, 299, -1, "abc", 3_000_000, "13,5"])
def test_vendi_prezzo_non_valido_non_vende(prezzi, v):
    db, p = prezzi["db"], prezzi["p"]
    g = _auto(db, p, "Seat", "Leon", prezzo=13000, comprata=10000)
    with pytest.raises(D.Errore):
        D.vendi_auto(db, p, {"id": g, "prezzo_vendita": v})
    assert db.execute("SELECT stato FROM gestionale_auto WHERE id=%s", (g,)).fetchone()["stato"] == "in_vendita"


@pytest.mark.parametrize("v", [None, "", 0])
def test_vendi_senza_prezzo(prezzi, v):
    db, p = prezzi["db"], prezzi["p"]
    g = _auto(db, p, "Seat", "Arona", prezzo=16000, comprata=13000)
    out = D.vendi_auto(db, p, {"id": g, "prezzo_vendita": v})
    assert out["ok"] and out["venduta_a"] is None and "margine" not in out
    x = _per_id(D.stock(db, p, {"stato": "venduta"}))[g]
    assert x["margine_previsto"] == 3000                                 # nei conti vale il prezzo di listino


def _canali(db, did, g, portali):
    from tests.pg_vero import _lit
    val = ", ".join(f"({g}, {did}, {_lit(po)}, {_lit(st)}, {_lit(url)}, 10000)" for po, st, url in portali)
    db.execute(f"INSERT INTO gestionale_canali (auto_id, dealer_id, portale, stato, url, prezzo) VALUES {val}")


_PORTALI = [("subito", "pubblicato", "https://www.subito.it/auto/x-1.htm"),
            ("autoscout24", "pubblicato", "https://www.autoscout24.it/annunci/x-2"),
            ("facebook", "pubblicato", None),                         # senza link: non si può togliere
            ("automobile", "compilato", "https://www.automobile.it/x-3"),  # mai pubblicato
            ("mobilede", "tolto", "https://suchen.mobile.de/x-4")]


def test_vendi_togli_ovunque_e_proposte(prezzi):
    db, p = prezzi["db"], prezzi["p"]
    g = _auto(db, p, "Seat", "Ateca", prezzo=22000, comprata=18000)
    _canali(db, p, g, _PORTALI)
    db.execute("INSERT INTO gestionale_proposte (auto_id, dealer_id, giorni, prezzo, stato) VALUES (%s, %s, 60, 21000, 'nuova'), "
               "(%s, %s, 30, 22000, 'gestita')", (g, p, g, p))
    out = D.vendi_auto(db, p, {"id": g, "prezzo_vendita": 21500})
    assert out["annunci_da_togliere"] == 2
    r = db.execute("SELECT togli_ovunque_dal < now() - make_interval(mins => %s) AS in_coda FROM gestionale_auto WHERE id=%s",
                   (GC.ANNULLA_MIN, g)).fetchone()
    assert r["in_coda"]                                                 # l'estensione la prende al primo giro
    pr = [x["stato"] for x in db.execute("SELECT stato FROM gestionale_proposte WHERE auto_id=%s ORDER BY id", (g,)).fetchall()]
    assert pr == ["ritirata", "gestita"]


def test_vendi_senza_annunci_niente_coda(prezzi):
    db, p = prezzi["db"], prezzi["p"]
    g = _auto(db, p, "Seat", "Mii", prezzo=7000)
    _canali(db, p, g, [("subito", "tolto", "https://www.subito.it/x")])
    out = D.vendi_auto(db, p, {"id": g})
    assert out["annunci_da_togliere"] == 0
    assert db.execute("SELECT togli_ovunque_dal FROM gestionale_auto WHERE id=%s", (g,)).fetchone()["togli_ovunque_dal"] is None


def test_vendi_ripetuta(prezzi):
    db, p = prezzi["db"], prezzi["p"]
    g = _auto(db, p, "Seat", "Tarraco", prezzo=30000, comprata=25000)
    _lavoro_interno(db, p, g, [("ricambio", 1, 500, 400)])
    db.execute("UPDATE gestionale_auto SET venduta_il=NULL WHERE id=%s", (g,))
    primo = D.vendi_auto(db, p, {"id": g, "prezzo_vendita": 29000})
    assert primo["margine"] == 29000 - 25000 - 400 and "gia_venduta" not in primo
    db.execute("UPDATE gestionale_auto SET venduta_il = now() - interval '5 days' WHERE id=%s", (g,))
    # di nuovo senza prezzo: resta il prezzo e la data della prima vendita
    out = D.vendi_auto(db, p, {"id": g})
    assert out["gia_venduta"] and out["venduta_a"] == 29000 and out["margine"] == 3600
    r = db.execute("SELECT venduta_a, venduta_il < now() - interval '4 days' AS vecchia FROM gestionale_auto WHERE id=%s", (g,)).fetchone()
    assert r == {"venduta_a": 29000, "vecchia": True}
    # correzione del prezzo
    out = D.vendi_auto(db, p, {"id": g, "prezzo_vendita": "28.800"})
    assert out["gia_venduta"] and out["margine"] == 3400
    assert db.execute("SELECT venduta_a FROM gestionale_auto WHERE id=%s", (g,)).fetchone()["venduta_a"] == 28800
    # per testo non si trova più (venduta), per id sì
    with pytest.raises(D.Errore):
        D.vendi_auto(db, p, {"testo": "tarraco"})


def test_vendi_dopo_rimessa_in_vendita_niente_prezzo_vecchio(prezzi):
    """Venduta a 9.500, "Non era venduta" (il gestionale la rimette in vendita), poi venduta dal gestionale senza
    prezzo: nei conti NON deve restare 9.500 (trigger della migrazione 075)."""
    db, p = prezzi["db"], prezzi["p"]
    g = _auto(db, p, "Seat", "Toledo", prezzo=10500, comprata=8000)
    D.vendi_auto(db, p, {"id": g, "prezzo_vendita": 9500})
    db.execute("UPDATE gestionale_auto SET stato='in_vendita', venduta_il=NULL WHERE id=%s", (g,))   # come auto_modifica
    assert db.execute("SELECT venduta_a FROM gestionale_auto WHERE id=%s", (g,)).fetchone()["venduta_a"] is None
    db.execute("UPDATE gestionale_auto SET stato='venduta', venduta_il=now() WHERE id=%s", (g,))      # come auto_venduta
    x = _per_id(D.stock(db, p, {"stato": "venduta"}))[g]
    assert x["venduta_a"] is None and x["margine_previsto"] == 2500
    # e da Studio una nuova vendita senza prezzo non riprende un prezzo vecchio
    g2 = _auto(db, p, "Seat", "Alhambra", prezzo=11000, comprata=8000, venduta_a=9999)            # dato sporco
    assert D.vendi_auto(db, p, {"id": g2})["venduta_a"] is None
    assert db.execute("SELECT venduta_a FROM gestionale_auto WHERE id=%s", (g2,)).fetchone()["venduta_a"] is None


@pytest.mark.parametrize("sql, resta", [
    ("UPDATE gestionale_auto SET prezzo=prezzo+1 WHERE id=%s", 9000),
    ("UPDATE gestionale_auto SET stato='venduta' WHERE id=%s", 9000),
    ("UPDATE gestionale_auto SET stato='bozza' WHERE id=%s", None),
    ("UPDATE gestionale_auto SET stato='in_vendita', venduta_il=NULL WHERE id=%s", None),
])
def test_trigger_venduta_a(prezzi, sql, resta):
    db, p = prezzi["db"], prezzi["p"]
    g = _auto(db, p, "Seat", "Exeo", prezzo=9500, stato="venduta", venduta_a=9000)
    db.execute(sql, (g,))
    assert db.execute("SELECT venduta_a FROM gestionale_auto WHERE id=%s", (g,)).fetchone()["venduta_a"] == resta


def test_vendi_come_il_gestionale(prezzi, monkeypatch):
    """Studio e "Venduta / Togli ovunque" del gestionale lasciano l'auto nello stesso stato."""
    from starlette.requests import Request
    from dealfinder.web import app as A
    db, p = prezzi["db"], prezzi["p"]
    g1 = _auto(db, p, "Skoda", "Octavia", prezzo=18000, comprata=15000)
    g2 = _auto(db, p, "Skoda", "Octavia", prezzo=18000, comprata=15000)
    for g in (g1, g2):
        _canali(db, p, g, _PORTALI)
        db.execute("INSERT INTO gestionale_proposte (auto_id, dealer_id, giorni, prezzo) VALUES (%s, %s, 60, 17000)", (g, p))
    monkeypatch.setattr(A, "connect", lambda: db)
    monkeypatch.setattr(A, "current_user", lambda request, admin=False: {"id": p})
    req = Request({"type": "http", "method": "POST", "path": f"/api/gestionale/auto/{g1}/togli", "headers": [],
                   "path_params": {"id": g1}, "query_string": b""})
    import json
    risp = json.loads(asyncio.run(GC.togli_ovunque(req)).body)
    out = D.vendi_auto(db, p, {"id": g2})
    assert len(risp["annunci"]) == out["annunci_da_togliere"] == 2
    q = ("SELECT stato, venduta_a, venduta_il IS NOT NULL AS il, "
         "round(EXTRACT(EPOCH FROM now() - togli_ovunque_dal) / 60) AS min_fa, "
         "(SELECT array_agg(stato ORDER BY portale) FROM gestionale_canali c WHERE c.auto_id=g.id) AS canali, "
         "(SELECT array_agg(stato) FROM gestionale_proposte x WHERE x.auto_id=g.id) AS proposte "
         "FROM gestionale_auto g WHERE id=%s")
    assert db.execute(q, (g1,)).fetchone() == db.execute(q, (g2,)).fetchone()


def test_vendi_altro_salone_non_puo(prezzi):
    db, p, q = prezzi["db"], prezzi["p"], prezzi["q"]
    g = _auto(db, p, "Skoda", "Fabia", prezzo=9000)
    for a in ({"id": g}, {"id": g, "prezzo_vendita": 9000}, {"testo": "fabia"}):
        with pytest.raises(D.Errore):
            D.vendi_auto(db, q, a)
    assert db.execute("SELECT stato FROM gestionale_auto WHERE id=%s", (g,)).fetchone()["stato"] == "in_vendita"


# ---------------------------------------------------------------- legame officina - stock
def test_lavoro_per_targa_con_cliente_non_e_del_salone(prezzi):
    db, p = prezzi["db"], prezzi["p"]
    g = db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, targa, prezzo, comprata_a, stato) "
                   "VALUES (%s, 'Opel', 'Corsa', 'OP123EL', 9000, 6000, 'in_vendita') RETURNING id", (p,)).fetchone()["id"]
    a = D.apri_lavoro(db, p, {"descrizione": "Preparazione", "auto_salone_id": g})
    b = D.apri_lavoro(db, p, {"descrizione": "Lucidatura", "targa": "op 123 el"})            # senza cliente: del salone
    D.vendi_auto(db, p, {"id": g, "prezzo_vendita": 9500})
    c = D.apri_lavoro(db, p, {"descrizione": "Tagliando", "targa": "OP123EL", "cliente": "Nuovo Proprietario"})
    lg = {r["id"]: r["gestionale_auto_id"] for r in db.execute(
        "SELECT id, gestionale_auto_id FROM studio_lavori WHERE id IN (%s, %s, %s)", (a["id"], b["id"], c["id"])).fetchall()}
    assert lg == {a["id"]: g, b["id"]: g, c["id"]: None}
    # il tagliando del cliente non pesa sul margine dell'auto
    D.aggiungi_riga(db, p, {"lavoro_id": c["numero"], "descrizione": "Filtro", "costo": 20, "prezzo": 30})
    assert D.costo_lavori(db, p, g) == 0


# ---------------------------------------------------------------- conti
@pytest.fixture(scope="module")
def conti_gennaio():
    """Un salone con vendite a cavallo di fine anno (ora di Roma)."""
    db = _db()
    if db is None:
        pytest.skip("Postgres vero non disponibile")
    p = _salone(db, "Conti")
    ids = {}
    for nome, quando, va, comprata, prezzo in [
        ("dic_tardi", "2026-12-31 23:30:00+01", 10000, 8000, 10500),
        ("gen_presto", "2027-01-01 00:10:00+01", 12000, 9000, 12500),
        ("gen_5", "2027-01-05 12:00:00+01", None, None, 9000),
        ("nov", "2026-11-30 10:00:00+01", 7000, 5000, 7500),
        ("gen_7", "2027-01-07 09:00:00+01", 15000, 11000, 15500),
    ]:
        ids[nome] = db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, stato, venduta_il, venduta_a, comprata_a, prezzo) "
                               "VALUES (%s, 'Fiat', 'Tipo', 'venduta', %s, %s, %s, %s) RETURNING id",
                               (p, quando, va, comprata, prezzo)).fetchone()["id"]
    _lavoro_interno(db, p, ids["gen_presto"], [("ricambio", 1, 600, 500)], stato="consegnato")
    _auto(db, p, "Fiat", "500", prezzo=11000, comprata=9000)
    return {"db": db, "p": p, **ids}


@pytest.mark.parametrize("oggi, periodo, vendute", [
    ((2027, 1, 7), "mese", {"gen_presto", "gen_5", "gen_7"}),
    ((2027, 1, 7), "mese_scorso", {"dic_tardi"}),
    ((2027, 1, 7), "mese scorso", {"dic_tardi"}),
    ((2027, 1, 7), "anno", {"gen_presto", "gen_5", "gen_7"}),
    ((2027, 1, 7), "settimana", {"gen_5", "gen_7"}),
    ((2027, 1, 7), "oggi", {"gen_7"}),
    ((2027, 1, 1), "oggi", {"gen_presto"}),
    ((2027, 1, 1), "mese_scorso", {"dic_tardi"}),
    ((2026, 12, 31), "oggi", {"dic_tardi"}),
    ((2026, 12, 31), "mese_scorso", {"nov"}),
    ((2026, 12, 31), "anno", {"dic_tardi", "nov"}),
    ((2026, 12, 31), "settimana", {"dic_tardi"}),
    ((2027, 1, 4), "settimana", set()),
    ((2027, 2, 3), "mese_scorso", {"gen_presto", "gen_5", "gen_7"}),
])
def test_conti_periodi(conti_gennaio, monkeypatch, oggi, periodo, vendute):
    _ora_finta(monkeypatch, *oggi)
    c = D.conti(conti_gennaio["db"], conti_gennaio["p"], {"periodo": periodo})
    dati = {"dic_tardi": (10000, 2000, 1), "gen_presto": (12000, 12000 - 9000 - 500, 1), "gen_5": (9000, 0, 0),
            "nov": (7000, 2000, 1), "gen_7": (15000, 4000, 1)}
    assert c["auto_vendute"] == len(vendute)
    assert c["incasso_auto"] == sum(dati[v][0] for v in vendute)
    assert c["margine_auto"] == sum(dati[v][1] for v in vendute)
    assert c["auto_senza_prezzo_acquisto"] == sum(1 for v in vendute if not dati[v][2])
    assert c["officina_lavori_chiusi"] == 0                            # la preparazione non è un lavoro dei clienti
    assert c["stock_in_vendita"] == 1 and c["valore_stock"] == 11000


def test_conti_officina_e_ore(db):
    p = _salone(db, "Officina")
    D.salva_impostazioni(db, p, {"tariffa_oraria": 50})
    g = _auto(db, p, "Ford", "Focus", prezzo=12000, comprata=9000)
    # cliente: consegnato (conta), aperto (valore dei lavori aperti)
    l1 = D.apri_lavoro(db, p, {"descrizione": "Freni", "cliente": "Gino", "targa": "FO111CU"})
    D.aggiungi_riga(db, p, {"lavoro_id": l1["numero"], "descrizione": "Pastiglie", "costo": 40, "prezzo": 100})
    D.aggiungi_riga(db, p, {"lavoro_id": l1["numero"], "tipo": "manodopera", "quantita": 1, "descrizione": "Montaggio"})
    D.cambia_stato_lavoro(db, p, {"lavoro_id": l1["numero"], "stato": "consegnato"})
    l2 = D.apri_lavoro(db, p, {"descrizione": "Gomme", "cliente": "Pia", "targa": "FO222CU"})
    D.aggiungi_riga(db, p, {"lavoro_id": l2["numero"], "tipo": "altro", "descrizione": "Equilibratura", "prezzo": 80})
    # auto del salone: consegnata (non è un incasso) e aperta (non è valore da incassare)
    l3 = D.apri_lavoro(db, p, {"descrizione": "Preparazione", "auto_salone_id": g})
    D.aggiungi_riga(db, p, {"lavoro_id": l3["numero"], "descrizione": "Dischi", "costo": 300, "prezzo": 390})
    D.cambia_stato_lavoro(db, p, {"lavoro_id": l3["numero"], "stato": "consegnato"})
    l4 = D.apri_lavoro(db, p, {"descrizione": "Lucidatura", "auto_salone_id": g})
    D.aggiungi_riga(db, p, {"lavoro_id": l4["numero"], "tipo": "altro", "descrizione": "Lucidatore", "prezzo": 120})
    db.execute("INSERT INTO studio_ore (lavoro_id, dealer_id, operatore, inizio, fine) VALUES (%s, %s, 'Luca', now() - interval '30 minutes', now())",
               (l3["id"], p))
    c = D.conti(db, p, {"periodo": "anno"})
    assert c["officina_lavori_chiusi"] == 1 and c["officina_imponibile"] == 150 and c["officina_margine"] == 110
    assert c["lavori_aperti"] == 2 and c["valore_lavori_aperti"] == round(80 * 1.22, 2)
    assert abs(c["ore_lavorate"] - 0.5) < 0.11
    D.vendi_auto(db, p, {"id": g, "prezzo_vendita": 12000})
    c = D.conti(db, p, {"periodo": "anno"})
    assert c["margine_auto"] == 12000 - 9000 - 300 - 120 and c["incasso_auto"] == 12000
    assert c["officina_imponibile"] == 150                              # la preparazione non è contata due volte
    assert D.conti(db, _salone(db, "Vuoto"), {"periodo": "anno"})["auto_vendute"] == 0


# ---------------------------------------------------------------- isolamento per dealer_id
@pytest.mark.parametrize("fn, a", [
    ("stock", {"stato": "tutte"}), ("stock", {"testo": "isolata"}), ("conti", {"periodo": "anno"}),
    ("conti", {"periodo": "mese"}), ("cambia_prezzo", {"prezzo": 5000}), ("vendi_auto", {}),
    ("vendi_auto", {"prezzo_vendita": 9000}), ("_auto_salone", {}), ("_auto_salone", {"testo": "isolata"}),
    ("costo_lavori", None),
])
def test_isolamento(db, fn, a):
    p, q = _salone(db, "Mio"), _salone(db, "Suo")
    g = _auto(db, p, "Dacia", "Isolata", prezzo=8000, comprata=6000, stato="venduta" if fn == "conti" else "in_vendita",
              venduta_a=7900 if fn == "conti" else None)
    _lavoro_interno(db, p, g, [("ricambio", 1, 100, 100)])
    if fn == "stock":
        assert D.stock(db, q, a)["auto"] == [] and D.stock(db, p, a)["totale"] == 1
    elif fn == "conti":
        assert D.conti(db, q, a)["auto_vendute"] == 0 and D.conti(db, p, a)["auto_vendute"] == 1
    elif fn == "costo_lavori":
        assert D.costo_lavori(db, q, g) == 0 and D.costo_lavori(db, p, g) == 100
    else:
        with pytest.raises(D.Errore):
            getattr(D, fn)(db, q, {"id": g, **a} if "testo" not in a else a)
        r = db.execute("SELECT stato, prezzo FROM gestionale_auto WHERE id=%s", (g,)).fetchone()
        assert r == {"stato": "in_vendita", "prezzo": 8000}


# ====================================================================== simulazioni: mesi tipo di un salone
_MODELLI = [("Fiat", "Panda", None), ("Fiat", "500", "1.2 Lounge"), ("Volkswagen", "Golf", "2.0 TDI"), ("Volkswagen", "Polo", None),
            ("Renault", "Clio", "1.5 dCi"), ("Peugeot", "208", None), ("Toyota", "Yaris", "Hybrid"), ("Ford", "Fiesta", None),
            ("Opel", "Corsa", None), ("Dacia", "Sandero", "Stepway"), ("BMW", "Serie 1", "116d"), ("Audi", "A3", "Sportback"),
            ("Citroen", "C3", None), ("Kia", "Sportage", None), ("Hyundai", "i20", None), ("Skoda", "Octavia", "Wagon")]
_COLORI = ["bianca", "nera", "grigia", "rossa", "blu", None]


def _simula(db, seed: int, n_auto: int):
    rnd = random.Random(seed)
    did, vicino = _salone(db, f"Sim {seed}"), _salone(db, f"Vicino {seed}")
    # --- acquisti: lo stock di inizio mese (anno >= 2007, km <= 150.000, come le regole del sito)
    auto = []
    for i in range(n_auto):
        marca, modello, vers = rnd.choice(_MODELLI)
        comprata = rnd.randrange(4000, 25000, 100)
        auto.append(dict(marca=marca, modello=modello, versione=vers, anno=rnd.randint(2007, 2023), km=rnd.randint(5000, 150000),
                         comprata=comprata if rnd.random() > 0.08 else None,
                         prezzo=int(comprata * rnd.uniform(1.15, 1.35)) // 100 * 100,
                         giorni=rnd.choice([0, 3, 15, 29, 30, 45, 59, 60, 61, 75, 90, 120]),
                         targa=f"S{chr(65 + seed % 26)}{i:03d}{chr(65 + i % 26)}{chr(66 + seed % 20)}",
                         colore=rnd.choice(_COLORI),
                         mercato=({"consiglio": "in_linea", "mercato": comprata + 2000} if rnd.random() < 0.4 else None)))
    ids = _molte_auto(db, did, auto)
    for a, g in zip(auto, ids):
        a["id"], a["stato"], a["costo"], a["venduta_a"] = g, "in_vendita", 0.0, None
    _molte_auto(db, vicino, [dict(marca=a["marca"], modello=a["modello"], targa=a["targa"], prezzo=a["prezzo"],
                                  comprata=a["comprata"], giorni=a["giorni"]) for a in auto[:3]])
    # annunci pubblicati e proposte alla rete
    pubblicate = [a for a in auto if rnd.random() < 0.4]
    if pubblicate:
        from tests.pg_vero import _lit
        val = []
        for a in pubblicate:
            for po in rnd.sample(["subito", "autoscout24", "facebook", "automobile"], rnd.randint(1, 3)):
                val.append(f"({a['id']}, {did}, {_lit(po)}, 'pubblicato', {_lit('https://x.example/' + po + '/' + str(a['id']))}, {a['prezzo']})")
            a["canali"] = True
        db.execute("INSERT INTO gestionale_canali (auto_id, dealer_id, portale, stato, url, prezzo) VALUES " + ", ".join(val))
    proposte = [a for a in auto if a["giorni"] >= 60][:3]
    if proposte:
        db.execute("INSERT INTO gestionale_proposte (auto_id, dealer_id, giorni, prezzo) VALUES " +
                   ", ".join(f"({a['id']}, {did}, {a['giorni']}, {a['prezzo']})" for a in proposte))
    # --- lavori di preparazione (SQL diretto per tutti, più due a voce con le funzioni di Studio)
    for a in rnd.sample(auto, max(2, n_auto // 4)):
        righe = [(rnd.choice(["ricambio", "altro", "manodopera"]), rnd.choice([1, 2, 4]), rnd.randrange(20, 400, 5),
                  rnd.choice([None, rnd.randrange(10, 300, 5)])) for _ in range(rnd.randint(1, 3))]
        stato = rnd.choice(["in_lavorazione", "pronto", "consegnato", "annullato"])
        _lavoro_interno(db, did, a["id"], righe, stato=stato)
        if stato != "annullato":
            a["costo"] += sum(q * (c if c is not None else pz) for t, q, pz, c in righe if t in ("ricambio", "altro"))
    for a in auto[:2]:
        l = D.apri_lavoro(db, did, {"descrizione": "Igienizzazione", "auto_salone_id": a["id"]})
        D.aggiungi_riga(db, did, {"lavoro_id": l["numero"], "tipo": "altro", "descrizione": "Ozono", "prezzo": 45, "costo": 25})
        a["costo"] += 25
    # --- un lavoro di un cliente (incasso dell'officina)
    lc = D.apri_lavoro(db, did, {"descrizione": "Tagliando", "cliente": f"Cliente {seed}", "targa": f"CL{seed:03d}AA"})
    D.aggiungi_riga(db, did, {"lavoro_id": lc["numero"], "descrizione": "Olio", "costo": 30, "prezzo": 55})
    D.cambia_stato_lavoro(db, did, {"lavoro_id": lc["numero"], "stato": "consegnato"})
    # --- ribassi: le auto ferme da 60 giorni scendono del 5% (per targa detta a voce, o per id)
    ferme = [a for a in auto if a["giorni"] >= 60]
    for k, a in enumerate(ferme[:3]):
        nuovo = int(a["prezzo"] * 0.95) // 100 * 100
        arg = {"testo": a["targa"][:2] + " " + a["targa"][2:5] + " " + a["targa"][5:]} if k % 2 else {"id": a["id"]}
        out = D.cambia_prezzo(db, did, {**arg, "prezzo": f"{nuovo:,}".replace(",", ".")})
        assert out["adesso"] == nuovo and out["prima"] == a["prezzo"]
        a["prezzo"], a["mercato"] = nuovo, None
    with pytest.raises(D.Errore):                                       # un ribasso sbagliato non passa
        D.cambia_prezzo(db, did, {"id": auto[0]["id"], "prezzo": 99})
    # --- vendite del mese
    vendute = rnd.sample(auto, max(3, min(6, n_auto // 6)))
    formati = [lambda x: x, lambda x: f"{x:,}".replace(",", "."), lambda x: f"{x:,} €".replace(",", " "), lambda x: None]
    for k, a in enumerate(vendute):
        prezzo = a["prezzo"] - rnd.randrange(0, 800, 50)
        f = formati[k % len(formati)]
        out = D.vendi_auto(db, did, {"id": a["id"], "prezzo_vendita": f(prezzo)})
        a["stato"] = "venduta"
        a["venduta_a"] = prezzo if f(prezzo) is not None else None
        assert out["venduta_a"] == a["venduta_a"]
        assert out["annunci_da_togliere"] == db.execute(
            "SELECT count(*) AS n FROM gestionale_canali WHERE auto_id=%s AND url IS NOT NULL AND stato='pubblicato'",
            (a["id"],)).fetchone()["n"]
        if a["venduta_a"] and a["comprata"]:
            assert out["margine"] == int(a["venduta_a"] - a["comprata"] - a["costo"])
    rip = D.vendi_auto(db, did, {"id": vendute[0]["id"]})                # vendita ripetuta: non cambia nulla
    assert rip["gia_venduta"] and rip["venduta_a"] == vendute[0]["venduta_a"]
    # --- controlli: lo stock, i conti e il gestionale dicono la stessa cosa del modello
    tutte = _per_id(D.stock(db, did, {"stato": "tutte"}))
    assert len(tutte) == n_auto
    for a in auto:
        x = tutte[a["id"]]
        assert x["stato"] == a["stato"]
        assert x["costo_lavori"] == round(a["costo"], 2), (seed, a)
        incasso = a["venduta_a"] or a["prezzo"]
        atteso = int(incasso - a["comprata"] - a["costo"]) if a["comprata"] else None
        assert x["margine_previsto"] == atteso
        assert x["prezzo_giusto"] == (a["mercato"]["mercato"] if a["mercato"] else None)
    in_vendita = [a for a in auto if a["stato"] == "in_vendita"]
    st = D.stock(db, did, {})
    assert st["totale"] == len(in_vendita) and st["valore_vendita"] == sum(a["prezzo"] for a in in_vendita)
    assert st["ferme_oltre_60"] == sum(1 for a in in_vendita if a["giorni"] >= 60)
    assert D.stock(db, did, {"ferme_da_giorni": 60})["totale"] == st["ferme_oltre_60"]
    c = D.conti(db, did, {"periodo": "mese"})
    vend = [a for a in auto if a["stato"] == "venduta"]
    assert c["auto_vendute"] == len(vend)
    assert c["incasso_auto"] == sum(a["venduta_a"] or a["prezzo"] for a in vend)
    assert c["margine_auto"] == int(sum((a["venduta_a"] or a["prezzo"]) - a["comprata"] - a["costo"] for a in vend if a["comprata"]))
    assert c["auto_senza_prezzo_acquisto"] == sum(1 for a in vend if not a["comprata"])
    assert c["officina_lavori_chiusi"] == 1 and c["officina_imponibile"] == 55          # solo il cliente
    assert c["stock_in_vendita"] == len(in_vendita)
    # gestionale: proposte ritirate per le vendute, coda "togli ovunque" solo per le vendute con annunci
    righe = {r["id"]: r for r in db.execute(
        "SELECT g.id, g.togli_ovunque_dal IS NOT NULL AS coda, "
        "(SELECT count(*) FROM gestionale_proposte x WHERE x.auto_id=g.id AND x.stato='nuova') AS proposte "
        "FROM gestionale_auto g WHERE g.dealer_id=%s", (did,)).fetchall()}
    for a in auto:
        venduta = a["stato"] == "venduta"
        assert righe[a["id"]]["coda"] == (venduta and bool(a.get("canali"))), a
        if venduta:
            assert righe[a["id"]]["proposte"] == 0
    # testo ambiguo o venduta: _auto_salone non sceglie a caso
    for a in vend[:2]:
        with pytest.raises(D.Errore):
            D._auto_salone(db, did, {"testo": a["targa"]})
    # il vicino non è stato toccato
    sv = D.stock(db, vicino, {"stato": "tutte"})
    assert sv["totale"] == 3 and all(x["stato"] == "in_vendita" and x["costo_lavori"] == 0 for x in sv["auto"])
    assert D.conti(db, vicino, {"periodo": "mese"})["auto_vendute"] == 0


@pytest.mark.parametrize("seed, n_auto", [(1, 20), (2, 25), (3, 30), (4, 35), (5, 40), (6, 45), (7, 50), (8, 55), (9, 60),
                                          (10, 22), (11, 33), (12, 48)])
def test_simulazione_mese(db, seed, n_auto):
    _simula(db, seed, n_auto)
