"""leadmaps_fitto (dealfinder/pipeline/lead_maps_fitto.py): Google Maps fitto entro 50 km da Sesto. Apify finto
(nessuna rete), archivio finto in memoria; l'SQL vero (lead_maps + ripresa + raccolta_contatti) su Postgres con
tests/pg_scheda.py."""
import json
import logging
import os
import sys
import types

if "httpx" not in sys.modules:                 # lead_maps importa httpx: qui nessuna chiamata vera
    try:
        import httpx  # noqa: F401
    except ImportError:
        sys.modules["httpx"] = types.ModuleType("httpx")

from dealfinder.pipeline import coda_lavori as CL
from dealfinder.pipeline import lead_maps_fitto as F

# comuni finti con coordinate vere: due vicini, uno a 30-50 km, uno oltre 50 km, Milano (che si salta: ci sono i NIL)
COMUNI = [["Cologno Monzese", "MI", 45.529, 9.278], ["Monza", "MB", 45.584, 9.274], ["Lodi", "LO", 45.314, 9.503],
          ["Varese", "VA", 45.817, 8.825], ["Milano", "MI", 45.464, 9.190], ["Pavia", "PV", 45.185, 9.155],
          ["Voghera", "PV", 44.993, 9.009]]


class FintoArchivio:
    def __init__(self):
        self.mappa, self.fatte_, self.giri_, self.preparato = {}, set(), {}, 0

    def prepara(self):
        self.preparato += 1

    def fatte(self):
        return set(self.fatte_)

    def giri(self, et):
        return dict(self.giri_.get(et, {"letti": 0, "ricerche": 0, "nuovi": 0}))

    def salva(self, et, ricerca, trovati, righe):
        ins = []
        for t in righe:
            if t[0] not in self.mappa:
                self.mappa[t[0]] = t
                ins.append(t)
        self.fatte_.add(ricerca)
        g = self.giri_.setdefault(et, {"letti": 0, "ricerche": 0, "nuovi": 0})
        g["letti"] += trovati
        g["ricerche"] += 1
        g["nuovi"] += len(ins)
        return ins


class FintoApify:
    """Per ogni ricerca `quanti` posti diversi (un cellulare, un fisso, uno senza telefono, a turno)."""

    def __init__(self, extra=None):
        self.chieste, self.extra = [], extra or {}

    def __call__(self, ricerca, quanti):
        self.chieste.append((ricerca, quanti))
        if ricerca in self.extra:
            return self.extra[ricerca]
        out = []
        for i in range(quanti):
            tel = ["+39 347 123 45%02d" % i, "+39 02 1234 56%02d" % i, None][i % 3]
            out.append({"placeId": f"{ricerca}#{i}", "title": f"Salone {i}", "address": "Via Roma 1, 20099 Sesto San Giovanni MI",
                        "phone": tel, "website": f"https://salone{i}-esempio.it" if i % 2 == 0 else None,
                        "categoryName": "Concessionaria auto", "city": "Sesto San Giovanni"})
        return out


def _ricerche():
    return F.ricerche(comuni=COMUNI)


def test_ordine_per_distanza_e_fasce():
    r = _ricerche()
    testi = [x["ricerca"] for x in r]
    assert all(x["km"] <= 50 for x in r)
    assert not any("Voghera" in t for t in testi)                 # oltre 50 km
    assert not any(t.endswith(" Milano MI") for t in testi)        # Milano si cerca per quartiere
    assert not any("Parco Nord" in t or "Parco Sempione" in t for t in testi)   # NIL solo parco
    assert "autosalone Milano Bicocca" in testi and "car dealer Milano Duomo" in testi
    # prima tutto entro 30 km, poi 30-50
    km = [x["km"] for x in r]
    primo_lontano = next(i for i, k in enumerate(km) if k > 30)
    assert all(k <= 30 for k in km[:primo_lontano]) and all(k > 30 for k in km[primo_lontano:])
    # in ogni fascia una parola alla volta, dal più vicino
    vicini = r[:primo_lontano]
    assert vicini[0]["ricerca"] == "autosalone Cologno Monzese MI" or vicini[0]["ricerca"].startswith("autosalone Milano")
    for p in F.PAROLE_FITTO:
        blocco = [x["km"] for x in vicini if x["ricerca"].startswith(p + " ") and
                  not any(x["ricerca"].startswith(q + " ") for q in F.PAROLE_FITTO if q != p and len(q) > len(p))]
        assert blocco == sorted(blocco), p
    assert vicini[0]["ricerca"].startswith("autosalone") and vicini[-1]["ricerca"].startswith("car dealer")
    assert {x["ricerca"] for x in r[primo_lontano:]} >= {"autosalone Lodi LO", "auto km 0 Varese VA", "vendita auto Pavia PV"}
    # quartieri di Milano 30 posti, comuni 20
    assert next(x for x in r if "Bicocca" in x["ricerca"])["quanti"] == 30
    assert next(x for x in r if x["ricerca"].endswith(" Monza MB"))["quanti"] == 20
    assert len(F.NIL_MILANO) == 88


def test_tabella_vera_dei_comuni():
    L = F.luoghi()
    nomi = {x["nome"] for x in L}
    assert {"Sesto San Giovanni", "Cinisello Balsamo", "Monza", "Cologno Monzese", "Lodi", "Bergamo", "Como", "Pavia",
            "Varese", "Novara", "Lecco"} <= nomi
    assert "Voghera" not in nomi and "Milano" not in nomi
    assert L[0]["nome"] == "Sesto San Giovanni" and L[0]["km"] == 0
    assert 300 < sum(1 for x in L if x["km"] <= 30) < 600


def test_giro_tetto_e_conteggi_solo_numeri():
    a, ap = FintoArchivio(), FintoApify()
    log = logging.getLogger("lead")
    righe = []
    h = logging.Handler()
    h.emit = lambda rec: righe.append(rec.getMessage())
    log.addHandler(h)
    try:
        st = F.lavoro("t1", massimo=50, per_ricerca=20, archivio=a, cerca=ap, comuni=COMUNI, pausa=0)
    finally:
        log.removeHandler(h)
    assert [q for _, q in ap.chieste] == [30, 20] or [q for _, q in ap.chieste] == [20, 20, 10]
    assert st["letti"] == 50 and st["motivo"] == "tetto" and not st["da_riprendere"]
    assert st["nuovi"] == 50 and st["con_cellulare"] + st["solo_fisso"] + st["senza_telefono"] == 50
    assert st["con_cellulare"] > 0 and st["solo_fisso"] > 0 and st["con_sito"] > 0
    assert sum(st["per_fascia_km"].values()) == 50 and set(st["per_fascia_km"]) <= {"0-10", "10-20", "20-30"}
    assert st["costo_stimato_usd"] == round(50 / 1000 * F.PREZZO_1000_POSTI_USD + st["ricerche"] * F.PREZZO_AVVIO_USD, 2)
    fine = [x for x in righe if x.startswith("LEADMAPS_FITTO {")]
    assert len(fine) == 1 and json.loads(fine[0].split(" ", 1)[1])["nuovi"] == 50
    tutto = " ".join(righe)
    assert "Salone" not in tutto and "347" not in tutto and "esempio.it" not in tutto
    # il cellulare e il sito si salvano come in lead_maps
    t = next(iter(a.mappa.values()))
    assert t[6].startswith("+39 347") and t[7] is True and t[8].startswith("https://") and t[5] == "MI"


def test_ripresa_e_tetto_su_piu_notti():
    a = FintoArchivio()
    gia = _ricerche()[0]["ricerca"]
    a.fatte_.add(gia)                                   # fatta da un giro precedente (anche dal cron "leadmaps")
    ap = FintoApify()
    st = F.lavoro("t2", massimo=60, per_ricerca=20, archivio=a, cerca=ap, comuni=COMUNI, pausa=0)
    assert gia not in [r for r, _ in ap.chieste] and st["gia_fatte"] == 1
    assert st["letti_totali"] == 60
    # la notte dopo con lo stesso tetto non legge più nulla
    ap2 = FintoApify()
    st2 = F.lavoro("t2", massimo=60, archivio=a, cerca=ap2, comuni=COMUNI, pausa=0)
    assert ap2.chieste == [] and st2["motivo"] == "tetto" and st2["letti_prima"] == 60
    # tetto più alto: riprende dalla ricerca dopo l'ultima fatta, senza ripeterne nessuna
    ap3 = FintoApify()
    F.lavoro("t2", massimo=100, archivio=a, cerca=ap3, comuni=COMUNI, pausa=0)
    fatte_prima = {r for r, _ in ap.chieste}
    assert ap3.chieste and not ({r for r, _ in ap3.chieste} & fatte_prima)
    ordine = [x["ricerca"] for x in _ricerche() if x["ricerca"] != gia]
    assert [r for r, _ in ap.chieste + ap3.chieste] == ordine[:len(ap.chieste) + len(ap3.chieste)]
    # tempo finito: da riprendere
    st4 = F.lavoro("t3", massimo=10 ** 6, archivio=a, cerca=FintoApify(), comuni=COMUNI, ore=0, pausa=0)
    assert st4["motivo"] == "tempo" and st4["da_riprendere"]


def test_filtri_categoria_ed_esclusi():
    def posto(i, nome, cat, sito=None, chiuso=False):
        return {"placeId": f"x{i}", "title": nome, "categoryName": cat, "website": sito, "phone": "+39 333 000 00%02d" % i,
                "address": "Via X 1, 20900 Monza MB", "permanentlyClosed": chiuso}
    posti = [
        posto(1, "Autosalone Uno", "Concessionaria auto"),
        posto(2, "Usato Due", "Rivenditore di auto usate"),
        posto(3, "Officina e vendita", "Officina meccanica", None) | {"categories": ["Concessionaria auto"]},
        posto(4, "Noleggio Tre", "Autonoleggio"),
        posto(5, "Officina Pura", "Officina meccanica"),
        posto(6, "Ricambi Quattro", "Negozio di ricambi auto"),
        posto(7, "Moto Cinque", "Concessionaria moto"),
        posto(8, "Camper Sei", "Concessionaria di camper"),
        posto(9, "Demolizioni Sette", "Autodemolizione"),
        posto(10, "Carrozzeria Otto", "Carrozzeria"),
        posto(11, "Loconte Auto", "Concessionaria auto"),
        posto(12, "OFFICINE MULINO srl", "Concessionaria auto"),
        posto(13, "Salone X", "Concessionaria auto", "https://www.cosvalauto.it/"),
        posto(14, "Auto e Auto Varese", "Concessionaria auto"),
        posto(15, "SR Auto", "Concessionaria auto"),
        posto(16, "GT Automobili", "Rivenditore di auto usate"),
        posto(17, "Privacar Milano", "Concessionaria auto"),
        posto(18, "Vroom", "Concessionaria auto"),
        posto(19, "Chiuso", "Concessionaria auto", chiuso=True),
        posto(20, "Car Dealer Nove", "Car dealer"),
    ]
    ricerca = _ricerche()[0]["ricerca"]
    a = FintoArchivio()
    st = F.lavoro("t4", massimo=len(posti), archivio=a, cerca=FintoApify({ricerca: posti}), comuni=COMUNI, pausa=0)
    tenuti = sorted(t[1] for t in a.mappa.values())
    assert tenuti == ["Autosalone Uno", "Car Dealer Nove", "Officina e vendita", "Usato Due"], tenuti
    assert st["esclusi"] == 8 and st["scartati_categoria"] == 7 and st["chiusi"] == 1
    assert st["con_cellulare"] == 4 and st["solo_fisso"] == 0


def test_voce_della_coda(monkeypatch):
    v = "leadmaps_fitto:2911:3000"
    assert CL.lungo(v) and CL.mancano(v, {"APIFY_TOKEN": "x"}) == [] and CL.mancano(v, {}) == ["APIFY_TOKEN"]
    assert CL.durata_prevista(v, {}) == F.ORE_GIRO * 60 + 15
    monkeypatch.setenv("LAVORI_NEL_CRON", "lunghi")
    assert CL.spostabile(v)
    assert F.leggi_voce(v) == ("2911", 3000, 20)
    assert F.leggi_voce("leadmaps_fitto:sesto") == ("sesto", 1000, 20)
    assert F.leggi_voce("leadmaps_fitto:a b!:5000:15") == ("ab", 5000, 15)
    from dealfinder.pipeline import ciclo as C
    stato, chiamate = [], []

    class Lav:
        def fatto(self, s=None):
            stato.append("fatto")

        def rimanda(self, s=None):
            stato.append("rimandato")

        def fallito(self, e):
            stato.append("fallito")
    monkeypatch.setattr(C, "inizia", lambda job, tentativi_max=3: (chiamate.append(job), Lav())[1])
    monkeypatch.setattr(F, "lavoro", lambda et, m, pr: (chiamate.append((et, m, pr)),
                                                        {"motivo": "tempo", "da_riprendere": True, "letti": 5})[1])
    assert CL.esegui(v) is False and stato == ["rimandato"] and chiamate == ["leadmaps_fitto:2911", ("2911", 3000, 20)]
    monkeypatch.setattr(F, "lavoro", lambda et, m, pr: {"motivo": "tetto", "letti": 3000})
    assert CL.esegui(v) is True and stato[-1] == "fatto"
    monkeypatch.setattr(F, "lavoro", lambda et, m, pr: {"motivo": "apify:credito Apify finito (402)"})
    assert CL.esegui(v) is False and stato[-1] == "fallito"
    monkeypatch.setattr(C, "inizia", lambda job, tentativi_max=3: None)
    assert CL.esegui(v) is None


def test_apify_che_rifiuta_ferma_il_giro():
    chieste = []

    def cerca(r, q):
        chieste.append(r)
        if len(chieste) == 2:
            raise ValueError("rete")                   # errore di una ricerca: si salta e NON si segna fatta
        if len(chieste) == 4:
            raise F.Fermo("credito Apify finito (402)")
        return []
    a = FintoArchivio()
    st = F.lavoro("t5", massimo=1000, archivio=a, cerca=cerca, comuni=COMUNI, pausa=0)
    assert st["motivo"].startswith("apify:") and st["errori"] == 1 and st["ricerche"] == 2
    assert chieste[1] not in a.fatte_ and chieste[3] not in a.fatte_


def test_sql_vero_lead_maps_ripresa_e_raccolta_contatti():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import pg_scheda as P
    conn = P.nuovo_db("leadmaps_fitto")
    if conn is None:
        return
    P.migra(conn, "030_commercianti_as24.sql", "032_lead_consegne.sql")
    from dealfinder.pipeline import lead_email as LE, lead_tutti as LT, raccolta_contatti as RC
    for s in (LE.SQL, LT.SQL_TAB):
        for q in s.split(";"):
            if q.strip():
                conn.execute(q)

    class A(F.Archivio):
        def _c(self):
            return conn
    a = A()
    posti = [{"placeId": "pA", "title": "Salone A", "address": "Via Uno 1, Cologno", "phone": "347 111 2222",
              "website": "https://www.salonea-esempio.it/", "categoryName": "Concessionaria auto", "state": "Lombardia"},
             {"placeId": "pB", "title": "Salone B", "address": "Via Due 2, 20093 Cologno Monzese MI", "phone": "02 1234567",
              "categoryName": "Rivenditore di auto usate"}]
    ap = FintoApify({r["ricerca"]: posti for r in _ricerche()[:2]})
    st = F.lavoro("pg1", massimo=4, archivio=a, cerca=ap, comuni=COMUNI, pausa=0)
    assert st["ricerche"] == 2 and st["letti"] == 4 and st["nuovi"] == 2       # la seconda ricerca ridà gli stessi
    assert st["con_cellulare"] == 1 and st["solo_fisso"] == 1 and st["con_sito"] == 1
    r = conn.execute("SELECT place_id, prov, cell, sito FROM lead_maps ORDER BY place_id").fetchall()
    assert [(x["place_id"], x["prov"], x["cell"]) for x in r] == [("pA", "MI", True), ("pB", "MI", False)]
    assert a.giri("pg1") == {"letti": 4, "ricerche": 2, "nuovi": 2}
    assert a.fatte() == {x["ricerca"] for x in _ricerche()[:2]}
    ap2 = FintoApify()
    st2 = F.lavoro("pg1", massimo=4, archivio=a, cerca=ap2, comuni=COMUNI, pausa=0)
    assert ap2.chieste == [] and st2["motivo"] == "tetto"
    # i siti trovati entrano in raccolta_contatti (lead_maps.sito, provincia della ricerca se l'indirizzo non la dice)

    class AR(RC.Archivio):
        def _c(self):
            return conn
    ar = AR()
    ar.prepara()
    assert ar.semina()["maps"] == 1
    assert conn.execute("SELECT dominio, origine, rif, prov FROM lead_contatti").fetchall() == [
        {"dominio": "salonea-esempio.it", "origine": "maps", "rif": "maps:pA", "prov": "MI"}]
