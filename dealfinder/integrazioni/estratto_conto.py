"""Lettura degli estratti conto scaricati dall'home banking (12/12, Skovo Studio, modulo "conti").

Formati: CSV (anche con righe di intestazione della banca, ";" "," o tab, importi all'italiana "1.234,56" o colonne
Dare/Avere), Excel .xlsx (letto senza librerie esterne: è uno zip di XML), CAMT.053 (ISO 20022, XML), CBI "RH"
(rendicontazione movimenti di c/c, record 61/62/63/64 da 120 caratteri), OFX e QIF. Il vecchio .xls e il PDF non si
leggono in modo affidabile: si chiede di scaricare CSV, Excel o CBI.

leggi(contenuto, nome) -> {"formato", "movimenti": [{data, valuta, importo, descrizione, controparte, causale, rif}],
                           "saldo", "saldo_il", "iban"}
Importi con il segno: + entrata, - uscita. Nessuna rete, nessun database. Sicurezza: niente DOCTYPE/ENTITY negli
XML, dimensione massima, al massimo MAX_MOVIMENTI movimenti.
"""
from __future__ import annotations

import csv
import io
import re
import unicodedata
import zipfile
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta

MAX_BYTE = 15 * 1024 * 1024
MAX_MOVIMENTI = 20000


class ErroreFile(ValueError):
    """Il file non si legge: il messaggio è già una frase da mostrare al titolare."""


# ------------------------------------------------------------------ piccoli aiuti
def _norm(s) -> str:
    t = unicodedata.normalize("NFD", str(s or "")).lower()
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", t).strip()


def _pulisci(s, n: int = 500) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()[:n]


def importo(v) -> float | None:
    """'1.234,56' '-1.234,56' '1,234.56' '1234.56' '€ 12,50' '(12,50)' '12,50-' '+5' -> numero; None se non lo è."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return round(float(v), 2)
    s = str(v).strip().replace(" ", "").replace(" ", "").replace("€", "").replace("EUR", "").replace("eur", "")
    # ondata 3: il meno "tipografico" di Excel/Numbers (U+2212) e il trattino lungo, gli spazi stretti delle migliaia
    # (U+202F, U+2009): prima il movimento spariva senza dire niente
    s = s.replace("\u2212", "-").replace("\u2013", "-").replace("\u2014", "-").replace("\u202f", "").replace("\u2009", "")
    if not s:
        return None
    neg = False
    m = re.fullmatch(r"(.*?\d)(CR|DR|DB)\.?", s, re.I)      # "12,50 CR" / "12,50 DR" (alcune banche e carte)
    if m:
        s, neg = m.group(1), m.group(2).upper() != "CR"
    if s.startswith("(") and s.endswith(")"):
        neg, s = True, s[1:-1]
    if s.endswith("-"):
        neg, s = True, s[:-1]
    if s.startswith("+"):
        s = s[1:]
    if s.startswith("-"):
        neg, s = not neg, s[1:]
    if s.startswith("(") and s.endswith(")"):        # "-(12,50)" / "€(12,50)"
        neg, s = True, s[1:-1]
    if not re.fullmatch(r"[0-9.,']+", s) or not re.search(r"\d", s):
        return None
    s = s.replace("'", "")
    if "," in s and "." in s:
        dec = "," if s.rfind(",") > s.rfind(".") else "."
        s = s.replace("." if dec == "," else ",", "").replace(dec, ".")
    elif "," in s:
        if s.count(",") > 1:
            s = s.replace(",", "")
        else:
            s = s.replace(",", ".")
    elif "." in s:
        parti = s.split(".")
        if len(parti) > 2 or (len(parti[-1]) == 3 and parti[0] not in ("", "0")):
            s = s.replace(".", "")                      # 1.234 = milleduecentotrentaquattro (all'italiana)
    try:
        x = float(s)
    except ValueError:
        return None
    if x != x or x in (float("inf"), float("-inf")) or abs(x) >= 1e12:
        return None
    return round(-x if neg else x, 2)


def data(v, giorno_prima: bool = True) -> date | None:
    """Date delle banche: 31/12/2026, 31/12/26, 31-12-2026, 31.12.2026, 2026-12-31, 20261231, seriale di Excel."""
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if 20000 < v < 80000:                            # data di Excel (giorni dal 30/12/1899)
            return date(1899, 12, 30) + timedelta(days=int(v))
        v = str(int(v))
    s = str(v).strip()[:30]
    m = re.match(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", s)          # 2026-12-31, 2026/12/31, 2026.12.31
    n = _MESE_NOME_RE.match(_norm(s)) if re.search(r"[A-Za-z]", s) else None
    if m:
        y, mo, d = int(m[1]), int(m[2]), int(m[3])
    elif n:                                              # ondata 3: "12 dic 2026", "31-dic-26", "1 dicembre 2026"
        d, mo, y = int(n[1]), _MESI_NOMI[n[2][:3]], int(n[3])
        if y < 100:
            y += 2000 if y < 70 else 1900
    else:
        m = re.match(r"^(\d{1,2})[/.\-'](\d{1,2})[/.\-'](\d{2,4})\b", s)
        if m:
            a, b, y = int(m[1]), int(m[2]), int(m[3])
            d, mo = (a, b) if giorno_prima else (b, a)
            if mo > 12 and d <= 12:
                d, mo = mo, d
        else:
            m = re.match(r"^(\d{4})(\d{2})(\d{2})", s)
            if m:
                y, mo, d = int(m[1]), int(m[2]), int(m[3])
            else:
                m = re.fullmatch(r"(\d{2})(\d{2})(\d{2})", s)       # GGMMAA (CBI)
                if not m:
                    try:
                        f = float(s.replace(",", "."))
                    except ValueError:
                        return None
                    return data(f) if 20000 < f < 80000 else None
                d, mo, y = int(m[1]), int(m[2]), int(m[3])
        if y < 100:
            y += 2000 if y < 70 else 1900
    try:
        return date(y, mo, d)
    except ValueError:
        return None


_MESI_NOMI = {"gen": 1, "feb": 2, "mar": 3, "apr": 4, "mag": 5, "giu": 6, "lug": 7, "ago": 8, "set": 9, "ott": 10, "nov": 11,
              "dic": 12, "jan": 1, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "dec": 12}
_MESE_NOME_RE = re.compile(r"^(\d{1,2})[\s/.\-']*(" + "|".join(_MESI_NOMI) + r")[a-z]*\.?[\s/.\-']*(\d{2,4})\b")


def _mov(d, imp, descr="", controparte=None, valuta=None, causale=None, rif=None) -> dict | None:
    if d is None or imp is None or imp == 0:
        return None
    return {"data": d, "valuta": valuta, "importo": round(float(imp), 2), "descrizione": _pulisci(descr, 1000),
            "controparte": _pulisci(controparte, 200) or None, "causale": _pulisci(causale, 40) or None,
            "rif": _pulisci(rif, 120) or None}


def _ris(formato, movimenti, saldo=None, saldo_il=None, iban=None) -> dict:
    movimenti = [m for m in movimenti if m][:MAX_MOVIMENTI]
    return {"formato": formato, "movimenti": movimenti, "saldo": saldo, "saldo_il": saldo_il,
            "iban": (re.sub(r"\s", "", iban).upper()[:34] if iban else None)}


def _testo(b: bytes) -> str:
    # ondata 3: "testo Unicode" di Excel e alcuni home banking salvano in UTF-16 (con o senza BOM): prima il file
    # diventava una fila di caratteri nulli e "non trovo le colonne"
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        try:
            return b.decode("utf-16")
        except UnicodeDecodeError:
            pass
    elif len(b) >= 4 and b[:200].count(b"\x00") * 3 >= len(b[:200]):
        for enc in ("utf-16-le", "utf-16-be"):
            try:
                t = b.decode(enc)
            except UnicodeDecodeError:
                continue
            if t[:200].isprintable() or "\n" in t[:2000]:
                return t
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            continue
    return b.decode("latin-1", "replace")


# ------------------------------------------------------------------ tabelle (CSV ed Excel)
_DATA = ("data contabile", "data operazione", "data registrazione", "data contabilizzazione", "data", "date",
         "booking date", "data mov", "data movimento")
_VALUTA = ("data valuta", "valuta", "value date")
_IMPORTO = ("importo", "amount", "importo eur", "importo (eur)", "importo in euro", "movimento")
_DARE = ("dare", "uscite", "addebiti", "addebito", "uscita", "debit", "importo dare", "addebiti (euro)")
_AVERE = ("avere", "entrate", "accrediti", "accredito", "entrata", "credit", "importo avere", "accrediti (euro)")
_DESCR = ("descrizione", "descrizione operazione", "causale", "dettagli", "dettaglio", "operazione", "descrizione estesa",
          "motivo", "note", "informazioni", "description", "concetto", "riferimento", "descrizione movimento")
_CONTRO = ("beneficiario", "ordinante", "controparte", "nome controparte", "beneficiario/ordinante", "esercente")
_SALDO = ("saldo", "saldo contabile", "balance", "saldo progressivo")


def _colonna(intest: list[str], nomi: tuple, escludi: tuple = ()) -> int | None:
    h = [_norm(x).strip(" :*") for x in intest]
    for nome in nomi:                                    # prima la corrispondenza esatta, nell'ordine di preferenza
        for i, x in enumerate(h):
            if x == nome and not any(e in x for e in escludi):
                return i
    for nome in nomi:
        for i, x in enumerate(h):
            if x.startswith(nome) and not any(e in x for e in escludi):
                return i
    return None


def _tabella(righe: list[list], formato: str) -> dict:
    righe = [[("" if c is None else c) for c in r] for r in righe if r and any(str(c).strip() for c in r if c is not None)]
    testa = None
    for i, r in enumerate(righe[:40]):
        h = [_norm(c) for c in r]
        if any(x.startswith("data") or x in ("date", "booking date") for x in h) and \
                any(x.startswith(k) for x in h for k in _IMPORTO + _DARE + _AVERE):
            testa = i
            break
    if testa is None:
        raise ErroreFile("non trovo le colonne Data e Importo: scarica dalla banca l'elenco movimenti in CSV o Excel")
    intest = [str(c) for c in righe[testa]]
    c_data = _colonna(intest, _DATA, ("valuta",))
    c_val = _colonna(intest, _VALUTA)
    if c_val == c_data:
        c_val = None
    c_imp = _colonna(intest, _IMPORTO, ("dare", "avere"))
    c_dare, c_avere = _colonna(intest, _DARE), _colonna(intest, _AVERE)
    c_descr = [i for i in dict.fromkeys(_colonna(intest, (n,), ("data",)) for n in _DESCR) if i is not None]
    c_contro = _colonna(intest, _CONTRO)
    c_saldo = _colonna(intest, _SALDO)
    c_causale = _colonna(intest, ("causale abi", "codice causale", "cod. causale", "abi"))
    c_segno = _colonna(intest, ("segno", "d/a", "dare/avere", "d/c", "c/d", "tipo movimento", "dare avere"))
    if c_data is None or (c_imp is None and c_dare is None and c_avere is None):
        raise ErroreFile("non trovo le colonne Data e Importo: scarica dalla banca l'elenco movimenti in CSV o Excel")
    giorno_prima = _ordine_date([r[c_data] for r in righe[testa + 1:] if c_data < len(r)],
                                inglese=_norm(intest[c_data]) in ("date", "booking date", "transaction date", "posting date"))
    movimenti, ultimo_saldo = [], None
    for r in righe[testa + 1:]:
        cella = lambda i: r[i] if i is not None and i < len(r) else ""
        d = data(cella(c_data), giorno_prima)
        if d is None:
            continue
        if c_imp is not None and importo(cella(c_imp)) is not None:
            imp = importo(cella(c_imp))
            # ondata 3: importo sempre positivo e una colonna "Segno" (D/A, C/D, +/-, Dare/Avere): prima l'affitto
            # pagato diventava un incasso
            sg = _norm(cella(c_segno)) if c_segno is not None else ""
            if sg and imp is not None:
                if sg in ("d", "-", "dare", "addebito", "uscita", "debit", "dr", "db") or sg.startswith(("dare", "addeb", "usc", "debit")):
                    imp = -abs(imp)
                elif sg in ("a", "c", "+", "avere", "accredito", "entrata", "credit", "cr") or sg.startswith(("avere", "accred", "entr", "credit")):
                    imp = abs(imp)
        else:
            dare, avere = importo(cella(c_dare)), importo(cella(c_avere))
            imp = (abs(avere) if avere else 0) - (abs(dare) if dare else 0)
        descr = " ".join(_pulisci(cella(i)) for i in c_descr if i not in (c_causale,) and _pulisci(cella(i)))
        m = _mov(d, imp, descr, cella(c_contro) if c_contro is not None else None, data(cella(c_val), giorno_prima),
                 cella(c_causale) if c_causale is not None else None)
        if m:
            movimenti.append(m)
            s = importo(cella(c_saldo)) if c_saldo is not None else None
            if s is not None and (ultimo_saldo is None or d >= ultimo_saldo[1]):
                ultimo_saldo = (s, d)
    if not movimenti:
        raise ErroreFile("nel file non ci sono movimenti con data e importo")
    return _ris(formato, movimenti, *(ultimo_saldo or (None, None)))


def _ordine_date(valori, inglese: bool = False) -> bool:
    """True se le date sono giorno/mese (Italia), False se mese/giorno (alcuni export in inglese). Se nessuna data
    lo dice (tutti i giorni fino al 12), vale l'intestazione: "Date" in inglese = mese/giorno (ondata 3: un export
    inglese di inizio mese leggeva il 12/01 come 12 gennaio invece che 1 dicembre)."""
    for v in valori:
        m = re.match(r"^\s*(\d{1,2})[/.\-](\d{1,2})[/.\-]", str(v or ""))
        if m:
            if int(m[1]) > 12:
                return True
            if int(m[2]) > 12:
                return False
    return not inglese


def leggi_csv(b: bytes) -> dict:
    t = _testo(b)
    prime = [l for l in t.splitlines()[:40] if l.strip()]
    conta = {sep: max((l.count(sep) for l in prime), default=0) for sep in (";", "\t", ",", "|")}
    ordine = sorted((x for x in conta if conta[x]), key=lambda k: (-conta[k], k != ";"))
    if not ordine:
        raise ErroreFile("il file non sembra un elenco di movimenti (CSV)")
    # ondata 3: il separatore più frequente non è sempre quello giusto (una descrizione piena di virgole in un file
    # con il ";"): si provano tutti, vince quello che legge più movimenti
    out, errore = None, None
    for sep in ordine:
        try:
            r = _tabella(list(csv.reader(io.StringIO(t), delimiter=sep)), "csv")
        except (ErroreFile, csv.Error) as e:
            errore = errore or e
            continue
        if out is None or len(r["movimenti"]) > len(out["movimenti"]):
            out = r
    if out is None:
        raise errore if isinstance(errore, ErroreFile) else ErroreFile("il file non sembra un elenco di movimenti (CSV)")
    m = re.search(r"IT\d{2}[A-Z]\d{10}[0-9A-Z]{12}", re.sub(r"(?<=[0-9A-Z]) (?=[0-9A-Z])", "", t[:3000].upper()))
    if m and not out.get("iban"):
        out["iban"] = m.group(0)
    return out


def _xml_sicuro(b: bytes):
    testa = b[:4096].upper()
    if b"<!DOCTYPE" in b.upper()[:200_000] or b"<!ENTITY" in testa:
        raise ErroreFile("file XML non accettato")
    from .. import xml_sicuro as XS
    try:
        return XS.fromstring(b)            # ondata4-sicurezza: DOCTYPE/entità rifiutati in ogni codifica (anche UTF-16)
    except XS.XMLNonAmmesso:
        raise ErroreFile("file XML non accettato") from None
    except ET.ParseError:
        raise ErroreFile("il file XML è rovinato")


def leggi_xlsx(b: bytes) -> dict:
    try:
        z = zipfile.ZipFile(io.BytesIO(b))
    except zipfile.BadZipFile:
        raise ErroreFile("il file Excel è rovinato")
    nomi = z.namelist()
    if sum(i.file_size for i in z.infolist()) > 60 * 1024 * 1024:
        raise ErroreFile("il file Excel è troppo grande")
    ns = lambda e: e.split("}", 1)[-1]
    condivisi = []
    if "xl/sharedStrings.xml" in nomi:
        for si in _xml_sicuro(z.read("xl/sharedStrings.xml")):
            condivisi.append("".join(x.text or "" for x in si.iter() if ns(x.tag) == "t"))
    fogli = sorted(n for n in nomi if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n))
    if not fogli:
        raise ErroreFile("nel file Excel non trovo fogli")
    foglio = "xl/worksheets/sheet1.xml" if "xl/worksheets/sheet1.xml" in fogli else fogli[0]
    righe = []
    for row in _xml_sicuro(z.read(foglio)).iter():
        if ns(row.tag) != "row":
            continue
        r: list = []
        for c in row:
            if ns(c.tag) != "c":
                continue
            ref = c.get("r") or ""
            lettere = re.match(r"[A-Z]+", ref)
            if lettere:
                col = 0
                for ch in lettere.group(0):
                    col = col * 26 + ord(ch) - 64
                while len(r) < col - 1:
                    r.append("")
            tipo = c.get("t")
            v = next((x.text for x in c if ns(x.tag) == "v"), None)
            if tipo == "s" and v is not None:
                val = condivisi[int(v)] if v.isdigit() and int(v) < len(condivisi) else ""
            elif tipo == "inlineStr":
                val = "".join(x.text or "" for x in c.iter() if ns(x.tag) == "t")
            elif tipo in ("str", "e", "b"):
                val = v or ""
            else:
                try:
                    val = float(v) if v not in (None, "") else ""
                except ValueError:
                    val = v or ""
            r.append(val)
        righe.append(r)
        if len(righe) > MAX_MOVIMENTI + 50:
            break
    return _tabella(righe, "xlsx")


# ------------------------------------------------------------------ CAMT.053 (ISO 20022)
def leggi_camt(b: bytes) -> dict:
    radice = _xml_sicuro(b)
    ln = lambda e: e.tag.split("}", 1)[-1]

    def figlio(e, *percorso):
        for nome in percorso:
            if e is None:
                return None
            e = next((x for x in e if ln(x) == nome), None)
        return e

    def testo(e, *percorso):
        x = figlio(e, *percorso)
        return (x.text or "").strip() if x is not None and x.text else None

    stmts = [e for e in radice.iter() if ln(e) in ("Stmt", "Rpt")]
    if not stmts:
        raise ErroreFile("il file XML non è un estratto conto CAMT.053")
    movimenti, saldo, saldo_il, iban = [], None, None, None
    for st in stmts:
        iban = iban or testo(st, "Acct", "Id", "IBAN")
        for bal in (x for x in st if ln(x) == "Bal"):
            cod = testo(bal, "Tp", "CdOrPrtry", "Cd")
            if cod in ("CLBD", "ITBD", "CLAV"):
                amt = importo(testo(bal, "Amt"))
                d = data(testo(bal, "Dt", "Dt") or (testo(bal, "Dt", "DtTm") or "")[:10])
                if amt is not None and (saldo_il is None or (d and d >= saldo_il)) and (cod != "CLAV" or saldo is None):
                    saldo = -amt if testo(bal, "CdtDbtInd") == "DBIT" else amt
                    saldo_il = d
        for n in (x for x in st if ln(x) == "Ntry"):
            sts = testo(n, "Sts") or testo(n, "Sts", "Cd")
            if sts and sts not in ("BOOK",):
                continue
            amt = importo(testo(n, "Amt"))
            if amt is None:
                continue
            # ISO 20022: CdtDbtInd è il verso del movimento stesso, anche per uno storno (RvslInd=true): un addebito
            # stornato arriva come CRDT. Ondata 3: prima lo si girava, e lo storno di un SDD diventava un'altra uscita
            credito = testo(n, "CdtDbtInd") == "CRDT"
            d = data(testo(n, "BookgDt", "Dt") or (testo(n, "BookgDt", "DtTm") or "")[:10])
            val = data(testo(n, "ValDt", "Dt") or (testo(n, "ValDt", "DtTm") or "")[:10])
            tx = [x for x in n.iter() if ln(x) == "TxDtls"]
            parti, contro = [], None
            for t in tx or [n]:
                parti += [(u.text or "").strip() for u in t.iter() if ln(u) == "Ustrd" and u.text]
                lato = "Dbtr" if credito else "Cdtr"
                rp = figlio(t, "RltdPties", lato)
                if rp is not None:
                    contro = contro or testo(rp, "Nm") or testo(rp, "Pty", "Nm")
                info = testo(t, "AddtlTxInf")
                if info:
                    parti.append(info)
            info = testo(n, "AddtlNtryInf")
            if info:
                parti.insert(0, info)
            causale = testo(n, "BkTxCd", "Prtry", "Cd") or testo(n, "BkTxCd", "Domn", "Fmly", "SubFmlyCd")
            movimenti.append(_mov(d, abs(amt) if credito else -abs(amt), " ".join(dict.fromkeys(parti)), contro, val,
                                 causale, testo(n, "AcctSvcrRef") or testo(n, "NtryRef")))
    if not any(movimenti):
        raise ErroreFile("nell'estratto conto non ci sono movimenti")
    return _ris("camt", movimenti, saldo, saldo_il, iban)


# ------------------------------------------------------------------ CBI "RH" (movimenti di c/c, 120 caratteri)
def _cbi_importo(s: str) -> float | None:
    s = s.strip()
    if not s:
        return None
    if "," in s:
        return importo(s.lstrip("0") or "0")
    return round(int(s) / 100, 2) if s.isdigit() else None


def leggi_cbi(b: bytes) -> dict:
    t = _testo(b).replace("\r", "")
    righe = t.split("\n") if "\n" in t.strip() else [t[i:i + 120] for i in range(0, len(t), 120)]
    righe = [r.ljust(120) for r in righe if r.strip()]
    movimenti, saldo, saldo_il, iban = [], None, None, None
    ultimo = None
    for r in righe:
        tipo = r[1:3]
        if tipo == "61":
            m = re.search(r"IT\d{2}[A-Z]\d{10}[0-9A-Z]{12}", r.replace(" ", ""))
            iban = iban or (m.group(0) if m else None)
        elif tipo == "62":
            d_val, d_reg = data(r[13:19]), data(r[19:25])
            segno = r[25:26]
            imp = _cbi_importo(r[26:41])
            if imp is None or segno not in ("C", "D"):
                continue
            ultimo = _mov(d_reg or d_val, imp if segno == "C" else -imp, r[86:120], None, d_val, r[41:43].strip(),
                          r[61:77].strip())
            if ultimo:
                movimenti.append(ultimo)
        elif tipo == "63" and ultimo is not None:
            extra = _pulisci(r[13:120])
            if extra:
                ultimo["descrizione"] = _pulisci(ultimo["descrizione"] + " " + extra, 1000)
                m = re.search(r"(?:ORD(?:INANTE)?|BEN(?:EFICIARIO)?|DA|A FAVORE DI)[:.]?\s+([A-Z][A-Z0-9 .&'-]{2,60}?)(?:\s{2,}|$|\s+(?:IBAN|CRO|TRN|RIF))", extra.upper())
                if m and not ultimo.get("controparte"):
                    ultimo["controparte"] = m.group(1).strip().title()
        elif tipo == "64":
            d = data(r[13:19])
            segno = r[19:20]
            imp = _cbi_importo(r[20:35])
            if imp is not None and segno in ("C", "D"):
                saldo, saldo_il = (imp if segno == "C" else -imp), d
    if not movimenti:
        raise ErroreFile("nel file CBI non ci sono movimenti (record 62)")
    return _ris("cbi", movimenti, saldo, saldo_il, iban)


# ------------------------------------------------------------------ OFX e QIF
def leggi_ofx(b: bytes) -> dict:
    t = _testo(b)

    def campo(blocco, nome):
        m = re.search(rf"<{nome}>\s*([^<\r\n]*)", blocco, re.I)
        return m.group(1).strip() if m else None
    movimenti = []
    for bl in re.findall(r"<STMTTRN>(.*?)(?:</STMTTRN>|(?=<STMTTRN>)|(?=</BANKTRANLIST>))", t, re.S | re.I):
        imp = importo(campo(bl, "TRNAMT"))
        movimenti.append(_mov(data((campo(bl, "DTPOSTED") or "")[:8]), imp,
                              " ".join(x for x in (campo(bl, "NAME"), campo(bl, "MEMO")) if x), campo(bl, "NAME"),
                              data((campo(bl, "DTUSER") or "")[:8]), campo(bl, "TRNTYPE"), campo(bl, "FITID")))
    if not any(movimenti):
        raise ErroreFile("nel file OFX non ci sono movimenti")
    bal = re.search(r"<LEDGERBAL>(.*?)(?:</LEDGERBAL>|<AVAILBAL>|$)", t, re.S | re.I)
    saldo = importo(campo(bal.group(1), "BALAMT")) if bal else None
    saldo_il = data((campo(bal.group(1), "DTASOF") or "")[:8]) if bal else None
    return _ris("ofx", movimenti, saldo, saldo_il, campo(t, "ACCTID"))


def leggi_qif(b: bytes) -> dict:
    t = _testo(b).replace("\r", "")
    blocchi, cur = [], {}
    for riga in t.split("\n"):
        if not riga.strip() or riga.startswith("!"):
            continue
        if riga.startswith("^"):
            blocchi.append(cur)
            cur = {}
            continue
        cur.setdefault(riga[0], riga[1:].strip())
    if cur:
        blocchi.append(cur)
    giorno_prima = _ordine_date([x.get("D") for x in blocchi])
    movimenti = [_mov(data(x.get("D", "").replace("'", "/").replace(" ", ""), giorno_prima), importo(x.get("T") or x.get("U")),
                      " ".join(v for v in (x.get("P"), x.get("M")) if v), x.get("P"), None, None, x.get("N"))
                 for x in blocchi]
    if not any(movimenti):
        raise ErroreFile("nel file QIF non ci sono movimenti")
    return _ris("qif", movimenti)


# ------------------------------------------------------------------ ingresso unico
def formato(b: bytes, nome: str = "") -> str:
    n = (nome or "").lower()
    testa = b[:2048].lstrip(b"\xef\xbb\xbf \r\n\t")
    if b[:4] == b"PK\x03\x04":
        return "xlsx"
    if b[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return "xls"
    if b[:5] == b"%PDF-":
        return "pdf"
    up = b[:4096].upper()
    if b"OFXHEADER" in up or b"<OFX>" in up:
        return "ofx"
    if testa.startswith(b"<") and (b"CAMT.05" in up or b"BKTOCSTMRSTMT" in up or b"<STMT>" in up or b"<RPT>" in up):
        return "camt"
    if testa.startswith(b"<"):
        return "xml"
    if testa[:5].upper().startswith(b"!TYPE") or n.endswith(".qif"):
        return "qif"
    if re.match(rb"^ ?(RH|61|62)", testa) and (re.search(rb"(?m)^ 62", b[:20000]) or re.search(rb" 62\d{7}", b[:20000])):
        return "cbi"
    return "csv"


def leggi(contenuto: bytes, nome: str = "") -> dict:
    if not contenuto:
        raise ErroreFile("il file è vuoto")
    if len(contenuto) > MAX_BYTE:
        raise ErroreFile("il file è troppo grande (massimo 15 MB)")
    f = formato(contenuto, nome)
    if f == "xls":
        raise ErroreFile("il vecchio formato Excel .xls non si legge: dalla banca scarica CSV o Excel .xlsx (o salvalo come .xlsx)")
    if f == "pdf":
        raise ErroreFile("il PDF dell'estratto conto non si legge in modo sicuro: dalla banca scarica i movimenti in CSV, Excel o CBI")
    if f == "xml":
        raise ErroreFile("questo XML non è un estratto conto CAMT.053")
    return {"xlsx": leggi_xlsx, "ofx": leggi_ofx, "camt": leggi_camt, "qif": leggi_qif, "cbi": leggi_cbi,
            "csv": leggi_csv}[f](contenuto)
