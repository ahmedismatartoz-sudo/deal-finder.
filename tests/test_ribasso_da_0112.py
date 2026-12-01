from datetime import datetime, timezone


def test_ribasso_da(monkeypatch):
    from dealfinder.web import scovo, impostazioni
    monkeypatch.setattr(impostazioni, "ribasso", lambda: None)
    monkeypatch.setenv("SITO_RIBASSO", "2000:700")
    monkeypatch.setenv("SITO_RIBASSO_FINO", "2027-12-31T23:59:00+01:00")
    monkeypatch.setenv("SITO_RIBASSO_DA", "2026-12-01T12:25:00+01:00")
    prima = datetime(2026, 12, 1, 11, 5, tzinfo=timezone.utc)
    dopo = datetime(2026, 12, 1, 11, 26, tzinfo=timezone.utc)
    assert scovo.ribasso_per(5000, prima) == 0
    assert scovo.ribasso_per(5000, dopo) == 700
