"""Connect. Solo adapter interni verificati possono registrare profili/eventi.
Le rotte Studio espongono lettura e passaggio all'operatore, mai token o invii.
"""

from starlette.routing import Route

from . import studio_dati as D
from .studio_posta import Cifra

CAPACITA = {
    "instagram": {"lettura", "risposta", "pubblicazione", "statistiche"},
    "facebook": {"lettura", "risposta", "pubblicazione", "statistiche"},
    "whatsapp": {"lettura", "risposta", "invio"},   # 14/12 invio: WhatsApp del salone via Unipile
    "gmail": {"lettura", "risposta"},
    "outlook": {"lettura", "risposta"},
    "unipile": {"lettura", "risposta"},
    "youtube": {"pubblicazione", "statistiche"},
    "tiktok": {"pubblicazione", "statistiche"},
}


def campo(v, limite=255):
    if not isinstance(v, str) or not v.strip() or len(v) > limite:
        raise D.Errore("Dato mancante o troppo lungo")
    return v.strip()


def collega(conn, did, canale, remoto, nome, permessi, credenziali, scadenza=None):
    """Dopo OAuth. Il chiamante passa soltanto permessi effettivamente concessi."""
    if canale not in CAPACITA or not permessi or not set(permessi) <= CAPACITA[canale] or not credenziali:
        raise D.Errore("Controlla account e autorizzazioni")
    with conn.transaction():
        r = conn.execute(
            """
            INSERT INTO studio_connect_account AS a
              (dealer_id,canale,remoto,nome,permessi,credenziali,scadenza)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (dealer_id,canale,remoto) DO UPDATE SET
              nome=excluded.nome,permessi=excluded.permessi,credenziali=excluded.credenziali,
              scadenza=excluded.scadenza,attivo=true,versione=a.versione+1 RETURNING id
            """,
            (
                did,
                canale,
                campo(remoto),
                campo(nome),
                sorted(set(permessi)),
                Cifra.metti(credenziali),
                scadenza,
            ),
        ).fetchone()
        _sospendi(conn, did, r["id"])
        return r["id"]


def _sospendi(conn, did, aid):
    conn.execute(
        """UPDATE studio_connect_uscite SET stato='annullata',aggiornato=now()
                    WHERE dealer_id=%s AND account_id=%s AND stato IN ('bozza','pronta')""",
        (did, aid),
    )


def scollega(conn, did, aid):
    with conn.transaction():
        conn.execute(
            """UPDATE studio_connect_account SET attivo=false,credenziali=NULL,versione=versione+1
                        WHERE dealer_id=%s AND id=%s""",
            (did, aid),
        )
        _sospendi(conn, did, aid)


def ricevi(conn, did, aid, contatto, esterno, testo):
    """Evento già autenticato e filtrato dal connettore. Non accettare gli echi dei propri invii."""
    contatto, esterno, testo = campo(contatto), campo(esterno), campo(testo, 16000)
    with conn.transaction():
        acc = conn.execute(
            """SELECT id FROM studio_connect_account WHERE dealer_id=%s AND id=%s
                              AND attivo AND 'lettura'=ANY(permessi) FOR SHARE""",
            (did, aid),
        ).fetchone()
        if not acc:
            raise D.Errore("Account non autorizzato")
        chat = conn.execute(
            """INSERT INTO studio_connect_chat(dealer_id,account_id,contatto)
            VALUES (%s,%s,%s) ON CONFLICT (dealer_id,account_id,contatto)
            DO UPDATE SET contatto=excluded.contatto RETURNING id,manuale""",
            (did, aid, contatto),
        ).fetchone()
        r = conn.execute(
            """INSERT INTO studio_connect_eventi(dealer_id,account_id,chat_id,esterno,testo)
            VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id""",
            (did, aid, chat["id"], esterno, testo),
        ).fetchone()
        if not r:
            return {"duplicato": True}
        conn.execute(
            "UPDATE studio_connect_chat SET aggiornato=now() WHERE dealer_id=%s AND id=%s", (did, chat["id"])
        )
        return {"chat_id": chat["id"], "evento_id": r["id"], "manuale": chat["manuale"]}


def operatore(conn, did, a):
    manuale = a.get("manuale")
    if type(manuale) is not bool:
        raise D.Errore("Scegli una modalità")
    with conn.transaction():
        r = conn.execute(
            """UPDATE studio_connect_chat SET manuale=%s
            WHERE dealer_id=%s AND id=%s RETURNING id""",
            (manuale, did, a["id"]),
        ).fetchone()
        if not r:
            raise D.Errore("Conversazione non trovata")
        if manuale:
            conn.execute(
                """UPDATE studio_connect_uscite SET stato='annullata', aggiornato=now()
                WHERE dealer_id=%s AND chat_id=%s AND stato IN ('bozza','pronta')""",
                (did, a["id"]),
            )
    return {"ok": True, "manuale": manuale}


def chat_attiva(conn, did, cid):
    r = conn.execute(
        """SELECT c.*,a.versione,a.canale FROM studio_connect_chat c JOIN studio_connect_account a
        ON a.id=c.account_id AND a.dealer_id=c.dealer_id WHERE c.dealer_id=%s AND c.id=%s
        AND NOT c.manuale AND a.attivo AND 'risposta'=ANY(a.permessi)
        AND (a.scadenza IS NULL OR a.scadenza>now()) FOR UPDATE OF c FOR SHARE OF a""",
        (did, cid),
    ).fetchone()
    if not r:
        raise D.Errore("Conversazione in pausa o account da ricollegare")
    return r


def bozza(conn, did, cid, chiave, testo):
    with conn.transaction():
        c = chat_attiva(conn, did, cid)
        return conn.execute(
            """INSERT INTO studio_connect_uscite AS u
            (dealer_id,account_id,chat_id,versione,chiave,testo) VALUES (%s,%s,%s,%s,%s,%s)
            ON CONFLICT(dealer_id,account_id,chat_id,chiave) DO UPDATE SET chiave=u.chiave
            RETURNING id,stato,testo""",
            (did, c["account_id"], cid, c["versione"], campo(chiave), campo(testo, 8000)),
        ).fetchone()


def autorizza(conn, did, cid, uid, testo):
    """Solo dopo approvazione del testo esatto. Nessun invio in questa versione."""
    with conn.transaction():
        c = chat_attiva(conn, did, cid)
        r = conn.execute(
            """UPDATE studio_connect_uscite SET stato='pronta',aggiornato=now()
            WHERE dealer_id=%s AND chat_id=%s AND id=%s AND versione=%s AND stato='bozza'
            AND testo=%s RETURNING id""",
            (did, cid, uid, c["versione"], testo),
        ).fetchone()
        if not r:
            raise D.Errore("Bozza non confermabile")
        return r["id"]


def prendi(conn, did):
    """Riserva una sola operazione. Nessun reinvio automatico dopo un esito incerto."""
    with conn.transaction():
        return conn.execute(
            """WITH scelta AS (
          SELECT u.id FROM studio_connect_uscite u
          JOIN studio_connect_account a ON a.id=u.account_id AND a.dealer_id=u.dealer_id
          JOIN studio_connect_chat c ON c.id=u.chat_id AND c.dealer_id=u.dealer_id
          WHERE u.dealer_id=%s AND u.stato='pronta' AND NOT c.manuale AND a.attivo
          AND 'risposta'=ANY(a.permessi) AND u.versione=a.versione AND (a.scadenza IS NULL OR a.scadenza>now())
          ORDER BY u.id LIMIT 1 FOR UPDATE OF u,c,a SKIP LOCKED)
          UPDATE studio_connect_uscite u SET stato='in_corso',aggiornato=now()
          FROM scelta WHERE u.id=scelta.id RETURNING u.*""",
            (did,),
        ).fetchone()


def esito(conn, did, uid, esterno=None):
    with conn.transaction():
        conn.execute(
            """UPDATE studio_connect_uscite SET stato=%s,esterno=%s,aggiornato=now()
                        WHERE dealer_id=%s AND id=%s AND stato IN ('in_corso','incerta')""",
            ("inviata" if esterno else "incerta", esterno, did, uid),
        )


def inbox(conn, did, a):
    righe = conn.execute(
        """SELECT c.id,c.manuale,c.contatto,a.canale,a.nome,e.testo,e.creato
        FROM studio_connect_chat c JOIN studio_connect_account a ON a.id=c.account_id AND a.dealer_id=c.dealer_id
        JOIN LATERAL (SELECT testo,creato FROM studio_connect_eventi WHERE dealer_id=c.dealer_id AND chat_id=c.id
                      ORDER BY id DESC LIMIT 1) e ON true
        WHERE c.dealer_id=%s AND a.attivo ORDER BY c.aggiornato DESC,c.id DESC LIMIT 50""",
        (did,),
    ).fetchall()
    return {
        "conversazioni": [
            dict(r, creato=r["creato"].isoformat(), testo=r["testo"][:300])
            for r in righe
        ]
    }


def riepilogo(conn, user, a):
    did = user["id"]
    # Mai esporre a Jarvis il testo non fidato nel riepilogo dei canali.
    return {
        "canali": [
            dict(r)
            for r in conn.execute(
                """
        SELECT a.canale,a.nome,a.permessi, count(c.id) AS conversazioni,
               count(c.id) FILTER (WHERE c.manuale) AS manuali
        FROM studio_connect_account a LEFT JOIN studio_connect_chat c
        ON a.id=c.account_id AND a.dealer_id=c.dealer_id
        WHERE a.dealer_id=%s AND a.attivo GROUP BY a.id ORDER BY a.id""",
                (did,),
            ).fetchall()
        ]
    }


def _api(fn, path=()):
    async def route(request):
        from . import studio_api

        return await studio_api.api(fn, path)(request)

    return route


ROTTE = [
    Route("/api/studio/connect/inbox", _api(inbox)),
    Route("/api/studio/connect/chat/{id:int}/operatore", _api(operatore, ("id",)), methods=["POST"]),
]
STRUMENTI = [
    (
        "riepilogo_connect",
        ("Conteggio delle conversazioni della nuova Inbox Connect per profilo. "
        "Per le integrazioni precedenti usa collegamenti_stato."),
        {},
        [],
        False,
    )
]
GESTORI = {"riepilogo_connect": riepilogo}
SEZIONE = {"riepilogo_connect": "social"}
