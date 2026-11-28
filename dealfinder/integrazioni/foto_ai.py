"""Foto più belle per gli annunci (28/11, inserimento automatico del gestionale).

    migliora_foto(jpeg, sfondo="showroom", provider=None) -> bytes JPEG
    copri_targa(jpeg, box, testo=None, logo=None) -> bytes JPEG       (locale, senza chiavi)

VINCOLO ETICO (deciso col cliente, vale per ogni fornitore e ogni modifica futura): si cambiano SOLO lo sfondo, la
luce generale e la risoluzione, e si copre la targa. L'AUTO NON SI MODIFICA: graffi, ammaccature, ruggine, usura e
ogni altro difetto restano come sono. Per questo non si usano mai le funzioni che "ridisegnano" il soggetto
(Claid "polish" e generative editing, ritocchi, rimozione di oggetti sull'auto) e la foto originale resta sempre
disponibile: il commerciante vede prima/dopo e sceglie quale tenere. Solo foto ESTERNE (gli interni non si toccano).

Fornitori: una sola chiave, FOTO_AI_KEY. Il fornitore si deduce dalla chiave (nessuna variabile in più):
  "photoroom:<chiave>" o una chiave che comincia con "sk_pr_" / "sandbox_sk_pr_"  → Photoroom
  "claid:<chiave>" o qualsiasi altra chiave                                        → Claid (predefinito)
  "finto"                                                                          → finto (prove locali e test)

Photoroom (letto il 28/11 su docs.photoroom.com, Image Editing API Plus):
    POST https://image-api.photoroom.com/v2/edit, header x-api-key, multipart: imageFile, removeBackground=true,
    background.color=RRGGBB oppure background.prompt="...", referenceBox=originalImage, outputSize=originalImage
    (l'auto resta nella stessa posizione: serve per coprire la targa), lighting.mode=ai.preserve-hue-and-saturation
    (non cambia il colore della carrozzeria), upscale.mode=ai.fast (fino a 4x, ingresso max 1 Mpx, in preview),
    export.format=jpeg. Risposta: l'immagine.
Claid (letto il 28/11 su docs.claid.ai):
    POST https://api.claid.ai/v1/image/edit/upload, header Authorization: Bearer <chiave>, multipart: file + data
    (JSON {"operations": {"background": {"remove": {"category": "cars"}, "color": "#RRGGBB"},
    "restorations": {"upscale": "photo", "decompress": "auto"}, "resizing": {"width": W}}, "output": {"format":
    {"type": "jpeg", "quality": 90}}}). Risposta JSON con data.output.tmp_url da scaricare.
DA VERIFICARE alla prima prova vera: che le chiavi Photoroom comincino davvero con "sk_pr_" (altrimenti scrivere
"photoroom:<chiave>"); che l'upscale Photoroom sia attivo sul piano; per Claid che "category": "cars" e
"upscale": "photo" siano accettati insieme e il formato esatto di "output"; i tempi (oltre 60 s si va in errore e si
riprova a mano) e i costi per foto.
"""
from __future__ import annotations

import io
import json
import logging
import os

log = logging.getLogger("gestionale.foto_ai")

LATO_4K = 3840                    # lato lungo massimo chiesto ai fornitori
TIMEOUT_S = 90

VINCOLO_ETICO = ("Cambiamo solo sfondo, luce e risoluzione, e copriamo la targa. L'auto resta com'è: graffi, "
                 "ammaccature e difetti non vengono nascosti. La foto originale resta sempre disponibile.")

# Sfondi tra cui sceglie il commerciante. "colore" per i fornitori che fanno solo tinta unita, "prompt" per quelli
# che generano un ambiente (Photoroom); il prompt descrive SOLO l'ambiente, mai l'auto.
SFONDI = {
    "showroom": {"nome": "Showroom", "colore": "#E9E8E4",
                 "prompt": "empty modern car showroom, light grey polished concrete floor, white walls, soft even "
                           "studio lighting, no other cars, no people, no text"},
    "bianco": {"nome": "Bianco", "colore": "#F7F7F5", "prompt": None},
    "grigio": {"nome": "Grigio neutro", "colore": "#CFD1D4", "prompt": None},
    "scuro": {"nome": "Antracite", "colore": "#2E3135", "prompt": None},
}
SFONDO_PREDEFINITO = "showroom"


class Errore(Exception):
    def __init__(self, motivo: str, status: int | None = None):
        super().__init__(motivo)
        self.motivo, self.status = motivo, status


def _chiave() -> str:
    return (os.environ.get("FOTO_AI_KEY") or "").strip()


def provider_da_chiave(chiave: str | None) -> tuple[str | None, str]:
    """(nome del fornitore, chiave senza prefisso) dalla forma della chiave."""
    k = (chiave or "").strip()
    if not k:
        return None, ""
    if k == "finto":
        return "finto", ""
    for nome in ("photoroom", "claid", "finto"):
        if k.lower().startswith(nome + ":"):
            return nome, k[len(nome) + 1:].strip()
    if k.startswith(("sk_pr_", "sandbox_sk_pr_")):
        return "photoroom", k
    return "claid", k


def provider_attivo() -> str | None:
    """Nome del fornitore attivo o None: senza chiave il pulsante "Migliora le foto" non compare."""
    return provider_da_chiave(_chiave())[0]


# ------------------------------------------------------------------ utilità immagine (locali)
def _apri(jpeg: bytes):
    from PIL import Image, ImageOps
    im = Image.open(io.BytesIO(jpeg))
    im = ImageOps.exif_transpose(im)
    return im.convert("RGB")


def _jpeg(im, lato: int | None = None, qualita: int = 86) -> bytes:
    if lato:
        im = im.copy()
        im.thumbnail((lato, lato))
    out = io.BytesIO()
    im.convert("RGB").save(out, "JPEG", quality=qualita, optimize=True, progressive=True)
    return out.getvalue()


def _box_pixel(box, w: int, h: int, margine: float = 0.10):
    try:
        x0, y0, x1, y1 = (float(v) for v in box)
    except (TypeError, ValueError):
        return None
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1) or (x1 - x0) > 0.6 or (y1 - y0) > 0.4:
        return None                                   # riquadro non credibile per una targa
    mx, my = (x1 - x0) * margine, (y1 - y0) * margine * 2
    return (max(0, int((x0 - mx) * w)), max(0, int((y0 - my) * h)), min(w, int((x1 + mx) * w)), min(h, int((y1 + my) * h)))


def copri_targa(jpeg: bytes, box, testo: str | None = None, logo: bytes | None = None, lato: int | None = None) -> bytes:
    """Copre la targa con una placca scura (con il logo o il nome del salone). Locale: nessun fornitore, nessuna chiave.
    `box` = [x0, y0, x1, y1] in frazioni dell'immagine (dall'analisi AI). Senza box valido la foto resta com'è."""
    from PIL import Image, ImageDraw, ImageFont
    im = _apri(jpeg)
    r = _box_pixel(box, *im.size)
    if not r:
        return jpeg
    x0, y0, x1, y1 = r
    d = ImageDraw.Draw(im)
    raggio = max(2, (y1 - y0) // 5)
    d.rounded_rectangle(r, radius=raggio, fill=(28, 30, 34))
    bw, bh = x1 - x0, y1 - y0
    if logo:
        try:
            lg = Image.open(io.BytesIO(logo)).convert("RGBA")
            lg.thumbnail((int(bw * 0.9), int(bh * 0.8)))
            im.paste(lg, (x0 + (bw - lg.width) // 2, y0 + (bh - lg.height) // 2), lg)
            return _jpeg(im, lato)
        except Exception:
            pass
    if testo:
        t = str(testo)[:28]
        dim = max(8, int(bh * 0.5))
        try:
            font = ImageFont.load_default(size=dim)
        except TypeError:                              # Pillow vecchio
            font = ImageFont.load_default()
        while dim > 8:
            tw = d.textlength(t, font=font)
            if tw <= bw * 0.9:
                break
            dim -= 2
            try:
                font = ImageFont.load_default(size=dim)
            except TypeError:
                break
        tw = d.textlength(t, font=font)
        d.text((x0 + (bw - tw) / 2, y0 + (bh - dim) / 2 - dim * 0.1), t, fill=(240, 240, 240), font=font)
    return _jpeg(im, lato)


# ------------------------------------------------------------------ fornitori
class Provider:
    nome = "astratto"

    def migliora(self, jpeg: bytes, sfondo: dict) -> bytes:
        raise NotImplementedError


class PhotoroomProvider(Provider):
    nome = "photoroom"
    URL = "https://image-api.photoroom.com/v2/edit"

    def __init__(self, chiave: str, http=None):
        self.chiave, self.http = chiave, http

    def campi(self, sfondo: dict, lato_ingresso: int) -> dict:
        c = {"removeBackground": "true", "referenceBox": "originalImage", "outputSize": "originalImage",
             "lighting.mode": "ai.preserve-hue-and-saturation", "export.format": "jpeg"}
        if sfondo.get("prompt"):
            c["background.prompt"] = sfondo["prompt"]
        else:
            c["background.color"] = sfondo["colore"].lstrip("#")
        if lato_ingresso < LATO_4K:
            c["upscale.mode"] = "ai.fast"
        return c

    def migliora(self, jpeg: bytes, sfondo: dict) -> bytes:
        import httpx
        im = _apri(jpeg)
        if im.width * im.height > 1_000_000:          # l'upscale ai.fast accetta al massimo 1 Mpx in ingresso
            jpeg = _jpeg(im, 1150)
            im = _apri(jpeg)
        http = self.http or httpx.Client(timeout=TIMEOUT_S)
        try:
            r = http.post(self.URL, headers={"x-api-key": self.chiave}, data=self.campi(sfondo, max(im.size)),
                          files={"imageFile": ("foto.jpg", jpeg, "image/jpeg")})
        except Exception as e:
            raise Errore(f"rete: {type(e).__name__}") from None
        if r.status_code == 402:
            raise Errore("credito finito sul servizio foto", 402)
        if r.status_code in (401, 403):
            raise Errore("chiave del servizio foto non valida", r.status_code)
        if r.status_code >= 400:
            raise Errore(f"servizio foto: HTTP {r.status_code}", r.status_code)
        return r.content


class ClaidProvider(Provider):
    nome = "claid"
    URL = "https://api.claid.ai/v1/image/edit/upload"

    def __init__(self, chiave: str, http=None):
        self.chiave, self.http = chiave, http

    def operazioni(self, sfondo: dict, larghezza: int) -> dict:
        # niente "polish" né generative editing: ridisegnerebbero l'auto (vedi VINCOLO ETICO)
        return {"operations": {"background": {"remove": {"category": "cars"}, "color": sfondo["colore"]},
                               "restorations": {"upscale": "photo", "decompress": "auto"},
                               "resizing": {"width": larghezza}},
                "output": {"format": {"type": "jpeg", "quality": 90}}}

    def migliora(self, jpeg: bytes, sfondo: dict) -> bytes:
        import httpx
        im = _apri(jpeg)
        k = LATO_4K / max(im.size)
        larghezza = int(round(im.width * min(k, 4.0)))
        http = self.http or httpx.Client(timeout=TIMEOUT_S, follow_redirects=True)
        auth = {"Authorization": f"Bearer {self.chiave}"}
        try:
            r = http.post(self.URL, headers=auth, files={
                "file": ("foto", jpeg, "image/jpeg"),
                "data": (None, json.dumps(self.operazioni(sfondo, larghezza)), "application/json")})
        except Exception as e:
            raise Errore(f"rete: {type(e).__name__}") from None
        if r.status_code == 402:
            raise Errore("credito finito sul servizio foto", 402)
        if r.status_code in (401, 403):
            raise Errore("chiave del servizio foto non valida", r.status_code)
        if r.status_code >= 400:
            raise Errore(f"servizio foto: HTTP {r.status_code}", r.status_code)
        try:
            url = r.json()["data"]["output"]["tmp_url"]
            f = http.get(url)
            f.raise_for_status()
        except Exception as e:
            raise Errore(f"risultato non scaricabile ({type(e).__name__})") from None
        return f.content


class FintoProvider(Provider):
    """Per i test e le prove: luce e contrasto sistemati in locale, bordo neutro, ingrandimento x2 (nessuna rete).
    Come i veri, non tocca le forme dell'auto."""
    nome = "finto"

    def __init__(self):
        self.chiamate = 0

    def migliora(self, jpeg: bytes, sfondo: dict) -> bytes:
        from PIL import Image, ImageEnhance, ImageOps
        self.chiamate += 1
        im = _apri(jpeg)
        im = ImageOps.autocontrast(im, cutoff=1)
        im = ImageEnhance.Brightness(im).enhance(1.06)
        # "sfondo": una velatura del colore scelto sul terzo alto (dove di solito c'è lo sfondo), l'auto non si tocca
        col = sfondo.get("colore", "#E9E8E4").lstrip("#")
        rgb = tuple(int(col[i:i + 2], 16) for i in (0, 2, 4))
        w, h = im.size
        velo = Image.new("RGB", (w, h // 3), rgb)
        alto = Image.blend(im.crop((0, 0, w, h // 3)), velo, 0.55)
        im.paste(alto, (0, 0))
        lato = min(LATO_4K, max(w, h) * 2)
        k = lato / max(w, h)
        return _jpeg(im.resize((int(w * k), int(h * k)), Image.LANCZOS))


def crea_provider(nome: str | None = None, chiave: str | None = None) -> Provider | None:
    if nome is None:
        nome, chiave = provider_da_chiave(_chiave())
    if nome == "finto":
        return FintoProvider()
    if nome == "photoroom" and chiave:
        return PhotoroomProvider(chiave)
    if nome == "claid" and chiave:
        return ClaidProvider(chiave)
    return None


def migliora_foto(jpeg: bytes, sfondo: str = SFONDO_PREDEFINITO, provider: Provider | None = None,
                  box_targa=None, testo_targa: str | None = None, logo: bytes | None = None,
                  lato_finale: int = LATO_4K) -> bytes:
    """Sfondo, luce e risoluzione dal fornitore, poi (in locale) la targa coperta. Solleva Errore se il fornitore non
    risponde: chi chiama segna la foto in errore e tiene l'originale."""
    p = provider or crea_provider()
    if p is None:
        raise Errore("nessun servizio foto configurato")
    sf = SFONDI.get(sfondo) or SFONDI[SFONDO_PREDEFINITO]
    out = p.migliora(jpeg, sf)
    try:
        im = _apri(out)
    except Exception:
        raise Errore("il servizio foto ha restituito un file non valido") from None
    out = _jpeg(im, lato_finale)
    if box_targa:
        out = copri_targa(out, box_targa, testo_targa, logo)
    log.info("FOTO_AI %s: foto migliorata", p.nome)
    return out
