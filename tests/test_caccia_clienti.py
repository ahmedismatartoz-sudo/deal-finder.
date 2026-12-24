"""Caccia ai difetti (23/12), area clienti / trattative / fatture / conti / documenti. Ogni prova è un caso concreto del
titolare che PRIMA andava storto. Postgres vero (tests/pg_vero), dati finti, niente rete né chiavi."""
from __future__ import annotations

import io
import json
import zipfile
from datetime import date, timedelta

import pytest

from dealfinder.integrazioni import fattura_sdi as F
from dealfinder.web import gestionale_pratica as GP
from dealfinder.web import studio_chat as CH
from dealfinder.web import studio_conti as K
from dealfinder.web import studio_crm as CRM
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_pratiche as P
from tests.test_studio_crm import _auto, _fattura_officina, _salone_fiscale

_PG: dict = {}
U = {"id": 1}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        from tests.test_studio_q6 import _conn_veloce
        db = pg_vero.nuovo_db("caccia_clienti")
        if db is not None:
            db = _conn_veloce(db)
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, role TEXT, active BOOLEAN "
                       "DEFAULT true, permessi TEXT[] DEFAULT '{studio}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)
        _PG["db"] = db
    return _PG["db"]


@pytest.fixture
def db(monkeypatch):
    d = _db()
    if d is None:
        pytest.skip("Postgres non disponibile")
    for t in ("studio_conti_movimenti", "studio_conti_regole", "studio_conti_banca", "studio_crm_eventi", "studio_fatture",
              "studio_trattative", "studio_ore", "studio_righe", "studio_ordini", "studio_agenda", "studio_lavori", "studio_veicoli",
              "studio_clienti", "studio_avvisi", "studio_impostazioni", "gestionale_pratica_documenti", "gestionale_pratiche",
              "gestionale_auto", "gestionale_pratica_saloni", "gestionale_pratica_numeri", "studio_chat_messaggi",
              "studio_chat_file", "studio_chat"):
        d.execute(f"DELETE FROM {t}")
    monkeypatch.delenv("FATTURA_API_KEY", raising=False)
    return d


def uno(db, sql, *p):
    return db.execute(sql, p or None).fetchone()


def fat(db, numero, chi, totale, direzione="emessa", data="2026-11-10", scadenza=None, rate=None, **k):
    f = CRM.crea_fattura(db, 1, {"direzione": direzione, "numero": numero, "controparte": chi, "totale": totale, "data": data,
                                 "scadenza": scadenza or data, **k})["fattura_id"]
    if rate:
        db.execute("UPDATE studio_fatture SET scadenze=%s, scadenza=%s WHERE id=%s",
                   (json.dumps([{"data": str(g), "importo": i, "pagata": False} for g, i in rate]), str(rate[0][0]), f))
    return f


def riga(db, fid):
    return uno(db, "SELECT * FROM studio_fatture WHERE id=%s", fid)


# ================================================================== clienti e omonimi
def test_un_altro_mario_non_finisce_sulla_scheda_di_mario_rossi(db):
    D.salva_cliente(db, 1, {"nome": "Mario Rossi", "telefono": "348 2425633"})
    o = CRM.nuovo_contatto(db, 1, {"nome": "Mario", "telefono": "333 1112222", "interesse": "Panda"})
    assert o["nuovo"] and "393331112222" in o["whatsapp"], "il benvenuto andava al numero di Mario Rossi"
    assert "separato" in o["nota"]
    assert uno(db, "SELECT note FROM studio_clienti WHERE nome='Mario Rossi'")["note"] is None


def test_stesso_nome_e_cognome_con_altro_numero(db):
    D.salva_cliente(db, 1, {"nome": "Mario Rossi", "telefono": "348 2425633"})
    o = CRM.nuovo_contatto(db, 1, {"nome": "Rossi Mario", "telefono": "333 1112222"})
    assert not o["nuovo"] and "393331112222" in o["whatsapp"] and "5633" in o["nota"]   # prima: al numero vecchio, il nuovo perso
    c = uno(db, "SELECT * FROM studio_clienti")
    assert c["telefono"] == "+393482425633" and "+393331112222" in c["note"]


def test_omonimo_con_altro_codice_fiscale_dal_libretto(db):
    D.salva_cliente(db, 1, {"nome": "Mario Rossi", "codice_fiscale": "RSSMRA80A01F205X"})
    c = D.cliente(db, 1, "Mario Rossi", None, codice_fiscale="RSSMRA85T10A562S")
    assert c["codice_fiscale"] == "RSSMRA85T10A562S"
    assert uno(db, "SELECT count(*) AS n FROM studio_clienti")["n"] == 2
    assert D.cliente(db, 1, "Mario Rossi", None, codice_fiscale="RSSMRA85T10A562S")["id"] == c["id"]      # due omonimi: decide il CF


def test_due_omonimi_la_domanda_li_distingue(db):
    for t in ("+393482425633", "+393331112222"):
        db.execute("INSERT INTO studio_clienti (dealer_id, nome, telefono) VALUES (1, 'Mario Rossi', %s)", (t,))
    with pytest.raises(D.Errore) as e:
        D.trova_cliente(db, 1, "Mario Rossi", errore_se_ambiguo=True)
    assert "5633" in str(e.value) and "2222" in str(e.value)


def test_salvare_lucia_con_il_numero_di_mario_non_ribattezza_mario(db):
    D.salva_cliente(db, 1, {"nome": "Mario Rossi", "telefono": "348 2425633"})
    with pytest.raises(D.Errore) as e:
        D.salva_cliente_voce(db, 1, {"nome": "Lucia Bianchi", "telefono": "348 2425633"})
    assert "Mario Rossi" in str(e.value)
    assert uno(db, "SELECT nome FROM studio_clienti")["nome"] == "Mario Rossi"


def test_modifica_a_voce_non_cancella_gli_altri_dati(db):
    D.salva_cliente(db, 1, {"nome": "Mario Rossi", "telefono": "348 2425633", "indirizzo": "Via Verdi 1", "note": "23/12 vuole una Golf"})
    D.salva_cliente_voce(db, 1, {"nome": "Rossi", "email": "m@rossi.it", "telefono": "", "indirizzo": None, "note": "paga in contanti"})
    c = uno(db, "SELECT * FROM studio_clienti")
    assert c["telefono"] == "+393482425633" and c["indirizzo"] == "Via Verdi 1" and c["email"] == "m@rossi.it"
    assert c["note"] == "23/12 vuole una Golf\npaga in contanti"
    D.salva_cliente_voce(db, 1, {"nome": "Rossi", "email": ""})                       # «togli la mail di Rossi»: questa sì
    assert uno(db, "SELECT email FROM studio_clienti")["email"] is None
    D.salva_cliente_voce(db, 1, {"nome": "Rossi", "telefono": "333 1112222"})
    c = uno(db, "SELECT * FROM studio_clienti")
    assert c["telefono"] == "+393331112222" and "+393482425633" in c["note"]


def test_telefono_sbagliato_e_note_lunghe(db):
    lunga = "\n".join(f"{i:02d}/12 passato in salone: cerca una Golf diesel" for i in range(1, 20))
    c = D.salva_cliente(db, 1, {"nome": "Mario Rossi", "telefono": "348 2425633", "note": lunga})["cliente"]
    assert c["note"] == lunga
    with pytest.raises(D.Errore):
        D.salva_cliente(db, 1, {"id": c["id"], "telefono": "34"})
    assert uno(db, "SELECT telefono FROM studio_clienti")["telefono"] == "+393482425633"


# ================================================================== trattative
def test_la_golf_di_rossi_e_persa_non_tocca_la_panda(db):
    golf, panda = _auto(db), _auto(db, marca="Fiat", modello="Panda")
    a = CRM.nuovo_contatto(db, 1, {"nome": "Mario Rossi", "telefono": "3482425633", "auto_id": golf})["trattativa_id"]
    b = CRM.nuovo_contatto(db, 1, {"nome": "Mario Rossi", "telefono": "3482425633", "auto_id": panda})["trattativa_id"]
    CRM.aggiorna_trattativa(db, 1, {"cliente": "Rossi", "auto": "Golf", "stato": "perso"})
    r = {x["id"]: x for x in db.execute("SELECT * FROM studio_trattative").fetchall()}
    assert r[a]["stato"] == "perso" and r[b]["stato"] == "nuovo" and r[b]["gestionale_auto_id"] == panda


def test_due_trattative_aperte_e_nessuna_auto_detta_si_chiede(db):
    for m in ("Golf", "Polo"):
        CRM.nuovo_contatto(db, 1, {"nome": "Mario Rossi", "telefono": "3482425633", "auto_id": _auto(db, modello=m)})
    with pytest.raises(D.Errore) as e:
        CRM.aggiorna_trattativa(db, 1, {"cliente": "Rossi", "stato": "perso"})
    assert "Golf" in str(e.value) and "Polo" in str(e.value)


# ================================================================== fatture
def test_la_12_del_2025_non_e_la_12_del_2026(db):
    fat(db, "12/2026", "Rossi", 100, data="2026-02-01")
    with pytest.raises(D.Errore):
        CRM.trova_fattura(db, 1, {"numero": "12/2025"})                               # prima: segnava pagata la 12/2026
    v = fat(db, "12/2025", "Verdi", 100, data="2025-02-01")
    assert CRM.trova_fattura(db, 1, {"numero": "12/2025"})["id"] == v
    with pytest.raises(D.Errore):
        CRM.trova_fattura(db, 1, {"numero": "12"})                                    # senza anno resta la domanda


def test_scaduto_uguale_in_fatture_scadenzario_conti_e_sollecito(db):
    oggi = CRM._oggi()
    rate = [(oggi - timedelta(days=5), 1000), (oggi + timedelta(days=60), 1000), (oggi + timedelta(days=90), 1000)]
    f = fat(db, "7/2026", "Mario Rossi", 3000, data=str(oggi - timedelta(days=30)), rate=rate)
    fat(db, "A1", "Ricambi Nord", 3000, "ricevuta", data=str(oggi - timedelta(days=30)), rate=rate)
    e, s = CRM.fatture(db, 1, {}), CRM.scadenze(db, 1, {"periodo": "oggi"})
    assert e["da_incassare_scaduto"] == s["da_incassare"]["scaduto"] == 1000          # prima 3.000 e 1.000
    assert e["da_pagare_scaduto"] == s["da_pagare"]["scaduto"] == 1000 and e["da_incassare"] == 3000
    avvisi = K.conto_economico(db, 1, {})["avvisi"]
    assert any("1 fattura scaduta" in a["testo"] and "1.000 €" in a["testo"] for a in avvisi), avvisi
    o = CRM.sollecito(db, 1, {"fattura_id": f})
    assert "1.000,00 €" in o["testo"] and "3.000" not in o["testo"] and o["solleciti"][0]["importo"] == 1000


def test_quanto_devo_a_un_fornitore(db):
    fat(db, "A1", "Ricambi Nord", 100, "ricevuta")
    fat(db, "B1", "Gomme Sud", 900, "ricevuta")
    assert CRM.fatture(db, 1, {"fornitore": "Ricambi Nord"})["di_questo_elenco"]["da_pagare"] == 100


def test_numero_gia_usato_da_una_fattura_caricata_non_si_ripete(db):
    anno = D.ora().year
    fat(db, f"1/{anno}", "Bianchi", 500, data=f"{anno}-01-10")
    _l, f, _c = _fattura_officina(db)
    assert f["numero"] == f"2/{anno}"                                                 # prima: due fatture numero 1


def test_fattura_di_un_altro_con_lo_stesso_numero_non_si_prende_la_scheda(db):
    _l, f, _c = _fattura_officina(db)                                                 # n. 1, 244 €, Mario Rossi
    fat(db, f["numero"], "Bianchi Carla", 500, data=str(D.ora().date()))              # scritta a mano prima di aprire l'elenco
    e = CRM.fatture(db, 1, {"filtro": "emesse"})["fatture"]
    assert sorted((x["controparte"], x["totale"]) for x in e) == [("Bianchi Carla", 500), ("Mario Rossi", 244)], e
    assert "stesso numero" in json.dumps([x["controllo"] for x in e], ensure_ascii=False) or "un'altra fattura" in str(e)
    assert len(CRM.fatture(db, 1, {"filtro": "emesse"})["fatture"]) == 2


def _vendita(db, aid, prezzo, numero=9):
    oggi = str(D.ora().date())
    p = GP._pratica(db, 1, aid, crea=True)
    ced = {"denominazione": "WRC Auto srl", "piva": "12345678903", "regime_fiscale": "RF01", "indirizzo": "Via Milano", "cap": "20099",
           "comune": "Sesto San Giovanni", "provincia": "MI"}
    cess = {"tipo": "privato", "nome": "Mario", "cognome": "Rossi", "codice_fiscale": "RSSMRA80A01F205X", "indirizzo": "Via Verdi 1",
            "cap": "20099", "comune": "Sesto San Giovanni", "provincia": "MI"}
    xml, nome = F.genera_xml(ced, cess, {"numero": str(numero), "anno": int(oggi[:4]), "data": oggi, "regime": "margine",
                                         "righe": [{"descrizione": "Golf", "importo": prezzo}], "pagamento": "bonifico"})
    db.execute("UPDATE gestionale_pratiche SET fattura_regime='margine', fattura_anno=%s, fattura_numero=%s, fattura_data=%s WHERE id=%s",
               (int(oggi[:4]), numero, oggi, p["id"]))
    GP.salva_documento(db, 1, p["id"], "fattura_xml", nome, "application/xml", xml.encode())


def test_fattura_di_vendita_rifatta_e_auto_venduta_dopo(db):
    aid = _auto(db)
    _vendita(db, aid, 15000)
    f = CRM.fatture(db, 1, {})["fatture"][0]
    assert f["totale"] == 15000 and not f["pagata"]
    _vendita(db, aid, 14500)                                                          # prezzo corretto prima dell'invio
    f = CRM.fatture(db, 1, {})["fatture"][0]
    assert (f["totale"], f["residuo"]) == (14500, 14500)                              # prima restava 15.000
    D.vendi_auto(db, 1, {"id": aid, "prezzo_vendita": 14500})
    out = CRM.fatture(db, 1, {})
    assert out["fatture"][0]["pagata"] and out["da_incassare"] == 0                   # prima: sollecito a chi aveva pagato
    CRM.segna_pagata(db, 1, {"fattura_id": f["id"], "pagata": False})                 # rimessa da incassare a mano: resta così
    assert CRM.fatture(db, 1, {})["da_incassare"] == 14500


def test_rata_gia_incassata_tiene_la_sua_data_e_si_torna_indietro(db):
    f = fat(db, "8/2026", "Rossi", 200, rate=[("2026-11-30", 100), ("2026-12-31", 100)])
    CRM.segna_pagata(db, 1, {"fattura_id": f, "rata": 0, "data": "2026-11-29"})
    CRM.segna_pagata(db, 1, {"fattura_id": f, "data": "2026-12-20"})
    assert [r["pagata_il"] for r in riga(db, f)["scadenze"]] == ["2026-11-29", "2026-12-20"]
    out = CRM.segna_pagata(db, 1, {"fattura_id": f, "pagata": False})
    assert "rimessa da incassare" in CRM.ESITO["segna_pagata"](out)
    assert "pagata" in next(s for s in CRM.STRUMENTI if s[0] == "segna_pagata")[2]


def test_scheda_non_pagata_riapre_la_fattura(db):
    l, _f, _c = _fattura_officina(db)
    D.cambia_stato_lavoro(db, 1, {"lavoro_id": l["numero"], "pagato": True})
    assert CRM.fatture(db, 1, {})["da_incassare"] == 0
    D.cambia_stato_lavoro(db, 1, {"lavoro_id": l["numero"], "pagato": False})
    e = CRM.fatture(db, 1, {})
    assert e["da_incassare"] == 244 and len(e["non_pagate"]) == 1                     # prima 0 e 1: due risposte diverse


def test_importo_col_punto_delle_migliaia(db):
    assert riga(db, fat(db, "A9", "Rossi", "1.500"))["totale"] == 1500                # prima 1,50 €
    K.salva_saldo(db, 1, {"saldo": "12.400"})
    assert K.saldo(db, 1)["totale"] == 12400


# ================================================================== conti e banca
CSV = "Data;Descrizione;Importo\n{}\n"


def _banca(db, *righe, nome="m.csv"):
    return K.importa(db, 1, CSV.format("\n".join(";".join(r) for r in righe)).encode(), nome, ia=None)


def test_bonifico_di_un_altro_marco_non_paga_la_fattura(db):
    f = fat(db, "30/2026", "Marco Rossi", 79.02, data="2026-11-10")
    r = _banca(db, ("12/11/2026", "Bonifico da Marco Bianchi revisione", "79,02"))
    assert not riga(db, f)["pagata"] and r["proposte"] == 1, r
    r = _banca(db, ("13/11/2026", "Bonifico da ROSSI MARCO revisione", "79,02"))
    assert riga(db, f)["pagata"] and r["collegati"] == 1


def test_acconto_non_chiude_la_fattura(db):
    f = fat(db, "45/2026", "Mario Rossi", 2000, data="2026-11-10")
    _banca(db, ("12/11/2026", "Bonifico Rossi", "500,00"))
    m = uno(db, "SELECT id FROM studio_conti_movimenti")["id"]
    _a, frase = K.prepara_collega(db, 1, {"movimento_id": m, "fattura_id": f})
    assert "acconto" in frase and "1.500,00 €" in frase
    K.collega_movimento(db, 1, {"movimento_id": m, "fattura_id": f})
    r = riga(db, f)
    assert not r["pagata"] and r["residuo"] == 1500 and sum(x["importo"] for x in r["scadenze"]) == 2000
    CRM.segna_pagata(db, 1, {"fattura_id": f})
    assert riga(db, f)["pagata"] and riga(db, f)["residuo"] == 0


def test_stesso_conto_da_banca_e_da_file_non_raddoppia(db):
    c = K._conto(db, 1, None)
    mov = lambda *dd: [{"data": date(2026, 11, 3), "importo": -50.0, "descrizione": d} for d in dd]
    assert len(K.salva_movimenti(db, 1, c, mov("POS 1234 BAR", "POS 1234 BAR SPORT"), "provider")) == 2
    assert len(K.salva_movimenti(db, 1, c, mov("Pagamento carta bar", "Pagamento carta bar sport", "Pagamento terzo"), "csv")) == 1
    assert len(K.salva_movimenti(db, 1, c, mov("POS 1234 BAR", "POS 1234 BAR SPORT"), "provider")) == 0
    assert uno(db, "SELECT count(*) AS n FROM studio_conti_movimenti")["n"] == 3


def test_saldo_e_file_dopo_aver_scollegato_la_banca(db):
    iban = "IT60X0542811101000000123456"
    db.execute("INSERT INTO studio_conti_banca (dealer_id, nome, iban, origine, attivo) VALUES (1, 'BPER', %s, 'provider', false)", (iban,))
    K.salva_saldo(db, 1, {"saldo": 900})
    assert K.saldo(db, 1)["totale"] == 900                                            # prima «Fatto» e la pagina vuota
    c = K._conto(db, 1, iban)
    assert c["attivo"] and c["origine"] == "file"


def test_iva_esposta_non_e_guadagno(db):
    aid = db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, anno, km, prezzo, stato, comprata_a, venduta_a, venduta_il) "
                     "VALUES (1, 'BMW', 'X1', 2020, 1, 12200, 'venduta', 9760, 12200, now()) RETURNING id").fetchone()["id"]
    db.execute("INSERT INTO gestionale_pratiche (dealer_id, auto_id, fattura_regime) VALUES (1, %s, 'ordinaria')", (aid,))
    c = K.conto_economico(db, 1, {"periodo": "mese"})
    assert c["salone"]["margine"] == 2000 and c["iva"]["sul_margine"] == 0            # prima 2.440, con l'IVA dentro


# ================================================================== documenti
def _testo_pdf(monkeypatch):
    """Quello che c'è scritto sui documenti: dal 24/12 li disegna studio_carte (consegna_file riceve il documento intero)."""
    from dealfinder.web import studio_carte as CA
    visti, vero = [], CA.consegna_file
    monkeypatch.setattr(CA, "consegna_file", lambda c, u, doc, *a, **k: (visti.append(json.dumps(doc, ensure_ascii=False)), vero(c, u, doc, *a, **k))[1])
    return visti


def test_verbale_di_consegna_non_inventa(db, monkeypatch):
    visti, aid = _testo_pdf(monkeypatch), _auto(db)
    o = P.lettera_consegna(db, U, {"id": aid, "cliente": "Rossi", "chiavi": 1})
    assert '["Chiavi consegnate", "1"]' in visti[0] and '"difetti e danni visibili"' in visti[0]      # non detto: resta in bianco
    assert "nessun danno" not in visti[0].lower() and '"no"' not in visti[0] and o["documento"]


def test_proposta_senza_tan_non_lo_inventa_e_lo_dice(db, monkeypatch):
    visti, aid = _testo_pdf(monkeypatch), _auto(db)
    o = P.proposta_acquisto(db, U, {"id": aid, "cliente": "Rossi", "finanziamento": True})
    assert "8.90" not in visti[0] and "TAN" not in visti[0] and "NON c'è" in o["frase"]
    o = P.proposta_acquisto(db, U, {"id": aid, "cliente": "Rossi", "finanziamento": True, "tan": 6.5})
    # il TAN detto da lui basta
    assert "6.50" in visti[1].replace("6,50", "6.50") and "finanziamento_non_messo" not in o


def test_preventivo_le_righe_fanno_il_totale(db, monkeypatch):
    visti = _testo_pdf(monkeypatch)
    P.documento_pdf(db, U, {"tipo": "preventivo", "cliente": "Rossi",
                            "voci": [{"descrizione": x, "quantita": 0.5, "importo": 33.33} for x in ("a", "b", "c")]})
    assert visti[0].count("16,67") == 3 and "50,01" in visti[0], visti[0]


def test_excel_con_due_fogli_non_ne_perde_uno(db):
    due = CH.scrivi_xlsx([{"nome": "Stock", "colonne": ["Auto", "Prezzo"], "righe": [["Golf", 9000], ["Panda", 5000]]},
                          {"nome": "Ricambi", "colonne": ["Pezzo", "Quanti"], "righe": [["Filtro", 3]]}])
    c = CH.nuova_chat(db, 1, "")
    f = CH.salva_file(db, 1, "", c["id"], CH.estrai("listino.xlsx", due))
    tok = CH.ATTUALE.set({"did": 1, "da": "", "chat_id": c["id"], "nuovi": []})
    try:
        o = CH.modifica_excel(db, U, {"file_id": f["id"], "foglio": "Stock", "operazioni": [{"op": "ordina", "colonna": "Prezzo"}]})
    finally:
        CH.ATTUALE.reset(tok)
    n = CH.file_pieno(db, 1, "", o["file_id"])
    assert zipfile.is_zipfile(io.BytesIO(n["contenuto"]))
    fogli = {x["nome"]: x["righe"] for x in n["estratto"]["fogli"]}
    assert fogli == {"Stock": [["Panda", 5000], ["Golf", 9000]], "Ricambi": [["Filtro", 3]]}


def test_foto_di_prima_si_riguarda(db):
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (60, 40), "red").save(b, "JPEG")
    f = CH.salva_file(db, 1, "", None, CH.estrai("libretto.jpg", b.getvalue()))
    o = CH.leggi_file(db, U, {"file_id": f["id"]})
    assert any(x.get("type") == "image" for x in o["_blocchi"]) and "rimandarla" not in o["nota"]


def test_nota_di_credito_dopo_un_acconto_lo_rende(db):
    from dealfinder.web import studio_officina as O
    l, f, _c = _fattura_officina(db)
    CRM.allinea(db, 1)
    CRM.acconto(db, 1, uno(db, "SELECT id FROM studio_fatture")["id"], 100, str(D.ora().date()))
    assert CRM.fatture(db, 1, {})["da_incassare"] == 144
    assert O.nota_di_credito(db, 1, {"lavoro_id": l["numero"]})["ok"]
    assert CRM.fatture(db, 1, {})["da_incassare"] == -100                             # i 100 dell'acconto, da rendere


def test_jarvis_rivede_la_foto_mandata_prima(db):
    from PIL import Image
    from types import SimpleNamespace as N

    from tests.test_studio_chat import TEL
    from dealfinder.web import studio_cervello as C
    b = io.BytesIO()
    Image.new("RGB", (60, 40), "red").save(b, "JPEG")
    c = CH.nuova_chat(db, 1, C.apparecchio(TEL))
    f = CH.salva_file(db, 1, C.apparecchio(TEL), c["id"], CH.estrai("libretto.jpg", b.getvalue()))
    giri = []

    def modello(**kw):
        giri.append(kw["messages"][-1]["content"])
        b = N(type="tool_use", id="t1", name="leggi_file", input={"file_id": f["id"]}) if len(giri) == 1 else N(type="text", text="È rossa.")
        return N(content=[b], stop_reason="tool_use" if len(giri) == 1 else "end_turn", usage=N(input_tokens=1, output_tokens=1))
    CH.CREA = modello
    try:
        out = CH.rispondi(db, TEL, c["id"], f"nel file {f['id']} di che colore è?", [])
    finally:
        CH.CREA = None
    assert out["messaggio"]["testo"] == "È rossa."
    r = [x for x in giri[1] if x.get("type") == "tool_result"][0]
    assert any(x["type"] == "image" for x in r["content"]) and "_blocchi" not in r["content"][0]["text"]
