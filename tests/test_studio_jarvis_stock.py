"""Jarvis comanda tutto il gestionale (13/12, studio_stock.py): aggiungi_auto (voce, targa, foto della chat, dati che
mancano), modifica_auto con i campi nuovi, foto pronte -> portali con un solo sì (prepara_e_pubblica e avviso quando è
online), elimina_auto, spesa_auto/spese_auto, nota/leggi_note, documenti_auto; «mettila nello stock» porta ad
aggiungi_auto con la conferma. Postgres vero (tests/pg_vero): se non c'è, i test sul database non fanno nulla.
Le risposte dell'AI sono finte (copione), come negli altri test di Studio."""
from __future__ import annotations

import io
import json
import types

import pytest

from dealfinder.web import gestionale as G
from dealfinder.web import gestionale_inserimento as GI
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_moduli as M
from dealfinder.web import studio_stock as S
from dealfinder.web import studio_tutto as T

_PG: dict = {}
U1 = {"id": 1, "role": "commerciante"}
U2 = {"id": 2, "role": "commerciante"}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_stock_prova")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, "
                       "listing_id BIGINT, at TIMESTAMPTZ DEFAULT now())")
            pg_vero.migra_studio(db)                 # gestionale + Studio 074-096 (096 = note auto, preparazioni)
        _PG["db"] = db
    return _PG["db"]


def _pulisci(db):
    for t in ("studio_chat_file", "studio_chat_messaggi", "studio_chat", "studio_posta_collegamenti", "studio_preparazioni", "studio_registro", "studio_avvisi", "studio_azioni", "studio_conversazioni",
              "studio_righe", "studio_lavori", "studio_veicoli", "studio_crm_eventi", "studio_agenda",
              "gestionale_inserimento_foto", "gestionale_inserimenti", "gestionale_visure", "gestionale_uso",
              "gestionale_canali", "gestionale_foto", "gestionale_auto", "gestionale_saloni", "studio_clienti"):
        db.execute(f"DELETE FROM {t}")


@pytest.fixture(autouse=True)
def _ganci(monkeypatch):
    """Niente rete e niente thread: servizio targhe finto, nessuna AI se il test non la dà, lavoro nella richiesta."""
    from dealfinder.integrazioni import visura_targa as VT
    monkeypatch.setattr(GI, "VISURA", VT.FintoProvider())
    monkeypatch.setattr(GI, "CHIEDI", None)
    monkeypatch.setattr(GI, "DISPONIBILE", lambda: False)
    monkeypatch.setattr(GI, "FOTO", None)
    monkeypatch.setattr(S, "SOTTOFONDO", False)
    monkeypatch.setenv("OPENAPI_TOKEN", "finto")
    for k in ("FOTO_AI_KEY", "GEMINI_API_KEY", "NANO_BANANA_KEY"):
        monkeypatch.delenv(k, raising=False)
    from dealfinder.web import app as A
    monkeypatch.setattr(A, "connect", lambda: _db())           # i lavori in sottofondo aprono la loro connessione
    yield


def _jpeg(colore=(200, 30, 30), w=320, h=240) -> bytes:
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (w, h), colore).save(b, "JPEG")
    return b.getvalue()


def _auto(db, did=1, marca="Volkswagen", modello="Golf", prezzo=16500, foto=4, stato="in_vendita", comprata=None):
    aid = db.execute("INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, anno, km, carburante, cambio, potenza_kw, "
                     "prezzo, colore, comprata_a, descrizione) VALUES (%s,%s,%s,%s,2019,80000,'diesel','manuale',85,%s,'nera',%s,"
                     "'Tagliandata') RETURNING id", (did, stato, marca, modello, prezzo, comprata)).fetchone()["id"]
    for i in range(foto):
        db.execute("INSERT INTO gestionale_foto (auto_id, posizione, contenuto, provata) VALUES (%s,%s,%s,now())",
                   (aid, i, _jpeg((10 * i, 50, 90))))
    return aid


def _salone(db, did=1):
    db.execute("INSERT INTO gestionale_saloni (dealer_id, slug, nome, comune, provincia, sito_attivo) VALUES "
               "(%s, %s, 'WRC Auto', 'Milano', 'MI', true)", (did, f"wrc-{did}"))


class _B(types.SimpleNamespace):
    def model_dump(self):
        return dict(self.__dict__)


def _risp(blocchi, stop):
    return types.SimpleNamespace(content=blocchi, stop_reason=stop, usage=types.SimpleNamespace(input_tokens=10, output_tokens=5))


def _usa(*chiamate):
    return _risp([_B(type="tool_use", id=f"t{i}", name=n, input=a) for i, (n, a) in enumerate(chiamate)], "tool_use")


def _testo(t):
    return _risp([_B(type="text", text=t)], "end_turn")


def _copione(*risposte):
    lista = list(risposte)
    viste = []

    def crea(**kw):
        viste.append(kw)
        return lista.pop(0)
    crea.viste = viste
    return crea


NO_AI = lambda **kw: (_ for _ in ()).throw(AssertionError("niente AI per il sì/no"))       # noqa: E731


def _righe(db, did=1):
    return db.execute("SELECT * FROM gestionale_auto WHERE dealer_id=%s ORDER BY id", (did,)).fetchall()


# ================================================================== registro, descrizioni, prompt
def test_strumenti_registrati_con_le_conferme_giuste():
    assert "stock" in M.MODULI
    nomi = [t[0] for t in C.tutti_strumenti()]
    assert len(nomi) == len(set(nomi))
    for n in ("aggiungi_auto", "prepara_e_pubblica", "stato_preparazione", "elimina_auto", "spesa_auto", "spese_auto",
              "nota", "leggi_note", "documenti_auto"):
        assert n in nomi
    conf = C.conferme()
    for n in ("aggiungi_auto", "prepara_e_pubblica", "elimina_auto", "spesa_auto", "modifica_auto", "migliora_foto",
              "cambia_foto", "pubblica_auto", "togli_auto", "cambia_prezzo"):
        assert n in conf, n
    for n in ("stato_preparazione", "spese_auto", "leggi_note", "documenti_auto"):
        assert n not in conf and n in C.SICURI_DOPO_FUORI
    d = {t[0]: t[1] for t in C.tutti_strumenti()}
    assert "mettila nello stock" in d["aggiungi_auto"] and "AZIONE IMPORTANTE" in d["aggiungi_auto"]
    assert "difetti restano veri" in d["prepara_e_pubblica"]
    assert "aggiungi_auto" not in M.usa_auto()            # crea un'auto nuova: mai quella di cui si parlava


def test_prompt_dice_cosa_sa_fare():
    p = M.prompt()
    assert "«mettila nello stock»" in p and "aggiungi_auto" in p and "non dire mai che non hai lo strumento" in p
    assert "graffi, ammaccature e danni" in p
    # 13/12 agente: il prompt fisso non elenca più gli strumenti (li descrivono gli strumenti stessi e i moduli)
    assert "aggiungi_auto" in {t["name"] for t in C.tools()} and len(C.SYSTEM) < 5000
    schema = {t["name"]: t for t in C.tools()}
    assert "km" in schema["aggiungi_auto"]["input_schema"]["properties"]
    assert "prezzo_acquisto" in schema["modifica_auto"]["input_schema"]["properties"]


# ================================================================== aggiungi_auto
def test_mettila_nello_stock_porta_ad_aggiungi_auto_con_conferma():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    m = _copione(_usa(("aggiungi_auto", {"marca": "Fiat", "modello": "Panda", "anno": 2020, "km": "45 mila",
                                         "prezzo": 9900, "prezzo_acquisto": "7.500", "carburante": "benzina",
                                         "cambio": "manuale", "note": "gomme nuove"})),
                 _testo("Metto la Panda nello stock a 9.900: confermi?"))
    out = C.chiedi(db, U1, "mettila tu nello stock: Panda 2020, 45 mila km, presa a 7500, la vendo a 9900", crea=m)
    tools = {t["name"] for t in m.viste[0]["tools"]}
    assert "aggiungi_auto" in tools
    assert out["azione"] and "metto nello stock la Fiat Panda del 2020, 45.000 km" in out["azione"]["riassunto"]
    assert "in vendita a 9.900 €" in out["azione"]["riassunto"] and "pagata 7.500 €" in out["azione"]["riassunto"]
    assert _righe(db) == []                                                  # niente prima del sì
    si = C.chiedi(db, U1, "sì", crea=NO_AI)
    assert si["ok"] and "Fatto: la Fiat Panda è nello stock in vendita" in si["risposta"]
    r = _righe(db)
    assert len(r) == 1 and r[0]["stato"] == "in_vendita" and r[0]["km"] == 45000 and r[0]["prezzo"] == 9900
    assert r[0]["comprata_a"] == 7500 and r[0]["carburante"] == "benzina" and "gomme nuove" in r[0]["note"]
    assert _righe(db, 2) == []                                               # mai nello stock di un altro salone
    assert any(l["url"] == f"/gestionale#auto={r[0]['id']}" for l in si["link"])
    # annulla entro 10 minuti: l'auto esce dallo stock
    assert C.esegui(db, U1, "annulla_ultima_azione", {})["ok"] and _righe(db) == []


def test_aggiungi_auto_chiede_quello_che_manca():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    az = C.prepara_azione(db, 1, "aggiungi_auto", {"marca": "Fiat", "modello": "Panda"})
    assert "mi mancano l'anno e i km" in az["errore"] and "chiedili" in az["errore"]
    az = C.prepara_azione(db, 1, "aggiungi_auto", {"anno": 2020, "km": 1000})
    assert "la marca e il modello" in az["errore"]
    az = C.prepara_azione(db, 1, "aggiungi_auto", {"marca": "Fiat", "modello": "Panda", "anno": 2020, "km": "boh"})
    assert "km" in az["errore"]
    az = C.prepara_azione(db, 1, "aggiungi_auto", {"targa": "XX", "km": 1000})
    assert "AB123CD" in az["errore"]
    # senza prezzo: in bozza
    az = C.prepara_azione(db, 1, "aggiungi_auto", {"marca": "Fiat", "modello": "Panda", "anno": 2020, "km": 30000})
    assert "in bozza (senza prezzo di vendita)" in az["riassunto"]
    assert C.decidi(db, U1, az["azione_id"], True)["ok"] and _righe(db)[0]["stato"] == "bozza"


def test_aggiungi_auto_dalla_targa():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    az = C.prepara_azione(db, 1, "aggiungi_auto", {"targa": "fz 123 ab", "km": 98000, "prezzo": 14900})
    assert "Volkswagen Golf" in az["riassunto"] and "del 2019" in az["riassunto"] and "con la targa" in az["riassunto"]
    assert "FZ123AB" not in az["riassunto"]                                 # la targa non si ripete
    assert C.decidi(db, U1, az["azione_id"], True)["ok"]
    r = _righe(db)[0]
    assert (r["marca"], r["modello"], r["anno"], r["potenza_kw"], r["carburante"], r["targa"]) == \
        ("Volkswagen", "Golf", 2019, 85, "diesel", "FZ123AB")
    # la stessa targa una seconda volta: no
    assert "già nello stock" in C.prepara_azione(db, 1, "aggiungi_auto", {"targa": "FZ123AB", "km": 1})["errore"]


VISIONE = {"targa": {"testo": "GA 456 CD", "confidenza": 0.95, "foto": 0},
           "foto": [{"n": 0, "tipo": "posteriore", "problemi": [], "targa_box": [0.4, 0.6, 0.6, 0.7]},
                    {"n": 1, "tipo": "tre_quarti_anteriore", "problemi": []}],
           "ordine": [1, 0], "colore": "Bianco", "carrozzeria": "citycar", "marca": "Fiat", "modello": "Panda",
           "confidenza_modello": 0.9, "anno_stimato": 2021, "carburante": "ibrida", "cambio": "manuale",
           "difetti_visibili": ["Graffio sul paraurti"], "dotazioni_viste": []}


def test_aggiungi_auto_dalle_foto_della_chat(monkeypatch):
    db = _db()
    if db is None:
        return
    _pulisci(db)
    _salone(db)
    chiamate = []

    def chiedi(task, model, system, contenuto, **kw):
        chiamate.append(task)
        return types.SimpleNamespace(data=VISIONE)
    monkeypatch.setattr(GI, "CHIEDI", chiedi)
    monkeypatch.setattr(GI, "DISPONIBILE", None)
    foto = [G.riduci(_jpeg((200, 200, 200))), G.riduci(_jpeg((10, 10, 200)))]
    # le foto arrivano con la frase, ma i km non li ha detti: Jarvis li chiede, foto e dati restano nella bozza
    tok = T.ALLEGATI.set(tuple(foto))
    try:
        az = C.prepara_azione(db, 1, "aggiungi_auto", {})
    finally:
        T.ALLEGATI.reset(tok)
    assert "mi mancano i km" in az["errore"] and "bozza_id" in az["errore"] and chiamate == ["gestionale_inserimento_foto"]
    bid = int(az["errore"].split("bozza_id ")[1].split()[0])
    b = db.execute("SELECT stato, targa_cifrata FROM gestionale_inserimenti WHERE id=%s", (bid,)).fetchone()
    assert b["stato"] == S.STAGING and b["targa_cifrata"] and "GA456CD" not in b["targa_cifrata"]
    # la frase dopo (senza foto): i km e la bozza
    az = C.prepara_azione(db, 1, "aggiungi_auto", {"bozza_id": bid, "km": "12.000", "prezzo": 11900})
    assert "Fiat Panda" in az["riassunto"] and "con 2 foto" in az["riassunto"] and chiamate == ["gestionale_inserimento_foto"]
    out = C.decidi(db, U1, az["azione_id"], True)
    assert out["ok"] and "con 2 foto" in out["risposta"]
    r = _righe(db)[0]
    assert (r["marca"], r["modello"], r["km"], r["targa"]) == ("Fiat", "Panda", 12000, "GA456CD")
    n = db.execute("SELECT count(*) AS n FROM gestionale_foto WHERE auto_id=%s", (r["id"],)).fetchone()["n"]
    assert n == 2
    b = db.execute("SELECT stato, auto_id, targa_cifrata FROM gestionale_inserimenti WHERE id=%s", (bid,)).fetchone()
    assert b["stato"] == "salvato" and b["auto_id"] == r["id"] and b["targa_cifrata"] is None
    # un altro salone non riprende la bozza
    assert C.prepara_azione(db, 2, "aggiungi_auto", {"bozza_id": bid, "km": 1}).get("errore")


# ================================================================== modifica_auto (campi nuovi)
def test_modifica_auto_acquisto_data_note_allestimento():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    golf = _auto(db)
    az = C.prepara_azione(db, 1, "modifica_auto", {"testo": "golf", "prezzo_acquisto": "12.000", "data_acquisto": "2026-11-02",
                                                   "note": "parabrezza da cambiare", "allestimento": "Highline"})
    t = az["riassunto"]
    assert "prezzo d'acquisto 12.000 €" in t and "data d'acquisto 02/11/2026" in t and "Highline" in t
    assert C.decidi(db, U1, az["azione_id"], True)["ok"]
    r = db.execute("SELECT comprata_a, in_stock_dal, note, versione FROM gestionale_auto WHERE id=%s", (golf,)).fetchone()
    assert r["comprata_a"] == 12000 and str(r["in_stock_dal"])[:10] == "2026-11-02" and r["note"] == "parabrezza da cambiare"
    assert r["versione"] == "Highline"
    # venduta: solo i dati del salone
    venduta = _auto(db, modello="Polo", stato="venduta")
    assert "venduta" in C.prepara_azione(db, 1, "modifica_auto", {"id": venduta, "km": 1000})["errore"]
    assert C.prepara_azione(db, 1, "modifica_auto", {"id": venduta, "prezzo_acquisto": 9000}).get("azione_id")


# ================================================================== foto pronte -> portali, un solo sì
def test_prepara_e_pubblica_un_si_poi_da_solo(monkeypatch):
    monkeypatch.setenv("FOTO_AI", "on")                        # spente dal titolare il 15/12: il giro resta provato
    db = _db()
    if db is None:
        return
    _pulisci(db)
    _salone(db)
    from dealfinder.integrazioni import foto_ai as FA
    monkeypatch.setattr(GI, "FOTO", FA.FintoProvider())
    golf = _auto(db, foto=3)
    prima = [x["id"] for x in db.execute("SELECT id FROM gestionale_foto WHERE auto_id=%s", (golf,)).fetchall()]
    az = C.prepara_azione(db, 1, "prepara_e_pubblica", {"testo": "golf"})
    assert "miglioro con l'AI le 3 foto" in az["riassunto"] and "graffi e difetti restano veri" in az["riassunto"]
    assert "ti avviso quando è online" in az["riassunto"]
    out = C.decidi(db, U1, az["azione_id"], True)
    assert out["ok"]
    j = db.execute("SELECT stato, esito FROM studio_preparazioni WHERE dealer_id=1").fetchone()
    es = j["esito"] if isinstance(j["esito"], dict) else json.loads(j["esito"])
    assert j["stato"] in ("fatta", "attesa_portali") and es["foto"]["migliorate"] >= 1
    dopo = [x["id"] for x in db.execute("SELECT id FROM gestionale_foto WHERE auto_id=%s", (golf,)).fetchall()]
    assert len(dopo) == 3 and set(dopo) != set(prima)
    assert db.execute("SELECT stato FROM gestionale_auto WHERE id=%s", (golf,)).fetchone()["stato"] == "in_vendita"
    if es.get("online"):
        av = db.execute("SELECT tipo, titolo FROM studio_avvisi WHERE dealer_id=1 AND tipo='online'").fetchall()
        assert av and "è online" in av[0]["titolo"]
    st = C.esegui(db, U1, "stato_preparazione", {"testo": "golf"})
    assert st["lavori"] and st["lavori"][0]["auto_id"] == golf
    # senza foto non parte
    nuda = _auto(db, modello="Up", foto=0)
    assert "non ha foto" in C.prepara_azione(db, 1, "prepara_e_pubblica", {"id": nuda})["errore"]


def test_prepara_e_pubblica_senza_ai_pubblica_le_foto_vere():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    _salone(db)
    golf = _auto(db, foto=3)
    az = C.prepara_azione(db, 1, "prepara_e_pubblica", {"testo": "golf"})
    assert "non è attivo" in az["riassunto"] and "miglioro" not in az["riassunto"]


def test_avviso_quando_l_estensione_ha_pubblicato():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    golf = _auto(db)
    jid = db.execute("INSERT INTO studio_preparazioni (dealer_id, auto_id, stato, esito) VALUES (1, %s, 'attesa_portali', "
                     "%s::jsonb) RETURNING id", (golf, json.dumps({"online": ["mini-sito"], "in_coda": ["Subito"]}))).fetchone()["id"]
    from dealfinder.web import studio_dati as D
    assert S.controllo_preparazioni(db, 1, D.ora()) == 0                    # l'estensione non ha ancora finito
    db.execute("INSERT INTO gestionale_canali (auto_id, dealer_id, portale, stato) VALUES (%s, 1, 'subito', 'pubblicato')", (golf,))
    assert S.controllo_preparazioni(db, 2, D.ora()) == 0                    # altro salone: niente
    assert S.controllo_preparazioni(db, 1, D.ora()) == 1
    av = db.execute("SELECT titolo FROM studio_avvisi WHERE dealer_id=1 AND tipo='online'").fetchall()
    assert av and "online su Subito" in av[0]["titolo"]
    assert db.execute("SELECT stato FROM studio_preparazioni WHERE id=%s", (jid,)).fetchone()["stato"] == "fatta"
    from dealfinder.web import studio_notifiche as N
    assert N.categoria({"tipo": "online", "chiave": "online:1"}) == "online" and "online" in N.TIPI_AVVISO_PUSH


def test_aggiungi_auto_con_pubblica_nello_stesso_si():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    _salone(db)
    foto = [G.riduci(_jpeg((200, 200, 200))) for _ in range(3)]
    tok = T.ALLEGATI.set(tuple(foto))
    try:
        az = C.prepara_azione(db, 1, "aggiungi_auto", {"marca": "Fiat", "modello": "Panda", "anno": 2021, "km": 20000,
                                                       "prezzo": 10900, "pubblica": True})
    finally:
        T.ALLEGATI.reset(tok)
    assert "poi la pubblico su tutti i portali collegati e ti avviso quando è online" in az["riassunto"]
    out = C.decidi(db, U1, az["azione_id"], True)
    assert out["ok"]
    r = _righe(db)[0]
    j = db.execute("SELECT auto_id, stato FROM studio_preparazioni WHERE dealer_id=1").fetchone()
    assert j["auto_id"] == r["id"] and j["stato"] in ("fatta", "attesa_portali", "errore")


# ================================================================== elimina, spese, note, documenti
def test_elimina_auto_mai_se_e_sui_portali():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    golf = _auto(db)
    db.execute("INSERT INTO gestionale_canali (auto_id, dealer_id, portale, stato) VALUES (%s, 1, 'subito', 'pubblicato')", (golf,))
    assert "togli_auto" in C.prepara_azione(db, 1, "elimina_auto", {"testo": "golf"})["errore"]
    db.execute("DELETE FROM gestionale_canali")
    assert "non trovata" in C.prepara_azione(db, 2, "elimina_auto", {"id": golf})["errore"]     # altro salone
    az = C.prepara_azione(db, 1, "elimina_auto", {"testo": "golf"})
    assert "tolgo dallo stock la Volkswagen Golf 2019 con le sue 4 foto" in az["riassunto"]
    assert C.decidi(db, U1, az["azione_id"], True)["ok"] and _righe(db) == []


def test_spesa_auto_conta_nel_margine():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    golf = _auto(db, comprata=12000)
    az = C.prepara_azione(db, 1, "spesa_auto", {"testo": "golf", "descrizione": "gomme", "importo": "300"})
    assert "spesa di 300 € (gomme)" in az["riassunto"]
    out = C.decidi(db, U1, az["azione_id"], True)
    assert out["ok"] and "spese in tutto 300 €" in out["risposta"]
    az = C.prepara_azione(db, 1, "spesa_auto", {"id": golf, "descrizione": "carrozzeria", "importo": 450.5})
    C.decidi(db, U1, az["azione_id"], True)
    assert db.execute("SELECT count(*) AS n FROM studio_lavori WHERE gestionale_auto_id=%s", (golf,)).fetchone()["n"] == 1
    s = C.esegui(db, U1, "spese_auto", {"testo": "golf"})
    assert s["spese_totali"] == 750.5 and s["costo_totale"] == 12750.5 and s["margine_stimato"] == 16500 - 12750.5
    assert "errore" in C.prepara_azione(db, 1, "spesa_auto", {"testo": "golf", "descrizione": "x", "importo": "-3"})
    assert "errore" in C.esegui(db, U2, "spese_auto", {"id": golf})                        # altro salone


def test_note_su_auto_cliente_scheda_appuntamento():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    golf = _auto(db)
    out = C.esegui(db, U1, "nota", {"su": "auto", "auto": "golf", "testo": "parabrezza da cambiare"})
    assert out["ok"] and out["auto_id"] == golf
    C.esegui(db, U1, "nota", {"su": "auto", "auto_id": golf, "testo": "cliente Rossi interessato"})
    n = C.esegui(db, U1, "leggi_note", {"su": "auto", "auto_id": golf})["note"]
    assert "parabrezza" in n and "Rossi" in n
    cid = db.execute("INSERT INTO studio_clienti (dealer_id, nome) VALUES (1, 'Mario Bianchi') RETURNING id").fetchone()["id"]
    assert C.esegui(db, U1, "nota", {"su": "cliente", "cliente": "Bianchi", "testo": "paga a fine mese"})["ok"]
    assert "paga a fine mese" in C.esegui(db, U1, "leggi_note", {"cliente_id": cid})["note"][0]
    l = C.esegui(db, U1, "apri_lavoro", {"descrizione": "tagliando", "auto_salone_id": golf})
    assert C.esegui(db, U1, "nota", {"su": "lavoro", "lavoro_id": l["numero"], "testo": "olio 5w30"})["ok"]
    assert "olio" in C.esegui(db, U1, "leggi_note", {"su": "lavoro", "lavoro_id": l["numero"]})["note"]
    app = C.esegui(db, U1, "crea_appuntamento", {"quando": "2030-01-10 10:00", "titolo": "Prova Golf"})
    aid = app.get("id") or db.execute("SELECT id FROM studio_agenda WHERE dealer_id=1").fetchone()["id"]
    assert C.esegui(db, U1, "nota", {"su": "appuntamento", "appuntamento_id": aid, "testo": "porta i documenti"})["ok"]
    assert "documenti" in C.esegui(db, U1, "leggi_note", {"su": "appuntamento", "appuntamento_id": aid})["note"]
    # mai sulle cose di un altro salone; la nota senza testo è un errore
    assert "errore" in C.esegui(db, U2, "nota", {"su": "auto", "auto_id": golf, "testo": "x"})
    assert "errore" in C.esegui(db, U2, "nota", {"su": "appuntamento", "appuntamento_id": aid, "testo": "x"})
    assert "errore" in C.esegui(db, U1, "nota", {"su": "auto", "auto_id": golf})
    assert "nota" in C.esegui(db, U1, "cosa_ho_fatto", {"periodo": "oggi"})["azioni"][0]["cosa"]
    # la nota interna non esce mai nel mini-sito
    assert "note" not in G._pubblica(dict(db.execute(f"SELECT {G.COLONNE} FROM gestionale_auto WHERE id=%s",
                                                     (G.PREZZO_ORE, golf)).fetchone()))


def test_documenti_auto_senza_pratica():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    golf = _auto(db)
    out = C.esegui(db, U1, "documenti_auto", {"testo": "golf"})
    assert out["auto_id"] == golf and out["documenti"] == [] and out["vai"]["url"] == f"/gestionale#auto={golf}"
    assert isinstance(out["mancano_per_il_contratto"], list)
    assert "errore" in C.esegui(db, U2, "documenti_auto", {"id": golf})


def test_foto_auto_da_il_link_per_scaricarle():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    golf = _auto(db, foto=2)
    out = C.esegui(db, U1, "foto_auto", {"testo": "golf"})
    assert out["scarica"] == f"/api/gestionale/auto/{golf}/foto.zip"


# ================================================================== Chat: foto -> foto migliorate -> «pubblica» -> online
def test_chat_foto_migliorate_poi_pubblica_fino_all_avviso(monkeypatch):
    """Il caso del titolare, tutto nella Chat di Jarvis: manda le foto, Jarvis fa le versioni migliorate (vere), il
    titolare scrive «pubblica», dopo UN sì l'auto entra nello stock con le foto nuove e va sui portali da sola; quando
    l'estensione ha pubblicato arriva l'avviso «online»."""
    monkeypatch.setenv("FOTO_AI", "on")
    monkeypatch.setenv("STUDIO_SOTTOFONDO", "0")
    db = _db()
    if db is None:
        return
    _pulisci(db)
    _salone(db)
    from dealfinder.integrazioni import foto_ai as FA
    from dealfinder.web import studio_chat as SC
    from dealfinder.web import studio_dati as D
    from dealfinder.web import studio_portali as SP
    from tests.studio_chat_finto import ModelloCopione
    monkeypatch.setattr(GI, "FOTO", FA.FintoProvider())
    monkeypatch.setattr(D, "in_silenzio", lambda t=None: False)
    tel = {"id": 1, "role": "commerciante", "sid": "telefono-titolare"}
    SP._metti(db, 1, "subito", stato="attivo")                          # Subito collegato con l'estensione

    def parla(testo, *passi, chat=None, files=()):
        m = ModelloCopione(*passi)
        monkeypatch.setattr(SC, "CREA", m)
        return SC.rispondi(db, tel, chat, testo, list(files), None), m

    # 1. le foto in chat; 2. Jarvis fa le versioni migliorate (gli originali restano)
    fs = [SC.carica(db, tel, f"golf{i}.jpg", _jpeg((40 * i, 90, 120), 800, 600))["id"] for i in range(3)]
    out, m = parla("ecco la golf nuova, sistemami le foto", [("migliora_foto_chat", {})], "Fatte 3 foto nuove.", files=fs)
    r = m.r(0)
    assert r["migliorate"] == 3 and len(r["foto_nuove"]) == 3
    nuove = db.execute("SELECT id, da_file, fatto_da FROM studio_chat_file WHERE da_file IS NOT NULL ORDER BY id").fetchall()
    assert [x["da_file"] for x in nuove] == fs and all(x["fatto_da"] == "jarvis" for x in nuove)
    cid = out["chat"]["id"]
    # 3. «pubblica»: l'auto non c'è nello stock -> aggiungi_auto con pubblica, un solo sì
    out, m = parla("pubblica. golf 2019 diesel, 30 mila km, la vendo a 10.900", [("aggiungi_auto", {
        "marca": "Volkswagen", "modello": "Golf", "anno": 2019, "km": "30 mila", "carburante": "diesel", "cambio": "manuale",
        "prezzo": 10900, "pubblica": True})], "Metto la Golf nello stock con le 3 foto nuove e la pubblico: confermi?", chat=cid)
    az = out["messaggio"]["azione"]
    assert az and "con 3 foto (quelle migliorate in chat)" in az["riassunto"] and "la pubblico su" in az["riassunto"]
    assert _righe(db) == []                                                   # niente prima del sì
    # 4. il sì: stock, foto nuove associate, pubblicazione da sola
    dec = SC.decidi_in_chat(db, tel, cid, az["id"], True)
    assert dec["ok"], dec
    auto = _righe(db)[0]
    assert auto["stato"] == "in_vendita" and auto["km"] == 30000
    foto = db.execute("SELECT contenuto FROM gestionale_foto WHERE auto_id=%s ORDER BY posizione", (auto["id"],)).fetchall()
    migliorate = [SC._contenuto(db, 1, x["id"]) for x in nuove]
    originali = [SC._contenuto(db, 1, f) for f in fs]
    assert len(foto) == 3
    from PIL import Image
    dim = lambda b: Image.open(io.BytesIO(b)).size                       # noqa: E731
    assert [dim(bytes(f["contenuto"])) for f in foto] == [dim(G.riduci(b)) for b in migliorate]
    assert [dim(bytes(f["contenuto"])) for f in foto] != [dim(G.riduci(b)) for b in originali]   # le nuove, non gli originali
    j = db.execute("SELECT stato, esito FROM studio_preparazioni WHERE dealer_id=1 AND auto_id=%s", (auto["id"],)).fetchone()
    es = j["esito"] if isinstance(j["esito"], dict) else json.loads(j["esito"])
    assert "mini-sito" in es["online"] and es["in_coda"] == ["Subito"] and j["stato"] == "attesa_portali"
    assert db.execute("SELECT stato FROM gestionale_canali WHERE auto_id=%s AND portale='subito'", (auto["id"],)).fetchone()["stato"] == "richiesto"
    assert "online su mini-sito" in db.execute("SELECT titolo FROM studio_avvisi WHERE tipo='online'").fetchone()["titolo"]
    # l'estensione apre Subito, compila e segna pubblicato con la ricevuta: avviso «online su Subito»
    db.execute("UPDATE gestionale_canali SET stato='pubblicato', url='https://www.subito.it/annuncio' WHERE auto_id=%s", (auto["id"],))
    assert S.controllo_preparazioni(db, 1, D.ora()) == 1
    assert db.execute("SELECT count(*) AS n FROM studio_avvisi WHERE tipo='online' AND titolo LIKE '%%online su Subito%%'").fetchone()["n"] == 1
    assert C.esegui(db, U1, "stato_preparazione", {"id": auto["id"]})["lavori"][0]["stato"] == "finita"


def test_chat_pubblica_auto_gia_nello_stock_con_le_foto_nuove(monkeypatch):
    monkeypatch.setenv("STUDIO_SOTTOFONDO", "0")
    db = _db()
    if db is None:
        return
    _pulisci(db)
    _salone(db)
    from dealfinder.integrazioni import foto_ai as FA
    from dealfinder.web import studio_chat as SC
    from dealfinder.web import studio_dati as D
    from tests.studio_chat_finto import ModelloCopione
    monkeypatch.setattr(GI, "FOTO", FA.FintoProvider())
    monkeypatch.setattr(D, "in_silenzio", lambda t=None: False)
    tel = {"id": 1, "role": "commerciante", "sid": "telefono-titolare"}
    golf = _auto(db, foto=2)
    vecchie = [x["id"] for x in db.execute("SELECT id FROM gestionale_foto WHERE auto_id=%s", (golf,)).fetchall()]

    def parla(testo, *passi, chat=None, files=()):
        m = ModelloCopione(*passi)
        monkeypatch.setattr(SC, "CREA", m)
        return SC.rispondi(db, tel, chat, testo, list(files), None), m

    fs = [SC.carica(db, tel, f"g{i}.jpg", _jpeg((60 * i, 20, 20), 640, 480))["id"] for i in range(3)]
    out, _m = parla("foto nuove della golf, miglioramele", [("migliora_foto_chat", {})], "Fatte.", files=fs)
    out, m = parla("pubblica la golf", [("prepara_e_pubblica", {"testo": "golf"})], "Confermi?", chat=out["chat"]["id"])
    az = out["messaggio"]["azione"]
    assert "le 3 foto della chat già migliorate al posto delle 2 di prima" in az["riassunto"]
    assert "miglioro con l'AI" not in az["riassunto"]                       # già migliorate: non si rifà
    assert SC.decidi_in_chat(db, tel, out["chat"]["id"], az["id"], True)["ok"]
    dopo = [x["id"] for x in db.execute("SELECT id FROM gestionale_foto WHERE auto_id=%s", (golf,)).fetchall()]
    assert len(dopo) == 3 and not set(dopo) & set(vecchie)


# ================================================================== 30/12: marca, anno e km bastano, il prezzo lo sceglie dal mercato
_GOLF = {"marca": "Volkswagen", "modello": "Golf", "anno": 2019, "km": "80 mila", "carburante": "diesel", "pubblica": True, "portali": ["subito"]}


@pytest.fixture()
def prezzo(monkeypatch):
    from dealfinder.ai import client as ai
    r = {"nostro": 14500, "ai": {"prezzo": 14870, "confronti": 9, "perche": "in linea"}, "chieste": []}
    monkeypatch.setattr(G, "prezzo_giusto_zone", lambda riga, basi: {"mercato": r["nostro"], "confronti": 23})

    def finta(task, model, system, content, **k):
        r["chieste"].append((content[0]["text"], k["web_search"]))
        if r["ai"] is None:
            raise RuntimeError("giù")
        return types.SimpleNamespace(data=r["ai"])
    monkeypatch.setattr(ai, "ask_json", finta)
    db = _db()
    if db is None:
        pytest.skip("Postgres vero non disponibile")
    return r, db


def test_senza_prezzo_lo_decide_claude(prezzo):
    r, db = prezzo
    a, frase = S.prepara_aggiungi(db, 1, {**_GOLF, "targa": "AB123CD"})
    assert a["dati"]["prezzo"] == 14850 and a["stato"] == "in_vendita" and "14.850 € (prezzo di mercato scelto da me su 9 auto simili)" in frase
    assert "80000" in r["chieste"][0][0] and "AB123CD" not in r["chieste"][0][0], "la targa non esce"
    s = S.esito_aggiungi({"ok": True, "auto": "Golf", "stato": "in_vendita", "prezzo_scelto": a["prezzo_scelto"], "prezzo_mercato": 14850})
    assert "a 14.850 €: il prezzo l'ho scelto io dal mercato, su 9 auto simili" in s and s.count("14.850") == 1
    a, _ = S.prepara_aggiungi(db, 1, {**_GOLF, "prezzo": 13900})
    assert a["dati"]["prezzo"] == 13900 and "prezzo_scelto" not in a and len(r["chieste"]) == 1, "quello detto vince, senza spendere"
    a, _ = S.prepara_aggiungi(db, 1, {**_GOLF, "pubblica": False})
    assert a["stato"] == "bozza" and not a["dati"].get("prezzo") and len(r["chieste"]) == 1


@pytest.mark.parametrize("ai,nostro,atteso", [(None, 14500, 14500), ({"prezzo": 1480, "confronti": 9}, 14500, 14500), ({"prezzo": None}, 14500, 14500),
                                              ({"prezzo": 14800, "confronti": 2}, 14500, 14500), ({"prezzo": 14800, "confronti": 5}, None, 14800)])
def test_prezzo_strano_o_claude_giu(prezzo, ai, nostro, atteso):
    r, db = prezzo
    r["ai"], r["nostro"] = ai, nostro
    assert S.prepara_aggiungi(db, 1, dict(_GOLF))[0]["dati"]["prezzo"] == atteso


def test_il_prezzo_non_si_inventa(prezzo):
    r, db = prezzo
    r["ai"], r["nostro"] = {"prezzo": None}, None
    with pytest.raises(S.D.Errore, match="troppo poche auto simili"):
        S.prepara_aggiungi(db, 1, dict(_GOLF))
    with pytest.raises(S.D.Errore, match="alimentazione"):
        S.prepara_aggiungi(db, 1, {k: v for k, v in _GOLF.items() if k != "carburante"})


def test_permuta_auto_vecchia_niente_stima_statistica(prezzo, monkeypatch):
    """30/12: Classe C 2010 con 160.000 km stimata 27.850 € dal modello statistico."""
    from dealfinder.web import studio_permuta as PE
    r, db = prezzo
    monkeypatch.setattr(PE, "MERCATO", None)
    monkeypatch.setattr(GI, "basi_per", lambda *a, **k: None)
    v = {"marca": "Mercedes-Benz", "modello": "Classe C", "anno": 2010, "km": 160000, "carburante": "benzina"}
    r["ai"] = {"prezzo": 7520, "confronti": 6}
    assert PE.mercato_per(db, 1, v) == {"mercato": 7500, "confronti": 6, "perche": None, "fonte": "web"}
    r["ai"] = None
    assert PE.mercato_per(db, 1, v) is None


# ================================================================== 30/12: «voglio che si arrangi»: cavalli, kW e mese li trova lui
def test_dati_tecnici_ricavati_da_solo(prezzo, monkeypatch):
    r, db = prezzo
    monkeypatch.setenv("ANTHROPIC_API_KEY", "prova")
    r["ai"] = {"carburante": "benzina", "potenza_kw": 115, "cambio": "manuale", "km": 5}
    a, frase = S.prepara_aggiungi(db, 1, {"marca": "Mercedes-Benz", "modello": "C 180", "anno": 2010, "km": "160 mila", "cambio": "automatico", "prezzo": 8000,
                                          "pubblica": True, "portali": ["subito"]})
    d = a["dati"]
    assert (d["carburante"], d["potenza_kw"], d["mese"], d["cambio"], d["km"]) == ("benzina", 115, 1, "automatico", 160000), "quello detto non si tocca"
    assert "ho messo io benzina, 115 kW (156 CV) e mese di immatricolazione gennaio" in frase
    out = S.aggiungi_auto(db, {"id": 1}, {**a, "pubblica": False})
    assert "115 kW (156 CV)" in S.esito_aggiungi(out)


def test_auto_gia_in_stock_completata_prima_di_pubblicare(prezzo, monkeypatch):
    from dealfinder.web import studio_portali as SP
    r, db = prezzo
    monkeypatch.setenv("ANTHROPIC_API_KEY", "prova")
    r["ai"] = {"carburante": "benzina", "potenza_kw": 5000, "cambio": None}
    aid = db.execute("INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, anno, km, prezzo) VALUES (1,'in_vendita','Mercedes-Benz','C 180',2010,160000,8000) RETURNING id").fetchone()["id"]
    db.execute("INSERT INTO gestionale_foto (auto_id, posizione, contenuto) VALUES (%s, 0, %s)", (aid, b"x"))
    out = SP.pubblica(db, 1, {"id": aid, "portali": ["subito"]})
    g = db.execute("SELECT mese, carburante, potenza_kw, cambio FROM gestionale_auto WHERE id=%s", (aid,)).fetchone()
    assert (g["mese"], g["carburante"], g["potenza_kw"], g["cambio"]) == (1, "benzina", None, None), "una potenza assurda non si scrive"
    assert "ho messo io benzina e mese di immatricolazione gennaio" in out["frase"]
    monkeypatch.setattr(SP, "pilota_pronto", lambda c, d: True)
    assert SP.mancanti(db, 1, dict(g, marca="M", modello="C", anno=2010, km=1, prezzo=1), [1], None, "subito") == [], "una foto basta, il comune lo sa il portale"
