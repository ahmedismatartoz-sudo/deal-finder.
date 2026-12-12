"""Skovo Studio, q3: magazzino e ordini (studio_dati.py) sotto stress.

magazzino, carica_ricambio (codice vs descrizione, ricarico, quantità decimali e negative, inventario), prepara_ordine,
_testo_ordine, invia_ordine, ordine_arrivato, ordini e il loro incastro con aggiungi_riga (scarico) e togli_riga (reso).
Si cercano: doppi conteggi, ordini arrivati due volte, quantità sotto zero, ordini di un salone usati da un altro,
ordini vuoti. Più una dozzina di "mesi tipo" di un'officina, dall'inventario all'ordine arrivato.

Con Postgres vero (tests/pg_vero): se non c'è, i test con il database saltano. Niente rete.
"""
from __future__ import annotations

from decimal import Decimal

import pytest

from dealfinder.web import studio_dati as D

_PG: dict = {}
TABELLE = ("studio_ore, studio_righe, studio_ordini, studio_agenda, studio_lavori, studio_veicoli, studio_clienti, "
           "studio_ricambi, studio_avvisi, studio_azioni, studio_conversazioni, studio_cacce, studio_impostazioni")


def _crea_db():
    if "db" not in _PG:
        db = None
        try:
            from tests import pg_vero
            db = pg_vero.nuovo_db("studio_q3")
            if db is not None:
                db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
                db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro Salone', 'a@example.it'), "
                           "('Terzo', 't@example.it')")
                db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
                pg_vero.migra(db, "066_gestionale.sql", "067_gestionale_canali.sql", "068_gestionale_inserimento.sql",
                              "070_gestionale_comprata.sql", "071_gestionale_annunci_rata.sql", "072_gestionale_pratica.sql",
                              "073_foto_risparmio.sql", "074_studio.sql")
        except Exception:
            db = None
        _PG["db"] = db
    return _PG["db"]


@pytest.fixture
def db():
    d = _crea_db()
    if d is None:
        pytest.skip("Postgres vero non disponibile")
    d.execute(f"TRUNCATE {TABELLE} RESTART IDENTITY CASCADE")
    return d


# ------------------------------------------------------------------ aiuti
def _q(db, did, codice=None, descrizione=None) -> float | None:
    if codice:
        r = db.execute("SELECT quantita FROM studio_ricambi WHERE dealer_id=%s AND upper(codice)=upper(%s)", (did, codice)).fetchone()
    else:
        r = db.execute("SELECT quantita FROM studio_ricambi WHERE dealer_id=%s AND lower(descrizione)=lower(%s)",
                       (did, descrizione)).fetchone()
    return float(r["quantita"]) if r else None


def _n(db, sql, *par) -> int:
    return int(db.execute(sql, par or None).fetchone()["n"])


def _stato_lavoro(db, did, numero) -> str:
    return D.trova_lavoro(db, did, {"lavoro_id": numero})["stato"]


def _righe(db, did, numero) -> list[dict]:
    lid = D.trova_lavoro(db, did, {"lavoro_id": numero})["id"]
    return db.execute("SELECT * FROM studio_righe WHERE lavoro_id=%s ORDER BY id", (lid,)).fetchall()


def _scheda(db, did, desc="Tagliando", cliente="Mario Rossi", targa=None) -> int:
    return D.apri_lavoro(db, did, {"descrizione": desc, "cliente": cliente, "targa": targa})["numero"]


def _fornitori(db, did, *elenco):
    D.salva_impostazioni(db, did, {"fornitori": list(elenco)})


def _invarianti(db):
    """Quello che non deve succedere mai, in nessun salone."""
    assert _n(db, "SELECT count(*) AS n FROM studio_ricambi WHERE quantita < 0") == 0, "quantità sotto zero"
    # una riga di scheda in al più un ordine non annullato
    viste: dict = {}
    for o in db.execute("SELECT id, dealer_id, righe, stato FROM studio_ordini WHERE stato <> 'annullato'").fetchall():
        for r in o["righe"] or []:
            if r.get("riga_id"):
                rid = int(r["riga_id"])
                assert rid not in viste, f"riga {rid} negli ordini {viste[rid]} e {o['id']}"
                viste[rid] = o["id"]
                dr = db.execute("SELECT dealer_id FROM studio_righe WHERE id=%s", (rid,)).fetchone()
                assert dr is None or dr["dealer_id"] == o["dealer_id"], "riga di un altro salone in un ordine"
    # nessun ordine non annullato senza righe
    assert _n(db, "SELECT count(*) AS n FROM studio_ordini WHERE stato <> 'annullato' AND jsonb_array_length(righe) = 0") == 0
    # scheda in attesa ricambi solo se manca davvero qualcosa
    assert _n(db, "SELECT count(*) AS n FROM studio_lavori l WHERE stato='attesa_ricambi' AND NOT EXISTS "
                  "(SELECT 1 FROM studio_righe r WHERE r.lavoro_id=l.id AND r.stato IN ('da_ordinare','ordinato'))") == 0


# ================================================================== senza database
@pytest.mark.parametrize("v, atteso", [
    ("2,5", 2.5), ("2.5", 2.5), (" 3 ", 3.0), ("1.234,50", 1234.5), ("€ 12", 12.0), ("12 €", 12.0), ("0,5", 0.5),
    ("-2", -2.0), ("-2,5", -2.5), ("1e3", 1000.0), (7, 7.0), (0, 0.0), (2.25, 2.25), (Decimal("1.10"), 1.1),
    ("abc", None), ("", None), (None, None), ("nan", None), ("NaN", None), ("inf", None), ("-inf", None),
    (True, None), (False, None), ("2,5,1", None), ("12.000,00 €", 12000.0),
])
def test_num(v, atteso):
    assert D.num(v) == atteso


@pytest.mark.parametrize("v, atteso", [
    (None, 1), ("", 1), ("   ", 1), ("2,5", 2.5), ("2.5", 2.5), (3, 3), ("-3", -3), (0, 0), ("0", 0), ("1.234,5", 1234.5),
    ("4,333", 4.33), (Decimal("0.25"), 0.25),
])
def test_qta_valide(v, atteso):
    assert D._qta(v) == atteso


@pytest.mark.parametrize("v", ["abc", "nan", "inf", "due", "2 pezzi x", True])
def test_qta_non_valide(v):
    with pytest.raises(D.Errore):
        D._qta(v)


def test_qta_default():
    assert D._qta(None, default=0) == 0 and D._qta("", default=5) == 5


@pytest.mark.parametrize("v, atteso", [
    (True, True), (False, False), (None, False), ("", False), ("0", False), ("false", False), ("False", False), ("no", False),
    ("off", False), ("null", False), ("1", True), ("true", True), ("sì", True), (1, True), (0, False), ("  ", False),
])
def test_si(v, atteso):
    assert D._si(v) is atteso


@pytest.mark.parametrize("a, atteso", [
    ({"ordine_id": 5}, 5), ({"ordine_id": "5"}, 5), ({"id": 7}, 7), ({"ordine_id": "#12"}, 12), ({"ordine_id": "", "id": 3}, 3),
    ({"ordine_id": " 9 "}, 9), ({"ordine_id": None, "id": "4"}, 4),
])
def test_id_ordine(a, atteso):
    assert D._id_ordine(a) == atteso


@pytest.mark.parametrize("a", [{}, {"ordine_id": "abc"}, {"ordine_id": None}, {"id": ""}, {"ordine_id": "1,5"}, {"id": []}])
def test_id_ordine_non_valido(a):
    with pytest.raises(D.Errore):
        D._id_ordine(a)


@pytest.mark.parametrize("righe, contiene", [
    ([{"quantita": 2, "descrizione": "Filtro olio", "codice": "OC90"}], "- 2 x Filtro olio (cod. OC90)"),
    ([{"quantita": 2.5, "descrizione": "Olio 5W30"}], "- 2,5 x Olio 5W30"),
    ([{"quantita": "4,5", "descrizione": "Olio"}], "- 4,5 x Olio"),
    ([{"quantita": 1.0, "descrizione": "Candela"}], "- 1 x Candela"),
    ([{"quantita": None, "descrizione": "Cinghia"}], "- 1 x Cinghia"),
    ([{"quantita": 3, "codice": "X9"}], "- 3 x X9 (cod. X9)"),
    ([{"quantita": 3}], "- 3 x ricambio"),
    ([{"quantita": 10, "descrizione": "Pastiglie", "codice": ""}], "- 10 x Pastiglie\n"),
])
def test_testo_ordine(righe, contiene):
    t = D._testo_ordine({"righe": righe}, "WRC Auto")
    assert contiene in t and t.startswith("Buongiorno, da WRC Auto") and "None" not in t


def test_testo_ordine_senza_righe():
    t = D._testo_ordine({"righe": None}, "WRC Auto")
    assert "vi chiediamo:" in t and "None" not in t


IMP = {"fornitori": [{"nome": "Ricambi Nord", "email": "o@rn.example"}, {"nome": " Bosch Sud ", "telefono": "0811234567"}]}


@pytest.mark.parametrize("imp, nome, atteso", [
    (IMP, "Ricambi Nord", "Ricambi Nord"), (IMP, "ricambi nord", "Ricambi Nord"), (IMP, "  RICAMBI NORD ", "Ricambi Nord"),
    (IMP, "bosch sud", " Bosch Sud "), (IMP, "Altro", None), (IMP, None, None), (IMP, "", None),
    ({"fornitori": [{"nome": "Unico", "email": "u@x.example"}]}, None, "Unico"),
    ({"fornitori": [{"nome": "Unico"}]}, "", "Unico"),
    ({"fornitori": []}, None, None), ({"fornitori": None}, "x", None), ({}, None, None),
    ({"fornitori": '[{"nome": "Testo"}]'}, "testo", "Testo"),
    ({"fornitori": [{"nome": ""}, {"email": "x@y"}, "spazzatura"]}, None, None),
])
def test_fornitore_dalle_impostazioni(imp, nome, atteso):
    assert D._fornitore(imp, nome).get("nome") == atteso


@pytest.mark.parametrize("v, atteso", [(None, None), ("", None), (" ", None), ("8", 8.0), ("8,5", 8.5), (0, 0.0), ("1.234,567", 1234.57)])
def test_importo(v, atteso):
    assert D._importo(v, "costo") == atteso


@pytest.mark.parametrize("v", ["-1", -0.01, "abc", "nan"])
def test_importo_non_valido(v):
    with pytest.raises(D.Errore):
        D._importo(v, "costo")


# ================================================================== carica_ricambio
@pytest.mark.parametrize("quantita, attesa", [
    (None, 1), ("", 1), (3, 3), ("2,5", 2.5), ("0,25", 0.25), ("0", 0), (0, 0), ("1.234,5", 1234.5), ("12", 12), (7.75, 7.75),
])
def test_carica_nuovo_quantita(db, quantita, attesa):
    r = D.carica_ricambio(db, 1, {"descrizione": "Filtro aria", "codice": "FA1", "quantita": quantita})
    assert r["ok"] and r["ricambio"]["quantita"] == attesa and _q(db, 1, "FA1") == attesa


@pytest.mark.parametrize("a, frase", [
    ({"descrizione": "Filtro", "quantita": "abc"}, "quantità"),
    ({"descrizione": "Filtro", "quantita": "nan"}, "quantità"),
    ({"descrizione": "Filtro", "costo": "-1"}, "costo"),
    ({"descrizione": "Filtro", "costo": "tanto"}, "costo"),
    ({"descrizione": "Filtro", "prezzo": "-5"}, "prezzo"),
    ({"descrizione": "Filtro", "scorta_min": "-2"}, "scorta"),
    ({"descrizione": "", "codice": ""}, "ricambio"),
    ({"descrizione": None, "codice": None}, "ricambio"),
    ({"descrizione": "   ", "codice": "  "}, "ricambio"),
    ({"descrizione": "Nuovo", "quantita": -2}, "non è in magazzino"),
    ({"descrizione": "Nuovo", "quantita": 3, "inventario": True, "codice": "N1"}, None),
    ({"descrizione": "Nuovo", "quantita": -1, "inventario": True}, "inventario"),
])
def test_carica_input_non_validi(db, a, frase):
    if frase is None:                       # controllo: l'inventario di un ricambio nuovo va bene
        assert D.carica_ricambio(db, 1, a)["ricambio"]["quantita"] == 3
        return
    with pytest.raises(D.Errore) as e:
        D.carica_ricambio(db, 1, a)
    assert frase in str(e.value)
    assert _n(db, "SELECT count(*) AS n FROM studio_ricambi") == 0


@pytest.mark.parametrize("ricarico, costo, prezzo_atteso", [
    (30, 8, 10.4), (30, "8,00", 10.4), (0, 8, 8.0), (100, 12.5, 25.0), (25, "3,33", 4.16), (30, 0, 0.0), (45.5, 10, 14.55),
])
def test_carica_ricarico(db, ricarico, costo, prezzo_atteso):
    D.salva_impostazioni(db, 1, {"ricarico_pct": ricarico})
    r = D.carica_ricambio(db, 1, {"descrizione": "Pezzo", "costo": costo})
    assert r["ricambio"]["prezzo"] == prezzo_atteso


def test_carica_prezzo_detto_vince_sul_ricarico(db):
    r = D.carica_ricambio(db, 1, {"descrizione": "Pezzo", "costo": 10, "prezzo": 19.9})
    assert (r["ricambio"]["costo"], r["ricambio"]["prezzo"]) == (10, 19.9)


def test_carica_senza_costo_niente_prezzo(db):
    r = D.carica_ricambio(db, 1, {"descrizione": "Pezzo"})
    assert r["ricambio"]["prezzo"] is None and r["ricambio"]["costo"] is None


@pytest.mark.parametrize("seconda, attesa_qta, n_ricambi", [
    ({"codice": "oc90", "quantita": 2}, 5, 1),                         # codice, maiuscole diverse
    ({"codice": " OC90 ", "quantita": 2}, 5, 1),                       # spazi
    ({"descrizione": "Filtro olio", "quantita": 2}, 5, 1),             # q3: solo descrizione -> stesso ricambio (prima: doppione)
    ({"descrizione": "FILTRO OLIO", "quantita": "2,5"}, 5.5, 1),
    ({"descrizione": "Filtro olio", "codice": "OC91", "quantita": 2}, 3, 2),   # codice diverso: ricambio diverso
    ({"descrizione": "Filtro olio Mann", "quantita": 2}, 3, 2),        # descrizione diversa: ricambio nuovo
    ({"codice": "OC90", "descrizione": "altro nome", "quantita": 1}, 4, 1),   # il codice vince sulla descrizione
])
def test_carica_codice_e_descrizione(db, seconda, attesa_qta, n_ricambi):
    D.carica_ricambio(db, 1, {"codice": "OC90", "descrizione": "Filtro olio", "quantita": 3})
    D.carica_ricambio(db, 1, seconda)
    assert _q(db, 1, "OC90") == attesa_qta
    assert _n(db, "SELECT count(*) AS n FROM studio_ricambi WHERE dealer_id=1") == n_ricambi


def test_carica_codice_nuovo_su_ricambio_senza_codice(db):
    """q3: il ricambio caricato a voce senza codice prende il codice al primo carico che lo dice (niente doppione)."""
    D.carica_ricambio(db, 1, {"descrizione": "Spazzole tergi", "quantita": 2})
    D.carica_ricambio(db, 1, {"descrizione": "spazzole tergi", "codice": "SP1", "quantita": 1})
    r = db.execute("SELECT * FROM studio_ricambi WHERE dealer_id=1").fetchall()
    assert len(r) == 1 and r[0]["codice"] == "SP1" and float(r[0]["quantita"]) == 3


def test_carica_descrizione_ambigua_chiede_il_codice(db):
    D.carica_ricambio(db, 1, {"descrizione": "Pastiglie", "codice": "P1", "quantita": 1})
    D.carica_ricambio(db, 1, {"descrizione": "Pastiglie", "codice": "P2", "quantita": 1})
    with pytest.raises(D.Errore) as e:
        D.carica_ricambio(db, 1, {"descrizione": "pastiglie", "quantita": 5})
    assert "codice" in str(e.value) and _q(db, 1, "P1") == 1 and _q(db, 1, "P2") == 1


@pytest.mark.parametrize("delta, attesa", [(-2, 3), ("-2,5", 2.5), (-5, 0), ("-0,5", 4.5), (0, 5), ("+2", 7)])
def test_carica_rettifica_negativa(db, delta, attesa):
    D.carica_ricambio(db, 1, {"codice": "C1", "descrizione": "Candela", "quantita": 5})
    D.carica_ricambio(db, 1, {"codice": "C1", "quantita": delta})
    assert _q(db, 1, "C1") == attesa


@pytest.mark.parametrize("delta", [-6, "-5,01", -100])
def test_carica_rettifica_mai_sotto_zero(db, delta):
    D.carica_ricambio(db, 1, {"codice": "C1", "descrizione": "Candela", "quantita": 5})
    with pytest.raises(D.Errore) as e:
        D.carica_ricambio(db, 1, {"codice": "C1", "quantita": delta})
    assert "solo 5" in str(e.value) and _q(db, 1, "C1") == 5


@pytest.mark.parametrize("contati, attesa", [(3, 3), (0, 0), ("7,5", 7.5), (5, 5), ("12", 12)])
def test_inventario_sostituisce_la_quantita(db, contati, attesa):
    D.carica_ricambio(db, 1, {"codice": "C1", "descrizione": "Candela", "quantita": 5})
    r = D.carica_ricambio(db, 1, {"codice": "C1", "quantita": contati, "inventario": True})
    assert r["ricambio"]["quantita"] == attesa


@pytest.mark.parametrize("flag", ["false", "0", "", None, False])
def test_inventario_falso_somma(db, flag):
    D.carica_ricambio(db, 1, {"codice": "C1", "descrizione": "Candela", "quantita": 5})
    D.carica_ricambio(db, 1, {"codice": "C1", "quantita": 2, "inventario": flag})
    assert _q(db, 1, "C1") == 7


def test_carica_campi_vuoti_non_cancellano(db):
    """q3: il modulo della pagina manda "" per i campi lasciati vuoti: prima cancellavano fornitore e ubicazione."""
    D.carica_ricambio(db, 1, {"codice": "C1", "descrizione": "Candela", "fornitore": "Ricambi Nord", "ubicazione": "A3",
                              "scorta_min": 4, "costo": 3, "marca": "NGK"})
    r = D.carica_ricambio(db, 1, {"codice": "C1", "descrizione": "", "quantita": "1", "fornitore": "", "ubicazione": "",
                                  "scorta_min": "", "costo": "", "prezzo": "", "marca": ""})["ricambio"]
    assert (r["fornitore"], r["ubicazione"], r["scorta_min"], r["costo"], r["marca"]) == ("Ricambi Nord", "A3", 4, 3, "NGK")


def test_carica_nuovo_campi_vuoti_sono_null(db):
    r = D.carica_ricambio(db, 1, {"descrizione": "Candela", "fornitore": "", "ubicazione": " ", "marca": ""})["ricambio"]
    assert r["fornitore"] is None and r["ubicazione"] is None and r["marca"] is None


def test_carica_aggiorna_costo_e_fornitore(db):
    D.carica_ricambio(db, 1, {"codice": "C1", "descrizione": "Candela", "costo": 3, "fornitore": "A"})
    r = D.carica_ricambio(db, 1, {"codice": "C1", "costo": "3,50", "fornitore": "B", "scorta_min": "2,5"})["ricambio"]
    assert (r["costo"], r["prezzo"], r["fornitore"], r["scorta_min"]) == (3.5, 4.55, "B", 2.5)


@pytest.mark.parametrize("altro", [2, 3])
def test_carica_isolamento_saloni(db, altro):
    D.carica_ricambio(db, 1, {"codice": "OC90", "descrizione": "Filtro olio", "quantita": 3})
    D.carica_ricambio(db, altro, {"codice": "OC90", "descrizione": "Filtro olio", "quantita": 1})
    D.carica_ricambio(db, altro, {"descrizione": "Filtro olio", "quantita": 1})
    assert _q(db, 1, "OC90") == 3 and _q(db, altro, "OC90") == 2
    with pytest.raises(D.Errore):
        D.carica_ricambio(db, altro, {"codice": "OC90", "quantita": -3})       # non scala dal magazzino dell'altro
    assert _q(db, 1, "OC90") == 3


# ================================================================== magazzino
def _riempi(db):
    D.carica_ricambio(db, 1, {"codice": "OC90", "descrizione": "Filtro olio", "marca": "Mann", "quantita": 1, "scorta_min": 2, "costo": 8})
    D.carica_ricambio(db, 1, {"codice": "P-AN", "descrizione": "Pastiglie anteriori", "marca": "Brembo", "quantita": 4, "scorta_min": 2, "costo": 30})
    D.carica_ricambio(db, 1, {"descrizione": "Olio 5W30 (litri)", "quantita": "4,5", "scorta_min": 10, "costo": "6,5"})
    D.carica_ricambio(db, 1, {"descrizione": "Lampadina H7", "quantita": 0})                 # senza scorta minima
    D.carica_ricambio(db, 1, {"descrizione": "Tappo coppa", "quantita": 2, "scorta_min": 2})  # al limite: sotto scorta
    D.carica_ricambio(db, 2, {"codice": "OC90", "descrizione": "Filtro olio", "quantita": 0, "scorta_min": 5, "costo": 99})


@pytest.mark.parametrize("testo, attesi", [
    ("filtro", ["Filtro olio"]), ("FILTRO", ["Filtro olio"]), ("oc9", ["Filtro olio"]), ("p-an", ["Pastiglie anteriori"]),
    ("brembo", ["Pastiglie anteriori"]), ("olio", ["Filtro olio", "Olio 5W30 (litri)"]), ("", None), (None, None),
    ("   ", None), ("niente", []), ("h7", ["Lampadina H7"]),
])
def test_magazzino_ricerca(db, testo, attesi):
    _riempi(db)
    nomi = [r["descrizione"] for r in D.magazzino(db, 1, {"testo": testo})["ricambi"]]
    assert nomi == (attesi if attesi is not None else sorted(nomi)) and (attesi is not None or len(nomi) == 5)


@pytest.mark.parametrize("flag, n", [(True, 3), ("true", 3), ("1", 3), (False, 5), ("false", 5), ("0", 5), ("", 5), (None, 5)])
def test_magazzino_sotto_scorta(db, flag, n):
    """q3: "sotto_scorta=false" dalla pagina filtrava; e un ricambio senza scorta minima (Lampadina a 0) non è sotto scorta."""
    _riempi(db)
    m = D.magazzino(db, 1, {"sotto_scorta": flag})
    assert len(m["ricambi"]) == n and m["sotto_scorta"] == 3
    assert "Lampadina H7" not in [r["descrizione"] for r in D.magazzino(db, 1, {"sotto_scorta": True})["ricambi"]]


def test_magazzino_valore_e_isolamento(db):
    _riempi(db)
    m = D.magazzino(db, 1, {})
    assert m["valore"] == round(1 * 8 + 4 * 30 + 4.5 * 6.5, 2) and m["totale_ricambi"] == 5
    assert D.magazzino(db, 2, {})["valore"] == 0 and [r["descrizione"] for r in D.magazzino(db, 2, {})["ricambi"]] == ["Filtro olio"]
    assert D.magazzino(db, 3, {}) == {"ricambi": [], "valore": 0, "sotto_scorta": 0, "totale_ricambi": 0}


def test_magazzino_valore_oltre_200_ricambi(db):
    """q3: il valore e il conto sotto scorta si facevano solo sui primi 200 mostrati."""
    valori = ", ".join(f"(1, 'R{i:03d}', 'Ricambio {i:03d}', 1, 2, 10)" for i in range(250))
    db.execute(f"INSERT INTO studio_ricambi (dealer_id, codice, descrizione, quantita, scorta_min, costo) VALUES {valori}")
    m = D.magazzino(db, 1, {})
    assert len(m["ricambi"]) == 200 and m["valore"] == 2500 and m["sotto_scorta"] == 250 and m["totale_ricambi"] == 250
    assert D.riepilogo(db, 1)["ricambi_sotto_scorta"] == 250


# ================================================================== aggiungi_riga (scarico) e togli_riga (reso)
@pytest.mark.parametrize("qta, resta, dal_magazzino", [
    (1, 4, True), ("2,5", 2.5, True), (5, 0, True), ("5", 0, True), (6, 5, False), ("5,01", 5, False), (None, 4, True),
])
def test_scarico(db, qta, resta, dal_magazzino):
    D.carica_ricambio(db, 1, {"codice": "C1", "descrizione": "Candela", "quantita": 5, "costo": 4})
    n = _scheda(db, 1)
    r = D.aggiungi_riga(db, 1, {"lavoro_id": n, "codice": "c1", "quantita": qta})
    assert r["dal_magazzino"] is dal_magazzino and r["da_ordinare"] is (not dal_magazzino)
    assert _q(db, 1, "C1") == resta
    assert _stato_lavoro(db, 1, n) == ("aperto" if dal_magazzino else "attesa_ricambi")
    _invarianti(db)


@pytest.mark.parametrize("qta", [0, "0", -1, "-2,5", "abc"])
def test_scarico_quantita_non_valida(db, qta):
    """q3: una riga con quantità negativa "scaricava" in positivo (+1 in magazzino)."""
    D.carica_ricambio(db, 1, {"codice": "C1", "descrizione": "Candela", "quantita": 5})
    n = _scheda(db, 1)
    with pytest.raises(D.Errore):
        D.aggiungi_riga(db, 1, {"lavoro_id": n, "codice": "C1", "quantita": qta})
    assert _q(db, 1, "C1") == 5 and _righe(db, 1, n) == []


def test_scarico_codice_detto_non_prende_altro_codice(db):
    """q3: con il codice P1 (non in magazzino) prendeva le pastiglie P2 solo perché la descrizione somigliava."""
    D.carica_ricambio(db, 1, {"codice": "P2", "descrizione": "Pastiglie anteriori", "quantita": 4, "costo": 30})
    n = _scheda(db, 1)
    r = D.aggiungi_riga(db, 1, {"lavoro_id": n, "codice": "P1", "descrizione": "Pastiglie anteriori", "costo": 25})
    assert r["da_ordinare"] and _q(db, 1, "P2") == 4 and _righe(db, 1, n)[0]["codice"] == "P1"


def test_scarico_descrizione_preferisce_quella_esatta(db):
    D.carica_ricambio(db, 1, {"descrizione": "Olio motore 5W30 Castrol", "quantita": 50})
    D.carica_ricambio(db, 1, {"descrizione": "Olio motore", "quantita": 3})
    n = _scheda(db, 1)
    D.aggiungi_riga(db, 1, {"lavoro_id": n, "descrizione": "olio motore", "quantita": 1})
    assert _q(db, 1, descrizione="Olio motore") == 2 and _q(db, 1, descrizione="Olio motore 5W30 Castrol") == 50


def test_scarico_isolamento(db):
    D.carica_ricambio(db, 2, {"codice": "C1", "descrizione": "Candela", "quantita": 5})
    n = _scheda(db, 1)
    r = D.aggiungi_riga(db, 1, {"lavoro_id": n, "codice": "C1", "descrizione": "Candela", "costo": 4})
    assert r["da_ordinare"] and _q(db, 2, "C1") == 5


@pytest.mark.parametrize("stato_lavoro", ["fatturato", "annullato"])
def test_scarico_su_scheda_chiusa(db, stato_lavoro):
    D.carica_ricambio(db, 1, {"codice": "C1", "descrizione": "Candela", "quantita": 5})
    n = _scheda(db, 1)
    db.execute("UPDATE studio_lavori SET stato=%s WHERE numero=%s AND dealer_id=1", (stato_lavoro, n))
    with pytest.raises(D.Errore):
        D.aggiungi_riga(db, 1, {"lavoro_id": n, "codice": "C1"})
    assert _q(db, 1, "C1") == 5


def test_reso_riga_dal_magazzino(db):
    D.carica_ricambio(db, 1, {"codice": "C1", "descrizione": "Candela", "quantita": 5})
    n = _scheda(db, 1)
    r = D.aggiungi_riga(db, 1, {"lavoro_id": n, "codice": "C1", "quantita": "2,5"})
    assert _q(db, 1, "C1") == 2.5
    out = D.togli_riga(db, 1, {"riga_id": r["riga_id"]})
    assert out["rientrato_in_magazzino"] and _q(db, 1, "C1") == 5
    with pytest.raises(D.Errore):                                       # due volte no: niente doppio rientro
        D.togli_riga(db, 1, {"riga_id": r["riga_id"]})
    assert _q(db, 1, "C1") == 5


@pytest.mark.parametrize("riga_id", [None, "", "abc", "1,5", []])
def test_reso_riga_id_non_valido(db, riga_id):
    with pytest.raises(D.Errore):
        D.togli_riga(db, 1, {"riga_id": riga_id})


def test_reso_senza_riga_id(db):
    with pytest.raises(D.Errore):
        D.togli_riga(db, 1, {})


def test_reso_riga_di_un_altro_salone(db):
    D.carica_ricambio(db, 1, {"codice": "C1", "descrizione": "Candela", "quantita": 5})
    n = _scheda(db, 1)
    r = D.aggiungi_riga(db, 1, {"lavoro_id": n, "codice": "C1", "quantita": 2})
    with pytest.raises(D.Errore):
        D.togli_riga(db, 2, {"riga_id": r["riga_id"]})
    assert _q(db, 1, "C1") == 3 and len(_righe(db, 1, n)) == 1


@pytest.mark.parametrize("stato_lavoro", ["fatturato", "annullato"])
def test_reso_su_scheda_chiusa_non_cambia_la_fattura(db, stato_lavoro):
    """q3: si potevano togliere righe da una scheda già fatturata (e rimettere i pezzi in magazzino)."""
    D.carica_ricambio(db, 1, {"codice": "C1", "descrizione": "Candela", "quantita": 5})
    n = _scheda(db, 1)
    r = D.aggiungi_riga(db, 1, {"lavoro_id": n, "codice": "C1", "quantita": 2})
    db.execute("UPDATE studio_lavori SET stato=%s WHERE numero=%s AND dealer_id=1", (stato_lavoro, n))
    with pytest.raises(D.Errore):
        D.togli_riga(db, 1, {"riga_id": r["riga_id"]})
    assert _q(db, 1, "C1") == 3 and len(_righe(db, 1, n)) == 1


@pytest.mark.parametrize("tipo, rientra", [("manodopera", False), ("altro", False)])
def test_reso_righe_non_ricambio(db, tipo, rientra):
    n = _scheda(db, 1)
    r = D.aggiungi_riga(db, 1, {"lavoro_id": n, "tipo": tipo, "descrizione": "Lavoro", "prezzo": 50})
    assert D.togli_riga(db, 1, {"riga_id": r["riga_id"]})["rientrato_in_magazzino"] is rientra
    assert _n(db, "SELECT count(*) AS n FROM studio_ricambi") == 0


def test_reso_ultimo_ricambio_mancante_sblocca_la_scheda(db):
    """q3: tolta l'unica riga "da ordinare" la scheda restava in attesa ricambi per sempre."""
    n = _scheda(db, 1)
    r = D.aggiungi_riga(db, 1, {"lavoro_id": n, "descrizione": "Pastiglie", "costo": 30})
    assert _stato_lavoro(db, 1, n) == "attesa_ricambi"
    D.togli_riga(db, 1, {"riga_id": r["riga_id"]})
    assert _stato_lavoro(db, 1, n) == "in_lavorazione"
    _invarianti(db)


def test_reso_non_sblocca_se_manca_altro(db):
    n = _scheda(db, 1)
    r1 = D.aggiungi_riga(db, 1, {"lavoro_id": n, "descrizione": "Pastiglie", "costo": 30})
    D.aggiungi_riga(db, 1, {"lavoro_id": n, "descrizione": "Dischi", "costo": 80})
    D.togli_riga(db, 1, {"riga_id": r1["riga_id"]})
    assert _stato_lavoro(db, 1, n) == "attesa_ricambi"


def test_reso_riga_arrivata_torna_in_magazzino(db):
    """q3: un pezzo arrivato con l'ordine e poi tolto dalla scheda spariva (non tornava sullo scaffale)."""
    n = _scheda(db, 1)
    r = D.aggiungi_riga(db, 1, {"lavoro_id": n, "descrizione": "Pastiglie", "codice": "P1", "costo": 30, "quantita": 2})
    o = D.prepara_ordine(db, 1, {"lavoro_id": n})
    D.invia_ordine(db, 1, {"ordine_id": o["ordine_id"]})
    D.ordine_arrivato(db, 1, {"ordine_id": o["ordine_id"]})
    assert _q(db, 1, "P1") is None                                     # arrivato per la scheda, non per lo scaffale
    assert D.togli_riga(db, 1, {"riga_id": r["riga_id"]})["rientrato_in_magazzino"]
    assert _q(db, 1, "P1") == 2


# ================================================================== prepara_ordine
def test_ordine_vuoto(db):
    o = D.prepara_ordine(db, 1, {})
    assert o["ok"] is False and "niente" in o["motivo"]
    assert D.prepara_ordine(db, 1, {"sotto_scorta": True})["ok"] is False
    assert _n(db, "SELECT count(*) AS n FROM studio_ordini") == 0


@pytest.mark.parametrize("scorta, quantita, ordinati", [
    (2, 1, 3), (2, 2, 2), (2, 0, 4), ("2,5", 1, 4), (1, 1, 1), (10, "4,5", 15.5), (4, 0, 8), (1, "0,5", 1.5),
])
def test_ordine_sotto_scorta_quantita(db, scorta, quantita, ordinati):
    D.carica_ricambio(db, 1, {"codice": "C1", "descrizione": "Candela", "quantita": quantita, "scorta_min": scorta, "costo": 2})
    o = D.prepara_ordine(db, 1, {"sotto_scorta": True})
    assert o["ok"] and o["righe"][0]["quantita"] == ordinati and o["totale_stimato"] == round(ordinati * 2, 2)


@pytest.mark.parametrize("scorta, quantita", [(0, 0), (0, 3), (2, 3), (2, "2,01")])
def test_ordine_sotto_scorta_niente(db, scorta, quantita):
    D.carica_ricambio(db, 1, {"codice": "C1", "descrizione": "Candela", "quantita": quantita, "scorta_min": scorta})
    assert D.prepara_ordine(db, 1, {"sotto_scorta": True})["ok"] is False


@pytest.mark.parametrize("flag", ["true", 1, True])
def test_ordine_sotto_scorta_flag(db, flag):
    D.carica_ricambio(db, 1, {"codice": "C1", "descrizione": "Candela", "quantita": 0, "scorta_min": 1})
    assert D.prepara_ordine(db, 1, {"sotto_scorta": flag})["ok"]


def test_ordine_sotto_scorta_flag_falso_usa_le_schede(db):
    D.carica_ricambio(db, 1, {"codice": "C1", "descrizione": "Candela", "quantita": 0, "scorta_min": 1})
    assert D.prepara_ordine(db, 1, {"sotto_scorta": "false"})["ok"] is False      # nessuna scheda con ricambi da ordinare


def test_ordine_sotto_scorta_non_due_volte(db):
    """q3: ogni "ordina quelli sotto scorta" rifaceva lo stesso ordine (anche già inviato e non arrivato)."""
    D.carica_ricambio(db, 1, {"codice": "C1", "descrizione": "Candela", "quantita": 0, "scorta_min": 2})
    o = D.prepara_ordine(db, 1, {"sotto_scorta": True})
    x = D.prepara_ordine(db, 1, {"sotto_scorta": True})
    assert x["ok"] is False and str(o["ordine_id"]) in x["motivo"]
    D.invia_ordine(db, 1, {"ordine_id": o["ordine_id"]})
    assert D.prepara_ordine(db, 1, {"sotto_scorta": True})["ok"] is False
    D.ordine_arrivato(db, 1, {"ordine_id": o["ordine_id"]})
    assert _q(db, 1, "C1") == 4 and D.prepara_ordine(db, 1, {"sotto_scorta": True})["ok"] is False


def test_ordine_da_una_scheda_e_da_tutte(db):
    n1, n2 = _scheda(db, 1, targa="AA111AA"), _scheda(db, 1, cliente="Anna", targa="BB222BB")
    D.aggiungi_riga(db, 1, {"lavoro_id": n1, "descrizione": "Pastiglie", "codice": "P1", "costo": 30})
    D.aggiungi_riga(db, 1, {"lavoro_id": n2, "descrizione": "Dischi", "codice": "D1", "costo": 80, "quantita": 2})
    o1 = D.prepara_ordine(db, 1, {"targa": "aa 111 aa"})
    assert [r["scheda"] for r in o1["righe"]] == [n1] and o1["totale_stimato"] == 30
    o2 = D.prepara_ordine(db, 1, {})                                    # la riga della scheda 1 è già nella bozza
    assert [r["scheda"] for r in o2["righe"]] == [n2] and o2["totale_stimato"] == 160
    assert D.prepara_ordine(db, 1, {})["ok"] is False
    _invarianti(db)


def test_ordine_scheda_di_un_altro_salone(db):
    n = _scheda(db, 1)
    D.aggiungi_riga(db, 1, {"lavoro_id": n, "descrizione": "Pastiglie", "costo": 30})
    with pytest.raises(D.Errore):
        D.prepara_ordine(db, 2, {"lavoro_id": n})
    assert D.prepara_ordine(db, 2, {})["ok"] is False                     # le righe dell'1 non finiscono negli ordini del 2
    assert D.prepara_ordine(db, 2, {"sotto_scorta": True})["ok"] is False


def test_ordine_scheda_annullata_esclusa(db):
    n = _scheda(db, 1)
    D.aggiungi_riga(db, 1, {"lavoro_id": n, "descrizione": "Pastiglie", "costo": 30})
    D.cambia_stato_lavoro(db, 1, {"lavoro_id": n, "stato": "annullato"})
    assert D.prepara_ordine(db, 1, {})["ok"] is False


@pytest.mark.parametrize("impostati, detto, atteso", [
    ([{"nome": "Ricambi Nord", "email": "o@rn.example"}], None, "Ricambi Nord"),          # l'unico delle impostazioni
    ([{"nome": "Ricambi Nord"}, {"nome": "Bosch"}], None, None),                           # due: da scegliere
    ([{"nome": "Ricambi Nord"}, {"nome": "Bosch"}], "Bosch", "Bosch"),
    ([], None, None),
    ([], "Pinco", "Pinco"),
    ([{"nome": "Ricambi Nord"}], "  Bosch  ", "Bosch"),
])
def test_ordine_fornitore(db, impostati, detto, atteso):
    _fornitori(db, 1, *impostati)
    n = _scheda(db, 1)
    D.aggiungi_riga(db, 1, {"lavoro_id": n, "descrizione": "Pastiglie", "costo": 30})
    assert D.prepara_ordine(db, 1, {"fornitore": detto})["fornitore"] == atteso


def test_ordine_sotto_scorta_un_ordine_per_fornitore(db):
    """q3: i pezzi di tre fornitori finivano in un solo ordine, mandato al primo."""
    D.carica_ricambio(db, 1, {"codice": "A1", "descrizione": "Filtro A", "quantita": 0, "scorta_min": 1, "fornitore": "Nord"})
    D.carica_ricambio(db, 1, {"codice": "A2", "descrizione": "Filtro B", "quantita": 0, "scorta_min": 1, "fornitore": "nord "})
    D.carica_ricambio(db, 1, {"codice": "B1", "descrizione": "Candela", "quantita": 0, "scorta_min": 1, "fornitore": "Sud"})
    D.carica_ricambio(db, 1, {"codice": "C1", "descrizione": "Tappo", "quantita": 0, "scorta_min": 1})
    o = D.prepara_ordine(db, 1, {"sotto_scorta": True})
    per = {x["fornitore"]: sorted(r["codice"] for r in x["righe"]) for x in o["ordini"]}
    assert per == {"Nord": ["A1", "A2"], "Sud": ["B1"], None: ["C1"]}
    assert _n(db, "SELECT count(*) AS n FROM studio_ordini") == 3


def test_ordine_sotto_scorta_fornitore_detto_filtra(db):
    D.carica_ricambio(db, 1, {"codice": "A1", "descrizione": "Filtro A", "quantita": 0, "scorta_min": 1, "fornitore": "Nord"})
    D.carica_ricambio(db, 1, {"codice": "B1", "descrizione": "Candela", "quantita": 0, "scorta_min": 1, "fornitore": "Sud"})
    D.carica_ricambio(db, 1, {"codice": "C1", "descrizione": "Tappo", "quantita": 0, "scorta_min": 1})
    o = D.prepara_ordine(db, 1, {"sotto_scorta": True, "fornitore": "nord"})
    assert sorted(r["codice"] for r in o["righe"]) == ["A1", "C1"] and "ordini" not in o
    o2 = D.prepara_ordine(db, 1, {"sotto_scorta": True})
    assert [r["codice"] for r in o2["righe"]] == ["B1"]


# ================================================================== invia_ordine
def _ordine_pronto(db, did=1, codice="P1", **riga):
    n = _scheda(db, did)
    D.aggiungi_riga(db, did, {"lavoro_id": n, "descrizione": "Pastiglie", "codice": codice, "costo": 30, **riga})
    return n, D.prepara_ordine(db, did, {"lavoro_id": n})["ordine_id"]


@pytest.mark.parametrize("fornitore, email, whatsapp", [
    ({"nome": "Ricambi Nord", "email": "o@rn.example", "telefono": "02 1234 5678"}, True, True),
    ({"nome": "Ricambi Nord", "email": "o@rn.example"}, True, False),
    ({"nome": "Ricambi Nord", "telefono": "3331234567"}, False, True),
    ({"nome": "Ricambi Nord"}, False, False),
])
def test_invia_link_dalle_impostazioni(db, fornitore, email, whatsapp):
    _fornitori(db, 1, fornitore)
    n, oid = _ordine_pronto(db)
    out = D.invia_ordine(db, 1, {"ordine_id": oid})
    assert out["ok"] and out["fornitore"] == "Ricambi Nord" and "Pastiglie (cod. P1)" in out["testo"]
    assert bool(out["email"]) is email and bool(out["whatsapp"]) is whatsapp
    assert ("attenzione" in out) is not (email or whatsapp)
    if email:
        assert out["email"].startswith("mailto:o@rn.example?subject=Ordine%20ricambi")
    assert _righe(db, 1, n)[0]["stato"] == "ordinato"


@pytest.mark.parametrize("detto", ["RICAMBI NORD", " ricambi nord ", "Ricambi Nord"])
def test_invia_fornitore_detto_maiuscole(db, detto):
    _fornitori(db, 1, {"nome": "Ricambi Nord", "email": "o@rn.example"}, {"nome": "Bosch"})
    _, oid = _ordine_pronto(db)
    out = D.invia_ordine(db, 1, {"ordine_id": oid, "fornitore": detto})
    assert out["email"] and out["fornitore"] == detto.strip()


def test_invia_non_manda_niente_da_solo(db, monkeypatch):
    """I messaggi ai fornitori non partono mai da soli: solo link."""
    import smtplib
    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(AssertionError("rete")))
    monkeypatch.setattr(smtplib, "SMTP", lambda *a, **k: (_ for _ in ()).throw(AssertionError("smtp")))
    _fornitori(db, 1, {"nome": "Ricambi Nord", "email": "o@rn.example", "telefono": "0212345678"})
    _, oid = _ordine_pronto(db)
    out = D.invia_ordine(db, 1, {"ordine_id": oid})
    assert out["whatsapp"].startswith("https://wa.me/") and out["email"].startswith("mailto:")


@pytest.mark.parametrize("a", [{"ordine_id": None}, {"ordine_id": "abc"}, {}, {"id": ""}])
def test_invia_id_non_valido(db, a):
    with pytest.raises(D.Errore):
        D.invia_ordine(db, 1, a)


@pytest.mark.parametrize("altro", [2, 3])
def test_invia_ordine_di_un_altro_salone(db, altro):
    n, oid = _ordine_pronto(db)
    with pytest.raises(D.Errore):
        D.invia_ordine(db, altro, {"ordine_id": oid})
    assert _righe(db, 1, n)[0]["stato"] == "da_ordinare"
    assert db.execute("SELECT stato FROM studio_ordini WHERE id=%s", (oid,)).fetchone()["stato"] == "bozza"


def test_invia_due_volte_non_cambia_niente(db):
    n, oid = _ordine_pronto(db)
    D.invia_ordine(db, 1, {"ordine_id": oid})
    prima = db.execute("SELECT inviato_il FROM studio_ordini WHERE id=%s", (oid,)).fetchone()["inviato_il"]
    out = D.invia_ordine(db, 1, {"ordine_id": oid})
    assert out["ok"] and out["gia_inviato"] and "Pastiglie" in out["testo"]
    assert db.execute("SELECT inviato_il FROM studio_ordini WHERE id=%s", (oid,)).fetchone()["inviato_il"] == prima


@pytest.mark.parametrize("stato", ["arrivato", "annullato"])
def test_invia_ordine_chiuso(db, stato):
    """q3: rimandare un ordine arrivato lo rimetteva "inviato" e poi lo si poteva caricare una seconda volta."""
    n, oid = _ordine_pronto(db)
    D.invia_ordine(db, 1, {"ordine_id": oid})
    if stato == "arrivato":
        D.ordine_arrivato(db, 1, {"ordine_id": oid})
    else:
        db.execute("UPDATE studio_ordini SET stato='annullato' WHERE id=%s", (oid,))
    with pytest.raises(D.Errore):
        D.invia_ordine(db, 1, {"ordine_id": oid})
    assert db.execute("SELECT stato FROM studio_ordini WHERE id=%s", (oid,)).fetchone()["stato"] == stato


def test_invia_due_bozze_stessa_riga(db):
    """q3: due bozze con la stessa riga (fatte a mano o da una versione vecchia) = pezzo ordinato due volte."""
    n, oid = _ordine_pronto(db)
    righe = db.execute("SELECT righe FROM studio_ordini WHERE id=%s", (oid,)).fetchone()["righe"]
    oid2 = db.execute("INSERT INTO studio_ordini (dealer_id, righe) VALUES (1, %s) RETURNING id", (D.J(righe),)).fetchone()["id"]
    D.invia_ordine(db, 1, {"ordine_id": oid})
    out = D.invia_ordine(db, 1, {"ordine_id": oid2})
    assert out["ok"] is False and db.execute("SELECT stato FROM studio_ordini WHERE id=%s", (oid2,)).fetchone()["stato"] == "annullato"
    _invarianti(db)


def test_invia_riga_tolta_prima_di_inviare(db):
    n = _scheda(db, 1)
    r1 = D.aggiungi_riga(db, 1, {"lavoro_id": n, "descrizione": "Pastiglie", "codice": "P1", "costo": 30})
    D.aggiungi_riga(db, 1, {"lavoro_id": n, "descrizione": "Dischi", "codice": "D1", "costo": 80})
    oid = D.prepara_ordine(db, 1, {"lavoro_id": n})["ordine_id"]
    D.togli_riga(db, 1, {"riga_id": r1["riga_id"]})
    out = D.invia_ordine(db, 1, {"ordine_id": oid})
    assert out["tolte"] == ["Pastiglie"] and "Pastiglie" not in out["testo"] and "Dischi" in out["testo"]
    o = db.execute("SELECT righe, totale FROM studio_ordini WHERE id=%s", (oid,)).fetchone()
    assert len(o["righe"]) == 1 and float(o["totale"]) == 80


def test_invia_ordine_svuotato(db):
    n = _scheda(db, 1)
    r = D.aggiungi_riga(db, 1, {"lavoro_id": n, "descrizione": "Pastiglie", "costo": 30})
    oid = D.prepara_ordine(db, 1, {})["ordine_id"]
    D.togli_riga(db, 1, {"riga_id": r["riga_id"]})
    out = D.invia_ordine(db, 1, {"ordine_id": oid})
    assert out["ok"] is False and "annullato" in out["motivo"]
    _invarianti(db)


def test_invia_ordine_sotto_scorta_senza_righe_scheda(db):
    D.carica_ricambio(db, 1, {"codice": "C1", "descrizione": "Candela", "quantita": "0,5", "scorta_min": 2})
    oid = D.prepara_ordine(db, 1, {"sotto_scorta": True})["ordine_id"]
    out = D.invia_ordine(db, 1, {"ordine_id": oid})
    assert out["ok"] and "- 3,5 x Candela (cod. C1)" in out["testo"]


def test_invia_nome_del_salone(db):
    _, oid = _ordine_pronto(db, did=2)
    assert "da Altro Salone" in D.invia_ordine(db, 2, {"ordine_id": oid})["testo"]


# ================================================================== ordine_arrivato
def test_arrivato_due_volte_carica_una_volta(db):
    D.carica_ricambio(db, 1, {"codice": "C1", "descrizione": "Candela", "quantita": 0, "scorta_min": 2})
    oid = D.prepara_ordine(db, 1, {"sotto_scorta": True})["ordine_id"]
    D.invia_ordine(db, 1, {"ordine_id": oid})
    a1 = D.ordine_arrivato(db, 1, {"ordine_id": oid})
    a2 = D.ordine_arrivato(db, 1, {"ordine_id": oid})
    assert a1["ok"] and a1["caricati_in_magazzino"] == 1
    assert a2["ok"] is False and "già arrivato" in a2["motivo"] and _q(db, 1, "C1") == 4


def test_arrivato_bozza_mai_inviata(db):
    """Ordine fatto al telefono senza passare da "invia": l'arrivo vale lo stesso, una volta."""
    n, oid = _ordine_pronto(db)
    out = D.ordine_arrivato(db, 1, {"ordine_id": oid})
    assert out["schede_sbloccate"] == [n] and _righe(db, 1, n)[0]["stato"] == "arrivato"
    assert D.ordine_arrivato(db, 1, {"ordine_id": oid})["ok"] is False


def test_arrivato_ordine_annullato(db):
    _, oid = _ordine_pronto(db)
    db.execute("UPDATE studio_ordini SET stato='annullato' WHERE id=%s", (oid,))
    assert D.ordine_arrivato(db, 1, {"ordine_id": oid})["ok"] is False


@pytest.mark.parametrize("altro", [2, 3])
def test_arrivato_ordine_di_un_altro_salone(db, altro):
    n, oid = _ordine_pronto(db)
    D.invia_ordine(db, 1, {"ordine_id": oid})
    with pytest.raises(D.Errore):
        D.ordine_arrivato(db, altro, {"ordine_id": oid})
    assert _stato_lavoro(db, 1, n) == "attesa_ricambi" and _righe(db, 1, n)[0]["stato"] == "ordinato"
    assert db.execute("SELECT stato FROM studio_ordini WHERE id=%s", (oid,)).fetchone()["stato"] == "inviato"


@pytest.mark.parametrize("a", [{"ordine_id": None}, {"ordine_id": "x"}, {}, {"ordine_id": 999}])
def test_arrivato_id_non_valido(db, a):
    with pytest.raises(D.Errore):
        D.ordine_arrivato(db, 1, a)


def test_arrivato_sblocca_solo_se_non_manca_altro(db):
    n = _scheda(db, 1)
    D.aggiungi_riga(db, 1, {"lavoro_id": n, "descrizione": "Pastiglie", "codice": "P1", "costo": 30})
    o1 = D.prepara_ordine(db, 1, {"lavoro_id": n, "fornitore": "Nord"})
    D.aggiungi_riga(db, 1, {"lavoro_id": n, "descrizione": "Sensore ABS", "codice": "S1", "costo": 60})
    o2 = D.prepara_ordine(db, 1, {"lavoro_id": n, "fornitore": "Sud"})
    assert len(o2["righe"]) == 1 and o2["righe"][0]["codice"] == "S1"
    D.invia_ordine(db, 1, {"ordine_id": o1["ordine_id"]})
    D.invia_ordine(db, 1, {"ordine_id": o2["ordine_id"]})
    assert D.ordine_arrivato(db, 1, {"ordine_id": o1["ordine_id"]})["schede_sbloccate"] == []
    assert _stato_lavoro(db, 1, n) == "attesa_ricambi"
    assert D.ordine_arrivato(db, 1, {"ordine_id": o2["ordine_id"]})["schede_sbloccate"] == [n]
    assert _stato_lavoro(db, 1, n) == "in_lavorazione"


@pytest.mark.parametrize("stato_lavoro", ["pronto", "consegnato", "in_lavorazione"])
def test_arrivato_non_cambia_schede_non_in_attesa(db, stato_lavoro):
    n, oid = _ordine_pronto(db)
    db.execute("UPDATE studio_lavori SET stato=%s WHERE numero=%s AND dealer_id=1", (stato_lavoro, n))
    assert D.ordine_arrivato(db, 1, {"ordine_id": oid})["schede_sbloccate"] == []
    assert _stato_lavoro(db, 1, n) == stato_lavoro


def test_arrivato_riga_tolta_va_in_magazzino(db):
    """q3: tolta la riga dalla scheda dopo l'invio, all'arrivo il pezzo non veniva caricato da nessuna parte."""
    n = _scheda(db, 1)
    r = D.aggiungi_riga(db, 1, {"lavoro_id": n, "descrizione": "Pastiglie", "codice": "P1", "costo": 30, "quantita": 2})
    oid = D.prepara_ordine(db, 1, {"lavoro_id": n})["ordine_id"]
    D.invia_ordine(db, 1, {"ordine_id": oid})
    D.togli_riga(db, 1, {"riga_id": r["riga_id"]})
    assert _stato_lavoro(db, 1, n) == "in_lavorazione"
    out = D.ordine_arrivato(db, 1, {"ordine_id": oid})
    assert out["caricati_in_magazzino"] == 1 and _q(db, 1, "P1") == 2
    m = D.magazzino(db, 1, {"testo": "P1"})["ricambi"][0]
    assert m["costo"] == 30 and m["prezzo"] == 39


def test_arrivato_ricambio_a_catalogo_senza_scorta_sufficiente(db):
    """Il pezzo c'era a catalogo ma non bastava: arriva per la scheda, lo scaffale resta com'era."""
    D.carica_ricambio(db, 1, {"codice": "C1", "descrizione": "Candela", "quantita": 2, "costo": 4})
    n = _scheda(db, 1)
    D.aggiungi_riga(db, 1, {"lavoro_id": n, "codice": "C1", "quantita": 4})
    o = D.prepara_ordine(db, 1, {"lavoro_id": n})
    assert o["righe"][0]["ricambio_id"] and o["righe"][0]["costo"] == 4
    D.ordine_arrivato(db, 1, {"ordine_id": o["ordine_id"]})
    assert _q(db, 1, "C1") == 2 and _righe(db, 1, n)[0]["stato"] == "arrivato"


def test_arrivato_sotto_scorta_carica_per_id(db):
    """Anche se nel frattempo il ricambio ha cambiato descrizione, il carico va sullo stesso ricambio."""
    D.carica_ricambio(db, 1, {"descrizione": "Candela", "quantita": 0, "scorta_min": 2})
    oid = D.prepara_ordine(db, 1, {"sotto_scorta": True})["ordine_id"]
    db.execute("UPDATE studio_ricambi SET descrizione='Candela NGK' WHERE dealer_id=1")
    D.ordine_arrivato(db, 1, {"ordine_id": oid})
    assert _n(db, "SELECT count(*) AS n FROM studio_ricambi") == 1 and _q(db, 1, descrizione="Candela NGK") == 4


def test_arrivato_ricambio_cancellato_lo_ricrea(db):
    D.carica_ricambio(db, 1, {"codice": "C1", "descrizione": "Candela", "quantita": 0, "scorta_min": 2})
    oid = D.prepara_ordine(db, 1, {"sotto_scorta": True})["ordine_id"]
    db.execute("DELETE FROM studio_ricambi")
    D.ordine_arrivato(db, 1, {"ordine_id": oid})
    assert _q(db, 1, "C1") == 4


# ================================================================== ordini
@pytest.mark.parametrize("stato, attesi", [
    (None, 3), ("", 3), ("tutti", 3), ("bozza", 1), ("inviato", 1), ("arrivato", 1), ("annullato", 0), ("boh", 0),
])
def test_ordini_filtro(db, stato, attesi):
    """q3: stato="" (dalla pagina) non mostrava nessun ordine."""
    for i in range(3):
        D.carica_ricambio(db, 1, {"codice": f"C{i}", "descrizione": f"Ricambio {i}", "quantita": 0, "scorta_min": 1})
        oid = D.prepara_ordine(db, 1, {"sotto_scorta": True})["ordine_id"]
        if i >= 1:
            D.invia_ordine(db, 1, {"ordine_id": oid})
        if i == 2:
            D.ordine_arrivato(db, 1, {"ordine_id": oid})
    assert len(D.ordini(db, 1, {"stato": stato})["ordini"]) == attesi
    assert D.ordini(db, 2, {"stato": stato})["ordini"] == []


def test_ordini_righe_leggibili(db):
    _, oid = _ordine_pronto(db)
    o = D.ordini(db, 1, {})["ordini"][0]
    assert o["id"] == oid and o["righe"][0]["descrizione"] == "Pastiglie" and o["totale"] == 30


# ================================================================== API (pagina)
def _client(db, chi):
    from starlette.applications import Starlette
    from starlette.testclient import TestClient
    from dealfinder.web import app as A
    from dealfinder.web import studio_api as SA

    def richiede(request, permesso):
        return {"id": chi["id"], "role": "commerciante"}
    return A, TestClient(Starlette(routes=list(SA.ROTTE), exception_handlers={A.HTTPError: A.http_error})), richiede


def test_api_magazzino_e_ordini(db):
    from dealfinder.web import app as A
    chi = {"id": 1}
    A_, c, richiede = _client(db, chi)
    prima = (A.connect, A.richiede)
    A.connect, A.richiede = (lambda: db), richiede
    try:
        assert c.post("/api/studio/magazzino", json={"descrizione": "Candela", "codice": "C1", "quantita": "2,5", "scorta_min": "3",
                                                     "fornitore": "", "ubicazione": "", "costo": "", "prezzo": ""}).status_code == 200
        assert c.post("/api/studio/magazzino", json={"descrizione": "Lampadina", "quantita": "0"}).status_code == 200
        assert c.post("/api/studio/magazzino", json={"descrizione": "X", "quantita": "boh"}).status_code == 400
        assert len(c.get("/api/studio/magazzino?sotto_scorta=false").json()["ricambi"]) == 2
        assert len(c.get("/api/studio/magazzino?sotto_scorta=true").json()["ricambi"]) == 1
        o = c.post("/api/studio/ordini", json={"sotto_scorta": True}).json()
        assert o["ok"] and o["righe"][0]["quantita"] == 3.5
        assert len(c.get("/api/studio/ordini?stato=").json()["ordini"]) == 1
        chi["id"] = 2
        assert c.post(f"/api/studio/ordini/{o['ordine_id']}/invia", json={}).status_code == 400
        assert c.post(f"/api/studio/ordini/{o['ordine_id']}/arrivato", json={}).status_code == 400
        chi["id"] = 1
        assert c.post(f"/api/studio/ordini/{o['ordine_id']}/invia", json={}).json()["ok"]
        assert c.post(f"/api/studio/ordini/{o['ordine_id']}/arrivato", json={}).json()["ok"]
        r = c.post(f"/api/studio/ordini/{o['ordine_id']}/arrivato", json={}).json()
        assert r["ok"] is False and r["schede_sbloccate"] == []                  # la pagina legge schede_sbloccate
        assert c.post(f"/api/studio/ordini/{o['ordine_id']}/invia", json={}).status_code == 400
        assert _q(db, 1, "C1") == 6
        assert c.delete("/api/studio/righe/999").status_code == 400
    finally:
        A.connect, A.richiede = prima


def test_assistente_invia_ordine_chiede_conferma(db):
    from dealfinder.web import studio_cervello as C
    assert "invia_ordine" in C._CONFERMA and "carica_ricambio" not in C._CONFERMA
    schema = {t["name"]: t for t in C.tools()}["carica_ricambio"]["input_schema"]["properties"]
    assert schema["inventario"]["type"] == "boolean"


# ================================================================== simulazioni: mesi tipo di un'officina
def test_sim_1_mese_di_tagliandi(db):
    """Officina piccola: inventario a inizio mese, 8 tagliandi (filtro + 4,5 l di olio), ordine sotto scorta, arrivo,
    inventario a fine mese con una differenza."""
    did = 1
    D.salva_impostazioni(db, did, {"ricarico_pct": 30, "fornitori": [{"nome": "Ricambi Nord", "email": "o@rn.example"}]})
    D.carica_ricambio(db, did, {"codice": "OC90", "descrizione": "Filtro olio", "quantita": 6, "scorta_min": 3, "costo": 8})
    D.carica_ricambio(db, did, {"codice": "OL530", "descrizione": "Olio 5W30 (litri)", "quantita": 30, "scorta_min": 10, "costo": "6,20"})
    filtri, olio = 6.0, 30.0
    for i in range(8):
        n = _scheda(db, did, desc="Tagliando", cliente=f"Cliente {i}", targa=f"TG{i:03d}AA")
        r1 = D.aggiungi_riga(db, did, {"lavoro_id": n, "codice": "OC90"})
        r2 = D.aggiungi_riga(db, did, {"lavoro_id": n, "codice": "ol530", "quantita": "4,5"})
        filtri -= 1 if r1["dal_magazzino"] else 0
        olio -= 4.5 if r2["dal_magazzino"] else 0
        assert _q(db, did, "OC90") == filtri and _q(db, did, "OL530") == olio
        if i == 3:                                     # a metà mese: sotto scorta -> ordine
            o = D.prepara_ordine(db, did, {"sotto_scorta": True})
            assert o["fornitore"] == "Ricambi Nord"
            D.invia_ordine(db, did, {"ordine_id": o["ordine_id"]})
            D.ordine_arrivato(db, did, {"ordine_id": o["ordine_id"]})
            filtri, olio = _q(db, did, "OC90"), _q(db, did, "OL530")
        _invarianti(db)
    assert filtri >= 0 and olio >= 0
    # inventario: lo scaffale dice un filtro in meno
    D.carica_ricambio(db, did, {"codice": "OC90", "quantita": filtri - 1, "inventario": True})
    m = D.magazzino(db, did, {})
    assert m["valore"] == round((filtri - 1) * 8 + olio * 6.2, 2)
    _invarianti(db)


def test_sim_2_tre_schede_aspettano_le_pastiglie(db):
    """Tre schede aspettano pastiglie (un ordine per tutte); una aspetta anche un sensore da un altro fornitore."""
    did = 1
    _fornitori(db, did, {"nome": "Freni Spa", "email": "f@freni.example"}, {"nome": "Elettro", "telefono": "0611223344"})
    schede = [_scheda(db, did, cliente=f"C{i}", targa=f"PA{i}00BB") for i in range(3)]
    for n in schede:
        D.aggiungi_riga(db, did, {"lavoro_id": n, "descrizione": "Pastiglie anteriori", "codice": "PAD", "costo": 28})
    D.aggiungi_riga(db, did, {"lavoro_id": schede[2], "descrizione": "Sensore usura", "codice": "SU1", "costo": 12})
    sens = D.prepara_ordine(db, did, {"lavoro_id": schede[2], "fornitore": "Elettro"})
    assert len(sens["righe"]) == 2                    # la scheda 3 ha due righe da ordinare
    # il titolare ci ripensa: le pastiglie le prende tutte da Freni Spa -> la bozza del sensore va annullata a mano
    db.execute("UPDATE studio_ordini SET stato='annullato' WHERE id=%s", (sens["ordine_id"],))
    pad = D.prepara_ordine(db, did, {"fornitore": "Freni Spa"})
    assert len(pad["righe"]) == 4
    db.execute("UPDATE studio_ordini SET stato='annullato' WHERE id=%s", (pad["ordine_id"],))
    # rifatti bene: sensore a Elettro, pastiglie a Freni
    sensore_riga = [r for r in _righe(db, did, schede[2]) if r["codice"] == "SU1"][0]
    pad = D.prepara_ordine(db, did, {"fornitore": "Freni Spa"})
    oid_s = db.execute("INSERT INTO studio_ordini (dealer_id, fornitore, righe) VALUES (1, 'Elettro', %s) RETURNING id",
                       (D.J([{"descrizione": "Sensore usura", "codice": "SU1", "quantita": 1, "riga_id": sensore_riga["id"]}]),)).fetchone()["id"]
    inv = D.invia_ordine(db, did, {"ordine_id": pad["ordine_id"]})
    assert inv["email"] and "Sensore" in inv["testo"]       # la bozza pad aveva anche il sensore: parte con Freni
    inv2 = D.invia_ordine(db, did, {"ordine_id": oid_s})
    assert inv2["ok"] is False                              # il sensore è già ordinato: niente doppio
    out = D.ordine_arrivato(db, did, {"ordine_id": pad["ordine_id"]})
    assert sorted(out["schede_sbloccate"]) == sorted(schede)
    _invarianti(db)


def test_sim_3_doppi_click(db):
    """Il titolare tocca due volte ogni pulsante: niente doppi ordini, doppi carichi o doppi scarichi."""
    did = 1
    D.carica_ricambio(db, did, {"codice": "C1", "descrizione": "Candela", "quantita": 1, "scorta_min": 4, "costo": 5})
    o = D.prepara_ordine(db, did, {"sotto_scorta": True})
    assert D.prepara_ordine(db, did, {"sotto_scorta": True})["ok"] is False
    D.invia_ordine(db, did, {"ordine_id": o["ordine_id"]})
    D.invia_ordine(db, did, {"ordine_id": o["ordine_id"]})
    D.ordine_arrivato(db, did, {"ordine_id": o["ordine_id"]})
    D.ordine_arrivato(db, did, {"ordine_id": o["ordine_id"]})
    assert _q(db, did, "C1") == 1 + 7
    n = _scheda(db, did)
    r = D.aggiungi_riga(db, did, {"lavoro_id": n, "codice": "C1", "quantita": 4})
    D.togli_riga(db, did, {"riga_id": r["riga_id"]})
    with pytest.raises(D.Errore):
        D.togli_riga(db, did, {"riga_id": r["riga_id"]})
    assert _q(db, did, "C1") == 8
    _invarianti(db)


def test_sim_4_cliente_rinuncia_dopo_ordine(db):
    """Pezzo ordinato per un cliente che poi rinuncia: all'arrivo va sullo scaffale e si usa per il cliente dopo."""
    did = 1
    n = _scheda(db, did, cliente="Rinuncia")
    r = D.aggiungi_riga(db, did, {"lavoro_id": n, "descrizione": "Kit frizione", "codice": "KF1", "costo": 180})
    o = D.prepara_ordine(db, did, {"lavoro_id": n})
    D.invia_ordine(db, did, {"ordine_id": o["ordine_id"]})
    D.togli_riga(db, did, {"riga_id": r["riga_id"]})
    D.cambia_stato_lavoro(db, did, {"lavoro_id": n, "stato": "annullato"})
    D.ordine_arrivato(db, did, {"ordine_id": o["ordine_id"]})
    assert _q(db, did, "KF1") == 1
    n2 = _scheda(db, did, cliente="Il cliente dopo")
    assert D.aggiungi_riga(db, did, {"lavoro_id": n2, "codice": "KF1"})["dal_magazzino"]
    assert _q(db, did, "KF1") == 0 and _stato_lavoro(db, did, n2) == "aperto"
    _invarianti(db)


def test_sim_5_reso_dopo_il_montaggio(db):
    """Pezzo arrivato, montato e poi smontato (sbagliato): torna in magazzino, la scheda ne riordina uno giusto."""
    did = 1
    n = _scheda(db, did)
    r = D.aggiungi_riga(db, did, {"lavoro_id": n, "descrizione": "Pompa acqua", "codice": "PA1", "costo": 60})
    o = D.prepara_ordine(db, did, {})
    D.invia_ordine(db, did, {"ordine_id": o["ordine_id"]})
    assert D.ordine_arrivato(db, did, {"ordine_id": o["ordine_id"]})["schede_sbloccate"] == [n]
    D.togli_riga(db, did, {"riga_id": r["riga_id"]})
    assert _q(db, did, "PA1") == 1
    D.aggiungi_riga(db, did, {"lavoro_id": n, "descrizione": "Pompa acqua rinforzata", "codice": "PA2", "costo": 75})
    assert _stato_lavoro(db, did, n) == "attesa_ricambi"
    o2 = D.prepara_ordine(db, did, {})
    assert [x["codice"] for x in o2["righe"]] == ["PA2"]
    D.ordine_arrivato(db, did, {"ordine_id": o2["ordine_id"]})
    assert _stato_lavoro(db, did, n) == "in_lavorazione" and _q(db, did, "PA1") == 1
    _invarianti(db)


def test_sim_6_due_saloni_stessi_codici(db):
    """Due saloni con gli stessi codici lavorano in parallelo: nessun pezzo, ordine o scheda passa dall'uno all'altro."""
    for did in (1, 2):
        D.carica_ricambio(db, did, {"codice": "OC90", "descrizione": "Filtro olio", "quantita": 2, "scorta_min": 2, "costo": 8 + did})
    n1, n2 = _scheda(db, 1), _scheda(db, 2)
    assert (n1, n2) == (1, 1)
    D.aggiungi_riga(db, 1, {"lavoro_id": n1, "codice": "OC90", "quantita": 2})
    D.aggiungi_riga(db, 2, {"lavoro_id": n2, "descrizione": "Pastiglie", "costo": 30})
    assert _q(db, 1, "OC90") == 0 and _q(db, 2, "OC90") == 2
    o1 = D.prepara_ordine(db, 1, {"sotto_scorta": True})
    o2 = D.prepara_ordine(db, 2, {})
    assert [r["codice"] for r in o1["righe"]] == ["OC90"] and [r["descrizione"] for r in o2["righe"]] == ["Pastiglie"]
    for chi, oid in ((2, o1["ordine_id"]), (1, o2["ordine_id"])):
        with pytest.raises(D.Errore):
            D.invia_ordine(db, chi, {"ordine_id": oid})
        with pytest.raises(D.Errore):
            D.ordine_arrivato(db, chi, {"ordine_id": oid})
    D.ordine_arrivato(db, 1, {"ordine_id": o1["ordine_id"]})
    D.ordine_arrivato(db, 2, {"ordine_id": o2["ordine_id"]})
    assert _q(db, 1, "OC90") == 4 and _q(db, 2, "OC90") == 2
    assert _stato_lavoro(db, 2, n2) == "in_lavorazione" and _stato_lavoro(db, 1, n1) == "aperto"
    assert D.magazzino(db, 1, {})["valore"] == 36 and D.magazzino(db, 2, {})["valore"] == 20
    _invarianti(db)


def test_sim_7_tre_fornitori(db):
    """Fine mese: sotto scorta da tre fornitori, un ordine e un link per ciascuno."""
    did = 1
    _fornitori(db, did, {"nome": "Nord", "email": "n@nord.example"}, {"nome": "Sud", "telefono": "0811111111"},
               {"nome": "Est", "email": "e@est.example", "telefono": "0499999999"})
    for i, f in enumerate(("Nord", "Sud", "Est", "Nord")):
        D.carica_ricambio(db, did, {"codice": f"R{i}", "descrizione": f"Ricambio {i}", "quantita": 0, "scorta_min": 2,
                                    "fornitore": f, "costo": 10})
    o = D.prepara_ordine(db, did, {"sotto_scorta": True})
    assert len(o["ordini"]) == 3
    link = {}
    for x in o["ordini"]:
        out = D.invia_ordine(db, did, {"ordine_id": x["ordine_id"]})
        link[x["fornitore"]] = (bool(out["email"]), bool(out["whatsapp"]))
        D.ordine_arrivato(db, did, {"ordine_id": x["ordine_id"]})
    assert link == {"Nord": (True, False), "Sud": (False, True), "Est": (True, True)}
    assert all(_q(db, did, f"R{i}") == 4 for i in range(4))
    assert D.magazzino(db, did, {"sotto_scorta": True})["ricambi"] == []
    _invarianti(db)


def test_sim_8_inventario_annuale(db):
    """Inventario di fine anno: 30 ricambi contati, rettifiche, valore finale coerente."""
    did = 1
    atteso = 0.0
    for i in range(30):
        D.carica_ricambio(db, did, {"codice": f"I{i:02d}", "descrizione": f"Articolo {i}", "quantita": i % 7, "costo": i + 1})
    for i in range(30):
        contati = (i % 7) - (1 if i % 5 == 0 and i % 7 else 0) + (2 if i % 9 == 0 else 0)
        D.carica_ricambio(db, did, {"codice": f"i{i:02d}", "quantita": str(contati).replace(".", ","), "inventario": "true"})
        atteso += contati * (i + 1)
    m = D.magazzino(db, did, {})
    assert m["valore"] == round(atteso, 2) and m["totale_ricambi"] == 30
    _invarianti(db)


def test_sim_9_schede_chiuse(db):
    """Una scheda annullata con ricambi da ordinare non va negli ordini; una fatturata non si tocca più."""
    did = 1
    D.carica_ricambio(db, did, {"codice": "C1", "descrizione": "Candela", "quantita": 4, "costo": 5})
    na, nf = _scheda(db, did, cliente="A"), _scheda(db, did, cliente="F")
    D.aggiungi_riga(db, did, {"lavoro_id": na, "descrizione": "Turbina", "costo": 700})
    D.cambia_stato_lavoro(db, did, {"lavoro_id": na, "stato": "annullato"})
    r = D.aggiungi_riga(db, did, {"lavoro_id": nf, "codice": "C1", "quantita": 4})
    db.execute("UPDATE studio_lavori SET stato='fatturato' WHERE numero=%s AND dealer_id=1", (nf,))
    assert D.prepara_ordine(db, did, {})["ok"] is False
    with pytest.raises(D.Errore):
        D.togli_riga(db, did, {"riga_id": r["riga_id"]})
    with pytest.raises(D.Errore):
        D.aggiungi_riga(db, did, {"lavoro_id": nf, "codice": "C1"})
    assert _q(db, did, "C1") == 0


def test_sim_10_olio_a_litri(db):
    """Olio sfuso a litri: scarichi decimali fino sotto scorta, ordine automatico della quantità giusta."""
    did = 1
    D.carica_ricambio(db, did, {"descrizione": "Olio 5W40 sfuso", "codice": "5W40", "quantita": "20", "scorta_min": "8,5", "costo": "5,10"})
    resto = 20.0
    for i, litri in enumerate(("4,3", "3,8", "0,5", "4,5")):
        D.aggiungi_riga(db, did, {"lavoro_id": _scheda(db, did, cliente=f"C{i}"), "codice": "5W40", "quantita": litri})
        resto = round(resto - D.num(litri), 2)
        assert _q(db, did, "5W40") == resto
    assert resto == 6.9
    o = D.prepara_ordine(db, did, {"sotto_scorta": True})
    assert o["righe"][0]["quantita"] == round(17 - 6.9, 2) and o["totale_stimato"] == round(10.1 * 5.1, 2)
    D.ordine_arrivato(db, did, {"ordine_id": o["ordine_id"]})
    assert _q(db, did, "5W40") == 17
    # un litro in più chiesto di quanti ce ne sono: da ordinare, lo scaffale resta com'è
    r = D.aggiungi_riga(db, did, {"lavoro_id": _scheda(db, did, cliente="Z"), "codice": "5W40", "quantita": "17,5"})
    assert r["da_ordinare"] and _q(db, did, "5W40") == 17
    _invarianti(db)


def test_sim_11_fornitore_unico_dalle_impostazioni(db):
    """Officina con un solo fornitore nelle impostazioni: ogni ordine va a lui, con il link pronto."""
    did = 1
    _fornitori(db, did, {"nome": "Autoricambi Bianchi", "telefono": "+39 02 7654321", "email": "ordini@bianchi.example"})
    n = _scheda(db, did)
    D.aggiungi_riga(db, did, {"lavoro_id": n, "descrizione": "Cinghia distribuzione", "codice": "CD1", "costo": 90})
    o = D.prepara_ordine(db, did, {})
    assert o["fornitore"] == "Autoricambi Bianchi"
    # bozza vecchia senza fornitore (prima delle impostazioni): all'invio prende l'unico fornitore
    db.execute("UPDATE studio_ordini SET fornitore=NULL WHERE id=%s", (o["ordine_id"],))
    out = D.invia_ordine(db, did, {"ordine_id": o["ordine_id"]})
    assert out["fornitore"] == "Autoricambi Bianchi" and out["whatsapp"].startswith("https://wa.me/39027654321")
    assert "attenzione" not in out


def test_sim_12_settimana_caotica(db):
    """Una settimana vera: carichi senza codice, scarichi, resi, ordini parziali, riga tolta, arrivi doppi; alla fine
    il conto dei pezzi torna: caricati − montati = sullo scaffale."""
    did = 1
    D.salva_impostazioni(db, did, {"fornitori": [{"nome": "Nord", "email": "n@nord.example"}]})
    D.carica_ricambio(db, did, {"descrizione": "Filtro abitacolo", "quantita": 3, "scorta_min": 4, "costo": 9})
    D.carica_ricambio(db, did, {"descrizione": "filtro abitacolo", "codice": "FA9", "quantita": 2})   # prende il codice
    assert _n(db, "SELECT count(*) AS n FROM studio_ricambi") == 1 and _q(db, did, "FA9") == 5
    caricati, montati = 5.0, 0.0
    schede = [_scheda(db, did, cliente=f"Cliente {i}", targa=f"SE{i}11CC") for i in range(5)]
    righe = []
    for n in schede:
        r = D.aggiungi_riga(db, did, {"lavoro_id": n, "codice": "FA9", "quantita": 2})
        righe.append(r)
        montati += 2 if r["dal_magazzino"] else 0
    assert _q(db, did, "FA9") == caricati - montati == 1
    # una scheda rende il filtro (cliente non lo vuole)
    D.togli_riga(db, did, {"riga_id": righe[0]["riga_id"]})
    montati -= 2
    # ordine dei mancanti (schede 3, 4, 5) + sotto scorta in un colpo solo: due bozze, nessun doppione
    o_sch = D.prepara_ordine(db, did, {})
    o_sco = D.prepara_ordine(db, did, {"sotto_scorta": True})
    assert sum(r["quantita"] for r in o_sch["righe"]) == 6 and o_sch["fornitore"] == o_sco["fornitore"] == "Nord"
    assert o_sco["righe"][0]["quantita"] == 8 - 3
    D.invia_ordine(db, did, {"ordine_id": o_sch["ordine_id"]})
    D.invia_ordine(db, did, {"ordine_id": o_sco["ordine_id"]})
    a = D.ordine_arrivato(db, did, {"ordine_id": o_sch["ordine_id"]})
    assert sorted(a["schede_sbloccate"]) == sorted(schede[2:])
    D.ordine_arrivato(db, did, {"ordine_id": o_sco["ordine_id"]})
    D.ordine_arrivato(db, did, {"ordine_id": o_sco["ordine_id"]})          # doppio tocco
    caricati += o_sco["righe"][0]["quantita"]
    assert _q(db, did, "FA9") == caricati - montati
    _invarianti(db)
