"""Skovo Studio, modulo officina (12/12, WRC Auto): consegne, ricambi in arrivo/arrivati, movimenti di magazzino,
preventivi con link di approvazione, pianificazione dei meccanici, annullo scheda, nota di credito TD04, scadenze,
avvisi (mai tra le 22 e le 8), strumenti dell'assistente, rotte e pagina pubblica.

Prima i casi senza database (orari, slot, rischi, scadenze, XML TD04, silenzio), poi con Postgres vero
(tests/pg_vero; senza, si saltano): ogni test ha il suo salone. In fondo due simulazioni di due settimane di officina
con tre meccanici (orologio simulato), con i controlli di coerenza ogni giorno."""
from __future__ import annotations

import json
import random
import re
import subprocess
import shutil
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from dealfinder.integrazioni import fattura_sdi as F
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_officina as O

ROMA = D.ROMA
RADICE = Path(__file__).resolve().parent.parent
LUN = datetime(2026, 12, 14, 8, 0, tzinfo=ROMA)          # lunedì
ORARI = {"apre": "08:30", "chiude": "18:30", "pausa": ["12:30", "14:00"], "giorni": [1, 2, 3, 4, 5, 6]}
OO = O.orari_officina(ORARI)


def t(g: int, h: int, m: int = 0) -> datetime:
    """Il giorno g di dicembre 2026 alle h:m (ora di Roma)."""
    return datetime(2026, 12, g, h, m, tzinfo=ROMA)


# ------------------------------------------------------------------ codici fiscali validi (come test_studio_q1)
def cf_valido(corpo15: str) -> str:
    s = 0
    for i, ch in enumerate(corpo15):
        s += F._CF_DISPARI[ch] if i % 2 == 0 else (int(ch) if ch.isdigit() else ord(ch) - 65)
    return corpo15 + chr(65 + s % 26)


CF_MARIO = cf_valido("RSSMRA80A01F205")
PIVA_SALONE = "12345678903"


# ================================================================== orari dell'officina
def test_orari_predefiniti_lunedi():
    assert O.fasce(date(2026, 12, 14), OO) == [(t(14, 8, 30), t(14, 12, 30)), (t(14, 14), t(14, 18, 30))]


@pytest.mark.parametrize("g,ore", [(14, 8.5), (15, 8.5), (16, 8.5), (17, 8.5), (18, 8.5), (19, 8.5), (20, 0.0)])
def test_ore_del_giorno(g, ore):
    assert O.ore_giorno(date(2026, 12, g), OO) == ore


def test_domenica_chiuso():
    assert O.fasce(date(2026, 12, 20), OO) == [] and not O.aperto_il(date(2026, 12, 20), OO)


def test_sabato_mattina_per_giorno():
    o = O.orari_officina({**ORARI, "per_giorno": {"6": {"chiude": "12:30", "pausa": None}}})
    assert O.fasce(date(2026, 12, 19), o) == [(t(19, 8, 30), t(19, 12, 30))]
    assert O.ore_giorno(date(2026, 12, 18), o) == 8.5


def test_orari_da_testo_json():
    assert O.orari_officina(json.dumps(ORARI))["base"] == OO["base"]


@pytest.mark.parametrize("orari,atteso", [
    ({}, ((8, 30), (18, 30), None)),
    ({"apre": "7:00", "chiude": "16:00"}, ((7, 0), (16, 0), None)),
    ({"apre": "boh", "chiude": "25:00"}, ((8, 30), (18, 30), None)),
    ({"pausa": ["13:00", "12:00"]}, ((8, 30), (18, 30), None)),
    ({"pausa": ["12:00", "13:00"]}, ((8, 30), (18, 30), ((12, 0), (13, 0)))),
    ({"pausa": "12-13"}, ((8, 30), (18, 30), None)),
])
def test_orari_forme(orari, atteso):
    assert O.orari_officina(orari)["base"] == atteso


@pytest.mark.parametrize("giorni,atteso", [([1, 2, 3], {1, 2, 3}), (["1", "x", 9, None], {1}), ([], {1, 2, 3, 4, 5, 6}),
                                           (None, {1, 2, 3, 4, 5, 6})])
def test_giorni_di_apertura(giorni, atteso):
    assert O.orari_officina({"giorni": giorni})["giorni"] == atteso


def test_chiude_prima_di_aprire_niente_fasce():
    assert O.fasce(date(2026, 12, 14), O.orari_officina({"apre": "18:00", "chiude": "08:00"})) == []


@pytest.mark.parametrize("da,a,ore", [
    (t(14, 8), t(14, 20), 8.5), (t(14, 12), t(14, 15), 1.5), (t(19, 18), t(21, 9, 30), 1.5), (t(14, 20), t(14, 8), 0.0),
    (t(14, 8), t(15, 8), 8.5), (t(14, 8), t(21, 8), 51.0), (t(14, 13), t(14, 13, 30), 0.0), (t(20, 0), t(20, 23), 0.0),
    (t(14, 10), t(14, 11), 1.0), (t(18, 17, 30), t(19, 9, 30), 2.0),
])
def test_ore_tra(da, a, ore):
    assert O.ore_tra(da, a, OO) == ore


@pytest.mark.parametrize("ini,ore,stesso,atteso", [
    (t(14, 11, 30), 2, True, [(t(14, 11, 30), t(14, 12, 30)), (t(14, 14), t(14, 15))]),
    (t(14, 8, 30), 1, True, [(t(14, 8, 30), t(14, 9, 30))]),
    (t(14, 17, 30), 2, True, None),
    (t(14, 17, 30), 2, False, [(t(14, 17, 30), t(14, 18, 30)), (t(15, 8, 30), t(15, 9, 30))]),
    (t(14, 13), 1, True, None),
    (t(14, 7), 1, True, None),
    (t(20, 9), 1, True, None),
    (t(14, 8, 30), 8.5, True, [(t(14, 8, 30), t(14, 12, 30)), (t(14, 14), t(14, 18, 30))]),
    (t(14, 8, 30), 9, True, None),
    (t(19, 18), 1, False, [(t(19, 18), t(19, 18, 30)), (t(21, 8, 30), t(21, 9))]),
    (t(19, 19), 1, False, None),
])
def test_pezzi_di_lavoro(ini, ore, stesso, atteso):
    assert O.pezzi_lavoro(ini, ore, OO, stesso_giorno=stesso) == atteso


@pytest.mark.parametrize("d,n,giorni,atteso", [
    (date(2026, 12, 18), 1, [1, 2, 3, 4, 5, 6], date(2026, 12, 19)),
    (date(2026, 12, 19), 1, [1, 2, 3, 4, 5, 6], date(2026, 12, 21)),
    (date(2026, 12, 18), 1, [1, 2, 3, 4, 5], date(2026, 12, 21)),
    (date(2026, 12, 18), 2, [1, 2, 3, 4, 5], date(2026, 12, 22)),
    (date(2026, 12, 14), 1, [1, 2, 3, 4, 5], date(2026, 12, 15)),
    (date(2026, 12, 14), 5, [1, 2, 3, 4, 5], date(2026, 12, 21)),
    (date(2026, 12, 20), 1, [1, 2, 3, 4, 5, 6], date(2026, 12, 21)),
    (date(2026, 12, 31), 1, [1, 2, 3, 4, 5], date(2027, 1, 1)),
])
def test_giorno_lavorativo_dopo(d, n, giorni, atteso):
    assert O.giorno_lavorativo_dopo(d, O.orari_officina({"giorni": giorni}), n) == atteso


# ================================================================== stima delle ore
@pytest.mark.parametrize("testo,ore", [
    ("Tagliando", 1.5), ("tagliando e pastiglie", 3.0), ("Sostituzione frizione", 5.0), ("boh", 1.5), ("", 1.5),
    (None, 1.5), ("cambio olio", 0.75), ("tagliando con filtro olio", 1.5), ("Distribuzione", 4.0),
    ("cinghia distribuzione", 6.0), ("gomme e convergenza", 1.0), ("Revisione", 1.0), ("diagnosi centralina", 1.0),
    ("batteria", 0.5), ("ricarica clima", 1.0), ("ammortizzatori anteriori", 2.0), ("carrozzeria paraurti", 6.0),
    ("riparazione cambio", 6.0), ("marmitta", 1.5), ("candele", 1.0), ("sostituzione lampadina", 0.5),
    ("spazzole tergicristallo", 0.5), ("FRENI E DISCHI", 1.5), ("frizione distribuzione carrozzeria verniciatura", 15.0),
    ("tagliando revisione gomme freni frizione distribuzione carrozzeria cambio automatico clima", 27.0),
])
def test_stima_ore(testo, ore):
    assert O.stima_ore(testo) == ore


@pytest.mark.parametrize("l,man,atteso", [
    ({"ore_stimate": 3, "descrizione": "Tagliando"}, 5, (3.0, "detta")),
    ({"ore_stimate": None, "descrizione": "Tagliando"}, 5, (5.0, "manodopera")),
    ({"ore_stimate": None, "descrizione": "Tagliando"}, None, (1.5, "stima")),
    ({"ore_stimate": "2,5", "descrizione": "x"}, None, (2.5, "detta")),
    ({"ore_stimate": 0, "descrizione": "frizione"}, 0, (5.0, "stima")),
])
def test_ore_previste(l, man, atteso):
    assert O.ore_previste(l, man) == atteso


# ================================================================== meccanici
@pytest.mark.parametrize("nome,atteso", [("luca", "Luca Bianchi"), ("MARCO", "Marco"), ("gianni", "Gianni"),
                                         ("Luca Bianchi", "Luca Bianchi"), ("", None), (None, None), ("  marco  ", "Marco")])
def test_trova_meccanico(nome, atteso):
    assert O.trova_meccanico(nome, ["Luca Bianchi", "Marco", "Gianni"]) == atteso


@pytest.mark.parametrize("nome,elenco", [("Paolo", ["Luca", "Marco"]), ("luca", ["Luca B", "Luca R"])])
def test_meccanico_sconosciuto_o_ambiguo(nome, elenco):
    with pytest.raises(D.Errore):
        O.trova_meccanico(nome, elenco)


def test_meccanico_senza_elenco_si_tiene_il_nome():
    assert O.trova_meccanico("Paolo", []) == "Paolo"


@pytest.mark.parametrize("operatori,atteso", [(["Luca", {"nome": "Marco"}, "luca", "", None], ["Luca", "Marco"]),
                                              ([], []), (json.dumps(["A"]), ["A"]), (None, [])])
def test_meccanici_dalle_impostazioni(operatori, atteso):
    assert O.meccanici({"operatori": operatori}) == atteso


# ================================================================== primi orari liberi (senza database)
def _p(*intervalli):
    return [(a, b, {}) for a, b in intervalli]


def test_slot_primo_libero_e_dopo_occupato():
    per = {"A": _p((t(14, 8, 30), t(14, 12, 30))), "B": []}
    s = O.cerca_slot(2, ["A", "B"], per, [], OO, LUN, quanti=3)
    assert [(x["meccanico"], x["inizio"]) for x in s] == [("B", t(14, 8, 30)), ("A", t(14, 14)), ("A", t(15, 8, 30))]


def test_slot_a_cavallo_della_pausa():
    per = {"A": _p((t(14, 8, 30), t(14, 11, 30)))}
    s = O.cerca_slot(2, ["A"], per, [], OO, LUN, quanti=1)
    assert s[0]["inizio"] == t(14, 11, 30) and s[0]["fine"] == t(14, 15) and len(s[0]["pezzi"]) == 2


def test_slot_risorsa_unica_occupata_tutto_il_giorno():
    per = {None: _p((t(14, 8, 30), t(14, 18, 30)))}
    assert O.cerca_slot(1, [None], per, [], OO, LUN, quanti=1)[0]["inizio"] == t(15, 8, 30)


def test_slot_comuni_occupano_uno_qualsiasi():
    per = {"A": [], "B": _p((t(14, 8, 30), t(14, 12, 30)))}
    s = O.cerca_slot(2, ["A", "B"], per, _p((t(14, 8, 30), t(14, 10, 30))), OO, LUN, quanti=1, solo="A")
    assert s[0]["inizio"] == t(14, 10, 30)


def test_slot_comuni_con_due_liberi():
    s = O.cerca_slot(2, ["A", "B"], {"A": [], "B": []}, _p((t(14, 8, 30), t(14, 10, 30))), OO, LUN, quanti=2)
    assert [x["inizio"] for x in s] == [t(14, 8, 30), t(14, 8, 30)]


def test_slot_lavoro_di_un_giorno_intero():
    s = O.cerca_slot(8.5, ["A"], {"A": []}, [], OO, LUN, quanti=2)
    assert [x["inizio"] for x in s] == [t(14, 8, 30), t(15, 8, 30)]


def test_slot_troppo_lungo_nessuno():
    assert O.cerca_slot(9, ["A"], {"A": []}, [], OO, LUN, quanti=2) == []


@pytest.mark.parametrize("da,atteso", [(t(14, 9, 10), t(14, 9, 30)), (t(14, 9, 0), t(14, 9, 0)), (t(14, 18, 10), t(15, 8, 30)), (t(14, 18, 0), t(14, 18, 0)),
                                       (t(19, 19), t(21, 8, 30)), (t(20, 10), t(21, 8, 30)), (t(14, 12, 40), t(14, 14))])
def test_slot_da_quando(da, atteso):
    assert O.cerca_slot(0.5, ["A"], {"A": []}, [], OO, da, quanti=1)[0]["inizio"] == atteso


def test_slot_un_solo_per_meccanico_al_giorno():
    s = O.cerca_slot(1, ["A"], {"A": []}, [], OO, LUN, quanti=3)
    assert len({x["inizio"].date() for x in s}) == 3


def test_slot_solo_un_meccanico():
    s = O.cerca_slot(1, ["A", "B"], {"A": [], "B": []}, [], OO, LUN, quanti=3, solo="B")
    assert {x["meccanico"] for x in s} == {"B"}


def test_slot_sabato_mezza_giornata_salta_lavori_lunghi():
    o = O.orari_officina({**ORARI, "per_giorno": {"6": {"chiude": "12:30", "pausa": None}}})
    s = O.cerca_slot(6, ["A"], {"A": _p((t(18, 8, 30), t(18, 18, 30)))}, [], o, t(18, 8), quanti=1)
    assert s[0]["inizio"] == t(21, 8, 30)


def test_primo_spazio_riempie_la_giornata():
    per = {"A": _p((t(14, 8, 30), t(14, 10, 30)))}
    m, pezzi, h = O._primo_spazio(["A"], LUN, 12, OO, per, [])
    assert m == "A" and pezzi[0][0] == t(14, 10, 30) and h == 6.5


def test_pezzi_per_giorno():
    pz = O.pezzi_lavoro(t(14, 17, 30), 3, OO, stesso_giorno=False)
    assert O._pezzi_per_giorno(pz) == [(t(14, 17, 30), t(14, 18, 30), 1.0), (t(15, 8, 30), t(15, 10, 30), 2.0)]


# ================================================================== rischio della consegna
def _m(stato="ordinato", prev=None, nome="Pastiglie"):
    return {"descrizione": nome, "stato": stato, "arrivo_previsto": prev}


@pytest.mark.parametrize("args,livello,parola", [
    (("in_lavorazione", t(16, 17), LUN, [], 2, 20), None, None),
    (("in_lavorazione", t(13, 17), LUN, [], 2, None), "alto", "già passata"),
    (("attesa_ricambi", t(16, 17), LUN, [_m(prev="2026-12-17")], 2, 20), "alto", "dopo la consegna"),
    (("attesa_ricambi", t(16, 17), LUN, [_m(prev="2026-12-16")], 2, 20), "medio", "proprio il giorno"),
    (("attesa_ricambi", t(16, 17), LUN, [_m(prev="2026-12-15")], 2, 20), None, None),
    (("attesa_ricambi", t(16, 17), LUN, [_m(prev="2026-12-11")], 2, 20), "alto", "non è arrivato"),
    (("attesa_ricambi", t(16, 17), LUN, [_m(prev=None)], 2, 20), "medio", "non so quando"),
    (("attesa_ricambi", t(16, 17), LUN, [_m(stato="da ordinare")], 2, 20), "alto", "da ordinare"),
    (("attesa_ricambi", t(23, 17), LUN, [_m(stato="da ordinare")], 2, 20), "medio", "da ordinare"),
    (("in_lavorazione", t(16, 17), LUN, [], 30, 20), "alto", "servono ancora"),
    (("in_lavorazione", t(16, 17), LUN, [], 20, 20), None, None),
    (("in_lavorazione", t(16, 17), LUN, [], 2, 20, "attesa"), "medio", "preventivo"),
    (("in_lavorazione", t(16, 17), LUN, [], 2, 20, "approvato"), None, None),
    (("pronto", t(13, 17), LUN, [_m(prev=None)], 30, 1), None, None),
    (("consegnato", t(13, 17), LUN, [], 0, 0), None, None),
    (("fatturato", t(13, 17), LUN, [], 0, 0), None, None),
    (("annullato", t(13, 17), LUN, [], 0, 0), None, None),
    (("aperto", None, LUN, [], 0, 0), None, None),
    (("aperto", t(16, 17), LUN, [_m(prev="2026-12-17"), _m(prev=None, nome="Filtro")], 2, 20), "alto", "Filtro"),
])
def test_rischi_consegna(args, livello, parola):
    lv, motivi = O.rischi_consegna(*args)
    assert lv == livello
    if parola:
        assert any(parola in m for m in motivi), motivi
    else:
        assert motivi == []


# ================================================================== scadenze (senza database)
@pytest.mark.parametrize("d,n,atteso", [
    (date(2026, 1, 31), 1, date(2026, 2, 28)), (date(2024, 1, 31), 1, date(2024, 2, 29)), (date(2026, 12, 15), 1, date(2027, 1, 15)),
    (date(2026, 3, 31), -1, date(2026, 2, 28)), (date(2026, 5, 20), 24, date(2028, 5, 20)), (date(2026, 5, 20), 0, date(2026, 5, 20)),
    (date(2026, 1, 1), -1, date(2025, 12, 1)), (date(2026, 8, 31), 6, date(2027, 2, 28)),
])
def test_mesi(d, n, atteso):
    assert O._mesi(d, n) == atteso


@pytest.mark.parametrize("d,atteso", [(date(2028, 2, 3), date(2028, 2, 29)), (date(2026, 12, 1), date(2026, 12, 31)),
                                      (date(2026, 4, 30), date(2026, 4, 30)), (date(2027, 2, 14), date(2027, 2, 28))])
def test_fine_mese(d, atteso):
    assert O._fine_mese(d) == atteso


OGGI = date(2026, 12, 14)


def _s(desc, quando, km=None, stato="consegnato"):
    return {"descrizione": desc, "consegnato_il": quando, "km_ingresso": km, "stato": stato}


def test_scadenza_revisione_scritta():
    s = O.calcola_scadenze({"revisione_entro": "2027-01-10"}, [], OGGI)
    assert s == [{"tipo": "revisione", "entro": date(2027, 1, 10), "stimata": False, "da": "veicolo"}]


def test_scadenza_revisione_da_ultima_fatta():
    s = O.calcola_scadenze({}, [_s("Revisione ministeriale", "2025-03-10T10:00+01:00")], OGGI)
    assert s[0]["entro"] == date(2027, 3, 31) and s[0]["da"] == "ultima revisione"


@pytest.mark.parametrize("imm,atteso", [("2022-05-20", date(2028, 5, 31)), ("2023-01-15", date(2027, 1, 31)),
                                        ("15/01/2023", date(2027, 1, 31)), ("2020-11-30", date(2026, 11, 30)),
                                        ("2021-11-10", date(2027, 11, 30))])
def test_scadenza_revisione_da_immatricolazione(imm, atteso):
    s = O.calcola_scadenze({"dati": {"immatricolazione": imm}}, [], OGGI)
    assert s[0]["entro"] == atteso


def test_scadenza_immatricolazione_da_testo_json():
    assert O.calcola_scadenze({"dati": json.dumps({"data_immatricolazione": "2023-01-15"})}, [], OGGI)[0]["entro"] == date(2027, 1, 31)


def test_senza_dati_nessuna_scadenza_inventata():
    assert O.calcola_scadenze({"anno": 2019, "dati": {}}, [_s("Freni", "2026-01-01")], OGGI) == []


def test_scadenza_tagliando_12_mesi():
    s = O.calcola_scadenze({}, [_s("Tagliando", "2026-01-10")], OGGI)
    assert s == [{"tipo": "tagliando", "entro": date(2027, 1, 10), "stimata": True, "da": "ultimo tagliando", "km": None}]


def test_scadenza_tagliando_prima_per_i_km():
    s = O.calcola_scadenze({}, [_s("Tagliando", "2026-01-10", 50000), _s("Freni", "2025-01-10", 30000)], OGGI)
    assert s[0]["km"] == 65000 and s[0]["entro"] < date(2027, 1, 10)
    assert s[0]["entro"] == date(2026, 1, 10) + timedelta(days=int(15000 / (20000 / 365)))


def test_scadenza_tagliando_pochi_km_vale_la_data():
    s = O.calcola_scadenze({}, [_s("Tagliando", "2026-01-10", 50000), _s("Freni", "2025-01-10", 49000)], OGGI)
    assert s[0]["entro"] == date(2027, 1, 10)


def test_scadenze_ignorano_schede_aperte():
    assert O.calcola_scadenze({}, [_s("Tagliando", "2026-01-10", stato="aperto")], OGGI) == []


def test_scadenza_tagliando_scritto_vince():
    s = O.calcola_scadenze({"tagliando_entro": "2027-02-01"}, [_s("Tagliando", "2026-01-10")], OGGI)
    assert s == [{"tipo": "tagliando", "entro": date(2027, 2, 1), "stimata": False, "da": "veicolo"}]


@pytest.mark.parametrize("tipo,parola", [("revisione", "revisione"), ("tagliando", "tagliando")])
def test_testo_scadenza(tipo, parola):
    txt = O.testo_scadenza("Mario Rossi", {"marca": "Fiat", "modello": "Panda"},
                           {"tipo": tipo, "entro": date(2027, 1, 10), "km": 65000})
    assert txt.startswith("Buongiorno Mario,") and parola in txt and "Fiat Panda" in txt and "10/01/2027" in txt


# ================================================================== testi per il cliente
def test_testo_consegna_nuova():
    txt = O.testo_consegna("Mario Rossi", {"marca": "Fiat", "modello": "Panda"}, t(16, 17))
    assert txt == "Buongiorno Mario, la sua Fiat Panda sarà pronta mercoledì 16/12 alle 17:00. La avvisiamo appena è pronta. Grazie!"


def test_testo_consegna_spostata():
    txt = O.testo_consegna("Officina Verdi srl", None, t(17, 12), t(16, 17))
    assert "Officina Verdi srl" in txt and "spostata a giovedì 17/12 alle 12:00" in txt and "invece di mercoledì 16/12" in txt


def test_testo_consegna_senza_nome():
    assert O.testo_consegna(None, None, t(16, 17)).startswith("Buongiorno, la sua auto")


# ================================================================== righe dell'ordine
RIGHE_ORD = [{"codice": "A1", "descrizione": "Filtro olio", "riga_id": 7}, {"codice": "B2", "descrizione": "Filtro aria"},
             {"codice": "A1", "descrizione": "Filtro olio bis"}]


@pytest.mark.parametrize("voce,atteso", [({"riga": 2}, 1), ({"codice": "b2"}, 1), ({"descrizione": "aria"}, 1),
                                         ({"riga_id": 7}, 0), ({"riga": "3"}, 2), ({"descrizione": "bis"}, 2)])
def test_trova_riga_ordine(voce, atteso):
    assert O._trova_riga_ordine(RIGHE_ORD, voce) == atteso


@pytest.mark.parametrize("voce", [{"codice": "A1"}, {"descrizione": "filtro"}, {"riga": 5}, {"riga_id": 99}, {},
                                  {"codice": "ZZ"}, {"riga": "abc"}])
def test_trova_riga_ordine_errori(voce):
    with pytest.raises(D.Errore):
        O._trova_riga_ordine(RIGHE_ORD, voce)


@pytest.mark.parametrize("a,n", [({"righe": [{"codice": "A", "quantita": 1}]}, 1), ({"codice": "A", "quantita": 2}, 1),
                                 ({}, 0), ({"righe": json.dumps([{"riga": 1}])}, 1), ({"righe": []}, 0)])
def test_voci_arrivo(a, n):
    assert len(O._voci_arrivo(a)) == n


@pytest.mark.parametrize("righe", [["x"], [1, 2], [{"a": 1}] * 201])
def test_voci_arrivo_non_valide(righe):
    with pytest.raises(D.Errore):
        O._voci_arrivo({"righe": righe})


@pytest.mark.parametrize("r,atteso", [({"quantita": 3}, 3.0), ({"quantita": 0}, 0.0), ({"quantita": -1}, 0.0), ({}, 0.0),
                                      ({"quantita": "2,5"}, 2.5)])
def test_rimasto(r, atteso):
    assert O._rimasto(r) == atteso


# ================================================================== nota di credito TD04 (fattura_sdi esteso)
CEDENTE = {"denominazione": "WRC Auto srl", "piva": PIVA_SALONE, "regime_fiscale": "RF01", "indirizzo": "Via Milano",
           "civico": "10", "cap": "20099", "comune": "Sesto San Giovanni", "provincia": "MI"}
CESS = {"tipo": "privato", "nome": "Mario", "cognome": "Rossi", "codice_fiscale": CF_MARIO, "indirizzo": "Via Verdi 1",
        "cap": "20099", "comune": "Sesto", "provincia": "MI"}


def _doc(**kw):
    return {"numero": "8", "data": "2026-12-14", "anno": 2026, "regime": "ordinaria", "aliquota": 22, "importi_netti": True,
            "righe": [{"descrizione": "Tagliando", "importo": "100.00"}, {"descrizione": "Filtro", "importo": "10.40"}], **kw}


def test_td04_valido_con_fattura_collegata():
    xml, nome = F.genera_xml(CEDENTE, CESS, _doc(tipo_documento="TD04", fatture_collegate=[{"numero": "7", "data": "2026-12-12"}]))
    assert F.valida_struttura(xml) == []
    assert "<TipoDocumento>TD04</TipoDocumento>" in xml and "<IdDocumento>7</IdDocumento>" in xml
    assert xml.index("DatiGeneraliDocumento") < xml.index("DatiFattureCollegate") < xml.index("DatiBeniServizi")
    assert nome.endswith(".xml")


def test_td04_senza_fattura_collegata_non_valido():
    xml, _ = F.genera_xml(CEDENTE, CESS, _doc(tipo_documento="TD04"))
    assert any("TD04" in e for e in F.valida_struttura(xml))


def test_td01_resta_come_prima():
    xml, _ = F.genera_xml(CEDENTE, CESS, _doc())
    assert "<TipoDocumento>TD01</TipoDocumento>" in xml and "DatiFattureCollegate" not in xml and F.valida_struttura(xml) == []


@pytest.mark.parametrize("tipo", ["TD99", "XX", "TD02"])
def test_tipo_documento_non_gestito(tipo):
    with pytest.raises(ValueError):
        F.genera_xml(CEDENTE, CESS, _doc(tipo_documento=tipo))


def test_td04_minuscolo_accettato():
    xml, _ = F.genera_xml(CEDENTE, CESS, _doc(tipo_documento="td04", fatture_collegate=[{"numero": "7"}]))
    assert "<TipoDocumento>TD04</TipoDocumento>" in xml and F.valida_struttura(xml) == []


def test_leggi_fattura_e_ricrea():
    xml, _ = F.genera_xml(CEDENTE, CESS, _doc())
    f = O.leggi_fattura(xml)
    assert f["numero"] == "8" and f["tipo"] == "TD01" and f["cessionario"]["tipo"] == "privato"
    assert f["cedente"]["piva"] == PIVA_SALONE and str(f["totale"]) == "134.69"
    xml2, _ = F.genera_xml({k: v for k, v in f["cedente"].items() if k not in ("nome", "cognome")}, f["cessionario"],
                           _doc(righe=f["righe"], tipo_documento="TD04", fatture_collegate=[{"numero": "8", "data": "2026-12-14"}]))
    assert F.valida_struttura(xml2) == [] and O.leggi_fattura(xml2)["totale"] == f["totale"]


def test_leggi_fattura_azienda():
    cess = {"tipo": "azienda", "denominazione": "Rossi srl", "piva": "01234567897", "indirizzo": "Via X", "cap": "20100",
            "comune": "Milano", "provincia": "MI", "codice_destinatario": "ABC1234"}
    xml, _ = F.genera_xml(CEDENTE, cess, _doc())
    f = O.leggi_fattura(xml)
    assert f["cessionario"]["tipo"] == "azienda" and f["cessionario"]["codice_destinatario"] == "ABC1234"


# ================================================================== token del preventivo (senza database)
def test_firma_stabile_e_diversa_per_chiave():
    assert O._firma(1, 100, "a") == O._firma(1, 100, "a") != O._firma(1, 100, "b")
    assert O._firma(1, 100, "a") != O._firma(2, 100, "a") != O._firma(1, 101, "a")


def test_token_forma():
    tok = O.token_preventivo(12, t(21, 8), "chiave")
    assert re.fullmatch(r"12\.\d+\.[A-Za-z0-9_-]{32}", tok)
    assert O.link_preventivo(tok).endswith("/studio/preventivo/" + tok)


@pytest.mark.parametrize("token", ["", "abc", "1.2", "1.2.corta", "x.1.aaaaaaaaaaaaaaaaaaaaaaaa", "0.1.aaaaaaaaaaaaaaaaaaaaaaaa",
                                   "99999999999999999999.1.aaaaaaaaaaaaaaaaaaaaaa", "1.2.<script>alert(1)</script>"])
def test_token_falsi_senza_database(token):
    class Muto:
        def execute(self, *a):
            raise AssertionError("niente database per un token mal fatto")
    assert O.leggi_token(Muto(), token, LUN) == (None, "falso")


def test_base_url(monkeypatch):
    monkeypatch.setenv("PUBLIC_URL", "https://esempio.it/")
    assert O.base_url() == "https://esempio.it"


# ================================================================== avvisi mai di notte
class Vietato:
    def execute(self, *a, **k):
        raise AssertionError("di notte niente database e niente avvisi")

    def rollback(self):
        pass

    def commit(self):
        pass


@pytest.mark.parametrize("ora", [22, 23, 0, 3, 7])
@pytest.mark.parametrize("nome", [n for n, _f in O.CONTROLLI])
def test_controlli_in_silenzio(nome, ora):
    f = dict(O.CONTROLLI)[nome]
    assert f(Vietato(), 1, t(15, ora, 30)) == 0


@pytest.mark.parametrize("ora", [8, 10, 12, 14, 16])
def test_consegne_domani_solo_dalle_17(ora):
    assert O.controllo_domani(Vietato(), 1, t(15, ora)) == 0


def test_automazioni_di_notte_non_chiamano_i_moduli():
    from dealfinder.web import studio_api as SA
    assert SA.automazioni(Vietato(), 1, t(15, 23), cacce=False) == 0


# ================================================================== registro del modulo, strumenti, JS
def test_modulo_registrato():
    from dealfinder.web import studio_moduli as M
    assert "officina" in M.MODULI
    M.ricarica()
    assert O.__name__ in [m.__name__ for m in M.moduli()]
    assert "studio_officina.js" in M.script()


def test_strumenti_nei_tools_e_ben_formati():
    from dealfinder.web import studio_cervello as C
    nomi = [x["name"] for x in C.tools()]
    assert len(nomi) == len(set(nomi))
    attesi = {"consegne", "imposta_consegna", "ricambi_in_arrivo", "arrivo_parziale", "preventivo", "primi_orari_liberi",
              "carico_officina", "annulla_scheda", "nota_di_credito"}
    assert attesi <= set(nomi)
    for x in C.tools():
        for k, v in x["input_schema"].get("properties", {}).items():
            assert isinstance(v.get("type"), str), (x["name"], k)
    assert {"annulla_scheda", "nota_di_credito"} <= C.conferme()
    assert not ({"consegne", "preventivo", "arrivo_parziale"} & C.conferme())


def test_gestori_prepara_esito_sezione():
    from dealfinder.web import studio_cervello as C
    assert set(O.GESTORI) == {n for n, *_r in O.STRUMENTI}
    assert set(O.PREPARA) == {n for n, *_r, c in O.STRUMENTI if c}
    assert C.sezione("consegne") == "consegne" and C.sezione("movimenti_magazzino") == "magazzino"
    assert C.frase_esito("annulla_scheda", {"ok": True, "scheda": 4, "rimessi_a_magazzino": [{}, {}]}) == \
        "Fatto: scheda 4 annullata, ho rimesso a magazzino 2 ricambi."
    assert "Nota di credito 9/2026" in C.frase_esito("nota_di_credito", {"ok": True, "numero": "9/2026"})


def test_prompt_dell_assistente():
    from dealfinder.web import studio_moduli as M
    assert "imposta_consegna" in M.prompt() and "annulla_scheda" in M.prompt()


def test_link_dagli_esiti():
    from dealfinder.web import studio_cervello as C
    out = {"messaggio_cliente": {"testo": "x", "whatsapp": "https://wa.me/39333?text=x", "email": None},
           "scarica": "/api/studio/officina/lavori/3/nota_credito.xml"}
    tipi = {x["tipo"] for x in C.link_da(out)}
    assert tipi == {"whatsapp", "scarica"}


def test_rotte_registrate():
    from dealfinder.web import studio_api as SA
    paths = {getattr(r, "path", None) for r in SA.ROTTE}
    assert {"/api/studio/officina/consegne", "/api/studio/officina/ordini/{id:int}/arrivo", "/studio/preventivo/{token}",
            "/api/studio/officina/lavori/{id:int}/nota_credito.xml", "/api/studio/officina/scheda/{numero:int}/{azione}"} <= paths


def test_js_del_modulo():
    js = (RADICE / "dealfinder/web/static/scovo/studio_officina.js").read_text()
    assert 'registraTab("consegne"' in js and "window.Studio" in js
    # i dati del server non entrano mai nell'HTML senza esc(): un ${oggetto.campo} nudo è ammesso solo nei toast
    # (textContent) e nei titoli delle finestre (finestra() li escapa)
    for riga in js.splitlines():
        if "toast(" in riga or "finestra(`" in riga:
            continue
        nudi = re.findall(r"\$\{\s*(?:x|c|o|r|p|s|m|g|l|a|out|d)\.[\w.]+\s*\}", riga)
        assert not nudi, f"dato non escapato nel JS: {nudi} in {riga.strip()[:120]}"
    assert js.count("esc(") > 60


def test_js_sintassi():
    node = shutil.which("node")
    if not node:
        pytest.skip("node non disponibile")
    r = subprocess.run([node, "--check", str(RADICE / "dealfinder/web/static/scovo/studio_officina.js")], capture_output=True)
    assert r.returncode == 0, r.stderr


def test_migrazione_idempotente_nel_testo():
    sql = (RADICE / "db/migrations/082_studio_officina.sql").read_text()
    for riga in re.findall(r"(?im)^\s*(CREATE (?:TABLE|INDEX|UNIQUE INDEX)[^\n]*)", sql):
        assert "IF NOT EXISTS" in riga, riga
    for riga in re.findall(r"(?im)^\s*(ALTER TABLE[^\n]*)", sql):
        assert "IF NOT EXISTS" in riga or "ADD CONSTRAINT" in riga, riga
    assert "DROP TRIGGER IF EXISTS" in sql and "CREATE OR REPLACE FUNCTION" in sql


# ================================================================== con Postgres vero
_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_officina")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, "
                       "permessi TEXT[] DEFAULT '{auto}', active BOOLEAN DEFAULT true, role TEXT)")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra(db, "066_gestionale.sql", "067_gestionale_canali.sql", "068_gestionale_inserimento.sql",
                          "070_gestionale_comprata.sql", "071_gestionale_annunci_rata.sql", "072_gestionale_pratica.sql",
                          "073_foto_risparmio.sql", "074_studio.sql", "075_studio_venduta_a.sql", "076_studio_indici.sql",
                          "082_studio_officina.sql")
            pg_vero.migra(db, "082_studio_officina.sql")                   # idempotente: la seconda volta non cambia nulla
        _PG["db"] = db
    return _PG["db"]


@pytest.fixture
def db():
    d = _db()
    if d is None:
        pytest.skip("Postgres vero non disponibile")
    return d


@pytest.fixture(autouse=True)
def _senza_sdi(monkeypatch):
    monkeypatch.delenv("FATTURA_API_KEY", raising=False)


@pytest.fixture
def orologio(monkeypatch):
    """D.ora() simulato (le date dette a voce, 'domani', si contano da qui)."""
    stato = {"t": LUN}
    monkeypatch.setattr(D, "ora", lambda: stato["t"])
    return stato


def salone(db, meccanici=("Luca", "Marco", "Gianni"), fiscale=False) -> int:
    did = db.execute("INSERT INTO dealers (name) VALUES ('WRC Auto') RETURNING id").fetchone()["id"]
    D.salva_impostazioni(db, did, {"operatori": list(meccanici), "tariffa_oraria": 50,
                                   "fornitori": [{"nome": "Ricambi Nord", "email": "ordini@rn.example", "telefono": "0212345678"}]})
    if fiscale:
        db.execute("INSERT INTO gestionale_pratica_saloni (dealer_id, ragione_sociale, piva, indirizzo, civico, cap, comune, provincia) "
                   "VALUES (%s, 'WRC Auto srl', %s, 'Via Milano', '10', '20099', 'Sesto San Giovanni', 'MI')", (did, PIVA_SALONE))
    return did


@pytest.fixture
def did(db):
    return salone(db)


def scheda(db, did, desc="Tagliando e pastiglie", cliente="Mario Rossi", tel="3331234567", targa=None, **kw) -> dict:
    targa = targa or "".join(random.choice("ABCDEFGHJKLMNPRSTVWXYZ") for _ in range(2)) + str(random.randint(100, 999)) + "XY"
    return D.apri_lavoro(db, did, {"descrizione": desc, "cliente": cliente, "telefono": tel, "targa": targa,
                                   "marca": "Fiat", "modello": "Panda", **kw})


def qta(db, did, codice) -> float:
    r = db.execute("SELECT quantita FROM studio_ricambi WHERE dealer_id=%s AND codice=%s", (did, codice)).fetchone()
    return float(r["quantita"]) if r else 0.0


def registro_coerente(db, did):
    """Per ogni ricambio la somma dei movimenti è la quantità in magazzino (il registro non perde nulla)."""
    for r in db.execute("SELECT r.id, r.quantita, COALESCE((SELECT sum(m.quantita) FROM studio_movimenti m WHERE m.ricambio_id=r.id), 0) AS s "
                        "FROM studio_ricambi r WHERE r.dealer_id=%s", (did,)).fetchall():
        assert abs(float(r["quantita"]) - float(r["s"])) < 0.001, r
        assert float(r["quantita"]) >= 0


# ------------------------------------------------------------------ movimenti di magazzino (trigger)
def test_migrazione_colonne_e_tabelle(db):
    for tab, col in (("studio_lavori", "consegna_il"), ("studio_righe", "quantita_arrivata"), ("studio_ordini", "arrivo_previsto"),
                     ("studio_agenda", "meccanico"), ("studio_preventivi", "risposta_ip"), ("studio_movimenti", "chi"),
                     ("studio_arrivi", "quantita"), ("studio_lavori", "nc_numero")):
        assert db.execute("SELECT 1 FROM information_schema.columns WHERE table_name=%s AND column_name=%s", (tab, col)).fetchone()
    assert O._pronto(db)


def test_movimenti_carico_scarico_rientro(db, did):
    D.carica_ricambio(db, did, {"codice": "OC90", "descrizione": "Filtro olio", "quantita": 5, "costo": 8})
    l = scheda(db, did)
    D.aggiungi_riga(db, did, {"_id": l["id"], "codice": "OC90", "quantita": 2})
    riga = db.execute("SELECT id FROM studio_righe WHERE lavoro_id=%s", (l["id"],)).fetchone()["id"]
    D.togli_riga(db, did, {"riga_id": riga})
    mv = O.movimenti(db, did, {})["movimenti"]
    assert [m["tipo"] for m in mv] == ["rientro", "scarico", "carico"]
    assert mv[1]["scheda"] == l["numero"] and mv[0]["scheda"] == l["numero"] and mv[1]["quantita"] == -2
    assert mv[1]["prima"] == 5 and mv[1]["dopo"] == 3
    registro_coerente(db, did)


def test_movimenti_inventario_reso_rettifica(db, did):
    D.carica_ricambio(db, did, {"codice": "P1", "descrizione": "Pastiglie", "quantita": 4})
    O.movimento(db, did, {"tipo": "reso", "codice": "P1", "quantita": 1, "chi": "Luca", "note": "difettose"})
    O.movimento(db, did, {"tipo": "inventario", "codice": "p1", "quantita": 2, "chi": "Marco"})
    O.movimento(db, did, {"tipo": "rettifica", "descrizione": "Pastiglie", "quantita": -1})
    O.movimento(db, did, {"tipo": "carico", "codice": "P1", "descrizione": "Pastiglie", "quantita": 3, "chi": "Gianni"})
    mv = O.movimenti(db, did, {"testo": "p1"})["movimenti"]
    assert [(m["tipo"], m["quantita"], m["chi"]) for m in mv] == [("carico", 3, "Gianni"), ("rettifica", -1, None),
                                                                   ("inventario", -1, "Marco"), ("reso", -1, "Luca"),
                                                                   ("carico", 4, None)]
    assert qta(db, did, "P1") == 4
    assert O.movimenti(db, did, {"tipo": "reso"})["movimenti"][0]["note"] == "difettose"
    registro_coerente(db, did)


@pytest.mark.parametrize("a,parola", [
    ({"tipo": "reso", "codice": "P1", "quantita": 99}, "solo"), ({"tipo": "inventario", "codice": "P1", "quantita": -1}, "negativa"),
    ({"tipo": "boh", "codice": "P1", "quantita": 1}, "movimento"), ({"tipo": "reso", "codice": "ZZ", "quantita": 1}, "non trovato"),
    ({"tipo": "reso", "codice": "P1"}, "quantità"), ({"tipo": "rettifica", "codice": "P1", "quantita": -9}, "solo"),
])
def test_movimenti_errori(db, did, a, parola):
    D.carica_ricambio(db, did, {"codice": "P1", "descrizione": "Pastiglie", "quantita": 4})
    with pytest.raises(D.Errore) as e:
        O.movimento(db, did, a)
    assert parola in str(e.value)
    assert qta(db, did, "P1") == 4


def test_movimenti_inventario_uguale_si_registra(db, did):
    D.carica_ricambio(db, did, {"codice": "P1", "descrizione": "Pastiglie", "quantita": 4})
    O.movimento(db, did, {"tipo": "inventario", "codice": "P1", "quantita": 4, "chi": "Luca"})
    assert O.movimenti(db, did, {"tipo": "inventario"})["movimenti"][0]["quantita"] == 0


def test_movimenti_tipo_non_valido(db, did):
    with pytest.raises(D.Errore):
        O.movimenti(db, did, {"tipo": "furto"})


def test_movimenti_isolati_tra_saloni(db, did):
    D.carica_ricambio(db, did, {"codice": "X1", "descrizione": "Cinghia", "quantita": 1})
    altro = salone(db)
    assert O.movimenti(db, altro, {})["movimenti"] == []


def test_ricambio_ambiguo_per_descrizione(db, did):
    D.carica_ricambio(db, did, {"codice": "F1", "descrizione": "Filtro olio Fiat", "quantita": 1})
    D.carica_ricambio(db, did, {"codice": "F2", "descrizione": "Filtro olio Ford", "quantita": 1})
    with pytest.raises(D.Errore) as e:
        O.movimento(db, did, {"tipo": "reso", "descrizione": "filtro olio", "quantita": 1})
    assert "codice" in str(e.value)


# ------------------------------------------------------------------ consegne
def test_imposta_consegna_e_messaggio(db, did):
    l = scheda(db, did)
    out = O.imposta_consegna(db, did, {"_id": l["id"], "quando": "2026-12-16 17:00", "_adesso": LUN, "meccanico": "luca",
                                       "ore_stimate": 3})
    assert out["consegna_il"] == "2026-12-16T17:00+01:00" and out["meccanico"] == "Luca" and out["ore_stimate"] == 3
    assert out["messaggio_cliente"]["whatsapp"].startswith("https://wa.me/393331234567?text=")
    assert "pronta mercoledì 16/12 alle 17:00" in out["messaggio_cliente"]["testo"]
    stessa = O.imposta_consegna(db, did, {"_id": l["id"], "quando": "2026-12-16 17:00", "_adesso": LUN})
    assert "messaggio_cliente" not in stessa and "spostata_da" not in stessa
    sp = O.imposta_consegna(db, did, {"_id": l["id"], "quando": "2026-12-17 12:00", "_adesso": LUN})
    assert sp["spostata_da"] == "mercoledì 16/12 alle 17:00" and "spostata a giovedì 17/12" in sp["messaggio_cliente"]["testo"]
    r = db.execute("SELECT consegna_prima FROM studio_lavori WHERE id=%s", (l["id"],)).fetchone()
    assert D.dt(r["consegna_prima"]) == t(16, 17)


def test_consegna_senza_ora_alla_chiusura(db, did):
    l = scheda(db, did)
    assert O.imposta_consegna(db, did, {"_id": l["id"], "quando": "2026-12-16", "_adesso": LUN})["consegna_il"] == "2026-12-16T18:30+01:00"


@pytest.mark.parametrize("quando,parola", [("2026-12-20 10:00", "chiusa"), ("2026-12-10 10:00", "passata")])
def test_consegna_attenzione(db, did, quando, parola):
    l = scheda(db, did)
    assert parola in O.imposta_consegna(db, did, {"_id": l["id"], "quando": quando, "_adesso": LUN})["attenzione"]


@pytest.mark.parametrize("a", [{}, {"meccanico": "Paolo"}, {"ore_stimate": 0}, {"ore_stimate": "tante"}, {"quando": "boh"},
                               {"ore_stimate": 900}])
def test_consegna_errori(db, did, a):
    l = scheda(db, did)
    with pytest.raises(D.Errore):
        O.imposta_consegna(db, did, {"_id": l["id"], "_adesso": LUN, **a})


def test_consegna_scheda_annullata_o_di_altri(db, did):
    l = scheda(db, did)
    db.execute("UPDATE studio_lavori SET stato='annullato' WHERE id=%s", (l["id"],))
    with pytest.raises(D.Errore):
        O.imposta_consegna(db, did, {"_id": l["id"], "quando": "2026-12-16 17:00"})
    with pytest.raises(D.Errore):
        O.imposta_consegna(db, salone(db), {"_id": scheda(db, did)["id"], "quando": "2026-12-16 17:00"})


def test_consegna_senza_cliente_niente_messaggio(db, did):
    l = D.apri_lavoro(db, did, {"descrizione": "Preparazione", "targa": "ZZ999ZZ"})
    out = O.imposta_consegna(db, did, {"_id": l["id"], "quando": "2026-12-16 17:00", "_adesso": LUN})
    assert out["ok"] and "messaggio_cliente" not in out


def test_calendario_consegne(db, did):
    a = scheda(db, did, "Tagliando")
    b = scheda(db, did, "Frizione")
    c = scheda(db, did, "Freni")
    d = scheda(db, did, "Gomme")
    O.imposta_consegna(db, did, {"_id": a["id"], "quando": "2026-12-15 12:00", "_adesso": LUN})
    O.imposta_consegna(db, did, {"_id": b["id"], "quando": "2026-12-15 18:00", "_adesso": LUN})
    O.imposta_consegna(db, did, {"_id": c["id"], "quando": "2026-12-11 18:00", "_adesso": LUN})
    O.imposta_consegna(db, did, {"_id": d["id"], "quando": "2026-12-12 18:00", "_adesso": LUN})
    db.execute("UPDATE studio_lavori SET stato='consegnato' WHERE id=%s", (d["id"],))
    out = O.consegne(db, did, {"_adesso": LUN})
    assert [g["giorno"] for g in out["calendario"]] == ["2026-12-15"]
    assert [x["numero"] for x in out["calendario"][0]["consegne"]] == [a["numero"], b["numero"]]
    assert [x["numero"] for x in out["in_ritardo"]] == [c["numero"]] and out["in_ritardo"][0]["rischio"] == "alto"
    assert out["totale"] == 3
    # frizione (5 ore stimate) entro martedì 18: ci sono 17 ore: niente rischio per le ore
    assert out["calendario"][0]["consegne"][1]["rischio"] is None


def test_consegna_a_rischio_per_ore_del_meccanico(db, did):
    l = scheda(db, did, "Distribuzione")
    O.imposta_consegna(db, did, {"_id": l["id"], "quando": "2026-12-14 12:00", "_adesso": LUN, "meccanico": "Luca"})
    db.execute("INSERT INTO studio_agenda (dealer_id, tipo, titolo, inizio, durata_min, meccanico) VALUES "
               "(%s, 'officina', 'Altro lavoro', %s, 120, 'Luca')", (did, t(14, 8, 30)))
    x = O.consegne(db, did, {"_adesso": LUN})["calendario"][0]["consegne"][0]
    assert x["ore_disponibili"] == 1.5 and x["rischio"] == "alto" and any("servono ancora 4" in m for m in x["motivi"])


def test_consegna_a_rischio_per_ricambio(db, did):
    l = scheda(db, did, "Freni")
    D.aggiungi_riga(db, did, {"_id": l["id"], "descrizione": "Dischi", "codice": "D1", "costo": 40})
    O.imposta_consegna(db, did, {"_id": l["id"], "quando": "2026-12-18 17:00", "_adesso": LUN})
    o = D.prepara_ordine(db, did, {"_id": l["id"]})
    D.invia_ordine(db, did, {"ordine_id": o["ordine_id"]})
    out = O.imposta_arrivo(db, did, {"ordine_id": o["ordine_id"], "data": "2026-12-19", "_adesso": LUN})
    assert out["consegne_a_rischio"][0]["scheda"] == l["numero"]
    x = O.consegne(db, did, {"_adesso": LUN})["calendario"][0]["consegne"][0]
    assert x["rischio"] == "alto" and x["ricambi_mancanti"][0]["arrivo_previsto"] == "2026-12-19"
    O.imposta_arrivo(db, did, {"ordine_id": o["ordine_id"], "data": "2026-12-16", "_adesso": LUN})
    assert O.consegne(db, did, {"_adesso": LUN})["calendario"][0]["consegne"][0]["rischio"] is None


# ------------------------------------------------------------------ ricambi in arrivo
def _ordine_scheda(db, did, righe=(("Dischi", "D1", 2),), invia=True):
    l = scheda(db, did, "Freni")
    for desc, cod, q in righe:
        D.aggiungi_riga(db, did, {"_id": l["id"], "descrizione": desc, "codice": cod, "costo": 20, "quantita": q})
    o = D.prepara_ordine(db, did, {"_id": l["id"]})
    if invia:
        D.invia_ordine(db, did, {"ordine_id": o["ordine_id"]})
    return l, o["ordine_id"]


def test_in_arrivo_stima_giorno_dopo_l_invio(db, did):
    _l, oid = _ordine_scheda(db, did)
    db.execute("UPDATE studio_ordini SET inviato_il=%s WHERE id=%s", (t(11, 10), oid))       # venerdì
    r = O.ricambi_in_arrivo(db, did, {"_adesso": LUN})
    assert r["in_ritardo"][0]["arrivo_previsto"] == "2026-12-12" and r["in_ritardo"][0]["stimato"]
    assert r["in_ritardo"][0]["giorni_ritardo"] == 2


@pytest.mark.parametrize("data,gruppo", [("2026-12-14", "oggi"), ("2026-12-15", "domani"), ("2026-12-18", "prossimi"),
                                         ("2026-12-10", "in_ritardo")])
def test_in_arrivo_gruppi(db, did, data, gruppo):
    _l, oid = _ordine_scheda(db, did)
    O.imposta_arrivo(db, did, {"ordine_id": oid, "data": data, "_adesso": LUN})
    r = O.ricambi_in_arrivo(db, did, {"_adesso": LUN})
    assert [x["ordine_id"] for x in r[gruppo]] == [oid] and r["da_arrivare"] == 1
    solo = O.ricambi_in_arrivo(db, did, {"_adesso": LUN, "quando": "ritardo" if gruppo == "in_ritardo" else gruppo})
    assert list(solo) in ([gruppo, "arrivati_oggi", "da_arrivare"],)


def test_in_arrivo_bozza_non_conta(db, did):
    _ordine_scheda(db, did, invia=False)
    r = O.ricambi_in_arrivo(db, did, {"_adesso": LUN})
    assert r["da_arrivare"] == 0 and r["ordini_in_bozza"] == 1


def test_imposta_arrivo_per_scheda_e_riga(db, did):
    l, oid = _ordine_scheda(db, did, (("Dischi", "D1", 2), ("Pastiglie", "P1", 1)))
    out = O.imposta_arrivo(db, did, {"_id": l["id"], "data": "2026-12-16", "_adesso": LUN})
    assert out["righe"] == 2
    rid = db.execute("SELECT id FROM studio_righe WHERE lavoro_id=%s AND codice='P1'", (l["id"],)).fetchone()["id"]
    O.imposta_arrivo(db, did, {"riga_id": rid, "data": "2026-12-17", "_adesso": LUN})
    righe = {r["codice"]: r["arrivo_previsto"] for r in db.execute("SELECT codice, arrivo_previsto FROM studio_righe WHERE lavoro_id=%s",
                                                                    (l["id"],)).fetchall()}
    assert righe == {"D1": "2026-12-16", "P1": "2026-12-17"}


@pytest.mark.parametrize("a", [{"ordine_id": 999999, "data": "2026-12-16"}, {"riga_id": 999999, "data": "2026-12-16"},
                               {"ordine_id": None, "data": ""}, {"data": "boh", "lavoro_id": 1}])
def test_imposta_arrivo_errori(db, did, a):
    with pytest.raises(D.Errore):
        O.imposta_arrivo(db, did, {**a, "_adesso": LUN})


def test_imposta_arrivo_ordine_gia_arrivato(db, did):
    _l, oid = _ordine_scheda(db, did)
    D.ordine_arrivato(db, did, {"ordine_id": oid})
    with pytest.raises(D.Errore):
        O.imposta_arrivo(db, did, {"ordine_id": oid, "data": "2026-12-16"})


def test_imposta_arrivo_data_passata(db, did):
    _l, oid = _ordine_scheda(db, did)
    assert "passata" in O.imposta_arrivo(db, did, {"ordine_id": oid, "data": "2026-12-01", "_adesso": LUN})["attenzione"]


def test_imposta_arrivo_scheda_senza_mancanti(db, did):
    l = scheda(db, did)
    assert O.imposta_arrivo(db, did, {"_id": l["id"], "data": "2026-12-16", "_adesso": LUN})["ok"] is False


# ------------------------------------------------------------------ arrivo parziale
def test_arrivo_parziale_e_poi_tutto(db, did):
    l, oid = _ordine_scheda(db, did, (("Dischi", "D1", 2), ("Pastiglie", "P1", 4)))
    a = O.arrivo_parziale(db, did, {"ordine_id": oid, "righe": [{"codice": "D1", "quantita": 2}, {"codice": "P1", "quantita": 1}],
                                    "_adesso": LUN, "chi": "Luca"})
    assert a["ok"] and not a["completo"] and a["mancano"] == [{"riga": 2, "descrizione": "Pastiglie", "quantita": 3.0}]
    assert a["schede_sbloccate"] == []
    st = {r["codice"]: (r["stato"], float(r["quantita_arrivata"])) for r in
          db.execute("SELECT codice, stato, quantita_arrivata FROM studio_righe WHERE lavoro_id=%s", (l["id"],)).fetchall()}
    assert st == {"D1": ("arrivato", 2.0), "P1": ("ordinato", 1.0)}
    b = O.arrivo_parziale(db, did, {"ordine_id": oid, "tutto": True, "_adesso": LUN})
    assert b["completo"] and b["schede_sbloccate"] == [l["numero"]]
    o = db.execute("SELECT stato, righe FROM studio_ordini WHERE id=%s", (oid,)).fetchone()
    assert o["stato"] == "arrivato" and [r["arrivata"] for r in o["righe"]] == [2, 4]
    with pytest.raises(D.Errore):
        O.arrivo_parziale(db, did, {"ordine_id": oid, "tutto": True})
    arr = O.arrivati(db, did, LUN.date())
    assert sum(x["quantita"] for x in arr["ricambi"]) == 6 and arr["schede_sbloccate"] == [l["numero"]]
    assert {x["chi"] for x in arr["ricambi"]} == {"Luca", None}


@pytest.mark.parametrize("a,parola", [({"codice": "D1", "quantita": 5}, "ne mancavano"), ({"codice": "ZZ", "quantita": 1}, "non trovo"),
                                      ({"codice": "D1", "quantita": 0}, "maggiore"), ({}, "dimmi cosa"),
                                      ({"codice": "D1", "quantita": "tanti"}, "quantità")])
def test_arrivo_parziale_errori(db, did, a, parola):
    _l, oid = _ordine_scheda(db, did)
    with pytest.raises(D.Errore) as e:
        O.arrivo_parziale(db, did, {"ordine_id": oid, **a})
    assert parola in str(e.value)
    assert db.execute("SELECT stato FROM studio_ordini WHERE id=%s", (oid,)).fetchone()["stato"] == "inviato"


def test_arrivo_parziale_scorta_va_a_magazzino(db, did):
    D.carica_ricambio(db, did, {"codice": "OC90", "descrizione": "Filtro olio", "quantita": 0, "scorta_min": 3, "costo": 8})
    o = D.prepara_ordine(db, did, {"sotto_scorta": True})
    D.invia_ordine(db, did, {"ordine_id": o["ordine_id"]})
    a = O.arrivo_parziale(db, did, {"ordine_id": o["ordine_id"], "codice": "OC90", "quantita": 2, "chi": "Marco", "_adesso": LUN})
    assert a["caricati_in_magazzino"] == 1 and qta(db, did, "OC90") == 2
    m = O.movimenti(db, did, {"tipo": "carico", "_adesso": LUN})["movimenti"][0]
    assert m["ordine_id"] == o["ordine_id"] and m["chi"] == "Marco"
    # il resto con il tasto "arrivato" di base: carica solo quello che mancava (6 ordinati = 3x2 - 0)
    D.ordine_arrivato(db, did, {"ordine_id": o["ordine_id"]})
    assert qta(db, did, "OC90") == 6
    registro_coerente(db, did)


def test_arrivo_parziale_poi_arrivato_di_base_sulla_scheda(db, did):
    l, oid = _ordine_scheda(db, did, (("Dischi", "D1", 2),))
    O.arrivo_parziale(db, did, {"ordine_id": oid, "codice": "D1", "quantita": 1, "_adesso": LUN})
    out = D.ordine_arrivato(db, did, {"ordine_id": oid})
    assert out["schede_sbloccate"] == [l["numero"]]
    arr = O.arrivati(db, did, D.ora().date())
    assert any(x["scheda"] == l["numero"] for x in arr["ricambi"])


def test_arrivo_parziale_ordine_di_altro_salone(db, did):
    _l, oid = _ordine_scheda(db, did)
    with pytest.raises(D.Errore):
        O.arrivo_parziale(db, salone(db), {"ordine_id": oid, "tutto": True})


def test_arrivo_parziale_ordine_cambiato_nel_frattempo(db, did, monkeypatch):
    _l, oid = _ordine_scheda(db, did)
    vero = D._ordine_riga

    def vecchio(conn, d, a):
        o = vero(conn, d, a)
        conn.execute("UPDATE studio_ordini SET righe = righe || '[{\"descrizione\": \"extra\", \"quantita\": 1}]'::jsonb WHERE id=%s", (oid,))
        return o
    monkeypatch.setattr(D, "_ordine_riga", vecchio)
    with pytest.raises(D.Errore) as e:
        O.arrivo_parziale(db, did, {"ordine_id": oid, "tutto": True})
    assert "cambiato" in str(e.value)


# ------------------------------------------------------------------ preventivi
def _con_righe(db, did, **kw):
    l = scheda(db, did, **kw)
    D.aggiungi_riga(db, did, {"_id": l["id"], "descrizione": "Pastiglie", "prezzo": 50, "quantita": 2})
    return l


def test_preventivo_crea_e_approva(db, did):
    l = _con_righe(db, did)
    p = O.crea_preventivo(db, did, {"_id": l["id"], "_adesso": LUN})
    assert p["imponibile"] == 100 + 3 * 50 and p["totale"] == round(250 * 1.22, 2)
    assert p["righe"][-1]["descrizione"].startswith("Manodopera") and "approvare qui" in p["messaggio_cliente"]["testo"]
    tok = p["link"].rsplit("/", 1)[1]
    html_, st = O.pagina_preventivo(db, tok, adesso=LUN)
    assert st == 200 and "Approvo il preventivo" in html_ and "305,00 €" in html_
    assert db.execute("SELECT stato FROM studio_preventivi WHERE id=%s", (p["preventivo_id"],)).fetchone()["stato"] == "attesa"
    esito, r = O.approva_preventivo(db, tok, "203.0.113.5", "Mozilla", adesso=t(14, 10))
    assert esito == "approvato" and r["risposta_ip"] == "203.0.113.5"
    assert db.execute("SELECT preventivo_ok FROM studio_lavori WHERE id=%s", (l["id"],)).fetchone()["preventivo_ok"] is True
    assert O.approva_preventivo(db, tok, "1.1.1.1", adesso=t(14, 11))[0] == "gia_approvato"
    av = db.execute("SELECT * FROM studio_avvisi WHERE dealer_id=%s AND chiave=%s", (did, f"prevok:{p['preventivo_id']}")).fetchone()
    assert av and av["urgente"]
    assert "approvato" in O.pagina_preventivo(db, tok, adesso=t(14, 12))[0]
    assert O.stato_preventivo(db, did, {"_id": l["id"], "_adesso": t(14, 12)})["stato"] == "approvato"


def test_preventivo_approvato_di_notte_avviso_alle_8(db, did):
    l = _con_righe(db, did)
    p = O.crea_preventivo(db, did, {"_id": l["id"], "_adesso": LUN})
    O.approva_preventivo(db, p["link"].rsplit("/", 1)[1], adesso=t(14, 23, 15))
    av = db.execute("SELECT quando FROM studio_avvisi WHERE dealer_id=%s AND chiave=%s", (did, f"prevok:{p['preventivo_id']}")).fetchone()
    assert D.dt(av["quando"]) == t(15, 8)


def test_preventivo_scaduto_sostituito_falso(db, did):
    l = _con_righe(db, did)
    p1 = O.crea_preventivo(db, did, {"_id": l["id"], "_adesso": LUN, "giorni": 2})
    tok1 = p1["link"].rsplit("/", 1)[1]
    assert O.leggi_token(db, tok1, t(17, 9))[1] == "scaduto"
    assert O.approva_preventivo(db, tok1, adesso=t(17, 9))[0] == "scaduto"
    assert "scaduto" in O.pagina_preventivo(db, tok1, adesso=t(17, 9))[0]
    p2 = O.crea_preventivo(db, did, {"_id": l["id"], "_adesso": LUN})
    assert O.leggi_token(db, tok1, LUN)[1] == "sostituito"
    assert O.approva_preventivo(db, tok1, adesso=LUN)[0] == "sostituito"
    tok2 = p2["link"].rsplit("/", 1)[1]
    falso = tok2[:-3] + ("aaa" if not tok2.endswith("aaa") else "bbb")
    assert O.leggi_token(db, falso, LUN) == (None, "falso")
    assert O.pagina_preventivo(db, falso, adesso=LUN)[1] == 404
    altro = f"{p2['preventivo_id']}.{int(t(30, 8).timestamp())}.{tok2.split('.')[2]}"
    assert O.leggi_token(db, altro, LUN)[1] == "falso"                   # scadenza cambiata: la firma non torna


def test_preventivo_pagina_escapa_i_testi(db, did):
    l = scheda(db, did, desc='<script>alert(1)</script>', cliente='Mario <b>Rossi</b>')
    D.aggiungi_riga(db, did, {"_id": l["id"], "descrizione": '<img src=x onerror=alert(1)>', "prezzo": 10})
    p = O.crea_preventivo(db, did, {"_id": l["id"], "_adesso": LUN})
    h, _ = O.pagina_preventivo(db, p["link"].rsplit("/", 1)[1], adesso=LUN)
    assert "<script>alert" not in h and "<img src=x" not in h and "&lt;script&gt;" in h


@pytest.mark.parametrize("stato", ["annullato", "fatturato", "consegnato"])
def test_preventivo_scheda_chiusa(db, did, stato):
    l = _con_righe(db, did)
    db.execute("UPDATE studio_lavori SET stato=%s WHERE id=%s", (stato, l["id"]))
    with pytest.raises(D.Errore):
        O.crea_preventivo(db, did, {"_id": l["id"]})


def test_preventivo_senza_righe_ne_cliente(db, did):
    l = D.apri_lavoro(db, did, {"descrizione": "Controllo", "targa": "QQ111QQ"})
    p = O.crea_preventivo(db, did, {"_id": l["id"], "_adesso": LUN})          # solo manodopera stimata
    assert p["totale"] == round(1.5 * 50 * 1.22, 2) and "attenzione" in p and "messaggio_cliente" not in p


def test_preventivo_elenco_e_48_ore(db, did):
    l = _con_righe(db, did)
    O.crea_preventivo(db, did, {"_id": l["id"], "_adesso": LUN})
    el = O.preventivi(db, did, {"_adesso": t(15, 9)})
    assert el["in_attesa"] == 1 and el["preventivi"][0]["ore_attesa"] == 25.0
    assert el["preventivi"][0]["messaggio_cliente"]["whatsapp"].startswith("https://wa.me/")
    assert O.controllo_preventivi(db, did, t(15, 9)) == 0                   # 25 ore: presto
    assert O.controllo_preventivi(db, did, t(16, 9)) == 1
    assert O.controllo_preventivi(db, did, t(16, 10)) == 0                  # una volta sola
    assert O.controllo_preventivi(db, did, t(16, 23)) == 0
    av = db.execute("SELECT * FROM studio_avvisi WHERE dealer_id=%s AND chiave LIKE 'prev48:%%'", (did,)).fetchone()
    assert av["dati"]["whatsapp"].startswith("https://wa.me/")


def test_preventivo_stato_senza_preventivi(db, did):
    l = scheda(db, did)
    assert O.stato_preventivo(db, did, {"_id": l["id"]})["ok"] is False
    assert O._preventivo(db, did, {"azione": "elenco"})["in_attesa"] == 0


# ------------------------------------------------------------------ pianificazione
def test_pianifica_e_carico(db, did):
    l = scheda(db, did, "Frizione")
    out = O.pianifica(db, did, {"_id": l["id"], "_adesso": LUN, "meccanico": "Marco"})
    assert out["ok"] and out["meccanico"] == "Marco" and out["ore"] == 5.0
    assert out["blocchi"][0]["inizio"] == "2026-12-14T08:30+01:00" and out["blocchi"][0]["fino_alle"] == "15:00"
    c = O.carico_officina(db, did, {"_adesso": LUN, "giorni": 1})
    m = {x["meccanico"]: x for x in c["giorni"][0]["meccanici"]}
    assert m["Marco"]["prenotate"] == 5.0 and m["Marco"]["libere"] == 3.5 and m["Luca"]["prenotate"] == 0
    assert O.pianifica(db, did, {"_id": l["id"], "_adesso": LUN})["ok"] is False          # già tutta in agenda
    assert db.execute("SELECT meccanico FROM studio_lavori WHERE id=%s", (l["id"],)).fetchone()["meccanico"] == "Marco"
    lib = O.primi_orari_liberi(db, did, {"ore": 4, "meccanico": "Marco", "_adesso": LUN})
    assert lib["orari"][0]["inizio"] == "2026-12-15T08:30+01:00"
    ag = O.agenda_meccanici(db, did, {"giorno": "2026-12-14", "_adesso": LUN})
    assert [v["scheda"] for x in ag["meccanici"] if x["meccanico"] == "Marco" for v in x["voci"]] == [l["numero"]]


def test_pianifica_lavoro_lungo_su_piu_giorni(db, did):
    l = scheda(db, did, "Carrozzeria")
    O.imposta_consegna(db, did, {"_id": l["id"], "ore_stimate": 12, "_adesso": LUN})
    out = O.pianifica(db, did, {"_id": l["id"], "_adesso": LUN})
    assert out["ok"] and out["ore"] == 12.0 and len(out["blocchi"]) == 2
    assert [b["ore"] for b in out["blocchi"]] == [8.5, 3.5]
    assert len({b["inizio"][:10] for b in out["blocchi"]}) == 2


def test_pianifica_a_un_ora_detta_occupata(db, did):
    a = scheda(db, did, "Tagliando")
    b = scheda(db, did, "Freni")
    O.pianifica(db, did, {"_id": a["id"], "meccanico": "Luca", "quando": "2026-12-14 09:00", "_adesso": LUN})
    out = O.pianifica(db, did, {"_id": b["id"], "meccanico": "Luca", "quando": "2026-12-14 09:30", "_adesso": LUN})
    assert "già occupato" in out["attenzione"]


def test_pianifica_dopo_la_consegna_avverte(db, did):
    l = scheda(db, did, "Frizione")
    O.imposta_consegna(db, did, {"_id": l["id"], "quando": "2026-12-14 10:00", "_adesso": LUN})
    assert "dopo la consegna" in O.pianifica(db, did, {"_id": l["id"], "_adesso": LUN})["attenzione"]


def test_pianifica_orario_chiuso(db, did):
    l = scheda(db, did)
    with pytest.raises(D.Errore):
        O.pianifica(db, did, {"_id": l["id"], "quando": "2026-12-20 10:00", "_adesso": LUN})


@pytest.mark.parametrize("stato", ["pronto", "consegnato", "fatturato", "annullato"])
def test_pianifica_scheda_finita(db, did, stato):
    l = scheda(db, did)
    db.execute("UPDATE studio_lavori SET stato=%s WHERE id=%s", (stato, l["id"]))
    with pytest.raises(D.Errore):
        O.pianifica(db, did, {"_id": l["id"], "_adesso": LUN})


def test_primi_orari_liberi_errori_e_avvisi(db, did):
    with pytest.raises(D.Errore):
        O.primi_orari_liberi(db, did, {"_adesso": LUN})
    with pytest.raises(D.Errore):
        O.primi_orari_liberi(db, did, {"ore": 0, "_adesso": LUN})
    assert "non sta in una giornata" in O.primi_orari_liberi(db, did, {"ore": 10, "_adesso": LUN})["attenzione"]
    out = O.primi_orari_liberi(db, did, {"ore": "1,5", "_adesso": LUN, "quanti": 3})
    assert [x["meccanico"] for x in out["orari"]] == ["Luca", "Marco", "Gianni"]


def test_primi_orari_liberi_dalla_scheda(db, did):
    l = scheda(db, did, "Distribuzione")
    out = O.primi_orari_liberi(db, did, {"lavoro_id": l["numero"], "_adesso": LUN})
    assert out["ore"] == 4.0


def test_carico_appuntamenti_senza_meccanico(db, did):
    D.crea_appuntamento(db, did, {"quando": "2026-12-14 09:00", "titolo": "Accettazione", "durata_min": 60})
    c = O.carico_officina(db, did, {"_adesso": LUN, "giorni": 2})
    assert c["giorni"][0]["da_assegnare"] == 1.0 and c["giorni"][1]["da_assegnare"] == 0


def test_carico_arretrato(db, did):
    l = scheda(db, did, "Frizione")
    db.execute("UPDATE studio_lavori SET meccanico='Luca' WHERE id=%s", (l["id"],))
    c = O.carico_officina(db, did, {"_adesso": LUN, "meccanico": "luca"})
    assert [(x["numero"], x["ore_da_pianificare"]) for x in c["arretrato"]] == [(l["numero"], 5.0)]
    assert len(c["giorni"][0]["meccanici"]) == 1


def test_officina_senza_meccanici_una_risorsa(db):
    d = salone(db, meccanici=())
    l = scheda(db, d, "Tagliando")
    out = O.pianifica(db, d, {"_id": l["id"], "_adesso": LUN})
    assert out["ok"] and out["meccanico"] is None
    lib = O.primi_orari_liberi(db, d, {"ore": 1, "_adesso": LUN})
    assert lib["orari"][0]["inizio"] == "2026-12-14T10:00+01:00" and lib["orari"][0]["meccanico"] is None


# ------------------------------------------------------------------ annullo
def test_annulla_rimette_a_magazzino(db, did):
    D.carica_ricambio(db, did, {"codice": "OC90", "descrizione": "Filtro olio", "quantita": 5, "costo": 8})
    l = scheda(db, did)
    D.aggiungi_riga(db, did, {"_id": l["id"], "codice": "OC90", "quantita": 2})
    D.aggiungi_riga(db, did, {"_id": l["id"], "descrizione": "Pastiglie", "codice": "P1", "costo": 30})
    O.pianifica(db, did, {"_id": l["id"], "_adesso": LUN})
    O.crea_preventivo(db, did, {"_id": l["id"], "_adesso": LUN})
    arg, testo = O.prepara_annulla(db, did, {"_id": l["id"]})
    assert "rimetto a magazzino 2 Filtro olio" in testo and arg["rimetti_ricambi"] is True
    out = O.annulla_scheda(db, did, {**arg, "_adesso": LUN, "chi": "Luca"})
    assert out["ok"] and out["rimessi_a_magazzino"] == [{"descrizione": "Filtro olio", "quantita": 2.0}]
    assert out["appuntamenti_annullati"] == 1 and qta(db, did, "OC90") == 5
    assert db.execute("SELECT stato FROM studio_preventivi WHERE lavoro_id=%s", (l["id"],)).fetchone()["stato"] == "sostituito"
    m = O.movimenti(db, did, {"tipo": "rientro"})["movimenti"][0]
    assert m["chi"] == "Luca" and m["scheda"] == l["numero"]
    with pytest.raises(D.Errore):
        O.annulla_scheda(db, did, {"_id": l["id"]})
    registro_coerente(db, did)


def test_annulla_toglie_dalla_bozza_e_stacca_dall_ordine_inviato(db, did):
    l1, oid_inv = _ordine_scheda(db, did, (("Dischi", "D1", 2),))
    l2 = scheda(db, did, "Freni")
    D.aggiungi_riga(db, did, {"_id": l2["id"], "descrizione": "Pinza", "codice": "PZ", "costo": 80})
    bozza = D.prepara_ordine(db, did, {"_id": l2["id"]})["ordine_id"]
    O.annulla_scheda(db, did, {"_id": l2["id"], "_adesso": LUN})
    assert db.execute("SELECT stato FROM studio_ordini WHERE id=%s", (bozza,)).fetchone()["stato"] == "annullato"
    O.arrivo_parziale(db, did, {"ordine_id": oid_inv, "codice": "D1", "quantita": 1, "_adesso": LUN})
    O.annulla_scheda(db, did, {"_id": l1["id"], "_adesso": LUN})
    assert qta(db, did, "D1") == 1                                         # il pezzo arrivato torna sullo scaffale
    o = db.execute("SELECT righe FROM studio_ordini WHERE id=%s", (oid_inv,)).fetchone()["righe"]
    assert "riga_id" not in o[0] and o[0]["da_scheda_annullata"] == l1["numero"]
    D.ordine_arrivato(db, did, {"ordine_id": oid_inv})                     # il resto arriva: va a magazzino
    assert qta(db, did, "D1") == 2
    registro_coerente(db, did)


def test_annulla_scheda_consegnata_non_rimette(db, did):
    D.carica_ricambio(db, did, {"codice": "OC90", "descrizione": "Filtro olio", "quantita": 5})
    l = scheda(db, did)
    D.aggiungi_riga(db, did, {"_id": l["id"], "codice": "OC90", "quantita": 1})
    db.execute("UPDATE studio_lavori SET stato='consegnato' WHERE id=%s", (l["id"],))
    arg, testo = O.prepara_annulla(db, did, {"_id": l["id"]})
    assert "senza rimettere" in testo
    O.annulla_scheda(db, did, arg)
    assert qta(db, did, "OC90") == 4


def test_annulla_ore_si_fermano(db, did):
    l = scheda(db, did)
    db.execute("INSERT INTO studio_ore (lavoro_id, dealer_id, operatore, inizio) VALUES (%s, %s, 'Luca', now() - interval '1 hour')",
               (l["id"], did))
    O.annulla_scheda(db, did, {"_id": l["id"]})
    assert db.execute("SELECT count(*) AS n FROM studio_ore WHERE lavoro_id=%s AND fine IS NULL", (l["id"],)).fetchone()["n"] == 0


def test_annulla_con_conferma_dall_assistente(db, did):
    from dealfinder.web import studio_cervello as C
    D.carica_ricambio(db, did, {"codice": "OC90", "descrizione": "Filtro olio", "quantita": 5})
    l = scheda(db, did)
    D.aggiungi_riga(db, did, {"_id": l["id"], "codice": "OC90", "quantita": 1})
    az = C.prepara_azione(db, did, "annulla_scheda", {"lavoro_id": l["numero"]})
    assert az["in_attesa_conferma"] and "annullo la scheda" in az["riassunto"]
    assert qta(db, did, "OC90") == 4                                       # prima del sì non cambia niente
    out = C.decidi(db, {"id": did}, az["azione_id"], True)
    assert out["ok"] and "annullata" in out["risposta"] and qta(db, did, "OC90") == 5
    assert out["aggiorna"] == ["consegne"]


def test_annulla_fatturata_serve_nota(db):
    d = salone(db, fiscale=True)
    l = _fatturata(db, d)
    with pytest.raises(D.Errore) as e:
        O.prepara_annulla(db, d, {"_id": l["id"]})
    assert "nota di credito" in str(e.value)


# ------------------------------------------------------------------ nota di credito
def _fatturata(db, d):
    c = D.cliente(db, d, "Mario Rossi", "3331234567")
    D.salva_cliente(db, d, {"id": c["id"], "codice_fiscale": CF_MARIO, "indirizzo": "Via Verdi 1", "cap": "20099",
                            "comune": "Sesto San Giovanni", "provincia": "MI"})
    l = D.apri_lavoro(db, d, {"descrizione": "Tagliando", "cliente": "Mario Rossi", "telefono": "3331234567", "targa": "FT123FT"})
    D.aggiungi_riga(db, d, {"_id": l["id"], "descrizione": "Tagliando completo", "prezzo": 180, "tipo": "altro"})
    D.aggiungi_riga(db, d, {"_id": l["id"], "descrizione": "Manodopera", "tipo": "manodopera", "quantita": 1.5})
    f = D.fattura_lavoro(db, d, {"_id": l["id"]})
    assert f["ok"], f
    return l


def test_nota_di_credito_completa(db):
    d = salone(db, fiscale=True)
    l = _fatturata(db, d)
    arg, testo = O.prepara_nota_credito(db, d, {"_id": l["id"]})
    assert "storna la fattura 1/2026" in testo and "311,10 €" in testo
    nc = O.nota_di_credito(db, d, {**arg, "_adesso": LUN})
    assert nc["ok"] and nc["numero"] == "2/2026" and nc["totale"] == 311.1
    xml, nome = O.nota_credito_xml(db, d, l["id"])
    assert F.valida_struttura(xml) == [] and "<TipoDocumento>TD04</TipoDocumento>" in xml
    f = O.leggi_fattura(xml)
    assert f["tipo"] == "TD04" and float(f["totale"]) == 311.1 and "<IdDocumento>1</IdDocumento>" in xml
    with pytest.raises(D.Errore):
        O.prepara_nota_credito(db, d, {"_id": l["id"]})
    # dopo la nota si può annullare la scheda
    arg, _ = O.prepara_annulla(db, d, {"_id": l["id"]})
    assert O.annulla_scheda(db, d, arg)["ok"]
    # la numerazione continua: la fattura dopo è la 3
    l2 = D.apri_lavoro(db, d, {"descrizione": "Freni", "cliente": "Mario Rossi", "telefono": "3331234567"})
    D.aggiungi_riga(db, d, {"_id": l2["id"], "descrizione": "Pastiglie", "prezzo": 50, "tipo": "altro"})
    assert D.fattura_lavoro(db, d, {"_id": l2["id"]})["numero"] == "3/2026"


def test_nota_di_credito_non_fatturata(db, did):
    l = scheda(db, did)
    with pytest.raises(D.Errore):
        O.nota_di_credito(db, did, {"_id": l["id"]})


def test_nota_di_credito_senza_xml(db, did):
    l = scheda(db, did)
    db.execute("UPDATE studio_lavori SET fattura_numero=5, fattura_anno=2026, stato='fatturato' WHERE id=%s", (l["id"],))
    with pytest.raises(D.Errore) as e:
        O.prepara_nota_credito(db, did, {"_id": l["id"]})
    assert "commercialista" in str(e.value)


def test_nota_di_credito_dall_assistente(db):
    from dealfinder.web import studio_cervello as C
    d = salone(db, fiscale=True)
    l = _fatturata(db, d)
    az = C.prepara_azione(db, d, "nota_di_credito", {"lavoro_id": l["numero"]})
    out = C.decidi(db, {"id": d}, az["azione_id"], True)
    assert out["ok"] and any(x["tipo"] == "scarica" for x in out["link"])


# ------------------------------------------------------------------ scadenze dei clienti (database)
def test_scadenze_clienti_e_messaggio(db, did):
    l = scheda(db, did, "Tagliando", targa="SC123SC", km=50000)
    db.execute("UPDATE studio_lavori SET stato='consegnato', consegnato_il=%s WHERE id=%s", (datetime(2026, 1, 5, 10, tzinfo=ROMA), l["id"]))
    s = O.scadenze_clienti(db, did, {"_adesso": LUN})
    assert [(x["tipo"], x["entro"]) for x in s["scadenze"]] == [("tagliando", "2027-01-05")]
    assert s["scadenze"][0]["messaggio_cliente"]["whatsapp"].startswith("https://wa.me/393331234567")
    assert O.controllo_scadenze(db, did, t(14, 9)) == 1 and O.controllo_scadenze(db, did, t(14, 10)) == 0
    # con un appuntamento in officina non si disturba
    v = db.execute("SELECT veicolo_id FROM studio_lavori WHERE id=%s", (l["id"],)).fetchone()["veicolo_id"]
    db.execute("INSERT INTO studio_agenda (dealer_id, tipo, titolo, inizio, veicolo_id) VALUES (%s, 'officina', 'Tagliando', %s, %s)",
               (did, t(20, 9), v))
    assert O.scadenze_clienti(db, did, {"_adesso": LUN})["scadenze"] == []


def test_scadenze_revisione_da_libretto(db, did):
    scheda(db, did, "Freni", targa="RV123RV")
    db.execute("UPDATE studio_lavori SET stato='consegnato' WHERE dealer_id=%s", (did,))
    db.execute("UPDATE studio_veicoli SET dati='{\"immatricolazione\": \"2023-01-15\"}' WHERE dealer_id=%s", (did,))
    s = O.scadenze_clienti(db, did, {"_adesso": t(31, 9) - timedelta(days=0), "giorni": 60, "tipo": "revisione"})
    assert [(x["tipo"], x["entro"], x["da"]) for x in s["scadenze"]] == [("revisione", "2027-01-31", "immatricolazione")]
    assert O.scadenze_clienti(db, did, {"_adesso": LUN, "giorni": 60, "tipo": "tagliando"})["scadenze"] == []


# ------------------------------------------------------------------ avvisi (database)
def test_avviso_consegna_a_rischio_una_volta(db, did):
    l = scheda(db, did, "Freni")
    D.aggiungi_riga(db, did, {"_id": l["id"], "descrizione": "Dischi", "codice": "D1", "costo": 40})
    O.imposta_consegna(db, did, {"_id": l["id"], "quando": "2026-12-15 17:00", "_adesso": LUN})
    assert O.controllo_consegne(db, did, t(14, 9)) == 1
    assert O.controllo_consegne(db, did, t(14, 10)) == 0
    O.imposta_consegna(db, did, {"_id": l["id"], "quando": "2026-12-16 17:00", "_adesso": LUN})
    assert O.controllo_consegne(db, did, t(14, 11)) == 1                   # data nuova: avviso nuovo
    av = db.execute("SELECT titolo, testo FROM studio_avvisi WHERE dealer_id=%s AND chiave LIKE 'consegna:%%' ORDER BY id", (did,)).fetchall()
    assert "a rischio" in av[0]["titolo"] and "Dischi" in av[0]["testo"]


def test_avviso_arrivo_in_ritardo(db, did):
    _l, oid = _ordine_scheda(db, did)
    O.imposta_arrivo(db, did, {"ordine_id": oid, "data": "2026-12-11", "_adesso": LUN})
    assert O.controllo_arrivi(db, did, t(14, 9)) == 1 and O.controllo_arrivi(db, did, t(14, 15)) == 0


def test_avviso_consegne_di_domani(db, did):
    l = scheda(db, did)
    O.imposta_consegna(db, did, {"_id": l["id"], "quando": "2026-12-15 10:00", "_adesso": LUN})
    assert O.controllo_domani(db, did, t(14, 16)) == 0
    assert O.controllo_domani(db, did, t(14, 17)) == 1 and O.controllo_domani(db, did, t(14, 18)) == 0


def test_controlli_dentro_le_automazioni(db, did):
    from dealfinder.web import studio_api as SA
    l = scheda(db, did, "Freni")
    D.aggiungi_riga(db, did, {"_id": l["id"], "descrizione": "Dischi", "codice": "D1", "costo": 40})
    O.imposta_consegna(db, did, {"_id": l["id"], "quando": "2026-12-15 17:00", "_adesso": LUN})
    nomi = [n for n, _f in SA._controlli(db, did, t(14, 9))]
    assert {"consegne_rischio", "preventivi_48h", "scadenze_clienti"} <= set(nomi)
    assert SA.automazioni(db, did, t(14, 23), cacce=False) == 0
    assert SA.automazioni(db, did, t(14, 9), cacce=False) >= 1


def test_controlli_senza_migrazione_non_fanno_nulla():
    class SenzaTabelle:
        def execute(self, sql, *a):
            class R:
                def fetchone(self):
                    return {"ok": False}
            return R()

        def rollback(self):
            pass
    for _n, f in O.CONTROLLI:
        assert f(SenzaTabelle(), 1, t(14, 18)) == 0


# ------------------------------------------------------------------ rotte HTTP e pagina pubblica
@pytest.fixture
def client(db, did):
    from starlette.applications import Starlette
    from starlette.testclient import TestClient
    from dealfinder.web import app as A
    from dealfinder.web import studio_api as SA
    chi = {"id": did}
    prima = (A.connect, A.richiede)

    def richiede(request, permesso):
        assert permesso == "studio"
        return {"id": chi["id"], "role": "commerciante"}
    A.connect, A.richiede = (lambda: db), richiede
    c = TestClient(Starlette(routes=list(SA.ROTTE), exception_handlers={A.HTTPError: A.http_error}))
    c.chi = chi
    yield c
    A.connect, A.richiede = prima


def test_http_consegna_e_calendario(client, db, did):
    l = scheda(db, did)
    r = client.post(f"/api/studio/officina/lavori/{l['id']}/consegna", json={"quando": "2027-01-12 17:00", "meccanico": "Gianni"})
    assert r.status_code == 200 and r.json()["meccanico"] == "Gianni", r.text
    r = client.get("/api/studio/officina/consegne?da=2027-01-10&giorni=7")
    assert r.status_code == 200 and r.json()["calendario"][0]["consegne"][0]["numero"] == l["numero"]
    assert client.post(f"/api/studio/officina/lavori/{l['id']}/consegna", json={"meccanico": "Nessuno"}).status_code == 400
    for p in ("arrivi", "movimenti", "preventivi", "carico", "agenda_meccanici", "scadenze"):
        assert client.get(f"/api/studio/officina/{p}").status_code == 200, p
    assert client.get("/api/studio/officina/orari_liberi?ore=2").json()["orari"]


def test_http_arrivo_con_righe(client, db, did):
    _l, oid = _ordine_scheda(db, did, (("Dischi", "D1", 2),))
    r = client.post(f"/api/studio/officina/ordini/{oid}/arrivo", json={"righe": [{"riga": 1, "quantita": 1}], "chi": "Luca"})
    assert r.status_code == 200 and r.json()["mancano"][0]["quantita"] == 1, r.text
    assert client.post(f"/api/studio/officina/ordini/{oid}/arrivo", json={"righe": "x"}).status_code == 400
    assert client.post(f"/api/studio/officina/ordini/{oid}/arrivo", json={"righe": [{"a": {"b": 1}}]}).status_code == 400
    assert client.post(f"/api/studio/officina/ordini/{oid}/arrivo", json={"righe": [{"riga": 1, "quantita": 9}]}).status_code == 400
    r = client.post("/api/studio/officina/arrivi/data", json={"ordine_id": oid, "data": "2026-12-30"})
    assert r.status_code == 200 and r.json()["arrivo_previsto"] == "2026-12-30"


def test_http_annulla_chiede_conferma(client, db, did):
    l = scheda(db, did)
    r = client.post(f"/api/studio/officina/lavori/{l['id']}/annulla", json={})
    assert r.json()["da_confermare"] and r.json()["ok"] is False
    assert db.execute("SELECT stato FROM studio_lavori WHERE id=%s", (l["id"],)).fetchone()["stato"] != "annullato"
    r = client.post(f"/api/studio/officina/lavori/{l['id']}/annulla", json={"conferma": True})
    assert r.status_code == 200 and r.json()["ok"]
    assert client.post(f"/api/studio/officina/lavori/{l['id']}/annulla", json={"conferma": True}).status_code == 400


def test_http_per_numero_di_scheda(client, db, did):
    l = _con_righe(db, did)
    r = client.post(f"/api/studio/officina/scheda/{l['numero']}/preventivo", json={})
    assert r.status_code == 200 and r.json()["link"].startswith("https://"), r.text
    assert client.post(f"/api/studio/officina/scheda/{l['numero']}/boh", json={}).status_code == 400
    assert client.post("/api/studio/officina/scheda/99999/consegna", json={"quando": "2027-01-12 17:00"}).status_code == 400


def test_http_pagina_pubblica(client, db, did):
    l = _con_righe(db, did)
    p = O.crea_preventivo(db, did, {"_id": l["id"]})
    path = "/studio/preventivo/" + p["link"].rsplit("/", 1)[1]
    r = client.get(path)
    assert r.status_code == 200 and "Approvo" in r.text and r.headers["cache-control"] == "no-store"
    assert db.execute("SELECT stato FROM studio_preventivi WHERE id=%s", (p["preventivo_id"],)).fetchone()["stato"] == "attesa"
    r = client.post(path, data={"approvo": "1"}, headers={"x-forwarded-for": "8.8.4.4"})
    assert r.status_code == 200 and "Grazie" in r.text
    x = db.execute("SELECT stato, risposta_ip FROM studio_preventivi WHERE id=%s", (p["preventivo_id"],)).fetchone()
    assert x["stato"] == "approvato" and x["risposta_ip"] == "8.8.4.4"
    assert client.get("/studio/preventivo/1.2.falsofalsofalsofalsofalso").status_code == 404


def test_http_isolamento_e_xml(client, db, did):
    l = scheda(db, did)
    client.chi["id"] = salone(db)
    assert client.post(f"/api/studio/officina/lavori/{l['id']}/consegna", json={"quando": "2027-01-12 17:00"}).status_code == 400
    assert client.get(f"/api/studio/officina/lavori/{l['id']}/nota_credito.xml").status_code == 404
    assert client.get("/api/studio/officina/consegne").json()["totale"] == 0


def test_strumenti_dall_assistente(db, did):
    from dealfinder.web import studio_cervello as C
    l = scheda(db, did)
    out = C.esegui(db, {"id": did}, "imposta_consegna", {"lavoro_id": l["numero"], "quando": "2027-01-12 17:00"})
    assert out["ok"] and any(x["tipo"] == "whatsapp" for x in C.link_da(out))
    assert C.esegui(db, {"id": did}, "consegne", {"da": "2027-01-12", "giorni": 1})["totale"] == 1
    assert "errore" in C.esegui(db, {"id": did}, "imposta_consegna", {"lavoro_id": 99999, "quando": "domani"})
    assert C.esegui(db, {"id": did}, "primi_orari_liberi", {"ore": 2})["orari"]
    assert "giorni" in C.esegui(db, {"id": did}, "carico_officina", {})


# ================================================================== simulazione: due settimane di officina
LAVORI = [("Tagliando", []), ("Tagliando e pastiglie", [("Pastiglie ant.", "PA1", 1)]), ("Sostituzione frizione", [("Kit frizione", "KF1", 1)]),
          ("Freni e dischi", [("Dischi ant.", "DA1", 2), ("Pastiglie ant.", "PA1", 1)]), ("Gomme e convergenza", [("Pneumatico 205/55", "PN1", 4)]),
          ("Distribuzione", [("Kit distribuzione", "KD1", 1), ("Pompa acqua", "PO1", 1)]), ("Diagnosi centralina", []),
          ("Ricarica clima", []), ("Ammortizzatori", [("Ammortizzatore", "AM1", 2)]), ("Revisione", [])]
STOCK = [("OC90", "Filtro olio", 6, 8), ("FA10", "Filtro aria", 4, 12), ("PA1", "Pastiglie ant.", 2, 30), ("OL5", "Olio 5W30", 20, 7)]


def _mecc_non_sovrapposti(db, did):
    righe = db.execute("SELECT meccanico, inizio, durata_min FROM studio_agenda WHERE dealer_id=%s AND stato='fissato' "
                       "AND meccanico IS NOT NULL ORDER BY meccanico, inizio", (did,)).fetchall()
    per: dict = {}
    for r in righe:
        per.setdefault(r["meccanico"], []).append((D.dt(r["inizio"]), D.dt(r["inizio"]) + timedelta(minutes=r["durata_min"])))
    for m, lst in per.items():
        for (a1, b1), (a2, b2) in zip(lst, lst[1:]):
            assert b1 <= a2, (m, a1, b1, a2, b2)


@pytest.mark.parametrize("seme", [7, 2026])
def test_simulazione_due_settimane_tre_meccanici(db, orologio, seme):
    rnd = random.Random(seme)
    d = salone(db, fiscale=True)
    for cod, desc, q, costo in STOCK:
        D.carica_ricambio(db, d, {"codice": cod, "descrizione": desc, "quantita": q, "costo": costo, "scorta_min": 2})
    aperte, consegnate, annullate, nc_fatte, preventivi_ok = [], 0, 0, 0, 0
    avvisi_notte_prima = db.execute("SELECT count(*) AS n FROM studio_avvisi WHERE dealer_id=%s", (d,)).fetchone()["n"]
    giorno = date(2026, 12, 14)
    giorni_lavorati = 0
    while giorni_lavorati < 12:                                            # lun 14 -> sab 26 (12 giorni di apertura)
        if not O.aperto_il(giorno, OO):
            giorno += timedelta(days=1)
            continue
        giorni_lavorati += 1
        mattina = datetime(giorno.year, giorno.month, giorno.day, 8, 15, tzinfo=ROMA)
        orologio["t"] = mattina
        # --- accettazione: 2-4 auto al giorno, con consegna promessa, stima e meccanico
        for _ in range(rnd.randint(2, 4)):
            desc, pezzi = rnd.choice(LAVORI)
            nome = f"Cliente {rnd.randint(1, 40)}"
            l = D.apri_lavoro(db, d, {"descrizione": desc, "cliente": nome, "telefono": f"333{rnd.randint(1000000, 9999999)}",
                                      "targa": f"S{seme % 10}{rnd.randint(100, 999)}{rnd.choice('ABCDEFG')}{rnd.choice('HJKLMN')}",
                                      "marca": "Fiat", "modello": rnd.choice(["Panda", "Punto", "500", "Tipo"]), "km": rnd.randint(20, 200) * 1000})
            D.aggiungi_riga(db, d, {"_id": l["id"], "codice": "OC90", "quantita": 1})
            for pdesc, cod, q in pezzi:
                D.aggiungi_riga(db, d, {"_id": l["id"], "descrizione": pdesc, "codice": cod, "quantita": q, "costo": 25})
            cons = O.giorno_lavorativo_dopo(giorno, OO, rnd.randint(1, 3))
            out = O.imposta_consegna(db, d, {"_id": l["id"], "quando": f"{cons.isoformat()} {rnd.choice(['12:00', '17:00', '18:00'])}",
                                             "meccanico": rnd.choice(["Luca", "Marco", "Gianni"]), "_adesso": mattina})
            assert out["messaggio_cliente"]["whatsapp"].startswith("https://wa.me/")
            if rnd.random() < 0.5:
                p = O.crea_preventivo(db, d, {"_id": l["id"], "_adesso": mattina})
                if rnd.random() < 0.8:
                    esito, _ = O.approva_preventivo(db, p["link"].rsplit("/", 1)[1], "198.51.100.7",
                                                    adesso=mattina + timedelta(hours=rnd.randint(1, 30)))
                    preventivi_ok += esito == "approvato"
            pian = O.pianifica(db, d, {"_id": l["id"], "_adesso": mattina})
            assert pian["ok"] or "motivo" in pian
            aperte.append(l["id"])
        # --- ordini: le schede che aspettano ricambi; arrivo previsto 0-3 giorni
        o = D.prepara_ordine(db, d, {})
        for x in ([o] + o.get("ordini", [])[1:]) if o.get("ok") else []:
            D.invia_ordine(db, d, {"ordine_id": x["ordine_id"]})
            O.imposta_arrivo(db, d, {"ordine_id": x["ordine_id"], "_adesso": mattina,
                                     "data": O.giorno_lavorativo_dopo(giorno, OO, rnd.randint(0, 3)).isoformat()
                                     if rnd.random() < 0.85 else giorno.isoformat()})
        # --- arrivi di oggi: a volte tutto, a volte una parte
        arr = O.ricambi_in_arrivo(db, d, {"_adesso": mattina})
        for x in arr["oggi"] + arr["in_ritardo"]:
            q = x["quantita"] if rnd.random() < 0.7 else max(1, int(x["quantita"]) // 2)
            try:
                O.arrivo_parziale(db, d, {"ordine_id": x["ordine_id"], "righe": [{"riga": x["riga"], "quantita": q}],
                                          "chi": rnd.choice(["Luca", "Marco", "Gianni"]), "_adesso": mattina + timedelta(hours=2)})
            except D.Errore as e:
                assert "cambiato" not in str(e)
        # --- coerenza: le schede sbloccate non aspettano più niente
        for s in O.arrivati(db, d, giorno)["schede"]:
            if s["sbloccata"]:
                assert db.execute("SELECT count(*) AS n FROM studio_righe WHERE lavoro_id=%s AND stato IN ('da_ordinare','ordinato')",
                                  (s["id"],)).fetchone()["n"] == 0
        # --- lavoro: le ore (orologio simulato), le schede senza ricambi mancanti diventano pronte
        sera = datetime(giorno.year, giorno.month, giorno.day, 18, 0, tzinfo=ROMA)
        for lid in list(aperte):
            l = db.execute("SELECT * FROM studio_lavori WHERE id=%s", (lid,)).fetchone()
            if l["stato"] in ("annullato", "pronto", "consegnato", "fatturato"):
                aperte.remove(lid)
                continue
            if l["stato"] == "attesa_ricambi":
                continue
            ore = O._residuo_scheda(db, d, dict(l), mattina)
            ini = datetime(giorno.year, giorno.month, giorno.day, 14, 0, tzinfo=ROMA)
            db.execute("INSERT INTO studio_ore (lavoro_id, dealer_id, operatore, inizio, fine) VALUES (%s, %s, %s, %s, %s)",
                       (lid, d, l["meccanico"], ini, ini + timedelta(hours=min(ore, 4))))
            if ore <= 4:
                db.execute("UPDATE studio_lavori SET stato='pronto', pronto_il=%s WHERE id=%s", (sera, lid))
        # --- consegne di oggi: le pronte si consegnano (alcune fatturate), una ogni tanto si annulla
        for x in [c for g in O.consegne(db, d, {"_adesso": mattina, "giorni": 1})["calendario"] for c in g["consegne"]]:
            if x["stato"] == "pronto":
                db.execute("UPDATE studio_lavori SET stato='consegnato', consegnato_il=%s WHERE id=%s", (sera, x["id"]))
                consegnate += 1
        if rnd.random() < 0.3 and aperte:
            lid = rnd.choice(aperte)
            arg, testo = O.prepara_annulla(db, d, {"_id": lid})
            assert testo.startswith("annullo la scheda")
            assert O.annulla_scheda(db, d, {**arg, "_adesso": sera})["ok"]
            annullate += 1
            aperte.remove(lid)
        # --- avvisi: solo di giorno, mai doppi
        for ora_ in (9, 13, 17, 18):
            O.controllo_consegne(db, d, datetime(giorno.year, giorno.month, giorno.day, ora_, tzinfo=ROMA))
            O.controllo_arrivi(db, d, datetime(giorno.year, giorno.month, giorno.day, ora_, tzinfo=ROMA))
            O.controllo_preventivi(db, d, datetime(giorno.year, giorno.month, giorno.day, ora_, tzinfo=ROMA))
            O.controllo_domani(db, d, datetime(giorno.year, giorno.month, giorno.day, ora_, tzinfo=ROMA))
        n = db.execute("SELECT count(*) AS n FROM studio_avvisi WHERE dealer_id=%s", (d,)).fetchone()["n"]
        for ora_ in (22, 23, 2, 6):
            notte = datetime(giorno.year, giorno.month, giorno.day, ora_, tzinfo=ROMA)
            for _n, f in O.CONTROLLI:
                assert f(db, d, notte) == 0
        assert db.execute("SELECT count(*) AS n FROM studio_avvisi WHERE dealer_id=%s", (d,)).fetchone()["n"] == n
        # --- invarianti della giornata
        registro_coerente(db, d)
        _mecc_non_sovrapposti(db, d)
        c = O.carico_officina(db, d, {"_adesso": mattina, "giorni": 1})
        for m in c["giorni"][0]["meccanici"]:
            assert 0 <= m["prenotate"] <= m["capacita"] + 0.01, m
        giorno += timedelta(days=1)
    # --- fine delle due settimane: fattura e nota di credito su una consegnata, conti del registro
    fin = db.execute("SELECT l.id, l.cliente_id FROM studio_lavori l WHERE l.dealer_id=%s AND l.stato='consegnato' ORDER BY l.id LIMIT 1",
                     (d,)).fetchone()
    assert consegnate > 5 and fin
    D.salva_cliente(db, d, {"id": fin["cliente_id"], "codice_fiscale": CF_MARIO, "indirizzo": "Via Verdi 1", "cap": "20099",
                            "comune": "Sesto", "provincia": "MI"})
    orologio["t"] = datetime(2026, 12, 28, 9, tzinfo=ROMA)
    assert D.fattura_lavoro(db, d, {"_id": fin["id"]})["ok"]
    arg, _ = O.prepara_nota_credito(db, d, {"_id": fin["id"]})
    nc = O.nota_di_credito(db, d, {**arg, "_adesso": orologio["t"]})
    assert nc["ok"] and F.valida_struttura(O.nota_credito_xml(db, d, fin["id"])[0]) == []
    nc_fatte += 1
    tot = db.execute("SELECT count(*) AS n FROM studio_lavori WHERE dealer_id=%s", (d,)).fetchone()["n"]
    assert tot >= 24 and annullate >= 1 and preventivi_ok >= 1 and nc_fatte == 1
    tipi = {r["tipo"] for r in db.execute("SELECT DISTINCT tipo FROM studio_movimenti WHERE dealer_id=%s", (d,)).fetchall()}
    assert {"carico", "scarico"} <= tipi
    assert db.execute("SELECT count(*) AS n FROM studio_avvisi WHERE dealer_id=%s", (d,)).fetchone()["n"] > avvisi_notte_prima
    av = db.execute("SELECT quando FROM studio_avvisi WHERE dealer_id=%s AND chiave NOT LIKE 'prevok:%%' AND tipo <> 'fattura'", (d,)).fetchall()
    assert all(not D.in_silenzio(D.dt(x["quando"])) for x in av)
    registro_coerente(db, d)
