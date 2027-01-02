"""01/01 (Gruppo ASC, titolare: «quando su AutoScout24 compare una nuova auto compare subito anche nel gestionale con gli stessi dati», «quando schiaccia
venduta Jarvis va su Carmove dal browser e la toglie»): lo stock di Skovo e quello del salone restano uguali.

1. AutoScout24 -> Skovo, da solo ogni quarto d'ora di giorno: dalla pagina pubblica del salone. Auto nuova = scheda in vendita con gli stessi dati e le
   foto; prezzo cambiato lì = cambiato qui; annuncio sparito per due letture di fila = si chiede se è venduta (mai segnata venduta da sola).
2. Skovo -> Carmove: l'auto segnata venduta (gestionale, Stock o a voce) la toglie Jarvis da Carmove, nel Chrome del salone già collegato. Carmove la leva
   da AutoScout24 e Subito. Dalla finestra «Venduta» (studio_venduta) parte subito: la finestra è già la conferma. Dalle altre strade dopo 2 minuti. Chrome chiuso = resta in attesa e parte appena si apre. Il passo nel browser lo decide Jarvis guardando la pagina.
3. Il prezzo cambiato dal salone (tasto, voce, gestionale, piano prezzi) va subito su Carmove, che lo mette su AutoScout24 e Subito. Un prezzo arrivato
   dalla lettura di AutoScout24 no: girerebbe in tondo. Finché Carmove non ha finito, la lettura non rimette il prezzo vecchio. Vale l'ultimo; la vendita vince.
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


def di_base(conn, did: int) -> bool:
    """02/01: Carmove è acceso di base: alla prima vendita o al primo prezzo cambiato dal salone si collega da solo. Chi ha detto che non lo usa (False) resta fuori."""
    try:
        if leggi(conn, did).get("carmove") is None:
            _salva(conn, did, {"carmove": True, "dal": D.ora().isoformat(timespec="seconds")})
        return bool(leggi(conn, did).get("carmove"))
    except Exception as e:                                                    # il prezzo o la vendita valgono lo stesso
        conn.rollback()
        log.warning("STUDIO collegato %s: Carmove di base non acceso (%s)", did, type(e).__name__)
        return False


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
    mie = [dict(r) for r in conn.execute("SELECT id, stato, marca, modello, anno, km, prezzo, origine, origine_id, venduta_il, carmove, carmove_prezzo FROM gestionale_auto WHERE dealer_id=%s",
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
            if s["prezzo"] and visto and visto != s["prezzo"] and a["prezzo"] != s["prezzo"] and not _prezzo_in_viaggio(a, s["prezzo"]):   # cambiato lì: vale quello. Cambiato solo qui: resta il nostro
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


def obiettivo_rimetti(a: dict) -> str:
    return obiettivo(a).replace("segna come venduta la", "rimetti in vendita la").split(", così sparisce")[0] + (
        ": era stata segnata venduta per sbaglio. Solo quella, allo stesso prezzo di prima: se più auto possono essere lei non toccare niente e dimmi quali. "
        "Se è già in vendita va bene così: dimmelo. Alla fine controlla che sia tra quelle in vendita.")


def toccato(c) -> bool:
    """Il lavoro nel browser può già aver cambiato qualcosa su Carmove?"""
    return bool(getattr(c, "toccato", False) or getattr(c, "cliccati", 0) or getattr(c, "premuti", 0))


# ------------------------------------------------------------------ il prezzo nuovo su Carmove
def _viaggio(a: dict) -> dict:
    s = a.get("carmove_prezzo")
    return (json.loads(s) if isinstance(s, str) else s) or {}


def _prezzo_in_viaggio(a: dict, online) -> bool:
    """Il salone l'ha cambiato qui e Carmove non l'ha ancora portato online (o la pagina mostra ancora quello di prima): vale il nostro."""
    s = _viaggio(a)
    if s.get("stato") in ("da_fare", "in_corso"):
        return True
    return s.get("stato") == "fatto" and online == s.get("prima") and D.ora() - datetime.fromisoformat(s["quando"]) < timedelta(hours=6)


def _stato_prezzo(conn, aid: int, v: dict | None) -> None:
    conn.execute("UPDATE gestionale_auto SET carmove_prezzo=%s::jsonb WHERE id=%s", (json.dumps({**v, "quando": D.ora().isoformat(timespec="seconds")}, ensure_ascii=False) if v else None, aid))
    conn.commit()


def _ferma_prezzo(conn, did: int, a: dict) -> None:
    """Il lavoro sul prezzo di quest'auto non serve più (prezzo cambiato ancora, o venduta)."""
    from . import studio_browser as B
    s = _viaggio(a)
    k = B.compito(s["compito"]) if s.get("stato") == "in_corso" and s.get("compito") else None
    if s:
        _stato_prezzo(conn, a["id"], None)
    if k and k.dealer_id == did and not k.finito():
        B.ferma(did, k.id, "Studio (c'è una cosa più nuova)")


def obiettivo_prezzo(a: dict, prezzo: int, prima) -> str:
    chi = ", ".join(x for x in (f"targa {a['targa']}" if a.get("targa") else "", str(a.get("versione") or "")[:60], f"{a['km']} km" if a.get("km") is not None else "",
                                f"prima a {prima} €" if prima else "") if x)
    return (f"In Carmove cambia il prezzo della {_nome(a)} ({chi}): mettila a {prezzo} €. Solo quella, riconosciuta da targa, modello e km: se più auto possono essere lei non toccare niente "
            f"e dimmi quali. Salva e poi controlla che nella sua scheda risulti {prezzo} € e che sia pubblicata col prezzo nuovo su AutoScout24 e Subito; se per aggiornare gli annunci c'è da premere "
            "qualcosa, fallo. Se ha già quel prezzo o non c'è, dimmelo.")


def prezzo_cambiato(conn, did: int, aid: int, prima, dopo) -> bool:
    """Chiamata da chi cambia il prezzo PER IL SALONE, a cambio già salvato. Torna True se Carmove lo farà. Mai un errore: il prezzo qui è già giusto."""
    try:
        if not dopo or (prima and int(prima) == int(dopo)) or not leggi(conn, did).get("carmove"):
            return False
        a = dict(conn.execute("SELECT id, stato, carmove_prezzo FROM gestionale_auto WHERE id=%s AND dealer_id=%s", (aid, did)).fetchone() or {})
        if a.get("stato") != "in_vendita":
            return False
        s = _viaggio(a)
        era = s.get("prima") if s.get("stato") in ("da_fare", "in_corso") else int(prima) if prima else None
        _ferma_prezzo(conn, did, a)
        if s.get("stato") == "da_fare" and era == int(dopo):                  # ci ha ripensato prima che partisse
            return False
        _stato_prezzo(conn, aid, {"stato": "da_fare", "prezzo": int(dopo), "prima": era})
        porta_prezzi(conn, did)
        return True
    except Exception as e:
        conn.rollback()
        log.warning("STUDIO collegato %s: prezzo non mandato a Carmove (%s %s)", did, type(e).__name__, str(e)[:120])
        return False


def porta_prezzi(conn, did: int, parti=None) -> int:
    """I prezzi nuovi da mettere su Carmove, uno alla volta. Prima le vendite. Chrome chiuso = parte appena si apre."""
    from . import studio_browser as B
    if not leggi(conn, did).get("carmove") or conn.execute("SELECT 1 AS x FROM gestionale_auto WHERE dealer_id=%s AND carmove->>'stato' IN ('in_corso','subito','rimetto') LIMIT 1", (did,)).fetchone():
        return 0
    for a in [dict(r) for r in conn.execute("SELECT id, marca, modello, versione, anno, km, targa, prezzo, carmove_prezzo FROM gestionale_auto WHERE dealer_id=%s AND stato='in_vendita' AND "
                                            "carmove_prezzo->>'stato' IN ('da_fare','in_corso') ORDER BY (carmove_prezzo->>'stato'='in_corso') DESC, carmove_prezzo->>'quando', id LIMIT 10", (did,)).fetchall()]:
        s = _viaggio(a)
        n = int(s.get("tentativi") or 0)
        if s["stato"] == "in_corso":
            if D.ora() - datetime.fromisoformat(s["quando"]) < timedelta(minutes=RIPROVA_MIN):
                return 0
            if n >= TENTATIVI:
                _prezzo_finito(conn, did, a, s, False, "il browser non ha risposto")
                continue
        if parti is None and B.prontezza(conn, did)["stato"] != "pronta":
            D.avviso(conn, did, "stock", f"carmove_prezzo_attesa:{a['id']}:{s['prezzo']}", f"{_nome(a)}: il prezzo nuovo lo metto su Carmove appena posso",
                     "Chrome sul PC del salone è chiuso o non è collegato: aprilo e lo faccio da solo.", {"auto_id": a["id"]})
            conn.commit()
            return 0
        try:
            k = (parti or (lambda o: B._parti(conn, did, o, "app.carmove.it", False, "estensione", preautorizzato=True)[0]))(obiettivo_prezzo(a, s["prezzo"], s.get("prima")))
        except D.Errore as e:
            log.info("STUDIO collegato %s: prezzo su Carmove rimandato (%s)", did, str(e)[:120])
            return 0
        k.carmove, k.di_prezzo = a["id"], True
        _stato_prezzo(conn, a["id"], {**s, "stato": "in_corso", "tentativi": n + 1, "compito": getattr(k, "id", None)})
        return 1
    return 0


def _prezzo_finito(conn, did: int, a: dict, s: dict, fatto: bool, esito: str) -> None:
    _stato_prezzo(conn, a["id"], {**{k: s.get(k) for k in ("prezzo", "prima")}, "stato": "fatto" if fatto else "non_riuscito", "esito": str(esito or "")[:400]})
    D.avviso(conn, did, "stock", f"carmove_prezzo:{a['id']}:{D.ora().isoformat(timespec='minutes')}", f"{_nome(a)}: " + (f"{s['prezzo']} € anche su Carmove" if fatto else "prezzo non cambiato su Carmove"),
             str(esito or "")[:400] + ("" if fatto else " Cambialo tu o dimmi «riprova su Carmove»."), {"auto_id": a["id"]}, urgente=not fatto)
    conn.commit()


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
    righe = [dict(r) for r in conn.execute("SELECT id, marca, modello, versione, anno, km, targa, prezzo, venduta_il, carmove, carmove_prezzo FROM gestionale_auto WHERE dealer_id=%s AND "
                                           "stato='venduta' AND (venduta_il > %s::timestamptz OR carmove->>'stato'='subito') AND COALESCE(carmove->>'stato','') NOT IN ('fatto','non_riuscito','regola') "
                                           "ORDER BY (COALESCE(carmove->>'stato','')='in_corso') DESC, (COALESCE(carmove->>'stato','')='subito') DESC, venduta_il LIMIT 10", (did, c.get("dal"))).fetchall()]
    n = 0
    for a in righe:
        s = a["carmove"] if isinstance(a["carmove"], dict) else json.loads(a["carmove"] or "null") or {}
        quando = a["venduta_il"] if isinstance(a["venduta_il"], datetime) else datetime.fromisoformat(str(a["venduta_il"]))
        if s.get("stato") != "subito" and adesso - quando < timedelta(minutes=ATTESA_VENDUTA_MIN):
            continue
        if s.get("stato") == "in_corso":
            if adesso - datetime.fromisoformat(s["quando"]) < timedelta(minutes=RIPROVA_MIN):
                return n                                                      # una alla volta
            if int(s.get("tentativi") or 1) >= TENTATIVI:                     # il sito si è riavviato a metà o il browser non ha più risposto
                _finito(conn, did, a["id"], False, "il browser non ha risposto")
                continue
        _ferma_prezzo(conn, did, a)                                           # cambio prezzo e poi venduta: la vendita vince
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
            _stato(conn, a["id"], {"stato": "in_corso", "quando": adesso.isoformat(timespec="seconds"), "tentativi": int(s.get("tentativi") or 0) + 1, "compito": getattr(k, "id", None)})
        except D.Errore as e:
            _stato(conn, a["id"], s if s.get("stato") == "subito" else None)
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


def compito_chiuso(c, connetti=None) -> None:
    """Chiamato da studio_browser quando il lavoro su Carmove finisce."""
    if connetti is None:
        from .app import connect as connetti
    did, aid, fatto, esito = c.dealer_id, int(c.carmove), c.stato == "finito", c.esito or c.motivo
    with connetti() as conn:
        a = dict(conn.execute("SELECT id, stato, carmove, carmove_prezzo, marca, modello, anno FROM gestionale_auto WHERE id=%s AND dealer_id=%s", (aid, did)).fetchone() or {})
        if a and getattr(c, "di_prezzo", False):
            v = _viaggio(a)
            if v.get("stato") == "in_corso" and v.get("compito") == c.id:      # se no è un lavoro superato: prezzo cambiato ancora, o venduta
                _prezzo_finito(conn, did, a, v, fatto, esito)
            return
        s = a.get("carmove") if isinstance(a.get("carmove"), dict) else json.loads(a.get("carmove") or "null") or {}
        if not a:
            return
        if s.get("stato") == "rimetto":                                       # la stava rimettendo in vendita
            if fatto:
                _stato(conn, aid, None)
                D.avviso(conn, did, "stock", f"carmove_rimessa:{aid}:{D.ora().isoformat(timespec='minutes')}", f"{_nome(a)}: di nuovo in vendita su Carmove", str(esito or "")[:400], {"auto_id": aid})
                conn.commit()
            else:
                ancora_venduta_li(conn, did, aid, str(esito or ""))
        elif a["stato"] != "venduta":                                         # «Ho sbagliato» mentre lavorava: mai segnarla fatta, se no alla vendita vera non la toglie
            if fatto or toccato(c):
                ancora_venduta_li(conn, did, aid)
            elif s.get("stato") in ("in_corso", "subito"):
                _stato(conn, aid, None)
        else:
            _finito(conn, did, aid, fatto, esito)


def ancora_venduta_li(conn, did: int, aid: int, perche: str = "") -> None:
    """Annullata qui ma su Carmove può essere rimasta venduta: resta scritto e si dice, finché non si rimette in vendita anche lì."""
    a = dict(conn.execute("SELECT marca, modello, anno FROM gestionale_auto WHERE id=%s AND dealer_id=%s", (aid, did)).fetchone() or {})
    _stato(conn, aid, {"stato": "da_rimettere", "quando": D.ora().isoformat(timespec="seconds"), "esito": perche[:300]})
    D.avviso(conn, did, "stock", f"carmove_da_rimettere:{aid}:{D.ora().isoformat(timespec='minutes')}", f"{_nome(a)}: su Carmove risulta ancora venduta",
             (perche[:300] + " " if perche else "") + "Qui l'ho rimessa com'era. Dimmi «rimettila in vendita anche su Carmove» e lo faccio io.", {"auto_id": aid}, urgente=True)
    conn.commit()


def non_era_venduta(conn, did: int, aid: int) -> str | None:
    """Vendita annullata, da ogni strada (gestionale.aggiorna_auto): Carmove si ferma se non ha ancora toccato niente; se no resta scritto che lì è
    ancora venduta. -> fermato | gia_fatta | None."""
    from . import studio_browser as B
    a = dict(conn.execute("SELECT * FROM gestionale_auto WHERE id=%s AND dealer_id=%s", (aid, did)).fetchone() or {})
    s = a.get("carmove") if isinstance(a.get("carmove"), dict) else json.loads(a.get("carmove") or "null") or {}
    if not s:
        return None
    gia = s.get("stato") == "fatto"
    if s.get("stato") == "in_corso":
        k = B.compito(s["compito"]) if s.get("compito") else None
        finito = bool(k) and k.finito()
        if k and not finito and k.dealer_id == did:
            B.ferma(did, k.id, "Ho sbagliato")
        gia = not k or toccato(k) or (finito and k.stato == "finito")        # il sito è ripartito a metà: non si sa, e non si tace
    if gia:
        ancora_venduta_li(conn, did, aid)
    else:
        _stato(conn, aid, None)
    return "gia_fatta" if gia else "fermato"


def subito(conn, did: int, aid: int) -> bool:
    """Dalla finestra «Venduta»: niente 2 minuti di attesa. Chrome chiuso o un'altra auto in corso = parte da sola appena si può."""
    if not leggi(conn, did).get("carmove"):
        return False
    _stato(conn, aid, {"stato": "subito", "quando": D.ora().isoformat(timespec="seconds")})
    togli_vendute(conn, did)
    return True


def rimetti(conn, did: int, aid: int) -> None:
    _stato(conn, aid, {"stato": "rimetti", "quando": D.ora().isoformat(timespec="seconds")})
    rimetti_attese(conn, did)


def rimetti_attese(conn, did: int, parti=None) -> int:
    """Le auto da rimettere in vendita su Carmove (un tocco o una parola del titolare): una alla volta, quando Chrome c'è."""
    from . import studio_browser as B
    righe = [dict(r) for r in conn.execute("SELECT id, marca, modello, versione, anno, km, targa, prezzo, carmove FROM gestionale_auto WHERE dealer_id=%s AND stato<>'venduta' AND "
                                           "carmove->>'stato' IN ('rimetti','rimetto') ORDER BY (carmove->>'stato'='rimetto') DESC, id LIMIT 5", (did,)).fetchall()]
    for a in righe:
        s = a["carmove"] if isinstance(a["carmove"], dict) else json.loads(a["carmove"])
        if s["stato"] == "rimetto":
            if D.ora() - datetime.fromisoformat(s["quando"]) < timedelta(minutes=RIPROVA_MIN):
                return 0
            ancora_venduta_li(conn, did, a["id"], "Il browser non ha risposto.")
            continue
        if parti is None and B.prontezza(conn, did)["stato"] != "pronta":
            return 0
        try:
            _stato(conn, a["id"], {"stato": "rimetto", "quando": D.ora().isoformat(timespec="seconds")})
            k = (parti or (lambda o: B._parti(conn, did, o, "app.carmove.it", False, "estensione", preautorizzato=True)[0]))(obiettivo_rimetti(a))
            k.carmove = a["id"]
            _stato(conn, a["id"], {"stato": "rimetto", "quando": D.ora().isoformat(timespec="seconds"), "compito": getattr(k, "id", None)})
        except D.Errore as e:
            _stato(conn, a["id"], s)
            log.info("STUDIO collegato %s: Carmove rimandato (%s)", did, str(e)[:120])
            return 0
        return 1
    return 0


# ------------------------------------------------------------------ il giro
def giro(conn, adesso=None, sincro=None, vendute=None) -> int:
    adesso, n = (adesso or D.ora()).astimezone(D.ROMA), 0
    for r in conn.execute("SELECT dealer_id AS id FROM studio_impostazioni WHERE collegamento IS NOT NULL AND (collegamento->>'as24' IS NOT NULL OR collegamento->>'carmove'='true')").fetchall():
        try:
            c = leggi(conn, r["id"])
            if c.get("carmove"):
                n += (vendute or togli_vendute)(conn, r["id"], adesso)
                n += rimetti_attese(conn, r["id"]) + porta_prezzi(conn, r["id"]) if vendute is None else 0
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
        _salva(conn, did, {**({"as24": None} if a.get("carmove") is not False else {}), "carmove": False})
    elif az == "aggiorna":
        if not c.get("as24"):
            raise D.Errore("lo stock non è ancora collegato: dammi il link della pagina del salone su AutoScout24")
        threading.Thread(target=sincronizza, args=(did,), daemon=True, name="stock-collegato").start()
    elif az == "rimetti_carmove":
        da = conn.execute("SELECT id FROM gestionale_auto WHERE dealer_id=%s AND stato<>'venduta' AND carmove->>'stato'='da_rimettere' ORDER BY id", (did,)).fetchall()
        if not da:
            raise D.Errore("non c'è nessuna auto da rimettere in vendita su Carmove")
        for x in da:
            _stato(conn, x["id"], {"stato": "rimetti", "quando": D.ora().isoformat(timespec="seconds")})
        rimetti_attese(conn, did)
    elif az == "riprova_carmove":
        conn.execute("UPDATE gestionale_auto SET carmove=NULL WHERE dealer_id=%s AND stato='venduta' AND carmove->>'stato' IN ('non_riuscito','regola') AND venduta_il > now() - interval '30 days'", (did,))
        conn.execute("UPDATE gestionale_auto SET carmove_prezzo=carmove_prezzo || '{\"stato\": \"da_fare\", \"tentativi\": 0}'::jsonb WHERE dealer_id=%s AND stato='in_vendita' AND carmove_prezzo->>'stato'='non_riuscito'", (did,))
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
              "nuove compaiono da sole nello stock con gli stessi dati, i prezzi si aggiornano e le auto segnate vendute le togli tu da Carmove; un prezzo cambiato nello stock (cambia_prezzo) lo porti tu su Carmove, subito e da solo. stato, aggiorna (leggi adesso), riprova_carmove, rimetti_carmove (vendita annullata, lì risulta ancora venduta), scollega.",
              {"azione": {"type": "string", "enum": ["stato", "collega", "aggiorna", "riprova_carmove", "rimetti_carmove", "scollega"]}, "link": {"type": "string"}, "carmove": {"type": "boolean"},
               "zona": {"type": "string", "description": "città del salone: gli affari del deal finder si cercano nei 100 km intorno (es. Cuneo)"}}, ["azione"], False)]
GESTORI = {"stock_collegato": stock_collegato}
SEZIONE = {"stock_collegato": "stock"}
REGISTRA = {"stock_collegato": lambda a, o: None if a.get("azione") == "stato" else f"stock collegato: {a.get('azione')}"}
AVVIO = [avvia]
