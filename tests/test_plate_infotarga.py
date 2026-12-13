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


def test_list_tabs_senza_toolset_name_e_riparazione():
    from dealfinder.web import studio_browser as B
    c = B.Compito(id="aa11bb22cc55", dealer_id=1, obiettivo="x", siti=["*"])
    c.modo = "toolset"
    r = {"testo": "Schede.", "schede": [{"tab_id": "tab-1", "title": "A", "url": "https://www.autoscout24.it/", "active": True}]}
    out = B.tool_result(c, {"id": "t1", "nome": "list_tabs", "toolset": None}, r)
    assert [x["type"] for x in out["content"]] == ["browser_state"]
    # conversazione vecchia con il risultato sbagliato in mezzo: la riparazione la sistema ovunque
    c.messaggi = [
        {"role": "assistant", "content": [{"type": "tool_use", "id": "t0", "name": "list_tabs", "input": {}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t0", "content": [
            {"type": "text", "text": "Schede."}, {"type": "text", "text": "Schede: tab-1 (attiva) A https://www.autoscout24.it/"}]}]},
        {"role": "assistant", "content": [{"type": "text", "text": "ok"}]},
    ]
    assert B._ripara_stato(c)
    cont = c.messaggi[1]["content"][0]["content"]
    assert len(cont) == 1 and cont[0]["type"] == "browser_state" and cont[0]["tabs"][0]["tab_id"] == "tab-1"
