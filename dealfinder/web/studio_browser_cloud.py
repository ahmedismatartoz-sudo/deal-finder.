"""Jarvis nel browser, il SECONDO BRACCIO: un browser nel cloud (ondata 4, area browser-cloud, 13/12).

Le "mani" di Jarvis nel browser sono due attuatori con gli stessi comandi (quelli dello strumento ufficiale per il
browser: navigate, screenshot, left_click, type, scroll, read_page, find, get_page_text, form_input, schede...):

  - ESTENSIONE (studio_browser.py + estensione_chrome/lib/jarvis.js e lib/mani.js): il Chrome del salone, con le
    sessioni già aperte dal titolare. Serve per i siti dove il salone è entrato col SUO account (portali, area
    fornitori, carrello a suo nome, messaggi, rinnovi).
  - CLOUD (questo file): un Chromium nuovo e vuoto in un servizio remoto, comandato con Playwright via CDP. Serve per
    i siti pubblici, SUBITO, senza installare niente sul PC del salone: cercare ricambi su Amazon o sui cataloghi dei
    fornitori, confrontare prezzi, leggere un annuncio, controllare un sito.

Il "cervello" e le REGOLE sono gli stessi per tutti e due: il giro passa da studio_browser.passo() (siti consentiti,
banche mai, conferme, acquisto/invio ordine mai, injection, tetti di passi e spesa, notte, STOP, registro). Nella
pagina del browser nel cloud gira lo STESSO lib/mani.js dell'estensione (campi protetti, «Invia ordine»/«Acquista ora»
mai, conferma per inviare/pubblicare/cancellare): le regole sono identiche perché il codice è lo stesso.
In più, solo qui:
  - sessione EFFIMERA per compito: contesto nuovo, nessun cookie o login del salone copiato, chiusa a fine compito;
  - niente login: se serve entrare in un account Jarvis si ferma e dice di usare il Chrome del salone;
  - CAPTCHA («non sono un robot»): MAI aggirato (nessun risolutore acceso, solveCaptchas=false): Jarvis si ferma e
    lo dice;
  - rete: le richieste verso banche e pagamenti si bloccano, le pagine principali fuori dai siti consentiti non si
    aprono (nemmeno dopo un reindirizzamento), niente download;
  - tetto di tempo per compito (BROWSER_CLOUD_MINUTI, 10) e costo del tempo di browser contato nella spesa del compito
    e del giorno (BROWSER_CLOUD_COSTO_ORA, 0,12 $ l'ora);
  - un compito alla volta nel processo (memoria del servizio web: il driver di Playwright pesa ~125 MB mentre lavora).

CONFIGURAZIONE (una chiave):
  BROWSER_CLOUD_KEY        chiave del servizio (Browserbase: X-BB-API-Key; Browserless: token; Steel: apiKey)
  BROWSER_CLOUD_FORNITORE  browserbase (predefinito) | browserless | steel | cdp
  BROWSER_CLOUD_REGIONE    Browserbase: eu-central-1 (Francoforte, predefinita); Browserless: ams | lon | sfo
  BROWSER_CLOUD_URL        solo per "cdp": indirizzo ws(s):// di un Chromium remoto qualsiasi ({key} = la chiave)
  BROWSER_CLOUD_LOCALE=1   ripiego: Chromium di Playwright nel processo (solo se installato; sul piano starter da
                           512 MB di Render NON basta: vedi il rapporto)
"""
from __future__ import annotations

import base64
import importlib.util
import io
import json
import logging
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.parse import quote, urlsplit

log = logging.getLogger("studio")

RADICE = Path(__file__).resolve().parents[2]
MANI_JS = RADICE / "estensione_chrome" / "lib" / "mani.js"
LARGHEZZA, ALTEZZA = 1280, 800
NAV_MS = 30_000
MINI_LATO = 360
FORNITORI = ("browserbase", "browserless", "steel", "cdp")
NOMI = {"browserbase": "Browserbase", "browserless": "Browserless", "steel": "Steel", "cdp": "browser remoto",
        "locale": "Chromium nel server"}
REGIONI_BB = ("eu-central-1", "us-west-2", "us-east-1", "ap-southeast-1")
LUOGHI = {"eu-central-1": "Francoforte", "us-west-2": "Oregon", "us-east-1": "Virginia", "ap-southeast-1": "Singapore",
          "ams": "Amsterdam", "lon": "Londra", "sfo": "San Francisco"}
PAGINA = {"read_page", "find", "get_page_text", "left_click", "double_click", "triple_click", "hover", "type", "key",
          "scroll", "scroll_to", "form_input"}
TIMEOUT_S = 20


# ================================================================== configurazione
def _env(nome: str) -> str:
    return (os.environ.get(nome) or "").strip()


def chiave() -> str:
    return _env("BROWSER_CLOUD_KEY")


def nome_fornitore() -> str:
    """Il servizio remoto scelto (anche se manca la chiave)."""
    f = _env("BROWSER_CLOUD_FORNITORE").lower()
    return f if f in FORNITORI else "browserbase"


def regione() -> str:
    r = _env("BROWSER_CLOUD_REGIONE").lower()
    if nome_fornitore() == "browserless":
        return r if r in ("ams", "lon", "sfo") else "ams"
    return r if r in REGIONI_BB else "eu-central-1"


def minuti_max() -> float:
    try:
        return max(1.0, min(60.0, float(_env("BROWSER_CLOUD_MINUTI") or 10)))
    except ValueError:
        return 10.0


def costo_ora() -> float:
    try:
        v = float(_env("BROWSER_CLOUD_COSTO_ORA") or 0.12)
        return v if v >= 0 else 0.12
    except ValueError:
        return 0.12


def playwright_c_e() -> bool:
    try:
        return importlib.util.find_spec("playwright") is not None
    except (ImportError, ValueError):
        return False


def remoto_configurato() -> bool:
    f = nome_fornitore()
    if f == "cdp":
        return bool(_env("BROWSER_CLOUD_URL"))
    return bool(chiave())


def locale_ammesso() -> bool:
    return _env("BROWSER_CLOUD_LOCALE") == "1"


def chromium_locale() -> bool:
    """Chromium di Playwright installato in questa macchina (solo per il ripiego BROWSER_CLOUD_LOCALE=1)."""
    if not locale_ammesso() or not playwright_c_e():
        return False
    base = os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or os.path.expanduser("~/.cache/ms-playwright")
    try:
        return any(x.startswith(("chromium", "chromium_headless_shell")) for x in os.listdir(base))
    except OSError:
        return False


def disponibile() -> dict:
    """Il browser nel cloud si può usare? {ok, fornitore, nome, dove, motivo}. Mai la chiave."""
    if not playwright_c_e():
        return {"ok": False, "fornitore": "", "nome": "", "dove": "",
                "motivo": "manca il pezzo che comanda il browser (pacchetto playwright) sul server"}
    if remoto_configurato():
        f = nome_fornitore()
        dove = LUOGHI.get(regione(), "") if f in ("browserbase", "browserless") else ""
        return {"ok": True, "fornitore": f, "nome": NOMI[f], "dove": dove, "motivo": ""}
    if chromium_locale():
        return {"ok": True, "fornitore": "locale", "nome": NOMI["locale"], "dove": "", "motivo": ""}
    return {"ok": False, "fornitore": "", "nome": "", "dove": "",
            "motivo": "manca la chiave del browser nel cloud (BROWSER_CLOUD_KEY)"}


# ================================================================== rete verso il servizio (sostituibile nei test)
def _http(metodo: str, url: str, headers: dict | None = None, dati: bytes | None = None, timeout: int = TIMEOUT_S):
    if os.environ.get("PYTEST_CURRENT_TEST") and not os.environ.get("STUDIO_RETE_NEI_TEST"):
        return 0, b"", {}                                                      # nei test mai la rete vera
    req = urllib.request.Request(url, data=dati, method=metodo,
                                 headers={"User-Agent": "Skovo-Studio/1", "Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:               # noqa: S310 (solo https dei servizi)
            return r.status, r.read(256 * 1024), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, (e.read(65536) if e.fp else b""), dict(e.headers or {})
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return 0, b"", {}


HTTP = _http


class ServizioGiu(Exception):
    """Il servizio remoto non ha dato la sessione (chiave sbagliata, credito finito, servizio giù)."""


@dataclass
class Sessione:
    fornitore: str
    cdp: str = ""                                    # ws(s):// per connect_over_cdp ("" = Chromium locale)
    id: str = ""
    chiudi_remoto: Callable[[], None] | None = None

    def chiudi(self) -> None:
        if self.chiudi_remoto:
            try:
                self.chiudi_remoto()
            except Exception as e:                                             # pragma: no cover
                log.warning("STUDIO browser cloud: sessione %s non rilasciata (%s)", self.fornitore, type(e).__name__)
            self.chiudi_remoto = None


def _apri_browserbase(minuti: float) -> Sessione:
    k = chiave()
    corpo = {"region": regione(), "keepAlive": False, "timeout": int(minuti * 60) + 60,
             "browserSettings": {"solveCaptchas": False,     # MAI aggirare un CAPTCHA: se compare Jarvis si ferma
                                 "recordSession": False, "logSession": False,       # niente registrazioni da loro
                                 "blockAds": True, "viewport": {"width": LARGHEZZA, "height": ALTEZZA}}}
    prog = _env("BROWSER_CLOUD_PROGETTO")
    if prog:
        corpo["projectId"] = prog
    st, b, _ = HTTP("POST", "https://api.browserbase.com/v1/sessions", {"X-BB-API-Key": k}, json.dumps(corpo).encode())
    try:
        d = json.loads(b or b"{}")
    except ValueError:
        d = {}
    if st not in (200, 201) or not isinstance(d, dict) or not str(d.get("connectUrl") or "").startswith(("ws://", "wss://")):
        raise ServizioGiu({401: "la chiave del browser nel cloud non è giusta", 402: "il credito del browser nel cloud è finito",
                           429: "il browser nel cloud è al limite di sessioni: riprova tra poco"}.get(
            st, "il servizio del browser nel cloud non risponde"))
    sid = str(d.get("id") or "")

    def rilascia():
        c2 = {"status": "REQUEST_RELEASE", **({"projectId": prog} if prog else {})}
        HTTP("POST", f"https://api.browserbase.com/v1/sessions/{quote(sid)}", {"X-BB-API-Key": k}, json.dumps(c2).encode())
    return Sessione("browserbase", d["connectUrl"], sid, rilascia if sid else None)


def _apri_browserless(minuti: float) -> Sessione:
    return Sessione("browserless", f"wss://production-{regione()}.browserless.io?token={quote(chiave(), safe="")}")


def _apri_steel(minuti: float) -> Sessione:
    sid = _uuid()
    return Sessione("steel", f"wss://connect.steel.dev?apiKey={quote(chiave(), safe="")}&sessionId={sid}", sid)


def _apri_cdp(minuti: float) -> Sessione:
    u = _env("BROWSER_CLOUD_URL").replace("{key}", quote(chiave(), safe=""))
    if not u.startswith(("ws://", "wss://", "http://", "https://")):
        raise ServizioGiu("l'indirizzo del browser remoto non è valido")
    return Sessione("cdp", u)


def _uuid() -> str:
    h = secrets.token_hex(16)
    return f"{h[:8]}-{h[8:12]}-4{h[13:16]}-a{h[17:20]}-{h[20:32]}"


APRI = {"browserbase": _apri_browserbase, "browserless": _apri_browserless, "steel": _apri_steel, "cdp": _apri_cdp}


def apri_sessione(minuti: float | None = None) -> Sessione:
    """Sessione nuova sul servizio remoto; se non va e BROWSER_CLOUD_LOCALE=1 c'è il Chromium locale."""
    minuti = minuti or minuti_max()
    errore = None
    if remoto_configurato():
        try:
            return APRI[nome_fornitore()](minuti)
        except ServizioGiu as e:
            errore = e
            log.warning("STUDIO browser cloud: %s non dà la sessione (%s)", nome_fornitore(), e)
    if chromium_locale():
        return Sessione("locale")
    raise errore or ServizioGiu("il browser nel cloud non è configurato")


# ================================================================== CAPTCHA: si vede, non si aggira
CAPTCHA_JS = r"""() => {
  const vis = el => { if (!el || !el.getBoundingClientRect) return false; const r = el.getBoundingClientRect();
    if (r.width < 30 || r.height < 30) return false; const s = getComputedStyle(el);
    return s.visibility !== 'hidden' && s.display !== 'none' && Number(s.opacity) > 0.05; };
  const sel = ['iframe[src*="recaptcha/api2/bframe"]', 'iframe[src*="recaptcha/enterprise/bframe"]',
    'iframe[src*="recaptcha/api2/anchor"]:not([src*="size=invisible"])', 'iframe[src*="recaptcha/enterprise/anchor"]:not([src*="size=invisible"])',
    'iframe[src*="hcaptcha.com"]:not([src*="size=invisible"])', 'iframe[src*="challenges.cloudflare.com"]',
    'iframe[src*="arkoselabs"]', 'iframe[src*="funcaptcha"]', 'iframe[src*="geo.captcha-delivery.com"]',
    'iframe[title*="captcha" i]:not([src*="size=invisible"]):not([title*="recaptcha" i])', 'iframe[title*="challenge" i]',
    '.cf-turnstile', '.h-captcha', 'form[action*="validateCaptcha" i]', 'input[name*="captcha" i]', 'img[src*="captcha" i]',
    '#px-captcha', '[id^="captcha" i]'];
  for (const s of sel) { try { const el = [...document.querySelectorAll(s)].find(vis); if (el) return s; } catch (e) {} }
  const t = (document.title + ' ' + ((document.body && document.body.innerText) || '').slice(0, 4000)).toLowerCase();
  const m = t.match(/non sono un robot|i['’]?m not a robot|verify (?:that )?you(?: are|['’]re) (?:a )?human|verifica(?:re)? (?:di essere|che sei) (?:un(?:a)? )?(?:essere )?uman|enter the characters you see|inserisci i caratteri|digita i caratteri|type the characters|are you a robot|sei un robot|press (?:&|and) hold|tieni premuto il pulsante|checking (?:if the site connection is secure|your browser)|unusual traffic from your|traffico insolito|risolvi il captcha|solve the captcha|complete the captcha|completa il captcha/);
  return m ? m[0] : '';
}"""


# ================================================================== l'attuatore: un browser, i comandi di jarvis.js
class Attuatore:
    """Esegue i comandi di studio_browser come lib/jarvis.js, ma in un Chromium remoto (o locale) con Playwright.
    Nella pagina gira il VERO lib/mani.js. Contesto nuovo, senza cookie: sparisce alla chiusura."""

    def __init__(self, pw, sessione: Sessione, siti: list):
        from . import studio_browser as SB
        self.SB, self.siti, self.sessione = SB, list(siti), sessione
        self.mani = MANI_JS.read_text(encoding="utf-8")
        if sessione.fornitore == "locale":
            self.browser = pw.chromium.launch(args=["--disable-dev-shm-usage", "--disable-gpu", "--disable-extensions"])
        else:
            self.browser = pw.chromium.connect_over_cdp(sessione.cdp, timeout=NAV_MS)
        self.ctx = self.browser.new_context(viewport={"width": LARGHEZZA, "height": ALTEZZA}, locale="it-IT",
                                            timezone_id="Europe/Rome", accept_downloads=False, service_workers="block")
        self.ctx.set_default_timeout(NAV_MS)
        self.schede: dict = {}
        self.prossimo, self.attiva = 1, None
        self.bloccati: list = []                       # pagine fuori dai siti consentiti fermate dalla rete
        self._cdp: dict = {}                           # pagina -> sessione CDP e mondo isolato del documento
        self.ctx.route("**/*", self._guardia)
        self.ctx.on("page", self._nuova_pagina)
        self._nuova_pagina(self.ctx.new_page())

    # ---------------------------------------------------------------- rete
    def _guardia(self, route, request):
        u = request.url
        d = self.SB.dominio(u)
        if d and self.SB.bloccato(d):                                          # banche e pagamenti: mai, nemmeno un pezzo
            return route.abort("blockedbyclient")
        try:
            principale = request.is_navigation_request() and request.frame.parent_frame is None
        except Exception:
            principale = False
        if principale and u.startswith(("http://", "https://")):
            sp = urlsplit(u)
            if not self.SB.sito_ammesso(u, self.siti) or self.SB.PERCORSI_ACQUISTO.search(sp.path + "?" + sp.query):
                self.bloccati.append(u[:300])
                return route.abort("blockedbyclient")
        if request.resource_type in ("media",) and principale is False:       # video e audio: costano tempo e non servono
            return route.abort()
        return route.continue_()

    def _nuova_pagina(self, page):
        if any(p is page for p in self.schede.values()):
            return
        k = f"tab-{self.prossimo}"
        self.prossimo += 1
        self.schede[k] = page
        self.attiva = k
        page.on("dialog", lambda d: _zitto(d.dismiss))                         # alert/confirm: mai accettati da soli
        page.on("download", lambda d: _zitto(d.cancel))

    def pagina(self):
        p = self.schede.get(self.attiva)
        if p is None or p.is_closed():
            vive = {k: v for k, v in self.schede.items() if not v.is_closed()}
            self.schede = vive
            if not vive:
                self._nuova_pagina(self.ctx.new_page())
            else:
                self.attiva = next(iter(vive))
            p = self.schede[self.attiva]
        return p

    def ammesso(self, u) -> bool:
        return self.SB.sito_ammesso(u, self.siti)

    # ---------------------------------------------------------------- pagina
    def _mondo(self, page, nuovo: bool = False):
        """Mondo isolato della pagina (come chrome.scripting dell'estensione): la pagina non vede e non può falsificare
        window.SkovoMani né le funzioni che usa. Uno per documento: i ref restano validi finché la pagina non cambia."""
        cdp = self._cdp.get(id(page))
        if cdp is None:
            cdp = self._cdp[id(page)] = {"s": page.context.new_cdp_session(page), "doc": None, "ctx": None}
        albero = cdp["s"].send("Page.getFrameTree")["frameTree"]["frame"]
        if nuovo or cdp["doc"] != albero.get("loaderId") or cdp["ctx"] is None:
            w = cdp["s"].send("Page.createIsolatedWorld", {"frameId": albero["id"], "worldName": "skovo-jarvis",
                                                           "grantUniveralAccess": False})
            cdp["ctx"], cdp["doc"] = w["executionContextId"], albero.get("loaderId")
            self._valuta(cdp, self.mani + "\n;0")
        return cdp

    @staticmethod
    def _valuta(cdp, espressione: str):
        r = cdp["s"].send("Runtime.evaluate", {"expression": espressione, "contextId": cdp["ctx"], "returnByValue": True,
                                                "awaitPromise": False, "userGesture": True})
        if r.get("exceptionDetails"):
            raise RuntimeError(_corto((r["exceptionDetails"].get("exception") or {}).get("description")
                                      or r["exceptionDetails"].get("text"), 200))
        return (r.get("result") or {}).get("value")

    def _nella_pagina(self, page, cmd: dict) -> dict:
        espr = f"window.SkovoMani ? window.SkovoMani.esegui({json.dumps(cmd)}) : {{errore: 'pagina non pronta'}}"
        try:
            r = self._valuta(self._mondo(page), espr)
        except Exception as e:
            if "context" not in str(e).lower():
                raise
            r = self._valuta(self._mondo(page, True), espr)                    # il documento è cambiato: mondo nuovo
        return r if isinstance(r, dict) else {"errore": "La pagina non ha risposto"}

    def _carica(self, page, ms: int = NAV_MS) -> None:
        try:
            page.wait_for_load_state("domcontentloaded", timeout=ms)
            page.wait_for_load_state("load", timeout=min(ms, 8000))
        except Exception:
            pass

    def captcha(self, page) -> str:
        try:
            for fr in [page.main_frame]:
                v = fr.evaluate(CAPTCHA_JS)
                if v:
                    return str(v)[:80]
        except Exception:
            return ""
        return ""

    def scatto(self, page, lato: int = 0) -> str | None:
        try:
            raw = page.screenshot(type="jpeg", quality=55 if lato else 75, scale="css", timeout=15000)
        except Exception:
            return None
        if lato:
            try:
                from PIL import Image
                im = Image.open(io.BytesIO(raw))
                im.thumbnail((lato, lato))
                out = io.BytesIO()
                im.convert("RGB").save(out, "JPEG", quality=60)
                raw = out.getvalue()
            except Exception:
                return None
        return base64.b64encode(raw).decode()

    def elenco_schede(self) -> list:
        out = []
        for k, p in list(self.schede.items()):
            if p.is_closed():
                self.schede.pop(k, None)
                continue
            try:
                t = p.title()
            except Exception:
                t = ""
            out.append({"tab_id": k, "title": t, "url": p.url, "active": k == self.attiva})
        return out

    # ---------------------------------------------------------------- un comando
    def esegui(self, cmd: dict) -> dict:
        a = cmd.get("azione")
        if cmd.get("tab_id") in self.schede and a not in ("switch_tab", "close_tab"):
            self.attiva = cmd["tab_id"]
        page = self.pagina()
        r: dict = {}
        if a == "navigate":
            u = str(cmd.get("url") or "")
            n0 = len(self.bloccati)
            try:
                if u == "back":
                    page.go_back(wait_until="domcontentloaded")
                elif u == "forward":
                    page.go_forward(wait_until="domcontentloaded")
                elif u == "reload":
                    page.reload(wait_until="domcontentloaded")
                elif not self.ammesso(u):
                    r = {"sito_vietato": True, "url": u}
                elif self.SB.PERCORSI_ACQUISTO.search(urlsplit(u).path + "?" + urlsplit(u).query):
                    r = {"acquisto_vietato": {"elemento": u[:120]}}
                elif cmd.get("delicato") and not cmd.get("confermato"):
                    r = {"serve_conferma": {"elemento": u}}
                else:
                    page.goto(u, wait_until="domcontentloaded", timeout=NAV_MS)
                if not r:
                    self._carica(page, 8000)
                    r["testo"] = "Pagina aperta."
            except Exception as e:
                if len(self.bloccati) > n0:
                    r = {"sito_vietato": True}
                else:
                    r = {"errore": "La pagina non si è aperta: " + _corto(str(e).split("\n")[0], 160)}
        elif a == "new_tab":
            p = self.ctx.new_page()
            self._nuova_pagina(p)
            r["testo"] = f"Scheda nuova {self.attiva}."
        elif a == "switch_tab":
            if cmd.get("tab_id") not in self.schede:
                r["errore"] = f"La scheda {cmd.get('tab_id')} non c'è."
            else:
                self.attiva = cmd["tab_id"]
                _zitto(self.schede[self.attiva].bring_to_front)
                r["testo"] = f"Ora sono su {self.attiva}."
        elif a == "close_tab":
            if cmd.get("tab_id") not in self.schede:
                r["errore"] = f"La scheda {cmd.get('tab_id')} non c'è."
            elif len(self.schede) < 2:
                r["errore"] = "È l'ultima scheda della finestra: non la chiudo."
            else:
                p = self.schede.pop(cmd["tab_id"])
                _zitto(p.close)
                if self.attiva == cmd["tab_id"]:
                    self.attiva = next(iter(self.schede))
                r["testo"] = f"Chiusa {cmd['tab_id']}."
        elif a == "list_tabs":
            r["testo"] = "Schede del browser di Jarvis."
        elif a == "wait":
            time.sleep(max(0.0, min(10.0, float(cmd.get("duration") or 1))))
            r["testo"] = "Aspettato."
        elif a == "screenshot" or a in PAGINA:
            if not self.ammesso(page.url):
                r = {"sito_vietato": True} if page.url.startswith("http") else \
                    {"errore": "La finestra è vuota: apri un sito consentito con navigate."}
            elif a == "screenshot":
                img = self.scatto(page)
                r = {"immagine": img, "testo": f"Schermata {LARGHEZZA}x{ALTEZZA}."} if img else {"errore": "Schermata non riuscita."}
            else:
                try:
                    r = self._nella_pagina(page, cmd)
                except Exception as e:
                    r = {"errore": "Non riuscito nella pagina: " + _corto(str(e).split("\n")[0], 160)}
                if a in ("left_click", "double_click", "triple_click", "key", "type", "form_input") and not (
                        r.get("serve_conferma") or r.get("acquisto_vietato") or r.get("campo_protetto")):
                    page.wait_for_timeout(500)
                    self._carica(self.pagina(), 10000)
        else:
            r["errore"] = f"Comando {a} non previsto."
        page = self.pagina()
        # i reindirizzamenti non passano dalla guardia di rete: se la pagina è finita fuori dai siti consentiti (link,
        # modulo, reindirizzamento), lì non si resta nemmeno un passo (come lib/jarvis.js: «sito_vietato»)
        if page.url.startswith(("http://", "https://")) and not self.ammesso(page.url) and not r.get("sito_vietato"):
            fuori = page.url[:300]
            self.bloccati.append(fuori)
            _zitto(page.goto, "about:blank")
            r = {"sito_vietato": True, "fuori": self.SB.dominio(fuori) or ""}
        for k in ("larghezza", "altezza", "protetti"):
            r.pop(k, None)
        r["url"] = page.url
        try:
            r["titolo"] = page.title()
        except Exception:
            r["titolo"] = ""
        r["schede"] = self.elenco_schede()
        if page.url.startswith("http") and self.ammesso(page.url):
            cap = self.captcha(page)
            if cap:
                r["captcha"] = {"url": page.url[:300], "segno": cap}
            m = self.scatto(page, MINI_LATO)
            if m:
                r["mini"] = m
        return r

    def chiudi(self) -> None:
        for f in (self.ctx.close, self.browser.close):
            _zitto(f)


def _zitto(f, *a):
    try:
        f(*a)
    except Exception:
        pass


def _corto(s, n: int = 160) -> str:
    t = re.sub(r"\s+", " ", str(s or "")).strip()
    return t if len(t) <= n else t[: n - 1] + "…"


# ================================================================== il giro (al posto di lib/jarvis.js)
_UNO = threading.BoundedSemaphore(1)          # un browser nel cloud alla volta in questo processo (memoria)
_FILI: dict = {}                              # id compito -> thread


def lavora(c, crea=None, connetti=None, pausa_s: float = 1.0, sessione: Sessione | None = None) -> dict:
    """Il giro del browser nel cloud per il compito c (studio_browser.Compito con braccio="cloud"): come
    lib/jarvis.js chiama studio_browser.passo() con l'esito dell'ultimo comando e esegue il prossimo.
    Ritorna l'ultimo {"fine": ...}. crea/connetti: per i test (modello finto, niente database)."""
    from . import studio_browser as SB
    firma = SB.firma_compito(c)
    if not _UNO.acquire(timeout=120):
        SB.chiudi_da_fuori(c, "errore", "il mio browser nel cloud è occupato con un altro compito: riprova tra un minuto")
        return SB._fine(c)
    att = None
    ultimo = None
    inizio = time.monotonic()
    contato = 0.0
    try:
        if c.finito():
            return SB._fine(c)
        try:
            ses = sessione or apri_sessione()
        except ServizioGiu as e:
            SB.chiudi_da_fuori(c, "errore", f"il browser nel cloud non è partito ({e})")
            return SB._fine(c)
        c.fornitore = ses.fornitore
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                try:
                    att = Attuatore(pw, ses, c.siti)
                except Exception as e:
                    log.warning("STUDIO browser cloud: connessione non riuscita (%s %s)", type(e).__name__, str(e)[:160])
                    SB.chiudi_da_fuori(c, "errore", "non riesco a collegarmi al browser nel cloud: riprova tra poco")
                    return SB._fine(c)
                SB.nota_cloud(c, f"Uso il mio browser nel cloud ({NOMI.get(ses.fornitore, ses.fornitore)}"
                                 + (f", {LUOGHI[regione()]}" if ses.fornitore in ("browserbase", "browserless") else "")
                                 + "): finestra nuova, senza i tuoi account e senza i tuoi cookie")
                invio: dict = {}
                while True:
                    # tempo di browser: conta nella spesa del compito e del giorno, e ha un tetto
                    trascorso = time.monotonic() - inizio
                    dovuto = trascorso / 3600.0 * costo_ora()
                    if dovuto - contato > 0.0005:
                        SB.spesa_browser(c, dovuto - contato)
                        contato = dovuto
                    if trascorso > minuti_max() * 60 and not c.finito():
                        SB.chiudi_da_fuori(c, "fermato", f"ho raggiunto il tempo massimo del browser nel cloud "
                                                         f"({int(minuti_max())} minuti) per un compito")
                    if c.stop and not invio.get("fermato"):
                        invio = {"fermato": True}
                    db = None
                    try:
                        if connetti:
                            db = connetti()
                        out = SB.passo(c.id, firma, invio, crea=crea, conn=db)
                    finally:
                        if db is not None:
                            _zitto(db.close)
                    ultimo = out
                    if "fine" in out:
                        break
                    if "attesa" in out:
                        time.sleep(pausa_s)
                        invio = {}
                        continue
                    cmd = out.get("comando") or {}
                    try:
                        ris = att.esegui(cmd)
                    except Exception as e:
                        ris = {"errore": "Non riuscito nel browser: " + _corto(str(e).split("\n")[0], 200)}
                    invio = {"risultato": ris}
        except Exception as e:                                                  # playwright mancante o rotto
            log.warning("STUDIO browser cloud: %s %s", type(e).__name__, str(e)[:200])
            SB.chiudi_da_fuori(c, "errore", "il browser nel cloud si è fermato: riprova tra poco")
            return SB._fine(c)
        finally:
            if att is not None:
                att.chiudi()
            ses.chiudi()
            if not c.finito():
                SB.chiudi_da_fuori(c, "interrotto", "il browser nel cloud si è chiuso")
            SB.nota_cloud(c, "Browser nel cloud chiuso: non resta salvato niente (né cookie né pagine)")
        return ultimo or SB._fine(c)
    finally:
        _UNO.release()
        _FILI.pop(c.id, None)


def avvia(c, crea=None, connetti=None) -> threading.Thread:
    """Parte in un filo suo (il pannello di Studio legge lo stato come per l'estensione)."""
    t = threading.Thread(target=lavora, args=(c,), kwargs={"crea": crea, "connetti": connetti},
                         name=f"jarvis-cloud-{c.id}", daemon=True)
    _FILI[c.id] = t
    t.start()
    return t
