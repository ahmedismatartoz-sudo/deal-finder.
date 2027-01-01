"""Pratica completa del gestionale (29/11): contratto PDF, firma (finta e Yousign con rete finta), fattura elettronica
(regime del margine N5 e IVA ordinaria), Fatture in Cloud con rete finta, numerazione, isolamento tra commercianti,
niente dati personali nei log, calcolo IPT. Le parti pure girano sempre; le API su un Postgres vero temporaneo
(tests/pg_vero): senza Postgres quei test non fanno nulla."""
import base64
import contextlib
import io
import json
import logging
import os
import xml.etree.ElementTree as ET
from decimal import Decimal

from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder.integrazioni import fattura_sdi as SDI
from dealfinder.integrazioni import firma as FIRMA
from dealfinder.web import app as A
from dealfinder.web import gestionale as G
from dealfinder.web import gestionale_pratica as P

CF = "RSSMRA80A01H501U"                  # codice fiscale di prova (controllo giusto)
PIVA = "01234567897"
SALONE = {"ragione_sociale": "Auto Rossi S.r.l.", "piva": PIVA, "codice_fiscale": None, "regime_fiscale": "RF01",
          "indirizzo": "Via Roma", "civico": "10", "cap": "20900", "comune": "Monza", "provincia": "MB",
          "nome_firma": "Mario", "cognome_firma": "Rossi", "email_firma": "mario@autorossi.example",
          "telefono_firma": "+393331112222"}
AUTO = {"marca": "Volkswagen", "modello": "Golf", "versione": "1.6 TDI", "telaio": "WVWZZZ1KZAW000001",
        "targa": "FZ123AB", "anno": 2019, "km": 80000, "potenza_kw": 85, "prezzo": 15000, "carburante": "diesel",
        "colore": "Grigio"}
ACQ = {"tipo": "privato", "nome": "Luca", "cognome": "Bianchini", "codice_fiscale": CF, "indirizzo": "Via Verdi",
       "civico": "3", "cap": "20100", "comune": "Milano", "provincia": "MI", "email": "luca.bianchini@example.it",
       "telefono": "+393471234567", "documento_tipo": "carta d'identità", "documento_numero": "CA1234567"}
PERSONALI = ("Bianchini", CF, "luca.bianchini@example.it", "3471234567", "CA1234567", "FZ123AB", "Via Verdi",
             "WVWZZZ1KZAW000001", "mario@autorossi.example", "3331112222")


def contratto(regime="margine", prezzo=15000, **kw):
    priv = {"acquirente": dict(ACQ), "permuta": {"presente": True, "marca": "Fiat", "modello": "Punto",
                                                "targa": "AB123CD", "valore": 2000}}
    p = {"contratto": {"prezzo": prezzo, "caparra": 1000, "caparra_tipo": "confirmatoria", "pagamento": "bonifico",
                       "garanzia_mesi": 12, "regime": regime, "data_contratto": "2026-11-29", **kw},
         "contratto_numero": 7}
    return P.dati_contratto(dict(SALONE), dict(AUTO), p, priv)


# ------------------------------------------------------------------ fattura XML
def _xml(regime, prezzo=15000):
    c = contratto(regime, prezzo)
    return SDI.genera_xml(*P.documento_fattura(c, 3, 2026, "2026-11-29"))


def test_fattura_margine_valida_n5_e_totali():
    xml, nome = _xml("margine")
    assert SDI.valida_struttura(xml) == []
    assert nome.startswith("IT" + PIVA + "_") and nome.endswith(".xml") and len(nome.split("_")[1]) == 9
    r = ET.fromstring(xml.encode())
    assert r.tag == "{http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.2}FatturaElettronica"
    assert r.get("versione") == "FPR12"
    assert r.findtext("FatturaElettronicaHeader/DatiTrasmissione/CodiceDestinatario") == "0000000"
    assert r.findtext("FatturaElettronicaHeader/CessionarioCommittente/DatiAnagrafici/CodiceFiscale") == CF
    assert r.find("FatturaElettronicaHeader/CessionarioCommittente/DatiAnagrafici/IdFiscaleIVA") is None
    assert r.findtext("FatturaElettronicaHeader/CedentePrestatore/DatiAnagrafici/RegimeFiscale") == "RF01"
    b = r.find("FatturaElettronicaBody")
    linea = b.find("DatiBeniServizi/DettaglioLinee")
    assert linea.findtext("AliquotaIVA") == "0.00" and linea.findtext("Natura") == "N5"
    assert linea.findtext("PrezzoUnitario") == "15000.00" == linea.findtext("PrezzoTotale")
    rp = b.find("DatiBeniServizi/DatiRiepilogo")
    assert [c.tag for c in rp] == ["AliquotaIVA", "Natura", "ImponibileImporto", "Imposta", "RiferimentoNormativo"]
    assert rp.findtext("Natura") == "N5" and rp.findtext("Imposta") == "0.00" and rp.findtext("ImponibileImporto") == "15000.00"
    assert rp.findtext("RiferimentoNormativo") == "Regime del margine - beni usati - art. 36 DL 41/1995"
    assert b.findtext("DatiGenerali/DatiGeneraliDocumento/ImportoTotaleDocumento") == "15000.00"
    assert b.findtext("DatiGenerali/DatiGeneraliDocumento/Numero") == "3"
    assert b.findtext("DatiGenerali/DatiGeneraliDocumento/TipoDocumento") == "TD01"
    assert "Regime del margine" in [c.text[:18] for c in b.findall("DatiGenerali/DatiGeneraliDocumento/Causale")]
    assert b.findtext("DatiPagamento/DettaglioPagamento/ModalitaPagamento") == "MP05"
    assert all(ord(ch) <= 255 for ch in xml)                 # solo Latin-1: il trattino lungo diventa "-"
    assert "–" in SDI.DICITURA_MARGINE                        # ...ma resta nella dicitura mostrata al commerciante


def test_fattura_ordinaria_iva_22_e_controlli_sdi():
    xml, _ = _xml("ordinaria")
    assert SDI.valida_struttura(xml) == []
    r = ET.fromstring(xml.encode())
    rp = r.find("FatturaElettronicaBody/DatiBeniServizi/DatiRiepilogo")
    assert rp.findtext("AliquotaIVA") == "22.00" and rp.find("Natura") is None
    assert rp.findtext("ImponibileImporto") == "12295.08" and rp.findtext("Imposta") == "2704.92"
    assert rp.findtext("EsigibilitaIVA") == "I" and rp.find("RiferimentoNormativo") is None
    assert r.findtext("FatturaElettronicaBody/DatiGenerali/DatiGeneraliDocumento/ImportoTotaleDocumento") == "15000.00"
    # tanti prezzi: lo scorporo resta sempre nei controlli 00421/00422/00423 dello SDI
    for prezzo in (999, 4321.5, 7777, 12345.67, 18990, 23000.01, 49999.99):
        x, _ = _xml("ordinaria", prezzo)
        assert SDI.valida_struttura(x) == [], prezzo
        imp, iva = SDI.scorpora(prezzo)
        assert imp + iva == Decimal(str(prezzo)).quantize(Decimal("0.01"))


def test_controllo_struttura_trova_gli_errori():
    xml, _ = _xml("margine")
    assert any("00400" in e or "00429" in e for e in SDI.valida_struttura(xml.replace("<Natura>N5</Natura>", "")))
    assert any("00421" in e for e in SDI.valida_struttura(xml.replace("<Imposta>0.00</Imposta>", "<Imposta>5.00</Imposta>")))
    assert any("fuori ordine" in e or "manca" in e for e in SDI.valida_struttura(
        xml.replace("<TipoDocumento>TD01</TipoDocumento><Divisa>EUR</Divisa>", "<Divisa>EUR</Divisa><TipoDocumento>TD01</TipoDocumento>")))
    assert SDI.valida_struttura("<x/>") and SDI.valida_struttura("non xml")
    bad = xml.replace(f"<IdCodice>{PIVA}</IdCodice></IdFiscaleIVA>", "<IdCodice>01234567890</IdCodice></IdFiscaleIVA>")
    assert any("Partita IVA" in e for e in SDI.valida_struttura(bad))


def test_codici_fiscali_e_partite_iva():
    assert SDI.codice_fiscale_valido(CF) and not SDI.codice_fiscale_valido("RSSMRA80A01H501A")
    assert SDI.codice_fiscale_valido(PIVA) and not SDI.codice_fiscale_valido("ABC")
    assert SDI.partita_iva_valida(PIVA) and SDI.partita_iva_valida("IT" + PIVA) and not SDI.partita_iva_valida("01234567890")
    assert SDI.latino("Regime – margine “€”") == 'Regime - margine "EUR"'


def test_azienda_acquirente_con_partita_iva_e_codice_destinatario():
    c = contratto("ordinaria")
    c["acquirente"] = {"tipo": "azienda", "denominazione": "Noleggi Srl", "piva": PIVA, "codice_fiscale": PIVA,
                       "indirizzo": "Via Po", "cap": "10100", "comune": "Torino", "provincia": "TO",
                       "codice_destinatario": "ABC1234"}
    xml, _ = SDI.genera_xml(*P.documento_fattura(c, 1, 2026, "2026-11-29"))
    assert SDI.valida_struttura(xml) == []
    r = ET.fromstring(xml.encode())
    assert r.findtext("FatturaElettronicaHeader/DatiTrasmissione/CodiceDestinatario") == "ABC1234"
    assert r.findtext("FatturaElettronicaHeader/CessionarioCommittente/DatiAnagrafici/Anagrafica/Denominazione") == "Noleggi Srl"


# ------------------------------------------------------------------ contratto PDF
def _testo_pdf(pdf: bytes) -> str:
    from pypdf import PdfReader
    return "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages)


def test_contratto_pdf_con_i_campi():
    pdf, firme = P.PDF.contratto_pdf(contratto())
    assert pdf[:4] == b"%PDF"
    t = " ".join(_testo_pdf(pdf).split())
    for atteso in ("CONTRATTO DI VENDITA DI AUTOVEICOLO USATO", "Contratto n. 7/2026", "Auto Rossi S.r.l.", PIVA,
                   "Luca Bianchini", CF, "WVWZZZ1KZAW000001", "FZ123AB", "80.000 km", "€ 15.000,00",
                   "€ 1.000,00", "caparra confirmatoria", "€ 2.000,00", "Fiat Punto", "€ 12.000,00", "bonifico",
                   "art. 133, comma 4", "12 mesi", "D.Lgs. 170/2021", "artt. 1341 e 1342", "66-bis",
                   "D.Lgs. 176/2026", "133, comma 1-bis", "Sportello Telematico", "CA1234567"):
        assert atteso in t, atteso
    assert "da far verificare" not in t and "proprio legale" in P.PDF.NOTA_LEGALE     # 23/12: lo dice la pagina, non il contratto al cliente
    ruoli = sorted(f["ruolo"] for f in firme)
    assert ruoli == ["acquirente", "acquirente_clausole", "venditore"]
    assert all(f["pagina"] >= 1 and 0 < f["x"] < 595 and 0 < f["y"] < 842 for f in firme)
    # garanzia piena: nessuna riduzione né approvazione specifica
    c = contratto(garanzia_mesi=24)
    pdf2, firme2 = P.PDF.contratto_pdf(c)
    t2 = " ".join(_testo_pdf(pdf2).split())
    assert "art. 133, comma 4" not in t2 and "1341" not in t2 and len(firme2) == 2


# ------------------------------------------------------------------ IPT
def test_calcolo_ipt():
    assert P.ipt(50, 0)["importo"] == 150.81 and P.ipt(53, 0)["importo"] == 150.81
    assert P.ipt(50, 30)["importo"] == 196.05                  # 150,81 + 30%
    assert P.ipt(54, 0)["importo"] == round(54 * 3.5119, 2)
    assert P.ipt(85, 30)["importo"] == 388.06                  # 85 x 3,5119 x 1,3
    assert P.ipt(100, 99)["maggiorazione_pct"] == 30.0         # oltre il 30% non si va
    assert P.ipt(None)["importo"] is None and P.ipt("abc")["importo"] is None
    pp = P.promemoria_passaggio(85, 30)
    assert pp["totale_fissi"] == 101.20 and pp["totale"] == round(101.20 + 388.06, 2)
    assert "maggiorarle" in pp["ipt"]["nota"] and any("60 giorni" in x for x in pp["passi"])


# ------------------------------------------------------------------ fornitori con rete finta
class Risp:
    def __init__(self, status=200, data=None, content=None):
        self.status_code, self._d = status, data
        self.content = content if content is not None else (json.dumps(data).encode() if data is not None else b"")

    def json(self):
        return self._d


class ReteFinta:
    def __init__(self, risposte):
        self.risposte, self.chiamate = risposte, []

    def request(self, metodo, url, headers=None, **kw):
        self.chiamate.append((metodo, url, headers, kw))
        for (m, pezzo), r in self.risposte.items():
            if m == metodo and url.endswith(pezzo):
                return r(kw) if callable(r) else r
        return Risp(404, {})


def test_yousign_sequenza_otp_e_scaricamento():
    rete = ReteFinta({("POST", "/signature_requests"): Risp(201, {"id": "sr_123456"}),
                      ("POST", "/sr_123456/documents"): Risp(201, {"id": "doc_1"}),
                      ("POST", "/sr_123456/signers"): Risp(201, {"id": "s"}),
                      ("POST", "/sr_123456/activate"): Risp(201, {}),
                      ("GET", "/signature_requests/sr_123456"): Risp(200, {"status": "done"}),
                      ("GET", "/sr_123456/documents/download"): Risp(200, content=b"%PDF-1.4 firmato")})
    y = FIRMA.YousignProvider("chiave", FIRMA.BASI["yousign-sandbox"], client=rete)
    pdf, firme = P.PDF.contratto_pdf(contratto())
    fs = P.firmatari(contratto(), firme)
    fs[0]["telefono"] = None                                  # senza telefono: codice via email
    r = FIRMA.invia(pdf, fs, provider=y)
    assert r == {"provider": "yousign-sandbox", "id": "sr_123456", "stato": "inviato", "firmatari": 2}
    assert all(c[1].startswith("https://api-sandbox.yousign.app/v3/") for c in rete.chiamate)
    assert all(c[2]["Authorization"] == "Bearer chiave" for c in rete.chiamate)
    firmatari = [c[3]["json"] for c in rete.chiamate if c[1].endswith("/signers")]
    assert [f["signature_authentication_mode"] for f in firmatari] == ["otp_email", "otp_sms"]
    assert len(firmatari[1]["fields"]) == 2 and firmatari[1]["fields"][0]["document_id"] == "doc_1"
    assert rete.chiamate[-1][1].endswith("/activate")
    assert FIRMA.stato("sr_123456", provider=y) == {"stato": "firmato"}
    assert FIRMA.scarica_firmato("sr_123456", provider=y) == b"%PDF-1.4 firmato"
    assert FIRMA.provider_da_chiave("yousign-sandbox:abc") == ("yousign-sandbox", "abc")
    assert FIRMA.provider_da_chiave("abc") == ("yousign", "abc") and FIRMA.provider_da_chiave("") == (None, "")


def test_fattureincloud_payload_n5_e_invio():
    rete = ReteFinta({("GET", "/user/companies"): Risp(200, {"data": {"companies": [{"id": 42}]}}),
                      ("GET", "/c/42/info/vat_types"): Risp(200, {"data": [{"id": 0, "value": 22, "ei_type": None},
                                                                          {"id": 77, "value": 0, "ei_type": "N5"}]}),
                      ("POST", "/c/42/issued_documents"): Risp(200, {"data": {"id": 555}}),
                      ("POST", "/c/42/issued_documents/555/e_invoice/send"): Risp(200, {"data": {}}),
                      ("GET", "/c/42/issued_documents/555"): Risp(200, {"data": {"ei_status": "accepted"}})})
    f = SDI.FattureInCloudProvider("token", client=rete)
    xml, _ = _xml("margine")
    r = SDI.invia(xml, provider=f)
    assert r == {"provider": "fattureincloud", "id": "42:555", "stato": "inviata"}
    corpo = [c[3]["json"] for c in rete.chiamate if c[1].endswith("/c/42/issued_documents") and c[0] == "POST"][0]["data"]
    assert corpo["e_invoice"] and corpo["type"] == "invoice" and corpo["number"] == 3 and corpo["date"] == "2026-11-29"
    assert corpo["items_list"][0]["vat"] == {"id": 77} and corpo["items_list"][0]["net_price"] == 15000.0
    assert corpo["entity"]["tax_code"] == CF and corpo["entity"]["ei_code"] == "0000000"
    assert corpo["ei_data"]["payment_method"] == "MP05"
    st = SDI.stato("42:555", provider=f)
    assert st["stato"] == "consegnata" and st["ricevuta"]
    assert SDI.provider_da_chiave("fattureincloud:12:tok") == ("fattureincloud", "12:tok")
    assert SDI.FattureInCloudProvider("12:tok").azienda == 12


# ------------------------------------------------------------------ API su Postgres vero
_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("gestionale_pratica_prova")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT)")
            db.execute("INSERT INTO dealers (name, email) VALUES ('Rossi', 'r@example.it'), ('Verdi', 'v@example.it')")
            pg_vero.migra(db, "066_gestionale.sql", "067_gestionale_canali.sql", "068_gestionale_inserimento.sql", "070_gestionale_comprata.sql",
                          "072_gestionale_pratica.sql", "120_stock_as24.sql")
            pg_vero.migra(db, "072_gestionale_pratica.sql", "120_stock_as24.sql")              # idempotente
            pg_vero.migra(db, "068_gestionale_inserimento.sql", "070_gestionale_comprata.sql", "071_gestionale_annunci_rata.sql", "072_gestionale_pratica.sql", "073_foto_risparmio.sql", "120_stock_as24.sql")   # 29/11 unione: tutte le migrazioni del gestionale (idempotenti)
            db.execute("CREATE TABLE IF NOT EXISTS studio_societa (id BIGSERIAL PRIMARY KEY, dealer_id BIGINT, nome TEXT, piva TEXT)")      # 30/12: 118
            db.execute("ALTER TABLE gestionale_auto ADD COLUMN IF NOT EXISTS societa_id BIGINT")
        _PG["db"] = db
    return _PG["db"]


class Registro(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.righe = []

    def emit(self, record):
        try:
            self.righe.append(record.getMessage())
        except Exception:
            self.righe.append(str(record.msg))


@contextlib.contextmanager
def ambiente(chi=1, firma=None, fattura=None):
    db = _db()
    prima = (A.connect, A.current_user)
    env = {k: os.environ.get(k) for k in ("FIRMA_API_KEY", "FATTURA_API_KEY")}
    A.connect = lambda: db
    A.current_user = lambda r, admin=False: {"id": chi, "role": "commerciante"}
    for k, v in (("FIRMA_API_KEY", firma), ("FATTURA_API_KEY", fattura)):
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    h = Registro()
    radice = logging.getLogger()
    livello = radice.level
    radice.addHandler(h)
    radice.setLevel(logging.DEBUG)
    try:
        yield TestClient(Starlette(routes=list(G.ROTTE), exception_handlers={A.HTTPError: A.http_error})), db, h
    finally:
        radice.removeHandler(h)
        radice.setLevel(livello)
        A.connect, A.current_user = prima
        for k, v in env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _pulisci(db):
    for t in ("gestionale_pratica_numeri", "gestionale_pratiche", "gestionale_pratica_saloni", "gestionale_auto",
              "gestionale_saloni"):
        db.execute(f"DELETE FROM {t}")


def _prepara(c, prezzo=15000):
    """Salone, auto venduta e dati del contratto: ritorna l'id dell'auto."""
    r = c.put("/api/gestionale/pratica/salone", json={k: v for k, v in SALONE.items() if v})
    assert r.status_code == 200, r.text
    r = c.post("/api/gestionale/auto", json={**AUTO, "prezzo": prezzo})
    assert r.status_code == 201, r.text
    aid = r.json()["auto"]["id"]
    assert c.post(f"/api/gestionale/auto/{aid}/venduta").status_code == 200
    corpo = {"acquirente": ACQ, "prezzo": str(prezzo), "caparra": "1.000", "caparra_tipo": "confirmatoria",
             "pagamento": "bonifico", "garanzia_mesi": "12", "data_contratto": "2026-11-29", "data_consegna": "2026-12-05",
             "permuta": {"presente": True, "marca": "Fiat", "modello": "Punto", "targa": "AB123CD", "valore": "2000"},
             "auto": {"telaio": AUTO["telaio"], "km": "80100"}, "regime": "margine"}
    r = c.put(f"/api/gestionale/auto/{aid}/pratica", json=corpo)
    assert r.status_code == 200, r.text
    return aid


def test_api_flusso_firma_finta_completo_e_niente_dati_personali_nei_log():
    if _db() is None:
        return
    with ambiente(firma="finto", fattura="finto") as (c, db, logreg):
        _pulisci(db)
        aid = _prepara(c)
        st = c.get(f"/api/gestionale/auto/{aid}/pratica").json()
        assert st["pratica"]["acquirente"]["codice_fiscale"] == CF and st["mancano"]["contratto"] == []
        assert st["fornitori"] == {"firma": "finto", "sdi": "finto"}
        # nel database l'acquirente è cifrato: né il nome né il codice fiscale si leggono in chiaro
        riga = db.execute("SELECT acquirente_cifrato, contratto::text AS c FROM gestionale_pratiche").fetchone()
        assert CF not in riga["acquirente_cifrato"] and "Bianchini" not in riga["acquirente_cifrato"]
        assert CF not in riga["c"] and "Bianchini" not in riga["c"]
        # contratto
        st = c.post(f"/api/gestionale/auto/{aid}/pratica/contratto").json()
        doc = [d for d in st["documenti"] if d["tipo"] == "contratto"][0]
        assert st["pratica"]["contratto_numero"] == 1 and doc["byte"] > 1000 and "contenuto" not in doc
        pdf = c.get(doc["url"])
        assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF" and "attachment" in pdf.headers["content-disposition"]
        assert "no-store" in pdf.headers["cache-control"]
        assert "Luca Bianchini" in " ".join(_testo_pdf(pdf.content).split())
        assert "inline" in c.get(doc["url"] + "?inline=1").headers["content-disposition"]
        # firma finta: invio, stato, firma, scaricamento del firmato
        st = c.post(f"/api/gestionale/auto/{aid}/pratica/firma").json()
        assert st["firma"] == {**st["firma"], "provider": "finto", "stato": "inviato"}
        assert c.post(f"/api/gestionale/auto/{aid}/pratica/firma").status_code == 409            # non due volte
        assert c.post(f"/api/gestionale/auto/{aid}/pratica/contratto").status_code == 409        # in firma: fermo
        rid = db.execute("SELECT firma_id FROM gestionale_pratiche").fetchone()["firma_id"]
        assert c.post(f"/api/gestionale/auto/{aid}/pratica/firma/aggiorna").json()["firma"]["stato"] == "inviato"
        FIRMA._FINTO.firma(rid)
        # l'avviso del fornitore (webhook) basta: lo stato si rilegge dalla API, il contenuto non conta
        assert c.post("/api/gestionale/pratica/firma/webhook",
                      json={"event_name": "signature_request.done", "data": {"signature_request": {"id": rid, "status": "boh"}}}).status_code == 200
        st = c.get(f"/api/gestionale/auto/{aid}/pratica").json()
        assert st["firma"]["stato"] == "firmato"
        firmato = [d for d in st["documenti"] if d["tipo"] == "contratto_firmato"][0]
        assert c.get(firmato["url"]).content.startswith(b"%PDF") and b"FIRMATO (finto)" in c.get(firmato["url"]).content
        assert c.post("/api/gestionale/pratica/firma/webhook", content=b"spazzatura").status_code == 200
        # fattura (margine) e SDI finto
        st = c.post(f"/api/gestionale/auto/{aid}/pratica/fattura").json()
        assert st["fattura"]["numero"] == 1 and st["fattura"]["regime"] == "margine"
        xml_doc = [d for d in st["documenti"] if d["tipo"] == "fattura_xml"][0]
        xml = c.get(xml_doc["url"]).content.decode()
        assert SDI.valida_struttura(xml) == [] and "<Natura>N5</Natura>" in xml
        st = c.post(f"/api/gestionale/auto/{aid}/pratica/fattura/invia").json()
        assert st["fattura"]["sdi_stato"] == "inviata"
        sid = db.execute("SELECT sdi_id FROM gestionale_pratiche").fetchone()["sdi_id"]
        SDI._FINTO.consegna(sid)
        st = c.post(f"/api/gestionale/auto/{aid}/pratica/fattura/aggiorna").json()
        assert st["fattura"]["sdi_stato"] == "consegnata"
        assert {d["tipo"] for d in st["documenti"] if d["attuale"]} == {"contratto", "contratto_firmato", "fattura_xml", "ricevuta_sdi"}
        # dopo l'invio allo SDI la fattura non si rifà e prezzo/regime non cambiano
        assert c.post(f"/api/gestionale/auto/{aid}/pratica/fattura").status_code == 409
        corpo = {"acquirente": ACQ, "prezzo": "14000", "regime": "margine"}
        assert c.put(f"/api/gestionale/auto/{aid}/pratica", json=corpo).status_code == 409
        # dati personali MAI nei log
        tutto = "\n".join(logreg.righe)
        assert "PRATICA" in tutto and "FIRMA inviata" in tutto
        for x in PERSONALI:
            assert x not in tutto, x


def test_api_isolamento_tra_commercianti():
    if _db() is None:
        return
    with ambiente(chi=1, firma="finto") as (c, db, _):
        _pulisci(db)
        aid = _prepara(c)
        st = c.post(f"/api/gestionale/auto/{aid}/pratica/contratto").json()
        did = st["documenti"][0]["id"]
    with ambiente(chi=2, firma="finto") as (c2, db, _):
        assert c2.get(f"/api/gestionale/auto/{aid}/pratica").status_code == 404
        assert c2.put(f"/api/gestionale/auto/{aid}/pratica", json={"acquirente": {}, "prezzo": "1"}).status_code == 404
        assert c2.post(f"/api/gestionale/auto/{aid}/pratica/contratto").status_code == 404
        assert c2.post(f"/api/gestionale/auto/{aid}/pratica/firma").status_code == 404
        assert c2.post(f"/api/gestionale/auto/{aid}/pratica/fattura").status_code == 404
        assert c2.get(f"/api/gestionale/pratica/documento/{did}").status_code == 404
        sal = c2.get("/api/gestionale/pratica/salone").json()["salone"]
        assert sal["piva"] is None and sal["salvato"] is False                   # non vede i dati del salone 1
    with ambiente(chi=1) as (c, db, _):
        assert c.get(f"/api/gestionale/pratica/documento/{did}").status_code == 200


def test_api_numerazione_progressiva_per_commerciante_e_anno():
    if _db() is None:
        return
    with ambiente(chi=1) as (c, db, _):
        _pulisci(db)
        a1, a2 = _prepara(c), _prepara(c, 9000)
        assert c.post(f"/api/gestionale/auto/{a1}/pratica/fattura").json()["fattura"]["numero"] == 1
        assert c.post(f"/api/gestionale/auto/{a2}/pratica/fattura").json()["fattura"]["numero"] == 2
        assert c.post(f"/api/gestionale/auto/{a1}/pratica/fattura").json()["fattura"]["numero"] == 1   # rifatta: stesso numero
        # numerazione che continua quella del programma del commerciante (mai indietro)
        c.put("/api/gestionale/pratica/salone", json={**{k: v for k, v in SALONE.items() if v}, "fattura_prossimo": "40"})
        assert c.get("/api/gestionale/pratica/salone").json()["fattura_prossimo"] == 40
        a3 = _prepara(c, 8000)
        assert c.post(f"/api/gestionale/auto/{a3}/pratica/fattura").json()["fattura"]["numero"] == 40
        c.put("/api/gestionale/pratica/salone", json={**{k: v for k, v in SALONE.items() if v}, "fattura_prossimo": "5"})
        assert c.get("/api/gestionale/pratica/salone").json()["fattura_prossimo"] == 41
    with ambiente(chi=2) as (c2, db, _):
        a = _prepara(c2)
        assert c2.post(f"/api/gestionale/auto/{a}/pratica/fattura").json()["fattura"]["numero"] == 1      # suo contatore


def test_api_senza_chiavi_firma_a_mano_e_xml_da_scaricare():
    if _db() is None:
        return
    with ambiente(chi=1) as (c, db, logreg):
        _pulisci(db)
        aid = _prepara(c)
        st = c.get(f"/api/gestionale/auto/{aid}/pratica").json()
        assert st["fornitori"] == {"firma": None, "sdi": None}
        c.post(f"/api/gestionale/auto/{aid}/pratica/contratto")
        r = c.post(f"/api/gestionale/auto/{aid}/pratica/firma")
        assert r.status_code == 400 and "a mano" in r.json()["error"]
        scan = "data:application/pdf;base64," + base64.b64encode(b"%PDF-1.4 scansione firmata").decode()
        st = c.post(f"/api/gestionale/auto/{aid}/pratica/firmato", json={"file": scan}).json()
        assert st["firma"]["stato"] == "firmato" and st["firma"]["provider"] == "mano"
        falso = "data:application/pdf;base64," + base64.b64encode(b"<html>").decode()
        assert c.post(f"/api/gestionale/auto/{aid}/pratica/firmato", json={"file": falso}).status_code == 400
        c.post(f"/api/gestionale/auto/{aid}/pratica/fattura")
        r = c.post(f"/api/gestionale/auto/{aid}/pratica/fattura/invia")
        assert r.status_code == 400 and "programma di fatturazione" in r.json()["error"]


def test_api_controlli_dei_dati():
    if _db() is None:
        return
    with ambiente(chi=1) as (c, db, _):
        _pulisci(db)
        aid = _prepara(c)
        male = [({"acquirente": {**ACQ, "codice_fiscale": "RSSMRA80A01H501A"}}, "Codice fiscale"),
                ({"acquirente": ACQ, "garanzia_mesi": "6"}, "da 12 a 24"),
                ({"acquirente": ACQ, "prezzo": "5000", "caparra": "6000"}, "superano"),
                ({"acquirente": ACQ, "auto": {"telaio": "ABC"}}, "17 caratteri")]
        for corpo, msg in male:
            r = c.put(f"/api/gestionale/auto/{aid}/pratica", json=corpo)
            assert r.status_code == 400 and msg in r.json()["error"], (corpo, r.text)
        r = c.put("/api/gestionale/pratica/salone", json={"piva": "01234567890"})
        assert r.status_code == 400 and "Partita IVA" in r.json()["error"]
        # senza dati non si genera il contratto: l'elenco dice cosa manca
        r = c.post("/api/gestionale/auto", json={"marca": "Fiat", "modello": "Panda"}).json()["auto"]["id"]
        c.put(f"/api/gestionale/auto/{r}/pratica", json={"acquirente": {"nome": "X"}})
        e = c.post(f"/api/gestionale/auto/{r}/pratica/contratto")
        assert e.status_code == 400 and "codice fiscale" in e.json()["error"] and "telaio" in e.json()["error"]
        ipt = c.get("/api/gestionale/pratica/ipt?kw=85&maggiorazione=30").json()
        assert ipt["ipt"]["importo"] == 388.06 and ipt["totale_fissi"] == 101.2


def test_cifratura_dei_dati_personali():
    blob = P.cifra({"acquirente": ACQ})
    assert CF not in blob and P.decifra(blob)["acquirente"]["codice_fiscale"] == CF
    assert P.decifra("rotto") == {"_illeggibile": True} and P.decifra(None) is None
