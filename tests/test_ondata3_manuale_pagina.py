"""Skovo Studio, ondata 3 "manuale": la pagina /studio nel browser (Chromium via Playwright, API finte del motore q8).

  * tests/studio_ondata3_manuale_sim.js: barra fissa della scheda di lavoro (Inizia, Pronta, Fattura, Consegna,
    Scarica) con «Altro», mini-modulo dei dati fiscali (solo i campi che mancano, controllo del codice fiscale e della
    partita IVA, la fattura che riparte), fattura veloce dalla lista, date delle permute all'italiana;
  * tests/studio_ondata3_stile_sim.js: con studio_base.css la pagina è IDENTICA a quella con app.css intero (stile
    calcolato di ogni elemento e screenshot, in 42 stati: sezioni, scheda, «Altro», assistente, mini-modulo, telefono e
    PC, chiaro e scuro) e il primo disegno arriva prima con meno byte.
Ogni scenario è un test; senza node o playwright i test si saltano."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

RADICE = Path(__file__).resolve().parent.parent
SIM = RADICE / "tests" / "studio_ondata3_manuale_sim.js"
NODE = shutil.which("node")


def _pw() -> bool:
    if not NODE:
        return False
    try:
        return subprocess.run([NODE, "-e", "require('playwright')"], cwd=RADICE, capture_output=True, timeout=60).returncode == 0
    except Exception:
        return False


def _elenco() -> list[str]:
    if not _pw():
        return []
    r = subprocess.run([NODE, str(SIM), "--elenco"], cwd=RADICE, capture_output=True, text=True, timeout=60)
    return json.loads(r.stdout) if r.returncode == 0 else []


NOMI = _elenco()
salta = pytest.mark.skipif(not NOMI, reason="node o playwright non disponibili")


def _gira(script: Path, out: Path, env: dict | None = None, timeout: int = 1500) -> dict:
    r = None
    for _ in range(2):                                   # una parte caduta per memoria si ripete una volta
        r = subprocess.run([NODE, str(script), str(out)], cwd=RADICE, capture_output=True, text=True, timeout=timeout,
                           env={**os.environ, **(env or {})})
        if out.exists():
            return json.loads(out.read_text())
    if r is not None and "Executable doesn't exist" in r.stderr:
        pytest.skip("Chromium per playwright non installato")
    pytest.fail(f"simulazione {script.name} non finita: {(r.stderr if r else '')[-1500:]}")


@pytest.fixture(scope="module")
def scheda(tmp_path_factory):
    d = _gira(SIM, tmp_path_factory.mktemp("m3") / "scheda.json")
    return {x["nome"]: x for x in d["scenari"]}


@salta
def test_almeno_30_scenari():
    assert len(NOMI) >= 30 and len(set(NOMI)) == len(NOMI)


@salta
@pytest.mark.parametrize("nome", NOMI or ["-"])
def test_scenario(scheda, nome):
    x = scheda.get(nome)
    assert x is not None, f"scenario {nome} non eseguito"
    assert x["ok"], f"{nome}: " + " ; ".join(x["errori"])
