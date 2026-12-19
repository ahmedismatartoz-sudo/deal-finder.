"""17/12: il bot risponde anche di notte (niente «ti rispondiamo domattina dalle 9»), si dichiara IA con una firma corta
in fondo al primo messaggio (non «Ciao! Sono l'assistente virtuale…»), e se il cliente conferma l'orario già suo non
gli dice «a quell'ora non ho posto»."""
from __future__ import annotations

from datetime import datetime

import pytest

from dealfinder.web import studio_bot as BOT
from dealfinder.web import studio_dati as D
from tests.test_studio_zernio_bot import _arriva, _collega, _inviati, conn, h  # noqa: F401

NOTTE = datetime(2026, 12, 15, 22, 16, tzinfo=D.ROMA)


@pytest.fixture
def nuovo(conn, h, monkeypatch):
    monkeypatch.setattr(BOT, "VECCHIO", False)
    monkeypatch.setattr(D, "ora", lambda: NOTTE)
    _collega(conn, h)
    BOT.imposta(conn, 1, True)
    return conn


def test_di_notte_risponde_davvero_con_firma_in_fondo(nuovo, h, monkeypatch):
    _arriva(nuovo, h, "Ciao possiamo fissare un appuntamento", "n1", monkeypatch,
            {"azione": "rispondi", "testo": "Certo, che giorno ti va?"})
    t = _inviati(h)[-1]
    assert "domattina" not in t and t.startswith("Certo, che giorno ti va?") and "assistente AI" in t
    assert "Sono l'assistente" not in t


def test_conferma_del_suo_orario(nuovo, h, monkeypatch):
    _arriva(nuovo, h, "segnami domani alle 14, sono Ahmed", "n2", monkeypatch,
            {"azione": "rispondi", "testo": "Fatto, ci vediamo domani alle 14.", "visita": "2026-12-16 14:00",
             "nome_cliente": "Ahmed"})
    _arriva(nuovo, h, "Ok e quindi sono fissato", "n3", monkeypatch,
            {"azione": "rispondi", "testo": "Sì, ti aspetto domani alle 14.", "visita": "2026-12-16 14:00",
             "nome_cliente": "Ahmed"})
    t = _inviati(h)[-1]
    assert "non ho posto" not in t and "pieno" not in t and "ti aspetto" in t and "assistente AI" not in t


def test_non_dice_occupato_se_agenda_libera(nuovo, h, monkeypatch):
    monkeypatch.setattr(D, "ora", lambda: datetime(2026, 12, 17, 22, 25, tzinfo=D.ROMA))
    _arriva(nuovo, h, "Per le 15?", "n4", monkeypatch,
            {"azione": "rispondi", "testo": "Alle 15 non ho posto domani. Ti va alle 14:00 o alle 14:15?",
             "nome_cliente": "Ahmed"})
    t = _inviati(h)[-1]
    ag = nuovo.execute("SELECT * FROM studio_agenda WHERE dealer_id=1").fetchall()
    assert "non ho posto" not in t and "domani alle 15" in t and len(ag) == 1
    assert ag[0]["inizio"].astimezone(D.ROMA).strftime("%d/%m %H:%M") == "18/12 15:00"


def test_orario_chiesto():
    a = datetime(2026, 12, 17, 22, 25, tzinfo=D.ROMA)
    assert BOT._orario_chiesto("Per le 15?", "Alle 15 non ho posto domani", a) == "2026-12-18 15:00"
    assert BOT._orario_chiesto("venerdì alle 10:30", "", a) == "2026-12-18 10:30"
    assert BOT._orario_chiesto("ok", "", a) is None


def test_non_ripete_l_attesa():
    prima = ["Verifico subito con il titolare e ti rispondo a breve."]
    t = BOT.non_ripetere("Capisco. Lo verifico con il titolare e ti rispondo a breve.", prima, {"telefono": "02 1234567"})
    assert "02 1234567" in t
    assert BOT.non_ripetere("Sì, è disponibile. Vuoi passare?", prima, {}) == "Sì, è disponibile. Vuoi passare?"


def test_toglie_solo_la_frase_con_cifre_non_vere():
    t = BOT.togli_numeri_non_veri("La cinghia costa più o meno 450-900 €. Il turbo sui 2.700 €. Vuoi portarla?", {450, 900})
    assert t == "La cinghia costa più o meno 450-900 €. Vuoi portarla?"


def test_bozza_preventivo_officina_dal_listino():
    from dealfinder.web import studio_bot_sapere as SB
    b = SB.bozza_preventivo("Tagliando Mercedes Classe C 2018", "Ismail Ahmed")
    assert b.startswith("Ciao Ismail!") and "300-550 €" in b
    assert SB.stima("dischi e pastiglie Fiat Panda")["da"] == 200
    assert SB.bozza_preventivo("rumore strano non so") is None


def test_prezzi_del_salone(conn):  # noqa: F811
    u = {"id": 1}
    out = BOT.t_prezzi(conn, u, {"azione": "aggiungi", "voci": [{"lavoro": "Tagliando", "da": 250},
                                                                  {"lavoro": "Tagliando", "da": 380, "auto": "Mercedes"}]})
    assert len(out["prezzi"]) == 2 and out["prezzi"][0]["a"] == 250
    BOT.t_prezzi(conn, u, {"azione": "aggiungi", "voci": [{"lavoro": "tagliando", "da": 270}]})   # aggiorna, non duplica
    l = BOT.prezzi(conn, 1)
    assert len(l) == 2 and {v["da"] for v in l} == {270, 380}
    assert BOT._nei_prezzi(l, "tagliando Golf 2016")
    from dealfinder.web import studio_collegamenti as SC
    assert SC._stato_salone(conn, 1)["prezzi"][0] is True


def test_amico_su_whatsapp_passa_al_titolare(nuovo, h, monkeypatch):
    _arriva(nuovo, h, "oh bro stasera usciamo?", "p1", monkeypatch,
            {"azione": "personale", "testo": "Scusami, ti passo il titolare 🙂"})
    assert _inviati(h)[-1].startswith("Scusami, ti passo il titolare")
    assert nuovo.execute("SELECT bool_and(manuale) AS m FROM studio_connect_chat WHERE dealer_id=1").fetchone()["m"]


def test_jarvis_ferma_e_riprende_un_cliente(nuovo, h, monkeypatch):
    _arriva(nuovo, h, "è disponibile la Golf?", "p2", monkeypatch, {"azione": "rispondi", "testo": "Sì, vuoi vederla?"})
    nuovo.execute("UPDATE studio_connect_chat SET nome='Marco Rossi' WHERE dealer_id=1")
    nuovo.commit()
    assert "non rispondo più" in BOT.t_chat_cliente(nuovo, {"id": 1}, {"cliente": "marco"})["frase"]
    assert nuovo.execute("SELECT manuale FROM studio_connect_chat WHERE dealer_id=1").fetchone()["manuale"]
    BOT.t_chat_cliente(nuovo, {"id": 1}, {"cliente": "Marco", "azione": "riprendi"})
    assert not nuovo.execute("SELECT manuale FROM studio_connect_chat WHERE dealer_id=1").fetchone()["manuale"]
