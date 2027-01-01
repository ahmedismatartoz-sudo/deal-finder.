"""01/01, una giornata di lavoro percorsa dall'inizio alla fine (capo, segreteria, meccanico): ripensamenti, in due sulla stessa auto, l'auto appena
venduta, due società. Ogni cosa detta è salvata e si ritrova dove serve."""
import json

import pytest

from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_crm as CRM
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_documenti as DOC
from dealfinder.web import studio_incassi as INC
from dealfinder.web import studio_officina as O
from dealfinder.web import studio_squadra as SQ
from tests.test_squadra_giro_officina import _arrivati, _come, giro  # noqa: F401
from tests.test_studio_squadra import U, _auto, _bolla, _metti, db  # noqa: F401


@pytest.fixture
def g(db, giro, monkeypatch):                                                                      # noqa: F811
    pulito = lambda: [db.execute(f"DELETE FROM {t}") for t in ("studio_trattative", "studio_chat_file", "studio_incassi", "studio_ordini", "studio_avvisi")]      # noqa: E731
    pulito()
    lunedi = D.ora().astimezone(D.ROMA).replace(hour=10, minute=0, second=0, microsecond=0)
    from datetime import timedelta
    while lunedi.weekday() != 0 or D.festivo(lunedi.date()) or D.festivo((lunedi + timedelta(days=1)).date()):
        lunedi += timedelta(days=1)
    monkeypatch.setattr(D, "ora", lambda: lunedi)
    SQ.squadra(db, U, {"azione": "aggiungi", "nome": "Carlo", "ruolo": "meccanico"})
    giro["Carlo"] = {**U, "persona": {**next(p for p in SQ.elenco(db, 1) if p["nome"] == "Carlo"), "puo": []}}
    giro["domani"] = (lunedi + timedelta(days=1)).strftime("%Y-%m-%d")
    yield giro
    pulito()


def _fai(db, chi, nome, **a):                                                                      # noqa: F811
    return _come(chi, lambda: C.esegui(db, chi, nome, a))


def _scheda(db, **k):                                                                              # noqa: F811
    return _fai(db, U, "apri_lavoro", **{"descrizione": "tagliando", "cliente": "Mario Rossi", "telefono": "3331234567", "targa": "EF456GH", "marca": "Volkswagen", "modello": "Golf", **k})["numero"]


def test_no_dalla_a_carlo_anzi_domani(db, g):                                                      # noqa: F811
    n = _scheda(db)
    _fai(db, U, "pianifica_scheda", lavoro_id=n, meccanico="Beppe")
    _arrivati(db, g["Beppe"])
    r = _fai(db, U, "pianifica_scheda", lavoro_id=n, meccanico="Carlo")
    assert r["ok"] and r["era_di"] == "Beppe"
    assert "Non è più tua" in _arrivati(db, g["Beppe"])[0] and "Da fare" in _arrivati(db, g["Carlo"])[0]
    r = _fai(db, U, "pianifica_scheda", lavoro_id=n, quando=g["domani"] + " 15:00")
    aperti = db.execute("SELECT meccanico, inizio FROM studio_agenda WHERE lavoro_id=(SELECT id FROM studio_lavori WHERE numero=%s AND dealer_id=1) AND stato='fissato'", (n,)).fetchall()
    assert r["spostata_da"] and len(aperti) == 1 and aperti[0]["meccanico"] == "Carlo" and "15:00" in _arrivati(db, g["Carlo"])[0]      # spostata, non doppia
    _fai(db, U, "imposta_consegna", lavoro_id=n, meccanico="Beppe")
    assert [x["auto"][0]["targa"] for x in SQ.officina(db, 1)["operatori"] if x["auto"]] == ["EF456GH"]
    assert db.execute("SELECT meccanico FROM studio_agenda WHERE stato='fissato' AND lavoro_id IS NOT NULL").fetchone()["meccanico"] == "Beppe"
    assert "già in agenda" in _fai(db, U, "pianifica_scheda", lavoro_id=n)["motivo"]


def test_annulla_disfa_l_ultima_cosa_mai_una_di_prima(db, g):                                      # noqa: F811
    aid = _auto(db)
    _fai(db, U, "cambia_prezzo", id=aid, prezzo=8500)
    a = _fai(db, U, "crea_appuntamento", quando=g["domani"] + " 10:00", cliente="Mario Rossi", titolo="Prova")
    _fai(db, U, "annulla_ultima_azione")
    prezzo = lambda: db.execute("SELECT prezzo FROM gestionale_auto WHERE id=%s", (aid,)).fetchone()["prezzo"]      # noqa: E731
    assert db.execute("SELECT stato FROM studio_agenda WHERE id=%s", (a["id"],)).fetchone()["stato"] == "annullato" and prezzo() == 8500
    _fai(db, U, "messaggio_squadra", a="Beppe", testo="chiamami")
    r = _fai(db, U, "annulla_ultima_azione")
    assert not r["ok"] and "chiamami" in r["motivo"] and prezzo() == 8500                            # quella non torna: si dice, il prezzo non si tocca
    n = _scheda(db)
    _fai(db, g["Beppe"], "aggiungi_riga", lavoro_id=n, descrizione="Filtro", tipo="altro", prezzo=10)
    assert _fai(db, U, "annulla_ultima_azione")["ok"]                                              # la sua scheda, non la riga del meccanico
    assert db.execute("SELECT stato FROM studio_lavori WHERE numero=%s AND dealer_id=1", (n,)).fetchone()["stato"] == "annullato"
    diario = [x["riassunto"] for x in db.execute("SELECT riassunto FROM studio_registro WHERE dealer_id=1").fetchall()]
    assert any(x.startswith("Beppe: aggiunto Filtro") for x in diario) and not any("None" in x for x in diario)


def test_scheda_e_appuntamento_corretti_non_rifatti(db, g):                                        # noqa: F811
    n = _scheda(db, cliente="Anna Bianchi", telefono=None, targa="FF333FF", descrizione="freni")
    r = _fai(db, U, "correggi_scheda", lavoro_id=n, cliente="Giulia Neri", targa="FF334FF", descrizione="gomme")
    assert (r["cliente"], r["veicolo"], r["descrizione"]) == ("Giulia Neri", "Volkswagen Golf FF334FF", "gomme")
    assert [x["targa"] for x in db.execute("SELECT targa FROM studio_veicoli WHERE targa LIKE 'FF33%%'").fetchall()] == ["FF334FF"]
    assert "correggi_scheda" in _fai(db, U, "apri_lavoro", descrizione="gomme", targa="FF334FF", cliente="Giulia Neri")["attenzione"]
    a = _fai(db, U, "crea_appuntamento", quando=g["domani"] + " 15:00", cliente="Sara Colombo", titolo="Visita", tipo="vendita")
    assert _fai(db, U, "sposta_appuntamento", id=a["id"], cliente="Chiara Romano")["corretto"]["cliente"] == "Chiara Romano"
    x = D.agenda(db, 1, {"giorno": g["domani"]})["appuntamenti"]
    assert [(y["cliente"], y["inizio"][11:16]) for y in x if y["titolo"] == "Visita"] == [("Chiara Romano", "15:00")]


def test_in_due_sulla_stessa_auto_e_pronta_per_sbaglio(db, g):                                     # noqa: F811
    n = _scheda(db)
    for m in ("Beppe", "Carlo"):
        _fai(db, g[m], "ore_inizia", lavoro_id=n, operatore=m)
    _fai(db, g["Beppe"], "aggiungi_riga", lavoro_id=n, descrizione="Pastiglie speciali")
    for m in ("Anna", "Beppe", "Carlo"):
        _arrivati(db, g[m])
    r = _fai(db, g["Beppe"], "cambia_stato_lavoro", lavoro_id=n, stato="pronto")
    assert "Pastiglie speciali" in r["attenzione"] and "Carlo" in r["attenzione"] and "totale" not in r["messaggio_cliente"]["testo"]      # manca un prezzo: quel totale non si manda
    assert "Attenzione" in _arrivati(db, g["Anna"])[0]
    _fai(db, U, "cambia_stato_lavoro", lavoro_id=n, stato="attesa_ricambi")
    assert "NON è più pronta" in _arrivati(db, g["Anna"])[0] and all("non è finita" in _arrivati(db, g[m])[0] for m in ("Beppe", "Carlo"))
    o = _fai(db, g["Anna"], "prepara_ordine", lavoro_id=n, fornitore="Ricambi Nord")
    _fai(db, g["Anna"], "data_arrivo_ricambi", lavoro_id=n, data=D.ora().date().isoformat())
    assert [x["descrizione"] for x in _fai(db, U, "ricambi_in_arrivo", quando="oggi")["oggi"]] == ["Pastiglie speciali"]      # ordinata per telefono: si aspetta oggi
    assert _fai(db, g["Anna"], "ordine_arrivato", ordine_id=o["ordine_id"])["schede_sbloccate"] == [n]
    assert "Sono arrivati i pezzi" in _arrivati(db, g["Beppe"])[0]


def _contratto(db, aid, cid):                                                                      # noqa: F811
    carta = {"tipo": "vendita", "auto_id": aid, "dati": {"cliente": {"_id": cid, "nome": "Paolo", "cognome": "Gialli"}, "prezzo": 8000, "sconto": 100,
                                                          "voci": [{"nome": "Garanzia", "prezzo": 300}], "permuta": {"presente": True, "valore": 3000}}}
    db.execute("INSERT INTO studio_chat_file (dealer_id, da, nome, genere, mime, byte, contenuto, estratto) VALUES (1,'x','c.pdf','pdf','application/pdf',1,'\\x00'::bytea,%s::jsonb)",
               (json.dumps({"carta": carta}),))


def test_venduta_se_ne_parla_ancora_e_i_conti_tornano(db, g):                                      # noqa: F811
    aid = _auto(db, "FX456DE")
    c = D.cliente(db, 1, "Paolo Gialli", "3330000044")
    t = CRM.nuovo_contatto(db, 1, {"nome": "Paolo Gialli", "telefono": "3330000044", "auto_id": aid, "fonte": "salone"})["trattativa_id"]
    _contratto(db, aid, c["id"])
    _fai(db, U, "pagamenti_auto", azione="segna", testo="panda", importo=1000, da="Paolo Gialli")
    assert INC.pagamenti_auto(db, U, {"azione": "elenco", "id": aid})["manca"] == 4200                # 8.000 + 300 - 100, meno permuta e acconto
    D.vendi_auto(db, 1, {"id": aid, "prezzo_vendita": 8200})
    stato = lambda: db.execute("SELECT stato FROM studio_trattative WHERE id=%s", (t,)).fetchone()["stato"]      # noqa: E731
    assert stato() == "vinto"
    assert _fai(db, U, "spesa_auto", testo="panda", descrizione="lavaggio", importo=120)["spese_totali"] == 120
    assert _fai(db, U, "nota", su="auto", auto="panda", testo="manca una chiave")["ok"] and _fai(db, U, "pagamenti_auto", azione="elenco", testo="FX 456 DE")["manca"] == 4200
    assert _metti(db, _bolla("FX456DE"))[0]["auto_id"] == aid                                        # la bolla arrivata dopo è ancora un suo costo
    assert "venduta" in _fai(db, U, "cambia_prezzo", testo="panda", prezzo=7000)["errore"]
    n = _fai(db, U, "apri_lavoro", descrizione="consegna", auto_salone_id=aid)["numero"]
    _fai(db, U, "avvisa_cliente", lavoro_id=n, testo="È pronta")
    assert g["mandati"][-1][0] == "3330000044"
    _fai(db, U, "annulla_vendita", testo="panda", stato="in_vendita")
    assert stato() == "in_corso"


def test_bolla_spostata_non_lascia_una_scheda_vuota(db, g):                                        # noqa: F811
    aid = _auto(db, "GG111GG")
    d = _metti(db, _bolla("ZZ999ZZ"))[0]
    DOC.collega_documento(db, U, {"documento_id": d["documento_id"], "auto_id": aid})
    assert db.execute("SELECT stato FROM studio_lavori WHERE numero=%s AND dealer_id=1", (d["scheda"],)).fetchone()["stato"] == "annullato"


def test_i_totali_di_una_societa_sono_solo_suoi(db, g):                                            # noqa: F811
    from dealfinder.web import studio_societa as SOC
    db.execute("DELETE FROM studio_fatture")
    SOC.societa(db, U, {"azione": "aggiungi", "nome": "Seconda srl", "piva": "12345678903"})
    try:
        CRM.crea_fattura(db, 1, {"direzione": "emessa", "controparte": "Luca Verdi", "numero": "112", "imponibile": 400, "aliquota": 22})
        assert CRM.fatture(db, 1, {"filtro": "da_incassare"})["da_incassare"] == 488
        r = CRM.fatture(db, 1, {"filtro": "da_incassare", "societa": "Seconda"})
        assert r["da_incassare"] == 0 and "da_fatturare" not in r
    finally:
        db.execute("DELETE FROM studio_fatture")
        db.execute("DELETE FROM studio_societa")


def test_i_link_hanno_sempre_un_nome():
    out = {"cliente": {"nome": "Paolo Gialli", "email": "p@example.it"}, "whatsapp": "https://wa.me/39333", "email": None, "altro": {"numero": "2/2027", "scarica": "/x.xml"}}
    assert [(x["tipo"], x["testo"]) for x in C.link_da(out)] == [("whatsapp", "Paolo Gialli"), ("scarica", "Scarica 2/2027")]
    assert O.STRUMENTI and all(x["testo"] for x in C.link_da({"testo": "Buongiorno", "whatsapp": "https://wa.me/1", "email": "mailto:a@b.it"}))
