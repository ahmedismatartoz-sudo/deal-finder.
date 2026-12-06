import io

from PIL import Image

from dealfinder.marketing import reel as R


def _it(i, mg, prov="MB", com=False, cat="opportunita", nome="Jeep Renegade 1.6"):
    return {"id": i, "nome": nome, "anno": 2018, "km": 95000, "prezzo": 8400, "zona": f"Monza ({prov})",
            "commerciante": com, "pv": {"M": 13000, "margine": mg, "categoria": cat}}


def test_scegli_solo_privati_vicini_buoni_un_modello():
    items = [_it(1, 3000), _it(2, 5000, com=True), _it(3, 4000, prov="RM"), _it(4, 2500, cat="non_conveniente"),
             _it(5, 2000, nome="Jeep Renegade 2.0"), _it(6, 1800, nome="Fiat Panda")]
    assert [it["id"] for it in R.scegli(items, 3)] == [1, 6]


def test_testo_voce_senza_dati_venditore():
    t = R.testo_voce(_it(1, 4843))
    assert "Jeep Renegade" in t and "8400 euro" in t and "4843 euro" in t and R.TEL in t


def test_frame_e_musica():
    b = io.BytesIO()
    Image.new("RGB", (800, 600), (120, 120, 120)).save(b, "JPEG")
    r = R.Reel(_it(1, 4843), [Image.open(io.BytesIO(b.getvalue()))], None, 15)
    for t in (0.5, 4, 8, 11, 14):
        assert r.frame(t).size == (R.W, R.H)
    w = R.musica_wav(2.0)
    assert w[:4] == b"RIFF" and len(w) > 300000


def test_scarica_token_strano():
    assert R.scarica("../x") is None
