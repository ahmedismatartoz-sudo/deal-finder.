"""Aspetto nuovo di Studio (21/12): si accende con ?aspetto=nuovo, resta sul dispositivo, e non cambia nulla a chi non lo chiede."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from starlette.applications import Starlette
from starlette.routing import Route
from starlette.testclient import TestClient

from dealfinder.web import studio_api

SITE = Path(studio_api.__file__).parent / "static" / "scovo"


def _client():
    return TestClient(Starlette(routes=[Route("/studio", studio_api.pagina)]))


def test_di_base_resta_quello_di_prima():
    h = _client().get("/studio").text
    assert "studio_argento.css" in h and "studio_argento.js" in h and "studio_nuovo" not in h


def test_nuovo_si_accende_resta_e_si_spegne():
    c = _client()
    r = c.get("/studio?aspetto=nuovo")
    assert "studio_nuovo.css" in r.text and "studio_nuovo.js" in r.text and "studio_argento" not in r.text and 'class="nx"' in r.text
    assert "studio_nuovo.js" in c.get("/studio").text                       # ricordato su questo dispositivo
    assert "studio_argento.js" in c.get("/studio?aspetto=classico").text
    assert "studio_nuovo" not in c.get("/studio").text


def test_stessi_moduli_nelle_due_versioni():
    c = _client()
    import re
    f = lambda q: {x for x in re.findall(r"/static/scovo/([\w.]+)\?", c.get("/studio?aspetto=" + q).text) if "argento" not in x and "nuovo" not in x}
    assert f("nuovo") == f("classico") and len(f("nuovo")) > 20


def test_pagina_senza_richiesta_resta_classica():
    assert b"studio_argento.js" in studio_api.pagina(None).body


# ---------------------------------------------------------------- giro nel browser (tests/studio_nuovo_sim.js)
SIM = Path(__file__).with_name("studio_nuovo_sim.js")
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
    out = tmp_path_factory.mktemp("nuovo") / "ris.json"
    r = subprocess.run([NODE, str(SIM), str(out)], capture_output=True, text=True, timeout=1500)
    if not out.exists():
        if "Executable doesn't exist" in r.stderr + r.stdout:
            pytest.skip("Chromium per playwright non installato")
        pytest.fail(r.stderr[-1500:])
    return {x["nome"]: x for x in json.loads(out.read_text())["scenari"]}


@pytest.mark.skipif(not NOMI, reason="node o playwright non disponibili")
@pytest.mark.parametrize("nome", NOMI)
def test_nel_browser(giro, nome):
    assert giro[nome]["ok"], giro[nome]["errore"]
