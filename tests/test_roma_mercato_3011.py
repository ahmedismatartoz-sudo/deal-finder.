"""30/11 sera: mercato di Roma (concessionari letti come confronti, ripiego su Milano)."""
import os
import subprocess
import sys

from dealfinder.pipeline import lettura_completa as LC


def test_url_concessionari():
    assert "custtype=P" in LC.as_url("00191", "100", 1000, 2000, 1)
    u = LC.as_url("00191", "100", 1000, 2000, 1, custtype="D")
    assert "custtype=D" in u and "custtype=P" not in u and "zip=00191" in u


def test_catena_roma_con_ripiego_milano():
    codice = ("from dealfinder.pricing import valore_base as V;"
              "assert V.catena_zone('RM') == ['roma', 'milano'], V.catena_zone('RM');"
              "assert V.catena_zone('TR') == ['roma', 'milano'];"
              "assert V.catena_zone('MI') == ['milano'];"
              "assert V.catena_zone('VR')[-1] == 'milano'")
    env = dict(os.environ, SITO_ROMA="1")
    r = subprocess.run([sys.executable, "-c", codice], env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_senza_roma_nessun_cambio():
    env = dict(os.environ, SITO_ROMA="0")
    r = subprocess.run([sys.executable, "-c", "from dealfinder.pricing import valore_base as V;"
                        "assert V.catena_zone('RM') == ['milano'], V.catena_zone('RM')"],
                       env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_codici_lazio_noti():
    from dealfinder.collectors.subito import PROVINCE_KEYS_NOTE, REGION_CODES
    assert PROVINCE_KEYS_NOTE[REGION_CODES["lazio"]]["RM"] == "4"
    assert REGION_CODES["lazio"] == 11 and set(PROVINCE_KEYS_NOTE[11]) == {"RM", "LT", "FR", "VT", "RI"}


def test_lettura_zona_solo_subito(monkeypatch):
    from dealfinder.pipeline import lettura_completa as LC, tempo_reale as tr
    chiamate = []
    monkeypatch.setattr(LC, "leggi_autoscout", lambda *a, **k: chiamate.append(k))
    monkeypatch.setattr(tr, "con_lucchetto", lambda nome, fn, *a: fn(None))

    class Col:
        def __init__(self, proxy=None):
            pass

        def _province_keys(self, reg, wanted, lim):
            return {}
    monkeypatch.setattr("dealfinder.collectors.subito.SubitoCollector", Col)
    es = LC.lavoro_zona("lettura_zona:prova:RM:subito", dormi=lambda s: None)
    assert es.get("solo_subito") and chiamate == [] and es["chiavi_mancanti"] == ["RM"]
