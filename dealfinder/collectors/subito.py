"""Collettore Subito.it.

Le pagine di Subito contengono i dati degli annunci in un JSON
(__NEXT_DATA__). La lettura è difensiva: cerca i campi per etichetta, così
un piccolo cambio di struttura non rompe tutto. Se la struttura cambia
davvero, il collettore restituisce zero annunci e il pannello
amministratore lo segnala.

DA VERIFICARE al primo avvio reale: percorsi JSON e nomi delle province
nell'indirizzo di ricerca (vedi SUBITO_PROVINCES in config).
"""
from __future__ import annotations

import logging
import re
from typing import Any, Iterator
from collections import Counter


from ..core import dati_auto
from ..core.models import Listing
from ..core.normalize import parse_int
from .base import Collector, find_key, next_data

log = logging.getLogger(__name__)

BASE = "https://www.subito.it"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/129.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "it-IT,it;q=0.9,en;q=0.6",
    "Accept-Encoding": "gzip, deflate",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "sec-ch-ua": '"Chromium";v="129", "Google Chrome";v="129", "Not=A?Brand";v="8"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
}
API_HEADERS = {
    "User-Agent": HEADERS["User-Agent"], "Accept": "application/json", "Accept-Language": "it-IT,it;q=0.9",
    "Accept-Encoding": "gzip, deflate", "X-Subito-Channel": "web",
    "Origin": "https://www.subito.it", "Referer": "https://www.subito.it/",
}
# Interfaccia interna usata dal sito: annunci già strutturati.
# c=2 auto, t=s vendita, r=4 Lombardia, ordinati dal più recente.
API_SEARCH = "https://hades.subito.it/v1/search/items"
REGION_CODES = {"lombardia": 4, "emilia-romagna": int(__import__("os").environ.get("SUBITO_CODICE_EMILIA", "8")),
                "lazio": int(__import__("os").environ.get("SUBITO_CODICE_LAZIO", "11")),   # 1/12: 12 è le MARCHE (log: AN, AP, FM, MC, PU)
                # 3/11: codici già usati dal giro della zona (benzina_mi) e dal tempo reale (_SUB_REGIONI_NOTE)
                "piemonte": int(__import__("os").environ.get("SUBITO_CODICE_PIEMONTE", "2")),
                "liguria": int(__import__("os").environ.get("SUBITO_CODICE_LIGURIA", "3")),
                # 28/11 (Subito 200 km, decisione del cliente): le regioni delle province entro 200 km da Milano. Codici
                # nell'ordine delle regioni di Subito (1 Valle d'Aosta, 2 Piemonte, 3 Liguria, 4 Lombardia, 5 Trentino-
                # Alto Adige, 6 Veneto, 7 Friuli, 8 Emilia-Romagna, 9 Toscana, ... 12 Lazio: 2, 3, 4, 8 e 12 già
                # verificati nei log). Un codice sbagliato non salva niente di sbagliato: gli annunci di altre province
                # si scartano e la lettura completa si ferma alla prima pagina (lettura_completa.subito_fetta)
                "valle-d-aosta": int(__import__("os").environ.get("SUBITO_CODICE_VDA", "1")),
                "trentino-alto-adige": int(__import__("os").environ.get("SUBITO_CODICE_TRENTINO", "5")),
                "veneto": int(__import__("os").environ.get("SUBITO_CODICE_VENETO", "6")),
                "toscana": int(__import__("os").environ.get("SUBITO_CODICE_TOSCANA", "9")),
                # 30/11 (Roma entro 100 km da CG Auto Roma Group): Terni e L'Aquila, codici dall'ordine delle regioni
                # (10 Umbria, 11 Marche, 12 Lazio verificato, 13 Abruzzo)
                "umbria": int(__import__("os").environ.get("SUBITO_CODICE_UMBRIA", "10")),
                "abruzzo": int(__import__("os").environ.get("SUBITO_CODICE_ABRUZZO", "13"))}
# 17/11: codici interni delle province (geo.city.key) visti nei log della raccolta profonda (15-16/11), per regione:
# ripiego quando una provincia non compare nelle prime pagine (_province_keys)
PROVINCE_KEYS_NOTE = {
    4: {"BG": "1", "BS": "2", "CO": "3", "CR": "4", "LC": "5", "LO": "6", "MN": "7", "MI": "8", "MB": "9", "PV": "10",
        "SO": "11", "VA": "12"},                                                       # Lombardia
    2: {"AL": "1", "AT": "2", "BI": "3", "CN": "4", "NO": "5", "TO": "6", "VB": "7", "VC": "8"},   # Piemonte
    # 30/12: Bologna, Ferrara, Forlì-Cesena, Ravenna e Rimini dalla stessa regola alfabetica (MO 4, PR 5, PC 6, RE 8 visti)
    8: {"BO": "1", "FE": "2", "FC": "3", "MO": "4", "PR": "5", "PC": "6", "RA": "7", "RE": "8", "RN": "9"},
    3: {"GE": "1", "IM": "2", "SP": "3", "SV": "4"},                                    # Liguria
    # 28/11 (Subito 200 km): codici DEDOTTI dall'ordine alfabetico dentro la regione (regola valida per tutti quelli
    # visti: Lombardia, Piemonte, Emilia-Romagna, Liguria; Imperia = 2 tra Genova 1 e La Spezia 3). Solo ripiego:
    # il lavoro lettura_subito_200km legge prima i codici dagli annunci; un codice sbagliato si scopre alla prima pagina
    1: {"AO": "1"},                                                                     # Valle d'Aosta
    5: {"TN": "2"},                                                                     # Trentino-Alto Adige (BZ 1)
    6: {"VR": "6", "VI": "7"},                                                          # Veneto (BL PD RO TV VE prima)
    9: {"MS": "6"},                                                                     # Toscana (AR FI GR LI LU prima)
    # 1/12 (Roma, cliente): stanotte la lettura completa di Subito non ha trovato i codici di RM, LT, FR, VT, RI
    # negli annunci; dedotti con la stessa regola alfabetica (Frosinone, Latina, Rieti, Roma, Viterbo)
    11: {"FR": "1", "LT": "2", "RI": "3", "RM": "4", "VT": "5"},                         # Lazio (12 = Marche)
    10: {"PG": "1", "TR": "2"},                                                         # Umbria
    13: {"CH": "1", "AQ": "2", "PE": "3", "TE": "4"},                                   # Abruzzo
}
PROVINCE_CODES = {"milano": "MI", "monza-e-della-brianza": "MB", "bergamo": "BG", "brescia": "BS",
                  "como": "CO", "varese": "VA", "lecco": "LC", "lodi": "LO", "pavia": "PV",
                  "cremona": "CR", "mantova": "MN", "sondrio": "SO",
                  "novara": "NO", "vercelli": "VC", "alessandria": "AL", "piacenza": "PC",
                  "torino": "TO", "asti": "AT", "cuneo": "CN", "biella": "BI",
                  "ravenna": "RA", "forli-cesena": "FC", "rimini": "RN", "ferrara": "FE", "bologna": "BO",
                  "roma": "RM", "latina": "LT", "frosinone": "FR", "viterbo": "VT", "rieti": "RI"}

LABELS = {
    "price": ("prezzo",),
    "year": ("anno", "immatricolazione"),
    "mileage": ("km", "chilometr"),
    "fuel": ("carburante", "alimentazione"),
    "gearbox": ("cambio",),
    "power": ("potenza",),
    "make": ("marca",),
    "model": ("modello",),
    "version": ("versione", "allestimento"),
    "damage": ("condizion", "danneggiat", "incidentat"),
}


def _totale(j) -> int | None:
    """25/11: totale dichiarato dall'interfaccia di ricerca, se c'è (stesse chiavi di pipeline/conta_mercato)."""
    if isinstance(j, dict):
        for k in ("count_all", "total", "count", "total_count", "totalCount", "numberOfResults"):
            v = j.get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                return int(v)
    return None


def search_url(region: str, province: str, max_price: int, page: int, private_only: bool = False) -> str:
    url = f"{BASE}/annunci-{region}/vendita/auto/{province}/?pe={max_price}&o={page}"
    if private_only:
        url += "&advt=0"
    return url


def _features(item: dict) -> dict[str, str]:
    """Normalizza le caratteristiche in {etichetta_minuscola: valore}."""
    out: dict[str, str] = {}
    feats = item.get("features") or {}
    seq = feats.values() if isinstance(feats, dict) else feats
    for f in seq:
        if not isinstance(f, dict):
            continue
        label = str(f.get("label") or f.get("uri") or "").lower()
        vals = f.get("values") or []
        # Blocco "Auto" (uri /car): contiene marca, modello e versione, ognuno con la sua etichetta
        if f.get("type") == "pack" and vals and isinstance(vals[0], dict) and vals[0].get("label"):
            for v in vals:
                if isinstance(v, dict) and v.get("label") and v.get("value") is not None:
                    out[str(v["label"]).lower()] = str(v["value"])
                    if v.get("group_label"):
                        out[str(v["label"]).lower() + "_gruppo"] = str(v["group_label"])
            continue
        if vals and isinstance(vals[0], dict):
            value = vals[0].get("value") or vals[0].get("key")
        else:
            value = f.get("value")
        if label and value is not None:
            out[label] = str(value)
    return out


def _pick(feats: dict[str, str], key: str) -> str | None:
    for label, value in feats.items():
        if any(tok in label for tok in LABELS[key]):
            return value
    return None


def _photos(item: dict) -> list[str]:
    urls = []
    for img in item.get("images") or []:
        if isinstance(img, dict):
            base = img.get("cdnBaseUrl") or img.get("url") or img.get("uri")
            if base:
                urls.append(base if "?" in base else base + "?rule=gallery-desktop-2x-auto")
        elif isinstance(img, str):
            urls.append(img)
    return urls


def parse_item(item: dict) -> Listing | None:
    """Da un oggetto annuncio di Subito a Listing."""
    urn = item.get("urn") or item.get("id")
    url = (item.get("urls") or {}).get("default") or item.get("url")
    if not urn or not url:
        return None
    feats = _features(item)
    geo = item.get("geo") or {}
    advertiser = item.get("advertiser") or {}
    adv_type = advertiser.get("type") if isinstance(advertiser, dict) else None
    seller = {0: "privato", 1: "commerciante", "0": "privato", "1": "commerciante"}.get(adv_type, "sconosciuto")
    if advertiser.get("company") is True:
        seller = "commerciante"

    power_raw = _pick(feats, "power")
    power_kw = None
    if power_raw:
        m = re.search(r"(\d+)\s*kw", power_raw, re.I)
        power_kw = int(m.group(1)) if m else None
        if power_kw is None:
            m = re.search(r"(\d+)\s*(cv|hp)", power_raw, re.I)
            power_kw = round(int(m.group(1)) * 0.7355) if m else None

    if power_kw is None:
        m = re.search(r"(\d{2,3})\s*(cv|hp)\b", _pick(feats, "version") or "", re.I)
        power_kw = round(int(m.group(1)) * 0.7355) if m else None

    year_raw = _pick(feats, "year")
    year = None
    if year_raw:
        m = re.search(r"(19|20)\d{2}", year_raw)
        year = int(m.group(0)) if m else None

    damage_raw = (_pick(feats, "damage") or "").lower()

    listing = Listing(
        source="subito",
        source_id=str(urn),
        url=url,
        title=item.get("subject"),
        description=item.get("body"),
        make=_pick(feats, "make"),
        model=feats.get("modello_gruppo") or _pick(feats, "model"),
        version_raw=_pick(feats, "version"),
        year=year,
        mileage_km=parse_int(_pick(feats, "mileage")),
        fuel=_pick(feats, "fuel"),
        gearbox=_pick(feats, "gearbox"),
        power_kw=power_kw,
        price_raw=_pick(feats, "price"),
        price_eur=parse_int(_pick(feats, "price")),
        seller_type=seller,
        city=(geo.get("town") or {}).get("value") if isinstance(geo.get("town"), dict) else None,
        province=((geo.get("city") or {}).get("short_name") or (geo.get("city") or {}).get("shortName"))
        if isinstance(geo.get("city"), dict) else None,
        region=(geo.get("region") or {}).get("value") if isinstance(geo.get("region"), dict) else None,
        photos=_photos(item),
        damage_declared=True if ("danneg" in damage_raw or "incident" in damage_raw) else None,
        raw=item, dati_auto=dati_auto.da_subito(item),
    )
    # 27/11 sera: coordinate del comune dell'annuncio, se Subito le manda (geo.map o geo.town), per la distanza sul sito
    from ..core.models import coordinate
    _m = geo.get("map") if isinstance(geo.get("map"), dict) else {}
    _t = geo.get("town") if isinstance(geo.get("town"), dict) else {}
    listing.lat, listing.lon = coordinate((_m.get("latitude"), _m.get("longitude")),
                                          (_t.get("latitude"), _t.get("longitude")),
                                          (geo.get("latitude"), geo.get("longitude")))
    return listing


def items_from_page(data: dict) -> list[dict]:
    lst = find_key(data, "list", "items")
    out: list[dict] = []
    if isinstance(lst, list):
        for entry in lst:
            if isinstance(entry, dict):
                out.append(entry.get("item") if isinstance(entry.get("item"), dict) else entry)
    return out


class SubitoCollector(Collector):
    source = "subito"

    def __init__(self, client=None, proxy: str | None = None):
        import os

        if client is None:
            import httpx
            client = httpx.Client(headers=HEADERS, timeout=30, follow_redirects=True, proxy=proxy)
        self.client = client
        self.errori = 0              # 12/11 ricontrollo: pagine di ricerca non lette (chi chiama sa che la lettura è incompleta)
        self.noti = None             # 12/11: pipeline.incrementale.Noti = ci si ferma al già visto (search_recenti, _fascia)
        # Subito blocca le richieste dai server cloud (HTTP 403): se configurato,
        # le pagine passano dal Web Unlocker di Bright Data (stesso account dello scraper Facebook).
        self.unlocker_zone = os.environ.get("BRIGHTDATA_UNLOCKER_ZONE")
        self.unlocker_key = os.environ.get("BRIGHTDATA_API_KEY")
        if self.unlocker_zone and self.unlocker_key:
            self.min_delay_s, self.max_delay_s = 1.0, 2.5   # il ritmo lo gestisce il fornitore

    def _get(self, url: str):
        if self.unlocker_zone and self.unlocker_key:
            r = self.client.post("https://api.brightdata.com/request",
                                 headers={"Authorization": f"Bearer {self.unlocker_key}"},
                                 json={"zone": self.unlocker_zone, "url": url, "format": "raw", "country": "it"},
                                 timeout=120)
            if r.headers.get("x-brd-error"):
                log.warning("unlocker: %s per %s", r.headers.get("x-brd-error")[:200], url)
        else:
            r = self.client.get(url)
        self.pause()
        return r

    # 3/11: un 429/5xx o un errore di rete su UNA pagina dell'interfaccia di ricerca chiudeva tutta la lettura della
    # regione (search_recenti) o della fascia (_deep): auto perse e numeri molto diversi da un giro all'altro.
    # Ora si riprova con attesa crescente; se la pagina non arriva, tutto come prima (ultima risposta o eccezione).
    API_RIPROVE = 3
    API_ATTESE = (5, 15, 40)          # secondi
    API_DA_RIPROVARE = (429, 500, 502, 503, 504)

    def _dormi(self, s: float) -> None:
        import time
        time.sleep(s)

    def _api(self, params: dict):
        r, errore = None, None
        for t in range(self.API_RIPROVE + 1):
            try:
                r, errore = self.client.get(API_SEARCH, headers=API_HEADERS, params=params), None
            except Exception as e:
                r, errore = None, e
            code = getattr(r, "status_code", None)
            if r is not None and code not in self.API_DA_RIPROVARE:
                return r
            if t < self.API_RIPROVE:
                attesa = self.API_ATTESE[min(t, len(self.API_ATTESE) - 1)]
                log.warning("subito api: %s (start=%s), riprovo tra %ss (tentativo %d)",
                            f"HTTP {code}" if r is not None else str(errore)[:120], params.get("start"), attesa, t + 2)
                self._dormi(attesa)
        if r is not None:
            return r
        raise errore

    @staticmethod
    def _data_annuncio(it: dict) -> str | None:
        """Data con cui Subito ordina i risultati ('display', aggiornata quando l'annuncio torna in cima): prima si
        prendeva la PRIMA data qualsiasi di 'dates', che poteva essere un'altra (es. la scadenza)."""
        import json as _json
        dates = it.get("dates") or {}
        cand = dates.get("display") if isinstance(dates, dict) else None
        m = re.search(r"(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})", str(cand)) if cand else None
        if not m:
            m = re.search(r"(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})", _json.dumps(dates, default=str))
        return f"{m.group(1)} {m.group(2)}" if m else None

    def search_recenti(self, region: str, provinces: list[str], dal: str, max_pages: int = 80) -> Iterator[Listing]:
        """Annunci pubblicati da "dal" (es. '2026-10-15 00:00') in poi: la regione dal più recente, fino alla data."""
        wanted = {p.upper() for p in provinces}
        reg = REGION_CODES.get(region, None)
        if reg is None:
            reg = self._trova_regione(wanted, 100) or 4
        letti = tenuti = 0
        from ..pipeline.incrementale import Arresto
        stop = Arresto(self.noti) if getattr(self, "noti", None) is not None else None
        from ..pipeline import copertura_lettura as CL       # 25/11: misura della copertura (solo conteggi)
        ric, motivo = f"recenti:{region}", "tetto_pagine"
        for page in range(max_pages):
            r = self._api({"c": 2, "r": reg, "t": "s", "lim": 100, "start": page * 100, "sort": "datedesc"})
            self.pause()
            if r.status_code != 200:
                log.warning("subito recenti %s: HTTP %s a pagina %s", region, r.status_code, page)
                self.errori = getattr(self, "errori", 0) + 1
                motivo = CL.motivo_http(r.status_code)
                break
            try:
                j = r.json() or {}
                ads = j.get("ads") or []
            except Exception as e:
                log.warning("subito recenti %s: risposta non leggibile a pagina %s (%s)", region, page, str(e)[:100])
                self.errori = getattr(self, "errori", 0) + 1
                motivo = "errore"
                break
            CL.nota("subito", ric, gruppo="recenti", pagine=1, letti=len(ads), totale=_totale(j) if page == 0 else None)
            if not ads:
                motivo = "fine_risultati"
                break
            vecchi = 0
            pagina = []
            for it in ads:
                quando = self._data_annuncio(it) if isinstance(it, dict) else None
                if quando and quando < dal:
                    vecchi += 1
                    continue
                listing = parse_item(it)
                if not listing:
                    continue
                pagina.append(listing)
                letti += 1
                if listing.province and listing.province.upper() not in wanted:
                    continue
                tenuti += 1
                yield listing
            if vecchi >= len(ads) * 0.8:
                motivo = "data"
                break
            if stop is not None and stop.pagina(pagina):
                motivo = "gia_visto"
                break                    # 12/11 lettura incrementale: K pagine di fila già viste e invariate
        CL.nota("subito", ric, gruppo="recenti", motivo=motivo)
        log.info("subito recenti %s dal %s: %d letti, %d nelle province", region, dal, letti, tenuti)

    def search(self, query: dict) -> Iterator[Listing]:
        """query: {region, provinces[], max_price, max_pages}. Usa l'interfaccia interna (100 annunci
        per pagina, dal più recente) e filtra per provincia e prezzo; se non risponde, ripiega sulle pagine web."""
        wanted = {PROVINCE_CODES.get(p, p.upper()[:2]) for p in query["provinces"]}
        region = REGION_CODES.get(query.get("region", "lombardia"), 4)
        lim, seen = 100, 0
        for page in range(query.get("max_pages", 20)):
            r = self._api({"c": 2, "r": region, "t": "s", "lim": lim, "start": page * lim, "sort": "datedesc"})
            self.pause()
            if r.status_code != 200:
                log.warning("subito api -> HTTP %s (pagina %s): ripiego sulle pagine web", r.status_code, page)
                yield from self._search_html(query)
                return
            j = r.json() or {}
            ads = j.get("ads") or []
            from ..pipeline import copertura_lettura as CL       # 25/11: misura della copertura (solo conteggi)
            CL.nota("subito", f"recenti:{query.get('region', 'lombardia')}", gruppo="recenti", pagine=1, letti=len(ads),
                    totale=_totale(j) if page == 0 else None,
                    motivo="fine_risultati" if len(ads) < lim else "tetto_pagine")
            if not ads:
                break
            if page == 0 and __import__("os").environ.get("SUBITO_DEBUG") == "1":
                import json as _json
                a0 = ads[0]
                log.info("SUBITO_DEBUG geo=%s advertiser=%s dates=%s features=%s",
                         _json.dumps(a0.get("geo"))[:600], _json.dumps(a0.get("advertiser"))[:300],
                         _json.dumps(a0.get("dates"))[:200], _json.dumps(a0.get("features"))[:1500])
            for it in ads:
                listing = parse_item(it)
                if not listing:
                    continue
                seen += 1
                if wanted and listing.province and listing.province.upper() not in wanted:
                    continue
                if listing.price_eur is not None and listing.price_eur > query["max_price"]:
                    continue
                yield listing
            if len(ads) < lim:
                break
        log.info("subito api: %d annunci letti", seen)
        # Raccolta profonda: SOLO le province volute (Milano e dintorni), una per una, divise in
        # fasce di prezzo, così si leggono quasi tutti gli annunci attivi e non solo i più recenti.
        if query.get("price_bands"):
            yield from self._deep(query, wanted, region, lim)
        # Ricerca dedicata alle auto economiche (ps/pe = prezzo minimo/massimo; filtrate comunque qui)
        n_cheap = 0
        for page in range(query.get("cheap_pages", 0)):
            r = self.client.get(API_SEARCH, headers=API_HEADERS,
                                params={"c": 2, "r": region, "t": "s", "ps": 500, "pe": 2500, "lim": lim,
                                        "start": page * lim, "sort": "datedesc"})
            self.pause()
            if r.status_code != 200:
                break
            ads = (r.json() or {}).get("ads") or []
            for it in ads:
                listing = parse_item(it)
                if not listing or not listing.price_eur or not 500 <= listing.price_eur <= 2500:
                    continue
                if listing.province and listing.province.upper() not in wanted:
                    continue
                n_cheap += 1
                yield listing
            if len(ads) < lim:
                break
        if query.get("cheap_pages"):
            log.info("subito ricerca economiche: %d annunci 500-2.500 € nelle province", n_cheap)
        # Ricerche mirate ad auto incidentate o guaste
        for kw in query.get("problem_keywords") or []:
            n_kw = 0
            for page in range(query.get("problem_pages", 2)):
                r = self.client.get(API_SEARCH, headers=API_HEADERS,
                                    params={"c": 2, "r": region, "t": "s", "q": kw, "lim": lim,
                                            "start": page * lim, "sort": "datedesc"})
                self.pause()
                if r.status_code != 200:
                    break
                ads = (r.json() or {}).get("ads") or []
                for it in ads:
                    listing = parse_item(it)
                    if not listing:
                        continue
                    if listing.province and listing.province.upper() not in wanted:
                        continue
                    if listing.price_eur is not None and listing.price_eur > query["max_price"]:
                        continue
                    listing.problem_search = True
                    n_kw += 1
                    yield listing
                if len(ads) < lim:
                    break
            log.info("subito ricerca '%s': %d annunci nelle province", kw, n_kw)

    def search_parole(self, parole: list[str], bands: list[tuple[int, int]], max_pagine: int = 50,
                      regione: str | None = None) -> Iterator[Listing]:
        """Tutta Italia: annunci che contengono le parole (es. incidentata), fascia di prezzo per fascia."""
        lim, visti = 100, set()
        for kw in parole:
            n_kw = 0
            for ps, pe in bands:
                for page in range(max_pagine):
                    params = {"c": 2, "t": "s", "q": kw, "ps": ps, "pe": pe, "lim": lim,
                              "start": page * lim, "sort": "datedesc"}
                    if regione:
                        params["r"] = regione                  # solo quella regione (es. Lombardia)
                    r = self.client.get(API_SEARCH, headers=API_HEADERS, params=params)
                    self.pause()
                    if r.status_code != 200:
                        log.warning("subito parole '%s' %s-%s: HTTP %s", kw, ps, pe, r.status_code)
                        break
                    ads = (r.json() or {}).get("ads") or []
                    for it in ads:
                        listing = parse_item(it)
                        if not listing or listing.source_id in visti:
                            continue
                        visti.add(listing.source_id)
                        listing.problem_search = True
                        n_kw += 1
                        yield listing
                    if len(ads) < lim:
                        break
            log.info("subito parole '%s': %d annunci nuovi in tutta Italia", kw, n_kw)

    def _province_keys(self, region: int, wanted: set, lim: int) -> dict:
        """Codice interno di Subito per ogni provincia (es. Milano = 8), letto dagli annunci.
        17/11 (copertura): una provincia piccola che non compare nelle prime 10 pagine (es. VB il 16/11 alle 19:08)
        veniva SALTATA dalla lettura profonda; ora si usa il codice già visto nei log (PROVINCE_KEYS_NOTE, codici in
        ordine alfabetico dentro la regione) per le province mancanti della regione."""
        keys: dict = {}
        visti: Counter = Counter()
        annunci = 0
        for page in range(10):
            r = self._api({"c": 2, "r": region, "t": "s", "lim": lim, "start": page * lim, "sort": "datedesc"})
            self.pause()
            if r.status_code != 200:
                log.warning("subito: codici province regione %s, risposta %s", region, r.status_code)
                break
            for it in (r.json() or {}).get("ads") or []:
                annunci += 1
                city = ((it.get("geo") or {}).get("city") or {})
                sn, key = (city.get("short_name") or "").upper(), city.get("key")
                visti[f"{sn}={key}"] += 1
                if sn in wanted and key:
                    keys[sn] = key
            if wanted <= set(keys):
                break
        if not wanted <= set(keys):
            # 1/12: diagnosi (stanotte Roma senza codici): cosa c'era davvero negli annunci della regione
            log.warning("subito: codici province regione %s mancanti %s; annunci %d, visti %s", region,
                        sorted(wanted - set(keys)), annunci, dict(visti.most_common(12)))
        note = PROVINCE_KEYS_NOTE.get(int(region)) if str(region).isdigit() else None
        if note and (keys or annunci):     # solo se la regione risponde (con un codice regione sbagliato: niente)
            for sn in sorted(wanted - set(keys)):
                if sn in note:
                    keys[sn] = note[sn]
                    log.info("subito: codice provincia %s non visto negli annunci, uso quello noto %s", sn, note[sn])
        return keys

    def _controlla_codice(self, region, key, sn: str, pagina: list) -> None:
        """17/11 (giudice): se il codice provincia (anche quello noto di PROVINCE_KEYS_NOTE) restituisce annunci di
        un'ALTRA provincia lo si scrive nei log, una volta per codice (gli annunci fuori provincia si scartano già)."""
        fatti = self.__dict__.setdefault("_codici_controllati", set())
        if (region, key) in fatti:
            return
        fatti.add((region, key))
        altre = Counter((l.province or "").upper() for l in pagina
                        if l.province and l.province.upper() != str(sn).upper())
        if altre:
            log.warning("subito: il codice provincia %s=%s (regione %s) restituisce annunci di altre province %s "
                        "(%d su %d nella 1ª pagina)", sn, key, region, dict(altre.most_common(3)),
                        sum(altre.values()), len(pagina))

    def _trova_regione(self, wanted: set, lim: int) -> int | None:
        """Codice regione di Subito non noto (es. Lazio): si prova 1..21 e si tiene quello con annunci delle province volute."""
        for reg in range(1, 22):
            r = self.client.get(API_SEARCH, headers=API_HEADERS,
                                params={"c": 2, "r": reg, "t": "s", "lim": lim, "start": 0, "sort": "datedesc"})
            self.pause()
            if r.status_code != 200:
                continue
            for it in (r.json() or {}).get("ads") or []:
                sn = (((it.get("geo") or {}).get("city") or {}).get("short_name") or "").upper()
                if sn in wanted:
                    log.info("subito: codice regione trovato %s per %s", reg, sorted(wanted))
                    return reg
        return None

    def _deep(self, query: dict, wanted: set, region: int, lim: int) -> Iterator[Listing]:
        keys = self._province_keys(region, wanted, lim)
        if not keys:
            reg = self._trova_regione(wanted, lim)
            if reg and reg != region:
                region = reg
                keys = self._province_keys(region, wanted, lim)
        log.info("subito raccolta profonda: codici province %s", keys)
        missing = wanted - set(keys)
        if missing:
            log.warning("subito: codice non trovato per %s (saltate nella raccolta profonda)", sorted(missing))
        band_pages = query.get("band_pages", 30)
        for sn, key in sorted(keys.items()):
            tot = {"letti": 0, "tenuti": 0}
            from ..pipeline import passi
            for ps, pe in query["price_bands"]:
                chiave = f"sub:{region}:{sn}:{ps}-{pe}"
                if passi.fatto(chiave):
                    continue
                esito = {"ok": True}
                try:
                    yield from self._fascia(region, key, sn, ps, pe, band_pages, lim, wanted, set(), 0, tot, esito)
                except Exception as e:
                    # 3/11: prima un errore (rete, risposta non leggibile) chiudeva TUTTA la regione; ora solo la fascia
                    log.warning("subito %s fascia %s-%s: %s (fascia saltata, si continua)", sn, ps, pe, str(e)[:150])
                    esito["ok"] = False
                if esito["ok"]:
                    passi.segna(chiave)
                else:
                    self.errori = getattr(self, "errori", 0) + 1
            log.info("subito raccolta profonda %s: %d letti, %d tenuti (sotto %s €)", sn, tot["letti"], tot["tenuti"],
                     query["price_bands"][-1][1])

    # 3/11: una fascia (provincia + prezzo) che riempie tutte le pagine permesse ha altri annunci oltre l'ultima pagina:
    # prima si perdevano in silenzio (giro della zona: 10 pagine = 1.000 auto per fascia da 1.000 €, Milano ne ha di
    # più). Ora la fascia si divide in due metà, rilette da capo (i doppioni si saltano), fino a FASCIA_DIVISIONI volte.
    FASCIA_DIVISIONI = 4          # al massimo 16 pezzi per fascia
    FASCIA_MINIMA = 100           # euro: sotto questa larghezza non si divide più
    FASCIA_PAGINE_EXTRA = 400     # pagine in più (divisioni) per giro al massimo: circa 10-15 minuti

    def _fascia(self, region, key, sn, ps, pe, pages, lim, wanted, visti: set, livello: int, tot: dict,
                esito: dict) -> Iterator[Listing]:
        piena = False
        from ..pipeline.incrementale import Arresto
        stop = Arresto(self.noti) if getattr(self, "noti", None) is not None else None
        from ..pipeline import copertura_lettura as CL           # 25/11: misura della copertura (solo conteggi)
        ric = f"{sn}:{ps}-{pe}"
        for page in range(pages):
            r = self._api({"c": 2, "r": region, "ci": key, "t": "s", "ps": ps, "pe": pe,
                           "lim": lim, "start": page * lim, "sort": "datedesc"})
            self.pause()
            if r.status_code != 200:
                log.warning("subito %s fascia %s-%s: HTTP %s", sn, ps, pe, r.status_code)
                esito["ok"] = False
                CL.nota("subito", ric, gruppo=sn, motivo=CL.motivo_http(r.status_code))
                return
            j = r.json() or {}
            ads = j.get("ads") or []
            CL.nota("subito", ric, gruppo=sn, pagine=1, letti=len(ads), totale=_totale(j) if page == 0 else None)
            pagina = []
            for it in ads:
                listing = parse_item(it)
                if listing:
                    pagina.append(listing)
                if not listing or listing.source_id in visti:
                    continue
                visti.add(listing.source_id)
                tot["letti"] += 1
                if listing.province and listing.province.upper() not in wanted:
                    continue          # il filtro per provincia non ha funzionato: si scarta qui
                tot["tenuti"] += 1
                yield listing
            if page == 0 and pagina:
                self._controlla_codice(region, key, sn, pagina)
            if len(ads) < lim:
                CL.nota("subito", ric, gruppo=sn, motivo="fine_risultati")
                return
            if stop is not None and stop.pagina(pagina):
                CL.nota("subito", ric, gruppo=sn, motivo="gia_visto")
                return                # 12/11 lettura incrementale: il resto della fascia è già visto e invariato
            piena = page == pages - 1
        if not piena:
            return
        CL.nota("subito", ric, gruppo=sn, motivo="tetto_pagine")     # diventa "divisa" se qui sotto si divide
        if livello >= self.FASCIA_DIVISIONI or pe - ps < self.FASCIA_MINIMA:
            log.warning("subito %s fascia %s-%s: ancora piena dopo %d pagine, letti solo i più recenti", sn, ps, pe, pages)
            return
        # 3/11: tetto alle pagine in più per giro (il giro del cron ha già poco tempo prima del limite di 12 ore)
        extra = getattr(self, "_pagine_extra", 0)
        if extra >= self.FASCIA_PAGINE_EXTRA:
            log.warning("subito %s fascia %s-%s piena: tetto di %d pagine in più raggiunto, letti solo i più recenti",
                        sn, ps, pe, self.FASCIA_PAGINE_EXTRA)
            return
        self._pagine_extra = extra + 2 * pages
        CL.nota("subito", ric, gruppo=sn, motivo="divisa")
        mid = (ps + pe) // 2
        log.info("subito %s fascia %s-%s piena: divisa in %s-%s e %s-%s", sn, ps, pe, ps, mid, mid, pe)
        yield from self._fascia(region, key, sn, ps, mid, pages, lim, wanted, visti, livello + 1, tot, esito)
        yield from self._fascia(region, key, sn, mid, pe, pages, lim, wanted, visti, livello + 1, tot, esito)

    def _search_html(self, query: dict) -> Iterator[Listing]:
        for province in query["provinces"]:
            for page in range(1, query.get("max_pages", 20) + 1):
                url = search_url(query["region"], province, query["max_price"], page,
                                 query.get("private_only", False))
                r = self._get(url)
                if r.status_code != 200:
                    log.warning("subito %s -> HTTP %s", url, r.status_code)
                    break
                data = next_data(r.text)
                if not data:
                    log.warning("subito: dati pagina non trovati (%s)", url)
                    break
                items = items_from_page(data)
                if not items:
                    break
                for it in items:
                    listing = parse_item(it)
                    if listing:
                        if not listing.province:
                            listing.province = PROVINCE_CODES.get(province, province)
                        yield listing

    def fetch(self, url: str) -> Listing | None:
        """None SOLO se l'annuncio non esiste più (404/410 o rimando alla ricerca).
        Se la pagina c'è ma non si riesce a leggerla, l'annuncio è considerato ancora attivo."""
        r = self._get(url)
        if r.status_code in (404, 410):
            return None
        if r.status_code != 200:
            raise RuntimeError(f"subito HTTP {r.status_code} per {url}")
        final = str(getattr(r, "url", url))
        # 3/11: con il Web Unlocker l'indirizzo della risposta è quello di Bright Data, non di Subito: non è un
        # rimando alla ricerca (prima ogni annuncio controllato così risultava "scomparso")
        via_unlocker = bool(self.unlocker_zone and self.unlocker_key)
        if not via_unlocker and final.rstrip("/") != url.rstrip("/") and ".htm" not in final:
            return None          # rimandato a una pagina di ricerca: annuncio rimosso
        data = next_data(r.text)
        item: Any = find_key(data, "ad", "item") if data else None
        if isinstance(item, dict):
            parsed = parse_item(item)
            if parsed:
                return parsed
        return Listing(source="subito", source_id=url, url=url)
