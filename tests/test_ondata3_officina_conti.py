"""Ondata 3, area "officina-conti" (12/12, WRC Auto): bug trovati e corretti in estratti conto, fatture (XML in uscita
e in lettura, arrotondamenti, note di credito, PA/esteri, righe a zero), officina e magazzino, CRM (doppioni), conti
(liquidità, conto economico con le note di credito).

Ogni test che porta "bug" nel nome riproduce un bug corretto nel codice (prima falliva). Prima i casi senza database,
poi con Postgres vero (tests/pg_vero; senza, si saltano): ogni test ha il suo salone (isolamento)."""
from __future__ import annotations

import io
import json
import random
import re
import zipfile
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

import pytest

from dealfinder.integrazioni import estratto_conto as E
from dealfinder.integrazioni import fattura_sdi as F
from dealfinder.integrazioni import fatturapa_lettura as L
from dealfinder.web import studio_conti as K
from dealfinder.web import studio_crm as CRM
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_officina as O

ROMA = D.ROMA
C2 = Decimal("0.01")
IMP = {"tariffa_oraria": 50, "aliquota_iva": 22, "ricarico_pct": 30}


def cf_valido(corpo15: str) -> str:
    s = 0
    for i, ch in enumerate(corpo15):
        s += F._CF_DISPARI[ch] if i % 2 == 0 else (int(ch) if ch.isdigit() else ord(ch) - 65)
    return corpo15 + chr(65 + s % 26)


def piva_valida(corpo10: str) -> str:
    s = 0
    for i, ch in enumerate(corpo10):
        n = int(ch)
        if i % 2:
            n *= 2
            n = n - 9 if n > 9 else n
        s += n
    return corpo10 + str((10 - s % 10) % 10)


CF_MARIO = cf_valido("RSSMRA80A01F205")
PIVA_SALONE = "12345678903"
PIVA_FORN = piva_valida("0765432109")
CEDENTE = {"denominazione": "WRC Auto srl", "piva": PIVA_SALONE, "regime_fiscale": "RF01", "indirizzo": "Via Milano",
           "civico": "10", "cap": "20099", "comune": "Sesto San Giovanni", "provincia": "MI"}
CESS = {"tipo": "privato", "nome": "Mario", "cognome": "Rossi", "codice_fiscale": CF_MARIO, "indirizzo": "Via Verdi 1",
        "cap": "20099", "comune": "Sesto", "provincia": "MI"}


def cent(x) -> Decimal:
    return Decimal(str(x)).quantize(C2, rounding=ROUND_HALF_UP)


# ================================================================== estratti conto: importi
@pytest.mark.parametrize("testo,atteso", [
    ("−12,50", -12.5),                 # bug: il meno di Excel/Numbers (U+2212) faceva sparire il movimento
    ("– 1.200,00", -1200.0),           # bug: trattino lungo
    ("1 234,56", 1234.56),             # bug: spazio stretto delle migliaia (U+202F)
    ("1 234,56", 1234.56),             # bug: spazio sottile
    ("12,50 CR", 12.5), ("12,50 DR", -12.5), ("12,50DB", -12.5), ("1.234,56 cr", 1234.56),
    ("-(12,50)", -12.5), ("(12,50)", -12.5), ("12,50-", -12.5), ("+5", 5.0), ("€ -0,01", -0.01),
    ("1'234.50", 1234.5), ("1.234.567,89", 1234567.89), ("1,234,567.89", 1234567.89),
    ("CR", None), ("abc", None), ("", None), ("--", None), ("1e999", None), ("nan", None),
])
def test_importo_estratto(testo, atteso):
    assert E.importo(testo) == atteso


# ================================================================== estratti conto: date
@pytest.mark.parametrize("testo,atteso", [
    ("12 dic 2026", date(2026, 12, 12)), ("31-dic-26", date(2026, 12, 31)), ("1 Dicembre 2026", date(2026, 12, 1)),
    ("05-Sep-2026", date(2026, 9, 5)), ("3 mag. 2026", date(2026, 5, 3)), ("2026/12/31", date(2026, 12, 31)),
    ("2026.01.02", date(2026, 1, 2)), ("31/12/2026 23:59", date(2026, 12, 31)), ("2026-02-30", None),
    ("31 feb 2026", None), ("marzo", None), ("311226", date(2026, 12, 31)), (46022, date(2025, 12, 31)),
])
def test_date_delle_banche(testo, atteso):
    assert E.data(testo) == atteso


# ================================================================== estratti conto: file strani
def _movs(b: bytes, nome: str = ""):
    return [(m["data"], m["importo"]) for m in E.leggi(b, nome)["movimenti"]]


def test_bug_csv_punto_e_virgola_con_descrizione_piena_di_virgole():
    t = ("Data;Descrizione;Importo\n"
         "01/12/2026;Bonifico da Rossi, Bianchi, Verdi, Neri, Gialli, saldo, fattura, 12, 13;100,00\n"
         "02/12/2026;Pos bar;-5,00\n").encode()
    assert _movs(t) == [(date(2026, 12, 1), 100.0), (date(2026, 12, 2), -5.0)]


@pytest.mark.parametrize("codifica", ["utf-16", "utf-16-le", "utf-16-be"])
def test_bug_csv_utf16_di_excel(codifica):
    t = "Data\tDescrizione\tImporto\n01/12/2026\tCaffè bar\t-1,50\n02/12/2026\tBonifico\t1.000,00\n".encode(codifica)
    r = E.leggi(t, "movimenti.txt")
    assert [(m["data"], m["importo"]) for m in r["movimenti"]] == [(date(2026, 12, 1), -1.5), (date(2026, 12, 2), 1000.0)]
    assert r["movimenti"][0]["descrizione"] == "Caffè bar"


@pytest.mark.parametrize("dare,avere", [("D", "A"), ("D", "C"), ("-", "+"), ("Dare", "Avere"), ("Addebito", "Accredito"),
                                        ("DR", "CR")])
def test_bug_colonna_segno(dare, avere):
    t = (f"Data;Descrizione;Importo;Segno\n01/12/2026;Affitto;800,00;{dare}\n02/12/2026;Bonifico Rossi;1.200,00;{avere}\n"
         ).encode()
    assert _movs(t) == [(date(2026, 12, 1), -800.0), (date(2026, 12, 2), 1200.0)]


def test_colonna_segno_sconosciuto_lascia_il_segno_dell_importo():
    t = b"Data;Descrizione;Importo;Segno\n01/12/2026;Affitto;-800,00;boh\n"
    assert _movs(t) == [(date(2026, 12, 1), -800.0)]


def test_bug_export_inglese_ad_inizio_mese():
    t = b"Date,Description,Amount\n12/01/2026,Rent,-800.00\n12/02/2026,Sale,\"1,200.50\"\n"
    assert _movs(t) == [(date(2026, 12, 1), -800.0), (date(2026, 12, 2), 1200.5)]


def test_export_inglese_con_giorno_oltre_12_resta_mese_giorno():
    t = b"Date,Description,Amount\n12/13/2026,Rent,-800.00\n"
    assert _movs(t) == [(date(2026, 12, 13), -800.0)]


def test_csv_italiano_ambiguo_resta_giorno_mese():
    t = b"Data;Descrizione;Importo\n12/01/2026;Affitto;-800,00\n"
    assert _movs(t) == [(date(2026, 1, 12), -800.0)]


def test_bug_meno_tipografico_in_un_csv():
    t = "Data;Descrizione;Importo\n01/12/2026;Pos;−1,50\n01/12/2026;Pos;−2,50\n".encode()
    assert _movs(t) == [(date(2026, 12, 1), -1.5), (date(2026, 12, 1), -2.5)]


def test_bug_date_con_il_nome_del_mese():
    t = b"Data;Descrizione;Importo\n12 dic 2026;Pos;-1,50\n13 dic 2026;Bonifico;10,00\n"
    assert _movs(t) == [(date(2026, 12, 12), -1.5), (date(2026, 12, 13), 10.0)]


def test_righe_vuote_crlf_intestazioni_e_totali():
    t = (b"\r\n\r\nEstratto conto\r\nIntestatario;WRC AUTO SRL\r\n\r\nData;Descrizione;Importo\r\n\r\n"
         b"01/12/2026;Affitto;-800,00\r\n;;\r\n;;;;;\r\nTotale;;-800,00\r\nSaldo finale;;9.200,00\r\n")
    assert _movs(t) == [(date(2026, 12, 1), -800.0)]


def test_movimenti_uguali_nello_stesso_giorno_restano_due():
    t = b"Data;Descrizione;Importo\n01/12/2026;Caffe;-1,20\n01/12/2026;Caffe;-1,20\n"
    assert _movs(t) == [(date(2026, 12, 1), -1.2), (date(2026, 12, 1), -1.2)]


def test_importi_zero_e_date_rotte_saltati():
    t = b"Data;Descrizione;Importo\n01/12/2026;Storno;0,00\n32/13/2026;Boh;5,00\n02/12/2026;Ok;5,00\n"
    assert _movs(t) == [(date(2026, 12, 2), 5.0)]


def test_campo_tra_virgolette_su_piu_righe():
    t = b'Data;Descrizione;Importo\n01/12/2026;"Bonifico da Rossi\nsaldo fattura 45";427,00\n'
    r = E.leggi(t)
    assert r["movimenti"][0]["importo"] == 427.0 and "saldo fattura 45" in r["movimenti"][0]["descrizione"]


def test_dare_avere_con_valori_gia_negativi():
    t = b"Data;Descrizione;Dare;Avere\n01/12/2026;Affitto;-800,00;\n02/12/2026;Incasso;;1.000,00\n"
    assert _movs(t) == [(date(2026, 12, 1), -800.0), (date(2026, 12, 2), 1000.0)]


def test_saldo_dall_ultima_data_anche_se_il_file_e_al_contrario():
    t = b"Data;Descrizione;Importo;Saldo\n03/12/2026;C;-10,00;980,00\n02/12/2026;B;-10,00;990,00\n01/12/2026;A;-10,00;1.000,00\n"
    r = E.leggi(t)
    assert r["saldo"] == 980.0 and r["saldo_il"] == date(2026, 12, 3)


def test_cp1252_con_euro():
    t = "Data;Descrizione;Importo\n01/12/2026;Caffè € bar;-1,50\n".encode("cp1252")
    assert E.leggi(t)["movimenti"][0]["descrizione"] == "Caffè € bar"


def _xlsx(righe: list[list]) -> bytes:
    def cella(rif, v):
        if isinstance(v, (int, float)):
            return f'<c r="{rif}"><v>{v}</v></c>'
        return f'<c r="{rif}" t="inlineStr"><is><t>{v}</t></is></c>'
    rows = []
    for i, r in enumerate(righe, 1):
        rows.append(f'<row r="{i}">' + "".join(cella(f"{chr(65 + j)}{i}", v) for j, v in enumerate(r) if v is not None) + "</row>")
    foglio = ('<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
              "<sheetData>" + "".join(rows) + "</sheetData></worksheet>")
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", foglio)
    return b.getvalue()


def test_xlsx_date_seriali_e_numeri_negativi_e_celle_saltate():
    x = _xlsx([["Movimenti"], [], ["Data", "Descrizione", None, "Importo"],
               [46357, "Affitto", None, -800.5], [46358, "Incasso", None, 1200]])
    assert _movs(x) == [(date(2026, 12, 1), -800.5), (date(2026, 12, 2), 1200.0)]


CAMT_STORNO = """<?xml version="1.0"?><Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.053.001.08"><BkToCstmrStmt><Stmt>
<Acct><Id><IBAN>IT60X0542811101000000123456</IBAN></Id></Acct>
<Ntry><Amt Ccy="EUR">89.90</Amt><CdtDbtInd>DBIT</CdtDbtInd><Sts><Cd>BOOK</Cd></Sts><BookgDt><Dt>2026-12-01</Dt></BookgDt>
<AddtlNtryInf>SDD ENEL ENERGIA</AddtlNtryInf></Ntry>
<Ntry><Amt Ccy="EUR">89.90</Amt><CdtDbtInd>CRDT</CdtDbtInd><RvslInd>true</RvslInd><Sts><Cd>BOOK</Cd></Sts>
<BookgDt><Dt>2026-12-03</Dt></BookgDt><AddtlNtryInf>STORNO SDD ENEL ENERGIA</AddtlNtryInf></Ntry>
</Stmt></BkToCstmrStmt></Document>"""


def test_bug_camt_storno_di_un_addebito_e_un_entrata():
    # ISO 20022: CdtDbtInd è il verso del movimento; RvslInd dice solo che è uno storno. Prima si girava il segno e
    # lo storno dell'addebito diventava un'altra uscita (-179,80 invece di 0)
    r = E.leggi(CAMT_STORNO.encode())
    assert [m["importo"] for m in r["movimenti"]] == [-89.9, 89.9]
    assert sum(m["importo"] for m in r["movimenti"]) == 0


@pytest.mark.parametrize("contenuto,frase", [
    (b"", "vuoto"), (b"%PDF-1.7 ...", "PDF"), (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 50, ".xls"),
    (b"<html><body>ciao</body></html>", "CAMT"), (b"Data;Descrizione;Importo\n", "movimenti"),
    (b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><Document><BkToCstmrStmt><Stmt>&a;</Stmt></BkToCstmrStmt></Document>', "non accettato"),
])
def test_file_che_non_si_leggono_danno_una_frase(contenuto, frase):
    with pytest.raises(E.ErroreFile) as e:
        E.leggi(contenuto, "x")
    assert frase in str(e.value)


# ================================================================== fattura in uscita: arrotondamenti al centesimo
def _xml_scheda(righe, aliquota=22):
    """Come fattura_lavoro: una linea per riga, importo arrotondato al centesimo, IVA sul totale."""
    doc = {"numero": "1", "data": "2026-12-14", "anno": 2026, "regime": "ordinaria", "aliquota": aliquota, "importi_netti": True,
           "righe": [{"descrizione": r["descrizione"], "importo": float(cent(Decimal(str(r["quantita"])) * Decimal(str(r["prezzo_unit"]))))}
                     for r in righe]}
    return F.genera_xml(CEDENTE, CESS, doc)[0]


def _riga(desc, q, p, tipo="altro", costo=None):
    return {"id": None, "tipo": tipo, "descrizione": desc, "quantita": q, "prezzo_unit": p, "costo_unit": costo, "stato": "ok"}


def test_bug_scheda_e_fattura_dicono_lo_stesso_totale_con_quantita_decimali():
    righe = [_riga("Manodopera", 1.5, 33.33, "manodopera"), _riga("Manodopera bis", 1.5, 33.33, "manodopera")]
    t = D.calcola_totali(righe, 0, IMP)
    f = F.leggi(_xml_scheda(righe))
    # prima: scheda 99,99 + 22,00 = 121,99, fattura 50,00 + 50,00 = 100,00 + 22,00 = 122,00
    assert t["imponibile"] == 100.0 and t["totale"] == 122.0 and Decimal(f["totale"]) == Decimal("122.00")


@pytest.mark.parametrize("seme", range(12))
def test_scheda_uguale_alla_fattura_xml_su_righe_a_caso(seme):
    rnd = random.Random(seme)
    righe = [_riga(f"Riga {i}", round(rnd.choice([1, 2, 0.5, 1.25, 1.5, 0.33, 2.75, 3]) * rnd.choice([1, 1, 2]), 2),
                   round(rnd.uniform(0.01, 400), 2), rnd.choice(["ricambio", "manodopera", "altro"]),
                   round(rnd.uniform(0.01, 200), 2)) for i in range(rnd.randint(1, 25))]
    al = rnd.choice([22, 10, 4, 5])
    t = D.calcola_totali(righe, rnd.choice([0, 0, 1.37, 2.5]), {**IMP, "aliquota_iva": al})
    xml = _xml_scheda(t["righe"], al)
    assert F.valida_struttura(xml) == []
    imp_xml = Decimal(re.search(r"<ImponibileImporto>([-0-9.]+)<", xml).group(1))
    iva_xml = Decimal(re.search(r"<Imposta>([-0-9.]+)<", xml).group(1))
    tot_xml = Decimal(re.search(r"<ImportoTotaleDocumento>([-0-9.]+)<", xml).group(1))
    assert (cent(t["imponibile"]), cent(t["iva"]), cent(t["totale"])) == (imp_xml, iva_xml, tot_xml)
    assert cent(t["margine_officina"]) == cent(t["imponibile"]) - cent(t["costo_ricambi"])
    assert D.totali_fattura_xml(xml) == {"imponibile": float(imp_xml), "iva": float(iva_xml), "totale": float(tot_xml),
                                         "aliquota_iva": float(al)}


def test_riga_di_sconto_negativa_e_riga_a_zero_nell_xml():
    righe = [_riga("Tagliando", 1, 200), _riga("Sconto fedeltà", 1, -20), _riga("Controllo luci (omaggio)", 1, 0)]
    t = D.calcola_totali(righe, 0, IMP)
    xml = _xml_scheda(righe)
    assert F.valida_struttura(xml) == [] and t["imponibile"] == 180.0 and t["iva"] == 39.6
    assert "<PrezzoTotale>-20.00</PrezzoTotale>" in xml and "<PrezzoTotale>0.00</PrezzoTotale>" in xml


def test_iva_sul_totale_non_riga_per_riga():
    # 3 righe da 0,05: IVA riga per riga 0,01 x 3 = 0,03, sul totale 0,15 x 22% = 0,03 (arrotondamento commerciale)
    righe = [_riga(f"Vite {i}", 1, 0.05) for i in range(3)]
    t = D.calcola_totali(righe, 0, IMP)
    assert t["imponibile"] == 0.15 and t["iva"] == 0.03 and t["totale"] == 0.18


def test_manodopera_dalle_ore_con_tariffa():
    t = D.calcola_totali([], 1.37, IMP)
    assert t["righe"][0]["da_ore"] and t["imponibile"] == 68.5 and t["totale"] == 83.57


@pytest.mark.parametrize("lordo,imponibile,imposta", [(122, "100.00", "22.00"), (100, "81.97", "18.03"),
                                                       (0.01, "0.01", "0.00"), (15000, "12295.08", "2704.92")])
def test_scorporo_iva(lordo, imponibile, imposta):
    i, t = F.scorpora(lordo)
    assert (str(i), str(t)) == (imponibile, imposta) and i + t == Decimal(str(lordo)).quantize(C2)


def test_regime_del_margine_senza_iva_esposta():
    xml, _ = F.genera_xml(CEDENTE, CESS, {"numero": "9", "data": "2026-12-14", "regime": "margine",
                                          "righe": [{"descrizione": "Fiat Panda 2019 targa GG123HH", "importo": 8500}]})
    assert F.valida_struttura(xml) == []
    assert "<Natura>N5</Natura>" in xml and "<Imposta>0.00</Imposta>" in xml and "<ImportoTotaleDocumento>8500.00<" in xml
    assert "RiferimentoNormativo" in xml and "art. 36" in xml


def test_ordinaria_auto_iva_inclusa_scorporata():
    xml, _ = F.genera_xml(CEDENTE, CESS, {"numero": "9", "data": "2026-12-14", "regime": "ordinaria",
                                          "righe": [{"descrizione": "Golf", "importo": 15000}]})
    assert F.valida_struttura(xml) == [] and "<ImponibileImporto>12295.08<" in xml and "<Imposta>2704.92<" in xml


@pytest.mark.parametrize("cod,pec,atteso_cod,ha_pec", [("ABC1234", None, "ABC1234", False), ("", "a@pec.it", "0000000", True),
                                                       ("0000000", "a@pec.it", "0000000", False), ("abc 12-34", None, "ABC1234", False)])
def test_codice_destinatario_e_pec_azienda(cod, pec, atteso_cod, ha_pec):
    cess = {"tipo": "azienda", "denominazione": "Rossi srl", "piva": "01234567897", "indirizzo": "Via X", "cap": "20100",
            "comune": "Milano", "provincia": "MI", "codice_destinatario": cod, "pec": pec}
    xml, _ = F.genera_xml(CEDENTE, cess, {"numero": "1", "data": "2026-12-14", "regime": "ordinaria", "aliquota": 22,
                                          "importi_netti": True, "righe": [{"descrizione": "x", "importo": 10}]})
    assert f"<CodiceDestinatario>{atteso_cod}</CodiceDestinatario>" in xml and ("PECDestinatario" in xml) == ha_pec
    assert F.valida_struttura(xml) == []


def test_testi_fuori_latin1_ripuliti():
    xml, _ = F.genera_xml(CEDENTE, {**CESS, "indirizzo": "Via “Verdi” – 1 🚗"},
                          {"numero": "1", "data": "2026-12-14", "regime": "ordinaria", "aliquota": 22, "importi_netti": True,
                           "righe": [{"descrizione": "Olio 5W30 € 12 — ok…", "importo": 10}]})
    assert F.valida_struttura(xml) == [] and "EUR 12 - ok..." in xml and '"Verdi" - 1' in xml


def test_progressivo_diverso_per_ogni_numero_e_anno():
    visti = {F.progressivo(a, n) for a in (2026, 2027) for n in range(1, 2000)}
    assert len(visti) == 2 * 1999 and all(len(x) == 5 for x in visti)


@pytest.mark.parametrize("piva,ok", [("12345678903", True), ("IT12345678903", True), ("12345678901", False),
                                     ("00000000000", False), ("1234567890", False), ("DE123456789", False)])
def test_partita_iva(piva, ok):
    assert F.partita_iva_valida(piva) == ok


# ================================================================== clienti per cui la fattura FPR12 sarebbe sbagliata
@pytest.mark.parametrize("cliente,parola", [
    ({"codice_destinatario": "UFE1A2"}, "Pubblica Amministrazione"),          # bug: usciva una FPR12 "0000000"
    ({"piva": "DE123456789"}, "estero"), ({"piva": "FR 12345678901"}, "estero"),
    ({"codice_destinatario": "XXXXXXX"}, "estero"), ({"provincia": "EE"}, "estero"),
])
def test_bug_pa_ed_esteri_fermati_con_una_frase(cliente, parola):
    assert parola in (D.cliente_fuori_fattura({"nome": "X", **cliente}) or "")


@pytest.mark.parametrize("cliente", [{"piva": "IT12345678903"}, {"piva": "12345678903", "codice_destinatario": "ABC1234"},
                                     {"codice_fiscale": CF_MARIO, "provincia": "MI"}, None])
def test_clienti_italiani_vanno_bene(cliente):
    assert D.cliente_fuori_fattura(cliente) is None


def test_righe_senza_prezzo():
    righe = [_riga("Filtro", 1, 0, "ricambio"), _riga("Omaggio", 1, 0, "altro"), _riga("Olio", 1, 12, "ricambio")]
    assert D.righe_senza_prezzo(righe) == ["Filtro"]


@pytest.mark.parametrize("a,b,ok", [("Rossi M.", "Mario Rossi", True), ("giulia", "Giulia Bianchi", True),
                                     ("mario.rossi", "Mario Rossi", True), ("Lucia Rossi", "Mario Rossi", False),
                                     ("", "Mario Rossi", True), ("Àngela Nicolò", "angela nicolo", True)])
def test_nomi_compatibili(a, b, ok):
    assert D._nomi_compatibili(a, b) == ok


# ================================================================== fatture ricevute: lettura
def _xml_forn(tipo="TD01", righe=(("Pastiglie", "100.00"),), negativa=False, dichiarazione=True, enc="UTF-8"):
    ced = {"denominazione": "Ricambi Nord srl", "piva": PIVA_FORN, "regime_fiscale": "RF01", "indirizzo": "Via Po 1",
           "cap": "20100", "comune": "Milano", "provincia": "MI"}
    cess = {"tipo": "azienda", "denominazione": "WRC Auto srl", "piva": PIVA_SALONE, "indirizzo": "Via Milano", "cap": "20099",
            "comune": "Sesto San Giovanni", "provincia": "MI", "codice_destinatario": "ABC1234"}
    doc = {"numero": "R-77", "data": "2026-12-05", "regime": "ordinaria", "aliquota": 22, "importi_netti": True,
           "righe": [{"descrizione": d, "importo": i} for d, i in righe], "pagamento": "bonifico", "tipo_documento": tipo,
           "fatture_collegate": [{"numero": "R-70", "data": "2026-11-30"}] if tipo == "TD04" else None}
    xml = F.genera_xml(ced, cess, doc)[0]
    if negativa:
        xml = re.sub(r"<(PrezzoUnitario|PrezzoTotale|ImponibileImporto|Imposta|ImportoTotaleDocumento|ImportoPagamento)>([0-9.]+)<",
                     r"<\1>-\2<", xml)
    if not dichiarazione:
        xml = re.sub(r"^<\?xml[^>]*\?>\s*", "", xml)
    elif enc != "UTF-8":
        xml = xml.replace('encoding="UTF-8"', f'encoding="{enc}"')
    return xml


@pytest.mark.parametrize("enc", ["ISO-8859-1", "windows-1252"])
def test_fattura_ricevuta_latin1_dichiarata(enc):
    x = _xml_forn(righe=(("Olio per cambio – caffè", "10.00"),), enc=enc).encode("cp1252")
    assert L.leggi_fattura(x)["documenti"][0]["righe"][0]["descrizione"] == "Olio per cambio - caffè"


def test_bug_fattura_ricevuta_latin1_senza_dichiarazione():
    x = _xml_forn(righe=(("Società filtri caffè", "10.00"),), dichiarazione=False).encode("cp1252")
    d = L.leggi_fattura(x)["documenti"][0]
    assert d["righe"][0]["descrizione"] == "Società filtri caffè" and d["totale"] == 12.2


def test_xml_rovinato_resta_un_errore_chiaro():
    with pytest.raises(L.ErroreFattura) as e:
        L.leggi_fattura(b"<FatturaElettronica><FatturaElettronicaHeader>")
    assert "rovinato" in str(e.value)


@pytest.mark.parametrize("negativa", [False, True])
def test_bug_nota_di_credito_ricevuta_sempre_negativa(negativa):
    d = L.leggi_fattura(_xml_forn("TD04", negativa=negativa))["documenti"][0]
    campi = CRM._campi_da_documento(d, {"nome": "Ricambi Nord srl", "piva": PIVA_FORN}, "ricevuta", "xml")
    # prima, con gli importi già negativi nell'XML, segno x segno = una nota di credito POSITIVA (un debito in più)
    assert (campi["imponibile"], campi["iva"], campi["totale"], campi["netto"], campi["residuo"]) == (-100.0, -22.0, -122.0, -122.0, -122.0)


def test_fattura_ricevuta_normale_positiva():
    d = L.leggi_fattura(_xml_forn())["documenti"][0]
    campi = CRM._campi_da_documento(d, {"nome": "Ricambi Nord srl", "piva": PIVA_FORN}, "ricevuta", "xml")
    assert (campi["imponibile"], campi["iva"], campi["totale"], campi["residuo"]) == (100.0, 22.0, 122.0, 122.0)


# ================================================================== con Postgres vero
_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("ondata3_officina_conti")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, role TEXT, active BOOLEAN DEFAULT true, "
                       "permessi TEXT[] DEFAULT '{studio}')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)
        _PG["db"] = db
    return _PG["db"]


@pytest.fixture
def db(monkeypatch):
    d = _db()
    if d is None:
        pytest.skip("Postgres vero non disponibile")
    for v in ("FATTURA_API_KEY", "ENABLEBANKING_APP_ID", "ENABLEBANKING_PRIVATE_KEY", K.SALONE_BANCA_ENV):
        monkeypatch.delenv(v, raising=False)
    return d


@pytest.fixture
def orologio(monkeypatch):
    stato = {"t": datetime(2026, 12, 14, 10, 0, tzinfo=ROMA)}
    monkeypatch.setattr(D, "ora", lambda: stato["t"])
    return stato


def salone(db, fiscale=True, nome="WRC Auto") -> int:
    did = db.execute("INSERT INTO dealers (name) VALUES (%s) RETURNING id", (nome,)).fetchone()["id"]
    D.salva_impostazioni(db, did, {"operatori": ["Luca", "Marco"], "tariffa_oraria": 50, "aliquota_iva": 22, "ricarico_pct": 30,
                                   "fornitori": [{"nome": "Ricambi Nord", "email": "ordini@rn.example"}]})
    if fiscale:
        db.execute("INSERT INTO gestionale_pratica_saloni (dealer_id, ragione_sociale, piva, indirizzo, civico, cap, comune, provincia) "
                   "VALUES (%s, 'WRC Auto srl', %s, 'Via Milano', '10', '20099', 'Sesto San Giovanni', 'MI')", (did, PIVA_SALONE))
    return did


def cliente_fatt(db, did, nome="Mario Rossi", tel="3331234567", **extra) -> dict:
    c = D.cliente(db, did, nome, tel)
    D.salva_cliente(db, did, {"id": c["id"], "codice_fiscale": CF_MARIO, "indirizzo": "Via Verdi 1", "cap": "20099",
                              "comune": "Sesto San Giovanni", "provincia": "MI", **extra})
    return c


def scheda(db, did, righe, nome="Mario Rossi", tel="3331234567", targa=None) -> dict:
    targa = targa or "FT" + str(random.randint(100, 999)) + "XY"
    l = D.apri_lavoro(db, did, {"descrizione": "Tagliando", "cliente": nome, "telefono": tel, "targa": targa})
    for desc, q, p, tipo in righe:
        D.aggiungi_riga(db, did, {"_id": l["id"], "descrizione": desc, "quantita": q, "prezzo": p, "tipo": tipo,
                                  "da_ordinare": False})
    return l


def xml_di(db, did, lid) -> str:
    return D.fattura_xml(db, did, lid)[0]


def test_bug_fattura_scheda_crm_stesso_totale_al_centesimo(db, orologio):
    did = salone(db)
    cliente_fatt(db, did)
    l = scheda(db, did, [("Manodopera", 1.5, 33.33, "manodopera"), ("Diagnosi", 1.5, 33.33, "altro"), ("Viti", 3, 0.335, "altro")])
    f = D.fattura_lavoro(db, did, {"_id": l["id"]})
    assert f["ok"], f
    xml = xml_di(db, did, l["id"])
    tot_xml = Decimal(re.search(r"<ImportoTotaleDocumento>([-0-9.]+)<", xml).group(1))
    assert cent(f["totale"]) == tot_xml == cent(D.totali(db, did, l["id"])["totale"])
    CRM.allinea(db, did)
    crm = db.execute("SELECT totale, imponibile, iva FROM studio_fatture WHERE dealer_id=%s AND lavoro_id=%s", (did, l["id"])).fetchone()
    assert cent(crm["totale"]) == tot_xml
    assert cent(D.fatture(db, did, {"periodo": "mese"})["totale_emesse"]) == tot_xml


@pytest.mark.parametrize("cambio", [{"tariffa_oraria": 80}, {"aliquota_iva": 10}, {"ricarico_pct": 90}])
def test_bug_fattura_emessa_non_cambia_con_le_impostazioni(db, orologio, cambio):
    did = salone(db)
    cliente_fatt(db, did)
    l = scheda(db, did, [("Pastiglie", 1, 80, "altro")])
    db.execute("INSERT INTO studio_ore (lavoro_id, dealer_id, operatore, inizio, fine) VALUES (%s, %s, 'Luca', %s, %s)",
               (l["id"], did, "2026-12-14 08:30+01", "2026-12-14 10:00+01"))
    f = D.fattura_lavoro(db, did, {"_id": l["id"]})
    assert f["ok"] and f["totale"] == round((80 + 75) * 1.22, 2)
    D.salva_impostazioni(db, did, cambio)
    assert D.totali(db, did, l["id"])["totale"] == f["totale"]
    assert D.fatture(db, did, {"periodo": "mese"})["totale_emesse"] == f["totale"]
    c = D.conti(db, did, {"periodo": "mese"})
    assert c["officina_imponibile"] == 155.0


def test_bug_cliente_pa_non_fatturato(db, orologio):
    did = salone(db)
    cliente_fatt(db, did, codice_destinatario="UFE1A2")
    l = scheda(db, did, [("Tagliando", 1, 100, "altro")])
    f = D.fattura_lavoro(db, did, {"_id": l["id"]})
    assert not f["ok"] and "Pubblica Amministrazione" in f["motivo"]
    # nessun numero consumato: la prossima fattura resta la 1
    assert not db.execute("SELECT 1 FROM gestionale_pratica_numeri WHERE dealer_id=%s", (did,)).fetchone()


def test_bug_cliente_estero_frase_chiara_non_piva_sbagliata(db, orologio):
    did = salone(db)
    c = D.cliente(db, did, "Hans Müller GmbH", "+49301234567")
    D.salva_cliente(db, did, {"id": c["id"], "piva": "DE123456789", "indirizzo": "Hauptstr. 1", "cap": "10115",
                              "comune": "Berlin", "provincia": "EE"})
    l = scheda(db, did, [("Tagliando", 1, 100, "altro")], nome="Hans Müller GmbH", tel="+49301234567")
    f = D.fattura_lavoro(db, did, {"_id": l["id"]})
    assert not f["ok"] and "estero" in f["motivo"] and "partita IVA" not in f["motivo"]


def test_bug_ricambio_a_zero_non_regalato_senza_dirlo(db, orologio):
    did = salone(db)
    cliente_fatt(db, did)
    l = scheda(db, did, [("Tagliando", 1, 100, "altro")])
    D.aggiungi_riga(db, did, {"_id": l["id"], "descrizione": "Filtro aria strano", "tipo": "ricambio", "da_ordinare": False})
    f = D.fattura_lavoro(db, did, {"_id": l["id"]})
    assert not f["ok"] and "Filtro aria strano" in f["motivo"]
    f = D.fattura_lavoro(db, did, {"_id": l["id"], "righe_a_zero": True})
    assert f["ok"] and f["totale"] == 122.0


def test_assistente_chiede_prima_del_si_per_i_ricambi_a_zero(db, orologio):
    from dealfinder.web import studio_cervello as C
    did = salone(db)
    cliente_fatt(db, did)
    l = scheda(db, did, [("Tagliando", 1, 100, "altro")])
    D.aggiungi_riga(db, did, {"_id": l["id"], "descrizione": "Guarnizione", "tipo": "ricambio", "da_ordinare": False})
    az = C.prepara_azione(db, did, "fattura_lavoro", {"lavoro_id": l["numero"]})
    assert "Guarnizione" in az.get("errore", "") and not az.get("azione_id")
    az = C.prepara_azione(db, did, "fattura_lavoro", {"lavoro_id": l["numero"], "righe_a_zero": True})
    assert az.get("azione_id")


def test_sconto_piu_grande_del_lavoro_frase_chiara(db, orologio):
    did = salone(db)
    cliente_fatt(db, did)
    l = scheda(db, did, [("Tagliando", 1, 100, "altro"), ("Sconto", 1, -150, "altro")])
    f = D.fattura_lavoro(db, did, {"_id": l["id"]})
    assert not f["ok"] and "sconti" in f["motivo"]


def test_fattura_con_sconto_valida(db, orologio):
    did = salone(db)
    cliente_fatt(db, did)
    l = scheda(db, did, [("Tagliando", 1, 200, "altro"), ("Sconto cliente fedele", 1, -20, "altro")])
    f = D.fattura_lavoro(db, did, {"_id": l["id"]})
    assert f["ok"] and f["totale"] == 219.6 and F.valida_struttura(xml_di(db, did, l["id"])) == []


def _nc(db, did, orologio, pagata: bool):
    cliente_fatt(db, did)
    l = scheda(db, did, [("Tagliando", 1, 250, "altro")])
    assert D.fattura_lavoro(db, did, {"_id": l["id"]})["ok"]
    if pagata:
        D.cambia_stato_lavoro(db, did, {"_id": l["id"], "pagato": "si"})
    CRM.allinea(db, did)
    nc = O.nota_di_credito(db, did, {"_id": l["id"], "_adesso": orologio["t"]})
    assert nc["ok"]
    CRM.allinea(db, did)
    return l


def test_bug_nota_di_credito_entra_nelle_fatture_e_compensa(db, orologio):
    did = salone(db)
    l = _nc(db, did, orologio, pagata=False)
    righe = {r["tipo_documento"]: r for r in db.execute("SELECT * FROM studio_fatture WHERE dealer_id=%s", (did,)).fetchall()}
    assert set(righe) == {"TD01", "TD04"}
    assert float(righe["TD04"]["totale"]) == -305.0 and float(righe["TD04"]["iva"]) == -55.0
    assert righe["TD01"]["pagata"] and righe["TD04"]["pagata"] and float(righe["TD01"]["residuo"]) == 0
    # niente solleciti, niente "da incassare", IVA delle vendite a zero
    orologio["t"] += timedelta(days=60)
    assert not CRM.sollecito(db, did, {})["ok"]
    assert CRM.fatture(db, did, {})["da_incassare"] == 0
    assert D.fatture(db, did, {"periodo": "anno"})["non_pagate"] == []
    iva = K._iva(db, did, date(2026, 12, 1), date(2026, 12, 31), [])
    assert iva["vendite"] == 0 and iva["da_versare"] == 0
    # una seconda passata non la rimette
    CRM.allinea(db, did)
    assert db.execute("SELECT count(*) AS n FROM studio_fatture WHERE dealer_id=%s", (did,)).fetchone()["n"] == 2


def test_bug_nota_di_credito_di_fattura_pagata_soldi_da_rendere(db, orologio):
    did = salone(db)
    _nc(db, did, orologio, pagata=True)
    nc = db.execute("SELECT * FROM studio_fatture WHERE dealer_id=%s AND tipo_documento='TD04'", (did,)).fetchone()
    assert not nc["pagata"] and float(nc["residuo"]) == -305.0
    liq = K.liquidita(db, did, date(2026, 12, 20), {"totale": 1000.0, "conti": [], "noto": True})
    # prima abs(): la nota di credito era un incasso di 305 in arrivo
    assert liq["previsioni"][0]["incassi"] == -305.0 and liq["previsioni"][0]["saldo"] == 695.0
    assert liq["n_incassi_scaduti"] == 0


def test_bug_officina_del_mese_toglie_la_nota_di_credito(db, orologio):
    did = salone(db)
    l = _nc(db, did, orologio, pagata=False)
    c = D.conti(db, did, {"periodo": "mese"})
    assert c["officina_imponibile"] == 0 and c["officina_margine"] == 0
    # e annullata dopo la nota: la fattura resta nel suo periodo, la nota nel suo (qui lo stesso mese: zero)
    arg, _ = O.prepara_annulla(db, did, {"_id": l["id"]})
    assert O.annulla_scheda(db, did, arg)["ok"]
    assert K._officina(db, did, date(2026, 12, 1), date(2026, 12, 31))["ricavi"] == 0


def test_nota_di_credito_nel_mese_dopo(db, orologio):
    did = salone(db)
    orologio["t"] = datetime(2026, 11, 28, 10, 0, tzinfo=ROMA)
    cliente_fatt(db, did)
    l = scheda(db, did, [("Tagliando", 1, 250, "altro")])
    assert D.fattura_lavoro(db, did, {"_id": l["id"]})["ok"]
    assert O.nota_di_credito(db, did, {"_id": l["id"], "_adesso": datetime(2026, 12, 2, 9, 0, tzinfo=ROMA)})["ok"]
    nov = K._officina(db, did, date(2026, 11, 1), date(2026, 11, 30))
    dic = K._officina(db, did, date(2026, 12, 1), date(2026, 12, 31))
    assert (nov["ricavi"], dic["ricavi"], dic["note_credito"]) == (250.0, -250.0, 1)
    CRM.allinea(db, did)
    assert K._iva(db, did, date(2026, 11, 1), date(2026, 11, 30), [])["vendite"] == 55.0
    assert K._iva(db, did, date(2026, 12, 1), date(2026, 12, 31), [])["vendite"] == -55.0


# ------------------------------------------------------------------ magazzino
def test_bug_riga_arrivata_in_parte_e_tolta_torna_sullo_scaffale(db, orologio):
    did = salone(db)
    l = scheda(db, did, [])
    D.aggiungi_riga(db, did, {"_id": l["id"], "descrizione": "Dischi freno", "codice": "DF-1", "quantita": 4, "costo": 20,
                              "tipo": "ricambio"})
    o = D.prepara_ordine(db, did, {"_id": l["id"]})
    D.invia_ordine(db, did, {"ordine_id": o["ordine_id"]})
    O.arrivo_parziale(db, did, {"ordine_id": o["ordine_id"], "codice": "DF-1", "quantita": 2, "_adesso": orologio["t"]})
    rid = db.execute("SELECT id FROM studio_righe WHERE lavoro_id=%s", (l["id"],)).fetchone()["id"]
    D.togli_riga(db, did, {"riga_id": rid})
    q = db.execute("SELECT quantita FROM studio_ricambi WHERE dealer_id=%s AND codice='DF-1'", (did,)).fetchone()
    assert q and float(q["quantita"]) == 2.0                  # prima: 0, i 2 pezzi arrivati sparivano
    # il resto dell'ordine arriva dopo: sullo scaffale anche quello, niente doppioni
    O.arrivo_parziale(db, did, {"ordine_id": o["ordine_id"], "tutto": True, "_adesso": orologio["t"]})
    assert float(db.execute("SELECT quantita FROM studio_ricambi WHERE dealer_id=%s AND codice='DF-1'", (did,)).fetchone()["quantita"]) == 4.0
    for r in db.execute("SELECT r.id, r.quantita, COALESCE((SELECT sum(m.quantita) FROM studio_movimenti m WHERE m.ricambio_id=r.id), 0) AS s "
                        "FROM studio_ricambi r WHERE r.dealer_id=%s", (did,)).fetchall():
        assert abs(float(r["quantita"]) - float(r["s"])) < 0.001


def test_scorta_mai_sotto_zero_e_valore_magazzino(db, orologio):
    did = salone(db)
    D.carica_ricambio(db, did, {"codice": "OL-5W30", "descrizione": "Olio 5W30 1L", "quantita": 10, "costo": 6.35, "scorta_min": 4})
    l = scheda(db, did, [])
    for _ in range(3):
        D.aggiungi_riga(db, did, {"_id": l["id"], "codice": "OL-5W30", "quantita": 2.5, "tipo": "ricambio"})
    out = D.aggiungi_riga(db, did, {"_id": l["id"], "codice": "OL-5W30", "quantita": 4, "tipo": "ricambio"})
    assert out["da_ordinare"] and not out["dal_magazzino"]           # ne restano 2,5: non scende sotto zero
    m = D.magazzino(db, did, {})
    assert m["valore"] == float(cent(Decimal("2.5") * Decimal("6.35"))) and m["sotto_scorta"] == 1
    with pytest.raises(D.Errore):
        D.carica_ricambio(db, did, {"codice": "OL-5W30", "quantita": -3})


# ------------------------------------------------------------------ CRM: doppioni
def test_bug_nuovo_cliente_con_stessa_email_non_e_un_doppione(db):
    did = salone(db, fiscale=False)
    a = D.cliente(db, did, "Mario Rossi", None, email="mario.rossi@example.it")
    b = D.cliente(db, did, "mario.rossi", None, email="Mario.Rossi@Example.it ")
    assert a["id"] == b["id"]


@pytest.mark.parametrize("campo,valore,uguale", [("telefono", "+39 333 123 4567", "3331234567"),
                                                 ("email", "A@B.IT", "a@b.it"),
                                                 ("piva", "IT01234567897", "01234567897"),
                                                 ("codice_fiscale", CF_MARIO.lower(), CF_MARIO)])
def test_bug_pagina_nuovo_cliente_non_crea_doppioni(db, campo, valore, uguale):
    did = salone(db, fiscale=False)
    D.salva_cliente(db, did, {"nome": "Mario Rossi", campo: uguale})
    with pytest.raises(D.Errore) as e:
        D.salva_cliente(db, did, {"nome": "Rossi M.", campo: valore})
    assert "c'è già Mario Rossi" in str(e.value)
    assert db.execute("SELECT count(*) AS n FROM studio_clienti WHERE dealer_id=%s", (did,)).fetchone()["n"] == 1


def test_doppione_voluto_si_puo(db):
    did = salone(db, fiscale=False)
    D.salva_cliente(db, did, {"nome": "Mario Rossi", "email": "casa@example.it"})
    assert D.salva_cliente(db, did, {"nome": "Lucia Rossi", "email": "casa@example.it", "doppione": True})["cliente"]["id"]


def test_doppioni_isolati_tra_saloni(db):
    a, b = salone(db, fiscale=False), salone(db, fiscale=False, nome="Altro")
    D.salva_cliente(db, a, {"nome": "Mario Rossi", "email": "m@example.it", "piva": "01234567897"})
    assert D.salva_cliente(db, b, {"nome": "Mario Rossi", "email": "m@example.it", "piva": "01234567897"})["cliente"]["id"]
    assert D.cliente(db, b, "Altro nome", None, email="m@example.it")["dealer_id"] == b


def test_nuovo_contatto_dalla_mail_trova_il_cliente(db, orologio):
    did = salone(db, fiscale=False)
    c = D.salva_cliente(db, did, {"nome": "Giulia Bianchi", "email": "giulia@example.it"})["cliente"]
    out = CRM.nuovo_contatto(db, did, {"nome": "giulia", "email": "GIULIA@example.it", "fonte": "email"})
    assert out["cliente_id"] == c["id"] and db.execute("SELECT count(*) AS n FROM studio_clienti WHERE dealer_id=%s",
                                                       (did,)).fetchone()["n"] == 1


# ------------------------------------------------------------------ conti: import nel database
def test_import_utf16_con_segno_e_doppioni(db, orologio):
    did = salone(db, fiscale=False)
    t = ("Data\tDescrizione\tImporto\tSegno\n01/12/2026\tAffitto capannone\t1.200,00\tD\n"
         "02/12/2026\tCaffè bar\t1,20\tD\n02/12/2026\tCaffè bar\t1,20\tD\n03/12/2026\tBonifico Rossi\t500,00\tA\n").encode("utf-16")
    r = K.importa(db, did, t, "lista.txt", ia=None)
    assert r["nuovi"] == 4
    s = db.execute("SELECT sum(importo) AS s, count(*) FILTER (WHERE categoria='affitto') AS aff FROM studio_conti_movimenti "
                   "WHERE dealer_id=%s", (did,)).fetchone()
    assert float(s["s"]) == round(-1200 - 2.4 + 500, 2) and s["aff"] == 1
    # lo stesso file in CSV ";" (stessi movimenti): niente doppioni
    t2 = ("Data;Descrizione;Importo\n01/12/2026;Affitto capannone;-1.200,00\n02/12/2026;Caffè bar;-1,20\n"
          "02/12/2026;Caffè bar;-1,20\n03/12/2026;Bonifico Rossi;500,00\n04/12/2026;Pos;-3,00\n").encode()
    r2 = K.importa(db, did, t2, "lista.csv", ia=None)
    assert r2["nuovi"] == 1 and r2["gia_presenti"] == 4


def test_storno_camt_non_conta_come_spesa(db, orologio):
    did = salone(db, fiscale=False)
    K.importa(db, did, CAMT_STORNO.encode(), "e.xml", ia=None)
    cat = [r["categoria"] for r in db.execute("SELECT categoria FROM studio_conti_movimenti WHERE dealer_id=%s ORDER BY data",
                                              (did,)).fetchall()]
    assert cat == ["utenze", "utenze"]
    sp = K._spese(db, did, date(2026, 12, 1), date(2026, 12, 31))
    assert sp["totale"] == 0 and "utenze" not in sp["per_categoria"]       # bug: prima la luce restava spesa intera
    s = db.execute("SELECT sum(importo) AS s FROM studio_conti_movimenti WHERE dealer_id=%s", (did,)).fetchone()["s"]
    assert float(s) == 0


def test_bug_bonifico_della_fattura_appena_emessa_si_collega_subito(db, orologio):
    did = salone(db)
    cliente_fatt(db, did)
    l = scheda(db, did, [("Tagliando", 1, 250, "altro")])
    f = D.fattura_lavoro(db, did, {"_id": l["id"], "pagamento": "bonifico"})
    # nessuno ha aperto l'elenco fatture: prima il bonifico restava scollegato e la scheda "da pagare"
    t = f"Data;Descrizione;Importo\n15/12/2026;BONIFICO DA MARIO ROSSI SALDO FATT {f['numero']};305,00\n".encode()
    r = K.importa(db, did, t, "b.csv", ia=None)
    assert r["collegati"] == 1
    assert db.execute("SELECT pagato FROM studio_lavori WHERE id=%s", (l["id"],)).fetchone()["pagato"]
    m = db.execute("SELECT categoria, fattura_id FROM studio_conti_movimenti WHERE dealer_id=%s", (did,)).fetchone()
    assert m["fattura_id"] and m["categoria"] == "officina"


def test_bug_un_incasso_non_paga_una_nota_di_credito(db, orologio):
    did = salone(db, fiscale=False)
    CRM.crea_fattura(db, did, {"direzione": "emessa", "numero": "9/2026", "data": "2026-12-10", "cliente": "Mario Rossi",
                               "imponibile": 250, "iva": 55, "nota_credito": True})
    t = b"Data;Descrizione;Importo\n12/12/2026;Bonifico da Mario Rossi nota 9/2026;305,00\n"
    r = K.importa(db, did, t, "b.csv", ia=None)
    assert r["collegati"] == 0 and r["proposte"] == 0
    assert not db.execute("SELECT pagata FROM studio_fatture WHERE dealer_id=%s", (did,)).fetchone()["pagata"]


def test_rimborso_al_cliente_chiude_la_nota_di_credito(db, orologio):
    did = salone(db, fiscale=False)
    CRM.crea_fattura(db, did, {"direzione": "emessa", "numero": "9/2026", "data": "2026-12-10", "cliente": "Mario Rossi",
                               "imponibile": 250, "iva": 55, "nota_credito": True})
    t = b"Data;Descrizione;Importo\n12/12/2026;Rimborso nota di credito 9/2026 a Mario Rossi;-305,00\n"
    r = K.importa(db, did, t, "b.csv", ia=None)
    assert r["collegati"] == 1
    assert db.execute("SELECT pagata FROM studio_fatture WHERE dealer_id=%s", (did,)).fetchone()["pagata"]
    assert K._spese(db, did, date(2026, 12, 1), date(2026, 12, 31))["totale"] == 0      # non è una spesa "altro"


def test_rimborso_di_un_fornitore_chiude_la_sua_nota(db, orologio):
    did = salone(db, fiscale=False)
    CRM.crea_fattura(db, did, {"direzione": "ricevuta", "numero": "NC-4", "data": "2026-12-05", "fornitore": "Ricambi Nord srl",
                               "imponibile": 100, "iva": 22, "nota_credito": True})
    t = b"Data;Descrizione;Importo\n09/12/2026;Bonifico da Ricambi Nord srl rimborso NC-4;122,00\n"
    assert K.importa(db, did, t, "b.csv", ia=None)["collegati"] == 1


def test_testo_pericoloso_nella_scheda_resta_testo_nell_xml(db, orologio):
    did = salone(db)
    cliente_fatt(db, did)
    l = scheda(db, did, [("<script>alert(1)</script> & \"olio\"", 1, 10, "altro")])
    assert D.fattura_lavoro(db, did, {"_id": l["id"]})["ok"]
    xml = xml_di(db, did, l["id"])
    assert "<script>" not in xml and "&lt;script&gt;" in xml and F.valida_struttura(xml) == []


def test_conti_isolati_tra_saloni(db, orologio):
    a, b = salone(db, fiscale=False), salone(db, fiscale=False, nome="Altro")
    CRM.crea_fattura(db, a, {"direzione": "emessa", "numero": "45/2026", "data": "2026-12-01", "cliente": "Mario Rossi",
                             "imponibile": 350, "iva": 77})
    t = b"Data;Descrizione;Importo\n05/12/2026;BONIFICO DA ROSSI MARIO FATT 45;427,00\n"
    assert K.importa(db, b, t, "b.csv", ia=None)["collegati"] == 0           # la fattura è dell'altro salone
    assert K.importa(db, a, t, "b.csv", ia=None)["collegati"] == 1
    assert db.execute("SELECT count(*) AS n FROM studio_conti_movimenti WHERE dealer_id IN (%s, %s)", (a, b)).fetchone()["n"] == 2
    assert K.saldo(db, b)["totale"] == 427.0 and K.saldo(db, a)["totale"] == 427.0


def test_email_di_casa_condivisa_non_unisce_due_persone(db):
    did = salone(db, fiscale=False)
    a = D.cliente(db, did, "Mario Rossi", None, email="casa.rossi@example.it")
    b = D.cliente(db, did, "Lucia Bianchi", None, email="casa.rossi@example.it")
    assert a["id"] != b["id"]
    # stesso codice fiscale = stessa persona anche con un nome scritto diverso
    D.salva_cliente(db, did, {"id": a["id"], "codice_fiscale": CF_MARIO})
    assert D.cliente(db, did, "Rossi Mario detto Super", None, codice_fiscale=CF_MARIO.lower())["id"] == a["id"]


def test_bug_nota_di_credito_aperta_non_e_una_fattura_scaduta(db, orologio):
    did = salone(db, fiscale=False)
    CRM.crea_fattura(db, did, {"direzione": "emessa", "numero": "3/2026", "data": "2026-11-02", "cliente": "Anna Verdi",
                               "imponibile": 100, "iva": 22, "scadenza": "2026-11-30"})
    CRM.crea_fattura(db, did, {"direzione": "emessa", "numero": "9/2026", "data": "2026-11-10", "cliente": "Mario Rossi",
                               "imponibile": 50, "iva": 11, "nota_credito": True})
    f = CRM.fatture(db, did, {})
    assert f["scadute_da_incassare"] == 1 and f["da_incassare_scaduto"] == 122.0 and f["da_incassare"] == 61.0


def test_bug_ente_con_solo_codice_fiscale_numerico_intestato_con_la_denominazione(db, orologio):
    did = salone(db)
    c = D.cliente(db, did, "Circolo Bocciofilo Sestese", "3339998887")
    D.salva_cliente(db, did, {"id": c["id"], "codice_fiscale": "01234567897", "indirizzo": "Via Bocce 1", "cap": "20099",
                              "comune": "Sesto San Giovanni", "provincia": "MI", "pec": "circolo@pec.it"})
    l = scheda(db, did, [("Tagliando furgone", 1, 100, "altro")], nome="Circolo Bocciofilo Sestese", tel="3339998887")
    f = D.fattura_lavoro(db, did, {"_id": l["id"]})
    assert f["ok"], f
    xml = xml_di(db, did, l["id"])
    assert "<Denominazione>Circolo Bocciofilo Sestese</Denominazione>" in xml and "<Cognome>" not in xml.split("CessionarioCommittente")[1]
    assert "<CodiceFiscale>01234567897</CodiceFiscale>" in xml and "<PECDestinatario>circolo@pec.it<" in xml
    assert F.valida_struttura(xml) == []
