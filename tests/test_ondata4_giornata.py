"""Ondata 4, area "giornata" (13/12): una GIORNATA INTERA di WRC Auto sull'app vera, dalle 8:00 alle 19:00.

L'app vera (dealfinder.web.app con middleware, accesso con token e sessione per ogni apparecchio) dentro uvicorn, un
Postgres vero temporaneo con tutte le migrazioni e l'orologio spostato all'ora della giornata, un salone realistico
(20 auto con foto, 8 schede officina, 3 meccanici, 30 clienti, fatture, permute, ricerche salvate, annunci in zona) e
un modello AI finto che sceglie gli strumenti come farebbe Claude (tests/ondata4_giornata_wrc.py). Playwright gioca la
giornata come titolare (telefono e PC), meccanico (premi e parla) e venditore, più un cliente dal sito
(tests/ondata4_giornata_sim.py). Ogni passo: nessun errore JS, nessun 500, niente scorrimento di lato, tempi, testi
giusti, dati coerenti tra le sezioni e nel database.

Qui anche un test per ogni inciampo trovato e corretto:
  1. il «sì» detto su un apparecchio confermava l'azione chiesta su UN ALTRO (il meccanico ha applicato il piano
     prezzi del titolare): ora la conferma è dell'apparecchio (sessione) che l'ha chiesta;
  2. dopo un'azione (piano prezzi, foto, auto comprata...) Stock/Officina/Agenda/Magazzino restavano quelli di prima
     (e su un altro apparecchio fino a ricaricare la pagina): ora si rileggono (dopo un'azione e ogni 30 secondi);
  3. al PC la chat era alta 80 px (le frasi d'esempio su 6 righe): ora in una riga che scorre;
  4. il piano prezzi chiesto a voce non si vedeva da nessuna parte: ora è un riquadro nella chat;
  5. «abbassala a 16.900» quando era già a 16.500 era un aumento non detto: ora il «Confermi?» lo dice;
  6. sul telefono il foglio dell'assistente, dopo un piano confermato, restava spostato in alto con 300 px di vuoto
     sotto il campo (le scritte per il lettore dello schermo dei passi uscivano dalla chat);
  7. il riquadro «Jarvis ha finito nel browser» copriva i tasti Sì/No sul telefono;
  8. chi veniva buttato fuori da un altro apparecchio vedeva solo «Entra in Studio», senza il perché;
  9. «...aspetta ancora una chiamata: gli preparo un messaggio?» anche per le clienti donne.
Postgres o Chromium assenti: i test che li usano saltano. Niente rete (bloccata e controllata), niente chiavi vere.
"""
from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

import pytest

from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_prezzi as PZ
from tests import ondata4_giornata_wrc as W

RADICE = Path(__file__).resolve().parent.parent
STATICO = RADICE / "dealfinder" / "web" / "static" / "scovo"
FOTO = os.environ.get("GIORNATA_FOTO")            # dove salvare screenshot e video della giornata (se no: cartella temporanea)


# ================================================================== senza database
def test_apparecchio_senza_sessione():
    assert C.apparecchio({"id": 1}) is None and C.apparecchio({"id": 1, "sid": None}) is None and C.apparecchio(None) is None


def test_apparecchio_impronta_corta_e_stabile():
    a = C.apparecchio({"id": 1, "sid": "abc123"})
    assert re.fullmatch(r"[0-9a-f]{16}", a) and a == C.apparecchio({"id": 7, "sid": "abc123"})


def test_apparecchio_diverso_per_ogni_sessione():
    assert C.apparecchio({"sid": "telefono"}) != C.apparecchio({"sid": "pc"})


def test_apparecchio_non_contiene_la_sessione():
    sid = "SegretoDellaSessione_42"
    assert sid not in C.apparecchio({"sid": sid}) and sid.lower() not in C.apparecchio({"sid": sid})


def test_apparecchio_dal_contesto_della_richiesta():
    tok = C.UTENTE.set({"id": 1, "sid": "xyz"})
    try:
        assert C.apparecchio() == C.apparecchio({"sid": "xyz"})
    finally:
        C.UTENTE.reset(tok)
    assert C.apparecchio() is None


def test_le_conferme_si_cercano_per_apparecchio():
    import inspect
    for f in (C.azione_in_attesa, C._attesa_scaduta, C._chiudi_attesa):
        assert "da" in inspect.signature(f).parameters


def test_api_di_studio_dice_chi_chiede():
    """Le rotte di Studio (api) mettono l'utente (con la sessione) nel contesto: le conferme preparate dalle pagine
    (permuta, prezzi, su misura...) sono anche loro dell'apparecchio."""
    from starlette.applications import Starlette
    from starlette.routing import Route
    from starlette.testclient import TestClient
    from dealfinder.web import app as A
    from dealfinder.web import studio_api as SA

    class _C:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    visto = {}
    prima = (A.connect, A.richiede)
    A.connect, A.richiede = (lambda: _C()), (lambda request, permesso: {"id": 3, "role": "commerciante", "sid": "s-3"})
    try:
        app = Starlette(routes=[Route("/x", SA.api(lambda conn, did, a: visto.update(u=C.UTENTE.get(), da=C.apparecchio()) or {"ok": True}))])
        assert TestClient(app).get("/x").json() == {"ok": True}
    finally:
        A.connect, A.richiede = prima
    assert visto["u"]["sid"] == "s-3" and visto["da"] == C.apparecchio({"sid": "s-3"})
    assert C.UTENTE.get() is None                       # dopo la richiesta il contesto è pulito


PIANO = {"piano_id": 9, "da_cambiare": 2, "totale_prima": 26400, "totale_dopo": 24400, "differenza": -2000,
         "righe": [{"auto_id": 1, "titolo": "Fiat Panda 2019", "prima": 8900, "dopo": 7900, "differenza": -1000, "giorni": 95},
                   {"auto_id": 2, "titolo": "Ford Fiesta 2018", "prima": 17500, "dopo": 16500, "differenza": -1000, "giorni": 66}]}


def test_piano_prezzi_si_vede_nella_chat():
    r = PZ._schermo_piano(PIANO)
    assert r["titolo"] == "Piano prezzi: 2 auto da cambiare" and r["grande"] == -2000
    assert r["tabella"]["colonne"] == ["Auto", "Prima", "Dopo", "Differenza"]
    assert r["tabella"]["righe"][0] == ["Fiat Panda 2019 · 95 gg", 8900, 7900, -1000]
    assert "applicalo" in r["nota"] and "Non ho cambiato niente" in r["nota"]


@pytest.mark.parametrize("out", [{}, {"righe": []}, {"errore": "x", "righe": PIANO["righe"]}, None, "testo"])
def test_piano_prezzi_niente_riquadro_senza_righe(out):
    assert PZ._schermo_piano(out) is None


def test_piano_prezzi_registrato_tra_gli_schermi():
    from dealfinder.web import studio_moduli as M
    r = M.schermo("piano_prezzi", dict(PIANO))
    assert r and r["titolo"].startswith("Piano prezzi")
    out, sch = M.estrai_schermo("piano_prezzi", dict(PIANO))
    assert sch["riquadri"][0]["tabella"]["righe"] and out["piano_id"] == 9      # al modello resta tutto il piano


def test_js_sezioni_valgono_30_secondi():
    js = (STATICO / "studio.js").read_text()
    assert "const DATI_VALIDI_MS = 30000;" in js
    corpo = js.split("async function prendi(chiave, path) {", 1)[1].split("\n}", 1)[0]
    assert "S.datiAt[chiave]" in corpo and "DATI_VALIDI_MS" in corpo


def test_js_dopo_un_azione_si_rileggono_le_sezioni():
    js = (STATICO / "studio.js").read_text()
    # 21/12: la firma è cambiata più volte (token, opz.turno per le schede animate): si cerca qualunque elenco di parametri
    mostra = re.split(r"function mostraRisposta\([^)]*\) \{", js, maxsplit=1)[1].split("\n}", 1)[0]
    assert "datiVecchi(out);" in mostra
    vecchi = js.split("function datiVecchi(out) {", 1)[1].split("\n}", 1)[0]
    assert 'k !== "germania"' in vecchi and "out.passi" in vecchi and "out.esito" in vecchi


def test_css_scritte_nascoste_non_allungano_il_foglio():
    css = (STATICO / "studio.css").read_text().split("/* ondata4-giornata", 1)[1]
    assert ".st-jarvis .st-sr{top:0;left:0}" in css and ".st-chat{position:relative}" not in css


def test_css_riquadro_browser_in_alto_col_foglio_aperto():
    css = (STATICO / "studio.css").read_text().split("/* ondata4-giornata", 1)[1]
    assert "body:has(.st-jarvis.aperto) .stb{top:" in css


def test_css_al_pc_le_frasi_in_una_riga():
    css = (STATICO / "studio.css").read_text()
    blocco = css.split("/* ondata4-giornata", 1)[1]
    assert ".st-sugg{flex-wrap:nowrap;overflow-x:auto" in blocco and "min-width:980px" in blocco


# ---------------------------------------------------------------- il modello finto sceglie gli strumenti giusti
IDS = {"auto": {k: i for i, k in enumerate(["Volkswagen Golf", "Toyota Yaris", "Fiat Panda", "Alfa Romeo Giulietta"], 1)},
       "ordine_polo": 1, "video_golf": 1}
FRASI = [("Sono Luca, inizio a lavorare sulla Golf della signora Russo", ["ore_inizia"]),
         ("Sono arrivati i ricambi della Polo", ["ricambi_in_arrivo"]),
         ("Ho finito la frizione della Fiesta", ["ore_ferma", "cambia_stato_lavoro"]),
         ("È entrato un nuovo cliente, Roberto Sala, 340 555 6677: gli piace la Golf", ["nuovo_contatto"]),
         ("Fammi un piano prezzi per le auto ferme da più di 60 giorni", ["piano_prezzi"]),
         ("Applicalo", ["applica_piano"]),
         ("Cercami una Golf diesel sotto i 15.000", ["cerca_affari"]),
         ("Avvisami quando esce una Golf così", ["avvisami_auto"]),
         ("L'ho comprata la seconda a 13.400", ["auto_comprata"]),
         ("Proponi la Giulietta ai commercianti della zona", ["proponi_b2b"]),
         ("Mandala", ["invia_b2b"]),
         ("Sulla Yaris metti come copertina la terza foto, abbassala a 16.900 e mettila online",
          ["cambia_foto", "cambia_prezzo", "pubblica_auto"]),
         ("Fai la fattura della Fiesta di Verdi", ["fattura_lavoro"]),
         ("Codice fiscale VRDLCU80A01F205J, via Manzoni 3, 20099 Sesto San Giovanni, Milano", ["salva_cliente", "fattura_lavoro"]),
         ("Come vado questo mese?", ["conto_economico"]),
         ("Confermagli il tagliando di domani", ["sito_richieste"]),
         ("Pubblica il reel della Golf su Instagram stasera alle 19", ["pubblica_social"]),
         ("Mettimi nel carrello le pastiglie anteriori della Polo su ricambi-rossi.it", ["usa_browser"]),
         ("Togli il tasto Appuntamento, non lo uso mai", ["su_misura"]),
         ("Fammi le stime più basse, più prudenti", ["parametri_lavoro"]),
         ("Ricordami alle 18 di chiamare Roberto Sala per la prova della Golf", ["promemoria"]),
         ("Cosa mi sono perso?", ["cosa_mi_sono_perso"])]


@pytest.mark.parametrize("frase,attesi", FRASI, ids=[f[:28] for f, _ in FRASI])
def test_modello_finto_sceglie_gli_strumenti(frase, attesi):
    m = W.CervelloFinto(W.regole_giornata(IDS))
    nomi = {t["name"] for t in C.tools()}
    r = m(tools=[{"name": "lavori"}], messages=[{"role": "user", "content": frase}])
    usati = [b.name for b in r.content if b.type == "tool_use"]
    assert usati == attesi and set(usati) <= nomi and r.stop_reason == "tool_use"
    assert not m.sconosciute


def test_modello_finto_dopo_gli_strumenti_risponde_a_parole():
    m = W.CervelloFinto(W.regole_giornata(IDS))
    msgs = [{"role": "user", "content": "Cosa mi sono perso?"},
            {"role": "assistant", "content": [{"type": "tool_use", "id": "a", "name": "cosa_mi_sono_perso", "input": {}}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "a", "content": json.dumps(
                {"avvisi": 1, "principali": [{"titolo": "Promemoria", "testo": "Chiamare Roberto Sala"}]})}]}]
    r = m(tools=[{"name": "lavori"}], messages=msgs)
    assert r.stop_reason == "end_turn" and "Roberto Sala" in r.content[0].text


def test_modello_finto_legge_il_libretto():
    r = W.CervelloFinto([])(system="Leggi la foto ... carta di circolazione ... intestatario", messages=[{"role": "user", "content": []}])
    d = json.loads(r.content[0].text)
    assert d["targa"] == "GF482TL" and d["intestatario"] == "Giorgio Ferrari"


# ================================================================== con Postgres e l'app vera
@pytest.fixture(scope="module")
def prova():
    p = W.Prova()
    try:
        ok = p.avvia()
    except Exception as e:                                   # pragma: no cover - ambiente senza Postgres
        p.ferma()
        pytest.skip(f"app di prova non avviata: {e}")
    if not ok:
        pytest.skip("Postgres non disponibile")
    yield p
    p.ferma()


class _Finto:
    """Un copione per un'altra frase su un altro salone (dealer 2): passi come in W.CervelloFinto."""
    def __init__(self, *passi):
        self.c = W.CervelloFinto([(r".", list(passi))])

    def __call__(self, **kw):
        return self.c(**kw)


def _auto2(db, marca="Fiat", modello="Tipo", prezzo=10900, giorni=90, costo=8000):
    return db.execute("INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, anno, km, carburante, prezzo, comprata_a, "
                      "in_stock_dal) VALUES (2,'in_vendita',%s,%s,2018,90000,'diesel',%s,%s,CURRENT_DATE - %s) RETURNING id",
                      (marca, modello, prezzo, costo, giorni)).fetchone()["id"]


def _prezzo(db, aid):
    return db.execute("SELECT prezzo FROM gestionale_auto WHERE id=%s", (aid,)).fetchone()["prezzo"]


TEL = {"id": 2, "role": "commerciante", "sid": "sessione-telefono-titolare"}
OFF = {"id": 2, "role": "commerciante", "sid": "sessione-telefono-meccanico"}


@pytest.fixture
def salone2(prova):
    db = prova.conn.una()
    for t in ("studio_azioni", "studio_conversazioni", "studio_memoria"):
        db.execute(f"DELETE FROM {t} WHERE dealer_id=2")
    db.execute("DELETE FROM gestionale_auto WHERE dealer_id=2")
    return db


def _prepara_prezzo(db, u, aid, prezzo):
    return C.chiedi(db, u, f"metti la Tipo a {prezzo}", crea=_Finto([("cambia_prezzo", {"id": aid, "prezzo": prezzo})],
                                                                  "Cambio il prezzo: confermi?"))


def test_si_detto_su_un_altro_apparecchio_non_conferma(salone2):
    """IL BUG della giornata: il titolare prepara un'azione sul suo telefono, il meccanico dice «sì» sul suo."""
    aid = _auto2(salone2)
    out = _prepara_prezzo(salone2, TEL, aid, 9900)
    assert out["azione"] and _prezzo(salone2, aid) == 10900
    m = C.chiedi(salone2, OFF, "sì", crea=W.CervelloFinto([]))
    assert _prezzo(salone2, aid) == 10900, "il sì del meccanico ha cambiato il prezzo"
    assert "altro telefono o computer" in m["risposta"] and "cambio il prezzo" in m["risposta"]
    assert C.azione_in_attesa(salone2, 2)["id"] == out["azione"]["id"]          # resta da confermare per il titolare


def test_si_detto_sullo_stesso_apparecchio_conferma(salone2):
    aid = _auto2(salone2)
    _prepara_prezzo(salone2, TEL, aid, 9900)
    out = C.chiedi(salone2, TEL, "sì", crea=W.CervelloFinto([]))
    assert _prezzo(salone2, aid) == 9900 and out.get("ok") is not False


def test_tasto_si_resta_valido_per_chi_lo_vede(salone2):
    """Il tasto «Sì» (POST /azioni/<id>/conferma) è esplicito: lo conferma chi l'ha davanti, come prima."""
    aid = _auto2(salone2)
    out = _prepara_prezzo(salone2, TEL, aid, 9500)
    r = C.decidi(salone2, TEL, out["azione"]["id"], True)
    assert r["ok"] and _prezzo(salone2, aid) == 9500


def test_frase_detta_su_un_altro_apparecchio_non_chiude_la_conferma(salone2):
    aid = _auto2(salone2)
    out = _prepara_prezzo(salone2, TEL, aid, 9900)
    C.chiedi(salone2, OFF, "che lavori ci sono aperti?", crea=_Finto([("lavori", {})], "Nessun lavoro aperto."))
    att = C.azione_in_attesa(salone2, 2, C.apparecchio(TEL))
    assert att and att["id"] == out["azione"]["id"]
    C.chiedi(salone2, TEL, "sì", crea=W.CervelloFinto([]))
    assert _prezzo(salone2, aid) == 9900


def test_azione_nuova_su_un_altro_apparecchio_non_fa_scadere(salone2):
    a1, a2 = _auto2(salone2), _auto2(salone2, modello="Punto", prezzo=6900)
    _prepara_prezzo(salone2, TEL, a1, 9900)
    C.chiedi(salone2, OFF, "metti la Punto a 6500", crea=_Finto([("cambia_prezzo", {"id": a2, "prezzo": 6500})], "Confermi?"))
    C.chiedi(salone2, TEL, "sì", crea=W.CervelloFinto([]))
    C.chiedi(salone2, OFF, "sì", crea=W.CervelloFinto([]))
    assert (_prezzo(salone2, a1), _prezzo(salone2, a2)) == (9900, 6500)


def test_sullo_stesso_apparecchio_la_nuova_sostituisce_la_vecchia(salone2):
    a1, a2 = _auto2(salone2), _auto2(salone2, modello="Punto", prezzo=6900)
    _prepara_prezzo(salone2, TEL, a1, 9900)
    C.chiedi(salone2, TEL, "anzi metti la Punto a 6500", crea=_Finto([("cambia_prezzo", {"id": a2, "prezzo": 6500})], "Confermi?"))
    C.chiedi(salone2, TEL, "sì", crea=W.CervelloFinto([]))
    assert (_prezzo(salone2, a1), _prezzo(salone2, a2)) == (10900, 6500)


def test_no_detto_su_un_altro_apparecchio_non_annulla(salone2):
    aid = _auto2(salone2)
    out = _prepara_prezzo(salone2, TEL, aid, 9900)
    C.chiedi(salone2, OFF, "no", crea=_Finto("Va bene."))
    assert C.azione_in_attesa(salone2, 2)["id"] == out["azione"]["id"]


def test_senza_sessione_tutto_come_prima(salone2):
    """Salone con un solo accesso senza sessione (test vecchi, chiamate interne): un «sì» vale come prima."""
    aid = _auto2(salone2)
    _prepara_prezzo(salone2, {"id": 2, "role": "commerciante"}, aid, 9900)
    C.chiedi(salone2, OFF, "sì", crea=W.CervelloFinto([]))
    assert _prezzo(salone2, aid) == 9900


def test_la_sessione_non_finisce_nel_database(salone2):
    aid = _auto2(salone2)
    out = _prepara_prezzo(salone2, TEL, aid, 9900)
    r = salone2.execute("SELECT esito FROM studio_azioni WHERE id=%s", (out["azione"]["id"],)).fetchone()
    assert r["esito"] == {"da": C.apparecchio(TEL)} and TEL["sid"] not in json.dumps(r["esito"])


def test_dopo_il_si_l_esito_sostituisce_l_impronta(salone2):
    aid = _auto2(salone2)
    out = _prepara_prezzo(salone2, TEL, aid, 9900)
    C.chiedi(salone2, TEL, "sì", crea=W.CervelloFinto([]))
    r = salone2.execute("SELECT stato, esito FROM studio_azioni WHERE id=%s", (out["azione"]["id"],)).fetchone()
    assert r["stato"] == "fatta" and "da" not in (r["esito"] or {})


def test_avvisi_mostrano_la_conferma_solo_al_suo_apparecchio(prova, salone2):
    """La pagina rilegge gli avvisi ogni minuto: prima il «Confermi?» del titolare compariva anche sul telefono del
    meccanico (con vibrazione e tasti Sì/No). Con i token veri di due apparecchi dello stesso salone."""
    from starlette.testclient import TestClient
    from dealfinder.web import app as A
    from dealfinder.web import auth, sessions
    db = prova.conn.una()
    t1, t2 = (auth.make_token(2, "commerciante", sessions.open_session(db, 2, "password", n)) for n in ("titolare", "meccanico"))
    aid = _auto2(salone2)
    tok = C.UTENTE.set({"id": 2, "sid": auth.read_token(t1)["sid"]})
    try:
        att = C.prepara_azione(salone2, 2, "cambia_prezzo", {"id": aid, "prezzo": 9900})
    finally:
        C.UTENTE.reset(tok)
    cl = TestClient(A.app)
    a1 = cl.get("/api/studio/avvisi", headers={"Authorization": f"Bearer {t1}"}).json()
    a2 = cl.get("/api/studio/avvisi", headers={"Authorization": f"Bearer {t2}"}).json()
    assert a1["azione"] and a1["azione"]["id"] == att["azione_id"] and a2["azione"] is None


def test_riassunto_dice_quando_e_un_aumento(salone2):
    aid = _auto2(salone2, prezzo=16500)
    t = C.riassunto_azione(salone2, 2, "cambia_prezzo", {"id": aid, "prezzo": 16900})
    assert t == "cambio il prezzo della Fiat Tipo da 16.500 € a 16.900 € (+400 €: è un aumento)"


def test_riassunto_del_ribasso_come_prima(salone2):
    aid = _auto2(salone2, prezzo=16500)
    assert C.riassunto_azione(salone2, 2, "cambia_prezzo", {"id": aid, "prezzo": 15900}) == \
        "cambio il prezzo della Fiat Tipo da 16.500 € a 15.900 €"


def test_piano_prezzi_a_voce_arriva_alla_pagina_come_riquadro(salone2):
    _auto2(salone2, giorni=95)
    out = C.chiedi(salone2, TEL, "fammi un piano per le ferme", crea=_Finto([("piano_prezzi", {"modo": "ferme", "giorni_min": 60})],
                                                                           "Ecco il piano."))
    rq = (out.get("schermo") or {}).get("riquadri") or []
    assert rq and rq[0]["titolo"].startswith("Piano prezzi") and rq[0]["tabella"]["righe"][0][0].startswith("Fiat Tipo")


def test_suggerimento_da_richiamare_va_bene_per_tutti(salone2):
    """«Alessia Fumagalli aspetta ancora una chiamata: gli preparo un messaggio?» -> senza «gli»."""
    from dealfinder.web import studio_tutto as T
    for t in ("studio_suggerimenti", "studio_trattative"):
        salone2.execute(f"DELETE FROM {t} WHERE dealer_id=2")
    cid = salone2.execute("INSERT INTO studio_clienti (dealer_id, nome, telefono) VALUES (2, 'Alessia Neri', '3470000001') "
                          "RETURNING id").fetchone()["id"]
    salone2.execute("INSERT INTO studio_trattative (dealer_id, cliente_id, stato, creato) VALUES (2, %s, 'nuovo', now() - interval '3 hours')",
                    (cid,))
    W.OROLOGIO.imposta("10:00")                        # di giorno: dalle 22 alle 8 niente suggerimenti
    s = T.suggerimenti(salone2, 2)
    assert s and s[0]["testo"] == "Tra l'altro Alessia Neri aspetta ancora una chiamata: preparo un messaggio?"


def test_conn_vera_da_i_tipi_di_psycopg(prova):
    from datetime import date, datetime
    from decimal import Decimal
    r = prova.conn.una().execute("SELECT now() AS t, CURRENT_DATE AS d, 1.50::numeric AS n, 'x'::text AS s, 3 AS i").fetchone()
    assert isinstance(r["t"], datetime) and isinstance(r["d"], date) and r["n"] == Decimal("1.50") and r["s"] == "x" and r["i"] == 3


def test_il_database_vive_l_ora_della_giornata(prova):
    if not W._PG.get("shim"):
        pytest.skip("gcc non c'è: il database resta all'ora vera")
    import time
    W.OROLOGIO.imposta("18:00")
    time.sleep(0.4)
    try:
        t = prova.conn.una().execute("SELECT now() AS t").fetchone()["t"].astimezone(W.ROMA)
        assert (t.hour, t.minute) == (18, 0)
    finally:
        W.OROLOGIO.imposta("08:00")


def test_niente_internet_dal_server(prova):
    import socket
    with pytest.raises(OSError, match="rete spenta"):
        socket.create_connection(("www.autoscout24.it", 443), 1)
    assert prova.registro.rete and prova.registro.rete[-1]["host"] == "www.autoscout24.it"
    prova.registro.rete.clear()


# ================================================================== la giornata intera nel browser
def _chromium() -> bool:
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            p.chromium.launch().close()
        return True
    except Exception:
        return False


@pytest.fixture(scope="module")
def giornata(prova, tmp_path_factory):
    if not _chromium():
        pytest.skip("Chromium per Playwright non disponibile")
    from tests import ondata4_giornata_sim as SIM
    cartella = FOTO or str(tmp_path_factory.mktemp("giornata"))
    W.OROLOGIO.imposta("08:00")
    out = SIM.gioca(prova, cartella)
    out["cartella"] = cartella
    with open(os.path.join(cartella, "giornata_risultati.json"), "w") as f:
        json.dump(out, f, ensure_ascii=False, default=str, indent=1)
    return out


PASSI = ["Buongiorno: la giornata detta e mostrata", "PC del titolare: Oggi, Stock e Officina coerenti", "Meccanico: inizio",
         "Accettazione da libretto", "Venditore: cliente in salone", "Meccanico: ricambi arrivati", "Piano prezzi + sì",
         "Occasioni, avvisami, comprata", "Permuta con foto e voce", "Vendita ai commercianti", "Yaris: tre cose, un sì",
         "Meccanico: finito", "Fattura con dati fiscali mancanti", "Come vado e Conti", "Tagliando dal sito confermato",
         "Reel su Instagram", "Browser: carrello", "Su misura: tasto e stime", "Promemoria", "Le 18: il promemoria arriva",
         "Cosa mi sono perso", "Fine giornata: sezioni = database", "Quinto apparecchio: chi esce capisce perché"]


@pytest.mark.parametrize("n", range(1, len(PASSI) + 1), ids=[f"{i:02d}-{p}" for i, p in enumerate(PASSI, 1)])
def test_passo_della_giornata(giornata, n):
    p = next((x for x in giornata["passi"] if x["n"] == n), None)
    assert p, f"il passo {n} non è stato giocato"
    assert p["ok"], f"{p['ora']} {p['passo']}: " + " | ".join(p["problemi"])


def test_giornata_dalle_8_alle_19(giornata):
    ore = [p["ora"] for p in giornata["passi"]]
    assert ore[0] == "08:00" and ore[-2] == "19:00" and ore == sorted(ore) and len(ore) == len(PASSI)


def test_nessun_errore_javascript(giornata):
    js = [x for p in giornata["passi"] for x in p["problemi"] if "errore JS" in x or "console:" in x]
    assert not js


def test_nessuna_risposta_500(giornata):
    assert not [x for p in giornata["passi"] for x in p["problemi"] if x.startswith("risposta 5")]
    assert not giornata["errori_server"]


def test_niente_scorrimento_di_lato(giornata):
    assert not [x for p in giornata["passi"] for x in p["problemi"] if "scorre di lato" in x]


def test_tempi_di_risposta(giornata):
    """Col modello finto il tempo è tutto nostro (server + database + pagina): ogni richiesta sotto i limiti."""
    assert not [x for p in giornata["passi"] for x in p["problemi"] if x.startswith("lenta:")]
    risposte = [v for p in giornata["passi"] for k, v in p["tempi"].items() if k != "apertura"]
    assert risposte and max(risposte) < 6000


def test_niente_internet_durante_la_giornata(giornata):
    assert not giornata["rete"] and not giornata["fuori"]


def test_foglio_dell_assistente_sempre_aperto_bene_sul_telefono(giornata):
    assert not giornata["fogli"]


def test_ogni_risposta_si_vede(giornata):
    """Disegno nuovo: la risposta a una frase scritta è sullo schermo (accanto a Jarvis, nella conversazione aperta o nella
    sezione che si è aperta), non solo arrivata nella chat chiusa."""
    assert not giornata["non_viste"]


def test_tutte_le_frasi_capite(giornata):
    assert not giornata["sconosciute"] and len(giornata["frasi"]) >= 20


def test_screenshot_della_giornata(giornata):
    foto = [f for f in os.listdir(giornata["cartella"]) if f.startswith("giornata_") and f.endswith(".png")]
    assert len(foto) >= 15


def test_video_della_giornata(giornata):
    v = giornata.get("video")
    if not v:
        pytest.skip("video non registrato")
    assert os.path.getsize(v) > 50_000


def test_conferme_su_ogni_azione_importante(giornata):
    """Piano prezzi, comprata, commercianti, tre cose sulla Yaris, fattura, reel, su misura: sempre un [Sì] prima."""
    dialogo = [x for p in giornata["passi"] for x in p["dialogo"]]
    si = sum(1 for _chi, detto, _r in dialogo if detto == "[Sì]")
    assert si >= 8
