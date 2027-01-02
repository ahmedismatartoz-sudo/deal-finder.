"""Skovo Studio, modulo "conti" (12/12): estratti conto finti in tutti i formati, categorie (regole, imparate, IA finta),
collegamenti con fatture e auto, conto economico con i numeri fatti a mano, liquidità, avvisi, collegamento alla banca
con un provider finto (niente rete, niente chiavi vere), strumenti di Jarvis e API. Postgres vero (tests/pg_vero): se
non c'è, i test con il database si saltano."""
from __future__ import annotations

import io
import json
import zipfile
from datetime import date, datetime, timedelta

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder.integrazioni import estratto_conto as E
from dealfinder.integrazioni import open_banking as OB
from dealfinder.web import app as A
from dealfinder.web import studio_api as SA
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_conti as K
from dealfinder.web import studio_crm as CRM
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_moduli as M

ROMA = D.ROMA
IBAN = "IT60X0542811101000000123456"

# ================================================================== estratti conto finti (come quelli delle banche)
CSV_INTESA = """Elenco movimenti conto corrente
Intestatario;WRC AUTO SRL
IBAN;IT60 X054 2811 1010 0000 0123 456
Periodo;01/11/2026 - 30/11/2026

Data contabile;Data valuta;Descrizione;Accrediti;Addebiti
03/11/2026;03/11/2026;Affitto capannone novembre;;1.200,00
05/11/2026;05/11/2026;Stipendi novembre;;3.500,00
08/11/2026;08/11/2026;ENEL ENERGIA bolletta;;180,50
10/11/2026;10/11/2026;Acquisto Golf da privato Verdi;;11.000,00
12/11/2026;12/11/2026;Rifornimento Q8 via Milano;;60,00
16/11/2026;16/11/2026;F24 deleghe unificate;;1.850,00
20/11/2026;20/11/2026;AutoScout24 abbonamento;;99,00
25/11/2026;25/11/2026;Commissioni bonifici;;25,00
27/11/2026;27/11/2026;Bonifico a favore di Studio Grafico Blu;;1.220,00
28/11/2026;28/11/2026;Bonifico da Bianchi Anna saldo Panda;8.000,00;
29/11/2026;29/11/2026;BONIFICO DA ROSSI MARIO FATT 45;427,00;
30/11/2026;30/11/2026;VERSAMENTO;610,00;
"""

CAMT = f"""<?xml version="1.0" encoding="UTF-8"?>
<Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.053.001.02"><BkToCstmrStmt>
<GrpHdr><MsgId>1</MsgId><CreDtTm>2026-12-01T08:00:00</CreDtTm></GrpHdr>
<Stmt><Id>S1</Id><Acct><Id><IBAN>{IBAN}</IBAN></Id></Acct>
<Bal><Tp><CdOrPrtry><Cd>OPBD</Cd></CdOrPrtry></Tp><Amt Ccy="EUR">10000.00</Amt><CdtDbtInd>CRDT</CdtDbtInd><Dt><Dt>2026-11-01</Dt></Dt></Bal>
<Bal><Tp><CdOrPrtry><Cd>CLBD</Cd></CdOrPrtry></Tp><Amt Ccy="EUR">9120.50</Amt><CdtDbtInd>CRDT</CdtDbtInd><Dt><Dt>2026-11-30</Dt></Dt></Bal>
<Ntry><Amt Ccy="EUR">1200.00</Amt><CdtDbtInd>DBIT</CdtDbtInd><Sts>BOOK</Sts><BookgDt><Dt>2026-11-03</Dt></BookgDt><ValDt><Dt>2026-11-03</Dt></ValDt>
 <AcctSvcrRef>R1</AcctSvcrRef><NtryDtls><TxDtls><RltdPties><Cdtr><Nm>Immobiliare Verdi srl</Nm></Cdtr></RltdPties>
 <RmtInf><Ustrd>Canone locazione novembre</Ustrd></RmtInf></TxDtls></NtryDtls></Ntry>
<Ntry><Amt Ccy="EUR">320.50</Amt><CdtDbtInd>CRDT</CdtDbtInd><Sts>BOOK</Sts><BookgDt><Dt>2026-11-07</Dt></BookgDt>
 <NtryDtls><TxDtls><RltdPties><Dbtr><Nm>Rossi Mario</Nm></Dbtr></RltdPties><RmtInf><Ustrd>Tagliando Panda</Ustrd></RmtInf></TxDtls></NtryDtls></Ntry>
<Ntry><Amt Ccy="EUR">50.00</Amt><CdtDbtInd>DBIT</CdtDbtInd><Sts>PDNG</Sts><BookgDt><Dt>2026-11-30</Dt></BookgDt></Ntry>
</Stmt></BkToCstmrStmt></Document>"""


def _cbi_riga(tipo, corpo):
    return (" " + tipo + corpo).ljust(120)[:120]


def cbi() -> str:
    righe = [" RH0305412345" + " " * 107,
             _cbi_riga("61", "0000001" + " " * 13 + IBAN + " " * 20),
             _cbi_riga("62", "0000001" + "001" + "031126" + "031126" + "D" + "000000001200,00" + "48" + "  " + " " * 16 +
                       " " * 16 + " " * 9 + "AFFITTO NOVEMBRE"),
             _cbi_riga("63", "0000001" + "001" + "BEN: IMMOBILIARE VERDI SRL  CRO 123"),
             _cbi_riga("62", "0000001" + "002" + "071126" + "071126" + "C" + "000000000320,50" + "48" + "  " + " " * 16 +
                       " " * 16 + " " * 9 + "BONIFICO A VOSTRO FAVORE"),
             _cbi_riga("64", "0000001" + "EUR" + "301126" + "C" + "000000009120,50" + "C" + "000000009120,50"),
             " EF" + " " * 117]
    return "\r\n".join(righe)


OFX = """OFXHEADER:100
DATA:OFXSGML
VERSION:102

<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><CURDEF>EUR<BANKACCTFROM><BANKID>05428<ACCTID>IT60X0542811101000000123456<ACCTTYPE>CHECKING</BANKACCTFROM>
<BANKTRANLIST><DTSTART>20261101<DTEND>20261130
<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20261103<TRNAMT>-1200.00<FITID>A1<NAME>Immobiliare Verdi<MEMO>Affitto novembre</STMTTRN>
<STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20261107120000<TRNAMT>320.50<FITID>A2<NAME>Rossi Mario<MEMO>Tagliando</STMTTRN>
</BANKTRANLIST><LEDGERBAL><BALAMT>9120.50<DTASOF>20261130</LEDGERBAL></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>"""

QIF = """!Type:Bank
D03/11/2026
T-1,200.00
PImmobiliare Verdi
MAffitto novembre
^
D07/11/2026
T320.50
PRossi Mario
MTagliando
^
"""


def xlsx(righe: list[list]) -> bytes:
    """Un .xlsx minimo fatto a mano (stringhe in linea, numeri e una data di Excel)."""
    def cella(r, c, v):
        ref = chr(65 + c) + str(r + 1)
        if isinstance(v, (int, float)):
            return f'<c r="{ref}"><v>{v}</v></c>'
        return f'<c r="{ref}" t="inlineStr"><is><t>{v}</t></is></c>'
    foglio = ('<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
              "<sheetData>" + "".join(f'<row r="{i + 1}">' + "".join(cella(i, j, v) for j, v in enumerate(r) if v is not None) + "</row>"
                                     for i, r in enumerate(righe)) + "</sheetData></worksheet>")
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("xl/workbook.xml", "<workbook/>")
        z.writestr("xl/worksheets/sheet1.xml", foglio)
    return b.getvalue()


# ================================================================== parte 1: lettura dei file (senza database)
def test_importi_e_date_all_italiana():
    assert E.importo("1.234,56") == 1234.56 and E.importo("-1.234,56") == -1234.56 and E.importo("1,234.56") == 1234.56
    assert E.importo("12,50-") == -12.5 and E.importo("(12,50)") == -12.5 and E.importo("€ 1.200") == 1200
    assert E.importo("12.50") == 12.5 and E.importo("abc") is None and E.importo("nan") is None and E.importo("") is None
    assert E.data("31/12/26") == date(2026, 12, 31) and E.data("2026-12-31") == date(2026, 12, 31)
    assert E.data("31.12.2026") == date(2026, 12, 31) and E.data("311226") == date(2026, 12, 31)
    assert E.data(46387) == date(2026, 12, 31) and E.data("ieri") is None


def test_csv_della_banca_con_intestazione():
    r = E.leggi(CSV_INTESA.encode("cp1252"), "movimenti.csv")
    assert r["formato"] == "csv" and r["iban"] == IBAN and len(r["movimenti"]) == 12
    m = r["movimenti"]
    assert m[0] == {**m[0], "data": date(2026, 11, 3), "importo": -1200.0, "descrizione": "Affitto capannone novembre"}
    assert m[-3]["importo"] == 8000.0 and sum(x["importo"] for x in m) == pytest.approx(-10097.5)


def test_csv_con_importo_unico_virgola_e_saldo():
    t = "Data,Valuta,Importo,Descrizione,Saldo\n2026-11-02,2026-11-02,-45.90,Pagamento POS TAMOIL,4954.10\n" \
        "2026-11-03,2026-11-03,1500.00,Bonifico da Fiat cliente,6454.10\n"
    r = E.leggi(t.encode())
    assert [x["importo"] for x in r["movimenti"]] == [-45.9, 1500.0] and r["saldo"] == 6454.1 and r["saldo_il"] == date(2026, 11, 3)


def test_excel_xlsx_senza_librerie():
    b = xlsx([["Estratto conto WRC"], [], ["Data", "Descrizione", "Dare", "Avere"],
              [46329, "Affitto novembre", 1200, None], ["07/11/2026", "Tagliando Rossi", None, "320,50"]])
    r = E.leggi(b, "estratto.xlsx")
    assert r["formato"] == "xlsx" and [(x["data"], x["importo"]) for x in r["movimenti"]] == \
        [(date(2026, 11, 3), -1200.0), (date(2026, 11, 7), 320.5)]


def test_camt053():
    r = E.leggi(CAMT.encode())
    assert r["formato"] == "camt" and r["iban"] == IBAN and r["saldo"] == 9120.5 and r["saldo_il"] == date(2026, 11, 30)
    assert len(r["movimenti"]) == 2                                   # quello in attesa (PDNG) no
    a, b = r["movimenti"]
    assert a["importo"] == -1200 and a["controparte"] == "Immobiliare Verdi srl" and "locazione" in a["descrizione"]
    assert b["importo"] == 320.5 and b["controparte"] == "Rossi Mario"


def test_cbi_rh():
    r = E.leggi(cbi().encode(), "movimenti.cbi")
    assert r["formato"] == "cbi" and r["iban"] == IBAN and r["saldo"] == 9120.5 and r["saldo_il"] == date(2026, 11, 30)
    a, b = r["movimenti"]
    assert a["importo"] == -1200 and a["data"] == date(2026, 11, 3) and "IMMOBILIARE VERDI" in a["descrizione"]
    assert a["controparte"] == "Immobiliare Verdi Srl" and b["importo"] == 320.5


def test_ofx_e_qif():
    o = E.leggi(OFX.encode())
    assert o["formato"] == "ofx" and [x["importo"] for x in o["movimenti"]] == [-1200, 320.5] and o["saldo"] == 9120.5
    q = E.leggi(QIF.encode(), "conto.qif")
    assert q["formato"] == "qif" and [(x["data"], x["importo"]) for x in q["movimenti"]] == \
        [(date(2026, 11, 3), -1200.0), (date(2026, 11, 7), 320.5)]


@pytest.mark.parametrize("dati,frase", [
    (b"", "vuoto"), (b"%PDF-1.4 ...", "PDF"), (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"0" * 50, ".xls"),
    (b"<?xml version='1.0'?><!DOCTYPE x [<!ENTITY a 'b'>]><Document><BkToCstmrStmt/></Document>", "non accettato"),
    (b"ciao;come;stai\n1;2;3", "colonne"), (b"<html><body>no</body></html>", "CAMT"),
])
def test_file_sbagliati_frasi_chiare(dati, frase):
    with pytest.raises(E.ErroreFile) as e:
        E.leggi(dati, "x")
    assert frase in str(e.value)


def test_categorie_a_regole():
    cat = lambda t, i=-100: K.categoria_regola(t, i)
    assert cat("PAGAMENTO F24 AGENZIA ENTRATE") == "f24" and cat("Stipendio ottobre Luca") == "stipendi"
    assert cat("ENEL ENERGIA SPA") == "utenze" and cat("Rifornimento Q8") == "carburante"
    assert cat("Abbonamento AutoScout24") == "commissioni_portali" and cat("META PLATFORMS IRELAND FB ADS") == "pubblicita"
    assert cat("Commissioni bonifico") == "banca" and cat("Autoricambi Rossi srl") == "ricambi"
    assert cat("Canone locazione capannone") == "affitto" and cat("Giroconto a conto deposito") == "giroconto"
    assert cat("Incasso POS Nexi", 250) == "officina" and cat("Findomestic erogazione", 12000) == "vendita_auto"
    # ondata 3: il rimborso/storno di una spesa riconosciuta va nella sua categoria e la riduce; un'entrata generica no
    assert cat("Rimborso Enel", 30) == "utenze" and cat("Accredito Enel", 30) is None and cat("Bonifico a Mario") is None
    assert K.categoria_valida("Pubblicità") == "pubblicita" and K.categoria_valida("bollette") == "utenze"
    with pytest.raises(D.Errore):
        K.categoria_valida("vacanze")


def test_periodi():
    oggi = date(2026, 12, 12)
    p = K.periodo({"periodo": "novembre"}, oggi)
    assert (p["dal"], p["al"], p["prima_dal"], p["prima_al"]) == (date(2026, 11, 1), date(2026, 11, 30), date(2026, 10, 1), date(2026, 10, 31))
    assert K.periodo({"periodo": "2026-12"}, oggi)["al"] == oggi and K.periodo({}, oggi)["nome"] == "questo mese"
    assert K.periodo({"periodo": "trimestre"}, oggi)["dal"] == date(2026, 10, 1)
    assert K.periodo({"periodo": "gennaio"}, oggi)["dal"] == date(2026, 1, 1)
    assert K.periodo({"periodo": "mese scorso"}, oggi)["dal"] == date(2026, 11, 1)


def test_provider_open_banking_finto(monkeypatch):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    for v in ("ENABLEBANKING_APP_ID", "ENABLEBANKING_PRIVATE_KEY", "STUDIO_CONTI_RITORNO", "PUBLIC_URL"):
        monkeypatch.delenv(v, raising=False)
    assert not OB.attivo() and OB.provider() is None and "ENABLEBANKING_APP_ID" in OB.mancano()
    chiave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = chiave.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    monkeypatch.setenv("ENABLEBANKING_APP_ID", "app-123")
    monkeypatch.setenv("ENABLEBANKING_PRIVATE_KEY", pem.replace("\n", "\\n"))
    monkeypatch.setenv("PUBLIC_URL", "https://scovo.example")
    assert OB.attivo() and OB.ritorno() == "https://scovo.example/api/studio/conti/banca/ritorno"
    import jwt
    tk = OB.token()
    assert jwt.get_unverified_header(tk)["kid"] == "app-123"
    dec = jwt.decode(tk, chiave.public_key(), algorithms=["RS256"], audience="api.enablebanking.com")
    assert dec["iss"] == "enablebanking.com" and dec["exp"] - dec["iat"] == 3600
    http = HttpFinto()
    p = OB.EnableBanking(http)
    assert p.inizia("Intesa Sanpaolo", "st4t0").startswith("https://banca.example/")
    assert http.fatte[-1][2]["json"]["psu_type"] == "business" and http.fatte[-1][2]["json"]["state"] == "st4t0"
    s = p.sessione("cod")
    assert s["conti"] == [{"uid": "u-1", "iban": IBAN, "nome": "Conto business"}]
    assert p.saldo("u-1") == (9120.5, date(2026, 11, 30))
    mm = p.movimenti("u-1", date(2026, 11, 1))
    assert [(m["importo"], m["controparte"]) for m in mm] == [(-1200.0, "Immobiliare Verdi"), (320.5, "Rossi Mario")]
    assert all(metodo in ("GET", "POST") for metodo, *_ in http.fatte)          # sola lettura: nessun pagamento
    assert not any("/payments" in u for _, u, _ in http.fatte)


class _Risp:
    def __init__(self, dati, st=200):
        self.status_code, self._d = st, dati

    def json(self):
        return self._d


class HttpFinto:
    def __init__(self):
        self.fatte = []

    def request(self, metodo, url, **kw):
        self.fatte.append((metodo, url, kw))
        if url.endswith("/aspsps"):
            return _Risp({"aspsps": [{"name": "Intesa Sanpaolo", "country": "IT"}, {"name": "UniCredit", "country": "IT"}]})
        if url.endswith("/auth"):
            return _Risp({"url": "https://banca.example/consenso?x=1", "authorization_id": "a1"})
        if url.endswith("/sessions"):
            return _Risp({"session_id": "s-1", "accounts": [{"uid": "u-1", "account_id": {"iban": IBAN}, "name": "Conto business"}],
                          "access": {"valid_until": "2027-06-01T00:00:00+00:00"}})
        if url.endswith("/balances"):
            return _Risp({"balances": [{"balance_type": "ITAV", "balance_amount": {"amount": "9000"}, "reference_date": "2026-11-30"},
                                       {"balance_type": "CLBD", "balance_amount": {"amount": "9120.50"}, "reference_date": "2026-11-30"}]})
        if url.endswith("/transactions"):
            if (kw.get("params") or {}).get("continuation_key"):
                return _Risp({"transactions": [{"status": "BOOK", "transaction_amount": {"amount": "320.50"}, "credit_debit_indicator": "CRDT",
                                                "booking_date": "2026-11-07", "debtor": {"name": "Rossi Mario"},
                                                "remittance_information": ["Tagliando"], "entry_reference": "E2"}]})
            return _Risp({"transactions": [{"status": "BOOK", "transaction_amount": {"amount": "1200.00"}, "credit_debit_indicator": "DBIT",
                                            "booking_date": "2026-11-03", "creditor": {"name": "Immobiliare Verdi"},
                                            "remittance_information": ["Affitto novembre"], "entry_reference": "E1"},
                                           {"status": "PDNG", "transaction_amount": {"amount": "5"}, "credit_debit_indicator": "DBIT",
                                            "booking_date": "2026-11-30"}], "continuation_key": "k2"})
        return _Risp({}, 404)


def test_open_banking_senza_metodi_di_pagamento():
    src = open(OB.__file__).read()
    assert "/payments" not in src and "payment" not in src.replace("pagamento", "").lower().replace("nessun movimento", "")


# ================================================================== parte 2: Postgres vero
_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_conti_prova")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, role TEXT, active BOOLEAN DEFAULT true, "
                       "permessi TEXT[] DEFAULT '{studio}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro Salone', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)
            pg_vero.migra(db, "086_studio_conti.sql")                 # idempotente
        _PG["db"] = db
    return _PG["db"]


def _pulisci(db):
    for t in ("studio_conti_movimenti", "studio_conti_regole", "studio_conti_collegamenti", "studio_conti_banca", "studio_crm_eventi",
              "studio_fatture", "studio_trattative", "studio_ore", "studio_righe", "studio_lavori", "studio_veicoli", "studio_clienti",
              "studio_avvisi", "studio_azioni", "studio_conversazioni", "studio_impostazioni", "gestionale_pratica_documenti",
              "gestionale_pratiche", "gestionale_auto"):
        db.execute(f"DELETE FROM {t}")


@pytest.fixture
def db(monkeypatch):
    d = _db()
    if d is None:
        pytest.skip("Postgres non disponibile")
    _pulisci(d)
    for v in ("ENABLEBANKING_APP_ID", "ENABLEBANKING_PRIVATE_KEY", "STUDIO_CONTI_RITORNO", "PUBLIC_URL", K.SALONE_BANCA_ENV,
              "FATTURA_API_KEY"):
        monkeypatch.delenv(v, raising=False)
    return d


def _auto(db, did=1, marca="Volkswagen", modello="Golf", prezzo=15900, comprata=None, venduta_a=None, venduta_il=None,
          in_stock="2026-10-20", targa=None):
    return db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, anno, km, prezzo, targa, stato, comprata_a, venduta_a, "
                      "venduta_il, in_stock_dal) VALUES (%s, %s, %s, 2019, 60000, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                      (did, marca, modello, prezzo, targa, "venduta" if venduta_il else "in_vendita", comprata, venduta_a,
                       venduta_il, in_stock)).fetchone()["id"]


def _lavoro(db, did, numero, righe, consegnato="2026-11-15 10:00+01", auto_id=None):
    lid = db.execute("INSERT INTO studio_lavori (dealer_id, numero, descrizione, stato, consegnato_il, gestionale_auto_id) "
                     "VALUES (%s, %s, 'Lavoro', 'consegnato', %s, %s) RETURNING id", (did, numero, consegnato, auto_id)).fetchone()["id"]
    for tipo, q, p, c in righe:
        db.execute("INSERT INTO studio_righe (lavoro_id, dealer_id, tipo, descrizione, quantita, prezzo_unit, costo_unit) "
                   "VALUES (%s, %s, %s, 'riga', %s, %s, %s)", (lid, did, tipo, q, p, c))
    return lid


def novembre(db, did=1):
    """Il mese di prova, con i numeri fatti a mano nei test qui sotto."""
    golf = _auto(db, did, comprata=11000, venduta_a=15000, venduta_il="2026-11-10 11:00+01", targa="GG123HH")
    db.execute("INSERT INTO gestionale_pratiche (dealer_id, auto_id, fattura_regime) VALUES (%s, %s, 'margine')", (did, golf))
    panda = _auto(db, did, "Fiat", "Panda", 8200, comprata=6500, venduta_a=8000, venduta_il="2026-11-20 16:00+01", in_stock="2026-09-01")
    _lavoro(db, did, 1, [("ricambio", 1, 400, 300)], auto_id=golf)                      # preparazione della Golf: costo 300
    _lavoro(db, did, 2, [("ricambio", 2, 100, 60), ("manodopera", 3, 45, None)])        # officina: 335 di imponibile, 120 di ricambi
    CRM.crea_fattura(db, did, {"direzione": "emessa", "numero": "45/2026", "data": "2026-11-15", "cliente": "Rossi Mario",
                               "imponibile": 350, "iva": 77, "scadenza": "2026-11-30"})
    CRM.crea_fattura(db, did, {"direzione": "emessa", "numero": "50/2026", "data": "2026-11-18", "cliente": "Ferrari Luca",
                               "imponibile": 500, "iva": 110, "scadenza": "2026-12-18"})
    CRM.crea_fattura(db, did, {"direzione": "ricevuta", "numero": "A-77", "data": "2026-11-02", "fornitore": "Studio Grafico Blu srl",
                               "imponibile": 1000, "iva": 220, "scadenza": "2026-11-30", "descrizione": "Volantini pubblicitari"})
    return golf, panda


# ------------------------------------------------------------------ import, categorie, collegamenti
def test_migrazione_idempotente(db):
    from tests import pg_vero
    pg_vero.migra(db, "086_studio_conti.sql")
    n = db.execute("SELECT count(*) AS n FROM pg_tables WHERE tablename IN ('studio_conti_banca','studio_conti_movimenti',"
                   "'studio_conti_regole','studio_conti_collegamenti')").fetchone()["n"]
    assert n == 4


def test_import_csv_categorie_e_collegamenti(db):
    golf, panda = novembre(db)
    r = K.importa(db, 1, CSV_INTESA.encode(), "movimenti.csv", ia=None)
    assert r["ok"] and r["nuovi"] == 12 and r["collegati"] == 4 and r["proposte"] == 1, r
    tutti = db.execute("SELECT * FROM studio_conti_movimenti WHERE dealer_id=1").fetchall()
    mm = {m["descrizione"][:20]: m for m in tutti}
    assert mm["Affitto capannone no"]["categoria"] == "affitto" and mm["Stipendi novembre"]["categoria"] == "stipendi"
    assert mm["F24 deleghe unificat"]["categoria"] == "f24" and mm["AutoScout24 abboname"]["categoria"] == "commissioni_portali"
    # "questo bonifico è la fattura 45 di Rossi": numero e nome nel testo -> fattura incassata
    rossi = mm["BONIFICO DA ROSSI MA"]
    f45 = db.execute("SELECT * FROM studio_fatture WHERE numero='45/2026'").fetchone()
    assert rossi["fattura_id"] == f45["id"] and f45["pagata"] and str(f45["pagata_il"])[:10] == "2026-11-29"
    # il fornitore pagato (nome nel testo)
    blu = db.execute("SELECT * FROM studio_fatture WHERE numero='A-77'").fetchone()
    assert mm["Bonifico a favore di"]["fattura_id"] == blu["id"] and blu["pagata"]
    # le auto: incasso della Panda e acquisto della Golf
    assert mm["Bonifico da Bianchi "]["gestionale_auto_id"] == panda and mm["Bonifico da Bianchi "]["categoria"] == "vendita_auto"
    assert mm["Acquisto Golf da pri"]["gestionale_auto_id"] == golf and mm["Acquisto Golf da pri"]["categoria"] == "acquisto_auto"
    # solo l'importo uguale: una proposta, non un collegamento
    v = mm["VERSAMENTO"]
    assert v["fattura_id"] is None and v["proposta"]["testo"].startswith("Sembra la fattura 50/2026 di Ferrari Luca")
    assert not db.execute("SELECT pagata FROM studio_fatture WHERE numero='50/2026'").fetchone()["pagata"]
    # lo stesso file due volte: niente doppioni
    r2 = K.importa(db, 1, CSV_INTESA.encode(), "movimenti.csv", ia=None)
    assert r2["nuovi"] == 0 and r2["gia_presenti"] == 12 and "c'erano già tutti" in r2["frase"]
    assert db.execute("SELECT count(*) AS n FROM studio_conti_banca WHERE dealer_id=1").fetchone()["n"] == 1


def test_proposta_si_dalla_pagina(db):
    novembre(db)
    K.importa(db, 1, CSV_INTESA.encode(), "m.csv", ia=None)
    v = db.execute("SELECT id FROM studio_conti_movimenti WHERE descrizione='VERSAMENTO'").fetchone()["id"]
    out = K._collega_pagina(db, 1, {"id": v, "si": True})
    assert out["ok"] and "50/2026" in out["frase"]
    f = db.execute("SELECT pagata FROM studio_fatture WHERE numero='50/2026'").fetchone()
    m = db.execute("SELECT fattura_id, proposta FROM studio_conti_movimenti WHERE id=%s", (v,)).fetchone()
    assert f["pagata"] and m["fattura_id"] and m["proposta"] is None


def test_proposta_no(db):
    novembre(db)
    K.importa(db, 1, CSV_INTESA.encode(), "m.csv", ia=None)
    v = db.execute("SELECT id FROM studio_conti_movimenti WHERE descrizione='VERSAMENTO'").fetchone()["id"]
    K._collega_pagina(db, 1, {"id": v, "si": False})
    assert db.execute("SELECT proposta FROM studio_conti_movimenti WHERE id=%s", (v,)).fetchone()["proposta"] is None
    assert not db.execute("SELECT pagata FROM studio_fatture WHERE numero='50/2026'").fetchone()["pagata"]


def test_correzione_impara_per_i_movimenti_uguali(db):
    t = ("Data;Importo;Descrizione\n01/10/2026;-90,00;Bonifico a favore di Pulizie Lampo snc\n"
         "01/11/2026;-90,00;Bonifico a favore di Pulizie Lampo snc\n")
    K.importa(db, 1, t.encode(), "a.csv", ia=None)
    ids = [r["id"] for r in db.execute("SELECT id FROM studio_conti_movimenti ORDER BY data").fetchall()]
    assert all(r["categoria"] == "altro" for r in db.execute("SELECT categoria FROM studio_conti_movimenti").fetchall())
    out = K.correggi_categoria(db, 1, {"movimento_id": ids[0], "categoria": "utenze"})
    assert out["anche_altri"] == 1 and "anche 1 movimenti uguali" in out["frase"]
    assert db.execute("SELECT categoria_da FROM studio_conti_movimenti WHERE id=%s", (ids[1],)).fetchone()["categoria_da"] == "imparata"
    # il mese dopo arriva da sola nella categoria giusta
    K.importa(db, 1, "Data;Importo;Descrizione\n01/12/2026;-90,00;Bonifico a favore di Pulizie Lampo snc\n".encode(), "b.csv", ia=None)
    m = db.execute("SELECT categoria, categoria_da FROM studio_conti_movimenti WHERE data='2026-12-01'").fetchone()
    assert m == {"categoria": "utenze", "categoria_da": "imparata"}
    # a voce: "il movimento di 90 euro del primo novembre è pubblicità"
    o = K.correggi_categoria(db, 1, {"importo": 90, "data": "2026-11-01", "categoria": "pubblicita"})
    assert o["categoria"] == "pubblicita"
    with pytest.raises(D.Errore, match="più movimenti"):
        K.trova_movimento(db, 1, {"importo": 90})


def test_categorie_con_ia_finta(db):
    t = "Data;Importo;Descrizione\n02/11/2026;-300,00;ZXCV SRL fattura 12\n03/11/2026;500,00;ACME\n04/11/2026;-40,00;Boh\n"
    chiesto = []

    def ia(system, content):
        chiesto.append(content[0]["text"])
        righe = [l.split("\t") for l in content[0]["text"].splitlines()[1:]]
        mappa = {"ZXCV": "ricambi", "ACME": "stipendi", "Boh": "nonesiste"}
        return {"categorie": [{"id": int(r[0]), "categoria": next(v for k, v in mappa.items() if k in r[3])} for r in righe]}
    K.importa(db, 1, t.encode(), "c.csv", ia=ia)
    got = {r["descrizione"]: (r["categoria"], r["categoria_da"]) for r in db.execute("SELECT * FROM studio_conti_movimenti").fetchall()}
    assert got["ZXCV SRL fattura 12"] == ("ricambi", "ai")
    assert got["ACME"] == ("altro", "regola")              # un'entrata non diventa "stipendi"
    assert got["Boh"] == ("altro", "regola") and len(chiesto) == 1


def test_spesa_insolita_e_avviso(db):
    righe = "\n".join(f"0{m}/0{m}/2026;-180,00;ENEL ENERGIA bolletta" for m in range(6, 10))
    K.importa(db, 1, ("Data;Importo;Descrizione\n" + righe + "\n").encode(), "a.csv", ia=None)
    r = K.importa(db, 1, "Data;Importo;Descrizione\n10/10/2026;-900,00;ENEL ENERGIA conguaglio\n".encode(), "b.csv", ia=None)
    assert r["insolite"] == 1 and "1 spese insolite" in r["frase"]
    a = db.execute("SELECT titolo, testo FROM studio_avvisi WHERE tipo='conti'").fetchone()
    assert a["titolo"] == "Spesa insolita: 900 €" and "di solito per utenze spendi circa 180 €" in a["testo"]


# ------------------------------------------------------------------ conto economico (numeri fatti a mano)
def test_conto_economico_novembre_a_mano(db):
    novembre(db)
    K.importa(db, 1, CSV_INTESA.encode(), "m.csv", ia=None)
    c = K.conto_economico(db, 1, {"periodo": "2026-11"})
    s, o, sp = c["salone"], c["officina"], c["spese"]
    # Golf: 15.000 - 11.000 - 300 di lavori = 3.700; IVA sul margine (15.000-11.000)*22/122 = 721,31 -> 2.978,69
    # Panda: 8.000 - 6.500 = 1.500 (senza fattura: IVA non calcolata)
    assert s["auto_vendute"] == 2 and s["ricavi"] == 23000 and s["costo_auto"] == 17800 and s["iva_margine"] == 721.31
    assert s["margine"] == 4478.69
    golf = next(a for a in c["auto"] if a["auto"] == "Volkswagen Golf")
    assert (golf["margine"], golf["iva_margine"], golf["margine_netto"]) == (3700, 721.31, 2978.69)
    # officina: 2 x 100 + 3 x 45 = 335; ricambi 2 x 60 = 120; margine 215 (la scheda della Golf non è officina)
    assert (o["lavori"], o["ricavi"], o["ricambi"], o["margine"]) == (1, 335, 120, 215)
    # spese: affitto 1.200 + stipendi 3.500 + utenze 180,50 + carburante 60 + portali 99 + banca 25 + pubblicità 1.000
    # (fattura di Studio Grafico Blu, imponibile; il bonifico collegato non si conta due volte) = 6.064,50
    assert sp["per_categoria"] == {"stipendi": 3500, "affitto": 1200, "pubblicita": 1000, "utenze": 180.5, "commissioni_portali": 99,
                                   "carburante": 60, "banca": 25}
    assert sp["totale"] == 6064.5 and sp["fisco_totale"] == 1850
    # utile = 4.478,69 + 215 - 6.064,50 = -1.370,81; dopo F24 -3.220,81
    assert c["utile"] == -1370.81 and not c["in_utile"] and c["utile_dopo_fisco"] == -3220.81
    assert c["utile_prima"] == 0 and c["differenza"] == -1370.81 and c["prima"] == "ottobre 2026"
    # IVA: emesse 77 + 110, sul margine 721,31, ricevute 220 -> 688,31 da versare
    i = c["iva"]
    assert (i["vendite"], i["sul_margine"], i["acquisti"], i["da_versare"], i["auto_senza_calcolo"]) == (187, 721.31, 220, 688.31, 1)
    assert "commercialista" in i["nota"] and "commercialista" in c["frase"].lower() or "indicativi" in c["frase"]
    assert c["frase"].startswith("Novembre 2026 sei in perdita di 1.371 €") and c["schermo"]["grande"] == -1370.81
    # saldo: nel CSV non c'è, quindi è la somma dei movimenti (-10.097,50)
    assert c["banca"]["totale"] == -10097.5 and not c["banca"]["noto"]
    assert c["da_sistemare"] == 0 and c["proposte"] == 1


def test_saldo_dal_file_e_liquidita(db, monkeypatch):
    oggi = date.today()
    g = lambda n: (oggi + timedelta(days=n)).isoformat()
    camt = CAMT.replace("2026-11-30</Dt></Dt></Bal>", f"{g(-10)}</Dt></Dt></Bal>").replace("2026-11-03", g(-20)).replace("2026-11-07", g(-15))
    K.importa(db, 1, camt.encode(), "e.xml", ia=None)
    K.importa(db, 1, f"Data;Importo;Descrizione\n{g(-5)};-100,00;Commissioni\n".encode(), "x.csv", ia=None)  # dopo il saldo
    s = K.saldo(db, 1)
    assert s["noto"] and s["totale"] == 9020.5                         # 9.120,50 al giorno del saldo, poi -100
    CRM.crea_fattura(db, 1, {"direzione": "emessa", "numero": "7", "data": g(-1), "cliente": "Neri", "totale": 1000, "iva": 0,
                             "imponibile": 1000, "scadenza": g(20)})
    CRM.crea_fattura(db, 1, {"direzione": "ricevuta", "numero": "F9", "data": g(-1), "fornitore": "Ricambi Nord", "totale": 3000,
                             "imponibile": 3000, "iva": 0, "scadenza": g(45)})
    l = K.liquidita(db, 1, oggi)
    p30, p60, p90 = l["previsioni"]
    assert (p30["incassi"], p30["pagamenti"]) == (1000, 0) and (p60["incassi"], p60["pagamenti"]) == (1000, 3000)
    # spese fisse: ultimi 3 mesi interi delle spese che tornano / 3
    sf = l["spese_fisse_mese"]
    assert p30["saldo"] == round(9020.5 + 1000 - sf, 2) and p90["saldo"] == round(9020.5 + 1000 - 3000 - 3 * sf, 2)


def test_margine_della_golf_e_isolamento(db):
    novembre(db)
    o = K.margine_auto(db, 1, {"testo": "golf"})
    assert len(o["auto"]) == 1 and o["frase"].startswith("Con la Volkswagen Golf hai guadagnato 2.979 €")
    assert "IVA sul margine 721 €" in o["frase"] and o["schermo"]["grande"] == 2978.69
    with pytest.raises(D.Errore, match="non trovo auto vendute"):
        K.margine_auto(db, 2, {"testo": "golf"})                        # l'altro salone non vede niente
    assert K.conto_economico(db, 2, {"periodo": "2026-11"})["utile"] == 0


def test_banca_e_spese_di_novembre(db):
    novembre(db)
    K.importa(db, 1, CSV_INTESA.encode(), "m.csv", ia=None)
    b = K.banca(db, 1, {"periodo": "novembre 2026", "filtro": "uscite"})
    assert b["uscite"] == 19134.5 and b["trovati"] == 9 and "calcolato dai movimenti" in b["frase"]
    assert b["schermo"]["barre"][0] == {"etichetta": "Acquisto auto", "valore": -11000}
    car = K.banca(db, 1, {"categoria": "carburante"})
    assert car["trovati"] == 1 and car["movimenti"][0]["importo"] == -60
    vuoto = K.banca(db, 2, {})
    assert "carica l'estratto conto" in vuoto["frase"] and vuoto["schermo"]["azioni"] == ["carica"]


def test_avvisi_in_sottofondo(db):
    novembre(db)
    K.importa(db, 1, CSV_INTESA.encode(), "m.csv", ia=None)
    CRM.crea_fattura(db, 1, {"direzione": "emessa", "numero": "60/2026", "data": "2026-11-01", "cliente": "Gialli",
                             "imponibile": 1000, "iva": 220, "scadenza": "2026-11-15"})
    CRM.crea_fattura(db, 1, {"direzione": "emessa", "numero": "61/2026", "data": "2026-11-01", "cliente": "Viola",
                             "imponibile": 2500, "iva": 550, "scadenza": "2026-11-20"})
    adesso = datetime(2026, 11, 29, 9, 0, tzinfo=ROMA)
    n = K.controllo_conti(db, 1, adesso)
    tit = [r["titolo"] for r in db.execute("SELECT titolo FROM studio_avvisi WHERE tipo='conti' ORDER BY id").fetchall()]
    assert n == 2 and tit[0].startswith("Questo mese sei in perdita di") and tit[1] == "2 fatture scadute da incassare per 4.270 €"
    assert K.controllo_conti(db, 1, adesso) == 0                       # una volta a settimana, niente doppioni


# ------------------------------------------------------------------ collegamento diretto (provider finto)
def test_collegamento_banca_completo(db, monkeypatch):
    assert not K.stato_collegamento(db, 1)["attivo"] and "Enable Banking" in K.stato_collegamento(db, 1)["cosa_serve"]
    with pytest.raises(D.Errore, match="non è attivo"):
        K.inizia_collegamento(db, 1, {"banca": "Intesa Sanpaolo"})
    monkeypatch.setenv("ENABLEBANKING_APP_ID", "x")
    monkeypatch.setenv("ENABLEBANKING_PRIVATE_KEY", "-----BEGIN PRIVATE KEY-----\\nfinta\\n-----END PRIVATE KEY-----")
    monkeypatch.setenv("PUBLIC_URL", "https://scovo.example")
    monkeypatch.setenv(K.SALONE_BANCA_ENV, "1")
    assert K.stato_collegamento(db, 1)["attivo"] and not K.stato_collegamento(db, 2)["attivo"]
    p = OB.EnableBanking(HttpFinto())
    monkeypatch.setattr(OB, "token", lambda adesso=None: "jwt-finto")
    out = K.inizia_collegamento(db, 1, {"banca": "Intesa Sanpaolo"}, provider=p)
    assert out["url"].startswith("https://banca.example/")
    stato = db.execute("SELECT stato FROM studio_conti_collegamenti WHERE dealer_id=1").fetchone()["stato"]
    with pytest.raises(D.Errore, match="scaduto"):
        K.fine_collegamento(db, "falso", "cod", provider=p)
    monkeypatch.setattr(K, "_ia_vera", lambda conn: None)
    assert K.fine_collegamento(db, stato, "cod", provider=p) == 1
    c = db.execute("SELECT * FROM studio_conti_banca WHERE dealer_id=1").fetchone()
    assert c["origine"] == "provider" and c["provider_sessione"] == "s-1" and float(c["saldo"]) == 9120.5 and c["iban"] == IBAN
    assert db.execute("SELECT count(*) AS n FROM studio_conti_movimenti WHERE dealer_id=1").fetchone()["n"] == 2
    with pytest.raises(D.Errore):                                       # lo stato vale una volta sola
        K.fine_collegamento(db, stato, "cod", provider=p)
    assert K.scarica_banca(db, 1, p, ia=None)["nuovi"] == 0            # riletto: niente doppioni


# ------------------------------------------------------------------ Jarvis: strumenti, conferme, schermo
def test_strumenti_unici_e_registrati():
    nomi = [t["name"] for t in C.tools()]
    assert len(nomi) == len(set(nomi))
    for n in ("conto_economico", "banca", "margine_auto", "importa_estratto_conto", "categoria_movimento", "collega_movimento"):
        assert n in nomi and C.sezione(n) == "conti"
    assert "conti" in M.MODULI and "studio_conti.js" in M.script() and "collega_movimento" in C.conferme()
    assert "fatture" in nomi and "conti" in nomi                        # quelli che c'erano restano


def test_schermo_per_chi_mi_deve_soldi(db):
    novembre(db)
    out = CRM.fatture(db, 1, {"filtro": "da_incassare"})
    s = M.schermo("fatture", out)
    assert s["titolo"] == "Fatture" and s["grande"] == 1037 and s["apri"] == "fatture"
    assert {b["etichetta"] for b in s["barre"]} == {"Rossi Mario", "Ferrari Luca"}
    assert M.schermo("agenda", {"x": 1}) is None and M.schermo("fatture", {"errore": "x"}) is None


def test_jarvis_come_vado_e_collega_con_conferma(db, monkeypatch):
    novembre(db)
    K.importa(db, 1, CSV_INTESA.encode(), "m.csv", ia=None)
    user = {"id": 1, "role": "commerciante"}
    out = C.esegui(db, user, "conto_economico", {"periodo": "2026-11"})
    assert out["utile"] == -1370.81 and "schermo" in out
    o = C.esegui(db, user, "importa_estratto_conto", {})
    assert o["schermo"]["azioni"] == ["carica"]
    v = db.execute("SELECT id FROM studio_conti_movimenti WHERE descrizione='VERSAMENTO'").fetchone()["id"]
    p = C.prepara_azione(db, 1, "collega_movimento", {"movimento_id": v, "numero": "50/2026"})
    assert p["in_attesa_conferma"] and "alla fattura 50/2026 di Ferrari Luca e la segno incassata" in p["riassunto"]
    assert not db.execute("SELECT pagata FROM studio_fatture WHERE numero='50/2026'").fetchone()["pagata"]   # prima del sì: niente


def test_api_import_e_isolamento(db, monkeypatch):
    monkeypatch.setattr(K, "_oggi", lambda adesso=None: date(2026, 12, 12))      # l'estratto è di novembre 2026: «anno» è il 2026
    prima = (A.connect, A.richiede)

    def richiede(request, permesso):
        return {"id": int(request.headers.get("X-Chi", "1")), "role": "commerciante"}
    A.connect, A.richiede = (lambda: db), richiede
    try:
        c = TestClient(Starlette(routes=list(SA.ROTTE), exception_handlers={A.HTTPError: A.http_error}))
        r = c.post("/api/studio/conti/estratto?nome=m.csv", content=CSV_INTESA.encode())
        assert r.status_code == 200 and r.json()["nuovi"] == 12
        r = c.post("/api/studio/conti/estratto?nome=x.pdf", content=b"%PDF-1.4")
        assert r.status_code == 400 and "PDF" in r.json()["errore"]
        rr = c.get("/api/studio/conti/riepilogo?periodo=anno").json()
        assert rr["movimenti_periodo"] == 12 and rr["collegamento"]["attivo"] is False and "affitto" in rr["categorie"]
        mid = c.get("/api/studio/conti/movimenti?filtro=tutti").json()["movimenti"][0]["id"]
        assert c.post(f"/api/studio/conti/movimenti/{mid}/categoria", json={"categoria": "banca"}, headers={"X-Chi": "2"}).status_code == 400
        assert c.post(f"/api/studio/conti/movimenti/{mid}/categoria", json={"categoria": "banca"}).json()["ok"]
        assert c.get("/api/studio/conti/movimenti", headers={"X-Chi": "2"}).json()["trovati"] == 0
        r = c.get("/api/studio/conti/banca/ritorno?state=falso&code=x", follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/studio?vai=conti&conti=errore"
        assert c.get("/api/studio/conti/banca/ritorno?error=access_denied", follow_redirects=False).headers["location"] == "/studio?vai=conti&conti=annullato"
    finally:
        A.connect, A.richiede = prima


# ------------------------------------------------------------------ la pagina vera nel browser (Playwright)
def test_pagina_conti_nel_browser(db, monkeypatch):
    """La scheda Conti con il server vero (Postgres di prova): numero grande, nessuno scorrimento orizzontale sul
    telefono, categoria con un tocco, estratto conto caricato dal tasto, nessun errore JavaScript."""
    pw = pytest.importorskip("playwright.sync_api")
    import socket
    import threading
    import uvicorn
    monkeypatch.setattr(K, "_oggi", lambda adesso=None: date(2026, 12, 12))
    from starlette.routing import Mount
    from starlette.staticfiles import StaticFiles
    novembre(db)
    K.importa(db, 1, CSV_INTESA.encode(), "m.csv", ia=None)
    prima = (A.connect, A.richiede)
    A.connect, A.richiede = (lambda: db), (lambda request, permesso: {"id": 1, "role": "commerciante"})
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    porta = s.getsockname()[1]
    s.close()
    app = Starlette(routes=list(SA.ROTTE) + [Mount("/static", StaticFiles(directory=str(A.STATIC)))],
                    exception_handlers={A.HTTPError: A.http_error})
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=porta, log_level="error"))
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    errori = []
    try:
        for _ in range(100):
            if srv.started:
                break
            import time
            time.sleep(0.1)
        with pw.sync_playwright() as p:
            try:
                br = p.chromium.launch()
            except Exception as e:
                pytest.skip(f"Chromium non disponibile: {e}")
            ctx = br.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
            ctx.add_init_script("localStorage.setItem('scovo.token', JSON.stringify('x'));"
                                "localStorage.setItem('scovo.studio.tab', JSON.stringify('conti'));"
                                "localStorage.setItem('scovo.studio.periodo', JSON.stringify('anno'));"
                                "localStorage.setItem('scovo.studio.briefing', JSON.stringify(new Date().toISOString().slice(0,10)));"
                                # unione 12/12 (jarvis-presente): il riepilogo del mattino è ora la giornata detta e
                                # mostrata, con «Tocca ovunque per iniziare» e l'ascolto sempre acceso; qui si prova
                                # la scheda Conti: giornata già vista oggi e premi-e-parla (la riserva)
                                "localStorage.setItem('scovo.studio.ascolto', JSON.stringify('tocco'));"
                                "(d => localStorage.setItem('scovo.studio.giornata', JSON.stringify(d.getFullYear() + '-' + "
                                "String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'))))(new Date());")
            pg = ctx.new_page()
            pg.on("pageerror", lambda e: errori.append(str(e)))
            pg.goto(f"http://127.0.0.1:{porta}/studio")
            pg.wait_for_function("() => document.querySelector('#st-tabs [data-tab=conti]')", timeout=30000)
            pg.evaluate("() => document.querySelector('#st-tabs [data-tab=conti]').click()")          # 25/12: la pagina nuova si apre su Oggi
            pg.wait_for_selector(".co-grande", timeout=30000)
            assert pg.locator(".co-grande").first.inner_text().startswith(("−", "+"))
            assert pg.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0
            pg.locator("[data-co-filtro='tutti']").click()
            pg.wait_for_selector("select.co-cat", timeout=10000)
            mid = pg.locator("select.co-cat").first.get_attribute("data-co-cat")
            pg.locator("select.co-cat").first.select_option("banca")
            pg.wait_for_timeout(1500)
            assert db.execute("SELECT categoria_da FROM studio_conti_movimenti WHERE id=%s", (int(mid),)).fetchone()["categoria_da"] == "utente"
            pg.locator(".co-file").first.set_input_files(files=[{"name": "d.csv", "mimeType": "text/csv",
                                                                  "buffer": b"Data;Importo;Descrizione\n01/12/2026;-75,00;Pulizie\n"}])
            pg.wait_for_selector("#st-dlg[open]", timeout=15000)
            assert "1 movimenti nuovi" in pg.locator("#st-dlg").inner_text()
            br.close()
    finally:
        srv.should_exit = True
        t.join(timeout=10)
        A.connect, A.richiede = prima
    assert errori == []
