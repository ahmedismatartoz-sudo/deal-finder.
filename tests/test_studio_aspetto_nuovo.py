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
    return TestClient(Starlette(routes=[Route("/studio", studio_api.pagina), Route("/studio/pacco.{tipo:str}", studio_api.pacco)]))


def test_di_base_resta_quello_di_prima():
    h = _client().get("/studio").text
    assert "studio_argento.css" in h and "studio_argento.js" in h and "studio_nuovo" not in h


def test_nuovo_si_accende_resta_e_si_spegne():
    c = _client()
    r = c.get("/studio?aspetto=nuovo")
    assert "/studio/pacco.css" in r.text and "/studio/pacco.js" in r.text and "studio_argento" not in r.text and 'class="nx"' in r.text
    assert "/studio/pacco.js" in c.get("/studio").text                       # ricordato su questo dispositivo
    assert "studio_argento.js" in c.get("/studio?aspetto=classico").text
    assert "/studio/pacco" not in c.get("/studio").text


def test_stessi_moduli_nelle_due_versioni():
    """I due file unici contengono, nello stesso ordine, tutti i file della pagina classica (tolto l'aspetto vecchio)."""
    c = _client()
    import re
    classica, nuova = c.get("/studio?aspetto=classico").text, c.get("/studio?aspetto=nuovo").text
    js = [x for x in re.findall(r"/static/scovo/([\w.]+\.js)\?", classica) if "argento" not in x]
    r = c.get(re.search(r'/studio/pacco\.js\?v=\w+', nuova).group(0))
    assert r.status_code == 200 and "immutable" in r.headers["cache-control"] and r.headers["content-encoding"] == "gzip"
    dentro = [x for x in re.findall(r"^/\* (studio[\w]*\.js) \*/$", r.text, flags=re.M) if not x.startswith(("studio_nuovo", "studio_scene_"))]
    assert dentro == js and len(js) > 20
    assert "/static/scovo/studio.js" not in nuova and nuova.count("<script src=") == 2
    css = c.get(re.search(r'/studio/pacco\.css\?v=\w+', nuova).group(0))
    assert css.status_code == 200 and ".nxg" in css.text and "immutable" not in c.get("/studio/pacco.css?v=vecchia").headers["cache-control"]
    assert "studio_scene_auto.js" in c.get("/studio/pacco.scene").text and "studio_scene_auto.js" not in r.text
    assert c.get("/studio/pacco.exe").status_code == 404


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
