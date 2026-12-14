"""14/12: il salone "per sempre": 8 viste dello stesso showroom, fatte una volta, e la vista giusta per ogni foto."""
from __future__ import annotations

import pytest

from dealfinder.integrazioni import foto_ai as FA
from dealfinder.integrazioni import showroom as SH
from tests.test_studio_comodo_foto_nano_banana import foto_auto
from tests.test_studio_zernio_bot import conn, h  # noqa: F401


class Finto:
    def __init__(self):
        self.testi, self.rif = [], []

    def genera_ambiente(self, prompt, seed):
        self.testi.append(prompt)
        return foto_auto(1600, 1200)

    def genera(self, jpeg, prompt, copertina=False, riferimento=None):
        self.testi.append(prompt)
        self.rif.append(jpeg)
        return foto_auto(1600, 1200)

    def costo(self, c=False):
        return 0.05


@pytest.fixture
def db(conn, monkeypatch):
    conn.execute("DELETE FROM gestionale_showroom_viste")
    conn.execute("INSERT INTO gestionale_saloni (dealer_id, slug, nome) VALUES (1, 'wrc-auto', 'WRC Auto') "
                 "ON CONFLICT (dealer_id) DO UPDATE SET nome='WRC Auto'")
    conn.commit()
    monkeypatch.setattr(FA, "_immagine_credibile", lambda b: True)
    return conn


def test_otto_viste_una_volta(db):
    p = Finto()
    out = SH.crea(db, 1, p)
    assert out["viste"] == list(range(1, 9)) and out["nome"] == "WRC AUTO"
    assert 'reads exactly "WRC AUTO"' in p.testi[0] and all('"WRC AUTO"' in t for t in p.testi[1:])
    assert len(p.rif) == 7                                          # le altre 7 dalla vista 1
    p2 = Finto()
    assert SH.crea(db, 1, p2)["fatte"] == [] and not p2.testi       # per sempre: non si rifanno
    assert len(SH.crea(db, 1, Finto(), rifai=True)["fatte"]) == 8


def test_vista_per_ogni_foto(db):
    SH.crea(db, 1, Finto())
    amb = {"prompt": "x"}
    a = SH.con_vista(amb, foto_auto(800, 600), db, 1, chiedi=lambda s, c: ({"angolo": "posteriore"}, 0))
    assert a["vista"] == 6 and a["immagine"] and a["insegna"]
    i = SH.con_vista(amb, foto_auto(800, 600), db, 1, chiedi=lambda s, c: ({"angolo": "interno"}, 0))
    assert "immagine" not in i                                      # gli interni restano come sono
    x = SH.con_vista(amb, foto_auto(800, 600), db, 1, chiedi=lambda s, c: (_ for _ in ()).throw(RuntimeError()))
    assert x["vista"] == 1                                          # nel dubbio la frontale
    assert SH.con_vista(amb, foto_auto(800, 600), db, 2) == amb     # salone senza viste: come prima


def test_copia_su_altro_account(db, monkeypatch):
    from contextlib import contextmanager
    from dealfinder.integrazioni import foto_prova as FP
    from dealfinder.web import studio_video as SV
    SH.crea(db, 1, Finto())
    db.execute("INSERT INTO dealers (id, name, email) VALUES (2, 'Altro', 'altro@example.com') ON CONFLICT (id) DO NOTHING")
    db.commit()
    monkeypatch.setenv("FOTO_SALONE_COPIA", "1:2")
    monkeypatch.setattr(SV, "salva_file", lambda conn, did, tipo, nome, b, ct: 7)

    @contextmanager
    def connetti():
        yield db
    FP.copia_salone_se_chiesta(connetti)
    assert sorted(SH.viste(db, 2)) == list(range(1, 9))
    assert db.execute("SELECT 1 FROM studio_avvisi WHERE dealer_id=2 AND chiave LIKE 'salone_copia:1:%'").fetchone()
