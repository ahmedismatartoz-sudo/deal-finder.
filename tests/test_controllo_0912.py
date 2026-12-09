"""9/12 (notte): controllo AI delle auto con sconto alto e giudice "versioni molto diverse".

P2  le auto con sconto alto (serve_conferma) al primo controllo hanno 4-6 foto da 768 px invece di 2 da 512 (stesso
    modello, STESSE soglie), con un tetto di chiamate al giorno; quelle rifiutate col metodo di prima solo per
    mancanza di materiale si ricontrollano UNA volta; quelle con un segnale vero mai.
P4  la chiave di riuso della decisione comprende l'impronta dei confronti giudicati (_conf_imp).
T5  scheda tecnica non trovata: la sola differenza di versione dell'AI non toglie l'auto.
Ogni correzione ha il suo interruttore (default acceso).
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dealfinder.ai import client as AI                      # noqa: E402
from dealfinder.ai import controllo_auto as CA               # noqa: E402
from dealfinder.ai import verifica_sconto as VS              # noqa: E402
from dealfinder.web import piu_auto as PA                    # noqa: E402
from dealfinder.web import sito_regole as SR                 # noqa: E402
from test_controllo_coda_sito import OK, Conn, _pulisci, _Ris, auto, env, riga, scheda   # noqa: E402

G = SR.Regole()
URL = lambda src: {"type": "image", "source": {"type": "url", "url": src}}   # noqa: E731


def _reset():
    _pulisci()
    CA._CONFERMA_OGGI.update(giorno=None, n=0)
    CA.CODA_SITO.pop("ricontrollo", None)
    CA.CODA_SITO.pop("da_fare_ids", None)


class ConnP(Conn):
    """Come Conn, e tiene i parametri delle letture degli annunci."""
    def __init__(self, *a, conferme=0, **kw):
        super().__init__(*a, **kw)
        self.par_auto, self.conferme = [], conferme

    def execute(self, sql, params=None):
        s = " ".join(sql.split())
        if "risposta->>'_metodo' = %s" in s:
            return _Ris([{"n": self.conferme}])
        if "FROM listings l" in s and "WITH cand" not in s and "unnest(" not in s:
            self.par_auto.append(dict(params))
        return super().execute(sql, params)

    def salvate(self):
        out = {}
        for q, p in self.scritte:
            if q.startswith("INSERT INTO decisione_ai"):
                out[p[0]] = json.loads(p[11])
        return out


def _giro(conn, **kw_env):
    foto_mandate = {}

    def chiama(testo, foto):
        foto_mandate[len(foto_mandate)] = len(foto)
        return dict(OK), 800, 80, "claude-haiku-5-5"
    prima = AI.image_url_block
    AI.image_url_block = URL
    try:
        with env(CONTROLLO_PARALLELI="1", CONTROLLO_FOTO_MODO="url", **kw_env):
            res = CA.giro(conn, chiama=chiama)
    finally:
        AI.image_url_block = prima
    return res, list(foto_mandate.values())


# ------------------------------------------------------------------ P2: più foto per lo sconto alto
def test_metodo_nuovo_6_foto_da_768_stesso_modello():
    lati = []
    prima = AI.image_block
    AI.image_block = lambda src, http=None, side=None: lati.append(side) or {"type": "image", "src": src}
    modelli = []

    def chiama(testo, foto):
        modelli.append(len(foto))
        return dict(OK), 900, 60, "claude-haiku-5-5"
    fonti = [f"https://x/{k}.jpg" for k in range(8)]
    try:
        with env(CONTROLLO_FOTO_MODO="base64", CONTROLLO_FOTO=None, CONTROLLO_FOTO_LATO=None):
            nuovo = CA.controlla({"id": 1}, fonti, chiama=chiama, serve_foto=True, metodo=CA.METODO_CONFERMA)
            assert lati == [768] * 6 and nuovo["x"]["_foto"] == 6 and nuovo["x"]["_metodo"] == CA.METODO_CONFERMA
            lati.clear()
            vecchio = CA.controlla({"id": 1}, fonti, chiama=chiama, serve_foto=True)
            assert lati == [512] * 2 and vecchio["x"]["_foto"] == 2 and "_metodo" not in vecchio["x"]
            with env(CONTROLLO_FOTO_CONFERMA_N="9"):
                assert CA.n_foto_conferma() == 6          # mai oltre 6
            with env(CONTROLLO_FOTO_CONFERMA_N="1"):
                assert CA.n_foto_conferma() == 4          # mai sotto 4
    finally:
        AI.image_block = prima
    assert modelli == [6, 2]
    # stesse risposte = stesso esito: le soglie del sito non dipendono dal metodo
    x = dict(nuovo["x"])
    assert CA.confermabile(x, G) == CA.confermabile(dict(vecchio["x"]), G)
    assert G.ai_pulita == 0.3 and G.sconto_ai_vera == 0.7 and G.truffa_avviso == 0.5


def test_giro_sconto_alto_con_piu_foto_le_altre_come_prima():
    _reset()
    CA.CODA_SITO.update(t=time.time(), entra=[9], fuori=set(), sul_sito=set())
    conn = ConnP([riga(1)], [scheda(1, n_foto=6), scheda(9, n_foto=6, price_eur=8000)],
                 [riga(9, price_eur=8000, m=13000, margine=3500)])
    res, mandate = _giro(conn)
    assert mandate == [6, 2]                                     # prima la 9 (sito, sconto alto), poi la 1
    assert conn.par_auto[0]["nf"] == 6 and conn.par_auto[0]["nconf"] == CA.confronti_max()
    s = conn.salvate()
    assert s[9]["_metodo"] == CA.METODO_CONFERMA and "_metodo" not in s[1]
    assert res["foto_conferma"] == 1
    # impronta sulle prime 2 foto come prima: le decisioni già salvate restano riusabili
    a = scheda(1, n_foto=6)
    imp = [p[13] for q, p in conn.scritte if q.startswith("INSERT INTO decisione_ai") and p[0] == 1]
    assert imp == [CA.impronta(a, a["foto"][:2])]
    _reset()


def test_interruttore_spento_tutto_come_prima():
    _reset()
    CA.CODA_SITO.update(t=time.time(), entra=[9], fuori=set(), sul_sito=set())
    conn = ConnP([], [scheda(9, n_foto=6, price_eur=8000)], [riga(9, price_eur=8000, m=13000, margine=3500)])
    res, mandate = _giro(conn, CONTROLLO_FOTO_CONFERMA="0")
    assert mandate == [2] and conn.par_auto[0]["nf"] == 2 and "_metodo" not in conn.salvate()[9]
    with env(CONTROLLO_FOTO_CONFERMA="0"):
        assert not CA.ricontrollo_foto_attivo() and not CA.foto_conferma_attiva()
    _reset()


def test_tetto_giornaliero_poi_metodo_di_prima():
    _reset()
    CA.CODA_SITO.update(t=time.time(), entra=[9, 10, 11], fuori=set(), sul_sito=set())
    sito = [riga(i, price_eur=8000, m=13000, margine=3500) for i in (9, 10, 11)]
    schede = [scheda(i, n_foto=6, price_eur=8000) for i in (9, 10, 11)]
    res, mandate = _giro(ConnP([], schede, sito, conferme=298), CONTROLLO_FOTO_CONFERMA_MAX_GIORNO="300")
    assert sorted(mandate) == [2, 6, 6] and res["foto_conferma"] == 2     # 298 già fatte oggi: 2 posti
    _reset()
    CA.CODA_SITO.update(t=time.time(), entra=[9, 10, 11], fuori=set(), sul_sito=set())
    res, mandate = _giro(ConnP([], schede, sito), CONTROLLO_FOTO_CONFERMA_MAX_GIORNO="0")
    assert mandate == [2, 2, 2]
    _reset()


def _it(i=9, _r=None, **j):
    base = {"fonte": "claude", "danni": 0.05, "stesso_prezzo": True, "truffa": 0.1, "auto_vera": 0.9,
            "dati_coerenti": 1, "foto_internet": 0.05, "decisione": "tratta", "confidenza": .6}
    base.update(j)
    return auto(i, M=13000, jev=base, _r=_r or {})


def test_ricontrollo_solo_per_mancanza_di_materiale():
    with env(CONTROLLO_RICONTROLLO_FOTO=None, CONTROLLO_FOTO_CONFERMA=None, CONTROLLO_FOTO_MODO=None):
        # "non si capisce": sì
        assert CA.da_ricontrollare_foto(_it(truffa=0.4), G)
        assert CA.da_ricontrollare_foto(_it(auto_vera=0.6), G)
        assert CA.da_ricontrollare_foto(_it(foto_internet=None), G)
        assert CA.da_ricontrollare_foto(_it(truffa=0.35, auto_vera=0.55), G)
        # segnali veri: mai
        assert not CA.da_ricontrollare_foto(_it(truffa=0.6), G)
        assert not CA.da_ricontrollare_foto(_it(auto_vera=0.3), G)
        assert not CA.da_ricontrollare_foto(_it(foto_internet=0.6), G)
        assert not CA.da_ricontrollare_foto(_it(danni=0.8), G)
        assert not CA.da_ricontrollare_foto(_it(dati_coerenti=0.2), G)
        assert not CA.da_ricontrollare_foto(_it(decisione="scarta"), G)
        assert not CA.da_ricontrollare_foto(_it(truffa=0.4, foto_internet=0.6), G)    # dubbio + segnale: no
        assert not CA.da_ricontrollare_foto(_it(truffa=0.4, _r={"perizia": {"giudizio": "caro"}}), G)
        # già confermata, foto non viste, prezzo cambiato: no
        assert not CA.da_ricontrollare_foto(_it(), G)
        assert not CA.da_ricontrollare_foto(_it(truffa=0.4, danni=None), G)
        assert not CA.da_ricontrollare_foto(_it(truffa=0.4, stesso_prezzo=False), G)
    with env(CONTROLLO_RICONTROLLO_FOTO="0"):
        assert not CA.da_ricontrollare_foto(_it(truffa=0.4), G)
    with env(CONTROLLO_FOTO_CONFERMA="0"):
        assert not CA.da_ricontrollare_foto(_it(truffa=0.4), G)


def test_coda_dal_sito_elenca_le_auto_da_ricontrollare():
    _reset()
    items = [_it(1, truffa=0.4), _it(2, truffa=0.6), auto(3, M=13000)]
    fun = SR.Funnel()
    fun.tolti = {"truffa": [1, 2, 3]}
    res = CA.coda_dal_sito(items, [], fun, G)
    assert CA.CODA_SITO["ricontrollo"] == [1] and res["ricontrollo_foto"] == 1
    assert CA.parametri_diesel()["ricontrollo_ids"] == [1]
    with env(CONTROLLO_RICONTROLLO_FOTO="0"):
        assert CA.parametri_diesel()["ricontrollo_ids"] == []
        CA.coda_dal_sito(items, [], fun, G)
        assert CA.CODA_SITO["ricontrollo"] == []
    _reset()


def test_giro_ricontrolla_una_volta_col_metodo_nuovo():
    _reset()
    a = scheda(9, n_foto=6, price_eur=8000)
    imp = CA.impronta(a, a["foto"][:2])
    ieri = datetime.now(timezone.utc) - timedelta(days=1)
    dec = dict(price_eur=8000, m=13000, margine=3500, d_prezzo=8000, d_fonte="claude", d_impronta=imp, d_at=ieri)
    CA.CODA_SITO.update(t=time.time(), entra=[9], fuori=set(), sul_sito=set(), ricontrollo=[9])
    # senza la correzione la decisione si riusava (stesso prezzo, stesso contenuto): nessuna chiamata
    res, mandate = _giro(ConnP([], [a], [riga(9, **dec, d_ricontrollo=True)]))
    assert mandate == [6] and res["ricontrollo_foto"] == 1 and "riusate" not in res
    # niente posti oggi: nessuna chiamata (la stessa domanda col metodo di prima darebbe la stessa risposta)
    _reset()
    CA.CODA_SITO.update(t=time.time(), entra=[9], fuori=set(), sul_sito=set(), ricontrollo=[9])
    res, mandate = _giro(ConnP([], [a], [riga(9, **dec, d_ricontrollo=True)]), CONTROLLO_FOTO_CONFERMA_MAX_GIORNO="0")
    assert mandate == [] and res["ricontrollo_foto_rimandate"] == 1
    # senza il segno del database (già fatta col metodo nuovo o seconda verifica fatta): si riusa come prima
    _reset()
    CA.CODA_SITO.update(t=time.time(), entra=[9], fuori=set(), sul_sito=set(), ricontrollo=[9])
    res, mandate = _giro(ConnP([], [a], [riga(9, **dec, d_ricontrollo=False)]))
    assert mandate == [] and res["riusate"] == 1
    _reset()


# ------------------------------------------------------------------ P4: confronti nella chiave di riuso
def test_confronti_cambiati_e_riuso():
    with env(CONTROLLO_CONFRONTI_CHIAVE=None):
        base = {"d_fonte": "claude", "conf_imp": "B"}
        assert CA.confronti_cambiati(dict(base, d_conf_imp="A"))
        assert not CA.confronti_cambiati(dict(base, d_conf_imp="B"))
        # decisioni di prima del 9/12 (senza impronta): solo le "versioni molto diverse"
        assert CA.confronti_cambiati(dict(base, d_versione_ok=0.1))
        assert not CA.confronti_cambiati(dict(base, d_versione_ok=0.9))
        assert not CA.confronti_cambiati(dict(base))
        assert not CA.confronti_cambiati(dict(base, d_conf_imp="A", d_fonte="jev"))
        assert not CA.confronti_cambiati({"d_fonte": "claude", "d_conf_imp": "A"})     # impronta di oggi ignota
        assert CA.riusabile(5000, "i", 5200, "i") and not CA.riusabile(5000, "i", 5200, "i", confronti_diversi=True)
        # rinnovo "inutile" (stesso contenuto, scaduta) non più gratis se i confronti sono cambiati
        vecchia = datetime.now(timezone.utc) - timedelta(days=CA.valida_giorni() + 1)
        r = {"d_fonte": "claude", "d_impronta": "i", "price_eur": 5000, "d_prezzo": 5000, "d_at": vecchia,
             "m": 5500, "conf_imp": "B", "d_conf_imp": "B"}
        assert CA.rinnovo_inutile(r, {"_imp": "i"})
        assert not CA.rinnovo_inutile(dict(r, d_conf_imp="A"), {"_imp": "i"})
    with env(CONTROLLO_CONFRONTI_CHIAVE="0"):
        assert not CA.confronti_cambiati({"d_fonte": "claude", "conf_imp": "B", "d_conf_imp": "A"})
        assert CA.parametri_diesel()["riconfronto"] is False


def test_giro_rifa_le_versioni_giudicate_su_confronti_vecchi():
    _reset()
    a = dict(scheda(1), conf_imp="NUOVA")
    a2 = dict(scheda(2), conf_imp="NUOVA")
    imp = CA.impronta(a, a["foto"][:2])
    imp2 = CA.impronta(a2, a2["foto"][:2])
    dec = dict(d_prezzo=5000, d_fonte="claude", d_at=datetime.now(timezone.utc) - timedelta(days=1),
               conf_imp="NUOVA", d_conf_imp="VECCHIA", d_versione_ok=0.1)
    cand = [riga(1, d_impronta=imp, **dec), riga(2, d_impronta=imp2, **dec)]
    conn = ConnP(cand, [a, a2])
    res, mandate = _giro(conn, CONTROLLO_RICONFRONTO_PER_GIRO="1")
    assert mandate == [2] and res["riconfronto_in_giro"] == 1 and res["riconfronto_rimandate"] == 1
    salvata = list(conn.salvate().values())[0]
    assert salvata["_conf_imp"] == "NUOVA"                       # la nuova decisione porta i confronti giudicati
    # interruttore spento: la decisione si riusa come prima
    _reset()
    res, mandate = _giro(ConnP(cand, [a, a2]), CONTROLLO_CONFRONTI_CHIAVE="0")
    assert mandate == [] and res["riusate"] == 2
    # stessi confronti: si riusa
    _reset()
    stessi = [dict(c, d_conf_imp="NUOVA") for c in cand]
    res, mandate = _giro(ConnP(stessi, [a, a2]))
    assert mandate == [] and res["riusate"] == 2
    _reset()


# ------------------------------------------------------------------ T5: scheda tecnica non trovata
def test_versione_senza_scheda_non_scarta_da_sola():
    j = {"versione_ok": 0.1, "truffa": 0.1}
    it = auto(1, jev=j, _r={"versione_tecnica": "sconosciuta"})
    assert SR.r_jev(it, G) is None and it["versione_senza_scheda"] and it["versione_solo_nome"]
    assert SR.r_jev(auto(2, jev=j, _r={"versione_tecnica": "diversa"}), G) == "versioni_molto_diverse"
    assert SR.r_jev(auto(3, jev=j), G) == "versioni_molto_diverse"            # non letta (errore): come prima
    import dataclasses
    assert SR.r_jev(auto(4, jev=j, _r={"versione_tecnica": "sconosciuta"}),
                    dataclasses.replace(G, versione_tecnica=False)) == "versioni_molto_diverse"
    # gli altri giudizi dell'AI restano: un guasto toglie l'auto anche senza scheda
    assert SR.r_jev(auto(5, jev=dict(j, guasto=0.9), _r={"versione_tecnica": "sconosciuta"}), G) == "guasto_dichiarato"


def test_caricamento_scheda_sconosciuta_ed_errore():
    from dealfinder.pricing import versione_tecnica as VT
    prima = VT.leggi
    jev = {1: {"versione_ok": 0.1}, 2: {"versione_ok": 0.1}, 3: {"versione_ok": 0.9}}

    class C:
        def rollback(self):
            pass
    try:
        VT.leggi = lambda conn, ids: {1: None, 2: "diversa"}
        with env(VERSIONE_SENZA_SCHEDA="1", VERSIONE_TECNICA=None):
            v, _ = PA.dati_caricamento(C(), [], jev)
            assert v == {1: "sconosciuta", 2: "diversa"}
        with env(VERSIONE_SENZA_SCHEDA=None, VERSIONE_TECNICA=None):   # 9/12: spento di default
            v, _ = PA.dati_caricamento(C(), [], jev)
            assert v == {1: None, 2: "diversa"}
        VT.leggi = lambda conn, ids: (_ for _ in ()).throw(RuntimeError("db"))
        with env(VERSIONE_SENZA_SCHEDA="1", VERSIONE_TECNICA=None):
            v, _ = PA.dati_caricamento(C(), [], jev)
            assert v == {}                                    # errore: nessun dato, l'auto resta fuori come prima
    finally:
        VT.leggi = prima


# ------------------------------------------------------------------ Postgres vero
def test_pg_impronta_confronti_e_candidate():
    import pg_vero
    c = pg_vero.nuovo_db("controllo_0912")
    if c is None:
        return
    pg_vero.psql(c.d, c.db, """
        CREATE TABLE listings (id BIGINT PRIMARY KEY, status TEXT, price_eur INT, telefono_ok BOOLEAN, seller_type TEXT,
          fuel TEXT, stage TEXT, stage_reason TEXT, province TEXT, year INT, mileage_km INT, damage_declared BOOLEAN);
        CREATE TABLE top_auto (listing_id BIGINT);
        CREATE TABLE listing_photos (listing_id BIGINT, source_url TEXT, position INT);
        CREATE TABLE valutazioni_policy (listing_id BIGINT, categoria TEXT, margine INT, riassunto JSONB, dati JSONB,
          computed_at TIMESTAMPTZ DEFAULT now());
        CREATE TABLE decisione_ai (listing_id BIGINT PRIMARY KEY, prezzo INT, risposta JSONB, fonte TEXT, impronta TEXT,
          truffa REAL, computed_at TIMESTAMPTZ, decisione TEXT, confidenza REAL, versione_ok REAL, dati_coerenti REAL);
        CREATE TABLE ai_usage (id BIGSERIAL, at TIMESTAMPTZ DEFAULT now(), task TEXT, model TEXT, input_tokens INT,
          output_tokens INT, web_searches INT, listing_id BIGINT);""")
    conf = [{"versione": "1.6 TDI", "anno": 2018, "kw": 85.0, "cambio": "manuale", "km": 90000, "prezzo": 12000},
            {"versione": "1.6 TDI Highline", "anno": 2017, "kw": 85, "km": 110000, "prezzo": 11500}]
    stessi_altri_prezzi = [dict(x, prezzo=x["prezzo"] + 500) for x in conf]
    altri = [dict(conf[0], versione="2.0 TDI", kw=110), conf[1]]
    for i, cf in ((1, conf), (2, stessi_altri_prezzi), (3, altri), (4, conf), (5, conf), (6, conf), (7, conf)):
        pg_vero.psql(c.d, c.db, f"""
            INSERT INTO listings VALUES ({i}, 'attivo', 8000, true, 'privato', 'benzina', 'approfondito', 'opportunita',
                                         'MI', 2018, 80000, false);
            INSERT INTO listing_photos VALUES ({i}, 'https://x/{i}.jpg', 0);
            INSERT INTO valutazioni_policy (listing_id, categoria, margine, riassunto, dati, computed_at)
              VALUES ({i}, 'opportunita', 3500, '{{"M": 13000}}', '{json.dumps({"soglia": 1500, "confronti": cf})}',
                      now() - interval '2 days');""")
    # colonne lette da AUTO_SQL e VERIFICA_SQL (aggiunte dopo: gli INSERT sopra restano corti)
    pg_vero.psql(c.d, c.db, "ALTER TABLE listings ADD COLUMN first_seen_at TIMESTAMPTZ DEFAULT now(), "
                 "ADD COLUMN source TEXT, ADD COLUMN title TEXT, ADD COLUMN description TEXT, ADD COLUMN make TEXT, "
                 "ADD COLUMN model TEXT, ADD COLUMN version_raw TEXT, ADD COLUMN gearbox TEXT, ADD COLUMN power_kw INT;"
                 "CREATE TABLE price_events (listing_id BIGINT, price_eur INT);")
    par = dict(CA.parametri_diesel(), quota=0.7, validi=CA.valida_giorni())
    imp = {r["id"]: r["conf_imp"] for r in c.execute(CA.AUTO_SQL, {"ids": [1, 2, 3], "nf": 6, "nconf": 10}).fetchall()}
    assert imp[1] == imp[2] != imp[3] and len(imp[1]) == 32      # i soli prezzi non contano; versione/kW sì
    assert c.execute(CA.AUTO_SQL, {"ids": [1], "nf": 6, "nconf": 1}).fetchone()["conf_imp"] != imp[1]
    vista = {"type": "noul", "noul": .05}

    def dec(i, versione_ok, **extra):
        risp = {"guasto": vista, "danni_foto": vista, "foto_internet": vista, "_foto": 2,
                "versione_ok": {"type": "noul", "noul": versione_ok}, **extra}
        pg_vero.psql(c.d, c.db, f"""INSERT INTO decisione_ai VALUES ({i}, 8000, '{json.dumps(risp)}', 'claude',
            'imp', 0.1, now() - interval '1 day');""")
    dec(1, 0.1)                                   # versioni molto diverse, senza impronta (di prima): si rifà
    dec(2, 0.1, _conf_imp=imp[2])                 # stessa impronta: no
    dec(3, 0.9, _conf_imp="vecchia")              # versione ok: allo stesso prezzo non si paga
    dec(4, 0.9)                                   # ricontrollo P2: senza _metodo, in lista → sì
    dec(5, 0.9, _metodo=CA.METODO_CONFERMA)       # già col metodo nuovo → no
    dec(6, 0.9, _verifica={"esito": "non_pulita"})   # seconda verifica già fatta → no
    dec(7, 0.9, _verifica={"esito": "non_valida", "v": 2})   # verifica illeggibile: il ricontrollo si può
    sito = dict(par, sito_ids=[1, 2, 3, 4, 5, 6, 7], ricontrollo_ids=[4, 5, 6, 7])
    righe = {r["id"]: r for r in c.execute(CA.CAND_SQL_SITO, sito).fetchall()}
    assert set(righe) == {1, 4, 7}, sorted(righe)
    assert righe[4]["d_ricontrollo"] is True and righe[1]["d_ricontrollo"] is False
    assert righe[1]["d_versione_ok"] == 0.1 and righe[1]["d_conf_imp"] is None and righe[1]["conf_imp"] == imp[1]
    assert CA.riconfronto(dict(righe[1], price_eur=8000)) and CA.classe(righe[1]) == 2
    assert set(r["id"] for r in c.execute(CA.CAND_SQL_SITO, dict(sito, riconfronto=False)).fetchall()) == {4, 7}
    assert set(r["id"] for r in c.execute(CA.CAND_SQL_SITO, dict(sito, ricontrollo_ids=[])).fetchall()) == {1}
    # tetto giornaliero: conta le decisioni di oggi col metodo nuovo
    c.execute("UPDATE decisione_ai SET computed_at = now() WHERE listing_id = 5")
    CA._CONFERMA_OGGI.update(giorno=None, n=0)
    assert CA.conferme_oggi(c) == 1
    # la seconda verifica legge la stessa impronta
    rv = c.execute(VS.VERIFICA_SQL, {"ids": [1], "nf": 6, "nconf": CA.confronti_max()}).fetchone()
    assert rv["conf_imp"] == imp[1]
