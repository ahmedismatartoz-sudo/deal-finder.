"""Skovo Studio: notifiche sul telefono (Web Push) e promemoria all'ora esatta (12/12, cliente WRC Auto).

Web Push standard, senza pacchetti in più (solo `cryptography` e `httpx`, già nei requirements):
  * RFC 8291 (cifratura del messaggio, "aes128gcm" di RFC 8188): ECDH P-256 con la chiave del telefono + HKDF-SHA256;
  * RFC 8292 (VAPID): JWT ES256 firmato con la chiave del server, header "Authorization: vapid t=..., k=...";
  * RFC 8030 (invio): POST all'endpoint del telefono con TTL e Urgency; 404/410 = iscrizione scaduta -> cancellata.
Chiavi VAPID dalle variabili d'ambiente STUDIO_VAPID_PUBLIC (punto P-256 non compresso, base64url) e
STUDIO_VAPID_PRIVATE (32 byte, base64url; va bene anche un PEM): si generano con scripts/studio_vapid_chiavi.py.
Senza chiavi Studio funziona come prima (i promemoria arrivano nella pagina all'ora giusta), solo senza push.

Promemoria: "ricordami alle 17 l'appuntamento" -> riga in studio_promemoria; un giro leggero ogni 30 s (per processo)
prende quelli scaduti con UN UPDATE atomico (FOR UPDATE SKIP LOCKED + preso_il): con più processi ognuno suona una
volta sola. Ripetizioni ("ogni lunedì alle 8", "tutti i giorni", "dal lunedì al venerdì", "ogni mese il 5") calcolate
sull'orologio di Roma (giuste col cambio dell'ora).

Avvisi delle automazioni (studio_api._controlli + cacce) mandati anche come push: appuntamento tra poco, ore
dimenticate accese, auto trovata in Germania/Italia con buon margine, contatto nuovo da richiamare.

Regola del titolare: nessuna notifica dalle 22:00 alle 08:00 (D.in_silenzio) TRANNE i promemoria a cui ha detto lui
l'ora ("alle 23", "tra 20 minuti"): quelli suonano lo stesso. Gli altri aspettano le 8.

Tabelle: db/migrations/081_studio_notifiche.sql. Pagina: static/scovo/studio_notifiche.js + studio_sw.js (servito
come /studio-sw.js con scope /studio) + studio.webmanifest (Studio si installa sul telefono).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import re
import socket
import struct
import threading
import time
import urllib.parse
import zlib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import studio_dati as D

log = logging.getLogger("studio")

CARTELLA = Path(__file__).resolve().parent / "static" / "scovo"
CICLO_S = int(os.environ.get("STUDIO_NOTIFICHE_S", "30"))
TIMEOUT_S = 10
PRESA_MAX = timedelta(minutes=5)        # un processo morto a metà: dopo 5 minuti un altro riprende il promemoria
FINESTRA_AVVISI = timedelta(minutes=30)  # avvisi più vecchi di così non diventano notifiche (es. dopo un riavvio)
TENTATIVI_MAX = 3
DISPOSITIVI_MAX = 10                    # per salone: oltre, si tolgono i più vecchi
PUSH_PER_SALONE_GIRO = 6                # avvisi delle automazioni per salone in un giro (niente raffiche)
PAYLOAD_MAX = 3000                      # byte del messaggio in chiaro (il servizio push accetta fino a 4096 cifrati)
RS = 4096
ERRORI_MAX = 30                         # errori di fila: l'iscrizione è morta, si toglie

TIPI = {
    "promemoria": "Promemoria che mi chiedi",
    "agenda": "Appuntamento tra poco",
    "ore": "Ore di lavoro dimenticate accese",
    "affari": "Auto trovata in Germania o in Italia con buon margine",
    "contatti": "Contatto nuovo da richiamare",
    "online": "Auto pronta e online sui portali",
    # 13/12 proattivo: «niente consigli» = spento qui. Non è una notifica sul telefono: è la dritta del giorno dopo
    # (studio_proattivo: «Ieri ho visto che facevi fatica con i promemoria. Si fa così...») in Oggi e nel buongiorno.
    "consigli": "Consigli di Jarvis: il giorno dopo ti spiego come si fa una cosa che non ti riusciva",
}
RIPETI = ("giorno", "lavorativi", "settimana", "mese")
SILENZIO_FRASE = "dalle 22 alle 8 niente notifiche, tranne i promemoria a cui mi dici tu l'ora"


# ================================================================== base64url e chiavi
def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def deb64(s) -> bytes:
    """base64url (o base64 normale), con o senza '=' in fondo. ValueError se non lo è."""
    if isinstance(s, (bytes, bytearray)):
        s = bytes(s).decode("ascii", "strict")
    s = str(s or "").strip()
    if not s or not re.fullmatch(r"[A-Za-z0-9_\-+/]+=*", s):
        raise ValueError("base64 non valido")
    s = s.rstrip("=").replace("+", "-").replace("/", "_")
    if len(s) % 4 == 1:
        raise ValueError("base64 non valido")
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _ec():
    from cryptography.hazmat.primitives.asymmetric import ec
    return ec


def chiave_privata(d: bytes):
    """Chiave privata P-256 dai 32 byte dello scalare."""
    ec = _ec()
    if len(d) != 32:
        raise ValueError("la chiave privata P-256 è di 32 byte")
    n = int.from_bytes(d, "big")
    return ec.derive_private_key(n, ec.SECP256R1())


def pubblica_raw(chiave) -> bytes:
    """Punto pubblico non compresso (65 byte, 0x04 || X || Y) di una chiave privata o pubblica."""
    from cryptography.hazmat.primitives import serialization
    pub = chiave.public_key() if hasattr(chiave, "public_key") else chiave
    return pub.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def pubblica_da_raw(raw: bytes):
    ec = _ec()
    if len(raw) != 65 or raw[0] != 4:
        raise ValueError("chiave pubblica P-256 non valida")
    return ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), raw)       # controlla che stia sulla curva


def privata_raw(chiave) -> bytes:
    return chiave.private_numbers().private_value.to_bytes(32, "big")


def genera_chiavi() -> tuple[str, str]:
    """Coppia VAPID nuova: (pubblica, privata) in base64url. Mai nei log."""
    ec = _ec()
    k = ec.generate_private_key(ec.SECP256R1())
    return b64u(pubblica_raw(k)), b64u(privata_raw(k))


_vapid_cache: dict = {}


def vapid():
    """(chiave privata, pubblica raw 65 byte) dalle variabili d'ambiente, o None se mancano o non vanno.
    La pubblica, se c'è, deve essere quella della privata (altrimenti i telefoni iscritti con l'altra non
    riceverebbero niente): se non lo è, notifiche spente e un avviso nel log (senza le chiavi)."""
    pub_s = os.environ.get("STUDIO_VAPID_PUBLIC", "").strip()
    priv_s = os.environ.get("STUDIO_VAPID_PRIVATE", "").strip()
    chiave = (pub_s, hashlib.sha256(priv_s.encode()).hexdigest())
    if _vapid_cache.get("chiave") == chiave:
        return _vapid_cache["val"]
    val = None
    if priv_s:
        try:
            if priv_s.startswith("-----BEGIN"):
                from cryptography.hazmat.primitives import serialization
                k = serialization.load_pem_private_key(priv_s.replace("\\n", "\n").encode(), password=None)
            else:
                k = chiave_privata(deb64(priv_s))
            raw = pubblica_raw(k)
            if pub_s and deb64(pub_s) != raw:
                log.warning("STUDIO notifiche: STUDIO_VAPID_PUBLIC non corrisponde a STUDIO_VAPID_PRIVATE: notifiche spente")
            else:
                val = (k, raw)
        except Exception as e:
            log.warning("STUDIO notifiche: chiave VAPID non valida (%s): notifiche spente", type(e).__name__)
    _vapid_cache.update(chiave=chiave, val=val)
    return val


def configurate() -> bool:
    return vapid() is not None


def chiave_pubblica() -> str | None:
    v = vapid()
    return b64u(v[1]) if v else None


# ================================================================== RFC 8291: cifratura aes128gcm
def _hmac(chiave: bytes, msg: bytes) -> bytes:
    return hmac.new(chiave, msg, hashlib.sha256).digest()


def _chiavi_contenuto(ecdh: bytes, auth: bytes, ua_pub: bytes, as_pub: bytes, salt: bytes) -> tuple[bytes, bytes]:
    """(CEK 16 byte, NONCE 12 byte) come in RFC 8291 §3.4 e RFC 8188 §2.2 (HKDF-SHA256 a un blocco)."""
    prk_key = _hmac(auth, ecdh)
    ikm = _hmac(prk_key, b"WebPush: info\x00" + ua_pub + as_pub + b"\x01")
    prk = _hmac(salt, ikm)
    cek = _hmac(prk, b"Content-Encoding: aes128gcm\x00\x01")[:16]
    nonce = _hmac(prk, b"Content-Encoding: nonce\x00\x01")[:12]
    return cek, nonce


def cifra(messaggio: bytes, p256dh, auth, salt: bytes | None = None, chiave_server=None, padding: int = 0,
          rs: int = RS) -> bytes:
    """Il corpo da mandare all'endpoint (Content-Encoding: aes128gcm), un solo record.
    p256dh/auth: base64url (o byte) dall'iscrizione del telefono. salt e chiave_server (effimera) si passano solo
    nei test (vettori dell'RFC); di norma sono nuovi a ogni messaggio."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    ec = _ec()
    ua_pub = p256dh if isinstance(p256dh, (bytes, bytearray)) else deb64(p256dh)
    auth = auth if isinstance(auth, (bytes, bytearray)) else deb64(auth)
    ua_pub, auth = bytes(ua_pub), bytes(auth)
    if len(auth) != 16:
        raise ValueError("auth del telefono non valido (16 byte)")
    ua = pubblica_da_raw(ua_pub)
    salt = salt if salt is not None else os.urandom(16)
    if len(salt) != 16:
        raise ValueError("salt di 16 byte")
    k = chiave_server or ec.generate_private_key(ec.SECP256R1())
    as_pub = pubblica_raw(k)
    ecdh = k.exchange(ec.ECDH(), ua)
    cek, nonce = _chiavi_contenuto(ecdh, auth, ua_pub, as_pub, salt)
    chiaro = bytes(messaggio) + b"\x02" + b"\x00" * max(0, int(padding))
    if len(chiaro) + 16 > rs:
        raise ValueError("messaggio troppo lungo per un record")
    testa = salt + struct.pack("!IB", rs, len(as_pub)) + as_pub
    return testa + AESGCM(cek).encrypt(nonce, chiaro, None)


def decifra(corpo: bytes, ua_privata, auth) -> bytes:
    """Il contrario di cifra(), come fa il telefono (per le prove: "decifra quello che cifri")."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    ec = _ec()
    auth = auth if isinstance(auth, (bytes, bytearray)) else deb64(auth)
    if len(corpo) < 21:
        raise ValueError("corpo troppo corto")
    salt, rs, idlen = corpo[:16], struct.unpack("!I", corpo[16:20])[0], corpo[20]
    as_pub = corpo[21:21 + idlen]
    cifrato = corpo[21 + idlen:]
    if rs < 18 or len(cifrato) > rs:
        raise ValueError("record non valido")
    ecdh = ua_privata.exchange(ec.ECDH(), pubblica_da_raw(as_pub))
    cek, nonce = _chiavi_contenuto(ecdh, bytes(auth), pubblica_raw(ua_privata), as_pub, salt)
    chiaro = AESGCM(cek).decrypt(nonce, cifrato, None).rstrip(b"\x00")
    if not chiaro.endswith(b"\x02"):
        raise ValueError("delimitatore dell'ultimo record mancante")
    return chiaro[:-1]


# ================================================================== RFC 8292: VAPID (JWT ES256)
def soggetto() -> str:
    s = os.environ.get("STUDIO_VAPID_SUB", "").strip()
    if s.startswith(("mailto:", "https://")):
        return s
    return os.environ.get("PUBLIC_URL", "https://scovo.onrender.com").rstrip("/")


def pubblico_di(endpoint: str) -> str:
    u = urllib.parse.urlsplit(endpoint)
    porta = f":{u.port}" if u.port and u.port != 443 else ""
    return f"{u.scheme}://{u.hostname}{porta}"


def jwt_vapid(aud: str, chiave, adesso: float | None = None, durata_s: int = 12 * 3600, sub: str | None = None) -> str:
    """JWT ES256 (firma r||s di 64 byte, non DER) con aud = origine dell'endpoint, exp entro 24 ore, sub di contatto."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    ec = _ec()
    durata_s = max(60, min(int(durata_s), 24 * 3600))
    t = int(adesso if adesso is not None else time.time())
    testa = b64u(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    corpo = b64u(json.dumps({"aud": aud, "exp": t + durata_s, "sub": sub or soggetto()}, separators=(",", ":")).encode())
    firmato = f"{testa}.{corpo}".encode()
    r, s = decode_dss_signature(chiave.sign(firmato, ec.ECDSA(hashes.SHA256())))
    return f"{testa}.{corpo}.{b64u(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"


def verifica_jwt(token: str, pub_raw: bytes) -> dict:
    """Verifica un JWT ES256 con la chiave pubblica (per le prove e per controllare le chiavi). ValueError se no."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
    ec = _ec()
    try:
        t, c, f = token.split(".")
    except ValueError:
        raise ValueError("JWT non valido")
    testa = json.loads(deb64(t))
    if testa.get("alg") != "ES256":
        raise ValueError("algoritmo non ES256")
    sig = deb64(f)
    if len(sig) != 64:
        raise ValueError("firma non di 64 byte")
    der = encode_dss_signature(int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big"))
    try:
        pubblica_da_raw(pub_raw).verify(der, f"{t}.{c}".encode(), ec.ECDSA(hashes.SHA256()))
    except InvalidSignature:
        raise ValueError("firma non valida")
    return json.loads(deb64(c))


def intestazione_vapid(endpoint: str, adesso: float | None = None) -> str | None:
    v = vapid()
    if not v:
        return None
    return f"vapid t={jwt_vapid(pubblico_di(endpoint), v[0], adesso)}, k={b64u(v[1])}"


# ================================================================== iscrizioni dei telefoni
# solo i servizi push dei browser (l'endpoint arriva dal telefono: niente POST verso indirizzi qualunque)
HOST_PUSH = (".googleapis.com", ".push.apple.com", ".push.services.mozilla.com", ".notify.windows.com")


def _host_extra() -> tuple:
    return tuple("." + h.strip().lstrip(".").lower() for h in os.environ.get("STUDIO_PUSH_HOST", "").split(",") if h.strip())


def endpoint_valido(u) -> str:
    """L'endpoint, se è https verso un servizio push noto (Google/Chrome/Android, Apple, Mozilla, Microsoft)."""
    s = str(u or "")
    if not s or len(s) > 2000 or re.search(r"[\s\x00-\x1f\x7f]", s):
        raise D.Errore("iscrizione non valida")
    try:
        p = urllib.parse.urlsplit(s)
        porta = p.port
    except ValueError:
        raise D.Errore("iscrizione non valida")
    host = (p.hostname or "").lower()
    if p.scheme != "https" or not host or p.username or p.password or porta not in (None, 443) or "@" in p.netloc:
        raise D.Errore("iscrizione non valida")
    if not any(("." + host).endswith(h) for h in HOST_PUSH + _host_extra()):
        raise D.Errore("servizio di notifiche non riconosciuto")
    return s


def chiavi_valide(p256dh, auth) -> tuple[str, str]:
    try:
        pub = deb64(p256dh)
        pubblica_da_raw(pub)
        a = deb64(auth)
    except Exception:
        raise D.Errore("iscrizione non valida (chiavi del telefono)")
    if len(a) != 16:
        raise D.Errore("iscrizione non valida (chiavi del telefono)")
    return b64u(pub), b64u(a)


def iscrivi(conn, did: int, a: dict, persona: int | None = None, sessione: str | None = None) -> dict:
    """persona/sessione (01/01): il telefono di un collega della squadra. NULL = del titolare: le due cose non si mischiano mai."""
    if not configurate():
        raise D.Errore("le notifiche non sono ancora attive sul server (mancano le chiavi): avvisa l'assistenza")
    ep = endpoint_valido(a.get("endpoint"))
    p, au = chiavi_valide(a.get("p256dh"), a.get("auth"))
    nome = D.testo(a.get("dispositivo"), 60)
    # stesso telefono iscritto di nuovo (o passato a un altro account del salone): una riga sola, all'ultimo che l'ha chiesto
    r = conn.execute("INSERT INTO studio_push (dealer_id, endpoint, p256dh, auth, dispositivo, persona_id, sessione) VALUES (%s, %s, %s, %s, %s, %s, %s) "
                     "ON CONFLICT (endpoint) DO UPDATE SET dealer_id=EXCLUDED.dealer_id, p256dh=EXCLUDED.p256dh, auth=EXCLUDED.auth, "
                     "persona_id=EXCLUDED.persona_id, sessione=EXCLUDED.sessione, dispositivo=COALESCE(EXCLUDED.dispositivo, studio_push.dispositivo), errori=0 RETURNING id",
                     (did, ep, p, au, nome, persona, sessione)).fetchone()
    conn.execute("DELETE FROM studio_push WHERE dealer_id=%s AND persona_id IS NOT DISTINCT FROM %s AND id NOT IN (SELECT id FROM studio_push WHERE "
                 "dealer_id=%s AND persona_id IS NOT DISTINCT FROM %s ORDER BY id DESC LIMIT %s)", (did, persona, did, persona, DISPOSITIVI_MAX))
    conn.commit()
    n = conn.execute("SELECT count(*) AS n FROM studio_push WHERE dealer_id=%s AND persona_id IS NOT DISTINCT FROM %s", (did, persona)).fetchone()["n"]
    log.info("STUDIO notifiche: commerciante %s, telefono iscritto (%s dispositivi)", did, n)
    return {"ok": True, "id": r["id"] if r else None, "dispositivi": int(n)}


def disiscrivi(conn, did: int, a: dict, persona: int | None = None) -> dict:
    if a.get("id") not in (None, ""):
        i = D.intero(a.get("id"), "dispositivo")
        r = conn.execute("DELETE FROM studio_push WHERE dealer_id=%s AND persona_id IS NOT DISTINCT FROM %s AND id=%s RETURNING id", (did, persona, i)).fetchall()
    elif a.get("endpoint"):
        r = conn.execute("DELETE FROM studio_push WHERE dealer_id=%s AND persona_id IS NOT DISTINCT FROM %s AND endpoint=%s RETURNING id",
                         (did, persona, str(a["endpoint"]).strip()[:2000])).fetchall()
    else:
        raise D.Errore("quale telefono tolgo?")
    conn.commit()
    return {"ok": True, "tolti": len(r)}


def rinnova(conn, a: dict) -> dict:
    """Il browser ha cambiato iscrizione (pushsubscriptionchange nel service worker, senza accesso): si sostituisce
    solo se il vecchio endpoint c'è già (è un segreto del telefono)."""
    vecchio = str(a.get("vecchio") or "").strip()[:2000]
    if not vecchio:
        raise D.Errore("iscrizione non valida")
    ep = endpoint_valido(a.get("endpoint"))
    p, au = chiavi_valide(a.get("p256dh"), a.get("auth"))
    if ep != vecchio and conn.execute("SELECT 1 AS x FROM studio_push WHERE endpoint=%s", (ep,)).fetchone():
        conn.execute("DELETE FROM studio_push WHERE endpoint=%s", (vecchio,))
        conn.commit()
        return {"ok": True}
    r = conn.execute("UPDATE studio_push SET endpoint=%s, p256dh=%s, auth=%s, errori=0 WHERE endpoint=%s RETURNING id",
                     (ep, p, au, vecchio)).fetchall()
    conn.commit()
    return {"ok": bool(r)}


def dispositivi(conn, did: int) -> list:
    righe = conn.execute("SELECT id, dispositivo, creato, ultimo_ok, errori FROM studio_push WHERE dealer_id=%s AND persona_id IS NULL ORDER BY id",
                         (did,)).fetchall()
    return [D._riga(r) for r in righe]


# ================================================================== preferenze
def preferenze(conn, did: int) -> dict:
    r = conn.execute("SELECT tipi, margine_min FROM studio_notifiche_pref WHERE dealer_id=%s", (did,)).fetchone()
    tipi = (r or {}).get("tipi") or {}
    if isinstance(tipi, str):
        try:
            tipi = json.loads(tipi)
        except ValueError:
            tipi = {}
    return {"tipi": {k: bool(tipi.get(k, True)) for k in TIPI},
            "margine_min": int((r or {}).get("margine_min") if r and r.get("margine_min") is not None else 3000)}


def salva_preferenze(conn, did: int, a: dict) -> dict:
    p = preferenze(conn, did)
    tipi = dict(p["tipi"])
    for k in TIPI:
        if k in a and a[k] is not None:
            tipi[k] = D.vero(a[k])
    if isinstance(a.get("tipi"), dict):
        for k, v in a["tipi"].items():
            if k in TIPI:
                tipi[k] = D.vero(v)
    marg = p["margine_min"]
    if a.get("margine_min") not in (None, ""):
        v = a["margine_min"]
        if isinstance(v, str):                          # "4.500 €" = quattromilacinquecento
            v = v.replace("€", "").replace(" ", "")
            v = v.replace(".", "") if re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+(?:,\d+)?", v) else v
        x = D.num(v)
        marg = D.intero(x if x is not None else v, "margine minimo", 0, 1_000_000)
    conn.execute("INSERT INTO studio_notifiche_pref (dealer_id, tipi, margine_min) VALUES (%s, %s, %s) "
                 "ON CONFLICT (dealer_id) DO UPDATE SET tipi=EXCLUDED.tipi, margine_min=EXCLUDED.margine_min, aggiornato=now()",
                 (did, D.J(tipi), marg))
    conn.commit()
    return {"ok": True, **preferenze(conn, did)}


# ================================================================== invio
def _http():
    import httpx
    return httpx.Client(timeout=TIMEOUT_S, follow_redirects=False)


def corpo_messaggio(msg: dict) -> bytes:
    """Il JSON per il service worker, dentro PAYLOAD_MAX (il testo si accorcia, mai il link)."""
    m = {**({"azioni": [x for x in msg["azioni"] if x in ("parla", "dopo")]} if msg.get("azioni") else {}),
         "titolo": str(msg.get("titolo") or "Studio")[:120], "testo": str(msg.get("testo") or "")[:1500],
         "url": url_sicuro(msg.get("url")), "tag": str(msg.get("tag") or "")[:80], "tipo": str(msg.get("tipo") or "")[:30]}
    b = json.dumps(m, ensure_ascii=False, separators=(",", ":")).encode()
    while len(b) > PAYLOAD_MAX and m["testo"]:
        m["testo"] = m["testo"][: max(0, len(m["testo"]) - (len(b) - PAYLOAD_MAX) - 3)] + "…"
        if len(m["testo"]) <= 1:
            m["testo"] = ""
        b = json.dumps(m, ensure_ascii=False, separators=(",", ":")).encode()
    return b


def url_sicuro(u) -> str:
    """Il tocco sulla notifica apre solo pagine di Studio."""
    s = str(u or "").strip()
    return s if re.fullmatch(r"/(?:studio(?:/jarvis)?|squadra)(?:\?[A-Za-z0-9_=&%.\-]*)?", s) else "/studio"


def manda(conn, did: int, msg: dict, http=None, adesso: datetime | None = None, persona: int | None = None) -> dict:
    """Manda una notifica ai telefoni del titolare o, con persona, solo a quelli di quel collega. Ritorna {inviate, tolte, errori, transitori, dispositivi}.
    404/410: iscrizione scaduta, si cancella. 429/5xx/rete: errore passeggero (si conta). Mai endpoint o chiavi nei log."""
    out = {"inviate": 0, "tolte": 0, "errori": 0, "transitori": 0, "dispositivi": 0, "configurate": configurate()}
    if not out["configurate"]:
        return out
    if persona is not None:                                 # tolto dalla squadra, uscito o fermo da 90 giorni: il suo telefono non riceve più
        from .sessions import SESSIONE_GIORNI
        conn.execute("DELETE FROM studio_push p WHERE p.dealer_id=%s AND p.persona_id=%s AND NOT EXISTS (SELECT 1 FROM dealer_sessions s JOIN studio_persone x ON "
                     "x.id=p.persona_id AND x.dealer_id=p.dealer_id AND x.attiva WHERE s.id=p.sessione AND s.dealer_id=p.dealer_id AND s.method='persona:' || p.persona_id "
                     "AND s.revoked_at IS NULL AND s.last_seen_at > now() - make_interval(days => %s))", (did, persona, SESSIONE_GIORNI))
    subs = conn.execute("SELECT id, endpoint, p256dh, auth FROM studio_push WHERE dealer_id=%s AND persona_id IS NOT DISTINCT FROM %s ORDER BY id", (did, persona)).fetchall()
    out["dispositivi"] = len(subs)
    if not subs:
        return out
    corpo = corpo_messaggio(msg)
    ttl = int(msg.get("ttl") or 3600)
    proprio = http is None
    http = http or _http()
    try:
        for s in subs:
            stato = None
            try:
                ep = endpoint_valido(s["endpoint"])
                dati = cifra(corpo, s["p256dh"], s["auth"])
                testa = {"TTL": str(max(0, min(ttl, 7 * 24 * 3600))), "Content-Encoding": "aes128gcm",
                         "Content-Type": "application/octet-stream", "Urgency": "high" if msg.get("urgente") else "normal",
                         "Authorization": intestazione_vapid(ep)}
                if msg.get("topic") and re.fullmatch(r"[A-Za-z0-9_\-]{1,32}", str(msg["topic"])):
                    testa["Topic"] = str(msg["topic"])
                stato = http.post(ep, content=dati, headers=testa).status_code
            except D.Errore:
                stato = 410                                         # endpoint che non passa più i controlli: via
            except ValueError:
                stato = 410                                         # chiavi del telefono rovinate: via
            except Exception as e:
                log.warning("STUDIO push commerciante %s dispositivo %s: rete (%s)", did, s["id"], type(e).__name__)
                stato = 0
            if stato in (200, 201, 202):
                out["inviate"] += 1
                conn.execute("UPDATE studio_push SET ultimo_ok=%s, errori=0 WHERE id=%s AND dealer_id=%s",
                             (adesso or D.ora(), s["id"], did))
            elif stato in (404, 410):
                out["tolte"] += 1
                conn.execute("DELETE FROM studio_push WHERE id=%s AND dealer_id=%s", (s["id"], did))
                log.info("STUDIO push commerciante %s: iscrizione %s scaduta, tolta", did, s["id"])
            else:
                transitorio = stato == 0 or stato == 429 or (stato or 0) >= 500
                out["transitori" if transitorio else "errori"] += 1
                r = conn.execute("UPDATE studio_push SET errori=errori+1 WHERE id=%s AND dealer_id=%s RETURNING errori",
                                 (s["id"], did)).fetchone()
                if r and int(r["errori"]) >= ERRORI_MAX:
                    conn.execute("DELETE FROM studio_push WHERE id=%s AND dealer_id=%s", (s["id"], did))
                    out["tolte"] += 1
                if stato:
                    log.warning("STUDIO push commerciante %s dispositivo %s: risposta %s", did, s["id"], stato)
        conn.commit()
    finally:
        if proprio:
            try:
                http.close()
            except Exception:
                pass
    return out


# ================================================================== promemoria: quando
_NUMERI = {"un": 1, "uno": 1, "una": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6, "sette": 7, "otto": 8,
           "nove": 9, "dieci": 10, "undici": 11, "dodici": 12, "quindici": 15, "venti": 20, "venticinque": 25,
           "trenta": 30, "quaranta": 40, "quarantacinque": 45, "cinquanta": 50}
_ORE_PAROLE = {"due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6, "sette": 7, "otto": 8, "nove": 9, "dieci": 10,
               "undici": 11, "dodici": 12, "tredici": 13, "quattordici": 14, "quindici": 15, "sedici": 16,
               "diciassette": 17, "diciotto": 18, "diciannove": 19, "venti": 20, "ventuno": 21, "ventidue": 22,
               "ventitre": 23}
_SETT = ("lunedi", "martedi", "mercoledi", "giovedi", "venerdi", "sabato", "domenica")
_ORA_SOLA_RE = re.compile(
    r"(?:(?:alle|ore|per le|verso le|a)\s+)?(?:\d{1,2}(?:\s*[:.h]\s*\d{2})?|mezzogiorno|mezzanotte|l'?una)"
    r"(?:\s+e\s+(?:mezz[ao]|un quarto|\d{1,2}))?"
    r"(?:\s+(?:del pomeriggio|di pomeriggio|di sera|della sera|di mattina|della mattina|del mattino|di notte|in punto))?")


def _norm(s) -> str:
    s = D._senza_accenti(str(s or "").lower()).replace("’", "'").replace("`", "'")
    s = D.ore_in_cifre(re.sub(r"\s+", " ", s).strip(" .,!;"))             # 23/12 caccia: anche "all'una"
    s = re.sub(r"\bdomattina\b", "domani mattina", s)
    s = re.sub(r"\bstamane\b", "stamattina", s)
    s = re.sub(r"\bl'?una\b", "13" if re.search(r"pomeriggio", s) else "1", s)
    # "alle tre", "per le dieci e mezza": l'ora in parole diventa cifre
    s = re.sub(r"\b(alle|ore|per le|verso le) (" + "|".join(_ORE_PAROLE) + r")\b",
               lambda m: f"{m[1]} {_ORE_PAROLE[m[2]]}", s)
    return s


def _utc(t: datetime) -> datetime:
    """Confronti e differenze sempre in UTC: tra due orari con lo stesso fuso Python usa l'orologio da parete."""
    return t.astimezone(timezone.utc)


def locale(g: date, h: int, m: int) -> datetime:
    """Le h:m di Roma del giorno g; un'ora che non esiste (cambio dell'ora legale) diventa quella vera."""
    return datetime(g.year, g.month, g.day, h, m, tzinfo=D.ROMA).astimezone(timezone.utc).astimezone(D.ROMA)


def _durata(s: str) -> timedelta | None:
    """'20 minuti', "mezz'ora", "un'ora e mezza", '2 ore e 15', 'un quarto d'ora', '3 giorni', '1,5 ore' -> timedelta."""
    s = " " + s + " "
    s = re.sub(r"\bun quarto d'? ?ora\b", "15 minuti", s)
    s = re.sub(r"\btre quarti d'? ?ora\b", "45 minuti", s)
    s = re.sub(r"\bmezz'? ?ora\b", "30 minuti", s)
    s = re.sub(r"\bun paio d'? ?ore\b", "2 ore", s)
    s = re.sub(r"\bun paio di (minuti|giorni)\b", r"2 \1", s)
    s = re.sub(r"\bun'? ?ora\b", "1 ora", s)
    s = re.sub(r"\b(ora|ore)\s+e\s+(\d{1,2})\b(?!\s*(?:min|ore|ora|giorn|sett))", r"\1 \2 minuti", s)
    tot = 0.0
    trovato = False

    def conta(m):
        nonlocal tot, trovato
        v = m[1].replace(",", ".")
        n = float(v) if re.fullmatch(r"\d+(?:\.\d+)?", v) else _NUMERI.get(v)
        if n is None:
            return m[0]
        u = m[2]
        minuti = (n if u.startswith("min") or u == "m" else n * 60 if u.startswith(("or", "h")) else
                  n * 1440 if u.startswith("giorn") else n * 10080)
        if m[3]:
            minuti += 30 if u.startswith(("or", "h")) else 720 if u.startswith("giorn") else 0
        tot += minuti
        trovato = True
        return " "

    resto = re.sub(r"(\d+(?:[.,]\d+)?|[a-z]+)\s*(minuti|minuto|min|m|ore|ora|h|giorni|giorno|settimane|settimana)\b"
                   r"(\s+e\s+mezz[ao])?", conta, s)
    resto = re.sub(r"\b(e|ed|circa|piu o meno)\b", " ", resto).strip(" ,")
    if not trovato or resto or tot <= 0:
        return None
    return timedelta(minutes=tot)


def _hm(hhmm: str) -> tuple[int, int]:
    h, m = str(hhmm).split(":")
    return int(h), int(m)


def prossima(ripeti: str, ora_locale: str, giorno: int | None, dopo: datetime) -> datetime:
    """La prossima volta (strettamente dopo `dopo`) di un promemoria ripetuto, sull'orologio di Roma."""
    import calendar
    h, m = _hm(ora_locale)
    d0 = dopo.astimezone(D.ROMA).date()
    for i in range(0, 800):
        g = d0 + timedelta(days=i)
        if ripeti == "giorno":
            ok = True
        elif ripeti == "lavorativi":
            ok = g.weekday() < 5
        elif ripeti == "settimana":
            ok = g.weekday() == int(giorno or 0)
        elif ripeti == "mese":
            ok = g.day == min(int(giorno or 1), calendar.monthrange(g.year, g.month)[1])
        else:
            raise ValueError(ripeti)
        if ok:
            t = locale(g, h, m)
            if _utc(t) > _utc(dopo):
                return t
    raise ValueError("nessuna prossima volta")


def _ripetizione(s: str):
    """('giorno'|..., giorno, resto, ora di default) se il testo dice una ripetizione, altrimenti None."""
    pat = [
        (r"(?:ogni|tutti i) giorn[oi] (?:lavorativ[oi]|ferial[ei])|(?:nei|i) giorni (?:lavorativi|feriali)|"
         r"dal lunedi al venerdi|da lunedi a venerdi", "lavorativi", None),
        (r"(?:ogni|tutti i|tutte le) (?:giorn[oi]|santo giorno)", "giorno", None),
        (r"(?:ogni|tutte le) mattin[ae]", "giorno", "09:00"),
        (r"(?:ogni|tutti i) pomerigg?i?o?", "giorno", "15:00"),
        (r"(?:ogni|tutte le) ser[ae]", "giorno", "18:00"),
    ]
    for r, rip, ora in pat:
        m = re.match(r"(?:" + r + r")\b", s)
        if m:
            return rip, None, s[m.end():], ora
    m = re.match(r"(?:ogni|tutti i|tutte le) (" + "|".join(_SETT) + r")\b", s)
    if m:
        return "settimana", _SETT.index(m[1]), s[m.end():], None
    m = re.match(r"(?:il |la )?(" + "|".join(_SETT) + r") di ogni settimana\b", s)
    if m:
        return "settimana", _SETT.index(m[1]), s[m.end():], None
    m = re.match(r"(?:ogni|tutte le) settiman[ae]\b", s)
    if m:
        return "settimana", None, s[m.end():], None
    m = (re.match(r"(?:ogni|tutti i) mes[ei](?: (?:il|al|nel giorno) (\d{1,2}))?\b", s)
         or re.match(r"(?:il )?(\d{1,2}) (?:di ogni|del|di tutti i) mes[ei]\b", s)
         or re.match(r"ogni (\d{1,2}) del mese\b", s))
    if m:
        g = int(m[1]) if m.lastindex and m[1] else None
        if g is not None and not 1 <= g <= 31:
            raise D.Errore("giorno del mese non valido")
        return "mese", g, s[m.end():], None
    return None


def _ora_detta(resto: str) -> bool:
    return bool(re.search(r"(?<![\d/.\-])\d{1,2}(?:\s*[:.h]\s*\d{2})?(?![\d/\-])|mezzogiorno|mezzanotte", resto))


def _ora_del_testo(resto: str, default: str, contesto: str) -> tuple[int, int]:
    r = resto.strip()
    if re.search(r"\bmezzanotte\b", r):
        return 0, 0
    r = re.sub(r"\b(?:alle|ore|per le|verso le|a|in punto)\b", " ", r)
    return D._ora_a_voce(r, default, contesto)


def interpreta(quando, ripeti=None, adesso: datetime | None = None) -> dict:
    """Quando suona un promemoria. Capisce 'alle 17', 'alle 5 del pomeriggio', 'tra 20 minuti', "fra mezz'ora",
    'domattina', 'domani alle 9', 'lunedì alle 10', '14/12 15:30', '2026-12-14 15:30' (anche ISO con fuso),
    'ogni lunedì alle 8', 'tutti i giorni alle 7', 'dal lunedì al venerdì alle 8:30', 'ogni mese il 5'.
    Ritorna {quando, ripeti, ora_locale, giorno, esplicita}: esplicita = il titolare ha detto l'ora (o "tra X"),
    quindi suona anche nel silenzio della notte."""
    adesso = (adesso or D.ora()).astimezone(D.ROMA)
    oggi = adesso.date()
    if isinstance(quando, datetime):
        q = quando if quando.tzinfo else quando.replace(tzinfo=D.ROMA)
        quando = q.astimezone(D.ROMA).strftime("%Y-%m-%d %H:%M")
    raw = re.sub(r"\s+", " ", str(quando or "")).strip()
    if not raw:
        raise D.Errore("quando te lo ricordo? (es. alle 17, tra 20 minuti, domattina, ogni lunedì alle 9)")
    rip_param = str(ripeti or "").strip().lower() or None
    if rip_param in ("giornaliero", "ogni giorno", "tutti i giorni", "quotidiano"):
        rip_param = "giorno"
    if rip_param in ("settimanale",):
        rip_param = "settimana"
    if rip_param in ("mensile",):
        rip_param = "mese"
    if rip_param in ("feriali", "giorni lavorativi", "lavorativo"):
        rip_param = "lavorativi"
    if rip_param in ("no", "nessuna", "mai", "una volta"):
        rip_param = None
    if rip_param and rip_param not in RIPETI:
        raise D.Errore("ripetizione non valida (ogni giorno, giorni lavorativi, ogni settimana, ogni mese)")

    # ISO con fuso: un istante preciso
    if D._ISO_FUSO_RE.fullmatch(raw):
        try:
            q = datetime.fromisoformat(raw.replace(" Z", "Z").replace("z", "Z").replace("Z", "+00:00")).astimezone(D.ROMA)
        except ValueError:
            raise D.Errore(f"data non valida: {raw}")
        return _con_ripetizione(q, rip_param, None, True, adesso)

    s = _norm(raw)
    s = re.sub(r"^(?:ricordamelo|ricordami|avvisami)\s+", "", s)

    # tra / fra ...
    m = re.fullmatch(r"(?:tra|fra|entro)\s+(.+?)(?:\s+(?:alle|per le|verso le)\s+(.+))?", s)
    if m:
        dur = _durata(m[1])
        if dur is None:
            raise D.Errore(f"non ho capito tra quanto: «{raw}»")
        if dur > timedelta(days=366):
            raise D.Errore("posso ricordarti le cose al massimo tra un anno")
        if m[2]:
            if dur.total_seconds() % 86400:
                raise D.Errore(f"non ho capito quando: «{raw}»")
            g = oggi + dur
            h, mi = _ora_del_testo(m[2], "09:00", s)
            return _con_ripetizione(locale(g, h, mi), rip_param, None, True, adesso)
        # tempo vero: in UTC (con lo stesso fuso Python somma sull'orologio da parete e sbaglia col cambio dell'ora)
        q = (_utc(adesso) + dur).astimezone(D.ROMA)
        if dur >= timedelta(days=1):
            q = q.replace(second=0, microsecond=0)
        return _con_ripetizione(q, rip_param, None, True, adesso)

    # ripetizioni dette a parole
    r = _ripetizione(s)
    if r:
        rip, giorno, resto, default = r
        resto = resto.strip(" ,")
        if re.match(r"(?:mattina|di mattina|la mattina)\b", resto):
            default = default or "09:00"
        if re.match(r"(?:pomeriggio|il pomeriggio|di pomeriggio)\b", resto):
            default = default or "15:00"
        if re.match(r"(?:sera|la sera|di sera)\b", resto):
            default = default or "18:00"
        if resto and not re.fullmatch(r"(?:(?:la |il |di )?(?:mattina|pomeriggio|sera) ?)?(?:" + _ORA_SOLA_RE.pattern + r")?", resto):
            raise D.Errore(f"non ho capito l'ora: «{raw}»")
        esplicita = _ora_detta(resto)
        h, mi = _ora_del_testo(resto, default or "09:00", s)
        if rip == "settimana" and giorno is None:
            giorno = oggi.weekday()
        if rip == "mese" and giorno is None:
            giorno = oggi.day
        ora_l = f"{h:02d}:{mi:02d}"
        q = prossima(rip, ora_l, giorno, adesso)
        return {"quando": q, "ripeti": rip, "ora_locale": ora_l, "giorno": giorno, "esplicita": esplicita}

    # data (o giorno della settimana) + ora, oppure solo l'ora
    s2 = s.replace("t", " ", 1) if re.match(r"\d{4}-\d{2}-\d{2}t", s) else s
    d, resto = D._data_a_voce(s2, oggi)
    solo_ora = d is None
    settimana = bool(re.match(r"(?:(?:per|di|il|la|questo|questa|prossimo|prossima)\s+)*(?:" + "|".join(_SETT) + r")\b(?!\s*,?\s*\d{1,2}(?:\s+[a-z]|[/\-]))", s2))
    if d is None:
        if _ORA_SOLA_RE.fullmatch(s2) or re.fullmatch(r"(?:in )?(?:mattinata|mattina|pomeriggio|serata|sera)", s2):
            d, resto = oggi, s2
        else:
            raise D.Errore(f"non ho capito quando: «{raw}» (es. alle 17, tra 20 minuti, domani alle 9)")
    resto = resto.strip(" ,")
    if resto and not re.fullmatch(r"(?:(?:in |la |il |di )?(?:mattinata|mattina|pomeriggio|serata|sera|notte) ?)?(?:" +
                                  _ORA_SOLA_RE.pattern + r")?(?: ?(?:in |la |il |di )?(?:mattinata|mattina|pomeriggio|serata|sera))?",
                                  resto) and not re.fullmatch(r"\d{1,2}:\d{2}(?::\d{2}(?:\.\d+)?)?", resto):
        raise D.Errore(f"non ho capito l'ora: «{raw}»")
    resto = re.sub(r"(\d{1,2}:\d{2}):\d{2}(?:\.\d+)?$", r"\1", resto)
    esplicita = _ora_detta(resto)
    default = "15:00" if "pomeriggio" in s2 else "18:00" if re.search(r"\bsera|serata|stasera\b", s2) else "09:00"
    if re.search(r"\bmezzanotte\b", resto):
        h, mi = 0, 0
        if solo_ora or re.match(r"(?:oggi|stasera|stanotte)\b", s2):
            d = d + timedelta(days=1) if (solo_ora or d == oggi) else d
    else:
        h, mi = _ora_del_testo(resto, default, s2)
    q = locale(d, h, mi)
    if _utc(q) <= _utc(adesso):
        if solo_ora:
            # "alle 5" detto alle 14 = le 17; "alle 9" detto alle 10 = domani alle 9
            mattina = re.search(r"mattin|stamattina", s2)
            if 1 <= h <= 7 and not mattina and _utc(locale(d, h + 12, mi)) > _utc(adesso):
                q = locale(d, h + 12, mi)
            else:
                # 23/12 caccia: "alle 3" detto alle 16 è domani alle 15, non una sveglia alle 3 di notte
                q = locale(d + timedelta(days=1), h + 12 if 1 <= h <= 4 and not mattina and not re.search(r"nott|alba|\b0\d", s2) else h, mi)
        elif settimana:
            q = locale(d + timedelta(days=7), h, mi)
    return _con_ripetizione(q, rip_param, f"{q.hour:02d}:{q.minute:02d}", esplicita, adesso)


def _con_ripetizione(q: datetime, rip: str | None, ora_l: str | None, esplicita: bool, adesso: datetime) -> dict:
    q = q.astimezone(D.ROMA)
    if not rip:
        return {"quando": q, "ripeti": None, "ora_locale": None, "giorno": None, "esplicita": bool(esplicita)}
    ora_l = ora_l or f"{q.hour:02d}:{q.minute:02d}"
    giorno = q.weekday() if rip == "settimana" else q.day if rip == "mese" else None
    if _utc(q) <= _utc(adesso):
        q = prossima(rip, ora_l, giorno, adesso)
    return {"quando": q, "ripeti": rip, "ora_locale": ora_l, "giorno": giorno, "esplicita": bool(esplicita)}


def frase_ripeti(ripeti: str | None, ora_locale: str | None, giorno: int | None) -> str | None:
    if not ripeti:
        return None
    ora = f" alle {ora_locale}" if ora_locale else ""
    if ripeti == "giorno":
        return "ogni giorno" + ora
    if ripeti == "lavorativi":
        return "dal lunedì al venerdì" + ora
    if ripeti == "settimana":
        return f"ogni {D.GIORNI_SETTIMANA[int(giorno or 0)]}" + ora
    if ripeti == "mese":
        return f"ogni mese il {int(giorno or 1)}" + ora
    return None


def frase_quando(q: datetime, adesso: datetime | None = None) -> str:
    adesso = (adesso or D.ora()).astimezone(D.ROMA)
    q = q.astimezone(D.ROMA)
    ora = q.strftime("%H:%M")
    g = (q.date() - adesso.date()).days
    if g == 0:
        return f"oggi alle {ora}"
    if g == 1:
        return f"domani alle {ora}"
    if 1 < g < 7:
        return f"{D.GIORNI_SETTIMANA[q.weekday()]} alle {ora}"
    return f"{D.GIORNI_SETTIMANA[q.weekday()]} {q.strftime('%d/%m')} alle {ora}"


# ================================================================== promemoria: strumenti
def _chiave_avviso(q: datetime, testo: str) -> str:
    # come studio_dati.promemoria: lo stesso promemoria detto due volte non si doppia
    return f"prom:{int(q.timestamp())}:{zlib.crc32(testo.encode()) % 10**8}"


def _tabella_promemoria(conn) -> bool:
    try:
        r = conn.execute("SELECT to_regclass('studio_promemoria') IS NOT NULL AS c").fetchone()
        return bool(r and r["c"])
    except Exception:
        conn.rollback()
        return True


def crea_promemoria(conn, did: int, a: dict, adesso: datetime | None = None) -> dict:
    adesso = (adesso or D.ora()).astimezone(D.ROMA)
    testo = D._spazi(str(a.get("testo") or ""))
    if not testo:
        raise D.Errore("cosa ti devo ricordare?")
    testo = testo[:500]
    # 12/12: un solo strumento "promemoria" (era anche dell'assistente). Senza "quando": subito, come prima; senza le
    # tabelle delle notifiche (migrazione 081): solo l'avviso nella pagina (studio_dati.promemoria)
    if not _tabella_promemoria(conn):
        out = D.promemoria(conn, did, {"testo": testo, "quando": a.get("quando")})
        out["notifica"] = "arriva qui nella pagina"
        return out
    if str(a.get("quando") or "").strip() or a.get("ripeti"):
        w = interpreta(a.get("quando") or adesso, a.get("ripeti"), adesso)
    else:
        w = {"quando": adesso.replace(second=0, microsecond=0), "ripeti": None, "ora_locale": None, "giorno": None,
             "esplicita": True}
    q = w["quando"]
    gia = conn.execute("SELECT id FROM studio_promemoria WHERE dealer_id=%s AND stato='attivo' AND testo=%s AND quando=%s "
                       "AND ripeti IS NOT DISTINCT FROM %s", (did, testo, q, w["ripeti"])).fetchone()
    if not gia:                                             # 26/12: lo stesso promemoria ridetto con parole un po' diverse, nello stesso giro
        parole = set(D._parole(testo))
        gia = next((r for r in conn.execute("SELECT id, testo FROM studio_promemoria WHERE dealer_id=%s AND stato='attivo' AND quando=%s AND ripeti IS NOT DISTINCT FROM %s "
                                            "AND creato > now() - interval '10 minutes'", (did, q, w["ripeti"])).fetchall()
                    if parole and (parole <= set(D._parole(r["testo"])) or set(D._parole(r["testo"])) <= parole)), None)
    if gia:
        pid = gia["id"]
    else:
        pid = conn.execute("INSERT INTO studio_promemoria (dealer_id, testo, quando, ripeti, ora_locale, giorno, ora_esplicita) "
                           "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
                           (did, testo, q, w["ripeti"], w["ora_locale"], w["giorno"], w["esplicita"])).fetchone()["id"]
        # anche nella pagina all'ora giusta (come prima), pure se il giro delle notifiche fosse fermo
        conn.execute("INSERT INTO studio_avvisi (dealer_id, tipo, chiave, titolo, testo, dati, quando, urgente) "
                     "VALUES (%s, 'promemoria', %s, 'Promemoria', %s, %s, %s, true) ON CONFLICT (dealer_id, chiave) DO NOTHING",
                     (did, _chiave_avviso(q, testo), testo, D.J({"promemoria_id": pid}), q))
    conn.commit()
    n = conn.execute("SELECT count(*) AS n FROM studio_push WHERE dealer_id=%s AND persona_id IS NULL", (did,)).fetchone()["n"]
    pref = preferenze(conn, did)
    out = {"ok": True, "id": pid, "testo": testo, "quando": D.fmt_ora(q), "quando_frase": frase_quando(q, adesso),
           "ripeti": frase_ripeti(w["ripeti"], w["ora_locale"], w["giorno"])}
    if n and configurate() and pref["tipi"]["promemoria"]:
        out["notifica"] = f"arriva come notifica su {n} telefon{'o' if n == 1 else 'i'}"
    else:
        out["notifica"] = "arriva qui nella pagina; per riceverlo sul telefono attiva le notifiche nella sezione Notifiche"
    if D.in_silenzio(q) and not w["esplicita"]:
        out["attenzione"] = "di notte non mando notifiche: te lo ricordo alle 8"
    return out


def _promemoria_riga(r, adesso: datetime) -> dict:
    q = D.dt(r["quando"])
    return {"id": r["id"], "testo": r["testo"], "quando": D.fmt_ora(q), "quando_iso": q.astimezone(D.ROMA).isoformat(timespec="minutes"),
            "quando_frase": frase_quando(q, adesso), "ripeti": frase_ripeti(r.get("ripeti"), r.get("ora_locale"), r.get("giorno"))}


def elenco_promemoria(conn, did: int, a: dict | None = None, adesso: datetime | None = None) -> dict:
    adesso = (adesso or D.ora()).astimezone(D.ROMA)
    righe = conn.execute("SELECT id, testo, quando, ripeti, ora_locale, giorno FROM studio_promemoria WHERE dealer_id=%s "
                         "AND stato='attivo' ORDER BY quando, id LIMIT 100", (did,)).fetchall()
    return {"promemoria": [_promemoria_riga(r, adesso) for r in righe], "totale": len(righe)}


def sposta_promemoria(conn, did: int, a: dict, adesso: datetime | None = None) -> dict:
    """26/12 (prova dal vivo: «sposta il promemoria» lasciava quello vecchio e ne nascevano due): si cambia l'ora a QUELLO. Detta solo
    l'ora resta il giorno; uno che si ripete continua a ripetersi, alla nuova ora."""
    adesso = (adesso or D.ora()).astimezone(D.ROMA)
    detto = D._spazi(str(a.get("quando") or ""))
    if not detto:
        raise D.Errore("a quando lo sposto?")
    r = _quali(conn, did, a, "sposto")[0]
    r = dict(conn.execute("SELECT * FROM studio_promemoria WHERE id=%s AND dealer_id=%s", (r["id"], did)).fetchone())
    w = interpreta(detto, a.get("ripeti"), adesso)
    q, rip, ora_l, g = w["quando"], w["ripeti"], w["ora_locale"], w["giorno"]
    solo_ora = not re.match(r"\s*(?:tra|fra)\s", detto, re.I) and D._data_a_voce(D.ore_in_cifre(detto), adesso.date())[0] is None
    if not rip and solo_ora:
        h, mi = D._ora_a_voce(D.ore_in_cifre(detto), "09:00", detto)          # «alle 7» di un promemoria del mattino sono le 7, non le 19 di oggi
        h += 12 if 1 <= h <= 6 and not re.search(r"(?i)mattin|nott|alba", detto) else 0
        if r.get("ripeti"):
            rip, ora_l, g = r["ripeti"], f"{h:02d}:{mi:02d}", r.get("giorno")
            q = prossima(rip, ora_l, g, adesso)
        else:
            vecchio = D.dt(r["quando"]).astimezone(D.ROMA)
            spostato = locale(vecchio.date(), h, mi)
            q = spostato if spostato > adesso else q
    conn.execute("UPDATE studio_promemoria SET quando=%s, ripeti=%s, ora_locale=%s, giorno=%s, ora_esplicita=%s, preso_il=NULL WHERE id=%s AND dealer_id=%s",
                 (q, rip, ora_l, g, w["esplicita"], r["id"], did))
    conn.execute("DELETE FROM studio_avvisi WHERE dealer_id=%s AND tipo='promemoria' AND letto_il IS NULL AND dati->>'promemoria_id'=%s", (did, str(r["id"])))
    conn.execute("INSERT INTO studio_avvisi (dealer_id, tipo, chiave, titolo, testo, dati, quando, urgente) VALUES (%s, 'promemoria', %s, 'Promemoria', %s, %s, %s, true) "
                 "ON CONFLICT (dealer_id, chiave) DO NOTHING", (did, _chiave_avviso(q, r["testo"]), r["testo"], D.J({"promemoria_id": r["id"]}), q))
    conn.commit()
    return {"ok": True, "id": r["id"], "testo": r["testo"], "prima": D.fmt_ora(r["quando"]), "quando": D.fmt_ora(q), "quando_frase": frase_quando(q, adesso),
            "ripeti": frase_ripeti(rip, ora_l, g)}


def togli_promemoria(conn, did: int, a: dict, adesso: datetime | None = None) -> dict:
    adesso = (adesso or D.ora()).astimezone(D.ROMA)
    righe = _quali(conn, did, a, "tolgo")
    ids = [r["id"] for r in righe]
    if ids:
        conn.execute("UPDATE studio_promemoria SET stato='tolto', preso_il=NULL WHERE dealer_id=%s AND id = ANY(%s::bigint[])",
                     (did, ids))
        conn.execute("DELETE FROM studio_avvisi WHERE dealer_id=%s AND tipo='promemoria' AND letto_il IS NULL AND quando > %s "
                     "AND dati->>'promemoria_id' = ANY(%s::text[])", (did, adesso, [str(i) for i in ids]))
    conn.commit()
    return {"ok": True, "tolti": [{"id": r["id"], "testo": r["testo"]} for r in righe]}


def _quali(conn, did: int, a: dict, verbo: str) -> list:
    """I promemoria detti: per id, per parole del testo, o tutti (solo per toglierli)."""
    if verbo == "tolgo" and D.vero(a.get("tutti")):
        righe = conn.execute("SELECT id, testo FROM studio_promemoria WHERE dealer_id=%s AND stato='attivo'", (did,)).fetchall()
    elif a.get("id") not in (None, ""):
        i = D.intero_voce(a.get("id"), "promemoria")
        righe = conn.execute("SELECT id, testo FROM studio_promemoria WHERE dealer_id=%s AND stato='attivo' AND id=%s",
                             (did, i)).fetchall()
        if not righe:
            raise D.Errore(f"non trovo il promemoria {i}")
    elif str(a.get("testo") or "").strip():
        parole = [p for p in D._parole(a["testo"]) if len(p) > 2][:6] or D._parole(a["testo"])[:3]
        tutte = conn.execute("SELECT id, testo, quando FROM studio_promemoria WHERE dealer_id=%s AND stato='attivo' ORDER BY quando",
                             (did,)).fetchall()
        righe = [r for r in tutte if all(p in D._senza_accenti(r["testo"].lower()) for p in parole)]
        if not righe:
            raise D.Errore(f"non trovo un promemoria con «{str(a['testo']).strip()[:60]}»")
        if len(righe) > 1:
            nomi = "; ".join(f"{r['id']}: {r['testo'][:40]} ({D.fmt_ora(r['quando'])})" for r in righe[:5])
            raise D.Errore(f"ne ho {len(righe)} così ({nomi}): quale {verbo}?")
    else:
        raise D.Errore(f"quale promemoria {verbo}?")
    return righe


def stato(conn, did: int, a: dict | None = None, adesso: datetime | None = None) -> dict:
    adesso = (adesso or D.ora()).astimezone(D.ROMA)
    disp = dispositivi(conn, did)
    pref = preferenze(conn, did)
    pr = elenco_promemoria(conn, did, {}, adesso)["promemoria"]
    out = {"configurate": configurate(), "chiave_pubblica": chiave_pubblica(), "dispositivi": len(disp),
           "telefoni": disp, "tipi": pref["tipi"], "margine_min": pref["margine_min"],
           "nomi_tipi": TIPI, "tipi_attivi": [TIPI[k] for k, v in pref["tipi"].items() if v],
           "silenzio": SILENZIO_FRASE, "in_silenzio": D.in_silenzio(adesso),
           "promemoria_attivi": len(pr), "prossimo": pr[0] if pr else None}
    if not out["configurate"]:
        out["come_attivarle"] = "le notifiche sul telefono non sono ancora attive sul server: servono le chiavi (assistenza)"
    elif not disp:
        out["come_attivarle"] = ("apri Studio sul telefono, sezione Notifiche, tasto «Attiva notifiche su questo telefono» "
                                 "(su iPhone prima aggiungi Studio alla schermata Home)")
    return out


# ================================================================== il giro (ogni 30 s)
def _processo() -> str:
    return f"{socket.gethostname()[:40]}:{os.getpid()}:{threading.get_ident() % 100000}"


PRENDI_PROMEMORIA_SQL = (
    "UPDATE studio_promemoria SET preso_il=%s, preso_da=%s WHERE id IN ("
    "SELECT id FROM studio_promemoria WHERE stato='attivo' AND quando <= %s AND (preso_il IS NULL OR preso_il < %s) "
    "ORDER BY quando, id LIMIT 100 FOR UPDATE SKIP LOCKED) "
    "RETURNING id, dealer_id, testo, quando, ripeti, ora_locale, giorno, ora_esplicita, tentativi")

PRENDI_AVVISI_SQL = (
    "UPDATE studio_avvisi SET push_il=%s WHERE id IN ("
    "SELECT id FROM studio_avvisi WHERE push_il IS NULL AND letto_il IS NULL AND quando <= %s AND quando > %s "
    "AND tipo = ANY(%s::text[]) AND (tipo <> 'promemoria' OR NOT (dati ? 'promemoria_id')) "
    "ORDER BY quando, id LIMIT 300 FOR UPDATE SKIP LOCKED) "
    "RETURNING id, dealer_id, tipo, chiave, titolo, testo, dati, urgente, quando")

TIPI_AVVISO_PUSH = ("promemoria", "agenda", "lavoro", "affare_de", "affare_it", "contatto", "online", "incarico")


def categoria(av: dict, margine_min: int = 3000) -> str | None:
    """Di che tipo di notifica è un avviso delle automazioni (None = non diventa notifica)."""
    tipo, chiave = av.get("tipo"), str(av.get("chiave") or "")
    dati = av.get("dati") or {}
    if isinstance(dati, str):
        try:
            dati = json.loads(dati)
        except ValueError:
            dati = {}
    if tipo in ("promemoria", "incarico"):               # 25/12: il resoconto di un incarico di Jarvis
        return "promemoria"
    if tipo == "agenda" and chiave.startswith("agenda:"):
        return "agenda"                                  # "appuntamento tra poco" (non il riepilogo della sera prima)
    if tipo == "lavoro" and chiave.startswith("ore:"):
        return "ore"
    if tipo in ("affare_de", "affare_it"):
        g = D.num(dati.get("guadagno") if tipo == "affare_de" else dati.get("guadagno_da"))
        return "affari" if g is not None and g >= margine_min else None
    if tipo == "contatto":
        return "contatti"
    if tipo == "online":                                 # 13/12 studio_stock: "la Golf è online su ..."
        return "online"
    return None


def url_avviso(av: dict, cat: str) -> str:
    q = {"promemoria": "oggi", "agenda": "agenda", "ore": "officina", "contatti": "oggi", "online": "portali"}.get(cat)
    if cat == "affari":
        q = "germania" if av.get("tipo") == "affare_de" else "oggi"
    return f"/studio?vai={q or 'oggi'}&avviso={int(av['id'])}"


def _suona(conn, p: dict, adesso: datetime, http, proc: str, prefs: dict) -> str:
    """Un promemoria preso: notifica (se si può), avviso nella pagina, prossima volta o fatto. Ritorna l'esito."""
    did, pid = p["dealer_id"], p["id"]
    q = D.dt(p["quando"])
    if D.in_silenzio(adesso) and not p.get("ora_esplicita"):
        # notte: aspetta le 8 (non l'aveva fissato lui a quell'ora)
        conn.execute("UPDATE studio_promemoria SET quando=%s, preso_il=NULL, preso_da=NULL WHERE id=%s AND preso_da=%s",
                     (D.fine_silenzio(adesso), pid, proc))
        conn.commit()
        return "rimandato"
    testo, punto = p["testo"], False
    from . import studio_direzione as DIR
    if DIR.PUNTO_RE.match(testo) or testo == DIR.PUNTO:     # 25/12 «ogni mattina alle 7 fammi il punto»: si scrive adesso
        try:
            testo, punto = DIR.testo_punto(conn, did, adesso), True
        except Exception as e:
            conn.rollback()
            log.warning("STUDIO punto della mattina salone=%s: %s", did, type(e).__name__)
    if not punto and _utc(adesso) - _utc(q) > timedelta(minutes=10):
        testo += f" (era per le {q.astimezone(D.ROMA).strftime('%H:%M')})"
    # 23/12 caccia: l'avviso di questo promemoria c'è già con un'altra chiave (visite segnate dall'assistente dei clienti):
    # si usa quello, se no lo stesso promemoria compariva due volte
    av = conn.execute("UPDATE studio_avvisi SET push_il=%s WHERE id=(SELECT id FROM studio_avvisi WHERE dealer_id=%s AND tipo='promemoria' "
                      "AND dati->>'promemoria_id'=%s AND quando=%s ORDER BY id LIMIT 1) RETURNING id", (adesso, did, str(pid), q)).fetchone() \
        or conn.execute("INSERT INTO studio_avvisi (dealer_id, tipo, chiave, titolo, testo, dati, quando, urgente, push_il) "
                      "VALUES (%s, 'promemoria', %s, 'Promemoria', %s, %s, %s, true, %s) "
                      "ON CONFLICT (dealer_id, chiave) DO UPDATE SET push_il=EXCLUDED.push_il RETURNING id",
                      (did, _chiave_avviso(q, p["testo"]), p["testo"], D.J({"promemoria_id": pid}), q, adesso)).fetchone()
    if punto and av:
        conn.execute("UPDATE studio_avvisi SET testo=%s WHERE id=%s", (testo[:1000], av["id"]))
    conn.commit()
    try:                                                   # 20/12 diario «mentre eri fuori»
        from . import studio_diario as DI
        DI.promemoria(conn, did, p["testo"], pid)
    except Exception:
        pass
    res = {"inviate": 0, "transitori": 0, "dispositivi": 0}
    if prefs["tipi"].get("promemoria", True):
        res = manda(conn, did, {"titolo": "Il punto di Jarvis" if punto else "Promemoria", "testo": testo, "tipo": "promemoria", "urgente": True,
                                **({"azioni": ["parla", "dopo"]} if punto else {}),
                                "tag": f"prom-{pid}", "ttl": 6 * 3600,
                                "url": f"/studio?vai=oggi&avviso={int(av['id'])}" if av else "/studio?vai=oggi"},
                    http, adesso)
    if not res["inviate"] and res["transitori"] and int(p.get("tentativi") or 0) + 1 < TENTATIVI_MAX:
        conn.execute("UPDATE studio_promemoria SET preso_il=NULL, preso_da=NULL, tentativi=tentativi+1 WHERE id=%s AND preso_da=%s",
                     (pid, proc))
        conn.commit()
        return "riprova"
    if p.get("ripeti"):
        dopo = prossima(p["ripeti"], p.get("ora_locale") or q.astimezone(D.ROMA).strftime("%H:%M"), p.get("giorno"),
                        max(_utc(adesso), _utc(q)))
        conn.execute("UPDATE studio_promemoria SET quando=%s, preso_il=NULL, preso_da=NULL, tentativi=0, volte=volte+1, "
                     "inviato_il=%s WHERE id=%s AND preso_da=%s", (dopo, adesso, pid, proc))
    else:
        conn.execute("UPDATE studio_promemoria SET stato='fatto', preso_il=NULL, preso_da=NULL, volte=volte+1, inviato_il=%s "
                     "WHERE id=%s AND preso_da=%s", (adesso, pid, proc))
    conn.commit()
    return "inviato" if res["inviate"] else "suonato"


def giro(conn, adesso: datetime | None = None, http=None, processo: str | None = None) -> dict:
    """Un giro: promemoria scaduti (tutti i saloni) e avvisi urgenti nuovi come notifiche.
    Leggero: due UPDATE con indice quando non c'è niente da fare."""
    adesso = (adesso or D.ora()).astimezone(D.ROMA)
    proc = processo or _processo()
    out = {"promemoria": 0, "inviate": 0, "rimandati": 0, "riprova": 0, "avvisi": 0, "errori": 0}
    prefs: dict = {}

    def pref(did):
        if did not in prefs:
            try:
                prefs[did] = preferenze(conn, did)
            except Exception:
                conn.rollback()
                prefs[did] = {"tipi": {k: True for k in TIPI}, "margine_min": 3000}
        return prefs[did]

    au = _utc(adesso)
    righe = conn.execute(PRENDI_PROMEMORIA_SQL, (au, proc, au, au - PRESA_MAX)).fetchall()
    conn.commit()
    for p in righe:
        try:
            e = _suona(conn, dict(p), adesso, http, proc, pref(p["dealer_id"]))
            out["promemoria"] += 1
            out["inviate"] += e == "inviato"
            out["rimandati"] += e == "rimandato"
            out["riprova"] += e == "riprova"
        except Exception as ex:
            conn.rollback()
            out["errori"] += 1
            log.warning("STUDIO promemoria %s: %s", p["id"], str(ex)[:160])
            try:                                       # si riprova al giro dopo (non resta bloccato 5 minuti)
                conn.execute("UPDATE studio_promemoria SET preso_il=NULL, preso_da=NULL, tentativi=tentativi+1 "
                             "WHERE id=%s AND preso_da=%s AND tentativi < %s", (p["id"], proc, TENTATIVI_MAX))
                conn.commit()
            except Exception:
                conn.rollback()
    if D.in_silenzio(adesso):
        return out                                     # di notte gli avvisi delle automazioni non suonano
    avvisi = conn.execute(PRENDI_AVVISI_SQL, (au, au, au - FINESTRA_AVVISI, list(TIPI_AVVISO_PUSH))).fetchall()
    conn.commit()
    per_salone: dict = {}
    for av in avvisi:
        per_salone.setdefault(av["dealer_id"], []).append(dict(av))
    for did, lista in per_salone.items():
        pr = pref(did)
        mandati = 0
        from . import studio_direzione as DIR
        solo_urgenti = DIR.leggi(conn, did)["interrompi"] == "urgenti"
        for av in sorted(lista, key=lambda x: (not x.get("urgente"), str(x.get("quando")))):
            cat = categoria(av, pr["margine_min"])
            if solo_urgenti and cat not in ("agenda", "contatti", "promemoria") and not av.get("urgente"):
                continue                                     # «avvisami solo se rischio di perdere un affare»: resta nella pagina
            if not cat or not pr["tipi"].get(cat, True) or mandati >= PUSH_PER_SALONE_GIRO:
                continue
            try:
                titolo = {"agenda": "Appuntamento tra poco", "ore": "Ore ancora accese", "affari": "Auto con buon margine",
                          "contatti": "Contatto da richiamare", "promemoria": "Promemoria", "online": "Auto online"}[cat]
                testo = (av.get("testo") or av.get("titolo") if cat == "promemoria" else
                         " — ".join(x for x in (av.get("titolo"), av.get("testo")) if x))
                r = manda(conn, did, {"titolo": titolo, "testo": testo, "tipo": cat, "tag": str(av.get("chiave") or "")[:80],
                                      "urgente": cat in ("agenda", "promemoria", "contatti") or bool(av.get("urgente")),
                                      "url": url_avviso(av, cat), "ttl": 3600 if cat in ("agenda", "ore") else 12 * 3600},
                          http, adesso)
                mandati += 1
                out["avvisi"] += 1
                out["inviate"] += r["inviate"]
            except Exception as ex:
                conn.rollback()
                out["errori"] += 1
                log.warning("STUDIO push avviso %s: %s", av["id"], str(ex)[:160])
    return out


# ================================================================== controllo: contatti nuovi da richiamare
def contatti_nuovi(conn, did: int, adesso: datetime) -> int:
    """Richieste arrivate dal sito (visita, prova, finanziamento) ancora da gestire: un avviso urgente per contatto."""
    da = adesso.astimezone(D.ROMA) - timedelta(hours=2)
    if D.in_silenzio(da):       # 23/12: di notte i controlli non girano: alle 8 si guarda da ieri sera (prima chi scriveva
        g = da.date() if da.hour >= D.SILENZIO_DA else da.date() - timedelta(days=1)         # all'una non lo sapeva nessuno)
        da = locale(g, D.SILENZIO_DA, 0) - timedelta(hours=1)
    righe = conn.execute("SELECT id, tipo, nome, auto_titolo FROM gestionale_richieste WHERE dealer_id=%s AND stato='nuova' "
                         "AND creato > %s AND creato <= %s ORDER BY creato",
                         (did, _utc(da), _utc(adesso) + timedelta(minutes=1))).fetchall()
    n = 0
    cosa = {"visita": "vuole venire a vedere", "prova": "vuole provare", "finanziamento": "chiede il finanziamento per"}
    for r in righe:
        auto = r.get("auto_titolo") or "un'auto"
        n += D.avviso(conn, did, "contatto", f"contatto:{r['id']}", f"{r['nome']} {cosa.get(r['tipo'], 'chiede di')} {auto}",
                      "Richiamalo finché è caldo.", dati={"richiesta_id": r["id"]}, urgente=True, quando_=adesso)
    return n


# ================================================================== sottofondo
_avviato: dict = {}


def _ciclo():
    from . import app as A
    time.sleep(20)
    while True:
        t = time.time()
        try:
            with A.connect() as conn:
                giro(conn)
        except Exception as e:
            log.warning("STUDIO notifiche giro: %s", str(e)[:200])
        time.sleep(max(1.0, CICLO_S - (time.time() - t)))


def avvia() -> bool:
    """Il giro ogni 30 s: solo con il database vero, mai nei test, una volta per processo (studio_api.avvia_sottofondo)."""
    if os.environ.get("STUDIO_NOTIFICHE", "1") != "1" or not os.environ.get("DATABASE_URL"):
        return False
    if os.environ.get("PYTEST_CURRENT_TEST") or _avviato.get("thread"):
        return False
    _avviato["thread"] = threading.Thread(target=_ciclo, daemon=True, name="studio-notifiche")
    _avviato["thread"].start()
    return True


# ================================================================== rotte
def _api(fn, chiavi_path=()):
    async def rotta(request):
        from . import studio_api as SA                  # qui, non in cima: studio_api importa i moduli
        return await SA.api(fn, chiavi_path)(request)
    return rotta


def _r_stato(conn, did, a):
    return stato(conn, did, a)


def _r_promemoria_post(conn, did, a):
    return crea_promemoria(conn, did, a)


def _r_promemoria_via(conn, did, a):
    return togli_promemoria(conn, did, {"id": a["id"]})


def _r_prova(conn, did, a):
    if not configurate():
        raise D.Errore("le notifiche non sono ancora attive sul server")
    r = manda(conn, did, {"titolo": "Studio", "testo": "Le notifiche funzionano: ti avviso io quando serve.", "tipo": "prova",
                          "url": "/studio?vai=notifiche", "tag": "prova", "urgente": True, "ttl": 600})
    if not r["dispositivi"]:
        raise D.Errore("nessun telefono iscritto: tocca «Attiva notifiche su questo telefono»")
    return {"ok": r["inviate"] > 0, **r}


async def _rinnova(request):
    from starlette.concurrency import run_in_threadpool
    from . import app as A
    from . import studio_api as SA
    a = SA._valida(await SA._corpo(request))

    def lavoro():
        with A.connect() as conn:
            try:
                return rinnova(conn, a), 200
            except D.Errore as e:
                conn.rollback()
                return {"ok": False, "errore": str(e)}, 400
    out, st = await run_in_threadpool(lavoro)
    return A.jsonify(out, st)


def service_worker(request):
    """Lo stesso file per il titolare (/studio-sw.js, pagine /studio) e per la squadra (/squadra-sw.js, pagina /squadra): due iscrizioni separate."""
    from starlette.responses import FileResponse
    return FileResponse(CARTELLA / "studio_sw.js", media_type="text/javascript",
                        headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/squadra" if request is not None and request.url.path.startswith("/squadra") else "/studio"})


def manifest(request):
    from starlette.responses import FileResponse
    return FileResponse(CARTELLA / "studio.webmanifest", media_type="application/manifest+json",
                        headers={"Cache-Control": "no-cache"})


def _rotte():
    from starlette.routing import Route
    return [
        Route("/studio-sw.js", service_worker), Route("/squadra-sw.js", service_worker),
        Route("/studio.webmanifest", manifest),
        Route("/api/studio/notifiche", _api(_r_stato)),
        Route("/api/studio/notifiche/iscrivi", _api(iscrivi), methods=["POST"]),
        Route("/api/studio/notifiche/disiscrivi", _api(disiscrivi), methods=["POST"]),
        Route("/api/studio/notifiche/rinnova", _rinnova, methods=["POST"]),
        Route("/api/studio/notifiche/impostazioni", _api(salva_preferenze), methods=["POST"]),
        Route("/api/studio/notifiche/prova", _api(_r_prova), methods=["POST"]),
        Route("/api/studio/notifiche/promemoria", _api(lambda conn, did, a: elenco_promemoria(conn, did, a))),
        Route("/api/studio/notifiche/promemoria", _api(_r_promemoria_post), methods=["POST"]),
        Route("/api/studio/notifiche/promemoria/{id:int}", _api(_r_promemoria_via, ("id",)), methods=["DELETE"]),
    ]


# ================================================================== registro del modulo (studio_moduli)
def _g(f):
    return lambda conn, user, a: f(conn, user["id"], a)


_S, _I, _B = "string", "integer", {"type": "boolean"}
STRUMENTI = [
    ("promemoria", "Promemoria per il titolare: arriva come notifica sul telefono all'ora esatta (anche ripetuto). "
                   "quando come lo dice lui: 'alle 17', 'tra 20 minuti', 'domattina', 'domani alle 9', 'lunedì alle 10', "
                   "'ogni lunedì alle 8', 'tutti i giorni alle 7', 'dal lunedì al venerdì alle 8:30', 'ogni mese il 5', "
                   "oppure 'AAAA-MM-GG HH:MM'.",
     {"testo": {"type": _S, "description": "cosa ricordare"},
      "quando": {"type": _S, "description": "quando, a parole o 'AAAA-MM-GG HH:MM' (ora italiana); senza = subito"},
      "ripeti": {"type": "string", "enum": list(RIPETI), "description": "solo se si ripete e non è già detto in quando"}},
     ["testo"], False),
    ("promemoria_elenco", "I promemoria in programma (con id, ora e ripetizione).", {}, [], False),
    ("promemoria_togli", "Toglie un promemoria: id dall'elenco, oppure parole del testo; tutti=true per toglierli tutti.",
     {"id": {"type": _I}, "testo": {"type": _S}, "tutti": _B}, [], False),
    ("promemoria_sposta", "Sposta un promemoria che c'è già a un altro momento («spostalo alle 16», «fammelo domani»): MAI crearne uno nuovo. Id dall'elenco o parole del testo.",
     {"id": {"type": _I}, "testo": {"type": _S}, "quando": {"type": _S, "description": "come l'ha detto: 'alle 16', 'domani alle 9'"}}, ["quando"], False),
    ("notifiche_stato", "Notifiche sul telefono: attive o no, su quanti telefoni, quali tipi, regola della notte, prossimo promemoria.",
     {}, [], False),
]
GESTORI = {
    "promemoria": _g(crea_promemoria),
    "promemoria_elenco": _g(elenco_promemoria),
    "promemoria_togli": _g(togli_promemoria),
    "promemoria_sposta": _g(sposta_promemoria),
    "notifiche_stato": _g(stato),
}
SEZIONE = {"promemoria": "notifiche", "promemoria_elenco": "notifiche", "promemoria_togli": "notifiche", "promemoria_sposta": "notifiche",
           "notifiche_stato": "notifiche"}
REGISTRA = {"promemoria": lambda a, o: f"promemoria «{o.get('testo') or a.get('testo')}» {o.get('quando_frase') or ''}".strip(),
            "promemoria_sposta": lambda a, o: f"promemoria «{o.get('testo') or a.get('testo') or ''}» spostato a {o.get('quando_frase') or o.get('quando') or ''}",
            "promemoria_togli": lambda a, o: "tolto un promemoria" + (f": {a['testo']}" if a.get("testo") else "")}
PROMPT = ("Promemoria e notifiche: per \"ricordami...\" usa promemoria con quando detto come lo dice il titolare "
          "('alle 17', 'tra 20 minuti', 'domattina', 'ogni lunedì alle 9'): arriva come notifica sul telefono all'ora esatta. "
          "Conferma in una frase con quando_frase (e la ripetizione). Dalle 22 alle 8 niente notifiche, tranne i promemoria a cui "
          "il titolare dice lui l'ora. Per vederli, toglierli o spostarli: promemoria_elenco, promemoria_togli, promemoria_sposta. Se chiede delle notifiche "
          "usa notifiche_stato; per attivarle: sezione Notifiche, tasto «Attiva notifiche su questo telefono» (su iPhone "
          "prima Condividi > Aggiungi alla schermata Home).")
ROTTE = _rotte()
CONTROLLI = [("contatti", contatti_nuovi)]
AVVIO = [avvia]
JS = "studio_notifiche.js"
