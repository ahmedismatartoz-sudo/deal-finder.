"""Contratto di vendita di un'auto usata in PDF (29/11, "Pratica completa" del gestionale).

    contratto_pdf(c) -> (pdf: bytes, firme: [{"ruolo", "pagina", "x", "y", "larghezza", "altezza"}])

`c` è il dizionario della pratica (vedi gestionale_pratica.dati_contratto). `firme` sono i riquadri della firma
(venditore e acquirente) in punti dall'angolo IN ALTO a sinistra della pagina: servono alla firma elettronica.

Testo: modello prudente in italiano, da far verificare al legale del commerciante (lo dice anche il piè di pagina).
Riferimenti: garanzia legale di conformità artt. 128 e seguenti del Codice del Consumo (D.Lgs. 206/2005) come
modificati dal D.Lgs. 170/2021; per i beni usati l'art. 133, comma 4, consente di limitare la durata della
responsabilità del venditore (e il termine di prescrizione) a un periodo non inferiore a un anno, per accordo tra le
parti (letto il 29/11 su brocardi.it, testo aggiornato al 22/10/2026). Foro del consumatore inderogabile (art. 66-bis
Codice del Consumo). Approvazione specifica delle clausole per iscritto (artt. 1341 e 1342 c.c.).
"""
from __future__ import annotations

import io
from xml.sax.saxutils import escape

NOTA_LEGALE = ("Modello di contratto predisposto da Skovo: da far verificare al proprio legale prima dell'uso. "
               "Non è una consulenza legale.")
PAGAMENTI = {"contanti": "contanti (nei limiti di legge)", "bonifico": "bonifico bancario", "assegno": "assegno",
             "assegno_circolare": "assegno circolare", "carta": "carta di pagamento",
             "finanziamento": "finanziamento", "misto": "modalità miste (vedi note)"}


def eur(v) -> str:
    try:
        n = float(v or 0)
    except (TypeError, ValueError):
        n = 0.0
    s = f"{n:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"€ {s}"


def data_it(v) -> str:
    s = str(v or "")
    if len(s) >= 10 and s[4] == "-":
        return f"{s[8:10]}/{s[5:7]}/{s[:4]}"
    return s or "____/____/________"


def _v(x, vuoto="________________") -> str:
    s = str(x if x not in (None, "") else "").strip()
    return s or vuoto


def indirizzo(d: dict) -> str:
    """"Via Roma 10, 20900 Monza (MB)"."""
    via = " ".join(y for y in (d.get("indirizzo"), d.get("civico")) if y)
    luogo = " ".join(y for y in (d.get("cap"), d.get("comune"), f"({d['provincia']})" if d.get("provincia") else "") if y)
    return ", ".join(x for x in (via, luogo) if x)


def nome_acquirente(a: dict) -> str:
    if a.get("tipo") == "azienda":
        return _v(a.get("denominazione"))
    return _v(" ".join(x for x in (a.get("nome"), a.get("cognome")) if x))


def contratto_pdf(c: dict) -> tuple[bytes, list]:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Flowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    ss = getSampleStyleSheet()
    H1 = ParagraphStyle("h1", parent=ss["Heading1"], fontSize=15, leading=19, spaceAfter=2, alignment=1)
    H2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=10.5, leading=13, spaceBefore=8, spaceAfter=3)
    N = ParagraphStyle("n", parent=ss["BodyText"], fontSize=9, leading=12, alignment=4)
    S = ParagraphStyle("s", parent=N, fontSize=7.6, leading=9.6, textColor=colors.HexColor("#555555"), alignment=0)
    C = ParagraphStyle("c", parent=N, alignment=1, fontSize=8.6)

    def P(t, st=N):
        return Paragraph(t, st)

    def e(x):
        return escape(str(x))

    ven, acq, auto, ec = c["venditore"], c["acquirente"], c["auto"], c["economico"]
    perm = c.get("permuta") or {}
    consumatore = acq.get("tipo") != "azienda"
    firme: list = []

    class RiquadroFirma(Flowable):
        """Riquadro della firma che ricorda dove è stato disegnato (pagina e posizione) per la firma elettronica."""
        def __init__(self, ruolo: str, w: float, h: float = 16 * mm):
            super().__init__()
            self.ruolo, self.width, self.height = ruolo, w, h

        def draw(self):
            cv = self.canv
            cv.setStrokeColor(colors.HexColor("#9a9a9a"))
            cv.setDash(2, 2)
            cv.rect(0, 0, self.width, self.height)
            x, y = cv.absolutePosition(0, 0)
            firme.append({"ruolo": self.ruolo, "pagina": cv.getPageNumber(), "x": round(x),
                          "y": round(A4[1] - y - self.height), "larghezza": round(self.width),
                          "altezza": round(self.height)})

    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=20 * mm, title="Contratto di vendita di autoveicolo usato",
                            author=ven.get("ragione_sociale") or "", subject="Contratto di vendita", creator="Skovo")
    larg = A4[0] - 36 * mm

    def piede(cv, d):
        cv.saveState()
        cv.setFont("Helvetica", 7)
        cv.setFillColor(colors.HexColor("#666666"))
        cv.drawString(18 * mm, 10 * mm, NOTA_LEGALE)
        cv.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Pagina {d.page}")
        cv.restoreState()

    sede_v, res_a = indirizzo(ven), indirizzo(acq)
    el = [P("CONTRATTO DI VENDITA DI AUTOVEICOLO USATO", H1),
          P(f"Contratto n. {e(_v(c.get('numero'), '____'))} del {e(data_it(c.get('data_contratto')))}", C),
          Spacer(1, 4 * mm), P("TRA", H2),
          P(f"<b>{e(_v(ven.get('ragione_sociale')))}</b>, con sede in {e(_v(sede_v))}, P.IVA {e(_v(ven.get('piva')))}"
            + (f", C.F. {e(ven['codice_fiscale'])}" if ven.get("codice_fiscale") and ven.get("codice_fiscale") != ven.get("piva") else "")
            + (f", in persona di {e(ven['legale_rappresentante'])}" if ven.get("legale_rappresentante") else "")
            + (f", PEC {e(ven['pec'])}" if ven.get("pec") else "") + " (di seguito «Venditore»)"),
          P("E", H2)]
    if consumatore:
        doc_id = " ".join(x for x in (acq.get("documento_tipo") or "documento", "n.", _v(acq.get("documento_numero")),
                                     f"rilasciato da {acq['documento_rilasciato_da']}" if acq.get("documento_rilasciato_da") else "",
                                     f"scadenza {data_it(acq['documento_scadenza'])}" if acq.get("documento_scadenza") else "") if x)
        el.append(P(f"<b>{e(nome_acquirente(acq))}</b>, C.F. {e(_v(acq.get('codice_fiscale')))}, residente in "
                    f"{e(_v(res_a))}, identificato con {e(doc_id)}"
                    + (f", email {e(acq['email'])}" if acq.get("email") else "")
                    + (f", tel. {e(acq['telefono'])}" if acq.get("telefono") else "") + " (di seguito «Acquirente»)"))
    else:
        el.append(P(f"<b>{e(nome_acquirente(acq))}</b>, con sede in {e(_v(res_a))}, P.IVA {e(_v(acq.get('piva')))}, "
                    f"C.F. {e(_v(acq.get('codice_fiscale')))}"
                    + (f", in persona di {e(' '.join(x for x in (acq.get('nome'), acq.get('cognome')) if x))}" if acq.get("nome") else "")
                    + (f", email {e(acq['email'])}" if acq.get("email") else "") + " (di seguito «Acquirente»)"))

    n = [0]

    def art(titolo, *paragrafi):
        n[0] += 1
        blocco = [P(f"Art. {n[0]} – {e(titolo)}", H2)] + [P(p) for p in paragrafi if p]
        el.append(KeepTogether(blocco))
        return n[0]

    rig = [["Marca e modello", f"{_v(auto.get('marca'))} {_v(auto.get('modello'), '')} {auto.get('versione') or ''}".strip()],
           ["Telaio (VIN)", _v(auto.get("telaio"))], ["Targa", _v(auto.get("targa"))],
           ["Prima immatricolazione", _v(auto.get("immatricolazione") or auto.get("anno"))],
           ["Chilometri dichiarati", f"{int(auto['km']):,}".replace(",", ".") + " km" if auto.get("km") not in (None, "") else _v(None)],
           ["Alimentazione / potenza", " / ".join(x for x in (auto.get("carburante"), f"{auto['potenza_kw']} kW" if auto.get("potenza_kw") else "") if x) or _v(None)],
           ["Colore", _v(auto.get("colore"))]]
    tab = Table([[P(f"<b>{e(a)}</b>", S), P(e(b))] for a, b in rig], colWidths=[48 * mm, larg - 48 * mm])
    tab.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#bbbbbb")),
                             ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f2f2f2"))]))
    n[0] += 1
    el += [P(f"Art. {n[0]} – Oggetto", H2),
           P("Il Venditore vende all'Acquirente, che acquista, l'autoveicolo usato di seguito descritto (di seguito "
             "«Veicolo»), nello stato di fatto in cui si trova, visionato e provato dall'Acquirente:"), Spacer(1, 2 * mm), tab]

    prezzo, caparra = float(ec.get("prezzo") or 0), float(ec.get("caparra") or 0)
    vperm = float(perm.get("valore") or 0) if perm.get("presente") else 0.0
    saldo = max(0.0, prezzo - caparra - vperm)
    tipo_cap = "caparra confirmatoria ai sensi dell'art. 1385 c.c" if ec.get("caparra_tipo") == "confirmatoria" else "acconto sul prezzo"
    pag = PAGAMENTI.get(ec.get("pagamento") or "", _v(ec.get("pagamento")))
    art("Prezzo e pagamento",
        f"Il prezzo complessivo è di <b>{e(eur(prezzo))}</b> ({e(c.get('dicitura_iva') or 'IVA compresa ove dovuta')}).",
        f"L'Acquirente versa alla firma {e(eur(caparra))} a titolo di {e(tipo_cap)}." if caparra else None,
        f"Una parte del prezzo, pari a {e(eur(vperm))}, è pagata con la cessione del veicolo in permuta descritto "
        "all'articolo seguente." if vperm else None,
        f"Il saldo di <b>{e(eur(saldo))}</b> sarà pagato mediante {e(pag)} entro la consegna del Veicolo"
        + (f" ({e(ec['pagamento_note'])})" if ec.get("pagamento_note") else "") + ". "
        "Il Veicolo resta di proprietà del Venditore fino al pagamento dell'intero prezzo (art. 1523 c.c.)."
        if saldo else "Il prezzo risulta interamente pagato alla firma.")
    if perm.get("presente"):
        art("Permuta",
            f"L'Acquirente cede al Venditore il veicolo {e(_v(perm.get('marca')))} {e(_v(perm.get('modello'), ''))}, "
            f"targa {e(_v(perm.get('targa')))}, telaio {e(_v(perm.get('telaio')))}, km {e(_v(perm.get('km')))}, "
            f"per il valore concordato di {e(eur(vperm))}.",
            "L'Acquirente dichiara che il veicolo in permuta è di sua esclusiva proprietà, libero da fermi "
            "amministrativi, ipoteche, privilegi, finanziamenti in corso e diritti di terzi, e che non ha subito danni "
            "strutturali o manomissioni del contachilometri a lui noti e non dichiarati. In caso contrario il valore "
            "concordato potrà essere rivisto o la permuta risolta. Il veicolo in permuta sarà consegnato con i "
            "documenti e le chiavi entro la consegna del Veicolo.")
    art("Consegna",
        f"La consegna del Veicolo avverrà il {e(data_it(c.get('data_consegna')))} presso "
        f"{e(_v(c.get('luogo_consegna') or sede_v))}, contro il pagamento del saldo. Con la consegna passano "
        "all'Acquirente i rischi del Veicolo. Insieme al Veicolo sono consegnati il documento unico/carta di "
        "circolazione, il certificato di proprietà ove presente, le chiavi e la documentazione disponibile.")
    art("Stato del Veicolo e chilometraggio",
        "L'Acquirente dichiara di aver visionato e provato il Veicolo e di averlo trovato di suo gradimento, tenuto "
        "conto dell'età, dei chilometri percorsi e dell'usura normale per un veicolo usato, che non costituisce "
        "difetto di conformità.",
        f"Difetti e particolarità segnalati all'Acquirente: {e(c['stato_note'])}." if c.get("stato_note")
        else "Il Venditore non ha segnalato difetti particolari oltre all'usura normale.",
        f"Il chilometraggio indicato ({e(_v(auto.get('km')))} km) è quello letto sul contachilometri alla data del "
        "contratto. Il Venditore dichiara che, per quanto a sua conoscenza e sulla base della documentazione "
        "disponibile, il contachilometri non è stato manomesso.")
    mesi = int(c.get("garanzia_mesi") or 24)
    if consumatore:
        g = [f"Al Veicolo si applica la garanzia legale di conformità prevista dagli artt. 128 e seguenti del Codice "
             f"del Consumo (D.Lgs. 206/2005, come modificato dal D.Lgs. 170/2021). La durata ordinaria è di 24 mesi "
             f"dalla consegna."]
        if mesi < 24:
            g.append(f"Trattandosi di bene usato, le parti concordano espressamente, ai sensi dell'art. 133, comma 4, "
                     f"del Codice del Consumo, di limitare la durata della responsabilità del Venditore e il termine "
                     f"di prescrizione a <b>{mesi} mesi</b> dalla consegna (in ogni caso non meno di 12 mesi).")
        g.append("Restano fermi tutti gli altri diritti che il Codice del Consumo riconosce all'Acquirente "
                 "consumatore, che non possono essere esclusi o limitati per contratto. Eventuali garanzie "
                 "convenzionali aggiuntive sono regolate da documento separato.")
        art_garanzia = art("Garanzia legale", *g)
    else:
        art_garanzia = art("Garanzia",
                           "L'Acquirente agisce nell'esercizio della propria attività imprenditoriale o professionale: "
                           "non si applica il Codice del Consumo e vale la garanzia per i vizi prevista dagli artt. "
                           "1490 e seguenti del codice civile, nei termini dell'art. 1495 c.c.")
    carico = "dell'Acquirente" if c.get("passaggio_carico") != "venditore" else "del Venditore"
    art("Passaggio di proprietà",
        f"Le spese del passaggio di proprietà (imposta provinciale di trascrizione, emolumenti, bolli e diritti) sono "
        f"a carico {carico}"
        + (f", per un importo indicativo di {e(eur(c['costo_passaggio']))}" if c.get("costo_passaggio") else "") + ". "
        "Il Venditore cura l'autentica della firma e la presentazione della pratica presso uno Sportello Telematico "
        "dell'Automobilista (STA) entro 60 giorni dall'autentica. Fino alla registrazione del passaggio "
        "l'Acquirente è custode del Veicolo dalla consegna e risponde delle violazioni commesse con esso.")
    art("Inadempimento",
        "In caso di inadempimento di una delle parti si applicano "
        "le norme del codice civile" + (" e, per la caparra confirmatoria, l'art. 1385 c.c" if caparra and ec.get("caparra_tipo") == "confirmatoria" else "") + ".")
    art("Dati personali",
        "I dati delle parti sono trattati dal Venditore, titolare del trattamento, per l'esecuzione del contratto e "
        "per gli obblighi di legge (art. 6, par. 1, lett. b) e c) del Regolamento UE 2016/679), e conservati per il "
        "tempo previsto dalle norme fiscali. L'Acquirente può esercitare i diritti degli artt. 15-22 del Regolamento "
        "scrivendo al Venditore.")
    if consumatore:
        art_foro = art("Foro competente",
                       "Per ogni controversia è competente il giudice del luogo di residenza o di domicilio "
                       "dell'Acquirente consumatore (art. 66-bis del Codice del Consumo).")
    else:
        art_foro = art("Foro competente",
                       f"Per ogni controversia è competente in via esclusiva il Foro di {e(_v(c.get('foro') or ven.get('comune')))}.")
    if c.get("clausole_extra"):
        art("Altri accordi", e(c["clausole_extra"]))
    art("Disposizioni finali",
        "Il contratto è redatto in duplice originale (o firmato elettronicamente: in tal caso ogni parte riceve il "
        "documento firmato). Qualsiasi modifica richiede la forma scritta. Per quanto non previsto si applicano le "
        "norme del codice civile e, se l'Acquirente è un consumatore, del Codice del Consumo.")

    el.append(Spacer(1, 6 * mm))
    luogo = _v(c.get("luogo_firma") or ven.get("comune"))
    el.append(P(f"Luogo e data: {e(luogo)}, {e(data_it(c.get('data_contratto')))}"))
    el.append(Spacer(1, 3 * mm))
    w = (larg - 10 * mm) / 2
    firme_tab = Table([[P("<b>Il Venditore</b>", S), P("<b>L'Acquirente</b>", S)],
                       [RiquadroFirma("venditore", w), RiquadroFirma("acquirente", w)]],
                      colWidths=[w + 5 * mm, w + 5 * mm])
    firme_tab.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    el.append(KeepTogether([firme_tab]))
    if (consumatore and mesi < 24) or not consumatore:
        el.append(Spacer(1, 5 * mm))
        cosa = f"l'art. {art_garanzia} (durata della garanzia)" if consumatore else f"l'art. {art_foro} (foro competente)"
        el.append(P(f"Ai sensi degli artt. 1341 e 1342 c.c. l'Acquirente dichiara di approvare specificamente {cosa}.", N))
        el.append(Spacer(1, 2 * mm))
        approv = Table([[P("<b>L'Acquirente</b> (approvazione specifica)", S)], [RiquadroFirma("acquirente_clausole", w)]],
                       colWidths=[w + 5 * mm], hAlign="RIGHT")
        approv.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        el.append(KeepTogether([approv]))
    el.append(Spacer(1, 6 * mm))
    el.append(P(NOTA_LEGALE, S))
    doc.build(el, onFirstPage=piede, onLaterPages=piede)
    return out.getvalue(), firme
