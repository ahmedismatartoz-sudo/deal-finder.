"""13/12: ai/plate.py con OPENAPI_TOKEN=infotarga:<chiave> usa InfoTarga (prima mandava la chiave a openapi.com -> 401)."""
from dealfinder.ai import plate


class _R:
    status_code = 200

    def __init__(self, corpo):
        self._c = corpo

    def json(self):
        return self._c


class _Http:
    def __init__(self):
        self.chiamate = []

    def post(self, url, headers=None, json=None):
        self.chiamate.append((url, headers, json))
        return _R({"success": True, "data": {"vehicle": {"make": "FIAT", "model": "Panda", "engine": {"energySources": ["petrol"]}},
                                              "services": {"details": {"status": "ok"}}}})

    def get(self, *a, **k):
        raise AssertionError("non deve chiamare openapi.com")


def test_chiave_infotarga_va_a_infotarga(monkeypatch):
    monkeypatch.delenv("REGCHECK_USERNAME", raising=False)
    monkeypatch.setenv("OPENAPI_TOKEN", "infotarga:chiave-finta")
    h = _Http()
    out = plate.lookup("FZ123AB", http=h)
    assert out and out["make"] == "Fiat" and out["model"] == "Panda"
    url, headers, corpo = h.chiamate[0]
    assert "infotarga.com" in url and headers["x-api-key"] == "chiave-finta" and corpo["plate"] == "FZ123AB"
