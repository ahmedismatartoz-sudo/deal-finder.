"""20/12: il diario «mentre eri fuori» (studio_diario) e la memoria imparata parlando (studio_ricordi), migrazione 110.

- annota() scrive una riga e non solleva mai; racconto() dice in italiano cosa è successo da quando il titolare era fuori;
- i ganci: bot clienti, cacce e ricerche del deal finder, promemoria; lo strumento cosa_mi_sono_perso lo racconta;
- la memoria: filtro economico prima del modello (merita), niente dati sensibili, doppioni rinfrescati, al massimo 500
  per salone (via i meno usati di recente), richiamo nel prompt con «COSE CHE RICORDI», «dimentica» e «cosa sai di me».
"""
from __future__ import annotations

import inspect
import pathlib
from datetime import datetime, timedelta, timezone

import pytest

from dealfinder.web import studio_dati as D
from dealfinder.web import studio_diario as DI
from dealfinder.web import studio_ricordi as RI

RADICE = pathlib.Path(__file__).resolve().parent.parent


# ================================================================== senza database
@pytest.mark.parametrize("frase", [
    "Rossi ha una Panda del 2015 e vuole una Tiguan ibrida",
    "lo richiamo lunedì per la permuta",
    "d'ora in poi non compro più auto sopra i 150.000 km",
    "abbiamo deciso che la Golf nera non scende sotto 15.000",
    "ho parlato con Bianchi stamattina, passa venerdì",
])
def test_merita_frasi_con_fatti(frase):
    assert RI.merita(frase)


@pytest.mark.parametrize("frase", ["ok", "grazie mille", "apri lo stock", "quante auto ho in vendita?", "cercami una golf diesel"])
def test_merita_no_per_comandi_e_saluti(frase):
    assert not RI.merita(frase)


@pytest.mark.parametrize("t", ["il suo IBAN è IT60X0542811101000000123456", "paga con la carta 4111 1111 1111 1111",
                               "la password del portale è pippo123", "Rossi è ricoverato in ospedale", "ha una malattia",
                               "il codice fiscale di Verdi"])
def test_sensibile(t):
    assert RI.sensibile(t)


def test_non_sensibile():
    assert not RI.sensibile("Rossi ha una Panda del 2015 e cerca un SUV ibrido")
    assert not RI.sensibile("")


class _Rotta:
    autocommit = False

    def execute(self, *a, **k):
        raise RuntimeError("tabella mancante")

    def commit(self):
        raise AssertionError("niente commit se la riga non si scrive")

    def rollback(self):
        pass


def test_annota_non_solleva_mai():
    assert DI.annota(_Rotta(), 1, "risposta", "risposto a Rossi") is False
    assert DI.annota(None, 1, "risposta", "x") is False
    assert DI.annota(_Rotta(), 0, "risposta", "x") is False
    DI.dal_bot(_Rotta(), 1, 5, "Rossi", {"fatto": "risposto", "mandato": True, "appuntamento": 3})   # nessuna eccezione
    DI.visto(_Rotta(), 1)
    assert RI.impara(_Rotta(), 1, "Rossi ha una Panda e lo richiamo lunedì", "ok") == []


def test_annota_in_transazione_torna_indietro_solo_lei():
    class Conn:
        autocommit = False

        def __init__(self):
            self.sql, self.rollback_n = [], 0

        def execute(self, sql, p=None):
            self.sql.append(sql)
            if sql.startswith("INSERT"):
                raise RuntimeError("relation studio_diario does not exist")

        def commit(self):
            raise AssertionError

        def rollback(self):
            self.rollback_n += 1
    c = Conn()
    assert DI.annota(c, 1, "affare", "Golf a 9.000 €") is False
    assert c.sql == ["SAVEPOINT studio_diario", c.sql[1], "ROLLBACK TO SAVEPOINT studio_diario"] and not c.rollback_n


def test_strumento_e_moduli_registrati():
    from dealfinder.web import studio_cervello as C
    from dealfinder.web import studio_moduli as M
    assert {"diario", "ricordi"} <= set(M.MODULI)
    assert RI.contesto in M.contesti() and DI.passo_giornata in M.giornata()
    assert "cosa_mi_sono_perso" in C.SICURI_DOPO_FUORI and "cosa_mi_sono_perso" not in C.conferme()
    desc = {n: d for n, d, *_r in C.STRUMENTI}
    assert "mentre_eri_fuori" in desc["cosa_mi_sono_perso"]
    src = inspect.getsource(C._chiedi)
    assert "RI.dopo_turno(conn, did, testo, risposta)" in src
    from dealfinder.web import studio_bot as BOT
    assert "DI.dal_bot(conn, did, cid, nome, out)" in inspect.getsource(BOT.rispondi)


def test_variabili_nuove_documentate():
    from dealfinder.web import studio_collegamenti as K
    doc = (RADICE / "docs/studio_pubblicazione.md").read_text(encoding="utf-8")
    for v in ("STUDIO_MEMORIA", "STUDIO_MEMORIA_MODEL"):
        assert v in K.NON_COLLEGAMENTI and f"`{v}`" in doc


def test_migrazione_idempotente_e_per_salone():
    sql = (RADICE / "db/migrations/110_studio_diario_memoria.sql").read_text(encoding="utf-8")
    for t in ("studio_diario", "studio_diario_visite", "studio_ricordi"):
        assert f"CREATE TABLE IF NOT EXISTS {t}" in sql
    assert sql.count("REFERENCES dealers(id) ON DELETE CASCADE") == 3 and "DROP " not in sql.upper()
    ultime = sorted(p.name for p in (RADICE / "db/migrations").glob("1[0-9][0-9]_*.sql"))
    assert [n for n in ultime if n.startswith("110_")] == ["110_studio_diario_memoria.sql"]


# ================================================================== Postgres vero
_PG: dict = {}
TABELLE = ("studio_diario", "studio_diario_visite", "studio_ricordi", "studio_memoria", "studio_avvisi", "studio_registro",
           "studio_agenda", "studio_clienti")


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("diario_memoria")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, role TEXT, "
                       "active BOOLEAN DEFAULT true, permessi TEXT[] DEFAULT '{studio,auto}', lat REAL, lon REAL)")
            db.execute("INSERT INTO dealers (name, email) VALUES ('wrc', 'wrc@example.it'), ('altro', 'altro@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            db.execute("CREATE TABLE listings (id BIGINT PRIMARY KEY, source TEXT, url TEXT, title TEXT, description TEXT, "
                       "make TEXT, model TEXT, version_raw TEXT, year INT, mileage_km INT, fuel TEXT, gearbox TEXT, "
                       "power_kw REAL, province TEXT, price_eur INT, seller_type TEXT DEFAULT 'privato', seller_info JSONB, "
                       "status TEXT DEFAULT 'attivo', dati_auto JSONB)")
            db.execute("CREATE TABLE listing_opens (listing_id BIGINT, dealer_id BIGINT, da_appuntamento BOOLEAN DEFAULT false, "
                       "at TIMESTAMPTZ DEFAULT now(), PRIMARY KEY (listing_id, dealer_id))")
            db.execute("CREATE TABLE aziende_abbonati (dealer_id BIGINT PRIMARY KEY, dati JSONB)")
            pg_vero.migra(db, "069_ricerche_salvate.sql")
            pg_vero.migra_studio(db)
            pg_vero.migra(db, "110_studio_diario_memoria.sql")          # idempotente: già applicata da migra_studio
        _PG["db"] = db
    return _PG["db"]


@pytest.fixture
def db(monkeypatch):
    d = _db()
    if d is None:
        pytest.skip("Postgres vero non disponibile (tests/pg_vero)")
    for t in TABELLE:
        d.execute(f"DELETE FROM {t}")
    monkeypatch.setattr(RI, "ESTRAI", None)
    monkeypatch.setattr(RI, "SINCRONO", True)
    return d


def _n(db, tabella, dove="TRUE"):
    return db.execute(f"SELECT count(*) AS n FROM {tabella} WHERE {dove}").fetchone()["n"]


def test_racconto_mentre_eri_fuori(db):
    adesso = datetime.now(timezone.utc)
    domani10 = (D.ora() + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
    DI.dal_bot(db, 1, 11, "Rossi", {"fatto": "risposto", "mandato": True, "appuntamento": True,
                                    "visita": domani10.strftime("%Y-%m-%d %H:%M")})
    DI.dal_bot(db, 1, 11, "Rossi", {"fatto": "risposto", "mandato": True})          # stesso cliente: conta una volta
    DI.dal_bot(db, 1, 12, "Verdi", {"fatto": "risposto", "mandato": True})
    DI.dal_bot(db, 1, 13, "Neri", {"fatto": "risposto", "mandato": False})          # non partita: non conta
    DI.dal_bot(db, 1, 14, "Gialli", {"fatto": "passato", "mandato": True})
    DI.affare(db, 1, "Volkswagen Golf 2019 in Germania, guadagno di circa 3.200 €")
    DI.promemoria(db, 1, "chiamare il carrozziere", 7)
    DI.annota(db, 2, "risposta", "risposto a uno dell'altro salone", {"chat_id": 99})
    r = DI.racconto(db, 1, adesso - timedelta(hours=1), adesso)
    t = r["testo"]
    assert t.startswith("Mentre eri fuori ho risposto a 2 clienti")
    assert "fissato un appuntamento (Rossi domani alle 10)" in t
    assert "passato a te una chat" in t and "Golf 2019" in t and "un promemoria" in t
    assert r["conteggi"] == {"clienti_risposti": 2, "appuntamenti": 1, "chat_passate": 1, "affari": 1, "promemoria": 1,
                             "azioni": 0}
    altro = DI.racconto(db, 2, adesso - timedelta(hours=1), adesso)
    assert altro["conteggi"]["clienti_risposti"] == 1 and "Golf" not in altro["testo"]          # ogni salone il suo
    assert DI.racconto(db, 1, adesso + timedelta(minutes=5), adesso + timedelta(minutes=6))["niente"]


def test_annota_niente_iban(db):
    assert not DI.annota(db, 1, "risposta", "mandato IBAN IT60X0542811101000000123456")
    assert _n(db, "studio_diario") == 0


def test_visite_e_da_quando(db):
    t0 = datetime.now(timezone.utc) - timedelta(hours=5)
    assert DI.fuori_dal(db, 1, t0) == t0 - timedelta(hours=24)                           # nessuna visita: 24 ore
    DI.visto(db, 1, t0)
    rientro = t0 + timedelta(hours=3)
    assert abs((DI.fuori_dal(db, 1, rientro) - t0).total_seconds()) < 1                 # fuori dall'ultima frase
    DI.visto(db, 1, rientro)                                                            # torna e parla
    dopo = rientro + timedelta(minutes=5)
    assert abs((DI.fuori_dal(db, 1, dopo) - t0).total_seconds()) < 1                    # stessa visita: ancora da t0


def test_cosa_mi_sono_perso_racconta(db):
    DI.annota(db, 1, "risposta", "risposto a Rossi", {"chat_id": 1})
    out = D.cosa_mi_sono_perso(db, 1, {})
    assert out["mentre_eri_fuori"]["testo"].startswith("Mentre eri fuori ho risposto a 1 cliente")
    assert out["mentre_eri_fuori"]["conteggi"]["clienti_risposti"] == 1


def test_giornata_dice_il_diario(db):
    assert DI.passo_giornata(db, 1) is None                                             # niente: niente passo
    DI.annota(db, 1, "risposta", "risposto a Rossi", {"chat_id": 1})
    p = DI.passo_giornata(db, 1)
    assert p["chiave"] == "diario" and "risposto a 1 cliente" in p["frase"]


# ------------------------------------------------------------------ memoria
def test_impara_filtra_e_non_raddoppia(db, monkeypatch):
    chiamate = []

    def finto(domanda, risposta, oggi):
        chiamate.append(domanda)
        return [{"tipo": "cliente", "soggetto": "Rossi", "testo": "Rossi ha una Panda del 2015 e cerca un SUV ibrido"},
                {"tipo": "promessa", "soggetto": "Rossi", "testo": "richiamare Rossi lunedì 22/12"},
                {"tipo": "fatto", "soggetto": "Rossi", "testo": "il suo IBAN è IT60X0542811101000000123456"},
                {"tipo": "fatto", "soggetto": "Rossi", "testo": "è ricoverato in ospedale"}]
    monkeypatch.setattr(RI, "ESTRAI", finto)
    RI.dopo_turno(db, 1, "ok", "Bene.")                                                  # niente da ricordare: niente modello
    assert chiamate == [] and _n(db, "studio_diario_visite") == 1
    RI.dopo_turno(db, 1, "Rossi ha una Panda del 2015, lo richiamo lunedì", "Va bene.")
    assert len(chiamate) == 1 and _n(db, "studio_ricordi") == 2                         # al massimo 3, sensibili via
    RI.dopo_turno(db, 1, "Rossi ha una Panda del 2015, lo richiamo lunedì", "Va bene.")
    assert _n(db, "studio_ricordi") == 2                                                 # uguale: rinfrescato
    monkeypatch.setenv("STUDIO_MEMORIA", "off")
    RI.dopo_turno(db, 1, "Bianchi ha una Golf e lo richiamo martedì", "Ok.")
    assert len(chiamate) == 2                                                            # spenta: niente modello


def test_richiamo_nel_prompt(db):
    RI.salva(db, 1, [{"tipo": "cliente", "soggetto": "Rossi", "testo": "Rossi ha una Panda del 2015 e cerca un SUV ibrido"},
                     {"tipo": "preferenza", "soggetto": "acquisti", "testo": "non compra auto con più di 150.000 km"},
                     {"tipo": "promessa", "soggetto": "Bianchi", "testo": "richiamare Bianchi lunedì 22/12"}])
    RI.salva(db, 2, [{"tipo": "cliente", "soggetto": "Rossi", "testo": "Rossi dell'altro salone ha una Punto"}])
    t = RI.contesto(db, 1, "cosa cerca Rossi?")
    assert t.startswith("COSE CHE RICORDI") and "Panda" in t and "Bianchi" in t          # la promessa torna sempre
    assert "Punto" not in t and "150.000" not in t
    assert _n(db, "studio_ricordi", "dealer_id=1 AND usi > 0") == 2
    assert "Punto" in RI.contesto(db, 2, "Rossi") and "Panda" not in RI.contesto(db, 2, "Rossi")


def test_al_massimo_500_via_i_meno_usati(db):
    for i in range(8):
        RI.salva(db, 1, [{"tipo": "fatto", "soggetto": f"cliente{i}", "testo": f"il cliente numero {i} vuole una Golf"}])
        db.execute("UPDATE studio_ricordi SET ultima_volta = now() - make_interval(days => %s) WHERE testo=%s",
                   (100 - i, f"il cliente numero {i} vuole una Golf"))
    db.execute("UPDATE studio_ricordi SET ultima_volta = now() WHERE testo='il cliente numero 0 vuole una Golf'")   # usato ora
    RI.taglia(db, 1, 5)
    rimasti = {r["testo"] for r in db.execute("SELECT testo FROM studio_ricordi WHERE dealer_id=1").fetchall()}
    assert len(rimasti) == 5 and "il cliente numero 0 vuole una Golf" in rimasti
    assert "il cliente numero 1 vuole una Golf" not in rimasti
    assert RI.RICORDI_MAX == 500


def test_dimentica_e_cosa_sai_di_me(db):
    from dealfinder.web import studio_tutto as T
    RI.salva(db, 1, [{"tipo": "cliente", "soggetto": "Rossi", "testo": "Rossi ha una Panda del 2015"},
                     {"tipo": "cliente", "soggetto": "Verdi", "testo": "Verdi cerca una Tiguan"}])
    sai = T.cosa_sai_di_me(db, {"id": 1})
    assert {x["testo"] for x in sai["cose_imparate_parlando"]} == {"Rossi ha una Panda del 2015", "Verdi cerca una Tiguan"}
    out = D.dimentica_fatto(db, 1, {"testo": "Rossi"})
    assert out["ok"] and "Panda" in out["dimenticato"]
    assert _n(db, "studio_ricordi") == 1
    with pytest.raises(D.Errore):
        D.dimentica_fatto(db, 1, {"testo": "Bianchi"})
    D.ricorda_fatto(db, 1, {"testo": "Verdi paga sempre a fine mese", "soggetto": "Verdi"})
    out = D.dimentica_fatto(db, 1, {"testo": "Verdi"})                                   # il fatto detto e quello imparato
    assert out["ok"] and _n(db, "studio_ricordi") == 0 and _n(db, "studio_memoria", "attivo") == 0
