"""Contratti Connect. La suite DB usa uno schema temporaneo sul Postgres vero dei test (tests/pg_vero), con psycopg 3
come in produzione (servono transazioni vere e due connessioni insieme). SKOVO_CONNECT_TEST_DSN, se c'è, lo sostituisce."""

import os
from contextlib import nullcontext
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from dealfinder.web import studio_connect as C
from dealfinder.web import studio_connect_vendite as V
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_social as S
from dealfinder.web import studio_video as Video

SQL = Path(__file__).resolve().parents[1] / "db" / "migrations"


def prepara(db):
    db.execute("""CREATE TABLE dealers(id bigint PRIMARY KEY);
        CREATE TABLE gestionale_auto(id bigint PRIMARY KEY, dealer_id bigint, marca text, modello text,
                                     prezzo numeric, stato text);
        CREATE TABLE gestionale_pratiche(id bigint PRIMARY KEY);
        INSERT INTO dealers VALUES (1),(2);
        INSERT INTO gestionale_auto VALUES (7,1,'BMW','X3',25900,'disponibile');""")
    for numero in (74, 78, 79, 81, 90, 99):
        db.execute(next(SQL.glob(f"{numero:03}_studio*.sql")).read_text())


@pytest.fixture
def db(monkeypatch):
    psycopg = pytest.importorskip("psycopg")
    from psycopg.rows import dict_row

    dsn = os.getenv("SKOVO_CONNECT_TEST_DSN")
    if not dsn:
        # 14/12: prima senza questa variabile TUTTI i test col database si saltavano in silenzio; ora il Postgres dei test
        from tests import pg_vero
        d = pg_vero.avvia()
        if not d:
            pytest.skip("Postgres dei test non disponibile")
        dsn = f"host={d} port=54329 user=postgres dbname=postgres"
        monkeypatch.setenv("SKOVO_CONNECT_TEST_DSN", dsn)
    nome = "test_connect_" + uuid4().hex
    monkeypatch.setenv("POSTA_CHIAVE", uuid4().hex)
    with psycopg.connect(dsn, autocommit=True, row_factory=dict_row) as c:
        c.execute(f"CREATE SCHEMA {nome}")
        try:
            c.execute(f"SET search_path TO {nome}")
            prepara(c)
            yield c
        finally:
            c.execute(f"DROP SCHEMA {nome} CASCADE")


def profilo(db, remoto="a"):
    return C.collega(db, 1, "instagram", remoto, "Milano", ["lettura", "risposta"], {"access_token": "finto"})


def test_account_e_inbox(db):
    a, b = profilo(db), profilo(db, "b")
    assert a != b
    c = C.ricevi(db, 1, a, "mario", "m1", "ciao")["chat_id"]
    assert C.ricevi(db, 1, a, "mario", "m1", "ciao")["duplicato"]
    assert C.ricevi(db, 1, b, "mario", "m1", "ciao")["chat_id"] != c
    assert len(C.inbox(db, 1, {})["conversazioni"]) == 2
    assert C.inbox(db, 2, {})["conversazioni"] == []
    with pytest.raises(D.Errore):
        C.ricevi(db, 2, a, "mario", "m2", "ciao")
    assert (
        "finto" not in db.execute("SELECT credenziali FROM studio_connect_account").fetchone()["credenziali"]
    )
    assert len(C.riepilogo(db, {"id": 1}, {})["canali"]) == 2


def test_coda_e_presa_in_carico(db):
    a = profilo(db)
    cid = C.ricevi(db, 1, a, "mario", "m1", "ciao")["chat_id"]
    u = C.bozza(db, 1, cid, "x", "ok")
    assert C.prendi(db, 1) is None
    with pytest.raises(D.Errore):
        C.autorizza(db, 1, cid, u["id"], "modifica")
    C.autorizza(db, 1, cid, u["id"], "ok")
    C.operatore(db, 1, {"id": cid, "manuale": True})
    assert C.prendi(db, 1) is None
    with pytest.raises(D.Errore):
        C.bozza(db, 1, cid, "y", "no")
    C.operatore(db, 1, {"id": cid, "manuale": False})
    u = C.bozza(db, 1, cid, "z", "ok")
    C.autorizza(db, 1, cid, u["id"], "ok")
    assert C.prendi(db, 1)["id"] == u["id"]
    C.esito(db, 1, u["id"])
    assert C.prendi(db, 1) is None
    C.scollega(db, 1, a)
    assert not C.inbox(db, 1, {})["conversazioni"]


def test_visita(db):
    a = profilo(db)
    cid = C.ricevi(db, 1, a, "mario", "m1", "X3?")["chat_id"]
    u = V.offerta(db, 1, cid, 7, "Mario", "m1")
    assert "25900,00" in u["testo"] and u["stato"] == "bozza"
    q = (D.ora() + timedelta(days=2)).replace(hour=15, minute=0, second=0, microsecond=0)
    finestre = [(q, q + timedelta(hours=2))]
    assert q in V.liberi(db, 1, finestre)
    v = V.prenota(db, 1, cid, 7, "m2", q, finestre)
    assert V.prenota(db, 1, cid, 7, "m2", q, finestre) == v
    assert q not in V.liberi(db, 1, finestre)
    with pytest.raises(D.Errore):
        V.prenota(db, 1, cid, 7, "m3", q + timedelta(minutes=15), finestre)
    for t, n in (("agenda", 1), ("promemoria", 1), ("avvisi", 2), ("clienti", 1), ("trattative", 1)):
        assert db.execute(f"SELECT count(*) AS n FROM studio_{t}").fetchone()["n"] == n
    db.execute("UPDATE gestionale_auto SET stato='venduta'")
    with pytest.raises(D.Errore):
        V.offerta(db, 1, cid, 7, "Mario", "m4")


def test_social(db, monkeypatch):
    monkeypatch.setattr(Video, "url_file", lambda fid: "/video/test")
    db.execute("INSERT INTO studio_social_account(dealer_id,rete,account_id) VALUES(1,'youtube','A')")
    db.execute("""INSERT INTO studio_video_lavori(dealer_id,tipo,stato,creato)
                  VALUES(1,'clip','pronto',now()-interval '45 days')""")
    db.execute("""INSERT INTO studio_video_file(dealer_id,lavoro_id,tipo,nome,mime,completo)
                  VALUES(1,1,'uscita','test.mp4','video/mp4',true)""")
    args, _, _ = S.prepara_post(db, 1, {"reti": ["youtube"], "notte": True, "didascalia": "ciao"})
    S.conferma_post(db, 1, args)
    Video.pulizia(db)
    assert db.execute("SELECT id FROM studio_video_lavori").fetchone()
    db.execute("UPDATE studio_social_account SET account_id='B'")
    monkeypatch.setitem(S.PUBBLICA, "youtube", lambda *a: pytest.fail("account cambiato"))
    p = db.execute("SELECT * FROM studio_social_post").fetchone()
    out = S.pubblica_post(lambda: nullcontext(db), p)
    assert "Destinazione" in out["esiti"]["youtube"]["errore"]


def test_due_pagine_meta(monkeypatch):
    monkeypatch.setattr(
        S,
        "_get",
        lambda *a: (
            200,
            {
                "access_token": "x",
                "data": [{"id": "a", "access_token": "x"}, {"id": "b", "access_token": "y"}],
            },
        ),
    )
    with pytest.raises(D.Errore, match="una sola Pagina"):
        S._ritorno_meta(None, 1, "test")


def test_tiktok_in_attesa(monkeypatch):
    monkeypatch.setattr(S, "_post_json", lambda *a: (200, {"data": {"status": "PROCESSING_UPLOAD"}}))
    assert S._esito_tiktok({}, "test", "P", True)["in_lavorazione"]


def test_tiktok_ricontrolla_senza_ricaricare(db, monkeypatch):
    monkeypatch.setattr(Video, "url_file", lambda fid: "/video/test")
    db.execute("INSERT INTO studio_social_account(dealer_id,rete,account_id) VALUES(1,'tiktok','T')")
    db.execute("INSERT INTO studio_video_lavori(dealer_id,tipo,stato) VALUES(1,'clip','pronto')")
    db.execute("""INSERT INTO studio_video_file(dealer_id,lavoro_id,tipo,nome,mime,completo)
                  VALUES(1,1,'uscita','test.mp4','video/mp4',true)""")
    args, _, _ = S.prepara_post(db, 1, {"reti": ["tiktok"], "notte": True, "didascalia": "ciao"})
    S.conferma_post(db, 1, args)

    def leggi():
        return db.execute("SELECT * FROM studio_social_post").fetchone()

    monkeypatch.setitem(
        S.PUBBLICA, "tiktok", lambda *a: {"publish_id": "P", "privato": True, "in_lavorazione": True}
    )
    assert not S.pubblica_post(lambda: nullcontext(db), leggi())["ok"]
    assert leggi()["stato"] == "programmato"
    monkeypatch.setitem(S.PUBBLICA, "tiktok", lambda *a: pytest.fail("doppio invio"))
    monkeypatch.setattr(S, "token_di", lambda *a: "test")
    monkeypatch.setattr(S, "_post_json", lambda *a: (200, {"data": {"status": "PUBLISH_COMPLETE"}}))
    assert S.pubblica_post(lambda: nullcontext(db), leggi())["ok"]
    assert leggi()["stato"] == "pubblicato"


def test_rollback_visita(db, monkeypatch):
    cid = C.ricevi(db, 1, profilo(db), "luca", "m1", "ciao")["chat_id"]
    V.offerta(db, 1, cid, 7, "Luca", "m1")
    q = D.ora() + timedelta(days=2)

    def errore(*a):
        raise D.Errore("guasto simulato")

    monkeypatch.setattr(V, "bozza", errore)
    with pytest.raises(D.Errore, match="guasto simulato"):
        V.prenota(db, 1, cid, 7, "m2", q, [(q, q + timedelta(hours=1))])
    for t in ("agenda", "promemoria", "avvisi", "connect_visite"):
        assert not db.execute(
            f"SELECT id FROM studio_{t}"
            if t != "connect_visite"
            else "SELECT agenda_id FROM studio_connect_visite"
        ).fetchone()


def test_prenotazioni_concorrenti(db):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    import psycopg
    from psycopg import sql
    from psycopg.rows import dict_row

    nome = db.execute("SELECT current_schema() AS nome").fetchone()["nome"]
    aid = profilo(db)
    utenti = [C.ricevi(db, 1, aid, x, x, "visita")["chat_id"] for x in ("uno", "due")]
    for cid in utenti:
        V.offerta(db, 1, cid, 7, "Cliente", "offerta")
    q = D.ora() + timedelta(days=1)
    barriera = Barrier(2, timeout=10)

    def prova(cid):
        with psycopg.connect(
            os.environ["SKOVO_CONNECT_TEST_DSN"], autocommit=True, row_factory=dict_row
        ) as conn:
            conn.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(nome)))
            barriera.wait()
            try:
                V.prenota(conn, 1, cid, 7, "prenota", q, [(q, q + timedelta(hours=1))])
                return True
            except D.Errore as e:
                assert "occupato" in str(e)
                return False

    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(prova, utenti)) == 1
