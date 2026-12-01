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
