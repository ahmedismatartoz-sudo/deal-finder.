"""24/12: legge UNA volta le pagine pubbliche AutoScout24 dei saloni in anteprime_elenco.json (solo slug e link d'annuncio),
per preparare i siti di anteprima. Salva in sito_impostazioni gli slug buoni (vetrina._anteprime li ammette) e scrive nei log
una riga per salone (`SALONE_ELENCO`), senza telefoni né email. Si ferma se AutoScout24 dice di rallentare."""
from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path

log = logging.getLogger("vetrina")
CHIAVE = "anteprime_trovate"
BUONI_MAX, AUTO_MIN, PAUSA = 240, 6, 1.5
FILE = Path(__file__).with_name("anteprime_elenco.json")


def slug_da_annuncio(html: str) -> str | None:
    """Il salone di un annuncio: il link alla sua pagina concessionario (quello che compare di più)."""
    trovati = re.findall(r"/concessionari/([a-z0-9][a-z0-9-]{2,90})", html or "")
    return max(set(trovati), key=trovati.count) if trovati else None


def riassunto(slug: str, dati) -> dict | None:
    from . import vetrina as V
    s = V._scheda_salone(dati)
    if not s or not s.get("nome"):
        return None
    auto = [a for a in (V._auto(x) for x in V._annunci(dati)) if a and a["foto"]]
    return {"slug": slug, "n": s["nome"], "via": s["via"], "cap": s["cap"], "citta": s["citta"], "sito": s["sito"], "voto": s["voto"],
            "rec": s["recensioni"], "quante": len(auto), "marche": sorted({a["marca"] for a in auto if a["marca"]})[:12],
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
        stato = {"versione": elenco["versione"], "fatti": 0, "slug": [], "finito": False}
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
                i, slugs, ann = elenco["saloni"][k]
                buono, provati = None, []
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
                    log.warning("SALONE_ELENCO %s", json.dumps({"i": i, **buono}, ensure_ascii=False))
                    if buono["quante"] >= AUTO_MIN and not buono["sito"]:
                        stato["slug"].append(buono["slug"])
                stato["fatti"] = k + 1
                if k % 10 == 9:
                    _salva(stato)
            stato["finito"] = True
        except Exception as e:
            log.warning("SALONE_ELENCO fermo al %s: %s", stato["fatti"], str(e)[:160])
    _salva(stato)
    log.warning("SALONE_ELENCO FINE letti=%s buoni=%s finito=%s", stato["fatti"], len(stato["slug"]), stato["finito"])
