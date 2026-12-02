"""29/11 (decisione del cliente 28/11 23:41: "prezzo di mercato per zona: molto importante"): ogni auto delle 12
province lontane dei 200 km si valuta col mercato della SUA zona (commercianti e vendute della sua area), con ripiego
graduale: zona propria -> vicine entro 100 km -> Milano (pricing/valore_base.catena_zone / valuta_catena).

Regole fisse (non gonfiare i prezzi): stessi percentili, sconti, minimi di confronti e anti-truffa; mai sopra la
mediana dei confronti scelti; Milano, Torino e Ravenna IDENTICHE a prima (non regressione)."""
from __future__ import annotations

import inspect
import json
import os
import statistics
import sys
from contextlib import contextmanager
from decimal import Decimal
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dealfinder.pricing import base_vendute as BV       # noqa: E402
from dealfinder.pricing import valore_base as VB         # noqa: E402
from dealfinder.web import scovo                         # noqa: E402
from dealfinder.web import sito_regole as SR             # noqa: E402

LONTANE = ("VR", "VI", "TN", "GE", "SV", "SP", "IM", "MS", "PR", "RE", "MO", "AO")


def _r(i, prezzo, prov, status="attivo", sel="commerciante", year=2018, km=60000, **kw):
    """Riga come la restituisce GRUPPO_SQL (tipi del database)."""
    r = dict(id=i, source="subito", url=f"https://x/{i}", make="Fiat", model="Panda", fuel="benzina",
             gearbox="manuale", power_kw=Decimal("51"), year=year, mileage_km=km, price_eur=Decimal(str(prezzo)),
             price_flags=None, seller_type=sel, status=status, province=prov, danno="nessuno", problema=False,
             dichiarato=False, stage="", giorni_visto=Decimal("2.5"),
             giorni_sparita=Decimal("10") if status == "scomparso" else None, giorni_online=Decimal("20"))
    r.update(kw)
    return r


def _t(prezzo, prov, **kw):
    t = dict(id=999, make="Fiat", model="Panda", fuel="benzina", gearbox="manuale", power_kw=Decimal("51"),
             year=2018, mileage_km=60000, price_eur=Decimal(str(prezzo)), price_flags=[], seller_type="privato",
             damage_class="nessuno", problem_search=False, stage_reason=None, targa_e_telefono=True, dichiarato=False,
             province=prov)
    t.update(kw)
    return t


class _Conn:
    """Connessione finta: GRUPPO_SQL filtra le righe per provincia come il database (province = ANY(prov))."""

    def __init__(self, righe):
        self.righe, self.query = righe, []

    def execute(self, sql, par=None):
        assert sql == VB.GRUPPO_SQL
        self.query.append(par)
        prov = set(par["prov"])
        out = [dict(r) for r in self.righe if r["province"] in prov]
        return SimpleNamespace(fetchall=lambda: out)


def _valuta(conn, prov, prezzo):
    """La strada di valutazione.valuta_e_scrivi: catena, una lettura per gruppo, valuta_catena."""
    catena = VB.catena_zone(prov)
    basi = VB.carica_zone(conn, "Fiat", "Panda", "benzina", catena)
    return VB.valuta_catena(_t(prezzo, prov), catena, basi.__getitem__, scovo.soglia(prezzo))


def _vecchio(conn, prov, prezzo):
    """Il calcolo del 28/11 (prima del mercato per zona): una zona sola, zona_di."""
    base = VB.carica(conn, "Fiat", "Panda", "benzina", zona=VB.zona_di(prov))
    return VB.valuta(_t(prezzo, prov), base, scovo.soglia(prezzo))


def _comm(prezzi, prov, start):
    return [_r(start + i, p, prov) for i, p in enumerate(prezzi)]


# Milano (16 province) con prezzi ALTI, Veneto con prezzi più bassi: si vede quale mercato vale
MILANO = _comm((11000, 11100, 11200, 11300, 11400, 11500), "MI", 1)
VENETO = _comm((9000, 9100, 9200, 9300, 9400, 9500), "VR", 100) + _comm((9150,), "VI", 200)


# ------------------------------------------------------------------ zone e catena

def test_catena_delle_zone():
    for p in LONTANE:
        c = VB.catena_zone(p)
        assert c[0] == VB.PROPRIA[p] and c[-1] == "milano" and VB.zona_di(p) == "milano", p
        assert VB.VICINE + p in c, p
    assert VB.catena_zone("VR") == ["veneto_trentino", "vicine:VR", "milano"]
    assert VB.catena_zone("AO") == ["aosta_torino", "vicine:AO", "milano"]
    # le zone di prima: un solo mercato, come prima (2/12: tranne Cremona/Bergamo/Brescia, prima Lombardia est)
    for p in SR.PROVINCE_100KM:
        assert VB.catena_zone(p) == (["lombardia_est", "milano"] if p in VB.LOCALE else ["milano"]), p
    for p in SR.TORINO:
        assert VB.catena_zone(p) == ["torino"], p
    for p in SR.RAVENNA:
        assert VB.catena_zone(p) == ["ravenna"], p
    assert VB.catena_zone("NA") == ["milano"] and VB.catena_zone(None) == ["milano"]
    # tutte le 33 province del sito hanno un mercato (zona di prima o zona propria)
    assert set(SR.PROVINCE_SITO) <= set(SR.PROVINCE_100KM) | set(SR.TORINO) | set(SR.RAVENNA) | set(VB.PROPRIA)
    assert not set(VB.PROPRIA) & (set(SR.PROVINCE_100KM) | set(SR.TORINO) | set(SR.RAVENNA))


def test_zone_di_mercato_e_vicine():
    assert VB.ZONE_MERCATO["veneto_trentino"] == {"VR", "VI", "TN"}
    assert VB.ZONE_MERCATO["liguria"] == {"GE", "SV", "SP", "IM", "MS"}
    assert VB.ZONE_MERCATO["emilia"] == {"PC", "PR", "RE", "MO"}
    assert VB.ZONE_MERCATO["aosta_torino"] == {"AO"} | set(SR.TORINO)
    vr = VB.province_vicine("VR")
    assert {"VR", "MN", "VI", "BS", "PD", "TN"} <= vr and "MI" not in vr and "GE" not in vr
    assert VB.RAGGIO_VICINE_KM == 100
    assert not VB.province_vicine("RM") & {"RM", "LT", "FR", "VT", "RI"}         # mai Roma
    assert VB.province_zona("vicine:VR") == vr and VB.province_zona("boh") == VB.zone()["milano"]


def test_interruttore_spento_torna_a_milano(monkeypatch):
    monkeypatch.setenv("AUTOMATISMO_MERCATO_ZONA", "false")
    for p in LONTANE:
        assert VB.catena_zone(p) == ["milano"], p
    monkeypatch.setenv("AUTOMATISMO_MERCATO_ZONA", "true")
    assert VB.catena_zone("VR")[0] == "veneto_trentino"


# ------------------------------------------------------------------ Verona

def test_verona_usa_i_confronti_veneti_se_bastano():
    conn = _Conn(MILANO + VENETO)
    v, zona = _valuta(conn, "VR", 6000)
    assert zona == "veneto_trentino" and v["mercato_zona"]["livello"] == 1
    assert v["fonte_base"] == "commercianti" and v["n"] == 7
    assert {c["id"] for c in v["confronti"]} <= {r["id"] for r in VENETO}
    # una sola lettura per gruppo (unione delle province della catena), non tre
    assert len(conn.query) == 1
    assert set(conn.query[0]["prov"]) >= set(VB.zone()["milano"]) | {"VR", "VI", "TN"}
    # il mercato di prima (Milano) dava un valore diverso: qui vale quello della zona
    vm = _vecchio(conn, "VR", 6000)
    assert vm["R"] > v["R"]


def test_verona_ripiega_sulle_vicine_poi_su_milano():
    # due soli commercianti veneti: non bastano (n_min 5); Mantova e Brescia (entro 100 km) sì
    vicine = _comm((9800, 9900, 10000), "MN", 300) + _comm((9850, 9950), "BS", 400)
    conn = _Conn(MILANO + VENETO[:2] + vicine)
    v, zona = _valuta(conn, "VR", 6000)
    assert zona == "vicine:VR" and v["mercato_zona"]["livello"] == 2
    assert v["mercato_zona"]["provate"][0]["zona"] == "veneto_trentino"
    assert v["mercato_zona"]["provate"][0]["motivo"].startswith("pochi_confronti")
    assert v["n"] == 7                     # 2 veneti + 5 vicini, nessuno di Milano
    # pochi anche nelle vicine: Milano, ESATTAMENTE il calcolo di prima
    conn = _Conn(MILANO + VENETO[:2])
    v, zona = _valuta(conn, "VR", 6000)
    assert zona == "milano" and v["mercato_zona"]["livello"] == 3
    vecchio = _vecchio(conn, "VR", 6000)
    v.pop("mercato_zona")
    v["ipotesi"] = [x for x in v["ipotesi"] if not x.startswith("mercato della zona")]
    assert v == vecchio


def test_pochi_dati_ovunque_resta_dati_insufficienti():
    conn = _Conn(VENETO[:2] + MILANO[:2])
    v, zona = _valuta(conn, "VR", 6000)
    assert zona == "milano" and v["categoria"] == "dati_insufficienti"
    assert v["motivo_dati"].startswith("pochi_confronti")


def test_anti_truffa_nella_zona_non_si_cerca_un_altro_mercato():
    # prezzo troppo basso per il mercato veneto: anti-truffa, e NON si prova Milano per farla entrare
    conn = _Conn(MILANO + VENETO)
    v, zona = _valuta(conn, "VR", 2500)
    assert zona == "veneto_trentino" and v["categoria"] == "dati_insufficienti"
    assert v["motivo_dati"].startswith("antitruffa")


def test_mai_sopra_la_mediana_dei_confronti_scelti():
    casi = [(MILANO + VENETO, "VR"), (MILANO + VENETO[:2] + _comm((9800, 9900, 10000, 9850, 9950), "MN", 300), "VR"),
            (MILANO + _comm((7000, 7100, 7300, 7400, 7600, 7700), "GE", 500), "SV"),
            (MILANO + _comm((8000, 8100, 8200, 8300, 8400), "PC", 600), "PR")]
    for righe, prov in casi:
        for prezzo in (3000, 5000, 6000):
            v, zona = _valuta(_Conn(righe), prov, prezzo)
            if v.get("R") is None:
                continue
            base = VB.carica_zone(_Conn(righe), "Fiat", "Panda", "benzina", [zona])[zona]
            sp = VB.stima_prudente(base["D"], base["V"], VB.norm(_t(prezzo, prov)), __import__(
                "dealfinder.regole", fromlist=["regole"]).regole().valore_base)
            med = statistics.median(p for _c, p in sp["scelta"]["tenuti"])
            assert v["R"] <= med, (prov, prezzo, zona, v["R"], med)


def test_liguria_ed_emilia_usano_i_dati_della_zona():
    ge = _comm((7000, 7100, 7300, 7400, 7600, 7700), "GE", 500)
    v, zona = _valuta(_Conn(MILANO + ge), "SV", 5000)
    assert zona == "liguria" and {c["id"] for c in v["confronti"]} <= {r["id"] for r in ge}
    pc = _comm((8000, 8100, 8200, 8300, 8400), "PC", 600)
    v, zona = _valuta(_Conn(MILANO + pc), "PR", 5000)
    assert zona == "emilia" and v["n"] == 5


# ------------------------------------------------------------------ non regressione: Milano, Torino, Ravenna

def _mercato_misto():
    """Commercianti e vendute in tutte le province del sito, prezzi diversi per provincia."""
    righe, i = [], 1
    for k, p in enumerate(sorted(set(SR.PROVINCE_SITO) | set(SR.RAVENNA) | set(SR.TORINO))):
        for j in range(3):
            righe.append(_r(i, 8000 + 37 * k + 90 * j, p))
            i += 1
        righe.append(_r(i, 7600 + 29 * k, p, status="scomparso", sel="privato"))
        i += 1
    return righe


def test_milano_torino_ravenna_identiche_a_prima():
    righe = _mercato_misto()
    prov = sorted((set(SR.PROVINCE_100KM) | set(SR.TORINO) | set(SR.RAVENNA)) - set(VB.LOCALE))   # 2/12: CR BG BS a parte
    assert len(SR.PROVINCE_100KM) == 16
    for p in prov:
        for prezzo in (2000, 5000, 6500, 9000):
            c1, c2 = _Conn(righe), _Conn(righe)
            nuovo, zona = _valuta(c1, p, prezzo)
            vecchio = _vecchio(c2, p, prezzo)
            assert nuovo == vecchio and "mercato_zona" not in nuovo, (p, prezzo)
            assert zona == VB.zona_di(p)
            assert c1.query == c2.query, p              # stessa query, stesse province


def test_carica_di_prima_invariata():
    righe = _mercato_misto()
    for z in ("milano", "torino", "ravenna", "zona_che_non_esiste"):
        c = _Conn(righe)
        VB.carica(c, "Fiat", "Panda", "benzina", zona=z)
        attese = VB.zone().get(z) or VB.zone()["milano"]
        assert c.query[0]["prov"] == sorted(attese) and c.query[0]["vg"] == BV.VENDUTE_GIORNI


# ------------------------------------------------------------------ soglie invariate

def test_nessuna_soglia_cambiata():
    from dealfinder import impronta_regole as IR
    from dealfinder import regole as RG
    rif = IR.leggi_riferimento()["dati"]
    ora = IR.dati()
    # tutto uguale al riferimento, tranne le zone di mercato nuove (sezione zona)
    for sez in ("regole", "regole_versione", "regole_impronta", "scovo", "sito_regole", "trattativa"):
        assert ora[sez] == rif[sez], sez
    for k in ("PROVINCE_100KM", "PROVINCE_SITO", "RAVENNA", "ROMA", "TORINO"):
        assert ora["zona"][k] == rif["zona"][k], k
    vb = RG.regole().valore_base
    assert (vb.percentile, vb.n_min, vb.n_min_livello2, vb.n_min_fragile) == (0.5, 5, 5, 8)
    assert VB.N_MIN_SITO == 5 and VB.SOSPETTO_MARGINE == 0.55 and BV.LIVELLI == ((1, 0.25), (2, 0.40))
    assert BV.TAGLIO == (0.65, 1.5) and BV.FRESCHI_GIORNI == 10 and BV.VENDUTE_GIORNI == 60


def test_valutazione_usa_la_catena():
    from dealfinder.pricing import valutazione as VZ
    src = inspect.getsource(VZ.valuta_e_scrivi)
    assert "VB.catena_zone(r.get(\"province\"))" in src and "VB.valuta_catena(" in src
    assert "_carica_catena(conn, key, catena)" in src
    # una zona sola (Milano, Torino, Ravenna): VB.carica come prima; la catena: una query sull'unione
    chiamate = []

    class C:
        def execute(self, s, par=None):
            chiamate.append(par)
            return SimpleNamespace(fetchall=lambda: [])
    assert list(VZ._carica_catena(C(), ("Fiat", "Panda", "benzina"), ["milano"])) == ["milano"]
    assert set(VZ._carica_catena(C(), ("Fiat", "Panda", "benzina"), VB.catena_zone("VR"))) == set(VB.catena_zone("VR"))
    assert len(chiamate) == 2 and chiamate[0]["prov"] == sorted(VB.zone()["milano"])
    # la stima allargata e la scrittura restano dopo, sulla base della zona usata
    assert "SA.dopo_valutazione(v, t, basi[zona]" in src


# ------------------------------------------------------------------ raccolte

def test_raccolte_tengono_i_commercianti_delle_zone_nuove():
    from dealfinder.pipeline import collect as C
    from dealfinder.pipeline import lettura_completa as LC
    from dealfinder.zone import tutte
    assert LC.COMMERCIANTI_200KM is True and LC.privati_in_subito(tutte()) == frozenset()
    src = inspect.getsource(C.run)
    assert "(pv not in NORD and pv not in PROVINCE_200KM) or pv in ZONA" in src       # Massa-Carrara in mercato_nord


# ------------------------------------------------------------------ rivalutazione leggera (rivaluta_200km modo zona)

def test_rivaluta_200km_modo_zona_leggero(monkeypatch):
    from collections import Counter

    from dealfinder.pricing import rivaluta_200km as R2
    monkeypatch.setattr(scovo, "soglia", lambda p: 1000)
    sql, pause, ves_par = [], [], []

    class Conn:
        def execute(self, s, par=None):
            sql.append(s)
            righe = []
            if s.startswith("SELECT l.id, l.make"):
                righe = [{"id": 1000 * len(sql) + i, "make": f"m{i}", "model": "x", "fuel": "b"} for i in range(90)]
            return SimpleNamespace(fetchall=lambda: righe, fetchone=lambda: None, rowcount=0)

        def commit(self):
            pass

        def rollback(self):
            pass

    @contextmanager
    def connetti():
        yield Conn()

    def ves(conn, ids, fonte, pubblica=None, pausa_gruppo=0.0):
        ves_par.append((len(ids), pausa_gruppo))
        st = Counter({"mercato_zona:veneto_trentino": len(ids)})
        return SimpleNamespace(valutazioni={}, salvata={}, telefono={}, stats=st)

    class Lk:
        def acquire(self, timeout=None):
            return True

        def release(self):
            pass

    es = R2.lavoro("rivaluta_200km:zona2911:0:zona", connetti=connetti, ves=ves, fatto=lambda k: False,
                   segna=lambda k: None, finito=lambda j: None, lucchetto=Lk(), dormi=pause.append)
    assert R2.leggi_modo("rivaluta_200km:zona2911:0:zona") == "zona" and R2.leggi_modo("rivaluta_200km:a:24") == ""
    assert list(es["per_provincia"]) == list(R2.LONTANE) and es["modo"] == "zona" and es["ore"] == 0
    assert not any(s.startswith("UPDATE listings l SET stage = 'nuovo'") for s in sql)     # nessuno sblocco
    assert all(n <= R2.BLOCCO_LEGGERO and pg == R2.PAUSA_GRUPPO_LEGGERO for n, pg in ves_par)
    assert pause and set(pause) == {R2.PAUSA_BLOCCO_S}
    assert f"SET statement_timeout = '{R2.STATEMENT_TIMEOUT_S}s'" in sql and "RESET statement_timeout" in sql
    assert es["per_provincia"]["VR"]["mercato_zona"]["veneto_trentino"] == 90
    assert json.dumps(es)                                  # riga di log serializzabile
