"""23/12 caccia ai difetti, area officina: date dette a voce, appuntamenti, promemoria, schede, ricambi, scadenze, pratiche.
Ogni prova è un caso concreto che prima finiva male. Prima senza database, poi col Postgres vero (tests/pg_vero)."""
from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from dealfinder.web import studio_api as SA
from dealfinder.web import studio_cervello_strumenti as CS
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_notifiche as N
from dealfinder.web import studio_officina as O
from dealfinder.web import studio_pratiche as P
from tests.test_studio_officina import _db, _senza_sdi, db, did, orologio, qta, salone, scheda  # noqa: F401

ROMA = D.ROMA


def R(*a) -> datetime:
    return datetime(*a, tzinfo=ROMA)


VEN = R(2026, 12, 18, 15, 0)                       # venerdì pomeriggio


# ================================================================== senza database
@pytest.mark.parametrize("detto, atteso", [
    ("domani alle 3", R(2026, 12, 19, 15, 0)), ("domani alle tre e mezza", R(2026, 12, 19, 15, 30)),
    ("giovedì all'una", R(2026, 12, 24, 13, 0)), ("22/12 alle 4", R(2026, 12, 22, 16, 0)),
    ("domani alle 3 di notte", R(2026, 12, 19, 3, 0)), ("domani mattina alle 5", R(2026, 12, 19, 5, 0)),
    ("2026-12-24 03:00", R(2026, 12, 24, 3, 0)), ("domani alle 7", R(2026, 12, 19, 7, 0)),
    ("venerdì alle 9", R(2026, 12, 25, 9, 0)),      # è già passato: il prossimo
    ("venerdì alle 18", R(2026, 12, 18, 18, 0)), ("venerdì prossimo alle 18", R(2026, 12, 25, 18, 0)),
    ("lunedì 4 gennaio alle 10", R(2027, 1, 4, 10, 0)), ("lunedì 4/1 alle 10", R(2027, 1, 4, 10, 0)),
    ("lunedì 28 alle 10", R(2026, 12, 28, 10, 0)), ("lunedì alle 10", R(2026, 12, 21, 10, 0)),
    ("il 28 dicembre alle 9", R(2026, 12, 28, 9, 0)), ("venerdì 18 dicembre alle 9", R(2026, 12, 18, 9, 0)),
    ("tra due ore", R(2026, 12, 18, 17, 0)), ("tra 3 giorni alle 10", R(2026, 12, 21, 10, 0)),
])
def test_date_a_voce(orologio, detto, atteso):
    orologio["t"] = VEN
    assert D.quando_con_ora(detto) == atteso


def test_giorno_e_data_che_non_tornano(orologio):
    orologio["t"] = VEN
    with pytest.raises(D.Errore, match="non è martedì"):
        D.quando_con_ora("martedì 28 dicembre alle 9")
    assert D.giorno("lunedì 28 dicembre") == date(2026, 12, 28)


def test_tra_due_ore_a_mezzanotte_e_cambio_ora(orologio):
    orologio["t"] = R(2026, 12, 31, 23, 0)
    assert D.quando("tra due ore") == R(2027, 1, 1, 1, 0)
    orologio["t"] = R(2026, 3, 29, 1, 0)
    assert D.quando("tra due ore").strftime("%H:%M") == "04:00"
    with pytest.raises(D.Errore):
        D.quando("tra poco")


@pytest.mark.parametrize("detto, adesso, atteso", [
    ("domani alle 3", VEN, "2026-12-19 15:00"), ("alle 3", R(2026, 12, 18, 16, 0), "2026-12-19 15:00"),
    ("alle 3 di notte", R(2026, 12, 18, 16, 0), "2026-12-19 03:00"), ("all'una", R(2026, 12, 18, 10, 0), "2026-12-18 13:00"),
    ("venerdì prossimo alle 18", VEN, "2026-12-25 18:00"), ("lunedì 4 gennaio alle 10", VEN, "2027-01-04 10:00")])
def test_promemoria_mai_alle_3_di_notte(detto, adesso, atteso):
    assert N.interpreta(detto, None, adesso)["quando"].strftime("%Y-%m-%d %H:%M") == atteso


@pytest.mark.parametrize("g, nome", [(date(2026, 12, 25), "Natale"), (date(2026, 4, 6), "Pasquetta"), (date(2027, 3, 28), "Pasqua"),
                                     (date(2026, 12, 24), None), (date(2026, 10, 4), "San Francesco")])
def test_festivi(g, nome):
    assert D.festivo(g) == nome


def test_niente_orari_liberi_a_natale():
    O_ = O.orari_officina({"giorni": [1, 2, 3, 4, 5, 6]})
    slot = O.cerca_slot(2, [None], {None: []}, [], O_, R(2026, 12, 24, 17, 30), quanti=2)
    assert [s["inizio"].date() for s in slot] == [date(2026, 12, 28), date(2026, 12, 29)]
    assert O.aperto_il(date(2026, 12, 25), O.orari_officina({"festivi_aperti": True}))


def _s(desc, quando):
    return {"descrizione": desc, "consegnato_il": quando, "stato": "consegnato"}


def test_scadenza_scritta_ma_lavoro_gia_fatto():
    oggi = date(2026, 12, 23)
    s = O.calcola_scadenze({"revisione_entro": "2026-12-31", "tagliando_entro": "2027-01-10"},
                           [_s("Revisione", "2026-12-10"), _s("Tagliando", "2026-12-10")], oggi)
    assert [(x["tipo"], x["entro"]) for x in s] == [("revisione", date(2028, 12, 31)), ("tagliando", date(2027, 12, 10))]
    assert O.calcola_scadenze({}, [_s("Revisione del cambio", "2026-12-10")], oggi) == []


def test_pratiche_quindicimila_non_quindici():
    assert P._f("15.000") == 15000 and P._f("8.9") == 8.9 and P._f("1.250,50") == 1250.5


def test_jarvis_non_annulla_la_scheda_senza_il_si():
    with pytest.raises(D.Errore, match="annulla_scheda"):
        CS._cambia_stato(None, 1, {"lavoro_id": 1, "stato": "annullato"})


# ================================================================== con Postgres vero
def app(db, did, quando, **kw):
    return D.crea_appuntamento(db, did, {"quando": quando, "titolo": "Tagliando", **kw})


def righe(db, sql, *p):
    return [dict(r) for r in db.execute(sql, p).fetchall()]


def test_appuntamento_doppio_e_sovrapposizioni(db, did, orologio):
    a = app(db, did, "2026-12-21 09:00")
    b = app(db, did, "2026-12-21 09:00")
    assert b["id"] == a["id"] and "due volte" in b["attenzione"]
    # tre meccanici: il secondo e il terzo lavoro ci stanno, il quarto no
    assert "attenzione" not in app(db, did, "2026-12-21 09:00", titolo="Gomme")
    assert "attenzione" not in app(db, did, "2026-12-21 09:30", titolo="Freni")
    assert "sovrappone" in app(db, did, "2026-12-21 09:30", titolo="Olio")["attenzione"]
    # vendita e altro li segue la stessa persona
    app(db, did, "2026-12-22 12:00", tipo="altro", titolo="Commercialista")
    assert "Commercialista" in app(db, did, "2026-12-22 12:30", tipo="vendita", titolo="Prova Golf")["attenzione"]
    assert "Natale" in app(db, did, "2026-12-25 10:00", titolo="Batteria")["attenzione"]


def test_sposta_solo_ora_e_avvisi_vecchi(db, did, orologio):
    a = app(db, did, "2026-12-18 15:00", cliente="Bruno Neri", telefono="3330001112")
    adesso = R(2026, 12, 18, 14, 0)
    orologio["t"] = adesso
    ctl = lambda t: dict(SA._controlli(db, did, t))["agenda"]()
    avvisi = lambda: [x["titolo"] for x in righe(db, "SELECT titolo FROM studio_avvisi WHERE dealer_id=%s AND tipo='agenda' ORDER BY id", did)]
    assert ctl(adesso) == 1 and avvisi() == ["Alle 15:00: Tagliando"]
    assert D.sposta_appuntamento(db, did, {"id": a["id"], "quando": "2026-12-21 10:00"})["nuovo_orario"] == "21/12 10:00"
    assert avvisi() == []
    # "spostalo alle 11": stesso giorno, non oggi
    assert D.sposta_appuntamento(db, did, {"id": a["id"], "quando": "alle 11"})["nuovo_orario"] == "21/12 11:00"
    # rimesso a oggi alle 15: suona di nuovo
    D.sposta_appuntamento(db, did, {"id": a["id"], "quando": "2026-12-18 15:00"})
    assert ctl(adesso) == 1
    D.sposta_appuntamento(db, did, {"id": a["id"], "annulla": True})
    assert avvisi() == []


def test_visita_dell_assistente_spostata_porta_il_promemoria(db, did, orologio):
    a = app(db, did, "2026-12-18 15:00", tipo="vendita", titolo="Visita Golf")
    pid = righe(db, "INSERT INTO studio_promemoria (dealer_id, testo, quando, ora_esplicita) VALUES (%s, %s, %s, true) RETURNING id",
                did, "Visita Golf · 18/12/2026 alle 15:00", R(2026, 12, 18, 14, 30))[0]["id"]
    db.execute("ALTER TABLE studio_connect_visite DISABLE TRIGGER ALL")          # senza la conversazione vera
    db.execute("INSERT INTO studio_connect_visite (dealer_id, account_id, chat_id, chiave, agenda_id, promemoria_id) VALUES (%s, 1, 1, 'x', %s, %s)",
               (did, a["id"], pid))
    db.execute("ALTER TABLE studio_connect_visite ENABLE TRIGGER ALL")
    D.avviso(db, did, "promemoria", f"connect:prom:{pid}", "Promemoria", "Visita", {"promemoria_id": pid}, True, R(2026, 12, 18, 14, 30))
    D.sposta_appuntamento(db, did, {"id": a["id"], "quando": "2026-12-21 10:00"})
    p = righe(db, "SELECT * FROM studio_promemoria WHERE id=%s", pid)[0]
    assert D.dt(p["quando"]) == R(2026, 12, 21, 9, 30) and p["testo"].endswith("21/12/2026 alle 10:00") and p["stato"] == "attivo"
    D.sposta_appuntamento(db, did, {"id": a["id"], "annulla": True})
    assert righe(db, "SELECT stato FROM studio_promemoria WHERE id=%s", pid)[0]["stato"] == "tolto"
    assert not righe(db, "SELECT id FROM studio_avvisi WHERE dealer_id=%s AND tipo='promemoria'", did)


def test_promemoria_dell_assistente_un_avviso_solo(db, did):
    q = R(2026, 12, 18, 14, 30)
    pid = righe(db, "INSERT INTO studio_promemoria (dealer_id, testo, quando, ora_esplicita) VALUES (%s, 'Visita', %s, true) RETURNING id", did, q)[0]["id"]
    D.avviso(db, did, "promemoria", f"connect:prom:{pid}", "Promemoria", "Visita", {"promemoria_id": pid}, True, q)
    N.giro(db, q + timedelta(minutes=1))
    assert len(righe(db, "SELECT id FROM studio_avvisi WHERE dealer_id=%s AND tipo='promemoria'", did)) == 1


def test_omonimi_si_chiede_quale(db, did):
    a = scheda(db, did, cliente="Mario Rossi", tel="3331111111", targa="AA111AA")
    b = scheda(db, did, cliente="Luca Rossi", tel="3332222222", targa="BB222BB")
    scheda(db, did, cliente="Rossini Auto", tel="3333333333", targa="CC333CC")
    with pytest.raises(D.Errore, match="2 schede aperte.*Quale"):
        D.cambia_stato_lavoro(db, did, {"cliente": "Rossi", "stato": "pronto"})
    assert D.trova_lavoro(db, did, {"cliente": "luca rossi"})["id"] == b["id"]
    D.cambia_stato_lavoro(db, did, {"_id": a["id"], "stato": "consegnato"})
    assert D.trova_lavoro(db, did, {"cliente": "Rossi"})["id"] == b["id"]
    # stesso nome, altro telefono: si dice
    assert "altro numero" in D.apri_lavoro(db, did, {"descrizione": "Freni", "cliente": "Luca Rossi", "telefono": "3339999999"})["attenzione"]


def test_annullare_dallo_stato_rimette_i_ricambi(db, did):
    D.carica_ricambio(db, did, {"codice": "P1", "descrizione": "Pastiglie", "quantita": 4, "costo": 20})
    l = scheda(db, did)
    D.aggiungi_riga(db, did, {"_id": l["id"], "codice": "P1", "quantita": 2})
    assert qta(db, did, "P1") == 2
    assert D.cambia_stato_lavoro(db, did, {"_id": l["id"], "stato": "annullato"})["stato"] == "annullato"
    assert qta(db, did, "P1") == 4
    with pytest.raises(D.Errore, match="annullata"):
        D.cambia_stato_lavoro(db, did, {"_id": l["id"], "stato": "aperto"})


def test_consegnata_ferma_le_ore_e_pronta_ridetta_non_sposta_l_ora(db, did):
    l = scheda(db, did)
    D.ore_inizia(db, did, {"_id": l["id"], "operatore": "Luca"})
    D.cambia_stato_lavoro(db, did, {"_id": l["id"], "stato": "consegnato"})
    assert not righe(db, "SELECT id FROM studio_ore WHERE lavoro_id=%s AND fine IS NULL", l["id"])
    m = scheda(db, did, cliente="Bruno Neri", tel="3330001112")
    D.cambia_stato_lavoro(db, did, {"_id": m["id"], "stato": "pronto"})
    db.execute("UPDATE studio_lavori SET pronto_il=now() - interval '3 hours' WHERE id=%s", (m["id"],))
    prima = D.trova_lavoro(db, did, {"_id": m["id"]})["pronto_il"]
    D.cambia_stato_lavoro(db, did, {"_id": m["id"], "stato": "pronto"})
    assert D.trova_lavoro(db, did, {"_id": m["id"]})["pronto_il"] == prima


def test_ricambio_giusto_o_si_chiede(db, did):
    for cod, desc in (("F1", "Filtro olio Panda"), ("F2", "Filtro olio Golf")):
        D.carica_ricambio(db, did, {"codice": cod, "descrizione": desc, "quantita": 3, "costo": 5})
    l = scheda(db, did)
    with pytest.raises(D.Errore, match="più ricambi così"):
        D.aggiungi_riga(db, did, {"_id": l["id"], "descrizione": "filtro olio"})
    o = D.aggiungi_riga(db, did, {"_id": l["id"], "descrizione": "olio", "prezzo": 10})      # non è un filtro
    assert o["da_ordinare"] and "Filtro olio" in o["attenzione"]
    assert D.aggiungi_riga(db, did, {"_id": l["id"], "descrizione": "filtro olio golf"})["dal_magazzino"]
    assert (qta(db, did, "F1"), qta(db, did, "F2")) == (3, 2)


def test_quantita_corretta_dopo_bozza_e_dopo_arrivo(db, did):
    l = scheda(db, did)
    r = D.aggiungi_riga(db, did, {"_id": l["id"], "descrizione": "Dischi", "codice": "D1", "quantita": 2, "costo": 30})
    o = D.prepara_ordine(db, did, {"_id": l["id"]})
    D.correggi_riga(db, did, {"riga_id": r["riga_id"], "quantita": 4})
    assert "4 x Dischi" in D.invia_ordine(db, did, {"ordine_id": o["ordine_id"]})["testo"]
    O.arrivo_parziale(db, did, {"ordine_id": o["ordine_id"], "codice": "D1", "quantita": 1})
    O.arrivo_parziale(db, did, {"ordine_id": o["ordine_id"], "tutto": True})
    assert [x["quantita"] for x in D.ricambi_arrivati(db, did, {})["arrivati"]] == [4]          # prima 0
    D.correggi_riga(db, did, {"riga_id": r["riga_id"], "quantita": 2})
    assert qta(db, did, "D1") == 2                                                             # i 2 in più sullo scaffale
    with pytest.raises(D.Errore, match="ne sono arrivati 2"):
        D.correggi_riga(db, did, {"riga_id": r["riga_id"], "quantita": 9})


def test_data_detta_per_la_scheda_vale_per_l_ordine(db, did):
    l = scheda(db, did)
    D.aggiungi_riga(db, did, {"_id": l["id"], "descrizione": "Turbina", "quantita": 1, "costo": 700})
    o = D.prepara_ordine(db, did, {"_id": l["id"]})
    D.invia_ordine(db, did, {"ordine_id": o["ordine_id"]})
    db.execute("UPDATE studio_ordini SET inviato_il=now() - interval '6 days' WHERE id=%s", (o["ordine_id"],))
    adesso = datetime.now(ROMA)
    ritardi = lambda: dict(SA._controlli(db, did, adesso))["ordini"]()
    fra5 = adesso.date() + timedelta(days=5)
    O.imposta_arrivo(db, did, {"_id": l["id"], "data": fra5.isoformat()})
    x = O.ricambi_in_arrivo(db, did, {})
    assert not x["in_ritardo"] and x["prossimi"][0]["arrivo_previsto"] == fra5.isoformat() and not x["prossimi"][0]["stimato"]
    assert ritardi() == 0
    db.execute("UPDATE studio_righe SET arrivo_previsto=NULL WHERE lavoro_id=%s", (l["id"],))
    assert ritardi() == 1


def test_cliente_gia_avvisato_non_si_ripropone(db, did):
    a = scheda(db, did, cliente="Mario Rossi", tel="3331111111", targa="AA111AB")
    b = scheda(db, did, cliente="Mario Bianchi", tel="3332222222", targa="BB222BC")
    for l in (a, b):
        D.cambia_stato_lavoro(db, did, {"_id": l["id"], "stato": "pronto"})
        db.execute("UPDATE studio_lavori SET pronto_il=now() - interval '3 hours' WHERE id=%s", (l["id"],))
    db.execute("INSERT INTO studio_registro (dealer_id, strumento, riassunto, esito) VALUES (%s, 'scrivi_su_whatsapp', "
               "'messaggio a Mario Bianchi: la sua auto è pronta', 'fatto')", (did,))
    adesso = datetime.now(ROMA)
    assert dict(SA._controlli(db, did, adesso))["pronti"]() == 1
    t = righe(db, "SELECT titolo FROM studio_avvisi WHERE dealer_id=%s AND letto_il IS NULL AND chiave LIKE 'pronto:%%'", did)
    assert [x["titolo"] for x in t] == [f"La scheda {a['numero']} è pronta: avvisiamo il cliente?"]


def test_revisione_gia_fatta_niente_avviso(db, did):
    l = scheda(db, did, desc="Revisione", targa="RR111RR")
    oggi = datetime.now(ROMA)
    db.execute("UPDATE studio_veicoli SET revisione_entro=%s WHERE dealer_id=%s", (oggi.date() + timedelta(days=8), did))
    ctl = lambda: dict(SA._controlli(db, did, oggi))["revisioni"]()
    D.cambia_stato_lavoro(db, did, {"_id": l["id"], "stato": "consegnato"})
    assert ctl() == 0
    db.execute("UPDATE studio_lavori SET descrizione='Revisione del cambio' WHERE id=%s", (l["id"],))
    assert ctl() == 1


def test_auto_online_suona_sul_telefono(db, did, monkeypatch):
    mandati = []
    monkeypatch.setattr(N, "manda", lambda conn, d, m, http, adesso: mandati.append(m) or {"inviate": 1, "transitori": 0, "dispositivi": 1})
    t = R(2026, 12, 18, 15, 0)
    D.avviso(db, did, "online", "online:auto:1:x", "La Golf è online su Subito", "", {}, False, t)
    out = N.giro(db, t + timedelta(minutes=1))
    assert not out["errori"] and any("Golf" in m["testo"] for m in mandati)
