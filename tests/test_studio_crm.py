"""Skovo Studio, modulo "crm" (12/12, WRC Auto): CRM clienti e trattative, fatture emesse e ricevute.

Prima parte, senza database: lettura delle fatture elettroniche FatturaPA (XML realistici con i casi difficili: più
aliquote, sconti a cascata, note di credito TD04, ritenute, più scadenze, bollo, split payment, lotti, spazi dei nomi,
.p7m firmati, base64, ISO-8859-1, file rovinati o pericolosi), regole del CRM (fonti, stati, richiamo entro 2 ore
lavorative), Fatture in Cloud (documenti ricevuti) con risposte finte. Seconda parte, con Postgres vero (tests/pg_vero;
se non c'è i test con il database non fanno nulla): contatti, trattative, scheda cliente, fatture, confronto con gli
ordini, scadenzario, solleciti, avvisi, conferme dell'assistente, API e isolamento tra saloni. Niente rete, niente chiavi.
"""
from __future__ import annotations

import base64
import json
import re
from datetime import date, datetime, timedelta

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder.integrazioni import fattura_sdi as F
from dealfinder.integrazioni import fatturapa_lettura as L
from dealfinder.web import app as A
from dealfinder.web import studio_api as SA
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_crm as CRM
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_moduli as M

ROMA = D.ROMA
NS = "http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.2"


# ================================================================== fatture XML di prova (come quelle vere)
def riga(n, descr, q, pu, pt, al="22.00", codice=None, sconti=(), natura=None, tipo_cp=None, unita="PZ", ritenuta=False):
    cod = "".join(f"<CodiceArticolo><CodiceTipo>{t}</CodiceTipo><CodiceValore>{v}</CodiceValore></CodiceArticolo>"
                  for t, v in ([("INTERNO", codice)] if isinstance(codice, str) else (codice or [])))
    sc = "".join(f"<ScontoMaggiorazione><Tipo>{t}</Tipo>{'<Percentuale>%s</Percentuale>' % p if p is not None else ''}"
                 f"{'<Importo>%s</Importo>' % i if i is not None else ''}</ScontoMaggiorazione>" for t, p, i in sconti)
    return (f"<DettaglioLinee><NumeroLinea>{n}</NumeroLinea>{f'<TipoCessionePrestazione>{tipo_cp}</TipoCessionePrestazione>' if tipo_cp else ''}"
            f"{cod}<Descrizione>{descr}</Descrizione>"
            f"{f'<Quantita>{q}</Quantita><UnitaMisura>{unita}</UnitaMisura>' if q is not None else ''}"
            f"<PrezzoUnitario>{pu}</PrezzoUnitario>{sc}<PrezzoTotale>{pt}</PrezzoTotale><AliquotaIVA>{al}</AliquotaIVA>"
            f"{'<Ritenuta>SI</Ritenuta>' if ritenuta else ''}{f'<Natura>{natura}</Natura>' if natura else ''}</DettaglioLinee>")


def riep(al, imp, tax, natura=None, es="I", rif=None):
    return (f"<DatiRiepilogo><AliquotaIVA>{al}</AliquotaIVA>{f'<Natura>{natura}</Natura>' if natura else ''}"
            f"<ImponibileImporto>{imp}</ImponibileImporto><Imposta>{tax}</Imposta>"
            f"{f'<EsigibilitaIVA>{es}</EsigibilitaIVA>' if es else ''}{f'<RiferimentoNormativo>{rif}</RiferimentoNormativo>' if rif else ''}</DatiRiepilogo>")


def pag(cond="TP02", *rate):
    det = "".join(f"<DettaglioPagamento><ModalitaPagamento>{m}</ModalitaPagamento>"
                  f"{f'<DataRiferimentoTerminiPagamento>{rif}</DataRiferimentoTerminiPagamento>' if rif else ''}"
                  f"{f'<GiorniTerminiPagamento>{g}</GiorniTerminiPagamento>' if g is not None else ''}"
                  f"{f'<DataScadenzaPagamento>{s}</DataScadenzaPagamento>' if s else ''}"
                  f"<ImportoPagamento>{imp}</ImportoPagamento>{f'<IBAN>{iban}</IBAN>' if iban else ''}</DettaglioPagamento>"
                  for m, s, imp, iban, rif, g in rate)
    return f"<DatiPagamento><CondizioniPagamento>{cond}</CondizioniPagamento>{det}</DatiPagamento>"


def corpo(numero="FT/123", data_="2026-12-01", tipo="TD01", righe=None, riepiloghi=None, totale="122.00", pagamenti=None,
          ritenute="", bollo="", extra_dg="", ordini="", allegati="", causale="Fornitura ricambi"):
    righe = righe if righe is not None else [riga(1, "Filtro olio", "1.00", "100.00", "100.00", codice="OC90")]
    riepiloghi = riepiloghi if riepiloghi is not None else [riep("22.00", "100.00", "22.00")]
    pagamenti = pagamenti if pagamenti is not None else [pag("TP02", ("MP05", "2026-12-31", "122.00", "IT60X0542811101000000123456", None, None))]
    return (f"<FatturaElettronicaBody><DatiGenerali><DatiGeneraliDocumento><TipoDocumento>{tipo}</TipoDocumento><Divisa>EUR</Divisa>"
            f"<Data>{data_}</Data><Numero>{numero}</Numero>{ritenute}{bollo}{extra_dg}"
            f"{f'<ImportoTotaleDocumento>{totale}</ImportoTotaleDocumento>' if totale is not None else ''}"
            f"{f'<Causale>{causale}</Causale>' if causale else ''}</DatiGeneraliDocumento>{ordini}</DatiGenerali>"
            f"<DatiBeniServizi>{''.join(righe)}{''.join(riepiloghi)}</DatiBeniServizi>{''.join(pagamenti)}{allegati}"
            f"</FatturaElettronicaBody>")


def fattura_xml(*corpi, prefisso="p", fornitore="Ricambi Nord S.r.l.", piva="01234567897", cf=None, cliente_piva="12345678903",
                cliente="WRC Auto srl", versione="FPR12", dichiarazione='<?xml version="1.0" encoding="UTF-8"?>'):
    corpi = corpi or (corpo(),)
    apri = f"<{prefisso}:FatturaElettronica" if prefisso else "<FatturaElettronica"
    chiudi = f"</{prefisso}:FatturaElettronica>" if prefisso else "</FatturaElettronica>"
    ns = f'xmlns:{prefisso}="{NS}"' if prefisso else f'xmlns="{NS}"'
    return (f'{dichiarazione}\n{apri} versione="{versione}" {ns} xmlns:ds="http://www.w3.org/2000/09/xmldsig#">'
            "<FatturaElettronicaHeader><DatiTrasmissione><IdTrasmittente><IdPaese>IT</IdPaese><IdCodice>01879020517</IdCodice>"
            "</IdTrasmittente><ProgressivoInvio>00A1B</ProgressivoInvio><FormatoTrasmissione>FPR12</FormatoTrasmissione>"
            "<CodiceDestinatario>M5UXCR1</CodiceDestinatario></DatiTrasmissione>"
            f"<CedentePrestatore><DatiAnagrafici><IdFiscaleIVA><IdPaese>IT</IdPaese><IdCodice>{piva}</IdCodice></IdFiscaleIVA>"
            f"{f'<CodiceFiscale>{cf}</CodiceFiscale>' if cf else ''}<Anagrafica><Denominazione>{fornitore}</Denominazione></Anagrafica>"
            "<RegimeFiscale>RF01</RegimeFiscale></DatiAnagrafici><Sede><Indirizzo>Via dei Ricambi</Indirizzo><NumeroCivico>5</NumeroCivico>"
            "<CAP>20100</CAP><Comune>Milano</Comune><Provincia>MI</Provincia><Nazione>IT</Nazione></Sede>"
            "<Contatti><Email>amministrazione@ricambinord.example</Email></Contatti></CedentePrestatore>"
            f"<CessionarioCommittente><DatiAnagrafici><IdFiscaleIVA><IdPaese>IT</IdPaese><IdCodice>{cliente_piva}</IdCodice></IdFiscaleIVA>"
            f"<Anagrafica><Denominazione>{cliente}</Denominazione></Anagrafica></DatiAnagrafici><Sede><Indirizzo>Via Milano</Indirizzo>"
            "<NumeroCivico>10</NumeroCivico><CAP>20099</CAP><Comune>Sesto San Giovanni</Comune><Provincia>MI</Provincia>"
            "<Nazione>IT</Nazione></Sede></CessionarioCommittente></FatturaElettronicaHeader>"
            f"{''.join(corpi)}{chiudi}")


def doc(x, i=0):
    return L.leggi_fattura(x)["documenti"][i]


# Fattura vera di un ricambista: tre aliquote (22, 10 e esente N4), sconti a cascata, codici articolo doppi, trasporto,
# riga di sconto (SC), riferimento all'ordine, due rate a 30/60 giorni fine mese con RIBA e bonifico.
RICAMBISTA = fattura_xml(corpo(
    numero="2026/FE/0457", data_="2026-11-28",
    righe=[riga(1, "PASTIGLIE FRENO ANT. BREMBO P85020", "2.00", "45.00000", "76.50", codice=[("AswArtFor", "P85020"), ("EAN", "8020584054126")],
                sconti=[("SC", "10.00", None), ("SC", "5.56", None)]),
           riga(2, "DISCO FRENO ANT. 09.A535.11", "2.00", "38.50", "77.00", codice="09A53511"),
           riga(3, "OLIO MOTORE 5W30 LT 1", "5.00", "9.20", "41.00", codice="OL5W30", sconti=[("SC", None, "1.00")], unita="LT"),
           riga(4, "SPESE DI TRASPORTO", "1.00", "8.00", "8.00"),
           riga(5, "Contributo ambientale pneumatici", "4.00", "2.50", "10.00", al="10.00"),
           riga(6, "Bollo su esente", "1.00", "2.00", "2.00", al="0.00", natura="N1"),
           riga(7, "Sconto commerciale", None, "-5.00", "-5.00", tipo_cp="SC")],
    riepiloghi=[riep("22.00", "197.50", "43.45"), riep("10.00", "10.00", "1.00"), riep("0.00", "2.00", "0.00", natura="N1", es=None,
                                                                                         rif="Escluse art. 15")],
    totale="253.95",
    ordini="<DatiOrdineAcquisto><RiferimentoNumeroLinea>1</RiferimentoNumeroLinea><IdDocumento>ORD 15</IdDocumento>"
           "<Data>2026-11-20</Data></DatiOrdineAcquisto><DatiDDT><NumeroDDT>881</NumeroDDT><DataDDT>2026-11-27</DataDDT></DatiDDT>",
    pagamenti=[pag("TP01", ("MP12", "2026-12-31", "126.98", None, None, None), ("MP05", "2027-01-31", "126.97", "IT60 X054 2811 1010 0000 0123 456", None, None))]))

# Nota di credito (TD04) per un reso
NOTA_CREDITO = fattura_xml(corpo(numero="NC 12", data_="2026-12-05", tipo="TD04",
                                 righe=[riga(1, "Reso pastiglie P85020", "1.00", "38.25", "38.25", codice="P85020")],
                                 riepiloghi=[riep("22.00", "38.25", "8.42")], totale="46.67", pagamenti=[], causale="Reso merce"))

# Professionista (consulente) con ritenuta d'acconto RT01 e cassa previdenziale, bollo virtuale
CONSULENTE = fattura_xml(corpo(
    numero="15", data_="2026-11-30",
    ritenute="<DatiRitenuta><TipoRitenuta>RT01</TipoRitenuta><ImportoRitenuta>100.00</ImportoRitenuta><AliquotaRitenuta>20.00</AliquotaRitenuta>"
             "<CausalePagamento>A</CausalePagamento></DatiRitenuta>",
    bollo="<DatiBollo><BolloVirtuale>SI</BolloVirtuale><ImportoBollo>2.00</ImportoBollo></DatiBollo>",
    extra_dg="<DatiCassaPrevidenziale><TipoCassa>TC22</TipoCassa><AlCassa>4.00</AlCassa><ImportoContributoCassa>20.00</ImportoContributoCassa>"
             "<ImponibileCassa>500.00</ImponibileCassa><AliquotaIVA>22.00</AliquotaIVA></DatiCassaPrevidenziale>",
    righe=[riga(1, "Consulenza fiscale novembre", "1.00", "500.00", "500.00", ritenuta=True),
           riga(2, "Contributo integrativo 4%", "1.00", "20.00", "20.00")],
    riepiloghi=[riep("22.00", "520.00", "114.40")], totale="636.40",
    pagamenti=[pag("TP02", ("MP05", None, "536.40", "IT02L1234512345123456789012", "2026-11-30", "30"))]), fornitore=None, piva="07643520567") \
    .replace("<Denominazione>None</Denominazione>", "<Nome>Laura</Nome><Cognome>Bianchi</Cognome>")


# ================================================================== parte 1: lettura delle fatture (senza database)
def test_ricambista_testata_e_fornitore():
    d = L.leggi_fattura(RICAMBISTA)
    assert d["formato"] == "FPR12" and d["cedente"]["nome"] == "Ricambi Nord S.r.l." and d["cedente"]["piva"] == "01234567897"
    assert d["cessionario"]["piva"] == "12345678903" and d["cedente"]["indirizzo"] == "Via dei Ricambi 5"
    assert d["cedente"]["email"] == "amministrazione@ricambinord.example" and d["trasmissione"]["codice_destinatario"] == "M5UXCR1"


def test_ricambista_totali_per_aliquota():
    x = doc(RICAMBISTA)
    assert (x["imponibile"], x["iva"], x["totale"]) == (209.5, 44.45, 253.95)
    assert [(r["aliquota"], r["natura"]) for r in x["riepilogo"]] == [(22.0, None), (10.0, None), (0.0, "N1")]
    assert x["riepilogo"][2]["riferimento_normativo"] == "Escluse art. 15" and x["anomalie"] == []


def test_ricambista_sconti_a_cascata_e_codici():
    r = doc(RICAMBISTA)["righe"]
    assert r[0]["codici"][0] == {"tipo": "AswArtFor", "valore": "P85020"} and r[0]["codici"][1]["valore"] == "8020584054126"
    assert r[0]["prezzo_netto_unitario"] == 38.25 and [s["percentuale"] for s in r[0]["sconti"]] == [10.0, 5.56]
    assert r[2]["prezzo_netto_unitario"] == 8.2 and r[2]["unita"] == "LT" and r[2]["sconti"][0]["importo"] == 1.0


def test_ricambista_righe_di_spesa_e_sconto():
    r = doc(RICAMBISTA)["righe"]
    assert [x["spesa"] for x in r] == [False, False, False, True, True, True, True]
    assert r[6]["tipo_cessione"] == "SC" and r[6]["quantita"] is None and r[6]["prezzo_totale"] == -5.0


def test_ricambista_rate_ordini_ddt():
    x = doc(RICAMBISTA)
    assert [(p["scadenza"], p["importo"], p["modalita_nome"]) for p in x["pagamenti"]] == \
        [("2026-12-31", 126.98, "RIBA"), ("2027-01-31", 126.97, "bonifico")]
    assert x["pagamenti"][1]["iban"] == "IT60X0542811101000000123456" and x["netto_a_pagare"] == 253.95
    assert x["ordini"][0]["id_documento"] == "ORD 15" and x["ordini"][0]["righe"] == [1] and x["ddt"][0]["numero"] == "881"


def test_nota_di_credito_td04():
    x = doc(NOTA_CREDITO)
    assert x["nota_credito"] and x["segno"] == -1 and x["tipo_nome"] == "Nota di credito" and x["totale"] == 46.67
    assert x["pagamenti"] == [] and x["netto_a_pagare"] == 46.67 and x["causale"] == "Reso merce"


def test_consulente_ritenuta_cassa_bollo_persona():
    d = L.leggi_fattura(CONSULENTE)
    x = d["documenti"][0]
    assert d["cedente"]["nome"] == "Laura Bianchi" and d["cedente"]["persona"] == "Laura Bianchi"
    assert x["ritenuta"] == 100.0 and x["ritenute"][0]["nome"] == "ritenuta persone fisiche" and x["ritenute"][0]["aliquota"] == 20.0
    assert x["bollo"] == 2.0 and x["cassa"][0]["importo"] == 20.0 and x["totale"] == 636.4
    assert x["netto_a_pagare"] == 536.4 and x["pagamenti"][0]["scadenza"] == "2026-12-30" and x["righe"][0]["ritenuta"]
    assert x["anomalie"] == []                                            # 636.40 = 520 + 114.40 + 2 di bollo


def test_due_ritenute():
    rit = ("<DatiRitenuta><TipoRitenuta>RT01</TipoRitenuta><ImportoRitenuta>40.00</ImportoRitenuta><AliquotaRitenuta>20.00</AliquotaRitenuta>"
           "<CausalePagamento>A</CausalePagamento></DatiRitenuta><DatiRitenuta><TipoRitenuta>RT04</TipoRitenuta><ImportoRitenuta>"
           "16.00</ImportoRitenuta><AliquotaRitenuta>8.00</AliquotaRitenuta><CausalePagamento>R</CausalePagamento></DatiRitenuta>")
    x = doc(fattura_xml(corpo(ritenute=rit, righe=[riga(1, "Provvigioni", "1.00", "200.00", "200.00")],
                              riepiloghi=[riep("22.00", "200.00", "44.00")], totale="244.00", pagamenti=[])))
    assert x["ritenuta"] == 56.0 and [r["nome"] for r in x["ritenute"]] == ["ritenuta persone fisiche", "contributo ENASARCO"]
    assert x["netto_a_pagare"] == 188.0


def test_split_payment():
    x = doc(fattura_xml(corpo(riepiloghi=[riep("22.00", "100.00", "22.00", es="S")], pagamenti=[])))
    assert x["split_payment"] and x["netto_a_pagare"] == 100.0


def test_lotto_di_piu_fatture():
    d = L.leggi_fattura(fattura_xml(corpo(numero="A1"), corpo(numero="A2", data_="2026-12-02")))
    assert [x["numero"] for x in d["documenti"]] == ["A1", "A2"] and d["documenti"][1]["data"] == "2026-12-02"


def test_riepilogo_mancante_si_calcola():
    x = doc(fattura_xml(corpo(riepiloghi=[], totale=None, pagamenti=[])))
    assert x["imponibile"] == 100.0 and x["iva"] == 22.0 and x["totale"] == 122.0
    assert any("riepilogo" in a for a in x["anomalie"])


def test_allegati_ignorati():
    pdf = base64.b64encode(b"%PDF-1.4 " + b"x" * 3000).decode()
    x = doc(fattura_xml(corpo(allegati=f"<Allegati><NomeAttachment>fattura.pdf</NomeAttachment><Attachment>{pdf}</Attachment></Allegati>")))
    assert x["allegati"] == ["fattura.pdf"] and "Attachment" not in json.dumps(x)


@pytest.mark.parametrize("righe,riepiloghi,totale,parola", [
    ([riga(1, "x", "2.00", "10.00", "25.00")], [riep("22.00", "25.00", "5.50")], "30.50", "prezzo totale"),
    ([riga(1, "x", "1.00", "100.00", "100.00")], [riep("22.00", "100.00", "25.00")], "125.00", "imposta"),
    ([riga(1, "x", "1.00", "100.00", "100.00")], [riep("22.00", "150.00", "33.00")], "183.00", "somma delle righe"),
    ([riga(1, "x", "1.00", "100.00", "100.00")], [riep("22.00", "100.00", "22.00")], "130.00", "totale dichiarato"),
    ([riga(1, "x", "1.00", "100.00", "100.00", al="10.00")], [riep("22.00", "100.00", "22.00")], "122.00", "riepilogo"),
])
def test_anomalie_non_bloccano(righe, riepiloghi, totale, parola):
    x = doc(fattura_xml(corpo(righe=righe, riepiloghi=riepiloghi, totale=totale, pagamenti=[])))
    assert any(parola in a for a in x["anomalie"]), x["anomalie"]


def test_rate_che_non_tornano():
    x = doc(fattura_xml(corpo(pagamenti=[pag("TP02", ("MP05", "2026-12-31", "100.00", None, None, None))])))
    assert any("rate" in a for a in x["anomalie"]) and x["netto_a_pagare"] == 100.0


def test_rata_senza_importo_prende_il_netto():
    x = doc(fattura_xml(corpo(pagamenti=["<DatiPagamento><CondizioniPagamento>TP02</CondizioniPagamento><DettaglioPagamento>"
                                         "<ModalitaPagamento>MP05</ModalitaPagamento><DataScadenzaPagamento>2027-01-15</DataScadenzaPagamento>"
                                         "</DettaglioPagamento></DatiPagamento>"])))
    assert x["pagamenti"][0]["importo"] == 122.0 and x["pagamenti"][0]["scadenza"] == "2027-01-15"


@pytest.mark.parametrize("scad,rif,giorni,atteso", [
    ("2027-02-28", None, None, "2027-02-28"),
    (None, "2026-12-01", "30", "2026-12-31"),
    (None, "2026-12-01", "60", "2027-01-30"),
    (None, None, "90", "2027-03-01"),                        # dalla data del documento
    (None, None, None, "2026-12-01"),                        # niente termini: a vista
    ("2027-01-10", "2026-12-01", "30", "2027-01-10"),         # la data scritta vince
])
def test_scadenze_calcolate(scad, rif, giorni, atteso):
    x = doc(fattura_xml(corpo(pagamenti=[pag("TP02", ("MP05", scad, "122.00", None, rif, giorni))])))
    assert x["pagamenti"][0]["scadenza"] == atteso


def test_tre_rate_tp01():
    x = doc(fattura_xml(corpo(righe=[riga(1, "Ponte sollevatore", "1.00", "3000.00", "3000.00")], riepiloghi=[riep("22.00", "3000.00", "660.00")],
                              totale="3660.00", pagamenti=[pag("TP01", ("MP05", "2027-01-31", "1220.00", None, None, None),
                                                                ("MP05", "2027-02-28", "1220.00", None, None, None),
                                                                ("MP05", "2027-03-31", "1220.00", None, None, None))])))
    assert len(x["pagamenti"]) == 3 and x["pagamenti"][0]["condizioni_nome"] == "a rate" and x["anomalie"] == []


def test_anticipo_e_saldo_in_due_blocchi():
    x = doc(fattura_xml(corpo(pagamenti=[pag("TP03", ("MP08", "2026-12-01", "22.00", None, None, None)),
                                         pag("TP02", ("MP05", "2026-12-31", "100.00", None, None, None))])))
    assert [p["condizioni"] for p in x["pagamenti"]] == ["TP03", "TP02"] and x["netto_a_pagare"] == 122.0


@pytest.mark.parametrize("sconti,pu,q,pt", [
    ([("SC", "10.00", None)], "100.00", "1.00", "90.00"),
    ([("SC", "10.00", None), ("SC", "10.00", None)], "100.00", "1.00", "81.00"),
    ([("MG", "5.00", None)], "100.00", "2.00", "210.00"),
    ([("SC", None, "3.50")], "20.00", "3.00", "49.50"),
    ([("SC", "50.00", None), ("MG", None, "1.00")], "10.00", "4.00", "24.00"),
    ([], "0.33333333", "3.00", "1.00"),
])
def test_sconti_e_maggiorazioni_senza_anomalie(sconti, pu, q, pt):
    x = doc(fattura_xml(corpo(righe=[riga(1, "Ricambio", q, pu, pt, sconti=sconti)], riepiloghi=[riep("22.00", pt, f"{float(pt) * 0.22:.2f}")],
                              totale=None, pagamenti=[])))
    assert not [a for a in x["anomalie"] if "prezzo totale" in a]
    assert abs(x["righe"][0]["prezzo_netto_unitario"] - float(pt) / float(q)) < 0.0001


@pytest.mark.parametrize("prefisso", ["p", "ns2", "ns3", "a", "b2b", None])
def test_spazi_dei_nomi(prefisso):
    x = doc(fattura_xml(prefisso=prefisso))
    assert x["numero"] == "FT/123" and x["totale"] == 122.0


def test_fpa12_verso_pa():
    assert L.leggi_fattura(fattura_xml(versione="FPA12"))["formato"] == "FPA12"


def test_iso_8859_1_con_accenti():
    x = fattura_xml(corpo(causale="Così è: più già"), fornitore="Officina Società Ré",
                    dichiarazione='<?xml version="1.0" encoding="ISO-8859-1"?>').encode("latin-1")
    d = L.leggi_fattura(x)
    assert d["cedente"]["nome"] == "Officina Società Ré" and d["documenti"][0]["causale"] == "Così è: più già"


def test_bom_e_spazi_davanti():
    d = L.leggi_fattura(b"\xef\xbb\xbf\n\n  " + fattura_xml().encode())
    assert d["documenti"][0]["numero"] == "FT/123"


def test_numeri_con_spazi_e_virgola():
    x = doc(fattura_xml(corpo(righe=[riga(1, "x", " 1.00 ", "100,00", " 100.00")], riepiloghi=[riep("22.00", "100.00", "22.00")])))
    assert x["righe"][0]["prezzo_unitario"] == 100.0


# ------------------------------------------------------------------ .p7m firmati e base64
def _tlv(tag: int, contenuto: bytes) -> bytes:
    n = len(contenuto)
    if n < 0x80:
        lun = bytes([n])
    else:
        b = n.to_bytes((n.bit_length() + 7) // 8, "big")
        lun = bytes([0x80 | len(b)]) + b
    return bytes([tag]) + lun + contenuto


def p7m(xml: bytes, pezzi: int | None = None, indefinita: bool = False) -> bytes:
    """Busta CAdES (SignedData) con l'XML firmato dentro: OCTET STRING intera, a pezzi o a lunghezza indefinita."""
    oid_sd = bytes.fromhex("06092a864886f70d010702")
    oid_data = bytes.fromhex("06092a864886f70d010701")
    if pezzi:
        figli = b"".join(_tlv(0x04, xml[i:i + pezzi]) for i in range(0, len(xml), pezzi))
        octet = (b"\x24\x80" + figli + b"\x00\x00") if indefinita else _tlv(0x24, figli)
    else:
        octet = _tlv(0x04, xml)
    if indefinita:
        econtent = b"\xa0\x80" + octet + b"\x00\x00"
        info = b"\x30\x80" + oid_data + econtent + b"\x00\x00"
    else:
        info = _tlv(0x30, oid_data + _tlv(0xA0, octet))
    firme = _tlv(0x31, _tlv(0x30, _tlv(0x02, b"\x01") + _tlv(0x04, b"firma-finta" * 30)))
    sd = _tlv(0x30, _tlv(0x02, b"\x01") + _tlv(0x31, b"") + info + _tlv(0xA0, _tlv(0x30, b"certificato" * 40)) + firme)
    return _tlv(0x30, oid_sd + _tlv(0xA0, sd))


@pytest.mark.parametrize("pezzi,indefinita", [(None, False), (1000, False), (512, False), (1000, True), (7, False), (333, True)])
def test_p7m(pezzi, indefinita):
    raw = p7m(RICAMBISTA.encode(), pezzi, indefinita)
    assert raw[0] == 0x30 and raw[1] >= 0x80
    x = doc(raw)
    assert x["numero"] == "2026/FE/0457" and x["totale"] == 253.95


def test_p7m_in_base64():
    raw = base64.encodebytes(p7m(RICAMBISTA.encode(), 1000))
    assert doc(raw)["totale"] == 253.95


def test_xml_in_base64():
    assert doc(base64.b64encode(RICAMBISTA.encode()))["numero"] == "2026/FE/0457"


def test_p7m_con_accenti_spezzati_tra_i_pezzi():
    xml = fattura_xml(corpo(causale="Revisione è ok " * 20), fornitore="Società Più").encode()
    assert doc(p7m(xml, 5))["causale"].startswith("Revisione è ok")


def test_p7m_rovinato():
    with pytest.raises(L.ErroreFattura):
        L.leggi_fattura(b"\x30\x82\x01\x00" + b"\x00" * 50)


@pytest.mark.parametrize("dati,parola", [
    (b"", "vuoto"),
    (b"ciao, questa non e' una fattura", "non è una fattura"),
    (b"<html><body>no</body></html>", "manca FatturaElettronica"),
    (b"<FatturaElettronica><FatturaElettronicaHeader>", "rovinato"),
    (b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><FatturaElettronica/>', "non ammesse"),
    (b'<!DOCTYPE FatturaElettronica SYSTEM "file:///etc/passwd"><FatturaElettronica/>', "non ammesse"),
    (b'<p:FatturaElettronicaSemplificata xmlns:p="x" versione="FSM10"/>', "semplificata"),
    (b'<FatturaElettronica versione="FPR12"><FatturaElettronicaHeader/></FatturaElettronica>', "incompleta"),
])
def test_file_non_validi(dati, parola):
    with pytest.raises(L.ErroreFattura) as e:
        L.leggi_fattura(dati)
    assert parola in str(e.value)


def test_file_troppo_grande():
    with pytest.raises(L.ErroreFattura) as e:
        L.leggi_fattura(b"<" + b"a" * (L.MAX_BYTE + 1))
    assert "troppo grande" in str(e.value)


@pytest.mark.parametrize("sostituisci,parola", [
    ("<Numero>FT/123</Numero>", "numero"),
    ("<TipoDocumento>TD01</TipoDocumento>", "numero, data o tipo"),
    ("<Data>2026-12-01</Data>", "numero, data o tipo"),
])
def test_campi_obbligatori(sostituisci, parola):
    with pytest.raises(L.ErroreFattura) as e:
        L.leggi_fattura(fattura_xml().replace(sostituisci, ""))
    assert parola in str(e.value)


def test_senza_fornitore():
    with pytest.raises(L.ErroreFattura):
        L.leggi_fattura(fattura_xml().replace("<Denominazione>Ricambi Nord S.r.l.</Denominazione>", ""))


def test_fornitore_senza_partita_iva_segnalato():
    x = fattura_xml().replace("<IdFiscaleIVA><IdPaese>IT</IdPaese><IdCodice>01234567897</IdCodice></IdFiscaleIVA>", "", 1)
    assert any("partita IVA" in a for a in doc(x)["anomalie"])


@pytest.mark.parametrize("tipo,nome,segno", [("TD01", "Fattura", 1), ("TD02", "Acconto/anticipo su fattura", 1), ("TD04", "Nota di credito", -1),
                                             ("TD05", "Nota di debito", 1), ("TD06", "Parcella", 1), ("TD24", "Fattura differita", 1),
                                             ("TD25", "Fattura differita (triangolare)", 1), ("TD16", "Integrazione reverse charge interno", 1),
                                             ("TD08", "Nota di credito semplificata", -1), ("TD27", "Autoconsumo o cessione gratuita", 1)])
def test_tipi_documento(tipo, nome, segno):
    x = doc(fattura_xml(corpo(tipo=tipo)))
    assert x["tipo_nome"] == nome and x["segno"] == segno


# le fatture che genera Studio (officina) e il gestionale (vendite) si rileggono uguali: unica fonte
CED = {"denominazione": "WRC Auto srl", "piva": "12345678903", "indirizzo": "Via Milano", "civico": "10", "cap": "20099",
       "comune": "Sesto San Giovanni", "provincia": "MI"}
CESS = {"tipo": "privato", "nome": "Mario", "cognome": "Rossi", "codice_fiscale": "RSSMRA80A01F205X", "indirizzo": "Via Verdi 1",
        "cap": "20099", "comune": "Sesto San Giovanni", "provincia": "MI"}


@pytest.mark.parametrize("importi,regime", [
    ([100], "ordinaria"), ([10.4, 39, 75], "ordinaria"), ([0.01], "ordinaria"), ([1234.56, 0.44], "ordinaria"),
    ([99.99] * 7, "ordinaria"), ([12500], "margine"), ([8900.5], "margine"), ([33.33, 33.33, 33.34], "ordinaria"),
])
def test_rilettura_delle_nostre_fatture(importi, regime):
    xml, _ = F.genera_xml(CED, CESS, {"numero": "9", "data": "2026-12-10", "anno": 2026, "regime": regime, "aliquota": 22,
                                      "importi_netti": True, "righe": [{"descrizione": f"r{i}", "importo": v} for i, v in enumerate(importi)],
                                      "pagamento": "bonifico"})
    d = L.leggi_fattura(xml)
    x = d["documenti"][0]
    t = F.importi({"regime": regime, "aliquota": 22, "importi_netti": True,
                   "righe": [{"descrizione": "x", "importo": v} for v in importi]})
    assert x["totale"] == float(t["totale"]) and x["imponibile"] == float(t["imponibile"]) and x["anomalie"] == []
    assert d["cessionario"]["nome"] == "Mario Rossi" and d["cedente"]["piva"] == "12345678903"
    assert x["pagamenti"][0]["importo"] == float(t["totale"])


@pytest.mark.parametrize("nome", ["RICAMBISTA", "NOTA_CREDITO", "CONSULENTE"])
@pytest.mark.parametrize("forma", ["xml", "p7m", "p7m_pezzi_indefinita", "base64", "latin1_bom"])
def test_ogni_forma_dello_stesso_file_da_lo_stesso_risultato(nome, forma):
    x = globals()[nome]
    raw = {"xml": x.encode(), "p7m": p7m(x.encode()), "p7m_pezzi_indefinita": p7m(x.encode(), 1000, True),
           "base64": base64.b64encode(x.encode()), "latin1_bom": b"\xef\xbb\xbf" + x.encode()}[forma]
    assert L.leggi_fattura(raw) == L.leggi_fattura(x)


# ================================================================== regole del CRM (senza database)
@pytest.mark.parametrize("v,atteso", [
    ("telefono", ("telefono", None)), ("Tel", ("telefono", None)), ("chiamata", ("telefono", None)),
    ("WhatsApp", ("whatsapp", None)), ("wa", ("whatsapp", None)), ("e-mail", ("email", None)), ("mail", ("email", None)),
    ("AutoScout24", ("portale", "AutoScout24")), ("subito.it", ("portale", "Subito")), ("Facebook", ("portale", "Facebook")),
    ("portale", ("portale", None)), ("passaggio in salone", ("salone", None)), ("di persona", ("salone", None)),
    ("", ("salone", None)), (None, ("salone", None)), ("sito web", ("sito", None)), ("modulo", ("sito", None)),
    ("ha chiamato al telefono", ("telefono", None)), ("dal portale autoscout", ("portale", "AutoScout24")),
    ("piccione viaggiatore", ("altro", "piccione viaggiatore")),
])
def test_fonti(v, atteso):
    assert CRM.fonte(v) == atteso


@pytest.mark.parametrize("v,atteso", [("nuovo", "nuovo"), ("Nuova", "nuovo"), ("in corso", "in_corso"), ("in_corso", "in_corso"),
                                      ("trattativa", "in_corso"), ("preventivo", "preventivo"), ("offerta", "preventivo"),
                                      ("vinto", "vinto"), ("venduta", "vinto"), ("chiuso", "vinto"), ("perso", "perso"),
                                      ("Persa", "perso"), ("non interessato", "perso"), ("rinuncia", "perso")])
def test_stati(v, atteso):
    assert CRM.stato(v) == atteso


@pytest.mark.parametrize("v", ["boh", "", None, "123", "aperto chiuso"])
def test_stati_non_validi(v):
    with pytest.raises(D.Errore):
        CRM.stato(v)


def _r(g, h, m=0, mese=12):
    return datetime(2026, mese, g, h, m, tzinfo=ROMA)


@pytest.mark.parametrize("arrivo,entro", [
    (_r(10, 10), _r(10, 12)),                     # di giorno: due ore
    (_r(10, 8), _r(10, 10)),
    (_r(10, 19, 59), _r(10, 21, 59)),
    (_r(10, 21), _r(11, 9)),                      # un'ora prima delle 22, l'altra dopo le 8
    (_r(10, 21, 30), _r(11, 9, 30)),
    (_r(10, 22), _r(11, 10)),                     # di notte: si parte alle 8
    (_r(10, 23, 30), _r(11, 10)),
    (_r(11, 3), _r(11, 10)),
    (_r(11, 7, 59), _r(11, 10)),
    (datetime(2026, 3, 28, 21, 30, tzinfo=ROMA), datetime(2026, 3, 29, 9, 30, tzinfo=ROMA)),   # notte del cambio dell'ora
])
def test_richiamo_entro_due_ore_lavorative(arrivo, entro):
    assert CRM.scadenza_richiamo(arrivo) == entro


def test_richiamo_da_utc():
    assert CRM.scadenza_richiamo(datetime(2026, 12, 10, 9, 0, tzinfo=D.timezone.utc)) == _r(10, 12)


@pytest.mark.parametrize("a,b,uguali", [
    ("Ricambi Nord", "RICAMBI NORD S.R.L.", True), ("Ricambi Nord srl", "Ricambi Nord S.p.A.", True),
    ("Autoricambi Rossi & C. snc", "Rossi Autoricambi", True), ("F.lli Bianchi", "Bianchi", True),
    ("Ricambi Nord", "Ricambi Sud", False), ("Bosch", "Brembo", False), ("", "Brembo", False), (None, None, False),
    ("Società Più Ricambi", "SOCIETA PIU RICAMBI SRL", True), ("Gomme Express", "Gomme", True),
])
def test_stesso_fornitore(a, b, uguali):
    assert CRM.stesso_nome(a, b) is uguali


@pytest.mark.parametrize("args,atteso", [
    (("ricevuta", "FT/123", "2026-12-01", "TD01", {"piva": "IT01234567897"}), "R:01234567897:FT123:2026:F"),
    (("ricevuta", "ft 123", "2026-12-01", "TD01", {"piva": "01234567897"}), "R:01234567897:FT123:2026:F"),
    (("ricevuta", "12", "2026-12-05", "TD04", {"piva": "01234567897"}), "R:01234567897:12:2026:NC"),
    (("ricevuta", "7", "2026-01-05", "TD01", {"codice_fiscale": "bnclra80a41f205x"}), "R:BNCLRA80A41F205X:7:2026:F"),
    (("ricevuta", "7", "2026-01-05", "TD01", {"nome": "Gomme Express S.r.l."}), "R:gommeexpress:7:2026:F"),
    (("emessa", "5/2026", "2026-12-05", "TD01", None), "E:5:2026:F"),
    (("emessa", "5", "2026-12-05", "TD01", None), "E:5:2026:F"),
])
def test_chiave_fattura(args, atteso):
    assert CRM.chiave_fattura(*args) == atteso


@pytest.mark.parametrize("v,atteso", [("14.500", 14500), ("14500", 14500), ("14,5k", 14500), ("15 mila", 15000), (12000, 12000),
                                      ("12.500,50", 12500.5), ("", None), (None, None)])
def test_valore_detto_a_voce(v, atteso):
    assert CRM._valore(v) == atteso


@pytest.mark.parametrize("v", ["tanti", "-100", "99999999999"])
def test_valore_non_valido(v):
    with pytest.raises(D.Errore):
        CRM._valore(v)


@pytest.mark.parametrize("riga_,atteso", [
    ({"pagata": True, "scadenza": "2020-01-01", "direzione": "emessa"}, ("pagata", 0)),
    ({"pagata": False, "scadenza": "2026-12-01", "direzione": "emessa"}, ("scaduta", 11)),
    ({"pagata": False, "scadenza": "2026-12-12", "direzione": "emessa"}, ("da_incassare", 0)),
    ({"pagata": False, "scadenza": "2026-12-20", "direzione": "ricevuta"}, ("da_pagare", 0)),
    ({"pagata": False, "scadenza": None, "direzione": "ricevuta"}, ("da_pagare", 0)),
    ({"pagata": False, "scadenza": date(2026, 12, 11), "direzione": "ricevuta"}, ("scaduta", 1)),
])
def test_stato_della_fattura(riga_, atteso):
    assert CRM._stato_fattura(riga_, date(2026, 12, 12)) == atteso


def test_benvenuto_salone_e_telefono():
    s = CRM._benvenuto("WRC Auto", "Mario Rossi", {"marca": "Volkswagen", "modello": "Golf", "anno": 2019}, None, "salone")
    assert s.startswith("Buongiorno Mario,") and "passato da WRC Auto" in s and "Golf del 2019" in s
    s = CRM._benvenuto("WRC Auto", None, None, "un SUV diesel", "whatsapp")
    assert s.startswith("Buongiorno,") and "ricerca di un SUV diesel" in s


def test_sollecito_testo_una_e_piu_fatture():
    f1 = {"numero": "5/2026", "data": "2026-11-01", "residuo": 122, "scadenza": "2026-11-30"}
    f2 = {"numero": "8/2026", "data": "2026-11-10", "residuo": 50.5, "scadenza": "2026-12-01"}
    t = CRM._testo_sollecito("WRC Auto", "Anna Verdi", [f1])
    assert "Buongiorno Anna" in t and "5/2026 del 01/11/2026" in t and "122,00 €" in t and "30/11/2026" in t
    t = CRM._testo_sollecito("WRC Auto", "Ditta Neri srl", [f1, f2])
    assert "172,50 €" in t and "8/2026" in t and "Ditta Neri srl" in t


# ------------------------------------------------------------------ strumenti dell'assistente
NOMI_CRM = [t[0] for t in CRM.STRUMENTI]


def test_modulo_registrato():
    assert "crm" in M.MODULI and CRM in M.moduli()
    nomi = [t["name"] for t in C.tools()]
    assert set(NOMI_CRM) <= set(nomi) and len(nomi) == len(set(nomi))
    assert C.conferme() >= {"segna_pagata"} and "sollecito" not in C.conferme()
    assert "Clienti e fatture" in M.prompt() and "nuovo_contatto" in M.prompt()


@pytest.mark.parametrize("nome", NOMI_CRM)
def test_strumento_crm_ha_gestore_e_schema(nome):
    t = next(x for x in C.tools() if x["name"] == nome)
    assert nome in C._gestori(lambda *x: None, lambda *x: None) and C.sezione(nome) in ("crm", "fatture")
    s = t["input_schema"]
    for k, v in s.get("properties", {}).items():
        assert v["type"] in ("string", "integer", "number", "boolean"), (k, v)
        if "enum" in v:
            assert len(v["enum"]) == len(set(v["enum"]))
    json.dumps(t)


def test_rotte_del_modulo_nel_sito():
    paths = {getattr(r, "path", None) for r in SA.ROTTE}
    assert {"/api/studio/crm/contatti", "/api/studio/crm/fatture", "/api/studio/crm/fatture/xml", "/api/studio/crm/scadenze",
            "/api/studio/crm/clienti/{id:int}", "/api/studio/crm/fatture/{id:int}/pagata"} <= paths
    assert "studio_crm.js" in M.script() and {n for n, _f in M.controlli()} >= {"crm_richiami", "crm_passi", "crm_fatture"}


def test_js_usa_esc_e_non_manda_da_solo():
    js = open(A.SITE / "studio_crm.js").read() if hasattr(A, "SITE") else open("dealfinder/web/static/scovo/studio_crm.js").read()
    assert "registraTab(\"crm\"" in js and "registraTab(\"fatture\"" in js
    assert "innerHTML" in js and "esc(" in js and "fetch(" not in js and "wa.me" not in js     # i link arrivano dal server
    # ogni ${...} nell'HTML passa da esc/eur2/sicuro/quando/giorno o è HTML costruito qui
    sporchi = [m for m in re.findall(r"\$\{([^}]*)\}", js) if re.fullmatch(r"\s*[a-z]\.[a-z_]+\s*", m)]
    assert not sporchi, sporchi


# ------------------------------------------------------------------ Fatture in Cloud: documenti ricevuti (risposte finte)
class _Risp:
    def __init__(self, status, dati):
        self.status_code, self._d = status, dati
        self.content = json.dumps(dati).encode()

    def json(self):
        return self._d


class _ClientFinto:
    def __init__(self, pagine, status=200):
        self.pagine, self.status, self.chiamate = pagine, status, []

    def request(self, metodo, url, headers=None, params=None, **kw):
        self.chiamate.append((metodo, url, dict(params or {}), headers))
        if self.status != 200:
            return _Risp(self.status, {"error": {"message": "Unauthorized token"}})
        if url.endswith("/user/companies"):
            return _Risp(200, {"data": {"companies": [{"id": 77, "name": "WRC"}]}})
        tipo, p = params["type"], params["page"]
        dati = self.pagine.get(tipo, [])
        return _Risp(200, {"data": dati[p - 1] if p <= len(dati) else [], "current_page": p, "last_page": max(1, len(dati))})


def _fic(i, tipo="expense", **kw):
    d = {"id": i, "type": tipo, "entity": {"name": "Ricambi Nord S.r.l.", "vat_number": "01234567897", "tax_code": "01234567897"},
         "date": "2026-12-01", "invoice_number": f"FT/{i}", "amount_net": 100.0, "amount_vat": 22.0, "amount_gross": 122.0,
         "amount_withholding_tax": 0, "amount_other_withholding_tax": 0, "e_invoice": True,
         "items_list": [{"code": "OC90", "name": "Filtro olio", "qty": 2, "net_price": 50.0, "vat": {"value": 22}}],
         "payments_list": [{"amount": 122.0, "due_date": "2026-12-31", "status": "not_paid"}]}
    d.update(kw)
    return d


def test_fic_ricevute_pagine_e_filtri():
    cl = _ClientFinto({"expense": [[_fic(1), _fic(2)], [_fic(3)]], "passive_credit_note": [[_fic(9, "passive_credit_note")]]})
    out = F.FattureInCloudProvider("tok-finto", client=cl).ricevute("2026-11-01")
    assert [d["numero"] for d in out] == ["FT/1", "FT/2", "FT/3", "FT/9"] and out[3]["nota_credito"] and out[3]["segno"] == -1
    lista = [c for c in cl.chiamate if "received_documents" in c[1]]
    assert lista[0][1] == "https://api-v2.fattureincloud.it/c/77/received_documents"
    assert lista[0][2]["q"] == "date >= '2026-11-01'" and lista[0][2]["fieldset"] == "detailed"
    assert all(c[3]["Authorization"] == "Bearer tok-finto" for c in cl.chiamate) and len(lista) == 3


def test_fic_ricevute_azienda_indicata_e_data_strana():
    cl = _ClientFinto({"expense": [[_fic(1)]]})
    F.FattureInCloudProvider("55:tok", client=cl).ricevute("1 OR 1=1")
    assert all("/c/55/" in c[1] for c in cl.chiamate) and "q" not in cl.chiamate[0][2]


def test_fic_ricevute_errore_chiaro():
    with pytest.raises(F.Errore) as e:
        F.FattureInCloudProvider("1:tok", client=_ClientFinto({}, status=401)).ricevute()
    assert "401" in e.value.motivo and "Unauthorized" in e.value.motivo


def test_fic_normalizzazione():
    d = F.ricevuta_da_fic(_fic(5, amount_withholding_tax=10, amount_gross=122.0,
                               payments_list=[{"amount": 56, "due_date": "2026-12-31", "status": "paid", "paid_date": "2026-12-20"},
                                              {"amount": 56, "due_date": "2027-01-31", "status": "not_paid"}]), "fic:77")
    assert d["provider_id"] == "fic:77:5" and d["ritenuta"] == 10 and d["netto_a_pagare"] == 112
    assert d["righe"][0]["prezzo_totale"] == 100 and d["righe"][0]["codice"] == "OC90"
    assert d["pagamenti"][0]["pagata"] and d["pagamenti"][0]["pagata_il"] == "2026-12-20" and not d["pagamenti"][1]["pagata"]


def test_fic_dati_sporchi():
    d = F.ricevuta_da_fic({"id": 1, "date": "2026-12-01", "invoice_number": None, "amount_gross": "abc", "items_list": [None, {"qty": "x"}],
                           "payments_list": ["?"], "entity": None}, "fic:1")
    assert d["totale"] == 0 and d["numero"] == "1" and len(d["righe"]) == 1 and d["pagamenti"] == []


def test_ricevute_senza_chiave(monkeypatch):
    monkeypatch.delenv("FATTURA_API_KEY", raising=False)
    with pytest.raises(F.Errore):
        F.ricevute()


def test_ricevute_finto(monkeypatch):
    monkeypatch.setenv("FATTURA_API_KEY", "finto")
    monkeypatch.setattr(F._FINTO, "ricevute_finte", [_fic(1, date="2026-10-01"), _fic(2)])
    assert [d["numero"] for d in F.ricevute("2026-11-01")] == ["FT/2"]


# ================================================================== parte 2: Postgres vero
_PG: dict = {}


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_crm_prova")
        if db is not None:
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, role TEXT, active BOOLEAN DEFAULT true, "
                       "permessi TEXT[] DEFAULT '{studio}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro Salone', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)                 # 12/12: tutte le migrazioni di gestionale e Studio (074-084)
            pg_vero.migra(db, "079_studio_crm.sql")                    # idempotente
        _PG["db"] = db
    return _PG["db"]


def _pulisci(db):
    for t in ("studio_crm_eventi", "studio_fatture", "studio_trattative", "studio_crm_stato", "studio_ore", "studio_righe",
              "studio_ordini", "studio_agenda", "studio_lavori", "studio_veicoli", "studio_clienti", "studio_ricambi", "studio_avvisi",
              "studio_azioni", "studio_conversazioni", "studio_impostazioni", "gestionale_pratica_documenti", "gestionale_pratiche",
              "gestionale_auto", "gestionale_pratica_saloni", "gestionale_pratica_numeri"):
        db.execute(f"DELETE FROM {t}")


@pytest.fixture
def db(monkeypatch):
    d = _db()
    if d is None:
        pytest.skip("Postgres non disponibile")
    _pulisci(d)
    monkeypatch.delenv("FATTURA_API_KEY", raising=False)
    monkeypatch.delenv(CRM.SALONE_RICEVUTE_ENV, raising=False)
    return d


def _auto(db, did=1, marca="Volkswagen", modello="Golf", anno=2019, prezzo=15900, targa=None, stato="in_vendita"):
    return db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, anno, km, prezzo, targa, stato) VALUES "
                      "(%s, %s, %s, %s, 60000, %s, %s, %s) RETURNING id", (did, marca, modello, anno, prezzo, targa, stato)).fetchone()["id"]


def _salone_fiscale(db, did=1, piva="12345678903"):
    db.execute("INSERT INTO gestionale_pratica_saloni (dealer_id, ragione_sociale, piva, indirizzo, civico, cap, comune, provincia) "
               "VALUES (%s, 'WRC Auto srl', %s, 'Via Milano', '10', '20099', 'Sesto San Giovanni', 'MI') "
               "ON CONFLICT (dealer_id) DO NOTHING", (did, piva))


def _ordine(db, did=1, fornitore="Ricambi Nord", righe=None, stato="inviato", giorni=5):
    righe = righe or [{"descrizione": "Pastiglie freno anteriori Brembo", "codice": "P85020", "quantita": 2, "costo": 38.25},
                      {"descrizione": "Disco freno anteriore", "codice": "09.A535.11", "quantita": 2, "costo": 36.00},
                      {"descrizione": "Olio motore 5W30", "codice": "OL5W30", "quantita": 5, "costo": 8.20}]
    return db.execute("INSERT INTO studio_ordini (dealer_id, fornitore, stato, righe, inviato_il) VALUES (%s, %s, %s, %s, %s) RETURNING id",
                      (did, fornitore, stato, json.dumps(righe), datetime(2026, 11, 28, 9, 0, tzinfo=ROMA) - timedelta(days=giorni))).fetchone()["id"]


def _fattura_officina(db, did=1, telefono="333 1234567"):
    """Una scheda di officina fatturata come la fa Studio (XML generato, numerazione del salone)."""
    _salone_fiscale(db, did)
    l = D.apri_lavoro(db, did, {"descrizione": "Tagliando", "cliente": "Mario Rossi", "telefono": telefono, "targa": "AB123CD"})
    D.aggiungi_riga(db, did, {"lavoro_id": l["numero"], "descrizione": "Tagliando completo", "prezzo": 200, "tipo": "altro"})
    c = D.trova_cliente(db, did, "Mario Rossi")
    D.salva_cliente(db, did, {"id": c["id"], "codice_fiscale": "RSSMRA80A01F205X", "indirizzo": "Via Verdi 1", "cap": "20099",
                              "comune": "Sesto San Giovanni", "provincia": "MI"})
    f = D.fattura_lavoro(db, did, {"lavoro_id": l["numero"]})
    assert f["ok"], f
    return l, f, c


# ------------------------------------------------------------------ contatti e trattative
def test_migrazione_idempotente(db):
    from tests import pg_vero
    pg_vero.migra(db, "079_studio_crm.sql")
    n = db.execute("SELECT count(*) AS n FROM pg_tables WHERE tablename IN ('studio_trattative','studio_fatture','studio_crm_eventi','studio_crm_stato')").fetchone()["n"]
    assert n == 4


def test_arrivato_un_cliente_in_salone(db):
    g = _auto(db, targa="GG123HH")
    o = CRM.nuovo_contatto(db, 1, {"nome": "Mario Rossi", "telefono": "333 1234567", "auto": "golf"})
    assert o["ok"] and o["fonte"] == "salone" and o["auto"] == "Volkswagen Golf del 2019"
    assert o["whatsapp"].startswith("https://wa.me/393331234567?text=Buongiorno%20Mario") and "richiamare_entro" not in o
    t = db.execute("SELECT * FROM studio_trattative WHERE id=%s", (o["trattativa_id"],)).fetchone()
    assert t["stato"] == "nuovo" and t["gestionale_auto_id"] == g and t["richiamato_il"]                # in salone = già parlato
    ev = [e["tipo"] for e in db.execute("SELECT tipo FROM studio_crm_eventi WHERE cliente_id=%s ORDER BY id", (o["cliente_id"],)).fetchall()]
    assert ev == ["contatto", "messaggio"]


def test_contatto_da_whatsapp_da_richiamare(db):
    o = CRM.nuovo_contatto(db, 1, {"nome": "Anna", "telefono": "3471112233", "fonte": "whatsapp", "interesse": "SUV diesel sotto 20.000",
                                   "note": "ha una Punto da dare dentro"})
    assert o["richiamare_entro"] and "ricerca di SUV diesel" in o["testo"]
    t = CRM.trattative(db, 1, {"stato": "da_richiamare"})["trattative"]
    assert len(t) == 1 and t[0]["fonte"] == "whatsapp" and t[0]["richiamare_entro"]
    assert any(e["tipo"] == "nota" for e in CRM.scheda_cliente(db, 1, {"cliente_id": o["cliente_id"]})["eventi"])


def test_contatto_dal_portale_auto_sconosciuta(db):
    o = CRM.nuovo_contatto(db, 1, {"nome": "Luca", "telefono": "3400000001", "fonte": "AutoScout24", "auto": "Ferrari Testarossa"})
    assert o["auto"] is None and o["interesse"] == "Ferrari Testarossa" and "salvata come ricerca" in o["nota"]
    t = CRM.trattative(db, 1, {})["trattative"][0]
    assert t["fonte_nome"] == "AutoScout24" and t["interesse"] == "Ferrari Testarossa"


def test_contatto_doppio_non_raddoppia(db):
    g = _auto(db)
    a = CRM.nuovo_contatto(db, 1, {"nome": "Mario Rossi", "telefono": "3331234567", "auto_id": g, "fonte": "telefono"})
    b = CRM.nuovo_contatto(db, 1, {"telefono": "+39 333 123 4567", "auto_id": g, "fonte": "whatsapp", "valore": 15000})
    assert b["gia_in_corso"] and a["trattativa_id"] == b["trattativa_id"] and b["cliente"] == "Mario Rossi"
    assert db.execute("SELECT count(*) AS n FROM studio_trattative").fetchone()["n"] == 1
    assert db.execute("SELECT valore FROM studio_trattative").fetchone()["valore"] == 15000


@pytest.mark.parametrize("a,parola", [({}, "nome o il telefono"), ({"email": "x@y.it"}, "nome o il telefono"),
                                      ({"nome": "A", "email": "non-email"}, "email"), ({"nome": "A", "auto_id": 999999}, "stock"),
                                      ({"nome": "A", "quando": "quando capita"}, "data"), ({"nome": "A", "valore": "tanti"}, "valore")])
def test_contatto_errori(db, a, parola):
    with pytest.raises(D.Errore) as e:
        CRM.nuovo_contatto(db, 1, a)
    assert parola in str(e.value)


def test_contatto_senza_telefono_niente_link(db):
    o = CRM.nuovo_contatto(db, 1, {"nome": "Signor Senza Numero", "fonte": "salone"})
    assert o["whatsapp"] is None and o["email"] is None and "non ha telefono" in o["manca"]


def test_contatto_auto_di_un_altro_salone(db):
    g2 = _auto(db, did=2, marca="Fiat", modello="Panda")
    with pytest.raises(D.Errore):
        CRM.nuovo_contatto(db, 1, {"nome": "X", "auto_id": g2})


def test_aggiorna_trattativa_passo_stato_nota(db):
    o = CRM.nuovo_contatto(db, 1, {"nome": "Paolo Neri", "telefono": "3209998877", "fonte": "telefono"})
    r = CRM.aggiorna_trattativa(db, 1, {"cliente": "Paolo Neri", "richiamato": True, "prossimo_passo": "Prova su strada",
                                        "quando": "2026-12-20 10:30", "nota": "vuole il cambio automatico"})
    t = r["trattativa"]
    assert t["stato"] == "in_corso" and t["prossimo_passo"] == "Prova su strada" and "T10:30" in t["prossimo_il"]
    r = CRM.aggiorna_trattativa(db, 1, {"trattativa_id": o["trattativa_id"], "stato": "preventivo", "valore": "14.500"})
    assert r["trattativa"]["stato"] == "preventivo" and r["trattativa"]["valore"] == 14500
    r = CRM.aggiorna_trattativa(db, 1, {"trattativa_id": o["trattativa_id"], "fatto": True})
    assert r["trattativa"]["prossimo_passo"] is None
    r = CRM.aggiorna_trattativa(db, 1, {"trattativa_id": o["trattativa_id"], "stato": "perso", "motivo": "preso altrove"})
    assert r["trattativa"]["stato"] == "perso" and r["trattativa"]["chiuso_il"] and r["trattativa"]["motivo_perso"] == "preso altrove"
    tipi = [e["tipo"] for e in CRM.scheda_cliente(db, 1, {"cliente_id": o["cliente_id"]})["eventi"]]
    assert {"richiamo", "passo", "nota", "stato"} <= set(tipi)


def test_vinto_suggerisce_la_vendita(db):
    g = _auto(db)
    o = CRM.nuovo_contatto(db, 1, {"nome": "Gino", "telefono": "3311111111", "auto_id": g})
    r = CRM.aggiorna_trattativa(db, 1, {"trattativa_id": o["trattativa_id"], "stato": "vinto"})
    assert "vendi_auto" in r["suggerimento"]
    sc = CRM.scheda_cliente(db, 1, {"cliente_id": o["cliente_id"]})
    assert sc["auto"][0]["come"] == "comprata da noi" and sc["auto"][0]["auto_id"] == g


@pytest.mark.parametrize("a,parola", [({"cliente": "Nessuno"}, "non trovo"), ({"trattativa_id": 99999}, "non trovata"),
                                      ({"trattativa_id": "abc"}, "non valido"), ({"cliente": "Paolo"}, "cambiare"),
                                      ({"cliente": "Paolo", "stato": "boh"}, "stato")])
def test_aggiorna_trattativa_errori(db, a, parola):
    CRM.nuovo_contatto(db, 1, {"nome": "Paolo", "telefono": "3209998877"})
    with pytest.raises(D.Errore) as e:
        CRM.aggiorna_trattativa(db, 1, a)
    assert parola in str(e.value)


def test_trattative_filtri_e_conteggi(db):
    for i, (n, s) in enumerate([("A", None), ("B", "in_corso"), ("C", "preventivo"), ("D", "vinto"), ("E", "perso")]):
        o = CRM.nuovo_contatto(db, 1, {"nome": f"Cliente {n}", "telefono": f"33300000{i}0", "fonte": "telefono"})
        if s:
            CRM.aggiorna_trattativa(db, 1, {"trattativa_id": o["trattativa_id"], "stato": s})
    t = CRM.trattative(db, 1, {})
    assert len(t["trattative"]) == 3 and t["conteggi"] == {"nuovo": 1, "in_corso": 1, "preventivo": 1, "vinto": 1, "perso": 1}
    assert len(CRM.trattative(db, 1, {"stato": "tutte"})["trattative"]) == 5
    assert [x["cliente"] for x in CRM.trattative(db, 1, {"stato": "vinto"})["trattative"]] == ["Cliente D"]
    assert [x["cliente"] for x in CRM.trattative(db, 1, {"stato": "tutte", "testo": "cliente c"})["trattative"]] == ["Cliente C"]
    assert CRM.trattative(db, 2, {"stato": "tutte"})["trattative"] == []


def test_scheda_cliente_tutto(db):
    l, f, c = _fattura_officina(db)
    CRM.nuovo_contatto(db, 1, {"telefono": "3331234567", "fonte": "telefono", "interesse": "una Panda per la figlia"})
    D.crea_appuntamento(db, 1, {"quando": "2026-12-20 09:00", "titolo": "Revisione", "cliente": "Mario Rossi", "telefono": "3331234567"})
    CRM.messaggio(db, 1, {"cliente_id": c["id"], "testo": "La sua auto è pronta"})
    sc = CRM.scheda_cliente(db, 1, {"cliente": "Mario Rossi"})
    assert sc["cliente"]["nome"] == "Mario Rossi" and sc["veicoli"][0]["targa"] == "AB123CD"
    assert sc["lavori"][0]["numero"] == l["numero"] and sc["lavori"][0]["totale"] == 244
    assert sc["fatture"][0]["direzione"] == "emessa" and sc["fatture"][0]["totale"] == 244 and sc["da_incassare"] == 244
    assert sc["appuntamenti"][0]["titolo"] == "Revisione" and sc["trattative"][0]["interesse"] == "una Panda per la figlia"
    assert {m["testo"] for m in sc["messaggi"]} >= {"La sua auto è pronta"}
    assert {s["tipo"] for s in sc["storico"]} >= {"lavoro", "appuntamento", "fattura", "contatto", "messaggio"}
    with pytest.raises(D.Errore):
        CRM.scheda_cliente(db, 2, {"cliente_id": c["id"]})                 # l'altro salone non lo vede


# ------------------------------------------------------------------ richiami e passi (avvisi)
def _contatto_alle(db, quando_, did=1, nome="Lia", tel="3470000001", fonte="telefono"):
    o = CRM.nuovo_contatto(db, did, {"nome": nome, "telefono": tel, "fonte": fonte})
    db.execute("UPDATE studio_trattative SET creato=%s WHERE id=%s", (quando_, o["trattativa_id"]))
    return o


def test_avviso_richiamo_dopo_due_ore(db):
    o = _contatto_alle(db, _r(10, 10))
    assert CRM.controllo_richiami(db, 1, _r(10, 11, 59)) == 0
    assert CRM.controllo_richiami(db, 1, _r(10, 12, 1)) == 1
    assert CRM.controllo_richiami(db, 1, _r(10, 15)) == 0                   # niente doppioni
    a = db.execute("SELECT * FROM studio_avvisi WHERE chiave=%s", (f"richiamo:{o['trattativa_id']}",)).fetchone()
    assert a["urgente"] and "Richiama Lia" in a["titolo"] and a["dati"]["whatsapp"].startswith("https://wa.me/39347")
    assert a["dati"]["link"] == "tel:+393470000001"


def test_avviso_richiamo_la_notte_non_conta(db):
    _contatto_alle(db, _r(10, 21, 30))
    assert CRM.controllo_richiami(db, 1, _r(11, 9)) == 0                    # mezz'ora prima delle 22, un'ora e mezza dopo le 8
    assert CRM.controllo_richiami(db, 1, _r(11, 9, 31)) == 1


def test_avviso_richiamo_non_per_chi_e_gia_richiamato_o_in_salone(db):
    o = _contatto_alle(db, _r(10, 9))
    CRM.aggiorna_trattativa(db, 1, {"trattativa_id": o["trattativa_id"], "richiamato": True})
    _contatto_alle(db, _r(10, 9), nome="Bea", tel="3470000002", fonte="salone")
    assert CRM.controllo_richiami(db, 1, _r(10, 18)) == 0


def test_automazioni_di_notte_tacciono(db):
    _contatto_alle(db, _r(10, 9))
    assert SA.automazioni(db, 1, _r(10, 23), cacce=False) == 0
    assert SA.automazioni(db, 1, _r(11, 8, 5), cacce=False) >= 1          # alle 8 arriva
    assert db.execute("SELECT count(*) AS n FROM studio_avvisi WHERE chiave LIKE 'richiamo:%%'").fetchone()["n"] == 1


def test_avviso_passo_scaduto_e_spostato(db):
    o = CRM.nuovo_contatto(db, 1, {"nome": "Ugo", "telefono": "3489999999", "fonte": "salone", "prossimo_passo": "Mandare il preventivo",
                                   "quando": "2026-12-10 15:00"})
    assert CRM.controllo_passi(db, 1, _r(10, 14, 59)) == 0
    assert CRM.controllo_passi(db, 1, _r(10, 15, 1)) == 1
    assert CRM.controllo_passi(db, 1, _r(10, 16)) == 0
    CRM.aggiorna_trattativa(db, 1, {"trattativa_id": o["trattativa_id"], "quando": "2026-12-11 10:00"})
    assert CRM.controllo_passi(db, 1, _r(11, 10, 30)) == 1                  # spostato: avviso nuovo
    a = D.avvisi_nuovi(db, 1)
    assert any("Mandare il preventivo: Ugo" == x["titolo"] for x in a)
    CRM.aggiorna_trattativa(db, 1, {"trattativa_id": o["trattativa_id"], "stato": "vinto"})
    db.execute("UPDATE studio_trattative SET prossimo_il=%s", (_r(12, 9),))
    assert CRM.controllo_passi(db, 1, _r(12, 10)) == 0                      # chiusa: niente passi


def test_avvisi_isolati_tra_saloni(db):
    _contatto_alle(db, _r(10, 9), did=2, nome="Di altri", tel="3470000099")
    assert CRM.controllo_richiami(db, 1, _r(10, 18)) == 0 and CRM.controllo_richiami(db, 2, _r(10, 18)) == 1


# ------------------------------------------------------------------ fatture emesse (officina) e scadenzario
def test_fattura_officina_nell_elenco_unico(db):
    l, f, c = _fattura_officina(db)
    out = CRM.fatture(db, 1, {"filtro": "da_incassare"})
    assert out["trovate"] == 1 and out["da_incassare"] == 244
    x = out["fatture"][0]
    assert x["origine"] == "officina" and x["numero"] == f["numero"] and x["controparte"] == "Mario Rossi" and x["iva"] == 44
    assert x["stato"] in ("da_incassare", "scaduta") and x["cliente_id"] == c["id"]
    assert CRM.allinea(db, 1) == 0                                          # una volta sola
    assert CRM.fatture(db, 2, {})["fatture"] == []


def test_pagato_in_officina_vale_qui_e_viceversa(db):
    l, f, c = _fattura_officina(db)
    CRM.allinea(db, 1)
    db.execute("UPDATE studio_lavori SET pagato=true")
    assert CRM.fatture(db, 1, {"filtro": "pagate"})["trovate"] == 1
    db.execute("UPDATE studio_lavori SET pagato=false")
    fid = CRM.fatture(db, 1, {})["fatture"][0]["id"]
    CRM.segna_pagata(db, 1, {"fattura_id": fid, "pagata": False})
    assert CRM.fatture(db, 1, {"filtro": "da_incassare"})["trovate"] == 1
    CRM.segna_pagata(db, 1, {"fattura_id": fid})
    assert db.execute("SELECT pagato FROM studio_lavori").fetchone()["pagato"] is True


def test_vendita_auto_dal_gestionale(db):
    _salone_fiscale(db)
    g = _auto(db, marca="Audi", modello="A3", stato="venduta")
    xml, nome = F.genera_xml(CED, {**CESS, "nome": "Giulia", "cognome": "Verdi", "codice_fiscale": "VRDGLI85M41F205Z"},
                             {"numero": "3", "data": "2026-12-02", "anno": 2026, "regime": "margine", "righe": [{"descrizione": "Audi A3", "importo": 18500}]})
    p = db.execute("INSERT INTO gestionale_pratiche (dealer_id, auto_id, fattura_regime, fattura_anno, fattura_numero, fattura_data) "
                   "VALUES (1, %s, 'margine', 2026, 3, '2026-12-02') RETURNING id", (g,)).fetchone()["id"]
    db.execute("INSERT INTO gestionale_pratica_documenti (pratica_id, dealer_id, tipo, nome, mime, contenuto) VALUES (%s, 1, 'fattura_xml', %s, "
               "'application/xml', %s)", (p, nome, xml.encode()))
    c = D.salva_cliente(db, 1, {"nome": "Giulia Verdi", "codice_fiscale": "VRDGLI85M41F205Z"})["cliente"]
    x = CRM.fatture(db, 1, {"filtro": "emesse"})["fatture"][0]
    assert x["origine"] == "vendita" and x["totale"] == 18500 and x["iva"] == 0 and x["controparte"] == "Giulia Verdi"
    assert x["pagata"] and x["cliente_id"] == c["id"] and x["numero"] == "3/2026"


def test_fattura_a_mano_e_doppione(db):
    o = CRM.crea_fattura(db, 1, {"direzione": "emessa", "numero": "B12", "data": "2026-12-01", "cliente": "Banco Ricambi",
                                 "imponibile": 100, "scadenza": "2026-12-15"})
    f = o["fattura"]
    assert f["iva"] == 22 and f["totale"] == 122 and f["scadenza"] == "2026-12-15" and f["origine"] == "manuale"
    with pytest.raises(D.Errore):
        CRM.crea_fattura(db, 1, {"direzione": "emessa", "numero": "B12", "data": "2026-12-03", "cliente": "Altro", "totale": 50})
    o = CRM.crea_fattura(db, 1, {"direzione": "ricevuta", "numero": "77", "fornitore": "Gommista Sud", "totale": 61, "aliquota": 22,
                                 "pagata": True})
    assert o["fattura"]["imponibile"] == 50 and o["fattura"]["pagata"]


@pytest.mark.parametrize("a,parola", [({}, "emessa"), ({"direzione": "ricevuta"}, "numero"), ({"direzione": "ricevuta", "numero": "1"}, "fornitore"),
                                      ({"direzione": "ricevuta", "numero": "1", "fornitore": "X"}, "importo"),
                                      ({"direzione": "ricevuta", "numero": "1", "fornitore": "X", "imponibile": 100, "iva": 10, "totale": 500}, "totale"),
                                      ({"direzione": "ricevuta", "numero": "1", "fornitore": "X", "totale": 10, "ordine_id": 999999}, "ordine"),
                                      ({"direzione": "ricevuta", "numero": "1", "fornitore": "X", "totale": "abc"}, "totale")])
def test_fattura_a_mano_errori(db, a, parola):
    with pytest.raises(D.Errore) as e:
        CRM.crea_fattura(db, 1, a)
    assert parola in str(e.value)


def _oggi():
    return D.ora().date()


def test_scadenzario_settimana_e_mese(db):
    oggi = _oggi()
    fine_sett = oggi + timedelta(days=6 - oggi.weekday())
    fine_mese = date(oggi.year + (oggi.month == 12), oggi.month % 12 + 1, 1) - timedelta(days=1)
    base = {"direzione": "ricevuta", "fornitore": "Fornitore Uno", "aliquota": 0}
    CRM.crea_fattura(db, 1, {**base, "numero": "1", "totale": 100, "scadenza": (oggi - timedelta(days=3)).isoformat()})   # scaduta
    CRM.crea_fattura(db, 1, {**base, "numero": "2", "totale": 200, "scadenza": fine_sett.isoformat()})
    CRM.crea_fattura(db, 1, {**base, "numero": "3", "totale": 400, "scadenza": (fine_mese + timedelta(days=40)).isoformat()})
    CRM.crea_fattura(db, 1, {"direzione": "emessa", "cliente": "Cliente Due", "numero": "E1", "totale": 1000, "aliquota": 0,
                             "scadenza": oggi.isoformat()})
    CRM.crea_fattura(db, 1, {**base, "numero": "4", "totale": 300, "scadenza": oggi.isoformat(), "pagata": True})
    s = CRM.scadenze(db, 1, {"periodo": "settimana"})
    assert s["da_pagare"]["nel_periodo"] == 200 and s["da_pagare"]["scaduto"] == 100 and s["da_pagare"]["totale"] == 300
    assert s["da_incassare"]["totale"] == 1000 and s["saldo"] == 700 and s["al"] == fine_sett.isoformat()
    m = CRM.scadenze(db, 1, {"periodo": "mese"})
    assert m["da_pagare"]["totale"] == 300 and m["al"] == fine_mese.isoformat()
    assert CRM.scadenze(db, 1, {"giorni": 400})["da_pagare"]["totale"] == 700
    assert CRM.scadenze(db, 2, {"periodo": "mese"})["da_pagare"]["totale"] == 0


def test_elenco_filtri(db):
    oggi = _oggi()
    CRM.crea_fattura(db, 1, {"direzione": "ricevuta", "numero": "1", "fornitore": "Ricambi Nord srl", "totale": 100,
                             "scadenza": (oggi - timedelta(days=1)).isoformat()})
    CRM.crea_fattura(db, 1, {"direzione": "ricevuta", "numero": "2", "fornitore": "Gomme Sud", "totale": 50})
    CRM.crea_fattura(db, 1, {"direzione": "emessa", "numero": "3", "cliente": "Pippo", "totale": 70, "pagata": True})
    n = lambda **a: CRM.fatture(db, 1, a)["trovate"]
    assert (n(), n(filtro="da_pagare"), n(filtro="scadute"), n(filtro="pagate"), n(filtro="emesse"), n(filtro="ricevute")) == (3, 2, 1, 1, 1, 2)
    assert n(fornitore="ricambi nord") == 1 and n(fornitore="gomme") == 1 and n(filtro="da saldare") == 2 and n(filtro="boh") == 3
    f = CRM.fatture(db, 1, {"filtro": "scadute"})["fatture"][0]
    assert f["stato"] == "scaduta" and f["giorni_ritardo"] == 1 and f["stato_nome"] == "scaduta"


# ------------------------------------------------------------------ fatture ricevute: XML, ordini, nota di credito
def test_import_xml_ricambista_con_ordine(db):
    _salone_fiscale(db)
    oid = _ordine(db)
    o = CRM.importa_xml(db, 1, RICAMBISTA.encode())
    assert o["ok"] and o["direzione"] == "ricevuta" and o["fornitore"] == "Ricambi Nord S.r.l."
    x = o["importate"][0]
    assert x["totale"] == 253.95 and len(x["scadenze"]) == 2 and x["ordine_id"] == oid
    diff = {d["tipo"]: d for d in x["differenze"]}
    assert set(diff) == {"prezzo"} and diff["prezzo"]["codice"] == "09A53511" and diff["prezzo"]["differenza"] == 5.0   # 2 x (38.50 - 36.00)
    av = [a for a in D.avvisi_nuovi(db, 1) if a["tipo"] == "ricambi"]
    assert av and "1 differenza" in av[0]["titolo"] and "ordinato a 36,00 €" in av[0]["testo"]
    f = CRM.fattura(db, 1, {"fattura_id": x["fattura_id"]})["fattura"]
    assert f["ordine"]["id"] == oid and f["righe"][0]["codice"] == "P85020" and f["scarica"].endswith("/xml")
    assert f["residuo"] == 253.95 and f["scadenza"] == "2026-12-31" and f["controllo"]["riferimenti_ordine"] == ["ORD 15"]
    assert CRM.importa_xml(db, 1, RICAMBISTA.encode())["gia_presenti"][0]["fattura_id"] == x["fattura_id"]   # una volta sola


def test_pezzo_non_ordinato_e_quantita_in_piu(db):
    _ordine(db, righe=[{"descrizione": "Pastiglie freno anteriori Brembo", "codice": "P85020", "quantita": 1, "costo": 38.25}])
    x = CRM.importa_xml(db, 1, RICAMBISTA.encode())["importate"][0]
    tipi = sorted(d["tipo"] for d in x["differenze"])
    assert tipi == ["non_ordinato", "non_ordinato", "quantita"]               # dischi e olio non ordinati, 2 pastiglie invece di 1
    assert CRM.fatture(db, 1, {"filtro": "differenze"})["trovate"] == 1


def test_fornitore_mai_ordinato_niente_confronto(db):
    _ordine(db, fornitore="Altro Fornitore")
    x = CRM.importa_xml(db, 1, CONSULENTE.encode())["importate"][0]
    assert x["differenze"] == [] and x["netto"] == 536.4
    f = CRM.fatture(db, 1, {"fornitore": "bianchi"})["fatture"][0]
    assert f["ritenuta"] == 100 and f["totale"] == 636.4 and f["residuo"] == 536.4


def test_ordine_di_un_altro_salone_non_si_confronta(db):
    _ordine(db, did=2)
    x = CRM.importa_xml(db, 1, RICAMBISTA.encode())["importate"][0]
    assert x["differenze"] == [] and x["ordine_id"] is None


def test_nota_di_credito_riduce_il_dovuto(db):
    CRM.importa_xml(db, 1, RICAMBISTA.encode())
    o = CRM.importa_xml(db, 1, NOTA_CREDITO.encode())
    x = o["importate"][0]
    assert x["tipo"] == "TD04" and x["totale"] == -46.67 and x["netto"] == -46.67
    s = CRM.scadenze(db, 1, {"giorni": 400})
    assert round(s["da_pagare"]["totale"], 2) == round(253.95 - 46.67, 2)
    assert CRM.fatture(db, 1, {"filtro": "da_pagare"})["da_pagare"] == round(253.95 - 46.67, 2)


def test_lotto_importato_tutto(db):
    x = fattura_xml(corpo(numero="L1"), corpo(numero="L2"), corpo(numero="L3", tipo="TD04", pagamenti=[]))
    o = CRM.importa_xml(db, 1, p7m(x.encode(), 1000))
    assert [i["numero"] for i in o["importate"]] == ["L1", "L2", "L3"] and o["importate"][2]["totale"] == -122


def test_fattura_intestata_ad_altri_avvisa(db):
    _salone_fiscale(db)
    o = CRM.importa_xml(db, 1, fattura_xml(cliente_piva="99999999999", cliente="Altra Ditta").encode())
    assert o["ok"] and "Altra Ditta" in o["avvertenze"][0]


def test_nostra_fattura_ricaricata_e_emessa(db):
    l, f, c = _fattura_officina(db)
    xml, _n = D.fattura_xml(db, 1, l["id"])
    o = CRM.importa_xml(db, 1, xml.encode())
    assert o["direzione"] == "emessa" and o["gia_presenti"] and not o["importate"]        # è già quella dell'officina


@pytest.mark.parametrize("dati", [b"", b"non e' xml", b"<html/>", b'<!DOCTYPE x [<!ENTITY a "b">]><x/>'])
def test_import_file_sbagliati(db, dati):
    with pytest.raises(D.Errore):
        CRM.importa_xml(db, 1, dati)


def test_xml_salvato_senza_allegati(db):
    pdf = base64.b64encode(b"%PDF" * 500).decode()
    x = fattura_xml(corpo(allegati=f"<Allegati><NomeAttachment>a.pdf</NomeAttachment><Attachment>{pdf}</Attachment></Allegati>"))
    fid = CRM.importa_xml(db, 1, x.encode())["importate"][0]["fattura_id"]
    salvato, nome = CRM.xml_fattura(db, 1, fid)
    assert "Allegati" not in salvato and "FT/123" in salvato and nome == "fattura_FT_123.xml"
    assert CRM.xml_fattura(db, 2, fid) is None


# ------------------------------------------------------------------ ingresso per il modulo posta (email, WhatsApp)
def test_importa_fattura_xml_dalla_posta(db):
    o = CRM.importa_fattura_xml(db, 1, {"xml": RICAMBISTA, "nome": "IT01234567897_00A1B.xml", "origine": "email"})
    assert o["ok"] and o["id"] and o["nuove"] == 1 and not o["gia_presente"] and o["errore"] is None
    assert o["controparte"] == "Ricambi Nord S.r.l." and o["direzione"] == "ricevuta"
    f = CRM.fattura(db, 1, {"fattura_id": o["id"]})["fattura"]
    assert f["controllo"]["arrivata_da"] == "email" and f["origine"] == "xml"
    o2 = CRM.importa_fattura_xml(db, 1, {"xml": p7m(RICAMBISTA.encode(), 1000), "nome": "x.xml.p7m", "origine": "whatsapp"})
    assert o2["ok"] and o2["gia_presente"] and o2["id"] == o["id"]
    assert CRM.importa_fattura_xml(db, 2, {"xml": RICAMBISTA, "origine": "gmail"})["id"] != o["id"]     # ogni salone la sua


@pytest.mark.parametrize("a", [{}, {"xml": ""}, {"xml": None}, {"xml": 5}, {"xml": "<html/>", "origine": "email"},
                               {"xml": "non sono una fattura", "origine": "boh"}, "non un dict"])
def test_importa_fattura_xml_errori_senza_eccezioni(db, a):
    o = CRM.importa_fattura_xml(db, 1, a)
    assert o["ok"] is False and o["id"] is None and o["errore"]


# ------------------------------------------------------------------ pagata (con conferma) e solleciti
def test_segna_pagata_a_rate(db):
    fid = CRM.importa_xml(db, 1, RICAMBISTA.encode())["importate"][0]["fattura_id"]
    out = CRM.segna_pagata(db, 1, {"fattura_id": fid, "rata": 0, "data": "2026-12-30"})
    assert not out["pagata"] and out["residuo"] == 126.97 and out["scadenza"] == "2027-01-31"
    out = CRM.segna_pagata(db, 1, {"fattura_id": fid, "rata": 1})
    assert out["pagata"] and out["residuo"] == 0
    with pytest.raises(D.Errore):
        CRM.segna_pagata(db, 1, {"fattura_id": fid})                          # già pagata
    with pytest.raises(D.Errore):
        CRM.segna_pagata(db, 1, {"fattura_id": fid, "pagata": False, "rata": 7})


def test_segna_pagata_con_conferma_dell_assistente(db):
    CRM.importa_xml(db, 1, RICAMBISTA.encode())
    a = C.prepara_azione(db, 1, "segna_pagata", {"numero": "2026/FE/0457", "fornitore": "Ricambi Nord"})
    assert a["in_attesa_conferma"] and "segno pagata la fattura 2026/FE/0457 di Ricambi Nord S.r.l." in a["riassunto"]
    assert CRM.fatture(db, 1, {"filtro": "pagate"})["trovate"] == 0           # non ancora
    assert C.decidi(db, {"id": 2}, a["azione_id"], True)["ok"] is False      # un altro salone non conferma
    out = C.decidi(db, {"id": 1, "role": "commerciante"}, a["azione_id"], True)
    assert out["ok"] and "segnata pagata" in out["risposta"] and out["aggiorna"] == ["fatture"]
    assert CRM.fatture(db, 1, {"filtro": "pagate"})["trovate"] == 1


@pytest.mark.parametrize("a,parola", [({"numero": "nonesiste"}, "non trovo"), ({}, "numero"), ({"fattura_id": 999999}, "non trovata")])
def test_segna_pagata_prepara_errori(db, a, parola):
    out = C.prepara_azione(db, 1, "segna_pagata", a)
    assert parola in out["errore"]


def test_numero_ambiguo_chiede_di_chi(db):
    CRM.crea_fattura(db, 1, {"direzione": "ricevuta", "numero": "10", "fornitore": "Alfa", "totale": 10})
    CRM.crea_fattura(db, 1, {"direzione": "ricevuta", "numero": "10", "fornitore": "Beta", "totale": 20})
    with pytest.raises(D.Errore) as e:
        CRM.trova_fattura(db, 1, {"numero": "10"})
    assert "Alfa" in str(e.value) and "Beta" in str(e.value)
    assert CRM.trova_fattura(db, 1, {"numero": "10", "fornitore": "beta"})["totale"] == 20


def test_sollecito_per_cliente_con_piu_fatture(db):
    oggi = _oggi()
    c = D.salva_cliente(db, 1, {"nome": "Ditta Neri srl", "telefono": "3381234567", "email": "neri@example.it"})["cliente"]
    for n, imp in (("21", 100), ("22", 50)):
        CRM.crea_fattura(db, 1, {"direzione": "emessa", "numero": n, "cliente": "Ditta Neri srl", "totale": imp, "aliquota": 0,
                                 "data": (oggi - timedelta(days=60)).isoformat(), "scadenza": (oggi - timedelta(days=30)).isoformat()})
    o = CRM.sollecito(db, 1, {"cliente": "Ditta Neri"})
    assert o["ok"] and o["cliente"] == "Ditta Neri srl" and "150,00 €" in o["testo"]
    assert o["whatsapp"].startswith("https://wa.me/393381234567") and o["email"].startswith("mailto:neri@example.it")
    assert db.execute("SELECT min(solleciti) AS n FROM studio_fatture").fetchone()["n"] == 1
    assert any(e["tipo"] == "sollecito" for e in CRM.scheda_cliente(db, 1, {"cliente_id": c["id"]})["eventi"])


def test_sollecito_senza_telefono_e_niente_da_sollecitare(db):
    assert CRM.sollecito(db, 1, {})["ok"] is False
    oggi = _oggi()
    CRM.crea_fattura(db, 1, {"direzione": "emessa", "numero": "30", "cliente": "Senza Numero", "totale": 10, "aliquota": 0,
                             "scadenza": (oggi - timedelta(days=2)).isoformat()})
    o = CRM.sollecito(db, 1, {})
    assert o["ok"] and o["whatsapp"] is None and "non ha telefono" in o["manca"]


def test_sollecito_errori(db):
    fid = CRM.importa_xml(db, 1, RICAMBISTA.encode())["importate"][0]["fattura_id"]
    with pytest.raises(D.Errore) as e:
        CRM.sollecito(db, 1, {"fattura_id": fid})
    assert "emesse" in str(e.value)
    o = CRM.crea_fattura(db, 1, {"direzione": "emessa", "numero": "31", "cliente": "Pagatore", "totale": 10, "pagata": True})
    with pytest.raises(D.Errore):
        CRM.sollecito(db, 1, {"fattura_id": o["fattura_id"]})


def test_avvisi_fatture_scadute_e_da_pagare(db):
    # unione ondata 3: il controllo "gira" ieri alle 10 (di giorno e già passato a qualsiasi ora si lanci il test: con
    # oggi alle 10 dopo mezzanotte gli avvisi avevano quando nel futuro e avvisi_nuovi non li dava)
    oggi = _oggi() - timedelta(days=1)
    adesso = datetime.combine(oggi, datetime.min.time(), ROMA).replace(hour=10)
    D.salva_cliente(db, 1, {"nome": "Cliente Moroso", "telefono": "3390000000"})
    CRM.crea_fattura(db, 1, {"direzione": "emessa", "numero": "40", "cliente": "Cliente Moroso", "totale": 300, "aliquota": 0,
                             "scadenza": (oggi - timedelta(days=5)).isoformat()})
    CRM.crea_fattura(db, 1, {"direzione": "ricevuta", "numero": "41", "fornitore": "Ricambi Nord", "totale": 80,
                             "scadenza": (oggi + timedelta(days=2)).isoformat()})
    CRM.crea_fattura(db, 1, {"direzione": "ricevuta", "numero": "42", "fornitore": "Lontano", "totale": 80,
                             "scadenza": (oggi + timedelta(days=20)).isoformat()})
    assert CRM.controllo_fatture(db, 1, adesso) == 2
    assert CRM.controllo_fatture(db, 1, adesso) == 0
    av = {a["titolo"]: a for a in D.avvisi_nuovi(db, 1)}
    t = next(k for k in av if "Cliente Moroso" in k)
    assert "300,00 €" in t and av[t]["dati"]["whatsapp"].startswith("https://wa.me/393390000000")
    assert any("Da pagare: Ricambi Nord" in k for k in av)


# ------------------------------------------------------------------ scarico dal programma delle fatture (finto)
def test_scarico_ricevute_solo_per_il_salone_della_chiave(db, monkeypatch):
    monkeypatch.setenv("FATTURA_API_KEY", "finto")
    oggi = _oggi().isoformat()
    monkeypatch.setattr(F._FINTO, "ricevute_finte", [_fic(1, date=oggi), _fic(2, type="passive_credit_note", amount_gross=24.4, amount_net=20,
                                                                               amount_vat=4.4, payments_list=[], date=oggi)])
    with pytest.raises(D.Errore):
        CRM.scarica_ricevute(db, 1)                                          # nessun salone legato alla chiave
    monkeypatch.setenv(CRM.SALONE_RICEVUTE_ENV, "1")
    with pytest.raises(D.Errore):
        CRM.scarica_ricevute(db, 2)                                          # mai le fatture di WRC nell'altro salone
    _ordine(db, righe=[{"descrizione": "Filtro olio", "codice": "OC90", "quantita": 2, "costo": 45}], giorni=0)
    o = CRM.scarica_ricevute(db, 1)
    assert len(o["nuove"]) == 2 and o["nuove"][0]["differenze"] == 1         # filtro a 50 invece di 45
    assert CRM.scarica_ricevute(db, 1)["gia_presenti"] == 2
    assert CRM.fatture(db, 1, {"filtro": "ricevute"})["trovate"] == 2 and CRM.fatture(db, 2, {})["trovate"] == 0
    # lo stesso documento caricato anche come XML non si raddoppia (stesso fornitore, numero e anno)
    assert CRM.importa_xml(db, 1, fattura_xml(corpo(numero="FT/1", data_=oggi)).encode())["gia_presenti"]


def test_scarico_automatico_ogni_qualche_ora(db, monkeypatch):
    monkeypatch.setenv("FATTURA_API_KEY", "finto")
    monkeypatch.setenv(CRM.SALONE_RICEVUTE_ENV, "1")
    monkeypatch.setattr(F._FINTO, "ricevute_finte", [_fic(5, date=_oggi().isoformat())])
    adesso = D.ora()
    assert CRM.controllo_scarico(db, 1, adesso) == 1
    monkeypatch.setattr(F._FINTO, "ricevute_finte", [_fic(5, date=_oggi().isoformat()), _fic(6, date=(_oggi() - timedelta(days=45)).isoformat())])
    assert CRM.controllo_scarico(db, 1, adesso) == 0                         # appena fatto: aspetta
    db.execute("UPDATE studio_crm_stato SET ricevute_il = now() - interval '7 hours'")
    assert CRM.controllo_scarico(db, 1, adesso) == 1 and CRM.controllo_scarico(db, 2, adesso) == 0
    assert CRM._info_crm(db, 1, {})["scarico_attivo"] and not CRM._info_crm(db, 2, {})["scarico_attivo"]


def test_scarico_dopo_mesi_di_errori_non_perde_fatture(db, monkeypatch):
    """Collegamento fermo da mesi (chiave scaduta): ogni giro a vuoto sposta ricevute_il, ma le fatture di quei mesi arrivano lo stesso."""
    monkeypatch.setenv(CRM.SALONE_RICEVUTE_ENV, "1")
    monkeypatch.setenv("FATTURA_API_KEY", "fattureincloud:1:tok")
    with pytest.raises(D.Errore):
        CRM.scarica_ricevute(db, 1, provider=F.FattureInCloudProvider("1:tok", client=_ClientFinto({}, status=403)))
    monkeypatch.setenv("FATTURA_API_KEY", "finto")
    monkeypatch.setattr(F._FINTO, "ricevute_finte", [_fic(7, date=(_oggi() - timedelta(days=100)).isoformat())])
    assert len(CRM.scarica_ricevute(db, 1)["nuove"]) == 1


def test_scarico_pagamenti_gia_fatti(db, monkeypatch):
    monkeypatch.setenv("FATTURA_API_KEY", "finto")
    monkeypatch.setenv(CRM.SALONE_RICEVUTE_ENV, "1")
    monkeypatch.setattr(F._FINTO, "ricevute_finte", [_fic(8, payments_list=[{"amount": 122, "due_date": "2026-12-10", "status": "paid",
                                                                             "paid_date": "2026-12-09"}])])
    CRM.scarica_ricevute(db, 1)
    f = CRM.fatture(db, 1, {})["fatture"][0]
    assert f["pagata"] and f["pagata_il"] == "2026-12-09"


def test_scarico_errore_del_fornitore(db, monkeypatch):
    monkeypatch.setenv("FATTURA_API_KEY", "fattureincloud:1:tok")
    monkeypatch.setenv(CRM.SALONE_RICEVUTE_ENV, "1")
    prov = F.FattureInCloudProvider("1:tok", client=_ClientFinto({}, status=403))
    with pytest.raises(D.Errore) as e:
        CRM.scarica_ricevute(db, 1, provider=prov)
    assert "403" in str(e.value)
    assert db.execute("SELECT ricevute_esito FROM studio_crm_stato").fetchone()["ricevute_esito"].startswith("errore")


# ------------------------------------------------------------------ assistente (modello finto) e API
class _B:
    def __init__(self, **kw):
        self.__dict__.update(kw)

    def model_dump(self):
        return dict(self.__dict__)


def _risposta(blocchi, stop):
    import types
    return types.SimpleNamespace(content=blocchi, stop_reason=stop, usage=types.SimpleNamespace(input_tokens=5, output_tokens=5))


def test_assistente_nuovo_contatto(db):
    _auto(db, marca="Fiat", modello="500", anno=2021)
    copione = [_risposta([_B(type="tool_use", id="t1", name="nuovo_contatto",
                             input={"nome": "Sara Galli", "telefono": "3456789012", "auto": "fiat 500"})], "tool_use"),
               _risposta([_B(type="text", text="Fatto, il benvenuto è pronto: lo mandi tu con un tocco.")], "end_turn")]
    out = C.chiedi(db, {"id": 1, "role": "commerciante"}, "mi è appena arrivata Sara Galli, 3456789012, per la 500",
                   crea=lambda **kw: copione.pop(0))
    assert out["passi"] == ["nuovo_contatto"] and out["aggiorna"] == ["crm"]
    assert out["link"][0]["tipo"] == "whatsapp" and out["link"][0]["url"].startswith("https://wa.me/393456789012")


def _client(db, chi):
    prima = (A.connect, A.richiede)

    def richiede(request, permesso):
        assert permesso == "studio"
        if chi["id"] == 99:
            A.err(403, "Il tuo account non ha accesso a questa sezione")
        return {"id": chi["id"], "role": "commerciante"}
    A.connect, A.richiede = (lambda: db), richiede
    return TestClient(Starlette(routes=list(SA.ROTTE), exception_handlers={A.HTTPError: A.http_error})), prima


def test_api_completa_e_isolamento(db):
    chi = {"id": 1}
    c, prima = _client(db, chi)
    try:
        r = c.post("/api/studio/crm/contatti", json={"nome": "Elena", "telefono": "3471234567", "fonte": "whatsapp"})
        assert r.status_code == 200 and r.json()["whatsapp"].startswith("https://wa.me/"), r.text
        tid, cid = r.json()["trattativa_id"], r.json()["cliente_id"]
        assert c.get("/api/studio/crm/trattative").json()["trattative"][0]["cliente"] == "Elena"
        r = c.post(f"/api/studio/crm/trattative/{tid}", json={"stato": "preventivo", "prossimo_passo": "Richiamare", "quando": "2026-12-20 11:00"})
        assert r.json()["trattativa"]["stato"] == "preventivo"
        assert c.post(f"/api/studio/crm/clienti/{cid}/nota", json={"nota": "<b>vuole</b> il gancio"}).json()["ok"]
        sc = c.get(f"/api/studio/crm/clienti/{cid}").json()
        assert any(e["testo"] == "<b>vuole</b> il gancio" for e in sc["eventi"])              # testo così com'è: la pagina fa esc()
        r = c.post("/api/studio/crm/fatture/xml", content=p7m(RICAMBISTA.encode(), 1000))
        assert r.status_code == 200 and r.json()["importate"][0]["totale"] == 253.95, r.text
        fid = r.json()["importate"][0]["fattura_id"]
        assert c.get(f"/api/studio/crm/fatture/{fid}").json()["fattura"]["numero"] == "2026/FE/0457"
        x = c.get(f"/api/studio/crm/fatture/{fid}/xml")
        assert x.status_code == 200 and x.headers["content-type"].startswith("application/xml") and b"2026/FE/0457" in x.content
        assert c.get("/api/studio/crm/scadenze?periodo=mese").status_code == 200
        assert c.get("/api/studio/crm/fatture?filtro=da_pagare").json()["trovate"] == 1
        assert c.post(f"/api/studio/crm/fatture/{fid}/pagata", json={"rata": 0}).json()["residuo"] == 126.97
        r = c.post("/api/studio/crm/fatture", json={"direzione": "emessa", "numero": "Z1", "cliente": "Elena", "totale": 100,
                                                     "scadenza": "2020-01-01"})
        zid = r.json()["fattura_id"]
        s = c.post(f"/api/studio/crm/fatture/{zid}/sollecito", json={}).json()
        assert s["whatsapp"].startswith("https://wa.me/393471234567")
        assert c.get("/api/studio/crm/info").json()["scarico_attivo"] is False
        assert c.post("/api/studio/crm/fatture/scarica", json={}).status_code == 400
        # errori chiari
        assert c.post("/api/studio/crm/fatture/xml", content=b"").status_code == 400
        assert c.post("/api/studio/crm/fatture/xml", content=b"<html/>").json()["ok"] is False
        assert c.post("/api/studio/crm/contatti", json={}).status_code == 400
        assert c.post("/api/studio/crm/contatti", content=b"{rotto").status_code == 400
        assert c.post("/api/studio/crm/contatti", json={"_id": 5, "nome": "X", "telefono": "3400000000"}).status_code == 200
        assert c.get("/api/studio/crm/fatture/99999999999999999999999").status_code == 404
        # l'altro salone non vede né tocca niente
        chi["id"] = 2
        assert c.get("/api/studio/crm/trattative?stato=tutte").json()["trattative"] == []
        assert c.get(f"/api/studio/crm/clienti/{cid}").status_code == 400
        assert c.post(f"/api/studio/crm/trattative/{tid}", json={"stato": "perso"}).status_code == 400
        assert c.get(f"/api/studio/crm/fatture/{fid}").status_code == 400
        assert c.get(f"/api/studio/crm/fatture/{fid}/xml").status_code == 404
        assert c.post(f"/api/studio/crm/fatture/{fid}/pagata", json={}).status_code == 400
        assert c.post(f"/api/studio/crm/fatture/{zid}/sollecito", json={}).status_code == 400
        assert c.get("/api/studio/crm/fatture").json()["trovate"] == 0
        assert c.get("/api/studio/crm/scadenze").json()["da_pagare"]["totale"] == 0
        chi["id"] = 99
        assert c.get("/api/studio/crm/trattative").status_code == 403
        assert c.post("/api/studio/crm/fatture/xml", content=RICAMBISTA.encode()).status_code == 403
        chi["id"] = 1
        assert c.get(f"/api/studio/crm/trattative").json()["trattative"][0]["stato"] == "preventivo"     # non è cambiata
    finally:
        A.connect, A.richiede = prima


def test_api_file_troppo_grande(db):
    c, prima = _client(db, {"id": 1})
    try:
        r = c.post("/api/studio/crm/fatture/xml", content=b"<" + b"x" * (CRM.FILE_MAX + 10))
        assert r.status_code == 413
    finally:
        A.connect, A.richiede = prima


def test_pagina_carica_lo_script_del_modulo(db):
    c, prima = _client(db, {"id": 1})
    try:
        r = c.get("/studio")
        assert r.status_code == 200 and "/studio/pacco.js?v=" in r.text and "studio_crm.js" in c.get("/studio/pacco.js").text
    finally:
        A.connect, A.richiede = prima


# ================================================================== 12/12: moduli tolleranti (database senza 079/081)
def test_strumenti_uniti_senza_tabelle_dei_moduli():
    """nuovo_contatto (crm) e promemoria (notifiche) sono gli unici strumenti con quei nomi: su un database con solo
    le tabelle di base di Studio (074) fanno comunque la parte di base (rubrica, nota, benvenuto; avviso nella pagina)."""
    from tests import pg_vero
    from dealfinder.web import studio_notifiche as N
    db = pg_vero.nuovo_db("studio_crm_senza_moduli")
    if db is None:
        pytest.skip("Postgres non disponibile")
    db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, role TEXT, active BOOLEAN DEFAULT true, "
               "permessi TEXT[] DEFAULT '{studio}')")
    db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it')")
    pg_vero.migra(db, *pg_vero.MIGRAZIONI_GESTIONALE, "074_studio.sql")
    o = CRM.nuovo_contatto(db, 1, {"nome": "Mario Rossi", "telefono": "333 1234567", "interesse": "una Golf"})
    assert o["ok"] and o["trattativa_id"] is None and o["nuovo"] is True and "grazie%20per%20essere%20passato" in o["whatsapp"]
    nota = db.execute("SELECT note FROM studio_clienti").fetchone()["note"]
    assert "passato in salone: cerca una Golf" in nota
    p = N.crea_promemoria(db, 1, {"testo": "chiamare il carrozziere", "quando": "2020-01-01 08:00"})
    assert p["ok"] and "pagina" in p["notifica"]
    assert db.execute("SELECT count(*) AS n FROM studio_avvisi WHERE tipo='promemoria'").fetchone()["n"] == 1


def test_contatto_unito_nota_datata_e_doppione(db):
    """Il nuovo_contatto unico fa anche quello che faceva l'assistente: nota datata sulla scheda del cliente (in coda
    alle note che c'erano), "nuovo" falso per un cliente già in rubrica, benvenuto con cosa cerca."""
    D.salva_cliente(db, 1, {"nome": "Marco Bianchi", "telefono": "333 4445566", "note": "vecchio cliente"})
    o = CRM.nuovo_contatto(db, 1, {"nome": "Marco Bianchi", "telefono": "333 4445566", "interesse": "la Golf"})
    assert o["nuovo"] is False and o["trattativa_id"] and "intanto cerchiamo per lei la Golf" in o["testo"]
    note = db.execute("SELECT note FROM studio_clienti WHERE id=%s", (o["cliente_id"],)).fetchone()["note"]
    assert note.startswith("vecchio cliente\n") and "passato in salone: cerca la Golf" in note
    o = CRM.nuovo_contatto(db, 1, {"nome": "Anna Neri", "telefono": "3471112233", "fonte": "whatsapp"})
    assert o["nuovo"] is True
    assert "contatto da WhatsApp" in db.execute("SELECT note FROM studio_clienti WHERE id=%s", (o["cliente_id"],)).fetchone()["note"]
