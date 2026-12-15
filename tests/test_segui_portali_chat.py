"""15/12 (titolare: «se sta lavorando ci deve essere la rotellina e quando finisce mi deve avvisare da solo: fatto /
fallito»): il seguito in chat dei PORTALI delle auto (studio_segui_portali).

- parole: titolo del messaggio, riga accanto alla rotellina, frasi finali;
- Postgres vero (lo stesso di test_studio_comodo_portali): dato lo stato di gestionale_canali il `leggi` torna None /
  stringa / (testo, extra) giusti per pubblica, togli, vendi, prezzo e per il lavoro «prepara e pubblica»;
- agganci: i gestori chiamano studio_chat.segui_in_chat (qui finta) e lo dicono nell'esito solo se è partito davvero;
  se il seguito non parte lo strumento va come prima."""
from __future__ import annotations

import json

import pytest

from dealfinder.web import studio_chat as CH
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_portali as SP
from dealfinder.web import studio_segui_portali as SEG
from dealfinder.web import studio_stock as SK

from tests.test_studio_comodo_portali import U1, _auto, _canali, _spenta_da, pg  # noqa: F401 (fixture)


class Orologio:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture()
def chat(monkeypatch):
    """studio_chat.segui_in_chat finta: ricorda titolo e `leggi`, torna l'id del messaggio (o quello che si vuole)."""
    visti = {"chiamate": [], "torna": 77}

    def finta(titolo, leggi, ogni_s=3.0):
        if isinstance(visti["torna"], Exception):
            raise visti["torna"]
        visti["chiamate"].append((titolo, leggi, ogni_s))
        return visti["torna"]
    monkeypatch.setattr(CH, "segui_in_chat", finta)
    return visti


def _pubblicato(db, aid, portale, url=None, prezzo=14900):
    db.execute("INSERT INTO gestionale_canali (auto_id, dealer_id, portale, stato, url, prezzo) VALUES (%s,1,%s,'pubblicato',%s,%s) "
               "ON CONFLICT (auto_id, portale) DO UPDATE SET stato='pubblicato', url=EXCLUDED.url, prezzo=EXCLUDED.prezzo",
               (aid, portale, url or f"https://www.{portale}.it/annuncio-{aid}.htm", prezzo))


# ================================================================== senza database
def test_chiavi_titolo_e_nome():
    assert SEG._chiavi(["Subito", "autoscout24", "mini-sito", "Google", "boh", "Subito"]) == ["subito", "autoscout24"]
    assert SEG._nome("Volkswagen Golf 2019") == "Volkswagen Golf" and SEG._nome("") == "auto"
    assert SEG.titolo("pubblica", "Golf", ["autoscout24", "subito"]) == "pubblico la Golf su AutoScout24 e Subito"
    assert SEG.titolo("togli", "Golf", ["subito"]) == "tolgo la Golf da Subito"
    assert SEG.titolo("vendi", "Golf", ["subito"]) == "tolgo la Golf da Subito"
    assert SEG.titolo("prezzo", "Golf", ["subito"]) == "aggiorno il prezzo della Golf su Subito"


def test_componi_avanzamento_ed_esiti():
    stati = {"autoscout24": ("fatto", None), "subito": ("aperto", "in corso")}
    assert SEG._componi("pubblica", "Golf", stati, {}, None, False, []) == "portali · AutoScout24 fatto, Subito in corso"
    t, extra = SEG._componi("pubblica", "Golf", {"autoscout24": ("fatto", None), "subito": ("fatto", None)},
                            {"subito": {"url": "https://www.subito.it/a.htm"}, "autoscout24": {"url": None}}, None, False, [])
    assert t == "La Golf è online su AutoScout24 e Subito."
    assert extra["portali_esito"]["esito"] == "fatto"
    assert extra["link"] == [{"tipo": "apri", "url": "https://www.subito.it/a.htm", "testo": "Annuncio su Subito"}]
    t, extra = SEG._componi("pubblica", "Golf", {"autoscout24": ("fatto", None), "subito": ("ko", "mancano le foto")}, {}, None, False, [])
    assert t == "La Golf è online su AutoScout24. Su Subito non è riuscita: mancano le foto." and extra["portali_esito"]["esito"] == "parziale"
    # Chrome spento: si chiude subito con la frase, anche se un portale era già andato
    t, extra = SEG._componi("pubblica", "Golf", stati, {}, "spenta", False, [])
    assert t == ("La Golf è online su AutoScout24. Chrome con l'estensione è spento: gli annunci partono appena lo accendi "
                 "(in coda: la Golf su Subito).")
    assert extra["portali_esito"]["esito"] == "fermo" and "in_corso" not in extra
    t, extra = SEG._componi("togli", "Golf", {"subito": ("aperto", "in coda")}, {}, None, True, [])
    assert t == "Togliere la Golf da Subito ci sta mettendo troppo: guarda la sezione Portali." and extra["portali_esito"]["esito"] == "tempo"


def test_leggi_non_solleva_mai():
    class Rotta:
        def execute(self, *a, **k):
            raise RuntimeError("database giù")

        def rollback(self):
            raise RuntimeError("anche questo")
    ora = Orologio()
    leggi = SEG.lettore(1, 5, ["subito"], "pubblica", "Golf", orologio=ora)
    assert leggi(Rotta()) is None                                    # si riprova al giro dopo
    ora.t += SEG.TETTO_MIN * 60 + 1
    t, extra = leggi(Rotta())                                         # ma dopo 15 minuti si chiude lo stesso
    assert t == "La pubblicazione della Golf su Subito ci sta mettendo troppo: guarda la sezione Portali." and extra == {}
    prep = SEG.lettore_preparazione(1, 9, "Golf", orologio=ora)
    assert prep(Rotta()) is None


def test_senza_portali_o_fuori_dalla_chat_niente(chat):
    assert SEG.segui(None, 1, 5, ["mini-sito", "Google"], "pubblica", nome="Golf") is None      # niente che passi dall'estensione
    assert SEG.segui(None, 1, 5, [], "togli", nome="Golf") is None and not chat["chiamate"]
    chat["torna"] = None                                             # fuori dalla Chat grande: segui_in_chat torna None
    out = SEG.dopo(None, 1, {"ok": True, "auto": "VW Golf 2019", "auto_id": 5, "in_coda": ["Subito"], "frase": "Su Subito lo preparo adesso."},
                   "pubblica")
    assert out["frase"] == "Su Subito lo preparo adesso." and "nota" not in out and "segue_in_chat" not in out
    assert chat["chiamate"][0][0] == "pubblico la VW Golf su Subito"


def test_troppi_seguiti_in_una_risposta(monkeypatch, chat):
    monkeypatch.setattr(CH, "in_sfondo_attivo", lambda: {"did": 1, "chat_id": 3, "dopo": [object()] * SEG.PER_RISPOSTA})
    assert SEG.segui(None, 1, 5, ["subito"], "pubblica", nome="Golf") is None and not chat["chiamate"]


# ================================================================== Postgres vero: pubblica
def test_pubblica_avanza_e_finisce_da_sola(pg, chat):
    db = pg["db"]
    aid = _auto(db)
    _spenta_da(db, 1)                                                 # Chrome acceso: sentito un minuto fa
    out = SP.GESTORI["pubblica_auto"](db, U1, {"id": aid, "portali": ["autoscout24", "subito"]})
    assert set(out["in_coda"]) == {"AutoScout24", "Subito"}
    # l'esito dello strumento dice che il resto arriva da solo (al titolare nella frase, al modello nella nota)
    assert out["frase"].endswith("compilo e premo io Pubblica (hai già detto sì). " + SEG.FRASE_UTENTE)
    assert "NON dire che sui portali è fatto e non aspettare" in out["nota"] and out["segue_in_chat"] is True
    (titolo, leggi, ogni_s), = chat["chiamate"]
    assert titolo == "pubblico la Volkswagen Golf su AutoScout24 e Subito" and ogni_s == SEG.OGNI_S
    assert leggi(db) == "portali · AutoScout24 in coda, Subito in coda"
    db.execute("UPDATE gestionale_canali SET controllato_il=now() WHERE auto_id=%s", (aid,))       # l'estensione li ha presi
    assert leggi(db) == "portali · AutoScout24 in corso, Subito in corso"
    _pubblicato(db, aid, "autoscout24", "https://www.autoscout24.it/annunci/golf-1")
    assert leggi(db) == "portali · AutoScout24 fatto, Subito in corso"
    db.execute("UPDATE gestionale_canali SET stato='compilato' WHERE auto_id=%s AND portale='subito'", (aid,))
    assert leggi(db) == "portali · AutoScout24 fatto, Subito modulo compilato"
    _pubblicato(db, aid, "subito", "https://www.subito.it/auto/golf-2.htm")
    testo, extra = leggi(db)
    assert testo == "La Volkswagen Golf è online su AutoScout24 e Subito."
    assert extra["portali_esito"] == {"cosa": "pubblica", "esito": "fatto", "stati": {"autoscout24": "fatto", "subito": "fatto"}}
    assert [l["url"] for l in extra["link"]] == ["https://www.autoscout24.it/annunci/golf-1", "https://www.subito.it/auto/golf-2.htm"]
    json.dumps(extra)
    # sola lettura: il seguito non ha cambiato niente
    assert _canali(db, aid) == {"autoscout24": "pubblicato", "subito": "pubblicato"}


def test_chrome_spento_si_chiude_subito(pg, chat):
    db = pg["db"]
    aid = _auto(db)
    _spenta_da(db, 125)
    out = SP.GESTORI["pubblica_auto"](db, U1, {"id": aid, "portali": ["autoscout24", "subito"]})
    leggi = chat["chiamate"][0][1]
    testo, extra = leggi(db)
    assert testo == ("Chrome con l'estensione è spento: gli annunci partono appena lo accendi (in coda: la Volkswagen Golf su "
                     "AutoScout24 e Subito).")
    assert extra["portali_esito"]["esito"] == "fermo"
    assert _canali(db, aid) == {"autoscout24": "richiesto", "subito": "richiesto"} and out["ok"]     # la coda resta com'è
    # estensione mai vista: stessa cosa, con la sua frase
    db.execute("DELETE FROM gestionale_estensione")
    testo, _e = leggi(db)
    assert testo.startswith("Sul computer del salone manca l'estensione Skovo per Chrome") and "appena la installi" in testo


def test_tetto_quindici_minuti(pg, chat):
    db = pg["db"]
    aid = _auto(db)
    _spenta_da(db, 1)
    ora = Orologio()
    leggi = SEG.lettore(1, aid, ["subito"], "pubblica", "Volkswagen Golf 2019", orologio=ora)
    SP.pubblica(db, 1, {"id": aid, "portali": ["subito"]})
    assert leggi(db) == "portali · Subito in coda"
    ora.t += SEG.TETTO_MIN * 60 - 5
    assert leggi(db) == "portali · Subito in coda"
    ora.t += 10
    testo, extra = leggi(db)
    assert testo == "La pubblicazione della Volkswagen Golf su Subito ci sta mettendo troppo: guarda la sezione Portali."
    assert extra["portali_esito"]["esito"] == "tempo"


def test_non_riuscita_con_il_motivo(pg, chat):
    db = pg["db"]
    aid = _auto(db)
    _spenta_da(db, 1)
    SP.pubblica(db, 1, {"id": aid, "portali": ["autoscout24", "subito"]})
    leggi = SEG.lettore(1, aid, ["autoscout24", "subito"], "pubblica", "Volkswagen Golf")
    # l'estensione dice che in Subito il salone non è entrato (studio_portali.coda, parametro fuori=)
    db.execute("UPDATE studio_posta_collegamenti SET errore='non sei entrato: apri Subito in Chrome' WHERE dealer_id=1 AND tipo='portale:subito'")
    assert leggi(db) == "portali · AutoScout24 in coda, Subito non riuscito"       # l'altro portale va avanti
    _pubblicato(db, aid, "autoscout24")
    testo, extra = leggi(db)
    assert testo == ("La Volkswagen Golf è online su AutoScout24. Su Subito non è riuscita: in Chrome non risulti entrato su "
                     "Subito (entra con il tuo account e l'annuncio parte da solo).")
    assert extra["portali_esito"]["esito"] == "parziale"
    # tolta dalla coda nel frattempo: lo dice
    db.execute("DELETE FROM gestionale_canali WHERE auto_id=%s AND portale='subito'", (aid,))
    assert leggi(db)[0] == "La Volkswagen Golf è online su AutoScout24. Su Subito la pubblicazione è stata annullata."
    # venduta mentre aspettava: non la pubblica più nessuno
    aid2 = _auto(db, modello="Polo", targa="ZZ999ZZ")
    SP.pubblica(db, 1, {"id": aid2, "portali": ["subito"]})
    db.execute("UPDATE studio_posta_collegamenti SET errore=NULL WHERE dealer_id=1")
    db.execute("UPDATE gestionale_auto SET stato='venduta' WHERE id=%s", (aid2,))
    testo, extra = SEG.lettore(1, aid2, ["subito"], "pubblica", "Volkswagen Polo")(db)
    assert testo == "Su Subito non è riuscita: l'auto non è più in vendita." and extra["portali_esito"]["esito"] == "fallito"


def test_isolamento_tra_saloni(pg):
    db = pg["db"]
    aid = _auto(db)
    _spenta_da(db, 1)
    SP.pubblica(db, 1, {"id": aid, "portali": ["subito"]})
    testo, extra = SEG.lettore(2, aid, ["subito"], "pubblica", "Golf")(db)         # un altro salone non vede niente
    assert testo == "La Golf non c'è più nello stock: sui portali non faccio altro." and extra == {}


# ================================================================== togli, vendi, prezzo
def test_togli_segue_la_coda(pg, chat):
    db = pg["db"]
    aid = _auto(db)
    _spenta_da(db, 1)
    _pubblicato(db, aid, "subito")
    _pubblicato(db, aid, "autoscout24")
    out = SP.GESTORI["togli_auto"](db, U1, {"id": aid, "portali": ["subito", "autoscout24"]})
    assert out["in_coda"] == ["Subito", "AutoScout24"] and out["frase"].endswith(SEG.FRASE_UTENTE)
    (titolo, leggi, _s), = chat["chiamate"]
    assert titolo == "tolgo la Volkswagen Golf da Subito e AutoScout24"
    assert leggi(db) == "portali · Subito in coda, AutoScout24 in coda"
    db.execute("UPDATE gestionale_canali SET stato='tolto' WHERE auto_id=%s AND portale='subito'", (aid,))
    assert leggi(db) == "portali · Subito fatto, AutoScout24 in coda"
    db.execute("UPDATE gestionale_canali SET stato='pubblicato' WHERE auto_id=%s AND portale='autoscout24'", (aid,))   # «rimettila»
    testo, extra = leggi(db)
    assert testo == ("La Volkswagen Golf non è più su Subito. Su AutoScout24 l'annuncio resta online: la rimozione è stata "
                     "annullata.")
    assert "link" not in extra
    # Chrome spento: frase del togliere
    _pubblicato(db, aid, "autoscout24")
    SP.togli(db, 1, {"id": aid, "portali": ["autoscout24"]})
    _spenta_da(db, 90)
    assert SEG.lettore(1, aid, ["autoscout24"], "togli", "Volkswagen Golf")(db)[0] == (
        "Chrome con l'estensione è spento: la Volkswagen Golf esce da AutoScout24 appena lo accendi.")


def test_vendi_auto_segue_il_togli_ovunque(pg, chat):
    db = pg["db"]
    aid = _auto(db)
    _spenta_da(db, 1)
    _pubblicato(db, aid, "subito")
    _pubblicato(db, aid, "autoscout24")
    out = D.vendi_auto(db, 1, {"id": aid, "prezzo_vendita": 14500})
    assert out["annunci_da_togliere"] == 2 and out["segue_in_chat"] is True and "NON dire" in out["nota"]
    (titolo, leggi, _s), = chat["chiamate"]
    assert titolo == "tolgo la Volkswagen Golf da AutoScout24 e Subito"
    assert leggi(db) == "portali · AutoScout24 in corso, Subito in corso"
    db.execute("UPDATE gestionale_canali SET stato='tolto' WHERE auto_id=%s AND portale='subito'", (aid,))
    assert leggi(db) == "portali · AutoScout24 in corso, Subito fatto"
    db.execute("UPDATE gestionale_canali SET stato='tolto' WHERE auto_id=%s", (aid,))
    testo, extra = leggi(db)
    assert testo == "La Volkswagen Golf non è più su AutoScout24 e Subito." and extra["portali_esito"]["esito"] == "fatto"
    # venduta senza annunci online: niente da seguire, esito come prima
    aid2 = _auto(db, modello="Polo", targa="ZZ999ZZ")
    out2 = D.vendi_auto(db, 1, {"id": aid2})
    assert out2["annunci_da_togliere"] == 0 and "segue_in_chat" not in out2 and len(chat["chiamate"]) == 1
    # «Non era venduta»: la coda è ferma, il messaggio si chiude
    aid3 = _auto(db, modello="Tiguan", targa="YY888YY")
    _pubblicato(db, aid3, "subito")
    D.vendi_auto(db, 1, {"id": aid3})
    leggi3 = chat["chiamate"][-1][1]
    assert leggi3(db) == "portali · Subito in corso"
    db.execute("UPDATE gestionale_auto SET togli_ovunque_dal=NULL WHERE id=%s", (aid3,))
    assert leggi3(db)[0] == "Su Subito l'annuncio resta online: la rimozione è stata annullata."


def test_cambia_prezzo_segue_l_aggiornamento(pg, chat):
    db = pg["db"]
    aid = _auto(db)
    _spenta_da(db, 1)
    _pubblicato(db, aid, "subito")
    out = D.cambia_prezzo(db, 1, {"id": aid, "prezzo": 13900})
    assert out["portali"][0]["stato"] == "da_solo" and out["segue_in_chat"] is True
    assert out["nota"].startswith("Sui portali: si aggiorna da solo su Subito.") and "NON dire" in out["nota"]
    (titolo, leggi, _s), = chat["chiamate"]
    assert titolo == "aggiorno il prezzo della Volkswagen Golf su Subito"
    assert leggi(db) == "portali · Subito in coda"
    db.execute("UPDATE gestionale_canali SET prezzo_stato='in_corso', prezzo_chiesto=13900, prezzo_tentativi=1, prezzo_il=now() "
               "WHERE auto_id=%s", (aid,))
    assert leggi(db) == "portali · Subito in corso"
    db.execute("UPDATE gestionale_canali SET prezzo_stato='a_mano', prezzo_motivo='il portale chiede un controllo' WHERE auto_id=%s", (aid,))
    testo, extra = leggi(db)
    assert testo == "Su Subito il prezzo non si è aggiornato: il portale chiede un controllo (va fatto a mano sull'annuncio)."
    assert extra["portali_esito"]["esito"] == "fallito"
    db.execute("UPDATE gestionale_canali SET prezzo=13900, prezzo_stato='aggiornato' WHERE auto_id=%s", (aid,))
    testo, extra = leggi(db)
    assert testo == "Il prezzo della Volkswagen Golf è aggiornato su Subito." and extra["link"][0]["testo"] == "Annuncio su Subito"
    # prezzo cambiato di nuovo: il seguito vecchio si chiude (quello nuovo ha il suo messaggio)
    D.cambia_prezzo(db, 1, {"id": aid, "prezzo": 13500})
    assert leggi(db) == ("Il prezzo della Volkswagen Golf è cambiato di nuovo: sui portali va quello nuovo.", {})
    assert len(chat["chiamate"]) == 2
    # Chrome spento: si chiude subito
    _spenta_da(db, 60)
    assert chat["chiamate"][-1][1](db)[0] == ("Chrome con l'estensione è spento: il prezzo della Volkswagen Golf su Subito si "
                                              "aggiorna appena lo accendi.")
    # da fare a mano (estensione mai vista): niente seguito
    db.execute("DELETE FROM gestionale_estensione")
    out3 = D.cambia_prezzo(db, 1, {"id": aid, "prezzo": 13000})
    assert out3["portali"][0]["stato"] == "a_mano" and "segue_in_chat" not in out3 and len(chat["chiamate"]) == 2


# ================================================================== agganci: mai un errore, niente fuori dalla chat
def test_il_seguito_non_fa_mai_fallire_lo_strumento(pg, chat):
    db = pg["db"]
    aid = _auto(db)
    _spenta_da(db, 1)
    _pubblicato(db, aid, "autoscout24")
    chat["torna"] = RuntimeError("chat rotta")
    out = SP.GESTORI["pubblica_auto"](db, U1, {"id": aid, "portali": ["subito"]})
    assert out["ok"] and out["in_coda"] == ["Subito"] and "segue_in_chat" not in out and "nota" not in out
    assert out["frase"] == "Su Subito lo preparo adesso nel tuo Chrome: compilo e premo io Pubblica (hai già detto sì)."
    assert D.cambia_prezzo(db, 1, {"id": aid, "prezzo": 14000})["adesso"] == 14000
    assert D.vendi_auto(db, 1, {"id": aid})["annunci_da_togliere"] == 1
    assert SP.GESTORI["togli_auto"](db, U1, {"id": aid, "portali": ["autoscout24"]})["ok"]


def test_fuori_dalla_chat_grande_tutto_come_prima(pg):
    """Senza la Chat grande (segui_in_chat vero, in_sfondo_attivo None): nessun messaggio, frase di sempre."""
    db = pg["db"]
    aid = _auto(db)
    _spenta_da(db, 1)
    assert CH.in_sfondo_attivo() is None
    out = SP.GESTORI["pubblica_auto"](db, U1, {"id": aid, "portali": ["subito"]})
    assert out["frase"] == "Su Subito lo preparo adesso nel tuo Chrome: compilo e premo io Pubblica (hai già detto sì)."
    assert "nota" not in out and "segue_in_chat" not in out


# ================================================================== prepara e pubblica
def _preparazione(db, aid, stato, passi, esito=None):
    return db.execute("INSERT INTO studio_preparazioni (dealer_id, auto_id, stato, passi, esito) VALUES (1,%s,%s,%s::jsonb,%s::jsonb) "
                      "RETURNING id", (aid, stato, json.dumps(passi), json.dumps(esito or {}))).fetchone()["id"]


def test_preparazione_foto_poi_portali(pg, chat):
    db = pg["db"]
    db.execute("DELETE FROM studio_preparazioni")
    aid = _auto(db)
    _spenta_da(db, 1)
    jid = _preparazione(db, aid, "in_corso", {"migliora": True, "pubblica": True})
    out = SEG.dopo(db, 1, {"ok": True, "auto_id": aid, "auto": "Volkswagen Golf", "preparazione_id": jid, "in_corso": True,
                           "frase": "Parto: miglioro le foto e poi la pubblico e ti avviso quando è online"}, "prepara")
    assert out["frase"].endswith("ti avviso quando è online " + SEG.FRASE_UTENTE) and "NON dire" in out["nota"]
    (titolo, leggi, _s), = chat["chiamate"]
    assert titolo == "preparo la Volkswagen Golf"
    assert leggi(db) == "foto · le sto migliorando"
    # foto fatte, annunci in coda all'estensione: da qui segue i portali
    SP.pubblica(db, 1, {"id": aid, "portali": ["sito", "subito"]})
    db.execute("UPDATE studio_preparazioni SET stato='attesa_portali', esito=%s::jsonb WHERE id=%s",
               (json.dumps({"online": ["mini-sito"], "in_coda": ["Subito"], "frase": "Volkswagen Golf: 3 foto migliorate"}), jid))
    assert leggi(db) == "portali · Subito in coda"
    _pubblicato(db, aid, "subito")
    testo, extra = leggi(db)
    assert testo == "La Volkswagen Golf è online su mini-sito e Subito." and extra["portali_esito"]["esito"] == "fatto"
    # lavoro finito male: lo dice con il motivo
    jid2 = _preparazione(db, aid, "errore", {"migliora": True, "pubblica": True},
                         {"frase": "Volkswagen Golf: invio ai portali sospeso: nessuna foto migliorata, controlla gli originali"})
    testo, extra = SEG.lettore_preparazione(1, jid2, "Volkswagen Golf")(db)
    assert testo == ("La Volkswagen Golf non è andata online. Volkswagen Golf: invio ai portali sospeso: nessuna foto migliorata, "
                     "controlla gli originali.")
    assert extra["portali_esito"]["esito"] == "fallito"
    # finito bene dalle automazioni (controllo_preparazioni) prima del nostro giro
    jid3 = _preparazione(db, aid, "fatta", {"pubblica": True}, {"online": ["mini-sito", "Subito"], "frase": "Online su mini-sito e Subito."})
    assert SEG.lettore_preparazione(1, jid3, "Volkswagen Golf")(db)[0] == "La Volkswagen Golf è online su mini-sito e Subito."
    # un altro salone non lo vede; un lavoro già finito nell'esito dello strumento non si segue
    assert SEG.lettore_preparazione(2, jid, "Golf")(db)[0] == "La preparazione della Golf non c'è più: chiedimela di nuovo."
    prima = len(chat["chiamate"])
    out = SEG.dopo(db, 1, {"ok": True, "auto": "Volkswagen Golf", "preparazione_id": jid3, "in_corso": False, "stato": "fatta",
                           "frase": "Volkswagen Golf: online"}, "prepara")
    assert out["frase"] == "Volkswagen Golf: online" and len(chat["chiamate"]) == prima


def test_preparazione_troppo_lunga(pg):
    db = pg["db"]
    db.execute("DELETE FROM studio_preparazioni")
    aid = _auto(db)
    ora = Orologio()
    jid = _preparazione(db, aid, "in_corso", {"migliora": False, "pubblica": True})
    leggi = SEG.lettore_preparazione(1, jid, "Volkswagen Golf", orologio=ora)
    assert leggi(db) == "portali · preparo l'annuncio"
    ora.t += SEG.TETTO_MIN * 60 + 1
    assert leggi(db)[0] == "La preparazione della Volkswagen Golf ci sta mettendo troppo: chiedimi «a che punto è?» e te lo dico."


def test_prepara_e_pubblica_aggancia_il_seguito(pg, chat, monkeypatch):
    """Il gestore di prepara_e_pubblica: in produzione il lavoro va in sottofondo (qui avvia_preparazione è finta)."""
    db = pg["db"]
    db.execute("DELETE FROM studio_preparazioni")
    aid = _auto(db)
    jid = _preparazione(db, aid, "in_corso", {"migliora": False, "pubblica": True})
    monkeypatch.setattr(SK, "avvia_preparazione", lambda conn, user, a, m, p, portali=None, tutti=None: {
        "preparazione_id": jid, "in_corso": True, "frase": "Parto: la pubblico e ti avviso quando è online"})
    out = SK.prepara_e_pubblica(db, U1, {"id": aid, "migliora": False, "portali": ["subito"], "tutti": False})
    assert out["ok"] and out["segue_in_chat"] is True and out["frase"].endswith(SEG.FRASE_UTENTE)
    assert chat["chiamate"][0][0] == "preparo la Volkswagen Golf"
    chat["torna"] = RuntimeError("chat rotta")                       # il seguito rotto non ferma lo strumento
    out = SK.prepara_e_pubblica(db, U1, {"id": aid, "migliora": False, "portali": ["subito"], "tutti": False})
    assert out["ok"] and out["frase"] == "Parto: la pubblico e ti avviso quando è online"


def test_nella_chat_grande_il_seguito_parte_dopo_la_risposta(pg):
    """Con segui_in_chat vero: nella Chat grande il messaggio con la rotellina si accoda (parte dopo la risposta)."""
    db = pg["db"]
    aid = _auto(db)
    _spenta_da(db, 1)
    att = {"did": 1, "da": "", "chat_id": 9, "nuovi": [], "dopo": []}
    tok = CH.ATTUALE.set(att)
    try:
        out = SP.GESTORI["pubblica_auto"](db, U1, {"id": aid, "portali": ["subito"]})
    finally:
        CH.ATTUALE.reset(tok)
    assert len(att["dopo"]) == 1 and out["segue_in_chat"] is True and out["frase"].endswith(SEG.FRASE_UTENTE)
    assert _canali(db, aid) == {"subito": "richiesto"}
