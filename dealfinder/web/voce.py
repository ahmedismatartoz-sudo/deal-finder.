"""Voce naturale per l'assistente: sintesi (testo → audio) e trascrizione (audio → testo).

La voce del telefono (speechSynthesis) suona robotica: se c'è una chiave di un servizio
di voce, il sito chiede l'audio al server e lo riproduce.

  OPENAI_API_KEY      voce gpt-4o-mini-tts (stessa famiglia di voci di ChatGPT) e trascrizione
  ELEVENLABS_API_KEY  voce ElevenLabs (molto naturale) e trascrizione Scribe

Variabili facoltative:
  VOCE_PROVIDER       "openai" o "elevenlabs" se ci sono tutte e due le chiavi
  VOCE_OPENAI         nome della voce OpenAI (predefinita "coral")
  VOCE_ISTRUZIONI     come deve parlare (tono, ritmo)
  ELEVENLABS_VOICE_ID voce ElevenLabs (predefinita una voce multilingue)
  ELEVENLABS_MODEL    modello ElevenLabs (predefinito eleven_flash_v2_5, il più veloce)

Senza chiavi il sito usa la voce e il riconoscimento del telefono, come prima.

12/12 (Skovo Studio): CARTESIA_API_KEY (voce sonic-3.5, voce scelta in VOCE_ID; trascrizione ink-whisper). La usa solo
Studio (provider_studio), il sito resta com'era.
"""
from __future__ import annotations

import hashlib
import logging
import os
from collections import OrderedDict

log = logging.getLogger("voce")

MAX_TESTO = 700
MAX_AUDIO = 4 * 1024 * 1024
ISTRUZIONI = ("Parla in italiano con pronuncia italiana naturale, come un collega commerciante d'auto di Milano "
              "al telefono: tono cordiale, sicuro e rilassato, ritmo vivace ma chiaro, pause naturali tra le frasi. "
              "Leggi i prezzi in euro in modo naturale.")
_cache: "OrderedDict[str, bytes]" = OrderedDict()


def provider(kind: str = "tts") -> str | None:
    want = (os.environ.get("VOCE_PROVIDER") or "").strip().lower()
    # 20/12: la chiave OpenAI serve alla voce nuova di Jarvis; il sito passa a OpenAI solo se VOCE_PROVIDER=openai
    have = [p for p, k in (("openai", "OPENAI_API_KEY"), ("elevenlabs", "ELEVENLABS_API_KEY"))
            if os.environ.get(k) and (p != "openai" or want == "openai")]
    if want in have:
        return want
    return have[0] if have else None


def provider_studio() -> str | None:
    """Studio: Cartesia se c'è la chiave (STUDIO_VOCE per scegliere), altrimenti come il sito."""
    want = (os.environ.get("STUDIO_VOCE") or "").strip().lower()
    chiavi = {"cartesia": "CARTESIA_API_KEY", "openai": "OPENAI_API_KEY", "elevenlabs": "ELEVENLABS_API_KEY"}
    if want in chiavi and os.environ.get(chiavi[want]):
        return want
    return "cartesia" if os.environ.get("CARTESIA_API_KEY") else provider()


CARTESIA_VOCE = "79693aee-1207-4771-a01e-20c393c89e6f"
CARTESIA_H = lambda: {"Authorization": "Bearer " + os.environ["CARTESIA_API_KEY"], "Cartesia-Version": "2026-03-01"}


def info() -> dict:
    p = provider()
    return {"tts": bool(p), "stt": bool(p), "provider": p}


def _http(attesa: float = 30):
    import httpx
    return httpx.Client(timeout=httpx.Timeout(attesa, connect=8))


_UNITA = ["zero", "uno", "due", "tre", "quattro", "cinque", "sei", "sette", "otto", "nove", "dieci", "undici", "dodici",
          "tredici", "quattordici", "quindici", "sedici", "diciassette", "diciotto", "diciannove"]
_DECINE = ["", "", "venti", "trenta", "quaranta", "cinquanta", "sessanta", "settanta", "ottanta", "novanta"]


def _sotto_mille(n: int) -> str:
    if n < 20:
        return _UNITA[n]
    if n < 100:
        d, u = divmod(n, 10)
        p = _DECINE[d]
        if u in (1, 8):
            p = p[:-1]
        return p + (_UNITA[u] if u else "")
    c, r = divmod(n, 100)
    return ("cento" if c == 1 else _UNITA[c] + "cento") + (_sotto_mille(r) if r else "")


def in_parole(n: int) -> str:
    """20/12 (titolare: «14.000 € me lo diceva male»): i numeri si dicono in parole, come una persona."""
    if n < 1000:
        return _sotto_mille(n)
    if n < 1_000_000:
        m, r = divmod(n, 1000)
        mm = _sotto_mille(m)
        mm = mm[:-1] if m > 20 and m % 10 == 1 else mm                 # ventunmila, trentunmila
        return ("mille" if m == 1 else mm + "mila") + (_sotto_mille(r) if r else "")
    if n < 1_000_000_000:
        m, r = divmod(n, 1_000_000)
        return ("un milione" if m == 1 else _sotto_mille(m) + " milioni") + ((" " + in_parole(r)) if r else "")
    return str(n)


def _numeri_parlati(t: str) -> str:
    import re

    def intero(m):
        cifre = m.group(1).replace(".", "").replace(" ", "")
        dec = m.group(2)
        try:
            v = in_parole(int(cifre))
        except ValueError:
            return m.group(0)
        if dec and dec.strip(",") and int(dec.strip(",")) > 0:
            v += " virgola " + " ".join(in_parole(int(x)) for x in [dec.strip(",")])
        return v
    t = re.sub(r"\b(\d{1,2})[:.](\d{2})\b(?=\s*(?:$|[^\d.]))",
               lambda m: f"{in_parole(int(m.group(1)))}" + ("" if m.group(2) == "00" else f" e {in_parole(int(m.group(2)))}")
               if int(m.group(1)) < 24 and int(m.group(2)) < 60 else m.group(0), t)       # alle 10:30 -> dieci e trenta
    # 14.000 / 14 000 / 1.250,50 / 2015 (gli anni restano numeri parlati giusti: duemilaquindici)
    return re.sub(r"(?<![\w.,])(\d{1,3}(?:[.\u00a0 ]\d{3})+|\d+)(,\d{1,2})?(?![\w])", intero, t)


def clean(text: str, massimo: int = MAX_TESTO) -> str:
    t = " ".join(str(text or "").split())
    t = t.replace("€", " euro").replace("km/h", " chilometri orari")
    t = _numeri_parlati(t)
    for a, b in (("€", " euro"), ("–", " a "), ("+", " più "), ("km ", "chilometri ")):
        t = t.replace(a, b)
    return t[:massimo]


def tts(text: str, prov: str | None = None, voce: str | None = None, massimo: int = MAX_TESTO, velocita: float | None = None,
        attesa: float = 30) -> bytes:
    """Audio MP3 della frase. Solleva un'eccezione se il servizio non risponde.
    23/12 (studio_crea): massimo = caratteri (gli spot e i messaggi sono più lunghi di una frase), velocita 0,6-1,5 (solo
    Cartesia: generation_config.speed), attesa = secondi."""
    text = clean(text, massimo)
    if not text:
        raise ValueError("testo vuoto")
    p = prov or provider()
    if not p:
        raise RuntimeError("nessun servizio di voce configurato")
    key = hashlib.sha256(f"{p}|{os.environ.get('VOCE_OPENAI', '')}|{os.environ.get('ELEVENLABS_VOICE_ID', '')}|{voce or ''}|{velocita or ''}|{text}".encode()).hexdigest()
    if key in _cache:
        _cache.move_to_end(key)
        return _cache[key]
    with _http(attesa) as http:
        if p == "cartesia":
            extra = {"generation_config": {"speed": min(1.5, max(0.6, float(velocita)))}} if velocita else {}
            r = http.post("https://api.cartesia.ai/tts/bytes", headers=CARTESIA_H(),
                          json={"model_id": os.environ.get("CARTESIA_MODEL", "sonic-3.5"), "transcript": text,
                                "voice": {"mode": "id", "id": voce or os.environ.get("VOCE_ID") or CARTESIA_VOCE},
                                "language": "it",
                                "output_format": {"container": "mp3", "sample_rate": 44100, "bit_rate": 128000}, **extra})
        elif p == "openai":
            r = http.post("https://api.openai.com/v1/audio/speech",
                          headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]},
                          json={"model": os.environ.get("VOCE_OPENAI_MODEL", "gpt-4o-mini-tts"),
                                "voice": os.environ.get("VOCE_OPENAI", "coral"), "input": text,
                                "instructions": os.environ.get("VOCE_ISTRUZIONI", ISTRUZIONI),
                                "response_format": "mp3"})
        else:
            voice = os.environ.get("ELEVENLABS_VOICE_ID", "JBFqnCBsd6RMkjVDRZzb")
            r = http.post(f"https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=mp3_44100_64",
                          headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"]},
                          json={"text": text, "model_id": os.environ.get("ELEVENLABS_MODEL", "eleven_flash_v2_5"),
                                "language_code": "it",
                                "voice_settings": {"stability": 0.45, "similarity_boost": 0.8, "style": 0.15}})
    if r.status_code != 200 or not r.content:
        log.warning("voce %s non riuscita: HTTP %s %s", p, r.status_code, r.text[:200])
        raise RuntimeError(f"servizio voce: HTTP {r.status_code}")
    if len(text) > MAX_TESTO:                      # audio lunghi: non restano in memoria (120 da 2 MB sarebbero troppi)
        return r.content
    _cache[key] = r.content
    while len(_cache) > 120:
        _cache.popitem(last=False)
    return r.content


def ext_for(mime: str) -> str:
    m = (mime or "").lower()
    for k, e in (("webm", "webm"), ("ogg", "ogg"), ("mp4", "mp4"), ("m4a", "m4a"), ("aac", "m4a"),
                 ("mpeg", "mp3"), ("mp3", "mp3"), ("wav", "wav")):
        if k in m:
            return e
    return "webm"


def stt(audio: bytes, mime: str, prov: str | None = None, massimo: int = MAX_AUDIO, attesa: float = 30) -> str:
    """Testo detto nella registrazione."""
    if not audio:
        return ""
    if len(audio) > massimo:
        raise ValueError("registrazione troppo lunga")
    p = prov or provider("stt")
    if not p:
        raise RuntimeError("nessun servizio di voce configurato")
    name = "voce." + ext_for(mime)
    ctype = (mime or "audio/webm").split(";")[0]
    with _http(attesa) as http:
        if p == "cartesia":
            r = http.post("https://api.cartesia.ai/stt", headers=CARTESIA_H(),
                          data={"model": os.environ.get("CARTESIA_STT_MODEL", "ink-whisper"), "language": "it"},
                          files={"file": (name, audio, ctype)})
        elif p == "openai":
            r = http.post("https://api.openai.com/v1/audio/transcriptions",
                          headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]},
                          data={"model": os.environ.get("VOCE_STT_MODEL", "gpt-4o-mini-transcribe"), "language": "it",
                                "prompt": "Commercianti di auto usate: marche, modelli, targhe italiane come AB123CD, prezzi in euro, ricambi."},
                          files={"file": (name, audio, ctype)})
        else:
            r = http.post("https://api.elevenlabs.io/v1/speech-to-text",
                          headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"]},
                          data={"model_id": "scribe_v1", "language_code": "ita"},
                          files={"file": (name, audio, ctype)})
    if r.status_code != 200:
        log.warning("trascrizione %s non riuscita: HTTP %s %s", p, r.status_code, r.text[:200])
        raise RuntimeError(f"servizio voce: HTTP {r.status_code}")
    return str((r.json() or {}).get("text") or "").strip()
