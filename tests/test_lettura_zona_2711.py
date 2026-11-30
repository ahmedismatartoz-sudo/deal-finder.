"""27/11: lettura mirata di Ferrara (lettura_zona:) e valutazione dei privati di Ravenna e dintorni. Nessuna regola."""
import inspect


def test_lettura_zona_lavoro_registrato():
    from dealfinder.pipeline import coda_lavori as CL, lettura_completa as LC
    assert "lettura_zona:" in CL.SOLO_SITO
    assert "FE" in LC.ZONA_MIRATA and ("44121", "35") in LC.ZONA_MIRATA_AS
    assert callable(LC.lavoro_zona)


def test_utilitarie_anche_ravenna():
    from dealfinder.pricing import ricalcolo as R
    src = inspect.getsource(R._utilitarie)
    assert "RAVENNA" in src and '"prov": zona_val' in src


def test_lavoro_zona_lucchetto_occupato(monkeypatch):
    from dealfinder.pipeline import lettura_completa as LC, tempo_reale as tr
    monkeypatch.setattr(tr, "con_lucchetto", lambda nome, fn, *a: None)
    orologio = [0.0]
    monkeypatch.setattr(LC.time, "time", lambda: orologio[0])
    attese = []

    def dormi(s):
        attese.append(s)
        orologio[0] += s
    es = LC.lavoro_zona("lettura_zona:prova:FE", dormi=dormi)
    assert es["province"] == ["FE"] and "saltato" in es
    assert len(attese) == LC.LAVORO_ZONA_ATTESA_MIN          # 30/11: aspetta il lucchetto prima di rinunciare


def test_lavoro_zona_lucchetto_poi_libero(monkeypatch):
    from dealfinder.pipeline import lettura_completa as LC, tempo_reale as tr
    giri = []
    monkeypatch.setattr(tr, "con_lucchetto", lambda nome, fn, *a: giri.append(1) or (None if len(giri) < 3 else {}))
    es = LC.lavoro_zona("lettura_zona:prova:FE", dormi=lambda s: None)
    assert "saltato" not in es and len(giri) == 3


def test_salva_tiene_ravenna_e_dintorni():
    from dealfinder.pipeline import tempo_reale as tr
    src = inspect.getsource(tr._salva)
    assert "set(RAVENNA)" in src
