"""30/12 (cliente: "fai subito per tutta l'Emilia-Romagna"): le nove province lette in tempo reale e ogni giorno."""
from collections import Counter

EMILIA = {"PC", "PR", "RE", "MO", "BO", "FE", "RA", "FC", "RN"}


def test_subito_tutta_la_regione():
    from dealfinder.pipeline import lettura_completa as LC, tempo_reale as tr
    assert set(tr.REGIONI["emilia-romagna"]) == EMILIA
    assert EMILIA <= LC.zona_subito()
    chiavi = {sn: k for c, sn, k in LC.province_subito(LC.zona_subito()) if c == 8}
    assert set(chiavi) == EMILIA and len(set(chiavi.values())) == 9


def test_autoscout_copre_i_bordi():
    from dealfinder import geo, zone
    centri = {"20121": geo.PROVINCE["MI"], "48121": geo.PROVINCE["RA"]}
    raggi = {c: float(r) for c, r in zone.CENTRI_AS_200KM}
    punti = {p: geo.PROVINCE[p] for p in EMILIA}
    punti.update({"Cattolica": (43.963, 12.739), "Porretta": (44.155, 10.976), "Casteldelci": (43.79, 12.155),
                  "Goro": (44.852, 12.297), "Castiglione dei Pepoli": (44.144, 11.160)})
    for nome, pt in punti.items():
        assert any(geo.km(centri[c], pt) <= raggi[c] for c in centri), nome


def test_prima_lettura_una_volta_sola_e_riprende(monkeypatch):
    from dealfinder import automatismi
    from dealfinder.pipeline import lettura_completa as LC, passi
    stato: dict = {}
    monkeypatch.setattr(automatismi, "attivo", lambda n: True)
    monkeypatch.setattr(LC, "_stato", lambda conn, riga=LC.RIGA: dict(stato.get(riga) or {}))
    monkeypatch.setattr(LC, "_scrivi_stato", lambda conn, s, riga=LC.RIGA: stato.__setitem__(riga, dict(s)))
    monkeypatch.setattr(passi, "finito", lambda j: None)
    n = Counter()

    def scout(L):
        n["as"] += 1

    def subito(L):
        n["sub"] += 1
        if n["sub"] == 1:
            raise LC.Tempo()
    lettori = {"autoscout24": scout, "subito": subito}
    assert not LC.prima_romagna(None, lettori=lettori).get("finito")
    assert LC.prima_romagna(None, lettori=lettori)["finito"]
    assert LC.prima_romagna(None, lettori=lettori) is None
    assert n == {"as": 1, "sub": 2}
    assert LC.RIGA not in stato                     # il ciclo giornaliero non si tocca
