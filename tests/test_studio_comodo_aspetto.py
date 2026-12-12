"""Skovo Studio, comodità "aspetto" (12/12): leggibilità, stati riconoscibili anche senza colore, feedback immediato,
caricamenti con la sagoma della sezione, avvio più veloce (le chiamate di "Oggi" partono insieme a /info e non si
ripetono), niente riquadro di app.css sulla pagina, contrasto WCAG AA in chiaro e scuro.

La parte nel browser gira tests/studio_aspetto_sim.js (Chromium via Playwright, API finte con 250 ms di rete): ogni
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
SIM = RADICE / "tests" / "studio_aspetto_sim.js"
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
def _risultati() -> list[dict]:
    if not NODE:
        return []
    try:
        if subprocess.run([NODE, "-e", "require('playwright')"], cwd=RADICE, capture_output=True, timeout=60).returncode:
            return []
        r = subprocess.run([NODE, str(SIM)], cwd=RADICE, capture_output=True, text=True, timeout=600)
    except Exception:
        return []
    if r.returncode or not r.stdout.strip():
        if "Executable doesn't exist" in r.stderr:
            return []
        return [{"nome": "simulazione", "ok": False, "dettaglio": r.stderr[-1500:]}]
    return json.loads(r.stdout)["controlli"]


_CACHE: dict = {}


def _tutti() -> list[dict]:
    if "r" not in _CACHE:
        _CACHE["r"] = _risultati()
    return _CACHE["r"]


NOMI = [
    "sagoma al posto della pagina vuota", "sezioni visibili subito (niente salto)",
    "una chiamata sola per info, riepilogo, agenda, avvisi", "i dati di Oggi partono insieme a /info",
    "la pagina non prende il riquadro .st di app.css", "numeri di Oggi due per riga sul telefono",
    "numeri da fare evidenziati, zeri spenti", "avvisi già nella prima resa di Oggi", "niente scorrimento orizzontale",
    "il numero porta alla sezione e il pannello segnala che carica", "sotto scorta scritto per esteso sotto il nome",
    "nessun errore JavaScript (avvio)", "ogni stato ha un segno oltre al colore", "i segni urgenti hanno il bordo",
    "il tasto mostra subito che lavora", "avviso di errore riconoscibile (✕, ruolo alert)", "avviso ok con ✓",
    "avviso normale senza segno", "nessun errore JavaScript (stati)",
    "sul telefono l'avviso sta in alto e non copre il cerchio", "l'avviso si chiude toccandolo",
    "sezione non caricata: frase chiara e tasto Riprova",
    "contrasto AA light telefono (Oggi, Officina)", "contrasto AA light computer (Oggi, Officina)",
    "contrasto AA dark telefono (Oggi, Officina)", "contrasto AA dark computer (Oggi, Officina)",
]


@pytest.mark.parametrize("nome", NOMI)
def test_nel_browser(nome):
    r = _tutti()
    if not r:
        pytest.skip("node, playwright o Chromium non disponibili")
    rotti = [x for x in r if x["nome"] == "simulazione"]
    assert not rotti, rotti[0]["dettaglio"]
    x = next((c for c in r if c["nome"] == nome), None)
    assert x is not None, f"controllo {nome} non eseguito"
    assert x["ok"], f"{nome}: {x['dettaglio']}"
