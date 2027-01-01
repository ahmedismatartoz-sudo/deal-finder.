"""01/01 (Gruppo ASC: «gli piace sapere i prezzi di mercato di AutoScout24, super prezzo ecc.»): per le auto dello stock che
vengono dalla pagina pubblica del salone su AutoScout24 si legge, una volta al giorno, la pagina pubblica di ogni annuncio:
valutazione del prezzo (Super / Ottimo / Buon prezzo), prezzo medio, fasce, visite, preferiti, da quanto è online. La prima
volta si riempiono anche i campi vuoti della scheda (descrizione, dotazioni, colore, porte...): mai sopra quelli del salone.
Solo lettura, nessun accesso con l'account del salone, una pagina alla volta con una pausa."""
from __future__ import annotations

import html as H
import json
import logging
import re
import threading
import time
from datetime import datetime, timezone

log = logging.getLogger("gestionale")
ETICHETTE = {0: "Super prezzo", 1: "Super prezzo", 2: "Ottimo prezzo", 3: "Buon prezzo", 4: "Sopra la media", 5: "Molto sopra la media",
             6: "Molto sopra la media"}                    # le ultime AutoScout24 le calcola ma a chi compra non le mostra
CARROZZERIE = {"suv/fuoristrada/pick-up": "suv", "berlina": "berlina", "station wagon": "station wagon", "monovolume": "monovolume", "city car": "citycar",
               "coupé": "coupe", "cabrio": "cabrio"}       # le voci di gestionale_canali.CARROZZERIE
ORE, PAUSA_S, MAX_GIRO = 20, 1.5, 150
_IN_CORSO: set = set()
_CHIAVE = threading.Lock()


def _int(v):
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def leggi_scheda(pagina: str) -> dict | None:
    """Dalla pagina pubblica di un annuncio: {"as24": {...}, "scheda": {campi per le caselle vuote}}. None se non è un annuncio."""
    from ..collectors.base import next_data
    d = (((next_data(pagina) or {}).get("props") or {}).get("pageProps") or {}).get("listingDetails")
    if not isinstance(d, dict) or not isinstance(d.get("vehicle"), dict):
        return None
    v, p, s = d["vehicle"], (d.get("prices") or {}).get("public") or {}, d.get("dpvStatistics") or {}
    cat = _int(p.get("category")) if not p.get("isCategoryAbsent") else None
    fasce = [{"da": _int(f.get("minimum")), "a": _int(f.get("maximum")), "etichetta": ETICHETTE.get(_int(f.get("category")))}
             for f in p.get("evaluationRanges") or [] if isinstance(f, dict)]
    as24 = {"prezzo": _int(p.get("priceRaw")), "etichetta": ETICHETTE.get(cat), "medio": _int(p.get("median")), "fasce": fasce or None,
            "visite": _int(s.get("interaction")), "preferiti": _int(s.get("favorites")), "online_dal": str(d.get("createdTimestampWithOffset") or "")[:10] or None,
            "neopatentati": v.get("newDriverSuitable") if isinstance(v.get("newDriverSuitable"), bool) else None}
    testo = H.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>|</(?:p|li|div)>", "\n", str(d.get("description") or ""))))
    dot = [str(x.get("id")) for g in (v.get("equipment") or {}).values() if isinstance(g, list) for x in g if isinstance(x, dict) and x.get("id")]
    eu = v.get("environmentEuDirective")
    return {"as24": {k: x for k, x in as24.items() if x is not None},
            "scheda": {"descrizione": re.sub(r"\n{3,}", "\n\n", testo).strip()[:5000] or None, "dotazioni": list(dict.fromkeys(dot))[:60] or None,
                       "colore": str(v.get("bodyColorOriginal") or v.get("bodyColor") or "")[:40] or None, "carrozzeria": CARROZZERIE.get(str(v.get("bodyType") or "").lower()),
                       "porte": _int(v.get("numberOfDoors")), "posti": _int(v.get("numberOfSeats"))},
            "foto": [re.sub(r"/\d+x\d+\.(?:webp|jpg)$", "/1280x960.webp", f) for f in d.get("images") or [] if isinstance(f, str)],
            "euro": eu.get("formatted") if isinstance(eu, dict) else None}


def salva(conn, did: int, aid: int, letto: dict) -> None:
    a = {**letto["as24"], **({"classe": letto["euro"]} if letto.get("euro") else {})}
    s = letto["scheda"]
    conn.execute("UPDATE gestionale_auto SET as24=%s, as24_at=now(), descrizione=COALESCE(NULLIF(descrizione,''), %s), colore=COALESCE(NULLIF(colore,''), %s), "
                 "in_stock_dal=CASE WHEN in_stock_dal = creato::date THEN LEAST(in_stock_dal, COALESCE(%s::date, in_stock_dal)) ELSE in_stock_dal END, "
                 "carrozzeria=COALESCE(NULLIF(carrozzeria,''), %s), porte=COALESCE(porte, %s), posti=COALESCE(posti, %s), "
                 "dotazioni=CASE WHEN dotazioni IS NULL OR dotazioni::text IN ('', '[]', 'null') THEN COALESCE(%s, dotazioni) ELSE dotazioni END "
                 "WHERE id=%s AND dealer_id=%s",
                 (json.dumps(a, ensure_ascii=False), s["descrizione"], s["colore"], a.get("online_dal"), s["carrozzeria"], s["porte"], s["posti"],
                  json.dumps(s["dotazioni"], ensure_ascii=False) if s["dotazioni"] else None, aid, did))
    # le foto che mancano, solo se quelle che ci sono vengono tutte dall'annuncio: se il salone le ha cambiate restano le sue
    from . import gestionale_import as GI
    ho = [r["u"] for r in conn.execute("SELECT f.origine_url AS u FROM gestionale_foto f JOIN gestionale_auto g ON g.id=f.auto_id WHERE g.id=%s AND g.dealer_id=%s ORDER BY f.posizione",
                                       (aid, did)).fetchall()]
    chiave = lambda u: str(u).rsplit("/", 1)[0]
    if all(ho):
        nuove = [f for f in letto.get("foto") or [] if GI.foto_ammessa(f) and chiave(f) not in {chiave(u) for u in ho}]
        for i, f in enumerate(nuove[:max(0, GI.MAX_FOTO_IMPORT - len(ho))]):
            conn.execute("INSERT INTO gestionale_foto (auto_id, posizione, origine_url) VALUES (%s,%s,%s)", (aid, len(ho) + i, f))


def aggiorna(did: int, connetti=None, scarica=None, pausa: float = PAUSA_S) -> dict:
    """Un giro su tutte le auto del salone ancora da rileggere. Un blocco del sito (403/429) ferma il giro: si riprova domani."""
    from . import app as A
    connetti = connetti or A.connect
    with _CHIAVE:
        if did in _IN_CORSO:
            return {"gia": True}
        _IN_CORSO.add(did)
    n = {"lette": 0, "sparite": 0, "errori": 0}
    cli = None
    try:
        if scarica is None:
            import httpx
            from ..collectors.autoscout import UA
            cli = httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": UA, "Accept-Language": "it-IT,it;q=0.9"})
            scarica = lambda u: (lambda r: (r.status_code, r.text))(cli.get(u))
        with connetti() as conn:
            righe = [dict(r) for r in conn.execute(
                "SELECT id, origine_url FROM gestionale_auto WHERE dealer_id=%s AND origine='autoscout24' AND stato IN ('in_vendita','bozza') "
                "AND origine_url LIKE 'https://www.autoscout24.it/annunci/%%' AND (as24_at IS NULL OR as24_at < now() - make_interval(hours => %s)) "
                "ORDER BY as24_at NULLS FIRST, id LIMIT %s", (did, ORE, MAX_GIRO)).fetchall()]
        for i, r in enumerate(righe):
            if i:
                time.sleep(pausa)
            try:
                stato, testo = scarica(r["origine_url"])
                if stato in (403, 429):
                    log.warning("AS24 %s: HTTP %s, giro fermato", did, stato)
                    break
                letto = leggi_scheda(testo) if stato == 200 else None
                with connetti() as conn:
                    if letto:
                        salva(conn, did, r["id"], letto)
                        n["lette"] += 1
                    elif stato in (200, 404, 410):         # tolta da AutoScout24: si dice, i numeri vecchi non si tengono per buoni
                        conn.execute("UPDATE gestionale_auto SET as24=%s, as24_at=now() WHERE id=%s AND dealer_id=%s", (json.dumps({"tolta": True}), r["id"], did))
                        n["sparite"] += 1
                    conn.commit()
            except Exception as e:
                n["errori"] += 1
                log.info("AS24 %s auto %s: %s", did, r["id"], type(e).__name__)
                if n["errori"] >= 5:
                    break
    finally:
        if cli:
            cli.close()
        with _CHIAVE:
            _IN_CORSO.discard(did)
    log.info("AS24 %s: %s", did, n)
    return n


def controllo(conn, did: int, adesso) -> int:
    """Ogni giorno, in sottofondo: solo se c'è qualcosa da rileggere."""
    r = conn.execute("SELECT 1 AS x FROM gestionale_auto WHERE dealer_id=%s AND origine='autoscout24' AND stato IN ('in_vendita','bozza') AND "
                     "origine_url LIKE 'https://www.autoscout24.it/annunci/%%' AND (as24_at IS NULL OR as24_at < now() - make_interval(hours => %s)) LIMIT 1",
                     (did, ORE)).fetchone()
    if r and did not in _IN_CORSO:
        threading.Thread(target=aggiorna, args=(did,), daemon=True, name="stock-as24").start()
    return 0


def per_stock(as24, prezzo) -> dict | None:
    """Quello che vedono lo Stock e Jarvis. L'etichetta si ricalcola sul prezzo di adesso in Skovo con le fasce di AutoScout24;
    «fino_a» è il prezzo più alto che tiene la stessa etichetta, «per_ottimo» quello che serve per salire a Ottimo prezzo."""
    if isinstance(as24, str):
        as24 = json.loads(as24)
    if not isinstance(as24, dict) or not as24:
        return None
    if as24.get("tolta"):
        return {"tolta": True}
    out = {k: as24.get(k) for k in ("etichetta", "medio", "visite", "preferiti", "classe", "neopatentati") if as24.get(k) is not None}
    if as24.get("online_dal"):
        try:
            out["giorni_online"] = max(0, (datetime.now(timezone.utc).date() - datetime.fromisoformat(as24["online_dal"]).date()).days)
        except ValueError:
            pass
    ff, p = as24.get("fasce") or [], _int(prezzo)
    if ff and p:
        mia = next((f for f in ff if (f["da"] is None or p >= f["da"]) and (f["a"] is None or p <= f["a"])), None)
        if mia:
            out["etichetta"] = mia["etichetta"]
            tetto = max((f["a"] for f in ff if f["etichetta"] == mia["etichetta"] and f["a"]), default=None)
            if tetto and tetto > p and mia["etichetta"] in ("Super prezzo", "Ottimo prezzo", "Buon prezzo"):
                out["fino_a"] = tetto
            ottimo = max((f["a"] for f in ff if f["etichetta"] == "Ottimo prezzo" and f["a"]), default=None)
            if ottimo and p > ottimo:
                out["per_ottimo"] = ottimo
        if as24.get("medio"):
            out["differenza"] = p - as24["medio"]
    return out
