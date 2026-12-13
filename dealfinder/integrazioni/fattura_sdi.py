"""Fattura elettronica della vendita di un'auto usata (29/11, servizio "Pratica completa" del gestionale).

    genera_xml(cedente, cessionario, documento) -> (xml: str, nome_file: str)     FatturaPA FPR12 (privati)
    valida_struttura(xml) -> list[str]                                         errori trovati ([] = va bene)
    invia(xml, provider=None) -> {"provider", "id", "stato"}                   invio allo SDI tramite fornitore
    stato(id, provider=None) -> {"stato", "ricevuta": bytes|None, "nome_ricevuta"}
    ricevute(dal=None, provider=None) -> list[dict]                            fatture RICEVUTE dai fornitori (12/12, CRM)

Due regimi (scelti dal commerciante per ogni auto):
  "margine"   auto comprata da un privato (o da chi applicava il margine): regime del margine, art. 36 DL 41/1995.
              Fattura SENZA IVA esposta: AliquotaIVA 0.00, Natura N5 ("regime del margine / IVA non esposta in
              fattura"), RiferimentoNormativo "Regime del margine - beni usati - art. 36 DL 41/1995". L'IVA sul margine
              la calcola il commerciante nella liquidazione: in fattura non compare.
  "ordinaria" auto comprata con fattura e IVA detratta: IVA ordinaria esposta (22%), prezzo del contratto = IVA inclusa.

Formato (Specifiche tecniche FatturaPA, Allegato A vers. 1.9, Agenzia delle Entrate; schema v1.2.2): radice
p:FatturaElettronica versione="FPR12", namespace http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.2, figli
senza prefisso. Privato senza partita IVA: solo CodiceFiscale, CodiceDestinatario "0000000" (la fattura resta nel suo
cassetto fiscale; la copia di cortesia la dà il commerciante). Controlli dello SDI che rifacciamo qui: 00421 (Imposta =
Imponibile x Aliquota, +-1 cent), 00422 (Imponibile = somma PrezzoTotale, +-1 euro), 00423 (PrezzoTotale = PrezzoUnitario
x Quantita, +-1 cent), Natura obbligatoria con aliquota 0 e vietata con aliquota > 0. I testi si limitano ai caratteri
Latin-1 (i tipi "Latin" dello schema): il trattino lungo "–" diventa "-", "€" diventa "EUR".
Lo schema XSD ufficiale non è nel repo e il sito fatturapa.gov.it non era raggiungibile da qui: valida_struttura
controlla ordine, presenza e formato degli elementi che generiamo e i totali. Prima di usarlo con i clienti, provare
un file nel "controllo file" del portale Fatture e Corrispettivi o nel programma del commercialista.

Fornitori: una sola chiave, FATTURA_API_KEY (il servizio web è al limite di variabili):
  "fattureincloud:<token>"               → Fatture in Cloud API v2, prima azienda del token
  "fattureincloud:<id_azienda>:<token>"  → Fatture in Cloud, azienda indicata
  "finto"                                → finto (prove e test, nessuna rete)
  qualsiasi altra chiave                 → Fatture in Cloud, prima azienda
Senza chiave: il commerciante scarica l'XML e lo carica nel suo programma di fatturazione (o lo dà al commercialista).

Fatture in Cloud API v2 (lette il 29/11 su developers.fattureincloud.it e negli SDK ufficiali):
  base https://api-v2.fattureincloud.it, header Authorization: Bearer <token>
  GET  /user/companies                                     → data.companies[].id
  GET  /c/{cid}/info/vat_types                             → data[]: id, value, ei_type (natura), description
  POST /c/{cid}/issued_documents                           {"data": {"type": "invoice", "entity": {...}, "date",
        "number", "e_invoice": true, "ei_data": {"vat_kind": "I", "payment_method": "MP05"}, "items_list": [...]}}
  POST /c/{cid}/issued_documents/{id}/e_invoice/send       {"data": {}} → invio allo SDI
  GET  /c/{cid}/issued_documents/{id}?fieldset=detailed    → data.ei_status (sent, accepted, discarded, ...)
Fatture in Cloud ricrea l'XML dai dati: per questo invia(xml) rilegge il NOSTRO XML (unica fonte) e manda gli stessi
valori. DA VERIFICARE alla prima prova vera: che sull'account esista un'aliquota 0% con natura N5 (se manca va creata
in Fatture in Cloud, "Regime del margine"); che il numero passato non vada in conflitto con la numerazione già usata
sull'account; i valori esatti di ei_status.

Fatture ricevute (12/12, Studio CRM fatture), stessa chiave; serve il permesso di LETTURA dei documenti ricevuti
(scope received_documents:r) sul token:
  GET  /c/{cid}/received_documents?type=expense|passive_credit_note&fieldset=detailed&page=N&per_page=50
       &sort=date&q=date >= 'AAAA-MM-GG'                   → data[]: id, type, entity{name, vat_number, tax_code},
       date, invoice_number, amount_net, amount_vat, amount_withholding_tax, amount_other_withholding_tax,
       amount_gross, e_invoice, items_list[{code, name, qty, net_price, vat{value}}], payments_list[{amount,
       due_date, paid_date, status}]; paginazione current_page/last_page.
  Le fatture elettroniche che arrivano dallo SDI compaiono tra le spese ("documenti ricevuti") solo dopo che sono
  state registrate in Fatture in Cloud (a mano o con la registrazione automatica delle fatture ricevute, da attivare
  nelle impostazioni dell'account). DA VERIFICARE alla prima prova vera: nomi esatti dei campi e il filtro q.

Dati personali (nome e codice fiscale dell'acquirente): mai nei log. Nei log solo fornitore, id, numero, esito.
"""
from __future__ import annotations

import base64
import logging
import os
import re
import secrets
import threading
import xml.etree.ElementTree as ET

from decimal import ROUND_HALF_UP, Decimal

log = logging.getLogger("gestionale.fattura")

NS = "http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.2"
NS_DS = "http://www.w3.org/2000/09/xmldsig#"
NS_XSI = "http://www.w3.org/2001/XMLSchema-instance"
DICITURA_MARGINE = "Regime del margine – beni usati – art. 36 DL 41/1995"        # come si mostra (PDF, pagina)
RIF_MARGINE = "Regime del margine - beni usati - art. 36 DL 41/1995"           # nell'XML (solo Latin-1)
ALIQUOTA_ORDINARIA = Decimal("22")
MODALITA = {"contanti": "MP01", "assegno": "MP02", "assegno_circolare": "MP03", "bonifico": "MP05",
            "carta": "MP08", "finanziamento": "MP05", "misto": "MP05"}
TIPI_DOCUMENTO = ("TD01", "TD04")         # fattura, nota di credito (12/12, Studio officina)
TIMEOUT_S = 60
BASE_FIC = "https://api-v2.fattureincloud.it"


def _xml_sicuro(xml):
    """ondata4-sicurezza: XML dall'esterno (risposte dello SDI) senza DOCTYPE/entità."""
    from .. import xml_sicuro as XS
    return XS.fromstring(xml)

class Errore(Exception):
    def __init__(self, motivo: str, status: int | None = None):
        super().__init__(motivo)
        self.motivo, self.status = motivo, status


# ------------------------------------------------------------------ utilità
def _d(v) -> Decimal:
    return Decimal(str(v if v not in (None, "") else 0))


def _2(v) -> str:
    return str(_d(v).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


_SOSTITUZIONI = {"–": "-", "—": "-", "‘": "'", "’": "'", "“": '"', "”": '"', "€": "EUR", "…": "...", "•": "-"}


def latino(s, n: int | None = None) -> str:
    """Solo caratteri Basic Latin + Latin-1 Supplement (i tipi "Latin" dello schema), spazi ripuliti."""
    t = "".join(_SOSTITUZIONI.get(c, c) for c in str(s or ""))
    t = "".join(c for c in t if 32 <= ord(c) <= 126 or 160 <= ord(c) <= 255)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:n] if n else t


def scorpora(lordo, aliquota=ALIQUOTA_ORDINARIA) -> tuple[Decimal, Decimal]:
    """(imponibile, imposta) da un prezzo IVA inclusa: imposta = imponibile x aliquota arrotondata, +-1 cent."""
    lordo, a = _d(lordo), _d(aliquota)
    imp = (lordo * 100 / (100 + a)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return imp, (lordo - imp).quantize(Decimal("0.01"))


def progressivo(anno: int, numero: int) -> str:
    """Progressivo del file (5 caratteri alfanumerici) e di invio: diverso per ogni anno/numero del commerciante."""
    v = (int(anno) % 100) * 100000 + int(numero)
    cifre = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    out = ""
    while v:
        v, r = divmod(v, 36)
        out = cifre[r] + out
    return out.rjust(5, "0")[-5:]


def _sub(padre, nome: str, testo=None):
    el = ET.SubElement(padre, nome)
    if testo is not None:
        el.text = str(testo)
    return el


def _sede(padre, s: dict) -> None:
    sede = _sub(padre, "Sede")
    _sub(sede, "Indirizzo", latino(s.get("indirizzo"), 60))
    if s.get("civico"):
        _sub(sede, "NumeroCivico", latino(s["civico"], 8))
    _sub(sede, "CAP", re.sub(r"\D", "", str(s.get("cap") or ""))[:5])
    _sub(sede, "Comune", latino(s.get("comune"), 60))
    if (s.get("nazione") or "IT") == "IT" and s.get("provincia"):
        _sub(sede, "Provincia", latino(s["provincia"], 2).upper())
    _sub(sede, "Nazione", (s.get("nazione") or "IT").upper()[:2])


# ------------------------------------------------------------------ generazione
def importi(documento: dict) -> dict:
    """Totali del documento: righe (PrezzoUnitario), imponibile, imposta, totale, aliquota, natura."""
    margine = documento.get("regime", "margine") == "margine"
    aliquota = Decimal("0") if margine else _d(documento.get("aliquota") or ALIQUOTA_ORDINARIA)
    # 12/12 (Studio): con "importi_netti" gli importi delle righe sono IVA esclusa e l'imposta si calcola una volta
    # sul totale (come i totali della scheda di officina): niente scorporo riga per riga che, su tante righe, sposta
    # l'imposta di più di un centesimo (scarto 00421).
    netti = bool(documento.get("importi_netti")) and not margine
    righe = []
    for r in documento["righe"]:
        lordo = _d(r["importo"])
        netto = lordo if (margine or netti) else scorpora(lordo, aliquota)[0]
        righe.append({"descrizione": r["descrizione"], "prezzo": netto, "lordo": lordo})
    lordo = sum((r["lordo"] for r in righe), Decimal("0"))
    imponibile = sum((r["prezzo"] for r in righe), Decimal("0"))
    if margine:
        imposta = Decimal("0.00")
    elif netti:
        imposta = (imponibile * aliquota / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    else:
        imposta = (lordo - imponibile).quantize(Decimal("0.01"))
    return {"margine": margine, "aliquota": aliquota, "natura": "N5" if margine else None, "righe": righe,
            "imponibile": imponibile, "imposta": imposta, "totale": imponibile + imposta}


def genera_xml(cedente: dict, cessionario: dict, documento: dict) -> tuple[str, str]:
    """XML FatturaPA FPR12 e nome del file (IT<identificativo>_<progressivo>.xml).

    cedente: denominazione, piva, codice_fiscale?, regime_fiscale (RF01), indirizzo, civico?, cap, comune, provincia
    cessionario: tipo privato|azienda, nome+cognome o denominazione, codice_fiscale, piva?, indirizzo, cap, comune,
                 provincia, codice_destinatario?, pec?
    documento: numero, data (AAAA-MM-GG), anno, regime margine|ordinaria, righe [{descrizione, importo IVA inclusa}],
               causale [testi]?, pagamento (contanti|bonifico|...)?
    """
    piva = re.sub(r"\D", "", str(cedente.get("piva") or ""))
    id_tras = re.sub(r"[^A-Z0-9]", "", str(cedente.get("codice_fiscale") or piva).upper()) or piva
    prog = documento.get("progressivo") or progressivo(documento.get("anno") or documento["data"][:4],
                                                         re.sub(r"\D", "", str(documento["numero"]))[:7] or 0)
    t = importi(documento)
    ET.register_namespace("p", NS)
    ET.register_namespace("ds", NS_DS)
    ET.register_namespace("xsi", NS_XSI)
    root = ET.Element(f"{{{NS}}}FatturaElettronica", {"versione": "FPR12"})
    h = _sub(root, "FatturaElettronicaHeader")
    dt = _sub(h, "DatiTrasmissione")
    it = _sub(dt, "IdTrasmittente")
    _sub(it, "IdPaese", "IT")
    _sub(it, "IdCodice", id_tras[:28])
    _sub(dt, "ProgressivoInvio", prog[:10])
    _sub(dt, "FormatoTrasmissione", "FPR12")
    privato = cessionario.get("tipo", "privato") != "azienda"
    cod_dest = re.sub(r"[^A-Z0-9]", "", str(cessionario.get("codice_destinatario") or "").upper())
    _sub(dt, "CodiceDestinatario", cod_dest if (not privato and len(cod_dest) == 7) else "0000000")
    if not privato and cessionario.get("pec") and len(cod_dest) != 7:
        _sub(dt, "PECDestinatario", latino(cessionario["pec"], 256))

    cp = _sub(h, "CedentePrestatore")
    da = _sub(cp, "DatiAnagrafici")
    iva = _sub(da, "IdFiscaleIVA")
    _sub(iva, "IdPaese", "IT")
    _sub(iva, "IdCodice", piva)
    if cedente.get("codice_fiscale"):
        _sub(da, "CodiceFiscale", re.sub(r"[^A-Z0-9]", "", str(cedente["codice_fiscale"]).upper())[:16])
    an = _sub(da, "Anagrafica")
    _sub(an, "Denominazione", latino(cedente.get("denominazione"), 80))
    _sub(da, "RegimeFiscale", cedente.get("regime_fiscale") or "RF01")
    _sede(cp, cedente)

    cc = _sub(h, "CessionarioCommittente")
    da = _sub(cc, "DatiAnagrafici")
    if not privato and cessionario.get("piva"):
        iva = _sub(da, "IdFiscaleIVA")
        _sub(iva, "IdPaese", "IT")
        _sub(iva, "IdCodice", re.sub(r"\D", "", str(cessionario["piva"])))
    if cessionario.get("codice_fiscale"):
        _sub(da, "CodiceFiscale", re.sub(r"[^A-Z0-9]", "", str(cessionario["codice_fiscale"]).upper())[:16])
    an = _sub(da, "Anagrafica")
    if privato:
        _sub(an, "Nome", latino(cessionario.get("nome"), 60))
        _sub(an, "Cognome", latino(cessionario.get("cognome"), 60))
    else:
        _sub(an, "Denominazione", latino(cessionario.get("denominazione"), 80))
    _sede(cc, cessionario)

    b = _sub(root, "FatturaElettronicaBody")
    dgen = _sub(b, "DatiGenerali")
    dg = _sub(dgen, "DatiGeneraliDocumento")
    # 12/12 (Studio officina): anche la nota di credito TD04, che storna una fattura (DatiFattureCollegate)
    tipo_doc = str(documento.get("tipo_documento") or "TD01").upper()
    if tipo_doc not in TIPI_DOCUMENTO:
        raise ValueError(f"tipo documento non gestito: {tipo_doc}")
    _sub(dg, "TipoDocumento", tipo_doc)
    _sub(dg, "Divisa", "EUR")
    _sub(dg, "Data", documento["data"])
    _sub(dg, "Numero", latino(documento["numero"], 20))
    _sub(dg, "ImportoTotaleDocumento", _2(t["totale"]))
    causali = list(documento.get("causale") or [])
    if t["margine"]:
        causali.insert(0, RIF_MARGINE)
    for c in causali:
        if latino(c):
            _sub(dg, "Causale", latino(c, 200))
    for fc in documento.get("fatture_collegate") or []:
        dfc = _sub(dgen, "DatiFattureCollegate")
        _sub(dfc, "IdDocumento", latino(fc.get("numero"), 20))
        if fc.get("data"):
            _sub(dfc, "Data", str(fc["data"])[:10])

    bs = _sub(b, "DatiBeniServizi")
    for i, r in enumerate(t["righe"], 1):
        dl = _sub(bs, "DettaglioLinee")
        _sub(dl, "NumeroLinea", i)
        _sub(dl, "Descrizione", latino(r["descrizione"], 1000))
        _sub(dl, "Quantita", "1.00")
        _sub(dl, "PrezzoUnitario", _2(r["prezzo"]))
        _sub(dl, "PrezzoTotale", _2(r["prezzo"]))
        _sub(dl, "AliquotaIVA", _2(t["aliquota"]))
        if t["natura"]:
            _sub(dl, "Natura", t["natura"])
    rp = _sub(bs, "DatiRiepilogo")
    _sub(rp, "AliquotaIVA", _2(t["aliquota"]))
    if t["natura"]:
        _sub(rp, "Natura", t["natura"])
    _sub(rp, "ImponibileImporto", _2(t["imponibile"]))
    _sub(rp, "Imposta", _2(t["imposta"]))
    if not t["margine"]:
        _sub(rp, "EsigibilitaIVA", "I")
    else:
        _sub(rp, "RiferimentoNormativo", RIF_MARGINE[:100])

    mp = MODALITA.get(str(documento.get("pagamento") or ""))
    if mp:
        pg = _sub(b, "DatiPagamento")
        _sub(pg, "CondizioniPagamento", "TP02")
        dp = _sub(pg, "DettaglioPagamento")
        _sub(dp, "ModalitaPagamento", mp)
        _sub(dp, "ImportoPagamento", _2(t["totale"]))

    xml = '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode")
    return xml, f"IT{id_tras}_{prog}.xml"


# ------------------------------------------------------------------ controllo (struttura + controlli SDI sui totali)
# (nome, minimo, massimo) nell'ordine dello schema: solo gli elementi che possiamo generare; un elemento non previsto
# o fuori ordine è un errore.
_SEQ = {
    "FatturaElettronica": [("FatturaElettronicaHeader", 1, 1), ("FatturaElettronicaBody", 1, 1)],
    "FatturaElettronicaHeader": [("DatiTrasmissione", 1, 1), ("CedentePrestatore", 1, 1),
                                 ("CessionarioCommittente", 1, 1)],
    "DatiTrasmissione": [("IdTrasmittente", 1, 1), ("ProgressivoInvio", 1, 1), ("FormatoTrasmissione", 1, 1),
                         ("CodiceDestinatario", 1, 1), ("PECDestinatario", 0, 1)],
    "IdTrasmittente": [("IdPaese", 1, 1), ("IdCodice", 1, 1)],
    "IdFiscaleIVA": [("IdPaese", 1, 1), ("IdCodice", 1, 1)],
    "CedentePrestatore": [("DatiAnagrafici", 1, 1), ("Sede", 1, 1)],
    "CessionarioCommittente": [("DatiAnagrafici", 1, 1), ("Sede", 1, 1)],
    "Anagrafica": [("Denominazione", 0, 1), ("Nome", 0, 1), ("Cognome", 0, 1)],
    "Sede": [("Indirizzo", 1, 1), ("NumeroCivico", 0, 1), ("CAP", 1, 1), ("Comune", 1, 1), ("Provincia", 0, 1),
             ("Nazione", 1, 1)],
    "FatturaElettronicaBody": [("DatiGenerali", 1, 1), ("DatiBeniServizi", 1, 1), ("DatiPagamento", 0, 99)],
    "DatiGenerali": [("DatiGeneraliDocumento", 1, 1), ("DatiFattureCollegate", 0, 99)],
    "DatiFattureCollegate": [("IdDocumento", 1, 1), ("Data", 0, 1)],
    "DatiGeneraliDocumento": [("TipoDocumento", 1, 1), ("Divisa", 1, 1), ("Data", 1, 1), ("Numero", 1, 1),
                              ("ImportoTotaleDocumento", 0, 1), ("Causale", 0, 99)],
    "DatiBeniServizi": [("DettaglioLinee", 1, 9999), ("DatiRiepilogo", 1, 99)],
    "DettaglioLinee": [("NumeroLinea", 1, 1), ("Descrizione", 1, 1), ("Quantita", 0, 1), ("PrezzoUnitario", 1, 1),
                       ("PrezzoTotale", 1, 1), ("AliquotaIVA", 1, 1), ("Natura", 0, 1)],
    "DatiRiepilogo": [("AliquotaIVA", 1, 1), ("Natura", 0, 1), ("ImponibileImporto", 1, 1), ("Imposta", 1, 1),
                      ("EsigibilitaIVA", 0, 1), ("RiferimentoNormativo", 0, 1)],
    "DatiPagamento": [("CondizioniPagamento", 1, 1), ("DettaglioPagamento", 1, 99)],
    "DettaglioPagamento": [("ModalitaPagamento", 1, 1), ("ImportoPagamento", 1, 1)],
}
_DA_CEDENTE = [("IdFiscaleIVA", 1, 1), ("CodiceFiscale", 0, 1), ("Anagrafica", 1, 1), ("RegimeFiscale", 1, 1)]
_DA_CESSIONARIO = [("IdFiscaleIVA", 0, 1), ("CodiceFiscale", 0, 1), ("Anagrafica", 1, 1)]
_IMPORTO = r"-?[0-9]{1,11}\.[0-9]{2}"
_FORMATI = {
    "IdPaese": r"[A-Z]{2}", "ProgressivoInvio": r"[A-Za-z0-9]{1,10}", "FormatoTrasmissione": r"FPR12",
    "CodiceDestinatario": r"[A-Z0-9]{7}", "CodiceFiscale": r"[A-Z0-9]{11,16}", "RegimeFiscale": r"RF(0[1-9]|1[0-9])",
    "CAP": r"[0-9]{5}", "Provincia": r"[A-Z]{2}", "Nazione": r"[A-Z]{2}", "TipoDocumento": r"TD0[1-7]|TD2[0-9]",
    "Divisa": r"[A-Z]{3}", "IdDocumento": r".{1,20}", "Data": r"(19|20)[0-9]{2}-[0-9]{2}-[0-9]{2}", "Numero": r".{1,20}",
    "ImportoTotaleDocumento": _IMPORTO, "NumeroLinea": r"[0-9]{1,4}", "Quantita": r"[0-9]{1,12}\.[0-9]{2,8}",
    "PrezzoUnitario": r"-?[0-9]{1,11}\.[0-9]{2,8}", "PrezzoTotale": r"-?[0-9]{1,11}\.[0-9]{2,8}",
    "AliquotaIVA": r"[0-9]{1,3}\.[0-9]{2}", "Natura": r"N1|N2\.[12]|N3\.[1-6]|N4|N5|N6\.[1-9]|N7",
    "ImponibileImporto": _IMPORTO, "Imposta": _IMPORTO, "EsigibilitaIVA": r"[DIS]", "CondizioniPagamento": r"TP0[123]",
    "ModalitaPagamento": r"MP(0[1-9]|1[0-9]|2[0-3])", "ImportoPagamento": _IMPORTO,
}
_LUNGHEZZE = {"Denominazione": 80, "Nome": 60, "Cognome": 60, "Indirizzo": 60, "Comune": 60, "NumeroCivico": 8,
              "Descrizione": 1000, "Causale": 200, "RiferimentoNormativo": 100, "IdCodice": 28, "PECDestinatario": 256}


def _controlla_seq(el, seq, errori, percorso):
    figli = [c.tag for c in el]
    i = 0
    for nome, mn, mx in seq:
        n = 0
        while i < len(figli) and figli[i] == nome:
            n, i = n + 1, i + 1
        if n < mn:
            errori.append(f"{percorso}: manca {nome}")
        if n > mx:
            errori.append(f"{percorso}: {nome} ripetuto")
    if i < len(figli):
        errori.append(f"{percorso}: elemento non previsto o fuori ordine: {figli[i]}")


def _visita(el, errori, percorso, padre=None):
    tag = el.tag.split("}")[-1]
    if tag == "DatiAnagrafici":
        seq = _DA_CEDENTE if padre == "CedentePrestatore" else _DA_CESSIONARIO
    else:
        seq = _SEQ.get(tag)
    if seq is not None:
        _controlla_seq(el, seq, errori, percorso)
    elif len(el):
        errori.append(f"{percorso}: non deve avere figli")
    if not len(el):
        v = (el.text or "")
        if not v.strip():
            errori.append(f"{percorso}: vuoto")
        if tag in _FORMATI and not re.fullmatch(_FORMATI[tag], v):
            errori.append(f"{percorso}: formato non valido")
        if tag in _LUNGHEZZE and len(v) > _LUNGHEZZE[tag]:
            errori.append(f"{percorso}: troppo lungo")
        if any(ord(c) > 255 for c in v):
            errori.append(f"{percorso}: caratteri fuori dal Latin-1")
    for c in el:
        _visita(c, errori, f"{percorso}/{c.tag}", tag)


def valida_struttura(xml: str | bytes) -> list[str]:
    errori: list[str] = []
    try:
        root = _xml_sicuro(xml)
    except ET.ParseError as e:
        return [f"XML non leggibile: {e}"]
    if root.tag != f"{{{NS}}}FatturaElettronica":
        return ["Radice diversa da p:FatturaElettronica (namespace v1.2)"]
    if root.get("versione") != "FPR12":
        errori.append("versione diversa da FPR12")
    _visita(root, errori, "FatturaElettronica")
    if errori:
        return errori
    # anagrafiche: Denominazione oppure Nome+Cognome (00200), cessionario con CF o P.IVA (00417)
    for p in ("FatturaElettronicaHeader/CedentePrestatore", "FatturaElettronicaHeader/CessionarioCommittente"):
        an = root.find(p + "/DatiAnagrafici/Anagrafica")
        den, nome, cogn = (an.find(x) is not None for x in ("Denominazione", "Nome", "Cognome"))
        if den == (nome or cogn) or nome != cogn:
            errori.append(f"{p}: Anagrafica con Denominazione oppure Nome e Cognome")
    dac = root.find("FatturaElettronicaHeader/CessionarioCommittente/DatiAnagrafici")
    if dac.find("IdFiscaleIVA") is None and dac.find("CodiceFiscale") is None:
        errori.append("00417: cessionario senza codice fiscale né partita IVA")
    piva = root.findtext("FatturaElettronicaHeader/CedentePrestatore/DatiAnagrafici/IdFiscaleIVA/IdCodice") or ""
    if not re.fullmatch(r"[0-9]{11}", piva) or not partita_iva_valida(piva):
        errori.append("Partita IVA del cedente non valida")
    # totali
    body = root.find("FatturaElettronicaBody")
    linee = body.findall("DatiBeniServizi/DettaglioLinee")
    per_aliquota: dict = {}
    for dl in linee:
        pu, q, pt = _d(dl.findtext("PrezzoUnitario")), _d(dl.findtext("Quantita") or 1), _d(dl.findtext("PrezzoTotale"))
        if abs(pu * q - pt) > Decimal("0.01"):
            errori.append("00423: PrezzoTotale diverso da PrezzoUnitario x Quantita")
        al, nat = _d(dl.findtext("AliquotaIVA")), dl.findtext("Natura")
        if al == 0 and not nat:
            errori.append("00400: aliquota 0 senza Natura")
        if al > 0 and nat:
            errori.append("00401: Natura con aliquota maggiore di 0")
        per_aliquota[(al, nat)] = per_aliquota.get((al, nat), Decimal("0")) + pt
    totale = Decimal("0")
    for rp in body.findall("DatiBeniServizi/DatiRiepilogo"):
        al, nat = _d(rp.findtext("AliquotaIVA")), rp.findtext("Natura")
        imp, iva = _d(rp.findtext("ImponibileImporto")), _d(rp.findtext("Imposta"))
        if al == 0 and not nat:
            errori.append("00429: riepilogo con aliquota 0 senza Natura")
        if abs((imp * al / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) - iva) > Decimal("0.01"):
            errori.append("00421: Imposta diversa da Imponibile x Aliquota")
        if abs(per_aliquota.pop((al, nat), Decimal("0")) - imp) > Decimal("1"):
            errori.append("00422: ImponibileImporto diverso dalla somma delle righe")
        if nat == "N5" and not rp.findtext("RiferimentoNormativo"):
            errori.append("Regime del margine senza RiferimentoNormativo")
        totale += imp + iva
    if per_aliquota:
        errori.append("00419: righe con aliquota/natura senza riepilogo")
    if body.findtext("DatiGenerali/DatiGeneraliDocumento/TipoDocumento") == "TD04" \
            and body.find("DatiGenerali/DatiFattureCollegate") is None:
        errori.append("nota di credito TD04 senza la fattura collegata (DatiFattureCollegate)")
    itd = body.findtext("DatiGenerali/DatiGeneraliDocumento/ImportoTotaleDocumento")
    if itd is not None and abs(_d(itd) - totale) > Decimal("0.01"):
        errori.append("ImportoTotaleDocumento diverso da imponibile + imposta")
    return errori


def leggi(xml: str | bytes) -> dict:
    """I valori che servono ai fornitori, riletti dall'XML (unica fonte)."""
    root = _xml_sicuro(xml)
    h, b = root.find("FatturaElettronicaHeader"), root.find("FatturaElettronicaBody")
    cc = h.find("CessionarioCommittente")
    an = cc.find("DatiAnagrafici/Anagrafica")
    sede = cc.find("Sede")
    nome = an.findtext("Denominazione") or " ".join(x for x in (an.findtext("Nome"), an.findtext("Cognome")) if x)
    rp = b.find("DatiBeniServizi/DatiRiepilogo")
    return {
        "numero": b.findtext("DatiGenerali/DatiGeneraliDocumento/Numero"),
        "data": b.findtext("DatiGenerali/DatiGeneraliDocumento/Data"),
        "totale": b.findtext("DatiGenerali/DatiGeneraliDocumento/ImportoTotaleDocumento"),
        "causali": [c.text for c in b.findall("DatiGenerali/DatiGeneraliDocumento/Causale")],
        "cliente": {"nome": nome, "codice_fiscale": cc.findtext("DatiAnagrafici/CodiceFiscale"),
                    "piva": cc.findtext("DatiAnagrafici/IdFiscaleIVA/IdCodice"),
                    "indirizzo": sede.findtext("Indirizzo"), "civico": sede.findtext("NumeroCivico"),
                    "cap": sede.findtext("CAP"), "comune": sede.findtext("Comune"),
                    "provincia": sede.findtext("Provincia"), "nazione": sede.findtext("Nazione"),
                    "codice_destinatario": h.findtext("DatiTrasmissione/CodiceDestinatario"),
                    "pec": h.findtext("DatiTrasmissione/PECDestinatario")},
        "righe": [{"descrizione": dl.findtext("Descrizione"), "prezzo": dl.findtext("PrezzoUnitario")}
                  for dl in b.findall("DatiBeniServizi/DettaglioLinee")],
        "aliquota": rp.findtext("AliquotaIVA"), "natura": rp.findtext("Natura"),
        "pagamento": b.findtext("DatiPagamento/DettaglioPagamento/ModalitaPagamento"),
    }


# ------------------------------------------------------------------ controlli dei codici
_CF_DISPARI = dict(zip("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ",
                       [1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 2, 4, 18, 20, 11, 3, 6, 8,
                        12, 14, 16, 10, 22, 25, 24, 23]))


def codice_fiscale_valido(cf: str | None) -> bool:
    """Codice fiscale di persona fisica (16 caratteri, con il carattere di controllo; omocodie comprese) o numerico
    di 11 cifre (società)."""
    c = re.sub(r"\s", "", str(cf or "")).upper()
    if re.fullmatch(r"[0-9]{11}", c):
        return partita_iva_valida(c)
    if not re.fullmatch(r"[A-Z]{6}[0-9LMNPQRSTUV]{2}[A-EHLMPRST][0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{3}[A-Z]", c):
        return False
    s = 0
    for i, ch in enumerate(c[:15]):
        if i % 2 == 0:
            s += _CF_DISPARI[ch]
        else:
            s += int(ch) if ch.isdigit() else ord(ch) - 65
    return chr(65 + s % 26) == c[15]


def partita_iva_valida(p: str | None) -> bool:
    c = re.sub(r"\s", "", str(p or ""))
    if c.upper().startswith("IT"):
        c = c[2:]
    if not re.fullmatch(r"[0-9]{11}", c) or c == "00000000000":
        return False
    s = 0
    for i, ch in enumerate(c[:10]):
        n = int(ch)
        if i % 2:
            n *= 2
            n = n - 9 if n > 9 else n
        s += n
    return (10 - s % 10) % 10 == int(c[10])


# ------------------------------------------------------------------ fornitori
def _chiave() -> str:
    return (os.environ.get("FATTURA_API_KEY") or "").strip()


def provider_da_chiave(chiave: str | None) -> tuple[str | None, str]:
    k = (chiave or "").strip()
    if not k:
        return None, ""
    if k == "finto":
        return "finto", ""
    for nome in ("fattureincloud", "finto"):
        if k.lower().startswith(nome + ":"):
            return nome, k[len(nome) + 1:].strip()
    return "fattureincloud", k


def provider_attivo() -> str | None:
    return provider_da_chiave(_chiave())[0]


class FintoProvider:
    """Nessuna rete. consegna(id) / scarta(id) simulano l'esito dello SDI."""
    nome = "finto"

    def __init__(self):
        self.inviate: dict = {}
        self._lock = threading.Lock()

    def invia(self, xml: str) -> dict:
        d = leggi(xml)
        fid = "sdi_finto_" + secrets.token_hex(5)
        with self._lock:
            self.inviate[fid] = {"stato": "inviata", "numero": d["numero"], "data": d["data"]}
        return {"id": fid, "stato": "inviata"}

    def consegna(self, fid: str) -> None:
        self.inviate[fid]["stato"] = "consegnata"

    def scarta(self, fid: str) -> None:
        self.inviate[fid]["stato"] = "scartata"

    ricevute_finte: list = []          # documenti ricevuti come li darebbe Fatture in Cloud (prove e test)

    def ricevute(self, dal: str | None = None) -> list:
        return [ricevuta_da_fic(d, "finto") for d in list(self.ricevute_finte)
                if not dal or str(d.get("date") or "") >= dal]

    def stato(self, fid: str) -> dict:
        r = self.inviate.get(fid)
        if not r:
            raise Errore("Fattura non trovata dal fornitore", 404)
        ricevuta = None
        if r["stato"] in ("consegnata", "scartata"):
            tipo = "RicevutaConsegna" if r["stato"] == "consegnata" else "NotificaScarto"
            ricevuta = (f'<?xml version="1.0" encoding="UTF-8"?>\n<{tipo} finto="1"><IdentificativoSdI>{fid}'
                        f'</IdentificativoSdI><NumeroFattura>{r["numero"]}</NumeroFattura></{tipo}>').encode()
        return {"stato": r["stato"], "ricevuta": ricevuta, "nome_ricevuta": f"ricevuta-{fid}.xml"}


_STATO_FIC = {"sent": "inviata", "pending": "inviata", "processing": "inviata", "attempt": "inviata",
              "accepted": "consegnata", "delivered": "consegnata", "no_response": "mancata_consegna",
              "not_delivered": "mancata_consegna", "discarded": "scartata", "rejected": "rifiutata",
              "error": "scartata", "not_sent": "da_inviare", "missing": "da_inviare"}


class FattureInCloudProvider:
    nome = "fattureincloud"

    def __init__(self, chiave: str, client=None, base: str = BASE_FIC):
        parti = chiave.split(":", 1)
        if len(parti) == 2 and parti[0].isdigit():
            self.azienda, self.token = int(parti[0]), parti[1]
        else:
            self.azienda, self.token = None, chiave
        self._client, self.base = client, base.rstrip("/")

    def _http(self):
        if self._client is None:
            import httpx
            self._client = httpx.Client(timeout=TIMEOUT_S)
        return self._client

    def _req(self, metodo: str, percorso: str, **kw) -> dict:
        try:
            r = self._http().request(metodo, self.base + percorso,
                                     headers={"Authorization": f"Bearer {self.token}"}, **kw)
        except Exception as e:
            raise Errore(f"Fatture in Cloud non raggiungibile ({type(e).__name__})") from None
        if r.status_code >= 400:
            msg = ""
            try:
                msg = str((r.json().get("error") or {}).get("message") or "")[:160]
            except Exception:
                pass
            raise Errore(f"Fatture in Cloud ha risposto {r.status_code}{': ' + latino(msg) if msg else ''}",
                         r.status_code)
        return r.json() if r.content else {}

    def _cid(self) -> int:
        if self.azienda is None:
            az = (self._req("GET", "/user/companies").get("data") or {}).get("companies") or []
            if not az:
                raise Errore("Nessuna azienda sull'account Fatture in Cloud")
            self.azienda = int(az[0]["id"])
        return self.azienda

    def _iva(self, cid: int, aliquota: str, natura: str | None) -> int:
        for v in self._req("GET", f"/c/{cid}/info/vat_types").get("data") or []:
            if _d(v.get("value")) == _d(aliquota) and (v.get("ei_type") or None) == natura:
                return int(v["id"])
        cosa = "0% con natura N5 (regime del margine)" if natura == "N5" else f"{aliquota}%"
        raise Errore(f"Su Fatture in Cloud manca l'aliquota IVA {cosa}: creala nelle impostazioni e riprova")

    def dati(self, xml: str, cid: int) -> dict:
        d = leggi(xml)
        cl = d["cliente"]
        vid = self._iva(cid, d["aliquota"], d["natura"])
        ind = " ".join(x for x in (cl["indirizzo"], cl["civico"]) if x)
        entity = {"name": cl["nome"], "tax_code": cl["codice_fiscale"] or "", "vat_number": cl["piva"] or "",
                  "address_street": ind, "address_postal_code": cl["cap"], "address_city": cl["comune"],
                  "address_province": cl["provincia"] or "", "country": "Italia" if cl["nazione"] == "IT" else "",
                  "e_invoice": True, "ei_code": cl["codice_destinatario"] or "0000000"}
        if cl["pec"]:
            entity["certified_email"] = cl["pec"]
        ei = {"vat_kind": "I"}
        if d["pagamento"]:
            ei["payment_method"] = d["pagamento"]
        return {"data": {"type": "invoice", "entity": entity, "date": d["data"], "number": int(re.sub(r"\D", "", d["numero"]) or 0),
                         "e_invoice": True, "ei_data": ei, "notes": "\n".join(d["causali"]),
                         "items_list": [{"name": r["descrizione"][:250], "description": r["descrizione"],
                                         "net_price": float(r["prezzo"]), "qty": 1, "vat": {"id": vid}}
                                        for r in d["righe"]]}}

    def invia(self, xml: str) -> dict:
        cid = self._cid()
        doc = self._req("POST", f"/c/{cid}/issued_documents", json=self.dati(xml, cid))
        did = (doc.get("data") or {}).get("id")
        if not did:
            raise Errore("Fatture in Cloud non ha restituito il documento")
        self._req("POST", f"/c/{cid}/issued_documents/{did}/e_invoice/send", json={"data": {}})
        return {"id": f"{cid}:{did}", "stato": "inviata"}

    def stato(self, fid: str) -> dict:
        cid, did = (fid.split(":", 1) + [""])[:2] if ":" in fid else (self._cid(), fid)
        d = self._req("GET", f"/c/{cid}/issued_documents/{did}", params={"fieldset": "detailed"}).get("data") or {}
        ei = str(d.get("ei_status") or "")
        st = _STATO_FIC.get(ei, "inviata")
        ricevuta = None
        if st in ("consegnata", "mancata_consegna", "scartata", "rifiutata"):
            # Fatture in Cloud non dà il file della ricevuta SDI: si salva l'esito letto, con la data
            ricevuta = (f'<?xml version="1.0" encoding="UTF-8"?>\n<EsitoSdI fornitore="fattureincloud">'
                        f'<Documento>{did}</Documento><Stato>{latino(ei)}</Stato></EsitoSdI>').encode()
        return {"stato": st, "ricevuta": ricevuta, "nome_ricevuta": f"esito-sdi-{did}.xml"}

    def ricevute(self, dal: str | None = None, per_pagina: int = 50, max_pagine: int = 20) -> list:
        """Fatture (e note di credito) ricevute dai fornitori, dalla data `dal` (AAAA-MM-GG) in poi."""
        cid = self._cid()
        out = []
        for tipo in ("expense", "passive_credit_note"):
            for pagina in range(1, max_pagine + 1):
                par = {"type": tipo, "fieldset": "detailed", "page": pagina, "per_page": per_pagina, "sort": "date"}
                if dal and re.fullmatch(r"\d{4}-\d{2}-\d{2}", dal):
                    par["q"] = f"date >= '{dal}'"
                r = self._req("GET", f"/c/{cid}/received_documents", params=par)
                for d in r.get("data") or []:
                    if isinstance(d, dict):
                        out.append(ricevuta_da_fic({**d, "type": d.get("type") or tipo}, f"fic:{cid}"))
                if int(r.get("last_page") or 1) <= pagina:
                    break
        return out


def _num_fic(v) -> float:
    try:
        x = float(v or 0)
    except (TypeError, ValueError):
        return 0.0
    return round(x, 2) if x == x and abs(x) < 1e12 else 0.0


def ricevuta_da_fic(d: dict, prefisso: str) -> dict:
    """Documento ricevuto di Fatture in Cloud -> la stessa forma di un documento letto dall'XML (fatturapa_lettura)."""
    ent = d.get("entity") or {}
    nc = str(d.get("type") or "") == "passive_credit_note"
    righe = []
    for i, it in enumerate(d.get("items_list") or [], 1):
        if not isinstance(it, dict):
            continue
        q = _num_fic(it.get("qty") or 1) or 1
        p = _num_fic(it.get("net_price"))
        righe.append({"numero": i, "codice": (str(it.get("code") or "").strip() or None),
                      "codici": [{"tipo": None, "valore": str(it["code"]).strip()}] if str(it.get("code") or "").strip() else [],
                      "descrizione": latino(it.get("name") or it.get("description") or "", 1000), "quantita": q,
                      "prezzo_unitario": p, "prezzo_netto_unitario": p, "prezzo_totale": round(p * q, 2),
                      "aliquota": _num_fic(((it.get("vat") or {}).get("value"))), "natura": None, "sconti": [],
                      "spesa": p * q <= 0})
    pag = []
    for x in d.get("payments_list") or []:
        if isinstance(x, dict):
            pag.append({"scadenza": str(x.get("due_date") or d.get("date") or "")[:10] or None, "importo": _num_fic(x.get("amount")),
                        "modalita": None, "modalita_nome": None, "iban": None,
                        "pagata": str(x.get("status") or "") == "paid", "pagata_il": str(x.get("paid_date") or "")[:10] or None})
    rit = _num_fic(d.get("amount_withholding_tax")) + _num_fic(d.get("amount_other_withholding_tax"))
    totale = _num_fic(d.get("amount_gross"))
    return {"provider_id": f"{prefisso}:{d.get('id')}", "tipo": "TD04" if nc else "TD01",
            "tipo_nome": "Nota di credito" if nc else "Fattura", "nota_credito": nc, "segno": -1 if nc else 1,
            "numero": latino(d.get("invoice_number") or d.get("id") or "", 20), "data": str(d.get("date") or "")[:10],
            "cedente": {"nome": latino(ent.get("name") or "Fornitore", 200), "piva": (str(ent.get("vat_number") or "").strip() or None),
                        "codice_fiscale": (str(ent.get("tax_code") or "").strip().upper() or None)},
            "imponibile": _num_fic(d.get("amount_net")), "iva": _num_fic(d.get("amount_vat")), "totale": totale,
            "ritenuta": round(rit, 2), "netto_a_pagare": round(totale - rit, 2), "righe": righe, "pagamenti": pag,
            "riepilogo": [], "ordini": [], "ddt": [], "anomalie": [], "e_invoice": bool(d.get("e_invoice"))}


_FINTO = FintoProvider()


def fornitore(provider=None):
    if provider is not None and not isinstance(provider, str):
        return provider
    nome, k = provider_da_chiave(_chiave())
    if provider is not None:
        nome = provider
    if nome is None:
        return None
    if nome == "finto":
        return _FINTO
    return FattureInCloudProvider(k)


def invia(xml: str, provider=None) -> dict:
    errori = valida_struttura(xml)
    if errori:
        raise Errore("La fattura non supera i controlli: " + "; ".join(errori[:3]), 400)
    p = fornitore(provider)
    if p is None:
        raise Errore("Invio allo SDI non attivo: scarica l'XML e caricalo nel tuo programma di fatturazione", 400)
    r = p.invia(xml)
    log.info("FATTURA inviata allo SDI: fornitore %s, documento %s", p.nome, r["id"])
    return {"provider": p.nome, "id": r["id"], "stato": r["stato"]}


def stato(fid: str, provider=None) -> dict:
    p = fornitore(provider)
    if p is None:
        raise Errore("Invio allo SDI non attivo", 400)
    return p.stato(fid)


def ricevute(dal: str | None = None, provider=None) -> list:
    """Fatture ricevute dai fornitori tramite il fornitore del servizio (stessa FATTURA_API_KEY dell'invio)."""
    p = fornitore(provider)
    if p is None:
        raise Errore("Collegamento con il programma delle fatture non attivo (manca FATTURA_API_KEY)", 400)
    out = p.ricevute(dal)
    log.info("FATTURA ricevute lette: fornitore %s, documenti %d", p.nome, len(out))
    return out


def xml_base64(xml: str) -> str:
    return base64.b64encode(xml.encode()).decode()
