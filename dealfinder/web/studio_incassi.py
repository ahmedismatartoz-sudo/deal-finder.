"""01/01 (Gruppo ASC, titolare: «arriverà un bonifico da Rossi da mille euro, quando arriva segnalo da solo dentro la Peugeot 207»): i soldi di ogni auto.

Un pagamento può essere arrivato (acconto, contanti, bonifico) o atteso. Quello atteso si chiude da solo quando nei movimenti della banca (collegata o
estratto conto caricato) compare un'entrata con quell'importo e quel nome. Importo giusto ma nome diverso, o il contrario: si avvisa, non si segna."""
from __future__ import annotations

import json
import re

from . import studio_dati as D

GIORNI_INDIETRO = 10                 # un bonifico arrivato poco prima che lo dicesse vale lo stesso
_VUOTE = {"srl", "srls", "spa", "sas", "snc", "di", "del", "della", "e", "il", "la", "signor", "signora", "sig", "da", "ditta"}


def _eur(v) -> str:
    v = float(v or 0)
    return (f"{v:,.2f}" if v % 1 else f"{v:,.0f}").replace(",", "X").replace(".", ",").replace("X", ".") + " €"


def _parole(t) -> set:
    import unicodedata
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()
    return {w for w in re.findall(r"[a-z]{3,}", t) if w not in _VUOTE}


def _nome(a: dict) -> str:
    return " ".join(str(x) for x in (a.get("marca"), a.get("modello"), a.get("anno")) if x)


def riepilogo(conn, did: int, ids: list[int]) -> dict:
    """{auto_id: {"arrivati", "attesi"}} per lo Stock."""
    if not ids:
        return {}
    return {r["auto_id"]: {"arrivati": float(r["a"] or 0), "attesi": float(r["t"] or 0)} for r in conn.execute(
        "SELECT auto_id, sum(importo) FILTER (WHERE stato='arrivato') AS a, sum(importo) FILTER (WHERE stato='atteso') AS t FROM studio_incassi "
        "WHERE dealer_id=%s AND auto_id = ANY(%s::bigint[]) GROUP BY auto_id", (did, list(ids))).fetchall()}


def accordo(conn, did: int, auto_id: int) -> dict | None:
    """Cosa dice l'ultimo contratto di vendita (o la prenotazione) di quest'auto: totale con le voci, permuta, finanziato, chi compra. Da lì si
    sa quanto manca davvero, a chi scrivere e quale trattativa è chiusa."""
    from . import contratto_voci as CV
    r = conn.execute("SELECT id, estratto->'carta'->'dati' AS d FROM studio_chat_file WHERE dealer_id=%s AND estratto->'carta'->>'auto_id'=%s AND estratto->'carta'->>'tipo' IN ('vendita','caparra') "
                     "ORDER BY (estratto->'carta'->>'tipo'='vendita') DESC, id DESC LIMIT 1", (did, str(int(auto_id)))).fetchone()
    d = r["d"] if r else None
    d = json.loads(d) if isinstance(d, str) else d
    if not isinstance(d, dict):
        return None
    perm, c = d.get("permuta") or {}, d.get("cliente") or {}
    cli = D.trova_cliente(conn, did, cliente_id=c["_id"]) if c.get("_id") else None
    return {"totale": CV.totale(d), "permuta": float(perm.get("valore") or 0) if perm.get("presente") else 0.0, "finanziato": float(d.get("finanziato") or 0),
            "cliente_id": (cli or {}).get("id"), "cliente": (cli or {}).get("nome") or " ".join(str(c[k]) for k in ("nome", "cognome") if c.get(k)) or c.get("denominazione"),
            "telefono": (cli or {}).get("telefono") or c.get("telefono")}


def _scheda(conn, did: int, g: dict) -> dict:
    rr = [dict(r) for r in conn.execute("SELECT id, importo, da, stato, data::text AS data, nota FROM studio_incassi WHERE dealer_id=%s AND auto_id=%s ORDER BY id", (did, g["id"])).fetchall()]
    for r in rr:
        r["importo"] = float(r["importo"])
    prezzo = float(g.get("venduta_a") or g.get("prezzo") or 0)
    arr = round(sum(r["importo"] for r in rr if r["stato"] == "arrivato"), 2)
    a, in_meno, dal_contratto = accordo(conn, did, g["id"]), 0.0, {}
    if a and a["totale"]:                                  # il prezzo concordato, non quello esposto; la permuta è già un pagamento
        prezzo, in_meno = a["totale"], a["permuta"] + a["finanziato"]
        dal_contratto = {"cliente": a["cliente"], "dal_contratto": True, **({"permuta": a["permuta"]} if a["permuta"] else {}), **({"finanziato": a["finanziato"]} if a["finanziato"] else {})}
    return {"auto_id": g["id"], "auto": _nome(g), "prezzo": prezzo or None, "incassati": arr, "attesi": round(sum(r["importo"] for r in rr if r["stato"] == "atteso"), 2),
            "manca": round(max(0.0, prezzo - in_meno - arr), 2) if prezzo else None, **dal_contratto, "pagamenti": rr}


def abbina(conn, did: int, ids: list[int] | None = None) -> dict:
    """I pagamenti attesi contro le entrate della banca. Sicuro = stesso importo, stesso nome, uno solo da tutte e due le parti."""
    out = {"arrivati": 0, "dubbi": 0}
    attesi = [dict(r) for r in conn.execute("SELECT i.*, g.marca, g.modello, g.anno FROM studio_incassi i JOIN gestionale_auto g ON g.id=i.auto_id WHERE i.dealer_id=%s AND i.stato='atteso' "
                                            "ORDER BY i.id", (did,)).fetchall()]
    if not attesi:
        return out
    movs = [dict(r) for r in conn.execute("SELECT m.id, m.data::text AS data, m.importo, m.controparte, m.descrizione FROM studio_conti_movimenti m WHERE m.dealer_id=%s AND m.importo > 0 AND "
                                          "m.data >= (SELECT min(creato)::date FROM studio_incassi WHERE dealer_id=%s AND stato='atteso') - %s AND "
                                          "NOT EXISTS (SELECT 1 FROM studio_incassi i WHERE i.movimento_id=m.id) AND (%s::bigint[] IS NULL OR m.id = ANY(%s::bigint[])) ORDER BY m.data, m.id LIMIT 500",
                                          (did, did, GIORNI_INDIETRO, ids, ids)).fetchall()]
    chi = lambda m: _parole(f"{m['controparte'] or ''} {m['descrizione'] or ''}")          # noqa: E731
    stesso_nome = lambda a, m: bool(_parole(a["da"])) and _parole(a["da"]) <= chi(m)        # noqa: E731
    nome_in_parte = lambda a, m: bool(_parole(a["da"]) & chi(m))                           # noqa: E731  «Mario Rossi» e in banca «ROSSI M.»
    uguale = lambda a, m: abs(float(a["importo"]) - float(m["importo"])) < .01              # noqa: E731
    for m in movs:
        giusti = [a for a in attesi if uguale(a, m) and stesso_nome(a, m)]
        if giusti and len({a["auto_id"] for a in giusti}) == 1:               # due rate uguali della stessa auto: una per bonifico
            a = giusti[0]
            conn.execute("UPDATE studio_incassi SET stato='arrivato', data=%s, movimento_id=%s WHERE id=%s AND stato='atteso'", (m["data"], m["id"], a["id"]))
            conn.execute("UPDATE studio_conti_movimenti SET gestionale_auto_id=%s, categoria='vendita_auto', categoria_da='collegamento', proposta=NULL "
                         "WHERE id=%s AND dealer_id=%s AND fattura_id IS NULL", (a["auto_id"], m["id"], did))
            attesi.remove(a)
            out["arrivati"] += 1
            D.avviso(conn, did, "conti", f"incasso:{a['id']}", f"Arrivati {_eur(a['importo'])} da {a['da']}", f"L'ho segnato nella {_nome(a)}.", {"auto_id": a["auto_id"]})
            continue
        vicini = giusti or [a for a in attesi if stesso_nome(a, m) or (uguale(a, m) and (nome_in_parte(a, m) or not _parole(a["da"])))]
        if vicini:
            out["dubbi"] += 1
            a = vicini[0]
            D.avviso(conn, did, "conti", f"incasso_dubbio:{m['id']}", f"Arrivati {_eur(m['importo'])} da {str(m['controparte'] or 'chi non so')[:60]}",
                     (f"Aspettavi {_eur(a['importo'])}" + (f" da {a['da']}" if a["da"] else "") + f" per la {_nome(a)}: è questo? Dimmelo e lo segno."), {"auto_id": a["auto_id"]})
    conn.commit()
    return out


def storni(conn, did: int, ids: list[int]) -> int:
    """Un'uscita uguale a un pagamento già segnato, con lo stesso nome: può essere uno storno. Si avvisa, non si toglie niente da soli."""
    n = 0
    for r in conn.execute("SELECT m.id, m.importo, m.controparte, m.descrizione, i.da, i.auto_id, g.marca, g.modello, g.anno FROM studio_conti_movimenti m JOIN studio_incassi i ON "
                          "i.dealer_id=m.dealer_id AND i.stato='arrivato' AND i.importo = -m.importo AND m.data >= i.data JOIN gestionale_auto g ON g.id=i.auto_id "
                          "WHERE m.dealer_id=%s AND m.id = ANY(%s::bigint[]) AND m.importo < 0", (did, ids)).fetchall():
        if _parole(r["da"]) and _parole(r["da"]) & _parole(f"{r['controparte'] or ''} {r['descrizione'] or ''}"):
            n += D.avviso(conn, did, "conti", f"incasso_storno:{r['id']}", f"Usciti {_eur(-r['importo'])} con il nome di {r['da']}",
                          f"È uguale al pagamento segnato nella {_nome(r)}: se è tornato indietro dimmelo e lo tolgo.", {"auto_id": r["auto_id"]}, urgente=True)
    conn.commit()
    return n


def _auto(conn, did: int, a: dict) -> dict:
    """L'auto detta, anche appena venduta (il saldo arriva quasi sempre dopo la vendita)."""
    return D._auto_salone(conn, did, {"id": a.get("id"), "testo": a.get("testo")}, D.VENDUTE_GIORNI)


def pagamenti_auto(conn, user: dict, a: dict) -> dict:
    did, az = user["id"], str(a.get("azione") or "elenco")
    if az == "elenco" and not (a.get("id") or a.get("testo")):
        rr = conn.execute("SELECT DISTINCT auto_id FROM studio_incassi WHERE dealer_id=%s AND (stato='atteso' OR creato > now() - interval '60 days') LIMIT 60", (did,)).fetchall()
        return {"ok": True, "auto": [_scheda(conn, did, dict(conn.execute("SELECT * FROM gestionale_auto WHERE id=%s AND dealer_id=%s", (r["auto_id"], did)).fetchone())) for r in rr]}
    if az == "togli":
        r = conn.execute("DELETE FROM studio_incassi WHERE id=%s AND dealer_id=%s RETURNING auto_id, movimento_id", (D.intero(a.get("pagamento_id"), "pagamento"), did)).fetchone()
        if r and r["movimento_id"]:
            conn.execute("UPDATE studio_conti_movimenti SET gestionale_auto_id=NULL, categoria='altro' WHERE id=%s AND dealer_id=%s AND fattura_id IS NULL", (r["movimento_id"], did))
        conn.commit()
        if not r:
            raise D.Errore("non trovo quel pagamento")
        return {"ok": True, **_scheda(conn, did, dict(conn.execute("SELECT * FROM gestionale_auto WHERE id=%s", (r["auto_id"],)).fetchone()))}
    g = _auto(conn, did, a)
    if az in ("segna", "aspetta"):
        da, imp = D.testo(a.get("da"), 120), D.num(a.get("importo"))
        pid = a.get("pagamento_id")
        if az == "segna" and pid not in (None, ""):                         # «sì, è questo»: quello atteso è arrivato
            r = conn.execute("UPDATE studio_incassi SET stato='arrivato', data=CURRENT_DATE, importo=COALESCE(%s, importo) WHERE id=%s AND dealer_id=%s AND auto_id=%s RETURNING id",
                             (imp, D.intero(pid, "pagamento"), did, g["id"])).fetchone()
            if not r:
                raise D.Errore("non trovo quel pagamento")
        else:
            if not imp or imp <= 0 or imp > 1_000_000:
                raise D.Errore("dimmi l'importo")
            if az == "aspetta" and not da:
                raise D.Errore("da chi arriva? mi serve il nome per riconoscerlo")
            conn.execute("INSERT INTO studio_incassi (dealer_id, auto_id, importo, da, stato, data, nota) VALUES (%s,%s,%s,%s,%s, CASE WHEN %s='arrivato' THEN CURRENT_DATE END, %s)",
                         (did, g["id"], imp, da, "atteso" if az == "aspetta" else "arrivato", "atteso" if az == "aspetta" else "arrivato", D.testo(a.get("nota"), 300)))
        conn.commit()
    out = {"ok": True}
    if az == "aspetta":
        gia = abbina(conn, did)
        if gia["arrivati"]:
            out["gia_arrivato"] = True
        elif not conn.execute("SELECT 1 AS x FROM studio_conti_banca WHERE dealer_id=%s AND origine='provider' AND attivo LIMIT 1", (did,)).fetchone():
            out["nota"] = "la banca non è collegata: me ne accorgo quando carica l'estratto conto, o quando me lo dice lui"
    return {**out, **_scheda(conn, did, g)}


STRUMENTI = [("pagamenti_auto", "I soldi che il cliente paga per un'auto dello stock (anche venduta): acconti, saldo, quanto manca. aspetta = «arriverà un bonifico da Rossi da 1000 € per la 207»: quando "
              "entra in banca lo riconosco (importo e nome) e lo segno da solo in quell'auto, con un avviso. segna = già arrivato o preso adesso (contanti, carta, bonifico); con pagamento_id conferma uno "
              "atteso. togli (pagamento_id), elenco.",
              {"azione": {"type": "string", "enum": ["elenco", "aspetta", "segna", "togli"]}, "id": {"type": "integer", "description": "id dell'auto"}, "testo": {"type": "string", "description": "marca, modello o targa"},
               "importo": {"type": "number"}, "da": {"type": "string", "description": "chi paga"}, "nota": {"type": "string"}, "pagamento_id": {"type": "integer"}}, ["azione"], False)]
GESTORI = {"pagamenti_auto": pagamenti_auto}
USA_AUTO = {"pagamenti_auto"}
SEZIONE = {"pagamenti_auto": "stock"}
REGISTRA = {"pagamenti_auto": lambda a, o: None if a.get("azione") == "elenco" else (
    f"tolto un pagamento dalla {o.get('auto')}" if a.get("azione") == "togli" else
    f"{'aspetto' if a.get('azione') == 'aspetta' else 'segnato pagamento'} {_eur(a.get('importo')) if a.get('importo') else ''}{' da ' + str(a['da']) if a.get('da') else ''} per la {o.get('auto')}")}
