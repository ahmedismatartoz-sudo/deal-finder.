"""15/12 (titolare: «se sta lavorando ci deve essere la rotellina e quando finisce mi deve avvisare da solo»):
il seguito in chat dei lavori che finiscono altrove (studio_chat.segui_in_chat) e quello dei post social."""
from __future__ import annotations

import json

from dealfinder.web import studio_chat as CH
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_social as SS

from tests.test_social_giro_web import _fallito, _post_youtube, _riga  # noqa: F401
from tests.test_studio_social import (collega_tutto, connetti, db, di_giorno, rete,  # noqa: F401 (fixture)
                                      video_pronto)


class Finta:
    """Connessione finta: ricorda le UPDATE fatte."""

    def __init__(self):
        self.sql, self.commit_n = [], 0

    def execute(self, q, p=()):
        self.sql.append((q, p))
        return self

    def commit(self):
        self.commit_n += 1

    def rollback(self):
        pass


def _json(x):
    return json.loads(x.obj if hasattr(x, "obj") else x) if not isinstance(x, dict) else x


def test_passo_in_corso_non_tocca_il_messaggio():
    c = Finta()
    assert CH.segui_passo(c, 1, 2, 3, lambda conn: None) is False and not c.sql


def test_passo_con_avanzamento_cambia_solo_la_rotellina():
    c = Finta()
    assert CH.segui_passo(c, 1, 2, 3, lambda conn: "pubblicazione · carico su YouTube") is False
    q, p = c.sql[0]
    assert "extra" in q and "testo=" not in q and "finito" in q and p[1:] == (3, 1)


def test_passo_finito_scrive_l_esito_e_toglie_la_rotellina():
    c = Finta()
    assert CH.segui_passo(c, 1, 2, 3, lambda conn: ("Il video è online su YouTube.", {"link": [{"url": "https://y"}], "in_corso": "x"})) is True
    q, p = c.sql[0]
    assert p[0] == "Il video è online su YouTube." and "testo=%s" in q
    extra = p[1].obj if hasattr(p[1], "obj") else p[1]
    extra = json.loads(extra) if isinstance(extra, str) else extra      # senza psycopg D.J torna testo
    assert extra["finito"] is True and "in_corso" not in extra and extra["link"]
    assert "studio_chat SET aggiornato" in c.sql[1][0] and c.commit_n == 1


def test_passo_lettura_che_sbaglia_non_chiude_e_non_solleva():
    def rotto(conn):
        raise RuntimeError("boom")
    assert CH.segui_passo(Finta(), 1, 2, 3, rotto) is False


def test_fuori_dalla_chat_non_segue():
    assert CH.segui_in_chat("pubblico il video", lambda c: None) is None


def test_in_chat_il_messaggio_nasce_dopo_la_risposta():
    att = {"did": 1, "chat_id": 9, "dopo": []}
    tok = CH.ATTUALE.set(att)
    try:
        assert CH.segui_in_chat("pubblico il video su YouTube", lambda c: None) is True
    finally:
        CH.ATTUALE.reset(tok)
    assert len(att["dopo"]) == 1                    # parte solo quando la risposta di Jarvis è salvata (_parti_seguiti)


def test_post_in_coda_e_in_pubblicazione_restano_in_corso(db, rete):
    p = _post_youtube(db)
    r = SS.leggi_post_per_chat(db, 1, p["id"])
    assert isinstance(r, str) and "YouTube" in r
    db.execute("UPDATE studio_social_post SET stato='in_pubblicazione' WHERE id=%s", (p["id"],))
    assert isinstance(SS.leggi_post_per_chat(db, 1, p["id"]), str)


def test_post_pubblicato_dice_online_privato_e_il_link(db, rete):
    p = _post_youtube(db)
    db.execute("UPDATE studio_social_post SET stato='pubblicato', esiti=%s WHERE id=%s",
               (D.J({"youtube": {"stato": "pubblicato", "profilo": "x", "url": "https://www.youtube.com/shorts/abc", "privato": True}}), p["id"]))
    testo, extra = SS.leggi_post_per_chat(db, 1, p["id"])
    assert "è online su YouTube" in testo and "privato" in testo
    assert extra["link"][0]["url"] == "https://www.youtube.com/shorts/abc"


def test_post_fallito_dice_dove_e_perche(db, rete):
    p = _post_youtube(db)
    db.execute("UPDATE studio_social_post SET stato='errore', esiti=%s WHERE id=%s",
               (D.J({"youtube": {"stato": "errore", "errore": "YouTube non ha accettato il video"}}), p["id"]))
    testo, extra = SS.leggi_post_per_chat(db, 1, p["id"])
    assert "non è uscito su YouTube" in testo and "non ha accettato" in testo and not extra


def test_post_di_un_altro_salone_o_sparito_chiude(db, rete):
    p = _post_youtube(db)
    testo, _e = SS.leggi_post_per_chat(db, 999, p["id"])
    assert "non c'è più" in testo


def test_tramite_zernio_non_si_dice_piu_privato(db, rete, monkeypatch):
    """15/12: YouTube collegato tramite Zernio (app già approvata) esce pubblico: niente «esce come privato»."""
    collega_tutto(db)
    monkeypatch.delenv("YOUTUBE_APPROVATA", raising=False)
    assert SS.esce_privato(db, 1, "youtube") is True                 # con la nostra app non approvata: privato
    monkeypatch.setattr(SS._zernio(), "e_zernio", lambda tok: True)
    assert SS.esce_privato(db, 1, "youtube") is False
    monkeypatch.setenv("YOUTUBE_APPROVATA", "1")
    monkeypatch.setattr(SS._zernio(), "e_zernio", lambda tok: False)
    assert SS.esce_privato(db, 1, "youtube") is False
