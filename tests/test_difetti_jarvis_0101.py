"""01/01: gli otto difetti di Jarvis trovati provando dal vivo, una prova piccola per ciascuno (Postgres vero temporaneo, niente rete né AI).
I tasti del pannello e la Chat a tutto schermo (6 e 7) si provano anche nel browser vero: tests/studio_browser_sim.js."""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from dealfinder.web import jarvis2_strumenti as J2
from dealfinder.web import ricerche_salvate as RS
from dealfinder.web import studio_auto as SAU
from dealfinder.web import studio_browser as B
from dealfinder.web import studio_cervello_strumenti as CS
from dealfinder.web import studio_crm as CRM
from dealfinder.web import studio_dati as D
from tests.test_caccia_carte import U1, audi, db, db_q6, rossi  # noqa: F401
from tests.test_jarvis2 import _fai
from tests.test_ricerche_salvate_2811 import GOLF, _db as _db_rs, _giro, _Posta, _prepara
from tests.test_studio_comodo_auto import ADESSO, db as db_auto  # noqa: F401
from tests.test_studio_comodo_jarvis_browser import Finto, R, nuovo

FILTRI = {"marche": ["Volkswagen"], "modello": "Golf", "max": 10000, "raggio": 50}


# ---------------------------------------------------------------- 1. ricerche doppie
def test_ricerca_uguale_non_si_doppia_e_i_doppioni_vecchi_avvisano_una_volta():
    conn = _db_rs("difetti_rs")
    if conn is None:
        pytest.skip("Postgres non disponibile")
    rid = _prepara(conn)
    r = RS.crea(conn, 1, {"filtri": {**FILTRI, "marche": ["volkswagen"], "modello": "golf"}})
    assert r["gia"] and r["id"] == rid and len(RS.elenco(conn, 1)) == 1
    RS.modifica(conn, 1, rid, {"attiva": False})
    assert RS.crea(conn, 1, {"filtri": FILTRI})["id"] == rid and RS.elenco(conn, 1)[0]["attiva"]        # in pausa: si riaccende quella
    assert not RS.crea(conn, 1, {"filtri": {**FILTRI, "max": 9000}}).get("gia")                       # criteri diversi: è un'altra
    # un doppione identico salvato prima della correzione: resta dov'è
    conn.execute("INSERT INTO ricerche_salvate (dealer_id, nome, filtri, frequenza) SELECT dealer_id, nome, filtri, frequenza FROM ricerche_salvate WHERE id=%s", (rid,))
    conn.execute("UPDATE ricerche_salvate SET attiva_dal = '2026-11-29 00:00+00'")
    posta, vecchia = _Posta(), dict(GOLF, id=100)
    _giro(conn, "2026-11-29 08:00", [vecchia], posta)
    for q in ("09:00", "09:06", "09:20", "10:30"):
        _giro(conn, "2026-11-29 " + q, [vecchia, GOLF], posta)
    assert len(posta.mandate) == 1 and len(RS.elenco(conn, 1)) == 3
    assert conn.execute("SELECT count(*) AS n FROM ricerche_notifiche WHERE stato='inviata'").fetchone()["n"] == 1


def test_avviso_in_studio_una_volta_per_auto_e_togliere_toglie_anche_il_doppione(db_auto):  # noqa: F811
    for f in ({"marche": ["Volkswagen"]}, {"marche": ["Volkswagen"], "modello": "Golf"}):
        RS.crea(db_auto, 1, {"filtri": f})
    db_auto.execute("INSERT INTO ricerche_salvate (dealer_id, nome, filtri, frequenza) SELECT dealer_id, nome, filtri, frequenza FROM ricerche_salvate WHERE nome='Golf'")
    db_auto.execute("UPDATE ricerche_salvate SET attiva_dal=%s", ((ADESSO - timedelta(hours=3)).isoformat(),))
    assert len(SAU.controlla_ricerche(db_auto, 1)) == 1 and SAU.controlla_ricerche(db_auto, 1) == []
    out = SAU.t_ricerche(db_auto, {"id": 1}, {"togli": "l'avviso della Golf"})
    assert out["tolta"] == "Golf" and [r["nome"] for r in out["ricerche"]] == ["Volkswagen"]
    assert SAU.t_avvisami(db_auto, {"id": 1}, {"marca": "Volkswagen"})["gia_salvata"]


# ---------------------------------------------------------------- 2. «Richiama …» di chi non c'è più
def _richiami(db):
    return [x["titolo"] for x in D.avvisi_nuovi(db, 1) if "Richiama" in x["titolo"] or "Richiama" in (x["testo"] or "")]


def test_richiama_sparisce_con_il_cliente_o_la_trattativa_chiusa(db):  # noqa: F811
    dopo = D.ora() + timedelta(days=3)
    t = {}
    for nome in ("Carla Neri", "Ugo Blu", "Ivo Gialli"):
        t[nome] = CRM.nuovo_contatto(db, 1, {"nome": nome, "auto": "Panda", "fonte": "telefono"})["trattativa_id"]
    assert CRM.controllo_richiami(db, 1, dopo) == 3
    db.execute("UPDATE studio_avvisi SET quando=now()")
    from dealfinder.web import studio_notifiche as N
    N.crea_promemoria(db, 1, {"testo": "Richiama Carla Neri"})
    assert len(_richiami(db)) == 4
    CRM.elimina_cliente(db, 1, {"cliente": "Carla Neri"})
    db.execute("UPDATE studio_trattative SET stato='perso' WHERE id=%s", (t["Ugo Blu"],))
    assert len(_richiami(db)) == 1 and "Ivo Gialli" in _richiami(db)[0]
    assert N.elenco_promemoria(db, 1)["totale"] == 0


# ---------------------------------------------------------------- 3. InfoTarga senza abbonamento
def test_infotarga_senza_abbonamento_lo_dice_e_non_riprova(monkeypatch):
    import httpx

    from dealfinder.ai import plate
    from dealfinder.integrazioni import visura_targa as VT
    chiamate = []

    class Http:
        def __init__(self, *a, **k): pass

        def post(self, *a, **k):
            chiamate.append(1)
            return httpx.Response(403, json={"error": "no-active-subscription"})
    monkeypatch.setattr(httpx, "Client", Http)
    monkeypatch.delenv("REGCHECK_USERNAME", raising=False)
    monkeypatch.setenv("OPENAPI_TOKEN", "infotarga:prova-difetti-0101")
    assert plate.perche_no("targa non trovata") == "targa non trovata"
    for _ in range(3):
        assert plate.lookup("FZ123AB") is None
    m = plate.perche_no("targa non trovata")
    assert len(chiamate) == 1 and "abbonamento non attivo" in m and "libretto" in m and "FZ123AB" not in m
    r = VT.dati_da_targa("FZ123AB")
    assert len(chiamate) == 1 and r["messaggio"] == m and r["costo_eur"] == 0
    monkeypatch.setenv("OPENAPI_TOKEN", "infotarga:chiave-nuova-0101")                    # chiave cambiata: si riprova subito
    assert VT.fermo() is None


# ---------------------------------------------------------------- 4. visita a salone chiuso
def _prossimo(giorno: int, ora: str) -> str:
    g = D.ora().astimezone(D.ROMA).date() + timedelta(days=7)
    while g.isoweekday() != giorno or (giorno != 7 and D.festivo(g)):
        g += timedelta(days=1)
    return f"{g} {ora}"


def test_salone_chiuso_avvisa_e_chiede_prima_di_fissare(db):  # noqa: F811
    n = lambda: db.execute("SELECT count(*) AS n FROM studio_agenda WHERE dealer_id=1").fetchone()["n"]  # noqa: E731
    prima, domenica, martedi = n(), _prossimo(7, "10:00"), _prossimo(2, "10:00")
    visita = {"tipo": "vendita", "titolo": "Visita Golf", "cliente": "Mario Rossi"}
    for quando in (domenica, _prossimo(2, "22:00")):
        with pytest.raises(D.Errore, match="chius"):
            CS._crea_appuntamento(db, 1, {**visita, "quando": quando})
    assert n() == prima
    CS._crea_appuntamento(db, 1, {"quando": domenica, "tipo": "altro", "titolo": "Dentista"})                  # un impegno suo: niente domande
    a = CS._crea_appuntamento(db, 1, {**visita, "quando": martedi})
    with pytest.raises(D.Errore, match="chius"):
        CS._sposta_appuntamento(db, 1, {"id": a["id"], "quando": domenica})
    assert CS._crea_appuntamento(db, 1, {**visita, "quando": domenica, "anche_se_chiuso": True})["ok"] and n() == prima + 3
    # Jarvis nuovo: una domanda con il tasto per farlo lo stesso
    out = _fai(db, "appuntamento", {"azione": "crea", "quando": _prossimo(7, "11:00"), "titolo": "Visita Panda"}, "visita domenica alle 11")
    assert out["domanda"] and "chiuso" in out["dillo"] and n() == prima + 3
    si = out["carta"]["tasti"][0]
    assert _fai(db, si["nome"], si["argomenti"], "sì")["ok"] and n() == prima + 4


def test_salone_chiuso_usa_gli_orari_del_sito_del_salone(db):  # noqa: F811
    lunedi = datetime.fromisoformat(_prossimo(1, "10:00")).replace(tzinfo=D.ROMA)
    assert D.salone_chiuso(db, 1, lunedi) is None
    db.execute("DELETE FROM studio_sito WHERE dealer_id=1")
    db.execute("""INSERT INTO studio_sito (dealer_id, orari) VALUES (1, '{"salone": {"2": [["09:00","18:00"]]}}'::jsonb)""")
    try:
        assert "lunedì" in D.salone_chiuso(db, 1, lunedi) and D.salone_chiuso(db, 1, lunedi, "officina")
    finally:
        db.execute("DELETE FROM studio_sito WHERE dealer_id=1")


# ---------------------------------------------------------------- 5. contratti con lo stesso nome
def test_due_contratti_diversi_hanno_nomi_diversi(db, audi, rossi):  # noqa: F811
    from dealfinder.web import gestionale_pratica as GP
    from dealfinder.web import studio_carte as CA
    f = lambda p: CA.contratto_auto(db, U1, {"tipo": "vendita", "id": audi, "cliente": "Mario Rossi", "prezzo": p})["nome"]  # noqa: E731
    nomi = [f(19500), f(19000), f(18500)]
    assert len(set(nomi)) == 3 and all("Audi Q5 Mario Rossi" in x and x.endswith(".pdf") for x in nomi), nomi
    assert f(19500) == nomi[0]                                                            # lo stesso contratto resta lo stesso file
    assert GP._nome_contratto({"numero": "7/2026", "auto": {"marca": "Fiat", "modello": "Panda"}, "acquirente": {"nome": "Anna", "cognome": "Bianchi"}}) \
        == "contratto-7-2026-Fiat-Panda-Bianchi.pdf"


# ---------------------------------------------------------------- 6. «Salta questo» e STOP nel pannello del browser
def test_salta_questo_va_avanti_e_stop_ferma():
    c, pacco = nuovo(siti=["ricambi-rossi.it"])
    visto = []

    def cervello(f, kw):
        visto.append(str(kw["messages"][-1]["content"]))
        return f.usa("left_click", {"target": R("ref_3")}) if f.n == 1 else f.usa("chiedi_utente", {"domanda": "Quale marca?", "tipo": "scelta"}) if f.n == 2 \
            else f.usa("read_page", {"filter": "interactive"})
    f = Finto(cervello)
    assert B.passo(pacco["id"], pacco["firma"], {}, crea=f)["comando"]["azione"] == "left_click"
    assert B.salta(1, c.id)["ok"] and not c.finito()
    B.passo(pacco["id"], pacco["firma"], {"risultato": {"testo": "Cliccato"}}, crea=f)
    assert "Salta questo" in visto[1] and c.stato == "attesa_utente" and not c.salta
    B.salta(1, c.id)                                                                       # «Serve te»: salta la domanda, non il lavoro
    assert B.passo(pacco["id"], pacco["firma"], {}, crea=f)["comando"] and "Salta questo" in visto[2]
    with pytest.raises(D.Errore):
        B.salta(2, c.id)                                                                   # mai il lavoro di un altro salone
    B.ferma(1)
    assert "fine" in B.passo(pacco["id"], pacco["firma"], {"risultato": {"testo": "ok"}}, crea=f) and len(visto) == 3


# ---------------------------------------------------------------- 7. il pannello sta sopra la Chat a tutto schermo
def test_pannello_del_browser_sopra_la_chat():
    import re
    from pathlib import Path
    s = Path(B.__file__).parent / "static" / "scovo"
    z = lambda f, q: int(re.search(re.escape(q) + r"\{[^}]*z-index:(\d+)", (s / f).read_text(encoding="utf-8"))[1])  # noqa: E731
    assert z("studio_browser.js", ".stb.vivo") > max(z("studio_chat.js", "\n.ch"), z("studio_chat.js", ".ch-lb"))


# ---------------------------------------------------------------- 8. «zona Milano» = vicino a Milano davvero
def test_vicino_a_usa_la_distanza_vera(monkeypatch, db_auto):  # noqa: F811
    from dealfinder.web import app as A
    from tests.test_studio_comodo_auto import _auto
    auto = [_auto(1, "Fiat", "Panda", 6900, 1700), _auto(2, "Fiat", "Panda", 6900, 1700, zona="Trento (TN)", geo=[46.07, 11.12]),
            _auto(3, "Fiat", "Panda", 6900, 1700, zona="", geo=None)]
    monkeypatch.setattr(A, "_items_affari", lambda u: auto)
    ids = lambda **a: [x["id"] for x in SAU.t_cerca(db_auto, {"id": 1}, a)["auto"]]  # noqa: E731
    assert ids(vicino_a="Milano") == [1] and ids(vicino_a="Trento") == [2] and sorted(ids(vicino_a="Milano", raggio=200)) == [1, 2]
    out = SAU.t_cerca(db_auto, {"id": 1}, {"vicino_a": "milano"})
    assert out["ricerca"].endswith("entro 50 km da Milano") and out["filtri"]["vicino_a"] == "Milano"
    assert "Atlantide" in SAU.t_cerca(db_auto, {"id": 1}, {"vicino_a": "Atlantide"})["non_filtrato"]
    assert "vicino_a" not in RS.pulisci_filtri({"zona": "milano"})                         # i filtri del sito restano com'erano
    assert J2 and next(p for n, _d, p, _r, _c in SAU.STRUMENTI if n == "cerca_affari")["vicino_a"]
