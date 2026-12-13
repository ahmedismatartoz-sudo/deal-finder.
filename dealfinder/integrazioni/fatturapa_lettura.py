"""Lettura delle fatture elettroniche RICEVUTE (FatturaPA, formato SDI) per Skovo Studio (12/12, CRM fatture).

    leggi_fattura(dati: bytes | str) -> dict      {"formato", "trasmissione", "cedente", "cessionario", "documenti": [...]}
    estrai_xml(dati) -> bytes                       XML puro da: XML, XML in base64, firmato CAdES (.p7m, DER o base64)

Formato: Specifiche tecniche FatturaPA vers. 1.2.x (tracciato FPR12 tra privati, FPA12 verso la PA). Si legge tutto
quello che serve a un'officina/salone per pagare e controllare una fattura passiva:
  * cedente (fornitore) e cessionario (noi): partita IVA, codice fiscale, denominazione o nome e cognome, sede;
  * più documenti nello stesso file (lotto: più FatturaElettronicaBody con un solo header);
  * TipoDocumento (TD01 fattura, TD04 nota di credito -> segno meno, TD05 nota di debito, TD24 differita, ...);
  * righe: codici articolo (CodiceTipo/CodiceValore, anche più di uno), quantità, unità, prezzo unitario, sconti e
    maggiorazioni a cascata (percentuale o importo), prezzo totale, aliquota o natura, righe di sconto/spesa
    (TipoCessionePrestazione SC/PR/AB/AC);
  * riepiloghi per aliquota (più aliquote, nature N1-N7, split payment EsigibilitaIVA "S", arrotondamenti);
  * ritenute (più blocchi DatiRitenuta), bollo virtuale, cassa previdenziale, sconto sul documento;
  * riferimenti a ordini (DatiOrdineAcquisto) e DDT;
  * pagamenti (DatiPagamento, anche ripetuti, e più DettaglioPagamento = rate): modalità, scadenza (DataScadenza
    o DataRiferimentoTerminiPagamento + GiorniTerminiPagamento), importo, IBAN, istituto, beneficiario.
Controlli (non bloccano: finiscono in "anomalie"): PrezzoTotale = prezzo scontato x quantità (scarto 00423), Imposta =
Imponibile x Aliquota (00421), somma righe = imponibile del riepilogo (00422), totale dichiarato = riepiloghi (+ bollo),
rate = netto da pagare.
Sicurezza: niente DOCTYPE/ENTITY (niente entità espanse né file esterni), dimensione massima, solo elementi letti per
nome (gli spazi dei nomi, p: ns2: o nessuno, si ignorano). Gli allegati (PDF in base64) non si tengono.
"""
from __future__ import annotations

import base64
import binascii
import re
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

MAX_BYTE = 15 * 1024 * 1024

TIPI_DOCUMENTO = {
    "TD01": "Fattura", "TD02": "Acconto/anticipo su fattura", "TD03": "Acconto/anticipo su parcella",
    "TD04": "Nota di credito", "TD05": "Nota di debito", "TD06": "Parcella", "TD07": "Fattura semplificata",
    "TD08": "Nota di credito semplificata", "TD09": "Nota di debito semplificata",
    "TD16": "Integrazione reverse charge interno", "TD17": "Integrazione/autofattura servizi dall'estero",
    "TD18": "Integrazione acquisto beni intracomunitari", "TD19": "Integrazione/autofattura beni ex art. 17",
    "TD20": "Autofattura per regolarizzazione", "TD21": "Autofattura per splafonamento",
    "TD22": "Estrazione beni da deposito IVA", "TD23": "Estrazione beni da deposito IVA con versamento",
    "TD24": "Fattura differita", "TD25": "Fattura differita (triangolare)", "TD26": "Cessione di beni ammortizzabili",
    "TD27": "Autoconsumo o cessione gratuita", "TD28": "Acquisti da San Marino con IVA",
}
NOTE_CREDITO = {"TD04", "TD08"}
MODALITA = {
    "MP01": "contanti", "MP02": "assegno", "MP03": "assegno circolare", "MP04": "contanti presso Tesoreria",
    "MP05": "bonifico", "MP06": "vaglia cambiario", "MP07": "bollettino bancario", "MP08": "carta di pagamento",
    "MP09": "RID", "MP10": "RID utenze", "MP11": "RID veloce", "MP12": "RIBA", "MP13": "MAV",
    "MP14": "quietanza erario", "MP15": "giroconto su conti di contabilità speciale", "MP16": "domiciliazione bancaria",
    "MP17": "domiciliazione postale", "MP18": "bollettino di c/c postale", "MP19": "SEPA Direct Debit",
    "MP20": "SEPA Direct Debit CORE", "MP21": "SEPA Direct Debit B2B", "MP22": "trattenuta su somme già riscosse",
    "MP23": "PagoPA",
}
CONDIZIONI = {"TP01": "a rate", "TP02": "pagamento completo", "TP03": "anticipo"}
TIPI_RITENUTA = {"RT01": "ritenuta persone fisiche", "RT02": "ritenuta persone giuridiche", "RT03": "contributo INPS",
                 "RT04": "contributo ENASARCO", "RT05": "contributo ENPAM", "RT06": "altro contributo previdenziale"}
C = Decimal("0.01")


class ErroreFattura(Exception):
    """Il file non è una fattura elettronica leggibile: la frase è per il titolare."""


# ------------------------------------------------------------------ dal file all'XML
def _ber(buf: bytes, i: int, fine: int, out: list, profondita: int = 0) -> int:
    """Visita un pezzo DER/BER (la busta CAdES di un .p7m): raccoglie il contenuto delle OCTET STRING, unendo i
    pezzi delle OCTET STRING "costruite" (il contenuto firmato spezzato in blocchi da 1000 byte)."""
    if profondita > 40:
        raise ValueError("troppo annidato")
    while i < fine:
        if buf[i] == 0 and i + 1 < fine and buf[i + 1] == 0:          # fine di una lunghezza indefinita
            return i + 2
        tag = buf[i]
        i += 1
        if (tag & 0x1F) == 0x1F:                                        # tag lungo
            while buf[i] & 0x80:
                i += 1
            i += 1
        lb = buf[i]
        i += 1
        indefinita = lb == 0x80
        if indefinita:
            n = None
        elif lb & 0x80:
            k = lb & 0x7F
            if k > 4:
                raise ValueError("lunghezza non valida")
            n = int.from_bytes(buf[i:i + k], "big")
            i += k
        else:
            n = lb
        costruito = bool(tag & 0x20)
        if costruito:
            figli: list = []
            if indefinita:
                i = _ber(buf, i, fine, figli, profondita + 1)
            else:
                if i + n > fine:
                    raise ValueError("lunghezza oltre il file")
                try:                                                    # un pezzo che non si capisce (certificato
                    _ber(buf, i, i + n, figli, profondita + 1)          # strano) non butta via il resto della busta
                except (ValueError, IndexError):
                    pass
                i += n
            if tag == 0x24:                                             # OCTET STRING costruita: un pezzo solo
                out.append(b"".join(figli))
            else:
                out.extend(figli)
        else:
            if n is None or i + n > fine:
                raise ValueError("lunghezza non valida")
            if tag == 0x04:
                out.append(bytes(buf[i:i + n]))
            i += n
    return i


def _da_p7m(raw: bytes) -> bytes | None:
    pezzi: list = []
    try:
        _ber(raw, 0, len(raw), pezzi)
    except (ValueError, IndexError):
        pezzi = []
    buoni = [p for p in pezzi if b"FatturaElettronica" in p and b"<" in p]
    if buoni:
        return max(buoni, key=len)
    # busta non leggibile: l'XML è spesso tutto di fila nel file
    m = re.search(rb"<\?xml.*?FatturaElettronica>", raw, re.S) or re.search(
        rb"<[A-Za-z0-9_]*:?FatturaElettronica[\s>].*?FatturaElettronica>", raw, re.S)
    return m.group(0) if m else None


def estrai_xml(dati) -> bytes:
    """Dal file caricato (XML, XML in base64, .p7m DER o base64) ai byte dell'XML della fattura."""
    if isinstance(dati, str):
        dati = dati.encode("utf-8")
    if not isinstance(dati, (bytes, bytearray)) or not dati:
        raise ErroreFattura("il file è vuoto")
    if len(dati) > MAX_BYTE:
        raise ErroreFattura("il file è troppo grande per una fattura")
    raw = bytes(dati)
    testo = raw.lstrip(b"\xef\xbb\xbf \t\r\n")
    if not testo.startswith(b"<"):
        if testo[:1] == b"\x30" and len(testo) > 1 and testo[1] >= 0x80:          # DER/BER: busta CAdES (.p7m)
            x = _da_p7m(testo)
            if x:
                return _ancora(x)
            raise ErroreFattura("il file firmato (.p7m) non contiene una fattura leggibile")
        # base64 (di un XML o di un .p7m)? solo se tutto il file è base64
        compatto = re.sub(rb"\s+", b"", testo)
        if compatto and re.fullmatch(rb"[A-Za-z0-9+/=_-]+", compatto):
            try:
                dec = base64.b64decode(compatto + b"=" * (-len(compatto) % 4),
                                       altchars=b"-_" if (b"-" in compatto or b"_" in compatto) else None)
            except (binascii.Error, ValueError):
                dec = b""
            if dec and len(dec) < len(raw):
                return estrai_xml(dec)
        raise ErroreFattura("il file non è una fattura elettronica (XML o .p7m)")
    return _ancora(testo)


def _ancora(x: bytes) -> bytes:
    x = x.lstrip(b"\xef\xbb\xbf \t\r\n")
    if not x.startswith(b"<"):
        i = x.find(b"<")
        if i < 0:
            raise ErroreFattura("il file non è una fattura elettronica (XML o .p7m)")
        x = x[i:]
    return x


# ------------------------------------------------------------------ utilità
def _locale(el) -> None:
    """Toglie gli spazi dei nomi (p:, ns2:, ...): si legge tutto per nome locale."""
    for e in el.iter():
        if isinstance(e.tag, str) and "}" in e.tag:
            e.tag = e.tag.split("}", 1)[1]
        elif isinstance(e.tag, str) and ":" in e.tag:
            e.tag = e.tag.split(":", 1)[1]


def _t(el, percorso: str, n: int = 500) -> str | None:
    if el is None:
        return None
    v = el.findtext(percorso)
    if v is None:
        return None
    v = re.sub(r"\s+", " ", v).strip()
    return v[:n] or None


def _dec(v) -> Decimal | None:
    if v is None:
        return None
    s = str(v).strip().replace(" ", "")
    if not s:
        return None
    if "," in s and "." not in s:                    # fuori norma ma capita: "12,50"
        s = s.replace(",", ".")
    try:
        d = Decimal(s)
    except InvalidOperation:
        return None
    return d if d.is_finite() else None


def _num(el, percorso: str) -> Decimal | None:
    return _dec(_t(el, percorso, 40))


def _data(v) -> str | None:
    s = str(v or "").strip()[:10]
    try:
        return date.fromisoformat(s).isoformat()
    except ValueError:
        return None


def _f(d: Decimal | None, cifre: int = 2) -> float | None:
    if d is None:
        return None
    return float(d.quantize(Decimal(1).scaleb(-cifre), rounding=ROUND_HALF_UP))


def _soggetto(el) -> dict:
    """Cedente o cessionario: identificativi, nome e sede."""
    if el is None:
        return {}
    da = el.find("DatiAnagrafici")
    an = da.find("Anagrafica") if da is not None else None
    den = _t(an, "Denominazione", 200)
    nome = " ".join(x for x in (_t(an, "Nome", 100), _t(an, "Cognome", 100)) if x) or None
    paese = _t(da, "IdFiscaleIVA/IdPaese", 2)
    piva = re.sub(r"\s", "", _t(da, "IdFiscaleIVA/IdCodice", 40) or "") or None
    sede = el.find("Sede")
    return {"nome": den or nome, "denominazione": den, "persona": nome if not den else None,
            "paese": paese, "piva": piva, "codice_fiscale": (_t(da, "CodiceFiscale", 20) or "").upper() or None,
            "regime_fiscale": _t(da, "RegimeFiscale", 4),
            "indirizzo": " ".join(x for x in (_t(sede, "Indirizzo", 120), _t(sede, "NumeroCivico", 10)) if x) or None,
            "cap": _t(sede, "CAP", 10), "comune": _t(sede, "Comune", 80), "provincia": _t(sede, "Provincia", 2),
            "nazione": _t(sede, "Nazione", 2), "email": _t(el, "Contatti/Email", 200), "telefono": _t(el, "Contatti/Telefono", 40)}


_SPESA_RE = re.compile(r"\b(trasport\w*|spedizion\w*|spese|contribut\w*|imball\w*|bollo|arrotondament\w*|sconto|"
                       r"abbuono|premio|cauzion\w*|resa|smaltiment\w*|eco ?contribut\w*|porto)\b", re.I)


def _riga(dl, anomalie: list) -> dict:
    n = _t(dl, "NumeroLinea", 10)
    codici = [{"tipo": _t(c, "CodiceTipo", 35), "valore": _t(c, "CodiceValore", 35)} for c in dl.findall("CodiceArticolo")]
    codici = [c for c in codici if c["valore"]]
    q = _num(dl, "Quantita")
    pu = _num(dl, "PrezzoUnitario") or Decimal("0")
    pt = _num(dl, "PrezzoTotale")
    sconti = []
    p = pu
    for s in dl.findall("ScontoMaggiorazione"):
        tipo = _t(s, "Tipo", 2) or "SC"
        perc, imp = _num(s, "Percentuale"), _num(s, "Importo")
        segno = Decimal(-1) if tipo == "SC" else Decimal(1)
        if perc is not None:
            p = p * (1 + segno * perc / 100)
        elif imp is not None:
            p = p + segno * imp
        sconti.append({"tipo": tipo, "percentuale": _f(perc), "importo": _f(imp)})
    atteso = p * (q if q is not None else 1)
    if pt is None:
        pt = atteso.quantize(C, rounding=ROUND_HALF_UP)
        anomalie.append(f"riga {n}: manca il prezzo totale")
    elif abs(atteso - pt) > Decimal("0.01"):
        anomalie.append(f"riga {n}: prezzo totale {pt} diverso da prezzo x quantità ({atteso.quantize(C)})")
    netto_unit = (pt / q) if q not in (None, Decimal(0)) else pt
    descr = _t(dl, "Descrizione", 1000) or ""
    tipo_cp = _t(dl, "TipoCessionePrestazione", 2)
    al = _num(dl, "AliquotaIVA")
    return {"numero": int(n) if n and n.isdigit() else None, "tipo_cessione": tipo_cp, "codici": codici,
            "codice": codici[0]["valore"] if codici else None, "descrizione": descr,
            "quantita": _f(q, 4), "unita": _t(dl, "UnitaMisura", 10), "prezzo_unitario": _f(pu, 6), "sconti": sconti,
            "prezzo_totale": _f(pt), "prezzo_netto_unitario": _f(netto_unit, 4),
            "aliquota": _f(al) if al is not None else None, "natura": _t(dl, "Natura", 5),
            "ritenuta": _t(dl, "Ritenuta", 2) == "SI",
            "data_inizio": _data(_t(dl, "DataInizioPeriodo")), "data_fine": _data(_t(dl, "DataFinePeriodo")),
            # una riga di spesa, sconto o abbuono non è un ricambio (per il confronto con gli ordini)
            "spesa": bool(tipo_cp in ("SC", "PR", "AB", "AC") or (pt is not None and pt <= 0) or _SPESA_RE.search(descr)),
            "_pt": pt}


def _scadenza(dp, data_doc: str | None) -> str | None:
    s = _data(_t(dp, "DataScadenzaPagamento"))
    if s:
        return s
    rif = _data(_t(dp, "DataRiferimentoTerminiPagamento")) or data_doc
    g = _t(dp, "GiorniTerminiPagamento", 4)
    if rif and g and g.isdigit():
        return (date.fromisoformat(rif) + timedelta(days=int(g))).isoformat()
    return rif


def _documento(body, anomalie_header: list) -> dict:
    anomalie = list(anomalie_header)
    dg = body.find("DatiGenerali/DatiGeneraliDocumento")
    if dg is None:
        raise ErroreFattura("nella fattura mancano i dati generali del documento")
    tipo = _t(dg, "TipoDocumento", 4) or ""
    numero = _t(dg, "Numero", 20)
    data_doc = _data(_t(dg, "Data"))
    if not numero or not data_doc or not re.fullmatch(r"TD\d\d", tipo):
        raise ErroreFattura("nella fattura mancano numero, data o tipo del documento")
    segno = -1 if tipo in NOTE_CREDITO else 1
    ritenute = []
    for r in dg.findall("DatiRitenuta"):
        ritenute.append({"tipo": _t(r, "TipoRitenuta", 4), "nome": TIPI_RITENUTA.get(_t(r, "TipoRitenuta", 4) or "", "ritenuta"),
                         "importo": _num(r, "ImportoRitenuta") or Decimal(0), "aliquota": _f(_num(r, "AliquotaRitenuta")),
                         "causale": _t(r, "CausalePagamento", 4)})
    bollo = _num(dg, "DatiBollo/ImportoBollo") if _t(dg, "DatiBollo/BolloVirtuale", 2) == "SI" else None
    cassa = [{"tipo": _t(c, "TipoCassa", 4), "importo": _f(_num(c, "ImportoContributoCassa")),
              "aliquota_iva": _f(_num(c, "AliquotaIVA"))} for c in dg.findall("DatiCassaPrevidenziale")]
    sconti_doc = [{"tipo": _t(s, "Tipo", 2), "percentuale": _f(_num(s, "Percentuale")), "importo": _f(_num(s, "Importo"))}
                  for s in dg.findall("ScontoMaggiorazione")]
    dichiarato = _num(dg, "ImportoTotaleDocumento")
    arrot_doc = _num(dg, "Arrotondamento") or Decimal(0)
    causale = " ".join(x for x in (_t(c, ".", 200) for c in dg.findall("Causale")) if x) or None

    bs = body.find("DatiBeniServizi")
    if bs is None:
        raise ErroreFattura("nella fattura mancano le righe (DatiBeniServizi)")
    righe = [_riga(dl, anomalie) for dl in bs.findall("DettaglioLinee")]
    per_aliquota: dict = {}
    for r in righe:
        k = (Decimal(str(r["aliquota"] or 0)), r["natura"])
        per_aliquota[k] = per_aliquota.get(k, Decimal(0)) + r.pop("_pt")
    riepilogo = []
    imponibile = iva = Decimal(0)
    split = False
    for rp in bs.findall("DatiRiepilogo"):
        al = _num(rp, "AliquotaIVA") or Decimal(0)
        nat = _t(rp, "Natura", 5)
        imp = _num(rp, "ImponibileImporto") or Decimal(0)
        tax = _num(rp, "Imposta") or Decimal(0)
        spese = _num(rp, "SpeseAccessorie")
        arr = _num(rp, "Arrotondamento")
        es = _t(rp, "EsigibilitaIVA", 1)
        split = split or es == "S"
        if abs((imp * al / 100).quantize(C, rounding=ROUND_HALF_UP) - tax) > Decimal("0.01"):
            anomalie.append(f"riepilogo al {al}%: imposta {tax} diversa da imponibile x aliquota")
        somma = per_aliquota.pop((al, nat), None)
        if somma is None:
            # stessa aliquota con una natura diversa sulle righe (o senza): si cerca per aliquota sola
            k2 = next((k for k in per_aliquota if k[0] == al), None)
            somma = per_aliquota.pop(k2) if k2 else Decimal(0)
        if abs(somma + (spese or 0) + (arr or 0) - imp) > Decimal("1"):
            anomalie.append(f"riepilogo al {al}%: imponibile {imp} diverso dalla somma delle righe ({somma})")
        riepilogo.append({"aliquota": _f(al), "natura": nat, "imponibile": _f(imp), "imposta": _f(tax),
                          "esigibilita": es, "spese_accessorie": _f(spese), "arrotondamento": _f(arr),
                          "riferimento_normativo": _t(rp, "RiferimentoNormativo", 100)})
        imponibile += imp
        iva += tax
    if not riepilogo:
        anomalie.append("manca il riepilogo IVA: totali calcolati dalle righe")
        for (al, nat), s in per_aliquota.items():
            tax = (s * al / 100).quantize(C, rounding=ROUND_HALF_UP)
            riepilogo.append({"aliquota": _f(al), "natura": nat, "imponibile": _f(s), "imposta": _f(tax),
                              "esigibilita": None, "spese_accessorie": None, "arrotondamento": None,
                              "riferimento_normativo": None})
            imponibile += s
            iva += tax
    elif per_aliquota and any(v for v in per_aliquota.values()):
        anomalie.append("righe con un'aliquota che non è nel riepilogo")
    calcolato = imponibile + iva + arrot_doc
    totale = dichiarato if dichiarato is not None else calcolato
    if dichiarato is not None and abs(dichiarato - calcolato) > Decimal("0.01") and \
            not (bollo and abs(dichiarato - calcolato - bollo) <= Decimal("0.01")):
        anomalie.append(f"totale dichiarato {dichiarato} diverso da imponibile + IVA ({calcolato.quantize(C)})")
    ritenuta = sum((r["importo"] for r in ritenute), Decimal(0))

    pagamenti = []
    for pg in body.findall("DatiPagamento"):
        cond = _t(pg, "CondizioniPagamento", 4)
        for dp in pg.findall("DettaglioPagamento"):
            mod = _t(dp, "ModalitaPagamento", 4)
            imp = _num(dp, "ImportoPagamento")
            pagamenti.append({"condizioni": cond, "condizioni_nome": CONDIZIONI.get(cond or ""), "modalita": mod,
                              "modalita_nome": MODALITA.get(mod or "", mod), "scadenza": _scadenza(dp, data_doc),
                              "importo": imp, "iban": (_t(dp, "IBAN", 34) or "").replace(" ", "") or None,
                              "istituto": _t(dp, "IstitutoFinanziario", 80), "beneficiario": _t(dp, "Beneficiario", 200),
                              "giorni": int(_t(dp, "GiorniTerminiPagamento", 4)) if (_t(dp, "GiorniTerminiPagamento", 4) or "").isdigit() else None})
    netto_calc = totale - ritenuta - (iva if split else 0)
    con_importo = [p for p in pagamenti if p["importo"] is not None]
    if con_importo:
        netto = sum((p["importo"] for p in con_importo), Decimal(0))
        # TP03 (anticipo) + TP02: le rate dicono già quanto pagare; con importi diversi dal netto si segnala soltanto
        if abs(netto - netto_calc) > Decimal("0.01") and not (bollo and abs(netto - netto_calc - bollo) <= Decimal("0.01")):
            anomalie.append(f"le rate ({netto.quantize(C)}) non tornano con il netto da pagare ({netto_calc.quantize(C)})")
    else:
        netto = netto_calc
        if pagamenti:                                      # rate senza importo: tutto sulla prima scadenza
            pagamenti[0]["importo"] = netto
    for p in pagamenti:
        p["importo"] = _f(p["importo"])
    ordini = [{"id_documento": _t(o, "IdDocumento", 20), "data": _data(_t(o, "Data")),
               "righe": [int(x.text) for x in o.findall("RiferimentoNumeroLinea") if (x.text or "").strip().isdigit()],
               "codice_commessa": _t(o, "CodiceCommessaConvenzione", 100)} for o in body.findall("DatiGenerali/DatiOrdineAcquisto")]
    ddt = [{"numero": _t(d, "NumeroDDT", 20), "data": _data(_t(d, "DataDDT")),
            "righe": [int(x.text) for x in d.findall("RiferimentoNumeroLinea") if (x.text or "").strip().isdigit()]}
           for d in body.findall("DatiGenerali/DatiDDT")]
    allegati = [_t(a, "NomeAttachment", 120) for a in body.findall("Allegati")]
    return {"tipo": tipo, "tipo_nome": TIPI_DOCUMENTO.get(tipo, tipo), "nota_credito": tipo in NOTE_CREDITO, "segno": segno,
            "divisa": _t(dg, "Divisa", 3) or "EUR", "numero": numero, "data": data_doc, "causale": causale,
            "righe": righe, "riepilogo": riepilogo, "imponibile": _f(imponibile), "iva": _f(iva), "totale": _f(totale),
            "totale_dichiarato": _f(dichiarato), "totale_calcolato": _f(calcolato), "arrotondamento": _f(arrot_doc) or None,
            "ritenute": [{**r, "importo": _f(r["importo"])} for r in ritenute], "ritenuta": _f(ritenuta),
            "bollo": _f(bollo), "cassa": cassa, "sconti": sconti_doc, "split_payment": split,
            "netto_a_pagare": _f(netto), "pagamenti": pagamenti, "ordini": ordini, "ddt": ddt,
            "allegati": [a for a in allegati if a], "anomalie": anomalie}


def leggi_fattura(dati) -> dict:
    """Legge una fattura elettronica (XML o .p7m): header + uno o più documenti. Errori -> ErroreFattura."""
    xml = estrai_xml(dati)
    testa = xml[:4096].upper()
    if b"<!DOCTYPE" in xml.upper()[:200_000] or b"<!ENTITY" in testa:
        raise ErroreFattura("il file contiene dichiarazioni non ammesse in una fattura elettronica")
    from .. import xml_sicuro as XS
    try:
        root = XS.fromstring(xml)          # ondata4-sicurezza: DOCTYPE/entità rifiutati in ogni codifica (anche UTF-16)
    except XS.XMLNonAmmesso:
        raise ErroreFattura("il file contiene dichiarazioni non ammesse in una fattura elettronica") from None
    except ET.ParseError:
        root = None
        # ondata 3: XML senza dichiarazione ma scritto in Latin-1/Windows-1252 (programmi vecchi: "Caffè", "Società"):
        # per il parser è UTF-8 rovinato. Si riprova leggendolo come Windows-1252, solo se non è UTF-8 valido.
        try:
            xml.decode("utf-8")
        except UnicodeDecodeError:
            testo = re.sub(r"^<\?xml[^>]*\?>", "", xml.decode("cp1252", "replace"))
            try:
                root = XS.fromstring(testo)
            except (ET.ParseError, XS.XMLNonAmmesso):
                root = None
        if root is None:
            raise ErroreFattura("il file XML è rovinato o incompleto") from None
    _locale(root)
    if root.tag == "FatturaElettronicaSemplificata":
        raise ErroreFattura("fattura semplificata (FSM10): inseriscila a mano")
    if root.tag != "FatturaElettronica":
        raise ErroreFattura("il file non è una fattura elettronica (manca FatturaElettronica)")
    h = root.find("FatturaElettronicaHeader")
    corpi = root.findall("FatturaElettronicaBody")
    if h is None or not corpi:
        raise ErroreFattura("la fattura è incompleta (manca l'intestazione o il corpo)")
    anom: list = []
    ced = _soggetto(h.find("CedentePrestatore"))
    if not ced.get("nome"):
        raise ErroreFattura("nella fattura manca il fornitore (cedente)")
    if not (ced.get("piva") or ced.get("codice_fiscale")):
        anom.append("il fornitore non ha partita IVA né codice fiscale")
    dt = h.find("DatiTrasmissione")
    return {"formato": (root.get("versione") or _t(dt, "FormatoTrasmissione", 5) or "").upper() or None,
            "trasmissione": {"progressivo": _t(dt, "ProgressivoInvio", 10), "codice_destinatario": _t(dt, "CodiceDestinatario", 7),
                             "pec": _t(dt, "PECDestinatario", 256),
                             "trasmittente": "".join(x for x in (_t(dt, "IdTrasmittente/IdPaese", 2), _t(dt, "IdTrasmittente/IdCodice", 28)) if x) or None},
            "cedente": ced, "cessionario": _soggetto(h.find("CessionarioCommittente")),
            "terzo": _soggetto(h.find("TerzoIntermediarioOSoggettoEmittente")) or None,
            "documenti": [_documento(b, anom) for b in corpi]}
