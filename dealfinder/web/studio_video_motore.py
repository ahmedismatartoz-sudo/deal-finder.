"""Skovo Studio, editor video: il "motore" senza database (12/12).

Qui c'è tutto quello che si prova senza rete né database:
  * il PIANO di montaggio (JSON, schema sotto): validazione e pulizia (valida_piano), piano di partenza (piano_base),
    regole a parole senza IA (applica_regole), istruzioni per il modello (SYSTEM_PIANO, piano_ai);
  * la LINEA DEL TEMPO: scene e scritte con i loro secondi (linea_auto, segmenti_clip, didascalie);
  * i COMANDI ffmpeg, sempre come lista di argomenti (mai una shell): comando_auto, comando_taglio, comando_finitura;
  * la GRAFICA (Pillow): foto preparate (riempite o con lo sfondo sfocato), scritte grandi e leggibili, chiusura;
  * l'esecuzione (esegui) con tempo massimo e annullamento, la lettura delle informazioni dei file (leggi_info,
    leggi_silenzi).

Schema del piano (versione 1); i campi mancanti prendono il valore di partenza, quelli sconosciuti si ignorano:
  tipo            "auto" (video dalle foto di un'auto dello stock) | "clip" (montaggio di video caricati)
  formati         lista di "9:16" (Reels/TikTok/Stories), "16:9" (YouTube/portali), "1:1"; 1 o 2 formati
  durata          secondi del video finito (auto: 20-45; clip: fino al limite del salone) o null = automatica
  foto            ordine delle foto (id di gestionale_foto dell'auto), al massimo 12; [] = tutte nell'ordine del gestionale
  titolo          es. "Volkswagen Golf" (max 48)     sottotitolo   es. "2019 · 85.000 km · Diesel" (max 60)
  prezzo          es. "14.900 €" o null               prezzo_grande sì/no
  punti           2-3 punti forti brevi (max 42 caratteri l'uno)
  chiusura        {"titolo": nome del salone, "telefono", "indirizzo", "testo": es. "Ti aspettiamo!"}
  logo            sì/no (logo caricato dal salone, altrimenti il nome in un riquadro)
  voce            null | {"testo": "..."} voce fuori campo (max 450 caratteri, letta da voce.tts)
  musica          null | "generata" (nostra, senza diritti) | id di un file musica caricato dal salone
  volume_musica   0-1
  clip            [{"id", "inizio", "fine" (null = fino in fondo), "velocita" 0.5-3, "ruota" 0/90/180/270, "muto"}]
  adatta          "ritaglia" (riempie il formato tagliando i bordi) | "sfocato" (video intero, sfondo sfocato)
  togli_silenzi   sì/no      sottotitoli   sì/no      transizione  "taglio" | "dissolvenza"
  normalizza_audio sì/no
  testi           [{"testo", "da", "a", "posizione": "alto"|"centro"|"basso", "grande"}] scritte libere, max 8
  colore          "#RRGGBB" colore del prezzo e dei riquadri
"""
from __future__ import annotations

import io
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
import wave

FPS = 30
FORMATI = {"9:16": (9, 16), "16:9": (16, 9), "1:1": (1, 1)}
TRANSIZIONE_S = 0.5
CHIUSURA_S = 4.0
AUTO_MIN_S, AUTO_MAX_S = 20.0, 45.0
LIBERO_MIN_S = 7.0                     # 23/12: video da immagini non legati a un'auto (studio_crea): anche corti
FOTO_MAX = 12
CLIP_MAX = 10
TESTI_MAX = 8
PUNTI_MAX = 3
VOCE_MAX = 450
COLORE = "#FFD60A"
GIALLO = (255, 214, 10)
DEMUXER_OK = {"mov", "matroska", "mp3", "wav", "ogg", "aac"}
CAMPI = ("tipo", "formati", "durata", "foto", "titolo", "sottotitolo", "prezzo", "prezzo_grande", "punti", "chiusura",
         "logo", "voce", "musica", "volume_musica", "clip", "adatta", "togli_silenzi", "sottotitoli", "transizione",
         "normalizza_audio", "testi", "colore", "auto_id")


class PianoErrore(ValueError):
    """Piano non valido: .problemi è la lista delle frasi."""

    def __init__(self, problemi):
        self.problemi = list(problemi)
        super().__init__("; ".join(self.problemi))


class VideoErrore(RuntimeError):
    """Errore del montaggio (ffmpeg, file non leggibile, tempo scaduto): frase per il titolare."""


# ================================================================== testi
_CTRL = re.compile(r"[\x00-\x1f\x7f​-‏‪-‮⁦-⁩]")


def pulisci_testo(v, massimo: int) -> str:
    """Testo per lo schermo: niente caratteri di controllo, spazi singoli, tagliato a una parola intera."""
    if v is None or isinstance(v, (dict, list, tuple, set, bool)):
        return ""
    t = " ".join(_CTRL.sub(" ", str(v)).split())
    if len(t) <= massimo:
        return t
    corto = t[:massimo]
    if " " in corto[massimo // 2:]:
        corto = corto[:corto.rfind(" ")]
    return corto.rstrip(" ,.;:-–")


def euro(n) -> str:
    try:
        v = int(round(float(n)))
    except (TypeError, ValueError):
        return ""
    return f"{v:,}".replace(",", ".") + " €"


def km_testo(km) -> str:
    try:
        return f"{int(km):,}".replace(",", ".") + " km"
    except (TypeError, ValueError):
        return ""


def nome_file(nome, predefinito: str = "file") -> str:
    """Nome di file pulito (lettere, numeri, punto, trattino, sottolineato), senza cartelle, max 80 caratteri."""
    base = str(nome or "").replace("\\", "/").split("/")[-1]
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._-")[:80]
    return base or predefinito


def dimensioni(formato: str, lato_corto: int = 1080) -> tuple[int, int]:
    """Larghezza e altezza (pari) per il formato."""
    a, b = FORMATI.get(formato, (9, 16))
    lato_corto = max(64, int(lato_corto))
    if a <= b:
        w, h = lato_corto, lato_corto * b / a
    else:
        w, h = lato_corto * a / b, lato_corto
    return int(w) // 2 * 2, int(round(h)) // 2 * 2


# ================================================================== piano: validazione
def _bool(v, nome: str, problemi: list, predefinito: bool = False) -> bool:
    if v is None:
        return predefinito
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)) and v in (0, 1):
        return bool(v)
    if isinstance(v, str) and v.strip().lower() in ("si", "sì", "true", "1", "no", "false", "0"):
        return v.strip().lower() in ("si", "sì", "true", "1")
    problemi.append(f"{nome}: serve sì o no")
    return predefinito


def _num(v, nome: str, problemi: list, minimo: float, massimo: float, predefinito=None, nullo: bool = True):
    if v is None or v == "":
        if not nullo and predefinito is None:
            problemi.append(f"{nome}: manca")
        return predefinito
    if isinstance(v, bool):
        problemi.append(f"{nome}: serve un numero")
        return predefinito
    try:
        x = float(str(v).replace(",", ".")) if isinstance(v, str) else float(v)
    except (TypeError, ValueError):
        problemi.append(f"{nome}: serve un numero")
        return predefinito
    if not math.isfinite(x):
        problemi.append(f"{nome}: serve un numero")
        return predefinito
    return round(min(max(x, minimo), massimo), 3)


def _id(v) -> int | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v if 0 < v < 2 ** 62 else None
    if isinstance(v, str) and re.fullmatch(r"\d{1,18}", v.strip()):
        return int(v.strip())
    if isinstance(v, float) and v.is_integer():
        return _id(int(v))
    return None


def valida_piano(raw, ctx: dict | None = None) -> dict:
    """Piano pulito e completo, oppure PianoErrore con i problemi. Deterministico: stesso ingresso, stesso piano.

    ctx (tutto facoltativo): tipo (vince su quello del piano), foto_ids (foto dell'auto, in ordine), clip_ids
    ({id: durata in secondi o None}), musica_ids, durata_max (limite del salone per i montaggi), formati_ammessi."""
    ctx = ctx or {}
    problemi: list[str] = []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raise PianoErrore(["il piano non è un JSON leggibile"])
    if not isinstance(raw, dict):
        raise PianoErrore(["il piano deve essere un oggetto JSON"])
    p: dict = {}
    tipo = ctx.get("tipo") or raw.get("tipo")
    if tipo not in ("auto", "clip"):
        raise PianoErrore(["tipo: deve essere 'auto' o 'clip'"])
    p["tipo"] = tipo
    # formati
    f = raw.get("formati", raw.get("formato"))
    if f is None:
        f = ["9:16"]
    if isinstance(f, str):
        f = [f]
    if not isinstance(f, list):
        problemi.append("formati: serve una lista")
        f = ["9:16"]
    fm = []
    for x in f:
        x = str(x).strip().replace("x", ":").replace("/", ":")
        x = {"verticale": "9:16", "orizzontale": "16:9", "quadrato": "1:1"}.get(x.lower(), x)
        if x not in FORMATI:
            problemi.append(f"formato sconosciuto: {pulisci_testo(x, 20)}")
        elif x not in fm:
            fm.append(x)
    p["formati"] = fm[:2] or ["9:16"]
    # durata
    if tipo == "auto":
        if raw.get("libero"):
            p["libero"] = True
        p["durata"] = _num(raw.get("durata"), "durata", problemi, LIBERO_MIN_S if p.get("libero") else AUTO_MIN_S, AUTO_MAX_S)
    else:
        p["durata"] = _num(raw.get("durata"), "durata", problemi, 3, float(ctx.get("durata_max") or 90))
    # foto
    foto_ids = [int(x) for x in (ctx.get("foto_ids") or [])]
    fo = raw.get("foto") or []
    if not isinstance(fo, list):
        problemi.append("foto: serve una lista di id")
        fo = []
    pulite = []
    for x in fo:
        i = _id(x)
        if i is None or (foto_ids and i not in foto_ids):
            problemi.append(f"foto {pulisci_testo(x, 20)}: non è una foto di questa auto")
        elif i not in pulite:
            pulite.append(i)
    p["foto"] = pulite[:FOTO_MAX]
    p["auto_id"] = _id(raw.get("auto_id")) if tipo == "auto" else None
    if tipo == "auto" and ctx.get("auto_id"):
        p["auto_id"] = int(ctx["auto_id"])
    # scritte
    p["titolo"] = pulisci_testo(raw.get("titolo"), 48)
    p["sottotitolo"] = pulisci_testo(raw.get("sottotitolo"), 60)
    pr = raw.get("prezzo")
    if isinstance(pr, (int, float)) and not isinstance(pr, bool):
        pr = euro(pr) if 0 < pr < 10 ** 8 else ""
    p["prezzo"] = pulisci_testo(pr, 20) or None
    p["prezzo_grande"] = _bool(raw.get("prezzo_grande"), "prezzo_grande", problemi)
    pu = raw.get("punti") or []
    if isinstance(pu, str):
        pu = [pu]
    if not isinstance(pu, list):
        problemi.append("punti: serve una lista")
        pu = []
    p["punti"] = [t for t in (pulisci_testo(x, 42) for x in pu) if t][:PUNTI_MAX]
    ch = raw.get("chiusura") or {}
    if not isinstance(ch, dict):
        problemi.append("chiusura: serve un oggetto")
        ch = {}
    p["chiusura"] = {"titolo": pulisci_testo(ch.get("titolo"), 40), "telefono": pulisci_testo(ch.get("telefono"), 24),
                     "indirizzo": pulisci_testo(ch.get("indirizzo"), 60), "testo": pulisci_testo(ch.get("testo"), 40)}
    p["logo"] = _bool(raw.get("logo"), "logo", problemi, True)
    # voce
    vo = raw.get("voce")
    if vo in (None, False, "", {}):
        p["voce"] = None
    elif isinstance(vo, str):
        p["voce"] = {"testo": pulisci_testo(vo, VOCE_MAX)} if pulisci_testo(vo, VOCE_MAX) else None
    elif isinstance(vo, dict):
        t = pulisci_testo(vo.get("testo"), VOCE_MAX)
        p["voce"] = {"testo": t} if t else None
    elif vo is True:
        p["voce"] = {"testo": ""}                 # testo da scrivere (piano_base lo riempie)
    else:
        problemi.append("voce: serve un testo o null")
        p["voce"] = None
    # musica
    mu = raw.get("musica")
    musica_ids = {int(x) for x in (ctx.get("musica_ids") or [])}
    if mu in (None, False, "", "nessuna", "no"):
        p["musica"] = None
    elif mu in (True, "generata", "si", "sì"):
        p["musica"] = "generata"
    else:
        i = _id(mu)
        if i is None or (i not in musica_ids):
            problemi.append("musica: solo 'generata' o un file musica caricato dal salone")
            p["musica"] = None
        else:
            p["musica"] = i
    vm = _num(raw.get("volume_musica"), "volume_musica", problemi, 0, 1)
    p["volume_musica"] = vm if vm is not None else (0.18 if p["voce"] else (0.15 if tipo == "clip" else 0.55))
    # clip
    clip_ids = {int(k): v for k, v in (ctx.get("clip_ids") or {}).items()}
    cl = raw.get("clip") or []
    if not isinstance(cl, list):
        problemi.append("clip: serve una lista")
        cl = []
    pc = []
    for k, c in enumerate(cl[:CLIP_MAX * 2]):
        if isinstance(c, (int, str)) and _id(c):
            c = {"id": _id(c)}
        if not isinstance(c, dict):
            problemi.append(f"clip {k + 1}: serve un oggetto")
            continue
        i = _id(c.get("id"))
        if i is None or (clip_ids and i not in clip_ids) or (not clip_ids and ctx.get("clip_ids") is not None):
            problemi.append(f"clip {k + 1}: non è un video caricato da questo salone")
            continue
        dur = clip_ids.get(i)
        ini = _num(c.get("inizio"), f"clip {k + 1} inizio", problemi, 0, 3600, 0.0)
        fin = _num(c.get("fine"), f"clip {k + 1} fine", problemi, 0, 3600)
        if dur:
            ini = min(ini, max(0.0, dur - 0.5))
            if fin is not None:
                fin = min(fin, dur)
        if fin is not None and fin - ini < 0.5:
            problemi.append(f"clip {k + 1}: tra inizio e fine serve almeno mezzo secondo")
            continue
        ru = c.get("ruota", 0)
        try:
            ru = int(float(ru or 0)) % 360
        except (TypeError, ValueError):
            ru = -1
        if ru not in (0, 90, 180, 270):
            problemi.append(f"clip {k + 1}: si ruota solo di 90, 180 o 270 gradi")
            ru = 0
        pc.append({"id": i, "inizio": ini, "fine": fin,
                   "velocita": _num(c.get("velocita"), f"clip {k + 1} velocità", problemi, 0.5, 3, 1.0),
                   "ruota": ru, "muto": _bool(c.get("muto"), f"clip {k + 1} muto", problemi)})
    if len(pc) > CLIP_MAX:
        problemi.append(f"al massimo {CLIP_MAX} pezzi di video")
    p["clip"] = pc[:CLIP_MAX]
    if tipo == "clip" and not p["clip"]:
        problemi.append("serve almeno un video caricato")
    ad = raw.get("adatta") or ("ritaglia" if tipo == "auto" else "sfocato")
    if ad not in ("ritaglia", "sfocato"):
        problemi.append("adatta: 'ritaglia' o 'sfocato'")
        ad = "sfocato"
    p["adatta"] = ad
    p["togli_silenzi"] = _bool(raw.get("togli_silenzi"), "togli_silenzi", problemi)
    p["sottotitoli"] = _bool(raw.get("sottotitoli"), "sottotitoli", problemi)
    tr = raw.get("transizione") or ("dissolvenza" if tipo == "auto" else "taglio")
    if tr not in ("taglio", "dissolvenza"):
        problemi.append("transizione: 'taglio' o 'dissolvenza'")
        tr = "taglio"
    p["transizione"] = tr
    p["normalizza_audio"] = _bool(raw.get("normalizza_audio"), "normalizza_audio", problemi, True)
    te = raw.get("testi") or []
    if not isinstance(te, list):
        problemi.append("testi: serve una lista")
        te = []
    pt = []
    for k, t in enumerate(te[:TESTI_MAX * 2]):
        if not isinstance(t, dict):
            problemi.append(f"testo {k + 1}: serve un oggetto")
            continue
        s = pulisci_testo(t.get("testo"), 60)
        if not s:
            continue
        da = _num(t.get("da"), f"testo {k + 1} da", problemi, 0, 3600, 0.0)
        a = _num(t.get("a"), f"testo {k + 1} a", problemi, 0, 3600, da + 3)
        if a <= da:
            a = da + 3
        pos = t.get("posizione") or "alto"
        if pos not in ("alto", "centro", "basso"):
            problemi.append(f"testo {k + 1}: posizione 'alto', 'centro' o 'basso'")
            pos = "alto"
        pt.append({"testo": s, "da": da, "a": a, "posizione": pos,
                   "grande": _bool(t.get("grande"), f"testo {k + 1} grande", problemi)})
    p["testi"] = pt[:TESTI_MAX]
    col = str(raw.get("colore") or COLORE).strip()
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", col):
        problemi.append("colore: serve #RRGGBB")
        col = COLORE
    p["colore"] = col.upper()
    if problemi:
        raise PianoErrore(problemi)
    return p


def colore_rgb(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


# ================================================================== piano: partenza e regole a parole
def testo_voce_auto(auto: dict, salone: dict | None = None) -> str:
    """Voce fuori campo senza IA: breve, in italiano parlato, solo dati veri."""
    salone = salone or {}
    nome = " ".join(x for x in (auto.get("marca"), auto.get("modello")) if x) or "questa auto"
    pezzi = [nome + (f" del {auto['anno']}" if auto.get("anno") else "")]
    if auto.get("km"):
        km = int(auto["km"])
        pezzi.append(f"{round(km / 1000)} mila chilometri" if km >= 1000 else f"{km} chilometri")
    if auto.get("carburante"):
        pezzi.append(str(auto["carburante"]))
    s = ", ".join(pezzi) + "."
    if auto.get("prezzo"):
        s += f" A {euro(auto['prezzo']).replace(' €', '')} euro."
    s += f" Vieni a vederla da {salone.get('nome') or 'noi'}" + (f": chiama il {salone['telefono']}." if salone.get("telefono") else ".")
    return pulisci_testo(s, VOCE_MAX)


def punti_auto(auto: dict) -> list[str]:
    """2-3 punti forti dai dati del gestionale (dotazioni prima, poi cambio, potenza, carburante)."""
    out = []
    dot = auto.get("dotazioni")
    if isinstance(dot, str):
        try:
            dot = json.loads(dot)
        except ValueError:
            dot = []
    for d in dot if isinstance(dot, list) else []:
        t = pulisci_testo(d if not isinstance(d, dict) else d.get("nome") or d.get("testo"), 42)
        if t and t.lower() not in {x.lower() for x in out}:
            out.append(t[:1].upper() + t[1:])
        if len(out) >= 3:
            return out
    if auto.get("cambio") == "automatico":
        out.append("Cambio automatico")
    if auto.get("potenza_kw"):
        out.append(f"{int(auto['potenza_kw'])} kW ({round(int(auto['potenza_kw']) * 1.36)} CV)")
    if auto.get("carburante") in ("ibrida", "elettrica"):
        out.append(f"{str(auto['carburante']).capitalize()}")
    return out[:3]                         # 23/12: mai più «Garanzia e tagliando fatti» di riempimento: nessuno l'aveva detto


def piano_base(tipo: str, auto: dict | None = None, salone: dict | None = None, scelte: dict | None = None) -> dict:
    """Piano di partenza (grezzo, da passare a valida_piano) dai dati veri e dalle scelte dei tasti."""
    auto, salone, scelte = auto or {}, salone or {}, scelte or {}
    p: dict = {"tipo": tipo, "formati": scelte.get("formati") or (["9:16", "16:9"] if tipo == "auto" else ["9:16"])}
    if tipo == "auto":
        sotto = " · ".join(x for x in (str(auto.get("anno") or ""), km_testo(auto.get("km")) if auto.get("km") else "",
                                        str(auto.get("carburante") or "").capitalize()) if x)
        p.update(titolo=" ".join(x for x in (auto.get("marca"), auto.get("modello")) if x), sottotitolo=sotto,
                 prezzo=euro(auto["prezzo"]) if auto.get("prezzo") else None, punti=punti_auto(auto),
                 musica="generata", auto_id=auto.get("id"), transizione="dissolvenza", adatta="ritaglia",
                 voce={"testo": testo_voce_auto(auto, salone)} if scelte.get("voce") else None,
                 sottotitoli=bool(scelte.get("sottotitoli") and scelte.get("voce")))
    else:
        p.update(clip=[{"id": i} for i in scelte.get("clip") or []], musica=None, adatta="sfocato",
                 sottotitoli=bool(scelte.get("sottotitoli")), togli_silenzi=bool(scelte.get("togli_silenzi")),
                 transizione="taglio")
    p["chiusura"] = {"titolo": salone.get("nome") or "", "telefono": salone.get("telefono") or "",
                     "indirizzo": ", ".join(x for x in (salone.get("indirizzo"), salone.get("comune")) if x),
                     "testo": "Ti aspettiamo!"}
    for k in ("prezzo_grande", "musica", "durata"):
        if k in scelte and scelte[k] is not None:
            p[k] = scelte[k]
    return p


_NUM_PAROLE = {"un": 1, "uno": 1, "una": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6, "sette": 7,
               "otto": 8, "nove": 9, "dieci": 10, "mezzo": 0.5, "quindici": 15, "venti": 20, "trenta": 30}
_N = r"(\d+(?:[.,]\d+)?|" + "|".join(_NUM_PAROLE) + r")"


def _n(s: str) -> float:
    s = s.lower()
    return float(_NUM_PAROLE[s]) if s in _NUM_PAROLE else float(s.replace(",", "."))


def applica_regole(piano: dict, richiesta: str, ctx: dict | None = None) -> dict:
    """Le richieste più comuni capite senza IA (deterministico). Ritorna un piano grezzo nuovo (da validare)."""
    p = json.loads(json.dumps(piano))
    t = " " + " ".join(str(richiesta or "").lower().replace("’", "'").split()) + " "
    ctx = ctx or {}
    oriz = re.search(r"orizzontal|youtube|16[:/x ]9|portal", t)
    vert = re.search(r"verticale|reel|storie|stories|tiktok|9[:/x ]16|instagram", t)
    if re.search(r"tutti e due|entrambi|tutti i formati|due formati", t) or (oriz and vert):
        p["formati"] = ["9:16", "16:9"]
    elif oriz:
        p["formati"] = ["16:9"]
    elif vert:
        p["formati"] = ["9:16"]
    elif re.search(r"quadrat|\b1[:/x ]1\b", t):
        p["formati"] = ["1:1"]
    if re.search(r"(senza|niente|togli (la )?)\s*sottotitol", t):
        p["sottotitoli"] = False
    elif "sottotitol" in t or "scritte del parlato" in t:
        p["sottotitoli"] = True
    if re.search(r"(togli|taglia|elimina|leva)\w* (i |le )?(silenzi|pause|vuoti)", t):
        p["togli_silenzi"] = True
    if re.search(r"(senza|niente|togli (la )?)\s*musica", t):
        p["musica"] = None
    elif "musica" in t:
        ultima = (ctx.get("musica_ids") or [None])[-1]
        p["musica"] = ultima if (ultima and re.search(r"mia|nostra|caricat", t)) else (p.get("musica") or "generata")
    if re.search(r"(senza|niente|togli (la )?)\s*voce", t):
        p["voce"] = None
    elif re.search(r"\bvoce\b|speaker|narrat", t) and not p.get("voce"):
        p["voce"] = True
    if re.search(r"prezzo (bello |molto )?(grande|in grande|enorme|evidente|ben visibile)|grande il prezzo", t):
        p["prezzo_grande"] = True
    if re.search(r"dissolvenz|transizion|sfumat", t):
        p["transizione"] = "dissolvenza"
    if re.search(r"normalizz|alza il volume|volume uguale|audio uguale", t):
        p["normalizza_audio"] = True
    if re.search(r"ritaglia|riempi|tutto schermo|a tutto schermo", t):
        p["adatta"] = "ritaglia"
    if re.search(r"sfond\w* sfocat|non tagliare", t):
        p["adatta"] = "sfocato"
    m = re.search(r"(?:dura(?:ta)?|lung[oa]|da) (?:di |circa )?" + _N + r" second", t)
    if m:
        p["durata"] = _n(m.group(1))
    clip = p.get("clip") or []
    if clip:
        m = re.search(r"(?:taglia|togli|leva|elimina)\w* (?:i |il )?prim[io] " + _N + r" second", t)
        if m or re.search(r"(?:taglia|togli|leva|elimina)\w* (?:il )?primo secondo", t):
            clip[0]["inizio"] = (clip[0].get("inizio") or 0) + (_n(m.group(1)) if m else 1.0)
        m = re.search(r"(?:taglia|togli|leva|elimina)\w* (?:gli |l')?ultim[io] " + _N + r" second", t)
        if m or re.search(r"(?:taglia|togli|leva|elimina)\w* (?:l')?ultimo secondo", t):
            n = _n(m.group(1)) if m else 1.0
            dur = (ctx.get("clip_ids") or {}).get(clip[-1]["id"])
            if dur:
                clip[-1]["fine"] = max((clip[-1].get("inizio") or 0) + 0.5, (clip[-1].get("fine") or dur) - n)
        v = None
        m = re.search(r"(?:x|per |velocità )" + r"(\d(?:[.,]\d+)?)(?:x| volte)?\b", t)
        if re.search(r"velocizz|accelera|più veloce|veloce", t):
            v = 1.5
            if re.search(r"doppi|2x|x2|due volte", t):
                v = 2.0
            elif m:
                v = _n(m.group(1))
        if re.search(r"rallent|al rallentatore|slow ?motion", t):
            v = 0.5
        if v:
            for c in clip:
                c["velocita"] = v
        r = None
        if re.search(r"ruota|gira il video|raddrizza", t):
            r = 90
            if re.search(r"sinistr|antiorari", t):
                r = 270
            elif re.search(r"sottosopra|180|capovolt", t):
                r = 180
        if r:
            for c in clip:
                c["ruota"] = r
        if re.search(r"(togli|senza|leva)\w* (l')?audio|mut[oa]", t):
            for c in clip:
                c["muto"] = True
    # scritte tra virgolette: "scrivi 'Promo di Natale' all'inizio"
    for k, m in enumerate(re.finditer(r"[\"“«']([^\"”»']{2,60})[\"”»']", str(richiesta or ""))):
        if len(p.setdefault("testi", [])) >= TESTI_MAX:
            break
        pos = "centro" if "centro" in t else ("basso" if re.search(r"in basso|sotto", t) else "alto")
        da = 0.0
        if re.search(r"alla fine|in fondo", t):
            da = max(0.0, float(p.get("durata") or 20) - 4)
        p["testi"].append({"testo": m.group(1).strip(), "da": da + k * 3, "a": da + k * 3 + 3.5, "posizione": pos,
                           "grande": bool(re.search(r"grand", t))})
    return p


SYSTEM_PIANO = """Sei il montatore video di un salone di auto usate italiano. Ricevi un PIANO di partenza (JSON) e la RICHIESTA del titolare.
Rispondi SOLO con il piano completo aggiornato, in JSON, con queste chiavi (le altre le ignoro):
tipo, formati (lista di "9:16","16:9","1:1"), durata (numero o null), foto (id in ordine o []), titolo, sottotitolo, prezzo, prezzo_grande,
punti (max 3, brevi, max 42 caratteri), chiusura {titolo, telefono, indirizzo, testo}, logo, voce (null o {"testo"}), musica (null, "generata" o l'id di un file musica dell'elenco),
volume_musica (0-1), clip [{id, inizio, fine, velocita 0.5-3, ruota 0/90/180/270, muto}], adatta ("ritaglia"|"sfocato"), togli_silenzi, sottotitoli,
transizione ("taglio"|"dissolvenza"), normalizza_audio, testi [{testo, da, a, posizione "alto"|"centro"|"basso", grande}], colore "#RRGGBB".
Regole: cambia solo quello che la richiesta chiede, il resto resta com'è. Non inventare dati dell'auto (prezzo, km, anno, dotazioni): usa solo quelli del piano e dell'auto.
Usa solo gli id di foto, video e musica che ti do. Mai musica di altri: solo "generata" o i file del salone.
Video dell'auto: 20-45 secondi. Se serve la voce fuori campo, scrivi tu il testo: italiano parlato, cordiale, al massimo 55 parole, dati veri, finisce invitando a venire in salone.
"taglia i primi 3 secondi" = inizio del primo video +3; "gli ultimi 2 secondi" = fine dell'ultimo video = durata - 2."""


def contesto_ai(piano: dict, ctx: dict, auto: dict | None = None) -> str:
    """Il testo dato al modello insieme alla richiesta (solo dati del salone che chiede)."""
    dati = {"piano": piano, "foto_disponibili": list(ctx.get("foto_ids") or []),
            "video_caricati": [{"id": k, "secondi": v} for k, v in (ctx.get("clip_ids") or {}).items()],
            "musica_caricata": list(ctx.get("musica_ids") or [])}
    if auto:
        dati["auto"] = {k: auto.get(k) for k in ("marca", "modello", "versione", "anno", "km", "carburante", "cambio",
                                                 "potenza_kw", "prezzo", "colore", "dotazioni") if auto.get(k) is not None}
    return json.dumps(dati, ensure_ascii=False, default=str)


def piano_ai(richiesta: str, base: dict, ctx: dict, chiedi, auto: dict | None = None) -> tuple[dict, str, list]:
    """Piano dal modello (chiedi(system, testo) -> dict), validato. Se il modello non risponde o sbaglia: regole a
    parole sul piano di partenza. Ritorna (piano valido, "ia" | "regole", problemi trovati)."""
    problemi: list = []
    if chiedi is not None and str(richiesta or "").strip():
        try:
            testo = f"RICHIESTA: {pulisci_testo(richiesta, 1500)}\nDATI: {contesto_ai(base, ctx, auto)}"
            out = chiedi(SYSTEM_PIANO, testo)
            if isinstance(out, dict):
                if base.get("tipo") == "auto" and out.get("voce") is True:
                    out["voce"] = base.get("voce") or None
                return valida_piano(out, ctx), "ia", []
            problemi.append("il modello non ha dato un piano")
        except PianoErrore as e:
            problemi += e.problemi
        except Exception:                           # rete, chiave, limiti: si va avanti con le regole
            problemi.append("l'AI non ha risposto: ho montato il video con le regole di base")
    grezzo = applica_regole(base, richiesta, ctx)
    try:
        return valida_piano(grezzo, ctx), "regole", problemi
    except PianoErrore as e:
        return valida_piano(base, ctx), "regole", problemi + e.problemi


def completa_voce(piano: dict, auto: dict | None, salone: dict | None) -> dict:
    """voce: True o {"testo": ""} -> testo scritto dai dati veri."""
    if piano.get("voce") is not None and not piano["voce"].get("testo"):
        piano["voce"] = {"testo": testo_voce_auto(auto or {}, salone)} if piano["tipo"] == "auto" else None
    return piano


# ================================================================== linea del tempo
def durata_auto(piano: dict, durata_voce: float = 0.0) -> float:
    if piano.get("durata"):
        return float(piano["durata"])
    if durata_voce:
        return round(min(AUTO_MAX_S, max(LIBERO_MIN_S if piano.get("libero") else AUTO_MIN_S, durata_voce + 1.0 + CHIUSURA_S)), 2)
    return 24.0


def linea_auto(piano: dict, n_foto: int, durata_voce: float = 0.0) -> dict:
    """Scene (foto + chiusura) e scritte del video dell'auto, con i secondi. Somma delle scene meno le dissolvenze =
    durata."""
    if n_foto <= 0:
        raise VideoErrore("l'auto non ha foto: caricane almeno una nel gestionale")
    T = durata_auto(piano, durata_voce)
    X = TRANSIZIONE_S if piano.get("transizione") == "dissolvenza" else 0.0
    corpo = T - CHIUSURA_S
    n = max(1, min(n_foto, FOTO_MAX, int((corpo + X) // 2.5)))
    # n scene foto + chiusura: sum(d) - n*X = T  (n dissolvenze tra n+1 scene)
    d_foto = round((T + n * X - CHIUSURA_S) / n, 3)
    scene = [{"tipo": "foto", "indice": i, "durata": d_foto, "moto": i % 4} for i in range(n)]
    scene.append({"tipo": "chiusura", "durata": CHIUSURA_S})
    # la chiusura comincia qui (dopo la dissolvenza in ingresso)
    fine_corpo = round(T - CHIUSURA_S, 3)
    sc = []
    if piano.get("titolo") or piano.get("sottotitolo"):
        sc.append({"tipo": "titolo", "da": 0.3, "a": round(min(fine_corpo, max(4.5, fine_corpo * 0.45)), 3)})
    if piano.get("prezzo"):
        sc.append({"tipo": "prezzo", "da": 1.2, "a": fine_corpo})
    punti = piano.get("punti") or []
    if punti:
        inizio = min(4.0, fine_corpo * 0.25)
        w = (fine_corpo - inizio) / len(punti)
        for k in range(len(punti)):
            sc.append({"tipo": "punto", "indice": k, "da": round(inizio + k * w, 3), "a": round(inizio + (k + 1) * w - 0.15, 3)})
    if piano.get("logo"):
        sc.append({"tipo": "logo", "da": 0.0, "a": fine_corpo})
    testi = piano.get("testi") or []
    if piano.get("libero") and testi:                 # 23/12: le frasi si dividono il video in parti uguali (la durata si sa solo qui)
        w = (fine_corpo - 0.4) / len(testi)
        testi = [{**t, "da": round(0.4 + k * w, 3), "a": round(0.4 + (k + 1) * w - 0.15, 3)} for k, t in enumerate(testi)]
    for k, t in enumerate(testi):
        if t["da"] < T:
            sc.append({"tipo": "testo", "indice": k, "da": t["da"], "a": min(t["a"], T)})
    if piano.get("sottotitoli") and piano.get("voce") and durata_voce:
        for d in didascalie([(VOCE_RITARDO, VOCE_RITARDO + durata_voce, piano["voce"]["testo"])],
                            max_car=CAR_RIGA.get(piano["formati"][0], 30)):
            if d["da"] < fine_corpo:
                sc.append({"tipo": "sottotitolo", "testo": d["testo"], "da": d["da"], "a": min(d["a"], T)})
    return {"durata": T, "transizione": X, "scene": scene, "scritte": sc}


VOCE_RITARDO = 0.5
CAR_RIGA = {"9:16": 26, "16:9": 42, "1:1": 30}


def didascalie(pezzi: list, max_car: int = 28, max_righe: int = 2, minimo_s: float = 0.7) -> list[dict]:
    """Sottotitoli da pezzi di parlato [(da, a, testo)]: blocchi di al massimo max_righe righe da max_car caratteri,
    tempi proporzionali alle lettere dentro ogni pezzo. Deterministico."""
    out = []
    for da, a, testo in pezzi:
        parole = pulisci_testo(testo, 4000).split()
        if not parole or a <= da:
            continue
        blocchi, righe, riga = [], [], ""
        for w in parole:
            prova = (riga + " " + w).strip()
            if len(prova) <= max_car or not riga:
                riga = prova
            else:
                righe.append(riga)
                riga = w
                if len(righe) == max_righe:
                    blocchi.append("\n".join(righe))
                    righe = []
            # fine frase: chiude il blocco (si legge meglio)
            if re.search(r"[.!?]$", w) and (riga or righe):
                if riga:
                    righe.append(riga)
                    riga = ""
                blocchi.append("\n".join(righe))
                righe = []
        if riga:
            righe.append(riga)
        if righe:
            blocchi.append("\n".join(righe))
        blocchi = [b for b in blocchi if b.strip()]
        tot = sum(len(b) for b in blocchi) or 1
        t = float(da)
        for b in blocchi:
            d = max(minimo_s, (a - da) * len(b) / tot)
            fine = min(float(a), t + d) if b is not blocchi[-1] else float(a)
            if fine - t < 0.2:
                fine = t + 0.2
            out.append({"da": round(t, 3), "a": round(fine, 3), "testo": b})
            t = fine
    return out


def segmenti_parlato(silenzi: list, inizio: float, fine: float, margine: float = 0.15, min_s: float = 0.4) -> list:
    """Pezzi da tenere tra inizio e fine togliendo i silenzi [(s, e)] (con un margine per non tagliare le parole)."""
    tenere, t = [], inizio
    for s, e in sorted(silenzi):
        e = fine if e is None else e
        s2, e2 = s + margine, e - margine
        if e2 <= s2 or e2 <= inizio or s2 >= fine:
            continue
        s2, e2 = max(s2, inizio), min(e2, fine)
        if s2 - t >= min_s:
            tenere.append((round(t, 3), round(s2, 3)))
        t = max(t, e2)
    if fine - t >= min_s:
        tenere.append((round(t, 3), round(fine, 3)))
    return tenere


def pezzi_parlato(silenzi: list, durata: float, max_s: float = 20.0, min_s: float = 0.4) -> list:
    """Pezzi con parlato in un audio di `durata` secondi (complemento dei silenzi), al massimo max_s l'uno."""
    out = []
    for a, b in segmenti_parlato(silenzi, 0.0, durata, margine=0.0, min_s=min_s):
        while b - a > max_s:
            out.append((a, a + max_s))
            a += max_s
        if b - a >= min_s:
            out.append((a, b))
    return out


def segmenti_clip(piano: dict, info: dict, silenzi: dict | None = None, durata_max: float = 90.0) -> list[dict]:
    """Pezzi di video da montare in ordine: {"clip", "da", "a", "velocita", "ruota", "muto", "durata"} (durata = dopo
    la velocità). info = {id: {"durata", "audio"}}; silenzi = {id: [(s, e)]} solo se si tolgono i silenzi."""
    out, tot = [], 0.0
    lim = float(piano.get("durata") or durata_max)
    X = TRANSIZIONE_S if piano.get("transizione") == "dissolvenza" else 0.0
    for c in piano.get("clip") or []:
        inf = info.get(c["id"]) or {}
        dur = float(inf.get("durata") or 0)
        if dur <= 0:
            raise VideoErrore("un video non si legge: ricaricalo")
        a = min(float(c.get("inizio") or 0), max(0.0, dur - 0.5))
        b = min(float(c["fine"]) if c.get("fine") is not None else dur, dur)
        if b - a < 0.5:
            continue
        pezzi = [(a, b)]
        if piano.get("togli_silenzi") and silenzi is not None and inf.get("audio"):
            pezzi = segmenti_parlato(silenzi.get(c["id"]) or [], a, b) or [(a, b)]
        for x, y in pezzi:
            v = float(c.get("velocita") or 1.0)
            d = (y - x) / v
            resto = lim - (tot - X * len(out))
            if resto < 0.5:
                return out
            if d > resto:
                y = x + resto * v
                d = resto
            out.append({"clip": c["id"], "da": round(x, 3), "a": round(y, 3), "velocita": v, "ruota": c.get("ruota") or 0,
                        "muto": bool(c.get("muto") or not inf.get("audio")), "durata": round(d, 3)})
            tot += d
    if X and len(out) > 1 and min(s["durata"] for s in out) <= X + 0.1:
        X = 0.0                                     # pezzi troppo corti per la dissolvenza
    return out


def durata_segmenti(segmenti: list, transizione: float) -> float:
    if not segmenti:
        return 0.0
    return round(sum(s["durata"] for s in segmenti) - transizione * (len(segmenti) - 1), 3)


# ================================================================== grafica (Pillow)
def _font(peso: str, size: int):
    from ..marketing.reel import F
    return F(peso, max(8, int(size)))


def _misura(d, testo: str, font) -> tuple[int, int]:
    x0, y0, x1, y1 = d.textbbox((0, 0), testo, font=font)
    return x1 - x0, y1 - y0


def _riquadro(righe: list, larghezza_max: int, sfondo=(10, 10, 12, 190), pad: int = 24, raggio: int = 22,
              allinea: str = "centro", contorno: int = 0):
    """Immagine RGBA con le righe [(testo, peso, dimensione, colore)] dentro un riquadro arrotondato; i testi troppo
    larghi si rimpiccioliscono fino a stare in larghezza_max."""
    from PIL import Image, ImageDraw
    prova = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    pronte = []
    for testo, peso, size, colore in righe:
        size = int(size)
        f = _font(peso, size)
        while size > 12 and _misura(prova, testo, f)[0] > larghezza_max - 2 * pad:
            size = int(size * 0.92)
            f = _font(peso, size)
        x0, y0, x1, y1 = prova.textbbox((0, 0), testo, font=f)
        pronte.append((testo, f, colore, x1 - x0, size, x0, y0))
    sp = int(max(r[4] for r in pronte) * 0.22) if pronte else 0
    larg = max(r[3] for r in pronte) + 2 * pad
    alt = sum(int(r[4] * 1.12) for r in pronte) + sp * (len(pronte) - 1) + 2 * pad
    im = Image.new("RGBA", (max(2, larg), max(2, alt)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if sfondo is not None:
        d.rounded_rectangle([0, 0, larg - 1, alt - 1], radius=raggio, fill=sfondo)
    y = pad
    for testo, f, colore, w, size, x0, y0 in pronte:
        x = pad if allinea == "sinistra" else (larg - w) // 2
        d.text((x - x0, y + (int(size * 1.12) - size) // 2 - y0 + int(size * 0.06)), testo, font=f, fill=colore,
               stroke_width=contorno, stroke_fill=(0, 0, 0, 255) if contorno else None)
        y += int(size * 1.12) + sp
    return im


def unita(w: int, h: int) -> float:
    return min(w, h) / 1080.0


def posizione(tipo: str, formato: str, w: int, h: int, bw: int, bh: int, dove: str | None = None) -> tuple[int, int]:
    """Dove va una scritta (angolo in alto a sinistra), dentro la zona sicura dei social (né sotto i tasti di
    Instagram/TikTok in basso, né sotto il nome in alto)."""
    centro = (w - bw) // 2
    m = int(min(w, h) * 0.04)
    if formato == "16:9":
        pos = {"logo": (m, m), "titolo": (m, int(h * 0.07) + int(h * 0.09)), "prezzo": (w - bw - m, int(h * 0.74) - bh),
               "punto": (m, int(h * 0.74) - bh), "sottotitolo": (centro, int(h * 0.93) - bh)}
    else:
        v = formato == "9:16"
        pos = {"logo": (m, int(h * (0.03 if v else 0.04))), "titolo": (centro, int(h * (0.10 if v else 0.16))),
               "prezzo": (centro, int(h * (0.52 if v else 0.42))),
               "punto": (centro, int(h * (0.66 if v else 0.70))),
               "sottotitolo": (centro, int(h * (0.82 if v else 0.93)) - bh)}
    if tipo == "testo":
        y = {"alto": 0.20, "centro": 0.45, "basso": 0.66}.get(dove or "alto", 0.20)
        return centro, int(h * y - bh / 2)
    x, y = pos.get(tipo, (centro, (h - bh) // 2))
    return max(0, min(x, w - bw)), max(0, min(y, h - bh))


def grafica(scritta: dict, piano: dict, formato: str, w: int, h: int, logo=None):
    """(Immagine RGBA, x, y) di una scritta della linea del tempo."""
    u = unita(w, h)
    col = colore_rgb(piano.get("colore") or COLORE)
    largo = int(w * (0.90 if formato != "16:9" else 0.55))
    t = scritta["tipo"]
    if t == "titolo":
        righe = []
        if piano.get("titolo"):
            righe.append((piano["titolo"], "xb", 92 * u, (255, 255, 255, 255)))
        if piano.get("sottotitolo"):
            righe.append((piano["sottotitolo"], "sb", 50 * u, (235, 235, 235, 255)))
        im = _riquadro(righe, largo if formato != "16:9" else int(w * 0.6), pad=int(28 * u), raggio=int(26 * u),
                       allinea="sinistra" if formato == "16:9" else "centro")
    elif t == "prezzo":
        size = (170 if piano.get("prezzo_grande") else 118) * u
        testo = (0, 0, 0, 255) if sum(col) > 380 else (255, 255, 255, 255)
        im = _riquadro([(piano["prezzo"], "xb", size, testo)], int(w * (0.86 if formato != "16:9" else 0.45)),
                       sfondo=col + (245,), pad=int(26 * u), raggio=int(30 * u))
    elif t == "punto":
        testo = piano["punti"][scritta["indice"]]
        im = _riquadro([("✓ " + testo if _ha_glifo("✓") else "• " + testo, "b", 58 * u, (255, 255, 255, 255))],
                       largo, pad=int(22 * u), raggio=int(22 * u))
    elif t == "logo":
        if logo is not None:
            from PIL import Image
            lg = logo.convert("RGBA")
            lato = int(min(w, h) * 0.08)
            lg.thumbnail((int(lato * 2.4), lato), Image.LANCZOS)
            im = Image.new("RGBA", (lg.width + int(24 * u), lg.height + int(24 * u)), (255, 255, 255, 215))
            im.alpha_composite(lg, (int(12 * u), int(12 * u)))
        else:
            nome = (piano.get("chiusura") or {}).get("titolo") or "Il tuo salone"
            im = _riquadro([(nome, "b", 40 * u, (255, 255, 255, 255))], int(w * 0.5), sfondo=(0, 0, 0, 150),
                           pad=int(16 * u), raggio=int(16 * u))
    elif t == "testo":
        x = piano["testi"][scritta["indice"]]
        im = _riquadro([(x["testo"], "xb", (96 if x.get("grande") else 64) * u, (255, 255, 255, 255))], int(w * 0.9),
                       pad=int(24 * u), raggio=int(24 * u))
        px, py = posizione("testo", formato, w, h, im.width, im.height, x.get("posizione"))
        return im, px, py
    elif t == "sottotitolo":
        righe = [(r, "xb", 62 * u if formato != "16:9" else 54 * u, (255, 255, 255, 255)) for r in scritta["testo"].split("\n")]
        im = _riquadro(righe, int(w * 0.92), sfondo=(0, 0, 0, 165), pad=int(16 * u), raggio=int(16 * u), contorno=max(1, int(3 * u)))
    else:
        raise ValueError(f"scritta sconosciuta {t}")
    x, y = posizione(t, formato, w, h, im.width, im.height)
    return im, x, y


_GLIFI: dict = {}


def _ha_glifo(c: str) -> bool:
    if c not in _GLIFI:
        try:
            from PIL import Image, ImageDraw
            f = _font("b", 40)
            im = Image.new("L", (60, 60))
            ImageDraw.Draw(im).text((5, 5), c, font=f, fill=255)
            _GLIFI[c] = bool(im.getbbox()) and f.getmask(c).getbbox() != f.getmask("￿").getbbox()
        except Exception:
            _GLIFI[c] = False
    return _GLIFI[c]


def quadro_chiusura(piano: dict, w: int, h: int, logo=None):
    """Ultima scena: nome del salone, telefono grande, indirizzo, invito (immagine RGB intera)."""
    from PIL import Image, ImageDraw
    u = unita(w, h)
    col = colore_rgb(piano.get("colore") or COLORE)
    im = Image.new("RGB", (w, h), (17, 19, 23))
    d = ImageDraw.Draw(im)
    for y in range(h):                           # sfumatura leggera dall'alto
        k = y / max(1, h - 1)
        d.line([(0, y), (w, y)], fill=(int(17 + 18 * (1 - k)), int(19 + 20 * (1 - k)), int(23 + 30 * (1 - k))))
    ch = piano.get("chiusura") or {}
    blocchi = []
    if logo is not None:
        lg = logo.convert("RGBA")
        lg.thumbnail((int(w * 0.6), int(h * 0.22)), Image.LANCZOS)
        blocchi.append(("img", lg))
    righe = []
    if ch.get("titolo"):
        righe.append((ch["titolo"], "xb", 96 * u, (255, 255, 255, 255)))
    if ch.get("telefono"):
        righe.append((ch["telefono"], "xb", 110 * u, col + (255,)))
    if ch.get("indirizzo"):
        righe.append((ch["indirizzo"], "m", 46 * u, (220, 220, 220, 255)))
    if ch.get("testo"):
        righe.append((ch["testo"], "sb", 58 * u, (255, 255, 255, 255)))
    if righe:
        blocchi.append(("txt", _riquadro(righe, int(w * 0.92), sfondo=None, pad=int(10 * u))))
    tot = sum(b[1].height for b in blocchi) + int(40 * u) * max(0, len(blocchi) - 1)
    y = (h - tot) // 2
    for _k, b in blocchi:
        im.paste(b, ((w - b.width) // 2, y), b)
        y += b.height + int(40 * u)
    d.rectangle([0, h - int(14 * u), w, h], fill=col)
    return im


def prepara_foto(raw: bytes, w: int, h: int, scala: float = 1.6, intera: bool = False):
    """Foto pronta per il movimento lento: proporzioni del video, scala volte più grande (meno scatti nello zoom).
    Se la foto ha proporzioni molto diverse (auto in orizzontale in un video verticale), tutta l'auto al centro su
    uno sfondo sfocato della stessa foto. JPEG; ValueError se non è un'immagine."""
    from PIL import Image, ImageFilter, ImageOps
    from .gestionale import apri_immagine
    try:
        im = apri_immagine(raw, int(max(w, h) * scala))
        im = ImageOps.exif_transpose(im)
        im = im.convert("RGB")
    except Exception as e:
        raise ValueError(f"foto non leggibile ({type(e).__name__})")
    W, H = int(w * scala) // 2 * 2, int(h * scala) // 2 * 2
    ri, ro = im.width / im.height, W / H
    if abs(math.log(ri / ro)) < math.log(1.3) and not intera:
        out = ImageOps.fit(im, (W, H), Image.LANCZOS)
    else:
        sf = ImageOps.fit(im, (max(2, W // 10), max(2, H // 10)), Image.BILINEAR).filter(ImageFilter.GaussianBlur(3))
        out = sf.resize((W, H), Image.BILINEAR)
        out = Image.blend(out, Image.new("RGB", (W, H), (0, 0, 0)), 0.35)
        fg = im.copy()
        k = 0.88 if intera else 1.0                 # locandine fatte da noi: tutte dentro, anche con lo zoom (le scritte non si tagliano)
        fg.thumbnail((int(W * k), int(H * min(0.92, k))), Image.LANCZOS)
        out.paste(fg, ((W - fg.width) // 2, int((H - fg.height) * 0.45)))
    buf = io.BytesIO()
    out.save(buf, "JPEG", quality=90)
    return buf.getvalue()


def apri_logo(raw: bytes | None):
    if not raw:
        return None
    try:
        from .gestionale import apri_immagine
        im = apri_immagine(raw, 1200)
        im.load()
        return im.convert("RGBA")
    except Exception:
        return None


# ================================================================== comandi ffmpeg (liste di argomenti)
def ffmpeg_exe() -> str:
    """imageio-ffmpeg (requirements.txt) porta il binario; altrimenti ffmpeg del sistema."""
    try:
        import imageio_ffmpeg
        p = imageio_ffmpeg.get_ffmpeg_exe()
        if p and os.path.exists(p):
            return p
    except Exception:
        pass
    p = shutil.which("ffmpeg")
    if not p:
        raise VideoErrore("ffmpeg non disponibile sul server")
    return p


def _ingresso_media(path: str, demuxer: str | None, extra: list | None = None) -> list:
    """Argomenti per un file caricato: formato imposto (niente playlist o indirizzi nascosti nel file), solo file locali."""
    if not os.path.isabs(path) or path.startswith("-"):
        raise VideoErrore("percorso non valido")
    if demuxer is not None and demuxer not in DEMUXER_OK:
        raise VideoErrore("formato non ammesso")
    out = list(extra or []) + ["-protocol_whitelist", "file"]
    if demuxer:
        out += ["-f", demuxer]
    return out + ["-i", path]


def _ingresso_immagine(path: str, durata: float | None = None) -> list:
    if not os.path.isabs(path) or path.startswith("-"):
        raise VideoErrore("percorso non valido")
    if durata is None:
        return ["-protocol_whitelist", "file", "-i", path]
    return ["-protocol_whitelist", "file", "-loop", "1", "-framerate", str(FPS), "-t", f"{durata:.3f}", "-i", path]


def _uscita(path: str, durata: float, preset: str, crf: int, threads: int, audio: bool = True) -> list:
    out = ["-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p", "-r", str(FPS),
           "-threads", str(threads)]
    if audio:
        out += ["-c:a", "aac", "-b:a", "160k", "-ar", "48000"]
    return out + ["-movflags", "+faststart", "-t", f"{durata:.3f}", path]


def _base(threads: int) -> list:
    return [ffmpeg_exe(), "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-filter_complex_threads", str(threads)]


def zoompan(moto: int, frames: int, w: int, h: int) -> str:
    """Movimento lento (Ken Burns): 0 avvicina, 1 allontana, 2 scorre a destra, 3 scorre a sinistra."""
    n = max(frames - 1, 1)
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if moto == 0:
        z, x, y = f"1+0.10*on/{n}", cx, cy
    elif moto == 1:
        z, x, y = f"1.10-0.10*on/{n}", cx, cy
    elif moto == 2:
        z, x, y = "1.08", f"(iw-iw/zoom)*on/{n}", cy
    else:
        z, x, y = "1.08", f"(iw-iw/zoom)*(1-on/{n})", cy
    return f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps={FPS}"


def _catena_xfade(etichette: list, durate: list, X: float, uscita: str) -> list:
    """Dissolvenze tra le scene (o concat se X = 0). Ritorna i pezzi del grafo."""
    if len(etichette) == 1:
        return [f"[{etichette[0]}]null[{uscita}]"]
    if X <= 0:
        return ["".join(f"[{e}]" for e in etichette) + f"concat=n={len(etichette)}:v=1:a=0[{uscita}]"]
    parti, prima, off = [], etichette[0], 0.0
    for k in range(1, len(etichette)):
        off += durate[k - 1] - X
        dopo = uscita if k == len(etichette) - 1 else f"x{k}"
        parti.append(f"[{prima}][{etichette[k]}]xfade=transition=fade:duration={X:.3f}:offset={off:.3f}[{dopo}]")
        prima = dopo
    return parti


def _scritte_grafo(scritte_file: list, primo_ingresso: int, base: str, uscita: str) -> list:
    """Sovrappone le scritte (PNG) nei loro secondi: [(path, x, y, da, a, dissolvi)], ingressi da primo_ingresso."""
    parti, cur = [], base
    for k, (_p, x, y, da, a, dissolvi) in enumerate(scritte_file):
        i = primo_ingresso + k
        d = max(0.1, a - da)
        f = f"[{i}:v]format=rgba"
        if dissolvi and d > 0.8:
            f += f",fade=t=in:st=0:d=0.3:alpha=1,fade=t=out:st={d - 0.3:.3f}:d=0.3:alpha=1"
        f += f",setpts=PTS-STARTPTS+{da:.3f}/TB[s{k}]"
        parti.append(f)
        dopo = uscita if k == len(scritte_file) - 1 else f"o{k}"
        parti.append(f"[{cur}][s{k}]overlay={x}:{y}:eof_action=pass:format=auto[{dopo}]")
        cur = dopo
    if not scritte_file:
        parti.append(f"[{base}]null[{uscita}]")
    return parti


def _audio_grafo(T: float, base_audio: str | None, voce_i: int | None, musica_i: int | None, volume_musica: float,
                 normalizza: bool) -> list:
    parti, mix = [], []
    if base_audio:
        parti.append(f"[{base_audio}]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[ab]")
        mix.append("ab")
    if voce_i is not None:
        ms = int(VOCE_RITARDO * 1000)
        parti.append(f"[{voce_i}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,adelay={ms}|{ms}[av]")
        mix.append("av")
    if musica_i is not None:
        fo = max(0.0, T - 1.5)
        parti.append(f"[{musica_i}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,atrim=0:{T:.3f},"
                     f"volume={volume_musica:.3f},afade=t=in:d=0.6,afade=t=out:st={fo:.3f}:d=1.5[am]")
        mix.append("am")
    if not mix:
        return [f"anullsrc=r=48000:cl=stereo,atrim=0:{T:.3f}[aout]"]
    if len(mix) == 1:
        cat = f"[{mix[0]}]anull"
    else:
        cat = "".join(f"[{m}]" for m in mix) + f"amix=inputs={len(mix)}:duration=longest:normalize=0"
    if normalizza:
        cat += ",loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000"
    parti.append(cat + f",apad,atrim=0:{T:.3f}[aout]")
    return parti


def comando_auto(foto: list, chiusura: str, linea: dict, scritte_file: list, w: int, h: int, uscita: str,
                 voce: str | None = None, musica: tuple | None = None, volume_musica: float = 0.2,
                 normalizza: bool = True, preset: str = "veryfast", crf: int = 21, threads: int = 2) -> list:
    """Un solo passaggio: foto con movimento lento + chiusura + dissolvenze + scritte + voce + musica.
    foto = percorsi JPEG già preparati (prepara_foto) nell'ordine delle scene; musica = (percorso, demuxer)."""
    cmd = _base(threads)
    scene = linea["scene"]
    for s in scene:
        cmd += _ingresso_immagine(foto[s["indice"]] if s["tipo"] == "foto" else chiusura)
    n = len(scene)
    for p, *_r in scritte_file:
        cmd += _ingresso_immagine(p, max(0.1, _r[3] - _r[2]))
    k = n + len(scritte_file)
    voce_i = musica_i = None
    if voce:
        cmd += _ingresso_media(voce, "mp3")
        voce_i, k = k, k + 1
    if musica:
        cmd += _ingresso_media(musica[0], musica[1], ["-stream_loop", "-1"])
        musica_i = k
    g, et, du = [], [], []
    for i, s in enumerate(scene):
        fr = max(2, int(round(s["durata"] * FPS)))
        mz = zoompan(s["moto"], fr, w, h) if s["tipo"] == "foto" else f"zoompan=z='1':d={fr}:s={w}x{h}:fps={FPS}"
        g.append(f"[{i}:v]{mz},setsar=1,format=yuv420p[c{i}]")
        et.append(f"c{i}")
        du.append(fr / FPS)
    g += _catena_xfade(et, du, linea["transizione"], "scene")
    g += _scritte_grafo(scritte_file, n, "scene", "vfin")
    g += _audio_grafo(linea["durata"], None, voce_i, musica_i, volume_musica, normalizza)
    return cmd + ["-filter_complex", ";".join(g), "-map", "[vfin]", "-map", "[aout]"] + \
        _uscita(uscita, linea["durata"], preset, crf, threads)


def _ruota(r: int) -> str:
    return {90: "transpose=1,", 180: "hflip,vflip,", 270: "transpose=2,"}.get(int(r or 0), "")


def _adatta(modo: str, w: int, h: int, k: int, sw: int | None = None, sh: int | None = None) -> tuple[str, list]:
    """Filtro per portare il video al formato: ritaglia (riempie) o sfondo sfocato. Se le proporzioni sono già quasi
    giuste si ritaglia comunque (niente bande)."""
    riempi = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"
    if sw and sh and abs(math.log((sw / sh) / (w / h))) < math.log(1.12):
        modo = "ritaglia"
    if modo != "sfocato":
        return riempi, []
    piccolo_w, piccolo_h = max(2, w // 8 // 2 * 2), max(2, h // 8 // 2 * 2)
    return (f"split=2[bg{k}][fg{k}];[bg{k}]scale={piccolo_w}:{piccolo_h}:force_original_aspect_ratio=increase,"
            f"crop={piccolo_w}:{piccolo_h},boxblur=6:2,scale={w}:{h},eq=brightness=-0.10[bb{k}];"
            f"[fg{k}]scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2[ff{k}];"
            f"[bb{k}][ff{k}]overlay=(W-w)/2:(H-h)/2"), [f"bg{k}", f"fg{k}"]


def comando_taglio(segmenti: list, file_clip: dict, info: dict, piano: dict, w: int, h: int, uscita: str,
                   preset: str = "veryfast", crf: int = 18, threads: int = 2) -> tuple[list, float]:
    """Primo passaggio del montaggio: ogni pezzo è un ingresso a sé (-ss/-t: si legge solo quel pezzo), ruotato,
    velocizzato, portato al formato; poi uniti (taglio netto o dissolvenza). Audio sempre presente (silenzio se il
    video è muto). file_clip = {id: (percorso, demuxer)}. Ritorna (comando, durata)."""
    if not segmenti:
        raise VideoErrore("niente da montare: i tagli hanno tolto tutto il video")
    X = TRANSIZIONE_S if piano.get("transizione") == "dissolvenza" and len(segmenti) > 1 and \
        min(s["durata"] for s in segmenti) > TRANSIZIONE_S + 0.1 else 0.0
    cmd = _base(threads)
    for s in segmenti:
        path, dem = file_clip[s["clip"]]
        cmd += _ingresso_media(path, dem, ["-ss", f"{s['da']:.3f}", "-t", f"{s['a'] - s['da']:.3f}"])
    g, ve, au = [], [], []
    for k, s in enumerate(segmenti):
        v, D = s["velocita"], s["durata"]
        inf = info.get(s["clip"]) or {}
        sw, sh = inf.get("larghezza"), inf.get("altezza")
        if s["ruota"] in (90, 270) and sw and sh:
            sw, sh = sh, sw
        fit, _ = _adatta(piano.get("adatta") or "sfocato", w, h, k, sw, sh)
        vel = f"setpts=PTS/{v:.4f}," if abs(v - 1) > 1e-6 else ""
        g.append(f"[{k}:v]setpts=PTS-STARTPTS,{_ruota(s['ruota'])}{vel}{fit},fps={FPS},setsar=1,format=yuv420p,"
                 f"tpad=stop_mode=clone:stop_duration=1,trim=duration={D:.3f},setpts=PTS-STARTPTS[v{k}]")
        if s["muto"]:
            g.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{D:.3f}[a{k}]")
        else:
            tempo = f"atempo={v:.4f}," if abs(v - 1) > 1e-6 else ""
            g.append(f"[{k}:a]asetpts=PTS-STARTPTS,{tempo}aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                     f"apad,atrim=0:{D:.3f},asetpts=PTS-STARTPTS[a{k}]")
        ve.append(f"v{k}")
        au.append(f"a{k}")
    n = len(segmenti)
    if X > 0:
        g += _catena_xfade(ve, [s["durata"] for s in segmenti], X, "vout")
        prima = au[0]
        for k in range(1, n):
            dopo = "aout" if k == n - 1 else f"ax{k}"
            g.append(f"[{prima}][{au[k]}]acrossfade=d={X:.3f}[{dopo}]")
            prima = dopo
    elif n == 1:
        g += [f"[v0]null[vout]", f"[a0]anull[aout]"]
    else:
        g.append("".join(f"[v{k}][a{k}]" for k in range(n)) + f"concat=n={n}:v=1:a=1[vout][aout]")
    T = durata_segmenti(segmenti, X)
    return cmd + ["-filter_complex", ";".join(g), "-map", "[vout]", "-map", "[aout]"] + \
        _uscita(uscita, T, preset, crf, threads), T


def comando_finitura(base: str, T: float, scritte_file: list, uscita: str, musica: tuple | None = None,
                     volume_musica: float = 0.15, normalizza: bool = True, voce: str | None = None,
                     preset: str = "veryfast", crf: int = 21, threads: int = 2) -> list:
    """Secondo passaggio: scritte, sottotitoli, logo, musica e volume sul video montato (base, con audio)."""
    cmd = _base(threads) + _ingresso_media(base, "mov")
    for p, *_r in scritte_file:
        cmd += _ingresso_immagine(p, max(0.1, _r[3] - _r[2]))
    k = 1 + len(scritte_file)
    voce_i = musica_i = None
    if voce:
        cmd += _ingresso_media(voce, "mp3")
        voce_i, k = k, k + 1
    if musica:
        cmd += _ingresso_media(musica[0], musica[1], ["-stream_loop", "-1"])
        musica_i = k
    g = _scritte_grafo(scritte_file, 1, "0:v", "vfin")
    g += _audio_grafo(T, "0:a", voce_i, musica_i, volume_musica, normalizza)
    return cmd + ["-filter_complex", ";".join(g), "-map", "[vfin]", "-map", "[aout]"] + _uscita(uscita, T, preset, crf, threads)


def comando_info(path: str, demuxer: str | None = None) -> list:
    return [ffmpeg_exe(), "-hide_banner", "-nostdin"] + _ingresso_media(path, demuxer)


def comando_silenzi(path: str, demuxer: str | None, soglia_db: int = -35, minimo_s: float = 0.6) -> list:
    return [ffmpeg_exe(), "-hide_banner", "-nostdin", "-nostats", "-vn"] + _ingresso_media(path, demuxer) + \
        ["-af", f"silencedetect=n={soglia_db}dB:d={minimo_s}", "-f", "null", "-"]


def comando_audio_wav(path: str, demuxer: str | None, uscita: str) -> list:
    return [ffmpeg_exe(), "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-vn"] + \
        _ingresso_media(path, demuxer) + ["-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", "-f", "wav", uscita]


def comando_anteprima(path: str, secondo: float, uscita: str, lato: int = 480) -> list:
    return [ffmpeg_exe(), "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-ss", f"{secondo:.2f}"] + \
        _ingresso_media(path, "mov") + ["-frames:v", "1", "-vf", f"scale={lato}:-2", "-q:v", "4", "-f", "image2", uscita]


# ================================================================== lettura delle informazioni (senza ffprobe)
def leggi_info(testo: str) -> dict:
    """Durata, dimensioni (già ruotate come le mostra il telefono), rotazione e audio dall'uscita di `ffmpeg -i`."""
    out = {"durata": None, "larghezza": None, "altezza": None, "rotazione": 0, "audio": False, "video": False}
    m = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", testo)
    if m:
        out["durata"] = round(int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)), 3)
    for riga in testo.splitlines():
        if re.search(r"Stream #\d+:\d+.*: Video:", riga) and not out["video"] and "attached pic" not in riga:
            mm = re.search(r", (\d{2,5})x(\d{2,5})[ ,\[]", riga + " ")
            if mm:
                out["larghezza"], out["altezza"] = int(mm.group(1)), int(mm.group(2))
                out["video"] = True
        if re.search(r"Stream #\d+:\d+.*: Audio:", riga):
            out["audio"] = True
    m = re.search(r"rotation of (-?\d+(?:\.\d+)?) degrees", testo) or re.search(r"\brotate\s*:\s*(-?\d+)", testo)
    if m:
        out["rotazione"] = int(round(float(m.group(1)))) % 360
    if out["rotazione"] in (90, 270) and out["larghezza"]:
        out["larghezza"], out["altezza"] = out["altezza"], out["larghezza"]
    return out


def leggi_silenzi(testo: str, durata: float | None = None) -> list:
    """[(inizio, fine)] dei silenzi dall'uscita di silencedetect (un silenzio fino in fondo finisce alla durata)."""
    out, ini = [], None
    for m in re.finditer(r"silence_(start|end): (-?\d+(?:\.\d+)?)", testo):
        v = max(0.0, float(m.group(2)))
        if m.group(1) == "start":
            ini = v
        elif ini is not None:
            out.append((round(ini, 3), round(v, 3)))
            ini = None
    if ini is not None:
        out.append((round(ini, 3), round(durata if durata is not None else ini, 3)))
    return out


# ================================================================== esecuzione
def esegui(cmd: list, timeout: float, annullato=None, cartella: str | None = None) -> str:
    """Esegue ffmpeg (lista di argomenti, mai shell) con tempo massimo e annullamento; ritorna lo stderr.
    VideoErrore se fallisce, se il tempo scade o se il lavoro viene annullato."""
    if not isinstance(cmd, list) or not cmd or not all(isinstance(x, str) for x in cmd):
        raise VideoErrore("comando non valido")
    fd, err_path = tempfile.mkstemp(prefix="ff_", suffix=".log", dir=cartella)
    try:
        with os.fdopen(fd, "w+b") as err:
            p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=err, shell=False,
                                 cwd=cartella or None)
            fine = time.monotonic() + timeout
            ultimo_controllo = 0.0
            while True:
                try:
                    rc = p.wait(timeout=0.5)
                    break
                except subprocess.TimeoutExpired:
                    pass
                adesso = time.monotonic()
                if adesso > fine:
                    p.kill()
                    p.wait()
                    raise VideoErrore("il montaggio ci ha messo troppo: prova un video più corto")
                if annullato is not None and adesso - ultimo_controllo > 2:
                    ultimo_controllo = adesso
                    try:
                        stop = annullato()
                    except Exception:
                        stop = False
                    if stop:
                        p.kill()
                        p.wait()
                        raise VideoErrore("annullato")
            err.seek(0)
            testo = err.read()[-200_000:].decode("utf-8", "replace")
    finally:
        try:
            os.remove(err_path)
        except OSError:
            pass
    if rc != 0 and not _solo_info(cmd):
        raise VideoErrore("ffmpeg: " + (testo.strip().splitlines() or ["errore"])[-1][:300])
    return testo


def _solo_info(cmd: list) -> bool:
    """`ffmpeg -i file` senza uscita finisce sempre con codice 1: per la lettura delle informazioni va bene."""
    return cmd[-2] == "-i"


# ================================================================== audio: pezzi wav per la trascrizione
def taglia_wav(wav: bytes, da: float, a: float) -> bytes:
    with wave.open(io.BytesIO(wav)) as r:
        sr, ch, sw = r.getframerate(), r.getnchannels(), r.getsampwidth()
        r.setpos(min(r.getnframes(), int(da * sr)))
        frames = r.readframes(max(0, int((a - da) * sr)))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(ch)
        w.setsampwidth(sw)
        w.setframerate(sr)
        w.writeframes(frames)
    return buf.getvalue()


# ================================================================== rendering completo
class Rendering:
    """Tutto il rendering di un piano in una cartella temporanea. Nessun accesso al database: i dati arrivano già
    letti (foto, file dei video, voce, musica, logo) e le funzioni esterne (trascrivi) sono passate da fuori."""

    def __init__(self, cartella: str, lato_corto: int = 1080, timeout: float = 900.0, annullato=None,
                 preset: str = "veryfast", threads: int = 2, scala_foto: float = 1.6):
        self.c, self.lato, self.annullato = cartella, int(lato_corto), annullato
        self.fine = time.monotonic() + float(timeout)
        self.preset, self.threads, self.scala = preset, int(threads), float(scala_foto)
        self.log: list = []

    def resto(self) -> float:
        r = self.fine - time.monotonic()
        if r <= 1:
            raise VideoErrore("il montaggio ci ha messo troppo: prova un video più corto")
        return r

    def run(self, cmd: list) -> str:
        t0 = time.monotonic()
        out = esegui(cmd, self.resto(), self.annullato, self.c)
        self.log.append(round(time.monotonic() - t0, 2))
        return out

    def p(self, nome: str) -> str:
        return os.path.join(self.c, nome_file(nome))

    def info(self, path: str, demuxer: str | None) -> dict:
        return leggi_info(self.run(comando_info(path, demuxer)))

    def scritte(self, linea_scritte: list, piano: dict, formato: str, w: int, h: int, logo, prefisso: str) -> list:
        out = []
        for k, s in enumerate(linea_scritte):
            im, x, y = grafica(s, piano, formato, w, h, logo)
            path = self.p(f"{prefisso}_s{k:03d}.png")
            im.save(path, "PNG", compress_level=1)
            out.append((path, x, y, float(s["da"]), float(s["a"]), s["tipo"] != "sottotitolo"))
        return out

    def musica(self, piano: dict, T: float, file_musica: tuple | None) -> tuple | None:
        if piano.get("musica") is None:
            return None
        if piano["musica"] == "generata":
            from ..marketing.reel import musica_wav
            path = self.p("musica.wav")
            with open(path, "wb") as f:
                f.write(musica_wav(min(T + 1.0, 120.0)))
            return path, "wav"
        return file_musica

    def auto(self, piano: dict, foto: list, formato: str, uscita: str, logo=None, voce_mp3: bytes | None = None,
             file_musica: tuple | None = None, intere=()) -> dict:
        """Video dell'auto nel formato: foto (bytes, in ordine), voce già pronta (mp3) o None."""
        w, h = dimensioni(formato, self.lato)
        voce_path, dv = None, 0.0
        if voce_mp3:
            voce_path = self.p("voce.mp3")
            with open(voce_path, "wb") as f:
                f.write(voce_mp3)
            dv = float(self.info(voce_path, "mp3").get("durata") or 0)
            if dv > AUTO_MAX_S - CHIUSURA_S - 1:
                raise VideoErrore("la voce è troppo lunga per il video: accorcia il testo")
        pronte = []
        for k, raw in enumerate(foto):
            try:
                jpg = prepara_foto(raw, w, h, self.scala, k in intere)
            except ValueError:
                continue
            path = self.p(f"{formato.replace(':', 'x')}_f{k:02d}.jpg")
            with open(path, "wb") as f:
                f.write(jpg)
            pronte.append(path)
        linea = linea_auto(piano, len(pronte), dv)
        ch = self.p(f"{formato.replace(':', 'x')}_chiusura.png")
        quadro_chiusura(piano, w, h, logo).save(ch, "PNG", compress_level=1)
        sc = self.scritte(linea["scritte"], piano, formato, w, h, logo, formato.replace(":", "x"))
        mus = self.musica(piano, linea["durata"], file_musica)
        cmd = comando_auto(pronte, ch, linea, sc, w, h, uscita, voce_path, mus, piano.get("volume_musica", 0.2),
                           piano.get("normalizza_audio", True), self.preset, 21, self.threads)
        self.run(cmd)
        return {"formato": formato, "durata": linea["durata"], "larghezza": w, "altezza": h, "foto": len(pronte),
                "voce_s": round(dv, 2), "scritte": len(sc)}

    def clip(self, piano: dict, file_clip: dict, formato: str, uscita: str, logo=None, file_musica: tuple | None = None,
             trascrivi=None, durata_max: float = 90.0, info: dict | None = None, silenzi: dict | None = None) -> dict:
        """Montaggio dei video caricati: file_clip = {id: (percorso, demuxer)}. trascrivi(wav_bytes) -> testo."""
        w, h = dimensioni(formato, self.lato)
        if info is None:
            info = {i: self.info(p, d) for i, (p, d) in file_clip.items()}
        for i, inf in info.items():
            if not inf.get("video") or not inf.get("durata"):
                raise VideoErrore("un file caricato non è un video leggibile")
        if piano.get("togli_silenzi") and silenzi is None:
            silenzi = {}
            for i, (p, d) in file_clip.items():
                if info[i].get("audio"):
                    silenzi[i] = leggi_silenzi(self.run(comando_silenzi(p, d)), info[i]["durata"])
        seg = segmenti_clip(piano, info, silenzi, durata_max)
        base = self.p(f"{formato.replace(':', 'x')}_base.mp4")
        cmd, T = comando_taglio(seg, file_clip, info, piano, w, h, base, self.preset, 18, self.threads)
        self.run(cmd)
        linea = []
        if piano.get("logo") and logo is not None:
            linea.append({"tipo": "logo", "da": 0.0, "a": T})
        for k, t in enumerate(piano.get("testi") or []):
            if t["da"] < T:
                linea.append({"tipo": "testo", "indice": k, "da": t["da"], "a": min(t["a"], T)})
        sottotitoli = []
        if piano.get("sottotitoli") and trascrivi is not None:
            sottotitoli = self.sottotitoli(base, T, trascrivi, CAR_RIGA.get(formato, 30))
            linea += [{"tipo": "sottotitolo", "testo": d["testo"], "da": d["da"], "a": d["a"]} for d in sottotitoli]
        sc = self.scritte(linea, piano, formato, w, h, logo, formato.replace(":", "x"))
        mus = self.musica(piano, T, file_musica)
        self.run(comando_finitura(base, T, sc, uscita, mus, piano.get("volume_musica", 0.15),
                                  piano.get("normalizza_audio", True), None, self.preset, 21, self.threads))
        return {"formato": formato, "durata": T, "larghezza": w, "altezza": h, "pezzi": len(seg),
                "sottotitoli": len(sottotitoli), "scritte": len(sc)}

    def sottotitoli(self, base: str, T: float, trascrivi, max_car: int, max_pezzi: int = 30) -> list:
        wav_path = self.p("parlato.wav")
        self.run(comando_audio_wav(base, "mov", wav_path))
        sil = leggi_silenzi(self.run(comando_silenzi(wav_path, "wav", -38, 0.5)), T)
        with open(wav_path, "rb") as f:
            wav = f.read()
        pezzi = []
        for a, b in pezzi_parlato(sil, T)[:max_pezzi]:
            self.resto()
            try:
                testo = trascrivi(taglia_wav(wav, a, b))
            except Exception as e:
                self.log.append(f"trascrizione: {type(e).__name__}")
                continue
            if testo and testo.strip():
                pezzi.append((a, b, testo))
        return didascalie(pezzi, max_car=max_car)

    def anteprima(self, video: str, T: float) -> bytes | None:
        out = self.p("anteprima.jpg")
        try:
            self.run(comando_anteprima(video, min(1.5, max(0.0, T / 3)), out))
            with open(out, "rb") as f:
                return f.read()
        except (VideoErrore, OSError):
            return None
