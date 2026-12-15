"""Processi senza chiavi, 15/12 (produzione): tre servizi Render con lo stesso codice e variabili diverse. Il sito ha
tutto; il worker del tempo reale NON ha SECRET_KEY (né SEGRETI_CHIAVE_MADRE); il worker dei video ha SECRET_KEY ma le
chiavi dei Collegamenti le legge dall'archivio ogni 5 minuti. Stessa classe del difetto dei social (tests/
test_social_giro_web.py): un lavoro che gira dove le chiavi non ci sono non deve prendere né bruciare nulla.

Si prova:
1. archivio delle chiavi: un processo senza chiave madre non apre il database, non riprova ogni 5 minuti, lo dice una volta;
2. video: un processo che non può firmare i link (niente SECRET_KEY su Render) non prende i lavori, e lo dice una volta;
3. video: prima di ogni lavoro il worker rilegge l'archivio (chiave incollata un attimo prima nel sito);
4. servizi dei video: «non è attivo» solo dopo aver riletto l'archivio; nel log i NOMI che mancano, una volta, mai un valore.
Senza rete, senza database e senza chiavi vere.
"""
from __future__ import annotations

import logging
import threading
import time

import pytest

from dealfinder.web import studio_dati as D
from dealfinder.web import studio_segreti as SG
from dealfinder.web import studio_video as SV
from dealfinder.web import studio_video_servizi as SVS

SEGRETO = "sk_valore_che_non_deve_mai_uscire_123"
HEYGEN = ("HEYGEN_API_KEY", "HEYGEN_AVATAR_ID", "HEYGEN_VOICE_ID")


@pytest.fixture(autouse=True)
def pulito(monkeypatch):
    """Ogni test riparte con le righe di log "una volta sola" non ancora dette e nessun filo dell'archivio avviato."""
    monkeypatch.setattr(SG, "_STATO", {"letto": 0.0, "illeggibili": [], "kid_diverso": False})
    monkeypatch.setattr(SV, "_detto", {})
    monkeypatch.setattr(SVS, "_detto", {})
    monkeypatch.delenv("STUDIO_SOCIAL_NEL_WORKER", raising=False)
    for k in HEYGEN:
        monkeypatch.delenv(k, raising=False)


def _mai(*a, **k):
    raise AssertionError("senza la chiave non si deve toccare il database")


def _worker_tempo_reale(monkeypatch):
    """Le variabili del worker del tempo reale su Render: niente SECRET_KEY, niente chiave madre dell'archivio."""
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setenv("RENDER_SERVICE_TYPE", "worker")
    monkeypatch.setenv("DATABASE_URL", "postgresql://finto/prova")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("SEGRETI_CHIAVE_MADRE", raising=False)


class _Conn:
    """Connessione finta: registra le query, non risponde nulla."""

    def __init__(self):
        self.q = []

    def execute(self, q, a=None):
        self.q.append(q)
        return self

    def fetchone(self):
        return None

    def commit(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _Evento:
    """Evento finto: le attese tornano subito; si ferma quando qualcuno chiama set()."""

    def __init__(self):
        self.fermo = False
        self.attese = []

    def is_set(self):
        return self.fermo

    def set(self):
        self.fermo = True

    def wait(self, s=None):
        self.attese.append(s)
        return self.fermo


class _Fine:
    def __init__(self, ev):
        self.ev = ev


# ================================================================== 1. archivio delle chiavi senza chiave madre
def test_senza_chiave_madre_l_archivio_non_si_apre_e_lo_dice_una_volta(monkeypatch, caplog):
    import dealfinder.db as DB
    _worker_tempo_reale(monkeypatch)
    monkeypatch.setattr(DB, "connect", _mai)
    assert not SG.madre_presente()
    with caplog.at_level(logging.DEBUG, logger="studio"):
        esiti = [SG.applica_dal_database() for _ in range(3)]
    assert esiti == [None, None, None]
    righe = [r for r in caplog.records if "chiave madre" in r.getMessage()]
    assert len(righe) == 1                                                   # una volta sola, non ogni 5 minuti
    assert not [r for r in caplog.records if "non letti all'avvio" in r.getMessage()]


def test_senza_chiave_madre_il_giro_dei_5_minuti_non_parte(monkeypatch):
    _worker_tempo_reale(monkeypatch)
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    partiti = []
    monkeypatch.setattr(SG.threading, "Thread", lambda *a, **k: partiti.append(k) or _mai())
    SG.avvia_aggiornamento()
    assert not partiti and not SG._STATO.get("thread")


@pytest.mark.parametrize("variabile", ["SECRET_KEY", "SEGRETI_CHIAVE_MADRE"])
def test_con_la_chiave_madre_resta_tutto_come_prima(monkeypatch, variabile):
    """Il sito e il worker dei video (SECRET_KEY) o chi ha la madre dedicata: l'archivio si legge e il giro parte."""
    _worker_tempo_reale(monkeypatch)
    monkeypatch.setenv(variabile, "una-chiave-madre-di-prova-lunga-abbastanza")
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    assert SG.madre_presente()

    class Filo:
        def __init__(self, **k):
            self.k = k
            self.partito = False

        def start(self):
            self.partito = True
    monkeypatch.setattr(SG.threading, "Thread", Filo)
    SG.avvia_aggiornamento()
    filo = SG._STATO["thread"]
    assert filo.partito and filo.k["daemon"] and filo.k["name"] == "segreti"
    SG.avvia_aggiornamento()
    assert SG._STATO["thread"] is filo                                       # una volta sola per processo
    import dealfinder.db as DB
    aperte = []
    monkeypatch.setattr(DB, "connect", lambda: aperte.append(1) or _Conn())
    monkeypatch.setattr(SG, "applica", lambda conn: {"messi": 0, "illeggibili": []})
    assert SG.applica_dal_database() == {"messi": 0, "illeggibili": []} and aperte == [1]


def test_in_locale_senza_render_la_chiave_madre_c_e(monkeypatch):
    """Fuori da Render (sviluppo, test) la chiave locale basta: niente cambia per chi prova in locale."""
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("SEGRETI_CHIAVE_MADRE", raising=False)
    assert SG.madre_presente() and SV.firma_possibile()


# ================================================================== 2. video: chi non può firmare non prende i lavori
def test_senza_secret_key_il_filo_dei_video_non_prende_nulla(monkeypatch, caplog):
    """Il worker del tempo reale con STUDIO_VIDEO_WORKER acceso per sbaglio: i video restano in coda (prima, con 512 MB,
    li chiudeva in «non riuscito» e i link firmati non li poteva fare)."""
    _worker_tempo_reale(monkeypatch)
    assert not SV.firma_possibile()
    for nome in ("giro", "rifiuta_per_memoria", "pulizia", "prendi"):
        monkeypatch.setattr(SV, nome, _mai)
    ev = threading.Event()
    with caplog.at_level(logging.DEBUG, logger="studio"):
        filo = threading.Thread(target=SV.filo_worker, args=(_Fine(ev), _mai), daemon=True)
        filo.start()
        time.sleep(0.2)
        assert filo.is_alive()                 # resta vivo (il worker dei video lo farebbe ripartire ogni minuto)
        ev.set()
        filo.join(5)
    assert not filo.is_alive()
    righe = [r for r in caplog.records if "manca SECRET_KEY" in r.getMessage()]
    assert len(righe) == 1
    ev2 = _Evento()
    ev2.set()
    with caplog.at_level(logging.DEBUG, logger="studio"):
        SV.filo_worker(_Fine(ev2), _mai)       # ripartito: non lo ridice
    assert len([r for r in caplog.records if "manca SECRET_KEY" in r.getMessage()]) == 1


def test_con_secret_key_il_filo_dei_video_lavora_come_prima(monkeypatch):
    _worker_tempo_reale(monkeypatch)
    monkeypatch.setenv("SECRET_KEY", "la-chiave-del-sito-copiata-sul-worker-dei-video")
    assert SV.firma_possibile()
    ev, fatti = _Evento(), []
    monkeypatch.setattr(SV, "memoria_insufficiente", lambda: (False, None, 0.0))
    monkeypatch.setattr(SV, "pulizia", lambda conn: {"lavori": 0, "file": 0, "fermi": 0})

    def giro(connetti, **k):
        fatti.append(1)
        ev.set()
        return {"ok": True}
    monkeypatch.setattr(SV, "giro", giro)
    SV.filo_worker(_Fine(ev), lambda: _Conn())
    assert fatti == [1] and not SV._detto


def test_la_firma_del_worker_dei_video_e_quella_del_sito(monkeypatch):
    """Stessa SECRET_KEY = stessa firma: un link fatto dal worker dei video il sito lo accetta; con un'altra no."""
    monkeypatch.setenv("SECRET_KEY", "chiave-del-sito")
    scade = int(time.time()) + 3600
    del_worker = SV.firma(7, scade)
    assert SV.firma_valida(7, scade, del_worker)
    monkeypatch.setenv("SECRET_KEY", "un-altra-chiave")
    assert not SV.firma_valida(7, scade, del_worker)


# ================================================================== 3. video: chiavi rilette prima di ogni lavoro
def test_chiavi_fresche_mai_nei_test_e_mai_un_errore(monkeypatch):
    chiamate = []
    monkeypatch.setattr(SG, "applica_dal_database", lambda: chiamate.append(1) or {"messi": 1, "illeggibili": []})
    assert SV.chiavi_fresche() is False and not chiamate                     # sotto pytest non legge nulla
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    assert SV.chiavi_fresche() is True and chiamate == [1]
    SG._STATO["letto"] = time.time()                                         # appena letto: non si rilegge
    assert SV.chiavi_fresche() is False and chiamate == [1]
    assert SV.chiavi_fresche(forza=True) is True and chiamate == [1, 1]
    SG._STATO["letto"] = 0.0

    def rotto():
        raise RuntimeError("database caduto")
    monkeypatch.setattr(SG, "applica_dal_database", rotto)
    assert SV.chiavi_fresche() is False                                      # un errore qui non ferma il video


def test_il_giro_rilegge_le_chiavi_dopo_aver_preso_il_lavoro(monkeypatch):
    passi = []
    lavoro = {"id": 5, "dealer_id": 1, "tipo": "auto"}
    monkeypatch.setattr(SV, "prendi", lambda conn, s: passi.append("prendi") or lavoro)
    monkeypatch.setattr(SV, "chiavi_fresche", lambda *a, **k: passi.append("chiavi"))
    monkeypatch.setattr(SV, "esegui_lavoro", lambda connetti, r, **k: passi.append("esegui") or {"ok": True, "id": r["id"]})
    assert SV.giro(lambda: _Conn()) == {"ok": True, "id": 5}
    assert passi == ["prendi", "chiavi", "esegui"]
    passi.clear()
    monkeypatch.setattr(SV, "prendi", lambda conn, s: passi.append("prendi") and None)
    assert SV.giro(lambda: _Conn()) is None and passi == ["prendi"]          # coda vuota: l'archivio non si rilegge


# ================================================================== 4. servizi: «non è attivo» solo dopo aver riletto
def _avatar(lid=7):
    return {"id": lid, "dealer_id": 1, "tipo": "avatar", "titolo": "Presentatore", "scelte": {"servizio": "heygen"}}


def test_servizio_senza_chiavi_nel_worker_lo_dice_una_volta_con_i_soli_nomi(monkeypatch, caplog):
    """Chiave messa solo sul servizio web (o archivio che qui non si legge): il lavoro non si può fare nemmeno col
    motore nostro. Resta «non è attivo» come prima, ma il log dice UNA volta quali chiavi mancano in questo processo."""
    errori, riletture = [], []
    monkeypatch.setattr(SV, "_errore", lambda connetti, lid, msg: errori.append((lid, msg)))
    monkeypatch.setattr(SV, "chiavi_fresche", lambda *a, **k: riletture.append(k))
    monkeypatch.setenv("HEYGEN_API_KEY", SEGRETO)                            # una c'è, due no
    with caplog.at_level(logging.DEBUG, logger="studio"):
        esiti = [SVS.esegui(_mai, _avatar(7)), SVS.esegui(_mai, _avatar(8))]
    assert esiti == [{"ok": False, "errore": "HeyGen non è attivo"}] * 2
    assert errori == [(7, "HeyGen non è attivo"), (8, "HeyGen non è attivo")]
    assert len(riletture) == 2                                               # prima di dirlo si rilegge l'archivio
    righe = [r.getMessage() for r in caplog.records if "non attivo in questo processo" in r.getMessage()]
    assert len(righe) == 1
    assert "HEYGEN_AVATAR_ID" in righe[0] and "HEYGEN_VOICE_ID" in righe[0] and "HEYGEN_API_KEY" not in righe[0]
    assert SEGRETO not in caplog.text                                        # mai il valore di una chiave nei log


def test_chiave_appena_incollata_nel_sito_il_worker_la_vede_prima_di_rinunciare(monkeypatch, caplog):
    """La chiave è nell'archivio da meno di 5 minuti: il worker non l'aveva ancora. Rilegge e il lavoro parte."""
    errori = []

    def rilegge(*a, **k):
        for nome in HEYGEN:
            monkeypatch.setenv(nome, "valore-dall-archivio")
    monkeypatch.setattr(SV, "chiavi_fresche", rilegge)
    monkeypatch.setattr(SV, "_errore", lambda connetti, lid, msg: errori.append(msg))
    monkeypatch.setattr(SV, "_fase", lambda conn, lid, fase: None)

    def dati(conn, r):
        raise D.Errore("arrivato al servizio")                               # ci fermiamo qui: niente rete
    monkeypatch.setattr(SVS, "dati_lavoro", dati)
    with caplog.at_level(logging.DEBUG, logger="studio"):
        out = SVS.esegui(lambda: _Conn(), _avatar())
    assert out == {"ok": False, "errore": "arrivato al servizio"} and errori == ["arrivato al servizio"]
    assert "non attivo in questo processo" not in caplog.text and not SVS._detto


def test_servizio_non_attivo_con_il_motore_nostro_resta_il_ripiego(monkeypatch):
    """Creatomate non visibile dal worker ma il video si può montare da noi: niente errore, nota e motore interno."""
    monkeypatch.delenv("CREATOMATE_API_KEY", raising=False)
    monkeypatch.setattr(SV, "_errore", _mai)
    c = _Conn()
    r = {"id": 9, "dealer_id": 1, "tipo": "auto", "scelte": {"servizio": "creatomate"}}
    assert SVS.esegui(lambda: c, r) is None                                  # None = lo fa il motore interno
    assert "servizio" not in r["scelte"] and "non è attivo" in r["scelte"]["note"][0]
    assert any("UPDATE studio_video_lavori SET scelte" in q for q in c.q)
