"""Skovo Studio, area "auto-come-skovo" (12/12): le auto del deal finder in Studio, come su Skovo.

Le auto vengono SOLO dal deal finder (app._items_affari, filtri del sito di ricerche_salvate.filtra), con voto e tempo
di vendita (trattativa.rivendita), numero del venditore solo sì/no, "Avvisami quando esce" = ricerca salvata del sito,
"Comprata" = gestionale_comprata.importa, appuntamento = app.richiedi_appuntamento (questi due con il sì del titolare).
Ogni strumento di Jarvis ha il suo test; le rotte girano su un Postgres vero temporaneo (tests/pg_vero; se non c'è i
test con il database non fanno nulla). Niente rete, niente AI vera (modello finto)."""
from __future__ import annotations

import json
import types
from datetime import datetime, timedelta, timezone

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder.web import app as A
from dealfinder.web import gestionale as G
from dealfinder.web import gestionale_comprata as GC
from dealfinder.web import studio_api as SA
from dealfinder.web import studio_auto as SAU
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_moduli as M
from dealfinder.web import trattativa as T

TEL = "333 765 4321"
ADESSO = datetime.now(timezone.utc)
PV = lambda m, M_=14000: {"margine": m, "M": M_, "R": M_ - 600, "R_finale": M_ - 700, "categoria": "opportunita",
                          "soglia": 1500, "n": 9}


def _auto(i, marca, modello, prezzo, margine, anno=2018, km=90000, carb="diesel", zona="Monza (MB)", **kw):
    """Un'auto dell'elenco del sito (come app._items_affari)."""
    return {"id": i, "marca": marca, "modello": modello, "nome": f"{marca} {modello} 1.6", "anno": anno, "km": km,
            "carb": carb, "cambio": "manuale", "zona": zona, "area": "milano", "geo": [45.58, 9.27], "fonte": "Subito",
            "prezzo": prezzo, "mercato": prezzo + margine + 1500, "rip_lo": 0, "rip_hi": 0, "danno": "nessuno",
            "incidentata": False, "pv": PV(margine, prezzo + margine + 1500) if margine is not None else None,
            "foto": f"/api/foto/{i}/0", "n_foto": 5, "visto_dal": (ADESSO - timedelta(days=2)).isoformat(),
            "nuova": None, "aperta": False, **kw}


SITO = [
    _auto(101, "Volkswagen", "Golf", 12900, 2200, km=120000),
    _auto(102, "Volkswagen", "Golf", 14500, 1900, km=80000, anno=2019),
    _auto(103, "Volkswagen", "Golf", 17900, 3100, km=60000, anno=2020),                 # sopra i 15.000
    _auto(104, "Volkswagen", "Golf", 11900, 2500, carb="benzina"),                      # benzina
    _auto(105, "Fiat", "Panda", 6900, 1700, km=70000, avviso_verifica=True),
    _auto(106, "BMW", "Serie 1", 13900, 2600, km=110000, chat_subito=True),
    _auto(107, "Volkswagen", "Golf", 9900, 1600, trattare={"margine": 1600, "sconto": 500, "prezzo_obiettivo": 9400}),
]


# ------------------------------------------------------------------ database di prova
_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_comodo_auto")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, role TEXT, "
                       "active BOOLEAN DEFAULT true, permessi TEXT[] DEFAULT '{studio,auto}', lat REAL, lon REAL)")
            db.execute("INSERT INTO dealers (name, email, lat, lon) VALUES ('WRC Auto', 'wrc@example.it', 45.53, 9.23), "
                       "('Altro Salone', 'a@example.it', NULL, NULL)")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            db.execute("CREATE TABLE listings (id BIGINT PRIMARY KEY, source TEXT, url TEXT, title TEXT, description TEXT, "
                       "make TEXT, model TEXT, version_raw TEXT, year INT, mileage_km INT, fuel TEXT, gearbox TEXT, "
                       "power_kw REAL, province TEXT, price_eur INT, seller_type TEXT DEFAULT 'privato', "
                       "status TEXT DEFAULT 'attivo', dati_auto JSONB)")
            db.execute("CREATE TABLE listing_photos (listing_id BIGINT, position INT, source_url TEXT)")
            db.execute("CREATE TABLE photo_cache (listing_id BIGINT, position INT, content BYTEA, "
                       "saved_at TIMESTAMPTZ NOT NULL DEFAULT now(), PRIMARY KEY (listing_id, position))")
            db.execute("CREATE TABLE dealer_feedback (id BIGSERIAL PRIMARY KEY, listing_id BIGINT, dealer_id BIGINT, "
                       "status TEXT, reason TEXT, bought_eur INT, sold_eur INT, days_to_sell INT, "
                       "at TIMESTAMPTZ NOT NULL DEFAULT now())")
            db.execute("CREATE TABLE aziende_abbonati (dealer_id BIGINT PRIMARY KEY, dati JSONB)")
            pg_vero.migra(db, "069_ricerche_salvate.sql")
            pg_vero.migra_studio(db)
            for c in SITO:
                db.execute("INSERT INTO listings (id, source, url, title, description, make, model, year, mileage_km, fuel, "
                           "gearbox, province, price_eur) VALUES (%s,'subito',%s,%s,%s,%s,%s,%s,%s,%s,'Manuale','MB',%s)",
                           (c["id"], f"https://www.subito.it/auto/{c['id']}.htm", c["nome"],
                            f"Vendo {c['nome']}, chiamare al {TEL}" if c["id"] != 106 else "Vendo, scrivetemi in chat",
                            c["marca"].lower(), c["modello"].lower(), c["anno"], c["km"], c["carb"], c["prezzo"]))
        _PG["db"] = db
    return _PG["db"]


@pytest.fixture
def db(monkeypatch):
    d = _db()
    if d is None:
        pytest.skip("Postgres non disponibile")
    for t in ("ricerche_notifiche", "ricerche_salvate", "ricerche_auto_viste", "studio_avvisi", "studio_azioni",
              "studio_conversazioni", "gestionale_auto", "dealer_feedback", "aziende_abbonati"):
        d.execute(f"DELETE FROM {t}")
    d.execute("UPDATE dealers SET permessi='{studio,auto}', role=NULL")
    # entrate sul sito: la 102 un'ora fa (nuova), le altre tre giorni fa
    for c in SITO:
        quando = ADESSO - (timedelta(hours=1) if c["id"] == 102 else timedelta(days=3))
        d.execute("INSERT INTO ricerche_auto_viste (listing_id, prima_at) VALUES (%s, %s)", (c["id"], quando.isoformat()))
    SAU._extra.clear()
    SAU._ultima.clear()
    SAU._ultimo_controllo.clear()
    monkeypatch.setattr(A, "connect", lambda: d)
    monkeypatch.setattr(A, "_items_affari", lambda user: [dict(x) for x in SITO] if user["id"] == 1 else [])
    monkeypatch.setattr(A, "_elenco_per", lambda did, admin=False: [dict(x) for x in SITO] if did == 1 else [])
    monkeypatch.setattr(A, "permessi_di", lambda conn, user: ["studio", "auto"] if user["id"] == 1 else ["studio"])
    monkeypatch.setattr(A, "puo_vedere_auto", lambda conn, did: True)
    monkeypatch.setattr(D, "in_silenzio", lambda t=None: False)
    # statistiche di vendita (in memoria nel sito): Golf diesel veloce, il resto niente
    monkeypatch.setattr(T, "rivendita", lambda make, model, fuel, anno, km=None, **k: (
        {"voto": 9 if anno and anno >= 2019 else 7, "giorni_vendita": 12 if anno and anno >= 2019 else 21, "giorni_veloci": 6,
         "velocita": "veloce", "concorrenza": "poca"} if model == "golf" else None))
    return d


def _client(chi=1):
    def richiede(request, permesso):
        assert permesso == "studio"
        return {"id": chi, "role": "commerciante"}
    A_richiede = A.richiede
    A.richiede = richiede
    return TestClient(Starlette(routes=list(SA.ROTTE), exception_handlers={A.HTTPError: A.http_error})), A_richiede


@pytest.fixture
def client(db):
    c, prima = _client(1)
    yield c
    A.richiede = prima


def _senza_numero(x):
    t = json.dumps(x, default=str).replace(" ", "")
    assert "3337654321" not in t and "tel:" not in t, "numero del privato in chiaro"


# ================================================================== registro del modulo
def test_modulo_registrato_e_strumenti_unici():
    assert "auto" in M.MODULI and SAU in M.moduli()
    nomi = [t["name"] for t in C.tools()]
    assert len(nomi) == len(set(nomi))
    for n in ("cerca_affari", "dettaglio_auto", "avvisami_auto", "ricerche_salvate", "novita_ricerche",
              "appuntamento_privato", "auto_comprata"):
        assert n in nomi
    g = C._gestori(lambda *x: None, lambda *x: None)
    assert g["cerca_affari"] is SAU.t_cerca and g["dettaglio_auto"] is SAU.t_dettaglio     # il modulo vince sul vecchio
    assert C.conferme() >= {"appuntamento_privato", "auto_comprata"}
    assert "avvisami_auto" in M.prompt() and "studio_auto.js" in M.script()
    assert any(n == "ricerche_auto" for n, _f in M.controlli())
    assert {r.path for r in SA.ROTTE} >= {"/api/studio/auto", "/api/studio/auto/novita"}


def test_filtri_dalle_parole():
    f = SAU.filtri_da({"marca": "vw", "modello": "golf", "carburante": "gasolio", "prezzo_max": "15.000", "zona": "Lombardia"}, SITO)
    assert f["marche"] == ["Volkswagen"] and f["modello"] == "Golf" and f["carb"] == ["diesel"]
    assert f["max"] == 15000 and f["zona"] == "milano"
    f = SAU.filtri_da({"modello": "serie1"}, SITO)                  # senza marca: la deduce dal modello
    assert f["marche"] == ["BMW"] and f["modello"] == "Serie 1"
    assert SAU._quando(["2026-12-14 10:10", "2026-12-15T16:40", "domani"]) == [
        {"giorno": "2026-12-14", "ora": "10:00"}, {"giorno": "2026-12-15", "ora": "16:30"}]


# ================================================================== rotte della pagina
def test_rotta_auto_come_skovo(client):
    r = client.get("/api/studio/auto", params={"marca": "Volkswagen", "modello": "Golf", "carburante": "diesel",
                                               "prezzo_max": 15000, "ordina": "prezzo"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert [a["id"] for a in d["auto"]] == [101, 102]              # regole del sito: niente benzina, >15.000, da trattare
    a = {x["id"]: x for x in d["auto"]}
    assert a[102]["voto"] == 9 and a[102]["giorni_vendita"] == 12 and a[102]["nuova"] is True
    assert a[101]["nuova"] is False and a[101]["telefono"] is True and a[101]["venditore"] == "privato"
    assert a[101]["guadagno"] == "+2.200 €" and a[101]["gain"] == 2200          # gainTxt e numeri del sito
    assert d["nome"].startswith("Golf") and d["totale"] == 2
    _senza_numero(d)
    # ordinamenti
    ids = lambda o: [x["id"] for x in client.get("/api/studio/auto", params={"ordina": o}).json()["auto"]]
    assert ids("margine")[0] == 103 and ids("km")[0] == 103 and ids("prezzo")[0] == 105
    assert ids("voto")[:2] == [103, 102] and ids("nuove")[0] == 102
    # solo le auto scelte (per le novità delle ricerche)
    assert [x["id"] for x in client.get("/api/studio/auto", params={"ids": "106,105"}).json()["auto"]] == [106, 105]
    sc = client.get("/api/studio/auto", params={"ids": "106"}).json()["auto"][0]
    assert sc["chat_subito"] is True and sc["telefono"] is False


def test_rotta_sezioni_e_novita(client):
    tr = client.get("/api/studio/auto", params={"sezione": "trattare"}).json()["auto"]
    assert [x["id"] for x in tr] == [107]
    nuove = client.get("/api/studio/auto", params={"nuove_ore": 6}).json()["auto"]
    assert [x["id"] for x in nuove] == [102]


def test_senza_accesso_alle_auto(db):
    c, prima = _client(2)
    try:
        r = c.get("/api/studio/auto")
        assert r.status_code == 400 and "accesso alle auto" in r.json()["errore"]
        assert c.get("/api/studio/auto/novita").status_code == 400
    finally:
        A.richiede = prima


# ================================================================== strumenti di Jarvis
class _B:
    def __init__(self, **kw):
        self.__dict__.update(kw)

    def model_dump(self):
        return dict(self.__dict__)


def _risposta(blocchi, stop):
    return types.SimpleNamespace(content=blocchi, stop_reason=stop, usage=types.SimpleNamespace(input_tokens=5, output_tokens=5))


def _jarvis(db, testo, chiamate, finale="Ecco."):
    """Il modello finto: chiama gli strumenti `chiamate` [(nome, input)], poi risponde `finale`. Ritorna (out, cosa ha
    visto il modello)."""
    visti = []
    copione = [_risposta([_B(type="tool_use", id=f"t{i}", name=n, input=a) for i, (n, a) in enumerate(chiamate)], "tool_use"),
               _risposta([_B(type="text", text=finale)], "end_turn")]

    def crea(**kw):
        visti.append(kw["messages"])
        return copione.pop(0)
    out = C.chiedi(db, {"id": 1, "role": "commerciante"}, testo, crea=crea)
    return out, visti


def test_jarvis_cerca_mostra_le_schede(db):
    out, visti = _jarvis(db, "cercami una Golf diesel sotto 15.000",
                         [("cerca_affari", {"marca": "vw", "modello": "golf", "carburante": "diesel", "prezzo_max": 15000})],
                         "Ne ho trovate 2: la migliore è la Golf del 2019 a 14.500 €.")
    assert out["passi"] == ["cerca_affari"] and out["aggiorna"] == ["auto"]
    sch = out["schermo"]["auto"]
    assert sch["filtri"]["modello"] == "Golf" and sch["filtri"]["max"] == 15000 and sch["totale"] == 2
    assert [a["id"] for a in out["auto"]] == [101, 102] and out["auto"][0]["ha_numero"] is True
    visto = json.dumps(visti[-1][-1]["content"])                  # il risultato dello strumento dato al modello
    assert "_schermo" not in visto and "voto" in visto
    _senza_numero(out)
    _senza_numero(visto)
    ctx = C.contesto(db, 1)
    assert [x["id"] for x in ctx["italia"]] == [101, 102]          # "la seconda" = la 102
    assert SAU._ultima[1]["modello"] == "Golf"


def test_jarvis_cosa_ce_di_nuovo_oggi(db):
    out, _v = _jarvis(db, "cosa c'è di nuovo oggi", [("cerca_affari", {"nuove_ore": 24, "ordina": "nuove"})])
    assert [a["id"] for a in out["auto"]] == [102] and out["auto"][0]["nuova"] is True


def test_dettaglio_auto(db, monkeypatch):
    finto = dict(SITO[1], tel=True, privato=True, controlli=["Chilometraggio da verificare col libretto"],
                 pezzi=[{"pezzo": "Pastiglie"}], valutazione={"totale_costi": 600},
                 trattativa={"voto": 7, "giorni_in_vendita": 34, "ribassi": 2, "sceso_euro": 800, "prezzo_iniziale": 15300,
                             "comportamento": {"sintesi": "Si può trattare bene", "attesa": "Vuole chiudere."},
                             "mercato": {"giorni_vendita": 12, "in_vendita": 8, "concorrenza": "poca"},
                             "prezzi": {"apertura": 13600},
                             "storico": [{"data": "2026-11-01", "prezzo": 15300}, {"data": "2026-11-20", "prezzo": 14500}]},
                 perizia={"giudizio": "affare", "giorni_vendita": 15}, avviso_verifica=False)
    chiesti = []
    monkeypatch.setattr(SAU, "dettaglio", lambda conn, user, lid: chiesti.append(lid) or dict(finto))
    _jarvis(db, "cercami le golf", [("cerca_affari", {"modello": "golf", "carburante": "diesel", "prezzo_max": 15000})])
    out, visti = _jarvis(db, "dimmi tutto della seconda: è una truffa? quanto ci guadagno?",
                         [("dettaglio_auto", {"posizione": 2})])
    assert chiesti == [102] and out["schermo"] == {"auto_aperta": 102}
    d = json.loads(visti[-1][-1]["content"][0]["content"])
    assert d["margine"] == 1900 and d["prezzo_mercato"] == finto["pv"]["M"] and d["ha_numero"] is True
    assert d["trattativa"]["voto"] == 7 and d["trattativa"]["offerta_consigliata"] == 13600
    assert d["storico_prezzo"][-1]["prezzo"] == 14500 and d["vendibilita"]["giorni_vendita"] == 12
    assert d["controlli"] and d["perizia"]["giudizio"] == "affare"
    _senza_numero(d)
    out, _v = _jarvis(db, "e la decima?", [("dettaglio_auto", {"posizione": 10})])
    assert "non ho capito quale auto" in json.dumps(_v[-1][-1]["content"], ensure_ascii=False)


def test_avvisami_e_ricerche_salvate(db):
    _jarvis(db, "golf diesel sotto 15000", [("cerca_affari", {"modello": "golf", "carburante": "diesel", "prezzo_max": 15000})])
    out, visti = _jarvis(db, "avvisami appena esce una Golf così", [("avvisami_auto", {"come_ultima": True})])
    r = db.execute("SELECT nome, filtri FROM ricerche_salvate WHERE dealer_id=1").fetchall()
    assert len(r) == 1 and r[0]["filtri"]["modello"] == "Golf" and r[0]["filtri"]["max"] == 15000
    assert out["schermo"]["auto"]["filtri"]["modello"] == "Golf"
    d = json.loads(visti[-1][-1]["content"][0]["content"])
    assert d["ok"] and d["auto_adesso"] == 2 and "email" in d
    # come un'auto vista
    _jarvis(db, "avvisami per una panda come questa", [("avvisami_auto", {"come_auto_id": 105})])
    # senza niente: errore chiaro
    _o, v = _jarvis(db, "avvisami", [("avvisami_auto", {})])
    assert "almeno la marca" in json.dumps(v[-1][-1]["content"], ensure_ascii=False)
    # elenco, poi "togli l'avviso della Golf"
    out, v = _jarvis(db, "le mie ricerche salvate", [("ricerche_salvate", {})])
    el = json.loads(v[-1][-1]["content"][0]["content"])
    assert el["totale"] == 2 and {x["nome"].split()[0] for x in el["ricerche"]} == {"Golf", "Panda"}
    out, v = _jarvis(db, "togli l'avviso della Golf", [("ricerche_salvate", {"togli": "golf"})])
    assert json.loads(v[-1][-1]["content"][0]["content"])["tolta"].startswith("Golf")
    assert [x["nome"].split()[0] for x in SAU._rs().elenco(db, 1)] == ["Panda"]


def test_novita_ricerche_e_avvisi(db, client):
    RS = SAU._rs()
    rid = RS.crea(db, 1, {"filtri": {"marche": ["Volkswagen"], "modello": "Golf"}})["id"]
    db.execute("UPDATE ricerche_salvate SET attiva_dal=%s WHERE id=%s", ((ADESSO - timedelta(hours=3)).isoformat(), rid))
    out, v = _jarvis(db, "cosa è uscito dalle mie ricerche", [("novita_ricerche", {})])
    d = json.loads(v[-1][-1]["content"][0]["content"])
    assert d["auto_nuove"] == 1 and d["ricerche_con_novita"][0]["auto"][0]["id"] == 102
    assert out["schermo"]["auto"]["ids"] == [102]
    # la pagina chiede le novità: un avviso una volta sola, da far dire a Jarvis
    r = client.get("/api/studio/auto/novita").json()
    assert [x["auto_id"] for x in r["da_dire"]] == [102] and r["silenzio"] is False
    SAU._ultimo_controllo.clear()
    assert client.get("/api/studio/auto/novita").json()["da_dire"] == []          # già avvisata
    av = db.execute("SELECT tipo, titolo, dati FROM studio_avvisi WHERE dealer_id=1").fetchall()
    assert len(av) == 1 and av[0]["tipo"] == "affare_it" and "Golf" in av[0]["titolo"]
    _senza_numero(av)
    # automazioni in sottofondo: niente doppioni
    assert SAU._controllo_automazioni(db, 1, D.ora()) == 0


def test_novita_mai_di_notte(db, monkeypatch):
    RS = SAU._rs()
    rid = RS.crea(db, 1, {"filtri": {"marche": ["Volkswagen"]}})["id"]
    db.execute("UPDATE ricerche_salvate SET attiva_dal=%s WHERE id=%s", ((ADESSO - timedelta(hours=3)).isoformat(), rid))
    monkeypatch.setattr(D, "in_silenzio", lambda t=None: True)
    assert SAU.controlla_ricerche(db, 1) == []
    assert db.execute("SELECT count(*) AS n FROM studio_avvisi").fetchone()["n"] == 0


def test_appuntamento_privato_con_conferma(db, monkeypatch):
    chiesti = []
    monkeypatch.setattr(A, "richiedi_appuntamento", lambda user, lid, data: chiesti.append((user["id"], lid, data))
                        or ({"ok": True, "id": 77, "scartate": []}, 200))
    domani = (A._ora_roma() + timedelta(days=2)).date().isoformat()
    # senza i dati dell'azienda: lo dice subito, prima del sì
    out, _v = _jarvis(db, "fissami un appuntamento", [("appuntamento_privato", {"id": 102, "quando": [f"{domani} 10:00"]})])
    assert out["azione"] is None and "dati della tua azienda" in json.dumps(_v[-1][-1]["content"], ensure_ascii=False)
    db.execute("INSERT INTO aziende_abbonati (dealer_id, dati) VALUES (1, %s::jsonb)",
               (json.dumps({"nome_azienda": "WRC Auto", "indirizzo": "Via Milano 10", "comune": "Sesto", "provincia": "MI",
                            "referente": "Mario Rossi", "cellulare": "3401112222"}),))
    out, _v = _jarvis(db, "fissami un appuntamento col privato della golf", [("appuntamento_privato", {"id": 102, "quando": [f"{domani} 10:00"]})])
    assert out["azione"] and "appuntamento" in out["azione"]["riassunto"] and "confermi" in out["risposta"].lower()
    assert chiesti == []                                            # niente prima del sì
    fine = C.chiedi(db, {"id": 1, "role": "commerciante"}, "sì")
    assert fine["ok"] and chiesti == [(1, 102, {"proposte": [{"giorno": domani, "ora": "10:00"}], "nota": None})]
    assert fine["schermo"] == {"auto_aperta": 102} and "appuntamento" in fine["risposta"]


def test_auto_comprata_con_conferma(db, monkeypatch):
    monkeypatch.setattr(G, "_in_sottofondo", lambda fn, *a: None)
    monkeypatch.setattr(G, "scrivi_annuncio", lambda a, chiedi=None, disponibile=None: {
        "titolo": f"{a['marca']} {a['modello']}", "descrizione": "Pronta in salone.", "scritto_da": "ai"})
    out, _v = _jarvis(db, "l'ho comprata la golf del 2019 a 13.800", [("auto_comprata", {"id": 102, "prezzo": 13800})])
    assert out["azione"] and "comprata" in out["azione"]["riassunto"] and "13.800" in out["azione"]["riassunto"]
    assert db.execute("SELECT count(*) AS n FROM gestionale_auto").fetchone()["n"] == 0
    fine = C.chiedi(db, {"id": 1, "role": "commerciante"}, "sì, confermo")
    assert fine["ok"], fine
    g = db.execute("SELECT dealer_id, marca, modello, origine_id FROM gestionale_auto").fetchall()
    assert len(g) == 1 and g[0]["dealer_id"] == 1 and g[0]["origine_id"] == "102"
    assert fine["schermo"]["comprata"] == 102 and fine["schermo"]["gestionale"].startswith("/gestionale#auto=")
    fb = db.execute("SELECT status, bought_eur FROM dealer_feedback").fetchall()
    assert fb == [{"status": "comprata", "bought_eur": 13800}]
    # una seconda volta: già nel gestionale (la stessa regola del sito)
    # ondata 3: lo dice subito, senza chiedere un sì per niente
    out2, v2 = _jarvis(db, "segnala comprata", [("auto_comprata", {"id": 102})])
    assert out2["azione"] is None and "già nel tuo gestionale" in json.dumps(v2[-1][-1]["content"], ensure_ascii=False)
    # un'auto che non è sul sito: no
    _o, v = _jarvis(db, "comprata la 999", [("auto_comprata", {"id": 999})])
    assert "non è più disponibile" in json.dumps(v[-1][-1]["content"], ensure_ascii=False)


def test_rotta_comprata_del_sito_invariata(db, monkeypatch):
    """La rotta del sito usa la stessa funzione (refactor di gestionale_comprata.importa)."""
    monkeypatch.setattr(G, "_in_sottofondo", lambda fn, *a: None)
    monkeypatch.setattr(G, "scrivi_annuncio", lambda a, chiedi=None, disponibile=None: {
        "titolo": "Golf", "descrizione": "Pronta.", "scritto_da": "ai"})
    monkeypatch.setattr(A, "richiede", lambda r, p: {"id": 1, "role": "commerciante"})
    c = TestClient(Starlette(routes=list(GC.ROTTE), exception_handlers={A.HTTPError: A.http_error}))
    r = c.post("/api/gestionale/da_sito/101", json={"comprata_a": 12000})
    assert r.status_code == 201 and r.json()["gia"] is False
    r = c.post("/api/gestionale/da_sito/101", json={})
    assert r.status_code == 200 and r.json()["gia"] is True
    assert c.post("/api/gestionale/da_sito/555", json={}).status_code == 404


def test_che_mi_piacciono_con_i_gusti(client, monkeypatch):
    """Unione 12/12: il segnaposto (che cercava ordina_per_gusti in studio_tutto) è superato: "che mi piacciono" usa
    studio_gusti.ordina_per_gusti(lista, studio_gusti.profilo(conn, did)) su TUTTE le schede di Occasioni.
    Profilo vuoto = l'ordine resta com'è; un profilo che ama le BMW e non vuole le Citroën le riordina e le toglie."""
    from dealfinder.web import studio_gusti as GU
    monkeypatch.setattr(GU, "profilo", lambda conn, did, nuovo=False: {})
    base = [x["id"] for x in client.get("/api/studio/auto", params={"ordina": "prezzo"}).json()["auto"]]
    assert [x["id"] for x in client.get("/api/studio/auto", params={"ordina": "prezzo", "che_mi_piacciono": 1}).json()["auto"]] == base
    monkeypatch.setattr(GU, "profilo", lambda conn, did, nuovo=False: {"marche": {"bmw": 5}, "modelli": {}, "no": {}})
    r = client.get("/api/studio/auto", params={"ordina": "prezzo", "che_mi_piacciono": "true"}).json()["auto"]
    ids = [x["id"] for x in r]
    assert ids[0] == 106 and sorted(ids) == sorted(base) and r[0]["gusti"]["punti"] > r[-1]["gusti"]["punti"]


def test_casella_unica_modello_come_marca():
    f = SAU.filtri_da({"marca": "golf"}, SITO)
    assert f["marche"] == ["Volkswagen"] and f["modello"] == "Golf"
    f = SAU.filtri_da({"marca": "bmw", "modello": "serie 1"}, SITO)
    assert f["marche"] == ["BMW"] and f["modello"] == "Serie 1"


# ================================================================== la pagina nel browser (Playwright, API finte)
def _sim():
    import os
    import shutil
    import subprocess
    from pathlib import Path
    node = shutil.which("node")
    radice = Path(__file__).resolve().parent.parent
    if not node or subprocess.run([node, "-e", "require('playwright')"], cwd=radice, capture_output=True, timeout=60).returncode:
        return None
    return node, radice, os


def test_pagina_occasioni_nel_browser(tmp_path):
    """tests/studio_auto_sim.js: schede come Skovo (k5, voto, tempo di vendita, contatto sì/no, 4 tasti), ricerca a
    voce che riempie il pannello, scheda completa, contatto con link pronti, avvisami, comprata e appuntamento con
    conferma, filtri e ordine, tempo reale (nuova, prezzo cambiato, sparita, Jarvis lo dice ma mai di notte),
    niente richieste con la pagina nascosta, XSS, errori. Telefono 390x844 e computer 1366x800, chiaro e scuro."""
    import subprocess
    s = _sim()
    if not s:
        pytest.skip("node o playwright non disponibili")
    node, radice, os = s
    out = tmp_path / "r.json"
    r = subprocess.run([node, str(radice / "tests" / "studio_auto_sim.js"), str(out)], cwd=radice, capture_output=True,
                       text=True, timeout=900)
    if not out.exists():
        if "Executable doesn't exist" in r.stderr:
            pytest.skip("Chromium per playwright non installato")
        pytest.fail(r.stderr[-2000:])
    scenari = json.loads(out.read_text())["scenari"]
    assert len(scenari) >= 18
    ko = [f"{x['nome']}: {' ; '.join(x['errori'])}" for x in scenari if not x["ok"]]
    assert not ko, "\n".join(ko)
