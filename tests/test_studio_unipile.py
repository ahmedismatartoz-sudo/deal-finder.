"""Posta con la casella del salone collegata tramite Unipile (web/studio_unipile.py, 095_studio_unipile.sql).

Niente rete: HTTP finto (Unipile) e IA spenta (solo regole). Postgres vero (tests/pg_vero). Si prova: collegamento con le
due conferme (Unipile + browser del titolare), notifiche false, link girato a un altro, webhook firmato/non firmato,
doppioni, salone sbagliato, email del salone stesso, invio SOLO dopo il sì (tasto e piano di Jarvis), idempotenza,
errori di rete, scollega (anche su Unipile) e cancella tutto, «Prova» e «Genera» di Collegamenti.
"""
from __future__ import annotations

import json
import logging
import os
import re
import urllib.parse
from datetime import datetime, timedelta, timezone

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder.web import app as A
from dealfinder.web import studio_api as SA
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_collegamenti as K
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_moduli as M
from dealfinder.web import studio_posta as P
from dealfinder.web import studio_unipile as U

BASE = "https://api9.unipile.com:13999"
SEGRETO = "segreto-del-webhook-unipile-di-prova-123"
_PG: dict = {}


class HttpFinto:
    """Risponde solo a quello che il test ha preparato; ricorda ogni chiamata (niente rete vera)."""

    def __init__(self):
        self.risposte, self.chiamate = [], []

    def su(self, metodo, inizio, stato=200, corpo=None, volte=None):
        b = corpo if isinstance(corpo, bytes) else json.dumps(corpo if corpo is not None else {}).encode()
        self.risposte.insert(0, [metodo, inizio, stato, b, volte])          # l'ultima preparata vince
        return self

    def __call__(self, metodo, url, headers=None, dati=None, timeout=20):
        self.chiamate.append((metodo, url, dict(headers or {}), dati))
        for r in self.risposte:
            if r[0] == metodo and url.startswith(r[1]) and (r[4] is None or r[4] > 0):
                if r[4] is not None:
                    r[4] -= 1
                return r[2], r[3], {}
        return 404, b"{}", {}

    def di(self, metodo, pezzo):
        return [c for c in self.chiamate if c[0] == metodo and pezzo in c[1]]


@pytest.fixture(autouse=True)
def _ambiente(monkeypatch):
    monkeypatch.setenv("POSTA_CHIAVE", "chiave-di-cifratura-dei-test-1234567890")
    monkeypatch.setenv("PUBLIC_URL", "http://testserver")
    monkeypatch.setenv("SECRET_KEY", "chiave-segreta-dei-test-unipile-0123456789")
    monkeypatch.setenv("UNIPILE_API_KEY", "chiave-unipile-finta-abc")
    monkeypatch.setenv("UNIPILE_DSN", "api9.unipile.com:13999")
    monkeypatch.setenv("UNIPILE_WEBHOOK_SECRET", SEGRETO)
    for n in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "AI_PROVIDER"):
        monkeypatch.delenv(n, raising=False)
    monkeypatch.setattr(P, "IA", False)
    h = HttpFinto()
    monkeypatch.setattr(U, "HTTP", h)
    monkeypatch.setattr(K, "HTTP", h)
    monkeypatch.setattr(P, "HTTP", HttpFinto())
    U._WH["pronto"] = 0.0
    U._WH.pop("seg2", None)
    U._CARTELLE.clear()
    U._IN_CORSO.clear()
    yield h


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_unipile_prova")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}', "
                       "password_hash TEXT)")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro Salone', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)
            pg_vero.migra(db, "095_studio_unipile.sql")                 # idempotente: due volte non rompe niente
        _PG["db"] = db
    return _PG["db"]


@pytest.fixture()
def db():
    d = _db()
    if d is None:
        pytest.skip("Postgres non disponibile")
    for t in ("studio_posta_invii", "studio_posta", "studio_posta_unipile_link", "studio_posta_oauth", "studio_posta_collegamenti",
              "studio_agenda", "studio_veicoli", "studio_clienti", "studio_avvisi", "studio_azioni", "studio_registro",
              "studio_segreti", "studio_segreti_registro"):
        try:
            d.execute(f"DELETE FROM {t}")
        except Exception:
            pass
    return d


@pytest.fixture()
def cliente(db, monkeypatch):
    chi = {"id": 1}

    def richiede(request, permesso):
        if chi["id"] == 0:
            A.err(401, "Accesso richiesto")
        return {"id": chi["id"], "role": "commerciante"}
    monkeypatch.setattr(A, "connect", lambda: db)
    monkeypatch.setattr(A, "richiede", richiede)
    c = TestClient(Starlette(routes=list(SA.ROTTE), exception_handlers={A.HTTPError: A.http_error}))
    return c, db, chi


def _prepara_unipile(h, acc="acc_wrc", ind="info@wrcauto.it"):
    h.su("GET", BASE + "/api/v1/webhooks", 200, {"object": "WebhookList", "items": [], "cursor": None})
    h.su("POST", BASE + "/api/v1/webhooks", 201, {"object": "WebhookCreated", "webhook_id": "wh_1"})
    h.su("POST", BASE + "/api/v1/hosted/accounts/link", 200, {"object": "HostedAuthURL", "url": "https://account.unipile.com/abc"})
    h.su("GET", BASE + f"/api/v1/accounts/{acc}", 200, {"object": "Account", "id": acc, "type": "GOOGLE_OAUTH",
                                                       "connection_params": {"mail": {"id": "x", "username": ind}}})


def _ultimo_link(h) -> dict:
    return json.loads(h.di("POST", "/hosted/accounts/link")[-1][3])


def _notifica(c, corpo_link, acc="acc_wrc", status="CREATION_SUCCESS", t=None, name=None):
    u = urllib.parse.urlparse(corpo_link["notify_url"])
    q = dict(urllib.parse.parse_qsl(u.query))
    return c.post(u.path + "?t=" + (t if t is not None else q["t"]),
                  json={"status": status, "account_id": acc, "name": name if name is not None else corpo_link["name"]})


def _ritorno(c, corpo_link):
    u = urllib.parse.urlparse(corpo_link["success_redirect_url"])
    return c.get(u.path + "?" + u.query, follow_redirects=False)


def _collega(c, h, chi, did=1, acc="acc_wrc", ind="info@wrcauto.it"):
    chi["id"] = did
    _prepara_unipile(h, acc, ind)
    r = c.get("/api/studio/posta/unipile/collega")
    assert r.status_code == 200 and r.json()["url"] == "https://account.unipile.com/abc", r.text
    cl = _ultimo_link(h)
    assert _notifica(c, cl, acc).json().get("in_attesa")
    r = _ritorno(c, cl)
    assert r.status_code == 303 and r.headers["location"].endswith("#posta-email-ok"), r.headers
    return cl


def _mail(eid="em_1", acc="acc_wrc", da="mario.rossi@gmail.com", testo="Buongiorno, posso portare la Golf domani alle 10 per il "
          "tagliando? Mario Rossi 333 1234567", **kw):
    j = {"email_id": eid, "account_id": acc, "event": "mail_received", "webhook_name": "skovo-posta",
         "date": datetime.now(timezone.utc).isoformat(), "from_attendee": {"display_name": "Mario Rossi", "identifier": da,
                                                                          "identifier_type": "EMAIL_ADDRESS"},
         "to_attendees": [{"display_name": "WRC", "identifier": "info@wrcauto.it"}], "subject": "Tagliando Golf",
         "body": "<p>" + testo + "</p>", "body_plain": testo, "message_id": "<m1@gmail.com>", "provider_id": "prov_" + eid,
         "has_attachments": False, "attachments": [], "folders": ["INBOX"], "role": "inbox", "origin": "external",
         "is_complete": True, "thread_id": "th_1"}
    j.update(kw)
    return j


def _webhook(c, j, segreto=SEGRETO):
    h = {"content-type": "application/json"}
    if segreto is not None:
        h["Unipile-Auth"] = segreto
    return c.post("/api/studio/posta/unipile/webhook", content=json.dumps(j).encode(), headers=h)


# ================================================================== 1. configurazione
@pytest.mark.parametrize("v,atteso", [("api9.unipile.com:13999", "api9.unipile.com:13999"),
                                      ("https://api9.unipile.com:13999/api/v1/", "api9.unipile.com:13999"),
                                      (" API1.Unipile.com:13111 ", "api1.unipile.com:13111"),
                                      ("api1.unipile.com", "api1.unipile.com"),
                                      ("evil.com:443", None), ("api1.unipile.com.evil.com", None)])
def test_dsn_solo_unipile(monkeypatch, v, atteso):
    monkeypatch.setenv("UNIPILE_DSN", v)
    assert U.dsn() == atteso and not U.v2()
    assert U.disponibile() is bool(atteso)


def test_chiave_mai_verso_altri_indirizzi(monkeypatch, _ambiente):
    monkeypatch.setenv("UNIPILE_DSN", "evil.example.com:443")
    assert U._api("GET", "/api/v1/accounts") == (0, {})
    assert _ambiente.chiamate == []


def test_segreto_ricavato_se_manca(monkeypatch):
    monkeypatch.delenv("UNIPILE_WEBHOOK_SECRET")
    s = U.segreto_webhook()
    assert len(s) == 64 and s == U.segreto_webhook()
    monkeypatch.setenv("SECRET_KEY", "un-altra-chiave-segreta-1234567890")
    assert U.segreto_webhook() != s


def test_modulo_registrato_e_strumenti():
    assert "unipile" in M.MODULI and U in M.moduli()
    nomi = [s[0] for s in U.STRUMENTI]
    assert dict((s[0], s[4]) for s in U.STRUMENTI) == {"invia_email": True, "collega_email": False}
    assert set(nomi) <= set(M.gestori()) and "invia_email" in M.prepara()
    percorsi = {r.path for r in SA.ROTTE}
    assert {"/api/studio/posta/unipile/webhook", "/api/studio/posta/unipile/notifica", "/api/studio/posta/{id:int}/invia"} <= percorsi


# ================================================================== 2. collegamento (due conferme)
def test_collega_tutto_il_giro(cliente, _ambiente):
    c, db, chi = cliente
    cl = _collega(c, _ambiente, chi)
    # il link chiesto a Unipile: name firmato e non indovinabile, notify_url firmata, ritorno su Studio
    assert re.fullmatch(r"skovo\.1\.[A-Za-z0-9_\-]{20,64}\.[0-9a-f]{32}", cl["name"])
    assert cl["type"] == "create" and cl["providers"] == ["GOOGLE", "OUTLOOK", "MAIL"] and cl["api_url"] == BASE
    assert cl["notify_url"].startswith("http://testserver/api/studio/posta/unipile/notifica?t=")
    assert cl["success_redirect_url"].startswith("http://testserver/api/studio/posta/unipile/ritorno?n=")
    assert cl["expiresOn"].endswith("Z")
    # chiave di Unipile solo nell'intestazione X-API-KEY verso il DSN
    assert all(x[1].startswith(BASE) and x[2]["X-API-KEY"] == "chiave-unipile-finta-abc" for x in _ambiente.chiamate)
    # il webhook delle email nuove è stato registrato da solo, con il segreto nell'intestazione
    wh = json.loads(_ambiente.di("POST", "/api/v1/webhooks")[0][3])
    assert wh["request_url"] == "http://testserver/api/studio/posta/unipile/webhook" and wh["source"] == "email"
    assert wh["events"] == ["mail_received"] and {"key": "Unipile-Auth", "value": SEGRETO} in wh["headers"]
    r = db.execute("SELECT * FROM studio_posta_collegamenti WHERE tipo='unipile'").fetchone()
    assert r["dealer_id"] == 1 and r["chiave"] == "acc_wrc" and r["indirizzo"] == "info@wrcauto.it" and r["stato"] == "attivo"
    co = c.get("/api/studio/posta/collegamenti").json()
    assert co["unipile"]["indirizzo"] == "info@wrcauto.it" and co["unipile_disponibile"] and "chiave" not in co["unipile"]


def test_collega_prima_il_browser_poi_unipile(cliente, _ambiente):
    c, db, chi = cliente
    _prepara_unipile(_ambiente)
    c.get("/api/studio/posta/unipile/collega")
    cl = _ultimo_link(_ambiente)
    assert _ritorno(c, cl).headers["location"].endswith("#posta-email-attesa")
    assert not db.execute("SELECT 1 FROM studio_posta_collegamenti WHERE tipo='unipile'").fetchone()
    assert _notifica(c, cl).json().get("attivato")
    assert db.execute("SELECT dealer_id FROM studio_posta_collegamenti WHERE tipo='unipile'").fetchone()["dealer_id"] == 1
    assert _notifica(c, cl).json().get("gia")                                       # Unipile ripete: niente di nuovo


def test_collega_senza_chiavi(cliente, monkeypatch, _ambiente):
    c, db, chi = cliente
    monkeypatch.delenv("UNIPILE_API_KEY")
    r = c.get("/api/studio/posta/unipile/collega")
    assert r.status_code == 400 and "Gestione" in r.json()["error"] and _ambiente.chiamate == []
    assert c.get("/api/studio/posta/collegamenti").json()["unipile_disponibile"] is False


def test_collega_unipile_rifiuta(cliente, _ambiente):
    c, db, chi = cliente
    _prepara_unipile(_ambiente)
    _ambiente.su("POST", BASE + "/api/v1/hosted/accounts/link", 503, {})
    assert c.get("/api/studio/posta/unipile/collega").status_code == 400
    assert not db.execute("SELECT 1 FROM studio_posta_unipile_link").fetchone()


def test_collega_senza_accesso(cliente):
    c, db, chi = cliente
    chi["id"] = 0
    assert c.get("/api/studio/posta/unipile/collega").status_code == 401


@pytest.mark.parametrize("caso", ["name_falso", "t_falso", "altro_salone", "senza_name"])
def test_notifica_falsa_rifiutata(cliente, _ambiente, caso):
    c, db, chi = cliente
    _prepara_unipile(_ambiente)
    c.get("/api/studio/posta/unipile/collega")
    cl = _ultimo_link(_ambiente)
    _ritorno(c, cl)                                                                  # il browser ha già confermato
    _, did, nonce, sig = cl["name"].split(".")
    if caso == "name_falso":
        r = _notifica(c, cl, name=f"skovo.{did}.{nonce}.{'0' * 32}")
    elif caso == "t_falso":
        r = _notifica(c, cl, t="0" * 32)
    elif caso == "altro_salone":
        r = _notifica(c, cl, name=f"skovo.2.{nonce}.{sig}")
    else:
        r = _notifica(c, cl, name="")
    assert r.status_code == 403
    assert not db.execute("SELECT 1 FROM studio_posta_collegamenti WHERE tipo='unipile'").fetchone()


def test_notifica_scaduta(cliente, _ambiente):
    c, db, chi = cliente
    _prepara_unipile(_ambiente)
    c.get("/api/studio/posta/unipile/collega")
    cl = _ultimo_link(_ambiente)
    db.execute("UPDATE studio_posta_unipile_link SET creato = now() - interval '3 hours'")
    assert _notifica(c, cl).status_code == 410


def test_link_girato_a_un_altro_non_collega(cliente, _ambiente):
    """Il salone 1 chiede il link e lo manda a qualcun altro: Unipile notifica la casella, ma il browser che torna non
    è del salone 1 -> niente collegamento, e dopo 2 ore l'account si cancella anche su Unipile."""
    c, db, chi = cliente
    _prepara_unipile(_ambiente, acc="acc_vittima", ind="vittima@example.it")
    c.get("/api/studio/posta/unipile/collega")
    cl = _ultimo_link(_ambiente)
    assert _notifica(c, cl, acc="acc_vittima").json().get("in_attesa")
    chi["id"] = 2
    assert _ritorno(c, cl).headers["location"].endswith("#posta-email-errore")
    c.cookies.clear()
    chi["id"] = 1
    assert _ritorno(c, cl).headers["location"].endswith("#posta-email-errore")     # senza il cookie del link: no
    assert not db.execute("SELECT 1 FROM studio_posta_collegamenti WHERE tipo='unipile'").fetchone()
    assert c.get("/api/studio/posta/collegamenti").json()["unipile_attesa"] is True
    db.execute("UPDATE studio_posta_unipile_link SET creato = now() - interval '3 hours'")
    _ambiente.su("DELETE", BASE + "/api/v1/accounts/acc_vittima", 200, {"object": "AccountDeleted"})
    U.controllo_pulizia(db, 1, datetime.now(timezone.utc))
    assert _ambiente.di("DELETE", "/api/v1/accounts/acc_vittima")
    assert not db.execute("SELECT 1 FROM studio_posta_unipile_link").fetchone()


def test_conferma_dalla_pagina(cliente, _ambiente):
    c, db, chi = cliente
    _prepara_unipile(_ambiente)
    c.get("/api/studio/posta/unipile/collega")
    cl = _ultimo_link(_ambiente)
    _notifica(c, cl)
    assert c.get("/api/studio/posta/collegamenti").json()["unipile_attesa"] is True
    r = c.post("/api/studio/posta/unipile/conferma", json={})
    assert r.status_code == 200 and r.json()["esito"] == "ok"
    assert c.get("/api/studio/posta/collegamenti").json()["unipile"]["stato"] == "attivo"


def test_una_casella_un_salone(cliente, _ambiente):
    c, db, chi = cliente
    _collega(c, _ambiente, chi, did=1)
    chi["id"] = 2
    _prepara_unipile(_ambiente)
    c.get("/api/studio/posta/unipile/collega")
    cl = _ultimo_link(_ambiente)
    _notifica(c, cl)
    assert _ritorno(c, cl).headers["location"].endswith("#posta-email-errore")
    assert [r["dealer_id"] for r in db.execute("SELECT dealer_id FROM studio_posta_collegamenti WHERE tipo='unipile'").fetchall()] == [1]


def test_ricollega_casella_in_errore(cliente, _ambiente):
    c, db, chi = cliente
    _collega(c, _ambiente, chi)
    db.execute("UPDATE studio_posta_collegamenti SET stato='errore' WHERE tipo='unipile'")
    c.get("/api/studio/posta/unipile/collega")
    cl = _ultimo_link(_ambiente)
    assert cl["type"] == "reconnect" and cl["reconnect_account"] == "acc_wrc" and "providers" not in cl
    _notifica(c, cl, status="RECONNECTED")
    _ritorno(c, cl)
    assert db.execute("SELECT stato FROM studio_posta_collegamenti WHERE tipo='unipile'").fetchone()["stato"] == "attivo"


# ================================================================== 3. webhook mail_received
def test_webhook_email_in_posta(cliente, _ambiente, caplog):
    c, db, chi = cliente
    _collega(c, _ambiente, chi)
    caplog.set_level(logging.INFO, logger="studio")
    r = _webhook(c, _mail())
    assert r.status_code == 200 and r.json()["ricevuto"], r.text
    p = db.execute("SELECT * FROM studio_posta").fetchone()
    assert p["dealer_id"] == 1 and p["canale"] == "email" and p["id_esterno"] == "unipile:em_1"
    assert p["mittente"] == "mario.rossi@gmail.com" and p["chi"] == "cliente" and p["categoria"] == "cliente_appuntamento"
    assert p["riassunto"] and p["bozza"] and p["bozza"]["testo"]
    assert p["dati"]["unipile"] == {"account_id": "acc_wrc", "email_id": "em_1", "message_id": "<m1@gmail.com>", "thread_id": "th_1"}
    # nei log solo id e conteggi
    tutto = caplog.text.lower()
    assert "mario" not in tutto and "gmail.com" not in tutto and "golf" not in tutto and "wrcauto" not in tutto
    assert SEGRETO not in caplog.text
    # stesso messaggio di nuovo (Unipile riprova): scartato
    assert _webhook(c, _mail()).json().get("doppione")
    assert db.execute("SELECT count(*) AS n FROM studio_posta").fetchone()["n"] == 1


@pytest.mark.parametrize("segreto,stato", [(None, 401), ("sbagliato-sbagliato-sbagliato", 401), ("", 401)])
def test_webhook_senza_segreto_rifiutato(cliente, _ambiente, segreto, stato):
    c, db, chi = cliente
    _collega(c, _ambiente, chi)
    assert _webhook(c, _mail(), segreto=segreto).status_code == stato
    assert db.execute("SELECT count(*) AS n FROM studio_posta").fetchone()["n"] == 0


def test_webhook_json_rotto_e_non_configurato(cliente, _ambiente, monkeypatch):
    c, db, chi = cliente
    r = c.post("/api/studio/posta/unipile/webhook", content=b"{rotto", headers={"Unipile-Auth": SEGRETO})
    assert r.status_code == 400
    monkeypatch.delenv("UNIPILE_API_KEY")
    assert _webhook(c, _mail()).status_code == 503


def test_webhook_salone_giusto_e_account_sconosciuto(cliente, _ambiente):
    c, db, chi = cliente
    _collega(c, _ambiente, chi, did=1, acc="acc_wrc", ind="info@wrcauto.it")
    _collega(c, _ambiente, chi, did=2, acc="acc_altro", ind="info@altro.it")
    _webhook(c, _mail(eid="em_a", acc="acc_altro"))
    _webhook(c, _mail(eid="em_b", acc="acc_wrc"))
    r = _webhook(c, _mail(eid="em_c", acc="acc_di_nessuno"))
    assert r.status_code == 200 and r.json()["ignorato"] == "account"
    righe = {x["id_esterno"]: x["dealer_id"] for x in db.execute("SELECT id_esterno, dealer_id FROM studio_posta").fetchall()}
    assert righe == {"unipile:em_a": 2, "unipile:em_b": 1}
    # il salone 2 vede solo la sua
    chi["id"] = 2
    assert [m["id"] for m in c.get("/api/studio/posta?stato=nuovo").json()["messaggi"]] and \
        len(c.get("/api/studio/posta?stato=nuovo").json()["messaggi"]) == 1


@pytest.mark.parametrize("extra,motivo", [({"from_attendee": {"identifier": "INFO@wrcauto.it", "display_name": "WRC"}}, "del_salone"),
                                          ({"role": "sent"}, "del_salone"), ({"folders": ["[Gmail]/Sent Mail"]}, "del_salone"),
                                          ({"event": "mail_sent"}, "evento"), ({"event": "mail_moved"}, "evento"),
                                          ({"email_id": ""}, "dati"),
                                          ({"date": (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()}, "vecchia")])
def test_webhook_ignora(cliente, _ambiente, extra, motivo):
    c, db, chi = cliente
    _collega(c, _ambiente, chi)
    r = _webhook(c, _mail(**extra))
    assert r.status_code == 200 and r.json()["ignorato"] == motivo
    assert db.execute("SELECT count(*) AS n FROM studio_posta").fetchone()["n"] == 0


def test_webhook_scarica_corpo_e_allegati(cliente, _ambiente):
    c, db, chi = cliente
    _collega(c, _ambiente, chi)
    _ambiente.su("GET", BASE + "/api/v1/emails/em_9?", 200, {"id": "em_9", "subject": "Ordine",
                                                             "body_plain": "Vorrei un preventivo per i freni della Panda AB123CD"})
    _ambiente.su("GET", BASE + "/api/v1/emails/em_9/attachments/att_1", 200, b"%PDF-1.4 finto")
    _ambiente.su("GET", BASE + "/api/v1/emails/em_9/attachments/att_2", 200, b"x" * 10)
    j = _mail(eid="em_9", body_plain="", body="", is_complete=False, has_attachments=True,
              attachments=[{"id": "att_1", "name": "libretto.pdf", "size": 15, "mime": "application/pdf"},
                           {"id": "att_2", "name": "logo.png", "size": 10, "mime": "image/png", "inline": True},
                           {"id": "att_3", "name": "enorme.zip", "size": 99 * 1024 * 1024, "mime": "application/zip"}])
    assert _webhook(c, j).status_code == 200
    p = db.execute("SELECT * FROM studio_posta").fetchone()
    assert "Panda" in p["testo"] and p["dati"].get("targa") == "AB123CD"
    assert [a["nome"] for a in p["allegati"]] == ["libretto.pdf", "enorme.zip"]
    assert _ambiente.di("GET", "/api/v1/emails/em_9?account_id=acc_wrc")
    assert not _ambiente.di("GET", "att_2") and not _ambiente.di("GET", "att_3")         # inline e troppo grandi: no


# ================================================================== 4. invio: SOLO dopo il sì, una volta sola
def _con_messaggio(c, h, chi, eid="em_1", da="mario.rossi@gmail.com"):
    if not c.get("/api/studio/posta/collegamenti").json().get("unipile"):
        _collega(c, h, chi)
    _webhook(c, _mail(eid=eid, da=da))
    return [m for m in c.get("/api/studio/posta?stato=nuovo").json()["messaggi"] if m["mittente"] == da][0]


def _invii(h):
    return h.di("POST", "/api/v1/emails")


def test_invio_dopo_il_si(cliente, _ambiente):
    c, db, chi = cliente
    m = _con_messaggio(c, _ambiente, chi)
    assert m["puo_inviare"] and m["bozza"]["email"].startswith("mailto:")              # il mailto resta come ripiego
    _ambiente.su("POST", BASE + "/api/v1/emails", 201, {"object": "EmailSent", "tracking_id": "trk_1"})
    r = c.post(f"/api/studio/posta/{m['id']}/invia", json={"testo": "Va bene domani alle 10.\nWRC Auto"})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["azione_id"] and "mario.rossi@gmail.com" in out["riassunto"] and "info@wrcauto.it" in out["riassunto"]
    assert _invii(_ambiente) == []                                                    # preparato, NON mandato
    r = c.post(f"/api/studio/azioni/{out['azione_id']}/conferma", json={}).json()
    assert r["ok"] and "email mandata" in r["risposta"] and "stesso filo" in r["risposta"], r
    (_m, url, h, corpo), = _invii(_ambiente)
    assert url == BASE + "/api/v1/emails" and h["X-API-KEY"] == "chiave-unipile-finta-abc"
    assert h["content-type"].startswith("multipart/form-data") and h["Idempotency-Key"].startswith(f"skovo-1-{m['id']}-")
    t = corpo.decode()
    assert 'name="account_id"\r\n\r\nacc_wrc' in t and 'name="reply_to"\r\n\r\nem_1' in t
    assert 'name="subject"\r\n\r\nRe: Tagliando Golf' in t and '"identifier": "mario.rossi@gmail.com"' in t
    assert "Va bene domani alle 10.<br>WRC Auto" in t
    inv = db.execute("SELECT * FROM studio_posta_invii").fetchone()
    assert inv["stato"] == "inviato" and inv["esterno_id"] == "trk_1"
    p = db.execute("SELECT stato, bozza FROM studio_posta WHERE id=%s", (m["id"],)).fetchone()
    assert p["stato"] == "gestito" and p["bozza"]["inviata"]
    # di nuovo lo stesso sì, un altro «Invia»: niente parte due volte
    # 21/12 (analisi delle fondamenta): dal 14/12 (commit 1b8de9d) il secondo «Sì» risponde ok con gia_decisa, senza rifare
    r2 = c.post(f"/api/studio/azioni/{out['azione_id']}/conferma", json={}).json()
    assert r2.get("gia_decisa") is True and r2["risposta"] == "" and "esito" not in r2, r2
    r = c.post(f"/api/studio/posta/{m['id']}/invia", json={})
    assert r.status_code == 400 and "già risposto" in r.json()["error"]
    assert len(_invii(_ambiente)) == 1
    v = [x for x in c.get("/api/studio/posta").json()["messaggi"] if x["id"] == m["id"]][0]
    assert v["invio"]["stato"] == "inviato" and not v["puo_inviare"]


def test_invio_rifiutato_con_il_no(cliente, _ambiente):
    c, db, chi = cliente
    m = _con_messaggio(c, _ambiente, chi)
    aid = c.post(f"/api/studio/posta/{m['id']}/invia", json={}).json()["azione_id"]
    assert c.post(f"/api/studio/azioni/{aid}/annulla", json={}).json()["ok"]
    assert _invii(_ambiente) == [] and not db.execute("SELECT 1 FROM studio_posta_invii").fetchone()


def test_niente_parte_senza_conferma(cliente, _ambiente):
    """Lo strumento chiamato da un'altra strada (senza un sì preso in carico da decidi) non manda niente."""
    c, db, chi = cliente
    m = _con_messaggio(c, _ambiente, chi)
    out = C.esegui(db, {"id": 1}, "invia_email", {"id": m["id"], "testo": "ciao"})
    assert out["ok"] is False and "sì" in out["motivo"] and _invii(_ambiente) == []
    # un sì per un ALTRO messaggio non vale per questo
    db.execute("INSERT INTO studio_azioni (dealer_id, strumento, argomenti, riassunto, stato, deciso_il) VALUES "
               "(1, 'invia_email', '{\"id\": 999999}', 'x', 'fatta', now())")
    assert U._st_invia(db, {"id": 1}, {"id": m["id"], "testo": "ciao"})["ok"] is False
    # un sì vecchio non vale
    db.execute("INSERT INTO studio_azioni (dealer_id, strumento, argomenti, riassunto, stato, deciso_il) VALUES "
               "(1, 'invia_email', %s, 'x', 'fatta', now() - interval '1 hour')", (json.dumps({"id": m["id"]}),))
    assert U._st_invia(db, {"id": 1}, {"id": m["id"], "testo": "ciao"})["ok"] is False
    # il sì di un altro salone non vale
    db.execute("INSERT INTO studio_azioni (dealer_id, strumento, argomenti, riassunto, stato, deciso_il) VALUES "
               "(2, 'invia_email', %s, 'x', 'fatta', now())", (json.dumps({"id": m["id"]}),))
    assert U._st_invia(db, {"id": 1}, {"id": m["id"], "testo": "ciao"})["ok"] is False
    assert _invii(_ambiente) == []


def test_doppio_tocco_una_sola_email(cliente, _ambiente):
    c, db, chi = cliente
    m = _con_messaggio(c, _ambiente, chi)
    _ambiente.su("POST", BASE + "/api/v1/emails", 201, {"object": "EmailSent"})
    assert U.invia(db, 1, m["id"], "Prima")["inviata"]
    assert U.invia(db, 1, m["id"], "Seconda").get("gia_inviata")
    assert len(_invii(_ambiente)) == 1
    # un invio "in corso" (l'altro tocco lo sta mandando): il secondo non parte
    m2 = _con_messaggio(c, _ambiente, chi, eid="em_2", da="luca.bianchi@libero.it")
    db.execute("INSERT INTO studio_posta_invii (dealer_id, posta_id, stato, chiave) VALUES (1, %s, 'in_corso', 'k')", (m2["id"],))
    out = U.invia(db, 1, m2["id"], "Testo")
    assert out["ok"] is False and "una volta sola" in out["motivo"] and len(_invii(_ambiente)) == 1


def test_errore_poi_riprova(cliente, _ambiente):
    c, db, chi = cliente
    m = _con_messaggio(c, _ambiente, chi)
    _ambiente.su("POST", BASE + "/api/v1/emails", 201, {"object": "EmailSent"})
    _ambiente.su("POST", BASE + "/api/v1/emails", 500, {"title": "errore"}, volte=1)
    aid = c.post(f"/api/studio/posta/{m['id']}/invia", json={"testo": "Uno"}).json()["azione_id"]
    r = c.post(f"/api/studio/azioni/{aid}/conferma", json={}).json()
    assert not r["ok"] and "non ho mandato niente" in r["risposta"]
    assert db.execute("SELECT stato FROM studio_posta_invii").fetchone()["stato"] == "errore"
    aid = c.post(f"/api/studio/posta/{m['id']}/invia", json={"testo": "Due"}).json()["azione_id"]
    assert c.post(f"/api/studio/azioni/{aid}/conferma", json={}).json()["ok"]
    assert db.execute("SELECT stato, testo FROM studio_posta_invii").fetchone() == {"stato": "inviato", "testo": "Due"}


def test_rete_muta_ritenta_con_la_stessa_chiave(cliente, _ambiente):
    c, db, chi = cliente
    m = _con_messaggio(c, _ambiente, chi)
    _ambiente.su("POST", BASE + "/api/v1/emails", 201, {"object": "EmailSent"})
    _ambiente.su("POST", BASE + "/api/v1/emails", 0, b"", volte=1)
    out = U.invia(db, 1, m["id"], "Testo uno")
    assert out["ok"] is False and out["incerto"] and "posta inviata" in out["motivo"]
    # il ritentativo usa lo STESSO testo e la STESSA Idempotency-Key (Unipile riconosce il doppione), anche se cambio il testo
    p = U.prepara_invio(db, 1, {"id": m["id"], "testo": "Testo diverso"})
    assert p[0]["testo"] == "Testo uno"
    out = U.invia(db, 1, m["id"], "Testo diverso")
    assert out["inviata"]
    k1, k2 = [x[2]["Idempotency-Key"] for x in _invii(_ambiente)]
    assert k1 == k2


def test_casella_scollegata_su_unipile(cliente, _ambiente):
    c, db, chi = cliente
    m = _con_messaggio(c, _ambiente, chi)
    _ambiente.su("POST", BASE + "/api/v1/emails", 404, {"title": "Account not found"})
    out = U.invia(db, 1, m["id"], "Ciao")
    assert out["ok"] is False and "ricollegala" in out["motivo"]
    assert db.execute("SELECT stato FROM studio_posta_collegamenti WHERE tipo='unipile'").fetchone()["stato"] == "errore"
    v = [x for x in c.get("/api/studio/posta").json()["messaggi"] if x["id"] == m["id"]][0]
    assert not v["puo_inviare"] and v["bozza"]["email"]                               # resta il mailto


def test_senza_casella_resta_il_mailto(cliente, _ambiente, db):
    c, _db2, chi = cliente
    P.ricevi(db, 1, {"canale": "email", "id_esterno": "x1", "mittente": "anna@example.it", "mittente_nome": "Anna",
                     "oggetto": "Golf", "testo": "Posso venire a vedere la Golf in vendita? Che prezzo ultimo?"})
    m = c.get("/api/studio/posta?stato=nuovo").json()["messaggi"][0]
    assert m["puo_inviare"] is False and m["bozza"]["email"].startswith("mailto:")
    r = c.post(f"/api/studio/posta/{m['id']}/invia", json={})
    assert r.status_code == 400 and "collega prima l'email" in r.json()["error"]


def test_fornitore_e_salone_sbagliato(cliente, _ambiente):
    c, db, chi = cliente
    m = _con_messaggio(c, _ambiente, chi)
    chi["id"] = 2
    assert c.post(f"/api/studio/posta/{m['id']}/invia", json={}).status_code == 400      # messaggio di un altro salone
    with pytest.raises(D.Errore):
        U.invia(db, 2, m["id"], "x")                                                  # non trovato per il salone 2
    assert _invii(_ambiente) == []


def test_piano_di_jarvis_un_solo_si(cliente, _ambiente):
    c, db, chi = cliente
    m1 = _con_messaggio(c, _ambiente, chi)
    m2 = _con_messaggio(c, _ambiente, chi, eid="em_2", da="luca.bianchi@libero.it")
    _ambiente.su("POST", BASE + "/api/v1/emails", 201, {"object": "EmailSent"})
    piano: list = []
    assert C.metti_nel_piano(db, 1, "invia_email", {"messaggio_id": m1["id"]}, piano).get("in_attesa_conferma")
    assert C.metti_nel_piano(db, 1, "invia_email", {"messaggio_id": m2["id"], "testo": "Le scrivo io"}, piano).get("in_attesa_conferma")
    assert len(piano) == 2 and _invii(_ambiente) == []
    s = C.salva_piano(db, 1, piano)
    assert "mario.rossi@gmail.com" in s["riassunto"] and "luca.bianchi@libero.it" in s["riassunto"]
    out = C.decidi(db, {"id": 1}, s["id"], True)
    assert out["ok"], out
    assert len(_invii(_ambiente)) == 2
    assert "Le scrivo io" in _invii(_ambiente)[1][3].decode()
    assert not C.decidi(db, {"id": 1}, s["id"], True)["ok"] and len(_invii(_ambiente)) == 2


def test_jarvis_prepara_l_ultimo_cliente(cliente, _ambiente):
    c, db, chi = cliente
    m = _con_messaggio(c, _ambiente, chi)
    out = C.prepara_azione(db, 1, "invia_email", {})
    assert out.get("in_attesa_conferma") and out["argomenti"]["id"] == m["id"] and out["mostra"]["tipo"] == "email"
    assert _invii(_ambiente) == []
    assert U._st_collega_email(db, {"id": 1}, {})["gia_collegato"]


# ================================================================== 5. scollega e cancella tutto
def test_scollega_anche_su_unipile_e_cancella(cliente, _ambiente, db):
    c, _d, chi = cliente
    m = _con_messaggio(c, _ambiente, chi)
    P.ricevi(db, 1, {"canale": "gmail", "id_esterno": "g1", "mittente": "x@example.it", "testo": "Avete la Golf ancora disponibile?"})
    _ambiente.su("DELETE", BASE + "/api/v1/accounts/acc_wrc", 200, {"object": "AccountDeleted"})
    r = c.post("/api/studio/posta/scollega", json={"tipo": "unipile", "cancella": True}).json()
    assert r["ok"] and r["revocato"] is True and r["cancellati"] == 1
    assert _ambiente.di("DELETE", "/api/v1/accounts/acc_wrc")
    assert not db.execute("SELECT 1 FROM studio_posta_collegamenti WHERE tipo='unipile'").fetchone()
    assert [x["id_esterno"] for x in db.execute("SELECT id_esterno FROM studio_posta").fetchall()] == ["g1"]
    assert not db.execute("SELECT 1 FROM studio_posta WHERE id=%s", (m["id"],)).fetchone()
    # dopo lo scollega le email di quell'account non entrano più
    assert _webhook(c, _mail(eid="em_5")).json()["ignorato"] == "account"
    # anche la rotta dedicata funziona (niente da scollegare: ok)
    assert c.post("/api/studio/posta/unipile/scollega", json={}).json()["ok"]


def test_scollega_tiene_i_messaggi(cliente, _ambiente):
    c, db, chi = cliente
    _con_messaggio(c, _ambiente, chi)
    r = c.post("/api/studio/posta/scollega", json={"tipo": "unipile"}).json()
    assert r["ok"] and "cancellati" not in r
    assert db.execute("SELECT count(*) AS n FROM studio_posta").fetchone()["n"] == 1


# ================================================================== 6. Collegamenti: Prova, Genera, guida, «Da completare»
def test_prova_legge_e_registra_il_webhook(monkeypatch, _ambiente):
    monkeypatch.setenv("PUBLIC_URL", "https://scovo.example.it")
    K._ULTIMA.pop("unipile", None)
    _ambiente.su("GET", BASE + "/api/v1/accounts", 200, {"object": "AccountList", "items": []})
    _ambiente.su("GET", BASE + "/api/v1/webhooks", 200, {"items": [
        {"id": "wh_vecchio", "request_url": "https://scovo.example.it/api/studio/posta/unipile/webhook",
         "headers": [{"key": "Unipile-Auth", "value": "segreto-vecchio"}], "events": ["mail_received"]},
        {"id": "wh_di_altri", "request_url": "https://altro.example.com/hook", "headers": []}]})
    _ambiente.su("DELETE", BASE + "/api/v1/webhooks/wh_vecchio", 200, {"object": "WebhookDeleted"})
    _ambiente.su("POST", BASE + "/api/v1/webhooks", 201, {"object": "WebhookCreated", "webhook_id": "wh_2"})
    out = K.prova("unipile")
    assert out["ok"], out
    assert "registrato ora" in out["frase"] and SEGRETO not in json.dumps(out) and "chiave-unipile" not in json.dumps(out)
    assert _ambiente.di("GET", "/api/v1/accounts?limit=1")
    assert _ambiente.di("DELETE", "wh_vecchio") and not _ambiente.di("DELETE", "wh_di_altri")
    # la seconda volta il webhook c'è già (stesso segreto): niente da creare
    _ambiente.su("GET", BASE + "/api/v1/webhooks", 200, {"items": [
        {"id": "wh_2", "request_url": "https://scovo.example.it/api/studio/posta/unipile/webhook",
         "headers": [{"key": "Unipile-Auth", "value": SEGRETO}], "events": ["mail_received"]}]})
    K._ULTIMA.pop("unipile", None)
    n = len(_ambiente.di("POST", "/api/v1/webhooks"))
    assert "già a posto" in K.prova("unipile")["frase"] and len(_ambiente.di("POST", "/api/v1/webhooks")) == n


@pytest.mark.parametrize("caso", ["manca", "dsn_strano", "chiave_rifiutata", "http"])
def test_prova_dice_cosa_manca(monkeypatch, _ambiente, caso):
    monkeypatch.setenv("PUBLIC_URL", "https://scovo.example.it")
    K._ULTIMA.pop("unipile", None)
    if caso == "manca":
        monkeypatch.delenv("UNIPILE_API_KEY")
    elif caso == "dsn_strano":
        monkeypatch.setenv("UNIPILE_DSN", "evil.example.com")
    elif caso == "chiave_rifiutata":
        _ambiente.su("GET", BASE + "/api/v1/accounts", 401, {})
    else:
        monkeypatch.setenv("PUBLIC_URL", "http://scovo.example.it")
        _ambiente.su("GET", BASE + "/api/v1/accounts", 200, {"items": []})
    out = K.prova("unipile")
    assert out["ok"] is False and out["frase"]
    assert not _ambiente.di("POST", "/api/v1/webhooks")


def test_catalogo_e_guida():
    c = K.PER_ID["unipile"]
    assert {v["nome"] for v in c["variabili"]} == {"UNIPILE_API_KEY", "UNIPILE_DSN", "UNIPILE_WEBHOOK_SECRET"}
    assert any("dashboardv2.unipile.com" in u for _t, u in c["link"])
    obbl = {v["nome"]: v["obbligatoria"] for v in c["variabili"]}
    assert obbl == {"UNIPILE_API_KEY": True, "UNIPILE_DSN": False, "UNIPILE_WEBHOOK_SECRET": False}
    assert "Service Key" in json.dumps(c, default=str, ensure_ascii=False) and "Account key" in json.dumps(c, default=str, ensure_ascii=False)
    from dealfinder.web import studio_segreti as SG
    assert {"UNIPILE_API_KEY", "UNIPILE_DSN", "UNIPILE_WEBHOOK_SECRET"} <= SG.permessi()          # nell'archivio cifrato
    ids = [g["id"] for g in K.GUIDA]
    assert ids.index("unipile") < ids.index("google") and "unipile_segreto" not in ids      # v2: il segreto è automatico
    g = K.GUIDA_PER_ID["unipile"]
    assert g["variabili"] == ["UNIPILE_API_KEY"] and "facoltativo" in g["campi"][1]["etichetta"]
    assert "Service Key" in g["righe"][0]
    assert "unipile_segreto" in SG.GENERABILI
    assert K._trova_guida("aiutami a collegare unipile")["id"] == "unipile"
    sal = {x["chiave"]: x for x in K.per_salone()}
    assert sal["email"]["permessi"] and "Invia" in sal["email"]["permessi"] and sal["email"]["pronto"]
    assert K._trova("come collego outlook?")["chiave"] == "email"


def test_genera_il_segreto(db, monkeypatch):
    from dealfinder.web import studio_segreti as SG
    monkeypatch.delenv("UNIPILE_WEBHOOK_SECRET")
    try:
        out = SG.genera(db, {"id": 1, "name": "Admin"}, "unipile_segreto")
        v = os.environ["UNIPILE_WEBHOOK_SECRET"]
        assert out["salvate"] == ["UNIPILE_WEBHOOK_SECRET"] and v not in json.dumps(out) and len(v) >= 32
        assert U.segreto_webhook() == v
        with pytest.raises(SG.Errore):
            SG.genera(db, {"id": 1}, "unipile_segreto")                              # c'è già: non si rigenera
    finally:
        os.environ.pop("UNIPILE_WEBHOOK_SECRET", None)
        SG._DA_ARCHIVIO.pop("UNIPILE_WEBHOOK_SECRET", None)


def test_da_completare_del_salone(cliente, _ambiente):
    c, db, chi = cliente
    r = {x["chiave"]: x for x in K.elenco_salone(db, 1)["righe"]}
    assert r["email"]["fatto"] is False and r["email"]["dove"] == "posta"
    _collega(c, _ambiente, chi)
    r = {x["chiave"]: x for x in K.elenco_salone(db, 1)["righe"]}
    assert r["email"]["fatto"] is True
    db.execute("UPDATE studio_posta_collegamenti SET stato='errore' WHERE tipo='unipile'")
    r = {x["chiave"]: x for x in K.elenco_salone(db, 1)["righe"]}
    assert r["email"]["fatto"] is False and r["email"]["nota"] == "Da ricollegare"
    assert any(a["tipo"] == "email" for a in K.avvisi(db))


def test_pagina_ha_i_tasti():
    js = open(os.path.join(os.path.dirname(__file__), "..", "dealfinder", "web", "static", "scovo", "studio_posta.js")).read()
    assert "data-posta-email" in js and "Collega email" in js and "data-posta-invia" in js and "Sì, invia" in js
    assert "/api/studio/posta/unipile/collega" in js and "Rispondi per email" in js
    st = open(os.path.join(os.path.dirname(__file__), "..", "dealfinder", "web", "static", "scovo", "studio.js")).read()
    assert 'x.chiave === "email"' in st and "data-posta-email" in st


# ================================================================== 7. Unipile v2 (niente DSN, Service Key, webhook firmati)
import hashlib   # noqa: E402
import hmac      # noqa: E402
import time      # noqa: E402

V2 = "https://api.unipile.com"
SEG2 = "secret-dato-da-unipile-0123456789ab"
NOSTRO = "http://testserver/api/studio/posta/unipile/webhook"


@pytest.fixture()
def v2(monkeypatch, _ambiente):
    monkeypatch.delenv("UNIPILE_DSN")
    monkeypatch.delenv("UNIPILE_WEBHOOK_SECRET")
    monkeypatch.setenv("UNIPILE_API_KEY", "ab12.app_01kxyz.servicekeysegreta")
    return _ambiente


@pytest.mark.parametrize("chiave,dsn_,due,base", [("ab12.app_01k.xyz", "", True, V2), ("ab12.app_01k.xyz", "api9.unipile.com:13999", True, V2),
                                                  ("tokenv1", "", True, V2), ("tokenv1", "api9.unipile.com:13999", False, BASE),
                                                  ("tokenv1", "evil.example.com", False, None)])
def test_v1_o_v2(monkeypatch, chiave, dsn_, due, base):
    monkeypatch.setenv("UNIPILE_API_KEY", chiave)
    monkeypatch.setenv("UNIPILE_DSN", dsn_)
    assert U.v2() is due and U.base_api() == base and U.disponibile() is bool(base)


def _prepara_v2(h, acc="acc_wrc", ind="info@wrcauto.it"):
    h.su("GET", V2 + "/v2/webhooks/endpoints/", 200, {"object": "WebhookEndpoints", "data": [], "has_more": False})
    h.su("POST", V2 + "/v2/webhooks/endpoints/", 200, {"object": "WebhookEndpoint", "id": "we_1", "secret": SEG2, "url": NOSTRO,
                                                        "trigger_events": U.EVENTI_V2, "enabled": True})
    h.su("POST", V2 + "/v2/auth/link", 200, {"object": "HostedAuthLink", "link": "https://auth.unipile.com/sessione"})
    h.su("GET", V2 + f"/v2/accounts/{acc}", 200, {"object": "Account", "id": acc, "name": ind, "provider": "google", "status": "running"})
    h.su("GET", V2 + f"/v2/{acc}/folders", 200, {"data": [{"id": "f_in", "role": "INBOX"}, {"id": "f_sent", "role": "SENT"}]})


def _firmato(c, ev, seg=SEG2, t=None, firma=None):
    corpo = json.dumps(ev).encode()
    t = int(time.time()) if t is None else t
    v0 = hmac.new(seg.encode(), f"{t}.".encode() + corpo, hashlib.sha256).hexdigest()
    h = {"content-type": "application/json"}
    if firma is not False:
        h["unipile-signature"] = firma or f"t={t},v0={v0}"
    return c.post("/api/studio/posta/unipile/webhook", content=corpo, headers=h)


def _ev(tipo, acc="acc_wrc", **payload):
    return {"id": "evt_1", "type": tipo, "account_id": acc, "account_provider": "google", "created_at": "2026-12-14T09:00:00Z",
            "payload": payload}


def _collega_v2(c, h, chi, did=1, acc="acc_wrc", ind="info@wrcauto.it"):
    chi["id"] = did
    _prepara_v2(h, acc, ind)
    r = c.get("/api/studio/posta/unipile/collega")
    assert r.status_code == 200 and r.json()["url"] == "https://auth.unipile.com/sessione", r.text
    cl = json.loads(h.di("POST", "/v2/auth/link")[-1][3])
    r = _firmato(c, _ev("account.add", acc, account={"id": acc, "name": ind}, state=cl["state"]))
    assert r.status_code == 200 and r.json().get("in_attesa"), r.text
    r = c.get(f"/api/studio/posta/unipile/ritorno?account_id={acc}&provider=google&state={cl['state']}", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].endswith("#posta-email-ok"), r.headers
    return cl


def _mail_v2(eid="18c5f0a1b2", da="mario.rossi@gmail.com", cartella="f_in", acc="acc_wrc", testo="Buongiorno, posso portare la Golf "
             "domani alle 10 per il tagliando? Mario Rossi 333 1234567", **kw):
    e = {"object": "Email", "id": eid, "message_id": "<m1@gmail.com>", "thread_id": "th_1", "subject": "Tagliando Golf",
         "from": [{"email": da, "display_name": "Mario Rossi"}], "to": [{"email": "info@wrcauto.it"}], "body": "<p>" + testo + "</p>",
         "body_plain": testo, "date": datetime.now(timezone.utc).isoformat(), "attachments": [], "folders": [cartella], "is_unread": True}
    e.update(kw)
    return _ev("email.new", acc, folder_id=cartella, email=e)


def test_v2_collega_tutto_il_giro(cliente, v2):
    c, db, chi = cliente
    cl = _collega_v2(c, v2, chi)
    assert set(cl) == {"expires_on", "redirect_uri", "providers", "state"}                 # solo campi della v2
    assert cl["providers"] == ["google", "outlook", "imap"] and cl["redirect_uri"] == "http://testserver/api/studio/posta/unipile/ritorno"
    assert re.fullmatch(r"skovo\.1\.[A-Za-z0-9_\-]{20,64}\.[0-9a-f]{32}", cl["state"]) and cl["expires_on"].endswith("Z")
    assert all(x[1].startswith(V2 + "/v2/") and x[2]["X-API-KEY"].startswith("ab12.app_") for x in v2.chiamate)
    wh = json.loads(v2.di("POST", "/v2/webhooks/endpoints/")[0][3])
    assert wh == {"url": NOSTRO, "trigger_events": U.EVENTI_V2, "description": "skovo-posta"} and "email.new" in U.EVENTI_V2
    r = db.execute("SELECT * FROM studio_posta_collegamenti WHERE tipo='unipile'").fetchone()
    assert r["dealer_id"] == 1 and r["chiave"] == "acc_wrc" and r["indirizzo"] == "info@wrcauto.it"
    # il secret dato da Unipile è salvato cifrato (mai in chiaro, mai in os.environ) e si rilegge dopo un riavvio
    riga = db.execute("SELECT cifrato FROM studio_segreti WHERE nome='UNIPILE_V2_WEBHOOK'").fetchone()
    assert riga and SEG2 not in riga["cifrato"] and SEG2 not in json.dumps(dict(os.environ))
    U._WH.pop("seg2")
    assert U._segreto_v2() == SEG2


def test_v2_browser_prima_poi_evento_e_stato_falso(cliente, v2):
    c, db, chi = cliente
    _prepara_v2(v2)
    c.get("/api/studio/posta/unipile/collega")
    cl = json.loads(v2.di("POST", "/v2/auth/link")[-1][3])
    # un account.add con uno state non nostro (o di un altro salone) non collega niente
    _, did, nonce, sig = cl["state"].split(".")
    for falso in ("", "skovo.1.%s.%s" % (nonce, "0" * 32), f"skovo.2.{nonce}.{sig}"):
        r = _firmato(c, _ev("account.add", account={"id": "acc_wrc"}, state=falso))
        assert r.status_code == 200 and r.json().get("ignorato") == "stato"
    # il solo ritorno del browser con un account_id (anche di un altro) NON basta: serve l'evento firmato di Unipile
    r = c.get(f"/api/studio/posta/unipile/ritorno?account_id=acc_di_un_altro&provider=google&state={cl['state']}", follow_redirects=False)
    assert r.headers["location"].endswith("#posta-email-attesa")
    assert not db.execute("SELECT 1 FROM studio_posta_collegamenti WHERE tipo='unipile'").fetchone()
    assert _firmato(c, _ev("account.add", account={"id": "acc_wrc"}, state=cl["state"])).json().get("attivato")
    assert db.execute("SELECT chiave FROM studio_posta_collegamenti WHERE tipo='unipile'").fetchone()["chiave"] == "acc_wrc"
    # errore dal pannello di Unipile (error_type nella query): niente collegamento, si torna in Posta
    r = c.get("/api/studio/posta/unipile/ritorno?error_type=x&error_title=y", follow_redirects=False)
    assert r.headers["location"].endswith("#posta-email-errore")


@pytest.mark.parametrize("caso", ["senza", "sbagliata", "vecchia", "altro_segreto", "header_v1"])
def test_v2_firma_del_webhook(cliente, v2, caso):
    c, db, chi = cliente
    _collega_v2(c, v2, chi)
    ev = _mail_v2()
    if caso == "senza":
        r = _firmato(c, ev, firma=False)
    elif caso == "sbagliata":
        r = _firmato(c, ev, firma=f"t={int(time.time())},v0={'0' * 64}")
    elif caso == "vecchia":
        r = _firmato(c, ev, t=int(time.time()) - 3600)
    elif caso == "altro_segreto":
        r = _firmato(c, ev, seg="un-altro-segreto-0123456789")
    else:
        r = c.post("/api/studio/posta/unipile/webhook", json=ev, headers={"Unipile-Auth": U.segreto_webhook()})
    assert r.status_code == 401
    assert db.execute("SELECT count(*) AS n FROM studio_posta").fetchone()["n"] == 0


def test_v2_email_in_posta_e_scarti(cliente, v2, caplog):
    c, db, chi = cliente
    _collega_v2(c, v2, chi)
    caplog.set_level(logging.INFO, logger="studio")
    r = _firmato(c, _mail_v2())
    assert r.status_code == 200 and r.json()["ricevuto"], r.text
    p = db.execute("SELECT * FROM studio_posta").fetchone()
    assert p["dealer_id"] == 1 and p["id_esterno"] == "unipile:18c5f0a1b2" and p["mittente"] == "mario.rossi@gmail.com"
    assert p["categoria"] == "cliente_appuntamento" and p["bozza"]["testo"] and p["dati"]["unipile"]["email_id"] == "18c5f0a1b2"
    assert "mario" not in caplog.text.lower() and "golf" not in caplog.text.lower() and SEG2 not in caplog.text
    assert _firmato(c, _mail_v2()).json().get("doppione")
    # email.new arriva anche per le email inviate: cartella SENT, mittente = la casella, bounce e altri eventi -> niente
    assert _firmato(c, _mail_v2(eid="x2", cartella="f_sent")).json()["ignorato"] == "del_salone"
    assert _firmato(c, _mail_v2(eid="x3", da="INFO@wrcauto.it")).json()["ignorato"] == "del_salone"
    assert _firmato(c, _ev("email.new.bounce", email={"id": "x4"})).json()["ignorato"] == "evento"
    assert _firmato(c, _mail_v2(eid="x5", acc="acc_di_nessuno")).json()["ignorato"] == "account"
    assert db.execute("SELECT count(*) AS n FROM studio_posta").fetchone()["n"] == 1


def test_v2_corpo_e_allegati(cliente, v2):
    import base64
    c, db, chi = cliente
    _collega_v2(c, v2, chi)
    v2.su("GET", V2 + "/v2/acc_wrc/emails/e9", 200, {"object": "Email", "id": "e9", "subject": "Freni",
                                                     "body_plain": "Vorrei un preventivo per i freni della Panda AB123CD"})
    v2.su("GET", V2 + "/v2/acc_wrc/emails/e9/attachments/a2", 200, base64.b64encode(b"%PDF-1.4 finto"))
    att = [{"object": "Attachment", "id": "a1", "type": "file", "filename": "nota.txt", "mimetype": "text/plain", "file_size": 4,
            "is_inline": False, "content": base64.b64encode(b"ciao").decode()},
           {"object": "Attachment", "id": "a2", "type": "file", "filename": "libretto.pdf", "mimetype": "application/pdf",
            "file_size": 14, "is_inline": False},
           {"object": "Attachment", "id": "a3", "type": "img", "mimetype": "image/png", "file_size": 9, "is_inline": True}]
    assert _firmato(c, _mail_v2(eid="e9", body="", body_plain="", attachments=att)).status_code == 200
    p = db.execute("SELECT * FROM studio_posta").fetchone()
    assert "Panda" in p["testo"] and [a["nome"] for a in p["allegati"]] == ["nota.txt", "libretto.pdf"]
    assert p["allegati"][0]["letto"] and v2.di("GET", "/attachments/a2") and not v2.di("GET", "/attachments/a1")


def test_v2_invio_dopo_il_si(cliente, v2):
    c, db, chi = cliente
    _collega_v2(c, v2, chi)
    _firmato(c, _mail_v2())
    m = c.get("/api/studio/posta?stato=nuovo").json()["messaggi"][0]
    assert m["puo_inviare"]
    v2.su("POST", V2 + "/v2/acc_wrc/emails/send", 200, {"object": "EmailSent", "id": "inviata_77", "message_id": "<r@wrc>"})
    aid = c.post(f"/api/studio/posta/{m['id']}/invia", json={"testo": "Va bene domani alle 10.\nWRC Auto"}).json()["azione_id"]
    assert not v2.di("POST", "/emails/send")                                          # preparato, NON mandato
    r = c.post(f"/api/studio/azioni/{aid}/conferma", json={}).json()
    assert r["ok"] and "stesso filo" in r["risposta"], r
    (_m, url, h, corpo), = v2.di("POST", "/emails/send")
    assert url == V2 + "/v2/acc_wrc/emails/send" and h["content-type"] == "application/json"
    assert json.loads(corpo) == {"to": [{"email": "mario.rossi@gmail.com", "display_name": "Mario Rossi"}],
                                 "subject": "Re: Tagliando Golf", "html": "<div>Va bene domani alle 10.<br>WRC Auto</div>",
                                 "plain_text": "Va bene domani alle 10.\nWRC Auto", "reply_to_provider_id": "18c5f0a1b2"}
    assert db.execute("SELECT stato, esterno_id FROM studio_posta_invii").fetchone() == {"stato": "inviato", "esterno_id": "inviata_77"}
    # di nuovo: niente parte due volte; e la copia della NOSTRA email che Unipile ci rimanda non diventa una richiesta
    assert c.post(f"/api/studio/posta/{m['id']}/invia", json={}).status_code == 400 and len(v2.di("POST", "/emails/send")) == 1
    assert _firmato(c, _mail_v2(eid="inviata_77", da="qualcuno@example.it", cartella="f_altro")).json()["ignorato"] == "del_salone"
    # senza il sì non parte niente nemmeno nella v2
    assert U._st_invia(db, {"id": 1}, {"id": m["id"], "testo": "x"})["gia_inviata"]
    _firmato(c, _mail_v2(eid="e2", da="luca.bianchi@libero.it"))
    m2 = [x for x in c.get("/api/studio/posta?stato=nuovo").json()["messaggi"] if x["mittente"] == "luca.bianchi@libero.it"][0]
    assert U._st_invia(db, {"id": 1}, {"id": m2["id"], "testo": "x"})["ok"] is False and len(v2.di("POST", "/emails/send")) == 1


def test_v2_account_scollegato_e_scollega(cliente, v2):
    c, db, chi = cliente
    _collega_v2(c, v2, chi)
    assert _firmato(c, _ev("account.status.disconnected")).json()["stato_account"]
    assert db.execute("SELECT stato FROM studio_posta_collegamenti WHERE tipo='unipile'").fetchone()["stato"] == "errore"
    c.get("/api/studio/posta/unipile/collega")                                         # ricollega: account_id al posto dei providers
    cl = json.loads(v2.di("POST", "/v2/auth/link")[-1][3])
    assert cl["account_id"] == "acc_wrc" and "providers" not in cl
    _firmato(c, _ev("account.reconnect", account={"id": "acc_wrc"}, state=cl["state"]))
    c.get(f"/api/studio/posta/unipile/ritorno?account_id=acc_wrc&state={cl['state']}", follow_redirects=False)
    assert db.execute("SELECT stato FROM studio_posta_collegamenti WHERE tipo='unipile'").fetchone()["stato"] == "attivo"
    v2.su("DELETE", V2 + "/v2/accounts/acc_wrc", 200, {"success": True})
    assert c.post("/api/studio/posta/scollega", json={"tipo": "unipile", "cancella": True}).json()["revocato"] is True
    assert v2.di("DELETE", "/v2/accounts/acc_wrc") and not db.execute("SELECT 1 FROM studio_posta_collegamenti").fetchone()


def test_v2_prova_service_key(cliente, v2, monkeypatch):
    monkeypatch.setenv("PUBLIC_URL", "https://scovo.example.it")
    nostro = "https://scovo.example.it/api/studio/posta/unipile/webhook"
    K._ULTIMA.pop("unipile", None)
    v2.su("GET", V2 + "/v2/accounts/", 200, {"object": "Accounts", "data": [], "has_more": False})
    v2.su("GET", V2 + "/v2/webhooks/endpoints/", 200, {"data": [
        {"id": "we_vecchio", "url": nostro, "trigger_events": ["email.new"], "secret": "vecchio", "enabled": True},
        {"id": "we_di_altri", "url": "https://altro.example.com/hook", "trigger_events": ["message.new"], "secret": "x"}]})
    v2.su("POST", V2 + "/v2/webhooks/endpoints/", 200, {"id": "we_2", "secret": SEG2})
    out = K.prova("unipile")
    assert out["ok"] and "registrato ora" in out["frase"] and "v2" in out["frase"], out
    assert SEG2 not in json.dumps(out) and "servicekeysegreta" not in json.dumps(out)
    assert v2.di("GET", "/v2/accounts/?limit=1") and v2.di("DELETE", "we_vecchio") and not v2.di("DELETE", "we_di_altri")
    assert U._segreto_v2() == SEG2
    # la volta dopo l'endpoint c'è già con tutti gli eventi: si riprende il suo secret, niente da creare
    v2.su("GET", V2 + "/v2/webhooks/endpoints/", 200, {"data": [{"id": "we_2", "url": nostro, "trigger_events": U.EVENTI_V2,
                                                                 "secret": "secret-ruotato-da-unipile-xyz", "enabled": True}]})
    K._ULTIMA.pop("unipile", None)
    n = len(v2.di("POST", "/v2/webhooks/endpoints/"))
    assert "già a posto" in K.prova("unipile")["frase"] and len(v2.di("POST", "/v2/webhooks/endpoints/")) == n
    assert U._segreto_v2() == "secret-ruotato-da-unipile-xyz"


@pytest.mark.parametrize("dove,stato", [("elenco", 403), ("elenco", 401), ("crea", 403)])
def test_v2_prova_con_account_key(cliente, v2, monkeypatch, dove, stato):
    """Una Account key legge le caselle ma non gestisce i webhook: la prova dice di creare una Service Key."""
    monkeypatch.setenv("PUBLIC_URL", "https://scovo.example.it")
    K._ULTIMA.pop("unipile", None)
    v2.su("GET", V2 + "/v2/accounts/", 200, {"data": []})
    if dove == "elenco":
        v2.su("GET", V2 + "/v2/webhooks/endpoints/", stato, {"type": "api/forbidden"})
    else:
        v2.su("GET", V2 + "/v2/webhooks/endpoints/", 200, {"data": []})
        v2.su("POST", V2 + "/v2/webhooks/endpoints/", stato, {"type": "api/forbidden"})
    out = K.prova("unipile")
    assert out["ok"] is False and "Account key" in out["frase"] and "Service Key" in out["frase"], out


def test_v2_prova_chiave_rifiutata(v2, monkeypatch):
    monkeypatch.setenv("PUBLIC_URL", "https://scovo.example.it")
    K._ULTIMA.pop("unipile", None)
    v2.su("GET", V2 + "/v2/accounts/", 401, {"type": "api/expired_authorization"})
    out = K.prova("unipile")
    assert out["ok"] is False and "Service Key" in out["frase"] and not v2.di("GET", "/webhooks/")
