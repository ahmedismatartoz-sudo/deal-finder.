"""01/01 (Gruppo ASC, titolare: «quando schiaccio il tasto X vai su Aruba... Jarvis che cambia proprio le regole del gestionale»): le regole dei tasti.

Il titolare dice a Jarvis cosa deve succedere quando preme un tasto; studio_regole.js riconosce il tasto dal nome che c'è scritto sopra e passa la richiesta a
Jarvis come se l'avesse scritta lui: stessi strumenti, stesse conferme, stessi permessi. Nessun elenco di tasti nel codice."""
from __future__ import annotations

import re

from starlette.routing import Route

from . import studio_dati as D

MASSIMO, COSA_MAX = 40, 800
# tasti che devono restare quello che sono: conferme, uscite, fermate
FISSI = {"si", "no", "ok", "annulla", "chiudi", "continua", "conferma", "ferma", "ferma jarvis", "stop", "esci", "manda", "invia", "va bene", "indietro", "altro", "scollega la banca"}


def chiave(t) -> str:
    """Il nome del tasto senza icone, numeri e accenti (la stessa regola è in studio_regole.js)."""
    import unicodedata
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]+", " ", t).strip()


def elenco(conn, did: int) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT id, tasto, cosa, al_posto FROM studio_regole_tasti WHERE dealer_id=%s ORDER BY id", (did,)).fetchall()]


def regole_tasti(conn, user: dict, a: dict) -> dict:
    did, az, t = user["id"], str(a.get("azione") or "elenco"), re.sub(r"\s+", " ", str(a.get("tasto") or "")).strip(" «»\"'")[:60]
    if az == "elenco":
        return {"ok": True, "regole": elenco(conn, did)}
    k = chiave(t)
    if len(k) < 2:
        raise D.Errore("dimmi il nome scritto sul tasto")
    uguali = [r for r in elenco(conn, did) if chiave(r["tasto"]) == k]
    if az == "togli":
        if not uguali:
            raise D.Errore(f"sul tasto «{t}» non c'è nessuna regola")
        conn.execute("DELETE FROM studio_regole_tasti WHERE dealer_id=%s AND id = ANY(%s::bigint[])", (did, [r["id"] for r in uguali]))
        conn.commit()
        return {"ok": True, "tasto": t, "tolta": True, "regole": elenco(conn, did)}
    if k in FISSI:
        raise D.Errore(f"«{t}» serve a confermare o a fermare: quello non si può cambiare")
    cosa = str(a.get("cosa") or "").strip()[:COSA_MAX]
    if len(cosa) < 5:
        raise D.Errore("dimmi cosa devo fare quando premi quel tasto")
    al_posto = bool(a.get("al_posto", True))
    if uguali:
        conn.execute("UPDATE studio_regole_tasti SET tasto=%s, cosa=%s, al_posto=%s WHERE id=%s AND dealer_id=%s", (t, cosa, al_posto, uguali[0]["id"], did))
    else:
        if len(elenco(conn, did)) >= MASSIMO:
            raise D.Errore(f"ci sono già {MASSIMO} regole: toglimene una")
        conn.execute("INSERT INTO studio_regole_tasti (dealer_id, tasto, cosa, al_posto) VALUES (%s,%s,%s,%s)", (did, t, cosa, al_posto))
    conn.commit()
    return {"ok": True, "tasto": t, "cosa": cosa, "al_posto": al_posto, "regole": elenco(conn, did)}


async def _rotta(request):
    from . import studio_api as SA
    return await SA.api(lambda conn, did, a: {"regole": elenco(conn, did)})(request)


STRUMENTI = [("regole_tasti", "Cambia cosa succede quando il titolare preme un tasto del gestionale: «quando schiaccio Fattura vai su Aruba e preparala lì», «quando premo Venduta avvisa anche Simone». "
              "tasto = il nome scritto sul tasto; cosa = tutto quello che devi fare, completo, con il sito da usare; al_posto = true se sostituisce quello che fa di solito (fattura su Aruba invece che "
              "in Skovo: mai due volte), false se si aggiunge. aggiungi cambia anche una regola che c'è già. elenco, togli.",
              {"azione": {"type": "string", "enum": ["elenco", "aggiungi", "togli"]}, "tasto": {"type": "string"}, "cosa": {"type": "string"}, "al_posto": {"type": "boolean"}}, ["azione"], False)]
GESTORI = {"regole_tasti": regole_tasti}
SEZIONE = {"regole_tasti": "assistente"}
REGISTRA = {"regole_tasti": lambda a, o: None if a.get("azione") == "elenco" else f"regola del tasto «{o.get('tasto')}» {'tolta' if o.get('tolta') else 'cambiata'}"}
ROTTE = [Route("/api/studio/regole-tasti", _rotta)]
JS = "studio_regole.js"
PROMPT = ("Regole: «d'ora in poi fai sempre così», «per questa cosa usa sempre Carmove», «rispondi sempre così» = istruzioni_jarvis; «quando schiaccio il tasto X...» = regole_tasti. Ripeti la regola in una "
          "frase. Quando un messaggio dice «Ho premuto il tasto» è il titolare che l'ha premuto: fai la sua regola con i dati della schermata, subito. Una fattura su Aruba la compili tutta e la lasci da "
          "controllare; la invii solo se la regola dice di inviarla, e vale comunque la conferma.")
