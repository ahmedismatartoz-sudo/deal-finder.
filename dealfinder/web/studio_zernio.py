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
        st, j = _api("PUT", "/webhooks/settings", corpo={**corpo, "_id": nostro[0].get("_id") or nostro[0].get("webhookId")})
    else:
        st, j = _api("POST", "/webhooks/settings", corpo=corpo)
    if st in (200, 201):
        _WH["pronto"] = time.time()
        log.info("ZERNIO webhook pronto")
        return {"ok": True, "creato": True}
    log.warning("ZERNIO webhook non creato (%s)", st)
    return {"ok": False, "stato": st}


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
        raise D.Errore("Zernio non ha preparato il collegamento: riprova tra poco")
    return url, nonce


def sincronizza(conn, did: int) -> list[str]:
    """Rilegge gli account del profilo e li registra (pubblicazione + messaggi). -> reti collegate."""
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
        nome = str(a.get("username") or a.get("displayName") or rete)[:80]
        nome = ("@" + nome.lstrip("@")) if rete in ("instagram", "tiktok") else nome
        S._salva_account(conn, did, rete, aid, nome, {"zernio": aid})
        if rete in MESSAGGI:
            C.collega(conn, did, rete, aid, nome, ["lettura", "risposta"], {"zernio": aid})
        fatti.append(rete)
    conn.commit()
    log.info("ZERNIO account sincronizzati salone=%s reti=%s", did, ",".join(sorted(fatti)))
    return fatti


def ritorno(conn, nonce: str, fornitore: str, errore: str | None = None,
            collegato: dict | None = None) -> tuple[str, str | None, str | None]:
    """Il salone torna da Zernio. -> (esito, prossimo URL da aprire, nonce nuovo). Meta: dopo Instagram si apre subito
    Facebook (nuovo nonce, nuovo cookie)."""
    r = conn.execute("UPDATE studio_social_oauth SET usato_il=now() WHERE nonce=%s AND fornitore='zernio' AND usato_il IS NULL "
                     "AND creato > now() - interval '30 minutes' RETURNING dealer_id", (nonce,)).fetchone()
    conn.commit()
    if not r:
        log.info("ZERNIO ritorno: nonce sconosciuto, già usato o scaduto")
        return "errore", None, None
    did = int(r["dealer_id"])
    if errore:
        return "annullato", None, None
    fatte = set(sincronizza(conn, did))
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
        log.info("ZERNIO ritorno salone=%s: %s registrato dal ritorno", did, rete)
        fatte.add(rete)
    if not fatte:
        log.warning("ZERNIO ritorno salone=%s: nessun account attivo dopo il collegamento", did)
    manca = [x for x in FORNITORE_RETI.get(fornitore, ()) if x not in fatte]
    if fatte and manca:
        url, n = link(conn, did, fornitore, nonce=secrets.token_urlsafe(32))
        return "continua", url, n
    return ("ok" if fatte else "errore"), None, None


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
    if not aid or not conv:
        return False, None, f"{nome} va ricollegato da Social."
    st, j = _api("POST", f"/inbox/conversations/{urllib.parse.quote(conv)}/messages",
                 corpo={"accountId": aid, "message": testo}, idem=f"skovo-msg-{chat['id']}-{hashlib.sha256(testo.encode()).hexdigest()[:16]}")
    d = (j.get("data") or j) if isinstance(j, dict) else {}
    if st in (200, 201):
        log.info("ZERNIO risposta inviata salone=%s canale=%s", did, chat["canale"])
        return True, str(d.get("messageId") or "inviata")[:255], f"Risposta mandata su {nome}."
    log.warning("ZERNIO risposta non partita salone=%s canale=%s (%s)", did, chat["canale"], st)
    if st == 409:
        return False, None, f"{nome} va ricollegato da Social."
    if st in (400, 403) and "window" in json.dumps(j).lower():
        return False, None, f"Su {nome} si può rispondere solo entro 24 ore dall'ultimo messaggio del cliente: scrivigli dall'app."
    return False, None, f"{nome} non ha confermato l'invio: controlla dall'app prima di riscrivere."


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
        did = _salone_di(conn, a.get("profileId"))
        if not did:
            return {"ok": True, "ignorato": "profilo"}
        if tipo == "account.connected":
            sincronizza(conn, did)
            return {"ok": True, "sincronizzato": True}
        aid = str(a.get("accountId") or "")
        conn.execute("UPDATE studio_social_account SET stato='errore', errore=%s, aggiornato=now() WHERE dealer_id=%s AND account_id=%s",
                     ("Da ricollegare (scollegato dalla piattaforma)", did, aid))
        conn.execute("UPDATE studio_connect_account SET attivo=false, versione=versione+1 WHERE dealer_id=%s AND remoto=%s",
                     (did, aid))
        conn.commit()
        return {"ok": True, "scollegato": True}
    return {"ok": True, "ignorato": "evento"}


def _messaggio(conn, ev: dict) -> dict:
    from . import studio_connect as C
    m = ev.get("message") if isinstance(ev.get("message"), dict) else {}
    a = ev.get("account") if isinstance(ev.get("account"), dict) else {}
    rete = str(m.get("platform") or a.get("platform") or "")
    if rete not in MESSAGGI or str(m.get("direction") or "") != "incoming":
        return {"ok": True, "ignorato": "nostro_o_canale"}
    aid = str(a.get("accountId") or a.get("id") or "")
    r = conn.execute("SELECT id, dealer_id FROM studio_connect_account WHERE canale=%s AND remoto=%s AND attivo",
                     (rete, aid)).fetchone()
    if not r:
        return {"ok": True, "ignorato": "account"}
    conv, mid = str(m.get("conversationId") or ""), str(m.get("id") or "")
    testo = str(m.get("text") or "").strip()
    if not testo and m.get("attachments"):
        testo = "[allegato]"
    if not conv or not mid or not testo:
        return {"ok": True, "ignorato": "vuoto"}
    did = int(r["dealer_id"])
    out = C.ricevi(conn, did, int(r["id"]), conv[:255], mid[:255], testo[:16000])
    conn.commit()
    if out.get("duplicato"):
        return {"ok": True, "doppione": True}
    c = ev.get("conversation") if isinstance(ev.get("conversation"), dict) else {}
    nome = str((m.get("sender") or {}).get("name") or c.get("participantName") or "")[:60] if isinstance(m.get("sender"), dict) else ""
    try:
        from . import studio_bot as BOT
        BOT.nuovo_messaggio(did, out["chat_id"], nome)
    except Exception as e:
        log.info("ZERNIO: bot non avvisato (%s)", type(e).__name__)
    return {"ok": True, "ricevuto": True}


# ------------------------------------------------------------------ commenti sotto i post (14/12)
_DOMANDA_RE = re.compile(r"\?|\b(?:prezzo|quanto|costa|info|informazion|disponibil|km|chilometr|ancora|vendut|dove|"
                         r"permuta|finanzia|rate|visionar|vedere|contatt|whatsapp|numero|dm|privato|pm)\b", re.I)
_OFFESA_RE = re.compile(r"\b(?:truffa|truffator|ladri|schifo|vergogna|merda|cazz|fanculo|denunci)\w*", re.I)
PUBBLICA_FRASE = "Ciao! Ti abbiamo scritto in privato 📩"


def _frase_privata(salone: str) -> str:
    return (f"Ciao! Sono l'assistente virtuale di {salone or 'questo salone'}: ho visto il tuo commento 🙂 "
            "Dimmi pure cosa vuoi sapere sull'auto (prezzo, km, una visita) e ti rispondo qui.")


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
    if autore.get("isOwnAccount"):
        return {"ok": True, "ignorato": "nostro"}
    rete = str(c.get("platform") or a.get("platform") or "")
    acc = str(a.get("accountId") or a.get("id") or "")
    r = conn.execute("SELECT dealer_id FROM studio_social_account WHERE rete=%s AND account_id=%s", (rete, acc)).fetchone() \
        if rete and acc else None
    if not r:
        return {"ok": True, "ignorato": "account"}
    did = int(r["dealer_id"])
    cid, post = str(c.get("id") or ""), str(c.get("postId") or p.get("id") or c.get("platformPostId") or p.get("platformPostId") or "")
    testo = str(c.get("text") or "").strip()
    if not cid or not post or not testo:
        return {"ok": True, "ignorato": "vuoto"}
    nome = str(autore.get("name") or autore.get("username") or "")[:60]
    tipo = classifica(conn, testo, rete)
    offesa = tipo == "lamentela"
    titolo = ("Commento da guardare" if offesa else "Nuovo commento") + f" su {rete.capitalize()}"
    if not D.avviso(conn, did, "commento", f"commento:{cid}"[:200], titolo, (nome + ": " if nome else "") + testo[:300],
                    {"rete": rete, "post": p.get("permalink"), "tipo": tipo}, urgente=offesa):
        conn.commit()
        return {"ok": True, "doppione": True}
    if not offesa:          # 14/12: il titolare non vuole i commenti tra gli avvisi: resta solo il segno «già visto»
        conn.execute("UPDATE studio_avvisi SET letto_il=now() WHERE dealer_id=%s AND chiave=%s", (did, f"commento:{cid}"[:200]))
    conn.commit()
    s = BOT.stato(conn, did)
    if tipo != "cliente" or not s["attivo"] or c.get("isReply") or (D.in_silenzio(D.ora()) and not s["notte"]):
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
            log.info("ZERNIO commento: risposta privata non partita (%s), invito a scrivere", st1)
    frase = PUBBLICA_FRASE if privato else invito(conn, did, rete, sal)
    st2, _j2 = _api("POST", f"/inbox/comments/{q(post, safe='')}",
                    corpo={"accountId": acc, "message": frase, "commentId": cid}, idem=f"skovo-pubblico-{cid}"[:200])
    log.info("ZERNIO commento salone=%s rete=%s: privato %s, pubblico %s", did, rete, privato, st2)
    return {"ok": True, "avvisato": False, "tipo": tipo, "privato": privato, "pubblico": 200 <= st2 < 300}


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
    return JSONResponse(out)


def _rotte():
    from starlette.routing import Route
    return [Route(PERCORSO_WEBHOOK, webhook, methods=["POST"])]


ROTTE = _rotte()
