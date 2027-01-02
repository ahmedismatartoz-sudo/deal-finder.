"""02/01/2027: il prezzo cambiato dal salone va subito su Carmove (che lo mette su AutoScout24 e Subito), e «non era venduta» ferma Carmove.
Postgres vero dei test, dati inventati, niente rete, browser finto."""
from __future__ import annotations

import json
from contextlib import contextmanager
from datetime import timedelta
from types import SimpleNamespace

import pytest

from dealfinder.web import gestionale as G
from dealfinder.web import studio_browser as B
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_collegato as CO
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_stock as ST
from tests.test_caccia_carte import audi, db, db_q6  # noqa: F401
from tests.test_studio_collegato import PAGINA, s
from tests.test_studio_q6 import U1


@pytest.fixture
def carmove(db, monkeypatch):  # noqa: F811
    """Carmove collegato e Chrome aperto; il browser è finto: i lavori partiti finiscono in .fatti."""
    db.execute("DELETE FROM studio_impostazioni; DELETE FROM studio_avvisi")
    CO._salva(db, 1, {"carmove": True, "dal": (D.ora() - timedelta(hours=1)).isoformat()})
    x = SimpleNamespace(fatti=[], chrome="pronta", compiti={})

    def parti(conn, did, obiettivo, sito, automatico, richiesto=None, preautorizzato=False, **k):
        c = SimpleNamespace(id=f"c{len(x.fatti) + 1}", dealer_id=did, stato="in_corso", adesso_fa="Guardo l'elenco", toccato=False, cliccati=0, premuti=0, domanda=None, conferma=None, esito="", motivo="", carmove=None)
        c.finito = lambda: c.stato in ("finito", "fermato", "errore", "interrotto")
        x.fatti.append((sito, obiettivo, c))
        x.compiti[c.id] = c
        return c, "", ""

    def ferma(did, cid=None, da=""):
        x.compiti[cid].stato = "fermato"
        return {"ok": True}
    monkeypatch.setattr(B, "_parti", parti)
    monkeypatch.setattr(B, "ferma", ferma)
    monkeypatch.setattr(B, "compito", lambda cid: x.compiti.get(cid))
    monkeypatch.setattr(B, "prontezza", lambda conn, did: {"stato": x.chrome})

    @contextmanager
    def connetti():
        yield db

    def finisce(c, stato="finito", esito="Segnata venduta"):
        c.stato, c.esito = stato, esito
        CO.compito_chiuso(c, connetti)
    x.finisce = finisce
    yield x
    db.execute("DELETE FROM studio_impostazioni")


def auto(db, i):  # noqa: F811
    r = dict(db.execute("SELECT stato, prezzo, venduta_a, carmove, carmove_prezzo, venduta_il FROM gestionale_auto WHERE id=%s", (i,)).fetchone())
    for k in ("carmove", "carmove_prezzo"):
        r[k] = json.loads(r[k]) if isinstance(r[k], str) else r[k]
    return r


def avvisi(db, come):  # noqa: F811
    return db.execute("SELECT count(*) AS n FROM studio_avvisi WHERE dealer_id=1 AND urgente AND titolo ~ %s", (come,)).fetchone()["n"]


def azione(db, quale):  # noqa: F811
    db.execute("ALTER TABLE dealers ADD COLUMN IF NOT EXISTS pos_comune TEXT")
    return CO.stock_collegato(db, U1, {"azione": quale})


def vendi(db, i):  # noqa: F811
    D.vendi_auto(db, 1, {"id": i, "prezzo_vendita": 19000})
    db.execute("UPDATE gestionale_auto SET venduta_il=now() - interval '3 minutes' WHERE id=%s", (i,))
    CO.giro(db)


def test_prezzo_cambiato_va_subito_su_carmove_da_ogni_strada(carmove, db, audi):  # noqa: F811
    out = D.cambia_prezzo(db, 1, {"id": audi, "prezzo": 19000})                       # tasto e voce passano di qui
    sito, obiettivo, k = carmove.fatti[0]
    assert sito == "app.carmove.it" and "cambia il prezzo della Audi Q5" in obiettivo and "mettila a 19000 €" in obiettivo
    assert "targa GA123BC" in obiettivo and "112000 km" in obiettivo and "prima a 20000 €" in obiettivo
    assert "AutoScout24 e Subito" in obiettivo and "non toccare niente" in obiettivo and "Carmove" in C.frase_esito("cambia_prezzo", out)
    assert k.carmove == audi and auto(db, audi)["carmove_prezzo"]["stato"] == "in_corso"
    carmove.finisce(k, esito="Prezzo nuovo su AutoScout24 e Subito")
    g = auto(db, audi)
    assert g["carmove_prezzo"]["stato"] == "fatto" and g["carmove"] is None and g["stato"] == "in_vendita"
    G.aggiorna_auto(db, 1, audi, {"prezzo": 18500})                                   # dalla scheda del gestionale
    assert len(carmove.fatti) == 2 and "18500" in carmove.fatti[1][1]
    G.aggiorna_auto(db, 1, audi, {"prezzo": 18500, "colore": "nero"})                 # prezzo uguale: niente
    assert len(carmove.fatti) == 2


def test_due_cambi_vicini_vale_l_ultimo(carmove, db, audi):  # noqa: F811
    D.cambia_prezzo(db, 1, {"id": audi, "prezzo": 19000})
    D.cambia_prezzo(db, 1, {"id": audi, "prezzo": 18000})
    (_a, _b, k1), (_c, ob2, k2) = carmove.fatti
    assert k1.stato == "fermato" and "mettila a 18000 €" in ob2 and "prima a 20000 €" in ob2
    carmove.finisce(k1, esito="messa a 19000")                                         # il primo arriva tardi: non conta
    assert auto(db, audi)["carmove_prezzo"]["stato"] == "in_corso"
    carmove.finisce(k2, esito="fatto")
    assert (auto(db, audi)["carmove_prezzo"]["stato"], auto(db, audi)["carmove_prezzo"]["prezzo"]) == ("fatto", 18000)
    carmove.chrome = "chiuso"                                                          # Chrome chiuso: aspetta; ci ripensa prima che parta: niente da fare
    D.cambia_prezzo(db, 1, {"id": audi, "prezzo": 17000})
    assert auto(db, audi)["carmove_prezzo"]["stato"] == "da_fare"
    D.cambia_prezzo(db, 1, {"id": audi, "prezzo": 18000})
    carmove.chrome = "pronta"
    CO.giro(db)
    assert len(carmove.fatti) == 2
    carmove.chrome = "chiuso"
    D.cambia_prezzo(db, 1, {"id": audi, "prezzo": 16000})
    carmove.chrome = "pronta"
    CO.giro(db)                                                                        # Chrome riaperto: parte da solo
    assert len(carmove.fatti) == 3 and "16000" in carmove.fatti[2][1]


def test_cambio_prezzo_e_poi_venduta_vince_la_vendita(carmove, db, audi):  # noqa: F811
    D.cambia_prezzo(db, 1, {"id": audi, "prezzo": 19000})
    vendi(db, audi)
    (_a, _b, k1), (_c, ob2, k2) = carmove.fatti
    assert k1.stato == "fermato" and "segna come venduta la Audi Q5" in ob2 and auto(db, audi)["carmove_prezzo"] is None
    carmove.finisce(k1, "fermato", "")
    assert auto(db, audi)["carmove"]["stato"] == "in_corso"
    carmove.finisce(k2)
    CO.giro(db)
    assert auto(db, audi)["carmove"]["stato"] == "fatto" and len(carmove.fatti) == 2


def test_auto_simili_non_tocca_lo_dice_e_si_riprova(carmove, db, audi):  # noqa: F811
    D.cambia_prezzo(db, 1, {"id": audi, "prezzo": 19000})
    carmove.finisce(carmove.fatti[0][2], "errore", "Ci sono due Q5 uguali: 2021 nera e 2021 grigia")
    assert auto(db, audi)["carmove_prezzo"]["stato"] == "non_riuscito" and "due Q5" in auto(db, audi)["carmove_prezzo"]["esito"] and avvisi(db, "prezzo non cambiato") == 1
    CO.giro(db)
    assert len(carmove.fatti) == 1                                                     # da solo non insiste
    azione(db, "riprova_carmove")
    CO.giro(db)
    assert len(carmove.fatti) == 2


def test_la_lettura_di_autoscout_non_rimette_il_prezzo_vecchio_e_non_gira_in_tondo(carmove, db):  # noqa: F811
    db.execute("DELETE FROM gestionale_auto WHERE dealer_id=1")
    CO.allinea(db, 1, PAGINA, prima_volta=True)
    i = db.execute("SELECT id FROM gestionale_auto WHERE origine_id='1' AND dealer_id=1").fetchone()["id"]
    D.cambia_prezzo(db, 1, {"id": i, "prezzo": 9000})
    D.cambia_prezzo(db, 1, {"id": i, "prezzo": 8000})
    for online in (10000, 9000, 10000):                                                # Carmove non ha finito: la pagina mostra ancora i prezzi di prima
        CO.allinea(db, 1, [s(1, online), *PAGINA[1:]])
        assert auto(db, i)["prezzo"] == 8000
    n = len(carmove.fatti)
    carmove.finisce(carmove.fatti[-1][2], esito="fatto")
    for online in (10000, 8000):
        CO.allinea(db, 1, [s(1, online), *PAGINA[1:]])
        assert auto(db, i)["prezzo"] == 8000
    CO.allinea(db, 1, [s(1, 7500), *PAGINA[1:]])                                       # cambiato lì a mano: lo seguo, e Carmove non riparte
    CO.giro(db, sincro=lambda d: None)
    assert auto(db, i)["prezzo"] == 7500 and len(carmove.fatti) == n


def test_senza_carmove_il_prezzo_cambia_e_basta(db, audi):  # noqa: F811
    db.execute("DELETE FROM studio_impostazioni")
    assert "carmove" not in D.cambia_prezzo(db, 1, {"id": audi, "prezzo": 19000}) and auto(db, audi)["carmove_prezzo"] is None and auto(db, audi)["prezzo"] == 19000


@pytest.mark.parametrize("strada", ["gestionale", "voce"])
def test_non_era_venduta_ferma_carmove(carmove, db, audi, strada):  # noqa: F811
    annulla = (lambda: G.aggiorna_auto(db, 1, audi, {"stato": "in_vendita"})) if strada == "gestionale" else (lambda: ST.annulla_vendita(db, U1, {"id": audi, "stato": "in_vendita"}))
    vendi(db, audi)
    k = carmove.fatti[0][2]
    annulla()
    assert k.stato == "fermato" and auto(db, audi)["carmove"] is None
    carmove.finisce(k, "fermato", "")                                                   # arriva tardi: non segna niente, se no alla vendita vera non la toglierebbe
    assert auto(db, audi)["carmove"] is None
    # adesso l'aveva già segnata: mai in silenzio, e si rimette in vendita anche lì
    vendi(db, audi)
    carmove.finisce(carmove.fatti[1][2])
    annulla()
    assert auto(db, audi)["carmove"]["stato"] == "da_rimettere" and avvisi(db, "su Carmove risulta ancora venduta") == 1
    azione(db, "rimetti_carmove")
    assert "rimetti in vendita la Audi Q5" in carmove.fatti[2][1] and "venduta per sbaglio" in carmove.fatti[2][1]
    carmove.finisce(carmove.fatti[2][2], esito="Di nuovo in vendita")
    assert auto(db, audi)["carmove"] is None and len(carmove.fatti) == 3
