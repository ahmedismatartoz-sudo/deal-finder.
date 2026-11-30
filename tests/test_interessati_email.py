from contextlib import contextmanager
from dealfinder.marketing import interessati_email as IE


def test_manda_elenco_con_i_numeri(monkeypatch):
    from dealfinder.marketing import email_esempi as EE, sms_saloni as SS
    monkeypatch.setattr(SS, "interessati", lambda c: [{"canale": "sms", "nome": "A", "tel_lasciato": None, "ultimo_clic": "2026-11-29"}])
    monkeypatch.setattr(EE, "interessati", lambda c: [{"canale": "email", "nome": "La Porta", "tel_lasciato": "3331239729",
                                                        "telefono": None, "email": "x@y.it", "clic": 1, "ultimo_clic": "2026-11-30"}])

    @contextmanager
    def cn():
        yield None
    mandate = []
    es = IE.lavoro("interessati_email:x", connetti=cn, invia=lambda o, t: mandate.append((o, t)) or True)
    assert es == {"interessati": 2, "con_numero_lasciato": 1, "email_mandata": True}
    assert "3331239729" in mandate[0][1] and mandate[0][1].index("La Porta") < mandate[0][1].index("canale sms")
