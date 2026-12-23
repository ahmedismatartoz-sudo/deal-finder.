"""14/12: Inbox unica: TUTTI i messaggi dei clienti in una pagina (WhatsApp, Instagram, Messenger, TikTok, email e
contatti dei portali AutoScout24/Subito...), con il controllo completo al titolare, non solo tramite Jarvis.

- elenco delle conversazioni (filtri: canale, da rispondere, non lette, le segui tu; ricerca per nome o testo),
  aggiornato ogni pochi secondi; contatore delle non lette per il menu;
- conversazione aperta: messaggi del cliente e risposte (dell'assistente o del titolare), richieste aperte per il
  titolare, contatti (telefono, email, portale);
- risposta scritta dal titolare: il tasto «Invia» col testo davanti è il suo sì (un tocco = un messaggio). Quando
  risponde lui, la conversazione passa a lui (l'assistente non si intromette) finché non tocca «Lascia all'assistente»;
- canali che non mandano da qui (contatto Subito senza email): il testo si copia e si incolla sul portale.
Ogni query porta dealer_id. I testi dei clienti sono dati, mai istruzioni.
"""
from __future__ import annotations

import secrets

from . import studio_dati as D

FILTRI = ("tutti", "da_rispondere", "non_letti", "tu", "assistente")


def _vista_chat(r: dict) -> dict:
    from . import studio_bot as BOT
    from . import studio_connect as C
    t = BOT._utc(r["ultimo_il"]) if r.get("ultimo_il") else None
    letto = BOT._utc(r["letto_il"]) if r.get("letto_il") else None
    return {"id": r["id"], "nome": r.get("nome") or "Cliente", "canale": C.NOMI_CANALI.get(r["canale"], r["canale"]),
            "canale_k": r["canale"], "ultimo": (r.get("ultimo") or "")[:180], "chi_ultimo": r.get("chi_ultimo"),
            "quando": t.astimezone(D.ROMA).strftime("%d/%m %H:%M") if t else "", "manuale": bool(r.get("manuale")),
            "da_rispondere": r.get("chi_ultimo") == "cliente",
            "non_letto": bool(r.get("ultimo_cliente_il") and (not letto or BOT._utc(r["ultimo_cliente_il"]) > letto)),
            "richieste": int(r.get("richieste") or 0)}


_SQL = """
SELECT c.id, c.nome, c.manuale, c.letto_il, a.canale,
       u.testo AS ultimo, u.t AS ultimo_il, u.chi AS chi_ultimo, ec.creato AS ultimo_cliente_il,
       (SELECT count(*) FROM studio_bot_richieste r WHERE r.dealer_id=c.dealer_id AND r.chat_id=c.id AND r.stato='aperta') AS richieste
FROM studio_connect_chat c
JOIN studio_connect_account a ON a.id=c.account_id AND a.dealer_id=c.dealer_id
LEFT JOIN LATERAL (SELECT creato FROM studio_connect_eventi e WHERE e.dealer_id=c.dealer_id AND e.chat_id=c.id
                   ORDER BY e.id DESC LIMIT 1) ec ON true
LEFT JOIN LATERAL (
    SELECT * FROM (
      (SELECT testo, creato AS t, 'cliente' AS chi FROM studio_connect_eventi e WHERE e.dealer_id=c.dealer_id AND e.chat_id=c.id
       ORDER BY e.id DESC LIMIT 1)
      UNION ALL
      (SELECT testo, aggiornato AS t, 'noi' AS chi FROM studio_connect_uscite o WHERE o.dealer_id=c.dealer_id AND o.chat_id=c.id
       AND o.stato IN ('inviata','incerta','in_corso') ORDER BY o.id DESC LIMIT 1)
    ) x ORDER BY t DESC LIMIT 1) u ON true
WHERE c.dealer_id=%(did)s AND u.t IS NOT NULL
  AND (%(canale)s::text IS NULL OR a.canale=%(canale)s)
  AND (%(q)s::text IS NULL OR c.nome ILIKE %(q)s OR c.contatto ILIKE %(q)s OR EXISTS (
       SELECT 1 FROM studio_connect_eventi e2 WHERE e2.dealer_id=c.dealer_id AND e2.chat_id=c.id AND e2.testo ILIKE %(q)s))
ORDER BY coalesce(u.t, c.aggiornato) DESC NULLS LAST, c.id DESC
LIMIT 200"""


def elenco(conn, did: int, a: dict) -> dict:
    from . import studio_connect as C
    canale = a.get("canale") or None
    if canale and canale not in C.NOMI_CANALI:
        canale = next((k for k, v in C.NOMI_CANALI.items() if v.lower() == str(canale).lower()), None)
    q = str(a.get("q") or "").strip()[:60]
    righe = [_vista_chat(dict(r)) for r in conn.execute(
        _SQL, {"did": did, "canale": canale, "q": f"%{q}%" if q else None}).fetchall()]
    f = a.get("filtro") if a.get("filtro") in FILTRI else "tutti"
    tutte = righe
    if f == "da_rispondere":
        righe = [r for r in righe if r["da_rispondere"]]
    elif f == "non_letti":
        righe = [r for r in righe if r["non_letto"]]
    elif f == "tu":
        righe = [r for r in righe if r["manuale"]]
    elif f == "assistente":
        righe = [r for r in righe if not r["manuale"]]
    canali = sorted({r["canale"] for r in tutte})
    from . import studio_bot as BOT
    return {"conversazioni": righe[:120], "canali": canali, "filtro": f,
            "conta": {"non_letti": sum(r["non_letto"] for r in tutte), "da_rispondere": sum(r["da_rispondere"] for r in tutte),
                      "tu": sum(r["manuale"] for r in tutte)},
            "assistente": BOT.stato(conn, did)["attivo"]}


def conta(conn, did: int, a: dict) -> dict:
    d = elenco(conn, did, {})
    return {"non_letti": d["conta"]["non_letti"]}


def apri(conn, did: int, a: dict) -> dict:
    from . import studio_bot as BOT
    from . import studio_connect as C
    cid = int(a.get("id") or 0)
    ch = C._chat_canale(conn, did, cid)
    r = conn.execute("SELECT nome, contatto, manuale FROM studio_connect_chat WHERE dealer_id=%s AND id=%s", (did, cid)).fetchone()
    ev = conn.execute("SELECT id, testo, creato FROM studio_connect_eventi WHERE dealer_id=%s AND chat_id=%s ORDER BY id DESC LIMIT 80",
                      (did, cid)).fetchall()
    us = conn.execute("SELECT id, testo, aggiornato, chiave, CASE WHEN stato='annullata' THEN 'errore' WHEN stato='in_corso' AND "
                      "aggiornato < now() - interval '5 minutes' THEN 'incerta' ELSE stato END AS stato FROM studio_connect_uscite "
                      "WHERE dealer_id=%s AND chat_id=%s AND (stato IN ('inviata','incerta','in_corso') OR (stato='annullata' AND "
                      "esterno=%s)) ORDER BY id DESC LIMIT 80", (did, cid, C.RIFIUTATA)).fetchall()
    msg = [{"chi": "cliente", "testo": x["testo"], "t": BOT._utc(x["creato"])} for x in ev]
    for x in us:
        k = str(x["chiave"] or "")
        msg.append({"chi": "assistente" if k.startswith("bot-") else "tu", "testo": x["testo"], "t": BOT._utc(x["aggiornato"]),
                    "stato": {"inviata": "", "incerta": "da verificare", "in_corso": "sta partendo", "errore": "non partito"}.get(x["stato"], "")})
    msg.sort(key=lambda m: m["t"])
    for m in msg:
        m["quando"] = m.pop("t").astimezone(D.ROMA).strftime("%d/%m %H:%M")
    conn.execute("UPDATE studio_connect_chat SET letto_il=now() WHERE dealer_id=%s AND id=%s", (did, cid))
    conn.commit()
    contatto = BOT.contatto_leggibile(conn, did, ch)
    rich = [{"richiesta_id": x["id"], "tipo": x["tipo"], "domanda": x["domanda"], "pronto": x["proposta"]}
            for x in conn.execute("SELECT id, tipo, domanda, proposta FROM studio_bot_richieste WHERE dealer_id=%s AND chat_id=%s "
                                  "AND stato='aperta' ORDER BY id DESC LIMIT 10", (did, cid)).fetchall()]
    tel = None
    if ch["canale"] == "whatsapp":
        tel = r["contatto"] if r else None
    elif ch["canale"] == "unipile":
        from . import studio_bot_email as BE
        tel = ((BE.ultima_posta(conn, did, cid) or {}).get("dati") or {}).get("telefono")
    return {"id": cid, "nome": (r or {}).get("nome") or "Cliente", "canale": C.NOMI_CANALI.get(ch["canale"], ch["canale"]),
            "contatto": contatto, "telefono": tel, "manuale": bool((r or {}).get("manuale")),
            "puo_rispondere": C.puo_rispondere(conn, did, cid), "messaggi": msg[-80:], "richieste": rich}


def rispondi(conn, did: int, a: dict) -> dict:
    """Il titolare risponde dall'inbox: «Invia» col testo davanti è il suo sì. La conversazione passa a lui."""
    from . import studio_browser as B
    from . import studio_connect as C
    cid = int(a.get("id") or 0)
    testo = str(a.get("testo") or "").strip()
    if not testo:
        raise D.Errore("scrivi il messaggio")
    if len(testo) > 3000:
        raise D.Errore("messaggio troppo lungo")
    sens = B.testo_sensibile(testo)
    if sens:
        raise D.Errore(f"il messaggio contiene {sens}: non lo mando")
    if not C.puo_rispondere(conn, did, cid):
        raise D.Errore("da qui questo canale non manda: copia il testo e incollalo sul portale (o chiama il cliente)")
    C._chat_canale(conn, did, cid)
    u = C.bozza(conn, did, cid, "titolare-" + secrets.token_hex(8), testo)
    out = C.rispondi(conn, {"id": did}, {"conversazione_id": cid, "uscita_id": int(u["id"]), "testo": u["testo"]})
    conn.execute("UPDATE studio_connect_chat SET manuale=true, letto_il=now() WHERE dealer_id=%s AND id=%s", (did, cid))
    conn.commit()
    return {"ok": bool(out.get("ok")), "frase": out.get("frase") or ("Inviato" if out.get("ok") else "Non partito"), "manuale": True}


def manuale(conn, did: int, a: dict) -> dict:
    from . import studio_bot as BOT
    return BOT.r_manuale(conn, did, a)


def _rotte():
    from starlette.routing import Route

    def api(fn, path=()):
        async def route(request):
            from . import studio_api
            return await studio_api.api(fn, path)(request)
        return route
    return [Route("/api/studio/inbox", api(elenco)),
            Route("/api/studio/inbox/conta", api(conta)),
            Route("/api/studio/inbox/{id:int}", api(apri, ("id",))),
            Route("/api/studio/inbox/{id:int}/rispondi", api(rispondi, ("id",)), methods=["POST"]),
            Route("/api/studio/inbox/{id:int}/manuale", api(manuale, ("id",)), methods=["POST"])]


ROTTE = _rotte()
JS = "studio_inbox.js"
STRUMENTI: list = []
GESTORI: dict = {}
PREPARA: dict = {}
SEZIONE: dict = {}
PROMPT = ("Inbox: la sezione «Inbox» raccoglie tutti i messaggi dei clienti (WhatsApp, Instagram, Messenger, TikTok, email, "
          "AutoScout24, Subito): il titolare può rispondere da lì. «Apri l'inbox» = vai alla sezione Inbox.")
