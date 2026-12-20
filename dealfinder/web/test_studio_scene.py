"""Contract tests for the visual projection. No database or external actions."""
import unittest
from .studio_scene import scena


class TestScene(unittest.TestCase):
    def test_booking(self):
        for result in ({}, {"ok": True}, {"ok": False, "id": 8}, {"ok": True, "id": 8, "errore": "x"},
                       {"in_attesa_conferma": True}):
            self.assertIsNone(scena("crea_appuntamento", result))
        result = {"ok": True, "id": 8, "attenzione": "sovrapposizione", "quando": "21/12 15:00",
                  "messaggio_cliente": "private", "telefono": "private"}
        self.assertEqual(scena("crea_appuntamento", result),
                         {"tipo": "crea_appuntamento", "id": 8, "attenzione": "sovrapposizione", "quando": "21/12 15:00"})

    def test_reminder(self):
        r = scena("promemoria", {"ok": True, "id": 4, "testo": "Richiama", "notifica": "solo qui"})
        self.assertEqual(r["notifica"], "solo qui")
        self.assertEqual(scena("promemoria_togli", {"ok": True, "tolti": [{"id": 4}]})["numero"], 1)

    def test_list(self):
        events = [{"titolo": "Visita", "note": "riservato"}] * 15
        r = scena("agenda", {"appuntamenti": events})
        self.assertEqual(r["totale"], 15)
        self.assertEqual(r["righe"], [{"titolo": "Visita"}] * 12)
        self.assertEqual(scena("agenda", {"appuntamenti": []})["righe"], [])

    def test_draft(self):
        r = scena("messaggio_cliente", {"testo": "Buongiorno", "whatsapp": "url", "cliente": "M"})
        self.assertEqual(r, {"tipo": "messaggio_cliente", "testo": "Buongiorno", "cliente": "M"})
        self.assertIsNone(scena("invia_email", {"ok": True}))

    def test_no_false_success(self):
        self.assertIsNone(scena("fissa_visita", {"ok": True, "agenda_id": None}))
        self.assertIsNone(scena("sposta_appuntamento", {"errore": "passato"}))
        self.assertIsNone(scena("promemoria", {"in_attesa_conferma": True}))
