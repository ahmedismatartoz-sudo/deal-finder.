"""Unione ondata 3, correzione c: sul telefono (390x844 e 360x740) il riquadro "Confermi? Faccio:" di un piano con 3 o 5
passi non è più alto della chat: titolo in vista, elenco dei passi che scorre, tasti Sì/No sempre visibili; dopo il sì
le spunte animate del piano (ondata3-animazioni) arrivano tutte e "Fatto tutto" si vede. Pagina vera di Studio in
Chromium (Playwright) con API finte: tests/studio_ondata3_piano_telefono_sim.js."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

RADICE = Path(__file__).resolve().parent.parent
SIM = RADICE / "tests" / "studio_ondata3_piano_telefono_sim.js"
NODE = shutil.which("node")


@pytest.fixture(scope="module")
def misure():
    if not NODE or subprocess.run([NODE, "-e", "require('playwright')"], cwd=RADICE, capture_output=True, timeout=60).returncode:
        pytest.skip("node o playwright non disponibili")
    r = subprocess.run([NODE, str(SIM)], cwd=RADICE, capture_output=True, text=True, timeout=600)
    if "Executable doesn't exist" in r.stderr:
        pytest.skip("Chromium per playwright non installato")
    assert r.returncode == 0, r.stderr[-1500:]
    return {(x["vp"], x["n"]): x for x in json.loads(r.stdout)}


CASI = [("390x844", 1), ("390x844", 3), ("390x844", 5), ("390x844", 9), ("360x740", 3), ("360x740", 5), ("320x568", 5), ("820x1180", 9), ("1366x800", 9)]


@pytest.mark.parametrize("vp,n", CASI)
def test_piano_da_confermare_tasti_sempre_liberi(misure, vp, n):
    """25/12: con 5 passi sul telefono il foglio copriva «Sì» e «No»: non si poteva confermare."""
    m = misure[(vp, n)]
    assert not m["errori"] and m["scrollW"] <= 1, m
    assert m["siVisibile"] and m["noVisibile"], f"tasti Sì/No coperti o fuori: {m}"
    assert m["titVisibile"] and m["primoInVista"], m
    assert m["passi"] == n and m["ultimoSiLegge"], f"passi che non si leggono: {m}"
    assert m["foglio"]["bottom"] <= m["si"]["top"] + 1, f"foglio sopra i tasti: {m}"


@pytest.mark.parametrize("vp,n", CASI)
def test_un_tocco_un_si(misure, vp, n):
    assert misure[(vp, n)]["confermato"] == 1
