"""Social, 15/12 (produzione): «pubblica il video su YouTube» falliva ogni volta con "manca la chiave di cifratura
della posta (POSTA_CHIAVE)". I post confermati li prendeva il worker dei video, che la chiave dei token non ce l'ha.

Si prova: il giro delle pubblicazioni parte nel SITO (mai sotto pytest, una volta per processo, un errore non lo
ferma); un processo senza la chiave non prende i post e non li brucia; un post preso lo stesso torna "programmato"
senza consumare il tentativo; i post già falliti per quel motivo ripartono una volta sola, senza toccare il resto.
Senza rete e senza chiavi vere: le finte e il Postgres dei test sono quelli di tests/test_studio_social.py.
"""
from __future__ import annotations

import asyncio
import logging
import threading
import time
from datetime import datetime

import pytest

from dealfinder.web import app as A
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_social as SS

from tests.test_studio_social import (ROMA, collega_tutto, connetti, db, di_giorno, rete,  # noqa: F401 (fixture)
                                      video_pronto)

FRASE = "manca la chiave di cifratura della posta (POSTA_CHIAVE): chiedi all'assistenza"
MEZZOGIORNO = lambda: datetime.now(ROMA).replace(hour=12)  # noqa: E731


@pytest.fixture(autouse=True)
def pulito(monkeypatch):
    """Ogni test riparte con il filo del sito mai avviato e le righe di log "una volta sola" non ancora dette."""
    monkeypatch.setattr(SS, "_filo_sito", {})
    monkeypatch.setattr(SS, "_detto", {})


def _mai():
    raise AssertionError("senza la chiave non si deve toccare il database")


# ================================================================== 1. il filo nel sito
def test_nel_sito_non_parte_sotto_pytest_ne_senza_database(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://finto/prova")
    assert SS.avvia_nel_sito(_mai) is False and not SS._filo_sito          # PYTEST_CURRENT_TEST c'è
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert SS.avvia_nel_sito(_mai) is False and not SS._filo_sito


def test_nel_sito_parte_una_volta_gira_e_un_errore_non_lo_ferma(monkeypatch, rete):
    monkeypatch.setenv("DATABASE_URL", "postgresql://finto/prova")
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.setattr(SS, "ATTESA_AVVIO_S", 0)
    monkeypatch.setattr(SS, "GIRO_S", 0.01)
    giri, riprese, tre = [], [], threading.Event()
    finta = object()

    def giro(c, *a, **k):
        giri.append(c)
        if len(giri) == 1:
            raise RuntimeError("database caduto")                          # non deve far cadere né il filo né il sito
        if len(giri) >= 3:
            tre.set()
        return {"presi": 0, "pubblicati": 0, "statistiche": 0}
    monkeypatch.setattr(SS, "giro_pubblicazioni", giro)
    monkeypatch.setattr(SS, "riprendi_senza_chiave", lambda c: riprese.append(c) or 0)
    assert SS.avvia_nel_sito(finta) is True
    filo = SS._filo_sito["t"]
    try:
        assert SS.avvia_nel_sito(finta) is False                           # una volta sola per processo
        assert tre.wait(5) and filo.is_alive() and filo.daemon
    finally:
        SS._filo_sito["ev"].set()
        filo.join(5)
    assert not filo.is_alive() and giri[0] is finta and riprese == [finta]  # la ripresa: una volta sola


def test_il_filo_del_sito_non_solleva_se_anche_la_ripresa_sbaglia(monkeypatch, rete):
    monkeypatch.setattr(SS, "ATTESA_AVVIO_S", 0)
    monkeypatch.setattr(SS, "GIRO_S", 0.01)
    ev, giri = threading.Event(), []

    def rotto(c):
        raise RuntimeError("tabella che non c'è")

    def giro(c, *a, **k):
        giri.append(1)
        if len(giri) >= 2:
            ev.set()
        return {"presi": 3, "pubblicati": 3, "statistiche": 0}             # coda piena: si riparte subito
    monkeypatch.setattr(SS, "riprendi_senza_chiave", rotto)
    monkeypatch.setattr(SS, "giro_pubblicazioni", giro)
    SS._giro_sito(ev, object())                                            # torna da solo, senza eccezioni
    assert len(giri) == 2


def test_il_sito_avvia_il_giro_social_alla_partenza(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)                      # niente fili veri del sito
    chiamate = []
    monkeypatch.setattr(SS, "avvia_nel_sito", lambda *a: chiamate.append(a) or False)

    async def parti():
        async with A._lifespan(A.app):
            pass
    asyncio.run(parti())
    assert chiamate == [()]

    def rotto(*a):
        raise RuntimeError("no")
    monkeypatch.setattr(SS, "avvia_nel_sito", rotto)
    asyncio.run(parti())                                                   # un errore qui non ferma l'avvio del sito


# ================================================================== 2. senza la chiave non si prende nulla
@pytest.mark.parametrize("chiave", [None, "", "corta-15-carat."])
def test_giro_senza_chiave_non_prende_nulla_e_lo_dice_una_volta(monkeypatch, caplog, chiave):
    if chiave is None:
        monkeypatch.delenv("POSTA_CHIAVE", raising=False)
    else:
        monkeypatch.setenv("POSTA_CHIAVE", chiave)
    assert not SS.chiave_presente()
    with caplog.at_level(logging.INFO, logger="studio"):
        esiti = [SS.giro_pubblicazioni(_mai) for _ in range(3)]
    assert all(e["presi"] == 0 and e["pubblicati"] == 0 and e["senza_chiave"] for e in esiti)
    righe = [r for r in caplog.records if "manca la chiave" in r.getMessage()]
    assert len(righe) == 1 and righe[0].levelno == logging.INFO
    assert not chiave or chiave not in caplog.text                         # mai il valore della chiave nei log


def test_il_filo_del_worker_video_senza_chiave_gira_a_vuoto(monkeypatch):
    from dealfinder.web import studio_video as SV
    monkeypatch.delenv("POSTA_CHIAVE", raising=False)
    monkeypatch.setenv("STUDIO_SOCIAL_NEL_WORKER", "1")          # riacceso apposta: senza chiave gira a vuoto
    ev = threading.Event()
    filo = threading.Thread(target=SV._filo_social, args=(ev, _mai), daemon=True)
    filo.start()
    time.sleep(0.2)
    ev.set()
    filo.join(5)
    assert not filo.is_alive() and SS._detto.get("giro")


def test_nel_worker_video_il_giro_social_e_spento(monkeypatch):
    """15/12: i post li pubblica solo il sito; il filo social del worker torna subito senza toccare il database."""
    from dealfinder.web import studio_video as SV
    monkeypatch.delenv("STUDIO_SOCIAL_NEL_WORKER", raising=False)
    monkeypatch.setenv("POSTA_CHIAVE", "x" * 32)
    SV._filo_social(threading.Event(), _mai)                     # _mai solleva se qualcuno apre una connessione


def _post_youtube(db, reti=("youtube",)):
    video_pronto(db)
    collega_tutto(db)
    args, _r, _m = SS.prepara_post(db, 1, {"reti": list(reti)})
    aid = db.execute("INSERT INTO studio_azioni (dealer_id, strumento, argomenti, riassunto) VALUES (1, 'pubblica_social', %s, 'x') "
                     "RETURNING id", (D.J(args),)).fetchone()["id"]
    SS.conferma_post(db, 1, dict(args, azione_id=aid))
    return db.execute("SELECT * FROM studio_social_post ORDER BY id DESC LIMIT 1").fetchone()


def _riga(db, pid):
    return db.execute("SELECT * FROM studio_social_post WHERE id=%s", (pid,)).fetchone()


def test_il_worker_senza_chiave_lascia_il_post_al_sito(db, rete, monkeypatch):
    p = _post_youtube(db)
    chiave = SS.os.environ["POSTA_CHIAVE"]
    monkeypatch.delenv("POSTA_CHIAVE")                                     # il worker dei video
    for _ in range(4):                                                     # più di 3 giri: nessun tentativo bruciato
        assert SS.giro_pubblicazioni(connetti(db), MEZZOGIORNO())["presi"] == 0
    r = _riga(db, p["id"])
    assert r["stato"] == "programmato" and r["tentativi"] == 0 and r["esiti"]["youtube"]["stato"] == "programmato"
    assert not rete.trova("uploadType=resumable")
    monkeypatch.setenv("POSTA_CHIAVE", chiave)                             # il sito
    assert SS.giro_pubblicazioni(connetti(db), MEZZOGIORNO())["pubblicati"] == 1
    r = _riga(db, p["id"])
    assert r["stato"] == "pubblicato" and r["esiti"]["youtube"]["url"] == "https://www.youtube.com/shorts/YT123"


# ================================================================== 3. preso lo stesso: torna programmato
def test_pubblica_post_senza_chiave_non_segna_errore_e_non_consuma_il_tentativo(db, rete, monkeypatch):
    p = _post_youtube(db)
    profilo = p["esiti"]["youtube"]["profilo"]
    preso = dict(db.execute(SS.PRENDI_SQL, (3,)).fetchone())               # come un processo vecchio, senza la chiave
    assert preso["stato"] == "in_pubblicazione" and preso["tentativi"] == 1
    chiave = SS.os.environ["POSTA_CHIAVE"]
    monkeypatch.delenv("POSTA_CHIAVE")
    out = SS.pubblica_post(connetti(db), preso, MEZZOGIORNO())
    assert out == {"ok": False, "senza_chiave": True}
    r = _riga(db, p["id"])
    assert r["stato"] == "programmato" and r["tentativi"] == 0
    assert {k: v for k, v in r["esiti"]["youtube"].items() if k != "prezzi"} == {"profilo": profilo, "stato": "programmato"}        # niente errore per la rete
    assert not rete.trova("uploadType=resumable")
    assert SS._controllo_social(db, 1, MEZZOGIORNO()) == 0                 # e nessun avviso "non è uscito" al titolare
    monkeypatch.setenv("POSTA_CHIAVE", chiave)
    assert SS.giro_pubblicazioni(connetti(db), MEZZOGIORNO())["pubblicati"] == 1
    assert _riga(db, p["id"])["stato"] == "pubblicato" and len(rete.trova("uploadType=resumable")) == 1


def test_con_la_chiave_un_token_illeggibile_resta_un_errore_del_post(db, rete):
    """La difesa vale solo per la chiave che manca: gli altri errori si comportano come prima."""
    p = _post_youtube(db)
    db.execute("UPDATE studio_social_account SET stato='errore' WHERE dealer_id=1 AND rete='youtube'")
    SS.giro_pubblicazioni(connetti(db), MEZZOGIORNO())
    r = _riga(db, p["id"])
    assert r["stato"] == "errore" and "ricollegato" in r["esiti"]["youtube"]["errore"] and r["tentativi"] == 1


# ================================================================== 4. i post già falliti per la chiave
def _fallito(db, pid, errori: dict, quando="now()"):
    r = _riga(db, pid)
    esiti = dict(r["esiti"])
    for rete_, e in errori.items():
        esiti[rete_] = e if isinstance(e, dict) else {"stato": "errore", "errore": e}
    db.execute(f"UPDATE studio_social_post SET stato='errore', tentativi=1, avvisato=true, esiti=%s, confermato_il={quando} "
               "WHERE id=%s", (D.J(esiti), pid))


def test_ripresa_dei_post_falliti_per_la_chiave_una_volta_sola(db, rete):
    p = _post_youtube(db)
    profilo = p["esiti"]["youtube"]["profilo"]
    _fallito(db, p["id"], {"youtube": FRASE})
    assert SS.giro_pubblicazioni(connetti(db), MEZZOGIORNO())["presi"] == 0             # in errore: da solo non riparte
    assert SS.riprendi_senza_chiave(connetti(db)) == 1
    r = _riga(db, p["id"])
    assert r["stato"] == "programmato" and r["tentativi"] == 0 and not r["avvisato"]
    assert {k: v for k, v in r["esiti"]["youtube"].items() if k != "prezzi"} == {"profilo": profilo, "stato": "programmato"}
    assert SS.riprendi_senza_chiave(connetti(db)) == 0                                  # una volta sola
    assert SS.giro_pubblicazioni(connetti(db), MEZZOGIORNO())["pubblicati"] == 1
    assert _riga(db, p["id"])["stato"] == "pubblicato" and len(rete.trova("uploadType=resumable")) == 1
    assert SS.riprendi_senza_chiave(connetti(db)) == 0


@pytest.mark.parametrize("caso", ["altro_errore", "vecchio", "senza_azione", "senza_chiave", "profilo_non_confermato",
                                  "da_verificare"])
def test_ripresa_non_tocca_il_resto(db, rete, monkeypatch, caso):
    p = _post_youtube(db)
    errore, quando = FRASE, "now()"
    if caso == "altro_errore":
        errore = "YouTube non ha accettato il video"
    elif caso == "vecchio":
        quando = "now() - interval '25 hours'"
    elif caso == "da_verificare":
        errore = {"stato": "errore", "da_verificare": True, "errore": "Verifica il post su YouTube prima di riprovare."}
    _fallito(db, p["id"], {"youtube": errore}, quando)
    if caso == "senza_azione":
        db.execute("UPDATE studio_social_post SET azione_id=NULL WHERE id=%s", (p["id"],))
    elif caso == "profilo_non_confermato":
        db.execute("UPDATE studio_azioni SET argomenti = argomenti - 'destinazioni'")
    elif caso == "senza_chiave":
        monkeypatch.delenv("POSTA_CHIAVE")
    prima = _riga(db, p["id"])
    assert SS.riprendi_senza_chiave(connetti(db) if caso != "senza_chiave" else _mai) == 0
    dopo = _riga(db, p["id"])
    assert dopo["stato"] == "errore" and dopo["esiti"] == prima["esiti"] and dopo["tentativi"] == 1
    assert not rete.trova("uploadType=resumable")


def test_ripresa_non_ripubblica_le_reti_gia_uscite_ne_tocca_gli_altri_errori(db, rete):
    p = _post_youtube(db, ("instagram", "youtube"))
    uscito = {"stato": "pubblicato", "profilo": p["esiti"]["instagram"]["profilo"], "id": "IGFATTO", "url": "https://instagram.com/p/x"}
    _fallito(db, p["id"], {"instagram": uscito, "youtube": FRASE})
    assert SS.riprendi_senza_chiave(connetti(db)) == 1
    r = _riga(db, p["id"])
    assert r["esiti"]["instagram"] == uscito and r["esiti"]["youtube"]["stato"] == "programmato"
    assert SS.giro_pubblicazioni(connetti(db), MEZZOGIORNO())["pubblicati"] == 1
    assert not rete.trova("/IG1/media") and len(rete.trova("uploadType=resumable")) == 1
    # un errore vero su una rete accanto a quello della chiave: il post resta com'è, serve di nuovo il sì
    _fallito(db, p["id"], {"instagram": "Instagram ha rifiutato il video", "youtube": FRASE})
    assert SS.riprendi_senza_chiave(connetti(db)) == 0 and _riga(db, p["id"])["stato"] == "errore"


def test_ripresa_dello_stesso_video_chiesto_piu_volte_ne_fa_uscire_uno(db, rete):
    """Il titolare ha riprovato più volte: restano più post falliti dello stesso video. Riparte solo l'ultimo."""
    primo = _post_youtube(db)
    _fallito(db, primo["id"], {"youtube": FRASE})
    args, _r, _m = SS.prepara_post(db, 1, {"reti": ["youtube"]})
    aid = db.execute("INSERT INTO studio_azioni (dealer_id, strumento, argomenti, riassunto) VALUES (1, 'pubblica_social', %s, 'x') "
                     "RETURNING id", (D.J(args),)).fetchone()["id"]
    SS.conferma_post(db, 1, dict(args, azione_id=aid))
    secondo = db.execute("SELECT * FROM studio_social_post ORDER BY id DESC LIMIT 1").fetchone()
    assert secondo["id"] != primo["id"]
    _fallito(db, secondo["id"], {"youtube": FRASE})
    assert SS.riprendi_senza_chiave(connetti(db)) == 1
    assert _riga(db, secondo["id"])["stato"] == "programmato" and _riga(db, primo["id"])["stato"] == "errore"
    SS.giro_pubblicazioni(connetti(db), MEZZOGIORNO())
    assert SS.riprendi_senza_chiave(connetti(db)) == 0                                  # il primo non esce una seconda volta
    assert len(rete.trova("uploadType=resumable")) == 1 and _riga(db, primo["id"])["stato"] == "errore"
