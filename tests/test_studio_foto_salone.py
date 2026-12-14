import io
import unittest
from PIL import Image, ImageDraw
from dealfinder.integrazioni import foto_ai as FA, foto_controllori as FC

class Sagoma:
    def maschera(self, jpg):
        m = Image.new("L", (320, 240))
        ImageDraw.Draw(m).rectangle((32, 100, 292, 201), fill=255)
        out = io.BytesIO()
        m.save(out, "PNG")
        return out.getvalue()

    def costo(self, copertina):
        return 0.01

class ServizioEsaurito:
    def migliora(self, *args):
        raise FA.Errore("credito finito sul servizio foto")

class TestFoto(unittest.TestCase):
    def test_sfondi(self):
        orig = Image.new("RGB", (320,240), (15, 17, 21))
        for sf in FA.SFONDI.values():
            with self.subTest(sf=sf["nome"]):
                esito, jpg, controllo, modo, _ = FC._ricomposta(b"", orig, Sagoma(), sf, None, None, None, None, 480, "prova")
                self.assertEqual((esito, modo), ("ripiego", "ricomposta"))
                self.assertTrue(controllo["ok"])
                self.assertEqual(FA._apri(jpg).width,480)
    def test_credito_esaurito(self):
        orig = Image.new("RGB", (320,240), (15, 17, 21))
        esito, jpg, controllo, modo, _ = FC._ripiego(b"", orig, ServizioEsaurito(), FA.SFONDI["salone"], None, None, None, None, None, 480, {}, [], nano=Sagoma())
        self.assertEqual(esito, "ripiego")
        self.assertTrue(jpg and controllo["ok"])

if __name__ == "__main__":
    unittest.main()
