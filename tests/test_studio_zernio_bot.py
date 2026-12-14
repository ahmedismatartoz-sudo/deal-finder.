"""14/12: Zernio (social con app già approvate) e l'assistente che risponde ai clienti (studio_bot).

Postgres vero dei test con psycopg 3 (come in produzione), Zernio e il modello finti (niente rete). Si prova: il
collegamento dei profili (profilo per salone, Meta = Instagram poi Facebook), il webhook firmato (messaggi in Connect,
echi scartati, doppioni), le risposte dalla stessa conversazione, la pubblicazione (TikTok pubblico, esito seguito),
e l'assistente: spento = solo avviso; acceso = si presenta come assistente virtuale, risponde con i soli dati veri,
passa al titolare sconti/permute/dati inventati, fissa la visita solo negli orari liberi, prepara il preventivo senza
mandarlo, di notte una sola frase, mai sulle conversazioni prese in carico; il titolare risponde da Jarvis.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime, timedelta

import pytest

from dealfinder.web import studio_bot as BOT
from dealfinder.web import studio_connect as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_social as S
from dealfinder.web import studio_zernio as ZE
from tests.test_studio_whatsapp_unipile import _connetti, _dsn

API = "https://zernio.com/api/v1"
IG, FB, TT = "acc_ig_1", "acc_fb_1", "acc_tt_1"


class HttpFinto:
    def __init__(self):
        self.risposte, self.chiamate = [], []

    def su(self, metodo, pezzo, stato=200, corpo=None):
        self.risposte.insert(0, (metodo, pezzo, stato, json.dumps(corpo if corpo is not None else {}).encode()))

    def __call__(self, metodo, url, headers=None, dati=None, timeout=30):
        self.chiamate.append((metodo, url, dict(headers or {}), dati))
        for m, pezzo, st, b in self.risposte:
            if m == metodo and pezzo in url:
                return st, b, {}
        return 404, b"{}", {}

    def di(self, metodo, pezzo):
        return [c for c in self.chiamate if c[0] == metodo and pezzo in c[1]]


def _account(*reti):
    ids = {"instagram": IG, "facebook": FB, "tiktok": TT}
    return {"accounts": [{"_id": ids[r], "platform": r, "profileId": "prof_1", "username": "wrcauto", "isActive": True}
                         for r in reti]}


@pytest.fixture
def h(monkeypatch):
    monkeypatch.setenv("POSTA_CHIAVE", "chiave-di-cifratura-dei-test-1234567890")
    monkeypatch.setenv("SECRET_KEY", "chiave-segreta-dei-test-zernio-0123456789")
    monkeypatch.setenv("PUBLIC_URL", "http://testserver")
    monkeypatch.setenv("ZERNIO_API_KEY", "sk_zernio_finta")
    for n in ("META_APP_ID", "META_APP_SECRET", "TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET"):
        monkeypatch.delenv(n, raising=False)
    x = HttpFinto()
    x.su("GET", "/webhooks/settings", 200, {"webhooks": []})
    x.su("POST", "/webhooks/settings", 200, {"success": True})
    x.su("POST", "/profiles", 201, {"profile": {"_id": "prof_1"}})
    x.su("GET", "/connect/", 200, {"authUrl": "https://zernio.com/connect/abc"})
    x.su("GET", "/accounts", 200, _account("instagram", "facebook"))
    x.su("POST", "/inbox/conversations/", 200, {"success": True, "data": {"messageId": "m_out_1"}})
    monkeypatch.setattr(ZE, "HTTP", x)
    monkeypatch.setattr(BOT, "SINCRONO", True)
    monkeypatch.setattr(BOT, "CONNETTI", _connetti)
    ZE._WH["pronto"] = 0.0
    return x


@pytest.fixture
def conn(h):
    if not _dsn():
        pytest.skip("Postgres dei test non disponibile")
    with _connetti() as c:
        for t in ("studio_bot_richieste", "studio_bot", "studio_zernio", "studio_connect_uscite", "studio_connect_visite",
                  "studio_connect_eventi", "studio_connect_chat", "studio_connect_account", "studio_social_account",
                  "studio_social_oauth", "studio_avvisi", "studio_agenda", "studio_promemoria", "studio_trattative",
                  "gestionale_auto"):
            c.execute(f"DELETE FROM {t}")
        c.execute("INSERT INTO studio_impostazioni (dealer_id) VALUES (1) ON CONFLICT (dealer_id) DO NOTHING")
        c.execute("UPDATE studio_impostazioni SET orari=%s WHERE dealer_id=1",
                  (json.dumps({"apre": "09:00", "chiude": "18:00", "giorni": [1, 2, 3, 4, 5, 6]}),))
        yield c


def _collega(conn, h, reti=("instagram", "facebook")):
    h.su("GET", "/accounts", 200, _account(*reti))
    url, n = ZE.link(conn, 1, "meta")
    return ZE.ritorno(conn, n, "meta")


def _firma(corpo: bytes) -> str:
    return hmac.new(ZE.segreto().encode(), corpo, hashlib.sha256).hexdigest()


def _msg(testo="Ciao, la Golf è ancora disponibile?", mid="zm1", conv="conv_1", direzione="incoming", rete="instagram"):
    return {"id": "ev_" + mid, "event": "message.received", "timestamp": "2026-12-14T10:00:00Z",
            "message": {"id": mid, "conversationId": conv, "platform": rete, "platformMessageId": "p" + mid,
                        "direction": direzione, "text": testo, "attachments": [], "sender": {"id": "u1", "name": "Mario"},
                        "sentAt": "2026-12-14T10:00:00Z", "isRead": False},
            "conversation": {"id": conv, "platformConversationId": "pc", "participantName": "Mario", "status": "active"},
            "account": {"id": IG if rete == "instagram" else FB, "accountId": IG if rete == "instagram" else FB,
                        "profileId": "prof_1", "platform": rete, "username": "wrcauto"}}


# ------------------------------------------------------------------ collegamento
def test_collega_tramite_zernio(conn, h):
    assert S.disponibile("meta") and S.disponibile("tiktok") and S.disponibile("google")
    url, n = S.link_collega(conn, 1, "meta")                  # senza app Meta nostra: pagina di Zernio
    assert url == "https://zernio.com/connect/abc"
    q = h.di("GET", "/connect/instagram")[-1][1]
    assert "profileId=prof_1" in q and "redirect_url=" in q and n in q and "f%3Dmeta" in q
    assert h.di("POST", "/profiles") and json.loads(h.di("POST", "/profiles")[-1][3])["externalId"] == "skovo-1"
    assert h.di("POST", "/webhooks/settings")                 # webhook registrato con il nostro segreto
    wh = json.loads(h.di("POST", "/webhooks/settings")[-1][3])
    assert wh["secret"] == ZE.segreto() and "message.received" in wh["events"] and wh["url"].endswith(ZE.PERCORSO_WEBHOOK)
    # al ritorno: solo Instagram collegato -> si apre subito Facebook
    h.su("GET", "/accounts", 200, _account("instagram"))
    v, prossimo, nuovo = ZE.ritorno(conn, n, "meta")
    assert v == "continua" and prossimo and nuovo and nuovo != n and h.di("GET", "/connect/facebook")
    assert ZE.ritorno(conn, n, "meta")[0] == "errore"           # nonce usato una volta sola
    h.su("GET", "/accounts", 200, _account("instagram", "facebook"))
    assert ZE.ritorno(conn, nuovo, "meta")[0] == "ok"
    accs = {r["rete"]: r for r in conn.execute("SELECT * FROM studio_social_account WHERE dealer_id=1").fetchall()}
    assert set(accs) == {"instagram", "facebook"} and accs["instagram"]["nome"] == "@wrcauto"
    assert S._cifra().togli(accs["instagram"]["token"]) == {"zernio": IG}
    conn_acc = conn.execute("SELECT canale, remoto, permessi FROM studio_connect_account WHERE dealer_id=1 ORDER BY canale").fetchall()
    assert [(r["canale"], r["remoto"]) for r in conn_acc] == [("facebook", FB), ("instagram", IG)]
    assert ZE.profilo(conn, 1) == "prof_1" and len(h.di("POST", "/profiles")) == 1       # un profilo per salone
    # annullato dalla piattaforma
    _u, n2 = ZE.link(conn, 1, "tiktok")
    assert ZE.ritorno(conn, n2, "tiktok", errore="access_denied")[0] == "annullato"


def test_scollega_toglie_anche_su_zernio(conn, h):
    _collega(conn, h)
    h.su("DELETE", "/accounts/", 200, {})
    S.scollega(conn, 1, {"fornitore": "meta"})
    assert h.di("DELETE", f"/accounts/{IG}") and h.di("DELETE", f"/accounts/{FB}")
    assert not conn.execute("SELECT 1 FROM studio_connect_account WHERE dealer_id=1 AND attivo").fetchone()


# ------------------------------------------------------------------ webhook e messaggi
def test_webhook_firmato_e_messaggi(conn, h, monkeypatch):
    from starlette.applications import Starlette
    from starlette.testclient import TestClient
    _collega(conn, h)
    monkeypatch.setattr("dealfinder.web.studio_posta._app", lambda: type("A", (), {"connect": staticmethod(_connetti)}))
    with TestClient(Starlette(routes=ZE.ROTTE)) as c:
        corpo = json.dumps(_msg()).encode()
        assert c.post(ZE.PERCORSO_WEBHOOK, content=corpo, headers={"x-zernio-signature": "0" * 64}).status_code == 401
        assert c.post(ZE.PERCORSO_WEBHOOK, content=corpo).status_code == 401
        r = c.post(ZE.PERCORSO_WEBHOOK, content=corpo, headers={"x-zernio-signature": _firma(corpo)})
        assert r.status_code == 200 and r.json()["ricevuto"]
        assert c.post(ZE.PERCORSO_WEBHOOK, content=corpo, headers={"x-zernio-signature": _firma(corpo)}).json()["doppione"]
    assert ZE.elabora(conn, _msg(mid="zm2", direzione="outgoing"))["ignorato"] == "nostro_o_canale"
    assert ZE.elabora(conn, {**_msg(mid="zm3"), "account": {"accountId": "altro", "platform": "instagram"}})["ignorato"] == "account"
    assert ZE.elabora(conn, {"event": "webhook.test", "test": True})["prova"]
    ib = C.messaggi(conn, {"id": 1}, {})
    assert [x["canale"] for x in ib["conversazioni"]] == ["Instagram"] and "conv_1" not in json.dumps(ib)
    # risposta dalla stessa conversazione (col sì del titolare)
    cid = ib["conversazioni"][0]["conversazione_id"]
    a, frase, _m = C.prepara_risposta(conn, 1, {"conversazione_id": cid, "testo": "Sì, è disponibile!"})
    assert C.rispondi(conn, {"id": 1}, a)["ok"]
    metodo, url, testa, dati = h.di("POST", "/inbox/conversations/conv_1/messages")[-1]
    assert json.loads(dati) == {"accountId": IG, "message": "Sì, è disponibile!"} and testa.get("Idempotency-Key")
    # account scollegato dalla piattaforma
    ZE.elabora(conn, {"event": "account.disconnected", "account": {"accountId": IG, "profileId": "prof_1", "platform": "instagram",
                                                                    "username": "x", "disconnectionType": "x", "reason": "x"}})
    assert S.account(conn, 1, "instagram")["stato"] == "errore"


# ------------------------------------------------------------------ pubblicazione
def test_pubblica_tramite_zernio(conn, h):
    _collega(conn, h, ("instagram", "facebook", "tiktok"))
    acc = S.account(conn, 1, "tiktok")
    h.su("POST", "/posts", 201, {"post": {"_id": "post_9", "platforms": []}})
    h.su("GET", "/posts/post_9", 200, {"post": {"_id": "post_9", "platforms": [{"platform": "tiktok", "status": "processing"}]}})
    p = {"id": 55, "didascalia": "Golf 2019 #autousate", "dealer_id": 1}
    res = ZE.pubblica(conn, acc, "tiktok", p, {"url": "https://scovo.test/f/1.mp4"})
    assert res["in_lavorazione"] and res["zernio_post"] == "post_9"
    metodo, url, testa, dati = h.di("POST", "/posts")[-1]
    corpo = json.loads(dati)
    assert testa["Idempotency-Key"] == "skovo-post-55-tiktok" and corpo["publishNow"] is True
    assert corpo["mediaItems"] == [{"type": "video", "url": "https://scovo.test/f/1.mp4"}]
    pt = corpo["platforms"][0]
    assert pt["accountId"] == TT and pt["platformSpecificData"]["privacyLevel"] == "PUBLIC_TO_EVERYONE"
    assert pt["platformSpecificData"]["contentPreviewConfirmed"] and pt["platformSpecificData"]["expressConsentGiven"]
    h.su("GET", "/posts/post_9", 200, {"post": {"platforms": [{"platform": "tiktok", "status": "published",
                                                               "platformPostUrl": "https://tiktok.com/@w/video/1"}]}})
    assert ZE.esito("post_9", "tiktok")["url"] == "https://tiktok.com/@w/video/1"
    h.su("GET", "/posts/post_9", 200, {"post": {"platforms": [{"platform": "tiktok", "status": "failed", "errorMessage": "video troppo corto"}]}})
    with pytest.raises(D.Errore, match="troppo corto"):
        ZE.esito("post_9", "tiktok")
    assert ZE._dati_rete("instagram", p) == {"shareToFeed": True} and ZE._dati_rete("facebook", p)["contentType"] == "reel"
    assert ZE._dati_rete("youtube", p)["visibility"] == "public" and ZE._dati_rete("youtube", p)["title"].endswith("#Shorts")


# ------------------------------------------------------------------ l'assistente
LUN = datetime(2026, 12, 14, 10, 0, tzinfo=D.ROMA)


def _auto(conn):
    return conn.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, versione, anno, km, prezzo, stato, potenza_kw) "
                        "VALUES (1, 'Volkswagen', 'Golf', '1.6 TDI', 2019, 85000, 14900, 'in_vendita', 85) RETURNING id").fetchone()["id"]


def _arriva(conn, h, testo, mid, monkeypatch, risposta):
    viste = []
    monkeypatch.setattr(BOT, "CHIEDI", lambda system, utente: (viste.append(json.loads(utente.split("\n", 1)[1])), risposta)[1])
    ZE.elabora(conn, _msg(testo, mid))
    return viste


def _inviati(h):
    return [json.loads(c[3])["message"] for c in h.di("POST", "/inbox/conversations/")]


@pytest.fixture
def pronto(conn, h, monkeypatch):
    monkeypatch.setattr(D, "ora", lambda: LUN)
    _collega(conn, h)
    return _auto(conn)


def test_spento_solo_avviso(conn, h, pronto, monkeypatch):
    viste = _arriva(conn, h, "Ciao, prezzo della Golf?", "b0", monkeypatch, {"azione": "rispondi", "testo": "14.900 €"})
    assert not viste and not _inviati(h)
    assert conn.execute("SELECT 1 FROM studio_avvisi WHERE dealer_id=1 AND tipo='messaggio'").fetchone()


def test_risponde_con_dati_veri_e_si_presenta(conn, h, pronto, monkeypatch):
    BOT.imposta(conn, 1, True)
    viste = _arriva(conn, h, "Ciao, quanto costa la Golf?", "b1", monkeypatch,
                    {"azione": "rispondi", "testo": "La Golf 1.6 TDI del 2019 con 85.000 km è a 14.900 €. Vuoi vederla?"})
    assert viste and viste[0]["auto_in_vendita"][0]["prezzo"] == 14900 and viste[0]["orari_liberi"]
    assert viste[0]["conversazione"][-1]["testo"] == "Ciao, quanto costa la Golf?"
    inv = _inviati(h)
    assert len(inv) == 1 and inv[0].startswith("Ciao! Sono l'assistente virtuale di ") and "14.900" in inv[0]
    # il secondo messaggio non si ripresenta
    _arriva(conn, h, "Ha i sensori di parcheggio?", "b2", monkeypatch, {"azione": "rispondi", "testo": "Te lo verifico subito!"})
    assert len(_inviati(h)) == 2 and not _inviati(h)[1].startswith("Ciao! Sono")


def test_prezzi_inventati_e_sconti_passano_al_titolare(conn, h, pronto, monkeypatch):
    BOT.imposta(conn, 1, True)
    _arriva(conn, h, "Me la fai a meno?", "b3", monkeypatch,
            {"azione": "rispondi", "testo": "Per te 13.500 € va bene!"})                    # numero inventato: NON parte
    assert not any("13.500" in t for t in _inviati(h))
    r = conn.execute("SELECT * FROM studio_bot_richieste WHERE dealer_id=1").fetchall()
    assert len(r) == 1 and r[0]["tipo"] == "domanda" and r[0]["stato"] == "aperta"
    assert _inviati(h)[-1].endswith(BOT.ATTESA_FRASE)
    assert conn.execute("SELECT 1 FROM studio_avvisi WHERE dealer_id=1 AND tipo='cliente' AND urgente").fetchone()
    # il titolare risponde da Jarvis: un sì, poi parte sullo stesso canale e la richiesta si chiude
    lista = BOT.t_richieste(conn, {"id": 1}, {})["richieste"]
    assert lista and lista[0]["canale"] == "Instagram"
    a, frase, _m = BOT.prepara_risposta_richiesta(conn, 1, {"richiesta_id": lista[0]["richiesta_id"],
                                                             "testo": "Posso farti 14.500 € se chiudi questa settimana."})
    assert "14.500" in frase
    assert BOT.t_rispondi_richiesta(conn, {"id": 1}, a)["ok"]
    assert _inviati(h)[-1] == "Posso farti 14.500 € se chiudi questa settimana."
    assert conn.execute("SELECT stato FROM studio_bot_richieste WHERE id=%s", (lista[0]["richiesta_id"],)).fetchone()["stato"] == "risolta"


def test_fissa_visita_solo_negli_orari_liberi(conn, h, pronto, monkeypatch):
    BOT.imposta(conn, 1, True)
    from dealfinder.web import studio_connect_vendite as V
    libero = V.t_orari(conn, {"id": 1}, {"giorni": 3})["orari"][0]["valore"]
    _arriva(conn, h, "Vengo martedì alle 3 di notte", "b4", monkeypatch,
            {"azione": "rispondi", "testo": "Perfetto!", "visita": "2026-12-15 03:00", "auto_id": pronto, "nome_cliente": "Mario"})
    assert not conn.execute("SELECT 1 FROM studio_agenda WHERE dealer_id=1").fetchone()        # orario non offerto
    _arriva(conn, h, f"Ok allora {libero[-5:]}", "b5", monkeypatch,
            {"azione": "rispondi", "testo": "Perfetto Mario, ti aspettiamo!", "visita": libero, "auto_id": pronto, "nome_cliente": "Mario"})
    ag = conn.execute("SELECT * FROM studio_agenda WHERE dealer_id=1 AND tipo='vendita'").fetchall()
    assert len(ag) == 1 and "Golf" in ag[0]["titolo"]
    assert conn.execute("SELECT 1 FROM studio_promemoria WHERE dealer_id=1").fetchone()


def test_preventivo_preparato_non_mandato(conn, h, pronto, monkeypatch):
    BOT.imposta(conn, 1, True)
    _arriva(conn, h, "Mi fai un preventivo per la Golf?", "b6", monkeypatch,
            {"azione": "rispondi", "testo": "Certo, te lo preparo e te lo mando a breve!", "preventivo": True, "auto_id": pronto})
    r = conn.execute("SELECT * FROM studio_bot_richieste WHERE dealer_id=1 AND tipo='preventivo'").fetchone()
    assert r and "14.900,00 €" in r["proposta"] and "Passaggio di proprietà" in r["proposta"] and "Totale indicativo" in r["proposta"]
    assert not any("Totale indicativo" in t for t in _inviati(h))                     # il preventivo non parte da solo
    a, frase, _m = BOT.prepara_risposta_richiesta(conn, 1, {"richiesta_id": r["id"]})   # «mandaglielo»: il testo pronto
    assert "14.900,00" in frase and BOT.t_rispondi_richiesta(conn, {"id": 1}, a)["ok"]
    assert "Totale indicativo" in _inviati(h)[-1]


def test_notte_manuale_e_limiti(conn, h, pronto, monkeypatch):
    BOT.imposta(conn, 1, True)
    monkeypatch.setattr(D, "ora", lambda: LUN.replace(hour=23))
    viste = _arriva(conn, h, "Ciao, è ancora disponibile?", "b7", monkeypatch, {"azione": "rispondi", "testo": "Sì"})
    assert not viste and _inviati(h)[-1].endswith(BOT.NOTTE_FRASE)
    n = len(_inviati(h))
    _arriva(conn, h, "Ci sei?", "b8", monkeypatch, {"azione": "rispondi", "testo": "Sì"})
    assert len(_inviati(h)) == n                                                          # una sola frase per notte
    # con «anche di notte» risponde normalmente
    BOT.imposta(conn, 1, None, True)
    _arriva(conn, h, "Ci sei?", "b9", monkeypatch, {"azione": "rispondi", "testo": "Sì, dimmi pure!"})
    assert _inviati(h)[-1] == "Sì, dimmi pure!"
    # conversazione presa in carico dal titolare: mai
    cid = C.messaggi(conn, {"id": 1}, {})["conversazioni"][0]["conversazione_id"]
    C.operatore(conn, 1, {"id": cid, "manuale": True})
    n = len(_inviati(h))
    _arriva(conn, h, "Allora?", "b10", monkeypatch, {"azione": "rispondi", "testo": "Eccomi"})
    assert len(_inviati(h)) == n
    # «ok grazie» non chiede risposta
    C.operatore(conn, 1, {"id": cid, "manuale": False})
    _arriva(conn, h, "ok grazie", "b11", monkeypatch, {"azione": "niente"})
    assert len(_inviati(h)) == n


def test_assistente_da_jarvis_e_modulo():
    from dealfinder.web import studio_moduli as M
    assert {"bot", "zernio"} <= set(M.MODULI)
    g = M.gestori()
    assert {"assistente_clienti", "richieste_clienti", "rispondi_richiesta", "chiudi_richiesta"} <= set(g)
    nomi = {s[0]: s for s in M.strumenti()}
    assert nomi["rispondi_richiesta"][4] is True and "rispondi_richiesta" in M.prepara()
    assert BOT.numeri_ok("La Golf è a 14.900 €, 85.000 km, del 2019", {14900, 85000, 2019})
    assert not BOT.numeri_ok("Te la lascio a 13.500 €", {14900})
    assert BOT.numeri_ok("Ti aspetto alle 10:30, sono 2 minuti a piedi", set())


def test_assistente_accendi_spegni(conn, h, pronto):
    out = BOT.t_assistente(conn, {"id": 1}, {"azione": "accendi"})
    assert out["attivo"] and "Instagram" in out["canali"] and "domattina" in out["frase"]
    assert not BOT.t_assistente(conn, {"id": 1}, {"azione": "spegni"})["attivo"]


def test_sapere_del_salone(conn, h, pronto, monkeypatch):
    """14/12: le regole del salone (garanzia, consegna...) arrivano all'assistente e i loro numeri sono ammessi."""
    BOT.imposta(conn, 1, True)
    with pytest.raises(D.Errore):
        BOT.t_sapere(conn, {"id": 1}, {"azione": "aggiungi", "testo": "  "})
    BOT.t_sapere(conn, {"id": 1}, {"azione": "sostituisci", "testo": "Garanzia 12 mesi su tutte le auto"})
    t = BOT.t_sapere(conn, {"id": 1}, {"azione": "aggiungi", "testo": "Consegna a domicilio fino a 100 km"})["sapere"]
    assert "Garanzia 12 mesi" in t and t.endswith("- Consegna a domicilio fino a 100 km")
    viste = _arriva(conn, h, "Ciao, che garanzia date? Sono di Bergamo", "s1", monkeypatch,
                    {"azione": "rispondi", "testo": "Tutte le nostre auto hanno 12 mesi di garanzia e consegniamo fino a 100 km!"})
    assert "Consegna a domicilio" in viste[0]["regole_e_info_del_salone"]
    assert any("100 km" in x for x in _inviati(h))
    assert "regole_e_info_del_salone" in BOT.PROMPT_CLIENTI and "Da che zona" in BOT.PROMPT_CLIENTI
    assert BOT.pagina(conn, 1, {})["sapere"] == t
    with pytest.raises(D.Errore):
        BOT.salva_sapere(conn, 1, "x" * (BOT.SAPERE_MAX + 1))
