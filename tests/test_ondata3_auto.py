"""Ondata 3, area "auto": Occasioni del deal finder in Studio (studio_auto) e gusti applicati alle occasioni.

Casi limite: marche scritte male, prezzi e km detti a voce ("20 mila", "15k", "150.000 km"), minimo e massimo scambiati,
cambio detto in tanti modi, auto senza prezzo / senza foto / km nulli, date con fusi diversi, avvisi di notte, abbonamento
mancante, isolamento tra saloni, "comprata" due volte (anche due tocchi insieme), numeri privati mai esposti, scelte di
«Su misura» (prudenza e marche escluse) anche negli avvisi delle ricerche salvate. Con Postgres vero (tests/pg_vero)
attraverso il fixture di test_studio_comodo_auto; senza Postgres quei test si saltano."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from dealfinder.web import app as A
from dealfinder.web import gestionale as G
from dealfinder.web import gestionale_comprata as GC
from dealfinder.web import studio_auto as SAU
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_gusti as GU
from tests.test_studio_comodo_auto import SITO, TEL, _auto, _jarvis, _senza_numero, client, db  # noqa: F401

ITEMS = [{"marca": m, "modello": mo} for m, mo in (
    ("Volkswagen", "Golf"), ("Mercedes-Benz", "Classe A"), ("Citroën", "C3"), ("Peugeot", "208"), ("BMW", "Serie 1"),
    ("Fiat", "Panda"), ("Fiat", "500"), ("Ford", "Focus"), ("Alfa Romeo", "Giulietta"), ("Land Rover", "Range Rover Evoque"))]


# ================================================================== 1. filtri detti a voce (senza database)
@pytest.mark.parametrize("detto,marca", [
    ("mercedes", "Mercedes-Benz"), ("Mercedes", "Mercedes-Benz"), ("mercedez", "Mercedes-Benz"),
    ("volksvagen", "Volkswagen"), ("wolkswagen", "Volkswagen"), ("vw", "Volkswagen"), ("peugot", "Peugeot"),
    ("pegeout", "Peugeot"), ("citroen", "Citroën"), ("CITROËN", "Citroën"), ("alfa", "Alfa Romeo"), ("b.m.w.", "BMW")])
def test_marche_scritte_male_trovano_la_marca_del_sito(detto, marca):
    assert SAU.filtri_da({"marca": detto}, ITEMS)["marche"] == [marca]


@pytest.mark.parametrize("detto", ["fort", "xyz", "bmv", "opel", "zz"])
def test_marca_sconosciuta_non_diventa_una_marca_a_caso(detto):
    m = SAU.filtri_da({"marca": detto}, ITEMS)["marche"]
    assert m and m[0] not in {x["marca"] for x in ITEMS}


@pytest.mark.parametrize("detto,marca,modello", [("golf", "Volkswagen", "Golf"), ("panda", "Fiat", "Panda"),
                                                 ("evoque", "Land Rover", "Range Rover Evoque"), ("500", "Fiat", "500")])
def test_modello_detto_come_marca(detto, marca, modello):
    f = SAU.filtri_da({"marca": detto}, ITEMS)
    assert (f["marche"], f["modello"]) == ([marca], modello)


@pytest.mark.parametrize("detto,euro", [("20 mila", 20000), ("15k", 15000), ("15.000", 15000), ("12.500 €", 12500),
                                         (15000, 15000), ("quindicimila", 15000), ("13,5 mila", 13500), ("8000", 8000)])
def test_prezzo_massimo_detto_in_tanti_modi(detto, euro):
    assert SAU.filtri_da({"prezzo_max": detto}, ITEMS)["max"] == euro


@pytest.mark.parametrize("detto", ["boh", "", None, "-5000", True])
def test_prezzo_senza_senso_non_mette_un_filtro_inventato(detto):
    assert SAU.filtri_da({"prezzo_max": detto}, ITEMS)["max"] is None


@pytest.mark.parametrize("detto,km", [("150.000 km", 150000), ("150mila", 150000), (150000, 150000), ("80 000 km", 80000)])
def test_km_massimi_detti_in_tanti_modi(detto, km):
    assert SAU.filtri_da({"km_max": detto}, ITEMS)["kmMax"] == km


def test_minimo_e_massimo_scambiati_si_rimettono_in_ordine():
    f = SAU.filtri_da({"prezzo_min": "20 mila", "prezzo_max": 10000, "km_min": 150000, "km_max": 50000,
                       "anno_min": 2020, "anno_max": 2015}, ITEMS)
    assert (f["min"], f["max"]) == (10000, 20000)
    assert (f["kmMin"], f["kmMax"]) == (50000, 150000)
    assert (f["annoMin"], f["annoMax"]) == (2015, 2020)


@pytest.mark.parametrize("detto,cambio", [("automatica", "automatico"), ("Automatico", "automatico"), ("DSG", "automatico"),
                                          ("robotizzato", "automatico"), ("manuale", "manuale"), ("Manuale 6 marce", "manuale"),
                                          ("boh", "")])
def test_cambio_detto_in_tanti_modi(detto, cambio):
    assert SAU.filtri_da({"cambio": detto}, ITEMS)["cambio"] == cambio


@pytest.mark.parametrize("detto,carb", [("gasolio", ["diesel"]), ("Elettrico", ["elettrica"]), ("ibrido", ["ibrida"]),
                                        ("metano", ["metano"]), ("idrogeno", [])])
def test_carburante_detto(detto, carb):
    assert SAU.filtri_da({"carburante": detto}, ITEMS)["carb"] == carb


# ================================================================== 2. ordinamenti e schede (senza database)
def _s(i, **kw):
    return {"id": i, "gain": 1000, **kw}


def test_ordina_km_nulli_e_mancanti_in_fondo():
    lista = [_s(1, km=0), _s(2, km=90000), _s(3, km=None), _s(4, km=30000)]
    assert [x["id"] for x in SAU._ordina(lista, "km")][:2] == [4, 2]


def test_ordina_prezzo_auto_senza_prezzo_in_fondo():
    lista = [_s(1, prezzo=None), _s(2, prezzo=9000), _s(3, prezzo=0), _s(4, prezzo=4500)]
    assert [x["id"] for x in SAU._ordina(lista, "prezzo")][:2] == [4, 2]


def test_ordina_nuove_con_fusi_diversi():
    """10:00+01:00 (= 09:00 UTC) è PIÙ VECCHIA di 09:30+00:00: col confronto tra testi era il contrario."""
    lista = [_s(1, entrata="2026-12-12T10:00:00+01:00"), _s(2, entrata="2026-12-12T09:30:00+00:00"),
             _s(3, entrata=None, visto_dal="2026-12-10T08:00:00+00:00"), _s(4, entrata=None, visto_dal=None)]
    assert [x["id"] for x in SAU._ordina(lista, "nuove")] == [2, 1, 3, 4]


def test_ordina_margine_con_guadagno_mancante_o_finto():
    lista = [_s(1, gain=None), _s(2, gain=-1e6), _s(3, gain=2500), _s(4, gain=800)]
    assert [x["id"] for x in SAU._ordina(lista, "margine")][:2] == [3, 4]


def test_scheda_auto_senza_prezzo_foto_km_e_data():
    c = {**_auto(900, "Fiat", "Panda", 5000, 1000), "prezzo": None, "mercato": None, "foto": None, "n_foto": 0, "km": None,
         "pv": None}
    s = SAU.scheda(c, {"entrata": "2026-12-12T10:00:00"}, None)            # data senza fuso: niente errore
    assert s["prezzo"] is None and s["foto"] is None and s["km"] is None and isinstance(s["nuova"], bool)
    assert SAU._compatta(s)["guadagno_da"] is None


def test_frase_avviso_auto_senza_prezzo_non_dice_zero_euro():
    t = SAU._frase_auto({"nome": "Fiat Panda", "prezzo": None, "mercato": None})
    assert "0 €" not in t and "prezzo da chiedere" in t
    assert SAU._frase_auto({"nome": "Fiat Panda", "prezzo": 6900, "guadagno": "+1.700 €"}) == \
        "Fiat Panda a 6.900 €, guadagno +1.700 €"


def test_compatta_mai_numero_ne_link():
    s = SAU.scheda({**SITO[0], "tel": TEL, "url": "https://www.subito.it/x", "descrizione": f"chiama {TEL}"},
                   {"telefono": True}, None)
    _senza_numero(SAU._compatta(s))
    assert "url" not in SAU._compatta(s) and SAU._compatta(s)["ha_numero"] is True


@pytest.mark.parametrize("detto,atteso", [("2026-12-14 10:50", {"giorno": "2026-12-14", "ora": "11:00"}),
                                          ("2026-12-14T09:10", {"giorno": "2026-12-14", "ora": "9:00"}),
                                          ("2026-12-14 15.30", {"giorno": "2026-12-14", "ora": "15:30"})])
def test_quando_appuntamento_a_mezz_ora(detto, atteso):
    assert SAU._quando([detto]) == [atteso]


def test_quando_appuntamento_testo_strano_ignorato():
    assert SAU._quando(["domani boh", None, 42, "<script>"]) == []


# ================================================================== 3. gusti applicati alle occasioni (senza database)
PROFILO = {"no": {"marca": ["citroen", "volkswagen"]}, "si": {"carburante": ["diesel"]},
           "marche": {"fiat": 5, "bmw": 2}, "modelli": {"fiat|panda": 4}, "limiti": {"km_max": 150000}}


def test_gusti_tolgono_le_marche_non_volute_anche_scritte_diverse():
    lista = [{"id": 1, "marca": "Citroën", "modello": "C3"}, {"id": 2, "marca": "VW", "modello": "Golf"},
             {"id": 3, "marca": "Fiat", "modello": "Panda", "carb": "diesel"}, {"id": 4, "marca": "BMW", "modello": "Serie 1"}]
    out = GU.ordina_per_gusti(lista, PROFILO)
    assert [x["id"] for x in out] == [3, 4] and out[0]["gusti"]["punti"] > out[1]["gusti"]["punti"]


def test_gusti_limite_km_e_auto_senza_km():
    lista = [{"id": 1, "marca": "Fiat", "modello": "Panda", "km": 210000}, {"id": 2, "marca": "Fiat", "modello": "Panda", "km": None}]
    assert [x["id"] for x in GU.ordina_per_gusti(lista, PROFILO)] == [2]


def test_gusti_profilo_vuoto_lascia_tutto():
    lista = [{"id": i, "marca": "Fiat", "modello": "Panda"} for i in range(5)]
    assert [x["id"] for x in GU.ordina_per_gusti(lista, {})] == list(range(5))


# ================================================================== 4. con il database (fixture di test_studio_comodo_auto)
def test_ricerca_con_marca_scritta_male_e_prezzo_a_parole(client):
    r = client.get("/api/studio/auto", params={"marca": "volksvagen", "prezzo_max": "15 mila"}).json()
    assert r["filtri"]["marche"] == ["Volkswagen"] and r["filtri"]["max"] == 15000
    assert {a["id"] for a in r["auto"]} == {101, 102, 104}                    # la 103 (17.900) resta fuori


def test_ricerca_min_max_scambiati_dalla_pagina(client):
    r = client.get("/api/studio/auto", params={"prezzo_min": 15000, "prezzo_max": 9000}).json()
    assert (r["filtri"]["min"], r["filtri"]["max"]) == (9000, 15000) and r["totale"] == 4


def test_nuove_ore_con_fuso_italiano(db, client):
    """Entrata 50 minuti fa scritta con +01:00: dentro "ultima ora"; quella di 3 giorni fa no."""
    db.execute("DELETE FROM ricerche_auto_viste WHERE listing_id=102")
    roma = (datetime.now(timezone.utc) - timedelta(minutes=50)).astimezone(D.ROMA).isoformat()
    db.execute("INSERT INTO ricerche_auto_viste (listing_id, prima_at) VALUES (102, %s)", (roma,))
    r = client.get("/api/studio/auto", params={"nuove_ore": 1, "ordina": "nuove"}).json()
    assert [a["id"] for a in r["auto"]] == [102] and r["auto"][0]["nuova"] is True


def test_abbonamento_mancante_niente_auto_ne_avvisi(db, client, monkeypatch):
    monkeypatch.setattr(A, "puo_vedere_auto", lambda conn, did: False)
    r = client.get("/api/studio/auto")
    assert r.status_code >= 400 and "abbonamento" in r.json()["errore"]
    r = client.get("/api/studio/auto/novita")
    assert "abbonamento" in r.json()["errore"]
    SAU._rs().crea(db, 1, {"filtri": {"marche": ["Volkswagen"]}, "nome": "Golf"})
    db.commit()
    assert SAU.controlla_ricerche(db, 1) == []
    assert db.execute("SELECT count(*) AS n FROM studio_avvisi").fetchone()["n"] == 0


def test_altro_salone_senza_permesso_non_vede_le_auto(db):
    from tests.test_studio_comodo_auto import _client
    c, prima = _client(2)
    try:
        r = c.get("/api/studio/auto")
        assert r.status_code >= 400 and "accesso" in r.json()["errore"]
        assert "101" not in r.text
    finally:
        A.richiede = prima


def test_avvisi_mai_di_notte_e_alle_8_si(db, monkeypatch):
    monkeypatch.setattr(D, "in_silenzio", lambda t=None: (t or D.ora()).astimezone(D.ROMA).hour >= 22
                        or (t or D.ora()).astimezone(D.ROMA).hour < 8)
    SAU._rs().crea(db, 1, {"filtri": {"marche": ["Volkswagen"], "modello": "Golf"}, "nome": "Golf"})
    db.execute("UPDATE ricerche_salvate SET attiva_dal = now() - interval '1 day'")
    db.commit()
    notte = datetime.now(D.ROMA).replace(hour=23, minute=30)
    assert SAU.controlla_ricerche(db, 1, notte) == []
    mattina = datetime.now(D.ROMA).replace(hour=8, minute=5)
    detti = SAU.controlla_ricerche(db, 1, mattina)
    assert [d["auto_id"] for d in detti] == [102]
    assert SAU.controlla_ricerche(db, 1, mattina) == []                     # una volta sola


def test_avvisi_con_le_scelte_del_salone(db):
    """«Su misura»: marche escluse e stime più prudenti valgono anche per gli avvisi (stessi numeri della pagina)."""
    db.execute("INSERT INTO studio_su_misura (dealer_id, parametri) VALUES (1, %s::jsonb) ON CONFLICT (dealer_id) DO UPDATE "
               "SET parametri=EXCLUDED.parametri", (json.dumps({"prudenza_stime_pct": 10, "marche_escluse": ["fiat"]}),))
    try:
        for rid, (marca, mod) in enumerate((("Volkswagen", "Golf"), ("Fiat", "Panda"))):
            SAU._rs().crea(db, 1, {"filtri": {"marche": [marca], "modello": mod}, "nome": mod})
        db.execute("UPDATE ricerche_salvate SET attiva_dal = now() - interval '5 days'")
        db.execute("UPDATE ricerche_auto_viste SET prima_at = now() - interval '1 hour' WHERE listing_id IN (102, 105)")
        db.commit()
        detti = SAU.controlla_ricerche(db, 1, datetime.now(D.ROMA).replace(hour=10))
        assert [d["auto_id"] for d in detti] == [102]                         # la Panda (Fiat esclusa) no
        pagina = SAU.cerca(db, {"id": 1, "role": "commerciante"}, {"ids": [102]})["auto"][0]["guadagno"]
        assert pagina in detti[0]["titolo"]                                   # stesso guadagno, già con la prudenza
        assert "+1.900 €" not in detti[0]["titolo"]                           # quello senza prudenza
    finally:
        db.execute("DELETE FROM studio_su_misura")


def test_novita_auto_senza_prezzo(db, monkeypatch):
    senza = {**_auto(108, "Volkswagen", "Golf", 9000, 1000), "prezzo": None, "pv": None, "mercato": None}
    monkeypatch.setattr(A, "_items_affari", lambda user: [dict(x) for x in SITO] + [senza] if user["id"] == 1 else [])
    db.execute("INSERT INTO ricerche_auto_viste (listing_id, prima_at) VALUES (108, now() - interval '10 minutes')")
    SAU._rs().crea(db, 1, {"filtri": {"marche": ["Volkswagen"]}, "nome": "Tutte le VW"})
    db.execute("UPDATE ricerche_salvate SET attiva_dal = now() - interval '1 day'")
    db.commit()
    detti = SAU.controlla_ricerche(db, 1, datetime.now(D.ROMA).replace(hour=11))
    t = [d["titolo"] for d in detti if d["auto_id"] == 108]
    assert not t or ("0 €" not in t[0] and "prezzo da chiedere" in t[0])


def test_togli_ricerca_con_articolo_e_accento(db, client):
    RS = SAU._rs()
    RS.crea(db, 1, {"filtri": {"marche": ["Citroën"]}, "nome": "Citroën sotto 8.000"})
    RS.crea(db, 1, {"filtri": {"marche": ["Volkswagen"], "modello": "Golf"}, "nome": "Golf diesel"})
    db.commit()
    out = SAU.t_ricerche(db, {"id": 1, "role": "commerciante"}, {"togli": "l'avviso delle citroen"})
    assert out.get("tolta") == "Citroën sotto 8.000" and [r["nome"] for r in out["ricerche"]] == ["Golf diesel"]
    out = SAU.t_ricerche(db, {"id": 1, "role": "commerciante"}, {"togli": "dell'audi"})
    assert out.get("errore") == "non trovo quella ricerca salvata"


def test_togli_ricerca_di_un_altro_salone_no(db):
    RS = SAU._rs()
    r = RS.crea(db, 2, {"filtri": {"marche": ["Fiat"]}, "nome": "Panda di altri"})
    db.commit()
    out = SAU.t_ricerche(db, {"id": 1, "role": "commerciante"}, {"togli": str(r["id"])})
    assert out.get("errore")
    assert db.execute("SELECT count(*) AS n FROM ricerche_salvate WHERE dealer_id=2").fetchone()["n"] == 1


def _comprata_pronta(monkeypatch):
    monkeypatch.setattr(G, "_in_sottofondo", lambda fn, *a: None)
    monkeypatch.setattr(G, "scrivi_annuncio", lambda a, chiedi=None, disponibile=None: {
        "titolo": f"{a['marca']} {a['modello']}", "descrizione": "Pronta.", "scritto_da": "ai"})


def test_comprata_due_tocchi_insieme_una_sola_auto(db, monkeypatch):
    _comprata_pronta(monkeypatch)
    u = {"id": 1, "role": "commerciante"}
    a1 = C.prepara_azione(db, 1, "auto_comprata", {"id": 101, "prezzo": "12 mila"})
    assert a1["in_attesa_conferma"] and "12.000" in a1["riassunto"]
    r1 = C.decidi(db, u, a1["azione_id"], True)
    r2 = C.decidi(db, u, a1["azione_id"], True)                            # "sì" a voce e tasto insieme
    assert r1["ok"], r1
    assert not r2["ok"] and "niente da confermare" in r2["risposta"]
    # il tasto "Comprata" del sito e Jarvis insieme: una sola auto nel gestionale
    out = SAU.t_comprata(db, u, {"id": 101})
    assert out["gia"] is True
    assert db.execute("SELECT count(*) AS n FROM gestionale_auto WHERE origine_id='101'").fetchone()["n"] == 1
    assert db.execute("SELECT comprata_a FROM gestionale_auto WHERE origine_id='101'").fetchone()["comprata_a"] == 12000
    # e dopo, chiederla di nuovo non chiede un sì per niente
    assert "già nel tuo gestionale" in C.prepara_azione(db, 1, "auto_comprata", {"id": 101})["errore"]


def test_comprata_prezzo_assurdo_rifiutato_prima_del_si(db):
    for p in ("50", "9.000.000", "zero", "-12000"):
        out = C.prepara_azione(db, 1, "auto_comprata", {"id": 101, "prezzo": p})
        assert out.get("errore") and "non mi torna" in out["errore"], (p, out)
    assert C.prepara_azione(db, 1, "auto_comprata", {"id": 101, "prezzo": "50"})["errore"].startswith("il prezzo 50")


def test_comprata_auto_sparita_dal_sito(db):
    out = C.prepara_azione(db, 1, "auto_comprata", {"id": 4242})
    assert "non è più disponibile" in out["errore"]


def test_numeri_privati_mai_esposti_in_tutte_le_uscite(db, client):
    _senza_numero(client.get("/api/studio/auto").json())
    _senza_numero(client.get("/api/studio/auto", params={"ids": "101,102,106"}).json())
    out = SAU.t_cerca(db, {"id": 1, "role": "commerciante"}, {"marca": "vw"})
    _senza_numero(out)
    assert all("telefono" not in a for a in out["auto"])


def test_ricerca_ids_strani_dalla_pagina(client):
    r = client.get("/api/studio/auto", params={"ids": "abc, 102,,-5, 99999999999999999999, 101"}).json()
    assert {a["id"] for a in r["auto"]} == {101, 102} and r["nome"] == "Auto scelte"


def test_che_mi_piacciono_applica_i_gusti_e_senza_no(db, client, monkeypatch):
    monkeypatch.setattr(GU, "profilo", lambda conn, did, nuovo=False: {"no": {"marca": ["fiat"]}, "marche": {"bmw": 3}})
    tutte = client.get("/api/studio/auto").json()
    assert 105 in {a["id"] for a in tutte["auto"]}                       # senza "che mi piacciono" i gusti non tolgono
    r = client.get("/api/studio/auto", params={"che_mi_piacciono": "true"}).json()
    ids = [a["id"] for a in r["auto"]]
    assert 105 not in ids and ids[0] == 106 and r["totale"] == len(ids)
    assert client.get("/api/studio/auto", params={"che_mi_piacciono": "false"}).json()["totale"] == tutte["totale"]


def test_gusti_rotti_non_fermano_la_ricerca(db, client, monkeypatch):
    def rotto(conn, did, nuovo=False):
        raise RuntimeError("tabella mancante")
    monkeypatch.setattr(GU, "profilo", rotto)
    tutte = client.get("/api/studio/auto").json()
    r = client.get("/api/studio/auto", params={"che_mi_piacciono": "1"}).json()
    assert r["totale"] == tutte["totale"] and [a["id"] for a in r["auto"]] == [a["id"] for a in tutte["auto"]]


def test_avvisami_come_auto_senza_prezzo_e_senza_anno(db, monkeypatch):
    senza = {**_auto(109, "Fiat", "Panda", 5000, 1000, anno=None), "prezzo": None, "pv": None}
    monkeypatch.setattr(A, "_items_affari", lambda user: [dict(x) for x in SITO] + [senza])
    out = SAU.t_avvisami(db, {"id": 1, "role": "commerciante"}, {"come_auto_id": 109})
    f = out["_schermo"]["auto"]["filtri"]
    assert out["ok"] and f["marche"] == ["Fiat"] and f["max"] is None and f["annoMin"] is None


def test_avvisami_senza_niente_chiede_almeno_marca_o_prezzo(db):
    with pytest.raises(D.Errore):
        SAU.t_avvisami(db, {"id": 1, "role": "commerciante"}, {"carburante": "diesel"})


def test_dettaglio_posizione_fuori_elenco(db):
    with pytest.raises(D.Errore):
        SAU._id_da(db, 1, {"posizione": 99})
    with pytest.raises(D.Errore):
        SAU._id_da(db, 1, {"posizione": -1})
