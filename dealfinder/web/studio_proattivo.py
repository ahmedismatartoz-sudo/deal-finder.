"""Skovo Studio, modulo "proattivo" (13/12; titolare: «deve leggere tra le righe: se vede che l'utente molto spesso
cerca una macchina ma non la trova, lui da solo salva le ricerche e appena esce una cosa simile la trova. Se vede in un
giorno che stava facendo fatica a fare una cosa, tipo impostare dei promemoria, il giorno dopo gli dice come si fa e
gli dice che in automatico lo può fare lui, basta che chiede»).

Tre cose, tutte senza modello e senza testi liberi (migrazione 098):
  1. RICERCHE FATTE: ogni ricerca di auto del salone (cerca_affari in chat, filtri delle Occasioni, tasto «Contatta»)
     lascia una riga con i SOLI filtri normalizzati (marca, modello, fascia di prezzo, anni, carburante).
     Il controllo delle automazioni «abitudini»: la stessa marca+modello cercata almeno 3 volte in 7 giorni e senza una
     ricerca salvata simile -> Jarvis la salva da solo (ricerche_salvate.crea, frequenza «subito»: la stessa ricerca
     salvata del sito e di avvisami_auto) e lo dice con un avviso in Studio, col tasto «Non mi serve» (la toglie e per
     30 giorni non la ripropone). Al massimo 1 al giorno e 5 attive per salone. Dopo un «Contatta» la ricerca simile
     si salva subito (stesso tetto di 5 attive).
  2. FATICHE: per argomento (promemoria, appuntamento, scheda, pubblicazione...) si conta quando il titolare fa fatica:
     la stessa cosa chiesta due volte in pochi minuti senza che lo strumento vada a buon fine, errori ripetuti di uno
     strumento, «non funziona» / «come si fa», una finestra aperta e chiusa più volte senza completare (lo dice la
     pagina). Si salva SOLO argomento e conteggio del giorno. Il giorno dopo (mai tra le 22 e le 8): una dritta, nel
     buongiorno e come avviso in Oggi. Una al giorno, mai lo stesso argomento due volte in 14 giorni; si spegne da
     Notifiche > Cosa ricevere > «Consigli di Jarvis».
  3. MEMORIA NEL PROMPT: le ultime ricerche (qui) accanto alle ultime cose fatte (studio_tutto.contesto) e ai fatti
     ricordati (studio_cervello._testo_fatti), con un tetto di caratteri; va nella parte del prompt che cambia, dopo il
     blocco in cache.
Mai numeri di telefono, mai i testi del titolare, né nel database né nei log.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from datetime import datetime, timedelta

from starlette.routing import Route

from . import studio_dati as D

log = logging.getLogger("studio")
JS = "studio_proattivo.js"

VOLTE_MIN = 3                    # la stessa ricerca almeno 3 volte...
FINESTRA_GIORNI = 7              # ...in 7 giorni
DOPPIA_MIN = 30                  # la stessa ricerca rifatta entro 30 minuti conta una volta sola
MAX_GIORNO = 1                   # ricerche salvate da solo per abitudine, al giorno
MAX_ATTIVE = 5                   # ricerche salvate da solo ancora attive, per salone
NON_RIPROPORRE_GIORNI = 30       # dopo «Non mi serve»
TENUTA_GIORNI = 60               # righe più vecchie si cancellano
ORIGINI = ("chat", "filtri", "contatta")
FATICA_MIN = 2                   # segnali di fatica in un giorno perché il giorno dopo arrivi la dritta
FATICA_MAX = 50                  # tetto del conteggio di un giorno (la pagina non lo gonfia)
RIPETE_MIN = 10                  # «la stessa cosa chiesta di nuovo»: entro 10 minuti
DRITTA_OGNI_GIORNI = 14          # mai lo stesso argomento due volte in 14 giorni
CONTESTO_MAX = 700               # caratteri delle ultime ricerche nel prompt


def _AU():
    from . import studio_auto
    return studio_auto


def _RS():
    from . import ricerche_salvate
    return ricerche_salvate


def _annulla(conn) -> None:
    try:
        conn.rollback()
    except Exception:
        pass


# ================================================================== 1. ricerche fatte (solo filtri normalizzati)
_MODELLO_RE = re.compile(r"[A-Za-zÀ-ÿ0-9][A-Za-zÀ-ÿ0-9 .\-+]{0,23}")


def _marche_note() -> dict:
    """norm -> nome come lo scrive il sito, dalle marche che Skovo conosce (anche se oggi non c'è nessuna auto)."""
    out = {}
    try:
        from . import assistente, scovo
        for slug in set(assistente.MAKES.values()) | set(getattr(scovo, "MAKE_NAMES", {}) or {}):
            nome = scovo.make_name(slug)
            if nome:
                out[_AU()._norm(nome)] = nome
        for detto, slug in assistente.MAKES.items():
            out.setdefault(_AU()._norm(detto), scovo.make_name(slug))
    except Exception:
        pass
    return out


def marca_nota(marca, items: list | None = None) -> str | None:
    """La marca solo se è una marca vera (tra le auto del sito o tra quelle che Skovo conosce): mai un testo libero."""
    n = _AU()._norm(marca)
    if not n:
        return None
    for c in items or []:
        if c.get("marca") and _AU()._norm(c["marca"]) == n:
            return str(c["marca"])[:40]
    return _marche_note().get(n)


def modello_pulito(modello, marca: str | None, items: list | None = None) -> str:
    """Il modello come lo scrive il sito se c'è tra le auto; altrimenti solo se è un nome corto di modello (lettere,
    cifre, al massimo 3 parole): una frase intera non diventa mai un modello."""
    t = re.sub(r"\s+", " ", str(modello or "")).strip()
    n = _AU()._norm(t)
    if not n:
        return ""
    for c in items or []:
        if c.get("modello") and _AU()._norm(c["modello"]) == n and (not marca or c.get("marca") == marca):
            return str(c["modello"])[:40]
    if not _MODELLO_RE.fullmatch(t) or len(t.split()) > 3:
        return ""
    return " ".join(p if any(ch.isdigit() for ch in p) or p.isupper() else p.capitalize() for p in t.split())


def chiave_di(marca, modello) -> str:
    return f"{_AU()._norm(marca)}|{_AU()._norm(modello)}"


def _int(v, lo: int, hi: int) -> int | None:
    try:
        x = int(v)
    except (TypeError, ValueError, OverflowError):
        return None
    return x if lo <= x <= hi else None


def normalizza(f: dict | None, items: list | None = None) -> dict | None:
    """Filtri del sito (ricerche_salvate.pulisci_filtri) -> la riga da registrare, o None se non è la ricerca di
    un'auto precisa (serve una marca sola e vera)."""
    f = f if isinstance(f, dict) else {}
    marche = f.get("marche") if isinstance(f.get("marche"), list) else []
    if len(marche) != 1:
        return None
    marca = marca_nota(marche[0], items)
    if not marca:
        return None
    modello = modello_pulito(f.get("modello"), marca, items)
    carb = f.get("carb") if isinstance(f.get("carb"), list) else []
    carb = carb[0] if len(carb) == 1 and carb[0] in _RS().CARB else None
    return {"marca": marca, "modello": modello, "chiave": chiave_di(marca, modello),
            "prezzo_min": _int(f.get("min"), 1, 2_000_000), "prezzo_max": _int(f.get("max"), 1, 2_000_000),
            "anno_min": _int(f.get("annoMin"), 1950, 2100), "anno_max": _int(f.get("annoMax"), 1950, 2100),
            "carburante": carb}


def filtri_come_auto(c: dict) -> dict:
    """I filtri «un'auto così»: stessa marca e modello, anni ±2, prezzo ±20%."""
    anno = _int(c.get("anno"), 1950, 2100)
    p = c.get("prezzo") if isinstance(c.get("prezzo"), (int, float)) and not isinstance(c.get("prezzo"), bool) else 0
    return {"marche": [c.get("marca")] if c.get("marca") else [], "modello": c.get("modello") or "",
            "annoMin": anno - 2 if anno else None, "annoMax": anno + 2 if anno else None,
            "min": int(round(p * 0.8, -2)) or None if p > 0 else None,
            "max": int(round(p * 1.2, -2)) or None if p > 0 else None}


def registra_ricerca(conn, did: int, origine: str, filtri: dict | None, items: list | None = None,
                     adesso: datetime | None = None) -> dict | None:
    """Una ricerca fatta dal salone. Non ferma mai chi la chiama; la stessa ricerca entro 30 minuti conta una volta."""
    if origine not in ORIGINI:
        return None
    try:
        r = normalizza(filtri, items)
        if not r:
            return None
        adesso = adesso or D.ora()
        if conn.execute("SELECT 1 AS x FROM studio_ricerche_fatte WHERE dealer_id=%s AND chiave=%s AND creato > %s "
                        "AND creato <= %s LIMIT 1", (did, r["chiave"], adesso - timedelta(minutes=DOPPIA_MIN), adesso)).fetchone():
            return None
        conn.execute("INSERT INTO studio_ricerche_fatte (dealer_id, origine, chiave, marca, modello, prezzo_min, prezzo_max, "
                     "anno_min, anno_max, carburante, creato) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                     (did, origine, r["chiave"], r["marca"], r["modello"], r["prezzo_min"], r["prezzo_max"], r["anno_min"],
                      r["anno_max"], r["carburante"], adesso))
        conn.commit()
        return r
    except Exception as e:
        _annulla(conn)
        log.info("STUDIO proattivo: ricerca non registrata (%s)", type(e).__name__)
        return None


def _gia_salvata(conn, did: int, marca: str, modello: str) -> bool:
    """C'è già una ricerca salvata simile: stessa marca e stesso modello (o tutta la marca)."""
    N = _AU()._norm
    for r in _RS().elenco(conn, did):
        f = r.get("filtri") or {}
        if any(N(m) == N(marca) for m in f.get("marche") or []) and N(f.get("modello")) in ("", N(modello)):
            return True
    return False


def _attive(conn, did: int) -> int:
    r = conn.execute("SELECT count(*) AS n FROM studio_ricerche_auto a JOIN ricerche_salvate r ON r.id = a.ricerca_id "
                     "AND r.dealer_id = a.dealer_id WHERE a.dealer_id=%s AND a.tolta_il IS NULL", (did,)).fetchone()
    return int((r or {}).get("n") or 0)


def _bloccata(conn, did: int, chiave: str, adesso: datetime) -> bool:
    """Già detta «Non mi serve» (30 giorni) o già salvata da solo negli ultimi 30 giorni (anche se poi l'ha tolta dal
    sito o parlando con Jarvis: non si insiste)."""
    r = conn.execute("SELECT 1 AS x FROM studio_ricerche_auto WHERE dealer_id=%s AND chiave=%s AND "
                     "(non_riproporre_fino > %s OR creato > %s) LIMIT 1",
                     (did, chiave, adesso, adesso - timedelta(days=NON_RIPROPORRE_GIORNI))).fetchone()
    return bool(r)


def _nome_auto(marca: str, modello: str) -> str:
    return " ".join(x for x in (marca, modello) if x)


def _salva(conn, did: int, r: dict, filtri: dict, origine: str, adesso: datetime) -> dict | None:
    """Salva la ricerca sul deal finder (la stessa del sito, frequenza «subito») e la segna come salvata da Jarvis."""
    RS = _RS()
    try:
        s = RS.crea(conn, did, {"filtri": filtri, "frequenza": "subito"})
    except ValueError:                                       # già 20 ricerche salvate: non si insiste
        _annulla(conn)
        return None
    if s.get("gia"):                                         # l'aveva già salvata lui: non diventa «di Jarvis»
        conn.commit()
        return None
    riga = conn.execute("INSERT INTO studio_ricerche_auto (dealer_id, chiave, ricerca_id, origine, nome, creato) "
                        "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
                        (did, r["chiave"], s["id"], origine, s["nome"], adesso)).fetchone()
    conn.commit()
    log.info("STUDIO proattivo: ricerca salvata da solo per il salone %s (%s, %s)", did, origine, r["chiave"])
    return {"id": riga["id"], "ricerca_id": s["id"], "nome": s["nome"], "auto": _nome_auto(r["marca"], r["modello"])}


def _filtri_uniti(righe: list) -> dict:
    """Dalle volte che l'ha cercata: la fascia più larga (se una volta era senza limite, niente limite)."""
    def largo(k, f):
        v = [x.get(k) for x in righe]
        return None if any(x is None for x in v) else f(v)
    carb = {x.get("carburante") for x in righe}
    return _RS().pulisci_filtri({
        "marche": [righe[0]["marca"]], "modello": righe[0]["modello"],
        "min": largo("prezzo_min", min), "max": largo("prezzo_max", max),
        "annoMin": largo("anno_min", min), "annoMax": largo("anno_max", max),
        "carb": [next(iter(carb))] if len(carb) == 1 and None not in carb else []})


def controllo_abitudini(conn, did: int, adesso=None) -> int:
    """Automazioni: la ricerca che torna (3 volte in 7 giorni, senza una ricerca salvata simile) la salva Jarvis e lo
    dice con un avviso. Al massimo 1 al giorno e 5 attive; mai tra le 22 e le 8."""
    adesso = adesso or D.ora()
    if D.in_silenzio(adesso):
        return 0
    AU = _AU()
    try:
        AU.accesso_auto(conn, AU._utente(conn, did))
    except D.Errore:
        return 0
    conn.execute("DELETE FROM studio_ricerche_fatte WHERE dealer_id=%s AND creato < %s", (did, adesso - timedelta(days=TENUTA_GIORNI)))
    t = adesso.astimezone(D.ROMA)
    mezzanotte = datetime(t.year, t.month, t.day, tzinfo=D.ROMA)
    oggi = conn.execute("SELECT count(*) AS n FROM studio_ricerche_auto WHERE dealer_id=%s AND origine='abitudine' AND creato >= %s",
                        (did, mezzanotte)).fetchone()["n"]
    if oggi >= MAX_GIORNO or _attive(conn, did) >= MAX_ATTIVE:
        return 0
    da = adesso - timedelta(days=FINESTRA_GIORNI)
    cand = conn.execute("SELECT chiave, count(*) AS n, max(creato) AS ultimo FROM studio_ricerche_fatte WHERE dealer_id=%s "
                        "AND creato > %s AND creato <= %s AND modello <> '' GROUP BY chiave HAVING count(*) >= %s "
                        "ORDER BY count(*) DESC, max(creato) DESC LIMIT 20", (did, da, adesso, VOLTE_MIN)).fetchall()
    for c in cand:
        if _bloccata(conn, did, c["chiave"], adesso):
            continue
        righe = [dict(x) for x in conn.execute(
            "SELECT marca, modello, prezzo_min, prezzo_max, anno_min, anno_max, carburante FROM studio_ricerche_fatte "
            "WHERE dealer_id=%s AND chiave=%s AND creato > %s AND creato <= %s ORDER BY creato DESC",
            (did, c["chiave"], da, adesso)).fetchall()]
        if not righe or _gia_salvata(conn, did, righe[0]["marca"], righe[0]["modello"]):
            continue
        r = {"chiave": c["chiave"], "marca": righe[0]["marca"], "modello": righe[0]["modello"]}
        s = _salva(conn, did, r, _filtri_uniti(righe), "abitudine", adesso)
        if not s:
            return 0
        n = int(D.avviso(conn, did, "ricerca_auto", f"ricerca_auto:{s['id']}",
                         f"Ho visto che cerchi spesso {s['auto']}: l'ho salvata, ti avviso appena ne esce una",
                         "Se non ti serve, tocca «Non mi serve».",
                         dati={"ricerca_auto": s["id"], "ricerca_id": s["ricerca_id"]}, quando_=adesso))
        conn.commit()
        return n
    return 0


def dopo_contatto(conn, did: int, c: dict, items: list | None = None, adesso: datetime | None = None) -> dict | None:
    """Dopo il tasto «Contatta»: la ricerca (marca, modello, anni ±2, prezzo ±20%) si registra e, se non c'è già una
    ricerca salvata simile, Jarvis la salva da solo. Ritorna {"id", "nome", "frase"} se l'ha salvata."""
    adesso = adesso or D.ora()
    try:
        f = _RS().pulisci_filtri(filtri_come_auto(c))
        registra_ricerca(conn, did, "contatta", f, items, adesso)
        r = normalizza(f, items)
        if not r or not r["modello"]:
            return None
        if _gia_salvata(conn, did, r["marca"], r["modello"]) or _bloccata(conn, did, r["chiave"], adesso) \
                or _attive(conn, did) >= MAX_ATTIVE:
            return None
        s = _salva(conn, did, r, f, "contatta", adesso)
        if not s:
            return None
        return {"id": s["id"], "nome": s["nome"], "frase": "Ti avviso io se ne escono altre così."}
    except Exception as e:
        _annulla(conn)
        log.info("STUDIO proattivo: ricerca dopo il contatto non salvata (%s)", type(e).__name__)
        return None


def non_mi_serve(conn, did: int, a: dict) -> dict:
    """«Non mi serve»: toglie la ricerca salvata da Jarvis e per 30 giorni non la ripropone."""
    rid = D.intero((a or {}).get("id"), "ricerca")
    r = conn.execute("SELECT id, ricerca_id, nome, tolta_il FROM studio_ricerche_auto WHERE id=%s AND dealer_id=%s",
                     (rid, did)).fetchone()
    if not r:
        raise D.Errore("non trovo questa ricerca")
    adesso = D.ora()
    if r.get("ricerca_id"):
        _RS().elimina(conn, did, int(r["ricerca_id"]))
    conn.execute("UPDATE studio_ricerche_auto SET tolta_il=COALESCE(tolta_il, %s), non_riproporre_fino=%s WHERE id=%s AND dealer_id=%s",
                 (adesso, adesso + timedelta(days=NON_RIPROPORRE_GIORNI), rid, did))
    conn.execute("UPDATE studio_avvisi SET letto_il=COALESCE(letto_il, now()) WHERE dealer_id=%s AND chiave=%s",
                 (did, f"ricerca_auto:{rid}"))
    conn.commit()
    return {"ok": True, "tolta": r.get("nome"), "frase": "Tolta. Per un mese non te la ripropongo."}


# ================================================================== 2. fatiche e dritta del giorno dopo
# argomento -> (come lo si dice, come si fa a mano, frase d'esempio per farlo fare a Jarvis)
ARGOMENTI = {
    "promemoria": ("i promemoria", "apri Notifiche, scrivi cosa e quando (ad esempio «alle 17» o «ogni lunedì alle 9») e tocca "
                   "«Ricordamelo»", "ricordami domani alle 9 di chiamare Rossi"),
    "appuntamento": ("gli appuntamenti", "in Agenda tocca «+ Appuntamento», scegli giorno, ora e cliente e salva",
                     "tagliando per Rossi domani alle 9"),
    "scheda": ("le schede di lavoro", "in Officina tocca «Accetta un'auto», metti targa e lavoro da fare e salva: le righe "
               "le aggiungi dopo dalla scheda", "apri una scheda per la Panda di Rossi, tagliando e freni"),
    "pubblicazione": ("la pubblicazione delle auto", "apri l'auto nello Stock, controlla foto, prezzo e descrizione e tocca "
                      "«Pubblica»: scegli i portali e confermi", "pubblica la Golf su tutti i portali"),
    "cliente": ("i clienti", "in Clienti tocca «+ Cliente», metti nome e telefono e salva; per cercarlo scrivi un pezzo "
                "del nome, il telefono o la targa", "salva il cliente Mario Rossi, 333 1234567"),
    "fattura": ("le fatture", "apri la scheda finita e tocca «Fattura»: prima servono i dati fiscali del cliente "
                "(codice fiscale o partita IVA e indirizzo)", "fai la fattura della scheda 12"),
    "messaggio": ("i messaggi ai clienti", "apri il cliente o la scheda e tocca «WhatsApp»: il testo è già pronto, lo "
                  "controlli e lo mandi", "scrivi a Rossi che l'auto è pronta"),
    "ricerca_auto": ("la ricerca delle auto", "in Occasioni scegli marca, modello e prezzo dai filtri, poi tocca «Avvisami "
                     "quando esce un'auto così»", "cercami una Golf diesel sotto 15.000 e avvisami quando esce"),
    "foto": ("le foto delle auto", "apri l'auto nello Stock e tocca «Foto»: le aggiungi, le riordini e scegli la copertina",
             "fammi vedere le foto della Golf"),
    "prezzo": ("i prezzi", "apri l'auto nello Stock, tocca il prezzo, scrivi quello nuovo e salva",
               "metti la Golf a 14.900"),
    "ordine": ("gli ordini dei ricambi", "in Magazzino tocca «Ordina quelli sotto scorta», controlla le quantità e manda "
               "l'ordine al fornitore", "prepara l'ordine dei ricambi sotto scorta"),
    "social": ("i post sui social", "in Social scegli l'auto, controlla testo e foto e tocca «Pubblica» (o scegli giorno e "
               "ora)", "prepara un post per la Golf e pubblicalo domani alle 18"),
    "posta": ("la posta", "in Posta apri l'email, tocca «Rispondi», controlla la bozza e manda",
              "rispondi all'email di Rossi che va bene giovedì"),
}
_DA_STRUMENTO = {
    "promemoria": "promemoria", "promemoria_elenco": "promemoria", "promemoria_togli": "promemoria",
    "crea_appuntamento": "appuntamento", "sposta_appuntamento": "appuntamento", "agenda": "appuntamento",
    "primi_orari_liberi": "appuntamento", "appuntamento_privato": "appuntamento",
    "apri_lavoro": "scheda", "aggiungi_riga": "scheda", "cambia_stato_lavoro": "scheda", "lavoro": "scheda",
    "togli_riga": "scheda", "correggi_riga": "scheda", "pianifica_scheda": "scheda", "annulla_scheda": "scheda",
    "pubblica_auto": "pubblicazione", "prepara_e_pubblica": "pubblicazione", "togli_auto": "pubblicazione",
    "stato_portali": "pubblicazione", "dove_e_pubblicata": "pubblicazione", "aggiungi_auto": "pubblicazione",
    "salva_cliente": "cliente", "cerca_clienti": "cliente", "nuovo_contatto": "cliente", "scheda_cliente": "cliente",
    "fattura_lavoro": "fattura", "fatture": "fattura", "nota_di_credito": "fattura", "segna_pagata": "fattura",
    "messaggio_cliente": "messaggio", "scrivi_su_whatsapp": "messaggio", "serie_whatsapp": "messaggio",
    "contatta_venditore": "messaggio", "sollecito": "messaggio",
    "cerca_affari": "ricerca_auto", "avvisami_auto": "ricerca_auto", "ricerche_salvate": "ricerca_auto",
    "novita_ricerche": "ricerca_auto", "dettaglio_auto": "ricerca_auto", "cerca_germania": "ricerca_auto",
    "foto_auto": "foto", "aggiungi_foto": "foto", "cambia_foto": "foto", "migliora_foto": "foto",
    "cambia_prezzo": "prezzo", "piano_prezzi": "prezzo", "applica_piano": "prezzo",
    "prepara_ordine": "ordine", "invia_ordine": "ordine", "ordine_arrivato": "ordine", "carica_ricambio": "ordine",
    "pubblica_social": "social", "calendario_social": "social", "crea_video_auto": "social", "monta_video": "social",
    "posta": "posta", "rispondi": "posta", "invia_email": "posta", "collega_email": "posta", "collega_gmail": "posta",
}
_DA_PAROLE = [
    ("promemoria", r"\bpromemoria\b|\bricorda(?:mi|melo|rmi|glielo)\b|\bsveglia\b"),
    ("appuntamento", r"\bappuntament\w+|\bagenda\b|\bprenota\w*"),
    ("fattura", r"\bfattur\w+|\bnota\s+di\s+credito\b"),
    ("scheda", r"\bsched[ae]\b|\baccetta\w*\s+(?:un['’]?\s*)?auto\b|\bcommess\w+|\blavor[oi]\s+(?:nuov|apert)\w+"),
    ("pubblicazione", r"\bpubblic\w+|\bportal[ei]\b|\bannunci\w*\b|\bmett\w+\s+online\b"),
    ("social", r"\binstagram\b|\bfacebook\b|\btiktok\b|\bsocial\b|\bpost\b|\breel\b"),
    ("messaggio", r"\bwhats\s*app\b|\bmessaggi\w*\b|\bscriv\w+\s+a\b|\bcontatta\w*\s+(?:il\s+)?venditor\w+"),
    ("posta", r"\be-?mail\b|\bposta\b"),
    ("foto", r"\bfoto\w*\b|\bimmagin\w+"),
    ("prezzo", r"\bprezz\w+|\bribass\w+|\bscont\w+"),
    ("ordine", r"\bordin\w+|\bricamb\w+|\bmagazzino\b|\bscorta\b"),
    ("ricerca_auto", r"\bavvisami\b|\bricerc\w+\s+salvat\w+|\bcerc\w+\s+(?:un['’]?\s*|una\s+|delle\s+)?(?:auto|macchin\w+)\b"),
    ("cliente", r"\bclient\w+|\brubrica\b|\bcontatt\w+"),
]
_PAROLE_RE = [(k, re.compile(p, re.I)) for k, p in _DA_PAROLE]
AIUTO_RE = re.compile(
    r"\bnon\s+(?:funziona|va(?!\s+bene)|parte|riesco|ci\s+riesco|capisco|trovo\s+(?:come|dove)|me\s+l[oa]\s+(?:fa|salva|prende)|so\s+come)\b|"
    r"\bcome\s+(?:si\s+fa|faccio|si\s+(?:imposta|mette|crea|aggiunge|cambia|usa)\w*|devo\s+fare)\b|"
    r"\bnon\s+(?:ha|è|e')\s+(?:funzionato|andat[oa]|partit[oa])\b|\b(?:di\s+nuovo|ancora)\s+(?:errore|niente)\b|"
    r"\bmi\s+d[aà]\s+errore\b|\bperch[eé]\s+non\s+(?:va|funziona|parte|salva|lo\s+fa)\b", re.I)
_ultimo: dict = {}               # salone -> (secondi, argomento, riuscito): solo per «la stessa cosa chiesta di nuovo»
_ultimo_lock = threading.Lock()


def argomento_di(testo: str, strumenti: list | None = None) -> str | None:
    """Di cosa si parlava: prima la parola detta («promemoria»), poi gli strumenti usati. Solo argomenti dell'elenco."""
    t = D._senza_accenti(str(testo or "").lower())
    for k, rx in _PAROLE_RE:
        if rx.search(t):
            return k
    for s in strumenti or []:
        if s in _DA_STRUMENTO:
            return _DA_STRUMENTO[s]
    return None


def segna_fatica(conn, did: int, argomento: str, quante: int = 1, adesso: datetime | None = None) -> bool:
    """Un segnale di fatica: solo argomento e conteggio del giorno (di Roma). Mai il testo."""
    if argomento not in ARGOMENTI or quante < 1:
        return False
    giorno = (adesso or D.ora()).astimezone(D.ROMA).date()
    try:
        conn.execute("INSERT INTO studio_fatiche (dealer_id, giorno, argomento, conteggio) VALUES (%s, %s::date, %s, %s) "
                     "ON CONFLICT (dealer_id, giorno, argomento) DO UPDATE SET "
                     "conteggio = LEAST(studio_fatiche.conteggio + EXCLUDED.conteggio, %s), aggiornato = now()",
                     (did, giorno.isoformat(), argomento, min(int(quante), 5), FATICA_MAX))
        conn.commit()
        return True
    except Exception as e:
        _annulla(conn)
        log.info("STUDIO proattivo: fatica non segnata (%s)", type(e).__name__)
        return False


def dopo_turno(conn, did: int, testo: str, strumenti: list | None = None, errori: int = 0, riuscito: bool = False,
               adesso: datetime | None = None) -> int:
    """Dopo ogni frase detta a Jarvis: ha fatto fatica? Tre segnali (uno ciascuno al massimo):
    - «non funziona», «come si fa», «non riesco»;
    - uno strumento che dà errore;
    - la stessa cosa chiesta di nuovo entro 10 minuti dopo un giro non riuscito.
    Ritorna quanti segnali ha contato. Il testo si guarda e si butta: resta solo l'argomento."""
    ora_s = time.time() if adesso is None else adesso.timestamp()
    with _ultimo_lock:
        prima = _ultimo.get(did)
    recente = prima if prima and 0 <= ora_s - prima[0] <= RIPETE_MIN * 60 else None
    chiede_aiuto = bool(AIUTO_RE.search(D._senza_accenti(str(testo or "").lower())))
    arg = argomento_di(testo, strumenti)
    if not arg and chiede_aiuto and recente:
        arg = recente[1]                                   # «non funziona»: parla di quello di prima
    n = 0
    if arg:
        n += 1 if chiede_aiuto else 0
        n += 1 if errori else 0
        n += 1 if recente and recente[1] == arg and not recente[2] else 0
    with _ultimo_lock:
        if arg:
            _ultimo[did] = (ora_s, arg, bool(riuscito) and not errori and not chiede_aiuto)
        if len(_ultimo) > 5000:
            _ultimo.clear()
    if n:
        segna_fatica(conn, did, arg, n, adesso)
    return n


def segnale_pagina(conn, did: int, a: dict) -> dict:
    """La pagina dice: questa finestra l'ha aperta e chiusa più volte senza completare. Solo l'argomento."""
    arg = str((a or {}).get("argomento") or "")[:40]
    if arg not in ARGOMENTI:
        raise D.Errore("argomento non previsto")
    return {"ok": segna_fatica(conn, did, arg, 1)}


def consigli_accesi(conn, did: int) -> bool:
    """«Niente consigli»: Notifiche > Cosa ricevere > Consigli di Jarvis (acceso se non detto)."""
    try:
        from . import studio_notifiche as N
        return bool(N.preferenze(conn, did)["tipi"].get("consigli", True))
    except Exception:
        _annulla(conn)
        return True


def testo_dritta(argomento: str) -> dict:
    nome, come, esempio = ARGOMENTI[argomento]
    titolo = f"Ieri ho visto che facevi fatica con {nome}"
    testo = f"Si fa così: {come}. Oppure dimmelo e lo faccio io: ad esempio «{esempio}»."
    return {"argomento": argomento, "titolo": titolo, "testo": testo, "frase": f"{titolo}. {testo}", "esempio": esempio}


def dritta_di_oggi(conn, did: int, adesso: datetime | None = None) -> dict | None:
    """La dritta di oggi (una sola): l'argomento su cui IERI ha fatto più fatica (almeno 2 segnali), se non gliel'ho già
    spiegato negli ultimi 14 giorni. Mai tra le 22 e le 8, mai se i consigli sono spenti."""
    adesso = adesso or D.ora()
    if D.in_silenzio(adesso) or not consigli_accesi(conn, did):
        return None
    oggi = adesso.astimezone(D.ROMA).date()
    r = conn.execute("SELECT argomento FROM studio_dritte WHERE dealer_id=%s AND giorno=%s::date", (did, oggi.isoformat())).fetchone()
    if r:
        return testo_dritta(r["argomento"]) if r["argomento"] in ARGOMENTI else None
    ieri = oggi - timedelta(days=1)
    dette = {x["argomento"] for x in conn.execute(
        "SELECT argomento FROM studio_dritte WHERE dealer_id=%s AND giorno > %s::date",
        (did, (oggi - timedelta(days=DRITTA_OGNI_GIORNI)).isoformat())).fetchall()}
    for c in conn.execute("SELECT argomento, conteggio FROM studio_fatiche WHERE dealer_id=%s AND giorno=%s::date AND conteggio >= %s "
                          "ORDER BY conteggio DESC, argomento", (did, ieri.isoformat(), FATICA_MIN)).fetchall():
        if c["argomento"] in ARGOMENTI and c["argomento"] not in dette:
            conn.execute("INSERT INTO studio_dritte (dealer_id, giorno, argomento) VALUES (%s, %s::date, %s) "
                         "ON CONFLICT (dealer_id, giorno) DO NOTHING", (did, oggi.isoformat(), c["argomento"]))
            conn.commit()
            r = conn.execute("SELECT argomento FROM studio_dritte WHERE dealer_id=%s AND giorno=%s::date",
                             (did, oggi.isoformat())).fetchone()
            return testo_dritta(r["argomento"]) if r and r["argomento"] in ARGOMENTI else None
    return None


def controllo_dritta(conn, did: int, adesso=None) -> int:
    """Automazioni: la dritta del giorno dopo come avviso in Oggi (una al giorno: la chiave è il giorno)."""
    adesso = adesso or D.ora()
    d = dritta_di_oggi(conn, did, adesso)
    if not d:
        return 0
    oggi = adesso.astimezone(D.ROMA).date().isoformat()
    n = int(D.avviso(conn, did, "dritta", f"dritta:{oggi}", d["titolo"], d["testo"],
                     dati={"argomento": d["argomento"], "esempio": d["esempio"]}, quando_=adesso))
    conn.commit()
    return n


def passo_giornata(conn, did: int, adesso=None) -> dict | None:
    """Nel «buongiorno» di Jarvis: la stessa dritta, detta a voce (mai tra le 22 e le 8)."""
    d = dritta_di_oggi(conn, did, adesso or D.ora())
    if not d:
        return None
    return {"chiave": "dritta", "frase": d["frase"], "elementi": []}


# ================================================================== 3. memoria nel prompt: le ultime ricerche
def _fascia(r: dict) -> str:
    def e(v):
        return f"{int(v):,}".replace(",", ".") + " €"
    p = (f" tra {e(r['prezzo_min'])} e {e(r['prezzo_max'])}" if r.get("prezzo_min") and r.get("prezzo_max") else
         f" fino a {e(r['prezzo_max'])}" if r.get("prezzo_max") else f" da {e(r['prezzo_min'])}" if r.get("prezzo_min") else "")
    a = (f" {r['anno_min']}-{r['anno_max']}" if r.get("anno_min") and r.get("anno_max") else
         f" dal {r['anno_min']}" if r.get("anno_min") else f" fino al {r['anno_max']}" if r.get("anno_max") else "")
    return (f" {r['carburante']}" if r.get("carburante") else "") + a + p


def contesto(conn, did: int, frase: str = "") -> str:
    """Pezzo del prompt che cambia: cosa ha cercato il salone negli ultimi 7 giorni (le più recenti prima, con quante
    volte) e quali ricerche ho salvato io. Tetto: CONTESTO_MAX caratteri."""
    righe = conn.execute(
        "SELECT marca, modello, prezzo_min, prezzo_max, anno_min, anno_max, carburante, chiave, creato, "
        "count(*) OVER (PARTITION BY chiave) AS volte, row_number() OVER (PARTITION BY chiave ORDER BY creato DESC) AS pos "
        "FROM studio_ricerche_fatte WHERE dealer_id=%s AND creato > now() - make_interval(days => %s) "
        "ORDER BY creato DESC LIMIT 60", (did, FINESTRA_GIORNI)).fetchall()
    voci = []
    for r in righe:
        if int(r["pos"]) != 1 or len(voci) >= 6:
            continue
        v = _nome_auto(r["marca"], r["modello"]) + _fascia(dict(r))
        voci.append(v + (f" ({r['volte']} volte)" if int(r["volte"]) > 1 else ""))
    pezzi = []
    if voci:
        pezzi.append("Ultime ricerche di auto del salone (7 giorni, la più recente prima): " + "; ".join(voci))
    mie = conn.execute("SELECT nome FROM studio_ricerche_auto WHERE dealer_id=%s AND tolta_il IS NULL "
                       "AND creato > now() - interval '30 days' ORDER BY id DESC LIMIT 5", (did,)).fetchall()
    if mie:
        pezzi.append("Ricerche che hai salvato tu da solo per lui: " + "; ".join(str(x["nome"])[:60] for x in mie))
    return "\n".join(pezzi)[:CONTESTO_MAX]


# ================================================================== registro del modulo
def _rotta(fn):
    async def rotta(request):
        from . import studio_api as SA          # qui: studio_api importa i moduli
        return await SA.api(fn)(request)
    return rotta


PROMPT = ("Memoria e iniziativa: nel contesto trovi le ultime cose che hai fatto, i fatti del salone e le ultime ricerche "
          "di auto: usali per capire «quella di ieri», «come l'altra volta», senza richiedere ciò che sai già. Un nome "
          "detto a metà («chiama quelli di Palma») cercalo prima con cerca_clienti (trova anche i nomi a metà o scritti un "
          "po' diversi, es. «Palma Auto») e poi fai la cosa. Se il titolare non riesce a fare una cosa, digli in una riga "
          "come si fa e proponi di farla tu. Le ricerche di auto che tornano spesso le salvi da solo (lo vedi nel contesto): "
          "se dice che una non gli serve, toglila con ricerche_salvate.")
CONTESTO = [contesto]
CONTROLLI = [("abitudini_ricerche", controllo_abitudini), ("dritta", controllo_dritta)]
GIORNATA = [passo_giornata]
ROTTE = [Route("/api/studio/proattivo/non_mi_serve", _rotta(non_mi_serve), methods=["POST"]),
         Route("/api/studio/proattivo/segnale", _rotta(segnale_pagina), methods=["POST"])]
