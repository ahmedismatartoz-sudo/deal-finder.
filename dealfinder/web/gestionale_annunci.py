"""Pubblicità del gestionale (29/11, decisione del cliente 00:27, punto 7): feed Google vehicle ads aggiornato al 2026,
catalogo Meta (inserzioni per il settore auto), controllo qualità e pagina "Pubblicità".

Google vehicle ads (aperti a tutti gli inserzionisti in Italia da marzo 2026; Merchant Center + Performance Max).
Specifica letta il 29/11/2026: support.google.com/merchants/answer/11192663 (attributi), /answer/14546138
(date_first_registered: OBBLIGATORIO per l'usato in Italia, Francia, Spagna e Germania, "YYYY-MM" o "YYYY"),
/answer/15312145 (attivazione), /answer/15560833 (prerequisiti SEE). In più rispetto al feed del 26/11:
- VIN obbligatorio (17 caratteri; facoltativo solo in alcuni paesi, non in Italia): senza telaio l'auto resta fuori;
- date_first_registered dall'anno e dal mese di immatricolazione;
- color, year, image_link, price, mileage, brand, model, condition obbligatori: se manca uno l'auto resta fuori;
- store_code + link_template obbligatori per le auto in salone (vehicle_fulfillment in_store): senza codice negozio
  del Profilo dell'attività il feed resta vuoto e la pagina "Pubblicità" lo dice;
- body_style dalla carrozzeria, engine dall'alimentazione.
MAI la targa (righe pubbliche di gestionale._pubblica) e MAI una rata nel feed (l'attributo installment non c'è:
una rata va sempre con l'esempio rappresentativo completo, che il feed non può portare).

Meta (catalogo "Veicoli" di Commerce Manager per le inserzioni automotive): campi letti il 29/11/2026 da
developers.facebook.com/documentation/ads-commerce/marketing-api/auto-ads/reference. Obbligatori: vehicle_id, title,
description, url, make, model, year, mileage{value,unit}, image (almeno 1, fino a 20), price ("15000 EUR"),
exterior_color, state_of_vehicle, body_style, address (o address.city/region/country), latitude, longitude.
Facoltativi usati: vin, trim, fuel_type, transmission, availability, dealer_id, dealer_name. In XML (<listings>) e in
CSV (colonne "a percorso": mileage.value, image[0].url, address.city, ...).

Il telaio (VIN) esce SOLO in questi due feed, mai nelle pagine del mini-sito. Niente account pubblicitari gestiti da
qui e nessuna credenziale: il commerciante incolla i link dei feed nei suoi account.
"""
from __future__ import annotations

import csv
import io
import re
import xml.etree.ElementTree as ET

from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from . import gestionale as G
from . import gestionale_uscite as U
from .. import geo

G_NS = U.G_NS
FOTO_EXTRA_GOOGLE = 10
FOTO_META = 20
VIN_RE = re.compile(r"[A-HJ-NPR-Z0-9]{17}")          # 17 caratteri, senza I, O, Q (ISO 3779)
BODY_GOOGLE = {"citycar": "hatchback", "berlina": "sedan", "station wagon": "wagon", "suv": "suv", "monovolume": "minivan",
               "coupe": "coupe", "cabrio": "convertible", "pick-up": "truck", "furgone": "van"}
BODY_META = {"citycar": "SMALL_CAR", "berlina": "SEDAN", "station wagon": "WAGON", "suv": "SUV", "monovolume": "MINIVAN",
             "coupe": "COUPE", "cabrio": "CONVERTIBLE", "pick-up": "TRUCK", "furgone": "VAN"}
FUEL_META = {"benzina": "GASOLINE", "diesel": "DIESEL", "gpl": "OTHER", "metano": "OTHER", "ibrida": "HYBRID",
             "elettrica": "ELECTRIC"}
CAMBIO_META = {"manuale": "Manual", "automatico": "Automatic"}
_REGIONI = {
    "Abruzzo": "AQ CH PE TE", "Basilicata": "MT PZ", "Calabria": "CS CZ KR RC VV", "Campania": "AV BN CE NA SA",
    "Emilia-Romagna": "BO FC FE MO PC PR RA RE RN", "Friuli-Venezia Giulia": "GO PN TS UD", "Lazio": "FR LT RI RM VT",
    "Liguria": "GE IM SP SV", "Lombardia": "BG BS CO CR LC LO MB MI MN PV SO VA", "Marche": "AN AP FM MC PU",
    "Molise": "CB IS", "Piemonte": "AL AT BI CN NO TO VB VC", "Puglia": "BA BR BT FG LE TA", "Sardegna": "CA NU OR SS SU",
    "Sicilia": "AG CL CT EN ME PA RG SR TP", "Toscana": "AR FI GR LI LU MS PI PO PT SI", "Trentino-Alto Adige": "BZ TN",
    "Umbria": "PG TR", "Valle d'Aosta": "AO", "Veneto": "BL PD RO TV VE VI VR"}
REGIONE = {pv: reg for reg, pvs in _REGIONI.items() for pv in pvs.split()}


# ------------------------------------------------------------------ controlli
def vin(a: dict) -> str | None:
    t = re.sub(r"[^A-Za-z0-9]", "", str(a.get("telaio") or "")).upper()
    return t if VIN_RE.fullmatch(t) else None


def data_immatricolazione(a: dict) -> str | None:
    """date_first_registered: "YYYY-MM" con il mese, altrimenti "YYYY" (ammesso dalla specifica)."""
    try:
        anno = int(a.get("anno"))
    except (TypeError, ValueError):
        return None
    try:
        mese = int(a.get("mese"))
    except (TypeError, ValueError):
        mese = None
    return f"{anno:04d}-{mese:02d}" if mese and 1 <= mese <= 12 else f"{anno:04d}"


def _motivi_auto(a: dict) -> list[str]:
    m = []
    if a.get("stato") != "in_vendita":
        m.append("non è in vendita")
    if not a.get("marca") or not a.get("modello"):
        m.append("marca o modello")
    if not a.get("prezzo"):
        m.append("prezzo")
    if not a.get("foto"):
        m.append("foto")
    if a.get("km") is None:
        m.append("km")
    if not a.get("anno"):
        m.append("anno")
    if not str(a.get("colore") or "").strip():
        m.append("colore")
    return m


def problemi_salone_google(salone: dict | None) -> list[str]:
    if not salone:
        return ["scheda Salone da compilare"]
    return [] if str(salone.get("codice_negozio") or "").strip() else ["codice negozio Google"]


def motivi_google(a: dict) -> list[str]:
    """Perché l'auto resta fuori dal feed Google (nomi in italiano per la schermata). Vuoto = nel feed."""
    m = _motivi_auto(a)
    if not vin(a):
        m.append("telaio (VIN) mancante o non valido" if a.get("telaio") else "telaio (VIN)")
    return m


def mancanti_google(a: dict, salone: dict | None = None) -> list[str]:
    """Come gestionale_uscite.mancanti_google (stessi nomi), con le regole 2026: per la scheda dell'auto."""
    m = [x for x in motivi_google(a) if x != "non è in vendita"]
    if salone is not None and not str(salone.get("codice_negozio") or "").strip():
        m.append("codice negozio Google")
    return m


def nel_feed(a: dict, salone: dict | None = None) -> bool:
    return not motivi_google(a) and (salone is None or not problemi_salone_google(salone))


def coordinate(salone: dict) -> tuple[float, float] | None:
    c, _ = geo.coords_auto({"city": salone.get("comune"), "province": salone.get("provincia")})
    return c


def problemi_salone_meta(salone: dict | None) -> list[str]:
    if not salone:
        return ["scheda Salone da compilare"]
    m = [nome for k, nome in (("indirizzo", "via e numero del salone"), ("comune", "comune del salone"),
                              ("provincia", "provincia del salone")) if not str(salone.get(k) or "").strip()]
    if not m and not coordinate(salone):
        m.append("posizione del salone (comune o provincia non riconosciuti)")
    return m


def motivi_meta(a: dict) -> list[str]:
    return _motivi_auto(a)


def avvisi_meta(a: dict) -> list[str]:
    """Non escludono l'auto ma la limitano (Marketplace vuole almeno 2 foto e più di 500 km)."""
    w = []
    if len(a.get("foto") or []) < 2:
        w.append("almeno 2 foto per Marketplace")
    if a.get("km") is not None and int(a["km"]) <= 500:
        w.append("Marketplace vuole più di 500 km")
    if not a.get("carrozzeria"):
        w.append("carrozzeria (va come \"altro\")")
    return w


# ------------------------------------------------------------------ feed Google 2026
def feed_google(salone: dict, auto: list, base: str) -> str:
    """Feed XML (RSS 2.0 + g:) per Google Merchant Center, vehicle ads, regole 2026 per l'Italia."""
    ET.register_namespace("g", G_NS)
    rss = ET.Element("rss", {"version": "2.0"})
    ch = ET.SubElement(rss, "channel")
    slug = salone.get("slug") or ""
    ET.SubElement(ch, "title").text = U._x(salone.get("nome") or "Salone")
    ET.SubElement(ch, "link").text = f"{base}/salone/{slug}"
    ET.SubElement(ch, "description").text = U._x(f"Auto in vendita da {salone.get('nome') or 'questo salone'}")
    negozio = str(salone.get("codice_negozio") or "").strip()

    def g(parent, nome, valore):
        if valore not in (None, ""):
            ET.SubElement(parent, f"{{{G_NS}}}{nome}").text = U._x(valore)

    if not problemi_salone_google(salone):
        for a in auto:
            if motivi_google(a):
                continue
            it = ET.SubElement(ch, "item")
            link = U.link_auto(base, slug, a["id"])
            g(it, "id", a["id"])                         # è anche il "Rif." scritto sulla scheda (richiesto nel SEE)
            g(it, "title", U.titolo(a)[:150])
            g(it, "description", U.descrizione(a)[:5000] or U.titolo(a))
            g(it, "link", link)
            g(it, "link_template", link + "?negozio={store_code}")
            g(it, "store_code", negozio)
            foto = [base + u for u in a.get("foto") or []]
            g(it, "image_link", foto[0])
            for u in foto[1:1 + FOTO_EXTRA_GOOGLE]:
                g(it, "additional_image_link", u)
            g(it, "price", f"{int(a['prezzo'])}.00 EUR")
            g(it, "condition", "used")
            g(it, "brand", a.get("marca"))
            g(it, "model", a.get("modello"))
            g(it, "trim", a.get("versione"))
            g(it, "year", a.get("anno"))
            g(it, "date_first_registered", data_immatricolazione(a))
            g(it, "mileage", f"{int(a['km'])} KM")
            g(it, "color", str(a.get("colore")).strip())
            g(it, "VIN", vin(a))
            g(it, "engine", U.ENGINE_GOOGLE.get(str(a.get("carburante") or "")))
            g(it, "body_style", BODY_GOOGLE.get(str(a.get("carrozzeria") or "")))
            g(it, "google_product_category", U.CATEGORIA_GOOGLE)
            vf = ET.SubElement(it, f"{{{G_NS}}}vehicle_fulfillment")
            g(vf, "option", "in_store")
            g(vf, "store_code", negozio)
            dot = U.dotazioni(a)
            if dot:
                g(it, "vehicle_option", ", ".join(x.replace(",", " ")[:256] for x in dot[:200]))
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(rss, encoding="unicode")


# ------------------------------------------------------------------ catalogo Meta
def _voce_meta(salone: dict, a: dict, base: str) -> dict:
    slug = salone.get("slug") or ""
    c = coordinate(salone)
    v = {"vehicle_id": str(a["id"]), "title": U.titolo(a)[:500],
         "description": (U.descrizione(a) or U.testo_modello(a)["descrizione"])[:5000],
         "url": U.link_auto(base, slug, a["id"]), "make": a.get("marca"), "model": a.get("modello"),
         "year": int(a["anno"]), "mileage.value": int(a["km"]), "mileage.unit": "KM",
         "images": [base + u for u in (a.get("foto") or [])][:FOTO_META],
         "price": f"{int(a['prezzo'])} EUR", "exterior_color": str(a.get("colore")).strip(), "state_of_vehicle": "Used",
         "body_style": BODY_META.get(str(a.get("carrozzeria") or ""), "OTHER"),
         "fuel_type": FUEL_META.get(str(a.get("carburante") or "")), "transmission": CAMBIO_META.get(str(a.get("cambio") or "")),
         "trim": (a.get("versione") or "")[:50] or None, "vin": vin(a), "availability": "available",
         "address.addr1": salone.get("indirizzo"), "address.city": salone.get("comune"),
         "address.region": REGIONE.get(str(salone.get("provincia") or "").upper(), salone.get("provincia")),
         "address.postal_code": salone.get("cap"), "address.country": "IT",
         "latitude": c[0] if c else None, "longitude": c[1] if c else None,
         "dealer_id": slug[:100], "dealer_name": str(salone.get("nome") or "")[:100]}
    return v


def voci_meta(salone: dict, auto: list, base: str) -> list[dict]:
    if problemi_salone_meta(salone):
        return []
    return [_voce_meta(salone, a, base) for a in auto if not motivi_meta(a)]


def feed_meta_xml(salone: dict, auto: list, base: str) -> str:
    radice = ET.Element("listings")
    ET.SubElement(radice, "title").text = U._x(f"{salone.get('nome') or 'Salone'} - auto in vendita")
    for v in voci_meta(salone, auto, base):
        el = ET.SubElement(radice, "listing")
        for k in ("vehicle_id", "title", "description", "url", "make", "model", "year"):
            ET.SubElement(el, k).text = U._x(v[k])
        mi = ET.SubElement(el, "mileage")
        ET.SubElement(mi, "value").text = str(v["mileage.value"])
        ET.SubElement(mi, "unit").text = "KM"
        for u in v["images"]:
            im = ET.SubElement(el, "image")
            ET.SubElement(im, "url").text = U._x(u)
        for k in ("price", "exterior_color", "state_of_vehicle", "body_style", "fuel_type", "transmission", "trim",
                  "vin", "availability"):
            if v.get(k) not in (None, ""):
                ET.SubElement(el, k).text = U._x(v[k])
        ad = ET.SubElement(el, "address", {"format": "simple"})
        for k in ("addr1", "city", "region", "postal_code", "country"):
            if v.get("address." + k):
                ET.SubElement(ad, "component", {"name": k}).text = U._x(v["address." + k])
        for k in ("latitude", "longitude", "dealer_id", "dealer_name"):
            if v.get(k) not in (None, ""):
                ET.SubElement(el, k).text = U._x(v[k])
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(radice, encoding="unicode")


COLONNE_META = ("vehicle_id", "title", "description", "url", "make", "model", "year", "mileage.value", "mileage.unit",
                "price", "exterior_color", "state_of_vehicle", "body_style", "fuel_type", "transmission", "trim", "vin",
                "availability", "address.addr1", "address.city", "address.region", "address.postal_code",
                "address.country", "latitude", "longitude", "dealer_id", "dealer_name")


def feed_meta_csv(salone: dict, auto: list, base: str) -> str:
    """CSV con intestazione e colonne "a percorso" (image[0].url, ...), virgola, virgolette doppie (specifica Meta)."""
    voci = voci_meta(salone, auto, base)
    n_img = max([len(v["images"]) for v in voci] + [1])
    col = COLONNE_META[:9] + tuple(f"image[{i}].url" for i in range(n_img)) + COLONNE_META[9:]
    out = io.StringIO()
    w = csv.writer(out, quoting=csv.QUOTE_MINIMAL, lineterminator="\n")
    w.writerow(col)
    for v in voci:
        riga = []
        for c in col:
            if c.startswith("image["):
                i = int(c[6:c.index("]")])
                x = v["images"][i] if i < len(v["images"]) else ""
            else:
                x = v.get(c)
            riga.append(U._cella("" if x is None else x))
        w.writerow(riga)
    return out.getvalue()


# ------------------------------------------------------------------ controllo qualità
def qualita(salone: dict | None, auto: list) -> dict:
    """Per la pagina "Pubblicità": quante auto entrano in ciascun feed e perché le altre restano fuori."""
    s = salone or {}
    pg, pm = problemi_salone_google(salone), problemi_salone_meta(salone)
    righe = []
    for a in auto:
        mg, mm = motivi_google(a), motivi_meta(a)
        righe.append({"id": a["id"], "titolo": U.titolo(a), "google": not mg and not pg, "meta": not mm and not pm,
                      "motivi_google": mg, "motivi_meta": mm, "avvisi_meta": avvisi_meta(a) if not mm else []})
    return {"salone_google": pg, "salone_meta": pm, "auto": righe, "in_vendita": len(auto),
            "google": sum(1 for r in righe if r["google"]), "meta": sum(1 for r in righe if r["meta"]),
            "codice_negozio": s.get("codice_negozio") or ""}


# ------------------------------------------------------------------ rotte
def _feed(request: Request, fn, tipo: str):
    with G._app().connect() as conn:
        sal = G._salone_pubblico(conn, request.path_params["slug"])
        auto = G._per_uscite(conn, sal["dealer_id"], ("in_vendita",), pubblica=True) if sal else []
    if not sal:
        return Response("Feed non trovato", status_code=404)
    return Response(fn(sal, auto, G._base()).encode("utf-8"), media_type=tipo,
                    headers={"Cache-Control": "public, max-age=900", "X-Robots-Tag": "noindex"})


def feed_google_rotta(request: Request):
    """GET /feed/google/<slug>.xml (gestionale.feed_google passa di qui: aggancio annunci/rata)."""
    return _feed(request, feed_google, "application/xml; charset=utf-8")


def feed_meta_xml_rotta(request: Request):
    """GET /feed/meta/<slug>.xml: catalogo Veicoli per Meta Commerce Manager."""
    return _feed(request, feed_meta_xml, "application/xml; charset=utf-8")


def feed_meta_csv_rotta(request: Request):
    """GET /feed/meta/<slug>.csv."""
    return _feed(request, feed_meta_csv, "text/csv; charset=utf-8")


def _stato_pubblicita(conn, dealer_id: int) -> dict:
    sal = G._salone(conn, dealer_id)
    auto = G._per_uscite(conn, dealer_id, ("in_vendita",), pubblica=True)
    base = G._base()
    q = qualita(sal, auto)
    if sal:
        q["link"] = {"google": f"{base}/feed/google/{sal['slug']}.xml", "meta_xml": f"{base}/feed/meta/{sal['slug']}.xml",
                     "meta_csv": f"{base}/feed/meta/{sal['slug']}.csv", "sito": f"{base}/salone/{sal['slug']}"}
        q["attivo"] = bool(sal.get("sito_attivo"))
    else:
        q["link"], q["attivo"] = None, False
    return q


def api_stato(request: Request):
    """GET /api/gestionale/pubblicita: link dei feed e controllo qualità."""
    u = G._utente(request)
    with G._app().connect() as conn:
        return G._app().jsonify(_stato_pubblicita(conn, u["id"]))


async def api_salva(request: Request):
    """PUT /api/gestionale/pubblicita {"codice_negozio": "..."}: codice negozio del Profilo dell'attività su Google."""
    u = G._utente(request)
    data = await G._app().body(request)
    codice = G._testo(data.get("codice_negozio"), 64)
    if codice and not re.fullmatch(r"[\w .\-/#]{1,64}", codice):
        G._err(400, "Codice negozio non valido: copialo dal Profilo dell'attività su Google")
    with G._app().connect() as conn:
        if not G._salone(conn, u["id"]):
            G._err(400, "Prima compila la scheda Salone")
        conn.execute("UPDATE gestionale_saloni SET codice_negozio=%s, aggiornato=now() WHERE dealer_id=%s", (codice, u["id"]))
        conn.commit()
        return G._app().jsonify(_stato_pubblicita(conn, u["id"]))


ROTTE = [
    Route("/api/gestionale/pubblicita", api_stato),
    Route("/api/gestionale/pubblicita", api_salva, methods=["PUT"]),
    Route("/feed/meta/{slug}.xml", feed_meta_xml_rotta),
    Route("/feed/meta/{slug}.csv", feed_meta_csv_rotta),
]

if not any(getattr(r, "endpoint", None) is api_stato for r in G.ROTTE):
    G.ROTTE.extend(ROTTE)
