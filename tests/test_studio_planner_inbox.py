"""14/12: calendario dei social (planner), inbox unica, stato dei video in tempo reale (Postgres vero, niente rete)."""
from __future__ import annotations

import json
from datetime import timedelta

import pytest

from dealfinder.web import studio_bot as BOT
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_inbox as IB
from dealfinder.web import studio_planner as PL
from dealfinder.web import studio_video as SV
from tests.test_studio_zernio_bot import LUN, _collega, _msg, conn, h, pronto  # noqa: F401 (fixture)
from dealfinder.web import studio_zernio as ZE


@pytest.fixture
def social(conn, h, pronto, monkeypatch):
    monkeypatch.setattr(D, "ora", lambda: LUN)
    for t in ("studio_social_post", "studio_planner", "studio_video_file", "studio_video_lavori"):
        conn.execute(f"DELETE FROM {t}")
    return conn


def _post(conn, quando, stato="programmato", reti=("instagram",)):
    return conn.execute("INSERT INTO studio_social_post (dealer_id, titolo, didascalia, reti, quando, stato) VALUES "
                        "(1, 'Golf', 'Golf 2019', %s, %s, %s) RETURNING id", (list(reti), quando, stato)).fetchone()["id"]


def test_calendario_e_sposta(social):
    pid = _post(social, LUN + timedelta(days=1, hours=2))                     # martedì 12:00
    fatto = _post(social, LUN - timedelta(days=2), "pubblicato")
    d = PL.pagina(social, 1, {"da": "2026-12-01", "a": "2026-12-31"})
    giorni = {p["id"]: (p["giorno"], p["ora"], p["spostabile"]) for p in d["post"]}
    assert giorni[pid] == ("2026-12-15", "12:00", True) and giorni[fatto][2] is False
    assert d["conta"] == {"programmato": 1, "pubblicato": 1} and d["prossimo_libero"]
    out = PL.sposta(social, 1, {"id": pid, "quando": "2026-12-17T19:00"})
    assert out["post"]["quando"].startswith("2026-12-17T19:00")
    with pytest.raises(D.Errore, match="22 e le 8"):
        PL.sposta(social, 1, {"id": pid, "quando": "2026-12-17T23:30"})
    assert PL.sposta(social, 1, {"id": pid, "quando": "2026-12-17T23:30", "notte": True})["ok"]
    with pytest.raises(D.Errore, match="futuro"):
        PL.sposta(social, 1, {"id": pid, "quando": "2026-12-10T12:00"})
    with pytest.raises(D.Errore, match="non si sposta"):
        PL.sposta(social, 1, {"id": fatto, "quando": "2026-12-20T12:00"})
    # un post non riuscito spostato torna programmato (riprova)
    err = _post(social, LUN + timedelta(hours=1), "errore")
    assert PL.sposta(social, 1, {"id": err, "quando": "2026-12-18T12:30"})["post"]["stato"] == "programmato"
    with pytest.raises(D.Errore):
        PL.sposta(social, 2, {"id": pid, "quando": "2026-12-18T12:30"})            # di un altro salone: no


def test_orari_fissi_e_coda(social):
    assert PL.orari(social, 1)[1] == ["12:30", "19:00"]
    PL.salva_orari(social, 1, {"slot": {"1": ["12:30"], "2": ["12:30"], "3": [], "4": [], "5": [], "6": [], "7": []}})
    q = PL.prossimo_libero(social, 1)
    assert q.isoformat().startswith("2026-12-14T12:30")
    _post(social, q)                                                          # occupato: si passa al prossimo
    assert PL.prossimo_libero(social, 1).isoformat().startswith("2026-12-15T12:30")
    with pytest.raises(D.Errore, match="22 e le 8"):
        PL.salva_orari(social, 1, {"slot": {"1": ["23:00"]}})
    assert "prossimo orario libero" in PL.t_calendario(social, {"id": 1}, {"giorni": 7})["frase"]


def test_inbox(social, h, monkeypatch):
    _collega(social, h)
    ZE.elabora(social, _msg("Ciao, la Golf è disponibile?", "i1"))
    ZE.elabora(social, _msg("Accettate permuta?", "i2", conv="conv_2"))
    d = IB.elenco(social, 1, {})
    assert len(d["conversazioni"]) == 2 and d["conta"]["non_letti"] == 2 and d["conta"]["da_rispondere"] == 2
    assert d["canali"] == ["Instagram"]
    cid = d["conversazioni"][0]["id"]
    c = IB.apri(social, 1, {"id": cid})
    assert c["messaggi"][-1]["chi"] == "cliente" and c["puo_rispondere"] and c["canale"] == "Instagram"
    assert IB.elenco(social, 1, {})["conta"]["non_letti"] == 1                 # aperta = letta
    out = IB.rispondi(social, 1, {"id": cid, "testo": "Sì, è disponibile: passi sabato?"})
    assert out["ok"] and out["manuale"]
    inviato = [json.loads(x[3]) for x in h.di("POST", "/inbox/conversations/")][-1]
    assert inviato["message"] == "Sì, è disponibile: passi sabato?"
    c = IB.apri(social, 1, {"id": cid})
    assert c["manuale"] and c["messaggi"][-1]["chi"] == "tu"
    assert IB.elenco(social, 1, {"filtro": "tu"})["conversazioni"][0]["id"] == cid
    assert IB.elenco(social, 1, {"filtro": "da_rispondere"})["conta"]["da_rispondere"] == 1
    assert len(IB.elenco(social, 1, {"q": "permuta"})["conversazioni"]) == 1
    with pytest.raises(D.Errore):
        IB.rispondi(social, 1, {"id": cid, "testo": "  "})
    with pytest.raises(D.Errore):
        IB.apri(social, 2, {"id": cid})                                        # di un altro salone: no
    assert IB.manuale(social, 1, {"id": cid, "manuale": False})["manuale"] is False


def test_video_tempo_reale(social, pronto):
    a = social.execute("INSERT INTO studio_video_lavori (dealer_id, tipo, stato, titolo, richiesta, scelte, auto_id, creato) VALUES "
                       "(1, 'auto', 'in_coda', 'Golf', 'reel', '{\"formati\": [\"9:16\"]}', %s, now() - interval '10 minutes') RETURNING id",
                       (pronto,)).fetchone()["id"]
    b = social.execute("INSERT INTO studio_video_lavori (dealer_id, tipo, stato, titolo, fase, iniziato) VALUES "
                       "(1, 'auto', 'in_corso', 'Panda', 'montaggio 9:16', now() - interval '2 minutes') RETURNING id").fetchone()["id"]
    social.commit()
    d = SV.lavori(social, 1, {})
    lv = {x["id"]: x for x in d["lavori"]}
    assert lv[a]["posizione"] == 1 and lv[a]["avanzamento"] == 0
    assert lv[b]["avanzamento"] == 55 and lv[b]["da_min"] is not None
    assert d["server"]["ok"] is False                                           # in coda da 10 minuti: in ritardo
    with pytest.raises(D.Errore, match="già in preparazione"):
        SV.rifai(social, 1, {"id": a})
    social.execute("UPDATE studio_video_lavori SET stato='errore' WHERE id=%s", (a,))
    social.commit()
    with pytest.raises(D.Errore, match="foto"):              # rifatto con la stessa auto: i controlli di sempre
        SV.rifai(social, 1, {"id": a})
