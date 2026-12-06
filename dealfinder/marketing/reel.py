"""6/12 (cliente: "fai i reel molto più animati, con le foto delle macchine, le voci di ElevenLabs e la musica"):
video verticali per Facebook/Instagram fatti SUL SERVER, perché la chiave della voce (ELEVENLABS_API_KEY, web/voce.py)
resta su Render e solo qui ci sono foto e internet.

REEL_GIRO=<etichetta>[:<n>] sul web (una volta per etichetta): sceglie <n> (3) auto di PRIVATI del sito vicino a
Milano con il margine migliore, per ognuna:
  1. prende fino a 3 foto (web/foto.fetch_one, le stesse delle email);
  2. testo parlato con modello, anno, km, zona, prezzo, mercato, margine e il numero del cliente → voce.tts;
  3. musica di sottofondo generata qui (accordi + ritmo, nessun diritto d'autore), più bassa sotto la voce;
  4. 1080x1920, 30 fps: foto con zoom e movimento, testi che entrano, prezzi che contano, margine che "esplode",
     chiusura con logo e numero; tutto disegnato fotogramma per fotogramma (Pillow) e codificato con ffmpeg
     (imageio-ffmpeg, o ffmpeg di sistema).
Il video va nella tabella reel_video e si scarica da /reel/<token>.mp4 (token casuale, CORS per facebook.com, così il
browser del cliente può caricarlo sulla pagina). Nel log una riga REEL_PRONTO {json} con gli indirizzi. Mai dati del
venditore: niente numero, niente nome, niente link dell'annuncio.
"""
from __future__ import annotations

import io
import json
import logging
import math
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import wave

lg = logging.getLogger("scovo")

W, H, FPS = 1080, 1920, 30
TEL = os.environ.get("REEL_TELEFONO", "348 242 5633")
PROV_OK = {"MI", "MB", "BG", "CO", "LC", "VA", "LO", "PV", "CR", "BS", "NO"}
BLU = (10, 102, 255)
GIALLO = (255, 214, 10)
SQL_TAB = ("CREATE TABLE IF NOT EXISTS reel_video (id SERIAL PRIMARY KEY, token TEXT UNIQUE NOT NULL, etichetta TEXT, "
           "listing_id BIGINT, titolo TEXT, mp4 BYTEA NOT NULL, creato TIMESTAMPTZ DEFAULT now())")


# ---------------------------------------------------------------- scelta delle auto
def _prov(zona: str) -> str | None:
    m = re.search(r"\(([A-Z]{2})\)", zona or "")
    return m.group(1) if m else None


def _citta(zona: str) -> str:
    return (zona or "").split("(")[0].strip().title() or "Lombardia"


def scegli(items: list[dict], n: int = 3) -> list[dict]:
    """Auto di privati sul sito, buone, vicino a Milano, margine dal più alto; una per modello."""
    buone, visti = [], set()
    for it in items:
        pv = it.get("pv") or {}
        if it.get("commerciante") or it.get("commerciante_top"):
            continue
        if pv.get("categoria") not in ("opportunita", "candidato"):
            continue
        mg, M, p = pv.get("margine") or 0, pv.get("M") or 0, it.get("prezzo") or 0
        if mg < 1500 or not M or not p or p > 45000 or _prov(it.get("zona")) not in PROV_OK:
            continue
        buone.append(it)
    buone.sort(key=lambda it: -((it.get("pv") or {}).get("margine") or 0))
    out = []
    for it in buone:
        k = " ".join(str(it.get("nome") or "").lower().split()[:2])
        if k in visti:
            continue
        visti.add(k)
        out.append(it)
        if len(out) >= n:
            break
    return out


def _euro(n) -> str:
    return f"{int(round(n)):,}".replace(",", ".") + " €"


def _nome_breve(nome: str) -> str:
    parole = str(nome or "Auto").split()
    return " ".join(parole[:4])


def testo_voce(it: dict) -> str:
    pv = it.get("pv") or {}
    km = int(it.get("km") or 0)
    km_t = f"{round(km / 1000)} mila chilometri" if km >= 1000 else f"{km} chilometri"
    modello = " ".join(str(it.get("nome") or "auto").split()[:2])
    return (f"Commerciante, guarda questa. {modello}, del {it.get('anno')}, {km_t}, zona "
            f"{_citta(it.get('zona'))}. Il privato chiede {int(it.get('prezzo') or 0)} euro, sul mercato vale "
            f"{int(round(pv.get('M') or 0))} euro. Margine stimato: {int(round(pv.get('margine') or 0))} euro! "
            f"Ne troviamo così ogni giorno vicino al tuo salone. Chiama il {TEL.replace(' ', ' ')}.")


# ---------------------------------------------------------------- audio
def musica_wav(secondi: float, sr: int = 44100) -> bytes:
    """Base strumentale semplice e allegra (La- Fa Do Sol, 112 bpm): pad, basso, cassa e charleston. Nostra, senza
    diritti."""
    import numpy as np
    n = int(secondi * sr)
    t = np.arange(n) / sr
    bpm = 112.0
    beat = 60.0 / bpm
    accordi = [(220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (261.63, 329.63, 392.0), (196.0, 246.94, 293.66)]
    out = np.zeros(n)
    durata_acc = beat * 4
    for i in range(int(secondi / durata_acc) + 1):
        a, b = int(i * durata_acc * sr), min(n, int((i + 1) * durata_acc * sr))
        if a >= n:
            break
        tt = t[a:b] - t[a]
        env = np.minimum(1, tt / 0.08) * np.minimum(1, (durata_acc - tt) / 0.15)
        for f in accordi[i % 4]:
            out[a:b] += 0.10 * env * (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(2 * np.pi * 2 * f * tt))
        fb = accordi[i % 4][0] / 2
        for k in range(8):          # basso a crome
            s = a + int(k * beat / 2 * sr)
            e = min(b, s + int(beat / 2 * sr * 0.9))
            if s >= b:
                break
            ts = t[s:e] - t[s]
            out[s:e] += 0.22 * np.exp(-ts * 6) * np.sin(2 * np.pi * fb * ts)
    rng = np.random.default_rng(7)
    for k in range(int(secondi / beat) + 1):     # cassa su ogni battito, charleston in levare
        s = int(k * beat * sr)
        if s >= n:
            break
        e = min(n, s + int(0.25 * sr))
        ts = t[s:e] - t[s]
        out[s:e] += 0.5 * np.exp(-ts * 18) * np.sin(2 * np.pi * (120 * np.exp(-ts * 12) + 40) * ts)
        h = int((k + 0.5) * beat * sr)
        he = min(n, h + int(0.05 * sr))
        if h < n:
            out[h:he] += 0.06 * rng.standard_normal(he - h) * np.exp(-(t[h:he] - t[h]) * 60)
    fade = np.minimum(1, np.minimum(t / 0.5, (secondi - t) / 1.2))
    out = out * np.clip(fade, 0, 1)
    out = out / max(1e-6, np.abs(out).max()) * 0.8
    pcm = (out * 32767).astype("<i2")
    stereo = np.repeat(pcm[:, None], 2, axis=1)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(stereo.tobytes())
    return buf.getvalue()


def _ffmpeg() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        p = shutil.which("ffmpeg")
        if not p:
            raise RuntimeError("ffmpeg non disponibile")
        return p


def durata_audio(path: str) -> float:
    r = subprocess.run([_ffmpeg(), "-hide_banner", "-i", path], capture_output=True, text=True)
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0


# ---------------------------------------------------------------- disegno
def _font(peso: str, size: int):
    from PIL import ImageFont
    nomi = {"xb": ["Inter-ExtraBold.otf", "DejaVuSans-Bold.ttf"], "b": ["Inter-Bold.otf", "DejaVuSans-Bold.ttf"],
            "sb": ["Inter-SemiBold.otf", "DejaVuSans-Bold.ttf"], "m": ["Inter-Medium.otf", "DejaVuSans.ttf"]}[peso]
    cart = [os.path.join(os.path.dirname(__file__), "reel_asset"), "/usr/share/fonts/opentype/inter",
            "/usr/share/fonts/truetype/dejavu"]
    for c in cart:
        for nm in nomi:
            p = os.path.join(c, nm)
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
    try:
        return ImageFont.truetype("DejaVuSans-Bold.ttf", size)
    except Exception:
        return ImageFont.load_default(size)


_FC: dict = {}


def F(peso: str, size: int):
    k = (peso, size)
    if k not in _FC:
        _FC[k] = _font(peso, size)
    return _FC[k]


def ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def pop(x: float) -> float:
    """0→1 con un piccolo rimbalzo oltre 1."""
    x = max(0.0, min(1.0, x))
    return 1 + 2.7 * (x - 1) ** 3 + 1.7 * (x - 1) ** 2


def _cover(img, scala: float, dx: float, dy: float):
    """Foto che riempie 1080x1920, ingrandita di <scala> e spostata di dx,dy (frazioni)."""
    from PIL import Image
    iw, ih = img.size
    s = max(W / iw, H / ih) * scala
    nw, nh = int(iw * s), int(ih * s)
    im = img.resize((nw, nh), Image.BILINEAR)
    x = int((nw - W) / 2 + dx * (nw - W) / 2)
    y = int((nh - H) / 2 + dy * (nh - H) / 2)
    return im.crop((x, y, x + W, y + H))


def _sfumatura(alto: int = 0, basso: int = 230):
    from PIL import Image
    g = Image.new("L", (1, H))
    for y in range(H):
        v = 0
        if y > H * 0.45:
            v = int(basso * ((y - H * 0.45) / (H * 0.55)) ** 1.3)
        if y < H * 0.2 and alto:
            v = max(v, int(alto * (1 - y / (H * 0.2))))
        g.putpixel((0, y), v)
    return g.resize((W, H))


def _testo_c(d, y, txt, f, col, alpha=255, x=None, ombra=True):
    tw = d.textlength(txt, font=f)
    xx = (W - tw) / 2 if x is None else x
    if ombra:
        d.text((xx + 4, y + 5), txt, font=f, fill=(0, 0, 0, int(alpha * 0.55)))
    d.text((xx, y), txt, font=f, fill=col + (alpha,))
    return tw


def _wrap(d, txt, f, maxw):
    righe, r = [], ""
    for w in txt.split():
        t = (r + " " + w).strip()
        if d.textlength(t, font=f) <= maxw:
            r = t
        else:
            righe.append(r)
            r = w
    righe.append(r)
    return righe


class Reel:
    def __init__(self, it: dict, foto: list, logo=None, durata: float = 16.0):
        from PIL import Image
        self.it, self.pv = it, it.get("pv") or {}
        self.foto = [f.convert("RGB") for f in foto] or [Image.new("RGB", (W, H), BLU)]
        while len(self.foto) < 3:
            self.foto.append(self.foto[len(self.foto) % max(1, len(self.foto))])
        self.logo = logo
        self.D = max(14.0, durata)
        k = self.D / 16.0
        self.T = [0, 3.0 * k, 6.5 * k, 10.2 * k, 12.6 * k, self.D]     # inizio delle 5 scene
        from PIL import ImageFilter
        self.sfondo_sfocato = _cover(self.foto[2], 1.15, 0, 0).filter(ImageFilter.GaussianBlur(28))
        self.grad = _sfumatura(170, 235)

    def scena(self, t):
        for i in range(5):
            if t < self.T[i + 1]:
                return i, (t - self.T[i]) / (self.T[i + 1] - self.T[i]), t - self.T[i]
        return 4, 1.0, t - self.T[4]

    def frame(self, t):
        from PIL import Image, ImageDraw
        i, p, s = self.scena(t)
        if i <= 2:
            mov = [(1.05, 1.18, -0.6, 0.6, 0, 0), (1.15, 1.05, 0.5, -0.5, 0.2, -0.2), (1.08, 1.2, 0, 0, -0.4, 0.4)][i]
            sc = mov[0] + (mov[1] - mov[0]) * p
            base = _cover(self.foto[i], sc, mov[2] + (mov[3] - mov[2]) * p, mov[4] + (mov[5] - mov[4]) * p)
            nero = Image.new("RGB", (W, H), (0, 0, 0))
            base = Image.composite(nero, base, self.grad)
        elif i == 3:
            base = Image.blend(self.sfondo_sfocato, Image.new("RGB", (W, H), (5, 20, 60)), 0.45)
        else:
            base = Image.new("RGB", (W, H))
            dd = ImageDraw.Draw(base)
            for y in range(0, H, 4):
                q = y / H
                dd.rectangle([0, y, W, y + 4], fill=(int(5 + 5 * q), int(105 - 55 * q), int(250 - 80 * q)))
        im = base.convert("RGBA")
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        getattr(self, f"s{i}")(d, lay, p, s)
        # marchio in alto, sempre
        if i < 4:
            d.rounded_rectangle([40, 70, 40 + 330, 70 + 76], radius=38, fill=(10, 102, 255, 235))
            _testo_c(d, 86, "SKOVO", F("xb", 40), (255, 255, 255), x=40 + 38 + 52, ombra=False)
            if self.logo is not None:
                lay.alpha_composite(self.logo.resize((60, 60)), (40 + 18, 78))
        im.alpha_composite(lay)
        # lampo bianco tra una scena e l'altra
        for tc in self.T[1:5]:
            dt = t - tc
            if 0 <= dt < 0.18:
                im = Image.blend(im, Image.new("RGBA", (W, H), (255, 255, 255, 255)), 0.55 * (1 - dt / 0.18))
        # barra di avanzamento
        d2 = ImageDraw.Draw(im)
        d2.rectangle([0, H - 14, int(W * t / self.D), H], fill=GIALLO + (255,))
        return im.convert("RGB")

    # 0: gancio
    def s0(self, d, lay, p, s):
        a = ease(s / 0.5)
        x = int(-700 + 760 * ease(s / 0.55))
        d.rounded_rectangle([x, 1180, x + 700, 1280], radius=18, fill=GIALLO + (int(255 * a),))
        _testo_c(d, 1196, "AUTO DI PRIVATO", F("xb", 62), (20, 20, 20), int(255 * a), x=x + 40, ombra=False)
        b = ease((s - 0.35) / 0.5)
        y = int(1330 + 60 * (1 - b))
        sz = 132
        while sz > 70 and d.textlength("SOTTO PREZZO", font=F("xb", sz)) > W - 130:
            sz -= 6
        _testo_c(d, y, "SOTTO PREZZO", F("xb", sz), (255, 255, 255), int(255 * b), x=60)
        c = ease((s - 0.9) / 0.5)
        _testo_c(d, 1510, f"vicino a {_citta(self.it.get('zona'))}", F("sb", 60), (220, 232, 255), int(255 * c), x=64)

    # 1: l'auto
    def s1(self, d, lay, p, s):
        nome = _nome_breve(self.it.get("nome"))
        righe = _wrap(d, nome, F("xb", 96), W - 140)
        y = 1250
        for k, r in enumerate(righe[:2]):
            a = ease((s - 0.1 * k) / 0.45)
            _testo_c(d, y + int(50 * (1 - a)), r, F("xb", 96), (255, 255, 255), int(255 * a), x=64)
            y += 112
        dati = [f"{self.it.get('anno')}", f"{int(self.it.get('km') or 0):,} km".replace(",", "."),
                str(self.it.get("carb") or "").capitalize() or None, _citta(self.it.get("zona"))]
        x = 64
        y += 30
        for k, v in enumerate([v for v in dati if v]):
            a = ease((s - 0.45 - 0.18 * k) / 0.35)
            f = F("sb", 48)
            tw = d.textlength(v, font=f)
            if x + tw + 60 > W - 40:
                x, y = 64, y + 96
            d.rounded_rectangle([x, y + int(30 * (1 - a)), x + tw + 48, y + 78 + int(30 * (1 - a))], radius=39,
                                fill=(255, 255, 255, int(235 * a)))
            _testo_c(d, y + 12 + int(30 * (1 - a)), v, f, (15, 40, 90), int(255 * a), x=x + 24, ombra=False)
            x += tw + 72

    # 2: prezzi che contano
    def s2(self, d, lay, p, s):
        prezzo, M = self.it.get("prezzo") or 0, self.pv.get("M") or 0
        a = ease(s / 0.4)
        d.rounded_rectangle([50, 1130, W - 50, 1720], radius=46, fill=(255, 255, 255, int(238 * a)))
        _testo_c(d, 1175, "Il privato chiede", F("sb", 52), (90, 100, 120), int(255 * a), x=110, ombra=False)
        c1 = prezzo * ease((s - 0.2) / 0.9)
        _testo_c(d, 1240, _euro(c1), F("xb", 120), (20, 20, 30), int(255 * a), x=104, ombra=False)
        b = ease((s - 1.0) / 0.4)
        _testo_c(d, 1420, "Sul mercato vale", F("sb", 52), (90, 100, 120), int(255 * b), x=110, ombra=False)
        c2 = M * ease((s - 1.2) / 1.0)
        _testo_c(d, 1485, _euro(c2), F("xb", 120), BLU, int(255 * b), x=104, ombra=False)

    # 3: margine
    def s3(self, d, lay, p, s):
        from PIL import Image, ImageDraw
        a = ease(s / 0.3)
        _testo_c(d, 640, "MARGINE STIMATO", F("xb", 70), (255, 255, 255), int(255 * a))
        z = pop(s / 0.55)
        testo = "+" + _euro(self.pv.get("margine") or 0)
        f = F("xb", 210)
        tw = int(d.textlength(testo, font=f)) + 40
        tmp = Image.new("RGBA", (tw, 280), (0, 0, 0, 0))
        dt = ImageDraw.Draw(tmp)
        dt.text((24, 26), testo, font=f, fill=(0, 0, 0, 140))
        dt.text((20, 18), testo, font=f, fill=GIALLO + (255,))
        if tw > W - 40:
            tmp = tmp.resize((W - 40, int(280 * (W - 40) / tw)))
        sc = max(0.05, z)
        tmp = tmp.resize((max(1, int(tmp.width * sc)), max(1, int(tmp.height * sc))))
        lay.alpha_composite(tmp, ((W - tmp.width) // 2, 900 - tmp.height // 2 + 60))
        b = ease((s - 0.7) / 0.5)
        _testo_c(d, 1180, "già calcolato da noi", F("sb", 58), (225, 235, 255), int(255 * b))
        _testo_c(d, 1270, "truffe già scartate", F("sb", 58), (225, 235, 255), int(255 * ease((s - 1.0) / 0.5)))

    # 4: chiusura
    def s4(self, d, lay, p, s):
        if self.logo is not None:
            z = pop(s / 0.5)
            lg_ = self.logo.resize((max(1, int(300 * z)), max(1, int(300 * z))))
            lay.alpha_composite(lg_, ((W - lg_.width) // 2, 420 + (300 - lg_.height) // 2))
        a = ease((s - 0.25) / 0.45)
        for k, r in enumerate(["Ne troviamo così", "ogni giorno", "vicino al tuo salone"]):
            _testo_c(d, 820 + k * 104 + int(40 * (1 - a)), r, F("xb", 86), (255, 255, 255), int(255 * a))
        b = ease((s - 0.8) / 0.4)
        d.rounded_rectangle([170, 1180, W - 170, 1290], radius=55, fill=GIALLO + (int(255 * b),))
        _testo_c(d, 1200, "2 settimane gratis", F("xb", 62), (20, 20, 20), int(255 * b), ombra=False)
        c = ease((s - 1.1) / 0.4)
        puls = 1 + 0.04 * math.sin(s * 6)
        f = F("xb", int(120 * puls))
        _testo_c(d, 1380, TEL, f, (255, 255, 255), int(255 * c))
        _testo_c(d, 1540, "Chiama o scrivi su WhatsApp", F("sb", 50), (215, 228, 255), int(255 * c))


def _carica_logo():
    from PIL import Image
    for p in (os.path.join(os.path.dirname(__file__), "reel_asset", "logo.png"),
              os.path.join(os.path.dirname(__file__), "..", "web", "static", "icon-512.png")):
        if os.path.exists(p):
            try:
                return Image.open(p).convert("RGBA")
            except Exception:
                pass
    return None


def rendi(it: dict, foto_bytes: list[bytes], voce_mp3: bytes | None, out_path: str, logo=None) -> dict:
    """Video completo in out_path. voce_mp3 None = solo musica (prova)."""
    from PIL import Image
    tmp = tempfile.mkdtemp(prefix="reel_")
    try:
        foto = []
        for b in foto_bytes:
            try:
                foto.append(Image.open(io.BytesIO(b)))
            except Exception:
                pass
        dur_voce = 0.0
        vpath = None
        if voce_mp3:
            vpath = os.path.join(tmp, "voce.mp3")
            open(vpath, "wb").write(voce_mp3)
            dur_voce = durata_audio(vpath)
        D = max(15.0, dur_voce + 1.6)
        mpath = os.path.join(tmp, "musica.wav")
        open(mpath, "wb").write(musica_wav(D + 0.5))
        r = Reel(it, foto, logo if logo is not None else _carica_logo(), D)
        vid = os.path.join(tmp, "video.mp4")
        ff = _ffmpeg()
        enc = subprocess.Popen([ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                                "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                                "-pix_fmt", "yuv420p", vid], stdin=subprocess.PIPE)
        n = int(D * FPS)
        for k in range(n):
            enc.stdin.write(r.frame(k / FPS).tobytes())
        enc.stdin.close()
        if enc.wait() != 0:
            raise RuntimeError("codifica video non riuscita")
        if vpath:
            filtro = ("[1:a]volume=0.22[m];[2:a]adelay=500|500,volume=1.6[v];"
                      "[m][v]amix=inputs=2:duration=first:normalize=0[a]")
            cmd = [ff, "-y", "-loglevel", "error", "-i", vid, "-i", mpath, "-i", vpath, "-filter_complex", filtro,
                   "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest",
                   out_path + ".tmp.mp4"]
        else:
            cmd = [ff, "-y", "-loglevel", "error", "-i", vid, "-i", mpath, "-filter_complex", "[1:a]volume=0.5[a]",
                   "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest",
                   out_path + ".tmp.mp4"]
        subprocess.run(cmd, check=True)
        os.replace(out_path + ".tmp.mp4", out_path)
        return {"secondi": round(D, 1), "voce_s": round(dur_voce, 1), "foto": len(foto)}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- lavoro sul server
def lavoro(spec: str, items: list[dict], base_url: str) -> dict:
    from ..db import connect
    from ..web import foto as FT, voce
    parti = (spec or "").split(":")
    et = (parti[0] or "reel")[:30]
    n = int(parti[1]) if len(parti) > 1 and parti[1].isdigit() else 3
    scelte = scegli(items, n)
    esito = {"etichetta": et, "auto_buone": len(scelte), "voce": voce.provider("tts"), "video": []}
    with connect() as conn:
        conn.execute(SQL_TAB)
        conn.commit()
    for it in scelte:
        try:
            with connect() as conn:
                fb = [b for b in (FT.fetch_one(conn, it["id"], k) for k in range(3)) if b]
                conn.commit()
            mp3 = None
            if voce.provider("tts"):
                try:
                    mp3 = voce.tts(testo_voce(it))
                except Exception as e:
                    esito.setdefault("errori_voce", []).append(str(e)[:120])
            fd, path = tempfile.mkstemp(suffix=".mp4")
            os.close(fd)
            info = rendi(it, fb, mp3, path)
            dati = open(path, "rb").read()
            os.remove(path)
            tok = secrets.token_urlsafe(12)
            with connect() as conn:
                conn.execute("INSERT INTO reel_video (token, etichetta, listing_id, titolo, mp4) VALUES (%s,%s,%s,%s,%s)",
                             (tok, et, it["id"], _nome_breve(it.get("nome")), dati))
                conn.commit()
            esito["video"].append({"auto": _nome_breve(it.get("nome")), "margine": (it.get("pv") or {}).get("margine"),
                                   "zona": it.get("zona"), "url": f"{base_url}/reel/{tok}.mp4",
                                   "mb": round(len(dati) / 1e6, 1), **info})
        except Exception as e:
            esito["video"].append({"auto": _nome_breve(it.get("nome")), "errore": f"{type(e).__name__}: {str(e)[:160]}"})
    lg.warning("REEL_PRONTO %s", json.dumps(esito, ensure_ascii=False))
    return esito


def scarica(token: str) -> bytes | None:
    from ..db import connect
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,40}", token or ""):
        return None
    with connect() as conn:
        try:
            r = conn.execute("SELECT mp4 FROM reel_video WHERE token=%s", (token,)).fetchone()
        except Exception:
            return None
    return bytes(r["mp4"]) if r else None
