"""AutoScout24 Italia: annunci di PRIVATI in Lombardia (attorno a Milano), letti dalle pagine di ricerca.

Le pagine di AutoScout24 contengono i dati degli annunci in un JSON (__NEXT_DATA__): si legge quello.
Ogni ricerca mostra al massimo 20 pagine da 20 annunci, quindi si divide per fasce di prezzo strette.
Ritmo basso: è un sito pubblico e non va sovraccaricato.

Con AUTOSCOUT_DEBUG=1 nei log compare la struttura del primo annuncio (per adattare la lettura se il sito cambia).
"""
from __future__ import annotations

import json
import logging
import os
import re
from typing import Iterator

from ..core import dati_auto
from ..core.models import Listing
from .base import Collector, next_data

log = logging.getLogger(__name__)
BASE = "https://www.autoscout24.it"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/126.0 Safari/537.36")

# CAP -> provincia (Lombardia), per gli annunci che riportano solo il CAP
CAP_PROVINCE = [("208", "MB"), ("209", "MB"), ("20", "MI"), ("21", "VA"), ("238", "LC"), ("239", "LC"), ("22", "CO"), ("230", "SO"), ("231", "SO"), ("232", "SO"), ("24", "BG"), ("25", "BS"),
                ("268", "LO"), ("269", "LO"), ("26", "CR"), ("27", "PV"), ("46", "MN"),
                ("288", "VB"), ("289", "VB"), ("28", "NO"), ("29", "PC"), ("15", "AL"),
                ("138", "BI"), ("139", "BI"), ("13", "VC"),   # 12/11: Biella (138xx-139xx) prima finiva a Vercelli
                # Ravenna e dintorni
                ("48", "RA"), ("478", "RN"), ("479", "RN"), ("47", "FC"), ("44", "FE"), ("40", "BO"),
                ("41", "MO"), ("42", "RE"), ("43", "PR"), ("61", "PU")]


# Tutta Italia (prime 2 cifre del CAP, provincia principale): solo come ripiego dopo quelle precise sopra
CAP_ITALIA = {"00": "RM", "01": "VT", "02": "RI", "03": "FR", "04": "LT", "05": "TR", "06": "PG", "07": "SS", "08": "NU",
              "09": "CA", "10": "TO", "11": "AO", "12": "CN", "13": "VC", "14": "AT", "15": "AL", "16": "GE", "17": "SV",
              "18": "IM", "19": "SP", "20": "MI", "21": "VA", "22": "CO", "23": "LC", "24": "BG", "25": "BS", "26": "CR",
              "27": "PV", "28": "NO", "29": "PC", "30": "VE", "31": "TV", "32": "BL", "33": "UD", "34": "TS", "35": "PD",
              "36": "VI", "37": "VR", "38": "TN", "39": "BZ", "40": "BO", "41": "MO", "42": "RE", "43": "PR", "44": "FE",
              "45": "RO", "46": "MN", "47": "FC", "48": "RA", "50": "FI", "51": "PT", "52": "AR", "53": "SI", "54": "MS",
              "55": "LU", "56": "PI", "57": "LI", "58": "GR", "59": "PO", "60": "AN", "61": "PU", "62": "MC", "63": "AP",
              "64": "TE", "65": "PE", "66": "CH", "67": "AQ", "70": "BA", "71": "FG", "72": "BR", "73": "LE", "74": "TA",
              "75": "MT", "76": "BT", "80": "NA", "81": "CE", "82": "BN", "83": "AV", "84": "SA", "85": "PZ", "86": "CB",
              "87": "CS", "88": "CZ", "89": "RC", "90": "PA", "91": "TP", "92": "AG", "93": "CL", "94": "EN", "95": "CT",
              "96": "SR", "97": "RG", "98": "ME"}


def province_from_cap(cap: str | None) -> str | None:
    cap = re.sub(r"\D", "", str(cap or ""))
    if len(cap) != 5:
        return None
    for pre, pv in sorted(CAP_PROVINCE, key=lambda x: -len(x[0])):
        if cap.startswith(pre):
            return pv
    return CAP_ITALIA.get(cap[:2])


def _num(v) -> int | None:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return int(v)
    from ..core.normalize import parse_int
    return parse_int(v)


def _year(*vals) -> int | None:
    for v in vals:
        m = re.search(r"(19[89]\d|20[0-3]\d)", str(v or ""))
        if m:
            return int(m.group(1))
    return None


FUEL = {"b": "benzina", "d": "diesel", "l": "gpl", "c": "metano", "e": "elettrica", "2": "ibrida", "3": "ibrida"}


def _senza_telefoni(it: dict) -> dict:
    """Per i log di debug: mai numeri di telefono dei venditori."""
    try:
        it = json.loads(json.dumps(it))
        if isinstance(it.get("seller"), dict):
            it["seller"].pop("phones", None)
        return it
    except Exception:
        return {"id": it.get("id") if isinstance(it, dict) else None}


def righe_commercianti(items) -> tuple[dict, list]:
    """Dai risultati di ricerca: i COMMERCIANTI (mai i privati) con id e ragione sociale, e i loro annunci.
    3/11 (regola del cliente: nessun dato personale del venditore, solo telefono sì/no): i cellulari NON si leggono
    più e non si salvano (un commerciante può essere una ditta individuale); il nome è solo la ragione sociale
    (companyName), mai il nome della persona di contatto."""
    righe, annunci = {}, []
    for it in items or []:
        s = (it or {}).get("seller") or {}
        if not isinstance(s, dict) or str(s.get("type") or "").lower().startswith("priv") or not s.get("id"):
            continue
        d = s.get("dealer") if isinstance(s.get("dealer"), dict) else {}
        nome = d.get("companyName") or s.get("companyName") or ""
        righe[str(s["id"])] = (str(s["id"]), str(nome)[:120])
        veh, loc, trk = it.get("vehicle") or {}, it.get("location") or {}, it.get("tracking") or {}
        annunci.append((str(s["id"]), str(it.get("id")), _num(trk.get("price")), veh.get("make"), veh.get("fuel"),
                        loc.get("city"), province_from_cap(loc.get("zip"))))
    return righe, annunci


_GIA_SALVATI: set = set()
GIA_SALVATI_MAX = 200_000        # 12/11: mercato_nord lo abbassa (memoria del cron mercato, 512 MB)


def _salva_commercianti(items) -> None:
    """22/10 (cliente): i COMMERCIANTI dei risultati di ricerca in commercianti_as24 (id e ragione sociale) e i loro
    annunci. 3/11: senza numeri di telefono (vedi righe_commercianti)."""
    try:
        righe, annunci = righe_commercianti(items)
        # una sola scrittura per commerciante/annuncio per processo (prima: una connessione per ogni pagina)
        if len(_GIA_SALVATI) > GIA_SALVATI_MAX:
            _GIA_SALVATI.clear()
        righe = {k: v for k, v in righe.items() if ("s", k) not in _GIA_SALVATI}
        annunci = [a for a in annunci if ("a", a[0], a[1]) not in _GIA_SALVATI]
        if not righe and not annunci:
            return
        _GIA_SALVATI.update(("s", k) for k in righe)
        _GIA_SALVATI.update(("a", a[0], a[1]) for a in annunci)
        from ..db import connect
        with connect() as conn:
            if righe:
                conn.cursor().executemany(
                    "INSERT INTO commercianti_as24 (seller_id, nome) VALUES (%s,%s) ON CONFLICT (seller_id) DO UPDATE "
                    "SET nome=COALESCE(NULLIF(EXCLUDED.nome, ''), commercianti_as24.nome), cellulari='{}', aggiornato=now()",
                    list(righe.values()))
            if annunci:
                conn.cursor().executemany(
                    "INSERT INTO commercianti_as24_annunci (seller_id, listing_id, prezzo, marca, carburante, comune, prov) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (seller_id, listing_id) DO UPDATE SET prezzo=EXCLUDED.prezzo, visto=now()",
                    annunci)
            conn.commit()
    except Exception as e:
        log.warning("commercianti_as24 non salvati: %s", type(e).__name__)


def parse_item(it: dict) -> Listing | None:
    if not isinstance(it, dict):
        return None
    lid, url = it.get("id"), it.get("url")
    if not lid or not url:
        return None
    veh = it.get("vehicle") or {}
    trk = it.get("tracking") or {}
    loc = it.get("location") or {}
    seller = it.get("seller") or {}
    price = it.get("price") or {}
    details = {str(d.get("iconName") or d.get("ariaLabel") or ""): d.get("data")
               for d in (it.get("vehicleDetails") or []) if isinstance(d, dict)}
    km = _num(trk.get("mileage")) or _num(veh.get("mileageInKm")) or _num(details.get("mileage_road"))
    year = _year(trk.get("firstRegistration"), details.get("calendar"), veh.get("firstRegistration"))
    p = _num(trk.get("price")) or _num(price.get("priceFormatted") if isinstance(price, dict) else price)
    fuel_raw = veh.get("fuel") or details.get("gas_pump") or FUEL.get(str(trk.get("fuelType") or ""))
    gear = veh.get("transmission") or details.get("transmission")
    power = details.get("speedometer") or veh.get("power")
    kw = None
    m = re.search(r"(\d+)\s*kW", str(power or ""), re.I)
    if m:
        kw = int(m.group(1))
    stype = str(seller.get("type") or it.get("customerType") or "").lower()
    seller_type = "privato" if stype.startswith("priv") or stype == "p" else ("commerciante" if stype else "sconosciuto")
    images = [re.sub(r"/\d+x\d+\.(webp|jpg)$", "/720x540.webp", i)
              for i in (it.get("images") or []) if isinstance(i, str) and i.startswith("http")]
    title = " ".join(x for x in (veh.get("make"), veh.get("model"), veh.get("modelVersionInput")) if x) or it.get("title")
    city = loc.get("city")
    # giudizio di prezzo di AutoScout24 (es. "ottimo prezzo"): un segnale in più, non decide da solo
    flags = []
    for lab in (trk.get("priceLabel"), (price or {}).get("priceEvaluation") if isinstance(price, dict) else None,
                it.get("priceLabel"), (it.get("priceRating") or {}).get("rating") if isinstance(it.get("priceRating"), dict) else it.get("priceRating")):
        if lab not in (None, "", {}, []):
            flags.append("as24_prezzo:" + re.sub(r"[^a-z0-9_-]", "", str(lab).lower())[:30])
            break
    # 27/11 sera: coordinate dell'annuncio, se AutoScout24 le manda (location.latitude/longitude o lat/lng)
    from ..core.models import coordinate
    _la, _lo = coordinate((loc.get("latitude"), loc.get("longitude")), (loc.get("lat"), loc.get("lng") or loc.get("lon")))
    return Listing(
        lat=_la, lon=_lo,
        source="autoscout24", source_id=str(lid), url=(BASE + url) if str(url).startswith("/") else str(url),
        title=title, description=it.get("description"),
        make=veh.get("make"), model=veh.get("model"), version_raw=veh.get("modelVersionInput"),
        year=year, mileage_km=km, fuel=fuel_raw, gearbox=gear, power_kw=kw,
        price_raw=str(p) if p else None, price_eur=p, seller_type=seller_type,
        city=city, province=province_from_cap(loc.get("zip")), photos=images[:20], raw=it,
        price_flags=flags, dati_auto=dati_auto.da_autoscout_ricerca(it),
    )


class AutoScoutCollector(Collector):
    source = "autoscout24"
    min_delay_s = 2.0
    max_delay_s = 4.5

    def __init__(self, client=None):
        self._client = client
        self.blocked = False
        self.stop = False            # messo a True da chi raccoglie quando l'obiettivo è raggiunto
        self.visti: set[str] = set()
        self.errori_blocco = 0
        self.incompleta = False
        self.debug = False
        self._debug_done = False
        self.svuota_visti = False    # 12/11: True = già visti solo dentro la fascia (mercato_nord, memoria)
        self.noti = None             # 12/11: pipeline.incrementale.Noti = lettura incrementale (vedi _band_incr)

    @property
    def client(self):
        if self._client is None:
            import httpx
            self._client = httpx.Client(timeout=30, follow_redirects=True, http2=False,
                                        headers={"User-Agent": UA, "Accept-Language": "it-IT,it;q=0.9",
                                                 "Accept": "text/html,application/xhtml+xml"})
        return self._client

    def search_url(self, lo: int, hi: int, page: int, custtype: str | None = None,
                   years: tuple[int, int] | None = None) -> str:
        zip_ = os.environ.get("AUTOSCOUT_CAP", "20121")
        radius = os.environ.get("AUTOSCOUT_RAGGIO", "100")
        custtype = custtype or os.environ.get("AUTOSCOUT_VENDITORI", "P")        # P = privati, D = concessionari
        y0, y1 = years or (int(os.environ.get("ANNO_MINIMO", "2007")), None)
        anni = f"&fregfrom={y0}" + (f"&fregto={y1}" if y1 else "")
        danni = os.environ.get("AUTOSCOUT_DANNEGGIATE", "include")     # include | only (solo incidentate)
        dove = f"&zip={zip_}&zipr={radius}" if zip_ else ""                # senza CAP: tutta Italia
        if os.environ.get("AUTOSCOUT_KM_MAX"):                           # solo auto con pochi km
            dove += f"&kmto={int(os.environ['AUTOSCOUT_KM_MAX'])}"
        if os.environ.get("AUTOSCOUT_CARB"):                             # 2/11: es. "B" = solo benzina
            dove += f"&fuel={os.environ['AUTOSCOUT_CARB']}"
        if os.environ.get("AUTOSCOUT_ADAGE"):                            # solo annunci online da N giorni
            dove += f"&adage={int(os.environ['AUTOSCOUT_ADAGE'])}"
        return (f"{BASE}/lst?atype=C&cy=I&ustate=N%2CU&damaged_listing={danni}&custtype={custtype}"
                f"{dove}&pricefrom={lo}&priceto={hi}{anni}&sort=age&desc=1&page={page}")

    # ---------- raccolta massiva: fasce che si dividono da sole finché ogni ricerca sta sotto il tetto ----------
    TETTO = 400            # AutoScout24 mostra al massimo 20 pagine da 20
    ANNI = [(2007, 2010), (2011, 2013), (2014, 2016), (2017, 2019), (2020, 2030)]

    @staticmethod
    def _total(props: dict) -> int | None:
        for k in ("numberOfResults", "totalResults", "numberOfListings", "resultsCount", "totalCount"):
            v = props.get(k)
            if isinstance(v, (int, float)):
                return int(v)
        for v in props.values():                       # a volte è annidato (es. "searchResults": {...})
            if isinstance(v, dict):
                for k in ("numberOfResults", "totalResults", "numberOfListings"):
                    if isinstance(v.get(k), (int, float)):
                        return int(v[k])
        return None

    def _page(self, url: str):
        """(annunci, totale, ok). ok=False: errore o blocco.
        28/10 (controllo scraper): errori temporanei (429/5xx, rete) si riprovano con attesa crescente invece di
        perdere il resto della fascia; se la pagina non arriva, la fascia viene segnata come incompleta."""
        import time
        r = None
        # 15/12 simulazioni: chi aspetta la risposta davanti allo schermo (Jarvis «cerca in Germania») non può stare
        # fermo per le attese della raccolta (10+20+40+80 s, più 60 s su un 403): con interattivo=True una prova sola
        # e nessuna pausa. La raccolta (interattivo spento) resta com'era.
        interattivo = bool(getattr(self, "interattivo", False))
        for tentativo in range(1 if interattivo else int(os.environ.get("AUTOSCOUT_RIPROVE", "3")) + 1):
            try:
                r = self.client.get(url)
            except Exception as e:
                log.warning("autoscout %s: %s (tentativo %d)", url, str(e)[:120], tentativo + 1)
                r = None
            if r is not None and r.status_code not in (429, 500, 502, 503, 504):
                break
            if r is not None and r.status_code == 429 and self.errori_blocco >= 2:
                break
            if interattivo:
                break
            time.sleep(min(90, 10 * (2 ** tentativo)))
        if r is None:
            self.incompleta = True
            return [], None, False
        if not interattivo:
            self.pause()
        if r.status_code != 200:
            self.incompleta = True
            log.warning("autoscout -> HTTP %s su %s", r.status_code, url)
            if r.status_code in (403, 429):
                self.errori_blocco += 1
                if self.errori_blocco >= 3:
                    self.blocked = True
                    log.error("autoscout: accesso bloccato (HTTP %s), mi fermo", r.status_code)
                elif not interattivo:
                    import time
                    time.sleep(60 * self.errori_blocco)      # pausa lunga e si riprova più piano
            return [], None, False
        self.errori_blocco = 0
        data = next_data(r.text) or {}
        props = (data.get("props") or {}).get("pageProps") or {}
        items = props.get("listings") or []
        if self.debug and not self._debug_done and items:
            self._debug_done = True
            log.info("AUTOSCOUT_DEBUG chiavi pagina=%s totale=%s", list(props)[:40], self._total(props))
            log.info("AUTOSCOUT_DEBUG primo annuncio=%s", json.dumps(_senza_telefoni(items[0]), ensure_ascii=False)[:3000])
        if not items and not data:
            log.warning("autoscout: pagina senza dati (struttura cambiata o blocco) %s", url)
        _salva_commercianti(items)
        return items, self._total(props), True

    def _nota(self, lo, hi, ctype, years, **kw) -> None:
        """25/11: misura della copertura (pipeline/copertura_lettura, solo conteggi; nulla se nessun giro è aperto)."""
        try:
            from ..pipeline import copertura_lettura as CL
            gruppo = f"{os.environ.get('AUTOSCOUT_CAP', '20121')}:{os.environ.get('AUTOSCOUT_RAGGIO', '100')}:{ctype}"
            CL.nota("autoscout24", f"{gruppo}:{lo}-{hi}" + (f":{years[0]}-{years[1]}" if years else ""), gruppo=gruppo, **kw)
        except Exception:
            pass

    def _emit(self, items, ctype: str, seller: str):
        for it in items:
            l = parse_item(it)
            if not l or not l.price_eur or l.source_id in self.visti:
                continue
            self.visti.add(l.source_id)
            l.seller_type = seller                     # deciso dalla ricerca (privati / concessionari): sicuro
            if os.environ.get("AUTOSCOUT_DANNEGGIATE") == "only":
                l.damage_declared, l.problem_search = True, True
            yield l

    def _dividi(self, lo: int, hi: int, years) -> list:
        """Pezzi di una fascia troppo piena: metà di prezzo, poi gli anni, poi metà degli anni (come _band)."""
        if hi - lo >= 100:
            mid = (lo + hi) // 2
            return [(lo, mid, years), (mid + 1, hi, years)]
        if years is None:
            return [(lo, hi, ys) for ys in self.ANNI]
        if years[1] > years[0]:
            y_mid = (years[0] + min(years[1], 2026)) // 2
            if years[0] <= y_mid < years[1]:
                return [(lo, hi, (years[0], y_mid)), (lo, hi, (y_mid + 1, years[1]))]
        return []

    def _band_incr(self, lo: int, hi: int, ctype: str, seller: str, years=None) -> Iterator[Listing]:
        """12/11 lettura incrementale: pagine dal più recente finché K pagine di fila sono già note e invariate
        (pipeline.incrementale). Nessuna divisione preventiva della fascia: servono solo le prime pagine. Se si arriva
        a 20 pagine piene senza trovare il già noto, la fascia si divide e ogni pezzo si legge allo stesso modo."""
        from ..pipeline.incrementale import Arresto
        stop = Arresto(self.noti)
        page = 1
        while not (self.blocked or self.stop):
            items, _total, ok = self._page(self.search_url(lo, hi, page, ctype, years))
            if not ok:
                self._nota(lo, hi, ctype, years, motivo="blocco" if self.blocked or self.errori_blocco else "errore")
                return
            self._nota(lo, hi, ctype, years, pagine=1, letti=len(items), totale=_total if page == 1 else None)
            yield from self._emit(items, ctype, seller)
            if stop.pagina([parse_item(it) for it in items]):
                self._nota(lo, hi, ctype, years, motivo="gia_visto")
                return
            if len(items) < 20:
                self._nota(lo, hi, ctype, years, motivo="fine_risultati")
                return
            if page >= 20:
                pezzi = self._dividi(lo, hi, years)
                if not pezzi:
                    log.warning("autoscout incrementale: fascia %s-%s anni %s con 20 pagine di nuovi, non divisibile", lo, hi, years)
                    self._nota(lo, hi, ctype, years, motivo="tetto_portale")
                    return
                self._nota(lo, hi, ctype, years, motivo="divisa")
                self.noti.conta("fasce_divise")
                for a, b, ys in pezzi:
                    yield from self._band(a, b, ctype, seller, ys)
                return
            page += 1

    def _band(self, lo: int, hi: int, ctype: str, seller: str, years=None) -> Iterator[Listing]:
        if self.blocked or self.stop:
            return
        if getattr(self, "noti", None) is not None:
            yield from self._band_incr(lo, hi, ctype, seller, years)
            return
        items, total, ok = self._page(self.search_url(lo, hi, 1, ctype, years))
        if not ok:
            self._nota(lo, hi, ctype, years, motivo="blocco" if self.blocked or self.errori_blocco else "errore")
            return
        troppi = total is not None and total > self.TETTO
        self._nota(lo, hi, ctype, years, pagine=1, letti=len(items), totale=total,
                   motivo="divisa" if troppi else None)       # "divisa" resta solo se qui sotto si divide davvero
        if troppi:
            if hi - lo >= 100:
                mid = (lo + hi) // 2
                yield from self._band(lo, mid, ctype, seller, years)
                yield from self._band(mid + 1, hi, ctype, seller, years)
                return
            if years is None:
                for ys in self.ANNI:
                    yield from self._band(lo, hi, ctype, seller, ys)
                return
            # 5/11 (controllo scraper): le auto recenti (2020-2030) superavano ancora le 400 in fasce di 60 €
            # (prezzi tondi da concessionario): si divide anno per anno invece di perdere il resto
            if years[1] > years[0]:
                y_mid = (years[0] + min(years[1], 2026)) // 2
                if y_mid >= years[0] and y_mid < years[1]:
                    yield from self._band(lo, hi, ctype, seller, (years[0], y_mid))
                    yield from self._band(lo, hi, ctype, seller, (y_mid + 1, years[1]))
                    return
            log.warning("autoscout: fascia %s-%s anni %s oltre %s risultati (%s): letti solo i primi 400",
                        lo, hi, years, self.TETTO, total)
        yield from self._emit(items, ctype, seller)
        page, last = 1, items
        while len(last) >= 20 and page < 20 and not (self.blocked or self.stop):
            page += 1
            last, _, ok = self._page(self.search_url(lo, hi, page, ctype, years))
            if not ok:
                self._nota(lo, hi, ctype, years, motivo="blocco" if self.blocked or self.errori_blocco else "errore")
                return
            self._nota(lo, hi, ctype, years, pagine=1, letti=len(last))
            yield from self._emit(last, ctype, seller)
        self._nota(lo, hi, ctype, years, motivo="tetto_portale" if troppi or (page >= 20 and len(last) >= 20)
                   else "fine_risultati" if len(last) < 20 else "tempo")
        if total is None and page >= 20 and len(last) >= 20 and hi - lo >= 100:
            # totale non letto ma 20 pagine piene: ce ne sono altri, si divide la fascia
            self._nota(lo, hi, ctype, years, motivo="divisa")
            mid = (lo + hi) // 2
            yield from self._band(lo, mid, ctype, seller, years)
            yield from self._band(mid + 1, hi, ctype, seller, years)

    def search_massiva(self, query: dict) -> Iterator[Listing]:
        self.debug = os.environ.get("AUTOSCOUT_DEBUG") == "1"
        lo, hi = query.get("min_price", 500), query.get("max_price", 40000)
        step = query.get("step", 2000)
        letti_tot = 0
        for ctype, seller in query.get("venditori", [("P", "privato"), ("D", "commerciante")]):
            letti_venditore = 0
            from ..pipeline import passi
            for a in range(lo, hi, step):
                chiave = f"as:{os.environ.get('AUTOSCOUT_CAP', '')}:{os.environ.get('AUTOSCOUT_RAGGIO', '')}:{ctype}:{a}"
                if passi.fatto(chiave):
                    continue
                # 12/11 (memoria del cron mercato): le fasce non si sovrappongono, i già visti servono solo dentro la
                # fascia: prima l'insieme cresceva per tutto il giro (centinaia di migliaia di id)
                if getattr(self, "svuota_visti", False):
                    letti_venditore += len(self.visti)
                    self.visti.clear()
                self.incompleta = False
                yield from self._band(a, min(a + step - 1, hi), ctype, seller)
                if self.blocked or self.stop:
                    break
                if self.incompleta:                      # 28/10: si rilegge al prossimo giro
                    log.warning("autoscout massiva: fascia %s incompleta, non segnata come fatta", chiave)
                    continue
                passi.segna(chiave)
            if getattr(self, "svuota_visti", False):
                letti_venditore += len(self.visti)
                self.visti.clear()
            else:
                letti_venditore = len(self.visti) - letti_tot
            letti_tot += letti_venditore
            log.info("autoscout massiva %s: %d annunci letti", seller, letti_venditore)
            if self.blocked or self.stop:
                break
        log.info("autoscout massiva: %d annunci letti in tutto", letti_tot)

    def search(self, query: dict) -> Iterator[Listing]:
        if query.get("massiva"):
            yield from self.search_massiva(query)
            return
        bands = query.get("price_bands") or [(500, 20000)]
        pages = int(query.get("pages", 20))
        debug = os.environ.get("AUTOSCOUT_DEBUG") == "1"
        tot = 0
        for lo, hi in bands:
            for page in range(1, pages + 1):
                url = self.search_url(lo, hi, page)
                try:
                    r = self.client.get(url)
                except Exception as e:
                    log.warning("autoscout %s: %s", url, str(e)[:120])
                    break
                self.pause()
                if r.status_code != 200:
                    log.warning("autoscout -> HTTP %s su %s", r.status_code, url)
                    if r.status_code in (403, 429):
                        self.blocked = True
                        log.error("autoscout: accesso bloccato (HTTP %s), mi fermo", r.status_code)
                        return
                    break
                data = next_data(r.text) or {}
                props = (data.get("props") or {}).get("pageProps") or {}
                items = props.get("listings") or []
                if debug and tot == 0 and items:
                    log.info("AUTOSCOUT_DEBUG chiavi pagina=%s", list(props)[:40])
                    log.info("AUTOSCOUT_DEBUG primo annuncio=%s", json.dumps(_senza_telefoni(items[0]), ensure_ascii=False)[:3000])
                if not items:
                    if page == 1 and not data:
                        log.warning("autoscout: pagina senza dati (struttura cambiata o blocco) %s", url)
                    break
                for it in items:
                    l = parse_item(it)
                    if l and l.price_eur and lo <= l.price_eur <= hi + 1000:
                        tot += 1
                        yield l
                if len(items) < 20:
                    break
        log.info("autoscout: %d annunci letti", tot)

    def fetch(self, url: str) -> Listing | None:
        r = self.client.get(url)
        if r.status_code != 200:
            return None
        data = next_data(r.text) or {}
        props = (data.get("props") or {}).get("pageProps") or {}
        it = props.get("listingDetails") or props.get("listing")
        return parse_item(it) if isinstance(it, dict) else None
