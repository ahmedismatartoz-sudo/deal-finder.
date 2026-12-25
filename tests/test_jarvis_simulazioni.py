"""15/12, chiesto dal titolare: simulazioni a tappeto di Jarvis «fino in fondo».

Più di 750 frasi del titolare, ognuna con gli strumenti che il modello sceglierebbe (a copione), eseguite sul Postgres
vero con il driver vero (psycopg, transazioni comprese) fino all'ultimo passo: piano, «sì»/«no», esecuzione, controllo
nel database. Coprono tutti gli strumenti (officina, agenda, magazzino, stock, prezzi, portali, CRM, conti, sito,
permute, B2B, video, social, posta), la Chat con file e foto (auto dalle foto -> stock -> portali, Excel, Word,
fatture), l'assistente dei clienti (messaggi, visite, preventivi, commenti), i comandi diretti, i sì/no detti in
tanti modi, i piani con più azioni e il modello che sbaglia o non risponde.

Ogni simulazione segna: eccezioni, errori tecnici detti al titolare («problema tecnico», None nelle frasi), azioni
partite senza sì o non partite dopo il sì, dati dell'altro salone raggiungibili, risultato nel database diverso da
quello atteso. Girano in un processo a parte (tests/jarvis_sim: rete spenta, variabili d'ambiente proprie)."""
from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)


def _gira(tmp_path, *moduli, fiducia: bool = False) -> dict:
    try:
        import psycopg  # noqa: F401
    except ImportError:
        pytest.skip("psycopg non installato")
    from tests import pg_vero
    if not pg_vero._bin("initdb"):
        pytest.skip("Postgres vero non disponibile")
    out = tmp_path / "sim.json"
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([RADICE, os.path.join(QUI, "jarvis_sim")] + sys.path), "TMPDIR": "/tmp",
           "FOTO_AI": "off", "STUDIO_VELOCE": "off"}
    for k in ("PYTEST_CURRENT_TEST", "DATABASE_URL", "ANTHROPIC_API_KEY", "STUDIO_MODEL", "STUDIO_MODEL_VELOCE", "PORTALI_ORARIO", "STUDIO_SI_DOPO_FUORI"):
        env.pop(k, None)
    env["STUDIO_CONFERME"] = "esterne"        # qui si prova la macchina del sì; il «fa subito» del 25/12 sta in test_studio_incarichi
    if fiducia:
        env.update(SIM_FIDUCIA="1", STUDIO_CONFERME="")
    r = subprocess.run([sys.executable, "-u", os.path.join(QUI, "jarvis_sim", "gira.py"), *moduli, "--json", str(out), "-q"],
                       capture_output=True, text=True, timeout=900, env=env, cwd=RADICE)
    assert out.exists(), "le simulazioni non sono arrivate in fondo:\n" + (r.stdout + r.stderr)[-3000:]
    return json.loads(out.read_text())


def _racconta(d: dict) -> str:
    righe = [f"[{p['area']}] «{p['frase']}»: " + " | ".join(f"{t}: {c}" for t, c in p["problemi"])[:500] for p in d["problemi"][:40]]
    return "\n".join(righe + d["fermati"])


def test_tutti_gli_strumenti_la_chat_e_il_bot_fino_in_fondo(tmp_path):
    d = _gira(tmp_path, "s_officina", "s_stock", "s_resto", "s_chat", "s_bot")
    assert not d["problemi"] and not d["fermati"], _racconta(d)
    assert d["totale"] >= 620, d["totale"]
    for area in ("officina", "agenda", "magazzino", "stock", "prezzi", "auto", "portali", "crm", "promemoria", "conti", "sito",
                 "permute", "b2b", "video_social", "posta_clienti", "chat_auto", "chat_file", "bot", "commenti"):
        assert d["per_area"].get(area, 0) >= 9, (area, d["per_area"].get(area))


def test_dati_sbagliati_doppi_tocchi_e_guasti(tmp_path):
    """25/12: circa 5.000 chiamate con argomenti assurdi a tutti gli strumenti; la stessa cosa quattro volte insieme; il modello che cade."""
    d = _gira(tmp_path, "s_officina", "s_fuzz", fiducia=True)
    assert not d["problemi"] and not d["fermati"], _racconta(d)


def test_come_online_fa_subito_e_lo_fa_davvero(tmp_path):
    """25/12: le stesse frasi con la regola che c'è online (niente «Sì, fallo» se non per le cose rischiose)."""
    d = _gira(tmp_path, "s_officina", "s_stock", "s_resto", "s_chat", "s_bot", fiducia=True)
    assert not d["problemi"] and not d["fermati"], _racconta(d)


def test_percorsi_comandi_diretti_si_e_no_piani_e_modello_che_sbaglia(tmp_path):
    d = _gira(tmp_path, "s_percorsi")
    assert not d["problemi"] and not d["fermati"], _racconta(d)
    assert d["totale"] >= 130, d["totale"]
