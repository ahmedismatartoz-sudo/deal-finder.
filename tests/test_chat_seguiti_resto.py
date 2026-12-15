"""15/12, il resto dei seguiti in chat (titolare: «se sta lavorando ci deve essere la rotellina e quando finisce mi deve
avvisare da solo»):

1. le pubblicazioni sui portali che non passavano dal seguito: «mettila online» (studio_tutto.metti_online) e
   aggiungi_auto con pubblica/migliora (studio_stock): UN seguito per pubblicazione, mai un errore per lo strumento;
2. i link firmati dei video negli `extra` dei messaggi vecchi (valgono FIRMA_ORE ore) si rifirmano quando la chat li
   rilegge: solo indirizzi interi con la firma nostra, mai il testo libero;
3. l'elenco delle conversazioni dice quali hanno un lavoro con la rotellina non finito (`in_corso`), con una lettura sola.

Postgres vero (lo stesso di test_studio_comodo_portali): se non c'è quei test non fanno nulla."""
from __future__ import annotations

import json
import time

import pytest

from dealfinder.web import studio_chat as CH
from dealfinder.web import studio_portali as SP
from dealfinder.web import studio_segui_portali as SEG
from dealfinder.web import studio_stock as SK
from dealfinder.web import studio_tutto as T
from dealfinder.web import studio_video as SV

from tests.test_studio_comodo_portali import U1, _auto, _canali, _spenta_da, pg  # noqa: F401 (fixture)

TEL = {"id": 1, "role": "commerciante", "sid": "sessione-telefono"}
ALTRO = {"id": 2, "role": "commerciante", "sid": "sessione-altro-salone"}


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


# ================================================================== 1. portali: i due percorsi rimasti scoperti
def test_mettila_online_aggancia_il_seguito_una_volta(pg, chat):
    """studio_tutto.pubblica (la funzione unica di «mettila online») chiama studio_portali.pubblica senza passare dal
    gestore di pubblica_auto: il seguito parte da lì, una volta sola."""
    db = pg["db"]
    aid = _auto(db)
    _spenta_da(db, 1)
    out = T.pubblica(db, 1, aid, ["autoscout24", "subito"])
    assert out["ok"] and set(out["in_coda"]) == {"AutoScout24", "Subito"} and out["vai"]["url"] == f"/gestionale#auto={aid}"
    (titolo, leggi, ogni_s), = chat["chiamate"]                      # uno solo per la pubblicazione
    assert titolo == "pubblico la Volkswagen Golf su AutoScout24 e Subito" and ogni_s == SEG.OGNI_S
    assert out["segue_in_chat"] is True and out["frase"].endswith(SEG.FRASE_UTENTE) and "NON dire" in out["nota"]
    assert leggi(db) == "portali · AutoScout24 in coda, Subito in coda"
    assert _canali(db, aid) == {"autoscout24": "richiesto", "subito": "richiesto"}       # la coda è quella di sempre


def test_mettila_online_il_seguito_rotto_non_ferma_lo_strumento(pg, chat):
    db = pg["db"]
    aid = _auto(db)
    _spenta_da(db, 1)
    chat["torna"] = RuntimeError("chat rotta")
    out = T.pubblica(db, 1, aid, ["subito"])
    assert out["ok"] and out["in_coda"] == ["Subito"] and "segue_in_chat" not in out and "nota" not in out
    assert out["frase"] == "Su Subito lo preparo adesso nel tuo Chrome: compilo e premo io Pubblica (hai già detto sì)."
    assert _canali(db, aid) == {"subito": "richiesto"}


def test_mettila_online_fuori_dalla_chat_grande_come_prima(pg):
    db = pg["db"]
    aid = _auto(db)
    _spenta_da(db, 1)
    assert CH.in_sfondo_attivo() is None
    prima = SP.pubblica(db, 1, {"id": _auto(db, targa="CD456EF"), "portali": ["subito"]})["frase"]
    out = T.pubblica(db, 1, aid, ["subito"])
    assert out["frase"] == prima and "nota" not in out and "segue_in_chat" not in out


def test_pubblica_auto_resta_con_un_seguito_solo(pg, chat):
    """Il gestore di pubblica_auto era già agganciato (_seguito): niente secondo messaggio per la stessa pubblicazione."""
    db = pg["db"]
    aid = _auto(db)
    _spenta_da(db, 1)
    out = SP.GESTORI["pubblica_auto"](db, U1, {"id": aid, "portali": ["subito"]})
    assert len(chat["chiamate"]) == 1 and out["frase"].count(SEG.FRASE_UTENTE) == 1


def _preparazione(db, aid, stato, passi):
    return db.execute("INSERT INTO studio_preparazioni (dealer_id, auto_id, stato, passi, esito) VALUES (1,%s,%s,%s::jsonb,'{}'::jsonb) "
                      "RETURNING id", (aid, stato, json.dumps(passi))).fetchone()["id"]


DATI = {"marca": "Fiat", "modello": "Panda", "anno": 2021, "km": 20000, "prezzo": 10900, "carburante": "benzina"}


def test_aggiungi_auto_con_pubblica_aggancia_il_seguito(pg, chat, monkeypatch):
    """In produzione il lavoro va in sottofondo (qui avvia_preparazione è finta, come per prepara_e_pubblica)."""
    db = pg["db"]
    db.execute("DELETE FROM studio_preparazioni")
    visti = []

    def finta(conn, user, aid, migliora, pubblica, portali=None, tutti=None):
        visti.append((aid, migliora, pubblica))
        return {"preparazione_id": _preparazione(conn, aid, "in_corso", {"migliora": migliora, "pubblica": pubblica}),
                "in_corso": True, "frase": "Parto: la pubblico e ti avviso quando è online"}
    monkeypatch.setattr(SK, "avvia_preparazione", finta)
    out = SK.aggiungi_auto(db, U1, {"dati": dict(DATI), "stato": "in_vendita", "pubblica": True})
    assert out["ok"] and visti == [(out["auto_id"], False, True)]
    (titolo, leggi, _ogni), = chat["chiamate"]
    assert titolo == "preparo la Fiat Panda"                          # il nome dell'auto arriva da aggiungi_auto
    p = out["preparazione"]
    assert p["segue_in_chat"] is True and p["frase"].endswith(SEG.FRASE_UTENTE) and "NON dire" in p["nota"]
    assert SEG.FRASE_UTENTE in SK.esito_aggiungi(out)                 # il titolare lo legge nella frase dello strumento
    assert leggi(db) == "portali · preparo l'annuncio"
    db.execute("UPDATE studio_preparazioni SET stato='fatta', esito=%s::jsonb WHERE id=%s",
               (json.dumps({"online": ["Subito"]}), p["preparazione_id"]))
    assert leggi(db)[0] == "La Fiat Panda è online su Subito."
    # il seguito rotto non ferma lo strumento, e senza pubblica/migliora non parte niente
    chat["torna"] = RuntimeError("chat rotta")
    out = SK.aggiungi_auto(db, U1, {"dati": {**DATI, "modello": "Tipo"}, "pubblica": True})
    assert out["ok"] and out["preparazione"]["frase"] == "Parto: la pubblico e ti avviso quando è online"
    chat["torna"], n = 77, len(chat["chiamate"])
    out = SK.aggiungi_auto(db, U1, {"dati": {**DATI, "modello": "500"}})
    assert out["ok"] and "preparazione" not in out and len(chat["chiamate"]) == n


def test_dopo_con_il_nome_dato(chat):
    out = SEG.dopo(None, 1, {"preparazione_id": 5, "in_corso": True, "frase": "Parto: la pubblico"}, "prepara", nome="Fiat Panda 2021")
    assert chat["chiamate"][0][0] == "preparo la Fiat Panda" and out["segue_in_chat"] is True
    out = SEG.dopo(None, 1, {"preparazione_id": 5, "in_corso": False, "stato": "fatta", "frase": "Fatto."}, "prepara", nome="Fiat Panda")
    assert len(chat["chiamate"]) == 1 and out["frase"] == "Fatto."   # già finita: detta nell'esito, niente rotellina


# ================================================================== 2. i link dei video si rifirmano alla lettura
IERI = time.time() - 30 * 3600


def _riga(extra, testo="Il video «Golf» è pronto."):
    return {"id": 9, "ruolo": "assistant", "testo": testo, "creato": None, "file_ids": [], "extra": extra}


def _valido(url: str) -> bool:
    m = CH._VIDEO_FIRMATO.fullmatch(url)
    return bool(m) and SV.firma_valida(int(m.group(1)), m.group(2), m.group(3))


def test_link_dei_video_vecchi_tornano_validi():
    guarda, scarica, foto = SV.url_file(7, adesso=IERI), SV.url_file(7, True, adesso=IERI), SV.url_file(8, adesso=IERI)
    assert not _valido(guarda) and not _valido(scarica) and scarica.endswith("&scarica=1")
    extra = {"finito": True, "link": [{"tipo": "foto", "url": foto, "testo": "Anteprima"},
                                      {"tipo": "scarica", "url": guarda, "testo": "▶ Guarda il video"},
                                      {"tipo": "scarica", "url": scarica, "testo": "⬇ Scarica"},
                                      {"tipo": "apri", "url": "https://www.subito.it/a.htm", "testo": "Annuncio su Subito"}],
             "schermo": {"tipo": "social", "video": guarda, "anteprima": foto, "didascalia": "Golf"}}
    m = CH._messaggio(_riga(json.dumps(extra)), {})
    foto2, guarda2, scarica2, annuncio = [l["url"] for l in m["link"]]
    assert _valido(foto2) and _valido(guarda2) and _valido(scarica2)
    assert foto2 == SV.url_file(8) and guarda2 == SV.url_file(7) and scarica2 == SV.url_file(7, True)   # stesso file, «scarica» com'era
    assert annuncio == "https://www.subito.it/a.htm" and [l["testo"] for l in m["link"]][0] == "Anteprima"
    assert m["schermo"] == {"tipo": "social", "video": SV.url_file(7), "anteprima": SV.url_file(8), "didascalia": "Golf"}
    assert m["finito"] is True and extra["link"][1]["url"] == guarda                     # la riga salvata non si tocca
    # un link ancora buono resta buono
    assert CH._messaggio(_riga({"link": [{"url": SV.url_file(7)}]}), {})["link"][0]["url"] == SV.url_file(7)


def test_non_si_rifirma_il_testo_libero_ne_un_indirizzo_inventato():
    vecchio = SV.url_file(7, adesso=IERI)
    falso = "/api/studio/video/file/999?e=1765000000&f=" + "0" * 32          # un id qualsiasi con una firma non nostra
    frase = f"guardalo qui: {vecchio}"
    extra = {"link": [{"tipo": "scarica", "url": falso, "testo": frase}, {"tipo": "scarica", "url": vecchio + "&altro=1"},
                      {"tipo": "scarica", "url": "https://altro.example" + vecchio}],
             "in_corso": frase, "passi": [frase], "auto": {"id": 7}}
    m = CH._messaggio(_riga(extra, testo=frase), {})
    assert m["testo"] == frase and m["in_corso"] == frase and m["passi"] == [frase] and m["auto"] == {"id": 7}
    assert [l["url"] for l in m["link"]] == [falso, vecchio + "&altro=1", "https://altro.example" + vecchio]
    assert m["link"][0]["testo"] == frase
    assert CH._rifirma(None) is None and CH._rifirma(5) == 5 and CH._rifirma("") == ""


def test_rifirmare_non_legge_il_database(monkeypatch):
    """Solo stringhe: _messaggio non ha nemmeno la connessione; se la firma non si può fare il link resta com'è."""
    vecchio = SV.url_file(7, adesso=IERI)
    monkeypatch.setattr(SV, "firma", lambda fid, scade: (_ for _ in ()).throw(RuntimeError("SECRET_KEY mancante")))
    assert CH._messaggio(_riga({"link": [{"url": vecchio}]}), {})["link"][0]["url"] == vecchio


# ================================================================== 3. l'elenco dice chi sta lavorando
class Conta:
    """La connessione vera, contando le letture."""

    def __init__(self, db):
        self.db, self.sql = db, []

    def execute(self, q, p=None):
        self.sql.append(q)
        return self.db.execute(q, p)

    def __getattr__(self, nome):
        return getattr(self.db, nome)


def _conversazione(db, user, titolo, *messaggi, did=None):
    did = did or user["id"]
    cid = db.execute("INSERT INTO studio_chat (dealer_id, da, titolo) VALUES (%s,%s,%s) RETURNING id",
                     (did, CH._da(user), titolo)).fetchone()["id"]
    for testo, extra, minuti in messaggi:
        db.execute("INSERT INTO studio_chat_messaggi (chat_id, dealer_id, ruolo, testo, extra, creato) VALUES (%s,%s,'assistant',%s,"
                   "%s::jsonb, now() - make_interval(mins => %s))", (cid, did, testo, json.dumps(extra) if extra is not None else None, minuti))
    return cid


def test_elenco_dice_quali_conversazioni_stanno_lavorando(pg):
    db = pg["db"]
    db.execute("DELETE FROM studio_chat")
    lavora = _conversazione(db, TEL, "Video della Golf", ("Fatto: lo monto.", None, 3),
                            ("Sto lavorando: monto il video.", {"in_corso": "video · montaggio 40%"}, 2))
    finita = _conversazione(db, TEL, "Portali della Panda", ("La Panda è online su Subito.", {"finito": True}, 2),
                            ("Chiuso da un altro giro.", {"in_corso": "portali", "finito": True}, 1))
    ferma = _conversazione(db, TEL, "Lavoro interrotto", ("Sto lavorando: foto.", {"in_corso": "foto"}, CH.IN_SFONDO_MAX_MIN + 5))
    vuota = _conversazione(db, TEL, "Solo chiacchiere", ("Ciao!", None, 1))
    altro = _conversazione(db, ALTRO, "Dell'altro salone", ("Sto lavorando: video.", {"in_corso": "video"}, 1))
    conta = Conta(db)
    out = CH.elenco(conta, TEL)
    assert {c["id"]: c["in_corso"] for c in out["chat"]} == {lavora: True, finita: False, ferma: False, vuota: False}
    assert len(conta.sql) == 2 and "dealer_id=%s" in conta.sql[1]     # l'elenco + UNA lettura per tutte le rotelline
    assert [(c["id"], c["in_corso"]) for c in CH.elenco(db, ALTRO)["chat"]] == [(altro, True)]
    assert [(c["id"], c["in_corso"]) for c in CH.elenco(db, TEL, "golf")["chat"]] == [(lavora, True)]
    # quando il lavoro finisce (segui_passo) la conversazione non risulta più al lavoro
    mid = db.execute("SELECT id FROM studio_chat_messaggi WHERE chat_id=%s ORDER BY id DESC LIMIT 1", (lavora,)).fetchone()["id"]
    assert CH.segui_passo(db, 1, lavora, mid, lambda conn: ("Il video «Golf» è pronto.", {})) is True
    assert {c["id"]: c["in_corso"] for c in CH.elenco(db, TEL)["chat"]}[lavora] is False
    db.execute("DELETE FROM studio_chat")


def test_elenco_esce_anche_se_le_rotelline_non_si_leggono():
    class Rotta:
        def __init__(self):
            self.n = 0

        def execute(self, q, p=None):
            self.n += 1
            if self.n > 1:
                raise RuntimeError("connessione caduta")
            return self

        def fetchall(self):
            return [{"id": 4, "titolo": "Golf", "aggiornato": None, "creato": None, "ultimo": "ciao", "n": 1}]

        def rollback(self):
            pass
    out = CH.elenco(Rotta(), TEL)
    assert out["chat"] == [{"id": 4, "titolo": "Golf", "aggiornato": None, "ultimo": "ciao", "messaggi": 1, "in_corso": False}]
    assert CH._chat_al_lavoro(None, 1, []) == set()                  # elenco vuoto: nessuna lettura
