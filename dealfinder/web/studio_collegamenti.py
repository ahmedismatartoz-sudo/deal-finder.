"""Skovo Studio, modulo "collegamenti" (ondata 4, 13/12): tutti i collegamenti esterni in un posto solo.

Due facce:
  1. ADMIN di Skovo (/gestione → Collegamenti; API /api/studio/admin/collegamenti*): per ogni servizio esterno di
     Studio dice se le variabili d'ambiente ci sono (SOLO sì/no: il valore non esce MAI da qui, né nelle risposte né
     nei log), a cosa serve, dove si prende la chiave (passi semplici + link ufficiali), quale variabile mettere e su
     quale servizio Render (web «scovo», worker «scovo-tempo-reale» o il gruppo «dealfinder-secrets» che arriva a
     tutti e due), quanto costa più o meno, e un tasto "Prova" che fa UNA chiamata minima e innocua (elenchi, profilo
     dell'account, un token di prova rifiutato apposta): niente generazioni a pagamento, MAI messaggi a clienti.
     Stato: attivo (variabili ci sono e l'ultima prova non è andata male) / manca (nessuna) / da verificare (mancano
     alcune, l'ultima prova è fallita, o è un passo a mano che si conferma solo con la prova).
     L'esito dell'ultima prova sta nella memoria del processo (si perde a ogni deploy: basta ripremere "Prova").
  2. SALONE (Studio → Oggi → «Da completare», API /api/studio/collegamenti; Jarvis: collegamenti_stato /
     collegamenti_guida): cosa ha già collegato il salone (WhatsApp, Gmail, notifiche, banca, social, sito con
     dominio e Search Console, estensione Chrome, portali, codice del titolare) e i passi per il resto.

Niente migrazioni: si leggono le tabelle dei moduli che ci sono già (se una manca la riga dice "da fare", mai errore).
Punto di aggancio per i test (niente rete): HTTP(metodo, url, headers, dati) -> (stato, corpo, headers).
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from starlette.routing import Route

from . import studio_dati as D

log = logging.getLogger("studio")

GRUPPO = "dealfinder-secrets"
WEB, WORKER, TUTTI = "web", "worker", "gruppo"
SERVIZI = {WEB: "servizio web «scovo»", WORKER: "worker «scovo-tempo-reale»",
           TUTTI: f"gruppo «{GRUPPO}» (arriva sia al sito sia al worker)"}
PAUSA_PROVA_S = 3.0                 # un tasto "Prova" alla volta per collegamento (doppio tocco = una chiamata)
TIMEOUT_S = 15


# ================================================================== rete (sostituibile nei test)
def _http(metodo: str, url: str, headers: dict | None = None, dati: bytes | None = None, timeout: int = TIMEOUT_S):
    if os.environ.get("PYTEST_CURRENT_TEST") and not os.environ.get("STUDIO_RETE_NEI_TEST"):
        return 0, b"", {}                                                      # nei test mai la rete vera
    req = urllib.request.Request(url, data=dati, method=metodo, headers={"User-Agent": "Skovo-Studio/1", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:               # noqa: S310 (solo https dei servizi)
            return r.status, r.read(512 * 1024), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, (e.read(65536) if e.fp else b""), dict(e.headers or {})
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return 0, b"", {}


HTTP = _http


def _j(b) -> dict:
    try:
        x = json.loads(b or b"{}")
        return x if isinstance(x, dict) else {}
    except (ValueError, UnicodeDecodeError):
        return {}


def _c(nome: str) -> str:
    """Il valore di una variabile, SOLO per usarlo nella chiamata di prova (mai restituito, mai nel log)."""
    return (os.environ.get(nome) or "").strip()


def presente(nome: str) -> bool:
    return bool(_c(nome))


def base_url() -> str:
    return (_c("PUBLIC_URL") or "https://scovo.onrender.com").rstrip("/")


def _form(d: dict) -> bytes:
    return urllib.parse.urlencode(d).encode()


# ================================================================== esiti delle prove (parole semplici, mai dati segreti)
def _ok(frase: str) -> dict:
    return {"ok": True, "frase": frase}


def _no(frase: str) -> dict:
    return {"ok": False, "frase": frase}


def _da_codice(st: int, servizio: str, ok_frase: str, chiave="la chiave") -> dict:
    if 200 <= st < 300:
        return _ok(ok_frase)
    if st == 0:
        return _no(f"{servizio} non risponde (rete o indirizzo): riprova tra poco.")
    if st in (401, 403):
        return _no(f"{servizio} non accetta {chiave}: ricopiala dal pannello (senza spazi) e riprova.")
    if st == 404:
        return _no(f"{servizio} risponde ma non trova quello che cerco: controlla il nome (modello, template o repository).")
    if st == 429:
        return _no(f"{servizio} dice «troppe richieste»: la chiave c'è, riprova tra un minuto.")
    return _no(f"{servizio} ha risposto con un errore ({st}): riprova; se resta, controlla il pannello del servizio.")


def _mancano(*nomi) -> dict | None:
    m = [n for n in nomi if not presente(n)]
    return _no("Manca " + ", ".join(m) + ": mettila su Render e rifai la prova.") if m else None


# ---------------------------------------------------------------- le prove (una chiamata minima ciascuna)
def prova_opus() -> dict:
    if (x := _mancano("ANTHROPIC_API_KEY")):
        return x
    from ..ai import client as ai
    modello = _c("STUDIO_MODEL") or ai.MODEL_DEEP
    if not re.fullmatch(r"[a-z0-9][a-z0-9.\-]{2,80}", modello):
        return _no("Il nome del modello in STUDIO_MODEL non sembra giusto (solo lettere minuscole, numeri e trattini).")
    st, b, _h = HTTP("GET", f"https://api.anthropic.com/v1/models/{urllib.parse.quote(modello)}",
                     {"x-api-key": _c("ANTHROPIC_API_KEY"), "anthropic-version": "2023-06-01"})
    if st == 404:
        return _no("La chiave va, ma il modello scritto in STUDIO_MODEL non esiste: copia il nome dalla pagina dei modelli.")
    return _da_codice(st, "Anthropic", "Chiave e modello di Jarvis funzionano (prova gratuita: solo la scheda del modello)."
                      + ("" if presente("STUDIO_MODEL") else " STUDIO_MODEL non c'è: Jarvis usa il modello predefinito."))


def prova_vapid() -> dict:
    if (x := _mancano("STUDIO_VAPID_PUBLIC", "STUDIO_VAPID_PRIVATE")):
        return x
    from . import studio_notifiche as N
    if N.vapid() is None:
        return _no("Le due chiavi non vanno insieme (o sono rovinate): rigenerale con scripts/studio_vapid_chiavi.py e "
                   "rimettile TUTTE E DUE.")
    try:
        tok = N.jwt_vapid("https://fcm.googleapis.com", N.vapid()[0])
        N.verifica_jwt(tok, N.vapid()[1])
    except Exception:
        return _no("Le chiavi si leggono ma la firma non torna: rigenerale con lo script.")
    return _ok("Chiavi delle notifiche a posto (prova fatta qui, senza mandare niente a nessuno).")


def prova_gemini() -> dict:
    from ..integrazioni import foto_ai as FA
    if not FA._chiave_gemini():
        return _no("Manca GEMINI_API_KEY: mettila su Render e rifai la prova.")
    modello = _c("NANOBANANA_MODELLO") or FA.NanoBananaProvider.MODELLO
    st, b, _h = HTTP("GET", f"https://generativelanguage.googleapis.com/v1beta/models/{urllib.parse.quote(modello)}",
                     {"x-goog-api-key": FA._chiave_gemini()})
    out = _da_codice(st if st != 400 else 401, "Google AI Studio", "La chiave di Nano Banana funziona (prova gratuita: solo la scheda del modello).")
    if out["ok"] and FA.provider_attivo() != "nanobanana":
        out["frase"] += " Però oggi le foto le fa un altro fornitore: per usare Nano Banana metti FOTO_AI_FORNITORE=nanobanana."
    return out


def prova_foto_ai() -> dict:
    from ..integrazioni import foto_ai as FA
    if (x := _mancano("FOTO_AI_KEY")):
        return x
    nome, chiave = FA.provider_da_chiave(_c("FOTO_AI_KEY"))
    if nome == "finto":
        return _no("FOTO_AI_KEY è «finto» (solo per le prove): metti la chiave vera.")
    if nome == "nanobanana":
        return prova_gemini()
    if nome == "photoroom":
        st, _b, _h = HTTP("GET", "https://image-api.photoroom.com/v1/account", {"x-api-key": chiave})
        return _da_codice(st, "Photoroom", "La chiave di Photoroom funziona (ho letto solo i crediti dell'account).")
    # Claid: una richiesta senza immagine (rifiutata per i dati, non per la chiave): nessun credito usato
    st, _b, _h = HTTP("POST", "https://api.claid.ai/v1/image/edit", {"Authorization": f"Bearer {chiave}",
                                                                      "Content-Type": "application/json"}, b"{}")
    if st in (400, 422):
        return _ok("La chiave di Claid funziona (richiesta vuota rifiutata apposta: nessun credito usato).")
    return _da_codice(st, "Claid", "La chiave di Claid funziona.")


def prova_cartesia() -> dict:
    if (x := _mancano("CARTESIA_API_KEY")):
        return x
    st, _b, _h = HTTP("GET", "https://api.cartesia.ai/voices?limit=1",
                      {"Authorization": f"Bearer {_c('CARTESIA_API_KEY')}", "Cartesia-Version": "2026-03-01"})
    return _da_codice(st, "Cartesia", "La chiave della voce funziona (ho letto solo l'elenco delle voci, gratis).")


def prova_voce_altra() -> dict:
    if presente("OPENAI_API_KEY"):
        st, _b, _h = HTTP("GET", "https://api.openai.com/v1/models", {"Authorization": f"Bearer {_c('OPENAI_API_KEY')}"})
        return _da_codice(st, "OpenAI", "La chiave OpenAI funziona (solo l'elenco dei modelli, gratis).")
    if presente("ELEVENLABS_API_KEY"):
        st, _b, _h = HTTP("GET", "https://api.elevenlabs.io/v1/user", {"xi-api-key": _c("ELEVENLABS_API_KEY")})
        return _da_codice(st, "ElevenLabs", "La chiave ElevenLabs funziona (solo il profilo, gratis).")
    return _no("Nessuna delle due chiavi c'è: non serve se c'è Cartesia.")


def prova_creatomate() -> dict:
    if (x := _mancano("CREATOMATE_API_KEY", "CREATOMATE_TEMPLATE_ID")):
        return x
    st, _b, _h = HTTP("GET", f"https://api.creatomate.com/v1/templates/{urllib.parse.quote(_c('CREATOMATE_TEMPLATE_ID'))}",
                      {"Authorization": f"Bearer {_c('CREATOMATE_API_KEY')}"})
    if st == 404:
        return _no("La chiave va ma il template non c'è: ricopia CREATOMATE_TEMPLATE_ID dall'editor di Creatomate.")
    return _da_codice(st, "Creatomate", "Chiave e template di Creatomate a posto (letto solo il template, nessun video fatto).")


def prova_submagic() -> dict:
    if (x := _mancano("SUBMAGIC_API_KEY")):
        return x
    st, _b, _h = HTTP("GET", "https://api.submagic.co/v1/languages", {"x-api-key": _c("SUBMAGIC_API_KEY")})
    return _da_codice(st, "Submagic", "La chiave di Submagic funziona (solo l'elenco delle lingue, gratis).")


def prova_heygen() -> dict:
    if (x := _mancano("HEYGEN_API_KEY")):
        return x
    st, _b, _h = HTTP("GET", "https://api.heygen.com/v2/user/remaining_quota",
                      {"X-Api-Key": _c("HEYGEN_API_KEY"), "Accept": "application/json"})
    out = _da_codice(st, "HeyGen", "La chiave di HeyGen funziona (letto solo il credito rimasto).")
    if out["ok"] and not (presente("HEYGEN_AVATAR_ID") and presente("HEYGEN_VOICE_ID")):
        out = _no("La chiave va, ma mancano HEYGEN_AVATAR_ID e/o HEYGEN_VOICE_ID (il presentatore e la voce italiana).")
    return out


def prova_video_google() -> dict:
    from ..integrazioni import foto_ai as FA
    if not FA._chiave_gemini():
        return _no("Manca GEMINI_API_KEY (la stessa di Nano Banana).")
    if _c("VIDEO_GOOGLE_ATTIVO") != "1":
        return _no("La chiave c'è ma VIDEO_GOOGLE_ATTIVO non è 1: i video di Google restano spenti (scelta voluta: costano).")
    from . import studio_video_google as VG
    modello = _c("VIDEO_GOOGLE_MODELLO") or VG.MODELLO_VIDEO
    st, _b, _h = HTTP("GET", f"https://generativelanguage.googleapis.com/v1beta/models/{urllib.parse.quote(modello)}",
                      {"x-goog-api-key": FA._chiave_gemini()})
    return _da_codice(st if st != 400 else 401, "Google (video)", "Chiave e modello dei video di Google a posto (nessun video fatto).")


def prova_banca() -> dict:
    from ..integrazioni import open_banking as OB
    if OB.mancano():
        return _no("Manca " + ", ".join(OB.mancano()) + ".")
    try:
        tok = OB.token()
    except Exception:
        return _no("La chiave privata (PEM) non si legge: incolla tutto il file .pem, righe BEGIN/END comprese.")
    st, _b, _h = HTTP("GET", OB.API + "/application", {"Authorization": f"Bearer {tok}"})
    out = _da_codice(st, "Enable Banking", "Collegamento alla banca pronto: Enable Banking riconosce l'app (letta solo la scheda dell'app).",
                     chiave="l'app (id o chiave PEM)")
    if out["ok"]:
        out["frase"] += f" Indirizzo di ritorno da registrare: {OB.ritorno()}"
    return out


def prova_meta() -> dict:
    if (x := _mancano("META_APP_ID", "META_APP_SECRET")):
        return x
    v = _c("META_GRAPH_VERSION") or "v24.0"
    st, b, _h = HTTP("POST", f"https://graph.facebook.com/{v}/oauth/access_token",
                     {"Content-Type": "application/x-www-form-urlencoded"},
                     _form({"client_id": _c("META_APP_ID"), "client_secret": _c("META_APP_SECRET"),
                            "grant_type": "client_credentials"}))
    if st == 400:
        st = 401
    return _da_codice(st, "Meta", "App Meta riconosciuta (token dell'app, nessun post). Ricorda: finché la revisione non è "
                      "approvata collega solo account di chi ha un ruolo nell'app.", chiave="id o segreto dell'app")


def prova_tiktok() -> dict:
    if (x := _mancano("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET")):
        return x
    st, b, _h = HTTP("POST", "https://open.tiktokapis.com/v2/oauth/token/", {"Content-Type": "application/x-www-form-urlencoded"},
                     _form({"client_key": _c("TIKTOK_CLIENT_KEY"), "client_secret": _c("TIKTOK_CLIENT_SECRET"),
                            "grant_type": "client_credentials"}))
    j = _j(b)
    if st == 200 and j.get("access_token"):
        out = _ok("App TikTok riconosciuta (token dell'app, nessun video).")
        if not D.vero(os.environ.get("TIKTOK_APPROVATA")):
            out["frase"] += " Finché TikTok non approva l'app i video escono PRIVATI (poi metti TIKTOK_APPROVATA=1)."
        return out
    if st == 200 or j.get("error"):
        return _no("TikTok non accetta client key o secret: ricopiali dal portale sviluppatori.")
    return _da_codice(st, "TikTok", "App TikTok riconosciuta.")


def _prova_google_oauth(cid: str, seg: str, servizio: str, ritorno: str) -> dict:
    """Un codice finto: Google risponde invalid_grant se id e segreto sono giusti, invalid_client se no. Niente accessi."""
    st, b, _h = HTTP("POST", "https://oauth2.googleapis.com/token", {"Content-Type": "application/x-www-form-urlencoded"},
                     _form({"code": "skovo-prova", "client_id": cid, "client_secret": seg, "redirect_uri": ritorno,
                            "grant_type": "authorization_code"}))
    err = str(_j(b).get("error") or "")
    if err == "invalid_grant":
        return _ok(f"Id e segreto Google per {servizio} giusti (codice finto rifiutato apposta: nessun accesso).")
    if err in ("invalid_client", "unauthorized_client") or st == 401:
        return _no(f"Google non riconosce id o segreto per {servizio}: ricopiali da Google Cloud → Credenziali.")
    if err == "redirect_uri_mismatch":
        return _no(f"Id e segreto giusti, ma l'indirizzo di ritorno non è registrato: aggiungi {ritorno} agli URI di reindirizzamento.")
    return _da_codice(st if st != 400 else 500, "Google", f"Google risponde per {servizio}.")


def prova_youtube() -> dict:
    cid = _c("YOUTUBE_CLIENT_ID") or _c("GOOGLE_CLIENT_ID")
    seg = _c("YOUTUBE_CLIENT_SECRET") or _c("GOOGLE_CLIENT_SECRET")
    if not (cid and seg):
        return _no("Manca YOUTUBE_CLIENT_ID/SECRET (o GOOGLE_CLIENT_ID/SECRET, che vanno bene lo stesso).")
    out = _prova_google_oauth(cid, seg, "YouTube", base_url() + "/api/studio/social/google/ritorno")
    if out["ok"] and not D.vero(os.environ.get("YOUTUBE_APPROVATA")):
        out["frase"] += " Finché Google non approva l'app i video escono PRIVATI (poi metti YOUTUBE_APPROVATA=1)."
    return out


def prova_gmail() -> dict:
    if (x := _mancano("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "POSTA_CHIAVE")):
        return x
    if len(_c("POSTA_CHIAVE")) < 16:
        return _no("POSTA_CHIAVE è troppo corta: servono almeno 16 caratteri a caso (meglio 40).")
    return _prova_google_oauth(_c("GOOGLE_CLIENT_ID"), _c("GOOGLE_CLIENT_SECRET"), "Gmail",
                               base_url() + "/api/studio/posta/gmail/ritorno")


def prova_bird() -> dict:
    if (x := _mancano("BIRD_API_KEY")):
        return x
    from . import studio_posta as P
    st, _b, _h = HTTP("GET", P._bird_base() + "/v1/workspace", {"Authorization": f"Bearer {_c('BIRD_API_KEY')}"})
    out = _da_codice(st, "Bird", "La chiave di Bird funziona (letto solo il nome dello spazio di lavoro, nessun messaggio).")
    if out["ok"] and not presente("BIRD_WEBHOOK_SECRET"):
        out = _no("La chiave va, ma manca BIRD_WEBHOOK_SECRET: senza, i messaggi WhatsApp in arrivo vengono rifiutati.")
    return out


def prova_github() -> dict:
    tok = _c("STUDIO_GITHUB_TOKEN") or _c("GITHUB_TOKEN")
    repo = _c("STUDIO_RICHIESTE_REPO")
    if not tok or not repo:
        return _no("Manca " + ", ".join(x for x, ok in (("GITHUB_TOKEN", tok), ("STUDIO_RICHIESTE_REPO", repo)) if not ok) + ".")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        return _no("STUDIO_RICHIESTE_REPO va scritto come proprietario/nome (es. skovo/deal-finder).")
    h = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    st, b, _h = HTTP("GET", f"https://api.github.com/repos/{repo}", h)
    if st == 404:
        return _no("GitHub non trova il repository: controlla il nome, o il token non lo può vedere.")
    out = _da_codice(st, "GitHub", "Token e repository a posto.", chiave="il token")
    if not out["ok"]:
        return out
    perm = _j(b).get("permissions") or {}
    if perm and not perm.get("push") and not perm.get("triage"):
        return _no("Il token vede il repository ma non può aprire issue: dagli il permesso «Issues: read and write».")
    st2, b2, _h2 = HTTP("GET", f"https://api.github.com/repos/{repo}/contents/.github/workflows", h)
    nomi = [str(x.get("name") or "") for x in (json.loads(b2 or b"[]") if st2 == 200 else []) if isinstance(x, dict)] \
        if st2 == 200 else []
    if not any("claude" in n.lower() for n in nomi):
        out["frase"] += (" Però non vedo il flusso di Claude in .github/workflows: installa l'app Claude sul repository "
                         "e aggiungi il segreto ANTHROPIC_API_KEY (o CLAUDE_CODE_OAUTH_TOKEN) nel repository.")
        out["ok"] = False
    else:
        out["frase"] += " Il flusso di Claude c'è; il segreto nel repository si controlla a mano (GitHub non lo mostra)."
    return out


def prova_public_url() -> dict:
    if (x := _mancano("PUBLIC_URL")):
        return x
    u = base_url()
    if not u.startswith("https://"):
        return _no("PUBLIC_URL deve iniziare con https:// (es. https://scovo.onrender.com).")
    st, b, _h = HTTP("GET", u + "/health")
    return _da_codice(st, "Il sito", f"Il sito risponde su {u}.", chiave="l'indirizzo")


def prova_dominio() -> dict:
    out = prova_public_url()
    if not out["ok"]:
        return out
    n = _conta("SELECT count(*) AS n FROM studio_sito WHERE dominio IS NOT NULL AND dominio <> ''")
    if n:
        out["frase"] += f" {n} salone/i hanno scritto un dominio proprio: ognuno va aggiunto su Render → Custom Domains."
    return out


def prova_search_console() -> dict:
    if (x := _mancano("GOOGLE_SITE_VERIFICATION")):
        return _no("Manca GOOGLE_SITE_VERIFICATION (il codice del tag HTML di Search Console per il sito Skovo). "
                   "I saloni mettono il loro codice da Studio → Il tuo sito.")
    st, b, _h = HTTP("GET", base_url() + "/auto-sotto-prezzo-milano")
    if 200 <= st < 300 and b"google-site-verification" in (b or b""):
        return _ok("Il codice di Search Console è nella pagina: ora premi «Verifica» su Search Console.")
    if 200 <= st < 300:
        return _no("La pagina risponde ma il codice non c'è ancora: serve un nuovo deploy dopo aver messo la variabile.")
    return _da_codice(st, "Il sito", "")


def prova_estensione() -> dict:
    try:
        from . import app as A
        with A.connect() as conn:
            r = conn.execute("SELECT count(*) AS n, max(versione) AS v, "
                             "count(*) FILTER (WHERE prezzi_visto_il > now() - interval '1 day') AS oggi "
                             "FROM gestionale_estensione").fetchone()
    except Exception:
        return _no("Non riesco a leggere i dati dell'estensione adesso: riprova.")
    n, v, oggi = int((r or {}).get("n") or 0), (r or {}).get("v"), int((r or {}).get("oggi") or 0)
    if not n:
        return _no("Non ho ancora visto l'estensione su nessun computer: installala sul Chrome del salone (passi qui sotto).")
    frase = f"Estensione vista su {n} computer ({oggi} nelle ultime 24 ore), versione più nuova {v or 'sconosciuta'}."
    if v and str(v) != VERSIONE_ESTENSIONE:
        return _no(frase + f" Non è la {VERSIONE_ESTENSIONE}: riscarica lo zip e premi ↻ in chrome://extensions.")
    return _ok(frase)


def prova_browser_cloud() -> dict:
    """ondata4-browser-cloud: Browserbase elenca le sessioni in corso (nessuna sessione aperta, niente spesa)."""
    from . import studio_browser_cloud as BC
    if not BC.remoto_configurato():
        return _no("Manca BROWSER_CLOUD_KEY: senza, Jarvis usa solo il Chrome del salone (estensione).")
    if not BC.playwright_c_e():
        return _no("Chiave messa, ma sul server manca il pacchetto playwright (requirements.txt): rifai il deploy.")
    f = BC.nome_fornitore()
    if f != "browserbase":
        return _ok(f"Chiave messa per {BC.NOMI[f]}: la prova vera è il primo compito («cerca ... su amazon.it»).")
    st, _, _ = HTTP("GET", "https://api.browserbase.com/v1/sessions?status=RUNNING", {"X-BB-API-Key": _c("BROWSER_CLOUD_KEY")})
    if st == 200:
        return _ok(f"Browserbase risponde: chiave giusta. Sessioni a {BC.LUOGHI[BC.regione()]}, CAPTCHA mai risolti.")
    if st in (401, 403):
        return _no("Browserbase dice che la chiave non è giusta: ricopiala da browserbase.com → Settings → API Keys.")
    return _no("Browserbase non risponde adesso: riprova tra poco.")


def prova_fattura() -> dict:
    if (x := _mancano("FATTURA_API_KEY")):
        return x
    from ..integrazioni import fattura_sdi as F
    nome, tok = F.provider_da_chiave(_c("FATTURA_API_KEY"))
    if nome == "finto":
        return _no("FATTURA_API_KEY è «finto» (solo per le prove): metti il token vero di Fatture in Cloud.")
    tok = tok.split(":")[-1]
    st, _b, _h = HTTP("GET", "https://api-v2.fattureincloud.it/user/companies", {"Authorization": f"Bearer {tok}"})
    return _da_codice(st, "Fatture in Cloud", "Il token di Fatture in Cloud funziona (letto solo l'elenco delle aziende).", chiave="il token")


def prova_firma() -> dict:
    if (x := _mancano("FIRMA_API_KEY")):
        return x
    from ..integrazioni import firma as FI
    nome, k = FI.provider_da_chiave(_c("FIRMA_API_KEY"))
    if nome == "finto":
        return _no("FIRMA_API_KEY è «finto» (solo per le prove): metti la chiave vera di Yousign.")
    base = "https://api-sandbox.yousign.app/v3" if nome == "yousign-sandbox" else "https://api.yousign.app/v3"
    st, _b, _h = HTTP("GET", base + "/signature_requests?limit=1", {"Authorization": f"Bearer {k}"})
    return _da_codice(st, "Yousign", "La chiave di Yousign funziona (letto solo l'elenco, nessuna firma inviata).")


def prova_targhe() -> dict:
    if (x := _mancano("OPENAPI_TOKEN")):
        return x
    st, _b, _h = HTTP("GET", "https://oauth.openapi.it/token", {"Authorization": f"Bearer {_c('OPENAPI_TOKEN')}"})
    return _da_codice(st, "Openapi", "Il token di Openapi risponde (nessuna visura fatta).", chiave="il token")


def prova_mobilede() -> dict:
    """Le chiavi di mobile.de sono del salone (cifrate nel database): si prova la prima con una lettura (/ads?limit=1)."""
    try:
        from . import app as A
        from . import studio_portali as SP
        with A.connect() as conn:
            righe = conn.execute("SELECT dealer_id FROM studio_posta_collegamenti WHERE tipo=%s LIMIT 3",
                                 (SP.PREFISSO + "mobilede",)).fetchall()
            if not righe:
                return _no("Nessun salone ha ancora messo la chiave della Seller-API di mobile.de (lo fa il salone da Studio → Portali).")
            esiti = []
            for r in righe:
                api = SP._api(SP.collegamenti(conn, r["dealer_id"]), "mobilede")
                esiti.append(api.prova() if api else "chiave non leggibile")
    except Exception:
        return _no("Non riesco a leggere le chiavi di mobile.de adesso: riprova.")
    buoni = sum(1 for e in esiti if e is None)
    if buoni == len(esiti):
        return _ok(f"mobile.de accetta la chiave di {buoni} salone/i (letta solo la lista annunci).")
    return _no(f"mobile.de: {buoni} chiavi su {len(esiti)} funzionano; le altre vanno ricontrollate dal salone in Portali.")


def _conta(sql: str) -> int:
    try:
        from . import app as A
        with A.connect() as conn:
            return int((conn.execute(sql).fetchone() or {}).get("n") or 0)
    except Exception:
        return 0


VERSIONE_ESTENSIONE = "1.3.0"


# ================================================================== il catalogo (admin)
def V(nome, servizio, obbl=True, cosa=""):
    return {"nome": nome, "servizio": servizio, "obbligatoria": obbl, "cosa": cosa}


RENDER_WEB = ("Su Render apri il servizio «scovo» → Environment → Add Environment Variable, scrivi nome e valore, "
              "poi «Save, rebuild and deploy».")
RENDER_GRUPPO = (f"Su Render apri Env Groups → «{GRUPPO}» → Add Environment Variable, poi rifai il deploy di «scovo» "
                 "e del worker «scovo-tempo-reale» (il gruppo arriva a tutti e due).")

CATALOGO: list[dict] = [
    # ---------------------------------------------------------------- 1. subito, senza attese
    {"id": "opus", "nome": "Jarvis (Claude Opus)", "gruppo": "subito", "icona": "🧠", "tempo": "10 minuti",
     "serve": "Il cervello di Jarvis: capisce quello che dice il salone e prepara le azioni.",
     "variabili": [V("ANTHROPIC_API_KEY", TUTTI, cosa="chiave API di Anthropic (c'è già per il sito)"),
                   V("STUDIO_MODEL", WEB, False, "nome del modello Opus da usare in Studio (es. claude-opus-5-5)")],
     "passi": ["Apri console.anthropic.com ed entra con l'account di Skovo.",
               "Settings → API keys → «Create Key», nome «skovo-studio»: copiala subito (si vede una volta sola).",
               "Se ANTHROPIC_API_KEY c'è già sul gruppo, NON serve una chiave nuova: basta STUDIO_MODEL.",
               "Nella pagina dei modelli copia il nome esatto del modello Opus e mettilo in STUDIO_MODEL sul servizio web.",
               "Settings → Limits: metti un tetto di spesa mensile (es. 100 $) per dormire tranquillo.",
               "Torna qui e premi «Prova»: controlla chiave e nome del modello senza spendere."],
     "link": [("Chiavi API", "https://console.anthropic.com/settings/keys"),
              ("Nomi dei modelli", "https://docs.claude.com/en/docs/about-claude/models/overview"),
              ("Prezzi", "https://www.anthropic.com/pricing#api")],
     "costo": "A consumo: Opus costa di più dei modelli piccoli; con un salone sono pochi euro al giorno. Tetti: "
              "STUDIO_LIMITE_GIORNO (domande al giorno per salone) e il limite mensile della console.",
     "prova": prova_opus},
    {"id": "vapid", "nome": "Notifiche sul telefono (VAPID)", "gruppo": "subito", "icona": "🔔", "tempo": "5 minuti",
     "serve": "Promemoria e avvisi sul telefono del salone anche a schermo spento.",
     "variabili": [V("STUDIO_VAPID_PUBLIC", WEB, cosa="chiave pubblica (dallo script)"),
                   V("STUDIO_VAPID_PRIVATE", WEB, cosa="chiave privata (dallo script)"),
                   V("STUDIO_VAPID_SUB", WEB, False, "contatto: mailto:tuo@indirizzo.it")],
     "passi": ["Sul tuo computer, nella cartella del progetto, lancia: python3 scripts/studio_vapid_chiavi.py",
               "Lo script scrive le due chiavi nel file ~/.studio_vapid.env (non le mostra a schermo).",
               "Su Render, servizio «scovo» → Environment → «Add from .env» → incolla il contenuto del file → Save.",
               "Cancella il file dal computer (rm ~/.studio_vapid.env).",
               "Facoltativo: STUDIO_VAPID_SUB=mailto:tuo@indirizzo.it.",
               "Dopo il deploy premi «Prova»; poi il salone tocca «Attiva» nella sezione Notifiche del suo telefono.",
               "Non cambiarle più: se le cambi, ogni telefono deve riattivare le notifiche."],
     "link": [("Lo script nel progetto", "https://github.com/search?q=studio_vapid_chiavi&type=code")],
     "costo": "Gratis.", "prova": prova_vapid},
    {"id": "nanobanana", "nome": "Foto con l'IA (Nano Banana)", "gruppo": "subito", "icona": "🍌", "tempo": "10 minuti",
     "serve": "«Migliora le foto»: sfondo da salone e copertine per gli annunci, fatte da Google Gemini.",
     "variabili": [V("GEMINI_API_KEY", TUTTI, cosa="chiave di Google AI Studio (serve anche ai video di Google)"),
                   V("FOTO_AI_FORNITORE", WEB, False, "scrivi nanobanana per usare questo fornitore"),
                   V("NANOBANANA_MODELLO", WEB, False, "solo se vuoi un modello diverso da quello predefinito")],
     "passi": ["Apri aistudio.google.com con l'account Google di Skovo.",
               "«Get API key» → «Create API key» (scegli o crea un progetto Google Cloud).",
               "Nel progetto attiva la fatturazione (Billing): senza, le immagini non escono.",
               "Mettila come GEMINI_API_KEY nel gruppo «dealfinder-secrets».",
               "Sul servizio web metti FOTO_AI_FORNITORE=nanobanana.",
               "Premi «Prova» (gratis: legge solo la scheda del modello)."],
     "link": [("Chiave API", "https://aistudio.google.com/apikey"),
              ("Prezzi Gemini", "https://ai.google.dev/gemini-api/docs/pricing")],
     "costo": "A consumo: qualche centesimo a foto (circa 4 cent.). Tetto per foto e per giorno già nel codice.",
     "prova": prova_gemini},
    {"id": "public_url", "nome": "Indirizzo del sito (PUBLIC_URL)", "gruppo": "subito", "icona": "🌐", "tempo": "2 minuti",
     "serve": "L'indirizzo con cui tornano Google, Meta, TikTok, la banca e i link delle foto. Deve essere giusto.",
     "variabili": [V("PUBLIC_URL", WEB, cosa="es. https://scovo.onrender.com (o il dominio vostro, quando c'è)")],
     "passi": ["È già nel render.yaml (https://scovo.onrender.com): cambiala solo quando il dominio vostro funziona.",
               "Se la cambi, cambiala anche negli indirizzi di ritorno di Google, Meta, TikTok ed Enable Banking.",
               "Premi «Prova»: chiama /health del sito."],
     "link": [("Variabili su Render", "https://render.com/docs/configure-environment-variables")],
     "costo": "Gratis.", "prova": prova_public_url},
    # ---------------------------------------------------------------- 2. con approvazioni lunghe: avviarle subito
    # unione ondata 4: Meta/TikTok/YouTube e POSTA_CHIAVE sul gruppo, come nel runbook (docs/studio_pubblicazione.md):
    # il worker pubblica i post programmati e rinnova i token (studio_social), quindi gli servono anche lì.
    {"id": "meta", "nome": "Instagram e Facebook (Meta)", "gruppo": "approvazione", "icona": "📸",
     "tempo": "1 ora per creare l'app; revisione di Meta da qualche giorno a 2-3 settimane",
     "serve": "Pubblicare i reel e i post delle auto su Instagram e Facebook del salone (sempre con il sì del titolare).",
     "variabili": [V("META_APP_ID", TUTTI, cosa="ID dell'app Meta"), V("META_APP_SECRET", TUTTI, cosa="chiave segreta dell'app"),
                   V("META_GRAPH_VERSION", TUTTI, False, "solo se Meta chiede una versione diversa (predefinita v24.0)")],
     "passi": ["Apri developers.facebook.com con il Facebook di Skovo → «Le mie app» → «Crea app» → tipo «Business».",
               "Aggiungi i prodotti «Facebook Login for Business» e «Instagram» (API con accesso tramite Facebook).",
               "Impostazioni → Di base: copia ID app e Chiave segreta → META_APP_ID e META_APP_SECRET sul gruppo «dealfinder-secrets» "
               "(il worker pubblica i post programmati).",
               "In Facebook Login → Impostazioni, URI di reindirizzamento OAuth validi: {base}/api/studio/social/meta/ritorno",
               "Metti URL dell'informativa privacy ({base}/privacy) e icona, poi verifica l'azienda (Business Verification).",
               "SUBITO: «Revisione app» → chiedi instagram_content_publish, pages_manage_posts, pages_read_engagement, "
               "instagram_basic, business_management; registra un video che mostra il collegamento e un post.",
               "Intanto domani: aggiungi il titolare del salone come «Tester» dell'app (Ruoli): così può già collegare e provare.",
               "Premi «Prova» (token dell'app: nessun post)."],
     "link": [("Meta for Developers", "https://developers.facebook.com/apps/"),
              ("Revisione dell'app", "https://developers.facebook.com/docs/resp-plat-initiatives/individual-processes/app-review"),
              ("Instagram content publishing", "https://developers.facebook.com/docs/instagram-platform/content-publishing")],
     "costo": "Gratis (l'API non si paga).", "prova": prova_meta},
    {"id": "tiktok", "nome": "TikTok", "gruppo": "approvazione", "icona": "🎵",
     "tempo": "1 ora per l'app; revisione dell'app pochi giorni; audit per i video pubblici 1-4 settimane",
     "serve": "Pubblicare i video delle auto sul TikTok del salone.",
     "variabili": [V("TIKTOK_CLIENT_KEY", TUTTI, cosa="Client key"), V("TIKTOK_CLIENT_SECRET", TUTTI, cosa="Client secret"),
                   V("TIKTOK_APPROVATA", TUTTI, False, "metti 1 SOLO quando TikTok ha superato l'audit (prima: video privati)")],
     "passi": ["Apri developers.tiktok.com → Manage apps → «Connect an app» (account sviluppatore di Skovo).",
               "Aggiungi i prodotti «Login Kit» e «Content Posting API» (attiva «Direct Post»).",
               "Redirect URI: {base}/api/studio/social/tiktok/ritorno ; scope: user.info.basic, video.publish, video.upload.",
               "Copia Client key e Client secret → TIKTOK_CLIENT_KEY e TIKTOK_CLIENT_SECRET sul gruppo «dealfinder-secrets».",
               "Invia l'app in revisione («Submit for review») con il video dimostrativo.",
               "SUBITO dopo l'approvazione chiedi l'«audit» della Content Posting API: senza, i video escono privati.",
               "Quando l'audit è superato metti TIKTOK_APPROVATA=1. Premi «Prova» (token dell'app, nessun video)."],
     "link": [("TikTok for Developers", "https://developers.tiktok.com/apps/"),
              ("Content Posting API", "https://developers.tiktok.com/doc/content-posting-api-get-started")],
     "costo": "Gratis.", "prova": prova_tiktok},
    {"id": "banca", "nome": "Banca (Enable Banking)", "gruppo": "approvazione", "icona": "🏦",
     "tempo": "30 minuti per l'app; attivazione in produzione da 1 giorno a 2 settimane",
     "serve": "Saldo e movimenti del conto del salone letti da soli (sola lettura, consenso di 180 giorni).",
     "variabili": [V("ENABLEBANKING_APP_ID", WEB, cosa="ID dell'applicazione (è anche il nome del file .pem)"),
                   V("ENABLEBANKING_PRIVATE_KEY", WEB, cosa="contenuto del file .pem (tutto, righe BEGIN/END comprese)"),
                   V("STUDIO_CONTI_RITORNO", WEB, False, "solo se l'indirizzo di ritorno NON è PUBLIC_URL + /api/studio/conti/banca/ritorno")],
     "passi": ["Apri enablebanking.com → «Control panel» e registrati (con l'email di Skovo).",
               "Applications → «Register new application»: ambiente PRODUCTION, nome «Skovo Studio».",
               "Redirect URL: {base}/api/studio/conti/banca/ritorno",
               "Scegli «generate in browser»: si scarica il file .pem (la chiave privata). Il nome del file è l'ID dell'app.",
               "Sul servizio web: ENABLEBANKING_APP_ID = l'ID; ENABLEBANKING_PRIVATE_KEY = il contenuto del .pem.",
               "SUBITO: per collegare il conto del salone in produzione segui «Activate by linking accounts» "
               "(il titolare collega il suo conto) o chiedi l'attivazione: può volerci qualche giorno.",
               "Premi «Prova» (legge solo la scheda dell'app). Intanto il salone può caricare l'estratto conto da file."],
     "link": [("Pannello Enable Banking", "https://enablebanking.com/cp/applications"),
              ("Documentazione", "https://enablebanking.com/docs/api/reference/")],
     "costo": "Per i conti propri del salone di solito è gratuito; per più saloni c'è un canone: verifica sul sito.",
     "prova": prova_banca},
    {"id": "youtube", "nome": "YouTube", "gruppo": "approvazione", "icona": "▶️",
     "tempo": "30 minuti; verifica di Google per i video pubblici 1-6 settimane",
     "serve": "Pubblicare gli Shorts delle auto sul canale YouTube del salone.",
     "variabili": [V("YOUTUBE_CLIENT_ID", TUTTI, False, "se manca si usa GOOGLE_CLIENT_ID"),
                   V("YOUTUBE_CLIENT_SECRET", TUTTI, False, "se manca si usa GOOGLE_CLIENT_SECRET"),
                   V("YOUTUBE_APPROVATA", TUTTI, False, "metti 1 SOLO dopo la verifica di Google (prima: video privati)")],
     "passi": ["In console.cloud.google.com (stesso progetto di «Entra con Google») → API e servizi → Libreria → "
               "attiva «YouTube Data API v3».",
               "Credenziali: usa il client OAuth che c'è già (GOOGLE_CLIENT_ID) e aggiungi l'URI di reindirizzamento "
               "{base}/api/studio/social/google/ritorno",
               "Schermata di consenso OAuth → aggiungi lo scope youtube.upload → «Invia per la verifica» SUBITO.",
               "Finché non è verificata: metti il Gmail del salone tra gli «Utenti di test»; i video escono privati.",
               "Dopo l'approvazione (e l'audit dell'API YouTube, se chiesto) metti YOUTUBE_APPROVATA=1.",
               "Premi «Prova» (codice finto rifiutato apposta: nessun accesso)."],
     "link": [("Google Cloud Console", "https://console.cloud.google.com/apis/credentials"),
              ("Audit API YouTube", "https://support.google.com/youtube/contact/yt_api_form")],
     "costo": "Gratis (quota giornaliera inclusa).", "prova": prova_youtube},
    {"id": "gmail", "nome": "Gmail del salone (accesso Google)", "gruppo": "approvazione", "icona": "✉️",
     "tempo": "30 minuti; verifica Google per Gmail settimane (intanto «utenti di test»)",
     "serve": "Jarvis legge le email del salone (sola lettura) e prepara le risposte.",
     "variabili": [V("GOOGLE_CLIENT_ID", WEB, cosa="client OAuth di Google (c'è già per «Entra con Google»)"),
                   V("GOOGLE_CLIENT_SECRET", WEB, cosa="segreto del client OAuth"),
                   V("POSTA_CHIAVE", TUTTI, cosa="testo a caso di 40+ caratteri: cifra i token di Gmail e dei social")],
     "passi": ["console.cloud.google.com → API e servizi → Libreria → attiva «Gmail API».",
               "Credenziali → il client OAuth web → aggiungi l'URI {base}/api/studio/posta/gmail/ritorno",
               "Schermata di consenso → aggiungi lo scope gmail.readonly. È uno scope «limitato»: la verifica di Google "
               "è lunga (anche una valutazione di sicurezza). Avviala SUBITO.",
               "Per domani: metti il Gmail del salone tra gli «Utenti di test» (funziona subito, ma ogni 7 giorni va ricollegato).",
               "POSTA_CHIAVE: genera un testo a caso (es. con un generatore di password, 48 caratteri) e mettilo sul "
               "gruppo «dealfinder-secrets» (lo legge anche il worker). NON cambiarlo più: i collegamenti salvati diventerebbero illeggibili.",
               "Premi «Prova» (codice finto rifiutato apposta: nessun accesso)."],
     "link": [("Credenziali Google", "https://console.cloud.google.com/apis/credentials"),
              ("Verifica app con scope limitati", "https://support.google.com/cloud/answer/13464321")],
     "costo": "Gratis (la valutazione di sicurezza CASA, se Google la chiede, ha un costo a parte).", "prova": prova_gmail},
    # ---------------------------------------------------------------- 3. il resto
    {"id": "bird", "nome": "WhatsApp aziendale (Bird)", "gruppo": "altri", "icona": "💬", "tempo": "1 ora (+ verifica del numero da Meta)",
     "serve": "I messaggi WhatsApp dei clienti arrivano in Studio, già letti e con la risposta pronta.",
     "variabili": [V("BIRD_API_KEY", WEB, cosa="chiave API dello spazio di lavoro Bird (inizia con bk_)"),
                   V("BIRD_WEBHOOK_SECRET", WEB, cosa="segreto del webhook (inizia con whsec_)"),
                   V("BIRD_REGION", WEB, False, "solo se la chiave non dice la regione (es. eu1)")],
     "passi": ["Apri bird.com/dashboard → collega il numero WhatsApp del salone (Channels → WhatsApp).",
               "Platform tools → API keys → crea una chiave (permessi di lettura) → BIRD_API_KEY sul servizio web.",
               "Platform tools → Webhooks → nuovo endpoint: {base}/api/studio/posta/bird con gli eventi dei messaggi in arrivo.",
               "Copia SUBITO il segreto whsec_ (si vede una volta sola) → BIRD_WEBHOOK_SECRET.",
               "Premi «Prova» (legge solo il nome dello spazio di lavoro). Poi il salone scrive il numero in Studio → Posta."],
     "link": [("Bird dashboard", "https://bird.com/dashboard"), ("Webhooks Bird", "https://bird.com/docs/guides/webhooks")],
     "costo": "A messaggio (prezzi WhatsApp di Meta + Bird): le risposte entro 24 ore costano poco o niente.",
     "prova": prova_bird},
    {"id": "cartesia", "nome": "Voce di Jarvis e dei video (Cartesia)", "gruppo": "altri", "icona": "🔊", "tempo": "10 minuti",
     "serve": "La voce naturale di Jarvis e la voce fuori campo dei video (i video li fa il worker).",
     "variabili": [V("CARTESIA_API_KEY", TUTTI, cosa="chiave API di Cartesia: sito (voce) e worker (video)")],
     "passi": ["Apri play.cartesia.ai → API Keys → «New key».",
               "Mettila come CARTESIA_API_KEY nel gruppo «dealfinder-secrets» (arriva al sito e al worker).",
               "Rifai il deploy di «scovo» e di «scovo-tempo-reale». Premi «Prova» (solo l'elenco delle voci)."],
     "link": [("Chiavi Cartesia", "https://play.cartesia.ai/keys"), ("Prezzi", "https://cartesia.ai/pricing")],
     "costo": "Abbonamento da pochi euro al mese (crediti a caratteri); tetto STUDIO_VOCE_GIORNO per salone.",
     "prova": prova_cartesia},
    {"id": "creatomate", "nome": "Video a modello (Creatomate)", "gruppo": "altri", "icona": "🎬", "tempo": "1 ora (il template)",
     "serve": "Reel delle auto montati su un modello grafico fatto una volta (foto, prezzo, logo).",
     "variabili": [V("CREATOMATE_API_KEY", TUTTI, cosa="chiave del progetto"), V("CREATOMATE_TEMPLATE_ID", TUTTI, cosa="ID del template 9:16")],
     "passi": ["Apri creatomate.com → crea un template 9:16 con gli elementi Foto-1..Foto-10, Titolo, Dettagli, Prezzo, "
               "Punto-1..3, Salone, Telefono, Logo (nomi ESATTI).",
               "Project settings → API key → CREATOMATE_API_KEY; l'ID del template → CREATOMATE_TEMPLATE_ID (nel gruppo).",
               "Premi «Prova» (legge il template, nessun video)."],
     "link": [("Creatomate", "https://creatomate.com/"), ("Prezzi", "https://creatomate.com/pricing")],
     "costo": "Da circa 45 $/mese (~290 reel da 30 s). Facoltativo: senza, i video li fa il motore interno gratis.",
     "prova": prova_creatomate},
    {"id": "submagic", "nome": "Sottotitoli animati (Submagic)", "gruppo": "altri", "icona": "💬", "tempo": "10 minuti",
     "serve": "Sottotitoli animati in italiano sui video.",
     "variabili": [V("SUBMAGIC_API_KEY", TUTTI, cosa="chiave API"), V("SUBMAGIC_TEMPLATE", TUTTI, False, "nome dello stile")],
     "passi": ["Apri submagic.co → piano con API → Settings → API → crea la chiave.",
               "SUBMAGIC_API_KEY nel gruppo. Premi «Prova» (solo l'elenco delle lingue)."],
     "link": [("Submagic API", "https://docs.submagic.co/")],
     "costo": "Piano Business ~41 $/mese (100 minuti API). Facoltativo.", "prova": prova_submagic},
    {"id": "heygen", "nome": "Presentatore virtuale (HeyGen)", "gruppo": "altri", "icona": "🧑‍💼", "tempo": "30 minuti",
     "serve": "Un presentatore che descrive l'auto leggendo solo i dati veri.",
     "variabili": [V("HEYGEN_API_KEY", TUTTI, cosa="chiave API"), V("HEYGEN_AVATAR_ID", TUTTI, cosa="ID dell'avatar"),
                   V("HEYGEN_VOICE_ID", TUTTI, cosa="ID di una voce italiana")],
     "passi": ["Apri app.heygen.com → Settings → API → copia la chiave.",
               "Scegli avatar e voce italiana e copia i loro ID.", "Mettili nel gruppo. Premi «Prova» (legge solo il credito)."],
     "link": [("HeyGen API", "https://docs.heygen.com/")],
     "costo": "A consumo: circa 2-5 $ al minuto di video. Facoltativo.", "prova": prova_heygen},
    {"id": "video_google", "nome": "Video con l'IA di Google", "gruppo": "altri", "icona": "🎥", "tempo": "5 minuti (se Nano Banana c'è)",
     "serve": "Clip in movimento generate dalla foto dell'auto (controllate fotogramma per fotogramma).",
     "variabili": [V("GEMINI_API_KEY", TUTTI, cosa="la stessa di Nano Banana"),
                   V("VIDEO_GOOGLE_ATTIVO", TUTTI, cosa="1 per accendere (costano: accendile quando servono)"),
                   V("VIDEO_GOOGLE_MODELLO", TUTTI, False, "solo per cambiare modello")],
     "passi": ["Serve la stessa chiave di Nano Banana (GEMINI_API_KEY).",
               "Metti VIDEO_GOOGLE_ATTIVO=1 nel gruppo quando volete usarli (sono la parte più cara).",
               "Premi «Prova» (legge solo la scheda del modello)."],
     "link": [("Prezzi Gemini", "https://ai.google.dev/gemini-api/docs/pricing")],
     "costo": "A consumo, alcuni decimi di euro al secondo di video: tetto STUDIO_VIDEO_GIORNO.", "prova": prova_video_google},
    {"id": "foto_ai", "nome": "Foto con l'IA (Photoroom o Claid)", "gruppo": "altri", "icona": "🖼️", "tempo": "10 minuti",
     "serve": "In alternativa a Nano Banana: scontorno e sfondo da salone.",
     "variabili": [V("FOTO_AI_KEY", WEB, cosa="chiave (Photoroom inizia con sk_pr_; oppure «claid:<chiave>»)")],
     "passi": ["Photoroom: app.photoroom.com/api-dashboard → crea la chiave. Claid: claid.ai → API keys.",
               "FOTO_AI_KEY sul servizio web (per Claid scrivi claid:<chiave>). Se c'è FOTO_AI_FORNITORE=nanobanana vince Nano Banana.",
               "Premi «Prova» (Photoroom: legge i crediti; Claid: richiesta vuota rifiutata, nessun credito)."],
     "link": [("Photoroom API", "https://www.photoroom.com/api"), ("Claid API", "https://claid.ai/")],
     "costo": "Pochi centesimi a foto. Facoltativo se c'è Nano Banana.", "prova": prova_foto_ai},
    {"id": "github", "nome": "Richieste di modifica (GitHub + Claude)", "gruppo": "altri", "icona": "🛠️", "tempo": "20 minuti",
     "serve": "Le richieste «vorrei che Studio facesse...» diventano issue su GitHub; l'app Claude prepara la modifica, "
              "la unisci tu dopo averla provata.",
     "variabili": [V("GITHUB_TOKEN", WEB, cosa="token fine-grained (o STUDIO_GITHUB_TOKEN)"),
                   V("STUDIO_RICHIESTE_REPO", WEB, cosa="proprietario/nome del repository"),
                   V("STUDIO_RICHIESTE_AGENTE", WEB, False, "1 = chiedi all'app Claude di preparare la modifica")],
     "passi": ["github.com → Settings → Developer settings → Fine-grained tokens → «Generate new token».",
               "Solo il repository di Skovo; permessi: Issues read/write, Contents read, Metadata read. Scadenza 1 anno.",
               "Sul servizio web: GITHUB_TOKEN e STUDIO_RICHIESTE_REPO (es. skovo/deal-finder).",
               "Installa l'app Claude sul repository: github.com/apps/claude (oppure, dal terminale di Claude Code, /install-github-app).",
               "Nel repository → Settings → Secrets and variables → Actions → aggiungi ANTHROPIC_API_KEY (o CLAUDE_CODE_OAUTH_TOKEN).",
               "STUDIO_RICHIESTE_AGENTE=1 se vuoi che Claude parta da solo su ogni richiesta. Premi «Prova»."],
     "link": [("Token GitHub", "https://github.com/settings/personal-access-tokens/new"),
              ("App Claude per GitHub", "https://github.com/apps/claude"),
              ("Claude Code GitHub Actions", "https://docs.claude.com/en/docs/claude-code/github-actions")],
     "costo": "GitHub gratis; Claude a consumo sulla chiave Anthropic (pochi euro a modifica).", "prova": prova_github},
    {"id": "dominio", "nome": "Dominio del sito del salone", "gruppo": "altri", "icona": "🏷️", "tempo": "30 minuti + DNS (fino a 24 ore)",
     "serve": "Il sito del salone su www.nomesalone.it invece che sull'indirizzo di Skovo.",
     "variabili": [], "manuale": True,
     "passi": ["Il salone scrive il dominio in Studio → Il tuo sito (es. www.wrcauto.it).",
               "Su Render: servizio «scovo» → Settings → Custom Domains → «Add Custom Domain» → www.wrcauto.it.",
               "Nel pannello del dominio (Aruba, Register...) crea il CNAME «www» → scovo.onrender.com; il dominio senza "
               "www con un reindirizzamento a www (o il record A che indica Render).",
               "Aspetta che Render dica «Verified» e il certificato https (minuti, a volte qualche ora).",
               "In Studio → Il tuo sito il salone preme «Controlla il dominio». Premi «Prova» qui."],
     "link": [("Custom domains su Render", "https://render.com/docs/custom-domains")],
     "costo": "Render: incluso. Dominio: 10-20 € l'anno dal registrar.", "prova": prova_dominio},
    {"id": "search_console", "nome": "Google Search Console", "gruppo": "altri", "icona": "🔎", "tempo": "15 minuti",
     "serve": "Google conosce il sito e le auto; si vedono le ricerche che portano clienti.",
     "variabili": [V("GOOGLE_SITE_VERIFICATION", WEB, False, "codice del tag HTML (per il sito Skovo; i saloni lo mettono da Studio)")],
     "passi": ["search.google.com/search-console → «Aggiungi proprietà» → Prefisso URL → {base}/",
               "Verifica con «Tag HTML»: copia SOLO il codice dentro content=\"...\" → GOOGLE_SITE_VERIFICATION sul servizio web.",
               "Dopo il deploy premi «Prova», poi «Verifica» su Search Console e aggiungi la Sitemap (sitemap.xml).",
               "Per il sito del salone: in Studio → Il tuo sito il salone incolla il SUO codice (Jarvis lo guida)."],
     "link": [("Search Console", "https://search.google.com/search-console")],
     "costo": "Gratis.", "prova": prova_search_console},
    {"id": "estensione", "nome": f"Estensione Chrome {VERSIONE_ESTENSIONE}", "gruppo": "altri", "icona": "🧩", "tempo": "10 minuti sul computer del salone",
     "serve": "Pubblica e aggiorna i prezzi su Subito, AutoScout24 e gli altri portali dal Chrome del salone; Jarvis nel browser.",
     "variabili": [], "manuale": True,
     "passi": ["Sul computer del salone apri il gestionale → scheda Canali → «Installa l'estensione» → scarica estensione_chrome.zip.",
               "Estrai lo zip (tasto destro → Estrai tutto): esce la cartella estensione_chrome.",
               "In Chrome scrivi chrome://extensions e accendi «Modalità sviluppatore» (in alto a destra).",
               "«Carica estensione non pacchettizzata» → scegli la cartella estratta.",
               f"Nel popup dell'estensione deve esserci «{VERSIONE_ESTENSIONE}». Per aggiornare: estrai il nuovo zip sopra la "
               "cartella di prima e premi ↻ sull'estensione.",
               "Ricarica il gestionale: compare «Estensione installata». Premi «Prova» qui."],
     "link": [("Gestionale (scheda Canali)", "/gestionale")],
     "costo": "Gratis.", "prova": prova_estensione},
    # ondata4-browser-cloud: il browser di Jarvis nel cloud (siti pubblici, senza installare niente sul PC del salone)
    {"id": "browser_cloud", "nome": "Browser di Jarvis nel cloud (Browserbase)", "gruppo": "altri", "icona": "☁️",
     "tempo": "10 minuti",
     "serve": "Jarvis cerca ricambi, confronta prezzi e legge annunci sui siti pubblici SUBITO, da un browser suo nel "
              "cloud, senza l'estensione sul PC del salone (per i siti con l'account del salone resta il suo Chrome).",
     "variabili": [V("BROWSER_CLOUD_KEY", WEB, cosa="API key di Browserbase (Settings → API Keys)"),
                   V("BROWSER_CLOUD_FORNITORE", WEB, False, "browserbase (predefinito) | browserless | steel | cdp"),
                   V("BROWSER_CLOUD_REGIONE", WEB, False, "eu-central-1 = Francoforte (predefinita, come il server)"),
                   V("BROWSER_CLOUD_URL", WEB, False, "solo con «cdp»: indirizzo wss:// di un browser remoto")],
     "passi": ["Apri browserbase.com → «Sign up» con l'email di Skovo e scegli il piano Developer (20 $ al mese, 100 ore).",
               "Settings → API Keys → copia la chiave.",
               "Mettila in BROWSER_CLOUD_KEY sul servizio web «scovo» (la regione è già Francoforte, in Europa).",
               "Premi «Prova» qui: controlla la chiave senza aprire browser. Poi a Jarvis: «cerca le pastiglie della Golf 7 su amazon.it».",
               "Amazon e i fornitori vanno messi nei siti consentiti (Studio → Browser): le regole sono le stesse dell'estensione."],
     "link": [("Browserbase", "https://www.browserbase.com/"), ("Prezzi", "https://www.browserbase.com/pricing"),
              ("Regioni", "https://docs.browserbase.com/features/multi-region")],
     "costo": "Developer 20 $/mese con 100 ore di browser (poi 0,12 $/ora); un compito dura pochi minuti.",
     "prova": prova_browser_cloud},
    {"id": "mobilede", "nome": "mobile.de (Seller-API)", "gruppo": "altri", "icona": "🇩🇪", "tempo": "pochi giorni (lo attiva mobile.de)",
     "serve": "Pubblicare e togliere le auto su mobile.de da solo, anche a computer spento.",
     "variabili": [], "manuale": True,
     "passi": ["Lo fa il salone: scrive a service@team.mobile.de con il suo numero cliente e chiede la «Seller-API».",
               "mobile.de manda utente e password SOLO per l'API (non quelli del sito).",
               "Il salone li incolla in Studio → Portali → mobile.de: si provano subito e si salvano cifrati (POSTA_CHIAVE).",
               "Premi «Prova» qui: legge la lista annunci con la chiave del salone (nessun annuncio cambiato)."],
     "link": [("Seller-API mobile.de", "https://services.mobile.de/docs/seller-api.html")],
     "costo": "Incluso nell'abbonamento mobile.de del salone.", "prova": prova_mobilede},
    # ---------------------------------------------------------------- 4. trovate nel codice, facoltative
    {"id": "voce_altra", "nome": "Voce di riserva (OpenAI o ElevenLabs)", "gruppo": "facoltativi", "icona": "🗣️", "tempo": "10 minuti",
     "serve": "Voce e trascrizione di riserva se manca Cartesia (STUDIO_VOCE sceglie quale).",
     "variabili": [V("OPENAI_API_KEY", TUTTI, False, "chiave OpenAI"), V("ELEVENLABS_API_KEY", TUTTI, False, "chiave ElevenLabs"),
                   V("STUDIO_VOCE", WEB, False, "cartesia | openai | elevenlabs")],
     "passi": ["Serve solo se non usate Cartesia.", "platform.openai.com → API keys (oppure elevenlabs.io → Profile → API key).",
               "Mettila nel gruppo. Premi «Prova» (solo elenco/profilo, gratis)."],
     "link": [("OpenAI API keys", "https://platform.openai.com/api-keys")],
     "costo": "A consumo, pochi centesimi al minuto.", "prova": prova_voce_altra, "almeno_una": True},
    {"id": "fattura", "nome": "Fattura elettronica (Fatture in Cloud)", "gruppo": "facoltativi", "icona": "🧾", "tempo": "15 minuti",
     "serve": "Invio delle fatture allo SDI e lettura delle fatture dei fornitori.",
     "variabili": [V("FATTURA_API_KEY", WEB, cosa="fattureincloud:<token> (o fattureincloud:<id_azienda>:<token>)")],
     "passi": ["Su Fatture in Cloud del salone: Impostazioni → Applicazioni collegate → crea un token (permessi fatture).",
               "FATTURA_API_KEY=fattureincloud:<token> sul servizio web. Premi «Prova» (solo l'elenco delle aziende)."],
     "link": [("Fatture in Cloud API", "https://developers.fattureincloud.it/")],
     "costo": "Incluso nell'abbonamento Fatture in Cloud del salone.", "prova": prova_fattura},
    {"id": "firma", "nome": "Firma elettronica (Yousign)", "gruppo": "facoltativi", "icona": "✍️", "tempo": "15 minuti",
     "serve": "Contratti di vendita firmati dal cliente con un SMS.",
     "variabili": [V("FIRMA_API_KEY", WEB, cosa="yousign:<chiave> (o yousign-sandbox:<chiave> per provare)")],
     "passi": ["yousign.com → Developers → API keys → crea la chiave (prima in sandbox).",
               "FIRMA_API_KEY sul servizio web. Premi «Prova» (solo l'elenco, nessuna firma inviata)."],
     "link": [("Yousign API", "https://developers.yousign.com/")],
     "costo": "Abbonamento Yousign con API (decine di euro al mese).", "prova": prova_firma},
    {"id": "targhe", "nome": "Dati dalla targa (Openapi)", "gruppo": "facoltativi", "icona": "🔢", "tempo": "15 minuti",
     "serve": "Marca, modello e dati tecnici dalla targa.",
     "variabili": [V("OPENAPI_TOKEN", TUTTI, cosa="token di openapi.it")],
     "passi": ["console.openapi.com → crea un token con il servizio visure targa.", "OPENAPI_TOKEN nel gruppo. Premi «Prova»."],
     "link": [("Openapi", "https://console.openapi.com/")],
     "costo": "A visura (pochi centesimi).", "prova": prova_targhe},
]
PER_ID = {c["id"]: c for c in CATALOGO}
GRUPPI = [("subito", "1. Subito, senza attese"), ("approvazione", "2. Da avviare subito: approvazioni lunghe"),
          ("altri", "3. Gli altri collegamenti"), ("facoltativi", "4. Facoltativi (trovati nel codice)")]

# variabili lette dal codice di Studio che NON sono collegamenti (manopole, tetti, prove): il test controlla che ogni
# variabile letta dal codice stia nel catalogo o qui, così una chiave nuova non resta fuori dalla pagina.
NON_COLLEGAMENTI = {
    "DATABASE_URL", "PORT", "PYTEST_CURRENT_TEST", "SITO_URL", "ZONA_SITO", "AI_PROVIDER", "AI_MODEL_DEEP", "AI_MODEL_FAST",
    "STUDIO_B2B_MODEL", "STUDIO_BROWSER_LOCALE", "STUDIO_BROWSER_MODEL", "STUDIO_BROWSER_PASSI", "STUDIO_BROWSER_SPESA_GIORNO",
    "STUDIO_BROWSER_STRUMENTI", "STUDIO_CACHE", "STUDIO_CONTI_MODEL", "STUDIO_GERMANIA_GIORNO", "STUDIO_LIBRETTO_GIORNO",
    "STUDIO_LIMITE_GIORNO", "STUDIO_NOTIFICHE", "STUDIO_NOTIFICHE_S", "STUDIO_POSTA_MODEL", "STUDIO_PUSH_HOST",
    "STUDIO_RETE_NEI_TEST", "STUDIO_SERVIZI_OGNI_S", "STUDIO_SOTTOFONDO", "STUDIO_SOTTOFONDO_S", "STUDIO_VIDEO_CLIP_MB",
    "STUDIO_VIDEO_DOVE", "STUDIO_VIDEO_GIORNI", "STUDIO_VIDEO_GIORNO", "STUDIO_VIDEO_GIRO_S", "STUDIO_VIDEO_LATO",
    "STUDIO_VIDEO_MODEL", "STUDIO_VIDEO_PEZZO_KB", "STUDIO_VIDEO_PRESET", "STUDIO_VIDEO_SCALA", "STUDIO_VIDEO_SPAZIO_MB",
    "STUDIO_VIDEO_TEMPO_S", "STUDIO_VIDEO_THREADS", "STUDIO_VOCE_GIORNO", "POSTA_GIORNI", "POSTA_GMAIL_OGNI_S",
    "NANOBANANA_MODELLO_COPERTINA", "GOOGLE_AI_KEY", "STUDIO_GITHUB_TOKEN", "STUDIO_CONTI_RITORNO",
    "FOTO_AVVOCATO_SEMPRE", "FOTO_CONTROLLORE_MODELLO", "FOTO_CONTROLLO_SOGLIE", "FOTO_RITENTATIVI",
    "STUDIO_B2B_LINK_GIORNI", "STUDIO_VIDEO_MEMORIA_MIN_MB", "STUDIO_VIDEO_WORKER",   # unione ondata 4 (sicurezza, pubblicazione)
    "BROWSER_CLOUD_LOCALE", "BROWSER_CLOUD_MINUTI", "BROWSER_CLOUD_COSTO_ORA", "BROWSER_CLOUD_PROGETTO", "PLAYWRIGHT_BROWSERS_PATH",   # ondata4-browser-cloud
    # voce: modelli e voci (le chiavi sono nel catalogo: Cartesia, OpenAI, ElevenLabs)
    "CARTESIA_MODEL", "CARTESIA_STT_MODEL", "ELEVENLABS_MODEL", "ELEVENLABS_VOICE_ID", "VOCE_ID", "VOCE_ISTRUZIONI",
    "VOCE_OPENAI", "VOCE_OPENAI_MODEL", "VOCE_PROVIDER", "VOCE_STT_MODEL",
}


# ================================================================== stato (admin)
_PROVE: dict = {}                    # id -> {"ok", "frase", "quando"} (memoria del processo)
_ULTIMA: dict = {}
_lock = threading.Lock()


def _var_presente(nome: str) -> bool:
    if nome == "GEMINI_API_KEY":
        return presente("GEMINI_API_KEY") or presente("GOOGLE_AI_KEY")
    if nome == "GITHUB_TOKEN":
        return presente("GITHUB_TOKEN") or presente("STUDIO_GITHUB_TOKEN")
    return presente(nome)


def stato_di(c: dict) -> tuple[str, str]:
    """(attivo|manca|da_verificare, motivo breve)."""
    prova = _PROVE.get(c["id"])
    if c.get("manuale"):
        if prova and prova["ok"]:
            return "attivo", "provato"
        return "da_verificare", "passo a mano: si conferma con «Prova»" if not prova else "l'ultima prova non è andata"
    obbl = [v["nome"] for v in c["variabili"] if v["obbligatoria"]]
    if c.get("almeno_una") or not obbl:
        obbl_ok = any(_var_presente(v["nome"]) for v in c["variabili"])
        n_ok, n_tot = (1 if obbl_ok else 0), 1
    else:
        n_ok, n_tot = sum(1 for n in obbl if _var_presente(n)), len(obbl)
    if n_ok == 0:
        return "manca", "nessuna variabile messa"
    if n_ok < n_tot:
        return "da_verificare", "manca qualche variabile"
    if prova and not prova["ok"]:
        return "da_verificare", "l'ultima prova non è andata"
    return "attivo", "provato" if prova else "variabili messe (premi «Prova» per esserne sicuro)"


def _riempi(testo: str) -> str:
    return testo.replace("{base}", base_url())


def scheda(c: dict) -> dict:
    st, motivo = stato_di(c)
    prova = _PROVE.get(c["id"])
    return {"id": c["id"], "nome": c["nome"], "gruppo": c["gruppo"], "icona": c.get("icona", ""), "serve": c["serve"],
            "stato": st, "motivo": motivo, "tempo": c.get("tempo", ""), "costo": c.get("costo", ""),
            "variabili": [{**v, "presente": _var_presente(v["nome"]), "dove": SERVIZI[v["servizio"]]} for v in c["variabili"]],
            "passi": [_riempi(p) for p in c["passi"]], "link": [{"testo": t, "url": u} for t, u in c.get("link", [])],
            "render": RENDER_GRUPPO if any(v["servizio"] == TUTTI for v in c["variabili"]) else (RENDER_WEB if c["variabili"] else ""),
            "prova": bool(c.get("prova")),
            "ultima_prova": ({"ok": prova["ok"], "frase": prova["frase"], "quando": prova["quando"]} if prova else None)}


def elenco_admin() -> dict:
    schede = [scheda(c) for c in CATALOGO]
    conta = {k: sum(1 for s in schede if s["stato"] == k) for k in ("attivo", "manca", "da_verificare")}
    return {"collegamenti": schede, "gruppi": [{"id": g, "titolo": t} for g, t in GRUPPI], "conta": conta,
            "base": base_url(), "nota": "Qui vedi SOLO se una variabile c'è (sì/no): il valore non si mostra mai."}


def prova(cid: str, adesso: float | None = None) -> dict:
    c = PER_ID.get(str(cid or ""))
    if not c or not c.get("prova"):
        raise D.Errore("collegamento sconosciuto")
    t = time.monotonic() if adesso is None else adesso
    with _lock:
        if t - _ULTIMA.get(c["id"], -1e9) < PAUSA_PROVA_S:
            raise D.Errore("sto già provando: aspetta un attimo")
        _ULTIMA[c["id"]] = t
    try:
        out = c["prova"]()
    except Exception as e:                    # mai il messaggio dell'eccezione: potrebbe contenere un valore
        log.warning("COLLEGAMENTI prova %s: %s", c["id"], type(e).__name__)
        out = _no("La prova si è fermata per un errore imprevisto: riprova; se resta, guarda i log di Render.")
    out = {"ok": bool(out.get("ok")), "frase": _pulisci(str(out.get("frase") or ""))}
    out["quando"] = time.strftime("%d/%m %H:%M")
    _PROVE[c["id"]] = out
    log.info("COLLEGAMENTI prova %s: %s", c["id"], "ok" if out["ok"] else "no")
    return {**out, "collegamento": scheda(c)}


def _pulisci(frase: str) -> str:
    """Rete di sicurezza: se per sbaglio un valore di una variabile finisse nella frase, si toglie."""
    for c in CATALOGO:
        for v in c["variabili"] + [{"nome": "GOOGLE_AI_KEY"}, {"nome": "STUDIO_GITHUB_TOKEN"}]:
            val = _c(v["nome"])
            if len(val) >= 6 and val in frase and v["nome"] not in ("PUBLIC_URL",):
                frase = frase.replace(val, "•••")
    return frase[:600]


# ================================================================== lato salone: «Da completare» e Jarvis
def _prova_riga(f, *a):
    try:
        return f(*a)
    except Exception as e:
        log.info("COLLEGAMENTI salone: %s %s", getattr(f, "__name__", "?"), type(e).__name__)
        return None


def _annulla(conn):
    try:
        conn.rollback()
    except Exception:
        pass


def _q(conn, sql, p=()):
    try:
        return conn.execute(sql, p).fetchone()
    except Exception:
        _annulla(conn)
        return None


def _posta(conn, did):
    from . import studio_posta as P
    return P.collegamenti(conn, did)


def _social(conn, did):
    from . import studio_social as SO
    return SO.collegati(conn, did)


def _sito(conn, did):
    r = _q(conn, "SELECT s.dominio, s.google_verifica, s.dominio_ok_il, g.sito_attivo FROM gestionale_saloni g "
                 "LEFT JOIN studio_sito s ON s.dealer_id = g.dealer_id WHERE g.dealer_id=%s", (did,))
    if r is None:
        r = _q(conn, "SELECT dominio, google_verifica FROM studio_sito WHERE dealer_id=%s", (did,))
    return dict(r) if r else None


def _dominio_ok(s: dict) -> bool:
    try:
        from . import studio_sito as SI
        return bool(SI.dominio_ok(s))
    except Exception:
        return bool(s.get("dominio") and s.get("dominio_ok_il"))


SALONE: list[dict] = [
    {"chiave": "whatsapp", "ic": "💬", "nome": "WhatsApp aziendale", "dove": "posta", "parole": ["whatsapp", "wa"],
     "cosa": "I messaggi dei clienti arrivano qui, già letti e con la risposta pronta.",
     "passi": ["Apri la sezione «Posta».", "Nella riga «WhatsApp aziendale» tocca «Collega».",
               "Scrivi il numero WhatsApp del salone (quello attivato con Skovo) e conferma.",
               "Fatto: manda un messaggio di prova al numero e lo vedi comparire in Posta."]},
    {"chiave": "gmail", "ic": "✉️", "nome": "Gmail", "dove": "posta", "parole": ["gmail", "email", "mail", "posta"],
     "cosa": "Leggo io le email: preventivi, ricambi, appuntamenti.",
     "passi": ["Tocca «Collega Gmail» (qui o nella sezione Posta).", "Scegli l'account Google del salone.",
               "Google chiede il permesso di LEGGERE le email (non scrivo né cancello niente): tocca «Consenti».",
               "Se Google dice «app non verificata», tocca «Avanzate» → «Vai a Skovo»: è normale nei primi giorni."]},
    {"chiave": "notifiche", "ic": "🔔", "nome": "Notifiche sul telefono", "dove": "notifiche", "parole": ["notifiche", "notifica", "avvisi"],
     "cosa": "Promemoria e avvisi all'ora giusta, anche a schermo spento.",
     "passi": ["Apri Studio dal telefono (meglio: «Aggiungi a schermata Home»).", "Apri la sezione «Notifiche» e tocca «Attiva».",
               "Il telefono chiede il permesso: tocca «Consenti».", "Su iPhone: prima aggiungi Studio alla schermata Home, poi aprilo da lì."]},
    {"chiave": "banca", "ic": "🏦", "nome": "Banca", "dove": "conti", "parole": ["banca", "conto", "conti", "estratto"],
     "cosa": "Saldo e movimenti del conto si aggiornano da soli (sola lettura).",
     "passi": ["Apri la sezione «Conti» e tocca «Collega la banca».", "Scegli la tua banca dall'elenco.",
               "Entri nel sito della TUA banca e dai il consenso (sola lettura, 180 giorni): la password la metti solo lì.",
               "Torni in Studio: i movimenti arrivano da soli. Intanto puoi caricare l'estratto conto da file."]},
    {"chiave": "instagram", "ic": "📸", "nome": "Instagram e Facebook", "dove": "social", "parole": ["instagram", "facebook", "meta", "insta"],
     "cosa": "Pubblico i reel delle auto, sempre dopo il tuo sì.",
     "passi": ["Serve un Instagram «professionale» (Impostazioni → Tipo di account) collegato alla Pagina Facebook del salone.",
               "Apri la sezione «Social» e tocca «Collega» accanto a Instagram e Facebook.",
               "Entra con il Facebook del titolare (quello che gestisce la Pagina) e spunta la Pagina e l'Instagram del salone.",
               "Tocca «Salva»: torni in Studio e vedi «collegato»."]},
    {"chiave": "tiktok", "ic": "🎵", "nome": "TikTok", "dove": "social", "parole": ["tiktok", "tik tok"],
     "cosa": "Pubblico i video delle auto su TikTok.",
     "passi": ["Apri la sezione «Social» e tocca «Collega» accanto a TikTok.", "Entra con il TikTok del salone e tocca «Autorizza».",
               "Nei primi giorni i video escono privati finché TikTok approva Skovo: poi diventano pubblici da soli."]},
    {"chiave": "youtube", "ic": "▶️", "nome": "YouTube", "dove": "social", "parole": ["youtube", "shorts"],
     "cosa": "Pubblico gli Shorts delle auto sul canale del salone.",
     "passi": ["Apri la sezione «Social» e tocca «Collega» accanto a YouTube.", "Scegli l'account Google con il canale del salone.",
               "Tocca «Consenti». Nei primi giorni i video escono privati finché Google approva Skovo."]},
    {"chiave": "dominio", "ic": "🏷️", "nome": "Dominio del sito", "dove": "sito", "parole": ["dominio", "www", "indirizzo del sito"],
     "cosa": "Il tuo sito su www.nomesalone.it.",
     "passi": ["Apri «Il tuo sito» e scrivi il tuo dominio (es. www.nomesalone.it).",
               "Nel pannello dove hai comprato il dominio (Aruba, Register...) crea un record CNAME: nome «www», valore scovo.onrender.com.",
               "Avvisa Skovo: lo aggiunge dalla sua parte (pochi minuti).", "Quando funziona, in «Il tuo sito» tocca «Controlla il dominio»."]},
    {"chiave": "search_console", "ic": "🔎", "nome": "Google Search Console", "dove": "sito", "parole": ["search console", "google", "trovare su google"],
     "cosa": "Google conosce il tuo sito e le tue auto: più clienti dalle ricerche.",
     "passi": ["Apri search.google.com/search-console con il Google del salone → «Aggiungi proprietà» → Prefisso URL → l'indirizzo del sito.",
               "Scegli «Tag HTML» e copia solo il codice dentro content=\"...\".",
               "Incollalo in «Il tuo sito» → «Codice di Google» e poi premi «Verifica» su Google.",
               "In Search Console → Sitemap aggiungi sitemap.xml."]},
    {"chiave": "estensione", "ic": "🧩", "nome": "Estensione per Chrome (sul computer)", "dove": None, "link": "/gestionale",
     "parole": ["estensione", "chrome", "plugin"],
     "cosa": "Pubblica e aggiorna i prezzi sui portali dal computer del salone.",
     "passi": ["Sul computer apri il gestionale → scheda «Canali» → «Installa l'estensione» e scarica lo zip.",
               "Estrai lo zip; in Chrome scrivi chrome://extensions e accendi «Modalità sviluppatore».",
               "Premi «Carica estensione non pacchettizzata» e scegli la cartella estratta.",
               f"Nel popup deve esserci la versione {VERSIONE_ESTENSIONE}. Lascia Chrome aperto: fa tutto lui."]},
    {"chiave": "portali", "ic": "🚗", "nome": "Portali (Subito, AutoScout24, mobile.de...)", "dove": "portali",
     "parole": ["portali", "portale", "subito", "autoscout", "mobile.de", "mobile de"],
     "cosa": "Metti e togli le auto dai portali a voce.",
     "passi": ["Con l'estensione installata, apri ogni portale in Chrome ed entra come sempre (la password la metti solo tu).",
               "Me ne accorgo da solo: nella sezione «Portali» il portale diventa «collegato».",
               "mobile.de: chiedi a mobile.de la «Seller-API» e incolla utente e password dell'API in Portali → mobile.de."]},
    {"chiave": "codice", "ic": "🔐", "nome": "Codice del titolare", "dove": "su_misura", "parole": ["codice", "pin", "titolare"],
     "cosa": "Prezzi e regole del salone li cambia solo chi conosce il codice.",
     "passi": ["Apri la sezione «Su misura».", "Tocca «Metti il codice del titolare» e scegli 4-8 cifre (non la data di nascita).",
               "Da quel telefono resti sbloccato per 12 ore; gli altri telefoni lo chiedono prima di cambiare i parametri."]},
]
PER_CHIAVE = {x["chiave"]: x for x in SALONE}


def _stato_salone(conn, did: int) -> dict:
    """{chiave: (fatto: bool, nota: str, disponibile: bool)} con i dati che i moduli hanno già."""
    out: dict = {}
    po = _prova_riga(_posta, conn, did) or {}
    w = po.get("whatsapp")
    out["whatsapp"] = (bool(w) and (w or {}).get("stato") != "errore", "Da ricollegare" if (w or {}).get("stato") == "errore" else "",
                       True)
    g = po.get("gmail")
    out["gmail"] = (bool(g) and g.get("stato") != "errore", "Da ricollegare" if (g or {}).get("stato") == "errore" else "",
                    bool(po.get("gmail_disponibile") or g))
    try:
        from . import studio_notifiche as N
        conf = N.configurate()
        n_tel = len(N.dispositivi(conn, did)) if conf else 0
    except Exception:
        _annulla(conn)
        conf, n_tel = False, 0
    out["notifiche"] = (n_tel > 0, "", conf)
    try:
        from . import studio_conti as CO
        col = CO.stato_collegamento(conn, did)
        r = _q(conn, "SELECT count(*) FILTER (WHERE origine='provider' AND attivo) AS n, "
                     "count(*) FILTER (WHERE origine='provider' AND attivo AND consenso_scade < now()) AS scaduti "
                     "FROM studio_conti_banca WHERE dealer_id=%s", (did,)) or {}
        n, scaduti = int(r.get("n") or 0), int(r.get("scaduti") or 0)
        out["banca"] = (n > 0 and not scaduti, "Consenso scaduto" if scaduti else "", bool(col.get("attivo")))
    except Exception:
        _annulla(conn)
        out["banca"] = (False, "", False)
    so = _prova_riga(_social, conn, did) or {}
    try:
        from . import studio_social as SO
        disp = {"meta": SO.disponibile("meta"), "tiktok": SO.disponibile("tiktok"), "google": SO.disponibile("google")}
    except Exception:
        disp = {"meta": False, "tiktok": False, "google": False}

    def soc(*reti):
        acc = [so.get(r) for r in reti if so.get(r)]
        err = any((a or {}).get("stato") not in (None, "attivo") for a in acc)
        return bool(acc) and not err, ("Da ricollegare" if err else "")
    out["instagram"] = (*soc("instagram", "facebook"), disp["meta"])
    out["tiktok"] = (*soc("tiktok"), disp["tiktok"])
    out["youtube"] = (*soc("youtube"), disp["google"])
    s = _sito(conn, did)
    sito_ok = bool(s and s.get("sito_attivo", True))
    out["dominio"] = (bool(s and s.get("dominio") and _dominio_ok(s)),
                      "Da controllare" if s and s.get("dominio") and not _dominio_ok(s) else "", sito_ok)
    out["search_console"] = (bool(s and s.get("google_verifica")), "", sito_ok)
    try:
        from . import studio_portali as SP
        coll = SP.collegamenti(conn, did)
        est = SP.estensione(conn, did, coll)
        out["estensione"] = (est["stato"] == "accesa" or est["stato"] == "spenta",
                             "Da aggiornare" if est.get("versione") and str(est["versione"]) != VERSIONE_ESTENSIONE else "", True)
        portali = [k for k in coll if k not in ("feed", "estensione")]
        out["portali"] = (bool(portali), "", True)
    except Exception:
        _annulla(conn)
        out["estensione"] = (False, "", True)
        out["portali"] = (False, "", True)
    r = _q(conn, "SELECT pin_hash FROM studio_su_misura WHERE dealer_id=%s", (did,))
    out["codice"] = (bool(r and r.get("pin_hash")), "", True)
    return out


def elenco_salone(conn, did: int, a: dict | None = None) -> dict:
    st = _stato_salone(conn, did)
    righe, attesa = [], []
    for x in SALONE:
        fatto, nota, disp = st.get(x["chiave"], (False, "", True))
        r = {"chiave": x["chiave"], "ic": x["ic"], "nome": x["nome"], "cosa": x["cosa"], "passi": list(x["passi"]),
             "dove": x.get("dove"), "link": x.get("link"), "fatto": bool(fatto), "nota": nota, "disponibile": bool(disp),
             "chiedi": f"Come collego {x['nome'].split(' (')[0].split(' e ')[0]}?"}
        (righe if disp else attesa).append(r)
    fatti = sum(1 for r in righe if r["fatto"])
    return {"righe": righe, "in_preparazione": attesa, "fatti": fatti, "totale": len(righe),
            "risposta": frase_mancano(righe, attesa)}


def frase_mancano(righe: list, attesa: list) -> str:
    manca = [r["nome"] for r in righe if not r["fatto"]]
    if not manca:
        s = "Hai collegato tutto quello che si può collegare adesso. Bravo!"
    else:
        s = (f"Mancano {len(manca)} cose da collegare: " + ", ".join(manca[:6]) + ("..." if len(manca) > 6 else "") +
             f". Ti consiglio di partire da {manca[0]}: dimmi «come collego {manca[0].split(' (')[0]}?» e ti guido passo passo.")
    if attesa:
        s += " " + ", ".join(r["nome"] for r in attesa) + (" li sta preparando" if len(attesa) > 1 else " lo sta preparando") + " Skovo."
    return s


def _trova(cosa: str) -> dict | None:
    t = " " + re.sub(r"[^a-z0-9. ]+", " ", str(cosa or "").lower()) + " "
    for x in SALONE:
        if x["chiave"] in t or any(f" {p} " in t or (len(p) > 4 and p in t) for p in x["parole"]):
            return x
    return None


def guida_salone(conn, did: int, a: dict) -> dict:
    x = _trova(a.get("cosa") or a.get("testo") or "")
    if not x:
        el = elenco_salone(conn, did)
        return {"trovato": False, "risposta": "Non ho capito cosa vuoi collegare. " + el["risposta"],
                "possibili": [r["nome"] for r in el["righe"]]}
    st = _stato_salone(conn, did).get(x["chiave"], (False, "", True))
    try:
        passo = D.intero(a.get("passo"), "passo", 1, 1000)
    except D.Errore:
        passo = None
    passi = x["passi"]
    if st[0]:
        risposta = f"{x['nome']} è già collegato. " + ("Se vuoi ricollegarlo: " + passi[0] if passi else "")
    elif not st[2]:
        risposta = (f"{x['nome']} non si può ancora collegare: lo sta preparando Skovo dalla sua parte. "
                    "Te lo dico io appena è pronto.")
    elif passo:
        i = min(passo, len(passi)) - 1
        risposta = f"Passo {i + 1} di {len(passi)}: {passi[i]}" + (" Dimmi «fatto» e andiamo avanti." if i + 1 < len(passi) else " Finito!")
    else:
        risposta = (f"Per collegare {x['nome']} sono {len(passi)} passi. Il primo: {passi[0]} "
                    "Quando hai fatto dimmi «fatto» e ti dico il prossimo.")
    out = {"trovato": True, "chiave": x["chiave"], "nome": x["nome"], "fatto": st[0], "disponibile": st[2],
           "passi": passi, "risposta": risposta}
    if x.get("dove"):
        out["_schermo"] = {"riquadri": [{"titolo": f"Come collego {x['nome']}", "tabella": {
            "colonne": ["Passo", "Cosa fare"], "righe": [[str(i + 1), p] for i, p in enumerate(passi)]}}]}
    return out


def _g_stato(conn, user, a):
    return elenco_salone(conn, user["id"], a)


def _g_guida(conn, user, a):
    return guida_salone(conn, user["id"], a)


_S, _I = "string", "integer"
STRUMENTI = [
    ("collegamenti_stato", "\"Cosa manca da collegare?\": cosa il salone ha già collegato (WhatsApp, Gmail, notifiche, "
                           "banca, Instagram/Facebook, TikTok, YouTube, dominio, Search Console, estensione Chrome, "
                           "portali, codice del titolare) e cosa manca.", {}, [], False),
    ("collegamenti_guida", "Guida passo passo per collegare una cosa (\"come collego Instagram?\"). cosa: cosa collegare; "
                           "passo: il numero del passo da dire (1 = il primo; dopo «fatto» il successivo).",
     {"cosa": {"type": _S}, "passo": {"type": _I}}, ["cosa"], False),
]
GESTORI = {"collegamenti_stato": _g_stato, "collegamenti_guida": _g_guida}
PROMPT = ("Collegamenti: \"cosa manca da collegare?\" = collegamenti_stato. \"Come collego X?\" = collegamenti_guida (cosa=X): "
          "di' UN passo alla volta; dopo «fatto» richiama con passo+1. Mai chiedere password o chiavi: si mettono solo sul "
          "sito della piattaforma.")


# ================================================================== rotte
def _admin_rotta(fn):
    """Accesso di Studio (401/403 come le altre), corpo valido (400), poi SOLO amministratori di Skovo (ruolo riletto
    dal database, senza memoria)."""
    async def rotta(request):
        from starlette.concurrency import run_in_threadpool
        from . import studio_api as SA
        u = SA._utente(request)
        a = SA._valida(await SA._corpo(request))
        if u.get("role") != "admin":
            SA._app().err(403, "Solo amministratori di Skovo")
        SA._app().current_user(request, admin=True)

        def lavoro():
            try:
                return fn(a), 200
            except D.Errore as e:
                return {"errore": str(e), "error": str(e), "ok": False}, 400
        out, st = await run_in_threadpool(lavoro)
        return SA._json(out, st)
    return rotta


async def _salone_rotta(request):
    from . import studio_api as SA
    return await SA.api(elenco_salone)(request)


ROTTE = [
    Route("/api/studio/collegamenti", _salone_rotta),
    Route("/api/studio/admin/collegamenti", _admin_rotta(lambda a: elenco_admin())),
    Route("/api/studio/admin/collegamenti/prova", _admin_rotta(lambda a: prova(a.get("id"))), methods=["POST"]),
]
