"""Il disegno delle creazioni di Jarvis (23/12, modulo studio_crea): locandine, volantini, post, storie e cartelli prezzo.

Tutto quello che si LEGGE lo scrive questo file, con Pillow e i caratteri nostri (Inter): mai il modello di immagini, che
sbaglia le lettere e inventa i prezzi. Il modello, se acceso, fa solo lo sfondo (senza scritte).

Funzioni pure: una RICETTA (dizionario con testi, colori, misure) più i byte delle foto -> immagine + elenco di quello che
è stato scritto e dove (`info["scritte"]`). La ricetta si salva: per ritoccare si cambia UNA voce e si ridisegna, il resto
resta identico. L'impaginazione è a pila: i testi si misurano davvero, si rimpiccioliscono insieme finché ci stanno, la foto
prende lo spazio che resta. Un testo non viene MAI tagliato: se non ci sta nemmeno piccolo, si dice.
"""
from __future__ import annotations

import io
import math
import random
import re

# larghezza, altezza in pixel (A4 e A5 a 200 punti per pollice: si stampano bene; memoria ~12 MB per foglio)
FORMATI = {"a4": (1654, 2339), "a4_orizzontale": (2339, 1654), "a5": (1165, 1654), "post": (1080, 1350),
           "quadrato": (1080, 1080), "storia": (1080, 1920)}
TIPI = {"locandina": "a4", "volantino": "a5", "post": "post", "storia": "storia", "cartello_prezzo": "a4_orizzontale"}
TEMI = {"pulito": "#C8102E", "scuro": "#FFD60A", "offerta": "#D7141A", "natale": "#A6192E", "estate": "#F28C00",
        "officina": "#FFC400"}
COLORI = {"rosso": "#C8102E", "blu": "#0B3D91", "azzurro": "#1E88E5", "celeste": "#4FB3E8", "verde": "#1B7F3B",
          "giallo": "#FFD60A", "arancione": "#F26B0F", "arancio": "#F26B0F", "nero": "#15171A", "grigio": "#4A4F57",
          "bianco": "#FFFFFF", "viola": "#5B2A86", "rosa": "#D6336C", "oro": "#C9A227", "bordeaux": "#6D1A2D",
          "marrone": "#6B4226", "turchese": "#0E9AA7", "blu scuro": "#0A2342", "verde scuro": "#0F4D26"}
SCALA = {"prezzo": (0.5, 3.0), "titolo": (0.5, 2.2), "testo": (0.6, 1.8), "foto": (0.4, 1.6)}
PASSO = 1.35                                   # «più grande» = un terzo in più, si vede
AUTO_MAX = 6


class NonCiSta(ValueError):
    """Il testo non entra nemmeno rimpicciolito: si dice al titolare, non si taglia."""


# ------------------------------------------------------------------ colori
def colore(v, predefinito: str | None = None) -> str | None:
    """'blu', 'rosso', '#0B3D91' -> '#RRGGBB'; None se non lo conosco."""
    t = re.sub(r"\s+", " ", str(v or "")).strip().lower()
    if not t:
        return predefinito
    if re.fullmatch(r"#?[0-9a-f]{6}", t):
        return "#" + t.lstrip("#").upper()
    t = {"rossa": "rosso", "nera": "nero", "gialla": "giallo", "grigia": "grigio", "bianca": "bianco", "azzurra": "azzurro",
         "blu notte": "blu scuro", "bordò": "bordeaux", "dorato": "oro"}.get(t, t)
    return COLORI.get(t)


def rgb(c: str) -> tuple:
    c = c.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def mischia(a: tuple, b: tuple, k: float) -> tuple:
    return tuple(int(round(x + (y - x) * k)) for x, y in zip(a, b))


def _luminanza(c: tuple) -> float:
    v = [x / 255 for x in c[:3]]
    v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def contrasto(a: tuple, b: tuple) -> float:
    x, y = sorted((_luminanza(a), _luminanza(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


CHIARO, SCURO = (255, 255, 255), (20, 22, 26)


def leggibile_su(fondo: tuple) -> tuple:
    """Bianco o quasi nero: quello che si legge meglio su quel fondo."""
    return max((CHIARO, SCURO), key=lambda c: contrasto(c, fondo))


# ------------------------------------------------------------------ testi
_FONT: dict = {}


def _font(peso: str, size: int):
    from ..marketing.reel import _font as carica
    k = (peso, max(8, int(size)))
    if k not in _FONT:
        if len(_FONT) > 160:                    # ogni prova di misura apre un carattere: non si accumulano per sempre
            _FONT.clear()
        _FONT[k] = carica(*k)
    return _FONT[k]


_GLIFI: dict = {}


def _si_scrive(c: str) -> bool:
    """Il carattere esiste nel nostro font? (le faccine no: al loro posto uscirebbe un quadratino)"""
    if c not in _GLIFI:
        f = _font("b", 40)
        try:
            _GLIFI[c] = c.isspace() or bytes(f.getmask(c)) != bytes(f.getmask("\U0010fffe")) or f.getmask(c).size != f.getmask("\U0010fffe").size
        except Exception:
            _GLIFI[c] = False
    return _GLIFI[c]


_ACCENTI = (("perchè", "perché"), ("poichè", "poiché"), ("affinchè", "affinché"), ("finchè", "finché"), ("benchè", "benché"),
            ("anzichè", "anziché"), ("nonchè", "nonché"), ("purchè", "purché"), ("cosicchè", "cosicché"), ("ventitrè", "ventitré"),
            ("qual'è", "qual è"), ("un pò", "un po'"), ("pò", "po'"), ("e'", "è"), ("piu'", "più"), ("puo'", "può"), ("gia'", "già"),
            ("cosi'", "così"), ("citta'", "città"), ("qualita'", "qualità"), ("novita'", "novità"), ("disponibilita'", "disponibilità"),
            ("perche'", "perché"), ("lunedi'", "lunedì"), ("martedi'", "martedì"), ("mercoledi'", "mercoledì"),
            ("giovedi'", "giovedì"), ("venerdi'", "venerdì"))


def pulisci(v, massimo: int) -> str:
    """Una riga di testo da stampare: niente caratteri invisibili o faccine, accenti giusti, spazi a posto. Troppo lunga =
    NonCiSta (mai tagliata di nascosto)."""
    t = re.sub(r"[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufe0f]", " ", str(v if v is not None else ""))
    t = t.replace("’", "'").replace("‘", "'").replace("“", "«").replace("”", "»")
    t = "".join(c for c in t if _si_scrive(c))
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\s+([,.;:!?])(?=\s|$)", r"\1", t)
    for a, b in _ACCENTI:
        def cambia(m, b=b):
            s = m.group(0)
            return b.upper() if s.isupper() and len(s) > 2 else (b[:1].upper() + b[1:] if s[:1].isupper() else b)
        t = re.sub(r"(?i)(?<![\w'])" + re.escape(a) + r"(?!\w)", cambia, t)
    if len(t) > massimo:
        raise NonCiSta(f"«{t[:40]}…» è troppo lungo ({len(t)} caratteri, al massimo {massimo}): accorcialo")
    return t


def a_capo(testo: str, font, largo: float) -> list[str]:
    """Le righe del testo dentro `largo` pixel. Una parola più larga del foglio dà una riga più larga: chi chiama
    rimpicciolisce."""
    righe, riga = [], ""
    for p in testo.split(" "):              # solo lo spazio normale: «12.900 €» con lo spazio fisso non si spezza
        prova = f"{riga} {p}".strip()
        if riga and font.getlength(prova) > largo:
            righe.append(riga)
            riga = p
        else:
            riga = prova
    return righe + ([riga] if riga else [])


def _testo_blocco(testo: str, peso: str, size: float, largo: float) -> dict:
    size = int(size)
    testo = re.sub(r"(\d) (?=(?:km|€|CV|kW|euro|mesi|anni|%)(?!\w))", "\\1\u00a0", testo)      # «85.000 km» resta insieme
    while True:
        f = _font(peso, size)
        righe = a_capo(testo, f, largo)
        if all(f.getlength(r) <= largo for r in righe) or size <= 10:
            break
        size = int(size * 0.94)
    return {"righe": righe, "font": f, "corpo": size, "peso": peso, "passo": int(size * 1.18), "alto": int(size * 1.18) * len(righe),
            "largo": max((f.getlength(r) for r in righe), default=0)}


# ------------------------------------------------------------------ sfondi disegnati da noi
def _sfuma(w: int, h: int, sopra: tuple, sotto: tuple):
    from PIL import Image
    im = Image.new("RGB", (1, 256))
    for y in range(256):
        im.putpixel((0, y), mischia(sopra, sotto, y / 255))
    return im.resize((w, h))


def _inchiostro(sopra: tuple, sotto: tuple) -> tuple[tuple, float]:
    """(bianco o scuro, contrasto nel punto peggiore) su un fondo che sfuma."""
    return max(((c, min(contrasto(c, sopra), contrasto(c, sotto))) for c in (CHIARO, SCURO)), key=lambda x: x[1])


def _tinta_tema(tema: str, c: tuple) -> tuple[tuple, tuple]:
    """(colore in alto, colore in basso) del fondo. Con una tinta di mezzo (celeste, oro) la sfumatura si accorcia finché una
    scritta, bianca o scura, si legge bene sia in alto sia in basso."""
    sopra, sotto = _tinta(tema, c)
    for _ in range(12):
        chi, k = _inchiostro(sopra, sotto)
        if k >= 4.2:
            break
        if contrasto(chi, sopra) < contrasto(chi, sotto):
            sopra = mischia(sopra, sotto, 0.25) if sopra != sotto else mischia(sopra, SCURO if chi == CHIARO else CHIARO, 0.12)
        else:
            sotto = mischia(sotto, sopra, 0.25)
    return sopra, sotto


def _tinta(tema: str, c: tuple) -> tuple[tuple, tuple]:
    nero = (0, 0, 0)
    if tema == "pulito":
        return (250, 249, 246), (240, 239, 235)
    if tema == "scuro":
        return mischia((26, 28, 33), c, 0.06), mischia((12, 13, 16), c, 0.14)
    if tema == "officina":
        return (44, 47, 52), (24, 26, 30)
    if tema == "estate":
        return mischia(c, (255, 236, 150), 0.30), c
    if tema == "natale":
        return c, mischia(c, nero, 0.45)
    return mischia(c, CHIARO, 0.06), mischia(c, nero, 0.28)                       # offerta


def fondo(tema: str, col: str, w: int, h: int):
    """Lo sfondo del tema nel colore scelto (deterministico: stessa ricetta, stesso disegno)."""
    from PIL import Image, ImageDraw
    c = rgb(col)
    sopra, sotto = _tinta_tema(tema, c)
    im = _sfuma(w, h, sopra, sotto)
    velo = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(velo)
    u, caso = min(w, h), random.Random(7)
    if tema == "offerta":                                    # raggi leggeri dal centro in alto
        cx, cy, r = w / 2, h * 0.36, math.hypot(w, h)
        for i in range(0, 36, 2):
            a, b = math.radians(i * 10), math.radians(i * 10 + 10)
            d.polygon([(cx, cy), (cx + r * math.cos(a), cy + r * math.sin(a)), (cx + r * math.cos(b), cy + r * math.sin(b))],
                      fill=(255, 255, 255, 16))
    elif tema == "natale":
        for _ in range(130):
            x, y, r = caso.uniform(0, w), caso.uniform(0, h), caso.uniform(0.002, 0.007) * u
            d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, caso.randint(50, 130)))
        for _ in range(9):                                    # fiocchi grandi
            x, y, r = caso.uniform(0, w), caso.uniform(0, h), caso.uniform(0.025, 0.05) * u
            for k in range(3):
                a = math.pi * k / 3
                dx, dy = r * math.cos(a), r * math.sin(a)
                d.line((x - dx, y - dy, x + dx, y + dy), fill=(255, 255, 255, 70), width=max(2, int(r * 0.12)))
        n = 14                                               # filo di luci in alto
        for i in range(n + 1):
            x, y = w * i / n, u * (0.012 + 0.016 * abs(math.sin(i * math.pi / 2 + 0.6)))
            r = u * 0.009
            d.ellipse((x - r, y - r, x + r, y + r), fill=[(255, 214, 10, 235), (255, 255, 255, 235), (60, 190, 90, 235)][i % 3])
    elif tema == "estate":
        cx, cy = w * 0.88, h * 0.07
        for k, a in ((0.42, 28), (0.30, 36), (0.19, 70)):
            r = u * k
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 250, 215, a))
        for k in range(3):                                    # onde in basso
            y0 = h * (0.90 + 0.03 * k)
            onda = [(x, y0 + u * 0.012 * math.sin(x / u * 14 + k * 1.7)) for x in range(0, w + 16, 16)]
            d.polygon([(0, h)] + onda + [(w, h)], fill=(255, 255, 255, 22))
    elif tema == "scuro":
        d.polygon([(w * 0.62, 0), (w, 0), (w, h * 0.42)], fill=c + (34,))
        d.polygon([(0, h * 0.70), (0, h), (w * 0.40, h)], fill=c + (24,))
    elif tema == "officina":
        s = u * 0.028
        for y0 in (0, h - s):
            d.rectangle((0, y0, w, y0 + s), fill=c + (255,))
            x = -s
            while x < w + s:
                d.polygon([(x, y0 + s), (x + s, y0), (x + 2 * s, y0), (x + s, y0 + s)], fill=(20, 22, 26, 255))
                x += 2 * s
    im.paste(velo, (0, 0), velo)
    return im


def sfondo_bytes(tema: str, col: str, w: int, h: int) -> bytes:
    """Lo sfondo da solo, in JPEG (per i video senza foto)."""
    out = io.BytesIO()
    fondo(tema if tema in TEMI else "scuro", colore(col) or TEMI.get(tema, "#FFD60A"), w, h).save(out, "JPEG", quality=88)
    return out.getvalue()


# ------------------------------------------------------------------ foto
def _apri(raw: bytes, lato: int):
    from PIL import ImageOps
    from .gestionale import apri_immagine
    im = ImageOps.exif_transpose(apri_immagine(raw, lato))
    if im.mode in ("RGBA", "LA", "P"):
        from PIL import Image
        rgba = im.convert("RGBA")
        im = Image.new("RGB", rgba.size, (255, 255, 255))
        im.paste(rgba, mask=rgba.split()[-1])
    return im.convert("RGB")


def _tonda(im, raggio: int):
    from PIL import Image, ImageDraw
    m = Image.new("L", im.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, im.width - 1, im.height - 1), raggio, fill=255)
    return m


def _riempi(im, w: int, h: int):
    """Foto che riempie il riquadro. L'auto non si taglia: se per riempire servirebbe tagliare più di un quinto, la foto
    resta intera sopra la stessa foto sfocata."""
    from PIL import Image, ImageFilter, ImageOps
    ri, ro = im.width / im.height, w / h
    if max(ri / ro, ro / ri) <= 1.25:
        return ImageOps.fit(im, (w, h), Image.LANCZOS)
    dietro = ImageOps.fit(im, (max(2, w // 12), max(2, h // 12)), Image.BILINEAR).filter(ImageFilter.GaussianBlur(2)).resize((w, h), Image.BILINEAR)
    dietro = Image.blend(dietro, Image.new("RGB", (w, h), (0, 0, 0)), 0.25)
    k = min(w / im.width, h / im.height)
    davanti = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)
    dietro.paste(davanti, ((w - davanti.width) // 2, (h - davanti.height) // 2))
    return dietro


# ------------------------------------------------------------------ impaginazione
def _limita(v, lo, hi):
    return max(lo, min(hi, v))


def scala_di(ric: dict, k: str) -> float:
    lo, hi = SCALA[k]
    try:
        return _limita(float((ric.get("scala") or {}).get(k) or 1), lo, hi)
    except (TypeError, ValueError):
        return 1.0


def _blocchi(ric: dict, W: int, u: float, s: float) -> list[dict]:
    """I blocchi di testo misurati alla scala s (la foto e il prezzo si trattano a parte). W = larghezza utile."""
    st, sx, out = scala_di(ric, "titolo") * s, scala_di(ric, "testo") * s, []
    cartello = ric.get("tipo") == "cartello_prezzo"

    def testo(tipo, t, peso, size, largo=W):
        if t:
            out.append({"tipo": tipo, "testo": t, **_testo_blocco(t, peso, size, largo)})
    if ric.get("etichetta"):
        b = {"tipo": "etichetta", "testo": ric["etichetta"], **_testo_blocco(ric["etichetta"].upper(), "xb", u * 0.034 * sx, W * 0.9)}
        b["alto"] += int(b["corpo"] * 0.7)
        out.append(b)
    testo("titolo", ric.get("titolo"), "xb", u * (0.095 if not cartello else 0.085) * st)
    testo("sottotitolo", ric.get("sottotitolo"), "sb", u * 0.044 * sx)
    testo("dati", " · ".join(ric.get("dati") or []), "b", u * (0.038 if not cartello else 0.044) * sx)
    for r in ric.get("righe") or []:
        size = u * 0.040 * sx
        b = {"tipo": "riga", "testo": r, **_testo_blocco(r, "sb", size, W - size * 1.3)}
        b["alto"] += int(b["corpo"] * 0.22)
        out.append(b)
    testo("nota", ric.get("nota"), "m", max(u * 0.024 * sx, u * 0.018))
    return out


def _prezzo(ric: dict, W: int, u: float, k: float = 1.0) -> dict | None:
    if not ric.get("prezzo"):
        return None
    base = 0.20 if ric.get("tipo") == "cartello_prezzo" else 0.115
    b = _testo_blocco(ric["prezzo"].replace(" ", "\u00a0"), "xb", u * base * scala_di(ric, "prezzo") * k, W * 0.90)
    f = b["font"]
    if len(b["righe"]) > 1 or b["largo"] > W * 0.90:
        raise NonCiSta("il prezzo non entra nel foglio")
    x0, y0, x1, y1 = f.getbbox(b["righe"][0])
    pad = int(b["corpo"] * 0.26)
    return {"tipo": "prezzo", "testo": ric["prezzo"], **b, "bbox": (x0, y0, x1, y1), "pad": pad, "alto": (y1 - y0) + 2 * pad,
            "box_largo": min(int(W), int(x1 - x0 + 3 * pad))}


def _griglia_misura(n: int, W: int, alto: int) -> tuple[int, int, int, int]:
    """(colonne, righe, larghezza, altezza) delle caselle di un volantino con più auto."""
    col = 1 if n == 1 else (2 if W < alto * 1.6 or n <= 2 else 3)
    rig = math.ceil(n / col)
    g = int(W * 0.025)
    return col, rig, (W - g * (col - 1)) // col, (alto - g * (rig - 1)) // rig


def disegna(ric: dict, foto: bytes | None = None, sfondo: bytes | None = None, logo: bytes | None = None,
            foto_auto: list | None = None):
    """-> (immagine RGB, info). foto: quella grande; foto_auto: una per ogni voce di ric["auto"] (volantino con più auto);
    sfondo: immagine generata (ci va sopra un velo scuro: le scritte si leggono sempre)."""
    from PIL import Image, ImageDraw
    w, h = FORMATI[ric["formato"]]
    u = float(min(w, h))
    tema = ric.get("tema") if ric.get("tema") in TEMI else "pulito"
    col = rgb(colore(ric.get("colore")) or TEMI[tema])
    colx = "#%02X%02X%02X" % col
    con_immagine = False
    if sfondo:
        from PIL import ImageOps
        im = ImageOps.fit(_apri(sfondo, max(w, h)), (w, h), Image.LANCZOS)
        im = Image.blend(im, Image.new("RGB", (w, h), (0, 0, 0)), 0.30)
        con_immagine = True
    else:
        im = fondo(tema, colx, w, h)
    chiaro_sotto = tema == "pulito" and not con_immagine
    inchiostro = SCURO if chiaro_sotto else (CHIARO if con_immagine else _inchiostro(*_tinta_tema(tema, col))[0])
    M = int(u * 0.065)
    su, giu_ = (int(h * 0.12), int(h * 0.15)) if ric["formato"] == "storia" else (int(u * 0.055), int(u * 0.055))   # storia: i tasti del telefono
    scritte: list = []
    d = ImageDraw.Draw(im, "RGBA")

    def scrivi(b: dict, x: int, y: int, largo: int, colore_, allinea="centro", dietro=None):
        for i, r in enumerate(b["righe"]):
            lx = x if allinea == "sinistra" else x + (largo - b["font"].getlength(r)) / 2
            d.text((lx, y + i * b["passo"]), r, font=b["font"], fill=colore_)
        x0 = x if allinea == "sinistra" else x + (largo - b["largo"]) / 2
        scritte.append({"tipo": b["tipo"], "testo": b["testo"], "corpo": b["corpo"], "colore": colore_, "fondo": dietro,
                        "box": [int(x0), int(y), int(x0 + b["largo"]), int(y + b["passo"] * len(b["righe"]))]})

    # ---- testata: logo o nome del salone
    cont = ric.get("contatti") or {}
    if con_immagine and (cont.get("nome") or logo):
        d.rectangle((0, 0, w, su + int(u * 0.095)), fill=(10, 12, 16, 150))
    y = su
    testata_col = col if chiaro_sotto else None
    alto_testata = int(u * 0.095)
    lg = None
    if logo:
        try:
            lg = Image.open(io.BytesIO(logo)).convert("RGBA")
            lg.thumbnail((int(w * 0.42), int(alto_testata * 0.80)), Image.LANCZOS)
        except Exception:
            lg = None
    if chiaro_sotto and ric["formato"] != "storia":
        alto_testata = int(u * 0.12)
        d.rectangle((0, 0, w, alto_testata), fill=col)
        y = 0
    if lg is not None:
        p = int(u * 0.012)
        x0, y0 = (w - lg.width) // 2, y + (alto_testata - lg.height) // 2
        d.rounded_rectangle((x0 - 2 * p, y0 - p, x0 + lg.width + 2 * p, y0 + lg.height + p), p * 2, fill=(255, 255, 255, 245))
        im.paste(lg, (x0, y0), lg)
        y += alto_testata
    elif cont.get("nome"):
        b = {"tipo": "salone", "testo": cont["nome"], **_testo_blocco(cont["nome"], "xb", u * 0.046, w - 2 * M)}
        if len(b["righe"]) > 1:
            b = {"tipo": "salone", "testo": cont["nome"], **_testo_blocco(cont["nome"], "xb", u * 0.034, w - 2 * M)}
        alto_testata = max(alto_testata, b["alto"])
        scrivi(b, M, y + (alto_testata - b["alto"]) // 2, w - 2 * M,
               leggibile_su(testata_col) if testata_col and y == 0 else inchiostro, dietro=testata_col if y == 0 else None)
        y += alto_testata
    y += int(u * 0.028)

    # ---- piede: telefono grande, indirizzo
    pie = []
    if cont.get("telefono"):
        pie.append({"tipo": "telefono", "testo": cont["telefono"], **_testo_blocco(cont["telefono"], "xb", u * 0.058, w - 2 * M)})
    if cont.get("indirizzo"):
        pie.append({"tipo": "indirizzo", "testo": cont["indirizzo"], **_testo_blocco(cont["indirizzo"], "m", u * 0.028, w - 2 * M)})
    alto_pie = sum(b["alto"] for b in pie) + (int(u * 0.05) if pie else 0)
    y_pie = h - giu_ - alto_pie if (ric["formato"] == "storia" or not chiaro_sotto) else h - alto_pie
    if pie:
        if con_immagine:
            d.rectangle((0, y_pie, w, h), fill=(10, 12, 16, 165))
        piede_col = col if chiaro_sotto else None
        if chiaro_sotto:
            d.rectangle((0, y_pie, w, y_pie + alto_pie if ric["formato"] == "storia" else h), fill=col)
        else:
            d.line((M, y_pie, w - M, y_pie), fill=tuple(inchiostro) + (110,), width=max(2, int(u * 0.002)))
        yy = y_pie + int(u * 0.022)
        for b in pie:
            scrivi(b, M, yy, w - 2 * M, leggibile_su(col) if piede_col else inchiostro, dietro=piede_col)
            yy += b["alto"]
    y_fine = y_pie - int(u * 0.028)

    # ---- zona dei testi: in orizzontale la foto sta a sinistra, i testi a destra
    x, W = M, w - 2 * M
    foto_im = None
    if foto:
        foto_im = _apri(foto, int(max(w, h)))
    auto = (ric.get("auto") or [])[:AUTO_MAX]
    affianco = foto_im is not None and w > h and not auto
    if affianco:
        fw = int(W * _limita(0.50 * scala_di(ric, "foto"), 0.30, 0.60))
        fh = min(y_fine - y, int(fw * 0.80))
        fy = y + (y_fine - y - fh) // 2
        p = _riempi(foto_im, fw, fh)
        im.paste(p, (x, fy), _tonda(p, int(u * 0.02)))
        scritte.append({"tipo": "foto", "box": [x, fy, x + fw, fy + fh]})
        x, W = x + fw + int(u * 0.045), W - fw - int(u * 0.045)
        foto_im = None
    spazio = y_fine - y
    if spazio <= 0:
        raise NonCiSta("non resta spazio per il testo")
    gap0 = u * 0.022
    foto_min = 0.0
    if foto_im is not None:
        foto_min = _limita(0.34 * scala_di(ric, "foto"), 0.16, 0.55) * spazio
    elif auto:
        foto_min = 0.52 * spazio
    s = 1.45 if (foto_im is None and not auto) else 1.0
    scelta = None
    pz = _prezzo(ric, W, u)
    while s >= 0.42:
        bl = _blocchi(ric, W, u, s)
        n = len(bl) + (1 if pz else 0) + (1 if foto_min else 0)
        gap = gap0 * _limita(s, 0.5, 1.2)
        tot = sum(b["alto"] for b in bl) + (pz["alto"] if pz else 0) + gap * max(0, n - 1)
        if tot + foto_min <= spazio:
            scelta = (bl, gap, tot)
            break
        s -= 0.04
    if scelta is None:
        raise NonCiSta("c'è troppo testo per questo formato: togli qualche riga"
                       + (" o rimpicciolisci il prezzo" if scala_di(ric, "prezzo") > 1.2 else ""))
    bl, gap, tot = scelta
    alto_foto = 0
    if foto_min:
        alto_foto = int(spazio - tot)
        if foto_im is not None:
            alto_foto = min(alto_foto, int(W * 0.78 * _limita(scala_di(ric, "foto"), 0.4, 1.15)), max(int(foto_min), int(spazio * 0.60)))
        else:                                               # caselle non più alte che larghe (con le scritte sotto)
            cc, rr, cw, _a = _griglia_misura(len(auto), W, alto_foto)
            alto_foto = min(alto_foto, int(rr * cw * 1.12 + (rr - 1) * W * 0.025))
    resto = spazio - tot - alto_foto
    # lo spazio che avanza si divide tra i blocchi (fino a un limite), il resto sopra e sotto
    n = len(bl) + (1 if pz else 0) + (1 if alto_foto else 0)
    piu = min(resto / max(1, n), u * 0.035)
    gap += piu
    pieno = tot + alto_foto + piu * max(0, n - 1)
    y = int(y + (spazio - pieno) / 2)
    if con_immagine:                                        # sopra una foto generata: pannello scuro dietro i testi, si legge sempre
        q = min(int(u * 0.035), int((spazio - pieno) / 2) + int(u * 0.012))
        d.rounded_rectangle((x - M // 2, y - q, x + W + M // 2, y + pieno + q), int(u * 0.02), fill=(10, 12, 16, 165))

    def metti_foto(y):
        if foto_im is not None:
            lw = min(W, int(alto_foto * foto_im.width / foto_im.height * 1.24))      # largo quanto serve: niente fasce sfocate
            fx = x + (W - lw) // 2
            p = _riempi(foto_im, lw, alto_foto)
            im.paste(p, (fx, y), _tonda(p, int(u * 0.02)))
            scritte.append({"tipo": "foto", "box": [fx, y, fx + lw, y + alto_foto]})
            return
        cc, rr, cw, chh = _griglia_misura(len(auto), W, alto_foto)
        g = int(W * 0.025)
        for i, a in enumerate(auto):
            cx, cy = x + (i % cc) * (cw + g), y + (i // cc) * (chh + g)
            if i // cc == rr - 1 and len(auto) % cc:            # ultima riga incompleta: al centro
                manca = cc - len(auto) % cc
                cx += manca * (cw + g) // 2
            d.rounded_rectangle((cx, cy, cx + cw, cy + chh), int(u * 0.014), fill=(255, 255, 255, 255))
            q = int(cw * 0.05)
            lato = cw / chh > 1.25                              # casella larga: foto a sinistra, scritte a destra
            fw = min(int(cw * 0.52), int(chh * 1.34)) if lato else cw
            tx, tw = (cx + fw + q, cw - fw - 2 * q) if lato else (cx + q, cw - 2 * q)
            k = 1.0
            while True:
                nome = {"tipo": "auto", "testo": a["nome"], **_testo_blocco(a["nome"], "xb", u * 0.030 * k, tw)}
                sotto = {"tipo": "auto_dati", "testo": a.get("dati") or "", **_testo_blocco(a.get("dati") or "", "m", u * 0.021 * k, tw)}
                pre = {"tipo": "prezzo", "testo": a.get("prezzo") or "", **_testo_blocco((a.get("prezzo") or "").replace(" ", "\u00a0"), "xb",
                                                                                          u * 0.044 * k * _limita(scala_di(ric, "prezzo"), 0.7, 1.7), tw)}
                ta = nome["alto"] + sotto["alto"] + pre["alto"] + q
                if ta <= chh * (0.92 if lato else 0.52) or k < 0.45:
                    break
                k *= 0.93
            if ta > chh * (0.98 if lato else 0.75):
                raise NonCiSta("troppe auto per questo formato: mettine meno o usa la locandina")
            raw = (foto_auto or [])[i] if i < len(foto_auto or []) else None
            fa = chh if lato else chh - ta
            if raw:
                p = _riempi(_apri(raw, cw * 2), fw, fa)
                m = _tonda(Image.new("L", (cw, chh)), int(u * 0.014)).crop((0, 0, fw, fa))
                im.paste(p, (cx, cy), m)
            yy = cy + (chh - ta + q) // 2 if lato else cy + fa + q // 2
            scuro_col = col if contrasto(col, CHIARO) >= 4.5 else SCURO
            for b, c_ in ((nome, SCURO), (sotto, (75, 80, 88)), (pre, scuro_col)):
                if b["righe"]:
                    scrivi(b, tx, yy, tw, c_, "sinistra", CHIARO)
                yy += b["alto"]
    foto_messa = not alto_foto
    ordine = []                                                # la foto va dopo titolo e sottotitolo, il prezzo dopo i dati
    for b in bl:
        if not foto_messa and b["tipo"] in ("dati", "riga", "nota"):
            ordine.append("foto")
            foto_messa = True
        if b["tipo"] == "nota" and pz and "prezzo" not in ordine:
            ordine.append("prezzo")
        ordine.append(b)
    if not foto_messa:
        ordine.append("foto")
    if pz and "prezzo" not in ordine:
        ordine.append("prezzo")
    if pz and ric.get("tipo") != "cartello_prezzo":            # il prezzo subito sotto i dati dell'auto, prima dell'elenco
        ordine.remove("prezzo")
        dove = next((i for i, b in enumerate(ordine) if isinstance(b, dict) and b["tipo"] in ("riga", "nota")), len(ordine))
        ordine.insert(dove, "prezzo")
    elenco = [b for b in bl if b["tipo"] == "riga"]            # l'elenco è allineato a sinistra ma sta al centro del foglio
    rientro = int(max(0, (W - max((b["largo"] + b["corpo"] * 0.95 for b in elenco), default=W)) / 2))
    etich = col if not (con_immagine or tema in ("offerta", "natale", "estate")) else (255, 214, 10)
    if contrasto(etich, _tinta_tema(tema, col)[0]) < 1.6 and not con_immagine:
        etich = SCURO if chiaro_sotto else CHIARO
    for b in ordine:
        if b == "foto":
            metti_foto(int(y))
            y += alto_foto + gap
        elif b == "prezzo":
            px = x + (W - pz["box_largo"]) // 2
            d.rounded_rectangle((px, y, px + pz["box_largo"], y + pz["alto"]), int(pz["corpo"] * 0.22), fill=etich)
            x0, y0, x1, y1 = pz["bbox"]
            d.text((px + (pz["box_largo"] - (x1 - x0)) / 2 - x0, y + pz["pad"] - y0), pz["righe"][0], font=pz["font"], fill=leggibile_su(etich))
            scritte.append({"tipo": "prezzo", "testo": pz["testo"], "corpo": pz["corpo"], "colore": leggibile_su(etich), "fondo": etich,
                            "box": [int(px), int(y), int(px + pz["box_largo"]), int(y + pz["alto"])]})
            y += pz["alto"] + gap
        elif b["tipo"] == "etichetta":
            q = int(b["corpo"] * 0.35)
            bx = x + (W - b["largo"]) / 2
            d.rounded_rectangle((bx - 2 * q, y, bx + b["largo"] + 2 * q, y + b["alto"]), b["alto"] // 2, fill=etich)
            scrivi(b, x, int(y + q), W, leggibile_su(etich), dietro=etich)
            y += b["alto"] + gap
        elif b["tipo"] == "riga":
            r = b["corpo"] * 0.17
            cy_ = y + b["passo"] * 0.52
            d.ellipse((x + rientro + r, cy_ - r, x + rientro + 3 * r, cy_ + r), fill=etich if con_immagine or contrasto(etich, _tinta_tema(tema, col)[1]) > 1.8 else inchiostro)
            scrivi(b, int(x + rientro + b["corpo"] * 0.95), int(y), W, inchiostro, "sinistra")
            y += b["alto"] + gap * 0.45
        else:
            scrivi(b, x, int(y), W, inchiostro)
            y += b["alto"] + gap
    info = {"larghezza": w, "altezza": h, "scala_testo": round(s, 2), "scritte": scritte}
    guasti = problemi(info)
    if guasti:
        raise NonCiSta(guasti[0])
    return im, info


def problemi(info: dict) -> list[str]:
    """Il controllo dopo il disegno, sulle misure vere: niente fuori dal foglio, niente scritte una sull'altra."""
    out, w, h = [], info["larghezza"], info["altezza"]
    minimo = min(w, h) * 0.012
    bb = [s for s in info["scritte"]]
    for s in bb:
        x0, y0, x1, y1 = s["box"]
        if x0 < 0 or y0 < 0 or x1 > w or y1 > h:
            out.append(f"«{str(s.get('testo') or s['tipo'])[:40]}» esce dal foglio: accorcialo")
        if s.get("corpo") and s["corpo"] < minimo:
            out.append(f"«{str(s.get('testo'))[:40]}» verrebbe troppo piccolo da leggere: accorcialo")
    for i, a in enumerate(bb):
        for b in bb[i + 1:]:
            ox = min(a["box"][2], b["box"][2]) - max(a["box"][0], b["box"][0])
            oy = min(a["box"][3], b["box"][3]) - max(a["box"][1], b["box"][1])
            if ox > 2 and oy > min(a["box"][3] - a["box"][1], b["box"][3] - b["box"][1]) * 0.18:
                out.append(f"«{str(a.get('testo') or a['tipo'])[:30]}» finisce sopra «{str(b.get('testo') or b['tipo'])[:30]}»: togli qualcosa")
    return out


def jpeg(im, qualita: int = 90, dpi: int = 200) -> bytes:
    out = io.BytesIO()
    im.save(out, "JPEG", quality=qualita, optimize=True, dpi=(dpi, dpi))
    return out.getvalue()


def miniatura(im, lato: int = 320) -> bytes:
    p = im.copy()
    p.thumbnail((lato, lato))
    return jpeg(p, 80)


def pdf(jpg: bytes, formato: str) -> bytes:
    """Il foglio da stampare (A4 o A5 a misura giusta) con l'immagine dentro."""
    from reportlab.lib.pagesizes import A4, A5, landscape
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    misura = {"a4": A4, "a4_orizzontale": landscape(A4), "a5": A5}.get(formato, A4)
    out = io.BytesIO()
    c = canvas.Canvas(out, pagesize=misura)
    w, h = FORMATI[formato]
    k = min(misura[0] / w, misura[1] / h)
    c.drawImage(ImageReader(io.BytesIO(jpg)), (misura[0] - w * k) / 2, (misura[1] - h * k) / 2, w * k, h * k)
    c.save()
    return out.getvalue()
