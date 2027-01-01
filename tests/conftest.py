"""Impostazioni comuni delle prove.

15/12: in produzione le foto con l'AI sono spente (FOTO_AI=off, scelta del titolare). Le prove continuano a coprire quel
codice (resta nel programma, dietro l'interruttore): qui lo si accende, e tests/test_studio_velocita.py prova che spento
non compare da nessuna parte."""
import os

os.environ.setdefault("FOTO_AI", "on")

# 15/12 velocità: in produzione le frasi semplici vanno a un modello veloce (e i giri possono ripetersi col forte). Le
# prove di prima recitano il modello a copione, una risposta per chiamata: lì resta spento; test_studio_velocita lo accende.
os.environ.setdefault("STUDIO_VELOCE", "off")
os.environ.setdefault("PORTALI_ORARIO", "giorno")      # i test del vecchio blocco 8-22; in produzione non c'è più
os.environ.setdefault("STUDIO_SI_DOPO_FUORI", "1")
os.environ.setdefault("STUDIO_BOT_VECCHIO", "1")
os.environ.setdefault("STUDIO_BOT_PROVA", "")         # 17/12: niente prova del bot nei test       # 17/12: i test vecchi del bot (presentazione in apertura, frase della notte)
os.environ.setdefault("STUDIO_CONFERME", "tutte")     # 15/12: i test vecchi provano il sì su tutte le azioni   # i test della vecchia regola (sì dopo testi di fuori); in produzione è tolta dal 15/12


import sys  # noqa: E402

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _salone_sempre_aperto(request, monkeypatch):
    """01/01: fissare con il salone chiuso chiede un sì. Le prove di prima dicono «domani alle 10» e cadrebbero di sabato e nelle
    feste: lì il salone è sempre aperto (gli orari veri li prova test_difetti_jarvis_0101)."""
    D = sys.modules.get("dealfinder.web.studio_dati")
    if D is not None and not request.node.name.startswith("test_salone_chiuso"):
        monkeypatch.setattr(D, "salone_chiuso", lambda *a, **k: None)
