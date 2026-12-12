"""Skovo Studio q8: la pagina /studio nel browser (Chromium via Playwright, API finte).

Lo script tests/studio_q8_sim.js fa girare oltre 100 scenari (telefono 390x844 e 360x740, computer 1440x900 e 1024x768,
tema chiaro e scuro): tutte le sezioni, scheda di lavoro, righe, ore, stati, fattura con conferma, accettazione con foto
del libretto, agenda, magazzino e ordini, Germania, assistente con conferme e link WhatsApp, errori del server (400, 401,
403, 429, 500), dati vuoti o null, testi lunghissimi, <script> nei dati, voce senza microfono o senza voce sul server.
Dopo ogni scenario: nessun errore JavaScript, nessuno scorrimento orizzontale, nessun HTML iniettato.
Ogni scenario è un test; senza node o playwright i test si saltano."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

RADICE = Path(__file__).resolve().parent.parent
SIM = RADICE / "tests" / "studio_q8_sim.js"
NODE = shutil.which("node")


def _elenco() -> list[str]:
    if not NODE:
        return []
    try:
        if subprocess.run([NODE, "-e", "require('playwright')"], cwd=RADICE, capture_output=True, timeout=60).returncode:
            return []
        r = subprocess.run([NODE, str(SIM), "--elenco"], cwd=RADICE, capture_output=True, text=True, timeout=60)
        return json.loads(r.stdout) if r.returncode == 0 else []
    except Exception:
        return []


NOMI = _elenco()
salta = pytest.mark.skipif(not NOMI, reason="node o playwright non disponibili")


PARTI = 6


@pytest.fixture(scope="module")
def risultati(tmp_path_factory):
    """La simulazione gira in parti brevi (meno memoria); una parte interrotta si ripete una volta."""
    cartella = tmp_path_factory.mktemp("studio_q8")
    tutti, errori = {}, []
    for k in range(PARTI):
        out = cartella / f"parte{k}.json"
        for _ in range(2):
            r = subprocess.run([NODE, str(SIM), str(out)], cwd=RADICE, capture_output=True, text=True, timeout=900,
                               env={**os.environ, "Q8_PARTE": f"{k}/{PARTI}"})
            if out.exists():
                break
        if not out.exists():
            if "Executable doesn't exist" in r.stderr:
                pytest.skip("Chromium per playwright non installato")
            errori.append(f"parte {k} non finita (codice {r.returncode}): {r.stderr[-1500:]}")
            continue
        tutti.update({x["nome"]: x for x in json.loads(out.read_text())["scenari"]})
    if errori and not tutti:
        pytest.fail("simulazione non partita:\n" + "\n".join(errori))
    return tutti


@salta
def test_almeno_100_scenari():
    assert len(NOMI) >= 100, len(NOMI)
    assert len(set(NOMI)) == len(NOMI), "nomi di scenario doppi"


@salta
@pytest.mark.parametrize("nome", NOMI or ["-"])
def test_scenario(risultati, nome):
    x = risultati.get(nome)
    assert x is not None, f"scenario {nome} non eseguito"
    assert x["ok"], f"{nome}: " + " ; ".join(x["errori"])
