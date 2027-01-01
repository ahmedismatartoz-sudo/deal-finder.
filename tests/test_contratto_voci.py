"""1/1/2027: le voci del contratto (garanzie a pagamento, messa su strada, passaggio...), il saldo diviso e il foglio degrado.
Postgres vero dei test, dati inventati, niente rete."""
from __future__ import annotations

import pytest

from dealfinder.web import carte_motore as MO
from dealfinder.web import contratto_voci as CV
from dealfinder.web import studio_carte as CA
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_squadra as SQ
from tests.test_caccia_carte import audi, carta, contenuto, db, db_q6, leggi_docx, leggi_pdf, rossi  # noqa: F401
from tests.test_studio_q6 import U1

LISTINO = [{"nome": "Messa su strada", "prezzo": 111, "sempre": True}, {"nome": "Garanzia 12 mesi PROVA", "prezzo": 210}, {"nome": "Garanzia 12 mesi", "prezzo": 220},
           {"nome": "Garanzia 24 mesi", "prezzo": 330}, {"nome": "Garanzia 36 mesi", "prezzo": 440}, {"nome": "Cambio automatico", "prezzo": 55}, {"nome": "4x4", "prezzo": 44}]


@pytest.fixture
def listino(db):  # noqa: F811
    db.execute("DELETE FROM studio_impostazioni")
    yield CV.t_voci(db, U1, {"azione": "aggiungi", "voci": LISTINO})
    db.execute("DELETE FROM studio_impostazioni")


def fai(db, audi, **k):  # noqa: F811
    return CA.contratto_auto(db, U1, {"tipo": "vendita", "id": audi, "cliente": "Mario Rossi", **k})


def clausola(db, out, chiave) -> str:  # noqa: F811
    return next((MO.testo_clausola(c) for c in carta(db, out)["doc"]["clausole"] if c["chiave"] == chiave), "")


def test_listino_si_detta_si_cambia_e_si_toglie(db, listino):  # noqa: F811
    x = CV.leggi(db, 1)["voci"]
    assert len(x) == 7 and x[0] == {"nome": "Messa su strada", "prezzo": 111.0, "sempre": True} and x[4]["mesi"] == 36
    CV.t_voci(db, U1, {"azione": "aggiungi", "voci": [{"nome": "garanzia 2 anni", "prezzo": "1.350"}]})
    CV.t_voci(db, U1, {"azione": "togli", "voci": [{"nome": "4X4"}]})
    x = {v["nome"]: v for v in CV.leggi(db, 1)["voci"]}
    assert x["Garanzia 24 mesi"]["prezzo"] == 1350 and "4x4" not in x and len(x) == 6
    with pytest.raises(D.Errore, match="manca il prezzo"):
        CV.t_voci(db, U1, {"azione": "aggiungi", "voci": [{"nome": "Minivoltura"}]})
    with pytest.raises(D.Errore, match="non c'è"):
        CV.t_voci(db, U1, {"azione": "togli", "voci": [{"nome": "Tettuccio"}]})
    assert CV.leggi(db, 2) == {"voci": [], "degrado": {}}                       # mai il listino di un altro salone


def test_totale_voci_saldo_diviso_e_passaggio_calcolato(db, audi, rossi, listino):  # noqa: F811
    out = fai(db, audi, voci=[{"nome": "garanzia 3 anni"}, {"nome": "passaggio di proprietà"}, {"nome": "minivoltura", "prezzo": 90}], sconto=500, caparra=1000,
              tipo_caparra="confirmatoria", finanziato=8000, finanziaria="Banca Prova", contanti=2000)
    dati = carta(db, out)["dati"]
    passaggio = dati["costo_passaggio"]
    tot = 20000 + 111 + 440 + passaggio + 90 - 500
    from dealfinder.web.carte_modelli import eur
    t = clausola(db, out, "prezzo")
    assert f"Totale pattuito: {eur(tot)}" in t and eur(tot - 9000) in t and f"{eur(tot - 11000)} con bonifico bancario e per € 2.000,00 in contanti" in t
    for x in ("Messa su strada: € 111,00", "Garanzia 36 mesi: € 440,00", "Minivoltura: € 90,00", "Sconto: – € 500,00", "finanziamento di Banca Prova"):
        assert x in t, x
    assert eur(tot) in out["frase"] and "modalità di pagamento" not in out["in_bianco"]
    assert "36 mesi dalla consegna" in clausola(db, out, "garanzia_piu") and "entro 24 mesi" in clausola(db, out, "garanzia")
    assert "già compresi nel totale" in clausola(db, out, "passaggio")
    assert "Totale pattuito" in leggi_pdf(contenuto(db, out))
    w = CA.correggi_documento(db, U1, {"file_id": out["file_id"], "formato": "word"})
    assert "Garanzia 36 mesi" in leggi_docx(contenuto(db, w)) and eur(tot) in leggi_docx(contenuto(db, w))


def test_una_sola_garanzia_e_mai_un_prezzo_inventato(db, audi, rossi, listino):  # noqa: F811
    out = fai(db, audi, garanzia_mesi=36)
    assert [v["nome"] for v in carta(db, out)["dati"]["voci"]] == ["Messa su strada", "Garanzia 36 mesi"] and carta(db, out)["dati"]["garanzia_mesi"] == 24
    out = CA.correggi_documento(db, U1, {"file_id": out["file_id"], "campi": {"voci": [{"nome": "Garanzia 12 mesi"}], "senza_voci": ["messa su strada"]}})
    assert carta(db, out)["dati"]["voci"] == [{"nome": "Garanzia 12 mesi", "prezzo": 220.0, "mesi": 12}] and "Prezzo e pagamento" in out["frase"]
    with pytest.raises(D.Errore, match="può essere più di una voce"):
        fai(db, audi, voci=["garanzia 12"])
    with pytest.raises(D.Errore, match="quanto costa «Tettuccio»"):
        fai(db, audi, voci=["Tettuccio"])
    with pytest.raises(D.Errore, match="24 mesi"):
        fai(db, audi, garanzia_mesi=60)


def test_senza_voci_fisse_e_prezzo_detto_vince(db, audi, rossi, listino):  # noqa: F811
    out = fai(db, audi, senza_voci=["messa su strada"])
    assert "voci" not in carta(db, out)["dati"] and "Il prezzo complessivo è di € 20.000,00" in clausola(db, out, "prezzo")
    out = fai(db, audi, voci=[{"nome": "messa su strada", "prezzo": 50}])
    assert carta(db, out)["dati"]["voci"] == [{"nome": "Messa su strada", "prezzo": 50.0}] and "111" not in out["frase"]


def test_cambio_automatico_e_4x4_si_dicono_e_basta(db, audi, rossi, listino):  # noqa: F811
    db.execute("UPDATE gestionale_auto SET cambio='automatico', versione='40 TDI quattro' WHERE id=%s", (audi,))
    out = fai(db, audi)
    assert "«Cambio automatico» da € 55,00 non l'ho messa" in out["frase"] and "«4x4» da € 44,00" in out["frase"] and len(carta(db, out)["dati"]["voci"]) == 1


@pytest.mark.parametrize("campi, frase", [
    ({"contanti": 5000}, "in contanti non si può"), ({"pagamento": "contanti", "prezzo": 4950}, "in contanti non si può"),
    ({"contanti": 1000, "bonifico": 1000}, "non tornano"), ({"finanziato": 30000}, "superano il totale"), ({"sconto": 30000}, "sconto è più alto"),
    ({"degrado": True}, "regola del degrado")])
def test_conti_che_non_tornano(db, audi, rossi, listino, campi, frase):  # noqa: F811
    with pytest.raises(D.Errore, match=frase):
        fai(db, audi, **campi)


def test_correggendo_il_prezzo_il_bonifico_segue(db, audi, rossi, listino):  # noqa: F811
    out = fai(db, audi, contanti=1000)
    assert "€ 19.111,00 con bonifico" in clausola(db, out, "prezzo")
    out = CA.correggi_documento(db, U1, {"file_id": out["file_id"], "campi": {"prezzo": 15000}})
    assert "€ 14.111,00 con bonifico" in clausola(db, out, "prezzo") and "€ 15.111,00" in clausola(db, out, "prezzo")


def test_foglio_degrado_prima_in_bianco_poi_calcolato(db, audi, rossi, listino):  # noqa: F811
    CV.t_voci(db, U1, {"degrado": {"perc_km": 2, "ogni_km": 10000, "perc_mese": 1.5, "condizioni": "Testo di prova del salone."}})
    out = fai(db, audi, listino_nuovo=50000, data="2027-01-10")
    t = clausola(db, out, "degrado")
    assert "2% ogni 10.000 km" in t and "1,5% per ogni mese" in t and "× 100: 60%" in t and "Degrado totale: ________" in t and "Testo di prova del salone." in t
    assert "foglio degrado vettura" in leggi_pdf(contenuto(db, out)).split("approvare specificamente")[1]
    out = CA.correggi_documento(db, U1, {"file_id": out["file_id"], "campi": {"data_guasto": "2027-04-09", "km_guasto": 137000}})
    t = clausola(db, out, "degrado")                                            # 2 mesi interi, 25.000 km = 2 scaglioni
    assert "(2 mesi interi): 3%" in t and "(25.000 km percorsi): 4%" in t and "Degrado totale: 67%" in t
    for campi, frase in (({"km_guasto": 1000}, "meno di quelli"), ({"data_guasto": "2026-12-01"}, "prima del contratto")):
        with pytest.raises(D.Errore, match=frase):
            CA.correggi_documento(db, U1, {"file_id": out["file_id"], "campi": campi})
    assert not clausola(db, CA.correggi_documento(db, U1, {"file_id": out["file_id"], "campi": {"degrado": False}}), "degrado")


def test_degrado_senza_listino_nuovo_o_condizioni_lo_dice_e_non_supera_cento(db, audi, rossi, listino):  # noqa: F811
    CV.t_voci(db, U1, {"degrado": {"perc_mese": 50}})
    out = fai(db, audi, data="2027-01-01", data_guasto="2027-12-01")
    assert {"prezzo di listino da nuovo", "condizioni del foglio degrado"} <= set(out["in_bianco"])
    out = CA.correggi_documento(db, U1, {"file_id": out["file_id"], "campi": {"listino_nuovo": 40000}})
    assert "Degrado totale: 100%" in clausola(db, out, "degrado")


def test_il_listino_lo_cambia_solo_chi_puo_toccare_i_prezzi():
    assert "voci_contratto" not in SQ.STRUMENTI_DI["segreteria"] and "voci_contratto" in SQ.IN_PIU["prezzi"] and "contratto_auto" in SQ.STRUMENTI_DI["segreteria"]
    from dealfinder.web import studio_moduli as M
    assert any("voci_contratto" in (s[0] if isinstance(s, tuple) else s.get("name")) for s in M.strumenti()) and M.gestori()["voci_contratto"] is CV.t_voci
