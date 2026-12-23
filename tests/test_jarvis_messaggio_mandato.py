"""23/12 (titolare): «ha mandato il messaggio ad Ahmed, glielo chiedo due minuti dopo e dice che non è stato mandato».
La fine del compito resta nel registro e stato_browser la dice anche dopo un riavvio (memoria vuota)."""
from dealfinder.web import studio_browser as B
from dealfinder.web import studio_cervello_strumenti as CS
from dealfinder.web import studio_whatsapp_web as WW


class _Conn:
    """Registro finto: tiene le righe scritte e le rilegge."""
    def __init__(self):
        self.righe = []

    def execute(self, q, p=()):
        if q.startswith("INSERT INTO studio_registro"):
            from datetime import datetime, timezone
            self.righe.insert(0, {"strumento": p[1], "riassunto": p[2], "esito": p[3], "creato": datetime.now(timezone.utc)})
        elif "FROM studio_registro" in q:
            self.trovate = [r for r in self.righe if r["strumento"] in p[1]]
        return self

    def fetchall(self):
        return self.trovate

    def commit(self): pass
    def rollback(self): pass
    def close(self): pass


def test_dopo_un_riavvio_si_ricorda(monkeypatch):
    conn = _Conn()
    monkeypatch.setattr(WW, "CONNETTI", lambda: conn)
    monkeypatch.setattr(B, "_COMPITI", {}); monkeypatch.setattr(B, "_STORICO", {})
    c = B.nuovo_compito(1, "scrivi ad Ahmed su WhatsApp che la macchina è pronta", ["web.whatsapp.com"], preautorizzato=True)
    B._chiudi(c, "finito", esito="Messaggio mandato ad Ahmed.")
    B._COMPITI.clear(); B._STORICO.clear()                      # il server riparte
    s = B.stato_browser(conn, {"id": 1}, {})
    assert s["in_corso"] is False and "Ahmed" in s["ultimi"][0]["cosa"] and s["ultimi"][0]["cosa"].startswith("FATTO")
    assert "oggi" in s["ultimi"][0]["quando"] or "alle" in s["ultimi"][0]["quando"]


def test_non_riuscito_si_dice_e_senza_registro_non_si_inventa(monkeypatch):
    conn = _Conn()
    monkeypatch.setattr(WW, "CONNETTI", lambda: conn)
    monkeypatch.setattr(B, "_COMPITI", {}); monkeypatch.setattr(B, "_STORICO", {})
    assert "traccia" in B.stato_browser(None, {"id": 1}, {})["frase"]
    c = B.nuovo_compito(1, "scrivi a Luca su WhatsApp", ["web.whatsapp.com"], preautorizzato=True)
    B._chiudi(c, "errore", motivo="WhatsApp Web chiede il QR")
    assert conn.righe[0]["esito"] == "errore" and conn.righe[0]["riassunto"].startswith("NON FINITO")


def test_messaggio_preparato_resta_nel_registro():
    f = CS._REGISTRA_BASE["messaggio_cliente"]
    assert "Ahmed" in f({}, {"cliente": "Ahmed"})
