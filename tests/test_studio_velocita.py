"""15/12, piano di velocità di Jarvis (docs: Skovo-Studio-Piano-Velocita) e foto con l'AI tolte.

- foto con l'AI spente (FOTO_AI non «on»): nessuno strumento le fa, «migliora_foto» vale sempre false, il manuale non
  le nomina, il gestionale non ha più il fornitore;
- frasi semplici al modello veloce; azioni importanti e lavori «da pensare» ripresi dal modello forte; modello veloce
  giù = forte per 10 minuti;
- comandi diretti senza modello («apri lo stock», «cerca la BMW nello stock»);
- cosa manca a Chrome detto prima del sì.
Con Postgres vero dove serve (tests/pg_vero, come test_studio_q6); niente rete, niente modello vero.
"""
from __future__ import annotations

import json
import time

import pytest

from dealfinder.integrazioni import foto_ai as FA
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_moduli as M
from tests.test_studio_q6 import Modello, U1, auto, azioni, db, niente_ai  # noqa: F401


# ------------------------------------------------------------------ foto con l'AI tolte
@pytest.fixture
def spente(monkeypatch):
    monkeypatch.delenv("FOTO_AI", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "chiave-finta")
    monkeypatch.setenv("FOTO_AI_KEY", "finto")


def test_foto_ai_spente_dappertutto(spente):
    assert not FA.attiva() and FA.provider_attivo() is None and FA.crea_provider() is None
    assert FA.crea_provider("nanobanana") is None and FA.provider_scontorno() is None
    t = {x["name"]: x for x in C.tools()}
    assert not C.FOTO_AI_STRUMENTI & set(t)
    assert "miglior" not in json.dumps(t, ensure_ascii=False).lower()
    assert "migliora_foto" not in t["aggiungi_auto"]["input_schema"]["properties"]
    assert "pubblica" in t["aggiungi_auto"]["input_schema"]["properties"]          # il resto resta
    assert C._senza_foto_ai("prepara_e_pubblica", {"id": 3}) == {"id": 3, "migliora_foto": False}
    assert C._senza_foto_ai("aggiungi_auto", {"migliora_foto": True, "marca": "Fiat"})["migliora_foto"] is False
    assert C._senza_foto_ai("stock", {"testo": "golf"}) == {"testo": "golf"}
    for nome in C.FOTO_AI_STRUMENTI:
        assert "tolte" in C.esegui(None, U1, nome, {})["errore"]
    p = C._prompt_senza_foto_ai(M.prompt())
    assert "migliora_foto" not in p and "TOLTO" in p


def test_foto_ai_accese_come_prima(monkeypatch):
    monkeypatch.setenv("FOTO_AI", "on")
    monkeypatch.setenv("FOTO_AI_KEY", "finto")
    assert FA.attiva() and FA.provider_attivo() == "finto"
    t = {x["name"]: x for x in C.tools()}
    assert "migliora_foto" in t and "migliora_foto" in t["aggiungi_auto"]["input_schema"]["properties"]
    assert C._senza_foto_ai("prepara_e_pubblica", {"id": 3}) == {"id": 3}


# ------------------------------------------------------------------ quale modello
@pytest.mark.parametrize("frase,semplice", [
    ("apri lo stock", True), ("che appuntamenti ho domani?", True), ("cerca il cliente Rossi", True),
    ("fissa un appuntamento domani alle 10 con Bianchi", True), ("ciao", True), ("dimmi quante auto ho in stock", True),
    ("mostrami le foto della Jaguar", True), ("ricordami domani di chiamare Rossi", True),
    ("valutami questa permuta", False), ("quanto vale la Golf?", False), ("pubblica la Jaguar su autoscout", False),
    ("metti la Golf a 14.900", False), ("vendi la BMW a 12.500", False), ("scrivi a Rossi che è pronta", False),
    ("perché il margine è basso?", False), ("dimmi " + "x" * 200, False), ("", False),
])
def test_frase_semplice(frase, semplice):
    assert C.frase_semplice(frase) is semplice


@pytest.fixture
def due_modelli(monkeypatch):
    monkeypatch.setenv("STUDIO_VELOCE", "auto")
    monkeypatch.setenv("STUDIO_MODEL", "forte-x")
    monkeypatch.setenv("STUDIO_MODEL_VELOCE", "veloce-x")
    monkeypatch.setenv("STUDIO_DIRETTI", "off")
    C._VELOCE_FUORI["fino"] = 0.0
    yield
    C._VELOCE_FUORI["fino"] = 0.0


def _modelli(m):
    return [k["model"] for k in m.chiamate]


def test_scelta_del_modello_senza_db(due_modelli):
    assert C.modello_veloce("che appuntamenti ho domani?", None, "forte-x") == "veloce-x"
    assert C.modello_veloce("valutami questa permuta", None, "forte-x") is None
    assert C.modello_veloce("apri lo stock", {"blocchi": [{"type": "image"}]}, "forte-x") is None      # con i file: forte
    assert C.modello_veloce("apri lo stock", {"da_fuori": "file"}, "forte-x") is None
    assert C.modello_veloce("apri lo stock", None, "forte-x", con_nota=True) is None                 # un sì appena saltato
    assert C.modello_veloce("apri lo stock", None, "veloce-x") is None                               # stesso modello


def test_frase_semplice_resta_sul_veloce(db, due_modelli):
    m = Modello([("agenda", dict(giorno="domani"))], "Domani non hai appuntamenti.")
    out = C.chiedi(db, U1, "che appuntamenti ho domani?", crea=m)
    assert _modelli(m) == ["veloce-x", "veloce-x"] and out["risposta"].startswith("Domani non hai")


def test_frase_complessa_va_al_forte(db, due_modelli):
    m = Modello("Te lo spiego.")
    C.chiedi(db, U1, "perché il margine della BMW è basso?", crea=m)
    assert _modelli(m) == ["forte-x"]


def test_azione_importante_la_decide_il_forte(db, due_modelli):
    g = auto(db)
    passo = [("vendi_auto", dict(id=g, prezzo_vendita=12500))]
    m = Modello(passo, passo, "Segno venduta la BMW a 12.500: confermi?")
    out = C.chiedi(db, U1, "segna venduta domani la BMW a 12.500", crea=m)
    assert _modelli(m) == ["veloce-x", "forte-x", "forte-x"]              # il giro del veloce si butta, decide il forte
    assert out["azione"] and len(azioni(db)) == 1 and azioni(db)[0]["stato"] == "attesa"
    assert all(k["messages"][-1]["role"] == "user" for k in m.chiamate[:2])   # stessa domanda, niente giro a metà


def test_modello_veloce_giu_passa_al_forte(db, due_modelli):
    m = Modello(RuntimeError("404 model not found"), "Ciao!")
    out = C.chiedi(db, U1, "ciao", crea=m)
    assert _modelli(m) == ["veloce-x", "forte-x"] and out["risposta"] == "Ciao!" and not out.get("errore")
    assert C._VELOCE_FUORI["fino"] > time.time() + 300
    m2 = Modello("Eccomi.")
    C.chiedi(db, U1, "ciao", crea=m2)
    assert _modelli(m2) == ["forte-x"]                                    # per 10 minuti non lo si riprova


def test_spento_sempre_forte(db, due_modelli, monkeypatch):
    monkeypatch.setenv("STUDIO_VELOCE", "off")
    m = Modello("Ciao!")
    C.chiedi(db, U1, "ciao", crea=m)
    assert _modelli(m) == ["forte-x"]


# ------------------------------------------------------------------ comandi diretti
class _Niente:
    def rollback(self):
        pass


@pytest.mark.parametrize("frase,tab", [
    ("apri lo stock", "stock"), ("vai in agenda", "agenda"), ("torna a oggi", "oggi"), ("apri l'agenda", "agenda"),
    ("vai all'officina", "officina"), ("vai su misura", "su_misura"), ("Apri Stock.", "stock"), ("apri il calendario", "planner"),
    ("apri una scheda per Rossi", None), ("mostrami lo stock fermo da 60 giorni", None), ("apri la scheda 12", None),
    ("apri", None), ("cerca una golf diesel", None), ("mostrami le fatture di Rossi", None),
])
def test_apri_sezione_senza_modello(frase, tab, monkeypatch):
    monkeypatch.delenv("STUDIO_DIRETTI", raising=False)
    r = C.comando_diretto(_Niente(), 1, frase)
    assert ((r or {}).get("schermo") or {}).get("tab") == tab


def test_diretti_dalla_frase_al_risultato(db, monkeypatch):
    monkeypatch.delenv("STUDIO_DIRETTI", raising=False)
    auto(db)
    out = C.chiedi(db, U1, "apri lo stock", crea=niente_ai)
    assert out["schermo"] == {"tab": "stock"} and out["risposta"] and not out["azione"]
    out = C.chiedi(db, U1, "cerca la BMW nello stock", crea=niente_ai)
    assert out["schermo"] == {"tab": "stock", "cerca": "BMW"} and "BMW Serie 1" in out["risposta"]
    out = C.chiedi(db, U1, "cerca nello stock la Panda", crea=niente_ai)
    assert "non ho niente" in out["risposta"]
    monkeypatch.setenv("STUDIO_DIRETTI", "off")
    assert C.comando_diretto(db, 1, "apri lo stock") is None


def test_aprire_una_sezione_non_tocca_il_si_in_attesa(db, monkeypatch):
    monkeypatch.delenv("STUDIO_DIRETTI", raising=False)
    g = auto(db)
    C.chiedi(db, U1, "vendi la BMW a 12.500", crea=Modello([("vendi_auto", dict(id=g, prezzo_vendita=12500))], "Confermi?"))
    C.chiedi(db, U1, "apri lo stock", crea=niente_ai)
    assert azioni(db)[0]["stato"] == "attesa"


# ------------------------------------------------------------------ Chrome, prima del sì
def test_cosa_manca_a_chrome_prima_del_si(db, monkeypatch):
    from dealfinder.web import estensione_pagina as EPG
    from dealfinder.web import studio_portali as SP
    try:
        db.execute("DELETE FROM gestionale_estensione WHERE dealer_id=1")
        db.execute("DELETE FROM studio_posta_collegamenti WHERE dealer_id=1")
    except Exception:
        pytest.skip("tabelle dei portali non presenti in questo database di prova")
    monkeypatch.setattr(SP._EP(), "ora_ammessa", lambda *a: True)
    monkeypatch.setattr(EPG, "versione", lambda: "1.4.4")
    assert SP.manca_chrome(db, 1, ["sito", "google"]) == []                       # non passano dall'estensione
    assert "manca l'estensione" in SP.manca_chrome(db, 1, ["autoscout24"])[0]
    db.execute("INSERT INTO gestionale_estensione (dealer_id, versione, prezzi_visto_il) VALUES (1, '1.4.3', now() - interval '3 hours')")
    assert "spento da" in SP.manca_chrome(db, 1, ["autoscout24"])[0]
    db.execute("UPDATE gestionale_estensione SET prezzi_visto_il=now() WHERE dealer_id=1")
    SP._metti(db, 1, "estensione", stato="attivo", ultimo_giro=SP._ora_sql())
    SP._metti(db, 1, "autoscout24", stato="attivo", errore="non sei entrato: apri AutoScout24 in Chrome")
    manca = SP.manca_chrome(db, 1, ["autoscout24"])
    assert any("1.4.3" in x and "1.4.4" in x for x in manca) and any("AutoScout24" in x and "entra" in x for x in manca)
    db.execute("UPDATE gestionale_estensione SET versione='1.4.4' WHERE dealer_id=1")
    db.execute("UPDATE studio_posta_collegamenti SET errore=NULL WHERE dealer_id=1")
    assert SP.manca_chrome(db, 1, ["autoscout24"]) == []
    monkeypatch.setattr(SP._EP(), "ora_ammessa", lambda *a: False)
    assert "di notte" in SP.manca_chrome(db, 1, ["autoscout24"])[0]


# ------------------------------------------------------------------ nel browser (PC e telefono)
def test_velocita_nel_browser(tmp_path):
    """Comando diretto -> la sezione si apre e la ricerca dello stock si riempie; lavoro in sottofondo in chat ->
    rotellina, si può scrivere, il risultato arriva da solo."""
    import os
    import shutil
    import subprocess
    node = shutil.which("node")
    sim = os.path.join(os.path.dirname(__file__), "studio_velocita_sim.js")
    env = dict(os.environ)
    if node and not env.get("NODE_PATH"):
        g = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True)
        if g.returncode == 0:
            env["NODE_PATH"] = g.stdout.strip()
    if not node or subprocess.run([node, "-e", "require('playwright')"], capture_output=True, env=env).returncode:
        pytest.skip("node o playwright non disponibili")
    r = subprocess.run([node, sim, str(tmp_path)], capture_output=True, text=True, timeout=300, env=env)
    assert r.returncode == 0 and "NO  " not in r.stdout, r.stdout[-2000:] + r.stderr[-1000:]


# ------------------------------------------------------------------ ricerca sul web: una risposta c'è sempre
def test_ricerca_web_legge_anche_le_risposte_storte():
    from dealfinder.web import studio_ricerca_web as RW
    buono = '{"sintesi": "Due annunci.", "risultati": [{"titolo": "Jaguar F-Pace", "url": "https://x.it/1", "prezzo": 17900}]}'
    assert RW.leggi_risposta(buono)["risultati"][0]["prezzo"] == 17900
    assert RW.leggi_risposta("Ecco cosa ho trovato:\n```json\n" + buono + "\n```")["sintesi"] == "Due annunci."
    a_parole = RW.leggi_risposta("La Jaguar F-Pace 2019 diesel in Lombardia si trova tra 16.500 e 19.000 euro.")
    assert "16.500" in a_parole["sintesi"] and a_parole["risultati"] == []                       # prima: errore
    tagliato = ('{"sintesi": "Prezzo medio 17.800 \\u20ac.", "risultati": [{"titolo": "F-Pace R-Sport", "url": "https://x.it/1", '
                '"prezzo": 17500}, {"titolo": "F-Pace Prestige", "url": "https://x.it/2", "prez')
    d = RW.leggi_risposta(tagliato)
    assert d["sintesi"].startswith("Prezzo medio 17.800") and [r["titolo"] for r in d["risultati"]] == ["F-Pace R-Sport"]
    assert RW.leggi_risposta("")["sintesi"] == "" and RW.leggi_risposta("")["risultati"] == []


def test_ricerca_web_veloce_poi_forte_e_mai_errore_per_il_formato(monkeypatch):
    import types
    from dealfinder.web import studio_ricerca_web as RW
    monkeypatch.setenv("STUDIO_MODEL", "forte-x")
    monkeypatch.setenv("STUDIO_MODEL_VELOCE", "veloce-x")
    monkeypatch.setenv("STUDIO_VELOCE", "sempre")            # 23/12: di serie cerca il forte (test_caccia_web)
    monkeypatch.delenv("STUDIO_RICERCA_MODEL", raising=False)
    monkeypatch.setattr(RW, "CHIEDI", None)
    visti = []

    def risposta(testo):
        return types.SimpleNamespace(content=[types.SimpleNamespace(type="text", text=testo, citations=[
            types.SimpleNamespace(url="https://www.autoscout24.it/a", title="AutoScout24")])],
            usage=types.SimpleNamespace(input_tokens=5, output_tokens=5, server_tool_use=types.SimpleNamespace(web_search_requests=2)))

    def crea(**kw):
        visti.append(kw["model"])
        if kw["model"] == "veloce-x" and len(visti) > 1:
            raise RuntimeError("giù")
        return risposta("Prezzo medio intorno a 17.800 euro per una F-Pace 2019.")
    monkeypatch.setattr(RW, "CREA", crea)
    out = RW.t_cerca_web(None, {"id": 1}, {"cosa": "prezzo medio Jaguar F-Pace 2019 diesel"})
    assert out["ok"] and "17.800" in out["sintesi"] and visti == ["veloce-x"] and out["fonti"][0]["url"].endswith("/a")
    out = RW.t_cerca_web(None, {"id": 1}, {"cosa": "prezzo medio Jaguar F-Pace 2019 diesel"})
    assert out["ok"] and visti == ["veloce-x", "veloce-x", "forte-x"]                           # veloce giù: il forte
    monkeypatch.setenv("STUDIO_RICERCA_MODEL", "solo-x")
    assert RW.modelli_ricerca() == ["solo-x"]
