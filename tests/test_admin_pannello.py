"""25/12: il pannello dell'amministratore non dà errore 500 se una conta è lenta (visto online il 22/12: 9 volte)."""
import json
import types

from dealfinder.web import app as A


class _Conn:
    def __init__(self, lente):
        self.lente, self.tornati = lente, 0

    def execute(self, sql, p=None):
        if any(x in sql for x in self.lente):
            raise RuntimeError("canceling statement due to statement timeout")
        righe = [{"n": 3}] if "access_requests" in sql else []
        return types.SimpleNamespace(fetchall=lambda: righe, fetchone=lambda: righe[0] if righe else None)

    def rollback(self):
        self.tornati += 1

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _apri(monkeypatch, lente, allarmi=lambda c: []):
    c = _Conn(lente)
    monkeypatch.setattr(A, "current_user", lambda r, admin=False: {"id": 1})
    monkeypatch.setattr(A, "connect", lambda: c)
    monkeypatch.setattr(A, "alarms", allarmi)
    return json.loads(A.admin_overview(None).body), c


def test_tutto_bene(monkeypatch):
    d, c = _apri(monkeypatch, ())
    assert d["richieste_accesso"] == 3 and d["allarmi"] == [] and d["listings_by_source"] == []


def test_una_conta_lenta_non_ferma_il_pannello(monkeypatch):
    d, c = _apri(monkeypatch, ("GROUP BY source, status", "job_runs"))
    assert d["richieste_accesso"] == 3 and d["listings_by_source"] == [] and c.tornati >= 2 and "riprova" in d["allarmi"][-1]


def test_allarmi_lenti(monkeypatch):
    def lenti(c):
        raise RuntimeError("timeout")
    assert "riprova" in _apri(monkeypatch, (), lenti)[0]["allarmi"][0]
