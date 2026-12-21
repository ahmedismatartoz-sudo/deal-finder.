"""15/12 (titolare: «quando do un compito a Jarvis lui non mi avvisa finché non gli scrivo io di nuovo. Se sta
lavorando ci deve essere la rotellina e quando finisce mi deve avvisare completamente da solo: fatto / fallito»).
Il seguito dei lavori lunghi partiti dal PANNELLO PICCOLO di Jarvis o A VOCE (fuori dalla Chat grande):
studio_chat.turno_pannello / _segui_pannello / seguito_passo / seguiti_pannello / seguiti_visti, le due rotte
/api/studio/seguiti e l'aggancio in studio_cervello (chiedi e decidi portano `seguiti` nella risposta)."""
from __future__ import annotations

import contextlib
import inspect
import json
import time
from pathlib import Path

import pytest

from dealfinder.web import studio_api as SA
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_chat as CH

RADICE = Path(__file__).resolve().parent.parent
U1 = {"id": 1, "role": "commerciante", "sid": "sessione-uno"}
U1B = {"id": 1, "role": "commerciante", "sid": "sessione-due"}      # stesso salone, altro telefono
U2 = {"id": 2, "role": "commerciante", "sid": "sessione-altro-salone"}


class Finta:
    """Connessione finta: ricorda le query; INSERT ... RETURNING dà una riga con l'id."""

    def __init__(self, rotta: bool = False):
        self.sql, self.commit_n, self.rotta, self.rollback_n = [], 0, rotta, 0

    def execute(self, q, p=()):
        if self.rotta:
            raise RuntimeError('relation "studio_seguiti" does not exist')
        self.sql.append((q, p))
        return self

    def fetchone(self):
        return {"id": 7 + len(self.sql), "titolo": self.sql[-1][1][2], "stato": "in_corso", "avanzamento": "", "testo": "",
                "extra": {}}

    def commit(self):
        self.commit_n += 1

    def rollback(self):
        self.rollback_n += 1

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture(autouse=True)
def acceso(monkeypatch):
    """Nei test il seguito del pannello è spento di base (gli altri test restano com'erano): qui si prova, quindi acceso."""
    monkeypatch.setattr(CH, "SEGUITI_NEI_TEST", True)


@pytest.fixture
def finta(monkeypatch):
    c = Finta()
    monkeypatch.setattr(SA._app(), "connect", lambda: c)
    return c


def _extra(x):
    return x.obj if hasattr(x, "obj") else (json.loads(x) if isinstance(x, str) else x)


# ------------------------------------------------------------------ il turno del pannello (senza database)
def test_turno_senza_lavori_lunghi_non_tocca_la_risposta_e_non_fa_query(finta):
    out = {"risposta": "Hai 3 lavori aperti."}
    assert CH.turno_pannello(U1, lambda: out) is out and "seguiti" not in out and not finta.sql
    assert CH.PANNELLO.get() is None                                  # il contesto non resta appeso


def test_fuori_dal_pannello_e_dalla_chat_non_segue(finta):
    assert CH.segui_in_chat("pubblico il video", lambda c: None) is None and not finta.sql


def test_dal_pannello_nasce_la_riga_e_la_risposta_porta_i_seguiti(finta):
    def turno():
        sid = CH.segui_in_chat("pubblico   il video\nsu YouTube", lambda c: None)
        assert isinstance(sid, int) and sid
        return {"risposta": "Fatto: lo pubblico subito su YouTube."}
    out = CH.turno_pannello(U1, turno)
    assert out["risposta"].startswith("Fatto") and len(out["seguiti"]) == 1
    s = out["seguiti"][0]
    assert s["titolo"] == "pubblico il video su YouTube" and s["stato"] == "in_corso" and s["link"] == [] and s["id"]
    q, p = finta.sql[0]
    assert "INSERT INTO studio_seguiti" in q and p[0] == 1 and p[1] == C.apparecchio(U1) and len(finta.sql) == 1
    assert "sessione-uno" not in json.dumps(p)                        # mai la sessione in chiaro nel database
    assert finta.commit_n == 1


def test_la_riga_che_non_si_salva_non_rompe_lo_strumento(monkeypatch):
    monkeypatch.setattr(SA._app(), "connect", lambda: Finta(rotta=True))
    out = CH.turno_pannello(U1, lambda: {"ok": CH.segui_in_chat("il video «Golf»", lambda c: None)})
    assert out == {"ok": None}                                        # come prima: resta l'avviso di Studio


def test_non_piu_di_qualche_seguito_per_frase(finta):
    out = CH.turno_pannello(U1, lambda: {"ids": [CH.segui_in_chat(f"lavoro {i}", lambda c: None) for i in range(9)]})
    assert len(out["seguiti"]) == CH.SEGUITI_PER_TURNO and out["ids"][CH.SEGUITI_PER_TURNO:] == [None] * (9 - CH.SEGUITI_PER_TURNO)


def test_turno_dentro_un_turno_non_raddoppia(finta):
    """Il «sì» detto passa da chiedi e poi da decidi: i seguiti finiscono una volta sola nella risposta di fuori."""
    def dentro():
        CH.segui_in_chat("preparo la Golf", lambda c: None)
        return {"risposta": "Parto."}
    out = CH.turno_pannello(U1, lambda: {**CH.turno_pannello(U1, dentro), "ok": True})
    assert len(out["seguiti"]) == 1 and out["ok"] is True


def test_nella_chat_grande_resta_il_messaggio_in_chat(finta):
    att = {"did": 1, "chat_id": 9, "dopo": []}
    tok = CH.ATTUALE.set(att)
    try:
        out = CH.turno_pannello(U1, lambda: {"r": CH.segui_in_chat("pubblico il video", lambda c: None)})
    finally:
        CH.ATTUALE.reset(tok)
    assert out == {"r": True} and len(att["dopo"]) == 1 and not finta.sql      # niente riga del pannello


def test_senza_utente_non_segue(finta):
    assert CH.turno_pannello(None, lambda: CH.segui_in_chat("x", lambda c: None)) is None
    assert CH.turno_pannello({"role": "ospite"}, lambda: CH.segui_in_chat("x", lambda c: None)) is None and not finta.sql


def test_negli_altri_test_resta_spento(finta, monkeypatch):
    monkeypatch.setattr(CH, "SEGUITI_NEI_TEST", False)
    out = CH.turno_pannello(U1, lambda: {"r": CH.segui_in_chat("pubblico il video", lambda c: None)})
    assert out == {"r": None} and not finta.sql


def test_fuori_dai_test_e_sempre_acceso(finta, monkeypatch):
    monkeypatch.setattr(CH, "SEGUITI_NEI_TEST", False)
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)           # come in produzione
    monkeypatch.setattr(CH, "_seguito_filo", lambda *a: None)
    out = CH.turno_pannello(U1, lambda: {"r": CH.segui_in_chat("pubblico il video", lambda c: None)})
    assert out["r"] and len(out["seguiti"]) == 1


def test_nei_test_il_filo_non_parte_da_solo(finta, monkeypatch):
    import threading
    partiti = []
    monkeypatch.setattr(threading, "Thread", lambda **k: partiti.append(k) or type("T", (), {"start": lambda s: None})())
    CH.turno_pannello(U1, lambda: {"r": CH.segui_in_chat("pubblico il video", lambda c: None)})
    assert not partiti
    monkeypatch.setattr(CH, "SEGUITI_FILO_NEI_TEST", True)
    CH.turno_pannello(U1, lambda: {"r": CH.segui_in_chat("pubblico il video", lambda c: None)})
    assert len(partiti) == 1 and partiti[0]["daemon"] is True


# ------------------------------------------------------------------ un giro del seguito (senza database)
def test_passo_in_corso_non_scrive():
    c = Finta()
    assert CH.seguito_passo(c, 1, 5, lambda conn: None) is False and not c.sql


def test_passo_con_avanzamento_aggiorna_solo_la_rotellina():
    c = Finta()
    assert CH.seguito_passo(c, 1, 5, lambda conn: "pubblicazione · carico su YouTube") is False
    q, p = c.sql[0]
    assert "avanzamento=%s" in q and "testo=" not in q and "stato='in_corso'" in q and p[1:3] == (5, 1)


def test_passo_finito_scrive_esito_e_link():
    c = Finta()
    fine = ("Il video Golf è online su YouTube.", {"link": [{"tipo": "link", "url": "https://y", "testo": "Apri su YouTube"}], "in_corso": "x"})
    assert CH.seguito_passo(c, 1, 5, lambda conn: fine) is True
    q, p = c.sql[0]
    assert "stato='finito'" in q and "AND stato='in_corso'" in q and "dealer_id=%s" in q and p[0] == fine[0] and p[2:] == (5, 1)
    assert _extra(p[1]) == {"link": fine[1]["link"]} and c.commit_n == 1


def test_passo_lettura_che_sbaglia_non_chiude():
    def rotto(conn):
        raise RuntimeError("boom")
    c = Finta()
    assert CH.seguito_passo(c, 1, 5, rotto) is False and c.rollback_n == 1 and not c.sql


def test_visti_accetta_solo_numeri():
    c = Finta()
    assert CH.seguiti_visti(c, 1, "abc", [3, "4", " 5 ", "x", None, -1, "9" * 30, {"a": 1}]) == {"ok": True}
    q, p = c.sql[0]
    assert p[1] == [3, 4, 5] and "dealer_id=%s" in q and "stato='finito'" in q and "apparecchio" in q
    c2 = Finta()
    assert CH.seguiti_visti(c2, 1, "abc", None) == {"ok": True} and not c2.sql


# ------------------------------------------------------------------ agganci
def test_chiedi_e_decidi_tengono_firma_e_nome():
    assert list(inspect.signature(C.chiedi).parameters) == ["conn", "user", "testo", "gate", "log_use", "crea", "allegati"]
    assert list(inspect.signature(C.decidi).parameters) == ["conn", "user", "aid", "si", "gate", "log_use"]
    assert C.chiedi.__name__ == "chiedi" and C.decidi.__name__ == "decidi"


def test_chiedi_frase_vuota_resta_senza_query_e_senza_seguiti(finta):
    out = C.chiedi(Finta(), U1, "   ")
    assert out["risposta"] == "Dimmi pure." and "seguiti" not in out and not finta.sql


def test_firma_di_segui_in_chat_invariata():
    assert str(inspect.signature(CH.segui_in_chat)) == "(titolo: 'str', leggi, ogni_s: 'float' = 3.0) -> 'int | None'"


def test_rotte_nuove_ci_sono_e_chiedono_l_accesso():
    from starlette.applications import Starlette
    from starlette.testclient import TestClient

    from dealfinder.web import app as A
    rotte = {r.path: r for r in SA.ROTTE if "seguiti" in getattr(r, "path", "")}
    assert set(rotte) == {"/api/studio/seguiti", "/api/studio/seguiti/visto"}
    assert "POST" not in rotte["/api/studio/seguiti"].methods and rotte["/api/studio/seguiti/visto"].methods == {"POST"}
    cl = TestClient(Starlette(routes=list(rotte.values()), exception_handlers={A.HTTPError: A.http_error}),
                    raise_server_exceptions=False)
    assert cl.get("/api/studio/seguiti").status_code in (401, 403)
    assert cl.post("/api/studio/seguiti/visto", json={"letti": [1]}).status_code in (401, 403)


def test_migrazione_idempotente_e_per_salone():
    sql = (RADICE / "db/migrations/106_studio_seguiti.sql").read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS studio_seguiti" in sql and "REFERENCES dealers(id) ON DELETE CASCADE" in sql
    assert "CREATE INDEX IF NOT EXISTS" in sql and "DROP " not in sql.upper()
    ultime = sorted(p.name for p in (RADICE / "db/migrations").glob("1[0-9][0-9]_*.sql"))
    assert [n for n in ultime if n.startswith("106_")] == ["106_studio_seguiti.sql"]      # un numero, un file


def test_pagina_mostra_i_seguiti_e_non_tocca_la_voce():
    js = (RADICE / "dealfinder/web/static/scovo/studio.js").read_text(encoding="utf-8")
    assert "if (L(out.seguiti).length) seguitiMostra(out.seguiti);" in js           # chiedi, sì col tasto, foto: tutti da mostraRisposta
    assert 'api("/api/studio/seguiti")' in js and '"/api/studio/seguiti/visto"' in js and "seguitiGiro(2500, true)" in js
    assert "const VOCE_A_PEZZI = false;" in (RADICE / "dealfinder/web/static/scovo/studio_voce_classica.js").read_text(encoding="utf-8")   # 21/12: la voce classica ha il suo file
    corpo = js[js.index("function seguitiMostra"):js.index("/* la domanda: mentre aspetta il server")]
    assert "alert(" not in corpo and corpo.count("toast(") == 1                      # un avviso solo per esito
    css = (RADICE / "dealfinder/web/static/scovo/studio.css").read_text(encoding="utf-8")
    assert ".st-msg.st-seguito::before" in css and "st-gira" in css


# ================================================================== con Postgres vero
_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("seguiti_pannello")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro Salone', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)                                   # tutte, la 106 compresa (come gli altri test di Studio)
            pg_vero.migra(db, "106_studio_seguiti.sql")                # di nuovo: idempotente
        _PG["db"] = db
    return _PG["db"]


@pytest.fixture
def db(monkeypatch):
    d = _db()
    if d is None:
        pytest.skip("Postgres per i test non disponibile")
    d.execute("DELETE FROM studio_seguiti")
    monkeypatch.setattr(SA._app(), "connect", lambda: d)
    return d


def _parti(db, user=U1, titolo="pubblico il video su YouTube", leggi=lambda c: None, ogni_s=3.0) -> int:
    out = CH.turno_pannello(user, lambda: {"id": CH.segui_in_chat(titolo, leggi, ogni_s)})
    assert out["id"] and out["seguiti"][0]["id"] == out["id"]
    return out["id"]


def _letti(db, user=U1):
    return CH.seguiti_pannello(db, user["id"], C.apparecchio(user))["seguiti"]


def test_ciclo_intero_in_corso_avanzamento_esito_visto(db):
    sid = _parti(db)
    assert _letti(db) == [{"id": sid, "titolo": "pubblico il video su YouTube", "stato": "in_corso", "avanzamento": "",
                           "testo": "", "link": []}]
    assert CH.seguito_passo(db, 1, sid, lambda c: "pubblicazione · carico su YouTube") is False
    assert _letti(db)[0]["avanzamento"] == "pubblicazione · carico su YouTube" and _letti(db)[0]["stato"] == "in_corso"
    fine = ("Il video Golf è online su YouTube.", {"link": [{"tipo": "link", "url": "https://www.youtube.com/shorts/abc", "testo": "Apri su YouTube"}]})
    assert CH.seguito_passo(db, 1, sid, lambda c: fine) is True
    s = _letti(db)[0]
    assert s["stato"] == "finito" and s["testo"] == fine[0] and s["avanzamento"] == "" and s["link"] == fine[1]["link"]
    assert CH.seguito_passo(db, 1, sid, lambda c: ("Un secondo esito", {})) is True     # una riga finita non si riscrive
    assert _letti(db)[0]["testo"] == fine[0]
    CH.seguiti_visti(db, 1, C.apparecchio(U1), [sid])
    assert _letti(db) == []                                           # visto: non torna più


def test_fallito_arriva_come_esito(db):
    sid = _parti(db, titolo="il video «Golf»")
    CH.seguito_passo(db, 1, sid, lambda c: ("Il video «Golf» non è riuscito: manca la musica.", {}))
    s = _letti(db)[0]
    assert s["stato"] == "finito" and "non è riuscito" in s["testo"] and s["link"] == []


def test_solo_il_proprio_salone_e_il_proprio_apparecchio(db):
    sid = _parti(db)
    assert _letti(db, U1B) == [] and _letti(db, U2) == []
    assert CH.seguito_passo(db, 2, sid, lambda c: ("Chiuso da un altro salone", {})) is True      # non tocca la riga (dealer_id)
    assert _letti(db)[0]["stato"] == "in_corso"
    CH.seguito_passo(db, 1, sid, lambda c: ("Fatto.", {}))
    CH.seguiti_visti(db, 2, C.apparecchio(U2), [sid])                 # un altro salone non lo segna visto
    CH.seguiti_visti(db, 1, C.apparecchio(U1B), [sid])                # né un altro telefono dello stesso salone
    assert _letti(db)[0]["testo"] == "Fatto."


def test_visto_non_tocca_un_lavoro_ancora_in_corso(db):
    sid = _parti(db)
    CH.seguiti_visti(db, 1, C.apparecchio(U1), [sid])
    assert _letti(db)[0]["stato"] == "in_corso"


def test_esito_vecchio_non_si_ripropone(db):
    sid = _parti(db)
    CH.seguito_passo(db, 1, sid, lambda c: ("Fatto.", {}))
    db.execute("UPDATE studio_seguiti SET aggiornato = now() - interval '11 minutes' WHERE id=%s", (sid,))
    assert _letti(db) == []


def test_lavoro_rimasto_a_meta_si_chiude_con_una_frase(db):
    sid = _parti(db)
    db.execute("UPDATE studio_seguiti SET creato = now() - make_interval(mins => %s) WHERE id=%s", (CH.IN_SFONDO_MAX_MIN + 3, sid))
    s = _letti(db)[0]
    assert s["stato"] == "finito" and s["testo"] == CH.SEGUITO_INTERROTTO
    r = db.execute("SELECT stato, testo FROM studio_seguiti WHERE id=%s", (sid,)).fetchone()
    assert r["stato"] == "finito" and r["testo"] == CH.SEGUITO_INTERROTTO


def test_senza_seguiti_la_lettura_e_una_query_sola(db):
    db.eseguite.clear()
    assert _letti(db) == [] and len(db.eseguite) == 1


def test_il_filo_chiude_da_solo(db, monkeypatch):
    monkeypatch.setattr(CH, "SEGUITI_FILO_NEI_TEST", True)
    giri = []

    def leggi(conn):
        giri.append(1)
        return "video · montaggio 40%" if len(giri) < 2 else ("Il video «Golf» è pronto.", {})
    sid = _parti(db, titolo="il video «Golf»", leggi=leggi, ogni_s=0.2)
    fine = time.time() + 20
    while time.time() < fine and _letti(db)[0]["stato"] != "finito":
        time.sleep(0.2)
    s = _letti(db)[0]
    assert s["id"] == sid and s["stato"] == "finito" and s["testo"] == "Il video «Golf» è pronto." and len(giri) == 2


def test_il_si_col_tasto_porta_i_seguiti(db, monkeypatch):
    """Il «sì» toccato (studio_cervello.decidi, senza passare da chiedi): lo strumento fa partire il seguito e la
    risposta lo porta alla pagina."""
    def finto(conn, user, a):
        return {"ok": True, "seguito": bool(CH.segui_in_chat("pubblico il video su YouTube", lambda c: None))}
    veri = C._gestori
    monkeypatch.setattr(C, "_gestori", lambda gate, log_use: {**veri(gate, log_use), "finto_lungo": finto})
    aid = db.execute("INSERT INTO studio_azioni (dealer_id, strumento, argomenti, riassunto) VALUES (1, 'finto_lungo', '{}', "
                     "'Pubblico il video') RETURNING id").fetchone()["id"]
    out = C.decidi(db, U1, aid, True)
    assert out["ok"] is True and out["esito"]["seguito"] is True and out["azioni_chiuse"] == [aid]
    assert [s["titolo"] for s in out["seguiti"]] == ["pubblico il video su YouTube"]
    assert _letti(db)[0]["id"] == out["seguiti"][0]["id"]
    no = C.decidi(db, U1, 999999, True)                               # niente da confermare: nessun seguito
    assert "seguiti" not in no


def test_rotte_leggono_e_segnano(db, monkeypatch):
    from starlette.applications import Starlette
    from starlette.testclient import TestClient

    from dealfinder.web import app as A
    chi = {"u": U1}
    monkeypatch.setattr(A, "richiede", lambda request, permesso: chi["u"])
    monkeypatch.setattr(A, "connect", contextlib.contextmanager(lambda: (yield db)))
    cl = TestClient(Starlette(routes=[r for r in SA.ROTTE if "seguiti" in getattr(r, "path", "")],
                              exception_handlers={A.HTTPError: A.http_error}), raise_server_exceptions=False)
    sid = _parti(db)
    r = cl.get("/api/studio/seguiti")
    assert r.status_code == 200 and [s["id"] for s in r.json()["seguiti"]] == [sid] and r.json()["seguiti"][0]["stato"] == "in_corso"
    chi["u"] = U2
    assert cl.get("/api/studio/seguiti").json() == {"seguiti": []}
    chi["u"] = U1
    CH.seguito_passo(db, 1, sid, lambda c: ("Il video Golf è online su YouTube.", {}))
    assert cl.get("/api/studio/seguiti").json()["seguiti"][0]["testo"] == "Il video Golf è online su YouTube."
    assert cl.post("/api/studio/seguiti/visto", json={"letti": [sid]}).json() == {"ok": True}
    assert cl.get("/api/studio/seguiti").json() == {"seguiti": []}
    assert cl.post("/api/studio/seguiti/visto", json={"letti": "abc"}).status_code == 200      # testo strano: ignorato
    assert cl.post("/api/studio/seguiti/visto", json={"letti": {"a": 1}}).status_code == 400
