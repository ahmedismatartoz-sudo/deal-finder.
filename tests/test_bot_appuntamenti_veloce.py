"""15/12: l'assistente clienti dopo la prova del titolare su Instagram (salone 2).

Si prova: il bot non dice mai «ti ho segnato» se in agenda non c'è niente; segna da solo la visita in salone senza
un'auto precisa e l'appuntamento in officina (tagliando) negli orari liberi; orari occupati, chiusi o troppo lontani
-> risposta onesta con altri orari veri; il preventivo di officina va al titolare senza prezzi; dopo una domanda
passata al titolare il bot continua a rispondere; raggruppamento corto; una sola chiamata al modello quando thinking
"disabled" non è accettato; tempi nel log.
"""
from __future__ import annotations

import logging
from datetime import datetime

import pytest

from dealfinder.web import studio_bot as BOT
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_zernio as ZE
from tests.test_studio_zernio_bot import _arriva, _collega, _inviati, _msg, conn, h  # noqa: F401

MAR = datetime(2026, 12, 15, 12, 10, tzinfo=D.ROMA)        # martedì; il salone apre lun-sab 9-18


@pytest.fixture
def acceso(conn, h, monkeypatch):
    monkeypatch.setattr(D, "ora", lambda: MAR)
    _collega(conn, h)
    BOT.imposta(conn, 1, True)
    return conn


def _agenda(conn):
    return conn.execute("SELECT * FROM studio_agenda WHERE dealer_id=1 ORDER BY id").fetchall()


def test_non_dice_segnato_se_non_ha_segnato(acceso, h, monkeypatch):
    conn = acceso
    _arriva(conn, h, "Mi prepari un preventivo devo fare il tagliando e il mio nome è Ahmed", "a1", monkeypatch,
            {"azione": "rispondi", "testo": "Perfetto Ahmed, ti ho segnato per mercoledì 16/12 alle 14:00 😊 "
                                            "Mi scrivi marca, modello, anno e km?"})
    assert not _agenda(conn)
    t = _inviati(h)[-1]
    assert "ti ho segnato" not in t.lower() and "marca, modello" in t and "appena il salone conferma" in t
    r = conn.execute("SELECT * FROM studio_bot_richieste WHERE dealer_id=1 AND stato='aperta'").fetchall()
    assert r and "appuntamento" in r[0]["domanda"].lower()                       # qualcuno lo segna davvero


def test_segna_visita_generica_e_officina(acceso, h, monkeypatch):
    conn = acceso
    _arriva(conn, h, "Ok segnami per domani voglio vedere un po' tutte le macchine domani alle 14", "a2", monkeypatch,
            {"azione": "rispondi", "testo": "Perfetto Ahmed, ti ho segnato per mercoledì 16/12 alle 14:00 😊",
             "visita": "2026-12-16 14:00", "auto_id": None, "nome_cliente": "Ahmed"})
    ag = _agenda(conn)
    assert len(ag) == 1 and ag[0]["tipo"] == "vendita" and "Ahmed" in ag[0]["titolo"] and "Instagram" in ag[0]["titolo"]
    assert ag[0]["inizio"].astimezone(D.ROMA).strftime("%d/%m %H:%M") == "16/12 14:00"
    assert "Ahmed" in ag[0]["note"] and "Instagram" in ag[0]["note"]
    assert "ti ho segnato" in _inviati(h)[-1]                                    # vero: in agenda c'è
    assert conn.execute("SELECT 1 FROM studio_avvisi WHERE dealer_id=1 AND tipo='cliente' AND titolo LIKE 'L''assistente ha segnato%'").fetchone()
    # officina: tagliando con i dati dell'auto del cliente
    _arriva(conn, h, "Mercedes classe c 2010 180k km, il tagliando giovedì alle 10", "a3", monkeypatch,
            {"azione": "rispondi", "testo": "Fatto Ahmed, ti ho segnato il tagliando giovedì 17/12 alle 10:00 per la "
                                            "Mercedes Classe C del 2010 con 180.000 km. Il preventivo te lo manda il salone a breve.",
             "officina": {"quando": "2026-12-17 10:00", "lavoro": "Tagliando", "auto_cliente": "Mercedes Classe C 2010, 180.000 km"},
             "preventivo_officina": "Tagliando Mercedes Classe C 2010, 180.000 km", "nome_cliente": "Ahmed"})
    ag = _agenda(conn)
    assert len(ag) == 2 and ag[1]["tipo"] == "officina"
    assert ag[1]["titolo"] == "Tagliando – Mercedes Classe C 2010, 180.000 km – Ahmed (Instagram)"
    assert "180.000" in _inviati(h)[-1]                                          # 180k del cliente: numero ammesso
    r = conn.execute("SELECT * FROM studio_bot_richieste WHERE dealer_id=1 AND tipo='preventivo_officina'").fetchall()
    assert len(r) == 1 and "Mercedes" in r[0]["domanda"] and "300-550 €" in r[0]["proposta"]   # 18/12: bozza col listino, il titolare la manda con un sì


def test_orari_non_validi_risposta_onesta(acceso, h, monkeypatch):
    conn = acceso
    _arriva(conn, h, "segnami domani alle 14", "a4", monkeypatch,
            {"azione": "rispondi", "testo": "Ti ho segnato!", "visita": "2026-12-16 14:00", "nome_cliente": "Ahmed"})
    assert len(_agenda(conn)) == 1
    # stesso orario da un altro cliente: occupato -> altri orari veri, niente «segnato»
    h.su("POST", "/inbox/conversations/", 200, {"success": True, "data": {"messageId": "m_out_2"}})
    monkeypatch.setattr(BOT, "CHIEDI", lambda s, u: {"azione": "rispondi", "testo": "Ti ho segnato!",
                                                     "visita": "2026-12-16 14:00", "nome_cliente": "Luca"})
    ZE.elabora(conn, _msg("anche io domani alle 14", "a5", conv="conv_2"))
    t = _inviati(h)[-1]
    assert len(_agenda(conn)) == 1 and "segnato" not in t.lower() and "sono pieno" in t and "domani alle" in t
    for quando, frase in (("2026-12-16 22:00", "chiusi"), ("2027-01-20 10:00", "2 settimane"), ("2026-12-14 10:00", "passata")):
        monkeypatch.setattr(BOT, "CHIEDI", lambda s, u, q=quando: {"azione": "rispondi", "testo": "Ti ho segnato!",
                                                                   "visita": q, "nome_cliente": "Luca"})
        ZE.elabora(conn, _msg("e allora " + quando[-5:], "a6" + frase[:3], conv="conv_2"))
        assert frase in _inviati(h)[-1] and len(_agenda(conn)) == 1
    # senza nome non segna e lo chiede
    monkeypatch.setattr(BOT, "CHIEDI", lambda s, u: {"azione": "rispondi", "testo": "Ok!", "visita": "2026-12-18 11:00"})
    ev = _msg("venerdì alle 11", "a7", conv="conv_3")
    ev["message"]["sender"] = {"id": "u3"}
    ev["conversation"]["participantName"] = ""
    ZE.elabora(conn, ev)
    assert "nome" in _inviati(h)[-1] and len(_agenda(conn)) == 1


def test_dopo_una_domanda_passata_continua_a_rispondere(acceso, h, monkeypatch):
    conn = acceso
    _arriva(conn, h, "Mercedes classe c 2010 180k km dammi il preventivo", "a8", monkeypatch,
            {"azione": "passa", "testo": "", "per_il_titolare": "Preventivo tagliando Mercedes"})
    assert _inviati(h)[-1].endswith(BOT.ATTESA_FRASE)
    _arriva(conn, h, "Ok segnami per domani voglio vedere un po' tutte le macchine domani alle 14", "a9", monkeypatch,
            {"azione": "rispondi", "testo": "Ti ho segnato per domani alle 14:00!", "visita": "2026-12-16 14:00",
             "nome_cliente": "Ahmed"})
    assert len(_inviati(h)) == 2 and len(_agenda(conn)) == 1
    # una seconda domanda per il titolare non si perde: si aggiunge alla richiesta aperta
    _arriva(conn, h, "e mi fate uno sconto?", "a10", monkeypatch, {"azione": "passa", "testo": "", "per_il_titolare": "Chiede uno sconto"})
    r = conn.execute("SELECT domanda FROM studio_bot_richieste WHERE dealer_id=1 AND tipo='domanda' AND stato='aperta'").fetchall()
    assert len(r) == 1 and "sconto" in r[0]["domanda"] and "Mercedes" in r[0]["domanda"]


def test_tempi_nel_log_e_raggruppamento_corto(acceso, h, monkeypatch, caplog):
    assert BOT.ATTESA_S <= 4
    with caplog.at_level(logging.WARNING, logger="studio"):
        _arriva(acceso, h, "Ciao, siete aperti sabato?", "a11", monkeypatch, {"azione": "rispondi", "testo": "Sì, dalle 9 alle 18."})
    righe = [r.getMessage() for r in caplog.records if r.getMessage().startswith("BOT risposto")]
    assert righe and "secondi=" in righe[-1] and "modello=" in righe[-1] and "Ciao" not in righe[-1]


def test_una_sola_chiamata_se_thinking_disabled_rifiutato(monkeypatch):
    from dealfinder.ai import client as ai
    chiamate = []

    class R:
        content = [type("B", (), {"type": "text", "text": '{"azione": "niente"}'})()]

    def crea(**kw):
        chiamate.append(kw)
        if kw.get("thinking", {}).get("type") == "disabled":
            raise RuntimeError('400 "thinking.type.disabled" is not supported for this model')
        return R()
    monkeypatch.setattr(BOT, "CHIEDI", None)
    monkeypatch.setattr(ai, "crea", crea)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setenv("STUDIO_BOT_MODEL", "modello-finto")
    BOT._ADATTIVO.discard("modello-finto")
    assert BOT._chiedi("s", "u") == {"azione": "niente"} and len(chiamate) == 2
    assert BOT._chiedi("s", "u") == {"azione": "niente"} and len(chiamate) == 3          # la seconda volta: una chiamata
    assert chiamate[-1]["thinking"] == {"type": "adaptive"} and chiamate[-1]["timeout"] == BOT.MODELLO_TIMEOUT_S
    assert chiamate[-1]["max_tokens"] >= 1500


def test_messaggio_durante_il_giro_si_rilegge(monkeypatch):
    giri = []
    monkeypatch.setattr(BOT, "SINCRONO", False)
    monkeypatch.setattr(BOT, "DORMI", lambda s: None)

    class Conn:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    monkeypatch.setattr(BOT, "CONNETTI", lambda: Conn())
    import threading
    fatto = threading.Event()

    def rispondi(conn, did, cid, nome=""):
        giri.append(cid)
        if len(giri) == 1:
            BOT.nuovo_messaggio(9, 99)                  # arriva un messaggio mentre si risponde
        else:
            fatto.set()
    monkeypatch.setattr(BOT, "rispondi", rispondi)
    BOT.nuovo_messaggio(9, 99)
    assert fatto.wait(5) and len(giri) == 2
