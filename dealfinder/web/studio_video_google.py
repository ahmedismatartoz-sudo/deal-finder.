"""Connettori Google per il video editor di Studio (12/12): PREPARATI MA SPENTI. Si accendono solo con
VIDEO_GOOGLE_ATTIVO=1 e la chiave GEMINI_API_KEY (o GOOGLE_AI_KEY) su Render.

  ScenaNanoBanana  "scena"  sfondi e scene per il video da una foto dell'auto (Nano Banana), con la STESSA catena di
                            controllori delle foto (foto_controllori.migliora_controllata): l'auto resta identica, la
                            scena bocciata non si usa (si usa la foto originale).
  ClipGoogle       "clip"   brevi clip dall'immagine dell'auto (image-to-video). Le anteprime Veo 3.1 dell'API Gemini
                            (veo-3.1-*-preview, endpoint models/<id>:predictLongRunning) sono state spente il
                            22/10/2026 (ai.google.dev/gemini-api/docs/veo, letto il 12/12); Google indica Gemini Omni
                            Flash (gemini-omni-1.1-flash, POST /v1beta/interactions, video base64 in output_video.data,
                            16:9 o 9:16, 720p, filigrana SynthID). Si usa quello; VIDEO_GOOGLE_MODELLO lo cambia.
                            Controllo dell'auto sui fotogrammi: il primo fotogramma con il controllo numerico (deve
                            essere la foto di partenza) e 3 fotogrammi (inizio, metà, fine) con l'ispettore AI. Bocciata
                            = clip scartata (si monta con le foto, come oggi).
DA VERIFICARE alla prima accensione: corpo esatto della richiesta video ("generation_config.video_config.task"), durata
e prezzi per secondo (non pubblicati nella pagina letta), tempi.

Come agganciarlo a studio_video_servizi.py (in unione su main): stessa interfaccia di Servizio (nome, etichetta, fa,
chiavi, sito, prezzo, attivo(), scheda(), avvia(dati) -> id, controlla(id) -> {stato, url|dati, errore}), quindi:
    from .studio_video_google import SERVIZI_GOOGLE
    SERVIZI.update(SERVIZI_GOOGLE)
e, dove si scelgono i servizi per "cosa", i due nuovi compiti "scena" e "clip" (per(cosa) li trova da soli perché
guarda `fa`). `avvia` riceve {"foto": [bytes JPEG dell'auto], "prompt": "...", "formato": "9:16"}.
"""
from __future__ import annotations

import base64
import io
import logging
import os
import threading
import uuid

from ..integrazioni import foto_ai as FA
from ..integrazioni import foto_controllori as FC

log = logging.getLogger("studio.video_google")

INTERACTIONS = "https://generativelanguage.googleapis.com/v1beta/interactions"
MODELLO_VIDEO = "gemini-omni-1.1-flash"
HTTP = None                   # i test mettono un client finto
CHIEDI_AI = None              # i test mettono un controllore AI finto


def acceso() -> bool:
    return os.environ.get("VIDEO_GOOGLE_ATTIVO") == "1" and bool(FA._chiave_gemini())


class _Base:
    nome = etichetta = sito = prezzo = ""
    fa: tuple = ()
    chiavi = ("VIDEO_GOOGLE_ATTIVO", "GEMINI_API_KEY")

    def __init__(self):
        self._lavori: dict[str, dict] = {}
        self._lock = threading.Lock()

    def attivo(self) -> bool:
        return acceso()

    def scheda(self) -> dict:
        serve = [] if acceso() else [k for k in ("VIDEO_GOOGLE_ATTIVO", "GEMINI_API_KEY") if not (
            os.environ.get(k) if k != "GEMINI_API_KEY" else FA._chiave_gemini())]
        return {"nome": self.nome, "etichetta": self.etichetta, "fa": list(self.fa), "attivo": self.attivo(),
                "serve": serve, "sito": self.sito, "prezzo": self.prezzo}

    def _metti(self, esito: dict) -> str:
        eid = uuid.uuid4().hex[:16]
        with self._lock:
            self._lavori[eid] = esito
            while len(self._lavori) > 50:
                self._lavori.pop(next(iter(self._lavori)))
        return eid

    def controlla(self, eid: str) -> dict:
        with self._lock:
            return dict(self._lavori.get(eid) or {"stato": "errore", "errore": "lavoro non trovato"})


class ScenaNanoBanana(_Base):
    nome, etichetta, fa = "nanobanana_scene", "Nano Banana (scene)", ("scena",)
    sito, prezzo = "https://ai.google.dev/gemini-api/docs/image-generation", "circa 0,10-0,14 $ a scena + controlli"

    def avvia(self, dati: dict) -> str:
        """Scena sincrona (10-40 s): lo sfondo cambia, l'auto passa dai controllori. Esito subito nel registro."""
        if not self.attivo():
            return self._metti({"stato": "errore", "errore": "Nano Banana per i video non è acceso"})
        foto = (dati.get("foto") or [None])[0]
        if not foto:
            return self._metti({"stato": "errore", "errore": "manca la foto dell'auto"})
        p = FA.NanoBananaProvider(FA._chiave_gemini(), http=HTTP)
        sf = {"prompt": dati.get("prompt") or FA.SFONDI["showroom"]["prompt"], "colore": "#E9E8E4",
              "chiave": "video:" + FA.impronta_foto((dati.get("prompt") or "").encode())[:10]}
        r = FC.migliora_controllata(foto, p, sf, copertina=True, ripiego=None, chiedi_ai=CHIEDI_AI,
                                    lato_finale=1920, usi=("sfondo", "luce"))
        if not r.get("jpeg"):
            return self._metti({"stato": "errore", "errore": r.get("motivo") or "scena bocciata", "costo_usd": r["costo_usd"]})
        return self._metti({"stato": "pronto", "dati": r["jpeg"], "mime": "image/jpeg", "controllo": r["controllo"],
                            "costo_usd": r["costo_usd"]})


class ClipGoogle(_Base):
    nome, etichetta, fa = "google_clip", "Google (clip dall'immagine)", ("clip",)
    sito, prezzo = "https://ai.google.dev/gemini-api/docs/omni", "a secondo (vedi listino Google)"
    TIMEOUT = 300

    def corpo(self, jpeg: bytes, prompt: str, formato: str = "9:16") -> dict:
        return {"model": os.environ.get("VIDEO_GOOGLE_MODELLO") or MODELLO_VIDEO,
                "input": [{"type": "image", "mime_type": "image/jpeg", "data": base64.b64encode(jpeg).decode()},
                          {"type": "text", "text": prompt_clip(prompt)}],
                "generation_config": {"video_config": {"task": "image_to_video"}},
                "response_format": {"type": "video", "aspect_ratio": formato if formato in ("9:16", "16:9") else "9:16"}}

    def avvia(self, dati: dict) -> str:
        if not self.attivo():
            return self._metti({"stato": "errore", "errore": "le clip di Google non sono accese"})
        foto = (dati.get("foto") or [None])[0]
        if not foto:
            return self._metti({"stato": "errore", "errore": "manca la foto dell'auto"})
        foto = FA._jpeg(FA._apri(foto), 1920, 90)
        eid = self._metti({"stato": "in_corso"})

        def lavora():
            esito = self._genera(foto, dati.get("prompt") or "", dati.get("formato") or "9:16")
            with self._lock:
                self._lavori[eid] = esito
        threading.Thread(target=lavora, daemon=True, name="video-google").start()
        return eid

    def _genera(self, foto: bytes, prompt: str, formato: str) -> dict:
        import httpx
        http = HTTP or httpx.Client(timeout=self.TIMEOUT)
        try:
            r = http.post(INTERACTIONS, headers={"x-goog-api-key": FA._chiave_gemini(), "Content-Type": "application/json"},
                          json=self.corpo(foto, prompt, formato))
        except Exception as e:
            return {"stato": "errore", "errore": f"rete: {type(e).__name__}"}
        if r.status_code >= 400:
            return {"stato": "errore", "errore": f"Google video: HTTP {r.status_code}"}
        try:
            d = r.json()
            video = base64.b64decode(((d.get("output_video") or {}).get("data")) or _video_dai_passi(d))
        except Exception:
            return {"stato": "errore", "errore": "Google video: risposta senza video"}
        ok, motivo = controlla_clip(foto, video)
        if not ok:
            log.info("VIDEO_GOOGLE clip scartata: %s", motivo)
            return {"stato": "errore", "errore": f"clip scartata: {motivo}"}
        return {"stato": "pronto", "dati": video, "mime": "video/mp4"}


def _video_dai_passi(d: dict) -> str:
    for passo in d.get("steps") or d.get("outputs") or []:
        for c in (passo.get("content") or [passo]) if isinstance(passo, dict) else []:
            if isinstance(c, dict) and c.get("type") == "video" and c.get("data"):
                return c["data"]
    raise ValueError("nessun video")


def prompt_clip(desc: str) -> str:
    return ("Short, calm promotional camera move around the parked car of the input image (slow dolly or gentle "
            "orbit). " + (f"Setting: {desc}. " if desc else "") +
            "The car itself must stay exactly as in the image: same shape, paint colour, wheels, lights, number plate, "
            "every scratch, dent and sign of wear. Do not repair, restyle or add anything to the car. No text, no "
            "people, no other cars.")


def fotogrammi(video: bytes, quanti: int = 3) -> list:
    """Fotogrammi (PIL) all'inizio, a metà e alla fine, con l'ffmpeg di imageio-ffmpeg."""
    import subprocess
    import tempfile

    from PIL import Image
    try:
        import imageio_ffmpeg
        ff = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return []
    out = []
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "v.mp4")
        with open(src, "wb") as f:
            f.write(video)
        for i, t in enumerate(("0", "50%", "99%")[:quanti]):
            dst = os.path.join(d, f"f{i}.jpg")
            pos = ["-sseof", "-0.2"] if t == "99%" else (["-ss", "0"] if t == "0" else [])
            if t == "50%":
                pos = ["-ss", "1.5"]
            try:
                subprocess.run([ff, "-y", *pos, "-i", src, "-frames:v", "1", dst], capture_output=True, timeout=60)
                with open(dst, "rb") as f:
                    out.append(Image.open(io.BytesIO(f.read())).convert("RGB"))
            except Exception:
                continue
    return out


def controlla_clip(foto: bytes, video: bytes, chiedi=None) -> tuple[bool, str | None]:
    """L'auto della clip è quella della foto? Primo fotogramma: controllo numerico; tutti: ispettore AI."""
    fr = fotogrammi(video)
    if not fr:
        return False, "non riesco a leggere i fotogrammi"
    orig = FA._apri(foto)
    loc = FC.controllo_locale(orig, fr[0])
    if not loc["ok"]:
        return False, loc["motivo"]
    for i, im in enumerate(fr):
        r = FC.controllore_ai(foto, FA._jpeg(im, None, 90), "ispettore" if i == 0 else "clip", chiedi or CHIEDI_AI)
        if not r["ok"]:
            return False, r["motivo"]
    return True, None


SERVIZI_GOOGLE = {s.nome: s for s in (ScenaNanoBanana(), ClipGoogle())}
