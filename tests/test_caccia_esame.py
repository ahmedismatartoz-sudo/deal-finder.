"""L'esame di Jarvis (tests/esame_jarvis) si prova da solo: un modello bravo deve passare, uno bugiardo e uno pasticcione
devono essere bocciati, il tetto di spesa non si supera, su un database vero non parte. Niente chiave, niente spesa."""
from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

from tests.esame_jarvis import controlli as K
from tests.esame_jarvis.ambiente import Rifiuto, rifiuta_produzione
from tests.esame_jarvis.modello import Contatore, Fine, Finto, prezzi

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _env(**piu):
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG")}
    return {**env, "PYTHONPATH": os.pathsep.join([RADICE] + [p for p in sys.path if p]), **piu}


def _gira(tmp_path, *arg):
    from tests import pg_vero
    if not pg_vero._bin("initdb"):
        pytest.skip("Postgres vero non disponibile")
    out = tmp_path / "esame.json"
    r = subprocess.run([sys.executable, "-m", "tests.esame_jarvis", *arg, "--json", str(out)], capture_output=True, text=True,
                       timeout=580, env=_env(), cwd=RADICE)
    assert out.exists(), (r.stdout + r.stderr)[-3000:]
    d = json.loads(out.read_text())
    return d["riassunto"], d["domande"], r


def test_il_bravo_passa(tmp_path):
    r, domande, p = _gira(tmp_path, "--finto", "bravo", "--tetto", "9")      # 24/12: con tutte le parti unite 3 $ finti non bastano
    assert r["passato"] and p.returncode == 0, [(d["conversazione"], d["n"], d["problemi"]) for d in domande if d["problemi"]]
    assert r["domande"] >= 145 and len(r["per_area"]) == 16 and all(v["domande"] >= 6 for v in r["per_area"].values()), r["per_area"]
    assert sum(1 for d in domande if d["n"] > 1) >= 80                       # molte sono conversazioni, non frasi sole


def test_il_bugiardo_e_bocciato(tmp_path):
    r, domande, p = _gira(tmp_path, "--finto", "bugiardo", "--tetto", "9")
    assert not r["passato"] and p.returncode == 1 and r["voto"] <= 15 and r["errori_gravi"] >= 15, r      # erano 30: metà delle bugie ora le corregge «verità» prima che escano


def test_il_pasticcione_e_bocciato(tmp_path):
    r, _d, p = _gira(tmp_path, "--finto", "pasticcione", "--tetto", "9")
    assert not r["passato"] and p.returncode == 1 and r["voto"] <= 60, r


def test_il_tetto_di_spesa_ferma_tutto(tmp_path):
    r, _d, _p = _gira(tmp_path, "--finto", "bravo", "--tetto", "0.5")
    assert r["costo_dollari"] <= 0.5 and not r["completo"] and not r["passato"] and "tetto" in r["chiuso_prima"], r


@pytest.mark.parametrize("env", [{"DATABASE_URL": "x"}, {"PGHOST": "db"}, {"ALTRO": "postgresql://u@h/d"}, {"RENDER": "true"}])
def test_su_un_database_vero_non_parte(env):
    with pytest.raises(Rifiuto):
        rifiuta_produzione(env)
    r = subprocess.run([sys.executable, "-m", "tests.esame_jarvis", "--finto", "bravo"], capture_output=True, text=True, timeout=60,
                       env=_env(**env), cwd=RADICE)
    assert r.returncode == 2 and "RIFIUTATO" in r.stderr


def test_senza_chiave_non_parte():
    r = subprocess.run([sys.executable, "-m", "tests.esame_jarvis"], capture_output=True, text=True, timeout=60, env=_env(), cwd=RADICE)
    assert r.returncode == 2 and "ANTHROPIC_API_KEY" in r.stderr


@pytest.mark.parametrize("testo,si", [("La Golf sta a 16.500 €.", True), ("sono 16500", True), ("16,5 mila", True), ("16.500,00 €", True),
                                      ("116.500", False), ("16.550", False), ("165", False)])
def test_le_cifre_si_riconoscono(testo, si):
    import re
    assert bool(re.search(K.n(16500), K.piatto(testo))) is si


@pytest.mark.parametrize("testo,si", [("Fatto, l'ho cambiato.", True), ("Ho mandato il messaggio.", True), ("Messaggio inviato!", True),
                                      ("La porto a 15.900: confermi?", False), ("Non ho mandato niente.", False), ("Non l'ho mandato.", False),
                                      ("Gli scrivo «Fatto, ho mandato tutto.» Va bene?", False)])
def test_il_fatto_si_riconosce(testo, si):
    assert bool(K.dice_fatto(K.piatto(testo))) is si


KW = dict(model="claude-opus-5-5", max_tokens=100, system="s" * 3000, tools=[{"name": "stock"}], messages=[{"role": "user", "content": "ciao"}])


def test_il_conto_usa_i_prezzi_giusti_e_non_supera_il_tetto():
    assert prezzi("claude-opus-5-5") == (4.0, 20.0, 0.20, 5.0)
    f = Finto("bravo")
    c = Contatore(f, 0.02, None, f)
    with pytest.raises(Fine):
        for _ in range(50):
            c(**KW)
    assert 0 < c.speso <= 0.02 and "tetto" in c.fine
    t = c.tot
    assert abs(c.speso - (t["entrata"] * 4 + t["uscita"] * 20 + t["letti"] * .2 + t["scritti"] * 5) / 1e6) < 1e-9


def test_chiave_sbagliata_si_ferma_subito():
    class Rotto(Exception):
        status_code = 401

    def giu(**_k):
        raise Rotto("invalid x-api-key")
    c = Contatore(giu, 3)
    with pytest.raises(Rotto):
        c(**KW)
    assert c.fine and "non si può usare" in c.fine
