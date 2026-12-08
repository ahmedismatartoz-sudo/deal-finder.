"""8/12 notte (cliente: "raccogli molti più numeri, non posso aggiungere altri soldi"): saloni auto da OpenStreetMap,
gratis (Overpass API, nessuna chiave). shop=car (concessionarie / auto usate) entro OSM_KM attorno a Sesto.

- Salva in lead_maps con place_id "osm:<tipo><id>" (così i siti passano poi alla lettura dei siti, raccolta_contatti, e i
  doppioni con Google Maps si vedono), e in lead_consegne tipo OSM. Solo attività, mai privati; nei log solo conteggi.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
import unicodedata
from pathlib import Path

import httpx

log = logging.getLogger("lead")

MIRROR = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter",
          "https://overpass.kumi.systems/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter"]
LAT0, LON0 = 45.5363, 9.2386
NO = re.compile(r"loconte|officine mulino|cosvalauto|auto ?e ?auto varese|srauto|gt automobili|privacar|vroom|noleggio|"
                r"rent\b|rental|camper|moto\b|scooter|ricambi|demolizion|autodemoliz|gomm", re.I)


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]", "", s)


def _comuni() -> dict:
    try:
        d = json.loads((Path(__file__).resolve().parents[2] / "data" / "comuni_60km.json").read_text())
        return {_norm(v["comune"]): v for v in d.values()}
    except Exception:
        return {}


def _numeri(t: dict) -> list[str]:
    out = []
    for k in ("phone", "contact:phone", "mobile", "contact:mobile", "contact:whatsapp", "phone:mobile"):
        for p in re.split(r"[;,/]", t.get(k) or ""):
            d = re.sub(r"\D", "", p)
            if d.startswith("0039"):
                d = d[4:]
            elif d.startswith("39") and len(d) >= 11:
                d = d[2:]
            if re.fullmatch(r"3\d{8,9}|0\d{5,10}", d) and d not in out:
                out.append(d)
    return out


def scarica(km: float) -> list[dict]:
    dlat, dlon = km / 111.0, km / 78.0
    q = (f'[out:json][timeout:120][bbox:{LAT0 - dlat:.3f},{LON0 - dlon:.3f},{LAT0 + dlat:.3f},{LON0 + dlon:.3f}];'
         'nwr["shop"="car"];out center tags;')
    ultimo = []
    for url in MIRROR * 2:
        try:
            r = httpx.post(url, data={"data": q}, timeout=240, headers={"User-Agent": "scovo-lead/1.0"})
            if r.status_code == 200:
                return r.json().get("elements", [])
            ultimo.append(f"{url.split('/')[2]}:{r.status_code}")
        except Exception as e:
            ultimo.append(f"{url.split('/')[2]}:{type(e).__name__}")
        time.sleep(20)
    raise RuntimeError("Overpass non risponde (" + " ".join(ultimo) + ")")


def esegui(etichetta: str = "") -> dict:
    from ..db import connect
    from ..marketing.consegne import consegna
    from .lead_maps import SQL
    km = float(os.environ.get("OSM_KM", "50"))
    el = scarica(km)
    com = _comuni()
    n = {"elementi": len(el), "con_nome": 0, "esclusi": 0, "con_tel": 0, "con_cell": 0, "con_sito": 0, "nuovi_maps": 0}
    righe = []
    with connect() as conn:
        conn.execute(SQL)
        for e in el:
            t = e.get("tags") or {}
            nome = t.get("name") or t.get("brand") or ""
            if not nome:
                continue
            n["con_nome"] += 1
            if NO.search(nome + " " + (t.get("description") or "")):
                n["esclusi"] += 1
                continue
            tels = _numeri(t)
            cells = [x for x in tels if x.startswith("3")]
            fissi = [x for x in tels if x.startswith("0")]
            sito = t.get("website") or t.get("contact:website") or t.get("url") or ""
            if sito and not re.match(r"https?://", sito):
                sito = "https://" + sito
            comune = t.get("addr:city") or ""
            c = com.get(_norm(comune), {})
            prov = (t.get("addr:province") or c.get("pv") or "")[:2].upper() or None
            ind = " ".join(x for x in (t.get("addr:street"), t.get("addr:housenumber")) if x)
            n["con_tel"] += bool(tels)
            n["con_cell"] += bool(cells)
            n["con_sito"] += bool(sito)
            pid = f"osm:{e['type'][0]}{e['id']}"
            res = conn.execute(
                "INSERT INTO lead_maps (place_id,nome,indirizzo,comune,cap,prov,tel,cell,sito,categoria,ricerca) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (place_id) DO NOTHING",
                (pid, nome, ind or None, comune or None, t.get("addr:postcode"), prov,
                 (cells or fissi or [None])[0], bool(cells), sito or None, "osm shop=car", f"osm:{etichetta}"))
            n["nuovi_maps"] += res.rowcount or 0
            if tels or sito:
                righe.append({"nome": nome, "comune": comune, "prov": prov, "km": c.get("km"), "cellulari": " ".join(cells),
                              "fissi": " ".join(fissi), "sito": sito, "email": t.get("email") or t.get("contact:email") or "",
                              "osm": pid})
        conn.commit()
    if righe:
        for r in righe:
            consegna("OSM", r)
        try:
            from .raccolta60 import _brevo_copie
            n["modelli_brevo"] = _brevo_copie(righe, f"COPIA-OSM-{etichetta}")
        except Exception as e:
            n["brevo_errore"] = str(e)[:120]
    n["righe"] = len(righe)
    log.warning("OSM_FINE %s", n)
    return n
