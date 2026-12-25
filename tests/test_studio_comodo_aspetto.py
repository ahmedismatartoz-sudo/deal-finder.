"""Skovo Studio, comodità "aspetto" (12/12): leggibilità, stati riconoscibili anche senza colore, feedback immediato,
caricamenti con la sagoma della sezione, avvio più veloce (le chiamate di "Oggi" partono insieme a /info e non si
ripetono), niente riquadro di app.css sulla pagina, contrasto WCAG AA in chiaro e scuro.

La parte nel browser gira tests/test_studio_tutte_le_sezioni.py (dal 25/12) (Chromium via Playwright, API finte con 250 ms di rete): ogni
controllo è un test; senza node o playwright quei test si saltano."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RADICE = Path(__file__).resolve().parent.parent
STATICO = RADICE / "dealfinder" / "web" / "static" / "scovo"
NODE = shutil.which("node")


def _css() -> str:
    return (STATICO / "studio.css").read_text()


def _blocco() -> str:
    css = _css()
    assert "/* comodo-aspetto" in css
    return css[css.index("/* comodo-aspetto"):]


def test_token_di_studio_e_colori_del_marchio_intatti():
    """Il blocco nuovo usa token --st-* (definiti in :root, con il tema scuro) e non ridefinisce i colori del marchio."""
    b = _blocco()
    assert re.search(r":root\{--st-bordo:", b)
    assert 'prefers-color-scheme:dark){:root:not([data-theme="light"]){--st-bordo' in b
    assert ':root[data-theme="dark"]{--st-bordo' in b
    for marchio in ("--bg:", "--card:", "--ink:", "--cta:", "--good:", "--warn:", "--bad:"):
        assert marchio not in b, marchio


def test_pagina_senza_riquadro_di_app_css():
    """app.css ha una classe .st (riquadro di vetro): la pagina di Studio la azzera."""
    assert ".st{" in (STATICO / "app.css").read_text()
    assert re.search(r"\.st-body \.st\{padding:0;border-radius:0;background:none;box-shadow:none", _blocco())


def test_sagoma_nella_pagina_e_niente_carico_nudo():
    html = (STATICO / "studio.html").read_text()
    assert 'class="st-card st-scheletro st-wait"' in html
    assert '<p class="st-wait">Carico…</p>' not in html


def test_stati_con_segno_e_avvisi_ok_errore():
    b = _blocco()
    for stato in ("aperto", "in_lavorazione", "attesa_ricambi", "pronto"):
        assert re.search(r"\.st-tag\.%s::before\{content:" % stato, b), stato
    assert ".st-tag.urg{box-shadow:inset" in b
    assert '.st-toast[data-tipo="errore"]' in b and '.st-toast[data-tipo="ok"]' in b
    assert ".st-toast[hidden]{display:none}" in b                 # display:flex non deve far vedere l'avviso nascosto
    js = (STATICO / "studio.js").read_text()
    assert "function toast(msg, tipo)" in js
    # dopo l'unione con comodo-primo-uso il messaggio passa da umano() (niente testi tecnici): resta il tipo "errore"
    assert 'toast(umano(err), "errore")' in js
    assert 't.setAttribute("aria-busy", "true")' in js


def test_avvio_in_parallelo_e_senza_doppioni():
    js = (STATICO / "studio.js").read_text()
    i_pre, i_info = js.index("S.pre = {r: api(\"/api/studio/riepilogo\")"), js.index('S.info = (await api("/api/studio/info"))')
    assert i_pre < i_info                                         # i dati di Oggi partono prima di aspettare /info
    assert 'S.avvisiPronti = leggiAvvisi("avvio")' in js
    assert 'primo !== "avvio" && S.tab === "oggi"' in js          # la prima resa non si ripete quando arrivano gli avvisi


# ------------------------------------------------------------------ nel browser
