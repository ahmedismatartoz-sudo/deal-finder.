"""01/01: Jarvis racconta cosa è successo quando il titolare rientra. Postgres vero dei test, Claude finto."""
from datetime import timedelta

import pytest

from dealfinder.web import studio_dati as D
from dealfinder.web import studio_ritorno as R
from dealfinder.web import studio_squadra as SQ


@pytest.fixture
def db():
    from tests import pg_vero
    d = pg_vero.nuovo_db("ritorno_prova")
    if d is None:
        pytest.skip("niente Postgres")
    d.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
    d.execute("CREATE TABLE dealer_sessions (id BIGSERIAL PRIMARY KEY, dealer_id BIGINT, method TEXT, last_seen_at TIMESTAMPTZ, revoked_at TIMESTAMPTZ)")
    d.execute("INSERT INTO dealers (name) VALUES ('Prova'), ('Altro')")
    pg_vero.migra_studio(d)
    d.execute("INSERT INTO studio_persone (dealer_id, nome, ruolo) VALUES (1,'Beppe','meccanico')")
    d.execute("INSERT INTO studio_ritorno (dealer_id, detto_il) VALUES (1, now() - interval '5 hours')")
    return d


BEPPE = {"id": 1, "persona": {"id": 1, "nome": "Beppe", "ruolo": "meccanico", "puo": []}}


class Claude:
    def __init__(self, **out):
        self.out, self.visti = out, []

    def __call__(self, conn, dati):
        self.visti.append(dati)
        if self.out.get("rotto"):
            raise RuntimeError("529")
        return self.out


def test_racconta_i_fatti_una_volta_sola(db):
    cli = db.execute("INSERT INTO studio_clienti (dealer_id, nome) VALUES (1,'Giulia Neri') RETURNING id").fetchone()["id"]
    v = db.execute("INSERT INTO studio_veicoli (dealer_id, cliente_id, marca, modello) VALUES (1,%s,'Opel','Corsa') RETURNING id", (cli,)).fetchone()["id"]
    db.execute("INSERT INTO studio_lavori (dealer_id, numero, cliente_id, veicolo_id, descrizione, stato) VALUES (1,4,%s,%s,'Tagliando','pronto')", (cli, v))
    SQ.messaggio_squadra(db, BEPPE, {"a": "titolare", "testo": "la Corsa è pronta alle 5"})
    db.execute("INSERT INTO studio_registro (dealer_id, strumento, riassunto) VALUES (1,'cambia_stato_lavoro','Beppe: scheda 4 pronto'), (1,'browser_fine','FATTO: analizza AUTO1 | 12 auto guardate'),"
               " (1,'cambia_prezzo','cambiato il prezzo della Golf')")
    D.avviso(db, 1, "conti", "x", "Arrivati 1.000 € da Rossi", "L'ho segnato nella 207")
    D.avviso(db, 2, "conti", "y", "Segreto dell'altro salone", "")
    c = Claude(racconto="Buongiorno capo, Beppe dice che la Corsa è pronta alle 5. Vuoi che avvisi Giulia?", si="Avvisa Giulia Neri che la Corsa è pronta alle 5")
    out = R.ritorno(db, 1, scrivi=c)
    t = " ".join(c.visti[0]["fatti"])
    assert out["si"].startswith("Avvisa Giulia") and "Beppe" in out["racconto"]
    assert "la Corsa è pronta alle 5" in t and "AUTO1" in t and "Rossi" in t and "scheda 4 = Opel Corsa di Giulia Neri, pronto" in c.visti[0]["schede"][0]
    assert "Golf" not in t and "Segreto" not in t                                  # quello che ha fatto lui e gli altri saloni non sono notizie
    assert R.ritorno(db, 1, scrivi=c) == {} and len(c.visti) == 1                   # rientrato subito: tace, e non si paga
    dopo = D.ora() + timedelta(hours=4)
    assert R.ritorno(db, 1, scrivi=c, adesso=dopo)["saluto"].startswith("Buon") and len(c.visti) == 1       # niente di nuovo: un saluto, senza Claude
    from dealfinder.web import studio_cervello_memoria as M
    assert "Corsa" in str(M.memoria(db, 1))                                          # «quale Corsa?»: sa di cosa ha parlato


def test_se_claude_non_risponde_i_fatti_restano(db):
    SQ.messaggio_squadra(db, BEPPE, {"a": "titolare", "testo": "ricambi in ritardo di due giorni"})
    assert R.ritorno(db, 1, scrivi=Claude(rotto=True)) == {}
    c = Claude(racconto="I ricambi fanno due giorni di ritardo.", si="Ordina altrove")
    assert R.ritorno(db, 1, scrivi=c) == {"racconto": "I ricambi fanno due giorni di ritardo.", "si": None}   # senza domanda niente «sì»


def test_salone_nuovo_tace_e_i_colleghi_hanno_il_coordinamento(db):
    assert R.ritorno(db, 2, scrivi=Claude(racconto="x")) == {}
    from dealfinder.web import studio_cervello as C
    from dealfinder.web import studio_cervello_prompt as P
    tok = C.UTENTE.set(BEPPE)
    try:
        assert "sei tu il filo tra i colleghi" in dict(P.sezioni_system(db, 1))["salone"]
    finally:
        C.UTENTE.reset(tok)
    assert "sei tu il filo tra i colleghi" not in str(P.sezioni_system(db, 1))


def test_resta_posto_per_la_risposta_dopo_il_ragionamento(monkeypatch):
    from types import SimpleNamespace as N
    from dealfinder.ai import client as ai
    monkeypatch.setattr(ai, "available", lambda: True)
    monkeypatch.setattr(ai, "db_usage_sink", lambda c: None)
    monkeypatch.setattr(ai, "ask_json", lambda *a, **k: N(data={"racconto": "x", "max": k["max_tokens"]}))
    assert R._claude(None, {})["max"] >= 2000
