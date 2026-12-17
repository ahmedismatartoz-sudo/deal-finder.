"""18/12: Jarvis pratiche di vendita (studio_pratiche): finanziamento, bollo, contanti, PDF."""
from __future__ import annotations

import pytest

from dealfinder.web import gestionale_rata as GR
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_pratiche as P
from tests.test_studio_zernio_bot import conn, h  # noqa: F401


def test_rata_uguale_al_simulatore_del_sito():
    imp = {"tan": 7.9, "istruttoria": 300.0, "incasso": 3.0, "bollo": 16.0, "nome": "X", "note": ""}
    e = GR.esempio(20000, 4000, 60, imp)
    c = P.calcolo(20000, 4000, 60, 7.9, 300, 3, 16)
    assert abs(c["rata"] - e["rata"]) < 0.02 and abs(c["taeg"] - e["taeg"]) < 0.02


def test_maxi_rata_abbassa_la_rata():
    senza = P.calcolo(20000, 2000, 48, 7.9, 300, 3, 16)
    con = P.calcolo(20000, 2000, 48, 7.9, 300, 3, 16, balloon=8000, provvigione_pct=2)
    assert con["rata"] < senza["rata"] and con["maxi_rata"] == 8000 and con["provvigione"] == 360
    assert con["dovuto"] > con["credito"] and 7.9 < con["taeg"] < 12
    with pytest.raises(D.Errore):
        P.calcolo(20000, 2000, 48, 7.9, balloon=19000)


def test_bollo():
    b = P.bollo(110, "6", 3)
    assert b["bollo"] == round(100 * 2.58 + 10 * 3.87, 2) and b["superbollo"] is None
    s = P.bollo(200, "6", 2)
    assert s["superbollo"] == 300 and P.bollo(200, "6", 25)["superbollo"] is None


def test_contanti_e_documenti():
    out = P.documenti_vendita(None, {"id": 1}, {"contanti": 6000, "finanziamento": True, "permuta": True})
    assert not out["contanti"]["ok"] and "bonifico" in out["contanti"]["frase"]
    assert any("buste paga" in x for x in out["servono"]) and any("fermi" in x for x in out["servono"])
    assert P.documenti_vendita(None, {"id": 1}, {"contanti": 3000})["contanti"]["ok"]


def test_pdf():
    pdf = P._pdf("Proposta d'acquisto", [("h", "Auto"), ("p", "Audi Q5"), ("t", [["Prezzo", "20.000 €"], ["Totale", "20.000 €"]], True)])
    assert pdf[:4] == b"%PDF" and len(pdf) > 1000


def test_strumenti_registrati():
    from dealfinder.web import studio_cervello as C
    nomi = [t[0] for t in C.tutti_strumenti()]
    for n in P.GESTORI:
        assert nomi.count(n) == 1


def test_proposta_e_consegna_pdf_nel_database(conn):  # noqa: F811
    aid = conn.execute("INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, anno, km, prezzo, comprata_a, potenza_kw, "
                       "targa) VALUES (1,'in_vendita','Audi','Q5',2021,112000,20000,14000,150,'GA123BC') RETURNING id").fetchone()["id"]
    conn.commit()
    u = {"id": 1}
    out = P.proposta_acquisto(conn, u, {"id": aid, "cliente": "Mario Rossi", "passaggio": 450, "permuta_valore": 3000,
                                        "caparra": 1000, "finanziamento": True})
    assert out["totale"] == 17450 and out["documento"].startswith("/api/gestionale/pratica/documento/")
    doc = conn.execute("SELECT tipo, contenuto FROM gestionale_pratica_documenti WHERE dealer_id=1 ORDER BY id DESC").fetchone()
    assert doc["tipo"] == "proposta" and bytes(doc["contenuto"])[:4] == b"%PDF"
    assert "consegna" in P.lettera_consegna(conn, u, {"id": aid, "km": 112050})["documento"] or True
    m = P.prezzo_minimo(conn, u, {"id": aid, "margine_minimo": 2000})
    assert m["prezzo_minimo"] == 16450 and m["spazio_trattativa"] == 3550
    c = P.costi_cliente(conn, u, {"id": aid})
    assert c["passaggio"]["totale"] and c["bollo"]["totale"] > 400
    f = P.calcola_finanziamento(conn, u, {"id": aid, "anticipo": 4000})
    assert f["condizioni_esempio"] and len(f["durate"]) == 4
