"""14/12: Calendario dei social (planner), come i programmatori di post più usati (Buffer, Later, Metricool...).

Vista mese / settimana / elenco dei post del salone (studio_social_post): bozze, programmati, in uscita, pubblicati,
non riusciti, con il colore dello stato e le reti. Sposta un post (trascinandolo o con «Sposta»), apri il dettaglio
(anteprima, didascalia, esito per rete con il link), annulla, riprova, ripubblica. Orari migliori evidenziati e
«orari fissi» del salone (la coda: «metti nel prossimo orario libero»). Nuovo post da un giorno del calendario: la
stessa finestra della pagina Social (controllo e sì del titolare, come sempre).

Regole che non cambiano: niente pubblicazioni tra le 22 e le 8 se non chiesto (D.in_silenzio); un post già in uscita
o pubblicato non si sposta; ogni query porta dealer_id.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta

from . import studio_dati as D

# Orari che di solito rendono di più per un salone d'auto (pubblico italiano adulto): pausa pranzo e sera nei giorni
# feriali, mattina e primo pomeriggio nel fine settimana. Sono un punto di partenza: il titolare li cambia.
ORARI_CONSIGLIATI = {1: ["12:30", "19:00"], 2: ["12:30", "19:00"], 3: ["12:30", "19:00"], 4: ["12:30", "19:00"],
                     5: ["12:30", "18:30"], 6: ["10:30", "15:00"], 7: ["11:00", "18:00"]}
GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
_ORA_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
MODIFICABILI = ("bozza", "programmato", "errore")


def orari(conn, did: int) -> dict:
    """{1..7: ["HH:MM", ...]} gli orari fissi del salone (predefiniti quelli consigliati)."""
    try:
        r = conn.execute("SELECT slot FROM studio_planner WHERE dealer_id=%s", (did,)).fetchone()
    except Exception:
        conn.rollback()
        r = None
    s = (r or {}).get("slot") or {}
    if isinstance(s, str):
        s = json.loads(s or "{}")
    return {int(k): v for k, v in s.items()} if s else dict(ORARI_CONSIGLIATI)


def salva_orari(conn, did: int, a: dict) -> dict:
    slot = a.get("slot")
    if not isinstance(slot, dict):
        raise D.Errore("orari non validi")
    pulito = {}
    for k, v in slot.items():
        g = int(k)
        if not 1 <= g <= 7 or not isinstance(v, list):
            raise D.Errore("orari non validi")
        ore = sorted({str(x) for x in v if _ORA_RE.match(str(x))})
        if len(ore) > 6:
            raise D.Errore("al massimo 6 orari al giorno")
        for o in ore:
            if D.in_silenzio(datetime(2026, 1, 5, int(o[:2]), int(o[3:]), tzinfo=D.ROMA)):
                raise D.Errore(f"{o}: tra le 22 e le 8 non pubblico (le persone dormono)")
        pulito[str(g)] = ore
    conn.execute("INSERT INTO studio_planner (dealer_id, slot) VALUES (%s,%s) ON CONFLICT (dealer_id) DO UPDATE "
                 "SET slot=EXCLUDED.slot, aggiornato=now()", (did, D.J(pulito)))
    conn.commit()
    return {"ok": True, "orari": orari(conn, did)}


def prossimo_libero(conn, did: int, dopo: datetime | None = None) -> datetime:
    """Il prossimo orario fisso senza un altro post programmato entro 2 ore (la coda)."""
    dopo = (dopo or D.ora()).astimezone(D.ROMA) + timedelta(minutes=10)
    occupati = [D.dt(r["quando"]) for r in conn.execute(
        "SELECT quando FROM studio_social_post WHERE dealer_id=%s AND stato IN ('programmato','in_pubblicazione') "
        "AND quando > %s", (did, dopo - timedelta(hours=2))).fetchall()]
    sl = orari(conn, did)
    for gg in range(0, 30):
        giorno = (dopo + timedelta(days=gg)).date()
        for o in sl.get(giorno.isoweekday(), []):
            t = datetime(giorno.year, giorno.month, giorno.day, int(o[:2]), int(o[3:]), tzinfo=D.ROMA)
            if t <= dopo:
                continue
            if any(q and abs((q - t).total_seconds()) < 7200 for q in occupati):
                continue
            return t
    raise D.Errore("nei prossimi 30 giorni non c'è un orario libero: aggiungine uno")


def _intervallo(a: dict) -> tuple[date, date]:
    oggi = D.ora().astimezone(D.ROMA).date()
    try:
        da = date.fromisoformat(str(a.get("da"))[:10]) if a.get("da") else oggi.replace(day=1) - timedelta(days=7)
        al = date.fromisoformat(str(a.get("a"))[:10]) if a.get("a") else (oggi.replace(day=28) + timedelta(days=14))
    except ValueError:
        raise D.Errore("date non valide")
    if al < da or (al - da).days > 100:
        raise D.Errore("periodo non valido (al massimo 100 giorni)")
    return da, al


def pagina(conn, did: int, a: dict) -> dict:
    from . import studio_social as S
    from . import studio_video as SV
    da, al = _intervallo(a)
    righe = conn.execute(
        "SELECT * FROM studio_social_post WHERE dealer_id=%s AND stato <> 'annullato' AND "
        "(COALESCE(quando, creato) AT TIME ZONE 'Europe/Rome')::date BETWEEN %s AND %s "
        "ORDER BY COALESCE(quando, creato), id LIMIT 400", (did, da, al)).fetchall()
    post = []
    for r in righe:
        v = S.vista_post(conn, dict(r))
        q = D.dt(r["quando"] or r["creato"]).astimezone(D.ROMA)
        v["giorno"], v["ora"] = q.date().isoformat(), q.strftime("%H:%M")
        v["spostabile"] = r["stato"] in MODIFICABILI
        post.append(v)
    con = S.collegati(conn, did)
    reti = [{"rete": r, "nome": S.NOMI[r], "collegato": bool(con.get(r) and con[r].get("stato") == "attivo")} for r in S.RETI]
    pronti = [{"id": x["id"], "titolo": x.get("titolo"), "anteprima": x.get("anteprima")}
              for x in SV.lavori(conn, did, {"limite": 20})["lavori"] if x["stato"] == "pronto" and x.get("uscite")][:12]
    try:
        libero = prossimo_libero(conn, did).isoformat(timespec="minutes")
    except D.Errore:
        libero = None
    conta = {}
    for p in post:
        conta[p["stato"]] = conta.get(p["stato"], 0) + 1
    return {"da": da.isoformat(), "a": al.isoformat(), "oggi": D.ora().astimezone(D.ROMA).date().isoformat(), "post": post,
            "reti": reti, "video_pronti": pronti, "orari": {str(k): v for k, v in orari(conn, did).items()},
            "consigliati": {str(k): v for k, v in ORARI_CONSIGLIATI.items()}, "prossimo_libero": libero, "conta": conta,
            "notte": {"da": D.SILENZIO_DA, "a": D.SILENZIO_A}}


def _quando(v) -> datetime:
    s = str(v or "").strip().replace(" ", "T")
    try:
        q = datetime.fromisoformat(s)
    except ValueError:
        raise D.Errore("data e ora non valide")
    return q.replace(tzinfo=D.ROMA) if q.tzinfo is None else q.astimezone(D.ROMA)


def sposta(conn, did: int, a: dict) -> dict:
    """Il titolare sposta un post (trascinandolo o con «Sposta»): è la sua scelta diretta, niente altro sì."""
    from . import studio_social as S
    p = S._post(conn, did, a.get("id"))
    if p["stato"] not in MODIFICABILI:
        raise D.Errore("questo post è già " + S.FRASI_STATO.get(p["stato"], p["stato"]) + ": non si sposta")
    q = _quando(a.get("quando"))
    if q < D.ora() + timedelta(minutes=2):
        raise D.Errore("scegli un orario nel futuro")
    notte = D.vero(a.get("notte")) or bool(p.get("notte"))
    if D.in_silenzio(q) and not notte:
        raise D.Errore("tra le 22 e le 8 non pubblico (le persone dormono): scegli un altro orario o spunta «di notte»")
    if q > D.ora() + timedelta(days=120):
        raise D.Errore("al massimo 4 mesi avanti")
    conn.execute("UPDATE studio_social_post SET quando=%s, notte=%s, stato=CASE WHEN stato='errore' THEN 'programmato' "
                 "ELSE stato END, tentativi=CASE WHEN stato='errore' THEN 0 ELSE tentativi END, aggiornato=now() "
                 "WHERE id=%s AND dealer_id=%s AND stato = ANY(%s)", (q, notte, p["id"], did, list(MODIFICABILI)))
    conn.commit()
    p = S._post(conn, did, p["id"])
    return {"ok": True, "post": S.vista_post(conn, p), "frase": "Spostato a " + S.frase_quando(q)}


def r_coda(conn, did: int, a: dict) -> dict:
    """Il prossimo orario libero (per la finestra «Pubblica» col tasto «Metti in coda»)."""
    return {"quando": prossimo_libero(conn, did).isoformat(timespec="minutes")}


def t_calendario(conn, user, a):
    """Per Jarvis: cosa esce nei prossimi giorni."""
    oggi = D.ora().astimezone(D.ROMA).date()
    giorni = max(1, min(int(a.get("giorni") or 7), 31))
    d = pagina(conn, user["id"], {"da": oggi.isoformat(), "a": (oggi + timedelta(days=giorni)).isoformat()})
    righe = [f"{p['giorno']} {p['ora']} · {p['stato_frase']} · {', '.join(p['reti'])} · {(p.get('titolo') or p['didascalia'] or '')[:60]}"
             for p in d["post"]]
    return {"post": righe, "prossimo_libero": d["prossimo_libero"],
            "frase": f"Nei prossimi {giorni} giorni: {len(righe)} post" + (f"; il prossimo orario libero è {d['prossimo_libero'][:16].replace('T', ' ')}" if d["prossimo_libero"] else "")}


def _rotte():
    from starlette.routing import Route

    def api(fn, path=()):
        async def route(request):
            from . import studio_api
            return await studio_api.api(fn, path)(request)
        return route
    return [Route("/api/studio/planner", api(pagina)),
            Route("/api/studio/planner/coda", api(r_coda)),
            Route("/api/studio/planner/orari", api(salva_orari), methods=["POST"]),
            Route("/api/studio/planner/post/{id:int}/sposta", api(sposta, ("id",)), methods=["POST"])]


ROTTE = _rotte()
JS = "studio_planner.js"
STRUMENTI = [("calendario_social", "Il calendario dei social: cosa esce nei prossimi giorni (giorni: quanti, di solito 7) e il "
              "prossimo orario libero della coda del salone.", {"giorni": {"type": "integer"}}, [], False)]
GESTORI = {"calendario_social": t_calendario}
PREPARA: dict = {}
SEZIONE = {"calendario_social": "social"}
PROMPT = ("Calendario social: la sezione «Calendario» mostra i post per giorno; «cosa esce questa settimana?» = "
          "calendario_social. Per spostare un post il titolare lo trascina nel calendario o tocca «Sposta».")
