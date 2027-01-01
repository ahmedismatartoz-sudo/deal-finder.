"""23/12 carte: il motore dei documenti del salone (contratti, lettere, ricevute, preventivi) in PDF e in Word.

Un documento è un dizionario semplice, senza niente di grafico dentro: così si salva, si rilegge e si corregge una parte
sola («correggi la clausola 3») lasciando le altre identiche.

  {"titolo", "sottotitolo", "salone": {"nome", "righe": [...]},
   "destinatario": [righe], "luogo_data": "Monza, 23/12/2026", "oggetto": "...",          (lettere)
   "parti": [{"ruolo", "righe": [...]}],
   "numerate": True,                                                                      (clausole con il numero)
   "clausole": [{"chiave", "titolo", "testo": [paragrafi], "tabella": [[a, b], ...], "totale": bool, "dopo": [...],
                 "piccolo": bool, "insieme": bool}],                          (insieme = mai spezzata fra due pagine)
   "firme": [{"ruolo", "nome"}], "approvazioni": [{"ruolo", "nome", "testo", "chiavi": [...]}], "riquadro": "testo"}

Nei testi **così** è grassetto; tutto il resto è testo semplice (mai HTML: viene sempre protetto). Nelle approvazioni
{art:chiave} diventa «l'art. 7 (Garanzia legale)»: se la clausola non c'è più, l'approvazione sparisce da sola.
"""
from __future__ import annotations

import io
import re
import unicodedata
from xml.sax.saxutils import escape

INCHIOSTRO, GRIGIO, FILO, FONDO = "#1b2430", "#5b6573", "#cfd5dd", "#f4f6f8"


def pulito(s) -> str:
    """Testo che i caratteri del PDF sanno scrivere: «Ionuț» -> «Ionut» (prima usciva un quadratino nero)."""
    out = []
    for c in str(s if s is not None else ""):
        if c in "\n\t":
            out.append(c)
            continue
        try:
            c.encode("cp1252")
            if ord(c) >= 32 and not 127 <= ord(c) < 160:
                out.append(c)
        except UnicodeEncodeError:
            fuori = {"\u202f": " ", "\u2009": " ", "\u2212": "-", "\u2011": "-", "\u2192": "->", "\u2610": "[ ]", "\u0142": "l",
                     "\u0141": "L", "\u0111": "d", "\u0110": "D", "\u0131": "i"}.get(c)
            if fuori is None:
                fuori = "".join(x for x in unicodedata.normalize("NFKD", c) if not unicodedata.combining(x) and ord(x) < 256)
            out.append(fuori)
    return "".join(out)


def _ricco(t) -> str:
    s = escape(pulito(t))
    # 24/12: i link delle relazioni [titolo](https://…) si toccano anche nel PDF
    s = re.sub(r"\[([^\]\n]+)\]\((https?://[^)\s]+)\)", lambda m: f'<link href="{m.group(2).replace(chr(34), "%22")}" color="#1a56db">{m.group(1)}</link>', s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s, flags=re.S)
    return s.replace("\n", "<br/>")


def _nudo(t) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"\1", str(t if t is not None else ""), flags=re.S)


def numero_di(doc: dict, chiave: str) -> int | None:
    for i, c in enumerate(doc.get("clausole") or []):
        if c.get("chiave") == chiave:
            return i + 1
    return None


def approvazioni(doc: dict) -> list[dict]:
    """Le approvazioni ancora valide, con i numeri di adesso (togliendo o aggiungendo una clausola si rinumerano)."""
    out = []
    for a in doc.get("approvazioni") or []:
        vive = [(k, numero_di(doc, k)) for k in a.get("chiavi") or []]
        vive = [(k, n) for k, n in vive if n]
        if a.get("chiavi") and not vive:
            continue
        titoli = {c.get("chiave"): c.get("titolo") for c in doc["clausole"]}
        elenco = [f"l'art. {n} ({_minuscola(titoli[k])})" for k, n in vive]
        testo = str(a["testo"]).replace("{articoli}", " e ".join([", ".join(elenco[:-1]), elenco[-1]] if len(elenco) > 1 else elenco))
        out.append({**a, "testo": testo})
    return out


def _minuscola(s) -> str:
    s = str(s or "")
    return s[:1].lower() + s[1:]


def titolo_clausola(doc: dict, i: int) -> str:
    t = str(doc["clausole"][i].get("titolo") or "")
    return f"Art. {i + 1} – {t}" if doc.get("numerate") else t


def testo_clausola(c: dict) -> str:
    pezzi = [_nudo(x) for x in c.get("testo") or []]
    pezzi += [": ".join(_nudo(x) for x in r) for r in c.get("tabella") or []]
    pezzi += [_nudo(x) for x in c.get("dopo") or []]
    return "\n".join(pezzi)


# ================================================================== PDF
def pdf(doc: dict) -> tuple[bytes, list]:
    """-> (PDF, riquadri delle firme [{"ruolo", "pagina", "x", "y", "larghezza", "altezza"}] in punti dall'alto)."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.platypus import CondPageBreak, Flowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    ink, grigio, filo, fondo = (colors.HexColor(x) for x in (INCHIOSTRO, GRIGIO, FILO, FONDO))
    N = ParagraphStyle("n", fontName="Helvetica", fontSize=9.4, leading=12.8, textColor=ink, spaceAfter=3.2, allowWidows=0,
                       allowOrphans=0)
    NOME = ParagraphStyle("nome", parent=N, fontName="Helvetica-Bold", fontSize=12.5, leading=15, spaceAfter=0)
    S = ParagraphStyle("s", parent=N, fontSize=8, leading=10.6, textColor=grigio, spaceAfter=0)
    SD = ParagraphStyle("sd", parent=S, alignment=2)
    H1 = ParagraphStyle("h1", parent=N, fontName="Helvetica-Bold", fontSize=15.5, leading=19, spaceAfter=1)
    H2 = ParagraphStyle("h2", parent=N, fontName="Helvetica-Bold", fontSize=10.2, leading=13, spaceBefore=0, spaceAfter=2.4,
                        keepWithNext=1)
    D = ParagraphStyle("d", parent=N, alignment=2, spaceAfter=0)
    CELLA = ParagraphStyle("cella", parent=N, spaceAfter=0)
    larg = A4[0] - 38 * mm
    firme: list = []

    class Riquadro(Flowable):
        def __init__(self, ruolo: str, w: float, h: float = 17 * mm):
            super().__init__()
            self.ruolo, self.width, self.height = ruolo, w, h

        def draw(self):
            cv = self.canv
            cv.setStrokeColor(grigio)
            cv.setLineWidth(0.6)
            cv.line(0, 2, self.width, 2)
            x, y = cv.absolutePosition(0, 0)
            firme.append({"ruolo": self.ruolo, "pagina": cv.getPageNumber(), "x": round(x),
                          "y": round(A4[1] - y - self.height), "larghezza": round(self.width), "altezza": round(self.height)})

    piede = " · ".join(pulito(x) for x in ((doc.get("salone") or {}).get("nome"), doc.get("piede") or doc.get("titolo")) if x)

    class Contate(Canvas):
        """«Pagina 1 di 3»: il totale si sa solo alla fine."""
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self._fatte = []

        def showPage(self):
            self._fatte.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            tot = len(self._fatte)
            for st in self._fatte:
                self.__dict__.update(st)
                self.saveState()
                self.setFont("Helvetica", 7.4)
                self.setFillColor(grigio)
                self.drawString(19 * mm, 10 * mm, piede[:110])
                self.drawRightString(A4[0] - 19 * mm, 10 * mm, f"Pagina {self._pageNumber} di {tot}")
                self.restoreState()
                super().showPage()
            super().save()

    def P(t, st=None):
        return Paragraph(_ricco(t), st or N)

    def tabella(righe, totale=False, soldi=False):
        n = max(len(r) for r in righe)
        righe = [list(r) + [""] * (n - len(r)) for r in righe]
        if soldi or totale:
            w = [larg * 0.68, larg * 0.32] if n == 2 else [larg / n] * n
        else:
            w = [larg * 0.36, larg * 0.64] if n == 2 else [larg / n] * n
        dx = ParagraphStyle("dx", parent=CELLA, alignment=2)
        dati = []
        for k, r in enumerate(righe):
            forte = totale and k == len(righe) - 1
            riga = []
            for j, x in enumerate(r):
                st = dx if (soldi or totale) and j == n - 1 else (S if j == 0 and n == 2 and not (soldi or totale) else CELLA)
                x = f"**{_nudo(x)}**" if forte and x else x
                riga.append(P(x, st))
            dati.append(riga)
        t = Table(dati, colWidths=w, hAlign="LEFT")
        stile = [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBELOW", (0, 0), (-1, -1), 0.5, filo),
                 ("LINEABOVE", (0, 0), (-1, 0), 0.5, filo), ("TOPPADDING", (0, 0), (-1, -1), 3.4),
                 ("BOTTOMPADDING", (0, 0), (-1, -1), 3.8), ("LEFTPADDING", (0, 0), (0, -1), 4), ("RIGHTPADDING", (-1, 0), (-1, -1), 4)]
        if totale:
            stile.append(("BACKGROUND", (0, len(dati) - 1), (-1, len(dati) - 1), fondo))
        t.setStyle(TableStyle(stile))
        return t

    el: list = []
    sal = doc.get("salone") or {}
    lettera = bool(doc.get("destinatario") or doc.get("oggetto")) and not doc.get("parti")
    if lettera:                                          # una lettera respira più di un contratto
        N = ParagraphStyle("nl", parent=N, fontSize=10.4, leading=14.6, spaceAfter=7)
        CELLA = ParagraphStyle("cl", parent=N, spaceAfter=0)
    if sal.get("nome") or sal.get("righe"):
        testa = Table([[P(sal.get("nome") or "", NOME), [P(x, SD) for x in sal.get("righe") or []]]],
                      colWidths=[larg * 0.46, larg * 0.54])
        testa.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                   ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                                   ("LINEBELOW", (0, 0), (-1, -1), 1.1, ink)]))
        el += [testa, Spacer(1, 6 * mm)]
    if lettera:
        if doc.get("destinatario"):
            righe = [P(x, CELLA) for x in doc["destinatario"]]
            t = Table([["", righe]], colWidths=[larg * 0.54, larg * 0.46])
            t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
            el += [t, Spacer(1, 6 * mm)]
        if doc.get("luogo_data"):
            el += [P(doc["luogo_data"]), Spacer(1, 4 * mm)]
        if doc.get("oggetto"):
            el += [P(f"**Oggetto: {_nudo(doc['oggetto'])}**"), Spacer(1, 4 * mm)]
    else:
        el.append(P(doc["titolo"].upper() if doc.get("numerate") else doc["titolo"], H1))
        if doc.get("sottotitolo"):
            el.append(P(doc["sottotitolo"], ParagraphStyle("sub", parent=S, fontSize=9, leading=12)))
        el.append(Spacer(1, 4 * mm))
    parti = doc.get("parti") or []
    if parti:
        celle = [[[P(p["ruolo"], S)] + [P(x, CELLA) for x in p["righe"]] for p in parti]]
        t = Table(celle, colWidths=[larg / len(parti)] * len(parti))
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), fondo), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                               ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                               ("LINEAFTER", (0, 0), (-2, -1), 3, colors.white)]))
        el += [t, Spacer(1, 2 * mm)]
    for x in doc.get("premessa") or []:
        el.append(P(x))
    ultima: list = []                                    # l'ultima clausola va con le firme: mai una pagina di sole firme
    n_cl = len(doc.get("clausole") or [])
    for i, c in enumerate(doc.get("clausole") or []):
        blocco: list = []
        if c.get("titolo"):
            blocco += [Spacer(1, 5.5), P(titolo_clausola(doc, i), H2)]
        st = S if c.get("piccolo") else N
        for x in c.get("testo") or []:
            blocco.append(P(x, ParagraphStyle("sp", parent=S, spaceAfter=3) if st is S else N))
        if c.get("tabella"):
            blocco += [Spacer(1, 1 * mm), tabella(c["tabella"], bool(c.get("totale")), bool(c.get("soldi"))), Spacer(1, 2 * mm)]
        for x in c.get("dopo") or []:
            blocco.append(P(x, st))
        if i == n_cl - 1 and len(blocco) <= 6 and not c.get("tabella") and doc.get("firme"):
            ultima = blocco
        elif c.get("insieme") or (len(blocco) <= 5 and not (c.get("tabella") and len(c["tabella"]) > 12)):
            el.append(KeepTogether(blocco))
        else:
            el.append(CondPageBreak(32 * mm))
            el += blocco
    if doc.get("riquadro"):
        t = Table([[P(doc["riquadro"], S)]], colWidths=[larg], rowHeights=[32 * mm])
        t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, filo), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("LEFTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 5)]))
    w = (larg - 14 * mm) / 2

    def firma_tab(lista):
        r1 = [P(f["nome"], S) for f in lista]
        r2 = [Riquadro(f["ruolo"], w) for f in lista]
        while len(r1) < 2:                               # una firma sola: a destra
            r1.insert(0, "")
            r2.insert(0, "")
        t2 = Table([r1, r2], colWidths=[w + 14 * mm, w])
        t2.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                                ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
        return t2
    if doc.get("firme"):
        coda = ultima + [Spacer(1, 6 * mm)]
        if doc.get("luogo_data") and not lettera:
            coda += [P("Luogo e data: " + str(doc["luogo_data"])), Spacer(1, 3 * mm)]
        coda.append(firma_tab(doc["firme"]))
        el.append(KeepTogether(coda))
    for a in approvazioni(doc):
        el.append(KeepTogether([Spacer(1, 6 * mm), P(a["testo"]), Spacer(1, 2 * mm), firma_tab([a])]))
    if doc.get("riquadro"):
        el.append(KeepTogether([Spacer(1, 7 * mm), t]))
    out = io.BytesIO()
    d = SimpleDocTemplate(out, pagesize=A4, leftMargin=19 * mm - 6, rightMargin=19 * mm - 6, topMargin=15 * mm, bottomMargin=19 * mm,
                          title=pulito(doc["titolo"]), author=pulito(sal.get("nome") or ""), creator="Skovo Studio")
    d.build(el, canvasmaker=Contate)
    return out.getvalue(), firme


# ================================================================== Word
def _corse(t, base: str = "") -> str:
    from .studio_chat import _xml_ok
    out = []
    for i, pezzo in enumerate(re.split(r"\*\*(.+?)\*\*", str(t if t is not None else ""), flags=re.S)):
        if not pezzo:
            continue
        rpr = ("<w:b/>" if i % 2 else "") + base
        for j, riga in enumerate(pezzo.split("\n")):
            if j:
                out.append("<w:r><w:br/></w:r>")
            out.append(f'<w:r>{f"<w:rPr>{rpr}</w:rPr>" if rpr else ""}<w:t xml:space="preserve">{_xml_ok(riga)}</w:t></w:r>')
    return "".join(out)


def _par(t, stile: str | None = None, extra: str = "", base: str = "") -> str:
    ppr = (f'<w:pStyle w:val="{stile}"/>' if stile else "") + extra
    return f"<w:p>{f'<w:pPr>{ppr}</w:pPr>' if ppr else ''}{_corse(t, base)}</w:p>"


_BORDI_NO = "".join(f'<w:{b} w:val="nil"/>' for b in ("top", "left", "bottom", "right", "insideH", "insideV"))
_BORDI_SI = ("".join(f'<w:{b} w:val="single" w:sz="4" w:space="0" w:color="CFD5DD"/>' for b in ("top",)) + '<w:left w:val="nil"/>'
             + '<w:bottom w:val="single" w:sz="4" w:space="0" w:color="CFD5DD"/><w:right w:val="nil"/>'
             + '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="CFD5DD"/><w:insideV w:val="nil"/>')
_LARG_W = 9638                                       # larghezza utile A4 con margini di 2 cm (in ventesimi di punto)


def _tab(righe: list[list[str]], larghezze: list[float], bordi: bool = True, fondo_riga: int | None = None, fondo: bool = False) -> str:
    """righe = celle già in XML di paragrafi."""
    ww = [int(_LARG_W * x) for x in larghezze]
    tr = []
    for k, r in enumerate(righe):
        celle = []
        for x, w in zip(r, ww):
            ombra = '<w:shd w:val="clear" w:color="auto" w:fill="F4F6F8"/>' if fondo or k == fondo_riga else ""
            celle.append(f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/>{ombra}</w:tcPr>{x}</w:tc>')
        tr.append(f'<w:tr><w:trPr><w:cantSplit/></w:trPr>{"".join(celle)}</w:tr>')
    return (f'<w:tbl><w:tblPr><w:tblW w:w="{sum(ww)}" w:type="dxa"/><w:tblBorders>{_BORDI_SI if bordi else _BORDI_NO}</w:tblBorders>'
            '<w:tblLayout w:type="fixed"/><w:tblCellMar><w:top w:w="50" w:type="dxa"/><w:left w:w="80" w:type="dxa"/>'
            '<w:bottom w:w="50" w:type="dxa"/><w:right w:w="80" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>'
            + "".join(f'<w:gridCol w:w="{w}"/>' for w in ww) + "</w:tblGrid>" + "".join(tr) + "</w:tbl>")


def docx(doc: dict) -> bytes:
    """Lo stesso documento in Word, da modificare a mano: stesse clausole, stesse parole."""
    from .studio_chat import docx_pacchetto
    g = '<w:color w:val="5B6573"/><w:sz w:val="17"/>'
    stretto, destra, vuota = '<w:spacing w:after="0"/>', '<w:spacing w:after="0"/><w:jc w:val="right"/>', "<w:p/>"
    x: list[str] = []
    sal = doc.get("salone") or {}
    if sal.get("nome") or sal.get("righe"):
        x.append(_tab([[_par(f"**{sal.get('nome') or ''}**", extra=stretto, base='<w:sz w:val="26"/>'),
                        "".join(_par(r, extra=destra, base=g) for r in sal.get("righe") or []) or vuota]], [0.46, 0.54], bordi=False))
        x.append(vuota)
    lettera = bool(doc.get("destinatario") or doc.get("oggetto")) and not doc.get("parti")
    if lettera:
        if doc.get("destinatario"):
            x += [_tab([[vuota, "".join(_par(r, extra=stretto) for r in doc["destinatario"])]], [0.54, 0.46], bordi=False), vuota]
        if doc.get("luogo_data"):
            x.append(_par(doc["luogo_data"]))
        if doc.get("oggetto"):
            x.append(_par(f"**Oggetto: {_nudo(doc['oggetto'])}**"))
    else:
        x.append(_par(doc["titolo"].upper() if doc.get("numerate") else doc["titolo"], "Title"))
        if doc.get("sottotitolo"):
            x.append(_par(doc["sottotitolo"], base=g))
    if doc.get("parti"):
        x += [_tab([["".join([_par(p["ruolo"], extra=stretto, base=g)] + [_par(r, extra=stretto) for r in p["righe"]])
                     for p in doc["parti"]]], [1 / len(doc["parti"])] * len(doc["parti"]), bordi=False, fondo=True), vuota]
    x += [_par(t) for t in doc.get("premessa") or []]
    for i, c in enumerate(doc.get("clausole") or []):
        base = g if c.get("piccolo") else ""
        if c.get("titolo"):
            x.append(_par(titolo_clausola(doc, i), "Heading1"))
        x += [_par(t, base=base) for t in c.get("testo") or []]
        if c.get("tabella"):
            n = max(len(r) for r in c["tabella"])
            soldi = bool(c.get("totale") or c.get("soldi"))
            larg = ([0.68, 0.32] if soldi else [0.36, 0.64]) if n == 2 else [1 / n] * n
            ult = len(c["tabella"]) - 1
            righe = [[_par(f"**{_nudo(v)}**" if c.get("totale") and k == ult and v else v,
                           extra=destra if soldi and j == n - 1 else stretto) for j, v in enumerate(list(r) + [""] * (n - len(r)))]
                     for k, r in enumerate(c["tabella"])]
            x += [_tab(righe, larg, fondo_riga=ult if c.get("totale") else None), vuota]
        x += [_par(t, base=base) for t in c.get("dopo") or []]

    def firme(lista):
        celle = [_par(f["nome"], extra='<w:keepNext/><w:spacing w:after="480"/>', base=g) + _par("_" * 34, extra=stretto) for f in lista]
        while len(celle) < 2:
            celle.insert(0, vuota)
        return _tab([celle], [0.5, 0.5], bordi=False)
    if doc.get("firme"):
        x.append(vuota)
        if doc.get("luogo_data") and not lettera:
            x.append(_par("Luogo e data: " + str(doc["luogo_data"]), extra="<w:keepNext/>"))
        x.append(firme(doc["firme"]))
    for a in approvazioni(doc):
        x += [vuota, _par(a["testo"], extra="<w:keepNext/>"), firme([a])]
    if doc.get("riquadro"):
        x += [vuota, _par(doc["riquadro"], base=g)]
    x.append(vuota)
    return docx_pacchetto("".join(x), " · ".join(str(y) for y in (sal.get("nome"), doc.get("piede") or doc.get("titolo")) if y))
