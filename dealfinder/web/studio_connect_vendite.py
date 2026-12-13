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
