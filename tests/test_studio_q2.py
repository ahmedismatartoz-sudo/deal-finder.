"""Skovo Studio, giro 2 (12/12): agenda, clienti e segreteria di web/studio_dati.py.

Date dette a voce (oggi, domani, lunedì, 14/12, ora legale/solare di Roma), telefoni sporchi (+39, 0039, fissi,
esteri), nomi ambigui, ricerca per targa, unione con le visite fissate dal sito (tabella appuntamenti, qui minima),
promemoria e avvisi, isolamento tra saloni. Più una dozzina di settimane tipo di un'officina dall'inizio alla fine.

Il "giorno di oggi" è fermo a sabato 12/12/2026 alle 10:00 (D.ora sostituita), così i test non dipendono dal giorno
in cui girano. I test con Postgres usano tests/pg_vero con il database in UTC (come in produzione): se Postgres non
c'è, saltano.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone

import pytest

from dealfinder.web import studio_api as SA
from dealfinder.web import studio_dati as D

ROMA = D.ROMA
OGGI = datetime(2026, 12, 12, 10, 0, tzinfo=ROMA)          # sabato


@pytest.fixture(autouse=True)
def fermo(monkeypatch):
    monkeypatch.setattr(D, "ora", lambda: OGGI)


def R(*a) -> datetime:
    return datetime(*a, tzinfo=ROMA)


# ================================================================== senza database
# ------------------------------------------------------------------ quando: date e ore dette a voce
@pytest.mark.parametrize("testo, atteso", [
    ("2026-12-14 15:30", R(2026, 12, 14, 15, 30)),
    ("2026-12-14T15:30", R(2026, 12, 14, 15, 30)),
    ("2026-12-14 15:30:45", R(2026, 12, 14, 15, 30)),
    ("2026-12-14T15:30:00.000", R(2026, 12, 14, 15, 30)),
    ("2026-12-14", R(2026, 12, 14, 9, 0)),
    ("  2026-12-14   15:30 ", R(2026, 12, 14, 15, 30)),
    ("2026-12-14 9:30", R(2026, 12, 14, 9, 30)),
    ("2026-12-14 15.30", R(2026, 12, 14, 15, 30)),
    ("2026-1-5 8:00", R(2026, 1, 5, 8, 0)),
    ("14/12/2026 15:30", R(2026, 12, 14, 15, 30)),
    ("14/12/2026 15.30", R(2026, 12, 14, 15, 30)),
    ("14-12-2026 08:05", R(2026, 12, 14, 8, 5)),
    ("14.12.2026", R(2026, 12, 14, 9, 0)),
    ("14/12/26 alle 11", R(2026, 12, 14, 11, 0)),
    ("14/12 alle 15", R(2026, 12, 14, 15, 0)),
    ("14/12", R(2026, 12, 14, 9, 0)),
    ("3/1", R(2027, 1, 3, 9, 0)),                          # gennaio: l'anno dopo
    ("10/12 16:00", R(2026, 12, 10, 16, 0)),               # due giorni fa: resta quest'anno
    ("oggi", R(2026, 12, 12, 9, 0)),
    ("oggi alle 15", R(2026, 12, 12, 15, 0)),
    ("Oggi 9 e mezza", R(2026, 12, 12, 9, 30)),
    ("domani", R(2026, 12, 13, 9, 0)),
    ("domani alle 15", R(2026, 12, 13, 15, 0)),
    ("Domani ALLE 15:30", R(2026, 12, 13, 15, 30)),
    ("domani alle 8 e un quarto", R(2026, 12, 13, 8, 15)),
    ("domani alle 10 e 45", R(2026, 12, 13, 10, 45)),
    ("domani alle 3 del pomeriggio", R(2026, 12, 13, 15, 0)),
    ("domani pomeriggio", R(2026, 12, 13, 15, 0)),
    ("domani a mezzogiorno", R(2026, 12, 13, 12, 0)),
    ("dopodomani 8:30", R(2026, 12, 14, 8, 30)),
    ("ieri alle 17", R(2026, 12, 11, 17, 0)),
    ("stasera", R(2026, 12, 12, 18, 0)),
    ("stasera alle 7", R(2026, 12, 12, 19, 0)),
    ("lunedì 10:00", R(2026, 12, 14, 10, 0)),
    ("lunedi alle 10", R(2026, 12, 14, 10, 0)),
    ("martedì", R(2026, 12, 15, 9, 0)),
    ("venerdì prossimo alle 11", R(2026, 12, 18, 11, 0)),
    ("il prossimo mercoledì alle 14", R(2026, 12, 16, 14, 0)),
    ("sabato alle 9", R(2026, 12, 12, 9, 0)),              # oggi è sabato: oggi
    ("domenica", R(2026, 12, 13, 9, 0)),
    ("alle 15", R(2026, 12, 12, 15, 0)),
    ("15.30", R(2026, 12, 12, 15, 30)),
    ("ore 16", R(2026, 12, 12, 16, 0)),
    ("2026-12-14T14:30:00Z", R(2026, 12, 14, 15, 30)),     # UTC -> ora di Roma (inverno +1)
    ("2026-07-14T13:30:00+00:00", R(2026, 7, 14, 15, 30)),  # estate +2
    ("2026-12-14T15:30:00+01:00", R(2026, 12, 14, 15, 30)),
    ("2026-12-14 14:30Z", R(2026, 12, 14, 15, 30)),
    (date(2026, 12, 14), R(2026, 12, 14, 9, 0)),
    (datetime(2026, 12, 14, 15, 30), R(2026, 12, 14, 15, 30)),
])
def test_quando_a_voce(testo, atteso):
    q = D.quando(testo)
    assert q == atteso and q.utcoffset() == atteso.utcoffset(), (testo, q)


def test_quando_ora_di_default():
    assert D.quando("domani", default_ora="14:30") == R(2026, 12, 13, 14, 30)
    assert D.quando("2026-12-14", default_ora="08:00").hour == 8


@pytest.mark.parametrize("testo", [None, "", "   ", "boh", "la settimana prossima", "32/12/2026", "2026-02-30",
                                   "2026-13-01 10:00", "domani alle 25", "domani alle 10:75", "14/13", "abc 15:00"])
def test_quando_non_valido(testo):
    with pytest.raises(D.Errore):
        D.quando(testo)


@pytest.mark.parametrize("testo, offset_ore, ora_attesa", [
    ("2026-03-28 09:00", 1, 9),         # sabato prima del cambio: solare
    ("2026-03-29 09:00", 2, 9),         # domenica del cambio: legale
    ("2026-10-24 09:00", 2, 9),
    ("2026-10-25 09:00", 1, 9),         # torna la solare
    ("2026-03-29 02:30", 2, 3),         # alle 02:30 di quel giorno non esiste: diventa le 03:30
    ("2026-08-15 23:30", 2, 23),
    ("2027-03-28 02:15", 2, 3),
])
def test_quando_ora_legale_e_solare(testo, offset_ore, ora_attesa):
    q = D.quando(testo)
    assert q.utcoffset() == timedelta(hours=offset_ore) and q.hour == ora_attesa


def test_quando_resta_l_istante_giusto_in_utc():
    # 09:00 a Roma in inverno sono le 08:00 UTC, in estate le 07:00
    assert D.quando("2026-12-14 09:00").astimezone(timezone.utc).hour == 8
    assert D.quando("2026-07-14 09:00").astimezone(timezone.utc).hour == 7


# ------------------------------------------------------------------ giorno
@pytest.mark.parametrize("testo, atteso", [
    ("", date(2026, 12, 12)), (None, date(2026, 12, 12)), ("oggi", date(2026, 12, 12)), ("  OGGI ", date(2026, 12, 12)),
    ("domani", date(2026, 12, 13)), ("Domani", date(2026, 12, 13)), ("dopodomani", date(2026, 12, 14)),
    ("ieri", date(2026, 12, 11)), ("lunedì", date(2026, 12, 14)), ("lunedi", date(2026, 12, 14)),
    ("giovedì prossimo", date(2026, 12, 17)), ("sabato", date(2026, 12, 12)), ("domenica", date(2026, 12, 13)),
    ("2026-12-14", date(2026, 12, 14)), ("2026-12-14 15:30", date(2026, 12, 14)), ("14/12", date(2026, 12, 14)),
    ("14/12/2026", date(2026, 12, 14)), ("2/1", date(2027, 1, 2)),
    ("2026-12-14T23:30:00Z", date(2026, 12, 15)),          # 23:30 UTC = 00:30 del 15 a Roma
    ("2026-12-14T22:30:00Z", date(2026, 12, 14)),
    (date(2026, 1, 1), date(2026, 1, 1)), (R(2026, 12, 14, 0, 30), date(2026, 12, 14)),
    (datetime(2026, 12, 14, 23, 30, tzinfo=timezone.utc), date(2026, 12, 15)),
])
def test_giorno(testo, atteso):
    assert D.giorno(testo) == atteso


@pytest.mark.parametrize("testo", ["boh", "la prossima settimana", "31/02/2026", "2026-02-30"])
def test_giorno_non_valido(testo):
    with pytest.raises(D.Errore):
        D.giorno(testo)


# ------------------------------------------------------------------ numeri e durate a voce
@pytest.mark.parametrize("v, atteso", [(None, None), ("", None), ("abc", None), (7, 7), ("7", 7), ("7 giorni", 7),
                                       ("85.000 km", 85000), ("85000", 85000), (85000.0, 85000), ("2018", 2018),
                                       (True, None)])
def test_intero(v, atteso):
    assert D._intero(v) == atteso


@pytest.mark.parametrize("v, atteso", [(None, 60), ("", 60), (90, 90), ("90", 90), ("90 min", 90), ("1h", 60),
                                       ("2 ore", 120), ("1 ora e mezza", 90), ("un'ora", 60), ("mezz'ora", 30),
                                       ("1,5 ore", 90), ("1h30", 90), (5, 10), (0, 10), ("10000", 600), (-30, 10),
                                       ("boh", 60)])
def test_durata(v, atteso):
    assert D._durata(v) == atteso


# ------------------------------------------------------------------ telefoni
@pytest.mark.parametrize("grezzo, atteso", [
    ("348 242 5633", "+393482425633"),
    ("3482425633", "+393482425633"),
    ("348-242-5633", "+393482425633"),
    ("(348) 242.56.33", "+393482425633"),
    ("+39 348 242 5633", "+393482425633"),
    ("+39-348-2425633", "+393482425633"),
    ("0039 348 2425633", "+393482425633"),
    ("39 348 242 5633", "+393482425633"),                 # detto "trentanove" senza il più
    ("393931234567", "+393931234567"),                    # prefisso 39 + cellulare 393...
    ("3931234567", "+393931234567"),                      # cellulare 393... senza prefisso
    ("02 1234567", "+39021234567"),
    ("06 123456", "+3906123456"),                         # fisso di Roma corto
    ("0039 06 12345678", "+390612345678"),
    ("+49 151 23456789", "+4915123456789"),
    ("0049 151 23456789", "+4915123456789"),
    ("+41 79 123 45 67", "+41791234567"),
    ("4915123456789", "+4915123456789"),                  # estero senza + (più di 10 cifre)
    ("800 123 456", "+39800123456"),
    ("tel. 348 2425633", "+393482425633"),
    ("348 2425633 / 02 1234567", "+393482425633"),        # due numeri: il primo
    ("348 2425633 oppure 02 1234567", "+393482425633"),
    ("++39 348 2425633", "+393482425633"),
    ("", None), (None, None), ("no", None), ("112", None), ("12345", None), ("   ", None),
])
def test_telefono(grezzo, atteso):
    assert D._telefono(grezzo) == atteso


@pytest.mark.parametrize("tel, inizio", [("3482425633", "https://wa.me/393482425633?text="),
                                         ("0039 348 2425633", "https://wa.me/393482425633?text="),
                                         ("+49 151 23456789", "https://wa.me/4915123456789?text=")])
def test_link_whatsapp(tel, inizio):
    assert D.link_whatsapp(tel, "ciao à tutti & grazie?").startswith(inizio)
    assert "%26" in D.link_whatsapp(tel, "a & b") and " " not in D.link_whatsapp(tel, "a b")


@pytest.mark.parametrize("tel", [None, "", "abc", "12"])
def test_link_whatsapp_senza_numero(tel):
    assert D.link_whatsapp(tel, "x") is None


def test_link_whatsapp_testo_vuoto():
    assert D.link_whatsapp("3482425633", None) == "https://wa.me/393482425633?text="


@pytest.mark.parametrize("email, ok", [("mario@example.it", True), (" mario.rossi+officina@mail.example.com ", True),
                                       ("o'neil@example.ie", True), ("", False), (None, False), ("mario", False),
                                       ("mario@", False), ("mario at example.it", False), ("a@b", False),
                                       ("a@b.it?bcc=spia@x.it", False), ("a@b.it&cc=x@y.it", False),
                                       ("mario rossi@example.it", False)])
def test_link_email(email, ok):
    l = D.link_email(email, "Officina", "La sua auto è pronta & la aspettiamo")
    assert (l is not None) == ok
    if ok:
        assert l.startswith("mailto:" + email.strip() + "?subject=Officina&body=") and "%26" in l


# ------------------------------------------------------------------ promemoria al cliente
@pytest.mark.parametrize("quando, giorno", [("2026-12-14 09:00", "lunedì 14/12 alle 09:00"),
                                            ("2026-12-15 10:30", "martedì 15/12 alle 10:30"),
                                            ("2026-12-16 11:00", "mercoledì 16/12 alle 11:00"),
                                            ("2026-12-17 14:00", "giovedì 17/12 alle 14:00"),
                                            ("2026-12-18 15:15", "venerdì 18/12 alle 15:15"),
                                            ("2026-12-19 08:30", "sabato 19/12 alle 08:30"),
                                            ("2026-12-20 18:00", "domenica 20/12 alle 18:00"),
                                            ("2026-07-14T07:00:00Z", "martedì 14/07 alle 09:00")])
def test_promemoria_giorni_in_italiano(quando, giorno):
    t = D.testo_promemoria("Tagliando", D.quando(quando))
    assert giorno in t and "in officina" in t
    for inglese in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday", "Mon", "Dec"):
        assert inglese not in t


def test_promemoria_non_dipende_dal_locale(monkeypatch):
    # anche se il server avesse un locale che scrive i giorni in un'altra lingua, il testo resta italiano
    import locale
    t1 = D.testo_promemoria("x", R(2026, 12, 14, 9, 0))
    try:
        locale.setlocale(locale.LC_TIME, "C.UTF-8")
    except locale.Error:
        pass
    assert D.testo_promemoria("x", R(2026, 12, 14, 9, 0)) == t1 and "lunedì" in t1


@pytest.mark.parametrize("v, pezzo", [({"marca": "Fiat", "modello": "Panda"}, "per la sua Fiat Panda"),
                                      ({"marca": "Fiat", "modello": None}, "per la sua Fiat in"),
                                      ({"marca": "Fiat", "modello": "None"}, "per la sua Fiat in"),
                                      ({"marca": None, "modello": "Panda"}, "per la sua Panda"),
                                      (None, "l'appuntamento in officina"), ({}, "l'appuntamento in officina")])
def test_promemoria_veicolo(v, pezzo):
    assert pezzo in D.testo_promemoria("x", R(2026, 12, 14, 9, 0), v)


def test_promemoria_vendita_non_dice_officina_e_spostato():
    t = D.testo_promemoria("Consegna Golf", R(2026, 12, 14, 9, 0), None, "vendita")
    assert "officina" not in t and "lunedì 14/12 alle 09:00" in t
    s = D.testo_promemoria("x", R(2026, 12, 15, 11, 0), None, spostato=True)
    assert "spostato a martedì 15/12 alle 11:00" in s
    # naive: vale come ora di Roma
    assert "alle 09:00" in D.testo_promemoria("x", datetime(2026, 12, 14, 9, 0))


# ------------------------------------------------------------------ messaggi: euro e saluti
@pytest.mark.parametrize("v, atteso", [(0, "0,00 €"), (None, "0,00 €"), (12.5, "12,50 €"), (1234.5, "1.234,50 €"),
                                       (1234567.891, "1.234.567,89 €")])
def test_euro_italiano(v, atteso):
    assert D.eur_it(v) == atteso


@pytest.mark.parametrize("nome, atteso", [("Mario Rossi", "Mario"), ("  mario   rossi ", "mario"), ("Anna", "Anna"),
                                          ("Cliente", ""), ("", ""), (None, ""), ("Autotrasporti Bianchi Srl", "Autotrasporti Bianchi Srl"),
                                          ("Rossi & C. s.n.c.", "Rossi & C. s.n.c."), ("Sig. Rossi", "Sig. Rossi"),
                                          ("Dott. Verdi", "Dott. Verdi")])
def test_saluto(nome, atteso):
    assert D._saluto(nome) == atteso


def test_modelli_messaggio_hanno_i_segnaposto_giusti():
    for k, m in D.MODELLI_MESSAGGIO.items():
        m.format(nome="Mario", auto="Fiat Panda", totale="", totale_eur="1,00 €", lavori="x")
        assert m.startswith("Buongiorno {nome}")


# ================================================================== con Postgres vero
_PG: dict = {}


def _base():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_q2")
        if db is not None:
            # come in produzione: la sessione del database in UTC (le date di Roma le fa il codice)
            pg_vero.psql(db.d, "postgres", "ALTER DATABASE studio_q2 SET timezone TO 'UTC'")
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro', 'a@example.it'), "
                       "('Terzo', 't@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra(db, "066_gestionale.sql", "067_gestionale_canali.sql", "068_gestionale_inserimento.sql",
                          "070_gestionale_comprata.sql", "071_gestionale_annunci_rata.sql", "072_gestionale_pratica.sql",
                          "073_foto_risparmio.sql", "074_studio.sql")
            # il minimo delle tabelle del sito per le visite ai privati (appuntamenti + listings)
            db.execute("CREATE TABLE listings (id BIGSERIAL PRIMARY KEY, title TEXT, price_eur INTEGER, city TEXT)")
            db.execute("CREATE TABLE appuntamenti (id BIGSERIAL PRIMARY KEY, dealer_id BIGINT NOT NULL, listing_id BIGINT NOT NULL, "
                       "giorno DATE NOT NULL, fascia TEXT NOT NULL, ora TEXT, nota TEXT, stato TEXT NOT NULL DEFAULT 'richiesto', "
                       "created_at TIMESTAMPTZ NOT NULL DEFAULT now())")
        _PG["db"] = db
    return _PG["db"]


def _pulisci(db):
    # una sola istruzione (ogni execute di pg_vero è un psql a sé: 15 DELETE costavano secondi a ogni test)
    db.execute("TRUNCATE studio_ore, studio_righe, studio_ordini, studio_agenda, studio_lavori, studio_veicoli, "
               "studio_clienti, studio_ricambi, studio_avvisi, studio_azioni, studio_conversazioni, studio_cacce, "
               "studio_impostazioni, appuntamenti, listings")
    _PG.pop("rubrica", None)


@pytest.fixture
def db():
    d = _base()
    if d is None:
        pytest.skip("Postgres (pg_vero) non disponibile")
    _pulisci(d)
    return d


@pytest.fixture
def rub():
    """La rubrica di prova, fatta una volta sola per i test che la leggono soltanto: (db, ids)."""
    d = _base()
    if d is None:
        pytest.skip("Postgres (pg_vero) non disponibile")
    if "rubrica" not in _PG:
        _pulisci(d)
        _PG["rubrica"] = _rubrica(d)
    return d, _PG["rubrica"]


def _ag(db, did, **a):
    return D.agenda(db, did, a)["appuntamenti"]


def _ore(voci):
    """'GG HH:MM' (ora di Roma) di ogni voce dell'agenda, nell'ordine."""
    return [D.dt(x["inizio"]).astimezone(ROMA).strftime("%d %H:%M") for x in voci]


def _rubrica(db):
    """Clienti di prova: due Rossi, una Giovanna (per 'Anna'), un Nicolò accentato, una ditta, e un Rossi nell'altro salone."""
    ids = {}
    for did, nome, tel in [(1, "Mario Rossi", "3331112233"), (1, "Luigi Rossi", "3331112244"),
                           (1, "Giovanna Neri", "3471234567"), (1, "Nicolò Bianchi", "02 7654321"),
                           (1, "Anna Maria Verdi", None), (1, "Autofficina Bianchi Srl", "0039 06 1234567"),
                           (2, "Mario Rossi", "3339998877")]:
        ids[(did, nome)] = D.cliente(db, did, nome, tel)["id"]
    D.veicolo(db, 1, "AB123CD", ids[(1, "Mario Rossi")], marca="Fiat", modello="Panda")
    D.veicolo(db, 1, "EF456GH", ids[(1, "Luigi Rossi")], marca="VW", modello="Golf")
    D.veicolo(db, 2, "ZZ999ZZ", ids[(2, "Mario Rossi")], marca="Audi", modello="A3")
    return ids


# ------------------------------------------------------------------ clienti: nomi, telefoni, targhe
@pytest.mark.parametrize("nome, attesi", [
    ("Mario Rossi", ["Mario Rossi"]), ("mario rossi ", ["Mario Rossi"]), ("  MARIO   ROSSI", ["Mario Rossi"]),
    ("Rossi Mario", ["Mario Rossi"]), ("Rossi", ["Mario Rossi", "Luigi Rossi"]), ("Anna", ["Anna Maria Verdi"]),
    ("Giovanna", ["Giovanna Neri"]), ("Nicolo", ["Nicolò Bianchi"]), ("nicolò bianchi", ["Nicolò Bianchi"]),
    ("Bianchi", ["Nicolò Bianchi", "Autofficina Bianchi Srl"]), ("Verdi Anna Maria", ["Anna Maria Verdi"]),
    ("Rossini", []), ("Ross", []), ("", []), (None, []), ("%", []), ("_", []), ("Mario Bianchi", []),
])
def test_clienti_per_nome(rub, nome, attesi):
    db, _ = rub
    assert sorted(c["nome"] for c in D.clienti_per_nome(db, 1, nome)) == sorted(attesi)


@pytest.mark.parametrize("nome, telefono, atteso", [
    ("Rossi", None, None),                         # due Rossi: nessuno (mai il primo a caso)
    ("Rossi", "333 111 2244", "Luigi Rossi"),      # il telefono decide
    (None, "+39 333 1112233", "Mario Rossi"), (None, "0039 3331112233", "Mario Rossi"),
    ("Anna", None, "Anna Maria Verdi"), ("Rossini", None, None),
    (None, "02 7654321", "Nicolò Bianchi"), (None, "+39 06 1234567", "Autofficina Bianchi Srl"),
    ("Pinco Pallino", "3339998877", None),         # il numero è di un cliente dell'altro salone
])
def test_trova_cliente(rub, nome, telefono, atteso):
    db, _ = rub
    c = D.trova_cliente(db, 1, nome, telefono)
    assert (c["nome"] if c else None) == atteso


@pytest.mark.parametrize("cid", ["abc", "-1", "1.5", " ", "999999"])
def test_trova_cliente_id_sporco(rub, cid):
    db, _ = rub
    assert D.trova_cliente(db, 1, cliente_id=cid) is None


def test_trova_cliente_ambiguo_spiega_quale(rub):
    db, _ = rub
    with pytest.raises(D.Errore) as e:
        D.trova_cliente(db, 1, "Rossi", errore_se_ambiguo=True)
    assert "2 clienti" in str(e.value) and "AB123CD" in str(e.value) and "EF456GH" in str(e.value)


def test_cliente_non_crea_doppioni_al_buio(db):
    _rubrica(db)
    n = db.execute("SELECT count(*) AS n FROM studio_clienti WHERE dealer_id=1").fetchone()["n"]
    with pytest.raises(D.Errore):
        D.cliente(db, 1, "Rossi")                      # prima: creava un terzo cliente "Rossi"
    assert D.cliente(db, 1, "Anna")["nome"] == "Anna Maria Verdi"       # prima: la "Giovanna" (LIKE %anna%)
    assert D.cliente(db, 1, "Rossi", "3331112233")["nome"] == "Mario Rossi"
    assert db.execute("SELECT count(*) AS n FROM studio_clienti WHERE dealer_id=1").fetchone()["n"] == n
    nuovo = D.cliente(db, 1, "Anna Rossi")                              # nessuno ha tutte e due le parole: nuovo
    assert nuovo["nome"] == "Anna Rossi" and nuovo["id"] not in [c["id"] for c in D.clienti_per_nome(db, 1, "Giovanna")]


@pytest.mark.parametrize("nome, tel, nome_atteso, tel_atteso", [
    ("  Carla   Gialli ", "347 000 1111", "Carla Gialli", "+393470001111"),
    (None, "347 000 2222", "Cliente", "+393470002222"),
    ("", "0039 347 000 3333", "Cliente", "+393470003333"),
    ("Hans Müller", "+49 151 1111111", "Hans Müller", "+491511111111"),
])
def test_cliente_nuovo(db, nome, tel, nome_atteso, tel_atteso):
    c = D.cliente(db, 1, nome, tel)
    assert (c["nome"], c["telefono"]) == (nome_atteso, tel_atteso)


@pytest.mark.parametrize("nome, tel", [(None, None), ("", ""), ("   ", None), (None, "12")])
def test_cliente_senza_niente(db, nome, tel):
    assert D.cliente(db, 1, nome, tel) is None


def test_cliente_completa_il_telefono_mancante(db):
    _rubrica(db)
    c = D.cliente(db, 1, "Anna Maria Verdi", "349 555 6666")
    assert c["telefono"] == "+393495556666"
    c = D.cliente(db, 1, "Anna Maria Verdi", "349 000 0000")             # c'è già: non si sovrascrive
    assert D.trova_cliente(db, 1, cliente_id=c["id"])["telefono"] == "+393495556666"


@pytest.mark.parametrize("testo, attesi", [
    ("rossi", ["Luigi Rossi", "Mario Rossi"]), ("ROSSI", ["Luigi Rossi", "Mario Rossi"]),
    ("AB123CD", ["Mario Rossi"]), ("ab 123 cd", ["Mario Rossi"]), ("ab-123-cd", ["Mario Rossi"]), ("AB123", ["Mario Rossi"]),
    ("333 111 2233", ["Mario Rossi"]), ("+39 333 1112233", ["Mario Rossi"]), ("0039 3331112233", ["Mario Rossi"]),
    ("393331112233", ["Mario Rossi"]), ("1112244", ["Luigi Rossi"]), ("333111", ["Luigi Rossi", "Mario Rossi"]),
    ("7654321", ["Nicolò Bianchi"]), ("123", []), ("giovanna", ["Giovanna Neri"]), ("bianchi", ["Autofficina Bianchi Srl", "Nicolò Bianchi"]),
    ("ZZ999ZZ", []),                                       # la targa è dell'altro salone
    ("nessuno", []),
])
def test_cerca_clienti(rub, testo, attesi):
    db, _ = rub
    assert sorted(c["nome"] for c in D.cerca_clienti(db, 1, {"testo": testo})["clienti"]) == sorted(attesi)


def test_cerca_clienti_targa_non_pesca_i_telefoni(rub):
    # prima: cercando "AB123CD" le cifre "123" trovavano anche chi ha 123 nel telefono (Giovanna, 347 1234567)
    db, _ = rub
    nomi = [c["nome"] for c in D.cerca_clienti(db, 1, {"testo": "AB123CD"})["clienti"]]
    assert nomi == ["Mario Rossi"]
    r = D.cerca_clienti(db, 1, {"testo": "AB123CD"})["clienti"][0]
    assert "AB123CD" in r["veicoli"] and "Panda" in r["veicoli"]


@pytest.mark.parametrize("a", [{}, {"testo": ""}, {"testo": None}, {"testo": "   "}, None])
def test_cerca_clienti_vuoto_da_gli_ultimi(rub, a):
    db, _ = rub
    assert len(D.cerca_clienti(db, 1, a)["clienti"]) == 6 and len(D.cerca_clienti(db, 2, a)["clienti"]) == 1


def test_salva_cliente(db):
    c = D.salva_cliente(db, 1, {"nome": "  Paolo  Neri ", "telefono": "0039 340 1234567", "email": None, "note": ""})["cliente"]
    assert c["nome"] == "Paolo Neri" and c["telefono"] == "+393401234567" and c["email"] is None and c["note"] is None
    # aggiornare con None non scrive la parola "None" (prima: str(None))
    c = D.salva_cliente(db, 1, {"id": c["id"], "email": None, "pec": None, "nome": None})["cliente"]
    assert c["email"] is None and c["pec"] is None and c["nome"] == "Paolo Neri"
    c = D.salva_cliente(db, 1, {"id": c["id"], "nome": "   ", "email": " paolo@example.it "})["cliente"]
    assert c["nome"] == "Paolo Neri" and c["email"] == "paolo@example.it"
    with pytest.raises(D.Errore):
        D.salva_cliente(db, 1, {"nome": "  "})
    with pytest.raises(D.Errore):
        D.salva_cliente(db, 2, {"id": c["id"], "nome": "Rubato"})       # cliente dell'altro salone
    assert D.trova_cliente(db, 1, cliente_id=c["id"])["nome"] == "Paolo Neri"


@pytest.mark.parametrize("km, atteso", [(85000, 85000), ("85.000", 85000), ("85000 km", 85000), ("", None), (None, None)])
def test_veicolo_km_a_voce(db, km, atteso):
    v = D.veicolo(db, 1, "km 001 xx", None, marca="Fiat", km=km)
    assert v["km"] == atteso and v["targa"] == "KM001XX"


def test_veicolo_km_solo_in_su_e_per_salone(db):
    v = D.veicolo(db, 1, "AA111AA", None, marca="Fiat", km="80.000")
    assert D.veicolo(db, 1, "aa 111 aa", None, km="90.000 km")["km"] == 90000
    assert D.veicolo(db, 1, "AA111AA", None, km=50000)["km"] == 90000                 # i km non tornano indietro
    assert D.veicolo(db, 2, "AA111AA", None, crea=False) is None                      # l'altro salone non la vede
    assert D.veicolo(db, 2, "AA111AA", None, marca="Opel")["id"] != v["id"]


# ------------------------------------------------------------------ agenda: appuntamenti
def test_crea_appuntamento_base(db):
    a = D.crea_appuntamento(db, 1, {"quando": "lunedì alle 9", "titolo": "  Tagliando   Panda ", "cliente": "Mario Rossi",
                                    "telefono": "333 1112233", "targa": "ab 123 cd", "marca": "Fiat", "modello": "Panda"})
    assert a["ok"] and a["quando"] == "14/12 09:00" and a["titolo"] == "Tagliando Panda" and a["veicolo"] == "Fiat Panda AB123CD"
    assert a["messaggio_cliente"].startswith("https://wa.me/393331112233?text=") and "attenzione" not in a
    import urllib.parse
    testo = urllib.parse.unquote(a["messaggio_cliente"].split("text=")[1])
    assert "lunedì 14/12 alle 09:00" in testo and "Fiat Panda" in testo
    v = _ag(db, 1, giorno="2026-12-14")
    assert _ore(v) == ["14 09:00"] and v[0]["cliente"] == "Mario Rossi" and v[0]["targa"] == "AB123CD"


@pytest.mark.parametrize("tipo, atteso", [("officina", "officina"), ("Vendita", "vendita"), (" ACQUISTO ", "acquisto"),
                                          ("altro", "altro"), ("boh", "officina"), (None, "officina"), ("", "officina")])
def test_crea_appuntamento_tipo(db, tipo, atteso):
    a = D.crea_appuntamento(db, 1, {"quando": "2026-12-14 10:00", "tipo": tipo})
    assert _ag(db, 1, giorno="2026-12-14")[0]["tipo"] == atteso
    assert a["titolo"] == ("Officina" if atteso == "officina" else "Appuntamento")


@pytest.mark.parametrize("durata, attesa", [(None, 60), (45, 45), ("90", 90), ("1 ora e mezza", 90), ("2 ore", 120),
                                            (1, 10), (9999, 600)])
def test_crea_appuntamento_durata(db, durata, attesa):
    D.crea_appuntamento(db, 1, {"quando": "2026-12-14 10:00", "durata_min": durata})
    assert _ag(db, 1, giorno="2026-12-14")[0]["durata_min"] == attesa


@pytest.mark.parametrize("durata", ["boh", "abc", 10 ** 12, -30])
def test_crea_appuntamento_durata_non_valida(db, durata):
    # unione con q7: una durata che non è una durata è un Errore chiaro, non 60 minuti inventati
    with pytest.raises(D.Errore):
        D.crea_appuntamento(db, 1, {"quando": "2026-12-14 10:00", "durata_min": durata})
    assert _ag(db, 1, giorno="2026-12-14") == []


@pytest.mark.parametrize("secondo, durata, sovrapposto", [
    ("2026-12-14 09:30", 60, True), ("2026-12-14 08:30", 60, True), ("2026-12-14 08:00", 60, False),   # finisce alle 9: attaccato
    ("2026-12-14 10:00", 30, False),                                                                      # inizia quando l'altro finisce
    ("2026-12-14 09:59", 30, True), ("2026-12-14 08:00", 61, True), ("2026-12-14 09:00", 10, True),
    ("2026-12-15 09:00", 60, False),
])
def test_sovrapposizioni(db, secondo, durata, sovrapposto):
    D.crea_appuntamento(db, 1, {"quando": "2026-12-14 09:00", "titolo": "Primo", "durata_min": 60})
    b = D.crea_appuntamento(db, 1, {"quando": secondo, "titolo": "Secondo", "durata_min": durata})
    assert ("sovrappone" in (b.get("attenzione") or "")) == sovrapposto
    if sovrapposto:
        assert "Primo (14/12 09:00)" in b["attenzione"]


def test_sovrapposizioni_solo_stesso_tipo_stato_e_salone(db):
    D.crea_appuntamento(db, 1, {"quando": "2026-12-14 09:00", "titolo": "Officina"})
    assert "attenzione" not in D.crea_appuntamento(db, 1, {"quando": "2026-12-14 09:00", "tipo": "vendita"})
    assert "attenzione" not in D.crea_appuntamento(db, 2, {"quando": "2026-12-14 09:00"})
    x = D.crea_appuntamento(db, 1, {"quando": "2026-12-14 11:00"})
    D.sposta_appuntamento(db, 1, {"id": x["id"], "annulla": True})
    assert "attenzione" not in D.crea_appuntamento(db, 1, {"quando": "2026-12-14 11:00"})


@pytest.mark.parametrize("quando, avviso", [("2026-12-13 10:00", "domenica l'officina è chiusa"),
                                            ("2026-12-11 10:00", "è nel passato"), ("ieri alle 17", "è nel passato"),
                                            ("2026-12-19 10:00", None), ("2026-12-14 10:00", None)])
def test_avvertenze_giorno_chiuso_e_passato(db, quando, avviso):
    a = D.crea_appuntamento(db, 1, {"quando": quando})
    assert a["ok"]
    assert (avviso in a["attenzione"]) if avviso else ("attenzione" not in a)


def test_giorno_chiuso_vale_solo_per_officina_e_segue_gli_orari(db):
    assert "attenzione" not in D.crea_appuntamento(db, 1, {"quando": "2026-12-13 10:00", "tipo": "vendita"})
    D.salva_impostazioni(db, 1, {"orari": {"apre": "08:30", "chiude": "18:30", "giorni": [1, 2, 3, 4, 5]}})
    assert "sabato" in D.crea_appuntamento(db, 1, {"quando": "2026-12-19 10:00"})["attenzione"]


def test_crea_appuntamento_solo_targa_trova_il_proprietario(db):
    _rubrica(db)
    a = D.crea_appuntamento(db, 1, {"quando": "2026-12-15 08:30", "targa": "ef 456 gh", "titolo": "Gomme"})
    assert a["cliente"] == "Luigi Rossi" and a["messaggio_cliente"].startswith("https://wa.me/393331112244")
    assert a["veicolo"] == "VW Golf EF456GH"


def test_crea_appuntamento_errori(db):
    with pytest.raises(D.Errore):
        D.crea_appuntamento(db, 1, {"titolo": "senza data"})
    with pytest.raises(D.Errore):
        D.crea_appuntamento(db, 1, {"quando": "boh"})
    _rubrica(db)
    with pytest.raises(D.Errore):
        D.crea_appuntamento(db, 1, {"quando": "2026-12-14 10:00", "cliente": "Rossi"})
    assert _ag(db, 1, giorno="2026-12-14") == []                     # niente di mezzo creato


def test_crea_appuntamento_titolo_lungo_e_targa_vuota(db):
    a = D.crea_appuntamento(db, 1, {"quando": "2026-12-14 10:00", "titolo": "x" * 500, "targa": " - "})
    assert len(a["titolo"]) == 200 and a["veicolo"] == ""
    assert db.execute("SELECT count(*) AS n FROM studio_veicoli").fetchone()["n"] == 0


# ------------------------------------------------------------------ sposta, annulla, fatto
def test_sposta_appuntamento(db):
    _rubrica(db)
    a = D.crea_appuntamento(db, 1, {"quando": "2026-12-14 09:00", "cliente": "Mario Rossi", "targa": "AB123CD", "durata_min": 90})
    s = D.sposta_appuntamento(db, 1, {"id": a["id"], "quando": "martedì alle 11"})
    assert s["ok"] and s["nuovo_orario"] == "15/12 11:00" and "spostato" in s["messaggio_cliente"].replace("%20", " ")
    v = _ag(db, 1, giorno="2026-12-15")
    assert _ore(v) == ["15 11:00"] and v[0]["durata_min"] == 90          # la durata resta
    assert _ag(db, 1, giorno="2026-12-14") == []
    D.sposta_appuntamento(db, 1, {"id": str(a["id"]), "quando": "2026-12-15 11:00", "durata_min": "2 ore"})
    assert _ag(db, 1, giorno="2026-12-15")[0]["durata_min"] == 120


@pytest.mark.parametrize("ident", [None, "", "abc", "0", 0, "-3", "1.5"])
def test_sposta_id_sporco(db, ident):
    with pytest.raises(D.Errore):
        D.sposta_appuntamento(db, 1, {"id": ident, "quando": "domani"})


def test_sposta_visita_del_sito_non_tocca_l_agenda(db):
    # prima: 'p<N>' diventava N e spostava l'appuntamento N di Studio (tutt'altro)
    a = D.crea_appuntamento(db, 1, {"quando": "2026-12-14 09:00", "titolo": "Tagliando"})
    for azione in ({"quando": "2026-12-20 10:00"}, {"annulla": True}, {"fatto": True}):
        with pytest.raises(D.Errore) as e:
            D.sposta_appuntamento(db, 1, {"id": f"p{a['id']}", **azione})
        assert "sito" in str(e.value)
    v = _ag(db, 1, giorno="2026-12-14")
    assert _ore(v) == ["14 09:00"] and v[0]["stato"] == "fissato"


def test_sposta_avvisa_sovrapposizione_ma_non_con_se_stesso(db):
    a = D.crea_appuntamento(db, 1, {"quando": "2026-12-14 09:00", "titolo": "A"})
    b = D.crea_appuntamento(db, 1, {"quando": "2026-12-14 11:00", "titolo": "B"})
    assert "attenzione" not in D.sposta_appuntamento(db, 1, {"id": a["id"], "quando": "2026-12-14 09:30"})
    assert "A (14/12 09:30)" in D.sposta_appuntamento(db, 1, {"id": b["id"], "quando": "2026-12-14 10:00"})["attenzione"]


def test_annullato_e_poi_spostato_torna_in_agenda(db):
    a = D.crea_appuntamento(db, 1, {"quando": "2026-12-14 09:00", "titolo": "Frizione"})
    assert D.sposta_appuntamento(db, 1, {"id": a["id"], "annulla": True})["annullato"] == "Frizione"
    assert _ag(db, 1, giorno="2026-12-14") == []
    D.sposta_appuntamento(db, 1, {"id": a["id"], "quando": "2026-12-16 09:00"})      # prima: "ok" ma restava annullato
    assert [x["titolo"] for x in _ag(db, 1, giorno="2026-12-16")] == ["Frizione"]


def test_fatto_resta_in_agenda_come_fatto(db):
    a = D.crea_appuntamento(db, 1, {"quando": "2026-12-14 09:00"})
    assert D.sposta_appuntamento(db, 1, {"id": a["id"], "fatto": True})["fatto"] == "Officina"
    assert _ag(db, 1, giorno="2026-12-14")[0]["stato"] == "fatto"
    with pytest.raises(D.Errore):
        D.sposta_appuntamento(db, 1, {"id": a["id"]})                 # né data né annulla né fatto


# ------------------------------------------------------------------ agenda: periodi e unione con il sito
@pytest.mark.parametrize("a, da, a_", [
    ({}, "2026-12-12", "2026-12-12"), ({"giorno": "domani"}, "2026-12-13", "2026-12-13"),
    ({"giorno": "lunedì", "giorni": 5}, "2026-12-14", "2026-12-18"), ({"giorno": "oggi", "giorni": "7"}, "2026-12-12", "2026-12-18"),
    ({"giorni": "7 giorni"}, "2026-12-12", "2026-12-18"),
    ({"giorni": 400}, "2026-12-12", "2027-01-11"),
    ({"da": "2026-12-14", "a": "2026-12-16"}, "2026-12-14", "2026-12-16"),
    ({"da": "2026-01-01", "a": "2026-12-31"}, "2026-01-01", "2026-04-03"),          # al massimo ~3 mesi
    ({"giorno": "14/12"}, "2026-12-14", "2026-12-14"),
])
def test_agenda_periodo(db, a, da, a_):
    r = D.agenda(db, 1, a)
    assert (r["da"], r["a"]) == (da, a_)


@pytest.mark.parametrize("a", [{"giorni": 0}, {"giorni": -5}, {"giorni": "boh"},
                               {"da": "2026-12-16", "a": "2026-12-14"},          # al contrario
                               {"da": "2026-01-01", "a": "2027-12-31"}])         # più di un anno
def test_agenda_periodo_non_valido(db, a):
    # unione con q7: periodo sbagliato = Errore chiaro (la pagina mostra il messaggio), non un periodo indovinato
    with pytest.raises(D.Errore):
        D.agenda(db, 1, a)


def test_agenda_confini_del_giorno_in_ora_di_roma(db):
    # 00:30 e 23:30 ora di Roma: in UTC uno è il giorno prima (23:30) e l'altro lo stesso; l'agenda guarda Roma
    D.crea_appuntamento(db, 1, {"quando": "2026-12-14 00:30", "titolo": "Notte"})
    D.crea_appuntamento(db, 1, {"quando": "2026-12-14 23:30", "titolo": "Tardi"})
    D.crea_appuntamento(db, 1, {"quando": "2026-07-14 00:30", "titolo": "Estate"})
    assert [x["titolo"] for x in _ag(db, 1, giorno="2026-12-14")] == ["Notte", "Tardi"]
    assert _ag(db, 1, giorno="2026-12-13") == [] and _ag(db, 1, giorno="2026-12-15") == []
    assert [x["titolo"] for x in _ag(db, 1, giorno="2026-07-14")] == ["Estate"]


def _visita(db, did, giorno, ora, stato="confermato", titolo="Fiat Punto 1.2", citta="Monza"):
    lid = db.execute("INSERT INTO listings (title, price_eur, city) VALUES (%s, 4500, %s) RETURNING id", (titolo, citta)).fetchone()["id"]
    return db.execute("INSERT INTO appuntamenti (dealer_id, listing_id, giorno, fascia, ora, stato) VALUES (%s, %s, %s, 'mattina', %s, %s) "
                      "RETURNING id", (did, lid, giorno, ora, stato)).fetchone()["id"]


@pytest.mark.parametrize("ora_sito, attesa", [("9:00", "09:00"), ("9:30", "09:30"), ("10:00", "10:00"), ("18:30", "18:30"),
                                              (None, "09:00"), ("", "09:00"), ("boh", "09:00"), ("25:00", "09:00"),
                                              ("9.30", "09:30")])
def test_visite_del_sito_ora_con_due_cifre(db, ora_sito, attesa):
    _visita(db, 1, "2026-12-14", ora_sito)
    v = _ag(db, 1, giorno="2026-12-14")
    assert len(v) == 1 and v[0]["fonte"] == "sito" and _ore(v) == ["14 " + attesa]
    assert v[0]["inizio"].startswith("2026-12-14T" + attesa) and v[0]["inizio"].endswith("+01:00")


def test_visite_del_sito_in_ordine_con_studio(db):
    # prima: '2026-12-14T9:00' finiva dopo le 10:00 e le 18:00 (ordine del testo, non dell'ora)
    D.crea_appuntamento(db, 1, {"quando": "2026-12-14 10:00", "titolo": "Tagliando"})
    D.crea_appuntamento(db, 1, {"quando": "2026-12-14 18:00", "titolo": "Consegna", "tipo": "vendita"})
    _visita(db, 1, "2026-12-14", "9:00", citta="Lecco")
    _visita(db, 1, "2026-12-14", "15:30", titolo="Golf")
    _visita(db, 1, "2026-12-14", "11:00", stato="annullato")
    _visita(db, 1, "2026-12-14", "12:00", stato="rifiutato")
    _visita(db, 2, "2026-12-14", "08:00")                                  # altro salone
    _visita(db, 1, "2026-12-15", "9:00")                                   # altro giorno
    v = _ag(db, 1, giorno="2026-12-14")
    assert _ore(v) == ["14 09:00", "14 10:00", "14 15:30", "14 18:00"]
    assert v[0]["titolo"] == "Visita al privato: Fiat Punto 1.2 (Lecco)" and v[0]["id"].startswith("p") and v[0]["prezzo"] == 4500
    assert [x["fonte"] for x in v] == ["sito", "studio", "sito", "studio"]
    assert len(_ag(db, 1, giorno="2026-12-14", giorni=2)) == 5


def test_agenda_senza_tabella_appuntamenti(db, monkeypatch):
    # un salone senza la tabella del sito (o un errore lì): l'agenda di Studio funziona lo stesso
    D.crea_appuntamento(db, 1, {"quando": "2026-12-14 10:00"})
    vero = db.execute

    def finto(sql, params=None):
        if "FROM appuntamenti" in sql:
            raise RuntimeError('relation "appuntamenti" does not exist')
        return vero(sql, params)
    monkeypatch.setattr(db, "execute", finto)
    assert _ore(_ag(db, 1, giorno="2026-12-14")) == ["14 10:00"]


# ------------------------------------------------------------------ messaggi ai clienti
def test_messaggio_testo_libero_e_link(db):
    _rubrica(db)
    m = D.messaggio_cliente(db, 1, {"cliente": "Giovanna", "testo": "  La sua auto è pronta & lavata  "})
    assert m["cliente"] == "Giovanna Neri" and m["testo"] == "La sua auto è pronta & lavata"
    assert m["whatsapp"].startswith("https://wa.me/393471234567?text=") and m["email"] is None and m["manca"] is None


@pytest.mark.parametrize("modello, pezzo", [("revisione", "la revisione della sua Fiat Panda"), ("Revisione", "revisione"),
                                            ("revisioni", "revisione"), ("ricambi", "stiamo aspettando i ricambi"),
                                            ("pezzi", "aspettando i ricambi"), ("pronta", "è pronta"), ("pronto", "è pronta")])
def test_messaggio_modelli_senza_scheda_usa_l_auto_del_cliente(db, modello, pezzo):
    _rubrica(db)
    m = D.messaggio_cliente(db, 1, {"cliente": "Mario Rossi", "modello": modello})
    assert pezzo in m["testo"] and m["testo"].startswith("Buongiorno Mario,")


@pytest.mark.parametrize("a", [{"cliente": "Mario Rossi"}, {"cliente": "Mario Rossi", "modello": "boh"},
                               {"cliente": "Mario Rossi", "modello": "preventivo"}])
def test_messaggio_cosa_scrivere(db, a):
    _rubrica(db)
    with pytest.raises(D.Errore):
        D.messaggio_cliente(db, 1, a)


@pytest.mark.parametrize("a", [{}, {"cliente": "Nessuno"}, {"cliente": "Rossi", "testo": "x"}, {"telefono": "3339998877", "testo": "x"},
                               {"cliente_id": "abc", "testo": "x"}])
def test_messaggio_cliente_non_trovato_o_ambiguo(db, a):
    _rubrica(db)
    with pytest.raises(D.Errore):
        D.messaggio_cliente(db, 1, a)


def test_messaggio_preventivo_con_scheda_euro_italiani(db):
    l = D.apri_lavoro(db, 1, {"descrizione": "Frizione", "cliente": "Mario Rossi", "telefono": "333 1112233", "targa": "AB123CD",
                              "marca": "Fiat", "modello": "Panda"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "descrizione": "Kit frizione", "prezzo": 1000, "costo": 600})
    m = D.messaggio_cliente(db, 1, {"lavoro_id": l["numero"], "modello": "preventivo"})
    assert "1.220,00 €" in m["testo"] and "Kit frizione" in m["testo"] and "Fiat Panda" in m["testo"]
    D.cambia_stato_lavoro(db, 1, {"lavoro_id": l["numero"], "stato": "pronto"})
    m = D.messaggio_cliente(db, 1, {"lavoro_id": l["numero"]})
    assert "è pronta" in m["testo"] and "(totale 1.220,00 € IVA inclusa)" in m["testo"]


def test_messaggio_ditta_e_senza_contatti(db):
    _rubrica(db)
    m = D.messaggio_cliente(db, 1, {"cliente": "Autofficina Bianchi Srl", "modello": "ricambi"})
    assert m["testo"].startswith("Buongiorno Autofficina Bianchi Srl,") and m["whatsapp"].startswith("https://wa.me/39061234567")
    m = D.messaggio_cliente(db, 1, {"cliente": "Anna Maria Verdi", "testo": "ciao"})
    assert m["whatsapp"] is None and m["email"] is None and m["manca"]
    D.salva_cliente(db, 1, {"id": D.trova_cliente(db, 1, "Anna")["id"], "email": "anna at example.it"})
    assert D.messaggio_cliente(db, 1, {"cliente": "Anna", "testo": "ciao"})["manca"]          # email sbagliata: niente link


# ------------------------------------------------------------------ promemoria e avvisi
def test_promemoria_e_avvisi(db):
    with pytest.raises(D.Errore):
        D.promemoria(db, 1, {"testo": "   "})
    p = D.promemoria(db, 1, {"testo": "chiamare il carrozziere", "quando": "2020-01-01 08:00"})
    assert p["ok"] and p["quando"] == "01/01 08:00"
    D.promemoria(db, 1, {"testo": "chiamare il carrozziere", "quando": "2020-01-01 08:00"})       # ripetuto: uno solo
    D.promemoria(db, 1, {"testo": "pagare il gommista", "quando": "2099-01-01 08:00"})            # futuro: non ancora
    nuovi = D.avvisi_nuovi(db, 1)
    assert [x["testo"] for x in nuovi] == ["chiamare il carrozziere"] and nuovi[0]["urgente"]
    assert D.avvisi_nuovi(db, 2) == []


def test_promemoria_chiave_stabile_tra_processi():
    # prima: hash() di Python cambia a ogni avvio (PYTHONHASHSEED): due processi facevano due promemoria uguali
    import subprocess
    import sys
    codice = ("from dealfinder.web import studio_dati as D\nclass C:\n    def execute(s, sql, p=None):\n        print(p[1]); return s\n"
              "    def commit(s): pass\nD.promemoria(C(), 1, {'testo': 'chiamare Mario', 'quando': '2026-12-14 09:00'})\n")
    chiavi = {subprocess.run([sys.executable, "-c", codice], capture_output=True, text=True, env={**__import__("os").environ,
              "PYTHONHASHSEED": seme}).stdout.strip() for seme in ("1", "2", "3")}
    assert len(chiavi) == 1 and list(chiavi)[0].startswith("prom:")


@pytest.mark.parametrize("ids_fn", [
    lambda i: i, lambda i: [str(x) for x in i], lambda i: [f" {x} " for x in i],
    lambda i: [str(x) for x in i] + ["abc", None, "-1", ""],
])
def test_segna_letti_ids_sporchi(db, ids_fn):
    for k in ("a", "b", "c"):
        D.avviso(db, 1, "lavoro", f"k:{k}", f"Avviso {k}")
    ids = [x["id"] for x in D.avvisi_nuovi(db, 1)]
    D.segna_letti(db, 1, ids_fn(ids[:2]))
    assert len(D.avvisi_nuovi(db, 1)) == 1


def test_segna_letti_dalla_pagina_con_virgole_e_spazi(db):
    # la pagina manda "3, 4": prima " 4" non era un numero e restava non letto
    for k in ("a", "b"):
        D.avviso(db, 1, "lavoro", f"k:{k}", f"Avviso {k}")
    ids = [x["id"] for x in D.avvisi_nuovi(db, 1)]
    SA._avvisi(db, 1, {"letti": f"{ids[0]}, {ids[1]}"})
    assert D.avvisi_nuovi(db, 1) == []


@pytest.mark.parametrize("ids", [None, [], ["x"]])
def test_segna_letti_vuoto(db, ids):
    D.avviso(db, 1, "lavoro", "k", "A")
    D.segna_letti(db, 1, ids)
    assert len(D.avvisi_nuovi(db, 1)) == 1


def test_segna_letti_non_tocca_l_altro_salone(db):
    D.avviso(db, 2, "lavoro", "k", "Dell'altro")
    altro = D.avvisi_nuovi(db, 2)[0]["id"]
    D.segna_letti(db, 1, [altro])
    assert len(D.avvisi_nuovi(db, 2)) == 1


def test_avviso_una_volta_sola_e_limite(db):
    assert D.avviso(db, 1, "ricambi", "scorta:x", "Sotto scorta") is True
    assert D.avviso(db, 1, "ricambi", "scorta:x", "Sotto scorta") is False
    assert D.avviso(db, 2, "ricambi", "scorta:x", "Sotto scorta") is True           # stessa chiave, altro salone
    for i in range(5):
        D.avviso(db, 1, "lavoro", f"l:{i}", f"L{i}", urgente=(i == 3))
    assert len(D.avvisi_nuovi(db, 1, 3)) == 3 and D.avvisi_nuovi(db, 1, 3)[0]["titolo"] == "L3"     # urgenti prima
    assert len(D.avvisi_nuovi(db, 1, -1)) == 1 and len(D.avvisi_nuovi(db, 1, "boh")) == 6
    D.avviso(db, 1, "fattura", "f:1", "Fattura")                                     # le fatture non sono avvisi
    D.avviso(db, 1, "lavoro", "futuro", "Dopo", quando_=datetime(2099, 1, 1, tzinfo=ROMA))
    assert len(D.avvisi_nuovi(db, 1)) == 6


def test_avviso_titoli_lunghi(db):
    assert D.avviso(db, 1, "lavoro", "k" * 500, "t" * 500, "x" * 5000, {"a": "è"})
    x = D.avvisi_nuovi(db, 1)[0]
    assert len(x["titolo"]) == 200 and len(x["testo"]) == 1000


# ------------------------------------------------------------------ isolamento tra saloni
@pytest.mark.parametrize("azione", ["sposta", "annulla", "fatto"])
def test_isolamento_appuntamenti(db, azione):
    a = D.crea_appuntamento(db, 1, {"quando": "2026-12-14 09:00", "titolo": "Del salone 1"})
    args = {"sposta": {"quando": "2026-12-20 10:00"}, "annulla": {"annulla": True}, "fatto": {"fatto": True}}[azione]
    with pytest.raises(D.Errore):
        D.sposta_appuntamento(db, 2, {"id": a["id"], **args})
    v = _ag(db, 1, giorno="2026-12-14")
    assert _ore(v) == ["14 09:00"] and v[0]["stato"] == "fissato"
    assert _ag(db, 2, giorno="2026-12-14") == []


@pytest.mark.parametrize("did", [2, 3])
def test_isolamento_clienti(db, did):
    ids = _rubrica(db)
    assert D.trova_cliente(db, did, cliente_id=ids[(1, "Mario Rossi")]) is None
    assert D.trova_cliente(db, did, "Giovanna Neri") is None
    assert D.trova_cliente(db, did, None, "3471234567") is None
    assert D.cerca_clienti(db, did, {"testo": "AB123CD"})["clienti"] == []
    with pytest.raises(D.Errore):
        D.messaggio_cliente(db, did, {"cliente_id": ids[(1, "Mario Rossi")], "testo": "x"})


def test_isolamento_stesso_nome_due_saloni(db):
    _rubrica(db)
    assert D.trova_cliente(db, 1, "Mario Rossi")["telefono"] == "+393331112233"
    assert D.trova_cliente(db, 2, "Mario Rossi")["telefono"] == "+393339998877"
    a = D.crea_appuntamento(db, 2, {"quando": "2026-12-14 09:00", "cliente": "Rossi"})   # nel salone 2 è uno solo
    assert a["messaggio_cliente"].startswith("https://wa.me/393339998877")


def test_telefoni_mai_nei_log(db, caplog):
    caplog.set_level(logging.DEBUG)
    D.crea_appuntamento(db, 1, {"quando": "2026-12-14 09:00", "cliente": "Pippo Baudo", "telefono": "348 765 4321"})
    D.messaggio_cliente(db, 1, {"cliente": "Pippo Baudo", "testo": "ciao"})
    D.salva_cliente(db, 1, {"nome": "Altro", "telefono": "348 765 4322"})
    D.apri_lavoro(db, 1, {"descrizione": "Freni", "cliente": "Pippo Baudo", "telefono": "348 765 4321"})
    testo = caplog.text.replace(" ", "")
    assert "7654321" not in testo and "7654322" not in testo


# ================================================================== settimane tipo di un'officina (end to end)
def test_sim_settimana_tipo_officina(db):
    """Lunedì-sabato: tre lavori al giorno, uno dopo l'altro: nessuna sovrapposizione, la settimana in ordine."""
    clienti = ["Mario Rossi", "Luigi Bianchi", "Anna Verdi", "Paolo Neri", "Sara Gallo", "Marco Fontana"]
    for g in range(6):
        giorno_ = date(2026, 12, 14) + timedelta(days=g)
        for k, (ora_, dur) in enumerate([("08:30", 90), ("10:00", 120), ("14:00", 60)]):
            a = D.crea_appuntamento(db, 1, {"quando": f"{giorno_.isoformat()} {ora_}", "durata_min": dur,
                                            "titolo": ["Tagliando", "Freni", "Gomme"][k], "cliente": clienti[g],
                                            "telefono": f"333 000 00{g}{k}", "targa": f"AA{g}{k}0BB"})
            assert a["ok"] and "attenzione" not in a, a
    sett = _ag(db, 1, giorno="lunedì", giorni=7)
    assert len(sett) == 18 and _ore(sett)[:3] == ["14 08:30", "14 10:00", "14 14:00"] and _ore(sett)[-1] == "19 14:00"
    assert [D.dt(x["inizio"]) for x in sett] == sorted(D.dt(x["inizio"]) for x in sett)
    # stesso nome con un altro telefono: è lo stesso cliente (il telefono già in rubrica non si sovrascrive)
    assert db.execute("SELECT count(*) AS n FROM studio_clienti WHERE dealer_id=1").fetchone()["n"] == 6
    assert db.execute("SELECT count(*) AS n FROM studio_veicoli WHERE dealer_id=1").fetchone()["n"] == 18
    assert _ag(db, 1, giorno="domenica") == []


def test_sim_lunedi_pieno_con_vendite(db):
    """Officina e vendite in parallelo: si sovrappone solo dentro lo stesso tipo."""
    assert "attenzione" not in D.crea_appuntamento(db, 1, {"quando": "lunedì 9:00", "titolo": "Distribuzione", "durata_min": "3 ore"})
    assert "attenzione" not in D.crea_appuntamento(db, 1, {"quando": "lunedì 10:00", "tipo": "vendita", "titolo": "Prova Golf"})
    x = D.crea_appuntamento(db, 1, {"quando": "lunedì 11:30", "titolo": "Tagliando"})
    assert "Distribuzione (14/12 09:00)" in x["attenzione"]
    assert "attenzione" not in D.crea_appuntamento(db, 1, {"quando": "lunedì 12:30", "titolo": "Gomme", "durata_min": 30})
    v = _ag(db, 1, giorno="lunedì")
    assert [x["titolo"] for x in v] == ["Distribuzione", "Prova Golf", "Tagliando", "Gomme"]
    assert [x["tipo"] for x in v] == ["officina", "vendita", "officina", "officina"]


def test_sim_cliente_chiama_per_spostare(db):
    """Il cliente chiama: "non riesco giovedì, facciamo venerdì alle 15". Messaggio nuovo pronto, giovedì libero."""
    a = D.crea_appuntamento(db, 1, {"quando": "giovedì alle 9", "titolo": "Tagliando", "cliente": "Carla Gialli",
                                    "telefono": "+39 349 1234567", "targa": "CG 123 CG", "marca": "Toyota", "modello": "Yaris"})
    D.crea_appuntamento(db, 1, {"quando": "venerdì alle 15", "titolo": "Freni"})
    s = D.sposta_appuntamento(db, 1, {"id": a["id"], "quando": "venerdì alle 15"})
    assert s["nuovo_orario"] == "18/12 15:00" and "Freni (18/12 15:00)" in s["attenzione"]
    import urllib.parse
    t = urllib.parse.unquote(s["messaggio_cliente"].split("text=")[1])
    assert "spostato a venerdì 18/12 alle 15:00" in t and "Toyota Yaris" in t
    s = D.sposta_appuntamento(db, 1, {"id": a["id"], "quando": "venerdì alle 16"})
    assert "attenzione" not in s
    assert _ag(db, 1, giorno="giovedì") == [] and _ore(_ag(db, 1, giorno="venerdì")) == ["18 15:00", "18 16:00"]


def test_sim_settimana_con_visite_dal_sito(db):
    """Il titolare ha fissato dal sito tre visite ai privati: le vede in agenda con l'officina, in ordine."""
    D.crea_appuntamento(db, 1, {"quando": "2026-12-15 08:30", "titolo": "Tagliando"})
    D.crea_appuntamento(db, 1, {"quando": "2026-12-15 16:00", "titolo": "Consegna", "tipo": "vendita"})
    p1 = _visita(db, 1, "2026-12-15", "9:30", titolo="Panda 2019", citta="Monza")
    _visita(db, 1, "2026-12-16", "15:00", titolo="Clio")
    _visita(db, 1, "2026-12-17", "10:00", stato="annullato")
    _visita(db, 2, "2026-12-15", "9:00")
    sett = _ag(db, 1, giorno="lunedì", giorni=7)
    assert _ore(sett) == ["15 08:30", "15 09:30", "15 16:00", "16 15:00"]
    assert sett[1]["id"] == f"p{p1}" and sett[1]["tipo"] == "acquisto"
    with pytest.raises(D.Errore):
        D.sposta_appuntamento(db, 1, {"id": sett[1]["id"], "annulla": True})
    assert len(_ag(db, 1, giorno="lunedì", giorni=7)) == 4


def test_sim_omonimi_al_telefono(db):
    """Due Mario Rossi in rubrica: a voce "Rossi" non basta, con il numero o la targa sì; nessun doppione."""
    _rubrica(db)
    prima = db.execute("SELECT count(*) AS n FROM studio_clienti").fetchone()["n"]
    with pytest.raises(D.Errore) as e:
        D.crea_appuntamento(db, 1, {"quando": "martedì 10:00", "cliente": "Rossi"})
    assert "Quale" in str(e.value)
    assert D.crea_appuntamento(db, 1, {"quando": "martedì 10:00", "cliente": "Rossi", "telefono": "3331112244"})["cliente"] == "Luigi Rossi"
    assert D.crea_appuntamento(db, 1, {"quando": "martedì 11:00", "cliente": "Mario Rossi"})["cliente"] == "Mario Rossi"
    assert D.crea_appuntamento(db, 1, {"quando": "martedì 12:00", "targa": "AB123CD"})["cliente"] == "Mario Rossi"
    assert db.execute("SELECT count(*) AS n FROM studio_clienti").fetchone()["n"] == prima
    assert [x["cliente"] for x in _ag(db, 1, giorno="martedì")] == ["Luigi Rossi", "Mario Rossi", "Mario Rossi"]


def test_sim_cambio_ora_legale_settimana(db):
    """La settimana del cambio d'ora (fine marzo 2027): le 9:00 restano le 9:00 tutti i giorni."""
    for g in range(22, 29):
        D.crea_appuntamento(db, 1, {"quando": f"2027-03-{g} 09:00", "titolo": f"G{g}", "tipo": "vendita"})
    v = _ag(db, 1, giorno="2027-03-22", giorni=7)
    assert [D.dt(x["inizio"]).astimezone(ROMA).strftime("%H:%M") for x in v] == ["09:00"] * 7
    assert D.dt(v[-1]["inizio"]).astimezone(timezone.utc).hour == 7 and D.dt(v[0]["inizio"]).astimezone(timezone.utc).hour == 8
    x = D.crea_appuntamento(db, 1, {"quando": "2027-03-28 02:30", "tipo": "altro"})
    assert x["quando"] == "28/03 03:30"
    # e a ottobre si torna alla solare
    D.crea_appuntamento(db, 1, {"quando": "2026-10-25 09:00", "tipo": "vendita"})
    D.crea_appuntamento(db, 1, {"quando": "2026-10-24 09:00", "tipo": "vendita"})
    assert _ore(_ag(db, 1, giorno="2026-10-24", giorni=2)) == ["24 09:00", "25 09:00"]


def test_sim_solo_targa_e_auto_che_cambia_cliente(db):
    """Il meccanico dice solo la targa: cliente dalla rubrica; un'auto nuova senza cliente resta senza messaggio."""
    D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": "Elena Costa", "telefono": "340 111 2222", "targa": "EC111EC",
                          "marca": "Peugeot", "modello": "208", "km": "60.000"})
    a = D.crea_appuntamento(db, 1, {"quando": "mercoledì 9:00", "targa": "ec111ec", "titolo": "Richiamo"})
    assert a["cliente"] == "Elena Costa" and "Peugeot 208" in a["veicolo"] and a["messaggio_cliente"]
    b = D.crea_appuntamento(db, 1, {"quando": "mercoledì 11:00", "targa": "NN000NN"})
    assert b["cliente"] is None and "messaggio_cliente" not in b
    assert D.cerca_clienti(db, 1, {"testo": "EC111"})["clienti"][0]["nome"] == "Elena Costa"


def test_sim_segreteria_della_giornata(db):
    """La mattina: promemoria scaduti, avvisi letti dalla pagina, un promemoria per domani che non si vede ancora."""
    D.promemoria(db, 1, {"testo": "Chiamare il fornitore di gomme", "quando": "2020-01-01 08:00"})
    D.promemoria(db, 1, {"testo": "Ritirare il furgone", "quando": "2099-12-13 08:00"})
    D.promemoria(db, 1, {"testo": "Subito", "quando": "ieri alle 8"})
    D.avviso(db, 1, "ricambi", "scorta:oggi", "3 ricambi sotto scorta")
    nuovi = D.avvisi_nuovi(db, 1)
    assert {x["titolo"] for x in nuovi} == {"Promemoria", "3 ricambi sotto scorta"} and len(nuovi) == 3
    SA._avvisi(db, 1, {"letti": ", ".join(str(x["id"]) for x in nuovi)})
    assert D.avvisi_nuovi(db, 1) == []


def test_sim_officina_chiusa_e_appuntamenti_nel_passato(db):
    """L'assistente capisce male il giorno: l'appuntamento si fissa ma avvisa (domenica chiuso, data passata)."""
    a = D.crea_appuntamento(db, 1, {"quando": "domenica alle 10", "titolo": "Gomme"})
    assert "domenica l'officina è chiusa" in a["attenzione"]
    b = D.crea_appuntamento(db, 1, {"quando": "10/12 alle 10", "titolo": "Gomme"})
    assert "nel passato" in b["attenzione"]
    c = D.crea_appuntamento(db, 1, {"quando": "sabato alle 11", "titolo": "Gomme"})     # oggi sabato: aperto, futuro
    assert "attenzione" not in c
    d = D.crea_appuntamento(db, 1, {"quando": "domenica alle 10", "titolo": "Fiera", "tipo": "altro"})
    assert "attenzione" not in d


def test_sim_settimana_due_saloni(db):
    """Due saloni con la stessa settimana: ognuno vede, sposta e messaggia solo i suoi."""
    for did, tel in ((1, "3331000001"), (2, "3332000002")):
        for g in ("lunedì", "martedì", "mercoledì"):
            D.crea_appuntamento(db, did, {"quando": f"{g} 9:00", "cliente": "Mario Rossi", "telefono": tel, "targa": "AB123CD"})
    s1, s2 = _ag(db, 1, giorno="lunedì", giorni=7), _ag(db, 2, giorno="lunedì", giorni=7)
    assert len(s1) == len(s2) == 3 and not ({x["id"] for x in s1} & {x["id"] for x in s2})
    for x in s1:
        with pytest.raises(D.Errore):
            D.sposta_appuntamento(db, 2, {"id": x["id"], "annulla": True})
    assert D.messaggio_cliente(db, 2, {"cliente": "Mario Rossi", "testo": "x"})["whatsapp"].startswith("https://wa.me/393332000002")
    assert db.execute("SELECT count(*) AS n FROM studio_veicoli WHERE upper(targa)='AB123CD'").fetchone()["n"] == 2


def test_sim_dal_lavoro_pronto_al_ritiro(db):
    """Accettazione, appuntamento di ritiro, lavoro pronto: messaggio con totale in euro italiani e primo nome."""
    l = D.apri_lavoro(db, 1, {"descrizione": "Distribuzione", "cliente": "Giuseppe Verdi", "telefono": "0039 335 7654321",
                              "targa": "GV 100 GV", "marca": "Alfa Romeo", "modello": "Giulietta"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "descrizione": "Kit distribuzione", "prezzo": 1500, "costo": 900})
    a = D.crea_appuntamento(db, 1, {"quando": "venerdì 17:30", "titolo": "Ritiro Giulietta", "cliente": "Giuseppe Verdi",
                                    "lavoro_id": l["numero"]})
    assert a["veicolo"] == "" and a["messaggio_cliente"].startswith("https://wa.me/393357654321")
    p = D.cambia_stato_lavoro(db, 1, {"lavoro_id": l["numero"], "stato": "pronto"})
    t = p["messaggio_cliente"]["testo"]
    assert t.startswith("Buongiorno Giuseppe, la sua Alfa Romeo Giulietta è pronta") and "1.830,00 €" in t
    assert _ag(db, 1, giorno="venerdì")[0]["lavoro_id"] == l["id"]


def test_sim_promemoria_domani_in_utc(db, monkeypatch):
    """La sera prima (dalle 17): l'avviso "domani hai N clienti" conta anche chi viene a mezzanotte e mezza.
    Prima: il giorno si calcolava nel fuso della sessione (UTC in produzione) e le 00:30 di Roma finivano il giorno prima."""
    # unione con q9: l'avviso porta l'ora del giro (quando = adesso) e avvisi_nuovi mostra solo quelli già passati:
    # la "sera prima" è quindi l'ultima sera delle 18 già trascorsa; "1 cliente" al singolare (q9)
    vero = datetime.now(ROMA)
    sera = vero.replace(hour=18, minute=0, second=0, microsecond=0)
    if sera > vero:
        sera -= timedelta(days=1)
    monkeypatch.setattr(D, "ora", lambda: sera)
    domani = (sera.date() + timedelta(days=1)).isoformat()
    D.crea_appuntamento(db, 1, {"quando": f"{domani} 00:30", "cliente": "Notturno", "telefono": "3330000000", "tipo": "altro"})
    SA.automazioni(db, 1, sera, cacce=False)
    a = [x for x in D.avvisi_nuovi(db, 1) if x["tipo"] == "agenda" and x["titolo"].startswith("Domani")]
    assert a and "1 cliente " in a[0]["titolo"]
