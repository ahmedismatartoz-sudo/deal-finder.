"""18/12 titolare: «insegna a Jarvis a fare preventivi, documenti, contratti, calcolare finanziamenti in maniera molto
profonda». Primo blocco, tutto calcolato dal codice (mai dal modello) e senza servizi esterni:

  calcola_finanziamento  rata alla francese e TAEG (stesse formule del simulatore del sito, gestionale_rata), più
                         durate a confronto, maxi-rata finale (balloon) e provvigione del salone. Per il titolare;
                         verso il cliente vale l'esempio rappresentativo completo (TUB art. 123) e «salvo approvazione».
  prezzo_minimo          fin dove scendere su un'auto: comprata a + spese segnate + margine che vuole tenere.
  costi_cliente          passaggio di proprietà (IPT della pratica del gestionale) e bollo annuo (tariffe base
                         nazionali per kW e classe Euro, superbollo oltre 185 kW).
  proposta_acquisto      PDF della proposta d'acquisto/preventivo di vendita con tutte le voci, permuta scalata,
                         caparra e (se chiesto) l'esempio di finanziamento; salvato nei documenti dell'auto.
  documenti_vendita      cosa serve per vendere quell'auto a quel cliente (privato/azienda, finanziamento, permuta) e
                         controllo del limite dei contanti.
  lettera_consegna       PDF del verbale di consegna (chiavi, documenti, km, carburante, accessori, firme).
Valori fiscali e di legge indicativi, da verificare: lo dicono anche i documenti.
"""
from __future__ import annotations

import io
import logging
from datetime import date
from html import escape

from . import studio_dati as D

log = logging.getLogger("studio")

LIMITE_CONTANTI = 5000            # euro, dal 1/1/2023 (art. 49 D.Lgs. 231/2007): da 5.000 € in su non in contanti
SUPERBOLLO_KW = 185
SUPERBOLLO_EURO_KW = 20.0
# Bollo auto, tariffe base nazionali €/kW: (fino a 100 kW, oltre 100 kW). Alcune regioni maggiorano.
BOLLO_KW = {"euro0": (3.00, 4.50), "euro1": (2.90, 4.35), "euro2": (2.80, 4.20), "euro3": (2.70, 4.05),
            "euro4": (2.58, 3.87), "euro5": (2.58, 3.87), "euro6": (2.58, 3.87)}


def _eur(v) -> str:
    v = float(v or 0)
    s = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return (s[:-3] if s.endswith(",00") else s) + " €"


def _f(v, vuoto=None):
    if v in (None, ""):
        return vuoto
    try:
        return float(str(v).replace("€", "").replace(" ", "").replace(".", "").replace(",", ".")) \
            if isinstance(v, str) and "," in v else float(v)
    except (TypeError, ValueError):
        raise D.Errore(f"numero non valido: {v}")


def _auto(conn, did: int, a: dict) -> dict | None:
    if a.get("id") in (None, "") and a.get("auto_id") in (None, "") and not (a.get("testo") or a.get("auto")):
        return None
    from .studio_tutto import _auto as A
    return dict(A(conn, did, a))


def _nome(g: dict) -> str:
    return " ".join(str(x) for x in (g.get("marca"), g.get("modello"), g.get("versione")) if x)


# ------------------------------------------------------------------ finanziamento
def _rata(capitale: float, tan: float, n: int, balloon: float = 0.0) -> float:
    i = tan / 100 / 12
    if i == 0:
        return round((capitale - balloon) / n, 2)
    return round((capitale - balloon / (1 + i) ** n) * i / (1 - (1 + i) ** -n), 2)


def calcolo(prezzo: float, anticipo: float, n: int, tan: float, istruttoria: float = 0, incasso: float = 0,
            bollo: float = 16.0, balloon: float = 0, provvigione_pct: float = 0) -> dict:
    from .gestionale_rata import taeg
    credito = round(prezzo - anticipo, 2)
    if credito < 1000:
        raise D.Errore("il credito deve essere almeno 1.000 €")
    if balloon >= credito:
        raise D.Errore("la maxi-rata finale deve essere più bassa del credito")
    finanziato = round(credito + istruttoria + bollo, 2)
    r = _rata(finanziato, tan, n, balloon)
    rata_tot = round(r + incasso, 2)
    flussi = [(k / 12, rata_tot + (balloon if k == n else 0)) for k in range(1, n + 1)]
    dovuto = round(rata_tot * n + balloon, 2)
    t = taeg(credito, flussi)
    return {"durata": n, "anticipo": anticipo, "credito": credito, "rata": rata_tot, "maxi_rata": balloon or None,
            "tan": tan, "taeg": round(t, 2), "dovuto": dovuto, "costo_credito": round(dovuto - credito, 2),
            "prezzo_totale": round(anticipo + dovuto, 2),
            "provvigione": round(credito * provvigione_pct / 100, 2) if provvigione_pct else None}


def calcola_finanziamento(conn, user: dict, a: dict) -> dict:
    from . import gestionale as G
    from .gestionale_rata import impostazioni
    did = user["id"]
    g = _auto(conn, did, a)
    prezzo = _f(a.get("prezzo")) or (float(g["prezzo"]) if g and g.get("prezzo") else None)
    if not prezzo:
        raise D.Errore("di quale auto o di che prezzo? dimmi l'auto o l'importo")
    imp = impostazioni(G._salone(conn, did))
    tan = _f(a.get("tan"), imp["tan"])
    stimato = tan is None
    if stimato:
        tan = 8.9                                          # esempio: nessun TAN del salone in Impostazioni
    istr = _f(a.get("spese_istruttoria"), imp["istruttoria"] if not stimato else 300.0)
    inc = _f(a.get("spese_incasso"), imp["incasso"] if not stimato else 3.0)
    bollo = _f(a.get("imposta_bollo"), imp["bollo"] or 16.0)
    anticipo = _f(a.get("anticipo"))
    if anticipo is None:
        anticipo = round(prezzo * (imp["anticipo_pct"] or 20) / 100 / 100) * 100
    balloon = _f(a.get("maxi_rata"), 0) or 0
    if a.get("maxi_rata_pct"):
        balloon = round((prezzo - anticipo) * _f(a["maxi_rata_pct"]) / 100 / 100) * 100
    durate = a.get("durate") or ([int(a["durata"])] if a.get("durata") else [36, 48, 60, 72])
    durate = sorted({int(x) for x in durate if 12 <= int(x) <= 96})
    prov = _f(a.get("provvigione_pct"), 0) or 0
    righe = [calcolo(prezzo, anticipo, n, tan, istr, inc, bollo, balloon, prov) for n in durate]
    auto = _nome(g) if g else None
    m = righe[len(righe) // 2]
    frase = (f"{auto + ': ' if auto else ''}prezzo {_eur(prezzo)}, anticipo {_eur(anticipo)}"
             + (f", maxi-rata finale {_eur(balloon)}" if balloon else "") + ". "
             + "; ".join(f"{r['durata']} mesi {_eur(r['rata'])} al mese (TAEG {r['taeg']:.2f}%)" for r in righe) + "."
             + (f" Con {m['durata']} mesi la tua provvigione è circa {_eur(m['provvigione'])}." if prov else ""))
    if stimato:
        frase += " Attenzione: TAN 8,9% e spese sono d'esempio, nelle Impostazioni non ci sono le condizioni della tua finanziaria."
    return {"auto": auto, "prezzo": prezzo, "tan": tan, "spese_istruttoria": istr, "spese_incasso": inc,
            "imposta_bollo": bollo, "condizioni_esempio": stimato, "durate": righe, "frase": frase,
            "nota": "Per il titolare. Al cliente: sempre rata con TAN, TAEG, importo totale dovuto e «salvo approvazione "
                    "della finanziaria»; il contratto e il SECCI li dà la finanziaria.",
            "schermo": {"titolo": "Finanziamento" + (f": {auto}" if auto else ""), "grande": m["rata"], "sotto": f"al mese, {m['durata']} mesi",
                        "tabella": {"colonne": ["Mesi", "Rata", "TAEG", "Totale dovuto"] + (["Provvigione"] if prov else []),
                                    "righe": [[r["durata"], r["rata"], f"{r['taeg']:.2f}%", r["dovuto"]] +
                                              ([r["provvigione"]] if prov else []) for r in righe]}}}


# ------------------------------------------------------------------ prezzo minimo
def prezzo_minimo(conn, user: dict, a: dict) -> dict:
    from .studio_stock import spese_auto
    did = user["id"]
    s = spese_auto(conn, user, a)
    if s.get("costo_totale") is None:
        raise D.Errore(f"della {s['auto']} manca il prezzo d'acquisto: dimmelo e lo segno")
    marg = _f(a.get("margine_minimo"), None)
    if marg is None:
        pct = _f(a.get("margine_pct"), None)
        marg = round(s["costo_totale"] * pct / 100) if pct else 1500.0
    # regime del margine: l'IVA si paga sul margine (22/122): per tenere `marg` netto serve un margine lordo più alto
    lordo = round(marg * 122 / 100)
    minimo = int(-(-(s["costo_totale"] + lordo) // 50) * 50)
    prezzo = float(s.get("prezzo") or 0)
    frase = (f"La {s['auto']} ti costa {_eur(s['costo_totale'])} (comprata {_eur(s['acquisto'])}"
             + (f" + spese {_eur(s['spese_totali'])}" if s["spese_totali"] else "") + f"). Per tenerti {_eur(marg)} "
             f"netti puoi scendere fino a {_eur(minimo)}" + (f": oggi è a {_eur(prezzo)}, hai {_eur(prezzo - minimo)} di trattativa."
                                                              if prezzo else "."))
    return {"auto": s["auto"], "costo_totale": s["costo_totale"], "margine_netto_voluto": marg, "prezzo_minimo": minimo,
            "prezzo_attuale": prezzo or None, "spazio_trattativa": round(prezzo - minimo) if prezzo else None,
            "frase": frase, "nota": "Regime del margine: IVA 22/122 sul margine. Con fattura a IVA esposta il conto cambia."}


# ------------------------------------------------------------------ passaggio e bollo
def bollo(kw: float, euro: str | int | None, anni: int | None = None) -> dict:
    e = "euro" + (str(euro).lower().replace("euro", "").strip() or "6") if euro not in (None, "") else "euro6"
    if e not in BOLLO_KW:
        e = "euro6" if e[-1:].isdigit() and int(e[-1]) >= 4 else "euro4"
    fino, oltre = BOLLO_KW[e]
    base = min(kw, 100) * fino + max(0, kw - 100) * oltre
    sup = 0.0
    if kw > SUPERBOLLO_KW and (anni is None or anni < 20):
        rid = 1 if anni is None or anni < 5 else 0.6 if anni < 10 else 0.3 if anni < 15 else 0.15
        sup = (kw - SUPERBOLLO_KW) * SUPERBOLLO_EURO_KW * rid
    return {"classe": e.replace("euro", "Euro "), "bollo": round(base, 2), "superbollo": round(sup, 2) or None,
            "totale": round(base + sup, 2),
            "nota": "Tariffe base nazionali: alcune regioni maggiorano (fino al 10%) o hanno esenzioni (es. ibride, "
                    "elettriche, auto storiche). Verifica sul sito della regione o dell'ACI."}


def costi_cliente(conn, user: dict, a: dict) -> dict:
    from .gestionale_pratica import promemoria_passaggio
    g = _auto(conn, user["id"], a)
    kw = _f(a.get("kw")) or (float(g["potenza_kw"]) if g and g.get("potenza_kw") else None)
    if not kw:
        raise D.Errore("mi servono i kW dell'auto (sono sul libretto, campo P.2)")
    anno = int(a.get("anno") or (g or {}).get("anno") or 0) or None
    eta = (date.today().year - anno) if anno else None
    p = promemoria_passaggio(kw, a.get("maggiorazione_provincia_pct"))
    b = bollo(kw, a.get("euro") or (g or {}).get("euro"), eta)
    auto = _nome(g) if g else f"auto da {int(kw)} kW"
    frase = (f"{auto}: passaggio circa {_eur(p['totale'])} (IPT {_eur(p['ipt']['importo'])} + {_eur(p['totale_fissi'])} fissi, "
             f"più l'eventuale agenzia); bollo circa {_eur(b['totale'])} l'anno ({b['classe']}"
             + (f", compreso superbollo {_eur(b['superbollo'])}" if b["superbollo"] else "") + ").")
    return {"auto": auto, "kw": kw, "passaggio": p, "bollo": b, "frase": frase}


# ------------------------------------------------------------------ PDF
def _pdf(titolo: str, blocchi: list, firme: tuple = ("Il venditore", "L'acquirente")) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    ss = getSampleStyleSheet()
    H1 = ParagraphStyle("h1", parent=ss["Heading1"], fontSize=15, leading=19, alignment=1, spaceAfter=6)
    H2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=10.5, leading=13, spaceBefore=8, spaceAfter=3,
                        textColor=colors.HexColor("#c41e2a"))
    N = ParagraphStyle("n", parent=ss["BodyText"], fontSize=9.5, leading=12.5)
    S = ParagraphStyle("s", parent=N, fontSize=7.8, leading=10, textColor=colors.HexColor("#555555"))
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=18 * mm, title=titolo, creator="Skovo Studio")
    larg = A4[0] - 36 * mm
    st = [Paragraph(escape(titolo), H1)]
    for b in blocchi:
        if b[0] == "h":
            st.append(Paragraph(escape(b[1]), H2))
        elif b[0] == "p":
            st.append(Paragraph(b[1], N))
        elif b[0] == "s":
            st.append(Paragraph(b[1], S))
        elif b[0] == "t":
            righe = [[Paragraph(escape(str(c)), N) for c in r] for r in b[1]]
            t = Table(righe, colWidths=[larg * 0.62, larg * 0.38])
            stile = [("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d5d8de")),
                     ("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (1, -1), "RIGHT")]
            if len(b) > 2 and b[2]:
                stile.append(("BACKGROUND", (0, len(righe) - 1), (-1, len(righe) - 1), colors.HexColor("#f6f7f9")))
            t.setStyle(TableStyle(stile))
            st.append(t)
        st.append(Spacer(1, 3 * mm))
    if firme:
        st.append(Spacer(1, 10 * mm))
        f = Table([[Paragraph(x + "<br/><br/>____________________________", N) for x in firme]],
                  colWidths=[larg / len(firme)] * len(firme))
        st.append(f)
    doc.build(st)
    return out.getvalue()


def _salva_pdf(conn, did: int, auto_id: int, tipo: str, nome: str, dati: bytes) -> str:
    from . import gestionale_pratica as GP
    p = GP._pratica(conn, did, auto_id, crea=True)
    i = GP.salva_documento(conn, did, p["id"], tipo, nome, "application/pdf", dati)
    return f"/api/gestionale/pratica/documento/{i}?inline=1"


def _salone_testo(conn, did: int) -> str:
    from .gestionale_pratica import salone_fiscale
    s = salone_fiscale(conn, did) or {}
    pezzi = [s.get("ragione_sociale"), s.get("indirizzo"), " ".join(x for x in (s.get("cap"), s.get("comune"),
             f"({s['provincia']})" if s.get("provincia") else None) if x), f"P.IVA {s['piva']}" if s.get("piva") else None]
    return " · ".join(escape(str(x)) for x in pezzi if x)


def proposta_acquisto(conn, user: dict, a: dict) -> dict:
    did = user["id"]
    g = _auto(conn, did, a)
    if not g:
        raise D.Errore("per quale auto? dimmi marca e modello")
    prezzo = _f(a.get("prezzo")) or float(g.get("prezzo") or 0)
    if not prezzo:
        raise D.Errore("che prezzo metto?")
    voci = [("Prezzo dell'auto", prezzo)]
    for k, nome in (("passaggio", "Passaggio di proprietà"), ("preparazione", "Preparazione e tagliando"),
                    ("garanzia", "Garanzia estesa"), ("trasporto", "Trasporto"), ("altro", a.get("altro_descrizione") or "Altro")):
        v = _f(a.get(k))
        if v:
            voci.append((nome, v))
    permuta = _f(a.get("permuta_valore"))
    totale = sum(v for _, v in voci) - (permuta or 0)
    caparra = _f(a.get("caparra"))
    cliente = escape(str(a.get("cliente") or "____________________________"))
    oggi = date.today().strftime("%d/%m/%Y")
    righe = [[n, _eur(v)] for n, v in voci]
    if permuta:
        righe.append([f"Meno: permuta {a.get('permuta_auto') or ''}".strip(), "- " + _eur(permuta)])
    righe.append(["Totale da pagare", _eur(totale)])
    desc = escape(_nome(g)) + (f", anno {g['anno']}" if g.get("anno") else "") + \
        (f", {int(g['km']):,} km".replace(",", ".") if g.get("km") else "") + (f", targa {escape(g['targa'])}" if g.get("targa") else "")
    blocchi = [("s", _salone_testo(conn, did) + f" · {oggi}"), ("h", "Cliente"), ("p", cliente),
               ("h", "Auto"), ("p", desc), ("h", "Prezzo e voci"), ("t", righe, True)]
    if caparra:
        tipo = a.get("tipo_caparra") or "confirmatoria"
        blocchi += [("h", "Caparra"), ("p", f"Il cliente versa oggi {_eur(caparra)} a titolo di caparra {escape(tipo)} "
                    f"(art. {'1385' if tipo == 'confirmatoria' else '1386'} c.c.), da scalare dal totale. Restano da pagare "
                    f"{_eur(totale - caparra)}.")]
    if a.get("finanziamento"):
        try:
            f = calcola_finanziamento(conn, user, {"id": g["id"], "prezzo": totale, "anticipo": a.get("anticipo"),
                                                   "durata": a.get("durata") or 60})
            r = f["durate"][0]
            blocchi += [("h", "Esempio di finanziamento"),
                        ("p", f"Anticipo {_eur(r['anticipo'])}, credito {_eur(r['credito'])}, {r['durata']} rate da "
                              f"{_eur(r['rata'])}, TAN {r['tan']:.2f}%, TAEG {r['taeg']:.2f}%, importo totale dovuto "
                              f"{_eur(r['dovuto'])}, costo totale del credito {_eur(r['costo_credito'])}."),
                        ("s", "Salvo approvazione della finanziaria. Il salone non è il finanziatore: le informazioni "
                              "europee di base (SECCI) e il contratto li consegna la finanziaria. Prendere in prestito "
                              "denaro costa denaro.")]
        except D.Errore as e:
            log.info("STUDIO proposta senza finanziamento: %s", e)
    consegna = a.get("consegna") or "entro 7 giorni lavorativi dal saldo e dal passaggio di proprietà"
    blocchi += [("h", "Condizioni"),
                ("p", f"Consegna: {escape(consegna)}. Garanzia legale di conformità secondo il Codice del Consumo per "
                      "l'acquirente consumatore (sull'usato riducibile per accordo scritto fino a 12 mesi). Pagamento del "
                      f"saldo alla consegna con bonifico o assegno circolare; contanti solo sotto {_eur(LIMITE_CONTANTI)} "
                      "in totale. La proposta vale 7 giorni."),
                ("s", "Modello di proposta preparato da Skovo Studio: il salone ne verifica il contenuto con il proprio "
                      "consulente. Importi di passaggio e spese indicativi.")]
    pdf = _pdf("Proposta d'acquisto", blocchi)
    url = _salva_pdf(conn, did, g["id"], "proposta", f"Proposta {_nome(g)} {oggi}.pdf".replace("/", "-"), pdf)
    return {"auto": _nome(g), "totale": round(totale, 2), "caparra": caparra, "documento": url,
            "frase": f"Proposta d'acquisto pronta per la {_nome(g)}: totale {_eur(totale)}"
                     + (f", caparra {_eur(caparra)}" if caparra else "") + ".",
            "vai": {"url": url, "testo": "Apri la proposta (PDF)"}}


def lettera_consegna(conn, user: dict, a: dict) -> dict:
    did = user["id"]
    g = _auto(conn, did, a)
    if not g:
        raise D.Errore("per quale auto?")
    oggi = date.today().strftime("%d/%m/%Y")
    righe = [["Chiavi consegnate", str(a.get("chiavi") or "2")], ["Km alla consegna", str(a.get("km") or g.get("km") or "")],
             ["Livello carburante", str(a.get("carburante") or "")],
             ["Documento unico / libretto", "sì" if a.get("libretto", True) else "da consegnare"],
             ["Libretto tagliandi", "sì" if a.get("tagliandi") else "no"],
             ["Accessori", str(a.get("accessori") or "—")], ["Note e danni visibili", str(a.get("note") or "nessuno")]]
    blocchi = [("s", _salone_testo(conn, did) + f" · {oggi}"), ("h", "Auto"),
               ("p", escape(_nome(g)) + (f", targa {escape(g['targa'])}" if g.get("targa") else "")),
               ("h", "Cliente"), ("p", escape(str(a.get("cliente") or "____________________________"))),
               ("h", "Consegna"), ("t", righe),
               ("p", "Il cliente dichiara di ricevere l'auto nelle condizioni descritte, dopo averla vista e provata.")]
    pdf = _pdf("Verbale di consegna", blocchi)
    url = _salva_pdf(conn, did, g["id"], "consegna", f"Consegna {_nome(g)} {oggi}.pdf".replace("/", "-"), pdf)
    return {"auto": _nome(g), "documento": url, "frase": f"Verbale di consegna pronto per la {_nome(g)}.",
            "vai": {"url": url, "testo": "Apri il verbale (PDF)"}}


# ------------------------------------------------------------------ documenti di vendita
def documenti_vendita(conn, user: dict, a: dict) -> dict:
    azienda = str(a.get("cliente") or "").lower() in ("azienda", "partita iva", "società", "ditta") or bool(a.get("azienda"))
    serve = (["Visura camerale recente e documento del legale rappresentante", "Partita IVA, codice SDI o PEC per la fattura"]
             if azienda else ["Documento d'identità valido", "Codice fiscale (tessera sanitaria)"])
    serve += ["Proposta d'acquisto o contratto firmato", "Atto di vendita con firma autenticata (agenzia, STA, comune)",
              "Polizza RC auto attiva dal giorno del ritiro"]
    if a.get("finanziamento"):
        serve += ["Per la finanziaria: documento, codice fiscale, ultime 2 buste paga o dichiarazione dei redditi, IBAN"]
    if a.get("permuta"):
        serve += ["Permuta: documento unico/libretto, certificato di proprietà se cartaceo, chiavi, documento del "
                  "proprietario; controllare fermi e ipoteche al PRA prima di ritirarla"]
    serve += ["Fattura: regime del margine se l'auto è stata comprata da privato, IVA esposta se comprata con IVA"]
    out = {"servono": serve}
    totale_contanti = _f(a.get("contanti"))
    if totale_contanti is not None:
        ok = totale_contanti < LIMITE_CONTANTI
        out["contanti"] = {"importo": totale_contanti, "ok": ok,
                           "frase": (f"{_eur(totale_contanti)} in contanti va bene (sotto {_eur(LIMITE_CONTANTI)})." if ok else
                                     f"No: {_eur(totale_contanti)} in contanti supera il limite. In contanti massimo "
                                     f"{_eur(LIMITE_CONTANTI - 0.01)} in tutto, anche a rate; il resto con bonifico o "
                                     "assegno circolare. Non spezzare l'importo per stare sotto il limite.")}
    out["frase"] = "Per vendere servono: " + "; ".join(serve[:5]) + "." + \
        (" " + out["contanti"]["frase"] if "contanti" in out else "")
    return out


# ================================================================== registro di studio_moduli
_S, _I, _N, _B = "string", "integer", "number", "boolean"
_AUTO = {"id": {"type": _I, "description": "id dell'auto dello stock"},
         "testo": {"type": _S, "description": "marca/modello/targa se non sai l'id"}}
STRUMENTI = [
    ("calcola_finanziamento", "Calcola rata, TAEG, totale dovuto e provvigione di un finanziamento (per un'auto dello stock "
     "o un importo), con più durate a confronto e maxi-rata finale. Usa le condizioni della finanziaria del salone "
     "(Impostazioni), o quelle dette.",
     {**_AUTO, "prezzo": {"type": _N}, "anticipo": {"type": _N}, "durata": {"type": _I},
      "durate": {"type": "array", "items": {"type": _I}}, "tan": {"type": _N}, "spese_istruttoria": {"type": _N},
      "spese_incasso": {"type": _N}, "imposta_bollo": {"type": _N}, "maxi_rata": {"type": _N},
      "maxi_rata_pct": {"type": _N, "description": "maxi-rata finale in % del credito"},
      "provvigione_pct": {"type": _N, "description": "provvigione del salone in % del credito"}}, [], False),
    ("prezzo_minimo", "Fin dove posso scendere su un'auto: costo (comprata a + spese) più il margine netto che voglio tenere.",
     {**_AUTO, "margine_minimo": {"type": _N, "description": "euro netti da tenere (predefinito 1.500)"},
      "margine_pct": {"type": _N}}, [], False),
    ("costi_cliente", "Costo del passaggio di proprietà e del bollo annuo di un'auto (dello stock o dai kW).",
     {**_AUTO, "kw": {"type": _N}, "euro": {"type": _S, "description": "classe Euro (es. 6)"}, "anno": {"type": _I},
      "maggiorazione_provincia_pct": {"type": _N}}, [], False),
    ("proposta_acquisto", "Prepara il PDF della proposta d'acquisto / preventivo di vendita di un'auto: prezzo, voci (passaggio, "
     "preparazione, garanzia, trasporto), permuta scalata, caparra e, se chiesto, l'esempio di finanziamento. Lo salva nei "
     "documenti dell'auto.",
     {**_AUTO, "cliente": {"type": _S}, "prezzo": {"type": _N}, "passaggio": {"type": _N}, "preparazione": {"type": _N},
      "garanzia": {"type": _N}, "trasporto": {"type": _N}, "altro": {"type": _N}, "altro_descrizione": {"type": _S},
      "permuta_valore": {"type": _N}, "permuta_auto": {"type": _S}, "caparra": {"type": _N},
      "tipo_caparra": {"type": _S, "enum": ["confirmatoria", "penitenziale"]}, "finanziamento": {"type": _B},
      "anticipo": {"type": _N}, "durata": {"type": _I}, "consegna": {"type": _S}}, [], False),
    ("documenti_vendita", "Cosa serve per vendere un'auto (privato o azienda, con finanziamento o permuta) e se un pagamento "
     "in contanti è sotto il limite di legge.",
     {"azienda": {"type": _B}, "finanziamento": {"type": _B}, "permuta": {"type": _B},
      "contanti": {"type": _N, "description": "totale che il cliente vuole pagare in contanti"}}, [], False),
    ("lettera_consegna", "Prepara il PDF del verbale di consegna di un'auto venduta (chiavi, km, carburante, documenti, "
     "accessori, danni) da far firmare al ritiro.",
     {**_AUTO, "cliente": {"type": _S}, "chiavi": {"type": _I}, "km": {"type": _I}, "carburante": {"type": _S},
      "tagliandi": {"type": _B}, "accessori": {"type": _S}, "note": {"type": _S}}, [], False),
]
GESTORI = {"calcola_finanziamento": calcola_finanziamento, "prezzo_minimo": prezzo_minimo, "costi_cliente": costi_cliente,
           "proposta_acquisto": proposta_acquisto, "documenti_vendita": documenti_vendita,
           "lettera_consegna": lettera_consegna}
USA_AUTO = {"calcola_finanziamento", "prezzo_minimo", "costi_cliente", "proposta_acquisto", "lettera_consegna"}
SEZIONE = {"proposta_acquisto": "stock", "lettera_consegna": "stock"}
PROMPT = ("Pratiche di vendita: rate e TAEG con calcola_finanziamento (mai calcolati a mente), fin dove scendere con "
          "prezzo_minimo, passaggio e bollo con costi_cliente, proposta d'acquisto e verbale di consegna in PDF con "
          "proposta_acquisto e lettera_consegna, cosa serve per vendere e limite dei contanti con documenti_vendita. "
          "Al cliente una rata si dice sempre con TAN, TAEG e «salvo approvazione della finanziaria».")
