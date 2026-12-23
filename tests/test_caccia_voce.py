"""Caccia ai difetti della voce (23/12). Il giro vero nella pagina è tests/caccia_voce_sim.js (qui si lancia se c'è il browser)."""
import json
import pathlib
import re
import shutil
import subprocess
from datetime import timedelta

import pytest

from dealfinder.web import studio_dati as D
from dealfinder.web import studio_voce_live as VL

RADICE = pathlib.Path(__file__).resolve().parents[1]


class _Conn:
    def __init__(self, ore):
        self.riga = {"messaggi": json.dumps([{"role": "user", "content": "prepara il messaggio per Marco"}]),
                     "aggiornato": D.ora() - timedelta(hours=ore)}

    def execute(self, *a):
        return self

    def fetchone(self):
        return self.riga

    def rollback(self):
        raise AssertionError("errore nascosto")


def test_il_discorso_di_ieri_non_e_poco_fa():
    """Alla voce arrivavano come «poco fa» anche i discorsi di giorni prima; il cervello li dimentica dopo 8 ore."""
    assert "Marco" in VL.ultimi_discorsi(_Conn(1), 1)
    assert VL.ultimi_discorsi(_Conn(20), 1) == ""


def test_il_suggerimento_della_trascrizione_e_lo_stesso_nella_pagina():
    """La pagina scarta i pezzi del suggerimento ripetuti dalla trascrizione: le due copie devono restare uguali."""
    p = VL.configurazione("X", VL.pulisci({}))["audio"]["input"]["transcription"]["prompt"]
    js = (RADICE / "dealfinder/web/static/scovo/studio_voce_live.js").read_text()
    assert re.search(r'SUGGERITO = "(.+?)"', js).group(1).split() == re.findall(r"[a-z]+", p.lower())


NODE = shutil.which("node")


@pytest.mark.skipif(not NODE or subprocess.run([NODE, "-e", "require('playwright')"], cwd=RADICE, capture_output=True).returncode != 0,
                    reason="node o playwright non disponibili")
def test_conversazioni_a_voce_nella_pagina():
    r = subprocess.run([NODE, "tests/caccia_voce_sim.js"], cwd=RADICE, capture_output=True, text=True, timeout=500)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-1000:]
