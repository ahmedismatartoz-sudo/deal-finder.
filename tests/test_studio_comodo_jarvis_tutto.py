"""Jarvis "fa tutto" (12/12, studio_tutto.py + studio_gusti.py + piano in studio_cervello): strumenti nuovi (foto,
dati dell'annuncio, vetrina, online), piano di più azioni con UN solo sì (anche "no" e passi falliti), annullamento,
gusti del commerciante, memoria (stile, soprannomi, registro), suggerimenti, prompt.

Calcoli senza database; il resto con Postgres vero (tests/pg_vero): se non c'è, quei test non fanno nulla.
Le risposte dell'AI sono finte (copione), come negli altri test di Studio."""
from __future__ import annotations

import io
import types

import pytest

from dealfinder.web import gestionale as G
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_gusti as GU
from dealfinder.web import studio_moduli as M
from dealfinder.web import studio_tutto as T

_PG: dict = {}
U1 = {"id": 1, "role": "commerciante"}
U2 = {"id": 2, "role": "commerciante"}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_tutto_prova")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, "
                       "listing_id BIGINT, at TIMESTAMPTZ DEFAULT now())")
            pg_vero.migra_studio(db)                 # gestionale + Studio 074-085 (085 = gusti, registro, suggerimenti)
        _PG["db"] = db
    return _PG["db"]


def _pulisci(db):
    for t in ("studio_registro", "studio_gusti", "studio_gusti_profilo", "studio_suggerimenti", "studio_memoria",
              "studio_avvisi", "studio_azioni", "studio_conversazioni", "studio_trattative", "studio_ricambi",
              "studio_prezzi_piani", "gestionale_canali", "gestionale_foto", "gestionale_auto", "gestionale_saloni",
              "studio_clienti"):
        db.execute(f"DELETE FROM {t}")


def _jpeg(colore=(200, 30, 30)) -> bytes:
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (64, 48), colore).save(b, "JPEG")
    return b.getvalue()


def _auto(db, did=1, marca="Volkswagen", modello="Golf", colore="nera", prezzo=16500, foto=4, stato="in_vendita",
          giorni=10, km=80000, comprata=None, carburante="diesel", aggiornato_giorni=0, dotazioni='["Clima"]'):
    aid = db.execute("INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, anno, km, carburante, cambio, potenza_kw, "
                     "prezzo, colore, comprata_a, in_stock_dal, descrizione, dotazioni, aggiornato) VALUES "
                     "(%s,%s,%s,%s,2019,%s,%s,'manuale',85,%s,%s,%s,CURRENT_DATE - %s,'Tagliandata',%s::jsonb, now() - make_interval(days => %s)) "
                     "RETURNING id", (did, stato, marca, modello, km, carburante, prezzo, colore, comprata, giorni,
                                      dotazioni, aggiornato_giorni)).fetchone()["id"]
    for i in range(foto):
        db.execute("INSERT INTO gestionale_foto (auto_id, posizione, contenuto, provata) VALUES (%s,%s,%s,now())",
                   (aid, i, _jpeg((10 * i, 50, 90))))
    return aid


def _salone(db, did=1):
    db.execute("INSERT INTO gestionale_saloni (dealer_id, slug, nome, comune, provincia, sito_attivo) VALUES "
               "(%s, %s, 'WRC Auto', 'Milano', 'MI', true)", (did, f"wrc-{did}"))


def _foto(db, aid):
    return [r["id"] for r in db.execute("SELECT id FROM gestionale_foto WHERE auto_id=%s ORDER BY posizione, id", (aid,)).fetchall()]


def _prezzo(db, aid):
    return db.execute("SELECT prezzo FROM gestionale_auto WHERE id=%s", (aid,)).fetchone()["prezzo"]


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


# ================================================================== registro dei moduli, prompt
def test_modulo_registrato_e_nomi_unici():
    assert "tutto" in M.MODULI and any(m.__name__.endswith("studio_tutto") for m in M.moduli())
    nomi = [t[0] for t in C.tutti_strumenti()]
    assert len(nomi) == len(set(nomi))
    for n in ("foto_auto", "aggiungi_foto", "cambia_foto", "migliora_foto", "modifica_auto", "genera_descrizione",
              "in_vetrina", "mini_sito", "cosa_sai_di_me", "ricorda_preferenza", "cosa_ho_fatto",
              "annulla_ultima_azione", "gusti", "cambia_gusti", "auto_per_me"):
        assert n in nomi and n in C._gestori(lambda *x: None, lambda *x: None)
    # niente strumenti di pubblicazione con i nomi del modulo portali, niente contabilità
    assert not {"pubblica_auto", "togli_auto", "stato_portali", "dove_e_pubblicata"} & set(T.GESTORI)


@pytest.mark.parametrize("nome", ["cambia_foto", "migliora_foto", "modifica_auto", "in_vetrina", "metti_online"])
def test_azioni_che_cambiano_l_annuncio_chiedono_conferma(nome):
    if nome == "metti_online" and "portali" in M.MODULI:
        pytest.skip("con il modulo portali, mettila online è pubblica_auto")
    assert nome in C.conferme() and nome in M.prepara()


@pytest.mark.parametrize("nome", ["foto_auto", "aggiungi_foto", "genera_descrizione", "cosa_sai_di_me", "gusti", "auto_per_me"])
def test_letture_e_cose_sicure_subito(nome):
    assert nome not in C.conferme()


def test_prompt_personalita():
    s = C.SYSTEM
    # 13/12 agente: prompt corto da agente (piano, fino in fondo, un solo sì), più giri
    assert len(s) < 5000 and "fai un piano e portalo fino in fondo" in s
    # 21/12 riordino: «chiedi solo se manca un dato, UNA domanda» sta una volta sola, nel carattere (sezione del prompt)
    from dealfinder.web import studio_carattere as CAR
    assert "chiedi UNA cosa sola e solo se senza quella non puoi proprio partire" in CAR.CARATTERE
    assert "«Sì, fallo»" in s and "provane un'altra" in s
    assert "piano" in T.PROMPT and "auto_per_me" in T.PROMPT and "cosa_sai_di_me" in T.PROMPT
    assert 30 <= C.MAX_PASSI <= 60 and C.PIANO_MAX <= 10


# ================================================================== gusti (senza database)
VENDUTE = ([{"marca": "Volkswagen", "modello": "Golf", "prezzo": p, "km": 90000, "anno": 2018, "carburante": "diesel",
             "fonte": "venduta", "giorni": g, "margine": 1500} for p, g in ((14900, 20), (15500, 25), (13900, 22), (16900, 25))]
           + [{"marca": "Fiat", "modello": "Panda", "prezzo": 8900, "fonte": "venduta", "giorni": 60, "margine": 300},
              {"marca": "Citroen", "modello": "C3", "prezzo": 9000, "fonte": "scartata"}])


def test_profilo_dai_dati_e_perche():
    p = GU.costruisci(VENDUTE)
    assert list(p["modelli"])[0] == "volkswagen|golf" and p["vendute"]["volkswagen|golf"]["n"] == 4
    s = GU.punteggio({"nome": "Volkswagen Golf 2.0 TDI", "prezzo": 15000, "km": 85000, "anno": 2019, "carb": "Diesel"}, p)
    assert s["perche"] == "ne hai vendute 4 simili in media in 23 giorni con 1.500 € di margine medio" and s["punti"] >= 70
    c3 = GU.punteggio({"marca": "Citroën", "modello": "C3", "prezzo": 9000}, p)
    assert c3["punti"] < s["punti"] and not c3["escluso"]


def test_gusti_detti_escludono_e_premiano():
    detti = [{"campo": "marca", "valore": "Citroën", "verso": -1}, {"campo": "carburante", "valore": "benzina", "verso": 1},
             {"campo": "km_max", "valore": "150000", "verso": 1}]
    p = GU.costruisci(VENDUTE, detti)
    assert GU.punteggio({"make": "Citroen", "model": "C4", "price_eur": 10000}, p)["escluso"]
    assert GU.punteggio({"marca": "Opel", "modello": "Corsa", "km": 190000}, p)["escluso"]
    lista = [{"id": 1, "nome": "Citroen C4", "prezzo": 9000}, {"id": 2, "nome": "Opel Corsa", "prezzo": 9000, "carb": "Benzina"},
             {"id": 3, "nome": "Volkswagen Golf", "prezzo": 15000, "carb": "Diesel", "km": 80000}]
    o = GU.ordina_per_gusti(lista, p)
    assert [x["id"] for x in o] == [3, 2] and "preferisci benzina" in o[1]["gusti"]["perche"]
    assert "non vuole: citroen" in GU.riassunto(p) and "km max 150000" in GU.riassunto(p)


@pytest.mark.parametrize("a,atteso", [
    ({"campo": "marca", "valore": "Citroën", "verso": -1}, ("marca", "citroen", -1)),
    ({"valore": "preferisco diesel"}, ("carburante", "diesel", 1)),
    ({"campo": "prezzo_max", "valore": "20 mila"}, ("prezzo_max", "20000", 1)),
    ({"campo": "km_max", "valore": "150.000"}, ("km_max", "150000", 1)),
    ({"campo": "cambio", "valore": "automatico"}, ("cambio", "automatico", 1)),
    ({"campo": "marca", "valore": "VW"}, ("marca", "volkswagen", 1)),
])
def test_leggi_gusto(a, atteso):
    g = GU.leggi_gusto(a)
    assert (g["campo"], g["valore"], g["verso"]) == atteso


def test_gusto_vuoto():
    with pytest.raises(ValueError):
        GU.leggi_gusto({"campo": "marca"})


# ================================================================== foto
def test_foto_copertina_togli_e_annulla():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    golf = _auto(db)
    ids = _foto(db, golf)
    out = C.esegui(db, U1, "foto_auto", {"testo": "golf"})
    assert out["totale"] == 4 and out["foto"][0]["copertina"]
    a, testo = T.prepara_cambia_foto(db, 1, {"testo": "golf nera", "copertina": 3, "togli": "2"})
    assert "copertina" in testo and "tolgo la foto 2" in testo and "ne restano 3" in testo
    assert _foto(db, golf) == ids                                           # niente prima del sì
    out = C.esegui(db, U1, "cambia_foto", a, azione_id=None, riassunto=testo)
    assert out["ok"] and "_annulla" not in out
    assert _foto(db, golf) == [ids[2], ids[0], ids[3]]
    r = C.esegui(db, U1, "annulla_ultima_azione", {})
    assert r["ok"]
    dopo = _foto(db, golf)
    assert len(dopo) == 4 and dopo[0] == ids[0] and dopo[2] == ids[2]       # la tolta torna (id nuovo) al suo posto
    assert bytes(db.execute("SELECT contenuto FROM gestionale_foto WHERE id=%s", (dopo[1],)).fetchone()["contenuto"]) == _jpeg((10, 50, 90))


@pytest.mark.parametrize("a,errore", [({"testo": "golf", "copertina": 9}, "da 1 a 4"), ({"testo": "golf"}, "cosa faccio"),
                                      ({"testo": "golf", "copertina": 1}, "già la copertina"), ({"copertina": 2}, "quale auto")])
def test_foto_errori_detti_prima_del_si(a, errore):
    db = _db()
    if db is None:
        return
    _pulisci(db)
    _auto(db)
    out = C.prepara_azione(db, 1, "cambia_foto", a)
    assert errore in out["errore"]


def test_foto_mandata_in_chat():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    golf = _auto(db, foto=1)
    m = _copione(_usa(("aggiungi_foto", {"testo": "golf"})), _testo("Messa sulla Golf, in fondo."))
    out = C.chiedi(db, U1, "mettila sulla golf", crea=m, allegati=[G.riduci(_jpeg((0, 200, 0)))])
    assert len(_foto(db, golf)) == 2 and out["azione"] is None and out["aggiorna"] == ["stock"]
    # senza foto allegata: lo dice
    m = _copione(_usa(("aggiungi_foto", {"testo": "golf"})), _testo("Non mi è arrivata."))
    C.chiedi(db, U1, "mettila sulla golf", crea=m)
    assert "graffetta" in m.viste[-1]["messages"][-1]["content"][0]["content"]
    assert T.ALLEGATI.get() == ()                                           # la foto non resta per la domanda dopo
    assert "aggiunto 1 foto" in C.esegui(db, U1, "cosa_ho_fatto", {"periodo": "oggi"})["azioni"][0]["cosa"]


def test_migliora_foto_con_il_fornitore_finto(monkeypatch):
    db = _db()
    if db is None:
        return
    _pulisci(db)
    from dealfinder.integrazioni import foto_ai as FA
    from dealfinder.web import gestionale_inserimento as GI
    monkeypatch.setattr(GI, "FOTO", FA.FintoProvider())
    golf = _auto(db, foto=2)
    prima = _foto(db, golf)
    az = C.prepara_azione(db, 1, "migliora_foto", {"testo": "golf"})
    assert "miglioro con l'AI la foto 1" in az["riassunto"]
    out = C.decidi(db, U1, az["azione_id"], True)
    assert out["ok"] and "migliorata" in out["risposta"]
    dopo = _foto(db, golf)
    assert len(dopo) == 2 and dopo[0] not in prima and dopo[1] == prima[1]  # copertina nuova (indirizzo nuovo)


# ================================================================== dati dell'annuncio
def test_modifica_auto_km_optional_e_annulla():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    golf = _auto(db)
    az = C.prepara_azione(db, 1, "modifica_auto", {"testo": "golf", "km": "85.000", "optional_aggiungi": ["Navigatore"],
                                                   "descrizione": "Unico proprietario, tagliandi in Volkswagen"})
    assert "km 80.000 → 85.000" in az["riassunto"] and "Navigatore" in az["riassunto"]
    out = C.decidi(db, U1, az["azione_id"], True)
    assert out["ok"] and "aggiornata" in out["risposta"]
    r = db.execute("SELECT km, dotazioni, descrizione FROM gestionale_auto WHERE id=%s", (golf,)).fetchone()
    assert r["km"] == 85000 and "Navigatore" in r["dotazioni"] and r["descrizione"].startswith("Unico")
    assert C.esegui(db, U1, "annulla_ultima_azione", {})["ok"]
    r = db.execute("SELECT km, dotazioni, descrizione FROM gestionale_auto WHERE id=%s", (golf,)).fetchone()
    assert r["km"] == 80000 and "Navigatore" not in r["dotazioni"] and r["descrizione"] == "Tagliandata"


def test_modifica_auto_errori():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    _auto(db)
    assert "cosa cambio" in C.prepara_azione(db, 1, "modifica_auto", {"testo": "golf"})["errore"]
    assert "non trovo" in C.prepara_azione(db, 1, "modifica_auto", {"testo": "golf", "optional_togli": ["tetto"]})["errore"]
    assert "Targa" in C.prepara_azione(db, 1, "modifica_auto", {"testo": "golf", "targa": "xx"})["errore"]


def test_genera_descrizione_non_salva(monkeypatch):
    db = _db()
    if db is None:
        return
    _pulisci(db)
    golf = _auto(db)
    monkeypatch.setattr(G, "scrivi_annuncio", lambda a: {"titolo": "Golf perfetta", "descrizione": "Bella", "scritto_da": "ai"})
    out = C.esegui(db, U1, "genera_descrizione", {"testo": "golf"})
    assert out["titolo"] == "Golf perfetta"
    assert db.execute("SELECT titolo_annuncio FROM gestionale_auto WHERE id=%s", (golf,)).fetchone()["titolo_annuncio"] is None
    az = C.prepara_azione(db, 1, "modifica_auto", {"testo": "golf", "riscrivi_annuncio": True})
    assert "riscrivo l'annuncio" in az["riassunto"]
    C.decidi(db, U1, az["azione_id"], True)
    r = db.execute("SELECT titolo_annuncio, testo_da FROM gestionale_auto WHERE id=%s", (golf,)).fetchone()
    assert r["titolo_annuncio"] == "Golf perfetta" and r["testo_da"] == "ai"


# ================================================================== vetrina e online
def test_vetrina_e_online():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    golf = _auto(db, stato="bozza")
    assert "mini-sito non c'è" in C.prepara_azione(db, 1, "in_vetrina", {"testo": "golf"})["errore"]
    _salone(db)
    az = C.prepara_azione(db, 1, "in_vetrina", {"testo": "golf"})
    assert "in vetrina" in az["riassunto"]
    out = C.decidi(db, U1, az["azione_id"], True)
    assert out["ok"] and db.execute("SELECT stato FROM gestionale_auto WHERE id=%s", (golf,)).fetchone()["stato"] == "in_vendita"
    assert any(l["tipo"] == "vai" and "/salone/wrc-1/auto/" in l["url"] for l in out["link"])
    assert C.esegui(db, U1, "mini_sito", {})["auto_in_vetrina"] == 1
    if "metti_online" not in C.conferme():
        return
    p = T.pubblica(db, 1, golf, ["autoscout24", "subito"])
    assert p["vai"]["url"] == f"/gestionale#auto={golf}" and {x["portale"] for x in p["portali"]} == {"autoscout24", "subito"}
    assert p["pronti"] == ["AutoScout24", "Subito"]
    panda = _auto(db, marca="Fiat", modello="Panda", foto=1, stato="bozza")
    az = C.prepara_azione(db, 1, "metti_online", {"testo": "panda", "portali": "tutti"})
    assert "almeno 3 foto" in az["riassunto"]
    out = C.decidi(db, U1, az["azione_id"], True)
    assert "Apri la pubblicazione" in [l["testo"] for l in out["link"]] and "manca" in out["risposta"]


# ================================================================== piano: più azioni, UN solo sì
def _tre_cose(golf_testo="golf"):
    return _copione(
        _usa(("foto_auto", {"testo": golf_testo})),
        _usa(("cambia_foto", {"testo": golf_testo, "copertina": 3}), ("cambia_prezzo", {"testo": golf_testo, "prezzo": "15.900"}),
             ("metti_online", {"testo": golf_testo, "portali": "tutti"}) if "metti_online" in C.conferme() else
             # unione 12/12: con il modulo portali "mettila online" è pubblica_auto, dentro lo stesso piano a un solo sì
             ("pubblica_auto", {"testo": golf_testo}) if "pubblica_auto" in C.conferme() else
             ("in_vetrina", {"testo": golf_testo, "si": False})),
        _testo("Faccio tre cose sulla Golf: confermi?"))


def test_piano_tre_azioni_un_solo_si():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    _salone(db)
    golf = _auto(db)
    ids = _foto(db, golf)
    out = C.chiedi(db, U1, "cambia foto alla golf, abbassala a 15.900 e mettila online", crea=_tre_cose())
    az = out["azione"]
    assert az and len(az["passi"]) == 3 and az["riassunto"].startswith("faccio: 1) metto la foto 3 come copertina")
    assert "2) cambio il prezzo della Volkswagen Golf da 16.500 € a 15.900 €" in az["riassunto"]
    assert out["risposta"].endswith("confermi?") and out["passi"] == ["foto_auto", "cambia_foto", "cambia_prezzo",
                                                                       out["passi"][3]]
    assert db.execute("SELECT count(*) AS n FROM studio_azioni WHERE stato='attesa'").fetchone()["n"] == 1
    assert _prezzo(db, golf) == 16500 and _foto(db, golf) == ids                 # niente prima del sì
    si = C.chiedi(db, U1, "sì", crea=NO_AI)
    assert si["ok"] and si["risposta"].startswith("Fatto tutto. 1) ") and "2) " in si["risposta"] and "3) " in si["risposta"]
    assert "annulla" in si["risposta"] and si["azioni_chiuse"] == [az["id"]]
    assert _prezzo(db, golf) == 15900 and _foto(db, golf)[0] == ids[2]
    reg = C.esegui(db, U1, "cosa_ho_fatto", {"periodo": "oggi"})["azioni"]
    assert len(reg) == 3 and all(r["esito"] == "fatto" for r in reg)
    # "annulla" entro 10 minuti: tutto il piano torna come prima
    r = C.esegui(db, U1, "annulla_ultima_azione", {})
    assert r["ok"] and len(r["annullate"]) >= 2
    assert _prezzo(db, golf) == 16500 and _foto(db, golf) == ids


def test_piano_no_annulla_tutto():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    _salone(db)
    golf = _auto(db)
    ids = _foto(db, golf)
    out = C.chiedi(db, U1, "cambia foto alla golf, abbassala a 15.900 e mettila online", crea=_tre_cose())
    no = C.chiedi(db, U1, "no", crea=NO_AI)
    assert no["risposta"] == "Va bene, lascio stare." and no["azioni_chiuse"] == [out["azione"]["id"]]
    assert _prezzo(db, golf) == 16500 and _foto(db, golf) == ids
    assert C.chiedi(db, U1, "sì", crea=lambda **kw: _testo("Dimmi pure."))["risposta"] == "Dimmi pure."
    assert _prezzo(db, golf) == 16500
    assert db.execute("SELECT count(*) AS n FROM studio_registro").fetchone()["n"] == 0


def test_piano_parzialmente_fallito():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    _salone(db)
    golf = _auto(db)
    panda = _auto(db, marca="Fiat", modello="Panda", prezzo=8900)
    m = _copione(_usa(("cambia_foto", {"testo": "panda", "copertina": 2}), ("cambia_prezzo", {"testo": "golf", "prezzo": 15900}),
                      ("modifica_auto", {"testo": "golf", "km": 81000})),
                 _testo("Confermi?"))
    out = C.chiedi(db, U1, "copertina 2 alla panda, golf a 15.900 e km 81.000", crea=m)
    assert len(out["azione"]["passi"]) == 3
    db.execute("UPDATE gestionale_auto SET stato='venduta' WHERE id=%s", (golf,))     # nel frattempo l'ha venduta
    si = C.chiedi(db, U1, "sì", crea=NO_AI)
    assert si["risposta"].startswith("Fatto 1 su 3.") and "2) Non ci sono riuscito" in si["risposta"] and "3) Saltato" in si["risposta"]
    passi = si["esito"]["passi"]
    assert [p["ok"] for p in passi] == [True, False, False] and passi[2].get("saltato")
    assert _foto(db, panda)[0] != _foto(db, golf)[0]
    assert db.execute("SELECT km FROM gestionale_auto WHERE id=%s", (golf,)).fetchone()["km"] == 80000
    st = {r["esito"] for r in db.execute("SELECT esito FROM studio_registro").fetchall()}
    assert st == {"fatto", "errore", "saltato"}
    assert db.execute("SELECT stato FROM studio_azioni WHERE id=%s", (out["azione"]["id"],)).fetchone()["stato"] == "fatta"


def test_piano_stessa_azione_due_volte_si_sostituisce():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    _auto(db)
    m = _copione(_usa(("cambia_prezzo", {"testo": "golf", "prezzo": 15900})),
                 _usa(("cambia_prezzo", {"testo": "golf", "prezzo": 15500})), _testo("A 15.500, confermi?"))
    out = C.chiedi(db, U1, "abbassala a 15.900, anzi 15.500", crea=m)
    assert "a 15.500 €" in out["azione"]["riassunto"] and "passi" not in out["azione"]


def test_piano_errore_in_preparazione_non_entra():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    golf = _auto(db)
    m = _copione(_usa(("cambia_prezzo", {"testo": "golf", "prezzo": 15900}), ("cambia_foto", {"testo": "golf", "copertina": 12})),
                 _testo("Il prezzo sì, la foto 12 non c'è: confermi il prezzo?"))
    out = C.chiedi(db, U1, "golf a 15.900 e copertina la 12", crea=m)
    assert "passi" not in out["azione"] and "15.900" in out["azione"]["riassunto"]
    assert C.chiedi(db, U1, "sì", crea=NO_AI)["ok"] and _prezzo(db, golf) == 15900


def test_contesto_auto_per_gli_strumenti_nuovi():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    golf = _auto(db)
    _auto(db, marca="Fiat", modello="Panda")
    m = _copione(_usa(("foto_auto", {"testo": "golf"})), _testo("Ha 4 foto."),
                 _usa(("cambia_foto", {"copertina": 2})), _testo("Confermi?"))
    C.chiedi(db, U1, "che foto ha la golf?", crea=m)
    out = C.chiedi(db, U1, "metti la seconda come copertina", crea=m)
    a = db.execute("SELECT argomenti FROM studio_azioni WHERE id=%s", (out["azione"]["id"],)).fetchone()["argomenti"]
    assert a["id"] == golf


# ================================================================== memoria: stile, soprannomi, registro
def test_memoria_stile_soprannomi_e_dimentica():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    C.esegui(db, U1, "ricorda_preferenza", {"tipo": "stile", "testo": "risposte cortissime, dammi del tu"})
    C.esegui(db, U1, "ricorda_preferenza", {"tipo": "soprannome", "testo": "la nera è la Golf nera targata AB123CD",
                                            "soprannome": "la nera"})
    C.esegui(db, U1, "ricorda_fatto", {"testo": "Rossi paga a fine mese"})
    fisso, var = C._parti_system(db, 1, frase="ciao")
    assert "Come vuole che rispondi (rispettalo sempre): risposte cortissime" in var
    assert "Soprannomi che usa: la nera è la Golf nera" in var
    assert "risposte cortissime" not in fisso                       # la parte in cache non cambia
    s = C.esegui(db, U1, "cosa_sai_di_me", {})
    assert s["come_vuoi_che_risponda"] == ["risposte cortissime, dammi del tu"] and len(s["soprannomi"]) == 1
    assert [x["testo"] for x in s["cose_che_ricordo"]] == ["Rossi paga a fine mese"]
    pagina = T._pagina_memoria(db, 1, {})
    fid = [x for x in pagina["fatti"] if x["soggetto"] == "stile"][0]["id"]
    T._dimentica_post(db, 1, {"fatto": fid})
    assert C.esegui(db, U1, "cosa_sai_di_me", {})["come_vuoi_che_risponda"] == []
    # isolamento: l'altro salone non vede niente
    assert C.esegui(db, U2, "cosa_sai_di_me", {})["soprannomi"] == []


def test_registro_leggibile_e_nel_prompt():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    golf = _auto(db)
    az = C.prepara_azione(db, 1, "cambia_prezzo", {"id": golf, "prezzo": 15900})
    C.decidi(db, U1, az["azione_id"], True)
    db.execute("UPDATE studio_registro SET creato = now() - interval '1 day'")
    reg = C.esegui(db, U1, "cosa_ho_fatto", {"periodo": "ieri"})["azioni"]
    assert reg[0]["quando"].startswith("ieri alle") and "da 16.500 € a 15.900 €" in reg[0]["cosa"]
    assert C.esegui(db, U1, "cosa_ho_fatto", {"periodo": "oggi"})["azioni"] == []
    assert "Ultime cose che hai fatto per lui: ieri alle" in C._parti_system(db, 1)[1]
    # oltre i 10 minuti non si annulla più
    assert not C.esegui(db, U1, "annulla_ultima_azione", {}).get("ok")


# ================================================================== gusti con il database
def test_gusti_dal_salone_e_auto_per_me(monkeypatch):
    db = _db()
    if db is None:
        return
    _pulisci(db)
    for g in (20, 25, 22, 25):
        _auto(db, stato="venduta", giorni=g, comprata=13000, prezzo=14500, foto=0)
    db.execute("UPDATE gestionale_auto SET venduta_il = in_stock_dal + make_interval(days => 0) + (CURRENT_DATE - in_stock_dal) * interval '1 day'")
    out = C.esegui(db, U1, "gusti", {"ricalcola": True})
    assert "Volkswagen Golf" in out["in_breve"] and out["piu_vendute"][0]["n"] == 4
    assert C.esegui(db, U1, "cambia_gusti", {"campo": "marca", "valore": "Citroën", "piace": False, "testo": "le Citroën no"})["ok"]
    # unione 12/12: con il modulo "auto" le auto che gli piacciono sono TUTTE quelle di Occasioni (studio_auto.cerca, schede
    # Skovo) ordinate da studio_gusti, non le 10 di assistente.cerca_affari: qui si finge solo l'elenco del deal finder
    from dealfinder.web import studio_auto as SAU
    visti = {}

    def finto(conn, user, a):
        visti.update(a)
        schede = [{"id": 7, "nome": "Citroen C3", "marca": "Citroen", "prezzo": 9000, "gain": 900},
                  {"id": 8, "nome": "Fiat Tipo", "marca": "Fiat", "prezzo": 12000, "gain": 1500},
                  {"id": 9, "nome": "Volkswagen Golf 1.6 TDI", "marca": "Volkswagen", "prezzo": 15000,
                   "carb": "Diesel", "km": 90000, "gain": 2000}]
        if a.get("che_mi_piacciono"):
            schede = SAU.ordina_per_gusti(conn, user["id"], schede)       # il punto unico, con studio_gusti vero
        return {"totale": len(schede), "filtri": {"max": a.get("prezzo_max")}, "nome": "Auto", "ordina": "margine",
                "auto": schede}
    monkeypatch.setattr(SAU, "cerca", finto)
    m = _copione(_usa(("auto_per_me", {"prezzo_max": 20000})), _testo("Te ne propongo una."))
    r = C.chiedi(db, U1, "dimmi che auto ci sono oggi sotto i 20k che mi piacciono", crea=m)
    assert visti["prezzo_max"] == 20000 and visti["che_mi_piacciono"] and [x["id"] for x in r["auto"]] == [9, 8]
    assert r["schermo"]["auto"]["che_mi_piacciono"] and r["schermo"]["auto"]["totale"] == 2       # Occasioni, tutte
    res = __import__("json").loads(m.viste[-1]["messages"][-1]["content"][0]["content"])
    assert "_schermo" not in res and res["auto"][0]["perche"].startswith("ne hai vendute 4 simili")
    assert "non vuole: citroen" in C._parti_system(db, 1)[1]
    # "togli": il gusto non vale più
    C.esegui(db, U1, "cambia_gusti", {"valore": "citroen", "togli": True})
    assert GU.detti(db, 1) == []


# ================================================================== suggerimenti
def test_suggerimento_auto_ferma_una_volta(monkeypatch):
    db = _db()
    if db is None:
        return
    _pulisci(db)
    monkeypatch.setattr(D, "in_silenzio", lambda t=None: False)
    _auto(db, marca="Fiat", modello="Punto", giorni=80, aggiornato_giorni=30)
    m = _copione(_usa(("stock", {})), _testo("Hai 1 auto in vendita."))
    out = C.chiedi(db, U1, "che auto ho?", crea=m)
    assert "ferma da 80 giorni" in out["risposta"] and out["proposta"]
    m = _copione(_usa(("stock", {})), _testo("Hai 1 auto in vendita."))
    assert C.chiedi(db, U1, "e adesso?", crea=m)["risposta"] == "Hai 1 auto in vendita."      # non lo ripete
    # di notte mai
    db.execute("DELETE FROM studio_suggerimenti")
    monkeypatch.setattr(D, "in_silenzio", lambda t=None: True)
    assert T.suggerimenti(db, 1) == []


def test_controllo_occasioni_di_notte_niente():
    db = _db()
    if db is None:
        return
    _pulisci(db)
    from datetime import datetime
    assert T.controllo_occasioni(db, 1, datetime(2026, 12, 12, 23, 0, tzinfo=D.ROMA)) == 0


# ================================================================== unione 12/12: "mettila online" = pubblica_auto
def test_mettila_online_e_pubblica_auto_del_modulo_portali(monkeypatch):
    """Con il modulo portali lo strumento metti_online di studio_tutto non c'è; "mettila online" è pubblica_auto (azione
    del piano a un solo sì, sull'auto di cui si parlava) e studio_tutto.pubblica() chiama studio_portali.pubblica()."""
    from dealfinder.web import studio_portali as SP
    assert "portali" in M.MODULI
    nomi = [s[0] for s in M.strumenti()]
    assert "metti_online" not in nomi and "metti_online" not in C.conferme() and "pubblica_auto" in C.conferme()
    assert {"pubblica_auto", "togli_auto"} <= M.usa_auto()             # piano: si salta se il prezzo prima non va
    assert "pubblica_auto" in T.PROMPT and "metti_online" not in T.PROMPT
    chiamate = []
    monkeypatch.setattr(SP, "pubblica", lambda conn, did, a: chiamate.append(a) or {"ok": True, "auto_id": a["id"], "frase": "Fatto."})
    out = T.pubblica(None, 1, 5, ["subito"])
    assert chiamate == [{"id": 5, "portali": ["subito"]}] and out["vai"]["url"] == "/gestionale#auto=5"
    T.pubblica(None, 1, 6)
    assert chiamate[-1] == {"id": 6}                                    # senza portali: quelli collegati (regola di portali)
