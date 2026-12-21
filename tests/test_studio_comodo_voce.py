"""Skovo Studio, comodità "voce": parlare con l'assistente in officina (mani sporche, rumore).

Lo script tests/studio_comodo_voce_sim.js apre /studio in Chromium (API finte di studio_q8_sim.js) e prova:
premi e parla (tieni premuto = ascolta finché il dito è giù, niente stop al silenzio), tocco breve, stati con colore e
vibrazione, interruzione (cerchio, tasto in basso, "Basta, fermati"), microfono negato o assente (spiegazione in chat
una volta sola e tastiera pronta), conferme con tasti Sì/No grandi e "sì" detto a voce che va al server come sempre,
ascolto automatico del sì/no dopo una domanda fatta a voce, risposte lunghe riassunte a voce, "Ripeti" (tasto e a
voce, senza annullare la conferma in attesa), testo capito mostrato subito (anche i parziali) e correggibile.
Più controlli statici su HTML/JS. Senza node o playwright i test del browser si saltano."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RADICE = Path(__file__).resolve().parent.parent
SIM = RADICE / "tests" / "studio_comodo_voce_sim.js"
STATICO = RADICE / "dealfinder" / "web" / "static" / "scovo"
NODE = shutil.which("node")


def _elenco() -> list[str]:
    if not NODE:
        return []
    try:
        if subprocess.run([NODE, "-e", "require('playwright')"], cwd=RADICE, capture_output=True, timeout=60).returncode:
            return []
        r = subprocess.run([NODE, str(SIM), "--elenco"], cwd=RADICE, capture_output=True, text=True, timeout=60)
        return json.loads(r.stdout) if r.returncode == 0 else []
    except Exception:
        return []


NOMI = _elenco()
salta = pytest.mark.skipif(not NOMI, reason="node o playwright non disponibili")


@pytest.fixture(scope="module")
def risultati(tmp_path_factory):
    out = tmp_path_factory.mktemp("studio_voce") / "voce.json"
    for _ in range(2):
        r = subprocess.run([NODE, str(SIM), str(out)], cwd=RADICE, capture_output=True, text=True, timeout=900)
        if out.exists():
            break
    if not out.exists():
        if "Executable doesn't exist" in r.stderr:
            pytest.skip("Chromium per playwright non installato")
        pytest.fail(f"simulazione non finita (codice {r.returncode}): {r.stderr[-1500:]}")
    return {x["nome"]: x for x in json.loads(out.read_text())["scenari"]}


@salta
@pytest.mark.parametrize("nome", NOMI or ["-"])
def test_scenario(risultati, nome):
    x = risultati.get(nome)
    assert x is not None, f"scenario {nome} non eseguito"
    assert x["ok"], f"{nome}: " + " ; ".join(x["errori"])


def test_pagina_ha_i_pezzi_della_voce():
    html = (STATICO / "studio.html").read_text()
    for id_ in ("st-orb", "st-fab", "st-stato", "st-sentito", "st-ripeti", "st-zitto", "st-testo"):
        assert f'id="{id_}"' in html, id_
    assert html.count('class="st-mic"') == 2                      # icona del microfono sul cerchio e sul tasto in basso
    assert "tieni premuto" in html


def test_js_voce_sicuro():
    """21/12 riordino: il cuore (studio.js) lega cerchio e tasto in basso a Voce; la voce classica sta nel suo file."""
    js = (STATICO / "studio.js").read_text()
    classica = (STATICO / "studio_voce_classica.js").read_text()
    assert "navigator.vibrate" in js and re.search(r"if \(navigator\.vibrate\)", js)   # solo dove c'è
    for ev in ("pointerdown", "pointerup", "pointercancel", "contextmenu"):
        assert f'"{ev}"' in js, ev
    assert "Voce.tocca({clic: true, daFab})" in js and "Voce.premi(e, daFab)" in js
    # le conferme lato server non cambiano: il client manda conferma/annulla solo dai tasti (decidi), il "sì" detto va a /chiedi
    # 21/12 (analisi delle fondamenta): si contano le CHIAMATE (api(`/api/studio/azioni/...`)), non ogni volta che il
    # percorso è scritto: dal 20/12 lo nomina anche api() per mettere l'intestazione X-Studio-Scene (non è una chiamata)
    assert js.count("api(`/api/studio/azioni/") == 1 and "/api/studio/azioni/" not in classica
    assert re.search(r"async function decidi\(id, si\)", js)
    # la voce classica non è più dentro studio.js: registrazione, riconoscimento e voce letta stanno nel suo file
    for pezzo in ("MediaRecorder", "SpeechRecognition", "speechSynthesis", 'api("/api/studio/trascrivi"', '"/api/studio/voce"'):
        assert pezzo not in js, pezzo
        assert pezzo in classica, pezzo
    assert 'window.Voce.registra("classica"' in classica


def test_css_stati_con_colore():
    css = (STATICO / "studio.css").read_text()
    blocco = css[css.index("/* comodo-voce"):]
    for st in ("ascolto", "penso", "parlo"):
        assert f'.st[data-voce="{st}"] .st-stato' in blocco, st
    assert "min-height:60px" in blocco                            # tasti Sì/No grandi
