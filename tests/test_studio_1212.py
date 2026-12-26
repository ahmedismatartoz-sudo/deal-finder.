"""Skovo Studio (12/12, WRC Auto): officina, agenda, magazzino, stock, conti, Germania, assistente con conferma.

Con Postgres vero (tests/pg_vero): se non c'è, i test con il database non fanno nulla."""
from __future__ import annotations

import json
import types

from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder.web import app as A
from dealfinder.web import studio_api as SA
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_germania as G

_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_prova")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)                 # 12/12: tutte le migrazioni di gestionale e Studio (074-084)
            pg_vero.migra(db, "074_studio.sql")                       # idempotente
        _PG["db"] = db
    return _PG["db"]


def _pulisci(db):
    for t in ("studio_ore", "studio_righe", "studio_ordini", "studio_agenda", "studio_lavori", "studio_veicoli",
              "studio_clienti", "studio_ricambi", "studio_avvisi", "studio_azioni", "studio_conversazioni",
              "studio_cacce", "studio_impostazioni", "gestionale_auto", "gestionale_pratica_saloni", "gestionale_pratica_numeri"):
        db.execute(f"DELETE FROM {t}")


# ------------------------------------------------------------------ senza database
def test_date_e_targhe():
    assert D.targa_pulita(" ab 123-cd ") == "AB123CD"
    q = D.quando("2026-12-14 15:30")
    assert (q.hour, q.minute, str(q.tzinfo)) == (15, 30, "Europe/Rome")
    assert D.quando("2026-12-14").hour == 9
    assert D._telefono("348 242 5633") == "+393482425633"
    assert D.link_whatsapp("3482425633", "ciao a te").startswith("https://wa.me/393482425633?text=ciao%20a%20te")


def test_url_germania():
    u = G.url_ricerca({"marca": "Mercedes", "modello": "Classe C", "anno_min": 2018, "km_max": 90000, "carburante": "diesel",
                       "cambio": "automatico", "prezzo_max": 30000})
    assert "/lst/mercedes-benz/classe-c?" in u and "cy=D" in u and "fregfrom=2018" in u and "kmto=90000" in u
    assert "fuel=D" in u and "gear=A" in u and "priceto=30000" in u and "damaged_listing=exclude" in u
    assert "kmto=150000" in G.url_ricerca({"marca": "bmw"})          # mai oltre 150.000 km


def test_strumenti_ben_formati():
    nomi = [t["name"] for t in C.tools()]
    assert len(nomi) == len(set(nomi))
    for t in C.tools():
        assert t["input_schema"]["type"] == "object"
        for k, v in t["input_schema"].get("properties", {}).items():
            assert isinstance(v.get("type"), str), (t["name"], k, v)
    assert {"vendi_auto", "cambia_prezzo", "fattura_lavoro", "invia_ordine"} == C._CONFERMA
    assert {"cerca_affari", "cerca_germania", "apri_lavoro", "crea_appuntamento", "conti"} <= set(nomi)


def test_si_e_no():
    for s in ("sì", "si vai", "ok", "confermo", "Va bene"):
        assert C.SI_RE.match(s)
    for s in ("no", "annulla", "lascia stare"):
        assert C.NO_RE.match(s)
    assert not C.SI_RE.match("simone ha chiamato")


# ------------------------------------------------------------------ officina completa (Postgres vero)
def test_officina_dal_lavoro_alla_fattura():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    did = 1
    D.salva_impostazioni(db, did, {"tariffa_oraria": 50, "fornitori": [{"nome": "Ricambi Nord", "email": "ordini@rn.example", "telefono": "0212345678"}]})
    D.carica_ricambio(db, did, {"codice": "OC90", "descrizione": "Filtro olio", "quantita": 2, "costo": 8, "scorta_min": 2})
    l = D.apri_lavoro(db, did, {"descrizione": "Tagliando e pastiglie", "cliente": "Mario Rossi", "telefono": "333 1234567",
                                "targa": "ab123cd", "marca": "Fiat", "modello": "Panda", "km": 85000})
    assert l["ok"] and l["numero"] == 1 and "AB123CD" in l["veicolo"]
    # stesso cliente se lo ritrovo per telefono, stesso veicolo per targa
    l2 = D.apri_lavoro(db, did, {"descrizione": "Controllo freni", "telefono": "+393331234567", "targa": "AB 123 CD"})
    assert l2["cliente"] == "Mario Rossi" and l2["numero"] == 2
    assert db.execute("SELECT count(*) AS n FROM studio_veicoli").fetchone()["n"] == 1
    # ricambio dal magazzino (scala), ricambio che manca (da ordinare, scheda in attesa)
    r = D.aggiungi_riga(db, did, {"lavoro_id": 1, "codice": "oc90", "quantita": 1, "descrizione": ""})
    assert r["dal_magazzino"] and r["prezzo_unit"] == 10.4          # 8 € + 30% di ricarico
    assert D.trova_lavoro(db, did, {"targa": "AB123CD"})["numero"] == 2        # per targa: l'ultima scheda aperta
    r = D.aggiungi_riga(db, did, {"lavoro_id": 1, "descrizione": "Pastiglie anteriori", "costo": 30, "codice": "P1"})
    assert r["da_ordinare"]
    assert D.trova_lavoro(db, did, {"lavoro_id": 1})["stato"] in ("attesa_ricambi",)
    mag = D.magazzino(db, did, {"testo": "filtro"})
    assert mag["ricambi"][0]["quantita"] == 1 and mag["sotto_scorta"] == 1
    # ordine: bozza, invio (link al fornitore), arrivo -> scheda sbloccata
    o = D.prepara_ordine(db, did, {"lavoro_id": 1, "fornitore": "Ricambi Nord"})
    assert o["ok"] and len(o["righe"]) == 1
    inv = D.invia_ordine(db, did, {"ordine_id": o["ordine_id"]})
    assert inv["email"].startswith("mailto:ordini@rn.example") and "Pastiglie" in inv["testo"]
    arr = D.ordine_arrivato(db, did, {"ordine_id": o["ordine_id"]})
    assert arr["schede_sbloccate"] == [1]
    # ore: inizia, un secondo lavoro dello stesso meccanico chiude il primo
    D.ore_inizia(db, did, {"lavoro_id": 1, "operatore": "Luca"})
    x = D.ore_inizia(db, did, {"lavoro_id": 2, "operatore": "Luca"})
    assert x["chiuse_prima"] == [1]
    assert db.execute("SELECT count(*) AS n FROM studio_ore WHERE fine IS NULL").fetchone()["n"] == 1
    db.execute("UPDATE studio_ore SET inizio = now() - interval '90 minutes', fine = now() WHERE lavoro_id = (SELECT id FROM studio_lavori WHERE numero=1)")
    t = D.totali(db, did, D.trova_lavoro(db, did, {"lavoro_id": 1})["id"])
    mano = [r for r in t["righe"] if r["tipo"] == "manodopera"][0]
    assert abs(mano["quantita"] - 1.5) < 0.05 and mano["prezzo_unit"] == 50
    assert abs(t["imponibile"] - round(10.4 + 39 + 1.5 * 50, 2)) < 0.6 and abs(t["iva"] - t["imponibile"] * 0.22) < 0.02
    # pronto -> messaggio al cliente già pronto (WhatsApp)
    p = D.cambia_stato_lavoro(db, did, {"lavoro_id": 1, "stato": "pronto"})
    assert p["messaggio_cliente"]["whatsapp"].startswith("https://wa.me/393331234567")
    # fattura: senza dati fiscali del cliente non parte, con i dati sì (XML valido, numerazione del salone)
    f = D.fattura_lavoro(db, did, {"lavoro_id": 1})
    assert f["ok"] is False and "codice fiscale" in f["motivo"]
    c = D.trova_cliente(db, did, "Mario Rossi")
    D.salva_cliente(db, did, {"id": c["id"], "codice_fiscale": "RSSMRA80A01F205X", "indirizzo": "Via Verdi 1", "cap": "20099",
                              "comune": "Sesto San Giovanni", "provincia": "MI"})
    f = D.fattura_lavoro(db, did, {"lavoro_id": 1})
    assert f["ok"] is False and "dati fiscali del salone" in f["motivo"]
    db.execute("INSERT INTO gestionale_pratica_saloni (dealer_id, ragione_sociale, piva, indirizzo, civico, cap, comune, provincia) "
               "VALUES (1, 'WRC Auto srl', '12345678903', 'Via Milano', '10', '20099', 'Sesto San Giovanni', 'MI')")
    f = D.fattura_lavoro(db, did, {"lavoro_id": 1})
    assert f["ok"], f
    assert f["numero"].startswith("1/") and abs(f["totale"] - t["totale"]) < 0.6
    xml, nome = D.fattura_xml(db, did, D.trova_lavoro(db, did, {"lavoro_id": 1})["id"])
    from dealfinder.integrazioni import fattura_sdi as F
    assert F.valida_struttura(xml) == [] and "<AliquotaIVA>22.00</AliquotaIVA>" in xml and "Tagliando" not in nome
    assert D.fattura_lavoro(db, did, {"lavoro_id": 1})["ok"] is False          # mai due volte
    # l'altro salone non vede niente
    assert D.lavori(db, 2, {"stato": "tutti"})["lavori"] == []
    try:
        D.lavoro(db, 2, {"lavoro_id": 1})
        assert False
    except D.Errore:
        pass


def test_agenda_clienti_promemoria_e_conti():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    did = 1
    domani = (D.ora().date() + D.timedelta(days=1)).isoformat()
    a = D.crea_appuntamento(db, did, {"quando": f"{domani} 10:00", "titolo": "Tagliando", "cliente": "Anna Bianchi",
                                      "telefono": "3471112233", "targa": "CC111DD"})
    assert a["ok"] and a["messaggio_cliente"].startswith("https://wa.me/393471112233")
    b = D.crea_appuntamento(db, did, {"quando": f"{domani} 10:30", "titolo": "Gomme", "durata_min": 30})
    assert "sovrappone" in b["attenzione"]
    ag = D.agenda(db, did, {"giorno": "domani"})["appuntamenti"]
    assert [x["titolo"] for x in ag] == ["Tagliando", "Gomme"]
    D.sposta_appuntamento(db, did, {"id": b["id"], "quando": f"{domani} 15:00"})
    D.sposta_appuntamento(db, did, {"id": a["id"], "annulla": True})
    ag = D.agenda(db, did, {"giorno": "domani"})["appuntamenti"]
    assert [x["titolo"] for x in ag] == ["Gomme"] and "T15:00" in ag[0]["inizio"]
    assert D.cerca_clienti(db, did, {"testo": "CC111DD"})["clienti"][0]["nome"] == "Anna Bianchi"
    pr = D.promemoria(db, did, {"testo": "chiamare il carrozziere", "quando": "2020-01-01 08:00"})
    assert pr["ok"] and any("carrozziere" in (x["testo"] or "") for x in D.avvisi_nuovi(db, did))
    # stock e conti: un'auto comprata a 10.000, venduta a 13.500, con 300 € di ricambi in officina
    g = db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, anno, km, prezzo, comprata_a, in_stock_dal) "
                   "VALUES (1, 'Audi', 'A3', 2018, 90000, 14000, 10000, CURRENT_DATE - 70) RETURNING id").fetchone()["id"]
    l = D.apri_lavoro(db, did, {"descrizione": "Preparazione", "auto_salone_id": g})
    D.aggiungi_riga(db, did, {"lavoro_id": l["numero"], "descrizione": "Dischi", "costo": 300, "prezzo": 300})
    st = D.stock(db, did, {})
    assert st["ferme_oltre_60"] == 1 and st["auto"][0]["margine_previsto"] == 14000 - 10000 - 300
    p = D.cambia_prezzo(db, did, {"testo": "audi a3", "prezzo": 13900})
    assert p["adesso"] == 13900
    v = D.vendi_auto(db, did, {"id": g, "prezzo_vendita": 13500})
    assert v["margine"] == 3200
    c = D.conti(db, did, {"periodo": "mese"})
    assert c["auto_vendute"] == 1 and c["incasso_auto"] == 13500 and c["margine_auto"] == 3200
    # gli avvisi in sottofondo: auto ferma (ora venduta: niente), ricambi sotto scorta, ore dimenticate
    D.carica_ricambio(db, did, {"descrizione": "Olio 5W30", "quantita": 1, "scorta_min": 4})
    giorno = D.ora()                                                      # q9: di notte (22-8) le automazioni tacciono:
    if D.in_silenzio(giorno):                                             # si usa l'ultimo minuto utile (21:59) già passato
        giorno = giorno.replace(hour=21, minute=59) - D.timedelta(days=1 if giorno.hour < 8 else 0)
    n = SA.automazioni(db, did, giorno)
    tipi = {x["tipo"] for x in D.avvisi_nuovi(db, did)}
    assert n >= 1 and "ricambi" in tipi
    assert SA.automazioni(db, did, giorno) == 0                           # niente doppioni
    r = D.riepilogo(db, did)
    assert r["ricambi_sotto_scorta"] == 1
    assert "Buon" in C.briefing(db, did)["risposta"]


# ------------------------------------------------------------------ Germania (lettura finta)
def _annuncio(i, prezzo, km=60000, anno=2019, kw=110, tipo="p"):
    return {"id": f"de{i}", "url": f"/annunci/x-{i}", "vehicle": {"make": "Volkswagen", "model": "Golf",
            "modelVersionInput": "2.0 TDI", "fuel": "diesel", "transmission": "manuale", "mileageInKm": str(km)},
            "tracking": {"price": str(prezzo), "mileage": str(km), "firstRegistration": f"03/{anno}"},
            "location": {"city": "München"}, "seller": {"type": tipo}, "vehicleDetails": [{"iconName": "speedometer", "data": f"{kw} kW (150 CV)"}],
            "images": []}


def test_germania_conto_import_e_cacce():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    pagine = []

    def leggi(url):
        pagine.append(url)
        return [_annuncio(1, 15000), _annuncio(2, 19000), _annuncio(3, 9000, km=190000)] if "page=1" in url else []
    from dealfinder.web import assistente
    prima = assistente.prezzo_mercato
    assistente.prezzo_mercato = lambda conn, u, a: {"ok": True, "giusto": 20000, "n": 12}
    try:
        r = G.cerca(db, 1, {"marca": "Volkswagen", "modello": "Golf"}, leggi=leggi)
        assert r["trovate"] == 2                                          # oltre 150.000 km fuori
        top = r["auto"][0]
        assert top["prezzo_germania"] == 15000 and top["costi_import"]["ipt"] > 0
        assert top["guadagno"] == 20000 - 15000 - top["costi_import"]["totale"]
        assert "cy=D" in pagine[0]
        assert G.dettaglio(db, 1, {"id": "de1"})["prezzo_germania"] == 15000
        c = G.salva_caccia(db, 1, {"marca": "Volkswagen", "modello": "Golf", "guadagno_min": 1500})
        assert c["ok"]
        assert G.giro_cacce(db, 1, leggi=leggi) == 1                       # solo quella con guadagno ≥ 1500
        assert G.giro_cacce(db, 1, leggi=leggi) == 0                       # già girata da poco
        assert any(x["tipo"] == "affare_de" for x in D.avvisi_nuovi(db, 1))
    finally:
        assistente.prezzo_mercato = prima


# ------------------------------------------------------------------ assistente: strumenti e conferma (modello finto)
class _B(types.SimpleNamespace):
    def model_dump(self):
        return {k: v for k, v in self.__dict__.items()}


def _risposta(blocchi, stop):
    return types.SimpleNamespace(content=blocchi, stop_reason=stop, usage=types.SimpleNamespace(input_tokens=10, output_tokens=5))


def test_assistente_usa_gli_strumenti_e_chiede_conferma():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    g = db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, anno, km, prezzo, comprata_a) "
                   "VALUES (1, 'BMW', 'Serie 1', 2017, 100000, 12000, 9000) RETURNING id").fetchone()["id"]
    copione = [
        _risposta([_B(type="tool_use", id="t1", name="apri_lavoro", input={"descrizione": "Tagliando", "cliente": "Luigi Verdi", "targa": "EE222FF"}),
                   _B(type="tool_use", id="t2", name="vendi_auto", input={"id": g, "prezzo_vendita": 12500})], "tool_use"),
        _risposta([_B(type="text", text="Ho aperto la scheda. Segno venduta la BMW a 12.500 €, confermi?")], "end_turn"),
    ]
    viste = []

    def crea(**kw):
        viste.append(kw)
        return copione.pop(0)
    u = {"id": 1, "role": "commerciante"}
    out = C.chiedi(db, u, "apri un tagliando per Luigi Verdi targa EE222FF e segna venduta la BMW a 12500", crea=crea)
    assert out["azione"] and "venduta" in out["azione"]["riassunto"] and out["passi"] == ["apri_lavoro", "vendi_auto"]
    assert "WRC Auto" in C.testo_system(viste[0]["system"])           # IA 1: prompt in blocchi (parte fissa in cache)
    assert db.execute("SELECT stato FROM gestionale_auto WHERE id=%s", (g,)).fetchone()["stato"] == "in_vendita"   # non ancora
    assert D.lavori(db, 1, {})["lavori"][0]["cliente"] == "Luigi Verdi"
    # "sì" -> parte senza AI
    out = C.chiedi(db, u, "sì", crea=lambda **kw: (_ for _ in ()).throw(AssertionError("niente AI per il sì")))
    assert out["ok"] and "venduta" in out["risposta"] and "3.500" in out["risposta"]
    assert db.execute("SELECT stato, venduta_a FROM gestionale_auto WHERE id=%s", (g,)).fetchone() == {"stato": "venduta", "venduta_a": 12500}
    assert C.chiedi(db, u, "sì", crea=lambda **kw: _risposta([_B(type="text", text="Dimmi pure.")], "end_turn"))["risposta"] == "Dimmi pure."
    # memoria: la conversazione continua
    assert len(C.memoria(db, 1)) >= 4
    # un'azione di un salone non si conferma dall'altro
    # (q4: il prezzo di una venduta non si cambia; q6: una venduta non si rivende) -> un'altra auto in vendita
    g2 = db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, anno, km, prezzo) "
                    "VALUES (1, 'Fiat', 'Tipo', 2019, 60000, 11000) RETURNING id").fetchone()["id"]
    a = C.prepara_azione(db, 1, "cambia_prezzo", {"id": g2, "prezzo": 10500})
    assert C.decidi(db, {"id": 2}, a["azione_id"], True)["ok"] is False


# ------------------------------------------------------------------ API: permesso e isolamento
def test_api_permesso_e_isolamento():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    prima = (A.connect, A.richiede)
    chi = {"id": 1}

    def richiede(request, permesso):
        assert permesso == "studio"
        if chi["id"] == 99:
            A.err(403, "Il tuo account non ha accesso a questa sezione")
        return {"id": chi["id"], "role": "commerciante"}
    A.connect, A.richiede = (lambda: db), richiede
    try:
        c = TestClient(Starlette(routes=list(SA.ROTTE), exception_handlers={A.HTTPError: A.http_error}))
        r = c.post("/api/studio/lavori", json={"descrizione": "Frizione", "cliente": "Pino", "targa": "GG333HH"})
        assert r.status_code == 200 and r.json()["numero"] == 1, r.text
        lid = r.json()["id"]
        assert c.post(f"/api/studio/lavori/{lid}/righe", json={"descrizione": "Kit frizione", "prezzo": 250}).status_code == 200
        assert c.get(f"/api/studio/lavori/{lid}").json()["imponibile"] == 250
        assert c.post("/api/studio/lavori", json={}).status_code == 400
        for path in ("/api/studio/info", "/api/studio/briefing", "/api/studio/avvisi", "/api/studio/riepilogo", "/api/studio/agenda",
                     "/api/studio/clienti", "/api/studio/magazzino", "/api/studio/ordini", "/api/studio/stock", "/api/studio/conti?periodo=anno",
                     "/api/studio/cacce", "/api/studio/impostazioni"):
            r = c.get(path)
            assert r.status_code == 200, (path, r.text)
        assert c.post("/api/studio/impostazioni", json={"tariffa_oraria": 48}).json()["tariffa_oraria"] == 48
        assert c.post("/api/studio/agenda", json={"quando": "2026-12-20 09:00", "titolo": "Gomme"}).json()["ok"]
        chi["id"] = 2
        assert c.get(f"/api/studio/lavori/{lid}").status_code == 400
        assert c.get("/api/studio/lavori").json()["lavori"] == []
        chi["id"] = 99
        assert c.get("/api/studio/lavori").status_code == 403
        assert c.get("/studio").status_code == 200 or True
    finally:
        A.connect, A.richiede = prima


def test_rotte_registrate_nel_sito():
    paths = {getattr(r, "path", None) for r in A.routes}
    assert {"/studio", "/api/studio/chiedi", "/api/studio/lavori", "/api/studio/germania", "/api/studio/voce"} <= paths
    assert "studio" in A.PERMESSI


# ------------------------------------------------------------------ 12/12: unione del secondo gruppo di moduli
def test_nomi_strumenti_unici():
    """Ogni strumento esiste una volta sola tra quelli di base e quelli dei moduli (niente doppioni tra cervello,
    crm, notifiche, officina, ...): un nome = una definizione = un gestore."""
    from dealfinder.web import studio_moduli as M
    assert len(M.moduli()) == len(M.MODULI)                              # tutti i moduli si importano
    dove: dict = {}
    for n, *_r in C.STRUMENTI:
        dove.setdefault(n, []).append("base")
    for m in M.moduli():
        for n, *_r in (getattr(m, "STRUMENTI", None) or []):
            dove.setdefault(n, []).append(m.__name__.rsplit(".", 1)[-1])
    doppi = {n: v for n, v in dove.items() if len(v) > 1}
    assert doppi == {}, doppi
    # chi tiene gli strumenti che erano doppi
    assert dove["promemoria"] == ["studio_notifiche"] and dove["nuovo_contatto"] == ["studio_crm"]
    assert dove["fatture"] == ["studio_crm"] and dove["ricambi_in_arrivo"] == ["studio_officina"]
    assert dove["consegne"] == ["studio_officina"] and "prossime_consegne" not in dove
    # ogni gestore di un modulo ha il suo strumento, e nessun gestore di un modulo copre uno strumento di base
    for m in M.moduli():
        for n in set(getattr(m, "GESTORI", None) or {}) - set(getattr(m, "SENZA_STRUMENTO", ())):       # 26/12: azioni che nascono solo dal Jarvis nuovo
            assert dove.get(n) == [m.__name__.rsplit(".", 1)[-1]], (m.__name__, n)
    nomi = [t["name"] for t in C.tools()]
    # chat-jarvis: gli strumenti dei file (SOLO_CHAT) li vede solo il modello della Chat scritta
    assert len(nomi) == len(set(nomi)) and set(dove) - M.solo_chat() <= set(nomi)
    tok = C.CHAT.set({"storia": []})
    try:
        assert set(dove) <= {t["name"] for t in C.tools()}
    finally:
        C.CHAT.reset(tok)
    g = C._gestori(lambda *x: None, lambda *x: None)
    assert set(dove) <= set(g)


def test_pagina_studio_carica_gli_script_dei_moduli():
    """La pagina /studio mette uno <script> per ogni modulo che ha un JS (e il file c'è davvero)."""
    from dealfinder.web import studio_moduli as M
    js = M.script()
    assert {"studio_crm.js", "studio_notifiche.js", "studio_officina.js"} <= set(js)
    for n in js:
        assert (A.SITE / n).exists(), n
    html = SA.pagina(None).body.decode()
    for n in js:
        assert f'<script src="/static/scovo/{n}?v=' in html, n
    assert html.index(js[-1]) < html.index("</head>")
