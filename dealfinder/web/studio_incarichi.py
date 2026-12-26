"""Skovo Studio, modulo "incarichi" (25/12): i lavori che durano giorni e che Jarvis porta avanti da solo.

Titolare: «se il cliente gli chiede: tienimi traccia per una settimana delle auto incidentate, buone opportunità, senza
airbag scoppiati, lui si fa un promemoria e lo fa, e ogni giorno gli dice le buone che ha trovato» e «non solo in questo:
qualsiasi cosa. Tipo: quando trovi certe macchine contattale tutte da solo, senza continuamente sì, fallo».

Due tipi:
  auto     cerca a ogni giro (5 minuti) le auto con i criteri detti. Auto normali: quelle del deal finder, con le sue regole.
           Auto con DANNI (incidentate, incendiate, grandinate, guaste, alluvionate): si leggono dagli annunci SOLO per
           l'incarico; restano fuori da Occasioni e dal sito come sempre. Si tengono solo quelle buone, col perché.
  compito  qualsiasi altra cosa («ogni mattina guarda chi non ha risposto ai preventivi e sollecitalo»): all'ora detta
           Jarvis riceve la richiesta con i suoi strumenti e la fa.

IL MANDATO (permessi): il sì si dà UNA volta, quando nasce l'incarico, su cosa può fare da solo. Dentro il mandato non chiede
più niente; fuori dal mandato prepara e aspetta un tasto («Falle» nella pagina). Mai nel mandato: soldi, fatture, vendere,
eliminare, ordinare (studio_cervello_strumenti.RISCHIOSE).

Limiti che non si toccano: messaggi 9-20, tetto al giorno, un messaggio solo per venditore, mai esclusi, soppressi o annunci
scartati per truffa; niente avvisi tra le 22 e le 8. Il numero del venditore non esce mai da qui (nei dati c'è solo l'impronta).
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
from contextvars import ContextVar
from datetime import datetime, timedelta

from starlette.routing import Route

from . import studio_dati as D

log = logging.getLogger("studio")
JS = "studio_incarichi.js"

GIORNI_PREDEFINITI, GIORNI_MAX = 7, 90
ATTIVI_MAX = 8                    # incarichi insieme per salone
MAX_GIORNO, MAX_GIORNO_TETTO = 10, 30      # messaggi ai venditori al giorno per incarico (WhatsApp ha anche il suo tetto)
GUARDA_MAX = 400                  # annunci letti per giro
STIME_GIRO = 25                   # auto nuove valutate per giro (il confronto col mercato costa)
VISTI_MAX = 3000                  # annunci già guardati ricordati (id: prezzo): si riguardano solo se cambia il prezzo
SPAZIO_MIN, SPAZIO_PCT = 2000, 0.40        # danno non stimato: sotto la stessa auto sana di almeno questi due
MARGINE_MIN = 1500                # danno stimato: margine dopo la riparazione
IN_GIRO: ContextVar[bool] = ContextVar("studio_incarico_in_giro", default=False)

DANNI = {
    "incidentata": r"incident(?:at)?[ao]\b|indidentat|incidntat|sinistrat|tamponat|frontale (?:danneggiat|distrutt|da rifare|incidentat)|ribaltat|danneggiat|\bbotta\b|\burto\b",
    "incendiata": r"incendi|bruciat[ao]\b|andat[ao] a fuoco|principio di incendio",
    "grandinata": r"grandinat|grandine",
    "alluvionata": r"alluvionat|allagat",
    "guasta": r"non marciante|non (?:parte|si accende|va in moto|funzionante)|motore (?:rotto|fuso|grippato|da rifare|da sostituire|ko)|"
              r"cambio (?:rotto|da rifare|da sostituire)|guast[ao]\b|per ricambi|per pezzi|da riparare",
}
_DANNI_RE = {k: re.compile(v, re.I) for k, v in DANNI.items()}
_NEG_RE = re.compile(r"(?:\bmai|\bnon|\bnessun\w*|\bzero|\bsenza|\bné|\bno)\s+(?:\w+\s+){0,2}$", re.I)
_AIRBAG_SI = re.compile(r"airbag\w*\s+(?:\w+\s+){0,2}?(?:esplos|apert|scoppiat|da (?:sostituire|cambiare|rifare)|partit|attivat)|"
                        r"(?:scoppiat|esplos|apert)\w*\s+(?:\w+\s+){0,2}?airbag", re.I)
_AIRBAG_NO = re.compile(r"airbag\w*\s+(?:\w+\s+){0,2}?(?:integr|intatt|ok\b|a posto|perfett|non\s+(?:\w+\s+)?(?:esplos|apert|scoppiat|partit))|"
                        r"(?:nessun|senza|non)\s+(?:\w+\s+){0,2}?airbag\w*\s+(?:esplos|apert|scoppiat|partit)|"
                        r"non\s+(?:sono\s+|si\s+sono\s+)?(?:esplos|apert|scoppiat|partit)\w*\s+(?:gli\s+|l')?airbag", re.I)

# cosa si può mettere nel mandato -> (come si dice, gli strumenti di Jarvis)
PERMESSI = {
    "contatta_venditori": ("scrivere ai venditori", {"contatta_venditore"}),
    "whatsapp": ("mandare WhatsApp ai clienti", {"scrivi_su_whatsapp"}),
    "rispondi_clienti": ("rispondere ai clienti", {"rispondi_cliente", "rispondi_richiesta"}),
    "email": ("mandare email", {"invia_email"}),
    "visite": ("fissare le visite", {"fissa_visita"}),
    "prezzi": ("ritoccare i prezzi", {"cambia_prezzo"}),
    "pubblica": ("mettere e togliere gli annunci", {"pubblica_auto", "prepara_e_pubblica", "togli_auto", "in_vetrina"}),
    "social": ("pubblicare sui social", {"pubblica_social"}),
}
PREZZO_PASSO = 0.05               # nel mandato «prezzi» un'auto si muove al massimo del 5% per giro


def _app():
    from . import app as A
    return A


def _j(v, vuoto):
    if isinstance(v, (dict, list)):
        return v
    try:
        return json.loads(v) if v else vuoto
    except ValueError:
        return vuoto


def _eur(v) -> str:
    return f"{int(v):,}".replace(",", ".") + " euro"


def _riga(r) -> dict:
    r = dict(r)
    r["criteri"], r["permessi"], r["conti"] = _j(r["criteri"], {}), _j(r["permessi"], []), _j(r["conti"], {})
    return r


# ------------------------------------------------------------------ capire un annuncio
def danni_nel_testo(testo: str) -> set[str]:
    """I tipi di danno dichiarati nell'annuncio; «mai incidentata», «senza danni da grandine» non contano."""
    t, out = str(testo or ""), set()
    for tipo, rx in _DANNI_RE.items():
        if any(not _NEG_RE.search(t[max(0, m.start() - 30):m.start()]) for m in rx.finditer(t)):
            out.add(tipo)
    return out


def airbag(testo: str) -> str:
    """scoppiati | integri | non_detto."""
    t = str(testo or "")
    if _AIRBAG_NO.search(t):
        resto = _AIRBAG_NO.sub(" ", t)
        return "scoppiati" if _AIRBAG_SI.search(resto) else "integri"
    return "scoppiati" if _AIRBAG_SI.search(t) else "non_detto"


def giudizio(prezzo: int, sana: int | None, riparazione: int | None) -> tuple[bool, int | None, str]:
    """(è una buona occasione?, quanto ci resta, il perché). Mai un numero inventato: se il danno non è stimato lo si dice e si
    pretende più spazio."""
    if not sana:
        return False, None, "non ho abbastanza auto simili per dire quanto vale"
    spazio = int(sana) - int(prezzo)
    if riparazione is not None:
        resta = spazio - int(riparazione)
        return resta >= MARGINE_MIN, resta, f"sana vale circa {_eur(sana)}, la riparazione è sui {_eur(riparazione)}"
    buona = spazio >= SPAZIO_MIN and spazio >= SPAZIO_PCT * int(sana)
    return buona, spazio, f"sana vale circa {_eur(sana)}; il costo della riparazione è da vedere"


# ------------------------------------------------------------------ la ricerca
def _candidati_danni(conn, did: int, cr: dict) -> list[dict]:
    """Gli annunci con danni dichiarati che rispettano i filtri. Tolti quelli scartati per truffa, doppioni e dati incoerenti."""
    from ..pricing.valutazione import SCARTI_FISSI
    from . import ricerche_salvate as RS
    from . import studio_auto as SAU
    f = SAU.filtri_da({k: v for k, v in cr.items() if k not in ("danni", "airbag", "solo_buone", "stato", "sezione")}, [])
    dove, val = ["l.status='attivo'", "l.price_eur BETWEEN %s AND %s",
                 "(l.damage_declared IS TRUE OR l.title ~* '(incident|sinistrat|incendi|bruciat|grandin|alluvion|non marciante|motore (rotto|fuso))')",
                 "split_part(coalesce(l.stage_reason,''), ' ', 1) <> ALL(%s)", "coalesce(l.stage_reason,'') !~* 'truffa'"], []
    val += [int(cr.get("prezzo_min") or 300), int(cr.get("prezzo_max") or 60000), list(SCARTI_FISSI)]
    marche = [str(m).lower().replace("-", " ") for m in (f.get("marche") or ([cr["marca"]] if cr.get("marca") else []))]
    if marche:
        dove.append("replace(lower(l.make),'-',' ') = ANY(%s)")
        val.append(marche)
    if cr.get("modello"):
        dove.append("replace(lower(l.model),'-',' ') LIKE %s")
        val.append("%" + str(f.get("modello") or cr["modello"]).lower().replace("-", " ") + "%")
    for k, sql in (("anno_min", "l.year >= %s"), ("anno_max", "l.year <= %s"), ("km_max", "l.mileage_km <= %s"), ("carburante", "l.fuel = %s")):
        if cr.get(k):
            dove.append(sql)
            val.append(cr[k])
    righe = [dict(r) for r in conn.execute(
        "SELECT l.id, l.source, l.url, l.title, l.description, l.make, l.model, l.version_raw, l.year, l.mileage_km, l.fuel, l.gearbox, "
        "l.power_kw, l.province, l.city, l.price_eur, l.seller_type, l.telefono_ok FROM listings l WHERE " + " AND ".join(dove)
        + " ORDER BY l.id DESC LIMIT %s", (*val, GUARDA_MAX)).fetchall()]
    raggio, centro = cr.get("raggio"), SAU._centro(conn, did)
    if raggio:
        from .scovo import _geo
        righe = [r for r in righe if (d := RS.distanza({"geo": _geo(r)}, centro)) is not None and d <= float(raggio)]
    return righe


def _riparazione(conn, ids: list) -> dict:
    """Il costo di riparazione già stimato (lettura dei difetti), se c'è."""
    try:
        return {r["listing_id"]: int(r["costo"]) for r in conn.execute(
            "SELECT listing_id, costo FROM ai_difetti WHERE listing_id = ANY(%s) AND costo > 0", (ids,)).fetchall()}
    except Exception:
        conn.rollback()
        return {}


def _nome(r: dict) -> str:
    def b(t):
        return " ".join(x.upper() if len(x) <= 3 and not x.isdigit() and x not in ("up", "kia") else x.capitalize() for x in str(t or "").replace("-", " ").split())
    return " ".join(x for x in (b(r.get("make")), b(r.get("model"))) if x) or str(r.get("title") or "Auto")[:60]


def _sana(conn, did: int, r: dict) -> int | None:
    from . import studio_permuta as PE
    if not (r.get("year") and r.get("mileage_km") is not None and r.get("make") and r.get("model")):
        return None
    m = PE.mercato_affidabile(PE.mercato_per(conn, did, {"marca": r["make"], "modello": r["model"], "versione": r.get("version_raw"),
                                                         "anno": r["year"], "km": r["mileage_km"], "carburante": r.get("fuel"),
                                                         "cambio": r.get("gearbox"), "potenza_kw": r.get("power_kw")}))
    return int(m["mercato"]) if m else None


def _cerca_danni(conn, did: int, inc: dict) -> list[dict]:
    from . import studio_auto as SAU
    cr, conti = inc["criteri"], inc["conti"]
    visti = conti.setdefault("visti", {})
    voluti = set(cr.get("danni") or []) or set(DANNI)
    nuove, stimate = [], 0
    righe = [r for r in _candidati_danni(conn, did, cr) if visti.get(str(r["id"])) != r["price_eur"]]
    rip = _riparazione(conn, [r["id"] for r in righe])
    for r in righe:
        testo = f"{r.get('title') or ''}. {r.get('description') or ''}"
        tipi, ab, perche_no = danni_nel_testo(testo), airbag(testo), None
        if SAU._escluso(r):
            perche_no = "escluso"
        elif not tipi & voluti:
            perche_no = "altro_danno"
        elif cr.get("airbag") == "non_scoppiati" and ab == "scoppiati":
            perche_no = "airbag"
        if perche_no is None:
            if stimate >= STIME_GIRO:
                continue                                    # si riprende al prossimo giro: non è ancora «vista»
            stimate += 1
            sana = _sana(conn, did, r)
            buona, resta, perche = giudizio(r["price_eur"], sana, rip.get(r["id"]))
            if not buona and cr.get("solo_buone", True):
                perche_no = "poco_margine" if sana else "senza_confronti"
        visti[str(r["id"])] = r["price_eur"]
        conti["guardate"] = int(conti.get("guardate") or 0) + 1
        if perche_no:
            s = conti.setdefault("scartate", {})
            s[perche_no] = int(s.get(perche_no) or 0) + 1
            continue
        nuove.append({"id": r["id"], "nome": _nome(r), "anno": r["year"], "km": r["mileage_km"], "prezzo": r["price_eur"],
                      "zona": " ".join(x for x in (r.get("city"), f"({r['province']})" if r.get("province") else "") if x),
                      "fonte": {"subito": "Subito", "autoscout24": "AutoScout24", "autoscout": "AutoScout24"}.get(r["source"], r["source"]),
                      "url": r["url"], "danni": sorted(tipi & voluti), "airbag": ab, "sana": sana, "riparazione": rip.get(r["id"]),
                      "resta": resta, "perche": perche})
    if len(visti) > VISTI_MAX:
        conti["visti"] = dict(list(visti.items())[-VISTI_MAX:])
    return nuove


def _cerca_sane(conn, did: int, inc: dict) -> list[dict]:
    from . import studio_auto as SAU
    cr, conti = inc["criteri"], inc["conti"]
    visti = conti.setdefault("visti", {})
    out = SAU.cerca(conn, SAU._utente(conn, did), {k: v for k, v in cr.items() if k not in ("danni", "airbag", "solo_buone")})
    url = {r["id"]: r["url"] for r in conn.execute("SELECT id, url FROM listings WHERE id = ANY(%s)", ([c["id"] for c in out["auto"]],)).fetchall()}
    nuove = []
    for c in out["auto"]:
        if str(c["id"]) in visti:
            continue
        visti[str(c["id"])] = c.get("prezzo")
        conti["guardate"] = int(conti.get("guardate") or 0) + 1
        nuove.append({"id": c["id"], "nome": c.get("nome"), "anno": c.get("anno"), "km": c.get("km"), "prezzo": c.get("prezzo"),
                      "zona": c.get("zona"), "fonte": c.get("fonte"), "url": url.get(c["id"]), "danni": [], "airbag": None,
                      "resta": c.get("gain") if isinstance(c.get("gain"), (int, float)) and c["gain"] > 0 else None,
                      "perche": f"margine {c['guadagno']}" if c.get("guadagno") else "", "verificare": bool(c.get("avviso_verifica")), "sul_sito": True})
    return nuove


def cerca(conn, did: int, inc: dict) -> list[dict]:
    """Un giro di ricerca: salva le auto buone nuove e le restituisce (la migliore prima)."""
    nuove = (_cerca_danni if inc["criteri"].get("danni") else _cerca_sane)(conn, did, inc)
    nuove.sort(key=lambda x: (x.get("airbag") == "integri", x.get("resta") or 0), reverse=True)
    da_solo = "contatta_venditori" in inc["permessi"]
    salvate = []
    for x in nuove:
        coda = "" if not da_solo else "a_mano" if x.get("verificare") else "in_coda"
        r = conn.execute(
            "INSERT INTO studio_incarichi_voci (incarico_id, dealer_id, genere, chiave, listing_id, dati, contatto, contatto_nota) "
            "VALUES (%s, %s, 'trovata', %s, %s, %s, %s, %s) ON CONFLICT (incarico_id, chiave) DO UPDATE SET dati=EXCLUDED.dati RETURNING id, (xmax = 0) AS nuova",
            (inc["id"], did, f"auto:{x['id']}", x["id"], D.J(x), coda, "annuncio da controllare prima" if coda == "a_mano" else "")).fetchone()
        if r["nuova"]:
            salvate.append({**x, "voce": r["id"]})
    conn.execute("UPDATE studio_incarichi SET conti=%s, ultimo_giro=now(), aggiornato=now() WHERE id=%s AND dealer_id=%s",
                 (D.J(inc["conti"]), inc["id"], did))
    conn.commit()
    return salvate


# ------------------------------------------------------------------ c'è ancora? (26/12: 8 BMW «buone», tutte già sparite)
RICONTROLLO_ORE, RICONTROLLA_MAX = 12, 6
VERIFICA = None                   # nei test: la verifica finta (conn, righe)


def ricontrolla(conn, did: int, iid: int | None = None, massimo: int = RICONTROLLA_MAX, lid: int | None = None) -> int:
    """Riapre gli annunci delle auto trovate non rivisti da mezza giornata, con la verifica di sempre (pipeline.verify): i tolti
    cambiano stato e non si contano più. Prima di dire «ne ho trovate», di scrivere ai venditori e a ogni giro, pochi alla volta."""
    fai = VERIFICA
    if fai is None:
        if os.environ.get("PYTEST_CURRENT_TEST"):
            return 0
        from ..pipeline.verify import verify_rows as fai
    try:
        righe = [dict(r) for r in conn.execute(
            "SELECT DISTINCT l.id, l.source, l.url, l.price_eur, l.last_checked_at FROM studio_incarichi_voci v JOIN studio_incarichi i ON i.id=v.incarico_id JOIN listings l ON l.id=v.listing_id "
            "WHERE v.dealer_id=%s AND v.genere='trovata' AND l.status='attivo' AND (%s::bigint IS NULL OR v.incarico_id=%s::bigint) AND (%s::bigint IS NOT NULL OR i.stato='attivo') "
            "AND (%s::bigint IS NULL OR l.id=%s::bigint) AND (l.last_checked_at IS NULL OR l.last_checked_at < now() - make_interval(hours => %s)) ORDER BY l.last_checked_at NULLS FIRST LIMIT %s",
            (did, iid, iid, iid, lid, lid, RICONTROLLO_ORE, massimo)).fetchall()]
        if righe:
            fai(conn, righe)
            conn.commit()
        return len(righe)
    except Exception as e:                                   # il sito non risponde: lo stato resta quello, non si inventa
        conn.rollback()
        log.warning("STUDIO incarichi, ricontrollo: %s %s", type(e).__name__, str(e)[:160])
        return 0


# ------------------------------------------------------------------ scrivere ai venditori (dentro il mandato)
def _messaggio(conn, did: int, inc: dict, x: dict, adesso) -> str:
    from . import studio_auto as SAU
    richiesta = inc.get("messaggio") or None
    if not richiesta and x.get("danni"):
        richiesta = "è ancora disponibile? Mi interessa anche così com'è" + (". Gli airbag sono scoppiati o sono a posto?" if x.get("airbag") == "non_detto" else "?")
    return SAU.scrivi_messaggio(x.get("nome"), x.get("fonte"), SAU._nome_salone(conn, did), richiesta, adesso)


def _segna(conn, vid: int, stato: str, nota: str = "", impronta: str | None = None, adesso=None) -> None:
    conn.execute("UPDATE studio_incarichi_voci SET contatto=%s, contatto_nota=%s, impronta=COALESCE(%s, impronta), "
                 "contatto_il=CASE WHEN %s IN ('mandato','incerto','partito') THEN COALESCE(%s, now()) ELSE contatto_il END WHERE id=%s",
                 (stato, nota[:200], impronta, stato, adesso, vid))
    conn.commit()


def _controlla_partiti(conn, did: int, adesso) -> None:
    """I messaggi affidati al Chrome del salone: com'è finita."""
    from . import studio_browser as B
    for v in conn.execute("SELECT id, dati, contatto_il FROM studio_incarichi_voci WHERE dealer_id=%s AND contatto='partito'", (did,)).fetchall():
        c = B.compito((_j(v["dati"], {})).get("compito"))
        if c is not None and c.finito():
            _segna(conn, v["id"], "mandato" if c.stato == "finito" else "a_mano", "" if c.stato == "finito" else "dal Chrome del salone non è partito", adesso=v["contatto_il"])
        elif c is None and D.dt(v["contatto_il"]) < adesso - timedelta(minutes=30):
            _segna(conn, v["id"], "incerto", "non so se è partito: controlla prima di riscrivere", adesso=v["contatto_il"])


def contatta(conn, did: int, inc: dict, adesso) -> str | None:
    """Scrive al PROSSIMO venditore in coda (uno per giro: a passo d'uomo, il numero del salone non si brucia).
    -> lo stato della voce, o None se non c'era niente da fare adesso."""
    from . import scovo
    from . import studio_auto as SAU
    from . import studio_browser as B
    from . import studio_whatsapp_unipile as WU
    from . import studio_whatsapp_web as WW
    if not SAU.ora_per_privati(adesso):
        return None
    inizio = adesso.astimezone(D.ROMA).replace(hour=0, minute=0, second=0, microsecond=0)
    oggi = conn.execute("SELECT count(*) AS n FROM studio_incarichi_voci WHERE incarico_id=%s AND contatto IN ('mandato','incerto','partito') "
                        "AND contatto_il >= %s", (inc["id"], inizio)).fetchone()["n"]
    if oggi >= inc["max_giorno"]:
        return None
    v = conn.execute("SELECT id, listing_id, dati FROM studio_incarichi_voci WHERE incarico_id=%s AND dealer_id=%s AND contatto='in_coda' "
                     "ORDER BY id LIMIT 1", (inc["id"], did)).fetchone()
    if not v:
        return None
    x = _j(v["dati"], {})

    def chiudi(stato, nota="", imp=None):
        _segna(conn, v["id"], stato, nota, imp, adesso)
        return stato
    ricontrolla(conn, did, inc["id"], 1, v["listing_id"])                     # non si scrive per un'auto già venduta
    try:
        riga = SAU._annuncio(conn, v["listing_id"])
    except D.Errore:
        return chiudi("no", "l'annuncio non c'è più")
    if SAU._escluso(riga):
        return chiudi("no", "venditore che non contattiamo")
    tel = scovo.find_phone(riga.get("description"))
    cell = SAU._cell(tel)
    if tel and SAU.soppresso(conn, tel):
        return chiudi("no", "ha già detto che non gli interessa")
    subito = "subito.it" in str(riga.get("url") or "").lower()
    imp = WW.impronta(cell) if cell else None
    if imp and conn.execute("SELECT 1 AS x FROM studio_incarichi_voci WHERE dealer_id=%s AND impronta=%s AND contatto IN ('mandato','incerto','partito') LIMIT 1",
                            (did, imp)).fetchone():
        return chiudi("no", "a questo venditore ho già scritto per un'altra auto")
    testo = _messaggio(conn, did, inc, x, adesso)
    if cell and WU.attivo(conn, did):
        try:
            out = WU.invia(conn, did, cell, testo, origine="incarico", adesso=adesso)
        except D.Errore as e:
            motivo = getattr(e, "motivo", "")
            if motivo in ("pausa", "tetto", "orario", "rallenta"):
                return None                                 # resta in coda: al prossimo giro
            if motivo == "gia_scritto" or motivo == "soppresso":
                return chiudi("no", "gli avevo già scritto", imp)
            return chiudi("a_mano", str(e)[:180])
        log.info("STUDIO incarico %s: scritto al venditore dell'auto %s (whatsapp del salone)", inc["id"], v["listing_id"])
        return chiudi("mandato" if out.get("mandato") else "incerto", "", imp)
    if not cell and not subito:
        return chiudi("a_mano", "non ha un cellulare nell'annuncio: va chiamato dalla scheda")
    if B.prontezza(conn, did)["stato"] != "pronta":
        return chiudi("a_mano", "per scrivere da solo mi serve il WhatsApp del salone collegato")
    if B.attivo_di(did):
        return None
    canale = "whatsapp" if cell else "subito"
    c = B.nuovo_invio(did, canale, B.url_whatsapp(cell, testo) if cell else str(riga["url"]), testo, f"venditore {SAU._della(x.get('nome'))}",
                      B.siti_del_salone(conn, did), SAU._nome_salone(conn, did))
    c.copione["auto_id"] = v["listing_id"]
    conn.execute("UPDATE studio_incarichi_voci SET dati = dati || %s::jsonb WHERE id=%s", (D.J({"compito": c.id}), v["id"]))
    return chiudi("partito", "", imp)


# ------------------------------------------------------------------ raccontare
def _frase_auto(x: dict) -> str:
    """Come lo dice a voce: che auto è, quanto chiedono, perché vale. Niente elenco di dati."""
    f = f"{x['nome']}" + (f" del {x['anno']}" if x.get("anno") else "") + f" a {_eur(x['prezzo'])}"
    if x.get("sana"):
        f += f", sana ne vale circa {_eur(x['sana'])}"
    elif x.get("resta"):
        f += f", ci stanno circa {_eur(x['resta'])}"
    if x.get("danni"):
        f += {"integri": ", airbag a posto", "non_detto": ", degli airbag non dice niente", "scoppiati": ", airbag scoppiati"}.get(x.get("airbag"), "")
    return f


def _quante(n: int, una: str, tante: str) -> str:
    return una if n == 1 else f"{n} {tante}"


def _scarti(conti: dict) -> str:
    s = conti.get("scartate") or {}
    nomi = {"airbag": "con gli airbag scoppiati", "poco_margine": "col prezzo troppo alto", "senza_confronti": "senza un prezzo di confronto",
            "altro_danno": "con danni diversi"}
    k = max((k for k in s if k in nomi), key=lambda k: s[k], default=None)
    return f", quasi tutte {nomi[k]}" if k else ""


def racconta(conn, did: int, inc: dict, adesso, finale: bool = False) -> dict:
    """Il resoconto (del giorno o finale) di un incarico sulle auto: {titolo, testo, trovate}."""
    ricontrolla(conn, did, inc["id"], 12)
    da = adesso - timedelta(days=400) if finale else adesso - timedelta(hours=24)
    voci = [dict(v) for v in conn.execute(
        "SELECT v.*, coalesce(l.status, 'sparita') AS stato_annuncio FROM studio_incarichi_voci v LEFT JOIN listings l ON l.id=v.listing_id "
        "WHERE v.incarico_id=%s AND v.genere='trovata' AND v.creato >= %s ORDER BY v.id", (inc["id"], da)).fetchall()]
    vive = sorted((_j(v["dati"], {}) | {"contatto": v["contatto"]} for v in voci if v["stato_annuncio"] == "attivo"),
                  key=lambda x: (x.get("airbag") == "integri", x.get("resta") or 0), reverse=True)
    scritti = conn.execute("SELECT count(*) AS n FROM studio_incarichi_voci WHERE incarico_id=%s AND contatto IN ('mandato','incerto','partito') "
                           "AND contatto_il >= %s", (inc["id"], da)).fetchone()["n"]
    a_mano = sum(1 for x in vive if x["contatto"] == "a_mano")
    p = []
    if vive:
        p.append(f"{'In tutto' if finale else 'Per «' + inc['titolo'] + '»'} {'ne ho trovata una buona' if len(vive) == 1 else f'ne ho trovate {len(vive)} buone'}.")
        p.append(("È una " if len(vive) == 1 else "La migliore è una ") + _frase_auto(vive[0]) + ".")
    else:
        g = int(inc["conti"].get("guardate") or 0)
        p.append(("Alla fine niente di buono" if finale else f"Per «{inc['titolo']}» oggi niente di buono")
                 + (f": ne ho guardate {g}{_scarti(inc['conti'])}." if g else "."))
    if scritti:
        p.append(f"Ho già scritto a {_quante(scritti, 'un venditore', 'venditori')}.")
    if a_mano:
        p.append(f"{'Una la devi' if a_mano == 1 else f'{a_mano} le devi'} chiamare tu.")
    elif vive and not scritti and "contatta_venditori" not in inc["permessi"]:
        p.append("Le contatto io?" if len(vive) > 1 else "La contatto io?")
    titolo = f"{inc['titolo']}: " + (_quante(len(vive), "una buona", "buone") if vive else "niente di buono") + (" (finito)" if finale else "")
    testo = " ".join(p)
    if finale:
        testo = f"Ho finito l'incarico «{inc['titolo']}». " + testo
    return {"titolo": titolo, "testo": testo, "trovate": [x["id"] for x in vive]}


def _di(conn, did: int, inc: dict, chiave: str, r: dict, adesso) -> bool:
    """Salva un resoconto da dire a voce e lo mette tra gli avvisi. Una volta sola per chiave."""
    n = conn.execute("INSERT INTO studio_incarichi_voci (incarico_id, dealer_id, genere, chiave, testo, dati) VALUES (%s, %s, 'resoconto', %s, %s, %s) "
                     "ON CONFLICT (incarico_id, chiave) DO NOTHING RETURNING id",
                     (inc["id"], did, chiave, r["testo"], D.J({"trovate": r.get("trovate") or []}))).fetchone()
    if n:
        D.avviso(conn, did, "incarico", f"incarico:{inc['id']}:{chiave}", r["titolo"], r["testo"],
                 dati={"incarico_id": inc["id"], "link": "/studio#auto" if inc["tipo"] == "auto" else "/studio#oggi"}, quando_=adesso)
    conn.commit()
    return bool(n)


# ------------------------------------------------------------------ i compiti: qualsiasi altra cosa
NOTA_COMPITO = """STAI LAVORANDO DA SOLO A UN INCARICO: il titolare non è qui, nessuno può risponderti adesso. Non fare domande e non chiedere conferme.
Leggi i dati veri con gli strumenti, decidi con buon senso come farebbe un collaboratore bravo e fai quello che serve, fino in fondo.
Se un caso è dubbio o delicato (cliente arrabbiato, cifra strana, persona non chiara) lascialo stare e dillo.
Non rifare quello che hai già fatto nei giri di prima (li trovi sotto). Se oggi non c'è niente da fare, va bene: dillo.
Alla fine scrivi SOLO quello che diresti a voce al titolare: due o tre frasi, cosa hai fatto e cosa gli serve sapere."""


def _strumenti_del_mandato(permessi: list) -> set[str]:
    return set().union(*(PERMESSI[p][1] for p in permessi if p in PERMESSI)) if permessi else set()


def _nel_mandato(conn, did: int, p: dict, liberi: set) -> bool:
    """Il passo rientra nel mandato? I prezzi solo a piccoli passi; mai le azioni rischiose, qualunque cosa dica il mandato."""
    from .studio_cervello_strumenti import RISCHIOSE
    if p["strumento"] not in liberi or p["strumento"] in RISCHIOSE:
        return False
    if p["strumento"] == "cambia_prezzo":
        a = p.get("argomenti") or {}
        r = conn.execute("SELECT prezzo FROM gestionale_auto WHERE id=%s AND dealer_id=%s", (a.get("id"), did)).fetchone()
        prima, dopo = float((r or {}).get("prezzo") or 0), float(a.get("prezzo") or 0)
        return prima > 0 and dopo > 0 and abs(dopo - prima) <= prima * PREZZO_PASSO
    return True


def esegui_compito(conn, user: dict, inc: dict, adesso, crea=None) -> dict:
    """Un giro del compito: Jarvis con i suoi strumenti, in una conversazione sua (non tocca quella col titolare). Quello che
    il mandato permette parte; il resto aspetta il tasto «Falle»."""
    from . import studio_cervello as C
    did = user["id"]
    prima = [f"{D.fmt_ora(v['creato'])}: {v['testo'][:300]}" for v in conn.execute(
        "SELECT creato, testo FROM studio_incarichi_voci WHERE incarico_id=%s AND genere='resoconto' ORDER BY id DESC LIMIT 5", (inc["id"],)).fetchall()]
    liberi = _strumenti_del_mandato(inc["permessi"])
    nota = (NOTA_COMPITO + "\nPuoi fare da solo: " + (", ".join(PERMESSI[p][0] for p in inc["permessi"] if p in PERMESSI) or "leggere, cercare, preparare")
            + f". Al massimo {inc['max_giorno']} azioni verso l'esterno.\nGiri di prima:\n" + ("\n".join(prima) or "nessuno, è il primo"))
    cfg = {"storia": [], "ctx": {}, "nota": nota, "max_tokens": 2500, "testo_max": 8000}
    utente = {**user, "sid": f"incarico:{inc['id']}"}
    tok_c, tok_g, tok_m = C.CHAT.set(cfg), IN_GIRO.set(True), C.MANDATO.set({"id": inc["id"]})
    try:
        A = _app()
        out = C.chiedi(conn, utente, f"Incarico «{inc['titolo']}»: {inc['richiesta']}", getattr(A, "_service_gate", None), getattr(A, "_service_log", None), crea=crea)
        attesa, fatti, testo = [], [], out.get("risposta") or ""
        az = out.get("azione")
        if az:
            r = conn.execute("UPDATE studio_azioni SET stato='annullata', deciso_il=now() WHERE id=%s AND dealer_id=%s RETURNING strumento, argomenti, riassunto",
                             (az["id"], did)).fetchone()
            conn.commit()
            arg = _j(r["argomenti"], {})
            passi = arg.get("passi") if r["strumento"] == "piano" else [{"strumento": r["strumento"], "argomenti": arg, "riassunto": r["riassunto"], "auto_id": None}]
            ok = [p for p in passi if _nel_mandato(conn, did, p, liberi)][:inc["max_giorno"]]
            attesa = [p for p in passi if p not in ok]
            fatti = _fai_passi(conn, utente, ok)
            testo = _racconto_passi(fatti, attesa)
        if attesa:
            conn.execute("INSERT INTO studio_incarichi_voci (incarico_id, dealer_id, genere, chiave, testo, dati) VALUES (%s, %s, 'attesa', %s, %s, %s)",
                         (inc["id"], did, f"attesa:{adesso.isoformat()}", "; ".join(p["riassunto"] for p in attesa)[:900],
                          D.J({"passi": json.loads(json.dumps(attesa, default=str))})))
            conn.commit()
        return {"testo": testo, "errore": bool(out.get("errore")), "fatti": fatti, "attesa": len(attesa)}
    finally:
        C.MANDATO.reset(tok_m)
        IN_GIRO.reset(tok_g)
        C.CHAT.reset(tok_c)


def _fai_passi(conn, user: dict, passi: list) -> list[dict]:
    """Esegue i passi approvati (dal mandato o dal tasto), ognuno scritto in studio_azioni come dopo un sì."""
    from . import studio_cervello as C
    if not passi:
        return []
    did, A = user["id"], _app()
    puliti = [{k: v for k, v in p.items() if k not in ("mostra", "_bersaglio")} for p in passi]
    aid = conn.execute("INSERT INTO studio_azioni (dealer_id, strumento, argomenti, riassunto, stato, deciso_il, esito) VALUES (%s, 'piano', %s, %s, 'fatta', now(), %s) RETURNING id",
                       (did, D.J({"passi": json.loads(json.dumps(puliti, default=str))}), "; ".join(p["riassunto"] for p in passi)[:900], D.J({"incarico": True}))).fetchone()["id"]
    conn.commit()
    return C.esegui_piano(conn, user, {"id": aid, "argomenti": {"passi": puliti}}, getattr(A, "_service_gate", None), getattr(A, "_service_log", None))["esito"]["passi"]


def _racconto_passi(fatti: list, attesa: list) -> str:
    bene, male = [e for e in fatti if e["ok"]], [e for e in fatti if not e["ok"]]
    p = []
    if bene:
        p.append("Ho fatto " + (_quante(len(bene), "una cosa", "cose")) + ": " + "; ".join(str(e["frase"]).rstrip(".")[:140] for e in bene[:4]) + ".")
    if male:
        p.append(f"{_quante(len(male), 'Una non è riuscita', 'non sono riuscite')}: {str(male[0]['frase']).rstrip('.')[:140]}.")
    if attesa:
        p.append(f"{'Una cosa aspetta' if len(attesa) == 1 else f'{len(attesa)} cose aspettano'} il tuo via: {'; '.join(x['riassunto'][:120] for x in attesa[:3])}.")
    return " ".join(p) or "Oggi non c'era niente da fare."


def _tocca(inc: dict, adesso) -> bool:
    """È ora del giro di oggi?"""
    t = adesso.astimezone(D.ROMA)
    if t.strftime("%H:%M") < inc["ora"] or (inc["ultimo_resoconto"] and str(inc["ultimo_resoconto"])[:10] >= t.date().isoformat()):
        return False
    if inc["ogni"] == "lavorativi" and t.weekday() > 4:
        return False
    if inc["ogni"] == "settimana":
        return t.weekday() == D.dt(inc["creato"]).astimezone(D.ROMA).weekday() or not inc["ultimo_resoconto"]
    return True


def _prendi_giorno(conn, inc: dict, adesso) -> bool:
    """Il giro di oggi lo prende uno solo (due processi insieme non lo fanno due volte)."""
    g = adesso.astimezone(D.ROMA).date()
    r = conn.execute("UPDATE studio_incarichi SET ultimo_resoconto=%s, aggiornato=now() WHERE id=%s AND stato='attivo' "
                     "AND (ultimo_resoconto IS NULL OR ultimo_resoconto < %s) RETURNING id", (g, inc["id"], g)).fetchone()
    conn.commit()
    return bool(r)


def _compito_e_racconto(conn, did: int, inc: dict, adesso) -> None:
    from . import studio_auto as SAU
    out = esegui_compito(conn, SAU._utente(conn, did), inc, adesso, crea=CREA)
    if out["errore"]:                                       # il modello non rispondeva: si riprova al giro dopo, non domani
        conn.execute("UPDATE studio_incarichi SET ultimo_resoconto=NULL WHERE id=%s", (inc["id"],))
        conn.commit()
        return
    _di(conn, did, inc, f"giorno:{adesso.astimezone(D.ROMA).date()}", {"titolo": inc["titolo"], "testo": out["testo"]}, adesso)


CREA = None                       # nei test: il modello finto


def _lancia_compito(conn, did: int, inc: dict, adesso) -> None:
    """In un filo suo: un compito può pensare un minuto e gli avvisi degli altri saloni non devono aspettare."""
    if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("STUDIO_SOTTOFONDO", "1") == "0" or CREA is not None:
        return _compito_e_racconto(conn, did, inc, adesso)

    def lavoro():
        try:
            with _app().connect() as c2:
                _compito_e_racconto(c2, did, inc, adesso)
        except Exception as e:
            log.warning("STUDIO incarico %s: %s %s", inc["id"], type(e).__name__, str(e)[:160])
    threading.Thread(target=lavoro, daemon=True, name=f"incarico-{inc['id']}").start()


# ------------------------------------------------------------------ il giro (ogni 5 minuti, mai tra le 22 e le 8)
def giro(conn, did: int, adesso) -> int:
    n = 0
    from . import studio_direzione as DIR
    if DIR.leggi(conn, did)["sospeso"]:                     # «fermati»: niente da solo finché non dice di riprendere
        return 0
    _controlla_partiti(conn, did, adesso)
    righe = [_riga(r) for r in conn.execute("SELECT * FROM studio_incarichi WHERE dealer_id=%s AND stato='attivo' ORDER BY id", (did,)).fetchall()]
    scritto = False
    for inc in righe:
        try:
            finito = D.dt(inc["fine"]) <= adesso
            if inc["tipo"] == "auto":
                prima_volta = inc["ultimo_giro"] is None
                nuove = [] if finito else cerca(conn, did, inc)
                if not scritto and not finito:          # la coda si riempie solo col mandato o con un suo sì
                    scritto = contatta(conn, did, inc, adesso) is not None
                if finito:
                    n += _chiudi(conn, did, inc, adesso)
                elif _tocca(inc, adesso) and _prendi_giorno(conn, inc, adesso):
                    n += _di(conn, did, inc, f"giorno:{adesso.astimezone(D.ROMA).date()}", racconta(conn, did, inc, adesso), adesso)
                elif nuove and not prima_volta:             # uscita adesso: si dice subito, non domani
                    x = nuove[0]
                    altre = f" E altre {len(nuove) - 1}." if len(nuove) > 1 else ""
                    n += _di(conn, did, inc, f"nuova:{x['id']}", {"titolo": f"{inc['titolo']}: è uscita {x['nome']}", "trovate": [y["id"] for y in nuove],
                                                                 "testo": f"È appena uscita una {_frase_auto(x)}.{altre}"}, adesso)
            elif finito:
                n += _chiudi(conn, did, inc, adesso)
            elif _tocca(inc, adesso) and _prendi_giorno(conn, inc, adesso):
                _lancia_compito(conn, did, inc, adesso)
                n += 1
        except Exception as e:
            conn.rollback()
            log.warning("STUDIO incarico %s salone=%s: %s %s", inc["id"], did, type(e).__name__, str(e)[:160])
    return n


def _chiudi(conn, did: int, inc: dict, adesso) -> int:
    r = conn.execute("UPDATE studio_incarichi SET stato='finito', aggiornato=now() WHERE id=%s AND stato='attivo' RETURNING id", (inc["id"],)).fetchone()
    conn.execute("UPDATE studio_incarichi_voci SET contatto='no', contatto_nota='incarico finito' WHERE incarico_id=%s AND contatto='in_coda'", (inc["id"],))
    conn.commit()
    if not r:
        return 0
    if inc["tipo"] == "auto":
        rac = racconta(conn, did, inc, adesso, finale=True)
    else:
        g = conn.execute("SELECT count(*) AS n FROM studio_incarichi_voci WHERE incarico_id=%s AND genere='resoconto'", (inc["id"],)).fetchone()["n"]
        rac = {"titolo": f"{inc['titolo']}: finito", "testo": f"Ho finito l'incarico «{inc['titolo']}»: l'ho fatto per {_quante(g, 'un giorno', 'giorni')}. Se vuoi continuo."}
    return int(_di(conn, did, inc, "fine", rac, adesso))


# ------------------------------------------------------------------ gli strumenti di Jarvis
def _permessi(a: dict) -> list[str]:
    p = [x for x in (a.get("da_solo") or []) if x in PERMESSI] if isinstance(a.get("da_solo"), list) else []
    if D.vero(a.get("contatta_da_solo")) and "contatta_venditori" not in p:
        p.append("contatta_venditori")
    return p


_FILTRI = ("marca", "modello", "versione", "prezzo_min", "prezzo_max", "km_max", "anno_min", "anno_max", "carburante", "cambio", "zona", "raggio", "guadagno_min")


def _prepara_nuovo(conn, did: int, a: dict) -> tuple[dict, str]:
    if IN_GIRO.get():
        raise D.Errore("dentro un incarico non se ne crea un altro")
    a = dict(a or {})
    tipo = "compito" if a.get("tipo") == "compito" or (a.get("richiesta") and not a.get("tipo")) else "auto"
    richiesta = re.sub(r"\s+", " ", str(a.get("richiesta") or "")).strip()[:1500]
    if tipo == "compito" and len(richiesta) < 8:
        raise D.Errore("dimmi cosa devo fare a ogni giro")
    if conn.execute("SELECT count(*) AS n FROM studio_incarichi WHERE dealer_id=%s AND stato='attivo'", (did,)).fetchone()["n"] >= ATTIVI_MAX:
        raise D.Errore(f"ho già {ATTIVI_MAX} incarichi aperti: chiudiamone uno")
    try:
        giorni = max(1, min(int(a.get("giorni") or GIORNI_PREDEFINITI), GIORNI_MAX))
        massimo = max(1, min(int(a.get("massimo_al_giorno") or MAX_GIORNO), MAX_GIORNO_TETTO))
    except (TypeError, ValueError):
        giorni, massimo = GIORNI_PREDEFINITI, MAX_GIORNO
    m = re.fullmatch(r"(\d{1,2})(?:[:.](\d{2}))?", str(a.get("ora") or "9").strip())
    h, mi = (int(m[1]), int(m[2] or 0)) if m else (9, 0)
    ora = f"{min(max(h, 8), 21):02d}:{min(mi, 59):02d}"
    permessi = _permessi(a)
    cr = {k: a[k] for k in _FILTRI if a.get(k) not in (None, "", [])} if tipo == "auto" else {}
    if tipo == "auto":
        danni = [x for x in (a.get("danni") or []) if x in DANNI] if isinstance(a.get("danni"), list) else []
        if danni:
            cr["danni"] = danni
            cr["airbag"] = "non_scoppiati" if a.get("airbag") == "non_scoppiati" else "qualsiasi"
        cr["solo_buone"] = a.get("solo_buone") is not False
    titolo = re.sub(r"\s+", " ", str(a.get("titolo") or "")).strip()[:80] or (richiesta[:60] if richiesta else "Auto da seguire")
    messaggio = re.sub(r"\s+", " ", str(a.get("messaggio") or "")).strip()[:500]
    fatto = {"tipo": tipo, "titolo": titolo, "richiesta": richiesta, "criteri": cr, "permessi": permessi, "messaggio": messaggio, "max_giorno": massimo,
             "ogni": a.get("ogni") if a.get("ogni") in ("giorno", "lavorativi", "settimana") else "giorno", "ora": ora, "giorni": giorni, "_pronto": True}
    poteri = ", ".join(PERMESSI[p][0] for p in permessi)
    return fatto, (f"seguo «{titolo}» per {_quante(giorni, 'un giorno', 'giorni')}" + (f" e faccio da solo: {poteri} (massimo {massimo} al giorno)" if poteri else ""))


def nuovo(conn, user: dict, a: dict) -> dict:
    did = user["id"]
    if not a.get("_pronto"):
        a, _ = _prepara_nuovo(conn, did, a)
    if a["tipo"] == "auto":
        from . import studio_auto as SAU
        SAU.accesso_auto(conn, user)
    doppio = conn.execute("SELECT id, titolo FROM studio_incarichi WHERE dealer_id=%s AND stato='attivo' AND tipo=%s AND criteri=%s::jsonb AND richiesta=%s LIMIT 1",
                          (did, a["tipo"], D.J(a["criteri"]), a["richiesta"])).fetchone()
    adesso = D.ora()
    if doppio:                                              # lo stesso incarico ridetto: si aggiorna, non se ne aprono due
        conn.execute("UPDATE studio_incarichi SET permessi=%s, messaggio=%s, max_giorno=%s, fine=%s, ora=%s, aggiornato=now() WHERE id=%s",
                     (D.J(a["permessi"]), a["messaggio"], a["max_giorno"], adesso + timedelta(days=a["giorni"]), a["ora"], doppio["id"]))
        iid = doppio["id"]
        if "contatta_venditori" in a["permessi"]:
            _metti_in_coda(conn, did, iid)
    else:
        iid = conn.execute("INSERT INTO studio_incarichi (dealer_id, tipo, titolo, richiesta, criteri, permessi, messaggio, max_giorno, ogni, ora, fine) "
                           "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                           (did, a["tipo"], a["titolo"], a["richiesta"], D.J(a["criteri"]), D.J(a["permessi"]), a["messaggio"], a["max_giorno"], a["ogni"],
                            a["ora"], adesso + timedelta(days=a["giorni"]))).fetchone()["id"]
    conn.commit()
    inc = _prendi(conn, did, iid)
    out = {"ok": True, "incarico_id": iid, "titolo": inc["titolo"], "fino_a": D.fmt_ora(inc["fine"]), "racconto_ogni_giorno_alle": inc["ora"],
           "gia_aperto": bool(doppio), "puo_fare_da_solo": [PERMESSI[p][0] for p in inc["permessi"]]}
    if inc["tipo"] == "auto":
        trovate = [] if doppio else cerca(conn, did, inc)
        out["trovate_subito"] = len(trovate)
        out["migliori"] = [_vista(x) for x in trovate[:3]]
        out["frase"] = (f"Ci penso io per {a['giorni']} giorni. " + (f"Intanto {'ce n’è già una' if len(trovate) == 1 else f'ce ne sono già {len(trovate)}'}: "
                        f"{'è' if len(trovate) == 1 else 'la migliore è'} una {_frase_auto(trovate[0])}." if trovate else "Per ora non c'è niente di buono, appena esce te lo dico."))
        out["_schermo"] = {"tab": "auto", "incarichi": True} if trovate else {}
    else:
        out["frase"] = f"Va bene, me ne occupo io {'ogni settimana' if inc['ogni'] == 'settimana' else 'tutti i giorni'} alle {inc['ora']} e poi ti racconto."
    return out


def _vista(x: dict) -> dict:
    """Quello che vede il modello di un'auto trovata (mai link o numero)."""
    return {k: x.get(k) for k in ("id", "nome", "anno", "km", "prezzo", "zona", "danni", "airbag", "sana", "riparazione", "perche") if x.get(k) not in (None, [], "")}


def _prendi(conn, did: int, quale) -> dict:
    """Un incarico per id o per parole del titolo; senza niente, l'unico attivo."""
    if quale not in (None, "") and str(quale).isdigit():
        r = conn.execute("SELECT * FROM studio_incarichi WHERE id=%s AND dealer_id=%s", (int(quale), did)).fetchone()
        if r:
            return _riga(r)
        raise D.Errore("quell'incarico non c'è")
    righe = [_riga(r) for r in conn.execute("SELECT * FROM studio_incarichi WHERE dealer_id=%s AND stato<>'finito' ORDER BY id DESC", (did,)).fetchall()]
    parole = [p for p in re.findall(r"\w{3,}", str(quale or "").lower()) if p not in ("incarico", "quello", "quella", "delle", "della", "auto")]
    if parole:
        righe = [r for r in righe if any(p[:5] in f"{r['titolo']} {r['richiesta']} {json.dumps(r['criteri'], ensure_ascii=False)}".lower() for p in parole)]
    if not righe:
        raise D.Errore("non ho incarichi così")
    if len(righe) > 1:
        raise D.Errore("ne ho più d'uno: " + ", ".join(f"«{r['titolo']}»" for r in righe[:4]) + ". Quale?")
    return righe[0]


def _metti_in_coda(conn, did: int, iid: int, ids: list | None = None) -> int:
    r = conn.execute("UPDATE studio_incarichi_voci SET contatto='in_coda', contatto_nota='' WHERE dealer_id=%s AND incarico_id=%s AND genere='trovata' AND contatto='' "
                     "AND NOT coalesce((dati->>'verificare')::boolean, false) AND (%s::bigint[] IS NULL OR listing_id = ANY(%s::bigint[])) RETURNING id",
                     (did, iid, ids, ids)).fetchall()
    conn.commit()
    return len(r)


AZIONI = ("elenco", "trovate", "contatta_tutte", "da_solo", "fai", "ferma", "riprendi", "chiudi", "allunga", "adesso")
_COL_SI = frozenset({"contatta_tutte", "da_solo", "fai"})


def _prepara_incarichi(conn, did: int, a: dict) -> tuple[dict, str]:
    if IN_GIRO.get():
        raise D.Errore("dentro un incarico non si cambia il mandato")
    inc = _prendi(conn, did, a.get("incarico"))
    a = {**{k: v for k, v in a.items() if k in ("azione", "giorni", "auto_ids", "massimo_al_giorno")}, "incarico": inc["id"]}
    if a["azione"] == "fai":
        v = conn.execute("SELECT testo FROM studio_incarichi_voci WHERE incarico_id=%s AND genere='attesa' AND contatto='' ORDER BY id DESC LIMIT 1", (inc["id"],)).fetchone()
        if not v:
            raise D.Errore("non c'è niente che aspetta")
        return a, v["testo"]
    if inc["stato"] == "finito":
        raise D.Errore("quell'incarico è finito: se vuoi lo faccio ripartire")
    if inc["tipo"] != "auto":
        raise D.Errore("questo incarico non riguarda i venditori di auto")
    return a, (f"scrivo da solo ai venditori delle auto di «{inc['titolo']}»" + ("" if a["azione"] == "contatta_tutte" else ", anche a quelle che trovo da adesso in poi")
               + f", al massimo {inc['max_giorno']} al giorno")


def incarichi(conn, user: dict, a: dict) -> dict:
    did, az = user["id"], a.get("azione") if a.get("azione") in AZIONI else "elenco"
    if az == "elenco":
        righe = elenco(conn, did)["incarichi"]
        return {"incarichi": [{k: r[k] for k in ("id", "titolo", "tipo", "stato", "fino_a", "trovate", "scritti", "ultimo") if r.get(k) not in (None, "")}
                              | {"puo_fare_da_solo": r["da_solo"] or "niente: guarda e racconta, non scrive a nessuno"} for r in righe]}
    inc = _prendi(conn, did, a.get("incarico"))
    if az in _COL_SI - {"fai"} and inc["stato"] == "finito":
        raise D.Errore("quell'incarico è finito: se vuoi lo faccio ripartire")
    if az == "trovate":
        ricontrolla(conn, did, inc["id"])
        voci = conn.execute("SELECT v.dati, v.contatto, v.contatto_nota FROM studio_incarichi_voci v JOIN listings l ON l.id=v.listing_id AND l.status='attivo' "
                            "WHERE v.incarico_id=%s AND v.genere='trovata' ORDER BY v.id DESC LIMIT 30", (inc["id"],)).fetchall()
        return {"incarico": inc["titolo"], "trovate": [_vista(_j(v["dati"], {})) | {"contatto": v["contatto"] or "non ancora", "nota": v["contatto_nota"]} for v in voci],
                "_schermo": {"tab": "auto", "incarichi": True}}
    if az in ("contatta_tutte", "da_solo"):
        if az == "da_solo" and "contatta_venditori" not in inc["permessi"]:
            conn.execute("UPDATE studio_incarichi SET permessi=%s, aggiornato=now() WHERE id=%s", (D.J(inc["permessi"] + ["contatta_venditori"]), inc["id"]))
        ids = [int(x) for x in a["auto_ids"] if str(x).isdigit()] if isinstance(a.get("auto_ids"), list) and a["auto_ids"] else None
        n = _metti_in_coda(conn, did, inc["id"], ids)
        return {"ok": True, "in_coda": n, "frase": (f"Va bene, scrivo {_quante(n, 'al venditore', 'venditori') if n == 1 else f'ai {n} venditori'}, uno alla volta tra le 9 e le 20."
                if n else "Quelle di adesso sono già a posto") + (" E alle prossime che trovo scrivo da solo." if az == "da_solo" else "")}
    if az == "fai":
        v = conn.execute("UPDATE studio_incarichi_voci SET contatto='mandato', contatto_il=now() WHERE id=(SELECT id FROM studio_incarichi_voci WHERE incarico_id=%s "
                         "AND dealer_id=%s AND genere='attesa' AND contatto='' ORDER BY id DESC LIMIT 1) RETURNING dati", (inc["id"], did)).fetchone()
        conn.commit()
        if not v:
            raise D.Errore("non c'è niente che aspetta")
        return {"ok": True, "frase": _racconto_passi(_fai_passi(conn, user, _j(v["dati"], {}).get("passi") or []), [])}
    if az == "adesso":
        if inc["tipo"] != "auto":
            _lancia_compito(conn, did, inc, D.ora())
            return {"ok": True, "frase": "Ci lavoro adesso, ti dico appena ho finito."}
        nuove = cerca(conn, did, inc)
        return {"ok": True, "nuove": len(nuove), "migliori": [_vista(x) for x in nuove[:3]]}
    stato = {"ferma": "pausa", "riprendi": "attivo", "chiudi": "finito"}.get(az)
    if az == "allunga":
        g = max(1, min(int(D.num(a.get("giorni")) or 7), GIORNI_MAX))
        conn.execute("UPDATE studio_incarichi SET fine=GREATEST(fine, now()) + make_interval(days => %s), stato='attivo', aggiornato=now() WHERE id=%s", (g, inc["id"]))
    else:
        conn.execute("UPDATE studio_incarichi SET stato=%s, aggiornato=now() WHERE id=%s", (stato, inc["id"]))
        if az in ("ferma", "chiudi"):                       # fermo vuol dire fermo: anche i messaggi in coda
            conn.execute("UPDATE studio_incarichi_voci SET contatto='', contatto_nota='' WHERE incarico_id=%s AND contatto='in_coda'", (inc["id"],))
    conn.commit()
    frase = {"ferma": "Fermo.", "chiudi": "Chiuso.", "riprendi": "Riparto."}.get(az) or f"Vado avanti fino a {D.fmt_ora(_prendi(conn, did, inc['id'])['fine'])}."
    return {"ok": True, "titolo": inc["titolo"], "frase": frase}


# ------------------------------------------------------------------ pagina e giornata
def elenco(conn, did: int, a: dict | None = None) -> dict:
    out = []
    for r in conn.execute("SELECT * FROM studio_incarichi WHERE dealer_id=%s AND (stato<>'finito' OR aggiornato > now() - interval '3 days') "
                          "ORDER BY (stato='attivo') DESC, id DESC LIMIT 20", (did,)).fetchall():
        inc = _riga(r)
        voci = conn.execute("SELECT v.id, v.listing_id, v.genere, v.dati, v.testo, v.contatto, v.contatto_nota, v.creato FROM studio_incarichi_voci v "
                            "LEFT JOIN listings l ON l.id=v.listing_id WHERE v.incarico_id=%s AND (v.genere<>'trovata' OR l.status='attivo') ORDER BY v.id DESC LIMIT 60",
                            (inc["id"],)).fetchall()
        trovate = [{**_j(v["dati"], {}), "voce": v["id"], "contatto": v["contatto"], "nota": v["contatto_nota"]} for v in voci if v["genere"] == "trovata"]
        for t in trovate:
            t.pop("compito", None)
        ultimo = next((v["testo"] for v in voci if v["genere"] == "resoconto"), "")
        attesa = next((v["testo"] for v in voci if v["genere"] == "attesa" and not v["contatto"]), "")
        out.append({"id": inc["id"], "titolo": inc["titolo"], "tipo": inc["tipo"], "stato": inc["stato"], "fino_a": D.fmt_ora(inc["fine"]), "ora": inc["ora"],
                    "da_solo": [PERMESSI[p][0] for p in inc["permessi"] if p in PERMESSI], "trovate": len(trovate), "auto": trovate[:12],
                    "scritti": sum(1 for t in trovate if t["contatto"] in ("mandato", "incerto", "partito")), "ultimo": ultimo, "attesa": attesa,
                    "guardate": int(inc["conti"].get("guardate") or 0)})
    return {"incarichi": out}


def novita(conn, did: int, a: dict | None = None) -> dict:
    """La pagina la chiede ogni minuto: i resoconti non ancora detti a voce (ognuno una volta sola, mai di notte)."""
    if D.in_silenzio():
        return {"da_dire": []}
    r = conn.execute("UPDATE studio_incarichi_voci SET detto_il=now() WHERE dealer_id=%s AND genere='resoconto' AND detto_il IS NULL "
                     "AND creato > now() - interval '20 hours' RETURNING id, testo, incarico_id", (did,)).fetchall()
    conn.commit()
    return {"da_dire": [{"testo": x["testo"], "incarico": x["incarico_id"]} for x in sorted(r, key=lambda x: x["id"])[-3:]]}


def _tasto(conn, did: int, a: dict) -> dict:
    """I tasti della pagina: il tocco è il sì."""
    from . import studio_auto as SAU
    return incarichi(conn, SAU._utente(conn, did), {k: a.get(k) for k in ("azione", "incarico", "giorni", "auto_ids")})


def passo_giornata(conn, did: int, adesso=None) -> dict | None:
    """Nel buongiorno: cosa hanno portato gli incarichi da ieri (una frase per incarico, al massimo due)."""
    r = conn.execute("UPDATE studio_incarichi_voci SET detto_il=now() WHERE id IN (SELECT v.id FROM studio_incarichi_voci v JOIN studio_incarichi i ON i.id=v.incarico_id "
                     "WHERE v.dealer_id=%s AND v.genere='resoconto' AND v.detto_il IS NULL AND v.creato > now() - interval '20 hours' ORDER BY v.id DESC LIMIT 2) RETURNING testo",
                     (did,)).fetchall()
    conn.commit()
    return {"chiave": "incarichi", "frase": " ".join(x["testo"] for x in r), "elementi": []} if r else None


def contesto(conn, did: int, frase: str = "") -> str:
    righe = conn.execute("SELECT i.id, i.titolo, i.stato, i.fine, i.permessi, (SELECT testo FROM studio_incarichi_voci v WHERE v.incarico_id=i.id AND v.genere='resoconto' "
                         "ORDER BY v.id DESC LIMIT 1) AS ultimo FROM studio_incarichi i WHERE i.dealer_id=%s AND i.stato<>'finito' ORDER BY i.id DESC LIMIT 6", (did,)).fetchall()
    return "I tuoi incarichi aperti: " + "; ".join(f"{r['id']} «{r['titolo']}» ({r['stato']}, fino a {D.fmt_ora(r['fine'])}; " + ("da solo può " + ", ".join(PERMESSI[p][0] for p in _j(r["permessi"], []) if p in PERMESSI) if _j(r["permessi"], []) else "NON scrive a nessuno")
                                                  + (f"; ultimo: {r['ultimo'][:160]}" if r["ultimo"] else "") + ")"
                                                  for r in righe) if righe else ""


_S, _I = {"type": "string"}, {"type": "integer"}
STRUMENTI = [
    ("incarico_nuovo", "Un lavoro che dura GIORNI e che porti avanti da solo: «per una settimana tienimi d'occhio…», «ogni mattina controlla… e fai…», "
     "«quando trovi certe auto contattale tutte da solo». tipo auto = cerca auto e le segue: filtri; danni per le auto con danni («incidentate», "
     "«incendiate», «bruciate», «grandinate»), airbag=non_scoppiati se le vuole senza airbag scoppiati («senza airbag» detto di un'incidentata vuol dire "
     "questo). tipo compito = qualsiasi altra cosa: in richiesta scrivi per intero cosa fare a ogni giro, come a un collega che non c'era. "
     "Quello che ti lascia fare senza chiedere ogni volta va in da_solo (e contatta_da_solo per i venditori): SOLO se l'ha detto. Dopo di' in una riga "
     "che ci pensi tu e la più conveniente trovata subito.",
     {"titolo": {"type": "string", "description": "corto, come lo chiamerebbe lui: «Incidentate senza airbag scoppiati»"},
      "tipo": {"type": "string", "enum": ["auto", "compito"]}, "richiesta": {"type": "string", "description": "solo compito: cosa fare a ogni giro, completo"},
      "danni": {"type": "array", "items": {"type": "string", "enum": list(DANNI)}}, "airbag": {"type": "string", "enum": ["non_scoppiati", "qualsiasi"]},
      "solo_buone": {"type": "boolean", "description": "false = tutte, anche senza margine"},
      "marca": _S, "modello": _S, "prezzo_min": _I, "prezzo_max": _I, "km_max": _I, "anno_min": _I, "anno_max": _I,
      "carburante": {"type": "string", "enum": ["benzina", "diesel", "gpl", "metano", "ibrida", "elettrica"]},
      "raggio": {"type": "integer", "description": "km dal salone"}, "guadagno_min": _I,
      "giorni": {"type": "integer", "description": "quanto dura (una settimana = 7)"}, "ora": {"type": "string", "description": "a che ora racconta, es. 09:00"},
      "ogni": {"type": "string", "enum": ["giorno", "lavorativi", "settimana"]},
      "contatta_da_solo": {"type": "boolean", "description": "true solo se ha detto di contattare da solo i venditori"},
      "messaggio": {"type": "string", "description": "cosa scrivere ai venditori, se lo dice"},
      "da_solo": {"type": "array", "items": {"type": "string", "enum": list(PERMESSI)}, "description": "cosa può fare da solo, se l'ha detto"},
      "massimo_al_giorno": _I}, ["titolo", "tipo"], False),
    ("incarichi", "Gli incarichi aperti: elenco («a che punto sei con le incidentate?»), trovate, adesso (gira subito), ferma, riprendi, chiudi, allunga (giorni); "
     "contatta_tutte = scrive ai venditori delle auto già trovate («sì, contattale»; auto_ids per sceglierne alcune); da_solo = da adesso scrive da solo anche "
     "alle prossime; fai = fa quello che aspettava il suo via.",
     {"azione": {"type": "string", "enum": list(AZIONI)}, "incarico": {"type": "string", "description": "id o parole del titolo"},
      "auto_ids": {"type": "array", "items": _I}, "giorni": _I}, ["azione"], False),
]
GESTORI = {"incarico_nuovo": nuovo, "incarichi": incarichi}
PREPARA = {"incarico_nuovo": _prepara_nuovo, "incarichi": _prepara_incarichi}
CONFERMA_SE = {"incarico_nuovo": lambda a: bool(_permessi(a)), "incarichi": lambda a: a.get("azione") in _COL_SI}
# 26/12: nel diario ci va quello che è successo davvero. Prima «ferma» e perfino «a che punto sei?» passavano dalla domanda del
# mandato e nel registro restava «scrivo da solo ai venditori...», cosa mai fatta né chiesta.
_NEL_DIARIO = {"ferma": "messo in pausa", "riprendi": "fatto ripartire", "chiudi": "chiuso", "allunga": "allungato"}
REGISTRA = {"incarichi": lambda a, out: f"{_NEL_DIARIO[a['azione']]} l'incarico «{out.get('titolo') or ''}»" if a.get("azione") in _NEL_DIARIO else ""}
ESITO = {n: lambda out: str((out or {}).get("frase") or (out or {}).get("errore") or "Fatto.") for n in GESTORI}
SEZIONE = {n: "auto" for n in GESTORI}
PROMPT = ("Incarichi: se ti chiede qualcosa che dura nel tempo o si ripete («per una settimana…», «ogni giorno…», «quando trovi… fai…», «tienimi "
          "d'occhio…», «occupatene tu») usa incarico_nuovo, non un promemoria: il lavoro lo fai tu. Un avviso su una ricerca semplice resta "
          "avvisami_auto. Se dice «contattale tutte», «non chiedermi ogni volta» il mandato è dato: mettilo in contatta_da_solo / da_solo e non "
          "richiederglielo. Quando racconti un incarico: quante buone, la migliore e perché, cosa hai già fatto. Mai l'elenco.")
CONTESTO = [contesto]
CONTROLLI = [("incarichi", giro)]
GIORNATA = [passo_giornata]


def _rotta(fn):
    async def rotta(request):
        from . import studio_api as SA          # qui: studio_api importa i moduli
        return await SA.api(fn)(request)
    return rotta


ROTTE = [Route("/api/studio/incarichi", _rotta(elenco)), Route("/api/studio/incarichi/novita", _rotta(novita)),
         Route("/api/studio/incarichi/tasto", _rotta(_tasto), methods=["POST"])]
