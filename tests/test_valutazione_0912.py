"""9/12 notte (cliente: "più auto sul sito, in modo preciso, senza cambiare le regole"), tema VALUTAZIONE.

1. L2 "entrata_nel_sito" (pricing/valutazione.py): una valutazione nuova che porta l'auto sul sito con le regole di
   sempre (valore prudente, stessi minimi di confronti, margine alla soglia) si scrive subito anche con un confronto
   in meno, come già "uscita_dal_sito" per i peggioramenti. Mai con ripiego, allargata, pochi confronti o sotto soglia.
   Interruttore VB_ENTRATA_NEL_SITO=0.
2. E4 "un danno, un costo" (pricing/policy_v2.costi): lo stesso danno nei ricambi e nei difetti letti dall'AI si toglie
   una volta (il maggiore), mai un danno diverso. Interruttore VB_UN_DANNO_UN_COSTO=0.
3. Ricerche notturne dei confronti (pricing/confronti_mirati.py) nella zona giusta per le 12 province lontane e Roma.
   Interruttore VB_CONFRONTI_NOTTE_ZONA=0.
"""
from __future__ import annotations

import os
import sys
from collections import Counter
from datetime import datetime, timezone
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dealfinder import regole as RG                       # noqa: E402
from dealfinder.pricing import confronti_mirati as CM     # noqa: E402
from dealfinder.pricing import policy_v2 as P             # noqa: E402
from dealfinder.pricing import valore_base as VB          # noqa: E402
from dealfinder.pricing import valutazione as VZ          # noqa: E402

ORA = datetime.now(timezone.utc)


# ------------------------------------------------------------------ 1. L2 entrata_nel_sito

def _buona(**kw):
    v = {"metodo": "base_vendute", "categoria": "opportunita", "M_fonte": "commercianti", "fonte_base": "commercianti",
         "n": 5, "livello": 1, "margine": 2500, "soglia": 1500, "prudenza": {"fragile": False}}
    v.update(kw)
    return v


def _salvata(categoria="non_conveniente", n=6):
    return {"n": n, "impronta_auto": "a", "impronta_regole": "r", "computed_at": ORA, "metodo": "base_vendute",
            "categoria": categoria, "zona": "milano"}


def test_entra_nel_sito_valida_con_le_regole(monkeypatch):
    monkeypatch.delenv("VB_ENTRATA_NEL_SITO", raising=False)
    vb = RG.regole().valore_base
    assert VZ.entra_nel_sito(_buona(n=vb.n_min))
    assert VZ.entra_nel_sito(_buona(categoria="candidato", M_fonte="vendute"))
    assert VZ.entra_nel_sito(_buona(margine=1500, soglia=1500))                     # alla soglia esatta
    assert VZ.entra_nel_sito(_buona(n=vb.n_min_fragile, prudenza={"fragile": True}))


def test_entra_nel_sito_mai_con_regole_piu_larghe(monkeypatch):
    monkeypatch.delenv("VB_ENTRATA_NEL_SITO", raising=False)
    vb = RG.regole().valore_base
    assert not VZ.entra_nel_sito(_buona(n=vb.n_min - 1))                            # sotto il minimo di confronti
    assert not VZ.entra_nel_sito(_buona(n=vb.n_min_fragile - 1, prudenza={"fragile": True}))   # fragile: 8
    assert not VZ.entra_nel_sito(_buona(livello=2, n=vb.n_min_livello2 - 1))
    assert not VZ.entra_nel_sito(_buona(M_fonte="ripiego", fonte_base="ripiego:unione"))      # mai il ripiego
    assert not VZ.entra_nel_sito(_buona(M_fonte="allargata", fonte_base="allargata:italia"))  # mai l'allargata
    assert not VZ.entra_nel_sito(_buona(margine=1400, soglia=1500))                 # sotto soglia
    assert not VZ.entra_nel_sito(_buona(categoria="candidato", margine=1200, da_trattare={"sconto": 300}))
    assert not VZ.entra_nel_sito(_buona(categoria="non_conveniente"))
    assert not VZ.entra_nel_sito(_buona(metodo="mediana"))                          # calcolo di prima
    assert not VZ.entra_nel_sito(_buona(serve_controllo_ai=True))
    assert not VZ.entra_nel_sito(_buona(giudice_mancante=True))
    assert not VZ.entra_nel_sito(_buona(margine=None))
    assert not VZ.entra_nel_sito(None)


def test_entra_nel_sito_interruttore(monkeypatch):
    monkeypatch.setenv("VB_ENTRATA_NEL_SITO", "0")
    assert not VZ.entra_nel_sito(_buona())
    monkeypatch.setenv("VB_ENTRATA_NEL_SITO", "1")
    assert VZ.entra_nel_sito(_buona())


def test_deve_scrivere_entrata_nel_sito():
    # il caso del rapporto: salvata "non conveniente" con 6 confronti, nuova buona con 5
    kw = dict(metodo_nuovo="base_vendute", categoria_nuova="opportunita")
    assert VZ.deve_scrivere(_salvata(), 5, "a", "r", ORA, 36, **kw) == (False, "meno_confronti")
    assert VZ.deve_scrivere(_salvata(), 5, "a", "r", ORA, 36, entrata=True, **kw) == (True, "entrata_nel_sito")
    # salvata già sul sito: niente scorciatoia (la guardia di sempre)
    assert VZ.deve_scrivere(_salvata("candidato"), 5, "a", "r", ORA, 36, entrata=True, **kw) == (False, "meno_confronti")
    # nuova non buona: entrata non vale (chi chiama non la passa mai, ma anche se la passasse)
    assert VZ.deve_scrivere(_salvata(), 5, "a", "r", ORA, 36, entrata=True, metodo_nuovo="base_vendute",
                            categoria_nuova="non_conveniente") == (False, "meno_confronti")
    # il caso opposto resta com'era
    assert VZ.deve_scrivere(_salvata("opportunita", 9), 5, "a", "r", ORA, 36, metodo_nuovo="base_vendute",
                            categoria_nuova="non_conveniente") == (True, "uscita_dal_sito")
    # con più confronti si scrive come sempre
    assert VZ.deve_scrivere(_salvata(), 7, "a", "r", ORA, 36, **kw) == (True, "dati_pari_o_piu")


def test_sql_ha_la_condizione_di_entrata():
    assert "EXCLUDED.categoria = ANY(%s) AND COALESCE(valutazioni_policy.categoria, '') <> ALL(%s)" in VZ.UPSERT_SQL


def test_postgres_entrata_nel_sito_con_meno_confronti():
    import test_valore_base as TVB
    c = TVB._pg()
    if c is None:
        return
    lid = TVB._ins(c, 6000, sel="privato")
    assert VZ._scrivi(c, lid, {"categoria": "non_conveniente", "n": 6, "M": 7000, "margine": 1000,
                               "metodo": "base_vendute"}, None, "a", "r", "test", 36)
    buona = {"categoria": "opportunita", "n": 5, "M": 9000, "margine": 3000, "metodo": "base_vendute"}
    assert not VZ._scrivi(c, lid, buona, None, "a", "r", "test", 36)                 # senza entrata: guardia
    assert VZ._scrivi(c, lid, buona, None, "a", "r", "test", 36, entrata=True)       # entrata: scritta subito
    assert c.execute("SELECT categoria FROM valutazioni_policy WHERE listing_id=%s", (lid,)).fetchone()["categoria"] \
        == "opportunita"
    # salvata ora buona: un'altra buona con meno confronti NON passa con entrata (già sul sito)
    assert not VZ._scrivi(c, lid, dict(buona, categoria="candidato", n=4), None, "a", "r", "test", 36, entrata=True)


# ------------------------------------------------------------------ 2. E4 un danno, un costo

def _t(motivo, cd=400, hi=300, items=None, danno="leggero"):
    items = items if items is not None else [{"part": "paraurti_anteriore", "action": "sostituire"},
                                             {"part": "specchietto", "side": "sx", "action": "sostituire"}]
    return {"price_eur": 6000, "damage_class": danno, "parts_cost_low": hi - 50, "parts_cost_high": hi,
            "costo_difetti": cd, "difetti_motivo": motivo, "damage_items": items}


def _cfg():
    return P.PolicyConfig(RG.regole())


def test_stesso_danno_tolto_una_volta(monkeypatch):
    monkeypatch.delenv("VB_UN_DANNO_UN_COSTO", raising=False)
    cs = P.costi(_t("paraurti graffiato e specchietto rotto"), 9000, _cfg())
    gia = cs["voci"]["ricambi"]["euro"] + cs["voci"].get("manodopera", {}).get("euro", 0)
    assert cs["ripristino"] == max(gia, 400)                                        # il maggiore, non la somma
    assert cs["voci"]["difetti"]["stesso_danno_dei_ricambi"] and cs["voci"]["difetti"]["costo_letto"] == 400
    # difetti più alti dei ricambi: resta il costo dei difetti
    cs = P.costi(_t("paraurti anteriore da sostituire", cd=900), 9000, _cfg())
    assert cs["ripristino"] == max(gia, 900)
    # difetti più bassi: la voce resta a 0 € (il sito sa che il difetto è già tolto: costo_difetti_incluso)
    cs = P.costi(_t("specchietto sx rotto", cd=100), 9000, _cfg())
    assert cs["ripristino"] == gia and "difetti" in cs["voci"] and cs["voci"]["difetti"]["euro"] == 0
    # damage_items come testo JSON (colonna letta senza decodifica)
    import json
    cs = P.costi(_t("paraurti e specchietto", items=json.dumps(_t("")["damage_items"])), 9000, _cfg())
    assert cs["ripristino"] == max(gia, 400)


def test_danni_diversi_restano_sommati(monkeypatch):
    monkeypatch.delenv("VB_UN_DANNO_UN_COSTO", raising=False)
    somma = 300 + 400
    for motivo in ("paraurti rotto e frizione da fare",          # frizione non è nei ricambi
                   "graffi sulla fiancata",                       # danno generico: nessun pezzo
                   "paraurti graffiato e ammaccature",            # nome di danno generico: in dubbio si somma
                   "spia motore accesa",
                   "cambio rumoroso",
                   "faro rotto",                                  # faro non prezzato
                   "", None):
        assert P.costi(_t(motivo), 9000, _cfg())["ripristino"] == somma, motivo
    # paraurti da RIPARARE: nessun ricambio prezzato per il paraurti, il difetto è un altro costo
    cs = P.costi(_t("paraurti graffiato", items=[{"part": "paraurti_anteriore", "action": "riparare"}]), 9000, _cfg())
    assert cs["ripristino"] == somma
    # nessun ricambio (0 €): il difetto si toglie intero come prima
    assert P.costi(_t("paraurti graffiato", hi=0), 9000, _cfg())["ripristino"] == 400


def test_guasto_nei_ricambi_e_nei_difetti(monkeypatch):
    monkeypatch.delenv("VB_UN_DANNO_UN_COSTO", raising=False)
    t = _t("frizione da sostituire", cd=800, hi=500, items=[{"part": "frizione", "action": "sostituire"}])
    assert P.costi(t, 9000, _cfg())["ripristino"] == 800


def test_un_danno_un_costo_interruttore(monkeypatch):
    monkeypatch.setenv("VB_UN_DANNO_UN_COSTO", "0")
    cs = P.costi(_t("paraurti graffiato e specchietto rotto"), 9000, _cfg())
    assert cs["ripristino"] == 700 and "stesso_danno_dei_ricambi" not in cs["voci"]["difetti"]


def test_valore_base_segna_difetto_incluso_anche_a_zero(monkeypatch):
    """Il sito (sito_regole.t_margine_sito) non toglie di nuovo il difetto se la valutazione l'ha già incluso: con il
    difetto coperto dai ricambi la voce resta (a 0 €) e costo_difetti_incluso resta vero."""
    monkeypatch.delenv("VB_UN_DANNO_UN_COSTO", raising=False)
    cs = P.costi(_t("specchietto rotto", cd=100), 9000, _cfg())
    voci = {k: x for k, x in cs["voci"].items() if k != "costi_commerciante"}
    assert voci.get("difetti")                     # = condizione di valore_base._valuta per costo_difetti_incluso


# ------------------------------------------------------------------ 3. ricerche notturne nella zona giusta

def test_zona_notte_province_lontane(monkeypatch):
    monkeypatch.delenv("VB_CONFRONTI_NOTTE_ZONA", raising=False)
    assert CM.zona_notte("VR") == "veneto_trentino" and CM.zona_notte("GE") == "liguria"
    assert CM.zona_notte("MO") == "emilia" and CM.zona_notte("AO") == "aosta_torino"
    # Milano, Brescia (mercato locale, già in Lombardia), Torino, Ravenna: come prima
    assert [CM.zona_notte(p) for p in ("MI", "BS", "TO", "RA", None)] == ["milano", "milano", "torino", "ravenna",
                                                                          "milano"]
    assert CM.regioni_zona("veneto_trentino") == ["veneto", "trentino-alto-adige"]
    assert CM.regioni_zona("milano") == ["lombardia"] and CM.regioni_zona("torino") == ["piemonte"]
    assert CM.cap_zona("liguria") == ("16121", 150) and CM.cap_zona("milano") == ("20121", 100)
    pr = CM.province_notte("veneto_trentino")
    assert {"VR", "VI", "TN"} <= pr and "MI" not in pr and "PD" not in pr      # mai fuori dalle province del sito
    assert CM.province_notte("milano") == set(VB.zone()["milano"])
    assert {"VR", "GE", "MO", "AO"} <= set(CM.province_righe_notte())


def test_zona_notte_interruttore(monkeypatch):
    monkeypatch.setenv("VB_CONFRONTI_NOTTE_ZONA", "0")
    assert CM.zona_notte("VR") == "milano" and CM.regioni_zona("liguria") == ["lombardia"]
    assert CM.cap_zona("roma") == ("20121", 100)
    assert CM.province_notte("liguria") == set(VB.zone()["milano"])
    assert "VR" not in CM.province_righe_notte()
    assert CM.province_righe_notte() == sorted(VB.province_sito())


def test_roma_cercata_nel_lazio(monkeypatch):
    monkeypatch.delenv("VB_CONFRONTI_NOTTE_ZONA", raising=False)
    from dealfinder.web import sito_regole as SR
    monkeypatch.setattr(SR, "ROMA_SITO", frozenset({"RM", "LT", "FR", "VT", "RI", "TR", "AQ"}))
    assert CM.zona_notte("RM") == "roma"
    assert CM.regioni_zona("roma") == ["lazio"] and CM.cap_zona("roma") == ("00191", 100)
    assert CM.province_notte("roma") == set(SR.ROMA_SITO)
    g = {"zona": "roma", "make": "Fiat", "model": "Panda", "anno_da": 2016, "anno_a": 2020}
    u = CM.url_autoscout("https://as", "fiat/panda", g, 1)
    assert "zip=00191&zipr=100" in u and "20121" not in u


class _Sub:
    def __init__(self):
        self.chiamate = []

    def _api(self, p):
        self.chiamate.append(p)
        return SimpleNamespace(status_code=200, json=lambda: {"ads": []})

    def pause(self):
        pass


def test_subito_nelle_regioni_della_zona(monkeypatch):
    monkeypatch.delenv("VB_CONFRONTI_NOTTE_ZONA", raising=False)
    from dealfinder.collectors import subito as S
    g = {"zona": "veneto_trentino", "make": "Fiat", "model": "Panda", "anno_da": 2016, "anno_a": 2020}
    sub, st = _Sub(), Counter()
    CM.cerca_subito(sub, g, 2, st)
    assert [p["r"] for p in sub.chiamate] == [S.REGION_CODES["veneto"], S.REGION_CODES["trentino-alto-adige"]]
    sub = _Sub()
    CM.cerca_subito(sub, dict(g, zona="milano"), 2, Counter())
    assert [p["r"] for p in sub.chiamate] == [S.REGION_CODES["lombardia"]]          # come prima
    u = CM.url_autoscout("https://as", "fiat/panda", g, 1)
    assert "zip=37121&zipr=100" in u


def test_subito_blocco_ferma_anche_le_altre_regioni(monkeypatch):
    monkeypatch.delenv("VB_CONFRONTI_NOTTE_ZONA", raising=False)

    class Bloccato(_Sub):
        def _api(self, p):
            self.chiamate.append(p)
            return SimpleNamespace(status_code=403, json=lambda: {})
    sub, st = Bloccato(), Counter()
    CM.cerca_subito(sub, {"zona": "veneto_trentino", "make": "Fiat", "model": "Panda", "anno_da": 2016,
                          "anno_a": 2020}, 2, st)
    assert len(sub.chiamate) == 1 and st["subito:bloccato"] == 1


def test_notte_raggruppa_verona_con_la_sua_zona(monkeypatch):
    import test_confronti_notte as TC
    monkeypatch.delenv("VB_CONFRONTI_NOTTE_ZONA", raising=False)

    class Conn(TC.Conn):
        def execute(self, sql, p=None):
            if "vp.dati->'priorita_raccolta'" in " ".join(str(sql).split()):
                self.par_notte = p
            return super().execute(sql, p)
    sg = __import__("dealfinder.web.scovo", fromlist=["soglia"]).soglia(6000)
    auto = [TC._auto(1, model="Punto", stima=6000 + 3 * sg, prov="VR"),
            TC._auto(2, model="Punto", stima=6000 + 2 * sg, prov="MI")]
    conn = Conn(auto)
    visti = []

    def cerca_sub(g, n, st):
        visti.append(g["zona"])
        return []
    prov_salva = {}

    def salva(c, trovati, g, prov, st):
        prov_salva[g["zona"]] = set(prov)
        return set()
    TC._acceso(monkeypatch)
    CM._tabella_fatta[0] = False
    try:
        out = CM.notte(connetti=lambda: conn, cerca_sub=cerca_sub, cerca_as=lambda g, n, st: [],
                       rivaluta=lambda *a, **k: None, riapri=lambda c: Counter(), salva_fn=salva)
    finally:
        TC._spegni_lettore()
        CM._tabella_fatta[0] = False
    assert "VR" in conn.par_notte["prov"]
    assert sorted(visti) == ["milano", "veneto_trentino"] and out["gruppi"] == 2
    assert "VR" in prov_salva["veneto_trentino"] and "MI" not in prov_salva["veneto_trentino"]
    assert out.get("gruppi_zona:veneto_trentino") == 1
