"""29/10 (cliente): siti vetrina dei concessionari collegati alla loro pagina AutoScout24.

GET /api/vetrina/<slug>  (slug della pagina concessionario, es. auto-grandi-srl; solo quelli in VETRINA_SLUG)
Legge la pagina pubblica del concessionario su AutoScout24 (tutte le pagine dei risultati), restituisce le auto in
JSON (titolo, prezzo, anno, km, carburante, cambio, potenza, foto, link) per il sito vetrina. Cache 30 minuti:
il sito resta aggiornato da solo quando il concessionario mette o toglie un'auto.
"""
from __future__ import annotations

import logging
import os
import re
import sys
import threading
import time

from starlette.responses import JSONResponse

log = logging.getLogger("vetrina")
_cache: dict = {}
CACHE_MAX = 60
_lock = threading.Lock()


def _annunci(dati) -> list:
    """Trova nella pagina la lista degli annunci (dizionari con 'vehicle' e 'url')."""
    trovati = []

    def giro(x, prof=0):
        if prof > 8:
            return
        if isinstance(x, list):
            if x and all(isinstance(i, dict) for i in x) and sum(1 for i in x if "vehicle" in i and "url" in i) >= max(1, len(x) // 2):
                trovati.append(x)
                return
            for i in x:
                giro(i, prof + 1)
        elif isinstance(x, dict):
            for v in x.values():
                giro(v, prof + 1)
    giro(dati)
    return max(trovati, key=len) if trovati else []


def _auto(it: dict) -> dict | None:
    from ..collectors.autoscout import parse_item
    l = parse_item(it)
    if not l:
        return None
    veh = it.get("vehicle") or {}
    foto = [re.sub(r"/\d+x\d+\.(webp|jpg)$", "/1280x960.webp", f) for f in (it.get("images") or []) if isinstance(f, str) and f.startswith("http")]
    det = {str(d.get("iconName") or ""): d.get("data") for d in (it.get("vehicleDetails") or []) if isinstance(d, dict)}
    prezzo = l.price_eur
    # formato pagina concessionario (5/11): prices / vehicle.*{raw, formatted}
    def raw(k):
        x = veh.get(k)
        return x.get("raw") if isinstance(x, dict) else x
    def fmt(k):
        x = veh.get(k)
        return x.get("formatted") if isinstance(x, dict) else x
    if not prezzo:
        pz = it.get("prices") or {}
        cand = []
        def cerca(o):
            if isinstance(o, dict):
                for kk, vv in o.items():
                    if isinstance(vv, (int, float)) and "price" in kk.lower():
                        cand.append(vv)
                    elif isinstance(vv, str) and "€" in vv:
                        n = re.sub(r"[^0-9]", "", vv.split(",")[0])
                        if n:
                            cand.append(int(n))
                    else:
                        cerca(vv)
            elif isinstance(o, list):
                for vv in o:
                    cerca(vv)
        cerca(pz)
        cand = [c for c in cand if 300 <= c <= 2_000_000]
        prezzo = int(cand[0]) if cand else None
    anno = l.year
    if not anno:
        for k in veh:
            if "regist" in k.lower() or "year" in k.lower():
                m = re.search(r"(19|20)\d\d", str(fmt(k) or raw(k) or ""))
                if m:
                    anno = int(m.group(0)); break
    km_ = l.mileage_km or raw("mileageInKm")
    carb = det.get("gas_pump") or fmt("fuelCategory") or l.fuel
    cambio = det.get("transmission") or fmt("transmissionType") or l.gearbox
    pot = det.get("speedometer") or (" / ".join(x for x in (fmt("powerInKw"), fmt("powerInHp")) if x) or None)
    kw = l.power_kw or raw("powerInKw")
    if "non marciante" in (str(l.title) + " " + str(veh.get("modelVersionInput"))).lower():
        return None                       # auto da ricambi: non va sul sito vetrina
    return {"id": l.source_id, "marca": veh.get("make"), "modello": veh.get("model"), "versione": veh.get("modelVersionInput"),
            "titolo": l.title, "prezzo": prezzo, "anno": anno, "immatricolazione": det.get("calendar"), "km": km_,
            "carburante": carb, "cambio": cambio, "potenza": pot, "kw": kw, "carrozzeria": fmt("bodyType"), "foto": foto[:30], "link": l.url,
            "nuova": str(det.get("calendar") or "").strip() in ("", "- (Prima immatricolazione)", "Nuovo") and (l.mileage_km or 0) < 100}


_info: dict = {}


def _scheda_salone(dati) -> dict | None:
    """23/12: i dati pubblici del salone dalla sua pagina AutoScout24 (nome, indirizzo, voto, recensioni, presentazione,
    orari) per i siti di anteprima. Niente numeri di telefono e niente email."""
    d = (((dati or {}).get("props") or {}).get("pageProps") or {}).get("dealerInfoPage")
    if not isinstance(d, dict):
        return None
    ind, voti = d.get("customerAddress") or {}, d.get("ratings") or {}
    senza = lambda t: re.sub(r"(?:\+39)?[\s./-]*\d(?:[\s./-]?\d){7,}", "", re.sub(r"\S+@\S+", "", str(t or ""))).strip()
    rec = []
    for r in voti.get("reviews") or []:
        t = senza(r.get("reviewText"))
        if r.get("stars") == 5 and 12 <= len(t) <= 220:
            rec.append({"nome": str(r.get("name") or "").strip().split(" ")[0][:20], "data": r.get("created"), "testo": t})
    return {"nome": d.get("customerName"), "via": ind.get("street"), "cap": ind.get("zipCode"), "citta": ind.get("city"),
            "contatto": str(d.get("contactName") or "")[:60] or None, "sito": d.get("homepageUrl"),
            "voto": voti.get("ratingAverage"), "recensioni": voti.get("ratingCount"),
            "consigliato": voti.get("recommendPercentage"), "commenti": rec[:6], "presentazione": senza(d.get("aboutUs"))[:1500],
            "orari": d.get("openingHours") or None, "servizi": d.get("additionalServices") or None}


def leggi(slug: str) -> list:
    import httpx
    from ..collectors.autoscout import BASE, UA
    from ..collectors.base import next_data
    out, visti = [], set()
    with httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": UA, "Accept-Language": "it-IT,it;q=0.9"}) as c:
        for pag in range(1, 21):
            r = c.get(f"{BASE}/concessionari/{slug}" + (f"?page={pag}" if pag > 1 else ""))
            if r.status_code != 200:
                log.warning("VETRINA %s pagina %d: HTTP %s", slug, pag, r.status_code)
                break
            nuovi = 0
            dati = next_data(r.text) or {}
            if pag == 1:
                try:
                    _info[slug] = _scheda_salone(dati)
                except Exception as e:
                    log.warning("VETRINA %s scheda del salone non letta: %s", slug, str(e)[:120])
            lista = _annunci(dati)
            for it in lista:
                a = _auto(it)
                if a and a["id"] not in visti:
                    visti.add(a["id"]); out.append(a); nuovi += 1
            if nuovi < 10:                 # ultima pagina
                break
            time.sleep(1)
    log.warning("VETRINA %s: %d auto", slug, len(out))
    return out


QR = "https://www.quattroruote.it"


def leggi_qr(conc: str) -> list:
    """30/10 (cliente: "metti le foto delle loro macchine"): concessionari senza pagina AutoScout24, letti dalla loro pagina
    pubblica su Quattroruote (/auto-usate/concessionario/<conc>): per ogni annuncio titolo, prezzo e foto (og:image e galleria)."""
    import html as H
    import httpx
    from ..collectors.autoscout import UA
    out = []
    with httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": UA, "Accept-Language": "it-IT,it;q=0.9"}) as c:
        r = c.get(f"{QR}/auto-usate/concessionario/{conc}")
        log.warning("VETRINA_QR %s pagina concessionario HTTP %s, %d caratteri", conc, r.status_code, len(r.text))
        link = []
        for m in re.findall(r'/auto-usate/annuncio/[a-z0-9\-]+-\d+', r.text):
            if m not in link:
                link.append(m)
        for u in link[:40]:
            try:
                p = c.get(QR + u)
                t = p.text
                og = re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]+)"', t)
                titolo = H.unescape(og.group(1)) if og else u.rsplit("/", 1)[-1]
                imgs = []
                for f in re.findall(r'https?://[^"\'\s)]+?\.(?:jpe?g|webp|png)(?:\?[^"\'\s)]*)?', t):
                    f = H.unescape(f).replace("\\/", "/")
                    if any(x in f.lower() for x in ("logo", "icon", "sprite", "banner", "placeholder", "avatar", "favicon")):
                        continue
                    if f not in imgs:
                        imgs.append(f)
                ogi = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', t)
                if ogi:
                    f = H.unescape(ogi.group(1))
                    imgs = [f] + [x for x in imgs if x != f]
                pr = re.search(r'(\d{1,3}(?:\.\d{3})+)\s*(?:€|&euro;)', t)
                km = re.search(r'(\d{1,3}(?:\.\d{3})*)\s*[Kk]m\b', t)
                anno = re.search(r'\b(20[12]\d)\b', titolo)
                out.append({"id": u.rsplit("-", 1)[-1], "titolo": titolo, "prezzo": int(pr.group(1).replace(".", "")) if pr else None,
                            "km": int(km.group(1).replace(".", "")) if km else None, "anno": int(anno.group(1)) if anno else None,
                            "foto": imgs[:20], "link": QR + u})
                time.sleep(0.7)
            except Exception as e:
                log.warning("VETRINA_QR annuncio %s: %s", u, str(e)[:120])
    log.warning("VETRINA_QR %s: %d auto, foto per auto %s, esempio %s", conc, len(out), [len(a["foto"]) for a in out],
                (out[0]["foto"][:3] if out else None))
    return out


ASM = "https://autosupermarket.it"
_asm_auto: dict = {}          # annuncio -> (quando, auto): si rilegge solo il nuovo, e il resto ogni 6 ore


def _auto_asm(t: str, link: str) -> dict | None:
    """23/12: un annuncio AutoSuperMarket dai suoi dati strutturati (schema.org Car). Solo dati dell'auto."""
    import json
    for m in re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', t, re.S):
        try:
            d = json.loads(m)
        except ValueError:
            continue
        if not isinstance(d, dict) or "Car" not in str(d.get("@type")):
            continue
        val = lambda k: ((d.get(k) or {}).get("value") if isinstance(d.get(k), dict) else None)
        mot = d.get("vehicleEngine") or []
        mot = (mot[0] if isinstance(mot, list) and mot else mot) or {}
        kw = (mot.get("enginePower") or {}).get("value")
        marca = (d.get("brand") or {}).get("name") or ""
        imm = str(d.get("dateVehicleFirstRegistered") or "")[:7]
        prezzo = (d.get("offers") or {}).get("price")
        foto = [f for f in (d.get("image") or []) if isinstance(f, str) and f.startswith("https://cdn.autosupermarket.it/")]
        return {"id": link.rsplit("-", 1)[-1], "marca": marca, "modello": d.get("model") or "",
                "versione": d.get("vehicleConfiguration") or "", "titolo": d.get("name"),
                "prezzo": int(float(prezzo)) if prezzo else None, "anno": int(imm[:4]) if imm[:4].isdigit() else None,
                "immatricolazione": f"{imm[5:7]}/{imm[:4]}" if len(imm) == 7 else "", "km": val("mileageFromOdometer"),
                "carburante": mot.get("fuelType") or "", "cambio": d.get("vehicleTransmission") or "",
                "potenza": f"{round(kw)} kW ({round(kw * 1.35962)} CV)" if kw else "", "kw": kw,
                "carrozzeria": d.get("bodyType") or "", "foto": foto[:30], "link": ASM + "/annunci/" + link,
                "nuova": "New" in str(d.get("itemCondition"))}
    return None


def leggi_asm(conc: str) -> list:
    """23/12: concessionari senza AutoScout24, letti dalla loro pagina pubblica su AutoSuperMarket."""
    import httpx
    from ..collectors.autoscout import UA
    out, link = [], []
    with httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": UA, "Accept-Language": "it-IT,it;q=0.9"}) as c:
        base = f"{ASM}/concessionari/{conc}/annunci"
        for pag in range(1, 8):
            r = c.get(base + (f"?page={pag}" if pag > 1 else ""))
            if pag == 1:
                base = str(r.url).split("?")[0]      # il sito rimanda a /lombardia/milano/...: lì la pagina 2 funziona
            if r.status_code != 200:
                log.warning("VETRINA_ASM %s pagina %d: HTTP %s", conc, pag, r.status_code)
                break
            nuovi = [x for x in dict.fromkeys(re.findall(r"/annunci/([a-z0-9-]+-[0-9a-f]{12,})", r.text)) if x not in link]
            link += nuovi
            if not nuovi:
                break
            time.sleep(0.5)
        for x in link[:120]:
            v = _asm_auto.get(x)
            if not v or time.time() - v[0] > 21600:
                try:
                    a = _auto_asm(c.get(f"{ASM}/annunci/{x}").text, x)
                    if a:
                        v = _asm_auto[x] = (time.time(), a)
                    time.sleep(0.25)
                except Exception as e:
                    log.warning("VETRINA_ASM annuncio non letto: %s", str(e)[:120])
            if v and v[1]["foto"]:
                out.append(v[1])
    for x in [x for x in _asm_auto if x not in link and link]:
        _asm_auto.pop(x, None)
    log.warning("VETRINA_ASM %s: %d auto", conc, len(out))
    return out


def _leggi_uno(slug: str) -> list:
    with _lock:
        if slug.startswith("asm-"):
            return leggi_asm(slug[4:])
        if slug.startswith("qr-"):
            return leggi_qr(slug[3:])
        return leggi(slug)


# vetrine sempre attive (Render è al limite di 300 variabili: non si aggiunge VETRINA_SLUG per ognuna)
VETRINA_SEMPRE = {"sr-auto-srl", "astro-srl-milano-mi"}     # 3/11: SR AUTO (Osio Sopra, BG); 5/11: Astro srl (Milano)


def _anteprime() -> set:
    """23/12: saloni con un sito di anteprima su scovo.online/anteprima (web/anteprime.json, solo gli slug)."""
    global _ANTEPRIME
    if _ANTEPRIME is None:
        import json
        from pathlib import Path
        try:
            _ANTEPRIME = {str(x) for x in json.loads((Path(__file__).with_name("anteprime.json")).read_text())}
        except Exception:
            _ANTEPRIME = set()
        try:                              # 24/12: anche i saloni trovati da vetrina_elenco (archivio, non file)
            from .vetrina_elenco import gia_letti
            g = gia_letti()
            _ANTEPRIME |= {str(x) for x in (g.get("slug") or []) + (g.get("prima") or [])}
        except Exception:
            pass
    return _ANTEPRIME


_ANTEPRIME: set | None = None


def _breve(slug: str, auto: list) -> dict:
    """Riassunto corto (?breve=1): scheda del salone e una riga per auto, senza foto."""
    return {"salone": _info.get(slug), "quante": len(auto),
            "auto": [" | ".join(str(x) for x in (a.get("marca"), a.get("modello"), a.get("versione"), a.get("prezzo"), a.get("anno"),
                                                 a.get("km"), a.get("carrozzeria"), len(a.get("foto") or []))) for a in auto[:60]]}


async def api_vetrina(request):
    slug = request.path_params["slug"]
    ammessi = {s.strip() for s in os.environ.get("VETRINA_SLUG", "auto-grandi-srl").split(",") if s.strip()} | VETRINA_SEMPRE | _anteprime()
    h = {"Access-Control-Allow-Origin": "*", "Cache-Control": "public, max-age=300"}
    if slug not in ammessi:
        return JSONResponse({"errore": "non disponibile"}, status_code=404, headers=h)
    now = time.time()
    c = _cache.get(slug)
    if not c or now - c["t"] > int(os.environ.get("VETRINA_CACHE_S", "1800")):
        import anyio
        try:
            auto = await anyio.to_thread.run_sync(_leggi_uno, slug)
            if auto or not c:
                c = _cache[slug] = {"t": now, "auto": auto}
                while len(_cache) > CACHE_MAX:      # 24/12: 200 saloni non stanno tutti in memoria: via il più vecchio
                    _cache.pop(min((k for k in _cache if k != slug), key=lambda k: _cache[k]["t"]), None)
        except Exception as e:
            log.warning("VETRINA %s non letta: %s", slug, str(e)[:200])
            if not c:
                return JSONResponse({"errore": "non disponibile ora"}, status_code=503, headers=h)
    if request.query_params.get("breve") == "1":
        return JSONResponse(_breve(slug, c["auto"]), headers=h)
    return JSONResponse({"aggiornato": int(c["t"]), "salone": _info.get(slug), "auto": c["auto"]}, headers=h)


def _preriscalda():
    """30/10: legge subito all'avvio le vetrine in VETRINA_PRERISCALDA (così la cache è pronta e i log mostrano le foto)."""
    time.sleep(20)
    if _sotto_pytest():
        return
    for slug in [s.strip() for s in (os.environ.get("VETRINA_PRERISCALDA") or "").split(",") if s.strip()] + ["astro-srl-milano-mi", "asm-grandolfo-auto-srl"]:
        try:
            _cache[slug] = {"t": time.time(), "auto": _leggi_uno(slug)}
            log.warning("VETRINA_ELENCO %s %s", slug, [(a.get("titolo"), a.get("prezzo"), a.get("anno"), a.get("km"),
                        a.get("carburante"), len(a.get("foto") or [])) for a in _cache[slug]["auto"]][:40])
        except Exception as e:
            log.warning("VETRINA preriscaldo %s: %s", slug, str(e)[:200])
    try:                                  # 24/12: elenco dei saloni per i siti di anteprima, una volta sola
        from . import vetrina_elenco
        vetrina_elenco.leggi_tutti()
        global _ANTEPRIME
        _ANTEPRIME = None
    except Exception as e:
        log.warning("SALONE_ELENCO: %s", str(e)[:200])


def _sotto_pytest() -> bool:
    """12/12: nei test (app importata da pytest) niente lettura vera di AutoScout24 dopo 20 secondi: il preriscaldo
    partiva in ogni test lungo che importa l'app. In produzione pytest non è caricato e non cambia nulla."""
    return "pytest" in sys.modules or bool(os.environ.get("PYTEST_CURRENT_TEST"))


if not _sotto_pytest():
    threading.Thread(target=_preriscalda, daemon=True, name="vetrina_preriscalda").start()


_foto_cache: dict = {}
_foto_byte = 0
_FOTO_MAX = 1_000_000
_FOTO_CACHE_MAX = 40_000_000
_FOTO_TIPI = {"image/jpeg", "image/png", "image/webp", "image/avif"}


async def foto_vetrina(request):
    """Foto degli annunci AutoScout24 con CORS, per usarle come texture 3D nei siti vetrina (solo host AutoScout).
    6/11: niente redirect, solo immagini, massimo 1 MB, cache limitata in byte."""
    from urllib.parse import urlparse
    from starlette.responses import Response
    u = request.query_params.get("u") or ""
    pu = urlparse(u)
    host = (pu.hostname or "").lower()
    if not (pu.scheme == "https" and pu.port in (None, 443) and not pu.username and not pu.password
            and (host.endswith(".autoscout24.net") or host.endswith(".autoscout24.com"))):
        return Response(status_code=400)
    chiave = f"{host}{pu.path}"
    c = _foto_cache.get(chiave)
    if not c:
        import httpx
        from ..collectors.autoscout import UA          # 24/12: mancava, ogni foto rispondeva 502
        try:
            async with httpx.AsyncClient(timeout=20, follow_redirects=False, headers={"User-Agent": UA}) as cl:
                async with cl.stream("GET", f"https://{host}{pu.path}") as r:
                    tipo = (r.headers.get("content-type") or "").split(";")[0].strip().lower()
                    if r.status_code != 200 or tipo not in _FOTO_TIPI:
                        return Response(status_code=502)
                    buf = bytearray()
                    async for pezzo in r.aiter_bytes():
                        buf += pezzo
                        if len(buf) > _FOTO_MAX:
                            return Response(status_code=502)
            c = (bytes(buf), tipo)
            global _foto_byte
            if _foto_byte + len(c[0]) > _FOTO_CACHE_MAX or len(_foto_cache) > 150:   # memoria del web limitata
                _foto_cache.clear()
                _foto_byte = 0
            _foto_cache[chiave] = c
            _foto_byte += len(c[0])
        except Exception:
            return Response(status_code=502)
    return Response(c[0], media_type=c[1], headers={"Access-Control-Allow-Origin": "*", "Cache-Control": "public, max-age=86400",
                                                    "X-Content-Type-Options": "nosniff"})
