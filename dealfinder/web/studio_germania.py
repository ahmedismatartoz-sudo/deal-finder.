"""Skovo Studio: motore di ricerca auto in Germania (AutoScout24, cy=D) con il conto dell'import in Italia.

Per ogni annuncio tedesco: prezzo in Germania + costi di import (trasporto, pratiche di nazionalizzazione, IPT dai kW)
confrontato con il prezzo giusto in Italia (il mercato raccolto da Skovo, assistente.prezzo_mercato).
Guadagno = prezzo giusto in Italia − prezzo in Germania − costi di import. Valori indicativi: l'assistente lo dice.

Costi predefiniti (cambiabili per salone in studio_impostazioni.germania):
  trasporto 900 €, nazionalizzazione (collaudo/omologazione, targhe, agenzia) 750 €, IPT secondo i kW.
IVA: se l'annuncio è di un commerciante con IVA esposta ("MwSt. ausweisbar"), un salone italiano compra senza IVA
tedesca (cessione intracomunitaria): lo segnaliamo, il conto resta sul prezzo pieno (prudente).
Il server legge AutoScout24 dal suo IP (come la raccolta di Skovo); nei test la lettura si sostituisce (leggi=...).
"""
from __future__ import annotations

import logging
import os
import re
import time
from datetime import datetime

log = logging.getLogger("studio")

COSTI_PREDEFINITI = {"trasporto": 900, "nazionalizzazione": 750}
CACHE_ORE = 6
PAGINE_MAX = 3
CARBURANTI = {"benzina": "B", "diesel": "D", "gpl": "L", "metano": "C", "elettrica": "E", "ibrida": "2"}
CAMBI = {"manuale": "M", "automatico": "A"}
SINONIMI_MARCA = {"mercedes": "mercedes-benz", "vw": "volkswagen", "land rover": "land-rover", "alfa": "alfa-romeo",
                  "alfa romeo": "alfa-romeo", "aston martin": "aston-martin", "rolls royce": "rolls-royce"}


def slug(s: str | None) -> str:
    s = str(s or "").strip().lower()
    s = SINONIMI_MARCA.get(s, s)
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def url_ricerca(a: dict, pagina: int = 1, con_modello: bool = True) -> str:
    from ..collectors.autoscout import BASE
    percorso = "/lst/" + slug(a.get("marca"))
    if con_modello and a.get("modello"):
        percorso += "/" + slug(a.get("modello"))
    q = ["atype=C", "cy=D", "ustate=N%2CU", "damaged_listing=exclude", "sort=price", "desc=0", f"page={pagina}"]
    if a.get("venditori") in ("P", "D"):
        q.append(f"custtype={a['venditori']}")
    if a.get("anno_min"):
        q.append(f"fregfrom={int(a['anno_min'])}")
    if a.get("anno_max"):
        q.append(f"fregto={int(a['anno_max'])}")
    q.append(f"kmto={int(a.get('km_max') or 150000)}")
    if a.get("prezzo_min"):
        q.append(f"pricefrom={int(a['prezzo_min'])}")
    if a.get("prezzo_max"):
        q.append(f"priceto={int(a['prezzo_max'])}")
    if CARBURANTI.get(str(a.get("carburante") or "").lower()):
        q.append(f"fuel={CARBURANTI[a['carburante'].lower()]}")
    if CAMBI.get(str(a.get("cambio") or "").lower()):
        q.append(f"gear={CAMBI[a['cambio'].lower()]}")
    return f"{BASE}{percorso}?{'&'.join(q)}"


def _leggi_autoscout(url: str) -> list[dict]:
    from ..collectors.autoscout import AutoScoutCollector
    c = AutoScoutCollector()
    c.min_delay_s, c.max_delay_s = 0.2, 0.5
    items, _tot, ok = c._page(url)
    return items if ok else []


def _iva_esposta(it: dict) -> bool:
    testo = str((it.get("price") or {}) if isinstance(it.get("price"), dict) else "") + str(it.get("vatLabel") or "") + \
        str((it.get("tracking") or {}).get("vat") or "")
    return bool(re.search(r"mwst|vat|iva", testo, re.I)) and not re.search(r"nicht|non", testo, re.I)


def costi_import(kw, imp: dict | None = None) -> dict:
    from . import gestionale_pratica as P
    c = {**COSTI_PREDEFINITI, **{k: v for k, v in (imp or {}).items() if k in COSTI_PREDEFINITI and v is not None}}
    ipt = P.ipt(kw).get("importo") or 0
    tot = int(round(float(c["trasporto"]) + float(c["nazionalizzazione"]) + float(ipt)))
    return {"trasporto": int(c["trasporto"]), "nazionalizzazione": int(c["nazionalizzazione"]), "ipt": round(float(ipt)),
            "totale": tot}


def _valore_italia(conn, l) -> dict | None:
    from . import assistente
    try:
        pr = assistente.prezzo_mercato(conn, {}, {"marca": l.make, "modello": l.model, "anno": l.year, "km": l.mileage_km,
                                                  "carburante": l.fuel if l.fuel in CARBURANTI else None,
                                                  "cambio": "automatico" if re.search(r"auto", str(l.gearbox or ""), re.I) else
                                                  ("manuale" if l.gearbox else None)})
    except Exception as e:
        conn.rollback()
        log.info("STUDIO germania: prezzo Italia non calcolato (%s)", str(e)[:120])
        return None
    return pr if pr.get("ok") else None


def cerca(conn, did: int, a: dict, leggi=None) -> dict:
    """Cerca in Germania e fa il conto. a: marca, modello, anno_min/max, km_max, prezzo_min/max, carburante, cambio,
    venditori (P privati | D commercianti | entrambi), guadagno_min, limite."""
    if not a.get("marca"):
        return {"errore": "dimmi almeno la marca"}
    leggi = leggi or _leggi_autoscout
    from . import studio_dati as D
    from ..collectors.autoscout import parse_item
    imp = D.impostazioni(conn, did).get("germania") or {}
    items, modello_nel_percorso = [], True
    for pagina in range(1, PAGINE_MAX + 1):
        lotto = leggi(url_ricerca(a, pagina, con_modello=modello_nel_percorso))
        if pagina == 1 and not lotto and a.get("modello"):
            modello_nel_percorso = False                 # il nome del modello non è lo "slug" di AutoScout24: filtro dopo
            lotto = leggi(url_ricerca(a, 1, con_modello=False))
        items += lotto
        if len(lotto) < 20:
            break
    mod = slug(a.get("modello"))
    risultati, visti = [], set()
    for it in items:
        l = parse_item(it)
        if not l or not l.price_eur or l.source_id in visti:
            continue
        visti.add(l.source_id)
        if mod and not modello_nel_percorso and mod.replace("-", "") not in slug(f"{l.model} {l.version_raw or ''}").replace("-", ""):
            continue
        if (l.mileage_km or 0) > 150000 or (l.year or 0) < 2007:
            continue
        risultati.append((l, it))
    valori: dict = {}
    out = []
    for l, it in risultati:
        chiave = (str(l.make).lower(), str(l.model).lower(), l.year, (l.mileage_km or 0) // 20000, l.fuel)
        if chiave not in valori:
            valori[chiave] = _valore_italia(conn, l)
        pr = valori[chiave]
        costi = costi_import(l.power_kw, imp)
        x = {"id": l.source_id, "titolo": l.title, "marca": l.make, "modello": l.model, "versione": l.version_raw,
             "anno": l.year, "km": l.mileage_km, "carburante": l.fuel, "cambio": l.gearbox, "kw": l.power_kw,
             "prezzo_germania": l.price_eur, "citta": l.city, "venditore": l.seller_type, "link": l.url,
             "foto": (l.photos or [None])[0], "iva_esposta": l.seller_type == "commerciante" and _iva_esposta(it),
             "costi_import": costi, "costo_totale": l.price_eur + costi["totale"]}
        if pr:
            x["prezzo_italia"] = pr["giusto"]
            x["guadagno"] = int(pr["giusto"] - l.price_eur - costi["totale"])
            x["confronti_italia"] = pr.get("n") or pr.get("confronti")
        out.append(x)
    gmin = a.get("guadagno_min")
    if gmin is not None:
        out = [x for x in out if x.get("guadagno") is not None and x["guadagno"] >= int(gmin)]
    out.sort(key=lambda x: (x.get("guadagno") is None, -(x.get("guadagno") or 0), x["prezzo_germania"]))
    try:
        for x in out[:60]:
            conn.execute("INSERT INTO studio_germania (id, dati, letto_il) VALUES (%s, %s, now()) "
                         "ON CONFLICT (id) DO UPDATE SET dati=EXCLUDED.dati, letto_il=now()", (x["id"], D.J(x)))
        conn.commit()
    except Exception:
        conn.rollback()
    limite = max(1, min(int(a.get("limite") or 8), 30))
    return {"trovate": len(out), "auto": out[:limite], "letti_in_germania": len(items),
            "nota": "Guadagno indicativo: prezzo giusto in Italia meno prezzo in Germania meno trasporto, "
                    "nazionalizzazione e IPT. Verificare storico, chilometri e IVA prima di comprare."}


def dettaglio(conn, did: int, a: dict) -> dict:
    r = conn.execute("SELECT dati, letto_il FROM studio_germania WHERE id=%s", (str(a.get("id")),)).fetchone()
    if not r:
        return {"errore": "auto tedesca non trovata: rifai la ricerca"}
    return {**r["dati"], "letto_il": str(r["letto_il"])[:16]}


# ------------------------------------------------------------------ cacce continue (Germania e Italia)
def salva_caccia(conn, did: int, a: dict) -> dict:
    from . import studio_dati as D
    paese = "IT" if str(a.get("paese") or "").upper() in ("IT", "ITALIA") else "DE"
    filtri = {k: a[k] for k in ("marca", "modello", "anno_min", "anno_max", "km_max", "prezzo_min", "prezzo_max",
                                 "carburante", "cambio", "venditori", "guadagno_min") if a.get(k) not in (None, "")}
    if not filtri.get("marca"):
        return {"errore": "per una ricerca continua serve almeno la marca"}
    filtri.setdefault("guadagno_min", 2000)
    nome = str(a.get("nome") or " ".join(str(filtri.get(k, "")) for k in ("marca", "modello")).strip())[:80]
    n = conn.execute("SELECT count(*) AS n FROM studio_cacce WHERE dealer_id=%s AND attiva", (did,)).fetchone()["n"]
    if n >= 20:
        return {"errore": "hai già 20 ricerche continue: togline una"}
    cid = conn.execute("INSERT INTO studio_cacce (dealer_id, paese, nome, filtri) VALUES (%s, %s, %s, %s) RETURNING id",
                       (did, paese, nome, D.J(filtri))).fetchone()["id"]
    conn.commit()
    return {"ok": True, "id": cid, "paese": "Germania" if paese == "DE" else "Italia", "nome": nome, "filtri": filtri,
            "nota": "ti avviso appena esce un'auto con questo guadagno"}


def cacce(conn, did: int, a: dict) -> dict:
    if a.get("togli"):
        from . import studio_dati as D
        conn.execute("UPDATE studio_cacce SET attiva=false WHERE id=%s AND dealer_id=%s", (D.intero(a["togli"], "ricerca"), did))
        conn.commit()
    righe = conn.execute("SELECT id, paese, nome, filtri, ultimo_giro FROM studio_cacce WHERE dealer_id=%s AND attiva "
                         "ORDER BY id", (did,)).fetchall()
    return {"cacce": [{**dict(r), "ultimo_giro": str(r["ultimo_giro"])[:16] if r["ultimo_giro"] else None} for r in righe]}


def giro_cacce(conn, did: int, leggi=None, cerca_it=None, ore: float = 2.0) -> int:
    """Una passata sulle ricerche continue del salone (al massimo ogni `ore`): avvisi nuovi, uno per auto."""
    from . import studio_dati as D
    nuovi = 0
    righe = conn.execute("SELECT * FROM studio_cacce WHERE dealer_id=%s AND attiva AND "
                         "(ultimo_giro IS NULL OR ultimo_giro < now() - make_interval(mins => %s)) ORDER BY ultimo_giro NULLS FIRST LIMIT 4",
                         (did, int(ore * 60))).fetchall()
    for c in righe:
        f = dict(c["filtri"] or {})
        try:
            if c["paese"] == "DE":
                res = cerca(conn, did, {**f, "limite": 5}, leggi=leggi)
                for x in res.get("auto") or []:
                    if D.avviso(conn, did, "affare_de", f"de:{x['id']}",
                                f"Germania: {x['titolo']} con guadagno di circa {x['guadagno']:,} €".replace(",", "."),
                                f"{x['anno']}, {x.get('km') or '?'} km, {x['prezzo_germania']:,} € in Germania; in Italia vale "
                                f"{x.get('prezzo_italia', 0):,} €".replace(",", "."), dati=x, urgente=x["guadagno"] >= 4000):
                        nuovi += 1
            else:
                res = (cerca_it or _cerca_italia)(conn, did, f)
                for x in res.get("auto") or []:
                    g = x.get("guadagno_da")
                    if D.avviso(conn, did, "affare_it", f"it:{x['id']}",
                                f"Italia: {x.get('nome') or 'auto'} a {x.get('prezzo')} €, sotto mercato",
                                (f"Guadagno da {g} € ({x.get('zona') or ''})" if g else ""), dati=x, urgente=bool(g and g >= 3000)):
                        nuovi += 1
        except Exception as e:
            conn.rollback()
            log.warning("STUDIO caccia %s: %s", c["id"], str(e)[:160])
        conn.execute("UPDATE studio_cacce SET ultimo_giro=now() WHERE id=%s", (c["id"],))
        conn.commit()
    return nuovi


def _cerca_italia(conn, did: int, f: dict) -> dict:
    from . import assistente
    u = conn.execute("SELECT * FROM dealers WHERE id=%s", (did,)).fetchone()
    a = {"marca": f.get("marca"), "modello": f.get("modello"), "prezzo_min": f.get("prezzo_min"),
         "prezzo_max": f.get("prezzo_max"), "guadagno_min": f.get("guadagno_min"), "anno_min": f.get("anno_min"),
         "km_max": f.get("km_max"), "stato": "sane", "ordina": "nuove", "limite": 5}
    return assistente.cerca_affari(conn, dict(u or {"id": did}), {k: v for k, v in a.items() if v is not None})
