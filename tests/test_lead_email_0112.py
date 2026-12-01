from dealfinder.pipeline.lead_email import _email


def test_email_scritte_a_parole():
    assert _email("scrivici: vendite [chiocciola] autorossi [punto] it") == ["vendite@autorossi.it"]
    assert _email("info (at) salone-bianchi (dot) com") == ["info@salone-bianchi.com"]
    assert _email("info&#64;verdiauto.it") == ["info@verdiauto.it"]


def test_email_normale_invariata():
    assert _email("mailto:info@pippo.it e altro") == ["info@pippo.it"]


def test_comune_da_indirizzo():
    from dealfinder.marketing.email_zona import _da_indirizzo
    assert _da_indirizzo("Via Roma 1, 20099 Sesto San Giovanni MI") == ("Sesto San Giovanni", "MI")
    assert _da_indirizzo("Viale Italia 3, 21052 Busto Arsizio VA, Italia") == ("Busto Arsizio", "VA")
    assert _da_indirizzo(None) == (None, None)


def test_reoon_esiti(monkeypatch):
    import types, sys
    from dealfinder.pipeline import lead_email as LE
    risposte = {}

    class R:
        status_code = 200
        def __init__(self, d): self.d = d
        def json(self): return self.d
    fake = types.SimpleNamespace(get=lambda url, params, timeout: R(risposte[params["email"]]))
    monkeypatch.setitem(sys.modules, "httpx", fake)
    risposte.update({"a@x.it": {"status": "safe", "is_deliverable": True},
                     "b@x.it": {"status": "invalid", "is_deliverable": False},
                     "c@x.it": {"status": "catch_all", "is_catch_all": True},
                     "d@x.it": {"status": "role_account"}})
    assert LE._reoon("k", "a@x.it") == (True, "safe")
    assert LE._reoon("k", "b@x.it") == (False, "invalid")
    assert LE._reoon("k", "c@x.it")[0] is False
    assert LE._reoon("k", "d@x.it") == (True, "role_account")
