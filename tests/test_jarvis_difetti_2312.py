"""23/12, i difetti raccontati dal titolare: «gli chiedo mostrami delle auto, dice ecco a te e non mostra niente», «prepara
preventivi da solo», «non si ricorda delle cose che ha già fatto e me le propone ancora» (lo stesso messaggio partito tre
volte). Ogni prova, senza la correzione, è rossa. Database vero (tests/pg_vero), modello e consegne finti."""
from __future__ import annotations

import contextlib
import json

import pytest

from dealfinder.web import app as A
from dealfinder.web import studio_api as SA
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_connect as CO
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_pratiche as PR
from tests.test_jarvis_azioni_2012 import TESTO_IG, _chiedi_instagram, due_modelli, instagram  # noqa: F401
from tests.test_jarvis_proattivo import UTENTE
from tests.test_jarvis_proattivo import db as db_auto  # noqa: F401
from tests.test_studio_q6 import Modello, U1, azioni, niente_ai, uno
from tests.test_studio_q6 import db as db_q6  # noqa: F401


# ================================================================== «mostrami delle auto»
@pytest.mark.parametrize("frase", ["mostrami delle auto", "Fammi vedere qualche macchina", "Jarvis, mostrami le occasioni migliori",
                                   "dammi qualche auto da comprare", "mostrami le auto"])
def test_mostrami_delle_auto_le_mostra_davvero(db_auto, frase):
    out = C.chiedi(db_auto, dict(UTENTE), frase, crea=niente_ai)
    assert out["ok"] and out["auto"] and out["passi"] == ["cerca_affari"], out["risposta"]
    assert out["schermo"]["auto"] and not out["schermo"].get("tab")          # le auto trovate, non «apri la sezione»
    assert str(out["auto"][0]["nome"]) in out["risposta"]


@pytest.mark.parametrize("frase", ["mostrami le Golf diesel", "mostrami le auto di Rossi", "trovami una Panda", "apri lo stock",
                                   "mostrami altre auto", "dammi due auto", "fammi vedere tre macchine", "mostrami un paio di auto"])
def test_se_ha_detto_quale_o_quante_non_si_risponde_alla_cieca(frase):
    assert not C._AUTO_GENERICHE_RE.match(frase)


@pytest.mark.parametrize("frase", ["mostrami altre auto", "dammi due auto"])
def test_altre_o_due_auto_le_decide_il_modello(db_auto, frase):
    m = Modello([("cerca_affari", {"quante": 2})], "Ecco le auto.")
    C.chiedi(db_auto, dict(UTENTE), frase, crea=m)
    assert m.chiamate


def _in_attesa(db, strumento="rispondi_cliente", argomenti="{}", cosa="rispondo a Luca: «passa domani»"):
    return uno(db, "INSERT INTO studio_azioni (dealer_id, strumento, argomenti, riassunto) VALUES (1, %s, %s::jsonb, %s) RETURNING id",
               strumento, argomenti, cosa)["id"]


def test_con_un_si_in_attesa_le_auto_si_vedono_e_l_azione_resta(db_auto):
    aid = _in_attesa(db_auto)
    out = C.chiedi(db_auto, dict(UTENTE), "mostrami delle auto", crea=niente_ai)
    assert out["auto"] and out["schermo"]["auto"] and "aspetta ancora il tuo sì: rispondo a Luca" in out["risposta"]
    assert not out.get("azioni_chiuse") and uno(db_auto, "SELECT stato FROM studio_azioni WHERE id=%s", aid)["stato"] == "attesa"
    assert C.azione_in_attesa(db_auto, 1)["id"] == aid


def test_il_rumore_lascia_l_azione_in_attesa(db_auto):
    aid = _in_attesa(db_auto)
    out = C.chiedi(db_auto, dict(UTENTE), "Sottotitoli creati dalla comunità Amara.org", crea=niente_ai)
    assert out["risposta"] == "" and not out.get("azioni_chiuse") and C.azione_in_attesa(db_auto, 1)["id"] == aid


@pytest.mark.parametrize("frase,risposta,attesa", [
    ("i clienti di ieri", "Ecco a te!", "finta"), ("le schede aperte", "Eccole, sono sullo schermo.", "finta"),
    ("come si fa?", "Apri Officina: le schede sono sullo schermo.", None), ("quanto fa?", "Fa 200 euro.", None),
    ("i lavori", "Ecco le schede aperte.", "finta"), ("la Golf", "Ecco alcune auto per te", "finta"),
    ("scrivimi l'annuncio", "Ecco il testo dell'annuncio: Golf 1.6 del 2018, unico proprietario.", None),
    ("che idee hai?", "Ecco le idee: abbassa la Panda e rifai le foto.", None)])
def test_ecco_a_te_senza_strumenti_si_rifa(frase, risposta, attesa):
    assert C.risposta_pigra(frase, risposta) == attesa


# ================================================================== documenti solo se li chiede lui
def _pulisci_file(db):
    db.execute("DELETE FROM studio_chat WHERE dealer_id=1; DELETE FROM studio_chat_file WHERE dealer_id=1; "
               "DELETE FROM studio_conversazioni WHERE dealer_id=1")


def _quanti_file(db):
    return uno(db, "SELECT count(*) AS n FROM studio_chat_file WHERE dealer_id=1")["n"]


PREV = dict(tipo="preventivo", cliente="Ahmed", voci=[{"descrizione": "Tagliando", "importo": 100}])


def test_preventivo_non_chiesto_non_si_fa(db_q6, due_modelli):  # noqa: F811
    _pulisci_file(db_q6)
    m = Modello([("documento_pdf", dict(PREV))], "In officina ci sono due schede aperte.")
    out = C.chiedi(db_q6, U1, "come sta andando l'officina oggi", crea=m)
    assert "NON ha chiesto un documento" in m.r()["errore"] and _quanti_file(db_q6) == 0
    assert not out["link"] and not (out.get("schermo") or {}).get("file")
    C.chiedi(db_q6, U1, "preparami un preventivo per Ahmed", crea=Modello([("documento_pdf", dict(PREV))], "Pronto."))
    assert _quanti_file(db_q6) == 1                                            # chiesto: si fa


def _dette(utente, jarvis):
    return [{"role": "user", "content": utente}, {"role": "assistant", "content": jarvis}]


@pytest.mark.parametrize("testo,storia,atteso", [
    ("come sta andando l'officina", [], False), ("sì", _dette("quanto margine ho?", "Vuoi vedere le auto ferme?"), False),
    ("mostrami le auto", _dette("fammi il preventivo", "Preventivo pronto per Ahmed."), False),
    ("fammi un pdf", [], True), ("mi fai il conto di Rossi da dargli in mano?", [], True),
    ("sì", _dette("la Golf di Rossi", "Vuoi che prepari il preventivo?"), True),
    ("con olio e filtri", _dette("fammi un preventivo per Rossi", "Per quale lavoro?"), True),
    ("120 e 45", _dette("preventivo per Rossi", "Preventivo pronto: 2 voci senza prezzo, dimmi gli importi."), True),
    ("rifallo con lo sconto", _dette("preventivo per Rossi", "Preventivo pronto per Rossi."), True)])
def test_quando_un_documento_e_chiesto(testo, storia, atteso):
    assert C.documento_chiesto(testo, storia) is atteso


@pytest.mark.parametrize("rumore", ["Sottotitoli creati dalla comunità Amara.org", "Grazie per la visione!", "...",
                                    "Sottotitoli e revisione a cura di QTSS", "Iscriviti al canale"])
def test_il_rumore_non_e_un_ordine(db_q6, rumore):  # noqa: F811
    out = C.chiedi(db_q6, U1, rumore, crea=niente_ai)
    assert out["risposta"] == "" and not out["azione"] and not out["passi"] and not out.get("schermo")


def test_grazie_normale_non_e_rumore():
    for f in ("grazie per il preventivo", "grazie", "sottotitoli di questo video in giallo", "sottotitoli del reel più grandi",
              "sottotitoli"):
        assert not C._FANTASMA_RE.match(f), f


# ================================================================== si ricorda quello che ha fatto
def test_il_si_col_dito_resta_in_memoria_e_il_messaggio_non_riparte(due_modelli, instagram):  # noqa: F811
    db, cid, mandati = instagram
    db.execute("DELETE FROM studio_conversazioni WHERE dealer_id=1")
    out, _m = _chiedi_instagram(db, cid)
    fatto = C.decidi_da_tasto(db, U1, out["azione"]["id"], True)
    assert fatto["ok"] and len(mandati) == 1
    assert "FATTO adesso" in str(C.memoria(db, 1)) and TESTO_IG in str(C.memoria(db, 1))
    # la conversazione dice che gli abbiamo già risposto
    r = CO.messaggi(db, U1, {})["conversazioni"][0]
    assert r["gia_risposto"] is True and r["nostra_ultima_risposta"] == TESTO_IG and r["risposto_il"]
    # il modello ci riprova: niente «confermi?», niente secondo messaggio
    ancora, m = _chiedi_instagram(db, cid)
    assert "GIÀ MANDATO" in m.r()["errore"] and not ancora["azione"] and len(mandati) == 1
    # quasi uguale: vale lo stesso. Un altro messaggio, o «rimandalo» detto apposta: si prepara (e serve sempre il sì)
    with pytest.raises(D.Errore, match="GIÀ MANDATO"):
        CO.prepara_risposta(db, 1, {"conversazione_id": cid, "testo": "Ciao Luca! La Panda è pronta, passa quando vuoi"})
    CO.prepara_risposta(db, 1, {"conversazione_id": cid, "testo": "Domani siamo chiusi, riapriamo lunedì alle 8."})
    # il vecchio sta dentro il nuovo, ma il nuovo aggiunge una notizia: non è un doppione
    CO.prepara_risposta(db, 1, {"conversazione_id": cid, "testo": TESTO_IG + " Il conto è di 320 euro, puoi pagare con la carta "
                                "o col bonifico; porta il libretto e la seconda chiave."})
    CO.prepara_risposta(db, 1, {"conversazione_id": cid, "testo": TESTO_IG, "di_nuovo": True})
    assert len(mandati) == 1


def test_un_ciao_gia_mandato_non_blocca_gli_altri(instagram):  # noqa: F811
    db, cid, _mandati = instagram
    acc = uno(db, "SELECT account_id FROM studio_connect_chat WHERE id=%s", cid)["account_id"]
    db.execute("INSERT INTO studio_connect_uscite (dealer_id, account_id, chat_id, versione, chiave, testo, stato) VALUES "
               "(1, %s, %s, 1, 'v1', 'Ciao', 'inviata'), (1, %s, %s, 1, 'v2', 'Ciao Luca, la Golf è pronta domani mattina', 'inviata')",
               (acc, cid, acc, cid))
    assert CO._gia_mandato(db, 1, cid, "ciao!") and CO._gia_mandato(db, 1, cid, "la Golf è pronta domani mattina")
    assert not CO._gia_mandato(db, 1, cid, "Ciao, il preventivo è di 200 euro") and not CO._gia_mandato(db, 1, cid, "pronta domani")


def _premi_si(db, monkeypatch, strumento, argomenti, esiti):
    """Il sì col dito a un'azione, con gli strumenti finti: esiti = {strumento: risultato}."""
    db.execute("DELETE FROM studio_conversazioni WHERE dealer_id=1")
    monkeypatch.setattr(C, "esegui", lambda conn, user, nome, *a, **k: dict(esiti[nome]))
    aid = _in_attesa(db, strumento, json.dumps(argomenti), "la cosa preparata")
    return aid, C.decidi_da_tasto(db, U1, aid, True), " ".join(str(x["content"]) for x in C.memoria(db, 1))


@pytest.mark.parametrize("strumento", ["usa_browser", "scrivi_su_whatsapp"])
def test_partito_non_vuol_dire_fatto(db_q6, monkeypatch, strumento):  # noqa: F811
    _a, out, mem = _premi_si(db_q6, monkeypatch, strumento, {}, {strumento: {"ok": True}})
    assert out["ok"] and "[FATTO" not in mem and "azione è partita: non riproporla" in mem and "stato_browser" in mem


def test_piano_a_meta_dice_cosa_si_e_cosa_no(db_q6, monkeypatch):  # noqa: F811
    passi = {"passi": [{"strumento": "cambia_prezzo", "argomenti": {}, "riassunto": "abbasso la Golf"},
                       {"strumento": "usa_browser", "argomenti": {}, "riassunto": "apro il portale"},
                       {"strumento": "invia_email", "argomenti": {}, "riassunto": "scrivo a Rossi"}]}
    esiti = {"cambia_prezzo": {"ok": True, "auto": "Golf", "adesso": 9000}, "usa_browser": {"ok": True}, "invia_email": {"errore": "casella spenta"}}
    _a, _o, mem = _premi_si(db_q6, monkeypatch, "piano", passi, esiti)
    assert "[FATTO adesso" not in mem and "FATTO, non va rifatto: abbasso la Golf." in mem
    assert "PARTITO, l'esito è in stato_browser: apro il portale." in mem and "NON riuscito: scrivo a Rossi]" in mem
    _a, _o, mem = _premi_si(db_q6, monkeypatch, "piano", passi, {**esiti, "invia_email": {"ok": True}})
    assert "[FATTO" not in mem and "azione è partita" in mem                       # tutto bene, ma il browser è solo partito
    _a, _o, mem = _premi_si(db_q6, monkeypatch, "piano", {"passi": passi["passi"][:1]}, esiti)
    assert "[FATTO adesso" in mem


@pytest.mark.parametrize("si", [True, False])
def test_doppio_tocco_non_sporca_la_memoria(db_q6, monkeypatch, si):  # noqa: F811
    """Il secondo tocco legge l'azione ancora in attesa, ma quando la prende l'ha già presa il primo."""
    from dealfinder.web import studio_cervello_conferme as CF
    db = db_q6
    db.execute("DELETE FROM studio_conversazioni WHERE dealer_id=1")
    aid, vera = _in_attesa(db), CF.decidi

    def in_ritardo(conn, *a, **k):
        conn.execute("UPDATE studio_azioni SET stato='fatta' WHERE id=%s", (aid,))
        return vera(conn, *a, **k)
    monkeypatch.setattr(CF, "decidi", in_ritardo)
    out = CF.decidi_da_tasto(db, U1, aid, si)
    assert out["risposta"] == "Non c'è niente da confermare." and not C.memoria(db, 1)


def test_il_tasto_della_pagina_passa_di_li(due_modelli, instagram, monkeypatch):  # noqa: F811
    pytest.importorskip("httpx")
    from starlette.applications import Starlette
    from starlette.testclient import TestClient
    db, cid, mandati = instagram
    db.execute("DELETE FROM studio_conversazioni WHERE dealer_id=1")
    out, _m = _chiedi_instagram(db, cid)
    monkeypatch.setattr(A, "connect", lambda: contextlib.nullcontext(db))
    monkeypatch.setattr(A, "richiede", lambda request, permesso: dict(U1))
    cl = TestClient(Starlette(routes=list(SA.ROTTE), exception_handlers={A.HTTPError: A.http_error}))
    r = cl.post(f"/api/studio/azioni/{out['azione']['id']}/conferma", json={})
    assert r.status_code == 200 and r.json()["ok"] and len(mandati) == 1, r.text
    assert "FATTO adesso" in str(C.memoria(db, 1))


def test_il_no_col_dito_resta_in_memoria(due_modelli, instagram):  # noqa: F811
    db, cid, mandati = instagram
    db.execute("DELETE FROM studio_conversazioni WHERE dealer_id=1")
    out, _m = _chiedi_instagram(db, cid)
    assert C.decidi_da_tasto(db, U1, out["azione"]["id"], False)["ok"] and mandati == []
    assert azioni(db)[-1]["stato"] == "annullata" and "Non te lo ripropongo" in str(C.memoria(db, 1))


def test_chi_e_stato_avvisato_non_si_ripropone(db_q6):  # noqa: F811
    db = db_q6
    db.execute("DELETE FROM studio_registro WHERE dealer_id=1; DELETE FROM studio_lavori WHERE dealer_id=1")
    cl = uno(db, "INSERT INTO studio_clienti (dealer_id, nome) VALUES (1, 'Ahmed Finto') RETURNING id")["id"]
    db.execute("INSERT INTO studio_lavori (dealer_id, numero, cliente_id, descrizione, stato, pronto_il) VALUES "
               "(1, 901, %s, 'Tagliando', 'pronto', now() - interval '2 hours')", (cl,))

    def stato():
        riga = next(x for x in D.lavori(db, 1, {"stato": "pronto"})["lavori"] if x["numero"] == 901)
        return riga.get("avvisato"), "gli preparo il messaggio" in str(C.proposte(db, 1, {}, {"clienti": [cl]})), str(C.giornata(db, 1))
    avvisato, propone, giorno = stato()
    assert not avvisato and "già stato avvisato" not in giorno
    prima = propone
    # un altro messaggio, un piano che lo nomina, o un «è pronta» di prima che lo fosse: non è un avviso
    db.execute("INSERT INTO studio_registro (dealer_id, strumento, riassunto, esito, creato) VALUES "
               "(1, 'rispondi_cliente', 'rispondo ad Ahmed: «quanti km ha la macchina?»', 'fatto', now()), "
               "(1, 'piano', 'segno pronta la scheda di Ahmed', 'fatto', now()), "
               "(1, 'rispondi_cliente', 'rispondo ad Ahmed: «è pronta»', 'fatto', now() - interval '3 days')")
    avvisato, propone, giorno = stato()
    assert not avvisato and propone and "già stato avvisato" not in giorno
    db.execute("INSERT INTO studio_registro (dealer_id, strumento, riassunto, esito) VALUES (1, 'rispondi_cliente', "
               "'rispondo su WhatsApp con questo messaggio: «Ciao Ahmed, la macchina è pronta»', 'fatto')")
    avvisato, propone, giorno = stato()
    assert avvisato and prima and not propone and "già stato avvisato" in giorno


def test_lo_stesso_pdf_non_si_rifa(db_q6):  # noqa: F811
    db = db_q6
    _pulisci_file(db)
    tok = C.UTENTE.set(U1)
    try:
        uno_ = PR.documento_pdf(db, U1, dict(PREV))
        due = PR.documento_pdf(db, U1, dict(PREV))
        assert due["file_id"] == uno_["file_id"] and _quanti_file(db) == 1
        assert "già pronto" in due["frase"] and due["gia_pronto"] and due["totale"] == uno_["totale"] and "gia_pronto" not in uno_
        assert due["vai"] == uno_["vai"] and due["_schermo"]["file"]["id"] == uno_["file_id"]
        altro = PR.documento_pdf(db, U1, {**PREV, "voci": [{"descrizione": "Tagliando", "importo": 120}]})
        assert altro["file_id"] != uno_["file_id"] and altro["nome"] == uno_["nome"].replace(".pdf", " - 2.pdf") and "gia_pronto" not in altro
        db.execute("UPDATE studio_chat_file SET creato = now() - interval '25 hours' WHERE dealer_id=1")
        assert "gia_pronto" not in PR.documento_pdf(db, U1, dict(PREV)) and _quanti_file(db) == 3
    finally:
        C.UTENTE.reset(tok)


# ------------------------------------------------------------------ caccia ai difetti (23/12 sera)
@pytest.mark.parametrize("frase, risposta, attesa", [
    ("mandagli il messaggio", "Fatto, gliel'ho mandato.", "ordine"), ("fissa per domani alle 10", "Ok, fissato.", "ordine"),
    ("scrivi a Luca che è pronta", "Gli ho scritto.", "ordine"), ("abbassa la Golf", "A quanto la metto?", None),
    ("scrivimi l'annuncio della Golf", "Golf 1.6 del 2018, unico proprietario.", None), ("ok perfetto", "Bene", None),
    ("e la Panda?", "La Panda è a 6.900.", None)])
def test_un_ordine_senza_strumenti_si_rifa(frase, risposta, attesa):
    assert C.risposta_pigra(frase, risposta) == attesa


@pytest.mark.parametrize("frase, forte", [
    ("fallo", True), ("ok vai", True), ("riprova", True), ("la seconda", True), ("no, quella rossa", True), ("quella di prima", True),
    ("hai scritto ad Ahmed?", True), ("gli hai già risposto?", True), ("e lui cosa ha risposto?", True), ("cosa abbiamo fatto oggi", True),
    ("sposta la visita a giovedì", False),
    ("ciao", False), ("mostrami delle auto", False), ("aprimi l'inbox", False), ("quanto costa la golf", False), ("chi mi ha scritto oggi", False)])
def test_i_seguiti_li_prende_il_forte(frase, forte, monkeypatch):
    from dealfinder.web import studio_cervello_percorso as P
    monkeypatch.setattr(P, "modo_veloce", lambda: "sempre")
    monkeypatch.setattr(P, "veloce_fuori_uso", lambda: False)
    assert P._veloce_o_forte(frase, P.Contesto(), "F", "V")[0] is (not forte)
