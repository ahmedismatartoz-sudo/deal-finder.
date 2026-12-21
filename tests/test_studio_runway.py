"""21/12: ponte verso Runway (studio_runway.py): spento senza gettone, 401 col gettone sbagliato, solo percorsi
dell'elenco, scarica solo file del compito, la chiave di Runway non esce mai."""
import os
from unittest import mock

from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder.web import studio_runway as RW


def _client():
    return TestClient(Starlette(routes=RW.ROTTE))


class _R:
    def __init__(self, code, dati=None, content=b"", tipo="application/json"):
        self.status_code, self._d, self.content, self.text = code, dati, content, str(dati)
        self.headers = {"content-type": tipo}

    def json(self):
        return self._d


def test_impronta_senza_variabile():
    import hashlib
    with mock.patch.dict(os.environ, {"RUNWAYML_API_SECRET": "rk"}), mock.patch.object(RW, "IMPRONTA", hashlib.sha256(b"abc").hexdigest()), \
            mock.patch.object(RW, "_http", lambda *a, **k: _R(200, {"id": "x"})):
        os.environ.pop("SKOVO_MEDIA_TOKEN", None)
        c = _client()
        assert c.get("/api/studio/runway/compito/abcdef12", headers={"X-Skovo-Media": "abd"}).status_code == 401
        assert c.get("/api/studio/runway/compito/abcdef12").status_code == 401
        assert c.get("/api/studio/runway/compito/abcdef12", headers={"X-Skovo-Media": "abc"}).status_code == 200


def test_spento_senza_chiave_runway():
    with mock.patch.dict(os.environ, {"SKOVO_MEDIA_TOKEN": "x", "RUNWAYML_API_SECRET": ""}):
        r = _client().post("/api/studio/runway/genera", json={"percorso": "text_to_speech", "corpo": {}})
    assert r.status_code == 404


def test_gettone_sbagliato_401():
    with mock.patch.dict(os.environ, {"SKOVO_MEDIA_TOKEN": "giusto", "RUNWAYML_API_SECRET": "rk"}):
        c = _client()
        assert c.post("/api/studio/runway/genera", json={}, headers={"X-Skovo-Media": "no"}).status_code == 401
        assert c.get("/api/studio/runway/compito/abcdef12", headers={"X-Skovo-Media": "no"}).status_code == 401
        assert c.get("/api/studio/runway/scarica/abcdef12/0").status_code == 401


def test_solo_percorsi_consentiti_e_chiave_mai_restituita():
    chiamate = []

    def finto(metodo, url, **kw):
        chiamate.append((metodo, url, kw))
        return _R(200, {"id": "1234abcd-0000"})
    with mock.patch.dict(os.environ, {"SKOVO_MEDIA_TOKEN": "giusto", "RUNWAYML_API_SECRET": "rk_segretissima"}), \
            mock.patch.object(RW, "_http", finto):
        c, h = _client(), {"X-Skovo-Media": "giusto"}
        assert c.post("/api/studio/runway/genera", json={"percorso": "organization", "corpo": {}}, headers=h).status_code == 400
        assert c.post("/api/studio/runway/genera", json={"percorso": "../tasks", "corpo": {}}, headers=h).status_code == 400
        r = c.post("/api/studio/runway/genera", json={"percorso": "text_to_speech", "corpo": {"promptText": "ciao"}}, headers=h)
    assert r.status_code == 200 and "rk_segretissima" not in r.text
    assert chiamate == [("POST", RW.BASE + "text_to_speech", {"json": {"promptText": "ciao"}})]


def test_scarica_solo_uscite_del_compito():
    def finto(metodo, url, **kw):
        return _R(200, {"status": "SUCCEEDED", "output": ["https://cdn.esempio/file.mp3"]})
    with mock.patch.dict(os.environ, {"SKOVO_MEDIA_TOKEN": "giusto", "RUNWAYML_API_SECRET": "rk"}), \
            mock.patch.object(RW, "_http", finto):
        c, h = _client(), {"X-Skovo-Media": "giusto"}
        assert c.get("/api/studio/runway/scarica/1234abcd/5", headers=h).status_code == 404
        assert c.get("/api/studio/runway/compito/..%2Fx", headers=h).status_code in (400, 404)
