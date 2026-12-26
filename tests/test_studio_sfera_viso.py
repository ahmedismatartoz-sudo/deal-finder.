"""Il viso della sfera di Jarvis: la bocca segue la voce, gli occhi non spariscono (tests/studio_sfera_viso_sim.js)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

SIM = Path(__file__).with_name("studio_sfera_viso_sim.js")
NODE = shutil.which("node")


def _elenco():
    try:
        if not NODE or subprocess.run([NODE, "-e", "require('playwright')"], cwd=SIM.parent.parent, capture_output=True, timeout=60).returncode:
            return []
        return json.loads(subprocess.run([NODE, str(SIM), "--elenco"], capture_output=True, text=True, timeout=60).stdout)
    except Exception:
        return []


NOMI = _elenco()


@pytest.fixture(scope="module")
def giro(tmp_path_factory):
    out = tmp_path_factory.mktemp("viso") / "ris.json"
    r = subprocess.run([NODE, str(SIM), str(out)], capture_output=True, text=True, timeout=300)
    if not out.exists():
        if "Executable doesn't exist" in r.stderr + r.stdout:
            pytest.skip("Chromium per playwright non installato")
        pytest.fail(r.stderr[-1500:])
    return {x["nome"]: x for x in json.loads(out.read_text())["scenari"]}


@pytest.mark.skipif(not NOMI, reason="node o playwright non disponibili")
@pytest.mark.parametrize("nome", NOMI)
def test_viso_nel_browser(giro, nome):
    assert giro[nome]["ok"], giro[nome]["errore"]
