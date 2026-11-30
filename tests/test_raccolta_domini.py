from dealfinder.pipeline.raccolta_contatti import domini_candidati, sito_del_salone


def test_domini_dal_nome():
    assert domini_candidati("Car Plus Srl")[:3] == ["carplus.it", "carplus.com", "car-plus.it"]
    assert domini_candidati("Auto F.lli Bobbio Snc")[0] == "autobobbio.it"
    assert domini_candidati("R.S. Auto Spa") == []                 # niente domini generici (auto.it)
    assert "brembocar.it" in domini_candidati("Brembo Car di Capelli Pietro")


def test_sito_solo_se_nomina_comune_e_nome():
    assert sito_del_salone("<h1>Car Plus</h1><p>Via Roma 1, Cavenago di Brianza</p>", "Car Plus Srl", "Cavenago Di Brianza")
    assert not sito_del_salone("<p>Car Plus a Milano</p>", "Car Plus Srl", "Cavenago Di Brianza")
    assert not sito_del_salone("<p>Cavenago di Brianza</p>", "Car Plus Srl", "Cavenago Di Brianza")
