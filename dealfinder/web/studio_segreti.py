"""Archivio cifrato delle chiavi di Skovo (area "semplice", 13/12): le chiavi dei collegamenti si incollano nella pagina
/gestione → Collegamenti invece che su Render (il servizio web ha raggiunto il limite di 300 variabili).

PRECEDENZA (sempre): variabile d'ambiente di Render se c'è, altrimenti l'archivio. All'avvio del sito e del worker
(e ogni AGGIORNA_S secondi) i valori dell'archivio entrano in os.environ SOLO per i nomi che Render non ha messo: così
tutto il codice che legge os.environ funziona senza cambiare, e una variabile su Render vince sempre.

SICUREZZA (regole nel codice, provate da tests/test_semplice_collegamenti.py):
- solo i nomi in PERMESSI (le chiavi dei collegamenti di Studio e il link dello Store): mai SECRET_KEY, DATABASE_URL,
  le chiavi del deal finder o del login (NON_ARCHIVIABILI). Valori controllati (lunghezza, niente caratteri di controllo).
- cifratura AES-GCM (libreria cryptography, già nel progetto) con una SOTTOCHIAVE DEDICATA ricavata con HKDF-SHA256 da
  SEGRETI_CHIAVE_MADRE se c'è, altrimenti da SECRET_KEY (che firma anche le sessioni: per questo non si usa mai lei
  direttamente, ma una sottochiave con "info" propria). Il nome della chiave è il dato associato (AAD): una riga
  copiata sotto un altro nome non si decifra. "kid" = impronta HMAC della sottochiave: dice se la madre è cambiata.
- MAI un valore in una risposta, nel log, nel registro o in un messaggio d'errore (solo nomi, chi e quando). Unica
  eccezione voluta: genera(..., modo="render") restituisce UNA volta il blocco da incollare su Render (non salvato).
- scrivere (salva, sostituisci, togli, genera, sposta) solo per gli amministratori di Skovo CON CONFERMA RECENTE:
  password ripetuta da meno di CONFERMA_S (15 minuti) -> ricevuta firmata (HMAC con un'altra sottochiave HKDF) legata
  a utente e sessione. Tentativi sbagliati: al massimo TENTATIVI_MAX ogni 15 minuti per utente.
- registro di ogni modifica (studio_segreti_registro): chi, quando, quale chiave, quale azione. Mai il valore.

ROTAZIONE della chiave madre (docs/estensione_chrome_store.md non c'entra: vedi docs/studio_collegamenti_domani.md):
  1. metti su Render SEGRETI_CHIAVE_MADRE_VECCHIA = la madre di adesso (SEGRETI_CHIAVE_MADRE, o SECRET_KEY se non c'era);
  2. metti SEGRETI_CHIAVE_MADRE = un testo nuovo a caso di 48+ caratteri; deploy;
  3. lancia una volta: python -m dealfinder.web.studio_segreti ruota   (ricifra tutte le righe con la madre nuova);
  4. togli SEGRETI_CHIAVE_MADRE_VECCHIA. Cambiare SECRET_KEY senza SEGRETI_CHIAVE_MADRE rende l'archivio illeggibile
     (la pagina lo dice: "chiave madre cambiata") e le chiavi vanno reincollate: per questo conviene la madre dedicata.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import threading
import time

log = logging.getLogger("studio")

CONFERMA_S = 15 * 60                  # la password ripetuta vale 15 minuti
TENTATIVI_MAX = 5                     # password sbagliate ogni 15 minuti, per utente
VALORE_MAX = 12000                    # una chiave PEM sta sotto i 4 KB; 12 KB di margine
AGGIORNA_S = 300                      # ogni quanto il processo rilegge l'archivio (altri processi, worker)
INFO_CIFRA = b"skovo-studio-segreti-aesgcm-v1"
INFO_CONFERMA = b"skovo-studio-segreti-conferma-v1"

# chiavi che NON si mettono mai nell'archivio: la chiave madre e il database (servono per leggerlo), il login e il
# deal finder (stanno su Render da sempre e le usano anche i cron, che l'archivio non lo leggono)
NON_ARCHIVIABILI = frozenset({"SECRET_KEY", "DATABASE_URL", "SEGRETI_CHIAVE_MADRE", "SEGRETI_CHIAVE_MADRE_VECCHIA",
                              "ANTHROPIC_API_KEY", "PUBLIC_URL", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET",
                              "OPENAI_API_KEY", "ELEVENLABS_API_KEY", "ADMIN_PASSWORD", "ADMIN_EMAIL", "PLATE_SALT"})
EXTRA = ("ESTENSIONE_STORE_URL", "GOOGLE_AI_KEY", "STUDIO_GITHUB_TOKEN")
CON_A_CAPO = frozenset({"ENABLEBANKING_PRIVATE_KEY"})        # il file .pem ha più righe


def permessi() -> frozenset:
    from . import studio_collegamenti as K
    nomi = {v["nome"] for c in K.CATALOGO for v in c["variabili"]} | set(EXTRA)
    return frozenset(n for n in nomi if n not in NON_ARCHIVIABILI)


class Errore(Exception):
    """Errore da mostrare all'amministratore (mai con un valore dentro)."""


# ================================================================== chiavi (HKDF)
def _madre(vecchia: bool = False) -> bytes:
    if vecchia:
        v = os.environ.get("SEGRETI_CHIAVE_MADRE_VECCHIA") or ""
        return v.encode() if v else b""
    v = os.environ.get("SEGRETI_CHIAVE_MADRE") or ""
    if v:
        return v.encode()
    from .auth import _secret
    return _secret()


def _hkdf(madre: bytes, info: bytes) -> bytes:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=b"skovo-studio-segreti", info=info).derive(madre)


def chiave_cifra(madre: bytes | None = None) -> bytes:
    return _hkdf(madre if madre is not None else _madre(), INFO_CIFRA)


def kid(chiave: bytes | None = None) -> str:
    return hmac.new(chiave or chiave_cifra(), b"kid", hashlib.sha256).hexdigest()[:12]


def cifra(nome: str, valore: str, chiave: bytes | None = None) -> str:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    k = chiave or chiave_cifra()
    nonce = os.urandom(12)
    return base64.b64encode(nonce + AESGCM(k).encrypt(nonce, valore.encode("utf-8"), nome.encode())).decode()


def decifra(nome: str, blob: str, chiave: bytes | None = None) -> str | None:
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        raw = base64.b64decode(blob)
        return AESGCM(chiave or chiave_cifra()).decrypt(raw[:12], raw[12:], nome.encode()).decode("utf-8")
    except Exception:
        return None


# ================================================================== valori
def nome_valido(nome) -> str:
    n = str(nome or "").strip()
    if n not in permessi():
        raise Errore("Questa chiave non si può salvare qui" + (": va su Render" if n in NON_ARCHIVIABILI else ""))
    return n


def valore_valido(nome: str, valore) -> str:
    if not isinstance(valore, str):
        raise Errore("Incolla la chiave come testo")
    v = valore.strip()
    if nome in CON_A_CAPO:
        v = v.replace("\r\n", "\n")
    if not v:
        raise Errore("La casella è vuota: incolla la chiave")
    if len(v) > VALORE_MAX:
        raise Errore("Troppo lunga: hai incollato qualcosa in più?")
    ammessi = "\n" if nome in CON_A_CAPO else ""
    if any((ord(ch) < 32 and ch not in ammessi) or ord(ch) == 127 for ch in v):
        raise Errore("Ci sono caratteri strani (a capo o tabulazioni): ricopia solo la chiave")
    if nome == "ESTENSIONE_STORE_URL" and not re.fullmatch(r"https://(chromewebstore\.google\.com|chrome\.google\.com/webstore)/[\w./%-]{1,300}", v):
        raise Errore("Il link dello Store deve iniziare con https://chromewebstore.google.com/")
    return v


# ================================================================== precedenza: Render, poi archivio
_DA_ARCHIVIO: dict[str, str] = {}      # nome -> impronta interna del valore messo da qui (per non toccare quelli di Render)
_STATO: dict = {"letto": 0.0, "illeggibili": [], "kid_diverso": False}
_lock = threading.Lock()


def _impronta(v: str) -> str:
    return hmac.new(chiave_cifra(), b"impronta:" + v.encode(), hashlib.sha256).hexdigest()


def fonte(nome: str) -> str | None:
    """"render" (variabile d'ambiente vera), "archivio" (messa da qui) o None."""
    v = os.environ.get(nome)
    if not v:
        return None
    imp = _DA_ARCHIVIO.get(nome)
    return "archivio" if imp and hmac.compare_digest(imp, _impronta(v)) else "render"


def _metti_in_ambiente(nome: str, valore: str) -> bool:
    if fonte(nome) == "render":
        return False                                   # Render vince sempre
    os.environ[nome] = valore
    _DA_ARCHIVIO[nome] = _impronta(valore)
    return True


def _togli_da_ambiente(nome: str) -> None:
    if fonte(nome) == "archivio":
        os.environ.pop(nome, None)
    _DA_ARCHIVIO.pop(nome, None)


def _dopo_cambio() -> None:
    """Memorie dei moduli che dipendono dalle chiavi (si ricalcolano alla prossima lettura)."""
    try:
        from . import studio_notifiche as N
        N._vapid_cache.clear()
    except Exception:
        pass


def righe(conn) -> list[dict]:
    try:
        return [dict(r) for r in conn.execute("SELECT nome, cifrato, kid, salvato_il, salvato_da FROM studio_segreti "
                                              "ORDER BY nome").fetchall()]
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        return []


def applica(conn) -> dict:
    """Mette in os.environ i valori dell'archivio che Render non ha (e toglie quelli cancellati). Mai valori nel log."""
    k = chiave_cifra()
    mio = kid(k)
    messi, illeggibili, visti = 0, [], set()
    ok = permessi()
    for r in righe(conn):
        n = r["nome"]
        if n not in ok:
            continue
        visti.add(n)
        v = decifra(n, r["cifrato"], k)
        if v is None:
            illeggibili.append(n)
            continue
        with _lock:
            messi += 1 if _metti_in_ambiente(n, v) else 0
    with _lock:
        for n in [x for x in list(_DA_ARCHIVIO) if x not in visti]:
            _togli_da_ambiente(n)
    _STATO.update(letto=time.time(), illeggibili=illeggibili,
                  kid_diverso=bool(illeggibili) and any(r["kid"] != mio for r in righe(conn) if r["nome"] in illeggibili))
    _dopo_cambio()
    if illeggibili:
        log.warning("SEGRETI: %d chiavi dell'archivio non si leggono (chiave madre cambiata?): %s", len(illeggibili),
                    ", ".join(sorted(illeggibili)))
    return {"messi": messi, "illeggibili": illeggibili}


def madre_presente() -> bool:
    """15/12: questo processo può aprire l'archivio? No dove su Render non c'è né SEGRETI_CHIAVE_MADRE né SECRET_KEY
    (il worker del tempo reale): lì la chiave madre non si ricava e ogni lettura finiva in un errore nel log."""
    try:
        return bool(_madre())
    except Exception:
        return False


def _senza_madre() -> bool:
    """True (e lo dice UNA volta nel log, mai un valore) se il processo non ha la chiave madre: l'archivio non si legge."""
    if madre_presente():
        return False
    if not _STATO.get("senza_madre_detto"):
        _STATO["senza_madre_detto"] = True
        log.warning("SEGRETI: in questo processo manca la chiave madre (SECRET_KEY o SEGRETI_CHIAVE_MADRE): "
                    "l'archivio dei Collegamenti qui non si legge e non si riprova")
    return True


def applica_dal_database() -> dict | None:
    """All'avvio di sito e worker. Senza database o senza tabella: niente (mai un errore che ferma l'avvio).
    15/12: senza la chiave madre (worker del tempo reale) non si apre nemmeno il database: una riga nel log, una volta."""
    if not os.environ.get("DATABASE_URL"):
        return None
    if _senza_madre():
        return None
    try:
        from ..db import connect
        with connect() as conn:
            return applica(conn)
    except Exception as e:
        log.warning("SEGRETI non letti all'avvio: %s", type(e).__name__)
        return None


def avvia_aggiornamento() -> None:
    """Rilegge l'archivio ogni AGGIORNA_S secondi (worker e più processi web vedono le chiavi nuove senza deploy)."""
    if os.environ.get("PYTEST_CURRENT_TEST") or _STATO.get("thread"):
        return
    if _senza_madre():                    # 15/12: senza chiave madre il giro fallirebbe ogni 5 minuti, per sempre
        return

    def giro():
        while True:
            time.sleep(AGGIORNA_S)
            applica_dal_database()
    _STATO["thread"] = threading.Thread(target=giro, daemon=True, name="segreti")
    _STATO["thread"].start()


# ================================================================== registro
def registra(conn, utente: dict | None, azione: str, nome: str | None = None, nota: str = "") -> None:
    u = utente or {}
    try:
        conn.execute("INSERT INTO studio_segreti_registro (chi, chi_nome, azione, nome, nota) VALUES (%s, %s, %s, %s, %s)",
                     (u.get("id"), str(u.get("name") or u.get("email") or "")[:80] or None, azione[:30],
                      (nome or None) and str(nome)[:80], str(nota or "")[:200] or None))
        conn.commit()
    except Exception as e:
        try:
            conn.rollback()
        except Exception:
            pass
        log.warning("SEGRETI registro non scritto: %s", type(e).__name__)
    log.info("SEGRETI %s %s da %s", azione, nome or "-", u.get("id"))


def registro(conn, n: int = 50) -> list[dict]:
    try:
        out = conn.execute("SELECT quando, chi, chi_nome, azione, nome, nota FROM studio_segreti_registro "
                           "ORDER BY id DESC LIMIT %s", (int(n),)).fetchall()
        return [dict(r) for r in out]
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        return []


# ================================================================== conferma recente (password ripetuta)
_TENTATIVI: dict[int, list] = {}


def _chiave_conferma() -> bytes:
    return _hkdf(_madre(), INFO_CONFERMA)


def ricevuta(uid: int, sid: str | None, adesso: float | None = None) -> str:
    scade = int((adesso or time.time()) + CONFERMA_S)
    msg = f"{int(uid)}:{sid or '-'}:{scade}"
    return f"{scade}.{hmac.new(_chiave_conferma(), msg.encode(), hashlib.sha256).hexdigest()[:40]}"


def ricevuta_valida(r, uid: int, sid: str | None, adesso: float | None = None) -> bool:
    m = re.fullmatch(r"(\d{9,12})\.([0-9a-f]{40})", str(r or ""))
    if not m:
        return False
    scade = int(m.group(1))
    t = adesso or time.time()
    if scade < t or scade > t + CONFERMA_S + 5:
        return False
    giusta = hmac.new(_chiave_conferma(), f"{int(uid)}:{sid or '-'}:{scade}".encode(), hashlib.sha256).hexdigest()[:40]
    return hmac.compare_digest(giusta, m.group(2))


def conferma(conn, utente: dict, password, adesso: float | None = None) -> dict:
    t = adesso or time.time()
    uid = int(utente["id"])
    prove = [x for x in _TENTATIVI.get(uid, []) if t - x < CONFERMA_S]
    _TENTATIVI[uid] = prove
    if len(prove) >= TENTATIVI_MAX:
        raise Errore("Troppi tentativi: riprova tra 15 minuti")
    if not isinstance(password, str) or not password or len(password) > 200:
        raise Errore("Scrivi la tua password di Skovo")
    r = conn.execute("SELECT password_hash FROM dealers WHERE id=%s", (uid,)).fetchone()
    from .auth import verify_password
    if not r or not verify_password(password, r.get("password_hash")):
        _TENTATIVI[uid].append(t)
        registra(conn, utente, "conferma_no")
        raise Errore("Password sbagliata")
    _TENTATIVI.pop(uid, None)
    registra(conn, utente, "conferma_ok")
    return {"ok": True, "conferma": ricevuta(uid, utente.get("sid"), t), "dura_min": CONFERMA_S // 60}


# ================================================================== scritture (solo admin con conferma: le rotte controllano)
def salva(conn, utente: dict, nome, valore) -> dict:
    n = nome_valido(nome)
    v = valore_valido(n, valore)
    if v.lower() in ("finto", "test", "prova"):
        raise Errore("Questa è una chiave di prova: incolla quella vera")
    c = cifra(n, v)
    prima = conn.execute("SELECT 1 AS c FROM studio_segreti WHERE nome=%s", (n,)).fetchone()
    conn.execute("INSERT INTO studio_segreti (nome, cifrato, kid, salvato_il, salvato_da) VALUES (%s, %s, %s, now(), %s) "
                 "ON CONFLICT (nome) DO UPDATE SET cifrato=EXCLUDED.cifrato, kid=EXCLUDED.kid, salvato_il=now(), "
                 "salvato_da=EXCLUDED.salvato_da", (n, c, kid(), utente.get("id")))
    conn.commit()
    with _lock:
        in_uso = _metti_in_ambiente(n, v)
    _dopo_cambio()
    registra(conn, utente, "sostituisci" if prima else "salva", n)
    return {"ok": True, "nome": n, "fonte": fonte(n), "sostituita": bool(prima),
            "nota": "" if in_uso else "Salvata, ma su Render c'è già una variabile con questo nome e vince lei: "
                                      "cancellala da Render se vuoi usare questa."}


def togli(conn, utente: dict, nome) -> dict:
    n = nome_valido(nome)
    r = conn.execute("DELETE FROM studio_segreti WHERE nome=%s RETURNING nome", (n,)).fetchall()
    conn.commit()
    with _lock:
        _togli_da_ambiente(n)
    _dopo_cambio()
    registra(conn, utente, "togli", n, "" if r else "non c'era")
    return {"ok": True, "nome": n, "tolta": bool(r), "fonte": fonte(n)}


def sposta(conn, utente: dict, nome) -> dict:
    """Copia nell'archivio il valore che oggi arriva da Render (senza mai mostrarlo): poi la variabile si cancella da
    Render e si libera un posto. Finché c'è anche su Render vince Render (stesso valore)."""
    n = nome_valido(nome)
    if fonte(n) != "render":
        raise Errore("Su Render questa variabile non c'è: niente da spostare")
    v = valore_valido(n, os.environ.get(n) or "")
    conn.execute("INSERT INTO studio_segreti (nome, cifrato, kid, salvato_il, salvato_da) VALUES (%s, %s, %s, now(), %s) "
                 "ON CONFLICT (nome) DO UPDATE SET cifrato=EXCLUDED.cifrato, kid=EXCLUDED.kid, salvato_il=now(), "
                 "salvato_da=EXCLUDED.salvato_da", (n, cifra(n, v), kid(), utente.get("id")))
    conn.commit()
    registra(conn, utente, "sposta", n)
    return {"ok": True, "nome": n, "fonte": "render",
            "nota": f"Copiata nell'archivio. Ora puoi cancellare {n} da Render (servizio «scovo» → Environment): "
                    "dopo il deploy il sito la legge da qui."}


GENERABILI = {"vapid": ("STUDIO_VAPID_PUBLIC", "STUDIO_VAPID_PRIVATE"), "posta_chiave": ("POSTA_CHIAVE",),
              "unipile_segreto": ("UNIPILE_WEBHOOK_SECRET",)}     # 13/12: segreto del webhook email di Unipile


def _genera_valori(cosa: str) -> dict:
    if cosa == "vapid":
        from .studio_notifiche import genera_chiavi
        pub, priv = genera_chiavi()
        return {"STUDIO_VAPID_PUBLIC": pub, "STUDIO_VAPID_PRIVATE": priv}
    if cosa == "posta_chiave":
        return {"POSTA_CHIAVE": secrets.token_urlsafe(48)}
    if cosa == "unipile_segreto":
        return {"UNIPILE_WEBHOOK_SECRET": secrets.token_urlsafe(32)}
    raise Errore("Si possono generare solo le chiavi delle notifiche, della posta e del webhook email")


def genera(conn, utente: dict, cosa, modo: str = "archivio") -> dict:
    """Crea le chiavi sul server. modo "archivio" (consigliato): salvate cifrate, NON mostrate. modo "render": NON
    salvate, restituite UNA volta come blocco da incollare su Render (Add from .env)."""
    cosa = str(cosa or "")
    nomi = GENERABILI.get(cosa)
    if not nomi:
        raise Errore("Si possono generare solo le chiavi delle notifiche, della posta e del webhook email")
    gia = [n for n in nomi if os.environ.get(n)]
    if gia:
        raise Errore("Ci sono già: non rigenerarle (" + ("ogni telefono dovrebbe riattivare le notifiche"
                     if cosa == "vapid" else "poi va ripremuto «Prova» su Unipile" if cosa == "unipile_segreto"
                     else "Gmail e i social dei saloni andrebbero ricollegati") + "). Per cambiarle "
                     "prima «Scollega».")
    valori = _genera_valori(cosa)
    if modo == "render":
        registra(conn, utente, "genera_render", ",".join(nomi))
        return {"ok": True, "blocco": "".join(f"{k}={v}\n" for k, v in valori.items()), "nomi": list(nomi),
                "una_volta": True}
    for n, v in valori.items():
        conn.execute("INSERT INTO studio_segreti (nome, cifrato, kid, salvato_il, salvato_da) VALUES (%s, %s, %s, now(), %s) "
                     "ON CONFLICT (nome) DO UPDATE SET cifrato=EXCLUDED.cifrato, kid=EXCLUDED.kid, salvato_il=now(), "
                     "salvato_da=EXCLUDED.salvato_da", (n, cifra(n, v), kid(), utente.get("id")))
    conn.commit()
    with _lock:
        for n, v in valori.items():
            _metti_in_ambiente(n, v)
    _dopo_cambio()
    registra(conn, utente, "genera", ",".join(nomi))
    out = {"ok": True, "salvate": list(nomi)}
    if cosa == "vapid":
        out["pubblica"] = valori["STUDIO_VAPID_PUBLIC"]          # la pubblica non è segreta (va nei telefoni)
    return out


# ================================================================== lettura per la pagina (solo nomi e date)
def elenco(conn) -> dict:
    archivio = {r["nome"]: r for r in righe(conn)}
    mio = kid()
    voci = []
    for n in sorted(permessi()):
        r = archivio.get(n)
        voci.append({"nome": n, "fonte": fonte(n), "in_archivio": bool(r),
                     "salvato_il": str(r["salvato_il"])[:16] if r else None,
                     "leggibile": (r["kid"] == mio and decifra(n, r["cifrato"]) is not None) if r else None})
    return {"voci": voci, "registro": registro(conn), "conferma_min": CONFERMA_S // 60,
            "madre": "dedicata" if os.environ.get("SEGRETI_CHIAVE_MADRE") else "SECRET_KEY (sottochiave HKDF)",
            "illeggibili": [v["nome"] for v in voci if v["leggibile"] is False]}


# ================================================================== rotazione della chiave madre
def ruota(conn, utente: dict | None = None) -> dict:
    vecchia = _madre(vecchia=True)
    if not vecchia:
        raise Errore("Manca SEGRETI_CHIAVE_MADRE_VECCHIA")
    kv, kn = chiave_cifra(vecchia), chiave_cifra()
    fatte, saltate = 0, []
    for r in righe(conn):
        v = decifra(r["nome"], r["cifrato"], kv)
        if v is None:
            if decifra(r["nome"], r["cifrato"], kn) is None:
                saltate.append(r["nome"])
            continue
        conn.execute("UPDATE studio_segreti SET cifrato=%s, kid=%s WHERE nome=%s", (cifra(r["nome"], v, kn), kid(kn), r["nome"]))
        fatte += 1
    conn.commit()
    registra(conn, utente or {"id": None, "name": "script"}, "ruota", None, f"{fatte} ricifrate")
    return {"ricifrate": fatte, "illeggibili": saltate}


if __name__ == "__main__":                     # python -m dealfinder.web.studio_segreti ruota
    import sys
    if sys.argv[1:] == ["ruota"]:
        from ..db import connect
        with connect() as c:
            print(json.dumps(ruota(c)))
    else:
        print("uso: python -m dealfinder.web.studio_segreti ruota")
