"""Ondata 4, area "velocità": Studio su dati GRANDI e realistici (tests/studio_velocita_dati: 20 saloni, WRC Auto con 300
auto in stock, 2.000 schede, 5.000 clienti, 10.000 fatture, 50.000 movimenti bancari; 100.000 annunci del deal finder).

Prima parte senza database: la cache delle letture di una richiesta GET (studio_api.LetturaMemo), la cache delle
tabelle che esistono (b2b), le letture del «buongiorno» fatte una volta, i limiti nuovi (Prezzi, scadenze), le colonne
leggere delle fatture, la migrazione 093.
Seconda parte con Postgres VERO (pg_vero avvia il server; pg_veloce parla il protocollo per cronometrare e contare le
query; se Postgres non c'è i test saltano): indici presenti e usati (EXPLAIN), numero di query per rotta (N+1), tempi
con soglie larghe (la macchina dei test è lenta e condivisa: gli obiettivi veri sono nel rapporto), dimensione delle
risposte, strumenti di Jarvis, la pagina /studio in Chromium con la CPU rallentata 4 volte.
"""
from __future__ import annotations

import contextlib
import os
import re
import socket
import threading
import time
from datetime import date, timedelta
from pathlib import Path

import pytest

from dealfinder.web import studio_api as SA
from dealfinder.web import studio_b2b as B
from dealfinder.web import studio_crm as CRM
from dealfinder.web import studio_officina as OF
from dealfinder.web import studio_prezzi as P

RADICE = Path(__file__).resolve().parent.parent
MIGRAZIONE = RADICE / "db" / "migrations" / "093_ondata4_indici.sql"
SCALA = float(os.environ.get("ONDATA4_SCALA", "1.0"))
LENTO = float(os.environ.get("ONDATA4_LENTO", "6"))      # soglie dei tempi = obiettivo x LENTO (macchina dei test condivisa)


# ================================================================== 1. LetturaMemo (senza database)
class _Ris:
    def __init__(self, righe):
        self._r = righe

    def fetchall(self):
        return list(self._r)

    def fetchone(self):
        return self._r[0] if self._r else None


class _Finta:
    """Connessione finta: conta le istruzioni che arrivano davvero al database."""
    info = None

    def __init__(self, righe=None):
        self.arrivate, self.commit_n, self.rollback_n = [], 0, 0
        self.righe = righe if righe is not None else [{"a": 1, "lista": [1, 2]}]
        self.speciale = "ciao"

    def execute(self, sql, params=None):
        self.arrivate.append((sql, params))
        return _Ris([dict(r) for r in self.righe])

    def commit(self):
        self.commit_n += 1

    def rollback(self):
        self.rollback_n += 1


def test_memo_stessa_select_una_volta():
    f = _Finta()
    m = SA.LetturaMemo(f)
    a = m.execute("SELECT * FROM t WHERE id=%s", (1,)).fetchall()
    b = m.execute("SELECT * FROM t WHERE id=%s", (1,)).fetchall()
    assert a == b and len(f.arrivate) == 1 and m.risparmiate == 1


def test_memo_parametri_diversi_due_query():
    f = _Finta()
    m = SA.LetturaMemo(f)
    m.execute("SELECT * FROM t WHERE id=%s", (1,))
    m.execute("SELECT * FROM t WHERE id=%s", (2,))
    assert len(f.arrivate) == 2


@pytest.mark.parametrize("scrittura", ["INSERT INTO t VALUES (1)", "UPDATE t SET a=1", "DELETE FROM t",
                                       "WITH x AS (UPDATE t SET a=1 RETURNING *) SELECT * FROM x"])
def test_memo_si_svuota_dopo_una_scrittura(scrittura):
    f = _Finta()
    m = SA.LetturaMemo(f)
    m.execute("SELECT * FROM t")
    m.execute(scrittura)
    m.execute("SELECT * FROM t")
    assert [s for s, _ in f.arrivate].count("SELECT * FROM t") == 2


@pytest.mark.parametrize("fine", ["commit", "rollback"])
def test_memo_si_svuota_a_commit_e_rollback(fine):
    f = _Finta()
    m = SA.LetturaMemo(f)
    m.execute("SELECT 1 AS x")
    getattr(m, fine)()
    m.execute("SELECT 1 AS x")
    assert len(f.arrivate) == 2 and (f.commit_n if fine == "commit" else f.rollback_n) == 1


@pytest.mark.parametrize("sql", ["SELECT * FROM t WHERE id=1 FOR UPDATE", "SELECT * FROM t FOR UPDATE SKIP LOCKED",
                                 "SELECT nextval('s') AS n", "SELECT random() AS r", "SELECT pg_advisory_lock(1)",
                                 "SELECT pg_try_advisory_xact_lock(7) AS ok", "SELECT clock_timestamp() AS t",
                                 "SELECT * INTO copia FROM t", "SELECT gen_random_uuid() AS u"])
def test_memo_mai_le_select_con_effetti(sql):
    f = _Finta()
    m = SA.LetturaMemo(f)
    m.execute(sql)
    m.execute(sql)
    assert len(f.arrivate) == 2


def test_memo_restituisce_copie():
    """Chi modifica una riga letta non cambia la risposta della lettura dopo."""
    f = _Finta()
    m = SA.LetturaMemo(f)
    r = m.execute("SELECT * FROM t").fetchone()
    r["a"] = 99
    r["lista"].append(3)
    r2 = m.execute("SELECT * FROM t").fetchone()
    assert r2 == {"a": 1, "lista": [1, 2]}


def test_memo_non_tiene_i_risultati_grandi():
    f = _Finta(righe=[{"i": i} for i in range(SA.MEMO_RIGHE_MAX + 1)])
    m = SA.LetturaMemo(f)
    m.execute("SELECT * FROM grande")
    m.execute("SELECT * FROM grande")
    assert len(f.arrivate) == 2


def test_memo_passa_il_resto_alla_connessione():
    f = _Finta()
    m = SA.LetturaMemo(f)
    assert m.speciale == "ciao" and m.execute("SELECT 1").fetchall() == [{"a": 1, "lista": [1, 2]}]
    assert list(iter(m.execute("SELECT 1"))) == [{"a": 1, "lista": [1, 2]}]


def _api_con(metodo):
    """Chiama una rotta api() finta e ritorna il tipo di connessione che la funzione ha ricevuto."""
    from starlette.applications import Starlette
    from starlette.routing import Route
    from starlette.testclient import TestClient

    from dealfinder.web import app as A
    visto = {}

    def fn(conn, did, a):
        visto["tipo"] = type(conn).__name__
        return {"ok": True}
    finta = _Finta()
    prima = (A.connect, A.richiede)
    A.connect = lambda: contextlib.nullcontext(finta)
    A.richiede = lambda request, permesso: {"id": 1, "role": "commerciante"}
    try:
        cl = TestClient(Starlette(routes=[Route("/x", SA.api(fn), methods=["GET", "POST"])]))
        r = cl.get("/x") if metodo == "GET" else cl.post("/x", json={})
        assert r.status_code == 200
    finally:
        A.connect, A.richiede = prima
    return visto["tipo"]


def test_api_get_usa_la_memo():
    assert _api_con("GET") == "LetturaMemo"


def test_api_post_usa_la_connessione_vera():
    """Le azioni (POST) non passano mai dalla memo."""
    assert _api_con("POST") == "_Finta"


# ================================================================== 2. b2b: tabelle e letture una volta sola
class _ConnNome(_Finta):
    def __init__(self, nome, c=True):
        super().__init__(righe=[{"c": c}])
        self.db = nome


def test_tabella_trovata_si_ricorda():
    B._TABELLE_CI_SONO.clear()
    c = _ConnNome("db_a")
    assert B._tabella(c, "dealers") and B._tabella(c, "dealers")
    assert len(c.arrivate) == 1


def test_tabella_mancante_si_richiede():
    B._TABELLE_CI_SONO.clear()
    c = _ConnNome("db_b", c=False)
    assert not B._tabella(c, "lead_email") and not B._tabella(c, "lead_email")
    assert len(c.arrivate) == 2


def test_tabella_senza_nome_del_database_non_si_ricorda():
    B._TABELLE_CI_SONO.clear()
    c = _Finta(righe=[{"c": True}])
    B._tabella(c, "dealers")
    B._tabella(c, "dealers")
    assert len(c.arrivate) == 2


def test_tabella_per_database_diverso():
    B._TABELLE_CI_SONO.clear()
    B._tabella(_ConnNome("uno"), "dealers")
    c2 = _ConnNome("due", c=False)
    assert not B._tabella(c2, "dealers")


def test_suggerimento_legge_i_commercianti_una_volta(monkeypatch):
    letture = []
    auto = [{"id": i, "marca": "Fiat", "modello": "Panda", "giorni": 90, "prezzo_b2b": 5000, "prezzo": 6000} for i in (1, 2, 3)]
    monkeypatch.setattr(B, "da_proporre", lambda conn, did, oggi=None: auto)
    monkeypatch.setattr(B, "commercianti", lambda conn, did, conteggi=None: letture.append(1) or [])
    monkeypatch.setattr(B, "regole", lambda conn, did: {"soglia_giorni": 60, "raggio_km": 30, "mattina": True})
    monkeypatch.setattr(B, "salone", lambda conn, did: {"nome": "WRC"})
    monkeypatch.setattr(B, "soppressi", lambda conn: set())
    assert B.suggerimento(_Finta(righe=[{"carburante": "benzina"}]), 1) is None      # nessun interessato per 3 auto
    assert len(letture) == 1


def test_interessati_con_base_non_rilegge(monkeypatch):
    monkeypatch.setattr(B, "commercianti", lambda *a, **k: pytest.fail("non doveva rileggere"))
    out = B.interessati(None, 1, {"marca": "Fiat"}, 5000, base=([], {"raggio_km": 30}, {}, set()))
    assert out == []


# ================================================================== 3. limiti nuovi (Prezzi, scadenze) e colonne leggere
def test_pagina_prezzi_rifa_pochi_gruppi(monkeypatch):
    visti = []
    monkeypatch.setattr(P, "_aggiorna_mercato", lambda conn, did, gruppi=None: visti.append(gruppi))
    monkeypatch.setattr(P, "_stock", lambda *a, **k: [])
    monkeypatch.setattr(P, "regole", lambda conn, did: {"margine_min": 500, "max_ribasso_pct": 10, "mattina": True})
    monkeypatch.setattr(P, "_fatti", lambda conn, did: {})
    monkeypatch.setattr(P, "controllo", lambda conn, did: {})
    monkeypatch.setattr(P, "registro", lambda conn, did, a=None: {})
    P._pagina(None, 1, {})
    assert visti == [P.PAGINA_GRUPPI] and 1 <= P.PAGINA_GRUPPI <= 3


def test_piano_vero_rifa_tutti_i_gruppi(monkeypatch):
    visti = []
    monkeypatch.setattr(P, "_aggiorna_mercato", lambda conn, did, gruppi=None: visti.append(gruppi))
    monkeypatch.setattr(P, "_stock", lambda *a, **k: [])
    monkeypatch.setattr(P, "regole", lambda conn, did: {"margine_min": 500, "max_ribasso_pct": 10, "mattina": True})
    monkeypatch.setattr(P, "_fatti", lambda conn, did: {})
    P.calcola_piano(None, 1, {"modo": "sistema"})
    assert visti == [None]                   # None = gestionale.calcola_prezzi con i suoi 12 gruppi, come prima


def test_officina_js_chiede_40_scadenze():
    js = (RADICE / "dealfinder" / "web" / "static" / "scovo" / "studio_officina.js").read_text()
    assert '"/scadenze?limite=40"' in js and "sc.slice(0, 40)" in js


def test_colonne_fatture_senza_xml_e_righe():
    cols = [c.strip() for c in CRM.COLONNE_ELENCO_FATTURE.split(",")]
    assert "(xml IS NOT NULL) AS xml" in cols
    assert not {"xml", "righe", "riepilogo", "*"} & set(cols)
    assert {"scadenze", "controllo", "residuo", "direzione", "data", "tipo_documento"} <= set(cols)


def test_riga_fattura_ha_xml_dal_si_no():
    x = CRM._riga_fattura({"id": 1, "direzione": "emessa", "pagata": False, "residuo": 10, "scadenza": None, "data": "2026-12-01",
                           "tipo_documento": "TD01", "xml": True, "controllo": {}})
    assert x["ha_xml"] is True and "xml" not in x


# ================================================================== 4. migrazione 093
INDICI = {"studio_clienti_recenti_idx": "studio_clienti", "studio_lavori_recenti_idx": "studio_lavori",
          "studio_ordini_recenti_idx": "studio_ordini", "studio_veicoli_targa_inizio_idx": "studio_veicoli",
          "studio_fatture_elenco_idx": "studio_fatture", "studio_conti_movimenti_somme_idx": "studio_conti_movimenti",
          "studio_conti_movimenti_insoliti_idx": "studio_conti_movimenti"}


def test_migrazione_solo_indici_rieseguibili():
    sql = "\n".join(r for r in MIGRAZIONE.read_text().splitlines() if not r.strip().startswith("--"))
    istruzioni = [s.strip() for s in sql.split(";") if s.strip()]
    assert len(istruzioni) == len(INDICI)
    for s in istruzioni:
        assert s.upper().startswith("CREATE INDEX IF NOT EXISTS"), s
        assert "CONCURRENTLY" not in s.upper()            # dentro la transazione delle migrazioni non si può
    assert {re.search(r"EXISTS (\w+)", s).group(1) for s in istruzioni} == set(INDICI)


def test_migrazione_spiega_concurrently_e_niente_tabelle_grandi():
    t = MIGRAZIONE.read_text()
    assert "CONCURRENTLY" in t and "lock_timeout" in t
    sql = "\n".join(r for r in t.splitlines() if not r.strip().startswith("--"))
    assert " listings" not in sql and "valutazioni_policy" not in sql


def test_migrazione_nei_test_di_studio():
    from tests import pg_vero
    assert "093_ondata4_indici.sql" in pg_vero.migrazioni_studio()


# ================================================================== 5. client veloce (conversioni come psycopg)
def test_pg_veloce_conversioni():
    from tests import pg_veloce as PV
    d = PV._data_ora("2026-12-13 10:05:07.25+01")
    assert (d.hour, d.microsecond, d.utcoffset()) == (10, 250000, timedelta(hours=1))
    assert PV._array('{a,"b c",NULL}', str) == ["a", "b c", None]
    assert PV._intervallo("2 days 03:00:00") == timedelta(days=2, hours=3)
    assert PV._converti(1082, "2026-12-13") == date(2026, 12, 13)
    assert PV._converti(3802, '{"a": 1}') == {"a": 1}


# ================================================================== Postgres vero, dati grandi
_PG: dict = {}


def _db():
    """Database grande, uno per tutto il file (circa 20 secondi per seminarlo)."""
    if "db" not in _PG:
        _PG["db"] = None
        from tests import pg_vero, pg_veloce, studio_velocita_dati as SV
        d = pg_vero.avvia()
        if d:
            pg_vero.psql(d, "postgres", "DROP DATABASE IF EXISTS ondata4_velocita")
            pg_vero.psql(d, "postgres", "CREATE DATABASE ondata4_velocita")
            c = pg_veloce.Conn(d, "ondata4_velocita")
            c.autocommit = True
            cartella = RADICE / "db" / "migrations"
            for f in sorted(cartella.glob("*.sql")):
                c._semplice(f.read_text())
            SV.semina(c, SCALA)
            c.execute("VACUUM ANALYZE")
            _PG["db"] = c
            _PG["dir"] = d
    return _PG["db"]


def _serve():
    if _db() is None:
        pytest.skip("Postgres non disponibile")
    return _PG["db"]


SPIA: list = []


@contextlib.contextmanager
def _connetti():
    from tests import pg_veloce
    c = pg_veloce.Conn(_PG["dir"], "ondata4_velocita")
    c.spia = SPIA
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


@pytest.fixture(scope="module")
def cl():
    from starlette.applications import Starlette
    from starlette.testclient import TestClient

    from dealfinder.web import app as A
    _serve()
    prima = (A.connect, A.richiede)
    chi = {"id": 1}
    A.connect = _connetti
    A.richiede = lambda request, permesso: {"id": chi["id"], "role": "commerciante", "email": "salone1@example.it"}
    c = TestClient(Starlette(routes=list(SA.ROTTE), exception_handlers={A.HTTPError: A.http_error}),
                   raise_server_exceptions=False)
    c.chi = chi
    for p in ("/api/studio/prezzi", "/api/studio/crm/fatture", "/api/studio/conti/riepilogo"):   # lavori una tantum
        for _ in range(8):
            c.get(p)
    yield c
    A.connect, A.richiede = prima


def _misura(cl, percorso, volte=2):
    """(millisecondi migliori, query dell'ultima, byte, stato)."""
    tempi = []
    for _ in range(volte):
        SPIA.clear()
        t = time.perf_counter()
        r = cl.get(percorso)
        tempi.append((time.perf_counter() - t) * 1000)
    return min(tempi), len(SPIA), len(r.content), r.status_code


def _ultimo(tabella, colonna="id"):
    return _serve().execute(f"SELECT {colonna} AS x FROM {tabella} WHERE dealer_id=1 ORDER BY id DESC LIMIT 1").fetchone()["x"]


# ------------------------------------------------------------------ 6. dati e indici
def test_dati_grandi_come_chiesto():
    db = _serve()
    n = lambda sql: db.execute(sql).fetchone()["n"]
    assert n("SELECT count(*) AS n FROM dealers") == 20
    assert n("SELECT count(*) AS n FROM gestionale_auto WHERE dealer_id=1 AND stato='in_vendita'") >= 300 * SCALA * 0.99
    assert n("SELECT count(*) AS n FROM studio_lavori WHERE dealer_id=1") == int(2000 * SCALA)
    assert n("SELECT count(*) AS n FROM studio_clienti WHERE dealer_id=1") == int(5000 * SCALA)
    assert n("SELECT count(*) AS n FROM studio_fatture WHERE dealer_id=1") >= int(10000 * SCALA)
    assert n("SELECT count(*) AS n FROM studio_conti_movimenti WHERE dealer_id=1") == int(50000 * SCALA)
    assert n("SELECT count(*) AS n FROM listings") == int(100000 * SCALA)


@pytest.mark.parametrize("indice,tabella", sorted(INDICI.items()))
def test_indice_presente(indice, tabella):
    r = _serve().execute("SELECT tablename FROM pg_indexes WHERE indexname=%s", (indice,)).fetchone()
    assert r and r["tablename"] == tabella


def test_migrazione_rieseguita_non_cambia_niente():
    db = _serve()
    prima = db.execute("SELECT count(*) AS n FROM pg_indexes WHERE schemaname='public'").fetchone()["n"]
    db._semplice(MIGRAZIONE.read_text())
    assert db.execute("SELECT count(*) AS n FROM pg_indexes WHERE schemaname='public'").fetchone()["n"] == prima


def _piano(sql, params=()):
    db = _serve()
    db.execute("SET enable_seqscan = on")
    return "\n".join(r["QUERY PLAN"] for r in db.execute("EXPLAIN " + sql, params))


def test_piano_elenco_fatture_usa_l_indice():
    sql = (f"SELECT {CRM.COLONNE_ELENCO_FATTURE} FROM studio_fatture WHERE dealer_id=%s ORDER BY "
           "(CASE WHEN pagata THEN 1 ELSE 0 END), scadenza NULLS LAST, data DESC, id DESC LIMIT 200")
    p = _piano(sql, (1,))
    assert "studio_fatture_elenco_idx" in p and "Sort" not in p.split("->")[1]


def test_piano_ultimi_clienti_di_un_salone_vecchio():
    """Salone 2 (clienti con id vecchi): niente scorrimento all'indietro di tutti i clienti degli altri saloni."""
    p = _piano("SELECT c.*, NULL AS veicoli FROM studio_clienti c WHERE c.dealer_id=%s ORDER BY c.id DESC LIMIT 50", (2,))
    assert "studio_clienti_recenti_idx" in p


def test_piano_inizio_di_targa():
    p = _piano("SELECT id FROM studio_veicoli WHERE upper(targa) LIKE %s", ("AB12%",))
    assert "studio_veicoli_targa_inizio_idx" in p and "Seq Scan" not in p


def test_piano_somme_dei_conti_solo_indice():
    p = _piano("SELECT categoria, sum(importo) AS s FROM studio_conti_movimenti m WHERE m.dealer_id=%s GROUP BY categoria", (1,))
    assert "studio_conti_movimenti_somme_idx" in p


# ------------------------------------------------------------------ 7. rotte: query (N+1), tempi, dimensione
# (percorso, massimo di query, obiettivo in ms, massimo KB): misurati il 13/12 (vedi rapporto) con un po' di margine
ROTTE = [
    ("/api/studio/info", 6, 200, 5), ("/api/studio/giornata", 90, 500, 30), ("/api/studio/briefing", 30, 500, 30),
    ("/api/studio/riepilogo", 8, 200, 20), ("/api/studio/avvisi", 3, 200, 20), ("/api/studio/lavori", 6, 200, 40),
    ("/api/studio/agenda", 3, 200, 40), ("/api/studio/clienti", 2, 200, 40), ("/api/studio/magazzino", 3, 200, 120),
    ("/api/studio/ordini", 2, 200, 60), ("/api/studio/stock", 4, 200, 250), ("/api/studio/conti", 18, 200, 10),
    ("/api/studio/impostazioni", 2, 200, 5), ("/api/studio/prezzi", 30, 600, 200), ("/api/studio/prezzi/controllo", 6, 200, 60),
    ("/api/studio/posta", 3, 200, 60), ("/api/studio/notifiche", 4, 200, 10), ("/api/studio/crm/trattative", 3, 200, 150),
    ("/api/studio/crm/fatture", 15, 200, 300), ("/api/studio/crm/scadenze", 6, 200, 50),
    ("/api/studio/officina/consegne", 16, 200, 40), ("/api/studio/officina/arrivi", 9, 200, 40),
    ("/api/studio/officina/carico", 7, 200, 10), ("/api/studio/officina/movimenti", 2, 200, 60),
    ("/api/studio/officina/scadenze?limite=40", 4, 200, 60), ("/api/studio/officina/agenda_meccanici", 3, 200, 10),
    ("/api/studio/conti/riepilogo", 35, 200, 15), ("/api/studio/conti/movimenti", 4, 200, 60),
    ("/api/studio/conti/auto", 2, 200, 60), ("/api/studio/portali", 10, 200, 200), ("/api/studio/b2b", 9, 200, 15),
    ("/api/studio/permuta", 4, 200, 10), ("/api/studio/su_misura", 6, 200, 20), ("/api/studio/tutto/memoria", 8, 200, 15),
    ("/api/studio/sito", 3, 200, 10), ("/api/studio/social", 4, 200, 10), ("/api/studio/video", 8, 200, 60),
]
RICERCA = ["/api/studio/clienti?testo=rossi", "/api/studio/stock?stato=tutte&testo=panda",
           "/api/studio/lavori?stato=tutti&limite=8&testo=rossi", "/api/studio/clienti?testo=V000123",
           "/api/studio/lavori?stato=tutti&limite=8&testo=V000123", "/api/studio/stock?stato=tutte&testo=G000123"]


@pytest.mark.parametrize("percorso,max_q,obiettivo,max_kb", ROTTE)
def test_rotta_query_tempo_e_peso(cl, percorso, max_q, obiettivo, max_kb):
    ms, q, byte, st = _misura(cl, percorso)
    assert st == 200, percorso
    assert q <= max_q, f"{percorso}: {q} query (massimo {max_q}): N+1?"
    assert byte <= max_kb * 1024, f"{percorso}: {byte / 1024:.0f} KB"
    assert ms <= obiettivo * LENTO, f"{percorso}: {ms:.0f} ms (obiettivo {obiettivo} ms, soglia larga x{LENTO})"


@pytest.mark.parametrize("percorso", RICERCA)
def test_ricerca_unica(cl, percorso):
    ms, q, byte, st = _misura(cl, percorso)
    assert st == 200 and q <= 5 and byte <= 30 * 1024
    assert ms <= 150 * LENTO, f"{percorso}: {ms:.0f} ms"


def test_dettagli_per_id(cl):
    for p in (f"/api/studio/lavori/{_ultimo('studio_lavori')}", f"/api/studio/crm/clienti/{_ultimo('studio_lavori', 'cliente_id')}",
              f"/api/studio/crm/fatture/{_ultimo('studio_fatture')}", f"/api/studio/posta/{_ultimo('studio_posta')}"):
        ms, q, byte, st = _misura(cl, p)
        assert st == 200 and q <= 16 and ms <= 200 * LENTO, (p, q, ms)


def test_giornata_nessuna_select_ripetuta(cl):
    """Il «buongiorno»: 91 query prima, ~50 ora; la stessa SELECT con gli stessi parametri mai due volte."""
    _misura(cl, "/api/studio/giornata", 1)
    sel = [t for t, *_ in SPIA if t.lstrip().upper().startswith("SELECT")]
    doppie = {t[:120] for t in sel if sel.count(t) > 1}
    assert not doppie, doppie
    assert len(SPIA) <= 90                                                # 25/12: obiettivo, incarichi, clienti abbinati (nessuna lettura ripetuta, ~44 ms in tutto)


def test_briefing_commercianti_letti_una_volta(cl):
    _misura(cl, "/api/studio/briefing", 1)
    assert sum(1 for t, *_ in SPIA if "to_jsonb(d) AS r FROM dealers" in t) <= 1
    b2b = ("'dealers'", "'ricerche_salvate'", "'lead_", "'disiscritti'", "'gestionale_saloni'")
    chieste = [t for t, *_ in SPIA if "to_regclass" in t and any(x in t for x in b2b)]
    assert not [t for t in chieste if "'dealers'" in t]                    # trovata: si ricorda tra le richieste
    assert len(chieste) == len(set(chieste))                               # mancanti: una volta per richiesta (prima 3)


def test_prezzi_pagina_al_massimo_due_gruppi_di_confronti(cl):
    db = _serve()
    db.execute("UPDATE gestionale_auto SET mercato_at = now() - interval '30 days' WHERE dealer_id=1")
    _misura(cl, "/api/studio/prezzi", 1)
    confronti = [t for t, *_ in SPIA if "FROM listings" in t]
    assert len(confronti) <= P.PAGINA_GRUPPI


def test_fatture_elenco_non_porta_l_xml(cl):
    db = _serve()
    db.execute("UPDATE studio_fatture SET xml = repeat('<x>fattura</x>', 1500) WHERE id IN (SELECT id FROM studio_fatture "
               "WHERE dealer_id=1 AND NOT pagata ORDER BY scadenza LIMIT 50)")
    ms, q, byte, st = _misura(cl, "/api/studio/crm/fatture", 1)
    elenco = [t for t, *_ in SPIA if "FROM studio_fatture" in t and "LIMIT 200" in t]
    assert elenco and all("SELECT *" not in t for t in elenco)
    r = cl.get("/api/studio/crm/fatture").json()
    assert any(f["ha_xml"] for f in r["fatture"]) and byte < 400 * 1024


def test_fatture_scrittura_dentro_una_get_si_vede_subito(cl):
    """crm/fatture fa allinea (INSERT) e poi legge: la memo si svuota alla scrittura, la fattura nuova c'è."""
    db = _serve()
    n = db.execute("SELECT max(numero) AS n FROM studio_lavori WHERE dealer_id=1").fetchone()["n"] + 1
    v = db.execute("SELECT id, cliente_id FROM studio_veicoli WHERE dealer_id=1 LIMIT 1").fetchone()
    db.execute("INSERT INTO studio_lavori (dealer_id, numero, cliente_id, veicolo_id, descrizione, stato, fattura_anno, "
               "fattura_numero, fattura_data, pagato) VALUES (1, %s, %s, %s, 'Prova memo', 'fatturato', 2026, %s, "
               "current_date, false)", (n, v["cliente_id"], v["id"], 900000 + n))
    r = cl.get("/api/studio/crm/fatture?testo=" + str(900000 + n)).json()
    assert any(str(900000 + n) in f["numero"] for f in r["fatture"])


def test_saloni_separati_con_la_memo(cl):
    try:
        cl.chi["id"] = 2
        a = cl.get("/api/studio/clienti").json()["clienti"]
        cl.chi["id"] = 1
        b = cl.get("/api/studio/clienti").json()["clienti"]
    finally:
        cl.chi["id"] = 1
    assert a and b and {x["dealer_id"] for x in a} == {2} and {x["dealer_id"] for x in b} == {1}


def test_scadenze_limite_e_totale(cl):
    piena = cl.get("/api/studio/officina/scadenze").json()
    corta = cl.get("/api/studio/officina/scadenze?limite=40").json()
    assert len(corta["scadenze"]) == min(40, piena["totale"]) and corta["totale"] == piena["totale"]
    assert corta["scadenze"] == piena["scadenze"][:len(corta["scadenze"])]
    assert len(piena["scadenze"]) <= 300


def test_scadenze_i_veicoli_saltati_non_avevano_scadenze():
    """Il filtro nuovo salta solo veicoli con entrambe le date scritte e fuori finestra: calcola_scadenze lo conferma."""
    db = _serve()
    oggi = date.today()
    righe = db.execute("SELECT * FROM studio_veicoli WHERE dealer_id=1 AND revisione_entro IS NOT NULL AND tagliando_entro IS NOT NULL "
                       "AND revisione_entro NOT BETWEEN %s AND %s AND tagliando_entro NOT BETWEEN %s AND %s LIMIT 300",
                       (oggi - timedelta(days=60), oggi + timedelta(days=30), oggi - timedelta(days=60),
                        oggi + timedelta(days=30))).fetchall()
    assert righe
    for v in righe:
        for s in OF.calcola_scadenze(dict(v), [{"stato": "fatturato", "descrizione": "Tagliando", "aperto_il": "2026-01-10",
                                                "consegnato_il": "2026-01-10", "km_ingresso": 10000}], oggi):
            assert not (-60 <= (s["entro"] - oggi).days <= 30)


# ------------------------------------------------------------------ 8. strumenti di Jarvis
STRUMENTI = [("lavori", {}, 6), ("lavoro", {"numero": 1}, 10), ("cerca_clienti", {"testo": "rossi"}, 2),
             ("agenda", {"giorno": "oggi"}, 3), ("riepilogo", {}, 8), ("magazzino", {"testo": "filtro"}, 3),
             ("stock", {"stato": "in_vendita"}, 4), ("conti", {"periodo": "mese"}, 18), ("fatture", {}, 15),
             ("scadenze", {"periodo": "mese"}, 6), ("consegne", {}, 16), ("carico_officina", {}, 7),
             ("scadenze_clienti", {"limite": 30}, 4), ("conto_economico", {"periodo": "anno"}, 36), ("banca", {}, 8),
             ("trattative", {}, 3), ("scheda_cliente", {"cliente": "Mario Rossi"}, 13), ("controlla_stock", {}, 6),
             ("cosa_sai_di_me", {}, 6), ("promemoria_elenco", {}, 2)]


@pytest.mark.parametrize("nome,a,max_q", STRUMENTI)
def test_strumento_jarvis(nome, a, max_q):
    from dealfinder.web import studio_cervello as C
    _serve()
    with _connetti() as c:
        C.esegui(c, {"id": 1}, nome, dict(a))
        c.commit()
        SPIA.clear()
        t = time.perf_counter()
        out = C.esegui(c, {"id": 1}, nome, dict(a))
        ms = (time.perf_counter() - t) * 1000
    assert not out.get("errore"), out
    assert len(SPIA) <= max_q, f"{nome}: {len(SPIA)} query"
    assert ms <= 300 * LENTO, f"{nome}: {ms:.0f} ms"


def test_turno_di_jarvis_query_contate():
    from dealfinder.web import studio_cervello as C
    from tests.test_studio_q6 import Modello
    _serve()
    with _connetti() as c:
        SPIA.clear()
        m = Modello([("lavori", {})], "Ecco i lavori.")
        out = C.chiedi(c, {"id": 1, "role": "commerciante"}, "che lavori ho oggi?", crea=m)
    assert out.get("risposta") and len(SPIA) <= 50                         # 25/12: memoria, gusti, incarichi, direzione (~20 ms in tutto)


# ------------------------------------------------------------------ 9. la pagina /studio con la CPU 4 volte più lenta
def _porta_libera():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@pytest.fixture(scope="module")
def server(cl):
    import uvicorn
    from starlette.applications import Starlette
    from starlette.middleware import Middleware
    from starlette.middleware.gzip import GZipMiddleware
    from starlette.routing import Mount
    from starlette.staticfiles import StaticFiles

    from dealfinder.web import app as A
    app = Starlette(routes=list(SA.ROTTE) + [Mount("/static", StaticFiles(directory=A.STATIC))],
                    middleware=[Middleware(GZipMiddleware, minimum_size=800)],
                    exception_handlers={A.HTTPError: A.http_error})
    porta = _porta_libera()
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=porta, log_level="warning"))
    th = threading.Thread(target=srv.run, daemon=True)
    th.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{porta}"
    srv.should_exit = True
    th.join(5)


@pytest.mark.parametrize("schermo", [(390, 844), (1366, 800)])
def test_pagina_studio_cpu_lenta(server, schermo):
    pw = pytest.importorskip("playwright.sync_api")
    with pw.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:                                 # pragma: no cover - senza Chromium
            pytest.skip(f"Chromium non disponibile: {e}")
        ctx = b.new_context(viewport={"width": schermo[0], "height": schermo[1]})
        ctx.add_init_script("try { localStorage.setItem('scovo.token', JSON.stringify('prova')); } catch (e) {}")
        pg = ctx.new_page()
        errori = []
        pg.on("pageerror", lambda e: errori.append(str(e)))
        cdp = ctx.new_cdp_session(pg)
        cdp.send("Emulation.setCPUThrottlingRate", {"rate": 4})
        pg.goto(server + "/studio", wait_until="load")
        pg.wait_for_load_state("networkidle")
        nav = pg.evaluate("""() => { const n = performance.getEntriesByType('navigation')[0];
            const js = performance.getEntriesByType('resource').filter(r => /\\.js/.test(r.name));
            return {dcl: n.domContentLoadedEventEnd, js: js.reduce((s, r) => s + r.decodedBodySize, 0),
                    gz: js.reduce((s, r) => s + r.encodedBodySize, 0), n: js.length}; }""")
        b.close()
    assert not errori, errori
    assert nav["n"] <= 25 and nav["js"] <= 1150 * 1024 and nav["gz"] <= 350 * 1024, nav
    assert nav["dcl"] <= 1000 * LENTO, nav
