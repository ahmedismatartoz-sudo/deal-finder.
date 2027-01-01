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
            "euro": eu.get("formatted") if isinstance(eu, dict) else None}


def salva(conn, did: int, aid: int, letto: dict) -> None:
    a = {**letto["as24"], **({"classe": letto["euro"]} if letto.get("euro") else {})}
    s = letto["scheda"]
    conn.execute("UPDATE gestionale_auto SET as24=jsonb_build_object('simili', as24->'simili', 'simili_il', as24->'simili_il') || %s::jsonb, as24_at=now(), descrizione=COALESCE(NULLIF(descrizione,''), %s), colore=COALESCE(NULLIF(colore,''), %s), "
                 "in_stock_dal=CASE WHEN in_stock_dal = creato::date THEN LEAST(in_stock_dal, COALESCE(%s::date, in_stock_dal)) ELSE in_stock_dal END, "
                 "carrozzeria=COALESCE(NULLIF(carrozzeria,''), %s), porte=COALESCE(porte, %s), posti=COALESCE(posti, %s), "
                 "dotazioni=CASE WHEN dotazioni IS NULL OR dotazioni::text IN ('', '[]', 'null') THEN COALESCE(%s, dotazioni) ELSE dotazioni END "
                 "WHERE id=%s AND dealer_id=%s",
                 (json.dumps(a, ensure_ascii=False), s["descrizione"], s["colore"], a.get("online_dal"), s["carrozzeria"], s["porte"], s["posti"],
                  json.dumps(s["dotazioni"], ensure_ascii=False) if s["dotazioni"] else None, aid, did))
    _mercato(conn, aid)


def _mercato(conn, aid: int) -> None:
    """Il prezzo di mercato dell'auto (Stock, sistemazione prezzi, avvisi) è quello di AutoScout24, se c'è."""
    from . import prezzi_as24 as PA
    from .gestionale import _salva_mercato
    r = conn.execute("SELECT as24, prezzo FROM gestionale_auto WHERE id=%s", (aid,)).fetchone()
    m = PA.per_riga(r["as24"], r["prezzo"]) if r else None
    if m:
        _salva_mercato(conn, aid, m)


DA_CERCARE = ("dealer_id=%s AND stato IN ('in_vendita','bozza') AND marca IS NOT NULL AND modello IS NOT NULL AND anno IS NOT NULL AND km IS NOT NULL AND "
              "(as24->>'medio') IS NULL AND COALESCE((as24->>'simili_il')::date, '2000-01-01') < current_date - 2 AND "
              "(origine IS DISTINCT FROM 'autoscout24' OR as24_at IS NOT NULL)")


def cerca_simili(did: int, connetti, cerca=None, pausa: float = PAUSA_S) -> int:
    """Le auto dello stock senza la media di AutoScout24 (messe a mano, o dove lui non la mostra): la si ricava dalle auto uguali in vendita lì."""
    from . import prezzi_as24 as PA
    cerca, fatte, vuote = cerca or PA.cerca, 0, 0
    with connetti() as conn:
        righe = [dict(r) for r in conn.execute("SELECT id, marca, modello, versione, anno, km, carburante, cambio, potenza_kw, origine_url FROM gestionale_auto "
                                               f"WHERE {DA_CERCARE} ORDER BY id LIMIT 60", (did,)).fetchall()]
    for i, r in enumerate(righe):
        if i:
            time.sleep(pausa)
        m = cerca(r)
        vuote = 0 if m else vuote + 1
        if vuote > 8:                                       # il sito non risponde: si riprova domani
            break
        nuovo = {"simili_il": datetime.now(timezone.utc).date().isoformat(), "simili": {k: m[k] for k in ("mercato", "confronti", "metodo")} if m else None}
        with connetti() as conn:
            conn.execute("UPDATE gestionale_auto SET as24=COALESCE(as24, '{}'::jsonb) || %s::jsonb WHERE id=%s AND dealer_id=%s",
                         (json.dumps(nuovo, ensure_ascii=False), r["id"], did))
            if m:
                _mercato(conn, r["id"])
                fatte += 1
            conn.commit()
    return fatte


def aggiorna(did: int, connetti=None, scarica=None, pausa: float = PAUSA_S, cerca=None) -> dict:
    """Un giro su tutte le auto del salone ancora da rileggere. Un blocco del sito (403/429) ferma il giro: si riprova domani."""
    from . import app as A
    connetti = connetti or A.connect
    with _CHIAVE:
        if did in _IN_CORSO:
            return {"gia": True}
        _IN_CORSO.add(did)
    n = {"lette": 0, "sparite": 0, "errori": 0, "simili": 0}
    bloccati = False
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
                    bloccati = True
                    break
                letto = leggi_scheda(testo) if stato == 200 else None
                with connetti() as conn:
                    if letto:
                        salva(conn, did, r["id"], letto)
                        n["lette"] += 1
                    elif stato in (200, 404, 410):         # tolta da AutoScout24: si dice, i numeri vecchi non si tengono per buoni
                        conn.execute("UPDATE gestionale_auto SET as24=jsonb_build_object('simili', as24->'simili', 'simili_il', as24->'simili_il') || %s::jsonb, as24_at=now() WHERE id=%s AND dealer_id=%s", (json.dumps({"tolta": True}), r["id"], did))
                        n["sparite"] += 1
                    conn.commit()
            except Exception as e:
                n["errori"] += 1
                log.info("AS24 %s auto %s: %s", did, r["id"], type(e).__name__)
                if n["errori"] >= 5:
                    bloccati = True
                    break
        if not bloccati:
            try:
                n["simili"] = cerca_simili(did, connetti, cerca, pausa)
            except Exception as e:
                log.warning("AS24 %s auto simili: %s", did, type(e).__name__)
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
                     (did, ORE)).fetchone() or conn.execute(f"SELECT 1 AS x FROM gestionale_auto WHERE {DA_CERCARE} LIMIT 1", (did,)).fetchone()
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
    simili = as24.get("simili") or {}
    if as24.get("tolta"):
        return {"tolta": True, **({"medio": simili["mercato"]} if simili.get("mercato") else {})}
    out = {k: as24.get(k) for k in ("etichetta", "medio", "visite", "preferiti", "classe", "neopatentati") if as24.get(k) is not None}
    if as24.get("online_dal"):
        try:
            out["giorni_online"] = max(0, (datetime.now(timezone.utc).date() - datetime.fromisoformat(as24["online_dal"]).date()).days)
        except ValueError:
            pass
    ff, p = as24.get("fasce") or [], _int(prezzo)
    if not out.get("medio") and simili.get("mercato"):
        out["medio"], out["medio_da"] = simili["mercato"], f"{simili.get('confronti')} auto uguali"
    if p and out.get("medio"):
        out["differenza"] = p - out["medio"]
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
    return out or None
