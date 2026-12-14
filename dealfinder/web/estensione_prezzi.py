"""Aggiorna prezzo sui portali (12/12): quando il prezzo di un'auto cambia, gli annunci pubblicati diventano "da
aggiornare" (gestionale_canali.stato_canali) e l'estensione Chrome, nel browser del commerciante (già entrato nei
portali), apre la pagina di modifica dell'annuncio, scrive il prezzo nuovo, salva e controlla che il portale mostri il
prezzo giusto. Stesso schema del "togli ovunque": coda letta dall'estensione con la chiave del commerciante, ricevuta
firmata per UNA auto, UN portale e UN prezzo, esito rimandato al gestionale.

Coda per canale (colonne prezzo_* di gestionale_canali, migrazione 077), stato effettivo calcolato da riga + prezzo
dell'auto (nessun aggancio nei punti in cui il prezzo cambia: gestionale, Studio, import...):
  in_coda     prezzo diverso da quello dell'annuncio, l'estensione lo prende al prossimo giro
  in_corso    l'estensione ha detto "inizio" (oltre IN_CORSO_MAX_MIN minuti senza esito: torna in coda, tentativo perso)
  attesa      errore (pagina lenta, salvataggio non confermato...): si riprova dopo RIPROVA_MIN minuti
  a_mano      captcha, accesso scaduto, pagina non attesa o TENTATIVI_MAX errori: "da fare a mano" con il link
  aggiornato  fatto dall'estensione ("aggiornato da solo")
  manuale     segnato "Fatto: aggiornato" dal commerciante
Ritmi: un annuncio alla volta (lo fa l'estensione, con pause umane), TETTO_GIORNO per portale e commerciante, nessuna
azione fuori da ORA_INIZIO-ORA_FINE (ora di Roma), controllato qui E nell'estensione.
L'estensione non preme mai "Pubblica", "Elimina" o pulsanti a pagamento; captcha e accessi li risolve il commerciante.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import os
import re
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from starlette.requests import Request
from starlette.routing import Route

from . import gestionale as G
from .auth import _secret

log = logging.getLogger("gestionale")

ROMA = ZoneInfo("Europe/Rome")
ORA_INIZIO, ORA_FINE = 8, 22            # nessuna azione sui portali dalle 22 alle 8
TENTATIVI_MAX = 3                       # poi "da fare a mano"
RIPROVA_MIN = 60                        # dopo un errore si riprova non prima di un'ora
IN_CORSO_MAX_MIN = 20                   # "inizio" senza esito per tanto: l'estensione si è fermata, tentativo perso
FIRMA_ORE = 24
CODA_MAX = 12                           # annunci per lettura della coda (l'estensione li fa uno alla volta)
ESTENSIONE_ATTIVA_ORE = 48              # Studio: l'estensione ha letto la coda da poco = "si aggiorna da solo"
# tetto al giorno per portale e commerciante (azioni "inizio"): ritmo di una persona, sotto le soglie anti-robot
TETTO_GIORNO = {"subito": 15, "autoscout24": 20, "facebook": 6, "automobile": 12, "autosupermarket": 12, "mobilede": 12}
ESITI = ("inizio", "aggiornato", "errore", "intervento")
STATI = ("in_coda", "in_corso", "attesa", "a_mano", "aggiornato", "manuale")
TESTI = {"in_coda": "Si aggiorna da solo (in coda)", "in_corso": "In aggiornamento adesso",
         "attesa": "Non riuscito, riprovo più tardi", "a_mano": "Da fare a mano",
         "aggiornato": "Aggiornato da solo", "manuale": "Aggiornato a mano"}
PREZZO_MIN, PREZZO_MAX = 100, 5_000_000


def _adesso() -> datetime:
    """Ora attuale, per i minuti passati dai tentativi."""
    return datetime.now(timezone.utc)


def _orologio() -> datetime:
    """Ora attuale per l'orario di lavoro 8-22 (i test la sostituiscono per provare giorno e notte)."""
    return datetime.now(timezone.utc)


# ------------------------------------------------------------------ regole pure
def ora_ammessa(adesso: datetime | None = None) -> bool:
    """15/12, scelta del titolare («togli qualsiasi blocco sugli orari»): l'estensione pubblica e toglie a qualsiasi ora.
    Il vecchio blocco (solo 8-22, ora di Roma) torna solo con PORTALI_ORARIO=giorno."""
    if (os.environ.get("PORTALI_ORARIO") or "").strip().lower() != "giorno":
        return True
    a = adesso or _orologio()
    if a.tzinfo is None:
        a = a.replace(tzinfo=timezone.utc)
    return ORA_INIZIO <= a.astimezone(ROMA).hour < ORA_FINE


def firma_prezzo(dealer_id: int, auto_id: int, portale: str, prezzo: int, scade: int) -> str:
    """Ricevuta per l'estensione: vale per UNA auto, UN portale e UN prezzo (non si può usare per un altro prezzo)."""
    return hmac.new(_secret(), f"gestionale-prezzo:{int(dealer_id)}:{int(auto_id)}:{portale}:{int(prezzo)}:{int(scade)}".encode(),
                    hashlib.sha256).hexdigest()[:32]


def _intero(v) -> int | None:
    if isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if f != f or f in (float("inf"), float("-inf")) or f != int(f):
        return None
    return int(f)


def minuti_da(quando, adesso: datetime | None = None) -> float | None:
    """Minuti passati da un timestamp (datetime di psycopg o testo ISO del Postgres di prova)."""
    if not quando:
        return None
    if isinstance(quando, str):
        try:
            quando = datetime.fromisoformat(quando.replace(" ", "T"))
        except ValueError:
            return None
    if quando.tzinfo is None:
        quando = quando.replace(tzinfo=timezone.utc)
    return max(0.0, ((adesso or _adesso()) - quando).total_seconds() / 60)


def motivo_pulito(m) -> str:
    """Motivo dell'errore per il commerciante: testo corto, senza a capo né markup."""
    t = re.sub(r"[<>]", "", re.sub(r"\s+", " ", str(m or ""))).strip()
    return t[:200]


def stato_effettivo(riga: dict | None, prezzo_auto, venduta: bool = False, adesso: datetime | None = None) -> str | None:
    """Stato dell'aggiornamento del prezzo per un annuncio (None = niente da dire: non pubblicato o mai toccato)."""
    if not riga or riga.get("stato") != "pubblicato" or not riga.get("url") or venduta:
        return None
    sul_portale = riga.get("prezzo")
    if sul_portale is None or prezzo_auto is None:
        return None
    st = riga.get("prezzo_stato")
    if int(sul_portale) == int(prezzo_auto):
        return st if st in ("aggiornato", "manuale") else None
    chiesto = riga.get("prezzo_chiesto")
    if chiesto is None or int(chiesto) != int(prezzo_auto):
        return "in_coda"                       # prezzo nuovo (o cambiato di nuovo): si ricomincia
    tent = int(riga.get("prezzo_tentativi") or 0)
    eta = minuti_da(riga.get("prezzo_il"), adesso)
    if st == "in_corso":
        if eta is not None and eta <= IN_CORSO_MAX_MIN:
            return "in_corso"
        return "a_mano" if tent >= TENTATIVI_MAX else "in_coda"
    if st == "errore":
        if tent >= TENTATIVI_MAX:
            return "a_mano"
        return "in_coda" if eta is None or eta >= RIPROVA_MIN else "attesa"
    if st == "a_mano":
        return "a_mano"
    return "in_coda"


def info_prezzo(riga: dict | None, auto: dict, adesso: datetime | None = None) -> dict | None:
    """Per il gestionale e Studio: "aggiornato da solo" / "si aggiorna da solo" / "da fare a mano" con il link."""
    st = stato_effettivo(riga, auto.get("prezzo"), auto.get("stato") == "venduta", adesso)
    if st is None:
        return None
    motivo = riga.get("prezzo_motivo") if st in ("attesa", "a_mano") else None
    testo = TESTI[st] + (f": {motivo}" if motivo else "")
    return {"stato": st, "testo": testo, "da_solo": st in ("in_coda", "in_corso", "attesa", "aggiornato"),
            "fatto": st in ("aggiornato", "manuale"), "url": riga.get("url"), "motivo": motivo,
            "tentativi": int(riga.get("prezzo_tentativi") or 0), "prezzo": auto.get("prezzo"),
            "sul_portale": riga.get("prezzo")}


def scegli_coda(righe: list, fatti_oggi: dict, adesso: datetime | None = None, massimo: int = CODA_MAX) -> list:
    """Annunci da dare all'estensione: solo "in_coda", rispettando il tetto del giorno per portale."""
    resta = {p: max(0, TETTO_GIORNO.get(p, 0) - int(fatti_oggi.get(p, 0))) for p in GC.PORTALI}
    out = []
    for r in righe:
        p = r.get("portale")
        if p not in resta or resta[p] <= 0:
            continue
        auto = {"prezzo": r.get("prezzo_auto"), "stato": r.get("stato_auto")}
        if auto["stato"] != "in_vendita" or stato_effettivo(r, auto["prezzo"], False, adesso) != "in_coda":
            continue
        resta[p] -= 1
        out.append(r)
        if len(out) >= massimo:
            break
    return out


# ------------------------------------------------------------------ database
def colonne_pronte(conn) -> bool:
    """La migrazione 077 c'è? (database vecchi delle prove: si va avanti senza la coda dei prezzi)."""
    try:
        return bool(conn.execute("SELECT 1 AS ok FROM information_schema.columns WHERE table_name='gestionale_canali' "
                                 "AND column_name='prezzo_stato'").fetchone())
    except Exception:
        return False


def fatti_oggi(conn, dealer_id: int) -> dict:
    """Azioni iniziate oggi (giorno di Roma) per portale: per il tetto."""
    righe = conn.execute(
        "SELECT portale, count(*) AS n FROM gestionale_prezzi_portali WHERE dealer_id=%s AND esito='inizio' "
        "AND creato >= (date_trunc('day', now() AT TIME ZONE 'Europe/Rome') AT TIME ZONE 'Europe/Rome') GROUP BY portale",
        (dealer_id,)).fetchall()
    return {r["portale"]: int(r["n"]) for r in righe}


def _registra(conn, dealer_id: int, auto_id: int, portale: str, prezzo: int, esito: str, motivo: str | None = None):
    conn.execute("INSERT INTO gestionale_prezzi_portali (dealer_id, auto_id, portale, prezzo, esito, motivo) "
                 "VALUES (%s,%s,%s,%s,%s,%s)", (dealer_id, auto_id, portale, prezzo, esito, motivo or None))


def _visto(conn, dealer_id: int, versione: str | None = None):
    conn.execute("INSERT INTO gestionale_estensione (dealer_id, prezzi_visto_il, versione) VALUES (%s, now(), %s) "
                 "ON CONFLICT (dealer_id) DO UPDATE SET prezzi_visto_il=now(), "
                 "versione=COALESCE(EXCLUDED.versione, gestionale_estensione.versione)", (dealer_id, versione))


def estensione_attiva(conn, dealer_id: int) -> bool:
    try:
        r = conn.execute("SELECT (prezzi_visto_il > now() - make_interval(hours => %s)) AS si FROM gestionale_estensione "
                         "WHERE dealer_id=%s", (ESTENSIONE_ATTIVA_ORE, dealer_id)).fetchone()
        return bool(r and r["si"])
    except Exception:
        _annulla(conn)
        return False


def _annulla(conn):
    try:
        conn.rollback()
    except Exception:
        pass


def righe_da_aggiornare(conn, dealer_id: int) -> list:
    return conn.execute(
        "SELECT c.*, a.prezzo AS prezzo_auto, a.stato AS stato_auto, a.marca, a.modello, a.versione, a.anno, "
        "a.titolo_annuncio FROM gestionale_canali c JOIN gestionale_auto a ON a.id = c.auto_id "
        "WHERE c.dealer_id=%s AND a.dealer_id=%s AND c.stato='pubblicato' AND c.url IS NOT NULL AND c.prezzo IS NOT NULL "
        "AND a.prezzo IS NOT NULL AND a.stato='in_vendita' AND c.prezzo <> a.prezzo "
        "ORDER BY c.prezzo_il NULLS FIRST, c.aggiornato_il, c.id LIMIT 300", (dealer_id, dealer_id)).fetchall()


def voce_coda(r: dict, dealer_id: int, scade: int) -> dict:
    from . import gestionale_uscite as U
    p, prezzo = r["portale"], int(r["prezzo_auto"])
    return {"auto_id": r["auto_id"], "portale": p, "url": r["url"], "titolo": U.titolo(r), "prezzo": prezzo,
            "prezzo_prima": int(r["prezzo"]), "firma": firma_prezzo(dealer_id, r["auto_id"], p, prezzo, scade),
            "scade": scade, "ritorno": "/api/gestionale/estensione/prezzo"}


# ------------------------------------------------------------------ API per l'estensione
def coda_prezzi(request: Request):
    """GET /api/gestionale/estensione/prezzi?k=<chiave>: annunci il cui prezzo va cambiato sul portale.
    Fuori orario (22-8) la coda è vuota con "pausa": "notte"; il tetto del giorno è già tolto."""
    dealer_id = GC.dealer_della_chiave(request.query_params.get("k"))
    if not dealer_id:
        G._err(401, "Chiave dell'estensione non valida: apri il gestionale una volta")
    versione = re.sub(r"[^0-9.]", "", str(request.query_params.get("v") or ""))[:20] or None
    adesso = _adesso()
    with G._app().connect() as conn:
        _visto(conn, dealer_id, versione)
        conn.commit()
        fatti = fatti_oggi(conn, dealer_id)
        out = {"annunci": [], "pausa": None, "ore": [ORA_INIZIO, ORA_FINE], "tetto": TETTO_GIORNO, "fatti_oggi": fatti}
        if not ora_ammessa():
            out["pausa"] = "notte"
        else:
            scelti = scegli_coda(righe_da_aggiornare(conn, dealer_id), fatti, adesso)
            scade = int(time.time()) + FIRMA_ORE * 3600
            out["annunci"] = [voce_coda(r, dealer_id, scade) for r in scelti]
            if not scelti and any(fatti.get(p, 0) >= TETTO_GIORNO[p] for p in TETTO_GIORNO):
                out["pausa"] = "tetto"
    resp = G._app().jsonify(out)
    resp.headers["Cache-Control"] = "no-store"
    return resp


async def esito_prezzo(request: Request):
    """POST /api/gestionale/estensione/prezzo {auto_id, portale, prezzo, firma, scade, esito, motivo?, visto?}.
    esito: inizio (prima di aprire la pagina: qui si controllano orario, tetto e stato) | aggiornato (prezzo salvato e
    visto sul portale) | errore (si riprova) | intervento (captcha, accesso, pagina non attesa: da fare a mano)."""
    data = await G._app().body(request)
    portale = str(data.get("portale") or "").strip().lower()
    esito = str(data.get("esito") or "").strip().lower()
    aid, prezzo, scade = _intero(data.get("auto_id")), _intero(data.get("prezzo")), _intero(data.get("scade"))
    if portale not in GC.PORTALI:
        G._err(400, "Portale non previsto")
    if esito not in ESITI:
        G._err(400, "Esito non previsto")
    if not aid or aid <= 0 or prezzo is None or not (PREZZO_MIN <= prezzo <= PREZZO_MAX):
        G._err(400, "Dati non validi")
    firma = str(data.get("firma") or "")
    motivo = motivo_pulito(data.get("motivo"))
    adesso = _adesso()
    with G._app().connect() as conn:
        a = conn.execute("SELECT id, dealer_id, prezzo, stato FROM gestionale_auto WHERE id=%s", (aid,)).fetchone()
        if (not a or not firma or not scade or scade < time.time() or
                not hmac.compare_digest(firma, firma_prezzo(a["dealer_id"], aid, portale, prezzo, scade))):
            G._err(403, "Ricevuta non valida o scaduta")
        did = a["dealer_id"]
        riga = conn.execute("SELECT * FROM gestionale_canali WHERE auto_id=%s AND portale=%s", (aid, portale)).fetchone()
        if not riga or riga["stato"] != "pubblicato" or not riga.get("url"):
            G._err(409, "L'annuncio non risulta più pubblicato su questo portale")
        if esito == "inizio":
            if not ora_ammessa():
                G._err(423, "Fuori orario: dalle 22 alle 8 non si tocca niente sui portali")
            if a["stato"] != "in_vendita":
                G._err(409, "L'auto non è più in vendita")
            if a["prezzo"] is None or int(a["prezzo"]) != prezzo:
                G._err(409, "Il prezzo è cambiato di nuovo: prendo quello nuovo al prossimo giro")
            if riga.get("prezzo") is not None and int(riga["prezzo"]) == prezzo:
                G._err(409, "Annuncio già a questo prezzo")
            st = stato_effettivo(riga, a["prezzo"], False, adesso)
            if st != "in_coda":
                G._err(409, {"in_corso": "Aggiornamento già in corso", "attesa": "Riprovo più tardi",
                             "a_mano": "Da fare a mano: riprova dal gestionale"}.get(st, "Niente da aggiornare"))
            if fatti_oggi(conn, did).get(portale, 0) >= TETTO_GIORNO[portale]:
                G._err(429, f"Tetto di oggi raggiunto per {GC.NOMI[portale]}: riprendo domani")
            stesso = riga.get("prezzo_chiesto") is not None and int(riga["prezzo_chiesto"]) == prezzo
            tent = (int(riga.get("prezzo_tentativi") or 0) if stesso else 0) + 1
            conn.execute("UPDATE gestionale_canali SET prezzo_stato='in_corso', prezzo_chiesto=%s, prezzo_tentativi=%s, "
                         "prezzo_motivo=NULL, prezzo_il=now() WHERE id=%s", (prezzo, tent, riga["id"]))
            _registra(conn, did, aid, portale, prezzo, "inizio")
            conn.commit()
            log.info("GESTIONALE prezzo portale: commerciante %s, auto %s, %s -> %s (tentativo %s)", did, aid, portale,
                     prezzo, tent)
            return G._app().jsonify({"ok": True, "prezzo_prima": riga.get("prezzo"), "tentativo": tent})
        if riga.get("prezzo_stato") != "in_corso" or riga.get("prezzo_chiesto") is None or int(riga["prezzo_chiesto"]) != prezzo:
            G._err(409, "Nessun aggiornamento in corso per questo prezzo")
        visto = _intero(data.get("visto"))
        if esito == "aggiornato" and visto is not None and visto != prezzo:
            esito, motivo = "errore", f"dopo il salvataggio il portale mostra {visto} €"
        if esito == "aggiornato":
            conn.execute("UPDATE gestionale_canali SET prezzo=%s, prezzo_stato='aggiornato', prezzo_motivo=NULL, "
                         "prezzo_il=now(), aggiornato_il=now() WHERE id=%s", (prezzo, riga["id"]))
        else:
            tent = int(riga.get("prezzo_tentativi") or 0)
            if not motivo:
                motivo = "serve il tuo intervento" if esito == "intervento" else "non riuscito"
            a_mano = esito == "intervento" or tent >= TENTATIVI_MAX
            if esito == "errore" and tent >= TENTATIVI_MAX:
                motivo = f"{motivo} (dopo {tent} tentativi)"
            conn.execute("UPDATE gestionale_canali SET prezzo_stato=%s, prezzo_motivo=%s, prezzo_il=now() WHERE id=%s",
                         ("a_mano" if a_mano else "errore", motivo, riga["id"]))
        _registra(conn, did, aid, portale, prezzo, esito, motivo or None)
        conn.commit()
        riga = conn.execute("SELECT * FROM gestionale_canali WHERE id=%s", (riga["id"],)).fetchone()
        a = conn.execute("SELECT id, prezzo, stato FROM gestionale_auto WHERE id=%s", (aid,)).fetchone()
    log.info("GESTIONALE prezzo portale: commerciante %s, auto %s, %s %s%s", did, aid, portale, esito,
             f" ({motivo})" if motivo else "")
    return G._app().jsonify({"ok": True, "prezzo": info_prezzo(riga, a, adesso)})


async def riprova_prezzo(request: Request):
    """POST /api/gestionale/auto/<id>/prezzo_riprova {portale?}: il commerciante ha risolto (captcha, accesso):
    l'annuncio torna in coda con i tentativi azzerati."""
    u = G._utente(request)
    aid = int(request.path_params["id"])
    data = await G._app().body(request)
    portale = str(data.get("portale") or "").strip().lower() or None
    if portale and portale not in GC.PORTALI:
        G._err(400, "Portale non previsto")
    with G._app().connect() as conn:
        G._mia(conn, u["id"], aid)
        conn.execute("UPDATE gestionale_canali SET prezzo_stato=NULL, prezzo_tentativi=0, prezzo_motivo=NULL, prezzo_il=NULL "
                     "WHERE auto_id=%s AND dealer_id=%s AND (%s::text IS NULL OR portale=%s::text) "
                     "AND prezzo_stato IN ('a_mano', 'errore', 'in_corso')", (aid, u["id"], portale, portale))
        conn.commit()
        a = G._mia(conn, u["id"], aid)
        righe = GC.canali_di(conn, u["id"], aid).get(aid, {})
        foto = G._foto_di(conn, u["id"], aid).get(aid, [])
    return G._app().jsonify({"canali": GC.stato_canali(a, righe, G._ar()[0].nel_feed(G._piatta(a, foto)))})


# ------------------------------------------------------------------ agganci (gestionale_canali, Studio)
def segna_canale(conn, auto_id: int, portale: str, stato: str) -> None:
    """Da canali_salva: "pubblicato" (annuncio nuovo) azzera la coda; "aggiornato" (a mano) la chiude."""
    if stato not in ("pubblicato", "aggiornato") or not colonne_pronte(conn):
        return
    conn.execute("UPDATE gestionale_canali SET prezzo_stato=%s, prezzo_tentativi=0, prezzo_motivo=NULL, prezzo_chiesto=NULL, "
                 "prezzo_il=" + ("now()" if stato == "aggiornato" else "NULL") + " WHERE auto_id=%s AND portale=%s",
                 ("manuale" if stato == "aggiornato" else None, auto_id, portale))


def portali_auto(conn, dealer_id: int, auto_id: int, adesso: datetime | None = None) -> list:
    """Per Studio dopo cambia_prezzo: per ogni portale dove l'auto è pubblicata, "da_solo" (l'estensione è attiva e il
    portale non ha chiesto intervento) o "a_mano" con il link dell'annuncio."""
    try:
        a = conn.execute("SELECT id, prezzo, stato FROM gestionale_auto WHERE id=%s AND dealer_id=%s",
                         (auto_id, dealer_id)).fetchone()
        if not a:
            return []
        righe = conn.execute("SELECT * FROM gestionale_canali WHERE auto_id=%s AND dealer_id=%s AND stato='pubblicato' "
                             "AND url IS NOT NULL ORDER BY portale", (auto_id, dealer_id)).fetchall()
    except Exception:
        _annulla(conn)
        return []
    if not righe:
        return []
    attiva = estensione_attiva(conn, dealer_id)
    out = []
    for r in righe:
        if r["portale"] not in GC.PORTALI:
            continue
        info = info_prezzo(r, a, adesso) or {"stato": "aggiornato" if r.get("prezzo") == a.get("prezzo") else "in_coda",
                                             "da_solo": True, "fatto": r.get("prezzo") == a.get("prezzo")}
        if info.get("fatto"):
            stato, testo = "fatto", "già a posto"
        elif info["stato"] == "a_mano" or not attiva:
            stato = "a_mano"
            testo = "da fare a mano" + (f" ({info['motivo']})" if info.get("motivo") else
                                        "" if attiva else " (estensione non attiva in questi giorni)")
        else:
            stato, testo = "da_solo", "si aggiorna da solo con l'estensione"
        v = {"portale": r["portale"], "nome": GC.NOMI[r["portale"]], "stato": stato, "testo": testo}
        if stato == "a_mano":
            v["apri"] = r["url"]
        out.append(v)
    return out


def riepilogo_dealer(conn, dealer_id: int, adesso: datetime | None = None) -> dict:
    """{auto_id: [{portale, nome, stato, testo, url}]} degli annunci con un aggiornamento di prezzo da dire (Studio, stock)."""
    try:
        righe = conn.execute(
            "SELECT c.*, a.prezzo AS prezzo_auto, a.stato AS stato_auto FROM gestionale_canali c "
            "JOIN gestionale_auto a ON a.id = c.auto_id WHERE c.dealer_id=%s AND c.stato='pubblicato' "
            "AND c.url IS NOT NULL AND (c.prezzo <> a.prezzo OR c.prezzo_stato IS NOT NULL)", (dealer_id,)).fetchall()
    except Exception:
        _annulla(conn)
        return {}
    out: dict = {}
    for r in righe:
        info = info_prezzo(r, {"prezzo": r["prezzo_auto"], "stato": r["stato_auto"]}, adesso)
        if not info or r["portale"] not in GC.PORTALI:
            continue
        v = {"portale": r["portale"], "nome": GC.NOMI[r["portale"]], "stato": info["stato"], "testo": info["testo"]}
        if info["stato"] == "a_mano":
            v["apri"] = r["url"]
        out.setdefault(r["auto_id"], []).append(v)
    return out


def frase_portali(portali: list) -> str:
    """Frase di Studio dopo il cambio di prezzo."""
    if not portali:
        return ""
    solo = [p["nome"] for p in portali if p["stato"] == "da_solo"]
    mano = [p["nome"] for p in portali if p["stato"] == "a_mano"]
    parti = []
    if solo:
        parti.append("si aggiorna da solo su " + ", ".join(solo))
    if mano:
        parti.append("da fare a mano su " + ", ".join(mano) + " (link sullo schermo)")
    return ("Sui portali: " + "; ".join(parti) + ".") if parti else ""


ROTTE = [
    Route("/api/gestionale/estensione/prezzi", coda_prezzi),
    Route("/api/gestionale/estensione/prezzo", esito_prezzo, methods=["POST"]),
    Route("/api/gestionale/auto/{id:int}/prezzo_riprova", riprova_prezzo, methods=["POST"]),
]

# in fondo (12/12): gestionale_canali aggiunge le ROTTE di qui alle sue mentre si carica; con l'import in cima, chi
# importava prima questo modulo (Studio: stock, cambia_prezzo) trovava ROTTE non ancora definite (import circolare)
from . import gestionale_canali as GC  # noqa: E402
