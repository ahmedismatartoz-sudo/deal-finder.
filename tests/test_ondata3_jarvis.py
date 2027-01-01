"""Ondata 3, area "jarvis": il cervello di Studio (studio_cervello) messo alla prova come lo userebbero il titolare di WRC
Auto e un meccanico con le mani sporche: italiano parlato, errori di battitura, numeri detti a voce ("quindicimilanove"),
targhe dettate ("a b 1 2 3 c d"), soprannomi ("la nera"), frasi lunghe con 3-4 richieste, cambi d'idea, conferme a voce.

Prima parte senza database (sì/no, numeri parlati, targhe, gusti, regole del piano, regex della pagina con node).
Seconda parte con Postgres VERO (tests/pg_vero; se non c'è quei test saltano): conversazioni simulate con il modello finto
di test_studio_q6 (segue un copione di strumenti) e il risultato controllato nel database, soprattutto che NIENTE di
importante parta senza il "sì" del titolare. Niente rete, niente modello vero, niente chiavi.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_gusti as GU
from dealfinder.web import studio_moduli as M
from tests.test_studio_q6 import Modello, niente_ai

U1 = {"id": 1, "role": "commerciante"}
U2 = {"id": 2, "role": "commerciante"}
RADICE = Path(__file__).resolve().parent.parent
STUDIO_JS = RADICE / "dealfinder" / "web" / "static" / "scovo" / "studio.js"
NODE = shutil.which("node")


# ================================================================== 1. sì e no detti a voce (senza database)
@pytest.mark.parametrize("t", ["sì", "Sì.", "si", "sí", "si'", "SI!", "sì sì", "si si vai", "sì, mandala", "vabbè", "va bene così",
                               "ok grazie", "vai avanti", "sì vai avanti", "okay", "certo che sì", "perfetto grazie jarvis",
                               "fallo pure", "manda pure", "Jarvis, sì", "ok ok vai", "confermo tutto", "d'accordo"])
def test_si_detto_vale(t):
    assert C.SI_RE.match(t) and not C.NO_RE.match(t)


@pytest.mark.parametrize("t", ["si è rotta la frizione", "simone ha chiamato", "sì ma a 12.000", "sì?", "sì no", "sì però prima la panda",
                               "vendila", "abbassala", "si sposta domani", "silvia arriva alle 5", "ok ma prima", "sicuramente domani",
                               "grazie", "jarvis"])
def test_non_e_un_si(t):
    """Frasi che cominciano come un sì ma non lo sono (o sono un sì a un'azione DIVERSA): vanno al modello."""
    assert not C.SI_RE.match(t)


@pytest.mark.parametrize("t", ["no", "No.", "nono", "no no", "non lo fare", "no grazie", "annulla tutto", "assolutamente no",
                               "lascia perdere", "non ancora", "Jarvis, no", "neanche per sogno"])
def test_no_detto_vale(t):
    assert C.NO_RE.match(t) and not C.SI_RE.match(t)


@pytest.mark.parametrize("t,si", [("sì e poi mandagli il messaggio", True), ("sì, poi apri la scheda", True),
                                  ("si e anche la panda", True), ("ok, e intanto segnami Rossi", True),
                                  ("sì ma a 12.000", False), ("sì però prima", False), ("sì", False), ("sì e", False),
                                  ("sistema la panda e poi chiamami", False)])
def test_si_e_poi_altro(t, si):
    assert bool(C.SI_E_ALTRO_RE.match(t)) is si


@pytest.mark.parametrize("t,si", [("annulla", True), ("Annulla tutto", True), ("torna indietro", True), ("rimettila come prima", True),
                                  ("jarvis annulla", True), ("annulla l'appuntamento di domani", False),
                                  ("annulla la fattura 12", False), ("non annullare", False)])
def test_annulla_da_solo(t, si):
    assert bool(C.ANNULLA_RE.match(t)) is si


# ================================================================== 2. numeri detti a voce
@pytest.mark.parametrize("detto,prezzo,atteso", [
    ("quindicimilanove", True, 15900), ("quindicimilanovecento", True, 15900), ("dodicimila e cinque", True, 12500),
    ("centocinquantamila", False, 150000), ("centottantamila", False, 180000), ("ventitremila", True, 23000),
    ("15mila9", True, 15900), ("15 mila 900", True, 15900), ("12 mila e 5", True, 12500), ("12,5 mila", True, 12500),
    ("un milione e duecentomila", False, 1_200_000), ("novemilanovecentonovanta", True, 9990), ("milleotto", True, 1800),
    ("quindicimilanove", False, 15009), ("boh", True, None), ("tanti", False, None), ("dodici euro e qualcosa", True, None)])
def test_numero_parlato(detto, prezzo, atteso):
    assert D.numero_parlato(detto, prezzo=prezzo) == atteso


@pytest.mark.parametrize("detto,atteso", [("15.900", 15900), ("quindicimilanove", 15900), ("dodicimila e cinque", 12500),
                                          ("€ 12.500", 12500), ("12,5k", 12500), ("12.5", 12.5), ("niente", None)])
def test_prezzo_del_cervello(detto, atteso):
    assert C._importo(detto) == atteso and (D.importo_auto(detto) == atteso or atteso is None)


def test_km_parlati():
    assert D._km("centocinquantamila km") == 150000 and D._km("150mila") == 150000 and D._km("boh") is None
    assert D._km("-5") is None and D._km("85.000 km") == 85000


# ================================================================== 3. targhe dettate e "la nera"
@pytest.mark.parametrize("detto,targa", [("la golf targata ab 123 cd", "AB123CD"), ("AB-123-CD", "AB123CD"), ("a b 1 2 3 c d", "AB123CD"),
                                         ("la golf ab123cd nera", "AB123CD"), ("golf nera 2019", None), ("serie 118 diesel", None),
                                         ("ab.123.cd", "AB123CD"), ("", None)])
def test_targa_nel_testo(detto, targa):
    assert D.targa_nel_testo(detto) == targa


def test_filtro_senza_articoli_e_colori_al_femminile():
    f, p = D._filtro_testo("la golf nera")
    assert "\\mla" not in p and "\\mgolf" in p and "\\mner" in p           # "nera" trova anche "Nero"
    assert D._filtro_testo("la") == ("FALSE", [])
    assert "\\mtipo" in D._filtro_testo("la Tipo")[1]                        # Fiat Tipo resta un modello


# ================================================================== 4. gusti detti a voce
@pytest.mark.parametrize("a,atteso", [
    ({"valore": "niente sopra i 150.000 km"}, ("km_max", "150000", 1)),
    ({"valore": "niente Citroën"}, ("marca", "citroen", -1)),
    ({"testo": "non mi piacciono le Citroen"}, ("marca", "citroen", -1)),
    ({"valore": "niente diesel"}, ("carburante", "diesel", -1)),
    ({"campo": "prezzo_max", "valore": "12,5 mila"}, ("prezzo_max", "12500", 1)),
    ({"campo": "prezzo_max", "valore": "15.500,00"}, ("prezzo_max", "15500", 1)),
    ({"campo": "km_max", "valore": "centocinquantamila"}, ("km_max", "150000", 1)),
    ({"valore": "sotto i 20 mila euro"}, ("prezzo_max", "20000", 1)),
    ({"valore": "almeno 5000 euro"}, ("prezzo_min", "5000", 1)),
    ({"valore": "dal 2016 in su"}, ("anno_min", "2016", 1)),
])
def test_gusti_detti_a_voce(a, atteso):
    g = GU.leggi_gusto(a)
    assert (g["campo"], g["valore"], g["verso"]) == atteso


def test_gusto_limite_non_numero():
    with pytest.raises(ValueError):
        GU.leggi_gusto({"campo": "prezzo_max", "valore": "boh"})


# ================================================================== 5. regole del piano (senza database)
def test_bersaglio_del_passo():
    assert C._bersaglio("cambia_prezzo", {"id": 5, "prezzo": 1}, 5) == C._bersaglio("cambia_prezzo", {"id": 5, "prezzo": 2}, 5)
    assert C._bersaglio("fattura_lavoro", {"lavoro_id": 5}, None) != C._bersaglio("fattura_lavoro", {"lavoro_id": 7}, None)
    assert C._bersaglio("invia_ordine", {"ordine_id": 1}, None) != C._bersaglio("invia_ordine", {"ordine_id": 2}, None)
    # senza bersaglio (parametri del salone): la correzione sostituisce, come prima
    assert C._bersaglio("parametri_lavoro", {"prudenza_stime_pct": 5}, None) == C._bersaglio("parametri_lavoro", {"prudenza_stime_pct": 8}, None)


def test_messaggi_con_cache_un_segno_solo():
    msgs = [{"role": "user", "content": "ciao"}, {"role": "assistant", "content": [{"type": "text", "text": "x"}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "a", "content": "1"},
                                         {"type": "tool_result", "tool_use_id": "b", "content": "2"}]}]
    out = C._messaggi_con_cache(msgs)
    assert out[-1]["content"][-1]["cache_control"] == {"type": "ephemeral"} and "cache_control" not in out[-1]["content"][0]
    assert "cache_control" not in msgs[-1]["content"][-1]                    # l'originale non si tocca (niente segni che si sommano)
    assert C._messaggi_con_cache([{"role": "user", "content": "ciao"}]) == [{"role": "user", "content": "ciao"}]


# ================================================================== 6. la pagina: sì/no e proposte (regex di studio.js con node)
@pytest.mark.skipif(not NODE, reason="node non c'è")
def test_regex_della_pagina():
    prova = r"""
const fs = require("fs"); const src = fs.readFileSync(process.argv[1], "utf8");
const get = n => { const m = src.match(new RegExp("^const " + n + " = .*$", "m")); return m[0].replace(/^const /, "var "); };
/* 21/12 riordino: le parole del sì e del no stanno in un posto solo, Jarvis.frasi (studio_jarvis_stato.js) */
var window = {}, document = {readyState: "complete", visibilityState: "visible", getElementById: () => null, querySelector: () => null, addEventListener() {}};
eval(fs.readFileSync(require("path").join(require("path").dirname(process.argv[1]), "studio_jarvis_stato.js"), "utf8"));
var Jarvis = window.Jarvis;
for (const n of ["SINO_PAROLA", "SINO", "SI", "NO", "RIPETI"]) eval(get(n));
const casi = ["sì", "sì vai", "sí", "si'", "vabbè", "no no", "no grazie", "grazie", "jarvis", "dai", "si è rotta", "simone",
              "ok", "annulla", "non lo fare", "sì dai chiamala", "ripeti", "puoi ripetere?"];
const out = {};
for (const t of casi) out[t] = [SINO.test(t), SI.test(t), NO.test(t), RIPETI.test(t)];
console.log(JSON.stringify(out));
"""
    r = subprocess.run([NODE, "-e", prova, str(STUDIO_JS)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    # mentre parla, "sì vai" arriva al server (prima si perdeva); "grazie" o "jarvis" da soli NON chiudono la conferma
    assert o["sì vai"][0] and o["sí"][0] and o["si'"][0] and o["vabbè"][0] and o["no no"][0] and o["no grazie"][0]
    assert not o["grazie"][0] and not o["jarvis"][0] and not o["dai"][0] and not o["simone"][0]
    # alla proposta ("Vuoi che chiamiamo Anna?"), "si è rotta" non è un sì
    assert not o["si è rotta"][1] and o["sì dai chiamala"][1] and o["ok"][1] and not o["grazie"][1]
    assert o["no grazie"][2] and o["ripeti"][3] and o["puoi ripetere?"][3]


def test_pagina_js_valida():
    if not NODE:
        pytest.skip("node non c'è")
    r = subprocess.run([NODE, "--check", str(STUDIO_JS)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr


# ================================================================== con Postgres vero
_PG: dict = {}
TABELLE = ("studio_ore", "studio_righe", "studio_ordini", "studio_agenda", "studio_lavori", "studio_veicoli", "studio_clienti",
           "studio_ricambi", "studio_avvisi", "studio_azioni", "studio_conversazioni", "studio_impostazioni", "studio_memoria",
           "studio_registro", "studio_gusti", "studio_gusti_profilo", "studio_suggerimenti", "gestionale_foto", "gestionale_canali",
           "gestionale_auto", "gestionale_saloni", "studio_trattative", "studio_su_misura", "studio_su_misura_storico",
           "studio_su_misura_sblocchi", "ai_usage")


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        from tests.test_studio_q6 import _conn_veloce
        db = pg_vero.nuovo_db("studio_ondata3_jarvis")
        if db is not None:
            db = _conn_veloce(db)
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)
        _PG["db"] = db
    return _PG["db"]


@pytest.fixture
def db(monkeypatch):
    d = _db()
    if d is None:
        pytest.skip("Postgres vero non disponibile (tests/pg_vero)")
    d.execute("; ".join(f"DELETE FROM {t}" for t in TABELLE))
    D.salva_impostazioni(d, 1, {"tariffa_oraria": 50, "operatori": [{"nome": "Luca"}, {"nome": "Marco"}],
                                "fornitori": [{"nome": "Ricambi Nord", "email": "ordini@rn.example", "telefono": "0212345678"}]})
    monkeypatch.setattr(D, "in_silenzio", lambda t=None: False)         # di giorno (la notte ha i suoi test)
    monkeypatch.delenv("AI_BUDGET_GIORNO", raising=False)
    return d


def uno(db, sql, *p):
    return db.execute(sql, p or None).fetchone()


def auto(db, marca="Volkswagen", modello="Golf", colore="nera", prezzo=16500, targa=None, did=1, stato="in_vendita", giorni=10,
         comprata=12000):
    return uno(db, "INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, anno, km, prezzo, colore, targa, comprata_a, "
                   "in_stock_dal) VALUES (%s,%s,%s,%s,2019,80000,%s,%s,%s,%s,CURRENT_DATE - %s) RETURNING id",
               did, stato, marca, modello, prezzo, colore, targa, comprata, giorni)["id"]


def prezzo(db, aid):
    return uno(db, "SELECT prezzo FROM gestionale_auto WHERE id=%s", aid)["prezzo"]


def stato_auto(db, aid):
    return uno(db, "SELECT stato FROM gestionale_auto WHERE id=%s", aid)["stato"]


def in_attesa(db, did=1):
    return uno(db, "SELECT count(*) AS n FROM studio_azioni WHERE dealer_id=%s AND stato='attesa'", did)["n"]


def ordine(db, did=1, fornitore="Ricambi Nord", descr="Filtro olio"):
    return uno(db, "INSERT INTO studio_ordini (dealer_id, fornitore, righe) VALUES (%s, %s, %s) RETURNING id",
               did, fornitore, json.dumps([{"descrizione": descr, "quantita": 2, "costo": 8}]))["id"]


def stato_ordine(db, oid):
    return uno(db, "SELECT stato FROM studio_ordini WHERE id=%s", oid)["stato"]


def salone_sito(db, did=1):
    db.execute("INSERT INTO gestionale_saloni (dealer_id, slug, nome, comune, provincia, sito_attivo) VALUES "
               "(%s, %s, 'WRC Auto', 'Milano', 'MI', true)", (did, f"wrc-{did}"))


@pytest.fixture
def salone(db):
    """Lo stock di WRC Auto: due Golf (nera e bianca), un'Audi A3 nera, una Panda rossa in bozza; una Golf nera dell'altro salone."""
    s = {"golf_nera": auto(db, targa="AB123CD"), "golf_bianca": auto(db, colore="bianco", prezzo=15900, targa="CD456EF"),
         "audi": auto(db, marca="Audi", modello="A3", colore="nero", prezzo=21000, targa="EF789GH"),
         "panda": auto(db, marca="Fiat", modello="Panda", colore="rossa", prezzo=8900, stato="bozza", targa="GH012IJ"),
         "altrui": auto(db, did=2, targa="ZZ999ZZ")}
    salone_sito(db)
    return s


class Banco:
    """Una persona al banco o in officina che parla con Jarvis: ogni frase ha il suo copione."""

    def __init__(self, db, u=U1):
        self.db, self.u, self.m = db, u, None

    def di(self, frase, *passi):
        self.m = Modello(*passi) if passi else niente_ai
        return C.chiedi(self.db, self.u, frase, crea=self.m)

    def risultato(self, i=0, passo=-1):
        return self.m.r(i, passo)

    def sistema(self, chiamata=0):
        return C.testo_system(self.m.chiamate[chiamata]["system"])


@pytest.fixture
def b(db):
    return Banco(db)


# ------------------------------------------------------------------ 7. numeri e auto dette a voce
def test_conv_quindicimilanove_sulla_golf_nera(b, db, salone):
    g = salone["golf_nera"]
    out = b.di("abbassa la golf nera a quindicimilanove", [("cambia_prezzo", {"testo": "la golf nera", "prezzo": "quindicimilanove"})],
               "Golf nera a 15.900, confermi?")
    assert out["azione"] and "a 15.900 €" in out["azione"]["riassunto"] and prezzo(db, g) == 16500
    si = b.di("sì")
    assert si["ok"] and prezzo(db, g) == 15900


def test_conv_la_nera_e_ambigua(b, db, salone):
    """Due auto nere (Golf e Audi): Jarvis chiede quale, non sceglie a caso e non prepara niente."""
    out = b.di("metti la nera a 15 mila", [("cambia_prezzo", {"testo": "la nera", "prezzo": "15 mila"})], "Quale, la Golf o l'Audi?")
    err = b.risultato()["errore"]
    assert "Golf" in err and "A3" in err and out["azione"] is None and in_attesa(db) == 0


def test_conv_soprannome_poi_targa(b, db, salone):
    b.di("ricordati che la nera è la golf targata AB123CD",
         [("ricorda_preferenza", {"tipo": "soprannome", "soprannome": "la nera", "testo": "la nera è la Golf targata AB123CD"})], "Ok.")
    out = b.di("la nera mettila a 15.500", [("cambia_prezzo", {"testo": "AB 123 CD", "prezzo": 15500})], "Confermi?")
    assert "Soprannomi che usa: la nera è la Golf targata AB123CD" in b.sistema()
    arg = uno(db, "SELECT argomenti FROM studio_azioni WHERE id=%s", out["azione"]["id"])["argomenti"]
    assert arg["id"] == salone["golf_nera"] and prezzo(db, salone["golf_nera"]) == 16500


@pytest.mark.parametrize("detta", ["a b 1 2 3 c d", "la golf targata ab 123 cd", "AB-123-CD", "quella targata ab123cd"])
def test_conv_targa_dettata(b, db, salone, detta):
    out = b.di(f"vendi {detta}", [("vendi_auto", {"testo": detta})], "La segno venduta, confermi?")
    arg = uno(db, "SELECT argomenti FROM studio_azioni WHERE id=%s", out["azione"]["id"])["argomenti"]
    assert arg["id"] == salone["golf_nera"] and stato_auto(db, salone["golf_nera"]) == "in_vendita"


def test_conv_venduta_a_quindicimila_e_cinque(b, db, salone):
    g = salone["golf_bianca"]
    out = b.di("ho venduto la golf bianca a quindicimila e cinque", [("vendi_auto", {"testo": "golf bianca", "prezzo_vendita": "quindicimila e cinque"})],
               "Confermi?")
    assert "a 15.500 €" in out["azione"]["riassunto"] and stato_auto(db, g) == "in_vendita"
    si = b.di("sì, vai")
    assert si["ok"] and stato_auto(db, g) == "venduta"
    assert uno(db, "SELECT venduta_a FROM gestionale_auto WHERE id=%s", g)["venduta_a"] == 15500


@pytest.mark.parametrize("cifra,errore", [("12", "non mi torna"), ("16.500", "è già a 16.500"), ("boh", "non mi torna")])
def test_conv_prezzo_sbagliato_detto_subito(b, db, salone, cifra, errore):
    out = b.di(f"golf nera a {cifra}", [("cambia_prezzo", {"id": salone["golf_nera"], "prezzo": cifra})], "Ridimmelo.")
    assert errore in b.risultato()["errore"] and out["azione"] is None and in_attesa(db) == 0


def test_conv_vendere_due_volte_no(b, db, salone):
    db.execute("UPDATE gestionale_auto SET stato='venduta' WHERE id=%s", (salone["audi"],))
    out = b.di("vendi l'audi", [("vendi_auto", {"id": salone["audi"]})], "È già venduta.")
    assert "già venduta" in b.risultato()["errore"] and out["azione"] is None


# ------------------------------------------------------------------ 8. piano a un solo sì con azioni di moduli diversi
def test_conv_tre_azioni_tre_moduli_un_solo_si(b, db, salone):
    oid = ordine(db)
    out = b.di("abbassa la golf bianca a 15.500, metti la panda in vetrina e manda l'ordine dei filtri",
               [("cambia_prezzo", {"testo": "golf bianca", "prezzo": "15.500"}), ("in_vetrina", {"testo": "panda"}),
                ("invia_ordine", {"ordine_id": oid})], "Faccio tre cose: confermi?")
    az = out["azione"]
    assert len(az["passi"]) == 3 and in_attesa(db) == 1
    assert prezzo(db, salone["golf_bianca"]) == 15900 and stato_auto(db, salone["panda"]) == "bozza" and stato_ordine(db, oid) == "bozza"
    si = b.di("sì")
    assert si["risposta"].startswith("Fatto tutto.") and "annulla" in si["risposta"]
    assert prezzo(db, salone["golf_bianca"]) == 15500 and stato_auto(db, salone["panda"]) == "in_vendita"
    assert stato_ordine(db, oid) == "inviato"
    assert {l["tipo"] for l in si["link"]} >= {"whatsapp"}                    # il messaggio lo manda lui con un tocco


def test_conv_due_fatture_nello_stesso_piano(b, db, monkeypatch):
    """Bug: due azioni senza auto (fattura della scheda 1 e della 2) avevano lo stesso "bersaglio" vuoto e la seconda
    cancellava la prima: un sì faceva una sola fattura."""
    for n in (1, 2):
        l = D.apri_lavoro(db, 1, {"descrizione": f"Tagliando {n}", "cliente": f"Cliente {n}", "targa": f"AA{n}00BB"})
        D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "tipo": "manodopera", "descrizione": "Manodopera", "quantita": 1})
    monkeypatch.setattr(C, "_problemi_fattura", lambda conn, did, c: None)
    fatte = []
    monkeypatch.setattr(D, "fattura_lavoro", lambda conn, did, a: fatte.append(a["lavoro_id"]) or {"ok": True, "numero": f"F{a['lavoro_id']}"})
    numeri = [r["numero"] for r in db.execute("SELECT numero FROM studio_lavori ORDER BY numero").fetchall()]
    out = b.di("fattura la 1 e la 2", [("fattura_lavoro", {"lavoro_id": numeri[0]}), ("fattura_lavoro", {"lavoro_id": numeri[1]})],
               "Due fatture, confermi?")
    assert len(out["azione"]["passi"]) == 2 and fatte == []
    assert b.di("sì")["ok"] and sorted(fatte) == numeri


def test_conv_due_ordini_e_lo_stesso_ordine_due_volte(b, db):
    o1, o2 = ordine(db), ordine(db, fornitore="Pneus Sud", descr="Gomme")
    out = b.di("manda l'ordine 1 e il 2, anzi l'1 a Ricambi Nord",
               [("invia_ordine", {"ordine_id": o1}), ("invia_ordine", {"ordine_id": o2}),
                ("invia_ordine", {"ordine_id": o1, "fornitore": "Ricambi Nord"})], "Confermi?")
    assert len(out["azione"]["passi"]) == 2                                   # l'ordine 1 detto due volte: uno solo
    assert stato_ordine(db, o1) == stato_ordine(db, o2) == "bozza"
    b.di("vabbè")
    assert stato_ordine(db, o1) == stato_ordine(db, o2) == "inviato"


def test_conv_anzi_nella_stessa_frase(b, db, salone):
    out = b.di("abbassala a 15.900... anzi 15.500", [("cambia_prezzo", {"id": salone["golf_nera"], "prezzo": 15900})],
               [("cambia_prezzo", {"id": salone["golf_nera"], "prezzo": "15.500"})], "A 15.500, confermi?")
    assert "a 15.500 €" in out["azione"]["riassunto"] and "passi" not in out["azione"]


def test_conv_piano_massimo_otto(b, db, salone):
    auto_ids = [auto(db, modello=f"Polo {i}", targa=f"PP{i}00PP") for i in range(9)]
    out = b.di("abbassa tutte le polo di 100", [("cambia_prezzo", {"id": a, "prezzo": 15000 + i}) for i, a in enumerate(auto_ids)],
               "Ne preparo 8, confermi?")
    assert len(out["azione"]["passi"]) == C.PIANO_MAX and "al massimo" in b.risultato(8)["errore"]
    assert all(prezzo(db, a) == 16500 for a in auto_ids)


def test_conv_passi_falliti_a_meta(b, db, salone):
    """Cambia prezzo della Golf (venduta nel frattempo), vetrina della Golf (saltata: stessa auto), Audi (riesce)."""
    g, a = salone["golf_bianca"], salone["audi"]
    db.execute("UPDATE gestionale_auto SET stato='bozza' WHERE id=%s", (g,))
    out = b.di("golf bianca a 15.000 e in vetrina, audi a 20.500",
               [("cambia_prezzo", {"id": g, "prezzo": 15000}), ("in_vetrina", {"id": g}), ("cambia_prezzo", {"id": a, "prezzo": "20.500"})],
               "Confermi?")
    assert len(out["azione"]["passi"]) == 3
    db.execute("UPDATE gestionale_auto SET stato='venduta' WHERE id=%s", (g,))
    si = b.di("ok")
    assert si["risposta"].startswith("Fatto 1 su 3.") and "Saltato" in si["risposta"]
    assert [p["ok"] for p in si["esito"]["passi"]] == [False, False, True] and si["esito"]["passi"][1]["saltato"]
    assert prezzo(db, a) == 20500 and prezzo(db, g) == 15900


def test_conv_dopo_il_piano_lei_e_l_ultima_auto(b, db, salone):
    """Dopo il sì a un piano, "mettila in vetrina" parla dell'auto dell'ultimo passo riuscito (prima la memoria restava vuota)."""
    b.di("audi a 20.000", [("cambia_prezzo", {"testo": "audi", "prezzo": 20000}), ("cambia_prezzo", {"testo": "golf bianca", "prezzo": 15000})],
         "Confermi?")
    b.di("sì")
    assert C.contesto(db, 1)["auto"]["id"] == salone["golf_bianca"]


# ------------------------------------------------------------------ 9. conferme: sì, no, scadute, fuori contesto
def test_conv_no_annulla_e_niente_parte(b, db, salone):
    b.di("golf nera a 15.000", [("cambia_prezzo", {"id": salone["golf_nera"], "prezzo": 15000})], "Confermi?")
    no = b.di("no no")
    assert no["risposta"] == "Va bene, lascio stare." and prezzo(db, salone["golf_nera"]) == 16500 and in_attesa(db) == 0
    assert uno(db, "SELECT stato FROM studio_azioni ORDER BY id DESC LIMIT 1")["stato"] == "annullata"


def test_conv_si_fuori_contesto_va_al_modello(b, db, salone):
    out = b.di("sì", "Sì cosa? Dimmi pure.")
    assert out["risposta"] == "Sì cosa? Dimmi pure." and out["azione"] is None and prezzo(db, salone["golf_nera"]) == 16500


def test_conv_no_fuori_contesto_va_al_modello(b, db):
    assert b.di("no", "Ok.")["risposta"] == "Ok."


def test_conv_si_scaduto(b, db, salone):
    b.di("golf nera a 15.000", [("cambia_prezzo", {"id": salone["golf_nera"], "prezzo": 15000})], "Confermi?")
    db.execute("UPDATE studio_azioni SET creato = now() - interval '20 minutes'")
    out = b.di("sì")
    assert "passato troppo tempo" in out["risposta"] and prezzo(db, salone["golf_nera"]) == 16500 and in_attesa(db) == 0


def test_conv_scaduta_poi_altra_frase_poi_si_alla_proposta(b, db, salone):
    """Bug: una conferma scaduta restava "in attesa"; il "sì" detto un'ora dopo a una proposta nuova rispondeva
    "è passato troppo tempo" su quella vecchia invece di andare avanti."""
    b.di("golf nera a 15.000", [("cambia_prezzo", {"id": salone["golf_nera"], "prezzo": 15000})], "Confermi?")
    db.execute("UPDATE studio_azioni SET creato = now() - interval '40 minutes'")
    out = b.di("che appuntamenti ho domani?", [("agenda", {"giorno": "domani"})], "Domani niente. Vuoi che ti fissi Rossi?")
    assert out["azioni_chiuse"] and in_attesa(db) == 0
    si = b.di("sì", "Per che ora?")
    assert si["risposta"] == "Per che ora?" and prezzo(db, salone["golf_nera"]) == 16500


def test_conv_si_rotta_la_frizione_non_conferma(b, db, salone):
    b.di("golf nera a 15.000", [("cambia_prezzo", {"id": salone["golf_nera"], "prezzo": 15000})], "Confermi?")
    out = b.di("si è rotta la frizione della panda", [("lavori", {"testo": "panda"})], "Apro una scheda?")
    assert prezzo(db, salone["golf_nera"]) == 16500 and in_attesa(db) == 0 and out["azioni_chiuse"]
    assert "NON è stata fatta" in b.sistema()


@pytest.mark.parametrize("detto", ["sí", "si'", "Jarvis, sì", "ok ok vai", "sì, mandala", "va bene così", "certo che sì"])
def test_conv_conferme_a_voce(b, db, salone, detto):
    oid = ordine(db)
    b.di("manda l'ordine", [("invia_ordine", {"ordine_id": oid})], "Lo mando a Ricambi Nord, confermi?")
    out = b.di(detto)                                                         # niente modello: il sì lo capisce da solo
    assert out["ok"] and stato_ordine(db, oid) == "inviato"


def test_conv_si_con_punto_di_domanda_non_vale(b, db, salone):
    b.di("golf nera a 15.000", [("cambia_prezzo", {"id": salone["golf_nera"], "prezzo": 15000})], "Confermi?")
    b.di("sì?", "Sì, ti chiedevo se confermi il prezzo.")
    assert prezzo(db, salone["golf_nera"]) == 16500


def test_conv_si_ma_a_un_altra_cifra(b, db, salone):
    g = salone["golf_nera"]
    b.di("golf nera a 15.000", [("cambia_prezzo", {"id": g, "prezzo": 15000})], "Confermi?")
    out = b.di("sì ma a 14.800", [("cambia_prezzo", {"id": g, "prezzo": 14800})], "A 14.800, confermi?")
    assert "14.800" in out["azione"]["riassunto"] and prezzo(db, g) == 16500
    assert uno(db, "SELECT count(*) AS n FROM studio_azioni WHERE stato='scaduta'")["n"] == 1
    b.di("sì")
    assert prezzo(db, g) == 14800


def test_conv_no_e_un_altra_cifra(b, db, salone):
    g = salone["golf_nera"]
    b.di("golf nera a 15.000", [("cambia_prezzo", {"id": g, "prezzo": 15000})], "Confermi?")
    b.di("no, mettila a 15.200", [("cambia_prezzo", {"id": g, "prezzo": 15200})], "A 15.200, confermi?")
    assert uno(db, "SELECT count(*) AS n FROM studio_azioni WHERE stato='annullata'")["n"] == 1 and prezzo(db, g) == 16500
    b.di("perfetto")
    assert prezzo(db, g) == 15200


def test_conv_si_e_poi_un_altra_cosa(b, db, salone):
    oid = ordine(db)
    b.di("manda l'ordine", [("invia_ordine", {"ordine_id": oid})], "Confermi?")
    out = b.di("sì e poi dimmi i lavori aperti", [("lavori", {})], "Non ci sono lavori aperti.")
    assert stato_ordine(db, oid) == "inviato" and out["risposta"].endswith("Non ci sono lavori aperti.")
    assert out["risposta"].startswith("Ordine") and out["link"]                # il link WhatsApp del sì resta


def test_conv_tasto_e_voce_insieme_una_volta_sola(b, db, salone):
    g = salone["golf_nera"]
    out = b.di("golf nera a 15.000", [("cambia_prezzo", {"id": g, "prezzo": 15000})], "Confermi?")
    primo = C.decidi(db, U1, out["azione"]["id"], True)
    secondo = b.di("sì", "Dimmi pure.")                                       # niente più in attesa: va al modello
    assert primo["ok"] and secondo["risposta"] == "Dimmi pure." and prezzo(db, g) == 15000
    assert uno(db, "SELECT count(*) AS n FROM studio_registro WHERE strumento='cambia_prezzo'")["n"] == 1


def test_conv_saloni_separati(db, salone):
    uno_ = Banco(db, U1)
    due = Banco(db, U2)
    uno_.di("golf nera a 15.000", [("cambia_prezzo", {"id": salone["golf_nera"], "prezzo": 15000})], "Confermi?")
    out = due.di("sì", "Non c'è niente da confermare.")
    assert out["risposta"] == "Non c'è niente da confermare." and prezzo(db, salone["golf_nera"]) == 16500
    # e l'altro salone non può nemmeno preparare un'azione su un'auto non sua
    due.di("vendi la 1", [("vendi_auto", {"id": salone["golf_nera"]})], "Non la trovo.")
    assert "non trovata" in due.risultato()["errore"] and in_attesa(db, 2) == 0
    assert uno_.di("sì")["ok"] and prezzo(db, salone["golf_nera"]) == 15000


# ------------------------------------------------------------------ 10. annulla entro 10 minuti
def test_conv_annulla_subito_senza_modello(b, db, salone):
    g = salone["golf_nera"]
    b.di("golf nera a 15.000", [("cambia_prezzo", {"id": g, "prezzo": 15000})], "Confermi?")
    b.di("sì")
    out = b.di("annulla")                                                     # niente modello: torna indietro da solo
    assert out["ok"] and "16.500" in out["risposta"] and prezzo(db, g) == 16500


def test_conv_annulla_un_piano_intero(b, db, salone):
    b.di("golf bianca a 15.000 e audi a 20.000", [("cambia_prezzo", {"id": salone["golf_bianca"], "prezzo": 15000}),
                                                   ("cambia_prezzo", {"id": salone["audi"], "prezzo": 20000})], "Confermi?")
    b.di("sì")
    b.di("torna indietro")
    assert prezzo(db, salone["golf_bianca"]) == 15900 and prezzo(db, salone["audi"]) == 21000


def test_conv_annulla_dopo_dieci_minuti_non_si_puo(b, db, salone):
    g = salone["golf_nera"]
    b.di("golf nera a 15.000", [("cambia_prezzo", {"id": g, "prezzo": 15000})], "Confermi?")
    b.di("sì")
    db.execute("UPDATE studio_registro SET creato = now() - interval '11 minutes'")
    out = b.di("annulla", [("annulla_ultima_azione", {})], "Sono passati più di 10 minuti: rimetto il prezzo a mano?")
    assert "entro 10 minuti" in b.risultato()["motivo"] and prezzo(db, g) == 15000 and out["azione"] is None


def test_conv_annulla_con_una_conferma_in_attesa_e_un_no(b, db, salone):
    b.di("golf nera a 15.000", [("cambia_prezzo", {"id": salone["golf_nera"], "prezzo": 15000})], "Confermi?")
    out = b.di("annulla")
    assert out["risposta"] == "Va bene, lascio stare." and prezzo(db, salone["golf_nera"]) == 16500


def test_conv_annulla_prezzo_cambiato_di_nuovo(b, db, salone):
    g = salone["golf_nera"]
    b.di("golf nera a 15.000", [("cambia_prezzo", {"id": g, "prezzo": 15000})], "Confermi?")
    b.di("sì")
    db.execute("UPDATE gestionale_auto SET prezzo=14000 WHERE id=%s", (g,))      # cambiato a mano nel gestionale
    out = b.di("annulla")
    assert "già stato cambiato" in out["risposta"] and prezzo(db, g) == 14000


def test_conv_annulla_non_tocca_una_cosa_piu_vecchia(b, db, salone):
    """L'ultima cosa fatta non si annulla da qui (un ordine mandato): "annulla" va al modello, e il prezzo cambiato
    prima NON torna indietro per sbaglio."""
    g = salone["golf_nera"]
    oid = ordine(db)
    b.di("golf nera a 15.000", [("cambia_prezzo", {"id": g, "prezzo": 15000})], "Confermi?")
    b.di("sì")
    b.di("manda l'ordine", [("invia_ordine", {"ordine_id": oid})], "Confermi?")
    b.di("sì")
    out = b.di("annulla", "L'ordine è già partito dal tuo WhatsApp: se vuoi avviso io il fornitore.")
    assert out["risposta"].startswith("L'ordine") and prezzo(db, g) == 15000


# ------------------------------------------------------------------ 11. giro degli strumenti, MAX_PASSI, errori
def test_conv_max_passi_senza_niente(b, db, salone):
    out = b.di("che auto ho", *([[("stock", {})]] * C.MAX_PASSI))
    assert len(b.m.chiamate) == C.MAX_PASSI and out["azione"] is None
    assert "sullo schermo vedi cosa ho fatto" in out["risposta"]               # ha letto lo stock: non "chiedimelo più semplice"


def test_conv_max_passi_con_un_azione_pronta(b, db, salone):
    passi = [[("cambia_prezzo", {"id": salone["golf_nera"], "prezzo": 15000})]] + [[("stock", {})]] * (C.MAX_PASSI - 1)
    out = b.di("golf nera a 15.000 e poi...", *passi)
    assert out["azione"] and out["risposta"].endswith("confermi?") and "mi sono fermato" in out["risposta"]
    assert prezzo(db, salone["golf_nera"]) == 16500


def test_conv_max_passi_a_vuoto(b, db, monkeypatch):
    monkeypatch.setattr(C, "MAX_PASSI", 2)
    out = b.di("boh", [("non_esiste", {})], [("non_esiste", {})])
    assert out["risposta"] == "Ci ho girato troppo intorno: chiedimelo in modo più semplice."


def test_conv_troppi_strumenti_in_un_giro(b, db, salone):
    b.di("dimmi tutto", [("stock", {})] * (C.MAX_CHIAMATE + 3), "Ecco.")
    ris = b.m.risultati[0]
    assert sum(1 for r in ris if "troppi passi" in str(r.get("errore"))) == 3


def test_conv_errore_ripetuto_non_si_riprova(b, db):
    b.di("apri il lavoro 999", [("lavoro", {"lavoro_id": 999})], [("lavoro", {"lavoro_id": 999})], "Non c'è.")
    assert "già provato" in b.m.risultati[1][0]["errore"]


def test_conv_modello_si_rompe_a_meta(b, db, salone):
    out = b.di("apri una scheda per la panda e poi...", [("apri_lavoro", {"descrizione": "Tagliando", "cliente": "Rossi"})],
               RuntimeError("rete giù"))
    assert out["errore"] and "interrotto a metà" in out["risposta"]
    assert uno(db, "SELECT count(*) AS n FROM studio_lavori")["n"] == 1              # quello fatto resta (e si vede)


def test_conv_strumento_inventato(b, db):
    b.di("fai la magia", [("bacchetta_magica", {})], "Non posso.")
    assert "non esiste" in b.risultato()["errore"]


# ------------------------------------------------------------------ 12. meccanico: frasi lunghe, errori di battitura, "lui"
def test_conv_meccanico_quattro_richieste(b, db, salone):
    D.carica_ricambio(db, 1, {"codice": "OC90", "descrizione": "Filtro olio", "quantita": 5, "costo": 8})
    dom = f"{(D.ora().date() + timedelta(days=1)).isoformat()} 09:00"
    out = b.di("apri una sceda x la panda di rossi tagliando, mettici il filtro olio, fissa domani alle 9 e ordina le pastiglie",
               [("apri_lavoro", {"descrizione": "Tagliando", "cliente": "Mario Rossi", "telefono": "333 1234567", "marca": "Fiat",
                                 "modello": "Panda", "targa": "gh 012 ij"})],
               [("aggiungi_riga", {"descrizione": "filtro olio"}), ("crea_appuntamento", {"quando": dom, "titolo": "Tagliando Panda"}),
                ("aggiungi_riga", {"descrizione": "Kit pastiglie anteriori"})],
               [("prepara_ordine", {})], "Fatto: scheda, filtro, appuntamento domani alle 9 e ordine delle pastiglie pronto.")
    assert out["azione"] is None and out["passi"] == ["apri_lavoro", "aggiungi_riga", "crea_appuntamento", "aggiungi_riga", "prepara_ordine"]
    num = uno(db, "SELECT numero FROM studio_lavori")["numero"]
    assert uno(db, "SELECT lavoro_id FROM studio_agenda")["lavoro_id"] is not None
    assert uno(db, "SELECT count(*) AS n FROM studio_righe")["n"] == 2
    o = uno(db, "SELECT stato, lavoro_id FROM studio_ordini")
    assert o["stato"] == "bozza"                                                 # preparato, NON mandato: quello vuole il sì
    assert b.risultato(0, 1)["dalla_memoria"].startswith("uso la scheda") and num


def test_conv_meccanico_ore_e_fermalo(b, db):
    l = D.apri_lavoro(db, 1, {"descrizione": "Freni", "cliente": "Anna Bianchi", "targa": "CD456EF"})
    b.di("luca inizia sulla scheda", [("ore_inizia", {"lavoro_id": l["numero"], "operatore": "Luca"})], "Partito.")
    out = b.di("fermalo", [("ore_ferma", {})], "Fermato.")
    assert b.risultato()["dalla_memoria"].startswith("uso la scheda") and out["azione"] is None
    assert uno(db, "SELECT count(*) AS n FROM studio_ore WHERE fine IS NULL")["n"] == 0


def test_conv_meccanico_togli_quella_appena_messa(b, db):
    l = D.apri_lavoro(db, 1, {"descrizione": "Freni", "cliente": "Anna Bianchi"})
    b.di("metti du pastiglie", [("aggiungi_riga", {"lavoro_id": l["numero"], "descrizione": "pastiglie", "quantita": "2"})], "Messe.")
    assert float(uno(db, "SELECT quantita FROM studio_righe")["quantita"]) == 2
    b.di("no toglile", [("togli_riga", {})], "Tolte.")
    assert uno(db, "SELECT count(*) AS n FROM studio_righe")["n"] == 0


def test_conv_meccanico_errori_di_battitura(b, db):
    l = D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": "Rossi"})
    b.di("agiungi filtro olio e un ora di manodopra", [("aggiungi_riga", {"lavoro_id": l["numero"], "descrizione": "Filtro olio"}),
                                                       ("aggiungi_riga", {"lavoro_id": l["numero"], "tipo": "manodopera",
                                                                          "descrizione": "Manodopera", "quantita": 1})], "Fatto.")
    assert uno(db, "SELECT count(*) AS n FROM studio_righe")["n"] == 2


def test_conv_meccanico_messaggio_pronto_non_parte(b, db):
    l = D.apri_lavoro(db, 1, {"descrizione": "Freni", "cliente": "Anna Bianchi", "telefono": "348 111 2222"})
    out = b.di("la panda è pronta, avvisala", [("cambia_stato_lavoro", {"lavoro_id": l["numero"], "stato": "pronto"})],
               [("messaggio_cliente", {"modello": "pronta"})], "Il messaggio per Anna è pronto: mandalo dallo schermo.")
    assert any(x["tipo"] == "whatsapp" for x in out["link"]) and out["azione"] is None
    assert "wa.me" in out["link"][0]["url"]                                       # un link da toccare, niente invio da solo


# ------------------------------------------------------------------ 13. memoria: ricorda, dimentica, preferenze, soprannomi, correzioni
def test_conv_ricorda_e_dimentica(b, db):
    b.di("ricordati che rossi paga sempre a fine mese", [("ricorda_fatto", {"testo": "Rossi paga sempre a fine mese", "soggetto": "Rossi"})], "Ok.")
    b.di("come paga rossi?", "A fine mese.")
    assert "Rossi paga sempre a fine mese" in b.sistema()
    b.di("dimentica quella di rossi", [("dimentica_fatto", {"testo": "rossi paga"})], "Fatto.")
    b.di("come paga rossi?", "Non lo so.")
    assert "Rossi paga" not in b.sistema()


def test_conv_dammi_del_lei_poi_del_tu(b, db):
    """Bug: le due preferenze restavano insieme nel prompt ("dammi del lei; dammi del tu")."""
    b.di("dammi del lei", [("ricorda_preferenza", {"tipo": "stile", "testo": "dammi del lei"})], "Va bene.")
    b.di("no dai, dammi del tu", [("ricorda_preferenza", {"tipo": "stile", "testo": "dammi del tu"})], "Ok.")
    b.di("ciao", "Ciao!")
    s = b.m.chiamate[0]["system"][1]["text"]                                  # la parte che cambia (la fissa ha gli esempi)
    assert "dammi del tu" in s and "dammi del lei" not in s


def test_conv_risposte_corte_poi_lunghe_e_altro_stile_resta(b, db):
    for t in ("rispondimi corto", "dammi del lei", "rispondimi più lungo"):
        C.esegui(db, U1, "ricorda_preferenza", {"tipo": "stile", "testo": t})
    st = C.esegui(db, U1, "cosa_sai_di_me", {})["come_vuoi_che_risponda"]
    assert st == ["dammi del lei", "rispondimi più lungo"]


def test_conv_soprannome_corretto(b, db, salone):
    """Bug: "la nera è la Golf" e poi "no, la nera è l'Audi": restavano tutti e due."""
    C.esegui(db, U1, "ricorda_preferenza", {"tipo": "soprannome", "soprannome": "la nera", "testo": "la nera è la Golf AB123CD"})
    out = C.esegui(db, U1, "ricorda_preferenza", {"tipo": "soprannome", "soprannome": "La Nera", "testo": "la nera è l'Audi A3"})
    assert out["al_posto_di"] == ["la nera è la Golf AB123CD"]
    C.esegui(db, U1, "ricorda_preferenza", {"tipo": "soprannome", "soprannome": "la bianca", "testo": "la bianca è la Golf CD456EF"})
    assert C.esegui(db, U1, "cosa_sai_di_me", {})["soprannomi"] == ["la nera è l'Audi A3", "la bianca è la Golf CD456EF"]


def test_conv_chiamami_marco_e_la_giornata(b, db):
    C.esegui(db, U1, "ricorda_preferenza", {"tipo": "come_chiamarmi", "testo": "chiamami Marco"})
    assert C.nome_titolare(db, 1) == "Marco" and C.giornata(db, 1)["passi"][0]["frase"].startswith(f"{C.giornata(db, 1)['saluto']} Marco!")
    C.esegui(db, U1, "ricorda_preferenza", {"tipo": "come_chiamarmi", "testo": "chiamami pure Gigi"})
    assert C.nome_titolare(db, 1) == "Gigi"
    assert C.nome_titolare(db, 2) is None                                        # l'altro salone non lo sa


def test_conv_chiamami_alle_cinque_non_e_un_nome(db):
    D.ricorda_fatto(db, 1, {"testo": "chiamami alle 5 per Rossi", "soggetto": "nome"})
    assert C.nome_titolare(db, 1) is None


def test_conv_memoria_separata_tra_saloni(db):
    C.esegui(db, U1, "ricorda_fatto", {"testo": "il fornitore delle gomme è Pneus Nord"})
    assert C.esegui(db, U2, "fatti", {})["fatti"] == []
    assert "Pneus Nord" not in C._parti_system(db, 2, frase="gomme")[1]


# ------------------------------------------------------------------ 14. gusti a voce nella conversazione
def test_conv_gusti_niente_citroen_e_km(b, db):
    b.di("niente citroen e niente sopra i 150.000 km", [("cambia_gusti", {"valore": "niente Citroën", "testo": "niente citroen"}),
                                                         ("cambia_gusti", {"valore": "niente sopra i 150.000 km"})], "Segnato.")
    d = {(x["campo"], x["valore"], x["verso"]) for x in GU.detti(db, 1)}
    assert d == {("marca", "citroen", -1), ("km_max", "150000", 1)}
    b.di("anzi fino a 180 mila km", [("cambia_gusti", {"campo": "km_max", "valore": "180 mila"})], "Ok.")
    assert {(x["campo"], x["valore"]) for x in GU.detti(db, 1)} == {("marca", "citroen"), ("km_max", "180000")}


# ------------------------------------------------------------------ 15. suggerimenti e proposte (frequenza, notte)
def test_conv_proposta_ricambio_e_si(b, db):
    l = D.apri_lavoro(db, 1, {"descrizione": "Freni", "cliente": "Anna Bianchi"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "descrizione": "Kit pastiglie anteriori", "codice": "P1"})
    out = b.di("sono arrivate due pastiglie P1", [("carica_ricambio", {"codice": "P1", "descrizione": "Kit pastiglie anteriori", "quantita": 2})],
               "Caricate.")
    assert "lo prendo dal magazzino" in out["risposta"] and out["proposta"]
    b.di("sì", [("correggi_riga", {"riga_id": 1, "prendi_dal_magazzino": True})], "Fatto, la scheda riparte.")
    assert "gli hai appena proposto" in b.sistema()


def test_conv_di_notte_niente_proposte(b, db, monkeypatch):
    monkeypatch.setattr(D, "in_silenzio", lambda t=None: True)
    l = D.apri_lavoro(db, 1, {"descrizione": "Freni", "cliente": "Anna Bianchi"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "descrizione": "Kit pastiglie anteriori", "codice": "P1"})
    out = b.di("arrivate le pastiglie", [("carica_ricambio", {"codice": "P1", "descrizione": "Kit pastiglie anteriori", "quantita": 2})],
               "Caricate.")
    assert out["risposta"] == "Caricate." and "proposta" not in out
    assert "orario di riposo" in b.sistema()


def test_conv_suggerimento_una_volta_ogni_tre_ore(b, db, salone):
    db.execute("UPDATE gestionale_auto SET in_stock_dal = CURRENT_DATE - 90, aggiornato = now() - interval '30 days' WHERE id=%s",
               (salone["audi"],))
    primo = b.di("che auto ho", [("stock", {})], "Hai 3 auto.")
    secondo = b.di("e adesso?", [("stock", {})], "Hai 3 auto.")
    assert "ferma da 90 giorni" in primo["risposta"] and secondo["risposta"] == "Hai 3 auto."


def test_conv_nessuna_proposta_quando_chiede_conferma(b, db, salone):
    db.execute("UPDATE gestionale_auto SET in_stock_dal = CURRENT_DATE - 90, aggiornato = now() - interval '30 days' WHERE id=%s",
               (salone["audi"],))
    out = b.di("golf nera a 15.000", [("cambia_prezzo", {"id": salone["golf_nera"], "prezzo": 15000})], "Confermi?")
    assert "Tra l'altro" not in out["risposta"] and "proposta" not in out


# ------------------------------------------------------------------ 16. canale schermo unico
def test_schermo_alla_pagina_mai_al_modello(b, db, monkeypatch):
    vero = C._gestori

    def con_finto(gate, log_use):
        g = vero(gate, log_use)
        g["finto_schermo"] = lambda conn, user, a: {"ok": True, "trovate": 2, "_schermo": {"auto_aperta": 7},
                                                    "schermo": {"titolo": "Conti", "numero": "1.000 €"}}
        return g
    monkeypatch.setattr(C, "_gestori", con_finto)
    out = b.di("apri la 7", [("finto_schermo", {}), ("finto_schermo", {})], "Aperta.")
    assert out["schermo"]["auto_aperta"] == 7 and len(out["schermo"]["riquadri"]) == 2
    visto = b.m.risultati[0][0]
    assert "_schermo" not in visto and "schermo" not in visto and visto["trovate"] == 2


def test_schermo_anche_dai_passi_del_piano(b, db, salone, monkeypatch):
    vero = D.cambia_prezzo
    monkeypatch.setattr(D, "cambia_prezzo", lambda conn, did, a: {**vero(conn, did, a), "_schermo": {"auto_aperta": a.get("id")}})
    b.di("golf a 15.000 e audi a 20.000", [("cambia_prezzo", {"id": salone["golf_nera"], "prezzo": 15000}),
                                           ("cambia_prezzo", {"id": salone["audi"], "prezzo": 20000})], "Confermi?")
    si = b.di("sì")
    assert si["schermo"] == {"auto_aperta": salone["audi"]}                     # i comandi dopo vincono
    esito = uno(db, "SELECT esito FROM studio_azioni WHERE strumento='piano'")["esito"]
    assert "_schermo" not in json.dumps(esito)


# ------------------------------------------------------------------ 17. /api/studio/giornata: ordine, dati mancanti, moduli che falliscono
def test_giornata_vuota_tutto_tranquillo(db):
    g = C.giornata(db, 1)
    assert [p["chiave"] for p in g["passi"]][0] == "saluto" and g["passi"][-1]["chiave"] == "domanda" and "incompleta" not in g


def test_giornata_un_pezzo_rotto_non_e_tranquilla(db, monkeypatch):
    """Bug: se l'agenda non si leggeva (errore), la giornata diceva "Oggi è tutto tranquillo"."""
    monkeypatch.setattr(D, "agenda", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("giù")))
    g = C.giornata(db, 1)
    assert "tutto tranquillo" not in g["risposta"] and g["incompleta"] == ["agenda"]
    assert g["passi"][1]["chiave"] == "incompleta" and "l'agenda" in g["passi"][1]["frase"]


def test_giornata_modulo_che_fallisce_e_modulo_senza_chiave(db, monkeypatch):
    def rotto(conn, did, adesso):
        raise ValueError("x")

    def senza_chiave(conn, did, adesso):
        return {"frase": "Hai una permuta aperta.", "elementi": None, "dopo": "agenda"}

    def dopo_agenda(conn, did, adesso):
        return {"chiave": "sito", "frase": "Dal sito: una richiesta.", "elementi": [], "dopo": "agenda"}
    monkeypatch.setattr(M, "giornata", lambda: [rotto, senza_chiave, dopo_agenda])
    g = C.giornata(db, 1)
    chiavi = [p["chiave"] for p in g["passi"]]
    # 20/12 priorità: le richieste dal sito (arrivate da sole) prima dell'agenda; i moduli senza gruppo dopo l'agenda
    assert chiavi[:3] == ["saluto", "incompleta", "sito"] and chiavi[3:5] == ["agenda", "test_ondata3_jarvis"]
    assert g["passi"][4]["elementi"] == [] and chiavi[-1] == "domanda"


def test_giornata_ordine_dei_passi(db):
    oggi = D.ora().date().isoformat()
    D.crea_appuntamento(db, 1, {"quando": f"{oggi} 23:50", "titolo": "Ritiro", "cliente": "Mario Rossi"})
    l = D.apri_lavoro(db, 1, {"descrizione": "Freni", "cliente": "Anna Bianchi", "telefono": "348 111 2222", "marca": "Volkswagen",
                              "modello": "Golf"})
    D.cambia_stato_lavoro(db, 1, {"lavoro_id": l["numero"], "stato": "pronto"})
    D.carica_ricambio(db, 1, {"descrizione": "Filtro olio", "quantita": 1, "scorta_min": 3})
    auto(db, marca="Fiat", modello="Punto", giorni=80)
    g = C.giornata(db, 1)
    chiavi = [p["chiave"] for p in g["passi"]]
    assert chiavi.index("pronte") < chiavi.index("ferme") < chiavi.index("scorta") < chiavi.index("agenda")   # 20/12 priorità
    assert g["domanda"]["frase"].startswith("Vuoi che chiamiamo Anna")              # la più urgente: l'auto pronta
    assert all(isinstance(p["elementi"], list) for p in g["passi"])


def test_giornata_notte(db, monkeypatch):
    monkeypatch.setattr(D, "ora", lambda: datetime.now(D.ROMA).replace(hour=23, minute=10))
    monkeypatch.setattr(D, "in_silenzio", lambda t=None: True)
    g = C.giornata(db, 1)
    assert g["silenzio"] and g["saluto"] == "Buonasera"


# ------------------------------------------------------------------ 18. su misura: codice del titolare, stime
def _pin(db, did=1):
    from dealfinder.web import studio_su_misura as SM
    SM.imposta_pin(db, {"id": did, "role": "commerciante"}, {"pin": "4321"})


def test_conv_meccanico_senza_codice_non_cambia_le_stime(b, db):
    """Con il codice del titolare, un telefono non sbloccato: lo dice PRIMA del "Confermi?" (prima chiedeva il sì e poi falliva)."""
    if "su_misura" not in M.MODULI:
        pytest.skip("modulo su misura assente")
    _pin(db)
    meccanico = Banco(db, {"id": 1, "role": "commerciante", "sid": "telefono-officina"})
    out = meccanico.di("le stime sono troppo alte, abbassale del 5", [("parametri_lavoro", {"prudenza_stime_pct": 5})],
                       "Lo può cambiare solo il titolare.")
    assert "solo il titolare" in meccanico.risultato()["errore"] and out["azione"] is None and in_attesa(db) == 0


def test_conv_titolare_sbloccato_cambia_le_stime(db):
    if "su_misura" not in M.MODULI:
        pytest.skip("modulo su misura assente")
    from dealfinder.web import studio_su_misura as SM
    _pin(db)
    tit = {"id": 1, "role": "commerciante", "sid": "telefono-titolare"}
    SM.sblocca(db, tit, {"pin": "4321"})
    t = Banco(db, tit)
    out = t.di("le stime sono troppo alte", [("parametri_lavoro", {"prudenza_stime_pct": "5%"})], "Confermi?")
    assert out["azione"] and "5% più basse" in out["azione"]["riassunto"] and SM.parametri(db, 1) == {}
    t.di("sì")
    assert SM.parametri(db, 1)["prudenza_stime_pct"] == 5
    assert SM.stima(15800, 5) == 15000


def test_su_misura_correggi_stime_una_volta_sola(db):
    if "su_misura" not in M.MODULI:
        pytest.skip("modulo su misura assente")
    from dealfinder.web import studio_su_misura as SM
    SM._salva(db, 1, "parametri", {"prudenza_stime_pct": 10}, "parametri", "prova")
    out = M.correggi(db, U1, "prezzo_mercato", {"veloce": 10000, "giusto": 12000, "alto": 13000})
    assert out["giusto"] == 10800 and "10% più basse" in out["stime_del_salone"]
    assert M.correggi(db, U2, "prezzo_mercato", {"giusto": 12000})["giusto"] == 12000      # l'altro salone no


# ------------------------------------------------------------------ 19. prompt e cache
def test_prompt_cache_parte_fissa_identica(b, db, salone):
    b.di("ciao", "Ciao!")
    primo = b.m.chiamate[0]
    b.di("golf nera a 15.000", [("cambia_prezzo", {"id": salone["golf_nera"], "prezzo": 15000})], "Confermi?")
    secondo = b.m.chiamate
    s1, s2 = primo["system"], secondo[0]["system"]
    assert isinstance(s1, list) and s1[0]["cache_control"] == {"type": "ephemeral", "ttl": "1h"} and "cache_control" not in s1[1]
    assert s1[0]["text"] == s2[0]["text"] and "WRC Auto" in s1[0]["text"] and "50 €/h" in s1[0]["text"]
    assert "Luca, Marco" in s1[0]["text"] and "Adesso:" in s1[1]["text"] and "Adesso:" not in s1[0]["text"]
    assert [t for t in primo["tools"] if not t.get("defer_loading")][-1]["cache_control"] == {"type": "ephemeral", "ttl": "1h"}
    assert sum(1 for t in primo["tools"] if "cache_control" in t) == 1
    giro2 = secondo[1]["messages"][-1]["content"]
    assert giro2[-1]["cache_control"] == {"type": "ephemeral"}                    # i risultati degli strumenti dal secondo giro


def test_prompt_senza_cache(b, db, monkeypatch):
    monkeypatch.setenv("STUDIO_CACHE", "off")
    b.di("ciao", "Ciao!")
    k = b.m.chiamate[0]
    assert isinstance(k["system"], str) and "cache_control" not in k["tools"][-1]


def test_prompt_memoria_di_lavoro_e_frase_lunga(b, db, salone):
    b.di("che golf ho?", [("stock", {"testo": "golf nera"})], "Una Golf nera a 16.500.")
    b.di("e quella?", "Quella è la Golf nera.")
    assert f"auto del salone id {salone['golf_nera']}: Volkswagen Golf a 16.500 €" in b.sistema()
    out = b.di("x" * 9000, "Troppo lungo.")                 # 23/12: 8.000 come la Chat (a 2.000 si perdeva la fine)
    assert len(b.m.chiamate[0]["messages"][-1]["content"]) == 8000 and out["risposta"] == "Troppo lungo."


def test_frase_vuota(b, db):
    assert b.di("   ")["risposta"] == "Dimmi pure."
