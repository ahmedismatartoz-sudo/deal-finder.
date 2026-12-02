from dealfinder.marketing import email_zona as EZ


class L:
    def trova(self, comune, prov=None):
        return {"Sesto San Giovanni": ("Sesto San Giovanni", "MI", 0.0, True),
                "Brescia": ("Brescia", "BS", 80.0, True),
                "Roma": ("Roma", "RM", 480.0, True),
                "Lodi": ("Lodi", "LO", 33.0, False)}.get(comune)


def test_solo_entro_50km_niente_roma_niente_pec():
    righe = [{"nome": "A", "comune": "Sesto San Giovanni", "prov": "MI", "email": "a@a.it pec@pec.it"},
             {"nome": "B", "comune": "Roma", "prov": "RM", "email": "b@b.it"},
             {"nome": "C", "comune": "Brescia", "prov": "BS", "email": "c@c.it"},
             {"nome": "D", "comune": "Lodi", "prov": "LO", "email": "d@d.it"},
             {"nome": "Loconte auto", "comune": "Sesto San Giovanni", "prov": "MI", "email": "l@l.it"},
             {"nome": "E", "comune": "Sesto San Giovanni", "prov": "MI", "email": ""}]
    c, tolti = EZ.scegli(righe, L())
    assert [d["email"] for d in c] == ["a@a.it"]  # 2/12: Sesto e Cinisello di nuovo dentro (cliente)
    assert tolti["roma"] == 1 and tolti["oltre_50_km"] == 1 and tolti["comune_sconosciuto"] == 1
    assert tolti["esclusi"] == 1 and tolti["senza_email"] == 1 and "sesto_cinisello" not in tolti


def test_etichetta():
    assert EZ.etichetta("email_zona:3011") == "3011"
    import pytest
    with pytest.raises(ValueError):
        EZ.etichetta("email_zona:")


def test_righe_racc_dalle_consegne():
    from contextlib import contextmanager
    from dealfinder.marketing import email_zona as EZ

    class C:
        def execute(self, *a):
            return self

        def fetchall(self):
            return [{"dati": {"nome": "Car Plus", "comune": "Cavenago di Brianza", "prov": "MB", "email": "info@carplus.it",
                              "altre_email": "vendite@carplus.it"}}]

    @contextmanager
    def cn():
        yield C()
    r = EZ.righe_racc(cn)
    assert r == [{"nome": "Car Plus", "comune": "Cavenago di Brianza", "prov": "MB",
                  "email": "info@carplus.it vendite@carplus.it"}]


def test_togli_interessati_0112(monkeypatch):
    from dealfinder.marketing import email_zona as EZ
    monkeypatch.setenv("EMAIL_ZONA_ESCLUDI", "Shop Car Import|Auto Palma|x@y.it")
    mail, nomi = EZ.esclusioni(connetti=lambda: (_ for _ in ()).throw(RuntimeError("no db")))
    cc = [{"email": "a@b.it", "nome": "Shop Car Import Export Di Zaccagna"}, {"email": "x@y.it", "nome": "Altro"},
          {"email": "c@d.it", "nome": "Auto Palma di Palma Giovanni"}, {"email": "e@f.it", "nome": "Autosalone Rossi"}]
    out, n = EZ.togli(cc, mail, nomi)
    assert [d["email"] for d in out] == ["e@f.it"] and n == 3


def test_roma_prima_rm():
    import os, subprocess, sys
    r = subprocess.run([sys.executable, "-c", "from dealfinder.pricing import rivaluta_200km as R;"
                        "p=R.province_modo('roma'); assert p[0]=='RM' and len(p)==7, p"],
                       env=dict(os.environ, SITO_ROMA="1"), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_righe_maps_0112():
    from dealfinder.marketing import email_zona as EZ

    class C:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def execute(self, q, *a):
            class R:
                def fetchall(self_):
                    return [{"nome": "Auto X", "comune": "Monza", "prov": "MB", "email": "a@x.it b@x.it"}]
            return R()
    rr = EZ.righe_maps(connetti=lambda: C())
    assert rr == [{"nome": "Auto X", "comune": "Monza", "prov": "MB", "email": "a@x.it b@x.it"}]
    assert EZ.righe_maps(connetti=lambda: (_ for _ in ()).throw(RuntimeError())) == []


def test_frazione_milano_tenuta_0212():
    """2/12: comune non riconosciuto ma provincia MI/MB: si tiene (tutta la provincia è entro 50 km da Sesto);
    in altre province resta fuori e finisce negli esempi dei comuni ignoti."""
    class L:
        def trova(self, comune, prov=None):
            if comune == "Fizzonasco":
                return (None, "MI", 9.0, False)
            if comune == "Frazione X":
                return (None, "BG", 45.0, False)
            return None
    righe = [{"nome": "A", "comune": "Fizzonasco", "prov": "MI", "email": "a@a.it"},
             {"nome": "B", "comune": "Frazione X", "prov": "BG", "email": "b@b.it"}]
    ok, tolti = EZ.scegli(righe, L())
    assert [d["email"] for d in ok] == ["a@a.it"] and ok[0]["comune"] == "Fizzonasco"
    assert tolti["comune_sconosciuto"] == 1 and tolti["provincia_vicina"] == 1
    assert tolti["ignoti_esempi"] == {"Frazione X|BG": 1}


def test_mercato_locale_lombardia_est_0212():
    """2/12: auto di Cremona/Bergamo/Brescia confrontate prima con la Lombardia est, poi Milano; Milano invariata."""
    from dealfinder.pricing import valore_base as V
    assert V.catena_zone("CR") == ["lombardia_est", "milano"]
    assert V.catena_zone("BS") == ["lombardia_est", "milano"]
    assert V.catena_zone("MI") == ["milano"] and V.catena_zone("MB") == ["milano"]
    assert V.province_zona("lombardia_est") == frozenset({"BG", "BS", "CR", "MN"})


def test_mercato_locale_tutte_le_lontane_0312():
    """3/12: ogni provincia lontana della zona di Milano prima col suo mercato locale, poi Milano."""
    from dealfinder.pricing import valore_base as V
    assert V.catena_zone("LO") == ["lombardia_sud", "milano"]
    assert V.catena_zone("VA") == ["laghi", "milano"] and V.catena_zone("SO") == ["laghi", "milano"]
    assert V.catena_zone("NO") == ["piemonte_nord", "milano"] and V.catena_zone("MN") == ["lombardia_est", "milano"]
    assert V.catena_zone("TO") == ["torino"] and V.catena_zone("VR")[0] == "veneto_trentino"
