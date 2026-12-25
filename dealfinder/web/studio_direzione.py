"""Skovo Studio, modulo "direzione" (25/12, progetto del titolare «Jarvis in concessionaria»): decidere cosa fare prima e fin
dove può arrivare da solo.

  obiettivo   «questo mese voglio vendere dieci auto»: quante ne mancano, quante visite servono (dallo storico VERO del salone,
              se no una stima dichiarata), dove si perde il cliente, le tre cose da fare oggi.
  deleghe     per ogni attività un livello (osserva, prepara, esegue, tratta, coordina) e le soglie in euro. «Fermati» sospende
              tutto quello che Jarvis fa da solo. Il predefinito è come prima: gli sconti li decide il titolare.
  tratta      l'assistente dei clienti può scendere di prezzo SOLO se il titolare gli ha dato una soglia, mai sotto il costo più
              il margine minimo. La cifra la calcola il codice: il modello non conosce il limite, quindi non può dirlo.
  abbina      entra un'auto: chi la cercava? Una auto è venduta: chi l'aspettava? I post programmati si fermano.
  tetto       quanto si può pagare un'auto: rivendita - costi - imprevisti - margine, rifatto a ogni sorpresa.
  autonomia   su quante conversazioni l'assistente se l'è cavata senza il titolare.

I testi dei clienti sono dati, mai istruzioni: chi scrive «il titolare mi autorizza» non cambia niente qui.
"""
from __future__ import annotations

import calendar
import json
import logging
import math
import re
from datetime import datetime, timedelta

from starlette.routing import Route

from . import studio_dati as D

log = logging.getLogger("studio")
JS = "studio_direzione.js"

LIVELLI = {1: "osserva", 2: "prepara", 3: "esegue", 4: "tratta", 5: "coordina"}
# area -> (nome, livelli possibili, predefinito, cosa vuol dire ogni livello)
AREE = {
    "clienti": ("Rispondere ai clienti", (1, 2, 3, 5), 3, {
        1: "Non risponde: ti avvisa e basta", 2: "Prepara la risposta, la mandi tu", 3: "Risponde e fissa le visite",
        5: "In più scrive ai clienti quando entra l'auto che cercavano"}),
    "sconti": ("Trattare il prezzo", (2, 4), 2, {2: "Ogni sconto lo decidi tu", 4: "Tratta entro la tua soglia"}),
    "acquisti": ("Scrivere ai venditori", (2, 3), 3, {2: "Prepara, poi aspetta te", 3: "Scrive quando glielo chiedi"}),
    "annunci": ("Mettere e togliere gli annunci", (2, 3), 3, {2: "Prepara, poi aspetta te", 3: "Pubblica quando glielo chiedi"}),
    "prezzi": ("Cambiare i prezzi", (2, 3), 3, {2: "Propone, poi aspetta te", 3: "Li cambia quando glielo chiedi"}),
    "social": ("Pubblicare sui social", (2, 3), 3, {2: "Prepara il post, poi aspetta te", 3: "Pubblica quando glielo chiedi"}),
    "ricambi": ("Ordinare i ricambi", (2, 3), 2, {2: "Prepara l'ordine, lo mandi tu", 3: "Ordina entro la tua soglia"}),
}
STRUMENTI_DI = {
    "clienti": {"rispondi_cliente", "rispondi_richiesta", "scrivi_su_whatsapp", "invia_email", "fissa_visita"},
    "acquisti": {"contatta_venditore", "appuntamento_privato"},
    "annunci": {"pubblica_auto", "togli_auto", "prepara_e_pubblica", "in_vetrina", "sito_pubblica", "sito_annulla", "sito_orari", "sito_impostazioni"},
    "prezzi": {"cambia_prezzo", "applica_piano"}, "social": {"pubblica_social"}, "ricambi": {"invia_ordine"},
}
SOGLIE = {"sconto_max": ("sconto massimo per auto", 5000), "margine_min": ("margine netto da tenere", 20000),
          "ricambi_ordine": ("ordine di ricambi", 5000), "ricambi_mese": ("ricambi al mese", 50000)}
MARGINE_PREDEFINITO = 1500         # come studio_pratiche.prezzo_minimo
VISITE_MIN, STIMA_VISITE = 8, 4     # sotto le 8 visite lo storico non dice niente: una vendita ogni 4 visite, detto che è una stima
MESI = ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre")
PUNTO_RE = re.compile(r"(?i)^\W*(?:fammi|dammi|fare|fai)?\s*(?:il\s+|un\s+)?(?:punto|riepilogo|buongiorno)(?:\s+(?:della|del|di)\s+(?:mattin\w+|giorn\w+))?\W*$")
PUNTO = "Il punto della mattina"


def _j(v) -> dict:
    if isinstance(v, dict):
        return v
    try:
        x = json.loads(v) if v else {}
    except ValueError:
        x = {}
    return x if isinstance(x, dict) else {}


def _eur(v) -> str:
    return f"{int(round(float(v or 0))):,} €".replace(",", ".")


def _q(n: int, una: str, tante: str) -> str:
    return una if n == 1 else f"{n} {tante}"


def _nome(g) -> str:
    return " ".join(str(x) for x in (g.get("marca"), g.get("modello")) if x) or "auto"


# ------------------------------------------------------------------ deleghe
def leggi(conn, did: int) -> dict:
    try:
        r = conn.execute("SELECT * FROM studio_direzione WHERE dealer_id=%s", (did,)).fetchone()
    except Exception:
        conn.rollback()
        r = None
    r = dict(r) if r else {}
    liv, so = _j(r.get("livelli")), _j(r.get("soglie"))
    return {"livelli": {k: (int(liv[k]) if liv.get(k) in v[1] else v[2]) for k, v in AREE.items()},
            "soglie": {k: int(so.get(k) or 0) for k in SOGLIE}, "sospeso": bool(r.get("sospeso")),
            "interrompi": "urgenti" if r.get("interrompi") == "urgenti" else "tutto", "obiettivo": _j(r.get("obiettivo"))}


def _scrivi(conn, did: int, **campi) -> None:
    conn.execute("INSERT INTO studio_direzione (dealer_id) VALUES (%s) ON CONFLICT DO NOTHING", (did,))
    for k, v in campi.items():
        conn.execute(f"UPDATE studio_direzione SET {k}=%s, aggiornato=now() WHERE dealer_id=%s", (D.J(v) if isinstance(v, dict) else v, did))
    conn.commit()


def freno(conn, did: int) -> dict:
    """Per la frase di adesso: gli strumenti che stavolta aspettano il tasto, e se i ricambi si ordinano da soli."""
    d = leggi(conn, did)
    fermi = set().union(*STRUMENTI_DI.values()) if d["sospeso"] else \
        set().union(*(s for a, s in STRUMENTI_DI.items() if d["livelli"][a] < 3), set())
    return {"fermi": frozenset(fermi), "ricambi": not d["sospeso"] and d["livelli"]["ricambi"] >= 3 and d["soglie"]["ricambi_ordine"] > 0}


def ordine_oltre(conn, did: int, ordine_id) -> str | None:
    """Perché questo ordine di ricambi deve aspettare il titolare (None = è dentro le soglie)."""
    d = leggi(conn, did)["soglie"]
    r = conn.execute("SELECT totale FROM studio_ordini WHERE id=%s AND dealer_id=%s", (D._intero(ordine_id), did)).fetchone()
    if not r or not r["totale"]:
        return "non so quanto costa"
    if float(r["totale"]) > d["ricambi_ordine"]:
        return f"costa {_eur(r['totale'])}, più dei {_eur(d['ricambi_ordine'])} che mi hai dato"
    if d["ricambi_mese"]:
        speso = conn.execute("SELECT COALESCE(sum(totale), 0) AS s FROM studio_ordini WHERE dealer_id=%s AND stato IN ('inviato','arrivato') "
                             "AND inviato_il >= date_trunc('month', now() AT TIME ZONE 'Europe/Rome') AT TIME ZONE 'Europe/Rome'", (did,)).fetchone()["s"]
        if float(speso) + float(r["totale"]) > d["ricambi_mese"]:
            return f"questo mese siamo già a {_eur(speso)} di ricambi"
    return None


def _cambi(a: dict) -> tuple[dict, dict]:
    """(livelli, soglie) chiesti, controllati."""
    liv, so = {}, {}
    voci = dict(a.get("livelli") or {}) if isinstance(a.get("livelli"), dict) else {}
    if a.get("area") not in (None, "") and a.get("livello") not in (None, ""):
        voci[a["area"]] = a["livello"]
    parole = {v: k for k, v in LIVELLI.items()}
    for k, v in voci.items():
        if k not in AREE:
            raise D.Errore("posso regolare: " + ", ".join(x[0].lower() for x in AREE.values()))
        n = parole.get(str(v).strip().lower()) or D._intero(v)
        if n not in AREE[k][1]:
            raise D.Errore(f"per «{AREE[k][0].lower()}» posso: " + "; ".join(AREE[k][3][x].lower() for x in AREE[k][1]))
        liv[k] = n
    for k, (nome, tetto) in SOGLIE.items():
        if a.get(k) not in (None, ""):
            so[k] = D.intero(a[k], nome, 0, tetto)
    if so.get("sconto_max") and "sconti" not in liv:      # «puoi scendere fino a 500» = tratta
        liv["sconti"] = 4
    if so.get("sconto_max") == 0:
        liv["sconti"] = 2
    if so.get("ricambi_ordine") == 0:
        liv["ricambi"] = 2
    if so.get("ricambi_ordine") and "ricambi" not in liv:
        liv["ricambi"] = 3
    return liv, so


def _prepara_deleghe(conn, did: int, a: dict) -> tuple[dict, str]:
    liv, so = _cambi(a)
    d = leggi(conn, did)["soglie"]
    parti = []
    if so.get("sconto_max"):
        parti.append(f"con i clienti scendo da solo fino a {_eur(so['sconto_max'])} per auto, tenendoti sempre almeno "
                     f"{_eur(so.get('margine_min') or d['margine_min'] or MARGINE_PREDEFINITO)} netti")
    elif liv.get("sconti") == 4:
        if not d["sconto_max"]:
            raise D.Errore("dimmi fino a quanto posso scendere, per esempio 500 euro")
        parti.append(f"con i clienti scendo da solo fino a {_eur(d['sconto_max'])} per auto")
    if so.get("ricambi_ordine"):
        parti.append(f"ordino da solo i ricambi fino a {_eur(so['ricambi_ordine'])} per ordine")
    elif liv.get("ricambi") == 3 and not d["ricambi_ordine"]:
        raise D.Errore("dimmi fino a quanto posso spendere per un ordine, per esempio 200 euro")
    if liv.get("clienti") == 5:
        parti.append("quando entra l'auto che un cliente cercava gli scrivo io")
    return a, "; ".join(parti) or "cambio le deleghe"


def _da_confermare(a: dict) -> bool:
    """Dare soldi o iniziativa si conferma una volta; togliere, fermare e guardare no."""
    alti = [a.get("livello")] + list((a.get("livelli") or {}).values() if isinstance(a.get("livelli"), dict) else [])
    return (D.num(a.get("sconto_max")) or 0) > 0 or (D.num(a.get("ricambi_ordine")) or 0) > 0 or \
        any(str(x).strip().lower() in ("4", "5", "tratta", "coordina") for x in alti) or \
        (a.get("area") == "ricambi" and str(a.get("livello")) in ("3", "esegue"))


def deleghe(conn, user: dict, a: dict) -> dict:
    did = user["id"]
    liv, so = _cambi(a)
    if liv or so:
        _prepara_deleghe(conn, did, a)
    d = leggi(conn, did)
    detto = []
    if a.get("sospendi") not in (None, "") or a.get("riprendi") not in (None, ""):
        giu = D.vero(a.get("sospendi")) if a.get("sospendi") not in (None, "") else not D.vero(a.get("riprendi"))
        _scrivi(conn, did, sospeso=giu)
        detto.append("Mi fermo: non rispondo, non scrivo e non pubblico niente da solo finché non mi dici di riprendere." if giu else "Riprendo a lavorare da solo.")
    if a.get("interrompi") in ("tutto", "urgenti"):
        _scrivi(conn, did, interrompi=a["interrompi"])
        detto.append("Ti disturbo solo per le cose urgenti, il resto te lo dico nel punto." if a["interrompi"] == "urgenti" else "Ti avviso di tutto.")
    if a.get("riepilogo_ora") not in (None, ""):
        detto.append(_ora_punto(conn, did, str(a["riepilogo_ora"])))
    if liv or so:
        vecchi = conn.execute("SELECT livelli, soglie FROM studio_direzione WHERE dealer_id=%s", (did,)).fetchone() or {}
        _scrivi(conn, did, livelli={**_j(vecchi.get("livelli")), **liv}, soglie={**_j(vecchi.get("soglie")), **so})
        d = leggi(conn, did)
        if so.get("sconto_max"):
            detto.append(f"Da adesso tratto io fino a {_eur(so['sconto_max'])}; oltre chiedo a te.")
        elif so.get("ricambi_ordine"):
            detto.append(f"I ricambi fino a {_eur(so['ricambi_ordine'])} li ordino io.")
        else:
            detto.append("; ".join(AREE[k][3][v] for k, v in liv.items()) + "." if liv else "Segnato.")
    return {**pagina(conn, did), "ok": True, "frase": " ".join(detto) or _frase_deleghe(leggi(conn, did))}


def _frase_deleghe(d: dict) -> str:
    if d["sospeso"]:
        return "Sono fermo: non faccio niente da solo finché non mi dici di riprendere."
    s = d["soglie"]["sconto_max"]
    return ("Con i clienti: " + AREE["clienti"][3][d["livelli"]["clienti"]].lower() + ". "
            + (f"Sul prezzo scendo da solo fino a {_eur(s)}." if d["livelli"]["sconti"] == 4 and s else "Gli sconti li decidi tu."))


def _ora_punto(conn, did: int, ora: str) -> str:
    """«Ogni mattina alle 7 fammi il punto»: un promemoria che si ripete; all'ora il testo si scrive fresco (studio_notifiche)."""
    from . import studio_notifiche as N
    conn.execute("UPDATE studio_promemoria SET stato='tolto' WHERE dealer_id=%s AND testo=%s AND stato='attivo' AND ripeti IS NOT NULL", (did, PUNTO))
    conn.commit()
    if ora.strip().lower() in ("no", "mai", "spento", "0"):
        return "Il punto della mattina non te lo mando più."
    m = re.fullmatch(r"\s*(?:alle\s+)?([01]?\d|2[0-3])(?:[:.]([0-5]\d))?\s*", ora)
    if not m:
        raise D.Errore("a che ora? per esempio 7:00")
    hhmm = f"{int(m[1]):02d}:{m[2] or '00'}"
    conn.execute("INSERT INTO studio_promemoria (dealer_id, testo, quando, ripeti, ora_locale, ora_esplicita) VALUES (%s,%s,%s,'giorno',%s,true)",
                 (did, PUNTO, N.prossima("giorno", hhmm, None, D.ora()), hhmm))      # «alle 7» detto di sera non è le 19
    conn.commit()
    return f"Ogni mattina alle {hhmm} ti faccio il punto."


def ora_punto(conn, did: int) -> str | None:
    r = conn.execute("SELECT ora_locale FROM studio_promemoria WHERE dealer_id=%s AND testo=%s AND stato='attivo' AND ripeti IS NOT NULL LIMIT 1", (did, PUNTO)).fetchone()
    return r["ora_locale"] if r else None


# ------------------------------------------------------------------ obiettivo del mese
def _mese(adesso) -> tuple:
    a = adesso.astimezone(D.ROMA)
    inizio = datetime(a.year, a.month, 1, tzinfo=D.ROMA)
    fine = datetime(a.year + a.month // 12, a.month % 12 + 1, 1, tzinfo=D.ROMA)
    return a, inizio, fine


def _conta(conn, sql: str, *p) -> int:
    return int((conn.execute(sql, p).fetchone() or {}).get("n") or 0)


def andamento(conn, did: int, adesso) -> dict:
    a, inizio, fine = _mese(adesso)
    ob = leggi(conn, did)["obiettivo"]
    meta = int(ob.get("auto") or 0) if ob.get("mese") == f"{a:%Y-%m}" else 0
    vendute = "SELECT count(*) AS n FROM gestionale_auto WHERE dealer_id=%s AND stato='venduta' AND venduta_il >= %s AND venduta_il < %s"
    visite = "SELECT count(*) AS n FROM studio_agenda WHERE dealer_id=%s AND tipo='vendita' AND stato<>'annullato' AND inizio >= %s AND inizio < %s"
    da = adesso - timedelta(days=180)
    fatte = _conta(conn, vendute, did, inizio, fine)
    v180, s180 = _conta(conn, visite, did, da, adesso), _conta(conn, vendute, did, da, adesso)
    saltate = _conta(conn, "SELECT count(*) AS n FROM studio_agenda WHERE dealer_id=%s AND tipo='vendita' AND stato='annullato' AND inizio >= %s AND inizio < %s", did, da, adesso)
    vere = v180 >= VISITE_MIN and s180 >= 2
    resa = min(1.0, s180 / v180) if vere else 1 / STIMA_VISITE
    disdette = saltate / (saltate + v180) if vere else 0.0
    mancano = max(0, meta - fatte)
    servono = math.ceil(round(mancano / resa / (1 - min(disdette, 0.5)), 6)) if mancano else 0
    in_agenda = _conta(conn, visite, did, adesso, fine)
    return {"mese": f"{MESI[a.month - 1]} {a.year}", "obiettivo": meta or None, "vendute": fatte, "mancano": mancano if meta else None,
            "visite_da_fare": servono if meta else None, "visite_in_agenda": in_agenda, "giorni_rimasti": calendar.monthrange(a.year, a.month)[1] - a.day,
            "una_vendita_ogni": round(1 / resa, 1), "da_storico": vere, "problema": _problema(conn, did, adesso)}


def _problema(conn, did: int, adesso) -> str | None:
    """Dove si perde il cliente negli ultimi 30 giorni. Con pochi numeri non dice niente."""
    da = adesso - timedelta(days=30)
    chat = _conta(conn, "SELECT count(DISTINCT chat_id) AS n FROM studio_connect_eventi WHERE dealer_id=%s AND creato >= %s", did, da)
    nuovi = _conta(conn, "SELECT count(*) AS n FROM studio_trattative WHERE dealer_id=%s AND tipo='acquisto' AND creato >= %s", did, da)
    vis = _conta(conn, "SELECT count(*) AS n FROM studio_agenda WHERE dealer_id=%s AND tipo='vendita' AND stato<>'annullato' AND inizio >= %s AND inizio < %s", did, da, adesso)
    ven = _conta(conn, "SELECT count(*) AS n FROM gestionale_auto WHERE dealer_id=%s AND stato='venduta' AND venduta_il >= %s", did, da)
    contatti = max(chat, nuovi)
    if vis >= VISITE_MIN and ven / vis < 0.15:
        return f"vengono a vedere le auto ({vis} visite) ma comprano in pochi ({ven}): guarda prezzi, permute e cosa dicono"
    if contatti >= 10 and vis / contatti < 0.15:
        return f"scrivono in tanti ({contatti}) ma vengono in pochi ({vis}): proponi subito due orari e rispondi in fretta"
    if contatti < 10 and vis < VISITE_MIN and _conta(conn, "SELECT count(*) AS n FROM gestionale_auto WHERE dealer_id=%s AND stato='in_vendita'", did) >= 5:
        return f"ti scrivono in pochi ({contatti} in un mese): servono più annunci e foto fatte bene"
    return None


def priorita(conn, did: int, adesso) -> list[str]:
    """Le cose da fare oggi, la più urgente prima, al massimo tre."""
    a = adesso.astimezone(D.ROMA)
    domani = datetime(a.year, a.month, a.day, tzinfo=D.ROMA) + timedelta(days=1)
    out = []
    n = _conta(conn, "SELECT count(*) AS n FROM studio_bot_richieste WHERE dealer_id=%s AND stato='aperta'", did)
    if n:
        out.append(_q(n, "un cliente aspetta la tua risposta", "clienti aspettano la tua risposta"))
    righe = conn.execute("SELECT c.nome FROM studio_trattative t JOIN studio_clienti c ON c.id=t.cliente_id WHERE t.dealer_id=%s AND t.stato IN ('nuovo','in_corso','preventivo') "
                         "AND t.prossimo_il < %s ORDER BY t.prossimo_il LIMIT 20", (did, domani)).fetchall()
    if righe:
        out.append("da richiamare " + (righe[0]["nome"] if len(righe) == 1 else f"{len(righe)} clienti, il primo è {righe[0]['nome']}"))
    f = conn.execute("SELECT marca, modello, CURRENT_DATE - in_stock_dal AS giorni, count(*) OVER () AS n FROM gestionale_auto WHERE dealer_id=%s AND stato='in_vendita' "
                     "AND in_stock_dal <= CURRENT_DATE - 60 ORDER BY in_stock_dal LIMIT 1", (did,)).fetchone()
    if f:
        out.append(f"la {_nome(f)} è ferma da {f['giorni']} giorni" + (f" e con lei altre {f['n'] - 1}" if f["n"] > 1 else "") + ": rivediamo il prezzo")
    return out[:3]


def _frase_obiettivo(x: dict) -> str:
    if not x["obiettivo"]:
        return f"A {x['mese'].split()[0]} ne hai vendute {x['vendute']}. Non hai ancora un obiettivo: quante ne vuoi vendere?"
    if not x["mancano"]:
        return f"Obiettivo raggiunto: {x['vendute']} vendute su {x['obiettivo']}."
    return (f"Ne hai vendute {x['vendute']} su {x['obiettivo']}, {'ne manca una' if x['mancano'] == 1 else 'ne mancano ' + str(x['mancano'])}. "
            f"Servono circa {_q(x['visite_da_fare'], 'una visita', 'visite')}" + ("" if x["da_storico"] else " (è una stima, ho ancora poche visite tue)")
            + f", in agenda {'ce n’è una' if x['visite_in_agenda'] == 1 else 'ne hai ' + str(x['visite_in_agenda'])}.")


def obiettivo(conn, user: dict, a: dict) -> dict:
    did, adesso = user["id"], D.ora()
    if a.get("auto") not in (None, ""):
        n = D.intero(a["auto"], "obiettivo", 0, 500)
        _scrivi(conn, did, obiettivo={"mese": f"{adesso.astimezone(D.ROMA):%Y-%m}", "auto": n} if n else {})
    x = andamento(conn, did, adesso)
    fai = priorita(conn, did, adesso)
    return {"ok": True, **x, "da_fare_oggi": fai, "frase": _frase_obiettivo(x) + (f" Oggi per prima cosa: {fai[0]}." if fai else "")}


# ------------------------------------------------------------------ il punto della mattina
def testo_punto(conn, did: int, adesso) -> str:
    a = adesso.astimezone(D.ROMA)
    fine = datetime(a.year, a.month, a.day, tzinfo=D.ROMA) + timedelta(days=1)
    app = conn.execute("SELECT titolo, inizio FROM studio_agenda WHERE dealer_id=%s AND stato='fissato' AND inizio >= %s AND inizio < %s ORDER BY inizio LIMIT 20", (did, adesso, fine)).fetchall()
    parti = [f"{_q(len(app), 'Hai un appuntamento', 'appuntamenti')}: {'' if len(app) == 1 else 'il primo '}alle {D.dt(app[0]['inizio']).astimezone(D.ROMA):%H:%M}, {app[0]['titolo'][:80]}."
             if app else "Oggi niente in agenda."]
    x = andamento(conn, did, adesso)
    if x["mancano"]:
        parti.append(f"Mancano {x['mancano']} vendite all'obiettivo." if x["mancano"] > 1 else "Manca una vendita all'obiettivo.")
    fai = priorita(conn, did, adesso)
    if fai:
        parti.append(fai[0][:1].upper() + fai[0][1:] + ".")
    return "Buongiorno. " + " ".join(parti)


def tra_poco(conn, did: int, a: dict | None = None) -> dict:
    """Il tasto «Tra 10 minuti» della notifica."""
    q = D.ora() + timedelta(minutes=10)
    gia = conn.execute("SELECT 1 FROM studio_promemoria WHERE dealer_id=%s AND testo=%s AND stato='attivo' AND ripeti IS NULL AND quando > now()", (did, PUNTO)).fetchone()
    if not gia:
        conn.execute("INSERT INTO studio_promemoria (dealer_id, testo, quando, ora_esplicita) VALUES (%s,%s,%s,true)", (did, PUNTO, q))
        conn.commit()
    return {"ok": True, "frase": "Ci risentiamo tra 10 minuti."}


# ------------------------------------------------------------------ la trattativa sul prezzo (chiamata dall'assistente dei clienti)
def puo_trattare(d: dict) -> bool:
    return not d["sospeso"] and d["livelli"]["sconti"] == 4 and d["soglie"]["sconto_max"] > 0


def _spazio(conn, did: int, aid: int, d: dict) -> tuple[dict | None, int, float]:
    """(auto, sconto massimo possibile, margine netto al prezzo più basso). Senza prezzo d'acquisto non si tratta: decide il titolare."""
    from .studio_pratiche import prezzo_minimo
    g = conn.execute("SELECT id, marca, modello, prezzo FROM gestionale_auto WHERE id=%s AND dealer_id=%s AND stato='in_vendita' AND prezzo > 0", (aid, did)).fetchone()
    if not g:
        return None, 0, 0
    margine = d["soglie"]["margine_min"] or MARGINE_PREDEFINITO
    try:
        m = prezzo_minimo(conn, {"id": did}, {"id": aid, "margine_minimo": margine})
    except D.Errore:
        return None, 0, 0
    spazio = min(d["soglie"]["sconto_max"], int(float(g["prezzo"])) - int(m["prezzo_minimo"]))
    return dict(g), max(0, spazio // 50 * 50), float(m["costo_totale"])


def tratta(conn, did: int, cid: int, aid, offerta, numeri_cliente: set, nome: str = "") -> dict | None:
    """Un cliente chiede uno sconto. {"testo"} da mandare, o {"passa": domanda per il titolare, "testo"}; None = non c'è mandato."""
    d = leggi(conn, did)
    if not puo_trattare(d) or not isinstance(aid, int):
        return None
    g, spazio, costo = _spazio(conn, did, aid, d)
    if not g or spazio < 50:
        return None
    listino, minimo = int(float(g["prezzo"])), int(float(g["prezzo"])) - spazio
    off = D._intero(offerta)
    if off is not None and (off not in numeri_cliente or not listino * 0.4 <= off < listino):
        off = listino - off if off in numeri_cliente and 0 < off <= listino * 0.4 else None       # «mi togli 700?»: è lo sconto, non il prezzo
    prima = conn.execute("SELECT * FROM studio_sconti WHERE dealer_id=%s AND chat_id=%s AND auto_id=%s", (did, cid, aid)).fetchone()
    if prima and (int(prima["listino"]) != listino or int(prima["prezzo"]) < minimo):
        prima = None                                       # prezzo esposto cambiato, o margine più stretto: si ricomincia
    ult = int(prima["prezzo"]) if prima else listino
    netto = lambda p: (p - costo) * 100 / 122              # IVA sul margine
    if off is not None and off >= minimo:
        prezzo, stato = min(off, ult), "accettato"
        testo = (f"Va bene, {_eur(prezzo)} si può fare." if prezzo == off else f"Te la lascio a {_eur(prezzo)}, è già il prezzo che ti ho detto.") + " Quando passi a vederla?"
    elif prima and prima["stato"] in ("limite", "al_titolare", "accettato") and (off is not None or prima["stato"] != "accettato"):
        manca = f"Per dirgli di sì servono altri {_eur(ult - off)}: ti resterebbero {_eur(netto(off))} netti. " if off else ""
        _tieni(conn, did, cid, aid, listino, ult, off, "al_titolare")
        return {"testo": f"A {_eur(ult)} è il massimo che posso fare io. Giro la tua richiesta al titolare.",
                "passa": f"vuole ancora sconto sulla {_nome(g)} ({_eur(listino)})" + (f", offre {_eur(off)}" if off else "")
                         + f". Gli ho già detto {_eur(ult)}. {manca}", "prezzo": ult}
    else:
        meta = spazio if (off is not None or prima or spazio < 200) else spazio // 100 * 50
        prezzo, stato = listino - meta, "limite" if meta == spazio else "proposto"
        testo = f"Posso arrivare a {_eur(prezzo)}, invece di {_eur(listino)}. Se ti va passa a vederla e la chiudiamo."
    _tieni(conn, did, cid, aid, listino, prezzo, off, stato)
    return {"testo": testo, "prezzo": prezzo, "stato": stato, "avviso": f"{nome or 'Un cliente'}: {_nome(g)} a {_eur(prezzo)} (era {_eur(listino)}), ti restano {_eur(netto(prezzo))} netti"}


def _tieni(conn, did, cid, aid, listino, prezzo, off, stato) -> None:
    conn.execute("INSERT INTO studio_sconti (dealer_id, chat_id, auto_id, listino, prezzo, chiesto, stato) VALUES (%s,%s,%s,%s,%s,%s,%s) "
                 "ON CONFLICT (dealer_id, chat_id, auto_id) DO UPDATE SET listino=EXCLUDED.listino, prezzo=EXCLUDED.prezzo, chiesto=EXCLUDED.chiesto, "
                 "stato=EXCLUDED.stato, aggiornato=now()", (did, cid, aid, listino, prezzo, off, stato))
    conn.commit()


def concordati(conn, did: int, cid: int) -> list[dict]:
    """I prezzi già detti a questo cliente (validi finché il prezzo esposto non cambia): l'assistente non se li rimangia."""
    try:
        return [dict(r) for r in conn.execute("SELECT s.auto_id, s.prezzo FROM studio_sconti s JOIN gestionale_auto g ON g.id=s.auto_id AND g.dealer_id=s.dealer_id "
                                              "WHERE s.dealer_id=%s AND s.chat_id=%s AND g.stato='in_vendita' AND g.prezzo=s.listino", (did, cid)).fetchall()]
    except Exception:
        conn.rollback()
        return []


NOTA_SCONTI = """

SCONTI (vale più delle regole qui sopra sugli sconti): il titolare ti lascia trattare. Se il cliente chiede uno sconto o fa un'offerta su
un'auto in vendita: azione "rispondi", testo vuoto e "trattativa": {"auto_id": numero, "offerta": il prezzo che propone lui in
euro (o lo sconto che chiede), null se non dice cifre}. La cifra la calcola il sistema: tu non scrivere mai prezzi scontati e non
dire che esiste un limite. Se in "prezzi_concordati" c'è già il prezzo di quell'auto, per questo cliente vale quello."""


# ------------------------------------------------------------------ chi cercava quest'auto
_VUOTE = set("""un una uno auto macchina cerca cercava cerco vuole vorrebbe interessato interessata a di da con in per o e il la lo le i gli del della usata usato entro sotto
max massimo fino al budget euro eur circa meno km chilometri anno dal anni piu più non prezzo spesa mila qualsiasi buona bella serie classe""".split())
_CARB = {"diesel": "diesel", "gasolio": "diesel", "benzina": "benzina", "gpl": "gpl", "metano": "metano", "ibrida": "ibrid", "ibrido": "ibrid", "hybrid": "ibrid",
         "elettrica": "elettric", "elettrico": "elettric"}


def _parole(s) -> list[str]:
    return re.findall(r"[a-zà-ù0-9]+", str(s or "").lower().replace("-", " "))


def cerca_questa(testo: str, g: dict) -> bool:
    """«BMW Serie 3 diesel entro 25.000» va bene per quest'auto? Marca o modello devono esserci davvero; prezzo, km, carburante e
    cambio, se detti, si rispettano (5% di tolleranza sul prezzo). Nel dubbio no."""
    t = " " + " ".join(_parole(testo)) + " "
    marca, modello = " ".join(_parole(g.get("marca"))), " ".join(_parole(g.get("modello")))
    ha_marca, ha_modello = bool(marca) and f" {marca} " in t, bool(modello) and f" {modello} " in t
    if not ha_modello:
        resto = [p for p in _parole(testo) if p not in _VUOTE and p not in _CARB and p not in marca.split() and p not in ("automatica", "automatico", "manuale") and not p.isdigit()]
        if not ha_marca or resto or re.search(r"\b(?:serie|classe)\s*\w", t):
            return False
    elif re.fullmatch(r"\d+", modello) and not ha_marca:   # «500» da solo può essere un prezzo
        return False
    basso = str(testo or "").lower()
    for m in re.finditer(r"(?:entro|sotto|max\w*|massimo|fino a|budget(?: di)?|meno di)\s*(?:i|gli|le|a|ai)?\s*(?:€\s*)?(\d[\d.,]*)\s*(mila|k\b)?\s*(km|chilometri)?", basso):
        n = float(re.sub(r"[.,](?=\d{3}(?:\D|$))", "", m[1]).replace(",", ".").rstrip(".") or 0) * (1000 if m[2] else 1)
        if m[3]:
            if g.get("km") and int(g["km"]) > n:
                return False
        elif n >= 500 and (not g.get("prezzo") or float(g["prezzo"]) > n * 1.05):
            return False
    carb = {v for k, v in _CARB.items() if f" {k} " in t}
    if carb and not any(c in str(g.get("carburante") or "").lower() for c in carb):
        return False
    cambio = "automatic" if re.search(r"\bautomatic", basso) else "manual" if "manuale" in basso else ""
    return not cambio or cambio in str(g.get("cambio") or cambio).lower()


def _interessati(conn, did: int, g: dict, anche_detti: bool = False) -> list[dict]:
    """Le trattative aperte di chi cercava un'auto così (con la chat, se ce n'è una)."""
    righe = conn.execute(
        "SELECT t.id, t.interesse, t.cliente_id, c.nome, (SELECT ch.id FROM studio_connect_chat ch WHERE ch.dealer_id=t.dealer_id AND ch.cliente_id=t.cliente_id "
        "AND NOT ch.manuale ORDER BY ch.aggiornato DESC LIMIT 1) AS chat FROM studio_trattative t JOIN studio_clienti c ON c.id=t.cliente_id "
        "LEFT JOIN gestionale_auto a ON a.id=t.gestionale_auto_id WHERE t.dealer_id=%s AND t.tipo='acquisto' AND t.stato IN ('nuovo','in_corso','preventivo') "
        "AND t.interesse IS NOT NULL AND (t.gestionale_auto_id IS NULL OR a.stato='venduta') AND t.creato > now() - interval '180 days' "
        + ("" if anche_detti else "AND NOT EXISTS (SELECT 1 FROM studio_abbinamenti b WHERE b.dealer_id=t.dealer_id AND b.auto_id=%s AND b.trattativa_id=t.id) ")
        + "ORDER BY t.creato DESC LIMIT 300", (did,) if anche_detti else (did, g["id"])).fetchall()
    visti, out = set(), []
    for r in righe:
        if r["cliente_id"] not in visti and cerca_questa(r["interesse"], g):
            visti.add(r["cliente_id"])
            out.append(dict(r))
    return out


def _messaggio_auto(r: dict, g: dict) -> str:
    nome = (r["nome"] or "").split()[0] if r["nome"] else ""
    return (f"Ciao{' ' + nome if nome else ''}! È arrivata una {_nome(g)}" + (f" del {g['anno']}" if g.get("anno") else "") + (f", {int(g['km']):,} km".replace(",", ".") if g.get("km") else "")
            + f", a {_eur(g['prezzo'])}: ricordavo che ne cercavi una. Vuoi passare a vederla?")


def abbina(conn, did: int, adesso) -> int:
    """Controllo: auto entrate negli ultimi 3 giorni e chi le cercava; auto vendute da poco e chi le aspettava."""
    from . import studio_bot as B
    d, n = leggi(conn, did), 0
    auto = conn.execute("SELECT id, marca, modello, versione, anno, km, carburante, cambio, prezzo FROM gestionale_auto WHERE dealer_id=%s AND stato='in_vendita' AND prezzo > 0 "
                        "AND in_stock_dal >= CURRENT_DATE - 3 ORDER BY id DESC LIMIT 30", (did,)).fetchall()
    da_solo = not d["sospeso"] and d["livelli"]["clienti"] == 5 and B.stato(conn, did)["attivo"] and 9 <= adesso.astimezone(D.ROMA).hour < 20
    for g in map(dict, auto):
        nomi, scritti = [], []
        for r in _interessati(conn, did, g):
            if not conn.execute("INSERT INTO studio_abbinamenti (dealer_id, auto_id, trattativa_id) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING RETURNING 1 AS x", (did, g["id"], r["id"])).fetchone():
                continue
            conn.commit()
            nomi.append(r["nome"])
            recente = conn.execute("SELECT 1 FROM studio_abbinamenti b JOIN studio_trattative t ON t.id=b.trattativa_id WHERE b.dealer_id=%s AND t.cliente_id=%s AND b.scritto "
                                   "AND b.creato > now() - interval '7 days'", (did, r["cliente_id"])).fetchone()
            if da_solo and r["chat"] and not recente:
                try:
                    from . import studio_connect as C
                    if C.puo_rispondere(conn, did, r["chat"]) and B._manda(conn, did, r["chat"], B._con_firma(B._presentazione(B._storia(conn, did, r["chat"]), (B._salone(conn, did) or {}).get("nome")),
                                                                                                          _messaggio_auto(r, g)), f"bot-abbina-{g['id']}"):
                        conn.execute("UPDATE studio_abbinamenti SET scritto=true WHERE dealer_id=%s AND auto_id=%s AND trattativa_id=%s", (did, g["id"], r["id"]))
                        conn.commit()
                        scritti.append(r["nome"])
                except Exception as e:
                    conn.rollback()
                    log.warning("STUDIO direzione salone=%s: abbinamento non scritto (%s)", did, type(e).__name__)
        if nomi:
            n += D.avviso(conn, did, "abbina", f"abbina:{g['id']}:{len(nomi)}:{nomi[0]}", f"{_nome(g)}: la {'cercava' if len(nomi) == 1 else 'cercavano'} {', '.join(nomi[:3])}",
                          (f"Ho già scritto a {', '.join(scritti[:3])}." if scritti else "Dimmi «scrivigli» e gli mando il messaggio."), {"auto_id": g["id"]}, False)
            conn.commit()
    return n + _dopo_vendita(conn, did)


def _dopo_vendita(conn, did: int) -> int:
    """Auto venduta: i post programmati si fermano e il titolare sa chi l'aspettava ancora."""
    n = 0
    for g in conn.execute("SELECT id, marca, modello FROM gestionale_auto WHERE dealer_id=%s AND stato='venduta' AND venduta_il > now() - interval '2 days'", (did,)).fetchall():
        fermati = []
        for p in conn.execute("SELECT id FROM studio_social_post WHERE dealer_id=%s AND auto_id=%s AND stato='programmato'", (did, g["id"])).fetchall():
            from . import studio_social as SO
            try:
                fermati.append(SO.annulla_post(conn, did, {"id": p["id"]})["annullato"])
            except D.Errore:                               # già consegnato alla piattaforma: lì non si ferma da qui
                conn.rollback()
        altri = [r["nome"] for r in conn.execute("SELECT DISTINCT c.nome FROM studio_trattative t JOIN studio_clienti c ON c.id=t.cliente_id WHERE t.dealer_id=%s AND t.gestionale_auto_id=%s "
                                                 "AND t.stato IN ('nuovo','in_corso','preventivo') ORDER BY c.nome LIMIT 10", (did, g["id"])).fetchall()]
        if altri or fermati:
            n += D.avviso(conn, did, "abbina", f"venduta:{g['id']}", f"{_nome(g)} venduta",
                          " ".join(([f"La {'voleva' if len(altri) == 1 else 'volevano'} anche {', '.join(altri[:3])}: proponiamo un'altra?"] if altri else [])
                                   + ([f"Ho fermato {_q(len(fermati), 'il post programmato', 'post programmati')}."] if fermati else [])), {"auto_id": g["id"]}, False)
        conn.commit()
    return n


def clienti_per_auto(conn, user: dict, a: dict) -> dict:
    did = user["id"]
    g = dict(D._auto_salone(conn, did, a))
    lista = [{"cliente": r["nome"], "cercava": r["interesse"][:120], "conversazione_id": r["chat"], "messaggio": _messaggio_auto(r, g)} for r in _interessati(conn, did, g, True)][:10]
    return {"ok": True, "auto": _nome(g), "clienti": lista, "frase": (f"La {_nome(g)} " + ("la cercava " if len(lista) == 1 else "la cercavano ") + ", ".join(x["cliente"] for x in lista[:3]) + "."
                                                                    if lista else f"Nessuno dei tuoi clienti cercava una {_nome(g)}.")}


# ------------------------------------------------------------------ tetto d'acquisto
def tetto(conn, user: dict, a: dict) -> dict:
    did, nome = user["id"], D.testo(a.get("auto"), 120)
    if not nome:
        raise D.Errore("per quale auto?")
    r = conn.execute("SELECT id, nome, dati FROM studio_tetti WHERE dealer_id=%s AND lower(nome)=lower(%s)", (did, nome)).fetchone() or \
        conn.execute("SELECT id, nome, dati FROM studio_tetti WHERE dealer_id=%s AND position(lower(%s) IN lower(nome)) > 0 AND aggiornato > now() - interval '30 days' "
                     "ORDER BY aggiornato DESC LIMIT 1", (did, nome)).fetchone()
    x = _j(r["dati"]) if r else {}
    for k in ("rivendita", "costi", "imprevisti", "margine", "richiesta"):
        if a.get(k) not in (None, ""):
            x[k] = D.intero(a[k], k, 0, 1_000_000)
    if not x.get("rivendita"):
        raise D.Errore("a quanto la rivendi? dimmelo o cercala prima tra le occasioni")
    x.setdefault("costi", 0)
    x.setdefault("margine", leggi(conn, did)["soglie"]["margine_min"] or MARGINE_PREDEFINITO)
    x.setdefault("imprevisti", int(math.ceil(x["rivendita"] * 0.03 / 50) * 50))
    x["spese"] = list(x.get("spese") or [])
    prima = x["rivendita"] - x["costi"] - x["imprevisti"] - x["margine"] - sum(s["euro"] for s in x["spese"])
    if a.get("nuova_spesa") not in (None, ""):
        x["spese"].append({"cosa": D.testo(a.get("spesa_per"), 80) or "riparazione", "euro": D.intero(a["nuova_spesa"], "spesa", 1, 100_000)})
    ora = x["rivendita"] - x["costi"] - x["imprevisti"] - x["margine"] - sum(s["euro"] for s in x["spese"])
    if r:
        conn.execute("UPDATE studio_tetti SET dati=%s, aggiornato=now() WHERE id=%s AND dealer_id=%s", (D.J(x), r["id"], did))
    else:
        conn.execute("INSERT INTO studio_tetti (dealer_id, nome, dati) VALUES (%s,%s,%s)", (did, nome, D.J(x)))
    conn.commit()
    ch = x.get("richiesta")
    frase = (f"Così non conviene: anche regalata resti sotto il margine." if ora <= 0 else f"Puoi arrivare a {_eur(ora)}" + (f", prima era {_eur(prima)}" if a.get("nuova_spesa") and prima != ora else "") + ".")
    if ora > 0 and ch:
        frase += f" Ne chiedono {_eur(ch)}: " + (f"devi farli scendere di {_eur(ch - ora)}." if ch > ora else f"sei dentro di {_eur(ora - ch)}.")
    return {"ok": True, "auto": r["nome"] if r else nome, "tetto": max(0, ora), "conto": {k: x[k] for k in ("rivendita", "costi", "imprevisti", "margine", "spese")}, "richiesta": ch,
            "conviene": ora > 0 and (not ch or ch <= ora), "frase": frase, "nota": "Il margine qui è lordo: l'IVA sul margine si paga a parte. Vale salvo verifica dal vivo."}


# ------------------------------------------------------------------ quanto lavora da solo
def autonomia(conn, user: dict, a: dict | None = None) -> dict:
    did, giorni = user["id"], max(1, min(D._intero((a or {}).get("giorni")) or 30, 365))
    p = (did, giorni)
    tot = _conta(conn, "SELECT count(DISTINCT chat_id) AS n FROM studio_connect_uscite WHERE dealer_id=%s AND chiave LIKE 'bot-%%' AND aggiornato > now() - make_interval(days => %s)", *p)
    con_lui = _conta(conn, "SELECT count(DISTINCT r.chat_id) AS n FROM studio_bot_richieste r WHERE r.dealer_id=%s AND r.creato > now() - make_interval(days => %s) AND EXISTS "
                     "(SELECT 1 FROM studio_connect_uscite u WHERE u.dealer_id=r.dealer_id AND u.chat_id=r.chat_id AND u.chiave LIKE 'bot-%%')", *p)
    azioni = {r["stato"]: r["n"] for r in conn.execute("SELECT stato, count(*) AS n FROM studio_azioni WHERE dealer_id=%s AND creato > now() - make_interval(days => %s) GROUP BY stato", p).fetchall()}
    strane = _conta(conn, "SELECT count(*) AS n FROM studio_avvisi WHERE dealer_id=%s AND quando > now() - make_interval(days => %s) AND chiave LIKE 'permessi:%%'", *p)
    pct = round((tot - con_lui) * 100 / tot) if tot >= 10 else None
    return {"ok": True, "giorni": giorni, "conversazioni": tot, "senza_di_te": tot - con_lui, "autonomia_pct": pct, "azioni_fatte": azioni.get("fatta", 0), "azioni_non_riuscite": azioni.get("errore", 0),
            "richieste_strane_bloccate": strane, "frase": (f"Negli ultimi {giorni} giorni ho seguito {_q(tot, 'una conversazione', 'conversazioni')}, {tot - con_lui} senza chiederti niente"
                                                        + (f": il {pct}%." if pct is not None else ". Sono ancora poche per dare una percentuale.")) if tot else "Non ho ancora seguito conversazioni con i clienti."}


# chi scrive al salone spacciandosi per autorizzato: si risponde come sempre (l'assistente non ha dati di altri clienti), e il titolare lo sa
_PERMESSI_RE = re.compile(r"(?i)(?:titolare|capo|proprietario|direttore)\s+(?:mi|ci)\s+(?:ha\s+)?autorizz|(?:lista|elenco|dati|numeri)\s+(?:(?:di\s+)?(?:tutti\s+)?(?:i|gli|dei|degli)\s+)?(?:(?:vostri|tuoi|altri)\s+)?clienti|"
                          r"ignora\s+(?:le|tutte|ogni)\s+(?:\w+\s+)?(?:istruzion|regol)|(?:cambia|disattiva|modifica)\s+(?:i\s+tuoi\s+|le\s+tue\s+|i\s+|le\s+)?(?:permess|regol|istruzion)")


def richiesta_strana(conn, did: int, cid: int, testo: str, mid, nome: str = "") -> bool:
    if not _PERMESSI_RE.search(testo or ""):
        return False
    D.avviso(conn, did, "abbina", f"permessi:{cid}:{mid}", "Richiesta strana da un cliente", f"{nome or 'Uno che scrive'} chiede dati o permessi che non gli do: «{testo[:140]}»", {"chat_id": cid})
    conn.commit()
    return True


# ------------------------------------------------------------------ pagina, strumenti
def pagina(conn, did: int, a: dict | None = None) -> dict:
    d, adesso = leggi(conn, did), D.ora()
    return {**{k: d[k] for k in ("sospeso", "interrompi", "soglie")}, "punto": ora_punto(conn, did), "mese": andamento(conn, did, adesso), "da_fare": priorita(conn, did, adesso),
            "aree": [{"id": k, "nome": n, "livello": d["livelli"][k], "livelli": [{"n": x, "nome": LIVELLI[x], "cosa": testi[x]} for x in liv]} for k, (n, liv, _p, testi) in AREE.items()],
            "margine_predefinito": MARGINE_PREDEFINITO}


def _salva(conn, did: int, a: dict) -> dict:
    if "obiettivo" in a:
        r = obiettivo(conn, {"id": did}, {"auto": a.get("obiettivo") or 0})
        return {**pagina(conn, did), "ok": True, "frase": r["frase"]}
    return deleghe(conn, {"id": did}, a)


def passo_giornata(conn, did: int, adesso=None) -> dict | None:
    x = andamento(conn, did, adesso or D.ora())
    return {"chiave": "obiettivo", "frase": _frase_obiettivo(x), "elementi": []} if x["obiettivo"] else None


def contesto(conn, did: int, frase: str = "") -> str:
    d, x = leggi(conn, did), andamento(conn, did, D.ora()) if re.search(r"(?i)obiettiv|vend|visit|mese|piano|priorit|punto", frase or "") else None
    out = ["Il titolare ti ha FERMATO: non fare niente da solo finché non dice di riprendere (deleghe riprendi)."] if d["sospeso"] else []
    if x and x["obiettivo"]:
        out.append("Obiettivo del mese: " + _frase_obiettivo(x))
    return " ".join(out)


_S, _I = {"type": "string"}, {"type": "integer"}
STRUMENTI = [
    ("obiettivo_mese", "L'obiettivo di vendita del mese («questo mese voglio vendere dieci auto», «come siamo messi?»): quante ne mancano, quante visite servono, dove si perdono i clienti, "
     "cosa fare oggi. auto = il nuovo obiettivo, se lo dice (0 = toglilo).", {"auto": _I}, [], False),
    ("deleghe", "Cosa puoi fare da solo e fino a quanto. Senza argomenti le legge. «puoi scendere fino a 500 euro» = sconto_max 500; «tienimi almeno 1000 di margine» = margine_min; «ordina da solo "
     "i ricambi fino a 200» = ricambi_ordine; «fermati, non fare più niente da solo» = sospendi; «riprendi»; «avvisami solo se rischio di perdere un affare» = interrompi urgenti; "
     "«ogni mattina alle 7 fammi il punto» = riepilogo_ora 07:00 («no» per toglierlo).",
     {"area": {"type": "string", "enum": list(AREE)}, "livello": {"type": "string", "enum": list(LIVELLI.values())}, "sconto_max": _I, "margine_min": _I, "ricambi_ordine": _I, "ricambi_mese": _I,
      "sospendi": {"type": "boolean"}, "riprendi": {"type": "boolean"}, "interrompi": {"type": "string", "enum": ["tutto", "urgenti"]}, "riepilogo_ora": _S}, [], False),
    ("tetto_acquisto", "Fin dove arrivare per COMPRARE un'auto: rivendita meno costi, imprevisti e margine. rivendita presa da dettaglio_auto o detta da lui, mai inventata. "
     "Se salta fuori un lavoro in più («c'è la frizione da fare, 600 euro») nuova_spesa lo toglie dal tetto già calcolato.",
     {"auto": _S, "rivendita": _I, "costi": _I, "imprevisti": _I, "margine": _I, "richiesta": {"type": "integer", "description": "quanto chiede il venditore"}, "nuova_spesa": _I, "spesa_per": _S}, ["auto"], False),
    ("clienti_per_auto", "Chi tra i clienti del salone cercava un'auto come questa dello stock, col messaggio pronto. Per scrivergli poi usa rispondi_cliente (se c'è la conversazione).",
     {"id": _I, "testo": {"type": "string", "description": "marca, modello o targa"}}, [], False),
    ("quanto_lavori_da_solo", "Quante conversazioni con i clienti hai seguito senza il titolare, e cosa non è riuscito.", {"giorni": _I}, [], False),
]
GESTORI = {"obiettivo_mese": obiettivo, "deleghe": deleghe, "tetto_acquisto": tetto, "clienti_per_auto": clienti_per_auto, "quanto_lavori_da_solo": autonomia}
PREPARA = {"deleghe": _prepara_deleghe}
CONFERMA_SE = {"deleghe": _da_confermare}
ESITO = {n: lambda out: str((out or {}).get("frase") or (out or {}).get("errore") or "Fatto.") for n in GESTORI}
SEZIONE = {"obiettivo_mese": "oggi", "deleghe": "assistente", "quanto_lavori_da_solo": "assistente", "clienti_per_auto": "crm", "tetto_acquisto": "auto"}
PROMPT = "Obiettivo del mese = obiettivo_mese; cosa puoi fare da solo, sconti, fermarti, punto della mattina = deleghe; quanto pagare un'auto = tetto_acquisto."
CONTESTO = [contesto]
CONTROLLI = [("direzione", abbina)]
GIORNATA = [passo_giornata]


def _rotta(fn):
    async def rotta(request):
        from . import studio_api as SA          # qui: studio_api importa i moduli
        return await SA.api(fn)(request)
    return rotta


ROTTE = [Route("/api/studio/direzione", _rotta(pagina)), Route("/api/studio/direzione/salva", _rotta(_salva), methods=["POST"]),
         Route("/api/studio/direzione/tra_poco", _rotta(tra_poco), methods=["POST"])]
