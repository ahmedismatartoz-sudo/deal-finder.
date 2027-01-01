"""01/01 (Gruppo ASC e titolare: «lui usa i prezzi di AutoScout24, non vuole il sistema interno»): quanto vale un'auto secondo AutoScout24.

Si cercano su AutoScout24 Italia le auto uguali vendute dai concessionari (stesso modello, alimentazione, cambio, potenza, anno e km vicini), si
aprono le più vicine e si prende il prezzo medio che AutoScout24 calcola per ognuna. Se non lo mostra, vale la mediana dei prezzi chiesti.
Poche auto uguali o sito che non risponde: None, mai un numero inventato. Solo pagine pubbliche, poche e tenute in memoria un giorno.
La caccia agli affari (Occasioni) non passa di qui: quella resta prudente com'è."""
from __future__ import annotations

import logging
import os
import re
import statistics as S
import time

log = logging.getLogger("gestionale")
MINIMO, APERTE, ORE = 3, 3, 24
_CACHE: dict = {}


def _n(v) -> int | None:
    try:
        return int(float(v)) if v not in (None, "") and not isinstance(v, bool) else None
    except (TypeError, ValueError):
        return None


_SPORT = r"gti|gtd|gte|st|rs|amg|abarth|cupra|quadrifoglio|jcw|opc|vrs|type r|cross|aircross"


def _sportiva(t) -> set:
    """GTI, RS, AMG, Cross...: un'altra auto, non un'altra versione. «AMG Line» e «RS Line» sono solo allestimenti."""
    return set(re.findall(rf"\b({_SPORT})\b(?![ -]?(?:line|pack|premium|styling|look))", re.sub(r"[^a-z0-9]+", " ", str(t or "").lower())))


def _integrale(t) -> bool:
    return bool(re.search(r"(?i)\b(?:4x4|4wd|awd|quattro|x-?drive|4-?matic|4-?motion|all-?grip|q4)", str(t or "")))


def _kw_detti(t) -> int | None:
    """«1.1 75 CV» -> 55: i cavalli scritti nella versione quando la potenza non è a parte."""
    m = re.search(r"(?i)(?<![\d.,])(\d{2,3}) ?(cv|hp|ps|kw)\b", str(t or ""))
    return (int(m.group(1)) if m.group(2).lower() == "kw" else round(int(m.group(1)) * .7355)) if m else None


def _sigla(marca: str, canone: str, *testi) -> str | None:
    """Il numero del motore di BMW e Mercedes («318», «C 220»): una 318 non si confronta con una 330."""
    serie = re.match(r"serie-(\d)$", canone or "")
    if not (marca == "mercedes-benz" or (marca == "bmw" and serie)):
        return None
    numero = rf"{serie.group(1)}\d\d" if serie else r"[1-6]\d0"
    for t in testi:
        m = re.search(rf"(?<![\d.])({numero})(?!\d|\.\d|\s*(?:cv|kw|hp|ps)\b)", str(t or "").lower())
        if m:
            return m.group(1)
    return None


def _forma(v: dict) -> dict | None:
    from . import studio_germania as G
    from ..core.normalize import canon_make, canon_model, slug
    a = {"marca": str(v.get("marca") or "").strip(), "modello": str(v.get("modello") or "").strip(), "anno": _n(v.get("anno")), "km": _n(v.get("km"))}
    if not (a["marca"] and a["modello"] and a["anno"]) or a["km"] is None:
        return None
    m = canon_make(slug(a["marca"]))
    a["canone"] = (m, canon_model(m, slug(a["modello"])))
    a["sigla"], a["sportiva"] = _sigla(m, a["canone"][1], a["modello"], v.get("versione")), _sportiva(f"{a['modello']} {v.get('versione') or ''}")
    a["versione_detta"] = bool(v.get("versione") or a["sigla"])
    kw = _n(v.get("potenza_kw")) or (None if a["sigla"] else _kw_detti(f"{a['modello']} {v.get('versione') or ''}"))
    a["due_ruote"] = bool(v.get("versione")) and not _integrale(f"{a['modello']} {v['versione']}")
    return {**a, "carburante": G.carburante(v.get("carburante")), "cambio": G.cambio(v.get("cambio")), "kw": kw}


def _indirizzo(a: dict, largo: bool, solo_marca: bool = False) -> str:
    from . import studio_germania as G
    from ..collectors.autoscout import BASE
    anni, km = (2, .6) if largo else (1, .3)
    gioco = max(20000, int(a["km"] * km))
    q = ["atype=C", "cy=I", "ustate=N%2CU", "damaged_listing=exclude", "custtype=D", "sort=standard", "desc=0", f"fregfrom={a['anno'] - anni}",
         f"fregto={a['anno'] + anni}", f"kmfrom={max(0, a['km'] - gioco)}", f"kmto={a['km'] + gioco}"]
    if G.CARBURANTI.get(a["carburante"] or ""):
        q.append(f"fuel={G.CARBURANTI[a['carburante']]}")
    if G.CAMBI.get(a["cambio"] or ""):
        q.append(f"gear={G.CAMBI[a['cambio']]}")
    if a["kw"]:
        q += ["powertype=kw", f"powerfrom={int(a['kw'] * .9)}", f"powerto={int(a['kw'] * 1.1) + 1}"]
    mk, md = G.slug(a["marca"]), G.slug_modello(a["marca"], a["modello"])
    classe = re.match(r"classe-([a-z]+)$", a["canone"][1] or "")
    if a["sigla"] and (mk == "bmw" or classe):                               # /bmw/318, /mercedes-benz/c-220: proprio quel motore
        md = a["sigla"] if mk == "bmw" else f"{classe.group(1)}-{a['sigla']}"
    elif re.match(r"(?:serie-\d|classe-[a-z]+)$", md):
        md += "-(tutto)"                                                     # così AutoScout24 chiama tutta la serie
    return f"{BASE}/lst/{mk}{'' if solo_marca else '/' + md}?{'&'.join(q)}"


def _uguali(items: list, a: dict, largo: bool, mio: str) -> list:
    """Gli annunci che sono davvero la stessa auto (i filtri dell'indirizzo si ricontrollano qui), dal più vicino."""
    from . import studio_germania as G
    from ..collectors.autoscout import parse_item
    from ..core.normalize import canon_make, canon_model, slug
    anni, gioco = (2, max(20000, int(a["km"] * .6))) if largo else (1, max(20000, int(a["km"] * .3)))
    fam, out = G.famiglia(a["marca"], a["modello"]), {}
    for it in items:
        l = parse_item(it)
        if not l or not l.price_eur or not l.year or l.mileage_km is None or l.seller_type == "privato" or (mio and l.url == mio) or G.danneggiata(it, l):
            continue
        m = canon_make(slug(l.make))
        if m != a["canone"][0] or not (canon_model(m, slug(l.model)) == a["canone"][1] or (m in ("bmw", "mercedes-benz") and fam(l.model))):
            continue
        sua = _sigla(m, canon_model(m, slug(l.model)), l.model, l.version_raw)
        if (a["sigla"] and sua and sua != a["sigla"]) or _sportiva(f"{l.model} {l.version_raw or ''}") != a["sportiva"]:
            continue
        if a["due_ruote"] and _integrale(f"{l.model} {l.version_raw or ''}"):
            continue
        kw = G._kw(l, it)
        if (abs(l.year - a["anno"]) > anni or abs(l.mileage_km - a["km"]) > gioco or (a["kw"] and kw and abs(kw - a["kw"]) > a["kw"] * .11 + 1)
                or (a["carburante"] and l.fuel and G.carburante(l.fuel) != a["carburante"]) or (a["cambio"] and l.gearbox and G.cambio(l.gearbox) != a["cambio"])):
            continue
        out[l.url] = (abs(l.mileage_km - a["km"]) / 15000 + abs(l.year - a["anno"]), l)
    return [l for _, l in sorted(out.values(), key=lambda x: x[0])]


def _scheda(url: str) -> dict:
    """La valutazione che AutoScout24 dà a quell'annuncio. {} se non la mostra o non risponde."""
    if os.environ.get("PYTEST_CURRENT_TEST") and not os.environ.get("STUDIO_RETE_NEI_TEST"):
        return {}
    import httpx
    from ..collectors.autoscout import UA
    from .stock_as24 import leggi_scheda
    try:
        r = httpx.get(url, timeout=12, follow_redirects=True, headers={"User-Agent": UA, "Accept-Language": "it-IT,it;q=0.9"})
        return ((leggi_scheda(r.text) if r.status_code == 200 else None) or {}).get("as24") or {}
    except Exception as e:
        log.info("AS24 scheda non letta: %s", type(e).__name__)
        return {}


def cerca(v: dict, leggi=None, apri=None) -> dict | None:
    """Come trova(), ma senza le risposte incerte: il prezzo c'è o non c'è."""
    m = trova(v, leggi, apri)
    return None if m and m.get("incerto") else m


def trova(v: dict, leggi=None, apri=None) -> dict | None:
    """v: marca, modello, anno, km, carburante, cambio, potenza_kw, origine_url. -> {"mercato", "confronti", "fonte": "autoscout24", "metodo",
    "veloce", "alto", "da", "a", "annunci"} o None."""
    a = _forma(v)
    if not a:
        return None
    if leggi is None:
        from .studio_germania import _leggi_autoscout as leggi
    apri = apri or _scheda
    mio = str(v.get("origine_url") or "")
    chiave = (a["canone"], a["anno"], round(a["km"] / 5000), a["carburante"], a["cambio"], a["kw"], a["sigla"], tuple(sorted(a["sportiva"])), a["due_ruote"], mio)
    c = _CACHE.get(chiave)
    if c and time.time() - c[0] < ORE * 3600:
        return dict(c[1])
    uguali, pagina = [], []
    for largo in (False, True):
        pagina = leggi(_indirizzo(a, largo)) or []
        if not pagina and largo:                             # il nome del modello lì è scritto in un altro modo: si cerca nella marca
            pagina = leggi(_indirizzo(a, largo, solo_marca=True)) or []
        uguali = _uguali(pagina, a, largo, mio)
        if len(uguali) >= MINIMO:
            break
    if len(uguali) < MINIMO:
        return None
    chiesti = sorted(l.price_eur for l in uguali)
    if not a["kw"] and not a["versione_detta"] and chiesti[-1] > chiesti[0] * 1.7:
        return {"incerto": True, "da": int(chiesti[0]), "a": int(chiesti[-1]), "confronti": len(uguali)}         # motori diversi insieme: nessuna media
    viste = [x for x in (apri(l.url) for l in uguali[:APERTE]) if x.get("medio")]

    def tetto(nome):
        t = [max(f["a"] for f in x.get("fasce") or [] if f.get("etichetta") == nome and f.get("a")) for x in viste
             if any(f.get("etichetta") == nome and f.get("a") for f in x.get("fasce") or [])]
        return int(S.median(t)) // 50 * 50 if t else None
    medio = int(S.median([x["medio"] for x in viste] if viste else chiesti)) // 50 * 50
    out = {"mercato": medio, "confronti": len(uguali), "fonte": "autoscout24", "metodo": "prezzo medio di AutoScout24" if viste else "prezzi chiesti su AutoScout24",
           "veloce": tetto("Ottimo prezzo"), "alto": tetto("Buon prezzo"), "da": int(chiesti[0]), "a": int(chiesti[-1]),
           "annunci": [{"auto": str(l.title or "")[:80], "anno": l.year, "km": l.mileage_km, "prezzo": int(l.price_eur), "link": l.url} for l in uguali[:5]]}
    if len(_CACHE) > 500:
        _CACHE.clear()
    _CACHE[chiave] = (time.time(), out)
    return dict(out)


def strumento(conn, user: dict, a: dict) -> dict:
    """Jarvis, «quanto vale una...»: prima AutoScout24. La stima di Skovo resta solo se lì non ci sono auto uguali, e si dice."""
    from . import assistente
    import datetime as _dt
    v = dict(a or {})
    if v.get("km") in (None, "") and _n(v.get("anno")):
        v["km"] = max(10000, (_dt.date.today().year - _n(v["anno"])) * 15000)
    try:
        m = trova(v)
    except Exception as e:
        log.warning("AS24 prezzo: %s", type(e).__name__)
        m = None
    if m and m.get("incerto"):
        return {"ok": False, "serve": "versione", "da": m["da"], "a": m["a"], "confronti": m["confronti"],
                "motivo": "su AutoScout24 con questi dati ci sono motori e allestimenti troppo diversi: chiedi la versione o i cavalli, poi richiamami"}
    if m:
        return {"ok": True, "auto": f"{v['marca']} {v['modello']} {v['anno']}", "giusto": m["mercato"], "km_usati_per_la_stima": _n(v["km"]),
                **{k: m[k] for k in ("veloce", "alto", "confronti", "da", "a", "annunci") if m.get(k)}, "fonte": f"{m['metodo']}, {m['confronti']} auto uguali"}
    out = assistente.prezzo_mercato(conn, user, a)
    if isinstance(out, dict) and out.get("ok"):
        out["non_e_autoscout24"] = "su AutoScout24 non ho trovato abbastanza auto uguali: questa è la stima di Skovo, dillo chiaro"
    return out


def dalla_targa(valuta):
    """valuta_vendita (targa e km): i dati dalla targa come prima, i prezzi da AutoScout24. La stima di Skovo resta solo se lì non c'è niente."""
    def f(conn, user, a):
        out = valuta(conn, user, a)
        if not isinstance(out, dict) or not out.get("ok"):
            return out
        try:
            m = cerca({k: v for k, v in (out.get("auto") or {}).items()})
        except Exception as e:
            log.warning("AS24 targa: %s", type(e).__name__)
            m = None
        if m:
            out["prezzi"] = {"ok": True, "giusto": m["mercato"], **{k: m[k] for k in ("veloce", "alto", "confronti", "da", "a", "annunci") if m.get(k)},
                             "fonte": f"{m['metodo']}, {m['confronti']} auto uguali"}
        elif (out.get("prezzi") or {}).get("ok"):
            out["prezzi"]["non_e_autoscout24"] = "su AutoScout24 non ho trovato abbastanza auto uguali: questa è la stima di Skovo, dillo chiaro"
        return out
    return f


def consiglio(medio: int, prezzo, confronti=None, metodo: str = "prezzo medio di AutoScout24") -> dict:
    """Il prezzo di mercato di un'auto dello stock nella stessa forma di gestionale_uscite.prezzo_giusto."""
    from . import gestionale_uscite as U
    p, medio = _n(prezzo), int(medio)
    out = {"mercato": medio, "confronti": confronti, "fonte": "autoscout24", "vendute": None, "n_vendute": 0, "motivo": None}
    dove = metodo[0].upper() + metodo[1:] + (f" ({confronti} auto uguali)" if confronti else "")
    if not p:
        return {**out, "consiglio": "senza_prezzo", "differenza": None, "pct": None, "testo": f"{dove}: {U.euro(medio)}. Metti il prezzo per il consiglio."}
    diff = p - medio
    cons, frase = (("alto", f"Prezzo alto: {U.euro(diff)} sopra") if diff > medio * U.SOGLIA_PREZZO else
                   ("basso", f"Prezzo basso: {U.euro(-diff)} sotto") if diff < -medio * U.SOGLIA_PREZZO else ("in_linea", "Prezzo in linea con"))
    return {**out, "consiglio": cons, "differenza": diff, "pct": round(diff / medio * 100, 1), "testo": f"{frase} la media. {dove}: {U.euro(medio)}."}


def per_riga(as24, prezzo) -> dict | None:
    """Il mercato di un'auto dello stock da quello che si è letto su AutoScout24 (colonna as24). None se lì non c'è una media."""
    import json
    if isinstance(as24, str):
        as24 = json.loads(as24 or "null")
    if not isinstance(as24, dict):
        return None
    if as24.get("medio"):
        return consiglio(as24["medio"], prezzo)
    s = as24.get("simili") or {}
    return consiglio(s["mercato"], prezzo, s.get("confronti"), s.get("metodo") or "prezzi chiesti su AutoScout24") if s.get("mercato") else None
