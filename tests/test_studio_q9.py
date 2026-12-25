"""Skovo Studio q9: avvisi proattivi (finestre di tempo, silenzio 22-8 del cliente, fusi orari, ora legale, mezzanotte,
niente doppioni, saloni senza permesso, errori isolati), riepilogo e briefing, migrazioni 074/075 e prova di carico.

Con Postgres vero (tests/pg_vero): se non c'è, i test con il database si saltano. Il tempo si fa avanzare con un
orologio finto passato alle automazioni (`adesso`) e spostando le date nel database."""
from __future__ import annotations

import json
import os
import time
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from dealfinder.web import studio_api as SA
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D
from tests import pg_vero

ROMA = ZoneInfo("Europe/Rome")

_PG: dict = {}

DEALERS_SQL = ("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, role TEXT NOT NULL DEFAULT 'commerciante', "
               "active BOOLEAN NOT NULL DEFAULT true, permessi TEXT[] NOT NULL DEFAULT '{auto}')")


def _base(nome, solo_studio_base=False):
    db = pg_vero.nuovo_db(nome)
    if db is None:
        return None
    db.execute(DEALERS_SQL)
    db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
    db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
    if solo_studio_base:                     # un database "di prima" (074-075): per provare 076 su dati vecchi
        pg_vero.migra(db, *pg_vero.MIGRAZIONI_GESTIONALE, "074_studio.sql", "075_studio_venduta_a.sql")
    else:
        pg_vero.migra_studio(db)             # 12/12: tutte le migrazioni di gestionale e Studio (074-084)
    return db


CARICO_SQL = """
INSERT INTO dealers (name, email, permessi) SELECT 'Salone ' || d, 's' || d || '@esempio.it', '{auto,studio}' FROM generate_series(1, {S}) d;
INSERT INTO studio_impostazioni (dealer_id) SELECT id FROM dealers;
INSERT INTO studio_clienti (dealer_id, nome, telefono)
  SELECT d, 'Cliente ' || c, '+39333' || lpad((d * 1000 + c)::text, 7, '0') FROM generate_series(1, {S}) d, generate_series(1, 500) c;
INSERT INTO studio_veicoli (dealer_id, cliente_id, targa, marca, modello, revisione_entro)
  SELECT d, (d - 1) * 500 + c, 'T' || d || 'X' || c, 'Fiat', 'Panda', CURRENT_DATE + (c % 400) - 30
  FROM generate_series(1, {S}) d, generate_series(1, 500) c;
INSERT INTO gestionale_auto (dealer_id, marca, modello, prezzo, comprata_a, stato, in_stock_dal, venduta_il, venduta_a)
  SELECT d, 'Audi', 'A' || (a % 8), 10000 + a * 100, 8000 + a * 100, CASE WHEN a % 3 = 0 THEN 'venduta' ELSE 'in_vendita' END,
         CURRENT_DATE - (a * 3), CASE WHEN a % 3 = 0 THEN now() - (a || ' hours')::interval END, CASE WHEN a % 3 = 0 THEN 9500 + a * 100 END
  FROM generate_series(1, {S}) d, generate_series(1, 40) a;
INSERT INTO studio_lavori (dealer_id, numero, cliente_id, veicolo_id, gestionale_auto_id, descrizione, stato, aperto_il, pronto_il, consegnato_il, pagato)
  SELECT d, k, (d - 1) * 500 + (k % 500) + 1, (d - 1) * 500 + (k % 500) + 1,
         CASE WHEN k % 20 = 0 THEN (d - 1) * 40 + (k % 40) + 1 END, 'Lavoro ' || k,
         s.stato, now() - ((({L} - k) * 4) || ' hours')::interval,
         CASE WHEN s.stato IN ('pronto','consegnato','fatturato') THEN now() - ((({L} - k) * 4 - 20) || ' hours')::interval END,
         CASE WHEN s.stato IN ('consegnato','fatturato') THEN now() - ((({L} - k) * 4 - 30) || ' hours')::interval END, k % 2 = 0
  FROM generate_series(1, {S}) d, generate_series(1, {L}) k,
       LATERAL (SELECT CASE WHEN k % 100 < 45 THEN 'fatturato' WHEN k % 100 < 85 THEN 'consegnato' WHEN k % 100 < 89 THEN 'aperto'
                            WHEN k % 100 < 93 THEN 'in_lavorazione' WHEN k % 100 < 96 THEN 'attesa_ricambi' WHEN k % 100 < 99 THEN 'pronto'
                            ELSE 'annullato' END AS stato) s;
INSERT INTO studio_righe (lavoro_id, dealer_id, tipo, descrizione, quantita, prezzo_unit, costo_unit, stato)
  SELECT l.id, l.dealer_id, CASE WHEN j = 3 AND l.numero % 2 = 0 THEN 'manodopera' WHEN j = 3 THEN 'altro' ELSE 'ricambio' END,
         'Riga ' || j, j, 10.5 * j, 7.25 * j, CASE WHEN l.stato = 'attesa_ricambi' AND j = 1 THEN 'da_ordinare' ELSE 'ok' END
  FROM studio_lavori l, generate_series(1, 3) j;
INSERT INTO studio_ore (lavoro_id, dealer_id, operatore, inizio, fine)
  SELECT l.id, l.dealer_id, 'Op' || (l.numero % 3), l.aperto_il + (j || ' hours')::interval,
         CASE WHEN l.stato = 'in_lavorazione' AND j = 2 THEN NULL ELSE l.aperto_il + (j || ' hours')::interval + interval '50 minutes' END
  FROM studio_lavori l, generate_series(1, 2) j;
INSERT INTO studio_agenda (dealer_id, tipo, titolo, inizio, cliente_id)
  SELECT d, 'officina', 'Appuntamento ' || i, date_trunc('day', now()) + ((i - 150) * 5 || ' hours')::interval, (d - 1) * 500 + (i % 500) + 1
  FROM generate_series(1, {S}) d, generate_series(1, 300) i;
INSERT INTO studio_ricambi (dealer_id, codice, descrizione, quantita, scorta_min, costo, prezzo)
  SELECT d, 'C' || r, 'Ricambio ' || r, r % 7, CASE WHEN r % 10 = 0 THEN 8 ELSE 0 END, 5, 7 FROM generate_series(1, {S}) d, generate_series(1, 150) r;
INSERT INTO studio_ordini (dealer_id, fornitore, stato, inviato_il)
  SELECT d, 'Forn', CASE WHEN o % 3 = 0 THEN 'inviato' ELSE 'arrivato' END, now() - (o || ' days')::interval
  FROM generate_series(1, {S}) d, generate_series(1, 30) o;
INSERT INTO studio_avvisi (dealer_id, tipo, chiave, titolo, letto_il)
  SELECT d, 'lavoro', 'vecchio:' || v, 'Vecchio ' || v, CASE WHEN v % 10 > 0 THEN now() END FROM generate_series(1, {S}) d, generate_series(1, 500) v;
ANALYZE;
"""


def misura(db, fn) -> dict:
    """Tempo di una chiamata: query fatte, tempo del server (EXPLAIN ANALYZE di ogni SELECT) e tempo a muro con pg_vero
    (che lancia un psql per query: ~30 ms l'una, molto più di una connessione vera)."""
    db.eseguite.clear()
    t = time.time()
    fn(db)
    muro = (time.time() - t) * 1000
    fatte = list(db.eseguite)
    server = 0.0
    for q in fatte:
        if q.lower().startswith(("select", "with")):
            try:
                out = pg_vero.psql(db.d, db.db, "EXPLAIN (ANALYZE, FORMAT JSON) " + q)
            except RuntimeError:                 # es. la tabella "appuntamenti" del sito, che qui non c'è
                continue
            p = json.loads(out)[0]
            server += p["Execution Time"] + p.get("Planning Time", 0)
    return {"query": len(fatte), "ms_server": round(server, 1), "ms_muro_pg_vero": round(muro)}


SALONI_CARICO, LAVORI_CARICO = 50, 2000


def _db_carico(force=False):
    if "carico" not in _PG or force:
        db = _base("studio_carico")
        if db is not None:
            t = time.time()
            pg_vero.psql(db.d, db.db, CARICO_SQL.replace("{S}", str(SALONI_CARICO)).replace("{L}", str(LAVORI_CARICO)))
            _PG["carico_s"] = time.time() - t
        _PG["carico"] = db
    return _PG["carico"]


def _misure():
    giorno = D.ora().replace(hour=10, minute=0)                 # di giorno (di notte le automazioni non fanno niente)
    return [
        ("lavori aperti", lambda db: D.lavori(db, 7, {})),
        ("lavori tutti 200", lambda db: D.lavori(db, 7, {"stato": "tutti", "limite": 200})),
        ("totali", lambda db: D.totali(db, 7, (7 - 1) * LAVORI_CARICO + 1999)),
        ("conti mese", lambda db: D.conti(db, 7, {"periodo": "mese"})),
        ("conti anno", lambda db: D.conti(db, 7, {"periodo": "anno"})),
        ("agenda 7 giorni", lambda db: D.agenda(db, 7, {"giorno": "oggi", "giorni": 7})),
        ("automazioni", lambda db: SA.automazioni(db, 7, giorno, cacce=False)),
        ("automazioni (giro dopo)", lambda db: SA.automazioni(db, 7, giorno, cacce=False)),
        ("riepilogo", lambda db: D.riepilogo(db, 7)),
        ("briefing", lambda db: C.briefing(db, 7)),
    ]



# ================================================================== database piccolo per i casi
def _db():
    if "db" not in _PG:
        db = _base("studio_q9")
        if db is not None:
            # come su Render: il server ragiona in UTC (le date "di Roma" vanno chieste esplicitamente)
            pg_vero.psql(db.d, "postgres", "ALTER DATABASE studio_q9 SET timezone TO 'UTC'")
            pg_vero.migra(db, "076_studio_indici.sql")
            pg_vero.migra(db, "074_studio.sql", "076_studio_indici.sql")          # idempotenti: si rieseguono
            pg_vero.psql(db.d, db.db, (
                "INSERT INTO dealers (name, email, role, active, permessi) VALUES "
                "('Officina Uno', 'uno@esempio.it', 'commerciante', true, '{auto,studio}'), "
                "('Officina Due', 'due@esempio.it', 'commerciante', true, '{studio}'), "
                "('Senza Studio', 'tre@esempio.it', 'commerciante', true, '{auto,appuntamenti}'), "
                "('Spenta', 'quattro@esempio.it', 'commerciante', false, '{auto,studio}'), "
                "('Amministratore', 'admin@esempio.it', 'admin', true, '{auto}'), "
                "('Vuota', 'sei@esempio.it', 'commerciante', true, '{}')"))
        _PG["db"] = db
    return _PG["db"]


@pytest.fixture(scope="module")
def db():
    d = _db()
    if d is None:
        pytest.skip("Postgres vero non disponibile")
    return d


TABELLE = ("studio_ore, studio_righe, studio_ordini, studio_agenda, studio_lavori, studio_veicoli, studio_clienti, studio_ricambi, "
           "studio_avvisi, studio_azioni, studio_conversazioni, studio_cacce, studio_impostazioni, gestionale_auto")


def _svuota(db):
    """Un solo psql con DELETE (più veloce di TRUNCATE sulle tabelle quasi vuote dei casi)."""
    pg_vero.psql(db.d, db.db, "; ".join(f"DELETE FROM {t}" for t in TABELLE.split(", ")))


@pytest.fixture
def pg(db):
    _svuota(db)
    return db


GIORNO = date(2026, 12, 15)                     # un martedì qualunque


def T(h=10, m=0, g=None) -> datetime:
    """Ora di Roma del giorno di prova."""
    g = g or GIORNO
    return datetime(g.year, g.month, g.day, h, m, tzinfo=ROMA)


def _cli(db, did=1, tel="+393331112233", nome="Mario Rossi"):
    return db.execute("INSERT INTO studio_clienti (dealer_id, nome, telefono) VALUES (%s, %s, %s) RETURNING id",
                      (did, nome, tel)).fetchone()["id"]


def _app(db, inizio, did=1, cliente=None, stato="fissato", titolo="Tagliando"):
    return db.execute("INSERT INTO studio_agenda (dealer_id, titolo, inizio, cliente_id, stato) VALUES (%s, %s, %s, %s, %s) RETURNING id",
                      (did, titolo, inizio, cliente, stato)).fetchone()["id"]


def _lav(db, did=1, stato="aperto", cliente=None, pronto_il=None, auto=None):
    return db.execute("INSERT INTO studio_lavori (dealer_id, numero, descrizione, stato, cliente_id, pronto_il, gestionale_auto_id) "
                      "SELECT %s, COALESCE(max(numero), 0) + 1, 'Lavoro', %s, %s, %s, %s FROM studio_lavori WHERE dealer_id=%s RETURNING id",
                      (did, stato, cliente, pronto_il, auto, did)).fetchone()["id"]


def _ore(db, lid, inizio, fine=None, did=1):
    return db.execute("INSERT INTO studio_ore (lavoro_id, dealer_id, operatore, inizio, fine) VALUES (%s, %s, 'Luca', %s, %s) RETURNING id",
                      (lid, did, inizio, fine)).fetchone()["id"]


def _ric(db, q, minimo, did=1):
    return db.execute("INSERT INTO studio_ricambi (dealer_id, descrizione, quantita, scorta_min) VALUES (%s, 'Filtro', %s, %s) RETURNING id",
                      (did, q, minimo)).fetchone()["id"]


def _ord(db, stato, inviato_il, did=1):
    return db.execute("INSERT INTO studio_ordini (dealer_id, fornitore, stato, inviato_il) VALUES (%s, 'Ricambi Nord', %s, %s) RETURNING id",
                      (did, stato, inviato_il)).fetchone()["id"]


def _gauto(db, dal, stato="in_vendita", did=1):
    return db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, prezzo, stato, in_stock_dal) "
                      "VALUES (%s, 'Audi', 'A3', 15000, %s, %s) RETURNING id", (did, stato, dal)).fetchone()["id"]


def _veic(db, revisione, did=1, cliente=None):
    return db.execute("INSERT INTO studio_veicoli (dealer_id, cliente_id, targa, marca, modello, revisione_entro) "
                      "VALUES (%s, %s, 'AB' || (random() * 100000)::int || 'CD', 'Fiat', 'Panda', %s) RETURNING id",
                      (did, cliente, revisione)).fetchone()["id"]


def _av(db, did=1) -> list:
    righe = db.execute("SELECT chiave, tipo, titolo, urgente, quando FROM studio_avvisi WHERE dealer_id=%s ORDER BY id", (did,)).fetchall()
    return [{**r, "quando": D.dt(r["quando"])} for r in righe]


def _giro(db, adesso, did=1) -> int:
    return SA.automazioni(db, did, adesso, cacce=False)


# per tipo di avviso: come prepararlo (rispetto all'ora in cui deve scattare) e il prefisso della sua chiave
def _prepara(db, tipo, t):
    if tipo == "agenda":
        _app(db, t + timedelta(minutes=30), cliente=_cli(db))
    elif tipo == "domani":
        _app(db, datetime.combine(t.date() + timedelta(days=1), datetime.min.time(), ROMA) + timedelta(hours=10), cliente=_cli(db))
    elif tipo == "pronto":
        _lav(db, stato="pronto", cliente=_cli(db), pronto_il=t - timedelta(hours=5))
    elif tipo == "ore":
        _ore(db, _lav(db), t - timedelta(hours=14))
    elif tipo == "scorta":
        _ric(db, 1, 3)
    elif tipo == "ordine":
        _ord(db, "inviato", t - timedelta(days=4))
    elif tipo == "ferma":
        _gauto(db, t.date() - timedelta(days=61))
    elif tipo == "revisione":
        _veic(db, t.date() + timedelta(days=10), cliente=_cli(db))


PREFISSI = {"agenda": "agenda:", "domani": "domani:", "pronto": "pronto:", "ore": "ore:", "scorta": "scorta:", "ordine": "ordine:",
            "ferma": "ferma60:", "revisione": "revisione:"}
TIPI = list(PREFISSI)
URGENTI = {"agenda", "ore"}


# ================================================================== senza database: silenzio 22-8 e ora legale
@pytest.mark.parametrize("h", range(24))
@pytest.mark.parametrize("m", [0, 59])
def test_in_silenzio_ogni_ora(h, m):
    assert D.in_silenzio(T(h, m)) is (h >= 22 or h < 8)


GIORNI_SPECIALI = [date(2026, 12, 15), date(2026, 3, 29), date(2026, 10, 25), date(2026, 12, 31)]


@pytest.mark.parametrize("g", GIORNI_SPECIALI, ids=str)
@pytest.mark.parametrize("h", range(0, 24, 1))
def test_fine_silenzio(g, h):
    t = T(h, 30, g) if not (g == date(2026, 3, 29) and h == 2) else T(3, 30, g)       # le 2:30 del 29/3 non esistono
    f = D.fine_silenzio(t)
    assert f >= t and not D.in_silenzio(f)
    if not D.in_silenzio(t):
        assert f == t
    else:
        atteso = g if t.hour < 8 else g + timedelta(days=1)
        assert (f.date(), f.hour, f.minute) == (atteso, 8, 0)
        # l'offset giusto per quel giorno (CET +1 d'inverno, CEST +2 d'estate)
        estate = date(2026, 3, 29) <= atteso < date(2026, 10, 25)
        assert f.utcoffset() == timedelta(hours=2 if estate else 1)


@pytest.mark.parametrize("utc,atteso", [
    (datetime(2026, 12, 15, 21, 30, tzinfo=timezone.utc), datetime(2026, 12, 16, 8, 0, tzinfo=ROMA)),    # 22:30 a Roma
    (datetime(2026, 12, 15, 20, 59, tzinfo=timezone.utc), datetime(2026, 12, 15, 21, 59, tzinfo=ROMA)),  # 21:59: ancora giorno
    (datetime(2026, 7, 15, 5, 59, tzinfo=timezone.utc), datetime(2026, 7, 15, 8, 0, tzinfo=ROMA)),       # 07:59 d'estate
    (datetime(2026, 7, 15, 6, 0, tzinfo=timezone.utc), datetime(2026, 7, 15, 8, 0, tzinfo=ROMA)),        # 08:00 d'estate
    (datetime(2026, 12, 31, 23, 0, tzinfo=timezone.utc), datetime(2027, 1, 1, 8, 0, tzinfo=ROMA)),       # capodanno
])
def test_fine_silenzio_da_orologio_utc(utc, atteso):
    assert D.fine_silenzio(utc) == atteso


class _ConnVietata:
    """Una connessione che non deve essere usata (di notte le automazioni non leggono niente)."""
    eseguite = 0

    def execute(self, *a, **k):
        raise AssertionError("query di notte")

    def commit(self):
        pass

    def rollback(self):
        pass


@pytest.mark.parametrize("h", [22, 23, 0, 1, 2, 3, 4, 5, 6, 7])
def test_di_notte_niente_query_ne_avvisi(h):
    assert SA.automazioni(_ConnVietata(), 1, T(h, 15)) == 0
    assert SA.giro(_ConnVietata(), T(h, 15)) == {"saloni": 0, "avvisi": 0, "errori": []}


def _totali_come_prima(righe, ore, tariffa, aliquota):
    """Il conto di totali() com'era prima di q9 (riscritto a mano per confronto)."""
    righe = list(righe)
    if not any(r["tipo"] == "manodopera" for r in righe) and ore > 0:
        righe.append({"tipo": "manodopera", "quantita": round(ore, 2), "prezzo_unit": tariffa, "costo_unit": None})
    # unione con q1: in Decimal con arrotondamento commerciale (come la fattura elettronica), non float + round()
    from decimal import ROUND_HALF_UP, Decimal
    cent = lambda v: v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    # ondata 3 (officina-conti): ogni riga al centesimo PRIMA di sommare, come PrezzoTotale nell'XML della fattura
    imp = sum((cent(Decimal(str(r["quantita"])) * Decimal(str(r["prezzo_unit"]))) for r in righe), Decimal("0.00"))
    iva = cent(imp * Decimal(str(aliquota)) / 100)
    return float(imp), float(iva), float(imp + iva)


@pytest.mark.parametrize("righe,ore", [
    ([], 0.0), ([], 1.5), ([{"tipo": "ricambio", "quantita": 2, "prezzo_unit": 10.4, "costo_unit": 8}], 0.0),
    ([{"tipo": "ricambio", "quantita": 1, "prezzo_unit": 39, "costo_unit": 30}], 1.25),
    ([{"tipo": "manodopera", "quantita": 2, "prezzo_unit": 45, "costo_unit": None}], 3.0),          # manodopera a mano: ore ignorate
    ([{"tipo": "altro", "quantita": 0.33, "prezzo_unit": 33.33, "costo_unit": None}], 0.01),
    ([{"tipo": "ricambio", "quantita": 3, "prezzo_unit": 0.1, "costo_unit": 0.05}] * 7, 0.0),
    ([{"tipo": "ricambio", "quantita": 1, "prezzo_unit": 1234.56, "costo_unit": 1000}], 12.34),
])
def test_calcola_totali_come_prima(righe, ore):
    imp = {"tariffa_oraria": 47.5, "aliquota_iva": 22}
    t = D.calcola_totali(righe, ore, imp)
    assert (t["imponibile"], t["iva"], t["totale"]) == _totali_come_prima(righe, ore, 47.5, 22)


# ================================================================== un tipo di avviso alla volta (Postgres vero)
@pytest.mark.parametrize("minuti,atteso", [(-5, 0), (0, 0), (1, 1), (30, 1), (119, 1), (120, 1), (121, 0), (180, 0)])
def test_agenda_finestra_2_ore(pg, minuti, atteso):
    _app(pg, T(10) + timedelta(minutes=minuti), cliente=_cli(pg))
    assert _giro(pg, T(10)) == atteso
    if atteso:
        a = _av(pg)[0]
        assert a["urgente"] and a["titolo"].startswith(f"Alle {(T(10) + timedelta(minutes=minuti)).strftime('%H:%M')}")


@pytest.mark.parametrize("h", range(24))
def test_agenda_ogni_ora_del_giorno(pg, h):
    _app(pg, T(h) + timedelta(minutes=60), cliente=_cli(pg))
    assert _giro(pg, T(h)) == (0 if (h >= 22 or h < 8) else 1)


@pytest.mark.parametrize("stato", ["fatto", "annullato"])
def test_agenda_non_fissati_niente(pg, stato):
    _app(pg, T(11), stato=stato)
    assert _giro(pg, T(10)) == 0


@pytest.mark.parametrize("h", range(24))
def test_sera_prima_dalle_17_alle_22(pg, h):
    _app(pg, T(10, g=GIORNO + timedelta(days=1)), cliente=_cli(pg))
    n = _giro(pg, T(h))
    assert n == (1 if 17 <= h < 22 else 0)
    if n:
        assert _av(pg)[0]["chiave"] == f"domani:{GIORNO.isoformat()}" and "1 cliente in agenda" in _av(pg)[0]["titolo"]


@pytest.mark.parametrize("quando,conta", [
    (T(0, 30, GIORNO + timedelta(days=1)), True),       # domani 00:30 di Roma = oggi 23:30 UTC: è domani
    (T(0, 0, GIORNO + timedelta(days=1)), True),
    (T(23, 59, GIORNO + timedelta(days=1)), True),
    (T(23, 30), False),                                 # stasera
    (T(0, 30, GIORNO + timedelta(days=2)), False),      # dopodomani 00:30 = domani 23:30 UTC: NON è domani
])
def test_sera_prima_giorno_di_roma_non_utc(pg, quando, conta):
    _app(pg, quando, cliente=_cli(pg))
    assert _giro(pg, T(18)) == (1 if conta else 0)


def test_sera_prima_senza_telefono_o_gia_preparato(pg):
    _app(pg, T(10, g=GIORNO + timedelta(days=1)), cliente=_cli(pg, tel=None))
    a = _app(pg, T(11, g=GIORNO + timedelta(days=1)), cliente=_cli(pg, tel="+39333000"))
    pg.execute("UPDATE studio_agenda SET promemoria_il = now() WHERE id=%s", (a,))
    assert _giro(pg, T(18)) == 0


@pytest.mark.parametrize("ore_fa,con_cliente,atteso", [
    (1, True, 0), (1.99, True, 0), (2.02, True, 1), (5, True, 1), (48, True, 1),
    (5, False, 0), (48, False, 0),                       # auto del salone: nessun cliente da avvisare
])
def test_lavori_pronti_da_2_ore(pg, ore_fa, con_cliente, atteso):
    _lav(pg, stato="pronto", cliente=_cli(pg) if con_cliente else None, pronto_il=T(12) - timedelta(hours=ore_fa))
    assert _giro(pg, T(12)) == atteso


@pytest.mark.parametrize("ore_fa,chiusa,atteso", [(9, False, 0), (9.98, False, 0), (10.02, False, 1), (30, False, 1), (30, True, 0)])
def test_ore_dimenticate_da_10_ore(pg, ore_fa, chiusa, atteso):
    ini = T(19) - timedelta(hours=ore_fa)
    _ore(pg, _lav(pg), ini, ini + timedelta(hours=1) if chiusa else None)
    assert _giro(pg, T(19)) == atteso
    if atteso:
        assert _av(pg)[0]["urgente"]


@pytest.mark.parametrize("q,minimo,atteso", [(0, 0, 0), (5, 0, 0), (1, 2, 1), (2, 2, 1), (3, 2, 0), (0, 1, 1)])
def test_scorta(pg, q, minimo, atteso):
    _ric(pg, q, minimo)
    assert _giro(pg, T(9)) == atteso
    assert D.riepilogo(pg, 1)["ricambi_sotto_scorta"] == atteso                    # stesso conto nel riepilogo
    assert D.magazzino(pg, 1, {})["sotto_scorta"] == atteso


@pytest.mark.parametrize("stato,giorni,atteso", [("inviato", 2, 0), ("inviato", 2.99, 0), ("inviato", 3.01, 1), ("arrivato", 10, 0),
                                                 ("bozza", 10, 0)])
def test_ordini_in_ritardo(pg, stato, giorni, atteso):
    _ord(pg, stato, T(9) - timedelta(days=giorni))
    assert _giro(pg, T(9)) == atteso


@pytest.mark.parametrize("giorni,stato,atteso", [(59, "in_vendita", 0), (60, "in_vendita", 0), (61, "in_vendita", 1),
                                                 (200, "in_vendita", 1), (100, "venduta", 0), (100, "bozza", 0)])
def test_auto_ferme_60_giorni(pg, giorni, stato, atteso):
    _gauto(pg, GIORNO - timedelta(days=giorni), stato)
    assert _giro(pg, T(9)) == atteso


@pytest.mark.parametrize("giorni,atteso", [(-1, 0), (0, 1), (15, 1), (30, 1), (31, 0)])
def test_revisioni_entro_30_giorni(pg, giorni, atteso):
    _veic(pg, GIORNO + timedelta(days=giorni), cliente=_cli(pg))
    _veic(pg, GIORNO + timedelta(days=5))                                            # senza cliente: niente
    assert _giro(pg, T(9)) == atteso


# ------------------------------------------------------------------ silenzio, doppioni e mezzanotte per ogni tipo
@pytest.mark.parametrize("tipo", TIPI)
@pytest.mark.parametrize("notte", [0, 1, 2])
def test_silenzio_poi_avviso_alle_8(pg, tipo, notte):
    if tipo == "domani":
        giorno, notti = T(21), [T(22), T(23, 30), T(23, 59)]
    else:
        giorno, notti = T(8), [T(6, 31), T(7), T(7, 59)]
    _prepara(pg, tipo, giorno)
    assert _giro(pg, notti[notte]) == 0 and _av(pg) == []
    assert _giro(pg, giorno) == 1
    a = _av(pg)[0]
    assert a["chiave"].startswith(PREFISSI[tipo]) and a["quando"] == giorno and a["urgente"] is (tipo in URGENTI)


@pytest.mark.parametrize("tipo", TIPI)
def test_niente_doppioni_nella_giornata(pg, tipo):
    t = T(21) if tipo == "domani" else T(8)
    _prepara(pg, tipo, t)
    assert _giro(pg, t) == 1
    for dopo in (0, 5, 25, 55):
        assert _giro(pg, t + timedelta(minutes=dopo)) == 0
    assert len(_av(pg)) == 1


@pytest.mark.parametrize("tipo", ["pronto", "ore", "ordine", "ferma", "revisione"])
def test_dopo_mezzanotte_niente_doppioni(pg, tipo):
    """Le cose "una volta per oggetto" non tornano il giorno dopo (solo la scorta è un riassunto al giorno)."""
    _prepara(pg, tipo, T(21))
    assert _giro(pg, T(21, 55)) == 1
    assert _giro(pg, T(8, 0, GIORNO + timedelta(days=1))) == 0
    assert _giro(pg, T(12, 0, GIORNO + timedelta(days=2))) == 0


def test_scorta_un_avviso_al_giorno_anche_a_mezzanotte(pg):
    _ric(pg, 0, 2)
    passi = [T(21), T(21, 55), T(22), T(23, 59), T(0, 0, GIORNO + timedelta(days=1)), T(0, 1, GIORNO + timedelta(days=1)),
             T(7, 59, GIORNO + timedelta(days=1)), T(8, 0, GIORNO + timedelta(days=1)), T(8, 5, GIORNO + timedelta(days=1))]
    assert [_giro(pg, t) for t in passi] == [1, 0, 0, 0, 0, 0, 0, 1, 0]
    assert [a["chiave"] for a in _av(pg)] == ["scorta:2026-12-15", "scorta:2026-12-16"]


def test_revisione_non_torna_a_capodanno(pg):
    """Prima la chiave conteneva l'anno di OGGI: la stessa scadenza del 10/1 avvisava a dicembre e di nuovo a gennaio."""
    _veic(pg, date(2027, 1, 10), cliente=_cli(pg))
    assert _giro(pg, T(9, 0, date(2026, 12, 20))) == 1
    assert _giro(pg, T(9, 0, date(2027, 1, 2))) == 0
    # rinnovata: la scadenza nuova avvisa di nuovo, una volta
    pg.execute("UPDATE studio_veicoli SET revisione_entro = '2029-01-10'")
    assert _giro(pg, T(9, 0, date(2028, 12, 20))) == 1


def test_chiave_agenda_stabile_con_ogni_fuso_del_server(pg, db):
    _app(pg, T(11), cliente=_cli(pg))
    try:
        for tz in ("UTC", "America/New_York", "Asia/Tokyo", "Europe/Rome"):
            pg_vero.psql(db.d, "postgres", f"ALTER DATABASE studio_q9 SET timezone TO '{tz}'")
            assert _giro(pg, T(10)) == (1 if tz == "UTC" else 0), tz
            assert _giro(pg, T(10).astimezone(timezone.utc)) == 0                      # anche con l'orologio in UTC
    finally:
        pg_vero.psql(db.d, "postgres", "ALTER DATABASE studio_q9 SET timezone TO 'UTC'")
    assert len(_av(pg)) == 1 and _av(pg)[0]["titolo"].startswith("Alle 11:00")


def test_appuntamento_spostato_avvisa_di_nuovo(pg):
    a = _app(pg, T(11), cliente=_cli(pg))
    assert _giro(pg, T(10)) == 1
    D.sposta_appuntamento(pg, 1, {"id": a, "quando": "2026-12-15 15:00"})
    assert _giro(pg, T(10, 30)) == 0
    assert _giro(pg, T(13, 30)) == 1
    assert [x["titolo"][:9] for x in _av(pg)] == ["Alle 15:0"]          # 23/12: quello delle 11 non vale più e sparisce


@pytest.mark.parametrize("adesso,inizio,atteso", [
    (T(8, 0, date(2026, 3, 29)), T(10, 0, date(2026, 3, 29)), 1),      # primo giorno di ora legale
    (T(8, 0, date(2026, 3, 29)), T(10, 1, date(2026, 3, 29)), 0),
    (T(8, 30, date(2026, 10, 25)), T(10, 29, date(2026, 10, 25)), 1),  # primo giorno di ora solare
    (T(8, 30, date(2026, 10, 25)), T(10, 31, date(2026, 10, 25)), 0),
    (T(21, 0, date(2026, 3, 28)), T(22, 30, date(2026, 3, 28)), 1),
    (T(21, 0, date(2026, 10, 24)), T(23, 0, date(2026, 10, 24)), 1),
])
def test_agenda_col_cambio_dell_ora(pg, adesso, inizio, atteso):
    _app(pg, inizio, cliente=_cli(pg))
    assert _giro(pg, adesso) == atteso
    if atteso:
        assert _av(pg)[0]["titolo"].startswith(f"Alle {inizio.strftime('%H:%M')}")


@pytest.mark.parametrize("adesso,conta", [(T(18, 0, date(2026, 3, 28)), 2), (T(18, 0, date(2026, 10, 24)), 2)])
def test_sera_prima_col_cambio_dell_ora(pg, adesso, conta):
    domani = adesso.date() + timedelta(days=1)
    _app(pg, T(0, 30, domani), cliente=_cli(pg))
    _app(pg, T(23, 30, domani), cliente=_cli(pg, tel="+393330000001"))
    _app(pg, T(0, 30, domani + timedelta(days=1)), cliente=_cli(pg, tel="+393330000002"))
    assert _giro(pg, adesso) == 1
    assert f"{conta} clienti" in _av(pg)[0]["titolo"]


# ------------------------------------------------------------------ saloni: permessi (TEXT[]), errori isolati
def test_saloni_con_studio(db):
    ids = [r["id"] for r in db.execute(SA.SALONI_SQL).fetchall()]
    assert ids == [1, 2, 5]                       # 3 senza permesso, 4 spento, 6 permessi vuoti; 5 amministratore
    tipo = db.execute("SELECT format_type(atttypid, atttypmod) AS t FROM pg_attribute WHERE attrelid='dealers'::regclass "
                      "AND attname='permessi'").fetchone()["t"]
    assert tipo == "text[]"


def test_giro_errore_di_un_salone_non_ferma_gli_altri(pg):
    for did in (1, 2, 3, 5):
        _ric(pg, 0, 2, did=did)
    fatti = []

    def fai(conn, did, adesso):
        fatti.append(did)
        if did == 1:
            raise RuntimeError("salone rotto")
        return SA.automazioni(conn, did, adesso, cacce=False)
    out = SA.giro(pg, T(9), fai=fai)
    assert out == {"saloni": 3, "avvisi": 2, "errori": [1]} and fatti == [1, 2, 5]
    assert _av(pg, 1) == [] and len(_av(pg, 2)) == 1 and _av(pg, 3) == [] and len(_av(pg, 5)) == 1


def test_un_controllo_che_sbaglia_non_ferma_gli_altri(pg, monkeypatch):
    _ric(pg, 0, 2)
    _gauto(pg, GIORNO - timedelta(days=90))
    _ord(pg, "inviato", T(9) - timedelta(days=5))
    vero = D.avviso

    def avviso(conn, did, tipo, chiave, *a, **k):
        if tipo == "ferma":
            raise RuntimeError("rotto")
        return vero(conn, did, tipo, chiave, *a, **k)
    monkeypatch.setattr(D, "avviso", avviso)
    assert _giro(pg, T(9)) == 2
    assert sorted(a["chiave"].split(":")[0] for a in _av(pg)) == ["ordine", "scorta"]


def test_giro_vero_con_cacce_senza_rete(pg):
    _ric(pg, 0, 2)
    out = SA.giro(pg, T(9))                       # nessuna caccia salvata: G.giro_cacce non va in rete
    assert out["errori"] == [] and out["avvisi"] == 1


def test_avvisi_api_dice_silenzio(pg, monkeypatch):
    monkeypatch.setattr(SA.C, "azione_in_attesa", lambda conn, did, da=None: None)   # ondata4-giornata: azione_in_attesa ha anche «da» (l'apparecchio)
    for h, sil in ((23, True), (7, True), (8, False), (21, False)):
        monkeypatch.setattr(D, "ora", lambda h=h: T(h))
        assert SA._avvisi(pg, 1, {})["silenzio"] is sil


# ================================================================== riepilogo, briefing, lavori senza N+1
def _totali_vecchi(db, did, lid):
    imp = D.impostazioni(db, did)
    righe = [D._riga(r) for r in db.execute("SELECT * FROM studio_righe WHERE lavoro_id=%s AND dealer_id=%s ORDER BY id",
                                            (lid, did)).fetchall()]
    return _totali_come_prima(righe, D.ore_lavorate(db, lid), float(imp["tariffa_oraria"]), float(imp["aliquota_iva"]))[2]


def test_lavori_totali_in_poche_query_e_uguali_a_prima(pg):
    pg.execute("INSERT INTO studio_lavori (dealer_id, numero, descrizione, stato) SELECT 1, k, 'L' || k, "
               "CASE WHEN k % 4 = 0 THEN 'pronto' ELSE 'aperto' END FROM generate_series(1, 40) k")
    pg.execute("INSERT INTO studio_righe (lavoro_id, dealer_id, tipo, descrizione, quantita, prezzo_unit) "
               "SELECT l.id, 1, CASE WHEN j = 2 AND l.numero % 3 = 0 THEN 'manodopera' ELSE 'ricambio' END, 'R', j * 0.5, 12.345 * j "
               "FROM studio_lavori l, generate_series(1, 3) j WHERE l.numero % 5 <> 0")
    pg.execute("INSERT INTO studio_ore (lavoro_id, dealer_id, inizio, fine) SELECT id, 1, now() - interval '3 hours', "
               "now() - interval '1 hour' - (numero || ' minutes')::interval FROM studio_lavori WHERE numero % 2 = 0")
    # un lavoro di un altro salone con ore: non deve contare
    altro = _lav(pg, did=2)
    _ore(pg, altro, T(8), T(18), did=2)
    pg.eseguite.clear()
    out = D.lavori(pg, 1, {"limite": 200})["lavori"]
    # 7 fisse (mai una per scheda). Prima: 1 + 3 x 40. Ondata 3 (officina-conti): +1 query fissa, i totali delle schede fatturate dal loro XML
    assert len(out) == 40 and len(pg.eseguite) <= 7, len(pg.eseguite)
    for x in out:
        assert x["totale"] == _totali_vecchi(pg, 1, x["id"]), x["numero"]
    assert D.totali(pg, 1, altro)["totale"] == 0                                    # la scheda d'altri non si somma


def test_conti_e_riepilogo_contano_oltre_200_lavori(pg):
    pg.execute("INSERT INTO studio_lavori (dealer_id, numero, descrizione, stato) SELECT 1, k, 'L', "
               "CASE WHEN k <= 10 THEN 'pronto' WHEN k <= 15 THEN 'attesa_ricambi' WHEN k > 250 THEN 'fatturato' ELSE 'aperto' END "
               "FROM generate_series(1, 260) k")
    pg.execute("INSERT INTO studio_righe (lavoro_id, dealer_id, descrizione, quantita, prezzo_unit) SELECT id, 1, 'R', 1, 100 FROM studio_lavori")
    c = D.conti(pg, 1, {"periodo": "mese"})
    assert c["lavori_aperti"] == 250 and c["valore_lavori_aperti"] == 250 * 122.0
    r = D.riepilogo(pg, 1)
    assert r["lavori_aperti"] == 250 and len(r["lavori_pronti_da_avvisare"]) == 10 and len(r["lavori_in_attesa_ricambi"]) == 5


def test_riepilogo_stock_senza_tetto(pg):
    pg.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, prezzo, in_stock_dal) "
               "SELECT 1, 'Fiat', 'Uno', 5000, CURRENT_DATE - k FROM generate_series(1, 320) k")
    r = D.riepilogo(pg, 1)
    assert r["auto_in_vendita"] == 320 and r["auto_ferme_oltre_60"] == 261                 # «ferme da 60 giorni»: il sessantesimo conta


@pytest.mark.parametrize("ora_,attesa", [
    (8, "il primo alle 09:00"), (9, "il primo alle 09:00"), (12, "il prossimo alle 16:00"),
    (16, "il prossimo alle 16:00"), (17, "per oggi sono finiti"), (20, "per oggi sono finiti"),
])
def test_briefing_dice_il_prossimo_appuntamento(pg, monkeypatch, ora_, attesa):
    oggi = D.ora().date()
    monkeypatch.setattr(D, "ora", lambda: datetime(oggi.year, oggi.month, oggi.day, ora_, 0, tzinfo=ROMA))
    _app(pg, T(9, 0, oggi), cliente=_cli(pg, nome="Anna"))
    _app(pg, T(16, 0, oggi), cliente=_cli(pg, nome="Bruno", tel="+393330000009"))
    _app(pg, T(11, 0, oggi), stato="annullato")
    b = C.briefing(pg, 1)
    assert "Oggi hai 2 appuntamenti" in b["risposta"] or "Oggi avevi 2 appuntamenti" in b["risposta"]
    assert attesa in b["risposta"], b["risposta"]


def test_briefing_agenda_libera_e_scorta_zero(pg):
    _ric(pg, 0, 0)                                    # senza scorta minima: non è "sotto scorta"
    b = C.briefing(pg, 1)
    assert "l'agenda è libera" in b["risposta"] and "sotto scorta" not in b["risposta"]


# ================================================================== migrazioni: idempotenza, vincoli, ON DELETE
@pytest.mark.parametrize("sql", [
    "INSERT INTO studio_lavori (dealer_id, numero, descrizione, stato) VALUES (1, 1, 'x', 'finito')",
    "INSERT INTO studio_lavori (dealer_id, numero, descrizione) VALUES (1, 0, 'x')",
    "INSERT INTO studio_agenda (dealer_id, titolo, inizio, stato) VALUES (1, 'x', now(), 'boh')",
    "INSERT INTO studio_agenda (dealer_id, titolo, inizio, tipo) VALUES (1, 'x', now(), 'pranzo')",
    "INSERT INTO studio_agenda (dealer_id, titolo, inizio, durata_min) VALUES (1, 'x', now(), 0)",
    "INSERT INTO studio_ordini (dealer_id, stato) VALUES (1, 'perso')",
    "INSERT INTO studio_azioni (dealer_id, strumento, riassunto, stato) VALUES (1, 'x', 'x', 'forse')",
    "INSERT INTO studio_cacce (dealer_id, paese, nome) VALUES (1, 'FR', 'x')",
    "INSERT INTO studio_agenda (dealer_id, titolo, inizio, lavoro_id) VALUES (1, 'x', now(), 999999)",
])
def test_vincoli_rifiutano_valori_sbagliati(pg, sql):
    with pytest.raises(RuntimeError):
        pg.execute(sql)


def test_vincoli_righe_e_ore(pg):
    lid = _lav(pg)
    for sql in ("INSERT INTO studio_righe (lavoro_id, dealer_id, descrizione, tipo) VALUES (%s, 1, 'x', 'regalo')",
                "INSERT INTO studio_righe (lavoro_id, dealer_id, descrizione, stato) VALUES (%s, 1, 'x', 'perso')",
                "INSERT INTO studio_ore (lavoro_id, dealer_id, inizio, fine) VALUES (%s, 1, now(), now() - interval '1 hour')"):
        with pytest.raises(RuntimeError):
            pg.execute(sql, (lid,))


def test_on_delete(pg):
    c = _cli(pg)
    lid = _lav(pg, cliente=c)
    rid = _ric(pg, 5, 0)
    pg.execute("INSERT INTO studio_righe (lavoro_id, dealer_id, descrizione, ricambio_id) VALUES (%s, 1, 'Filtro', %s)", (lid, rid))
    _ore(pg, lid, T(8), T(9))
    a = pg.execute("INSERT INTO studio_agenda (dealer_id, titolo, inizio, lavoro_id, cliente_id) VALUES (1, 'x', now(), %s, %s) RETURNING id",
                   (lid, c)).fetchone()["id"]
    pg.execute("DELETE FROM studio_ricambi WHERE id=%s", (rid,))
    assert pg.execute("SELECT ricambio_id FROM studio_righe").fetchone()["ricambio_id"] is None
    pg.execute("DELETE FROM studio_clienti WHERE id=%s", (c,))
    assert pg.execute("SELECT cliente_id FROM studio_lavori WHERE id=%s", (lid,)).fetchone()["cliente_id"] is None
    pg.execute("DELETE FROM studio_lavori WHERE id=%s", (lid,))
    assert pg.execute("SELECT count(*) AS n FROM studio_righe").fetchone()["n"] == 0
    assert pg.execute("SELECT count(*) AS n FROM studio_ore").fetchone()["n"] == 0
    assert pg.execute("SELECT lavoro_id FROM studio_agenda WHERE id=%s", (a,)).fetchone()["lavoro_id"] is None


def test_cancellare_un_salone_cancella_tutto_il_suo(db):
    _svuota(db)
    did = db.execute("INSERT INTO dealers (name, email, permessi) VALUES ('Da togliere', 'via@esempio.it', '{studio}') RETURNING id").fetchone()["id"]
    try:
        l = D.apri_lavoro(db, did, {"descrizione": "Freni", "cliente": "Pippo", "targa": "ZZ999ZZ"})
        D.aggiungi_riga(db, did, {"_id": l["id"], "descrizione": "Pastiglie", "costo": 20})
        D.ore_inizia(db, did, {"_id": l["id"]})
        D.crea_appuntamento(db, did, {"quando": "2026-12-20 09:00", "cliente": "Pippo"})
        D.carica_ricambio(db, did, {"descrizione": "Olio", "quantita": 1})
        D.avviso(db, did, "lavoro", "prova", "Prova")
    finally:
        db.execute("DELETE FROM dealers WHERE id=%s", (did,))
    for t in TABELLE.split(", "):
        assert db.execute(f"SELECT count(*) AS n FROM {t}").fetchone()["n"] == 0, t


def test_075_su_dati_vecchi_non_validi_non_si_blocca():
    """I vincoli sono NOT VALID: una riga vecchia fuori regola non ferma la migrazione all'avvio (e si rilancia)."""
    db = _base("studio_q9_vecchio", solo_studio_base=True)
    if db is None:
        pytest.skip("Postgres vero non disponibile")
    db.execute("INSERT INTO dealers (name, email) VALUES ('A', 'a@esempio.it')")
    db.execute("INSERT INTO studio_lavori (dealer_id, numero, descrizione, stato) VALUES (1, 1, 'x', 'stato_strano')")
    db.execute("INSERT INTO studio_agenda (dealer_id, titolo, inizio, lavoro_id) VALUES (1, 'x', now(), 424242)")
    pg_vero.migra(db, "076_studio_indici.sql", "076_studio_indici.sql", "074_studio.sql")
    n = db.execute("SELECT count(*) AS n FROM pg_constraint WHERE conname LIKE 'studio\\_%%\\_chk' OR conname LIKE 'studio\\_%%\\_fk'").fetchone()["n"]
    assert n == 13
    idx = {r["indexname"] for r in db.execute("SELECT indexname FROM pg_indexes WHERE tablename LIKE 'studio\\_%%'").fetchall()}
    assert {"studio_lavori_auto_idx", "studio_ore_dealer_idx", "studio_veicoli_cliente_idx", "studio_righe_dealer_idx"} <= idx


# ================================================================== 10 giornate intere (il tempo avanza)
def _scorri(db, passi, did=1, azioni=None) -> list:
    """Fa girare le automazioni a ogni passo dell'orologio; `azioni` {passo: funzione} fa succedere cose a quell'ora.
    Ritorna [(ora, avvisi nuovi)]."""
    out = []
    for i, t in enumerate(passi):
        if azioni and i in azioni:
            azioni[i](t)
        out.append((t, _giro(db, t, did)))
    return out


def _ogni(da: datetime, a: datetime, minuti: int) -> list:
    """Passi a intervalli veri (in UTC): col cambio dell'ora le ore "doppie" o "saltate" vengono come sono."""
    passi, t = [], da.astimezone(timezone.utc)
    while t <= a.astimezone(timezone.utc):
        passi.append(t.astimezone(ROMA))
        t += timedelta(minutes=minuti)
    return passi


def _sposta(db, tabella, colonna, rid, quando):
    """Il tempo nel database: una riga scritta "adesso" dalle funzioni vere viene portata all'ora della giornata finta."""
    db.execute(f"UPDATE {tabella} SET {colonna}=%s WHERE id=%s", (quando, rid))


def _nessuno_di_notte(passi_esiti):
    for t, n in passi_esiti:
        if D.in_silenzio(t):
            assert n == 0, t


def test_giornata_1_officina_normale(pg):
    """Martedì: appuntamenti, una scheda aperta alle 8:30 con le ore lasciate correre, pronta a mezzogiorno."""
    c = _cli(pg)
    _app(pg, T(9, 30), cliente=c, titolo="Tagliando Panda")
    _app(pg, T(15), cliente=c, titolo="Gomme")
    _app(pg, T(10, g=GIORNO + timedelta(days=1)), cliente=c)
    _ric(pg, 1, 2)
    passi = _ogni(T(0), T(23, 30), 60)
    stato = {}

    def apri(t):
        l = D.apri_lavoro(pg, 1, {"descrizione": "Tagliando", "cliente": "Mario Rossi"})
        stato["l"] = l["id"]
        D.ore_inizia(pg, 1, {"_id": l["id"], "operatore": "Luca"})
        _sposta(pg, "studio_ore", "inizio", pg.execute("SELECT max(id) AS i FROM studio_ore").fetchone()["i"], t)

    def pronta(t):
        pg.execute("UPDATE studio_lavori SET stato='pronto', pronto_il=%s WHERE id=%s", (t, stato["l"]))
    esiti = _scorri(pg, passi, azioni={8: apri, 12: pronta})
    _nessuno_di_notte(esiti)
    chiavi = [a["chiave"].split(":")[0] for a in _av(pg)]
    assert sorted(chiavi) == ["agenda", "agenda", "domani", "ore", "pronto", "scorta"], chiavi
    q = {a["chiave"].split(":")[0]: a["quando"] for a in _av(pg) if a["chiave"].split(":")[0] != "agenda"}
    assert q["scorta"] == T(8) and q["pronto"] == T(15) and q["domani"] == T(17) and q["ore"] == T(19)


def test_giornata_2_notte_con_ore_dimenticate(pg):
    """Ore partite alle 16 e mai fermate: alle 2 di notte sono 10 ore, ma l'avviso arriva alle 8 (una volta sola)."""
    _ore(pg, _lav(pg), T(16))
    esiti = _scorri(pg, _ogni(T(16), T(12, 0, GIORNO + timedelta(days=1)), 30))
    _nessuno_di_notte(esiti)
    nuovi = [(t, n) for t, n in esiti if n]
    assert nuovi == [(T(8, 0, GIORNO + timedelta(days=1)), 1)]
    assert _av(pg)[0]["urgente"]


def test_giornata_3_primavera_ora_legale(pg):
    """28-29 marzo: alle 2 l'orologio salta alle 3. Silenzio rispettato, avvisi dalle 8 (CEST), etichette giuste."""
    g = date(2026, 3, 29)
    _app(pg, T(9, 30, g), cliente=_cli(pg))
    _ore(pg, _lav(pg), T(15, 0, date(2026, 3, 28)))
    esiti = _scorri(pg, _ogni(T(20, 0, date(2026, 3, 28)), T(10, 0, g), 30))
    _nessuno_di_notte(esiti)
    assert [t for t, n in esiti if n] == [T(20, 0, date(2026, 3, 28)), T(8, 0, g)]     # "domani" la sera, poi le 8
    assert T(8, 0, g).utcoffset() == timedelta(hours=2)
    titoli = sorted(a["titolo"] for a in _av(pg))
    assert titoli[0].startswith("Alle 09:30") and titoli[1].startswith("Domani hai 1 cliente") and len(titoli) == 3
    assert len(esiti) == 27                                      # 13,5 ore vere = 27 mezz'ore (un'ora "sparita")


def test_giornata_4_autunno_ora_solare(pg):
    """24-25 ottobre: le 2-3 di notte ci sono due volte. Nessun avviso di notte, nessun doppione nell'ora ripetuta."""
    g = date(2026, 10, 25)
    _app(pg, T(10, 0, g), cliente=_cli(pg))
    _app(pg, T(10, 0, g), cliente=_cli(pg, tel="+393330000003"), titolo="Seconda auto")
    _ric(pg, 0, 1)
    esiti = _scorri(pg, _ogni(T(21, 0, date(2026, 10, 24)), T(12, 0, g), 20))
    _nessuno_di_notte(esiti)
    assert len(esiti) == 3 * 16 + 1                              # 16 ore vere (una in più)
    assert sum(n for _, n in esiti) == 1 + 1 + 1 + 2             # scorta e "domani" il 24, scorta e 2 appuntamenti il 25
    assert [a["chiave"] for a in _av(pg) if a["chiave"].startswith("scorta")] == ["scorta:2026-10-24", "scorta:2026-10-25"]


def test_giornata_5_da_natale_a_capodanno(pg):
    """Ogni mattina alle 9 dal 20/12 al 3/1: la revisione del 10/1 avvisa una volta; la scorta una volta al giorno."""
    _veic(pg, date(2027, 1, 10), cliente=_cli(pg))
    _ric(pg, 0, 3)
    giorni = [date(2026, 12, 20) + timedelta(days=i) for i in range(15)]
    esiti = _scorri(pg, [T(9, 0, d) for d in giorni] + [T(9, 30, d) for d in giorni[-2:]])
    assert [n for _, n in esiti][:15] == [2] + [1] * 14 and [n for _, n in esiti][15:] == [0, 0]
    assert sum(1 for a in _av(pg) if a["tipo"] == "revisione") == 1


def test_giornata_6_mezzanotte_minuto_per_minuto(pg):
    """Dalle 21:50 alle 8:10, ogni 10 minuti, con tutto da avvisare: solo alle 21:50 e alle 8:00, mai doppioni."""
    for tipo in ("pronto", "ore", "scorta", "ordine", "ferma", "revisione"):
        _prepara(pg, tipo, T(21, 50))
    esiti = _scorri(pg, _ogni(T(21, 50), T(8, 10, GIORNO + timedelta(days=1)), 10))
    _nessuno_di_notte(esiti)
    nuovi = [(t.strftime("%d %H:%M"), n) for t, n in esiti if n]
    assert nuovi == [("15 21:50", 6), ("16 08:00", 1)]          # il giorno dopo solo il riassunto della scorta
    assert len({a["chiave"] for a in _av(pg)}) == len(_av(pg)) == 7


def test_giornata_7_tanti_saloni(pg):
    """Il giro su tutti i saloni ogni ora: uno si rompe a metà giornata, gli altri continuano; i senza permesso mai."""
    for did in (1, 2, 3, 4, 5, 6):
        _ric(pg, 0, 2, did=did)
        _ore(pg, _lav(pg, did=did), T(0), did=did)
    rotti = {"da": T(12)}

    def fai(conn, did, adesso):
        if did == 2 and adesso >= rotti["da"]:
            raise RuntimeError("salone 2 rotto")
        return SA.automazioni(conn, did, adesso, cacce=False)
    esiti = [(t, SA.giro(pg, t, fai=fai)) for t in _ogni(T(0), T(23), 60)]
    for t, e in esiti:
        if D.in_silenzio(t):
            assert e == {"saloni": 0, "avvisi": 0, "errori": []}
        else:
            assert e["saloni"] == 3 and e["errori"] == ([2] if t >= T(12) else [])
    assert esiti[8][1]["avvisi"] == 3 and esiti[11][1]["avvisi"] == 3     # alle 8 la scorta, alle 11 le ore (da mezzanotte)
    for did, n in ((1, 2), (2, 2), (3, 0), (4, 0), (5, 2), (6, 0)):
        assert len(_av(pg, did)) == n, did


def test_giornata_8_settanta_giorni_di_stock_e_ordini(pg, monkeypatch):
    """Alle 9 e alle 12 nei primi giorni e attorno al 60°: l'auto ferma avvisa il 61° giorno, l'ordine dopo 3 giorni, una volta.
    Solo i controlli di base: quelli dei moduli (12/12: prezzi, "stock da sistemare" ogni mattina) hanno i loro test."""
    from dealfinder.web import studio_moduli as M
    monkeypatch.setattr(M, "controlli", lambda: [])
    inizio = date(2026, 9, 1)
    _gauto(pg, inizio)
    _ord(pg, "inviato", T(10, 0, inizio))
    passi = []
    for i in list(range(0, 6)) + list(range(57, 64)):
        d = inizio + timedelta(days=i)
        passi += [T(9, 0, d), T(12, 0, d)]
    esiti = _scorri(pg, passi)
    nuovi = [(t.date(), t.hour) for t, n in esiti if n]
    assert nuovi == [(inizio + timedelta(days=3), 12), (inizio + timedelta(days=61), 9)]


def test_giornata_9_appuntamenti_spostati_e_annullati(pg):
    """Ogni 15 minuti dalle 7 alle 19: si sposta un appuntamento, se ne annulla un altro, uno è fatto in anticipo."""
    c = _cli(pg)
    a1 = _app(pg, T(9, 30), cliente=c, titolo="Freni")
    a2 = _app(pg, T(11), cliente=c, titolo="Gomme")
    a3 = _app(pg, T(12), cliente=c, titolo="Revisione")
    passi = _ogni(T(7), T(10), 15) + _ogni(T(10, 30), T(19), 30)
    azioni = {passi.index(T(8, 30)): lambda t: D.sposta_appuntamento(pg, 1, {"id": a1, "quando": "2026-12-15 16:00"}),
              passi.index(T(8, 45)): lambda t: D.sposta_appuntamento(pg, 1, {"id": a2, "annulla": True}),
              passi.index(T(9, 45)): lambda t: D.sposta_appuntamento(pg, 1, {"id": a3, "fatto": True})}
    esiti = _scorri(pg, passi, azioni=azioni)
    _nessuno_di_notte(esiti)
    titoli = [a["titolo"] for a in _av(pg)]
    assert titoli == ["Alle 16:00: Freni"], titoli                          # spostato: il promemoria vecchio si toglie
    assert [t for t, n in esiti if n] == [T(8), T(14)]


def test_giornata_10_server_che_cambia_fuso(pg, db):
    """Lo stesso giorno con il fuso del database che cambia (UTC, New York, Tokyo): conti e chiavi non cambiano."""
    c = _cli(pg)
    _app(pg, T(11), cliente=c)
    _app(pg, T(0, 15, GIORNO + timedelta(days=1)), cliente=c)        # domani a mezzanotte e un quarto
    _app(pg, T(23, 45), cliente=c)                                   # stasera tardi: non è "domani"
    fusi = ["UTC", "America/New_York", "Asia/Tokyo"]
    try:
        esiti = []
        for i, t in enumerate(_ogni(T(8), T(21), 60)):
            pg_vero.psql(db.d, "postgres", f"ALTER DATABASE studio_q9 SET timezone TO '{fusi[i % 3]}'")
            esiti.append((t, _giro(pg, t)))
    finally:
        pg_vero.psql(db.d, "postgres", "ALTER DATABASE studio_q9 SET timezone TO 'UTC'")
    assert [t.hour for t, n in esiti if n] == [9, 17]           # 23:45 è oltre le 2 ore alle 21, poi c'è il silenzio
    av = _av(pg)
    assert [a["chiave"].split(":")[0] for a in av] == ["agenda", "domani"]
    assert "1 cliente" in av[1]["titolo"]                        # solo quello di domani 00:15, non quello di stasera


# ================================================================== prova di carico: 50 saloni x 2.000 schede
@pytest.mark.skipif(os.environ.get("STUDIO_CARICO") != "1",
                    reason="prova di carico lenta con pg_vero (un psql per query): STUDIO_CARICO=1 per lanciarla")
def test_carico_50_saloni_sotto_200_ms():
    """Il tempo che conta è quello del server (EXPLAIN ANALYZE): pg_vero aggiunge 30-130 ms di psql per ogni query."""
    db = _db_carico()
    if db is None:
        pytest.skip("Postgres vero non disponibile")
    n = db.execute("SELECT (SELECT count(*) FROM studio_lavori) AS l, (SELECT count(*) FROM studio_righe) AS r, "
                   "(SELECT count(*) FROM studio_ore) AS o").fetchone()
    assert n == {"l": SALONI_CARICO * LAVORI_CARICO, "r": 3 * SALONI_CARICO * LAVORI_CARICO, "o": 2 * SALONI_CARICO * LAVORI_CARICO}
    pg_vero.migra(db, "076_studio_indici.sql")
    db.execute("ANALYZE")
    risultati = {nome: misura(db, fn) for nome, fn in _misure()}
    print("\nCARICO q9 (50 saloni x 2.000 schede):", json.dumps(risultati, indent=1))
    for nome, m in risultati.items():
        assert m["ms_server"] < 200, (nome, m)
        if nome != "automazioni":                                # il primo giro scrive un avviso per cosa (~220)
            assert m["query"] <= 30, (nome, m)                   # niente N+1: poche query per chiamata
    # stock/conti: il costo dei lavori per auto usa l'indice nuovo (prima: lettura di tutte le 100.000 schede per auto)
    piano = pg_vero.psql(db.d, db.db, "EXPLAIN SELECT COALESCE(sum(r.quantita * COALESCE(r.costo_unit, 0)), 0) FROM studio_righe r "
                                      "JOIN studio_lavori l ON l.id=r.lavoro_id WHERE l.gestionale_auto_id=7 AND r.tipo='ricambio'")
    assert "studio_lavori_auto_idx" in piano, piano
