"""Strumenti commerciali interni. Nessuna rotta pubblica e nessun potere di invio al modello."""

from datetime import datetime, timedelta
from decimal import Decimal

from . import studio_dati as D
from .studio_connect import bozza, campo, chat_attiva


def auto(conn, did, aid):
    r = conn.execute(
        """SELECT id,marca,modello,prezzo FROM gestionale_auto
                        WHERE dealer_id=%s AND id=%s AND stato <> 'venduta' AND prezzo>0 FOR SHARE""",
        (did, aid),
    ).fetchone()
    if not r:
        raise D.Errore("Auto non disponibile o prezzo da verificare")
    return r


def offerta(conn, did, cid, aid, nome, richiesta):
    """Bozza a prezzo di stock. Nessuna deduzione automatica per sconti o permute."""
    with conn.transaction():
        c = chat_attiva(conn, did, cid)
        g = auto(conn, did, aid)
        modello = f"{g['marca']} {g['modello']}"
        cliente = c["cliente_id"]
        if not cliente:
            cliente = conn.execute(
                """INSERT INTO studio_clienti (dealer_id,nome,note)
                VALUES (%s,%s,%s) RETURNING id""",
                (did, campo(nome, 200), "Da " + c["canale"]),
            ).fetchone()["id"]
            conn.execute(
                "UPDATE studio_connect_chat SET cliente_id=%s WHERE dealer_id=%s AND id=%s",
                (cliente, did, cid),
            )
        t = conn.execute(
            """SELECT id FROM studio_trattative WHERE dealer_id=%s AND cliente_id=%s
            AND gestionale_auto_id=%s AND stato IN ('nuovo','in_corso','preventivo') ORDER BY id DESC LIMIT 1""",
            (did, cliente, aid),
        ).fetchone()
        if not t:
            conn.execute(
                """INSERT INTO studio_trattative
                (dealer_id,cliente_id,fonte,fonte_dettaglio,tipo,gestionale_auto_id,interesse,valore)
                VALUES (%s,%s,'altro',%s,'acquisto',%s,%s,%s)""",
                (did, cliente, c["canale"], aid, modello, g["prezzo"]),
            )
        prezzo = format(Decimal(str(g["prezzo"])), ".2f").replace(".", ",")
        return bozza(
            conn,
            did,
            cid,
            "offerta:" + campo(richiesta, 180),
            f"{modello} · Prezzo indicativo {prezzo} €. Passaggio, extra e permuta da verificare.",
        )


def _orario(inizio, durata, finestre):
    # Le finestre sono fornite dal gestionale, mai dal modello. Senza orari non si prenota.
    if (
        not isinstance(inizio, datetime)
        or not inizio.tzinfo
        or type(durata) is not int
        or not 5 <= durata <= 240
    ):
        raise D.Errore("Orario non valido")
    if inizio <= D.ora() or not any(
        a <= inizio and inizio + timedelta(minutes=durata) <= b for a, b in finestre
    ):
        raise D.Errore("Fuori orario")


def liberi(conn, did, finestre, durata=45):
    out = []
    for dal, al in sorted(finestre):
        if not 5 <= durata <= 240 or al - dal > timedelta(days=1):
            raise D.Errore("Finestra non valida")
        q = dal
        while q + timedelta(minutes=durata) <= al:
            if q > D.ora() and not D._sovrapposti(conn, did, "vendita", q, durata):
                out.append(q)
            q += timedelta(minutes=15)
    return sorted(set(out))


def prenota(conn, did, cid, aid, richiesta, inizio, finestre, durata=45):
    """Chiamare dopo la scelta esplicita del cliente. Una sola visita vendita alla volta per salone."""
    richiesta = campo(richiesta, 180)
    with conn.transaction():
        c = chat_attiva(conn, did, cid)
        gia = conn.execute(
            """SELECT agenda_id FROM studio_connect_visite
            WHERE dealer_id=%s AND chat_id=%s AND chiave=%s""",
            (did, cid, richiesta),
        ).fetchone()
        if gia:
            return gia["agenda_id"]
        if not c["cliente_id"]:
            raise D.Errore("Prima identifica il cliente")
        g = auto(conn, did, aid)
        _orario(inizio, durata, finestre)
        # Serializza le prenotazioni Connect anche se provengono da canali diversi.
        conn.execute("SELECT id FROM dealers WHERE id=%s FOR NO KEY UPDATE", (did,))
        if D._sovrapposti(conn, did, "vendita", inizio, durata):
            raise D.Errore("Orario appena occupato. Proponi un altro orario.")
        titolo = f"Visita {g['marca']} {g['modello']} · {c['canale']}"[:180]
        visita = conn.execute(
            """INSERT INTO studio_agenda
            (dealer_id,tipo,titolo,inizio,durata_min,cliente_id,note)
            VALUES (%s,'vendita',%s,%s,%s,%s,%s) RETURNING id""",
            (did, titolo, inizio, durata, c["cliente_id"], f"Stock {aid} · Connect {cid}"),
        ).fetchone()["id"]
        ora = inizio.astimezone(D.ROMA).strftime("%d/%m/%Y alle %H:%M")
        testo = f"{titolo} · {ora}"
        q = max(D.ora(), inizio - timedelta(minutes=30))
        pid = conn.execute(
            """INSERT INTO studio_promemoria(dealer_id,testo,quando,ora_esplicita)
            VALUES (%s,%s,%s,true) RETURNING id""",
            (did, testo, q),
        ).fetchone()["id"]
        conn.execute(
            """INSERT INTO studio_connect_visite
            (dealer_id,account_id,chat_id,chiave,agenda_id,promemoria_id) VALUES (%s,%s,%s,%s,%s,%s)""",
            (did, c["account_id"], cid, richiesta, visita, pid),
        )
        D.avviso(
            conn, did, "agenda", f"connect:{visita}", "Visita fissata", testo, {"agenda_id": visita}, True
        )
        D.avviso(
            conn,
            did,
            "promemoria",
            f"connect:prom:{pid}",
            "Promemoria",
            testo,
            {"promemoria_id": pid},
            True,
            q,
        )
        bozza(conn, did, cid, "visita:" + richiesta, f"Visita confermata il {ora}.")
        return visita


# ------------------------------------------------------------------ 14/12: Jarvis propone orari e fissa la visita
# Le finestre vengono SOLO dagli orari del salone nel gestionale (Impostazioni: apre, chiude, pausa, giorni), mai dal
# modello. Fissare la visita è un'azione importante (un sì): agenda + promemoria 30 minuti prima + bozza di conferma
# per il cliente (che parte solo con rispondi_cliente, un altro sì).
GIORNI_MAX = 7


def finestre(conn, did, giorni=3, adesso=None):
    from .sito_salone import orari_da_studio
    o = orari_da_studio((D.impostazioni(conn, did) or {}).get("orari") or {})
    oggi = (adesso or D.ora()).astimezone(D.ROMA).date()
    out = []
    for k in range(max(1, min(int(giorni or 3), GIORNI_MAX))):
        g = oggi + timedelta(days=k)
        for a, c in o.get(str(g.isoweekday()), []):
            ha, ma = map(int, a.split(":"))
            hc, mc = map(int, c.split(":"))
            out.append((datetime(g.year, g.month, g.day, ha, ma, tzinfo=D.ROMA),
                        datetime(g.year, g.month, g.day, hc, mc, tzinfo=D.ROMA)))
    return out


_GG = ["lun", "mar", "mer", "gio", "ven", "sab", "dom"]


def _quando(t):
    t = t.astimezone(D.ROMA)
    return f"{_GG[t.weekday()]} {t:%d/%m} alle {t:%H:%M}"


def t_orari(conn, user, a):
    did = user["id"]
    durata = int(a.get("durata") or 45)
    lib = liberi(conn, did, finestre(conn, did, a.get("giorni") or 3), durata)
    # al massimo 2 orari per mezza giornata, 8 in tutto: abbastanza per scegliere, non un elenco infinito
    scelti, visti = [], {}
    for t in lib:
        k = (t.astimezone(D.ROMA).date(), t.astimezone(D.ROMA).hour < 13)
        if visti.get(k, 0) < 2:
            visti[k] = visti.get(k, 0) + 1
            scelti.append(t)
        if len(scelti) >= 8:
            break
    return {"orari": [{"quando": _quando(t), "valore": t.astimezone(D.ROMA).strftime("%Y-%m-%d %H:%M")} for t in scelti],
            "durata_min": durata,
            "nota": "Orari dagli orari del salone e dall'agenda delle visite." if scelti else
                    "Nessun orario libero nei prossimi giorni (o orari del salone non impostati in Impostazioni)."}


def _inizio(v):
    try:
        t = datetime.strptime(str(v or "").strip()[:16], "%Y-%m-%d %H:%M")
    except ValueError:
        raise D.Errore("dimmi giorno e ora della visita (es. 2026-12-15 10:00)")
    return t.replace(tzinfo=D.ROMA)


def prepara_visita(conn, did, a):
    from .studio_connect import NOMI_CANALI, _chat_canale
    c = _chat_canale(conn, did, a.get("conversazione_id"))
    aid = int(a.get("auto_id") or 0)
    g = auto(conn, did, aid)
    inizio = _inizio(a.get("quando"))
    durata = int(a.get("durata") or 45)
    _orario(inizio, durata, finestre(conn, did, GIORNI_MAX))
    if D._sovrapposti(conn, did, "vendita", inizio, durata):
        raise D.Errore("a quell'ora c'è già una visita: proponi un altro orario")
    nome = str(a.get("nome_cliente") or "").strip()
    cliente = conn.execute("SELECT cliente_id FROM studio_connect_chat WHERE dealer_id=%s AND id=%s", (did, c["id"])).fetchone()
    if not (cliente and cliente["cliente_id"]) and not nome:
        raise D.Errore("mi serve il nome del cliente per metterlo in agenda")
    return ({"conversazione_id": c["id"], "auto_id": aid, "quando": inizio.strftime("%Y-%m-%d %H:%M"), "durata": durata,
             "nome_cliente": nome},
            f"fisso la visita per la {g['marca']} {g['modello']} {_quando(inizio)}"
            + (f" con {nome}" if nome else "") + f" (cliente da {NOMI_CANALI.get(c['canale'], c['canale'])}): metto "
            "in agenda e un promemoria 30 minuti prima; la conferma al cliente te la preparo, parte solo se me lo dici",
            {"tipo": "visita", "quando": _quando(inizio)})


def t_fissa(conn, user, a):
    did = user["id"]
    cid, aid = int(a.get("conversazione_id") or 0), int(a.get("auto_id") or 0)
    inizio, durata = _inizio(a.get("quando")), int(a.get("durata") or 45)
    r = conn.execute("SELECT cliente_id FROM studio_connect_chat WHERE dealer_id=%s AND id=%s", (did, cid)).fetchone()
    if r and not r["cliente_id"]:
        offerta(conn, did, cid, aid, str(a.get("nome_cliente") or "").strip() or "Cliente", f"visita:{a.get('quando')}")
    vid = prenota(conn, did, cid, aid, f"jarvis:{aid}:{a.get('quando')}", inizio, finestre(conn, did, GIORNI_MAX), durata)
    return {"ok": True, "agenda_id": vid,
            "frase": f"Visita in agenda {_quando(inizio)}, con promemoria 30 minuti prima. Vuoi che mandi la conferma al cliente?"}


_I = "integer"
STRUMENTI = [
    ("orari_visita", "Gli orari liberi per una visita in salone nei prossimi giorni (dagli orari del salone e dall'agenda). "
     "Usali per proporre 2-3 orari al cliente: mai orari inventati.",
     {"giorni": {"type": _I}, "durata": {"type": _I}}, [], False),
    ("fissa_visita", "Fissa la visita di un cliente che ha scritto (conversazione_id da messaggi_clienti) per un'auto dello "
     "stock (auto_id) all'orario scelto dal cliente ('quando' = un 'valore' di orari_visita). Crea il cliente se manca "
     "(nome_cliente), mette in agenda con promemoria. AZIONE IMPORTANTE: chiede un sì.",
     {"conversazione_id": {"type": _I}, "auto_id": {"type": _I}, "quando": {"type": "string"},
      "nome_cliente": {"type": "string"}, "durata": {"type": _I}}, ["conversazione_id", "auto_id", "quando"], True),
]
GESTORI = {"orari_visita": t_orari, "fissa_visita": t_fissa}
PREPARA = {"fissa_visita": prepara_visita}
SEZIONE = {"orari_visita": "agenda", "fissa_visita": "agenda"}
