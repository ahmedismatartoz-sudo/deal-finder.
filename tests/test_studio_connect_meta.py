"""14/12: messaggi privati di Instagram e Messenger con le API ufficiali di Meta (studio_connect_meta).

Postgres vero dei test con psycopg 3 (Connect usa transazioni vere), Meta finto (niente rete). Si prova: il webhook
(verifica del Verify Token, firma X-Hub-Signature-256), i messaggi nella Inbox Connect (Messenger e Instagram, niente
echi, doppioni riconosciuti, Pagina sconosciuta ignorata), il collegamento che usa solo i permessi davvero concessi, le
risposte col sì entro le 24 ore di Meta, e che token e id dei clienti non finiscono nei log.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder.web import studio_connect as C
from dealfinder.web import studio_connect_meta as MD
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_social as S
from tests.test_studio_whatsapp_unipile import _connetti, _dsn

SEG = "segreto-app-meta-dei-test"
PAGINA, IG, PSID, IGSID = "1111111111", "17841400000000000", "2222222222", "3333333333"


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


@pytest.fixture
def h(monkeypatch):
    monkeypatch.setenv("POSTA_CHIAVE", "chiave-di-cifratura-dei-test-1234567890")
    monkeypatch.setenv("SECRET_KEY", "chiave-segreta-dei-test-meta-0123456789")
    monkeypatch.setenv("META_APP_ID", "123")
    monkeypatch.setenv("META_APP_SECRET", SEG)
    x = HttpFinto()
    x.su("GET", "/me/permissions", 200, {"data": [{"permission": p, "status": "granted"} for p in
                                                   ("pages_messaging", "instagram_manage_messages", "pages_manage_metadata",
                                                    "pages_show_list")]})
    x.su("POST", f"/{PAGINA}/subscribed_apps", 200, {"success": True})
    x.su("POST", f"/{PAGINA}/messages", 200, {"recipient_id": PSID, "message_id": "m_risposta"})
    monkeypatch.setattr(S, "HTTP", x)
    monkeypatch.setattr(MD, "_notifica", lambda *a: None)
    return x


@pytest.fixture
def conn(h):
    if not _dsn():
        pytest.skip("Postgres dei test non disponibile")
    with _connetti() as c:
        for t in ("studio_connect_uscite", "studio_connect_visite", "studio_connect_eventi", "studio_connect_chat",
                  "studio_connect_account"):
            c.execute(f"DELETE FROM {t}")
        yield c


PAG = {"id": PAGINA, "name": "WRC Auto", "access_token": "token-pagina-segreto",
       "instagram_business_account": {"id": IG, "username": "wrcauto"}}


def _collega(conn, did=1):
    return MD.dopo_collegamento(conn, did, "token-utente", PAG)


def _ev(obj, entry_id, sender, mid, testo="Buongiorno, la Golf c'è ancora?", **m):
    return {"object": obj, "entry": [{"id": entry_id, "time": 1, "messaging": [
        {"sender": {"id": sender}, "recipient": {"id": entry_id}, "timestamp": 1, "message": {"mid": mid, "text": testo, **m}}]}]}


def test_collegamento_con_i_permessi_concessi(conn, h):
    out = _collega(conn)
    assert out == {"messaggi": True, "canali": ["facebook", "instagram"]}
    r = conn.execute("SELECT canale, remoto, nome, permessi, credenziali FROM studio_connect_account ORDER BY canale").fetchall()
    assert [(x["canale"], x["remoto"], x["nome"]) for x in r] == [("facebook", PAGINA, "WRC Auto"), ("instagram", IG, "@wrcauto")]
    assert all("token-pagina-segreto" not in x["credenziali"] and set(x["permessi"]) == {"lettura", "risposta"} for x in r)
    assert any(f"/{PAGINA}/subscribed_apps" in c[1] and b"subscribed_fields=messages" in (c[3] or b"") for c in h.chiamate)
    # senza permessi dei messaggi: niente profili, la pubblicazione resta com'era
    h.su("GET", "/me/permissions", 200, {"data": [{"permission": "pages_show_list", "status": "granted"},
                                                  {"permission": "pages_messaging", "status": "declined"}]})
    assert MD.dopo_collegamento(conn, 2, "token-utente", PAG) == {"messaggi": False, "motivo": "permessi"}
    assert not conn.execute("SELECT 1 FROM studio_connect_account WHERE dealer_id=2").fetchone()


def test_scope_della_pubblicazione_chiede_anche_i_messaggi():
    for p in ("pages_messaging", "instagram_manage_messages", "pages_manage_metadata", "instagram_content_publish"):
        assert p in S.META_SCOPE.split(",")


def test_webhook_verifica_e_firma(conn, h, monkeypatch):
    app = Starlette(routes=MD.ROTTE)
    monkeypatch.setattr("dealfinder.web.studio_posta._app", lambda: type("A", (), {"connect": staticmethod(_connetti)}))
    with TestClient(app) as c:
        ok = c.get(MD.PERCORSO, params={"hub.mode": "subscribe", "hub.verify_token": MD.verify_token(), "hub.challenge": "4242"})
        assert ok.status_code == 200 and ok.text == "4242"
        assert c.get(MD.PERCORSO, params={"hub.mode": "subscribe", "hub.verify_token": "sbagliato", "hub.challenge": "1"}).status_code == 403
        _collega(conn)
        corpo = json.dumps(_ev("page", PAGINA, PSID, "mid.1")).encode()
        firma = "sha256=" + hmac.new(SEG.encode(), corpo, hashlib.sha256).hexdigest()
        assert c.post(MD.PERCORSO, content=corpo, headers={"x-hub-signature-256": "sha256=" + "0" * 64}).status_code == 401
        assert c.post(MD.PERCORSO, content=corpo).status_code == 401
        r = c.post(MD.PERCORSO, content=corpo, headers={"x-hub-signature-256": firma})
        assert r.status_code == 200 and r.json()["ricevuti"] == 1
        r = c.post(MD.PERCORSO, content=corpo, headers={"x-hub-signature-256": firma})          # Meta riprova
        assert r.json()["doppioni"] == 1
    assert len(C.inbox(conn, 1, {})["conversazioni"]) == 1


def test_messaggi_in_arrivo(conn, h, caplog):
    caplog.set_level(logging.INFO, logger="studio")
    _collega(conn)
    assert MD.elabora(conn, _ev("instagram", IG, IGSID, "ig.1"))["ricevuti"] == 1
    assert MD.elabora(conn, _ev("page", PAGINA, PSID, "fb.1"))["ricevuti"] == 1
    assert MD.elabora(conn, _ev("instagram", IG, IGSID, "ig.2", is_echo=True))["ignorati"] == 1          # nostro eco
    assert MD.elabora(conn, _ev("page", "9999999999", PSID, "fb.2"))["ignorati"] == 1                   # Pagina di nessuno
    assert MD.elabora(conn, _ev("page", PAGINA, PSID, "fb.3", testo="", attachments=[{"type": "image"}]))["ricevuti"] == 1
    assert MD.elabora(conn, {"object": "whatsapp_business_account", "entry": []})["ignorati"] == 1
    vista = C.messaggi(conn, {"id": 1}, {})
    assert sorted(vista["canali_collegati"]) == ["Instagram", "Messenger"]
    assert {x["canale"] for x in vista["conversazioni"]} == {"Instagram", "Messenger"}
    assert PSID not in json.dumps(vista) and IGSID not in json.dumps(vista)
    assert PSID not in caplog.text and "token-pagina-segreto" not in caplog.text
    assert C.messaggi(conn, {"id": 2}, {})["conversazioni"] == []


def test_risposta_col_si_entro_24_ore(conn, h):
    _collega(conn)
    MD.elabora(conn, _ev("instagram", IG, IGSID, "ig.1"))
    cid = C.messaggi(conn, {"id": 1}, {"canale": "instagram"})["conversazioni"][0]["conversazione_id"]
    a, frase, _m = C.prepara_risposta(conn, 1, {"conversazione_id": cid, "testo": "Sì, è disponibile: passi quando vuole"})
    assert "su Instagram" in frase
    out = C.rispondi(conn, {"id": 1}, a)
    assert out["ok"], out
    metodo, url, testa, dati = [c for c in h.chiamate if c[1].endswith(f"/{PAGINA}/messages")][-1]
    assert testa["Authorization"] == "Bearer token-pagina-segreto"
    assert json.loads(dati) == {"recipient": {"id": IGSID}, "message": {"text": "Sì, è disponibile: passi quando vuole"},
                                "messaging_type": "RESPONSE"}
    # oltre le 24 ore dall'ultimo messaggio del cliente Meta non permette di rispondere: lo dice, non manda
    conn.execute("UPDATE studio_connect_eventi SET creato = now() - interval '25 hours'")
    n = len(h.chiamate)
    a2, _f, _m = C.prepara_risposta(conn, 1, {"conversazione_id": cid, "testo": "Ci sente?"})
    out = C.rispondi(conn, {"id": 1}, a2)
    assert not out["ok"] and "24 ore" in out["frase"] and len(h.chiamate) == n
    # Instagram: testo troppo lungo
    conn.execute("UPDATE studio_connect_eventi SET creato = now()")
    a3, _f, _m = C.prepara_risposta(conn, 1, {"conversazione_id": cid, "testo": "è" * 600})
    assert "più corto" in C.rispondi(conn, {"id": 1}, a3)["frase"]
    # permessi tolti da Meta: frase chiara
    h.su("POST", f"/{PAGINA}/messages", 403, {"error": {"code": 200, "message": "no"}})
    a4, _f, _m = C.prepara_risposta(conn, 1, {"conversazione_id": cid, "testo": "Ok"})
    assert "ricollegalo" in C.rispondi(conn, {"id": 1}, a4)["frase"]


def test_verify_token_stabile_e_nei_collegamenti():
    t = MD.verify_token()
    assert len(t) == 32 and t == MD.verify_token()
    from dealfinder.web import studio_collegamenti as K
    assert K._riempi("{meta_verify}") == t
    meta = next(c for c in K.CATALOGO if c["id"] == "meta")
    assert any(t in p and "/api/studio/meta/webhook" in p for p in K.scheda(meta)["passi"])


def test_jarvis_propone_orari_e_fissa_la_visita(conn, h, monkeypatch):
    """Orari liberi SOLO dagli orari del salone; fissare = agenda + promemoria, conferma al cliente solo come bozza."""
    from datetime import datetime, timedelta
    from dealfinder.web import studio_connect_vendite as V
    from dealfinder.web import studio_moduli as M
    adesso = datetime(2026, 12, 14, 8, 0, tzinfo=D.ROMA)                     # lunedì
    monkeypatch.setattr(D, "ora", lambda: adesso)
    conn.execute("DELETE FROM studio_agenda WHERE dealer_id=1")
    conn.execute("INSERT INTO studio_impostazioni (dealer_id) VALUES (1) ON CONFLICT (dealer_id) DO NOTHING")
    conn.execute("UPDATE studio_impostazioni SET orari=%s WHERE dealer_id=1",
                 (json.dumps({"apre": "09:00", "chiude": "12:00", "giorni": [1, 2, 3, 4, 5]}),))
    aid = conn.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, prezzo, stato) VALUES (1, 'Volkswagen', "
                       "'Golf', 15900, 'disponibile') RETURNING id").fetchone()["id"]
    _collega(conn)
    MD.elabora(conn, _ev("instagram", IG, IGSID, "ig.v1", "Posso vedere la Golf domani mattina?"))
    cid = C.messaggi(conn, {"id": 1}, {})["conversazioni"][0]["conversazione_id"]
    orari = V.t_orari(conn, {"id": 1}, {"giorni": 2})["orari"]
    assert orari and len(orari) <= 8 and all("09:" in o["valore"] or "10:" in o["valore"] or "11:" in o["valore"] for o in orari)
    scelto = orari[0]["valore"]
    with pytest.raises(D.Errore, match="nome del cliente"):
        V.prepara_visita(conn, 1, {"conversazione_id": cid, "auto_id": aid, "quando": scelto})
    with pytest.raises(D.Errore):
        V.prepara_visita(conn, 1, {"conversazione_id": cid, "auto_id": aid, "quando": "2026-12-14 20:00", "nome_cliente": "Mario"})
    a, frase, _m = V.prepara_visita(conn, 1, {"conversazione_id": cid, "auto_id": aid, "quando": scelto, "nome_cliente": "Mario"})
    assert "Golf" in frase and "Mario" in frase and "Instagram" in frase
    out = V.t_fissa(conn, {"id": 1}, a)
    assert out["ok"] and conn.execute("SELECT count(*) AS n FROM studio_agenda WHERE dealer_id=1 AND tipo='vendita'").fetchone()["n"] == 1
    assert V.t_fissa(conn, {"id": 1}, a)["agenda_id"] == out["agenda_id"]       # ripetuto: la stessa visita
    assert conn.execute("SELECT 1 FROM studio_connect_chat WHERE id=%s AND cliente_id IS NOT NULL", (cid,)).fetchone()
    assert scelto not in [o["valore"] for o in V.t_orari(conn, {"id": 1}, {"giorni": 2})["orari"]]   # ora occupato
    # la conferma al cliente resta una bozza: niente partito verso Meta
    assert not [c for c in h.chiamate if c[1].endswith("/messages")]
    assert {"orari_visita", "fissa_visita"} <= set(M.gestori()) and "fissa_visita" in M.prepara()
