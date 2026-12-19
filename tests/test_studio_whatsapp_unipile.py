"""14/12: il WhatsApp del salone collegato col QR tramite Unipile (studio_whatsapp_unipile).

Postgres vero dei test (tests/pg_vero) con psycopg 3 come in produzione (Connect usa transazioni vere); Unipile finto
(niente rete). Si prova: il link con il QR e le due conferme, l'invio a un numero con tutti i freni (orario, solo 3xx,
soppressi, una volta in 24 ore, tetto del giorno, pausa minima), i messaggi in arrivo nella Inbox Connect (niente echi,
niente gruppi, «non mi interessa» = soppresso), le serie dal server (non il primo giorno), le risposte dopo il sì, il
tasto Contatta che usa il server, e che il numero non finisce mai nei log.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timedelta, timezone

import pytest

from dealfinder.web import studio_auto as SAU
from dealfinder.web import studio_connect as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_posta as P
from dealfinder.web import studio_unipile as U
from dealfinder.web import studio_whatsapp_unipile as WU
from dealfinder.web import studio_whatsapp_web as WW

ACC = "acc_wa_salone"
CELL = "3451234567"
_PG: dict = {}


class HttpFinto:
    def __init__(self):
        self.risposte, self.chiamate = [], []

    def su(self, metodo, inizio, stato=200, corpo=None):
        self.risposte.insert(0, (metodo, inizio, stato, json.dumps(corpo if corpo is not None else {}).encode()))
        return self

    def __call__(self, metodo, url, headers=None, dati=None, timeout=20):
        self.chiamate.append((metodo, url, dict(headers or {}), dati))
        for m, inizio, st, b in self.risposte:
            if m == metodo and url.startswith(inizio):
                return st, b, {}
        return 404, b"{}", {}

    def di(self, metodo, pezzo):
        return [c for c in self.chiamate if c[0] == metodo and pezzo in c[1]]


def _dsn():
    if "dsn" not in _PG:
        psycopg = pytest.importorskip("psycopg")
        from tests import pg_vero
        db = pg_vero.nuovo_db("wa_unipile_prova")
        if db is None:
            _PG["dsn"] = None
        else:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, "
                       "permessi TEXT[] DEFAULT '{studio,auto}', lat REAL, lon REAL)")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            db.execute("CREATE TABLE disiscritti (email_hash TEXT PRIMARY KEY, motivo TEXT, at TIMESTAMPTZ NOT NULL DEFAULT now())")
            db.execute("CREATE TABLE sms_stop (telefono TEXT PRIMARY KEY, at TIMESTAMPTZ NOT NULL DEFAULT now(), motivo TEXT)")
            pg_vero.migra_studio(db)
            _PG["dsn"] = f"host={db.d} port=54329 user=postgres dbname={db.db}"
            del psycopg
    return _PG["dsn"]


def _connetti():
    import psycopg
    from psycopg.rows import dict_row
    return psycopg.connect(_dsn(), autocommit=True, row_factory=dict_row)


ORE10 = datetime(2026, 12, 14, 10, 0, tzinfo=D.ROMA)


@pytest.fixture
def h(monkeypatch):
    monkeypatch.setenv("POSTA_CHIAVE", "chiave-di-cifratura-dei-test-1234567890")
    monkeypatch.setenv("PUBLIC_URL", "http://testserver")
    monkeypatch.setenv("SECRET_KEY", "chiave-segreta-dei-test-wa-0123456789")
    monkeypatch.setenv("UNIPILE_API_KEY", "abcd1234.app_01provafinta")       # forma v2
    monkeypatch.delenv("UNIPILE_DSN", raising=False)
    monkeypatch.setenv("STUDIO_WA_WEB_PAUSA", "0-0")
    x = HttpFinto()
    x.su("GET", "https://api.unipile.com/v2/webhooks/endpoints/", 200, {"data": [
        {"id": "we_1", "url": "http://testserver/api/studio/posta/unipile/webhook", "trigger_events": U.EVENTI_V2,
         "secret": "segreto-webhook"}]})
    x.su("POST", "https://api.unipile.com/v2/auth/link", 201, {"object": "HostedAuthLink", "link": "https://account.unipile.com/qr"})
    x.su("GET", f"https://api.unipile.com/v2/accounts/{ACC}", 200,
         {"id": ACC, "connection_params": {"im": {"phone_number": "+39 333 000 1111"}}})
    x.su("POST", f"https://api.unipile.com/v2/{ACC}/chats/send", 201, {"object": "ChatStarted", "chat_id": "c1"})
    x.su("DELETE", "https://api.unipile.com/v2/accounts/", 200, {})
    monkeypatch.setattr(U, "HTTP", x)
    monkeypatch.setattr(U, "_salva_segreto_v2", lambda seg: True)
    monkeypatch.setattr(WW, "_ora", lambda: ORE10)
    monkeypatch.setattr(WU, "DORMI", lambda s: None)
    monkeypatch.setattr(WU, "_notifica", lambda *a: None)
    U._WH["pronto"] = 0.0
    WU._ULTIMO.clear()
    WU._SERIE.clear()
    WW._OGGI.clear()
    return x


@pytest.fixture
def conn(h):
    if not _dsn():
        pytest.skip("Postgres dei test non disponibile")
    with _connetti() as c:
        for t in ("studio_connect_uscite", "studio_connect_visite", "studio_connect_eventi", "studio_connect_chat",
                  "studio_connect_account", "studio_posta_unipile_link", "studio_wa_invii", "studio_wa_serie", "disiscritti"):
            c.execute(f"DELETE FROM {t}")
        yield c


def _collega(conn, h, did=1):
    out = U.link(conn, did, {"canale": "whatsapp"})
    corpo = json.loads(h.di("POST", "/v2/auth/link")[-1][3])
    ev = {"type": "account.add", "account_id": ACC, "account_provider": "WHATSAPP", "payload": {"state": corpo["state"]}}
    U.evento_v2(conn, ev)
    assert U.conferma_browser(conn, did, out["nonce"]) == "ok"
    return out, corpo


def _vecchio(conn, giorni=2):
    conn.execute("UPDATE studio_posta_unipile_link SET attivato_il = now() - make_interval(days => %s)", (giorni,))


# ------------------------------------------------------------------ collegamento
def test_link_con_qr_e_due_conferme(conn, h):
    out, corpo = _collega(conn, h)
    assert corpo["providers"] == ["whatsapp"] and corpo["config"] == {"whatsapp": {"allow_methods": ["qr"]}}
    assert out["url"].startswith("https://")
    a = WU.account(conn, 1)
    assert a and a["acc"] == ACC and a["nome"] == "WhatsApp +39 333 0001111"
    r = conn.execute("SELECT credenziali, permessi FROM studio_connect_account WHERE dealer_id=1").fetchone()
    assert ACC not in r["credenziali"] and set(r["permessi"]) == {"lettura", "risposta", "invio"}     # cifrate
    assert WU.attivo(conn, 1) and not WU.attivo(conn, 2)
    # lo stesso WhatsApp non si collega a un altro salone
    with pytest.raises(D.Errore):
        WU.attiva(conn, 2, ACC)
    # la casella email non viene toccata: niente collegamento 'unipile' in Posta
    assert not conn.execute("SELECT 1 FROM studio_posta_collegamenti WHERE tipo='unipile'").fetchone()


def test_link_rifiuta_un_altro_salone_e_scollega(conn, h):
    _collega(conn, h)
    out = WU.scollega(conn, 1)
    assert out["scollegato"] and not WU.account(conn, 1) and h.di("DELETE", f"/v2/accounts/{ACC}")
    _collega(conn, h)
    assert WU.disconnesso(conn, ACC) == 1 and not WU.attivo(conn, 1)


def test_scollegare_email_non_tocca_whatsapp(conn, h):
    _collega(conn, h)
    U.scollega(conn, 1, {})
    assert WU.attivo(conn, 1) and conn.execute("SELECT 1 FROM studio_posta_unipile_link WHERE canale='whatsapp'").fetchone()


# ------------------------------------------------------------------ invio a un numero
def test_invia_con_tutti_i_freni(conn, h, caplog, monkeypatch):
    _collega(conn, h)
    caplog.set_level(logging.INFO, logger="studio")
    out = WU.invia(conn, 1, CELL, "Buongiorno, la Golf è ancora disponibile?")
    assert out["mandato"] is True
    corpo = json.loads(h.di("POST", "/chats/send")[-1][3])
    assert corpo == {"users_ids": f"39{CELL}@s.whatsapp.net", "text": "Buongiorno, la Golf è ancora disponibile?"}
    assert conn.execute("SELECT count(*) AS n FROM studio_wa_invii WHERE dealer_id=1").fetchone()["n"] == 1
    assert CELL not in caplog.text and "345" not in caplog.text                 # il numero mai nei log
    # una volta sola in 24 ore
    with pytest.raises(D.Errore, match="già scritto"):
        WU.invia(conn, 1, CELL, "Ciao")
    # pausa minima tra due invii
    with pytest.raises(D.Errore, match="aspetto"):
        WU.invia(conn, 1, "3479998887", "Ciao")
    WU._ULTIMO.clear()
    # solo cellulari italiani 3xx
    for n in ("0212345678", "+44 7700 900123"):
        with pytest.raises(D.Errore, match="3xx"):
            WU.invia(conn, 1, n, "Ciao")
    # mai a chi ha detto «non mi interessa»
    WU.sopprimi(conn, "3471112223")
    with pytest.raises(D.Errore, match="non gli interessa"):
        WU.invia(conn, 1, "3471112223", "Ciao")
    # solo dalle 9 alle 20
    monkeypatch.setattr(WW, "_ora", lambda: ORE10.replace(hour=21))
    with pytest.raises(D.Errore, match="9 alle 20"):
        WU.invia(conn, 1, "3479998887", "Ciao")
    monkeypatch.setattr(WW, "_ora", lambda: ORE10)
    # tetto del giorno (contato insieme al WhatsApp Web: è lo stesso numero)
    monkeypatch.setenv("STUDIO_WA_WEB_MAX_GIORNO", "1")
    with pytest.raises(D.Errore, match="tetto"):
        WU.invia(conn, 1, "3479998887", "Ciao")
    # testi con dati sensibili no
    monkeypatch.delenv("STUDIO_WA_WEB_MAX_GIORNO")
    with pytest.raises(D.Errore):
        WU.invia(conn, 1, "3479998887", "IBAN IT60X0542811101000000123456")
    # senza WhatsApp collegato: frase chiara
    with pytest.raises(D.Errore, match="Collega WhatsApp"):
        WU.invia(conn, 2, "3479998887", "Ciao")


def test_invia_esiti_di_unipile(conn, h):
    _collega(conn, h)
    h.su("POST", f"https://api.unipile.com/v2/{ACC}/chats/send", 404, {"title": "not found"})
    with pytest.raises(D.Errore, match="non ha WhatsApp"):
        WU.invia(conn, 1, CELL, "Ciao")
    assert not conn.execute("SELECT 1 FROM studio_wa_invii").fetchone()        # rifiutato: non si conta
    h.su("POST", f"https://api.unipile.com/v2/{ACC}/chats/send", 503, {})
    out = WU.invia(conn, 1, CELL, "Ciao")
    assert out["incerto"] and conn.execute("SELECT 1 FROM studio_wa_invii").fetchone()   # incerto: contato, mai rimandato
    WU._ULTIMO.clear()
    with pytest.raises(D.Errore, match="già scritto"):
        WU.invia(conn, 1, CELL, "Ciao")


# ------------------------------------------------------------------ messaggi in arrivo
def _msg(mid="m1", testo="Salve, è ancora disponibile?", chi=f"39{CELL}@s.whatsapp.net", **extra):
    return {"type": "message.new", "account_id": ACC, "account_provider": "WHATSAPP",
            "payload": {"id": mid, "chat_id": chi, "sender_id": chi, "sender": {"id": chi, "display_name": "Mario"},
                        "text": testo, "is_sender": False, **extra}}


def test_messaggi_in_arrivo_nella_inbox(conn, h):
    _collega(conn, h)
    out, _d, _m = U.evento_v2(conn, _msg())
    assert out["ricevuto"] and not out["stop"]
    assert U.evento_v2(conn, _msg())[0].get("doppione")                          # Unipile riprova: uno solo
    assert U.evento_v2(conn, _msg("m2", is_sender=True))[0].get("titolare")       # 19/12: scritto a mano dal titolare
    assert U.evento_v2(conn, _msg("m3", chi="12036@g.us"))[0]["ignorato"] == "gruppo"
    assert U.evento_v2(conn, {**_msg("m4"), "account_id": "acc_sconosciuto"})[0]["ignorato"] == "account"
    assert U.evento_v2(conn, {**_msg("m5"), "account_provider": "LINKEDIN", "payload": {"provider": "linkedin"}})[0]["ignorato"] == "canale"
    ib = C.inbox(conn, 1, {})["conversazioni"]
    assert len(ib) == 1 and ib[0]["canale"] == "whatsapp" and "disponibile" in ib[0]["testo"]
    assert C.inbox(conn, 2, {})["conversazioni"] == []                            # l'altro salone non vede niente
    # foto senza testo
    assert U.evento_v2(conn, _msg("m6", testo="", attachments=[{"type": "img"}]))[0]["ricevuto"]


def test_non_mi_interessa_e_soppresso(conn, h):
    _collega(conn, h)
    out = U.evento_v2(conn, _msg("m9", "No grazie, non mi interessa"))[0]
    assert out["stop"] and WW.soppresso(conn, "39" + CELL)
    with pytest.raises(D.Errore, match="non gli interessa"):
        WU.invia(conn, 1, CELL, "Ciao")
    # «STOP» da solo sopprime; «basta che…» e «non interessa il colore» no
    for i, (t, atteso) in enumerate([("STOP", True), ("Basta che mi dica l'orario", False),
                                     ("Non interessa il colore, è disponibile?", False), ("Non sono interessato, grazie", True)]):
        n = f"34055500{i:02d}"
        U.evento_v2(conn, _msg(f"s{i}", t, chi=f"39{n}@s.whatsapp.net"))
        assert WW.soppresso(conn, "39" + n) is atteso, t
    # una frase lunga che contiene «stop» per caso non sopprime
    altro = "3401112233"
    U.evento_v2(conn, _msg("m10", "Domani passo, ma prima dello stop al semaforo chiamo " + "x" * 200, chi=f"39{altro}@s.whatsapp.net"))
    assert not WW.soppresso(conn, "39" + altro)


# ------------------------------------------------------------------ serie dal server
def _serie(conn, n=3):
    contatti = [{"nome": f"N{i}", "cell": f"39345000000{i}", "imp": WW.impronta(f"39345000000{i}"), "stato": "da_fare"}
                for i in range(n)]
    sid = conn.execute("INSERT INTO studio_wa_serie (dealer_id, testo, fonte, contatti, scartati, stato, confermata_il) "
                       "VALUES (1, 'Ciao {nome}, ho visto la tua auto', 'lista', %s, '{}', 'confermata', now()) RETURNING id",
                       (json.dumps(contatti),)).fetchone()["id"]
    return WW._serie(conn, 1, sid)


def _orologio(monkeypatch):
    """Il tempo della serie corre di 30 secondi a ogni lettura: pause e pausa minima passano senza aspettare davvero."""
    t = [10_000.0]

    def adesso():
        t[0] += 30.0
        return t[0]
    monkeypatch.setattr(WU, "_adesso_s", adesso)


def test_serie_dal_server_non_il_primo_giorno(conn, h, monkeypatch):
    _collega(conn, h)
    s = _serie(conn)
    out = WW.avvia(conn, 1, s)
    assert not out["ok"] and "meno di un giorno" in out["frase"] and not h.di("POST", "/chats/send")
    _vecchio(conn)
    monkeypatch.setattr(WU, "CONNETTI", _connetti)
    _orologio(monkeypatch)
    out = WW.avvia(conn, 1, s)
    assert out["ok"] and out["via"] == "unipile"
    WU._SERIE[1]["thread"].join(10)
    s2 = WW._serie(conn, 1, s["id"])
    assert s2["stato"] == "finita" and [c["stato"] for c in s2["contatti"]] == ["inviato"] * 3
    testi = [json.loads(c[3])["text"] for c in h.di("POST", "/chats/send")]
    assert testi == ["Ciao N0, ho visto la tua auto", "Ciao N1, ho visto la tua auto", "Ciao N2, ho visto la tua auto"]
    assert WW.serie_whatsapp(conn, {"id": 1}, {})["inviati"] == 3


def test_serie_si_ferma_al_tetto(conn, h, monkeypatch):
    _collega(conn, h)
    _vecchio(conn)
    monkeypatch.setenv("STUDIO_WA_WEB_MAX_GIORNO", "2")
    monkeypatch.setattr(WU, "CONNETTI", _connetti)
    _orologio(monkeypatch)
    s = _serie(conn, 4)
    WW.avvia(conn, 1, s)
    WU._SERIE[1]["thread"].join(10)
    s2 = WW._serie(conn, 1, s["id"])
    assert [c["stato"] for c in s2["contatti"]].count("inviato") == 2 and s2["stato"] == "in_pausa"
    assert WU._SERIE[1]["motivo"] == "tetto"


# ------------------------------------------------------------------ risposte dopo il sì (Connect: rispondi_cliente)
def test_risposta_solo_col_testo_confermato(conn, h):
    _collega(conn, h)
    U.evento_v2(conn, _msg())
    vista = C.messaggi(conn, {"id": 1}, {})
    assert vista["canali_collegati"] == ["WhatsApp"] and CELL not in json.dumps(vista)     # al modello mai il numero
    cid = vista["conversazioni"][0]["conversazione_id"]
    a, frase, mostra = C.prepara_risposta(conn, 1, {"conversazione_id": cid, "testo": "Sì, venga domani alle 10"})
    assert "su WhatsApp" in frase and "venga domani" in frase and mostra["canale"] == "WhatsApp"
    with pytest.raises(D.Errore):
        C.rispondi(conn, {"id": 1}, {**a, "testo": "testo cambiato"})
    out = C.rispondi(conn, {"id": 1}, a)
    assert out["ok"] and json.loads(h.di("POST", "/chats/send")[-1][3]) == {"users_ids": f"39{CELL}@s.whatsapp.net",
                                                                            "text": "Sì, venga domani alle 10"}
    assert conn.execute("SELECT stato FROM studio_connect_uscite WHERE id=%s", (a["uscita_id"],)).fetchone()["stato"] == "inviata"
    with pytest.raises(D.Errore):
        C.rispondi(conn, {"id": 1}, a)                                           # un sì = un messaggio
    # Unipile non conferma: incerta, mai rimandata
    h.su("POST", f"https://api.unipile.com/v2/{ACC}/chats/send", 500, {})
    a2, _f, _m = C.prepara_risposta(conn, 1, {"conversazione_id": cid, "testo": "Le mando le foto"})
    assert not C.rispondi(conn, {"id": 1}, a2)["ok"]
    assert conn.execute("SELECT stato FROM studio_connect_uscite WHERE id=%s", (a2["uscita_id"],)).fetchone()["stato"] == "incerta"
    C.operatore(conn, 1, {"id": cid, "manuale": True})
    with pytest.raises(D.Errore, match="stai seguendo tu"):
        C.prepara_risposta(conn, 1, {"conversazione_id": cid, "testo": "Ciao"})
    with pytest.raises(D.Errore):
        C.prepara_risposta(conn, 2, {"conversazione_id": cid, "testo": "Ciao"})   # di un altro salone


# ------------------------------------------------------------------ contatta il venditore (Jarvis e tasto)
def test_contatto_venditore_dal_server(conn, h, monkeypatch):
    _collega(conn, h)
    monkeypatch.setattr(SAU, "_contatto_del_sito", lambda user, lid: {"tel": CELL, "url": "https://www.subito.it/x.htm"})
    monkeypatch.setattr(SAU, "soppresso", lambda c, t: False)
    k = {"canale": "whatsapp", "destinatario": "venditore della Golf", "ha_tel": True}
    out = SAU._wa_server(conn, {"id": 1}, 77, k, "Buongiorno, la Golf è disponibile?")
    assert out["mandato"] and out["via"] == "unipile" and "numero del salone" in out["frase"]
    assert SAU._wa_server(conn, {"id": 2}, 77, k, "Ciao") is None                # non collegato: WhatsApp Web come prima
    assert SAU._wa_server(conn, {"id": 1}, 77, {**k, "canale": "subito"}, "Ciao") is None


def test_modulo_registrato():
    from dealfinder.web import studio_moduli as M
    assert {"whatsapp_unipile", "connect_meta"} <= set(M.MODULI)
    assert {"messaggi_clienti", "rispondi_cliente"} <= set(M.gestori())
    assert "rispondi_cliente" in M.prepara()
    nomi = {s[0]: s for s in M.strumenti()}
    assert nomi["rispondi_cliente"][4] is True and nomi["messaggi_clienti"][4] is False
    assert {r.path for r in WU.ROTTE} == {"/api/studio/whatsapp/collega", "/api/studio/whatsapp/stato", "/api/studio/whatsapp/scollega"}
    assert "message.new" in U.EVENTI_V2



# ------------------------------------------------------------------ 19/12: stesso WhatsApp per lavoro e per amici
def test_titolare_scrive_a_mano_e_l_assistente_si_ferma(conn, h):
    _collega(conn, h)
    out = U.evento_v2(conn, _msg())[0]
    cid = out["chat_id"]
    # eco di un nostro invio (stesso testo già nelle uscite): non conta
    conn.execute("INSERT INTO studio_connect_uscite (dealer_id, account_id, chat_id, versione, chiave, testo, stato) "
                 "SELECT dealer_id, account_id, id, 1, 'bot-1', 'Sì, è disponibile!', 'inviata' FROM studio_connect_chat WHERE id=%s",
                 (cid,))
    conn.commit()
    assert U.evento_v2(conn, _msg("e1", testo="Sì, è disponibile!", is_sender=True))[0]["ignorato"] == "nostro"
    assert not conn.execute("SELECT manuale FROM studio_connect_chat WHERE id=%s", (cid,)).fetchone()["manuale"]
    # il titolare scrive dal telefono: la chat diventa sua
    assert U.evento_v2(conn, _msg("e2", testo="Ciao Mario, ti chiamo io dopo", is_sender=True))[0]["titolare"]
    assert conn.execute("SELECT manuale FROM studio_connect_chat WHERE id=%s", (cid,)).fetchone()["manuale"]


def test_chat_vecchia_di_amici_non_la_tocca(conn, h, monkeypatch):
    _collega(conn, h)
    monkeypatch.setattr(WU, "chat_vecchia", lambda c, d, p: True)
    out = U.evento_v2(conn, _msg(chi=f"39{CELL[:-1]}9@s.whatsapp.net", testo="oh bro stasera?"))[0]
    assert conn.execute("SELECT manuale FROM studio_connect_chat WHERE id=%s", (out["chat_id"],)).fetchone()["manuale"]


def test_contatto_dal_server_entra_nella_conversazione(conn, h, monkeypatch):
    _collega(conn, h)
    _vecchio(conn)
    WU.invia(conn, 1, f"39{CELL}", "Ciao! Ho visto la tua auto su Subito, è ancora disponibile?")
    ch = conn.execute("SELECT c.id, u.chiave FROM studio_connect_chat c JOIN studio_connect_uscite u ON u.chat_id=c.id "
                      "WHERE c.dealer_id=1").fetchall()
    assert len(ch) == 1 and ch[0]["chiave"].startswith("contatto-")
    monkeypatch.setattr(WU, "chat_vecchia", lambda c, d, p: (_ for _ in ()).throw(AssertionError("non va controllata")))
    out = U.evento_v2(conn, _msg("r1", testo="sì è ancora disponibile"))[0]       # la chat c'era: niente controllo
    assert out["chat_id"] == ch[0]["id"]
