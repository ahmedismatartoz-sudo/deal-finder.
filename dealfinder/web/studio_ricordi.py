"""Skovo Studio: la memoria che Jarvis impara parlando (20/12).

Dopo ogni scambio titolare <-> Jarvis, SOLO se la frase sembra contenere qualcosa da ricordare (merita(): nomi,
promesse con un giorno, gusti, decisioni, clienti), una chiamata al modello veloce tira fuori al massimo 3 fatti
durevoli: clienti e le loro auto, preferenze del titolare, decisioni, promesse («lo richiamo lunedì»). Finiscono in
studio_ricordi (migrazione 110), al massimo RICORDI_MAX per salone: quando si supera, si buttano quelli usati meno di
recente. Mai pagamenti, carte, IBAN, password, codici o salute (sensibile()).

Prima di rispondere, contesto() mette nel prompt le poche cose pertinenti alla frase («COSE CHE RICORDI»): parole in
comune con soggetto/testo (ILIKE, niente database vettoriali) + le promesse degli ultimi giorni. Si dimentica con
«dimentica ...» (studio_dati.dimentica_fatto passa anche di qui) e si vede con «cosa sai di me».

I fatti che il titolare chiede ESPLICITAMENTE di ricordare restano in studio_memoria (ricorda_fatto), come prima.
"""
from __future__ import annotations

import logging
import os
import re
import threading

from . import studio_dati as D

log = logging.getLogger("studio")

RICORDI_MAX = 500              # per salone; oltre, via i meno usati di recente
PER_TURNO_MAX = 3              # fatti estratti al massimo da uno scambio
NEL_PROMPT = 6                 # ricordi pertinenti messi nel prompt
PROMESSE_GIORNI = 10           # le promesse recenti tornano sempre nel prompt
TESTO_MAX = 300
TIPI = ("cliente", "preferenza", "decisione", "promessa", "fatto")

# per i test: ESTRAI(domanda, risposta, oggi) -> [{"tipo","soggetto","testo"}] al posto del modello; SINCRONO = niente thread
ESTRAI = None
SINCRONO = False
CONNETTI = None


def attiva() -> bool:
    """STUDIO_MEMORIA=off spegne l'estrazione automatica (il richiamo nel prompt di quanto già ricordato resta)."""
    return (os.environ.get("STUDIO_MEMORIA") or "on").strip().lower() not in ("0", "off", "no", "false")


# ------------------------------------------------------------------ cosa non si ricorda mai
_SENSIBILE_RE = re.compile(
    r"\b(iban|carta di credito|carta di debito|bancomat|cvv|cvc|pin|password|passw\w*|parola d'ordine|credenziali|"
    r"codice (?:di accesso|segreto|otp|fiscale)|otp|login|conto corrente|numero di conto|coordinate bancarie|"
    r"malat\w*|ospedal\w*|ricover\w*|diagnos\w*|terapi\w*|chemio\w*|tumor\w*|cancro|salute|gravidanz\w*|incint\w*|"
    r"invalidit\w*|disabil\w*|handicap|depress\w*|psicolog\w*|psichiatr\w*|farmac\w*|medicin\w*|operat[oa] (?:al|alla|di))\b",
    re.I)


def sensibile(t) -> bool:
    t = str(t or "")
    if not t.strip():
        return False
    try:
        from . import studio_browser as B
        if B.testo_sensibile(t):
            return True
    except Exception:
        pass
    return bool(_SENSIBILE_RE.search(D._senza_accenti(t.lower())))


# ------------------------------------------------------------------ quando vale la pena chiedere al modello
_MERITA_RE = re.compile(
    r"\b(richiam\w*|ricontatt\w*|lo chiamo|la chiamo|li chiamo|gli scrivo|le scrivo|ci sentiamo|ripass\w*|"
    r"luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato|domenica|settimana prossima|entro il|"
    r"preferisc\w*|mi piac\w*|non mi piac\w*|odio|d'ora in poi|da adesso in poi|di solito|non voglio pi[uù]|"
    r"abbiamo deciso|ho deciso|decidiamo|facciamo che|teniamo|non vendo|non compro|ricordati|tieni a mente|"
    r"client[ei]|signor\w*|sig\.|sta cercando|vuole (?:una|un|la|il)|interessat\w*|permuta|ha comprato|ha preso|"
    r"gli ho promesso|le ho promesso|ho promesso|promess\w*|mio fornitore|il fornitore)\b", re.I)
_NOME_RE = re.compile(r"(?<![.!?]\s)(?<!^)\b[A-ZÀ-Ý][a-zà-ÿ']{2,}\b")
_NON_NOMI = {"Jarvis", "Skovo", "Studio", "Ok", "Grazie", "Ciao", "Si", "Sì", "No", "Fatto", "Allora", "Poi", "Instagram",
             "WhatsApp", "Facebook", "Google", "Subito", "AutoScout"}


def merita(domanda: str) -> bool:
    """Filtro economico: la frase del titolare probabilmente contiene un fatto durevole (nomi, promesse, gusti...)."""
    t = re.sub(r"\s+", " ", str(domanda or "")).strip()
    if len(t) < 15:
        return False
    if _MERITA_RE.search(t):
        return True
    return any(m.group(0) not in _NON_NOMI for m in _NOME_RE.finditer(t))


# ------------------------------------------------------------------ estrazione col modello veloce
SYSTEM = """Sei la memoria di Jarvis, l'assistente di un salone di auto usate. Ti do UNO scambio tra il titolare e
Jarvis. Tira fuori SOLO i fatti che servirà ricordare tra giorni o settimane:
- cliente: un cliente e la sua auto o cosa cerca ("Rossi ha una Panda del 2015 e cerca un SUV ibrido");
- preferenza: come lavora o cosa gli piace il titolare ("non compra auto con più di 150.000 km");
- decisione: una scelta presa ("la Golf nera non scende sotto 15.000 €");
- promessa: una cosa promessa con quando, con la DATA vera ("richiamare Bianchi lunedì 22/12").
NON estrarre: comandi del momento ("cercami una Golf"), domande, cose che il gestionale sa già (stock, agenda,
prezzi esposti), saluti. MAI pagamenti, carte, IBAN, conti, password, codici, salute.
Ogni testo: una frase corta in terza persona, in italiano. Al massimo 3. Oggi è __OGGI__.
Rispondi SOLO con JSON: {"ricordi": [{"tipo": "cliente|preferenza|decisione|promessa", "soggetto": "di chi o di cosa",
"testo": "..."}]} oppure {"ricordi": []}."""


def estrai(conn, domanda: str, risposta: str) -> list[dict]:
    adesso = D.ora()
    oggi = f"{D.GIORNI_SETTIMANA[adesso.weekday()]} {adesso:%d/%m/%Y}"
    if ESTRAI:
        out = ESTRAI(domanda, risposta, oggi)
    else:
        from ..ai import client as ai
        if not ai.available() or ai.budget_finito(conn):
            return []
        modello = os.environ.get("STUDIO_MEMORIA_MODEL") or ai.MODEL_FAST
        testo = f"TITOLARE: {str(domanda)[:1500]}\nJARVIS: {str(risposta or '')[:800]}"
        r = ai.ask_json("studio_memoria", modello, SYSTEM.replace("__OGGI__", oggi), [{"type": "text", "text": testo}],
                        max_tokens=500, usage_sink=ai.db_usage_sink(conn))
        out = (r.data or {}).get("ricordi") if isinstance(r.data, dict) else r.data
    return [x for x in (out or []) if isinstance(x, dict)][:PER_TURNO_MAX]


def _pulito(t, n) -> str:
    return re.sub(r"\s+", " ", str(t or "")).strip()[:n]


def salva(conn, did: int, ricordi: list[dict]) -> list[dict]:
    """Salva i ricordi (filtrati: niente dati sensibili, niente doppioni: un ricordo uguale si rinfresca) e tiene al
    massimo RICORDI_MAX righe per salone. Ritorna quelli salvati."""
    salvati = []
    for x in ricordi or []:
        testo, sog = _pulito(x.get("testo"), TESTO_MAX), _pulito(x.get("soggetto"), 80) or None
        tipo = str(x.get("tipo") or "fatto").strip().lower()
        tipo = tipo if tipo in TIPI else "fatto"
        if len(testo) < 6 or sensibile(testo) or sensibile(sog):
            continue
        gia = conn.execute("SELECT id FROM studio_ricordi WHERE dealer_id=%s AND lower(testo)=lower(%s)", (did, testo)).fetchone()
        if gia:
            conn.execute("UPDATE studio_ricordi SET ultima_volta=now() WHERE id=%s AND dealer_id=%s", (gia["id"], did))
        else:
            conn.execute("INSERT INTO studio_ricordi (dealer_id, tipo, testo, soggetto) VALUES (%s, %s, %s, %s)",
                         (did, tipo, testo, sog))
        salvati.append({"tipo": tipo, "soggetto": sog, "testo": testo})
    if salvati:
        taglia(conn, did)
        conn.commit()
    return salvati


def taglia(conn, did: int, massimo: int = RICORDI_MAX) -> None:
    """Oltre `massimo` ricordi per salone: via quelli usati (o detti) meno di recente, e a parità i meno usati."""
    conn.execute("DELETE FROM studio_ricordi WHERE dealer_id=%s AND id IN (SELECT id FROM studio_ricordi WHERE dealer_id=%s "
                 "ORDER BY ultima_volta DESC, usi DESC, id DESC OFFSET %s)", (did, did, int(massimo)))


def impara(conn, did: int, domanda: str, risposta: str) -> list[dict]:
    """Uno scambio -> i fatti da ricordare, salvati. Mai un'eccezione verso chi chiama."""
    try:
        if not attiva() or not merita(domanda):
            return []
        return salva(conn, did, estrai(conn, domanda, risposta))
    except Exception as e:
        try:
            conn.rollback()
        except Exception:
            pass
        log.info("STUDIO memoria non imparata: %s %s", type(e).__name__, str(e)[:120])
        return []


def _conn():
    if CONNETTI:
        return CONNETTI()
    from .studio_posta import _app
    return _app().connect()


def dopo_turno(conn, did: int, domanda: str, risposta: str) -> None:
    """Dopo ogni frase del titolare a Jarvis (studio_cervello): segna la visita per il diario e, se la frase lo merita,
    impara in sottofondo (la risposta al titolare non aspetta il modello)."""
    from . import studio_diario as DI
    DI.visto(conn, did)
    if not attiva() or not merita(domanda):
        return
    if ESTRAI:
        impara(conn, did, domanda, risposta)
        return
    if os.environ.get("PYTEST_CURRENT_TEST"):              # nei test il modello è a copione: niente chiamate in più
        return
    from ..ai import client as ai
    if not ai.available():
        return
    if SINCRONO:
        impara(conn, did, domanda, risposta)
        return

    def giro():
        try:
            with _conn() as c:
                impara(c, did, domanda, risposta)
        except Exception as e:
            log.info("STUDIO memoria in sottofondo: %s", type(e).__name__)
    threading.Thread(target=giro, daemon=True, name=f"memoria-{did}").start()


# ------------------------------------------------------------------ richiamo nel prompt
_VUOTE = D._PAROLE_VUOTE | {"cosa", "fammi", "dimmi", "vorrei", "voglio", "puoi", "fare", "fatto", "allora", "adesso",
                            "oggi", "domani", "questo", "questa", "quanto", "quanti", "ciao", "grazie", "jarvis", "molto",
                            "anche", "ancora", "sempre", "dove", "qual", "quale", "hanno", "aveva", "avere", "essere"}


def _parole(frase: str) -> list[str]:
    out = []
    for w in D._parole(frase):
        if len(w) < 4 or w in _VUOTE or w.isdigit():
            continue
        w = w[:-1] if len(w) > 5 else w                       # plurali e singolari: 'clienti'/'cliente' -> 'client'
        if w not in out:
            out.append(w)
    return out[:12]


def pertinenti(conn, did: int, frase: str, quanti: int = NEL_PROMPT, segna: bool = True) -> list[dict]:
    """I ricordi da richiamare per questa frase: quelli con parole in comune (prima il soggetto, poi i più recenti) e
    le promesse degli ultimi PROMESSE_GIORNI giorni. Quelli scelti si segnano come usati."""
    parole = _parole(frase)
    modelli = [f"%{w}%" for w in parole] or ["%"]
    # una query sola: quelli con parole in comune e le promesse recenti (il turno di Jarvis conta le sue query)
    righe = conn.execute(
        "SELECT id, tipo, testo, soggetto, (tipo='promessa' AND creato > now() - make_interval(days => %s)) AS recente "
        "FROM studio_ricordi WHERE dealer_id=%s AND ((%s AND (coalesce(soggetto, '') ILIKE ANY(%s::text[]) "
        "OR testo ILIKE ANY(%s::text[]))) OR (tipo='promessa' AND creato > now() - make_interval(days => %s))) "
        "ORDER BY ultima_volta DESC LIMIT 80",
        (PROMESSE_GIORNI, did, bool(parole), modelli, modelli, PROMESSE_GIORNI)).fetchall()
    scelti: dict[int, dict] = {}
    punti = []
    for i, r in enumerate(righe):
        sog, tes = D._senza_accenti(str(r.get("soggetto") or "").lower()), D._senza_accenti(str(r["testo"]).lower())
        p = sum(2 for w in parole if w in sog) + sum(1 for w in parole if w in tes)
        if p:
            punti.append((-p, i, r))
    for _p, _i, r in sorted(punti, key=lambda t: (t[0], t[1]))[:quanti]:
        scelti[r["id"]] = r
    for r in [r for r in righe if r.get("recente")][:2]:
        scelti.setdefault(r["id"], r)
    scelti = {k: {c: v[c] for c in ("id", "tipo", "testo", "soggetto")} for k, v in scelti.items()}
    out = list(scelti.values())[:quanti + 2]
    if out and segna:
        try:
            conn.execute("UPDATE studio_ricordi SET usi=usi+1, ultima_volta=now() WHERE dealer_id=%s AND id = ANY(%s::bigint[])",
                         (did, [int(x["id"]) for x in out]))
            conn.commit()
        except Exception:
            conn.rollback()
    return out


def contesto(conn, did: int, frase: str = "") -> str:
    """Pezzo del prompt che cambia (studio_moduli CONTESTO): le cose imparate pertinenti alla frase."""
    try:
        r = pertinenti(conn, did, frase)
    except Exception:
        conn.rollback()                                        # tabella non ancora migrata: si va avanti senza
        return ""
    if not r:
        return ""
    return ("COSE CHE RICORDI (imparate parlando col titolare: usale solo se c'entrano, senza elencarle; se adesso dice "
            "una cosa diversa vale quella di adesso):\n"
            + "\n".join(f"- [{x['tipo']}] " + (f"{x['soggetto']}: " if x.get("soggetto") else "") + str(x["testo"])[:TESTO_MAX]
                        for x in r))


# ------------------------------------------------------------------ vedere e dimenticare
def elenco(conn, did: int, limite: int = 30) -> list[dict]:
    try:
        righe = conn.execute("SELECT id, tipo, testo, soggetto FROM studio_ricordi WHERE dealer_id=%s "
                             "ORDER BY ultima_volta DESC LIMIT %s", (did, int(limite))).fetchall()
        return [{"tipo": r["tipo"], "testo": r["testo"], **({"soggetto": r["soggetto"]} if r.get("soggetto") else {})}
                for r in righe]
    except Exception:
        conn.rollback()
        return []


_NON_DIMENTICA = {"dimentica", "dimenticati", "tutto", "sai", "hai", "ricordi", "imparato", "cosa", "cose", "quello", "quel"}


def dimentica(conn, did: int, testo: str) -> list[str]:
    """Cancella davvero i ricordi che contengono TUTTE le parole dette («dimentica Rossi», «dimentica la Panda di
    Rossi»). Ritorna i testi cancellati (lista vuota se nessuno, o se la tabella non c'è)."""
    try:
        parole = [w for w in D._parole(testo) if len(w) >= 3 and w not in D._PAROLE_VUOTE and w not in _NON_DIMENTICA]
        if not parole:
            return []
        righe = conn.execute("SELECT id, testo, soggetto FROM studio_ricordi WHERE dealer_id=%s AND (coalesce(soggetto, '') "
                             "ILIKE ANY(%s::text[]) OR testo ILIKE ANY(%s::text[]))",
                             (did, [f"%{w}%" for w in parole], [f"%{w}%" for w in parole])).fetchall()
        via = []
        for r in righe:
            tutto = set(D._parole(f"{r['testo']} {r.get('soggetto') or ''}"))
            if all(any(t.startswith(w[:max(4, len(w) - 1)]) for t in tutto) for w in parole):
                via.append(r)
        if via:
            conn.execute("DELETE FROM studio_ricordi WHERE dealer_id=%s AND id = ANY(%s::bigint[])", (did, [int(r["id"]) for r in via]))
            conn.commit()
        return [r["testo"] for r in via]
    except Exception:
        conn.rollback()
        return []


# ------------------------------------------------------------------ registro di studio_moduli
CONTESTO = [contesto]
