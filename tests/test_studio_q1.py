"""Skovo Studio q1 (12/12): l'officina di studio_dati.py messa sotto torchio.

Schede (apri_lavoro, trova_lavoro/_lavoro_riga: numero detto a voce vs id interno _id), righe (scarico e reso del
magazzino, ricarico, "da ordinare"), ore (inizia/ferma/lavorate), totali (IVA, arrotondamenti, manodopera dalle ore),
stati, fattura elettronica (privato/azienda, codice destinatario/PEC, numerazione senza buchi).

Con Postgres vero (tests/pg_vero): se non c'è, i test con il database si saltano. Ogni test ha il SUO salone
(dealer_id nuovo): niente pulizie tra un test e l'altro e, già che ci siamo, l'isolamento tra saloni è sempre provato.
Niente rete: l'invio allo SDI, quando serve, è il fornitore finto (FATTURA_API_KEY=finto)."""
from __future__ import annotations

import random
import re
from decimal import ROUND_HALF_UP, Decimal

import pytest

from dealfinder.integrazioni import fattura_sdi as F
from dealfinder.web import studio_dati as D

_PG: dict = {}


# ------------------------------------------------------------------ codici fiscali e partite IVA validi (calcolati)
def cf_valido(corpo15: str) -> str:
    s = 0
    for i, ch in enumerate(corpo15):
        s += F._CF_DISPARI[ch] if i % 2 == 0 else (int(ch) if ch.isdigit() else ord(ch) - 65)
    return corpo15 + chr(65 + s % 26)


def piva_valida(base10: str) -> str:
    s = 0
    for i, ch in enumerate(base10):
        n = int(ch)
        if i % 2:
            n *= 2
            n = n - 9 if n > 9 else n
        s += n
    return base10 + str((10 - s % 10) % 10)


CF_MARIO = cf_valido("RSSMRA80A01F205")
CF_ANNA = cf_valido("BNCNNA75C41L219")
PIVA_CLIENTE = piva_valida("0123456789")
PIVA_SALONE = "12345678903"


def _cent(x) -> float:
    return float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


# ------------------------------------------------------------------ database
def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_q1")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra(db, "066_gestionale.sql", "067_gestionale_canali.sql", "068_gestionale_inserimento.sql",
                          "070_gestionale_comprata.sql", "071_gestionale_annunci_rata.sql", "072_gestionale_pratica.sql",
                          "073_foto_risparmio.sql", "074_studio.sql")
        _PG["db"] = db
    return _PG["db"]


@pytest.fixture
def db():
    d = _db()
    if d is None:
        pytest.skip("Postgres vero non disponibile")
    return d


@pytest.fixture(autouse=True)
def _senza_sdi(monkeypatch):
    monkeypatch.delenv("FATTURA_API_KEY", raising=False)


def nuovo_salone(db, nome="Officina Prova", fiscale=False) -> int:
    did = db.execute("INSERT INTO dealers (name) VALUES (%s) RETURNING id", (nome,)).fetchone()["id"]
    if fiscale:
        db.execute("INSERT INTO gestionale_pratica_saloni (dealer_id, ragione_sociale, piva, indirizzo, civico, cap, comune, provincia) "
                   "VALUES (%s, %s, %s, 'Via Milano', '10', '20099', 'Sesto San Giovanni', 'MI')", (did, nome + " srl", PIVA_SALONE))
    return did


@pytest.fixture
def did(db):
    return nuovo_salone(db, fiscale=True)


def ore_fa(db, lid_interno: int, minuti: float, operatore=None, chiusa=True):
    """Una sessione di lavoro di `minuti`, finita adesso (o ancora aperta)."""
    db.execute("INSERT INTO studio_ore (lavoro_id, dealer_id, operatore, inizio, fine) "
               "SELECT id, dealer_id, %s, now() - make_interval(secs => %s), " + ("now()" if chiusa else "NULL") +
               " FROM studio_lavori WHERE id=%s", (operatore, minuti * 60, lid_interno))


def cliente_fattura(db, did, nome="Mario Rossi", **dati) -> dict:
    c = D.cliente(db, did, nome, dati.pop("telefono", None))
    campi = {"codice_fiscale": CF_MARIO, "indirizzo": "Via Verdi 1", "cap": "20099", "comune": "Sesto San Giovanni",
             "provincia": "MI", **dati}
    return D.salva_cliente(db, did, {"id": c["id"], **campi})["cliente"]


def numeri_fattura(db, did) -> int:
    r = db.execute("SELECT ultimo FROM gestionale_pratica_numeri WHERE dealer_id=%s AND cosa='fattura'", (did,)).fetchone()
    return int(r["ultimo"]) if r else 0


def xml_di(db, did, numero_scheda):
    l = D.trova_lavoro(db, did, {"lavoro_id": numero_scheda})
    return D.fattura_xml(db, did, l["id"])


# ================================================================== senza database
@pytest.mark.parametrize("testo,atteso", [
    ("12,5", 12.5), ("12.5", 12.5), ("12", 12.0), (12, 12.0), (12.5, 12.5), (Decimal("7.30"), 7.3),
    ("€ 30", 30.0), ("30 €", 30.0), ("30€", 30.0), (" 1 250 ", 1250.0), ("1.250,00", 1250.0), ("1.250,5", 1250.5),
    ("12.345,67", 12345.67), ("€ 1.000,00", 1000.0), ("0", 0.0), ("0,0", 0.0), ("-10", -10.0), ("-7,5", -7.5),
    ("1 250", 1250.0), ("", None), (None, None), ("dodici", None), ("12 euro", None), ("abc,de", None),
    ("3,", 3.0), (",5", 0.5), ("0,01", 0.01), ("99,999", 99.999), ("100", 100.0), ("  45,00  ", 45.0),
])
def test_num_numeri_detti_e_scritti(testo, atteso):
    assert D.num(testo) == atteso


@pytest.mark.parametrize("testo,atteso", [
    (85000, 85000), (85000.0, 85000), ("85000", 85000), ("85.000", 85000), ("85 000", 85000), ("85.000 km", 85000),
    ("85000km", 85000), ("85000 KM", 85000), ("85mila", 85000), ("85 mila", 85000), ("85 mila km", 85000),
    ("12,5 mila", 12500), ("1.234.567", 1234567), ("150.000", 150000), (Decimal("90000"), 90000), ("0", None), (0, None),
    (-5, None), ("-5", None), ("", None), (None, None), ("tanti", None), ("circa 80000", None), (True, None),
    ("3.000.000", None), ("  120000  ", 120000), ("7", 7), ("120,000", 120000),
])
def test_km_detti_a_voce(testo, atteso):
    assert D._km(testo) == atteso


@pytest.mark.parametrize("v,atteso", [
    (True, True), (False, False), (1, True), (0, False), ("no", False), ("NO", False), ("false", False), ("0", False),
    ("falso", False), ("non pagato", False), ("sì", True), ("si", True), ("Sì ", True), ("true", True), ("1", True),
    ("pagato", True), ("", None), (None, None), ("forse", None), ("boh", None),
])
def test_si_no_da_testo(v, atteso):
    assert D._si_no(v) is atteso


@pytest.mark.parametrize("t,atteso", [
    (" ab 123-cd ", "AB123CD"), ("AB123CD", "AB123CD"), ("ab.123.cd", "AB123CD"), ("", None), (None, None),
    ("---", None), ("ZA 000 AA", "ZA000AA"), ("ab123cd\n", "AB123CD"), ("é", None), (1234, "1234"),
])
def test_targa_pulita(t, atteso):
    assert D.targa_pulita(t) == atteso


@pytest.mark.parametrize("c,mancano", [
    (None, ["cliente"]),
    ({}, ["cliente"]),
    ({"codice_fiscale": "X", "indirizzo": "a", "cap": "1", "comune": "c", "provincia": "MI"}, []),
    ({"piva": "1", "indirizzo": "a", "cap": "1", "comune": "c", "provincia": "MI"}, []),
    ({"piva": "1", "indirizzo": "a", "cap": "1", "comune": "c"}, ["provincia"]),
    ({"codice_fiscale": "", "piva": None, "indirizzo": "a", "cap": "1", "comune": "c", "provincia": "MI"},
     ["codice fiscale o partita IVA"]),
    ({"codice_fiscale": "X", "indirizzo": "", "cap": "", "comune": "c", "provincia": "MI"}, ["indirizzo", "CAP"]),
    ({"codice_fiscale": "X"}, ["indirizzo", "CAP", "comune", "provincia"]),
])
def test_dati_fattura_mancanti(c, mancano):
    assert D.dati_fattura_mancanti(c) == mancano


_CED = {"denominazione": "WRC Auto srl", "piva": PIVA_SALONE, "indirizzo": "Via Milano", "civico": "10", "cap": "20099",
        "comune": "Sesto San Giovanni", "provincia": "MI"}
_CESS = {"tipo": "privato", "nome": "Mario", "cognome": "Rossi", "codice_fiscale": CF_MARIO, "indirizzo": "Via Verdi 1",
         "cap": "20099", "comune": "Sesto", "provincia": "MI"}


def _righe_casuali(seme: int) -> list:
    rnd = random.Random(seme)
    return [{"descrizione": f"riga {i}", "importo": round(rnd.uniform(0.01, 80), 2)} for i in range(rnd.randint(1, 40))]


@pytest.mark.parametrize("seme", range(25))
def test_xml_con_importi_netti_imposta_sul_totale(seme):
    """Righe IVA esclusa: imponibile = somma esatta, imposta = imponibile x 22% una volta sola, XML sempre valido."""
    righe = _righe_casuali(seme)
    doc = {"numero": "1", "data": "2026-12-12", "anno": 2026, "regime": "ordinaria", "aliquota": 22, "importi_netti": True,
           "righe": righe}
    t = F.importi(doc)
    somma = sum(Decimal(str(r["importo"])) for r in righe)
    assert t["imponibile"] == somma
    assert t["imposta"] == (somma * Decimal("0.22")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    xml, _ = F.genera_xml(_CED, _CESS, doc)
    assert F.valida_struttura(xml) == []


@pytest.mark.parametrize("n", [10, 20, 40])
def test_xml_scorporo_riga_per_riga_su_tante_righe_si_spostava(n):
    """Il motivo del cambio: 1,01 € netti per riga, scorporati da lordi arrotondati, perdono un centesimo di IVA per
    riga; con importi_netti l'imposta è quella vera."""
    righe_lorde = [{"descrizione": "x", "importo": _cent(1.01 * 1.22)} for _ in range(n)]
    vecchio = F.importi({"regime": "ordinaria", "aliquota": 22, "righe": righe_lorde})
    giusta = (Decimal("1.01") * n * Decimal("0.22")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    assert vecchio["imposta"] != giusta
    nuovo = F.importi({"regime": "ordinaria", "aliquota": 22, "importi_netti": True,
                       "righe": [{"descrizione": "x", "importo": 1.01}] * n})
    assert nuovo["imposta"] == giusta and nuovo["imponibile"] == Decimal("1.01") * n


def test_xml_margine_e_lordi_non_cambiano():
    m = F.importi({"regime": "margine", "importi_netti": True, "righe": [{"descrizione": "auto", "importo": 10000}]})
    assert m["imposta"] == 0 and m["imponibile"] == 10000
    o = F.importi({"regime": "ordinaria", "aliquota": 22, "righe": [{"descrizione": "x", "importo": 122}]})
    assert o["imponibile"] == Decimal("100.00") and o["imposta"] == Decimal("22.00")


# ================================================================== schede: apertura e ricerca
@pytest.mark.parametrize("km,atteso", [
    (85000, 85000), ("85000", 85000), ("85.000", 85000), ("85.000 km", 85000), ("85 mila", 85000), (None, None),
    ("", None), ("non lo so", None), (0, None), ("120,000", 120000),
])
def test_apri_lavoro_km_detti_a_voce(db, did, km, atteso):
    l = D.apri_lavoro(db, did, {"descrizione": "Tagliando", "cliente": "Pino", "targa": "AA111AA", "km": km})
    r = db.execute("SELECT l.km_ingresso, v.km FROM studio_lavori l JOIN studio_veicoli v ON v.id=l.veicolo_id WHERE l.id=%s",
                   (l["id"],)).fetchone()
    assert r["km_ingresso"] == atteso and r["km"] == atteso


@pytest.mark.parametrize("a,errore", [
    ({}, "che lavoro"), ({"descrizione": "   "}, "che lavoro"), ({"descrizione": "Tagliando"}, "targa o il nome"),
    ({"descrizione": "Tagliando", "targa": "---"}, "targa o il nome"),
    ({"descrizione": "Tagliando", "auto_salone_id": "abc"}, "auto del salone"),
    ({"descrizione": "Tagliando", "auto_salone_id": 999999}, "auto del salone"),
])
def test_apri_lavoro_errori_chiari(db, did, a, errore):
    with pytest.raises(D.Errore, match=errore):
        D.apri_lavoro(db, did, a)


def test_apri_lavoro_auto_di_un_altro_salone_no(db, did):
    altro = nuovo_salone(db, "Altro")
    g = db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, anno, km, prezzo) VALUES (%s, 'Fiat', 'Punto', 2015, 90000, 5000) "
                   "RETURNING id", (altro,)).fetchone()["id"]
    with pytest.raises(D.Errore):
        D.apri_lavoro(db, did, {"descrizione": "Preparazione", "auto_salone_id": g})
    assert D.apri_lavoro(db, altro, {"descrizione": "Preparazione", "auto_salone_id": str(g)})["cliente"] == "auto del salone"


def test_numeri_scheda_progressivi_per_salone(db, did):
    altro = nuovo_salone(db, "Altro")
    nums = [D.apri_lavoro(db, did, {"descrizione": f"L{i}", "cliente": f"C{i}"})["numero"] for i in range(3)]
    assert nums == [1, 2, 3]
    assert D.apri_lavoro(db, altro, {"descrizione": "X", "cliente": "Y"})["numero"] == 1


@pytest.mark.parametrize("chiave,valore,trova", [
    ("lavoro_id", 2, 2), ("lavoro_id", "2", 2), ("lavoro_id", "scheda 2", 2), ("lavoro_id", "n. 2", 2), ("numero", " 2 ", 2),
    ("numero", 1, 1), ("lavoro_id", "la 1", 1), ("targa", "bb 222-bb", 2), ("targa", "BB222BB", 2), ("cliente", "verdi", 2),
    ("cliente", "ROSSI", 1),
])
def test_trova_lavoro_per_numero_targa_cliente(db, did, chiave, valore, trova):
    D.apri_lavoro(db, did, {"descrizione": "Uno", "cliente": "Mario Rossi", "targa": "AA111AA"})
    D.apri_lavoro(db, did, {"descrizione": "Due", "cliente": "Luigi Verdi", "targa": "BB222BB"})
    assert D.trova_lavoro(db, did, {chiave: valore})["numero"] == trova


@pytest.mark.parametrize("a", [{"lavoro_id": "abc"}, {"lavoro_id": "2 o 3"}, {"lavoro_id": 99}, {"targa": "ZZ999ZZ"},
                               {"cliente": "nessuno"}, {}, {"_id": "x"}])
def test_trova_lavoro_non_trovata(db, did, a):
    D.apri_lavoro(db, did, {"descrizione": "Uno", "cliente": "Mario Rossi", "targa": "AA111AA"})
    with pytest.raises(D.Errore):
        D.trova_lavoro(db, did, a)


def test_numero_e_id_interno_non_si_confondono(db, did):
    """Il titolare dice il NUMERO della scheda; le pagine mandano l'id interno (_id). Con più saloni i due divergono."""
    altro = nuovo_salone(db, "Altro")
    for i in range(3):
        D.apri_lavoro(db, altro, {"descrizione": f"A{i}", "cliente": f"A{i}"})
    l = D.apri_lavoro(db, did, {"descrizione": "Mia", "cliente": "Mio"})
    assert l["numero"] == 1 and l["id"] != 1
    assert D.trova_lavoro(db, did, {"_id": l["id"]})["numero"] == 1
    assert D.trova_lavoro(db, did, {"lavoro_id": 1})["id"] == l["id"]
    with pytest.raises(D.Errore):
        D.trova_lavoro(db, did, {"_id": l["id"] - 1})                  # id di un altro salone: non si vede
    # _id ha la precedenza su un numero sporco arrivato insieme
    assert D.trova_lavoro(db, did, {"_id": l["id"], "lavoro_id": 77})["id"] == l["id"]


def test_trova_per_targa_preferisce_la_scheda_aperta(db, did):
    a = D.apri_lavoro(db, did, {"descrizione": "Vecchia", "cliente": "Pino", "targa": "CC333CC"})
    D.apri_lavoro(db, did, {"descrizione": "Nuova", "targa": "CC333CC"})
    D.cambia_stato_lavoro(db, did, {"lavoro_id": 2, "stato": "consegnato"})
    assert D.trova_lavoro(db, did, {"targa": "cc333cc"})["id"] == a["id"]


# ================================================================== righe e magazzino
@pytest.mark.parametrize("a,prezzo,qta", [
    ({"descrizione": "Pastiglie", "prezzo": "12,5"}, 12.5, 1), ({"descrizione": "Dischi", "prezzo": "1.250,00"}, 1250.0, 1),
    ({"descrizione": "Olio", "prezzo": "€ 9,90", "quantita": "4"}, 9.9, 4), ({"descrizione": "Olio", "costo": "10"}, 13.0, 1),
    ({"descrizione": "Olio", "costo": 8, "quantita": "1,5"}, 10.4, 1.5), ({"descrizione": "Olio", "costo": 8, "prezzo": 9}, 9.0, 1),
    ({"descrizione": "Candele", "prezzo": 5, "quantita": None}, 5.0, 1), ({"descrizione": "Candele", "prezzo": 5, "quantita": ""}, 5.0, 1),
    ({"tipo": "manodopera", "quantita": "2"}, 45.0, 2), ({"tipo": "manodopera", "quantita": 0.5, "prezzo": "60"}, 60.0, 0.5),
    ({"tipo": "altro", "descrizione": "Smaltimento", "prezzo": "3,50"}, 3.5, 1),
    ({"tipo": "boh", "descrizione": "Spazzole", "prezzo": 20}, 20.0, 1),
])
def test_aggiungi_riga_prezzi_detti_a_voce(db, did, a, prezzo, qta):
    l = D.apri_lavoro(db, did, {"descrizione": "Lavoro", "cliente": "Pino"})
    r = D.aggiungi_riga(db, did, {"lavoro_id": l["numero"], **a})
    assert r["prezzo_unit"] == prezzo and r["quantita"] == qta
    assert r["totale_scheda"] == _cent(_cent(prezzo * qta) * 1.22)


@pytest.mark.parametrize("q", ["0", 0, "-2", -1, "-0,5"])
def test_aggiungi_riga_quantita_zero_o_negativa_rifiutata(db, did, q):
    """Una quantità negativa faceva RISALIRE il magazzino (quantita - (-2)) senza nessun reso."""
    D.carica_ricambio(db, did, {"codice": "OC90", "descrizione": "Filtro olio", "quantita": 3, "costo": 8})
    l = D.apri_lavoro(db, did, {"descrizione": "Tagliando", "cliente": "Pino"})
    with pytest.raises(D.Errore, match="quantità"):
        D.aggiungi_riga(db, did, {"lavoro_id": l["numero"], "codice": "OC90", "quantita": q})
    assert D.magazzino(db, did, {})["ricambi"][0]["quantita"] == 3


def test_aggiungi_riga_codice_diverso_non_scala_un_altro_pezzo(db, did):
    """Codice detto P1 (non in magazzino) + descrizione 'pastiglie': prima scalava le pastiglie P2 del magazzino."""
    D.carica_ricambio(db, did, {"codice": "P2", "descrizione": "Pastiglie posteriori", "quantita": 2, "costo": 20})
    l = D.apri_lavoro(db, did, {"descrizione": "Freni", "cliente": "Pino"})
    r = D.aggiungi_riga(db, did, {"lavoro_id": l["numero"], "codice": "P1", "descrizione": "pastiglie", "costo": 30})
    assert r["da_ordinare"] and not r["dal_magazzino"]
    assert D.magazzino(db, did, {})["ricambi"][0]["quantita"] == 2
    riga = db.execute("SELECT codice, ricambio_id FROM studio_righe WHERE id=%s", (r["riga_id"],)).fetchone()
    assert riga == {"codice": "P1", "ricambio_id": None}


@pytest.mark.parametrize("a,scala", [
    ({"codice": "oc90"}, True), ({"codice": " OC90 "}, True), ({"descrizione": "filtro olio"}, True),
    ({"descrizione": "FILTRO"}, True), ({"codice": "OC90", "descrizione": "qualsiasi"}, True),
    ({"descrizione": "filtro aria"}, False), ({"codice": "XX1"}, False),
])
def test_aggiungi_riga_scarico_dal_magazzino(db, did, a, scala):
    D.carica_ricambio(db, did, {"codice": "OC90", "descrizione": "Filtro olio", "quantita": 2, "costo": 8})
    l = D.apri_lavoro(db, did, {"descrizione": "Tagliando", "cliente": "Pino"})
    r = D.aggiungi_riga(db, did, {"lavoro_id": l["numero"], **a})
    assert r["dal_magazzino"] is scala
    assert D.magazzino(db, did, {})["ricambi"][0]["quantita"] == (1 if scala else 2)
    stato = D.trova_lavoro(db, did, {"lavoro_id": l["numero"]})["stato"]
    assert stato == ("aperto" if scala else "attesa_ricambi")


def test_aggiungi_riga_magazzino_insufficiente_va_da_ordinare(db, did):
    D.carica_ricambio(db, did, {"codice": "B1", "descrizione": "Batteria", "quantita": 1, "costo": 70})
    l = D.apri_lavoro(db, did, {"descrizione": "Batterie", "cliente": "Pino"})
    r = D.aggiungi_riga(db, did, {"lavoro_id": l["numero"], "codice": "B1", "quantita": 2})
    assert r["da_ordinare"] and r["prezzo_unit"] == 91.0
    assert D.magazzino(db, did, {})["ricambi"][0]["quantita"] == 1


def test_aggiungi_riga_senza_prezzo_avvisa(db, did):
    l = D.apri_lavoro(db, did, {"descrizione": "X", "cliente": "Pino"})
    r = D.aggiungi_riga(db, did, {"lavoro_id": l["numero"], "descrizione": "Guarnizione"})
    assert r["attenzione"] == "manca il prezzo del ricambio" and r["prezzo_unit"] == 0
    with pytest.raises(D.Errore, match="cosa aggiungere"):
        D.aggiungi_riga(db, did, {"lavoro_id": l["numero"], "tipo": "altro"})


def test_ricarico_dalle_impostazioni(db, did):
    D.salva_impostazioni(db, did, {"ricarico_pct": "40"})
    l = D.apri_lavoro(db, did, {"descrizione": "X", "cliente": "Pino"})
    assert D.aggiungi_riga(db, did, {"lavoro_id": 1, "descrizione": "Cinghia", "costo": "25,00"})["prezzo_unit"] == 35.0
    assert l["numero"] == 1


def test_magazzino_di_un_altro_salone_non_si_tocca(db, did):
    altro = nuovo_salone(db, "Altro")
    D.carica_ricambio(db, altro, {"codice": "OC90", "descrizione": "Filtro olio", "quantita": 5, "costo": 8})
    l = D.apri_lavoro(db, did, {"descrizione": "Tagliando", "cliente": "Pino"})
    r = D.aggiungi_riga(db, did, {"lavoro_id": l["numero"], "codice": "OC90"})
    assert r["da_ordinare"] and D.magazzino(db, altro, {})["ricambi"][0]["quantita"] == 5


@pytest.mark.parametrize("stato", ["fatturato", "annullato"])
def test_scheda_chiusa_niente_righe_ne_ore(db, did, stato):
    l = D.apri_lavoro(db, did, {"descrizione": "X", "cliente": "Pino"})
    db.execute("UPDATE studio_lavori SET stato=%s WHERE id=%s", (stato, l["id"]))
    with pytest.raises(D.Errore, match="chiusa"):
        D.aggiungi_riga(db, did, {"lavoro_id": 1, "descrizione": "Y", "prezzo": 1})
    with pytest.raises(D.Errore, match="chiusa"):
        D.ore_inizia(db, did, {"lavoro_id": 1, "operatore": "Luca"})


def test_togli_riga_rimette_in_magazzino(db, did):
    D.carica_ricambio(db, did, {"codice": "OC90", "descrizione": "Filtro olio", "quantita": 3, "costo": 8})
    l = D.apri_lavoro(db, did, {"descrizione": "Tagliando", "cliente": "Pino"})
    r = D.aggiungi_riga(db, did, {"lavoro_id": l["numero"], "codice": "OC90", "quantita": "2"})
    assert D.magazzino(db, did, {})["ricambi"][0]["quantita"] == 1
    assert D.togli_riga(db, did, {"riga_id": str(r["riga_id"])})["ok"]
    assert D.magazzino(db, did, {})["ricambi"][0]["quantita"] == 3
    assert D.totali(db, did, l["id"])["imponibile"] == 0


def test_togli_riga_da_ordinare_non_tocca_il_magazzino_e_sblocca(db, did):
    D.carica_ricambio(db, did, {"codice": "B1", "descrizione": "Batteria", "quantita": 1, "costo": 70})
    l = D.apri_lavoro(db, did, {"descrizione": "Batterie", "cliente": "Pino"})
    r = D.aggiungi_riga(db, did, {"lavoro_id": l["numero"], "codice": "B1", "quantita": 2})
    assert D.trova_lavoro(db, did, {"_id": l["id"]})["stato"] == "attesa_ricambi"
    D.togli_riga(db, did, {"riga_id": r["riga_id"]})
    assert D.magazzino(db, did, {})["ricambi"][0]["quantita"] == 1
    assert D.trova_lavoro(db, did, {"_id": l["id"]})["stato"] == "in_lavorazione"     # niente più pezzi mancanti


def test_togli_riga_resta_in_attesa_se_manca_altro(db, did):
    l = D.apri_lavoro(db, did, {"descrizione": "Freni", "cliente": "Pino"})
    r1 = D.aggiungi_riga(db, did, {"lavoro_id": 1, "descrizione": "Pastiglie", "costo": 30})
    D.aggiungi_riga(db, did, {"lavoro_id": 1, "descrizione": "Dischi", "costo": 60})
    D.togli_riga(db, did, {"riga_id": r1["riga_id"]})
    assert D.trova_lavoro(db, did, {"_id": l["id"]})["stato"] == "attesa_ricambi"


@pytest.mark.parametrize("a", [{}, {"riga_id": None}, {"riga_id": "abc"}, {"riga_id": 99999999}])
def test_togli_riga_non_valida(db, did, a):
    with pytest.raises(D.Errore, match="riga non trovata"):
        D.togli_riga(db, did, a)


def test_togli_riga_di_un_altro_salone_e_di_scheda_fatturata(db, did):
    altro = nuovo_salone(db, "Altro")
    D.apri_lavoro(db, did, {"descrizione": "X", "cliente": "Pino"})
    r = D.aggiungi_riga(db, did, {"lavoro_id": 1, "descrizione": "Y", "prezzo": 10})
    with pytest.raises(D.Errore):
        D.togli_riga(db, altro, {"riga_id": r["riga_id"]})
    db.execute("UPDATE studio_lavori SET stato='fatturato', fattura_numero=1, fattura_anno=2026 WHERE dealer_id=%s", (did,))
    with pytest.raises(D.Errore, match="chiusa"):                      # la fattura emessa non cambia più
        D.togli_riga(db, did, {"riga_id": r["riga_id"]})
    assert db.execute("SELECT count(*) AS n FROM studio_righe WHERE id=%s", (r["riga_id"],)).fetchone()["n"] == 1


# ================================================================== ore
def test_ore_inizia_chiude_le_altre_dello_stesso_meccanico_anche_con_maiuscole(db, did):
    """A voce "luca" e "Luca" sono la stessa persona: prima restavano due cronometri aperti."""
    D.apri_lavoro(db, did, {"descrizione": "A", "cliente": "Pino"})
    D.apri_lavoro(db, did, {"descrizione": "B", "cliente": "Gino"})
    D.ore_inizia(db, did, {"lavoro_id": 1, "operatore": "Luca"})
    x = D.ore_inizia(db, did, {"lavoro_id": 2, "operatore": " luca "})
    assert x["chiuse_prima"] == [1]
    assert db.execute("SELECT count(*) AS n FROM studio_ore WHERE dealer_id=%s AND fine IS NULL", (did,)).fetchone()["n"] == 1
    f = D.ore_ferma(db, did, {"operatore": "LUCA"})
    assert f["ok"] and f["fermati"] == 1


def test_ore_ferma_per_cliente_non_ferma_tutti(db, did):
    """ore_ferma con solo il cliente (come lo manda l'assistente) fermava i cronometri di TUTTA l'officina."""
    D.apri_lavoro(db, did, {"descrizione": "A", "cliente": "Mario Rossi"})
    D.apri_lavoro(db, did, {"descrizione": "B", "cliente": "Luigi Verdi"})
    D.ore_inizia(db, did, {"lavoro_id": 1, "operatore": "Luca"})
    D.ore_inizia(db, did, {"lavoro_id": 2, "operatore": "Ciro"})
    f = D.ore_ferma(db, did, {"cliente": "rossi"})
    assert f["fermati"] == 1
    aperte = db.execute("SELECT operatore FROM studio_ore WHERE dealer_id=%s AND fine IS NULL", (did,)).fetchall()
    assert [r["operatore"] for r in aperte] == ["Ciro"]
    f = D.ore_ferma(db, did, {"numero": 2})
    assert f["fermati"] == 1


def test_ore_ferma_senza_niente_in_corso(db, did):
    assert D.ore_ferma(db, did, {}) == {"ok": False, "motivo": "nessun lavoro in corso"}


def test_ore_ferma_non_tocca_un_altro_salone(db, did):
    altro = nuovo_salone(db, "Altro")
    D.apri_lavoro(db, altro, {"descrizione": "A", "cliente": "Pino"})
    D.ore_inizia(db, altro, {"lavoro_id": 1, "operatore": "Luca"})
    assert D.ore_ferma(db, did, {"operatore": "Luca"})["ok"] is False
    assert db.execute("SELECT count(*) AS n FROM studio_ore WHERE dealer_id=%s AND fine IS NULL", (altro,)).fetchone()["n"] == 1


def test_ore_inizia_cambia_stato_solo_se_aperto(db, did):
    D.apri_lavoro(db, did, {"descrizione": "A", "cliente": "Pino"})
    D.aggiungi_riga(db, did, {"lavoro_id": 1, "descrizione": "Pezzo che manca", "costo": 5})
    D.ore_inizia(db, did, {"lavoro_id": 1})
    assert D.trova_lavoro(db, did, {"lavoro_id": 1})["stato"] == "attesa_ricambi"
    D.apri_lavoro(db, did, {"descrizione": "B", "cliente": "Gino"})
    D.ore_inizia(db, did, {"lavoro_id": 2, "operatore": "Ciro"})
    assert D.trova_lavoro(db, did, {"lavoro_id": 2})["stato"] == "in_lavorazione"


@pytest.mark.parametrize("minuti,tariffa,ore", [(90, 50, 1.5), (60, 45, 1.0), (20, 45, 0.33), (45, 48, 0.75), (135, 40, 2.25),
                                                (1, 45, 0.02), (600, 45, 10.0)])
def test_manodopera_dalle_ore(db, did, minuti, tariffa, ore):
    D.salva_impostazioni(db, did, {"tariffa_oraria": tariffa})
    l = D.apri_lavoro(db, did, {"descrizione": "A", "cliente": "Pino"})
    ore_fa(db, l["id"], minuti, "Luca")
    t = D.totali(db, did, l["id"])
    mano = [r for r in t["righe"] if r.get("da_ore")]
    assert len(mano) == 1 and abs(mano[0]["quantita"] - ore) < 0.011 and mano[0]["prezzo_unit"] == tariffa
    assert t["imponibile"] == _cent(mano[0]["quantita"] * tariffa)


def test_manodopera_scritta_sostituisce_quella_dalle_ore(db, did):
    l = D.apri_lavoro(db, did, {"descrizione": "A", "cliente": "Pino"})
    ore_fa(db, l["id"], 120)
    D.aggiungi_riga(db, did, {"lavoro_id": 1, "tipo": "manodopera", "quantita": 1, "prezzo": 50})
    t = D.totali(db, did, l["id"])
    assert t["ore"] == 2.0 and t["imponibile"] == 50 and not any(r.get("da_ore") for r in t["righe"])


def test_ore_di_piu_meccanici_si_sommano(db, did):
    l = D.apri_lavoro(db, did, {"descrizione": "A", "cliente": "Pino"})
    ore_fa(db, l["id"], 60, "Luca")
    ore_fa(db, l["id"], 30, "Ciro")
    assert D.ore_lavorate(db, l["id"]) == 1.5


# ================================================================== totali e IVA
@pytest.mark.parametrize("prezzi,imponibile,iva", [
    (["10,25"], 10.25, 2.26),                # 2,255 -> 2,26 (in float veniva 2,25)
    (["0,25"], 0.25, 0.06),                  # 0,055 -> 0,06
    (["1,25"], 1.25, 0.28),                  # 0,275 -> 0,28
    (["100"], 100.0, 22.0), (["0,01"], 0.01, 0.0), (["12,5", "7,5"], 20.0, 4.4),
    (["33,33", "33,33", "33,34"], 100.0, 22.0), (["1.250,00", "19,90"], 1269.9, 279.38),
    (["0,1", "0,2"], 0.3, 0.07), (["45", "45", "45"], 135.0, 29.7), (["999,99"], 999.99, 220.0),
    (["2,75"], 2.75, 0.61),                  # 0,605 -> 0,61
    (["-10", "50"], 40.0, 8.8),              # sconto in riga
])
def test_totali_iva_arrotondamento_commerciale(db, did, prezzi, imponibile, iva):
    l = D.apri_lavoro(db, did, {"descrizione": "A", "cliente": "Pino"})
    for p in prezzi:
        D.aggiungi_riga(db, did, {"lavoro_id": 1, "tipo": "altro", "descrizione": "voce", "prezzo": p})
    t = D.totali(db, did, l["id"])
    assert (t["imponibile"], t["iva"], t["totale"]) == (imponibile, iva, round(imponibile + iva, 2))


@pytest.mark.parametrize("aliquota,iva", [(22, 22.0), ("10", 10.0), ("4,0", 4.0), (0, 0.0)])
def test_totali_aliquota_dalle_impostazioni(db, did, aliquota, iva):
    D.salva_impostazioni(db, did, {"aliquota_iva": aliquota})
    l = D.apri_lavoro(db, did, {"descrizione": "A", "cliente": "Pino"})
    D.aggiungi_riga(db, did, {"lavoro_id": 1, "tipo": "altro", "descrizione": "voce", "prezzo": 100})
    assert D.totali(db, did, l["id"])["iva"] == iva


def test_totali_margine_officina(db, did):
    l = D.apri_lavoro(db, did, {"descrizione": "A", "cliente": "Pino"})
    D.aggiungi_riga(db, did, {"lavoro_id": 1, "descrizione": "Filtro", "costo": 8, "quantita": 2})          # 10,40 cad.
    D.aggiungi_riga(db, did, {"lavoro_id": 1, "tipo": "manodopera", "quantita": 1})
    t = D.totali(db, did, l["id"])
    assert t["costo_ricambi"] == 16 and t["imponibile"] == 20.8 + 45 and t["margine_officina"] == round(65.8 - 16, 2)


def test_totali_non_vedono_righe_di_altri_saloni(db, did):
    altro = nuovo_salone(db, "Altro")
    l = D.apri_lavoro(db, did, {"descrizione": "A", "cliente": "Pino"})
    db.execute("INSERT INTO studio_righe (lavoro_id, dealer_id, tipo, descrizione, quantita, prezzo_unit) VALUES (%s, %s, 'altro', 'intrusa', 1, 500)",
               (l["id"], altro))
    assert D.totali(db, did, l["id"])["imponibile"] == 0


# ================================================================== stati
@pytest.mark.parametrize("detto,stato", [
    ("pronto", "pronto"), ("Pronto", "pronto"), (" PRONTO ", "pronto"), ("in lavorazione", "in_lavorazione"),
    ("in_lavorazione", "in_lavorazione"), ("attesa ricambi", "attesa_ricambi"), ("attesa-ricambi", "attesa_ricambi"),
    ("consegnato", "consegnato"), ("annullato", "annullato"), ("aperto", "aperto"),
])
def test_cambia_stato_detto_a_voce(db, did, detto, stato):
    D.apri_lavoro(db, did, {"descrizione": "A", "cliente": "Pino"})
    D.cambia_stato_lavoro(db, did, {"lavoro_id": 1, "stato": detto})
    assert D.trova_lavoro(db, did, {"lavoro_id": 1})["stato"] == stato


@pytest.mark.parametrize("stato", ["fatturato", "chiuso", "boh", "", None])
def test_cambia_stato_non_valido(db, did, stato):
    D.apri_lavoro(db, did, {"descrizione": "A", "cliente": "Pino"})
    with pytest.raises(D.Errore, match="stato non valido"):
        D.cambia_stato_lavoro(db, did, {"lavoro_id": 1, "stato": stato})


@pytest.mark.parametrize("pagato,atteso", [(True, True), (False, False), ("no", False), ("false", False), ("0", False),
                                           ("sì", True), ("true", True), (1, True), (None, False), ("", False)])
def test_pagato_da_testo(db, did, pagato, atteso):
    """bool("no") è vero: dal modulo della pagina "false" segnava PAGATO."""
    D.apri_lavoro(db, did, {"descrizione": "A", "cliente": "Pino"})
    D.cambia_stato_lavoro(db, did, {"lavoro_id": 1, "stato": "consegnato", "pagato": pagato})
    assert D.trova_lavoro(db, did, {"lavoro_id": 1})["pagato"] is atteso


def test_solo_pagato_senza_stato(db, did):
    D.apri_lavoro(db, did, {"descrizione": "A", "cliente": "Pino"})
    out = D.cambia_stato_lavoro(db, did, {"lavoro_id": 1, "pagato": "sì"})
    l = D.trova_lavoro(db, did, {"lavoro_id": 1})
    assert out["ok"] and l["pagato"] is True and l["stato"] == "aperto"


def test_pronto_chiude_le_ore_e_prepara_il_messaggio(db, did):
    D.apri_lavoro(db, did, {"descrizione": "Tagliando", "cliente": "Anna", "telefono": "347 111 2233", "targa": "DD444DD"})
    D.ore_inizia(db, did, {"lavoro_id": 1, "operatore": "Luca"})
    p = D.cambia_stato_lavoro(db, did, {"lavoro_id": 1, "stato": "pronto"})
    assert p["messaggio_cliente"]["whatsapp"].startswith("https://wa.me/393471112233")
    assert db.execute("SELECT count(*) AS n FROM studio_ore WHERE dealer_id=%s AND fine IS NULL", (did,)).fetchone()["n"] == 0
    assert D.trova_lavoro(db, did, {"lavoro_id": 1})["pronto_il"]


def test_pronto_senza_cliente_niente_messaggio(db, did):
    g = db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, anno, km, prezzo) VALUES (%s, 'Fiat', 'Punto', 2015, 90000, 5000) "
                   "RETURNING id", (did,)).fetchone()["id"]
    D.apri_lavoro(db, did, {"descrizione": "Preparazione", "auto_salone_id": g})
    assert "messaggio_cliente" not in D.cambia_stato_lavoro(db, did, {"lavoro_id": 1, "stato": "pronto"})


# ================================================================== fattura
def _scheda_da_fatturare(db, did, nome="Mario Rossi", prezzi=("100",), **cliente):
    cliente_fattura(db, did, nome, **cliente)
    l = D.apri_lavoro(db, did, {"descrizione": "Tagliando", "cliente": nome, "targa": None})
    for p in prezzi:
        D.aggiungi_riga(db, did, {"_id": l["id"], "tipo": "altro", "descrizione": "Voce", "prezzo": p})
    return l


def test_fattura_privato(db, did):
    l = _scheda_da_fatturare(db, did)
    f = D.fattura_lavoro(db, did, {"lavoro_id": l["numero"]})
    assert f["ok"] and f["numero"].startswith("1/") and f["totale"] == 122.0
    xml, nome = xml_di(db, did, l["numero"])
    v = F.leggi(xml)
    assert F.valida_struttura(xml) == [] and v["totale"] == "122.00" and v["cliente"]["codice_fiscale"] == CF_MARIO
    assert v["cliente"]["codice_destinatario"] == "0000000" and v["cliente"]["pec"] is None
    assert "<Nome>Mario</Nome>" in xml and "<Cognome>Rossi</Cognome>" in xml and nome.endswith(".xml")
    assert v["pagamento"] == "MP01"


@pytest.mark.parametrize("codice,pec,dest_atteso,pec_attesa", [
    ("ABC1234", None, "ABC1234", None), ("abc 1234", None, "ABC1234", None), ("ABC1234", "x@pec.it", "ABC1234", None),
    (None, "ditta@pec.it", "0000000", "ditta@pec.it"),
    ("0000000", "ditta@pec.it", "0000000", "ditta@pec.it"),       # prima la PEC si perdeva
    ("000 0000", " ditta@pec.it ", "0000000", "ditta@pec.it"),
    (None, None, "0000000", None), ("AB12", "ditta@pec.it", "0000000", "ditta@pec.it"),
])
def test_fattura_azienda_codice_destinatario_e_pec(db, did, codice, pec, dest_atteso, pec_attesa):
    l = _scheda_da_fatturare(db, did, "Carrozzeria Bianchi srl", codice_fiscale=None, piva=PIVA_CLIENTE,
                             codice_destinatario=codice, pec=pec)
    f = D.fattura_lavoro(db, did, {"lavoro_id": l["numero"]})
    assert f["ok"], f
    xml, _ = xml_di(db, did, l["numero"])
    v = F.leggi(xml)
    assert v["cliente"]["codice_destinatario"] == dest_atteso and v["cliente"]["pec"] == pec_attesa
    assert v["cliente"]["piva"] == PIVA_CLIENTE and "<Denominazione>Carrozzeria Bianchi srl</Denominazione>" in xml


@pytest.mark.parametrize("dati,motivo", [
    ({"codice_fiscale": "RSSMRA80A01F205"}, "codice fiscale"),          # 15 caratteri
    ({"codice_fiscale": CF_MARIO[:-1] + ("A" if CF_MARIO[-1] != "A" else "B")}, "codice fiscale"),   # controllo sbagliato
    ({"codice_fiscale": "nonlosó"}, "codice fiscale"),
    ({"codice_fiscale": None, "piva": "12345678901"}, "partita IVA"),
    ({"codice_fiscale": None, "piva": "1234"}, "partita IVA"),
    ({"cap": "2009"}, "CAP"), ({"cap": "MI"}, "CAP"), ({"cap": "200999"}, "CAP"),
])
def test_fattura_dati_sbagliati_non_consumano_il_numero(db, did, dati, motivo):
    l = _scheda_da_fatturare(db, did, **dati)
    f = D.fattura_lavoro(db, did, {"lavoro_id": l["numero"]})
    assert f["ok"] is False and motivo in f["motivo"]
    assert numeri_fattura(db, did) == 0
    assert D.trova_lavoro(db, did, {"_id": l["id"]})["stato"] != "fatturato"


@pytest.mark.parametrize("dati", [{"codice_fiscale": CF_MARIO.lower()}, {"cap": "20 099"}, {"provincia": "mi"},
                                  {"codice_fiscale": None, "piva": "IT" + PIVA_CLIENTE}, {"codice_fiscale": CF_ANNA}])
def test_fattura_dati_scritti_male_ma_buoni(db, did, dati):
    l = _scheda_da_fatturare(db, did, **dati)
    f = D.fattura_lavoro(db, did, {"lavoro_id": l["numero"]})
    assert f["ok"], f
    assert F.valida_struttura(xml_di(db, did, l["numero"])[0]) == []


def test_fattura_xml_non_valido_restituisce_il_numero(db, did, monkeypatch):
    l = _scheda_da_fatturare(db, did)
    monkeypatch.setattr(F, "valida_struttura", lambda xml: ["finto errore"])
    f = D.fattura_lavoro(db, did, {"lavoro_id": l["numero"]})
    assert f["ok"] is False and "finto errore" in f["motivo"]
    assert numeri_fattura(db, did) == 0                                 # niente buchi nella numerazione
    monkeypatch.undo()
    assert D.fattura_lavoro(db, did, {"lavoro_id": l["numero"]})["numero"].startswith("1/")


@pytest.mark.parametrize("prezzi", [["1,01"] * 30, ["0,99"] * 17 + ["12,34"], ["33,33"] * 3, ["10,25", "0,25", "1,25", "2,75"],
                                    ["1.250,00", "19,90", "0,01"], ["7,77"] * 11])
def test_fattura_xml_uguale_ai_totali_della_scheda(db, did, prezzi):
    """Con tante righe lo scorporo riga per riga spostava l'IVA di più centesimi: XML scartato o diverso dalla scheda."""
    l = _scheda_da_fatturare(db, did, prezzi=prezzi)
    t = D.totali(db, did, l["id"])
    f = D.fattura_lavoro(db, did, {"lavoro_id": l["numero"]})
    assert f["ok"], f
    xml, _ = xml_di(db, did, l["numero"])
    assert F.valida_struttura(xml) == []
    assert float(F.leggi(xml)["totale"]) == t["totale"] == f["totale"]
    assert f"<ImponibileImporto>{t['imponibile']:.2f}</ImponibileImporto>" in xml
    assert f"<Imposta>{t['iva']:.2f}</Imposta>" in xml


@pytest.mark.parametrize("detto,mp", [("contanti", "MP01"), ("Bonifico", "MP05"), (" carta ", "MP08"), ("assegno", "MP02"),
                                      ("assegno circolare", "MP03"), (None, "MP01"), ("bitcoin", "MP01")])
def test_fattura_pagamento(db, did, detto, mp):
    l = _scheda_da_fatturare(db, did)
    assert D.fattura_lavoro(db, did, {"lavoro_id": l["numero"], "pagamento": detto})["ok"]
    assert F.leggi(xml_di(db, did, l["numero"])[0])["pagamento"] == mp


def test_fattura_ferma_le_ore_che_corrono(db, did):
    l = _scheda_da_fatturare(db, did, prezzi=())
    ore_fa(db, l["id"], 60, "Luca", chiusa=False)
    f = D.fattura_lavoro(db, did, {"lavoro_id": l["numero"]})
    assert f["ok"] and f["totale"] == _cent(45 * 1.22)
    assert db.execute("SELECT count(*) AS n FROM studio_ore WHERE dealer_id=%s AND fine IS NULL", (did,)).fetchone()["n"] == 0
    assert D.totali(db, did, l["id"])["totale"] == f["totale"]


@pytest.mark.parametrize("caso", ["vuota", "zero", "annullata", "aliquota0", "senza_cliente", "senza_salone"])
def test_fattura_rifiutata(db, caso):
    did = nuovo_salone(db, fiscale=caso != "senza_salone")
    l = _scheda_da_fatturare(db, did, prezzi=() if caso == "vuota" else (("0",) if caso == "zero" else ("100",)))
    if caso == "annullata":
        D.cambia_stato_lavoro(db, did, {"_id": l["id"], "stato": "annullato"})
    if caso == "aliquota0":
        D.salva_impostazioni(db, did, {"aliquota_iva": 0})
    if caso == "senza_cliente":
        db.execute("UPDATE studio_lavori SET cliente_id=NULL WHERE id=%s", (l["id"],))
    f = D.fattura_lavoro(db, did, {"_id": l["id"]})
    assert f["ok"] is False and f["motivo"]
    assert numeri_fattura(db, did) == 0


def test_fattura_mai_due_volte_neanche_dopo_consegna(db, did):
    """Fatturata e poi consegnata: lo stato non è più 'fatturato' ma la fattura c'è. Prima si poteva rifatturare."""
    l = _scheda_da_fatturare(db, did)
    assert D.fattura_lavoro(db, did, {"lavoro_id": 1})["ok"]
    D.cambia_stato_lavoro(db, did, {"lavoro_id": 1, "stato": "consegnato", "pagato": True})
    f = D.fattura_lavoro(db, did, {"lavoro_id": 1})
    assert f["ok"] is False and "già fatturata" in f["motivo"] and numeri_fattura(db, did) == 1
    for st in ("aperto", "in_lavorazione", "annullato", "pronto"):
        with pytest.raises(D.Errore, match="già fatturata"):
            D.cambia_stato_lavoro(db, did, {"lavoro_id": 1, "stato": st})
    assert D.trova_lavoro(db, did, {"_id": l["id"]})["pagato"] is True


def test_fattura_doppia_conferma_concorrente(db, did, monkeypatch):
    """Due conferme quasi insieme: la seconda trova la scheda già presa e il suo numero torna libero."""
    l = _scheda_da_fatturare(db, did)
    vero = D.trova_lavoro

    def trova_vecchia(conn, d, a):
        r = vero(conn, d, a)
        r["fattura_numero"] = None              # come se l'avesse letta prima della prima conferma
        r["stato"] = "pronto"
        return r
    assert D.fattura_lavoro(db, did, {"lavoro_id": 1})["ok"]
    monkeypatch.setattr(D, "trova_lavoro", trova_vecchia)
    f = D.fattura_lavoro(db, did, {"lavoro_id": 1})
    assert f["ok"] is False and "già fatturata" in f["motivo"]
    assert numeri_fattura(db, did) == 1
    assert vero(db, did, {"_id": l["id"]})["fattura_numero"] == 1


def test_fattura_numerazione_condivisa_col_gestionale(db, did):
    from dealfinder.web import gestionale_pratica as P
    anno = D.ora().year
    P.imposta_partenza(db, did, "fattura", anno, 41)
    l = _scheda_da_fatturare(db, did)
    assert D.fattura_lavoro(db, did, {"_id": l["id"]})["numero"] == f"41/{anno}"
    assert P.prossimo_numero(db, did, "fattura", anno) == 42


def test_fattura_con_sdi_finto(db, did, monkeypatch):
    monkeypatch.setenv("FATTURA_API_KEY", "finto")
    l = _scheda_da_fatturare(db, did)
    f = D.fattura_lavoro(db, did, {"lavoro_id": l["numero"]})
    assert f["ok"] and f["inviata_sdi"] and f["sdi"]
    r = D.trova_lavoro(db, did, {"_id": l["id"]})
    assert r["sdi_provider"] == "finto" and r["sdi_id"] and r["stato"] == "fatturato"


def test_fattura_sdi_che_non_risponde_resta_fatturata(db, did, monkeypatch):
    monkeypatch.setenv("FATTURA_API_KEY", "finto")
    monkeypatch.setattr(F, "invia", lambda xml: (_ for _ in ()).throw(RuntimeError("timeout")))
    l = _scheda_da_fatturare(db, did)
    f = D.fattura_lavoro(db, did, {"lavoro_id": l["numero"]})
    assert f["ok"] and f["sdi"] == "errore_invio" and not f["inviata_sdi"]
    assert D.trova_lavoro(db, did, {"_id": l["id"]})["fattura_numero"] == 1


def test_fattura_xml_isolata_tra_saloni(db, did):
    altro = nuovo_salone(db, "Altro", fiscale=True)
    l = _scheda_da_fatturare(db, did)
    D.fattura_lavoro(db, did, {"_id": l["id"]})
    assert D.fattura_xml(db, did, l["id"]) is not None
    assert D.fattura_xml(db, altro, l["id"]) is None
    with pytest.raises(D.Errore):
        D.fattura_lavoro(db, altro, {"_id": l["id"]})


@pytest.mark.parametrize("nome,tag", [("Rossi", "<Nome>Rossi</Nome><Cognome>Rossi</Cognome>"),
                                      ("Maria Grazia De Santis", "<Nome>Maria</Nome><Cognome>Grazia De Santis</Cognome>"),
                                      ("José Núñez", "<Nome>José</Nome><Cognome>Núñez</Cognome>")])
def test_fattura_nomi_del_privato(db, did, nome, tag):
    l = _scheda_da_fatturare(db, did, nome)
    assert D.fattura_lavoro(db, did, {"_id": l["id"]})["ok"]
    assert tag in xml_di(db, did, l["numero"])[0]


def test_fattura_descrizione_con_quantita_e_caratteri_strani(db, did):
    cliente_fattura(db, did)
    l = D.apri_lavoro(db, did, {"descrizione": "X", "cliente": "Mario Rossi"})
    D.aggiungi_riga(db, did, {"_id": l["id"], "descrizione": "Olio 5W–30 “long life” €", "prezzo": "9,90", "quantita": "4,5"})
    f = D.fattura_lavoro(db, did, {"_id": l["id"]})
    assert f["ok"], f
    xml = xml_di(db, did, l["numero"])[0]
    assert "x4.5" in xml and F.valida_struttura(xml) == [] and "–" not in xml


# ================================================================== simulazioni: giornate vere
def test_sim_01_tagliando_completo_privato(db, did):
    """08:30 arriva Mario con la Panda: accettazione, filtro dal magazzino, olio, ore di Luca, pronto, fattura, consegna."""
    D.salva_impostazioni(db, did, {"tariffa_oraria": "48"})
    D.carica_ricambio(db, did, {"codice": "OC90", "descrizione": "Filtro olio", "quantita": 5, "costo": "6,50"})
    D.carica_ricambio(db, did, {"codice": "OL5W30", "descrizione": "Olio 5W30 litro", "quantita": 20, "costo": "5", "prezzo": "12"})
    l = D.apri_lavoro(db, did, {"descrizione": "Tagliando", "cliente": "Mario Rossi", "telefono": "333 1234567",
                                "targa": "ab 123 cd", "marca": "Fiat", "modello": "Panda", "km": "85.000"})
    D.aggiungi_riga(db, did, {"lavoro_id": l["numero"], "codice": "oc90"})
    D.aggiungi_riga(db, did, {"lavoro_id": l["numero"], "codice": "OL5W30", "quantita": "3,5"})
    D.ore_inizia(db, did, {"targa": "AB123CD", "operatore": "Luca"})
    db.execute("UPDATE studio_ore SET inizio = now() - interval '75 minutes' WHERE lavoro_id=%s", (l["id"],))
    D.cambia_stato_lavoro(db, did, {"targa": "AB123CD", "stato": "pronto"})
    t = D.totali(db, did, l["id"])
    assert abs(t["ore"] - 1.25) < 0.02
    cliente_fattura(db, did)
    f = D.fattura_lavoro(db, did, {"targa": "AB123CD", "pagamento": "carta"})
    assert f["ok"] and f["totale"] == t["totale"]
    D.cambia_stato_lavoro(db, did, {"targa": "AB123CD", "stato": "consegnato", "pagato": "sì"})
    mag = {r["codice"]: r["quantita"] for r in D.magazzino(db, did, {})["ricambi"]}
    assert mag == {"OC90": 4, "OL5W30": 16.5}
    assert D.lavori(db, did, {})["lavori"] == []


def test_sim_02_freni_con_ordine_al_fornitore(db, did):
    """Pastiglie che mancano: scheda in attesa, ordine, arrivo, si riparte, si finisce."""
    D.salva_impostazioni(db, did, {"fornitori": [{"nome": "Ricambi Nord", "email": "ordini@rn.example"}]})
    l = D.apri_lavoro(db, did, {"descrizione": "Pastiglie anteriori", "cliente": "Luigi Verdi", "targa": "EE222FF"})
    D.aggiungi_riga(db, did, {"lavoro_id": 1, "descrizione": "Pastiglie anteriori", "codice": "PA1", "costo": "32,00"})
    assert D.trova_lavoro(db, did, {"lavoro_id": 1})["stato"] == "attesa_ricambi"
    o = D.prepara_ordine(db, did, {"lavoro_id": 1, "fornitore": "Ricambi Nord"})
    D.invia_ordine(db, did, {"ordine_id": o["ordine_id"]})
    assert D.ordine_arrivato(db, did, {"ordine_id": o["ordine_id"]})["schede_sbloccate"] == [1]
    D.aggiungi_riga(db, did, {"lavoro_id": 1, "tipo": "manodopera", "quantita": "1,5"})
    t = D.totali(db, did, l["id"])
    assert t["imponibile"] == _cent(41.6 + 67.5)
    D.cambia_stato_lavoro(db, did, {"lavoro_id": 1, "stato": "pronto"})
    assert D.trova_lavoro(db, did, {"lavoro_id": 1})["stato"] == "pronto"


def test_sim_03_due_meccanici_tre_schede(db, did):
    """Luca e Ciro saltano da una scheda all'altra; a fine giornata ognuno ha un solo cronometro e le ore tornano."""
    for i, c in enumerate(("Anna", "Bruno", "Carla")):
        D.apri_lavoro(db, did, {"descrizione": f"Lavoro {i}", "cliente": c})
    D.ore_inizia(db, did, {"lavoro_id": 1, "operatore": "Luca"})
    D.ore_inizia(db, did, {"lavoro_id": 2, "operatore": "Ciro"})
    D.ore_inizia(db, did, {"lavoro_id": 3, "operatore": "luca"})
    D.ore_inizia(db, did, {"lavoro_id": 1, "operatore": "CIRO"})
    aperte = db.execute("SELECT l.numero, o.operatore FROM studio_ore o JOIN studio_lavori l ON l.id=o.lavoro_id "
                        "WHERE o.dealer_id=%s AND o.fine IS NULL ORDER BY l.numero", (did,)).fetchall()
    assert [(r["numero"], r["operatore"].lower()) for r in aperte] == [(1, "ciro"), (3, "luca")]
    assert D.ore_ferma(db, did, {})["fermati"] == 2
    assert db.execute("SELECT count(*) AS n FROM studio_ore WHERE dealer_id=%s", (did,)).fetchone()["n"] == 4


def test_sim_04_ripensamento_del_cliente(db, did):
    """Il cliente non vuole più le spazzole: riga tolta, pezzo di nuovo a scaffale, poi annulla tutto."""
    D.carica_ricambio(db, did, {"codice": "SP1", "descrizione": "Spazzole", "quantita": 2, "costo": 10})
    l = D.apri_lavoro(db, did, {"descrizione": "Spazzole e controllo", "cliente": "Pino"})
    r = D.aggiungi_riga(db, did, {"lavoro_id": 1, "codice": "SP1", "quantita": 2})
    assert D.magazzino(db, did, {})["ricambi"][0]["quantita"] == 0
    D.togli_riga(db, did, {"riga_id": r["riga_id"]})
    assert D.magazzino(db, did, {})["ricambi"][0]["quantita"] == 2
    D.cambia_stato_lavoro(db, did, {"lavoro_id": 1, "stato": "annullato"})
    assert D.fattura_lavoro(db, did, {"_id": l["id"]})["ok"] is False
    with pytest.raises(D.Errore):
        D.aggiungi_riga(db, did, {"lavoro_id": 1, "codice": "SP1"})


def test_sim_05_preparazione_auto_del_salone(db, did):
    """Auto dello stock in officina: niente cliente, niente fattura, costo dei ricambi per il margine."""
    g = db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, anno, km, prezzo, targa) "
                   "VALUES (%s, 'Audi', 'A3', 2018, 90000, 14000, 'FF555GG') RETURNING id", (did,)).fetchone()["id"]
    l = D.apri_lavoro(db, did, {"descrizione": "Preparazione vendita", "auto_salone_id": g})
    D.aggiungi_riga(db, did, {"lavoro_id": l["numero"], "descrizione": "Dischi", "costo": 120, "prezzo": 120})
    assert D.trova_lavoro(db, did, {"targa": "ff555gg"})["gestionale_auto_id"] == g
    f = D.fattura_lavoro(db, did, {"_id": l["id"]})
    assert f["ok"] is False and "cliente" in f["motivo"]


def test_sim_06_ditta_con_pec_e_fattura_dopo_la_consegna(db, did):
    """Furgone di una ditta: consegnato prima, fatturato dopo (con PEC); la fattura non si ripete."""
    l = _scheda_da_fatturare(db, did, "Trasporti Neri srl", prezzi=("350", "45,50"), codice_fiscale=None, piva=PIVA_CLIENTE,
                             codice_destinatario="0000000", pec="neri@pec.example")
    D.cambia_stato_lavoro(db, did, {"_id": l["id"], "stato": "consegnato", "pagato": "false"})
    assert D.trova_lavoro(db, did, {"_id": l["id"]})["pagato"] is False
    f = D.fattura_lavoro(db, did, {"cliente": "neri", "_id": l["id"], "pagamento": "bonifico"})
    assert f["ok"] and f["totale"] == _cent(395.5 * 1.22)
    v = F.leggi(xml_di(db, did, l["numero"])[0])
    assert v["cliente"]["pec"] == "neri@pec.example" and v["pagamento"] == "MP05"
    assert D.fattura_lavoro(db, did, {"_id": l["id"]})["ok"] is False


def test_sim_07_due_saloni_stessa_mattina(db):
    """Due officine lavorano in parallelo con le stesse targhe e gli stessi numeri: nessuna vede l'altra."""
    a, b = nuovo_salone(db, "A", fiscale=True), nuovo_salone(db, "B", fiscale=True)
    for did in (a, b):
        D.carica_ricambio(db, did, {"codice": "OC90", "descrizione": "Filtro olio", "quantita": 1, "costo": 8})
        D.apri_lavoro(db, did, {"descrizione": "Tagliando", "cliente": "Mario Rossi", "targa": "AB123CD"})
    D.aggiungi_riga(db, a, {"lavoro_id": 1, "codice": "OC90"})
    D.ore_inizia(db, a, {"lavoro_id": 1, "operatore": "Luca"})
    assert D.magazzino(db, b, {})["ricambi"][0]["quantita"] == 1
    assert D.ore_ferma(db, b, {"operatore": "Luca"})["ok"] is False
    cliente_fattura(db, a)
    assert D.fattura_lavoro(db, a, {"lavoro_id": 1})["ok"]
    assert numeri_fattura(db, b) == 0 and D.trova_lavoro(db, b, {"lavoro_id": 1})["stato"] == "aperto"


def test_sim_08_dettato_sporco_tutto_a_voce(db, did):
    """Come arriva dalla voce: numeri come testo, maiuscole a caso, 'scheda 1'."""
    D.apri_lavoro(db, did, {"descrizione": "  cambio gomme  ", "cliente": "anna bianchi", "telefono": "347-111-2233",
                            "targa": "cc 111 dd", "km": "120 mila"})
    D.aggiungi_riga(db, did, {"lavoro_id": "scheda 1", "tipo": "altro", "descrizione": "Gomme 205/55", "prezzo": "€ 80,00",
                              "quantita": "4"})
    D.aggiungi_riga(db, did, {"lavoro_id": "1", "tipo": "manodopera", "quantita": "0,75"})
    D.ore_inizia(db, did, {"lavoro_id": "n. 1", "operatore": "ciro"})
    D.cambia_stato_lavoro(db, did, {"lavoro_id": "la scheda 1", "stato": "Pronto"})
    l = D.lavoro(db, did, {"lavoro_id": "1"})
    assert l["lavoro"]["stato"] == "pronto" and l["lavoro"]["km_ingresso"] == 120000
    assert l["imponibile"] == _cent(320 + 0.75 * 45)


def test_sim_09_fine_anno_numerazione(db, did, monkeypatch):
    """Ultima fattura dell'anno e prima del nuovo: la numerazione riparte da 1 col nuovo anno."""
    from datetime import datetime
    l1 = _scheda_da_fatturare(db, did)
    monkeypatch.setattr(D, "ora", lambda: datetime(2026, 12, 31, 23, 50, tzinfo=D.ROMA))
    assert D.fattura_lavoro(db, did, {"_id": l1["id"]})["numero"] == "1/2026"
    l2 = D.apri_lavoro(db, did, {"descrizione": "Gomme", "cliente": "Mario Rossi"})
    D.aggiungi_riga(db, did, {"_id": l2["id"], "tipo": "altro", "descrizione": "Gomme", "prezzo": 50})
    monkeypatch.setattr(D, "ora", lambda: datetime(2027, 1, 1, 0, 10, tzinfo=D.ROMA))
    assert D.fattura_lavoro(db, did, {"_id": l2["id"]})["numero"] == "1/2027"
    assert "<Data>2027-01-01</Data>" in D.fattura_xml(db, did, l2["id"])[0]


def test_sim_10_giornata_piena_dieci_schede(db, did):
    """Dieci clienti in un giorno, mix di privati e righe: ogni fattura valida, numerazione 1..N senza buchi."""
    rnd = random.Random(12)
    for i in range(10):
        nome = f"Cliente{i} Prova"
        cliente_fattura(db, did, nome, codice_fiscale=CF_MARIO if i % 2 else CF_ANNA)
        l = D.apri_lavoro(db, did, {"descrizione": f"Lavoro {i}", "cliente": nome, "targa": f"AA{i:03d}BB"})
        for _ in range(rnd.randint(1, 6)):
            D.aggiungi_riga(db, did, {"_id": l["id"], "tipo": "altro", "descrizione": "voce",
                                      "prezzo": f"{rnd.uniform(1, 200):.2f}".replace(".", ",")})
    numeri = []
    for i in range(10):
        f = D.fattura_lavoro(db, did, {"targa": f"AA{i:03d}BB"})
        assert f["ok"], f
        numeri.append(int(f["numero"].split("/")[0]))
        xml = xml_di(db, did, i + 1)[0]
        assert F.valida_struttura(xml) == [] and float(F.leggi(xml)["totale"]) == f["totale"]
    assert numeri == list(range(1, 11))


def test_sim_11_meccanico_dimentica_il_cronometro(db, did):
    """Luca lascia il cronometro acceso sulla scheda 1 e passa alla 2: si chiude da solo; la fattura usa le ore vere."""
    l1 = _scheda_da_fatturare(db, did, prezzi=())
    D.apri_lavoro(db, did, {"descrizione": "Altro", "cliente": "Gino"})
    D.ore_inizia(db, did, {"_id": l1["id"], "operatore": "Luca"})
    db.execute("UPDATE studio_ore SET inizio = now() - interval '2 hours' WHERE lavoro_id=%s", (l1["id"],))
    D.ore_inizia(db, did, {"lavoro_id": 2, "operatore": "Luca"})
    ore1 = D.ore_lavorate(db, l1["id"])
    f = D.fattura_lavoro(db, did, {"_id": l1["id"]})
    assert abs(ore1 - 2) < 0.02 and f["totale"] == _cent(_cent(ore1 * 45) * 1.22)
    assert db.execute("SELECT count(*) AS n FROM studio_ore WHERE dealer_id=%s AND fine IS NULL", (did,)).fetchone()["n"] == 1


def test_sim_12_via_api_rest(db, did):
    """Dalle pagine (id interno nel percorso): scheda, righe, stato con pagato='false', fattura."""
    from starlette.applications import Starlette
    from starlette.testclient import TestClient
    from dealfinder.web import app as A
    from dealfinder.web import studio_api as SA
    prima = (A.connect, A.richiede)
    A.connect, A.richiede = (lambda: db), (lambda request, permesso: {"id": did, "role": "commerciante"})
    try:
        c = TestClient(Starlette(routes=list(SA.ROTTE), exception_handlers={A.HTTPError: A.http_error}))
        cliente_fattura(db, did)
        r = c.post("/api/studio/lavori", json={"descrizione": "Frizione", "cliente": "Mario Rossi", "targa": "GG333HH", "km": "85.000"})
        assert r.status_code == 200, r.text
        lid = r.json()["id"]
        rr = c.post(f"/api/studio/lavori/{lid}/righe", json={"descrizione": "Kit frizione", "prezzo": "250,00", "lavoro_id": 999})
        assert rr.status_code == 200, rr.text
        assert c.post(f"/api/studio/lavori/{lid}/righe", json={"descrizione": "x", "quantita": "-1"}).status_code == 400
        assert c.post(f"/api/studio/lavori/{lid}/stato", json={"stato": "pronto", "pagato": "false"}).status_code == 200
        assert c.get(f"/api/studio/lavori/{lid}").json()["lavoro"]["pagato"] is False
        f = c.post(f"/api/studio/lavori/{lid}/fattura", json={"pagamento": "bonifico"}).json()
        assert f["ok"] and f["totale"] == 305.0
        x = c.get(f"/api/studio/lavori/{lid}/fattura.xml")
        assert x.status_code == 200 and F.valida_struttura(x.text) == []
        assert c.delete(f"/api/studio/righe/{rr.json()['riga_id']}").status_code == 400     # fatturata: non si tocca
    finally:
        A.connect, A.richiede = prima


def test_salva_cliente_null_non_diventa_la_parola_none(db, did):
    """Dal JSON arriva null: str(None) salvava "None" come codice fiscale (e la fattura dell'azienda veniva scartata)."""
    c = D.salva_cliente(db, did, {"nome": "Ditta", "codice_fiscale": None, "pec": None, "piva": PIVA_CLIENTE})["cliente"]
    assert c["codice_fiscale"] is None and c["pec"] is None and c["piva"] == PIVA_CLIENTE


def test_ricambio_detto_solo_col_codice_si_ordina(db, did):
    D.apri_lavoro(db, did, {"descrizione": "X", "cliente": "Pino"})
    r = D.aggiungi_riga(db, did, {"lavoro_id": 1, "codice": "7701208265"})
    assert r["da_ordinare"] and "7701208265" in r["descrizione"]
