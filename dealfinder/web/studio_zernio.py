"""Zernio (14/12): pubblicare su Instagram, Facebook, TikTok e YouTube e leggere/rispondere ai messaggi di Instagram e
Facebook con le app GIÀ APPROVATE di Zernio, senza aspettare la revisione delle nostre app (titolare: «ci serve
subito per il primo cliente»).

Configurazione (una volta, per Skovo): ZERNIO_API_KEY in Collegamenti. Il segreto del webhook lo ricaviamo noi dal
segreto del sito (Zernio non lo genera: lo scegliamo noi e lo registriamo con il webhook).

Per il salone:
  - Studio -> Social -> «Collega»: se la nostra app della piattaforma non c'è (META_APP_ID, TIKTOK_CLIENT_KEY, ...)
    si apre la pagina di Zernio (GET /v1/connect/{rete}?profileId=...&redirect_url=...). Un profilo Zernio per salone
    (externalId "skovo-<id>"). Meta = Instagram e poi Facebook di fila (due consensi, un tocco). Al ritorno si rileggono
    gli account del profilo (GET /v1/accounts?profileId=): pubblicazione in studio_social_account (token {"zernio": id})
    e messaggi in Connect (Instagram, Facebook, TikTok: lettura + risposta).
  - Pubblicare: il worker di studio_social, per gli account Zernio, crea un post per rete (POST /v1/posts, video dal
    nostro link firmato, Idempotency-Key per post e rete: un riavvio non pubblica due volte) e ne segue l'esito
    (GET /v1/posts/{id}) finché la rete dice published o failed. Il sì, gli orari e la notte restano quelli di Skovo.
  - Messaggi: webhook firmato (X-Zernio-Signature = HMAC-SHA256 esadecimale del corpo) message.received -> Inbox
    Connect (contatto = id della conversazione Zernio); risposte con POST /v1/inbox/conversations/{id}/messages.
    account.connected / account.disconnected tengono allineati gli account.
Chiavi, token e id dei clienti mai nei log.
"""
from __future__ import annotations

import hashlib
import re
import hmac
import json
import logging
import os
import secrets
import urllib.error
import urllib.parse
import urllib.request

from . import studio_dati as D

log = logging.getLogger("studio")

API = "https://zernio.com/api/v1"
RETI = ("instagram", "facebook", "tiktok", "youtube")
FORNITORE_RETI = {"meta": ("instagram", "facebook"), "tiktok": ("tiktok",), "google": ("youtube",)}
MESSAGGI = {"instagram", "facebook", "tiktok"}          # reti con i messaggi privati (TikTok: se Zernio li consegna)
EVENTI = ["message.received", "comment.received", "account.connected", "account.disconnected", "post.published", "post.failed",
          "post.partial"]
PERCORSO_WEBHOOK = "/api/studio/zernio/webhook"
CORPO_MAX = 512 * 1024
NOMI_RETI = {"instagram": "Instagram", "facebook": "Facebook", "tiktok": "TikTok", "youtube": "YouTube"}


class LimitePiano(D.Errore):
    """15/12: Zernio risponde 402 quando il piano non permette di collegare altri profili."""


# 15/12: in produzione il web mostra solo i WARNING. Ogni evento che NON porta a una risposta lascia UNA riga con prefisso
# fisso («ZERNIO scartato:» qui, «BOT non risponde:» nell'assistente) e il motivo in parole. Mai testi, nomi o id.
_PULITO_RE = re.compile(r"[^a-z0-9._]")


def _pulito(v, limite: int = 40) -> str:
    return _PULITO_RE.sub("", str(v or "").strip().lower())[:limite] or "?"


def _scartato(did, rete, evento: str, motivo: str) -> None:
    log.warning("ZERNIO scartato: salone=%s canale=%s evento=%s motivo=%s", did if did else "?", _pulito(rete), _pulito(evento), motivo)


def _http(metodo: str, url: str, headers: dict | None = None, dati: bytes | None = None, timeout: int = 30):
    req = urllib.request.Request(url, data=dati, method=metodo, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers or {})
    except (urllib.error.URLError, OSError, ValueError):
        return 0, b"", {}


HTTP = _http                                            # i test lo sostituiscono


def chiave() -> str:
    return (os.environ.get("ZERNIO_API_KEY") or "").strip()


def disponibile() -> bool:
    return bool(chiave())


def _j(b) -> dict:
    try:
        x = json.loads(b or b"{}")
        return x if isinstance(x, dict) else {"data": x}
    except ValueError:
        return {}


def _api(metodo: str, percorso: str, q: dict | None = None, corpo: dict | None = None, idem: str | None = None, http=None):
    if not chiave():
        return 0, {}
    h = {"Authorization": f"Bearer {chiave()}", "Accept": "application/json"}
    dati = None
    if corpo is not None:
        dati = json.dumps(corpo).encode()
        h["Content-Type"] = "application/json"
    if idem:
        h["Idempotency-Key"] = idem[:200]
    st, b, _h = (http or HTTP)(metodo, API + percorso + ("?" + urllib.parse.urlencode(q) if q else ""), h, dati)
    return st, _j(b)


def segreto() -> str:
    from .auth import _secret
    return hmac.new(_secret(), b"skovo-zernio-webhook-v1", hashlib.sha256).hexdigest()


def firma_valida(intestazione: str, corpo: bytes) -> bool:
    v = str(intestazione or "").strip().lower()
    if not v or len(v) != 64:
        return False
    try:
        atteso = hmac.new(segreto().encode(), corpo or b"", hashlib.sha256).hexdigest()
    except Exception:
        return False
    return hmac.compare_digest(atteso, v)


def _base() -> str:
    from .studio_social import _base_url
    return _base_url()


def url_webhook() -> str:
    return _base() + PERCORSO_WEBHOOK


# ------------------------------------------------------------------ webhook verso Skovo (una volta, per tutti i saloni)
_WH = {"pronto": 0.0}


def assicura_webhook(forza: bool = False) -> dict:
    """Il webhook di Skovo su Zernio con il NOSTRO segreto (Zernio non lo rimanda indietro: si riscrive sempre il nostro,
    al massimo una volta l'ora)."""
    import time
    if not forza and time.time() - _WH["pronto"] < 3600:
        return {"ok": True, "gia": True}
    st, j = _api("GET", "/webhooks/settings")
    if st in (401, 403):
        return {"ok": False, "stato": st, "chiave": True}
    if st != 200:
        return {"ok": False, "stato": st}
    lista = j.get("webhooks") if isinstance(j.get("webhooks"), list) else []
    nostro = [w for w in lista if isinstance(w, dict) and str(w.get("url") or "").rstrip("/") == url_webhook()]
    corpo = {"name": "skovo", "url": url_webhook(), "secret": segreto(), "events": EVENTI, "isActive": True}
    if nostro and (nostro[0].get("_id") or nostro[0].get("webhookId")):
        # 15/12: la lista degli eventi si riscrive SEMPRE (un webhook registrato prima con meno eventi, o spento da Zernio
        # dopo troppi errori, torna completo e attivo). Zernio vuole «webhookId»; «_id» resta per le versioni di prima.
        wid = nostro[0].get("_id") or nostro[0].get("webhookId")
        prima = nostro[0].get("events") if isinstance(nostro[0].get("events"), list) else []
        mancano = [e for e in EVENTI if e not in prima]
        if mancano or nostro[0].get("isActive") is False:
            log.warning("ZERNIO webhook: registrazione di prima incompleta (mancavano=%s attivo=%s), si aggiorna",
                        ",".join(mancano) or "-", nostro[0].get("isActive") is not False)
        st, j = _api("PUT", "/webhooks/settings", corpo={**corpo, "webhookId": wid, "_id": wid})
    else:
        st, j = _api("POST", "/webhooks/settings", corpo=corpo)
    if st in (200, 201):
        _WH["pronto"] = time.time()
        log.info("ZERNIO webhook pronto")
        return {"ok": True, "creato": True}
    log.warning("ZERNIO webhook non creato (%s)", st)
    return {"ok": False, "stato": st}


def _webhook_fresco() -> None:
    """15/12: la registrazione si riscriveva solo al «Collega» di un salone: dopo un deploy che aggiunge un evento (i
    commenti) restava quella di prima finché nessuno collegava. Ora anche alla prima consegna dopo un riavvio, poi al
    massimo un tentativo l'ora, fuori dalla risposta a Zernio."""
    import time
    if time.time() - max(_WH["pronto"], _WH.get("provato", 0.0)) < 3600:
        return
    _WH["provato"] = time.time()
    try:
        assicura_webhook(forza=True)
    except Exception as e:
        log.warning("ZERNIO webhook non controllato (%s)", type(e).__name__)


def prova(http=None) -> dict:
    """Per Collegamenti: la chiave funziona? Il webhook c'è? Solo letture (il webhook si registra da sé al primo
    «Collega» di un salone, vedi link)."""
    if not disponibile():
        return {"ok": False, "frase": "Manca la chiave di Zernio (ZERNIO_API_KEY)."}
    st, _j2 = _api("GET", "/profiles", http=http)
    if st in (401, 403):
        return {"ok": False, "frase": "Zernio non accetta la chiave: ricopiala dal pannello (API Keys)."}
    if st != 200:
        return {"ok": False, "frase": f"Zernio non risponde ({st}): riprova tra poco."}
    st2, j = _api("GET", "/webhooks/settings", http=http)
    ci = st2 == 200 and any(isinstance(w, dict) and w.get("url") == url_webhook() for w in (j.get("webhooks") or []))
    return {"ok": True, "frase": "Zernio collegato" + (": webhook dei messaggi e dei post pronto." if ci
                                                       else ". Il webhook dei messaggi si crea da sé al primo «Collega» di un salone.")}


# ------------------------------------------------------------------ profilo del salone e collegamento
def profilo(conn, did: int) -> str:
    """Il profilo Zernio del salone (creato la prima volta)."""
    r = conn.execute("SELECT profile_id FROM studio_zernio WHERE dealer_id=%s", (did,)).fetchone()
    if r:
        return r["profile_id"]
    nome = (conn.execute("SELECT name FROM dealers WHERE id=%s", (did,)).fetchone() or {}).get("name") or f"Salone {did}"
    st, j = _api("POST", "/profiles", corpo={"name": str(nome)[:80], "externalId": f"skovo-{int(did)}",
                                              "timezone": "Europe/Rome"}, idem=f"skovo-profilo-{int(did)}")
    p = (j.get("profile") or j) if isinstance(j, dict) else {}
    pid = str(p.get("_id") or p.get("id") or "")
    if st not in (200, 201) or not pid:
        log.warning("ZERNIO profilo non creato salone=%s (%s)", did, st)
        raise D.Errore("Zernio non risponde in questo momento: riprova tra poco")
    conn.execute("INSERT INTO studio_zernio (dealer_id, profile_id) VALUES (%s, %s) ON CONFLICT (dealer_id) DO UPDATE "
                 "SET profile_id=EXCLUDED.profile_id", (did, pid))
    conn.commit()
    return pid


def _salone_di(conn, pid: str) -> int | None:
    r = conn.execute("SELECT dealer_id FROM studio_zernio WHERE profile_id=%s", (str(pid or ""),)).fetchone()
    return int(r["dealer_id"]) if r else None


def link(conn, did: int, fornitore: str, nonce: str | None = None) -> tuple[str, str]:
    """-> (URL della pagina di collegamento di Zernio per la prima rete da collegare del fornitore, nonce)."""
    reti = FORNITORE_RETI.get(fornitore)
    if not reti:
        raise D.Errore("piattaforma sconosciuta")
    if not disponibile():
        raise D.Errore("il collegamento non è ancora attivo: manca Zernio in Collegamenti")
    pid = profilo(conn, did)
    assicura_webhook()
    nonce = nonce or secrets.token_urlsafe(32)
    conn.execute("DELETE FROM studio_social_oauth WHERE creato < now() - interval '1 day'")
    conn.execute("INSERT INTO studio_social_oauth (nonce, dealer_id, fornitore) VALUES (%s,%s,'zernio') "
                 "ON CONFLICT (nonce) DO NOTHING", (nonce, did))
    conn.commit()
    gia = {r["rete"] for r in conn.execute("SELECT rete FROM studio_social_account WHERE dealer_id=%s AND stato='attivo'",
                                           (did,)).fetchall()}
    rete = next((r for r in reti if r not in gia), reti[0])
    ritorno = f"{_base()}/api/studio/social/zernio/ritorno?" + urllib.parse.urlencode({"n": nonce, "f": fornitore})
    st, j = _api("GET", f"/connect/{rete}", q={"profileId": pid, "redirect_url": ritorno})
    url = str(j.get("authUrl") or "")
    if st != 200 or not url.startswith("https://"):
        log.warning("ZERNIO link salone=%s rete=%s (%s)", did, rete, st)
        if st == 402:
            raise LimitePiano(f"con il piano attuale di Zernio non si possono collegare altri profili: per {NOMI_RETI.get(rete, rete)} "
                              "va aumentato il piano dal pannello di Zernio")
        raise D.Errore("Zernio non ha preparato il collegamento: riprova tra poco")
    return url, nonce


def sincronizza(conn, did: int, solo: list | None = None) -> list[str]:
    """Rilegge gli account del profilo e li registra (pubblicazione + messaggi). -> reti collegate. Con «solo» registra
    soltanto gli account con quegli id (15/12: evento di un account del profilo che non avevamo ancora)."""
    from . import studio_connect as C
    from . import studio_social as S
    pid = profilo(conn, did)
    st, j = _api("GET", "/accounts", q={"profileId": pid})
    if st != 200:
        raise D.Errore("Zernio non ha restituito gli account collegati: riprova")
    fatti = []
    for a in (j.get("accounts") or []):
        rete, aid = str(a.get("platform") or ""), str(a.get("_id") or a.get("id") or "")
        prof = a.get("profileId") or pid
        prof = str((prof.get("_id") or prof.get("id") or "") if isinstance(prof, dict) else prof)   # 14/12: può arrivare espanso
        if rete not in RETI or not aid or prof != pid or a.get("isActive") is False:
            continue
        if solo is not None and aid not in solo:
            continue
        nome = str(a.get("username") or a.get("displayName") or rete)[:80]
        nome = ("@" + nome.lstrip("@")) if rete in ("instagram", "tiktok") else nome
        S._salva_account(conn, did, rete, aid, nome, {"zernio": aid})
        if rete in MESSAGGI:
            C.collega(conn, did, rete, aid, nome, ["lettura", "risposta"], {"zernio": aid})
        fatti.append(rete)
    conn.commit()
    log.warning("ZERNIO account sincronizzati salone=%s reti=%s", did, ",".join(sorted(fatti)) or "nessuna")
    return fatti


def ritorno(conn, nonce: str, fornitore: str, errore: str | None = None,
            collegato: dict | None = None) -> tuple[str, str | None, str | None]:
    """Il salone torna da Zernio. -> (esito, prossimo URL da aprire, nonce nuovo). Meta: dopo Instagram si apre subito
    Facebook (nuovo nonce, nuovo cookie). 15/12: se il passo dopo non si può aprire (402: il piano di Zernio non permette
    altri profili) quello che è collegato RESTA collegato e l'esito è «ok», con un avviso chiaro per la rete che manca:
    prima il titolare vedeva «Collegamento non riuscito» con Instagram già collegato."""
    r = conn.execute("UPDATE studio_social_oauth SET usato_il=now() WHERE nonce=%s AND fornitore='zernio' AND usato_il IS NULL "
                     "AND creato > now() - interval '30 minutes' RETURNING dealer_id", (nonce,)).fetchone()
    conn.commit()
    if not r:
        log.info("ZERNIO ritorno: nonce sconosciuto, già usato o scaduto")
        return "errore", None, None
    did = int(r["dealer_id"])
    if errore:
        return "annullato", None, None
    try:
        fatte = set(sincronizza(conn, did))
    except D.Errore:
        conn.rollback()                 # la lista non è arrivata: resta quello che dice il ritorno (sotto), se è del profilo
        log.warning("ZERNIO ritorno salone=%s: lista degli account non letta", did)
        fatte = set()
    c = collegato or {}
    rete, aid = str(c.get("connected") or ""), str(c.get("accountId") or "")
    if rete in FORNITORE_RETI.get(fornitore, ()) and aid and rete not in fatte and str(c.get("profileId") or "") == profilo(conn, did):
        # 14/12: Zernio dice «collegato» nel ritorno ma la lista account non lo mostra ancora: lo registriamo da qui
        from . import studio_connect as C
        from . import studio_social as S
        nome = str(c.get("username") or rete)[:80]
        nome = ("@" + nome.lstrip("@")) if rete in ("instagram", "tiktok") else nome
        S._salva_account(conn, did, rete, aid, nome, {"zernio": aid})
        if rete in MESSAGGI:
            C.collega(conn, did, rete, aid, nome, ["lettura", "risposta"], {"zernio": aid})
        conn.commit()
        log.warning("ZERNIO ritorno salone=%s: %s registrato dal ritorno", did, rete)
        fatte.add(rete)
    if not fatte:
        log.warning("ZERNIO ritorno salone=%s: nessun account attivo dopo il collegamento", did)
        return "errore", None, None
    manca = [x for x in FORNITORE_RETI.get(fornitore, ()) if x not in fatte]
    if manca:
        try:
            url, n = link(conn, did, fornitore, nonce=secrets.token_urlsafe(32))
            return "continua", url, n
        except D.Errore as e:
            # Quello che è collegato è già salvato (commit in sincronizza): qui non si annulla niente.
            conn.rollback()
            log.warning("ZERNIO ritorno salone=%s: collegati=%s non_collegati=%s (%s)", did, ",".join(sorted(fatte)),
                        ",".join(manca), "piano di Zernio" if isinstance(e, LimitePiano) else "collegamento non preparato")
            _avviso_collegamento(conn, did, fatte, manca, e)
            return "ok", None, None
    log.warning("ZERNIO ritorno salone=%s: collegati=%s", did, ",".join(sorted(fatte)))
    _avviso_collegamento(conn, did, fatte, [], None)
    return "ok", None, None


def _avviso_collegamento(conn, did: int, fatte: set, manca: list, errore: Exception | None) -> None:
    """15/12: quello che il titolare deve sapere dopo il collegamento e che la pagina («Profilo collegato») non dice: la
    rete rimasta fuori e perché; l'assistente clienti spento (non lo accendiamo noi: lo decide lui)."""
    try:
        from . import studio_bot as BOT
        nomi = lambda reti: " e ".join(NOMI_RETI.get(x, x) for x in reti)
        pezzi = []
        if manca:
            perche = ("il piano attuale di Zernio non permette altri profili: va aumentato dal pannello di Zernio, poi «Collega» di nuovo"
                      if isinstance(errore, LimitePiano) else "Zernio non ha aperto il collegamento: riprova «Collega» tra poco")
            pezzi.append(f"{nomi(manca)} non si è collegato: {perche}.")
        if (set(fatte) & MESSAGGI) and not BOT.stato(conn, did)["attivo"]:
            pezzi.append("L'assistente clienti è spento: a messaggi e commenti rispondi tu. Per farlo rispondere da solo "
                         "accendilo dalla scheda Assistente (primo interruttore).")
        if not pezzi:
            return
        fatte_o = [x for x in RETI if x in fatte]
        titolo = f"{nomi(fatte_o)} collegato" + (f", {nomi(manca)} no" if manca else "")
        D.avviso(conn, did, "social", f"zernio_collega:{did}:{'-'.join(manca) or 'ok'}:{D.ora().strftime('%Y%m%d%H')}", titolo,
                 f"{nomi(fatte_o)}: posso pubblicare" + (" e leggere i messaggi. " if set(fatte) & MESSAGGI else ". ") + " ".join(pezzi),
                 {"link": "/studio#social"}, urgente=bool(manca))
        conn.commit()
    except Exception as e:                           # l'avviso non deve mai far fallire il collegamento
        conn.rollback()
        log.warning("ZERNIO ritorno salone=%s: avviso non scritto (%s)", did, type(e).__name__)


def scollega(conn, did: int, reti: list) -> None:
    from . import studio_connect as C
    from . import studio_social as S
    for rete in reti:
        acc = S.account(conn, did, rete)
        tok = (S._cifra().togli(acc.get("token")) or {}) if acc else {}
        if tok.get("zernio"):
            _api("DELETE", f"/accounts/{urllib.parse.quote(str(tok['zernio']))}")
            for x in conn.execute("SELECT id FROM studio_connect_account WHERE dealer_id=%s AND canale=%s AND remoto=%s AND attivo",
                                  (did, rete, str(tok["zernio"]))).fetchall():
                C.scollega(conn, did, x["id"])


def e_zernio(tok: dict | None) -> bool:
    return bool(isinstance(tok, dict) and tok.get("zernio"))


# ------------------------------------------------------------------ pubblicazione (dal worker di studio_social)
def _dati_rete(rete: str, p: dict) -> dict:
    if rete == "instagram":
        return {"shareToFeed": True}
    if rete == "facebook":
        return {"contentType": "reel"}
    if rete == "tiktok":
        return {"privacyLevel": "PUBLIC_TO_EVERYONE", "allowComment": True, "allowDuet": False, "allowStitch": False,
                "contentPreviewConfirmed": True, "expressConsentGiven": True}
    prima = (str(p.get("didascalia") or "").splitlines() or [""])[0]
    titolo = (str(p.get("titolo") or prima or "Video")[:88].strip() + " #Shorts")[:100]
    return {"title": titolo, "visibility": "public", "madeForKids": False, "categoryId": "2"}


def pubblica(conn, acc: dict, rete: str, p: dict, video: dict) -> dict:
    """Crea il post su Zernio per UNA rete. -> come gli altri pubblicatori; in_lavorazione finché Zernio non ha l'esito."""
    tok = (_cifra().togli(acc.get("token")) or {})
    aid = str(tok.get("zernio") or "")
    corpo = {"content": str(p.get("didascalia") or "")[:2200],
             "mediaItems": [{"type": "video", "url": video["url"]}],
             "platforms": [{"platform": rete, "accountId": aid, "platformSpecificData": _dati_rete(rete, p)}],
             "publishNow": True, "externalId": f"skovo-{p['id']}-{rete}"}
    st, j = _api("POST", "/posts", corpo=corpo, idem=f"skovo-post-{p['id']}-{rete}")
    post = (j.get("post") or j) if isinstance(j, dict) else {}
    zid = str(post.get("_id") or post.get("id") or "")
    if st not in (200, 201, 202) or not zid:
        msg = str(j.get("error") or j.get("message") or "")[:140] if isinstance(j, dict) else ""
        raise D.Errore(f"Zernio non ha accettato il post per {rete}" + (f": {msg}" if msg else ""))
    # Prima rendi persistente l'identificativo, poi il worker controlla senza rifare il POST.
    return {"id": None, "zernio_post": zid, "in_lavorazione": True}


def esito(zid: str, rete: str) -> dict | None:
    """Stato del post su Zernio per quella rete: dict finale, in_lavorazione o eccezione se fallito."""
    st, j = _api("GET", f"/posts/{urllib.parse.quote(zid)}")
    post = (j.get("post") or j) if st == 200 and isinstance(j, dict) else {}
    pt = next((x for x in (post.get("platforms") or []) if isinstance(x, dict) and x.get("platform") == rete), {})
    s = str(pt.get("status") or "").strip().lower()
    if s == "published":
        return {"id": pt.get("platformPostId"), "url": pt.get("platformPostUrl"), "zernio_post": zid}
    if s in ("failed", "cancelled", "canceled", "error"):
        raise D.Errore(f"non pubblicato: {str(pt.get('errorMessage') or s)[:160]}")
    return {"id": None, "zernio_post": zid, "in_lavorazione": True}


def _cifra():
    from .studio_social import _cifra as c
    return c()


# ------------------------------------------------------------------ messaggi (adattatore di Connect)
def consegna(conn, did: int, chat: dict, testo: str, credenziali: dict) -> tuple[bool, str | None, str]:
    nome = {"instagram": "Instagram", "facebook": "Messenger", "tiktok": "TikTok"}.get(chat["canale"], chat["canale"])
    aid, conv = str(credenziali.get("zernio") or ""), str(chat.get("contatto") or "")
    from .studio_connect import RIFIUTATA, rifiuto_certo
    if not aid or not conv or not disponibile():
        return False, RIFIUTATA, f"{nome} va ricollegato da Social."
    st, j = _api("POST", f"/inbox/conversations/{urllib.parse.quote(conv)}/messages",
                 corpo={"accountId": aid, "message": testo}, idem=_idem_messaggio(conn, did, chat, testo))
    d = (j.get("data") or j) if isinstance(j, dict) else {}
    if st in (200, 201):
        log.info("ZERNIO risposta inviata salone=%s canale=%s", did, chat["canale"])
        return True, str(d.get("messageId") or "inviata")[:255], f"Risposta mandata su {nome}."
    log.warning("ZERNIO risposta non partita salone=%s canale=%s (%s)", did, chat["canale"], st)
    if st == 409:
        return False, RIFIUTATA, f"{nome} va ricollegato da Social."
    if st in (400, 403) and "window" in json.dumps(j).lower():
        return False, RIFIUTATA, f"Su {nome} si può rispondere solo entro 24 ore dall'ultimo messaggio del cliente: scrivigli dall'app."
    if rifiuto_certo(st):
        return False, RIFIUTATA, f"{nome} ha rifiutato il messaggio ({st}): non è partito."
    return False, None, f"{nome} non ha confermato l'invio: controlla dall'app prima di riscrivere."


def _idem_messaggio(conn, did: int, chat: dict, testo: str) -> str:
    """Una chiave per OGNI messaggio approvato. Prima era fatta con il testo: «rimandaglielo» (o la stessa frase giorni dopo)
    aveva la stessa chiave, Zernio ridava la risposta di prima senza mandare niente e noi dicevamo «mandata». La chiave si
    riusa solo per ritentare un invio rimasto senza conferma: se era arrivato, non arriva due volte."""
    uid = chat.get("uscita")
    if not uid:
        return f"skovo-msg-{chat['id']}-{hashlib.sha256(testo.encode()).hexdigest()[:16]}"
    for r in conn.execute("SELECT id, stato FROM studio_connect_uscite WHERE dealer_id=%s AND chat_id=%s AND testo=%s AND id<%s "
                          "AND stato IN ('inviata','incerta') AND aggiornato > now() - interval '24 hours' ORDER BY id DESC LIMIT 10",
                          (did, chat["id"], testo, uid)).fetchall():
        if r["stato"] != "incerta":
            break
        uid = r["id"]
    return f"skovo-msg-{chat['id']}-u{uid}"


# ------------------------------------------------------------------ webhook
def elabora(conn, ev: dict) -> dict:
    """Una consegna firmata di Zernio -> Connect / account. Mai id o testi nei log."""
    tipo = str(ev.get("event") or "")
    if ev.get("test") or tipo == "webhook.test":
        return {"ok": True, "prova": True}
    if tipo == "message.received":
        return _messaggio(conn, ev)
    if tipo == "comment.received":
        return commento(conn, ev)
    if tipo in ("account.connected", "account.disconnected"):
        a = ev.get("account") if isinstance(ev.get("account"), dict) else {}
        did = _salone_di(conn, _id_profilo(a.get("profileId")))
        if not did:
            _scartato(None, a.get("platform"), tipo, "profilo di Zernio non legato a nessun salone")
            return {"ok": True, "ignorato": "profilo"}
        if tipo == "account.connected":
            sincronizza(conn, did)
            return {"ok": True, "sincronizzato": True}
        ids = _ids_account(ev, a)
        conn.execute("UPDATE studio_social_account SET stato='errore', errore=%s, aggiornato=now() WHERE dealer_id=%s "
                     "AND account_id = ANY(%s::text[])", ("Da ricollegare (scollegato dalla piattaforma)", did, ids))
        conn.execute("UPDATE studio_connect_account SET attivo=false, versione=versione+1 WHERE dealer_id=%s "
                     "AND remoto = ANY(%s::text[])", (did, ids))
        conn.commit()
        log.warning("ZERNIO account scollegato dalla piattaforma: salone=%s canale=%s", did, _pulito(a.get("platform")))
        return {"ok": True, "scollegato": True}
    _scartato(None, "", tipo, "evento senza azione (i post li segue il worker)" if tipo.startswith("post.") else "evento non gestito")
    return {"ok": True, "ignorato": "evento"}


def _id_profilo(v) -> str:
    return str((v.get("_id") or v.get("id") or "") if isinstance(v, dict) else v or "")


def _ids_account(ev: dict, a: dict) -> list[str]:
    """15/12: l'id dell'account collegato. La documentazione dei webhook di Zernio lo mette in account.accountId;
    account.id c'è sempre (in alcuni eventi è l'unico). Si provano tutti contro l'id che abbiamo registrato noi (l'_id
    della lista account): prima si guardava un solo campo e un nome diverso bastava a scartare l'evento in silenzio."""
    out = []
    for v in (a.get("accountId"), a.get("id"), a.get("_id"), ev.get("accountId")):
        v = str(v or "").strip()[:255] if isinstance(v, (str, int)) else ""
        if v and v not in out:
            out.append(v)
    return out


_RILETTI: dict = {}                 # profilo -> ultimo tentativo (al massimo uno ogni 10 minuti)


def _account_nuovo(conn, rete: str, ids: list, a: dict) -> int | None:
    """15/12: evento di un account che non abbiamo MAI registrato ma di un profilo nostro (al ritorno la lista di Zernio
    non lo mostrava ancora): si rilegge la lista e si registra solo quello. Un account scollegato dal salone (riga
    spenta) non si riaccende da qui. -> salone del profilo, se lo conosciamo."""
    import time
    prof = _id_profilo(a.get("profileId"))
    did = _salone_di(conn, prof) if prof else None
    if not did or not ids:
        return did
    gia = conn.execute("SELECT 1 FROM studio_connect_account WHERE dealer_id=%s AND canale=%s AND remoto = ANY(%s::text[])",
                       (did, rete, ids)).fetchone()
    if gia or time.time() - _RILETTI.get(prof, 0) < 600:
        return did
    _RILETTI[prof] = time.time()
    try:
        sincronizza(conn, did, solo=ids)
    except D.Errore:
        conn.rollback()
    return did


def _messaggio(conn, ev: dict) -> dict:
    from . import studio_connect as C
    m = ev.get("message") if isinstance(ev.get("message"), dict) else {}
    a = ev.get("account") if isinstance(ev.get("account"), dict) else {}
    c = ev.get("conversation") if isinstance(ev.get("conversation"), dict) else {}
    meta = ev.get("metadata") if isinstance(ev.get("metadata"), dict) else {}
    rete = str(m.get("platform") or a.get("platform") or "").strip().lower()
    if rete not in MESSAGGI:
        _scartato(None, rete, "messaggio", "canale senza messaggi privati")
        return {"ok": True, "ignorato": "nostro_o_canale"}
    # 15/12: Zernio scrive «incoming» / «outgoing». Si scarta solo quello che è dichiarato nostro (o una direzione che
    # non conosciamo); prima un campo assente o scritto in un altro modo bastava a perdere il messaggio del cliente.
    direzione = str(m.get("direction") or "").strip().lower()
    if direzione in ("outgoing", "outbound"):
        _scartato(None, rete, "messaggio", "direzione: è un messaggio nostro (eco)")
        return {"ok": True, "ignorato": "nostro_o_canale"}
    if direzione not in ("", "incoming", "inbound"):
        _scartato(None, rete, "messaggio", "direzione sconosciuta")
        return {"ok": True, "ignorato": "nostro_o_canale"}
    if meta.get("standby") is True:             # conversazione di un'altra app collegata al profilo: i bot non rispondono
        _scartato(None, rete, "messaggio", "conversazione gestita da un'altra app (standby)")
        return {"ok": True, "ignorato": "standby"}
    ids = _ids_account(ev, a)
    cerca = lambda: conn.execute("SELECT id, dealer_id, attivo FROM studio_connect_account WHERE canale=%s AND remoto = ANY(%s::text[]) "
                                 "ORDER BY attivo DESC, id DESC LIMIT 1", (rete, ids)).fetchone() if ids else None
    r, did0 = cerca(), None
    if not r:
        did0 = _account_nuovo(conn, rete, ids, a)
        r = cerca()
    if not r or not r["attivo"]:
        _scartato(r["dealer_id"] if r else did0, rete, "messaggio",
                  "account da ricollegare da Social (scollegato)" if r else
                  ("nell'evento manca l'id dell'account" if not ids else "account non collegato a nessun salone (ricollegalo da Social)"))
        return {"ok": True, "ignorato": "account"}
    did = int(r["dealer_id"])
    conv = str(m.get("conversationId") or c.get("id") or "")
    mid = str(m.get("id") or m.get("platformMessageId") or "")
    testo = str(m.get("text") or "").strip()
    if not testo and m.get("attachments"):
        testo = "[allegato]"
    if not conv or not mid or not testo:
        _scartato(did, rete, "messaggio", "testo vuoto (né testo né allegato)" if conv and mid else
                  "nell'evento manca l'id della conversazione o del messaggio")
        return {"ok": True, "ignorato": "vuoto"}
    out = C.ricevi(conn, did, int(r["id"]), conv[:255], mid[:255], testo[:16000])
    conn.commit()
    if out.get("duplicato"):
        log.info("ZERNIO doppione: salone=%s canale=%s evento=messaggio", did, rete)
        return {"ok": True, "doppione": True}
    mit = m.get("sender") if isinstance(m.get("sender"), dict) else {}
    nome = str(mit.get("name") or c.get("participantName") or mit.get("username") or "").strip()[:60]
    if nome:        # 23/12: il nome non si salvava: su Instagram erano tutti «senza nome» e «scrivi ad Ahmed» non lo trovava
        conn.execute("UPDATE studio_connect_chat SET nome=%s WHERE dealer_id=%s AND id=%s AND COALESCE(nome, '')=''",
                     (nome, did, out["chat_id"]))
        conn.commit()
    log.warning("ZERNIO ricevuto: salone=%s canale=%s evento=messaggio (passa all'assistente)", did, rete)
    try:
        from . import studio_bot as BOT
        if out.get("manuale") or not BOT.stato(conn, did)["attivo"]:       # risponde il titolare: glielo si dice sul telefono
            from . import studio_connect_meta as CM                        # (come WhatsApp e Meta diretto; mai tra le 22 e le 8)
            CM._notifica(did, rete)
        BOT.nuovo_messaggio(did, out["chat_id"], nome)
    except Exception as e:
        log.warning("BOT non risponde: salone=%s canale=%s evento=messaggio motivo=assistente non partito (%s)", did, rete,
                    type(e).__name__)
    return {"ok": True, "ricevuto": True}


# ------------------------------------------------------------------ commenti sotto i post (14/12)
_DOMANDA_RE = re.compile(r"\?|\b(?:prezzo|quanto|costa|info|informazion|disponibil|km|chilometr|ancora|vendut|dove|"
                         r"permuta|finanzia|rate|visionar|vedere|contatt|whatsapp|numero|dm|privato|pm)\b", re.I)
_OFFESA_RE = re.compile(r"\b(?:truffa|truffator|ladri|schifo|vergogna|merda|cazz|fanculo|denunci)\w*", re.I)
PUBBLICA_FRASE = "Ciao! Ti abbiamo scritto in privato 📩"


def _frase_privata(salone: str) -> str:
    from . import studio_bot as BOT
    if BOT.VECCHIO:
        return (f"Ciao! Sono l'assistente virtuale di {salone or 'questo salone'}: ho visto il tuo commento 🙂 "
                "Dimmi pure cosa vuoi sapere sull'auto (prezzo, km, una visita) e ti rispondo qui.")
    # 18/12: niente «sono l'assistente» in apertura (titolare); l'IA si dichiara con la firma corta (AI Act art. 50)
    return ("Ciao! Ho visto il tuo commento 🙂 Dimmi pure cosa vuoi sapere sull'auto e ti rispondo qui."
            f"\n\n— assistente AI di {salone or 'questo salone'}")


def commento(conn, ev: dict) -> dict:
    """Un commento sotto un post del salone. Con l'assistente acceso, a una domanda (prezzo, info, disponibile?) si
    risponde in privato (il seguito arriva come messaggio e lo gestisce l'assistente) e sotto il post «ti abbiamo scritto
    in privato». Mai prezzi o dati nel commento pubblico. Commenti offensivi o lamentele: solo al titolare. Una volta per
    commento (la chiave dell'avviso). Di notte, salvo «anche di notte», solo l'avviso."""
    from . import studio_bot as BOT
    c = ev.get("comment") if isinstance(ev.get("comment"), dict) else {}
    a = ev.get("account") if isinstance(ev.get("account"), dict) else {}
    p = ev.get("post") if isinstance(ev.get("post"), dict) else {}
    autore = c.get("author") if isinstance(c.get("author"), dict) else {}
    rete = str(c.get("platform") or a.get("platform") or "").strip().lower()
    if autore.get("isOwnAccount"):
        _scartato(None, rete, "commento", "è un commento nostro")
        return {"ok": True, "ignorato": "nostro"}
    ids = _ids_account(ev, a)                    # 15/12: account.accountId oppure account.id (vedi _ids_account)
    r = conn.execute("SELECT dealer_id, account_id, stato FROM studio_social_account WHERE rete=%s AND account_id = ANY(%s::text[]) "
                     "ORDER BY (stato='attivo') DESC, id DESC LIMIT 1", (rete, ids)).fetchone() if rete and ids else None
    if not r:
        _scartato(_salone_di(conn, _id_profilo(a.get("profileId"))), rete, "commento",
                  "nell'evento manca il social o l'id dell'account" if not (rete and ids) else
                  "account non collegato a nessun salone (ricollegalo da Social)")
        return {"ok": True, "ignorato": "account"}
    did, acc = int(r["dealer_id"]), str(r["account_id"])
    cid, post = str(c.get("id") or ""), str(c.get("postId") or p.get("id") or c.get("platformPostId") or p.get("platformPostId") or "")
    testo = str(c.get("text") or "").strip()
    if not cid or not post or not testo:
        _scartato(did, rete, "commento", "testo vuoto (solo immagine o adesivo)" if cid and post else
                  "nell'evento manca l'id del commento o del post")
        return {"ok": True, "ignorato": "vuoto"}
    nome = str(autore.get("name") or autore.get("username") or "")[:60]
    tipo = classifica(conn, testo, rete)
    offesa = tipo == "lamentela"
    titolo = ("Commento da guardare" if offesa else "Nuovo commento") + f" su {rete.capitalize()}"
    if not D.avviso(conn, did, "commento", f"commento:{cid}"[:200], titolo, (nome + ": " if nome else "") + testo[:300],
                    {"rete": rete, "post": p.get("permalink"), "tipo": tipo}, urgente=offesa):
        conn.commit()
        log.info("ZERNIO doppione: salone=%s canale=%s evento=commento", did, rete)
        return {"ok": True, "doppione": True}
    if not offesa:          # 14/12: il titolare non vuole i commenti tra gli avvisi: resta solo il segno «già visto»
        conn.execute("UPDATE studio_avvisi SET letto_il=now() WHERE dealer_id=%s AND chiave=%s", (did, f"commento:{cid}"[:200]))
    conn.commit()
    s = BOT.stato(conn, did)
    # 15/12: perché NON si risponde, una riga per commento (prima usciva in silenzio e dai log non si capiva niente)
    motivo = None
    if offesa:
        motivo = "lamentela o offesa: solo l'avviso al titolare"
    elif tipo != "cliente":
        motivo = "commento senza richiesta (complimento, emoji, tag)"
    elif not s["attivo"]:
        motivo = "assistente spento (lo accende il titolare dalla scheda Assistente)"
    elif c.get("isReply"):
        motivo = "è una risposta a un altro commento"
    elif D.in_silenzio(D.ora()) and not s["notte"]:
        motivo = "fuori orario (22-8) e «anche di notte» spento"
    if motivo:
        log.warning("BOT non risponde: salone=%s canale=%s evento=commento motivo=%s", did, _pulito(rete), motivo)
        return {"ok": True, "avvisato": offesa, "tipo": tipo}
    from .studio_social import _info_salone
    sal = _info_salone(conn, did)
    q = urllib.parse.quote
    privato = False
    if rete in MESSAGGI:
        st1, _j1 = _api("POST", f"/inbox/comments/{q(post, safe='')}/{q(cid, safe='')}/private-reply",
                        corpo={"accountId": acc, "message": _frase_privata(sal.get("nome"))}, idem=f"skovo-privato-{cid}"[:200])
        privato = 200 <= st1 < 300
        if not privato:
            log.warning("ZERNIO commento salone=%s canale=%s: risposta privata non partita (%s), invito a scrivere", did,
                        _pulito(rete), st1)
    frase = PUBBLICA_FRASE if privato else invito(conn, did, rete, sal)
    st2, _j2 = _api("POST", f"/inbox/comments/{q(post, safe='')}",
                    corpo={"accountId": acc, "message": frase, "commentId": cid}, idem=f"skovo-pubblico-{cid}"[:200])
    pubblico = 200 <= st2 < 300
    if privato or pubblico:
        log.warning("BOT risposto: salone=%s canale=%s evento=commento privato=%s pubblico=%s", did, _pulito(rete), privato, pubblico)
    else:
        log.warning("BOT non risponde: salone=%s canale=%s evento=commento motivo=Zernio non ha accettato né la risposta privata "
                    "né quella pubblica (%s)", did, _pulito(rete), st2)
    return {"ok": True, "avvisato": False, "tipo": tipo, "privato": privato, "pubblico": pubblico}


def invito(conn, did: int, rete: str, sal: dict) -> str:
    """Dove non si può scrivere in privato (YouTube): risposta pubblica che manda il cliente in DM su Instagram, se il
    salone ce l'ha collegato; se no al WhatsApp/telefono del salone. Mai prezzi o dati dell'auto in pubblico."""
    ig = conn.execute("SELECT nome FROM studio_social_account WHERE dealer_id=%s AND rete='instagram' AND stato='attivo' "
                      "ORDER BY id DESC LIMIT 1", (did,)).fetchone()
    nome_ig = str((ig or {}).get("nome") or "").strip()
    if nome_ig and rete != "instagram":
        return f"Ciao! Scrivici pure in DM su Instagram {('@' + nome_ig.lstrip('@'))}, ti rispondiamo subito 📩"
    tel = re.sub(r"[^\d+ ]", "", str(sal.get("telefono") or "")).strip()
    if tel:
        return f"Ciao! Scrivici pure su WhatsApp al {tel}, ti rispondiamo subito 📩"
    return "Ciao! Scrivici pure in privato, ti rispondiamo subito 📩"


CLASSIFICA = None            # i test la sostituiscono
PROMPT_COMMENTO = (
    "Sei l'assistente di un autosalone. Ti passo UN commento scritto sotto un post/video del salone sui social. "
    "Decidi il tipo. «cliente»: una persona potenzialmente interessata a comprare, vendere o permutare un'auto, o che chiede "
    "qualcosa di concreto (prezzo, km, disponibilità, dove siete, finanziamento, visita, contatto), anche se scritto male o "
    "in dialetto. «lamentela»: offese, accuse, critiche al salone. «altro»: complimenti, emoji, tag ad amici, battute, "
    "spam. Rispondi SOLO con JSON: {\"tipo\": \"cliente\"|\"lamentela\"|\"altro\"}.")


def classifica(conn, testo: str, rete: str = "") -> str:
    """14/12: l'IA capisce se nel commento c'è un cliente (anche senza «?» o parole chiave). Le offese restano al titolare.
    Senza IA (o se non risponde): le regole di prima."""
    if _OFFESA_RE.search(testo):
        return "lamentela"
    try:
        if CLASSIFICA:
            t = CLASSIFICA(testo, rete)
        elif os.environ.get("ANTHROPIC_API_KEY"):
            from ..ai import client as ai
            r = ai.ask_json("studio_commento", os.environ.get("STUDIO_COMMENTI_MODEL") or os.environ.get("STUDIO_MODEL") or ai.MODEL_DEEP, PROMPT_COMMENTO,
                            [{"type": "text", "text": f"Social: {rete or '?'}\nCommento: {testo[:600]}"}], max_tokens=60,
                            usage_sink=ai.db_usage_sink(conn))
            t = str((r.data or {}).get("tipo") or "") if isinstance(r.data, dict) else ""
        else:
            t = ""
        if t in ("cliente", "lamentela", "altro"):
            return t
    except Exception as e:
        log.info("ZERNIO commento: classificazione IA non riuscita (%s)", type(e).__name__)
    return "cliente" if _DOMANDA_RE.search(testo) else "altro"


async def webhook(request):
    from starlette.concurrency import run_in_threadpool
    from starlette.responses import JSONResponse
    corpo = await request.body()
    if len(corpo) > CORPO_MAX:
        return JSONResponse({"ok": False}, status_code=413)
    if not disponibile():
        return JSONResponse({"ok": False}, status_code=503)
    if not firma_valida(request.headers.get("x-zernio-signature") or request.headers.get("x-late-signature") or "", corpo):
        log.warning("ZERNIO webhook con firma non valida")
        return JSONResponse({"ok": False}, status_code=401)
    ev = _j(corpo)
    if not ev:
        return JSONResponse({"ok": False}, status_code=400)

    def lavoro():
        from .studio_posta import _app
        with _app().connect() as conn:
            try:
                return elabora(conn, ev)
            except Exception as e:
                conn.rollback()
                log.warning("ZERNIO webhook: %s", type(e).__name__)
                return None
    out = await run_in_threadpool(lavoro)
    if out is None:
        return JSONResponse({"ok": False}, status_code=500)       # Zernio riprova (fino a ~51 ore): doppioni scartati
    from starlette.background import BackgroundTask
    return JSONResponse(out, background=BackgroundTask(_webhook_fresco))


def _rotte():
    from starlette.routing import Route
    return [Route(PERCORSO_WEBHOOK, webhook, methods=["POST"])]


ROTTE = _rotte()
