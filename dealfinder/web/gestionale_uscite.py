"""Gestionale Skovo v1 (26/11): le parti SENZA database né rete, provate una per una in tests/test_gestionale.py.

- prezzo_giusto(): consiglio "prezzo alto / in linea / basso" dalla valutazione esistente (pricing/valore_base:
  commercianti freschi e auto vendute della zona, stessi confronti e stesse correzioni di anno e km). Il prezzo di
  mercato è la MEDIANA dei prezzi chiesti dai commercianti per auto simili (o, se mancano, delle vendute): mai un
  numero più alto di quello, mai un numero quando i confronti non bastano ("non gonfiare i prezzi").
- esporta_csv() / esporta_xml(): lo stock in un formato standard, per il caricamento a mano e per le integrazioni.
- feed_google(): feed dei vehicle ads di Google Merchant Center (XML RSS 2.0, spazio dei nomi g:). Campi letti
  dalla specifica di Google il 26/11/2026 (support.google.com/merchants/answer/11192663): id, image_link, price,
  condition, brand, model, year, mileage ("43000 KM"), color, vehicle_fulfillment, google_product_category
  obbligatori; link_template e store_code obbligatori per le auto in salone; VIN, trim, engine, vehicle_option,
  additional_image_link (al massimo 10), description, title facoltativi.
- testo_modello(): titolo e descrizione senza AI (quando l'AI non c'è o non risponde).
- pagina_salone() / pagina_auto(): la versione compatta di una pagina del mini-sito (12/12: il sito pubblico /salone/<slug> ora è sito_salone.py, costruito dallo stock e da Studio).

Qui dentro non entrano MAI targa, email o telefoni del commerciante, tranne il telefono che il salone ha scritto
apposta per i clienti (solo nelle pagine del mini-sito).
"""
from __future__ import annotations

import csv
import io
import re
import xml.etree.ElementTree as ET
from html import escape as esc

STATI = ("bozza", "in_vendita", "venduta")
CARBURANTI = ("benzina", "diesel", "gpl", "metano", "ibrida", "elettrica")
CAMBI = ("manuale", "automatico")
CARBURANTE_IT = {"benzina": "Benzina", "diesel": "Diesel", "gpl": "GPL", "metano": "Metano", "ibrida": "Ibrida",
                 "elettrica": "Elettrica"}
# engine dei vehicle ads di Google (valori ammessi dalla specifica)
ENGINE_GOOGLE = {"benzina": "gasoline", "diesel": "diesel", "gpl": "lpg", "metano": "methane", "ibrida": "hybrid",
                 "elettrica": "electric"}
CATEGORIA_GOOGLE = "916"           # Vehicles & Parts > Vehicles > Motor Vehicles > Cars, Trucks & Vans
FOTO_EXTRA_GOOGLE = 10
SOGLIA_PREZZO = 0.05               # oltre ±5% dal mercato il prezzo è "alto" o "basso"
FERMA_GIORNI = (30, 60)            # avviso dopo 30 e dopo 60 giorni in stock
KW_PER_CV = 0.7355


# ------------------------------------------------------------------ piccoli aiuti
def euro(n) -> str:
    return f"{int(n):,}".replace(",", ".") + " €"


def migliaia(n) -> str:
    return f"{int(n):,}".replace(",", ".")


def cv(kw) -> int | None:
    return round(int(kw) / KW_PER_CV) if kw else None


def nome_auto(a: dict) -> str:
    return " ".join(str(x).strip() for x in (a.get("marca"), a.get("modello"), a.get("versione")) if x and str(x).strip())


def titolo(a: dict) -> str:
    """Titolo dell'annuncio: quello scritto (AI o commerciante), altrimenti marca modello versione anno."""
    t = str(a.get("titolo_annuncio") or "").strip()
    return t or " ".join(x for x in (nome_auto(a), str(a.get("anno") or "")) if x)[:120]


def descrizione(a: dict) -> str:
    return str(a.get("testo_annuncio") or a.get("descrizione") or "").strip()


def dotazioni(a: dict) -> list[str]:
    d = a.get("dotazioni") or []
    if isinstance(d, str):
        import json
        try:
            d = json.loads(d)
        except ValueError:
            d = [x for x in re.split(r"[\n;,]", d)]
    return [str(x).strip()[:120] for x in d if str(x).strip()][:80]


_XML_NO = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")


def _x(v) -> str:
    """Testo ammesso in un file XML (senza caratteri di controllo)."""
    return _XML_NO.sub("", str(v if v is not None else ""))


# ------------------------------------------------------------------ 2. prezzo giusto
def riga_valutazione(a: dict) -> dict | None:
    """L'auto del commerciante nella forma dei confronti (marca, modello, alimentazione e cambio normalizzati come gli
    annunci raccolti). None se mancano i dati per confrontarla: marca, modello, alimentazione, anno, km."""
    from ..core.normalize import canon_make, canon_model, norm_fuel, norm_gearbox, slug
    make = canon_make(slug(a.get("marca")))
    model = canon_model(make, slug(a.get("modello")))
    fuel = norm_fuel(a.get("carburante")) if a.get("carburante") else None
    if not (make and model and fuel) or not a.get("anno") or a.get("km") is None:
        return None
    return {"make": make, "model": model, "fuel": fuel, "year": int(a["anno"]), "mileage_km": int(a["km"]),
            "power_kw": float(a["potenza_kw"]) if a.get("potenza_kw") else None,
            "gearbox": norm_gearbox(a.get("cambio")) if a.get("cambio") else None,
            "price_eur": float(a["prezzo"]) if a.get("prezzo") else None}


def _senza(motivo: str, testo: str) -> dict:
    return {"consiglio": "dati_insufficienti", "mercato": None, "confronti": 0, "fonte": None, "vendute": None,
            "n_vendute": 0, "differenza": None, "pct": None, "motivo": motivo, "testo": testo}


def prezzo_giusto(a: dict, base: dict | None, vb=None, oggi=None) -> dict:
    """Consiglio sul prezzo di `a` (riga di gestionale_auto) dalle basi del suo gruppo (valore_base.carica: "D"
    commercianti freschi, "V" vendute). {"consiglio": alto | in_linea | basso | dati_insufficienti, "mercato",
    "confronti", "fonte" (commercianti | vendute), "vendute", "n_vendute", "differenza", "pct", "testo"}.
    Non scrive nulla e non chiama nessuna AI."""
    from ..pricing import valore_base as VB
    t = riga_valutazione(a)
    if t is None:
        return _senza("dati_auto_incompleti",
                      "Per il prezzo di mercato servono marca, modello, alimentazione, anno e km.")
    if vb is None:
        from .. import regole as RG
        vb = RG.regole().valore_base
    base = base or {}
    mio = str(a.get("origine_url") or "").strip()            # l'annuncio dell'auto stessa non fa da confronto
    D = [c for c in (base.get("D") or []) if not mio or str(c.get("url") or "") != mio]
    V = [c for c in (base.get("V") or []) if not mio or str(c.get("url") or "") != mio]
    sp = VB.stima_prudente(D, V, t, vb, oggi=oggi)
    pr = sp.get("prudenza") or {}
    d, v = pr.get("D"), pr.get("V")
    if d:
        mercato, n, fonte = d, sp.get("n_D") or 0, "commercianti"
    elif v:
        mercato, n, fonte = v, sp.get("n_V") or 0, "vendute"
    else:
        return _senza("pochi_confronti", "Pochi confronti affidabili per questa auto: nessun consiglio "
                                         "(non inventiamo un prezzo).")
    mercato = int(mercato) // 50 * 50                         # arrotondato sempre in giù: mai sopra la mediana
    out = {"mercato": mercato, "confronti": int(n), "fonte": fonte, "vendute": int(v) // 50 * 50 if v else None,
           "n_vendute": int(sp.get("n_V") or 0), "regola": VB.REGOLA, "motivo": None}
    dove = "chiesto dai commercianti per auto simili" if fonte == "commercianti" else "delle auto simili vendute"
    if not t["price_eur"]:
        out.update(consiglio="senza_prezzo", differenza=None, pct=None,
                   testo=f"Prezzo di mercato {euro(mercato)} ({dove}, {n} confronti). Metti il prezzo per il consiglio.")
        return out
    diff = int(round(t["price_eur"] - mercato))
    pct = round(diff / mercato * 100, 1) if mercato else 0.0
    if diff > mercato * SOGLIA_PREZZO:
        cons, frase = "alto", f"Prezzo alto: {euro(diff)} sopra il mercato"
    elif diff < -mercato * SOGLIA_PREZZO:
        cons, frase = "basso", f"Prezzo basso: {euro(-diff)} sotto il mercato"
    else:
        cons, frase = "in_linea", "Prezzo in linea con il mercato"
    out.update(consiglio=cons, differenza=diff, pct=pct,
               testo=f"{frase}. Mercato {euro(mercato)} ({dove}, {n} confronti).")
    return out


def avviso_ferma(giorni) -> dict | None:
    """Auto ferma: avviso dopo 30 e dopo 60 giorni in stock."""
    try:
        g = int(giorni)
    except (TypeError, ValueError):
        return None
    if g >= FERMA_GIORNI[1]:
        return {"livello": 60, "testo": f"Ferma da {g} giorni: proponila alla rete Skovo"}
    if g >= FERMA_GIORNI[0]:
        return {"livello": 30, "testo": f"In stock da {g} giorni: valuta di proporla alla rete Skovo"}
    return None


# ------------------------------------------------------------------ 4. annuncio pronto
def testo_modello(a: dict) -> dict:
    """Titolo e descrizione scritti da un modello fisso, con i soli dati della scheda."""
    riga = [f"{migliaia(a['km'])} km" if a.get("km") is not None else None,
            CARBURANTE_IT.get(str(a.get("carburante") or ""), a.get("carburante")),
            f"cambio {a['cambio']}" if a.get("cambio") else None,
            f"{a['potenza_kw']} kW ({cv(a['potenza_kw'])} CV)" if a.get("potenza_kw") else None,
            f"colore {a['colore']}" if a.get("colore") else None]
    righe = [f"{nome_auto(a)}" + (f", anno {a['anno']}." if a.get("anno") else "."),
             ", ".join(str(x) for x in riga if x) + "." if any(riga) else ""]
    dot = dotazioni(a)
    if dot:
        righe.append("Dotazioni: " + ", ".join(dot[:25]) + ".")
    nota = str(a.get("descrizione") or "").strip()
    if nota:
        righe.append(nota)
    righe.append("Visibile in salone su appuntamento. Contattaci per informazioni e per una prova.")
    return {"titolo": " ".join(x for x in (nome_auto(a), str(a.get("anno") or "")) if x)[:70],
            "descrizione": "\n".join(r for r in righe if r), "scritto_da": "modello"}


SISTEMA_ANNUNCIO = """Scrivi annunci di auto usate per un salone italiano, da pubblicare su AutoScout24, Subito e \
Automobile.it. Usa SOLO i dati forniti: non inventare optional, tagliandi, proprietari, garanzie o condizioni che non \
ci sono. Niente telefoni, email, link, prezzi o rate nel testo. Niente maiuscole urlate, niente emoji, niente \
superlativi vuoti. Italiano semplice e corretto.
Rispondi SOLO con JSON:
{"titolo": str (massimo 70 caratteri: marca, modello, versione, un dato che conta),
 "descrizione": str (6-10 righe brevi: dati principali, dotazioni raggruppate, note del salone, invito a venire a \
vederla)}"""


def dati_per_ai(a: dict) -> dict:
    """I soli dati dell'auto che vanno all'AI: niente targa, telaio, prezzo o dati del salone."""
    d = {"marca": a.get("marca"), "modello": a.get("modello"), "versione": a.get("versione"), "anno": a.get("anno"),
         "km": a.get("km"), "alimentazione": a.get("carburante"), "cambio": a.get("cambio"),
         "potenza_kw": a.get("potenza_kw"), "potenza_cv": cv(a.get("potenza_kw")), "colore": a.get("colore"),
         "dotazioni": dotazioni(a)[:40], "note_del_salone": str(a.get("descrizione") or "")[:1500]}
    return {k: v for k, v in d.items() if v not in (None, "", [])}


# ------------------------------------------------------------------ 4. esportazioni
COLONNE_CSV = ("id", "stato", "marca", "modello", "versione", "anno", "km", "carburante", "cambio", "potenza_kw",
               "potenza_cv", "prezzo", "colore", "titolo", "descrizione", "dotazioni", "foto", "link", "in_stock_dal")
COLONNE_RISERVATE = ("targa", "telaio")


def _valori(a: dict, base: str, slug: str | None) -> dict:
    return {"id": a.get("id"), "stato": a.get("stato"), "marca": a.get("marca"), "modello": a.get("modello"),
            "versione": a.get("versione"), "anno": a.get("anno"), "km": a.get("km"), "carburante": a.get("carburante"),
            "cambio": a.get("cambio"), "potenza_kw": a.get("potenza_kw"), "potenza_cv": cv(a.get("potenza_kw")),
            "prezzo": a.get("prezzo"), "colore": a.get("colore"), "titolo": titolo(a), "descrizione": descrizione(a),
            "dotazioni": dotazioni(a), "foto": [base + u for u in (a.get("foto") or [])],
            "link": link_auto(base, slug, a.get("id")) if slug else "",
            "in_stock_dal": str(a.get("in_stock_dal") or "")[:10], "targa": a.get("targa"), "telaio": a.get("telaio")}


def link_auto(base: str, slug: str, auto_id) -> str:
    return f"{base}/salone/{slug}/auto/{auto_id}"


def _cella(v):
    """Un testo che comincia con = + - @ in Excel diventa una formula: si scrive con un apostrofo davanti."""
    if v is None:
        return ""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v
    return v


def esporta_csv(auto: list, base: str = "", slug: str | None = None, riservati: bool = False) -> str:
    """CSV dello stock: separatore ';', UTF-8 con BOM (si apre con Excel), una riga per auto; dotazioni e foto
    separate da ' | '. Targa e telaio solo se `riservati` (file del commerciante, mai pubblico)."""
    colonne = COLONNE_CSV + (COLONNE_RISERVATE if riservati else ())
    out = io.StringIO()
    w = csv.writer(out, delimiter=";", quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    w.writerow(colonne)
    for a in auto:
        v = _valori(a, base, slug)
        w.writerow([_cella(" | ".join(v[c]) if isinstance(v[c], list) else v[c]) for c in colonne])
    return "﻿" + out.getvalue()


def esporta_xml(auto: list, salone: dict | None = None, base: str = "", riservati: bool = False,
                generato: str = "") -> str:
    """XML generico dello stock: <stock><auto id=…><marca>…</marca>…<dotazioni><dotazione/></dotazioni>
    <foto><url posizione=…/></foto></auto></stock>."""
    salone = salone or {}
    radice = ET.Element("stock", {"versione": "1", "generato": _x(generato), "salone": _x(salone.get("nome") or "")})
    colonne = COLONNE_CSV + (COLONNE_RISERVATE if riservati else ())
    for a in auto:
        v = _valori(a, base, salone.get("slug"))
        el = ET.SubElement(radice, "auto", {"id": _x(v["id"]), "stato": _x(v["stato"])})
        for c in colonne:
            if c in ("id", "stato"):
                continue
            if c == "dotazioni":
                g = ET.SubElement(el, "dotazioni")
                for x in v[c]:
                    ET.SubElement(g, "dotazione").text = _x(x)
            elif c == "foto":
                g = ET.SubElement(el, "foto")
                for i, u in enumerate(v[c], start=1):
                    ET.SubElement(g, "url", {"posizione": str(i)}).text = _x(u)
            elif v[c] not in (None, ""):
                ET.SubElement(el, c).text = _x(v[c])
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(radice, encoding="unicode")


# ------------------------------------------------------------------ 5. feed Google (vehicle ads)
G_NS = "http://base.google.com/ns/1.0"


def mancanti_google(a: dict, salone: dict | None = None) -> list[str]:
    """Cosa manca all'auto per i vehicle ads di Google (nomi in italiano, per la schermata del commerciante)."""
    m = [nome for campo, nome in (("prezzo", "prezzo"), ("anno", "anno"), ("colore", "colore")) if not a.get(campo)]
    if a.get("km") is None:
        m.append("km")
    if not a.get("foto"):
        m.append("foto")
    if salone is not None and not str(salone.get("codice_negozio") or "").strip():
        m.append("codice negozio Google")
    return m


def nel_feed(a: dict) -> bool:
    """Nel feed entrano solo le auto in vendita con quello che Google chiede sempre: prezzo, almeno una foto, km."""
    return (a.get("stato") == "in_vendita" and bool(a.get("prezzo")) and bool(a.get("foto"))
            and a.get("km") is not None and bool(a.get("marca")) and bool(a.get("modello")))


def feed_google(salone: dict, auto: list, base: str) -> str:
    """Feed XML (RSS 2.0 + g:) per Google Merchant Center, vehicle ads. Una voce per auto in vendita (nel_feed).
    Mai la targa. Il telaio (VIN) solo se il commerciante l'ha scritto."""
    ET.register_namespace("g", G_NS)
    rss = ET.Element("rss", {"version": "2.0"})
    ch = ET.SubElement(rss, "channel")
    slug = salone.get("slug") or ""
    ET.SubElement(ch, "title").text = _x(salone.get("nome") or "Salone")
    ET.SubElement(ch, "link").text = f"{base}/salone/{slug}"
    ET.SubElement(ch, "description").text = _x(f"Auto in vendita da {salone.get('nome') or 'questo salone'}")
    negozio = str(salone.get("codice_negozio") or "").strip()

    def g(parent, nome, valore):
        if valore not in (None, ""):
            ET.SubElement(parent, f"{{{G_NS}}}{nome}").text = _x(valore)

    for a in auto:
        if not nel_feed(a):
            continue
        it = ET.SubElement(ch, "item")
        link = link_auto(base, slug, a["id"])
        g(it, "id", a["id"])
        g(it, "title", titolo(a)[:150])
        g(it, "description", descrizione(a)[:5000] or titolo(a))
        g(it, "link", link)
        if negozio:
            g(it, "link_template", link + "?negozio={store_code}")
            g(it, "store_code", negozio)
        foto = [base + u for u in a.get("foto") or []]
        g(it, "image_link", foto[0])
        for u in foto[1:1 + FOTO_EXTRA_GOOGLE]:
            g(it, "additional_image_link", u)
        g(it, "price", f"{int(a['prezzo'])}.00 EUR")
        g(it, "condition", "used")              # v1: il gestionale è per l'usato (anche le km 0 sono già immatricolate)
        g(it, "brand", a.get("marca"))
        g(it, "model", a.get("modello"))
        g(it, "trim", a.get("versione"))
        g(it, "year", a.get("anno"))
        g(it, "mileage", f"{int(a['km'])} KM")
        g(it, "color", a.get("colore"))
        telaio = re.sub(r"[^A-Za-z0-9]", "", str(a.get("telaio") or "")).upper()
        if len(telaio) == 17:
            g(it, "VIN", telaio)
        g(it, "engine", ENGINE_GOOGLE.get(str(a.get("carburante") or "")))
        g(it, "google_product_category", CATEGORIA_GOOGLE)
        vf = ET.SubElement(it, f"{{{G_NS}}}vehicle_fulfillment")
        g(vf, "option", "in_store")
        g(vf, "store_code", negozio)
        dot = dotazioni(a)
        if dot:
            g(it, "vehicle_option", ", ".join(x.replace(",", " ") for x in dot[:200]))
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(rss, encoding="unicode")


# ------------------------------------------------------------------ 6. mini-sito pubblico
_CSS = """*{box-sizing:border-box}body{margin:0;background:#f4f2ee;color:#22252a;font:16px/1.5 -apple-system,
BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",sans-serif}a{color:inherit}
.w{max-width:1080px;margin:0 auto;padding:0 20px}header{background:#22252a;color:#f4f2ee;padding:28px 0}
header h1{margin:0;font-size:28px;line-height:1.2}header p{margin:6px 0 0;color:#c9c7c1}
.tel{display:inline-block;margin-top:14px;padding:10px 18px;border-radius:999px;background:#f4f2ee;color:#22252a;
font-weight:700;text-decoration:none}main{padding:24px 0 48px}.n{color:#5d6168;margin:0 0 16px}
.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:18px;list-style:none;margin:0;padding:0}
.c{display:block;background:#fff;border-radius:16px;overflow:hidden;text-decoration:none;
box-shadow:0 1px 2px rgba(0,0,0,.05),0 8px 24px -14px rgba(0,0,0,.25)}
.c .f{aspect-ratio:4/3;background:#e3e0d9;display:block;width:100%;object-fit:cover}
.c div{padding:14px 16px 16px}.c h2{margin:0;font-size:17px;line-height:1.3}.c p{margin:4px 0 0;color:#5d6168;font-size:14px}
.c b{display:block;margin-top:10px;font-size:20px}
.d{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:28px}
@media(max-width:800px){.d{grid-template-columns:1fr}}
.ft{display:grid;gap:10px}.ft img{width:100%;border-radius:14px;background:#e3e0d9;display:block}
.s{background:#fff;border-radius:16px;padding:20px}.s h1{margin:0;font-size:24px;line-height:1.25;color:#22252a}
.s .p{font-size:30px;font-weight:700;margin:10px 0}dl{display:grid;grid-template-columns:auto 1fr;gap:6px 16px;margin:16px 0}
dt{color:#5d6168}dd{margin:0;font-weight:600}.t{white-space:pre-line}ul.o{padding-left:18px;columns:2;margin:8px 0}
.rif{color:#5d6168;font-size:13px}footer{padding:24px 0;color:#5d6168;font-size:13px}.back{display:inline-block;margin:0 0 16px}"""


def _testa(titolo_pagina: str, descr: str, salone: dict, canonica: str) -> str:
    robots = "index,follow" if salone.get("indicizzabile") else "noindex,nofollow"
    return (f'<!doctype html><html lang="it"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{esc(titolo_pagina)}</title><meta name="description" content="{esc(descr[:160])}">'
            f'<meta name="robots" content="{robots}"><meta name="googlebot" content="{robots}">'
            f'<link rel="canonical" href="{esc(canonica)}"><style>{_CSS}</style></head><body>')


def _dove(salone: dict) -> str:
    comune = " ".join(str(x) for x in (salone.get("comune"),
                                       f"({salone['provincia']})" if salone.get("provincia") else None) if x)
    return ", ".join(str(x) for x in (salone.get("indirizzo"), comune) if x)


def _intestazione(salone: dict) -> str:
    tel = str(salone.get("telefono") or "").strip()
    tel_h = (f'<a class="tel" href="tel:{esc(re.sub(r"[^0-9+]", "", tel))}">Chiama {esc(tel)}</a>' if tel else "")
    return (f'<header><div class="w"><h1>{esc(salone.get("nome") or "Salone")}</h1>'
            f'<p>{esc(_dove(salone))}</p>{tel_h}</div></header>')


def _piede() -> str:
    return '<footer><div class="w">Pagina creata con il gestionale Skovo.</div></footer></body></html>'


def _dati_breve(a: dict) -> str:
    return " · ".join(str(x) for x in (a.get("anno"), f"{migliaia(a['km'])} km" if a.get("km") is not None else None,
                                       CARBURANTE_IT.get(str(a.get("carburante") or ""), a.get("carburante")),
                                       a.get("cambio")) if x)


def pagina_salone(salone: dict, auto: list, base: str) -> str:
    """Pagina pubblica del salone con le auto in vendita. Niente script: solo HTML e stile."""
    slug = salone.get("slug") or ""
    auto = [a for a in auto if a.get("stato") == "in_vendita"]
    voci = []
    for a in auto:
        foto = (a.get("foto") or [None])[0]
        img = (f'<img class="f" src="{esc(foto)}" alt="{esc(titolo(a))}" loading="lazy" decoding="async">' if foto
               else '<span class="f"></span>')
        prezzo = f"<b>{euro(a['prezzo'])}</b>" if a.get("prezzo") else "<b>Prezzo su richiesta</b>"
        voci.append(f'<li><a class="c" href="/salone/{esc(slug)}/auto/{a["id"]}">{img}<div><h2>{esc(titolo(a))}</h2>'
                    f'<p>{esc(_dati_breve(a))}</p>{prezzo}</div></a></li>')
    nome = salone.get("nome") or "Salone"
    descr = str(salone.get("descrizione") or f"Le auto in vendita da {nome}.")
    return (_testa(f"{nome} · auto in vendita", descr, salone, f"{base}/salone/{slug}") + _intestazione(salone)
            + f'<main><div class="w">'
            + (f'<p class="t">{esc(salone["descrizione"])}</p>' if salone.get("descrizione") else "")
            + f'<p class="n">{len(auto)} auto in vendita</p><ul class="g">{"".join(voci)}</ul></div></main>' + _piede())


def pagina_auto(salone: dict, a: dict, base: str) -> str:
    """Scheda pubblica di un'auto: è la pagina a cui porta il feed Google (il riferimento = id del feed è scritto)."""
    slug = salone.get("slug") or ""
    pigra = 'loading="lazy" '
    foto = "".join(f'<img src="{esc(u)}" alt="{esc(titolo(a))}, foto {i}" {"" if i == 1 else pigra}decoding="async">'
                   for i, u in enumerate(a.get("foto") or [], start=1))
    righe = [("Anno", a.get("anno")), ("Chilometri", f"{migliaia(a['km'])} km" if a.get("km") is not None else None),
             ("Alimentazione", CARBURANTE_IT.get(str(a.get("carburante") or ""), a.get("carburante"))),
             ("Cambio", a.get("cambio")),
             ("Potenza", f"{a['potenza_kw']} kW ({cv(a['potenza_kw'])} CV)" if a.get("potenza_kw") else None),
             ("Colore", a.get("colore"))]
    dl = "".join(f"<dt>{esc(k)}</dt><dd>{esc(str(v))}</dd>" for k, v in righe if v not in (None, ""))
    dot = dotazioni(a)
    tel = str(salone.get("telefono") or "").strip()
    nome = salone.get("nome") or "Salone"
    return (_testa(f"{titolo(a)} · {nome}", descrizione(a) or titolo(a), salone, link_auto(base, slug, a["id"]))
            + _intestazione(salone) + f'<main><div class="w"><a class="back" href="/salone/{esc(slug)}">'
            f'← Tutte le auto di {esc(nome)}</a><div class="d"><div class="ft">{foto}</div><div><section class="s">'
            f'<h1>{esc(titolo(a))}</h1><p class="p">'
            + (euro(a["prezzo"]) if a.get("prezzo") else "Prezzo su richiesta") + f'</p><dl>{dl}</dl>'
            + (f'<p class="t">{esc(descrizione(a))}</p>' if descrizione(a) else "")
            + (f'<h2>Dotazioni</h2><ul class="o">{"".join(f"<li>{esc(x)}</li>" for x in dot)}</ul>' if dot else "")
            + (f'<p><a class="tel" style="background:#22252a;color:#f4f2ee" href="tel:'
               f'{esc(re.sub(r"[^0-9+]", "", tel))}">Chiama {esc(tel)}</a></p>' if tel else "")
            + f'<p class="rif">Rif. {a["id"]} · {esc(_dove(salone))}</p></section></div></div></div></main>' + _piede())
