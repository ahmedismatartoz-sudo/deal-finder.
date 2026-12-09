"""9/12 (analisi 4_sotto_soglia E1/E2/E3/E5, 1_milano_vs_torino L3, 8/12 P1/P2): confronti PULITI nel valore.

Ogni correzione toglie solo confronti sbagliati e ha il suo interruttore (default acceso, "0" = come prima):
- VB_RATA_NEGATA (E5): "no rate", "ex noleggio", "riscattata dal leasing" non fanno più scattare leasing_o_rata;
- VB_PREZZO_CONDIZIONATO (E1/L3): commercianti col prezzo valido solo con finanziamento, con permuta, passaggio
  escluso, "a partire da"... fuori dai confronti; "possibilità di finanziamento" no;
- VB_DANNO_TESTO (E2): incidente, sinistro, botta, ammaccatura, grandine... fuori dai confronti (solo confronti: l'auto
  valutata e damage_declared non cambiano);
- VB_STESSO_TIPO_VEICOLO (E3): Panda Van con Panda Van, plug-in con plug-in;
- VB_DOPPIONI_CONFRONTI (P1): la stessa auto dello stesso commerciante su Subito e AutoScout24 conta una volta;
- VB_RIPUBBLICATE_NON_VENDUTE (P2): annuncio sparito e rimesso (o ancora online) non conta come venduto.
In fondo, su Postgres vero (tests/pg_scheda.py), le due colonne di testo calcolate da GRUPPO_SQL: stesse risposte di
Python. Se Postgres non c'è, quei test non fanno nulla."""
from __future__ import annotations

import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dealfinder.core import normalize as N                 # noqa: E402
from dealfinder.core.models import Listing                 # noqa: E402
from dealfinder.pricing import base_vendute as BV          # noqa: E402
from dealfinder.pricing import valore_base as VB           # noqa: E402
from dealfinder.web import scovo                           # noqa: E402

TUTTI = ("VB_RATA_NEGATA", "VB_PREZZO_CONDIZIONATO", "VB_DANNO_TESTO", "VB_STESSO_TIPO_VEICOLO",
         "VB_DOPPIONI_CONFRONTI", "VB_RIPUBBLICATE_NON_VENDUTE")


def _c(i, prezzo, status="attivo", sel="commerciante", year=2018, km=60000, **kw):
    """Riga della base come la legge GRUPPO_SQL (con le colonne del 9/12)."""
    r = dict(id=i, source="subito", url=f"https://x/{i}", make="Fiat", model="Panda", fuel="benzina",
             version_raw="1.2 Easy", title="Fiat Panda 1.2 Easy", fuel_tipo=None,
             gearbox="manuale", power_kw=Decimal("51"), year=year, mileage_km=km, price_eur=Decimal(str(prezzo)),
             price_flags=None, seller_type=sel, status=status, province="MI", city=None, vehicle_id=None,
             danno="nessuno", problema=False, dichiarato=False, stage="", giorni_visto=Decimal("2.5"),
             giorni_sparita=Decimal("10") if status == "scomparso" else None, giorni_online=Decimal("20"),
             giorni_inizio=Decimal("30") if status == "scomparso" else Decimal("20"),
             prezzo_condizionato=False, danno_testo=False)
    r.update(kw)
    return VB.norm(r)


def _t(prezzo, **kw):
    t = dict(id=999, make="Fiat", model="Panda", fuel="benzina", gearbox="manuale", power_kw=Decimal("51"),
             version_raw="1.2 Easy", title="Fiat Panda 1.2 Easy", year=2018, mileage_km=60000,
             price_eur=Decimal(str(prezzo)), price_flags=[], seller_type="privato", province="MI",
             damage_class="nessuno", problem_search=False, stage_reason=None, targa_e_telefono=True, dichiarato=False)
    t.update(kw)
    return t


def _lst(desc, title="Fiat Panda"):
    return Listing(source="subito", source_id="1", url="https://x/1", title=title, description=desc, price_eur=6000)


# ------------------------------------------------------------------ E5: la "rata" che non c'è

RATA_FALSA = ["no rate", "non accetto rate", "no perditempo no permute no rate", "niente leasing",
              "riscattata dal leasing", "fine leasing, riscatto", "ex noleggio", "Auto ex-noleggio", "non chiedo anticipo",
              "rata finita", "nessuna rata residua", "Possibilità di finanziamento anche senza anticipo",
              "Valutiamo permute, possibilità di noleggio a lungo termine", "Possibilità di leasing per partite iva",
              "auto pagata in contanti, nessuna rata residua", "proveniente da noleggio"]
RATA_VERA = ["rata da 199 al mese", "anticipo 3000 e rate", "auto in leasing", "leasing in corso",
             "possibilità di leasing con anticipo 3000 e rata 199", "finanziamento da 150 euro"]


def test_rata_negata_passata_o_di_rito_non_e_rata(monkeypatch):
    monkeypatch.delenv("VB_RATA_NEGATA", raising=False)
    for s in RATA_FALSA:
        assert not N.rata_vera(s), s
        assert "leasing_o_rata" not in N.normalize_price(_lst(s)).price_flags, s
    for s in RATA_VERA:
        assert N.rata_vera(s), s
        assert "leasing_o_rata" in N.normalize_price(_lst(s)).price_flags, s


def test_rata_interruttore_spento_come_prima(monkeypatch):
    monkeypatch.setenv("VB_RATA_NEGATA", "0")
    for s in RATA_FALSA:
        assert N.rata_vera(s) == bool(N.RE_LEASING.search(s)), s
    assert "leasing_o_rata" in N.normalize_price(_lst("no rate")).price_flags


# ------------------------------------------------------------------ E1/L3: prezzo condizionato dei commercianti

CONDIZIONATI = ["prezzo valido con finanziamento", "Prezzo promo con finanziamento", "in caso di finanziamento",
                "Prezzo valido solo con finanziamento", "passaggio escluso", "prezzo con permuta",
                "a partire da 9.900 €", "con incentivi statali", "Prezzo + passaggio", "9.900 € con permuta",
                "Prezzo esclusa messa su strada"]
NON_CONDIZIONATI = ["possibilità di finanziamento", "finanziamenti fino a 84 mesi",
                    "Prezzo trattabile, possibilità di pagamento con finanziamento", "Valutiamo permute",
                    "TAN 5,9% TAEG 7,1%", "prezzo + IVA", "messa su strada inclusa", "disponibile a partire da lunedì",
                    "passaggio di proprietà incluso", "prezzo non vincolato al finanziamento",
                    "Possibilità di finanziamento anche senza anticipo"]


def test_prezzo_condizionato_testo():
    for s in CONDIZIONATI:
        assert N.prezzo_condizionato(s), s
    for s in NON_CONDIZIONATI:
        assert not N.prezzo_condizionato(s), s


def test_prezzo_condizionato_fuori_dai_confronti_solo_commercianti(monkeypatch):
    for v in TUTTI:
        monkeypatch.delenv(v, raising=False)
    cond = _c(1, 8000, prezzo_condizionato=True)
    assert not BV._pulita(cond)
    assert BV._pulita(_c(2, 8000, sel="privato", prezzo_condizionato=True))     # la colonna vale solo per i commercianti
    assert BV._pulita(_c(3, 8000))
    base = VB.dividi([cond] + [_c(i, 9000 + i) for i in range(10, 15)])
    assert len(base["D"]) == 5 and cond not in base["D"]
    # l'auto valutata non cambia (valore_base.pulita usa confronto=False)
    assert VB.pulita(_t(6000, prezzo_condizionato=True)) is None
    monkeypatch.setenv("VB_PREZZO_CONDIZIONATO", "0")
    assert BV._pulita(cond)
    assert "prezzo_condizionato" in BV.sql_pulizia() and "~*" not in BV._sql_condizionato()


def test_prezzo_condizionato_alza_il_valore_solo_togliendo_i_prezzi_finti(monkeypatch):
    """Simulazione del rapporto (E1): 8 commercianti, 2 col prezzo condizionato del 7% più basso. Tolti i 2, il valore
    torna quello dei prezzi veri; mai sopra (nessun ottimismo in più)."""
    for v in TUTTI:
        monkeypatch.delenv(v, raising=False)
    veri = [_c(i, p) for i, p in enumerate((15000, 15100, 15200, 15300, 15400, 15500), start=1)]
    finti = [_c(20 + i, round(p * .93), prezzo_condizionato=True) for i, p in enumerate((15050, 15250))]
    v_pulito = VB.valuta(_t(10000), VB.dividi(veri), scovo.soglia(10000))["R"]
    v_nuovo = VB.valuta(_t(10000), VB.dividi(veri + finti), scovo.soglia(10000))["R"]
    monkeypatch.setenv("VB_PREZZO_CONDIZIONATO", "0")
    v_prima = VB.valuta(_t(10000), VB.dividi(veri + finti), scovo.soglia(10000))["R"]
    assert v_nuovo == v_pulito and v_prima < v_nuovo


# ------------------------------------------------------------------ E2: danni scritti nel testo

DANNI = ["ha avuto un incidente frontale", "piccolo incidente", "un sinistro laterale", "botta sulla portiera",
         "bottarella", "ammaccatura sul cofano", "danni da grandine", "tamponata", "airbag esploso",
         "frizione da fare", "spia del motore accesa", "fap intasato", "urto frontale",
         "Auto perfetta, nessun graffio. Incidente frontale riparato"]
NON_DANNI = ["mai avuto incidenti", "non ha mai avuto incidenti", "nessun sinistro", "senza graffi né ammaccature",
             "Incidenti: nessuno", "specchietto sinistro nuovo", "lato sinistro", "esente da sinistri",
             "assicurazione furto incendio grandine", "paraurti nuovi"]


def test_danno_testo():
    for s in DANNI:
        assert N.danno_testo(s), s
    for s in NON_DANNI:
        assert not N.danno_testo(s), s


def test_danno_testo_solo_confronti_mai_lo_stato_delle_auto(monkeypatch):
    for v in TUTTI:
        monkeypatch.delenv(v, raising=False)
    # RE_PROBLEM NON si allarga: damage_declared (chi entra nel sito, danni da leggere) resta come prima
    l = N.normalize_fields(Listing(source="subito", source_id="1", url="u", make="Fiat", model="Panda",
                                   title="Fiat Panda", description="ha avuto un incidente frontale", price_eur=6000))
    assert not l.damage_declared and not N.problem_hint(l)
    v = _c(1, 7000, status="scomparso", sel="privato", danno_testo=True)
    assert not BV._pulita(v) and BV._pulita(v, confronto=False)
    assert VB.pulita(_t(6000, danno_testo=True)) is None
    base = VB.dividi([v] + [_c(10 + i, 8000 + i * 50, status="scomparso", sel="privato") for i in range(5)])
    assert len(base["V"]) == 5 and v not in base["V"]
    monkeypatch.setenv("VB_DANNO_TESTO", "0")
    assert BV._pulita(v) and "~*" not in BV._sql_danno_testo()


# ------------------------------------------------------------------ E3: stesso tipo di veicolo

def test_autocarro_e_plugin_non_mescolati(monkeypatch):
    for v in TUTTI:
        monkeypatch.delenv(v, raising=False)
    auto, van = _c(1, 9000), _c(2, 7500, version_raw="1.2 Van 2 posti", title="Fiat Panda Van N1")
    t = VB.norm(_t(6000))
    assert BV._simile(auto, t, 1, .25) and not BV._simile(van, t, 1, .25)
    assert BV._simile(van, VB.norm(_t(6000, version_raw="Van 1.2", title="Panda Van")), 1, .25)
    ib = dict(fuel="ibrida", model="Kuga")
    plug = _c(3, 30000, version_raw="2.5 PHEV 225 CV", title="Ford Kuga Plug-in", fuel_tipo="plug-in", **ib)
    mild = _c(4, 26000, version_raw="1.5 EcoBoost mild hybrid", title="Ford Kuga", fuel_tipo="mild", **ib)
    tp = VB.norm(_t(20000, version_raw="2.5 Plug-in Hybrid", title="Ford Kuga PHEV", **ib))
    assert BV._simile(plug, tp, 1, .25) and not BV._simile(mild, tp, 1, .25)
    monkeypatch.setenv("VB_STESSO_TIPO_VEICOLO", "0")
    assert BV._simile(van, t, 1, .25) and BV._simile(mild, tp, 1, .25)


# ------------------------------------------------------------------ P1: doppioni Subito / AutoScout24

def test_stessa_auto_su_due_portali_conta_una_volta(monkeypatch):
    for v in TUTTI:
        monkeypatch.delenv(v, raising=False)
    sub = _c(1, 9300, source="subito", km=61000)
    as24 = _c(2, 9100, source="autoscout24", km=61200)
    altri = [_c(10 + i, 9000 + 100 * i, km=20000 + 8000 * i) for i in range(4)]   # auto diverse (km lontani)
    base = VB.dividi([sub, as24] + altri)
    assert len(base["D"]) == 5 and as24 in base["D"] and sub not in base["D"]   # tenuto il prezzo più basso
    # stesso portale (annunci diversi), prezzo lontano, venditore o provincia diversi: auto diverse
    assert not BV.doppione(sub, _c(3, 9300, source="subito", km=61000))
    assert not BV.doppione(sub, _c(4, 11000, source="autoscout24", km=61000))
    assert not BV.doppione(sub, _c(5, 9300, source="autoscout24", km=61000, sel="privato"))
    assert not BV.doppione(sub, _c(6, 9300, source="autoscout24", km=61000, province="TO"))
    # stesso portale ma stesso veicolo riconosciuto (annuncio messo due volte): doppione
    assert BV.doppione(dict(sub, vehicle_id=5), _c(8, 9300, source="subito", km=61000, vehicle_id=5))
    monkeypatch.setenv("VB_DOPPIONI_CONFRONTI", "0")
    assert len(VB.dividi([sub, as24] + altri)["D"]) == 6


def test_doppione_non_crea_un_valore_falso(monkeypatch):
    """Rapporto 3_valutazione 2.2: 4 commercianti veri più la copia di uno sull'altro portale arrivavano a 5 confronti
    (valore e margine finti). Senza la copia: nessun valore (dati insufficienti), mai più ottimista."""
    for v in TUTTI:
        monkeypatch.delenv(v, raising=False)
    veri = [_c(i, p, km=56000 + 2000 * i) for i, p in enumerate((15500, 16000, 16500, 17000), start=1)]
    copia = _c(9, 16000, source="autoscout24", km=60000)
    v = VB.valuta(_t(11500), VB.dividi(veri + [copia]), scovo.soglia(11500))
    assert v["categoria"] == "dati_insufficienti"
    monkeypatch.setenv("VB_DOPPIONI_CONFRONTI", "0")
    assert VB.valuta(_t(11500), VB.dividi(veri + [copia]), scovo.soglia(11500)).get("M")


def test_mai_il_doppione_dell_auto_valutata(monkeypatch):
    for v in TUTTI:
        monkeypatch.delenv(v, raising=False)
    comm = [_c(i, 9000 + 100 * i, km=50000 + 3000 * i) for i in range(1, 7)]
    gemella = _c(50, 6100, source="autoscout24", km=60500, sel="commerciante")
    t = _t(6000, seller_type="commerciante", source="subito")
    v = VB.valuta(t, VB.dividi(comm + [gemella]), scovo.soglia(6000))
    assert 50 not in {c["id"] for c in v["confronti"]} and v["n_D"] == 6


# ------------------------------------------------------------------ P2: ripubblicazioni

def test_ripubblicata_non_e_venduta(monkeypatch):
    for v in TUTTI:
        monkeypatch.delenv(v, raising=False)
    kw = dict(sel="privato", city="Monza")
    vecchia = _c(1, 9000, status="scomparso", giorni_sparita=Decimal("12"), giorni_inizio=Decimal("40"), **kw)
    # rimessa 2 giorni prima di togliere la vecchia, a un prezzo più basso (-12%), vista ieri
    nuova = _c(2, 7900, giorni_inizio=Decimal("14"), giorni_visto=Decimal("1"), **kw)
    vendute = [_c(10 + i, 8000 + 100 * i, status="scomparso", km=30000 + 7000 * i, **kw) for i in range(5)]
    base = VB.dividi([vecchia, nuova] + vendute)
    assert vecchia not in base["V"] and len(base["V"]) == 5
    assert BV.ripubblicata(vecchia, nuova)
    # comparsa 36 giorni dopo la sparizione: un'altra vendita (non si tocca); altro comune o prezzo lontano: diversa
    assert not BV.ripubblicata(dict(vecchia, giorni_sparita=50.0), nuova)
    assert not BV.ripubblicata(vecchia, dict(nuova, city="Lecco"))
    assert not BV.ripubblicata(vecchia, dict(nuova, price_eur=6500.0))
    # annuncio attivo NON visto dopo la sparizione: nessuna prova
    assert not BV.ripubblicata(vecchia, dict(nuova, giorni_visto=Decimal("20")))
    # sparite tutte e due lo stesso giorno (venduta da due portali): resta una vendita (i doppioni la contano una volta)
    gemella = _c(3, 9000, status="scomparso", source="autoscout24", giorni_sparita=Decimal("12"),
                 giorni_inizio=Decimal("40"), **kw)
    assert not BV.ripubblicata(vecchia, gemella) and not BV.ripubblicata(gemella, vecchia)
    assert len([r for r in VB.dividi([vecchia, gemella])["V"]]) == 1
    # rimessa e poi sparita più tardi: conta solo l'ultima
    poi_venduta = dict(nuova, status="scomparso", giorni_sparita=Decimal("3"))
    assert BV.ripubblicata(vecchia, poi_venduta) and not BV.ripubblicata(poi_venduta, vecchia)
    monkeypatch.setenv("VB_RIPUBBLICATE_NON_VENDUTE", "0")
    assert vecchia in VB.dividi([vecchia, nuova] + vendute)["V"]


def test_commerciante_ancora_sull_altro_portale_non_ha_venduto(monkeypatch):
    for v in TUTTI:
        monkeypatch.delenv(v, raising=False)
    tolta_as24 = _c(1, 12000, status="scomparso", source="autoscout24", giorni_sparita=Decimal("8"),
                    giorni_inizio=Decimal("50"))
    ancora_su_subito = _c(2, 12000, source="subito", giorni_inizio=Decimal("55"), giorni_visto=Decimal("1"))
    assert BV.ripubblicata(tolta_as24, ancora_su_subito)
    assert tolta_as24 not in VB.dividi([tolta_as24, ancora_su_subito])["V"]


def test_righe_senza_colonne_nuove_come_prima(monkeypatch):
    """Righe senza le colonne del 9/12 (chiamate vecchie, test): nessuna pulizia in più, nessun errore."""
    for v in TUTTI:
        monkeypatch.delenv(v, raising=False)
    righe = [_c(i, 9000 + i) for i in range(6)] + [_c(20 + i, 8000, status="scomparso", sel="privato") for i in range(5)]
    for r in righe:
        for k in ("source", "vehicle_id", "city", "title", "giorni_inizio", "prezzo_condizionato", "danno_testo"):
            r.pop(k, None)
    base = VB.dividi(righe)
    assert len(base["D"]) == 6 and len(base["V"]) == 5


# ------------------------------------------------------------------ Postgres vero: colonne di GRUPPO_SQL

_C: dict = {}


def _pg():
    if "c" not in _C:
        try:
            import pg_scheda as P
            c = P.nuovo_db("confronti_0912")
            if c is not None:
                P.migra_tutte(c)
        except Exception:
            c = None
        _C["c"] = c
    c = _C["c"]
    if c is not None:
        c.execute("DELETE FROM listings")
    return c


def _ins(c, n, prezzo, desc, sel="commerciante", status="attivo", source="subito", km=60000, sparita=None,
         inizio=20, visto=1, titolo="Fiat Panda 1.2", versione="1.2 Easy") -> int:
    return c.execute(
        "INSERT INTO listings (source, source_id, url, title, description, version_raw, make, model, fuel, gearbox, "
        "power_kw, year, mileage_km, price_eur, province, region, seller_type, status, damage_class, first_seen_at, "
        "last_seen_at, last_checked_at, disappeared_at) VALUES (%s, %s, %s, %s, %s, %s, 'fiat', 'panda', 'benzina', "
        "'manuale', 51, 2018, %s, %s, 'MI', 'lombardia', %s, %s, 'nessuno', now() - make_interval(days => %s), "
        "now() - make_interval(days => %s), now() - make_interval(days => %s), "
        "CASE WHEN %s::int IS NULL THEN NULL ELSE now() - make_interval(days => %s::int) END) RETURNING id",
        (source, f"c{n}", f"https://x/c{n}", titolo, desc, versione, km, prezzo, sel, status, inizio, visto, visto,
         sparita, sparita)).fetchone()["id"]


def test_postgres_colonne_uguali_a_python():
    c = _pg()
    if c is None:
        return
    frasi = CONDIZIONATI + NON_CONDIZIONATI + DANNI + NON_DANNI
    for i, f in enumerate(frasi):
        _ins(c, i, 9000, f)
        _ins(c, 1000 + i, 9000, f, sel="privato")
    righe = c.execute("SELECT l.description, l.seller_type, " + BV.SQL_PULIZIA + " FROM listings l").fetchall()
    assert len(righe) == 2 * len(frasi)
    for r in righe:
        atteso_c = r["seller_type"] == "commerciante" and N.prezzo_condizionato(r["description"])
        assert bool(r["prezzo_condizionato"]) == atteso_c, r["description"]
        assert bool(r["danno_testo"]) == N.danno_testo(r["description"]), r["description"]


def test_postgres_carica_toglie_i_confronti_sbagliati(monkeypatch):
    for v in TUTTI:
        monkeypatch.delenv(v, raising=False)
    c = _pg()
    if c is None:
        return
    buoni = [_ins(c, i, 9000 + 100 * i, "Auto in ordine, possibilità di finanziamento", km=40000 + 5000 * i)
             for i in range(5)]
    cond = _ins(c, 10, 8300, "Prezzo valido solo con finanziamento", km=61000)
    danno = _ins(c, 11, 7800, "piccolo incidente posteriore", km=62000)
    van = _ins(c, 12, 7000, "Autocarro", km=63000, titolo="Fiat Panda Van", versione="Van 2 posti")
    copia = _ins(c, 13, 9050, "", source="autoscout24", km=40500)            # copia del primo buono (9.000)
    vecchia = _ins(c, 14, 8800, "Vendo Panda", sel="privato", status="scomparso", sparita=10, inizio=40, km=70000)
    _ins(c, 15, 8200, "Vendo Panda, prezzo ribassato", sel="privato", inizio=12, visto=1, km=70100)   # rimessa
    base = VB.carica(c, "fiat", "panda", "benzina", "milano")
    ids_d = {r["id"] for r in base["D"]}
    # restano i 5 buoni (la frase di rito "possibilità di finanziamento" non esclude) e il van, che è pulito ma non è
    # mai simile alla Panda auto; fuori prezzo condizionato, incidente e la copia su AutoScout24
    assert ids_d == set(buoni) | {van}
    assert cond not in ids_d and danno not in ids_d and copia not in ids_d
    assert vecchia not in {r["id"] for r in base["V"]}
    t = VB.norm(_t(6000))
    r_van = next(r for r in base["D"] if r["id"] == van)
    assert not BV._simile(r_van, t, 2, .4)
    assert all(BV._simile(r, t, 2, .4) for r in base["D"] if r["id"] in buoni[1:])
