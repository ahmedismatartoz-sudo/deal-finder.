"""cell_annunci (dealfinder/pipeline/cell_annunci.py): cellulari dei saloni dal testo degli annunci già nel database.
Funzioni pure e, con tests/pg_scheda.py, l'SQL vero su un Postgres di prova (numeri finti)."""
import json
import logging
import os
import re
import sys

from dealfinder.pipeline import cell_annunci as CA
from dealfinder.pipeline import coda_lavori as CL

# numeri finti (prefissi validi, cifre di prova)
PRIV, COMUNE_5, LOCONTE, NOTO, NUOVO, AS_F, AS_G = ("3471110001", "3471110002", "3471110003", "3471110004",
                                                     "3471110005", "3471110006", "3471110007")


def _fmt(c):
    return f"{c[:3]} {c[3:6]} {c[6:]}"


def test_estrazione_ed_esclusi():
    assert CA.cellulari("Golf 2019", f"per info Marco {_fmt(NUOVO)}, ufficio 02 1234567, P.IVA 01234567890") == [NUOVO]
    assert CA.cellulari("", "km 123456 prezzo 12.500") == []
    for n in ("Loconte Auto", "Officine Mulino", "cosvalauto", "autoeautovarese", "srauto", "GT Automobili",
              "Privacar", "Vroom"):
        assert CA.escluso(n), n
    assert not CA.escluso("Brianza Motors", "Fiat Panda ottime condizioni")
    assert CA.cell_da_testo(json.dumps({"cellulare": "+39 " + _fmt(NOTO), "fisso": "021234567"})) == {NOTO}


def test_voce_nella_coda_lunga(monkeypatch):
    v = "cell_annunci:2911"
    assert CL._prefisso(v) == "cell_annunci:" and CL.lungo(v) and CL.mancano(v, {}) == []
    assert CL.durata_prevista(v, {}) == 60
    monkeypatch.setenv("LAVORI_NEL_CRON", "lunghi")
    assert CL.spostabile(v)
    chiamate = []
    monkeypatch.setattr(CL, "_lungo", lambda chiave, nome, fn: chiamate.append((chiave, nome)) or True)
    assert CL.esegui("cell_annunci:29/11 prova") is True
    assert chiamate == [("cell_annunci:2911prova", "CELL_ANNUNCI")]


def _ann(i, source, testo, city="Monza", prov="MB", seller="commerciante", status="attivo", visto="now()", sid=None):
    return (i, source, sid or f"x{i}", f"https://esempio.invalid/{i}", "Auto", testo, city, prov, seller, status, visto)


def test_sql_vero_privati_numero_condiviso_esclusi_nuovi():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import pg_scheda as P
    conn = P.nuovo_db("cell_annunci")
    if conn is None:
        return
    P.migra(conn, "030_commercianti_as24.sql", "032_lead_consegne.sql")
    from dealfinder.pipeline import lead_maps as LM, lead_tutti as LT, raccolta_contatti as RC
    for s in (LM.SQL, LT.SQL_TAB, RC.SQL):
        for q in s.split(";"):
            if q.strip():
                conn.execute(q)
    conn.execute("CREATE TABLE listings (id BIGINT PRIMARY KEY, source TEXT, source_id TEXT, url TEXT, title TEXT, "
                 "description TEXT, city TEXT, province TEXT, seller_type TEXT, status TEXT, last_seen_at TIMESTAMPTZ)")
    comuni = [("Sesto San Giovanni", "MI"), ("Cinisello Balsamo", "MI"), ("Rho", "MI"), ("Legnano", "MI"), ("Lodi", "LO")]
    righe = [
        _ann(1, "subito", f"privato vende, chiamare {_fmt(PRIV)}", seller="privato"),               # mai privati
        *[_ann(10 + k, "subito", f"finanziamenti {_fmt(COMUNE_5)}", city=c, prov=p) for k, (c, p) in enumerate(comuni)],
        _ann(20, "autoscout24", f"Loconte, info {_fmt(LOCONTE)}", seller="commerciante", sid="a20"),
        _ann(21, "subito", f"chiama {_fmt(LOCONTE)}", city="Como", prov="CO"),     # numero di Loconte altrove: fuori
        _ann(30, "subito", f"per info Marco {_fmt(NOTO)} oppure Luca {_fmt(NUOVO)}", city="Lecco", prov="LC"),
        _ann(31, "subito", f"Luca {_fmt(NUOVO)}", city="Lecco", prov="LC"),          # stesso salone (cellulare comune)
        _ann(40, "autoscout24", f"venditore {_fmt(AS_F)}", seller="sconosciuto", sid="a40"),  # id venditore noto
        _ann(41, "autoscout24", f"chiedere di Anna {_fmt(AS_G)}", sid="a41"),
        _ann(50, "subito", f"info {_fmt(NUOVO)}", city="Roma", prov="RM"),                       # fuori zona
        _ann(51, "subito", "senza numero", city="Monza", prov="MB", status="scomparso", visto="now() - interval '120 days'"),
        _ann(52, "subito", f"vecchio {_fmt(AS_G)}", city="Bergamo", prov="BG", status="scomparso",
             visto="now() - interval '120 days'"),                                                  # oltre 90 giorni
    ]
    for r in righe:
        vals = ", ".join(P._lit(x) for x in r[:-1]) + ", " + r[-1]
        conn.execute(f"INSERT INTO listings VALUES ({vals})")
    conn.execute("INSERT INTO commercianti_as24 (seller_id, nome) VALUES ('S20', 'Loconte Auto srl'), ('S40', 'Auto Brianza')")
    conn.execute("INSERT INTO commercianti_as24_annunci (seller_id, listing_id, prov) VALUES ('S20', 'a20', 'MB'), "
                 "('S40', 'a40', 'MB'), ('S40', 'a41', 'MB')")
    conn.execute("INSERT INTO lead_tutti_dealer (chiave, nome, comune, prov, cell) VALUES ('k1', 'X', 'Lecco', 'LC', %s)",
                 (["+39" + NOTO],))
    conn.execute("INSERT INTO lead_consegne (tipo, dati) VALUES ('RNUM', %s), ('CELL_ANN', %s)",
                 (json.dumps({"cellulare": "+39 " + _fmt(AS_G)}), json.dumps({"etichetta": "t1", "vecchia": True})))

    class A(CA.Archivio):
        def _c(self):
            return conn
    msgs = []

    class H(logging.Handler):
        def emit(self, rec):
            msgs.append(rec.getMessage())
    h = H(level=logging.WARNING)
    logging.getLogger("lead").addHandler(h)
    try:
        esito = CA.lavoro("t1", archivio=A(), pausa=0)
    finally:
        logging.getLogger("lead").removeHandler(h)
    out = [r for r in A()._c().execute("SELECT dati FROM lead_consegne WHERE tipo = 'CELL_ANN'").fetchall()]
    out = [r["dati"] if isinstance(r["dati"], dict) else json.loads(r["dati"]) for r in out]
    assert all(r.get("etichetta") == "t1" and not r.get("vecchia") for r in out)       # riscritte, non aggiunte
    tutti = " ".join(f"{r['cellulare']} {r['altri_cellulari']}" for r in out)
    assert PRIV not in tutti                       # privato ignorato
    assert COMUNE_5 not in tutti                   # numero su 5 saloni: scartato
    assert LOCONTE not in tutti                    # Loconte escluso (anche il suo numero in un altro annuncio)
    per = {r["comune"]: r for r in out}
    assert set(per) == {"Lecco", "Monza"}, per
    lecco = per["Lecco"]
    assert lecco["annunci"] == 2 and lecco["nuovo"] is True and lecco["cellulare"] == "+39" + NUOVO
    assert lecco["altri_cellulari"] == "+39" + NOTO and lecco["cellulari_nuovi"] == "+39" + NUOVO   # NOTO già noto
    monza = per["Monza"]
    assert monza["nome"] == "Auto Brianza" and monza["seller_id_autoscout"] == "S40" and monza["annunci"] == 2
    assert monza["cellulari_nuovi"] == "+39" + AS_F and monza["nuovo"] is True          # AS_G già in RNUM
    assert esito["saloni"] == 2 and esito["saloni_nuovi"] == 2 and esito["numeri_su_tanti_saloni"] == 1
    assert esito["annunci_esclusi"] == 1 and esito.get("fuori_raggio", 0) == 0 and esito.get("privati_scartati", 0) == 0
    assert esito["per_provincia"]["LC"]["saloni"] == 1
    # nei log solo conteggi: nessun numero di telefono
    testo_log = " ".join(msgs)
    assert "CELL_ANNUNCI {" in testo_log
    for c in (PRIV, COMUNE_5, LOCONTE, NOTO, NUOVO, AS_F, AS_G):
        assert c not in re.sub(r"\D", "", testo_log)


def test_numero_su_tre_saloni_resta():
    R = CA.Raccolta()
    for k, c in enumerate(("Sesto San Giovanni", "Rho", "Legnano")):
        R.aggiungi({"source": "subito", "title": "", "descr": f"info {_fmt(NUOVO)}", "city": c, "province": "MI",
                    "seller_type": "commerciante", "url": f"u{k}"})
    righe = R.saloni(set(), "x")
    assert len(righe) == 1 and righe[0]["annunci"] == 3 and righe[0]["cellulare"] == "+39" + NUOVO
