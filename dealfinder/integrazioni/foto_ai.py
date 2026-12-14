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

MODO RISPARMIO (29/11, cliente: "per targa e foto voglio risparmiare tantissimo e avere la qualità più alta"), solo con
i fornitori che sanno scontornare (Photoroom e il finto; con Claid tutto resta come sopra):
    lavora_foto(jpeg, modo, ambiente, provider, cache, ...) -> {"jpeg", "modo", "costo_usd", "chiamate", "da_cache",
                                                                 "controllo", "nota"}
  - COPERTINA (prima foto esterna): Image Editing Plus come sopra (0,10 $), con lo showroom DEL SALONE come sfondo,
    ombra AI, luce che preserva il colore, upscale AI fino a 4K. Prezzi Photoroom verificati il 29/11.
  - ALTRE FOTO ESTERNE (fino a FOTO_AI_MAX_PER_AUTO in tutto, copertina compresa): SOLO Remove Background Basic
    (0,02 $), che dà la maschera alfa; la composizione si fa qui, gratis: pixel ORIGINALI dell'auto (mai ritoccati)
    sopra lo showroom del salone, ombra di contatto morbida calcolata dalla maschera, stessa posizione e dimensione
    (la targa resta dove l'ha trovata l'analisi), poi ingrandimento uniforme di qualità (Lanczos + nitidezza leggera)
    fino a 3840 px di lato lungo (al massimo 4x: oltre il 2x la foto è segnata "4K da foto piccola").
  - INTERNI: nessuna chiamata. CACHE per impronta sha256 dei byte (CacheDB, tabella gestionale_foto_ai_cache): la
    stessa foto non si paga due volte, anche ricaricata.
  - CONTROLLO "AUTO IDENTICA" (controlla_identica) prima di accettare OGNI foto lavorata: le due foto riportate alla
    stessa scala, dentro la maschera dell'auto: SSIM sulla luminanza (media e minimo per riquadro, così anche un graffio
    cancellato si vede), Delta E medio e IoU delle maschere (forma e posizione). Copertina che non passa: si scarta e
    la foto si ricompone in locale (la maschera c'è già, nessun costo in più); composizione locale che non passa: resta
    l'originale. Nei log solo conteggi (FOTO_CONTROLLO).
  - SHOWROOM DEL SALONE (ambiente_salone): stile di lusso scelto in modo deterministico dal commerciante (seme
    dall'id), con varianti di colore e luce, sempre lo stesso per tutte le sue auto e diverso da quello degli altri; il
    commerciante può cambiarlo. Con SFONDO_SALONE_DAL_FORNITORE l'ambiente 4K si genera UNA volta per salone con il
    fornitore (prompt che descrive solo l'ambiente + seed fisso) e si salva; se non riesce si disegna in locale.
Photoroom Remove Background API v1 (DA VERIFICARE alla prima prova vera):
    POST https://sdk.photoroom.com/v1/segment, header x-api-key, multipart image_file, format=png, channels=alpha
    (solo la maschera), size=full, crop=false (stessa inquadratura dell'originale). Risposta: PNG.
Plus, campi aggiunti DA VERIFICARE: background.imageFile (lo showroom salvato del salone; se il fornitore risponde 400
si riprova con background.prompt + background.seed), shadow.mode=ai.soft; per generare l'ambiente: imageFile PNG
trasparente, removeBackground=false, background.prompt, background.seed, outputSize=3840x2880. Da tarare con foto vere:
le soglie di SOGLIE_CONTROLLO (la luce AI della copertina può alzare il Delta E: allora la copertina si ricompone in
locale, che è prudente ma da controllare quanto spesso succede).

NANO BANANA (12/12, cliente: "collegare il mio Nano Banana per le foto, con degli agenti che controllano: la foto deve
riuscire identica"). Fornitore "nanobanana" = modelli immagine di Google Gemini (letto il 12/12 su ai.google.dev:
docs/generate-content/image-generation, docs/image-generation, pricing, terms):
    POST https://generativelanguage.googleapis.com/v1beta/models/<modello>:generateContent, header x-goog-api-key,
    JSON {"contents": [{"role": "user", "parts": [{"text": prompt}, {"inline_data": {"mime_type": "image/jpeg",
    "data": base64}}, ...]}], "generationConfig": {"responseModalities": ["TEXT", "IMAGE"], ...}}; risposta:
    candidates[0].content.parts[].inlineData.data (base64). L'uscita ha di default le proporzioni della foto d'ingresso.
    Modelli: gemini-3.1-flash-image (Nano Banana 2, 0,067 $ a 1K / 0,101 $ a 2K), gemini-3-pro-image (Nano Banana Pro,
    0,134 $ a 1K-2K, 0,24 $ a 4K, migliore fedeltà: per la copertina), gemini-2.5-flash-image (il primo Nano Banana,
    0,039 $, dismesso il 15/3/2027). Ogni immagine ha la filigrana invisibile SynthID. Piano a pagamento obbligatorio
    per servire utenti nell'UE (e solo lì Google non usa foto e risposte per migliorare i prodotti).
    Chiave: GEMINI_API_KEY (o GOOGLE_AI_KEY, o FOTO_AI_KEY="nanobanana:<chiave>"); si sceglie con
    FOTO_AI_FORNITORE=nanobanana, oppure da solo se è l'unica chiave foto presente. Modelli cambiabili con
    NANOBANANA_MODELLO e NANOBANANA_MODELLO_COPERTINA.
    Nano Banana RIDISEGNA tutta la foto (anche l'auto): per questo ogni sua foto passa SEMPRE dai controllori di
    foto_controllori.py (confronto numerico + due controllori AI indipendenti) e, se non passa, si ritenta con un prompt
    più severo, poi si ripiega sullo scontorno (Photoroom/Claid, che non ridisegnano) o si tiene l'originale. Mai una
    foto di Nano Banana pubblicata senza controllo: anche migliora_foto passa di lì. La targa si copre DOPO, in locale.
    DA VERIFICARE alla prima prova vera: che "imageConfig" (imageSize "2K") sia accettato dal modello scelto (con 400 si
    riprova senza), i tempi (10-40 s) e quante foto boccia il controllo con le soglie attuali.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import random

log = logging.getLogger("gestionale.foto_ai")

LATO_4K = 3840                    # lato lungo massimo chiesto ai fornitori e delle foto lavorate
TIMEOUT_S = 90
INGRANDIMENTO_MAX = 4.0           # ingrandimento locale massimo
FOTO_AI_MAX_PER_AUTO = 8          # foto esterne lavorate in automatico per auto (copertina + 7); altre solo a mano
COSTO_USD = {"completa": 0.10, "scontorno": 0.02}     # Photoroom Plus / Basic, prezzi verificati il 29/11
SFONDO_SALONE_DAL_FORNITORE = True                    # ambiente del salone generato una volta dal fornitore
SOGLIE_CONTROLLO = {"ssim": 0.92, "ssim_blocco": 0.80, "iou": 0.97, "delta_e": 4.0}
LATO_CONTROLLO = 1024             # scala comune del controllo "auto identica"
FOTO_CACHE_GIORNI = 365

VINCOLO_ETICO = ("Cambiamo solo sfondo, luce e risoluzione, e copriamo la targa. L'auto resta com'è: graffi, "
                 "ammaccature e difetti non vengono nascosti. La foto originale resta sempre disponibile.")

# Sfondi tra cui sceglie il commerciante. "colore" per i fornitori che fanno solo tinta unita, "prompt" per quelli
# che generano un ambiente (Photoroom); il prompt descrive SOLO l'ambiente, mai l'auto.
SFONDI = {
    # 29/11: lo showroom personale del salone (ambiente_salone); per Claid vale il colore
    "salone": {"nome": "Il tuo showroom", "colore": "#E6E4DF", "salone": True,
               "prompt": "empty luxury car showroom, polished floor, soft even studio lighting, no other cars, no "
                         "people, no text"},
    "showroom":{"nome": "Showroom", "colore": "#E9E8E4",
                 "prompt": "empty modern car showroom, light grey polished concrete floor, white walls, soft even "
                           "studio lighting, no other cars, no people, no text"},
    "bianco": {"nome": "Bianco", "colore": "#F7F7F5", "prompt": None},
    "grigio": {"nome": "Grigio neutro", "colore": "#CFD1D4", "prompt": None},
    "scuro": {"nome": "Antracite", "colore": "#2E3135", "prompt": None},
    # 12/12: esterno pulito (con Nano Banana e Photoroom un ambiente vero, con gli altri un grigio chiaro)
    "esterno": {"nome": "Esterno pulito", "colore": "#DADDE0",
                "prompt": "clean modern outdoor setting, empty light grey paved forecourt, neutral facade far behind, "
                          "soft overcast daylight, no other cars, no people, no text"},
}
SFONDO_PREDEFINITO = "salone"


class Errore(Exception):
    def __init__(self, motivo: str, status: int | None = None):
        super().__init__(motivo)
        self.motivo, self.status = motivo, status


def _chiave() -> str:
    return (os.environ.get("FOTO_AI_KEY") or "").strip()


def _chiave_gemini() -> str:
    """La chiave di Google AI Studio (Nano Banana): GEMINI_API_KEY o GOOGLE_AI_KEY. Il valore sta solo su Render."""
    return (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_AI_KEY") or "").strip()


def provider_da_chiave(chiave: str | None) -> tuple[str | None, str]:
    """(nome del fornitore, chiave senza prefisso) dalla forma della chiave."""
    k = (chiave or "").strip()
    if not k:
        return None, ""
    if k == "finto":
        return "finto", ""
    for nome in ("photoroom", "claid", "finto", "nanobanana"):
        if k.lower().startswith(nome + ":"):
            return nome, k[len(nome) + 1:].strip()
    if k.startswith(("sk_pr_", "sandbox_sk_pr_")):
        return "photoroom", k
    return "claid", k


def _scelta() -> str:
    return (os.environ.get("FOTO_AI_FORNITORE") or "").strip().lower()


def attiva() -> bool:
    """15/12: le foto con l'AI sono state TOLTE dal titolare. Restano spente (pulsante del gestionale nascosto, strumenti
    di Jarvis tolti, nessuna chiamata a Google o Photoroom) finché non si mette FOTO_AI=on sul servizio. Il codice e il
    salone già generato restano: riaccenderle è cambiare questa sola variabile."""
    return (os.environ.get("FOTO_AI") or "off").strip().lower() in ("on", "1", "si", "sì", "true")


def provider_attivo() -> str | None:
    """Nome del fornitore attivo o None: senza chiave il pulsante "Migliora le foto" non compare.
    12/12: FOTO_AI_FORNITORE=nanobanana sceglie Nano Banana (serve GEMINI_API_KEY/GOOGLE_AI_KEY); senza FOTO_AI_KEY e
    con la sola chiave di Google si usa Nano Banana da solo."""
    if not attiva():
        return None
    nome, chiave = provider_da_chiave(_chiave())
    if _scelta() in ("nanobanana", "nano_banana", "gemini"):
        return "nanobanana" if (nome == "nanobanana" and chiave) or _chiave_gemini() else None
    if nome:
        return nome
    return "nanobanana" if _chiave_gemini() else None


def provider_scontorno():
    """Il fornitore che NON ridisegna (Photoroom, Claid, finto) dalla FOTO_AI_KEY, quando quello scelto è Nano Banana:
    serve per le maschere dei controllori e come ripiego. None se non c'è."""
    nome, chiave = provider_da_chiave(_chiave())
    if nome in (None, "nanobanana"):
        return None
    return crea_provider(nome, chiave)


# ------------------------------------------------------------------ utilità immagine (locali)
def _apri(jpeg: bytes):
    from .. import immagini_sicure  # noqa: F401  ondata4-sicurezza: limite ai pixel anche fuori dal sito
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
    # 14/12: una targa è larga e bassa (in pixel almeno ~1.8:1) e piccola nella foto: un riquadro alto e grosso copriva il
    # portellone invece della targa (Jaguar F-Pace). Meglio la targa scoperta che la foto rovinata.
    pw, ph = (x1 - x0) * w, (y1 - y0) * h
    if ph <= 0 or pw / ph < 1.8 or (x1 - x0) > 0.35 or (y1 - y0) > 0.12:
        log.warning("FOTO_AI targa: riquadro non credibile (%.0fx%.0f px), non la copro", pw, ph)
        return None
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

    URL_SCONTORNO = "https://sdk.photoroom.com/v1/segment"        # Remove Background API v1 (Basic)

    def campi(self, sfondo: dict, lato_ingresso: int, con_immagine: bool = False) -> dict:
        c = {"removeBackground": "true", "referenceBox": "originalImage", "outputSize": "originalImage",
             "lighting.mode": "ai.preserve-hue-and-saturation", "export.format": "jpeg"}
        if con_immagine:
            pass                                      # background.imageFile va nei file della richiesta
        elif sfondo.get("prompt"):
            c["background.prompt"] = sfondo["prompt"]
            if sfondo.get("seed") is not None:
                c["background.seed"] = str(int(sfondo["seed"]))
        else:
            c["background.color"] = sfondo["colore"].lstrip("#")
        if sfondo.get("salone"):
            c["shadow.mode"] = "ai.soft"              # ombra sul pavimento: tocca solo lo sfondo
        if lato_ingresso < LATO_4K:
            c["upscale.mode"] = "ai.fast"
        return c

    def _post(self, url: str, data: dict, files: dict):
        import httpx
        http = self.http or httpx.Client(timeout=TIMEOUT_S)
        try:
            r = http.post(url, headers={"x-api-key": self.chiave}, data=data, files=files)
        except Exception as e:
            raise Errore(f"rete: {type(e).__name__}") from None
        if r.status_code == 402:
            raise Errore("credito finito sul servizio foto", 402)
        if r.status_code in (401, 403):
            raise Errore("chiave del servizio foto non valida", r.status_code)
        if r.status_code >= 400:
            raise Errore(f"servizio foto: HTTP {r.status_code}", r.status_code)
        return r.content

    def migliora(self, jpeg: bytes, sfondo: dict) -> bytes:
        im = _apri(jpeg)
        if im.width * im.height > 1_000_000:          # l'upscale ai.fast accetta al massimo 1 Mpx in ingresso
            jpeg = _jpeg(im, 1150)
            im = _apri(jpeg)
        files = {"imageFile": ("foto.jpg", jpeg, "image/jpeg")}
        if sfondo.get("immagine"):                    # lo showroom salvato del salone: coerenza con le altre foto
            try:
                return self._post(self.URL, self.campi(sfondo, max(im.size), True),
                                  {**files, "background.imageFile": ("sfondo.jpg", sfondo["immagine"], "image/jpeg")})
            except Errore as e:
                if e.status != 400:
                    raise
                log.warning("FOTO_AI photoroom: sfondo come immagine non accettato, provo con il prompt")
        return self._post(self.URL, self.campi(sfondo, max(im.size)), files)

    def scontorna(self, jpeg: bytes) -> bytes:
        """Solo la maschera alfa (Remove Background Basic): stessa inquadratura dell'originale."""
        return self._post(self.URL_SCONTORNO, {"format": "png", "channels": "alpha", "size": "full", "crop": "false"},
                          {"image_file": ("foto.jpg", jpeg, "image/jpeg")})

    def genera_ambiente(self, prompt: str, seed: int, w: int = LATO_4K, h: int = 2880) -> bytes:
        """L'ambiente vuoto del salone (una volta per salone e stile): soggetto trasparente, sfondo dal prompt."""
        from PIL import Image
        vuoto = io.BytesIO()
        Image.new("RGBA", (64, 48), (0, 0, 0, 0)).save(vuoto, "PNG")
        return self._post(self.URL, {"removeBackground": "false", "background.prompt": prompt,
                                     "background.seed": str(int(seed)), "outputSize": f"{w}x{h}",
                                     "export.format": "jpeg"},
                          {"imageFile": ("vuoto.png", vuoto.getvalue(), "image/png")})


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
            # ondata4-sicurezza: l'indirizzo arriva dalla risposta del servizio: solo https pubblico, redirect controllati
            from .. import rete_sicura as RS
            f = RS.segui_redirect_sicuri(http, url)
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

    def scontorna(self, jpeg: bytes) -> bytes:
        """Maschera finta: un'ellisse nella parte bassa centrale (dove di solito sta l'auto)."""
        from PIL import Image, ImageDraw
        self.chiamate += 1
        w, h = _apri(jpeg).size
        m = Image.new("L", (w, h), 0)
        ImageDraw.Draw(m).ellipse((int(w * 0.15), int(h * 0.38), int(w * 0.85), int(h * 0.86)), fill=255)
        out = io.BytesIO()
        m.save(out, "PNG")
        return out.getvalue()


_MODELLI_ASSENTI: set = set()


def _motivo_google(r) -> str:
    """Il messaggio di errore di Google (stato + testo), corto: niente chiavi lì dentro."""
    try:
        e = (r.json() or {}).get("error") or {}
        return f"{e.get('status', '')} {str(e.get('message', ''))[:240]}".strip()
    except Exception:
        return (r.text or "")[:200]


class NanoBananaProvider(Provider):
    """Google Gemini immagini ("Nano Banana"): foto + istruzioni -> foto nuova, RIDISEGNATA dal modello. Per questo
    `ridisegna = True`: chi la usa passa SEMPRE da foto_controllori.migliora_controllata (mai pubblicata senza
    controllo). Non sa scontornare: le maschere le dà il fornitore di scontorno (o la segmentazione semplice)."""
    nome = "nanobanana"
    ridisegna = True
    URL = "https://generativelanguage.googleapis.com/v1beta/models/{modello}:generateContent"
    MODELLO = "gemini-nano-banana-3"                   # 14/12: Nano Banana 3 (uscito l'8/12/2026: modifica solo la parte
                                                       # scelta, il resto resta com'è) per tutte; se il modello non c'è
                                                       # (404) si passa da solo a Nano Banana Pro (RISERVA)
    RISERVA = ("gemini-3-pro-image",)
    MODELLO_COPERTINA = "gemini-nano-banana-3"         # 14/12: anche la copertina e lo showroom
    LATO_INGRESSO = 2048
    # $ per foto in uscita a 2K (pricing ai.google.dev letto il 12/12) + ~0,002 $ per la foto in ingresso
    COSTI = {"gemini-3.1-flash-image": 0.101, "gemini-3-pro-image": 0.134, "gemini-2.5-flash-image": 0.039,
             "gemini-3.1-flash-lite-image": 0.0336, "gemini-nano-banana-2.1": 0.0504,
             "gemini-nano-banana-3": 0.0504}
    COSTO_INGRESSO = 0.002

    def __init__(self, chiave: str, http=None, modello: str | None = None, modello_copertina: str | None = None):
        self.chiave, self.http = chiave, http
        self.modello = modello or os.environ.get("NANOBANANA_MODELLO") or self.MODELLO
        self.modello_copertina = modello_copertina or os.environ.get("NANOBANANA_MODELLO_COPERTINA") or self.MODELLO_COPERTINA
        self.chiamate = 0

    def modello_per(self, copertina: bool = False) -> str:
        return self.modello_copertina if copertina else self.modello

    def costo(self, copertina: bool = False) -> float:
        return round(self.COSTI.get(self.modello_per(copertina), 0.134) + self.COSTO_INGRESSO, 4)

    def corpo(self, jpeg: bytes, prompt: str, riferimento: bytes | None = None, con_formato: bool = True) -> dict:
        import base64
        parti = [{"text": prompt}, {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(jpeg).decode()}}]
        if riferimento:
            parti.append({"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(riferimento).decode()}})
        gc = {"responseModalities": ["TEXT", "IMAGE"], "temperature": 0.1}
        if con_formato:
            gc["imageConfig"] = {"imageSize": "2K"}
        return {"contents": [{"role": "user", "parts": parti}], "generationConfig": gc}

    def _post(self, modello: str, corpo: dict):
        import httpx
        http = self.http or httpx.Client(timeout=TIMEOUT_S * 2)
        for m in (modello, *[x for x in self.RISERVA if x != modello]):
            if m in _MODELLI_ASSENTI:
                continue
            try:
                r = http.post(self.URL.format(modello=m), headers={"x-goog-api-key": self.chiave,
                                                                   "Content-Type": "application/json"}, json=corpo)
            except Exception as e:
                raise Errore(f"rete: {type(e).__name__}") from None
            if r.status_code == 404:              # modello non (ancora) disponibile per questa chiave: il prossimo
                _MODELLI_ASSENTI.add(m)
                log.warning("FOTO_AI Nano Banana: modello %s non disponibile, passo alla riserva", m)
                continue
            if r.status_code == 429:              # 14/12: quota del modello finita: si prova la riserva (quota a parte)
                log.warning("FOTO_AI Nano Banana 429 su %s: %s", m, _motivo_google(r))
                ultimo = r
                continue
            self.usato = m
            return r
        if 'ultimo' in locals():
            return ultimo
        raise Errore("Nano Banana: nessun modello disponibile per questa chiave", 404)

    PROMPT_MASCHERA = ("Create a SEGMENTATION MASK of this photo, same framing and aspect ratio: paint the car (body, "
                       "wheels, tyres, mirrors, antenna, spoiler, glass) solid pure white #FFFFFF and EVERYTHING else "
                       "(ground, sky, buildings, people, other vehicles, shadows) solid pure black #000000. No grey, no "
                       "outlines, no text, no other changes.")

    def maschera(self, jpeg: bytes) -> bytes:
        """14/12: la sagoma dell'auto (PNG in scala di grigi, bianco = auto) fatta da Nano Banana, per il ripiego senza
        Photoroom: l'auto si ricompone in locale coi suoi pixel VERI. Errore se la maschera non è credibile."""
        from PIL import Image
        orig = _apri(jpeg)
        for prompt in (self.PROMPT_MASCHERA, self.PROMPT_MASCHERA + " Only the single main car in the foreground is white."):
            m = Image.open(io.BytesIO(self.genera(jpeg, prompt))).convert("L").resize(orig.size, Image.LANCZOS)
            istog = m.histogram()
            tot = float(sum(istog)) or 1.0
            bianco = sum(istog[200:]) / tot
            nero = sum(istog[:56]) / tot
            if 0.03 <= bianco <= 0.9 and bianco + nero >= 0.9:       # davvero una maschera, con un'auto dentro
                m = m.point(lambda v: 255 if v >= 128 else 0)
                out = io.BytesIO()
                m.save(out, "PNG")
                return out.getvalue()
            log.warning("FOTO_AI Nano Banana: maschera non credibile (bianco %.2f, nero %.2f), riprovo", bianco, nero)
        raise Errore("Nano Banana: sagoma dell'auto non trovata")

    def genera(self, jpeg: bytes, prompt: str, copertina: bool = False, riferimento: bytes | None = None) -> bytes:
        """Una chiamata: la foto lavorata (bytes) o Errore. Con 400 si riprova una volta senza imageConfig."""
        import base64
        im = _apri(jpeg)
        if max(im.size) > self.LATO_INGRESSO:
            jpeg = _jpeg(im, self.LATO_INGRESSO, 92)
        if riferimento:
            riferimento = _jpeg(_apri(riferimento), 1536, 88)
        modello = self.modello_per(copertina)
        self.chiamate += 1
        r = self._post(modello, self.corpo(jpeg, prompt, riferimento))
        if r.status_code == 400 and "api key" not in (r.text or "").lower():
            r = self._post(modello, self.corpo(jpeg, prompt, riferimento, con_formato=False))
        if r.status_code in (401, 403) or (r.status_code == 400 and "api key" in (r.text or "").lower()):
            raise Errore("chiave di Google (Nano Banana) non valida", r.status_code)
        if r.status_code == 429:
            raise Errore("Nano Banana: troppe richieste o credito finito, riprova più tardi", 429)
        if r.status_code >= 500:
            raise Errore(f"Nano Banana non risponde (HTTP {r.status_code})", r.status_code)
        if r.status_code >= 400:
            raise Errore(f"Nano Banana: HTTP {r.status_code}", r.status_code)
        try:
            d = r.json()
        except Exception:
            raise Errore("Nano Banana: risposta non leggibile") from None
        for c in d.get("candidates") or []:
            for p in ((c.get("content") or {}).get("parts") or []):
                dati = (p.get("inlineData") or p.get("inline_data") or {}).get("data")
                if dati:
                    try:
                        return base64.b64decode(dati)
                    except Exception:
                        raise Errore("Nano Banana: foto non leggibile") from None
        blocco = (d.get("promptFeedback") or {}).get("blockReason")
        raise Errore("Nano Banana non ha restituito la foto" + (" (bloccata dai filtri)" if blocco else ""))

    def migliora(self, jpeg: bytes, sfondo: dict) -> bytes:
        return self.genera(jpeg, prompt_nanobanana(sfondo), riferimento=sfondo.get("immagine"))

    def genera_ambiente(self, prompt: str, seed: int, w: int = LATO_4K, h: int = 2880) -> bytes:
        """14/12: lo showroom vuoto del salone (una volta per salone e stile), dal solo testo, con Nano Banana Pro 4K:
        se il prompt lo chiede, l'insegna col nome del salone sulla parete di fondo."""
        import base64
        corpo = {"contents": [{"role": "user", "parts": [{"text": prompt + f" Photorealistic, 4:3, seed {int(seed)}."}]}],
                 "generationConfig": {"responseModalities": ["TEXT", "IMAGE"], "temperature": 0.4,
                                      "imageConfig": {"imageSize": "4K", "aspectRatio": "4:3"}}}
        self.chiamate += 1
        r = self._post(self.modello_copertina, corpo)
        if r.status_code == 400 and "api key" not in (r.text or "").lower():
            corpo["generationConfig"].pop("imageConfig", None)
            r = self._post(self.modello_copertina, corpo)
        if r.status_code >= 400:
            log.warning("FOTO_AI Nano Banana ambiente HTTP %s: %s", r.status_code, _motivo_google(r))
            raise Errore(f"Nano Banana: HTTP {r.status_code}", r.status_code)
        for c in (r.json().get("candidates") or []):
            for p in ((c.get("content") or {}).get("parts") or []):
                dati = (p.get("inlineData") or p.get("inline_data") or {}).get("data")
                if dati:
                    return base64.b64decode(dati)
        raise Errore("Nano Banana non ha restituito lo showroom")


# Cosa può fare Nano Banana (solo intorno all'auto) e il vincolo sull'auto, ripetuto in ogni richiesta.
USI_NANOBANANA = ("sfondo", "luce", "riflessi", "oggetti")
_NON_TOCCARE = ("DO NOT MODIFY THE CAR IN ANY WAY. The car's shape, body panels, paint colour and finish, wheels and rims "
                "(design, spokes, size, tyres), headlights, tail lights, grille, badges, mirrors, windows, stickers, "
                "number plate, every dent, scratch, chip, rust spot and sign of wear, the interior and the mileage shown "
                "on the dashboard must stay EXACTLY as they are in the input photo, pixel for pixel. Do not repair, "
                "clean, polish, retouch, sharpen, restyle or 'improve' the car. Do not move, rotate, resize or crop the "
                "car, do not change the camera angle or the framing. Keep the same image proportions. Do not add text, "
                "logos or watermarks to the car or to the photo (the only text allowed is the dealership sign already "
                "on the wall of the reference environment). (Italiano: non modificare l'auto: forma, colore, cerchi, fari, carrozzeria, danni, "
                "graffi, adesivi, interni, km sul cruscotto devono restare identici.)")


def prompt_nanobanana(sfondo: dict | None = None, livello: int = 0, usi=None) -> str:
    """Il prompt per Nano Banana. livello 0 = normale; 1 = più severo; 2 = solo lo sfondo (niente luce né riflessi).
    Lo sfondo descrive SOLO l'ambiente (mai l'auto)."""
    sfondo = sfondo or SFONDI["showroom"]
    usi = [u for u in (usi or USI_NANOBANANA) if u in USI_NANOBANANA]
    if livello >= 2:
        usi = ["sfondo"]
    amb = sfondo.get("prompt") or f"a clean seamless studio background, plain colour {sfondo.get('colore', '#E9E8E4')}"
    cosa = ["This is a photo of a used car for sale. Edit ONLY what is around the car."]
    if "sfondo" in usi:
        if sfondo.get("immagine"):
            cosa.append("Replace the background behind the car with the environment shown in the SECOND image "
                        f"({amb}), keeping the car exactly where it is, with a natural soft contact shadow on the floor."
                        + (" Keep the dealership name sign on the wall exactly as it appears in the SECOND image (same "
                           "letters and spelling), visible above or behind the car, never covering the car."
                           if sfondo.get("insegna") else ""))
        else:
            cosa.append(f"Replace the background behind the car with: {amb}. Keep the car exactly where it is, with a "
                        "natural soft contact shadow on the floor.")
    if "oggetti" in usi:
        cosa.append("Remove distracting objects from the BACKGROUND only (bins, cones, people, other cars, signs, "
                    "cables). Never remove anything that is on or part of the car.")
    if "luce" in usi:
        cosa.append("Correct the overall exposure and white balance of the whole photo gently, so the colours look "
                    "true to life: the car's real paint colour must not change.")
    if "riflessi" in usi:
        cosa.append("Reduce distracting reflections of the old surroundings on the glass and paint only where needed, "
                    "without changing the car's surface, colour or any defect.")
    cosa.append(_NON_TOCCARE)
    if livello >= 1:
        cosa.append("STRICT MODE: a previous attempt changed the car and was rejected by an inspector. Copy the car "
                    "region from the input image unchanged; if in doubt, change less. Any change to the car, even an "
                    "improvement such as a removed scratch, is a failure.")
    cosa.append("If the photo shows the interior of the car, return it unchanged.")
    return " ".join(cosa)


def crea_provider(nome: str | None = None, chiave: str | None = None) -> Provider | None:
    if not attiva():                                  # 15/12: foto con l'AI tolte (FOTO_AI=on per riaccenderle)
        return None
    if nome is None:
        nome = provider_attivo()
        n2, k2 = provider_da_chiave(_chiave())
        chiave = k2 if n2 == nome else _chiave_gemini()
    if nome == "nanobanana":
        k = chiave or _chiave_gemini()
        return NanoBananaProvider(k) if k else None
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
    if getattr(p, "ridisegna", False):                # Nano Banana: mai senza controllori (foto_controllori)
        from . import foto_controllori as FC
        r = FC.migliora_controllata(jpeg, p, sf, box_targa=box_targa, testo_targa=testo_targa, logo=logo,
                                    lato_finale=lato_finale)
        if not r.get("jpeg"):
            raise Errore(r.get("motivo") or "foto non accettata dai controllori: resta l'originale")
        return r["jpeg"]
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


# ------------------------------------------------------------------ modo risparmio (29/11)
def impronta_foto(b: bytes) -> str:
    """Impronta dei byte: la stessa foto (anche ricaricata) ha la stessa impronta e non si paga due volte."""
    return hashlib.sha256(b or b"").hexdigest()


def sa_scontornare(p) -> bool:
    """True per i fornitori del modo risparmio (Photoroom, finto); Claid resta com'era."""
    return p is not None and callable(getattr(p, "scontorna", None))


class CacheNulla:
    def leggi(self, chiave):
        return None

    def scrivi(self, chiave, contenuto, info=None):
        pass


class CacheMemoria(CacheNulla):
    def __init__(self):
        self.d = {}

    def leggi(self, chiave):
        return self.d.get(chiave)

    def scrivi(self, chiave, contenuto, info=None):
        self.d[chiave] = (contenuto, info or {})


class CacheDB(CacheNulla):
    """Tabella gestionale_foto_ai_cache (migrazione 073). Un errore della cache non ferma mai il lavoro."""

    def __init__(self, conn):
        self.conn = conn

    def leggi(self, chiave):
        try:
            r = self.conn.execute("SELECT contenuto, info FROM gestionale_foto_ai_cache WHERE chiave=%s AND "
                                  "creato > now() - make_interval(days => %s)", (chiave, FOTO_CACHE_GIORNI)).fetchone()
        except Exception as e:
            log.warning("FOTO_AI cache non leggibile: %s", type(e).__name__)
            self._indietro()
            return None
        if not r:
            return None
        info = r.get("info")
        if isinstance(info, str):
            try:
                info = json.loads(info)
            except ValueError:
                info = {}
        c = r["contenuto"]
        return (bytes(c) if isinstance(c, (memoryview, bytearray)) else c), (info or {})

    def scrivi(self, chiave, contenuto, info=None):
        try:
            self.conn.execute("INSERT INTO gestionale_foto_ai_cache (chiave, contenuto, info) VALUES (%s,%s,%s::jsonb) "
                              "ON CONFLICT (chiave) DO UPDATE SET contenuto=EXCLUDED.contenuto, info=EXCLUDED.info, "
                              "creato=now()", (chiave, contenuto, json.dumps(info or {}, ensure_ascii=False)))
            if random.random() < 0.02:
                self.conn.execute("DELETE FROM gestionale_foto_ai_cache WHERE creato < now() - make_interval(days => %s)",
                                  (FOTO_CACHE_GIORNI,))
            self.conn.commit()
        except Exception as e:
            log.warning("FOTO_AI cache non scritta: %s", type(e).__name__)
            self._indietro()

    def _indietro(self):
        try:
            self.conn.rollback()
        except Exception:
            pass


# ------------------------------------------------------------------ showroom di lusso del salone
_SENZA = ", wide view at low eye level, no cars, no vehicles, no people, no text, no logos"
STILI = {
    "marmo": {"nome": "Marmo chiaro", "parete": (238, 235, 230), "pavimento": (228, 225, 220), "trama": "marmo",
              "prompt": "empty luxury car showroom, polished light marble floor with soft grey veins, warm white walls"},
    "cemento_scuro": {"nome": "Cemento lucido scuro", "parete": (74, 76, 80), "pavimento": (56, 58, 62), "trama": "lucido",
                      "prompt": "empty luxury car showroom, dark polished concrete floor with glossy reflections, "
                                "charcoal walls"},
    "parquet": {"nome": "Parquet caldo", "parete": (234, 228, 218), "pavimento": (156, 112, 76), "trama": "parquet",
                "prompt": "empty boutique car showroom, warm oak parquet floor, cream walls"},
    "studio_nero": {"nome": "Studio nero con luci a strisce", "parete": (24, 25, 28), "pavimento": (34, 35, 38),
                    "trama": "strisce", "prompt": "empty black car photo studio, glossy black floor, long horizontal LED "
                                                  "light strips on the walls"},
    "vetrato": {"nome": "Showroom vetrato", "parete": (226, 232, 236), "pavimento": (204, 206, 208), "trama": "vetrate",
                "prompt": "empty modern glass car showroom, floor-to-ceiling windows with soft daylight, light grey "
                          "stone floor"},
    "studio_bianco": {"nome": "Studio bianco", "parete": (246, 246, 244), "pavimento": (234, 234, 232), "trama": None,
                      "prompt": "empty seamless white infinity cove car photo studio, soft diffused light"},
    "pietra_calda": {"nome": "Pietra calda", "parete": (228, 220, 206), "pavimento": (198, 186, 166),
                     "trama": "piastrelle", "prompt": "empty luxury car showroom, large warm beige stone tiles floor, "
                                                      "travertine walls"},
}


def seme_salone(dealer_id, giro: int = 0) -> int:
    return int(hashlib.sha256(f"scovo-showroom:{dealer_id}:{int(giro)}".encode()).hexdigest()[:12], 16)


def stile_salone(dealer_id, stile: str | None = None, giro: int = 0) -> dict:
    """Ambiente del salone, deterministico: stesso commerciante → stesso ambiente su tutte le sue auto; commercianti
    diversi → semi diversi, quindi stile e/o varianti di colore, luce e trama diversi."""
    s = seme_salone(dealer_id, giro)
    rnd = random.Random(s)
    chiavi = list(STILI)
    k = stile if stile in STILI else chiavi[s % len(chiavi)]
    b = STILI[k]
    calore, luce, luce_x, trama_f = rnd.uniform(-1, 1), rnd.uniform(0.93, 1.05), rnd.uniform(0.25, 0.75), rnd.uniform(0.8, 1.25)

    def tinta(c):
        t = 7 * calore
        return tuple(max(0, min(255, int(round(v * luce + d)))) for v, d in zip(c, (t, t * 0.3, -t)))

    caldo = "warm" if calore > 0.33 else "cool" if calore < -0.33 else "neutral"
    verso = "left" if luce_x < 0.42 else "right" if luce_x > 0.58 else "above"
    parete = tinta(b["parete"])
    return {"stile": k, "nome": b["nome"], "giro": int(giro), "seme": s, "seed": s % 2_147_483_647, "salone": True,
            "parete": parete, "pavimento": tinta(b["pavimento"]), "trama": b["trama"], "luce_x": luce_x,
            "trama_f": trama_f, "colore": "#%02X%02X%02X" % parete,
            "prompt": f"{b['prompt']}, {caldo} soft lighting from the {verso}{_SENZA}", "chiave": f"{k}:{s:x}"}


def ambiente_semplice(chiave: str) -> dict:
    """Gli sfondi semplici (bianco, grigio, antracite, showroom generico) come ambiente per la composizione locale."""
    sf = SFONDI.get(chiave) or SFONDI["showroom"]
    c = sf["colore"].lstrip("#")
    rgb = tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    return {"stile": chiave, "nome": sf["nome"], "seme": 0, "parete": rgb, "pavimento": tuple(int(v * 0.95) for v in rgb),
            "trama": None, "luce_x": 0.5, "trama_f": 1.0, "colore": sf["colore"], "prompt": sf.get("prompt"),
            "chiave": f"semplice:{chiave}"}


def disegna_ambiente(amb: dict, w: int, h: int, orizzonte: float = 0.55):
    """Lo showroom disegnato in codice: parete, pavimento con sfumatura, raccordo morbido, luce e trama dello stile."""
    import numpy as np
    from PIL import Image
    y = ((np.arange(h, dtype=np.float32) + 0.5) / h)[:, None]
    x = ((np.arange(w, dtype=np.float32) + 0.5) / w)[None, :]
    o, lx, tf = float(orizzonte), float(amb.get("luce_x", 0.5)), float(amb.get("trama_f", 1.0))
    fase = (amb.get("seme") or 0) % 1000 / 159.0
    pav = np.clip((y - o) / 0.025 + 0.5, 0, 1)                               # 0 parete, 1 pavimento (raccordo)
    t = np.clip((y - o) / max(0.05, 1 - o), 0, 1)                            # profondità del pavimento
    f_par = 0.86 + 0.18 * np.exp(-(((x - lx) / 0.45) ** 2 + ((y - o * 0.6) / 0.6) ** 2))
    f_pav = (1.04 - 0.16 * t) * (0.90 + 0.12 * np.exp(-((x - lx) / 0.6) ** 2))
    extra_par = np.zeros((h, w), np.float32)
    extra_pav = np.zeros((h, w), np.float32)
    z = 1.0 / (t + 0.04)
    xw = (x - 0.5) * z
    trama = amb.get("trama")
    vicino = np.clip(t * 5, 0, 1)                                            # niente trama fitta sull'orizzonte
    if trama == "marmo":
        v = np.sin(xw * 9 * tf + 2.4 * np.sin(z * 2.3 * tf + xw * 3 + fase) + fase)
        vena = np.exp(-(v / 0.06) ** 2) * 0.07 * vicino
        f_pav = f_pav * (1 - vena)
    elif trama == "parquet":
        p = xw * 6 * tf
        q = p - np.floor(p)
        idx = np.floor(p)
        tono = 0.94 + 0.12 * ((np.sin(idx * 12.9898 + fase) * 43758.5453) % 1.0)
        f_pav = f_pav * (1 + (tono - 1) * vicino) * (1 - 0.14 * vicino * (np.minimum(q, 1 - q) / (6 * tf) / z < 0.0012))
    elif trama == "piastrelle":
        a = xw * 1.6 * tf
        b = z * 1.2 * tf
        qa, qb = a - np.floor(a), b - np.floor(b)
        righe = (np.minimum(qa, 1 - qa) / (1.6 * tf) / z < 0.0012) | (np.minimum(qb, 1 - qb) < 0.02 * (1 + t))
        f_pav = f_pav * (1 - 0.07 * vicino * righe)
    elif trama == "strisce":
        n = 3 + int(tf * 2)
        lato = np.clip(1 - np.abs(x - 0.5) / 0.42, 0, 1) ** 0.3
        for i in range(n):
            yi = 0.08 + (o - 0.18) * i / max(1, n - 1)
            extra_par += 0.85 * np.exp(-((y - yi) / 0.005) ** 2) * lato + 0.12 * np.exp(-((y - yi) / 0.03) ** 2) * lato
            extra_pav += 0.18 * np.exp(-((y - (2 * o - yi)) / 0.02) ** 2) * lato
    elif trama == "vetrate":
        p = x * 6 * tf + fase
        q = p - np.floor(p)
        f_par = f_par * (1 - 0.35 * (np.minimum(q, 1 - q) < 0.012)) * (1 + 0.06 * (1 - y))
    elif trama == "lucido":
        extra_pav += 0.10 * np.exp(-((x - lx) / 0.15) ** 2) * np.exp(-(t / 0.5) ** 2)
    par = np.array(amb["parete"], np.float32)
    pv = np.array(amb["pavimento"], np.float32)
    img = par * f_par[..., None] * (1 - pav[..., None]) + pv * f_pav[..., None] * pav[..., None]
    img += (255 * (extra_par * (1 - pav) + extra_pav * pav))[..., None]        # luci: si sommano, anche sul nero
    rng = np.random.default_rng(int(amb.get("seme") or 0) % (2 ** 32))
    img += rng.uniform(-0.6, 0.6, size=(h, w, 1)).astype(np.float32)           # niente bande nelle sfumature
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB")


def anteprima_ambiente(amb: dict, w: int = 960, h: int = 600) -> bytes:
    if amb.get("immagine"):
        return _jpeg(_copri_area(_apri(amb["immagine"]), (w, h)))
    return _jpeg(disegna_ambiente(amb, w, h, 0.58))


def _copri_area(im, size):
    """Ridimensiona e ritaglia al centro per riempire `size` (come CSS cover)."""
    from PIL import Image
    w, h = size
    k = max(w / im.width, h / im.height)
    r = im.resize((max(w, round(im.width * k)), max(h, round(im.height * k))), Image.LANCZOS)
    x0, y0 = (r.width - w) // 2, (r.height - h) // 2
    return r.crop((x0, y0, x0 + w, y0 + h))


def _immagine_credibile(b: bytes) -> bool:
    try:
        from PIL import ImageStat
        im = _apri(b)
        return min(im.size) >= 1000 and ImageStat.Stat(im.convert("L")).stddev[0] > 3
    except Exception:
        return False


INSEGNA_SALONE = os.environ.get("FOTO_INSEGNA_SALONE", "1") == "1"


def nome_salone(conn, dealer_id: int) -> str:
    """Il nome del salone per l'insegna (pulito: lettere, numeri, spazi, & . - ', al massimo 32 caratteri)."""
    try:
        r = conn.execute("SELECT nome FROM gestionale_saloni WHERE dealer_id=%s", (dealer_id,)).fetchone()
        n = (r or {}).get("nome")
        if not n:
            r = conn.execute("SELECT name FROM dealers WHERE id=%s", (dealer_id,)).fetchone()
            n = (r or {}).get("name")
    except Exception:
        conn.rollback()
        return ""
    import re as _re
    n = _re.sub(r"[^\w &.'-]", "", str(n or ""), flags=_re.U).strip()[:32]
    return n.upper()


def ambiente_salone(conn, dealer_id: int, provider=None) -> dict:
    """Lo showroom del salone (tabella gestionale_sfondi_salone). La prima volta, con SFONDO_SALONE_DAL_FORNITORE e un
    fornitore che lo sa fare, UNA chiamata genera l'ambiente 4K (salvato: "costo_usd" nel risultato); se non riesce si
    disegna in locale e non si riprova fino al prossimo cambio di stile."""
    r = conn.execute("SELECT stile, giro, contenuto, da FROM gestionale_sfondi_salone WHERE dealer_id=%s",
                     (dealer_id,)).fetchone()
    if not r:
        amb = stile_salone(dealer_id)
        conn.execute("INSERT INTO gestionale_sfondi_salone (dealer_id, stile, giro) VALUES (%s,%s,0) "
                     "ON CONFLICT (dealer_id) DO NOTHING", (dealer_id, amb["stile"]))
        conn.commit()
        contenuto, da = None, None
    else:
        amb = stile_salone(dealer_id, r["stile"], r["giro"])
        contenuto, da = r.get("contenuto"), r.get("da")
    amb["costo_usd"] = 0.0
    nome = nome_salone(conn, dealer_id) if INSEGNA_SALONE else ""
    if nome:                    # 14/12: il salone di lusso col nome del cliente sulla parete di fondo
        amb["insegna"] = nome
        amb["prompt"] = amb["prompt"].replace(", no text, no logos", "") + (
            f", on the back wall a large elegant backlit brushed-metal sign that reads exactly \"{nome}\" "
            "(correct spelling, capital letters), centred high on the wall, nothing else written anywhere")
    if contenuto:
        amb["immagine"] = bytes(contenuto)
        amb["da"] = "fornitore"
    elif da is None and SFONDO_SALONE_DAL_FORNITORE and callable(getattr(provider, "genera_ambiente", None)):
        try:
            img = provider.genera_ambiente(amb["prompt"], amb["seed"])
            if not _immagine_credibile(img):
                raise Errore("ambiente non credibile")
            img = _jpeg(_apri(img), LATO_4K, 90)
            conn.execute("UPDATE gestionale_sfondi_salone SET contenuto=%s, da='fornitore', aggiornato=now() "
                         "WHERE dealer_id=%s", (img, dealer_id))
            amb.update(immagine=img, da="fornitore", costo_usd=COSTO_USD["completa"])
            log.info("FOTO_AI ambiente del salone generato dal fornitore: costo_usd %.2f", COSTO_USD["completa"])
        except Exception as e:
            log.warning("FOTO_AI ambiente del salone non generato (%s): lo disegno in locale",
                        e.motivo if isinstance(e, Errore) else type(e).__name__)
            conn.execute("UPDATE gestionale_sfondi_salone SET da='locale', aggiornato=now() WHERE dealer_id=%s",
                         (dealer_id,))
            amb["da"] = "locale"
        conn.commit()
    else:
        amb["da"] = "locale"
    amb["chiave"] = f"{amb['chiave']}:{amb['da']}"
    return amb


def cambia_stile(conn, dealer_id: int, stile: str | None = None) -> dict:
    """Il commerciante cambia showroom: nuovo giro (nuove varianti) e, se non lo sceglie, uno stile diverso."""
    r = conn.execute("SELECT stile, giro FROM gestionale_sfondi_salone WHERE dealer_id=%s", (dealer_id,)).fetchone()
    giro = (r["giro"] + 1) if r else 1
    prima = r["stile"] if r else stile_salone(dealer_id)["stile"]
    if stile not in STILI:
        stile = stile_salone(dealer_id, None, giro)["stile"]
        if stile == prima:
            ch = list(STILI)
            stile = ch[(ch.index(prima) + 1) % len(ch)]
    conn.execute("INSERT INTO gestionale_sfondi_salone (dealer_id, stile, giro) VALUES (%s,%s,%s) ON CONFLICT (dealer_id) "
                 "DO UPDATE SET stile=EXCLUDED.stile, giro=EXCLUDED.giro, contenuto=NULL, da=NULL, aggiornato=now()",
                 (dealer_id, stile, giro))
    conn.commit()
    return stile_salone(dealer_id, stile, giro)


# ------------------------------------------------------------------ composizione locale (gratis)
def _maschera(png: bytes, size):
    from PIL import Image
    m = Image.open(io.BytesIO(png))
    if m.mode in ("RGBA", "LA") or (m.mode == "P" and "transparency" in m.info):
        m = m.convert("RGBA").getchannel("A")
    else:
        m = m.convert("L")
    if m.size != tuple(size):
        m = m.resize(tuple(size), Image.LANCZOS)
    return m


def _riquadro_auto(m):
    return m.point(lambda v: 255 if v > 128 else 0).getbbox()


def ombra_contatto(m, size):
    """Ombra morbida sotto l'auto, dalla sola maschera: sagoma schiacciata e sfocata + alone ampio. Solo sul pavimento."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
    bb = _riquadro_auto(m)
    s = Image.new("L", size, 0)
    if not bb:
        return s
    x0, y0, x1, y1 = bb
    bw, bh = x1 - x0, y1 - y0
    sil = m.crop(bb).resize((bw, max(2, int(bh * 0.08))))
    contatto = Image.new("L", size, 0)
    contatto.paste(sil, (x0, y1 - sil.height + max(1, int(bh * 0.03))))
    contatto = contatto.filter(ImageFilter.GaussianBlur(max(1.0, bh * 0.02))).point(lambda v: int(v * 0.75))
    alone = Image.new("L", size, 0)
    ImageDraw.Draw(alone).ellipse((x0 - bw * 0.03, y1 - bh * 0.05, x1 + bw * 0.03, y1 + bh * 0.07), fill=255)
    alone = alone.filter(ImageFilter.GaussianBlur(max(1.0, bh * 0.05))).point(lambda v: int(v * 0.45))
    return ImageChops.lighter(contatto, alone)


def componi(orig, m, amb: dict):
    """Auto ORIGINALE (pixel identici dove la maschera è piena) sopra lo showroom, con l'ombra sotto. Stessa
    dimensione e posizione dell'originale."""
    from PIL import Image
    bb = _riquadro_auto(m)
    if not bb:
        raise Errore("auto non trovata nella foto")
    w, h = orig.size
    orizzonte = max(0.3, min(0.75, (bb[1] + 0.45 * (bb[3] - bb[1])) / h))
    sfondo = _copri_area(_apri(amb["immagine"]), (w, h)) if amb.get("immagine") else disegna_ambiente(amb, w, h, orizzonte)
    ombra = ombra_contatto(m, (w, h)).point(lambda v: int(v * 0.6))
    sfondo = Image.composite(Image.new("RGB", (w, h), (0, 0, 0)), sfondo, ombra)
    return Image.composite(orig.convert("RGB"), sfondo, m)


def ricomponi_centrata(orig, m, amb: dict, rapporto: float = 4 / 3):
    """14/12: la foto RIFATTA nel salone: auto VERA (pixel identici, nessun ridimensionamento qui) al centro di una foto
    orizzontale 4:3, nella vista del salone, con l'ombra. L'inquadratura si sistema (auto centrata, spazio intorno);
    se nell'originale l'auto era tagliata da un lato, quel lato resta al bordo (non si inventa la parte che manca)."""
    from PIL import Image, ImageFilter
    bb = _riquadro_auto(m)
    if not bb:
        raise Errore("auto non trovata nella foto")
    x0, y0, x1, y1 = bb
    bw, bh = x1 - x0, y1 - y0
    if bw < 40 or bh < 30:
        raise Errore("auto troppo piccola nella foto")
    W, H = orig.size
    taglia_sx, taglia_dx = x0 <= 2, x1 >= W - 2
    taglia_su, taglia_giu = y0 <= 2, y1 >= H - 2
    cw = max(int(bw / 0.78), int(bh * 2.1 * rapporto))           # l'auto occupa ~78% della larghezza
    ch = int(cw / rapporto)
    if bh > ch * 0.62:                                            # auto alta (SUV, 3/4 stretto): più aria sopra
        ch = int(bh / 0.62)
        cw = int(ch * rapporto)
    if taglia_sx and not taglia_dx:
        px = 0
    elif taglia_dx and not taglia_sx:
        px = cw - bw
    else:
        px = (cw - bw) // 2
    py = ch - bh if taglia_giu else int(ch * 0.84) - bh           # ruote a ~84% dell'altezza
    py = max(0 if taglia_su else int(ch * 0.06), py)
    if amb.get("immagine"):
        sfondo = _copri_area(_apri(amb["immagine"]), (cw, ch))
    else:
        sfondo = disegna_ambiente(amb, cw, ch, max(0.3, min(0.75, (py + 0.45 * bh) / ch)))
    auto = orig.convert("RGB").crop(bb)
    ma = m.crop(bb)
    tela_m = Image.new("L", (cw, ch), 0)
    tela_m.paste(ma, (px, py))
    ombra = ombra_contatto(tela_m, (cw, ch)).point(lambda v: int(v * 0.6))
    sfondo = Image.composite(Image.new("RGB", (cw, ch), (0, 0, 0)), sfondo, ombra)
    bordo = ma.filter(ImageFilter.GaussianBlur(0.8))               # bordo morbido di un pixel, l'interno resta pieno
    bordo = Image.composite(ma, bordo, ma.point(lambda v: 255 if v >= 250 else 0))
    sfondo.paste(auto, (px, py), bordo)
    return sfondo, (px, py, bb)


def ingrandisci(im, lato: int = LATO_4K):
    """Ridimensionamento UNIFORME di tutta la foto fino a `lato` (Lanczos + nitidezza leggera, al massimo 4x).
    -> (immagine, nota): nota "4K da foto piccola" se serviva più del 2x."""
    from PIL import Image, ImageFilter
    w, h = im.size
    k = lato / max(w, h)
    nota = "4K da foto piccola" if k > 2 else None
    k = min(k, INGRANDIMENTO_MAX)
    if abs(k - 1) < 1e-3:
        return im, nota
    out = im.resize((max(1, round(w * k)), max(1, round(h * k))), Image.LANCZOS)
    if k > 1:
        out = out.filter(ImageFilter.UnsharpMask(radius=1.2, percent=35, threshold=2))
    return out, nota


# ------------------------------------------------------------------ controllo "auto identica"
CONTROLLO = {"ok": 0, "scartate": 0}


def _conta_controllo(ok: bool, motivo: str | None = None) -> None:
    CONTROLLO["ok" if ok else "scartate"] += 1
    log.info("FOTO_CONTROLLO ok=%d scartate=%d motivo=%s", CONTROLLO["ok"], CONTROLLO["scartate"], motivo or "-")


def _media_box(a, r: int):
    import numpy as np
    k = 2 * r + 1
    p = np.pad(a, r, mode="edge")
    c = np.pad(p.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    return (c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]) / (k * k)


def _ssim_mappa(a, b, r: int = 3):
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    ma, mb = _media_box(a, r), _media_box(b, r)
    saa = _media_box(a * a, r) - ma * ma
    sbb = _media_box(b * b, r) - mb * mb
    sab = _media_box(a * b, r) - ma * mb
    return ((2 * ma * mb + c1) * (2 * sab + c2)) / ((ma * ma + mb * mb + c1) * (saa + sbb + c2))


def _lab(rgb):
    import numpy as np
    c = rgb / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    xyz = c @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]], np.float64)
    xyz = xyz / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def controlla_identica(orig, m_orig, lavorata, m_lav=None, soglie: dict | None = None) -> dict:
    """Confronta l'auto dell'originale e della foto lavorata, riportate alla stessa scala (LATO_CONTROLLO), dentro la
    maschera: IoU delle maschere (forma e posizione), SSIM della luminanza (media e minimo per riquadro di 16 px: un
    graffio cancellato abbassa il suo riquadro), Delta E medio (CIE76). {"ok", "ssim", "ssim_blocco", "iou",
    "delta_e", "motivo", "testo"}."""
    import numpy as np
    from PIL import Image, ImageFilter
    s = {**SOGLIE_CONTROLLO, **(soglie or {})}
    w, h = orig.size

    def esito(motivo, **misure):
        ok = motivo is None
        return {"ok": ok, **misure, "motivo": motivo,
                "testo": "Auto verificata identica" if ok else f"Scartata: {motivo}"}

    if abs(lavorata.width / lavorata.height - w / h) > 0.02:
        return esito("inquadratura diversa dall'originale")
    k = min(1.0, LATO_CONTROLLO / max(w, h))
    size = (max(16, round(w * k)), max(16, round(h * k)))
    a = np.asarray(orig.convert("RGB").resize(size, Image.BOX), np.float64)
    b = np.asarray(lavorata.convert("RGB").resize(size, Image.BOX), np.float64)
    mo_i = m_orig.resize(size, Image.BILINEAR)
    mp_i = (m_lav or m_orig).resize(size, Image.BILINEAR)
    mo, mp = np.asarray(mo_i) > 127, np.asarray(mp_i) > 127
    iou = float((mo & mp).sum() / max(1, (mo | mp).sum()))
    core = (np.asarray(mo_i.filter(ImageFilter.MinFilter(7))) > 200) & (np.asarray(mp_i.filter(ImageFilter.MinFilter(7))) > 200)
    if core.sum() < 400:
        return esito("auto non trovata nella foto", iou=round(iou, 4))
    pesi = np.array([0.299, 0.587, 0.114])
    sm = _ssim_mappa(a @ pesi, b @ pesi)
    ssim = float(sm[core].mean())
    t = 16
    hh, ww = (core.shape[0] // t) * t, (core.shape[1] // t) * t
    ct = core[:hh, :ww].reshape(hh // t, t, ww // t, t).sum((1, 3))
    st = (sm * core)[:hh, :ww].reshape(hh // t, t, ww // t, t).sum((1, 3))
    validi = ct >= t * t * 0.5
    blocco = float((st[validi] / ct[validi]).min()) if validi.any() else ssim
    de = float(np.sqrt(((_lab(a) - _lab(b)) ** 2).sum(-1))[core].mean())
    misure = {"ssim": round(ssim, 4), "ssim_blocco": round(blocco, 4), "iou": round(iou, 4), "delta_e": round(de, 2)}
    if iou < s["iou"]:
        return esito("forma o posizione dell'auto diversa", **misure)
    if ssim < s["ssim"] or blocco < s["ssim_blocco"]:
        return esito("dettagli dell'auto cambiati", **misure)
    if de > s["delta_e"]:
        return esito("colore dell'auto cambiato", **misure)
    return esito(None, **misure)


# ------------------------------------------------------------------ una foto in modo risparmio
def lavora_foto(jpeg: bytes, modo: str, ambiente: dict, provider: Provider, cache=None, box_targa=None,
                testo_targa: str | None = None, logo: bytes | None = None, lato_finale: int = LATO_4K) -> dict:
    """modo "completa" (copertina: Plus + controllo, se non passa ricomposta in locale) o "scontorno" (solo maschera
    Basic + composizione locale). Solleva Errore se la foto non si può accettare: chi chiama tiene l'originale.
    -> {"jpeg", "modo", "costo_usd", "chiamate", "da_cache", "controllo", "nota", "coperta"}"""
    cache = cache or CacheNulla()
    orig = _apri(jpeg)
    h = impronta_foto(jpeg)
    chiamate = {"completa": 0, "scontorno": 0}
    da_cache = 0
    copri_k = impronta_foto(json.dumps([box_targa, testo_targa, impronta_foto(logo) if logo else None,
                                        lato_finale]).encode())[:16]
    k_c = f"completa:{provider.nome}:{ambiente.get('chiave', '-')}:{copri_k}:{h}"
    if modo == "completa":
        c = cache.leggi(k_c)
        if c:
            info = c[1] or {}
            return {"jpeg": c[0], "modo": "completa", "costo_usd": 0.0, "chiamate": chiamate, "da_cache": 1,
                    "controllo": info.get("controllo"), "nota": info.get("nota"), "coperta": bool(info.get("coperta"))}
    k_m = f"maschera:{provider.nome}:{h}"
    c = cache.leggi(k_m)
    if c:
        mpng = c[0]
        da_cache += 1
    else:
        mpng = provider.scontorna(jpeg)
        chiamate["scontorno"] += 1
        cache.scrivi(k_m, mpng, {"tipo": "maschera"})
    m = _maschera(mpng, orig.size)
    finale, controllo, note, modo_finale = None, None, [], "scontorno"
    if modo == "completa":
        try:
            p = _apri(provider.migliora(jpeg, ambiente))
            chiamate["completa"] += 1
            mp = _maschera(provider.scontorna(_jpeg(p, max(orig.size))), p.size)
            chiamate["scontorno"] += 1
            controllo = controlla_identica(orig, m, p, mp)
        except Errore as e:
            log.warning("FOTO_AI copertina dal fornitore non riuscita: %s", e.motivo)
            controllo, p = {"ok": False, "motivo": "servizio foto non riuscito"}, None
        except Exception as e:
            log.warning("FOTO_AI copertina dal fornitore non leggibile: %s", type(e).__name__)
            controllo, p = {"ok": False, "motivo": "risultato non leggibile"}, None
        if controllo["ok"]:
            finale, n = ingrandisci(p, lato_finale)
            modo_finale = "completa"
            if n:
                note.append(n)
        else:
            if p is not None:
                _conta_controllo(False, controllo.get("motivo"))
            note.append(f"Copertina ricomposta in locale ({controllo.get('motivo')}): l'auto resta quella vera")
    if finale is None:
        comp = componi(orig, m, ambiente)
        finale, n = ingrandisci(comp, lato_finale)
        if n:
            note.append(n)
        controllo = controlla_identica(orig, m, finale)
        if not controllo["ok"]:
            _conta_controllo(False, controllo.get("motivo"))
            raise Errore(f"controllo auto identica non superato ({controllo.get('motivo')}): resta l'originale")
    _conta_controllo(True)
    out = _jpeg(finale, None, 90)
    coperta = False
    if box_targa:
        c2 = copri_targa(out, box_targa, testo_targa, logo)
        coperta, out = c2 is not out and c2 != out, c2
    costo = round(sum(COSTO_USD[k] * v for k, v in chiamate.items()), 4)
    info = {"modo": modo_finale, "costo_usd": costo, "chiamate": chiamate, "da_cache": da_cache,
            "controllo": controllo, "nota": "; ".join(note) or None, "coperta": coperta}
    if modo_finale == "completa":
        cache.scrivi(k_c, out, info)
    log.info("FOTO_AI %s: foto %s, chiamate completa=%d scontorno=%d, da_cache=%d, costo_usd %.2f", provider.nome,
             modo_finale, chiamate["completa"], chiamate["scontorno"], da_cache, costo)
    return {**info, "jpeg": out}
