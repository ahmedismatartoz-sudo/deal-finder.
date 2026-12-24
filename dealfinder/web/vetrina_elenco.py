"""24/12: legge UNA volta le pagine pubbliche AutoScout24 dei saloni in anteprime_elenco.json (solo slug e link d'annuncio),
per preparare i siti di anteprima. Salva in sito_impostazioni gli slug buoni (vetrina._anteprime li ammette) e scrive nei log
una riga per salone (`SALONE_ELENCO`), senza telefoni né email. Si ferma se AutoScout24 dice di rallentare.

Notte del 24/12, secondo giro (chiesto dal titolare): anche i saloni che un sito ce l'hanno ma scadente (`giudizio_sito`
guarda solo la prima pagina). Chi ha un sito buono o più di AUTO_MAX auto si salta."""
from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path

log = logging.getLogger("vetrina")
CHIAVE = "anteprime_trovate"
BUONI_MAX, AUTO_MIN, AUTO_MAX, PAUSA = 270, 3, 80, 1.5
FILE = Path(__file__).with_name("anteprime_elenco.json")


def slug_da_annuncio(html: str) -> str | None:
    """Il salone di un annuncio: il link alla sua pagina concessionario (quello che compare di più)."""
    trovati = re.findall(r"/concessionari/([a-z0-9][a-z0-9-]{2,90})", html or "")
    return max(set(trovati), key=trovati.count) if trovati else None


RE_TOTALE = re.compile(r"(?:numberOf|total|count)(?:Results|Vehicles|Listings|Items|Offers|Articles)?|"
                       r"(?:results?|listings?|vehicles?|items?)(?:Count|Total)", re.I)


def totale_auto(dati, viste: int = 0) -> int:
    """Quante auto ha davvero il salone (la pagina ne mostra solo 20): il contatore scritto nella pagina, se c'è."""
    trovati = []

    def giro(x, prof=0):
        if prof > 9:
            return
        if isinstance(x, dict):
            for k, v in x.items():
                if isinstance(v, int) and not isinstance(v, bool) and RE_TOTALE.fullmatch(k):
                    trovati.append(v)
                giro(v, prof + 1)
        elif isinstance(x, list):
            for v in x[:40]:
                giro(v, prof + 1)
    giro(((dati or {}).get("props") or {}).get("pageProps"))
    buoni = [v for v in trovati if viste <= v < 5000]
    return min(buoni) if buoni else viste


SOCIAL = re.compile(r"(?:^|\.)(?:facebook|instagram|autoscout24|subito|linktr|paginegialle|google|tiktok)\.")
FERMO = re.compile(r"domain (?:is )?for sale|dominio (?:in vendita|scaduto|registrato)|under construction|in costruzione|"
                   r"coming soon|sito in manutenzione|account suspended|index of /", re.I)


def giudizio_sito(html: str, finale: str) -> tuple[bool, list]:
    """(è scadente?, perché) dalla sola prima pagina. Un motivo grave basta; quelli leggeri devono essere almeno due."""
    l, finale = (html or "").lower(), (finale or "").lower()
    testo = re.sub(r"\s+", " ", re.sub(r"<(script|style)\b.*?</\1>|<[^>]+>", " ", html or "", flags=re.S | re.I)).strip()
    gravi, lievi = [], []
    if SOCIAL.search((re.findall(r"//([^/?#]+)", finale) or [""])[0]):
        gravi.append("solo una pagina social o di annunci")
    if FERMO.search(testo[:3000]) or not l.strip():
        gravi.append("in costruzione o spento")
    if not re.search(r"name\s*=\s*[\"']?viewport", l):
        gravi.append("non si adatta al telefono")
    if "<frameset" in l or ".swf" in l:
        gravi.append("tecnica di vent'anni fa")
    if not finale.startswith("https"):
        lievi.append("collegamento non sicuro")
    anni = [int(a) for a in re.findall(r"(?:©|&copy;|&#169;|copyright)[^<]{0,40}?(20[0-3]\d)", l)]
    if anni and max(anni) <= 2020:
        lievi.append(f"fermo al {max(anni)}")
    if re.search(r"jquery[-./]?1\.\d+", l):
        lievi.append("tecnica vecchia")
    if re.search(r"wixsite\.com|altervista|jimdo|weebly|business\.site|webnode|blogspot", finale):
        lievi.append("indirizzo gratuito")
    if len(testo) < 500 and l.count("<script") < 8:
        lievi.append("quasi vuoto")
    if len(re.findall(r"veicol|usat[oaie]|km ?0|automobil|/auto", l)) < 4 and not re.search(r"€|&euro;", l):
        lievi.append("non fa vedere le auto")
    return bool(gravi) or len(lievi) >= 2, gravi + lievi


def guarda_sito(url: str) -> tuple[bool, list]:
    """La prima pagina del sito del salone (lettore protetto: solo indirizzi pubblici, si presenta per quello che è)."""
    from . import studio_web_leggi as W
    try:
        r = W.scarica(W.indirizzo(url))
        return giudizio_sito(W._decodifica(r["dati"], r["charset"]), r["url"])
    except W.NonLetta as e:
        if e.codice in ("chiusa", "lento", "errore_sito"):
            return False, ["non leggibile"]          # non fa leggere da fuori: non sappiamo com'è, non lo giudichiamo
        return True, ["non si apre"]
    except Exception as e:
        return False, [type(e).__name__]


def riassunto(slug: str, dati) -> dict | None:
    from . import vetrina as V
    s = V._scheda_salone(dati)
    if not s or not s.get("nome"):
        return None
    auto = [a for a in (V._auto(x) for x in V._annunci(dati)) if a and a["foto"]]
    return {"slug": slug, "n": s["nome"], "via": s["via"], "cap": s["cap"], "citta": s["citta"], "sito": s["sito"], "voto": s["voto"],
            "rec": s["recensioni"], "quante": len(auto), "totale": totale_auto(dati, len(auto)), "marche": sorted({a["marca"] for a in auto if a["marca"]})[:12],
            "tipi": sorted({a["carrozzeria"] for a in auto if a["carrozzeria"]})[:8],
            "prezzi": sorted(a["prezzo"] for a in auto if a["prezzo"])[::4][:6], "pres": (s["presentazione"] or "")[:260]}


def _conn():
    from ..db import connect
    return connect()


def gia_letti() -> dict:
    try:
        with _conn() as c:
            r = c.execute("SELECT valore FROM sito_impostazioni WHERE chiave=%s", (CHIAVE,)).fetchone()
        v = (r["valore"] if isinstance(r, dict) else r[0]) if r else None
        return (json.loads(v) if isinstance(v, str) else v) or {}
    except Exception as e:
        log.warning("SALONE_ELENCO archivio non letto: %s", type(e).__name__)
        return {}


def _salva(v: dict) -> None:
    with _conn() as c:
        c.execute("INSERT INTO sito_impostazioni (chiave, valore, aggiornato, da) VALUES (%s, %s::jsonb, now(), 'anteprime') "
                  "ON CONFLICT (chiave) DO UPDATE SET valore=EXCLUDED.valore, aggiornato=now(), da=EXCLUDED.da", (CHIAVE, json.dumps(v)))
        c.commit()


def leggi_tutti() -> None:
    import httpx
    from ..collectors.autoscout import BASE, UA
    from ..collectors.base import next_data
    if not FILE.exists():
        return
    elenco = json.loads(FILE.read_text())
    stato = gia_letti()
    if stato.get("versione") == elenco["versione"] and stato.get("finito"):
        return
    if stato.get("versione") != elenco["versione"]:
        # un elenco nuovo non toglie i saloni di prima: i loro siti di anteprima leggono ancora le foto da qui
        stato = {"versione": elenco["versione"], "fatti": 0, "slug": [], "finito": False,
                 "prima": sorted(set(stato.get("prima") or []) | set(stato.get("slug") or []) | set(elenco.get("ammessi") or []))}
    with httpx.Client(timeout=25, follow_redirects=True, headers={"User-Agent": UA, "Accept-Language": "it-IT,it;q=0.9"}) as c:
        def pagina(url):
            time.sleep(PAUSA)
            r = c.get(url)
            if r.status_code in (403, 429):
                raise RuntimeError(f"AutoScout24 HTTP {r.status_code}")
            return r.text if r.status_code == 200 else ""
        try:
            for k in range(stato["fatti"], len(elenco["saloni"])):
                if len(stato["slug"]) >= BUONI_MAX:
                    break
                i, slugs, ann, *altro = elenco["saloni"][k]
                buono, provati, perche = None, [], []
                if altro and altro[0]:              # ha un sito: si va avanti solo se è scadente
                    scadente, perche = guarda_sito(altro[0])
                    if not scadente:
                        stato["fatti"] = k + 1
                        continue
                if ann:
                    s = slug_da_annuncio(pagina(ann))
                    slugs = ([s] if s else []) + [x for x in slugs if x != s]
                for s in slugs[:3]:
                    provati.append(s)
                    t = pagina(f"{BASE}/concessionari/{s}")
                    buono = riassunto(s, next_data(t) or {}) if t else None
                    if buono:
                        break
                if buono:
                    va = True
                    if buono["sito"] and not perche and buono["quante"] >= AUTO_MIN:
                        va, perche = guarda_sito(buono["sito"])
                    log.warning("SALONE_ELENCO %s", json.dumps({"i": i, **buono, "scadente": va, "perche": perche}, ensure_ascii=False))
                    if buono["quante"] >= AUTO_MIN and va and buono.get("totale", 0) <= AUTO_MAX:
                        stato["slug"].append(buono["slug"])
                stato["fatti"] = k + 1
                if k % 10 == 9:
                    _salva(stato)
            stato["finito"] = True
        except Exception as e:
            log.warning("SALONE_ELENCO fermo al %s: %s", stato["fatti"], str(e)[:160])
    _salva(stato)
    log.warning("SALONE_ELENCO FINE letti=%s buoni=%s finito=%s", stato["fatti"], len(stato["slug"]), stato["finito"])
