"""Ondata 4, area "semplice" (13/12): collegamenti semplici e sicuri, estensione per lo Store, Jarvis senza estensione.

1. archivio cifrato (studio_segreti): AES-GCM con sottochiave HKDF dedicata, nome come dato associato, MAI un valore in
   risposte/log/registro, solo admin con password ripetuta da meno di 15 minuti, precedenza Render > archivio,
   genera (posta, VAPID), sposta, scollega, rotazione della chiave madre;
2. procedura guidata «Collega tutto» (A una volta per Skovo / B per ogni salone), permessi in una riga, Jarvis admin,
   «Fai spazio» (variabili che nessun codice usa), avvisi (chiave rotta, banca in scadenza);
3. pagina /estensione (4 passi, «Aggiungi a Chrome» con ESTENSIONE_STORE_URL, rilevamento), /privacy-estensione;
4. zip per il Chrome Web Store (verifica_store), immagini e testi della scheda, guida in docs;
5. Jarvis nel browser senza estensione: niente compito, tasto «Installa l'estensione»; 20 s -> «Non trovo l'estensione».
Niente rete, niente chiavi vere. Postgres vero (tests/pg_vero) e Playwright: se mancano, quei test saltano.
"""
from __future__ import annotations

import io
import json
import logging
import os
import re
import zipfile
from pathlib import Path

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder.web import app as A
from dealfinder.web import studio_browser as B
from dealfinder.web import studio_collegamenti as K
from dealfinder.web import studio_segreti as SG

RADICE = Path(__file__).resolve().parent.parent
STATICO = RADICE / "dealfinder/web/static"
SCREEN = Path("/tmp/claude-0/-home-claude/2b3941a8-afca-589e-82ac-250cc5efc30e/scratchpad/comodo")
SEGRETO = "SEGRETOsemplice9q8w7e6r5t4y"
TUTTE = sorted(SG.permessi() | {"SEGRETI_CHIAVE_MADRE", "SEGRETI_CHIAVE_MADRE_VECCHIA", "ESTENSIONE_STORE_URL",
                                "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "ANTHROPIC_API_KEY", "ADMIN_EMAIL"})


@pytest.fixture(autouse=True)
def pulito(monkeypatch):
    for n in TUTTE:
        monkeypatch.delenv(n, raising=False)
    monkeypatch.setenv("SECRET_KEY", "chiave-di-prova-del-sito-semplice")
    monkeypatch.setattr(SG, "_DA_ARCHIVIO", {})
    monkeypatch.setattr(SG, "_TENTATIVI", {})
    monkeypatch.setattr(SG, "_STATO", {"letto": 0.0, "illeggibili": [], "kid_diverso": False})
    monkeypatch.setattr(K, "_PROVE", {})
    monkeypatch.setattr(K, "_ULTIMA", {})
    monkeypatch.setattr(K, "_AVVISI", {"mandati": set(), "ultimo_giro": 0.0})
    monkeypatch.setattr(K, "HTTP", lambda *a, **k: (0, b"", {}))
    from dealfinder.web import studio_notifiche as N
    monkeypatch.setattr(N, "_vapid_cache", {})
    yield
    for n in list(SG._DA_ARCHIVIO):
        os.environ.pop(n, None)


# ================================================================== Postgres vero
_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_ondata4_semplice")
        if db is not None:
            try:
                from tests.test_studio_q6 import _conn_veloce
                db = _conn_veloce(db)
            except Exception:
                pass
            from dealfinder.web.auth import hash_password
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, password_hash TEXT, "
                       "permessi TEXT[] DEFAULT '{auto}')")
            db.execute("INSERT INTO dealers (name, email, password_hash) VALUES ('Skovo', 'admin@example.it', %s), "
                       "('WRC Auto', 'wrc@example.it', %s)", (hash_password("parola-giusta-1"), hash_password("altra")))
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)
        _PG["db"] = db
    return _PG["db"]


@pytest.fixture
def db():
    d = _db()
    if d is None:
        pytest.skip("Postgres vero non disponibile")
    for t in ("studio_segreti", "studio_segreti_registro", "studio_conti_banca", "studio_social_account",
              "studio_posta_collegamenti", "gestionale_estensione"):
        try:
            d.execute(f"DELETE FROM {t}")
        except Exception:
            pass
    return d


ADMIN = {"id": 1, "role": "admin", "sid": "s1", "name": "Skovo"}


def _tutto_il_db(db) -> str:
    righe = db.execute("SELECT * FROM studio_segreti").fetchall() + db.execute("SELECT * FROM studio_segreti_registro").fetchall()
    return json.dumps(righe, default=str)


# ================================================================== 1. cifratura
def test_cifra_e_decifra():
    b = SG.cifra("GEMINI_API_KEY", SEGRETO)
    assert SEGRETO not in b and SG.decifra("GEMINI_API_KEY", b) == SEGRETO


def test_due_cifrature_diverse_nonce_nuovo():
    assert SG.cifra("GEMINI_API_KEY", SEGRETO) != SG.cifra("GEMINI_API_KEY", SEGRETO)


def test_nome_come_dato_associato():
    """Una riga copiata sotto un altro nome non si decifra (scambio di righe nel database)."""
    b = SG.cifra("GEMINI_API_KEY", SEGRETO)
    assert SG.decifra("META_APP_SECRET", b) is None


def test_chiave_sbagliata_niente(monkeypatch):
    b = SG.cifra("GEMINI_API_KEY", SEGRETO)
    monkeypatch.setenv("SECRET_KEY", "un-altra-chiave")
    assert SG.decifra("GEMINI_API_KEY", b) is None


def test_blob_rovinato_niente():
    assert SG.decifra("GEMINI_API_KEY", "non-base64!!") is None and SG.decifra("GEMINI_API_KEY", "QUJD") is None


def test_sottochiave_dedicata_hkdf():
    import hashlib
    madre = os.environ["SECRET_KEY"].encode()
    k = SG.chiave_cifra()
    assert len(k) == 32 and k != madre[:32] and k != hashlib.sha256(madre).digest()
    assert k != SG._chiave_conferma()                       # cifratura e ricevute: sottochiavi diverse


def test_madre_dedicata_cambia_la_sottochiave(monkeypatch):
    k1, kid1 = SG.chiave_cifra(), SG.kid()
    monkeypatch.setenv("SEGRETI_CHIAVE_MADRE", "madre-dedicata-lunga-0123456789-abcdefghij")
    assert SG.chiave_cifra() != k1 and SG.kid() != kid1


def test_kid_non_e_la_chiave():
    k = SG.chiave_cifra()
    assert SG.kid() not in k.hex() and len(SG.kid()) == 12


# ================================================================== 2. nomi e valori ammessi
@pytest.mark.parametrize("nome", ["SECRET_KEY", "DATABASE_URL", "ANTHROPIC_API_KEY", "PUBLIC_URL", "GOOGLE_CLIENT_SECRET",
                                  "SEGRETI_CHIAVE_MADRE", "PATH", "LD_PRELOAD", "PYTHONPATH", "STRIPE_SECRET_KEY", "", None])
def test_nomi_vietati(nome):
    with pytest.raises(SG.Errore):
        SG.nome_valido(nome)


@pytest.mark.parametrize("nome", ["GEMINI_API_KEY", "META_APP_SECRET", "POSTA_CHIAVE", "STUDIO_VAPID_PRIVATE",
                                  "ENABLEBANKING_PRIVATE_KEY", "ESTENSIONE_STORE_URL", "BIRD_WEBHOOK_SECRET"])
def test_nomi_ammessi(nome):
    assert SG.nome_valido(nome) == nome


@pytest.mark.parametrize("valore", ["", "   ", "riga\nnuova", "tab\tqui", "x" * 13000, 123, None, "nul\x00"])
def test_valori_rifiutati(valore):
    with pytest.raises(SG.Errore):
        SG.valore_valido("GEMINI_API_KEY", valore)


def test_pem_con_a_capo_ammesso():
    pem = "-----BEGIN PRIVATE KEY-----\r\nABCDEF\r\n-----END PRIVATE KEY-----\r\n"
    assert SG.valore_valido("ENABLEBANKING_PRIVATE_KEY", pem) == pem.strip().replace("\r\n", "\n")


@pytest.mark.parametrize("url,ok", [("https://chromewebstore.google.com/detail/skovo/abcdefghijklmnop", True),
                                    ("https://chrome.google.com/webstore/detail/abc", True),
                                    ("javascript:alert(1)", False), ("http://chromewebstore.google.com/detail/x", False),
                                    ("https://evil.example/chromewebstore.google.com/", False)])
def test_link_dello_store(url, ok):
    if ok:
        assert SG.valore_valido("ESTENSIONE_STORE_URL", url) == url
    else:
        with pytest.raises(SG.Errore):
            SG.valore_valido("ESTENSIONE_STORE_URL", url)


# ================================================================== 3. archivio con il database vero
def test_salva_cifra_nel_database_e_mette_in_ambiente(db, caplog):
    caplog.set_level(logging.DEBUG)
    out = SG.salva(db, ADMIN, "GEMINI_API_KEY", SEGRETO)
    assert SEGRETO not in json.dumps(out) and out["fonte"] == "archivio"
    assert os.environ["GEMINI_API_KEY"] == SEGRETO
    assert SEGRETO not in _tutto_il_db(db) and SEGRETO not in caplog.text
    reg = SG.registro(db)
    assert reg[0]["azione"] == "salva" and reg[0]["nome"] == "GEMINI_API_KEY" and reg[0]["chi"] == 1


def test_sostituisci_e_scollega(db):
    SG.salva(db, ADMIN, "GEMINI_API_KEY", SEGRETO)
    out = SG.salva(db, ADMIN, "GEMINI_API_KEY", SEGRETO + "2")
    assert out["sostituita"] and os.environ["GEMINI_API_KEY"] == SEGRETO + "2"
    out = SG.togli(db, ADMIN, "GEMINI_API_KEY")
    assert out["tolta"] and "GEMINI_API_KEY" not in os.environ
    assert [r["azione"] for r in SG.registro(db)][:3] == ["togli", "sostituisci", "salva"]


def test_render_vince_sempre(db, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "valore-di-render-123456")
    out = SG.salva(db, ADMIN, "GEMINI_API_KEY", SEGRETO)
    assert os.environ["GEMINI_API_KEY"] == "valore-di-render-123456" and out["fonte"] == "render" and "Render" in out["nota"]
    SG.togli(db, ADMIN, "GEMINI_API_KEY")
    assert os.environ["GEMINI_API_KEY"] == "valore-di-render-123456"          # scollegare l'archivio non tocca Render


def test_applica_dal_database(db, monkeypatch):
    db.execute("INSERT INTO studio_segreti (nome, cifrato, kid) VALUES (%s, %s, %s), (%s, %s, %s)",
               ("CARTESIA_API_KEY", SG.cifra("CARTESIA_API_KEY", SEGRETO), SG.kid(),
                "BIRD_API_KEY", SG.cifra("BIRD_API_KEY", "bk_dal_db_123"), SG.kid()))
    monkeypatch.setenv("BIRD_API_KEY", "bk_di_render_999")
    out = SG.applica(db)
    assert out == {"messi": 1, "illeggibili": []}
    assert os.environ["CARTESIA_API_KEY"] == SEGRETO and os.environ["BIRD_API_KEY"] == "bk_di_render_999"
    assert SG.fonte("CARTESIA_API_KEY") == "archivio" and SG.fonte("BIRD_API_KEY") == "render"
    db.execute("DELETE FROM studio_segreti WHERE nome='CARTESIA_API_KEY'")
    SG.applica(db)
    assert "CARTESIA_API_KEY" not in os.environ                                # cancellata da un altro processo


def test_applica_ignora_nomi_non_ammessi(db):
    db.execute("INSERT INTO studio_segreti (nome, cifrato, kid) VALUES (%s, %s, %s)",
               ("LD_PRELOAD", SG.cifra("LD_PRELOAD", "/tmp/x.so"), SG.kid()))
    SG.applica(db)
    assert "LD_PRELOAD" not in os.environ or os.environ.get("LD_PRELOAD") != "/tmp/x.so"


def test_madre_cambiata_illeggibile_senza_valori_nel_log(db, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    SG.salva(db, ADMIN, "GEMINI_API_KEY", SEGRETO)
    os.environ.pop("GEMINI_API_KEY")
    SG._DA_ARCHIVIO.clear()
    monkeypatch.setenv("SECRET_KEY", "chiave-cambiata")
    out = SG.applica(db)
    assert out["illeggibili"] == ["GEMINI_API_KEY"] and "GEMINI_API_KEY" not in os.environ
    assert SEGRETO not in caplog.text and "GEMINI_API_KEY" in caplog.text
    assert SG.elenco(db)["illeggibili"] == ["GEMINI_API_KEY"]
    assert any(a["tipo"] == "archivio" for a in K.avvisi())


def test_rotazione_della_madre(db, monkeypatch):
    SG.salva(db, ADMIN, "META_APP_SECRET", SEGRETO)
    monkeypatch.setenv("SEGRETI_CHIAVE_MADRE_VECCHIA", os.environ["SECRET_KEY"])
    monkeypatch.setenv("SEGRETI_CHIAVE_MADRE", "madre-nuova-dedicata-0123456789-0123456789")
    out = SG.ruota(db)
    assert out == {"ricifrate": 1, "illeggibili": []}
    r = db.execute("SELECT cifrato, kid FROM studio_segreti WHERE nome='META_APP_SECRET'").fetchone()
    assert SG.decifra("META_APP_SECRET", r["cifrato"]) == SEGRETO and r["kid"] == SG.kid()
    assert SG.registro(db)[0]["azione"] == "ruota"


def test_ruota_senza_vecchia_rifiuta(db):
    with pytest.raises(SG.Errore):
        SG.ruota(db)


def test_genera_posta_chiave_mai_mostrata(db, caplog):
    caplog.set_level(logging.DEBUG)
    out = SG.genera(db, ADMIN, "posta_chiave")
    v = os.environ["POSTA_CHIAVE"]
    assert len(v) >= 40 and v not in json.dumps(out) and out["salvate"] == ["POSTA_CHIAVE"]
    assert v not in _tutto_il_db(db) and v not in caplog.text
    from dealfinder.web import studio_posta as P
    assert P.Cifra.togli(P.Cifra.metti({"a": 1})) == {"a": 1}              # la posta ora cifra davvero


def test_genera_vapid_solo_la_pubblica(db):
    out = SG.genera(db, ADMIN, "vapid")
    priv = os.environ["STUDIO_VAPID_PRIVATE"]
    assert priv not in json.dumps(out) and out["pubblica"] == os.environ["STUDIO_VAPID_PUBLIC"]
    assert K.prova_vapid()["ok"]


def test_genera_non_rigenera(db, monkeypatch):
    monkeypatch.setenv("POSTA_CHIAVE", "x" * 48)
    with pytest.raises(SG.Errore, match="non rigenerarle"):
        SG.genera(db, ADMIN, "posta_chiave")


def test_genera_cosa_sconosciuta(db):
    with pytest.raises(SG.Errore):
        SG.genera(db, ADMIN, "SECRET_KEY")


def test_genera_per_render_una_volta_e_niente_archivio(db):
    out = SG.genera(db, ADMIN, "vapid", modo="render")
    assert out["blocco"].startswith("STUDIO_VAPID_PUBLIC=") and "STUDIO_VAPID_PRIVATE=" in out["blocco"]
    assert not db.execute("SELECT * FROM studio_segreti").fetchall() and "STUDIO_VAPID_PRIVATE" not in os.environ
    priv = out["blocco"].split("STUDIO_VAPID_PRIVATE=")[1].strip()
    assert priv not in _tutto_il_db(db) and SG.registro(db)[0]["azione"] == "genera_render"


def test_sposta_da_render(db, monkeypatch):
    monkeypatch.setenv("CARTESIA_API_KEY", SEGRETO)
    out = SG.sposta(db, ADMIN, "CARTESIA_API_KEY")
    assert SEGRETO not in json.dumps(out) and "cancellare CARTESIA_API_KEY da Render" in out["nota"]
    r = db.execute("SELECT cifrato FROM studio_segreti WHERE nome='CARTESIA_API_KEY'").fetchone()
    assert SG.decifra("CARTESIA_API_KEY", r["cifrato"]) == SEGRETO


def test_sposta_senza_render_rifiuta(db):
    with pytest.raises(SG.Errore):
        SG.sposta(db, ADMIN, "CARTESIA_API_KEY")


def test_elenco_senza_valori(db, monkeypatch):
    SG.salva(db, ADMIN, "GEMINI_API_KEY", SEGRETO)
    monkeypatch.setenv("META_APP_SECRET", SEGRETO + "render")
    e = SG.elenco(db)
    t = json.dumps(e, default=str)
    assert SEGRETO not in t and "cifrato" not in t
    voce = {v["nome"]: v for v in e["voci"]}
    assert voce["GEMINI_API_KEY"]["fonte"] == "archivio" and voce["GEMINI_API_KEY"]["leggibile"] is True
    assert voce["META_APP_SECRET"]["fonte"] == "render" and not voce["META_APP_SECRET"]["in_archivio"]


# ================================================================== 4. conferma recente (password)
def test_ricevuta_valida_e_legata():
    r = SG.ricevuta(1, "s1", 1_800_000_000)
    assert SG.ricevuta_valida(r, 1, "s1", 1_800_000_000 + 60)
    assert not SG.ricevuta_valida(r, 2, "s1", 1_800_000_000 + 60)            # altro utente
    assert not SG.ricevuta_valida(r, 1, "s2", 1_800_000_000 + 60)            # altra sessione
    assert not SG.ricevuta_valida(r, 1, "s1", 1_800_000_000 + SG.CONFERMA_S + 1)   # scaduta (15 minuti)
    assert not SG.ricevuta_valida(r[:-1] + ("0" if r[-1] != "0" else "1"), 1, "s1", 1_800_000_000 + 60)
    assert not SG.ricevuta_valida(None, 1, "s1") and not SG.ricevuta_valida("abc", 1, "s1")


def test_ricevuta_dal_futuro_rifiutata():
    r = SG.ricevuta(1, "s1", 1_800_000_000 + 10_000)
    assert not SG.ricevuta_valida(r, 1, "s1", 1_800_000_000)


def test_conferma_password(db):
    with pytest.raises(SG.Errore, match="sbagliata"):
        SG.conferma(db, ADMIN, "parola-sbagliata")
    out = SG.conferma(db, ADMIN, "parola-giusta-1")
    assert SG.ricevuta_valida(out["conferma"], 1, "s1") and out["dura_min"] == 15
    reg = [r["azione"] for r in SG.registro(db)]
    assert reg[:2] == ["conferma_ok", "conferma_no"] and "parola" not in _tutto_il_db(db)


def test_conferma_troppi_tentativi(db):
    for _ in range(SG.TENTATIVI_MAX):
        with pytest.raises(SG.Errore):
            SG.conferma(db, ADMIN, "no")
    with pytest.raises(SG.Errore, match="Troppi"):
        SG.conferma(db, ADMIN, "parola-giusta-1")


# ================================================================== 5. rotte (solo admin, conferma, mai valori)
def _richiede(request, permesso):
    s = request.headers.get("x-chi")
    if not s:
        A.err(401, "Accesso richiesto")
    return {"id": 2 if s == "salone" else 1, "role": "admin" if s.startswith("admin") else "commerciante", "sid": "s1"}


def _current_user(request, admin=False):
    s = request.headers.get("x-chi")
    if admin and s in ("salone", "admin-declassato"):
        A.err(403, "Solo amministratori")
    return {"id": 2 if s == "salone" else 1, "role": "admin", "sid": "s1"}


@pytest.fixture
def c(monkeypatch, db):
    monkeypatch.setattr(A, "richiede", _richiede)
    monkeypatch.setattr(A, "current_user", _current_user)
    monkeypatch.setattr(A, "connect", lambda: db)
    return TestClient(Starlette(routes=list(K.ROTTE), exception_handlers={A.HTTPError: A.http_error}),
                      raise_server_exceptions=False)


SCRIVONO = ["/api/studio/admin/segreti/salva", "/api/studio/admin/segreti/togli", "/api/studio/admin/segreti/genera",
            "/api/studio/admin/segreti/sposta"]


@pytest.mark.parametrize("path", SCRIVONO + ["/api/studio/admin/segreti/conferma", "/api/studio/admin/collegamenti/guida"])
def test_rotte_solo_admin(c, path):
    metodo = "GET" if path.endswith("guida") else "POST"
    assert c.request(metodo, path, json={}).status_code == 401
    assert c.request(metodo, path, json={}, headers={"x-chi": "salone"}).status_code == 403
    assert c.request(metodo, path, json={}, headers={"x-chi": "admin-declassato"}).status_code == 403


@pytest.mark.parametrize("path", SCRIVONO)
def test_scrivere_senza_password_recente_403(c, db, path):
    r = c.post(path, json={"dati": {"GEMINI_API_KEY": SEGRETO}, "nome": "GEMINI_API_KEY", "cosa": "posta_chiave"},
               headers={"x-chi": "admin"})
    assert r.status_code == 403 and r.json()["conferma"] is True and r.headers["cache-control"] == "no-store"
    assert not db.execute("SELECT * FROM studio_segreti").fetchall() and "POSTA_CHIAVE" not in os.environ


def test_salva_con_password_e_risposta_senza_valori(c, db):
    r = c.post("/api/studio/admin/segreti/conferma", json={"password": "parola-giusta-1"}, headers={"x-chi": "admin"})
    ric = r.json()["conferma"]
    r = c.post("/api/studio/admin/segreti/salva", json={"dati": {"GEMINI_API_KEY": SEGRETO}, "passo": "nanobanana"},
               headers={"x-chi": "admin", K.CONFERMA_HEADER: ric})
    assert r.status_code == 200 and SEGRETO not in r.text and r.json()["salvate"] == ["GEMINI_API_KEY"]
    assert os.environ["FOTO_AI_FORNITORE"] == "nanobanana"                     # i «fissi» del passo
    assert r.headers["cache-control"] == "no-store"
    g = c.get("/api/studio/admin/collegamenti/guida", headers={"x-chi": "admin"})
    assert g.status_code == 200 and SEGRETO not in g.text
    assert next(p for p in g.json()["passi"] if p["id"] == "nanobanana")["fatto"]


def test_ricevuta_di_un_altro_non_vale(c):
    ric = SG.ricevuta(99, "s1")
    r = c.post("/api/studio/admin/segreti/salva", json={"dati": {"GEMINI_API_KEY": SEGRETO}},
               headers={"x-chi": "admin", K.CONFERMA_HEADER: ric})
    assert r.status_code == 403


def test_salva_nome_vietato_400(c):
    ric = SG.ricevuta(1, "s1")
    r = c.post("/api/studio/admin/segreti/salva", json={"dati": {"SECRET_KEY": SEGRETO}},
               headers={"x-chi": "admin", K.CONFERMA_HEADER: ric})
    assert r.status_code == 400 and SEGRETO not in r.text and "SECRET_KEY" not in os.environ.get("_", "")


def test_salva_tutto_o_niente(c, db):
    ric = SG.ricevuta(1, "s1")
    r = c.post("/api/studio/admin/segreti/salva", json={"dati": {"META_APP_ID": "123", "META_APP_SECRET": "riga\nrotta"}},
               headers={"x-chi": "admin", K.CONFERMA_HEADER: ric})
    assert r.status_code == 400 and not db.execute("SELECT * FROM studio_segreti").fetchall()


def test_conferma_sbagliata_400(c):
    r = c.post("/api/studio/admin/segreti/conferma", json={"password": "no"}, headers={"x-chi": "admin"})
    assert r.status_code == 400 and "sbagliata" in r.json()["error"]


def test_genera_dalla_rotta(c, db):
    ric = SG.ricevuta(1, "s1")
    r = c.post("/api/studio/admin/segreti/genera", json={"cosa": "posta_chiave"}, headers={"x-chi": "admin", K.CONFERMA_HEADER: ric})
    assert r.status_code == 200 and os.environ["POSTA_CHIAVE"] not in r.text


def test_guida_con_variabili_di_render_senza_valori(c, monkeypatch):
    for n in ("META_APP_SECRET", "BIRD_API_KEY", "GOOGLE_CLIENT_SECRET"):
        monkeypatch.setenv(n, SEGRETO + n)
    r = c.get("/api/studio/admin/collegamenti/guida", headers={"x-chi": "admin"})
    assert r.status_code == 200 and SEGRETO not in r.text


# ================================================================== 6. procedura guidata e A/B
def test_guida_prima_senza_attese():
    att = [g["attesa"] for g in K.GUIDA]
    assert att == sorted(att)                                                  # tutte le False prima delle True
    assert [g["id"] for g in K.GUIDA][:2] == ["posta_chiave", "vapid"]


def test_guida_ha_le_app_di_skovo():
    assert {"opus", "nanobanana", "meta", "tiktok", "google", "banca", "vapid"} <= {g["id"] for g in K.GUIDA}


@pytest.mark.parametrize("g", K.GUIDA, ids=[g["id"] for g in K.GUIDA])
def test_ogni_passo_due_righe_un_tasto(g):
    p = K.passo_guida(g)
    assert len(p["righe"]) == 2 and all(len(r) <= 140 for r in p["righe"])
    assert bool(p["genera"]) != bool(p["tasto"])                               # UN solo tasto grande
    if p["tasto"]:
        assert p["tasto"]["url"].startswith("https://")
    assert all(c["archiviabile"] for c in p["campi"])
    assert all(x["testo"].startswith("https://") or x["testo"].startswith("http") for x in p["copia"])


def test_passo_fatto_quando_ci_sono_le_chiavi(monkeypatch):
    g = K.GUIDA_PER_ID["meta"]
    assert not K.passo_guida(g)["fatto"]
    monkeypatch.setenv("META_APP_ID", "1")
    monkeypatch.setenv("META_APP_SECRET", "2")
    assert K.passo_guida(g)["fatto"]


def test_b_diventa_pronto_quando_a_e_fatto(monkeypatch):
    sal = {x["chiave"]: x for x in K.per_salone()}
    assert not sal["gmail"]["pronto"] and "App Google (Gmail e YouTube)" in sal["gmail"]["manca"]
    assert sal["estensione"]["pronto"] and sal["codice"]["pronto"]
    for n in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "POSTA_CHIAVE"):
        monkeypatch.setenv(n, "x" * 40)
    sal = {x["chiave"]: x for x in K.per_salone()}
    assert sal["gmail"]["pronto"] and sal["youtube"]["pronto"] and not sal["instagram"]["pronto"]


def test_permessi_minimi_in_una_riga():
    P = K.PERMESSI_SALONE
    assert "sola lettura" in P["gmail"].lower() or "solo lettura" in P["gmail"].lower()
    assert "180 giorni" in P["banca"] and "nessun bonifico" in P["banca"]
    assert all(len(v) <= 130 and "\n" not in v for v in P.values())
    from dealfinder.web import studio_posta as PO
    assert PO.GMAIL_SCOPE.endswith("gmail.readonly")


def test_elenco_salone_porta_i_permessi(monkeypatch):
    monkeypatch.setattr(K, "_stato_salone", lambda conn, did: {})
    out = K.elenco_salone(None, 1)
    r = {x["chiave"]: x for x in out["righe"]}
    assert r["gmail"]["permessi"] == K.PERMESSI_SALONE["gmail"] and r["estensione"]["link"] == "/estensione"


def test_indirizzi_da_copiare_veri():
    from dealfinder.web import studio_api as SA
    percorsi = {r.path for r in SA.ROTTE}
    for g in K.GUIDA:
        for _e, t in g.get("copia", []):
            p = t.replace("{base}", "")
            assert p == "/privacy" or p in percorsi or p.replace("meta", "{fornitore}").replace("tiktok", "{fornitore}").replace("google", "{fornitore}") in percorsi, p


# ================================================================== 7. Jarvis lato admin
def test_jarvis_aiutami_nano_banana():
    out = K.guida_admin(None, {"role": "admin"}, {"cosa": "aiutami a collegare Nano Banana"})
    assert out["trovato"] and out["id"] == "nanobanana" and "passo 1 di" in out["risposta"]
    assert "non scriverla qui in chat" in out["risposta"] and out["vai"]["url"].endswith("/nanobanana")
    due = K.guida_admin(None, {"role": "admin"}, {"cosa": "nano banana", "passo": 2})
    assert "passo 2 di" in due["risposta"]


def test_jarvis_admin_non_per_il_salone():
    out = K.guida_admin(None, {"role": "commerciante"}, {"cosa": "nano banana"})
    assert not out["ok"] and "amministratore" in out["risposta"]


@pytest.mark.parametrize("frase,gid", [("collega instagram", "meta"), ("la banca", "banca"), ("whatsapp", "bird"),
                                       ("le notifiche", "vapid"), ("tik tok", "tiktok"), ("gmail", "google")])
def test_jarvis_admin_capisce(frase, gid):
    assert K.guida_admin(None, {"role": "admin"}, {"cosa": frase})["id"] == gid


def test_jarvis_admin_gia_fatto(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    assert "già collegato" in K.guida_admin(None, {"role": "admin"}, {"cosa": "nano banana"})["risposta"]


def test_strumento_registrato_e_sicuro():
    from dealfinder.web import studio_cervello as C
    assert "collegamenti_skovo" in K.GESTORI and not C.serve_si_dopo_fuori("collegamenti_skovo")
    assert "incolla una chiave in chat" in K.PROMPT


# ================================================================== 8. «Fai spazio»
def test_fai_spazio_trova_le_variabili_inutili():
    env = {"APIFY_TOKENs": "v1", "APIFY_TOKENSs": "v2", "APIFY_TOKEN": "v3", "PATH": "/bin", "RENDER_SERVICE_ID": "x",
           "STUDIO_VIDEO_SERVIZIO_VOCE": "a", "ANTHROPIC_API_KEY": "k", "PYTHONPATH": "p", "VECCHIA_PROVA_123": "z"}
    out = K.fai_spazio(env)
    assert out["inutili"] == ["APIFY_TOKENSs", "APIFY_TOKENs", "VECCHIA_PROVA_123"]
    assert "v1" not in json.dumps(out) and out["limite"] == 300


def test_fai_spazio_spostabili(monkeypatch):
    monkeypatch.setenv("CARTESIA_API_KEY", SEGRETO)
    out = K.fai_spazio({"CARTESIA_API_KEY": SEGRETO})
    assert "CARTESIA_API_KEY" in out["spostabili"] and SEGRETO not in json.dumps(out)


def test_nomi_usati_comprendono_quelli_del_worker():
    usati = K.nomi_usati_dal_codice()
    assert {"AI_BUDGET_GIORNO", "SECRET_KEY", "DATABASE_URL", "GEMINI_API_KEY", "APIFY_TOKEN"} <= usati
    assert "APIFY_TOKENs" not in usati


# ================================================================== 9. avvisi all'amministratore
def test_avviso_chiave_che_non_va(monkeypatch):
    monkeypatch.setenv("CARTESIA_API_KEY", SEGRETO)
    K._PROVE["cartesia"] = {"ok": False, "frase": "Cartesia non accetta la chiave", "quando": "x"}
    av = K.avvisi()
    assert any(a["id"] == "cartesia" and a["grave"] for a in av if a["tipo"] == "chiave")


def test_avvisi_banca_e_social_in_scadenza(db):
    db.execute("INSERT INTO studio_conti_banca (dealer_id, nome, origine, attivo, consenso_scade) VALUES "
               "(2, 'Conto', 'provider', true, now() + interval '5 days'), (2, 'Altro', 'provider', true, now() - interval '1 day')")
    db.execute("INSERT INTO studio_social_account (dealer_id, rete, stato) VALUES (2, 'instagram', 'errore')")
    testi = " ".join(a["testo"] for a in K.avvisi(db))
    assert "scade entro 14 giorni" in testi and "è scaduto" in testi and "da ricollegare" in testi


def test_controllo_automatico_manda_solo_i_nuovi(monkeypatch):
    monkeypatch.setenv("ADMIN_EMAIL", "admin@example.it")
    monkeypatch.setenv("CARTESIA_API_KEY", SEGRETO)
    monkeypatch.setattr(K, "HTTP", lambda *a, **k: (401, b"", {}))
    mandate = []
    nuovi = K.controllo_automatico(None, manda=lambda *a: mandate.append(a))
    assert nuovi and len(mandate) == 1 and SEGRETO not in json.dumps(mandate)
    K._ULTIMA.clear()
    assert K.controllo_automatico(None, manda=lambda *a: mandate.append(a)) == [] and len(mandate) == 1


# ================================================================== 10. testi: limite di 300 variabili sul servizio web
def test_render_dice_gruppo_e_limite():
    assert "300" in K.RENDER_GRUPPO and "dealfinder-secrets" in K.RENDER_GRUPPO and "Mai incollare la chiave in chat" in K.RENDER_GRUPPO
    assert K.RENDER_WEB == K.RENDER_GRUPPO
    for c in K.CATALOGO:
        for p in c["passi"]:
            assert "sul servizio web" not in p.lower() and "servizio «scovo» → environment → «add" not in p.lower(), (c["id"], p)


def test_dove_per_le_chiavi_archiviabili():
    s = K.scheda(K.PER_ID["meta"])
    assert all("dealfinder-secrets" in v["dove"] for v in s["variabili"])
    s = K.scheda(K.PER_ID["gmail"])
    assert "già su Render" in next(v["dove"] for v in s["variabili"] if v["nome"] == "GOOGLE_CLIENT_ID")
    assert "dealfinder-secrets" in next(v["dove"] for v in s["variabili"] if v["nome"] == "POSTA_CHIAVE")


def test_docs_aggiornati():
    t = (RADICE / "docs/studio_collegamenti_domani.md").read_text()
    for x in ("300", "dealfinder-secrets", "Fai spazio", "APIFY_TOKENs", "SEGRETI_CHIAVE_MADRE", "Genera", "15 minuti"):
        assert x in t, x


def test_migrazione_dell_area():
    f = RADICE / "db/migrations/094_semplice_segreti.sql"
    t = f.read_text()
    assert "CREATE TABLE IF NOT EXISTS studio_segreti" in t and "studio_segreti_registro" in t and "DROP" not in t.upper()


# ================================================================== 11. pagina /estensione e privacy
@pytest.fixture
def web():
    from dealfinder.web import estensione_pagina as EP
    return TestClient(Starlette(routes=list(EP.ROTTE)))


def test_pagina_estensione_quattro_passi(web):
    r = web.get("/estensione")
    t = r.text
    assert r.status_code == 200 and t.count('class="es-passo"') == 4
    assert 'href="/gestionale/estensione.zip"' in t and 'data-copia="chrome://extensions"' in t
    assert "Aggiungi a Chrome" not in t.split("<section class=\"es-box\" id=\"altri\">")[0]
    for i in range(1, 5):
        assert f"/static/estensione/passo{i}.png" in t and (STATICO / f"estensione/passo{i}.png").exists()


def test_pagina_estensione_con_lo_store(web, monkeypatch):
    monkeypatch.setenv("ESTENSIONE_STORE_URL", "https://chromewebstore.google.com/detail/skovo/abcdefghijklmnopabcdefghijklmnop")
    t = web.get("/estensione").text
    assert 'id="es-aggiungi"' in t and "Aggiungi a Chrome" in t and 'class="es-passo"' not in t
    assert "estensione.zip" not in t


@pytest.mark.parametrize("url", ["javascript:alert(1)", "https://evil.example/x", "http://chromewebstore.google.com/detail/x",
                                 'https://chromewebstore.google.com/detail/x"onmouseover="alert(1)'])
def test_link_dello_store_strano_ignorato(web, monkeypatch, url):
    monkeypatch.setenv("ESTENSIONE_STORE_URL", url)
    t = web.get("/estensione").text
    assert 'id="es-aggiungi"' not in t and "onmouseover" not in t and "javascript:" not in t


def test_pagina_senza_script_in_linea(web):
    t = web.get("/estensione").text
    assert re.findall(r"<script[^>]*>", t) == ['<script src="/static/estensione/estensione.js">']
    assert (STATICO / "estensione/estensione.js").exists() and (STATICO / "estensione/estensione.css").exists()


def test_pagina_altri_browser_e_jarvis(web):
    t = web.get("/estensione").text
    for x in ("edge://extensions", "opera://extensions", "brave://extensions",
              "Non devi fare altro", 'id="jarvis"', 'id="permesso"', "/privacy-estensione"):      # 1.4.0 zero passi
        assert x in t, x


def test_pagina_altri_browser_con_lo_store(web, monkeypatch):
    monkeypatch.setenv("ESTENSIONE_STORE_URL", "https://chromewebstore.google.com/detail/skovo/abcdefghijklmnop")
    t = web.get("/estensione").text
    assert "Install Chrome Extensions" in t and "Consenti estensioni da altri store" in t


def test_privacy_estensione(web):
    r = web.get("/privacy-estensione")
    t = r.text
    assert r.status_code == 200 and 'lang="it"' in t
    for x in ("Cosa legge", "Cosa NON legge", "password", "Non vende", "Limited Use", "storage", "scripting",
              "alarms", "notifications", "Anthropic"):
        assert x in t, x


def test_link_installa_dappertutto():
    from dealfinder.web import gestionale_canali as GC
    assert {"/estensione", "/privacy-estensione"} <= {r.path for r in GC.ROTTE}
    assert "/estensione" in (STATICO / "scovo/studio_portali.js").read_text()
    assert 'href="/estensione"' in (STATICO / "scovo/gestionale_canali.js").read_text()
    from dealfinder.web import studio_portali as SP
    assert '"scarica": "/estensione"' in Path(SP.__file__).read_text()


# ================================================================== 12. zip per il Chrome Web Store
def _cz():
    import importlib.util
    spec = importlib.util.spec_from_file_location("crea_zip_semplice", RADICE / "estensione_chrome" / "crea_zip.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_zip_dello_store_valido():
    m = _cz()
    assert m.verifica_store(m.crea(negozio=True)) == []


def test_zip_senza_prove_ne_store():
    m = _cz()
    with zipfile.ZipFile(io.BytesIO(m.crea(negozio=True))) as z:
        nomi = z.namelist()
    assert "manifest.json" in nomi and not any(n.startswith(("prove/", "store/")) or n.endswith((".py", ".md")) for n in nomi)


def test_manifest_per_lo_store():
    man = json.loads(_cz().manifest(True))
    assert man["manifest_version"] == 3 and len(man["description"]) <= 132 and len(man["name"]) <= 75
    assert set(man["permissions"]) == set(_cz().PERMESSI_GIUSTIFICATI)
    # 1.4.0 zero passi: <all_urls> obbligatorio (chiesto all'installazione), niente facoltativi
    assert "<all_urls>" in man["host_permissions"] and "optional_host_permissions" not in man


def _zip_con(modifica):
    m = _cz()
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(m.crea(negozio=True))) as z, zipfile.ZipFile(buf, "w") as out:
        file = {n: z.read(n) for n in z.namelist()}
        modifica(file)
        for n, d in file.items():
            out.writestr(n, d)
    return m.verifica_store(buf.getvalue())


def _man(f, **cambia):
    man = json.loads(f["manifest.json"])
    man.update(cambia)
    f["manifest.json"] = json.dumps(man).encode()


@pytest.mark.parametrize("nome,modifica,atteso", [
    ("eval", lambda f: f.__setitem__("popup.js", f["popup.js"] + b"\neval('1');"), "codice remoto"),
    ("script remoto", lambda f: f.__setitem__("popup.html", f["popup.html"] + b'<script src="https://cdn.example/x.js"></script>'), "codice remoto"),
    ("file di prova", lambda f: f.__setitem__("prove/prova.js", b"1"), "non deve andare"),
    ("python", lambda f: f.__setitem__("crea_zip.py", b"1"), "non deve andare"),
    ("localhost", lambda f: _man(f, host_permissions=["http://localhost/*"]), "localhost"),
    ("tutti i siti scritti male", lambda f: _man(f, host_permissions=["*://*/*"]), "<all_urls>"),
    ("permesso in più", lambda f: _man(f, permissions=["storage", "cookies"]), "cookies"),
    ("descrizione lunga", lambda f: _man(f, description="x" * 133), "132"),
    ("manca icona", lambda f: f.pop("icone/128.png"), "icona 128"),
    ("mv2", lambda f: _man(f, manifest_version=2), "manifest_version 3"),
    ("file citato mancante", lambda f: f.pop("popup.js") if False else f.pop("ponte.js"), "ponte.js"),
])
def test_verifica_store_trova_i_problemi(nome, modifica, atteso):
    probl = _zip_con(modifica)
    assert any(atteso in p for p in probl), (nome, probl)


def test_crea_zip_store_scrive_e_rifiuta_prova(tmp_path, capsys):
    m = _cz()
    f = tmp_path / "s.zip"
    assert m.main(["--store", "--uscita", str(f)]) == 0 and f.exists()
    assert m.main(["--store", "--prova", "--uscita", str(tmp_path / "x.zip")]) == 2


def test_immagini_della_scheda():
    from PIL import Image
    st = RADICE / "estensione_chrome/store"
    for i in range(1, 5):
        assert Image.open(st / f"screenshot_{i}.png").size == (1280, 800)
    assert Image.open(st / "promo_440x280.png").size == (440, 280)
    assert Image.open(st / "promo_1400x560.png").size == (1400, 560)
    assert Image.open(RADICE / "estensione_chrome/icone/128.png").size == (128, 128)


def test_testi_della_scheda():
    s = json.loads((RADICE / "estensione_chrome/store/scheda.json").read_text())
    man = json.loads((RADICE / "estensione_chrome/manifest.json").read_text())
    assert s["breve"] == man["description"] and s["titolo"] == man["name"] and len(s["breve"]) <= 132
    assert set(s["permessi"]) == set(man["permissions"]) and s["privacy_url"].endswith("/privacy-estensione")
    assert len(s["lunga"]) > 400 and "Pubblica" in s["lunga"]


def test_guida_allo_store():
    t = (RADICE / "docs/estensione_chrome_store.md").read_text()
    for x in ("developer.chrome.com/docs/webstore/register", "developer.chrome.com/docs/webstore/review-process",
              "developer.chrome.com/docs/webstore/publish", "una tantum", "30 giorni", "3 settimane",
              "ESTENSIONE_STORE_URL", "300", "crea_zip.py --store", "Edge", "Opera", "Unlisted"):
        assert x in t, x


# ================================================================== 13. Jarvis nel browser senza estensione
@pytest.fixture
def br(monkeypatch):
    t = [10_000.0]
    monkeypatch.setattr(B, "_adesso_s", lambda: t[0])
    for d in (B._COMPITI, B._STORICO, B._ESTENSIONE, B._QUI):
        d.clear()
    monkeypatch.setattr(B, "siti_del_salone", lambda conn, did: list(B.SITI_BASE))
    monkeypatch.setattr(B, "_nome_salone", lambda conn, did: "WRC Auto")
    return t


def test_senza_estensione_niente_compito(br):
    out = B.usa_browser(None, {"id": 7}, {"obiettivo": "apri autoscout"})
    assert not out["ok"] and out["estensione"] == "manca" and out["vai"] == {"url": "/estensione", "testo": "Installa l'estensione"}
    assert B.attivo_di(7) is None and not B._STORICO.get(7)
    from dealfinder.web import studio_cervello as C
    assert C.link_da(out) == [{"tipo": "vai", "url": "/estensione", "testo": "Installa l'estensione"}]


def test_installata_ma_jarvis_spento(br, monkeypatch):
    from dealfinder.web import studio_portali as SP
    monkeypatch.setattr(SP, "estensione", lambda conn, did, coll=None: {"stato": "accesa"})
    out = B.usa_browser(object(), {"id": 7}, {"obiettivo": "apri autoscout"})
    assert out["estensione"] == "spenta" and out["vai"]["url"] == "/estensione#jarvis" and "Impostazioni" in out["frase"]


def test_stesso_browser_jarvis_spento_o_acceso(br):
    B.segna_qui(7, "1.3.0", False)
    assert B.usa_browser(None, {"id": 7}, {"obiettivo": "apri autoscout"})["estensione"] == "spenta"
    B.segna_qui(7, "1.3.0", True)
    out = B.usa_browser(None, {"id": 7}, {"obiettivo": "apri autoscout"})
    assert out["ok"] and out["qui"] and B.attivo_di(7) is not None


def test_stesso_browser_versione_vecchia(br):
    B.segna_qui(7, "1.2.0", True)
    assert B.usa_browser(None, {"id": 7}, {"obiettivo": "apri autoscout"})["estensione"] == "vecchia"


def test_qui_scade_dopo_10_minuti(br):
    B.segna_qui(7, "1.3.0", True)
    br[0] += B.QUI_VALE_S + 1
    assert B.prontezza(None, 7)["stato"] == "manca"


def test_dopo_20_secondi_non_trovo_l_estensione(br):
    B.segna_qui(7, "1.3.0", True)
    out = B.usa_browser(None, {"id": 7}, {"obiettivo": "apri autoscout"})
    c = B.compito(out["compito"])
    br[0] += B.ESTENSIONE_NON_TROVATA_S - 1
    assert B.attivo_di(7) is c                                  # entro 20 s aspetta ancora
    br[0] += 2
    assert B.attivo_di(7) is None and c.stato == "interrotto" and c.manca_estensione
    v = B.vista(c)
    assert v["estensione_manca"] and v["installa"] == "/estensione" and "Non trovo l'estensione" in v["motivo"]


def test_estensione_viva_non_si_chiude_a_20_secondi(br):
    B._ESTENSIONE[7] = {"visto": br[0], "versione": "1.3.0"}
    out = B.usa_browser(None, {"id": 7}, {"obiettivo": "apri autoscout"})
    br[0] += 60
    B._ESTENSIONE[7]["visto"] = br[0] - 30                      # l'estensione chiede ogni 30 s
    assert B.attivo_di(7) is not None and not B.compito(out["compito"]).manca_estensione


def test_rotta_qui_e_pannello():
    from dealfinder.web import studio_api as SA
    assert "/api/studio/browser/qui" in {r.path for r in SA.ROTTE}
    js = (STATICO / "scovo/studio_browser.js").read_text()
    for x in ("Non trovo l'estensione", "Installa l'estensione", "Apri l'estensione e tocca Consenti", "/api/studio/browser/qui",
              "estensione_manca"):
        assert x in js, x


# ================================================================== 14. banca: scollega con revoca
class _BancaFinta:
    def __init__(self):
        self.chiamate = []

    def _req(self, metodo, percorso, json=None, params=None):
        self.chiamate.append((metodo, percorso))
        return {}


def test_scollega_banca_revoca(db):
    from dealfinder.web import studio_conti as CO
    db.execute("INSERT INTO studio_conti_banca (dealer_id, nome, origine, attivo, provider_sessione) VALUES "
               "(2, 'Conto', 'provider', true, 'sessione-abc-123')")
    p = _BancaFinta()
    out = CO.scollega_banca(db, 2, {}, provider=p)
    assert out["revocato"] is True and out["scollegati"] == 1 and p.chiamate == [("DELETE", "/sessions/sessione-abc-123")]
    assert not db.execute("SELECT attivo FROM studio_conti_banca WHERE dealer_id=2").fetchone()["attivo"]


def test_scollega_banca_senza_niente(db):
    from dealfinder.web import studio_conti as CO
    assert CO.scollega_banca(db, 2, {}, provider=_BancaFinta())["frase"] == "Non c'era nessuna banca collegata."


# ================================================================== 15. nel browser (Playwright)
def _playwright():
    try:
        from playwright.sync_api import sync_playwright
        return sync_playwright
    except Exception:
        return None


@pytest.fixture(scope="module")
def browser():
    sp = _playwright()
    if not sp:
        pytest.skip("playwright non disponibile")
    with sp() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:
            pytest.skip(f"chromium non disponibile: {e}")
        yield b
        b.close()


TEL, PC = {"width": 390, "height": 844}, {"width": 1366, "height": 800}


def _pagina_estensione(b, vp, con_estensione, store=False, jarvis_acceso=False):
    from dealfinder.web import estensione_pagina as EP
    if store:
        os.environ["ESTENSIONE_STORE_URL"] = "https://chromewebstore.google.com/detail/skovo/abcdefghijklmnop"
    html = EP.pagina_html()
    os.environ.pop("ESTENSIONE_STORE_URL", None)
    ctx = b.new_context(viewport=vp, locale="it-IT")
    if con_estensione:      # il ponte dell'estensione (ponte.js) simulato: risponde come quello vero
        ctx.add_init_script("""window.addEventListener('message', e => { if (!e.data || e.data.skovo !== 'skovo-gestionale') return;
          if (e.data.tipo === 'ciao') window.postMessage({skovo: 'skovo-estensione', tipo: 'pronta', versione: '1.4.2', collegata: true, salone: 'WRC Auto', permessi: true}, location.origin);
          if (e.data.tipo === 'browser_via') window.postMessage({skovo: 'skovo-estensione', tipo: 'browser', ok: %s,
            errore: %s}, location.origin); });""" % ("true" if jarvis_acceso else "false",
                                                    "null" if jarvis_acceso else "\"Jarvis non è acceso in questo browser (Impostazioni dell'estensione)\""))

    def rotta(route):
        u = "/" + route.request.url.split("://", 1)[1].split("/", 1)[1].split("?", 1)[0]
        if u == "/estensione":
            return route.fulfill(status=200, content_type="text/html", body=html)
        if u.startswith("/static/estensione/"):
            f = STATICO / "estensione" / Path(u).name
            tipo = {".css": "text/css", ".js": "application/javascript", ".png": "image/png"}[f.suffix]
            return route.fulfill(status=200, content_type=tipo, body=f.read_bytes())
        return route.fulfill(status=204, body="")
    ctx.route("**/*", rotta)
    pg = ctx.new_page()
    err = []
    pg.on("pageerror", lambda e: err.append(str(e)))
    pg.goto("http://skovo.test/estensione")
    pg.wait_for_timeout(900)
    return ctx, pg, err


def test_pagina_estensione_nel_browser(browser):
    SCREEN.mkdir(parents=True, exist_ok=True)
    for nome, vp in (("telefono", TEL), ("pc", PC)):
        ctx, pg, err = _pagina_estensione(browser, vp, False)
        try:
            assert "Non ancora installata" in pg.inner_text("#es-stato")
            assert pg.locator(".es-passo").count() == 4 and pg.locator("#es-scarica").is_visible()
            assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth"), nome
            pg.screenshot(path=str(SCREEN / f"semplice_estensione_{nome}.png"), full_page=False)
            assert not err, err
        finally:
            ctx.close()


def test_pagina_estensione_si_accorge_che_c_e(browser):
    ctx, pg, err = _pagina_estensione(browser, PC, True)
    try:
        assert "Estensione collegata ✓" in pg.inner_text("#es-stato")
        assert "spento" in pg.inner_text("#es-jarvis")
        assert not err, err
    finally:
        ctx.close()
    ctx, pg, err = _pagina_estensione(browser, TEL, True, store=True, jarvis_acceso=True)
    try:
        assert "Estensione collegata ✓" in pg.inner_text("#es-stato") and "acceso ✓" in pg.inner_text("#es-jarvis")
        assert pg.locator("#es-aggiungi").count() == 1 and pg.locator(".es-passo").count() == 0
    finally:
        ctx.close()


def test_pagina_store_nel_browser(browser):
    ctx, pg, err = _pagina_estensione(browser, TEL, False, store=True)
    try:
        b = pg.locator("#es-aggiungi")
        assert b.is_visible() and b.bounding_box()["height"] >= 64
        pg.screenshot(path=str(SCREEN / "semplice_estensione_store_telefono.png"), full_page=False)
    finally:
        ctx.close()


def _gestione(b, vp, guida, risposte):
    ctx = b.new_context(viewport=vp, locale="it-IT")
    ctx.add_init_script("localStorage.setItem('df_token', 't'); localStorage.setItem('df_user', JSON.stringify({role: 'admin', name: 'Skovo'}));"
                        "localStorage.removeItem('coll.saltati');")
    chieste = []

    def rotta(route):
        u = "/" + route.request.url.split("://", 1)[1].split("/", 1)[1].split("?", 1)[0]
        if u == "/gestione":
            return route.fulfill(status=200, content_type="text/html", body=(STATICO / "gestione/index.html").read_text())
        if u.startswith("/static/gestione/"):
            f = STATICO / "gestione" / Path(u).name
            return route.fulfill(status=200, content_type="text/css" if f.suffix == ".css" else "application/javascript", body=f.read_bytes())
        if u.startswith("/api/"):
            chieste.append((u, route.request.post_data, route.request.headers.get("x-skovo-conferma")))
            if u == "/api/studio/admin/collegamenti/guida":
                return route.fulfill(status=200, content_type="application/json", body=json.dumps(guida, default=str))
            st, corpo = risposte(u, route.request)
            return route.fulfill(status=st, content_type="application/json", body=json.dumps(corpo))
        return route.fulfill(status=204, body="")
    ctx.route("**/*", rotta)
    pg = ctx.new_page()
    err = []
    pg.on("pageerror", lambda e: err.append(str(e)))
    pg.goto("http://scovo.test/gestione#/collegamenti")
    pg.wait_for_timeout(700)
    return ctx, pg, err, chieste


def _guida_finta(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    out = K.guida()
    out["archivio"] = {"voci": [], "registro": [{"quando": "2026-12-13 09:00", "azione": "genera", "nome": "POSTA_CHIAVE", "chi_nome": "Skovo"}],
                       "madre": "SECRET_KEY (sottochiave HKDF)", "illeggibili": []}
    out["avvisi"] = [{"tipo": "banca", "grave": False, "testo": "Banca: il consenso di 1 conto/i scade entro 14 giorni: avvisa il salone di rinnovarlo."}]
    out["spazio"] = K.fai_spazio({"APIFY_TOKENs": "a", "APIFY_TOKENSs": "b"})
    return out


def test_collega_tutto_nel_browser(browser, monkeypatch):
    guida = _guida_finta(monkeypatch)
    ric = SG.ricevuta(1, "s1")
    stato = {"conferma": False}

    def risposte(u, req):
        if u == "/api/studio/admin/segreti/conferma":
            stato["conferma"] = True
            return 200, {"ok": True, "conferma": ric}
        if u == "/api/studio/admin/segreti/genera":
            if req.headers.get("x-skovo-conferma") != ric:
                return 403, {"error": "Per sicurezza ripeti la tua password", "conferma": True}
            return 200, {"ok": True, "salvate": ["POSTA_CHIAVE"]}
        return 200, {}
    SCREEN.mkdir(parents=True, exist_ok=True)
    for nome, vp in (("telefono", TEL), ("pc", PC)):
        ctx, pg, err, chieste = _gestione(browser, vp, guida, risposte)
        try:
            t = pg.inner_text("#view")
            assert "Collega tutto" in t and "A · Una volta sola, per Skovo" in t and "B · Per ogni salone" in t
            assert pg.locator(".w-card").count() == 1 and "Passo 1 di 11" in pg.inner_text(".w-card")
            assert pg.locator("[data-w=fatto]").is_visible() and pg.locator("[data-w=salta]").is_visible()
            assert "scade entro 14 giorni" in t and "Fai spazio su Render (2" in t
            assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth"), nome
            pg.screenshot(path=str(SCREEN / f"semplice_collegamenti_{nome}.png"), full_page=False)
            pg.locator("[data-w=salta]").click()
            pg.wait_for_timeout(200)
            assert "Notifiche sul telefono" in pg.inner_text(".w-card")
            pg.locator("[data-apri=nanobanana]").click()
            pg.wait_for_timeout(200)
            card = pg.inner_text(".w-card")
            assert "Apri Google AI Studio" in card and "GEMINI_API_KEY" in card and "Mai in una chat" in card
            assert pg.locator(".w-card input[name=GEMINI_API_KEY]").get_attribute("type") == "password"
            if nome == "pc":
                pg.locator(".w-render summary").click()
                pg.screenshot(path=str(SCREEN / "semplice_collegamenti_passo_pc.png"), full_page=False)
            pg.locator("[data-apri=posta_chiave]").click()
            pg.wait_for_timeout(200)
            pg.locator("[data-genera=posta_chiave]").click()
            pg.wait_for_timeout(400)
            assert pg.locator(".coll-modale").is_visible()                    # password chiesta
            if nome == "telefono":
                pg.screenshot(path=str(SCREEN / "semplice_password_telefono.png"), full_page=False)
            pg.fill(".coll-modale input[type=password]", "parola-giusta-1")
            pg.locator(".coll-modale button[type=submit]").click()
            pg.wait_for_timeout(600)
            gen = [x for x in chieste if x[0] == "/api/studio/admin/segreti/genera"]
            assert len(gen) == 2 and gen[0][2] is None and gen[1][2] == ric       # rifatta con la ricevuta
            assert not any("parola-giusta-1" in str(x[1]) for x in chieste if x[0] != "/api/studio/admin/segreti/conferma")
            assert not err, err
        finally:
            ctx.close()


def test_salva_chiave_pulisce_la_casella(browser, monkeypatch):
    guida = _guida_finta(monkeypatch)

    def risposte(u, req):
        if u == "/api/studio/admin/segreti/salva":
            return 200, {"ok": True, "salvate": ["GEMINI_API_KEY"], "note": []}
        return 200, {}
    ctx, pg, err, chieste = _gestione(browser, PC, guida, risposte)
    try:
        pg.goto("http://scovo.test/gestione#/collegamenti/nanobanana")
        pg.wait_for_timeout(600)
        pg.fill(".w-card input[name=GEMINI_API_KEY]", SEGRETO)
        pg.locator(".w-form button[type=submit]").click()
        pg.wait_for_timeout(500)
        salva = [x for x in chieste if x[0] == "/api/studio/admin/segreti/salva"]
        assert salva and json.loads(salva[0][1]) == {"dati": {"GEMINI_API_KEY": SEGRETO}, "passo": "nanobanana"}
        assert SEGRETO not in pg.content()                                    # la chiave non resta nella pagina
        assert not err, err
    finally:
        ctx.close()


def test_pannello_non_trovo_l_estensione(browser):
    """Il pannello «Jarvis sta usando il tuo browser» non resta su «Aspetto…»: dopo 20 s il server chiude il compito e qui
    compaiono «Non trovo l'estensione» e i due tasti grandi."""
    from tests.test_studio_comodo_primo_uso import _apri
    c = B.Compito(id="abc123", dealer_id=1, obiettivo="Apri AutoScout24", siti=list(B.SITI_BASE))
    c.manca_estensione = True
    B._chiudi(c, "interrotto", "Non trovo l'estensione: il browser del salone non ha risposto in 20 secondi.")
    stato = {"attivo": None, "ultimo": B.vista(c), "recenti": [], "estensione": {"viva": False, "prontezza": "manca"},
             "chiave": None, "installa": "/estensione", "spesa_oggi": 0, "spesa_giorno_max": 5}
    for nome, vp in (("telefono", TEL), ("pc", PC)):
        ctx, pg, err, _ = _apri(browser, vp, "localStorage.setItem('scovo.studio.benvenuto', '1');",
                                {"/api/studio/browser": stato}, ("studio_browser.js",))
        try:
            pg.wait_for_timeout(1200)
            t = pg.inner_text("#stb")
            assert "Non trovo l'estensione" in t and "Installa l'estensione" in t and "Accendi Jarvis" not in t   # 1.4.0
            assert "Aspetto il browser" not in t
            assert pg.get_attribute("#stb a.stb-big", "href") == "/estensione"
            if nome == "telefono":
                pg.screenshot(path=str(SCREEN / "semplice_jarvis_senza_estensione_telefono.png"), full_page=False)
            assert not err, err
        finally:
            ctx.close()
