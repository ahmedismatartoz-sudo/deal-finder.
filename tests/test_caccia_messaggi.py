"""23/12, caccia ai difetti dei messaggi: doppi invii, «mandato» quando non è partito, destinatario che non si vede,
risposte perse o legate a chi non c'entra, avvisi già risolti. Postgres vero dei test, Zernio/Unipile/modello finti."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from dealfinder.web import studio_bot as BOT
from dealfinder.web import studio_bot_email as BE
from dealfinder.web import studio_cervello_conferme as CC
from dealfinder.web import studio_connect as C
from dealfinder.web import studio_connect_meta as CM
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_inbox as IB
from dealfinder.web import studio_notifiche as N
from dealfinder.web import studio_whatsapp_unipile as WU
from dealfinder.web import studio_zernio as ZE
from tests.test_studio_whatsapp_unipile import _connetti, _dsn
from tests.test_studio_zernio_bot import _collega, _msg, conn, h  # noqa: F401

U1 = {"id": 1}


@pytest.fixture(autouse=True)
def pulito(request):
    """Il database dei test è di tutti i file: niente caselle collegate lasciate lì."""
    yield
    if "conn" in request.fixturenames and _dsn():
        with _connetti() as c:
            for t in ("studio_posta_invii", "studio_posta", "studio_posta_collegamenti"):
                c.execute(f"DELETE FROM {t}")


@pytest.fixture
def chat(conn, h, monkeypatch):  # noqa: F811
    """Instagram collegato (Zernio) e un messaggio di Ahmed: -> (conn, h, id della conversazione)."""
    monkeypatch.setattr(CM, "_notifica", lambda *a: None)
    _collega(conn, h)
    return conn, h, _arriva(conn, "Ahmed", "conv_a", "a1")


def _arriva(conn, nome, conv, mid, testo="Ciao, la Golf è pronta?"):  # noqa: F811
    e = _msg(testo, mid=mid, conv=conv)
    e["message"]["sender"]["name"] = e["conversation"]["participantName"] = nome
    assert ZE.elabora(conn, e).get("ricevuto")
    return conn.execute("SELECT id FROM studio_connect_chat WHERE contatto=%s", (conv,)).fetchone()["id"]


def _mandati(h):  # noqa: F811
    return h.di("POST", "/inbox/conversations/")


def _prepara(conn, cid, testo, **k):  # noqa: F811
    return C.prepara_risposta(conn, 1, {"conversazione_id": cid, "testo": testo, **k})


# ------------------------------------------------------------------ doppi invii
def test_due_si_per_lo_stesso_messaggio_un_invio_solo(chat):
    """Ahmed: due proposte uguali preparate prima del primo sì (pagina e voce), due sì."""
    db, h, cid = chat
    a, b = _prepara(db, cid, "Ciao Ahmed, la Golf è pronta")[0], _prepara(db, cid, "Ciao Ahmed, la Golf è pronta!")[0]
    assert C.rispondi(db, U1, a)["ok"]
    out = C.rispondi(db, U1, b)
    assert out["ok"] and "già partito" in out["frase"] and len(_mandati(h)) == 1


def test_invia_toccato_due_volte_nell_inbox(chat):
    db, h, cid = chat
    assert IB.rispondi(db, 1, {"id": cid, "testo": "Arrivo tra poco"})["ok"]
    out = IB.rispondi(db, 1, {"id": cid, "testo": "Arrivo tra poco"})
    assert out["ok"] and "già partito" in out["frase"] and len(_mandati(h)) == 1


def test_il_titolare_scrive_piu_volte_dall_inbox(chat):
    """Dopo la prima risposta la conversazione è sua: la seconda diceva «Conversazione in pausa» e non partiva."""
    db, h, cid = chat
    assert IB.rispondi(db, 1, {"id": cid, "testo": "Sì, è pronta"})["ok"]
    assert IB.rispondi(db, 1, {"id": cid, "testo": "Passa entro le 18"})["ok"] and len(_mandati(h)) == 2
    with pytest.raises(D.Errore):                       # Jarvis e l'assistente restano fermi su quella chat
        C.bozza(db, 1, cid, "bot-1", "ciao")


def test_rimandalo_parte_davvero(chat):
    """Zernio con la stessa Idempotency-Key ridà la risposta di prima e non manda: ogni sì ha la sua chiave."""
    db, h, cid = chat
    C.rispondi(db, U1, _prepara(db, cid, "La Golf è pronta, passa")[0])
    assert C.rispondi(db, U1, _prepara(db, cid, "La Golf è pronta, passa", di_nuovo=True)[0])["ok"]
    k = [c[2]["Idempotency-Key"] for c in _mandati(h)]
    assert len(k) == 2 and k[0] != k[1]


def test_ritentare_un_invio_senza_conferma_non_lo_raddoppia(chat):
    db, h, cid = chat
    h.su("POST", "/inbox/conversations/", 0, {})
    out = C.rispondi(db, U1, _prepara(db, cid, "La Golf è pronta, passa")[0])
    assert not out["ok"] and "non ha confermato" in out["frase"]
    with pytest.raises(D.Errore, match="non ha confermato"):
        _prepara(db, cid, "La Golf è pronta, passa")
    assert "risposta_da_verificare" in C.messaggi(db, U1, {})["conversazioni"][0]
    h.su("POST", "/inbox/conversations/", 200, {"data": {"messageId": "x"}})
    C.rispondi(db, U1, _prepara(db, cid, "La Golf è pronta, passa", di_nuovo=True)[0])
    k = [c[2]["Idempotency-Key"] for c in _mandati(h)]
    assert k[0] == k[1]                                  # se era arrivato, Zernio non lo consegna due volte


def test_secondo_tocco_dopo_un_invio_senza_conferma(chat):
    db, h, cid = chat
    h.su("POST", "/inbox/conversations/", 0, {})
    assert not IB.rispondi(db, 1, {"id": cid, "testo": "Arrivo"})["ok"]
    out = IB.rispondi(db, 1, {"id": cid, "testo": "Arrivo"})
    assert not out["ok"] and "non ha confermato" in out["frase"] and len(_mandati(h)) == 1


def test_una_correzione_non_e_un_doppione(chat):
    db, _h, cid = chat
    C.rispondi(db, U1, _prepara(db, cid, "Ciao Ahmed, la Golf è pronta, passa domani alle 15")[0])
    for t in ("Ciao Ahmed, la Golf è pronta, passa domani alle 16", "Ciao Ahmed, la Golf non è pronta, passa domani alle 15",
              "Ciao Ahmed, la Golf è pronta, passa lunedì alle 15"):
        assert _prepara(db, cid, t)
    with pytest.raises(D.Errore, match="GIÀ MANDATO"):
        _prepara(db, cid, "Ciao Ahmed! La Golf è pronta, passa pure domani alle 15")


def test_salvato_in_corso_prima_di_mandare(chat, monkeypatch):
    """In produzione le connessioni non sono autocommit: durante l'invio il messaggio dev'essere già scritto (eco del
    nostro invio, riavvio a metà)."""
    import psycopg
    from psycopg.rows import dict_row
    db, _h, cid = chat
    visto = {}

    def finto(c, did, ch, testo):
        visto["stato"] = db.execute("SELECT stato FROM studio_connect_uscite WHERE chat_id=%s", (cid,)).fetchone()
        return True, "m1", "ok"
    monkeypatch.setattr(C, "_adattatore", lambda canale: finto)
    with psycopg.connect(_dsn(), row_factory=dict_row) as c:
        C.rispondi(c, U1, _prepara(c, cid, "Ciao")[0])
    assert visto["stato"] == {"stato": "in_corso"}


def test_serie_whatsapp_incerta_non_si_rimanda(monkeypatch):
    from types import SimpleNamespace

    from dealfinder.web import studio_browser as B
    from dealfinder.web import studio_whatsapp_web as WW
    segnati = []
    monkeypatch.setattr(WW, "CONNETTI", lambda: None)
    monkeypatch.setattr(WW, "_segna_invio", lambda *a: segnati.append(a[3]))
    monkeypatch.setattr(B, "_nota", lambda *a: None)
    c = SimpleNamespace(dealer_id=1, serie={"id": 1, "cur": 0, "inviati": 0, "contatti": [{"imp": "x", "stato": "da_fare"}]})
    WW._esito_contatto(c, "da_controllare", "non so se è partito")
    assert segnati == ["x"] and c.serie["inviati"] == 0
    conta = WW._conta(c.serie["contatti"] + [{"stato": "inviato"}, {"stato": "saltato"}])
    assert (conta["inviati"], conta["saltati"], conta["da_controllare"]) == (1, 1, 1) and "guarda la chat" in WW._frase_dubbi(conta)


# ------------------------------------------------------------------ «mandato» solo se è partito
def test_rifiutato_non_e_mandato(chat):
    db, h, cid = chat
    h.su("POST", "/inbox/conversations/", 400, {"error": "outside the 24h messaging window"})
    out = C.rispondi(db, U1, _prepara(db, cid, "La Golf è pronta")[0])
    assert not out["ok"] and "24 ore" in out["frase"]
    r = C.messaggi(db, U1, {})["conversazioni"][0]
    assert not r.get("gia_risposto") and "nostra_ultima_risposta" not in r
    assert IB.elenco(db, 1, {})["conversazioni"][0]["da_rispondere"]
    assert [m["stato"] for m in IB.apri(db, 1, {"id": cid})["messaggi"] if m["chi"] == "tu"] == ["non partito"]
    assert _prepara(db, cid, "La Golf è pronta")         # non «già mandato»


def test_risposta_dell_assistente_rifiutata_arriva_al_titolare(chat, monkeypatch):
    db, h, _cid = chat
    monkeypatch.setattr(BOT, "CHIEDI", lambda s, u: {"azione": "rispondi", "testo": "Sì, è disponibile."})
    BOT.imposta(db, 1, True, True)
    h.su("POST", "/inbox/conversations/", 409, {"error": "disconnected"})
    cid = _arriva(db, "Marta", "conv_m", "mm1")
    r = BOT.t_richieste(db, U1, {})["richieste"]
    assert len(r) == 1 and r[0]["tipo"] == "da_mandare" and "disponibile" in r[0]["risposta_pronta"] and "Marta" in r[0]["cliente"]
    assert IB.elenco(db, 1, {"q": "Marta"})["conversazioni"][0]["da_rispondere"] and cid


# ------------------------------------------------------------------ alla persona giusta
def test_nome_salvato_e_visto_nella_conferma(chat):
    db, _h, cid = chat
    assert [x["conversazione_id"] for x in C.messaggi(db, U1, {"chi": "ahmed"})["conversazioni"]] == [cid]
    assert "a Ahmed con questo messaggio" in _prepara(db, cid, "Ok")[1]
    due = _arriva(db, "Ahmed", "conv_b", "b1", "Quanto costa la Panda?")
    assert "Quanto costa la Panda" in _prepara(db, due, "Ok")[1] and "la Golf è pronta" in _prepara(db, cid, "Ok")[1]


def test_due_clienti_nello_stesso_piano(chat):
    db, _h, cid = chat
    due = _arriva(db, "Luca", "conv_l", "l1")
    piano = []
    CC.metti_nel_piano(db, 1, "rispondi_cliente", {"conversazione_id": cid, "testo": "Sì"}, piano)
    CC.metti_nel_piano(db, 1, "rispondi_cliente", {"conversazione_id": due, "testo": "Domani"}, piano)
    assert [p["argomenti"]["conversazione_id"] for p in piano] == [cid, due]
    CC.metti_nel_piano(db, 1, "rispondi_cliente", {"conversazione_id": due, "testo": "Dopodomani"}, piano)
    assert len(piano) == 2 and piano[1]["argomenti"]["testo"] == "Dopodomani"


def test_ci_penso_io_con_lo_stesso_nome(chat):
    db, _h, cid = chat
    _arriva(db, "Ahmed", "conv_b", "b1")
    _arriva(db, "Ahmed Rossi", "conv_c", "c1")
    assert BOT.t_chat_cliente(db, U1, {"cliente": "Ahmed"})["ok"]
    m = {r["contatto"]: r["manuale"] for r in db.execute("SELECT contatto, manuale FROM studio_connect_chat").fetchall()}
    assert m == {"conv_a": True, "conv_b": True, "conv_c": False} and cid


# ------------------------------------------------------------------ l'assistente
def test_messaggio_arrivato_mentre_la_risposta_parte(chat, monkeypatch):
    db, _h, cid = chat
    BOT.imposta(db, 1, True, True)
    e1 = db.execute("SELECT id FROM studio_connect_eventi WHERE chat_id=%s", (cid,)).fetchone()["id"]
    acc = db.execute("SELECT account_id FROM studio_connect_chat WHERE id=%s", (cid,)).fetchone()["account_id"]
    C.ricevi(db, 1, acc, "conv_a", "a2", "E fate anche la permuta?")
    db.execute("INSERT INTO studio_connect_uscite (dealer_id, account_id, chat_id, versione, chiave, testo, stato) VALUES "
               "(1,%s,%s,1,%s,'Sì, è pronta','inviata')", (acc, cid, f"bot-{e1}"))
    monkeypatch.setattr(BOT, "CHIEDI", lambda s, u: {"azione": "rispondi", "testo": "Certo, portala quando vuoi."})
    assert BOT.rispondi(db, 1, cid, "Ahmed").get("mandato") is True
    assert BOT.rispondi(db, 1, cid, "Ahmed")["fatto"] == "gia_risposto"


def _ricontatto(db, cid, ultimo):
    acc = db.execute("SELECT account_id FROM studio_connect_chat WHERE id=%s", (cid,)).fetchone()["account_id"]
    db.execute("DELETE FROM studio_connect_uscite WHERE chat_id=%s", (cid,))
    ev = db.execute("UPDATE studio_connect_eventi SET testo=%s, creato=now() - interval '22 hours' WHERE chat_id=%s RETURNING id",
                    (ultimo, cid)).fetchone()["id"]
    db.execute("INSERT INTO studio_connect_uscite (dealer_id, account_id, chat_id, versione, chiave, testo, stato, aggiornato) VALUES "
               "(1,%s,%s,1,%s,'Va bene, a presto','inviata', now() - interval '21 hours')", (acc, cid, f"bot-{ev}"))
    return BOT.controllo_ricontatto(db, 1, datetime(2026, 12, 23, 11, 0, tzinfo=D.ROMA))


def test_niente_sei_ancora_interessato_a_chi_ha_detto_no_o_ha_la_visita(chat):
    db, _h, cid = chat
    BOT.imposta(db, 1, True, True, True)
    assert _ricontatto(db, cid, "No grazie, ho già comprato altrove") == 0
    assert _ricontatto(db, cid, "Quanti km ha la Golf?") == 1
    ag = db.execute("INSERT INTO studio_agenda (dealer_id, tipo, titolo, inizio, durata_min) VALUES (1,'vendita','Visita', "
                    "'2026-12-24 10:00+01', 45) RETURNING id").fetchone()["id"]
    acc = db.execute("SELECT account_id FROM studio_connect_chat WHERE id=%s", (cid,)).fetchone()["account_id"]
    db.execute("INSERT INTO studio_connect_visite (dealer_id, account_id, chat_id, chiave, agenda_id) VALUES (1,%s,%s,'v',%s)", (acc, cid, ag))
    assert _ricontatto(db, cid, "Domani alle 10 va bene") == 0


def _wa(db):
    return C.collega(db, 1, "whatsapp", "acc_wa", "WhatsApp", ["lettura", "risposta", "invio"], {"unipile": "acc_wa"})


def _eco(testo, mid, chi="393331112222"):
    return {"account_id": "acc_wa", "payload": {"id": mid, "chat_id": chi + "@s.whatsapp.net", "text": testo, "is_sender": True}}


def test_titolare_scrive_per_primo_dal_telefono(conn, h, monkeypatch):  # noqa: F811
    """Scrive lui a un numero nuovo: quando quello risponde l'assistente non si mette in mezzo."""
    monkeypatch.setattr(WU, "_notifica", lambda *a: None)
    _wa(conn)
    BOT.imposta(conn, 1, True, True)
    monkeypatch.setattr(BOT, "CHIEDI", lambda s, u: pytest.fail("l'assistente non deve rispondere"))
    assert WU.messaggio_nuovo(conn, _eco("Ciao Gino, mi porti la gomma?", "t1")).get("titolare")
    assert IB.elenco(conn, 1, {})["conversazioni"] == []
    e = _eco("Sì arrivo", "t2")
    e["payload"].update(is_sender=False, sender_id="393331112222@s.whatsapp.net", sender={"display_name": "Gino"})
    cid = WU.messaggio_nuovo(conn, e)["chat_id"]
    assert conn.execute("SELECT manuale FROM studio_connect_chat WHERE id=%s", (cid,)).fetchone()["manuale"]


def test_risposta_dal_telefono_chiude_la_domanda(conn, h, monkeypatch):  # noqa: F811
    monkeypatch.setattr(WU, "_notifica", lambda *a: None)
    aid = _wa(conn)
    cid = C.ricevi(conn, 1, aid, "393331112222", "w1", "Mi fate 500 euro di sconto?")["chat_id"]
    BOT._nuova_richiesta(conn, 1, cid, "domanda", "Vuole lo sconto", None, None)
    BOT._nuova_richiesta(conn, 1, cid, "preventivo", "Vuole il preventivo", "testo", None)
    for i, t in enumerate(("Ti chiamo io", "A dopo"), 1):          # anche il secondo, con la chat già sua
        WU.messaggio_nuovo(conn, _eco(t, f"e{i}"))
        WU.messaggio_nuovo(conn, _eco(t, f"e{i}"))
    assert [r["tipo"] for r in BOT.t_richieste(conn, U1, {})["richieste"]] == ["preventivo"]
    assert not IB.elenco(conn, 1, {})["conversazioni"][0]["da_rispondere"]
    assert [m["testo"] for m in IB.apri(conn, 1, {"id": cid})["messaggi"] if m["chi"] == "tu"] == ["Ti chiamo io", "A dopo"]


def test_risposta_dall_inbox_chiude_la_domanda(chat):
    db, _h, cid = chat
    BOT._nuova_richiesta(db, 1, cid, "domanda", "Vuole lo sconto", None, None)
    assert IB.rispondi(db, 1, {"id": cid, "testo": "Sul prezzo ti chiamo io"})["ok"]
    assert BOT.t_richieste(db, U1, {})["richieste"] == []


# ------------------------------------------------------------------ posta
def test_email_risposta_chiude_tutte_le_email_della_conversazione(conn, h, monkeypatch):  # noqa: F811
    from dealfinder.web import studio_unipile as U
    conn.execute("DELETE FROM studio_posta")
    conn.execute("DELETE FROM studio_posta_collegamenti")
    conn.execute("INSERT INTO studio_posta_collegamenti (dealer_id, tipo, chiave, stato) VALUES (1,'unipile','acc_mail','attivo')")
    ids = [conn.execute("INSERT INTO studio_posta (dealer_id, canale, id_esterno, mittente, oggetto, testo, ricevuto, chi, importante, "
                        "stato, categoria, dati) VALUES (1,'email',%s,'rossi@libero.it','Golf','Ciao', now() - make_interval(hours => %s), "
                        "'cliente', true, 'nuovo', 'cliente_auto', '{\"connect_chat\": 77}') RETURNING id", (f"e{i}", 5 - i)).fetchone()["id"]
           for i in range(2)]
    for i in ids:
        D.avviso(conn, 1, "posta", f"posta:{i}", "Nuovo messaggio", quando_=datetime.now(timezone.utc) - timedelta(hours=5))
    monkeypatch.setattr(U, "_api", lambda *a, **k: (201, {"id": "x"}))
    assert BE.consegna(conn, 1, {"id": 77}, "Sì, è disponibile")[0]
    assert {r["stato"] for r in conn.execute("SELECT stato FROM studio_posta").fetchall()} == {"gestito"}
    assert not conn.execute("SELECT 1 FROM studio_avvisi WHERE tipo='posta' AND letto_il IS NULL").fetchone()


def _posta_da_mandare(conn, monkeypatch, st):  # noqa: F811
    from dealfinder.web import studio_unipile as U
    for t in ("studio_posta_invii", "studio_posta", "studio_posta_collegamenti"):
        conn.execute(f"DELETE FROM {t}")
    conn.execute("INSERT INTO studio_posta_collegamenti (dealer_id, tipo, chiave, stato) VALUES (1,'unipile','acc_mail','attivo')")
    pid = conn.execute("INSERT INTO studio_posta (dealer_id, canale, id_esterno, mittente, oggetto, testo, ricevuto, chi, importante, stato, "
                       "categoria, dati) VALUES (1,'email','e','rossi@libero.it','Golf','Ciao',now(),'cliente',true,'nuovo','cliente_auto','{}') "
                       "RETURNING id").fetchone()["id"]
    monkeypatch.setattr(U, "_api", lambda *a, **k: (st[0], {"id": "x"}))
    return U, pid


def test_tempo_scaduto_non_e_non_ho_mandato(conn, h, monkeypatch):  # noqa: F811
    st = [504]
    U, pid = _posta_da_mandare(conn, monkeypatch, st)
    out = U.invia(conn, 1, pid, "Ciao")
    assert out["incerto"] and "non ho mandato niente" not in out["motivo"] and "posta inviata" in out["motivo"]


def test_invio_interrotto_da_un_riavvio_si_sblocca(conn, h, monkeypatch):  # noqa: F811
    st = [201]
    U, pid = _posta_da_mandare(conn, monkeypatch, st)
    conn.execute("INSERT INTO studio_posta_invii (dealer_id, posta_id, stato, testo, chiave, creato) VALUES (1,%s,'in_corso','Ciao','k',now())", (pid,))
    assert "una volta sola" in U.invia(conn, 1, pid, "Ciao")["motivo"]
    conn.execute("UPDATE studio_posta_invii SET creato=now() - interval '20 minutes'")
    assert U._invio(conn, 1, pid)["stato"] == "incerto" and U.invia(conn, 1, pid, "Ciao")["ok"]


# ------------------------------------------------------------------ avvisi
def test_auto_online_diventa_notifica(conn, h, monkeypatch):  # noqa: F811
    mandate = []
    monkeypatch.setattr(N, "manda", lambda c, did, msg, *a: mandate.append(msg) or {"inviate": 1})
    ora = datetime(2026, 12, 23, 11, 0, tzinfo=D.ROMA)
    D.avviso(conn, 1, "online", "online:1", "La Golf è online su AutoScout24", quando_=ora - timedelta(minutes=1))
    assert N.giro(conn, ora)["errori"] == 0 and [m["tipo"] for m in mandate] == ["online"]


def test_contatto_della_notte_avvisato_alle_8(monkeypatch):
    """Di notte i controlli non girano: alle 8 si guardano le richieste arrivate da ieri sera, non le ultime 2 ore."""
    righe = [{"id": i, "tipo": "visita", "nome": n, "auto_titolo": None, "creato": datetime.fromisoformat(t)} for i, (n, t) in enumerate(
        (("Pomeriggio", "2026-12-22T15:00+01:00"), ("Sera", "2026-12-22T22:30+01:00"), ("Notte", "2026-12-23T01:00+01:00")))]

    class Finta:
        def execute(self, q, p):
            self.r = [x for x in righe if p[1] < x["creato"] <= p[2]]
            return self

        def fetchall(self):
            return self.r
    detti = []
    monkeypatch.setattr(D, "avviso", lambda c, did, tipo, chiave, titolo, *a, **k: detti.append(titolo.split()[0]) or True)
    assert N.contatti_nuovi(Finta(), 1, datetime(2026, 12, 23, 8, 2, tzinfo=D.ROMA)) == 2 and detti == ["Sera", "Notte"]
    assert N.contatti_nuovi(Finta(), 1, datetime(2026, 12, 23, 11, 0, tzinfo=D.ROMA)) == 0


def test_dm_instagram_con_assistente_spento_suona_sul_telefono(conn, h, monkeypatch):  # noqa: F811
    suonate = []
    monkeypatch.setattr(CM, "_notifica", lambda did, canale: suonate.append(canale))
    _collega(conn, h)
    _arriva(conn, "Ahmed", "conv_a", "a1")
    assert suonate == ["instagram"]
    monkeypatch.setattr(BOT, "CHIEDI", lambda s, u: {"azione": "rispondi", "testo": "Sì, è pronta."})
    BOT.imposta(conn, 1, True, True)
    _arriva(conn, "Luca", "conv_b", "b1")
    assert suonate == ["instagram"]                      # risponde lui: niente notifica in più
