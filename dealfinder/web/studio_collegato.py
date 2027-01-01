"""01/01 (Gruppo ASC, titolare: «quando su AutoScout24 compare una nuova auto compare subito anche nel gestionale con gli stessi dati», «quando schiaccia
venduta Jarvis va su Carmove dal browser e la toglie»): lo stock di Skovo e quello del salone restano uguali.

1. AutoScout24 -> Skovo, da solo ogni quarto d'ora di giorno: dalla pagina pubblica del salone. Auto nuova = scheda in vendita con gli stessi dati e le
   foto; prezzo cambiato lì = cambiato qui; annuncio sparito per due letture di fila = si chiede se è venduta (mai segnata venduta da sola).
2. Skovo -> Carmove: l'auto segnata venduta (gestionale, Stock o a voce) la toglie Jarvis da Carmove, nel Chrome del salone già collegato. Carmove la leva
   da AutoScout24 e Subito. Chrome chiuso = resta in attesa e parte appena si apre. Il passo nel browser lo decide Jarvis guardando la pagina.
Una pagina letta a metà non fa sparire niente."""
from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime, timedelta

from . import studio_dati as D

log = logging.getLogger("studio")
OGNI_MIN = 15                 # lettura della pagina del salone
ATTESA_VENDUTA_MIN = 2        # dalla vendita al browser: il tempo di dire «ho sbagliato»
RIPROVA_MIN, TENTATIVI = 40, 2
_LEGGE: set = set()


def leggi(conn, did: int) -> dict:
    r = conn.execute("SELECT collegamento FROM studio_impostazioni WHERE dealer_id=%s", (did,)).fetchone()
    v = (r or {}).get("collegamento")
    v = json.loads(v) if isinstance(v, str) else v
    return v if isinstance(v, dict) else {}


def _salva(conn, did: int, cosa: dict) -> None:
    D.impostazioni(conn, did)
    conn.execute("UPDATE studio_impostazioni SET collegamento=COALESCE(collegamento, '{}'::jsonb) || %s::jsonb, aggiornato=now() WHERE dealer_id=%s",
                 (json.dumps(cosa, ensure_ascii=False), did))
    conn.commit()


def _nome(a: dict) -> str:
    return " ".join(str(x) for x in (a.get("marca"), a.get("modello"), a.get("anno")) if x)


# ------------------------------------------------------------------ AutoScout24 -> Skovo
def _stessa(s: dict, a: dict) -> bool:
    t = lambda x: " ".join(str(x or "").lower().replace("-", " ").split())
    return (t(s["marca"]) == t(a["marca"]) and t(s["modello"]) == t(a["modello"]) and s.get("anno") == a.get("anno") and s.get("km") is not None
            and a.get("km") is not None and abs(s["km"] - a["km"]) <= 100)


def allinea(conn, did: int, schede: list[dict], prima_volta: bool = False) -> dict:
    """Le auto della pagina del salone dentro lo stock. -> {"nuove", "prezzi", "sparite", "parziale"}."""
    from . import gestionale as G
    from . import gestionale_import as GI
    c, out = leggi(conn, did), {"nuove": [], "prezzi": [], "sparite": [], "ancora_online": []}
    prezzi, mancate = dict(c.get("prezzi") or {}), dict(c.get("mancate") or {})
    online = {s["origine_id"]: s for s in schede}
    if not online or (prezzi and len(online) < len(prezzi) * .6):           # pagina letta a metà: si aggiunge, non si toglie niente
        out["parziale"] = True
    mie = [dict(r) for r in conn.execute("SELECT id, stato, marca, modello, anno, km, prezzo, origine, origine_id, venduta_il, carmove FROM gestionale_auto WHERE dealer_id=%s",
                                         (did,)).fetchall()]
    per_id = {a["origine_id"]: a for a in mie if a["origine"] == "autoscout24" and a["origine_id"]}
    for sid, s in online.items():
        a = per_id.get(sid)
        if not a:
            # stesso veicolo ripubblicato (numero di annuncio nuovo) o messo a mano in Skovo: si aggancia, mai un doppione
            uguali = [x for x in mie if _stessa(s, x) and not (x["origine"] == "autoscout24" and x["origine_id"] in online)]
            if any(x["stato"] == "venduta" for x in uguali):
                continue
            if len(uguali) == 1:
                a = uguali[0]
                conn.execute("UPDATE gestionale_auto SET origine='autoscout24', origine_id=%s, origine_url=%s, as24_at=NULL, aggiornato=now() WHERE id=%s AND dealer_id=%s",
                             (sid, s["origine_url"], a["id"], did))
                a.update(origine="autoscout24", origine_id=sid)
        if not a:
            if len(mie) >= G.MAX_AUTO:
                continue
            r = conn.execute(
                "INSERT INTO gestionale_auto (dealer_id, stato, marca, modello, versione, anno, km, carburante, cambio, potenza_kw, prezzo, descrizione, origine, "
                "origine_id, origine_url) VALUES (%s,'in_vendita',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (dealer_id, origine, origine_id) "
                "WHERE origine_id IS NOT NULL DO NOTHING RETURNING id",
                (did, s["marca"], s["modello"], s["versione"], s["anno"], s["km"], s["carburante"], s["cambio"], s["potenza_kw"], s["prezzo"], s["descrizione"],
                 s["origine"], sid, s["origine_url"])).fetchone()
            if r:
                for pos, f in enumerate(x for x in s["foto"][:G.MAX_FOTO] if GI.foto_ammessa(x)):
                    conn.execute("INSERT INTO gestionale_foto (auto_id, posizione, origine_url) VALUES (%s,%s,%s)", (r["id"], pos, f))
                mie.append({**s, "id": r["id"], "stato": "in_vendita", "venduta_il": None})
                out["nuove"].append({"id": r["id"], "auto": _nome(s), "prezzo": s["prezzo"]})
        elif a["stato"] == "venduta":
            m = a["carmove"] if isinstance(a.get("carmove"), dict) else json.loads(a.get("carmove") or "null") or {}
            if m.get("stato") == "fatto" and D.ora() - datetime.fromisoformat(m["quando"]) > timedelta(hours=24):     # la prova vera: la pagina pubblica
                out["ancora_online"].append({"id": a["id"], "auto": _nome(a)})
        else:
            if prima_volta and a["stato"] == "bozza":                          # collegare = quello che è online è in vendita
                conn.execute("UPDATE gestionale_auto SET stato='in_vendita', aggiornato=now() WHERE id=%s AND dealer_id=%s", (a["id"], did))
            visto = prezzi.get(sid)
            if s["prezzo"] and visto and visto != s["prezzo"] and a["prezzo"] != s["prezzo"]:   # cambiato lì: vale quello. Cambiato solo qui: resta il nostro
                conn.execute("UPDATE gestionale_auto SET prezzo=%s, mercato=NULL, mercato_at=NULL, as24_at=NULL, aggiornato=now() WHERE id=%s AND dealer_id=%s",
                             (s["prezzo"], a["id"], did))
                out["prezzi"].append({"id": a["id"], "auto": _nome(a), "prima": a["prezzo"], "dopo": s["prezzo"]})
        prezzi[sid] = s["prezzo"] or prezzi.get(sid)
    if not out.get("parziale"):
        for sid in list(prezzi):
            if sid in online:
                mancate.pop(sid, None)
                continue
            mancate[sid] = int(mancate.get(sid) or 0) + 1
            if mancate[sid] < 2:
                continue
            prezzi.pop(sid), mancate.pop(sid)
            a = per_id.get(sid)
            if a and a["origine_id"] == sid and a["stato"] in ("in_vendita", "bozza"):
                out["sparite"].append({"id": a["id"], "auto": _nome(a)})
    _salva(conn, did, {"prezzi": prezzi, "mancate": mancate, "letto": D.ora().isoformat(timespec="seconds"), "auto_online": len(online)})
    oggi = D.ora().date().isoformat()
    if out["nuove"] and not prima_volta:
        n = out["nuove"]
        D.avviso(conn, did, "stock", f"as24_nuove:{n[0]['id']}", f"{len(n)} auto nuove da AutoScout24" if len(n) > 1 else f"Nuova da AutoScout24: {n[0]['auto']}",
                 "L'ho messa nello stock con gli stessi dati: " + ", ".join(x["auto"] for x in n[:8]) if len(n) == 1 else "Sono già nello stock: " + ", ".join(x["auto"] for x in n[:8]),
                 {"auto_id": n[0]["id"]})
    for x in out["prezzi"]:
        D.avviso(conn, did, "stock", f"as24_prezzo:{x['id']}:{x['dopo']}", f"{x['auto']}: prezzo aggiornato", f"Su AutoScout24 è passata da {x['prima']} a {x['dopo']} €: l'ho cambiato anche qui.",
                 {"auto_id": x["id"]})
    for x in out["ancora_online"]:
        D.avviso(conn, did, "stock", f"as24_ancora:{x['id']}", f"{x['auto']}: venduta ma ancora su AutoScout24", "Da Carmove risulta tolta da un giorno, ma l'annuncio c'è ancora: dacci un'occhiata.",
                 {"auto_id": x["id"]}, urgente=True)
    for x in out["sparite"]:
        D.avviso(conn, did, "stock", f"as24_sparita:{x['id']}:{oggi}", f"{x['auto']}: non è più su AutoScout24", "L'hai venduta? Se sì segnala venduta, altrimenti la lascio nello stock.",
                 {"auto_id": x["id"]})
    conn.commit()
    return out


def sincronizza(did: int, connetti=None, leggi_pagina=None, prima_volta: bool = False) -> dict:
    """Legge la pagina fuori dal database, poi allinea. Mai due letture insieme per lo stesso salone."""
    from . import gestionale_import as GI
    from . import stock_as24 as AS
    if connetti is None:
        from .app import connect as connetti
    if did in _LEGGE:
        return {"gia": True}
    _LEGGE.add(did)
    try:
        with connetti() as conn:
            link = leggi(conn, did).get("as24")
        if not link:
            return {"non_collegato": True}
        schede = (leggi_pagina or (lambda u: GI.leggi("autoscout24", u)))(link)
        with connetti() as conn:
            if not schede:
                _salva(conn, did, {"letto": D.ora().isoformat(timespec="seconds"), "errore": "pagina non letta"})
                return {"errore": "pagina non letta"}
            out = allinea(conn, did, schede, prima_volta)
            _salva(conn, did, {"errore": None})
    finally:
        _LEGGE.discard(did)
    log.info("STUDIO collegato %s: %s online, %s nuove, %s prezzi, %s sparite%s", did, len(schede), len(out["nuove"]), len(out["prezzi"]), len(out["sparite"]),
             " (pagina a metà)" if out.get("parziale") else "")
    if (out["nuove"] or out["prezzi"] or prima_volta) and leggi_pagina is None:
        threading.Thread(target=AS.aggiorna, args=(did,), daemon=True, name="stock-as24").start()
    return out


# ------------------------------------------------------------------ Skovo -> Carmove
def obiettivo(a: dict) -> str:
    dati = ", ".join(x for x in (f"targa {a['targa']}" if a.get("targa") else "", str(a.get("versione") or "")[:60], f"{a['km']} km" if a.get("km") is not None else "",
                                 f"in vendita a {a['prezzo']} €" if a.get("prezzo") else "") if x)
    return (f"In Carmove segna come venduta la {_nome(a)} ({dati}), così sparisce da AutoScout24 e Subito. Solo quella: se più auto possono essere lei non toccare niente "
            "e dimmi quali. Se è già tra le vendute o non c'è, va bene così: dimmelo. Alla fine controlla che non sia più tra quelle pubblicate.")


def _stato(conn, aid: int, v: dict | None) -> None:
    conn.execute("UPDATE gestionale_auto SET carmove=%s::jsonb WHERE id=%s", (json.dumps(v, ensure_ascii=False) if v else None, aid))
    conn.commit()


def togli_vendute(conn, did: int, adesso=None, parti=None) -> int:
    """Le auto segnate vendute dopo il collegamento e non ancora tolte da Carmove: una alla volta, nel Chrome del salone."""
    from . import studio_browser as B
    c = leggi(conn, did)
    if not c.get("carmove"):
        return 0
    adesso = adesso or D.ora()
    righe = [dict(r) for r in conn.execute("SELECT id, marca, modello, versione, anno, km, targa, prezzo, venduta_il, carmove FROM gestionale_auto WHERE dealer_id=%s AND "
                                           "stato='venduta' AND venduta_il > %s::timestamptz AND COALESCE(carmove->>'stato','') NOT IN ('fatto','non_riuscito') "
                                           "ORDER BY venduta_il LIMIT 10", (did, c.get("dal"))).fetchall()]
    n = 0
    for a in righe:
        s = a["carmove"] if isinstance(a["carmove"], dict) else json.loads(a["carmove"] or "null") or {}
        quando = a["venduta_il"] if isinstance(a["venduta_il"], datetime) else datetime.fromisoformat(str(a["venduta_il"]))
        if adesso - quando < timedelta(minutes=ATTESA_VENDUTA_MIN):
            continue
        if s.get("stato") == "in_corso":
            if adesso - datetime.fromisoformat(s["quando"]) < timedelta(minutes=RIPROVA_MIN):
                return n                                                      # una alla volta
            if int(s.get("tentativi") or 1) >= TENTATIVI:                     # il sito si è riavviato a metà o il browser non ha più risposto
                _finito(conn, did, a["id"], False, "il browser non ha risposto")
                continue
        pronta = B.prontezza(conn, did)["stato"]
        if pronta != "pronta" and parti is None:
            D.avviso(conn, did, "stock", f"carmove_attesa:{a['id']}", f"{_nome(a)} venduta: la tolgo da Carmove appena posso",
                     "Chrome sul PC del salone è chiuso o non è collegato: aprilo e la tolgo da solo.", {"auto_id": a["id"]})
            conn.commit()
            return n
        _stato(conn, a["id"], {"stato": "in_corso", "quando": adesso.isoformat(timespec="seconds"), "tentativi": int(s.get("tentativi") or 0) + 1})
        try:
            k = (parti or (lambda o: B._parti(conn, did, o, "app.carmove.it", False, "estensione", preautorizzato=True)[0]))(obiettivo(a))
            k.carmove = a["id"]
        except D.Errore as e:
            _stato(conn, a["id"], None)
            log.info("STUDIO collegato %s: Carmove rimandato (%s)", did, str(e)[:120])
        else:
            n += 1
        return n
    return n


def _finito(conn, did: int, aid: int, fatto: bool, esito: str) -> None:
    _stato(conn, aid, {"stato": "fatto" if fatto else "non_riuscito", "quando": D.ora().isoformat(timespec="seconds"), "esito": str(esito or "")[:400]})
    a = dict(conn.execute("SELECT marca, modello, anno FROM gestionale_auto WHERE id=%s", (aid,)).fetchone() or {})
    D.avviso(conn, did, "stock", f"carmove_fine:{aid}:{D.ora().isoformat(timespec='minutes')}", f"{_nome(a)}: " + ("fatto su Carmove" if fatto else "non tolta da Carmove"),
             str(esito or "")[:400] + ("" if fatto else " Toglila tu o dimmi «riprova su Carmove»."), {"auto_id": aid}, urgente=not fatto)
    conn.commit()


def compito_chiuso(c) -> None:
    """Chiamato da studio_browser quando il lavoro su Carmove finisce."""
    from .app import connect
    with connect() as conn:
        _finito(conn, c.dealer_id, int(c.carmove), c.stato == "finito", c.esito or c.motivo)


# ------------------------------------------------------------------ il giro
def giro(conn, adesso=None, sincro=None, vendute=None) -> int:
    adesso, n = (adesso or D.ora()).astimezone(D.ROMA), 0
    for r in conn.execute("SELECT dealer_id AS id FROM studio_impostazioni WHERE collegamento IS NOT NULL AND (collegamento->>'as24' IS NOT NULL OR collegamento->>'carmove'='true')").fetchall():
        try:
            c = leggi(conn, r["id"])
            if c.get("carmove"):
                n += (vendute or togli_vendute)(conn, r["id"], adesso)
            vecchio = not c.get("letto") or adesso - datetime.fromisoformat(c["letto"]) >= timedelta(minutes=OGNI_MIN)
            if c.get("as24") and vecchio and 7 <= adesso.hour < 22:
                (sincro or (lambda d: threading.Thread(target=sincronizza, args=(d,), daemon=True, name="stock-collegato").start()))(r["id"])
                n += 1
        except Exception as e:
            conn.rollback()
            log.warning("STUDIO collegato %s: %s %s", r["id"], type(e).__name__, str(e)[:160])
    return n


def _ciclo() -> None:
    time.sleep(45)
    while True:
        try:
            from .app import connect
            with connect() as conn:
                giro(conn)
        except Exception as e:
            log.warning("STUDIO collegato: %s", type(e).__name__)
        time.sleep(60)


def avvia() -> None:
    threading.Thread(target=_ciclo, daemon=True, name="studio-collegato").start()


# ------------------------------------------------------------------ Jarvis
def _zona(conn, did: int, citta) -> str | None:
    """Da dove si cercano gli affari (100 km intorno) e si fanno i conti: la città del salone. Detta = quella; non detta = la sede nel gestionale, solo se
    il salone non ha ancora una posizione (mai cambiata di nascosto)."""
    from .app import posizione_da_salvare
    sede = conn.execute("SELECT comune, provincia FROM gestionale_saloni WHERE dealer_id=%s", (did,)).fetchone() or {}
    if not citta:
        d = conn.execute("SELECT lat, pos_fonte FROM dealers WHERE id=%s", (did,)).fetchone() or {}
        if d.get("lat") is not None or d.get("pos_fonte") or not sede.get("comune"):
            return None
    p = posizione_da_salvare({"fonte": "manuale", "comune": str(citta or sede["comune"])})
    if not p:
        if citta:
            raise D.Errore(f"non trovo «{str(citta)[:60]}»: dimmi la città o il CAP")
        return None
    conn.execute("UPDATE dealers SET lat=%s, lon=%s, pos_comune=%s, pos_fonte=%s, pos_at=now() WHERE id=%s", (p["lat"], p["lon"], p["comune"], p["fonte"], did))
    conn.commit()
    return p["comune"]


def stock_collegato(conn, user: dict, a: dict) -> dict:
    from . import gestionale_import as GI
    did, az = user["id"], str(a.get("azione") or "stato")
    c = leggi(conn, did)
    if az == "collega":
        nuovo = {}
        if a.get("link"):
            try:
                fonte, link = GI.riconosci(a["link"])
            except GI.LinkNonValido as e:
                raise D.Errore(str(e))
            if fonte != "autoscout24":
                raise D.Errore("per lo stock collegato mi serve la pagina del salone su AutoScout24")
            nuovo["as24"] = link
            if link != c.get("as24"):
                nuovo.update(prezzi={}, mancate={}, letto=None)
        if isinstance(a.get("carmove"), bool):
            nuovo["carmove"] = a["carmove"]
        zona = _zona(conn, did, a.get("zona"))
        if not nuovo and not zona:
            raise D.Errore("dimmi il link della pagina del salone su AutoScout24, o se devo collegare Carmove")
        if not c.get("dal") or (nuovo.get("carmove") and not c.get("carmove")):
            nuovo["dal"] = D.ora().isoformat(timespec="seconds")              # le auto vendute prima non si toccano
        _salva(conn, did, nuovo)
        if nuovo.get("as24"):
            threading.Thread(target=sincronizza, args=(did,), kwargs={"prima_volta": True}, daemon=True, name="stock-collegato").start()
    elif az == "scollega":
        _salva(conn, did, {k: None for k in ((["as24"] if a.get("carmove") is not False else []) + ["carmove"])})
    elif az == "aggiorna":
        if not c.get("as24"):
            raise D.Errore("lo stock non è ancora collegato: dammi il link della pagina del salone su AutoScout24")
        threading.Thread(target=sincronizza, args=(did,), daemon=True, name="stock-collegato").start()
    elif az == "riprova_carmove":
        conn.execute("UPDATE gestionale_auto SET carmove=NULL WHERE dealer_id=%s AND stato='venduta' AND carmove->>'stato'='non_riuscito' AND venduta_il > now() - interval '30 days'", (did,))
        conn.commit()
    c = leggi(conn, did)
    attesa = conn.execute("SELECT count(*) AS n FROM gestionale_auto WHERE dealer_id=%s AND stato='venduta' AND venduta_il > %s::timestamptz AND COALESCE(carmove->>'stato','')<>'fatto'",
                          (did, c.get("dal") or "2100-01-01")).fetchone()["n"] if c.get("carmove") else 0
    pos = (conn.execute("SELECT pos_comune FROM dealers WHERE id=%s", (did,)).fetchone() or {}).get("pos_comune")
    return {"ok": True, "zona_affari": f"100 km da {pos}" if pos else None, "autoscout24": c.get("as24"), "ultima_lettura": c.get("letto"), "auto_online": c.get("auto_online"), "problema": c.get("errore"),
            "carmove": bool(c.get("carmove")), "vendute_da_togliere": attesa,
            "come_funziona": "ogni 15 minuti, dalle 7 alle 22, le auto nuove e i prezzi cambiati su AutoScout24 arrivano nello stock; un'auto segnata venduta la tolgo io da Carmove dopo 2 minuti, "
                             "con Chrome aperto sul PC del salone"}


STRUMENTI = [("stock_collegato", "Lo stock collegato alla pagina AutoScout24 del salone e a Carmove. collega (link = pagina del salone su AutoScout24, carmove = true se usa Carmove): da lì le auto "
              "nuove compaiono da sole nello stock con gli stessi dati, i prezzi si aggiornano e le auto segnate vendute le togli tu da Carmove. stato, aggiorna (leggi adesso), riprova_carmove, scollega.",
              {"azione": {"type": "string", "enum": ["stato", "collega", "aggiorna", "riprova_carmove", "scollega"]}, "link": {"type": "string"}, "carmove": {"type": "boolean"},
               "zona": {"type": "string", "description": "città del salone: gli affari del deal finder si cercano nei 100 km intorno (es. Cuneo)"}}, ["azione"], False)]
GESTORI = {"stock_collegato": stock_collegato}
SEZIONE = {"stock_collegato": "stock"}
REGISTRA = {"stock_collegato": lambda a, o: None if a.get("azione") == "stato" else f"stock collegato: {a.get('azione')}"}
AVVIO = [avvia]
