"""Studio col pollice (comodo-telefono): barra delle sezioni in basso, tasti da 44 px, campi a 16 px (niente zoom di iOS),
tastiera giusta per telefono/km/anno/targa, finestre appoggiate in basso che si chiudono anche trascinando giù.

Il controllo nel browser è tests/studio_comodo_telefono.js (Chromium via Playwright, API finte); senza node o
playwright quel test si salta. I controlli sul testo dei file girano sempre."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RADICE = Path(__file__).resolve().parent.parent
STATICO = RADICE / "dealfinder/web/static/scovo"
NODE = shutil.which("node")


def _blocco() -> str:
    css = (STATICO / "studio.css").read_text()
    i = css.find("/* comodo-telefono")
    assert i >= 0, "manca il blocco comodo-telefono in studio.css"
    return css[i:]


def test_css_telefono():
    b = _blocco()
    assert re.search(r"\.st-tabs\{position:fixed;[^}]*bottom:0", b), "la barra delle sezioni deve stare in basso sul telefono"
    assert "font-size:16px" in b                                   # iOS non ingrandisce i campi
    assert "min-height:44px" in b
    assert "env(safe-area-inset-bottom)" in b and "env(safe-area-inset-left)" in b
    assert "var(--st-kb)" in b                                     # finestre sopra la tastiera
    assert "max-height:500px" in b                                 # telefono in orizzontale
    assert "body.st-body > .st{" in b                              # la classe .st di app.css non fa più da cornice


def test_viewport_e_tastiera():
    html = (STATICO / "studio.html").read_text()
    assert "viewport-fit=cover" in html and "interactive-widget=resizes-content" in html
    js = (STATICO / "studio.js").read_text()
    i = js.find("/* comodo-telefono")
    assert i >= 0
    t = js[i:]
    for s in ('"inputmode"', "visualViewport", "touchstart", "autocapitalize", "MutationObserver"):
        assert s in t, s


def test_js_sintassi():
    if not NODE:
        pytest.skip("node non disponibile")
    r = subprocess.run([NODE, "--check", str(STATICO / "studio.js")], capture_output=True)
    assert r.returncode == 0, r.stderr


def test_nel_browser():
    if not NODE or subprocess.run([NODE, "-e", "require('playwright')"], cwd=RADICE, capture_output=True, timeout=60).returncode:
        pytest.skip("node o playwright non disponibili")
    r = subprocess.run([NODE, str(RADICE / "tests/studio_comodo_telefono.js")], cwd=RADICE, capture_output=True, text=True, timeout=600)
    if "Executable doesn't exist" in r.stdout + r.stderr:
        pytest.skip("Chromium per playwright non installato")
    out = json.loads(r.stdout or '{"ok": false, "errori": ["nessuna uscita"]}')
    assert out["ok"], "\n".join(out["errori"])
