"""01/01: «arriverà un bonifico da Rossi da mille euro: quando arriva segnalo nella 207». Postgres vero dei test, banca finta."""
import pytest

from dealfinder.web import studio_conti as CO
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_incassi as I

U = {"id": 1}


@pytest.fixture
def db():
    from tests import pg_vero
    d = pg_vero.nuovo_db("incassi_prova")
    if d is None:
        pytest.skip("niente Postgres")
    d.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
    d.execute("INSERT INTO dealers (name) VALUES ('Prova'), ('Altro')")
    pg_vero.migra_studio(d)
    for m, p in (("207", 5500), ("208", 9000)):
        d.execute("INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, anno, km, prezzo) VALUES (1,'in_vendita','Peugeot',%s,2012,100000,%s)", (m, p))
    d.execute("INSERT INTO studio_conti_banca (dealer_id, nome, origine) VALUES (1,'Conto','file')")
    return d


def banca(db, *righe):
    """Quello che succede quando arrivano movimenti (collegamento o estratto conto)."""
    conto = dict(db.execute("SELECT * FROM studio_conti_banca LIMIT 1").fetchone())
    nuovi = CO.salva_movimenti(db, 1, conto, [{"data": CO._oggi(), "valuta": None, "importo": i, "controparte": c, "descrizione": t, "causale": None, "rif": f"{c}{i}{t}"} for i, c, t in righe], "csv")
    return CO.dopo_import(db, 1, nuovi, None)


def avvisi(db):
    return [r["titolo"] for r in db.execute("SELECT titolo FROM studio_avvisi WHERE tipo='conti' ORDER BY id").fetchall()]


def test_il_bonifico_atteso_si_segna_da_solo_nell_auto_giusta(db):
    r = I.pagamenti_auto(db, U, {"azione": "aspetta", "testo": "peugeot 207", "da": "Rossi", "importo": 1000})
    assert r["auto"] == "Peugeot 207 2012" and r["attesi"] == 1000 and "estratto conto" in r["nota"]
    banca(db, (-50, "Banca", "commissioni"), (1000, "ROSSI MARIO", "acconto auto"))
    r = I.pagamenti_auto(db, U, {"azione": "elenco", "testo": "207"})
    assert (r["incassati"], r["attesi"], r["manca"]) == (1000, 0, 4500) and avvisi(db) == ["Arrivati 1.000 € da Rossi"]
    assert I.pagamenti_auto(db, U, {"azione": "elenco", "testo": "208"})["incassati"] == 0
    m = db.execute("SELECT gestionale_auto_id, categoria FROM studio_conti_movimenti WHERE importo > 0").fetchone()
    assert m["gestionale_auto_id"] == 1 and m["categoria"] == "vendita_auto"
    assert next(x for x in D.stock(db, 1, {})["auto"] if x["id"] == 1)["pagato_dal_cliente"] == {"arrivati": 1000.0, "attesi": 0.0}


def test_dubbi_mai_segnati_da_soli(db):
    I.pagamenti_auto(db, U, {"azione": "aspetta", "testo": "207", "da": "Rossi", "importo": 1000})
    banca(db, (1000, "Bianchi Anna", "saldo"))                                # importo giusto, altra persona: niente
    assert avvisi(db) == [] and I.pagamenti_auto(db, U, {"azione": "elenco", "testo": "207"})["attesi"] == 1000
    banca(db, (900, "Rossi Mario", "acconto"))                                # persona giusta, importo diverso: si chiede
    r = I.pagamenti_auto(db, U, {"azione": "elenco", "testo": "207"})
    assert r["incassati"] == 0 and avvisi(db) == ["Arrivati 900 € da Rossi Mario"]
    r = I.pagamenti_auto(db, U, {"azione": "segna", "testo": "207", "pagamento_id": r["pagamenti"][0]["id"], "importo": 900})
    assert (r["incassati"], r["attesi"]) == (900, 0)


def test_due_auto_stesso_cliente_stesso_importo_si_chiede(db):
    for m in ("207", "208"):
        I.pagamenti_auto(db, U, {"azione": "aspetta", "testo": m, "da": "Rossi", "importo": 1000})
    banca(db, (1000, "Rossi Mario", "acconto"))
    assert all(I.pagamenti_auto(db, U, {"azione": "elenco", "testo": m})["incassati"] == 0 for m in ("207", "208")) and len(avvisi(db)) == 1


def test_arrivato_prima_contanti_togli_e_altro_salone(db):
    banca(db, (1000, "Rossi Mario", "acconto"))
    assert I.pagamenti_auto(db, U, {"azione": "aspetta", "testo": "207", "da": "Rossi", "importo": 1000})["gia_arrivato"] is True
    r = I.pagamenti_auto(db, U, {"azione": "segna", "testo": "207", "importo": 500, "da": "Rossi", "nota": "contanti"})
    assert r["incassati"] == 1500
    with pytest.raises(D.Errore):
        I.pagamenti_auto(db, {"id": 2}, {"azione": "togli", "pagamento_id": r["pagamenti"][0]["id"]})
    assert I.pagamenti_auto(db, U, {"azione": "togli", "pagamento_id": r["pagamenti"][1]["id"]})["incassati"] == 1000
    for a in ({"importo": 0, "da": "Rossi"}, {"importo": 100}):
        with pytest.raises(D.Errore):
            I.pagamenti_auto(db, U, {"azione": "aspetta", "testo": "207", **a})


def test_nomi_come_li_scrive_la_banca_rate_uguali_e_centesimi(db):
    for da, imp in (("Nicolò D'Angelo", 1000.50), ("Rossi S.r.l.", 700), ("Rossi S.r.l.", 700)):
        I.pagamenti_auto(db, U, {"azione": "aspetta", "testo": "207", "da": da, "importo": imp})
    banca(db, (1000.50, "D ANGELO NICOLO", "acconto"), (700, "ROSSI SRL", "rata 1"), (700, "ROSSI SRL", "rata 2"))
    r = I.pagamenti_auto(db, U, {"azione": "elenco", "testo": "207"})
    assert r["attesi"] == 0 and r["incassati"] == 2400.50 and len({x["da"] for x in r["pagamenti"]}) == 2
    I.pagamenti_auto(db, U, {"azione": "aspetta", "testo": "208", "da": "Mario Bianchi", "importo": 300})
    banca(db, (300, "BIANCHI M.", "saldo"))                                                        # nome scritto a metà: si chiede
    assert I.pagamenti_auto(db, U, {"azione": "elenco", "testo": "208"})["incassati"] == 0 and avvisi(db)[-1] == "Arrivati 300 € da BIANCHI M."


def test_auto_gia_venduta_estratto_due_volte_e_storno(db):
    db.execute("UPDATE gestionale_auto SET stato='venduta', venduta_il=now(), venduta_a=5000 WHERE modello='207'")
    assert I.pagamenti_auto(db, U, {"azione": "aspetta", "testo": "peugeot 207", "da": "Rossi", "importo": 1000})["manca"] == 5000
    for _ in range(2):
        banca(db, (1000, "ROSSI MARIO", "saldo"))
    assert I.pagamenti_auto(db, U, {"azione": "elenco", "testo": "207"})["incassati"] == 1000 and len(avvisi(db)) == 1
    banca(db, (-1000, "ROSSI MARIO", "storno bonifico"), (-1000, "Fornitore", "ricambi"))
    assert avvisi(db)[1:] == ["Usciti 1.000 € con il nome di Rossi"] and I.pagamenti_auto(db, U, {"azione": "elenco", "testo": "207"})["incassati"] == 1000
    with pytest.raises(D.Errore):
        I.pagamenti_auto(db, U, {"azione": "elenco", "testo": "ferrari"})


def test_scheda_dell_auto_costi_soldi_e_documenti_solo_del_suo_salone(db):
    """Toccando un'auto dello Stock: quello che ci ha segnato Jarvis, e mai l'auto di un altro salone."""
    from dealfinder.web import studio_api as SA
    db.execute("UPDATE gestionale_auto SET comprata_a=4000 WHERE id=1")
    I.pagamenti_auto(db, U, {"azione": "aspetta", "testo": "207", "da": "Rossi", "importo": 1000})
    r = SA._auto_stock(db, 1, {"id": 1})
    assert float(r["costi"]["acquisto"]) == 4000 and [(p["da"], p["stato"]) for p in r["soldi"]["pagamenti"]] == [("Rossi", "atteso")] and r["documenti"] == []
    with pytest.raises(D.Errore):
        SA._auto_stock(db, 2, {"id": 1})
