"""01/01: le regole dei tasti. Postgres vero dei test."""
import pytest

from dealfinder.web import studio_dati as D
from dealfinder.web import studio_regole as R


@pytest.fixture
def db():
    from tests import pg_vero
    d = pg_vero.nuovo_db("regole_prova")
    if d is None:
        pytest.skip("niente Postgres")
    d.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
    d.execute("INSERT INTO dealers (name) VALUES ('Prova'), ('Altro')")
    pg_vero.migra_studio(d)
    return d


def test_aggiunge_cambia_e_toglie(db):
    u = {"id": 1}
    r = R.regole_tasti(db, u, {"azione": "aggiungi", "tasto": "«€ Fattura»", "cosa": "Vai su Aruba e prepara la fattura, poi fammela controllare"})
    assert r["tasto"] == "€ Fattura" and r["al_posto"] is True
    R.regole_tasti(db, u, {"azione": "aggiungi", "tasto": "fattura", "cosa": "Vai su Aruba e basta", "al_posto": False})
    assert [(x["tasto"], x["al_posto"]) for x in R.elenco(db, 1)] == [("fattura", False)] and R.elenco(db, 2) == []
    with pytest.raises(D.Errore):
        R.regole_tasti(db, {"id": 2}, {"azione": "togli", "tasto": "Fattura"})
    assert R.regole_tasti(db, u, {"azione": "togli", "tasto": "FATTURA"})["regole"] == []


@pytest.mark.parametrize("a", [{"tasto": "Sì", "cosa": "fai altro"}, {"tasto": "Annulla", "cosa": "fai altro"}, {"tasto": "12", "cosa": "fai altro"}, {"tasto": "Fattura", "cosa": ""}])
def test_i_tasti_di_conferma_non_si_toccano(db, a):
    with pytest.raises(D.Errore):
        R.regole_tasti(db, {"id": 1}, {"azione": "aggiungi", **a})


def test_aruba_sta_nel_chrome_del_salone():
    from dealfinder.web import studio_browser as B
    assert B.scegli_braccio("scarica le fatture ricevute", "fatturazioneelettronica.aruba.it", cloud_ok=True)[0] == "estensione"
