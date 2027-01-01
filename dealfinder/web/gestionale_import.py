"""Gestionale Skovo v1 (26/11): importazione dello stock dalla pagina PUBBLICA del salone.

Il commerciante incolla il link della pagina del suo salone su AutoScout24 o Subito; si leggono SOLO gli annunci
pubblici di quella pagina, con i lettori che il progetto ha già (web/vetrina.leggi per AutoScout24,
collectors/subito per Subito), al loro ritmo normale, UNA volta, su richiesta. Nessun accesso con account o password
del commerciante, nessuna pubblicazione: solo lettura di pagine pubbliche. Le schede create restano "bozza" finché
il commerciante non le controlla.

Subito: la pagina del negozio non è mai stata letta da questo progetto in produzione; la lettura qui usa gli stessi
parse_item / items_from_page degli annunci, ma va provata su un negozio vero prima di prometterla ai clienti.
"""
from __future__ import annotations

import logging
import re
from urllib.parse import urlsplit

log = logging.getLogger("gestionale")
MAX_AUTO_IMPORT = 300
MAX_FOTO_IMPORT = 20                 # 01/01: tutte (AutoScout24 ne ha 15 per auto), come gestionale.MAX_FOTO
PAGINE_SUBITO = 10


class LinkNonValido(ValueError):
    pass


def riconosci(link: str) -> tuple[str, str]:
    """(fonte, indirizzo pulito) del link del salone. Solo https, solo AutoScout24 e Subito, solo pagine di salone:
    qualunque altro indirizzo è rifiutato (il server non apre link scelti da fuori)."""
    link = str(link or "").strip()
    if not link.lower().startswith(("http://", "https://")):
        link = "https://" + link
    try:
        u = urlsplit(link)
    except ValueError:
        raise LinkNonValido("Link non valido")
    host = (u.hostname or "").lower()
    if u.username or u.password or u.port not in (None, 443):
        raise LinkNonValido("Link non valido")
    if host in ("www.autoscout24.it", "autoscout24.it"):
        m = re.fullmatch(r"/concessionari/([a-z0-9][a-z0-9-]{1,80})(?:/.*)?", u.path.rstrip("/") or "/")
        if not m or m.group(1) == "regioni":
            raise LinkNonValido("Incolla il link della pagina del salone su AutoScout24 "
                                "(autoscout24.it/concessionari/nome-del-salone)")
        return "autoscout24", f"https://www.autoscout24.it/concessionari/{m.group(1)}"
    if host == "impresapiu.subito.it":
        m = re.fullmatch(r"/shops/([A-Za-z0-9_-]{1,120})(?:/.*)?", u.path.rstrip("/") or "/")
        if not m:
            raise LinkNonValido("Incolla il link della pagina del negozio su Subito (impresapiu.subito.it/shops/...)")
        return "subito", f"https://impresapiu.subito.it/shops/{m.group(1)}"
    if host in ("www.subito.it", "subito.it"):
        m = re.fullmatch(r"/(negozi|shops?)/([A-Za-z0-9_./-]{1,160})", u.path.rstrip("/") or "/")
        if not m or ".." in m.group(2):
            raise LinkNonValido("Incolla il link della pagina del negozio su Subito")
        return "subito", f"https://www.subito.it/{m.group(1)}/{m.group(2)}"
    raise LinkNonValido("Per ora si importa solo da AutoScout24 e Subito: incolla il link della pagina del tuo salone")


def _scheda(fonte: str, sid, marca, modello, versione, anno, km, carburante, cambio, kw, prezzo, descrizione, foto,
            link) -> dict | None:
    from ..core.normalize import norm_fuel, norm_gearbox
    marca, modello = str(marca or "").strip(), str(modello or "").strip()
    if not sid or not marca or not modello:
        return None
    carb = norm_fuel(str(carburante)) if carburante else None
    camb = norm_gearbox(str(cambio)) if cambio else None

    def intero(v, lo, hi):
        try:
            n = int(float(v))
        except (TypeError, ValueError):
            return None
        return n if lo <= n <= hi else None
    return {"origine": fonte, "origine_id": str(sid)[:120], "origine_url": str(link or "")[:500] or None,
            "marca": marca[:60], "modello": modello[:80], "versione": (str(versione or "").strip()[:160] or None),
            "anno": intero(anno, 1950, 2100), "km": intero(km, 0, 1_500_000),
            "carburante": carb if carb in ("benzina", "diesel", "gpl", "metano", "ibrida", "elettrica") else None,
            "cambio": camb if camb in ("manuale", "automatico") else None,
            "potenza_kw": intero(kw, 1, 1500), "prezzo": intero(prezzo, 100, 5_000_000),
            "descrizione": (str(descrizione or "").strip()[:5000] or None),
            "foto": [f for f in (foto or []) if isinstance(f, str) and f.startswith("https://")][:MAX_FOTO_IMPORT]}


def leggi_autoscout(indirizzo: str, leggi=None) -> list[dict]:
    """Le auto della pagina pubblica del salone su AutoScout24 (lettore esistente web/vetrina.leggi: una richiesta
    per pagina di risultati, un secondo di pausa, al massimo 20 pagine)."""
    if leggi is None:
        from .vetrina import leggi
    slug = indirizzo.rstrip("/").rsplit("/", 1)[-1]
    out = []
    for a in leggi(slug)[:MAX_AUTO_IMPORT]:
        s = _scheda("autoscout24", a.get("id"), a.get("marca"), a.get("modello"), a.get("versione"), a.get("anno"),
                    a.get("km"), a.get("carburante"), a.get("cambio"), a.get("kw"), a.get("prezzo"), None,
                    a.get("foto"), a.get("link"))
        if s:
            out.append(s)
    return out


def _annunci_subito(dati) -> list:
    """Gli annunci dentro la pagina del negozio: la lista che il lettore di Subito trova già (items_from_page) oppure,
    se la struttura è diversa, la lista più lunga di oggetti con 'urn' e 'features'."""
    from ..collectors.subito import items_from_page
    trovati = [it for it in items_from_page(dati or {}) if isinstance(it, dict) and it.get("features")]
    if trovati:
        return trovati
    liste = []

    def giro(x, prof=0):
        if prof > 10:
            return
        if isinstance(x, list):
            buoni = [i for i in x if isinstance(i, dict) and (i.get("urn") or i.get("id")) and i.get("features")]
            if buoni:
                liste.append(buoni)
            for i in x:
                giro(i, prof + 1)
        elif isinstance(x, dict):
            for v in x.values():
                giro(v, prof + 1)
    giro(dati)
    return max(liste, key=len) if liste else []


def leggi_subito(indirizzo: str, collector=None) -> list[dict]:
    """Le auto della pagina pubblica del negozio su Subito, con il lettore esistente (SubitoCollector: stesse
    intestazioni e stesse pause tra una pagina e l'altra)."""
    from ..collectors.base import next_data
    from ..collectors.subito import parse_item
    if collector is None:
        from ..collectors.subito import SubitoCollector
        collector = SubitoCollector()
        # Solo richieste dirette, come un lettore normale: qui NON si passa dal servizio che aggira i blocchi
        # (Web Unlocker). Se Subito non risponde al server, l'importazione dice che non è riuscita e basta.
        collector.unlocker_zone = collector.unlocker_key = None
    out, visti = [], set()
    for pag in range(1, PAGINE_SUBITO + 1):
        r = collector._get(indirizzo + (f"?page={pag}" if pag > 1 else ""))
        if getattr(r, "status_code", 0) != 200:
            log.warning("GESTIONALE_IMPORT subito pagina %d: HTTP %s", pag, getattr(r, "status_code", "?"))
            break
        nuovi = 0
        for it in _annunci_subito(next_data(r.text) or {}):
            l = parse_item(it)
            if not l or l.source_id in visti or not l.make:
                continue
            visti.add(l.source_id)
            nuovi += 1
            s = _scheda("subito", l.source_id, str(l.make).title(), l.model, l.version_raw, l.year, l.mileage_km,
                        l.fuel, l.gearbox, l.power_kw, l.price_eur, l.description,
                        [f for f in (_foto_subito(x) for x in l.photos) if f], l.url)
            if s:
                out.append(s)
        if not nuovi or len(out) >= MAX_AUTO_IMPORT:
            break
    return out[:MAX_AUTO_IMPORT]


def _foto_subito(src: str) -> str | None:
    from .foto import candidate_urls
    urls = candidate_urls(src)
    return urls[0] if urls else None


def leggi(fonte: str, indirizzo: str) -> list[dict]:
    return leggi_autoscout(indirizzo) if fonte == "autoscout24" else leggi_subito(indirizzo)


HOST_FOTO = ("autoscout24.net", "autoscout24.com", "autoscout24.it", "sbito.it", "subito.it")


def foto_ammessa(url: str) -> bool:
    """Le foto importate si scaricano solo da AutoScout24 e Subito (https), mai da un indirizzo qualunque."""
    try:
        u = urlsplit(str(url or ""))
    except ValueError:
        return False
    host = (u.hostname or "").lower()
    return (u.scheme == "https" and not u.username and u.port in (None, 443)
            and any(host == h or host.endswith("." + h) for h in HOST_FOTO))
