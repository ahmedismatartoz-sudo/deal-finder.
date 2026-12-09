"""Controllo AI delle auto candidate con Claude, al posto di Jev (13/11, cliente: "niente più Jev").

Stesso compito di pricing/jev.py, stesse uscite: per ogni auto candidata al sito, una volta, l'AI Claude già
configurata (ai/client.py: stessa chiave ANTHROPIC_API_KEY, modello veloce MODEL_FAST, registro ai_usage) guarda le
prime foto e legge l'annuncio e risponde con probabilità 0–1:

    guasto, prezzo_rata, km_credibili, danni_foto, foto_internet, targa_visibile, versione_ok, dati_coerenti,
    truffa, auto_vera (annuncio vero e coerente: serve alle auto con sconto alto), stato 0–4, decisione + confidenza.

La risposta si salva nella STESSA tabella decisione_ai e nello stesso formato di Jev (risposta->'guasto'->>'noul'
ecc.), con fonte='claude': il caricamento del sito (web/app.py) e le regole (web/sito_regole.py, passo "jev" e
"truffa") restano identici, e le decisioni Jev già salvate valgono finché non scadono (prezzo cambiato o 7 giorni).

Differenze volute rispetto a Jev:
  - all'AI NON si danno il nostro mercato, la rivendita né il margine (con Jev la domanda "è una truffa?" era
    circolare: l'auto molto scontata prendeva una truffa alta proprio perché scontata, rapporto 3 §2.4);
  - i confronti si mandano senza prezzi, solo per dire se sono la stessa versione TECNICA (motore, potenza,
    generazione): un allestimento con un altro nome non è una versione diversa;
  - cache per auto + contenuto (testo, dati, foto): se cambia solo il prezzo (al rialzo o in giù fino al 10%) la
    decisione si riusa senza nuova chiamata; vale CONTROLLO_VALIDA_GIORNI (14) giorni;
  - foto a blocchi: si lavora CONTROLLO_PARALLELI auto alla volta, ognuna con al massimo CONTROLLO_FOTO (2) foto
    rimpicciolite a CONTROLLO_FOTO_LATO (512 px, ~260 token l'una) e buttate subito dopo la chiamata.
    CONTROLLO_FOTO_MODO=url manda invece gli indirizzi (li scarica Anthropic: zero memoria, ma foto intere ≈ 1.600
    token l'una); se l'indirizzo non si scarica si riprova in base64 e poi senza foto;
    9/12 (P2): le auto con sconto alto (serve_conferma) hanno 4-6 foto da 768 px (stesso modello, stesse soglie;
    tetto CONTROLLO_FOTO_CONFERMA_MAX_GIORNO chiamate al giorno); quelle rifiutate col metodo di prima solo per
    mancanza di materiale si ricontrollano una volta (CONTROLLO_FOTO_CONFERMA, CONTROLLO_RICONTROLLO_FOTO);
  - 9/12 (P4): la chiave di riuso comprende l'impronta dei confronti giudicati (_conf_imp, CONTROLLO_CONFRONTI_CHIAVE);
  - nessuna chiamata quando il testo e i dati bastano già a togliere l'auto dal sito (segnali duri, solo leasing,
    km o anno fuori regola): scartata_dal_testo.
Priorità: auto nuove, poi prezzo cambiato, poi le altre (sconto alto e margine alto prima); per ultimo il rinnovo
delle decisioni scadute (le vecchie di Jev restano valide sul sito finché il prezzo non cambia).

Spesa (prezzi veri, ai/client.PREZZI): dal 18/11 (cliente: "non voglio budget") NESSUN tetto di spesa né di chiamate
al giorno; restano i limiti tecnici (CONTROLLO_PER_GIRO auto per giro, blocchi paralleli, pause). Ogni chiamata si
registra in ai_usage e si conferma (commit) subito dopo; un'auto che fallisce non
si richiama per 6 ore (niente ripagamenti). Costo misurato sulla richiesta tipo: ~2.400 token in entrata e ~180 in
uscita = ~0,0033 $ per auto con Haiku (1/5 $ per milione). Errori di credito (402/400 credit balance) → pausa di
un'ora; limite (429/529) → pausa di 5 minuti (stessa logica della perizia).

Interruttore: JEV_SOSTITUTO=claude (default) | jev (torna a TypeSafe Jev, pricing/jev.py).
Mai numeri di telefono o email all'AI né nei log.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from . import client as AI

log = logging.getLogger("controllo_auto")

TASK = "controllo_auto"
TASK_RINNOVO = "controllo_auto_rinnovo"   # rinnovi di decisioni scadute (stesso prezzo): tetto proprio del 30%
CHIAVI_P = ("guasto", "prezzo_rata", "km_credibili", "danni_foto", "foto_internet", "targa_visibile", "versione_ok",
            "dati_coerenti", "truffa", "auto_vera")
FOTO_CHIAVI = ("danni_foto", "foto_internet", "targa_visibile")
DECISIONI = ("compra", "tratta", "scarta")
STATO = ["Da riparare o con guasti seri", "Usata con difetti evidenti", "Normale per età e km",
         "Buono stato, curata", "Ottimo stato, tagliandata e documentata"]

SISTEMA = """Sei un commerciante di auto usate italiano esperto: controlli gli annunci di privati e commercianti prima
che un collega vada a vedere l'auto. Ricevi i dati dell'annuncio, il testo, alcune foto e (se ci sono) le versioni
delle auto usate per il confronto e i rischi trovati da un perito. NON ti diamo il valore di mercato: il prezzo lo
controlliamo noi con i nostri dati. Un prezzo basso, da solo, NON è un segnale di truffa.

Per ogni domanda rispondi con una probabilità da 0 a 1 (0 = sicuramente no, 1 = sicuramente sì; 0.5 = non si capisce).
- guasto: il testo dice che l'auto non è marciante, ha guasti a motore/cambio/frizione, spie accese, danni da riparare,
  è venduta per ricambi o "così com'è"?
- prezzo_rata: il prezzo indicato NON è il prezzo intero (rata mensile, anticipo, "a partire da", permuta obbligatoria,
  prezzo finto)?
- km_credibili: i km sono credibili per l'anno e per il testo (non un errore di battitura, non un valore finto tipo
  1.000 o 19.999, non in contraddizione con la descrizione)?
- danni_foto: nelle foto si vedono danni evidenti (carrozzeria rotta o ammaccata, vetri rotti, airbag esplosi, ruggine
  forte, auto incidentata)? null se non ci sono foto.
- foto_internet: le foto sono di catalogo/pubblicità, di un'auto diversa da quella dell'annuncio, o con il marchio di un
  ALTRO sito/venditore? (Foto fatte bene da un concessionario con il suo logo o un salone: rispondi basso.) null senza foto.
- targa_visibile: in almeno una foto la targa è leggibile? null senza foto.
- versione_ok: le auto del confronto sono la stessa auto TECNICA (stesso modello, stessa generazione, stesso motore e
  potenza simile, stesso tipo di alimentazione)? Un allestimento con un altro nome (es. Pop/Lounge, Business/Executive,
  Trendline/Highline) NON è una versione diversa: conta solo motore, potenza, generazione. null se non ti diamo confronti.
- dati_coerenti: anno, km, alimentazione, cambio, potenza e testo sono coerenti tra loro e con le foto?
- truffa: ci sono segnali di truffa (caparra o pagamento prima di vedere l'auto, auto o venditore all'estero,
  spedizione, testo generico o copiato, foto che non c'entrano, dati incoerenti)? Il prezzo basso NON conta.
- auto_vera: l'annuncio descrive un'auto vera, davvero in vendita qui, con foto, testo e dati coerenti con marca,
  modello e anno dichiarati (nessun segno di annuncio finto o "esca")?
- stato: da 0 a 4 (0 da riparare, 1 difetti evidenti, 2 normale, 3 buono e curato, 4 ottimo e documentato).
- decisione: "compra" (auto in ordine, da andare a vedere), "tratta" (qualcosa da verificare), "scarta" (SOLO per un
  problema serio che la rende non comprabile: non marciante, guasto grave, incidentata non dichiarata, annuncio finto).
  Il prezzo non decide la decisione. "confidenza": quanto sei sicuro della decisione (0-1).
- note: al massimo 120 caratteri, in italiano, senza numeri di telefono o nomi.

Non inventare nulla: usa solo testo, dati e foto. RISPONDI SOLO CON QUESTO JSON:
{"guasto": p, "prezzo_rata": p, "km_credibili": p, "danni_foto": p|null, "foto_internet": p|null,
 "targa_visibile": p|null, "versione_ok": p|null, "dati_coerenti": p, "truffa": p, "auto_vera": p, "stato": 0-4,
 "decisione": "compra"|"tratta"|"scarta", "confidenza": p, "note": str}"""


class ControlloNonValido(ValueError):
    pass


class FotoNonScaricabili(ControlloNonValido):
    """17/11: nessuna foto mandabile per un'auto che senza foto viste non può entrare: niente chiamata, niente spesa."""


# ------------------------------------------------------------------ interruttori
def _env(nome: str, default: str) -> str:
    return os.environ.get(nome, default)


def n_foto() -> int:
    return max(0, int(_env("CONTROLLO_FOTO", "2")))


def modo_foto() -> str:
    m = _env("CONTROLLO_FOTO_MODO", "base64").strip().lower()
    return m if m in ("base64", "url", "0") else "base64"


def valida_giorni() -> int:
    return int(_env("CONTROLLO_VALIDA_GIORNI", "14"))


# 9/12 (P2, analisi 4 §1.2): le auto con sconto alto che il sito ammette solo con la conferma dell'AI (serve_conferma)
# al PRIMO controllo avevano 2 foto da 512 px: con così poco materiale il modello veloce rispondeva spesso "non si
# capisce" (0,5), che per lo sconto alto vale "no". Ora 4-6 foto da 768 px, STESSO modello veloce, STESSE soglie
# (sito_regole.sconto_confermato_ai non cambia): solo più materiale da guardare. Tetto di chiamate al giorno con il
# metodo nuovo (costo ~0,008 $ l'una invece di ~0,0033 $); oltre il tetto si torna al metodo di prima.
# Interruttore: CONTROLLO_FOTO_CONFERMA=0 → come prima (2 foto da 512 px per tutte).
METODO_CONFERMA = "foto_conferma"          # segno nella risposta salvata (decisione_ai.risposta->>'_metodo')


def foto_conferma_attiva() -> bool:
    return _env("CONTROLLO_FOTO_CONFERMA", "1") != "0" and not foto_spente()


def n_foto_conferma() -> int:
    """Foto per il primo controllo delle auto con sconto alto: tra 4 e 6 (default 6), mai meno di CONTROLLO_FOTO."""
    try:
        n = int(float(_env("CONTROLLO_FOTO_CONFERMA_N", "6")))
    except ValueError:
        n = 6
    return max(n_foto(), min(6, max(4, n)))


def lato_conferma() -> int:
    try:
        return max(256, int(float(_env("CONTROLLO_FOTO_CONFERMA_LATO", "768"))))
    except ValueError:
        return 768


def max_giorno_conferma() -> int:
    """Chiamate al giorno con il metodo nuovo (ora di Roma), per il costo. 0 = metodo nuovo mai usato."""
    try:
        return max(0, int(float(_env("CONTROLLO_FOTO_CONFERMA_MAX_GIORNO", "300"))))
    except ValueError:
        return 300


def ricontrollo_foto_attivo() -> bool:
    """9/12 (P2): le auto con sconto alto già controllate col metodo di prima e non confermate SOLO per mancanza di
    materiale (motivi_materiale) si ricontrollano UNA volta col metodo nuovo. CONTROLLO_RICONTROLLO_FOTO=0 = mai."""
    return _env("CONTROLLO_RICONTROLLO_FOTO", "1") != "0" and foto_conferma_attiva()


def n_foto_lette() -> int:
    """Foto da leggere dal database (AUTO_SQL): quelle del metodo nuovo se acceso. L'impronta usa sempre le prime
    n_foto() (impronta_auto): le decisioni già salvate restano riusabili come prima."""
    return n_foto_conferma() if foto_conferma_attiva() else n_foto()


# 9/12 (P4/T5, analisi 4 §2): il giudizio versione_ok si dà sui confronti di QUEL momento, ma la decisione si riusava
# (prezzo cambiato fino al 10%, rinnovo "inutile", stesso prezzo per 14 giorni) anche dopo una nuova valutazione con
# confronti diversi: il sito usava il margine dei confronti nuovi con il giudizio sui confronti vecchi. Ora l'impronta
# dei confronti mandati all'AI (_conf_imp, calcolata da Postgres: IMP_CONFRONTI_SQL) si salva con la decisione e fa
# parte della chiave di riuso. Interruttore: CONTROLLO_CONFRONTI_CHIAVE=0 → come prima.
def chiave_confronti_attiva() -> bool:
    return _env("CONTROLLO_CONFRONTI_CHIAVE", "1") != "0"


def riconfronto_per_giro() -> int:
    """Al massimo tante decisioni "versioni molto diverse" allo stesso prezzo da rifare per giro (confronti cambiati)."""
    try:
        return max(0, int(float(_env("CONTROLLO_RICONFRONTO_PER_GIRO", "10"))))
    except ValueError:
        return 10


def versione_forte() -> float:
    """Stessa soglia del sito (Regole.jev_versione_forte): sotto = "versioni molto diverse"."""
    from ..web.sito_regole import Regole
    return float(Regole.da_env().jev_versione_forte)


def imp_confronti_sql(dati: str) -> str:
    """Impronta (md5) dei confronti mandati all'AI, calcolata da Postgres sulla colonna jsonb `dati` della valutazione:
    solo i campi che vedono l'AI (versione, anno, kW, cambio, km) delle prime %(nconf)s righe, nell'ordine. Un cambio
    dei soli prezzi dei confronti non la cambia. Sempre da Postgres (mai da Python): stessa scrittura dei numeri."""
    return ("md5(COALESCE((SELECT string_agg(concat_ws('|', COALESCE(e->>'versione', ''), COALESCE(e->>'anno', ''), "
            "COALESCE(e->>'kw', ''), COALESCE(e->>'cambio', ''), COALESCE(e->>'km', '')), '#' ORDER BY n) "
            f"FROM jsonb_array_elements(CASE WHEN jsonb_typeof({dati}->'confronti') = 'array' THEN {dati}->'confronti' "
            "ELSE '[]'::jsonb END) WITH ORDINALITY AS t(e, n) WHERE n <= %(nconf)s), ''))")


def attiva() -> bool:
    return AI.available() and AI.provider() == "anthropic"


# ------------------------------------------------------------------ testo per l'AI (nessun dato personale)
_RE_TEL = re.compile(r"(?<!\d)(?:\+?\d[\s.\-/]?){8,13}\d(?!\d)")


def _senza_dati_personali(testo: str) -> str:
    try:
        from ..web import scovo
        testo = scovo.RE_MOBILE.sub("[numero]", testo)
    except Exception:
        pass
    testo = _RE_TEL.sub("[numero]", testo)
    return re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[email]", testo)


def _t(s, n: int) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()[:n]


def testo_max() -> int:
    """Caratteri del testo dell'annuncio mandati all'AI. 17/11 (giudice): resta 1.800 come prima: un guasto o un
    "per ricambi" scritto in fondo non deve sparire per risparmiare pochi token (precisione prima del costo)."""
    return max(300, int(_env("CONTROLLO_TESTO_MAX", "1800")))


def confronti_max() -> int:
    """Righe di confronto mandate. 17/11 (giudice): restano 10 come prima (versione_ok decide jev e margine)."""
    return max(1, int(_env("CONTROLLO_CONFRONTI_MAX", "10")))


def testo_richiesta(r: dict, confronti: list[dict] | None = None, perizia: dict | None = None,
                    foto: int = 0) -> str:
    descr = _t(_senza_dati_personali(str(r.get("description") or "")[:6000]), testo_max())
    titolo = _t(_senza_dati_personali(str(r.get("title") or "")), 160)
    righe = [
        "ANNUNCIO",
        f"titolo: {titolo or '-'}",
        f"marca: {r.get('make') or '-'} | modello: {r.get('model') or '-'} | versione: "
        f"{_t(_senza_dati_personali(str(r.get('version_raw') or '')), 80) or '-'}",
        f"anno: {r.get('year') or '-'} | km: {r.get('mileage_km') if r.get('mileage_km') is not None else '-'} | "
        f"alimentazione: {r.get('fuel') or '-'} | cambio: {r.get('gearbox') or '-'} | potenza: "
        f"{str(r.get('power_kw')) + ' kW' if r.get('power_kw') else '-'}",
        f"prezzo chiesto: {r.get('price_eur') or '-'} € | venditore: {r.get('seller_type') or 'privato'} | "
        f"sito: {r.get('source') or '-'} | provincia: {r.get('province') or '-'} | foto nell'annuncio: {int(r.get('n_foto') or 0)}",
        f"testo: {descr or '-'}",
        "",
    ]
    conf = [c for c in (confronti or []) if isinstance(c, dict)][:confronti_max()]
    if conf:
        righe.append(f"VERSIONI DELLE AUTO USATE PER IL CONFRONTO ({len(conf)}, senza prezzi)")
        for i, c in enumerate(conf, 1):
            righe.append(f"{i}. versione {_t(_senza_dati_personali(str(c.get('versione') or '')), 40) or '?'} | anno {c.get('anno') or '?'} | "
                         f"kW {c.get('kw') or '?'} | cambio {c.get('cambio') or '?'} | km {c.get('km') if c.get('km') is not None else '?'}")
    else:
        righe.append("CONFRONTI: nessuno (versione_ok = null)")
    if perizia:
        rischi = "; ".join(f"{x.get('tipo')} ({x.get('gravita')}): {_t(x.get('nota'), 120)}"
                           for x in (perizia.get("rischi") or [])[:5] if isinstance(x, dict))
        righe += ["", f"PERIZIA GIÀ FATTA: giudizio {perizia.get('giudizio') or '?'}; rischi: {rischi or 'nessuno'}"]
    righe += ["", f"FOTO ALLEGATE: {foto}" + (" (danni_foto, foto_internet, targa_visibile = null)" if not foto else "")]
    return "\n".join(righe)


# ------------------------------------------------------------------ risposta
def _p(v, campo: str, nullo: bool) -> float | None:
    if v is None:
        if nullo:
            return None
        raise ControlloNonValido(f"{campo} mancante")
    if isinstance(v, bool):
        return 1.0 if v else 0.0
    try:
        x = float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        raise ControlloNonValido(f"{campo} non numerico")
    if not 0 <= x <= 1:
        raise ControlloNonValido(f"{campo} fuori da 0-1")
    return round(x, 3)


def valida(d, con_foto: bool, con_confronti: bool) -> dict:
    """Schema rigido; solleva ControlloNonValido. Senza foto le domande sulle foto valgono null (mai inventate)."""
    if not isinstance(d, dict):
        raise ControlloNonValido("non è un oggetto JSON")
    out = {}
    for k in CHIAVI_P:
        nullo = k in FOTO_CHIAVI or k == "versione_ok"
        out[k] = _p(d.get(k), k, nullo)
    if not con_foto:
        for k in FOTO_CHIAVI:
            out[k] = None
    if not con_confronti:
        out["versione_ok"] = None
    dec = str(d.get("decisione") or "").strip().lower()
    if dec not in DECISIONI:
        raise ControlloNonValido(f"decisione non ammessa: {dec[:20]}")
    out["decisione"] = dec
    out["confidenza"] = _p(d.get("confidenza"), "confidenza", True)
    try:
        st = float(d.get("stato")) if d.get("stato") is not None else None
    except (TypeError, ValueError):
        st = None
    out["stato"] = None if st is None else max(0.0, min(4.0, st))
    out["note"] = _t(_senza_dati_personali(str(d.get("note") or "")[:500]), 160)
    return out


def in_risposta(x: dict, modello: str) -> dict:
    """Formato di decisione_ai.risposta uguale a Jev (answers): il sito lo legge senza cambiare nulla."""
    risp = {k: {"type": "noul", "noul": x.get(k)} for k in CHIAVI_P}
    risp["decisione"] = {"type": "choice", "choice": x["decisione"], "confidence": x.get("confidenza"),
                         "probabilities": {x["decisione"]: x.get("confidenza")}}
    risp["stato"] = {"type": "score", "score": x.get("stato")}
    risp["_fonte"] = "claude"
    risp["_modello"] = modello
    risp["_note"] = x.get("note") or ""
    return risp


# ------------------------------------------------------------------ cache per auto + contenuto
def impronta(r: dict, foto_src: list[str]) -> str:
    """Contenuto che decide le risposte (non il prezzo): testo, dati dell'auto, foto."""
    parti = [str(r.get(k) or "") for k in ("title", "description", "version_raw", "year", "mileage_km", "fuel",
                                            "gearbox", "power_kw", "seller_type")]
    parti += list(foto_src or [])
    return hashlib.sha1("\x1f".join(parti).encode("utf-8", "ignore")).hexdigest()[:20]


def scaduta(d_at, giorni: int | None = None) -> bool:
    """15/11 (giudice A6): decisione più vecchia di CONTROLLO_VALIDA_GIORNI giorni (None = data sconosciuta: no)."""
    if d_at is None:
        return False
    from datetime import datetime, timedelta, timezone
    if isinstance(d_at, str):
        try:
            d_at = datetime.fromisoformat(d_at.replace("Z", "+00:00"))
        except ValueError:
            return False
    if d_at.tzinfo is None:
        d_at = d_at.replace(tzinfo=timezone.utc)
    return d_at <= datetime.now(timezone.utc) - timedelta(days=valida_giorni() if giorni is None else giorni)


def riusabile(d_prezzo, d_impronta, prezzo, imp: str, d_at=None, confronti_diversi: bool = False) -> bool:
    """Decisione Claude già fatta sullo stesso contenuto: si riusa se il prezzo è salito o sceso al massimo del 10%
    (un calo forte si ricontrolla: può essere un prezzo esca). 15/11 (giudice A6): mai una decisione scaduta
    (d_at più vecchia di valida_giorni()): quella si rinnova (classe 3, quota dei rinnovi).
    9/12 (P4): mai una decisione presa con confronti diversi da quelli di oggi (confronti_cambiati)."""
    if not d_impronta or d_impronta != imp or not d_prezzo or not prezzo or scaduta(d_at) or confronti_diversi:
        return False
    return float(prezzo) >= 0.9 * float(d_prezzo)


def confronti_cambiati(r: dict) -> bool:
    """9/12 (P4): la decisione Claude è stata presa su confronti diversi da quelli della valutazione di oggi.
    r: riga di CAND_SQL (conf_imp = impronta dei confronti di oggi, d_conf_imp = quella salvata con la decisione,
    d_versione_ok). Le decisioni di prima del 9/12 non hanno l'impronta: per non ripagarle tutte, si considerano
    cambiate solo quelle con "versioni molto diverse" (versione_ok sotto la soglia del sito), le sole per cui il
    giudizio sui confronti vecchi toglie l'auto. Interruttore spento o impronta di oggi sconosciuta: False."""
    if not chiave_confronti_attiva() or r.get("d_fonte") != "claude" or not r.get("conf_imp"):
        return False
    if r.get("d_conf_imp"):
        return r["d_conf_imp"] != r["conf_imp"]
    v = r.get("d_versione_ok")
    return v is not None and float(v) < versione_forte()


def riconfronto(r: dict) -> bool:
    """Decisione allo stesso prezzo, valida, da rifare SOLO perché i confronti sono cambiati (quota per giro)."""
    if r.get("d_fonte") != "claude" or r.get("d_prezzo") is None or r.get("price_eur") is None:
        return False
    if int(r["d_prezzo"]) != int(r["price_eur"]) or scaduta(r.get("d_at")):
        return False
    return confronti_cambiati(r)


MAX_TENTATIVI_FOTO = 3        # decisioni salvate senza foto viste (auto CON foto): al massimo 3, poi vale com'è
ORE_RIPROVA_FOTO = 6


def senza_foto_da_rifare(r: dict) -> bool:
    """15/11 (giudice A1): decisione Claude salvata SENZA foto viste (download fallito o modo "0") per un'auto che ha
    foto: non si riusa e non è definitiva finché non si arriva a MAX_TENTATIVI_FOTO tentativi (d_senza_foto e
    d_tentativi_foto da CAND_SQL). Le auto senza foto (n_foto = 0) restano come prima. Con le foto spente
    (CONTROLLO_FOTO=0 o CONTROLLO_FOTO_MODO=0) riprovare non serve: False."""
    if foto_spente():
        return False
    return bool(r.get("d_senza_foto")) and int(r.get("d_tentativi_foto") or 1) < MAX_TENTATIVI_FOTO


def foto_spente() -> bool:
    return n_foto() == 0 or modo_foto() == "0"


def senza_foto_per_giro() -> int:
    """15/11 (giudice, ricontrollo A1): al massimo tante decisioni "senza foto" da rifare per giro (l'arretrato delle
    decisioni di prima senza _foto non deve prendersi il giro): il resto aspetta il giro dopo."""
    return max(0, int(_env("CONTROLLO_SENZA_FOTO_PER_GIRO", "10")))


# ------------------------------------------------------------------ foto
def blocchi_foto(fonti: list[str], modo: str | None = None, http=None, quante: int | None = None,
                 lato: int | None = None) -> list[dict]:
    """9/12 (P2): quante/lato per il metodo delle auto con sconto alto (None = CONTROLLO_FOTO e CONTROLLO_FOTO_LATO)."""
    modo = modo or modo_foto()
    out = []
    if modo == "0":
        return out
    uniche = list(dict.fromkeys(f for f in (fonti or []) if f))      # 17/11: la stessa foto due volte non si paga
    lato = lato or int(_env("CONTROLLO_FOTO_LATO", "512"))
    for src in uniche[:n_foto() if quante is None else quante]:
        b = AI.image_url_block(src) if modo == "url" else AI.image_block(src, http=http, side=lato)
        if b:
            out.append(b)
    return out


# ------------------------------------------------------------------ chiamata
def _chiama_claude(testo: str, foto: list[dict]):
    """(json, token_in, token_out, modello). L'AIResult non serve: la spesa la registra chi chiama."""
    # 8/12: con una foto che non è dell'auto il modello scriveva prima un commento e la risposta si troncava a 350 token
    # (13 controlli persi il 7-8/12): più spazio e la richiesta esplicita di cominciare dal JSON
    testo = testo + "\n\nRispondi SOLO con l'oggetto JSON, senza testo prima o dopo (anche se le foto non sono dell'auto)."
    kwargs = dict(model=AI.MODEL_FAST, max_tokens=int(_env("CONTROLLO_MAX_TOKENS", "700")), system=SISTEMA,
                  messages=[{"role": "user", "content": [*foto, {"type": "text", "text": testo}]}])
    resp = AI.crea(**kwargs)
    text = "".join(getattr(b, "text", "") for b in resp.content if getattr(b, "type", "") == "text")
    u = resp.usage
    try:
        dati = AI.extract_json(text)
    except Exception as e:
        # pagata comunque: chi chiama registra i token e scarta la risposta. 17/11: l'inizio del testo nel log (senza
        # numeri né email) per capire perché non è JSON (rifiuto, testo libero, troncata)
        dati = ControlloNonValido(f"{e} [{getattr(resp, 'stop_reason', '')}] {_t(_senza_dati_personali(text), 70)!r}")
    return dati, int(u.input_tokens or 0), int(u.output_tokens or 0), AI.MODEL_FAST


def errore_scarico_foto(e) -> bool:
    """22/11: il 400 di Anthropic "Unable to download the file. Please verify the URL and try again." (una foto mandata
    per indirizzo non è più scaricabile: annuncio tolto, foto scaduta). Si legge il messaggio dal corpo strutturato e
    dal testo dell'eccezione; se lo stato HTTP si conosce deve essere 400."""
    from . import perizia as PER
    st = PER._status(e)
    if st is not None and st != 400:
        return False
    body = getattr(e, "body", None)
    err = body.get("error") if isinstance(body, dict) else None
    msg = (err.get("message") if isinstance(err, dict) else "") or ""
    return "unable to download the file" in f"{msg} {e}".lower()


def controlla(r: dict, fonti_foto: list[str], confronti=None, perizia=None, chiama=None, http=None,
              paga=None, serve_foto: bool = False, metodo: str | None = None) -> dict:
    """Un controllo con ripieghi sulle foto. Ritorna {"x": risposta validata | None, "errore": eccezione | None,
    "token": [(in, out, modello), ...], "foto": n}. `paga(token_in, token_out, modello)` si chiama SUBITO dopo ogni
    chiamata riuscita (registrazione e commit della spesa, anche se poi la risposta non è valida).
    17/11 (notte-03) serve_foto: auto con sconto alto, che il sito ammette solo con le foto viste dall'AI
    (sito_regole.sconto_confermato_ai): mai la chiamata senza foto (pagata e inutile); se le foto in base64 non si
    scaricano si prova a mandare gli indirizzi; se non va nessun modo: FotoNonScaricabili, nessuna spesa.
    22/11 (ripiego foto): se Anthropic non riesce a scaricare una foto mandata per indirizzo (errore_scarico_foto) si
    ripete UNA volta con le foto scaricate da noi (base64, saltando quelle che non si scaricano; la chiamata rifiutata
    non si paga, quella ripetuta passa da `paga` come le altre). Se nemmeno noi ne scarichiamo una: con serve_foto è
    FotoNonScaricabili (come senza foto, non l'errore 400), senza serve_foto la chiamata senza foto di sempre.
    9/12 (P2) metodo=METODO_CONFERMA: n_foto_conferma() foto da lato_conferma() px (stesso modello, stesse domande);
    la risposta porta il segno _metodo. Altrimenti come prima: n_foto() foto da CONTROLLO_FOTO_LATO."""
    chiama = chiama or _chiama_claude
    token: list = []
    nuovo = metodo == METODO_CONFERMA
    quante = n_foto_conferma() if nuovo else n_foto()
    lato = lato_conferma() if nuovo else None
    modi = [modo_foto()] if fonti_foto and n_foto() else ["0"]
    if serve_foto:
        if modi[0] == "0":
            return {"x": None, "errore": FotoNonScaricabili("sconto alto senza foto: nessuna chiamata"),
                    "token": token, "foto": 0}
        modi += ["base64" if modi[0] == "url" else "url"]
    elif modi[0] == "url":
        modi += ["base64", "0"]
    elif modi[0] == "base64":
        modi += ["0"]
    ultimo = None
    scarico = None                                # 22/11: il 400 "Unable to download the file" (foto per indirizzo)
    b64_ok = None                                 # foto scaricate da noi (None = base64 non ancora provato)
    provate = min(len(dict.fromkeys(f for f in (fonti_foto or []) if f)), quante)
    for m in modi:
        foto = blocchi_foto(fonti_foto, m, http=http, quante=quante, lato=lato) if m != "0" else []
        if m == "base64":
            b64_ok = len(foto)
            if scarico is not None:
                _log_ripiego(r, b64_ok, provate)
        if m != "0" and not foto:
            continue                              # nessuna foto scaricabile in questo modo: si passa al prossimo
        n_mandate = len(foto)                     # 17/11 (giudice): foto davvero mandate (doppie tolte)
        testo = testo_richiesta(r, confronti, perizia, foto=n_mandate)
        try:
            dati, tin, tout, modello = chiama(testo, foto)
        except Exception as e:
            if foto and AI.errore_immagine(e) and not _tipo_errore(e):
                ultimo = e
                if m == "url" and errore_scarico_foto(e):
                    scarico = e
                    if b64_ok is not None:        # base64 già provato prima (nessuna foto scaricata da noi)
                        _log_ripiego(r, b64_ok, provate)
                continue                          # foto rifiutata: stesso controllo con le foto in un altro modo
            return {"x": None, "errore": e, "token": token, "foto": len(foto)}
        finally:
            foto = None                           # la memoria delle foto si libera subito
        token.append((tin, tout, modello))
        if paga is not None:
            paga(tin, tout, modello)
        if isinstance(dati, Exception):
            return {"x": None, "errore": ControlloNonValido(f"risposta non leggibile: {str(dati)[:170]}"),
                    "token": token, "foto": 0}
        try:
            x = valida(dati, con_foto=m != "0", con_confronti=bool(confronti))
        except ControlloNonValido as e:
            return {"x": None, "errore": e, "token": token, "foto": 0}
        x["_foto"] = 0 if m == "0" else n_mandate
        x["_modello"] = modello
        if nuovo and x["_foto"]:
            x["_metodo"] = METODO_CONFERMA            # 9/12 (P2): controllo fatto con il metodo nuovo (una volta basta)
        return {"x": x, "errore": None, "token": token, "foto": x["_foto"]}
    if serve_foto and ultimo is None:
        return {"x": None, "errore": FotoNonScaricabili("foto non scaricabili: nessuna chiamata"), "token": token,
                "foto": 0}
    if serve_foto and scarico is not None and ultimo is scarico and not b64_ok:
        # 22/11: né Anthropic né noi scarichiamo una foto: come "senza foto" (non confermata, si riprova tra 6 ore)
        return {"x": None, "errore": FotoNonScaricabili("foto non scaricabili (né per indirizzo né da noi): nessuna "
                                                        "chiamata pagata"), "token": token, "foto": 0}
    return {"x": None, "errore": ultimo or ControlloNonValido("nessun modo di mandare la richiesta"), "token": token,
            "foto": 0}


def _log_ripiego(r: dict, ok: int, provate: int) -> None:
    log.warning("CONTROLLO_AI %s ripiego_base64 foto_ok=%d foto_saltate=%d", (r or {}).get("id"), ok,
                max(0, provate - ok))


def _tipo_errore(e) -> str | None:
    from . import perizia as PER
    return PER.tipo_errore(e)


# ------------------------------------------------------------------ database
_COLONNE_FATTE = {"ok": False}


def assicura_colonne(conn) -> None:
    """Le colonne di migrazione 052 (fonte, impronta), una volta per processo (se la migrazione non è ancora passata)."""
    if _COLONNE_FATTE["ok"]:
        return
    n = conn.execute("SELECT count(*) AS n FROM information_schema.columns WHERE table_name = 'decisione_ai' "
                     "AND column_name IN ('fonte', 'impronta')").fetchone()["n"]
    if int(n or 0) < 2:                    # ALTER solo se servono (prende un blocco sulla tabella)
        conn.execute("ALTER TABLE decisione_ai ADD COLUMN IF NOT EXISTS fonte TEXT, ADD COLUMN IF NOT EXISTS impronta TEXT")
    conn.commit()
    _COLONNE_FATTE["ok"] = True


_CAND_INIZIO = """
WITH cand AS (
  SELECT ta.listing_id AS id FROM top_auto ta
  UNION
  SELECT vp.listing_id FROM valutazioni_policy vp
  WHERE vp.computed_at > now() - interval '12 hours' AND vp.margine IS NOT NULL
    AND (vp.margine >= %(quota)s * COALESCE(NULLIF(vp.dati->>'soglia', '')::int, 1500)
         OR (vp.categoria = 'dati_insufficienti' AND vp.dati::text LIKE '%%sotto la mediana%%'))"""
# 13/11 (giudice N4): le auto con una stima di ripiego VALIDA (stesso prezzo, nessuna valutazione più nuova, margine
# di ripiego almeno al minimo) senza controllo AI non vanno sul sito: entrano tra le candidate. (N14) dati->'soglia' è
# già la soglia del sito per quel prezzo: la valutazione la calcola con scovo.soglia(prezzo) (valutazione.soglia_fn) e
# qui il prezzo è lo stesso
_CAND_RIPIEGO = """
  UNION
  SELECT rp.listing_id FROM ripiego_prudente rp
  JOIN listings l2 ON l2.id = rp.listing_id AND l2.price_eur = rp.prezzo
  JOIN LATERAL (SELECT dati, computed_at FROM valutazioni_policy v WHERE v.listing_id = rp.listing_id
                ORDER BY v.computed_at DESC LIMIT 1) v2 ON v2.computed_at <= rp.valutazione_at
  WHERE rp.stima IS NOT NULL
    AND (rp.pv->>'margine')::int >= COALESCE(NULLIF(v2.dati->>'soglia', '')::int, 1500)"""
# 13/11 sera (ramo diesel70, giudice M2): i diesel candidati al diesel in più del sito (DIESEL_EXTRA: commercianti
# delle province entro 100 km, dal 2015, ≤ 150.000 km, margine ≥ soglia) senza decisione Claude entrano nella coda
# (anche con una decisione Jev valida: il sito per loro vuole quella di Claude), con la priorità delle auto nuove.
# Stesso tetto giornaliero, budget e dosaggio del giro: cambia solo chi è in coda.
# 15/11 (giudice A1): decisione Claude salvata senza foto viste per un'auto che ha foto. "_foto" (foto mandate) si salva
# nella risposta dal 15/11; per le decisioni di prima: danni_foto e foto_internet entrambi null
_SENZA_FOTO = """(d.fonte = 'claude' AND EXISTS (SELECT 1 FROM listing_photos p WHERE p.listing_id = l.id)
        AND CASE WHEN d.risposta->>'_foto' IS NOT NULL THEN (d.risposta->>'_foto')::int = 0
                 ELSE d.risposta->'danni_foto'->>'noul' IS NULL AND d.risposta->'foto_internet'->>'noul' IS NULL END)"""
_TENTATIVI_FOTO = "COALESCE(NULLIF(d.risposta->>'_tentativi_foto', '')::int, 1)"
# 9/12 (P2): auto con sconto alto già controllata col metodo di prima (nessun _metodo) e non confermata solo per
# mancanza di materiale (la lista ricontrollo_ids la fa coda_dal_sito, con motivi_materiale): UNA volta col metodo
# nuovo. Non se ha già avuto la seconda verifica (ok o non pulita: ha già visto più foto col modello migliore).
_RICONTROLLO = """(c.id = ANY(%(ricontrollo_ids)s::bigint[]) AND d.fonte = 'claude' AND d.prezzo = l.price_eur
        AND d.risposta->>'_metodo' IS NULL AND d.risposta->'guasto' IS NOT NULL
        AND COALESCE(d.risposta->'_verifica'->>'esito', '') NOT IN ('ok', 'non_pulita'))"""
# 9/12 (P4): "versioni molto diverse" allo stesso prezzo giudicata su confronti diversi da quelli di oggi (impronta
# salvata diversa o assente, come controllo_auto.confronti_cambiati): si rifà (quota per giro: riconfronto_per_giro)
_IMP_CONF_VP = imp_confronti_sql("vp.dati")
_RICONFRONTO = """(%(riconfronto)s AND d.fonte = 'claude' AND d.prezzo = l.price_eur
        AND (d.risposta->'versione_ok'->>'noul')::float < %(v_forte)s
        AND COALESCE(d.risposta->>'_conf_imp', '') <> """ + _IMP_CONF_VP + ")"
_CAND_FINE = """
), dz AS (
  SELECT l.id FROM listings l
  JOIN LATERAL (SELECT margine, dati FROM valutazioni_policy v WHERE v.listing_id = l.id
                ORDER BY v.computed_at DESC LIMIT 1) v ON true
  WHERE %(dz_attivo)s AND l.status = 'attivo' AND l.seller_type = 'commerciante' AND l.fuel ILIKE 'diesel%%'
    AND l.stage = 'approfondito' AND btrim(split_part(COALESCE(l.stage_reason, ''), '|', 1)) IN ('opportunita', 'da_verificare')
    AND upper(l.province) = ANY(%(dz_prov)s) AND l.year >= %(dz_anno)s AND l.mileage_km <= %(dz_km)s
    AND COALESCE(l.damage_declared, false) = false
    AND v.margine >= COALESCE(NULLIF(v.dati->>'soglia', '')::int, 1500)
)
SELECT l.id, l.price_eur, l.telefono_ok, vp.categoria AS cat, vp.margine,
       NULLIF(vp.riassunto->>'M', '')::numeric AS m, NULLIF(vp.dati->>'soglia', '')::int AS soglia, d.prezzo AS d_prezzo, d.impronta AS d_impronta,
       d.fonte AS d_fonte, d.computed_at AS d_at, (d.listing_id IS NOT NULL AND d.risposta->'guasto' IS NULL) AS d_incompleta,
       (c.id IN (SELECT id FROM dz)) AS dz,
       d.truffa AS d_truffa, l.stage_reason AS stage_reason,
       (COALESCE(d.fonte, 'jev') <> 'claude' AND d.prezzo = l.price_eur AND d.risposta->'guasto' IS NOT NULL
        AND d.computed_at >= now() - interval '7 days' AND c.id NOT IN (SELECT id FROM dz)) AS solo_sconto,
       """ + _SENZA_FOTO + """ AS d_senza_foto, """ + _TENTATIVI_FOTO + """ AS d_tentativi_foto,
       d.risposta->>'_conf_imp' AS d_conf_imp, (d.risposta->'versione_ok'->>'noul')::float AS d_versione_ok,
       """ + _IMP_CONF_VP + """ AS conf_imp, """ + _RICONTROLLO + """ AS d_ricontrollo
FROM (SELECT id FROM cand UNION SELECT id FROM dz) c
JOIN listings l ON l.id = c.id AND l.status = 'attivo' AND l.price_eur IS NOT NULL
JOIN LATERAL (SELECT categoria, margine, riassunto, dati FROM valutazioni_policy v WHERE v.listing_id = l.id
              ORDER BY v.computed_at DESC LIMIT 1) vp ON true
LEFT JOIN decisione_ai d ON d.listing_id = l.id
WHERE d.listing_id IS NULL OR d.prezzo <> l.price_eur OR d.risposta->'guasto' IS NULL
   OR (COALESCE(d.fonte, 'jev') <> 'claude' AND d.computed_at < now() - interval '7 days')
   OR (d.fonte = 'claude' AND d.computed_at < now() - make_interval(days => %(validi)s)
       AND COALESCE(NULLIF(d.risposta->>'_verificata_at', '')::timestamptz, d.computed_at)
           < now() - make_interval(days => %(validi)s))
   OR (""" + _SENZA_FOTO + """ AND d.computed_at < now() - interval '""" + str(ORE_RIPROVA_FOTO) + """ hours'
       AND """ + _TENTATIVI_FOTO + """ < """ + str(MAX_TENTATIVI_FOTO) + """)
   OR (COALESCE(d.fonte, 'jev') <> 'claude' AND c.id IN (SELECT id FROM dz))
   OR (COALESCE(d.fonte, 'jev') <> 'claude' AND c.id = ANY(%(chat_ids)s::bigint[]))
   OR (COALESCE(d.fonte, 'jev') <> 'claude' AND d.prezzo = l.price_eur AND l.price_eur < %(sa_supercar)s
       AND btrim(split_part(COALESCE(l.stage_reason, ''), '|', 1)) <> 'incidentata'
       AND NULLIF(vp.riassunto->>'M', '')::numeric - l.price_eur > %(sa_min)s
       AND COALESCE(d.truffa, 0) >= %(sa_pulita)s)
   OR """ + _RICONTROLLO + """
   OR """ + _RICONFRONTO + """
ORDER BY (d.listing_id IS NULL) DESC
LIMIT 3000"""
CAND_SQL = _CAND_INIZIO + _CAND_FINE
CAND_SQL_RIPIEGO = _CAND_INIZIO + _CAND_RIPIEGO + _CAND_FINE
# 17/11 (notte-03): le auto che il sito ha appena tolto SOLO per lo sconto alto non controllato e che passerebbero
# tutti gli altri passi (coda_dal_sito): stesse colonne e stesso filtro "serve una chiamata" di CAND_SQL (nessuna
# decisione, prezzo cambiato, Jev con truffa da ai_pulita, scaduta, senza foto...). Una decisione Claude già presa
# allo stesso prezzo con le foto viste NON torna in coda: richiedere la stessa domanda finché non passa la soglia
# sarebbe cambiare la regola
CAND_SQL_SITO = """
WITH cand AS (
  SELECT unnest(%(sito_ids)s::bigint[]) AS id""" + _CAND_FINE

AUTO_SQL = """
SELECT l.id, l.source, l.title, l.description, l.make, l.model, l.version_raw, l.year, l.mileage_km, l.fuel,
       l.gearbox, l.power_kw, l.price_eur, l.province, l.seller_type, l.telefono_ok,
       (SELECT count(*) FROM listing_photos p WHERE p.listing_id = l.id) AS n_foto,
       (SELECT array_agg(source_url ORDER BY position) FROM (SELECT source_url, position FROM listing_photos p
         WHERE p.listing_id = l.id ORDER BY position LIMIT %(nf)s) f) AS foto,
       vp.dati->'confronti' AS confronti, vp.categoria AS cat, vp.margine,
       """ + _IMP_CONF_VP + """ AS conf_imp
FROM listings l
JOIN LATERAL (SELECT dati, categoria, margine FROM valutazioni_policy v WHERE v.listing_id = l.id
              ORDER BY v.computed_at DESC LIMIT 1) vp ON true
WHERE l.id = ANY(%(ids)s)"""


def sconto_alto(m, prezzo) -> bool:
    """Stesso limite in euro del sito (sito_regole.Regole.sconto_euro): queste auto senza controllo AI restano fuori."""
    from ..web.sito_regole import Regole
    if not m or not prezzo:
        return False
    lim = next(e for fino, e in Regole().sconto_euro if float(prezzo) < fino)
    return float(m) - float(prezzo) > lim


SA_SUPERCAR = 70000                               # supercar e lusso: valutate a parte (supercar_eu), fuori da qui


def sconto_fermo(r: dict) -> bool:
    """14/11 sera (cliente: più auto): sconto alto fuori dal sito ("sconto_alto_da_controllare") perché ha solo la
    decisione di Jev con truffa da ai_pulita in su. Prima aspettava 7 giorni il rinnovo; ora va in coda come un'auto nuova
    (stesso budget e tetto: cambia solo l'ordine). Le auto con Jev pulita, oggi sul sito, NON si toccano."""
    from ..web.sito_regole import Regole
    if r.get("d_fonte") == "claude" or r.get("d_prezzo") is None:
        return False
    from ..web.scovo import motivo_stadio     # 17/11 (notte-09): "incidentata | scomparso" resta incidentata
    if motivo_stadio(r.get("stage_reason")) == "incidentata" or float(r.get("price_eur") or 0) >= SA_SUPERCAR:
        return False                              # come il sito: incidentate e supercar non hanno il limite dello sconto
    if r.get("price_eur") is not None and int(r["d_prezzo"]) != int(r["price_eur"]):
        return False
    t = r.get("d_truffa")
    return sconto_alto(r.get("m"), r.get("price_eur")) and float(t or 0) >= Regole().ai_pulita   # come il sito


def classe(r: dict) -> int:
    """0 auto nuova (mai decisa), 1 prezzo cambiato, 2 decisione incompleta, 3 rinnovo di una decisione scaduta
    (soprattutto le vecchie di Jev, che sul sito valgono finché il prezzo non cambia): per ultime."""
    if r.get("d_prezzo") is None:
        return 0
    if sconto_fermo(r):
        return 0                                  # 14/11 sera: sconto alto fermo fuori dal sito con la sola decisione Jev
    if r.get("dz") and r.get("d_fonte") != "claude":
        return 0                                  # diesel in più senza decisione Claude: come un'auto nuova
    stesso_prezzo = r.get("price_eur") is None or int(r["d_prezzo"]) == int(r["price_eur"])
    if r.get("d_fonte") == "claude" and stesso_prezzo and scaduta(r.get("d_at")):
        return 3                                  # 15/11 (giudice A6): scaduta allo stesso prezzo = rinnovo
    if not stesso_prezzo:
        return 1                                  # prezzo cambiato: classe 1 anche se scaduta (riuso già escluso)
    if r.get("d_incompleta") or senza_foto_da_rifare(r):
        return 2                                  # 15/11 (giudice A1): senza foto viste = non definitiva
    if r.get("d_ricontrollo") or riconfronto(r):
        return 2                                  # 9/12 (P2, P4): da rifare col metodo nuovo / con i confronti di oggi
    return 3


def ordina(righe: list[dict]) -> list[dict]:
    """17/11 (notte-03): prima le auto della coda del sito (tolte solo per lo sconto alto non controllato, passerebbero
    tutto il resto: coda_dal_sito), nell'ordine del sito. Poi come prima: auto nuove, prezzo cambiato, le altre; in
    ogni gruppo prima lo sconto alto (fuori dal sito finché l'AI non le conferma), poi quelle che con i loro dati
    arrivano al margine minimo col numero letto (entra_stimata: le altre il sito le toglierebbe comunque), poi il
    margine più alto rispetto al prezzo."""
    pos = {i: k for k, i in enumerate(CODA_SITO.get("entra") or [])}
    return sorted(righe, key=lambda r: (not r.get("_sito"), pos.get(r.get("id"), 0) if r.get("_sito") else 0,
                                        classe(r), not sconto_alto(r.get("m"), r.get("price_eur")),
                                        not entra_stimata(r), r.get("cat") == "dati_insufficienti",
                                        -((r.get("margine") or 0) / max(r.get("price_eur") or 1, 1))))


def scartata_dal_testo(a: dict) -> str | None:
    """Il testo e i dati da soli bastano a togliere l'auto dal sito (segnali duri e regole fisse di sito_regole):
    nessuna chiamata, nessuna spesa."""
    from ..web import scovo
    from ..web import sito_regole as SR
    t = f"{a.get('title') or ''} {a.get('description') or ''}"
    if SR.testo_truffa(t):
        return "testo_pagamento_estero"
    if SR.tel_estero(t):
        return "numero_estero"
    if re.search(scovo.FIN_SOLO_RE, t, re.I):
        return "solo_leasing_finanziamento"
    g = SR.Regole()
    if a.get("mileage_km") is not None and int(a["mileage_km"]) > g.km_max:
        return "km"
    if a.get("year") and int(a["year"]) < g.anno_min:
        return "anno"
    return None


def spesa_oggi(conn) -> tuple[int, float, float]:
    """(chiamate, dollari, dollari dei soli rinnovi) di oggi, ora di Roma."""
    rows = conn.execute("SELECT task, model, count(*) AS n, sum(input_tokens) AS i, sum(output_tokens) AS o FROM ai_usage "
                        "WHERE task = ANY(%s) AND at > date_trunc('day', now() AT TIME ZONE 'Europe/Rome') AT TIME ZONE 'Europe/Rome' "
                        "GROUP BY task, model", ([TASK, TASK_RINNOVO],)).fetchall()
    n = sum(int(r["n"] or 0) for r in rows)
    usd = sum(AI.costo(r["model"], int(r["i"] or 0), int(r["o"] or 0)) for r in rows)
    rin = sum(AI.costo(r["model"], int(r["i"] or 0), int(r["o"] or 0)) for r in rows if r.get("task") == TASK_RINNOVO)
    return n, round(usd, 4), round(rin, 4)


_CONFERMA_OGGI: dict = {"giorno": None, "n": 0}     # 9/12 (P2): chiamate col metodo nuovo avviate oggi (processo)


def _conta_conferma() -> None:
    g = _giorno_roma()
    if _CONFERMA_OGGI["giorno"] != g:
        _CONFERMA_OGGI.update(giorno=g, n=0)
    _CONFERMA_OGGI["n"] += 1


def conferme_oggi(conn) -> int:
    """9/12 (P2): controlli col metodo nuovo di oggi (ora di Roma): il più alto tra le decisioni salvate oggi con il
    segno _metodo e le chiamate avviate da questo processo (anche fallite: prudente per il costo). Mai un errore."""
    g = _giorno_roma()
    mem = _CONFERMA_OGGI["n"] if _CONFERMA_OGGI["giorno"] == g else 0
    try:
        r = conn.execute("SELECT count(*) AS n FROM decisione_ai WHERE fonte = 'claude' AND risposta->>'_metodo' = %s "
                         "AND computed_at > date_trunc('day', now() AT TIME ZONE 'Europe/Rome') AT TIME ZONE 'Europe/Rome'",
                         (METODO_CONFERMA,)).fetchone()
        db = int((r or {}).get("n") or 0)
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        db = 0
    return max(mem, db)


def ore_roma() -> float:
    try:
        from datetime import datetime
        from zoneinfo import ZoneInfo
        o = datetime.now(ZoneInfo("Europe/Rome"))
    except Exception:
        o = __import__("datetime").datetime.utcnow()
    return o.hour + o.minute / 60


def budget_dosato(budget: float, ore: float | None = None) -> float:
    """13/11 (giudice N2): spesa ammessa fino a quest'ora: budget × (ore passate, ora di Roma, + 2) / 24. Dal 18/11 il
    giro non la usa più (nessun budget, cliente); resta per i test e per chi volesse rileggerla."""
    if budget == float("inf"):
        return budget
    ore = ore_roma() if ore is None else ore
    return round(budget * min(24.0, ore + 2) / 24, 4)


def _perizie(conn, ids: list[int]) -> dict:
    try:
        if not conn.execute("SELECT to_regclass('perizia_ai') AS t").fetchone()["t"]:
            return {}
        out = {}
        for r in conn.execute("SELECT DISTINCT ON (listing_id) listing_id, dati FROM perizia_ai WHERE listing_id = ANY(%s) "
                              "ORDER BY listing_id, computed_at DESC", (ids,)).fetchall():
            d = r["dati"] if isinstance(r["dati"], dict) else json.loads(r["dati"] or "{}")
            out[r["listing_id"]] = {"giudizio": d.get("giudizio"), "rischi": d.get("rischi") or []}
        return out
    except Exception:
        conn.rollback()
        return {}


def tentativi_foto(a: dict, cand: dict | None, x: dict) -> int | None:
    """Contatore delle decisioni salvate senza foto viste per un'auto che ha foto (None: foto viste o auto senza foto)."""
    if (x.get("_foto") or 0) > 0 or int(a.get("n_foto") or 0) <= 0 or foto_spente():
        return None                               # foto viste, auto senza foto o foto spente: nessun contatore
    c = cand or {}
    prima = int(c.get("d_tentativi_foto") or 1) if c.get("d_fonte") == "claude" and c.get("d_senza_foto") else 0
    return prima + 1


def salva(conn, r: dict, x: dict, imp: str, token: int, tentativi: int | None = None) -> None:
    risp = in_risposta(x, x.get("_modello") or AI.MODEL_FAST)
    risp["_foto"] = int(x.get("_foto") or 0)          # 15/11 (giudice A1): foto davvero mandate all'AI
    if tentativi:
        risp["_tentativi_foto"] = int(tentativi)
    # 9/12: metodo del controllo (P2: più foto per lo sconto alto) e impronta dei confronti giudicati (P4: chiave di riuso)
    for k in ("_metodo", "_conf_imp"):
        if x.get(k):
            risp[k] = str(x[k])
    conn.execute(
        """INSERT INTO decisione_ai (listing_id, prezzo, decisione, confidenza, p_compra, truffa, versione_ok,
             dati_coerenti, stato, correzione_pct, categoria_calcoli, margine_calcoli, risposta, token, fonte, impronta,
             computed_at)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,NULL,%s,%s,%s,%s,'claude',%s, now())
           ON CONFLICT (listing_id) DO UPDATE SET prezzo=EXCLUDED.prezzo, decisione=EXCLUDED.decisione,
             confidenza=EXCLUDED.confidenza, p_compra=EXCLUDED.p_compra, truffa=EXCLUDED.truffa,
             versione_ok=EXCLUDED.versione_ok, dati_coerenti=EXCLUDED.dati_coerenti, stato=EXCLUDED.stato,
             correzione_pct=NULL, categoria_calcoli=EXCLUDED.categoria_calcoli, margine_calcoli=EXCLUDED.margine_calcoli,
             risposta=EXCLUDED.risposta, token=EXCLUDED.token, fonte='claude', impronta=EXCLUDED.impronta,
             computed_at=now()""",
        (r["id"], r["price_eur"], x["decisione"], x.get("confidenza"),
         x.get("confidenza") if x["decisione"] == "compra" else None, x.get("truffa"), x.get("versione_ok"),
         x.get("dati_coerenti"), x.get("stato"), r.get("cat"), r.get("margine"), json.dumps(risp), token, imp))


def _registra_spesa(conn, lid: int, token: list, task: str = TASK) -> None:
    for tin, tout, modello in token:
        conn.execute("INSERT INTO ai_usage (task, model, input_tokens, output_tokens, web_searches, listing_id) "
                     "VALUES (%s,%s,%s,%s,0,%s)", (task, modello, tin, tout, lid))


# ------------------------------------------------------------------ giro
_PAUSA = {"fino": 0.0}
_FALLITE: dict = {}          # listing_id -> (tentativi, ultimo tempo): auto fallite (pagate o no) si saltano 6 ore
_SALTATE: dict = {}          # listing_id -> tempo: il testo basta a scartarle (nessuna chiamata) per 24 ore
_MOTIVO_SALTO: dict = {}     # 19/11: listing_id -> "senza_foto" | "testo" (solo per i conteggi di stato_coda)


def _segna_fallita(lid: int) -> None:
    n, _ = _FALLITE.get(lid, (0, 0))
    _FALLITE[lid] = (n + 1, time.time())
    if len(_FALLITE) > 3000:
        for k, _v in sorted(_FALLITE.items(), key=lambda kv: kv[1][1])[:len(_FALLITE) - 3000]:
            _FALLITE.pop(k, None)


def _da_saltare(lid: int, ora: float) -> bool:
    if lid in _FALLITE and ora - _FALLITE[lid][1] < 6 * 3600:
        return True                      # niente ripagamenti: un'auto fallita non si richiama per 6 ore
    return lid in _SALTATE and ora - _SALTATE[lid] < 24 * 3600


def _salta(lid: int, motivo: str) -> None:
    """Auto che non si chiama per 24 ore (il sito la toglie comunque o mancano le foto): esce dalla coda da fare."""
    _SALTATE[lid] = time.time()
    _MOTIVO_SALTO[lid] = motivo
    (CODA_SITO.get("da_fare_ids") or set()).discard(lid)


def per_giro() -> int:
    return int(_env("CONTROLLO_PER_GIRO", "40"))


def budget_usd() -> float:
    """18/11 18:31 (cliente: "togli qualsiasi tipo di budget al sistema"): nessun budget del controllo (prima
    CONTROLLO_BUDGET_USD 1,5 $ al giorno, dosato sull'ora, quota dei rinnovi, CONTROLLO_MAX_GIORNO chiamate). Le
    variabili d'ambiente rimaste non lo riaccendono. La spesa si registra sempre in ai_usage e nella riga JEV_GIRO."""
    return float("inf")


def parametri_diesel() -> dict:
    """Parametri della coda dei diesel in più (dz in CAND_SQL), dalle stesse regole del sito.
    20/11: anche chat_ids, le auto della corsia chat di Subito a cui manca solo il controllo Claude (dall'ultimo elenco
    del sito, coda_dal_sito: per loro una decisione di Jev non basta). Senza coda fresca: lista vuota, come prima."""
    from ..web import sito_regole as SR
    g = SR.Regole.da_env()
    try:
        chat_ids = [int(i) for i in ((coda_sito_fresca() or {}).get("chat") or [])]
    except Exception:
        chat_ids = []
    try:            # 9/12 (P2): auto con sconto alto da ricontrollare una volta col metodo nuovo (coda_dal_sito)
        ric_ids = [int(i) for i in ((coda_sito_fresca() or {}).get("ricontrollo") or [])] if ricontrollo_foto_attivo() else []
    except Exception:
        ric_ids = []
    return {"chat_ids": chat_ids, "dz_attivo": g.diesel_extra > 0, "dz_prov": sorted(SR.PROVINCE_100KM), "dz_anno": g.diesel_anno_min,
            "dz_km": g.diesel_km_max,
            # 14/11 sera: sconto alto fermo con la sola decisione Jev (sconto_fermo); il limite esatto è in Python
            "sa_min": min(e for _f, e in g.sconto_euro), "sa_pulita": g.ai_pulita, "sa_supercar": SA_SUPERCAR,
            # 9/12 (P4): impronta dei confronti (prime confronti_max() righe) e soglia delle versioni molto diverse
            "nconf": confronti_max(), "v_forte": float(g.jev_versione_forte), "riconfronto": chiave_confronti_attiva(),
            "ricontrollo_ids": ric_ids}


# ------------------------------------------------------------------ 17/11 (notte-03): coda dal sito e misura
# Passi del sito che NON leggono la decisione del controllo (decisione_ai): un'auto tolta lì non entra nemmeno con il
# controllo perfetto, quindi finché resta tolta niente chiamate pagate (il riuso gratuito sì). Restano fuori da
# questo elenco: "valutata" (le dati_insufficienti rientrano con la targa letta dal controllo), "prezzo_intero" (legge
# la rata dell'AI), "jev", "truffa", "perizia" (con una decisione AI valida non si aspetta la perizia) e i passi dei
# diesel in più (contano gli avvisi). Il passo "venditore" legge l'AI solo per i diesel in più: quelli (dz) restano.
PASSI_SENZA_AI = ("no_loconte", "scarti_cliente", "anno", "km", "telefono", "no_roma", "zona", "venditore",
                  "margine_minimo", "doppioni", "tetto_commercianti", "tetto_commercianti_totale")
CODA_SITO: dict = {"t": 0.0, "entra": [], "fuori": set(), "sul_sito": set(), "motivi": {}, "inutili": set()}
MISURA: dict = {"giorno": None, "usd": 0.0, "usd_sito": 0.0, "pagate": {}, "entrate": set(), "entrate_sito": set()}
QUOTA_ANTICIPO = 0.5     # (fino al 17/11: anticipo sul dosato per la coda del sito; dal 18/11 nessun budget, non usata)


def _giorno_roma() -> str:
    try:
        from datetime import datetime
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("Europe/Rome")).date().isoformat()
    except Exception:
        return time.strftime("%Y-%m-%d")


def _misura_oggi() -> dict:
    g = _giorno_roma()
    if MISURA["giorno"] != g:
        MISURA.update(giorno=g, usd=0.0, usd_sito=0.0, pagate={}, entrate=set(), entrate_sito=set())
    return MISURA


def _non_entrerebbe(it: dict, g, comm: list, lont: list) -> str | None:
    """Auto tolta solo per lo sconto alto da controllare: perché resterebbe fuori anche con la conferma dell'AI
    (None = entrerebbe). Stesse funzioni del sito, su una copia dell'auto: perizia "caro"/"da verificare" (la conferma
    è impossibile), margine minimo, e i tetti dei commercianti già pieni (entrerebbe solo al posto di un'altra)."""
    from ..web import sito_regole as SR
    if (SR._r(it).get("perizia") or {}).get("giudizio") in ("caro", "da verificare"):
        return "perizia"
    if it.get("_chat"):
        # 20/11: corsia chat di Subito (senza numero): con lo sconto alto confermato avrebbe l'avviso "Verificare prima
        # di pagare" e la corsia tiene solo auto senza avvisi: non entrerebbe, nessuna chiamata pagata (come prima,
        # quando usciva al passo telefono)
        return "chat_subito"
    x = dict(it, pv=dict(it["pv"]) if isinstance(it.get("pv"), dict) else it.get("pv"))
    x.pop("trattare", None)
    if SR.r_margine_minimo(x, g):
        return "margine_minimo"
    if SR.e_commerciante(x) and not x.get("diesel_extra"):
        if g.commercianti_totale > 0 and len(comm) >= g.commercianti_totale:
            return "tetto_commercianti"
        if x.get("_tipo") == "comm_lontano" and len(lont) >= g.commercianti_max:
            return "tetto_commercianti"
    return None


def _sotto_al_tetto(it: dict, g, comm: list, lont: list) -> bool:
    """18/11 (giudice): True se, anche confermata, l'auto resterebbe fuori dal tetto dei commercianti perché il suo
    margine è sotto il più basso di quelli già tenuti (comm/lont: margini in ordine crescente, come in coda_dal_sito).
    A parità di margine decide l'id: per prudenza la si considera utile (False)."""
    from ..web import sito_regole as SR
    x = dict(it, pv=dict(it["pv"]) if isinstance(it.get("pv"), dict) else it.get("pv"))
    x.pop("trattare", None)
    mx = int(SR.margine(x) or 0)
    if g.commercianti_totale > 0 and len(comm) >= g.commercianti_totale and comm and mx < comm[0]:
        return True
    if x.get("_tipo") == "comm_lontano" and len(lont) >= g.commercianti_max and lont and mx < lont[0]:
        return True
    return False


def controlla_tutte() -> bool:
    """19/11 (cliente: "tutte le auto con sconto alto controllate in automatico, senza budget"). Interruttore senza
    deploy: automatismi.attivo("controllo_tutte") (chiave 'automatismi' di sito_impostazioni). Spento (o
    CONTROLLO_TUTTE=0 in locale) torna a prima: solo le auto che entrerebbero senza toccare il tetto dei
    commercianti, 40 per giro. Non è un tetto di spesa: di spesa non ce ne sono."""
    if _env("CONTROLLO_TUTTE", "1") == "0":
        return False
    try:
        from .. import automatismi
        return automatismi.attivo("controllo_tutte", True)
    except Exception:
        return True


def priorita_sito(it: dict, SR=None, scovo=None) -> tuple:
    """19/11 (cliente): ordine della coda del sito. Prima le auto della zona di Milano (province entro 100 km,
    sito_regole.PROVINCE_100KM), poi margine/soglia più alto, poi l'id. Solo l'ordine: nessuna regola cambia.
    28/11 (raggio 200 km, decisione del cliente): prima tutte le province del sito (sito_regole.PROVINCE_SITO, entro
    200 km), così le auto delle province nuove non restano sempre in fondo alla coda."""
    if SR is None:
        from ..web import sito_regole as SR
    if scovo is None:
        from ..web import scovo
    p = str(SR._r(it).get("provincia") or "").upper()
    rapporto = float(SR.margine(it) or 0) / max(1, scovo.soglia(int(it.get("prezzo") or 0)))
    return (0 if p in SR.PROVINCE_SITO else 1, -rapporto, it.get("id") or 0)


def per_giro_sito(da_fare_sito: int) -> int:
    """19/11 (cliente): auto per giro quando la coda del sito (sconto alto da controllare) non è vuota: tutta la coda,
    fino a CONTROLLO_SITO_MAX_GIRO (120: un giro resta sotto ~5 minuti) in un giro, oltre le CONTROLLO_PER_GIRO (40)
    normali. Limite TECNICO (tempo di un giro e memoria delle foto), non di spesa: il giro dopo riparte entro 2 minuti
    finché la coda non è finita. Interruttore controllo_tutte spento = 40 per giro come prima."""
    base = per_giro()
    if not controlla_tutte() or da_fare_sito <= 0:
        return base
    try:
        tetto = int(float(_env("CONTROLLO_SITO_MAX_GIRO", str(SITO_MAX_GIRO))))
    except ValueError:
        tetto = SITO_MAX_GIRO
    return max(base, min(base + da_fare_sito, tetto))


SITO_MAX_GIRO = 120


def attesa_prossimo_giro(res: dict, attesa: float, per_giro_n: int | None = None, veloce: float = 120.0) -> float:
    """Secondi fino al giro successivo (web/app.ai_decisionale). Come prima: giro pieno o coda del sito non finita =
    giro dopo entro 2 minuti. 19/11 (convergenza): mai un ciclo a vuoto ogni 2 minuti. Con controllo_tutte acceso il
    giro veloce parte solo se questo giro ha concluso almeno un controllo e non è scattata la pausa per credito/limite:
    un giro in pausa, spento o in cui tutte le chiamate sono fallite aspetta l'attesa normale (le auto fallite si
    riprovano dopo 6 ore, la pausa finisce da sola)."""
    if not isinstance(res, dict) or res.get("saltato") or res.get("spenta"):
        return attesa
    n = per_giro() if per_giro_n is None else per_giro_n
    # 24/11: anche la seconda verifica (verifica_sconto) con auto rimaste: verifica_restanti c'è solo se il lotto ne ha
    # concluse (mai un ciclo a vuoto) e senza pausa
    if not (res.get("candidate", 0) >= n or res.get("sito_restanti") or res.get("verifica_restanti")):
        return attesa
    if controlla_tutte() and res.get("fonte") == "claude" and (
            (not res.get("fatte") and not res.get("verifica_restanti"))
            or any(str(k).startswith("pausa_") for k in res)):
        return attesa
    return veloce


def coda_dal_sito(items: list[dict], out: list[dict], fun, g=None) -> dict:
    """Da chiamare subito dopo sito_regole.elenco_sito (web/app._calcola_elenco, accanto a _coda_perizia, PRIMA che
    alle auto del sito si tolgano _r e _tipo). Prepara per il giro:
      - entra: le auto tolte SOLO per "sconto_alto_da_controllare" che passerebbero tutti gli altri passi (le migliori
        per margine/soglia prima): il budget va prima a loro;
      - fuori: le auto tolte a un passo che il controllo non può cambiare (PASSI_SENZA_AI): nessuna chiamata pagata;
      - sul_sito: per misurare le auto ENTRATE dopo un controllo pagato (auto entrate per dollaro).
    Solo id in memoria (stesso processo del giro), nessuna regola cambiata."""
    from ..web import scovo
    from ..web import sito_regole as SR
    g = g or SR.Regole.da_env()
    tolti = set((fun.tolti or {}).get("truffa") or [])
    comm = sorted(int(SR.margine(it) or 0) for it in out if SR.e_commerciante(it))
    lont = sorted(int(SR.margine(it) or 0) for it in out if it.get("_tipo") == "comm_lontano")
    entra, motivi, inutili, gia = [], Counter(), set(), set()
    dopo: list = []          # 19/11: tetto dei commercianti pieno ma con margine da prendere il posto di una più debole
    tutte_attivo = controlla_tutte()
    sa_tutte, sa_gia, sa_fuori = set(), set(), {}     # 19/11: per stato_coda (solo id e conteggi)
    sa_auto: list = []                                # 24/11: le stesse auto, per la seconda verifica (verifica_sconto)
    attesa: list = []        # 9/12 (controllo P1): auto ferme in "aspetta_controllo_ai" che passerebbero tutto il resto
    for it in items:
        if it.get("id") not in tolti:
            continue
        try:
            motivo_tr = SR.esito_truffa(dict(it), g)[1]
            if motivo_tr == "aspetta_controllo_ai":
                # prima non entravano mai in questa coda e la coda normale le prendeva solo se valutate nelle ultime
                # 12 ore: potevano restare ferme per sempre. Stesso controllo, stesse soglie: cambia solo chi entra.
                if not _non_entrerebbe(it, g, comm, lont) and isinstance(it.get("id"), int):
                    attesa.append(it)
                    if gia_controllata(it):
                        gia.add(it["id"])
                continue
            if motivo_tr != "sconto_alto_da_controllare":
                continue
            m = _non_entrerebbe(it, g, comm, lont)
        except Exception:
            m = "errore"
        sa_tutte.add(it.get("id"))
        sa_auto.append(it)
        try:
            if gia_controllata(it):
                sa_gia.add(it.get("id"))
        except Exception:
            pass
        if m:
            sa_fuori[it.get("id")] = m
            motivi["non_entrerebbe:" + m] += 1
            # 18/11: anche confermate resterebbero fuori: nessuna chiamata pagata. Il tetto dei commercianti tiene i
            # MIGLIORI per margine: un'auto che con la conferma prenderebbe il posto di una più debole NON è inutile
            # (resta fuori dalla priorità "entra" come prima, ma il giro normale la controlla). Un errore non la esclude.
            if isinstance(it.get("id"), int) and (m in ("perizia", "margine_minimo", "chat_subito") or (
                    m == "tetto_commercianti" and _sotto_al_tetto(it, g, comm, lont))):
                inutili.add(it["id"])
            elif m == "tetto_commercianti" and isinstance(it.get("id"), int) and tutte_attivo:
                # 19/11 (cliente: "controlla TUTTE le auto con sconto alto"): confermata prenderebbe il posto di una
                # più debole (il tetto tiene le migliori per margine): in coda anche lei, dopo le "entra"
                dopo.append(it)
                sa_fuori.pop(it.get("id"), None)
                if gia_controllata(it):
                    gia.add(it["id"])
            continue
        entra.append(it)
        if gia_controllata(it):
            motivi["entra_gia_controllate"] += 1   # 18/11: decisione Claude allo stesso prezzo con le foto: non si rifà
            gia.add(it["id"])
    entra.sort(key=lambda it: priorita_sito(it, SR, scovo))
    dopo.sort(key=lambda it: priorita_sito(it, SR, scovo))
    if dopo:
        motivi["entra_dopo_tetto_commercianti"] = len(dopo)
        entra = entra + dopo
    # 9/12 (P2): tra le auto con sconto alto in coda già controllate e non confermate, quelle a cui è mancato solo il
    # materiale (motivi_materiale): un nuovo controllo col metodo con più foto, una volta (CAND_SQL: _RICONTROLLO)
    ricontrollo: list = []
    if ricontrollo_foto_attivo():
        for it in entra:
            try:
                if it.get("id") in sa_tutte and isinstance(it.get("id"), int) and da_ricontrollare_foto(it, g):
                    ricontrollo.append(it["id"])
            except Exception:
                continue
        if ricontrollo:
            motivi["ricontrollo_foto"] = len(ricontrollo)
    if attesa:
        attesa.sort(key=lambda it: priorita_sito(it, SR, scovo))
        motivi["entra_aspetta_controllo_ai"] = len(attesa)
        entra = entra + attesa
    # 20/11 (corsia chat di Subito): dopo le auto con sconto alto, le auto della corsia a cui manca solo il controllo
    # Claude (_chat_attesa: senza avvisi, margine sopra il minimo), le migliori prima, al massimo 2 volte il tetto
    chat: list = []
    if getattr(g, "chat_subito", 0) > 0:
        gia_in = {it.get("id") for it in entra}
        for it in items:
            if not it.get("_chat_attesa") or not isinstance(it.get("id"), int) or it["id"] in gia_in:
                continue
            try:
                if gia_controllata(it):
                    continue                       # decisione Claude allo stesso prezzo con le foto: non si rifà
            except Exception:
                continue
            chat.append(it)
        chat.sort(key=lambda it: priorita_sito(it, SR, scovo))
        chat = chat[:2 * int(g.chat_subito)]
        entra = entra + chat
    fuori: set = set()
    for nome in PASSI_SENZA_AI:
        fuori.update(i for i in ((fun.tolti or {}).get(nome) or []) if isinstance(i, int))
    dentro = {it.get("id") for it in out}
    mis = _misura_oggi()
    for lid, info in mis["pagate"].items():
        if lid in dentro and not info.get("era_dentro"):
            mis["entrate"].add(lid)
            if info.get("sito"):
                mis["entrate_sito"].add(lid)
    CODA_SITO.update(t=time.time(), entra=[it["id"] for it in entra], fuori=fuori, sul_sito=dentro,
                     motivi=dict(motivi), inutili=inutili, gia_controllate=gia, chat=[it["id"] for it in chat],
                     ricontrollo=ricontrollo,
                     sconto_alto=sa_tutte, sconto_alto_gia=sa_gia, sconto_alto_fuori=sa_fuori)
    # 24/11 (cliente): seconda verifica delle auto già controllate e rimaste in zona grigia (ai/verifica_sconto.py):
    # qui solo l'elenco degli id idonei e i conteggi per motivo; le chiamate le fa il giro, in background
    try:
        from . import verifica_sconto as _VS
        _VS.prepara([(it, sa_fuori.get(it.get("id")), it.get("id") in sa_gia) for it in sa_auto], g)
    except Exception:                     # non deve mai fermare l'elenco
        CODA_SITO.update(verifica=[], verifica_motivi={})
    res = {"entra": len(entra), "fuori_per_altro": len(fuori), **dict(motivi),
           **({"chat_in_coda": len(chat)} if getattr(g, "chat_subito", 0) > 0 else {}),
           "entrate_oggi": len(mis["entrate"]), "entrate_sito_oggi": len(mis["entrate_sito"]),
           "usd_oggi_processo": round(mis["usd"], 4), "usd_sito_oggi_processo": round(mis["usd_sito"], 4)}
    if time.time() - CODA_SITO.get("log_t", 0) > 600:          # una riga ogni 10 minuti (l'elenco gira ogni 90 s)
        CODA_SITO["log_t"] = time.time()
        try:
            riga = {**res, **riga_coda()}
        except Exception:                 # i conteggi in più non devono mai fermare l'elenco
            riga = res
        log.warning("CODA_CONTROLLO %s", json.dumps(riga, ensure_ascii=False))
    else:
        try:
            _eta_coda(_conta_coda())
        except Exception:
            pass
    return res


# ------------------------------------------------------------------ 19/11: stato della coda (riga CODA_CONTROLLO, salute)
def _copia(v) -> set:
    for _ in range(3):                    # un altro thread può cambiarlo mentre si copia: si riprova
        try:
            return set(v or ())
        except RuntimeError:
            continue
    return set()


def _conta_coda(ora: float | None = None) -> dict:
    """Conteggi delle auto tolte dal sito SOLO per "sconto_alto_da_controllare" (ultimo elenco di questo processo):
      totale_sconto_alto = gia_controllate_non_confermate + inutili:<motivo> + senza_foto + scartate_dal_testo
                           + gia_decise + mai_controllate
      - gia_controllate_non_confermate: decisione Claude allo stesso prezzo con le foto viste che non conferma
        (gia_controllata): NON si richiedono, per questo il totale non va a zero;
      - inutili:<motivo>: anche confermate resterebbero fuori (perizia, margine minimo, tetto dei commercianti);
      - senza_foto / scartate_dal_testo: nessuna chiamata possibile o utile (saltate 24 ore);
      - gia_decise: lette dall'ultimo giro e già con una decisione valida (aspettano il prossimo elenco, oppure sono
        decisioni senza foto viste arrivate al massimo dei tentativi);
      - mai_controllate: da chiamare. Di queste fallite_6h si riprovano dopo 6 ore; in_attesa = le altre.
    L'obiettivo dell'automatismo è mai_controllate = 0."""
    ora = time.time() if ora is None else ora
    tutte = _copia(CODA_SITO.get("sconto_alto"))
    gia = _copia(CODA_SITO.get("sconto_alto_gia")) & tutte
    fuori = dict(CODA_SITO.get("sconto_alto_fuori") or {})
    coda = [i for i in list(CODA_SITO.get("entra") or []) if i in tutte and i not in gia]
    letti, da_fare = _copia(CODA_SITO.get("letti_ids")), _copia(CODA_SITO.get("da_fare_ids"))
    fallite_db = _copia(CODA_SITO.get("fallite_db")) if ora - (CODA_SITO.get("giro_t") or 0) < 6 * 3600 else set()
    n = Counter()
    for i in coda:
        if i in _SALTATE and ora - _SALTATE[i] < 24 * 3600:
            n["senza_foto" if _MOTIVO_SALTO.get(i) == "senza_foto" else "scartate_dal_testo"] += 1
        elif i in letti and i not in da_fare:
            n["gia_decise"] += 1
        else:
            n["mai_controllate"] += 1
            if i in fallite_db or (i in _FALLITE and ora - _FALLITE[i][1] < 6 * 3600):
                n["fallite_6h"] += 1
    out = {"totale_sconto_alto": len(tutte), "mai_controllate": n["mai_controllate"],
           "gia_controllate_non_confermate": len(gia)}
    for m, k in sorted(Counter(m for i, m in fuori.items() if i in tutte and i not in gia).items()):
        out["inutili:" + str(m)] = k
    out.update(senza_foto=n["senza_foto"], scartate_dal_testo=n["scartate_dal_testo"], gia_decise=n["gia_decise"],
               fallite_6h=n["fallite_6h"], in_attesa=n["mai_controllate"] - n["fallite_6h"])
    return out


def _eta_coda(conti: dict, progresso: bool = False, ora: float | None = None) -> float:
    """Da quanti secondi ci sono auto in attesa (in_attesa > 0) senza che un giro ne abbia conclusa una. 0 a coda vuota."""
    ora = time.time() if ora is None else ora
    if not conti.get("in_attesa"):
        CODA_SITO["attesa_da"] = None
        return 0.0
    if progresso or not CODA_SITO.get("attesa_da"):
        CODA_SITO["attesa_da"] = ora
    return max(0.0, ora - CODA_SITO["attesa_da"])


def riga_coda() -> dict:
    """I numeri della riga CODA_CONTROLLO (solo conteggi, nessun dato delle auto)."""
    c = _conta_coda()
    c["eta_coda_s"] = int(_eta_coda(c))
    return c


def stato_coda() -> dict:
    """19/11: stato della coda del controllo delle auto con sconto alto, per la salute giornaliera (dealfinder/salute.py)
    e per la riga CODA_CONTROLLO. Solo memoria di questo processo (il web: stesso processo di elenco e giro), nessuna
    lettura dal database, mai un errore. Chiavi:
      totale_sconto_alto, mai_controllate, gia_controllate_non_confermate, inutili:<motivo> (una chiave per motivo),
      senza_foto, scartate_dal_testo, gia_decise, fallite_6h, in_attesa      → vedi _conta_coda
      eta_coda_s      secondi da cui in_attesa > 0 senza un controllo concluso (0 a coda vuota): "coda ferma"
      usd_oggi        spesa di oggi del controllo (dall'ultimo giro: tabella ai_usage; prima di un giro: del processo)
      eta_elenco_s    età dell'ultimo elenco che ha preparato la coda (None: mai), fresca: vale ancora per il giro
      ultimo_giro_s   secondi dall'ultimo giro che ha letto la coda (None: mai)
      in_pausa, pausa_s   pausa per credito finito/limite dell'AI
      attivo          interruttore controllo_tutte
    Il totale non va a zero (le già controllate e non confermate non si richiedono): l'obiettivo è mai_controllate = 0."""
    ora = time.time()
    out = {"totale_sconto_alto": 0, "mai_controllate": 0, "gia_controllate_non_confermate": 0, "senza_foto": 0,
           "scartate_dal_testo": 0, "gia_decise": 0, "fallite_6h": 0, "in_attesa": 0, "eta_coda_s": 0, "usd_oggi": 0.0,
           "eta_elenco_s": None, "fresca": False, "ultimo_giro_s": None, "in_pausa": False, "pausa_s": 0, "attivo": True}
    try:
        c = _conta_coda(ora)
        out.update(c, eta_coda_s=int(_eta_coda(c, ora=ora)))
        u = CODA_SITO.get("usd_oggi")
        mis = _misura_oggi()
        out["usd_oggi"] = round(max(float(u[1]) if u and u[0] == mis["giorno"] else 0.0, float(mis["usd"])), 4)
        if CODA_SITO.get("t"):
            out["eta_elenco_s"] = int(ora - CODA_SITO["t"])
        out["fresca"] = coda_sito_fresca() is not None
        if CODA_SITO.get("giro_t"):
            out["ultimo_giro_s"] = int(ora - CODA_SITO["giro_t"])
        out["pausa_s"] = int(max(0.0, _PAUSA["fino"] - ora))
        out["in_pausa"] = out["pausa_s"] > 0
        out["attivo"] = controlla_tutte()
    except Exception as e:
        out["errore"] = type(e).__name__
    return out


def sito_in_attesa() -> int:
    """18/11: auto della coda del sito (fresca) mai offerte a un giro del controllo di questo processo: con almeno una
    il giro successivo parte subito (web/app._attendi_giro_controllo). Le già controllate non contano. 19/11: durante
    la pausa per credito/limite dell'AI nessun risveglio (il giro salterebbe: si riparte da sole a pausa finita)."""
    sito = coda_sito_fresca()
    if not sito or time.time() < _PAUSA["fino"]:
        return 0
    visti = CODA_SITO.get("visti_giro") or set()
    gia = CODA_SITO.get("gia_controllate") or set()
    return sum(1 for i in sito.get("entra") or [] if i not in visti and i not in gia)


def gia_controllata(it: dict) -> bool:
    """18/11: l'auto ha già una decisione Claude allo stesso prezzo con le foto viste che NON conferma lo sconto alto:
    il controllo non si ripete (stessa domanda, stessa risposta: richiederla finché passa cambierebbe la regola)."""
    j = (it.get("_r") or {}).get("jev") or {}
    return j.get("fonte") == "claude" and j.get("stesso_prezzo") is not False and j.get("danni") is not None


# 9/12 (P2): motivi di "non confermata" (verifica_sconto.motivi_non_confermata, specchio di sconto_confermato_ai) che
# dicono "non si capisce" (materiale insufficiente), non "c'è un segnale": truffa o annuncio vero nella fascia di
# dubbio, foto da internet / truffa / annuncio vero lasciati vuoti. Un segnale vero (truffa da 0,50, annuncio vero
# sotto 0,50, foto da internet da 0,50, danni, dati non coerenti, "scarta", perizia) NON si ricontrolla mai.
MOTIVI_MATERIALE = ("truffa_zona_grigia", "auto_vera_zona_grigia", "foto_internet_mancante", "truffa_mancante",
                    "auto_vera_mancante")


def da_ricontrollare_foto(it: dict, g=None) -> bool:
    """L'auto (elemento dell'elenco del sito, con _r["jev"]) ha una decisione Claude con le foto viste che non conferma
    lo sconto alto SOLO per mancanza di materiale. Il "una volta" e il metodo di prima li controlla il database
    (_RICONTROLLO: nessun _metodo nella risposta, nessuna seconda verifica fatta)."""
    if not ricontrollo_foto_attivo() or not gia_controllata(it):
        return False
    from ..web import sito_regole as SR
    from . import verifica_sconto as VS
    m = VS.motivi_non_confermata(it, g or SR.Regole.da_env())
    return bool(m) and all(x in MOTIVI_MATERIALE for x in m)


def coda_sito_fresca() -> dict | None:
    """La coda del sito vale CONTROLLO_CODA_SITO_MIN minuti (30): senza elenco recente il giro fa come prima."""
    if not CODA_SITO.get("t") or time.time() - CODA_SITO["t"] > 60 * float(_env("CONTROLLO_CODA_SITO_MIN", "30")):
        return None
    return CODA_SITO


def entra_stimata(r: dict) -> bool:
    """Senza la coda del sito: stima dai dati della candidata (margine almeno alla soglia del sito e numero letto)."""
    if r.get("margine") is None or not r.get("telefono_ok"):
        return False
    return float(r["margine"]) >= float(r.get("soglia") or 1500)


def confermabile(x: dict, g=None) -> bool:
    """Con questa risposta l'auto con sconto alto passerebbe la conferma del sito (sito_regole.sconto_confermato_ai)
    e il passo jev: stima delle auto che entreranno (la misura vera è in coda_dal_sito, al prossimo elenco)."""
    from ..web import sito_regole as SR
    g = g or SR.Regole.da_env()
    j = {"fonte": "claude", "danni": x.get("danni_foto"), "stesso_prezzo": True, "truffa": x.get("truffa"),
         "auto_vera": x.get("auto_vera"), "dati_coerenti": x.get("dati_coerenti"), "foto_internet": x.get("foto_internet"),
         "decisione": x.get("decisione"), "confidenza": x.get("confidenza"), "guasto": x.get("guasto"),
         "km_ok": x.get("km_credibili"), "versione_ok": x.get("versione_ok"), "rata": x.get("prezzo_rata")}
    it = {"_r": {"jev": j}}
    try:
        return bool(SR.sconto_confermato_ai(it, g)) and SR.r_jev(it, g) is None and SR.r_prezzo_intero(it, g) is None
    except Exception:
        return False


def serve_conferma(r: dict) -> bool:
    """Auto che il sito ammette solo con la conferma dell'AI con le foto viste: coda del sito o sconto alto (come il sito:
    niente supercar né incidentate)."""
    if r.get("_sito"):
        return True
    from ..web.scovo import motivo_stadio     # (unione notte-03 + notte-09): come sconto_fermo
    if motivo_stadio(r.get("stage_reason")) == "incidentata" or float(r.get("price_eur") or 0) >= SA_SUPERCAR:
        return False
    return sconto_alto(r.get("m"), r.get("price_eur"))


def rinnovo_inutile(r: dict, a: dict) -> bool:
    """Decisione Claude scaduta allo STESSO prezzo, con lo stesso contenuto (testo, dati, foto: impronta uguale),
    foto viste e completa: la richiesta sarebbe identica, quindi anche la risposta. Non si paga: si segna verificata
    (_verificata_at) e per valida_giorni() non torna in coda. Il riuso a un prezzo NUOVO resta vietato alle decisioni
    scadute (riusabile guarda computed_at, che non cambia): giudice A6 intatto."""
    if r.get("d_fonte") != "claude" or not r.get("d_impronta") or r.get("d_impronta") != a.get("_imp"):
        return False
    if r.get("price_eur") is None or r.get("d_prezzo") is None or int(r["d_prezzo"]) != int(r["price_eur"]):
        return False
    if r.get("d_incompleta") or senza_foto_da_rifare(r) or r.get("_sito"):
        return False
    # 17/11 (giudice): mai gratis una decisione presa senza foto viste (anche dopo MAX_TENTATIVI_FOTO: il rinnovo è
    # proprio l'occasione di rivederla con le foto) né un'auto con sconto alto che il sito ammette solo con la conferma
    # dell'AI: l'impronta non copre confronti né perizia, che in 14 giorni cambiano
    if r.get("d_senza_foto") or serve_conferma(r):
        return False
    if confronti_cambiati(r):
        return False                              # 9/12 (P4): confronti diversi = domanda diversa
    return scaduta(r.get("d_at"))


def fallite_da_db(conn) -> set:
    """17/11 (notte-03): chiamate pagate nelle ultime 6 ore senza una decisione salvata dopo (risposta non valida,
    errore nel salvataggio). Prima la lista era solo in memoria e a ogni riavvio del servizio le stesse auto si
    ripagavano (16/11: 6-8 "non_valida" nel primo giro dopo ogni riavvio)."""
    try:
        rows = conn.execute(
            "SELECT DISTINCT u.listing_id FROM ai_usage u LEFT JOIN decisione_ai d ON d.listing_id = u.listing_id "
            "AND d.fonte = 'claude' AND d.computed_at >= u.at - interval '1 minute' "
            "WHERE u.task = ANY(%s) AND u.at > now() - interval '6 hours' AND u.listing_id IS NOT NULL "
            "AND d.listing_id IS NULL", ([TASK, TASK_RINNOVO],)).fetchall()
        return {int(r["listing_id"]) for r in rows if r.get("listing_id") is not None}
    except Exception as e:
        try:
            conn.rollback()
        except Exception:
            pass
        log.warning("CONTROLLO_AI fallite non lette: %s", str(e)[:120])
        return set()


def giro(conn, massimo: int | None = None, chiama=None, chiama_verifica=None) -> dict:
    """Il giro del controllo (_giro_controllo, come prima) e, dopo, un lotto della seconda verifica delle auto con
    sconto alto rimaste in zona grigia (24/11, ai/verifica_sconto.py: chiavi verifica_* nel risultato). La verifica
    non può far fallire il giro."""
    res = _giro_controllo(conn, massimo, chiama)
    try:
        from . import verifica_sconto as _VS
        v = _VS.giro(conn, chiama=chiama_verifica, primo=res, massimo=massimo)
        if v:
            res = dict(res, **v)
    except Exception as e:
        try:
            conn.rollback()
        except Exception:
            pass
        log.warning("VERIFICA_SCONTO_ALTO non riuscita: %s", type(e).__name__)   # solo il tipo di errore
    return res


def _giro_controllo(conn, massimo: int | None = None, chiama=None) -> dict:
    """Un giro sulle auto candidate non ancora controllate (stesso elenco di Jev). `chiama(testo, foto)` ->
    (json, token_in, token_out, modello) si sostituisce nei test."""
    import threading
    if chiama is None and not attiva():
        return {"spenta": "manca ANTHROPIC_API_KEY"}
    t0 = time.time()
    assicura_colonne(conn)
    fatte_oggi, usd_oggi, usd_rinnovi = spesa_oggi(conn)
    sito = coda_sito_fresca()
    # 18/11 (cliente: "non voglio budget"): nessun tetto di spesa né di chiamate al giorno. Restano i limiti tecnici:
    # CONTROLLO_PER_GIRO auto per giro (40), blocchi di CONTROLLO_PARALLELI, pausa su credito finito/limite (402/429/529),
    # niente richiamate di auto fallite per 6 ore e nessuna doppia chiamata sulla stessa auto allo stesso prezzo.
    # Il riuso gratuito e gli scarti dal testo girano anche durante la pausa.
    AI.registra_spesa_log(conn)
    stop = None
    if time.time() < _PAUSA["fino"]:
        stop = {"saltato": "pausa per credito/limite AI", "ripresa_tra_min": int((_PAUSA["fino"] - time.time()) / 60)}
    sql = CAND_SQL_RIPIEGO if conn.execute("SELECT to_regclass('ripiego_prudente') AS t").fetchone()["t"] else CAND_SQL
    par = dict(parametri_diesel(), quota=float(_env("JEV_QUOTA_SOGLIA", "0.7")), validi=valida_giorni())
    righe = [dict(r) for r in conn.execute(sql, par).fetchall()]
    st: Counter = Counter()
    if sito and sito.get("entra"):
        # 17/11 (notte-03): le auto che il sito ha tolto solo per lo sconto alto non controllato (e che passerebbero
        # tutto il resto), anche se non sono tra le candidate di CAND_SQL (valutazione più vecchia di 12 ore)
        per_id = {r["id"]: r for r in righe}
        sito_ids = list(sito["entra"])[:1500]
        # 18/11: per sito_in_attesa. Tutta la coda (non solo le prime 1.500 lette qui): altrimenti con più di 1.500
        # auto in coda quelle oltre sveglierebbero il giro ogni 2 minuti per sempre
        CODA_SITO.setdefault("visti_giro", set()).update(sito["entra"])
        if len(CODA_SITO["visti_giro"]) > 20000:
            CODA_SITO["visti_giro"] = set(sito["entra"])
        try:
            da_fare_ids = set()
            for r in conn.execute(CAND_SQL_SITO, dict(par, sito_ids=sito_ids)).fetchall():
                r = dict(r)
                per_id.setdefault(r["id"], r)["_sito"] = True
                da_fare_ids.add(r["id"])
            # 19/11 (stato_coda): lette da questo giro e, tra quelle, chi aspetta ancora una chiamata
            CODA_SITO.update(letti_ids=set(sito_ids), da_fare_ids=da_fare_ids, giro_t=time.time())
        except Exception as e:
            conn.rollback()
            log.warning("CONTROLLO_AI coda del sito non letta: %s", str(e)[:160])
        righe = list(per_id.values())
        st["sito_entra"] = len(sito_ids)
        st["sito_da_fare"] = sum(1 for r in righe if r.get("_sito"))
        st["sito_gia_decise"] = st["sito_entra"] - st["sito_da_fare"]     # già decise da Claude: non si richiedono
    # le auto "troppo sotto prezzo" solo con il numero (come Jev); fallite o scartate dal testo aspettano
    ora = time.time()
    pagate_fallite = fallite_da_db(conn)           # 17/11: anche dopo un riavvio (prima solo in memoria)
    CODA_SITO["fallite_db"] = set(pagate_fallite)
    CODA_SITO["usd_oggi"] = (_giorno_roma(), usd_oggi)
    righe = [r for r in righe if (r["cat"] != "dati_insufficienti" or r.get("telefono_ok") or r.get("_sito"))
             and not _da_saltare(r["id"], ora)]
    _n = len(righe)
    righe = [r for r in righe if r["id"] not in pagate_fallite]
    if _n - len(righe):
        st["fallite_da_db"] = _n - len(righe)
    # 14/11 sera (giudice): entrate solo per lo sconto fermo ma senza il limite esatto della fascia: non si rinnovano prima
    righe = [r for r in righe if not r.get("solo_sconto") or sconto_fermo(r) or r.get("_sito")]
    if sito:
        # 17/11 (notte-03): tolte dal sito a un passo che il controllo non cambia: nessuna chiamata pagata (resta il
        # riuso gratuito al prezzo nuovo). Tornano in coda da sole al primo elenco in cui passano quel passo.
        # 18/11: lo stesso per le auto con sconto alto che anche confermate resterebbero fuori (tetto dei commercianti
        # già pieno, perizia "caro"/"da verificare", margine sotto il minimo: CODA_SITO["inutili"], ~500 auto):
        # nessuna chiamata pagata finché la situazione non cambia (i diesel in più, dz, restano in coda come prima)
        def _solo_riuso(r):
            return r.get("d_fonte") == "claude" and r.get("d_prezzo") is not None and r.get("price_eur") is not None \
                and int(r["d_prezzo"]) != int(r["price_eur"])
        inutili = sito.get("inutili") or set()
        tenute = []
        for r in righe:
            if not r.get("dz") and not r.get("_sito") and (r["id"] in sito["fuori"] or r["id"] in inutili):
                st["fuori_per_altro" if r["id"] in sito["fuori"] else "non_entrerebbe_saltate"] += 1
                if not _solo_riuso(r):
                    continue
                r["_solo_riuso"] = True
            tenute.append(r)
        righe = tenute
    n_cand = len(righe)
    # 19/11 (cliente): con la coda del sito non vuota il giro prende tutta la coda (per_giro_sito), non solo 40 auto
    quante = 0 if stop else (massimo or per_giro_sito(sum(1 for r in righe if r.get("_sito"))))
    righe = ordina(righe)
    # 15/11 (giudice): le senza foto oltre la quota del giro escono PRIMA del taglio, così non tolgono il posto ai rinnovi
    _sf, _rimandate, _tenute = 0, 0, []
    for r in righe:
        if senza_foto_da_rifare(r) and not (r.get("price_eur") is not None and r.get("d_prezzo") is not None
                                             and int(r["d_prezzo"]) != int(r["price_eur"])):
            _sf += 1
            if _sf > senza_foto_per_giro():
                _rimandate += 1
                continue
        _tenute.append(r)
    sito_tot = sum(1 for r in _tenute if r.get("_sito"))
    if sito_tot:
        st["sito_in_coda"] = sito_tot
    righe = _tenute[:max(quante, per_giro()) * 2]       # qualcuna si riusa o si scarta senza chiamata
    leggere = {r["id"]: r for r in righe}
    if _rimandate:
        st["senza_foto_rimandate"] += _rimandate
    if not righe:
        return dict(stop or {}, candidate=0, in_coda=n_cand, fatte_oggi=fatte_oggi)
    auto = {a["id"]: dict(a) for a in conn.execute(AUTO_SQL, {"ids": list(leggere), "nf": n_foto_lette(),
                                                              "nconf": confronti_max()}).fetchall()}
    perizie = _perizie(conn, list(auto))
    # 9/12 (P2): chiamate col metodo nuovo ancora disponibili oggi (tetto per il costo; oltre: metodo di prima)
    posti_conferma = max(0, max_giorno_conferma() - conferme_oggi(conn)) if foto_conferma_attiva() else 0
    da_fare = []
    for r in righe:
        a = auto.get(r["id"])
        if not a:
            continue
        # 9/12 (P2): l'impronta resta sulle prime n_foto() foto anche se ne leggiamo di più (decisioni già salvate
        # riusabili come prima)
        a["_imp"] = impronta(a, list(a.get("foto") or [])[:n_foto()])
        if r.get("d_ricontrollo") and not riconfronto(r) and not (r.get("d_prezzo") is not None
                and r.get("price_eur") is not None and int(r["d_prezzo"]) != int(r["price_eur"])) \
                and not scaduta(r.get("d_at")) and not senza_foto_da_rifare(r) and not r.get("d_incompleta"):
            # 9/12 (P2): ricontrollo UNA volta col metodo nuovo; senza posti oggi resta com'è (stessa domanda col
            # metodo di prima = stessa risposta: nessuna spesa) e torna in coda domani
            if posti_conferma <= 0 or not serve_conferma(r):
                st["ricontrollo_foto_rimandate"] += 1
                (CODA_SITO.get("da_fare_ids") or set()).discard(a["id"])
                continue
            r["_ricontrollo"] = True
        elif riconfronto(r):
            # 9/12 (P4): stessa decisione allo stesso prezzo, ma giudicata su confronti diversi: si rifà (quota per giro)
            r["_riconfronto"] = True
        if r.get("d_fonte") == "claude" and not senza_foto_da_rifare(r) and not r.get("_ricontrollo") \
                and riusabile(r.get("d_prezzo"), r.get("d_impronta"), a["price_eur"], a["_imp"], r.get("d_at"),
                              confronti_diversi=confronti_cambiati(r)):
            # stesso contenuto, solo il prezzo cambiato di poco: la decisione vale anche al prezzo nuovo
            conn.execute("UPDATE decisione_ai SET prezzo=%s WHERE listing_id=%s AND fonte='claude'", (a["price_eur"], a["id"]))
            st["riusate"] += 1
            (CODA_SITO.get("da_fare_ids") or set()).discard(a["id"])
            continue
        motivo = scartata_dal_testo(a)
        if motivo:
            _salta(a["id"], "testo")                      # il sito la toglie comunque: nessuna spesa
            st["senza_chiamata:" + motivo] += 1
            continue
        if r.get("_solo_riuso"):
            continue                                      # 17/11: fuori dal sito per altro (o dosato finito): niente spesa
        if classe(r) == 3 and rinnovo_inutile(r, a):
            # 17/11 (notte-03): stessa richiesta di 14 giorni fa → stessa risposta: si segna verificata, nessuna spesa
            conn.execute("UPDATE decisione_ai SET risposta = risposta || jsonb_build_object('_verificata_at', now()::text) "
                         "WHERE listing_id=%s AND fonte='claude'", (a["id"],))
            st["rinnovi_inutili_evitati"] += 1
            (CODA_SITO.get("da_fare_ids") or set()).discard(a["id"])     # controllata: non resta "mai controllata"
            continue
        a["_conferma"] = serve_conferma(r)
        a["_sito"] = bool(r.get("_sito"))
        if a["_conferma"] and int(a.get("n_foto") or 0) <= 0:
            # 17/11: sconto alto senza foto: il sito la ammette solo con le foto viste, la chiamata non servirebbe
            _salta(a["id"], "senza_foto")
            st["senza_chiamata:sconto_alto_senza_foto"] += 1
            continue
        if len(da_fare) < quante:
            if senza_foto_da_rifare(r) and not (r.get("price_eur") is not None
                                                 and int(r["d_prezzo"]) != int(r["price_eur"])):
                if st["senza_foto_in_giro"] >= senza_foto_per_giro():
                    st["senza_foto_rimandate"] += 1      # quota del giro finita: resta in coda per il giro dopo
                    continue
                st["senza_foto_in_giro"] += 1
            if r.get("_riconfronto"):
                if st["riconfronto_in_giro"] >= riconfronto_per_giro():
                    st["riconfronto_rimandate"] += 1      # quota del giro finita: resta in coda per il giro dopo
                    continue
                st["riconfronto_in_giro"] += 1
            a["_classe"] = classe(r)
            # 9/12 (P2): sconto alto (serve la conferma) → metodo con più foto, finché ci sono posti oggi
            if a["_conferma"] and posti_conferma > 0:
                a["_metodo"] = METODO_CONFERMA
                posti_conferma -= 1
                _conta_conferma()
                st["foto_conferma"] += 1
                if r.get("_ricontrollo"):
                    st["ricontrollo_foto"] += 1
            elif r.get("_ricontrollo"):
                st["ricontrollo_foto_rimandate"] += 1
                continue
            da_fare.append(a)
        elif r.get("_sito"):
            st["sito_restanti"] += 1                     # 19/11: al giro dopo (entro 2 minuti, web/app.py)
    # 19/11: anche le auto della coda del sito rimaste oltre il taglio delle righe lette
    st["sito_restanti"] += sum(1 for r in _tenute[len(righe):] if r.get("_sito"))
    if not st["sito_restanti"]:
        del st["sito_restanti"]
    if len(_SALTATE) > 5000:
        for k in [k for k, t in _SALTATE.items() if time.time() - t > 24 * 3600]:
            _SALTATE.pop(k, None)
    if len(_MOTIVO_SALTO) > len(_SALTATE):
        for k in [k for k in list(_MOTIVO_SALTO) if k not in _SALTATE]:
            _MOTIVO_SALTO.pop(k, None)
    conn.commit()
    if stop:
        return dict(stop, candidate=0, in_coda=n_cand, **dict(st))
    http = None
    if modo_foto() == "base64" and n_foto():
        try:                                       # un solo client per le foto del giro (chiuso alla fine)
            import httpx
            from ..web.foto import UA
            http = httpx.Client(timeout=15, follow_redirects=True, headers={"User-Agent": UA})
        except Exception:
            http = None
    blocco = max(1, int(_env("CONTROLLO_PARALLELI", "3")))
    lock = threading.Lock()                        # la connessione si usa da un thread alla volta
    token_tot = [0, 0]
    spesa = {"usd": usd_oggi, "rinnovi": usd_rinnovi, "sito": 0.0}
    mis = _misura_oggi()
    sul_sito = (sito or {}).get("sul_sito") or set()
    from ..web import sito_regole as _SR
    g_sito = _SR.Regole.da_env()
    nuove_targhe: list[int] = []
    fermo = False

    def paga_per(lid, rinnovo=False, del_sito=False):
        def paga(tin, tout, modello):
            # 13/11 (giudice C2): la spesa si registra e si conferma SUBITO dopo la chiamata (anche se poi il giro cade)
            with lock:
                c = AI.costo(modello, tin, tout)
                if rinnovo:
                    spesa["rinnovi"] += c
                # 17/11 (notte-03): misura delle auto entrate per dollaro (coda_dal_sito conta le entrate)
                info = mis["pagate"].setdefault(lid, {"usd": 0.0, "sito": del_sito, "era_dentro": lid in sul_sito})
                info["usd"] += c
                mis["usd"] += c
                if del_sito:
                    mis["usd_sito"] += c
                    spesa["sito"] += c
                try:
                    _registra_spesa(conn, lid, [(tin, tout, modello)], TASK_RINNOVO if rinnovo else TASK)
                    conn.commit()
                except Exception as e:
                    log.warning("CONTROLLO_AI spesa non registrata: %s", str(e)[:120])
                token_tot[0] += tin
                token_tot[1] += tout
                spesa["usd"] += AI.costo(modello, tin, tout)
        return paga

    def uno(a):
        try:
            conf = a.get("confronti") or []
            if isinstance(conf, str):
                conf = json.loads(conf)
            # 9/12 (P2): col metodo di prima blocchi_foto manda le prime n_foto() come sempre (AUTO_SQL ne legge di più)
            return a, controlla(a, list(a.get("foto") or []), conf, perizie.get(a["id"]), chiama=chiama, http=http,
                                paga=paga_per(a["id"], a.get("_classe") == 3, a.get("_sito")),
                                serve_foto=bool(a.get("_conferma")), metodo=a.get("_metodo"))
        except Exception as e:                     # un'auto rotta non ferma il blocco
            return a, {"x": None, "errore": e, "token": [], "foto": 0}

    def esito(a, res):
        e = res["errore"]
        if isinstance(e, FotoNonScaricabili):
            st["foto_non_scaricate_senza_spesa"] += 1      # 17/11: nessuna chiamata, si riprova tra 6 ore
            _segna_fallita(a["id"])
            return False
        if e is not None:
            st["errore" if not isinstance(e, ControlloNonValido) else "non_valida"] += 1
            tipo = _tipo_errore(e)
            if tipo:
                from . import perizia as PER
                _PAUSA["fino"] = time.time() + PER.pausa_per(e)
                st["pausa_" + tipo] += 1
                log.warning("CONTROLLO_AI %s: pausa di %d minuti (%s)", tipo, PER.pausa_per(e) // 60, str(e)[:160])
                return True
            _segna_fallita(a["id"])                # niente ripagamenti: per 6 ore non si richiama
            if st["errore"] + st["non_valida"] <= 3:
                log.warning("CONTROLLO_AI %s non riuscito: %s", a["id"], str(e)[:200])
            return st["errore"] >= 5 and not st["fatte"]
        x = res["x"]
        if a.get("conf_imp"):
            x["_conf_imp"] = a["conf_imp"]                 # 9/12 (P4): i confronti su cui è stata data la risposta
        tent = tentativi_foto(a, leggere.get(a["id"]), x)
        salva(conn, a, x, a["_imp"], sum(t[0] for t in res["token"]), tent)
        if tent:
            st["senza_foto_viste"] += 1
        _FALLITE.pop(a["id"], None)
        (CODA_SITO.get("da_fare_ids") or set()).discard(a["id"])
        st["fatte"] += 1
        st[f"decisione:{x['decisione']}"] += 1
        st["con_foto"] += 1 if x.get("_foto") else 0
        for chiave, motivo in (("guasto", "guasto"), ("danni_foto", "danni_nelle_foto"), ("truffa", "truffa_alta")):
            if (x.get(chiave) or 0) >= .7:
                st[motivo] += 1
        if x.get("km_credibili") is not None and x["km_credibili"] <= .3:
            st["km_non_credibili"] += 1
        if x.get("versione_ok") is not None and x["versione_ok"] < .25:
            st["versioni_molto_diverse"] += 1
        if sconto_alto(leggere[a["id"]].get("m"), a["price_eur"]):
            st["sconto_alto"] += 1
        if a.get("_conferma"):
            ok = confermabile(x, g_sito)
            st["conferma_fatte"] += 1
            st["conferma_ok"] += 1 if ok else 0
            if a.get("_sito"):
                st["sito_fatte"] += 1
                st["sito_confermabili"] += 1 if ok else 0
        if x.get("targa_visibile") is not None:
            et = ("foto_internet" if (x.get("foto_internet") or 0) >= .7 else
                  "visibile" if x["targa_visibile"] >= .7 else "coperta" if x["targa_visibile"] <= .3 else "incerta")
            conn.execute("INSERT INTO controllo_targa (listing_id, esito, foto) VALUES (%s,%s,%s) "
                         "ON CONFLICT (listing_id) DO UPDATE SET esito=EXCLUDED.esito, foto=EXCLUDED.foto, "
                         "checked_at=now()", (a["id"], et, x.get("_foto") or 0))
            if et == "visibile" and a.get("cat") == "dati_insufficienti":
                nuove_targhe.append(a["id"])
        return False

    try:
        with ThreadPoolExecutor(max_workers=blocco) as ex:
            for k in range(0, len(da_fare), blocco):
                parte = da_fare[k:k + blocco]          # 18/11: nessun budget, solo il limite per giro
                for a, res in ex.map(uno, parte):
                    with lock:
                        try:
                            fermo = esito(a, res) or fermo
                            conn.commit()
                        except Exception as e:     # errore del database su un'auto: le altre vanno avanti
                            try:
                                conn.rollback()
                            except Exception:
                                pass
                            _segna_fallita(a["id"])
                            st["errore_salvataggio"] += 1
                            log.warning("CONTROLLO_AI %s non salvato: %s", a["id"], str(e)[:200])
                if fermo:
                    break
    finally:
        if http is not None:
            http.close()
        conn.commit()
    if nuove_targhe:
        try:
            from ..pipeline.tempo_reale import valuta_e_pubblica
            st2 = Counter()
            valuta_e_pubblica(conn, nuove_targhe, st2)
            conn.commit()
            st["rivalutate_con_targa"] = len(nuove_targhe)
            st["pubblicate"] = st2.get("pubblicate", 0)
        except Exception as e:
            conn.rollback()
            log.warning("CONTROLLO_AI rivalutazione con targa non riuscita: %s", str(e)[:200])
    usd = AI.costo(AI.MODEL_FAST, token_tot[0], token_tot[1])
    res = {"fonte": "claude", "modello": AI.MODEL_FAST, "candidate": len(da_fare), "in_coda": n_cand,
           "secondi": round(time.time() - t0), "token_in": token_tot[0], "token_out": token_tot[1],
           "costo_usd": round(usd, 4), "usd_auto": round(usd / max(1, st["fatte"] + st["non_valida"]), 5),
           "fatte_oggi": fatte_oggi + st["fatte"], "usd_oggi": round(spesa["usd"], 4), "budget_usd": None,
           "rinnovi_usd": round(spesa["rinnovi"], 4), "sito_usd": round(spesa["sito"], 4),
           # 17/11 (notte-03): auto ENTRATE sul sito dopo un controllo pagato oggi (misurate da coda_dal_sito al
           # prossimo elenco) per dollaro speso oggi dal processo
           "entrate_oggi": len(mis["entrate"]), "entrate_sito_oggi": len(mis["entrate_sito"]),
           "entrate_per_usd": round(len(mis["entrate"]) / mis["usd"], 1) if mis["usd"] else None,
           "entrate_sito_per_usd": round(len(mis["entrate_sito"]) / mis["usd_sito"], 1) if mis["usd_sito"] else None,
           "foto": f"{n_foto()}x{_env('CONTROLLO_FOTO_LATO', '512')}px {modo_foto()}",
           # 9/12 (P2): metodo delle auto con sconto alto e posti rimasti oggi
           "foto_sconto_alto": (f"{n_foto_conferma()}x{lato_conferma()}px, tetto {max_giorno_conferma()}/giorno"
                                if foto_conferma_attiva() else "come le altre"), **dict(st)}
    for k in ("sito_in_coda", "sito_fatte", "sito_confermabili", "sito_restanti"):
        res.setdefault(k, 0)                       # 19/11: sempre nella riga (convergenza della coda del sito)
    CODA_SITO["usd_oggi"] = (_giorno_roma(), res["usd_oggi"])
    try:
        _eta_coda(_conta_coda(), progresso=bool(st["sito_fatte"]))
    except Exception:
        pass
    log.warning("JEV_GIRO %s", json.dumps(res, ensure_ascii=False))   # stesso nome di riga di Jev (sentinella, cruscotti)
    return res
