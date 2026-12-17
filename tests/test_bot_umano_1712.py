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
