"""9/12 notte (analisi 2_subito_lombardia B1-B2 e 5_perse_prima B2-B4, P3-P6): raccolta e code di valutazione.

- B1: nel giro veloce la memoria del processo ricorda id E prezzo letto: un ribasso o un annuncio ricomparso si
  rilegge subito (prima "già visto" per ore). Interruttore TR_VISTI_PREZZO.
- B2/P3: i PRIVATI nuovi, con ribasso o ricomparsi trovati dalle letture senza coda vanno nella coda del tempo reale,
  con un tetto per ora; mai le auto con danni. Interruttore TR_CODA_LETTURE, tetto TR_CODA_LETTURE_ORA.
- P4: giro della zona con posti separati per Torino, candidate fresche e ordine per margine possibile.
  Interruttori BENZ_POSTI_SEPARATI, BENZ_FRESCHE, BENZ_ORDINE_MARGINE.
- P5/B4: utilitarie a fette (UTIL_FETTE).
- P6/P8: FRESCHEZZA_ORE di riserva 120 come sul sito.
I test con Postgres vero non fanno nulla se Postgres non c'è."""
from __future__ import annotations

import os
import sys
from collections import Counter
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dealfinder.pipeline import tempo_reale as T                             # noqa: E402
from tests.test_copertura_scraper import _Hades, _ad, _sub                  # noqa: E402
from tests.test_fond_velocita import DB, _finto_upsert, _isolato, _l        # noqa: E402

A, B, C = "id:ad:700001:list:1", "id:ad:700002:list:1", "id:ad:700003:list:1"


# ------------------------------------------------------------------ B1: memoria id + prezzo nel giro veloce

def _giro_veloce(monkeypatch, db, ads):
    monkeypatch.setattr(T, "REGIONI", {"lombardia": list(T.REGIONI["lombardia"])})
    return {l.source_id for l in T._subito_nuovi_leggero(db, col=_sub(_Hades(ads)), pausa=None)}


def _memoria(prezzi: dict) -> None:
    T._VISTI_PREZZO["subito"].clear()
    for sid, p in prezzi.items():
        T._visti("subito").add(sid)
        T._ricorda_prezzo("subito", sid, p)


@_isolato
def test_b1_ribasso_e_ricomparso_non_sono_piu_nascosti_dalla_memoria(monkeypatch):
    monkeypatch.delenv("TR_VISTI_PREZZO", raising=False)
    monkeypatch.delenv("TR_RIAPPARSO_MIN", raising=False)
    ads = [_ad(700001, prezzo=7200), _ad(700002, prezzo=5000), _ad(700003, prezzo=5000)]
    db = DB({("subito", A): {"id": 1, "price_eur": 7900, "status": "attivo"},            # prezzo corretto (IVA)
             ("subito", B): {"id": 2, "price_eur": 5000, "status": "scomparso", "sparito_s": 7200},
             ("subito", C): {"id": 3, "price_eur": 5000, "status": "attivo"}})
    _memoria({A: 8000, B: 5000, C: 5000})
    # A: letto a 8.000, ora 7.200 (ribasso); B: sparito da 2 ore e di nuovo nei risultati; C: invariato
    assert _giro_veloce(monkeypatch, db, ads) == {A, B}


@_isolato
def test_b1_stesso_prezzo_letto_resta_noto_anche_se_il_database_ha_il_prezzo_corretto(monkeypatch):
    monkeypatch.delenv("TR_VISTI_PREZZO", raising=False)
    db = DB({("subito", A): {"id": 1, "price_eur": 7900, "status": "attivo"}})       # 7.900 nel database (IVA)
    _memoria({A: 8000})
    assert _giro_veloce(monkeypatch, db, [_ad(700001, prezzo=8000)]) == set()          # letto 8.000 = come prima


@_isolato
def test_b1_sparito_da_poco_resta_noto_niente_altalena(monkeypatch):
    monkeypatch.delenv("TR_VISTI_PREZZO", raising=False)
    monkeypatch.delenv("TR_RIAPPARSO_MIN", raising=False)
    db = DB({("subito", B): {"id": 2, "price_eur": 5000, "status": "scomparso", "sparito_s": 600}})   # 10 minuti
    _memoria({B: 5000})
    assert _giro_veloce(monkeypatch, db, [_ad(700002, prezzo=5000)]) == set()


@_isolato
def test_b1_interruttore_spento_come_prima(monkeypatch):
    monkeypatch.setenv("TR_VISTI_PREZZO", "0")
    ads = [_ad(700001, prezzo=7200), _ad(700002, prezzo=5000)]
    db = DB({("subito", A): {"id": 1, "price_eur": 7900, "status": "attivo"},
             ("subito", B): {"id": 2, "price_eur": 5000, "status": "scomparso", "sparito_s": 7200}})
    _memoria({A: 8000, B: 5000})
    assert _giro_veloce(monkeypatch, db, ads) == set()                                 # "sid in visti" come prima


@_isolato
def test_b1_segna_visti_ricorda_il_prezzo_letto():
    l = _l("s9", prezzo=6100)
    l._tr_ev = "nuovo"
    T._segna_visti([l])
    assert "s9" in T._VISTI["subito"] and T._VISTI_PREZZO["subito"]["s9"] == 6100
    assert T._visto_stesso_prezzo("subito", "s9", 6100) and not T._visto_stesso_prezzo("subito", "s9", 5900)
    assert T._visto_stesso_prezzo("subito", "s9", None)                # prezzo non letto: vale "visto"
    errore = _l("s10")
    errore._tr_ev = "errore"
    T._segna_visti([errore])
    assert "s10" not in T._VISTI["subito"]


# ------------------------------------------------------------------ B2/P3: letture senza coda -> coda con tetto

class _ConnCoda:
    """Finto Postgres per coda_letture: conta gli inserimenti, `ammessi` = id che passano i controlli SQL."""

    def __init__(self, ammessi=(), gia_ora=0, coda=True):
        self.ammessi, self.gia_ora, self.coda_ok = set(ammessi), gia_ora, coda
        self.inseriti: list = []
        self.sql: list = []

    def execute(self, sql, p=None):
        self.sql.append(sql)
        if "to_regclass('tr_coda')" in sql:
            return SimpleNamespace(fetchone=lambda: {"ok": self.coda_ok}, rowcount=1)
        if sql.startswith("SELECT count(*) AS n FROM tr_coda"):
            return SimpleNamespace(fetchone=lambda: {"n": self.gia_ora}, rowcount=1)
        if sql.startswith("INSERT INTO tr_coda"):
            ev, lid = p[0], p[1]
            ok = lid in self.ammessi
            if ok:
                self.inseriti.append((lid, ev))
            return SimpleNamespace(rowcount=1 if ok else 0)
        return SimpleNamespace(rowcount=0, fetchone=lambda: None)

    def commit(self):
        pass

    def rollback(self):
        pass


def test_b2_coda_letture_tetto_per_ora_e_ribassi_prima(monkeypatch):
    monkeypatch.delenv("TR_CODA_LETTURE", raising=False)
    monkeypatch.setenv("TR_CODA_LETTURE_ORA", "5")
    c = _ConnCoda(ammessi={1, 2, 3, 4}, gia_ora=3)                     # 3 già messi nell'ultima ora: restano 2 posti
    st = Counter()
    n = T.coda_letture(c, [(1, "nuovo"), (2, "nuovo"), (3, "prezzo"), (4, "riapparso")], "lettura_completa", st)
    assert n == 2 and c.inseriti == [(3, "lettura:prezzo"), (4, "lettura:riapparso")]
    assert st["coda_letture:oltre_tetto"] == 2


def test_b2_coda_letture_solo_privati_nuovi_senza_danni_nel_sql(monkeypatch):
    monkeypatch.delenv("TR_CODA_LETTURE", raising=False)
    c = _ConnCoda(ammessi={1})
    assert T.coda_letture(c, [(1, "nuovo"), (2, "nuovo")], "zona") == 1
    ins = [s for s in c.sql if s.startswith("INSERT INTO tr_coda")][0]
    assert "l.seller_type='privato'" in ins and "l.stage='nuovo'" in ins
    assert "damage_class,'sconosciuto') IN ('nessuno','sconosciuto')" in ins    # mai le incidentate (cliente)
    assert "WHERE tr_coda.valutato_at IS NOT NULL" in ins                         # chi è già in attesa resta com'è


def test_b2_coda_letture_spenta_o_senza_tabella(monkeypatch):
    monkeypatch.setenv("TR_CODA_LETTURE", "0")
    c = _ConnCoda(ammessi={1})
    assert T.coda_letture(c, [(1, "nuovo")], "zona") == 0 and c.sql == []
    monkeypatch.delenv("TR_CODA_LETTURE")
    c = _ConnCoda(ammessi={1}, coda=False)
    assert T.coda_letture(c, [(1, "nuovo")], "zona") == 0 and c.inseriti == []


def test_b2_salva_senza_coda_poi_coda_dopo_lettura_solo_privati(monkeypatch):
    _finto_upsert(monkeypatch)                                          # tutti "nuovo", id 101, 102, ...
    chiamate = []
    monkeypatch.setattr(T, "coda_letture", lambda conn, voci, giro, stats=None: chiamate.append((voci, giro)) or len(voci))
    db = DB(coda=True)
    letti = [_l("p1"), _l("c1", seller_type="commerciante"), _l("p2", year=2003)]  # p2: anno fuori dalle regole
    ids = T._salva(db, letti, Counter())
    assert ids == [101, 102] and db.coda == {}                          # senza coda: niente nella transazione
    assert T.coda_dopo_lettura(db, letti, "lettura_completa", Counter()) == 1
    assert chiamate == [([(101, "nuovo")], "lettura_completa")]          # solo il privato nelle regole


def test_b2_coda_dopo_lettura_ignora_annunci_non_salvati():
    assert T.coda_dopo_lettura(DB(), [SimpleNamespace(source="subito", seller_type="privato")], "zona") == 0


def test_b2_coda_letture_su_postgres_vero(monkeypatch):
    try:
        import pg_scheda as P
        c = P.nuovo_db("coda_letture_0912")
        if c is None:
            return
        P.migra_tutte(c)
    except Exception:
        return
    monkeypatch.delenv("TR_CODA_LETTURE", raising=False)
    monkeypatch.delenv("TR_CODA", raising=False)
    monkeypatch.setenv("TR_CODA_LETTURE_ORA", "3")
    ins = ("INSERT INTO listings (source, source_id, url, make, model, fuel, year, mileage_km, price_eur, province, "
           "seller_type, title, stage, damage_class) VALUES ('subito', %s, %s, 'fiat', 'panda', 'benzina', 2015, 90000, "
           "%s, 'MI', %s, 'Panda', %s, %s) RETURNING id")
    ids = {}
    for k, prezzo, tipo, stage, danno in (("ok", 5000, "privato", "nuovo", None),
                                          ("comm", 5000, "commerciante", "nuovo", None),
                                          ("danno", 5000, "privato", "nuovo", "grave"),
                                          ("mercato", 5000, "privato", "mercato", None),
                                          ("ok2", 6000, "privato", "nuovo", "nessuno"),
                                          ("ok3", 7000, "privato", "nuovo", None),
                                          ("ok4", 8000, "privato", "nuovo", None)):
        ids[k] = c.execute(ins, (k, "u" + k, prezzo, tipo, stage, danno)).fetchone()["id"]
    voci = [(ids[k], "nuovo") for k in ("ok", "comm", "danno", "mercato", "ok2", "ok3", "ok4")]
    assert T.coda_letture(c, voci, "lettura_completa") == 3                     # tetto 3 all'ora
    righe = c.execute("SELECT listing_id, evento, preso_at FROM tr_coda ORDER BY listing_id").fetchall()
    assert [r["listing_id"] for r in righe] == [ids["ok"], ids["ok2"], ids["ok3"]]
    assert all(r["evento"] == "lettura:nuovo" and r["preso_at"] is None for r in righe)
    assert T.coda_letture(c, [(ids["ok4"], "prezzo")], "zona") == 0             # tetto dell'ora già pieno


def test_b2_letture_e_cron_chiamano_la_coda():
    """Le letture senza coda (lettura completa, zona, 200 km, Subito completo, giro della zona) e il cron."""
    base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dealfinder", "pipeline")
    lc = open(os.path.join(base, "lettura_completa.py"), encoding="utf-8").read()
    for g in ("lettura_completa", "lettura_zona", "lettura_200km", "subito_200km"):
        assert f'tr.coda_dopo_lettura(conn, listings, "{g}", c)' in lc
    assert 'tr.coda_dopo_lettura(conn, pacco, "zona", st)' in open(os.path.join(base, "benzina_mi.py"), encoding="utf-8").read()
    assert 'coda_dopo_lettura(conn, pacco, "subito_completo", st)' in open(os.path.join(base, "tempo_reale.py"),
                                                                          encoding="utf-8").read()
    co = open(os.path.join(base, "collect.py"), encoding="utf-8").read()
    assert 'coda_letture(conn, [(lid, "nuovo")], f"cron:{mode}", stats)' in co
    assert 'mode not in ("incidentate", "modena_inc")' in co                    # mai le incidentate


# ------------------------------------------------------------------ P4: giro della zona

def test_p4_posti_separati_per_torino(monkeypatch):
    from dealfinder.pipeline import benzina_mi as B
    monkeypatch.delenv("BENZ_POSTI_SEPARATI", raising=False)
    monkeypatch.delenv("BENZ_POSTI_SECONDE", raising=False)
    monkeypatch.setenv("BENZ_PROVINCE_SECONDE", "TO,AT,CN,XX")
    p = B.parametri_posti(["MI", "BG", "TO", "AT", "CN"], 2500, 1.4)
    assert p["seconde"] == ["TO", "AT", "CN"]                                    # XX non è tra le province del giro
    assert p["tetto_prime"] == 2250 and p["tetto_seconde"] == 250
    assert p["lim_prime"] == 3150 and p["lim_seconde"] == 350 and p["lim"] == 3500
    monkeypatch.setenv("BENZ_POSTI_SECONDE", "0")                               # Torino solo nel suo giro
    assert B.parametri_posti(["MI", "TO"], 2500)["tetto_prime"] == 2500
    monkeypatch.setenv("BENZ_POSTI_SEPARATI", "0")                              # interruttore: un solo LIMIT
    p = B.parametri_posti(["MI", "TO"], 2500, 1.4)
    assert p["seconde"] == [] and p["lim_prime"] == 3500 and p["lim"] == 3500
    monkeypatch.delenv("BENZ_POSTI_SEPARATI")
    monkeypatch.delenv("BENZ_PROVINCE_SECONDE")
    assert B.parametri_posti(["MI", "TO"], 100)["seconde"] == []                 # giro di Torino: niente seconde


def test_p4_soglia_sql_dalla_tabella_del_sito():
    from dealfinder.pipeline import benzina_mi as B
    from dealfinder.web import scovo
    s = B._soglia_sql()
    if scovo.POLICY_SITO == "pv2":
        for lim, m in scovo.SOGLIE_PV:
            if lim < 10**9:
                assert f"WHEN t.price_eur < {lim} THEN {m}" in s
        assert s.endswith(f"ELSE {scovo.SOGLIE_PV[-1][1]} END")


def test_p4_interruttori_ordine_e_freschezza(monkeypatch):
    from dealfinder.pipeline import benzina_mi as B
    for k in ("BENZ_ORDINE_MARGINE", "BENZ_FRESCHE", "FRESCHEZZA_ORE", "BENZ_ESCA"):
        monkeypatch.delenv(k, raising=False)
    assert B.parametri_ordine() == {"ordine_nuovo": True, "esca": 0.55, "fresche": True, "fresc_ore": 120}
    monkeypatch.setenv("BENZ_ORDINE_MARGINE", "0")
    monkeypatch.setenv("BENZ_FRESCHE", "0")
    monkeypatch.setenv("FRESCHEZZA_ORE", "48")
    assert B.parametri_ordine() == {"ordine_nuovo": False, "esca": 0.55, "fresche": False, "fresc_ore": 48}


def test_p4_giro_zona_mette_le_seconde_solo_durante_il_giro(monkeypatch):
    from dealfinder.pipeline import benzina_mi as B
    from dealfinder.pipeline import ciclo, collect
    from dealfinder.pipeline import incrementale as INC
    visto = {}
    prima = dict(os.environ)
    try:
        monkeypatch.setattr(ciclo, "_due", lambda *a, **k: True)
        monkeypatch.setattr(INC, "completo_dovuto", lambda *a, **k: False)
        monkeypatch.setattr(B, "giro", lambda: visto.update(sec=os.environ.get("BENZ_PROVINCE_SECONDE"),
                                                            prov=os.environ.get("BENZ_PROVINCE")) or {})
        monkeypatch.setattr(collect, "lavori_zona", lambda esito, nome="": None)
        os.environ.pop("ZONA_TORINO", None)
        collect.giro_zona()
        sec = (visto.get("sec") or "").split(",")
        assert "TO" in sec and "AT" in sec and "MI" not in sec and "TO" in visto["prov"].split(",")
        assert "BENZ_PROVINCE_SECONDE" not in os.environ                        # solo per il giro della zona
    finally:
        os.environ.clear()
        os.environ.update(prima)


def test_p4_candidate_su_postgres_vero(monkeypatch):
    try:
        import pg_scheda as P
        c = P.nuovo_db("candidate_0912")
        if c is None:
            return
        P.migra_tutte(c)
    except Exception:
        return
    from dealfinder.pipeline import benzina_mi as B
    from dealfinder.pipeline import scelta_candidate as SC
    SC._COL.clear()
    ins = ("INSERT INTO listings (source, source_id, url, make, model, fuel, year, mileage_km, price_eur, province, "
           "seller_type, title, description, telefono_ok) VALUES ('subito', %s, %s, 'fiat', 'panda', 'benzina', 2015, "
           "80000, %s, %s, 'privato', 'Panda', 'ok', true) RETURNING id")
    ids = {}
    for i in range(8):                                                          # gruppo: mediana 10.000
        ids[f"g{i}"] = c.execute(ins, (f"g{i}", f"ug{i}", 10000, "MI")).fetchone()["id"]
    for k, prezzo, pv in (("esca", 4000, "MI"),      # sotto il 55% della mediana: in fondo, non esclusa
                          ("bella", 6000, "MI"),     # margine possibile 9.400 - 6.000 - 1.500 = 1.900
                          ("vera", 8500, "MI"),      # 9.400 - 8.500 - 1.800 = -900
                          ("vecchia", 6500, "MI"),   # non vista da 6 giorni: fuori (freschezza)
                          ("to1", 6000, "TO"), ("to2", 6200, "TO"), ("to3", 6400, "TO")):
        ids[k] = c.execute(ins, (k, "u" + k, prezzo, pv)).fetchone()["id"]
    c.execute("UPDATE listings SET last_seen_at = now() - interval '6 days', last_checked_at = now() - interval '6 days' "
              "WHERE id = %s", (ids["vecchia"],))
    sql = B.CANDIDATI_SQL.format(invariate=SC.condizione_invariate(c), soglia=B._soglia_sql())
    base = {**SC.parametri_invariate(), "km_obblig": True, "prov": ["MI", "TO"], "soglia": 0.92, "pmin": 1000,
            "pmax": 70000, "solo_privati": True, "gmax": 400000, "util": 1000000, "tutti_carb": True, "kmmax": 150000,
            "solo_nuove": False}
    for k in ("BENZ_ORDINE_MARGINE", "BENZ_FRESCHE", "FRESCHEZZA_ORE", "BENZ_POSTI_SEPARATI", "BENZ_POSTI_SECONDE"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("BENZ_PROVINCE_SECONDE", "TO")
    monkeypatch.setenv("BENZ_POSTI_SECONDE", "1")
    posti = B.parametri_posti(["MI", "TO"], 4)                                  # 3 posti MI, 1 posto TO
    righe = c.execute(sql, {**base, **posti, **B.parametri_ordine()}).fetchall()
    nomi = {v: k for k, v in ids.items()}
    assert [nomi[r["id"]] for r in righe] == ["bella", "vera", "esca", "to1"], [nomi[r["id"]] for r in righe]
    # come prima (interruttori spenti): prezzo/mediana dal più basso, la "vecchia" dentro, un solo LIMIT
    monkeypatch.setenv("BENZ_POSTI_SEPARATI", "0")
    monkeypatch.setenv("BENZ_ORDINE_MARGINE", "0")
    monkeypatch.setenv("BENZ_FRESCHE", "0")
    righe = c.execute(sql, {**base, **B.parametri_posti(["MI", "TO"], 4), **B.parametri_ordine()}).fetchall()
    got = [nomi[r["id"]] for r in righe]
    assert got[0] == "esca" and set(got) == {"esca", "bella", "to1", "to2"}, got   # bella e to1 a pari merito


# ------------------------------------------------------------------ P5: utilitarie a fette

def test_p5_fette_e_scelta_della_fetta(monkeypatch):
    from dealfinder.pricing import ricalcolo as R
    monkeypatch.delenv("UTIL_FETTE", raising=False)
    assert R.fette_utilitarie() == 8
    for v in ("0", "1"):
        monkeypatch.setenv("UTIL_FETTE", v)
        assert R.fette_utilitarie() == 0 and R.prossima_fetta(lambda n: None) is None
    monkeypatch.setenv("UTIL_FETTE", "4")
    ore = {R.nome_fetta(0, 4): 3.0, R.nome_fetta(1, 4): 9.0, R.nome_fetta(3, 4): 6.0}
    assert R.prossima_fetta(ore.get) == 2                                       # mai fatta: prima di tutte
    ore[R.nome_fetta(2, 4)] = 1.0
    assert R.prossima_fetta(ore.get) == 1                                       # la fatta da più tempo
    assert R.fette_tutte_fresche(ore.get) is True
    ore[R.nome_fetta(1, 4)] = 30.0
    assert R.fette_tutte_fresche(ore.get) is False
    monkeypatch.setenv("UTIL_FETTE", "0")
    assert R.fette_tutte_fresche(lambda n: 1.0) is False                        # spente: il blocco intero come prima


class _ConnUtil:
    def __init__(self, ids):
        self.ids, self.sql = ids, []

    def execute(self, sql, p=None):
        self.sql.append((sql, p))
        return SimpleNamespace(fetchall=lambda: [{"id": i} for i in self.ids], fetchone=lambda: None, rowcount=0)

    def commit(self):
        pass


def _util_finte(monkeypatch, valutati):
    from dealfinder.core import dal_testo as DT
    from dealfinder.pricing import ricalcolo as R
    from dealfinder.pricing import valutazione as V
    monkeypatch.setattr(DT, "completa_db", lambda conn: {})
    monkeypatch.setattr(R, "senza_invariate", lambda conn, ids, var="": (list(ids), 0))
    monkeypatch.setattr(V, "valuta_e_scrivi", lambda conn, ids, fonte: valutati.append(list(ids)) or
                        SimpleNamespace(valutazioni={}, stats={}, salvata={}, telefono={}))


def test_p5_una_fetta_valuta_solo_le_sue_auto_e_rinnova_solo_le_sue_top(monkeypatch):
    from dealfinder.pricing import ricalcolo as R
    valutati: list = []
    _util_finte(monkeypatch, valutati)
    c = _ConnUtil(list(range(1, 17)))
    out = R.utilitarie(c, pubblica=True, fetta=3, fette=8)
    assert valutati == [[3, 11]] and out["lette"] == 2 and out["fetta"] == "3/8"
    dele = [p for s, p in c.sql if s.startswith("DELETE FROM top_auto")]
    assert dele == [([3, 11],)]                                                  # non svuota le altre fette
    valutati.clear()
    c = _ConnUtil(list(range(1, 17)))
    R.utilitarie(c, pubblica=True)                                               # blocco intero: come prima
    assert valutati == [list(range(1, 17))]
    assert [s for s, p in c.sql if s.startswith("DELETE FROM top_auto")] == ["DELETE FROM top_auto"]


def test_p5_turno_della_fetta_nel_cron(monkeypatch):
    from dealfinder.pipeline import collect, turni
    monkeypatch.setattr(turni, "ore_dall_ultimo", lambda job, connetti=None, prefisso=False: None)
    monkeypatch.setattr(turni, "stima", lambda nome, default_min=None, connetti=None: 20.0)
    for k in ("SUPERCAR_EU_CRON", "CONFRONTI_EXTRA", "ZONA_CRON", "RICALCOLO_SUBITO", "UTIL_FETTE"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("COLLECT_PRIMA", "ricalcolo@6")
    nomi = [t.nome for t in collect.turni_dovuti(0.0)]
    assert "utilitarie_fetta" in nomi and "prima:ricalcolo@6" in nomi
    monkeypatch.setenv("UTIL_FETTE", "0")                                        # interruttore
    assert "utilitarie_fetta" not in [t.nome for t in collect.turni_dovuti(0.0)]
    monkeypatch.delenv("UTIL_FETTE")
    monkeypatch.setenv("COLLECT_PRIMA", "lusso60@24")                            # senza ricalcolo: niente fette
    assert collect.ritardo_utilitarie_fetta() is None
    monkeypatch.setenv("COLLECT_PRIMA", "ricalcolo@6")
    monkeypatch.setattr(turni, "ore_dall_ultimo", lambda job, connetti=None, prefisso=False: 2.5)
    assert abs(collect.ritardo_utilitarie_fetta() - 0.1) < 1e-9                  # cadenza 3 h × 0,8 = 2,4 h


def test_p5_utilitarie_fetta_esegue_la_piu_vecchia_e_la_registra(monkeypatch):
    import contextlib
    from dealfinder import db as DBM
    from dealfinder.pipeline import collect, turni
    from dealfinder.pricing import ricalcolo as R
    monkeypatch.setenv("UTIL_FETTE", "8")
    ore = {R.nome_fetta(k, 8): 10.0 + k for k in range(8)}
    monkeypatch.setattr(turni, "ore_dall_ultimo", lambda job, connetti=None, prefisso=False: ore.get(job))
    chiusi, aperti, fatte = [], [], []
    monkeypatch.setattr(DBM, "connect", lambda: contextlib.nullcontext(object()))
    monkeypatch.setattr(DBM, "log_job", lambda c, nome: aperti.append(nome) or (lambda ok, st: chiusi.append(ok)))
    monkeypatch.setattr(R, "utilitarie", lambda conn, pubblica=False, fetta=None, fette=None:
                        fatte.append((fetta, fette)) or {"lette": 5})
    out = collect.utilitarie_fetta()
    assert fatte == [(7, 8)] and aperti == [R.nome_fetta(7, 8)] and chiusi == [True] and out["lette"] == 5


def test_p5_ricalcolo_salta_il_blocco_intero_solo_con_tutte_le_fette_fresche(monkeypatch):
    import contextlib
    from dealfinder import db as DBM
    from dealfinder.pipeline import collect, turni
    from dealfinder.pipeline import tempo_reale as TR
    from dealfinder.pricing import ricalcolo as R
    monkeypatch.setenv("UTIL_FETTE", "2")
    ore = {R.nome_fetta(0, 2): 2.0, R.nome_fetta(1, 2): 5.0}
    monkeypatch.setattr(turni, "ore_dall_ultimo", lambda job, connetti=None, prefisso=False: ore.get(job))
    monkeypatch.setattr(DBM, "connect", lambda: contextlib.nullcontext(object()))
    monkeypatch.setattr(R, "esegui", lambda conn: {"fatto": 1})
    blocchi = []
    monkeypatch.setattr(R, "utilitarie", lambda conn, pubblica=False, **k: blocchi.append(k) or {})
    monkeypatch.setattr(TR, "con_lucchetto", lambda *a, **k: None)
    collect.esegui_voce("ricalcolo@6", 0.0)
    assert blocchi == []                                                          # fette tutte fresche: saltato
    ore[R.nome_fetta(1, 2)] = 40.0
    collect.esegui_voce("ricalcolo@6", 0.0)
    assert blocchi == [{}]                                                        # una fetta vecchia: come prima


# ------------------------------------------------------------------ P6/P8: FRESCHEZZA_ORE di riserva 120

def test_p6_freschezza_di_riserva_120_come_il_sito(monkeypatch):
    from dealfinder.pricing import confronti_mirati as CM
    from dealfinder.pipeline import benzina_mi as B
    base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dealfinder")
    monkeypatch.delenv("FRESCHEZZA_ORE", raising=False)
    assert CM.freschezza_ore() == 120 and B.freschezza_ore() == 120
    assert 'os.environ.get("FRESCHEZZA_ORE", "120")' in open(os.path.join(base, "web", "scovo.py"), encoding="utf-8").read()
    assert 'os.environ.get("FRESCHEZZA_ORE", "120")' in open(os.path.join(base, "pipeline", "tempo_reale.py"),
                                                              encoding="utf-8").read()
    monkeypatch.setenv("FRESCHEZZA_ORE", "48")                                    # la variabile vale come prima
    assert CM.freschezza_ore() == 48 and B.freschezza_ore() == 48
