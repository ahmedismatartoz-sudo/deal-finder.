"""Skovo Studio, modulo "b2b" (12/12): vendita a commercianti delle auto ferme.

Scelta dei commercianti con il punteggio, esclusioni e soppressioni, raggio 50 km da Sesto, nessun invio senza il sì,
tetto giornaliero, niente email di notte, disiscrizione, "Mi interessa" -> CRM, venduta -> vendi_auto, isolamento
tra saloni, email dell'AI solo con i dati veri. Calcolo senza database; il resto con Postgres vero (tests/pg_vero):
se non c'è, quei test non fanno nulla."""
from __future__ import annotations

import os
from datetime import datetime

from starlette.applications import Starlette
from starlette.testclient import TestClient

os.environ.setdefault("SECRET_KEY", "prova-b2b")

from dealfinder.web import app as A                      # noqa: E402
from dealfinder.web import studio_api as SA              # noqa: E402
from dealfinder.web import studio_b2b as B               # noqa: E402
from dealfinder.web import studio_cervello as C          # noqa: E402
from dealfinder.web import studio_dati as D              # noqa: E402
from dealfinder.web import studio_prezzi as P            # noqa: E402

P.AGGIORNA_MERCATO = False
B.SCRIVI_IA = lambda fatti: None                         # niente AI vera nei test: modello fisso
INVIATE: list = []
B.INVIA = lambda a, ogg, h, t, stop, rt, nome: INVIATE.append({"a": a, "ogg": ogg, "html": h, "testo": t, "stop": stop}) or True
GIORNO = datetime(2026, 12, 14, 10, 0, tzinfo=D.ROMA)
NOTTE = datetime(2026, 12, 14, 23, 30, tzinfo=D.ROMA)
REG = {"raggio_km": 50, "concorrenti": "", "tetto_giorno": 40}
GOLF = {"marca": "Volkswagen", "modello": "Golf", "anno": 2018, "km": 90000, "carburante": "diesel"}
U1, U2 = {"id": 1, "role": "commerciante"}, {"id": 2, "role": "commerciante"}
_PG: dict = {}


def _c(nome, email, km, **kw):
    base = {"fonte": "siti", "nome": nome, "email": email, "km": km, "ricerche": [], "marche": {}, "modelli": set(),
            "carb": {}, "prezzi": [], "max_acquisto": None}
    return {**base, **kw}


# ================================================================== 1. punteggio e scelta (senza database)
def test_ricerca_salvata_simile_vale_di_piu_e_dice_il_perche():
    cerca = _c("Auto Rossi", "info@autorossi.it", 12, fonte="skovo",
               ricerche=[{"marche": ["Volkswagen"], "modello": "Golf", "carb": ["diesel"], "max": 14000}])
    tratta = _c("Auto Verdi", "info@autoverdi.it", 12, marche={"Volkswagen": 6}, carb={"diesel": 5, "benzina": 1},
                prezzi=[9000, 15000])
    niente = _c("Auto Bianchi", "info@autobianchi.it", 12)
    a, b, c = (B.punteggio(x, GOLF, 12500) for x in (cerca, tratta, niente))
    assert a["punteggio"] > b["punteggio"] > c["punteggio"]
    assert "cerca Volkswagen Golf diesel fino a 14.000 €" in a["perche"] and a["perche"].endswith("12 km")
    assert b["perche"].startswith("tratta Volkswagen diesel") and "12 km" in b["perche"]
    # la ricerca non vale se il prezzo è sopra il suo massimo
    assert "cerca" not in B.punteggio(cerca, GOLF, 15500)["perche"]


def test_raggio_50_km_e_vicini_prima():
    lista = [_c("Lontano", "a@lontano.it", 55, marche={"Volkswagen": 3}), _c("Vicino", "a@vicino.it", 5, marche={"Volkswagen": 3}),
             _c("Medio", "a@medio.it", 30, marche={"Volkswagen": 3}), _c("Senza posto", "a@boh.it", None, marche={"Volkswagen": 3})]
    s = B.scegli(lista, GOLF, 12500, REG)
    assert [x["nome"] for x in s] == ["Vicino", "Medio"]
    assert B.scegli(lista, GOLF, 12500, {**REG, "raggio_km": 20})[0]["nome"] == "Vicino"
    assert len(B.scegli(lista, GOLF, 12500, {**REG, "raggio_km": 20})) == 1


def test_esclusi_concorrenti_salone_pec_e_soppressi():
    v = {"marche": {"Volkswagen": 3}}
    lista = [_c("Loconte Auto", "info@loconte.it", 5, **v), _c("Officine Mulino", "info@om.it", 5, **v),
             _c("Garage X", "vendite@cosvalauto.it", 5, **v), _c("Auto e Auto Varese", "info@aeav.it", 5, **v),
             _c("SR Auto", "info@srauto.it", 5, **v), _c("Concorrente Spa", "info@concorrente.it", 5, **v),
             _c("WRC Auto", "altro@wrc.it", 5, **v), _c("Pec Srl", "azienda@pec.it", 5, **v),
             _c("Disiscritto", "no@grazie.it", 5, **v), _c("Auto Rossi", "info@autorossi.it", 5, **v),
             _c("Doppione", "INFO@autorossi.it", 6, **v)]
    sop = {B._impronta("no@grazie.it")}
    s = B.scegli(lista, GOLF, 12500, {**REG, "concorrenti": "concorrente"}, {"id": 1, "nome": "WRC Auto", "email": "titolare@wrc.it"}, sop)
    assert [x["nome"] for x in s] == ["Auto Rossi"]


def test_prezzo_consigliato_mai_sotto_costo():
    assert B.prezzo_consigliato({"prezzo": 13900}, {}) == 12500
    assert B.prezzo_consigliato({"prezzo": 13900, "comprata_a": 12600, "costo_lavori": 300}, {}) == 12900
    assert B.prezzo_consigliato({"prezzo": 7400}, {}) == 6500


def test_email_ai_con_un_numero_inventato_usa_il_modello():
    sal = {"nome": "WRC Auto", "comune": "Sesto San Giovanni"}
    a = {**GOLF, "prezzo": 13900}
    try:
        B.SCRIVI_IA = lambda f: {"oggetto": "Golf a 12.500 €", "testo": "Golf 2018, 90.000 km, a 12.500 €, garanzia 24 mesi"}
        assert B.scrivi_email(a, 12500, sal)[2] == "modello"
        B.SCRIVI_IA = lambda f: {"oggetto": "Golf 2018 a 12.500 € per voi", "testo": "Golf del 2018 con 90.000 km a 12.500 €."}
        o, t, chi = B.scrivi_email(a, 12500, sal)
        assert chi == "ai" and "12.500" in t
    finally:
        B.SCRIVI_IA = lambda fatti: None
    o, t, chi = B.scrivi_email(a, 12500, sal)
    assert chi == "modello" and "12.500 €" in o and "13.900 €" in t and "90.000 km" in t


# ================================================================== 2. con il database
def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_b2b_prova")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}', "
                       "active BOOLEAN DEFAULT true, lat DOUBLE PRECISION, lon DOUBLE PRECISION, pos_comune TEXT, "
                       "provinces TEXT[] DEFAULT '{MI}', max_purchase INTEGER DEFAULT 20000)")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'titolare@wrcauto.it'), ('Altro Salone', 'a@altro.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            db.execute("CREATE TABLE disiscritti (email_hash TEXT PRIMARY KEY, motivo TEXT, at TIMESTAMPTZ NOT NULL DEFAULT now())")
            db.execute("CREATE TABLE lead_contatti (dominio TEXT PRIMARY KEY, sito TEXT, nome TEXT, comune TEXT, prov TEXT, origine TEXT, "
                       "rif TEXT, email TEXT[] NOT NULL DEFAULT '{}', cell TEXT[] NOT NULL DEFAULT '{}', "
                       "email_nuove TEXT[] NOT NULL DEFAULT '{}', cell_nuovi TEXT[] NOT NULL DEFAULT '{}')")
            db.execute("CREATE TABLE lead_email (chiave TEXT PRIMARY KEY, email TEXT[] NOT NULL DEFAULT '{}', sito TEXT, fonte TEXT)")
            db.execute("CREATE TABLE lead_tutti_dealer (chiave TEXT PRIMARY KEY, nome TEXT, comune TEXT, prov TEXT, "
                       "cell TEXT[] NOT NULL DEFAULT '{}', fonte TEXT)")
            db.execute("CREATE TABLE lead_maps (place_id TEXT PRIMARY KEY, nome TEXT, comune TEXT, prov TEXT, categoria TEXT)")
            db.execute("CREATE TABLE lead_tutti_ann (chiave TEXT, annuncio TEXT, prezzo INTEGER, marca TEXT, carb TEXT)")
            pg_vero.migra_studio(db)
            pg_vero.migra(db, "069_ricerche_salvate.sql", "092_studio_b2b.sql", "092_studio_b2b.sql")   # idempotente
        _PG["db"] = db
    return _PG["db"]


def _pulisci(db):
    for t in ("studio_b2b_offerte", "studio_b2b_destinatari", "studio_b2b_proposte", "studio_b2b_regole", "studio_avvisi",
              "studio_azioni", "studio_crm_eventi", "studio_trattative", "studio_clienti", "gestionale_canali", "gestionale_foto",
              "gestionale_auto", "disiscritti", "lead_contatti", "lead_email", "lead_tutti_dealer", "lead_maps",
              "lead_tutti_ann", "ricerche_salvate"):
        db.execute(f"DELETE FROM {t}")
    db.execute("DELETE FROM dealers WHERE id > 2")
    INVIATE.clear()


def _auto(db, did=1, marca="Volkswagen", modello="Golf", prezzo=13900, comprata=11000, giorni=64):
    aid = db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, anno, km, carburante, cambio, prezzo, comprata_a, "
                     "in_stock_dal) VALUES (%s,%s,%s,2018,90000,'diesel','manuale',%s,%s,CURRENT_DATE - %s) RETURNING id",
                     (did, marca, modello, prezzo, comprata, giorni)).fetchone()["id"]
    db.execute("INSERT INTO gestionale_foto (auto_id, posizione, origine_url) VALUES (%s,0,'https://x.example/f.jpg')", (aid,))
    return aid


def _commercianti(db, n_vicini=5):
    """Dati finti come quelli raccolti: siti dei saloni (con auto trattate), Google Maps, un iscritto a Skovo con una
    ricerca salvata, un lontano, gli esclusi del cliente."""
    for i in range(n_vicini):
        db.execute("INSERT INTO lead_contatti (dominio, nome, comune, prov, origine, rif, email, cell) VALUES "
                   "(%s,%s,'Cinisello Balsamo','MI','autoscout',%s,%s,%s)",
                   (f"auto{i}.it", f"Auto Vicina {i}", f"k{i}", [f"info@auto{i}.it"], ["3331234567"]))
        db.execute("INSERT INTO lead_tutti_ann (chiave, annuncio, prezzo, marca, carb) VALUES (%s,'1',12000,'Volkswagen','diesel'),"
                   "(%s,'2',16000,'Volkswagen','diesel')", (f"k{i}", f"k{i}"))
    db.execute("INSERT INTO lead_contatti (dominio, nome, comune, prov, origine, email) VALUES "
               "('lontano.it','Auto Lontana','Brescia','BS','maps',ARRAY['info@lontano.it']),"
               "('loconte.it','Loconte Auto','Milano','MI','maps',ARRAY['info@loconte.it']),"
               "('cosvalauto.it','Garage Cosval','Milano','MI','maps',ARRAY['vendite@cosvalauto.it']),"
               "('srauto.it','S.R. Auto','Monza','MB','maps',ARRAY['info@srauto.it'])")
    db.execute("INSERT INTO lead_maps (place_id, nome, comune, prov) VALUES ('p1','Autosalone Maps','Monza','MB')")
    db.execute("INSERT INTO lead_email (chiave, email) VALUES ('maps:p1', ARRAY['commerciale@automaps.it'])")
    did = db.execute("INSERT INTO dealers (name, email, pos_comune, max_purchase) VALUES ('Auto Rossi','acquisti@autorossi.it',"
                     "'Sesto San Giovanni',15000) RETURNING id").fetchone()["id"]
    db.execute("INSERT INTO ricerche_salvate (dealer_id, nome, filtri) VALUES (%s,'Golf diesel',"
               "'{\"marche\":[\"Volkswagen\"],\"modello\":\"Golf\",\"carb\":[\"diesel\"],\"max\":14000}')", (did,))
    return did


def _client(chi):
    def richiede(request, permesso):
        return {"id": chi["id"], "role": "commerciante"}
    A.connect, A.richiede = (lambda: _db()), richiede
    return TestClient(Starlette(routes=list(SA.ROTTE), exception_handlers={A.HTTPError: A.http_error}))


def test_proposta_sceglie_dai_nostri_dati_senza_mandare_nulla():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    aid = _auto(db)
    _commercianti(db)
    out = C.esegui(db, U1, "proponi_b2b", {"auto": "golf"})
    assert not out.get("errore"), out
    assert out["prezzo_b2b"] == 12500 and out["margine"] == 1500 and out["stato"] == "bozza"
    nomi = [c["nome"] for c in out["commercianti"]]
    assert nomi[0] == "Auto Rossi" and "cerca Volkswagen Golf" in out["commercianti"][0]["perche"]
    assert "Autosalone Maps" in nomi and "Auto Vicina 0" in nomi
    assert not {"Auto Lontana", "Loconte Auto", "Garage Cosval", "S.R. Auto", "WRC Auto"} & set(nomi)
    # 8: Auto Rossi (Skovo, ricerca salvata), 5 saloni vicini, Autosalone Maps, l'altro iscritto a Skovo (budget)
    assert out["scelti"] == 8 and not INVIATE                                     # nessuna email senza il sì
    assert db.execute("SELECT count(*) AS n FROM studio_b2b_destinatari WHERE inviata_il IS NOT NULL").fetchone()["n"] == 0
    # l'assistente non può mandare senza la conferma: invia_b2b è un'azione importante
    assert [s for s in B.STRUMENTI if s[0] == "invia_b2b"][0][4] is True
    az = C.prepara_azione(db, 1, "invia_b2b", {"proposta_id": out["proposta_id"]})
    assert az["in_attesa_conferma"] and "8 commercianti" in az["riassunto"] and "Auto Rossi" in az["riassunto"]
    assert "1.500 €" in az["riassunto"] and not INVIATE
    no = C.decidi(db, U1, az["azione_id"], False)
    assert no["ok"] and not INVIATE
    # elenco senza salvare
    el = C.esegui(db, U1, "commercianti_interessati", {"auto_id": aid})
    assert el["quanti"] == 8 and el["commercianti"][0]["km"] is not None
    assert aid


def test_sì_tetto_giornaliero_notte_e_coda():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    _auto(db)
    _commercianti(db)
    B.salva_regole(db, 1, {"tetto_giorno": 3})
    p = B.crea_proposta(db, 1, {"auto": "golf"})
    az = C.prepara_azione(db, 1, "invia_b2b", {"proposta_id": p["proposta_id"]})
    prima = D.ora
    try:
        D.ora = lambda: NOTTE                                                       # il sì di notte: niente email
        out = C.decidi(db, U1, az["azione_id"], True)
        assert out["ok"] and not INVIATE and "domattina" in out["risposta"]
        assert B.invia_coda(db, 1, NOTTE)["notte"] and not INVIATE
        r = B.invia_coda(db, 1, GIORNO)                                             # di giorno: al massimo 3
        assert r["inviate"] == 3 and len(INVIATE) == 3 and r["in_coda"] == 5
        assert B.invia_coda(db, 1, GIORNO)["tetto"] and len(INVIATE) == 3          # stesso giorno: tetto pieno
    finally:
        D.ora = prima
    m = INVIATE[0]
    assert "12.500 €" in m["ogg"] and "/studio/b2b/" in m["html"] and m["stop"].endswith("/stop")
    assert "Non voglio più ricevere proposte" in m["html"] and "targa" not in m["html"].lower()
    assert db.execute("SELECT stato FROM studio_b2b_proposte WHERE id=%s", (p["proposta_id"],)).fetchone()["stato"] == "confermata"
    # il giorno dopo partono le altre (la coda la manda il giro delle automazioni)
    db.execute("UPDATE studio_b2b_destinatari SET inviata_il = inviata_il - interval '1 day' WHERE inviata_il IS NOT NULL")
    assert B.invia_coda(db, 1, GIORNO)["inviate"] == 3
    db.execute("UPDATE studio_b2b_destinatari SET inviata_il = inviata_il - interval '1 day' WHERE inviata_il IS NOT NULL")
    assert B.invia_coda(db, 1, GIORNO)["inviate"] == 2 and len(INVIATE) == 8
    assert db.execute("SELECT stato FROM studio_b2b_proposte WHERE id=%s", (p["proposta_id"],)).fetchone()["stato"] == "inviata"
    assert len({x["a"] for x in INVIATE}) == 8                                      # mai due email alla stessa attività


def test_disiscrizione_mi_interessa_crm_e_venduta():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    aid = _auto(db)
    _commercianti(db, 2)
    p = B.crea_proposta(db, 1, {"auto": "golf"})
    C.decidi(db, U1, C.prepara_azione(db, 1, "invia_b2b", {"proposta_id": p["proposta_id"]})["azione_id"], True)
    B.invia_coda(db, 1, GIORNO)
    dest = {r["nome"]: r for r in db.execute("SELECT * FROM studio_b2b_destinatari").fetchall()}
    chiave = db.execute("SELECT chiave FROM studio_b2b_proposte").fetchone()["chiave"]
    chi = {"id": 1}
    prima = (A.connect, A.richiede)
    try:
        c = _client(chi)
        tk = B.token(dest["Auto Rossi"]["id"], chiave)
        r = c.get(f"/studio/b2b/{tk}")
        assert r.status_code == 200 and "12.500 €" in r.text and "Mi interessa" in r.text and "Volkswagen Golf" in r.text
        assert "11.000" not in r.text and "acquisti@autorossi.it" not in r.text                 # né costo né dati del commerciante
        assert c.get("/studio/b2b/1.AAAAAAAAAAAAAAAAAAAAAAAAAAAA").status_code == 404
        assert c.get(f"/studio/b2b/{tk[:-2]}xx").status_code == 404
        r = c.post(f"/studio/b2b/{tk}", content="interessa=1&offerta=12000&nota=passo+domani",
                   headers={"content-type": "application/x-www-form-urlencoded"})
        assert r.status_code == 200 and "Offerta ricevuta" in r.text
        t = db.execute("SELECT t.*, c.nome FROM studio_trattative t JOIN studio_clienti c ON c.id=t.cliente_id").fetchall()
        assert len(t) == 1 and t[0]["nome"] == "Auto Rossi" and t[0]["gestionale_auto_id"] == aid and t[0]["dealer_id"] == 1
        assert t[0]["fonte_dettaglio"] == "Commercianti (B2B)" and float(t[0]["valore"]) == 12000
        av = db.execute("SELECT titolo FROM studio_avvisi WHERE tipo='b2b'").fetchall()
        assert any(x["titolo"] == "Auto Rossi offre 12.000 € per la Volkswagen Golf" for x in av)
        assert db.execute("SELECT importo FROM studio_b2b_offerte").fetchone()["importo"] == 12000
        ris = c.get("/api/studio/b2b").json()
        assert ris["proposte"][0]["interessati"] == 1 and ris["proposte"][0]["offerte"][0]["importo"] == 12000
        # un'offerta a voce dello stesso commerciante aggiorna la stessa trattativa
        assert C.esegui(db, U1, "offerta_b2b", {"commerciante": "rossi", "importo": 12200})["ok"]
        assert db.execute("SELECT count(*) AS n FROM studio_trattative").fetchone()["n"] == 1
        # disiscrizione: GET chiede, POST (anche one-click del programma di posta) la fa
        tk2 = B.token(dest["Auto Vicina 0"]["id"], chiave)
        assert "Sì, non mandatemi più nulla" in c.get(f"/studio/b2b/{tk2}/stop").text
        assert B._impronta("info@auto0.it") not in B.soppressi(db)
        assert "Non riceverete più" in c.post(f"/studio/b2b/{tk2}/stop", content="List-Unsubscribe=One-Click").text
        assert B._impronta("info@auto0.it") in B.soppressi(db)
        assert "Auto Vicina 0" not in [x["nome"] for x in C.esegui(db, U1, "commercianti_interessati", {"auto_id": aid})["commercianti"]]
        # isolamento: l'altro salone non vede né tocca nulla
        chi["id"] = 2
        assert c.get(f"/api/studio/b2b/proposta/{p['proposta_id']}").status_code == 400
        assert c.get(f"/api/studio/b2b/{p['proposta_id']}/destinatari.csv").status_code == 404
        assert c.get("/api/studio/b2b").json()["proposte"] == []
        assert C.esegui(db, U2, "offerta_b2b", {"commerciante": "rossi", "importo": 1000}).get("errore")
        assert C.prepara_azione(db, 2, "venduta_b2b", {"destinatario_id": dest["Auto Rossi"]["id"]}).get("errore")
        chi["id"] = 1
        # venduta al commerciante: col sì, esce dai portali e la trattativa è vinta
        db.execute("INSERT INTO gestionale_canali (auto_id, dealer_id, portale, stato, url, prezzo) VALUES "
                   "(%s,1,'subito','pubblicato','https://www.subito.it/auto/x.htm',13900)", (aid,))
        az = c.post("/api/studio/b2b/vendi", json={"destinatario_id": dest["Auto Rossi"]["id"]}).json()
        assert az["in_attesa_conferma"] and "Auto Rossi per 12.200 €" in az["riassunto"]
        assert db.execute("SELECT stato FROM gestionale_auto WHERE id=%s", (aid,)).fetchone()["stato"] == "in_vendita"
        out = c.post(f"/api/studio/azioni/{az['azione_id']}/conferma").json()
        assert out["ok"] and "venduta a Auto Rossi per 12.200 €" in out["risposta"] and "portal" in out["risposta"]
        g = db.execute("SELECT stato, venduta_a FROM gestionale_auto WHERE id=%s", (aid,)).fetchone()
        assert g["stato"] == "venduta" and g["venduta_a"] == 12200
        assert db.execute("SELECT stato FROM studio_trattative").fetchone()["stato"] == "vinto"
        assert "non è più disponibile" in c.get(f"/studio/b2b/{tk}").text
    finally:
        A.connect, A.richiede = prima


def test_controllo_del_mattino_e_buongiorno_propongono_l_auto_ferma():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    # 21/12 (analisi delle fondamenta): GIORNO è una data fissa (14/12) e i giorni fermi si contano sul giorno simulato:
    # dal 19/12 la Panda "ferma da 64 giorni" risultava ferma da meno di 60 e la prova falliva da sola. Ora i giorni si
    # mettono rispetto a GIORNO (64 e 10 in quel giorno), in qualunque data giri la prova.
    scarto = (D.ora().date() - GIORNO.date()).days
    _auto(db, marca="Fiat", modello="Panda", prezzo=7400, comprata=5500, giorni=64 + scarto)
    _auto(db, giorni=10 + scarto)                                                   # fresca: non si propone
    for i in range(3):
        db.execute("INSERT INTO lead_contatti (dominio, nome, comune, prov, origine, email) VALUES (%s,%s,'Monza','MB','maps',%s)",
                   (f"f{i}.it", f"Fiat Point {i}", [f"info@f{i}.it"]))
        db.execute("INSERT INTO lead_tutti_ann (chiave, annuncio, prezzo, marca, carb) VALUES (%s,'1',6000,'Fiat','diesel')", (f"f{i}",))
        db.execute("UPDATE lead_contatti SET rif=%s WHERE dominio=%s", (f"f{i}", f"f{i}.it"))
    assert B.controllo(db, 1, NOTTE) == 0                                          # di notte niente
    assert B.controllo(db, 1, GIORNO) == 1
    av = db.execute("SELECT titolo FROM studio_avvisi WHERE tipo='b2b'").fetchone()["titolo"]
    # 4: i 3 Fiat Point (trattano Fiat) e l'altro iscritto a Skovo (budget); giorni contati sul giorno simulato
    giorni = 64
    assert av == f"La Fiat Panda è ferma da {giorni} giorni: vuoi che la proponga a 4 commercianti in zona a 6.500 €?"
    assert B.controllo(db, 1, GIORNO) == 0                                         # una volta sola (per settimana)
    assert "proponga a 4 commercianti" in C.briefing(db, 1)["risposta"]
    assert not INVIATE
    # la soglia è una regola del salone
    B.salva_regole(db, 1, {"soglia_giorni": 90})
    assert B.suggerimento(db, 1) is None
    assert C.esegui(db, U1, "regole_b2b", {"raggio_km": 80}).get("errore")          # oltre i 50 km non si manda


def test_pagina_della_proposta_e_rotte():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    aid = _auto(db)
    _commercianti(db, 3)
    chi = {"id": 1}
    prima = (A.connect, A.richiede)
    try:
        c = _client(chi)
        d = c.get("/api/studio/b2b").json()
        assert d["ferme"][0]["auto_id"] == aid and d["ferme"][0]["prezzo_b2b"] == 12500 and d["regole"]["soglia_giorni"] == 60
        p = c.post("/api/studio/b2b/proponi", json={"auto_id": aid, "prezzo_b2b": 12900}).json()
        assert p["prezzo_b2b"] == 12900 and p["margine"] == 1900 and p["scelti"] == 6
        assert c.post("/api/studio/b2b/proponi", json={"auto_id": aid, "prezzo_b2b": 15000}).status_code == 400
        dd = p["destinatari"][0]
        q = c.post("/api/studio/b2b/destinatario", json={"proposta_id": p["proposta_id"], "destinatario_id": dd["id"],
                                                         "scelto": False}).json()
        assert q["scelti"] == 5
        csv_ = c.get(f"/api/studio/b2b/{p['proposta_id']}/destinatari.csv").text
        assert csv_.count("\n") == 6 and dd["nome"] not in csv_
        az = c.post("/api/studio/b2b/prepara", json={"proposta_id": p["proposta_id"]}).json()
        assert az["in_attesa_conferma"] and "5 commercianti" in az["riassunto"] and not INVIATE
        out = c.post(f"/api/studio/azioni/{az['azione_id']}/conferma").json()
        assert out["ok"]
        assert c.post("/api/studio/b2b/destinatario", json={"proposta_id": p["proposta_id"], "destinatario_id": dd["id"],
                                                            "scelto": True}).status_code == 400
    finally:
        A.connect, A.richiede = prima


def test_unione_giornata_piano_e_anteprima_dei_destinatari():
    """Unione 12/12: la vendita a commercianti entra nella giornata (/api/studio/giornata, passo "b2b" dopo le auto
    ferme, con gli elementi da mostrare e la domanda), e "mandala ai commercianti" dentro un piano a un solo sì tiene
    l'anteprima dei destinatari (mostra) per il "Confermi?" della pagina."""
    db = _db()
    if db is None:
        return
    _pulisci(db)
    aid = _auto(db, giorni=72)
    _commercianti(db)
    g = C.giornata(db, 1)
    chiavi = [p["chiave"] for p in g["passi"]]
    assert "b2b" in chiavi and chiavi.index("b2b") == chiavi.index("ferme") + 1, chiavi
    p = g["passi"][chiavi.index("b2b")]
    assert "commercianti in zona" in p["frase"] and p["elementi"] and p["elementi"][0]["tipo"] == "b2b"
    assert all(0 <= e["ancora"] <= len(p["frase"]) for e in p["elementi"])
    out = C.esegui(db, U1, "proponi_b2b", {"auto_id": aid})
    piano: list = []
    a = C.metti_nel_piano(db, 1, "invia_b2b", {"proposta_id": out["proposta_id"]}, piano)
    assert a["in_attesa_conferma"] and piano[0]["mostra"]["tipo"] == "b2b"
    C.metti_nel_piano(db, 1, "cambia_prezzo", {"id": aid, "prezzo": 13500}, piano)
    az = C.salva_piano(db, 1, piano)
    assert len(az["passi"]) == 2 and az["mostra"]["tipo"] == "b2b" and az["mostra"]["quanti"] == 8
    assert az["mostra"]["destinatari"][0]["nome"] == "Auto Rossi"
    salvata = db.execute("SELECT argomenti FROM studio_azioni WHERE id=%s", (az["id"],)).fetchone()["argomenti"]
    assert "destinatari" not in str(salvata)                       # l'anteprima va alla pagina, non nell'azione
    assert not INVIATE
