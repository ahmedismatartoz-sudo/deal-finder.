"""Skovo Studio: il diario «mentre eri fuori» (20/12).

Jarvis e le automazioni lavorano anche quando il titolare non c'è: il bot risponde ai clienti su Instagram e WhatsApp,
fissa le visite, passa al titolare le chat difficili; il deal finder trova le auto; partono i promemoria. Ognuno di
questi punti scrive UNA riga qui (annota, che non solleva mai eccezioni verso chi la chiama). Quando il titolare torna,
racconto() dice in poche parole cosa è successo («Mentre eri fuori ho risposto a 12 clienti, fissato 3 appuntamenti
(Rossi domani alle 10…) e ti ho trovato una Golf…»): lo legge Jarvis con «cosa mi sono perso» e il «buongiorno».

«Mentre eri fuori» = dall'ultima volta che il titolare ha parlato con Jarvis (studio_diario_visite, aggiornata da
visto() dopo ogni frase; una pausa di VISITA_PAUSA_MIN minuti apre una visita nuova), se no le ultime 24 ore.
Ogni query filtra per dealer_id. Tabelle della migrazione 110.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta, timezone

from . import studio_dati as D

log = logging.getLogger("studio")

VISITA_PAUSA_MIN = 30          # più di 30 minuti senza parlare con Jarvis = era fuori
ORE_PREDEFINITE = 24           # senza visite note: le ultime 24 ore
GIORNI_MAX = 7                 # il racconto non va mai più indietro di una settimana
TESTO_MAX = 300
NOMI_MAX = 3                   # quanti appuntamenti/affari si nominano nel racconto
TIPI = ("risposta", "appuntamento", "passato", "affare", "promemoria", "azione")


def _riga(t) -> str:
    return re.sub(r"\s+", " ", str(t or "")).strip()[:TESTO_MAX]


def annota(conn, did, tipo: str, testo: str, dati: dict | None = None) -> bool:
    """Scrive una riga nel diario. Mai un'eccezione verso chi chiama (bot, cacce, promemoria): se la tabella non c'è
    o il database dice di no, si scrive nel log e si va avanti. Ritorna True se la riga è stata scritta."""
    try:
        if not did or not str(testo or "").strip():
            return False
        from . import studio_browser as B
        if B.testo_sensibile(testo):                           # mai carte o IBAN nel diario
            return False
    except Exception:
        return False
    # in una transazione aperta del chiamante: un SAVEPOINT, così se la riga non si scrive (tabella non ancora migrata)
    # si torna indietro solo lei e il lavoro del chiamante resta com'era
    sp = getattr(conn, "autocommit", True) is False
    try:
        if sp:
            conn.execute("SAVEPOINT studio_diario")
        conn.execute("INSERT INTO studio_diario (dealer_id, tipo, testo, dati) VALUES (%s, %s, %s, %s)",
                     (int(did), str(tipo or "altro")[:30], _riga(testo), D.J(dati or {})))
        if sp:
            conn.execute("RELEASE SAVEPOINT studio_diario")
        conn.commit()
        return True
    except Exception as e:
        try:
            if not sp:
                raise RuntimeError
            conn.execute("ROLLBACK TO SAVEPOINT studio_diario")
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
        log.info("STUDIO diario non scritto (%s): %s", tipo, type(e).__name__)
        return False


# ------------------------------------------------------------------ ganci (una riga nei moduli che lavorano da soli)
def dal_bot(conn, did: int, cid: int, nome: str, out: dict) -> None:
    """Dopo un giro del bot clienti (studio_bot.rispondi): risposta mandata, appuntamento fissato, chat passata."""
    try:
        out = out if isinstance(out, dict) else {}
        fatto = str(out.get("fatto") or "")
        chi = _riga(nome)[:60] or "un cliente"
        base = {"chat_id": cid, "cliente": chi}
        if out.get("appuntamento"):
            quando = _quando_appuntamento(conn, did, out)
            if quando and type(out.get("appuntamento")) is int:      # id in agenda (True = visita, senza id)
                r = conn.execute("SELECT c.nome FROM studio_agenda g LEFT JOIN studio_clienti c ON c.id=g.cliente_id "
                                 "WHERE g.id=%s AND g.dealer_id=%s", (out["appuntamento"], did)).fetchone()
                if r and r.get("nome") and chi == "un cliente":
                    chi = _riga(r["nome"])[:60]
                    base["cliente"] = chi
            annota(conn, did, "appuntamento", f"fissato un appuntamento con {chi}" + (f" ({_detto(quando)})" if quando else ""),
                   {**base, "quando": quando.isoformat() if quando else None})
        if fatto == "risposto" and out.get("mandato"):
            annota(conn, did, "risposta", f"risposto a {chi}", base)
        elif fatto == "passato":
            annota(conn, did, "passato", f"passato a te la chat di {chi}", base)
        elif fatto == "personale":
            annota(conn, did, "passato", f"lasciato a te un messaggio personale di {chi}", base)
        elif fatto == "notte" and out.get("mandato"):
            annota(conn, did, "risposta", f"risposto di notte a {chi} che lo richiamate domani", {**base, "notte": True})
    except Exception as e:
        try:
            conn.rollback()
        except Exception:
            pass
        log.info("STUDIO diario bot: %s", type(e).__name__)


def _quando_appuntamento(conn, did, out: dict) -> datetime | None:
    try:
        if out.get("visita"):
            return datetime.strptime(str(out["visita"])[:16], "%Y-%m-%d %H:%M").replace(tzinfo=D.ROMA)
        if isinstance(out.get("appuntamento"), int) and not isinstance(out.get("appuntamento"), bool):
            r = conn.execute("SELECT inizio FROM studio_agenda WHERE id=%s AND dealer_id=%s", (out["appuntamento"], did)).fetchone()
            return D.dt(r["inizio"]) if r else None
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
    return None


def affare(conn, did: int, titolo: str, dati: dict | None = None) -> None:
    """Il deal finder ha avvisato il titolare di un'auto (cacce in Germania/Italia, ricerche salvate)."""
    annota(conn, did, "affare", _riga(titolo), dati)


def promemoria(conn, did: int, testo: str, pid=None) -> None:
    annota(conn, did, "promemoria", f"ricordato: {_riga(testo)}", {"promemoria_id": pid})


# ------------------------------------------------------------------ visite del titolare
def visto(conn, did: int, adesso: datetime | None = None) -> None:
    """Il titolare ha appena parlato con Jarvis: segna la visita (dopo una pausa lunga, l'assenza parte dall'ultima)."""
    adesso = adesso or datetime.now(timezone.utc)
    try:
        conn.execute(
            "INSERT INTO studio_diario_visite (dealer_id, ultima, fuori_dal) VALUES (%s, %s::timestamptz, NULL) ON CONFLICT (dealer_id) DO UPDATE "
            "SET fuori_dal = CASE WHEN %s::timestamptz - studio_diario_visite.ultima > make_interval(mins => %s) THEN studio_diario_visite.ultima "
            "ELSE studio_diario_visite.fuori_dal END, ultima = %s::timestamptz",
            (did, adesso, adesso, VISITA_PAUSA_MIN, adesso))
        conn.commit()
    except Exception as e:
        try:
            conn.rollback()
        except Exception:
            pass
        log.info("STUDIO diario visita: %s", type(e).__name__)


def fuori_dal(conn, did: int, adesso: datetime | None = None) -> datetime:
    """Da quando il titolare era fuori: l'ultima frase a Jarvis (o, se adesso è dentro una visita, l'inizio
    dell'assenza prima di questa). Senza visite: 24 ore fa. Mai più di GIORNI_MAX giorni."""
    adesso = adesso or datetime.now(timezone.utc)
    dal = None
    try:
        r = conn.execute("SELECT ultima, fuori_dal FROM studio_diario_visite WHERE dealer_id=%s", (did,)).fetchone()
        if r:
            ultima = D.dt(r["ultima"])
            if ultima and adesso - ultima > timedelta(minutes=VISITA_PAUSA_MIN):
                dal = ultima
            else:
                dal = D.dt(r.get("fuori_dal"))
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
    if not dal:
        dal = adesso - timedelta(hours=ORE_PREDEFINITE)
    return max(dal, adesso - timedelta(days=GIORNI_MAX))


# ------------------------------------------------------------------ il racconto
def _detto(q: datetime | None, adesso: datetime | None = None) -> str:
    """'oggi alle 15', 'domani alle 10', 'lunedì 22/12 alle 9:30'."""
    if not q:
        return ""
    q = q.astimezone(D.ROMA)
    oggi = (adesso or D.ora()).astimezone(D.ROMA).date()
    ora = f"{q.hour}" if q.minute == 0 else f"{q.hour}:{q.minute:02d}"
    g = (q.date() - oggi).days
    if g == 0:
        return f"oggi alle {ora}"
    if g == 1:
        return f"domani alle {ora}"
    if g == -1:
        return f"ieri alle {ora}"
    return f"{D.GIORNI_SETTIMANA[q.weekday()]} {q:%d/%m} alle {ora}"


def _dati(r) -> dict:
    d = r.get("dati")
    if isinstance(d, str):
        try:
            d = json.loads(d)
        except ValueError:
            d = {}
    return d if isinstance(d, dict) else {}


def racconto(conn, did: int, dal: datetime | None = None, adesso: datetime | None = None) -> dict:
    """Cosa è successo da `dal` (predefinito: da quando era fuori): {"testo": frase in italiano, "dal", "conteggi",
    "voci": [{tipo, testo, quando}]}. Legge anche il registro delle azioni fatte da Jarvis senza il titolare."""
    adesso = adesso or datetime.now(timezone.utc)
    dal = dal or fuori_dal(conn, did, adesso)
    try:
        righe = conn.execute("SELECT tipo, testo, dati, creato FROM studio_diario WHERE dealer_id=%s AND creato >= %s "
                             "ORDER BY creato, id LIMIT 500", (did, dal)).fetchall()
    except Exception:
        conn.rollback()
        righe = []
    azioni = []
    try:
        azioni = conn.execute("SELECT riassunto, creato FROM studio_registro WHERE dealer_id=%s AND esito='fatto' "
                              "AND annullato_il IS NULL AND creato >= %s ORDER BY id LIMIT 30", (did, dal)).fetchall()
    except Exception:
        conn.rollback()
    risposti, appuntamenti, passati, affari, prom = set(), [], [], [], []
    voci = []
    for r in righe:
        d, t = _dati(r), r["tipo"]
        voci.append({"tipo": t, "testo": r["testo"], "quando": _detto(D.dt(r["creato"]), adesso)})
        if t == "risposta":
            risposti.add(d.get("chat_id") or r["testo"])
        elif t == "appuntamento":
            q = D.dt(d.get("quando")) if d.get("quando") else None
            appuntamenti.append((d.get("cliente") or "un cliente", q))
        elif t == "passato":
            if (d.get("chat_id") or r["testo"]) not in [x[0] for x in passati]:
                passati.append((d.get("chat_id") or r["testo"], d.get("cliente")))
        elif t == "affare":
            affari.append(r["testo"])
        elif t == "promemoria":
            k = d.get("promemoria_id") or r["testo"]           # un promemoria riprovato si conta una volta
            if k not in [x[0] for x in prom]:
                prom.append((k, r["testo"]))
    for a in azioni:
        voci.append({"tipo": "azione", "testo": a["riassunto"], "quando": _detto(D.dt(a["creato"]), adesso)})
    pezzi = []
    if risposti:
        pezzi.append(f"ho risposto a {len(risposti)} client{'e' if len(risposti) == 1 else 'i'}")
    if appuntamenti:
        nomi = ", ".join(f"{c} {_detto(q, adesso)}".strip() for c, q in appuntamenti[:NOMI_MAX])
        altri = "…" if len(appuntamenti) > NOMI_MAX else ""
        pezzi.append(f"fissato {'un appuntamento' if len(appuntamenti) == 1 else f'{len(appuntamenti)} appuntamenti'} "
                     f"({nomi}{altri})")
    if passati:
        pezzi.append(f"passato a te {'una chat' if len(passati) == 1 else f'{len(passati)} chat'} che aspetta"
                     f"{'' if len(passati) == 1 else 'no'} una tua risposta")
    if affari:
        primo = re.sub(r"^(Germania|Italia|È uscita|Fa per te):\s*", "", affari[0])
        pezzi.append(f"ti ho trovato {'un affare' if len(affari) == 1 else f'{len(affari)} affari'} ("
                     + ("" if len(affari) == 1 else "il primo: ") + primo[:90] + ")")
    if prom:
        pezzi.append(f"ti ho ricordato {'un promemoria' if len(prom) == 1 else f'{len(prom)} promemoria'}")
    if azioni:
        pezzi.append("fatto " + ("un'azione" if len(azioni) == 1 else f"{len(azioni)} azioni") + " per te")
    if pezzi:
        frase = "Mentre eri fuori " + (", ".join(pezzi[:-1]) + " e " + pezzi[-1] if len(pezzi) > 1 else pezzi[0]) + "."
    else:
        frase = "Mentre eri fuori non è successo niente di nuovo."
    return {"testo": frase, "dal": _detto(dal, adesso) or dal.isoformat(), "niente": not pezzi,
            "conteggi": {"clienti_risposti": len(risposti), "appuntamenti": len(appuntamenti), "chat_passate": len(passati),
                         "affari": len(affari), "promemoria": len(prom), "azioni": len(azioni)},
            "voci": voci[-40:]}


def t_racconto(conn, did: int, a: dict | None = None) -> dict:
    """Per lo strumento: il racconto da quando era fuori, o delle ultime `ore` ore se le dice («nelle ultime 3 ore»)."""
    a = a or {}
    dal = None
    try:
        ore = int(a.get("ore") or 0)
    except (TypeError, ValueError):
        ore = 0
    if ore > 0:
        dal = datetime.now(timezone.utc) - timedelta(hours=min(ore, GIORNI_MAX * 24))
    return racconto(conn, did, dal)


# ------------------------------------------------------------------ registro di studio_moduli: il «buongiorno»
def passo_giornata(conn, did: int, adesso=None) -> dict | None:
    """Nel «buongiorno»: una frase su cosa è successo mentre era fuori (niente se non è successo niente)."""
    try:
        r = racconto(conn, did)
        if r["niente"]:
            return None
        return {"chiave": "diario", "frase": r["testo"], "elementi": []}
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        return None


GIORNATA = [passo_giornata]
