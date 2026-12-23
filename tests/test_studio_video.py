"""Skovo Studio, modulo video (12/12): editor video del salone.

Senza rete, senza chiavi, senza modello vero: piani scritti a mano e un modello finto.
  1. piano: validazione, pulizia, regole a parole, piano dal modello finto (e ripiego se sbaglia);
  2. linea del tempo, sottotitoli, silenzi, pezzi dei video;
  3. comandi ffmpeg (liste di argomenti, formati imposti, solo file locali);
  4. rendering VERO di video piccoli (foto finte fatte con Pillow, clip fatte con ffmpeg) controllati con ffprobe;
  5. con Postgres vero (tests/pg_vero; se non c'è i test con il database non fanno nulla): file a pezzi, coda, lavoro
     completo nel "worker", isolamento tra saloni, API (caricamento, Range, firma), strumenti dell'assistente, avvisi.
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import time
import types

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder.web import app as A
from dealfinder.web import studio_api as SA
from dealfinder.web import studio_cervello as C
from dealfinder.web import studio_dati as D
from dealfinder.web import studio_moduli as MOD
from dealfinder.web import studio_video as SV
from dealfinder.web import studio_video_motore as M

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")
serve_ffmpeg = pytest.mark.skipif(not FFMPEG, reason="ffmpeg non disponibile")


# ================================================================== aiuti
def jpeg(colore=(180, 30, 30), w=640, h=480, testo=None) -> bytes:
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (w, h), colore)
    d = ImageDraw.Draw(im)
    d.rectangle([w // 4, h // 3, 3 * w // 4, 2 * h // 3], fill=(235, 235, 235))
    d.ellipse([w // 4, 2 * h // 3 - 30, w // 4 + 60, 2 * h // 3 + 30], fill=(15, 15, 15))
    if testo:
        d.text((10, 10), testo, fill=(255, 255, 255))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=85)
    return b.getvalue()


def png_logo() -> bytes:
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (300, 120), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, 299, 119], 20, fill=(200, 20, 40, 255))
    d.text((30, 40), "WRC", fill=(255, 255, 255, 255))
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


_CACHE: dict = {}


def media(tmp_dir, nome: str) -> str:
    """Video e audio di prova fatti con ffmpeg (una volta per sessione)."""
    if nome in _CACHE:
        return _CACHE[nome]
    p = os.path.join(tmp_dir, nome)
    ff = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y"]
    if nome == "parlato.mp4":        # 4 s, audio con silenzio tra 1.5 e 2.7
        cmd = ff + ["-f", "lavfi", "-i", "testsrc2=s=320x180:r=30:d=4", "-f", "lavfi", "-i", "sine=f=440:d=4", "-af",
                    "volume=enable='between(t,1.5,2.7)':volume=0", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    "-shortest", p]
    elif nome == "muto.mp4":         # 3 s senza audio
        cmd = ff + ["-f", "lavfi", "-i", "testsrc=s=240x180:r=25:d=3", "-c:v", "libx264", "-pix_fmt", "yuv420p", p]
    elif nome == "ruotato.mp4":      # telefono in verticale: metadati di rotazione
        cmd = ff + ["-display_rotation", "90", "-i", media(tmp_dir, "parlato.mp4"), "-c", "copy", p]
    elif nome == "verticale.webm":
        cmd = ff + ["-f", "lavfi", "-i", "testsrc2=s=180x320:r=30:d=3", "-f", "lavfi", "-i", "sine=f=330:d=3",
                    "-c:v", "libvpx", "-b:v", "200k", "-c:a", "libopus", "-shortest", p]
    elif nome == "voce.mp3":         # "voce" finta di 6 secondi
        cmd = ff + ["-f", "lavfi", "-i", "sine=f=220:d=6", "-c:a", "libmp3lame", "-b:a", "64k", p]
    elif nome == "musica.wav":
        cmd = ff + ["-f", "lavfi", "-i", "sine=f=523:d=5", "-ac", "2", p]
    else:
        raise ValueError(nome)
    subprocess.run(cmd, check=True, timeout=60)
    _CACHE[nome] = p
    return p


def sonda(path: str) -> dict:
    """Durata, dimensioni e flussi con ffprobe (o con ffmpeg -i se ffprobe manca)."""
    if FFPROBE:
        r = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height",
                            "-of", "json", path], capture_output=True, text=True, timeout=30)
        d = json.loads(r.stdout)
        v = [s for s in d["streams"] if s["codec_type"] == "video"][0]
        return {"durata": float(d["format"]["duration"]), "w": v["width"], "h": v["height"],
                "audio": any(s["codec_type"] == "audio" for s in d["streams"])}
    i = M.leggi_info(subprocess.run([FFMPEG, "-hide_banner", "-i", path], capture_output=True, text=True).stderr)
    return {"durata": i["durata"], "w": i["larghezza"], "h": i["altezza"], "audio": i["audio"]}


def fotogramma(path: str, t: float, out: str):
    subprocess.run([FFMPEG, "-loglevel", "error", "-y", "-ss", str(t), "-i", path, "-frames:v", "1", out], check=True, timeout=30)
    from PIL import Image
    return Image.open(out).convert("RGB")


def gialli(im, box=None) -> int:
    """Quanti pixel del giallo del prezzo (riquadro del prezzo visibile)."""
    im = im.crop(box) if box else im
    px = list(im.resize((im.width // 2, im.height // 2)).convert("RGB").tobytes())
    px = zip(px[0::3], px[1::3], px[2::3])
    return sum(1 for r, g, b in px if r > 220 and g > 180 and b < 80)


AUTO = {"id": 7, "marca": "Volkswagen", "modello": "Golf", "anno": 2019, "km": 85000, "carburante": "diesel",
        "cambio": "manuale", "potenza_kw": 85, "prezzo": 14900, "dotazioni": ["Navigatore", "Fari LED", "Cerchi da 17"]}
SALONE = {"nome": "WRC Auto", "telefono": "348 242 5633", "indirizzo": "Via Milano 10", "comune": "Sesto San Giovanni"}


def piano_auto(**kw) -> dict:
    p = M.piano_base("auto", AUTO, SALONE, {})
    p.update(kw)
    return M.valida_piano(p, {"tipo": "auto"})


# ================================================================== 1. testi e nomi
@pytest.mark.parametrize("v,n,atteso", [
    ("  Golf   GTI ", 20, "Golf GTI"), ("a\x00b\x1fc", 10, "a b c"), (None, 5, ""), (["x"], 5, ""), (True, 5, ""),
    (12500, 10, "12500"), ("parola " * 20, 30, "parola parola parola parola"), ("x\u202ey", 5, "x y"),
])
def test_pulisci_testo(v, n, atteso):
    assert M.pulisci_testo(v, n) == atteso
    assert len(M.pulisci_testo(v, n)) <= n


@pytest.mark.parametrize("nome,atteso", [
    ("VID_001.mp4", "VID_001.mp4"), ("../../etc/passwd", "passwd"), ("C:\\Users\\a\\video 1.mov", "video_1.mov"),
    ("", "file"), ("-rf", "rf"), ("città è.mp4", "citt_.mp4"), ("a" * 200 + ".mp4", "a" * 80), ("...", "file"),
    ("$(rm -rf).mp4", "rm_-rf_.mp4"), ("x;y|z&.mp4", "x_y_z_.mp4"),
])
def test_nome_file_pulito(nome, atteso):
    out = M.nome_file(nome)
    assert out == atteso
    assert re.fullmatch(r"[A-Za-z0-9._-]+", out) and "/" not in out and not out.startswith("-") and len(out) <= 80


@pytest.mark.parametrize("formato,lato,atteso", [
    ("9:16", 1080, (1080, 1920)), ("16:9", 1080, (1920, 1080)), ("1:1", 1080, (1080, 1080)), ("9:16", 720, (720, 1280)),
    ("16:9", 270, (480, 270)), ("9:16", 271, (270, 482)), ("zzz", 360, (360, 640)),
])
def test_dimensioni(formato, lato, atteso):
    w, h = M.dimensioni(formato, lato)
    assert (w, h) == atteso and w % 2 == 0 and h % 2 == 0


def test_euro_e_km():
    assert M.euro(14900) == "14.900 €" and M.euro("x") == "" and M.km_testo(85000) == "85.000 km" and M.km_testo(None) == ""


# ================================================================== 2. piano: validazione
def test_piano_auto_di_partenza_completo():
    p = piano_auto()
    assert set(M.CAMPI) <= set(p)
    assert p["tipo"] == "auto" and p["formati"] == ["9:16", "16:9"] and p["titolo"] == "Volkswagen Golf"
    assert p["sottotitolo"] == "2019 · 85.000 km · Diesel" and p["prezzo"] == "14.900 €"
    assert p["punti"] == ["Navigatore", "Fari LED", "Cerchi da 17"] and p["musica"] == "generata"
    assert p["chiusura"]["telefono"] == "348 242 5633" and "Sesto" in p["chiusura"]["indirizzo"]
    assert p["transizione"] == "dissolvenza" and p["voce"] is None and p["logo"] is True


def test_piano_clip_di_partenza():
    p = M.valida_piano(M.piano_base("clip", None, SALONE, {"clip": [3, 4], "sottotitoli": True}), {"clip_ids": {3: 5.0, 4: 6.0}})
    assert [c["id"] for c in p["clip"]] == [3, 4] and p["sottotitoli"] and p["adatta"] == "sfocato" and p["musica"] is None
    assert p["clip"][0] == {"id": 3, "inizio": 0.0, "fine": None, "velocita": 1.0, "ruota": 0, "muto": False}


@pytest.mark.parametrize("formati,atteso", [
    ("9:16", ["9:16"]), (["16:9"], ["16:9"]), (["9:16", "16:9", "1:1"], ["9:16", "16:9"]), (["9x16"], ["9:16"]),
    (["orizzontale"], ["16:9"]), (["verticale", "verticale"], ["9:16"]), (None, ["9:16"]), (["quadrato"], ["1:1"]),
])
def test_formati(formati, atteso):
    assert M.valida_piano({"tipo": "auto", "formati": formati})["formati"] == atteso


@pytest.mark.parametrize("raw,frammento", [
    ({"tipo": "film"}, "tipo"), ({"tipo": "auto", "formati": ["4:3"]}, "formato sconosciuto"),
    ({"tipo": "auto", "formati": "x"}, "formato sconosciuto"), ({"tipo": "auto", "foto": [99]}, "non è una foto"),
    ({"tipo": "auto", "foto": "1,2"}, "serve una lista"), ({"tipo": "auto", "prezzo_grande": "forse"}, "sì o no"),
    ({"tipo": "auto", "musica": "Despacito.mp3"}, "musica"), ({"tipo": "auto", "musica": 55}, "musica"),
    ({"tipo": "auto", "colore": "rosso"}, "colore"), ({"tipo": "auto", "durata": "tanto"}, "numero"),
    ({"tipo": "auto", "durata": float("nan")}, "numero"), ({"tipo": "auto", "testi": [{"testo": "Ciao", "posizione": "lato"}]}, "posizione"),
    ({"tipo": "auto", "testi": "ciao"}, "lista"), ({"tipo": "auto", "voce": 12}, "voce"), ({"tipo": "auto", "chiusura": "x"}, "oggetto"),
    ({"tipo": "clip", "clip": []}, "almeno un video"), ({"tipo": "clip", "clip": [{"id": 8}]}, "non è un video caricato"),
    ({"tipo": "clip", "clip": [{"id": 3, "ruota": 45}]}, "90, 180 o 270"), ({"tipo": "clip", "clip": [{"id": 3, "inizio": 2, "fine": 2.2}]}, "mezzo secondo"),
    ({"tipo": "clip", "clip": [{"id": 3}] * 11}, "al massimo 10"), ({"tipo": "clip", "clip": ["abc"]}, "oggetto"),
    ({"tipo": "clip", "clip": [{"id": 3}], "adatta": "stira"}, "adatta"), ({"tipo": "clip", "clip": [{"id": 3}], "transizione": "esplosione"}, "transizione"),
    ({"tipo": "auto", "punti": 5}, "lista"), ({"tipo": "auto", "volume_musica": True}, "numero"),
])
def test_piano_non_valido(raw, frammento):
    ctx = {"foto_ids": [1, 2], "clip_ids": {3: 5.0}, "musica_ids": [9]}
    with pytest.raises(M.PianoErrore) as e:
        M.valida_piano(raw, ctx)
    assert any(frammento in x for x in e.value.problemi), e.value.problemi


@pytest.mark.parametrize("raw", ["non json", "[1,2]", 42, None, ["tipo"]])
def test_piano_non_oggetto(raw):
    with pytest.raises(M.PianoErrore):
        M.valida_piano(raw)


def test_piano_da_testo_json_e_pulizia():
    p = M.valida_piano(json.dumps({"tipo": "auto", "titolo": "<b>Golf</b>\n\x07", "punti": ["a" * 80, "", "x", "y", "z"],
                                   "prezzo": 15000, "voce": "  Ciao   a tutti ", "musica": 9, "colore": "#ff0000",
                                   "durata": 120, "extra": "ignorato"}), {"musica_ids": [9]})
    assert p["titolo"] == "<b>Golf</b>" and len(p["punti"]) == 3 and len(p["punti"][0]) <= 42
    assert p["prezzo"] == "15.000 €" and p["voce"] == {"testo": "Ciao a tutti"} and p["musica"] == 9
    assert p["colore"] == "#FF0000" and p["durata"] == 45 and "extra" not in p


@pytest.mark.parametrize("durata,atteso", [(5, 20), (20, 20), (33.3, 33.3), (45, 45), (300, 45), (None, None)])
def test_durata_auto_nei_limiti(durata, atteso):
    assert M.valida_piano({"tipo": "auto", "durata": durata})["durata"] == atteso


def test_clip_valori_tenuti_nei_limiti():
    p = M.valida_piano({"tipo": "clip", "clip": [{"id": "3", "inizio": -4, "fine": 99, "velocita": 10, "ruota": "-90"},
                                                 {"id": 3, "velocita": 0.1, "muto": "si"}]}, {"clip_ids": {3: 8.0}})
    a, b = p["clip"]
    assert a["inizio"] == 0 and a["fine"] == 8.0 and a["velocita"] == 3 and a["ruota"] == 270
    assert b["velocita"] == 0.5 and b["muto"] is True


def test_clip_inizio_oltre_la_durata():
    p = M.valida_piano({"tipo": "clip", "clip": [{"id": 3, "inizio": 50}]}, {"clip_ids": {3: 8.0}})
    assert p["clip"][0]["inizio"] == 7.5


def test_tipo_imposto_dal_contesto():
    assert M.valida_piano({"tipo": "auto", "clip": [{"id": 3}]}, {"tipo": "clip", "clip_ids": {3: 4}})["tipo"] == "clip"


@pytest.mark.parametrize("raw", [
    {"tipo": "auto"}, {"tipo": "auto", "prezzo": "9.900 €", "prezzo_grande": True, "testi": [{"testo": "Promo", "da": 1, "a": 0}]},
    {"tipo": "clip", "clip": [{"id": 3, "velocita": 1.5, "ruota": 180}], "sottotitoli": True, "togli_silenzi": 1},
    {"tipo": "auto", "voce": {"testo": "Golf del 2019."}, "musica": None, "formati": ["1:1"]},
])
def test_piano_idempotente_e_deterministico(raw):
    ctx = {"clip_ids": {3: 9.0}}
    p1 = M.valida_piano(raw, ctx)
    assert M.valida_piano(p1, ctx) == p1 == M.valida_piano(json.loads(json.dumps(raw)), ctx)
    assert json.loads(json.dumps(p1)) == p1


def test_testo_con_fine_prima_dell_inizio():
    p = M.valida_piano({"tipo": "auto", "testi": [{"testo": "Ciao", "da": 5, "a": 2}]})
    assert p["testi"][0]["a"] == 8


# ================================================================== 3. richieste a parole senza IA
CTX = {"tipo": "clip", "clip_ids": {3: 10.0, 4: 6.0}, "musica_ids": [9]}


def base_clip():
    return M.piano_base("clip", None, SALONE, {"clip": [3, 4]})


@pytest.mark.parametrize("frase,controlla", [
    ("taglia i primi 3 secondi", lambda p: p["clip"][0]["inizio"] == 3),
    ("togli il primo secondo", lambda p: p["clip"][0]["inizio"] == 1),
    ("taglia gli ultimi 2 secondi", lambda p: p["clip"][-1]["fine"] == 4),
    ("taglia i primi tre secondi e metti i sottotitoli", lambda p: p["clip"][0]["inizio"] == 3 and p["sottotitoli"]),
    ("metti i sottotitoli", lambda p: p["sottotitoli"] is True),
    ("senza sottotitoli", lambda p: p["sottotitoli"] is False),
    ("togli i silenzi", lambda p: p["togli_silenzi"] is True),
    ("taglia le pause", lambda p: p["togli_silenzi"] is True),
    ("velocizza", lambda p: all(c["velocita"] == 1.5 for c in p["clip"])),
    ("velocizza al doppio", lambda p: all(c["velocita"] == 2 for c in p["clip"])),
    ("rallenta", lambda p: all(c["velocita"] == 0.5 for c in p["clip"])),
    ("ruota il video", lambda p: all(c["ruota"] == 90 for c in p["clip"])),
    ("ruota a sinistra", lambda p: all(c["ruota"] == 270 for c in p["clip"])),
    ("è sottosopra, ruota", lambda p: all(c["ruota"] == 180 for c in p["clip"])),
    ("fallo orizzontale per youtube", lambda p: p["formati"] == ["16:9"]),
    ("fammi un reel", lambda p: p["formati"] == ["9:16"]),
    ("sia reel sia youtube", lambda p: p["formati"] == ["9:16", "16:9"]),
    ("quadrato", lambda p: p["formati"] == ["1:1"]),
    ("metti la musica", lambda p: p["musica"] == "generata"),
    ("metti la mia musica", lambda p: p["musica"] == 9),
    ("senza musica", lambda p: p["musica"] is None),
    ("togli l'audio", lambda p: all(c["muto"] for c in p["clip"])),
    ("con le dissolvenze", lambda p: p["transizione"] == "dissolvenza"),
    ("ritaglia a tutto schermo", lambda p: p["adatta"] == "ritaglia"),
    ("durata 15 secondi", lambda p: p["durata"] == 15),
    ("scrivi 'Promo di Natale' in alto", lambda p: p["testi"][0]["testo"] == "Promo di Natale" and p["testi"][0]["posizione"] == "alto"),
    ("scrivi \"Solo oggi\" in grande al centro", lambda p: p["testi"][0]["grande"] and p["testi"][0]["posizione"] == "centro"),
])
def test_regole_a_parole(frase, controlla):
    p = M.valida_piano(M.applica_regole(base_clip(), frase, CTX), CTX)
    assert controlla(p), (frase, p)


@pytest.mark.parametrize("frase,controlla", [
    ("fammi un reel della Golf con il prezzo grande e la musica", lambda p: p["formati"] == ["9:16"] and p["prezzo_grande"] and p["musica"] == "generata"),
    ("video per youtube con la voce", lambda p: p["formati"] == ["16:9"] and p["voce"] is not None),
    ("senza voce e senza musica", lambda p: p["voce"] is None and p["musica"] is None),
    ("tutti e due i formati, durata 30 secondi", lambda p: p["formati"] == ["9:16", "16:9"] and p["durata"] == 30),
])
def test_regole_video_auto(frase, controlla):
    p = M.completa_voce(M.valida_piano(M.applica_regole(M.piano_base("auto", AUTO, SALONE, {}), frase, {}), {"tipo": "auto"}),
                        AUTO, SALONE)
    assert controlla(p), p


def test_regole_non_cambiano_il_piano_di_partenza():
    b = base_clip()
    prima = json.dumps(b, sort_keys=True)
    M.applica_regole(b, "taglia i primi 3 secondi, velocizza e ruota", CTX)
    assert json.dumps(b, sort_keys=True) == prima


def test_voce_scritta_dai_dati_veri():
    t = M.testo_voce_auto(AUTO, SALONE)
    assert "Volkswagen Golf del 2019" in t and "85 mila chilometri" in t and "14.900 euro" in t and "WRC Auto" in t
    assert len(t) <= M.VOCE_MAX
    p = M.completa_voce(M.valida_piano({"tipo": "auto", "voce": True}), AUTO, SALONE)
    assert p["voce"]["testo"] == t
    assert M.completa_voce(M.valida_piano({"tipo": "clip", "voce": True, "clip": [{"id": 1}]}), None, SALONE)["voce"] is None


def test_punti_forti_senza_dotazioni():
    p = M.punti_auto({"cambio": "automatico", "potenza_kw": 110, "carburante": "ibrida"})
    assert p == ["Cambio automatico", "110 kW (150 CV)", "Ibrida"]
    assert M.punti_auto({"dotazioni": json.dumps(["navi", "NAVI", "led"])}) == ["Navi", "Led"]      # 23/12: niente frasi inventate


# ================================================================== 4. piano scritto dal modello (finto)
def test_piano_dal_modello_finto():
    visto = {}

    def chiedi(system, testo):
        visto["system"], visto["testo"] = system, testo
        p = json.loads(testo.split("DATI: ", 1)[1])["piano"]
        p.update(prezzo_grande=True, formati=["9:16"], voce={"testo": "La Golf che cercavi, a 14.900 euro."})
        return p
    p, da, note = M.piano_ai("reel con il prezzo grande e la voce", M.piano_base("auto", AUTO, SALONE, {}), {"tipo": "auto"},
                            chiedi, AUTO)
    assert da == "ia" and note == [] and p["prezzo_grande"] and p["formati"] == ["9:16"]
    assert "JSON" in visto["system"] and "Golf" in visto["testo"] and "reel con il prezzo grande" in visto["testo"]


@pytest.mark.parametrize("risposta", [
    {"tipo": "auto", "formati": ["8:3"]}, {"tipo": "auto", "musica": "Vasco Rossi - Albachiara.mp3"}, "testo", None, [1],
    RuntimeError("rete"),
])
def test_modello_sbagliato_si_usano_le_regole(risposta):
    def chiedi(system, testo):
        if isinstance(risposta, Exception):
            raise risposta
        return risposta
    p, da, note = M.piano_ai("fammi un reel con la musica", M.piano_base("auto", AUTO, SALONE, {}), {"tipo": "auto"}, chiedi, AUTO)
    assert da == "regole" and note and p["formati"] == ["9:16"] and p["musica"] == "generata"


def test_senza_modello_e_senza_richiesta():
    p, da, note = M.piano_ai("", M.piano_base("auto", AUTO, SALONE, {}), {"tipo": "auto"}, None)
    assert da == "regole" and p["formati"] == ["9:16", "16:9"]


def test_modello_non_puo_usare_video_di_altri():
    def chiedi(s, t):
        return {"tipo": "clip", "clip": [{"id": 999}]}
    p, da, note = M.piano_ai("monta", base_clip(), CTX, chiedi)
    assert da == "regole" and [c["id"] for c in p["clip"]] == [3, 4] and any("non è un video caricato" in n for n in note)


# ================================================================== 5. linea del tempo
@pytest.mark.parametrize("n_foto,durata,voce", [(1, None, 0), (3, None, 0), (8, 20, 0), (15, 45, 0), (5, None, 12.5),
                                                 (2, 30, 0), (12, None, 38.0), (4, 21, 0)])
def test_linea_auto_somma_giusta(n_foto, durata, voce):
    p = piano_auto(durata=durata)
    L = M.linea_auto(p, n_foto, voce)
    T = L["durata"]
    assert M.AUTO_MIN_S <= T <= M.AUTO_MAX_S
    tot = sum(s["durata"] for s in L["scene"]) - L["transizione"] * (len(L["scene"]) - 1)
    assert abs(tot - T) < 0.01
    assert L["scene"][-1]["tipo"] == "chiusura" and all(s["durata"] >= 2.0 for s in L["scene"][:-1])
    assert len(L["scene"]) - 1 <= min(n_foto, M.FOTO_MAX)
    for s in L["scritte"]:
        assert 0 <= s["da"] < s["a"] <= T + 1e-6
    if voce:
        assert T >= voce + 1


def test_linea_auto_senza_foto():
    with pytest.raises(M.VideoErrore):
        M.linea_auto(piano_auto(), 0)


def test_linea_auto_scritte_e_sottotitoli_della_voce():
    p = piano_auto(voce={"testo": "La Golf del 2019. Pochi chilometri, perfetta. Vieni a vederla da WRC Auto!"}, sottotitoli=True)
    L = M.linea_auto(p, 4, 8.0)
    tipi = [s["tipo"] for s in L["scritte"]]
    assert tipi.count("punto") == 3 and "prezzo" in tipi and "titolo" in tipi and "logo" in tipi
    sub = [s for s in L["scritte"] if s["tipo"] == "sottotitolo"]
    assert sub and sub[0]["da"] == M.VOCE_RITARDO and all(len(r) <= M.CAR_RIGA["9:16"] for s in sub for r in s["testo"].split("\n"))
    punti = [s for s in L["scritte"] if s["tipo"] == "punto"]
    assert all(punti[k]["a"] <= punti[k + 1]["da"] for k in range(len(punti) - 1))


@pytest.mark.parametrize("testo,max_car", [
    ("ciao a tutti", 28), ("Questa è la Golf. Pochi chilometri! Vieni a vederla?", 20),
    ("parola " * 40, 26), ("supercalifragilistichespiralidoso corto", 10), ("", 20),
])
def test_didascalie(testo, max_car):
    out = M.didascalie([(1.0, 9.0, testo)], max_car=max_car)
    if not testo.strip():
        assert out == []
        return
    assert out[0]["da"] == 1.0 and abs(out[-1]["a"] - 9.0) < 1e-6
    for k, d in enumerate(out):
        assert d["a"] > d["da"] and len(d["testo"].split("\n")) <= 2
        assert all(len(r) <= max_car or " " not in r for r in d["testo"].split("\n"))
        if k:
            assert d["da"] >= out[k - 1]["a"] - 1e-6
    assert " ".join(" ".join(d["testo"].split()) for d in out).split() == testo.split()


@pytest.mark.parametrize("silenzi,ini,fine,atteso", [
    ([], 0, 5, [(0, 5)]), ([(1.0, 2.0)], 0, 5, [(0, 1.15), (1.85, 5)]), ([(0.0, 1.0)], 0, 5, [(0.85, 5)]),
    ([(4.0, 5.0)], 0, 5, [(0, 4.15)]), ([(0.0, 5.0)], 0, 5, []), ([(1.0, 2.0), (3.0, 3.6)], 0.5, 4, [(0.5, 1.15), (1.85, 3.15), (3.45, 4)]),
    ([(1.0, None)], 0, 5, [(0, 1.15)]),
])
def test_segmenti_parlato(silenzi, ini, fine, atteso):
    assert M.segmenti_parlato(silenzi, ini, fine) == [(round(a, 3), round(b, 3)) for a, b in atteso]


def test_pezzi_parlato_lunghi_spezzati():
    out = M.pezzi_parlato([(50.0, 52.0)], 60.0, max_s=20)
    assert out == [(0.0, 20.0), (20.0, 40.0), (40.0, 50.0), (52.0, 60.0)]


def test_segmenti_clip_tagli_velocita_limite():
    p = M.valida_piano({"tipo": "clip", "clip": [{"id": 3, "inizio": 1, "fine": 7, "velocita": 2}, {"id": 4}]}, CTX)
    s = M.segmenti_clip(p, {3: {"durata": 10.0, "audio": True}, 4: {"durata": 6.0, "audio": False}})
    assert s[0] == {"clip": 3, "da": 1.0, "a": 7.0, "velocita": 2.0, "ruota": 0, "muto": False, "durata": 3.0}
    assert s[1]["muto"] is True and s[1]["durata"] == 6.0
    assert M.durata_segmenti(s, 0) == 9.0
    p2 = dict(p, durata=5)
    s2 = M.segmenti_clip(p2, {3: {"durata": 10.0, "audio": True}, 4: {"durata": 6.0, "audio": False}})
    assert M.durata_segmenti(s2, 0) == 5.0 and s2[-1]["a"] == 2.0 and s2[-1]["clip"] == 4


def test_segmenti_clip_senza_silenzi():
    p = M.valida_piano({"tipo": "clip", "clip": [{"id": 3}], "togli_silenzi": True}, CTX)
    s = M.segmenti_clip(p, {3: {"durata": 10.0, "audio": True}}, {3: [(2.0, 4.0), (7.0, 8.0)]})
    assert [(x["da"], x["a"]) for x in s] == [(0.0, 2.15), (3.85, 7.15), (7.85, 10.0)]


def test_segmenti_clip_video_illeggibile():
    p = M.valida_piano({"tipo": "clip", "clip": [{"id": 3}]}, CTX)
    with pytest.raises(M.VideoErrore):
        M.segmenti_clip(p, {3: {"durata": None}})


# ================================================================== 6. lettura delle informazioni (uscita di ffmpeg -i)
INFO_TEL = """Input #0, mov,mp4,m4a,3gp,3g2,mj2, from 'x.mp4':
  Duration: 00:01:02.53, start: 0.000000, bitrate: 17000 kb/s
  Stream #0:0[0x1](eng): Video: hevc (Main) (hvc1 / 0x31637668), yuv420p(tv, bt709), 1920x1080, 16800 kb/s, 30 fps (default)
      Side data:
        displaymatrix: rotation of -90.00 degrees
  Stream #0:1[0x2](eng): Audio: aac (LC) (mp4a / 0x6134706D), 44100 Hz, stereo, fltp, 192 kb/s (default)"""


@pytest.mark.parametrize("testo,atteso", [
    (INFO_TEL, {"durata": 62.53, "larghezza": 1080, "altezza": 1920, "rotazione": 270, "audio": True, "video": True}),
    ("Duration: 00:00:03.00\n  Stream #0:0: Video: h264, yuv420p, 320x240 [SAR 1:1 DAR 4:3], 25 fps",
     {"durata": 3.0, "larghezza": 320, "altezza": 240, "rotazione": 0, "audio": False, "video": True}),
    ("Duration: 00:00:05.50\n  Stream #0:0: Audio: mp3, 44100 Hz, stereo",
     {"durata": 5.5, "larghezza": None, "altezza": None, "rotazione": 0, "audio": True, "video": False}),
    ("Duration: 00:00:04.00\n Stream #0:0: Video: h264, 640x360\n    Metadata:\n      rotate          : 90",
     {"durata": 4.0, "larghezza": 360, "altezza": 640, "rotazione": 90, "audio": False, "video": True}),
    ("niente", {"durata": None, "larghezza": None, "altezza": None, "rotazione": 0, "audio": False, "video": False}),
])
def test_leggi_info(testo, atteso):
    assert M.leggi_info(testo) == atteso


def test_leggi_silenzi():
    t = ("[silencedetect @ 0x1] silence_start: 1.02\n[silencedetect @ 0x1] silence_end: 2.5 | silence_duration: 1.48\n"
         "[silencedetect @ 0x1] silence_start: -0.01\n[silencedetect @ 0x1] silence_end: 0.4\n"
         "[silencedetect @ 0x1] silence_start: 7.5\n")
    assert M.leggi_silenzi(t, 9.0) == [(1.02, 2.5), (0.0, 0.4), (7.5, 9.0)]
    assert M.leggi_silenzi("", 3) == []


# ================================================================== 7. riconoscimento dei file caricati
@pytest.mark.parametrize("testa,genere,demuxer", [
    (b"\x00\x00\x00\x20ftypisom\x00\x00\x02\x00", "video", "mov"), (b"\x00\x00\x00\x14ftypqt  \x00\x00", "video", "mov"),
    (b"\x00\x00\x00\x1cftypM4A \x00\x00", "audio", "mov"), (b"\x1a\x45\xdf\xa3\x9f\x42\x86\x81", "video", "matroska"),
    (b"RIFF\x24\x00\x00\x00WAVEfmt ", "audio", "wav"), (b"ID3\x04\x00\x00\x00\x00\x00", "audio", "mp3"),
    (b"\xff\xfb\x90\x64\x00", "audio", "mp3"), (b"OggS\x00\x02\x00\x00", "audio", "ogg"), (b"\xff\xf1\x50\x80", "audio", "aac"),
    (b"\x89PNG\r\n\x1a\n\x00\x00", "immagine", None), (b"\xff\xd8\xff\xe0\x00\x10JFIF", "immagine", None),
    (b"RIFF\x24\x00\x00\x00WEBPVP8 ", "immagine", None),
])
def test_riconosci(testa, genere, demuxer):
    r = SV.riconosci(testa + b"\x00" * 16)
    assert r and r["genere"] == genere and r["demuxer"] == demuxer


@pytest.mark.parametrize("testa", [b"MZ\x90\x00", b"<html><body>", b"#EXTM3U\n#EXT-X-VERSION:3\nhttp://x/a.ts",
                                   b"\x00\x00\x00\x18ftypheic\x00\x00", b"%PDF-1.7", b"ffconcat version 1.0\nfile '/etc/passwd'",
                                   b"", b"PK\x03\x04"])
def test_riconosci_rifiuta(testa):
    assert SV.riconosci(testa) is None


# ================================================================== 8. comandi ffmpeg
def _tutti_testo(cmd):
    assert isinstance(cmd, list) and all(isinstance(x, str) for x in cmd)
    return " ".join(cmd)


def test_comando_auto_struttura(tmp_path):
    p = piano_auto(durata=24)
    L = M.linea_auto(p, 3)
    foto = [str(tmp_path / f"f{k}.jpg") for k in range(3)]
    sc = [(str(tmp_path / "s0.png"), 10, 20, 0.3, 5.0, True), (str(tmp_path / "s1.png"), 0, 0, 1.2, 20.0, False)]
    cmd = M.comando_auto(foto, str(tmp_path / "ch.png"), L, sc, 270, 480, str(tmp_path / "o.mp4"), str(tmp_path / "v.mp3"),
                         (str(tmp_path / "m.wav"), "wav"), 0.2)
    t = _tutti_testo(cmd)
    g = cmd[cmd.index("-filter_complex") + 1]
    assert cmd.count("-i") == 3 + 1 + 2 + 2 and t.count("-protocol_whitelist file") == cmd.count("-i")
    assert g.count("zoompan") == 4 and g.count("xfade") == 3 and g.count("overlay=") == 2
    offs = [float(x) for x in re.findall(r"offset=([\d.]+)", g)]
    d = L["scene"][0]["durata"]
    assert all(abs(offs[k] - (k + 1) * (d - 0.5)) < 0.05 for k in range(3))
    assert "setpts=PTS-STARTPTS+1.200/TB" in g and "adelay=500|500" in g and "loudnorm" in g and "-stream_loop" in cmd
    assert cmd[-1].endswith("o.mp4") and cmd[-2] == "24.000" and cmd[-3] == "-t" and "http" not in t
    iv = [k for k, x in enumerate(cmd) if x.endswith("v.mp3")][0]
    assert cmd[iv - 1] == "-i" and cmd[iv - 2] == "mp3" and cmd[iv - 3] == "-f"


def test_comando_auto_senza_audio_ha_silenzio(tmp_path):
    p = piano_auto(musica=None, transizione="taglio", durata=20)
    L = M.linea_auto(p, 2)
    cmd = M.comando_auto([str(tmp_path / "a.jpg"), str(tmp_path / "b.jpg")], str(tmp_path / "c.png"), L, [], 270, 480,
                         str(tmp_path / "o.mp4"))
    g = cmd[cmd.index("-filter_complex") + 1]
    assert "anullsrc" in g and "concat=n=3:v=1:a=0" in g and "xfade" not in g


@pytest.mark.parametrize("ruota,filtro", [(0, None), (90, "transpose=1"), (180, "hflip,vflip"), (270, "transpose=2")])
def test_comando_taglio_rotazione(tmp_path, ruota, filtro):
    p = M.valida_piano({"tipo": "clip", "clip": [{"id": 3, "ruota": ruota}]}, CTX)
    s = M.segmenti_clip(p, {3: {"durata": 4.0, "audio": True}})
    cmd, T = M.comando_taglio(s, {3: (str(tmp_path / "c.mp4"), "mov")}, {}, p, 270, 480, str(tmp_path / "b.mp4"))
    g = cmd[cmd.index("-filter_complex") + 1]
    if filtro:
        assert filtro in g
    else:
        assert "transpose" not in g and "hflip" not in g
    assert T == 4.0


def test_comando_taglio_velocita_muto_e_pezzi(tmp_path):
    p = M.valida_piano({"tipo": "clip", "clip": [{"id": 3, "inizio": 1, "fine": 3, "velocita": 2}, {"id": 4, "muto": True}],
                        "transizione": "dissolvenza", "adatta": "ritaglia"}, CTX)
    s = M.segmenti_clip(p, {3: {"durata": 10.0, "audio": True}, 4: {"durata": 6.0, "audio": True}})
    cmd, T = M.comando_taglio(s, {3: (str(tmp_path / "a.mp4"), "mov"), 4: (str(tmp_path / "b.webm"), "matroska")}, {}, p,
                              270, 480, str(tmp_path / "o.mp4"))
    g = cmd[cmd.index("-filter_complex") + 1]
    assert "setpts=PTS/2.0000" in g and "atempo=2.0000" in g and "anullsrc" in g and "xfade" in g and "acrossfade" in g
    assert cmd[cmd.index("-ss") + 1] == "1.000" and cmd[cmd.index("-t") + 1] == "2.000"
    assert "matroska" in cmd and T == round(1.0 + 6.0 - 0.5, 3)
    assert "crop=270:480" in g and "boxblur" not in g


def test_comando_taglio_sfondo_sfocato_solo_se_serve(tmp_path):
    p = M.valida_piano({"tipo": "clip", "clip": [{"id": 3}, {"id": 4}]}, CTX)
    s = M.segmenti_clip(p, {3: {"durata": 2.0, "audio": False}, 4: {"durata": 2.0, "audio": False}})
    info = {3: {"larghezza": 1920, "altezza": 1080}, 4: {"larghezza": 1080, "altezza": 1920}}
    cmd, T = M.comando_taglio(s, {3: ("/x/a.mp4", "mov"), 4: ("/x/b.mp4", "mov")}, info, p, 270, 480, "/x/o.mp4")
    g = cmd[cmd.index("-filter_complex") + 1]
    assert g.count("boxblur") == 1 and "concat=n=2:v=1:a=1" in g


@pytest.mark.parametrize("path,dem", [("relativo.mp4", "mov"), ("-i", "mov"), ("/x/a.mp4", "hls"), ("/x/a.mp4", "concat"),
                                       ("/x/a.m3u8", "lavfi"), ("http://evil/a.mp4", "mov")])
def test_ingressi_rifiutati(path, dem):
    with pytest.raises(M.VideoErrore):
        M._ingresso_media(path, dem)


def test_comando_finitura_e_utilita(tmp_path):
    cmd = M.comando_finitura(str(tmp_path / "b.mp4"), 7.5, [(str(tmp_path / "s.png"), 5, 6, 0.0, 7.5, True)],
                             str(tmp_path / "o.mp4"), (str(tmp_path / "m.mp3"), "mp3"), 0.1, False)
    g = cmd[cmd.index("-filter_complex") + 1]
    assert "[0:v]" in g and "[0:a]" in g and "amix=inputs=2" in g and "loudnorm" not in g and cmd[cmd.index("-t") + 1] == "7.500"
    assert M.comando_info("/x/a.mp4", "mov")[-2:] == ["-i", "/x/a.mp4"]
    assert "silencedetect=n=-35dB:d=0.6" in M.comando_silenzi("/x/a.mp4", "mov")
    assert M.comando_audio_wav("/x/a.mp4", "mov", "/x/o.wav")[-1] == "/x/o.wav"
    assert "-frames:v" in M.comando_anteprima("/x/a.mp4", 1, "/x/a.jpg")
    for z in range(4):
        assert M.zoompan(z, 90, 270, 480).startswith("zoompan=") and "d=90:s=270x480" in M.zoompan(z, 90, 270, 480)


def test_ffmpeg_exe_trovato():
    assert os.path.exists(M.ffmpeg_exe())


# ================================================================== 9. esecuzione: lista, tempo massimo, annullamento
@pytest.mark.parametrize("cmd", ["ffmpeg -version", ["ffmpeg", 1], [], None])
def test_esegui_rifiuta_comandi_non_lista(cmd):
    with pytest.raises(M.VideoErrore):
        M.esegui(cmd, 5)


@serve_ffmpeg
def test_esegui_tempo_scaduto():
    t0 = time.monotonic()
    with pytest.raises(M.VideoErrore) as e:
        M.esegui([FFMPEG, "-nostdin", "-f", "lavfi", "-i", "testsrc=s=64x64:r=5", "-f", "null", "-"], 1.0)
    assert "troppo" in str(e.value) and time.monotonic() - t0 < 10


@serve_ffmpeg
def test_esegui_annullato():
    with pytest.raises(M.VideoErrore) as e:
        M.esegui([FFMPEG, "-nostdin", "-f", "lavfi", "-i", "testsrc=s=64x64:r=5", "-f", "null", "-"], 30, lambda: True)
    assert str(e.value) == "annullato"


@serve_ffmpeg
def test_esegui_errore_di_ffmpeg(tmp_path):
    rotto = tmp_path / "rotto.mp4"
    rotto.write_bytes(b"\x00\x00\x00\x20ftypisom" + os.urandom(500))
    with pytest.raises(M.VideoErrore):
        M.esegui([FFMPEG, "-nostdin", "-y", "-f", "mov", "-i", str(rotto), str(tmp_path / "o.mp4")], 20)
    assert "Duration" not in M.esegui([FFMPEG, "-hide_banner", "-nostdin", "-i", str(rotto)], 20) or True


# ================================================================== 10. grafica
@pytest.mark.parametrize("formato", ["9:16", "16:9", "1:1"])
@pytest.mark.parametrize("tipo", ["titolo", "prezzo", "punto", "logo", "testo", "sottotitolo"])
def test_grafica_dentro_il_fotogramma(formato, tipo):
    p = piano_auto(prezzo_grande=True, testi=[{"testo": "Promo di Natale lunghissima " * 3, "posizione": "basso", "grande": True}])
    w, h = M.dimensioni(formato, 540)
    s = {"tipo": tipo, "indice": 0, "da": 0, "a": 3, "testo": "una riga di prova\nseconda riga"}
    from PIL import Image
    logo = Image.open(io.BytesIO(png_logo())) if tipo == "logo" else None
    im, x, y = M.grafica(s, p, formato, w, h, logo)
    assert im.mode == "RGBA" and 0 <= x and 0 <= y and x + im.width <= w and y + im.height <= h
    assert im.getbbox() is not None


def test_scritte_non_si_sovrappongono_nel_verticale():
    p = piano_auto(prezzo_grande=True)
    w, h = M.dimensioni("9:16", 1080)
    caselle = {}
    for t in ("titolo", "prezzo", "punto"):
        im, x, y = M.grafica({"tipo": t, "indice": 0}, p, "9:16", w, h)
        caselle[t] = (y, y + im.height)
    assert caselle["titolo"][1] <= caselle["prezzo"][0] and caselle["prezzo"][1] <= caselle["punto"][0]
    im, x, y = M.grafica({"tipo": "sottotitolo", "testo": "riga uno\nriga due"}, p, "9:16", w, h)
    assert y >= caselle["punto"][1] - 5 and y + im.height <= h * 0.85


def test_foto_preparata_proporzioni_e_sfondo():
    from PIL import Image
    oriz = Image.open(io.BytesIO(M.prepara_foto(jpeg(w=800, h=450), 270, 480, 1.5)))
    assert oriz.size == (404, 720)
    simile = Image.open(io.BytesIO(M.prepara_foto(jpeg(w=450, h=800), 270, 480, 1.0)))
    assert simile.size == (270, 480)
    with pytest.raises(ValueError):
        M.prepara_foto(b"non una foto", 270, 480)


def test_chiusura_con_contatti():
    p = piano_auto()
    im = M.quadro_chiusura(p, 270, 480)
    assert im.size == (270, 480) and gialli(im) > 50                    # telefono e barra nel colore del salone


# ================================================================== 11. rendering vero (piccolo)
@pytest.fixture(scope="session")
def cartella_media(tmp_path_factory):
    return str(tmp_path_factory.mktemp("media_video"))


@serve_ffmpeg
@pytest.mark.parametrize("formato,dim", [("9:16", (270, 480)), ("16:9", (480, 270)), ("1:1", (270, 270))])
def test_rendering_auto(tmp_path, formato, dim):
    p = piano_auto(durata=20, formati=[formato])
    r = M.Rendering(str(tmp_path), lato_corto=270, timeout=120, preset="ultrafast", scala_foto=1.2)
    out = str(tmp_path / "o.mp4")
    inf = r.auto(p, [jpeg(), jpeg((30, 90, 180), 480, 640), jpeg((30, 150, 60))], formato, out)
    s = sonda(out)
    assert (s["w"], s["h"]) == dim and abs(s["durata"] - 20) < 0.2 and s["audio"]
    assert inf["foto"] == 3 and inf["durata"] == 20


@serve_ffmpeg
def test_rendering_auto_con_voce_logo_e_sottotitoli(tmp_path, cartella_media):
    from PIL import Image
    voce = open(media(cartella_media, "voce.mp3"), "rb").read()
    p = piano_auto(voce={"testo": "La Golf del 2019, pochi chilometri. A 14.900 euro. Vieni da WRC Auto!"}, sottotitoli=True,
                   formati=["9:16"])
    r = M.Rendering(str(tmp_path), lato_corto=270, timeout=120, preset="ultrafast", scala_foto=1.2)
    out = str(tmp_path / "o.mp4")
    inf = r.auto(p, [jpeg(), jpeg((30, 90, 180))], "9:16", out, Image.open(io.BytesIO(png_logo())), voce)
    s = sonda(out)
    assert abs(inf["voce_s"] - 6.0) < 0.2 and inf["durata"] == 20 and abs(s["durata"] - 20) < 0.2
    assert inf["scritte"] >= 6


@serve_ffmpeg
def test_rendering_fotogrammi_leggibili(tmp_path):
    """Prezzo e titolo davvero nel video (pixel), chiusura alla fine; i fotogrammi si guardano anche a occhio."""
    p = piano_auto(durata=20, prezzo_grande=True, formati=["9:16"])
    r = M.Rendering(str(tmp_path), lato_corto=360, timeout=120, preset="ultrafast", scala_foto=1.2)
    out = str(tmp_path / "o.mp4")
    r.auto(p, [jpeg((40, 40, 40)), jpeg((60, 60, 60))], "9:16", out)
    a = fotogramma(out, 3.0, str(tmp_path / "a.png"))
    z = fotogramma(out, 19.0, str(tmp_path / "z.png"))
    assert gialli(a, (0, int(640 * 0.5), 360, int(640 * 0.66))) > 300       # riquadro del prezzo dove deve stare
    assert gialli(a, (0, 0, 360, 100)) == 0
    assert gialli(z) > 50 and gialli(z, (0, int(640 * 0.5), 360, int(640 * 0.66))) < gialli(a, (0, int(640 * 0.5), 360, int(640 * 0.66)))


@serve_ffmpeg
def test_rendering_montaggio_completo(tmp_path, cartella_media):
    p = M.valida_piano({"tipo": "clip", "clip": [{"id": 1, "inizio": 0.5}, {"id": 2, "velocita": 2}, {"id": 3}],
                        "togli_silenzi": True, "sottotitoli": True, "transizione": "dissolvenza", "musica": "generata",
                        "testi": [{"testo": "Promo di Natale", "da": 0, "a": 2.5, "grande": True}]},
                       {"clip_ids": {1: 4.0, 2: 3.0, 3: 4.0}})
    fc = {1: (media(cartella_media, "parlato.mp4"), "mov"), 2: (media(cartella_media, "muto.mp4"), "mov"),
          3: (media(cartella_media, "ruotato.mp4"), "mov")}
    r = M.Rendering(str(tmp_path), lato_corto=270, timeout=120, preset="ultrafast")
    sentiti = []

    def trascrivi(wav):
        sentiti.append(len(wav))
        return "ciao a tutti questa è la prova"
    out = str(tmp_path / "o.mp4")
    inf = r.clip(p, fc, "9:16", out, trascrivi=trascrivi)
    s = sonda(out)
    assert (s["w"], s["h"]) == (270, 480) and s["audio"]
    assert inf["pezzi"] == 5 and abs(s["durata"] - inf["durata"]) < 0.2 and abs(inf["durata"] - 5.2) < 0.1
    assert inf["sottotitoli"] >= 1 and sentiti


@serve_ffmpeg
@pytest.mark.parametrize("formato,dim", [("16:9", (480, 270)), ("1:1", (270, 270))])
def test_rendering_montaggio_formati_e_webm(tmp_path, cartella_media, formato, dim):
    p = M.valida_piano({"tipo": "clip", "clip": [{"id": 1, "fine": 2}, {"id": 2, "ruota": 90}], "formati": [formato],
                        "adatta": "ritaglia", "musica": 5}, {"clip_ids": {1: 4.0, 2: 3.0}, "musica_ids": [5]})
    fc = {1: (media(cartella_media, "parlato.mp4"), "mov"), 2: (media(cartella_media, "verticale.webm"), "matroska")}
    r = M.Rendering(str(tmp_path), lato_corto=270, timeout=120, preset="ultrafast")
    out = str(tmp_path / "o.mp4")
    inf = r.clip(p, fc, formato, out, file_musica=(media(cartella_media, "musica.wav"), "wav"))
    s = sonda(out)
    assert (s["w"], s["h"]) == dim and abs(s["durata"] - 5.0) < 0.2 and abs(inf["durata"] - 5.0) < 0.05


@serve_ffmpeg
def test_rendering_rotazione_vera(tmp_path, cartella_media):
    """Il video del telefono con la rotazione nei metadati esce dritto (verticale) e riempie il 9:16 senza bande."""
    r = M.Rendering(str(tmp_path), lato_corto=270, timeout=60, preset="ultrafast")
    i = r.info(media(cartella_media, "ruotato.mp4"), "mov")
    assert i["rotazione"] in (90, 270) and i["larghezza"] < i["altezza"]
    p = M.valida_piano({"tipo": "clip", "clip": [{"id": 1}], "adatta": "sfocato"}, {"clip_ids": {1: 4.0}})
    out = str(tmp_path / "o.mp4")
    r.clip(p, {1: (media(cartella_media, "ruotato.mp4"), "mov")}, "9:16", out)
    f = fotogramma(out, 1.0, str(tmp_path / "f.png"))
    import statistics
    righe = [statistics.pstdev([sum(f.getpixel((x, y))) for x in range(0, 270, 9)]) for y in (5, 240, 470)]
    assert all(v > 20 for v in righe)                                   # immagine del video anche in alto e in basso


@serve_ffmpeg
def test_rendering_file_non_video(tmp_path):
    finto = tmp_path / "finto.mp4"
    finto.write_bytes(b"\x00\x00\x00\x20ftypisom" + b"\x00" * 3000)
    p = M.valida_piano({"tipo": "clip", "clip": [{"id": 1}]}, {"clip_ids": {1: None}})
    r = M.Rendering(str(tmp_path), lato_corto=270, timeout=30, preset="ultrafast")
    with pytest.raises(M.VideoErrore):
        r.clip(p, {1: (str(finto), "mov")}, "9:16", str(tmp_path / "o.mp4"))


@serve_ffmpeg
def test_rendering_tempo_massimo(tmp_path):
    r = M.Rendering(str(tmp_path), lato_corto=270, timeout=0.5, preset="ultrafast")
    time.sleep(0.6)
    with pytest.raises(M.VideoErrore):
        r.auto(piano_auto(), [jpeg()], "9:16", str(tmp_path / "o.mp4"))


def test_taglia_wav():
    import wave
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x01\x00" * 16000 * 3)
    pezzo = M.taglia_wav(buf.getvalue(), 1.0, 2.5)
    with wave.open(io.BytesIO(pezzo)) as r:
        assert r.getnframes() == 24000 and r.getframerate() == 16000


# ================================================================== 12. firma, intervalli
def test_firma_dei_link():
    adesso = time.time()
    u = SV.url_file(42, adesso=adesso)
    e, f = re.search(r"e=(\d+)&f=([0-9a-f]+)", u).groups()
    assert SV.firma_valida(42, e, f, adesso)
    assert not SV.firma_valida(43, e, f, adesso)                          # altro file
    assert not SV.firma_valida(42, str(int(e) + 3600), f, adesso)         # scadenza cambiata
    assert not SV.firma_valida(42, e, f, int(e) + 1)                      # scaduto
    assert not SV.firma_valida(42, "x", f, adesso) and not SV.firma_valida(42, e, "", adesso)
    assert not SV.firma_valida(42, str(int(adesso) + 10 ** 6), SV.firma(42, int(adesso) + 10 ** 6), adesso)   # troppo lontano
    assert SV.url_file(42, True, adesso).endswith("&scarica=1")


@pytest.mark.parametrize("h,tot,atteso", [
    (None, 100, None), ("bytes=0-", 100, (0, 99)), ("bytes=10-19", 100, (10, 19)), ("bytes=-10", 100, (90, 99)),
    ("bytes=90-500", 100, (90, 99)), ("items=0-1", 100, None), ("bytes=-", 100, None), ("bytes=5-1", 100, "errore"),
    ("bytes=100-", 100, "errore"),
])
def test_intervallo(h, tot, atteso):
    if atteso == "errore":
        with pytest.raises(ValueError):
            SV._intervallo(h, tot)
    else:
        assert SV._intervallo(h, tot) == atteso


def test_scelte_dei_tasti():
    assert SV._scelte({"rapido": "reel"})["formati"] == ["9:16"]
    assert SV._scelte({"rapido": "orizzontale"})["formati"] == ["16:9"]
    assert SV._scelte({"rapido": "sottotitoli"})["sottotitoli"] is True
    assert SV._scelte({"formati": "entrambi"})["formati"] == ["9:16", "16:9"]
    assert SV._scelte({"formati": "9:16,4:3"})["formati"] == ["9:16"]
    assert SV._scelte({"musica": True})["musica"] == "generata" and SV._scelte({"musica": "no"})["musica"] is None
    assert SV._scelte({"musica": 12})["musica"] == 12 and SV._scelte({"clip": "3, 4 x"})["clip"] == [3, 4]
    assert SV._scelte({"voce": "false"})["voce"] is False and "piano" in SV._scelte({"piano": {"tipo": "auto"}})


# ================================================================== 13. registro dei moduli e assistente
def test_modulo_registrato():
    assert "video" in MOD.MODULI
    MOD.ricarica()
    assert SV in MOD.moduli()
    assert {"crea_video_auto", "monta_video", "stato_video"} <= set(MOD.gestori())
    assert MOD.sezioni()["crea_video_auto"] == "video" and "studio_video.js" in MOD.script() and "Video" in MOD.prompt()
    assert any(n == "video" for n, _f in MOD.controlli())
    paths = {getattr(r, "path", None) for r in SA.ROTTE}
    assert {"/api/studio/video", "/api/studio/video/lavori", "/api/studio/video/carica", "/api/studio/video/file/{id:int}"} <= paths
    paths_sito = {getattr(r, "path", None) for r in A.routes}
    assert "/api/studio/video/carica" in paths_sito


def test_strumenti_video_ben_formati():
    tools = {t["name"]: t for t in C.tools()}
    nomi = [t["name"] for t in C.tools()]
    assert len(nomi) == len(set(nomi))
    for n in ("crea_video_auto", "monta_video", "stato_video"):
        assert tools[n]["input_schema"]["type"] == "object"
        for k, v in tools[n]["input_schema"]["properties"].items():
            assert isinstance(v.get("type"), str), (n, k)
        assert n not in C.conferme()
    assert C.sezione("monta_video") == "video"


def test_js_della_scheda():
    f = os.path.join(os.path.dirname(SA.__file__), "static", "scovo", "studio_video.js")
    js = open(f).read()
    assert 'registraTab("video", "Video"' in js and "Reel 9:16" in js and "Orizzontale" in js and "Sottotitoli" in js
    assert "innerHTML" in js and "esc(" in js and "eval(" not in js
    node = shutil.which("node")
    if node:
        assert subprocess.run([node, "--check", f], capture_output=True).returncode == 0


def test_worker_avvia_il_filo_video():
    src = open(os.path.join(os.path.dirname(SA.__file__), "..", "pipeline", "tempo_reale_worker.py")).read()
    assert "studio_video" in src and "STUDIO_VIDEO_WORKER" in src


def test_migrazione_solo_aggiunte():
    sql = open(os.path.join(os.path.dirname(__file__), "..", "db", "migrations", "078_studio_video.sql")).read()
    istruzioni = [s.strip() for s in re.sub(r"--[^\n]*", "", sql).split(";") if s.strip()]
    assert istruzioni and all(re.match(r"CREATE (TABLE|INDEX|UNIQUE INDEX) IF NOT EXISTS", s) for s in istruzioni)
    assert "DROP" not in sql.upper().replace("DROPS", "")


# ================================================================== 14. con Postgres vero
_PG: dict = {}
PEZZO_PROVA = 4096


def _conn_veloce(base):
    """Come in test_studio_q6: UN processo psql aperto per tutto il file (i file a pezzi fanno molte query)."""
    from tests import pg_vero

    class ConnVeloce(pg_vero.Conn):
        def __init__(self, d, nome):
            super().__init__(d, nome)
            self.p = subprocess.Popen(["psql", "-h", d, "-p", "54329", "-U", "postgres", "-d", nome, "-X", "-q", "-t", "-A",
                                       "-v", "ON_ERROR_STOP=0"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, text=True, bufsize=1)
            self.n = 0
            self._psql("SET synchronous_commit TO off")

        def _psql(self, sql):
            self.n += 1
            fine = f"__fine_{self.n}__"
            self.p.stdin.write(sql + ";\n\\echo " + fine + "\n")
            self.p.stdin.flush()
            righe = []
            while True:
                r = self.p.stdout.readline()
                if not r:
                    raise RuntimeError("psql chiuso")
                if r.strip() == fine:
                    break
                righe.append(r)
            testo = "".join(righe)
            if re.search(r"(?m)^(psql:.*?)?(ERROR|FATAL):", testo):
                raise RuntimeError(testo.strip()[:500])
            return testo

        def execute(self, sql, params=None):
            testo = pg_vero.componi(sql, params).strip().rstrip(";")
            low = testo.lower()
            if low.startswith(("select", "with")) or re.search(r"(?is)\breturning\b", testo):
                q = (f"SELECT coalesce(json_agg(_r_), '[]') FROM ({testo}) _r_" if low.startswith(("select", "with"))
                     else f"WITH _r_ AS ({testo}) SELECT coalesce(json_agg(_r_), '[]') FROM _r_")
                righe = [pg_vero._da_json(r) for r in json.loads(self._psql(q).strip() or "[]")]
                return pg_vero._Ris(righe, len(righe))
            out = self._psql(testo)
            m = re.search(r"(?m)^(?:UPDATE|DELETE|INSERT \d+) (\d+)\s*$", out)
            return pg_vero._Ris([], int(m.group(1)) if m else 0)

    try:
        c = ConnVeloce(base.d, base.db)
        assert c.execute("SELECT 1 AS uno").fetchone() == {"uno": 1}
        return c
    except Exception:
        return base


def _db():
    if "db" not in _PG:
        from tests import pg_vero
        db = pg_vero.nuovo_db("studio_video")
        if db is not None:
            db = _conn_veloce(db)
            db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
            db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it'), ('Altro Salone', 'a@example.it')")
            db.execute("CREATE TABLE service_usage (dealer_id BIGINT, service TEXT, ok BOOLEAN, at TIMESTAMPTZ DEFAULT now())")
            db.execute("CREATE TABLE ai_usage (task TEXT, model TEXT, input_tokens INT, output_tokens INT, web_searches INT, listing_id BIGINT)")
            pg_vero.migra_studio(db)                 # 12/12: tutte le migrazioni di gestionale e Studio (074-084)
            pg_vero.migra(db, "078_studio_video.sql")                       # idempotente
        _PG["db"] = db
    return _PG["db"]


@pytest.fixture
def db(monkeypatch):
    d = _db()
    if d is None:
        pytest.skip("Postgres per i test non disponibile")
    for t in ("studio_video_pezzi", "studio_video_file", "studio_video_lavori", "studio_video_limiti", "studio_avvisi",
              "gestionale_foto", "gestionale_auto", "gestionale_saloni", "studio_impostazioni"):
        d.execute(f"DELETE FROM {t}")
    monkeypatch.setattr(SV, "PEZZO", PEZZO_PROVA)                                   # pezzi piccoli: si provano davvero
    return d


def connetti_di(db):
    return lambda: db


def nuova_auto(db, did=1, marca="Volkswagen", modello="Golf", foto=2, prezzo=14900, stato="in_vendita") -> int:
    r = db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, anno, km, carburante, prezzo, stato, dotazioni) "
                   "VALUES (%s,%s,%s,2019,85000,'diesel',%s,%s,'[\"Navigatore\",\"Fari LED\"]') RETURNING id",
                   (did, marca, modello, prezzo, stato)).fetchone()
    colori = [(180, 30, 30), (30, 90, 180), (30, 150, 60), (120, 120, 20)]
    for k in range(foto):
        db.execute("INSERT INTO gestionale_foto (auto_id, posizione, contenuto) VALUES (%s,%s,%s)",
                   (r["id"], k, jpeg(colori[k % 4], 320, 240)))
    return r["id"]


def nuovo_clip(db, did, path, nome="clip.mp4") -> int:
    dati = open(path, "rb").read()
    info = SV.riconosci(dati[:64])
    return SV.salva_file(db, did, "clip", nome, dati, info["mime"], info["demuxer"])


def test_migrazione_idempotente_e_tabelle(db):
    from tests import pg_vero
    pg_vero.migra(db, "078_studio_video.sql")
    for t in ("studio_video_lavori", "studio_video_file", "studio_video_pezzi", "studio_video_limiti"):
        assert db.execute(f"SELECT count(*) AS n FROM {t}").fetchone()["n"] == 0


@pytest.mark.parametrize("dim", [0, 1, 4095, 4096, 4097, 3 * 4096 + 17])
def test_file_a_pezzi(db, dim, tmp_path):
    dati = os.urandom(dim)
    fid = SV.salva_file(db, 1, "uscita", "prova.mp4", dati, "video/mp4", "9:16")
    f = SV.file_del_salone(db, 1, fid)
    assert f["byte"] == dim and f["pezzi"] == max(1, -(-dim // 4096))
    assert SV.leggi_file(db, fid) == dati
    p = tmp_path / "x.bin"
    assert SV.scrivi_su_disco(db, fid, str(p)) == dim and p.read_bytes() == dati
    if dim > 10:
        for a, b in ((0, 0), (1, 9), (dim - 5, dim - 1), (4090, min(dim - 1, 4100))):
            assert SV.leggi_intervallo(db, f, a, b) == dati[a:b + 1]
    assert SV.file_del_salone(db, 2, fid) is None                         # un altro salone non lo vede


def test_limiti_del_salone(db):
    assert SV.limiti(db, 1)["clip_mb"] == SV.limiti_base()["clip_mb"]
    db.execute("INSERT INTO studio_video_limiti (dealer_id, limiti) VALUES (1, %s)",
               (json.dumps({"clip_mb": 5, "lavori_giorno": 999999, "giorni": -3, "boh": 4, "spazio_mb": "x"}),))
    lim = SV.limiti(db, 1)
    assert lim["clip_mb"] == 5 and lim["lavori_giorno"] == SV.TETTI["lavori_giorno"] and lim["giorni"] == 30
    assert "boh" not in lim and lim["spazio_mb"] == SV.limiti_base()["spazio_mb"]
    assert SV.limiti(db, 2)["clip_mb"] == SV.limiti_base()["clip_mb"]


def test_crea_lavoro_auto_per_id_e_per_testo(db):
    aid = nuova_auto(db)
    nuova_auto(db, marca="Fiat", modello="Panda", foto=1)
    a = SV.crea_lavoro(db, 1, {"auto_id": aid, "richiesta": "reel col prezzo grande"})
    assert a["ok"] and a["stato"] == "in_coda" and a["tipo"] == "auto" and "sezione Video" in a["messaggio"]
    b = SV.crea_lavoro(db, 1, {"testo": "panda", "rapido": "reel"})
    r = db.execute("SELECT * FROM studio_video_lavori WHERE id=%s", (b["lavoro_id"],)).fetchone()
    assert r["titolo"] == "Fiat Panda" and r["scelte"]["formati"] == ["9:16"] and r["dealer_id"] == 1


@pytest.mark.parametrize("caso,frase", [
    ("altro_salone", "non trovo quell'auto"), ("senza_foto", "non ha foto"), ("ambigua", "ne ho trovate 2"),
    ("niente", "non trovo"), ("vuota", "dimmi di quale auto"), ("venduta", "non trovo"),
])
def test_crea_lavoro_auto_rifiutato(db, caso, frase):
    if caso == "altro_salone":
        a = {"auto_id": nuova_auto(db, did=2)}
    elif caso == "senza_foto":
        a = {"auto_id": nuova_auto(db, foto=0)}
    elif caso == "ambigua":
        nuova_auto(db)
        nuova_auto(db)
        a = {"testo": "golf"}
    elif caso == "niente":
        nuova_auto(db)
        a = {"testo": "ferrari"}
    elif caso == "venduta":
        nuova_auto(db, stato="venduta")
        a = {"testo": "golf"}
    else:
        a = {}
    with pytest.raises(D.Errore) as e:
        SV.crea_lavoro(db, 1, a)
    assert frase in str(e.value)


def test_crea_lavoro_limiti(db):
    aid = nuova_auto(db)
    for _ in range(3):
        SV.crea_lavoro(db, 1, {"auto_id": aid})
    with pytest.raises(D.Errore, match="in preparazione"):
        SV.crea_lavoro(db, 1, {"auto_id": aid})
    assert SV.crea_lavoro(db, 2, {"auto_id": nuova_auto(db, did=2)})["ok"]     # gli altri saloni no
    db.execute("UPDATE studio_video_lavori SET stato='pronto' WHERE dealer_id=1")
    db.execute("INSERT INTO studio_video_limiti (dealer_id, limiti) VALUES (1, '{\"lavori_giorno\": 3}')")
    with pytest.raises(D.Errore, match="moltissimi"):
        SV.crea_lavoro(db, 1, {"auto_id": aid})
    db.execute("UPDATE studio_video_limiti SET limiti='{\"spazio_mb\": 1}' WHERE dealer_id=1")
    SV.salva_file(db, 1, "uscita", "grande.mp4", b"x" * (1024 * 1024 + 1), "video/mp4")
    with pytest.raises(D.Errore, match="spazio"):
        SV.crea_lavoro(db, 1, {"auto_id": aid})


def test_crea_lavoro_clip_solo_del_salone(db, cartella_media):
    mio = nuovo_clip(db, 1, media(cartella_media, "parlato.mp4"))
    suo = nuovo_clip(db, 2, media(cartella_media, "muto.mp4"))
    with pytest.raises(D.Errore, match="non è tuo"):
        SV.crea_lavoro(db, 1, {"tipo": "clip", "clip": [mio, suo]})
    with pytest.raises(D.Errore, match="non è tuo"):
        SV.crea_lavoro(db, 2, {"tipo": "clip", "clip": [mio]})
    x = SV.crea_lavoro(db, 1, {"tipo": "clip", "richiesta": "monta"})              # senza elenco: gli ultimi caricati
    r = db.execute("SELECT scelte FROM studio_video_lavori WHERE id=%s", (x["lavoro_id"],)).fetchone()
    assert r["scelte"]["clip"] == [mio]
    with pytest.raises(D.Errore, match="musica"):
        SV.crea_lavoro(db, 1, {"tipo": "clip", "clip": [mio], "musica": 99999})


def test_clip_senza_video_caricati(db):
    with pytest.raises(D.Errore, match="carica prima"):
        SV.crea_lavoro(db, 1, {"tipo": "clip", "richiesta": "monta i video"})


def test_coda_ordine_e_ripresa(db):
    aid = nuova_auto(db)
    a = SV.crea_lavoro(db, 1, {"auto_id": aid})["lavoro_id"]
    b = SV.crea_lavoro(db, 2, {"auto_id": nuova_auto(db, did=2)})["lavoro_id"]
    r1 = SV.prendi(db)
    assert r1["id"] == a and r1["stato"] == "in_corso" and r1["tentativi"] == 1
    r2 = SV.prendi(db)
    assert r2["id"] == b
    assert SV.prendi(db) is None
    # worker riavviato a metà: il lavoro fermo da troppo si riprende, fino a 3 tentativi
    db.execute("UPDATE studio_video_lavori SET iniziato = now() - interval '2 hours' WHERE id=%s", (a,))
    assert SV.prendi(db, bloccato_s=60)["id"] == a
    db.execute("UPDATE studio_video_lavori SET iniziato = now() - interval '3 hours', tentativi=3 WHERE id=%s", (a,))
    assert SV.prendi(db, bloccato_s=60) is None
    assert SV.pulizia(db)["fermi"] == 1
    assert db.execute("SELECT stato FROM studio_video_lavori WHERE id=%s", (a,)).fetchone()["stato"] == "errore"


def chiedi_finto(piano_extra=None, registro=None):
    def chiedi(system, testo):
        if registro is not None:
            registro.append(testo)
        p = json.loads(testo.split("DATI: ", 1)[1])["piano"]
        p.update(piano_extra or {})
        return p
    return chiedi


@serve_ffmpeg
def test_lavoro_auto_completo(db, cartella_media, tmp_path):
    aid = nuova_auto(db, foto=3)
    db.execute("INSERT INTO gestionale_saloni (dealer_id, slug, nome, telefono, comune) VALUES (1, 'wrc', 'WRC Auto', '348 242 5633', 'Sesto')")
    SV.salva_file(db, 1, "logo", "logo.png", png_logo(), "image/png")
    x = SV.crea_lavoro(db, 1, {"auto_id": aid, "richiesta": "reel e orizzontale con la voce", "voce": True})
    registro, letto = [], []
    voce = open(media(cartella_media, "voce.mp3"), "rb").read()
    out = SV.giro(connetti_di(db), chiedi=chiedi_finto({"prezzo_grande": True, "durata": 20,
                                                        "voce": {"testo": "La Golf che cercavi, a 14.900 euro."}}, registro),
                  tts=lambda t: (letto.append(t), voce)[1], lato=270, preset="ultrafast", scala_foto=1.2)
    assert out["ok"], out
    r = db.execute("SELECT * FROM studio_video_lavori WHERE id=%s", (x["lavoro_id"],)).fetchone()
    assert r["stato"] == "pronto" and r["piano_da"] == "ia" and r["piano"]["prezzo_grande"] and r["fase"] is None
    assert letto == ["La Golf che cercavi, a 14.900 euro."] and "WRC Auto" in registro[0] and "Golf" in registro[0]
    det = SV.lavoro(db, 1, x["lavoro_id"])
    assert [u["formato"] for u in det["uscite"]] == ["9:16", "16:9"] and det["anteprima"]
    for u in det["uscite"]:
        p = tmp_path / f"{u['id']}.mp4"
        SV.scrivi_su_disco(db, u["id"], str(p))
        s = sonda(str(p))
        assert abs(s["durata"] - 20) < 0.2 and s["audio"] and (s["w"], s["h"]) in ((270, 480), (480, 270))
    with pytest.raises(D.Errore):
        SV.lavoro(db, 2, x["lavoro_id"])                                    # un altro salone non lo vede
    assert SV.lavori(db, 2)["lavori"] == []


@serve_ffmpeg
def test_lavoro_montaggio_con_sottotitoli(db, cartella_media, tmp_path):
    a = nuovo_clip(db, 1, media(cartella_media, "parlato.mp4"), "VID 1.mp4")
    b = nuovo_clip(db, 1, media(cartella_media, "verticale.webm"), "VID 2.webm")
    x = SV.crea_lavoro(db, 1, {"tipo": "clip", "clip": [a, b], "richiesta": "taglia i primi 1 secondi e metti i sottotitoli"})
    out = SV.giro(connetti_di(db), chiedi=None, trascrivi=lambda wav: "ciao a tutti, ecco la nostra officina",
                  lato=270, preset="ultrafast")
    assert out["ok"], out
    r = db.execute("SELECT piano, piano_da FROM studio_video_lavori WHERE id=%s", (x["lavoro_id"],)).fetchone()
    assert r["piano_da"] == "regole" and r["piano"]["sottotitoli"] and r["piano"]["clip"][0]["inizio"] == 1
    det = SV.lavoro(db, 1, x["lavoro_id"])
    p = tmp_path / "o.mp4"
    SV.scrivi_su_disco(db, det["uscite"][0]["id"], str(p))
    s = sonda(str(p))
    assert (s["w"], s["h"]) == (270, 480) and abs(s["durata"] - 6.0) < 0.2       # 3 + 3 secondi
    f = db.execute("SELECT durata_s, larghezza, altezza FROM studio_video_file WHERE id=%s", (b,)).fetchone()
    assert abs(f["durata_s"] - 3.0) < 0.1 and (f["larghezza"], f["altezza"]) == (180, 320)


@serve_ffmpeg
def test_lavoro_piano_manuale_e_musica_del_salone(db, cartella_media):
    a = nuovo_clip(db, 1, media(cartella_media, "parlato.mp4"))
    m = SV.salva_file(db, 1, "musica", "mia.wav", open(media(cartella_media, "musica.wav"), "rb").read(), "audio/wav", "wav")
    x = SV.crea_lavoro(db, 1, {"tipo": "clip", "clip": [a], "piano": {"clip": [{"id": a, "fine": 2}], "musica": m,
                                                                      "formati": ["1:1"]}})
    out = SV.giro(connetti_di(db), lato=270, preset="ultrafast")
    assert out["ok"], out
    det = SV.lavoro(db, 1, x["lavoro_id"])
    assert det["piano_da"] == "manuale" and det["uscite"][0]["formato"] == "1:1" and abs(det["uscite"][0]["durata"] - 2) < 0.1


def test_lavoro_piano_manuale_sbagliato_errore(db, cartella_media):
    a = nuovo_clip(db, 1, media(cartella_media, "muto.mp4"))
    x = SV.crea_lavoro(db, 1, {"tipo": "clip", "clip": [a], "piano": {"clip": [{"id": a, "ruota": 33}]}})
    out = SV.giro(connetti_di(db), lato=270, preset="ultrafast")
    assert out["ok"] is False
    r = db.execute("SELECT stato, errore FROM studio_video_lavori WHERE id=%s", (x["lavoro_id"],)).fetchone()
    assert r["stato"] == "errore" and "90, 180 o 270" in r["errore"]


def test_lavoro_auto_tolta_dallo_stock(db):
    aid = nuova_auto(db)
    x = SV.crea_lavoro(db, 1, {"auto_id": aid})
    db.execute("DELETE FROM gestionale_auto WHERE id=%s", (aid,))
    out = SV.giro(connetti_di(db), lato=270, preset="ultrafast")
    assert out["ok"] is False and "stock" in out["errore"]


@serve_ffmpeg
def test_lavoro_voce_che_non_risponde(db):
    aid = nuova_auto(db, foto=1)
    x = SV.crea_lavoro(db, 1, {"auto_id": aid, "voce": True, "formati": "9:16"})

    def tts(t):
        raise RuntimeError("HTTP 500")
    out = SV.giro(connetti_di(db), tts=tts, lato=270, preset="ultrafast", scala_foto=1.1)
    assert out["ok"] and any("voce non riuscita" in n for n in out["note"])
    assert SV.lavoro(db, 1, x["lavoro_id"])["note"]


def test_annulla_ed_elimina(db):
    aid = nuova_auto(db)
    x = SV.crea_lavoro(db, 1, {"auto_id": aid})["lavoro_id"]
    with pytest.raises(D.Errore):
        SV.elimina_lavoro(db, 2, x)                                          # non è suo
    assert SV.elimina_lavoro(db, 1, x) == {"ok": True, "annullato": x}
    assert SV.prendi(db) is None                                             # annullato: il worker non lo prende
    fid = SV.salva_file(db, 1, "uscita", "v.mp4", b"abc", "video/mp4", "9:16", x)
    assert SV.elimina_lavoro(db, 1, x) == {"ok": True, "eliminato": x}
    assert db.execute("SELECT count(*) AS n FROM studio_video_file WHERE id=%s", (fid,)).fetchone()["n"] == 0


@serve_ffmpeg
def test_annullato_durante_il_lavoro_non_salva(db, monkeypatch):
    aid = nuova_auto(db, foto=1)
    x = SV.crea_lavoro(db, 1, {"auto_id": aid, "formati": "9:16"})["lavoro_id"]
    vero = M.Rendering.auto

    def auto_e_annulla(self, *a, **k):
        out = vero(self, *a, **k)
        db.execute("UPDATE studio_video_lavori SET stato='annullato' WHERE id=%s", (x,))
        return out
    monkeypatch.setattr(M.Rendering, "auto", auto_e_annulla)
    out = SV.giro(connetti_di(db), lato=270, preset="ultrafast", scala_foto=1.1)
    assert out == {"ok": False, "annullato": True}
    assert db.execute("SELECT count(*) AS n FROM studio_video_file WHERE lavoro_id=%s", (x,)).fetchone()["n"] == 0


def test_elimina_file_solo_del_salone(db):
    fid = SV.salva_file(db, 1, "clip", "a.mp4", b"\x00\x00\x00\x20ftypisom", "video/mp4", "mov")
    with pytest.raises(D.Errore):
        SV.elimina_file(db, 2, fid)
    out = SV.salva_file(db, 1, "uscita", "o.mp4", b"x", "video/mp4")
    with pytest.raises(D.Errore):
        SV.elimina_file(db, 1, out)                                          # le uscite si tolgono col lavoro
    assert SV.elimina_file(db, 1, fid)["ok"]


def test_pulizia_vecchi_e_caricamenti_a_meta(db):
    vecchio = SV.salva_file(db, 1, "clip", "a.mp4", b"x", "video/mp4", "mov")
    nuovo = SV.salva_file(db, 1, "clip", "b.mp4", b"x", "video/mp4", "mov")
    meta = SV.nuovo_file(db, 1, "clip", "c.mp4", "video/mp4", "mov")
    db.execute("UPDATE studio_video_file SET creato = now() - interval '40 days' WHERE id=%s", (vecchio,))
    db.execute("UPDATE studio_video_file SET creato = now() - interval '2 days' WHERE id=%s", (meta,))
    aid = nuova_auto(db)
    lid = SV.crea_lavoro(db, 1, {"auto_id": aid})["lavoro_id"]
    db.execute("UPDATE studio_video_lavori SET creato = now() - interval '40 days' WHERE id=%s", (lid,))
    out = SV.pulizia(db)
    assert out["file"] == 2 and out["lavori"] == 1
    rimasti = {r["id"] for r in db.execute("SELECT id FROM studio_video_file").fetchall()}
    assert rimasti == {nuovo}


def test_avvisi_video_pronto_una_volta(db):
    aid = nuova_auto(db)
    x = SV.crea_lavoro(db, 1, {"auto_id": aid})["lavoro_id"]
    db.execute("UPDATE studio_video_lavori SET stato='pronto' WHERE id=%s", (x,))
    adesso = D.ora().replace(hour=11)
    assert SV._controllo_video(db, 1, adesso) == 1
    assert SV._controllo_video(db, 1, adesso) == 0
    av = db.execute("SELECT titolo, testo FROM studio_avvisi WHERE dealer_id=1").fetchall()
    assert av[0]["titolo"] == "Il video Volkswagen Golf è pronto" and "sezione Video" in av[0]["testo"]
    assert SV._controllo_video(db, 2, adesso) == 0


# ------------------------------------------------------------------ strumenti dell'assistente
U1, U2 = {"id": 1, "role": "commerciante"}, {"id": 2, "role": "commerciante"}


def test_strumenti_assistente(db, cartella_media):
    aid = nuova_auto(db)
    out = C.esegui(db, U1, "crea_video_auto", {"testo": "golf", "richiesta": "reel col prezzo grande", "formati": "9:16"})
    assert out["ok"] and "sezione Video" in out["messaggio"]
    assert C.esegui(db, U2, "crea_video_auto", {"auto_id": aid})["errore"]       # l'auto di un altro salone
    assert "carica prima" in C.esegui(db, U1, "monta_video", {"richiesta": "monta"})["errore"]
    nuovo_clip(db, 1, media(cartella_media, "muto.mp4"))
    m = C.esegui(db, U1, "monta_video", {"richiesta": "metti i sottotitoli", "sottotitoli": True})
    assert m["ok"] and m["tipo"] == "clip"
    st = C.esegui(db, U1, "stato_video", {})
    assert [v["stato"] for v in st["video"]] == ["in coda", "in coda"]
    assert C.esegui(db, U2, "stato_video", {})["video"] == []
    assert C.esegui(db, U2, "stato_video", {"lavoro_id": out["lavoro_id"]})["errore"]


def test_assistente_con_modello_finto(db):
    nuova_auto(db)

    class _B(types.SimpleNamespace):
        def model_dump(self):
            return dict(self.__dict__)
    passi = [
        types.SimpleNamespace(content=[_B(type="tool_use", id="t1", name="crea_video_auto",
                                          input={"testo": "golf", "richiesta": "fammi un reel della Golf con il prezzo grande e la musica"})],
                              stop_reason="tool_use", usage=types.SimpleNamespace(input_tokens=1, output_tokens=1)),
        types.SimpleNamespace(content=[_B(type="text", text="Sto preparando il reel della Golf: ti avviso quando è pronto, lo trovi nella sezione Video.")],
                              stop_reason="end_turn", usage=types.SimpleNamespace(input_tokens=1, output_tokens=1)),
    ]
    out = C.chiedi(db, U1, "fammi un reel della Golf con il prezzo grande e la musica", crea=lambda **kw: passi.pop(0))
    assert out["passi"] == ["crea_video_auto"] and "video" in out["aggiorna"] and "sezione Video" in out["risposta"]
    r = db.execute("SELECT richiesta FROM studio_video_lavori WHERE dealer_id=1").fetchone()
    assert "prezzo grande" in r["richiesta"]


# ------------------------------------------------------------------ API
@pytest.fixture
def client(db, monkeypatch):
    chi = {"id": 1}

    def richiede(request, permesso):
        assert permesso == "studio"
        if chi["id"] == 99:
            A.err(403, "Il tuo account non ha accesso a questa sezione")
        if not request.headers.get("authorization"):
            A.err(401, "Accesso richiesto")
        return {"id": chi["id"], "role": "commerciante"}
    monkeypatch.setattr(A, "connect", lambda: db)
    monkeypatch.setattr(A, "richiede", richiede)
    c = TestClient(Starlette(routes=list(SA.ROTTE), exception_handlers={A.HTTPError: A.http_error}),
                   headers={"Authorization": "Bearer prova"})
    c.chi = chi
    return c


def test_api_pagina_e_lavori(client, db):
    aid = nuova_auto(db, foto=2)
    d = client.get("/api/studio/video").json()
    assert d["auto"][0]["id"] == aid and d["auto"][0]["foto"] == 2 and d["lavori"] == [] and set(d["file"]) == {"clip", "musica", "logo"}
    r = client.post("/api/studio/video/lavori", json={"auto_id": aid, "rapido": "reel", "musica": True})
    assert r.status_code == 200 and r.json()["ok"], r.text
    lid = r.json()["lavoro_id"]
    assert client.get(f"/api/studio/video/lavori/{lid}").json()["stato"] == "in_coda"
    assert client.post("/api/studio/video/lavori", json={"auto_id": 999999}).status_code == 400
    assert client.post("/api/studio/video/lavori", json={"auto_id": aid, "_x": 1, "richiesta": {"a": 1}}).status_code == 400
    client.chi["id"] = 2
    assert client.get(f"/api/studio/video/lavori/{lid}").status_code == 400
    assert client.delete(f"/api/studio/video/lavori/{lid}").status_code == 400
    assert client.get("/api/studio/video").json()["auto"] == []
    client.chi["id"] = 99
    assert client.get("/api/studio/video").status_code == 403
    client.chi["id"] = 1
    assert client.delete(f"/api/studio/video/lavori/{lid}").json()["annullato"] == lid


def test_api_caricamento_clip(client, db, cartella_media):
    dati = open(media(cartella_media, "parlato.mp4"), "rb").read()
    r = client.post("/api/studio/video/carica?tipo=clip&nome=../../VID%20001.mp4", content=dati)
    assert r.status_code == 200, r.text
    fid = r.json()["id"]
    f = db.execute("SELECT * FROM studio_video_file WHERE id=%s", (fid,)).fetchone()
    assert f["nome"] == "VID_001.mp4" and f["completo"] and f["byte"] == len(dati) and f["formato"] == "mov"
    assert f["pezzi"] == -(-len(dati) // 4096) and f["dealer_id"] == 1
    assert SV.leggi_file(db, fid) == dati
    assert client.get("/api/studio/video").json()["file"]["clip"][0]["id"] == fid


@pytest.mark.parametrize("tipo,contenuto,stato", [
    ("clip", b"<html>ciao</html>" * 10, 415), ("clip", b"#EXTM3U\nhttp://169.254.169.254/x.ts\n" * 3, 415),
    ("musica", b"\x00\x00\x00\x20ftypisom" + b"\x00" * 100, 415), ("logo", b"ID3" + b"\x00" * 100, 415),
    ("clip", b"", 400), ("film", b"\x1a\x45\xdf\xa3" + b"\x00" * 50, 400),
])
def test_api_caricamento_rifiutato(client, db, tipo, contenuto, stato):
    r = client.post(f"/api/studio/video/carica?tipo={tipo}&nome=x", content=contenuto)
    assert r.status_code == stato, r.text
    assert db.execute("SELECT count(*) AS n FROM studio_video_file").fetchone()["n"] == 0


def test_api_caricamento_troppo_grande(client, db):
    db.execute("INSERT INTO studio_video_limiti (dealer_id, limiti) VALUES (1, '{\"clip_mb\": 1}')")
    grande = b"\x1a\x45\xdf\xa3" + b"\x00" * (1024 * 1024 + 10)
    r = client.post("/api/studio/video/carica?tipo=clip&nome=a.webm", content=grande)
    assert r.status_code == 413
    assert db.execute("SELECT count(*) AS n FROM studio_video_file").fetchone()["n"] == 0
    assert db.execute("SELECT count(*) AS n FROM studio_video_pezzi").fetchone()["n"] == 0

    def a_pezzi():                                    # senza Content-Length: si ferma mentre legge
        for _ in range(300):
            yield b"\x1a\x45\xdf\xa3" + b"\x00" * 4092
    r = client.post("/api/studio/video/carica?tipo=clip&nome=a.webm", content=a_pezzi())
    assert r.status_code == 413
    assert db.execute("SELECT count(*) AS n FROM studio_video_pezzi").fetchone()["n"] == 0


def test_api_logo_e_musica(client, db, cartella_media):
    r = client.post("/api/studio/video/carica?tipo=logo&nome=logo.png", content=png_logo())
    assert r.status_code == 200, r.text
    f = db.execute("SELECT * FROM studio_video_file WHERE id=%s", (r.json()["id"],)).fetchone()
    assert f["mime"] == "image/png" and f["completo"] and f["larghezza"] == 300
    r = client.post("/api/studio/video/carica?tipo=musica&nome=base.wav", content=open(media(cartella_media, "musica.wav"), "rb").read())
    assert r.status_code == 200 and db.execute("SELECT formato FROM studio_video_file WHERE id=%s", (r.json()["id"],)).fetchone()["formato"] == "wav"
    d = client.get("/api/studio/video").json()
    assert len(d["file"]["logo"]) == 1 and len(d["file"]["musica"]) == 1 and d["spazio"]["usato_mb"] > 0


def test_api_scarica_firma_range(client, db):
    dati = os.urandom(10_000)
    aid = nuova_auto(db)
    lid = SV.crea_lavoro(db, 1, {"auto_id": aid})["lavoro_id"]
    fid = SV.salva_file(db, 1, "uscita", "Golf_9x16.mp4", dati, "video/mp4", "9:16", lid, durata_s=20)
    db.execute("UPDATE studio_video_lavori SET stato='pronto' WHERE id=%s", (lid,))
    u = SV.lavori(db, 1)["lavori"][0]["uscite"][0]
    assert u["formato"] == "9:16" and u["url"].startswith(f"/api/studio/video/file/{fid}?e=")
    anon = TestClient(Starlette(routes=list(SA.ROTTE), exception_handlers={A.HTTPError: A.http_error}))
    r = anon.get(u["url"])
    assert r.status_code == 200 and r.content == dati and r.headers["accept-ranges"] == "bytes"
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["content-type"] == "video/mp4"
    r = anon.get(u["url"], headers={"Range": "bytes=4000-8999"})
    assert r.status_code == 206 and r.content == dati[4000:9000] and r.headers["content-range"] == "bytes 4000-8999/10000"
    assert anon.get(u["url"], headers={"Range": "bytes=20000-"}).status_code == 416
    r = anon.get(u["scarica"])
    assert 'attachment; filename="Golf_9x16.mp4"' == r.headers["content-disposition"]
    assert anon.get(u["url"].replace("f=", "f=0")).status_code == 403
    assert anon.get(f"/api/studio/video/file/{fid}").status_code == 401                # senza firma serve l'accesso
    assert client.get(f"/api/studio/video/file/{fid}").content == dati
    client.chi["id"] = 2
    assert client.get(f"/api/studio/video/file/{fid}").status_code == 404                # un altro salone: non esiste
    assert client.delete(f"/api/studio/video/file/{fid}").status_code == 400


def test_api_elimina_file_caricato(client, db):
    r = client.post("/api/studio/video/carica?tipo=clip&nome=a.webm", content=b"\x1a\x45\xdf\xa3" + b"\x00" * 9000)
    fid = r.json()["id"]
    client.chi["id"] = 2
    assert client.delete(f"/api/studio/video/file/{fid}").status_code == 400
    client.chi["id"] = 1
    assert client.delete(f"/api/studio/video/file/{fid}").json()["ok"]
    assert db.execute("SELECT count(*) AS n FROM studio_video_pezzi").fetchone()["n"] == 0


# ------------------------------------------------------------------ controllo del video finito (14/12)
def _video_pronto(db, richiesta="reel col prezzo grande"):
    aid = nuova_auto(db)
    lid = SV.crea_lavoro(db, 1, {"auto_id": aid, "richiesta": richiesta})["lavoro_id"]
    fid = SV.salva_file(db, 1, "uscita", "golf.mp4", b"finto-video", "video/mp4", formato="9:16", lavoro_id=lid)
    fid = fid["id"] if isinstance(fid, dict) else fid
    db.execute("UPDATE studio_video_file SET durata_s=20, larghezza=1080, altezza=1920 WHERE id=%s", (fid,))
    db.execute("UPDATE studio_video_lavori SET stato='pronto' WHERE id=%s", (lid,))
    return lid


def test_controlla_video_buono_bocciato_e_onesto(db):
    lid = _video_pronto(db)
    fr = lambda video, durata: [jpeg(), jpeg((10, 10, 10))]
    viste = []

    def buono(system, contenuto):
        viste.append((system, contenuto))
        return {"ok": True, "problemi": [], "correzione": ""}, 0.01
    out = SV.controlla_video(db, 1, lid, chiedi=buono, fotogrammi=fr)
    assert out["controllato"] and out["ok"] is True and not out["problemi"] and "nota" not in out
    testo = viste[0][1][0]["text"]
    assert "prezzo grande" in testo and "Golf" in testo and sum(1 for b in viste[0][1] if b["type"] == "image") == 2
    # bocciato: i problemi tornano con la correzione e l'istruzione di rifare (al massimo 2 volte)
    male = lambda s, c: ({"ok": False, "problemi": ["il prezzo è tagliato dal bordo"], "correzione": "prezzo più piccolo"}, 0)
    out = SV.controlla_video(db, 1, None, chiedi=male, fotogrammi=fr)
    assert out["ok"] is False and "prezzo" in out["problemi"][0] and out["correzione"] == "prezzo più piccolo" and "2" in out["nota"]
    # "ok" con dei problemi scritti non passa
    assert SV.controlla_video(db, 1, lid, chiedi=lambda s, c: ({"ok": True, "problemi": ["nero"]}, 0), fotogrammi=fr)["ok"] is False

    # il controllo non risponde / risposta non chiara / fotogrammi illeggibili: ok resta None e lo si dice
    def rotto(s, c):
        raise RuntimeError("giù")
    for kw in ({"chiedi": rotto, "fotogrammi": fr}, {"chiedi": lambda s, c: ("boh", 0), "fotogrammi": fr},
               {"chiedi": buono, "fotogrammi": lambda v, d: []}):
        out = SV.controlla_video(db, 1, lid, **kw)
        assert out["ok"] is None and not out["controllato"] and "non dire che è perfetto" in out["nota"]
    # un altro salone non lo vede; un video non pronto non si controlla
    with pytest.raises(D.Errore):
        SV.controlla_video(db, 2, lid, chiedi=buono, fotogrammi=fr)
    db.execute("UPDATE studio_video_lavori SET stato='in_coda' WHERE id=%s", (lid,))
    with pytest.raises(D.Errore):
        SV.controlla_video(db, 1, lid, chiedi=buono, fotogrammi=fr)
    assert "controlla_video" in MOD.gestori() and "controlla_video" in SV.PROMPT
