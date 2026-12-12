"""Ondata 3, area "online" (1/3): sito del salone (sito_salone, sito_contenuti, studio_sito) e portali (studio_portali).

Ogni bug trovato ha qui il test che lo riproduceva (vedi i commenti "ondata 3" nel codice):
  * prezzi dell'officina detti dal modello come numero (99.9 diventava 999 €), "1.200,50 €", testo strano;
  * "togli la promo/FAQ/articolo/prezzo X" toglieva TUTTI quelli che contenevano la parola;
  * titoli/descrizioni per Google uguali su due pagine; due auto gemelle con lo stesso <title>;
  * fasce orarie sovrapposte accettate; "fine settimana" / "dal venerdì al lunedì" non capiti;
  * JSON-LD con "brand": {"name": null}; chip "Fiat None" nella pagina della marca;
  * moduli: JSON non oggetto = errore 500, modulo di una pagina tolta che riceve ancora, doppio invio = doppia richiesta;
  * pubblica: il sì valeva anche per modifiche fatte DOPO il riassunto; annulla con versione sbagliata = 500, annulla
    dopo un'altra pubblicazione, bozza buttata in silenzio;
  * portali: "rimettila su Subito" mentre era in coda per essere tolta = secondo annuncio; "si": "false" valeva sì.
Postgres vero (tests/pg_vero): se non c'è, i test che lo usano si saltano."""
from __future__ import annotations

import datetime
import json
import re

import pytest

from dealfinder.web import sito_contenuti as SC
from dealfinder.web import sito_salone as SS
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_sito as SI

OGGI = datetime.date.today()


# ================================================================== sito_contenuti (senza database)
@pytest.mark.parametrize("detto,euro", [
    (99, 99), (99.9, 100), (129.0, 129), ("99,90", 100), ("1.200", 1200), ("1.200,50 €", 1200), ("€ 129", 129),
    ("12.500", 12500), ("89 euro", 89), ("  45 ", 45)])
def test_prezzo_officina_letto_bene(detto, euro):
    assert SC._euro(detto) == euro


@pytest.mark.parametrize("detto", ["abc", "", "inf", "nan", "-5", True, float("inf"), "1e9x"])
def test_prezzo_officina_strano_rifiutato(detto):
    with pytest.raises(ValueError):
        SC._euro(detto)


def test_prezzo_officina_dal_modello_non_moltiplica_per_dieci():
    # prima: str(99.9) -> "99.9" -> tolti i punti -> 999 €
    c, nota = SC.applica({}, "prezzo_officina", {"servizio": "Tagliando", "prezzo": 99.9})
    assert c["prezzi_officina"] == [{"nome": "Tagliando", "da": 100}] and "da 100 €" in nota
    c, _ = SC.applica(c, "prezzo_officina", {"servizio": "Freni", "prezzo": "1.250"})
    assert c["prezzi_officina"][-1]["da"] == 1250
    with pytest.raises(SC.NonValido):
        SC.applica(c, "prezzo_officina", {"servizio": "Gomme", "prezzo": "tanto"})
    with pytest.raises(SC.NonValido):
        SC.applica(c, "prezzo_officina", {"servizio": "Gomme", "prezzo": 0})


def _con_promo():
    fino = (OGGI + datetime.timedelta(days=10)).strftime("%d/%m/%Y")
    c, _ = SC.applica({}, "promo_aggiungi", {"testo": "Tagliando scontato", "fino_al": fino})
    c, _ = SC.applica(c, "promo_aggiungi", {"testo": "Tagliando e gomme", "fino_al": fino})
    return c


def test_promo_togli_ambigua_chiede_quale():
    c = _con_promo()
    with pytest.raises(SC.NonValido, match="più d'una"):
        SC.applica(c, "promo_togli", {"testo": "tagliando"})
    c2, _ = SC.applica(c, "promo_togli", {"testo": "gomme"})
    assert [p["testo"] for p in c2["promo"]] == ["Tagliando scontato"]
    c3, _ = SC.applica(c, "promo_togli", {"testo": "tagliando scontato"})        # uguale: niente dubbi
    assert [p["testo"] for p in c3["promo"]] == ["Tagliando e gomme"]
    c4, nota = SC.applica(c, "promo_togli", {})
    assert c4["promo"] == [] and nota == "tutte le promozioni tolte"


def test_faq_togli_ambigua_e_esatta():
    c, _ = SC.applica({}, "faq_aggiungi", {"domanda": "Fate la permuta?", "risposta": "Sì."})
    c, _ = SC.applica(c, "faq_aggiungi", {"domanda": "Fate la permuta anche di moto?", "risposta": "No."})
    with pytest.raises(SC.NonValido, match="più d'una"):
        SC.applica(c, "faq_togli", {"domanda": "permuta"})
    c2, _ = SC.applica(c, "faq_togli", {"domanda": "Fate la permuta?"})
    assert [x["d"] for x in c2["faq"]] == ["Fate la permuta anche di moto?"]
    with pytest.raises(SC.NonValido):
        SC.applica(c, "faq_togli", {"domanda": ""})


def test_articolo_togli_non_toglie_tutto():
    testo = "Un paragrafo utile per chi compra. " * 20
    c, _ = SC.applica({}, "articolo", {"titolo": "Auto usata: come sceglierla", "testo": testo})
    c, _ = SC.applica(c, "articolo", {"titolo": "Auto usata: i documenti", "testo": testo})
    with pytest.raises(SC.NonValido, match="più d'una"):
        SC.applica(c, "articolo_togli", {"titolo": "auto usata"})
    c2, _ = SC.applica(c, "articolo_togli", {"titolo": "documenti"})
    assert [x["titolo"] for x in c2["articoli"]] == ["Auto usata: come sceglierla"]


def test_prezzo_officina_togli_ambiguo():
    c, _ = SC.applica({}, "prezzo_officina", {"servizio": "Tagliando base", "prezzo": 99})
    c, _ = SC.applica(c, "prezzo_officina", {"servizio": "Tagliando completo", "prezzo": 189})
    with pytest.raises(SC.NonValido, match="più d'una"):
        SC.applica(c, "prezzo_officina_togli", {"servizio": "tagliando"})
    c2, _ = SC.applica(c, "prezzo_officina_togli", {"servizio": "completo"})
    assert [x["nome"] for x in c2["prezzi_officina"]] == ["Tagliando base"]


def test_seo_titoli_e_descrizioni_unici_tra_le_pagine():
    c, _ = SC.applica({}, "seo", {"pagina": "home", "titolo": "WRC Auto Sesto", "descrizione": "Auto usate a Sesto"})
    with pytest.raises(SC.NonValido, match="titolo c'è già"):
        SC.applica(c, "seo", {"pagina": "auto", "titolo": "wrc auto sesto"})
    with pytest.raises(SC.NonValido, match="descrizione c'è già"):
        SC.applica(c, "seo", {"pagina": "officina", "titolo": "Officina WRC", "descrizione": "AUTO USATE A SESTO"})
    c, _ = SC.applica(c, "seo", {"pagina": "home", "titolo": "WRC Auto Sesto"})          # la stessa pagina: va bene
    c, _ = SC.applica(c, "seo", {"pagina": "officina", "titolo": "Officina WRC Sesto"})
    assert SC.seo(c, "officina")["titolo"] == "Officina WRC Sesto"


def test_testi_con_codice_rifiutati_e_link_promo_solo_interni():
    for v in ("<script>alert(1)</script>", "< / ScRiPt >", "<iframe src=x>", "<style>body{}</style>"):
        with pytest.raises(SC.NonValido):
            SC.applica({}, "testo", {"chiave": "chi siamo", "valore": v})
    for link in ("javascript:alert(1)", "//evil.example", "https://evil.example", "/ok\"onmouseover=x"):
        with pytest.raises(SC.NonValido):
            SC.applica({}, "promo_aggiungi", {"testo": "x", "fino_al": "31/12/2099", "link": link})


# ================================================================== orari
@pytest.mark.parametrize("fasce", [[["09:00", "13:00"], ["12:00", "15:00"]], [["9", "12"], ["8", "10"]],
                                   [["09:00", "19:00"], ["15:00", "16:00"]]])
def test_fasce_sovrapposte_rifiutate(fasce):
    with pytest.raises(ValueError, match="sovrappongono"):
        SS.pulisci_orari({"1": fasce})


def test_fasce_attaccate_e_in_disordine_vanno_bene():
    assert SS.pulisci_orari({"2": [["15:00", "19:00"], ["9", "12:30"]]}) == {"2": [["09:00", "12:30"], ["15:00", "19:00"]]}
    assert SS.pulisci_orari({"3": [["09:00", "13:00"], ["13:00", "18:00"]]})["3"][1] == ["13:00", "18:00"]


@pytest.mark.parametrize("detto,giorni", [("fine settimana", {"6", "7"}), ("il weekend", {"6", "7"}), ("nel fine settimana", {"6", "7"}),
                                          ("dal venerdì al lunedì", {"5", "6", "7", "1"}), ("sab-lun", {"6", "7", "1"}),
                                          ("dal lunedì al venerdì", {"1", "2", "3", "4", "5"}), ("tutti i giorni", set("1234567")),
                                          ("lunedì e mercoledì", {"1", "3"})])
def test_orari_a_voce_giorni(detto, giorni):
    assert set(SS.leggi_orari_a_voce(detto, "9-12")) == giorni


def test_orari_a_voce_fasce_parlate_e_errori():
    o = SS.leggi_orari_a_voce("sabato", "dalle 9 alle 12:30 e dalle 15 alle 18")
    assert o == {"6": [["09:00", "12:30"], ["15:00", "18:00"]]}
    with pytest.raises(ValueError, match="sovrappongono"):
        SS.leggi_orari_a_voce("sabato", "9-13, 12-15")
    with pytest.raises(ValueError):
        SS.leggi_orari_a_voce("boh", "9-12")
    with pytest.raises(ValueError):
        SS.leggi_orari_a_voce("sabato", "")


# ================================================================== pagine e dati strutturati (senza database)
def _sito(**sal):
    base = {"dealer_id": 1, "slug": "wrc-auto", "nome": "WRC Auto", "comune": "Sesto San Giovanni", "provincia": "MI",
            "telefono": "348 123 4567", "indirizzo": "Viale Italia 10", "indicizzabile": True}
    return SS.Sito({**base, **sal}, {"_ha": True, "nuovo_sito_dal": "2026-12-01"})


def test_ld_auto_senza_null():
    d = SS.ld_auto(_sito(), {"id": 7, "marca": None, "modello": None, "prezzo": 9900, "km": 10, "foto": []})
    assert "brand" not in d and "model" not in d and "null" not in json.dumps(d)
    d = SS.ld_auto(_sito(), {"id": 7, "marca": "Fiat", "modello": "Panda", "prezzo": None, "foto": []})
    assert d["brand"]["name"] == "Fiat" and "offers" not in d


@pytest.mark.parametrize("cattivo", ["</script><script>alert(1)</script>", "<!--", "</SCRIPT >", "]]><img src=x onerror=1>"])
def test_jsonld_non_si_puo_chiudere(cattivo):
    t = SS._jsonld({"name": cattivo, "description": cattivo})
    corpo = t[len('<script type="application/ld+json">'):-len("</script>")]
    assert "<" not in corpo and ">" not in corpo and json.loads(corpo)["name"] == cattivo


def test_pagina_marca_senza_chip_none():
    s = _sito()
    auto = [{"id": 1, "marca": "Fiat", "modello": "Panda", "prezzo": 7900, "foto_id": []},
            {"id": 2, "marca": "Fiat", "modello": None, "prezzo": 6900, "foto_id": []},
            {"id": 3, "marca": "Fiat", "modello": "Tipo", "prezzo": 8900, "foto_id": []}]
    h = SS.pagina_gruppo(s, auto, "Fiat", None, "/marca/fiat")
    assert "None" not in h and "/marca/fiat/none" not in h and "Fiat Panda (1)" in h


def test_auto_gemelle_hanno_titoli_diversi():
    s = _sito()
    a = {"id": 11, "marca": "Fiat", "modello": "Panda", "versione": "1.2", "anno": 2018, "km": 60000, "prezzo": 7900, "foto": [], "foto_id": []}
    b = {**a, "id": 12, "km": 75000}
    c = {**a, "id": 13}                                                      # anche i km uguali: il riferimento
    tit = lambda h: re.search(r"<title>(.*?)</title>", h).group(1)          # noqa: E731
    ta, tb = tit(SS.pagina_auto(s, a, [a, b])), tit(SS.pagina_auto(s, b, [a, b]))
    assert ta != tb and "60.000 km" in ta and "75.000 km" in tb
    tc = tit(SS.pagina_auto(s, c, [a, c]))
    assert "Rif. 13" in tc and tit(SS.pagina_auto(s, a, [a, c])) != tc
    solo = tit(SS.pagina_auto(s, a, [a]))                                    # nessuna gemella: titolo di sempre
    assert solo.startswith("Fiat Panda 1.2 2018 usata a Sesto San Giovanni · 7.900 €")
    d = re.search(r'<meta name="description" content="([^"]*)"', SS.pagina_auto(s, a, [a])).group(1)
    assert "Rif. 11" in d


# ================================================================== Postgres vero: sito
from tests.test_studio_comodo_sito import _Amb, _db, _ld, _prepara  # noqa: E402


def _pg():
    if _db() is None:
        pytest.skip("Postgres per i test non disponibile")


def _richieste(db, did=1):
    return db.execute("SELECT count(*) AS n FROM gestionale_richieste WHERE dealer_id=%s", (did,)).fetchone()["n"]


BASE = {"nome": "Mario Bianchi", "telefono": "333 1234567", "consenso": "1"}


@pytest.mark.parametrize("corpo", [[1, 2, 3], "ciao", 42, None])
def test_modulo_json_non_oggetto_non_rompe(corpo):
    _pg()
    with _Amb() as (c, db):
        _prepara(db)
        r = c.post("/salone/wrc-auto/modulo/contatto", content=json.dumps(corpo), headers={"content-type": "application/json"})
        assert r.status_code == 400 and "consenso" in r.text
        assert _richieste(db) == 0


def test_modulo_di_una_pagina_tolta_non_riceve():
    _pg()
    with _Amb() as (c, db):
        _prepara(db)
        db.execute("UPDATE studio_sito SET contenuti='{\"spente\": [\"permuta\", \"officina\"]}'::jsonb WHERE dealer_id=1")
        g = (OGGI + datetime.timedelta(days=2)).isoformat()
        assert c.post("/salone/wrc-auto/modulo/permuta", data={**BASE, "marca": "Opel", "modello": "Corsa"}).status_code == 404
        assert c.post("/salone/wrc-auto/modulo/tagliando", data={**BASE, "giorno": g, "ora": "09:00"}).status_code == 404
        assert c.get("/salone/wrc-auto/permuta").status_code == 404
        assert c.post("/salone/wrc-auto/modulo/contatto", data={**BASE, "messaggio": "ciao"}).status_code == 201
        assert _richieste(db) == 1


def test_doppio_invio_una_sola_richiesta():
    _pg()
    with _Amb() as (c, db):
        _prepara(db)
        for _ in range(3):
            r = c.post("/salone/wrc-auto/modulo/contatto", data={**BASE, "messaggio": "Avete SUV?"})
            assert r.status_code == 201
        assert "già ricevuta" in r.text
        assert _richieste(db) == 1
        assert db.execute("SELECT count(*) AS n FROM studio_avvisi WHERE dealer_id=1 AND tipo='sito'").fetchone()["n"] == 1
        c.post("/salone/wrc-auto/modulo/contatto", data={**BASE, "messaggio": "E station wagon?"})      # un'altra domanda
        assert _richieste(db) == 2


def test_tagliando_in_due_giorni_diversi_non_e_un_doppione():
    _pg()
    with _Amb() as (c, db):
        _prepara(db)
        for d in (2, 3):
            g = (OGGI + datetime.timedelta(days=d)).isoformat()
            assert c.post("/salone/wrc-auto/modulo/tagliando", data={**BASE, "giorno": g, "ora": "09:00"}).status_code == 201
        assert _richieste(db) == 2
        # stessa persona, stesso numero, altro salone: è un'altra richiesta (isolamento)
        assert c.post("/salone/altro-salone/modulo/contatto", data={**BASE, "messaggio": "x"}).status_code == 201
        assert _richieste(db, 2) == 1


def test_robot_e_limite_per_indirizzo():
    _pg()
    from dealfinder.web import gestionale_rata as GR
    with _Amb() as (c, db):
        _prepara(db)
        assert c.post("/salone/wrc-auto/modulo/contatto", data={**BASE, "messaggio": "x", "sito": "http://spam"}).status_code == 201
        assert _richieste(db) == 0                                            # la trappola: finge ok, non salva
        for i in range(GR.RICHIESTE_IP_ORA):
            assert c.post("/salone/wrc-auto/modulo/contatto", data={**BASE, "messaggio": f"domanda {i}"}).status_code == 201
        r = c.post("/salone/wrc-auto/modulo/contatto", data={**BASE, "messaggio": "ancora"})
        assert r.status_code == 429 and _richieste(db) == GR.RICHIESTE_IP_ORA


def test_xss_nei_testi_del_salone_sempre_scappati():
    _pg()
    cattivo = '"><img src=x onerror=alert(1)><script>alert(2)</script>'
    with _Amb() as (c, db):
        ids = _prepara(db)
        db.execute("UPDATE gestionale_saloni SET nome=%s, indirizzo=%s WHERE dealer_id=1", ("WRC " + cattivo, "Via " + cattivo))
        db.execute("UPDATE studio_sito SET chi_siamo=%s, email_pubblica='info@wrc.it', "
                   "contenuti=%s::jsonb WHERE dealer_id=1",
                   (cattivo, json.dumps({"faq": [{"d": cattivo, "r": cattivo}], "pagine": [{"slug": "noleggio", "titolo": cattivo,
                                                                                           "testo": cattivo, "menu": True}]})))
        db.execute("UPDATE gestionale_auto SET descrizione=%s, colore=%s WHERE id=%s", (cattivo, cattivo, ids["golf"]))
        for p in ("", "/auto", f"/auto/{ids['golf']}", "/officina", "/contatti", "/privacy", "/noleggio", "/marca/volkswagen"):
            r = c.get("/salone/wrc-auto" + p, follow_redirects=True)
            assert r.status_code == 200, p
            assert "<img src=x" not in r.text and "<script>alert" not in r.text, p
            for blocco in _ld(r.text):                                         # il JSON-LD resta valido e con i testi giusti
                assert isinstance(blocco, dict) and blocco.get("@context") == "https://schema.org"


def _tutte_le_pagine(c):
    import xml.etree.ElementTree as ET
    from urllib.parse import urlsplit
    x = ET.fromstring(c.get("/salone/wrc-auto/sitemap.xml").content)
    ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    return [urlsplit(u.findtext(ns + "loc")).path for u in x.findall(ns + "url")]


def _nessun_null(v):
    if isinstance(v, dict):
        return all(x is not None and _nessun_null(x) for x in v.values())
    if isinstance(v, list):
        return all(_nessun_null(x) for x in v)
    return True


def test_seo_titoli_e_descrizioni_unici_su_tutto_il_sito_e_jsonld_valido():
    _pg()
    with _Amb() as (c, db):
        ids = _prepara(db)
        # due Golf gemelle (stesso modello, anno, prezzo e km) e un'auto senza modello
        db.execute("INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, versione, anno, km, carburante, cambio, prezzo) "
                   "SELECT dealer_id, stato, marca, modello, versione, anno, km, carburante, cambio, prezzo FROM gestionale_auto WHERE id=%s",
                   (ids["golf"],))
        db.execute("INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, anno, km, prezzo) VALUES (1, 'in_vendita', 'Fiat', '', 2015, 120000, 4900)")
        C.esegui(db, {"id": 1}, "sito_modifica", {"operazione": "articolo", "titolo": "Come scegliere un'auto usata",
                                                  "testo": "Guarda il libretto dei tagliandi. " * 20})
        C.esegui(db, {"id": 1}, "sito_modifica", {"operazione": "citta_aggiungi", "citta": "Monza"})
        C.esegui(db, {"id": 1}, "sito_modifica", {"operazione": "pagina_aggiungi", "titolo": "Noleggio", "testo": "Noleggio a breve."})
        SI.pubblica(db, 1, {})
        pagine = _tutte_le_pagine(c)
        assert len(pagine) >= 10
        titoli, descr = {}, {}
        for p in pagine:
            r = c.get(p)
            assert r.status_code == 200, p
            t = re.search(r"<title>(.*?)</title>", r.text).group(1)
            d = re.search(r'<meta name="description" content="([^"]*)"', r.text).group(1)
            assert t not in titoli, (p, titoli.get(t))
            assert d not in descr, (p, descr.get(d))
            titoli[t], descr[d] = p, p
            for blocco in _ld(r.text):
                assert blocco.get("@context") == "https://schema.org" and blocco.get("@type") and _nessun_null(blocco), (p, blocco)
        assert "None" not in c.get("/salone/wrc-auto/marca/fiat").text


def test_pubblica_vale_solo_per_la_bozza_del_riassunto():
    _pg()
    with _Amb() as (c, db):
        _prepara(db)
        C.esegui(db, {"id": 1}, "sito_modifica", {"operazione": "stile", "colore": "blu"})
        az = C.prepara_azione(db, 1, "sito_pubblica", {})
        assert az["argomenti"]["bozza_firma"] and "colore blu" in az["riassunto"]
        # dopo il riassunto arriva un'altra modifica: il sì di prima non la pubblica
        C.esegui(db, {"id": 1}, "sito_modifica", {"operazione": "testo", "chiave": "home_titolo", "valore": "Titolo mai visto"})
        r = C.decidi(db, {"id": 1}, az["azione_id"], True)
        assert not r.get("ok") and "è cambiata" in (r.get("errore") or r.get("risposta") or "")
        assert "Titolo mai visto" not in c.get("/salone/wrc-auto").text
        az = C.prepara_azione(db, 1, "sito_pubblica", {})
        assert "titolo della home" in az["riassunto"]
        assert C.decidi(db, {"id": 1}, az["azione_id"], True)["ok"]
        assert "Titolo mai visto" in c.get("/salone/wrc-auto").text


def test_annulla_versione_strana_o_superata():
    _pg()
    with _Amb() as (c, db):
        _prepara(db)
        for col in ("blu", "rosso"):
            C.esegui(db, {"id": 1}, "sito_modifica", {"operazione": "stile", "colore": col})
            SI.pubblica(db, 1, {})
        with pytest.raises(D.Errore):
            SI.annulla(db, 1, {"versione": "abc"})
        az = C.prepara_azione(db, 1, "sito_annulla", {})
        vecchia = az["argomenti"]["versione"]
        C.esegui(db, {"id": 1}, "sito_modifica", {"operazione": "stile", "colore": "verde"})
        SI.pubblica(db, 1, {})                                                # un'altra pubblicazione dopo il riassunto
        with pytest.raises(D.Errore, match="un'altra modifica"):
            SI.annulla(db, 1, {"versione": vecchia})
        assert "--acc:#0f5c4a" in c.get("/salone/wrc-auto").text             # verde resta


def test_annulla_dice_che_butta_la_bozza():
    _pg()
    with _Amb() as (c, db):
        _prepara(db)
        C.esegui(db, {"id": 1}, "sito_modifica", {"operazione": "stile", "colore": "blu"})
        SI.pubblica(db, 1, {})
        _a, frase = SI.prepara_annulla(db, 1, {})
        assert "bozza" not in frase
        C.esegui(db, {"id": 1}, "sito_modifica", {"operazione": "testo", "chiave": "home_titolo", "valore": "Prova"})
        _a, frase = SI.prepara_annulla(db, 1, {})
        assert "in bozza non ancora pubblicate si buttano" in frase


def test_venduta_da_tempo_410_e_isolamento_scheda():
    _pg()
    with _Amb() as (c, db):
        ids = _prepara(db)
        r = c.get(f"/salone/wrc-auto/auto/{ids['vecchia']}-fiat-tipo")
        assert r.status_code == 410 and r.headers["x-robots-tag"].startswith("noindex") and "venduta" in r.text
        assert c.get(f"/salone/altro-salone/auto/{ids['vecchia']}-fiat-tipo").status_code == 404     # non è sua
        assert c.get("/salone/wrc-auto/auto/12345678901234-x").status_code == 404
        assert c.get("/salone/wrc-auto/auto/abc").status_code == 404


def test_orari_sovrapposti_rifiutati_da_studio():
    _pg()
    with _Amb() as (c, db):
        _prepara(db)
        r = c.post("/api/studio/sito/impostazioni", json={"orari": {"salone": {"1": [["09:00", "13:00"], ["12:00", "18:00"]]}}})
        assert r.status_code == 400 and "sovrappongono" in r.text
        out = C.prepara_azione(db, 1, "sito_orari", {"giorni": "fine settimana", "fasce": "9-12:30"})
        assert "Sabato 09:00–12:30" in out["riassunto"] and "Domenica 09:00–12:30" in out["riassunto"]


# ================================================================== Postgres vero: portali
from tests.test_studio_comodo_portali import _auto, _canali, pg  # noqa: E402,F401


def test_rimettila_mentre_e_in_coda_per_toglierla_niente_doppio_annuncio(pg):
    from dealfinder.web import studio_portali as SP
    db = pg["db"]
    aid = _auto(db)
    db.execute("INSERT INTO gestionale_canali (auto_id, dealer_id, portale, stato, url, prezzo) VALUES "
               "(%s, 1, 'subito', 'pubblicato', 'https://www.subito.it/auto/x.htm', 14900)", (aid,))
    SP.togli(db, 1, {"id": aid, "portali": ["subito"]})
    assert _canali(db, aid) == {"subito": "togliere"}
    out = SP.pubblica(db, 1, {"id": aid, "portali": ["subito"]})
    assert out["gia"] == ["Subito"] and out["in_coda"] == [] and "c'era già" in out["frase"]
    assert _canali(db, aid) == {"subito": "pubblicato"}
    from dealfinder.web import gestionale_canali as GC
    d = pg["c"].get("/api/studio/portali/coda?k=" + GC.chiave_estensione(1)).json()
    assert d["togli"] == [] and d["pubblica"] == []


def test_usa_portale_si_falso_come_testo(pg):
    from dealfinder.web import studio_portali as SP
    db = pg["db"]
    SP.usa(db, 1, {"portale": "subito"})
    assert "subito" in SP.collegamenti(db, 1)
    SP.usa(db, 1, {"portale": "subito", "si": "false"})
    assert "subito" not in SP.collegamenti(db, 1)
    SP.usa(db, 1, {"portale": "subito", "si": "sì"})
    assert "subito" in SP.collegamenti(db, 1)
    with pytest.raises(D.Errore):
        SP.usa(db, 1, {"portale": "ebay"})


def test_mobilede_finto_che_rifiuta_resta_in_errore_e_non_segna_pubblicato(pg):
    from dealfinder.web import studio_portali as SP
    db, api = pg["db"], pg["api"]
    aid = _auto(db)
    SP.salva_chiave(db, 1, {"portale": "mobilede", "utente": "u", "password": "p", "cliente": "123"})
    api.ok = False
    out = SP.pubblica(db, 1, {"id": aid, "portali": ["mobilede"]})
    assert out["api"] == [] and "mobile.de" in out["errori"] and "non è andata" in out["frase"]
    assert "mobilede" not in _canali(db, aid)
    assert SP.collegamenti(db, 1)["mobilede"]["stato"] == "errore"


def test_feed_privato_token_sbagliato_e_niente_targa(pg):
    from dealfinder.web import studio_portali as SP
    db, c = pg["db"], pg["c"]
    _auto(db)
    out = SP.crea_feed(db, 1, {})
    tok = out["stock_xml"].rsplit("/", 1)[1].split(".")[0]
    r = c.get(f"/api/studio/portali/feed/{tok}.xml")
    assert r.status_code == 200 and "AB123CD" not in r.text and "WVWZZZ" not in r.text and "noindex" in r.headers["x-robots-tag"]
    assert c.get(f"/api/studio/portali/feed/{tok[:-1]}x.xml").status_code == 404
    assert c.get(f"/api/studio/portali/feed/{tok}.json").status_code == 404
    assert c.get("/api/studio/portali/feed/corto.csv").status_code == 404
    nuovo = SP.crea_feed(db, 1, {})                                         # link nuovo: il vecchio smette di andare
    assert c.get(f"/api/studio/portali/feed/{tok}.xml").status_code == 404
    assert c.get("/api/studio/portali/feed/" + nuovo["stock_csv"].rsplit("/", 1)[1]).status_code == 200
