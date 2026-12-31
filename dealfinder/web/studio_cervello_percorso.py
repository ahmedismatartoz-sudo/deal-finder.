"""Cervello di Jarvis, il PERCORSO: modello veloce o forte, comandi diretti senza modello, risposta pigra, controllo dei numeri del parere.

Diviso da studio_cervello.py il 21/12 (riordino): chi importa studio_cervello trova tutto come prima.
"""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass, replace

from . import studio_carattere as CAR
from . import studio_dati as D
from .studio_scene import proietta as _scena, attiva as _scene_attive
from .studio_cervello_strumenti import (CHAT, DA_SOLO, FOTO_AI_STRUMENTI, conferme, foto_ai_attive, tools_skovo, tutti_strumenti)

log = logging.getLogger("studio")


# ---------- 15/12 velocità: il percorso più rapido per ogni frase ----------
# Misure del 14/12 (STUDIO_TEMPI): il 90% del tempo di una richiesta semplice è il modello forte (5-18 s in 2-3 giri).
# 1) Le frasi semplici (leggere, aprire, cercare, agenda e appuntamenti, due chiacchiere) le fa un modello veloce
#    (STUDIO_MODEL_VELOCE, predefinito quello veloce di ai.client). 2) Se il modello veloce sceglie un'azione importante
#    (una di quelle col sì) o uno strumento «da pensare» (valutazioni, testi, browser), il giro si rifà col modello forte:
#    le decisioni che contano restano sue. 3) Se il modello veloce non risponde si passa al forte e per 10 minuti non lo
#    si riprova. STUDIO_VELOCE=off spegne tutto (sempre il modello forte).
_VELOCE_FUORI = {"fino": 0.0}


VELOCE_TESTO_MAX = 140


VELOCE_GIRI_MAX = 3


_SEMPLICE_RE = re.compile(
    r"(?i)^\s*(?:jarvis[,:]?\s+)?(?:(?:senti|scusa|ascolta|allora|ok|per favore)[,]?\s+)?(?:"
    r"(?:ciao|grazie|ok|okay|va bene|perfetto|bene|ottimo|buonasera|buonanotte|a dopo|a domani|chi sei|come stai|"
    r"cosa (?:sai|puoi) fare|che cosa (?:sai|puoi) fare)\b.{0,60}"
    r"|(?:apri|aprimi|mostra|mostrami|fammi vedere|vedi|vediamo|dimmi|leggi|leggimi|elenca|elencami|dammi|trova|trovami|"
    r"cerca|cercami|controlla|guarda)\b.*"
    r"|(?:quant[oiae]|qual[ei]?|chi|dov[e']|quando|a che (?:punto|ora)|che (?:ore|ora|giorno|appuntament\w*|lavor\w*)|"
    r"com'?è|come va|c'è|ci sono|ho|abbiamo|è arrivat\w*|sono arrivat\w*)\b.*"
    r"|(?:fissa|fissami|segna|segnami|metti|mettimi|sposta|spostami|crea|prenota|ricordami|ricorda)\b.*"
    r"\b(?:appuntament\w*|promemoria|agenda|visita|alle \d+(?:[:.]\d+)?|(?:tra|fra) \d+|(?:tra|fra) un'? ?ora|domani|domattina|"
    r"dopodomani|oggi|stasera|stamattina|stanotte|luned\w*|marted\w*|mercoled\w*|gioved\w*|venerd\w*|sabato|domenica)\b.*"
    r")$", re.S)


_FORTE_RE = re.compile(
    r"(?i)\b(?:valut\w*|permut\w*|stim\w*|val(?:e|gono|ore)|convien\w*|consigl\w*|perch[eé]|analiz\w*|confront\w*|strategi\w*|"
    r"descrizion\w*|annunci\w*|pubblic\w*|scriv\w*|prepar\w*|preventiv\w*|fattur\w*|nota di credito|contratt\w*|web|internet|"
    r"browser|sito|video|social|post|e-?mail|mail|rispond\w*|messagg\w*|whatsapp|b2b|commerciant\w*|margin\w*|"
    r"conto economico|banca|bilanci\w*|germania|su misura|affar\w*|occasion\w*|mercato|import\w*|spieg\w*|"
    r"non funziona|problema|errore|sbagliat\w*|file|pdf|document\w*|word|excel|foglio|stamp\w*|scaric\w*|instagram|facebook|messenger|tiktok|"
    r"mand\w*|invi\w*)\b")


# 20/12 (titolare a voce: «preparami un preventivo» -> «non riesco», in 1 s, col modello veloce e zero strumenti): con
# STUDIO_VELOCE=sempre TUTTO partiva dal modello veloce e _FORTE_RE non veniva nemmeno guardata. Le cose da FARE che
# escono dal salone o diventano un file (preventivi, documenti, messaggi ai clienti, pubblicare) partono dal forte.
_FARE_RE = re.compile(
    r"(?i)\b(?:prepar\w*|preventiv\w*|propost\w*|contratt\w*|scriv\w*|rispond\w*|messagg\w*|whatsapp|instagram|facebook|"
    r"messenger|tiktok|direct|mand\w*|invi\w*|spedi\w*|file|pdf|document\w*|word|excel|stamp\w*|e-?mail|mail|pubblic\w*|"
    r"sollecit\w*|digli|dille|diglielo)\b")


# strumenti che, anche senza il sì, meritano il modello forte (valutazioni, testi per i clienti, pagine web, aspetto)
_SOLO_FORTE = frozenset({
    "valuta_permuta", "valuta_vendita", "genera_descrizione", "usa_browser", "cerca_web", "piano_prezzi", "preventivo",
    "messaggio_cliente", "rispondi", "rispondi_cliente", "sollecito", "su_misura", "richiesta_modifica", "sito_crea",
    "sito_modifica", "proponi_b2b", "frase_permuta_cliente", "aggiorna_permuta", "margine_auto", "conto_economico",
})


# ---------- 15/12 velocità: comandi diretti, senza modello (0,3-1 s) ----------
# «apri lo stock», «vai in agenda», «torna a oggi»: la sezione si apre subito (schermo {"tab": ...}, lo esegue la pagina).
# «cerca la Golf nello stock»: la ricerca la fa il gestionale. Solo frasi che sono ESATTAMENTE questo: appena c'è altro
# («apri una scheda per Rossi», «mostrami lo stock fermo da 60 giorni») decide il modello, come prima.
_VAI_RE = re.compile(
    r"(?i)^\s*(?:jarvis[,:]?\s+)?(?:apri|aprimi|vai|vammi|portami|torna|tornami|mostra|mostrami|fammi vedere|vediamo|passa)\s+"
    r"(?P<resto>.+?)\s*[.!]*\s*$")


_VAI_RIEMPITIVI = re.compile(r"(?i)^(?:(?:a|al|allo|alla|alle|agli|ai|in|nel|nello|nella|nelle|nei|negli|su|sul|sullo|sulla|sulle|sui|sugli|"
                             r"il|lo|la|i|gli|le|sezione|pagina|tab|scheda)\s+|(?:all'|nell'|sull'|l')\s*)+")


_VAI_SINONIMI = {
    "stock": "stock", "auto in vendita": "stock", "mie auto": "stock", "parco auto": "stock", "auto in stock": "stock",
    "agenda": "agenda", "appuntamenti": "agenda", "officina": "officina", "lavori": "officina", "oggi": "oggi",
    "home": "oggi", "inizio": "oggi", "giornata": "oggi", "magazzino": "magazzino", "ricambi": "magazzino",
    "clienti": "crm", "fatture": "fatture", "conti": "conti", "posta": "posta", "occasioni": "auto", "affari": "auto",
    "germania": "germania", "permute": "permuta", "video": "video", "social": "social", "sito": "sito",
    "mio sito": "sito", "tuo sito": "sito", "portali": "portali", "browser": "browser", "memoria": "memoria",
    "su misura": "su_misura", "chat": "chat", "assistente": "assistente", "inbox": "inbox", "messaggi": "inbox",
    "calendario": "planner", "calendario social": "planner", "consegne": "consegne", "notifiche": "notifiche",
    "prezzi": "prezzi", "vendita commercianti": "commercianti", "commercianti": "commercianti",
}


_CERCA_STOCK_RE = re.compile(
    r"(?i)^\s*(?:jarvis[,:]?\s+)?(?:cerca(?:mi)?|trova(?:mi)?)\s+(?:(?:nello|nel mio|in|tra le auto in)\s+stock\s+(?:la |il |lo |l'|una |un )?"
    r"(?P<dopo>[\w .'\-]{2,40}?)|(?:la |il |lo |l'|una |un )?(?P<prima>[\w .'\-]{2,40}?)\s+(?:nello|nel mio|in)\s+stock)\s*[.!?]*\s*$")


# 23/12: «mostrami delle auto», «fammi vedere qualche macchina», «dammi le auto migliori»: senza altro da capire
# «cerca clienti per la Golf in stock», «cerca le diesel in stock», «sotto i 10.000»: non sono marca e modello, decide il modello
# (la ricerca diretta guarda solo marca, modello, anno, colore e targa: rispondeva «non ho niente» e non era vero)
_NON_UN_AUTO_RE = re.compile(
    r"(?i)\b(?:per|client\w*|comprator\w*|acquirent\w*|foto\w*|simil\w*|come|prezz\w*|chi|document\w*|annunc\w*|quest\w*|quell\w*|"
    r"prim[ao]|second[ao]|altr\w*|più|meno|sotto|sopra|entro|ferm[aeio]|euro|mila|diesel|benzina|gpl|metano|ibrid\w*|elettric\w*|"
    r"automatic\w*|manual\w*|suv|berlin\w*|station|wagon|cabrio\w*|furgon\w*|neopatentat\w*|famigliar\w*|economic\w*|"
    r"vendut\w*|bozz\w*|km|chilometri|posti|porte)\b")


_AUTO_GENERICHE_RE = re.compile(
    r"(?i)^\s*(?:(?:ciao|ehi|hey|ok|senti|allora|dai|jarvis)[\s,.!]+)*(?:(?:mi\s+)?(?:puoi|potresti|riesci\s+a)\s+)?"
    r"(?:mostra(?:mi|rmi|re)?|fa(?:mmi|cci|rmi|i)?\s+vedere|(?:voglio|vorrei|vediamo|vedere)(?:\s+vedere)?|trova(?:mi|rmi)?|cerca(?:mi|rmi)?|"
    r"dammi|apri(?:mi)?|proponi(?:mi)?)\s+(?:un\s+po'?\s+(?:di\s+)?|adesso\s+|ora\s+)?(?:delle|le|qualche|alcune|"
    r"tutte\s+le)?\s*(?:(?:migliori|nuove|belle|buone|ultime)\s+)?(?:auto|automobili|macchine|macchina|"
    r"vetture|occasioni|affari)(?:\s+(?:migliori|nuove|belle|buone|da\s+(?:comprare|vedere|guardare)|di\s+oggi|interessanti|"
    r"per\s+me|disponibili|in\s+occasione|sotto\s+mercato))*(?:[\s,]+(?:per\s+favore|grazie|dai|jarvis))*\s*[.!?]*\s*$")

# la trascrizione, col silenzio o la musica, inventa queste frasi: non sono ordini
_FANTASMA_RE = re.compile(r"(?i)^\s*(?:sottotitoli\s+(?:creati|a\s+cura|e\s+revisione)\b.*|.*amara\.org.*|"
                          r"grazie\s+(?:a\s+tutti\s+)?per\s+(?:la\s+visione|aver\s+guardato)(?:\s+il\s+video)?.*|buona\s+visione|"
                          r"iscriviti\s+al\s+canale.*|[\s.…,!?-]+)\s*[.!…]*\s*$")

DOCUMENTI_A_RICHIESTA = frozenset({"documento_pdf", "proposta_acquisto", "preventivo", "scrivi_word", "crea_excel", "lettera_consegna",
                                   "contratto_auto", "crea_presentazione"})
_PAROLE_DOCUMENTO = re.compile(r"(?i)\b(?:preventiv\w*|document\w*|pdf|file|word|excel|fogli\w*|tabell\w*|propost\w*|contratt\w*|"
                               r"letter\w*|dichiarazion\w*|verbal\w*|stamp\w*|scaric\w*|modul\w*|ricevut\w*|elenc\w*|list\w*|"
                               r"quotazion\w*|offert\w*|presentazion\w*|slide\w*|diapositiv\w*|power\s?point|pptx?|caparr\w*|prenotazion\w*|conto\s+vendita|"
                               r"incaric\w*|mandat[oi]\s+a\s+vendere|procur[ae]\b|deleg\w*|diffid\w*|sollecit\w*|messa\s+in\s+mora|clausol\w*|sched\w+\s+di\s+consegna|(?:fa\w*|prepar\w*)\s+(?:il|un|i)\s+cont[oi]|(?:in\s+mano|(?:da|per)\s+(?:dargli|darglielo|firmare)))\b")
# il seguito di un documento appena fatto: «120 e 45», «rifallo con lo sconto», «aggiungi l'olio»
_SEGUITO_DOCUMENTO = re.compile(r"(?i)\b(?:rif\w+|cambi\w*|aggiung\w*|mett\w*|togli\w*|corregg\w*|complet\w*|modific\w*|euro|"
                                r"import\w*|prezz\w*|scont\w*|iva|totale)\b|€|^\W*\d+(?:[.,]\d+)?(?:\s*(?:e|,|più|poi)\s*\d+(?:[.,]\d+)?)*\W*$")


def documento_chiesto(testo: str, storia: list | None) -> bool:
    """Il titolare lo vuole ADESSO? Lo nomina in questa frase, o risponde a Jarvis che nell'ultima battuta ne parlava con
    una domanda («vuoi il preventivo?» «sì, con olio e filtri»)."""
    if _PAROLE_DOCUMENTO.search(str(testo or "")):
        return True
    ultima = next((str(m.get("content") or "") for m in reversed(storia or []) if m.get("role") == "assistant"), "")
    if "?" not in ultima:
        return bool(_PAROLE_DOCUMENTO.search(ultima) and _SEGUITO_DOCUMENTO.search(str(testo or "")))
    prima = next((str(m.get("content") or "") for m in reversed(storia or []) if m.get("role") == "user"), "")
    return bool(_PAROLE_DOCUMENTO.search(ultima) or _PAROLE_DOCUMENTO.search(prima))


def _auto_subito(conn, user: dict, gate=None, log_use=None) -> dict | None:
    """Le occasioni migliori adesso, senza modello: frase, schede e comando per la pagina. None = decide il modello."""
    from . import studio_cervello as C
    from . import studio_moduli as M
    out = C.esegui(conn, user, "cerca_affari", {"ordina": "margine"}, gate, log_use)
    if not isinstance(out, dict) or out.get("errore") or not out.get("auto"):
        return None
    out, sch = M.estrai_schermo("cerca_affari", out)
    ctx = C.contesto(conn, user["id"])
    ctx.pop("proposta", None)                                # valeva solo per la frase subito dopo
    C.aggiorna_contesto(conn, user["id"], ctx, "cerca_affari", {}, out, {})
    C.ricorda(conn, user["id"], C.memoria(conn, user["id"]), ctx)

    def una(x):
        prezzo = f"{int(x['prezzo']):,} €".replace(",", ".") if x.get("prezzo") else ""
        return " ".join(str(v) for v in (x.get("nome"), x.get("anno")) if v) + (f" a {prezzo}" if prezzo else "") + \
            (" (già contattata)" if x.get("gia_contattata") else "")
    n = int(out.get("totale") or len(out["auto"]))
    frase = f"Ecco {n} auto, dalla più conveniente. Le prime: " + "; ".join(una(x) for x in out["auto"][:3]) + "."
    return {"risposta": frase, "ok": True, "passi": ["cerca_affari"], "auto": out["auto"], "schermo": sch}


def comando_diretto(conn, did: int, testo: str) -> dict | None:
    """La risposta pronta a un comando che non ha bisogno del modello, o None."""
    if (os.environ.get("STUDIO_DIRETTI") or "on").strip().lower() in ("off", "0", "no", "false"):
        return None
    t = str(testo or "").strip()
    if not t or len(t) > 80:
        return None
    m = _CERCA_STOCK_RE.match(t)
    if m:
        q = (m.group("dopo") or m.group("prima") or "").strip()
        if _NON_UN_AUTO_RE.search(q):
            return None
        try:
            auto = (D.stock(conn, did, {"testo": q, "stato": "visibili"}) or {}).get("auto") or []
        except Exception:
            conn.rollback()
            return None
        if not auto:
            frase = f"Nello stock non ho niente con «{q}»."
        else:
            def una(x):
                pezzi = [" ".join(str(v) for v in (x.get("marca"), x.get("modello")) if v)]
                if x.get("anno"):
                    pezzi.append(str(x["anno"]))
                if x.get("prezzo"):
                    pezzi.append(f"{int(x['prezzo']):,} €".replace(",", "."))
                return " ".join(pezzi) + (" (bozza)" if x.get("stato") == "bozza" else "")
            frase = (f"Nello stock ho {len(auto)} auto con «{q}»: " if len(auto) > 1 else "Nello stock ho ") + \
                "; ".join(una(x) for x in auto[:5]) + ("…" if len(auto) > 5 else ".")
        if _scene_attive.get() and CHAT.get() is None:
            return {"risposta": frase, "ok": True, "passi": ["stock"],
                    "scene": [_scena("stock", {"auto": auto})], "_letto": ("stock", {"auto": auto})}
        return {"risposta": frase, "ok": True, "passi": ["stock"], "aggiorna": ["stock"],
                "schermo": {"tab": "stock", "cerca": q}, "_letto": ("stock", {"auto": auto})}
    m = _VAI_RE.match(t)
    if not m:
        return None
    intero = m.group("resto").strip().lower()
    resto = _VAI_RIEMPITIVI.sub("", intero + " ").strip()
    resto = re.sub(r"^(?:dello|della|del|dei|delle|di)\s+", "", resto)
    from . import studio_su_misura as SM
    nomi = {**_VAI_SINONIMI, **{n.lower(): k for k, n in SM.SCHEDE}, **{k.replace("_", " "): k for k, _n in SM.SCHEDE}}
    tab = nomi.get(intero) or nomi.get(resto)
    if not tab:
        return None
    if _scene_attive.get() and CHAT.get() is None and tab == "agenda" and re.match(r"(?i)^\s*(?:jarvis[,:]?\s+)?(?:mostra|fammi vedere|vediamo)", t):
        giorno = D.agenda(conn, did, {"giorno": "oggi"})
        n = len(giorno.get("appuntamenti", []))
        frase = "Oggi non hai appuntamenti." if not n else ("Oggi hai un appuntamento." if n == 1 else f"Oggi hai {n} appuntamenti.")
        return {"risposta": frase, "ok": True, "passi": ["agenda"], "scene": [_scena("agenda", giorno)],
                "_letto": ("agenda", giorno)}
    nome = dict(SM.SCHEDE).get(tab) or tab.capitalize()
    return {"risposta": f"Ecco: {nome}.", "ok": True, "passi": ["apri_sezione"], "schermo": {"tab": tab}}


def _foto_per_il_modello() -> list:
    """Le foto mandate con la frase (pannello di Jarvis), come blocchi immagine per il modello. Al massimo 3."""
    try:
        import base64
        from . import studio_tutto as T
        return [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                             "data": base64.b64encode(bytes(j)).decode("ascii")}}
                for j in list(T.ALLEGATI.get() or ())[:3] if j]
    except Exception:
        return []


# ------------------------------------------------------------------ 21/12 riordino: UN solo posto che sceglie
# Prima la scelta «veloce o forte» stava in sette posti che si contraddicevano (modello_veloce, frase_semplice, la voce
# dal vivo letta due volte, il parere e la foto decisi dentro _chiedi, gli strumenti nascosti dentro tools()): una
# correzione in un posto non cambiava niente. Adesso: `contesto_adesso` legge DOVE siamo (una volta), `scegli_percorso`
# decide modello, motivo e strumenti; il giro di _chiedi lo segue e basta. Il motivo finisce nel log STUDIO_TEMPI.
LETTURE_RISPOSTA_VELOCE = frozenset({
    "controlla_targa", "valuta_vendita", "prezzo_mercato", "prezzi_ricambi", "cerca_stock", "cerca_auto", "dettaglio_auto",
    "stato_portali", "stato_video", "calendario_social", "agenda", "cerca_affari", "cerca_clienti", "cerca_germania",
})
_NO = ("off", "0", "no", "false")


@dataclass(frozen=True)
class Contesto:
    """Da dove arriva la frase. Tutto falso = il pannello di Jarvis (voce o scritto), senza allegati."""
    chat: bool = False          # la Chat scritta (studio_chat): ha anche gli strumenti dei file
    file: bool = False          # nella Chat ci sono file o testi di fuori (blocchi, da_fuori)
    foto: bool = False          # foto mandata dal pannello con la frase: il modello la deve guardare
    voce_live: bool = False     # la frase arriva dalla voce dal vivo (lì arrivano le cose da FARE)
    si_saltato: bool = False    # c'era un «Confermi?» e il titolare ha detto altro: serve capire bene cosa voleva
    scene: bool = False         # schede animate accese (pannello): gli strumenti servono anche per mostrare


@dataclass(frozen=True)
class Percorso:
    """La strada di una frase: quale modello parte, perché, e quali strumenti vede."""
    modello: str                            # "veloce" o "forte"
    motivo: str                             # una parola per il log (STUDIO_TEMPI motivo=...)
    strumenti_ammessi: frozenset            # i nomi degli strumenti che il modello vede
    nome_modello: str = ""                  # il modello vero con cui parte la frase
    forte: str = ""                         # il modello forte (dove si sale se serve)
    risposta_veloce: str = ""               # modello che scrive la risposta dopo un giro di sole letture ("" = no)
    parere: bool = False                    # domanda da parere: nota del parere e controllo dei numeri alla fine

    @property
    def veloce(self) -> bool:
        return self.modello == "veloce"


def da_voce_live() -> bool:
    return bool(CAR.DA_VOCE_LIVE.get())


def contesto_adesso(chat: dict | None = None, si_saltato: bool = False) -> Contesto:
    """Il contesto della frase in corso, letto UNA volta (Chat scritta, file, foto del pannello, voce dal vivo, scene)."""
    return Contesto(chat=chat is not None, file=bool(chat and (chat.get("blocchi") or chat.get("da_fuori"))),
                    foto=chat is None and bool(_foto_per_il_modello()), voce_live=da_voce_live(),
                    si_saltato=bool(si_saltato), scene=chat is None and bool(_scene_attive.get()))


def modo_veloce() -> str:
    """STUDIO_VELOCE: «off» (predefinito dal 23/12: sempre il forte), «auto» (dal veloce solo le frasi semplici), «sempre»
    (tutto parte dal veloce, tranne le cose da fare: com'era dal 16/12). I comandi diretti («apri lo stock») non usano modelli.
    23/12, titolare: «voglio renderlo una super intelligenza, non voglio più errori»: prima la qualità, poi i secondi."""
    modo = (os.environ.get("STUDIO_VELOCE") or "off").strip().lower()
    return "off" if modo in _NO else ("sempre" if modo == "sempre" else "auto")


def modello_forte() -> str:
    from ..ai import client as ai
    return os.environ.get("STUDIO_MODEL", ai.MODEL_DEEP)


def modello_rapido() -> str:
    from ..ai import client as ai
    return (os.environ.get("STUDIO_MODEL_VELOCE") or ai.MODEL_FAST or "").strip()


def parere_attivo() -> bool:
    """20/12: STUDIO_PARERE=off spegne il percorso «pensa a fondo» (modello forte, parere, controllo dei numeri)."""
    return (os.environ.get("STUDIO_PARERE") or "on").strip().lower() not in _NO


def veloce_fuori_uso() -> bool:
    """Il modello veloce non ha risposto negli ultimi 10 minuti: per ora solo il forte."""
    import time as _t
    return _t.time() < _VELOCE_FUORI["fino"]


def segna_veloce_fuori_uso() -> None:
    import time as _t
    _VELOCE_FUORI["fino"] = _t.time() + 600


def _semplice(testo: str) -> bool:
    t = str(testo or "").strip()
    return bool(t) and len(t) <= VELOCE_TESTO_MAX and bool(_SEMPLICE_RE.match(t)) and not _FORTE_RE.search(t)


def frase_semplice(testo: str) -> bool:
    """Frase da modello veloce col modo «auto» (dalla voce dal vivo mai: lì arrivano le cose da fare)."""
    return not da_voce_live() and _semplice(testo)


def strumenti_ammessi(c: Contesto | None = None) -> frozenset:
    """I nomi degli strumenti che il modello vede in questo contesto. Le uniche due regole: gli strumenti dei file della
    Chat (SOLO_CHAT dei moduli) non si mostrano fuori dalla Chat (lì non ci sono file e «valutami questa permuta» deve
    restare valuta_permuta; il sì detto a voce li esegue lo stesso); le foto con l'AI, se tolte, non si vedono."""
    from . import studio_moduli as M
    c = c or contesto_adesso(CHAT.get())
    nomi = {n for n, *_r in tutti_strumenti()} | {t["name"] for t in tools_skovo()}
    if not c.chat:
        nomi -= set(M.solo_chat())
    if not foto_ai_attive():
        nomi -= FOTO_AI_STRUMENTI
    from . import studio_squadra as SQ
    p = SQ.adesso()
    if p:                                                  # 30/12: segreteria e meccanico vedono solo gli strumenti del loro ruolo
        nomi &= SQ.strumenti(p)
    return frozenset(nomi)


# 23/12 (titolare: «non si ricorda, non fa quello che gli chiedo»; nei registri 5 risposte in 1,5 secondi senza strumenti):
# «fallo», «ok vai», «riprova», «la seconda», «hai scritto ad Ahmed?» si capiscono solo guardando cosa si è detto e fatto prima;
# le prende il forte. «Mostrami…», «sposta…», «quanto costa…» restano veloci (se poi agiscono sale da solo il forte).
_SEGUITO_RE = re.compile(
    r"(?i)^\s*(?:(?:ok|sì|si|no|e|ma|dai|jarvis|allora|perfetto|bene)[\s,.!]+)*(?:"
    r"(?:fallo|falla|falli|falle|fai\s+(?:tu|pure|così|quello|la\s+stessa)|vai(?:\s+pure)?|procedi|riprova\w*|rifallo|rifalla|di\s+nuovo|ancora|continua)\b.{0,25}$"
    r"|(?:la|il|quell[aeo]|quest[aeo])\s+(?:prim[ao]|second[ao]|terz[ao]|ultim[ao]|altr[ao]|di\s+prima|ross\w+|ner\w+|bianc\w+|grig\w+|blu)\b.{0,25}$"
    r"|(?:(?:che\s+)?cosa\s+|gli\s+|le\s+|l['’]|lo\s+|la\s+)?(?:hai|abbiamo)\s+(?:già\s+)?(?:mandat|scritt|inviat|fatt|rispost|avvisat|fissat|chiamat|contattat|pubblicat|cambiat|mess)\w*"
    r"|(?:e\s+)?(?:lui|lei|loro)\b.{0,60}(?:rispost|scritt|dett)\w*)")


def _veloce_o_forte(testo: str, c: Contesto, forte: str, rapido: str) -> tuple[bool, str]:
    """(parte dal veloce?, motivo). Le regole in ordine: vale la prima che scatta."""
    modo = modo_veloce()
    if modo == "off":
        return False, "veloce_spento"
    if veloce_fuori_uso():
        return False, "veloce_fuori_uso"
    if c.voce_live:                 # 21/12: col veloce rispondeva «non riesco» in un secondo, senza strumenti
        return False, "voce_dal_vivo"
    if not rapido or rapido == forte:
        return False, "un_solo_modello"
    if c.si_saltato:
        return False, "si_saltato"
    if c.file:
        return False, "file"
    if c.foto:
        return False, "foto"
    if modo == "sempre":            # 16/12 «è lento in tutto»: tutto dal veloce; 20/12: le cose da FARE dal forte
        t = str(testo or "")
        if _FARE_RE.search(t):
            return False, "cosa_da_fare"
        return (False, "seguito") if _SEGUITO_RE.search(t) else (True, "frase_qualsiasi")
    return (True, "frase_semplice") if _semplice(testo) else (False, "frase_non_semplice")


def scegli_percorso(testo: str, contesto: Contesto | None = None, forte: str | None = None) -> Percorso:
    """L'UNICO posto che decide con quale modello parte una frase e quali strumenti vede. Dopo, dentro il giro, si può
    solo SALIRE dal veloce al forte (sali_al_forte: azione importante, troppi giri, risposta pigra, veloce giù)."""
    c = contesto or contesto_adesso(CHAT.get())
    forte = forte or modello_forte()
    rapido = modello_rapido()
    ammessi = strumenti_ammessi(c)
    if parere_attivo() and CAR.e_parere(testo):          # 20/12 pensa a fondo: legge i dati, poi il parere; tutto il forte
        return Percorso("forte", "parere", ammessi, forte, forte, "", True)
    dopo_letture = "" if (os.environ.get("STUDIO_RISPOSTA_VELOCE") or "0").strip().lower() in ("0", "off", "no") else rapido
    if dopo_letture == forte:
        dopo_letture = ""
    veloce, motivo = _veloce_o_forte(testo, c, forte, rapido)
    return Percorso("veloce" if veloce else "forte", motivo, ammessi, rapido if veloce else forte, forte, dopo_letture, False)


def modello_veloce(testo: str, chat: dict | None, forte: str, con_nota: bool = False) -> str | None:
    """Com'era prima del riordino (lo usano test e simulazioni): il modello veloce per questa frase, o None (va il
    forte). Guarda solo la velocità: il parere e la foto del pannello li conta scegli_percorso."""
    c = replace(contesto_adesso(chat, con_nota), foto=False)
    rapido = modello_rapido()
    return rapido if _veloce_o_forte(testo, c, forte, rapido)[0] else None


_PARERE_VUOTO = "Su questo non ho numeri sicuri nei dati: dimmi cosa vuoi che controlli e ci guardo."


def _numeri_controllati(risposta: str, msgs: list, testo: str, fisso: str, variabile: str, turno: dict, crea, modello: str,
                        system, strumenti: list, chat: dict | None) -> str:
    """20/12 pensa a fondo, l'autocontrollo: ogni numero del parere deve stare nei dati (risultati degli strumenti,
    frase del titolare, conversazione, memoria, tariffa) o venire da un conto semplice coi numeri degli strumenti.
    Senza modello: si tolgono le frasi coi numeri estranei. Solo se non resta niente, UN giro di riscrittura col forte.
    Con foto o PDF nella frase non si controlla (i numeri sono dentro l'immagine, non nel testo)."""
    try:
        dump = json.dumps(msgs, ensure_ascii=False, default=str)
        if '"type": "image"' in dump or '"type": "document"' in dump:
            return risposta
        # i conti (somme, differenze, percentuali) solo coi numeri degli strumenti e della frase; quelli del prompt e
        # della conversazione si possono ripetere, non combinare (sono tanti: qualsiasi cifra sarebbe "un conto")
        risultati = [b.get("content") for m in msgs if m.get("role") == "user" and isinstance(m.get("content"), list)
                     for b in m["content"] if isinstance(b, dict) and b.get("type") == "tool_result"]
        dati = CAR.ammessi(risultati + [testo])
        # del prompt fisso solo la tariffa: il resto sono esempi («abbassala a 15.900»), non dati
        contesto = CAR.ammessi([dump, variabile] + re.findall(r"tariffa [\d.,]+", fisso))
        fuori = CAR.numeri_estranei(risposta, dati, contesto)
        if not fuori:
            return risposta
        turno["numeri_tolti"] = fuori
        log.warning("STUDIO parere: numeri non nei dati %s", fuori[:6])
        pulita = CAR.togli_frasi(risposta, fuori)
        if pulita:
            return pulita
        if callable(crea):
            if chat and callable(chat.get("ricomincia")):
                try:
                    chat["ricomincia"]()
                except Exception:
                    pass
            prova = msgs + [{"role": "assistant", "content": risposta},
                            {"role": "user", "content": "CONTROLLO DEI NUMERI: questi numeri non sono nei dati degli strumenti: "
                             + ", ".join(fuori[:8]) + ". Riscrivi la risposta (stesso parere, stesso tono, due o tre frasi) "
                             "senza quei numeri o con quelli giusti presi dai dati. Solo il testo, niente strumenti."}]
            try:
                resp = crea(model=modello, max_tokens=600, system=system, tools=strumenti, messages=prova)
                nuova = "".join(getattr(b, "text", "") or "" for b in (getattr(resp, "content", None) or [])
                                if getattr(b, "type", "") == "text").strip()
            except Exception as e:
                log.info("STUDIO parere riscrittura: %s", type(e).__name__)
                nuova = ""
            if nuova and not CAR.numeri_estranei(nuova, dati, contesto):
                return nuova
        return _PARERE_VUOTO
    except Exception as e:                                   # un guasto del controllo non fa cadere la risposta
        log.info("STUDIO parere controllo numeri: %s", type(e).__name__)
        return risposta


# ---------- 20/12: la risposta «pigra» (nessuno strumento usato) si rifà UNA volta col modello forte ----------
# Dai log della sera del 20/12: «non riesco a crearlo» (preventivo), «non posso mandarlo» (Instagram), tre domande per un
# appuntamento con giorno e ora già detti, due auto raccontate a memoria. Tutte risposte in un giro solo, senza strumenti.
_RIFIUTO_RE = re.compile(
    r"(?i)\bnon\s+(?:(?:ci\s+)?riesco|posso|sono\s+in\s+grado|sono\s+capace|è\s+possibile|mi\s+è\s+possibile|"
    r"ho\s+(?:ancora\s+)?(?:modo|la\s+possibilità|(?:uno|lo|gli)\s+strument\w+|accesso|un\s+modo)|so\s+(?:ancora\s+)?"
    r"(?:fare|creare|mandare|inviare|preparare|generare))\b|\bnon\s+(?:è|e')\s+(?:una\s+cosa\s+che\s+posso|tra\s+le\s+cose)")


_QUANDO_DETTO = (r"(?:alle\s+\d|all'una|a\s+mezzogiorno|oggi|domani|domattina|dopodomani|stasera|stamattina|luned\w*|marted\w*|"
                 r"mercoled\w*|gioved\w*|venerd\w*|sabato|domenica|(?:tra|fra)\s+(?:\d+|un'?\s?ora|mezz'?ora|due|tre))")


_APPUNTAMENTO_RE = re.compile(
    r"(?i)\b(?:fissa\w*|mett\w+|segna\w*|crea\w*|prenota\w*|aggiung\w+|inserisc\w+|prend\w+|ricordami)\b.{0,40}?"
    r"\b(?:appuntament\w*|visita|incontro|promemoria)\b.*\b" + _QUANDO_DETTO + r"\b", re.S)


_DOCUMENTO_RE = re.compile(
    r"(?i)\b(?:prepar\w+|fa(?:i|mmi|cci|mmelo)?|crea\w*|scriv\w+|butta\w*\s+gi[uù]|genera\w*|stamp\w+)\b.{0,40}?"
    r"\b(?:preventiv\w*|file|pdf|document\w*|propost\w+\s+d'?\s?acquisto|lettera|contratt\w+|ricevut\w+|procura|diffida|presentazion\w+|power\s?point)\b", re.S)


_MOSTRA_AUTO_RE = re.compile(
    r"(?i)\b(?:mostra\w*|fammi\s+vedere|fai\s+vedere|facci\s+vedere|voglio\s+vedere|vediamo|trova\w*|cerca\w*|elenca\w*|"
    r"dammi|proponimi|tira\w*\s+fuori)\b.{0,40}?\b(?:auto|automobil\w+|macchin\w+|vettur\w+|occasion\w+|affar\w+)\b", re.S)


# «ecco a te», «eccole», «sono sullo schermo» detti senza aver usato strumenti: sullo schermo non c'è niente
_FINTA_RE = re.compile(r"(?i)\becco(?:le|li|la|lo|ti)\b|\becco\s+(?:a\s+te|qua|qui)\b|"
                       r"\becco\s+(?:le|i|delle|alcune|alcuni)\b[^.:!?]{0,40}?\b(?:auto|macchine|occasioni|clienti|lavori|schede|appuntamenti|fatture)\b|"
                       r"\b(?:sullo|sul)\s+schermo\b|"
                       r"\bte\s+l[eaio]\s+(?:mostro|faccio\s+vedere)\b")


_NOTE_PIGRA = {
    "rifiuto": "RIPROVA (nota del sistema, non del titolare): hai risposto che non puoi senza usare nessuno strumento, ma quasi "
               "sempre lo strumento c'è. Contratti, procure, ricevute, diffide: contratto_auto. Preventivi, file, documenti: documento_pdf (o proposta_acquisto, preventivo, "
               "scrivi_word, crea_excel). Messaggi ai clienti su Instagram, Messenger, WhatsApp: messaggi_clienti e poi "
               "rispondi_cliente, oppure messaggio_cliente, oppure usa_browser. Appuntamenti: crea_appuntamento. Auto: stock, "
               "cerca_affari. Fallo ADESSO con gli strumenti e con le scelte più sensate; il sì del titolare lo chiede il "
               "sistema dove serve. Solo se lo vietano le REGOLE FISSE (pagamenti, password, carte) dillo in una frase.",
    "domanda": "RIPROVA (nota del sistema, non del titolare): ti ha chiesto di FARE una cosa e hai risposto con delle domande "
               "senza usare strumenti. ARRANGIATI: falla ADESSO con lo strumento giusto e con i valori più sensati "
               "(appuntamento: crea_appuntamento con il quando detto, senza altro; preventivo o documento: documento_pdf "
               "con quello che ha detto, i prezzi che non sai restano vuoti) e di' in una riga cosa hai messo tu. Niente "
               "numeri inventati. Una domanda solo se manca il dato senza cui non si parte proprio.",
    "ordine": "RIPROVA (nota del sistema, non del titolare): ti ha dato un ordine e hai risposto senza usare NESSUNO strumento, quindi "
              "non è successo niente. Fallo ADESSO con lo strumento giusto (guarda la conversazione per capire di chi o di cosa "
              "parla). Se manca un dato indispensabile fai UNA domanda. Se era già stato fatto prima, dillo con l'ora. Mai «fatto» "
              "se non l'hai fatto.",
    "finta": "RIPROVA (nota del sistema, non del titolare): hai detto che gli mostri qualcosa, ma senza usare uno strumento sullo "
             "schermo non compare NIENTE. Chiama adesso lo strumento giusto con gli stessi criteri di prima (auto: cerca_affari o "
             "stock; clienti: cerca_clienti; schede: lavori; appuntamenti: agenda) e rispondi con quello che trovi.",
    "memoria": "RIPROVA (nota del sistema, non del titolare): hai risposto a memoria. Le auto si mostrano SOLO dai dati veri: "
               "chiama adesso stock (le auto del salone) o cerca_affari (le occasioni del deal finder) con il numero chiesto "
               "e rispondi con quelle.",
}


# 23/12 (titolare: «a volte non fa quello che gli chiedo»): un ORDINE («mandagli…», «fissa…», «abbassa…», «aggiungi…») a cui si
# risponde senza aver usato nessuno strumento e senza una domanda: quasi sempre un «fatto» finto. Si riprova una volta col forte.
_ORDINE_RE = re.compile(
    r"(?i)^\s*(?:(?:ok|ehi|hey|senti|allora|dai|jarvis|e|poi|adesso|ora|sì|si)[\s,.!]+)*(?:mi\s+)?(?:puoi\s+|potresti\s+)?"
    r"(?:mand\w+|invi[ao]\w*|scrivi(?:gli|le|loro)|scrivi\s+(?:a|al|alla|ad)|rispond\w+|avvis\w+|contatt\w+|chiama(?!mi)\w*|fiss\w+|prenot\w+|mett\w+|segn\w+|spost\w+|annull\w+|"
    r"cambi\w+|abbass\w+|alz\w+|aggiung\w+|togli\w*|cancell\w+|elimin\w+|pubblic\w+|ricorda(?:mi|glielo)\w*|crea\w*|apri\w*|"
    r"chiud\w+|ordin\w+|carica\w*|salva\w*|aggiorn\w+|controll\w+|cerca\w*|trova\w*|mostra\w*|fammi\s+vedere|vendi\w*|registr\w+)\b")


for _k in _NOTE_PIGRA:
    _NOTE_PIGRA[_k] += " Rispondi alla sua ULTIMA frase come se fosse la prima volta: mai nominare questa nota, mai «anche riprovando» o «ho ricontrollato»."


def risposta_pigra(testo: str, risposta: str) -> str | None:
    """Perché una risposta data senza strumenti va rifatta («rifiuto», «domanda», «memoria»), o None se va bene così."""
    if (os.environ.get("STUDIO_RIPROVA") or "on").strip().lower() in ("off", "0", "no", "false"):
        return None
    t, r = str(testo or ""), str(risposta or "")
    if not t.strip() or not r.strip() or re.search(r"(?i)\b(?:barzellett\w+|battuta|come stai|chi sei|come ti chiami)\b", t):      # due chiacchiere: nessuno strumento da usare
        return None
    if _RIFIUTO_RE.search(r):
        return "rifiuto"
    if "?" in r and (_APPUNTAMENTO_RE.search(t) or _DOCUMENTO_RE.search(t)):
        return "domanda"
    if _MOSTRA_AUTO_RE.search(t):
        return "memoria"
    if len(t.split()) >= 2 and "?" not in r and _ORDINE_RE.match(t):
        return "ordine"
    if _FINTA_RE.search(r) and not re.search(r"(?i)\b(?:apri|tocca|premi)\b", r):
        return "finta"
    return None


def _da_forte(chiamate: list) -> str | None:
    """Il primo strumento scelto dal modello veloce che invece spetta al modello forte (o None)."""
    from . import studio_moduli as M
    si = conferme()
    for b in chiamate:
        a = b.input if isinstance(getattr(b, "input", None), dict) else {}
        if b.name in si or b.name in DA_SOLO or b.name in _SOLO_FORTE or M.chiede_si(b.name, a):
            return b.name
    return None
