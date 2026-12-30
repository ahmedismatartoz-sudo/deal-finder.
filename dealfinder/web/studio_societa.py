"""Due società nello stesso salone, con i conti separati (30/12, Gruppo ASC: ASC e Tolaris, ognuna con la sua partita IVA e il suo Aruba).

La società di una fattura la decide la partita IVA scritta sulla fattura, mai il nome dell'account da cui è stata scaricata. Un'auto ha la società che
l'ha comprata (dal contratto) o quella detta dal titolare. Senza società in tabella tutto resta com'era. Contratti e fatture che Skovo emette
portano i dati fiscali del salone: per un'auto di un'altra società si fermano (altrui), perché uscirebbero con la partita IVA sbagliata."""
from __future__ import annotations

import re
from datetime import date

from . import studio_dati as D
from .studio_dati import Errore


def _piva(v) -> str | None:
    n = re.sub(r"\D", "", str(v or ""))
    return n if len(n) == 11 else None


def elenco(conn, did: int) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT id, nome, piva FROM studio_societa WHERE dealer_id=%s ORDER BY id", (did,)).fetchall()]


def per_piva(conn, did: int, piva) -> dict | None:
    p = _piva(piva)
    return next((s for s in elenco(conn, did) if p and s["piva"] == p), None)


def trova(conn, did: int, chi) -> dict:
    ss, n = elenco(conn, did), str(chi or "").strip().lower()
    giuste = [s for s in ss if str(s["id"]) == n or s["nome"].lower() == n or (_piva(n) and s["piva"] == _piva(n))] or [s for s in ss if n and n in s["nome"].lower()]
    if len(giuste) != 1:
        raise Errore(f"non trovo la società {chi or ''}".strip() + (": ci sono " + ", ".join(s["nome"] for s in ss) if ss else ": non ne hai ancora aggiunte"))
    return giuste[0]


def _del_salone(conn, did: int) -> str | None:
    from . import gestionale_pratica as P
    r = conn.execute("SELECT piva FROM gestionale_pratica_saloni WHERE dealer_id=%s", (did,)).fetchone() if hasattr(P, "salone_fiscale") else None
    return _piva((r or {}).get("piva"))


def delle_fatture(conn, did: int, s: dict) -> tuple[str, list]:
    """Le fatture di una società: quelle fatte da Skovo (officina, vendite) portano la partita IVA del salone, quindi sono della sua."""
    if s["piva"] and s["piva"] == _del_salone(conn, did):
        return " AND (societa_id=%s OR (societa_id IS NULL AND origine IN ('officina', 'vendita')))", [s["id"]]
    return " AND societa_id=%s", [s["id"]]


def di_auto(conn, did: int, auto_id) -> dict | None:
    """La società di un'auto, se ha la partita IVA."""
    r = conn.execute("SELECT s.nome, s.piva FROM gestionale_auto g JOIN studio_societa s ON s.id=g.societa_id WHERE g.id=%s AND g.dealer_id=%s AND s.piva IS NOT NULL", (auto_id, did)).fetchone()
    return dict(r) if r else None


def altrui(conn, did: int, auto_id) -> str | None:
    """Il nome della società dell'auto, se NON è quella con cui Skovo fa contratti e fatture."""
    r = conn.execute("SELECT s.nome, s.piva FROM gestionale_auto g JOIN studio_societa s ON s.id=g.societa_id WHERE g.id=%s AND g.dealer_id=%s", (auto_id, did)).fetchone()
    return r["nome"] if r and r["piva"] and r["piva"] != _del_salone(conn, did) else None


def societa(conn, user: dict, a: dict) -> dict:
    did, az = user["id"], a.get("azione") or "elenco"
    if az in ("aggiungi", "modifica"):
        piva = _piva(a.get("piva"))
        if a.get("piva") and not piva:
            raise Errore("la partita IVA ha 11 cifre: ricontrollala")
        nome = re.sub(r"\s+", " ", D.testo(a.get("nuovo_nome") or a.get("nome"), 80) or "").strip()
        if not nome:
            raise Errore("dimmi il nome della società")
        s = trova(conn, did, a.get("nome")) if az == "modifica" else None
        if any(x for x in elenco(conn, did) if x["id"] != (s or {}).get("id") and (x["nome"].lower() == nome.lower() or (piva and x["piva"] == piva))):
            raise Errore("questa società c'è già")
        if s:
            conn.execute("UPDATE studio_societa SET nome=%s, piva=COALESCE(%s, piva) WHERE id=%s AND dealer_id=%s", (nome, piva, s["id"], did))
        else:
            conn.execute("INSERT INTO studio_societa (dealer_id, nome, piva) VALUES (%s,%s,%s)", (did, nome, piva))
        conn.commit()
    elif az == "togli":                                          # auto, documenti e fatture restano, senza società
        conn.execute("DELETE FROM studio_societa WHERE id=%s AND dealer_id=%s", (trova(conn, did, a.get("nome"))["id"], did))
        conn.commit()
    elif az == "assegna":
        s = trova(conn, did, a.get("nome"))
        if a.get("tutte_senza"):
            n = len(conn.execute("UPDATE gestionale_auto SET societa_id=%s WHERE dealer_id=%s AND societa_id IS NULL RETURNING id", (s["id"], did)).fetchall())
            conn.commit()
            return {"ok": True, "societa": s["nome"], "auto_assegnate": n}
        from . import studio_stock as S
        ids, fatte, male = a.get("auto_ids") if isinstance(a.get("auto_ids"), list) else [], [], []
        for x in ([{"id": i} for i in ids] + [{"testo": t} for t in (a.get("auto") if isinstance(a.get("auto"), list) else [])])[:200]:
            try:
                g = S._auto(conn, did, x)
                conn.execute("UPDATE gestionale_auto SET societa_id=%s WHERE id=%s AND dealer_id=%s", (s["id"], g["id"], did))
                conn.commit()
                fatte.append(S._nome(g))
            except Errore as e:
                conn.rollback()
                male.append(str(e))
        if not fatte and not male:
            raise Errore("dimmi quali auto sono di " + s["nome"])
        return {"ok": bool(fatte), "societa": s["nome"], "auto": fatte, **({"non_trovate": male} if male else {})}
    return {"ok": True, "societa": elenco(conn, did)}


def andamento(conn, user: dict, a: dict) -> dict:
    """I numeri del titolare, di una società o di tutte: stock, giorni fermi, venduto, guadagno, da pagare e da incassare."""
    did, oggi = user["id"], D.ora().date()
    s = trova(conn, did, a["societa"]) if a.get("societa") not in (None, "", "tutte") else None
    filtro, par = (" AND {}societa_id=%s", (did, s["id"])) if s else ("", (did,))
    righe = conn.execute(
        "SELECT g.id, g.stato, g.marca, g.modello, g.targa, g.prezzo, g.comprata_a, g.venduta_a, g.venduta_il, g.societa_id, (CURRENT_DATE - g.in_stock_dal) AS giorni, "
        f"{D._COSTO_LAVORI} AS lavori FROM gestionale_auto g WHERE g.dealer_id=%s{filtro.format('g.')} "
        "AND (g.stato<>'venduta' OR g.venduta_il >= CURRENT_DATE - 370) ORDER BY g.in_stock_dal, g.id LIMIT 3000", par).fetchall()
    n = lambda v: float(v or 0)
    guad = lambda r, incasso: round(n(incasso) - n(r["comprata_a"]) - n(r["lavori"]), 2) if incasso and r["comprata_a"] is not None else None
    vend = [r for r in righe if r["stato"] == "in_vendita"]
    mesi, corr = [], date(oggi.year, oggi.month, 1)
    for _ in range(12):
        mesi.insert(0, corr.isoformat()[:7])
        corr = date(corr.year - (corr.month == 1), (corr.month - 2) % 12 + 1, 1)
    vendute = [(str(D.dt(r["venduta_il"]).astimezone(D.ROMA).date() if len(str(r["venduta_il"])) > 10 else r["venduta_il"])[:7], r) for r in righe if r["stato"] == "venduta" and r["venduta_il"]]
    questo = [r for m, r in vendute if m == mesi[-1]]
    gg = [int(r["giorni"] or 0) for r in vend]
    g_mese, g_stock = [guad(r, r["venduta_a"] or r["prezzo"]) for r in questo], [guad(r, r["prezzo"]) for r in vend]
    ff, fp = delle_fatture(conn, did, s) if s else ("", [])
    soldi = {r["direzione"]: n(r["tot"]) for r in conn.execute(
        f"SELECT direzione, sum(residuo) AS tot FROM studio_fatture WHERE dealer_id=%s{ff} AND NOT pagata GROUP BY direzione", (did, *fp)).fetchall()}
    nomi = {x["id"]: x["nome"] for x in elenco(conn, did)}
    return {
        "societa": s["nome"] if s else "tutte", "elenco_societa": [{"id": i, "nome": x} for i, x in nomi.items()],
        "in_vendita": len(vend), "bozze": sum(r["stato"] == "bozza" for r in righe), "valore_vendita": round(sum(n(r["prezzo"]) for r in vend), 2),
        "eta": {"meno_di_60": sum(g < 60 for g in gg), "da_60_a_120": sum(60 <= g <= 120 for g in gg), "oltre_120": sum(g > 120 for g in gg)},
        "vendute_mese": len(questo), "guadagno_mese": round(sum(x for x in g_mese if x is not None), 2), "vendute_12_mesi": sum(m in mesi for m, _r in vendute),
        "per_mese": [{"mese": m, "vendute": sum(x == m for x, _r in vendute)} for m in mesi],
        "guadagno_previsto_stock": round(sum(x for x in g_stock if x is not None), 2), "senza_costo": sum(x is None for x in g_stock + g_mese),
        "da_pagare": soldi.get("ricevuta", 0.0), "da_incassare": soldi.get("emessa", 0.0),
        "senza_societa": sum(r["societa_id"] is None and r["stato"] != "venduta" for r in righe) if nomi and not s else 0,
        "auto": [{"id": r["id"], "auto": " ".join(x for x in (r["marca"], r["modello"]) if x), "targa": r["targa"], "stato": r["stato"], "giorni": int(r["giorni"] or 0),
                  "richiesto": n(r["prezzo"]) or None, "costi": round(n(r["comprata_a"]) + n(r["lavori"]), 2) if r["comprata_a"] is not None else None,
                  "guadagno": guad(r, r["prezzo"]), "societa_id": r["societa_id"], "societa": nomi.get(r["societa_id"])} for r in righe if r["stato"] != "venduta"][:400],
        "nota": "guadagno prima delle tasse e dell'IVA del margine; dove manca il prezzo d'acquisto l'auto non è contata"}


def nota(conn, did: int) -> str:
    ss = elenco(conn, did)
    return ("Società del salone, con conti separati: " + "; ".join(s["nome"] + (f" (P.IVA {s['piva']})" if s["piva"] else " (manca la P.IVA)") for s in ss)
            + ". Quando parla di soldi, fatture o stock di' sempre di quale società, e non sommarle se non lo chiede.") if ss else ""


_S, _I = "string", "integer"
STRUMENTI = [
    ("societa", "Le società del salone con conti separati (partite IVA diverse): elenco, aggiungi (nome e partita IVA), modifica, togli, assegna le auto a una società.",
     {"azione": {"type": _S, "enum": ["elenco", "aggiungi", "modifica", "togli", "assegna"]}, "nome": {"type": _S}, "nuovo_nome": {"type": _S}, "piva": {"type": _S},
      "auto": {"type": "array", "items": {"type": _S}, "description": "assegna: targhe o nomi delle auto"},
      "tutte_senza": {"type": "boolean", "description": "assegna tutte le auto che non hanno ancora una società"}}, ["azione"], False),
    ("andamento_societa", "I numeri di una società o di tutte: auto in vendita e valore, da quanti giorni sono ferme, vendute del mese e degli ultimi 12 mesi, guadagno, da pagare "
                          "e da incassare, costi e guadagno di ogni auto.", {"societa": {"type": _S, "description": "nome; vuoto = tutte insieme"}}, [], False),
]
GESTORI = {"societa": societa, "andamento_societa": andamento}
NOTA = [nota]
REGISTRA = {"societa": lambda a, o: f"società: {a.get('azione')} {a.get('nome') or ''}".strip()}
