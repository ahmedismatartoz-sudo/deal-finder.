"""Skovo Studio, modulo "video" (12/12): editor video del salone comandato a voce e dai tasti.

Cosa fa:
  1. VIDEO DI UN'AUTO DELLO STOCK dalle foto del gestionale (gestionale_foto): verticale 9:16 (Reels, TikTok, Stories)
     e orizzontale 16:9 (YouTube, portali), 20-45 secondi, foto con movimento lento, marca e modello, anno, km, prezzo
     (anche grande), 2-3 punti forti, logo o nome del salone, chiusura con i contatti; voce fuori campo facoltativa
     (testo breve scritto dall'IA o dai dati, voce da voce.tts con provider_studio: Cartesia) e musica facoltativa
     (solo nostra, generata, o caricata dal salone: mai musica di altri).
  2. MONTAGGIO DEI VIDEO CARICATI dal telefono: taglia inizio/fine, togli i silenzi, unisci, velocizza/rallenta,
     ruota, 9:16 (riempito o con lo sfondo sfocato), sottotitoli automatici (parlato trascritto con voce.stt, scritte
     grandi bruciate nel video), logo, testi, dissolvenze, volume uguale (loudnorm).
  3. La richiesta a parole diventa un PIANO JSON (studio_video_motore: schema, validazione, regole senza IA) scritto
     dal modello (ai.client.ask_json); il piano si rende con ffmpeg. Stesso piano = stesso video: i test usano piani
     scritti a mano e un modello finto.
  4. CODA: tabella studio_video_lavori; il lavoro pesante (ffmpeg) NON gira nel sito (REGOLE_DEPLOY.md, punto 3) ma nel
     worker del tempo reale (filo "studio-video", STUDIO_VIDEO_WORKER=1, predefinito). Solo per prove in locale:
     STUDIO_VIDEO_DOVE=web lo fa girare in un filo del sito.
  5. FILE nel database a pezzi da 1 MB (studio_video_file + studio_video_pezzi, migrazione 078): il repo salva già così
     foto e reel (niente disco persistente su Render, nessuno spazio file esterno). Si cancellano da soli dopo
     STUDIO_VIDEO_GIORNI giorni (30). Anteprima (JPEG + video con richieste Range), download, cancellazione.

Sicurezza: ogni query porta dealer_id (un salone vede e usa solo i suoi file, auto e lavori); nomi dei file puliti;
ffmpeg sempre con una lista di argomenti (mai shell), formato del file imposto e solo file locali
(-protocol_whitelist file), tempo massimo per lavoro; nessun indirizzo esterno come ingresso (le foto importate si
copiano solo da AutoScout24/Subito, come fa già il gestionale); il download è firmato e scade.

Variabili (tutte facoltative): STUDIO_VIDEO_WORKER (1), STUDIO_VIDEO_DOVE (worker|web), STUDIO_VIDEO_LATO (1080),
STUDIO_VIDEO_PRESET (veryfast), STUDIO_VIDEO_THREADS (2), STUDIO_VIDEO_GIORNI (30), STUDIO_VIDEO_CLIP_MB (200),
STUDIO_VIDEO_SPAZIO_MB (2000), STUDIO_VIDEO_GIORNO (20 video al giorno per salone), STUDIO_VIDEO_TEMPO_S (900),
STUDIO_VIDEO_MODEL (modello del piano; predefinito il veloce).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import shutil
import tempfile
import threading
import time

from . import studio_dati as D
from . import studio_video_motore as M

log = logging.getLogger("studio")

PEZZO = int(os.environ.get("STUDIO_VIDEO_PEZZO_KB", "1024")) * 1024
STATI = ("in_coda", "in_corso", "pronto", "errore", "annullato")
TIPI_CARICABILI = ("clip", "musica", "logo")
FIRMA_ORE = 6
INTERVALLO_S = float(os.environ.get("STUDIO_VIDEO_GIRO_S", "10"))


def _env_int(nome: str, predefinito: int) -> int:
    try:
        return int(os.environ.get(nome, predefinito))
    except ValueError:
        return predefinito


def limiti_base() -> dict:
    return {"clip_mb": _env_int("STUDIO_VIDEO_CLIP_MB", 200), "musica_mb": 20, "logo_mb": 5,
            "spazio_mb": _env_int("STUDIO_VIDEO_SPAZIO_MB", 2000), "lavori_giorno": _env_int("STUDIO_VIDEO_GIORNO", 20),
            "in_coda_max": 3, "durata_max_s": 90, "ingresso_max_s": 600, "clip_max": M.CLIP_MAX,
            "tempo_max_s": _env_int("STUDIO_VIDEO_TEMPO_S", 900), "giorni": _env_int("STUDIO_VIDEO_GIORNI", 30)}


TETTI = {"clip_mb": 2000, "musica_mb": 100, "logo_mb": 20, "spazio_mb": 50_000, "lavori_giorno": 500, "in_coda_max": 20,
         "durata_max_s": 180, "ingresso_max_s": 3600, "clip_max": M.CLIP_MAX, "tempo_max_s": 3600, "giorni": 365}


def limiti(conn, did: int) -> dict:
    """Limiti del salone: quelli di base (variabili d'ambiente) cambiati dalla riga di studio_video_limiti, se c'è."""
    out = limiti_base()
    try:
        r = conn.execute("SELECT limiti FROM studio_video_limiti WHERE dealer_id=%s", (did,)).fetchone()
    except Exception:
        conn.rollback()
        r = None
    extra = (r or {}).get("limiti") or {}
    if isinstance(extra, str):
        try:
            extra = json.loads(extra)
        except ValueError:
            extra = {}
    for k, v in (extra.items() if isinstance(extra, dict) else []):
        if k in out and isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
            out[k] = min(int(v), TETTI[k])
    return out


# ================================================================== riconoscimento dei file (dai primi byte)
def riconosci(testa: bytes) -> dict | None:
    """Tipo vero del file dai primi byte (mai dal nome o dal Content-Type): genere, lettore ffmpeg, mime, estensione."""
    t = bytes(testa[:64])
    if len(t) >= 12 and t[4:8] == b"ftyp":
        marca = t[8:12]
        if marca in (b"M4A ", b"M4B "):
            return {"genere": "audio", "demuxer": "mov", "mime": "audio/mp4", "ext": "m4a"}
        if marca == b"qt  ":
            return {"genere": "video", "demuxer": "mov", "mime": "video/quicktime", "ext": "mov"}
        if marca[:3] in (b"hei", b"mif", b"avi") or marca in (b"heic", b"heix", b"mif1", b"avif"):
            return None                               # foto HEIC/AVIF: non sono video
        return {"genere": "video", "demuxer": "mov", "mime": "video/mp4", "ext": "mp4"}
    if t.startswith(b"\x1a\x45\xdf\xa3"):
        return {"genere": "video", "demuxer": "matroska", "mime": "video/webm", "ext": "webm"}
    if t.startswith(b"RIFF") and t[8:12] == b"WAVE":
        return {"genere": "audio", "demuxer": "wav", "mime": "audio/wav", "ext": "wav"}
    if t.startswith(b"RIFF") and t[8:12] == b"WEBP":
        return {"genere": "immagine", "demuxer": None, "mime": "image/webp", "ext": "webp"}
    if t.startswith(b"ID3") or (len(t) > 1 and t[0] == 0xFF and t[1] in (0xFB, 0xF3, 0xF2, 0xE3)):
        return {"genere": "audio", "demuxer": "mp3", "mime": "audio/mpeg", "ext": "mp3"}
    if len(t) > 1 and t[0] == 0xFF and t[1] in (0xF1, 0xF9):
        return {"genere": "audio", "demuxer": "aac", "mime": "audio/aac", "ext": "aac"}
    if t.startswith(b"OggS"):
        return {"genere": "audio", "demuxer": "ogg", "mime": "audio/ogg", "ext": "ogg"}
    if t.startswith(b"\x89PNG\r\n\x1a\n"):
        return {"genere": "immagine", "demuxer": None, "mime": "image/png", "ext": "png"}
    if t.startswith(b"\xff\xd8\xff"):
        return {"genere": "immagine", "demuxer": None, "mime": "image/jpeg", "ext": "jpg"}
    return None


GENERE = {"clip": "video", "musica": "audio", "logo": "immagine"}


# ================================================================== file nel database, a pezzi
def _bytes(v) -> bytes:
    from .gestionale import _bytes as b
    return b(v) or b""


def nuovo_file(conn, did: int, tipo: str, nome: str, mime: str, formato: str | None = None,
               lavoro_id: int | None = None) -> int:
    r = conn.execute("INSERT INTO studio_video_file (dealer_id, lavoro_id, tipo, nome, mime, formato) "
                     "VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
                     (did, lavoro_id, tipo, M.nome_file(nome, tipo), mime, formato)).fetchone()
    return int(r["id"])


def aggiungi_pezzo(conn, fid: int, n: int, dati: bytes) -> None:
    conn.execute("INSERT INTO studio_video_pezzi (file_id, n, dati) VALUES (%s,%s,%s)", (fid, n, bytes(dati)))


def chiudi_file(conn, fid: int, byte: int, pezzi: int, sha: str, **meta) -> None:
    extra = {k: v for k, v in meta.items() if k in ("durata_s", "larghezza", "altezza") and v is not None}
    sets = ", ".join(f"{k}=%s" for k in extra)
    conn.execute(f"UPDATE studio_video_file SET completo=true, byte=%s, pezzi=%s, sha256=%s{', ' + sets if sets else ''} "
                 "WHERE id=%s", (byte, pezzi, sha, *extra.values(), fid))


def salva_file(conn, did: int, tipo: str, nome: str, dati: bytes, mime: str, formato: str | None = None,
               lavoro_id: int | None = None, **meta) -> int:
    """File intero (uscite, anteprime, logo) salvato a pezzi da PEZZO byte."""
    fid = nuovo_file(conn, did, tipo, nome, mime, formato, lavoro_id)
    n = 0
    for i in range(0, max(1, len(dati)), PEZZO):
        aggiungi_pezzo(conn, fid, n, dati[i:i + PEZZO])
        n += 1
    chiudi_file(conn, fid, len(dati), n, hashlib.sha256(dati).hexdigest(), **meta)
    conn.commit()
    return fid


def salva_da_disco(conn, did: int, tipo: str, nome: str, path: str, mime: str, formato: str | None = None,
                   lavoro_id: int | None = None, **meta) -> int:
    fid = nuovo_file(conn, did, tipo, nome, mime, formato, lavoro_id)
    h, n, tot = hashlib.sha256(), 0, 0
    with open(path, "rb") as f:
        while True:
            b = f.read(PEZZO)
            if not b:
                break
            aggiungi_pezzo(conn, fid, n, b)
            h.update(b)
            n += 1
            tot += len(b)
            conn.commit()
    chiudi_file(conn, fid, tot, n, h.hexdigest(), **meta)
    conn.commit()
    return fid


def file_del_salone(conn, did: int, fid, tipi=None, completo: bool = True) -> dict | None:
    """La riga del file SOLO se è del salone (e del tipo giusto)."""
    i = M._id(fid)
    if i is None:
        return None
    r = conn.execute("SELECT id, dealer_id, lavoro_id, tipo, nome, mime, formato, byte, pezzi, completo, durata_s, larghezza, "
                     "altezza, creato FROM studio_video_file WHERE id=%s AND dealer_id=%s", (i, did)).fetchone()
    if not r or (tipi and r["tipo"] not in tipi) or (completo and not r["completo"]):
        return None
    return dict(r)


def scrivi_su_disco(conn, fid: int, path: str) -> int:
    """Copia il file dal database al disco un pezzo alla volta (niente file interi in memoria)."""
    n = conn.execute("SELECT pezzi FROM studio_video_file WHERE id=%s", (fid,)).fetchone()["pezzi"]
    tot = 0
    with open(path, "wb") as f:
        for k in range(int(n or 0)):
            r = conn.execute("SELECT dati FROM studio_video_pezzi WHERE file_id=%s AND n=%s", (fid, k)).fetchone()
            b = _bytes(r["dati"]) if r else b""
            f.write(b)
            tot += len(b)
    conn.commit()
    return tot


def leggi_file(conn, fid: int) -> bytes:
    righe = conn.execute("SELECT dati FROM studio_video_pezzi WHERE file_id=%s ORDER BY n", (fid,)).fetchall()
    return b"".join(_bytes(r["dati"]) for r in righe)


def leggi_intervallo(conn, f: dict, da: int, a: int) -> bytes:
    """Byte da..a (compresi) leggendo solo i pezzi che servono."""
    p0, p1 = da // PEZZO, a // PEZZO
    righe = conn.execute("SELECT n, dati FROM studio_video_pezzi WHERE file_id=%s AND n BETWEEN %s AND %s ORDER BY n",
                         (f["id"], p0, p1)).fetchall()
    dati = b"".join(_bytes(r["dati"]) for r in righe)
    return dati[da - p0 * PEZZO: a - p0 * PEZZO + 1]


def spazio_usato(conn, did: int) -> int:
    r = conn.execute("SELECT COALESCE(sum(byte), 0) AS b FROM studio_video_file WHERE dealer_id=%s", (did,)).fetchone()
    return int(r["b"] or 0)


def elimina_file(conn, did: int, fid) -> dict:
    f = file_del_salone(conn, did, fid, TIPI_CARICABILI, completo=False)
    if not f:
        raise D.Errore("file non trovato")
    conn.execute("DELETE FROM studio_video_file WHERE id=%s AND dealer_id=%s", (f["id"], did))
    conn.commit()
    return {"ok": True, "eliminato": f["id"]}


def firma(fid: int, scade: int) -> str:
    from .auth import _secret
    return hmac.new(_secret(), f"studio-video:{int(fid)}:{int(scade)}".encode(), hashlib.sha256).hexdigest()[:32]


def url_file(fid: int, scarica: bool = False, adesso: float | None = None) -> str:
    """Indirizzo firmato (vale FIRMA_ORE ore): il lettore <video> e il download non possono mandare il token."""
    scade = int((adesso or time.time()) // 3600 * 3600 + FIRMA_ORE * 3600)
    return f"/api/studio/video/file/{int(fid)}?e={scade}&f={firma(fid, scade)}" + ("&scarica=1" if scarica else "")


def firma_valida(fid: int, e, f, adesso: float | None = None) -> bool:
    try:
        scade = int(e)
    except (TypeError, ValueError):
        return False
    if scade < (adesso or time.time()) or scade > (adesso or time.time()) + FIRMA_ORE * 3600 + 3600:
        return False
    return hmac.compare_digest(str(f or ""), firma(fid, scade))


# ================================================================== dati del salone e dell'auto
def salone(conn, did: int) -> dict:
    out = {}
    try:
        r = conn.execute("SELECT nome, telefono, indirizzo, comune FROM gestionale_saloni WHERE dealer_id=%s", (did,)).fetchone()
        out = dict(r) if r else {}
    except Exception:
        conn.rollback()
    if not out.get("nome"):
        d = conn.execute("SELECT name FROM dealers WHERE id=%s", (did,)).fetchone()
        out["nome"] = (d or {}).get("name") or ""
    return {k: M.pulisci_testo(v, 60) for k, v in out.items() if v}


AUTO_CAMPI = ("id, marca, modello, versione, anno, km, carburante, cambio, potenza_kw, prezzo, colore, dotazioni, targa, "
              "stato")


def auto_del_salone(conn, did: int, auto_id) -> dict | None:
    i = M._id(auto_id)
    if i is None:
        return None
    r = conn.execute(f"SELECT {AUTO_CAMPI} FROM gestionale_auto WHERE id=%s AND dealer_id=%s", (i, did)).fetchone()
    return dict(r) if r else None


def trova_auto(conn, did: int, a: dict) -> dict:
    """Auto dello stock per id o per testo (marca, modello, targa). D.Errore se non c'è o se è ambigua."""
    if a.get("auto_id") not in (None, ""):
        x = auto_del_salone(conn, did, a.get("auto_id"))
        if not x:
            raise D.Errore("non trovo quell'auto nel tuo stock")
        return x
    t = (D.testo(a.get("testo"), 200) or "").lower()
    if not t:
        raise D.Errore("dimmi di quale auto (marca e modello o targa)")
    filtro, par = D._filtro_testo(t)
    righe = conn.execute(f"SELECT {AUTO_CAMPI} FROM gestionale_auto g WHERE g.dealer_id=%s AND g.stato <> 'venduta' "
                         f"AND {filtro} ORDER BY g.in_stock_dal DESC, g.id DESC LIMIT 6", [did] + par).fetchall()
    if not righe:
        raise D.Errore(f"non trovo \"{t[:40]}\" tra le auto in vendita")
    if len(righe) > 1:
        nomi = ", ".join(f"{r['marca']} {r['modello']} {r['anno'] or ''} (id {r['id']})".replace("  ", " ") for r in righe[:5])
        raise D.Errore(f"ne ho trovate {len(righe)}: {nomi}. Quale?")
    return dict(righe[0])


def foto_auto(conn, did: int, auto_id: int) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT f.id FROM gestionale_foto f JOIN gestionale_auto a ON a.id=f.auto_id WHERE a.id=%s AND a.dealer_id=%s "
        "AND (f.contenuto IS NOT NULL OR f.origine_url IS NOT NULL) ORDER BY f.posizione, f.id", (auto_id, did)).fetchall()]


def contenuti_foto(conn, did: int, auto_id: int, ids: list[int] | None = None, massimo: int = M.FOTO_MAX) -> list[bytes]:
    """Byte delle foto dell'auto (solo del salone), nell'ordine del piano o del gestionale. Le foto importate si copiano
    dagli annunci solo come fa già il gestionale (indirizzi di AutoScout24/Subito)."""
    from . import gestionale as G
    righe = conn.execute(G._FOTO_SQL + "JOIN gestionale_auto a ON a.id=f.auto_id WHERE a.id=%s AND a.dealer_id=%s "
                         "ORDER BY f.posizione, f.id", (G.FOTO_RIPROVA_ORE, auto_id, did)).fetchall()
    per_id = {r["id"]: dict(r) for r in righe}
    ordine = [i for i in (ids or []) if i in per_id] or list(per_id)
    out = []
    for i in ordine[:massimo]:
        c = G._contenuto_foto(conn, per_id[i])
        if c:
            out.append(c)
    return out


def logo_salone(conn, did: int) -> bytes | None:
    r = conn.execute("SELECT id FROM studio_video_file WHERE dealer_id=%s AND tipo='logo' AND completo "
                     "ORDER BY creato DESC, id DESC LIMIT 1", (did,)).fetchone()
    return leggi_file(conn, r["id"]) if r else None


def file_tipo(conn, did: int, tipo: str, limite: int = 50) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT id, nome, mime, formato, byte, durata_s, larghezza, altezza, creato FROM studio_video_file "
        "WHERE dealer_id=%s AND tipo=%s AND completo ORDER BY creato DESC, id DESC LIMIT %s", (did, tipo, limite)).fetchall()]


# ================================================================== lavori
def _scelte(a: dict) -> dict:
    """Scelte dalla pagina o dall'assistente, pulite (tasti rapidi: reel = 9:16, orizzontale = 16:9, sottotitoli)."""
    s: dict = {}
    f = a.get("formati") or a.get("formato")
    rapido = str(a.get("rapido") or "").lower()
    if rapido in ("reel", "9:16", "verticale"):
        f = ["9:16"]
    elif rapido in ("orizzontale", "16:9", "youtube"):
        f = ["16:9"]
    elif rapido == "sottotitoli":
        s["sottotitoli"] = True
    if isinstance(f, str):
        f = ["9:16", "16:9"] if f in ("entrambi", "tutti") else [x.strip() for x in f.split(",")]
    if isinstance(f, list):
        f = [x for x in f if x in M.FORMATI][:2]
        if f:
            s["formati"] = f
    for k in ("voce", "sottotitoli", "togli_silenzi", "prezzo_grande"):
        if a.get(k) not in (None, ""):
            s[k] = D.vero(a[k])
    if a.get("musica") not in (None, ""):
        m = a["musica"]
        s["musica"] = (M._id(m) if M._id(m) else ("generata" if D.vero(m) else None)) if not isinstance(m, bool) else \
            ("generata" if m else None)
    clip = a.get("clip")
    if isinstance(clip, str):
        clip = [x for x in re.split(r"[,\s]+", clip) if x]
    if isinstance(clip, list):
        s["clip"] = [i for i in (M._id(x) for x in clip[:M.CLIP_MAX]) if i]
    if isinstance(a.get("piano"), dict):
        s["piano"] = a["piano"]
    # 12/12 (modulo social): servizio esterno (studio_video_servizi), vetrina di più auto, video da sottotitolare,
    # testo del presentatore (solo dati veri: lo scrive testo_presentatore se non lo detta il titolare)
    from . import studio_video_servizi as SVS
    if str(a.get("servizio") or "") in SVS.SERVIZI:
        s["servizio"] = str(a["servizio"])
    ve = a.get("vetrina")
    if isinstance(ve, list):
        s["vetrina"] = [i for i in (M._id(x) for x in ve[:VETRINA_MAX]) if i]
    if M._id(a.get("file_id")):
        s["file_id"] = M._id(a.get("file_id"))
    if a.get("testo_presentatore"):
        s["testo"] = M.pulisci_testo(a.get("testo_presentatore"), 900)
    return s


VETRINA_MAX = 6                        # auto in un video "le novità della settimana" (2 foto l'una, 20-45 secondi)
FOTO_PER_AUTO_VETRINA = 2


def crea_lavoro(conn, did: int, a: dict) -> dict:
    """Mette in coda un video (auto o montaggio). Controlla limiti, auto e file del salone."""
    from . import studio_video_servizi as SVS
    lim = limiti(conn, did)
    tipo = "clip" if (a.get("tipo") == "clip" or a.get("clip")) else (a["tipo"] if a.get("tipo") in ("avatar", "libero") else "auto")
    richiesta = M.pulisci_testo(a.get("richiesta"), 1500)
    scelte = _scelte(a)
    if tipo == "avatar" and not SVS.SERVIZI["heygen"].attivo():
        raise D.Errore("il presentatore virtuale non è ancora attivo (serve l'abbonamento HeyGen: chiedi all'assistenza). "
                       "Intanto posso farti il reel con la voce fuori campo")
    n = conn.execute("SELECT count(*) FILTER (WHERE stato IN ('in_coda','in_corso')) AS coda, "
                     "count(*) FILTER (WHERE creato > now() - interval '1 day') AS giorno "
                     "FROM studio_video_lavori WHERE dealer_id=%s", (did,)).fetchone()
    if int(n["coda"] or 0) >= lim["in_coda_max"]:
        raise D.Errore(f"hai già {n['coda']} video in preparazione: aspetta che finiscano")
    if int(n["giorno"] or 0) >= lim["lavori_giorno"]:
        raise D.Errore("hai fatto moltissimi video oggi: riprova domani")
    if spazio_usato(conn, did) >= lim["spazio_mb"] * 1024 * 1024:
        raise D.Errore("lo spazio dei video è pieno: cancella qualche video vecchio")
    auto_id, titolo = None, None
    if tipo == "auto" and scelte.get("vetrina"):
        buone = []
        for i in scelte["vetrina"]:
            x = auto_del_salone(conn, did, i)
            if x and x.get("stato") != "venduta" and foto_auto(conn, did, x["id"]) and x["id"] not in buone:
                buone.append(x["id"])
        if len(buone) < 2:
            raise D.Errore("per il video di più auto servono almeno 2 auto in vendita con le foto")
        scelte["vetrina"] = buone
        auto_id = buone[0]
        titolo = M.pulisci_testo(a.get("titolo"), 60) or f"{len(buone)} auto nuove"
        if scelte.get("sottotitoli"):
            scelte["voce"] = True                         # i sottotitoli di un video di foto sono quelli della voce
    elif tipo == "libero":                                 # 23/12 (studio_crea.crea_video): immagini e testi già controllati lì
        if not isinstance(a.get("libero"), dict):
            raise D.Errore("dimmi cosa mettere nel video")
        scelte = {"libero": a["libero"], **({"formati": scelte["formati"]} if scelte.get("formati") else {})}
        titolo = M.pulisci_testo(a.get("titolo") or a["libero"].get("titolo"), 60) or "Video"
    elif tipo in ("auto", "avatar"):
        x = trova_auto(conn, did, a)
        if not foto_auto(conn, did, x["id"]):
            raise D.Errore(f"la {x['marca']} {x['modello']} non ha foto: caricale nel gestionale")
        auto_id, titolo = x["id"], f"{x['marca']} {x['modello']}"
        if tipo == "avatar":
            scelte["servizio"] = "heygen"
            titolo = f"Presentatore: {titolo}"
        elif "servizio" not in scelte and not isinstance(scelte.get("piano"), dict):
            serv = SVS.per("montaggio")                   # Creatomate se il salone l'ha attivato, sennò ffmpeg nostro
            if serv:
                scelte["servizio"] = serv.nome
    elif scelte.get("servizio") and scelte.get("file_id"):
        f = file_del_salone(conn, did, scelte["file_id"], ("clip", "uscita"))
        if not f:
            raise D.Errore("quel video non c'è più (o non è tuo)")
        scelte["clip"] = [f["id"]] if f["tipo"] == "clip" else []      # un video caricato si può rifare anche da noi
        titolo = M.pulisci_testo(a.get("titolo"), 60) or f"Sottotitoli: {f['nome']}"[:60]
    else:
        clip = scelte.get("clip") or [r["id"] for r in recenti_clip(conn, did)]
        if not clip:
            raise D.Errore("carica prima i video nella sezione Video")
        buoni = [i for i in clip if file_del_salone(conn, did, i, ("clip",))]
        if len(buoni) != len(clip):
            raise D.Errore("uno dei video non c'è più (o non è tuo): ricaricalo")
        scelte["clip"] = buoni
        titolo = M.pulisci_testo(a.get("titolo"), 60) or f"Montaggio di {len(buoni)} video"
    m = scelte.get("musica")
    if isinstance(m, int) and not file_del_salone(conn, did, m, ("musica",)):
        raise D.Errore("quella musica non c'è più: ricaricala")
    r = conn.execute("INSERT INTO studio_video_lavori (dealer_id, tipo, titolo, richiesta, scelte, auto_id) "
                     "VALUES (%s,%s,%s,%s,%s,%s) RETURNING id, stato", (did, tipo, titolo, richiesta or None, D.J(scelte),
                                                                       auto_id)).fetchone()
    conn.commit()
    sveglia()
    log.info("STUDIO video in coda: salone %s, lavoro %s, %s", did, r["id"], tipo)
    return {"ok": True, "lavoro_id": r["id"], "stato": r["stato"], "titolo": titolo, "tipo": tipo,
            "servizio": scelte.get("servizio"),
            "messaggio": f"Sto preparando il video{' della ' + titolo if tipo == 'auto' and not scelte.get('vetrina') else ''}: "
                         "ci vogliono pochi minuti, ti avviso quando è pronto. Lo trovi nella sezione Video."}


def recenti_clip(conn, did: int, ore: int = 6) -> list[dict]:
    """Video caricati nelle ultime ore (quelli a cui pensa il titolare quando dice "monta i video"); almeno l'ultimo."""
    righe = conn.execute("SELECT id FROM studio_video_file WHERE dealer_id=%s AND tipo='clip' AND completo "
                         "AND creato > now() - make_interval(hours => %s) ORDER BY creato, id LIMIT %s",
                         (did, ore, M.CLIP_MAX)).fetchall()
    if righe:
        return [dict(r) for r in righe]
    r = conn.execute("SELECT id FROM studio_video_file WHERE dealer_id=%s AND tipo='clip' AND completo "
                     "ORDER BY creato DESC, id DESC LIMIT 1", (did,)).fetchone()
    return [dict(r)] if r else []


FRASI_STATO = {"in_coda": "in coda", "in_corso": "in preparazione", "pronto": "pronto", "errore": "non riuscito",
               "annullato": "annullato"}


def _lavoro_json(conn, r: dict, uscite: list | None = None) -> dict:
    x = {k: r.get(k) for k in ("id", "tipo", "stato", "titolo", "richiesta", "fase", "errore", "piano_da", "auto_id",
                               "creato", "finito")}
    x["stato_frase"] = FRASI_STATO.get(r.get("stato"), r.get("stato"))
    # 14/12: avanzamento per la pagina in tempo reale (fasi note del montaggio) e minuti passati
    ora = D.ora()
    try:
        if r.get("stato") == "in_corso" and r.get("iniziato"):
            x["da_min"] = round((ora - D.dt(r["iniziato"])).total_seconds() / 60, 1)
        elif r.get("stato") == "in_coda" and r.get("creato"):
            x["da_min"] = round((ora - D.dt(r["creato"])).total_seconds() / 60, 1)
    except Exception:
        pass
    f = str(r.get("fase") or "")
    x["avanzamento"] = {"pronto": 100, "in_coda": 0}.get(r.get("stato")) if r.get("stato") != "in_corso" else \
        next((v for k, v in (("salvataggio", 92), ("montaggio 16:9", 75), ("montaggio", 55), ("voce", 35), ("piano", 22),
                              ("lettura", 12), ("inizio", 5)) if f.startswith(k)), 8)
    es = r.get("esito") or {}
    if isinstance(es, str):
        try:
            es = json.loads(es)
        except ValueError:
            es = {}
    x["note"] = es.get("note") or []
    x["uscite"] = []
    for u in uscite or []:
        if u["tipo"] == "uscita":
            x["uscite"].append({"id": u["id"], "formato": u["formato"], "durata": u["durata_s"], "mb": round((u["byte"] or 0) / 1e6, 1),
                                "larghezza": u["larghezza"], "altezza": u["altezza"], "nome": u["nome"],
                                "url": url_file(u["id"]), "scarica": url_file(u["id"], True)})
        elif u["tipo"] == "anteprima":
            x["anteprima"] = url_file(u["id"])
    return x


def lavori(conn, did: int, a: dict | None = None) -> dict:
    a = a or {}
    lim = max(1, min(M._id(a.get("limite")) or 20, 50))
    righe = [dict(r) for r in conn.execute(
        "SELECT * FROM studio_video_lavori WHERE dealer_id=%s ORDER BY creato DESC, id DESC LIMIT %s", (did, lim)).fetchall()]
    ids = [r["id"] for r in righe]
    uscite: dict = {}
    if ids:
        for u in conn.execute("SELECT id, lavoro_id, tipo, formato, durata_s, byte, larghezza, altezza, nome FROM studio_video_file "
                              "WHERE dealer_id=%s AND lavoro_id = ANY(%s) AND completo ORDER BY id", (did, ids)).fetchall():
            uscite.setdefault(u["lavoro_id"], []).append(dict(u))
    out = [_lavoro_json(conn, r, uscite.get(r["id"])) for r in righe]
    if any(x["stato"] == "in_coda" for x in out):              # 14/12: posto in coda (la coda è di tutti i saloni)
        coda = [c["id"] for c in conn.execute("SELECT id FROM studio_video_lavori WHERE stato='in_coda' ORDER BY creato, id LIMIT 200").fetchall()]
        for x in out:
            if x["stato"] == "in_coda" and x["id"] in coda:
                x["posizione"] = coda.index(x["id"]) + 1
    return {"lavori": out, "server": stato_server(conn)}


def stato_server(conn) -> dict:
    """14/12: il server dei video è vivo? (un lavoro preso negli ultimi minuti, o la coda vuota)."""
    try:
        r = conn.execute("SELECT extract(epoch FROM now() - min(creato) FILTER (WHERE stato='in_coda')) AS attesa_s "
                         "FROM studio_video_lavori").fetchone()
    except Exception:
        conn.rollback()
        return {"ok": True}
    if r and r["attesa_s"] is not None and float(r["attesa_s"]) > 300:
        return {"ok": False, "frase": "Il server dei video è in ritardo: i video in coda partono appena si libera."}
    return {"ok": True}


def rifai(conn, did: int, a: dict) -> dict:
    """14/12: «Rifai»: lo stesso video (stessa richiesta e scelte) di nuovo in coda, come uno nuovo."""
    i = M._id(a.get("id"))
    r = conn.execute("SELECT * FROM studio_video_lavori WHERE id=%s AND dealer_id=%s", (i, did)).fetchone() if i else None
    if not r:
        raise D.Errore("video non trovato")
    if r["stato"] in ("in_coda", "in_corso"):
        raise D.Errore("è già in preparazione")
    sc = r.get("scelte") or {}
    if isinstance(sc, str):
        sc = json.loads(sc or "{}")
    nuovo = {**sc, "tipo": r["tipo"], "richiesta": a.get("richiesta") or r.get("richiesta") or "", "auto_id": r.get("auto_id")}
    if sc.get("testo"):                                  # 23/12: le parole dettate per il presentatore si perdevano
        nuovo.pop("testo")
        nuovo["testo_presentatore"] = sc["testo"]
    if isinstance(nuovo.get("musica"), str) and nuovo["musica"] == "generata":
        nuovo["musica"] = True
    return crea_lavoro(conn, did, nuovo)


def lavoro(conn, did: int, lid) -> dict:
    i = M._id(lid)
    r = conn.execute("SELECT * FROM studio_video_lavori WHERE id=%s AND dealer_id=%s", (i, did)).fetchone() if i else None
    if not r:
        raise D.Errore("video non trovato")
    us = [dict(u) for u in conn.execute("SELECT id, lavoro_id, tipo, formato, durata_s, byte, larghezza, altezza, nome "
                                        "FROM studio_video_file WHERE dealer_id=%s AND lavoro_id=%s AND completo ORDER BY id",
                                        (did, i)).fetchall()]
    out = _lavoro_json(conn, dict(r), us)
    out["piano"] = r.get("piano")
    return out


def elimina_lavoro(conn, did: int, lid) -> dict:
    """In coda o in preparazione: si annulla (il worker si ferma entro pochi secondi). Finito: si cancella con i file."""
    i = M._id(lid)
    r = conn.execute("SELECT id, stato FROM studio_video_lavori WHERE id=%s AND dealer_id=%s", (i, did)).fetchone() if i else None
    if not r:
        raise D.Errore("video non trovato")
    if r["stato"] in ("in_coda", "in_corso"):
        conn.execute("UPDATE studio_video_lavori SET stato='annullato', finito=now(), fase=NULL WHERE id=%s AND dealer_id=%s",
                     (i, did))
        conn.commit()
        return {"ok": True, "annullato": i}
    conn.execute("DELETE FROM studio_video_lavori WHERE id=%s AND dealer_id=%s", (i, did))
    conn.commit()
    return {"ok": True, "eliminato": i}


# ================================================================== il lavoro (worker)
PRENDI_SQL = ("UPDATE studio_video_lavori SET stato='in_corso', iniziato=now(), tentativi=tentativi+1, fase='inizio', "
              "errore=NULL WHERE id = (SELECT id FROM studio_video_lavori WHERE tentativi < 3 AND (stato='in_coda' OR "
              "(stato='in_corso' AND iniziato < now() - make_interval(secs => %s))) ORDER BY creato, id LIMIT 1 "
              "FOR UPDATE SKIP LOCKED) RETURNING *")


def prendi(conn, bloccato_s: int = 1800) -> dict | None:
    """Il prossimo lavoro (o uno rimasto a metà da un riavvio del worker), segnato in preparazione."""
    r = conn.execute(PRENDI_SQL, (bloccato_s,)).fetchone()
    conn.commit()
    return dict(r) if r else None


def _fase(conn, lid: int, fase: str) -> None:
    conn.execute("UPDATE studio_video_lavori SET fase=%s WHERE id=%s AND stato='in_corso'", (fase[:60], lid))
    conn.commit()


def _annullato(connetti, lid: int):
    ultimo = {"t": 0.0, "v": False}

    def f() -> bool:
        if time.monotonic() - ultimo["t"] < 5:
            return ultimo["v"]
        ultimo["t"] = time.monotonic()
        try:
            with connetti() as c:
                r = c.execute("SELECT stato FROM studio_video_lavori WHERE id=%s", (lid,)).fetchone()
                c.commit()
            ultimo["v"] = (not r) or r["stato"] != "in_corso"
        except Exception:
            ultimo["v"] = False
        return ultimo["v"]
    return f


def chiedi_ai(conn):
    """Funzione chiedi(system, testo) -> dict per il piano (modello veloce), o None se l'IA non c'è."""
    from ..ai import client as ai
    if not os.environ.get("ANTHROPIC_API_KEY") or not ai.available():
        return None
    model = os.environ.get("STUDIO_VIDEO_MODEL", ai.MODEL_FAST)

    def chiedi(system: str, testo: str):
        r = ai.ask_json("studio_video_piano", model, system, [{"type": "text", "text": testo}], max_tokens=1800,
                        usage_sink=ai.db_usage_sink(conn))
        conn.commit()
        return r.data
    return chiedi


def tts_studio(conn, did: int):
    from . import voce as V
    prov = V.provider_studio()
    if not prov:
        return None
    voce_id = (D.impostazioni(conn, did) or {}).get("voce")
    from .studio_crea import testo_parlato                # 23/12: il telefono si detta cifra per cifra («tre quattro otto»)
    return lambda testo: V.tts(testo_parlato(testo), prov, voce_id, massimo=V.MAX_TESTO * 4)


def stt_studio():
    from . import voce as V
    prov = V.provider_studio()
    if not prov:
        return None
    return lambda wav: V.stt(wav, "audio/wav", prov)


def scelte_di(r: dict) -> dict:
    s = r.get("scelte") or {}
    if isinstance(s, str):
        try:
            s = json.loads(s)
        except ValueError:
            s = {}
    return s if isinstance(s, dict) else {}


def prepara_piano(conn, r: dict, chiedi=None) -> tuple[dict, str, list, dict, dict]:
    """(piano valido, da dove, note, auto, salone) per il lavoro r. Le scelte vengono dalla pagina o dall'assistente."""
    did = r["dealer_id"]
    scelte = scelte_di(r)
    sal = salone(conn, did)
    auto, ctx = None, {"tipo": r["tipo"], "musica_ids": [x["id"] for x in file_tipo(conn, did, "musica")]}
    lim = limiti(conn, did)
    if r["tipo"] == "libero":
        from . import studio_crea as CR
        return CR.piano_libero(conn, did, scelte, sal), "tasti", list(scelte.get("note") or []), {}, sal
    if r["tipo"] == "auto" and scelte.get("vetrina"):
        piano, auto = piano_vetrina(conn, did, scelte, sal)
        M.completa_voce(piano, auto, sal)
        return piano, "tasti", list(scelte.get("note") or []), auto, sal
    if r["tipo"] == "auto":
        auto = auto_del_salone(conn, did, r.get("auto_id"))
        if not auto:
            raise M.VideoErrore("l'auto non è più nello stock")
        ctx.update(foto_ids=[f["id"] for f in foto_auto(conn, did, auto["id"])], auto_id=auto["id"])
    else:
        clip = {}
        for i in scelte.get("clip") or []:
            f = file_del_salone(conn, did, i, ("clip",))
            if not f:
                raise M.VideoErrore("uno dei video non c'è più: ricaricalo")
            clip[f["id"]] = f.get("durata_s")
        ctx.update(clip_ids=clip, durata_max=lim["durata_max_s"])
    base = M.piano_base(r["tipo"], auto, sal, scelte)
    note: list = []
    if isinstance(scelte.get("piano"), dict):
        piano, da = M.valida_piano({**scelte["piano"], "tipo": r["tipo"]}, ctx), "manuale"
    elif r.get("richiesta"):
        piano, da, note = M.piano_ai(r["richiesta"], base, ctx, chiedi, auto)
    else:
        piano, da = M.valida_piano(base, ctx), "tasti"
    M.completa_voce(piano, auto, sal)
    return piano, da, list(scelte.get("note") or []) + list(note or []), auto or {}, sal


def auto_vetrina(conn, did: int, ids: list) -> list[dict]:
    """Le auto della vetrina (solo del salone, ancora in vendita), nell'ordine scelto, con le prime foto."""
    out = []
    for i in ids or []:
        x = auto_del_salone(conn, did, i)
        if not x or x.get("stato") == "venduta":
            continue
        foto = [f["id"] for f in foto_auto(conn, did, x["id"])][:FOTO_PER_AUTO_VETRINA]
        if foto:
            out.append({**x, "foto_ids": foto})
    return out


def testo_voce_vetrina(auto: list, salone: dict) -> str:
    """Voce della vetrina senza IA: solo marca, modello, anno e prezzo veri."""
    pezzi = []
    for x in auto:
        s = f"{x['marca']} {x['modello']}" + (f" del {x['anno']}" if x.get("anno") else "")
        if x.get("prezzo"):
            s += f" a {M.euro(x['prezzo']).replace(' €', '')} euro"
        pezzi.append(s)
    t = f"Le novità da {salone.get('nome') or 'noi'}: " + "; ".join(pezzi) + ". Ti aspettiamo!"
    if len(t) > M.VOCE_MAX:                                  # troppe auto per la voce: solo i nomi
        t = f"Le novità da {salone.get('nome') or 'noi'}: " + ", ".join(f"{x['marca']} {x['modello']}" for x in auto) + ". Ti aspettiamo!"
    return M.pulisci_testo(t, M.VOCE_MAX)


def piano_vetrina(conn, did: int, scelte: dict, sal: dict) -> tuple[dict, dict]:
    """Piano di "le N auto nuove della settimana": 2 foto per auto, su ciascuna marca, modello, anno e prezzo veri."""
    auto = auto_vetrina(conn, did, scelte.get("vetrina"))
    if len(auto) < 2:
        raise M.VideoErrore("servono almeno 2 auto in vendita con le foto")
    foto = [i for x in auto for i in x["foto_ids"]]
    durata = max(M.AUTO_MIN_S, min(M.AUTO_MAX_S, round(M.CHIUSURA_S + 1 + len(foto) * 2.6, 1)))
    base = {"tipo": "auto", "formati": scelte.get("formati") or ["9:16"], "durata": durata, "foto": foto,
            "titolo": M.pulisci_testo(scelte.get("titolo"), 48) or "Le novità della settimana", "sottotitolo": sal.get("nome") or "",
            "prezzo": None, "punti": [], "musica": scelte.get("musica", "generata"), "transizione": "dissolvenza",
            "adatta": "ritaglia", "auto_id": auto[0]["id"],
            "voce": {"testo": testo_voce_vetrina(auto, sal)} if scelte.get("voce") else None,
            "sottotitoli": bool(scelte.get("sottotitoli") and scelte.get("voce")),
            "chiusura": {"titolo": sal.get("nome") or "", "telefono": sal.get("telefono") or "",
                         "indirizzo": ", ".join(x for x in (sal.get("indirizzo"), sal.get("comune")) if x), "testo": "Ti aspettiamo!"}}
    # scritta di ogni auto sulle sue foto: stessi tempi della linea del motore
    linea = M.linea_auto({**base, "testi": []}, len(foto))
    t, inizi = 0.0, []
    for sc in linea["scene"]:
        inizi.append(t)
        t += sc["durata"] - linea["transizione"]
    testi, k = [], 0
    for x in auto:
        n = len(x["foto_ids"])
        if k >= len(linea["scene"]) - 1:
            break
        da = round(inizi[k] + 0.3, 2)
        fine_k = min(k + n, len(linea["scene"]) - 1)
        a = round(inizi[fine_k] - 0.1, 2)
        s = " · ".join(v for v in (f"{x['marca']} {x['modello']}", str(x.get("anno") or ""),
                                   M.euro(x["prezzo"]) if x.get("prezzo") else "") if v)
        testi.append({"testo": s, "da": da, "a": max(a, da + 1), "posizione": "centro", "grande": True})
        k += n
    base["testi"] = testi[:M.TESTI_MAX]
    ctx = {"tipo": "auto", "foto_ids": foto, "auto_id": auto[0]["id"],
           "musica_ids": [f["id"] for f in file_tipo(conn, did, "musica")]}
    return M.valida_piano(base, ctx), auto[0]


def esegui_lavoro(connetti, r: dict, chiedi=None, tts=None, trascrivi=None, lato: int | None = None,
                  preset: str | None = None, scala_foto: float | None = None) -> dict:
    """Fa il video del lavoro r (già preso con prendi). connetti() = connessione nuova (context manager).
    chiedi/tts/trascrivi: None = quelli veri (IA, voce Cartesia); i test passano funzioni finte."""
    lid, did = r["id"], r["dealer_id"]
    if scelte_di(r).get("servizio"):
        # 12/12: servizio esterno (Creatomate, Submagic, HeyGen). None = non c'è o non è riuscito: motore interno
        from . import studio_video_servizi as SVS
        fatto = SVS.esegui(connetti, r)
        if fatto is not None:
            return fatto
    lato = lato or _env_int("STUDIO_VIDEO_LATO", 1080)
    preset = preset or os.environ.get("STUDIO_VIDEO_PRESET", "veryfast")
    cartella = tempfile.mkdtemp(prefix="studio_video_")
    t0 = time.time()
    try:
        with connetti() as conn:
            lim = limiti(conn, did)
        rend = M.Rendering(cartella, lato, lim["tempo_max_s"], _annullato(connetti, lid), preset,
                           _env_int("STUDIO_VIDEO_THREADS", 2), scala_foto or float(os.environ.get("STUDIO_VIDEO_SCALA", "1.6")))
        file_clip, info = {}, {}
        if r["tipo"] == "clip":
            # prima si leggono i video (durate vere per il piano: "taglia gli ultimi 2 secondi")
            with connetti() as conn:
                _fase(conn, lid, "lettura dei video")
                for i in scelte_di(r).get("clip") or []:
                    f = file_del_salone(conn, did, i, ("clip",))
                    if not f or f["formato"] not in M.DEMUXER_OK:
                        raise M.VideoErrore("uno dei video non c'è più: ricaricalo")
                    if f["id"] in file_clip:
                        continue
                    path = os.path.join(cartella, f"clip_{f['id']}.{'webm' if f['formato'] == 'matroska' else 'mp4'}")
                    scrivi_su_disco(conn, f["id"], path)
                    file_clip[f["id"]] = (path, f["formato"])
            info = {i: rend.info(p, d) for i, (p, d) in file_clip.items()}
            for x in info.values():
                if not x.get("video") or not x.get("durata"):
                    raise M.VideoErrore("un file caricato non è un video leggibile")
            if sum(float(x.get("durata") or 0) for x in info.values()) > lim["ingresso_max_s"]:
                raise M.VideoErrore(f"i video insieme superano i {lim['ingresso_max_s'] // 60} minuti: usane di più corti")
            with connetti() as conn:
                for i, x in info.items():
                    conn.execute("UPDATE studio_video_file SET durata_s=%s, larghezza=%s, altezza=%s WHERE id=%s AND dealer_id=%s",
                                 (x.get("durata"), x.get("larghezza"), x.get("altezza"), i, did))
                conn.commit()
        with connetti() as conn:
            _fase(conn, lid, "piano")
            if chiedi is None and r.get("richiesta"):
                chiedi = chiedi_ai(conn)
            piano, da, note, auto, sal = prepara_piano(conn, r, chiedi)
            conn.execute("UPDATE studio_video_lavori SET piano=%s, piano_da=%s WHERE id=%s",
                         (D.J(piano), da, lid))
            conn.commit()
            logo = M.apri_logo(logo_salone(conn, did)) if piano.get("logo") else None
            file_musica = None
            if isinstance(piano.get("musica"), int):
                f = file_del_salone(conn, did, piano["musica"], ("musica",))
                if f and f["formato"] in M.DEMUXER_OK:
                    path = os.path.join(cartella, f"musica_caricata.{'m4a' if f['formato'] == 'mov' else f['formato']}")
                    scrivi_su_disco(conn, f["id"], path)
                    file_musica = (path, f["formato"])
                else:
                    piano["musica"] = "generata"
            voce_mp3 = None
            if piano.get("voce"):
                _fase(conn, lid, "voce")
                if tts is None:
                    tts = tts_studio(conn, did)
                if tts is None:
                    note.append("voce non configurata: video senza voce")
                else:
                    try:
                        voce_mp3 = tts(piano["voce"]["testo"])
                    except Exception as e:
                        note.append(f"voce non riuscita ({type(e).__name__}): video senza voce")
            foto, intere = [], ()
            if r["tipo"] == "libero":
                from . import studio_crea as CR
                foto, intere = CR.immagini_libero(conn, did, scelte_di(r)["libero"], note)
                if not foto:
                    raise M.VideoErrore("le immagini del video non ci sono più: rimandamele")
            elif r["tipo"] == "auto" and scelte_di(r).get("vetrina"):
                for x in auto_vetrina(conn, did, scelte_di(r)["vetrina"]):
                    foto += contenuti_foto(conn, did, x["id"], x["foto_ids"], FOTO_PER_AUTO_VETRINA)
                if not foto:
                    raise M.VideoErrore("le foto delle auto non si aprono")
            elif r["tipo"] == "auto":
                foto = contenuti_foto(conn, did, auto["id"], piano.get("foto"))
                if not foto:
                    raise M.VideoErrore("le foto dell'auto non si aprono")
        if r["tipo"] == "clip" and piano.get("sottotitoli") and trascrivi is None:
            trascrivi = stt_studio()
            if trascrivi is None:
                note.append("trascrizione non configurata: niente sottotitoli")
        uscite = []
        for formato in piano["formati"]:
            with connetti() as conn:
                _fase(conn, lid, f"montaggio {formato}")
            out = os.path.join(cartella, f"uscita_{formato.replace(':', 'x')}.mp4")
            if r["tipo"] in ("auto", "libero"):
                inf = rend.auto(piano, foto, formato, out, logo, voce_mp3, file_musica, intere)
            else:
                inf = rend.clip(piano, file_clip, formato, out, logo, file_musica, trascrivi, lim["durata_max_s"], info)
            uscite.append((out, inf))
        prev = rend.anteprima(uscite[0][0], uscite[0][1]["durata"]) if uscite else None
        with connetti() as conn:
            st = conn.execute("SELECT stato FROM studio_video_lavori WHERE id=%s", (lid,)).fetchone()
            if not st or st["stato"] != "in_corso":
                return {"ok": False, "annullato": True}
            _fase(conn, lid, "salvataggio")
            nome = M.nome_file(r.get("titolo") or "video", "video")
            ids = []
            for out, inf in uscite:
                ids.append(salva_da_disco(conn, did, "uscita", f"{nome}_{inf['formato'].replace(':', 'x')}.mp4", out,
                                          "video/mp4", inf["formato"], lid, durata_s=inf["durata"],
                                          larghezza=inf["larghezza"], altezza=inf["altezza"]))
            if prev:
                salva_file(conn, did, "anteprima", f"{nome}.jpg", prev, "image/jpeg", None, lid)
            esito = {"uscite": ids, "secondi_lavoro": round(time.time() - t0, 1), "note": note, "passi_s": rend.log[-12:],
                     "dettagli": [inf for _o, inf in uscite]}
            conn.execute("UPDATE studio_video_lavori SET stato='pronto', finito=now(), fase=NULL, esito=%s WHERE id=%s "
                         "AND stato='in_corso'", (D.J(esito), lid))
            conn.commit()
        log.warning("STUDIO_VIDEO pronto: salone %s, lavoro %s, %s, %.0fs", did, lid, r["tipo"], time.time() - t0)
        return {"ok": True, **esito}
    except (M.VideoErrore, M.PianoErrore, D.Errore) as e:
        msg = str(e)
        if msg == "annullato":
            return {"ok": False, "annullato": True}
        _errore(connetti, lid, msg)
        return {"ok": False, "errore": msg}
    except Exception as e:
        log.warning("STUDIO_VIDEO lavoro %s: %s %s", lid, type(e).__name__, str(e)[:300])
        _errore(connetti, lid, "c'è stato un problema tecnico: riprova")
        return {"ok": False, "errore": type(e).__name__}
    finally:
        shutil.rmtree(cartella, ignore_errors=True)


def _errore(connetti, lid: int, msg: str) -> None:
    try:
        with connetti() as conn:
            conn.execute("UPDATE studio_video_lavori SET stato='errore', finito=now(), fase=NULL, errore=%s WHERE id=%s "
                         "AND stato='in_corso'", (msg[:300], lid))
            conn.commit()
    except Exception:
        pass


def pulizia(conn) -> dict:
    """File e lavori più vecchi dei giorni del salone, caricamenti lasciati a metà, lavori fermi dopo 3 tentativi."""
    g = limiti_base()["giorni"]
    protezione = ""
    if conn.execute("SELECT to_regclass('studio_social_post') AS t").fetchone()["t"]:
        protezione = (" AND NOT EXISTS (SELECT 1 FROM studio_social_post p WHERE p.lavoro_id=v.id "
                      "AND p.stato IN ('programmato','in_pubblicazione'))")
    a = conn.execute("DELETE FROM studio_video_lavori v WHERE creato < now() - make_interval(days => %s)"
                     + protezione + " RETURNING id", (g,)).fetchall()
    b = conn.execute("DELETE FROM studio_video_file WHERE lavoro_id IS NULL AND ((creato < now() - make_interval(days => %s)) "
                     "OR (NOT completo AND creato < now() - interval '1 day')) RETURNING id", (g,)).fetchall()
    c = conn.execute("UPDATE studio_video_lavori SET stato='errore', errore='non riuscito dopo 3 tentativi', finito=now(), fase=NULL "
                     "WHERE stato='in_corso' AND tentativi >= 3 AND iniziato < now() - interval '2 hours' RETURNING id").fetchall()
    conn.commit()
    return {"lavori": len(a), "file": len(b), "fermi": len(c)}


_sveglia = threading.Event()
_filo: dict = {}


def sveglia() -> None:
    """Un lavoro nuovo: il filo (se gira in questo processo) parte subito invece di aspettare il giro."""
    _sveglia.set()
    if os.environ.get("STUDIO_VIDEO_DOVE") == "web" and not os.environ.get("PYTEST_CURRENT_TEST"):
        avvia_nel_sito()


CHIAVI_FRESCHE_S = 30.0                # un lavoro non rilegge l'archivio se è stato letto da meno di così
_detto: dict = {}                      # righe di log "una volta sola" di questo processo


def firma_possibile() -> bool:
    """15/12: questo processo può firmare i link dei file (e aprire l'archivio delle chiavi)? Su Render, senza
    SECRET_KEY, no: è il worker del tempo reale. Lì i video non si prendono (vedi filo_worker)."""
    try:
        from .auth import _secret
        return bool(_secret())
    except Exception:
        return False


def chiavi_fresche(forza: bool = False) -> bool:
    """15/12: il worker rilegge l'archivio dei Collegamenti ogni 5 minuti: una chiave incollata un attimo prima
    (HeyGen, Creatomate, Cartesia...) qui non c'era ancora e il video usciva senza voce o finiva in «non è attivo».
    Prima di ogni lavoro si rilegge (al massimo ogni CHIAVI_FRESCHE_S secondi). Mai nei test, mai un errore."""
    if os.environ.get("PYTEST_CURRENT_TEST") and not forza:
        return False
    try:
        from . import studio_segreti as SG
        if not forza and time.time() - float(SG._STATO.get("letto") or 0) < CHIAVI_FRESCHE_S:
            return False
        return SG.applica_dal_database() is not None
    except Exception as e:
        log.warning("STUDIO_VIDEO chiavi non rilette: %s", type(e).__name__)
        return False


def giro(connetti, **kw) -> dict | None:
    """Prende ed esegue UN lavoro. None se la coda è vuota."""
    with connetti() as conn:
        r = prendi(conn, limiti_base()["tempo_max_s"] + 600)
    if not r:
        return None
    chiavi_fresche()
    return esegui_lavoro(connetti, r, **kw)


# ondata4-pubblicazione: un video 1080p di un'auto (8 foto, 9:16 + 16:9) ha misurato fino a ~1 GB tra il processo e
# ffmpeg (~750 MB ffmpeg, ~130 MB le foto in Python), 720p ~680 MB. Sul worker "starter" di Render (512 MB) il kernel
# ucciderebbe il worker del tempo reale a ogni video (e 3 volte di fila: tentativi). Sotto questa memoria del container
# i video non si preparano: il lavoro finisce subito in "non riuscito" con una frase chiara (il titolare riceve l'avviso)
# e il tempo reale resta vivo. STUDIO_VIDEO_MEMORIA_MIN_MB=0 toglie il controllo.
MEMORIA_MIN_MB_PREDEFINITA = 1400
FRASE_MEMORIA = ("i video non si possono ancora preparare: il server dei video è troppo piccolo. "
                 "Chiedi all'assistenza di attivarli")


def memoria_insufficiente() -> tuple[bool, float | None, float]:
    """(troppo poca?, limite del container in MB o None se non si sa, minimo richiesto)."""
    minimo = float(_env_int("STUDIO_VIDEO_MEMORIA_MIN_MB", MEMORIA_MIN_MB_PREDEFINITA))
    if minimo <= 0:
        return False, None, minimo
    try:
        from ..memoria import limite_container
        lim, fonte = limite_container()
    except Exception:
        return False, None, minimo
    if fonte == "predefinito":                    # limite non letto: non si blocca a caso
        return False, None, minimo
    return lim < minimo, lim, minimo


def rifiuta_per_memoria(connetti) -> dict | None:
    """Prende il prossimo lavoro e lo chiude come non riuscito (niente ffmpeg). None se la coda è vuota."""
    with connetti() as conn:
        r = prendi(conn, limiti_base()["tempo_max_s"] + 600)
    if not r:
        return None
    _errore(connetti, r["id"], FRASE_MEMORIA)
    log.warning("STUDIO_VIDEO lavoro %s non preparato: memoria del worker troppo poca", r["id"])
    return {"ok": False, "memoria": True, "lavoro": r["id"]}


def _filo_social(ev, connetti):
    """I montaggi lunghi non bloccano più il calendario.
    15/12: i post li pubblica il SITO (studio_social.avvia_nel_sito): solo lì ci sono tutte le chiavi (token cifrati,
    Zernio, YouTube). Nel worker il giro resta spento; STUDIO_SOCIAL_NEL_WORKER=1 lo riaccende."""
    if os.environ.get("STUDIO_SOCIAL_NEL_WORKER") != "1":
        return
    while not ev.is_set():
        try:
            from . import studio_social as SS
            risultato = SS.giro_pubblicazioni(connetti)
            if risultato["presi"] >= 3:
                continue
        except Exception as e:
            log.warning("STUDIO_SOCIAL giro non riuscito: %s %s", type(e).__name__, str(e)[:200])
        ev.wait(10)


def filo_worker(fine=None, connetti=None) -> None:
    """Filo del worker: un video alla volta; pulizia una volta all'ora. Non solleva mai."""
    if connetti is None:
        from ..db import connect as connetti
    ev = getattr(fine, "ev", None) or threading.Event()
    threading.Thread(target=_filo_social, args=(ev, connetti), daemon=True, name="studio-social").start()
    if not firma_possibile():
        # 15/12: processo senza SECRET_KEY (worker del tempo reale con STUDIO_VIDEO_WORKER acceso per sbaglio): non
        # può firmare i link dei file né leggere le chiavi di voce e servizi, e con poca memoria chiuderebbe i lavori
        # in «non riuscito». Non prende nulla: i video restano in coda per il worker dei video. Detto una volta.
        if not _detto.get("senza_firma"):
            _detto["senza_firma"] = True
            log.warning("STUDIO_VIDEO fermo in questo processo: manca SECRET_KEY (firme dei link, chiavi di voce e "
                        "servizi). I video restano in coda per il worker dei video")
        while not ev.is_set():
            ev.wait(60)
        return
    ultima_pulizia = 0.0
    poca, lim, minimo = memoria_insufficiente()
    if poca:
        log.warning("STUDIO_VIDEO spento: memoria del worker %s MB, ne servono %s (piano Render più grande, o "
                    "STUDIO_VIDEO_MEMORIA_MIN_MB=0 per provarci lo stesso)", round(lim or 0), round(minimo))
    ev.wait(20)
    while not ev.is_set():
        fatto = None
        try:
            if time.monotonic() - ultima_pulizia > 3600:
                ultima_pulizia = time.monotonic()
                with connetti() as conn:
                    p = pulizia(conn)
                if any(p.values()):
                    log.warning("STUDIO_VIDEO pulizia: %s", p)
            fatto = rifiuta_per_memoria(connetti) if poca else giro(connetti)
        except Exception as e:
            log.warning("STUDIO_VIDEO giro non riuscito: %s %s", type(e).__name__, str(e)[:200])
        try:
            from ..memoria import rilascia
            rilascia("studio video")
        except Exception:
            pass
        if fatto is None:
            _sveglia.wait(INTERVALLO_S if INTERVALLO_S < 60 else 60)
            _sveglia.clear()


def avvia_nel_sito() -> bool:
    """Solo con STUDIO_VIDEO_DOVE=web (prove in locale): il filo gira nel processo del sito."""
    if _filo.get("t") or not os.environ.get("DATABASE_URL"):
        return False
    _filo["t"] = threading.Thread(target=filo_worker, daemon=True, name="studio-video")
    _filo["t"].start()
    return True


# ================================================================== API
def _app():
    from . import app
    return app


def _api(fn, chiavi=()):
    """Come studio_api.api (accesso "studio", dati solo del salone), importato al momento: studio_api importa i moduli."""
    async def rotta(request):
        from . import studio_api as SA
        return await SA.api(fn, chiavi)(request)
    return rotta


def _pagina(conn, did: int, a: dict) -> dict:
    """Tutto quello che serve alla scheda Video in una chiamata."""
    lim = limiti(conn, did)
    auto = [dict(r) for r in conn.execute(
        "SELECT a.id, a.marca, a.modello, a.anno, a.km, a.prezzo, a.stato, (SELECT count(*) FROM gestionale_foto f "
        "WHERE f.auto_id=a.id) AS foto FROM gestionale_auto a WHERE a.dealer_id=%s AND a.stato <> 'venduta' "
        "ORDER BY a.in_stock_dal DESC, a.id DESC LIMIT 200", (did,)).fetchall()]
    out = {"auto": auto, **lavori(conn, did, a),
           "file": {t: [{**{k: f[k] for k in ("id", "nome", "byte", "durata_s", "larghezza", "altezza", "creato")},
                         "url": url_file(f["id"])} for f in file_tipo(conn, did, t)] for t in TIPI_CARICABILI},
           "spazio": {"usato_mb": round(spazio_usato(conn, did) / 1e6, 1), "max_mb": lim["spazio_mb"]},
           "limiti": {k: lim[k] for k in ("clip_mb", "musica_mb", "logo_mb", "durata_max_s", "clip_max", "giorni")}}
    return out


def _crea(conn, did, a):
    return crea_lavoro(conn, did, a)


def _lavoro_get(conn, did, a):
    return lavoro(conn, did, a["id"])


def _lavoro_via(conn, did, a):
    return elimina_lavoro(conn, did, a["id"])


def _file_via(conn, did, a):
    return elimina_file(conn, did, a["id"])


async def carica(request):
    """POST /api/studio/video/carica?tipo=clip|musica|logo&nome=...: il file grezzo nel corpo, letto a pezzi e salvato
    a pezzi (mai tutto in memoria); il tipo vero si riconosce dai primi byte. Limiti di dimensione e di spazio."""
    from starlette.concurrency import run_in_threadpool
    from . import studio_api as SA
    u = SA._utente(request)
    did = u["id"]
    tipo = request.query_params.get("tipo") or "clip"
    if tipo not in TIPI_CARICABILI:
        _app().err(400, "Tipo di file non valido")
    nome = M.nome_file(request.query_params.get("nome"), tipo)

    def prepara(conn):
        lim = limiti(conn, did)
        return lim, spazio_usato(conn, did)
    lim, usato = await run_in_threadpool(SA._con, prepara)
    massimo = lim[f"{tipo}_mb"] * 1024 * 1024
    libero = lim["spazio_mb"] * 1024 * 1024 - usato
    try:
        dichiarato = int(request.headers.get("content-length") or 0)
    except ValueError:
        dichiarato = 0
    if dichiarato > massimo:
        _app().err(413, f"File troppo grande (massimo {lim[f'{tipo}_mb']} MB)")
    if dichiarato > libero:
        _app().err(413, "Spazio dei video pieno: cancella qualche video vecchio")
    buf, n, tot, fid, info = bytearray(), 0, 0, None, None
    h = hashlib.sha256()

    async def scrivi(dati: bytes):
        nonlocal n, fid
        if fid is None:
            fid = await run_in_threadpool(SA._con, lambda c: _nuovo_e_commit(c, did, tipo, f"{nome.rsplit('.', 1)[0]}.{info['ext']}",
                                                                              info["mime"], info["demuxer"]))
        k = n
        await run_in_threadpool(SA._con, lambda c: (aggiungi_pezzo(c, fid, k, dati), c.commit()))
        n += 1
    try:
        async for pezzo in request.stream():
            buf += pezzo
            tot += len(pezzo)
            if tot > massimo:
                _app().err(413, f"File troppo grande (massimo {lim[f'{tipo}_mb']} MB)")
            if tot > libero:
                _app().err(413, "Spazio dei video pieno: cancella qualche video vecchio")
            if info is None and len(buf) >= 16:
                info = riconosci(bytes(buf[:64]))
                if not info or info["genere"] != GENERE[tipo]:
                    _app().err(415, {"clip": "Serve un video (MP4, MOV o WebM)", "musica": "Serve un file audio (MP3, M4A, WAV)",
                                     "logo": "Serve un'immagine (PNG o JPEG)"}[tipo])
            while info is not None and tipo != "logo" and len(buf) >= PEZZO:
                dati = bytes(buf[:PEZZO])
                del buf[:PEZZO]
                h.update(dati)
                await scrivi(dati)
        if tot == 0 or info is None:
            _app().err(400, "File vuoto o non riconosciuto")
        if tipo == "logo":                                   # il logo si salva già pronto (PNG, max 800 px)
            return await run_in_threadpool(SA._con, lambda c: _salva_logo(c, did, nome, bytes(buf), fid))
        if buf:
            dati = bytes(buf)
            h.update(dati)
            await scrivi(dati)
        await run_in_threadpool(SA._con, lambda c: (chiudi_file(c, fid, tot, n, h.hexdigest()), c.commit()))
    except BaseException:
        if fid is not None:
            await run_in_threadpool(SA._con, lambda c: (c.execute("DELETE FROM studio_video_file WHERE id=%s AND dealer_id=%s",
                                                                  (fid, did)), c.commit()))
        raise
    log.info("STUDIO video caricato: salone %s, %s, %.1f MB", did, tipo, tot / 1e6)
    return _app().jsonify({"ok": True, "id": fid, "tipo": tipo, "byte": tot, "nome": nome})


def _nuovo_e_commit(conn, did, tipo, nome, mime, formato):
    fid = nuovo_file(conn, did, tipo, nome, mime, formato)
    conn.commit()
    return fid


def _salva_logo(conn, did: int, nome: str, raw: bytes, fid_parziale) -> object:
    import io
    if fid_parziale:
        conn.execute("DELETE FROM studio_video_file WHERE id=%s AND dealer_id=%s", (fid_parziale, did))
    im = M.apri_logo(raw)
    if im is None:
        conn.commit()
        _app().err(415, "Serve un'immagine (PNG o JPEG)")
    im.thumbnail((800, 800))
    out = io.BytesIO()
    im.save(out, "PNG", optimize=True)
    fid = salva_file(conn, did, "logo", M.nome_file(nome.rsplit(".", 1)[0], "logo") + ".png", out.getvalue(), "image/png",
                     None, None, larghezza=im.width, altezza=im.height)
    return _app().jsonify({"ok": True, "id": fid, "tipo": "logo", "byte": len(out.getvalue()), "nome": nome})


def _intervallo(h: str | None, totale: int) -> tuple[int, int] | None:
    """Richiesta Range "bytes=a-b" (una sola parte). Ritorna (a, b) o None; ValueError se fuori dal file."""
    if not h:
        return None
    m = re.fullmatch(r"\s*bytes=(\d*)-(\d*)\s*", h)
    if not m or (m.group(1) == "" and m.group(2) == ""):
        return None
    if m.group(1) == "":
        n = int(m.group(2))
        a, b = max(0, totale - n), totale - 1
    else:
        a = int(m.group(1))
        b = int(m.group(2)) if m.group(2) else totale - 1
    if a >= totale or b < a:
        raise ValueError("fuori dal file")
    return a, min(b, totale - 1)


INTERVALLO_MAX = 4 * 1024 * 1024


async def scarica(request):
    """GET /api/studio/video/file/{id}: con la firma (e, f) dell'elenco o con l'accesso del salone. Range per il lettore."""
    from starlette.concurrency import run_in_threadpool
    from starlette.responses import Response, StreamingResponse
    from . import studio_api as SA
    fid = SA._id_percorso(int(request.path_params["id"]))
    q = request.query_params
    if q.get("f"):
        if not firma_valida(fid, q.get("e"), q.get("f")):
            _app().err(403, "Link scaduto: riapri la sezione Video")
        did = None
    else:
        did = SA._utente(request)["id"]

    def leggi(conn):
        if did is None:
            r = conn.execute("SELECT dealer_id FROM studio_video_file WHERE id=%s", (fid,)).fetchone()
            return file_del_salone(conn, r["dealer_id"], fid) if r else None
        return file_del_salone(conn, did, fid)
    f = await run_in_threadpool(SA._con, leggi)
    if not f:
        _app().err(404, "Video non trovato")
    tot = int(f["byte"] or 0)
    nome = M.nome_file(f["nome"], "video")
    head = {"Accept-Ranges": "bytes", "Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'{"attachment" if q.get("scarica") else "inline"}; filename="{nome}"'}
    try:
        rg = _intervallo(request.headers.get("range"), tot)
    except ValueError:
        return Response(status_code=416, headers={"Content-Range": f"bytes */{tot}", **head})
    if rg:
        a, b = rg[0], min(rg[1], rg[0] + INTERVALLO_MAX - 1)
        dati = await run_in_threadpool(SA._con, lambda c: leggi_intervallo(c, f, a, b))
        return Response(dati, status_code=206, media_type=f["mime"],
                        headers={**head, "Content-Range": f"bytes {a}-{b}/{tot}"})

    def pezzi():
        for k in range(int(f["pezzi"] or 0)):
            r = SA._con(lambda c: c.execute("SELECT dati FROM studio_video_pezzi WHERE file_id=%s AND n=%s",
                                            (f["id"], k)).fetchone())
            if r:
                yield _bytes(r["dati"])
    return StreamingResponse(pezzi(), media_type=f["mime"], headers={**head, "Content-Length": str(tot)})


def _rotte():
    from starlette.routing import Route
    return [
        Route("/api/studio/video", _api(_pagina)),
        Route("/api/studio/video/lavori", _api(lambda conn, did, a: lavori(conn, did, a))),
        Route("/api/studio/video/lavori", _api(_crea), methods=["POST"]),
        Route("/api/studio/video/lavori/{id:int}", _api(_lavoro_get, ("id",))),
        Route("/api/studio/video/lavori/{id:int}", _api(_lavoro_via, ("id",)), methods=["DELETE"]),
        Route("/api/studio/video/lavori/{id:int}/rifai", _api(lambda c, d, x: rifai(c, d, x), ("id",)), methods=["POST"]),
        Route("/api/studio/video/carica", carica, methods=["POST"]),
        Route("/api/studio/video/file/{id:int}", scarica),
        Route("/api/studio/video/file/{id:int}", _api(_file_via, ("id",)), methods=["DELETE"]),
    ]


ROTTE = _rotte()

# ================================================================== assistente
_S, _I, _B = "string", "integer", "boolean"
STRUMENTI = [
    ("crea_video_auto", "Crea un video di un'auto dello stock dalle sue foto (verticale 9:16 per Reels/TikTok e orizzontale "
     "16:9 per YouTube/portali): foto in movimento, prezzo, punti forti, contatti, musica nostra e se chiesta voce fuori "
     "campo. Va in coda e si prepara in pochi minuti nella sezione Video.",
     {"auto_id": {"type": _I, "description": "id dell'auto dello stock"},
      "testo": {"type": _S, "description": "marca/modello/targa se non sai l'id"},
      "richiesta": {"type": _S, "description": "cosa vuole il titolare, con le sue parole (es. 'prezzo grande e musica')"},
      "formati": {"type": _S, "enum": ["9:16", "16:9", "entrambi"]},
      "voce": {"type": _B}, "musica": {"type": _B}, "prezzo_grande": {"type": _B}, "sottotitoli": {"type": _B}},
     [], False),
    ("monta_video", "Monta i video caricati dal titolare nella sezione Video: taglia inizio/fine, togli i silenzi, unisci, "
     "velocizza, ruota, 9:16, sottotitoli automatici, testi, musica, volume. Senza 'clip' usa quelli caricati nelle ultime ore.",
     {"richiesta": {"type": _S, "description": "cosa vuole, con le sue parole (es. 'taglia i primi 3 secondi e metti i sottotitoli')"},
      "clip": {"type": "array", "items": {"type": _I}, "description": "id dei video caricati, in ordine"},
      "formati": {"type": _S, "enum": ["9:16", "16:9", "1:1", "entrambi"]},
      "sottotitoli": {"type": _B}, "togli_silenzi": {"type": _B}, "musica": {"type": _B}},
     [], False),
    ("stato_video", "A che punto sono i video (in coda, in preparazione, pronti, non riusciti).",
     {"lavoro_id": {"type": _I}}, [], False),
    ("controlla_video", "Riguarda un video PRONTO prima di dire al titolare che è a posto: guarda alcuni fotogrammi di ogni "
     "formato e dice se ci sono problemi (schermo nero, scritte tagliate o illeggibili, prezzo o dati sbagliati, auto che "
     "non si vede, richiesta non rispettata). Senza lavoro_id controlla l'ultimo video pronto.",
     {"lavoro_id": {"type": _I}}, [], False),
]


def _g_crea_auto(conn, user, a):
    from . import studio_segui_video as SGV                 # 15/12: in chat la rotellina, poi «pronto» / «non riuscito»
    return SGV.segui(user["id"], crea_lavoro(conn, user["id"], {**{k: v for k, v in a.items() if k != "clip"}, "tipo": "auto"}))


def _g_monta(conn, user, a):
    from . import studio_segui_video as SGV
    return SGV.segui(user["id"], crea_lavoro(conn, user["id"], {**a, "tipo": "clip"}))


def _g_stato(conn, user, a):
    did = user["id"]
    if a.get("lavoro_id"):
        x = lavoro(conn, did, a["lavoro_id"])
        x.pop("piano", None)
        el = [x]
    else:
        el = lavori(conn, did, {"limite": 5})["lavori"]
    out = []
    for x in el:
        out.append({"id": x["id"], "titolo": x["titolo"], "stato": x["stato_frase"], "fase": x.get("fase"),
                    "errore": x.get("errore"), "formati": [u["formato"] for u in x["uscite"]], "note": x.get("note")})
    pronti = sum(1 for x in el if x["stato"] == "pronto")
    return {"video": out, "dove": "sezione Video della pagina" if pronti else None}


# ------------------------------------------------------------------ controllo del video finito (14/12)
# Cliente: «va dal video editor, dà il prompt e poi deve uscire perfetto». Jarvis non dice «è pronto» alla cieca: riguarda
# i fotogrammi con la vista del modello (Claude, indipendente da chi ha fatto il video) e, se c'è un problema, rifà il video
# con la correzione (al massimo 2 volte) o lo dice chiaro. Pochi fotogrammi singoli: lavoro leggero, non un montaggio.
CONTROLLO_MAX_MB = 80
CONTROLLO_FOTOGRAMMI = (0.04, 0.3, 0.55, 0.8, 0.97)
PROMPT_CONTROLLO_VIDEO = (
    "Sei il controllo qualità dei video promozionali di un autosalone italiano. Ricevi alcuni fotogrammi, in ordine di "
    "tempo, di un video già montato, la richiesta del titolare e i dati veri dell'auto. Cerca SOLO problemi veri e "
    "visibili: fotogrammi neri, vuoti o rovinati; scritte tagliate dal bordo, sovrapposte o illeggibili; prezzo, km, anno "
    "o nome dell'auto diversi dai dati veri; auto che non si vede o tagliata male; formato sbagliato; richiesta del "
    "titolare non rispettata (es. ha chiesto il prezzo grande e non c'è). Non inventare difetti di gusto e non giudicare "
    "i difetti dell'auto (graffi e usura devono restare visibili: è giusto così). Rispondi SOLO con un JSON: "
    '{"ok": true|false, "problemi": ["frase breve in italiano", ...], "correzione": "cosa chiedere al montaggio per '
    'sistemare, in una frase, oppure stringa vuota"}. "ok" è true solo se non c\'è nessun problema.')


def _fotogrammi_video(video: bytes, durata: float, punti=CONTROLLO_FOTOGRAMMI) -> list[bytes]:
    """JPEG di alcuni istanti del video (ffmpeg di imageio-ffmpeg, un fotogramma per chiamata, lista di argomenti)."""
    import subprocess
    import tempfile
    try:
        import imageio_ffmpeg
        ff = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return []
    out = []
    dur = max(float(durata or 0), 1.0)
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "v.mp4")
        with open(src, "wb") as f:
            f.write(video)
        for i, q in enumerate(punti):
            dst = os.path.join(d, f"f{i}.jpg")
            try:
                subprocess.run([ff, "-y", "-protocol_whitelist", "file", "-ss", f"{dur * q:.2f}", "-i", src, "-frames:v", "1",
                                "-vf", "scale='min(960,iw)':-2", "-q:v", "4", dst], capture_output=True, timeout=40)
                with open(dst, "rb") as f:
                    b = f.read()
                if b:
                    out.append(b)
            except Exception:
                continue
    return out


def controlla_video(conn, did: int, lid=None, chiedi=None, fotogrammi=None) -> dict:
    """-> {"lavoro_id", "controllato", "ok", "problemi", "correzione", "formati", "nota"}. `ok` None = non ho potuto
    controllare (si dice, non si finge). `chiedi` e `fotogrammi` si sostituiscono nei test."""
    import base64

    from ..integrazioni import foto_controllori as FC
    if M._id(lid):
        x = lavoro(conn, did, lid)
    else:
        pronti = [v for v in lavori(conn, did, {"limite": 10})["lavori"] if v["stato"] == "pronto"]
        if not pronti:
            raise D.Errore("non c'è nessun video pronto da controllare")
        x = lavoro(conn, did, pronti[0]["id"])
    if x["stato"] != "pronto":
        raise D.Errore(f"il video è {x['stato_frase']}: lo controllo quando è pronto")
    dati = {}
    if x.get("auto_id"):
        try:
            r = conn.execute("SELECT * FROM gestionale_auto WHERE id=%s AND dealer_id=%s", (x["auto_id"], did)).fetchone()
            dati = {k: r[k] for k in ("marca", "modello", "versione", "anno", "km", "prezzo") if r and r.get(k) is not None}
        except Exception:
            conn.rollback()
    chiedi = chiedi or FC.chiedi_claude
    fotogrammi = fotogrammi or _fotogrammi_video
    base = {"lavoro_id": x["id"], "titolo": x.get("titolo"), "controllato": False, "ok": None, "problemi": [],
            "correzione": "", "formati": []}
    problemi, correzioni, visti = [], [], 0
    for u in x["uscite"][:2]:
        if (u.get("mb") or 0) > CONTROLLO_MAX_MB:
            base["formati"].append({"formato": u["formato"], "controllato": False, "motivo": "video troppo grande"})
            continue
        fr = fotogrammi(leggi_file(conn, u["id"]), u.get("durata") or 0)
        if len(fr) < 2:
            base["formati"].append({"formato": u["formato"], "controllato": False, "motivo": "non riesco a leggere i fotogrammi"})
            continue
        contenuto = [{"type": "text", "text": f"Formato {u['formato']} ({u.get('larghezza')}x{u.get('altezza')}), "
                      f"durata {u.get('durata')} s. Richiesta del titolare: {str(x.get('richiesta') or 'nessuna')[:600]}. "
                      f"Dati veri dell'auto: {json.dumps(dati, ensure_ascii=False, default=str) if dati else 'non disponibili'}."}]
        for i, b in enumerate(fr):
            contenuto += [{"type": "text", "text": f"Fotogramma {i + 1} di {len(fr)}:"},
                          {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                       "data": base64.b64encode(b).decode()}}]
        try:
            d, _costo = chiedi(PROMPT_CONTROLLO_VIDEO, contenuto)
        except Exception as e:
            log.warning("VIDEO controllo non riuscito: %s", type(e).__name__)
            base["formati"].append({"formato": u["formato"], "controllato": False, "motivo": "il controllo non ha risposto"})
            continue
        if not isinstance(d, dict) or not isinstance(d.get("ok"), bool):
            base["formati"].append({"formato": u["formato"], "controllato": False, "motivo": "risposta del controllo non chiara"})
            continue
        pr = [str(p)[:200] for p in (d.get("problemi") or []) if str(p).strip()][:6]
        buono = d["ok"] and not pr
        visti += 1
        base["formati"].append({"formato": u["formato"], "controllato": True, "ok": buono, "problemi": pr})
        problemi += [f"{u['formato']}: {p}" for p in pr]
        if not buono and str(d.get("correzione") or "").strip():
            correzioni.append(str(d["correzione"]).strip()[:300])
    if not visti:
        base["nota"] = ("Non sono riuscito a controllare il video: dillo al titolare così com'è (\"è pronto ma non ho potuto "
                        "riguardarlo\"), non dire che è perfetto.")
        return base
    base.update(controllato=True, ok=not problemi and visti == len(base["formati"]), problemi=problemi,
                correzione=" ".join(dict.fromkeys(correzioni)))
    if problemi:
        base["nota"] = ("Rifai il video con crea_video_auto o monta_video mettendo in 'richiesta' la richiesta di prima PIÙ la "
                        "correzione, poi ricontrolla. Al massimo 2 rifacimenti: se resta un problema dillo chiaro al titolare.")
    elif not base["ok"]:
        base["nota"] = "Un formato non l'ho potuto controllare: dillo, non dire che è tutto perfetto."
    return base


def _g_controlla(conn, user, a):
    return controlla_video(conn, user["id"], a.get("lavoro_id"))


GESTORI = {"crea_video_auto": _g_crea_auto, "monta_video": _g_monta, "stato_video": _g_stato, "controlla_video": _g_controlla}
SEZIONE = {"crea_video_auto": "video", "monta_video": "video", "stato_video": "video", "controlla_video": "video"}
PROMPT = ("Video (sezione Video): crea_video_auto fa il video di un'auto dello stock dalle sue foto (verticale per Reels e "
          "TikTok, orizzontale per YouTube e portali) con prezzo, punti forti, contatti e musica; monta_video monta i video "
          "che il titolare ha caricato nella sezione Video (tagli, silenzi, sottotitoli, velocità, rotazione, formato). Metti "
          "sempre in 'richiesta' quello che ha chiesto, con le sue parole. I video si preparano in coda. Nella Chat il "
          "risultato compare DA SOLO: c'è già il messaggio con la rotellina, che diventa «pronto» (con il video) o «non "
          "riuscito» (con il motivo): di' solo che ci stai lavorando, NON dire che è fatto, non promettere tempi e non "
          "aspettare. Solo se lo strumento NON dice che compare in chat (voce, tasti) di' che arriva l'avviso quando è pronto "
          "e che lo trova nella sezione Video. stato_video dice a che punto sono; quando un "
          "video è pronto, PRIMA di dirlo chiama controlla_video: se è a posto di' \"il video è pronto, l'ho riguardato, lo trovi "
          "nella sezione Video\"; se trova problemi rifallo con la correzione (al massimo 2 volte) e ricontrolla; se non "
          "riesci a sistemarlo o a controllarlo dillo chiaro, senza dire che è perfetto.")
JS = "studio_video.js"


CODA_FERMA_MIN = 45


def _controllo_video(conn, did: int, adesso) -> int:
    """Avviso una volta per video pronto o non riuscito."""
    n = 0
    # 23/12: aveva detto «pochi minuti, ti avviso»: se il server dei video è fermo la coda non si muove e nessuno lo diceva
    for r in conn.execute("SELECT id, titolo FROM studio_video_lavori WHERE dealer_id=%s AND stato='in_coda' AND "
                          "creato < now() - make_interval(mins => %s) ORDER BY id LIMIT 5", (did, CODA_FERMA_MIN)).fetchall():
        n += int(bool(D.avviso(conn, did, "video", f"video:{r['id']}:coda", f"Il video {r['titolo'] or 'video'} è ancora in coda",
                               "Il server dei video è in ritardo: parte appena si libera, non serve richiederlo.", quando_=adesso)))
    righe = conn.execute("SELECT id, titolo, stato, errore FROM studio_video_lavori WHERE dealer_id=%s AND NOT avvisato "
                         "AND stato IN ('pronto','errore') ORDER BY id LIMIT 20", (did,)).fetchall()
    for r in righe:
        t = r["titolo"] or "video"
        if r["stato"] == "pronto":
            ok = D.avviso(conn, did, "video", f"video:{r['id']}", f"Il video {t} è pronto", "Lo trovi nella sezione Video.",
                          dati={"link": "/studio"}, quando_=adesso)
        else:
            ok = D.avviso(conn, did, "video", f"video:{r['id']}", f"Il video {t} non è riuscito",
                          str(r["errore"] or "")[:200], quando_=adesso)
        conn.execute("UPDATE studio_video_lavori SET avvisato=true WHERE id=%s AND dealer_id=%s", (r["id"], did))
        n += int(bool(ok))
    return n


CONTROLLI = [("video", _controllo_video)]
