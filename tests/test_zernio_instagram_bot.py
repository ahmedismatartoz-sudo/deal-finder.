"""15/12: Instagram collegato tramite Zernio ma «il bot non risponde» a commenti e DM (salone in produzione).

Postgres vero dei test, Zernio e il modello finti (niente rete, nessun messaggio vero). Si prova:
  - il ritorno da Zernio quando il passo dopo (Facebook) non si può aprire (402 = piano): Instagram resta collegato
    (pubblicazione + messaggi) anche se chi chiama annulla la transazione, l'esito è «ok» e al titolare arriva un avviso
    chiaro per Facebook e per l'assistente spento;
  - le forme degli eventi di Zernio (account.id senza accountId, direzione assente o maiuscola, id della conversazione
    in «conversation», solo allegato, standby) e quelle che restano scartate (eco nostra, account di altri);
  - un account del profilo mai registrato si recupera dalla lista; uno scollegato dal salone non si riaccende;
  - ogni evento che non porta a una risposta lascia UNA riga WARNING («ZERNIO scartato:» / «BOT non risponde:») con il
    motivo, senza testi, nomi o id;
  - l'assistente: spento non risponde (e non si accende da solo), acceso si presenta come assistente virtuale; nei
    commenti mai prezzi in pubblico, offese solo al titolare, di notte niente;
  - il webhook registrato prima con meno eventi viene aggiornato; la firma resta obbligatoria.
"""
from __future__ import annotations

import json
import logging

import pytest

from dealfinder.web import studio_bot as BOT
from dealfinder.web import studio_connect as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_social as S
from dealfinder.web import studio_zernio as ZE
from tests.test_studio_whatsapp_unipile import _connetti, _dsn
from tests.test_studio_zernio_bot import (FB, IG, LUN, _account, _auto, _collega, _firma, _inviati, _msg, conn, h,  # noqa: F401
                                          pronto)

TESTO = "Buongiorno, la Golf grigia quanto viene?"
SEGRETI = (TESTO, "Mario", "Giulia", "conv_", "zm", IG, FB, "wrcauto", "prof_1", "plat_99", "cm_")


@pytest.fixture
def righe(caplog):
    """Le righe di log del modulo: [(livello, testo)]."""
    caplog.set_level(logging.INFO, logger="studio")
    return lambda pezzo="", livello=logging.WARNING: [r.getMessage() for r in caplog.records
                                                      if r.levelno >= livello and pezzo in r.getMessage()]


def _pulito(righe):
    for t in righe("", logging.INFO):
        assert not any(s in t for s in SEGRETI), t


def _commento(testo, cid="cm_1", account=None, **altro):
    return {"id": "ev_" + cid, "event": "comment.received", "timestamp": "2026-12-15T10:44:00Z",
            "comment": {"id": cid, "postId": "post_1", "platformPostId": "pp1", "platform": "instagram", "text": testo,
                        "author": {"id": "u9", "name": "Giulia", "username": "giulia"}, "isReply": False,
                        "createdAt": "2026-12-15T10:44:00Z", **altro},
            "post": {"id": "post_1", "platformPostId": "pp1", "permalink": "https://instagram.com/reel/x"},
            "account": account or {"id": IG, "accountId": IG, "platform": "instagram", "username": "wrcauto"}}


# ------------------------------------------------------------------ ritorno: Instagram resta, Facebook no (402)
def test_ritorno_instagram_resta_se_facebook_402(conn, h, righe):
    import psycopg
    from psycopg.rows import dict_row
    _url, n = ZE.link(conn, 1, "meta")
    h.su("GET", "/accounts", 200, _account("instagram"))
    h.su("GET", "/connect/facebook", 402, {"error": "Account limit reached"})
    with psycopg.connect(_dsn(), row_factory=dict_row) as c2:       # come in produzione: senza autocommit
        out = ZE.ritorno(c2, n, "meta", None, {"connected": "instagram", "accountId": IG, "profileId": "prof_1",
                                                "username": "wrcauto"})
        c2.rollback()                                               # la rotta annullava: Instagram non deve sparire
    assert out == ("ok", None, None)
    acc = S.account(conn, 1, "instagram")
    assert acc["stato"] == "attivo" and S._cifra().togli(acc["token"]) == {"zernio": IG}
    ca = conn.execute("SELECT canale, remoto, permessi, attivo FROM studio_connect_account WHERE dealer_id=1").fetchall()
    assert [(r["canale"], r["remoto"], r["attivo"]) for r in ca] == [("instagram", IG, True)]
    assert set(ca[0]["permessi"]) == {"lettura", "risposta"}
    assert not S.account(conn, 1, "facebook")
    av = conn.execute("SELECT titolo, testo, urgente FROM studio_avvisi WHERE dealer_id=1 AND tipo='social'").fetchall()
    assert len(av) == 1 and av[0]["titolo"] == "Instagram collegato, Facebook no" and av[0]["urgente"]
    assert "piano" in av[0]["testo"] and "Facebook non si è collegato" in av[0]["testo"]
    assert "assistente clienti è spento" in av[0]["testo"] and "scheda Assistente" in av[0]["testo"]
    assert not BOT.stato(conn, 1)["attivo"]                         # non lo accendiamo noi di nascosto
    assert righe("ZERNIO ritorno salone=1: collegati=instagram non_collegati=facebook (piano di Zernio)")
    # «Collega» di nuovo: frase chiara sul piano, non «riprova tra poco»
    with pytest.raises(D.Errore, match="piano attuale di Zernio"):
        S.link_collega(conn, 1, "meta")
    _pulito(righe)


def test_ritorno_dalla_rotta_dice_ok(conn, h, monkeypatch):
    from starlette.applications import Starlette
    from starlette.routing import Route
    from starlette.testclient import TestClient
    monkeypatch.setattr(S, "_app", lambda: type("A", (), {"connect": staticmethod(_connetti)}))
    _url, n = ZE.link(conn, 1, "meta")
    h.su("GET", "/accounts", 200, _account("instagram"))
    h.su("GET", "/connect/facebook", 402, {"error": "Account limit reached"})
    with TestClient(Starlette(routes=[Route("/api/studio/social/{fornitore}/ritorno", S.ritorno_rotta)])) as c:
        r = c.get("/api/studio/social/zernio/ritorno", follow_redirects=False,
                  params={"n": n, "f": "meta", "connected": "instagram", "accountId": IG, "profileId": "prof_1", "username": "wrcauto"})
        assert r.status_code == 303 and r.headers["location"] == "/studio#social-ok"
        r2 = c.get("/api/studio/social/zernio/ritorno", follow_redirects=False, params={"n": n, "f": "meta"})
        assert r2.headers["location"] == "/studio#social-errore"                 # nonce monouso: resta così
    assert S.account(conn, 1, "instagram")["stato"] == "attivo"


def test_ritorno_senza_lista_account(conn, h, righe):
    """La lista di Zernio non risponde: vale il ritorno, ma solo se il profilo è quello del salone."""
    _url, n = ZE.link(conn, 1, "tiktok")
    h.su("GET", "/accounts", 500, {})
    assert ZE.ritorno(conn, n, "tiktok", None, {"connected": "tiktok", "accountId": "acc_tt_1", "profileId": "altro_profilo",
                                                "username": "wrc"})[0] == "errore"
    assert not S.account(conn, 1, "tiktok")
    _url, n = ZE.link(conn, 1, "tiktok")
    assert ZE.ritorno(conn, n, "tiktok", None, {"connected": "tiktok", "accountId": "acc_tt_1", "profileId": "prof_1",
                                                "username": "wrc"})[0] == "ok"
    assert S.account(conn, 1, "tiktok")["nome"] == "@wrc" and righe("lista degli account non letta")


# ------------------------------------------------------------------ forma degli eventi
def test_messaggi_forme_di_zernio(conn, h, pronto, righe):
    def ev(mid, dentro=None, **cima):
        e = _msg(TESTO, mid, conv="conv_" + mid)
        for k, v in {**(dentro or {}), **cima}.items():
            if v is None:
                e[k[0]].pop(k[1], None) if isinstance(k, tuple) else e.pop(k, None)
            elif isinstance(k, tuple):
                e[k[0]][k[1]] = v
            else:
                e[k] = v
        return e
    # account.id senza accountId; accountId della piattaforma e id nostro; id solo in cima all'evento
    assert ZE.elabora(conn, ev("zm1", account={"id": IG, "platform": "instagram", "username": "wrcauto"}))["ricevuto"]
    assert ZE.elabora(conn, ev("zm2", account={"id": IG, "accountId": "plat_99", "platform": "instagram"}))["ricevuto"]
    assert ZE.elabora(conn, ev("zm3", account={"platform": "instagram"}, accountId=IG))["ricevuto"]
    # direzione assente (richiesta di messaggio) o scritta diversa; social solo nell'account
    assert ZE.elabora(conn, ev("zm4", {("message", "direction"): None}))["ricevuto"]
    assert ZE.elabora(conn, ev("zm5", {("message", "direction"): "INCOMING", ("message", "platform"): None}))["ricevuto"]
    # id della conversazione solo in «conversation»; solo allegato (un reel condiviso)
    assert ZE.elabora(conn, ev("zm6", {("message", "conversationId"): None}))["ricevuto"]
    assert ZE.elabora(conn, ev("zm7", {("message", "text"): "", ("message", "attachments"): [{"type": "video"}]}))["ricevuto"]
    assert conn.execute("SELECT count(*) AS n FROM studio_connect_eventi WHERE dealer_id=1").fetchone()["n"] == 7
    assert conn.execute("SELECT testo FROM studio_connect_eventi WHERE esterno='zm7'").fetchone()["testo"] == "[allegato]"
    assert len(righe("ZERNIO ricevuto: salone=1 canale=instagram evento=messaggio")) == 7
    assert not righe("ZERNIO scartato:")
    # quello che resta fuori, ognuno con la sua riga
    assert ZE.elabora(conn, ev("zm8", {("message", "direction"): "outgoing"}))["ignorato"] == "nostro_o_canale"
    assert ZE.elabora(conn, ev("zm9", {("message", "direction"): "boh"}))["ignorato"] == "nostro_o_canale"
    assert ZE.elabora(conn, ev("zm10", metadata={"standby": True}))["ignorato"] == "standby"
    assert ZE.elabora(conn, ev("zm11", {("message", "text"): "  "}))["ignorato"] == "vuoto"
    assert ZE.elabora(conn, ev("zm12", account={"id": "di_un_altro", "platform": "instagram"}))["ignorato"] == "account"
    assert ZE.elabora(conn, ev("zm13", account={"platform": "instagram"}))["ignorato"] == "account"
    assert ZE.elabora(conn, ev("zm14", {("message", "platform"): "telegram"}))["ignorato"] == "nostro_o_canale"
    assert ZE.elabora(conn, {"event": "post.published", "post": {"id": "p"}})["ignorato"] == "evento"
    scarti = righe("ZERNIO scartato:")
    assert len(scarti) == 8 and conn.execute("SELECT count(*) AS n FROM studio_connect_eventi").fetchone()["n"] == 7
    for pezzo in ("è un messaggio nostro (eco)", "direzione sconosciuta", "standby", "salone=1 canale=instagram evento=messaggio "
                  "motivo=testo vuoto", "account non collegato a nessun salone", "manca l'id dell'account",
                  "canale=telegram evento=messaggio motivo=canale senza messaggi privati", "evento=post.published motivo=evento senza azione"):
        assert any(pezzo in t for t in scarti), pezzo
    assert ZE.elabora(conn, ev("zm1"))["doppione"] and len(righe("ZERNIO scartato:")) == 8      # il doppione non fa rumore
    _pulito(righe)


def test_account_mai_registrato_si_recupera(conn, h, righe, monkeypatch):
    monkeypatch.setattr(D, "ora", lambda: LUN)
    ZE._RILETTI.clear()
    assert ZE.profilo(conn, 1) == "prof_1"                         # profilo del salone, nessun account registrato
    h.su("GET", "/accounts", 200, _account("instagram", "facebook"))
    assert ZE.elabora(conn, _msg(TESTO, "zm1"))["ricevuto"]         # l'evento porta account.profileId: si rilegge la lista
    reg = conn.execute("SELECT canale FROM studio_connect_account WHERE dealer_id=1 AND attivo").fetchall()
    assert [r["canale"] for r in reg] == ["instagram"]              # solo l'account dell'evento, non tutto il profilo
    assert S.account(conn, 1, "instagram")["stato"] == "attivo" and not S.account(conn, 1, "facebook")
    # scollegato dal salone: l'evento dopo NON lo riaccende (e dice perché)
    ZE._RILETTI.clear()
    aid = conn.execute("SELECT id FROM studio_connect_account WHERE dealer_id=1").fetchone()["id"]
    C.scollega(conn, 1, aid)
    n = len(h.di("GET", "/accounts"))
    assert ZE.elabora(conn, _msg(TESTO, "zm2"))["ignorato"] == "account"
    assert len(h.di("GET", "/accounts")) == n
    assert not conn.execute("SELECT 1 FROM studio_connect_account WHERE dealer_id=1 AND attivo").fetchone()
    assert righe("ZERNIO scartato: salone=1 canale=instagram evento=messaggio motivo=account da ricollegare da Social")
    # account di un profilo che non è di nessun salone
    e = _msg(TESTO, "zm3")
    e["account"] = {"id": "x1", "accountId": "x1", "profileId": "prof_altro", "platform": "instagram"}
    assert ZE.elabora(conn, e)["ignorato"] == "account" and righe("salone=? canale=instagram evento=messaggio motivo=account non collegato")
    _pulito(righe)


# ------------------------------------------------------------------ l'assistente: perché non risponde
def test_assistente_spento_acceso_e_righe(conn, h, pronto, righe, monkeypatch):
    monkeypatch.setattr(BOT, "CHIEDI", lambda s, u: {"azione": "rispondi", "testo": "La Golf 1.6 TDI del 2019 è a 14.900 €. Vuoi vederla?"})
    assert ZE.elabora(conn, _msg(TESTO, "zm1"))["ricevuto"]
    assert not _inviati(h) and not BOT.stato(conn, 1)["attivo"]                  # spento resta spento
    assert righe("BOT non risponde: salone=1 canale=instagram evento=messaggio motivo=assistente spento")
    assert conn.execute("SELECT 1 FROM studio_avvisi WHERE dealer_id=1 AND tipo='messaggio'").fetchone()
    BOT.imposta(conn, 1, True)                                                  # lo accende il titolare
    ZE.elabora(conn, _msg("Allora?", "zm2"))
    inv = _inviati(h)
    assert len(inv) == 1 and inv[0].startswith("Ciao! Sono l'assistente virtuale di ") and "14.900" in inv[0]   # AI Act
    assert righe("BOT risposto: salone=1 canale=instagram evento=messaggio tipo=risposta")
    # presa in carico dal titolare
    cid = conn.execute("SELECT id FROM studio_connect_chat WHERE dealer_id=1").fetchone()["id"]
    C.operatore(conn, 1, {"id": cid, "manuale": True})
    ZE.elabora(conn, _msg("Ci sei?", "zm3"))
    assert len(_inviati(h)) == 1 and righe("motivo=conversazione presa in carico dal titolare")
    C.operatore(conn, 1, {"id": cid, "manuale": False})
    # di notte: una sola frase, poi niente (e si dice perché)
    monkeypatch.setattr(D, "ora", lambda: LUN.replace(hour=23))
    ZE.elabora(conn, _msg("Siete aperti?", "zm4"))
    assert _inviati(h)[-1].endswith(BOT.NOTTE_FRASE) and righe("tipo=frase della notte")
    ZE.elabora(conn, _msg("Pronto?", "zm5"))
    assert len(_inviati(h)) == 2 and righe("motivo=fuori orario (22-8): la frase della notte è già stata mandata")
    # «ok grazie»: il modello dice che non serve rispondere
    monkeypatch.setattr(D, "ora", lambda: LUN)
    monkeypatch.setattr(BOT, "CHIEDI", lambda s, u: {"azione": "niente"})
    ZE.elabora(conn, _msg("ok grazie", "zm6"))
    assert len(_inviati(h)) == 2 and righe("motivo=per il modello il messaggio non chiede una risposta")
    # Zernio rifiuta l'invio: resta scritto
    monkeypatch.setattr(BOT, "CHIEDI", lambda s, u: {"azione": "rispondi", "testo": "Sì, passa quando vuoi!"})
    h.su("POST", "/inbox/conversations/", 500, {})
    ZE.elabora(conn, _msg("Posso passare?", "zm7"))
    assert righe("motivo=risposta pronta ma non partita") and righe("ZERNIO risposta non partita salone=1 canale=instagram (500)")
    _pulito(righe)


def test_commenti_righe_e_regole(conn, h, pronto, righe, monkeypatch):
    monkeypatch.setattr(ZE, "CLASSIFICA", None)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    h.su("POST", "/private-reply", 200, {"success": True})
    h.su("POST", "/inbox/comments/post_1", 200, {"success": True})
    privati = lambda: h.di("POST", "/private-reply")
    # assistente spento: niente risposta, una riga con il motivo
    assert ZE.elabora(conn, _commento("Prezzo?", "cm_0"))["tipo"] == "cliente" and not privati()
    assert righe("BOT non risponde: salone=1 canale=instagram evento=commento motivo=assistente spento")
    BOT.imposta(conn, 1, True)
    # acceso; l'evento porta solo account.id (senza accountId)
    out = ZE.elabora(conn, _commento("Quanto costa?", "cm_1", account={"id": IG, "platform": "instagram", "username": "wrcauto"}))
    assert out["privato"] and out["pubblico"]
    priv = json.loads(privati()[-1][3])
    assert priv["accountId"] == IG and "assistente virtuale" in priv["message"]              # AI Act: si dichiara
    pubblici = [json.loads(x[3]) for x in h.di("POST", "/inbox/comments/post_1") if x[1].endswith("/inbox/comments/post_1")]
    assert pubblici[-1] == {"accountId": IG, "message": ZE.PUBBLICA_FRASE, "commentId": "cm_1"}
    assert not any("€" in x["message"] or "14" in x["message"] for x in pubblici + [priv])   # mai prezzi nel commento
    assert righe("BOT risposto: salone=1 canale=instagram evento=commento privato=True pubblico=True")
    n = len(privati())
    # offese: solo al titolare; complimenti: niente; risposta a un altro commento: niente; di notte: niente
    assert ZE.elabora(conn, _commento("Siete dei truffatori", "cm_2"))["avvisato"] and len(privati()) == n
    assert conn.execute("SELECT urgente, letto_il FROM studio_avvisi WHERE chiave='commento:cm_2'").fetchone()["urgente"]
    assert righe("evento=commento motivo=lamentela o offesa: solo l'avviso al titolare")
    ZE.elabora(conn, _commento("Che bella 🔥", "cm_3"))
    assert righe("evento=commento motivo=commento senza richiesta")
    ZE.elabora(conn, _commento("Prezzo?", "cm_4", isReply=True))
    assert righe("evento=commento motivo=è una risposta a un altro commento")
    monkeypatch.setattr(D, "ora", lambda: LUN.replace(hour=23))
    ZE.elabora(conn, _commento("Prezzo?", "cm_5"))
    assert righe("evento=commento motivo=fuori orario (22-8)") and len(privati()) == n
    monkeypatch.setattr(D, "ora", lambda: LUN)
    # account di altri, commento nostro, senza testo
    assert ZE.elabora(conn, _commento("Prezzo?", "cm_6", account={"id": "x", "platform": "instagram"}))["ignorato"] == "account"
    e = _commento("Prezzo?", "cm_7")
    e["comment"]["author"]["isOwnAccount"] = True
    assert ZE.elabora(conn, e)["ignorato"] == "nostro"
    assert ZE.elabora(conn, _commento("", "cm_8"))["ignorato"] == "vuoto"
    assert len(righe("ZERNIO scartato:")) == 3 and len(privati()) == n
    # Zernio rifiuta tutte e due le risposte: resta scritto
    h.su("POST", "/private-reply", 403, {})
    h.su("POST", "/inbox/comments/post_1", 403, {})
    assert not ZE.elabora(conn, _commento("Info?", "cm_9"))["pubblico"]
    assert righe("BOT non risponde: salone=1 canale=instagram evento=commento motivo=Zernio non ha accettato")
    _pulito(righe)


# ------------------------------------------------------------------ webhook: eventi richiesti, aggiornamento, firma
def test_webhook_aggiornato_e_firmato(conn, h, righe, monkeypatch):
    from starlette.applications import Starlette
    from starlette.testclient import TestClient
    assert {"message.received", "comment.received", "account.connected", "account.disconnected"} <= set(ZE.EVENTI)
    # registrato prima con meno eventi (e spento da Zernio): si riscrive completo e attivo
    h.su("GET", "/webhooks/settings", 200, {"webhooks": [{"_id": "wh_1", "url": ZE.url_webhook(), "isActive": False,
                                                          "events": ["message.received", "post.published"]}]})
    h.su("PUT", "/webhooks/settings", 200, {"success": True})
    assert ZE.assicura_webhook(forza=True)["ok"]
    corpo = json.loads(h.di("PUT", "/webhooks/settings")[-1][3])
    assert corpo["webhookId"] == "wh_1" and corpo["_id"] == "wh_1" and corpo["isActive"] is True
    assert corpo["events"] == ZE.EVENTI and corpo["secret"] == ZE.segreto() and not h.di("POST", "/webhooks/settings")
    assert any("comment.received" in t and "attivo=False" in t for t in righe("ZERNIO webhook: registrazione di prima incompleta"))
    # la firma resta obbligatoria, anche per i commenti
    _collega(conn, h)
    monkeypatch.setattr("dealfinder.web.studio_posta._app", lambda: type("A", (), {"connect": staticmethod(_connetti)}))
    with TestClient(Starlette(routes=ZE.ROTTE)) as c:
        b = json.dumps(_commento("Prezzo?", "cm_1")).encode()
        assert c.post(ZE.PERCORSO_WEBHOOK, content=b).status_code == 401
        assert c.post(ZE.PERCORSO_WEBHOOK, content=b, headers={"x-zernio-signature": "a" * 64}).status_code == 401
        r = c.post(ZE.PERCORSO_WEBHOOK, content=b, headers={"x-zernio-signature": _firma(b)})
        assert r.status_code == 200 and r.json()["tipo"] == "cliente"
    assert not conn.execute("SELECT 1 FROM studio_avvisi WHERE chiave='commento:cm_1' AND letto_il IS NULL").fetchone()
    # dopo un riavvio la registrazione si riscrive anche alla prima consegna (un tentativo l'ora), senza «Collega»
    ZE._WH.update(pronto=0.0, provato=0.0)
    n = len(h.di("PUT", "/webhooks/settings"))
    with TestClient(Starlette(routes=ZE.ROTTE)) as c:
        b = json.dumps({"event": "webhook.test", "test": True}).encode()
        for _ in range(2):
            assert c.post(ZE.PERCORSO_WEBHOOK, content=b, headers={"x-zernio-signature": _firma(b)}).json()["prova"]
    assert len(h.di("PUT", "/webhooks/settings")) == n + 1
