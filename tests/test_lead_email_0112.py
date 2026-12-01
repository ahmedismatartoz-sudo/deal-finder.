from dealfinder.pipeline.lead_email import _email


def test_email_scritte_a_parole():
    assert _email("scrivici: vendite [chiocciola] autorossi [punto] it") == ["vendite@autorossi.it"]
    assert _email("info (at) salone-bianchi (dot) com") == ["info@salone-bianchi.com"]
    assert _email("info&#64;verdiauto.it") == ["info@verdiauto.it"]


def test_email_normale_invariata():
    assert _email("mailto:info@pippo.it e altro") == ["info@pippo.it"]
