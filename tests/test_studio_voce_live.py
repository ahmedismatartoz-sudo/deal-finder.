"""20/12 voce dal vivo di Jarvis (studio_voce_live): solo amministratore, scelte pulite, sessione con la voce scelta e lo
strumento chiedi_a_jarvis, chiave vera mai al telefono, pagina con il CSP che permette solo api.openai.com in più."""
from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder.web import app as A
from dealfinder.web import studio_api as SA
from dealfinder.web import studio_voce_live as VL


def test_permesso_solo_admin_e_saloni_scelti(monkeypatch):
    monkeypatch.delenv("VOCE_LIVE_SALONI", raising=False)
    assert VL.permesso({"id": 1, "role": "admin"})
    assert not VL.permesso({"id": 7, "role": "commerciante"})
    monkeypatch.setenv("VOCE_LIVE_SALONI", "3, 7")
    assert VL.permesso({"id": 7, "role": "commerciante"})


def test_scelte_pulite():
    assert VL.pulisci({}) == {"attiva": False, "voce": "marin", "velocita": 1.0, "tono": "normale"}
    s = VL.pulisci({"attiva": 1, "voce": "inventata", "velocita": 9, "tono": "urlato"})
    assert s == {"attiva": True, "voce": "marin", "velocita": 1.3, "tono": "normale"}
    assert VL.pulisci({"voce": "cedar", "velocita": "0.9", "tono": "calmo"})["voce"] == "cedar"


def test_configurazione_sessione(monkeypatch):
    monkeypatch.delenv("VOCE_LIVE_MODEL", raising=False)
    c = VL.configurazione("WRC Auto", VL.pulisci({"voce": "cedar", "velocita": 1.1, "tono": "energico"}))
    assert c["model"] == "gpt-realtime" and c["audio"]["output"] == {"voice": "cedar", "speed": 1.1}
    assert "WRC Auto" in c["instructions"] and "chiedi_a_jarvis" in c["instructions"]
    assert {t["name"] for t in c["tools"]} == {"chiedi_a_jarvis", "decidi_azione"}
    assert c["audio"]["input"]["transcription"]["language"] == "it"


def test_turni_decisi_dalla_pagina():
    """22/12 «non prende ordini»: con la pagina nuova OpenAI non risponde da sola; una pagina vecchia aperta continua come prima."""
    s = VL.pulisci({})
    turni = lambda c: c["audio"]["input"]["turn_detection"]      # noqa: E731
    nuova, vecchia = VL.configurazione("WRC", s, turni_pagina=True), VL.configurazione("WRC", s)
    assert turni(nuova)["create_response"] is False and turni(nuova)["interrupt_response"] is True
    assert "RISPOSTA DI JARVIS" in nuova["instructions"]
    assert "create_response" not in turni(vecchia) and "RISPOSTA DI JARVIS" not in vecchia["instructions"]


def test_riga_del_turno_senza_testo(monkeypatch, caplog):
    c = _client(monkeypatch)
    r = c.post("/api/studio/voce-live/turno", json={"fase": "turno", "conn": "connected", "canale": "open", "parlato": True, "trascritto": True,
                                                    "strumento": "manda un messaggio a Marco", "stato": "completed", "audio": False, "ms": 812.4})
    assert r.status_code == 200
    riga = [x.getMessage() for x in caplog.records if "VOCELIVE turno" in x.getMessage()][0]
    assert "conn=connected canale=open" in riga and "trascritto=si" in riga and "audio=no" in riga and "ms=812" in riga
    assert "Marco" not in riga


def _client(monkeypatch, role="admin"):
    monkeypatch.setattr(SA, "_utente", lambda request: {"id": 1, "role": role})
    return TestClient(Starlette(routes=list(VL.ROTTE), exception_handlers={A.HTTPError: A.http_error}))


def test_stato_non_admin_senza_permesso(monkeypatch):
    c = _client(monkeypatch, role="commerciante")
    assert c.get("/api/studio/voce-live/stato").json() == {"permesso": False}
    assert c.post("/api/studio/voce-live/sessione", json={}).status_code == 403


def test_sessione_senza_chiave(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    c = _client(monkeypatch)
    assert c.post("/api/studio/voce-live/sessione", json={}).status_code == 503


def test_sessione_chiave_usa_e_getta(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-vera")
    monkeypatch.setattr(VL, "_nome_salone", lambda conn, did: "WRC Auto")
    monkeypatch.setattr(VL, "scelte", lambda conn, did: VL.pulisci({"voce": "marin"}))

    class Conn:
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr(A, "connect", lambda: Conn())
    visto = {}

    class R:
        status_code = 200
        def json(self): return {"value": "ek_usaegetta", "expires_at": 123}

    def http(metodo, url, **kw):
        visto.update(url=url, corpo=kw.get("json"))
        return R()
    monkeypatch.setattr(VL, "_http", http)
    r = _client(monkeypatch).post("/api/studio/voce-live/sessione", json={"turni": "pagina"})
    assert visto["corpo"]["session"]["audio"]["input"]["turn_detection"]["create_response"] is False
    assert r.status_code == 200 and r.json()["chiave"] == "ek_usaegetta"
    assert "sk-vera" not in r.text
    assert visto["url"].endswith("/v1/realtime/client_secrets") and visto["corpo"]["session"]["audio"]["output"]["voice"] == "marin"


def test_csp_della_pagina_voce():
    assert "https://api.openai.com" in A.CSP.replace("connect-src 'self'", "connect-src 'self' https://api.openai.com")
    assert "https://api.openai.com" not in A.CSP


def test_voce_del_sito_non_passa_a_openai(monkeypatch):
    from dealfinder.web import voce
    monkeypatch.setenv("OPENAI_API_KEY", "sk-x")
    monkeypatch.delenv("VOCE_PROVIDER", raising=False)
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    assert voce.provider() is None
    monkeypatch.setenv("VOCE_PROVIDER", "openai")
    assert voce.provider() == "openai"
