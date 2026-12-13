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


CASI = [("390x844", 3), ("390x844", 5), ("360x740", 3), ("360x740", 5)]


@pytest.mark.parametrize("vp,n", CASI)
def test_riquadro_del_piano_sta_nella_chat(misure, vp, n):
    m = misure[(vp, n)]
    assert not m["errori"] and m["scrollW"] <= 1, m
    assert m["titVisibile"], f"titolo coperto: {m}"
    assert m["siVisibile"] and m["noVisibile"], f"tasti Sì/No non visibili: {m}"
    assert m["az"]["h"] <= m["chat"]["h"], f"riquadro più alto della chat: {m}"
    assert m["az"]["top"] >= m["chat"]["top"] - 1 and m["az"]["bottom"] <= m["chat"]["bottom"] + 1, m
    alto, visto = m["olScroll"]
    assert visto <= 240, m                                   # l'elenco ha un'altezza massima e scorre dentro


def test_con_5_passi_l_elenco_scorre(misure):
    for vp in ("390x844", "360x740"):
        alto, visto = misure[(vp, 5)]["olScroll"]
        assert alto > visto


@pytest.mark.parametrize("vp,n", CASI)
def test_dopo_il_si_le_spunte_animate(misure, vp, n):
    m = misure[(vp, n)]
    assert m["spunte"] == n
    assert m["corso"] and m["corso"]["stato"] == "Fatto tutto" and m["corso"]["statoVisibile"], m
