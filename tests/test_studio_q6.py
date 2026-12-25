"""Skovo Studio q6: il cervello dell'assistente (studio_cervello) messo alla prova.

Prima parte, senza database: strumenti (schemi validi per l'API), sì/no detti a voce, cifre in italiano, frasi
d'esito, memoria. Seconda parte, con Postgres vero (tests/pg_vero; se non c'è i test saltano): 100 conversazioni
simulate con un modello finto che segue un copione, come le farebbe il titolare di un'officina/salone, e il
risultato controllato nel database. Niente rete, niente modello vero, niente chiavi.
"""
from __future__ import annotations

import json
import re
import types
from datetime import timedelta

import pytest

from dealfinder.web import assistente
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_germania as G

U1 = {"id": 1, "role": "commerciante"}
U2 = {"id": 2, "role": "commerciante"}


# ================================================================== modello finto
class _B(types.SimpleNamespace):
    def model_dump(self):
        return dict(self.__dict__)


def _risposta(blocchi, stop):
    return types.SimpleNamespace(content=blocchi, stop_reason=stop, usage=types.SimpleNamespace(input_tokens=10, output_tokens=5))


class Modello:
    """Segue un copione: ogni passo è una lista di (strumento, argomenti), un testo finale, o una funzione che
    riceve il modello (con i risultati degli strumenti già visti) e ritorna uno dei due."""

    def __init__(self, *passi):
        self.passi = list(passi)
        self.chiamate, self.risultati = [], []

    def __call__(self, **kw):
        self.chiamate.append(kw)
        ultimo = kw["messages"][-1]
        if isinstance(ultimo["content"], list):
            ris = []
            for x in ultimo["content"]:
                if "content" not in x:                       # 23/12: la nota dopo una risposta vuota (blocco di testo)
                    continue
                try:
                    ris.append(json.loads(x["content"]))
                except ValueError:
                    ris.append({"troncato": x["content"]})
            self.risultati.append(ris)
        if not self.passi:
            raise AssertionError("il copione è finito: il modello è stato chiamato una volta di troppo")
        p = self.passi.pop(0)
        if callable(p):
            p = p(self)
        if isinstance(p, Exception):
            raise p
        if isinstance(p, str):
            return _risposta([_B(type="text", text=p)] if p else [], "end_turn")
        blocchi = [_B(type="tool_use", id=f"t{len(self.chiamate)}_{i}", name=n, input=inp) for i, (n, inp) in enumerate(p)]
        return _risposta(blocchi, "tool_use")

    def r(self, i=0, passo=-1):
        """Risultato dell'i-esimo strumento del passo indicato (di default l'ultimo)."""
        return self.risultati[passo][i]


def niente_ai(**kw):
    raise AssertionError("per il sì/no non si chiama il modello")


def parla(db, testo, *passi, u=U1):
    m = Modello(*passi)
    return C.chiedi(db, u, testo, crea=m), m


# ================================================================== senza database: strumenti
NOMI = [t["name"] for t in C.tools()]
TIPI_JSON = {"string", "integer", "number", "boolean", "array", "object"}


def test_nessun_nome_doppio_e_conferme():
    assert len(NOMI) == len(set(NOMI))
    assert {n for n, *_r in C.STRUMENTI}.isdisjoint({t["name"] for t in C.tools_skovo()})
    assert C._CONFERMA == {"vendi_auto", "cambia_prezzo", "fattura_lavoro", "invia_ordine"}


def test_niente_doppioni_anche_se_assistente_ripete_un_nome(monkeypatch):
    finto = list(assistente.TOOLS) + [{"name": "stock", "description": "x", "input_schema": {"type": "object", "properties": {}}}]
    monkeypatch.setattr(assistente, "TOOLS", finto)
    nomi = [t["name"] for t in C.tools()]
    assert len(nomi) == len(set(nomi))


@pytest.mark.parametrize("nome", NOMI)
def test_schema_valido_per_api(nome):
    t = next(x for x in C.tools() if x["name"] == nome)
    assert re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", t["name"])
    assert isinstance(t["description"], str) and len(t["description"]) > 10
    s = t["input_schema"]
    assert s["type"] == "object" and isinstance(s.get("properties", {}), dict)
    for k, v in s.get("properties", {}).items():
        assert v.get("type") in TIPI_JSON, (k, v)
        if "enum" in v:
            assert v["type"] == "string" and v["enum"] and len(v["enum"]) == len(set(v["enum"]))
            assert all(isinstance(e, str) for e in v["enum"])
        if v["type"] == "array":
            assert "items" in v
    req = s.get("required", [])
    assert isinstance(req, list) and len(req) == len(set(req)) and set(req) <= set(s.get("properties", {}))
    json.dumps(t)                                                     # serializzabile così com'è


@pytest.mark.parametrize("nome", NOMI)
def test_ogni_strumento_ha_un_gestore(nome):
    assert nome in C._gestori(lambda *x: None, lambda *x: None)


# 13/12 agente: il prompt non elenca più gli strumenti (li descrivono gli strumenti stessi); quelli che nomina esistono
STRUMENTI_NEL_PROMPT = sorted(set(re.findall(r"\b([a-z]+_[a-z_]+)\b", C.SYSTEM)))


@pytest.mark.parametrize("nome", STRUMENTI_NEL_PROMPT)
def test_il_prompt_nomina_solo_strumenti_veri(nome):
    assert nome in NOMI


def test_prompt_breve_e_senza_segnaposto_dimenticati():
    assert len(C.SYSTEM) < 5000
    for s in ("__SALONE__", "__OGGI__", "__ISO__", "__ORA__", "__TARIFFA__", "__OPERATORI__"):
        assert s in C.SYSTEM
    assert "«Sì, fallo»" in C.SYSTEM and "confermi?" in C.SYSTEM


# ================================================================== sì e no detti a voce
SI_VERI = ["sì", "si", "Sì.", "sì!", "siii", "ok", "OK", "okay", "okk", "va bene", "Va bene così", "vai", "vai pure", "confermo",
           "conferma", "procedi", "certo", "certo che sì", "fallo", "esatto", "giusto", "perfetto", "d'accordo", "sì grazie",
           "sì, grazie mille", "sì sì", "sì vai", "si vai", "ok perfetto", "certo, procedi pure", "sì jarvis", "dai sì",
           "assolutamente sì", "sì, confermo", "  sì  "]
SI_FALSI = ["si è rotta la frizione", "simone ha chiamato", "sì ma a 12.000", "ok ma prima dimmi quanto ci guadagno",
            "si può fare a 12.000?", "sì?", "sicuramente domani", "ok, e la Golf?", "va bene ma cambia il prezzo",
            "certo che no", "sì però aspetta", "okkupato", "giusto per sapere, quanto vale?", "vai a vedere l'agenda",
            "confermo l'appuntamento di domani con Rossi", "sì, a 11.500", "perfetto, poi apri un lavoro", "grazie",
            "dai", "allora", "", "si accende la spia", "sì 12000", "ok no", "esatto ma la seconda"]
NO_VERI = ["no", "No.", "nooo", "annulla", "lascia stare", "lascia perdere", "no grazie", "fermo", "ferma", "aspetta",
           "non farlo", "meglio di no", "no no", "stop", "no, lascia stare", "niente, lascia perdere"]
NO_FALSI = ["nonna Maria ha chiamato", "nove tagliandi oggi", "ferma le ore di Luca", "annulla l'appuntamento di Rossi",
            "aspetta che arrivi il cliente e poi apri il lavoro", "no, mettila a 11.500", "noleggio auto",
            "lascia un promemoria", "fermo macchina scheda 3", "non so", "notizie dalla Germania?", "nord ricambi ha chiamato",
            "stop alle ore di Marco", "niente da fare per la Clio?", "no?"]


@pytest.mark.parametrize("t", SI_VERI)
def test_si_vero(t):
    assert C.SI_RE.match(t) and not C.NO_RE.match(t)


@pytest.mark.parametrize("t", SI_FALSI)
def test_non_e_un_si(t):
    assert not C.SI_RE.match(t)


@pytest.mark.parametrize("t", NO_VERI)
def test_no_vero(t):
    assert C.NO_RE.match(t) and not C.SI_RE.match(t)


@pytest.mark.parametrize("t", NO_FALSI)
def test_non_e_un_no(t):
    assert not C.NO_RE.match(t)


@pytest.mark.parametrize("t,atteso", [("no, mettila a 11.500", True), ("no aspetta, prima apri il lavoro", True),
                                      ("nonna", False), ("no", False), ("annulla l'appuntamento", False)])
def test_no_seguito_da_altro(t, atteso):
    assert bool(C.NO_E_ALTRO_RE.match(t)) is atteso


# ================================================================== cifre, frasi, link (senza database)
@pytest.mark.parametrize("v,atteso", [(12500, 12500), (12500.0, 12500), ("12500", 12500), ("12.500", 12500), ("12.500 €", 12500),
                                      ("12.500,50", 12500.5), ("12,5k", 12500), ("12 mila", 12000), ("12k", 12000),
                                      ("1.250.000", 1250000), ("€ 9.900", 9900), ("12,500", 12500), ("9900 euro", 9900),
                                      ("tanto", None), (None, None), (True, None), ("", None)])
def test_importo(v, atteso):
    assert C._importo(v) == atteso


@pytest.mark.parametrize("v,dec,atteso", [(12500, False, "12.500 €"), (999, False, "999 €"), (1234.5, True, "1.234,50 €"),
                                          (0, True, "0,00 €"), (1250000, False, "1.250.000 €")])
def test_eur(v, dec, atteso):
    assert C._eur(v, dec) == atteso


@pytest.mark.parametrize("nome,out,atteso", [
    ("vendi_auto", {"ok": True, "auto": "BMW Serie 1", "margine": 3500, "annunci_da_togliere": 2},
     "Fatto: BMW Serie 1 venduta, ci hai guadagnato circa 3.500 €. La tolgo da 2 portali."),
    ("vendi_auto", {"ok": True, "auto": "Fiat Panda", "margine": -400, "annunci_da_togliere": 1},
     "Fatto: Fiat Panda venduta, ci hai rimesso circa 400 €. La tolgo da 1 portale."),
    ("vendi_auto", {"ok": True, "auto": "Fiat Panda", "annunci_da_togliere": 0}, "Fatto: Fiat Panda venduta."),
    ("cambia_prezzo", {"ok": True, "auto": "Audi A3", "adesso": 13900}, "Fatto: Audi A3 adesso a 13.900 €."),
    ("fattura_lavoro", {"ok": True, "numero": "3/2026", "inviata_sdi": False}, "Fattura 3/2026 emessa: il file è pronto da scaricare sullo schermo."),
    ("fattura_lavoro", {"ok": True, "numero": "3/2026", "inviata_sdi": True}, "Fattura 3/2026 emessa e inviata allo SDI."),
    ("invia_ordine", {"ok": True, "email": "mailto:x"}, "Ordine pronto: lo mandi al fornitore con un tocco dallo schermo."),
    ("fattura_lavoro", {"ok": False, "motivo": "per la fattura mancano: codice fiscale o partita IVA, CAP"},
     "Per la fattura mancano: codice fiscale o partita IVA, CAP."),
    ("cambia_prezzo", {"errore": "prezzo non valido."}, "Non ci sono riuscito: prezzo non valido."),
    ("altro", {"ok": True}, "Fatto."),
])
def test_frase_esito(nome, out, atteso):
    assert C.frase_esito(nome, out) == atteso


def test_ordine_senza_contatto_del_fornitore():
    assert "non ho il contatto" in C.frase_esito("invia_ordine", {"ok": True, "whatsapp": None, "email": None})


@pytest.mark.parametrize("nome,sez", [("vendi_auto", "stock"), ("sposta_appuntamento", "agenda"), ("invia_ordine", "magazzino"),
                                      ("cacce", "germania"), ("aggiungi_riga", "officina")])
def test_sezione(nome, sez):
    assert C.sezione(nome) == sez


def test_link_da_trova_e_toglie_doppioni():
    out = {"a": {"whatsapp": "https://wa.me/39333?text=x", "testo": "ciao"}, "b": [{"whatsapp": "https://wa.me/39333?text=x"}],
           "messaggio_cliente": "https://wa.me/39444?text=y", "scarica": "/f.xml", "email": ""}
    l = C.link_da(out)
    assert [x["tipo"] for x in l] == ["whatsapp", "whatsapp", "scarica"]
    assert C.link_da({"lista": [{"email": f"mailto:{i}"} for i in range(30)]})[5]["url"] == "mailto:5"
    assert len(C.link_da({"lista": [{"email": f"mailto:{i}"} for i in range(30)]})) == 6


@pytest.mark.parametrize("e,parola", [(KeyError("ordine_id"), "manca un dato (ordine_id)"), (ValueError("invalid literal"), "non è valido"),
                                      (RuntimeError("ERROR: relation listings does not exist SELECT"), "problema tecnico")])
def test_errori_in_frasi(e, parola):
    f = C._frase_errore("x", e)
    assert parola in f and "SELECT" not in f and "literal" not in f


@pytest.mark.parametrize("storia,ruoli", [
    ([{"role": "assistant", "content": "ciao"}, {"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}], ["user", "assistant"]),
    ([{"role": "user", "content": "a"}, {"role": "user", "content": "b"}, {"role": "assistant", "content": "c"}], ["user", "assistant"]),
    ([{"role": "user", "content": "a"}, {"role": "assistant", "content": ""}, {"role": "user", "content": "b"}], []),
    ([{"role": "user", "content": "a"}, {"role": "assistant", "content": [{"type": "text"}]}], []),
    ([{"role": "system", "content": "x"}, {"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}], ["user", "assistant"]),
    (["rotto", None, {"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}], ["user", "assistant"]),
])
def test_storia_sempre_valida(storia, ruoli):
    assert [m["role"] for m in C._alterna(storia)] == ruoli


def test_storia_unisce_due_domande_di_fila():
    m = C._alterna([{"role": "user", "content": "a"}, {"role": "user", "content": "b"}, {"role": "assistant", "content": "c"}])
    assert m[0]["content"] == "a\nb"


def test_blocco_solo_campi_ammessi():
    b = _B(type="tool_use", id="x", name="stock", input={"a": 1}, caller=None, extra="no")
    assert C._blocco(b) == {"type": "tool_use", "id": "x", "name": "stock", "input": {"a": 1}}
    assert C._blocco(_B(type="text", text="ciao", citations=None)) == {"type": "text", "text": "ciao"}


def test_testo_vuoto_senza_database():
    out = C.chiedi(None, U1, "   ", crea=niente_ai)
    assert out["risposta"] == "Dimmi pure." and out["azione"] is None


class _ConnFinta:
    def __init__(self):
        self.rollbacks = 0

    def rollback(self):
        self.rollbacks += 1


def test_esegui_errori_in_frase(monkeypatch):
    conn = _ConnFinta()
    monkeypatch.setattr(D, "lavori", lambda c, did, a: int("abc"))
    out = C.esegui(conn, U1, "lavori", {})
    assert out == {"errore": "un dato non è valido (un numero, una data o un id): ricontrollalo"} and conn.rollbacks == 1
    monkeypatch.setattr(D, "lavori", lambda c, did, a: (_ for _ in ()).throw(D.Errore("scheda 9 non trovata")))
    assert C.esegui(conn, U1, "lavori", {}) == {"errore": "scheda 9 non trovata"}
    assert "sconosciuto" in C.esegui(conn, U1, "vola", {})["errore"]
    monkeypatch.setattr(D, "lavori", lambda c, did, a: a)
    assert C.esegui(conn, U1, "lavori", "non un dizionario") == {}
    monkeypatch.setattr(D, "lavori", lambda c, did, a: None)
    assert C.esegui(conn, U1, "lavori", {}) == {"risultato": None}


# ================================================================== Postgres vero
_PG: dict = {}


def _conn_veloce(base):
    """Come pg_vero.Conn, ma con UN processo psql aperto per tutto il file invece di uno per query (da ~60 ms a pochi ms
    a query: 100 conversazioni restano veloci). Stessa semantica: commit automatico, errori -> RuntimeError."""
    import subprocess
    from tests import pg_vero

    class ConnVeloce(pg_vero.Conn):
        def __init__(self, d, nome):
            super().__init__(d, nome)
            self.p = subprocess.Popen(["psql", "-h", d, "-p", "54329", "-U", "postgres", "-d", nome, "-X", "-q", "-t", "-A",
                                       "-v", "ON_ERROR_STOP=0"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, text=True, bufsize=1)
            self.n = 0
            self._psql("SET synchronous_commit TO off")              # solo per i test: niente fsync a ogni commit

        def _psql(self, sql):
            self.n += 1
            fine = f"__fine_{self.n}__"
            self.p.stdin.write(sql + ";\n\\echo " + fine + "\n")
            self.p.stdin.flush()
            righe = []
            while True:
                r = self.p.stdout.readline()
                if not r:
                    raise RuntimeError("psql chiuso")
                if r.strip() == fine:
                    break
                righe.append(r)
            testo = "".join(righe)
            if re.search(r"(?m)^(psql:.*?)?(ERROR|FATAL):", testo):
                raise RuntimeError(testo.strip()[:500])
            return testo

        def execute(self, sql, params=None):
            testo = pg_vero.componi(sql, params).strip().rstrip(";")
            if re.match(r"(?is)^\s*SET\s+LOCAL\b", testo):
                return pg_vero._Ris([], 0)
            low = testo.lower()
            if low.startswith(("select", "with")) or re.search(r"(?is)\breturning\b", testo):
                q = (f"SELECT coalesce(json_agg(_r_), '[]') FROM ({testo}) _r_" if low.startswith(("select", "with"))
                     else f"WITH _r_ AS ({testo}) SELECT coalesce(json_agg(_r_), '[]') FROM _r_")
                righe = [pg_vero._da_json(r) for r in json.loads(self._psql(q).strip() or "[]")]
                return pg_vero._Ris(righe, len(righe))
            self._psql(testo)
            return pg_vero._Ris([], 0)

    try:
        c = ConnVeloce(base.d, base.db)
        assert c.execute("SELECT 1 AS uno").fetchone() == {"uno": 1}
        return c
    except Exception:
        return base


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_q6")
        if db is not None:
            db = _conn_veloce(db)
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)                 # 12/12: tutte le migrazioni di gestionale e Studio (074-084): "promemoria" è del modulo notifiche
        _PG["db"] = db
    return _PG["db"]


TABELLE = ("studio_ore", "studio_righe", "studio_ordini", "studio_agenda", "studio_lavori", "studio_veicoli", "studio_clienti",
           "studio_ricambi", "studio_avvisi", "studio_azioni", "studio_conversazioni", "studio_cacce", "studio_impostazioni",
           "studio_germania", "gestionale_auto", "gestionale_pratica_saloni", "gestionale_pratica_numeri", "ai_usage",
           "studio_promemoria")


@pytest.fixture
def db():
    d = _db()
    if d is None:
        pytest.skip("Postgres vero non disponibile (tests/pg_vero)")
    d.execute("; ".join(f"DELETE FROM {t}" for t in TABELLE))           # DELETE: su tabelle piccole molto più veloce di TRUNCATE
    D.salva_impostazioni(d, 1, {"tariffa_oraria": 50, "operatori": [{"nome": "Luca"}, {"nome": "Marco"}],
                                "fornitori": [{"nome": "Ricambi Nord", "email": "ordini@rn.example", "telefono": "0212345678"}]})
    return d


def uno(db, sql, *p):
    return db.execute(sql, p or None).fetchone()


def auto(db, marca="BMW", modello="Serie 1", prezzo=12000, comprata=9000, did=1, giorni=10, targa=None):
    return uno(db, "INSERT INTO gestionale_auto (dealer_id, marca, modello, anno, km, prezzo, comprata_a, in_stock_dal, targa) "
                   "VALUES (%s, %s, %s, 2018, 90000, %s, %s, CURRENT_DATE - %s, %s) RETURNING id",
               did, marca, modello, prezzo, comprata, giorni, targa)["id"]


def stato_auto(db, g):
    return uno(db, "SELECT stato, prezzo, venduta_a FROM gestionale_auto WHERE id=%s", g)


def domani(hhmm="10:00"):
    return f"{(D.ora().date() + timedelta(days=1)).isoformat()} {hhmm}"


def azioni(db, did=1):
    return [dict(r) for r in db.execute("SELECT id, strumento, stato, argomenti FROM studio_azioni WHERE dealer_id=%s ORDER BY id",
                                        (did,)).fetchall()]


# ------------------------------------------------------------------ A. aprire un lavoro (10 + 5)
APRI = [
    ("apri un tagliando per Mario Rossi, Panda AB123CD, 85mila km",
     dict(descrizione="Tagliando", cliente="Mario Rossi", targa="AB123CD", marca="Fiat", modello="Panda", km=85000)),
    ("c'è la Golf di Bianchi per le pastiglie, targa ef 456 gh",
     dict(descrizione="Pastiglie anteriori", cliente="Luca Bianchi", targa="ef 456 gh", marca="Volkswagen", modello="Golf")),
    ("frizione da cambiare sulla Punto del signor Esposito, 333 1234567",
     dict(descrizione="Cambio frizione", cliente="Gennaro Esposito", telefono="333 1234567", marca="Fiat", modello="Punto")),
    ("apri scheda: tagliando sulla targa GH789IL", dict(descrizione="Tagliando", targa="GH789IL")),
    ("la Clio di Anna Verdi fa rumore ai freni", dict(descrizione="Rumore ai freni da controllare", cliente="Anna Verdi", marca="Renault", modello="Clio")),
    ("ammortizzatori dietro per Paolo Ferrari, LM-012-NO, 120000 km, del 2015",
     dict(descrizione="Ammortizzatori posteriori", cliente="Paolo Ferrari", targa="LM-012-NO", km=120000, anno=2015)),
    ("cinghia di distribuzione sulla Yaris di Giulia Neri, +39 347 9876543",
     dict(descrizione="Cinghia di distribuzione", cliente="Giulia Neri", telefono="+39 347 9876543", marca="Toyota", modello="Yaris")),
    ("revisione per Sara Galli targa PQ345RS", dict(descrizione="Revisione", cliente="Sara Galli", targa="PQ345RS")),
    ("gomme invernali sulla 500 di Marco Conti", dict(descrizione="Cambio gomme invernali", cliente="Marco Conti", marca="Fiat", modello="500")),
    ("spia motore sulla Focus TU678VZ di Russo", dict(descrizione="Diagnosi spia motore", cliente="Russo", targa="TU678VZ", marca="Ford", modello="Focus")),
]


@pytest.mark.parametrize("frase,arg", APRI)
def test_conv_apri_lavoro(db, frase, arg):
    out, m = parla(db, frase, [("apri_lavoro", arg)], lambda m: f"Ho aperto la scheda {m.r()['numero']}.")
    ris = m.r()
    assert ris["ok"] and out["risposta"] == f"Ho aperto la scheda {ris['numero']}."
    assert out["passi"] == ["apri_lavoro"] and out["aggiorna"] == ["officina"] and out["azione"] is None
    l = uno(db, "SELECT l.descrizione, l.stato, l.km_ingresso, c.nome, c.telefono, v.targa, v.marca FROM studio_lavori l "
                "LEFT JOIN studio_clienti c ON c.id=l.cliente_id LEFT JOIN studio_veicoli v ON v.id=l.veicolo_id WHERE l.numero=%s AND l.dealer_id=1",
            ris["numero"])
    assert l["descrizione"] == arg["descrizione"] and l["stato"] == "aperto"
    if arg.get("cliente"):
        assert l["nome"] == arg["cliente"]
    if arg.get("targa"):
        assert l["targa"] == D.targa_pulita(arg["targa"])
    if arg.get("telefono"):
        assert l["telefono"] == D._telefono(arg["telefono"])
    if arg.get("km"):
        assert l["km_ingresso"] == arg["km"]
    if arg.get("marca"):
        assert l["marca"] == arg["marca"]
    mem = C.memoria(db, 1)
    assert [x["role"] for x in mem] == ["user", "assistant"] and mem[0]["content"] == frase
    # IA 1: il prompt arriva in blocchi (parte fissa in cache + parte che cambia): si controlla il testo intero
    sistema = C.testo_system(m.chiamate[0]["system"])
    assert "WRC Auto" in sistema and D.ora().strftime("%Y-%m-%d") in sistema


APRI_E_FISSA = [
    ("apri un tagliando per Rossi 3331112233 e fissalo domani alle 9", "Mario Rossi", "3331112233", "AA111BB", "09:00"),
    ("Bianchi porta la Golf domani alle 14:30 per la frizione", "Luca Bianchi", "3471112233", "CC222DD", "14:30"),
    ("domani alle 8 arriva la Panda di Verdi, tagliando", "Anna Verdi", None, "EE333FF", "08:00"),
    ("scheda e appuntamento per Neri domani alle 11, freni", "Giulia Neri", "3289998877", None, "11:00"),
    ("fissa Esposito domani 16:00 e apri il lavoro, distribuzione", "Gennaro Esposito", "3381234567", "GG444HH", "16:00"),
]


@pytest.mark.parametrize("frase,cliente,tel,targa,ora", APRI_E_FISSA)
def test_conv_apri_lavoro_e_appuntamento(db, frase, cliente, tel, targa, ora):
    arg = {k: v for k, v in dict(descrizione="Lavoro da frase", cliente=cliente, telefono=tel, targa=targa).items() if v}
    out, m = parla(db, frase, [("apri_lavoro", arg)],
                   lambda m: [("crea_appuntamento", {k: v for k, v in dict(quando=domani(ora), cliente=cliente, telefono=tel, targa=targa,
                                                                           titolo="Officina", lavoro_id=m.r()["numero"]).items() if v})],
                   "Fatto: scheda aperta e appuntamento fissato. Il promemoria per il cliente è pronto, lo mandi tu con un tocco.")
    assert out["passi"] == ["apri_lavoro", "crea_appuntamento"] and out["aggiorna"] == ["agenda", "officina"]
    a = uno(db, "SELECT g.lavoro_id, g.inizio, l.id AS lid, c.nome FROM studio_agenda g JOIN studio_lavori l ON l.id=g.lavoro_id "
                "LEFT JOIN studio_clienti c ON c.id=g.cliente_id WHERE g.dealer_id=1")
    assert a["lavoro_id"] == a["lid"] and a["nome"] == cliente and f"T{ora}" in D._riga({"x": D.dt(a["inizio"])})["x"]
    assert uno(db, "SELECT count(*) AS n FROM studio_clienti WHERE dealer_id=1")["n"] == 1         # nessun cliente doppio
    if tel:
        assert out["link"] and out["link"][0]["url"].startswith("https://wa.me/39" + tel)
    else:
        assert out["link"] == []


# ------------------------------------------------------------------ B. ricambi sulle schede (12)
def _officina(db):
    D.carica_ricambio(db, 1, {"codice": "OC90", "descrizione": "Filtro olio", "quantita": 5, "costo": 8})
    D.carica_ricambio(db, 1, {"codice": "P1", "descrizione": "Kit pastiglie anteriori", "quantita": 1, "costo": 30})
    return D.apri_lavoro(db, 1, {"descrizione": "Tagliando e freni", "cliente": "Mario Rossi", "targa": "AB123CD", "marca": "Fiat", "modello": "Panda"})


RICAMBI = [
    ("metti un filtro olio sulla scheda 1", dict(lavoro_id=1, descrizione="filtro olio"), dict(mag={"OC90": 4}, riga="ok", lav="aperto")),
    ("due filtri olio sulla Panda AB123CD", dict(targa="AB123CD", descrizione="filtro olio", quantita=2), dict(mag={"OC90": 3}, riga="ok")),
    ("aggiungi il ricambio OC90 alla scheda di Rossi", dict(cliente="Rossi", codice="OC90", descrizione=""), dict(mag={"OC90": 4}, riga="ok")),
    ("metti le pastiglie davanti", dict(lavoro_id=1, descrizione="pastiglie"), dict(mag={"P1": 0}, riga="ok", prezzo=39)),
    ("due kit pastiglie sulla 1", dict(lavoro_id=1, descrizione="pastiglie", quantita=2), dict(mag={"P1": 1}, riga="da_ordinare", lav="attesa_ricambi")),
    ("disco freno anteriore, ci costa 45", dict(lavoro_id=1, descrizione="Disco freno anteriore", costo=45), dict(riga="da_ordinare", prezzo=58.5, lav="attesa_ricambi")),
    ("un'ora e mezza di manodopera sulla 1", dict(lavoro_id=1, tipo="manodopera", descrizione="Manodopera", quantita=1.5), dict(riga="ok", prezzo=50)),
    ("smaltimento olio 5 euro", dict(lavoro_id=1, tipo="altro", descrizione="Smaltimento olio", prezzo=5), dict(riga="ok", prezzo=5)),
    ("metti un filtro sulla scheda 99", dict(lavoro_id=99, descrizione="filtro olio"), dict(errore="scheda 99 non trovata", mag={"OC90": 5})),
    ("4 litri di olio 5W30 a 12 euro", dict(lavoro_id=1, descrizione="Olio 5W30", quantita=4, prezzo=12), dict(riga="da_ordinare", prezzo=12)),
    ("aggiungi alla scheda 1", dict(lavoro_id=1, descrizione=""), dict(errore="dimmi cosa aggiungere")),
    ("metti un filtro sulla scheda annullata", dict(lavoro_id=1, descrizione="filtro olio"), dict(errore="già chiusa", annulla=True, mag={"OC90": 5})),
]


@pytest.mark.parametrize("frase,arg,att", RICAMBI)
def test_conv_ricambi(db, frase, arg, att):
    _officina(db)
    if att.get("annulla"):
        D.cambia_stato_lavoro(db, 1, {"lavoro_id": 1, "stato": "annullato"})
    out, m = parla(db, frase, [("aggiungi_riga", arg)],
                   lambda m: ("Non ci sono riuscito: " + m.r()["errore"]) if m.r().get("errore") else "Aggiunto.")
    ris = m.r()
    if att.get("errore"):
        assert att["errore"] in ris["errore"] and out["risposta"].startswith("Non ci sono riuscito")
        assert uno(db, "SELECT count(*) AS n FROM studio_righe")["n"] == 0
    else:
        r = uno(db, "SELECT stato, prezzo_unit FROM studio_righe WHERE id=%s", ris["riga_id"])
        assert r["stato"] == att["riga"]
        if "prezzo" in att:
            assert abs(float(r["prezzo_unit"]) - att["prezzo"]) < 0.01
    for cod, q in att.get("mag", {}).items():
        assert float(uno(db, "SELECT quantita FROM studio_ricambi WHERE codice=%s", cod)["quantita"]) == q
    if att.get("lav"):
        assert uno(db, "SELECT stato FROM studio_lavori WHERE numero=1")["stato"] == att["lav"]


# ------------------------------------------------------------------ C. agenda e promemoria (15)
def test_conv_appuntamento_con_whatsapp(db):
    out, m = parla(db, "fissa Anna Bianchi domani alle 10 per il tagliando, 347 1112233",
                   [("crea_appuntamento", dict(quando=domani("10:00"), titolo="Tagliando", cliente="Anna Bianchi", telefono="347 1112233"))],
                   "Fissato domani alle 10. Il promemoria è pronto, lo mandi tu con un tocco.")
    assert out["link"][0]["tipo"] == "whatsapp" and out["link"][0]["url"].startswith("https://wa.me/393471112233")
    g = uno(db, "SELECT tipo, titolo, stato FROM studio_agenda")
    assert g == {"tipo": "officina", "titolo": "Tagliando", "stato": "fissato"}


@pytest.mark.parametrize("tipo,frase", [("vendita", "domani alle 17 viene Rossi a vedere la BMW"),
                                        ("acquisto", "domani vado a vedere una Golf da un privato alle 11"),
                                        ("altro", "domani alle 15 il commercialista")])
def test_conv_appuntamento_tipi(db, tipo, frase):
    out, m = parla(db, frase, [("crea_appuntamento", dict(quando=domani("17:00"), tipo=tipo, titolo=frase[:30]))], "Segnato.")
    assert uno(db, "SELECT tipo FROM studio_agenda")["tipo"] == tipo and out["aggiorna"] == ["agenda"]


def test_conv_appuntamento_sovrapposto(db):
    D.salva_impostazioni(db, 1, {"operatori": [{"nome": "Luca"}]})       # 23/12: con due meccanici i due lavori ci stanno
    D.crea_appuntamento(db, 1, {"quando": domani("10:00"), "titolo": "Gomme"})
    out, m = parla(db, "metti la revisione di Neri domani alle 10 e mezza",
                   [("crea_appuntamento", dict(quando=domani("10:30"), titolo="Revisione", cliente="Neri"))],
                   lambda m: "Fissato, ma attenzione: " + m.r()["attenzione"])
    assert "Gomme" in m.r()["attenzione"] and "attenzione" in out["risposta"]
    assert uno(db, "SELECT count(*) AS n FROM studio_agenda")["n"] == 2


def test_conv_tipi_diversi_non_si_sovrappongono(db):
    D.crea_appuntamento(db, 1, {"quando": domani("10:00"), "titolo": "Gomme"})
    out, m = parla(db, "domani alle 10 viene un cliente a vedere la Golf",
                   [("crea_appuntamento", dict(quando=domani("10:00"), tipo="vendita", titolo="Visita Golf"))], "Ok.")
    assert m.r()["ok"] and "Gomme" not in m.r().get("attenzione", "")       # il 25 dicembre domani è festa e lo dice: giusto
    assert uno(db, "SELECT count(*) AS n FROM studio_agenda WHERE tipo='vendita'")["n"] == 1


@pytest.mark.parametrize("arg,stato,titoli", [
    (dict(quando=None), "fissato", ["Gomme"]),
    (dict(annulla=True), "annullato", []),
    (dict(fatto=True), "fatto", ["Gomme"]),
])
def test_conv_sposta_annulla_fatto(db, arg, stato, titoli):
    a = D.crea_appuntamento(db, 1, {"quando": domani("10:00"), "titolo": "Gomme"})
    arg = {**arg, "id": a["id"]}
    if "quando" in arg:
        arg["quando"] = domani("15:00")
    out, m = parla(db, "sposta/annulla le gomme di domani", [("sposta_appuntamento", arg)], "Fatto.")
    g = uno(db, "SELECT stato, inizio FROM studio_agenda WHERE id=%s", a["id"])
    assert g["stato"] == stato
    if "quando" in arg:
        assert "T15:00" in D._riga({"x": D.dt(g["inizio"])})["x"]
    assert [x["titolo"] for x in D.agenda(db, 1, {"giorno": "domani"})["appuntamenti"]] == titoli


def test_conv_sposta_appuntamento_che_non_ce(db):
    out, m = parla(db, "sposta l'appuntamento 77 a domani", [("sposta_appuntamento", dict(id=77, quando=domani()))],
                   lambda m: "Non lo trovo: " + m.r()["errore"])
    assert m.r()["errore"] == "appuntamento non trovato"


def test_conv_data_detta_male_diventa_domanda(db):
    out, m = parla(db, "fissa le gomme domani", [("crea_appuntamento", dict(quando="domani", titolo="Gomme"))],
                   [("crea_appuntamento", dict(quando=domani("09:00"), titolo="Gomme"))], "Fissato domani alle 9.")
    assert "data non valida" in m.r(passo=0)["errore"] and m.r(passo=1)["ok"]
    assert uno(db, "SELECT count(*) AS n FROM studio_agenda")["n"] == 1


def test_conv_che_ho_domani(db):
    D.crea_appuntamento(db, 1, {"quando": domani("09:00"), "titolo": "Tagliando", "cliente": "Rossi"})
    D.crea_appuntamento(db, 1, {"quando": domani("15:00"), "titolo": "Consegna Golf", "tipo": "vendita"})
    out, m = parla(db, "che ho domani?", [("agenda", {"giorno": "domani"})],
                   lambda m: f"Domani hai {len(m.r()['appuntamenti'])} appuntamenti.")
    assert out["risposta"] == "Domani hai 2 appuntamenti." and [x["titolo"] for x in m.r()["appuntamenti"]] == ["Tagliando", "Consegna Golf"]


def test_conv_promemoria(db):
    out, m = parla(db, "ricordami alle 15 di chiamare il carrozziere",
                   [("promemoria", dict(testo="chiamare il carrozziere", quando=f"{D.ora().date().isoformat()} 15:00"))], "Te lo ricordo alle 15.")
    r = uno(db, "SELECT tipo, testo, urgente FROM studio_avvisi")
    assert r == {"tipo": "promemoria", "testo": "chiamare il carrozziere", "urgente": True}


def test_conv_promemoria_vuoto(db):
    out, m = parla(db, "ricordami una cosa", [("promemoria", dict(testo=""))], "Cosa ti devo ricordare?")
    assert m.r()["errore"] == "cosa ti devo ricordare?" and uno(db, "SELECT count(*) AS n FROM studio_avvisi")["n"] == 0


def test_conv_appuntamento_con_durata_e_note(db):
    parla(db, "domani alle 9 tagliando lungo, due ore, porta le chiavi di scorta",
          [("crea_appuntamento", dict(quando=domani("09:00"), titolo="Tagliando lungo", durata_min=120, note="chiavi di scorta"))], "Ok.")
    assert uno(db, "SELECT durata_min, note FROM studio_agenda") == {"durata_min": 120, "note": "chiavi di scorta"}


def test_conv_agenda_isolata_tra_saloni(db):
    a = D.crea_appuntamento(db, 2, {"quando": domani("10:00"), "titolo": "Segreto"})
    out, m = parla(db, "sposta l'appuntamento", [("agenda", {"giorno": "domani"}), ("sposta_appuntamento", dict(id=a["id"], annulla=True))], "Ok.")
    assert m.r(0)["appuntamenti"] == [] and m.r(1)["errore"] == "appuntamento non trovato"
    assert uno(db, "SELECT stato FROM studio_agenda WHERE id=%s", a["id"])["stato"] == "fissato"


# ------------------------------------------------------------------ D. ordini ai fornitori (10)
def _da_ordinare(db):
    l = D.apri_lavoro(db, 1, {"descrizione": "Freni", "cliente": "Mario Rossi", "targa": "AB123CD"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "descrizione": "Pastiglie anteriori", "codice": "P1", "costo": 30})
    return l


def test_conv_prepara_ordine(db):
    _da_ordinare(db)
    out, m = parla(db, "prepara l'ordine per la scheda 1 da Ricambi Nord", [("prepara_ordine", dict(lavoro_id=1, fornitore="Ricambi Nord"))],
                   "Bozza pronta: vuoi che la mandi?")
    o = uno(db, "SELECT stato, fornitore, totale FROM studio_ordini")
    assert o["stato"] == "bozza" and o["fornitore"] == "Ricambi Nord" and float(o["totale"]) == 30
    assert out["azione"] is None and out["aggiorna"] == ["magazzino"]


def test_conv_ordine_preparato_mandato_e_confermato(db):
    _da_ordinare(db)
    out, m = parla(db, "ordina le pastiglie della 1 a Ricambi Nord e mandalo",
                   [("prepara_ordine", dict(lavoro_id=1, fornitore="Ricambi Nord"))],
                   lambda m: [("invia_ordine", dict(ordine_id=m.r()["ordine_id"]))],
                   "Mando l'ordine a Ricambi Nord, confermi?")
    assert out["azione"] and "Ricambi Nord" in out["azione"]["riassunto"] and "1 ricambio)" in out["azione"]["riassunto"]
    assert uno(db, "SELECT stato FROM studio_ordini")["stato"] == "bozza"                       # non ancora
    out = C.chiedi(db, U1, "sì, mandalo", crea=niente_ai)
    assert out["ok"] and "un tocco" in out["risposta"] and {l["tipo"] for l in out["link"]} == {"whatsapp", "email"}
    assert uno(db, "SELECT stato FROM studio_ordini")["stato"] == "inviato"
    assert uno(db, "SELECT stato FROM studio_righe")["stato"] == "ordinato"


def test_conv_ordine_annullato(db):
    _da_ordinare(db)
    o = D.prepara_ordine(db, 1, {"lavoro_id": 1})
    parla(db, "manda l'ordine", [("invia_ordine", dict(ordine_id=o["ordine_id"]))], "Confermi?")
    out = C.chiedi(db, U1, "no, lascia stare", crea=niente_ai)
    assert out["risposta"] == "Va bene, lascio stare." and uno(db, "SELECT stato FROM studio_ordini")["stato"] == "bozza"
    assert azioni(db)[-1]["stato"] == "annullata"


def test_conv_ordine_gia_inviato_non_chiede_conferma(db):
    _da_ordinare(db)
    o = D.prepara_ordine(db, 1, {"lavoro_id": 1})
    D.invia_ordine(db, 1, {"ordine_id": o["ordine_id"]})
    out, m = parla(db, "manda l'ordine", [("invia_ordine", dict(ordine_id=o["ordine_id"]))], lambda m: m.r()["errore"])
    assert "già inviato" in m.r()["errore"] and out["azione"] is None and azioni(db) == []


def test_conv_ordine_che_non_esiste(db):
    out, m = parla(db, "manda l'ordine 42", [("invia_ordine", dict(ordine_id=42))], lambda m: m.r()["errore"])
    assert m.r()["errore"] == "l'ordine 42 non c'è" and out["azione"] is None


def test_conv_ordine_arrivato_sblocca_la_scheda(db):
    _da_ordinare(db)
    o = D.prepara_ordine(db, 1, {"lavoro_id": 1})
    D.invia_ordine(db, 1, {"ordine_id": o["ordine_id"]})
    out, m = parla(db, "sono arrivate le pastiglie", [("ordine_arrivato", dict(ordine_id=o["ordine_id"]))], "Arrivato: la scheda 1 riparte.")
    assert m.r()["schede_sbloccate"] == [1] and uno(db, "SELECT stato FROM studio_lavori")["stato"] == "in_lavorazione"


def test_conv_ordine_sotto_scorta(db):
    D.carica_ricambio(db, 1, {"descrizione": "Olio 5W30", "quantita": 1, "scorta_min": 4, "costo": 6, "fornitore": "Ricambi Nord"})
    out, m = parla(db, "ordina quello che sta finendo", [("prepara_ordine", dict(sotto_scorta=True))], "Bozza pronta.")
    assert m.r()["righe"][0]["quantita"] == 7 and m.r()["fornitore"] == "Ricambi Nord"


def test_conv_niente_da_ordinare(db):
    out, m = parla(db, "prepara l'ordine", [("prepara_ordine", {})], lambda m: m.r()["motivo"])
    assert m.r()["ok"] is False and out["risposta"] == "non c'è niente da ordinare"


def test_conv_ordini_in_giro(db):
    _da_ordinare(db)
    o = D.prepara_ordine(db, 1, {"lavoro_id": 1})
    D.invia_ordine(db, 1, {"ordine_id": o["ordine_id"]})
    out, m = parla(db, "che ordini ho in giro?", [("ordini", {"stato": "inviato"})], "Uno, a Ricambi Nord.")
    assert len(m.r()["ordini"]) == 1


def test_conv_ordine_a_fornitore_sconosciuto(db):
    _da_ordinare(db)
    o = D.prepara_ordine(db, 1, {"lavoro_id": 1, "fornitore": "Ricambi Sud"})
    parla(db, "manda l'ordine a Ricambi Sud", [("invia_ordine", dict(ordine_id=o["ordine_id"]))], "Confermi?")
    out = C.chiedi(db, U1, "vai", crea=niente_ai)
    assert out["ok"] and "non ho il contatto" in out["risposta"] and out["link"] == []


# ------------------------------------------------------------------ E. vendita con conferma (12 modi di dire sì)
SI_VENDITA = ["sì", "ok", "confermo", "va bene", "certo", "sì vai", "procedi", "sì grazie", "esatto", "fallo", "perfetto", "Sì!"]


@pytest.mark.parametrize("si", SI_VENDITA)
def test_conv_vendita_confermata(db, si):
    g = auto(db, prezzo=12000, comprata=9000)
    out, m = parla(db, "segna venduta la BMW a 12.500", [("vendi_auto", dict(testo="bmw serie 1", prezzo_vendita=12500))],
                   "Segno venduta la BMW Serie 1 a 12.500 €, confermi?")
    assert out["azione"] and "12.500 €" in out["azione"]["riassunto"] and m.r()["in_attesa_conferma"]
    assert stato_auto(db, g)["stato"] == "in_vendita"                                  # niente senza il sì
    assert azioni(db)[0]["argomenti"]["id"] == g                                      # si conferma QUELLA auto
    out = C.chiedi(db, U1, si, crea=niente_ai)
    assert out["ok"] and "venduta" in out["risposta"] and "3.500 €" in out["risposta"]
    assert stato_auto(db, g) == {"stato": "venduta", "prezzo": 12000, "venduta_a": 12500}
    assert azioni(db)[0]["stato"] == "fatta" and out["azioni_chiuse"] == [azioni(db)[0]["id"]]
    assert out["aggiorna"] == ["stock"] and out["azione"] is None


# ------------------------------------------------------------------ F. annullamento (10 modi di dire no)
NO_VENDITA = ["no", "annulla", "lascia stare", "no grazie", "fermo", "aspetta", "lascia perdere", "non farlo", "meglio di no", "no no"]


@pytest.mark.parametrize("no", NO_VENDITA)
def test_conv_vendita_annullata(db, no):
    g = auto(db)
    parla(db, "vendi la BMW", [("vendi_auto", dict(id=g))], "Segno venduta la BMW, confermi?")
    out = C.chiedi(db, U1, no, crea=niente_ai)
    assert out["risposta"] == "Va bene, lascio stare." and stato_auto(db, g)["stato"] == "in_vendita"
    assert azioni(db)[0]["stato"] == "annullata"
    # un "sì" detto dopo non vende niente: va al modello
    out, m = parla(db, "sì", "Dimmi pure.")
    assert out["risposta"] == "Dimmi pure." and stato_auto(db, g)["stato"] == "in_vendita"


# ------------------------------------------------------------------ G. Germania (8)
def _annuncio(i, prezzo, km=60000, anno=2019, kw=110):
    return {"id": f"de{i}", "url": f"/annunci/x-{i}", "vehicle": {"make": "Volkswagen", "model": "Golf",
            "modelVersionInput": "2.0 TDI", "fuel": "diesel", "transmission": "manuale", "mileageInKm": str(km)},
            "tracking": {"price": str(prezzo), "mileage": str(km), "firstRegistration": f"03/{anno}"},
            "location": {"city": "München"}, "seller": {"type": "p"}, "vehicleDetails": [{"iconName": "speedometer", "data": f"{kw} kW (150 CV)"}],
            "images": []}


@pytest.fixture
def germania(monkeypatch):
    lette = []

    def leggi(url):
        lette.append(url)
        return [_annuncio(1, 15000), _annuncio(2, 17500), _annuncio(3, 9000, km=190000)] if "page=1" in url else []
    vera = G.cerca
    monkeypatch.setattr(G, "cerca", lambda conn, did, a, leggi_=None: vera(conn, did, a, leggi=leggi))
    monkeypatch.setattr(assistente, "prezzo_mercato", lambda conn, u, a: {"ok": True, "giusto": 20000, "n": 12})
    return lette


def test_conv_germania_golf(db, germania):
    out, m = parla(db, "trovami una Golf diesel in Germania", [("cerca_germania", dict(marca="Volkswagen", modello="Golf", carburante="diesel"))],
                   lambda m: f"Ne ho trovate {m.r()['trovate']}, la migliore guadagna circa {m.r()['auto'][0]['guadagno']} euro.")
    assert len(out["germania"]) == 2 and out["germania"][0]["prezzo_germania"] == 15000 and out["aggiorna"] == ["germania"]
    assert "fuel=D" in germania[0]


def test_conv_germania_prezzo_massimo_nella_ricerca(db, germania):
    parla(db, "Golf in Germania sotto i 16 mila", [("cerca_germania", dict(marca="Volkswagen", modello="Golf", prezzo_max=16000))], "Ecco.")
    assert "priceto=16000" in germania[0]


def test_conv_germania_guadagno_minimo(db, germania):
    out, m = parla(db, "Golf in Germania con almeno 2500 di guadagno",
                   [("cerca_germania", dict(marca="Volkswagen", modello="Golf", guadagno_min=2500))], "Ecco.")
    assert out["germania"] and all(x["guadagno"] >= 2500 for x in out["germania"]) and m.r()["trovate"] < 2


def test_conv_germania_senza_marca(db, germania):
    out, m = parla(db, "cosa c'è in Germania?", [("cerca_germania", {})], "Dimmi almeno la marca.")
    assert m.r()["errore"] == "dimmi almeno la marca" and out["germania"] == [] and germania == []


def test_conv_germania_caccia_continua(db, germania):
    out, m = parla(db, "avvisami quando esce una Golf in Germania con 2000 di guadagno",
                   [("salva_caccia", dict(marca="Volkswagen", modello="Golf", guadagno_min=2000))], "Ok, ti avviso io.")
    c = uno(db, "SELECT paese, filtri, attiva FROM studio_cacce")
    assert c["paese"] == "DE" and c["filtri"]["guadagno_min"] == 2000 and c["attiva"]


def test_conv_germania_togli_caccia(db, germania):
    c = G.salva_caccia(db, 1, {"marca": "Audi", "modello": "A4"})
    out, m = parla(db, "togli la ricerca dell'A4", [("cacce", dict(togli=c["id"]))], "Tolta.")
    assert m.r()["cacce"] == [] and uno(db, "SELECT attiva FROM studio_cacce")["attiva"] is False


def test_conv_caccia_in_italia(db, germania):
    parla(db, "cercami sempre Panda in Italia sotto i 6000", [("salva_caccia", dict(paese="IT", marca="Fiat", modello="Panda", prezzo_max=6000))], "Ok.")
    assert uno(db, "SELECT paese FROM studio_cacce")["paese"] == "IT"


def test_conv_germania_conto_import_sullo_schermo(db, germania):
    out, m = parla(db, "Golf tedesca?", [("cerca_germania", dict(marca="Volkswagen", modello="Golf"))], "Ecco.")
    top = out["germania"][0]
    assert top["costi_import"]["totale"] > 0 and top["guadagno"] == 20000 - 15000 - top["costi_import"]["totale"] and top["link"]


# ------------------------------------------------------------------ H. conti e situazione (8)
def _mese_movimentato(db):
    g = auto(db, "Audi", "A3", 14000, 10000, giorni=70)
    D.vendi_auto(db, 1, {"id": g, "prezzo_vendita": 13500})
    auto(db, "Fiat", "Panda", 7000, 5000, giorni=90)
    l = D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": "Rossi"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "descrizione": "Filtro", "costo": 10, "prezzo": 20})
    D.cambia_stato_lavoro(db, 1, {"lavoro_id": l["numero"], "stato": "consegnato"})
    D.apri_lavoro(db, 1, {"descrizione": "Freni", "cliente": "Bianchi"})


@pytest.mark.parametrize("periodo,vendute", [("oggi", 1), ("settimana", 1), ("mese", 1), ("anno", 1), ("mese_scorso", 0)])
def test_conv_conti(db, periodo, vendute):
    _mese_movimentato(db)
    out, m = parla(db, f"come siamo messi ({periodo})?", [("conti", {"periodo": periodo})],
                   lambda m: f"Hai venduto {m.r()['auto_vendute']} auto.")
    c = m.r()
    assert c["auto_vendute"] == vendute and out["risposta"] == f"Hai venduto {vendute} auto."
    if vendute:
        assert c["incasso_auto"] == 13500 and c["margine_auto"] == 3500 and c["officina_lavori_chiusi"] == 1
        assert c["officina_imponibile"] == 20 and c["officina_margine"] == 10
    assert c["lavori_aperti"] == 1 and c["stock_in_vendita"] == 1 and c["valore_stock"] == 7000 and c["ferme_oltre_60"] == 1


def test_conv_auto_ferme(db):
    _mese_movimentato(db)
    auto(db, "Opel", "Corsa", 5000, 4000, giorni=5)
    out, m = parla(db, "quali auto sono ferme da più di 60 giorni?", [("stock", dict(ferme_da_giorni=60))], "Solo la Panda.")
    assert [x["modello"] for x in m.r()["auto"]] == ["Panda"] and m.r()["auto"][0]["margine_previsto"] == 2000


def test_conv_riepilogo(db):
    _mese_movimentato(db)
    out, m = parla(db, "com'è la situazione?", [("riepilogo", {})], "Un lavoro aperto e una Panda ferma.")
    assert m.r()["lavori_aperti"] == 1 and m.r()["auto_ferme_oltre_60"] == 1


def test_conv_lavori_aperti(db):
    _mese_movimentato(db)
    out, m = parla(db, "che lavori ho aperti?", [("lavori", {})], "Solo i freni di Bianchi.")
    assert [x["cliente"] for x in m.r()["lavori"]] == ["Bianchi"]


# ------------------------------------------------------------------ I. conferme difficili (10)
def test_conv_si_ma_a_un_altra_cifra(db):
    g = auto(db)
    parla(db, "vendi la BMW a 12.500", [("vendi_auto", dict(id=g, prezzo_vendita=12500))], "Segno venduta la BMW a 12.500 €, confermi?")
    out, m = parla(db, "sì ma a 12.000", [("vendi_auto", dict(id=g, prezzo_vendita="12.000"))], "Allora a 12.000 €: confermi?")
    assert "NON è stata fatta" in C.testo_system(m.chiamate[0]["system"])          # IA 1: prompt in blocchi (cache)
    assert stato_auto(db, g)["stato"] == "in_vendita"
    a = azioni(db)
    assert [x["stato"] for x in a] == ["scaduta", "attesa"] and a[1]["argomenti"]["prezzo_vendita"] == 12000
    assert "12.000 €" in out["azione"]["riassunto"] and out["azioni_chiuse"] == [a[0]["id"]]
    out = C.chiedi(db, U1, "sì", crea=niente_ai)
    assert stato_auto(db, g)["venduta_a"] == 12000 and "3.000 €" in out["risposta"]


def test_conv_si_e_rotta_la_frizione_non_conferma(db):
    g = auto(db)
    parla(db, "vendi la BMW", [("vendi_auto", dict(id=g, prezzo_vendita=12500))], "Confermi?")
    out, m = parla(db, "si è rotta la frizione della Panda di Rossi",
                   [("apri_lavoro", dict(descrizione="Frizione rotta", cliente="Rossi", marca="Fiat", modello="Panda"))],
                   "Ho aperto la scheda per la frizione. La BMW non l'ho venduta: se vuoi, ridimmelo.")
    assert stato_auto(db, g)["stato"] == "in_vendita" and azioni(db)[0]["stato"] == "scaduta"
    out, m = parla(db, "sì", "Dimmi pure.")
    assert stato_auto(db, g)["stato"] == "in_vendita"


def test_conv_si_a_un_altra_domanda_non_vende(db):
    """Il caso pericoloso: la vendita aspetta, si parla d'altro, il modello chiede "fisso l'appuntamento?" e il titolare dice sì."""
    g = auto(db)
    parla(db, "vendi la BMW", [("vendi_auto", dict(id=g))], "Confermi?")
    parla(db, "apri un tagliando per Rossi", [("apri_lavoro", dict(descrizione="Tagliando", cliente="Rossi"))],
          "Fatto. Vuoi che fissi anche l'appuntamento?")
    out, m = parla(db, "sì", [("crea_appuntamento", dict(quando=domani(), cliente="Rossi", titolo="Tagliando"))], "Fissato domani alle 10.")
    assert stato_auto(db, g)["stato"] == "in_vendita" and out["passi"] == ["crea_appuntamento"]


def test_conv_ok_ma_prima_e_poi_si(db):
    g = auto(db, prezzo=12000, comprata=9000)
    parla(db, "vendi la BMW a 12.500", [("vendi_auto", dict(id=g, prezzo_vendita=12500))], "Confermi?")
    out, m = parla(db, "ok ma prima dimmi quanto ci guadagno", [("stock", dict(testo="bmw"))],
                   [("vendi_auto", dict(id=g, prezzo_vendita=12500))], "Ci guadagni 3.500 €. Confermi la vendita?")
    assert stato_auto(db, g)["stato"] == "in_vendita" and out["azione"]
    C.chiedi(db, U1, "ok", crea=niente_ai)
    assert stato_auto(db, g)["stato"] == "venduta"


def test_conv_conferma_scaduta(db):
    g = auto(db)
    parla(db, "vendi la BMW", [("vendi_auto", dict(id=g))], "Confermi?")
    db.execute("UPDATE studio_azioni SET creato = now() - interval '20 minutes'")
    out = C.chiedi(db, U1, "sì", crea=niente_ai)
    assert "troppo tempo" in out["risposta"] and stato_auto(db, g)["stato"] == "in_vendita" and azioni(db)[0]["stato"] == "scaduta"
    assert C.decidi(db, U1, azioni(db)[0]["id"], True)["ok"] is False


def test_conv_doppia_conferma_vende_una_volta(db):
    g = auto(db)
    parla(db, "vendi la BMW a 12.500", [("vendi_auto", dict(id=g, prezzo_vendita=12500))], "Confermi?")
    aid = azioni(db)[0]["id"]
    assert C.decidi(db, U1, aid, True)["ok"]
    assert C.decidi(db, U1, aid, True) == {"risposta": "Non c'è niente da confermare.", "ok": False}
    assert C.decidi(db, U1, aid, False)["ok"] is False
    assert C.chiedi(db, U1, "sì", crea=Modello("Dimmi pure."))["risposta"] == "Dimmi pure."
    assert uno(db, "SELECT count(*) AS n FROM studio_azioni WHERE stato='fatta'")["n"] == 1


def test_conv_un_salone_non_conferma_per_un_altro(db):
    g = auto(db)
    parla(db, "vendi la BMW", [("vendi_auto", dict(id=g))], "Confermi?")
    aid = azioni(db)[0]["id"]
    out, m = parla(db, "sì", "Non c'è niente in sospeso.", u=U2)
    assert out["risposta"] == "Non c'è niente in sospeso." and azioni(db)[0]["stato"] == "attesa"
    assert C.decidi(db, U2, aid, True)["ok"] is False and C.decidi(db, U2, aid, False)["ok"] is False
    assert stato_auto(db, g)["stato"] == "in_vendita" and azioni(db)[0]["stato"] == "attesa"
    # e non può nemmeno preparare un'azione sulle auto del salone 1
    assert "non trovata" in C.prepara_azione(db, 2, "vendi_auto", {"id": g})["errore"]


def test_conv_due_azioni_importanti_nello_stesso_giro(db):
    g1, g2 = auto(db, "BMW", "Serie 1"), auto(db, "Audi", "A3", prezzo=15000)
    out, m = parla(db, "vendi la BMW e abbassa l'Audi a 14.000",
                   [("vendi_auto", dict(id=g1)), ("cambia_prezzo", dict(id=g2, prezzo=14000))], "Intanto la BMW: confermi?")
    # 12/12 "tutto" (richiesta del cliente): più azioni importanti nella stessa frase = UN piano con UN solo sì
    assert m.r(0)["in_attesa_conferma"] and m.r(1)["in_attesa_conferma"] and m.r(1)["nel_piano"] == 2
    assert [x["strumento"] for x in azioni(db)] == ["piano"] and out["azione"]["id"] == azioni(db)[0]["id"]
    assert len(out["azione"]["passi"]) == 2 and stato_auto(db, g1)["stato"] == "in_vendita"


def test_conv_cambia_prezzo_detto_all_italiana(db):
    g = auto(db, "Audi", "A3", prezzo=14000)
    out, m = parla(db, "metti l'A3 a 12.500", [("cambia_prezzo", dict(testo="audi a3", prezzo="12.500 €"))], "")
    assert out["risposta"] == "Cambio il prezzo della Audi A3 da 14.000 € a 12.500 €: confermi?"      # la domanda la aggiunge il cervello
    assert stato_auto(db, g)["prezzo"] == 14000
    out = C.chiedi(db, U1, "confermo", crea=niente_ai)
    assert out["risposta"] == "Fatto: Audi A3 adesso a 12.500 €." and stato_auto(db, g)["prezzo"] == 12500


def test_conv_fattura_senza_dati_e_poi_con_conferma(db):
    l = D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": "Mario Rossi"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "tipo": "manodopera", "quantita": 2})
    out, m = parla(db, "fai la fattura della scheda 1", [("fattura_lavoro", dict(lavoro_id=1))], lambda m: m.r()["errore"])
    assert "codice fiscale" in m.r()["errore"] and out["azione"] is None and azioni(db) == []
    c = D.trova_cliente(db, 1, "Mario Rossi")
    D.salva_cliente(db, 1, {"id": c["id"], "codice_fiscale": "RSSMRA80A01F205X", "indirizzo": "Via Verdi 1", "cap": "20099",
                            "comune": "Sesto San Giovanni", "provincia": "MI"})
    db.execute("INSERT INTO gestionale_pratica_saloni (dealer_id, ragione_sociale, piva, indirizzo, civico, cap, comune, provincia) "
               "VALUES (1, 'WRC Auto srl', '12345678903', 'Via Milano', '10', '20099', 'Sesto San Giovanni', 'MI')")
    out, m = parla(db, "adesso falla, pagata in contanti", [("fattura_lavoro", dict(cliente="Rossi", pagamento="contanti"))],
                   "Emetto la fattura della scheda 1 per 122 euro, confermi?")
    assert out["azione"]["riassunto"] == "emetto la fattura della scheda 1 per 122,00 € IVA inclusa"
    assert uno(db, "SELECT stato FROM studio_lavori")["stato"] == "aperto"
    out = C.chiedi(db, U1, "sì", crea=niente_ai)
    assert out["ok"] and out["risposta"].startswith("Fattura 1/") and out["link"][0]["tipo"] == "scarica"
    assert uno(db, "SELECT stato FROM studio_lavori")["stato"] == "fatturato"
    out, m = parla(db, "rifalla", [("fattura_lavoro", dict(lavoro_id=1))], "Già fatta.")
    assert "già fatturata" in m.r()["errore"] and out["azione"] is None


# ================================================================== altri casi del cervello (Postgres vero)
def test_vendere_due_volte_no(db):
    g = auto(db)
    D.vendi_auto(db, 1, {"id": g, "prezzo_vendita": 12000})
    assert "già venduta" in C.prepara_azione(db, 1, "vendi_auto", {"id": g, "prezzo_vendita": 11000})["errore"]
    assert stato_auto(db, g)["venduta_a"] == 12000


@pytest.mark.parametrize("arg,parola", [({"testo": "audi a3"}, "dimmi il prezzo nuovo"), ({"testo": "audi a3", "prezzo": 50}, "non mi torna"),
                                        ({"testo": "audi a3", "prezzo": "tanto"}, "non mi torna"), ({"testo": "audi a3", "prezzo": 14000}, "è già a 14.000 €"),
                                        ({"testo": "ferrari"}, "non trovata"), ({"id": "abc", "prezzo": 1000}, "quale auto")])
def test_cambia_prezzo_controllato_prima_del_si(db, arg, parola):
    auto(db, "Audi", "A3", prezzo=14000)
    out = C.prepara_azione(db, 1, "cambia_prezzo", arg)
    assert parola in out["errore"] and azioni(db) == []


def test_auto_ambigua_chiede_quale(db):
    auto(db, "Fiat", "Panda", 5000)
    auto(db, "Fiat", "Panda", 6000)
    assert "più auto" in C.prepara_azione(db, 1, "vendi_auto", {"testo": "panda"})["errore"]


def test_memoria_tagliata_e_inizia_con_user(db):
    m = []
    for i in range(15):
        m += [{"role": "user", "content": f"d{i}"}, {"role": "assistant", "content": f"r{i}"}]
    C.ricorda(db, 1, [{"role": "assistant", "content": "saluto"}] + m)
    mem = C.memoria(db, 1)
    assert len(mem) == C.MEMORIA_MESSAGGI and mem[0] == {"role": "user", "content": "d7"} and mem[-1]["content"] == "r14"


def test_memoria_vecchia_dimenticata_e_dimentica(db):
    C.ricorda(db, 1, [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}])
    assert len(C.memoria(db, 1)) == 2 and C.memoria(db, 2) == []
    db.execute("UPDATE studio_conversazioni SET aggiornato = now() - interval '9 hours'")
    assert C.memoria(db, 1) == []
    C.ricorda(db, 1, [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}])
    C.dimentica(db, 1)
    assert C.memoria(db, 1) == []


def test_la_storia_arriva_al_modello(db):
    parla(db, "ciao", "Ciao!")
    out, m = parla(db, "e allora?", "Dimmi.")
    assert [x["content"] for x in m.chiamate[0]["messages"]] == ["ciao", "Ciao!", "e allora?"]


def test_system_per(db):
    s = C.system_per(db, 1, "Nota: prova")
    assert "WRC Auto" in s and "50 €" in s and "Luca, Marco" in s and s.endswith("Nota: prova")
    assert D.ora().strftime("%Y-%m-%d") in s and "__" not in s
    assert "non indicati" in C.system_per(db, 2)


def test_max_passi(db):
    m = Modello(*([[("lavori", {})]] * C.MAX_PASSI))
    out = C.chiedi(db, U1, "gira", crea=m)
    assert len(m.chiamate) == C.MAX_PASSI and "troppo intorno" in out["risposta"] and len(out["passi"]) == C.MAX_PASSI


def test_strumento_sconosciuto(db):
    out, m = parla(db, "vola", [("vola", {"alto": True})], "Non so volare.")
    assert "non esiste" in m.r()["errore"] and out["passi"] == ["vola"]


# 23/12: senza aver fatto niente non si dice più «Fatto.»: si richiede una volta, poi lo si ammette
@pytest.mark.parametrize("passi,atteso", [(("", ""), "Non l'ho ancora fatto"), (("   ", "Eccomi, dimmi."), "Eccomi, dimmi."),
                                          (([("lavori", {})], "", ""), "Ho guardato, ma"),
                                          (([("apri_lavoro", {"descrizione": "Tagliando", "cliente": "Rossi"})], "", ""), "Fatto.")])
def test_risposta_senza_testo(db, passi, atteso):
    out, m = parla(db, "fai", *passi)
    assert out["risposta"].startswith(atteso)


def test_tool_use_senza_blocchi_non_si_blocca(db):
    def crea(**kw):
        return _risposta([_B(type="text", text="Eccomi.")], "tool_use")
    out = C.chiedi(db, U1, "ehi", crea=crea)
    assert out["risposta"] == "Eccomi."


def test_modello_guasto_subito(db):
    out = C.chiedi(db, U1, "ciao", crea=lambda **kw: (_ for _ in ()).throw(RuntimeError("529 overloaded")))
    assert out["errore"] and "riprova" in out["risposta"]
    assert C.memoria(db, 1)[0]["content"] == "ciao"          # 23/12: «riprova» deve sapere cosa riprovare


def test_modello_guasto_a_meta(db):
    out, m = parla(db, "apri un lavoro per Rossi", [("apri_lavoro", dict(descrizione="Tagliando", cliente="Rossi"))], RuntimeError("timeout"))
    assert out["errore"] and "a metà" in out["risposta"] and out["passi"] == ["apri_lavoro"]
    assert uno(db, "SELECT count(*) AS n FROM studio_lavori")["n"] == 1 and len(C.memoria(db, 1)) == 2


def test_errore_tecnico_senza_sql(db):
    out, m = parla(db, "cercami una Golf in Italia", [("cerca_affari", dict(marca="Volkswagen"))], "Non riesco.")
    e = m.r()["errore"]
    assert "SELECT" not in e and "relation" not in e and e


def test_link_doppi_una_volta(db):
    D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": "Rossi", "telefono": "3331234567"})
    out, m = parla(db, "scrivi a Rossi", [("messaggio_cliente", dict(cliente="Rossi", testo="Ciao"))],
                   [("messaggio_cliente", dict(cliente="Rossi", testo="Ciao"))], "Pronto.")
    assert len(out["link"]) == 1 and out["link"][0]["url"].startswith("https://wa.me/393331234567")


def test_pronto_prepara_il_messaggio_ma_non_lo_manda(db):
    D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": "Rossi", "telefono": "3331234567", "marca": "Fiat", "modello": "Panda", "targa": "AB123CD"})
    out, m = parla(db, "la Panda di Rossi è pronta", [("cambia_stato_lavoro", dict(targa="AB123CD", stato="pronto"))],
                   "Segnata pronta: il messaggio è pronto, lo mandi tu con un tocco.")
    assert out["link"][0]["tipo"] == "whatsapp" and "pronta" in out["link"][0]["testo"]
    assert uno(db, "SELECT stato FROM studio_lavori")["stato"] == "pronto"


def test_briefing_al_singolare(db):
    D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": "Rossi"})
    D.carica_ricambio(db, 1, {"descrizione": "Olio", "quantita": 1, "scorta_min": 3})
    auto(db, giorni=90)
    r = C.briefing(db, 1)["risposta"]
    assert "c'è 1 lavoro aperto" in r and "1 ricambio è sotto scorta" in r and "1 auto ferma da più" in r
    assert "1 lavori" not in r and "1 ricambi " not in r


def test_briefing_al_plurale_e_agenda(db):
    for n in ("Rossi", "Bianchi"):
        D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": n})
    D.crea_appuntamento(db, 1, {"quando": f"{D.ora().date().isoformat()} 23:59", "titolo": "Chiusura"})
    r = C.briefing(db, 1)["risposta"]
    assert "ci sono 2 lavori aperti" in r and "1 appuntamento" in r and "23:59" in r


def test_briefing_agenda_libera(db):
    assert "agenda è libera" in C.briefing(db, 1)["risposta"]


def test_azione_in_attesa_e_scaduta(db):
    g = auto(db)
    a = C.prepara_azione(db, 1, "vendi_auto", {"id": g})
    assert C.azione_in_attesa(db, 1)["id"] == a["azione_id"] and C.azione_in_attesa(db, 2) is None
    db.execute("UPDATE studio_azioni SET creato = now() - interval '16 minutes'")
    assert C.azione_in_attesa(db, 1) is None and C._attesa_scaduta(db, 1)["id"] == a["azione_id"]
    assert C.decidi(db, U1, a["azione_id"], True)["risposta"].startswith("È passato troppo tempo")
    assert stato_auto(db, g)["stato"] == "in_vendita"


def test_nuova_azione_scade_la_vecchia(db):
    g = auto(db)
    a1 = C.prepara_azione(db, 1, "vendi_auto", {"id": g})
    a2 = C.prepara_azione(db, 1, "cambia_prezzo", {"id": g, "prezzo": 11000})
    assert C.decidi(db, U1, a1["azione_id"], True)["ok"] is False
    assert C.decidi(db, U1, a2["azione_id"], True)["ok"] and stato_auto(db, g) == {"stato": "in_vendita", "prezzo": 11000, "venduta_a": None}


def test_no_con_altro_annulla_e_ascolta(db):
    g = auto(db, prezzo=12000)
    parla(db, "vendi la BMW", [("vendi_auto", dict(id=g, prezzo_vendita=12500))], "Confermi?")
    out, m = parla(db, "no, abbassala a 11.500", [("cambia_prezzo", dict(id=g, prezzo=11500))], "Abbasso a 11.500 €, confermi?")
    assert [x["stato"] for x in azioni(db)] == ["annullata", "attesa"] and stato_auto(db, g)["stato"] == "in_vendita"
    C.chiedi(db, U1, "sì", crea=niente_ai)
    assert stato_auto(db, g) == {"stato": "in_vendita", "prezzo": 11500, "venduta_a": None}


def test_decidi_id_strano(db):
    assert C.decidi(db, U1, "abc", True)["ok"] is False
    assert C.decidi(db, U1, 999, False)["ok"] is False


def test_errore_dopo_il_si_segnato(db):
    l = D.apri_lavoro(db, 1, {"descrizione": "Tagliando", "cliente": "Mario Rossi"})
    D.aggiungi_riga(db, 1, {"lavoro_id": l["numero"], "tipo": "manodopera", "quantita": 1})
    c = D.trova_cliente(db, 1, "Mario Rossi")
    D.salva_cliente(db, 1, {"id": c["id"], "codice_fiscale": "RSSMRA80A01F205X", "indirizzo": "Via Verdi 1", "cap": "20099",
                            "comune": "Sesto", "provincia": "MI"})
    # IA 1: i dati fiscali del salone si controllano già PRIMA del sì (meglio dirlo subito che far confermare una
    # fattura che non può partire): senza, l'azione non si prepara nemmeno
    assert "dati fiscali del salone" in C.prepara_azione(db, 1, "fattura_lavoro", {"lavoro_id": 1})["errore"] and azioni(db) == []
    # l'errore DOPO il sì resta segnato: i dati del salone spariscono tra la domanda e la conferma
    db.execute("INSERT INTO gestionale_pratica_saloni (dealer_id, ragione_sociale, piva) VALUES (1, 'WRC Auto srl', '12345678903')")
    a = C.prepara_azione(db, 1, "fattura_lavoro", {"lavoro_id": 1})
    db.execute("DELETE FROM gestionale_pratica_saloni")
    out = C.decidi(db, U1, a["azione_id"], True)                      # mancano i dati fiscali del salone
    assert out["ok"] is False and out["risposta"].startswith("Mancano i dati fiscali") and azioni(db)[0]["stato"] == "errore"
