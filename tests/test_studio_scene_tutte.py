"""25/12: ogni scena di Jarvis con dati lunghi, su telefono piccolo e computer (tests/studio_scene_tutte_sim.js), una risposta subito dopo
l'altra. Trovati così: la frase finiva sopra il resto della pagina se la risposta arrivava mentre la scena di prima si chiudeva, e «e altri 8»
finiva sotto la frase."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

RADICE = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")


@pytest.fixture(scope="module")
def scene():
    if not NODE or subprocess.run([NODE, "-e", "require('playwright')"], cwd=RADICE, capture_output=True, timeout=60).returncode:
        pytest.skip("node o playwright non disponibili")
    r = subprocess.run([NODE, str(RADICE / "tests" / "studio_scene_tutte_sim.js")], cwd=RADICE, capture_output=True, text=True, timeout=1800)
    if "Executable doesn't exist" in r.stderr:
        pytest.skip("Chromium per playwright non installato")
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout)


@pytest.mark.parametrize("vp", ["360x740", "1366x800"])
def test_nessuna_scena_copre_o_esce(scene, vp):
    mie = [x for x in scene if x["vp"] == vp]
    assert len(mie) > 150
    assert not {x["scena"]: x["male"] for x in mie if x["male"]}
