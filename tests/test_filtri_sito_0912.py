"""9/12 (analisi 0912: imbuto T1/T4, controlli P3/P5, durata A/C): filtri del sito più precisi e pagina dell'elenco.

- P5/T4: "privato_con_segni_da_rivenditore" non scatta più sulla storia dell'auto ("tagliandi in concessionaria
  ufficiale", "acquistata presso autosalone"); le frasi sul venditore restano segni. VB_SEGNI_RIVENDITORE_STORIA.
- P3: "testo_pagamento_estero" capisce la negazione ("no spedizioni", "niente western union"); le frasi da truffa vere
  restano segnali (mai più permissivo). VB_TRUFFA_NEGAZIONE.
- T1: scheda fatta con pv.M quando la vecchia riga valuations non ha la mediana (VB_SCHEDA_DA_PV); auto fuori per sola
  freschezza contate nel "passo_0" del SITO_FUNNEL e messe in testa al rinfresco (VB_PASSO_0, VB_RINFRESCO_PRIORITARI).
- C: un elenco tagliato per memoria non sostituisce quello completo di prima (VB_ELENCO_TAGLIATO_TIENI).
- A: pagina "N entro 100 km · M in totale" e pulsante "Mostra anche le altre N auto oltre 100 km"
  (VB_MOSTRA_OLTRE_RAGGIO); il raggio di base resta 100 km.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import time

import pytest

from dealfinder.pipeline import tempo_reale as tr
from dealfinder.web import app as A
from dealfinder.web import scovo
from dealfinder.web import sito_regole as SR

QUI = os.path.dirname(os.path.abspath(__file__))
JS = os.path.join(QUI, "..", "dealfinder", "web", "static", "scovo", "app.js")


@pytest.fixture
def env(monkeypatch):
    def set_(k, v):
        monkeypatch.setenv(k, v)
    return set_


# ------------------------------------------------------------------ P5 / T4: segni da rivenditore
PRIVATI = [
    "Vendo per inutilizzo, tagliandi in concessionaria ufficiale, gomme nuove",
    "Auto acquistata presso autosalone nel 2019, unico proprietario",
    "Sempre tagliandata in concessionaria autorizzata, libretto service",
    "comprata nuova in concessionaria ufficiale Fiat",
    "Acquistata in autosalone. Vendo per passaggio a auto più grande",
    "manutenzione regolare in concessionaria ufficiale",
]
RIVENDITORI = [
    "Visibile presso il nostro autosalone di Monza",
    "la nostra concessionaria offre finanziamenti",
    "Autosalone Rossi vende Fiat Panda",
    "Concessionaria ufficiale Fiat: Panda km 0",
    "Acquistata in concessionaria ufficiale. Garanzia 12 mesi",
    "siamo rivenditori, IVA esposta",
    "auto disponibile presso autosalone, vieni a trovarci",
    "Prezzo IVA esposta",
    "Rossi S.r.l. vende",
]


def test_segni_rivenditore_non_scattano_sulla_storia_dell_auto():
    for t in PRIVATI:
        assert not A.segni_commerciante(t), t
        assert A._SEGNI_COMMERCIANTE.search(t), t          # prima scattavano
        assert A._dal_testo(t, None)["segni_commerciante"] is False, t


def test_segni_rivenditore_restano_sulle_frasi_del_venditore():
    for t in RIVENDITORI:
        assert A.segni_commerciante(t), t
        assert A._dal_testo(t, None)["segni_commerciante"] is True, t
    assert not A.segni_commerciante("") and not A.segni_commerciante(None)
    assert not A.segni_commerciante("tagliandata, gomme nuove, visibile a Monza")


def test_segni_rivenditore_interruttore(env):
    env("VB_SEGNI_RIVENDITORE_STORIA", "0")
    for t in PRIVATI:
        assert A.segni_commerciante(t), t                   # come prima
    for t in RIVENDITORI:
        assert A.segni_commerciante(t), t


def test_regola_venditore_invariata():
    # la regola resta: un privato con segni da rivenditore esce; senza segni entra
    base = {"tel": True, "seller_type": "privato", "provincia": "MI"}
    it = {"id": 1, "prezzo": 5000, "_r": dict(base, segni_commerciante=True)}
    assert SR.r_venditore(it, SR.Regole()) == "privato_con_segni_da_rivenditore"


# ------------------------------------------------------------------ P3: pagamento estero con la negazione
NEGATE = [
    "no perditempo, no spedizioni, no permute",
    "Non effettuo spedizioni",
    "ritiro a mano, no corriere",
    "Niente western union, solo di persona",
    "Diffidate da chi chiede bonifico anticipato",
    "non spedisco",
    "no spedizioni o corriere",
    "niente spedizioni, no western union, no paypal amici",
    "NON SI EFFETTUANO SPEDIZIONI",
    "nessuna spedizione",
    "Non chiedo caparra per bloccarla, venite a vederla",
]
VERE = [
    "spedisco con corriere in tutta Italia",
    "pagamento con western union",
    "bonifico estero anticipato",
    "corriere con pagamento anticipato",
    "chiedo caparra con bonifico prima di vedere l'auto",
    "l'auto si trova in Germania, spedizione con corriere",
    "la macchina si trova in Germania",
    "sono militare in missione",
    "se non puoi venire spedisco con corriere",           # "non" lontano: segnale
    "no caparra, bonifico prima di vedere",                # pezzo vero dopo un pezzo negato
    "nessun problema per la spedizione",
    "non posso mostrarla spedisco con corriere",
    "no perditempo, spedizione in tutta Italia",
    "no perditempo pagamento con western union",
    "Non trattabile. Spedizione con corriere",
    "no permute spedisco ovunque",
    "Non effettuo spedizioni, pagamento con western union",
    "no spedizioni con bonifico anticipato",
    "non sono in Italia, la macchina si trova in Germania",
    "non vivo più in Italia, vivo in Germania",
]


def test_truffa_negazioni_non_sono_segnali():
    for t in NEGATE:
        assert SR.TRUFFA_RE.search(t), t                     # prima scattavano
        assert not SR.testo_truffa(t), t


def test_truffa_frasi_vere_restano_segnali():
    for t in VERE:
        assert SR.testo_truffa(t), t
    assert not SR.testo_truffa("tagliandata, gomme nuove, visibile a Monza")
    assert not SR.testo_truffa(None) and not SR.testo_truffa("")


def test_truffa_mai_piu_permissiva_di_prima():
    # tutto ciò che il nuovo controllo segnala lo segnalava anche il vecchio; e ogni frase vera resta segnalata
    for t in NEGATE + VERE:
        if SR.testo_truffa(t):
            assert SR.TRUFFA_RE.search(t), t


def test_truffa_interruttore(env):
    env("VB_TRUFFA_NEGAZIONE", "0")
    for t in NEGATE + VERE:
        assert SR.testo_truffa(t), t                        # come prima


def test_truffa_nel_testo_dell_elenco():
    assert A._dal_testo("no spedizioni, no permute", None)["testo_truffa"] is False
    assert A._dal_testo("spedisco con corriere, pagamento anticipato", None)["testo_truffa"] is True


# ------------------------------------------------------------------ T1: scheda con pv.M e passo_0
def _riga(**kw):
    r = {"id": 7, "source": "subito", "url": "u", "title": "Fiat Panda", "make": "fiat", "model": "panda",
         "year": 2016, "mileage_km": 80000, "fuel": "benzina", "price_eur": 5000, "damage_class": "nessuno",
         "stage_reason": "opportunita", "private_median": None, "resale_median_private": None, "resale_median": None,
         "parts_cost_low": None, "parts_cost_high": None, "n_comparables": 10, "confidence": 0.8,
         "engine_version": "x", "pv": {"M": 8000, "margine": 2500, "categoria": "opportunita"}, "opens": 0,
         "opened_by_me": False, "n_photos": 5, "top": False}
    r.update(kw)
    return r


@pytest.fixture
def pv2(monkeypatch):
    monkeypatch.setattr(scovo, "POLICY_SITO", "pv2")


def test_scheda_con_valutazione_nuova_senza_vecchia_mediana(pv2):
    it = scovo.item(_riga())
    assert it and it["mercato"] == 8000 and it["prezzo"] == 5000
    assert scovo.motivo_senza_scheda(_riga()) is None
    # senza pv.M resta fuori come prima
    assert scovo.item(_riga(pv=None)) is None
    assert scovo.motivo_senza_scheda(_riga(pv=None)) == "senza_mercato"
    # danni senza stima dei pezzi: fuori come prima (zona grigia G3)
    assert scovo.item(_riga(damage_class="medio")) is None
    assert scovo.motivo_senza_scheda(_riga(damage_class="medio")) == "danni_senza_stima"
    assert scovo.motivo_senza_scheda(_riga(price_eur=None)) == "senza_prezzo"
    # con la vecchia mediana: come prima
    assert scovo.item(_riga(private_median=7000))["mercato"] == 8000


def test_scheda_da_pv_interruttore(pv2, env):
    env("VB_SCHEDA_DA_PV", "0")
    assert scovo.item(_riga()) is None
    assert scovo.motivo_senza_scheda(_riga()) == "senza_mercato"


def test_prioritari_rinfresco_e_conteggi():
    s = scovo.soglia(5000)
    righe = [
        {"id": 1, "categoria": "opportunita", "prov": "MI", "telefono_ok": True, "seller_type": "privato",
         "price_eur": 5000, "margine": s + 100},                                  # privato col numero sopra soglia
        {"id": 2, "categoria": "opportunita", "prov": "MI", "telefono_ok": None, "seller_type": "privato",
         "price_eur": 5000, "margine": s + 900},                                  # sopra soglia, numero non letto
        {"id": 3, "categoria": "candidato", "prov": "BG", "telefono_ok": True, "seller_type": "commerciante",
         "price_eur": 5000, "margine": s - 300},                                  # buona sotto soglia
        {"id": 4, "categoria": "opportunita", "prov": "MI", "telefono_ok": False, "seller_type": "privato",
         "price_eur": 5000, "margine": s + 2000},                                 # senza numero: no
        {"id": 5, "categoria": "opportunita", "prov": "PD", "telefono_ok": True, "seller_type": "privato",
         "price_eur": 5000, "margine": s + 2000},                                 # fuori zona: no
        {"id": 6, "categoria": "non_conveniente", "prov": "MI", "telefono_ok": True, "seller_type": "privato",
         "price_eur": 5000, "margine": 0},                                        # non buona: no
        {"id": 7, "categoria": None, "top": True, "prov": "MI", "telefono_ok": True, "seller_type": "privato",
         "price_eur": 5000, "margine": s + 50},                                   # tra le top: buona
    ]
    ids, conti = scovo.prioritari_rinfresco(righe, ["opportunita", "candidato"], {"MI", "BG"})
    assert ids == [1, 7, 2, 3]
    assert conti == {"fuori_freschezza": 7, "fuori_freschezza_buone": 6, "fuori_freschezza_prioritarie": 4,
                     "fuori_freschezza_privati_sopra_soglia": 2}


def _r(i, ore, cat="opportunita", prov="MI", tel=True, margine=1000):
    return {"id": i, "source": "subito", "url": "u", "price_eur": 5000, "telefono_ok": tel, "prov": prov, "ore": ore,
            "categoria": cat, "margine": margine, "top": False}


def test_ordine_rinfresco_prioritari_dopo_il_sito():
    righe = [_r(1, 130), _r(2, 140, margine=9000), _r(3, 125, prov="RE"), _r(4, 200, cat="non_conveniente"),
             _r(5, 110), _r(6, 150, tel=False)]
    prima = [r["id"] for r in tr.ordina_rinfresco(righe, {4}, {"MI"}, adesso=1e9, tentati={}, fresc=120)]
    dopo = [r["id"] for r in tr.ordina_rinfresco(righe, {4}, {"MI"}, adesso=1e9, tentati={}, fresc=120,
                                                 prioritari=[3, 2, 6])]
    assert prima == [4, 5, 1, 2, 3]
    assert dopo == [4, 3, 2, 5, 1]           # 3 e 2 subito dopo il sito; 6 senza numero resta fuori
    assert [r["id"] for r in tr.ordina_rinfresco(righe, {4}, {"MI"}, adesso=1e9, tentati={}, fresc=120,
                                                 prioritari=())] == prima


def test_passo_0_nel_sito_funnel(caplog):
    car = {"lista": 10, "p0_fuori_freschezza": 12, "p0_fuori_freschezza_buone": 5, "p0_senza_scheda_senza_mercato": 2,
           "p0_scheda_da_pv": 3}
    assert SR.passo_0(car) == {"fuori_freschezza": 12, "fuori_freschezza_buone": 5, "scheda_da_pv": 3,
                               "senza_scheda_senza_mercato": 2}
    assert SR.passo_0({"lista": 3}) == {} and SR.passo_0(None) == {}
    it = {"id": 1, "prezzo": 5000, "anno": 2015, "km": 90000, "carb": "Diesel", "fonte": "Subito",
          "pv": {"categoria": "opportunita", "M": 8000, "R": 8200, "R_finale": 8200, "margine": 3000,
                 "totale_costi": 200, "n": 10},
          "_r": {"tel": True, "seller_type": "privato", "provincia": "MI"}}
    with caplog.at_level(logging.WARNING, logger="scovo"):
        SR.elenco_sito([it], SR.Regole(), caricamento=car)
    righe = [r.getMessage() for r in caplog.records if r.getMessage().startswith("SITO_FUNNEL ")]
    assert righe
    d = json.loads(righe[-1][len("SITO_FUNNEL "):])
    assert d["passo_0"]["fuori_freschezza"] == 12 and d["passo_0"]["senza_scheda_senza_mercato"] == 2


class _FakeConn:
    def __init__(self, righe):
        self.righe, self.sql = righe, []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        self.sql.append((sql, params))
        righe = self.righe

        class R:
            def fetchall(self_inner):
                return righe
        return R()


def test_conta_passo_0_e_interruttori(monkeypatch, env):
    s = scovo.soglia(5000)
    righe = [{"id": 11, "categoria": "opportunita", "prov": "MI", "telefono_ok": True, "seller_type": "privato",
              "price_eur": 5000, "margine": s + 10, "top": False},
             {"id": 12, "categoria": "non_conveniente", "prov": "MI", "telefono_ok": True, "seller_type": "privato",
              "price_eur": 5000, "margine": 0, "top": False}]
    conn = _FakeConn(righe)
    monkeypatch.setattr(A, "connect", lambda: conn)
    monkeypatch.setattr(A, "_passo_0", {"t": 0.0, "ids": [], "conti": {}})
    from collections import Counter
    st = Counter()
    A._conta_passo_0(st)
    assert any(sql is scovo.FUORI_FRESCHEZZA_SQL for sql, _p in conn.sql)
    assert st["p0_fuori_freschezza"] == 2 and st["p0_fuori_freschezza_buone"] == 1 and st["p0_in_coda_rinfresco"] == 1
    assert A._prioritari_rinfresco() == [11]
    env("VB_RINFRESCO_PRIORITARI", "0")
    assert A._prioritari_rinfresco() == []
    env("VB_RINFRESCO_PRIORITARI", "1")
    env("VB_PASSO_0", "0")
    st2 = Counter()
    A._conta_passo_0(st2)
    assert not st2 and A._prioritari_rinfresco() == []


def test_conta_passo_0_errore_non_ferma_il_sito(monkeypatch):
    def rotto():
        raise RuntimeError("db giù")
    monkeypatch.setattr(A, "connect", rotto)
    monkeypatch.setattr(A, "_passo_0", {"t": 0.0, "ids": [], "conti": {}})
    from collections import Counter
    st = Counter()
    A._conta_passo_0(st)                    # nessuna eccezione
    assert st["p0_in_coda_rinfresco"] == 0


def test_fuori_freschezza_sql_stesse_condizioni_di_list_sql():
    sql = scovo.FUORI_FRESCHEZZA_SQL
    assert "l.stage='approfondito' AND l.status='attivo'" in sql
    assert "IN ('opportunita','affidabile','da_verificare','incidentata')" in sql
    assert "<= now() - interval '120 hours'" in sql                  # stesso default dell'elenco
    assert "> now() - interval '120 hours'" in scovo.LIST_SQL


def test_fuori_freschezza_sql_vera():
    from tests import pg_vero
    c = pg_vero.nuovo_db("filtri_sito_0912")
    if c is None:
        print("SALTATO test_fuori_freschezza_sql_vera: Postgres temporaneo non disponibile")
        return
    for sql in ("CREATE TABLE listings (id BIGINT PRIMARY KEY, price_eur INT, telefono_ok BOOLEAN, seller_type TEXT, "
                "province TEXT, stage TEXT, status TEXT, stage_reason TEXT, last_checked_at TIMESTAMPTZ, "
                "last_seen_at TIMESTAMPTZ)",
                "CREATE TABLE valutazioni_policy (listing_id BIGINT, computed_at TIMESTAMPTZ DEFAULT now(), "
                "categoria TEXT, margine INT)",
                "CREATE TABLE top_auto (listing_id BIGINT PRIMARY KEY)",
                "CREATE TABLE valuations (id BIGSERIAL PRIMARY KEY, listing_id BIGINT)"):
        c.execute(sql)
    # ore dall'ultimo controllo: 10 (fresca: è nell'elenco), 130 (fuori per freschezza, default 120), 200 (oltre 7 giorni)
    for i, ore, extra in ((1, 10, ""), (2, 130, ""), (3, 200, ""), (4, 130, "scomparso"), (5, 130, "senza_val"),
                          (6, 130, "scartata")):
        c.execute("INSERT INTO listings VALUES (%s, 5000, true, 'privato', 'mi', 'approfondito', %s, %s, NULL, "
                  "now() - make_interval(hours => %s))",
                  (i, "scomparso" if extra == "scomparso" else "attivo",
                   "scartata | opportunita" if extra == "scartata" else "opportunita | x", ore))
        if extra != "senza_val":
            c.execute("INSERT INTO valuations (listing_id) VALUES (%s)", (i,))
        c.execute("INSERT INTO valutazioni_policy (listing_id, categoria, margine) VALUES (%s, 'opportunita', 2500)", (i,))
    righe = c.execute(scovo.FUORI_FRESCHEZZA_SQL, {"giorni": 7}).fetchall()
    assert [r["id"] for r in righe] == [2]
    assert righe[0]["prov"] == "MI" and righe[0]["categoria"] == "opportunita" and righe[0]["margine"] == 2500


# ------------------------------------------------------------------ C: elenco tagliato per memoria
@pytest.fixture
def elenco(monkeypatch):
    stato = {"t": 0.0, "items": [{"id": i} for i in range(10)], "opens": {}, "busy": False, "pronto": True,
             "fonte": "calcolato", "imp_v": None, "copia_t": None, "tagliato": False, "completo_t": time.time() - 60}
    monkeypatch.setattr(A, "_elenco", stato)
    return stato


def test_elenco_tagliato_non_sostituisce_quello_completo(elenco):
    assert A._tieni_elenco_completo(6) is True
    # si riprova presto: tra ~60 s il prossimo calcolo
    assert 0 < A.ELENCO_SECONDI - (time.time() - elenco["t"]) <= 61
    assert len(elenco["items"]) == 10


def test_elenco_tagliato_casi_in_cui_si_sostituisce(elenco, env):
    assert A._tieni_elenco_completo(10) is False             # non più corto
    elenco["completo_t"] = time.time() - 31 * 60
    assert A._tieni_elenco_completo(6) is False             # elenco completo troppo vecchio
    elenco["completo_t"] = time.time() - 60
    elenco["tagliato"] = True
    assert A._tieni_elenco_completo(6) is False             # quello di prima era già tagliato
    elenco["tagliato"] = False
    elenco["items"] = []
    assert A._tieni_elenco_completo(6) is False             # niente da tenere
    elenco["items"] = [{"id": i} for i in range(10)]
    elenco.update(fonte="database", copia_t=time.time() - 120)
    assert A._tieni_elenco_completo(6) is True              # la copia del database recente vale come completa
    env("VB_ELENCO_TAGLIATO_TIENI", "0")
    assert A._tieni_elenco_completo(6) is False


def test_calcola_elenco_tagliato_tiene_il_precedente(elenco, monkeypatch):
    stats = {"lista": 12000, "lista_tagliata": 1, "lista_tagliata_memoria": 1}
    nuove = [{"id": 100 + i, "fonte": "Subito", "_r": {}} for i in range(3)]
    monkeypatch.setattr(A, "_carica_candidati", lambda: (nuove, {}, dict(stats)))
    monkeypatch.setattr(SR, "elenco_sito", lambda items, g=None, caricamento=None: (list(items), SR.Funnel()))
    monkeypatch.setattr(SR, "senza_numero_da_leggere", lambda *a, **k: [])
    salvati = []
    from dealfinder.web import elenco_salvato as _es
    monkeypatch.setattr(_es, "salva_elenco", lambda *a, **k: salvati.append(a))
    A._calcola_elenco()
    assert [it["id"] for it in elenco["items"]] == list(range(10)) and salvati == []


# ------------------------------------------------------------------ A: pagina, "oltre 100 km"
def _js() -> str:
    return open(JS, encoding="utf-8").read()


def test_pagina_raggio_base_resta_100_e_testi():
    js = _js()
    assert "const RAGGIO_BASE = 100;" in js
    assert "Mostra anche le altre ${num(o.oltre)} auto oltre ${S.raggio} km" in js
    assert "${list.length}${rg} · ${num(o.tot)} in totale" in js
    assert 'data-act="raggio" data-v="0"' in js
    assert "S.oltreOn = d.oltre_raggio !== false" in js
    src = open(os.path.join(QUI, "..", "dealfinder", "web", "app.py"), encoding="utf-8").read()
    assert '"oltre_raggio": os.environ.get("VB_MOSTRA_OLTRE_RAGGIO", "1") != "0"' in src


def _funz(js: str, nome: str) -> str:
    i = js.index("function " + nome + "(")
    j = js.index("\n}\n", i)
    return js[i:j + 3]


def test_oltre_raggio_in_node():
    node = shutil.which("node")
    if not node:
        return
    js = _js()
    corpo = ("const num = n => String(Math.round(n)).replace(/\\B(?=(\\d{3})+(?!\\d))/g, '.');\n"
             "const eur = n => n + ' €';\n"
             "let S = {raggio: 100, route: 'affari', oltreOn: true};\n"
             "let TUTTE = [];\n"
             "const filtered = over => (over && over.raggio === 0) ? TUTTE : TUTTE.filter(c => c.d <= S.raggio);\n"
             + _funz(js, "oltreRaggio") + _funz(js, "oltreBtn") + _funz(js, "riassunto") + """
const out = {};
TUTTE = Array.from({length: 775}, (_, i) => ({id: i, d: i < 398 ? 50 : 150, gain: 2000, aperta: false}));
let l = filtered(); let o = oltreRaggio(l);
out.o = o; out.tit = riassunto(l, o); out.btn = oltreBtn(o);
S.raggio = 0; l = filtered(); out.tutte = oltreRaggio(l);
S.raggio = 100; TUTTE = TUTTE.slice(0, 398); l = filtered(); out.nessuna = oltreRaggio(l); out.tit2 = riassunto(l, out.nessuna);
TUTTE = Array.from({length: 775}, (_, i) => ({id: i, d: i < 398 ? 50 : 150, gain: 2000}));
S.oltreOn = false; l = filtered(); out.spento = oltreRaggio(l);
S.oltreOn = true; S.route = 'supercar'; out.super = oltreRaggio(l);
console.log(JSON.stringify(out));
""")
    r =subprocess.run([node, "-e", corpo], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-2000:]
    o = json.loads(r.stdout)
    assert o["o"] == {"tot": 775, "oltre": 377}
    assert o["tit"].startswith("398 entro 100 km · 775 in totale")
    assert "Mostra anche le altre 377 auto oltre 100 km" in o["btn"] and 'data-v="0"' in o["btn"]
    assert o["tutte"] is None and o["nessuna"] is None and o["spento"] is None and o["super"] is None
    assert o["tit2"].startswith("398 auto entro 100 km")
