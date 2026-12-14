"""Inserimento automatico di un'auto nel gestionale (28/11, richiesta del cliente: "l'AI faccia tutto da sola: le
foto, legge la targa, trova il modello esatto, compila tutto e suggerisce il prezzo perfetto; i km lasciarli liberi").

Percorso (pagina "Aggiungi auto" del gestionale, static/scovo/gestionale_inserimento.js):
 1. foto: 8-20, ridotte nel telefono, caricate una alla volta in una BOZZA (gestionale_inserimenti);
 2. analisi in sottofondo: UNA chiamata AI con tutte le foto (ai.client.MODEL_FAST, consumi in ai_usage, stessi
    meccanismi di costo del sito) → targa letta (+confidenza), tipo di ogni foto, ordine consigliato, problemi, colore,
    carrozzeria, marca/modello stimati, difetti visibili;
 3. targa → integrazioni/visura_targa (cache per targa); senza chiave si va avanti con le stime delle foto;
 4. versione esatta: tra le versioni dei NOSTRI confronti (pricing/valore_base.carica, stesse basi del prezzo),
    punteggio su potenza/cilindrata/testo, l'AI fa da arbitro se restano più candidati; "sicura" o "da confermare";
 5. km: SOLO il commerciante, campo vuoto e obbligatorio, con l'aiuto "tipico per quest'età" mai precompilato;
 6. prezzo consigliato appena ci sono i km: gestionale_uscite.prezzo_giusto (valore_base.stima_prudente, mediana dei
    confronti arrotondata in giù): MAI sopra la mediana, nessun numero con pochi confronti ("dati insufficienti");
 7. descrizione AI in italiano, tedesco e inglese (mobile.de), tono da salone serio, modificabile;
 8. foto esterne migliorate (integrazioni/foto_ai, in coda in sottofondo, prima/dopo): solo se c'è FOTO_AI_KEY;
    29/11 modo risparmio: copertina con l'AI del fornitore, altre (fino a FOTO_AI_MAX_PER_AUTO) scontornate e
    ricomposte in locale nello showroom del salone, 4K, controllo "auto identica", cache, costo stimato per auto;
 9. "Salva": l'auto entra in gestionale_auto + gestionale_foto (stesse tabelle del gestionale v1).
Senza chiavi esterne funziona lo stesso: analisi AI delle foto e marca/modello/versione scelti dalla lista.

Regola "targa mai in pubblico": la targa sta cifrata nella bozza (visura_targa.cifra) e, salvata l'auto, nella colonna
riservata gestionale_auto.targa che il gestionale v1 non mette mai in mini-sito, feed, esportazioni standard. Non va
mai nei log, nei testi degli annunci (togli_targa), all'AI che scrive i testi, nei messaggi d'errore. Le foto della
bozza si vedono solo con un indirizzo firmato e senza cache pubblica; nelle foto pubblicate la targa si copre.
Nessuna regola del sito degli affari cambia qui (SOGLIE_PV, valore_base, regole.py restano come sono).
"""
from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import io
import json
import logging
import re
import threading
import time

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from . import gestionale as G
from . import gestionale_uscite as U
from ..integrazioni import foto_ai as FA
from ..integrazioni import visura_targa as VT

log = logging.getLogger("gestionale.inserimento")

FOTO_MIN = 8                    # consigliate (sotto si avvisa, non si blocca)
FOTO_MAX = 20
LATO_BOZZA = 1920               # foto della bozza (anche ingresso per il fornitore foto)
LATO_AI = 1024                  # foto mandate all'AI (la targa deve restare leggibile)
LATO_MIGLIORATA = FA.LATO_4K     # 29/11 (cliente): foto esterne lavorate in 4K (3840 px di lato lungo)
CONF_TARGA = 0.6                # sotto questa confidenza la targa si fa confermare prima della visura (che si paga)
BOZZA_GIORNI = 3                # una bozza aperta da meno di così si riprende
ANALISI_MORTA_S = 300
MIGLIORA_MORTA_S = 600
BASE_CACHE_S = 900
BASI_MAX = 8
TETTI_GIORNO = {"vision_ai": 40, "visura": 30, "versione_ai": 80, "testi_ai": 60, "foto_ai": 300}

TIPI_FOTO = {"tre_quarti_anteriore": "3/4 anteriore", "laterale_sx": "Laterale sinistro", "anteriore": "Anteriore",
             "tre_quarti_posteriore": "3/4 posteriore", "posteriore": "Posteriore", "laterale_dx": "Laterale destro",
             "interni": "Interni", "cruscotto": "Cruscotto e km", "bagagliaio": "Bagagliaio", "motore": "Motore",
             "altro": "Altro"}
ORDINE_TIPI = list(TIPI_FOTO)                      # ordine consigliato degli annunci: copertina 3/4 anteriore
ESTERNE = {"tre_quarti_anteriore", "laterale_sx", "anteriore", "tre_quarti_posteriore", "posteriore", "laterale_dx"}
PROBLEMI = {"scura": "scura", "mossa": "mossa o sfocata", "riflessi": "con riflessi forti", "tagliata": "tagliata",
            "sporca": "auto sporca", "controluce": "in controluce", "lontana": "auto troppo lontana",
            "persone": "con persone riconoscibili"}
CARROZZERIE = {"berlina": "Berlina", "station_wagon": "Station wagon", "suv": "SUV / Fuoristrada",
               "monovolume": "Monovolume", "coupe": "Coupé", "cabrio": "Cabrio", "citycar": "City car",
               "furgone": "Furgone", "pickup": "Pick-up"}
CAMPI_SCHEDA = ("marca", "modello", "versione", "anno", "prima_immatricolazione", "carburante", "cambio", "potenza_kw",
                "cilindrata_cc", "euro", "porte", "posti", "carrozzeria", "colore")
FONTI = ("targa", "foto", "ai", "annuncio", "mano")
PRIORITA = {"ai": 1, "foto": 2, "targa": 3, "annuncio": 3, "mano": 4}
FONTI_CERTE = ("targa", "annuncio", "mano")     # dati che non serve ricomprare dal servizio targhe
CAMPI_VISURA = ("versione", "potenza_kw", "carburante")

# Ganci per i test (None = il vero): AI, fornitori, lavoro in sottofondo.
CHIEDI = None                   # funzione come ai.client.ask_json
DISPONIBILE = None              # funzione () -> bool
VISURA = None                   # visura_targa.Provider
FOTO = None                     # foto_ai.Provider
FOTO_ATTIVO = None              # nome del fornitore foto (per i test senza variabili d'ambiente)


def _app():
    return G._app()


def _err(status: int, msg: str):
    G._err(status, msg)


def _in_sottofondo(fn, *args) -> None:
    threading.Thread(target=fn, args=args, daemon=True, name="gestionale-inserimento").start()


def _j(v, vuoto=None):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            return vuoto
    return vuoto if v is None else v


def _ai():
    from ..ai import client as ai
    chiedi = CHIEDI or ai.ask_json
    disp = DISPONIBILE or (ai.available if CHIEDI is None else (lambda: True))
    return chiedi, disp, ai


def foto_ai_attivo() -> str | None:
    if FOTO is not None:
        return FOTO.nome
    return FOTO_ATTIVO or FA.provider_attivo()


def visura_attiva() -> str | None:
    if VISURA is not None:
        return VISURA.nome
    return VT.provider_attivo()


# ------------------------------------------------------------------ nomi
_MARCHE_NOMI = {"bmw": "BMW", "ds": "DS", "mg": "MG", "dr": "DR", "byd": "BYD", "mercedes-benz": "Mercedes-Benz",
                "land-rover": "Land Rover", "lynk-co": "Lynk & Co", "alfa-romeo": "Alfa Romeo", "citroen": "Citroën",
                "ssangyong": "SsangYong", "kia": "Kia", "mini": "MINI", "seat": "SEAT", "cupra": "Cupra"}


def slug_marca(v) -> str | None:
    from ..core.normalize import canon_make, slug
    from ..core.vehicles import MAKES
    s = str(v or "").strip().lower()
    if not s:
        return None
    return MAKES.get(s) or canon_make(slug(s))


def nome_marca(v) -> str | None:
    s = slug_marca(v)
    if not s:
        return None
    return _MARCHE_NOMI.get(s) or s.replace("-", " ").title()


def nome_modello(v) -> str | None:
    t = re.sub(r"\s+", " ", str(v or "")).strip()
    if not t:
        return None
    if t == t.lower():
        return t.replace("-", " ").title()
    if t.isupper() and len(t) >= 4 and t.replace(" ", "").isalpha():
        return t.title()
    return t[:1].upper() + t[1:] if t.islower() else t


def marche() -> list[dict]:
    from ..core.vehicles import MAKES
    return sorted(({"v": nome_marca(s), "slug": s} for s in set(MAKES.values())), key=lambda m: m["v"].lower())


def carrozzeria(v) -> str | None:
    t = str(v or "").strip().lower()
    if not t:
        return None
    if t in CARROZZERIE:
        return t
    for parole, k in ((("station", "sw", "wagon", "touring", "avant", "variant", "familiare"), "station_wagon"),
                      (("suv", "fuoristrada", "crossover", "4x4"), "suv"), (("monovolume", "mpv", "van"), "monovolume"),
                      (("coup",), "coupe"), (("cabrio", "spider", "roadster", "decappott"), "cabrio"),
                      (("city", "utilitaria"), "citycar"), (("furgon", "commerciale"), "furgone"), (("pick",), "pickup"),
                      (("berlina", "hatch", "sedan", "segmento", "compatta", "5 porte", "3 porte"), "berlina")):
        if any(p in t for p in parole):
            return k
    return None


def carrozzeria_scheda(v) -> str | None:
    """28/11 (revisione): la scheda del gestionale e i portali (gestionale_canali.CARROZZERIE) scrivono "station wagon"
    e "pick-up", l'inserimento "station_wagon" e "pickup": salvata così, la scheda non la mostrava e l'estensione non
    la compilava."""
    k = carrozzeria(v)
    return {"station_wagon": "station wagon", "pickup": "pick-up"}.get(k, k) if k else None


# ------------------------------------------------------------------ targa nei testi
_RE_TARGA_TESTO = re.compile(r"\b[A-Z]{2}\s?-?\d{3}\s?-?[A-Z]{2}\b", re.I)


def togli_targa(testo: str | None, targa: str | None = None) -> str | None:
    """Nessuna targa nei testi pubblici: né quella dell'auto né qualcosa che le somigli."""
    if testo is None:
        return None
    t = str(testo)
    if targa:
        n = VT.normalizza(targa)
        if n:
            t = re.sub(r"\s?-?".join(re.escape(c) for c in n), "", t, flags=re.I)
    return _RE_TARGA_TESTO.sub("", t).replace("  ", " ").strip()


# ------------------------------------------------------------------ 2. analisi AI delle foto
SISTEMA_VISIONE = """Sei il fotografo e perito di un salone di auto usate italiano. Ricevi le foto di UNA sola auto, \
numerate da 0. Guarda tutte le foto e rispondi SOLO con un oggetto JSON, senza testo prima o dopo:
{"targa": {"testo": "AB123CD" oppure null, "confidenza": 0-1, "foto": numero della foto dove si legge meglio},
 "foto": [{"n": 0, "tipo": uno tra "tre_quarti_anteriore","anteriore","laterale_sx","laterale_dx",\
"tre_quarti_posteriore","posteriore","interni","cruscotto","bagagliaio","motore","altro",
           "problemi": elenco tra "scura","mossa","riflessi","tagliata","sporca","controluce","lontana","persone",
           "targa_box": [x0,y0,x1,y1] riquadro della targa in frazioni 0-1 della foto (sinistra, alto, destra, basso) \
oppure null}],
 "ordine": [numeri delle foto nell'ordine consigliato per l'annuncio: prima la 3/4 anteriore, poi lati, retro, interni],
 "mancano": elenco di inquadrature utili che mancano, tra "anteriore","posteriore","laterale","tre_quarti","interni",\
"cruscotto","bagagliaio",
 "colore": colore della carrozzeria in italiano (es. "Grigio metallizzato") o null,
 "carrozzeria": uno tra "berlina","station_wagon","suv","monovolume","coupe","cabrio","citycar","furgone","pickup" o null,
 "marca": marca stimata o null, "modello": modello stimato o null, "confidenza_modello": 0-1,
 "versione_indizi": sigle o scritte viste (es. "TDI", "GT Line", "4MOTION") o null,
 "anno_stimato": anno o null, "carburante": "benzina"|"diesel"|"gpl"|"metano"|"ibrida"|"elettrica"|null,
 "cambio": "manuale"|"automatico"|null (dalla leva o dal selettore negli interni),
 "difetti_visibili": elenco breve in italiano dei danni o dell'usura che SI VEDONO (graffi, ammaccature, cerchi \
segnati, sedili consumati), vuoto se non se ne vedono,
 "dotazioni_viste": elenco breve di dotazioni che si vedono con certezza (es. "Navigatore", "Sedili in pelle", \
"Tetto apribile", "Cerchi in lega")}
Regole: la targa solo se la leggi davvero (formato italiano AB123CD), altrimenti null; non inventare; \
NON leggere né riportare i km del contachilometri."""


def _foto_ai_blocco(jpeg: bytes) -> dict:
    from PIL import Image
    im = Image.open(io.BytesIO(jpeg)).convert("RGB")
    im.thumbnail((LATO_AI, LATO_AI))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=82)
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                        "data": base64.b64encode(out.getvalue()).decode()}}


def _float(v, lo=0.0, hi=1.0, vuoto=0.0) -> float:
    try:
        return max(lo, min(hi, float(v)))
    except (TypeError, ValueError):
        return vuoto


def normalizza_analisi(d, n: int) -> dict:
    """Risposta dell'AI → forma controllata (tipi ammessi, indici validi, targa nel formato giusto)."""
    d = d if isinstance(d, dict) else {}
    foto = [{"tipo": "altro", "problemi": [], "targa_box": None} for _ in range(n)]
    for i, f in enumerate(d.get("foto") or []):
        if not isinstance(f, dict):
            continue
        k = f.get("n", i)
        if not isinstance(k, int) or not 0 <= k < n:
            continue
        tipo = str(f.get("tipo") or "altro")
        box = f.get("targa_box")
        box = [round(_float(x), 4) for x in box] if isinstance(box, list) and len(box) == 4 else None
        foto[k] = {"tipo": tipo if tipo in TIPI_FOTO else "altro",
                   "problemi": [p for p in (f.get("problemi") or []) if p in PROBLEMI][:4], "targa_box": box}
    t = d.get("targa") if isinstance(d.get("targa"), dict) else {}
    testo = VT.normalizza(t.get("testo"))
    targa = {"testo": testo if VT.valida(testo) else None, "confidenza": _float(t.get("confidenza")),
             "foto": t.get("foto") if isinstance(t.get("foto"), int) and 0 <= t["foto"] < n else None}
    if not targa["testo"]:
        targa["confidenza"] = 0.0
    ordine = [k for k in (d.get("ordine") or []) if isinstance(k, int) and 0 <= k < n]
    car = str(d.get("carburante") or "").lower()
    cam = str(d.get("cambio") or "").lower()

    def testo_breve(v, m):
        s = re.sub(r"\s+", " ", str(v or "")).strip()
        return s[:m] or None

    anno = d.get("anno_stimato")
    return {"targa": targa, "foto": foto, "ordine": list(dict.fromkeys(ordine)),
            "mancano": [str(x) for x in (d.get("mancano") or []) if isinstance(x, str)][:8],
            "colore": testo_breve(d.get("colore"), 40), "carrozzeria": carrozzeria(d.get("carrozzeria")),
            "marca": testo_breve(d.get("marca"), 40), "modello": testo_breve(d.get("modello"), 60),
            "confidenza_modello": _float(d.get("confidenza_modello")),
            "versione_indizi": testo_breve(d.get("versione_indizi"), 80),
            "anno_stimato": int(anno) if isinstance(anno, (int, float)) and 1950 <= anno <= 2100 else None,
            "carburante": car if car in U.CARBURANTI else None, "cambio": cam if cam in U.CAMBI else None,
            "difetti_visibili": [testo_breve(x, 120) for x in (d.get("difetti_visibili") or []) if testo_breve(x, 120)][:8],
            "dotazioni_viste": [testo_breve(x, 60) for x in (d.get("dotazioni_viste") or []) if testo_breve(x, 60)][:15]}


def analisi_vuota(n: int, messaggio: str | None = None) -> dict:
    a = normalizza_analisi({}, n)
    a["messaggio"] = messaggio
    return a


def analizza_foto(jpegs: list[bytes], usage_sink=None) -> dict:
    """UNA chiamata AI per tutte le foto (al massimo FOTO_MAX). Senza AI: analisi vuota con il motivo."""
    chiedi, disponibile, ai = _ai()
    n = len(jpegs)
    if not n:
        return analisi_vuota(0, "Nessuna foto")
    if not disponibile():
        return analisi_vuota(n, "Analisi AI non disponibile: scegli marca, modello e versione dalla lista")
    contenuto = []
    for i, j in enumerate(jpegs[:FOTO_MAX]):
        try:
            contenuto += [{"type": "text", "text": f"Foto {i}:"}, _foto_ai_blocco(j)]
        except Exception:
            contenuto.append({"type": "text", "text": f"Foto {i}: file non leggibile"})
    contenuto.append({"type": "text", "text": f"Sono {n} foto. Rispondi con il JSON."})
    try:
        r = chiedi("gestionale_inserimento_foto", ai.MODEL_FAST, SISTEMA_VISIONE, contenuto, max_tokens=2500,
                   usage_sink=usage_sink)
        a = normalizza_analisi(r.data, n)
        a["messaggio"] = None
    except Exception as e:
        log.warning("INSERIMENTO analisi AI non riuscita: %s", type(e).__name__)
        a = analisi_vuota(n, "L'analisi AI non è riuscita: riprova o scegli i dati dalla lista")
    a["ai_chiamata"] = True              # anche se non è riuscita: la chiamata si paga e conta nel tetto
    return a


def ordine_consigliato(tipi: list[str], ordine_ai: list[int] | None = None) -> list[int]:
    """Indici delle foto nell'ordine degli annunci: per tipo (3/4 anteriore in copertina), a parità l'ordine dell'AI."""
    pos_ai = {k: i for i, k in enumerate(ordine_ai or [])}
    return sorted(range(len(tipi)), key=lambda i: (ORDINE_TIPI.index(tipi[i]) if tipi[i] in ORDINE_TIPI else 99,
                                                    pos_ai.get(i, 99), i))


def avvisi_foto(analisi: dict, n_foto: int) -> list[str]:
    out = []
    if n_foto < FOTO_MIN:
        out.append(f"Hai {n_foto} foto: per un annuncio che vende ne servono almeno {FOTO_MIN}")
    tipi = {f["tipo"] for f in analisi.get("foto") or []}
    if analisi.get("messaggio") is None and n_foto:
        for t, frase in (("posteriore", "Manca la foto posteriore"), ("interni", "Manca una foto degli interni"),
                         ("cruscotto", "Manca la foto del cruscotto")):
            alt = {"posteriore": {"posteriore", "tre_quarti_posteriore"}}.get(t, {t})
            if not tipi & alt:
                out.append(frase)
        if not tipi & {"tre_quarti_anteriore", "anteriore"}:
            out.append("Manca una foto anteriore o 3/4 anteriore per la copertina")
    for i, f in enumerate(analisi.get("foto") or []):
        if f.get("problemi"):
            out.append(f"Foto {i + 1}: " + ", ".join(PROBLEMI[p] for p in f["problemi"]))
    return out[:12]


# ------------------------------------------------------------------ campi con la loro provenienza
def imposta(campi: dict, k: str, v, da: str, controlla: bool = False) -> None:
    """Scrive il campo solo se la fonte non è meno affidabile di quella che c'è (quello scritto a mano resta)."""
    if v in (None, "", []):
        return
    prima = campi.get(k)
    if prima and PRIORITA.get(prima.get("da"), 0) > PRIORITA[da]:
        return
    campi[k] = {"v": v, "da": da, "controlla": bool(controlla)}


def campi_da_visura(campi: dict, d: dict) -> None:
    imposta(campi, "marca", nome_marca(d.get("marca")) or d.get("marca"), "targa")
    imposta(campi, "modello", nome_modello(d.get("modello")), "targa")
    for k in ("anno", "prima_immatricolazione", "carburante", "cambio", "potenza_kw", "cilindrata_cc", "euro",
              "porte", "posti"):
        imposta(campi, k, d.get(k), "targa")
    imposta(campi, "carrozzeria", carrozzeria(d.get("carrozzeria")), "targa")


def campi_da_analisi(campi: dict, a: dict) -> None:
    imposta(campi, "colore", a.get("colore"), "foto", controlla=False)
    imposta(campi, "carrozzeria", a.get("carrozzeria"), "foto", controlla=True)
    sicuro = (a.get("confidenza_modello") or 0) >= 0.85
    imposta(campi, "marca", nome_marca(a.get("marca")) or a.get("marca"), "ai", controlla=not sicuro)
    imposta(campi, "modello", nome_modello(a.get("modello")), "ai", controlla=not sicuro)
    imposta(campi, "anno", a.get("anno_stimato"), "ai", controlla=True)
    imposta(campi, "carburante", a.get("carburante"), "ai", controlla=True)
    imposta(campi, "cambio", a.get("cambio"), "foto", controlla=True)


def dati_certi(campi: dict) -> bool:
    """29/11: marca, modello, versione, kW e alimentazione già certi (scheda scritta dal commerciante, annuncio
    importato con dati completi, visura già fatta): la visura a pagamento non serve."""
    return all((campi.get(k) or {}).get("v") not in (None, "") and (campi.get(k) or {}).get("da") in FONTI_CERTE
               for k in ("marca", "modello") + CAMPI_VISURA)


def valori(campi: dict) -> dict:
    return {k: (campi.get(k) or {}).get("v") for k in CAMPI_SCHEDA}


# ------------------------------------------------------------------ 4. versione esatta
def _parole(s) -> set:
    t = re.sub(r"[^a-z0-9.]+", " ", str(s or "").lower())
    return {w for w in t.split() if len(w) > 1 and w not in {"cv", "kw", "ps", "hp", "porte", "5p", "3p"}}


def _chiave_versione(s) -> str:
    """"1.6 TDI 115cv Business" e "1.6 TDI 115 CV Business" sono la stessa versione."""
    t = re.sub(r"(\d)([a-z])", r"\1 \2", str(s or "").lower())
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def candidati_versione(base: dict | None, dati: dict, max_n: int = 6) -> list[dict]:
    """Versioni presenti nei nostri confronti del gruppo (commercianti e vendute), con un punteggio di somiglianza ai
    dati tecnici (targa o scheda): potenza ±10% (versione_tecnica.TOL_KW), cilindrata ±0,15 l, sigle in comune."""
    from ..pricing import versione_tecnica as VTec
    righe = []
    for k in ("D", "V", "Dv"):
        righe += list((base or {}).get(k) or [])
    kw = dati.get("potenza_kw")
    litri = (dati.get("cilindrata_cc") or 0) / 1000 or None
    anno = dati.get("anno")
    cambio = dati.get("cambio")
    parole = _parole(f"{dati.get('versione') or ''} {dati.get('descrizione') or ''} {dati.get('versione_indizi') or ''}")
    gruppi: dict = {}
    for r in righe:
        v = str(r.get("version_raw") or "").strip()
        if not v or len(v) < 2:
            continue
        if anno and r.get("year") and abs(int(r["year"]) - int(anno)) > 3:
            continue
        if cambio and r.get("gearbox") and r["gearbox"] != cambio:
            continue
        rkw = r.get("power_kw") or VTec.kw_da_testo(v)
        punti = 0.0
        if kw and rkw:
            d = abs(float(rkw) - float(kw)) / float(kw)
            if d > VTec.TOL_KW:
                continue
            punti += 3 if d <= 0.04 else 2
        rl = VTec.litri_da_testo(v)
        if litri and rl:
            if abs(rl - litri) > VTec.TOL_LITRI + 1e-9:
                continue
            punti += 1.5
        pv = _parole(v)
        if parole and pv:
            punti += 3 * len(parole & pv) / max(1, len(pv | parole)) * 2
        g = gruppi.setdefault(_chiave_versione(v), {"etichette": {}, "kw": [], "n": 0, "punti": 0.0})
        g["etichette"][v] = g["etichette"].get(v, 0) + 1
        if rkw:
            g["kw"].append(float(rkw))
        g["n"] += 1
        g["punti"] = max(g["punti"], punti)
    out = []
    for g in gruppi.values():
        et = max(g["etichette"].items(), key=lambda x: (x[1], len(x[0])))[0]
        kws = sorted(g["kw"])
        out.append({"versione": et[:160], "kw": int(round(kws[len(kws) // 2])) if kws else None, "n": g["n"],
                    "punti": round(g["punti"] + min(g["n"], 20) / 40, 3)})
    out.sort(key=lambda c: (-c["punti"], -c["n"], c["versione"]))
    return out[:max_n]


SISTEMA_VERSIONE = """Sei un esperto di auto. Ti do i dati tecnici di un'auto (dalla visura della targa o dalla \
scheda) e un elenco numerato di versioni come le scrivono gli annunci. Scegli la versione che corrisponde ESATTAMENTE \
(stesso motore e potenza; l'allestimento se si capisce). Se non puoi esserne sicuro dillo. Rispondi SOLO con JSON:
{"indice": numero della versione scelta oppure null, "confidenza": 0-1, "motivo": breve, in italiano}"""


def scegli_versione(dati: dict, candidati: list[dict], usage_sink=None, ai_ok: bool = True) -> dict:
    """{"scelta", "sicura", "alternative", "da" (targa|dati|ai|nessuna), "testo"}. `ai_ok` False: niente arbitro AI
    (tetto del giorno). Se l'arbitro è stato chiamato il risultato ha "ai_chiamata": True."""
    da_targa = bool(dati.get("_da_targa"))
    vis = (dati.get("versione") or "").strip() or None
    alt = [c["versione"] for c in candidati]
    if not candidati:
        if vis and da_targa:
            return {"scelta": vis, "sicura": True, "alternative": [], "da": "targa", "kw": dati.get("potenza_kw"),
                    "testo": "Dalla targa"}
        return {"scelta": vis, "sicura": False, "alternative": [], "da": "nessuna" if not vis else "ai",
                "kw": dati.get("potenza_kw"), "testo": "Scegli la versione dalla lista o scrivila"}
    primo = candidati[0]
    secondo = candidati[1] if len(candidati) > 1 else None
    tecnici = bool(dati.get("potenza_kw"))
    netto = tecnici and primo["punti"] >= 3 and (secondo is None or primo["punti"] - secondo["punti"] >= 1.5)
    if netto:
        return {"scelta": primo["versione"], "sicura": da_targa, "alternative": alt[1:], "da": "dati",
                "kw": primo["kw"], "testo": "Unica versione con questo motore nei nostri dati" if da_targa else
                "Versione più vicina ai dati: da confermare"}
    chiedi, disponibile, ai = _ai()
    chiamata = False
    if len(candidati) > 1 and ai_ok and disponibile():
        dd = {k: dati.get(k) for k in ("marca", "modello", "versione", "descrizione", "anno", "potenza_kw",
                                       "cilindrata_cc", "carburante", "cambio", "versione_indizi") if dati.get(k)}
        elenco = "\n".join(f"{i}. {c['versione']}" + (f" ({c['kw']} kW)" if c.get("kw") else "")
                           for i, c in enumerate(candidati))
        chiamata = True
        try:
            r = chiedi("gestionale_inserimento_versione", ai.MODEL_FAST, SISTEMA_VERSIONE,
                       [{"type": "text", "text": "Dati: " + json.dumps(dd, ensure_ascii=False) + "\nVersioni:\n" + elenco}],
                       max_tokens=300, usage_sink=usage_sink)
            d = r.data if isinstance(r.data, dict) else {}
            i = d.get("indice")
            if isinstance(i, int) and 0 <= i < len(candidati):
                c = candidati[i]
                sicura = _float(d.get("confidenza")) >= 0.8 and da_targa
                return {"scelta": c["versione"], "sicura": sicura, "alternative": [x for x in alt if x != c["versione"]],
                        "da": "ai", "kw": c["kw"], "ai_chiamata": True,
                        "testo": ("Scelta dall'AI tra le versioni con questo motore" if sicura else
                                  "Scelta dall'AI: da confermare")}
        except Exception as e:
            log.warning("INSERIMENTO arbitro versione non riuscito: %s", type(e).__name__)
    out = {"scelta": primo["versione"], "sicura": False, "alternative": alt[1:], "da": "dati", "kw": primo["kw"],
           "testo": "Più versioni possibili: da confermare"}
    if chiamata:
        out["ai_chiamata"] = True
    return out


# ------------------------------------------------------------------ 5. km tipici, 6. prezzo consigliato
def _giu(n, passo=5000) -> int:
    return int(n) // passo * passo


def km_tipici(anno, base: dict | None = None, oggi: datetime.date | None = None) -> dict | None:
    """Aiuto grigio sotto il campo km (MAI un valore nel campo): dai confronti dello stesso anno ±1 (25°-75°
    percentile) se sono almeno 8, altrimenti 12.000-18.000 km l'anno."""
    if not anno:
        return None
    oggi = oggi or datetime.date.today()
    eta = max(0.5, oggi.year - int(anno) + (oggi.month - 6) / 12)
    km = sorted(int(r["mileage_km"]) for k in ("D", "V") for r in ((base or {}).get(k) or [])
                if r.get("mileage_km") and r.get("year") and abs(int(r["year"]) - int(anno)) <= 1)
    if len(km) >= 8:
        lo, hi = km[len(km) // 4], km[(3 * len(km)) // 4]
        fonte = "confronti"
    else:
        lo, hi = eta * 12000, eta * 18000
        fonte = "media"
    lo, hi = _giu(lo), max(_giu(hi) + 5000, _giu(lo) + 5000)
    testo = (f"tipico per quest'età: {lo // 1000}-{U.migliaia(hi)} km" if lo >= 1000
             else f"tipico per quest'età: fino a {U.migliaia(hi)} km")
    return {"min": lo, "max": hi, "fonte": fonte, "testo": testo}


def riga_auto(v: dict, km=None, prezzo=None) -> dict:
    return {"marca": v.get("marca"), "modello": v.get("modello"), "versione": v.get("versione"), "anno": v.get("anno"),
            "km": km, "carburante": v.get("carburante"), "cambio": v.get("cambio"), "potenza_kw": v.get("potenza_kw"),
            "prezzo": prezzo, "colore": v.get("colore")}


def prezzo_consigliato(v: dict, km, base, vb=None, oggi=None) -> dict:
    """Prezzo consigliato dai confronti (gestionale_uscite.prezzo_giusto: mediana prudente arrotondata in giù).
    consigliato ≤ mercato ≤ mediana; con pochi confronti nessun numero. Fasce: vende in fretta / in linea / alto.
    29/11: `base` può essere anche la catena delle zone [(zona, base)] (basi_per): vale la prima zona con un prezzo."""
    if km in (None, ""):
        return {"stato": "servono_km", "testo": "Scrivi i km per il prezzo consigliato", "confronti": 0}
    if isinstance(base, list):
        m = _prezzo_catena(riga_auto(v, int(km)), base, vb, oggi)
    else:
        m = U.prezzo_giusto(riga_auto(v, int(km)), base, vb, oggi)
    if not m.get("mercato"):
        return {"stato": "dati_insufficienti", "confronti": 0, "motivo": m.get("motivo"),
                "testo": ("Mancano marca, modello, alimentazione o anno" if m.get("motivo") == "dati_auto_incompleti"
                          else "Dati insufficienti: troppe poche auto simili per consigliare un prezzo "
                               "(non inventiamo un numero)")}
    mercato = int(m["mercato"])
    consigliato = mercato // 100 * 100
    veloce = int(mercato * (1 - U.SOGLIA_PREZZO)) // 100 * 100
    alto = int(mercato * (1 + U.SOGLIA_PREZZO)) // 100 * 100
    dove = "commercianti" if m["fonte"] == "commercianti" else "auto vendute"
    out = {"stato": "ok", "consigliato": consigliato, "mercato": mercato, "confronti": m["confronti"],
           "fonte": m["fonte"], "fasce": {"veloce_fino": veloce, "alto_oltre": alto},
           "testo": f"Confrontata con {m['confronti']} auto simili ({dove}) nella tua zona", "regola": m.get("regola")}
    if m.get("zona"):
        out["zona"] = m["zona"]
    return out


def _prezzo_catena(riga: dict, basi: list, vb=None, oggi=None) -> dict:
    """Come gestionale.prezzo_giusto_zone (prima zona della catena con un mercato), con vb/oggi per le prove."""
    for i, (z, b) in enumerate(basi):
        m = U.prezzo_giusto(riga, b, vb, oggi)
        if m.get("mercato") or i == len(basi) - 1 or m.get("motivo") == "dati_auto_incompleti":
            if len(basi) > 1:
                m["zona"] = z
            return m
    return U.prezzo_giusto(riga, None, vb, oggi)


def fascia(prezzo, p: dict | None) -> str | None:
    """veloce (vende in fretta) | in_linea | alto, rispetto al consiglio."""
    if not p or p.get("stato") != "ok" or not prezzo:
        return None
    if prezzo <= p["fasce"]["veloce_fino"]:
        return "veloce"
    if prezzo <= p["fasce"]["alto_oltre"]:
        return "in_linea"
    return "alto"


# ------------------------------------------------------------------ 7. descrizioni
SISTEMA_TESTI = """Scrivi l'annuncio di un'auto usata per un salone serio, in italiano, tedesco e inglese (il tedesco e \
l'inglese servono per mobile.de). Tono professionale e sobrio, frasi semplici. Usa SOLO i dati forniti. Vietato: \
promesse non verificabili (garanzie, tagliandi, "km certificati", "nessun difetto", "come nuova", "perfetta", unico \
proprietario se non è scritto), superlativi vuoti, maiuscole urlate, emoji, telefoni, email, link, prezzi, rate, targa. \
Se ci sono "difetti_visibili" vanno detti chiaramente in una riga ("Segni d'uso: ..."): nessun difetto si nasconde.
Rispondi SOLO con JSON:
{"it": {"titolo": max 70 caratteri, "descrizione": 6-10 righe brevi},
 "de": {"titolo": ..., "descrizione": ...}, "en": {"titolo": ..., "descrizione": ...}}"""


def dati_testi(v: dict, km, dotazioni: list, note: str | None, difetti: list) -> dict:
    a = {**riga_auto(v, km), "dotazioni": dotazioni, "descrizione": note}
    d = U.dati_per_ai(a)                      # niente targa, telaio, prezzo, dati del salone
    for k in ("carrozzeria", "euro", "porte", "posti", "cilindrata_cc", "prima_immatricolazione"):
        if v.get(k):
            d[k] = CARROZZERIE.get(v[k], v[k]) if k == "carrozzeria" else v[k]
    if difetti:
        d["difetti_visibili"] = difetti[:8]
    return d


def testi_modello(v: dict, km, dotazioni: list, note: str | None, difetti: list) -> dict:
    it = U.testo_modello({**riga_auto(v, km), "dotazioni": dotazioni, "descrizione": note})
    if difetti:
        it["descrizione"] += "\nSegni d'uso: " + "; ".join(difetti[:8]) + "."
    nome = U.nome_auto(v)
    carb_de = {"benzina": "Benzin", "diesel": "Diesel", "gpl": "Autogas (LPG)", "metano": "Erdgas (CNG)",
               "ibrida": "Hybrid", "elettrica": "Elektro"}
    carb_en = {"benzina": "petrol", "diesel": "diesel", "gpl": "LPG", "metano": "CNG", "ibrida": "hybrid",
               "elettrica": "electric"}
    km_t = f"{U.migliaia(km)} km" if km not in (None, "") else None
    kw = v.get("potenza_kw")
    de = [f"{nome}" + (f", Erstzulassung {v['anno']}." if v.get("anno") else "."),
          ", ".join(x for x in (km_t, carb_de.get(v.get("carburante") or ""),
                                {"manuale": "Schaltgetriebe", "automatico": "Automatik"}.get(v.get("cambio") or ""),
                                f"{kw} kW ({U.cv(kw)} PS)" if kw else None) if x) + "."]
    en = [f"{nome}" + (f", first registered {v['anno']}." if v.get("anno") else "."),
          ", ".join(x for x in (km_t, carb_en.get(v.get("carburante") or ""),
                                {"manuale": "manual gearbox", "automatico": "automatic"}.get(v.get("cambio") or ""),
                                f"{kw} kW ({U.cv(kw)} hp)" if kw else None) if x) + "."]
    if dotazioni:
        de.append("Ausstattung (italienische Bezeichnungen): " + ", ".join(dotazioni[:20]) + ".")
        en.append("Equipment (Italian names): " + ", ".join(dotazioni[:20]) + ".")
    if difetti:
        de.append("Gebrauchsspuren (siehe Fotos): " + "; ".join(difetti[:8]) + ".")
        en.append("Signs of use (see photos): " + "; ".join(difetti[:8]) + ".")
    de.append("Besichtigung und Probefahrt nach Vereinbarung in unserem Autohaus in Italien.")
    en.append("Viewing and test drive by appointment at our dealership in Italy.")
    return {"it": {"titolo": it["titolo"], "descrizione": it["descrizione"]},
            "de": {"titolo": it["titolo"], "descrizione": "\n".join(de)},
            "en": {"titolo": it["titolo"], "descrizione": "\n".join(en)}, "da": "modello"}


def scrivi_testi(v: dict, km, dotazioni: list, note: str | None, difetti: list, targa: str | None = None,
                 usage_sink=None) -> dict:
    chiedi, disponibile, ai = _ai()
    out = None
    chiamata = False
    if disponibile():
        chiamata = True
        try:
            r = chiedi("gestionale_inserimento_testi", ai.MODEL_FAST, SISTEMA_TESTI,
                       [{"type": "text", "text": "Dati dell'auto: " + json.dumps(
                           dati_testi(v, km, dotazioni, note, difetti), ensure_ascii=False)}],
                       max_tokens=2200, usage_sink=usage_sink)
            d = r.data if isinstance(r.data, dict) else {}
            if all(isinstance(d.get(k), dict) and d[k].get("titolo") and d[k].get("descrizione") for k in ("it", "de", "en")):
                out = {k: {"titolo": str(d[k]["titolo"]).strip()[:150], "descrizione": str(d[k]["descrizione"]).strip()[:5000]}
                       for k in ("it", "de", "en")}
                out["da"] = "ai"
        except Exception as e:
            log.warning("INSERIMENTO testi AI non riusciti: %s", type(e).__name__)
    out = out or testi_modello(v, km, dotazioni, note, difetti)
    for k in ("it", "de", "en"):
        out[k] = {"titolo": togli_targa(out[k]["titolo"], targa), "descrizione": togli_targa(out[k]["descrizione"], targa)}
    if chiamata:
        out["ai_chiamata"] = True
    return out


# ------------------------------------------------------------------ database: bozza
def _uso_oggi(conn, dealer_id: int, cosa: str) -> int:
    return conn.execute("SELECT count(*) AS n FROM gestionale_uso WHERE dealer_id=%s AND cosa=%s "
                        "AND at > date_trunc('day', now())", (dealer_id, cosa)).fetchone()["n"]


def _usa(conn, dealer_id: int, cosa: str, n: int = 1) -> None:
    for _ in range(n):
        conn.execute("INSERT INTO gestionale_uso (dealer_id, cosa) VALUES (%s,%s)", (dealer_id, cosa))


def _puo(conn, dealer_id: int, cosa: str, n: int = 1) -> bool:
    """Tetto del giorno del commerciante e tetto globale (gestionale.TETTI_GLOBALI_GIORNO, tutti i saloni insieme)."""
    return _uso_oggi(conn, dealer_id, cosa) + n <= TETTI_GIORNO[cosa] and G.uso_globale_ok(conn, cosa, n)


def _sink(conn):
    from ..ai import client as ai
    try:
        ai.budget_finito(conn)                   # stessi meccanismi di costo del sito (registro della spesa)
    except Exception:
        pass
    return ai.db_usage_sink(conn) if CHIEDI is None else None


_COL = ("id, dealer_id, stato, targa_cifrata, targa_da, targa_conf, analisi, campi, versione, km, prezzo, testi, "
        "opzioni, auto_id, creato, aggiornato")


def _mio(conn, dealer_id: int, ins_id: int) -> dict:
    r = conn.execute(f"SELECT {_COL} FROM gestionale_inserimenti WHERE id=%s AND dealer_id=%s",
                     (ins_id, dealer_id)).fetchone()
    if not r:
        _err(404, "Inserimento non trovato")
    r = dict(r)
    for k, vuoto in (("analisi", {}), ("campi", {}), ("versione", None), ("prezzo", None), ("testi", None),
                     ("opzioni", {})):
        r[k] = _j(r.get(k), vuoto)
        if r[k] is None and vuoto is not None:
            r[k] = vuoto
    return r


def _aperto(conn, dealer_id: int, ins_id: int) -> dict:
    r = _mio(conn, dealer_id, ins_id)
    if r["stato"] != "aperto":
        _err(409, "Questa auto è già stata salvata nello stock")
    return r


def _salva_bozza(conn, ins_id: int, **campi) -> None:
    if not campi:
        return
    sets, vals = [], []
    for k, v in campi.items():
        if k in ("analisi", "campi", "versione", "prezzo", "testi", "opzioni"):
            sets.append(f"{k}=%s::jsonb")
            vals.append(None if v is None else json.dumps(v, ensure_ascii=False))
        else:
            sets.append(f"{k}=%s")
            vals.append(v)
    conn.execute(f"UPDATE gestionale_inserimenti SET {', '.join(sets)}, aggiornato=now() WHERE id=%s", vals + [ins_id])


def firma(fid: int) -> str:
    from .auth import _secret
    return hmac.new(_secret(), f"gestionale-bozza-foto:{int(fid)}".encode(), hashlib.sha256).hexdigest()[:20]


def url_foto(fid: int, versione: str = "o", copri: bool = False, t: str = "") -> str:
    return f"/gestionale-bozza-foto/{int(fid)}.jpg?s={firma(fid)}&v={versione}{'&c=1' if copri else ''}{'&t=' + t if t else ''}"


_FOTO_COL = ("id, posizione, tipo, problemi, targa_box, migliora_stato, migliora_errore, scelta, migliorata_coperta, "
             "migliora_info, "
             "(migliorata IS NOT NULL) AS ha_migliorata, (contenuto IS NOT NULL) AS ha_contenuto, "
             "(migliora_stato = 'in_corso' AND migliora_inizio < now() - make_interval(secs => %s)) AS morta")


def _foto(conn, ins_id: int) -> list[dict]:
    righe = conn.execute(f"SELECT {_FOTO_COL} FROM gestionale_inserimento_foto WHERE inserimento_id=%s "
                         "ORDER BY posizione, id", (MIGLIORA_MORTA_S, ins_id)).fetchall()
    out = []
    for r in righe:
        r = dict(r)
        r["problemi"] = _j(r.get("problemi"), []) or []
        r["targa_box"] = _j(r.get("targa_box"), None)
        r["migliora_info"] = _j(r.get("migliora_info"), None) or {}
        if r.pop("morta"):
            conn.execute("UPDATE gestionale_inserimento_foto SET migliora_stato='in_coda' WHERE id=%s", (r["id"],))
            r["migliora_stato"] = "in_coda"
        out.append(r)
    return out


def _foto_json(f: dict, copri: bool) -> dict:
    t = str(f.get("migliora_stato") or "")
    box = bool(f.get("targa_box"))
    return {"id": f["id"], "tipo": f.get("tipo"), "tipo_nome": TIPI_FOTO.get(f.get("tipo") or "", None),
            "esterna": (f.get("tipo") in ESTERNE), "problemi": [PROBLEMI.get(p, p) for p in f["problemi"]],
            "targa_trovata": box, "url": url_foto(f["id"], "o", copri and box),
            "url_migliorata": url_foto(f["id"], "m", t=str(f["id"]) + t[:1]) if f.get("ha_migliorata") else None,
            "migliora_stato": f.get("migliora_stato"), "migliora_errore": f.get("migliora_errore"),
            "scelta": f.get("scelta") or "originale", "lavoro": _lavoro_json(f.get("migliora_info") or {})}


def _lavoro_json(i: dict) -> dict | None:
    """Come è stata lavorata la foto: modo, costo, cache, esito del controllo "auto identica"."""
    if not i or not i.get("modo"):
        return {"modo_chiesto": i.get("modo_chiesto")} if i and i.get("modo_chiesto") else None
    c = i.get("controllo") or {}
    return {"modo": i["modo"], "modo_nome": {"completa": "Copertina con AI", "scontorno": "Sfondo ricomposto",
                                             "nanobanana": "Nano Banana"}.get(i["modo"]),
            "costo_usd": i.get("costo_usd"), "da_cache": bool(i.get("da_cache")), "nota": i.get("nota"),
            "controllo": {"ok": c.get("ok"), "testo": c.get("testo") or ("Auto verificata identica" if c.get("ok") else
                                                                         "Controllo non disponibile"),
                          "misure": {k: c.get(k) for k in ("ssim", "ssim_blocco", "iou", "delta_e") if k in c}}}


def costo_foto(foto: list[dict]) -> dict:
    """Stima del costo delle foto di quest'auto (solo conteggi) e quanto sarebbe costato tutto con l'AI completa."""
    lavorate = [f.get("migliora_info") or {} for f in foto if (f.get("migliora_info") or {}).get("modo")]
    noto = all(i.get("costo_usd") is not None for i in lavorate)
    usd = sum((i.get("costo_usd") or 0) + (i.get("costo_ambiente_usd") or 0) for i in lavorate)
    return {"lavorate": len(lavorate), "completa": sum(i["modo"] == "completa" for i in lavorate),
            "scontorno": sum(i["modo"] == "scontorno" for i in lavorate),
            "da_cache": sum(bool(i.get("da_cache")) and not i.get("costo_usd") for i in lavorate),
            "verificate": sum(bool((i.get("controllo") or {}).get("ok")) for i in lavorate),
            "costo_usd": round(usd, 2) if noto else None,
            "senza_risparmio_usd": round(len(lavorate) * FA.COSTO_USD["completa"], 2) if noto else None,
            "tetto": FA.FOTO_AI_MAX_PER_AUTO}


def sfondo_salone_json(conn, dealer_id: int) -> dict:
    try:
        r = conn.execute("SELECT stile, giro, da FROM gestionale_sfondi_salone WHERE dealer_id=%s", (dealer_id,)).fetchone()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        r = None
    a = FA.stile_salone(dealer_id, r["stile"], r["giro"]) if r else FA.stile_salone(dealer_id)
    return {"stile": a["stile"], "nome": a["nome"], "colore": a["colore"], "da": (r or {}).get("da"),
            "anteprima": f"/api/gestionale/sfondo-salone.jpg?g={a['giro']}-{a['stile']}",
            "stili": [{"k": k, "nome": v["nome"]} for k, v in FA.STILI.items()]}


def stato_json(conn, r: dict, dealer_id: int) -> dict:
    foto = _foto(conn, r["id"])
    an = r["analisi"] or {}
    op = r["opzioni"] or {}
    copri = op.get("copri_targa", True)
    targa = VT.decifra(r.get("targa_cifrata"))
    campi = r["campi"] or {}
    a_stato = an.get("stato") or "no"
    if a_stato == "in_corso" and time.time() - float(an.get("inizio") or 0) > ANALISI_MORTA_S:
        a_stato = "errore"
        an["messaggio"] = "L'analisi si è interrotta: riprova"
    v = valori(campi)
    prezzo = r.get("prezzo")
    chi, disp, _ = _ai()
    return {
        "id": r["id"], "stato": r["stato"], "auto_id": r.get("auto_id"),
        "foto": [_foto_json(f, copri) for f in foto],
        "analisi": {"stato": a_stato, "messaggio": an.get("messaggio"), "avvisi": an.get("avvisi") or [],
                    "difetti": an.get("difetti_visibili") or [], "dotazioni": an.get("dotazioni_viste") or [],
                    "visura": an.get("visura")},
        "targa": {"testo": targa, "da": r.get("targa_da"), "confidenza": r.get("targa_conf"),
                  "da_confermare": bool(targa) and r.get("targa_da") == "foto" and (r.get("targa_conf") or 0) < CONF_TARGA,
                  "nota": "Solo per te: mai nell'annuncio, nel feed o nel mini-sito"},
        "campi": {k: campi.get(k) for k in CAMPI_SCHEDA},
        "versione": r.get("versione"),
        "km": r.get("km"), "km_tipici": an.get("km_tipici"),
        "prezzo": prezzo, "testi": r.get("testi"), "opzioni": {"sfondo": op.get("sfondo") or FA.SFONDO_PREDEFINITO,
                                                              "copri_targa": copri},
        "titolo": U.nome_auto(v) if v.get("marca") else None,
        "possibilita": {"ai": bool(disp()), "visura": visura_attiva(), "foto_ai": foto_ai_attivo()},
        "sfondi": [{"k": k, "nome": s["nome"], "colore": s["colore"]} for k, s in FA.SFONDI.items()],
        "vincolo_foto": FA.VINCOLO_ETICO,
        "costo_foto": costo_foto(foto), "sfondo_salone": sfondo_salone_json(conn, dealer_id),
        "liste": {"carburanti": list(U.CARBURANTI), "cambi": list(U.CAMBI),
                  "carrozzerie": [[k, t] for k, t in CARROZZERIE.items()], "tipi_foto": TIPI_FOTO},
        "limiti": {"foto_min": FOTO_MIN, "foto_max": FOTO_MAX},
    }


# ------------------------------------------------------------------ basi dei confronti (stesse del prezzo giusto)
_BASI: dict = {}
_BASI_LOCK = threading.Lock()


def base_per(conn, dealer_id: int, v: dict) -> dict | None:
    """Basi del gruppo marca/modello/alimentazione nella zona del salone (gestionale._base_gruppo = valore_base.carica),
    tenute 15 minuti in memoria: il prezzo si ricalcola a ogni km scritto. Per la versione: la zona finale
    (valore_base.zona_di, come prima); per il prezzo vale la catena delle zone (basi_per)."""
    t = U.riga_valutazione(riga_auto(v, 0))
    if not t:
        return None
    zona = G._zona(G._salone(conn, dealer_id))
    k = (t["make"], t["model"], t["fuel"], zona)
    c = _BASI.get(k)
    if c and time.time() - c[0] < BASE_CACHE_S:
        return c[1]
    try:
        base = G._base_gruppo(conn, *k)
    except Exception as e:
        try:
            conn.rollback()
        except Exception:
            pass
        log.warning("INSERIMENTO confronti non letti: %s", type(e).__name__)
        return None
    _in_cache(k, base)
    return base


def _in_cache(k: tuple, base: dict) -> None:
    # 28/11 (revisione): un gruppo grande (Golf diesel a Milano) sono migliaia di righe: in memoria al massimo
    # BASI_MAX gruppi, si toglie il più vecchio (il web ha 2 GB e quasi tutti servono all'elenco del sito)
    with _BASI_LOCK:                              # richieste in più fili insieme (run_in_threadpool)
        for vecchio in sorted(_BASI, key=lambda x: _BASI[x][0])[:max(0, len(_BASI) - BASI_MAX + 1)]:
            _BASI.pop(vecchio, None)
        _BASI[k] = (time.time(), base)


def basi_per(conn, dealer_id: int, v: dict) -> list | None:
    """29/11 (cliente, 00:07): [(zona, base)] per il PREZZO consigliato, con la catena delle zone del sito
    (gestionale.catena: zona propria -> vicine -> Milano per le province lontane; una zona sola per le altre, cioè
    esattamente base_per di prima). Le zone che mancano in memoria si leggono con una query sola."""
    t = U.riga_valutazione(riga_auto(v, 0))
    if not t:
        return None
    zone = G.catena(G._salone(conn, dealer_id))
    if len(zone) <= 1:
        b = base_per(conn, dealer_id, v)
        return [(zone[0] if zone else "milano", b)] if b is not None else None
    adesso, out, manca = time.time(), {}, []
    for z in zone:
        c = _BASI.get((t["make"], t["model"], t["fuel"], z))
        if c and adesso - c[0] < BASE_CACHE_S:
            out[z] = c[1]
        else:
            manca.append(z)
    if manca:
        try:
            for z, b in G.basi_catena(conn, t["make"], t["model"], t["fuel"], manca):
                out[z] = b
                _in_cache((t["make"], t["model"], t["fuel"], z), b)
        except Exception as e:
            try:
                conn.rollback()
            except Exception:
                pass
            log.warning("INSERIMENTO confronti non letti: %s", type(e).__name__)
            return None
    return [(z, out.get(z) or {}) for z in zone]


def _completa_versione(conn, dealer_id: int, campi: dict, visura: dict | None, an: dict) -> tuple[dict | None, dict | None]:
    """Versione e km tipici dai confronti del gruppo. Riempie potenza e versione se mancano."""
    v = valori(campi)
    base = base_per(conn, dealer_id, v) if v.get("marca") and v.get("modello") and v.get("carburante") else None
    dati = {**v, **{k: (visura or {}).get(k) for k in ("versione", "descrizione") if (visura or {}).get(k)},
            "versione_indizi": an.get("versione_indizi"), "_da_targa": bool(visura)}
    if not visura:
        dati["versione"] = None
    ver = None
    if v.get("marca") and v.get("modello"):
        cand = candidati_versione(base, dati)
        ai_ok = CHIEDI is not None or (len(cand) > 1 and _puo(conn, dealer_id, "versione_ai"))
        ver = scegli_versione(dati, cand, _sink(conn), ai_ok=ai_ok)
        if ver.pop("ai_chiamata", False):
            _usa(conn, dealer_id, "versione_ai")
        if ver.get("scelta"):
            da = "targa" if ver["sicura"] and ver["da"] in ("targa", "dati") else "ai"
            imposta(campi, "versione", ver["scelta"], da, controlla=not ver["sicura"])
        if ver.get("kw"):
            imposta(campi, "potenza_kw", ver["kw"], "ai", controlla=True)
    return ver, km_tipici(valori(campi).get("anno"), base)


def _visura(conn, dealer_id: int, targa: str, campi: dict | None = None) -> dict:
    """29/11 risparmio: prima la cache (gratis, comune a tutti i commercianti, 365 giorni, non conta nel tetto); poi,
    solo se mancano versione, kW o alimentazione, la chiamata a pagamento."""
    r = VT.dati_da_targa(targa, conn, VISURA, solo_cache=True)
    if r.get("motivo") != "non_in_cache":
        return r
    if not visura_attiva():
        return VT.dati_da_targa(targa, conn, VISURA)                 # "nessun_provider": niente da pagare
    if campi is not None and dati_certi(campi):
        VT.conta("saltate")
        return {"ok": False, "motivo": "saltata", "da_cache": False, "costo_eur": 0.0, "provider": None,
                "messaggio": "Marca, modello, versione, potenza e alimentazione sono già certi: nessuna ricerca a "
                             "pagamento"}
    if visura_attiva() and not _puo(conn, dealer_id, "visura"):
        return {"ok": False, "motivo": "tetto", "messaggio": "Hai fatto molte visure oggi: riprova domani"}
    r = VT.dati_da_targa(targa, conn, VISURA)
    if r.get("provider") and not r.get("da_cache") and r.get("motivo") != "nessun_provider":
        _usa(conn, dealer_id, "visura")
    return r


_ESITO_VISURA = ("ok", "motivo", "messaggio", "provider", "da_cache", "costo_eur")


def esegui_analisi(ins_id: int, dealer_id: int, connetti=None) -> None:
    """In sottofondo: AI sulle foto, targa, visura, versione, km tipici. Scrive tutto nella bozza."""
    connetti = connetti or _app().connect
    try:
        with connetti() as conn:
            r = _mio(conn, dealer_id, ins_id)
            righe = conn.execute("SELECT id, contenuto FROM gestionale_inserimento_foto WHERE inserimento_id=%s "
                                 "ORDER BY posizione, id", (ins_id,)).fetchall()
            ids = [x["id"] for x in righe]
            jpegs = [G._bytes(x["contenuto"]) or b"" for x in righe]
            if CHIEDI is None and not _puo(conn, dealer_id, "vision_ai"):
                an = analisi_vuota(len(ids), "Hai usato molte analisi AI oggi: scegli i dati dalla lista")
            else:
                an = analizza_foto(jpegs, _sink(conn))
                if an.pop("ai_chiamata", False):
                    _usa(conn, dealer_id, "vision_ai")
            for i, fid in enumerate(ids):
                f = an["foto"][i]
                conn.execute("UPDATE gestionale_inserimento_foto SET tipo=%s, problemi=%s::jsonb, targa_box=%s::jsonb "
                             "WHERE id=%s", (f["tipo"], json.dumps(f["problemi"]),
                                             json.dumps(f["targa_box"]) if f["targa_box"] else None, fid))
            if an.get("messaggio") is None:
                for pos, i in enumerate(ordine_consigliato([f["tipo"] for f in an["foto"]], an.get("ordine"))):
                    conn.execute("UPDATE gestionale_inserimento_foto SET posizione=%s WHERE id=%s", (pos, ids[i]))
            campi = r["campi"] or {}
            agg: dict = {}
            t = an["targa"]
            targa = VT.decifra(r.get("targa_cifrata")) if r.get("targa_da") == "mano" else None
            if not targa and t.get("testo"):
                targa = t["testo"]
                agg.update(targa_cifrata=VT.cifra(targa), targa_impronta=VT.impronta(targa), targa_da="foto",
                           targa_conf=t["confidenza"])
            visura = None
            esito_visura = None
            if targa and (r.get("targa_da") == "mano" or t["confidenza"] >= CONF_TARGA):
                vr = _visura(conn, dealer_id, targa, r["campi"] or {})
                esito_visura = {k: vr.get(k) for k in _ESITO_VISURA}
                if vr.get("ok"):
                    visura = vr["dati"]
                    campi_da_visura(campi, visura)
            elif targa:
                # 29/11: targa letta con poca sicurezza: niente chiamata a pagamento su una targa forse sbagliata
                VT.conta("saltate")
                esito_visura = {"ok": False, "motivo": "da_confermare", "provider": None, "da_cache": False,
                                "costo_eur": 0.0,
                                "messaggio": "Targa letta con poca sicurezza: confermala o correggila e premi "
                                             "\"Conferma\" per cercare i dati tecnici (la ricerca si paga)"}
            campi_da_analisi(campi, an)
            ver, kmt = _completa_versione(conn, dealer_id, campi, visura, an)
            salvata = {k: an[k] for k in ("colore", "carrozzeria", "marca", "modello", "confidenza_modello",
                                          "versione_indizi", "anno_stimato", "difetti_visibili", "dotazioni_viste",
                                          "messaggio", "mancano")}
            salvata.update(stato="fatta", avvisi=avvisi_foto(an, len(ids)), km_tipici=kmt, visura=esito_visura,
                           visura_dati=visura, fine=time.time(), targa_letta=bool(t.get("testo")))
            _salva_bozza(conn, ins_id, analisi=salvata, campi=campi, versione=ver, **agg)
            conn.commit()
        log.info("INSERIMENTO analisi fatta: commerciante %s, bozza %s, foto %d, targa letta %s, visura %s",
                 dealer_id, ins_id, len(ids), bool(t.get("testo")), bool(visura))
    except Exception as e:
        log.warning("INSERIMENTO analisi non riuscita: commerciante %s, bozza %s: %s", dealer_id, ins_id,
                    type(e).__name__)
        try:
            with connetti() as conn:
                conn.execute("UPDATE gestionale_inserimenti SET analisi = analisi || %s::jsonb WHERE id=%s",
                             (json.dumps({"stato": "errore", "messaggio": "L'analisi non è riuscita: riprova"}), ins_id))
                conn.commit()
        except Exception:
            pass


# ------------------------------------------------------------------ 8. foto migliorate (coda in sottofondo)
_IN_LAVORO: set = set()
_LOCK = threading.Lock()


def _logo(conn, dealer_id: int) -> bytes | None:
    try:
        r = conn.execute("SELECT contenuto FROM gestionale_loghi WHERE dealer_id=%s", (dealer_id,)).fetchone()
        return G._bytes(r["contenuto"]) if r else None
    except Exception:
        return None


def lavora_coda(ins_id: int, dealer_id: int, connetti=None, max_foto: int = FOTO_MAX) -> int:
    """Migliora le foto in coda della bozza una alla volta. Una foto non riuscita resta originale (stato errore).
    29/11: con un fornitore che sa scontornare (Photoroom) modo risparmio (foto_ai.lavora_foto: copertina "completa",
    le altre "scontorno" + composizione locale, controllo "auto identica", cache); con Claid come prima."""
    connetti = connetti or _app().connect
    with _LOCK:
        if ins_id in _IN_LAVORO:
            return 0
        _IN_LAVORO.add(ins_id)
    fatte = 0
    amb = None
    try:
        p = FOTO or FA.crea_provider()
        for _ in range(max_foto):
            with connetti() as conn:
                f = conn.execute(
                    "UPDATE gestionale_inserimento_foto SET migliora_stato='in_corso', migliora_inizio=now() "
                    "WHERE id = (SELECT id FROM gestionale_inserimento_foto WHERE inserimento_id=%s AND "
                    "migliora_stato='in_coda' ORDER BY posizione, id LIMIT 1 FOR UPDATE SKIP LOCKED) "
                    "RETURNING id, contenuto, targa_box, migliora_info", (ins_id,)).fetchone()
                conn.commit()
                if not f:
                    break
                r = _mio(conn, dealer_id, ins_id)
                op = r["opzioni"] or {}
                copri = op.get("copri_targa", True)
                box = _j(f.get("targa_box"), None)
                chiesto = (_j(f.get("migliora_info"), None) or {}).get("modo_chiesto") or "scontorno"
                sal = G._salone(conn, dealer_id) or {}
                logo = _logo(conn, dealer_id) if copri and box else None
                sfondo = op.get("sfondo") or FA.SFONDO_PREDEFINITO
                try:
                    if p is None:
                        raise FA.Errore("servizio foto non configurato")
                    if getattr(p, "ridisegna", False):
                        # 12/12 Nano Banana: sempre con i controllori (foto_controllori), ripiego sullo scontorno
                        from ..integrazioni import foto_controllori as FC
                        if amb is None and (FA.SFONDI.get(sfondo) or {}).get("salone"):
                            amb = FA.ambiente_salone(conn, dealer_id, FA.provider_scontorno() or p)   # 14/12: o Nano Banana
                        sf = amb if amb is not None else (FA.SFONDI.get(sfondo) or FA.SFONDI[FA.SFONDO_PREDEFINITO])
                        try:                # 14/12: il salone "per sempre": la vista con la stessa angolazione della foto
                            from ..integrazioni import showroom as SH
                            sf = SH.con_vista(sf, G._bytes(f["contenuto"]), conn, dealer_id)
                        except Exception as e:
                            log.warning("SHOWROOM vista non scelta: %s", type(e).__name__)
                        ris = FC.migliora_controllata(G._bytes(f["contenuto"]), p, sf, copertina=chiesto == "completa",
                                                      cache=FA.CacheDB(conn), box_targa=box if copri else None,
                                                      testo_targa=sal.get("nome"), logo=logo,
                                                      lato_finale=LATO_MIGLIORATA, ambiente=amb)
                        out = ris.pop("jpeg")
                        if out is None:
                            raise FA.Errore(ris.get("motivo") or "tenuta l'originale")
                        info = {"modo": "nanobanana" if ris["esito"] == "migliorata" else "scontorno",
                                "modo_chiesto": chiesto, "costo_usd": ris["costo_usd"], "da_cache": ris["da_cache"],
                                "controllo": ris["controllo"], "nota": None, "tentativi": ris["tentativi"],
                                "esito": ris["esito"]}
                        coperta = bool(ris.get("coperta"))
                        pagata = bool(ris.get("costo_usd"))
                    elif FA.sa_scontornare(p):
                        info = {}
                        if amb is None:
                            amb = (FA.ambiente_salone(conn, dealer_id, p) if (FA.SFONDI.get(sfondo) or {}).get("salone")
                                   else FA.ambiente_semplice(sfondo))
                            if amb.get("costo_usd"):
                                info["costo_ambiente_usd"] = amb["costo_usd"]
                        ris = FA.lavora_foto(G._bytes(f["contenuto"]), chiesto, amb, p, FA.CacheDB(conn),
                                             box if copri else None, sal.get("nome"), logo, LATO_MIGLIORATA)
                        out = ris.pop("jpeg")
                        info.update(ris, modo_chiesto=chiesto)
                        coperta = bool(ris.get("coperta"))
                        pagata = bool(ris.get("costo_usd") or info.get("costo_ambiente_usd"))
                    else:
                        out = FA.migliora_foto(G._bytes(f["contenuto"]), sfondo, p, box if copri else None,
                                               sal.get("nome"), logo, LATO_MIGLIORATA)
                        info = {"modo": "completa", "modo_chiesto": chiesto, "costo_usd": None,
                                "controllo": {"ok": None, "testo": "Controllo non disponibile con questo fornitore"}}
                        coperta, pagata = bool(copri and box), True
                    conn.execute("UPDATE gestionale_inserimento_foto SET migliorata=%s, migliora_stato='fatta', "
                                 "migliora_errore=NULL, scelta='migliorata', migliorata_coperta=%s, "
                                 "migliora_info=%s::jsonb WHERE id=%s",
                                 (out, coperta, json.dumps(info, ensure_ascii=False), f["id"]))
                    if pagata:
                        _usa(conn, dealer_id, "foto_ai")
                    fatte += 1
                except Exception as e:
                    motivo = e.motivo if isinstance(e, FA.Errore) else "non riuscita"
                    log.warning("INSERIMENTO foto non migliorata: commerciante %s, foto %s: %s", dealer_id, f["id"],
                                motivo if isinstance(e, FA.Errore) else type(e).__name__)
                    try:
                        conn.rollback()
                    except Exception:
                        pass
                    conn.execute("UPDATE gestionale_inserimento_foto SET migliora_stato='errore', migliora_errore=%s "
                                 "WHERE id=%s", ((motivo[:1].upper() + motivo[1:] if motivo.startswith("tenuta l'orig")
                                                  else f"Non migliorata: {motivo}")[:160], f["id"]))
                conn.commit()
        if fatte:
            with connetti() as conn:
                c = costo_foto(_foto(conn, ins_id))
                conn.commit()
            log.info("FOTO_AI auto: commerciante %s, bozza %s, lavorate %d, completa %d, scontorno %d, da_cache %d, "
                     "verificate %d, costo_usd %s", dealer_id, ins_id, c["lavorate"], c["completa"], c["scontorno"],
                     c["da_cache"], c["verificate"], c["costo_usd"])
    finally:
        with _LOCK:
            _IN_LAVORO.discard(ins_id)
    return fatte


# ------------------------------------------------------------------ API
def _utente(request: Request) -> dict:
    return G._utente(request)


async def crea(request: Request):
    """POST /api/gestionale/inserimento {"nuovo": bool}: riprende la bozza aperta (meno di 3 giorni) o ne apre una."""
    u = _utente(request)
    try:
        nuovo = bool((await request.json()).get("nuovo"))
    except Exception:
        nuovo = False
    with _app().connect() as conn:
        r = None
        if not nuovo:
            r = conn.execute("SELECT id FROM gestionale_inserimenti WHERE dealer_id=%s AND stato='aperto' AND "
                             "aggiornato > now() - make_interval(days => %s) ORDER BY id DESC LIMIT 1",
                             (u["id"], BOZZA_GIORNI)).fetchone()
        else:
            conn.execute("DELETE FROM gestionale_inserimenti WHERE dealer_id=%s AND stato='aperto'", (u["id"],))
        if not r:
            r = conn.execute("INSERT INTO gestionale_inserimenti (dealer_id) VALUES (%s) RETURNING id",
                             (u["id"],)).fetchone()
        conn.commit()
        return _app().jsonify(stato_json(conn, _mio(conn, u["id"], r["id"]), u["id"]))


def leggi(request: Request):
    u = _utente(request)
    with _app().connect() as conn:
        r = _mio(conn, u["id"], int(request.path_params["id"]))
        out = stato_json(conn, r, u["id"])
        conn.commit()
    if any(f["migliora_stato"] == "in_coda" for f in out["foto"]) and foto_ai_attivo():
        _in_sottofondo(lavora_coda, r["id"], u["id"])
    return _app().jsonify(out)


def annulla(request: Request):
    u = _utente(request)
    with _app().connect() as conn:
        n = conn.execute("DELETE FROM gestionale_inserimenti WHERE id=%s AND dealer_id=%s AND stato='aperto'",
                         (int(request.path_params["id"]), u["id"])).rowcount
        conn.commit()
    if not n:
        _err(404, "Inserimento non trovato")
    return _app().jsonify({"ok": True})


async def foto_carica(request: Request):
    """POST /api/gestionale/inserimento/<id>/foto {"foto": "data:image/jpeg;base64,…"}: una foto per richiesta."""
    u = _utente(request)
    ins = int(request.path_params["id"])
    data = await _app().body(request)
    m = re.match(r"^data:image/(?:jpeg|png|webp);base64,([A-Za-z0-9+/=\s]+)$", str(data.get("foto") or ""))
    if not m:
        _err(400, "Foto non valida: usa un file JPEG, PNG o WebP")
    try:
        raw = base64.b64decode(m.group(1), validate=False)
    except Exception:
        _err(400, "Foto non valida")
    if len(raw) > G.FOTO_BYTE_MAX:
        _err(413, "Foto troppo grande")
    jpg = await run_in_threadpool(G.riduci, raw, LATO_BOZZA)
    if not jpg:
        _err(400, "Il file non è un'immagine leggibile")
    with _app().connect() as conn:
        _aperto(conn, u["id"], ins)
        q = conn.execute("SELECT count(*) AS n, COALESCE(max(posizione), -1) AS ultima FROM gestionale_inserimento_foto "
                         "WHERE inserimento_id=%s", (ins,)).fetchone()
        if q["n"] >= FOTO_MAX:
            _err(400, f"Al massimo {FOTO_MAX} foto per auto")
        f = conn.execute("INSERT INTO gestionale_inserimento_foto (inserimento_id, posizione, contenuto) "
                         "VALUES (%s,%s,%s) RETURNING id", (ins, int(q["ultima"]) + 1, jpg)).fetchone()
        conn.execute("UPDATE gestionale_inserimenti SET aggiornato=now() WHERE id=%s", (ins,))
        conn.commit()
    return _app().jsonify({"id": f["id"], "url": url_foto(f["id"]), "n": int(q["n"]) + 1}, 201)


async def foto_ordina(request: Request):
    u = _utente(request)
    ins = int(request.path_params["id"])
    data = await _app().body(request)
    try:
        ordine = [int(x) for x in (data.get("ordine") or [])][:FOTO_MAX * 2]
    except (TypeError, ValueError):
        _err(400, "Ordine non valido")
    with _app().connect() as conn:
        _aperto(conn, u["id"], ins)
        for pos, fid in enumerate(ordine):
            conn.execute("UPDATE gestionale_inserimento_foto SET posizione=%s WHERE id=%s AND inserimento_id=%s",
                         (pos, fid, ins))
        conn.commit()
        return _app().jsonify(stato_json(conn, _mio(conn, u["id"], ins), u["id"]))


def _foto_mia(conn, dealer_id: int, fid: int) -> dict:
    f = conn.execute("SELECT f.id, f.inserimento_id FROM gestionale_inserimento_foto f JOIN gestionale_inserimenti i "
                     "ON i.id = f.inserimento_id WHERE f.id=%s AND i.dealer_id=%s AND i.stato='aperto'",
                     (fid, dealer_id)).fetchone()
    if not f:
        _err(404, "Foto non trovata")
    return f


def foto_elimina(request: Request):
    u = _utente(request)
    with _app().connect() as conn:
        f = _foto_mia(conn, u["id"], int(request.path_params["id"]))
        conn.execute("DELETE FROM gestionale_inserimento_foto WHERE id=%s", (f["id"],))
        conn.commit()
        return _app().jsonify(stato_json(conn, _mio(conn, u["id"], f["inserimento_id"]), u["id"]))


async def foto_scegli(request: Request):
    """PUT /api/gestionale/inserimento/foto/<id> {"scelta": "originale" | "migliorata"}."""
    u = _utente(request)
    data = await _app().body(request)
    scelta = data.get("scelta")
    if scelta not in ("originale", "migliorata"):
        _err(400, "Scelta non valida")
    with _app().connect() as conn:
        f = _foto_mia(conn, u["id"], int(request.path_params["id"]))
        conn.execute("UPDATE gestionale_inserimento_foto SET scelta=%s WHERE id=%s AND (%s = 'originale' OR "
                     "migliorata IS NOT NULL)", (scelta, f["id"], scelta))
        conn.commit()
        return _app().jsonify(stato_json(conn, _mio(conn, u["id"], f["inserimento_id"]), u["id"]))


def foto_bozza(request: Request):
    """GET /gestionale-bozza-foto/<id>.jpg?s=<firma>&v=o|m[&c=1]: foto della bozza (solo con la firma, mai in cache
    pubblica). c=1: anteprima con la targa coperta."""
    fid = int(request.path_params["id"])
    if not hmac.compare_digest(str(request.query_params.get("s") or ""), firma(fid)):
        return Response(status_code=404)
    v = request.query_params.get("v") or "o"
    with _app().connect() as conn:
        f = conn.execute("SELECT f.contenuto, f.migliorata, f.targa_box, i.dealer_id FROM gestionale_inserimento_foto f "
                         "JOIN gestionale_inserimenti i ON i.id = f.inserimento_id WHERE f.id=%s", (fid,)).fetchone()
        sal = G._salone(conn, f["dealer_id"]) if f and request.query_params.get("c") == "1" else None
        logo = _logo(conn, f["dealer_id"]) if sal is not None else None
    c = G._bytes(f["migliorata"] if v == "m" else f["contenuto"]) if f else None
    if not c:
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    if v != "m" and request.query_params.get("c") == "1" and f.get("targa_box"):
        c = FA.copri_targa(c, _j(f["targa_box"], None), (sal or {}).get("nome"), logo)
    return Response(c, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=600",
                                                         "X-Robots-Tag": "noindex, nofollow"})


def analizza(request: Request):
    """POST /api/gestionale/inserimento/<id>/analizza: parte in sottofondo; la pagina rilegge lo stato."""
    u = _utente(request)
    ins = int(request.path_params["id"])
    with _app().connect() as conn:
        r = _aperto(conn, u["id"], ins)
        n = conn.execute("SELECT count(*) AS n FROM gestionale_inserimento_foto WHERE inserimento_id=%s",
                         (ins,)).fetchone()["n"]
        if not n:
            _err(400, "Carica almeno una foto")
        an = r["analisi"] or {}
        if an.get("stato") == "in_corso" and time.time() - float(an.get("inizio") or 0) < ANALISI_MORTA_S:
            return _app().jsonify({"ok": True, "gia": True}, 202)
        _salva_bozza(conn, ins, analisi={**an, "stato": "in_corso", "inizio": time.time()})
        conn.commit()
    _in_sottofondo(esegui_analisi, ins, u["id"])
    return _app().jsonify({"ok": True}, 202)


def _valore_campo(k: str, v):
    if v in (None, ""):
        return None
    if k in ("anno", "potenza_kw", "cilindrata_cc", "porte", "posti"):
        lim = {"anno": (1950, time.gmtime().tm_year + 1), "potenza_kw": (1, 1500), "cilindrata_cc": (50, 9000),
               "porte": (2, 6), "posti": (1, 9)}[k]
        return G._intero(v, {"anno": "Anno", "potenza_kw": "Potenza kW", "cilindrata_cc": "Cilindrata",
                             "porte": "Porte", "posti": "Posti"}[k], *lim)
    if k == "carburante":
        x = str(v).strip().lower()
        if x not in U.CARBURANTI:
            _err(400, "Alimentazione non valida")
        return x
    if k == "cambio":
        x = str(v).strip().lower()
        if x not in U.CAMBI:
            _err(400, "Cambio non valido")
        return x
    if k == "carrozzeria":
        x = carrozzeria(v)
        if not x:
            _err(400, "Carrozzeria non valida")
        return x
    if k == "marca":
        return nome_marca(v) or G._testo(v, 60)
    return G._testo(v, {"modello": 80, "versione": 160, "colore": 40, "euro": 20, "prima_immatricolazione": 10}.get(k, 80))


async def modifica(request: Request):
    """PUT /api/gestionale/inserimento/<id> {"campi": {...}, "targa": "...", "versione": "...", "opzioni": {...}}:
    quello che il commerciante scrive o sceglie vale sempre più delle stime (provenienza "mano")."""
    u = _utente(request)
    ins = int(request.path_params["id"])
    data = await _app().body(request)

    def lavoro():
        with _app().connect() as conn:
            r = _aperto(conn, u["id"], ins)
            campi = r["campi"] or {}
            an = r["analisi"] or {}
            agg: dict = {}
            cambiati = set()
            for k, v in (data.get("campi") or {}).items():
                if k not in CAMPI_SCHEDA:
                    continue
                val = _valore_campo(k, v)
                if val is None:
                    campi.pop(k, None)
                else:
                    campi[k] = {"v": val, "da": "mano", "controlla": False}
                cambiati.add(k)
            visura = an.get("visura_dati")
            if "targa" in data:
                t = VT.normalizza(data.get("targa"))
                if t and not VT.valida(t):
                    _err(400, "Targa non valida: scrivila come AB123CD")
                agg.update(targa_cifrata=VT.cifra(t) if t else None, targa_impronta=VT.impronta(t) if t else None,
                           targa_da="mano" if t else None, targa_conf=1.0 if t else None)
                if t:
                    vr = _visura(conn, u["id"], t, campi)
                    an["visura"] = {k: vr.get(k) for k in _ESITO_VISURA}
                    if vr.get("ok"):
                        visura = vr["dati"]
                        an["visura_dati"] = visura
                        campi_da_visura(campi, visura)
                        cambiati.add("marca")
            if data.get("versione") is not None:
                val = G._testo(data.get("versione"), 160)
                ver = r.get("versione") or {"alternative": []}
                if val:
                    campi["versione"] = {"v": val, "da": "mano", "controlla": False}
                    altre = [x for x in ([ver.get("scelta")] + list(ver.get("alternative") or [])) if x and x != val]
                    agg["versione"] = {**ver, "scelta": val, "sicura": True, "da": "mano", "alternative": altre,
                                       "testo": "Scelta da te"}
            elif cambiati & {"marca", "modello", "carburante", "anno", "potenza_kw", "cilindrata_cc", "cambio"}:
                if "versione" not in cambiati and (campi.get("versione") or {}).get("da") != "mano":
                    campi.pop("versione", None)
                ver, kmt = _completa_versione(conn, u["id"], campi, visura, an)
                agg["versione"] = ver
                an["km_tipici"] = kmt
            if isinstance(data.get("opzioni"), dict):
                op = dict(r["opzioni"] or {})
                o = data["opzioni"]
                if o.get("sfondo") in FA.SFONDI:
                    op["sfondo"] = o["sfondo"]
                if "copri_targa" in o:
                    op["copri_targa"] = bool(o["copri_targa"])
                agg["opzioni"] = op
            if cambiati or "targa" in data:
                agg["prezzo"] = None                          # i dati sono cambiati: il prezzo si rifà con i km
            _salva_bozza(conn, ins, campi=campi, analisi=an, **agg)
            conn.commit()
            return stato_json(conn, _mio(conn, u["id"], ins), u["id"])
    return _app().jsonify(await run_in_threadpool(lavoro))


async def prezzo(request: Request):
    """POST /api/gestionale/inserimento/<id>/prezzo {"km": n}: prezzo consigliato con i km scritti dal commerciante."""
    u = _utente(request)
    ins = int(request.path_params["id"])
    data = await _app().body(request)
    km = G._intero(data.get("km"), "Km", 0, 1_500_000)
    if km is None:
        _err(400, "Scrivi i km: è l'unico dato che non possiamo sapere")

    def lavoro():
        with _app().connect() as conn:
            r = _aperto(conn, u["id"], ins)
            v = valori(r["campi"] or {})
            p = prezzo_consigliato(v, km, basi_per(conn, u["id"], v) if U.riga_valutazione(riga_auto(v, km)) else None)
            _salva_bozza(conn, ins, km=km, prezzo=p)
            conn.commit()
            return {"km": km, "prezzo": p}
    return _app().jsonify(await run_in_threadpool(lavoro))


async def testi(request: Request):
    """POST /api/gestionale/inserimento/<id>/testi {"dotazioni": [...], "note": "..."}: descrizioni IT, DE, EN."""
    u = _utente(request)
    ins = int(request.path_params["id"])
    data = await _app().body(request)

    def lavoro():
        with _app().connect() as conn:
            r = _aperto(conn, u["id"], ins)
            v = valori(r["campi"] or {})
            if not v.get("marca") or not v.get("modello"):
                _err(400, "Servono almeno marca e modello")
            an = r["analisi"] or {}
            dot = U.dotazioni({"dotazioni": data.get("dotazioni") if data.get("dotazioni") is not None
                               else an.get("dotazioni_viste") or []})
            note = G._testo(data.get("note"), 1500)
            targa = VT.decifra(r.get("targa_cifrata"))
            ai_ok = CHIEDI is not None or _puo(conn, u["id"], "testi_ai")
            if ai_ok:
                t = scrivi_testi(v, r.get("km"), dot, note, an.get("difetti_visibili") or [], targa, _sink(conn))
            else:
                t = testi_modello(v, r.get("km"), dot, note, an.get("difetti_visibili") or [])
            if t.pop("ai_chiamata", False):
                _usa(conn, u["id"], "testi_ai")
            _salva_bozza(conn, ins, testi=t)
            conn.commit()
            return {"testi": t}
    return _app().jsonify(await run_in_threadpool(lavoro))


async def migliora(request: Request):
    """POST /api/gestionale/inserimento/<id>/migliora {"foto": [id...] | null, "sfondo": "showroom"}: mette in coda le
    foto ESTERNE (gli interni non si toccano) e le lavora in sottofondo. Senza chiave del fornitore: 404."""
    u = _utente(request)
    if not foto_ai_attivo():
        _err(404, "Miglioramento foto non attivo")
    ins = int(request.path_params["id"])
    data = await _app().body(request)
    with _app().connect() as conn:
        r = _aperto(conn, u["id"], ins)
        foto = _foto(conn, ins)
        esterne = [f for f in foto if f.get("tipo") in ESTERNE]
        copertina = esterne[0]["id"] if esterne else None          # la prima foto esterna dell'annuncio
        chieste = set(int(x) for x in (data.get("foto") or []) if str(x).isdigit())
        liberi = ("no", "errore", "fatta")
        if chieste:                                     # scelte a mano: anche oltre il tetto (si pagano)
            da_fare = [f["id"] for f in esterne if f["id"] in chieste and f["migliora_stato"] in liberi]
            fuori = 0
        else:                                           # in automatico: copertina + 7 al massimo
            da_fare = [f["id"] for f in esterne[:FA.FOTO_AI_MAX_PER_AUTO] if f["migliora_stato"] in liberi]
            fuori = max(0, len(esterne) - FA.FOTO_AI_MAX_PER_AUTO)
        massima = data.get("qualita") == "massima"
        modi = {fid: ("completa" if fid == copertina or massima else "scontorno") for fid in da_fare}
        if not da_fare:
            _err(400, "Nessuna foto esterna da migliorare (gli interni non si modificano)")
        if not _puo(conn, u["id"], "foto_ai", len(da_fare)):
            _err(429, "Hai migliorato molte foto oggi: riprova domani")
        op = dict(r["opzioni"] or {})
        if data.get("sfondo") in FA.SFONDI:
            op["sfondo"] = data["sfondo"]
        _salva_bozza(conn, ins, opzioni=op)
        for fid in da_fare:
            conn.execute("UPDATE gestionale_inserimento_foto SET migliora_stato='in_coda', migliora_errore=NULL, "
                         "migliora_info=%s::jsonb WHERE id=%s", (json.dumps({"modo_chiesto": modi[fid]}), fid))
        conn.commit()
    pf = FOTO or FA.crea_provider()
    risparmio = FA.sa_scontornare(pf)
    # stima massima (senza cache): copertina = Plus + 2 maschere (originale e controllo), le altre = 1 maschera
    stima = (round(sum(FA.COSTO_USD["completa"] + 2 * FA.COSTO_USD["scontorno"] if m == "completa"
                       else FA.COSTO_USD["scontorno"] for m in modi.values()), 2) if risparmio else None)
    if getattr(pf, "ridisegna", False) and callable(getattr(pf, "costo", None)):
        # Nano Banana: un tentativo a foto + controlli AI (circa 0,02 $ ognuno); i ritentativi solo se bocciata
        stima = round(sum(pf.costo(m == "completa") + (0.04 if m == "completa" else 0.02) for m in modi.values()), 2)
    _in_sottofondo(lavora_coda, ins, u["id"])
    return _app().jsonify({"ok": True, "in_coda": len(da_fare), "fuori_tetto": fuori, "copertina": copertina,
                           "stima_costo_usd": stima}, 202)


def sfondo_salone(request: Request):
    """GET /api/gestionale/sfondo-salone: lo showroom del salone (stile e stili tra cui scegliere)."""
    u = _utente(request)
    with _app().connect() as conn:
        out = sfondo_salone_json(conn, u["id"])
        conn.commit()
    return _app().jsonify(out)


async def sfondo_salone_cambia(request: Request):
    """POST /api/gestionale/sfondo-salone {"stile": chiave | null}: cambia lo showroom del salone (null = un altro
    a sorpresa). Vale per le foto lavorate da ora in poi."""
    u = _utente(request)
    data = await _app().body(request)
    stile = data.get("stile")
    if stile is not None and stile not in FA.STILI:
        _err(400, "Stile non valido")
    with _app().connect() as conn:
        FA.cambia_stile(conn, u["id"], stile)
        out = sfondo_salone_json(conn, u["id"])
        conn.commit()
    return _app().jsonify(out)


def sfondo_salone_anteprima(request: Request):
    u = _utente(request)
    with _app().connect() as conn:
        r = conn.execute("SELECT stile, giro, contenuto FROM gestionale_sfondi_salone WHERE dealer_id=%s",
                         (u["id"],)).fetchone()
    a = FA.stile_salone(u["id"], r["stile"], r["giro"]) if r else FA.stile_salone(u["id"])
    if r and r.get("contenuto"):
        a["immagine"] = G._bytes(r["contenuto"])
    return Response(FA.anteprima_ambiente(a), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


async def logo_carica(request: Request):
    """POST /api/gestionale/logo {"logo": "data:image/png;base64,…"}: per coprire la targa nelle foto."""
    u = _utente(request)
    data = await _app().body(request)
    m = re.match(r"^data:image/(?:jpeg|png|webp);base64,([A-Za-z0-9+/=\s]+)$", str(data.get("logo") or ""))
    if not m:
        _err(400, "Logo non valido: usa un file PNG, JPEG o WebP")
    try:
        raw = base64.b64decode(m.group(1), validate=False)
    except Exception:
        _err(400, "Logo non valido")
    if len(raw) > 2_000_000:
        _err(413, "Logo troppo grande")

    def png():
        im = G.apri_immagine(raw, 600, pixel_max=20_000_000).convert("RGBA")
        im.thumbnail((600, 200))
        out = io.BytesIO()
        im.save(out, "PNG", optimize=True)
        return out.getvalue()
    try:
        c = await run_in_threadpool(png)
    except Exception:
        _err(400, "Il file non è un'immagine leggibile")
    with _app().connect() as conn:
        conn.execute("INSERT INTO gestionale_loghi (dealer_id, contenuto) VALUES (%s,%s) ON CONFLICT (dealer_id) "
                     "DO UPDATE SET contenuto=EXCLUDED.contenuto, aggiornato=now()", (u["id"], c))
        conn.commit()
    return _app().jsonify({"ok": True})


_CATALOGO: dict = {}


def catalogo(request: Request):
    """GET /api/gestionale/inserimento/catalogo[?marca=&modello=&carburante=&anno=]: scelta a mano dalla lista
    (marche note, modelli e versioni presenti nei nostri annunci)."""
    _utente(request)
    q = request.query_params
    marca = slug_marca(q.get("marca"))
    if not marca:
        return _app().jsonify({"marche": [m["v"] for m in marche()]})
    from ..core.normalize import canon_model, slug
    from ..pricing import valore_base as VB
    modello = canon_model(marca, slug(q.get("modello"))) if q.get("modello") else None
    carb = q.get("carburante") if q.get("carburante") in U.CARBURANTI else None
    try:
        anno = int(q.get("anno")) if q.get("anno") else None
    except ValueError:
        anno = None
    k = (marca, modello, carb, anno)
    c = _CATALOGO.get(k)
    if c and time.time() - c[0] < 6 * 3600:
        return _app().jsonify(c[1])
    with _app().connect() as conn:
        if not modello:
            righe = conn.execute(
                "SELECT model, count(*) AS n FROM listings WHERE make = ANY(%s) AND model IS NOT NULL "
                "AND first_seen_at > now() - interval '365 days' GROUP BY model HAVING count(*) >= 2 "
                "ORDER BY n DESC LIMIT 150", (VB._varianti(marca),)).fetchall()
            out = {"marca": nome_marca(marca), "modelli": sorted({nome_modello(r["model"]) for r in righe if r["model"]},
                                                                  key=str.lower)}
        else:
            righe = conn.execute(
                "SELECT version_raw AS v, fuel, round(avg(power_kw)) AS kw, count(*) AS n FROM listings "
                "WHERE make = ANY(%s) AND model = ANY(%s) AND version_raw IS NOT NULL AND length(version_raw) > 1 "
                "AND (%s::text IS NULL OR fuel = %s::text) AND (%s::int IS NULL OR year BETWEEN %s::int - 2 AND %s::int + 2) "
                "AND first_seen_at > now() - interval '540 days' GROUP BY version_raw, fuel "
                "ORDER BY n DESC LIMIT 80", (VB._varianti(marca), VB._varianti(modello), carb, carb, anno, anno, anno)
            ).fetchall()
            viste: dict = {}
            for r in righe:
                kk = _chiave_versione(r["v"])
                if kk and kk not in viste:
                    viste[kk] = {"versione": str(r["v"]).strip()[:160], "carburante": r.get("fuel"),
                                 "kw": int(r["kw"]) if r.get("kw") else None, "n": int(r["n"])}
            out = {"marca": nome_marca(marca), "modello": nome_modello(modello), "versioni": list(viste.values())[:50]}
    if len(_CATALOGO) > 500:
        _CATALOGO.clear()
    _CATALOGO[k] = (time.time(), out)
    return _app().jsonify(out)


async def salva(request: Request):
    """POST /api/gestionale/inserimento/<id>/salva {"km", "prezzo", "campi", "dotazioni", "note", "testi",
    "copri_targa"}: l'auto entra nello stock del gestionale (gestionale_auto + gestionale_foto). I km sono obbligatori."""
    u = _utente(request)
    ins = int(request.path_params["id"])
    data = await _app().body(request)
    if data.get("km") in (None, ""):
        _err(400, "Scrivi i km: è l'unico dato che non possiamo sapere")

    def lavoro():
        with _app().connect() as conn:
            r = _aperto(conn, u["id"], ins)
            campi = r["campi"] or {}
            for k, v in (data.get("campi") or {}).items():
                if k in CAMPI_SCHEDA:
                    val = _valore_campo(k, v)
                    if val is None:
                        campi.pop(k, None)
                    elif (campi.get(k) or {}).get("v") != val:
                        campi[k] = {"v": val, "da": "mano", "controlla": False}
            v = valori(campi)
            targa = VT.decifra(r.get("targa_cifrata"))
            t = data.get("testi") if isinstance(data.get("testi"), dict) else (r.get("testi") or {})
            it = t.get("it") if isinstance(t.get("it"), dict) else {}
            base = {"marca": v.get("marca"), "modello": v.get("modello"), "versione": v.get("versione"),
                    "anno": v.get("anno"), "km": data.get("km"), "carburante": v.get("carburante"),
                    "cambio": v.get("cambio"), "potenza_kw": v.get("potenza_kw"), "prezzo": data.get("prezzo"),
                    "colore": v.get("colore"), "targa": targa, "dotazioni": data.get("dotazioni") or [],
                    "descrizione": data.get("note"),
                    "titolo_annuncio": togli_targa(it.get("titolo"), targa),
                    "testo_annuncio": togli_targa(it.get("descrizione"), targa)}
            d = G.pulisci(base)                          # stessi controlli della scheda a mano
            if d.get("km") is None:
                _err(400, "Scrivi i km: è l'unico dato che non possiamo sapere")
            n = conn.execute("SELECT count(*) AS n FROM gestionale_auto WHERE dealer_id=%s", (u["id"],)).fetchone()["n"]
            if n >= G.MAX_AUTO:
                _err(400, f"Hai già {G.MAX_AUTO} auto: elimina quelle vendute da tempo")
            lingue = {k: {"titolo": togli_targa(t[k].get("titolo"), targa)[:150],
                          "descrizione": togli_targa(t[k].get("descrizione"), targa)[:5000]}
                      for k in ("de", "en") if isinstance(t.get(k), dict) and t[k].get("descrizione")}
            extra = {"carrozzeria": carrozzeria_scheda(v.get("carrozzeria")), "porte": v.get("porte"), "posti": v.get("posti"),
                     "cilindrata_cc": v.get("cilindrata_cc"), "euro": v.get("euro"),
                     "prima_immatricolazione": v.get("prima_immatricolazione"),
                     "provenienza": json.dumps({k: c["da"] for k, c in campi.items() if c}, ensure_ascii=False),
                     "testi_lingue": json.dumps(lingue, ensure_ascii=False) if lingue else None,
                     "inserimento_id": ins,
                     "testo_da": (("mano" if data.get("testi_modificati") else t.get("da") or "mano")
                                  if d.get("testo_annuncio") else None)}
            for k in [k for k in extra if k in d]:       # 28/11: anche pulisci() dei canali dà carrozzeria/porte/posti
                if d[k] is None:
                    d[k] = extra[k]
                del extra[k]
            col = list(d) + list(extra)
            vals = [d[k] for k in d] + [extra[k] for k in extra]
            segnaposto = ["%s::jsonb" if k in ("provenienza", "testi_lingue", "dotazioni") else "%s" for k in col]
            a = conn.execute(f"INSERT INTO gestionale_auto (dealer_id, {', '.join(col)}) VALUES (%s, {', '.join(segnaposto)}) "
                             "RETURNING id", [u["id"]] + vals).fetchone()
            aid = a["id"]
            copri = data.get("copri_targa", (r["opzioni"] or {}).get("copri_targa", True))
            pos = foto_nello_stock(conn, u["id"], ins, aid, copri)
            riga = G._mia(conn, u["id"], aid)
            p = r.get("prezzo") if r.get("km") == d["km"] else None
            if U.riga_valutazione(riga):
                G._salva_mercato(conn, aid, G.prezzo_giusto_zone(riga, basi_per(conn, u["id"], v) or []))
            # la bozza è chiusa: niente più foto né targa doppie nel database
            conn.execute("UPDATE gestionale_inserimento_foto SET contenuto=NULL, migliorata=NULL WHERE inserimento_id=%s",
                         (ins,))
            _salva_bozza(conn, ins, stato="salvato", auto_id=aid, km=d["km"], prezzo=p, targa_cifrata=None,
                         campi=campi)
            conn.commit()
            riga = G._mia(conn, u["id"], aid)
            fo = G._foto_di(conn, u["id"], aid).get(aid, [])
            out = G._auto_json(riga, fo, None, G._salone(conn, u["id"]))
        log.info("INSERIMENTO salvato: commerciante %s, bozza %s, auto %s, foto %d", u["id"], ins, aid, pos)
        return {"auto": out, "fascia": fascia(d.get("prezzo"), p)}
    return _app().jsonify(await run_in_threadpool(lavoro), 201)


def foto_nello_stock(conn, dealer_id: int, ins: int, aid: int, copri: bool = True) -> int:
    """Le foto della bozza `ins` diventano le foto dell'auto `aid` (in ordine; la migliorata se scelta; targa coperta
    dove l'AI l'ha vista). Usata da "Salva" e da Studio (Jarvis: aggiungi_auto). Ritorna quante foto sono entrate."""
    sal = G._salone(conn, dealer_id) or {}
    logo = _logo(conn, dealer_id) if copri else None
    ids = [x["id"] for x in conn.execute("SELECT id FROM gestionale_inserimento_foto WHERE inserimento_id=%s "
                                         "ORDER BY posizione, id", (ins,)).fetchall()]
    pos = 0
    for fid in ids[:G.MAX_FOTO]:               # una foto alla volta in memoria (originale + migliorata)
        f = conn.execute("SELECT id, contenuto, migliorata, scelta, targa_box, migliorata_coperta "
                         "FROM gestionale_inserimento_foto WHERE id=%s", (fid,)).fetchone()
        if not f:
            continue
        mig = G._bytes(f.get("migliorata")) if f.get("scelta") == "migliorata" else None
        c = mig or G._bytes(f.get("contenuto"))
        if not c:
            continue
        box = _j(f.get("targa_box"), None)
        if copri and box and not (mig and f.get("migliorata_coperta")):
            c = FA.copri_targa(c, box, sal.get("nome"), logo)
        if not mig:                            # 29/11: la migliorata è già 4K e senza EXIF: niente seconda
            c = G.riduci(c, G.FOTO_LATO) or c  # compressione che ne abbasserebbe la qualità
        conn.execute("INSERT INTO gestionale_foto (auto_id, posizione, contenuto, provata) VALUES (%s,%s,%s,now())",
                     (aid, pos, c))
        pos += 1
    return pos


ROTTE = [
    Route("/api/gestionale/inserimento", crea, methods=["POST"]),
    Route("/api/gestionale/inserimento/catalogo", catalogo),
    Route("/api/gestionale/inserimento/{id:int}", leggi),
    Route("/api/gestionale/inserimento/{id:int}", modifica, methods=["PUT"]),
    Route("/api/gestionale/inserimento/{id:int}", annulla, methods=["DELETE"]),
    Route("/api/gestionale/inserimento/{id:int}/foto", foto_carica, methods=["POST"]),
    Route("/api/gestionale/inserimento/{id:int}/foto", foto_ordina, methods=["PUT"]),
    Route("/api/gestionale/inserimento/foto/{id:int}", foto_elimina, methods=["DELETE"]),
    Route("/api/gestionale/inserimento/foto/{id:int}", foto_scegli, methods=["PUT"]),
    Route("/api/gestionale/inserimento/{id:int}/analizza", analizza, methods=["POST"]),
    Route("/api/gestionale/inserimento/{id:int}/prezzo", prezzo, methods=["POST"]),
    Route("/api/gestionale/inserimento/{id:int}/testi", testi, methods=["POST"]),
    Route("/api/gestionale/inserimento/{id:int}/migliora", migliora, methods=["POST"]),
    Route("/api/gestionale/inserimento/{id:int}/salva", salva, methods=["POST"]),
    Route("/api/gestionale/logo", logo_carica, methods=["POST"]),
    Route("/api/gestionale/sfondo-salone", sfondo_salone),
    Route("/api/gestionale/sfondo-salone", sfondo_salone_cambia, methods=["POST"]),
    Route("/api/gestionale/sfondo-salone.jpg", sfondo_salone_anteprima),
    Route("/gestionale-bozza-foto/{id:int}.jpg", foto_bozza),
]

# le rotte entrano in quelle del gestionale (app.py le monta con *gestionale.ROTTE): vale in qualunque ordine si
# importino i due moduli (gestionale importa questo modulo in fondo)
if not any(getattr(r, "endpoint", None) is crea for r in G.ROTTE):
    G.ROTTE.extend(ROTTE)
