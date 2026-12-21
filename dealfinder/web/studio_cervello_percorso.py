"""Cervello di Jarvis, il PERCORSO: modello veloce o forte, comandi diretti senza modello, risposta pigra, controllo dei numeri del parere.

Diviso da studio_cervello.py il 21/12 (riordino): chi importa studio_cervello trova tutto come prima.
"""
from __future__ import annotations

import json
import logging
import os
import re

from . import studio_carattere as CAR
from . import studio_dati as D
from .studio_scene import proietta as _scena, attiva as _scene_attive
from .studio_cervello_strumenti import (CHAT, DA_SOLO, conferme)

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
                    "scene": [_scena("stock", {"auto": auto})]}
        return {"risposta": frase, "ok": True, "passi": ["stock"], "aggiorna": ["stock"],
                "schermo": {"tab": "stock", "cerca": q}}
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
        return {"risposta": frase, "ok": True, "passi": ["agenda"], "scene": [_scena("agenda", giorno)]}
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


def da_voce_live() -> bool:
    try:
        from .studio_carattere import DA_VOCE_LIVE
        return bool(DA_VOCE_LIVE.get())
    except Exception:
        return False


def frase_semplice(testo: str) -> bool:
    if da_voce_live():
        return False
    t = str(testo or "").strip()
    return bool(t) and len(t) <= VELOCE_TESTO_MAX and bool(_SEMPLICE_RE.match(t)) and not _FORTE_RE.search(t)


LETTURE_RISPOSTA_VELOCE = frozenset({
    "controlla_targa", "valuta_vendita", "prezzo_mercato", "prezzi_ricambi", "cerca_stock", "cerca_auto", "dettaglio_auto",
    "stato_portali", "stato_video", "calendario_social", "agenda", "cerca_affari", "cerca_clienti", "cerca_germania",
})


def modello_veloce(testo: str, chat: dict | None, forte: str, con_nota: bool = False) -> str | None:
    """Il modello veloce per questa frase, o None (va il forte): frase semplice, niente file né testi di fuori, nessuna
    conferma appena saltata (lì serve capire bene cosa voleva)."""
    import time as _t
    from ..ai import client as ai
    # 16/12 (titolare: «in generale è molto lento in tutto»): di base TUTTE le frasi partono col modello veloce; le
    # azioni importanti e i lavori da pensare passano da sole al forte (_da_forte). STUDIO_VELOCE=auto = solo le frasi semplici
    modo = (os.environ.get("STUDIO_VELOCE") or "sempre").strip().lower()
    if modo in ("off", "0", "no", "false") or _t.time() < _VELOCE_FUORI["fino"]:
        return None
    try:                                               # 21/12: dalla voce dal vivo arrivano le cose da FARE: sempre il forte
        from .studio_carattere import DA_VOCE_LIVE      # (col veloce rispondeva «non riesco» in un secondo, senza strumenti)
        if DA_VOCE_LIVE.get():
            return None
    except Exception:
        pass
    veloce = (os.environ.get("STUDIO_MODEL_VELOCE") or ai.MODEL_FAST or "").strip()
    if not veloce or veloce == forte or con_nota:
        return None
    if chat and (chat.get("blocchi") or chat.get("da_fuori")):
        return None
    if modo == "sempre":
        return None if _FARE_RE.search(str(testo or "")) else veloce
    return veloce if frase_semplice(testo) else None


def parere_attivo() -> bool:
    """20/12: STUDIO_PARERE=off spegne il percorso «pensa a fondo» (modello forte, parere, controllo dei numeri)."""
    return (os.environ.get("STUDIO_PARERE") or "on").strip().lower() not in ("off", "0", "no", "false")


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
    r"\b(?:preventiv\w*|file|pdf|document\w*|propost\w+\s+d'?\s?acquisto|lettera)\b", re.S)


_MOSTRA_AUTO_RE = re.compile(
    r"(?i)\b(?:mostra\w*|fammi\s+vedere|fai\s+vedere|facci\s+vedere|voglio\s+vedere|vediamo|trova\w*|cerca\w*|elenca\w*|"
    r"dammi|proponimi|tira\w*\s+fuori)\b.{0,40}?\b(?:auto|automobil\w+|macchin\w+|vettur\w+|occasion\w+|affar\w+)\b", re.S)


_NOTE_PIGRA = {
    "rifiuto": "RIPROVA (nota del sistema, non del titolare): hai risposto che non puoi senza usare nessuno strumento, ma quasi "
               "sempre lo strumento c'è. Preventivi, file, documenti: documento_pdf (o proposta_acquisto, preventivo, "
               "scrivi_word, crea_excel). Messaggi ai clienti su Instagram, Messenger, WhatsApp: messaggi_clienti e poi "
               "rispondi_cliente, oppure messaggio_cliente, oppure usa_browser. Appuntamenti: crea_appuntamento. Auto: stock, "
               "cerca_affari. Fallo ADESSO con gli strumenti e con le scelte più sensate; il sì del titolare lo chiede il "
               "sistema dove serve. Solo se lo vietano le REGOLE FISSE (pagamenti, password, carte) dillo in una frase.",
    "domanda": "RIPROVA (nota del sistema, non del titolare): ti ha chiesto di FARE una cosa e hai risposto con delle domande "
               "senza usare strumenti. ARRANGIATI: falla ADESSO con lo strumento giusto e con i valori più sensati "
               "(appuntamento: crea_appuntamento con il quando detto, senza altro; preventivo o documento: documento_pdf "
               "con quello che ha detto, i prezzi che non sai restano vuoti) e di' in una riga cosa hai messo tu. Niente "
               "numeri inventati. Una domanda solo se manca il dato senza cui non si parte proprio.",
    "memoria": "RIPROVA (nota del sistema, non del titolare): hai risposto a memoria. Le auto si mostrano SOLO dai dati veri: "
               "chiama adesso stock (le auto del salone) o cerca_affari (le occasioni del deal finder) con il numero chiesto "
               "e rispondi con quelle.",
}


def risposta_pigra(testo: str, risposta: str) -> str | None:
    """Perché una risposta data senza strumenti va rifatta («rifiuto», «domanda», «memoria»), o None se va bene così."""
    if (os.environ.get("STUDIO_RIPROVA") or "on").strip().lower() in ("off", "0", "no", "false"):
        return None
    t, r = str(testo or ""), str(risposta or "")
    if not t.strip() or not r.strip():
        return None
    if _RIFIUTO_RE.search(r):
        return "rifiuto"
    if "?" in r and (_APPUNTAMENTO_RE.search(t) or _DOCUMENTO_RE.search(t)):
        return "domanda"
    if _MOSTRA_AUTO_RE.search(t):
        return "memoria"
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
