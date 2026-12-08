"""16/11 (fond-server): lavori una tantum di BREVO_IMPORT_LISTE spostati dal sito al cron.

Prima il sito (512 MB) li faceva TUTTI in thread all'avvio: raccolte di ore (raccolta60), analisi (perche_fuori,
prova_cieca), chiamate Brevo... e si gonfiava. Ora:
  - il sito, all'avvio, per ogni voce SPOSTABILE di BREVO_IMPORT_LISTE scrive una riga nella coda (tabella coda_lavori,
    valore = la voce, una sola volta: un riavvio non la duplica) e non la esegue;
  - il cron la esegue: le voci brevi all'inizio del giro opportunità (ogni 3 ore), le lunghe nel passo notturno del
    cron mercato. Stesso codice di prima (spostato qui senza cambiarlo, tolte solo le attese di avvio del sito) e stesse
    chiavi _una_volta: una voce già fatta (anche dal sito prima di questo cambio, es. raccolta60:tel1611) NON si rifà;
  - se al cron manca una variabile che serve (es. BREVO_API_KEY) la riga passa a 'web' e la fa il sito, come prima;
    se nessun cron la prende entro LAVORI_RIPIEGO_ORE (6) ore, la fa il sito (ripiego), sempre con le stesse chiavi.
Le voci che leggono l'elenco del sito in memoria (su_misura, nuovi_sm, rinvio_sm, su_misura2, zona, wa30, "1") restano
nel sito. LAVORI_NEL_CRON (sul sito): 'lunghi' (predefinito) manda al cron solo le voci lunghe (raccolta60, perche_fuori,
prova_cieca: quelle che gonfiano il sito); 'tutti' anche le brevi (chiamate Brevo: partono al giro dopo, fino a 3 ore);
'0' torna a prima. LAVORI_CRON=0 (sul cron) spegne l'esecuzione nel cron (le voci restano in coda, poi il sito le fa).

29/11 (cliente: "tutto ciò che è indipendente in parallelo", pipeline/lavori_parallelo.py): il sito ha 2 GB e le voci
lunghe girano di nuovo SUBITO nel sito, in parallelo; la coda resta solo come RIPIEGO quando la memoria del sito è alta
(o quando una voce lunga si ferma a tempo finito e va ripresa). Nel sito il ripiego le riprende appena la memoria torna
sotto soglia (prendi con ripiego_ore_lunghi=0), senza aspettare la notte; nel cron le lunghe in coda girano fino a
CRON_PARALLELI_MAX insieme (la seconda parte solo se il container è sotto CRON_MEMORIA_QUOTA). Le voci di invio, anche
qui, una alla volta nell'ordine della coda.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
import time

lg = logging.getLogger("scovo")
log = logging.getLogger("coda_lavori")

BREVO = ("BREVO_API_KEY",)
# prefisso -> (lungo, variabili che servono al processo che lo esegue)
SPOSTABILI: dict = {
    "perche_fuori:": (True, ()),
    "prova_cieca:": (True, ("ANTHROPIC_API_KEY",)),
    "raccolta60:": (True, ()),
    "raccolta_numeri:": (True, ()),     # 18/11 (cliente, OK): nuovi numeri di saloni (vetrine Subito + Pagine Gialle)
    "raccolta_contatti:": (True, ()),   # 25/11 (cliente): email e cellulari dai siti dei saloni (robots.txt, pause)
    "cell_annunci:": (True, ()),        # 29/11 (cliente): cellulari dei saloni scritti negli annunci già nel database
    "osm:": (False, ()),
    "brevo_programma:": (False, BREVO),  # 9/12 (cliente): bozze Brevo -> destinatari e invio programmato                # 8/12 (cliente): saloni da OpenStreetMap, gratis (una chiamata, pochi secondi)
    "copia_brevo:": (False, BREVO),     # 8/12: consegne recenti (CELL_ANN, RACC_CELL, OSM...) in modelli Brevo non attivi
    "censimento:": (False, ()),         # 16/11 sera: sola lettura, niente AI; SOLO nel sito (SOLO_SITO), subito
    "mix:": (False, BREVO),
    "togli_lista:": (False, BREVO),
    "giro_lotto:": (False, BREVO),
    "fuori84:": (False, BREVO),
    "liberoms:": (False, BREVO),
    "mattina:": (False, BREVO),
    "fermi:": (False, BREVO),
    "fermi2:": (False, BREVO),
    "conta_email:": (False, BREVO),
    "carica_tutti:": (False, BREVO),    # 24/11 11:35 (cliente: "carica tutti tutti tutti ... tranne quelli esclusi")
    "pulita:": (False, BREVO),
    "cliccati:": (False, BREVO),
    "aperture:": (False, BREVO),
    "rimetti:": (False, BREVO),
    "utenti:": (False, ()),             # solo una lettura del database
    "clienti_tel:": (False, ()),        # 19/11 16:31 (cliente: "con numeri di telefono, fallo tu"): telefoni dei soli paganti
    "giro1711:": (False, BREVO),        # 17/11 sera (cliente): due liste + due campagne, subito nel sito
    "base_vendute:": (False, ()),       # 18/11 notte (cliente, OK): ricalcolo di prova su vendute e commercianti, sola lettura
    "conta_mercato:": (False, ()),      # 18/11 notte: quanti annunci hanno i siti contro quanti ne abbiamo (sola lettura)
    "rivaluta_allargata:": (False, ()),  # 26/11: una tantum, le auto pochi_confronti con la stima allargata; SOLO nel sito
    "rivaluta_base:": (False, ()),      # 18/11 (cliente, OK): rivalutazione una tantum col valore da vendute e commercianti
    "ribassi_accesi:": (False, ()),     # 19/11 10:23 (cliente: "attiva i ribassi"): li riaccende con le fasce salvate
    "ribassi_spenti:": (False, ()),     # 18/11 23:04 (cliente: "perché i ribassi sono ancora attivi? disattivalo")
    "non_aperti:": (False, BREVO),      # 25/11 (cliente): lista Brevo di chi non ha aperto le campagne; SOLO nel sito, subito
    "lettura_completa:": (False, ()),   # 25/11 (cliente: "leggi tutti gli annunci, subito"): avvio a mano; SOLO nel sito
    "lettura_zona:": (False, ()),       # 27/11: lettura mirata di una zona (Ferrara), SOLO nel sito
    "lettura_200km:": (False, ()),      # 28/11 (cliente: "raggio di 200 km da AutoScout"): lettura una tantum, SOLO nel sito
    "lettura_subito_200km:": (False, ()),  # 28/11 (cliente: "Subito anche a 200 km"): lettura una tantum, SOLO nel sito
    "rivaluta_200km:": (False, ()),     # 28/11 (cliente: lontane alla valutazione e al sito): una tantum, SOLO nel sito
    "esporta_raccolta:": (False, BREVO),  # 25/11 (cliente): i cellulari di raccolta_contatti in una lista Brevo; SOLO nel sito
    "conteggio_numeri:": (False, ()),     # 29/11 (cliente): tutti i numeri di commercianti per distanza da Sesto; SOLO nel sito
    "interessati_email:": (False, ()),    # 30/11 17:40 (cliente): elenco degli interessati con i numeri a info@skovo.app
    "email_zona:": (False, ()),           # 30/11 (cliente): email dei saloni entro 50 km in una lista Brevo nuova; SOLO nel sito
}
# 16/11 sera (cliente: "il risultato adesso"): voci eseguite da coda_lavori.esegui ma SEMPRE nel sito, appena dopo
# il deploy (filo di brevo_liste in web/app.py), mai messe nella coda del cron, qualunque sia LAVORI_NEL_CRON
SOLO_SITO = ("clienti_tel:", "utenti:", "censimento:", "giro1711:", "perche_fuori:ora", "conta_mercato:", "base_vendute:", "rivaluta_base:", "rivaluta_allargata:", "ribassi_spenti:", "ribassi_accesi:", "non_aperti:", "esporta_raccolta:", "conteggio_numeri:", "email_zona:", "interessati_email:", "lettura_completa:", "lettura_zona:", "lettura_200km:", "lettura_subito_200km:", "rivaluta_200km:")   # 17/11 21:43 cliente: "lancialo adesso" (perche_fuori:ora = subito nel sito)
RIPIEGO_ORE = 6                 # voci brevi non prese da nessun cron entro tante ore: le fa il sito
RIPIEGO_ORE_LUNGHI = 30         # voci lunghe: il passo notturno passa una volta al giorno
CRON_PARALLELI_MAX = 2          # 29/11: voci lunghe insieme nel cron (512 MB), ognuna nel suo processo
CRON_MEMORIA_QUOTA = 0.5        # 29/11: la seconda voce in parallelo parte solo con il container sotto il 50% del limite

SQL_TABELLA = """CREATE TABLE IF NOT EXISTS coda_lavori (
    valore     TEXT PRIMARY KEY,
    stato      TEXT NOT NULL DEFAULT 'in_coda',      -- in_coda | in_corso | fatto | web | errore
    lungo      BOOLEAN NOT NULL DEFAULT false,
    creato_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    preso_at   TIMESTAMPTZ,
    finito_at  TIMESTAMPTZ,
    chi        TEXT,
    nota       TEXT
)"""


def _prefisso(v: str) -> str | None:
    for p in SPOSTABILI:
        if v.startswith(p):
            return p
    return None


def modo() -> str:
    """LAVORI_NEL_CRON (sul sito): 'lunghi' (predefinito: raccolte e analisi di ore, quelle che gonfiano il sito),
    'tutti' (anche le chiamate Brevo brevi: partono al giro del cron, fino a 3 ore dopo), '0' (tutto nel sito)."""
    m = (os.environ.get("LAVORI_NEL_CRON") or "lunghi").strip().lower()
    return {"1": "lunghi", "si": "lunghi"}.get(m, m)


def spostabile(v: str) -> bool:
    """La voce va al cron? Le lunghe sempre (salvo LAVORI_NEL_CRON=0), le brevi solo con LAVORI_NEL_CRON=tutti."""
    if not v or _prefisso(v) is None or v.startswith(SOLO_SITO):
        return False
    m = modo()
    return m == "tutti" or (m == "lunghi" and lungo(v))


def lungo(v: str) -> bool:
    p = _prefisso(v)
    return bool(p and SPOSTABILI[p][0])


def mancano(v: str, env: dict | None = None) -> list[str]:
    """Variabili che servono a `v` e mancano in questo processo."""
    env = os.environ if env is None else env
    p = _prefisso(v)
    if not p:
        return []
    req = SPOSTABILI[p][1]
    if p == "prova_cieca:" and v.split(":")[3:4] == ["solo_calcolo"]:
        req = ()
    return [k for k in req if not (env.get(k) or "").strip()]


def _connetti():
    from ..db import connect
    return connect()


def assicura(conn) -> None:
    conn.execute(SQL_TABELLA)
    conn.commit()


def metti(v: str, connetti=None) -> bool:
    """Dal sito: la voce va in coda (una volta sola). True se è in coda (nuova o già presente)."""
    with (connetti or _connetti)() as c:
        assicura(c)
        r = c.execute("INSERT INTO coda_lavori (valore, lungo) VALUES (%s, %s) ON CONFLICT (valore) DO NOTHING "
                      "RETURNING valore", (v, lungo(v))).fetchone()
        c.commit()
    lg.warning("LAVORI %s %s per il cron", v[:60], "messo in coda" if r else "già in coda")
    return True


def prendi(chi: str, lunghi: bool | None, connetti=None, ripiego_ore: float | None = None,
           ripiego_ore_lunghi: float | None = None) -> list[str]:
    """Le voci da fare adesso per `chi` ('cron' o 'web'), segnate 'in_corso' (FOR UPDATE SKIP LOCKED: due processi non
    prendono la stessa). cron: 'in_coda' (lunghi=True le lunghe, False le brevi, None tutte). web: 'web' e le 'in_coda'
    più vecchie di ripiego_ore (le lunghe: ripiego_ore_lunghi, 0 = subito). Una riga 'in_corso' da più di 13 ore
    (processo morto) torna prendibile."""
    with (connetti or _connetti)() as c:
        assicura(c)
        if chi == "web":
            ore = float(ripiego_ore if ripiego_ore is not None else (os.environ.get("LAVORI_RIPIEGO_ORE") or RIPIEGO_ORE))
            ore_l = (float(ripiego_ore_lunghi) if ripiego_ore_lunghi is not None else
                     max(ore, float(os.environ.get("LAVORI_RIPIEGO_ORE_LUNGHI") or RIPIEGO_ORE_LUNGHI)))
            righe = c.execute(
                "SELECT valore FROM coda_lavori WHERE stato = 'web' OR (stato = 'in_coda' AND creato_at < now() - "
                "make_interval(hours => CASE WHEN lungo THEN %s ELSE %s END)) OR (stato = 'in_corso' AND preso_at < "
                "now() - interval '13 hours') ORDER BY creato_at FOR UPDATE SKIP LOCKED", (int(ore_l), int(ore))).fetchall()
        else:
            righe = c.execute(
                "SELECT valore FROM coda_lavori WHERE (stato = 'in_coda' OR (stato = 'errore' AND lungo) OR "
                "(stato = 'in_corso' AND preso_at < now() - interval '13 hours')) AND (%s::boolean IS NULL OR lungo = %s::boolean) ORDER BY creato_at "
                "FOR UPDATE SKIP LOCKED", (lunghi, lunghi)).fetchall()
        vals = [r["valore"] for r in righe]
        if vals:
            c.execute("UPDATE coda_lavori SET stato = 'in_corso', preso_at = now(), chi = %s WHERE valore = ANY(%s)",
                      (chi, vals))
        c.commit()
    return vals


def segna(v: str, stato: str, nota: str = "", connetti=None) -> None:
    with (connetti or _connetti)() as c:
        c.execute("UPDATE coda_lavori SET stato = %s, finito_at = CASE WHEN %s IN ('fatto', 'errore') THEN now() "
                  "ELSE finito_at END, nota = %s WHERE valore = %s", (stato, stato, nota[:300], v))
        c.commit()


def rimetti_in_coda(v: str, nota: str = "", connetti=None) -> None:
    """29/11: una voce lunga partita nel sito e non finita (tempo finito, errore) torna in coda per il ripiego (sito
    appena la memoria lo permette, oppure il cron), anche se la riga c'era già come 'fatto'/'errore'/'web'. Una riga
    'in_corso' (la sta facendo qualcun altro) non si tocca."""
    with (connetti or _connetti)() as c:
        assicura(c)
        c.execute("INSERT INTO coda_lavori (valore, lungo, nota) VALUES (%s, %s, %s) ON CONFLICT (valore) DO UPDATE "
                  "SET stato = 'in_coda', creato_at = now(), nota = EXCLUDED.nota "
                  "WHERE coda_lavori.stato IN ('fatto', 'errore', 'web')", (v, lungo(v), nota[:300]))
        c.commit()


def chiudi_fatta(v: str, connetti=None) -> None:
    """29/11: una voce finita nel sito: la sua riga in coda (se c'è, e non la sta facendo nessuno) diventa 'fatto'."""
    with (connetti or _connetti)() as c:
        assicura(c)
        c.execute("UPDATE coda_lavori SET stato = 'fatto', finito_at = now(), chi = 'web', nota = 'fatta nel sito' "
                  "WHERE valore = %s AND stato IN ('in_coda', 'errore', 'web')", (v,))
        c.commit()


def dopo_nel_sito(v: str, esito) -> None:
    """Dopo una voce lunga fatta nel sito: True = fatta (riga in coda chiusa), False = non finita (torna in coda).
    None (già fatta o in corso altrove) non cambia niente. Mai un errore."""
    if not lungo(v) or esito is None:
        return
    try:
        if esito is True:
            chiudi_fatta(v)
        elif esito is False:
            rimetti_in_coda(v, "non finita nel sito: si riprende")
    except Exception as e:
        lg.warning("LAVORI %s: coda non aggiornata (%s)", v.split(":")[0][:30], type(e).__name__)


DURATE_MIN = {"perche_fuori:": 60, "prova_cieca:": 60, "cell_annunci:": 60}     # minuti previsti (senza storia); brevi 5


def durata_prevista(v: str, env: dict | None = None) -> float:
    """Minuti previsti per la voce: raccolta60 dura quanto dice R60_ORE (R60_ORE_TEL per 'tel...'), più 15 minuti di
    consegna; le altre lunghe DURATE_MIN (o LAVORO_MIN_<PREFISSO>); le brevi 5."""
    env = os.environ if env is None else env
    p = _prefisso(v)
    if not p:
        return 5.0
    nome = "LAVORO_MIN_" + p.rstrip(":").upper()
    if env.get(nome):
        try:
            return float(env[nome])
        except ValueError:
            pass
    if p == "raccolta60:":
        et = v.split(":", 1)[1]
        chiave, base = (("R60_ORE_TEL", 1.4) if et.startswith("tel") else ("R60_ORE_EMAIL", 2.0) if et.startswith("email")
                        else ("R60_ORE", 2.6))
        try:
            ore = float(env.get(chiave) or base)
        except ValueError:
            ore = base
        return ore * 60 + 15
    if p == "raccolta_numeri:":           # tetto di tempo del giro (RNUM_ORE) più la consegna
        try:
            ore = float(env.get("RNUM_ORE") or 3)
        except ValueError:
            ore = 3.0
        return ore * 60 + 15
    if p == "raccolta_contatti:":         # tetto di tempo del giro (RACC_ORE) più la consegna
        try:
            ore = float(env.get("RACC_ORE") or 2)
        except ValueError:
            ore = 2.0
        return ore * 60 + 15
    return float(DURATE_MIN.get(p, 60 if SPOSTABILI[p][0] else 5))


def esegui_in_processo(v: str, timeout_s: float) -> None:
    """La voce in un processo Python NUOVO (memoria pulita: niente accumulo con zona e Torino nel cron mercato), con un
    tempo massimo. Superato il tempo il processo si ferma (TimeoutError): la voce lunga NON risulta fatta (riga con il
    battito fermo, chiusa come interrotta) e si riprende."""
    import subprocess
    import sys
    try:
        rc = subprocess.run([sys.executable, "-m", "dealfinder.pipeline.coda_lavori", v], timeout=max(60.0, timeout_s),
                            check=False).returncode
    except subprocess.TimeoutExpired as e:
        raise TimeoutError(f"oltre {int(timeout_s // 60)} minuti") from e
    if rc != 0:                       # errore o processo ucciso (memoria): NON fatta, si riprende
        raise RuntimeError(f"codice di uscita {rc}")


def esegui_coda(lunghi: bool | None, budget_min: float = 60.0, chi: str = "cron", connetti=None, esegui_fn=None,
                separato: bool = False, paralleli: int = 1, ripiego_ore_lunghi: float | None = None, posti=None,
                memoria_alta=None) -> dict:
    """Esegue le voci in coda. Una voce parte solo se la sua durata prevista (durata_prevista) sta nel tempo che resta di
    `budget_min`; altrimenti torna 'in_coda' per il giro dopo. Nel cron, una voce a cui manca una variabile passa al
    sito ('web'). separato=True: ogni voce in un processo nuovo con tempo massimo (vedi esegui_in_processo).
    29/11: paralleli > 1 (o `posti`, il semaforo del sito) = le voci non di invio insieme, fino a quel numero (prima di
    ogni posto si aspetta finché memoria_alta() è vera); le voci di invio sempre una alla volta, nell'ordine della coda
    (pipeline/lavori_parallelo.py). paralleli=1 senza posti: una alla volta come prima."""
    if chi == "cron" and os.environ.get("LAVORI_CRON", "1") == "0":
        return {"spento": True}
    t0 = time.time()
    esito: dict = {}
    try:
        vals = prendi(chi, lunghi, connetti, ripiego_ore_lunghi=ripiego_ore_lunghi)
    except Exception as e:
        log.warning("LAVORI coda non letta: %s", type(e).__name__)
        return {"errore": type(e).__name__}
    blocco = threading.Lock()

    def una(v: str, _ora: bool = False) -> str:
        resto = budget_min - (time.time() - t0) / 60
        prevista = durata_prevista(v)
        if prevista > resto:
            segna(v, "in_coda", f"non ci sta: prevista {prevista:.0f} min, restano {max(resto, 0):.0f}", connetti)
            with blocco:
                esito[v[:60]] = "rimandato"
                esito["rimandati"] = esito.get("rimandati", 0) + 1
            return "rimandato"
        manca = mancano(v) if chi == "cron" else []
        if manca:
            segna(v, "web", "mancano nel cron: " + ",".join(manca), connetti)
            log.warning("LAVORI %s al sito: nel cron mancano %s", v[:60], ",".join(manca))
            with blocco:
                esito[v[:60]] = "web"
            return "web"
        try:
            if esegui_fn is not None:
                esegui_fn(v)
            elif separato:
                esegui_in_processo(v, resto * 60)
            else:
                if esegui(v) is False and chi == "web":
                    raise RuntimeError("non finita")
            segna(v, "fatto", chi, connetti)
            r = "fatto"
        except TimeoutError as e:
            segna(v, "in_coda", "interrotto: " + str(e)[:200], connetti)     # si riprende (non è fatta)
            r = "interrotto"
        except Exception as e:
            segna(v, "errore", type(e).__name__ + ": " + str(e)[:200], connetti)
            r = "errore"
        with blocco:
            esito[v[:60]] = r
        return r

    if vals and (paralleli > 1 or posti is not None):
        from . import lavori_parallelo as LP
        p = posti or LP.Posti(paralleli)
        LP.Piano([[v] for v in vals], una, posti=p, memoria_alta=memoria_alta, va_in_coda=None,
                 invio_lock=threading.Lock() if posti is None else LP.INVIO_SITO,
                 attesa_max_s=max(60.0, budget_min * 60)).avvia().attendi()
    else:
        for v in vals:
            una(v)
    if esito:
        log.warning("LAVORI (%s, %s) %s", chi, "lunghi" if lunghi else ("brevi" if lunghi is False else "tutti"),
                    json.dumps(esito, ensure_ascii=False)[:500])
    return esito


def _lungo(chiave: str, nome_log: str, fn) -> bool | None:
    """Voce lunga (16/11, correzione del giudice): segnata "fatta" SOLO a lavoro finito (ciclo.inizia, riga con il
    battito e lucchetto). Prima _una_volta la segnava fatta alla partenza: un processo ucciso a metà (limite di tempo,
    memoria, deploy) la perdeva per sempre. Stessa chiave di prima: una voce già fatta (riga ok) non si rifà; una
    interrotta si riprende al giro dopo (al massimo 3 tentativi). Gli INVII (Brevo) restano con _una_volta apposta:
    meglio un invio perso che una email mandata due volte."""
    from .ciclo import inizia
    lav = inizia(chiave)
    if not lav:
        lg.warning("%s %s già fatto (o in corso in un altro processo)", nome_log, chiave[:60])
        return None
    try:
        fn()
    except Exception as e:
        lav.fallito(e)
        lg.warning("%s non riuscito: %s", nome_log, str(e)[:300])
        return False
    lav.fatto()
    return True


def esegui(v: str) -> bool | None:
    """Una voce spostabile: il codice che prima era in web/app.py (brevo_liste), invariato, senza le attese di avvio.
    Ogni ramo ha la sua chiave _una_volta (una voce già fatta non si rifà) e non solleva eccezioni."""
    from ..db import connect
    if v.startswith("perche_fuori:"):     # 16/11 (cliente): quali regole tengono fuori auto buone (solo log, niente AI)
        def _perche_fuori():
            from ..pricing import perche_fuori as _pf
            _pf.lavoro(v)
        return _lungo(v, "PERCHE_FUORI", _perche_fuori)
    if v.startswith("censimento:"):       # 16/11 sera (cliente): quante auto buone di privati non valutiamo mai (solo
        # log, sola lettura, niente AI). Nel sito (SOLO_SITO), una volta per etichetta: censimento:<etichetta>
        try:
            from . import censimento as _ce
            from ..pipeline.ciclo import _una_volta
            if not _una_volta(f"censimento:{v[11:71]}"):
                lg.warning("CENSIMENTO %s già fatto (togli il valore da BREVO_IMPORT_LISTE)", v[:60])
                return
            _ce.lavoro(v)
        except Exception as e:
            lg.warning("CENSIMENTO non riuscito: %s", str(e)[:300])
        return
    if v.startswith("prova_cieca:"):      # 12/11 (cliente): prova alla cieca M / perizia AI / Autohero (solo log)
        def _prova_cieca():
            from ..ai import prova_cieca as _pc
            parti = v.split(":")
            with connect() as conn:
                _pc.esegui(conn, n=min(int(parti[1] or 30), 200),
                           giorni=min(int(parti[2]), 90) if len(parti) > 2 and parti[2] else 30,
                           ai=not (len(parti) > 3 and parti[3] == "solo_calcolo"))   # 12/11 sera margini fase 2
        return _lungo(v, "PROVA_CIECA", _prova_cieca)
    if v.startswith("mix:"):              # 5/11 (cliente): nuove + richiamo del 3/11 fino a 1.200, invio subito
        try:
            from ..marketing import brevo_liste as bl
            from ..pipeline.ciclo import _una_volta
            if _una_volta(f"brevo_mix:{v}"):
                lg.warning("BREVO_MIX %s", json.dumps(bl.mix_e_invia(int(v.split(":")[1]))))
            else:
                lg.warning("BREVO_MIX %s già fatto", v)
        except Exception as e:
            lg.warning("BREVO_MIX non riuscito: %s", str(e)[:300])
        return
    if v.startswith("togli_lista:"):      # 10/11 sera (cliente): dalla lista di domani via chi ha ricevuto le campagne indicate
        try:
            import httpx as _hx
            from ..marketing.brevo_liste import _esporta, API as _API
            from ..marketing.su_misura import _chiave
            from ..pipeline.ciclo import _una_volta
            if not _una_volta(f"togli_lista:{v}"):
                lg.warning("TOGLI_LISTA %s già fatto", v)
                return
            lista, camp = v.split(":", 1)[1].split("@", 1)
            with _hx.Client(headers={"api-key": _chiave(), "accept": "application/json"}, timeout=60) as c:
                via = set()
                for cid in camp.split(","):
                    if cid.startswith("L"):          # L82 = i contatti della lista 82 (chi ha ricevuto quella campagna)
                        off = 0
                        while True:
                            r = c.get(f"{_API}/contacts/lists/{int(cid[1:])}/contacts", params={"limit": 500, "offset": off})
                            cs = (r.json() or {}).get("contacts") or [] if r.status_code < 300 else []
                            via |= {x["email"].lower() for x in cs if x.get("email")}
                            if len(cs) < 500:
                                break
                            off += 500
                    else:
                        via |= set(_esporta(c, int(cid), "all"))
                via = sorted(via)
                tolti = 0
                for k in range(0, len(via), 150):
                    r = c.post(f"{_API}/contacts/lists/{int(lista)}/contacts/remove", json={"emails": via[k:k + 150]})
                    if r.status_code < 300:
                        tolti += len((r.json().get("contacts") or {}).get("success") or [])
                rl = c.get(f"{_API}/contacts/lists/{int(lista)}").json()
            lg.warning("TOGLI_LISTA %s", json.dumps({"da_togliere": len(via), "tolti": tolti,
                                                       "rimasti": rl.get("uniqueSubscribers")}))
        except Exception as e:
            lg.warning("TOGLI_LISTA non riuscito: %s", str(e)[:300])
        return
    if v.startswith("base_vendute:"):     # 18/11 notte (cliente: "rifare il calcolo su tutta la base: vendute e commercianti")
        from ..pricing import base_vendute as BV
        _lungo(v, "BASE_VENDUTE", lambda: lg.warning("BASE_VENDUTE %s", json.dumps(BV.lavoro(v), ensure_ascii=False, default=str)))
        return
    if v.startswith("ribassi_accesi:"):   # 19/11 10:23 (cliente: "attiva i ribassi"): come la spunta del pannello,
        # attivo=True senza scadenza con le fasce salvate (se mancano, quelle di sempre di scovo.RIBASSO_SCHEMA)
        def _accendi():
            from ..web import impostazioni as IMP
            from ..web import scovo as SC
            r = IMP.ribasso() or {}
            v2 = IMP.valida_ribasso({"attivo": True, "schema": r.get("schema") or SC.RIBASSO_SCHEMA, "fino": None})
            with connect() as conn:
                IMP.scrivi(conn, "ribasso", v2, "claude")
            lg.warning("RIBASSI_ACCESI prima=%s ora=%s fasce=%s", bool(r.get("attivo")), IMP.ribasso_acceso(v2), v2["schema"])
        return _lungo(v, "RIBASSI_ACCESI", _accendi)
    if v.startswith("ribassi_spenti:"):   # 18/11 23:04 (cliente: "disattivalo"): spegne i ribassi del prezzo mostrato
        # come la spunta "Ribassi accesi" del pannello (/gestione -> Sito): attivo=False, fasce tenute; nel sito subito
        def _spegni():
            from ..web import impostazioni as IMP
            r = IMP.ribasso() or {}
            v2 = {"attivo": False, "schema": r.get("schema") or "", "fino": None}
            with connect() as conn:
                IMP.scrivi(conn, "ribasso", v2, "claude")
            lg.warning("RIBASSI_SPENTI prima=%s ora=%s", bool(r.get("attivo")), IMP.ribasso_acceso(v2))
        return _lungo(v, "RIBASSI_SPENTI", _spegni)
    if v.startswith("rivaluta_base:"):    # 18/11 (cliente: "il sito usa SOLO il nuovo calcolo, per entrare e per uscire")
        # rivaluta col valore da vendute e commercianti (pricing/valore_base.rivaluta) tutte le auto attive delle
        # province del sito e quelle sul sito, scrive le valutazioni e pubblica le buone; le altre escono. Nel sito
        # (SOLO_SITO), una volta per etichetta (rivaluta_base:ora); nel log solo conteggi
        from ..pricing import valore_base as VB
        return _lungo(v, "RIVALUTA_BASE", lambda: VB.rivaluta(v))
    if v.startswith("rivaluta_allargata:"):   # 26/11: le auto già "dati_insufficienti" per pochi confronti non si
        # rivalutano da sole (la valutazione gira su annunci nuovi o cambiati): una tantum, a blocchi di 200 con pause
        # (pricing/stima_allargata.rivaluta), nel sito, una volta per etichetta; interrotta = si riprende da dove era
        from ..pricing import stima_allargata as SA
        return _lungo(v, "RIVALUTA_ALLARGATA", lambda: SA.rivaluta(v))
    if v.startswith("non_aperti:"):       # 25/11 (cliente): non_aperti:<campagna1>,<campagna2>:<nome lista>. Lista Brevo
        # di chi non ha aperto, per il rinvio (non crea campagne, non invia). Nel sito (SOLO_SITO), appena dopo il
        # deploy. _lungo: una volta per etichetta, fatta solo a lavoro finito (aggiungere a una lista è ripetibile);
        # se un'esportazione non riesce resta da fare e si riprova al prossimo avvio (al massimo 3 tentativi)
        def _non_aperti():
            from ..marketing import non_aperti as NA
            NA.lavoro(v)
        return _lungo(f"non_aperti:{v.split(':', 1)[1][:100]}", "NON_APERTI", _non_aperti)
    if v.startswith("esporta_raccolta:"):  # 25/11 (cliente): esporta_raccolta:<etichetta>. I cellulari RACC_CELL (entro
        # 50 km, senza esclusi) nella lista Brevo "Skovo raccolta cellulari <etichetta>". Non invia niente. Nel sito
        # (SOLO_SITO), appena dopo il deploy; _lungo: una volta per etichetta, fatta solo a lavoro finito (ripetibile)
        def _esporta_raccolta():
            from ..marketing import esporta_raccolta as ER
            ER.lavoro(v)
        return _lungo(f"esporta_raccolta:{v.split(':', 1)[1][:40]}", "ESPORTA_RACCOLTA", _esporta_raccolta)
    if v.startswith("conteggio_numeri:"):  # 29/11 (cliente: "abbiamo pochissimi cellulari?"): conteggio_numeri:<etichetta>
        # [:brevo]. Tutti i numeri di commercianti di tutte le fonti del database, per distanza da Sesto San Giovanni;
        # nel log UNA riga CONTEGGIO_NUMERI di soli conteggi. Con ":brevo" i cellulari entro 50 km in una lista Brevo
        # nuova (non invia niente). Nel sito (SOLO_SITO); _lungo: una volta per voce, fatta solo a lavoro finito
        def _conteggio_numeri():
            from ..marketing import conteggio_numeri as CN
            CN.lavoro(v)
        return _lungo(f"conteggio_numeri:{v.split(':', 1)[1][:50]}", "CONTEGGIO_NUMERI", _conteggio_numeri)
    if v.startswith("interessati_email:"):    # 30/11 17:40 (cliente: "trovami questi numeri"): per email a info@
        def _interessati():
            from ..marketing import interessati_email as IE
            IE.lavoro(v)
        return _lungo(f"interessati_email:{v.split(':', 1)[1][:40]}", "INTERESSATI_EMAIL", _interessati)
    if v.startswith("email_zona:"):        # 30/11 (cliente: "niente Roma, metti le email dentro Brevo"): le email dei
        # saloni entro 50 km da Sesto (copie R60 in Brevo) in una lista nuova "Skovo email entro 50 km <et>"; non invia
        def _email_zona():
            from ..marketing import email_zona as EZ
            EZ.lavoro(v)
        return _lungo(f"email_zona:{v.split(':', 1)[1][:40]}", "EMAIL_ZONA", _email_zona)
    if v.startswith("lettura_completa:"):  # 25/11 (cliente): un ciclo della lettura completa della zona, subito, una
        # volta per etichetta (lettura_completa:ora). A pezzi, con pause e arresto al primo blocco; solo conteggi nei log
        def _lettura():
            from . import lettura_completa as LC
            lg.warning("LETTURA_COMPLETA_LAVORO %s", json.dumps(LC.lavoro(v)))
        return _lungo(v, "LETTURA_COMPLETA", _lettura)
    if v.startswith("lettura_zona:"):     # 27/11 (cliente: "molte più auto di Ferrara entro stasera"): lettura completa
        def _lettura_zona():               # e mirata di una zona fuori dalla lettura completa; nessuna regola cambia
            from . import lettura_completa as LC
            lg.warning("LETTURA_ZONA %s", json.dumps(LC.lavoro_zona(v)))
        return _lungo(v, "LETTURA_ZONA", _lettura_zona)
    if v.startswith("lettura_200km:"):    # 28/11 (cliente: "da AutoScout ti autorizzo a mettere un raggio di 200 km e
        def _lettura_200km():              # leggete tutto"): tutta AutoScout24 (privati) entro 200 km, subito
            from . import lettura_completa as LC
            lg.warning("LETTURA_200KM %s", json.dumps(LC.lavoro_200km(v)))
        return _lungo(v, "LETTURA_200KM", _lettura_200km)
    if v.startswith("lettura_subito_200km:"):   # 28/11 (cliente, "ti autorizzo con il sì"): Subito (privati) nelle
        def _lettura_subito_200km():             # province entro 200 km, subito (lettura_completa.lavoro_subito_200km)
            from . import lettura_completa as LC
            lg.warning("LETTURA_SUBITO_200KM %s", json.dumps(LC.lavoro_subito_200km(v), ensure_ascii=False))
        return _lungo(v, "LETTURA_SUBITO_200KM", _lettura_subito_200km)
    if v.startswith("rivaluta_200km:"):   # 28/11 (cliente: "far arrivare alla valutazione e al sito le auto già lette
        # delle province lontane", senza cambiare regole di margine): pricing/rivaluta_200km, log RIVALUTA_200KM;
        # fermata per tempo = eccezione: _lungo la riprende al prossimo avvio dalla provincia dopo
        from ..pricing import rivaluta_200km as R2
        return _lungo(v, "RIVALUTA_200KM", lambda: R2.lavoro(v))
    if v.startswith("conta_mercato:"):    # 18/11 notte (cliente: "oltre 60.000 annunci nei 150 km")
        from . import conta_mercato as CM
        _lungo(v, "CONTA_MERCATO", lambda: lg.warning("CONTA_MERCATO %s", json.dumps(CM.lavoro(v), ensure_ascii=False)))
        return
    if v.startswith("giro1711:"):         # 17/11 sera (cliente: "caricali tu tramite API"); la chiave mai nei log
        try:
            from ..marketing import giro_1711 as G
            from ..pipeline.ciclo import _una_volta
            if not _una_volta("giro1711:" + hashlib.sha256(v.encode()).hexdigest()[:16]):
                lg.warning("GIRO1711 già fatto")
                return
            lg.warning("GIRO1711 %s", json.dumps(G.lavoro(v.split(":", 1)[1].strip())))
        except Exception as e:
            lg.warning("GIRO1711 non riuscito: %s", type(e).__name__)
        return
    if v.startswith("giro_lotto:"):       # 16/11 (cliente): chi ha ricevuto la base esce da Brevo, entrano gli altri
        # (il resto: chi non l'ha ricevuta) dell'archivio con la stessa email programmata (marketing/giro_lotto.py)
        try:
            from ..marketing import giro_lotto as GL
            from ..pipeline.ciclo import _una_volta
            if not _una_volta(f"giro_lotto:{v[11:91]}"):
                lg.warning("GIRO_LOTTO %s già fatto (togli il valore da BREVO_IMPORT_LISTE)", v[:40])
                return
            lg.warning("GIRO_LOTTO %s", json.dumps(GL.lavoro(v)))
        except Exception as e:
            lg.warning("GIRO_LOTTO non riuscito: %s", type(e).__name__)
        return
    if v.startswith("raccolta60:"):        # 16/11 sera (cliente): TUTTI i commercianti entro 60 km, AS24 + Subito
        def _r60():
            from ..pipeline import raccolta60 as R60
            R60.lavoro(re.sub(r"[^A-Za-z0-9-]", "", v.split(":", 1)[1])[:20] or "1611")
        return _lungo(f"raccolta60:{v[:60]}", "R60", _r60)
    if v.startswith("raccolta_numeri:"):   # 18/11 (cliente, OK): NUOVI numeri di autosaloni entro 60 km (vetrine Subito +
        # Pagine Gialle). Fatta solo a lavoro finito; a tempo finito si rimanda e la notte dopo riprende dai passi fatti
        from . import raccolta_numeri as RN
        return RN.esegui_voce(v)
    if v.startswith("cell_annunci:"):      # 29/11 (cliente): cellulari dei commercianti dal testo degli annunci di
        # listings (a blocchi, nessuna rete); fatta solo a lavoro finito (righe CELL_ANN in lead_consegne)
        etichetta = re.sub(r"[^A-Za-z0-9-]", "", v.split(":", 1)[1])[:20] or "2911"

        def _cell_annunci():
            from . import cell_annunci as CA
            CA.lavoro(etichetta)
        return _lungo(f"cell_annunci:{etichetta}", "CELL_ANNUNCI", _cell_annunci)
    if v.startswith("brevo_programma:"):   # 9/12 (cliente: "programma per domani alle 9", bozze create da Claude)
        # brevo_programma:<AAAAMMGGTHHMM>:<id>=<lista>.<lista>~<esclusa>.<esclusa>;<id>=...  (ora di Roma)
        try:
            import httpx
            from datetime import datetime
            from zoneinfo import ZoneInfo
            from .ciclo import _una_volta
            _, quando, piano = v.split(":", 2)
            if not _una_volta(f"brevo_programma:{quando}:{piano}"[:200]):
                lg.warning("BREVO_PROGRAMMA già fatto")
                return
            ora = datetime.strptime(quando, "%Y%m%dT%H%M").replace(tzinfo=ZoneInfo("Europe/Rome"))
            key = (os.environ.get("BREVO_API_KEY") or "").strip().strip('"').strip("'")
            esito = {}
            for parte in [x for x in piano.split(";") if x.strip()]:
                cid, _, liste = parte.partition("=")
                inc, _, esc = liste.partition("~")
                rec = {"listIds": [int(x) for x in inc.split(".") if x.strip()]}
                if esc.strip():
                    rec["exclusionListIds"] = [int(x) for x in esc.split(".") if x.strip()]
                c = httpx.get(f"https://api.brevo.com/v3/emailCampaigns/{int(cid)}", headers={"api-key": key}, timeout=30)
                stato = (c.json() or {}).get("status") if c.status_code == 200 else f"http:{c.status_code}"
                if stato != "draft":                      # mai toccare una campagna già programmata o inviata
                    esito[cid] = f"saltata:{stato}"
                    continue
                r = httpx.put(f"https://api.brevo.com/v3/emailCampaigns/{int(cid)}", headers={"api-key": key},
                              json={"recipients": rec, "scheduledAt": ora.isoformat()}, timeout=30)
                esito[cid] = r.status_code if r.status_code < 300 else f"{r.status_code}:{r.text[:120]}"
            lg.warning("BREVO_PROGRAMMA %s %s", ora.isoformat(), esito)
        except Exception as e:
            lg.warning("BREVO_PROGRAMMA non riuscito: %s", str(e)[:300])
        return
    if v.startswith("osm:"):               # 8/12 (cliente: "più numeri, gratis"): osm:<etichetta>
        try:
            from .ciclo import _una_volta
            from . import osm_saloni as OS
            et = re.sub(r"[^A-Za-z0-9-]", "", v.split(":", 1)[1])[:20] or "osm"
            if not _una_volta(f"osm:{et}"):
                lg.warning("OSM %s già fatta", et)
                return
            OS.esegui(et)
        except Exception as e:
            lg.warning("OSM non riuscita: %s", str(e)[:300])
        return
    if v.startswith("copia_brevo:"):       # 8/12: copia_brevo:<etichetta>[:TIPO1,TIPO2][:ore] -> modelli Brevo non attivi
        try:
            from .ciclo import _una_volta
            from .raccolta60 import _brevo_copie
            from ..db import connect
            parti = v.split(":")
            et = re.sub(r"[^A-Za-z0-9-]", "", parti[1] if len(parti) > 1 else "")[:20] or "copia"
            tipi = [t for t in re.split(r"[,+]", parti[2] if len(parti) > 2 else "CELL_ANN,RACC_CELL,OSM") if t]
            ore = int(parti[3]) if len(parti) > 3 and parti[3].isdigit() else 36
            if not _una_volta(f"copia_brevo:{et}"):
                lg.warning("COPIA_BREVO %s già fatta", et)
                return
            esito = {}
            with connect() as conn:
                for t in tipi:
                    righe = [r["dati"] if isinstance(r["dati"], dict) else json.loads(r["dati"]) for r in conn.execute(
                        "SELECT dati FROM lead_consegne WHERE tipo=%s AND at > now() - make_interval(hours => %s) "
                        "ORDER BY id", (t, ore)).fetchall()]
                    esito[t] = [len(righe), _brevo_copie(righe, f"COPIA-{t}-{et}") if righe else 0]
            lg.warning("COPIA_BREVO_FINE %s", esito)
        except Exception as e:
            lg.warning("COPIA_BREVO non riuscita: %s", str(e)[:300])
        return
    if v.startswith("raccolta_contatti:"):  # 25/11 (cliente): email e cellulari dai siti dei saloni; a tempo finito si
        # rimanda e la notte dopo riprende dai siti non ancora letti
        from . import raccolta_contatti as RC
        return RC.esegui_voce(v)
    if v.startswith(("fuori84:", "liberoms:", "mattina:")):  # 16/11 (cliente): nuovi dal database, mai chi era nella lista 84
        try:
            from ..marketing import su_misura as SM
            from ..pipeline.ciclo import _una_volta
            if not _una_volta(f"fuori84:{v[:60]}"):
                lg.warning("FUORI84 %s già fatto", v[:60])
                return
            corpo, _, pref = v.split(":", 1)[1].replace("#", "~").partition("~")
            n, _, quando = corpo.partition("@")
            lg.warning("FUORI84 %s", json.dumps(SM.carica_fuori84(
                totale=int(n or 1495), quando=quando or "subito",
                oggi_pref={x for x in pref.split(",") if len(x) == 16}, solo_libero_ms=v.startswith("liberoms:"),
                mattina=v.startswith("mattina:"))))
        except Exception as e:
            lg.warning("FUORI84 non riuscito: %s", str(e)[:300])
        return
    if v.startswith(("fermi:", "fermi2:")):  # 12/11 sera (cliente): i contatti fermi nel database, non quelli di oggi
        try:
            from ..marketing import su_misura as SM
            from ..pipeline.ciclo import _una_volta
            if not _una_volta(f"fermi:{v[:80]}"):
                lg.warning("FERMI %s già fatto", v)
                return
            corpo, _, pref = v.split(":", 1)[1].replace("#", "~").partition("~")  # dopo '~': impronte di oggi (Render toglie da '#')
            n, quando = corpo.split("@", 1)
            pref = {x for x in pref.split(",") if len(x) == 16}
            lg.warning("FERMI %s", json.dumps(SM.ripesca_fermi(totale=int(n or 1400), quando=quando,
                                                               oggi_pref=pref)))
        except Exception as e:
            lg.warning("FERMI non riuscito: %s", str(e)[:300])
        return
    if v.startswith("conta_email:"):      # 8/11 (cliente): quante email abbiamo e quante si possono usare (solo numeri)
        try:
            from ..marketing import brevo_liste as bl
            lg.warning("CONTA_EMAIL %s", json.dumps(bl.conteggio_email()))
        except Exception as e:
            lg.warning("CONTA_EMAIL non riuscito: %s", str(e)[:300])
        return
    if v.startswith("carica_tutti:"):     # 24/11 (cliente): tutte le email dei commercianti nella lista nuova "Skovo
        # tutti 24-11" (tetto dei contatti: 500.000, il limite del piano). Non invia niente. Solo conteggi.
        # _lungo: fatta solo a lavoro finito (l'import è ripetibile senza doppioni), al massimo 3 tentativi
        def _carica_tutti():
            from ..marketing import brevo_liste as bl
            esito = bl.carica_tutti()
            lg.warning("CARICA_TUTTI %s", json.dumps(esito))
            perche = bl.incompleto(esito)  # fermo, fonte non letta, blocchi rifiutati, import fallito o non finito
            if perche:
                raise RuntimeError("caricamento incompleto: " + perche)
        return _lungo(f"carica_tutti:{v.split(':', 1)[1][:80]}", "CARICA_TUTTI", _carica_tutti)
    if v.startswith("pulita:"):           # 8/11 (cliente): lista di chi apre, pulita, per il nuovo mittente (non invia)
        try:
            from ..marketing import brevo_liste as bl
            from ..pipeline.ciclo import _una_volta
            if _una_volta(f"brevo_pulita:{v}"):
                lg.warning("BREVO_PULITA %s", json.dumps(bl.lista_pulita(totale=int(v.split(":")[1] or 400))))
            else:
                lg.warning("BREVO_PULITA %s già fatto", v)
        except Exception as e:
            lg.warning("BREVO_PULITA non riuscito: %s", str(e)[:300])
        return
    if v.startswith("cliccati:"):         # 9/11 (cliente): chi ha cliccato le email, elenco per email a info@
        try:
            from ..marketing import brevo_liste as bl
            from ..pipeline.ciclo import _una_volta
            if _una_volta(f"brevo_cliccati:{v}"):
                ids = [int(x) for x in v.split(":")[1].split(",") if x.strip()]
                lg.warning("BREVO_CLICCATI %s", json.dumps(bl.cliccati(ids)))
            else:
                lg.warning("BREVO_CLICCATI %s già fatto", v)
        except Exception as e:
            lg.warning("BREVO_CLICCATI non riuscito: %s", str(e)[:300])
        return
    if v.startswith("aperture:"):         # 4/11 sera (cliente): chi ha aperto la campagna, da chiamare
        try:
            from ..marketing import brevo_liste as bl
            from ..pipeline.ciclo import _una_volta
            if _una_volta(f"brevo_aperture:{v}"):
                r = bl.aperture(int(v.split(":")[1]))
                hs = r.pop("h", [])
                lg.warning("BREVO_APERTURE %s", json.dumps(r))
                for i in range(0, len(hs), 100):
                    lg.warning("BREVO_APERTURE_H %d %s", i, " ".join(hs[i:i + 100]))
            else:
                lg.warning("BREVO_APERTURE %s già fatto", v)
        except Exception as e:
            lg.warning("BREVO_APERTURE non riuscito: %s", str(e)[:300])
        return
    if v.startswith("clienti_tel:"):      # 19/11 16:31 (cliente): nome e telefono dei soli clienti paganti, una volta
        try:
            from ..pipeline.ciclo import _una_volta
            if not _una_volta("clienti_tel:" + v.split(":", 1)[1]):
                lg.warning("CLIENTI_TEL già fatto")
                return
            with connect() as conn:
                righe = conn.execute("""SELECT d.id, d.name, d.company, d.phone FROM dealers d
                    WHERE d.abbonamento_stato IN ('active','trialing') OR d.stripe_customer IS NOT NULL
                    ORDER BY d.id""").fetchall()
            lg.warning("CLIENTI_TEL %s", json.dumps([dict(r) for r in righe], ensure_ascii=False, default=str))
        except Exception as e:
            lg.warning("CLIENTI_TEL non riuscito: %s", str(e)[:300])
        return
    if v.startswith("utenti:"):           # 6/11 sera (cliente): quanto usano il sito i commercianti registrati (niente email nei log)
        try:
            from ..pipeline.ciclo import _una_volta
            if not _una_volta("utenti:" + v.split(":", 1)[1]):
                lg.warning("UTENTI già fatto")
                return
            with connect() as conn:
                righe = conn.execute("""
                    SELECT d.id, d.name, d.created_at::date AS dal, d.active, d.disattivato_da_admin AS spento,
                           d.abbonamento_stato AS stato, d.abbonamento_fino::date AS fino, d.accesso_fino::date AS accesso,
                           d.richiede_abbonamento AS richiede, d.stripe_customer IS NOT NULL AS stripe,
                           (SELECT a.piano FROM abbonamenti a WHERE a.dealer_id=d.id ORDER BY a.aggiornato_at DESC LIMIT 1) AS piano,
                           (SELECT a.stato FROM abbonamenti a WHERE a.dealer_id=d.id ORDER BY a.aggiornato_at DESC LIMIT 1) AS stato_stripe,
                           (SELECT count(*) FROM dealer_sessions s WHERE s.dealer_id=d.id) AS sessioni,
                           (SELECT max(s.last_seen_at)::timestamp(0) FROM dealer_sessions s WHERE s.dealer_id=d.id) AS ultimo,
                           (SELECT count(DISTINCT s.last_seen_at::date) FROM dealer_sessions s WHERE s.dealer_id=d.id
                              AND s.last_seen_at > now()-interval '30 days') AS giorni30,
                           (SELECT count(*) FROM listing_opens o WHERE o.dealer_id=d.id) AS aperture,
                           (SELECT count(*) FROM listing_opens o WHERE o.dealer_id=d.id AND o.first_opened_at > now()-interval '7 days') AS aperture7,
                           (SELECT count(*) FROM listing_opens o WHERE o.dealer_id=d.id AND o.first_opened_at > now()-interval '30 days') AS aperture30,
                           (SELECT max(o.first_opened_at)::timestamp(0) FROM listing_opens o WHERE o.dealer_id=d.id) AS ultima_apertura,
                           (SELECT count(*) FROM appuntamenti p WHERE p.dealer_id=d.id) AS appuntamenti,
                           (SELECT json_object_agg(status, n) FROM (SELECT status, count(*) n FROM dealer_feedback f
                              WHERE f.dealer_id=d.id GROUP BY status) x) AS esiti
                    FROM dealers d ORDER BY d.id""").fetchall()
            for i in range(0, len(righe), 10):
                lg.warning("UTENTI_RIGHE %d %s", i, json.dumps([dict(r) for r in righe[i:i + 10]], ensure_ascii=False, default=str))
            lg.warning("UTENTI_FINE %d", len(righe))
        except Exception as e:
            lg.warning("UTENTI non riuscito: %s", str(e)[:300])
        return
    if v.startswith("rimetti:"):          # 4/11 notte (cliente): "rimetti:<id campagna>" una volta sola
        try:
            from ..marketing import brevo_liste as bl
            from ..pipeline.ciclo import _una_volta
            if _una_volta(f"brevo_rimetti:{v}"):
                lg.warning("BREVO_RIMETTI %s", json.dumps(bl.rimetti_e_invia(int(v.split(":")[1]))))
            else:
                lg.warning("BREVO_RIMETTI %s già fatto", v)
        except Exception as e:
            lg.warning("BREVO_RIMETTI non riuscito: %s", str(e)[:300])
        return
    lg.warning("LAVORI %s: voce non conosciuta", v[:60])


if __name__ == "__main__":
    # processo separato per una voce (esegui_in_processo): python -m dealfinder.pipeline.coda_lavori "<voce>"
    import sys
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    if len(sys.argv) > 1 and os.environ.get("DATABASE_URL"):
        # codice di uscita 1 se la voce lunga non è riuscita: chi l'ha lanciata la rimette da fare
        sys.exit(1 if esegui(sys.argv[1]) is False else 0)
