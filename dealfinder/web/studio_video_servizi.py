"""Skovo Studio, servizi video con IA esterni (12/12), usati dal modulo video (studio_video.py) e dal modulo social.

Connettori astratti: ogni servizio si accende SOLO con le sue chiavi nelle variabili d'ambiente del server; senza chiavi
si usa il motore interno (ffmpeg nel worker, studio_video_motore) che c'è già. Scelti dopo la ricerca del 12/12:
  - montaggio a template:  Creatomate (CREATOMATE_API_KEY + CREATOMATE_TEMPLATE_ID; template 9:16 fatto una volta nel
                           loro editor con gli elementi Foto-1..Foto-10, Titolo, Dettagli, Prezzo, Punto-1..3, Salone,
                           Telefono, Logo, Voce [testo da leggere, facoltativo]).
  - sottotitoli/stile:     Submagic (SUBMAGIC_API_KEY, SUBMAGIC_TEMPLATE facoltativo): sottotitoli animati in italiano
                           sul video (anche gli zoom); musica solo dalla loro libreria con licenza o nessuna.
  - presentatore (avatar): HeyGen (HEYGEN_API_KEY + HEYGEN_AVATAR_ID + HEYGEN_VOICE_ID italiana): un presentatore che
                           legge un testo scritto SOLO con i dati veri dell'auto, con la foto dell'auto come sfondo.

Come funziona: un lavoro di studio_video_lavori con scelte.servizio = nome del servizio. Il worker (filo "studio-video")
chiama esegui(): manda il lavoro al servizio, aspetta (controlla ogni pochi secondi, entro il tempo massimo), scarica
il video finito (solo https, mai indirizzi interni) e lo salva come uscita del lavoro, come quelle fatte da ffmpeg.
Se il servizio non risponde o rifiuta, per i video delle auto e i montaggi si rifà il video col motore interno (nota
nel lavoro); il presentatore invece senza HeyGen non c'è.

Le foto e i video vanno ai servizi con indirizzi firmati che scadono (/salone-foto/<id>.jpg?s=..., /api/studio/video/
file/<id>?e=&f=), con la base PUBLIC_URL: niente di privato diventa pubblico per sempre.

Punti di aggancio per i test (niente rete): HTTP(metodo, url, headers, dati) -> (stato, corpo, headers) e
SCARICA(url, path, massimo) -> byte scritti; DORMI(secondi).
"""
from __future__ import annotations

import ipaddress
import json
import logging
import os
import socket
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

from . import studio_dati as D

log = logging.getLogger("studio")

SCARICA_MAX = 400 * 1024 * 1024
CONTROLLA_OGNI_S = float(os.environ.get("STUDIO_SERVIZI_OGNI_S", "8"))


def _http(metodo: str, url: str, headers: dict | None = None, dati: bytes | None = None, timeout: int = 30):
    req = urllib.request.Request(url, data=dati, method=metodo, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:                  # noqa: S310 (solo https dei servizi)
            return r.status, r.read(4 * 1024 * 1024), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(65536) if e.fp else b"", dict(e.headers or {})
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0, b"", {}


def indirizzo_sicuro(url: str) -> bool:
    """Solo https verso indirizzi pubblici (niente localhost, reti interne, metadati del cloud).
    ondata4-sicurezza: un solo controllo per tutto il programma (dealfinder.rete_sicura)."""
    from .. import rete_sicura as RS
    return RS.url_sicuro(url)


def _scarica(url: str, path: str, massimo: int = SCARICA_MAX) -> int:
    """ondata4-sicurezza: prima urllib seguiva i redirect senza ricontrollarli (un servizio poteva rimandare a
    http://169.254.169.254/...): ora ogni redirect passa dagli stessi controlli dell'indirizzo di partenza."""
    from .. import rete_sicura as RS
    if not indirizzo_sicuro(url):
        raise D.Errore("il servizio ha dato un indirizzo non valido")
    tot = 0
    try:
        r = RS.apri(url, headers={"User-Agent": "Skovo-Studio/1"}, timeout=120)
    except RS.IndirizzoNonSicuro:
        raise D.Errore("il servizio ha dato un indirizzo non valido") from None
    with r, open(path, "wb") as f:   # noqa: S310
        while True:
            b = r.read(1024 * 1024)
            if not b:
                break
            tot += len(b)
            if tot > massimo:
                raise D.Errore("il video del servizio è troppo grande")
            f.write(b)
    return tot


HTTP = _http
SCARICA = _scarica
DORMI = time.sleep
_detto: dict = {}                      # 15/12: righe di log "una volta sola" (servizio non attivo in questo processo)


def base_url() -> str:
    return (os.environ.get("PUBLIC_URL") or "https://scovo.onrender.com").rstrip("/")


def _json(b) -> dict:
    try:
        j = json.loads(b or b"{}")
        return j if isinstance(j, (dict, list)) else {}
    except (ValueError, UnicodeDecodeError):
        return {}


# ================================================================== i servizi
class Servizio:
    nome = ""
    etichetta = ""
    fa: tuple = ()                    # montaggio | sottotitoli | avatar
    chiavi: tuple = ()                # variabili d'ambiente che servono
    sito = ""
    prezzo = ""

    def attivo(self) -> bool:
        return all(os.environ.get(k) for k in self.chiavi)

    def scheda(self) -> dict:
        return {"nome": self.nome, "etichetta": self.etichetta, "fa": list(self.fa), "attivo": self.attivo(),
                "serve": [k for k in self.chiavi if not os.environ.get(k)], "sito": self.sito, "prezzo": self.prezzo}

    def avvia(self, dati: dict) -> str:                                          # -> id del lavoro presso il servizio
        raise NotImplementedError

    def controlla(self, eid: str) -> dict:                                       # -> {stato: in_corso|pronto|errore, url, errore}
        raise NotImplementedError


class Creatomate(Servizio):
    nome, etichetta, fa = "creatomate", "Creatomate", ("montaggio",)
    chiavi = ("CREATOMATE_API_KEY", "CREATOMATE_TEMPLATE_ID")
    sito, prezzo = "https://creatomate.com", "da 45 $/mese (2.000 crediti, ~290 reel da 30 s a 720p)"
    API = "https://api.creatomate.com/v2/renders"

    def _h(self):
        return {"Authorization": f"Bearer {os.environ['CREATOMATE_API_KEY']}", "Content-Type": "application/json"}

    def modifiche(self, dati: dict) -> dict:
        m: dict = {}
        for k, u in enumerate(dati.get("foto") or [], 1):
            if k > 10:
                break
            m[f"Foto-{k}.source"] = u
        for chiave, nome in (("titolo", "Titolo"), ("dettagli", "Dettagli"), ("prezzo", "Prezzo"), ("salone", "Salone"),
                             ("telefono", "Telefono")):
            if dati.get(chiave):
                m[f"{nome}.text"] = dati[chiave]
        for k, p in enumerate(dati.get("punti") or [], 1):
            m[f"Punto-{k}.text"] = p
        if dati.get("logo"):
            m["Logo.source"] = dati["logo"]
        if dati.get("voce"):
            m["Voce.source"] = dati["voce"]                  # elemento audio "testo da leggere" del template
        return m

    def avvia(self, dati: dict) -> str:
        corpo = {"template_id": os.environ["CREATOMATE_TEMPLATE_ID"], "modifications": self.modifiche(dati)}
        st, b, _h = HTTP("POST", self.API, self._h(), json.dumps(corpo).encode())
        j = _json(b)
        if isinstance(j, list):                               # la v1 risponde con una lista
            j = j[0] if j else {}
        if st not in (200, 201, 202) or not j.get("id"):
            raise D.Errore(f"Creatomate non ha accettato il video ({st})")
        return str(j["id"])

    def controlla(self, eid: str) -> dict:
        st, b, _h = HTTP("GET", f"{self.API}/{urllib.parse.quote(eid)}", self._h())
        j = _json(b)
        s = str(j.get("status") or "")
        if st == 200 and s == "succeeded" and j.get("url"):
            return {"stato": "pronto", "url": j["url"]}
        if st in (400, 401, 403, 404) or s == "failed":
            return {"stato": "errore", "errore": str(j.get("error_message") or j.get("hint") or "il servizio non è riuscito")[:200]}
        return {"stato": "in_corso"}


class Submagic(Servizio):
    nome, etichetta, fa = "submagic", "Submagic", ("sottotitoli",)
    chiavi = ("SUBMAGIC_API_KEY",)
    sito, prezzo = "https://submagic.co", "API: 100 min/mese col piano Business (41 $/mese annuale), poi da 0,10-0,23 $/min"
    API = "https://api.submagic.co/v1/projects"

    def _h(self):
        return {"x-api-key": os.environ["SUBMAGIC_API_KEY"], "Content-Type": "application/json"}

    def avvia(self, dati: dict) -> str:
        corpo = {"title": str(dati.get("titolo") or "Video")[:100], "language": "it", "videoUrl": dati["video"]}
        if os.environ.get("SUBMAGIC_TEMPLATE"):
            corpo["templateName"] = os.environ["SUBMAGIC_TEMPLATE"]
        st, b, _h = HTTP("POST", self.API, self._h(), json.dumps(corpo).encode())
        j = _json(b)
        if st not in (200, 201, 202) or not j.get("id"):
            raise D.Errore(f"Submagic non ha accettato il video ({st})")
        return str(j["id"])

    def controlla(self, eid: str) -> dict:
        st, b, _h = HTTP("GET", f"{self.API}/{urllib.parse.quote(eid)}", self._h())
        j = _json(b)
        s = str(j.get("status") or "")
        if st == 200 and s == "completed" and (j.get("downloadUrl") or j.get("directUrl")):
            return {"stato": "pronto", "url": j.get("downloadUrl") or j.get("directUrl")}
        if st in (400, 401, 403, 404) or s == "failed":
            return {"stato": "errore", "errore": str(j.get("failureReason") or "il servizio non è riuscito")[:200]}
        return {"stato": "in_corso"}


class HeyGen(Servizio):
    nome, etichetta, fa = "heygen", "HeyGen", ("avatar",)
    chiavi = ("HEYGEN_API_KEY", "HEYGEN_AVATAR_ID", "HEYGEN_VOICE_ID")
    sito, prezzo = "https://www.heygen.com", "a consumo: ~2,31 $/min (Photo Avatar) o ~4,83 $/min (Digital Twin)"
    API = "https://api.heygen.com"

    def _h(self):
        return {"X-Api-Key": os.environ["HEYGEN_API_KEY"], "Content-Type": "application/json", "Accept": "application/json"}

    def avvia(self, dati: dict) -> str:
        scena = {"character": {"type": "avatar", "avatar_id": os.environ["HEYGEN_AVATAR_ID"], "avatar_style": "normal"},
                 "voice": {"type": "text", "input_text": dati["testo"], "voice_id": os.environ["HEYGEN_VOICE_ID"]}}
        if dati.get("sfondo"):
            scena["background"] = {"type": "image", "url": dati["sfondo"]}
        corpo = {"video_inputs": [scena], "dimension": {"width": 720, "height": 1280}, "title": str(dati.get("titolo") or "")[:80]}
        st, b, _h = HTTP("POST", f"{self.API}/v2/video/generate", self._h(), json.dumps(corpo).encode())
        j = _json(b)
        vid = (j.get("data") or {}).get("video_id") if isinstance(j.get("data"), dict) else None
        if st not in (200, 201) or not vid:
            raise D.Errore(f"HeyGen non ha accettato il video ({st})")
        return str(vid)

    def controlla(self, eid: str) -> dict:
        st, b, _h = HTTP("GET", f"{self.API}/v1/video_status.get?video_id={urllib.parse.quote(eid)}", self._h())
        d = _json(b).get("data") or {}
        s = str(d.get("status") or "")
        if st == 200 and s == "completed" and d.get("video_url"):
            return {"stato": "pronto", "url": d["video_url"]}
        if st in (400, 401, 403, 404) or s == "failed":
            err = d.get("error")
            return {"stato": "errore", "errore": str((err or {}).get("message") if isinstance(err, dict) else err or
                                                     "il servizio non è riuscito")[:200]}
        return {"stato": "in_corso"}


SERVIZI: dict[str, Servizio] = {s.nome: s for s in (Creatomate(), Submagic(), HeyGen())}
# Connettori Google (scene Nano Banana e clip): spenti finché non c'è VIDEO_GOOGLE_ATTIVO=1 con la chiave Gemini
from .studio_video_google import SERVIZI_GOOGLE  # noqa: E402

SERVIZI.update(SERVIZI_GOOGLE)


def schede() -> list[dict]:
    return [s.scheda() for s in SERVIZI.values()]


def per(cosa: str) -> Servizio | None:
    """Il servizio attivo che fa 'cosa' (montaggio | sottotitoli | avatar); STUDIO_VIDEO_SERVIZIO_<COSA>=nome lo sceglie
    se ce n'è più d'uno, =interno lo spegne."""
    pref = (os.environ.get(f"STUDIO_VIDEO_SERVIZIO_{cosa.upper()}") or "").strip().lower()
    if pref == "interno":
        return None
    adatti = [s for s in SERVIZI.values() if cosa in s.fa and s.attivo()]
    for s in adatti:
        if s.nome == pref:
            return s
    return adatti[0] if adatti else None


# ================================================================== dati da mandare (solo dati veri)
def testo_presentatore(auto: dict, salone: dict | None = None) -> str:
    """Testo del presentatore: SOLO i dati dell'auto e del salone (niente promesse inventate)."""
    from . import studio_video_motore as M
    salone = salone or {}
    nome = " ".join(x for x in (auto.get("marca"), auto.get("modello"), auto.get("versione")) if x) or "questa auto"
    frasi = [f"Ciao! Oggi ti presento la {nome}" + (f" del {auto['anno']}" if auto.get("anno") else "") + "."]
    det = []
    if auto.get("km"):
        det.append(f"{int(auto['km']):,} chilometri".replace(",", "."))
    if auto.get("carburante"):
        det.append(str(auto["carburante"]))
    if auto.get("cambio"):
        det.append(f"cambio {auto['cambio']}")
    if det:
        frasi.append("Ha " + ", ".join(det) + ".")
    punti = M.punti_auto(auto)
    vere = [p for p in punti if p != "Garanzia e tagliando fatti"]          # quella è una frase fissa del motore: qui no
    if vere:
        frasi.append("Tra le dotazioni: " + ", ".join(p.lower() if not p.isupper() else p for p in vere) + ".")
    if auto.get("prezzo"):
        frasi.append(f"Il prezzo è di {M.euro(auto['prezzo']).replace(' €', '')} euro.")
    frasi.append(f"Ti aspettiamo da {salone.get('nome') or 'noi'}" + (f": chiama il {salone['telefono']}." if salone.get("telefono") else "."))
    return M.pulisci_testo(" ".join(frasi), 900)


def _url_foto(fid: int) -> str:
    from .gestionale import url_foto
    u = url_foto(fid)
    return u if u.startswith("http") else base_url() + u


def _url_video(fid: int) -> str:
    from . import studio_video as SV
    return base_url() + SV.url_file(fid)


def dati_lavoro(conn, r: dict) -> dict:
    """Quello che il servizio deve sapere, dai dati veri del gestionale (e indirizzi firmati di foto e video)."""
    from . import studio_video as SV
    from . import studio_video_motore as M
    did = r["dealer_id"]
    s = SV.scelte_di(r)
    sal = SV.salone(conn, did)
    out: dict = {"titolo": r.get("titolo") or "Video", "salone": sal.get("nome"), "telefono": sal.get("telefono")}
    if r["tipo"] in ("auto", "avatar"):
        auto = SV.auto_del_salone(conn, did, r.get("auto_id"))
        if not auto:
            raise D.Errore("l'auto non è più nello stock")
        foto = [f["id"] for f in SV.foto_auto(conn, did, auto["id"])]
        out.update(titolo=f"{auto['marca']} {auto['modello']}",
                   dettagli=" · ".join(x for x in (str(auto.get("anno") or ""), M.km_testo(auto.get("km")) if auto.get("km") else "",
                                                    str(auto.get("carburante") or "").capitalize()) if x),
                   prezzo=M.euro(auto["prezzo"]) if auto.get("prezzo") else None, punti=M.punti_auto(auto),
                   foto=[_url_foto(i) for i in foto[:10]])
        if r["tipo"] == "avatar":
            out["testo"] = M.pulisci_testo(s.get("testo"), 900) or testo_presentatore(auto, sal)
            out["sfondo"] = out["foto"][0] if out["foto"] else None
        elif s.get("voce"):
            out["voce"] = M.testo_voce_auto(auto, sal)
    else:                                                # montaggio: il video da sottotitolare (caricato o già fatto)
        fid = M._id(s.get("file_id")) or M._id((s.get("clip") or [None])[0])
        f = SV.file_del_salone(conn, did, fid, ("clip", "uscita")) if fid else None
        if not f:
            raise D.Errore("il video da sottotitolare non c'è più")
        out["video"] = _url_video(f["id"])
    logo = conn.execute("SELECT id FROM studio_video_file WHERE dealer_id=%s AND tipo='logo' AND completo ORDER BY id DESC LIMIT 1",
                        (did,)).fetchone()
    if logo:
        out["logo"] = _url_video(logo["id"])
    return out


# ================================================================== il lavoro (nel worker)
def esegui(connetti, r: dict, tempo_max: float | None = None) -> dict | None:
    """Fa il lavoro r con il servizio scelto. None = il servizio non c'è o non è riuscito e il lavoro (auto o
    montaggio) va fatto col motore interno (scelte.servizio tolto, nota aggiunta)."""
    from . import studio_video as SV
    lid, did = r["id"], r["dealer_id"]
    s = SV.scelte_di(r)
    serv = SERVIZI.get(str(s.get("servizio") or ""))
    interno_ok = r["tipo"] == "auto" or (r["tipo"] == "clip" and bool(s.get("clip")))

    def ripiego(motivo: str):
        if not interno_ok:
            SV._errore(connetti, lid, motivo)
            return {"ok": False, "errore": motivo}
        with connetti() as conn:
            s2 = {k: v for k, v in s.items() if k != "servizio"}
            s2["note"] = (s.get("note") or []) + [motivo + ": l'ho fatto col nostro motore"]
            conn.execute("UPDATE studio_video_lavori SET scelte=%s WHERE id=%s", (D.J(s2), lid))
            conn.commit()
        r["scelte"] = s2
        return None
    if serv and not serv.attivo():
        SV.chiavi_fresche(forza=not os.environ.get("PYTEST_CURRENT_TEST"))     # 15/12: chiave appena incollata nel sito
    if not serv or not serv.attivo():
        if serv and not _detto.get(serv.nome):
            # 15/12: il lavoro l'ha messo in coda il SITO, che il servizio lo vede attivo; qui (worker dei video) le sue
            # chiavi non ci sono. Una riga sola nel log, con i NOMI che mancano (mai un valore).
            _detto[serv.nome] = True
            log.warning("STUDIO_VIDEO %s chiesto dal lavoro %s ma non attivo in questo processo: qui mancano %s "
                        "(vanno nei Collegamenti: le variabili messe solo sul servizio web il worker non le vede)",
                        serv.nome, lid, ", ".join(k for k in serv.chiavi if not os.environ.get(k)) or "le chiavi")
        return ripiego(f"{serv.etichetta if serv else 'il servizio'} non è attivo")
    tempo_max = tempo_max or float(SV.limiti_base()["tempo_max_s"])
    t0 = time.monotonic()
    cartella = tempfile.mkdtemp(prefix="studio_servizio_")
    try:
        with connetti() as conn:
            SV._fase(conn, lid, f"invio a {serv.etichetta}")
            dati = dati_lavoro(conn, r)
        try:
            eid = serv.avvia(dati)
        except D.Errore as e:
            return ripiego(str(e))
        with connetti() as conn:
            conn.execute("UPDATE studio_video_lavori SET esito=%s, fase=%s WHERE id=%s",
                         (D.J({"servizio": serv.nome, "esterno": eid}), f"{serv.etichetta} lo sta preparando", lid))
            conn.commit()
        annullato = SV._annullato(connetti, lid)
        while True:
            if annullato():
                return {"ok": False, "annullato": True}
            st = serv.controlla(eid)
            if st["stato"] == "pronto":
                break
            if st["stato"] == "errore":
                return ripiego(f"{serv.etichetta}: {st.get('errore') or 'non riuscito'}")
            if time.monotonic() - t0 > tempo_max:
                return ripiego(f"{serv.etichetta} ci mette troppo")
            DORMI(CONTROLLA_OGNI_S)
        with connetti() as conn:
            SV._fase(conn, lid, "scarico il video")
        path = os.path.join(cartella, "uscita.mp4")
        try:
            n = SCARICA(st["url"], path, SCARICA_MAX)
        except D.Errore as e:
            # ondata 3: indirizzo non sicuro o file enorme dal servizio = lavoro fallito; ora si rifà col motore nostro
            return ripiego(f"{serv.etichetta}: {e}")
        with open(path, "rb") as f:
            testa = f.read(64)
        info = SV.riconosci(testa)
        if not n or not info or info["genere"] != "video":
            return ripiego(f"{serv.etichetta} ha dato un file che non è un video")
        dur = larg = alt = None
        prev = None
        try:                                           # durata e anteprima con ffprobe/ffmpeg se ci sono
            from . import studio_video_motore as M
            rend = M.Rendering(cartella, 720, 120)
            x = rend.info(path, info["demuxer"])
            dur, larg, alt = x.get("durata"), x.get("larghezza"), x.get("altezza")
            prev = rend.anteprima(path, float(dur or 2))
        except Exception:
            pass
        formato = "16:9" if (larg and alt and larg > alt) else ("1:1" if larg and alt and larg == alt else "9:16")
        with connetti() as conn:
            row = conn.execute("SELECT stato FROM studio_video_lavori WHERE id=%s", (lid,)).fetchone()
            if not row or row["stato"] != "in_corso":
                return {"ok": False, "annullato": True}
            nome = (r.get("titolo") or "video").replace(" ", "_")
            fid = SV.salva_da_disco(conn, did, "uscita", f"{nome}_{formato.replace(':', 'x')}.mp4", path, info["mime"], formato, lid,
                                    durata_s=dur, larghezza=larg, altezza=alt)
            if prev:
                SV.salva_file(conn, did, "anteprima", f"{nome}.jpg", prev, "image/jpeg", None, lid)
            esito = {"uscite": [fid], "servizio": serv.nome, "esterno": eid, "note": list(s.get("note") or []) +
                     [f"fatto con {serv.etichetta}"], "secondi_lavoro": round(time.monotonic() - t0, 1)}
            conn.execute("UPDATE studio_video_lavori SET stato='pronto', finito=now(), fase=NULL, esito=%s WHERE id=%s "
                         "AND stato='in_corso'", (D.J(esito), lid))
            conn.commit()
        log.warning("STUDIO_VIDEO pronto con %s: salone %s, lavoro %s", serv.nome, did, lid)
        return {"ok": True, **esito}
    except D.Errore as e:
        SV._errore(connetti, lid, str(e))
        return {"ok": False, "errore": str(e)}
    except Exception as e:
        log.warning("STUDIO_VIDEO servizio %s lavoro %s: %s %s", serv.nome, lid, type(e).__name__, str(e)[:200])
        return ripiego(f"{serv.etichetta} non ha risposto")
    finally:
        import shutil
        shutil.rmtree(cartella, ignore_errors=True)
