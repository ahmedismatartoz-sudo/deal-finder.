"""17/12: la prova del bot clienti (studio_bot_prova) gira con modelli finti: cliente, bot e giudice."""
from __future__ import annotations

from datetime import datetime

from dealfinder.web import studio_bot as BOT
from dealfinder.web import studio_bot_prova as P
from dealfinder.web import studio_dati as D


def test_gira_con_modelli_finti(monkeypatch):
    base = {"salone": {"nome": "WRC Auto"}, "orari_del_salone": "lun-sab 9-18", "regole_e_info_del_salone": None,
            "auto_in_vendita": [{"id": 1, "marca": "Audi", "modello": "Q5", "prezzo": 20000}], "orari_liberi": [],
            **BOT._sapere_generale()}
    monkeypatch.setattr(P, "_dati_salone", lambda conn, did: base)
    n = {"c": 0}

    def modello(prompt, max_tokens=300):
        if prompt.startswith("Giudica"):
            return '{"umano": 7, "corretto": 8, "utile": 6, "problemi": ["lungo"], "nota": "un po\' lungo"}'
        n["c"] += 1
        return "quanto costa il tagliando?" if n["c"] % 3 else "FINE"
    monkeypatch.setattr(P, "_modello", modello)
    monkeypatch.setattr(BOT, "CHIEDI", lambda s, u: {"azione": "rispondi", "testo": "Più o meno 300-550 €, dipende dall'auto."})
    monkeypatch.setattr(D, "ora", lambda: datetime(2026, 12, 17, 23, 0, tzinfo=D.ROMA))

    class C:
        def commit(self):
            pass
    r = P.gira(C(), 2, 6, paralleli=2)
    assert r["conversazioni"] == 6 and r["giudicate"] == 6 and r["corretto"] == 8 and ("lungo", 6) in r["problemi"]
    assert not any(s == "bloccato_numeri" for s, _ in r["segni"])            # 300 e 550 sono del listino


def test_misto_whatsapp_e_commenti(monkeypatch):
    from dealfinder.web import studio_zernio as Z
    base = {"salone": {"nome": "WRC Auto"}, "orari_del_salone": "", "regole_e_info_del_salone": None,
            "auto_in_vendita": [], "orari_liberi": [], **BOT._sapere_generale()}

    def modello(prompt, max_tokens=300):
        if prompt.startswith("Giudica"):
            return '{"umano": 6, "corretto": 7, "utile": 5, "problemi": [], "nota": ""}'
        if "commenta sotto un reel" in prompt:
            return "che bella 🔥" if "complimento" in prompt else "prezzo?"
        return "FINE" if "noi:" in prompt else "ciao è disponibile?"
    monkeypatch.setattr(P, "_modello", modello)
    monkeypatch.setattr(Z, "CLASSIFICA", lambda t, r: "altro" if "bella" in t else "cliente")
    monkeypatch.setattr(BOT, "CHIEDI", lambda s, u: {"azione": "rispondi", "testo": "Sì, c'è ancora. Vuoi passare?"})
    monkeypatch.setattr(D, "ora", lambda: datetime(2026, 12, 18, 21, 0, tzinfo=D.ROMA))
    r = P.gira_misto(2, 6, 18, base, paralleli=2)
    assert r["whatsapp"]["conversazioni"] == 6 and r["commenti_dm"]["conversazioni"] > 0
    assert 0 < r["commenti_tipo_giusto_pct"] <= 100
