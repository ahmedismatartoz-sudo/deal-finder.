"""Skovo Studio, modulo "social" (12/12): i video del salone su Instagram, Facebook, TikTok e YouTube, comandati da
Jarvis e dalla scheda Social. Parte dal modulo video (studio_video.py): i video si fanno lì (motore ffmpeg nostro o
servizi IA esterni di studio_video_servizi.py), qui si pubblicano.

Regole (dette dal titolare):
  - PUBBLICARE È UN'AZIONE IMPORTANTE: prima anteprima del video + didascalia + dove + quando, poi il "sì" esplicito,
    OGNI volta (strumento pubblica_social con conferma, la pagina passa dallo stesso giro: /api/studio/azioni/<id>/conferma).
    Senza sì nessun post parte: il worker pubblica solo i post con confermato_il.
  - Programmazione: "stasera alle 19", "domani alle 9", una data. Mai tra le 22 e le 8 (ora italiana) salvo richiesta
    esplicita (notte=true, detto nel riassunto da confermare).
  - Didascalie scritte dall'IA SOLO con i dati veri dell'auto (marca, modello, anno, km, prezzo, dotazioni del
    gestionale): se nel testo dell'IA c'è un numero che non viene dai dati, il testo dell'IA si butta e resta quello
    fatto con le regole. Prezzo, link al sito del salone e hashtag locali (#autousate #<comune> ...) li mettiamo noi.
  - Musica: solo quella nostra (generata) o caricata dal salone con i diritti, o le librerie con licenza dei servizi;
    mai brani protetti (niente "metti la canzone di ...").

Collegamenti UFFICIALI (mai password: OAuth delle piattaforme; i token si salvano cifrati con POSTA_CHIAVE, come la
posta). Si attivano solo con le variabili dell'app sul server:
  - Meta (Instagram + Pagina Facebook): META_APP_ID, META_APP_SECRET (Facebook Login for Business; account Instagram
    professionale collegato a una Pagina). Permessi: instagram_basic, instagram_content_publish, instagram_manage_insights,
    pages_show_list, pages_read_engagement, pages_manage_posts, read_insights, business_management (revisione dell'app e
    verifica dell'azienda da parte di Meta per l'accesso avanzato).
  - TikTok: TIKTOK_CLIENT_KEY, TIKTOK_CLIENT_SECRET (Content Posting API, scope video.publish + video.list +
    user.info.basic). Finché TikTok non approva l'app (audit) i video escono solo come privati: TIKTOK_APPROVATA=1 dopo.
  - YouTube: YOUTUBE_CLIENT_ID/YOUTUBE_CLIENT_SECRET (o quelli di Gmail, GOOGLE_CLIENT_ID/SECRET), scope youtube.upload
    + youtube.readonly. Progetto non verificato da Google: video privati finché non passa l'audit (YOUTUBE_APPROVATA=1).
  PUBLIC_URL = indirizzo pubblico del sito (ritorni OAuth, video letti da Meta con link firmati che scadono).

Punti di aggancio per i test (niente rete): HTTP(metodo, url, headers, dati) -> (stato, corpo, headers); DORMI(s); IA.
"""
from __future__ import annotations

import hmac
import json
import logging
import os
import re
import secrets
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse
from starlette.routing import Route

from . import studio_dati as D

log = logging.getLogger("studio")

RETI = ("instagram", "facebook", "tiktok", "youtube")
NOMI = {"instagram": "Instagram", "facebook": "Facebook", "tiktok": "TikTok", "youtube": "YouTube"}
FORNITORE = {"instagram": "meta", "facebook": "meta", "tiktok": "tiktok", "youtube": "google"}
STATI = ("bozza", "programmato", "in_pubblicazione", "pubblicato", "errore", "annullato")
FRASI_STATO = {"bozza": "bozza", "programmato": "programmato", "in_pubblicazione": "in pubblicazione",
               "pubblicato": "pubblicato", "errore": "non riuscito", "annullato": "annullato"}
OAUTH_MIN = 15
COOKIE = "scovo_social_oauth"
DIDASCALIA_MAX = 2200                      # Instagram e TikTok
FB_REEL_MAX_S = 90
GRAFO = "https://graph.facebook.com"
RUPLOAD = "https://rupload.facebook.com/video-upload"
TIKTOK = "https://open.tiktokapis.com"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
YT = "https://www.googleapis.com/youtube/v3"
YT_UPLOAD = "https://www.googleapis.com/upload/youtube/v3/videos"
META_SCOPE = ("instagram_basic,instagram_content_publish,instagram_manage_insights,pages_show_list,pages_read_engagement,"
              "pages_manage_posts,read_insights,business_management,"
              # 14/12 Connect: i messaggi privati (studio_connect_meta); senza revisione Meta li dà solo a chi ha un ruolo
              "pages_messaging,instagram_manage_messages,pages_manage_metadata")
TIKTOK_SCOPE = "user.info.basic,video.publish,video.list"
YT_SCOPE = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"
GRAZIA_MIN = 30                            # un post delle 21:50 partito alle 22:05 (worker occupato) va bene lo stesso


def _ver() -> str:
    return os.environ.get("META_GRAPH_VERSION", "v24.0")


def _http(metodo: str, url: str, headers: dict | None = None, dati: bytes | None = None, timeout: int = 60):
    req = urllib.request.Request(url, data=dati, method=metodo, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:                  # noqa: S310 (solo https delle piattaforme)
            return r.status, r.read(2 * 1024 * 1024), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(65536) if e.fp else b"", dict(e.headers or {})
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0, b"", {}


HTTP = _http
IA = None                                  # None: il modello vero se c'è la chiave; False: solo le regole; f(system, testo)


def DORMI(s: float) -> None:
    import time
    time.sleep(s)


def _j(b) -> dict:
    try:
        x = json.loads(b or b"{}")
        return x if isinstance(x, dict) else {"_lista": x}
    except (ValueError, UnicodeDecodeError):
        return {}


def _base_url() -> str:
    return (os.environ.get("PUBLIC_URL") or "https://scovo.onrender.com").rstrip("/")


def _ritorno(fornitore: str) -> str:
    return f"{_base_url()}/api/studio/social/{fornitore}/ritorno"


def _cifra():
    from .studio_posta import Cifra
    return Cifra


def _app():
    from . import app
    return app


# ================================================================== app configurate sul server
def _google_id() -> tuple[str, str]:
    return (os.environ.get("YOUTUBE_CLIENT_ID") or os.environ.get("GOOGLE_CLIENT_ID") or "",
            os.environ.get("YOUTUBE_CLIENT_SECRET") or os.environ.get("GOOGLE_CLIENT_SECRET") or "")


def app_nostra(fornitore: str) -> bool:
    """La NOSTRA app della piattaforma è configurata (META_APP_ID, TIKTOK_CLIENT_KEY, client Google)."""
    if fornitore == "meta":
        return bool(os.environ.get("META_APP_ID") and os.environ.get("META_APP_SECRET"))
    if fornitore == "tiktok":
        return bool(os.environ.get("TIKTOK_CLIENT_KEY") and os.environ.get("TIKTOK_CLIENT_SECRET"))
    if fornitore == "google":                        # 14/12: il client del login con Google NON vale (redirect_uri_mismatch):
        return bool(os.environ.get("YOUTUBE_CLIENT_ID") and os.environ.get("YOUTUBE_CLIENT_SECRET"))  # solo uno per YouTube
    return False


def _zernio():
    from . import studio_zernio as ZE
    return ZE


def disponibile(fornitore: str) -> bool:
    """Si può collegare: con la nostra app oppure (14/12) tramite Zernio, che ha le app già approvate."""
    if fornitore in ("meta", "tiktok", "google") and _zernio().disponibile():
        return True
    return app_nostra(fornitore)


def approvata(rete: str) -> bool:
    """TikTok e YouTube: finché la piattaforma non ha approvato l'app i video escono privati."""
    if rete == "tiktok":
        return D.vero(os.environ.get("TIKTOK_APPROVATA"))
    if rete == "youtube":
        return D.vero(os.environ.get("YOUTUBE_APPROVATA"))
    return True


# ================================================================== account collegati
def esce_privato(conn, did: int, rete: str) -> bool:
    """Il video uscirà privato? Solo con la NOSTRA app non ancora approvata dalla piattaforma. 15/12: un account
    collegato tramite Zernio (app già approvate) pubblica in pubblico: prima Jarvis diceva «esce privato» anche lì."""
    if approvata(rete):
        return False
    try:
        acc = account(conn, did, rete)
        tok = _cifra().togli((acc or {}).get("token")) or {}
        return not _zernio().e_zernio(tok)
    except Exception:
        return True


def account(conn, did: int, rete: str) -> dict | None:
    r = conn.execute("SELECT * FROM studio_social_account WHERE dealer_id=%s AND rete=%s", (did, rete)).fetchone()
    return dict(r) if r else None


def collegati(conn, did: int) -> dict:
    out = {}
    for r in conn.execute("SELECT rete, nome, stato, errore, aggiornato FROM studio_social_account WHERE dealer_id=%s",
                          (did,)).fetchall():
        out[r["rete"]] = {"nome": r["nome"], "stato": r["stato"], "errore": r["errore"]}
    return out


def _salva_account(conn, did: int, rete: str, account_id: str, nome: str | None, token: dict, scade=None) -> None:
    if "refresh_token" in token and not token.get("refresh_token"):
        # ondata 3: ricollegando, Google (e a volte TikTok) non ridà il refresh token: si teneva None e dopo un'ora
        # l'account andava "da ricollegare". Si tiene quello di prima (stesso account).
        vecchio = account(conn, did, rete)
        if vecchio and str(vecchio.get("account_id") or "") == str(account_id or ""):
            prima = _cifra().togli(vecchio.get("token")) or {}
            if prima.get("refresh_token"):
                token = {**token, "refresh_token": prima["refresh_token"]}
    conn.execute("INSERT INTO studio_social_account (dealer_id, rete, account_id, nome, token, scade) VALUES (%s,%s,%s,%s,%s,%s) "
                 "ON CONFLICT (dealer_id, rete) DO UPDATE SET account_id=EXCLUDED.account_id, nome=EXCLUDED.nome, "
                 "token=EXCLUDED.token, scade=EXCLUDED.scade, stato='attivo', errore=NULL, aggiornato=now()",
                 (did, rete, str(account_id)[:100], (nome or "")[:120] or None, _cifra().metti(token), scade))


def _segna_errore(conn, acc: dict, msg: str) -> None:
    conn.execute("UPDATE studio_social_account SET stato='errore', errore=%s, aggiornato=now() WHERE id=%s", (msg[:200], acc["id"]))
    conn.commit()


def link_collega(conn, did: int, fornitore: str) -> tuple[str, str]:
    """-> (URL di consenso della piattaforma, nonce dello state). Vale 15 minuti, una volta sola."""
    if fornitore not in ("meta", "tiktok", "google"):
        raise D.Errore("piattaforma sconosciuta")
    if not disponibile(fornitore):
        raise D.Errore(f"il collegamento con {dict(meta='Instagram e Facebook', tiktok='TikTok', google='YouTube')[fornitore]} "
                       "non è ancora attivo (manca l'app sul server): chiedi all'assistenza")
    _cifra()._f()                                    # senza chiave di cifratura non si salvano token
    if not app_nostra(fornitore):                    # 14/12: senza la nostra app si collega tramite Zernio
        return _zernio().link(conn, did, fornitore)
    nonce = secrets.token_urlsafe(32)
    conn.execute("DELETE FROM studio_social_oauth WHERE creato < now() - interval '1 day'")
    conn.execute("INSERT INTO studio_social_oauth (nonce, dealer_id, fornitore) VALUES (%s,%s,%s)", (nonce, did, fornitore))
    conn.commit()
    if fornitore == "meta":
        q = {"client_id": os.environ["META_APP_ID"], "redirect_uri": _ritorno("meta"), "state": nonce, "response_type": "code",
             "scope": META_SCOPE}
        return f"https://www.facebook.com/{_ver()}/dialog/oauth?" + urllib.parse.urlencode(q), nonce
    if fornitore == "tiktok":
        q = {"client_key": os.environ["TIKTOK_CLIENT_KEY"], "redirect_uri": _ritorno("tiktok"), "state": nonce,
             "response_type": "code", "scope": TIKTOK_SCOPE}
        return "https://www.tiktok.com/v2/auth/authorize/?" + urllib.parse.urlencode(q), nonce
    q = {"client_id": _google_id()[0], "redirect_uri": _ritorno("google"), "response_type": "code", "scope": YT_SCOPE,
         "access_type": "offline", "prompt": "consent", "include_granted_scopes": "true", "state": nonce}
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(q), nonce


def _usa_nonce(conn, nonce: str, fornitore: str) -> int:
    r = conn.execute("UPDATE studio_social_oauth SET usato_il=now() WHERE nonce=%s AND fornitore=%s AND usato_il IS NULL "
                     "AND creato > now() - make_interval(mins => %s) RETURNING dealer_id", (nonce, fornitore, OAUTH_MIN)).fetchone()
    conn.commit()
    if not r:
        raise D.Errore("il collegamento è scaduto: riprova da Studio")
    return int(r["dealer_id"])


def _get(url: str, q: dict | None = None, token: str | None = None) -> tuple[int, dict]:
    h = {"Accept": "application/json"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    st, b, _h = HTTP("GET", url + ("?" + urllib.parse.urlencode(q) if q else ""), h)
    return st, _j(b)


def _post_form(url: str, campi: dict, headers: dict | None = None) -> tuple[int, dict]:
    st, b, _h = HTTP("POST", url, {"Content-Type": "application/x-www-form-urlencoded", **(headers or {})},
                     urllib.parse.urlencode(campi).encode())
    return st, _j(b)


def _post_json(url: str, corpo: dict, token: str) -> tuple[int, dict]:
    st, b, _h = HTTP("POST", url, {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"},
                     json.dumps(corpo).encode())
    return st, _j(b)


def ritorno(conn, fornitore: str, nonce: str, code: str) -> int:
    """Callback OAuth: state valido e non usato -> token cifrati e account salvati. Ritorna il dealer_id."""
    did = _usa_nonce(conn, nonce, fornitore)
    if fornitore == "meta":
        _ritorno_meta(conn, did, code)
    elif fornitore == "tiktok":
        _ritorno_tiktok(conn, did, code)
    else:
        _ritorno_google(conn, did, code)
    conn.commit()
    log.info("SOCIAL %s collegato salone=%s", fornitore, did)
    return did


def _ritorno_meta(conn, did: int, code: str) -> None:
    g = f"{GRAFO}/{_ver()}"
    cid, seg = os.environ.get("META_APP_ID", ""), os.environ.get("META_APP_SECRET", "")
    st, j = _get(f"{g}/oauth/access_token", {"client_id": cid, "redirect_uri": _ritorno("meta"), "client_secret": seg, "code": code})
    if st != 200 or not j.get("access_token"):
        raise D.Errore("Meta ha rifiutato l'accesso")
    st, ll = _get(f"{g}/oauth/access_token", {"grant_type": "fb_exchange_token", "client_id": cid, "client_secret": seg,
                                              "fb_exchange_token": j["access_token"]})
    utente = ll.get("access_token") or j["access_token"]
    st, pag = _get(f"{g}/me/accounts", {"fields": "id,name,access_token,instagram_business_account{id,username}",
                                        "access_token": utente})
    pagine = [p for p in (pag.get("data") or []) if isinstance(p, dict) and p.get("id") and p.get("access_token")]
    if st != 200 or not pagine:
        raise D.Errore("il tuo profilo non gestisce nessuna Pagina Facebook: Instagram va collegato a una Pagina")
    if len(pagine) != 1 or (pag.get("paging") or {}).get("next"):
        raise D.Errore("Autorizza una sola Pagina nella scelta di Facebook e riprova.")
    p = pagine[0]
    precedente = account(conn, did, "instagram")
    if precedente and not (p.get("instagram_business_account") or {}).get("id"):
        raise D.Errore("La Pagina scelta non ha Instagram. Scollega prima il vecchio profilo Meta.")
    _salva_account(conn, did, "facebook", p["id"], p.get("name"), {"page_token": p["access_token"]})
    ig = p.get("instagram_business_account") or {}
    if ig.get("id"):
        _salva_account(conn, did, "instagram", ig["id"], "@" + str(ig.get("username") or "").lstrip("@"),
                       {"page_token": p["access_token"]})
    conn.commit()                         # gli account della pubblicazione restano anche se i messaggi non vanno
    try:                                  # 14/12: messaggi privati (solo se Meta ha concesso i permessi dei messaggi)
        from . import studio_connect_meta as MD
        MD.dopo_collegamento(conn, did, utente, p)
    except Exception as e:
        conn.rollback()
        log.warning("SOCIAL meta: messaggi non collegati (%s)", type(e).__name__)


def _scade(sec) -> datetime:
    try:
        s = int(sec or 3600)
    except (TypeError, ValueError):
        s = 3600
    return datetime.now(timezone.utc) + timedelta(seconds=max(60, s - 60))


def _ritorno_tiktok(conn, did: int, code: str) -> None:
    st, j = _post_form(f"{TIKTOK}/v2/oauth/token/", {"client_key": os.environ.get("TIKTOK_CLIENT_KEY", ""),
                                                      "client_secret": os.environ.get("TIKTOK_CLIENT_SECRET", ""), "code": code,
                                                      "grant_type": "authorization_code", "redirect_uri": _ritorno("tiktok")})
    if st != 200 or not j.get("access_token"):
        raise D.Errore("TikTok ha rifiutato l'accesso")
    if "video.publish" not in str(j.get("scope") or "video.publish"):
        raise D.Errore("serve il permesso di pubblicare video su TikTok")
    _st, u = _get(f"{TIKTOK}/v2/user/info/", {"fields": "open_id,display_name"}, j["access_token"])
    nome = ((u.get("data") or {}).get("user") or {}).get("display_name")
    _salva_account(conn, did, "tiktok", j.get("open_id") or "", nome,
                   {"access_token": j["access_token"], "refresh_token": j.get("refresh_token")}, _scade(j.get("expires_in")))


def _ritorno_google(conn, did: int, code: str) -> None:
    cid, seg = _google_id()
    st, j = _post_form(GOOGLE_TOKEN, {"code": code, "client_id": cid, "client_secret": seg, "redirect_uri": _ritorno("google"),
                                      "grant_type": "authorization_code"})
    if st != 200 or not j.get("access_token"):
        raise D.Errore("Google ha rifiutato l'accesso")
    _st, c = _get(f"{YT}/channels", {"part": "snippet", "mine": "true"}, j["access_token"])
    it = (c.get("items") or [{}])[0]
    if not it.get("id"):
        raise D.Errore("questo account Google non ha un canale YouTube")
    _salva_account(conn, did, "youtube", it["id"], (it.get("snippet") or {}).get("title"),
                   {"access_token": j["access_token"], "refresh_token": j.get("refresh_token")}, _scade(j.get("expires_in")))


def token_di(conn, acc: dict) -> str:
    """Token valido per la rete (TikTok/YouTube: rinnovato col refresh token se scade). Rifiutato: account in errore."""
    tok = _cifra().togli(acc.get("token")) or {}
    if acc["rete"] in ("instagram", "facebook"):
        if not tok.get("page_token"):
            raise D.Errore(f"{NOMI[acc['rete']]} va ricollegato")
        return tok["page_token"]
    scade = D.dt(acc.get("scade"))
    if tok.get("access_token") and scade and scade > datetime.now(timezone.utc) + timedelta(seconds=30):
        return tok["access_token"]
    if not tok.get("refresh_token"):
        raise D.Errore(f"{NOMI[acc['rete']]} va ricollegato")
    if acc["rete"] == "tiktok":
        st, j = _post_form(f"{TIKTOK}/v2/oauth/token/", {"client_key": os.environ.get("TIKTOK_CLIENT_KEY", ""),
                                                          "client_secret": os.environ.get("TIKTOK_CLIENT_SECRET", ""),
                                                          "grant_type": "refresh_token", "refresh_token": tok["refresh_token"]})
    else:
        cid, seg = _google_id()
        st, j = _post_form(GOOGLE_TOKEN, {"grant_type": "refresh_token", "refresh_token": tok["refresh_token"],
                                          "client_id": cid, "client_secret": seg})
    if st != 200 or not j.get("access_token"):
        _segna_errore(conn, acc, f"{NOMI[acc['rete']]} va ricollegato (accesso revocato o scaduto)")
        raise D.Errore(f"{NOMI[acc['rete']]} va ricollegato")
    tok["access_token"] = j["access_token"]
    if j.get("refresh_token"):
        tok["refresh_token"] = j["refresh_token"]
    conn.execute("UPDATE studio_social_account SET token=%s, scade=%s, aggiornato=now() WHERE id=%s AND dealer_id=%s AND account_id=%s",
                 (_cifra().metti(tok), _scade(j.get("expires_in")), acc["id"], acc["dealer_id"], acc["account_id"]))
    conn.commit()
    return tok["access_token"]


def scollega(conn, did: int, a: dict) -> dict:
    """Scollega una piattaforma (meta = Instagram e Facebook insieme). Revoca il token dove la piattaforma lo permette."""
    f = D.testo(a.get("fornitore") or a.get("rete"), 20) or ""
    f = FORNITORE.get(f, f)
    if f not in ("meta", "tiktok", "google"):
        raise D.Errore("dimmi cosa scollegare: Instagram/Facebook, TikTok o YouTube")
    reti = [r for r, x in FORNITORE.items() if x == f]
    revocato = None
    for r in reti:
        acc = account(conn, did, r)
        if not acc:
            continue
        try:
            tok = _cifra().togli(acc.get("token")) or {}
            if f == "google" and (tok.get("refresh_token") or tok.get("access_token")):
                st, _b, _h = HTTP("POST", "https://oauth2.googleapis.com/revoke", {"Content-Type": "application/x-www-form-urlencoded"},
                                  urllib.parse.urlencode({"token": tok.get("refresh_token") or tok["access_token"]}).encode())
                revocato = st == 200
            elif f == "tiktok" and tok.get("access_token"):
                st, _j2 = _post_form(f"{TIKTOK}/v2/oauth/revoke/", {"client_key": os.environ.get("TIKTOK_CLIENT_KEY", ""),
                                                                    "client_secret": os.environ.get("TIKTOK_CLIENT_SECRET", ""),
                                                                    "token": tok["access_token"]})
                revocato = st == 200
        except Exception:
            revocato = False
    try:
        _zernio().scollega(conn, did, reti)           # 14/12: account collegati tramite Zernio
    except Exception as e:
        conn.rollback()
        log.info("SOCIAL scollega zernio: %s", type(e).__name__)
    conn.execute("DELETE FROM studio_social_account WHERE dealer_id=%s AND rete = ANY(%s)", (did, reti))
    conn.execute("DELETE FROM studio_social_oauth WHERE dealer_id=%s AND fornitore=%s", (did, f))
    conn.commit()
    out = {"ok": True, "scollegate": [NOMI[r] for r in reti], "revocato": revocato}
    if f == "meta":            # semplice 13/12: con il solo token della Pagina Meta non permette di revocare l'app
        out["nota"] = ("Per togliere del tutto l'accesso: Facebook → Impostazioni e privacy → Impostazioni → "
                       "Integrazioni aziendali → Skovo → Rimuovi.")
    return out


# ================================================================== quando (ora italiana) e regola della notte
_GIORNI = {"lunedi": 0, "lunedì": 0, "martedi": 1, "martedì": 1, "mercoledi": 2, "mercoledì": 2, "giovedi": 3, "giovedì": 3,
           "venerdi": 4, "venerdì": 4, "sabato": 5, "domenica": 6}
_PAROLE_ORE = {"mezzogiorno": (12, 0), "mezzanotte": (0, 0)}
_MESI = {"gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6, "luglio": 7, "agosto": 8,
         "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12}


def _ore_in_cifre(t: str) -> str:
    """"alle otto e mezza" -> "alle 8:30", "alle 19 e 30" -> "alle 19:30", "alle nove meno un quarto" -> "alle 8:45" (23/12:
    la mezz'ora si perdeva, e "stasera alle otto" diventava le 19)."""
    def n(x):
        return int(x) if x.isdigit() else D.numero_parlato(x)

    def ora(m):
        h = n(m.group(2))
        if h is None or h > 24:
            return m.group(0)
        mi, coda = 0, m.group(3) or ""
        x = re.sub(r"^\s*(?:e|meno)\s+", "", coda).strip()
        if coda:
            mi = 30 if x.startswith("mezz") else 15 if x in ("un quarto", "quarto") else 45 if x == "tre quarti" else n(x)
            if mi is None or mi > 59:
                return m.group(0)
            if coda.strip().startswith("meno"):
                h, mi = h - 1, 60 - mi
        return f"{m.group(1)}{h}:{mi:02d}"
    numeri = r"\d{1,2}|[a-z]+"
    return re.sub(r"\b((?:alle|ore)\s+|all['’]\s*)(" + numeri + r")\b(?!\s*[:.]\s*\d)(\s+(?:e|meno)\s+(?:mezz[ao]|un\s+quarto|tre\s+quarti|"
                  r"venticinque|venti|trenta|quaranta|cinquanta|cinque|dieci|\d{1,2})\b)?", ora, t).replace("all'", "alle ").replace("all’", "alle ")


def capisci_quando(v, adesso: datetime | None = None) -> datetime | None:
    """'stasera alle 19', 'domani alle 9:30', 'lunedì alle 10', 'alle 18', '2026-12-14 19:00' -> datetime di Roma.
    None = subito. D.Errore se non si capisce."""
    adesso = (adesso or D.ora()).astimezone(D.ROMA)
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=D.ROMA)
    t = str(v or "").strip().lower()
    if t in ("", "subito", "adesso", "ora", "appena pronto", "ora subito", "now"):
        return None
    try:
        d = datetime.fromisoformat(t.replace("z", "+00:00").replace(" ", "T", 1) if re.match(r"\d{4}-\d\d-\d\d", t) else "x")
        return d.astimezone(D.ROMA) if d.tzinfo else d.replace(tzinfo=D.ROMA)
    except ValueError:
        pass
    # 23/12: "tra 10 minuti" diventava le 10:00, "tra due ore" le 2 di notte
    mt = re.search(r"\b(?:tra|fra)\s+(mezz['’]?\s*ora|(?:un['’]?\s*|una\s+|\w+\s+)(?:minut[oi]|or[ae]))(\s+e\s+mezz[ao])?", t)
    if mt:
        q_ = re.sub(r"\s*(?:minut[oi]|or[ae])$", "", mt.group(1)).replace("’", "'").rstrip("'").strip()
        minuti = "minut" in mt.group(1)
        n_ = 0.5 if q_.startswith("mezz") else int(q_) if q_.isdigit() else D.numero_parlato(q_)
        if not n_:
            raise D.Errore("non ho capito tra quanto: dimmi per esempio «tra due ore»")
        n_ += 0.5 if mt.group(2) and not minuti else 0
        return adesso.astimezone(timezone.utc).replace(second=0, microsecond=0).__add__(
            timedelta(minutes=n_ if minuti else n_ * 60)).astimezone(D.ROMA)
    mg = re.search(r"\b(?:tra|fra)\s+(\w+)\s+giorn[oi]\b", t)
    tra_giorni = (int(mg.group(1)) if mg.group(1).isdigit() else D.numero_parlato(mg.group(1))) if mg else None
    if tra_giorni:
        t = t.replace(mg.group(0), " ")
    t = _ore_in_cifre(t)
    # la data detta ("il 20 dicembre", "20/12") si toglie prima di cercare l'ora
    giorno, data_detta = adesso.date() + timedelta(days=tra_giorni or 0), bool(tra_giorni)
    md = re.search(r"\b(\d{1,2})\s*(?:/|-|\s)\s*(\d{1,2}|" + "|".join(_MESI) + r")\b(?:\s*(?:/|-)?\s*(\d{4}))?", t)
    if md and (md.group(2) in _MESI or "/" in md.group(0) or "-" in md.group(0)):
        try:
            mese = _MESI.get(md.group(2)) or int(md.group(2))
            anno = int(md.group(3)) if md.group(3) else adesso.year
            giorno = datetime(anno, mese, int(md.group(1))).date()
            if not md.group(3) and giorno < adesso.date():
                giorno = giorno.replace(year=anno + 1)
            data_detta = True
            t = t.replace(md.group(0), " ")
        except ValueError:
            raise D.Errore("quella data non esiste: ridimmela")
    mg = None if data_detta else re.search(r"\b(?:il|giorno)\s+(\d{1,2})\b(?!\s*[:.]\s*\d)", t)
    if mg:                                               # 23/12: "il 26 alle 18" (senza mese) usciva oggi alle 18
        g_ = int(mg.group(1))
        a_, m_ = adesso.year, adesso.month
        if g_ < adesso.day:
            a_, m_ = (a_ + 1, 1) if m_ == 12 else (a_, m_ + 1)
        try:
            giorno = datetime(a_, m_, g_).date()
        except ValueError:
            raise D.Errore("quella data non esiste: ridimmela")
        data_detta = True
        t = t.replace(mg.group(0), " ")
    m = (re.search(r"(?:alle|ore|h)\s*(\d{1,2})(?:[:.](\d{2}))?\b", t) or re.search(r"\b(\d{1,2})[:.](\d{2})\b", t)
         or re.search(r"\b(\d{1,2})\b", t))
    h, mi = (int(m.group(1)), int((m.group(2) if m.re.groups > 1 else 0) or 0)) if m else (None, 0)
    for parola, (hh, mm) in _PAROLE_ORE.items():
        if parola in t:
            h, mi = hh, mm
    if data_detta:
        pass
    elif "dopodomani" in t:
        giorno += timedelta(days=2)
    elif "domani" in t:
        giorno += timedelta(days=1)
    else:
        for nome, wd in _GIORNI.items():
            if re.search(rf"\b{nome}\b", t):
                giorno += timedelta(days=(wd - adesso.weekday()) % 7 or 7)
                break
    if h is None:
        if "stasera" in t or "sera" in t:
            h = 19
        elif "pomeriggio" in t:
            h = 15
        elif "mattin" in t:
            h = 9
        elif "pranzo" in t:
            h = 12
        else:
            raise D.Errore("non ho capito quando: dimmi per esempio «stasera alle 19» o «domani alle 9»")
    if ("stasera" in t or "sera" in t or "pomeriggio" in t) and 0 < h < 12:
        h += 12                                                  # "stasera alle 7" = 19
    if not (0 <= h <= 23 and 0 <= mi <= 59):
        raise D.Errore("quell'ora non esiste: ridimmela")
    out = datetime(giorno.year, giorno.month, giorno.day, h, mi, tzinfo=D.ROMA)
    if out < adesso - timedelta(minutes=2) and not data_detta and not any(x in t for x in ("oggi", "stasera", "domani", "dopodomani")) and \
            not any(re.search(rf"\b{n}\b", t) for n in _GIORNI):
        out += timedelta(days=1)                                 # "alle 9" detto alle 15: domani alle 9
    return out


def frase_quando(q: datetime | None, adesso: datetime | None = None) -> str:
    if q is None:
        return "subito"
    adesso = (adesso or D.ora()).astimezone(D.ROMA)
    q = q.astimezone(D.ROMA)
    ora = q.strftime("%H:%M")
    if q.date() == adesso.date():
        return ("stasera" if q.hour >= 18 else "oggi") + f" alle {ora}"
    if q.date() == adesso.date() + timedelta(days=1):
        return f"domani alle {ora}"
    giorni = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
    return f"{giorni[q.weekday()]} {q.day}/{q.month} alle {ora}"


def controlla_quando(q: datetime | None, notte: bool, adesso: datetime | None = None) -> None:
    adesso = (adesso or D.ora()).astimezone(D.ROMA)
    if q is not None and q < adesso - timedelta(minutes=2):
        raise D.Errore("quell'ora è già passata: dimmene un'altra")
    if q is not None and q > adesso + timedelta(days=60):
        raise D.Errore("si può programmare al massimo due mesi avanti")
    if not notte and D.in_silenzio(q or adesso):
        prima = D.fine_silenzio(q or adesso)
        raise D.Errore(f"tra le 22 e le 8 non pubblico: va bene {frase_quando(prima, adesso)}? "
                       "Se lo vuoi proprio di notte dimmelo chiaramente")


# ================================================================== didascalia (solo dati veri)
def _slug(s) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)


def hashtag(salone: dict, auto: dict | None = None) -> list[str]:
    """Hashtag locali e del modello: #autousate #sestosangiovanni #autousatesestosangiovanni #volkswagen #golf ..."""
    com = _slug(salone.get("comune"))
    tags = ["autousate", com, f"autousate{com}" if com else "", f"auto{com}" if com else ""]
    if auto:
        tags += [_slug(auto.get("marca")), _slug(f"{auto.get('marca') or ''}{auto.get('modello') or ''}"), _slug(auto.get("modello"))]
    tags += [_slug(salone.get("nome")), "usato", "concessionaria"]
    out = []
    for t in tags:
        if t and len(t) >= 3 and f"#{t}" not in out:
            out.append(f"#{t}")
    return out[:10]


def _info_salone(conn, did: int) -> dict:
    out = {}
    try:
        r = conn.execute("SELECT slug, nome, telefono, indirizzo, comune, sito_attivo FROM gestionale_saloni WHERE dealer_id=%s",
                         (did,)).fetchone()
        out = dict(r) if r else {}
    except Exception:
        conn.rollback()
    if not out.get("nome"):
        d = conn.execute("SELECT name FROM dealers WHERE id=%s", (did,)).fetchone()
        out["nome"] = (d or {}).get("name") or ""
    return out


def link_sito(sal: dict, auto_id: int | None = None) -> str | None:
    if not sal.get("slug") or sal.get("sito_attivo") is False:
        return None
    return f"{_base_url()}/salone/{sal['slug']}" + (f"/auto/{int(auto_id)}" if auto_id else "")


def _numeri_ammessi(auto_list: list, sal: dict) -> set:
    from . import studio_video_motore as M
    ok = set()
    for a in auto_list:
        for k in ("anno", "km", "prezzo", "potenza_kw"):
            v = a.get(k)
            if v:
                v = int(v)
                ok |= {str(v), f"{v:,}".replace(",", ".")}
                # "85 mila km", "15 mila euro": le migliaia solo per km e prezzo e solo da 1.000 in su (ondata 3: con l'anno
                # 2019 passava "2" e con 85 kW passava "0": "2 anni di garanzia", "tasso 0" sembravano dati veri)
                if k in ("km", "prezzo") and v >= 1000:
                    ok |= {str(round(v / 1000)), str(v // 1000)}
                if k == "prezzo":
                    ok.add(M.euro(v).replace(" €", ""))
                if k == "potenza_kw":
                    ok.add(str(round(v * 1.36)))
        for t in (a.get("modello"), a.get("versione"), a.get("marca")):
            ok |= set(re.findall(r"\d+(?:[.,]\d+)?", str(t or "")))
    ok |= set(re.findall(r"\d+", str(sal.get("telefono") or "")))
    ok |= set(re.findall(r"\d+", str(sal.get("indirizzo") or "")))
    return ok


def solo_dati_veri(testo: str, auto_list: list, sal: dict) -> bool:
    """Vero se ogni numero del testo viene dai dati (anno, km, prezzo, potenza, nome del modello, telefono)."""
    ammessi = _numeri_ammessi(auto_list, sal)
    for n in re.findall(r"\d[\d.,]*\d|\d", str(testo or "")):
        n = n.rstrip(".,")
        if n not in ammessi and n.replace(".", "") not in ammessi:
            return False
    return True


SYSTEM_DIDASCALIA = """Scrivi l'attacco di una didascalia Instagram/TikTok per il video di un salone di auto usate italiano.
REGOLE: usa SOLO i dati che ti do (marca, modello, versione, anno, km, carburante, cambio, dotazioni, prezzo). Non inventare
niente: niente garanzie, finanziamenti, tagliandi, "unico proprietario", sconti o numeri che non ci sono. Italiano semplice,
caldo, 1 o 2 frasi, al massimo 220 caratteri, al massimo 2 emoji. Niente hashtag e niente link (li aggiungo io).
Rispondi SOLO con JSON: {"testo": "..."}"""


def _ia_vera(conn):
    from ..ai import client as ai
    if not os.environ.get("ANTHROPIC_API_KEY") or not ai.available():
        return None

    def f(system: str, testo: str):
        r = ai.ask_json("studio_social_didascalia", os.environ.get("STUDIO_VIDEO_MODEL", ai.MODEL_FAST), system,
                        [{"type": "text", "text": testo}], max_tokens=400, usage_sink=ai.db_usage_sink(conn))
        conn.commit()
        return r.data
    return f


def _riga_auto(a: dict) -> str:
    from . import studio_video_motore as M
    pezzi = [" ".join(x for x in (a.get("marca"), a.get("modello"), a.get("versione")) if x)]
    if a.get("anno"):
        pezzi.append(str(a["anno"]))
    if a.get("km"):
        pezzi.append(M.km_testo(a["km"]))
    if a.get("carburante"):
        pezzi.append(str(a["carburante"]).capitalize())
    if a.get("prezzo"):
        pezzi.append(M.euro(a["prezzo"]))
    return " · ".join(pezzi)


def didascalia(conn, did: int, auto_list: list | None = None, titolo: str | None = None, ia=None) -> str:
    """Didascalia pronta: attacco (IA controllata o regole) + dati veri + prezzo + contatti + link al sito + hashtag."""
    from . import studio_video_motore as M
    sal = _info_salone(conn, did)
    auto_list = [a for a in (auto_list or []) if a]
    righe: list[str] = []
    attacco = None
    ia = IA if ia is None else ia
    if ia is None:
        ia = _ia_vera(conn)
    if ia and auto_list:
        try:
            dati = json.dumps([{k: a.get(k) for k in ("marca", "modello", "versione", "anno", "km", "carburante", "cambio",
                                                      "prezzo", "dotazioni")} for a in auto_list], ensure_ascii=False, default=str)
            r = ia(SYSTEM_DIDASCALIA, f"Salone: {sal.get('nome')} ({sal.get('comune') or ''})\nAuto: {dati}")
            t = M.pulisci_testo((r or {}).get("testo") if isinstance(r, dict) else None, 240)
            if t and solo_dati_veri(t, auto_list, sal) and "#" not in t and "http" not in t:
                attacco = t
        except Exception as e:
            log.info("SOCIAL didascalia IA non riuscita: %s", type(e).__name__)
    if len(auto_list) == 1:
        a = auto_list[0]
        righe.append(attacco or f"🚗 {a['marca']} {a['modello']}" + (f" del {a['anno']}" if a.get("anno") else "") + ": vieni a vederla!")
        righe.append(_riga_auto(a))
        punti = [p for p in M.punti_auto(a) if p != "Garanzia e tagliando fatti"]
        if punti:
            righe.append("✔ " + " · ".join(punti))
    elif auto_list:
        righe.append(attacco or (titolo or f"Le novità da {sal.get('nome') or 'noi'}") + ":")
        righe += [f"• {_riga_auto(a)}" for a in auto_list]
    else:
        righe.append(titolo or f"Novità da {sal.get('nome') or 'noi'}")
    contatti = " · ".join(x for x in (sal.get("nome"), ", ".join(y for y in (sal.get("indirizzo"), sal.get("comune")) if y),
                                      f"📞 {sal['telefono']}" if sal.get("telefono") else "") if x)
    if contatti:
        righe += ["", contatti]
    link = link_sito(sal, auto_list[0]["id"] if len(auto_list) == 1 and auto_list[0].get("id") else None)
    if link:
        righe.append(f"👉 {link}")
    righe += ["", " ".join(hashtag(sal, auto_list[0] if len(auto_list) == 1 else None))]
    return "\n".join(righe)[:DIDASCALIA_MAX]


# ================================================================== i post
def _rete(x) -> str | None:
    t = _slug(x)
    return {"instagram": "instagram", "insta": "instagram", "ig": "instagram", "reel": "instagram", "reels": "instagram",
            "facebook": "facebook", "fb": "facebook", "pagina": "facebook", "tiktok": "tiktok", "tik": "tiktok",
            "youtube": "youtube", "yt": "youtube", "shorts": "youtube", "youtubeshorts": "youtube"}.get(t)


def reti_da(v) -> list[str]:
    if isinstance(v, str):
        v = re.split(r"[,;/+]|\be\b", v)
    out = []
    for x in v if isinstance(v, list) else []:
        r = _rete(x)
        if not r and str(x).strip():
            raise D.Errore(f"non conosco «{D.testo(x, 30)}»: posso pubblicare su Instagram, Facebook, TikTok e YouTube")
        if r and r not in out:
            out.append(r)
    return out


def _video(conn, did: int, a: dict) -> tuple[dict, dict]:
    """(lavoro pronto, uscita da pubblicare: il 9:16 se c'è). Senza id: l'ultimo video pronto."""
    from . import studio_video as SV
    from . import studio_video_motore as M
    lid = M._id(a.get("lavoro_id"))
    if lid:
        r = conn.execute("SELECT * FROM studio_video_lavori WHERE id=%s AND dealer_id=%s", (lid, did)).fetchone()
        if not r:
            raise D.Errore("quel video non c'è (o non è tuo)")
        if r["stato"] != "pronto":
            raise D.Errore(f"il video {r['titolo'] or ''} non è ancora pronto ({SV.FRASI_STATO.get(r['stato'], r['stato'])})".replace("  ", " "))
    else:
        r = conn.execute("SELECT * FROM studio_video_lavori WHERE dealer_id=%s AND stato='pronto' ORDER BY finito DESC NULLS LAST, id DESC "
                         "LIMIT 1", (did,)).fetchone()
        if not r:
            raise D.Errore("non hai ancora un video pronto: prima chiedimi di farlo (per esempio «fammi un reel della Golf»)")
    us = conn.execute("SELECT id, formato, durata_s, byte, nome FROM studio_video_file WHERE dealer_id=%s AND lavoro_id=%s "
                      "AND tipo='uscita' AND completo ORDER BY (formato='9:16') DESC, id", (did, r["id"])).fetchall()
    if not us:
        raise D.Errore("il video non c'è più (si cancellano dopo 30 giorni): rifallo")
    return dict(r), dict(us[0])


def _auto_del_lavoro(conn, did: int, lav: dict) -> list:
    from . import studio_video as SV
    s = SV.scelte_di(lav)
    ids = s.get("vetrina") or ([lav["auto_id"]] if lav.get("auto_id") else [])
    out = []
    for i in ids:
        x = SV.auto_del_salone(conn, did, i)
        if x:
            out.append(x)
    return out


def _prezzi(auto: list) -> dict:
    return {str(x["id"]): int(x["prezzo"]) for x in auto if x.get("prezzo")}


def _venduta(conn, did: int, lav: dict | None, auto_id=None) -> str | None:
    """Il nome della prima auto del post che non c'è più o è venduta (23/12: nella vetrina si guardava solo il post con
    una auto; "auto" se è sparita dallo stock)."""
    from . import studio_video as SV
    ids = ((SV.scelte_di(lav).get("vetrina") if lav else None) or []) or ([auto_id] if auto_id else [])
    for i in ids:
        x = SV.auto_del_salone(conn, did, i)
        if not x or x.get("stato") == "venduta":
            return f"{x['marca']} {x['modello']}" if x else "auto"
    return None


def _prezzo_cambiato(conn, did: int, p: dict, prezzi: dict | None) -> str | None:
    """23/12: il prezzo è cambiato dopo il sì e nel post (testo o video) c'è ancora quello vecchio: la frase da dire."""
    from . import studio_video as SV
    from . import studio_video_motore as M
    if not prezzi:
        return None
    r = conn.execute("SELECT piano FROM studio_video_lavori WHERE id=%s AND dealer_id=%s", (p.get("lavoro_id"), did)).fetchone() \
        if p.get("lavoro_id") else None
    piano = (r or {}).get("piano") or {}
    dentro = str(p.get("didascalia") or "") + " " + (piano if isinstance(piano, str) else json.dumps(piano, ensure_ascii=False))
    for i, vecchio in prezzi.items():
        x = SV.auto_del_salone(conn, did, i)
        if x and x.get("prezzo") and int(x["prezzo"]) != int(vecchio) and M.euro(vecchio).replace(" €", "") in dentro:
            return (f"la {x['marca']} {x['modello']} adesso costa {M.euro(x['prezzo'])} e nel post c'è ancora {M.euro(vecchio)}: "
                    "non l'ho pubblicato. Rifai il video o riconferma")
    return None


def _post(conn, did: int, pid) -> dict:
    from . import studio_video_motore as M
    i = M._id(pid)
    r = conn.execute("SELECT * FROM studio_social_post WHERE id=%s AND dealer_id=%s", (i, did)).fetchone() if i else None
    if not r:
        raise D.Errore("post non trovato")
    return dict(r)


def _esiti(p: dict) -> dict:
    e = p.get("esiti") or {}
    if isinstance(e, str):
        try:
            e = json.loads(e)
        except ValueError:
            e = {}
    return e if isinstance(e, dict) else {}


def _reti_post(p: dict) -> list:
    r = p.get("reti") or []
    if isinstance(r, str):                                  # array di Postgres letto come testo (test)
        r = [x for x in r.strip("{}").split(",") if x]
    return list(r)


def vista_post(conn, p: dict) -> dict:
    from . import studio_video as SV
    x = {k: p.get(k) for k in ("id", "lavoro_id", "file_id", "auto_id", "titolo", "didascalia", "stato", "notte")}
    x["reti"] = _reti_post(p)
    q = D.dt(p.get("quando"))
    x["quando"] = q.astimezone(D.ROMA).isoformat(timespec="minutes") if q else None
    x["quando_frase"] = frase_quando(q) if q else ("appena confermato" if p.get("stato") == "bozza" else "subito")
    x["stato_frase"] = FRASI_STATO.get(p.get("stato"), p.get("stato"))
    x["esiti"] = {NOMI.get(k, k): {campo: valore for campo, valore in v.items() if campo not in ("profilo", "prezzi", "invio")}
                  for k, v in _esiti(p).items() if isinstance(v, dict)}
    in_corso = [NOMI.get(k, k) for k, v in _esiti(p).items() if isinstance(v, dict) and v.get("in_lavorazione")]
    if in_corso:
        x["stato_frase"] = ", ".join(in_corso) + " in elaborazione"
    st = p.get("statistiche") or {}
    if isinstance(st, str):
        try:
            st = json.loads(st)
        except ValueError:
            st = {}
    x["statistiche"] = st
    if p.get("file_id"):
        x["video"] = SV.url_file(p["file_id"])
        an = conn.execute("SELECT id FROM studio_video_file WHERE lavoro_id=%s AND tipo='anteprima' AND completo LIMIT 1",
                          (p.get("lavoro_id"),)).fetchone() if p.get("lavoro_id") else None
        if an:
            x["anteprima"] = SV.url_file(an["id"])
    return x


def gia_sui_social(conn, did: int, file_id, lavoro_id, reti: list, escludi=None) -> dict:
    """{rete: stato} delle reti dove lo STESSO video è già programmato, in pubblicazione o pubblicato (altri post).
    Ondata 3: «pubblicalo» detto due volte creava due bozze; confermate tutte e due, lo stesso reel usciva due volte."""
    righe = conn.execute("SELECT id, reti, stato, esiti FROM studio_social_post WHERE dealer_id=%s AND id <> %s AND "
                         "(file_id = %s OR lavoro_id = %s) AND stato IN ('programmato','in_pubblicazione','pubblicato','errore')",
                         (did, int(escludi or 0), int(file_id or 0), int(lavoro_id or 0))).fetchall()
    out = {}
    for r in righe:
        r = dict(r)
        es = _esiti(r)
        for rete in _reti_post(r):
            if rete not in reti:
                continue
            e = es.get(rete) or {}
            if e.get("stato") == "pubblicato" and e.get("privato"):
                continue                               # uscito come privato (app non approvata): ripubblicarlo è giusto
            if r["stato"] in ("errore", "pubblicato"):  # conta solo dove è uscito davvero
                if e.get("stato") == "pubblicato":
                    out[rete] = "pubblicato"
            else:
                out.setdefault(rete, r["stato"])
    return out


def _frase_gia(gia: dict) -> str:
    pezzi = [f"{FRASI_STATO.get(st, st)} su {NOMI[r]}" for r, st in gia.items()]
    return "questo video è già " + ", ".join(pezzi) + ": per non farlo uscire due volte non lo ripeto. Se lo vuoi proprio " \
        "di nuovo dimmelo chiaramente («pubblicalo di nuovo»)"


def prepara_post(conn, did: int, a: dict, adesso: datetime | None = None) -> tuple[dict, str, dict]:
    """Controlla tutto PRIMA del sì e salva il post come bozza. -> (argomenti da confermare, riassunto, cosa mostrare)."""
    from . import studio_video as SV
    from . import studio_video_motore as M
    adesso = (adesso or D.ora()).astimezone(D.ROMA)
    if a.get("brano") or a.get("canzone"):
        raise D.Errore("le canzoni famose sono protette: uso solo musica con licenza (la nostra o quella che hai caricato tu)")
    p = _post(conn, did, a["post_id"]) if a.get("post_id") else None
    if p and p["stato"] not in ("bozza", "errore"):
        raise D.Errore(f"quel post è già {FRASI_STATO.get(p['stato'], p['stato'])}")
    if p and p.get("lavoro_id") and not a.get("lavoro_id"):
        a = {**a, "lavoro_id": p["lavoro_id"]}
    lav, us = _video(conn, did, a)
    # reti: quelle dette, o tutte quelle collegate
    con = {r: v for r, v in collegati(conn, did).items() if v["stato"] == "attivo"}
    reti = reti_da(a.get("reti")) if a.get("reti") not in (None, "", []) else (_reti_post(p) if p else [])
    if not reti:
        reti = [r for r in RETI if r in con]
    if not reti:
        raise D.Errore("non hai ancora collegato nessun profilo social: aprili dalla sezione Social (Collega Instagram, "
                       "TikTok, YouTube)")
    manca = [NOMI[r] for r in reti if r not in con]
    if manca:
        raise D.Errore(f"{' e '.join(manca)} non {'è collegato' if len(manca) == 1 else 'sono collegati'}: collegalo dalla sezione Social")
    via = _venduta(conn, did, lav, lav.get("auto_id"))
    if via:                                        # 23/12: si dice prima del sì, non all'ora del post
        raise D.Errore(f"la {via} è venduta o non è più nello stock: quel video non lo pubblico")
    destinazioni = _profili(conn, did, reti)
    di_nuovo = D.vero(a.get("di_nuovo"))
    gia = gia_sui_social(conn, did, us["id"], lav["id"], reti, p["id"] if p else None)
    if gia and not di_nuovo:
        raise D.Errore(_frase_gia(gia))
    if "facebook" in reti and us.get("durata_s") and float(us["durata_s"]) > FB_REEL_MAX_S:
        raise D.Errore(f"su Facebook i reel durano al massimo {FB_REEL_MAX_S} secondi: accorcia il video")
    notte = D.vero(a.get("notte")) if a.get("notte") not in (None, "") else bool(p and p.get("notte"))
    if a.get("quando") not in (None, ""):
        q = capisci_quando(a.get("quando"), adesso)
    else:
        q = D.dt(p.get("quando")) if p else None
        if q is not None and q < adesso:
            q = None
    controlla_quando(q, notte, adesso)
    did_testo = M.pulisci_testo(a.get("didascalia"), DIDASCALIA_MAX) if a.get("didascalia") else None
    testo = did_testo or (p or {}).get("didascalia") or didascalia(conn, did, _auto_del_lavoro(conn, did, lav), lav.get("titolo"))
    testo = str(testo)[:DIDASCALIA_MAX]
    auto_post = _auto_del_lavoro(conn, did, lav)
    if p and not did_testo:                        # 23/12: riprovando un post il testo tornava col prezzo di prima
        for es_ in _esiti(p).values():
            for x in auto_post:
                vecchio = ((es_ or {}).get("prezzi") or {}).get(str(x["id"])) if isinstance(es_, dict) else None
                if vecchio and x.get("prezzo") and int(vecchio) != int(x["prezzo"]):
                    testo = testo.replace(M.euro(vecchio), M.euro(x["prezzo"]))
    if not testo.strip():
        raise D.Errore("la didascalia è vuota")
    strani = []
    if did_testo:                                  # ondata 3: la didascalia passata dall'assistente non era controllata
        auto_l = _auto_del_lavoro(conn, did, lav)
        corpo_ = re.sub(r"https?://\S+|#\w+", " ", did_testo)
        if auto_l and not solo_dati_veri(corpo_, auto_l, _info_salone(conn, did)):
            am = _numeri_ammessi(auto_l, _info_salone(conn, did))
            strani = [n.rstrip(".,") for n in re.findall(r"\d[\d.,]*\d|\d", corpo_)
                      if n.rstrip(".,") not in am and n.rstrip(".,").replace(".", "") not in am][:4]
    if p:
        conn.execute("UPDATE studio_social_post SET lavoro_id=%s, file_id=%s, auto_id=%s, titolo=%s, didascalia=%s, reti=%s, "
                     "quando=%s, notte=%s, stato='bozza', aggiornato=now() WHERE id=%s AND dealer_id=%s",
                     (lav["id"], us["id"], lav.get("auto_id"), lav.get("titolo"), testo, reti, q, notte, p["id"], did))
        pid = p["id"]
    else:
        pid = conn.execute("INSERT INTO studio_social_post (dealer_id, lavoro_id, file_id, auto_id, titolo, didascalia, reti, quando, "
                           "notte) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                           (did, lav["id"], us["id"], lav.get("auto_id"), lav.get("titolo"), testo, reti, q, notte)).fetchone()["id"]
    conn.commit()
    nomi = [NOMI[r] for r in reti]
    dove = nomi[0] if len(nomi) == 1 else ", ".join(nomi[:-1]) + " e " + nomi[-1]
    quando = frase_quando(q, adesso)
    note = []
    if notte and D.in_silenzio(q or adesso):
        note.append("di notte, come hai chiesto")
    for r in reti:
        if esce_privato(conn, did, r):
            note.append(f"su {NOMI[r]} esce come privato finché {NOMI[r]} non approva l'app")
    if "tiktok" in reti:
        note.append("pubblicando su TikTok accetti le regole sulla musica di TikTok")
    if strani:
        note.append("ATTENZIONE: nella didascalia ci sono numeri che non trovo nei dati dell'auto (" + ", ".join(strani)
                    + "): controllali prima del sì")
    if gia:
        note.append("lo hai chiesto di nuovo: è già " + ", ".join(f"{FRASI_STATO.get(st, st)} su {NOMI[r]}" for r, st in gia.items()))
    piano_v = lav.get("piano") or {}
    piano_v = piano_v if isinstance(piano_v, str) else json.dumps(piano_v, ensure_ascii=False)
    for x in auto_post:                            # 23/12: video fatto prima del ribasso
        if x.get("prezzo") and re.search(r"\d €", piano_v) and M.euro(x["prezzo"]) not in piano_v:
            note.append(f"ATTENZIONE: nel video della {x['marca']} {x['modello']} c'è un prezzo vecchio, adesso costa {M.euro(x['prezzo'])}: "
                        "meglio rifarlo")
    riass = (f"pubblico il video «{lav.get('titolo') or 'video'}» su {dove} {quando}" + (f" ({'; '.join(note)})" if note else "")
             + f" con la didascalia: «{testo.splitlines()[0][:90]}…»")
    an = conn.execute("SELECT id FROM studio_video_file WHERE lavoro_id=%s AND tipo='anteprima' AND completo LIMIT 1",
                      (lav["id"],)).fetchone()
    mostra = {"tipo": "social", "post_id": pid, "titolo": lav.get("titolo"), "video": SV.url_file(us["id"]),
              "anteprima": SV.url_file(an["id"]) if an else None, "didascalia": testo, "reti": nomi, "quando": quando,
              "note": note}
    args = {"post_id": pid, "lavoro_id": lav["id"], "destinazioni": destinazioni, "file_id": us["id"], "reti": reti, "quando": q.isoformat() if q else None, "notte": notte,
            "didascalia": testo, "di_nuovo": di_nuovo, "prezzi": _prezzi(auto_post)}
    return args, riass, mostra


def _profili(conn, did, reti):
    profili = {}
    for rete in reti:
        acc = account(conn, did, rete)
        if not acc or not acc.get("account_id") or acc["stato"] != "attivo":
            raise D.Errore(f"Ricollega {NOMI[rete]} e riprova")
        profili[rete] = str(acc["account_id"])
    return profili


def conferma_post(conn, did: int, a: dict, adesso: datetime | None = None) -> dict:
    """Dopo il sì: il post diventa "programmato" con ESATTAMENTE didascalia, reti e ora confermate. Il worker lo pubblica."""
    adesso = (adesso or D.ora()).astimezone(D.ROMA)
    p = _post(conn, did, a.get("post_id"))
    if p["stato"] not in ("bozza", "errore"):
        raise D.Errore(f"quel post è già {FRASI_STATO.get(p['stato'], p['stato'])}")
    reti = reti_da(a.get("reti") or [])
    if not reti:
        raise D.Errore("mancano i social dove pubblicare")
    q = capisci_quando(a.get("quando"), adesso) if a.get("quando") else None
    notte = D.vero(a.get("notte"))
    if q is not None and q < adesso:
        q = None                                       # l'ora è arrivata mentre si confermava: subito
    controlla_quando(q, notte, adesso)
    testo = str(a.get("didascalia") or p.get("didascalia") or "")[:DIDASCALIA_MAX]
    gia = gia_sui_social(conn, did, p.get("file_id"), p.get("lavoro_id"), reti, p["id"])
    if gia and not D.vero(a.get("di_nuovo")):          # ondata 3: due bozze dello stesso video confermate una dopo l'altra
        raise D.Errore(_frase_gia(gia))
    profili = _profili(conn, did, reti)
    if a.get("destinazioni") != profili or p.get("file_id") != a.get("file_id"):
        raise D.Errore("Profilo o video cambiato. Riapri l’anteprima e conferma di nuovo.")
    esiti = _esiti(p)
    for rete, remoto in profili.items():
        precedente = esiti.get(rete) or {}
        if precedente.get("stato") == "pubblicato":
            continue
        if precedente.get("in_lavorazione") or precedente.get("da_verificare"):
            raise D.Errore(f"Verifica prima il video su {NOMI[rete]}. Non inviarlo due volte.")
        esiti[rete] = {"profilo": remoto, "stato": "programmato", **({"prezzi": a["prezzi"]} if isinstance(a.get("prezzi"), dict) else {})}
    r = conn.execute("UPDATE studio_social_post SET stato='programmato', esiti=%s, reti=%s, didascalia=%s, quando=COALESCE(%s, now()), notte=%s, "
                     "confermato_il=now(), azione_id=%s, tentativi=0, avvisato=false, aggiornato=now() "
                     "WHERE id=%s AND dealer_id=%s AND stato IN ('bozza','errore') AND file_id=%s "
                     "RETURNING id", (D.J(esiti), reti, testo, q, notte, D._intero(a.get("azione_id")), p["id"], did, p["file_id"])).fetchone()
    conn.commit()
    if not r:
        raise D.Errore("quel post è già stato confermato")
    nomi = [NOMI[x] for x in reti]
    return {"ok": True, "post_id": p["id"], "quando": frase_quando(q, adesso), "reti": nomi,
            "reti_frase": nomi[0] if len(nomi) == 1 else ", ".join(nomi[:-1]) + " e " + nomi[-1]}


def annulla_post(conn, did: int, a: dict) -> dict:
    p = _post(conn, did, a.get("post_id") or a.get("id"))
    if p["stato"] in ("pubblicato", "in_pubblicazione"):
        raise D.Errore("è già online (o sta uscendo): per toglierlo cancellalo dall'app del social")
    # 23/12: già consegnato a una piattaforma che lo sta elaborando: esce lo stesso, non si dice «annullato»
    partiti = [NOMI.get(r, r) for r, e in _esiti(p).items() if isinstance(e, dict) and (e.get("in_lavorazione") or e.get("invio"))]
    if partiti:
        raise D.Errore(f"l'ho già consegnato a {' e '.join(partiti)}, che lo sta pubblicando: per toglierlo cancellalo da lì")
    fatto = conn.execute("UPDATE studio_social_post SET stato='annullato', aggiornato=now() WHERE id=%s AND dealer_id=%s "
                         "AND stato NOT IN ('pubblicato','in_pubblicazione') RETURNING id", (p["id"], did)).fetchone()
    conn.commit()
    if not fatto:                                      # partito proprio adesso
        raise D.Errore("sta uscendo proprio adesso: per toglierlo cancellalo dall'app del social")
    return {"ok": True, "annullato": p["id"]}


def elimina_post(conn, did: int, a: dict) -> dict:
    p = _post(conn, did, a.get("id"))
    if p["stato"] in ("programmato", "in_pubblicazione"):
        raise D.Errore("prima annullalo")
    conn.execute("DELETE FROM studio_social_post WHERE id=%s AND dealer_id=%s", (p["id"], did))
    conn.commit()
    return {"ok": True, "eliminato": p["id"]}


def calendario(conn, did: int, a: dict | None = None) -> dict:
    righe = conn.execute("SELECT * FROM studio_social_post WHERE dealer_id=%s AND stato <> 'annullato' AND "
                         "(COALESCE(quando, creato) > now() - interval '45 days' OR stato IN ('bozza','programmato')) "
                         "ORDER BY COALESCE(quando, creato) DESC, id DESC LIMIT 60", (did,)).fetchall()
    return {"post": [vista_post(conn, dict(r)) for r in righe]}


# ================================================================== pubblicazione (nel worker)
def _meta_err(j: dict, cosa: str) -> D.Errore:
    e = (j.get("error") or {}) if isinstance(j.get("error"), dict) else {}
    msg = str(e.get("error_user_msg") or e.get("message") or "")[:160]
    return D.Errore(f"{cosa}: {msg}" if msg else cosa)


def pubblica_instagram(conn, acc: dict, p: dict, video: dict) -> dict:
    tok = token_di(conn, acc)
    g = f"{GRAFO}/{_ver()}"
    st, j = _post_form(f"{g}/{acc['account_id']}/media", {"media_type": "REELS", "video_url": video["url"],
                                                          "caption": p["didascalia"][:DIDASCALIA_MAX], "share_to_feed": "true",
                                                          "access_token": tok})
    if st != 200 or not j.get("id"):
        raise _meta_err(j, "Instagram non ha accettato il video")
    cid = j["id"]
    for _ in range(40):                                          # Meta: controllare per qualche minuto
        _st, s = _get(f"{g}/{cid}", {"fields": "status_code,status", "access_token": tok})
        sc = str(s.get("status_code") or "")
        if sc == "FINISHED":
            break
        if sc in ("ERROR", "EXPIRED"):
            raise D.Errore(f"Instagram non è riuscito a leggere il video ({str(s.get('status') or sc)[:80]})")
        DORMI(15)
    else:
        raise D.Errore("Instagram ci mette troppo a preparare il video: riprova")
    st, j = _post_form(f"{g}/{acc['account_id']}/media_publish", {"creation_id": cid, "access_token": tok})
    if st != 200 or not j.get("id"):
        raise _meta_err(j, "Instagram non ha pubblicato il video")
    _st, m = _get(f"{g}/{j['id']}", {"fields": "permalink", "access_token": tok})
    return {"id": j["id"], "url": m.get("permalink")}


def pubblica_facebook(conn, acc: dict, p: dict, video: dict) -> dict:
    tok = token_di(conn, acc)
    g = f"{GRAFO}/{_ver()}"
    st, j = _post_form(f"{g}/{acc['account_id']}/video_reels", {"upload_phase": "start", "access_token": tok})
    if st != 200 or not j.get("video_id"):
        raise _meta_err(j, "Facebook non ha accettato il video")
    vid = j["video_id"]
    st, b, _h = HTTP("POST", f"{RUPLOAD}/{_ver()}/{vid}", {"Authorization": f"OAuth {tok}", "file_url": video["url"]}, b"")
    if st != 200 or not _j(b).get("success"):
        raise D.Errore("Facebook non è riuscito a caricare il video")
    st, j = _post_form(f"{g}/{acc['account_id']}/video_reels", {"upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
                                                                "description": p["didascalia"][:DIDASCALIA_MAX], "access_token": tok})
    if st != 200 or not j.get("success", True):
        raise _meta_err(j, "Facebook non ha pubblicato il video")
    return {"id": vid, "url": f"https://www.facebook.com/reel/{vid}"}


def pubblica_tiktok(conn, acc: dict, p: dict, video: dict) -> dict:
    tok = token_di(conn, acc)
    st, ci = _post_json(f"{TIKTOK}/v2/post/publish/creator_info/query/", {}, tok)
    opzioni = (ci.get("data") or {}).get("privacy_level_options") or []
    if st != 200 or not opzioni:
        raise D.Errore("TikTok non risponde: riprova più tardi")
    privacy = "PUBLIC_TO_EVERYONE" if approvata("tiktok") and "PUBLIC_TO_EVERYONE" in opzioni else (
        "SELF_ONLY" if "SELF_ONLY" in opzioni else opzioni[0])
    dati = video["byte"]()
    n = len(dati)
    pezzo = n if n <= 64 * 1024 * 1024 else 10 * 1024 * 1024
    quanti = max(1, n // pezzo)
    st, j = _post_json(f"{TIKTOK}/v2/post/publish/video/init/", {
        "post_info": {"title": p["didascalia"][:DIDASCALIA_MAX], "privacy_level": privacy, "disable_comment": False,
                      "disable_duet": False, "disable_stitch": False, "is_aigc": False},
        "source_info": {"source": "FILE_UPLOAD", "video_size": n, "chunk_size": pezzo, "total_chunk_count": quanti}}, tok)
    d = j.get("data") or {}
    if st != 200 or not d.get("upload_url"):
        codice = str((j.get("error") or {}).get("code") or st)
        if "spam_risk" in codice:
            raise D.Errore("TikTok dice che oggi hai già pubblicato troppo: riprova domani")
        raise D.Errore(f"TikTok non ha accettato il video ({codice[:60]})")
    for k in range(quanti):
        a = k * pezzo
        b = n if k == quanti - 1 else a + pezzo
        st, _b, _h = HTTP("PUT", d["upload_url"], {"Content-Type": "video/mp4", "Content-Length": str(b - a),
                                                    "Content-Range": f"bytes {a}-{b - 1}/{n}"}, dati[a:b])
        if st not in (200, 201, 206):
            raise D.Errore("TikTok non ha ricevuto il video")
    pid = d.get("publish_id")
    if not pid:
        raise D.Errore("TikTok non ha restituito un riferimento. Controlla il profilo.")
    return _esito_tiktok(acc, tok, pid, privacy != "PUBLIC_TO_EVERYONE")


def _esito_tiktok(acc, tok, pid, privato):
    try:
        _st, s = _post_json(f"{TIKTOK}/v2/post/publish/status/fetch/", {"publish_id": pid}, tok)
    except (OSError, ValueError):
        s = {}  # Upload accettato: si ripete solo il controllo, mai il caricamento.
    sd = s.get("data") or {}
    if sd.get("status") == "PUBLISH_COMPLETE":
        ids = sd.get("publicaly_available_post_id") or sd.get("publicly_available_post_id") or []
        vid = str(ids[0]) if ids else None
        nome = str(acc.get("nome") or "").lstrip("@")
        return {"id": vid, "publish_id": pid, "privato": privato,
                "url": f"https://www.tiktok.com/@{nome}/video/{vid}" if vid and nome else None}
    if sd.get("status") == "FAILED":
        raise D.Errore(f"TikTok non ha pubblicato il video ({str(sd.get('fail_reason') or '')[:60]})")
    return {"id": None, "publish_id": pid, "privato": privato, "in_lavorazione": True}


def pubblica_youtube(conn, acc: dict, p: dict, video: dict) -> dict:
    tok = token_di(conn, acc)
    dati = video["byte"]()
    prima = (p["didascalia"].splitlines() or [""])[0]
    titolo = re.sub(r"[<>]", "", (p.get("titolo") or prima or "Video"))[:88].strip() + " #Shorts"
    meta = {"snippet": {"title": titolo[:100], "description": re.sub(r"[<>]", "", p["didascalia"])[:5000], "categoryId": "2",
                        "defaultLanguage": "it"},
            "status": {"privacyStatus": "public" if approvata("youtube") else "private", "selfDeclaredMadeForKids": False}}
    st, b, h = HTTP("POST", f"{YT_UPLOAD}?uploadType=resumable&part=snippet,status",
                    {"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8",
                     "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(len(dati))}, json.dumps(meta).encode())
    dove = {k.lower(): v for k, v in (h or {}).items()}.get("location")
    if st != 200 or not dove or not str(dove).startswith("https://"):
        if st == 403 and b"quota" in (b or b"").lower():
            raise D.Errore("YouTube: limite di caricamenti di oggi raggiunto, riprova domani")
        raise D.Errore("YouTube non ha accettato il video")
    st, b, _h = HTTP("PUT", dove, {"Authorization": f"Bearer {tok}", "Content-Type": "video/mp4", "Content-Length": str(len(dati))}, dati)
    j = _j(b)
    if st not in (200, 201) or not j.get("id"):
        raise D.Errore("YouTube non ha ricevuto il video")
    return {"id": j["id"], "url": f"https://www.youtube.com/shorts/{j['id']}", "privato": not approvata("youtube")}


PUBBLICA = {"instagram": pubblica_instagram, "facebook": pubblica_facebook, "tiktok": pubblica_tiktok, "youtube": pubblica_youtube}


# 15/12 (produzione: «pubblica il video su YouTube» falliva ogni volta con "manca la chiave di cifratura della posta"):
# i post li prendeva il worker dei video, che la chiave dei token (POSTA_CHIAVE) non ce l'ha. Ora il giro gira nel
# SITO (avvia_nel_sito, in fondo al giro), e un processo senza la chiave non prende né brucia più nessun post.
ERRORI_CHIAVE = ("POSTA_CHIAVE", "chiave di cifratura")
_detto: dict = {}


def chiave_presente() -> bool:
    """La chiave dei token c'è in QUESTO processo? (stessa misura di studio_posta.Cifra)"""
    return len(os.environ.get("POSTA_CHIAVE") or "") >= 16


class _SenzaChiave(Exception):
    """Il token non si può aprire perché a questo processo manca la chiave: il post non è sbagliato, va lasciato a
    chi la chiave ce l'ha."""

PRENDI_SQL = ("UPDATE studio_social_post SET stato='in_pubblicazione', tentativi=tentativi+1, aggiornato=now() WHERE id IN ("
              "SELECT id FROM studio_social_post WHERE confermato_il IS NOT NULL AND tentativi < 3 AND ("
              "(stato='programmato' AND quando <= now()) OR (stato='in_pubblicazione' AND aggiornato < now() - interval '30 minutes')) "
              "ORDER BY quando, id LIMIT %s FOR UPDATE SKIP LOCKED) RETURNING *")


def pubblica_post(connetti, p: dict, adesso: datetime | None = None) -> dict:
    """Pubblica un post già confermato su ogni rete non ancora fatta. Gli esiti si salvano rete per rete (un riavvio non
    ripubblica due volte)."""
    from . import studio_video as SV
    adesso = (adesso or D.ora()).astimezone(D.ROMA)
    did, pid = p["dealer_id"], p["id"]
    q = D.dt(p.get("quando"))
    if not p.get("confermato_il"):                         # mai senza il sì (difesa in più: la query lo esclude già)
        with connetti() as conn:
            conn.execute("UPDATE studio_social_post SET stato='bozza' WHERE id=%s", (pid,))
            conn.commit()
        return {"ok": False, "motivo": "non confermato"}
    verifica = (_esiti(p).get("tiktok") or {}).get("in_lavorazione")
    if not verifica and not p.get("notte") and D.in_silenzio(adesso) and (
            q is None or adesso - q > timedelta(minutes=GRAZIA_MIN) or D.in_silenzio(q)):
        nuovo = D.fine_silenzio(adesso)                     # il worker era fermo: niente post di notte, si va alle 8
        with connetti() as conn:
            conn.execute("UPDATE studio_social_post SET stato='programmato', quando=%s, tentativi=GREATEST(tentativi-1,0) WHERE id=%s",
                         (nuovo, pid))
            conn.commit()
        return {"ok": False, "rimandato": nuovo.isoformat()}
    esiti = _esiti(p)
    with connetti() as conn:
        f = SV.file_del_salone(conn, did, p.get("file_id"), ("uscita",)) if p.get("file_id") else None
    if not f:
        # Una copia già accettata non richiede più il file per il controllo remoto.
        for r in _reti_post(p):
            precedente = esiti.get(r) or {}
            if precedente.get("stato") not in ("pubblicato", "errore") and not precedente.get("in_lavorazione"):
                esiti[r] = {"stato": "errore", "errore": "il video non c'è più"}
    senza_chiave = False
    for rete in _reti_post(p):
        if (esiti.get(rete) or {}).get("stato") in ("pubblicato", "errore"):
            continue
        with connetti() as conn:
            acc = account(conn, did, rete)
            prima = esiti.get(rete) or {}
            try:
                if not acc:
                    raise D.Errore(f"{NOMI[rete]} non è collegato")
                if acc["stato"] != "attivo":            # ondata 3: token scaduto/revocato diceva "non è collegato"
                    raise D.Errore(f"{NOMI[rete]} va ricollegato (accesso scaduto o revocato): apri la sezione Social")
                if not prima.get("profilo") or prima["profilo"] != str(acc.get("account_id")):
                    raise D.Errore("Destinazione cambiata o precedente a Connect. Controlla e riconferma.")
                try:
                    tok_acc = _cifra().togli(acc.get("token")) or {}
                except D.Errore:
                    if not chiave_presente():           # 15/12: manca la chiave QUI, non è un errore del post
                        raise _SenzaChiave() from None
                    raise
                if _zernio().e_zernio(tok_acc) and prima.get("in_lavorazione") and prima.get("zernio_post"):
                    res = _zernio().esito(prima["zernio_post"], rete)          # 14/12: si segue solo l'esito
                elif rete == "tiktok" and prima.get("in_lavorazione") and prima.get("publish_id"):
                    res = _esito_tiktok(acc, token_di(conn, acc), prima["publish_id"], prima["privato"])
                elif prima.get("in_lavorazione") or prima.get("invio"):
                    # "invio": il processo è morto a metà della consegna, forse è uscito: rimandarlo lo farebbe uscire doppio
                    res = {"da_verificare": True, "errore": f"Verifica il post su {NOMI[rete]} prima di riprovare."}
                else:
                    fid = f["id"]
                    video = {"url": _base_url() + SV.url_file(fid),
                             "byte": (lambda c=conn, i=fid: SV.leggi_file(c, i)), "nome": f["nome"]}
                    if p.get("auto_id") and not conn.execute(
                            "SELECT id FROM gestionale_auto WHERE dealer_id=%s AND id=%s AND stato <> 'venduta'",
                            (did, p["auto_id"])).fetchone():
                        raise D.Errore("Auto venduta o non più disponibile. Pubblicazione sospesa.")
                    lav_ = conn.execute("SELECT * FROM studio_video_lavori WHERE id=%s AND dealer_id=%s", (p["lavoro_id"], did)
                                        ).fetchone() if p.get("lavoro_id") else None
                    if _venduta(conn, did, dict(lav_) if lav_ else None):
                        raise D.Errore("Un'auto del video è venduta o non più disponibile. Pubblicazione sospesa.")
                    cambiato = _prezzo_cambiato(conn, did, p, prima.get("prezzi"))
                    if cambiato:
                        raise D.Errore(cambiato)
                    esiti[rete] = {**prima, "invio": True}
                    conn.execute("UPDATE studio_social_post SET esiti=%s, aggiornato=now() WHERE id=%s", (D.J(esiti), pid))
                    conn.commit()
                    res = (_zernio().pubblica(conn, acc, rete, p, video) if _zernio().e_zernio(tok_acc)
                           else PUBBLICA[rete](conn, acc, p, video))
                if res.get("in_lavorazione"):
                    res["controlli"] = prima.get("controlli", 0) + 1
                    if res["controlli"] >= 60:
                        res.update(in_lavorazione=False, da_verificare=True,
                                   errore=f"Verifica l’esito su {NOMI[rete]} prima di procedere.")
                stato = "in_lavorazione" if res.get("in_lavorazione") else "pubblicato"
                if res.get("da_verificare"):
                    stato = "errore"
                esiti[rete] = {"stato": stato, "profilo": prima["profilo"], **{k: v for k, v in res.items() if v is not None},
                               "il": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            except _SenzaChiave:
                conn.rollback()                         # l'esito della rete resta com'era (profilo confermato compreso)
                senza_chiave = True
                break
            except D.Errore as e:
                conn.rollback()
                esiti[rete] = {"stato": "errore", "errore": str(e)[:200], **({"prezzi": prima["prezzi"]} if prima.get("prezzi") else {})}
            except Exception as e:
                conn.rollback()
                log.warning("SOCIAL pubblica %s post %s: %s %s", rete, pid, type(e).__name__, str(e)[:200])
                esiti[rete] = {"stato": "errore", "errore": "problema tecnico: riprova"}
            conn.execute("UPDATE studio_social_post SET esiti=%s, aggiornato=now() WHERE id=%s", (D.J(esiti), pid))
            conn.commit()
    if senza_chiave:                                    # 15/12: niente errore e niente tentativo consumato
        with connetti() as conn:
            conn.execute("UPDATE studio_social_post SET stato='programmato', tentativi=GREATEST(tentativi-1,0), aggiornato=now() "
                         "WHERE id=%s AND stato='in_pubblicazione'", (pid,))
            conn.commit()
        if not _detto.get("post"):
            _detto["post"] = True
            log.warning("SOCIAL post %s lasciato in coda: a questo processo manca la chiave dei token (lo pubblica il sito)", pid)
        return {"ok": False, "senza_chiave": True}
    if any((esiti.get(r) or {}).get("in_lavorazione") for r in _reti_post(p)):     # TikTok o Zernio: si ricontrolla
        with connetti() as conn:
            conn.execute("UPDATE studio_social_post SET stato='programmato', quando=now()+interval '1 minute', "
                         "tentativi=0, aggiornato=now() WHERE id=%s", (pid,))
            conn.commit()
        return {"ok": False, "esiti": esiti}
    tutti = all((esiti.get(r) or {}).get("stato") == "pubblicato" for r in _reti_post(p))
    with connetti() as conn:
        conn.execute("UPDATE studio_social_post SET stato=%s, esiti=%s, avvisato=false, aggiornato=now() WHERE id=%s",
                     ("pubblicato" if tutti else "errore", D.J(esiti), pid))
        conn.commit()
    log.warning("SOCIAL post %s salone %s: %s", pid, did, "pubblicato" if tutti else "errore")
    return {"ok": tutti, "esiti": esiti}


def giro_pubblicazioni(connetti, adesso: datetime | None = None, limite: int = 3) -> dict:
    """Un giro del worker: i post confermati arrivati all'ora, poi qualche statistica da aggiornare.
    15/12: senza la chiave dei token (worker dei video) non si prende nulla: i post restano al sito, che la chiave ce l'ha."""
    if not chiave_presente():
        if not _detto.get("giro"):
            _detto["giro"] = True
            log.info("SOCIAL giro fermo in questo processo: manca la chiave dei token, i post li pubblica il sito")
        return {"presi": 0, "pubblicati": 0, "statistiche": 0, "senza_chiave": True}
    with connetti() as conn:
        righe = [dict(r) for r in conn.execute(PRENDI_SQL, (limite,)).fetchall()]
        conn.commit()
    fatti = [pubblica_post(connetti, r, adesso) for r in righe]
    agg = 0
    try:
        with connetti() as conn:
            vecchi = conn.execute("SELECT * FROM studio_social_post WHERE stato='pubblicato' AND aggiornato > now() - interval '30 days' "
                                  "AND (stat_il IS NULL OR stat_il < now() - interval '6 hours') ORDER BY stat_il NULLS FIRST LIMIT 2"
                                  ).fetchall()
            for r in vecchi:
                aggiorna_statistiche(conn, dict(r))
                agg += 1
    except Exception as e:
        log.info("SOCIAL statistiche: %s", type(e).__name__)
    return {"presi": len(fatti), "pubblicati": sum(1 for x in fatti if x.get("ok")), "statistiche": agg}


# ================================================================== il giro nel sito (15/12)
ATTESA_AVVIO_S = 30          # il sito risponde prima; poi un giro ogni GIRO_S (come il filo del worker dei video)
GIRO_S = 10
_filo_sito: dict = {}


def _errore_di_chiave(e) -> bool:
    return isinstance(e, dict) and e.get("stato") == "errore" and any(x in str(e.get("errore") or "") for x in ERRORI_CHIAVE)


def riprendi_senza_chiave(connetti) -> int:
    """I post confermati nelle ultime 24 ore e falliti SOLO perché il worker non aveva la chiave tornano in coda, una
    volta (dopo la ripresa quell'errore non c'è più). Non si toccano: le reti già uscite, gli altri errori, i post da
    verificare, le destinazioni non confermate (il profilo si rilegge dal sì del titolare) e i doppioni dello stesso
    video (riparte solo la richiesta più recente)."""
    if not chiave_presente():
        return 0
    n = 0
    with connetti() as conn:
        righe = [dict(r) for r in conn.execute(
            "SELECT * FROM studio_social_post WHERE stato='errore' AND confermato_il > now() - interval '24 hours' "
            "AND (esiti::text LIKE %s OR esiti::text LIKE %s) ORDER BY confermato_il DESC, id DESC LIMIT 50",
            tuple(f"%{x}%" for x in ERRORI_CHIAVE)).fetchall()]
        for p in righe:
            esiti = _esiti(p)
            rotte = [r for r in _reti_post(p) if (esiti.get(r) or {}).get("stato") != "pubblicato"]
            if not rotte or not all(_errore_di_chiave(esiti.get(r)) for r in rotte) or not p.get("azione_id"):
                continue
            az = conn.execute("SELECT argomenti FROM studio_azioni WHERE id=%s AND dealer_id=%s",
                              (p["azione_id"], p["dealer_id"])).fetchone()
            arg = (az or {}).get("argomenti") if az else None
            if isinstance(arg, str):
                try:
                    arg = json.loads(arg)
                except ValueError:
                    arg = None
            dest = (arg or {}).get("destinazioni") if isinstance(arg, dict) else None
            if not isinstance(dest, dict) or any(not dest.get(r) for r in rotte):
                continue                                   # senza la destinazione confermata serve di nuovo il sì
            if gia_sui_social(conn, p["dealer_id"], p.get("file_id"), p.get("lavoro_id"), rotte, p["id"]):
                continue                                   # lo stesso video è già uscito o sta uscendo con un altro post
            dopo = conn.execute("SELECT reti FROM studio_social_post WHERE dealer_id=%s AND id > %s AND (file_id = %s OR lavoro_id = %s) "
                                "AND stato IN ('programmato','in_pubblicazione','pubblicato','errore')",
                                (p["dealer_id"], p["id"], int(p.get("file_id") or 0), int(p.get("lavoro_id") or 0))).fetchall()
            if any(set(_reti_post(dict(x))) & set(rotte) for x in dopo):
                continue                                   # il titolare l'ha richiesto di nuovo dopo: vale l'ultima richiesta
            for r in rotte:
                esiti[r] = {"profilo": str(dest[r]), "stato": "programmato"}
            fatto = conn.execute("UPDATE studio_social_post SET stato='programmato', esiti=%s, tentativi=0, avvisato=false, "
                                 "aggiornato=now() WHERE id=%s AND stato='errore' RETURNING id", (D.J(esiti), p["id"])).fetchone()
            conn.commit()
            n += 1 if fatto else 0
    return n


def _giro_sito(ev, connetti) -> None:
    """Il filo del sito: come _filo_social del worker dei video, ma dove ci sono le chiavi. Non solleva mai."""
    ev.wait(ATTESA_AVVIO_S)
    ripresi = False
    while not ev.is_set():
        try:
            if not ripresi and chiave_presente():
                ripresi = True                              # una volta sola per avvio, anche se non riesce
                n = riprendi_senza_chiave(connetti)
                if n:
                    log.warning("SOCIAL ripresi %s post falliti per la chiave mancante nel worker", n)
            risultato = giro_pubblicazioni(connetti)
            if risultato["presi"] >= 3 and not ev.is_set():
                continue
        except Exception as e:
            log.warning("SOCIAL giro nel sito non riuscito: %s %s", type(e).__name__, str(e)[:200])
        ev.wait(GIRO_S)


def avvia_nel_sito(connetti=None) -> bool:
    """15/12: il giro delle pubblicazioni nel processo del SITO (ha POSTA_CHIAVE e le chiavi delle piattaforme; il
    worker dei video no). Solo con il database vero, mai nei test (pytest), una volta sola per processo. Più processi
    non pubblicano due volte: PRENDI_SQL prende con FOR UPDATE SKIP LOCKED."""
    if not os.environ.get("DATABASE_URL") or os.environ.get("PYTEST_CURRENT_TEST") or _filo_sito.get("t"):
        return False
    if connetti is None:
        from ..db import connect as connetti
    import threading
    _filo_sito["ev"] = threading.Event()
    _filo_sito["t"] = threading.Thread(target=_giro_sito, args=(_filo_sito["ev"], connetti), daemon=True, name="studio-social-sito")
    _filo_sito["t"].start()
    return True


# ================================================================== statistiche
def _num(v) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def stat_instagram(conn, acc, es) -> dict:
    tok = token_di(conn, acc)
    st, j = _get(f"{GRAFO}/{_ver()}/{es['id']}/insights", {"metric": "views,reach,likes,comments,shares,saved", "access_token": tok})
    out = {}
    for m in j.get("data") or []:
        v = (m.get("values") or [{}])[0].get("value") if m.get("values") else (m.get("total_value") or {}).get("value")
        out[m.get("name")] = _num(v)
    return {"visualizzazioni": out.get("views"), "persone": out.get("reach"), "mi_piace": out.get("likes"),
            "commenti": out.get("comments"), "condivisioni": out.get("shares"), "salvati": out.get("saved")}


def stat_facebook(conn, acc, es) -> dict:
    tok = token_di(conn, acc)
    _st, j = _get(f"{GRAFO}/{_ver()}/{es['id']}/video_insights", {"access_token": tok})
    out = {}
    for m in j.get("data") or []:
        v = (m.get("values") or [{}])[0].get("value")
        out[m.get("name")] = v
    reaz = out.get("post_video_likes_by_reaction_type")
    return {"visualizzazioni": _num(out.get("blue_reels_play_count")), "persone": _num(out.get("post_impressions_unique")),
            "mi_piace": sum(_num(x) or 0 for x in reaz.values()) if isinstance(reaz, dict) else _num(reaz)}


def stat_tiktok(conn, acc, es) -> dict:
    if not es.get("id"):
        return {}
    tok = token_di(conn, acc)
    _st, j = _post_json(f"{TIKTOK}/v2/video/query/?fields=id,view_count,like_count,comment_count,share_count",
                        {"filters": {"video_ids": [es["id"]]}}, tok)
    v = ((j.get("data") or {}).get("videos") or [{}])[0]
    return {"visualizzazioni": _num(v.get("view_count")), "mi_piace": _num(v.get("like_count")),
            "commenti": _num(v.get("comment_count")), "condivisioni": _num(v.get("share_count"))}


def stat_youtube(conn, acc, es) -> dict:
    tok = token_di(conn, acc)
    _st, j = _get(f"{YT}/videos", {"part": "statistics", "id": es["id"]}, tok)
    s = ((j.get("items") or [{}])[0]).get("statistics") or {}
    return {"visualizzazioni": _num(s.get("viewCount")), "mi_piace": _num(s.get("likeCount")), "commenti": _num(s.get("commentCount"))}


STATISTICHE = {"instagram": stat_instagram, "facebook": stat_facebook, "tiktok": stat_tiktok, "youtube": stat_youtube}


def aggiorna_statistiche(conn, p: dict) -> dict:
    did = p["dealer_id"]
    out = {}
    for rete, es in _esiti(p).items():
        if es.get("stato") != "pubblicato" or not es.get("id") or rete not in STATISTICHE:
            continue
        acc = account(conn, did, rete)
        if not acc:
            continue
        try:
            out[rete] = {k: v for k, v in STATISTICHE[rete](conn, acc, es).items() if v is not None}
        except D.Errore:
            conn.rollback()
        except Exception as e:
            conn.rollback()
            log.info("SOCIAL statistiche %s: %s", rete, type(e).__name__)
    vecchie = p.get("statistiche") or {}
    if isinstance(vecchie, str):
        try:
            vecchie = json.loads(vecchie)
        except ValueError:
            vecchie = {}
    tutte = {**(vecchie if isinstance(vecchie, dict) else {}), **out}
    conn.execute("UPDATE studio_social_post SET statistiche=%s, stat_il=now() WHERE id=%s AND dealer_id=%s", (D.J(tutte), p["id"], did))
    conn.commit()
    return tutte


def _n_it(n) -> str:
    return f"{int(n):,}".replace(",", ".")


def frase_statistiche(titolo: str, stat: dict) -> str:
    parti = []
    for rete in RETI:
        s = stat.get(rete) or {}
        pezzi = []
        for k, uno, tanti in (("visualizzazioni", "visualizzazione", "visualizzazioni"), ("mi_piace", "mi piace", "mi piace"),
                              ("commenti", "commento", "commenti"), ("condivisioni", "condivisione", "condivisioni"),
                              ("salvati", "salvataggio", "salvataggi")):
            if s.get(k) is not None:
                pezzi.append(f"{_n_it(s[k])} {uno if s[k] == 1 else tanti}")
        if pezzi:
            parti.append(f"su {NOMI[rete]} " + ", ".join(pezzi))
    if not parti:
        return f"Del video «{titolo}» le piattaforme non danno ancora i numeri: riprova tra qualche ora."
    return f"Il video «{titolo}»: " + "; ".join(parti) + "."


def statistiche(conn, did: int, a: dict) -> dict:
    """Com'è andato un post (predefinito: l'ultimo pubblicato). Numeri presi adesso dalle piattaforme se si può."""
    if a.get("post_id"):
        p = _post(conn, did, a["post_id"])
    else:
        r = conn.execute("SELECT * FROM studio_social_post p WHERE dealer_id=%s AND stato IN ('pubblicato','errore') AND EXISTS "
                         "(SELECT 1 FROM jsonb_each(p.esiti) e WHERE e.value->>'stato'='pubblicato') "
                         "ORDER BY aggiornato DESC, id DESC LIMIT 1", (did,)).fetchone()
        if not r:
            return {"ok": False, "motivo": "non hai ancora pubblicato video dai social collegati"}
        p = dict(r)
    stat = aggiorna_statistiche(conn, p)
    titolo = p.get("titolo") or "video"
    return {"ok": True, "post_id": p["id"], "titolo": titolo, "statistiche": {NOMI[k]: v for k, v in stat.items() if k in NOMI},
            "link": [v.get("url") for v in _esiti(p).values() if isinstance(v, dict) and v.get("url")],
            "frase": frase_statistiche(titolo, stat)}


# ================================================================== pagina
def pagina(conn, did: int, a: dict) -> dict:
    from . import studio_video_servizi as SVS
    from . import studio_video as SV
    pronti = [x for x in SV.lavori(conn, did, {"limite": 20})["lavori"] if x["stato"] == "pronto" and x["uscite"]]
    con = collegati(conn, did)
    reti = []
    for r in RETI:
        f = FORNITORE[r]
        reti.append({"rete": r, "nome": NOMI[r], "fornitore": f, "collegato": con.get(r), "disponibile": disponibile(f),
                     "approvata": not esce_privato(conn, did, r) if con.get(r) else approvata(r)})
    return {"reti": reti, "servizi": SVS.schede(), "video": pronti[:12], **calendario(conn, did),
            "regole": {"notte_da": D.SILENZIO_DA, "notte_a": D.SILENZIO_A}}


def _prepara_pagina(conn, did: int, a: dict) -> dict:
    """Tasto "Controlla e pubblica" della pagina: stesso giro dell'assistente (azione in attesa del sì)."""
    from . import studio_cervello as C
    out = C.prepara_azione(conn, did, "pubblica_social", a)
    if out.get("errore"):
        raise D.Errore(out["errore"])
    out.pop("argomenti", None)
    return {"ok": True, "azione": {"id": out["azione_id"], "riassunto": out["riassunto"], "mostra": out.get("mostra")}}


def _didascalia_api(conn, did: int, a: dict) -> dict:
    lav, _us = _video(conn, did, a)
    return {"didascalia": didascalia(conn, did, _auto_del_lavoro(conn, did, lav), lav.get("titolo"))}


def _statistiche_api(conn, did: int, a: dict) -> dict:
    return statistiche(conn, did, {"post_id": a.get("id")})


# ================================================================== assistente
_S, _I, _B = "string", "integer", "boolean"
_RETI_ENUM = {"type": "array", "items": {"type": _S, "enum": list(RETI)}, "description": "dove pubblicare (vuoto: tutti i collegati)"}
STRUMENTI = [
    ("video_vetrina", "Video di più auto dello stock insieme (es. 'le 5 auto nuove della settimana'): 2 foto per auto con "
     "marca, modello, anno e prezzo veri, musica nostra, voce e sottotitoli se chiesti. Va in coda nella sezione Video.",
     {"quante": {"type": _I, "description": "quante auto (2-6), predefinito 5"},
      "giorni": {"type": _I, "description": "auto arrivate negli ultimi N giorni (predefinito 7)"},
      "auto_ids": {"type": "array", "items": {"type": _I}, "description": "auto scelte dal titolare (se le nomina)"},
      "musica": {"type": _B}, "sottotitoli": {"type": _B}, "voce": {"type": _B}, "titolo": {"type": _S}}, [], False),
    ("sottotitoli_video", "Mette i sottotitoli automatici (italiano) a un video: l'ultimo caricato se non dice quale. Usa "
     "Submagic se il salone l'ha attivato, altrimenti il nostro motore.",
     {"file_id": {"type": _I, "description": "id del video caricato o fatto"}, "lavoro_id": {"type": _I}}, [], False),
    ("video_presentatore", "Video con un presentatore virtuale (avatar HeyGen) che descrive un'auto dello stock leggendo "
     "SOLO i suoi dati veri. Serve l'abbonamento HeyGen attivo.",
     {"auto_id": {"type": _I}, "testo": {"type": _S, "description": "marca/modello/targa se non sai l'id"},
      "testo_presentatore": {"type": _S, "description": "solo se il titolare detta lui le parole"}}, [], False),
    ("pubblica_social", "Pubblica (o programma) un video pronto su Instagram, Facebook, TikTok, YouTube. AZIONE IMPORTANTE: "
     "mostra anteprima, didascalia, dove e quando e chiede conferma ogni volta. Mai tra le 22 e le 8 salvo richiesta esplicita.",
     {"lavoro_id": {"type": _I, "description": "id del video (vuoto: l'ultimo pronto)"}, "post_id": {"type": _I},
      "reti": _RETI_ENUM, "quando": {"type": _S, "description": "come lo dice il titolare: 'subito', 'stasera alle 19', 'domani alle 9'"},
      "didascalia": {"type": _S, "description": "solo se il titolare la detta o la cambia"},
      "notte": {"type": _B, "description": "true SOLO se chiede esplicitamente di pubblicare tra le 22 e le 8"},
      "di_nuovo": {"type": _B, "description": "true SOLO se chiede esplicitamente di ripubblicare un video già uscito o programmato"}}, [], True),
    ("calendario_social", "I post: bozze, programmati (con ora), pubblicati, non riusciti.", {}, [], False),
    ("statistiche_social", "Com'è andato un post pubblicato (visualizzazioni, mi piace, commenti): l'ultimo se non dice quale.",
     {"post_id": {"type": _I}}, [], False),
    ("annulla_post", "Annulla un post programmato (non ancora uscito).", {"post_id": {"type": _I}}, ["post_id"], False),
    ("collega_social", "Dice quali social sono collegati e come collegare gli altri (dalla sezione Social, accesso ufficiale "
     "della piattaforma, mai password).", {}, [], False),
]


def _g_vetrina(conn, user, a):
    from . import studio_segui_video as SGV
    from . import studio_video as SV
    did = user["id"]
    ids = [D._intero(x) for x in (a.get("auto_ids") or []) if D._intero(x)]
    if not ids:
        n = max(2, min(D._intero(a.get("quante")) or 5, SV.VETRINA_MAX))
        g = max(1, min(D._intero(a.get("giorni")) or 7, 90))
        righe = conn.execute("SELECT a.id FROM gestionale_auto a WHERE a.dealer_id=%s AND a.stato='in_vendita' AND EXISTS "
                             "(SELECT 1 FROM gestionale_foto f WHERE f.auto_id=a.id) AND (a.creato > now() - make_interval(days => %s) "
                             "OR a.in_stock_dal > current_date - %s) ORDER BY a.in_stock_dal DESC, a.creato DESC, a.id DESC LIMIT %s",
                             (did, g, g, n)).fetchall()
        ids = [r["id"] for r in righe]
        if len(ids) < 2:
            raise D.Errore(f"negli ultimi {g} giorni sono arrivate {len(ids)} auto con le foto: per questo video ne servono almeno 2")
    out = SV.crea_lavoro(conn, did, {"tipo": "auto", "vetrina": ids, "musica": a.get("musica", True), "voce": a.get("voce"),
                                     "sottotitoli": a.get("sottotitoli"), "titolo": a.get("titolo") or "Le novità della settimana",
                                     "formati": "9:16"})
    return {**SGV.segui(did, out), "auto": len(ids)}      # 15/12: in chat la rotellina, poi «pronto» / «non riuscito»


def _g_sottotitoli(conn, user, a):
    from . import studio_segui_video as SGV
    from . import studio_video as SV
    from . import studio_video_servizi as SVS
    did = user["id"]
    fid = D._intero(a.get("file_id"))
    if not fid and a.get("lavoro_id"):
        r = conn.execute("SELECT id FROM studio_video_file WHERE dealer_id=%s AND lavoro_id=%s AND tipo='uscita' AND completo "
                         "ORDER BY (formato='9:16') DESC, id LIMIT 1", (did, D._intero(a["lavoro_id"]))).fetchone()
        fid = r["id"] if r else None
    if not fid:
        cl = SV.recenti_clip(conn, did)
        fid = cl[-1]["id"] if cl else None
    if not fid:
        raise D.Errore("carica prima il video nella sezione Video (o dimmi quale)")
    serv = SVS.per("sottotitoli")
    f = SV.file_del_salone(conn, did, fid, ("clip", "uscita"))
    if not f:
        raise D.Errore("quel video non c'è più (o non è tuo)")
    if serv:
        return SGV.segui(did, SV.crea_lavoro(conn, did, {"tipo": "clip", "servizio": serv.nome, "file_id": fid,
                                                         "sottotitoli": True}))
    if f["tipo"] != "clip":
        raise D.Errore("i sottotitoli automatici sui video già fatti servono Submagic (non attivo): ai video delle auto li "
                       "metto con la voce fuori campo, rifacendo il video con «voce e sottotitoli»")
    return SGV.segui(did, SV.crea_lavoro(conn, did, {"tipo": "clip", "clip": [fid], "sottotitoli": True,
                                                     "richiesta": "metti i sottotitoli"}))


def _g_presentatore(conn, user, a):
    from . import studio_segui_video as SGV
    from . import studio_video as SV
    did = user["id"]
    return SGV.segui(did, SV.crea_lavoro(conn, did, {"tipo": "avatar", "auto_id": a.get("auto_id"), "testo": a.get("testo"),
                                                     "testo_presentatore": a.get("testo_presentatore")}))


def _g_calendario(conn, user, a):
    el = calendario(conn, user["id"])["post"]
    return {"post": [{k: x.get(k) for k in ("id", "titolo", "stato_frase", "quando_frase", "reti")} |
                     {"errori": {r: e.get("errore") for r, e in x["esiti"].items() if e.get("errore")}} for x in el[:15]]}


def _g_collega(conn, user, a):
    con = collegati(conn, user["id"])
    out = {"collegati": {NOMI[r]: v.get("nome") for r, v in con.items() if v["stato"] == "attivo"},
           "da_ricollegare": [NOMI[r] for r, v in con.items() if v["stato"] != "attivo"],
           "non_attivi_sul_server": [n for f, n in (("meta", "Instagram e Facebook"), ("tiktok", "TikTok"), ("google", "YouTube"))
                                     if not disponibile(f)],
           "link": "/studio#social", "istruzioni": "apri la sezione Social e tocca Collega: si entra con l'accesso ufficiale "
                                                   "della piattaforma, io non vedo mai la password"}
    return out


def leggi_post_per_chat(conn, did: int, pid: int):
    """Lo stato di un post per segui_in_chat: None/stringa = ancora in corso, (testo, extra) = finito."""
    p = conn.execute("SELECT titolo, stato, esiti, reti FROM studio_social_post WHERE id=%s AND dealer_id=%s", (pid, did)).fetchone()
    if not p:
        return "La pubblicazione non c'è più: chiedimelo di nuovo.", {}
    p = dict(p)
    t, es = (p.get("titolo") or "video"), _esiti(p)
    if p["stato"] in ("annullato", "bozza"):
        return f"La pubblicazione del video {t} è stata annullata.", {}
    if p["stato"] not in ("pubblicato", "errore"):
        fatte = [NOMI.get(r, r) for r in _reti_post(p) if (es.get(r) or {}).get("stato") == "pubblicato"]
        dove = ", ".join(NOMI.get(r, r) for r in _reti_post(p) if (es.get(r) or {}).get("stato") != "pubblicato")
        return ("pubblicazione · " + (f"{', '.join(fatte)} fatto, " if fatte else "") + f"carico su {dove or 'i social'}")
    ok = [r for r in _reti_post(p) if (es.get(r) or {}).get("stato") == "pubblicato"]
    no = [r for r in _reti_post(p) if (es.get(r) or {}).get("stato") == "errore"]
    pezzi, link = [], []
    if ok:
        pezzi.append(f"Il video {t} è online su {' e '.join(NOMI.get(r, r) for r in ok)}.")
        privati = [NOMI.get(r, r) for r in ok if (es.get(r) or {}).get("privato")]
        if privati:
            pezzi.append(f"Su {' e '.join(privati)} per ora è privato (lo vedi solo tu) finché la piattaforma non approva il collegamento.")
        for r in ok:
            u = (es.get(r) or {}).get("url")
            if isinstance(u, str) and u.startswith("https://"):
                link.append({"tipo": "link", "url": u, "testo": f"Apri su {NOMI.get(r, r)}"})
    if no:
        pezzi.append(("Non è uscito su " if ok else f"Il video {t} non è uscito su ")
                     + "; ".join(f"{NOMI.get(r, r)}: {str((es.get(r) or {}).get('errore') or 'problema tecnico')[:160]}" for r in no) + ".")
    return " ".join(pezzi) or f"Il video {t}: pubblicazione chiusa.", ({"link": link} if link else {})


def _g_pubblica(conn, user, a):
    out = conferma_post(conn, user["id"], a)
    # 15/12 (titolare: «quando finisce mi deve avvisare da solo»): un post che parte subito si segue dalla chat, con la
    # rotellina, finché è online o non è riuscito. Quelli programmati per dopo li annuncia l'avviso di Studio.
    if out.get("ok") and out.get("quando") == "subito":
        try:
            from . import studio_chat as CH
            did, pid = user["id"], out["post_id"]
            if CH.segui_in_chat(f"pubblico il video su {out.get('reti_frase') or 'i social'}",
                                lambda c, _d=did, _p=pid: leggi_post_per_chat(c, _d, _p)):
                out["in_chat"] = True
        except Exception as e:
            log.info("SOCIAL seguito in chat non partito: %s", type(e).__name__)
    return out


GESTORI = {
    "video_vetrina": _g_vetrina, "sottotitoli_video": _g_sottotitoli, "video_presentatore": _g_presentatore,
    "pubblica_social": _g_pubblica, "calendario_social": _g_calendario,
    "statistiche_social": lambda conn, user, a: statistiche(conn, user["id"], a),
    "annulla_post": lambda conn, user, a: annulla_post(conn, user["id"], a), "collega_social": _g_collega,
}


def _prepara(conn, did, a):
    args, riass, mostra = prepara_post(conn, did, a)
    return args, riass, mostra


PREPARA = {"pubblica_social": _prepara}
ESITO = {"pubblica_social": lambda out: (f"Fatto: lo pubblico {out.get('quando') or 'subito'} su {out.get('reti_frase') or 'i social'}. "
                                         + ("Qui sotto vedi come va: ti scrivo io appena è online o se non riesce."
                                            if out.get("in_chat") else "Ti avviso quando è online."))}
SEZIONE = {k: "social" for k in GESTORI} | {"video_vetrina": "video", "sottotitoli_video": "video", "video_presentatore": "video"}
PROMPT = ("Social (sezione Social): i video pronti si pubblicano su Instagram, Facebook, TikTok e YouTube con pubblica_social, "
          "che mostra anteprima, didascalia, dove e quando e chiede SEMPRE il sì: non dire mai che è pubblicato prima del sì e "
          "dell'avviso. 'quando' con le parole del titolare ('stasera alle 19'); tra le 22 e le 8 non si pubblica: notte=true solo "
          "se lo chiede esplicitamente. La didascalia la scrivo io dai dati veri (prezzo, link al sito, hashtag locali): passala "
          "solo se la detta lui. video_vetrina fa il video di più auto ('le 5 auto nuove della settimana'), sottotitoli_video mette "
          "i sottotitoli, video_presentatore fa parlare un presentatore virtuale, statistiche_social dice com'è andato un post, "
          "calendario_social elenca i post. Musica solo con licenza (la nostra o caricata dal salone): mai canzoni famose. "
          "Per collegare i profili: collega_social (accesso ufficiale, mai password). Se il profilo NON è collegato "
          "(collega_social lo dice) non fermarti: pubblica dal Chrome del salone con usa_browser (file 'video:<id>', "
          "con_invio=true, didascalia e hashtag scritti da te nell'obiettivo); se è collegato usa pubblica_social.")
JS = "studio_social.js"


def _controllo_social(conn, did: int, adesso) -> int:
    """Avviso una volta per post pubblicato o non riuscito; pulizia dei collegamenti lasciati a metà."""
    conn.execute("DELETE FROM studio_social_oauth WHERE dealer_id=%s AND creato < now() - interval '1 day'", (did,))
    n = 0
    for r in conn.execute("SELECT id, titolo, stato, esiti, reti FROM studio_social_post WHERE dealer_id=%s AND NOT avvisato "
                          "AND stato IN ('pubblicato','errore') ORDER BY id LIMIT 20", (did,)).fetchall():
        r = dict(r)
        t = r["titolo"] or "video"
        es = _esiti(r)
        if r["stato"] == "pubblicato":
            dove = ", ".join(NOMI.get(k, k) for k in es)
            ok = D.avviso(conn, did, "social", f"social:{r['id']}", f"Il video {t} è online", f"Pubblicato su {dove}.",
                          dati={"link": "/studio#social"}, quando_=adesso)
        else:
            err = "; ".join(f"{NOMI.get(k, k)}: {v.get('errore')}" for k, v in es.items() if v.get("stato") == "errore")
            ok = D.avviso(conn, did, "social", f"social_err:{r['id']}", f"Il video {t} non è uscito dappertutto", err[:300],
                          dati={"link": "/studio#social"}, urgente=True, quando_=adesso)
        conn.execute("UPDATE studio_social_post SET avvisato=true WHERE id=%s AND dealer_id=%s", (r["id"], did))
        n += int(bool(ok))
    return n


CONTROLLI = [("social", _controllo_social)]


# ================================================================== rotte
def _api(fn, chiavi=()):
    async def rotta(request: Request):
        from . import studio_api as SA
        return await SA.api(fn, chiavi)(request)
    return rotta


async def collega(request: Request):
    """Con l'accesso del titolare: URL della piattaforma + cookie che lega lo state a questo browser."""
    from starlette.concurrency import run_in_threadpool
    from . import studio_api as SA
    u = SA._utente(request)
    fornitore = str(request.path_params.get("fornitore") or "")

    def lavoro():
        with _app().connect() as conn:
            try:
                return link_collega(conn, u["id"], fornitore), 200
            except D.Errore as e:
                conn.rollback()
                return str(e), 400
    out, st = await run_in_threadpool(lavoro)
    if st != 200:
        return JSONResponse({"ok": False, "error": out, "errore": out}, status_code=st)
    url, nonce = out
    r = JSONResponse({"ok": True, "url": url})
    r.set_cookie(COOKIE, nonce, max_age=OAUTH_MIN * 60, httponly=True, secure=_base_url().startswith("https"), samesite="lax",
                 path="/api/studio/social")
    return r


async def ritorno_rotta(request: Request):
    from starlette.concurrency import run_in_threadpool
    q = request.query_params
    fornitore = str(request.path_params.get("fornitore") or "")
    nonce, code = q.get("state") or "", q.get("code") or ""
    cookie = request.cookies.get(COOKIE) or ""

    def esito(v):
        r = RedirectResponse(f"/studio#social-{v}", status_code=303)
        r.delete_cookie(COOKIE, path="/api/studio/social")
        return r
    if fornitore == "zernio":                       # 14/12: ritorno dalla pagina di Zernio (nonce nel nostro indirizzo)
        n, f = q.get("n") or "", q.get("f") or ""
        # 14/12: niente obbligo del cookie. Sul telefono (app sul desktop / Safari) la pagina di Zernio torna spesso in
        # un browser diverso e il cookie non c'è: basta il nonce, casuale, monouso, 30 minuti e legato al salone nel DB.
        if not n:
            log.info("SOCIAL ritorno zernio: senza nonce")
            return esito("errore")
        if not cookie or not hmac.compare_digest(cookie.encode(), n.encode()):
            log.info("SOCIAL ritorno zernio: cookie assente o diverso, vale il nonce")

        def lavoro_z():
            with _app().connect() as conn:
                try:
                    return _zernio().ritorno(conn, n, f, q.get("error"),
                                             {k: q.get(k) for k in ("connected", "accountId", "profileId", "username")})
                except D.Errore as e:
                    conn.rollback()
                    log.info("SOCIAL ritorno zernio: %s", str(e)[:120])
                    return "errore", None, None
        v, prossimo, nuovo = await run_in_threadpool(lavoro_z)
        if v == "continua" and prossimo:            # Meta: dopo Instagram subito Facebook, stesso browser
            r = RedirectResponse(prossimo, status_code=303)
            if nuovo:
                r.set_cookie(COOKIE, nuovo, max_age=OAUTH_MIN * 60, httponly=True, secure=_base_url().startswith("https"),
                             samesite="lax", path="/api/studio/social")
            return r
        return esito(v)
    if fornitore not in ("meta", "tiktok", "google") or q.get("error") or not code or not nonce:
        return esito("annullato")
    if not cookie or not hmac.compare_digest(cookie.encode(), nonce.encode()):
        return esito("errore")

    def lavoro():
        with _app().connect() as conn:
            try:
                ritorno(conn, fornitore, nonce, code)
                return "ok"
            except D.Errore as e:
                conn.rollback()
                log.info("SOCIAL ritorno %s: %s", fornitore, str(e)[:120])
                return "errore"
    return esito(await run_in_threadpool(lavoro))


def _nuova_bozza(conn, did, a):
    args, riass, mostra = prepara_post(conn, did, a)
    return {"ok": True, "post": vista_post(conn, _post(conn, did, args["post_id"])), "riassunto": riass}


ROTTE = [
    Route("/api/studio/social", _api(pagina)),
    Route("/api/studio/social/post", _api(_nuova_bozza), methods=["POST"]),
    Route("/api/studio/social/prepara", _api(_prepara_pagina), methods=["POST"]),
    Route("/api/studio/social/didascalia", _api(_didascalia_api), methods=["POST"]),
    Route("/api/studio/social/scollega", _api(scollega), methods=["POST"]),
    Route("/api/studio/social/post/{id:int}/annulla", _api(lambda c, d, a: annulla_post(c, d, a), ("id",)), methods=["POST"]),
    Route("/api/studio/social/post/{id:int}/statistiche", _api(_statistiche_api, ("id",))),
    Route("/api/studio/social/post/{id:int}", _api(elimina_post, ("id",)), methods=["DELETE"]),
    Route("/api/studio/social/{fornitore}/collega", collega),
    Route("/api/studio/social/{fornitore}/ritorno", ritorno_rotta),
]
