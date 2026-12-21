"""Skovo Studio sul telefono (iPhone 390x844): il giro del titolare, guardato davvero in un browser.

21/12, titolare: «il design è tagliato», «si mette tutto uno sopra l'altro», «si è sfocato tutto da solo», «sono uscito e
rientrato e non va», intestazione su due righe, schede «Fai subito» che non si toccano, la chat che salta alla schermata
iniziale quando si scrive. Lo script tests/studio_telefono_layout_sim.js apre /studio in Chromium a 390x844 (tocco,
API finte di studio_q8_sim.js, tutti i moduli, voce dal vivo con una connessione finta) e fa il giro: Oggi -> domanda a
voce -> risposta -> conferma -> messaggio scritto -> su e giù -> scheda nascosta e di nuovo visibile -> ricarica, con e
senza le schede animate (?jarvis=1). A ogni passo: intestazione su una riga e piena, niente sopra, nessun velo rimasto,
pagina non vuota e non «tagliata», niente scorrimento di lato, «Fai subito» si tocca davvero. Più il computer (1280x800).
Senza node o playwright i test del browser si saltano."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RADICE = Path(__file__).resolve().parent.parent
SIM = RADICE / "tests" / "studio_telefono_layout_sim.js"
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
    out = tmp_path_factory.mktemp("studio_telefono") / "telefono.json"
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


def test_indietro_sta_nella_cella_del_marchio():
    """«Indietro» da solo nella griglia dell'intestazione (3 colonne) mandava il resto su una seconda riga."""
    js = (STATICO / "studio_argento.js").read_text()
    assert 'top.querySelector(".st-brand").prepend(indietro)' in js
    assert "top.prepend(indietro)" not in js


def test_sul_telefono_intestazione_piena_e_finestra_senza_sfocatura():
    css = (STATICO / "studio_argento.css").read_text()
    blocchi = re.findall(r"@media \(hover:none\)\{(.*?)\n\}", css, re.S)
    assert any(".st-top{background:#fff}" in b and "#st-dlg::backdrop{backdrop-filter:none" in b for b in blocchi)


def test_la_scena_sul_telefono_non_lascia_la_pagina_alta_e_vuota():
    """Quello che la scena copre si toglie (display:none): reso solo invisibile lasciava schermate vuote da scorrere
    sotto il cerchio e la barra fissi."""
    css = (STATICO / "studio_scene.css").read_text()
    telefono = [b for b in css.split("@media")[1:] if b.startswith("(max-width:979px)")]
    assert telefono and not any("visibility:hidden" in b for b in telefono)
    assert not re.search(r"#st\[data-scena\][^{]*\.st-orb-wrap\{[^}]*position:fixed", css)
    assert re.search(r"#st\[data-scena\] \.sj-home :is\([^{]*#st-pannello[^{]*\)\{display:none\}", css)


def test_scrivendo_una_scena_aperta_si_chiude():
    js = (STATICO / "studio.js").read_text()
    assert "daVoce ? Jarvis.scena.turno() : (Jarvis.scena.chiudi(), undefined)" in js


def test_il_fondo_sta_sulla_radice_e_il_corpo_e_trasparente():
    """21/12, iPhone: foto delle schede auto ridotte a una striscia in basso. Sopra c'era la tinta piatta del corpo
    (alto uno schermo), sotto il bianco della radice: il fondo pieno del corpo copriva le schede. Ora il colore della
    pagina sta sulla radice e il corpo è trasparente."""
    css = (STATICO / "studio_argento.css").read_text()
    assert "html[data-theme=light]:has(>body.st-body){background:#f6f8fc}" in css
    assert "html:has(>body.st-body) body.st-body{background:transparent}" in css
    assert not re.search(r"html\[data-theme=light\] body\.st-body\{[^}]*background", css)
