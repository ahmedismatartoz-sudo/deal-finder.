"""Ondata 4 "giornata" (13/12): UNA GIORNATA INTERA di WRC Auto, dalle 8:00 alle 19:00 (orologio simulato), sull'app
vera (tests/ondata4_giornata_wrc.Prova: uvicorn + Postgres + modello finto) con Playwright e Chromium.

Chi c'è: il titolare (telefono 390x844 e PC 1366x800), il meccanico (telefono, mani sporche: premi e parla), il
venditore (PC) e un cliente che scrive dal sito del salone. Ogni passo controlla: nessun errore JavaScript, nessuna
risposta 500 del server, niente scorrimento orizzontale, tempi di risposta, testi giusti e dati coerenti tra le
sezioni (e nel database). Screenshot in <cartella>/giornata_*.png e, se si può, un video breve.

Uso:  python -m tests.ondata4_giornata_sim <cartella> [fino_al_passo]   -> stampa il JSON dei risultati
"""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import timedelta

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RADICE not in sys.path:
    sys.path.insert(0, RADICE)

from tests.ondata4_giornata_wrc import OROLOGIO, Prova, jpeg, libretto_jpeg  # noqa: E402

TEL = {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True, "device_scale_factor": 2}
PC = {"viewport": {"width": 1366, "height": 800}}
LIMITE_MS = {"chiedi": 6000, "pagina": 4000, "api": 3000}      # col modello finto: il tempo è tutto nostro (server + pagina)

# finti del telefono: voce del telefono, audio, microfono e registratore (come tests/studio_q8_sim.js), vibrazione
INIT = r"""(() => {
  const cfg = window.__cfg || {};
  window.__g = {detto: [], rec: 0, suona: 0, vibra: 0};
  try {
    localStorage.setItem("scovo.token", JSON.stringify(cfg.token));
    for (const [k, v] of Object.entries(cfg.mem || {})) localStorage.setItem("scovo." + k, JSON.stringify(v));
  } catch (e) {}
  HTMLMediaElement.prototype.play = function () {
    const el = this; window.__g.suona++;
    el.__t = setTimeout(() => el.dispatchEvent(new Event("ended")), 60);
    const pausa = el.pause.bind(el);
    el.pause = () => { clearTimeout(el.__t); pausa(); el.dispatchEvent(new Event("pause")); };
    return Promise.resolve();
  };
  let corrente = null;
  const finta = {speak(u) { window.__g.detto.push(u.text); corrente = u; setTimeout(() => { if (corrente === u) { corrente = null; u.onend && u.onend(); } }, 30); },
                 cancel() { const u = corrente; corrente = null; if (u && u.onerror) u.onerror({error: "interrupted"}); }, getVoices() { return []; },
                 speaking: false, pending: false, paused: false, addEventListener() {}, removeEventListener() {}};
  Object.defineProperty(window, "speechSynthesis", {value: finta, configurable: true});
  window.SpeechRecognition = undefined; window.webkitSpeechRecognition = undefined;
  Object.defineProperty(Navigator.prototype, "mediaDevices", {configurable: true, get: () => ({
    getUserMedia: async () => { const ctx = new AudioContext(); const dest = ctx.createMediaStreamDestination(); return dest.stream; },
    enumerateDevices: async () => []})});
  try { Object.defineProperty(Navigator.prototype, "vibrate", {configurable: true, value: function () { window.__g.vibra++; return true; }}); } catch (e) {}
  class MR {
    constructor(stream, o) { this.stream = stream; this.mimeType = (o && o.mimeType) || "audio/webm"; this.state = "inactive"; }
    static isTypeSupported(t) { return /webm/.test(t); }
    start() { this.state = "recording"; window.__g.rec += 1; }
    stop() { this.state = "inactive"; setTimeout(() => { this.ondataavailable && this.ondataavailable({data: new Blob([new Uint8Array(6000)], {type: "audio/webm"})}); this.onstop && this.onstop(); }, 10); }
  }
  window.MediaRecorder = MR;
})();"""


class Dispositivo:
    def __init__(self, giro, nome: str, tipo: dict, mem: dict | None = None, video: str | None = None):
        self.giro, self.nome = giro, nome
        self.tel = tipo is TEL
        opz = dict(tipo, locale="it-IT", timezone_id="Europe/Rome")
        if video:
            opz["record_video_dir"] = video
            opz["record_video_size"] = tipo["viewport"]
        self.ctx = giro.br.new_context(**opz)
        # ogni apparecchio entra con il suo accesso (sessione sua), come nel salone vero
        self.token = giro.prova.token_nuovo(nome) if nome != "cliente_sito" else None
        self.ctx.add_init_script("window.__cfg=" + json.dumps({"token": self.token, "mem": mem or {}}) + ";" + INIT)
        # niente internet anche per il browser: una richiesta fuori dal server di prova si registra e si blocca
        def fuori(route):
            giro.fuori.append(f"{nome}: {route.request.resource_type} {route.request.url[:160]}")
            route.abort()
        self.ctx.route(re.compile(r"^https?://(?!127\.0\.0\.1[:/])"), fuori)
        self.page = self.ctx.new_page()
        self.errori: list = []
        self.page.on("pageerror", lambda e: self.errori.append(f"{nome}: errore JS: {str(e)[:300]}"))
        # «Blocked script execution in 'about:srcdoc'»: è l'orologio finto di Playwright che prova a entrare anche nella
        # cornice senza script dell'anteprima del sito (verificato: senza orologio finto non c'è); non è della pagina
        self.page.on("console", lambda m: m.type == "error" and not re.search(r"Failed to load resource|status of 40[0-9]|"
                                                                               r"Blocked script execution in 'about:", m.text)
                     and self.errori.append(f"{nome}: console: {m.text[:300]} @ {(m.location or {}).get('url', '')[:80]}"))
        self.page.on("dialog", lambda d: d.dismiss())

    # ---- orologio e apertura
    def orologio(self):
        try:
            self.page.clock.set_system_time(OROLOGIO())
        except Exception:
            pass

    def apri(self, percorso="/studio"):
        self.orologio()
        t0 = time.monotonic()
        self.page.goto(self.giro.url + percorso, wait_until="domcontentloaded")
        if percorso == "/studio":
            self.page.wait_for_function("() => !document.querySelector('.st-wait')", timeout=15000)
        return round((time.monotonic() - t0) * 1000)

    def visibile(self, sel) -> bool:
        try:
            return self.page.locator(sel).first.is_visible()
        except Exception:
            return False

    def tocca(self, sel, attesa=150):
        loc = self.page.locator(sel).first if isinstance(sel, str) else sel
        loc.wait_for(state="visible", timeout=10000)
        if self.tel:
            loc.tap(timeout=10000)
        else:
            loc.click(timeout=10000)
        self.page.wait_for_timeout(attesa)

    def chiudi_foglio(self):
        """Il foglio (telefono) o il pannello (PC) della conversazione copre le sezioni: si chiude con la ✕, come fa una persona."""
        if self.aperto() and self.visibile("#st-jarvis-chiudi"):
            self.tocca("#st-jarvis-chiudi", 350)

    def aperto(self) -> bool:
        return bool(self.page.evaluate("() => document.getElementById('st-jarvis').classList.contains('aperto')"))

    def tab(self, k):
        """Disegno nuovo: al PC l'elenco delle pagine sta a sinistra; sul telefono ci sono Oggi, Officina e Stock nella barra in
        basso e tutte le altre in «Altro»."""
        self.chiudi_foglio()
        if self.visibile(f'#st-tabs [data-tab="{k}"]'):
            self.tocca(f'#st-tabs [data-tab="{k}"]')
        else:
            self.tocca("#st-tabs [data-altro]", 300)
            self.tocca(f'#st-altro [data-tab="{k}"]')
        self.page.wait_for_function("k => document.getElementById('st-pannello').dataset.tab === k", arg=k, timeout=15000)
        self.page.wait_for_function("() => !document.querySelector('.st-wait')", timeout=15000)
        self.page.wait_for_timeout(250)

    def numeri_oggi(self) -> dict:
        """I riquadri accanto a Jarvis su Oggi (le cifre salgono fino al valore: si aspetta che siano ferme)."""
        self.page.wait_for_selector("#nx-m-stk b", timeout=10000)
        self.page.wait_for_timeout(1200)
        return self.page.evaluate("() => Object.fromEntries([['appuntamenti', 'app'], ['lavori aperti', 'off'], ['auto in vendita', 'stk']].map(([n, k]) => "
                                  "[n, Number(document.querySelector('#nx-m-' + k + ' b').textContent.replace(/\\./g, ''))]))")

    def n_lui(self) -> int:
        return self.page.locator("#st-chat .st-msg.lui").count()

    def _attendi_risposta(self, prima: int, ms: int = 20000) -> str:
        self.page.wait_for_function(f"() => document.querySelectorAll('#st-chat .st-msg.lui').length > {prima} "
                                    "&& !(window.Studio && window.Studio.S.occupato)", timeout=ms)
        self.page.wait_for_timeout(250)
        # tutte le bolle nuove (es. dopo la ricerca c'è anche «Le 3 auto sono nella sezione Occasioni»)
        return "\n".join(self.page.locator("#st-chat .st-msg.lui").all_text_contents()[prima:])

    def campo(self) -> tuple[str, str]:
        """Dove si scrive a Jarvis adesso: la conversazione se è aperta, il campo sotto la sfera su Oggi, la barra in basso al PC;
        dal telefono, nelle altre sezioni, si torna su Oggi."""
        if self.aperto():
            return "#st-testo", "#st-scrivi button[type=submit]"
        if self.page.evaluate("() => window.Studio.S.tab") != "oggi":
            if not self.tel:
                return "#nxj-testo-barra", "#nxj-barra .nxj-invia"
            self.tab("oggi")
        return "#nxj-testo-oggi", "#nxj-eroe .nxj-invia"

    IN_VISTA = """([sel, tab]) => { const vede = e => { if (!e || !e.checkVisibility({visibilityProperty: true})) return false; const r = e.getBoundingClientRect();
          return r.width > 1 && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth; };
        if (sel) return [...document.querySelectorAll(sel)].some(b => !b.disabled && vede(b));
        const u = [...document.querySelectorAll('#st-chat .st-msg.lui, #st-chat .st-azione')].pop();
        return (vede(document.querySelector('#palco')) && !!document.querySelector('.nxp-dice').textContent.trim())
          || (document.getElementById('st-jarvis').classList.contains('aperto') && vede(u)) || window.Studio.S.tab !== tab; }"""
    SI = "#palco [data-conferma], #st-chat .st-azione [data-conferma]"

    def chiede_si(self, ms=12000) -> bool:
        """Il «Confermi?» col tasto Sì si vede davvero sullo schermo (accanto a Jarvis o nella conversazione aperta)?"""
        try:
            self.page.wait_for_function(self.IN_VISTA, arg=[self.SI, ""], timeout=ms)
            return True
        except Exception:
            return False

    def foglio(self) -> dict | None:
        """Sul telefono: il foglio dell'assistente è aperto bene? (niente spazio vuoto sotto il campo, cerchio in vista)"""
        if not self.tel:
            return None
        # foglio chiuso: niente da misurare
        return self.page.evaluate("""() => { const j = document.getElementById('st-jarvis'); if (!j.classList.contains('aperto')) return null;
          if (document.querySelector('.st-main.sj-home')) return null;
          const r = j.getBoundingClientRect(), f = document.getElementById('st-scrivi').getBoundingClientRect(),
                o = document.getElementById('st-orb').getBoundingClientRect();
          return {vuoto_sotto: Math.round(r.bottom - f.bottom), scroll: j.scrollTop, top: Math.round(r.top), bottom: Math.round(r.bottom),
                  orb_in_vista: o.bottom > r.top && o.height > 0, kb: getComputedStyle(document.documentElement).getPropertyValue('--st-kb'),
                  sh: j.scrollHeight, ch: j.clientHeight,
                  oltre: [...j.querySelectorAll('*')].filter(e => e.getBoundingClientRect().bottom > f.bottom + 20).slice(0, 6)
                    .map(e => e.tagName + '#' + e.id + '.' + String(e.className).slice(0, 40) + ' b=' + Math.round(e.getBoundingClientRect().bottom) + ' pos=' + getComputedStyle(e).position)}; }""")

    def scrivi(self, testo) -> tuple[str, int]:
        """Scrive nella chat e aspetta la risposta: (testo della risposta, millisecondi)."""
        campo, invia = self.campo()
        prima, tab = self.n_lui(), self.page.evaluate("() => window.Studio.S.tab")
        self.page.fill(campo, testo)
        t0 = time.monotonic()
        self.tocca(invia, 50)
        r = self._attendi_risposta(prima)
        self.giro.dialogo.append((self.nome, testo, r))
        try:                                     # «risposte che non mostrano niente»: la risposta deve essere in vista, non solo arrivata
            self.page.wait_for_function(self.IN_VISTA, arg=["", tab], timeout=4000)
        except Exception:
            self.giro.non_viste.append(f"{self.nome}: «{testo}» -> {r[:80]}")
        self.page.wait_for_timeout(450)
        f = self.foglio()
        if f and (f["vuoto_sotto"] > 90 or f["bottom"] < self.page.viewport_size["height"] - 4):
            self.giro.fogli.append({"dopo": testo, **f})
        return r, round((time.monotonic() - t0) * 1000)

    def tieni_e_parla(self, testo, sel="#st-fab", ms=1100) -> tuple[str, int]:
        """Mani sporche: tiene premuto il tasto, "dice" la frase (il microfono finto la passa al server), lascia."""
        self.giro.di(testo)
        prima = self.n_lui()
        b = self.page.locator(sel).bounding_box()
        x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        self.page.evaluate("([s, x, y]) => document.querySelector(s).dispatchEvent(new PointerEvent('pointerdown', {bubbles: true, "
                           "pointerId: 1, pointerType: 'touch', isPrimary: true, clientX: x, clientY: y, button: 0}))", [sel, x, y])
        self.page.wait_for_timeout(ms)
        t0 = time.monotonic()
        self.page.evaluate("([s, x, y]) => { const e = document.querySelector(s); e.dispatchEvent(new PointerEvent('pointerup', {bubbles: true, "
                           "pointerId: 1, pointerType: 'touch', isPrimary: true, clientX: x, clientY: y, button: 0})); "
                           "e.dispatchEvent(new MouseEvent('click', {bubbles: true, clientX: x, clientY: y})); }", [sel, x, y])
        r = self._attendi_risposta(prima)
        self.giro.dialogo.append((self.nome, "🎙️ " + testo, r))
        return r, round((time.monotonic() - t0) * 1000)

    def conferma(self, si=True) -> tuple[str, int]:
        self.chiede_si()
        prima = self.n_lui()
        che = "data-conferma" if si else "data-annulla"
        sel = f"#palco [{che}]" if self.visibile(f"#palco [{che}]") else f"#st-chat .st-azione [{che}]"
        self.page.locator(sel).last.scroll_into_view_if_needed()
        t0 = time.monotonic()
        self.tocca(self.page.locator(sel).last, 50)
        r = self._attendi_risposta(prima)
        self.giro.dialogo.append((self.nome, "[Sì]" if si else "[No]", r))
        return r, round((time.monotonic() - t0) * 1000)

    def scorre(self) -> int:
        return int(self.page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth"))

    def scorre_dlg(self) -> int:
        return int(self.page.evaluate("() => { const d = document.querySelector('#st-dlg[open]'); return d ? d.scrollWidth - d.clientWidth : 0; }"))

    def testo(self, sel="body") -> str:
        try:
            return self.page.locator(sel).first.inner_text(timeout=3000)
        except Exception:
            return ""

    def foto(self, nome):
        self.page.wait_for_timeout(250)
        self.page.screenshot(path=os.path.join(self.giro.cartella, f"giornata_{nome}.png"))
        self.giro.screenshot.append(f"giornata_{nome}.png")


class Giornata:
    def __init__(self, prova: Prova, cartella: str, br, video: bool = True):
        self.prova, self.cartella, self.br = prova, cartella, br
        self.url = f"http://127.0.0.1:{prova.porta}"
        self.passi: list = []
        self.screenshot: list = []
        self.disp: dict = {}
        self.dialogo: list = []
        self.fogli: list = []          # foglio dell'assistente aperto male sul telefono
        self.non_viste: list = []      # risposte arrivate ma non mostrate da nessuna parte
        self.fuori: list = []          # richieste del browser verso internet (bloccate)
        self.video_dir = os.path.join(cartella, "_video") if video else None
        self.db = prova.conn.una()

    def di(self, testo):
        self.prova.dette.append(testo)

    def uno(self, sql, *p):
        return self.db.execute(sql, p or None).fetchone()

    def tutti(self, sql, *p):
        return self.db.execute(sql, p or None).fetchall()

    def ora(self, hhmm):
        OROLOGIO.imposta(hhmm)
        giro = self.prova.giro()
        for d in self.disp.values():
            d.orologio()
        return giro

    def passo(self, n, ora, nome, chi, fn):
        """Un passo della giornata: fn(d, ris) fa le cose e mette in ris i controlli; qui gli errori comuni."""
        giro = self.ora(ora)
        d = self.disp.get(chi)
        r0 = len(self.prova.registro.richieste)
        e0 = len(self.prova.registro.errori)
        js0 = {k: len(x.errori) for k, x in self.disp.items()}
        ris = {"n": n, "ora": ora, "passo": nome, "chi": chi, "problemi": [], "tempi": {}, "giro": giro}
        d0 = len(self.dialogo)
        for x in self.disp.values():             # una finestra rimasta aperta da un passo prima: si chiude (come una persona)
            try:
                if x.page.evaluate("() => !!document.querySelector('#st-dlg[open]')"):
                    x.page.keyboard.press("Escape")
                    x.page.wait_for_timeout(200)
            except Exception:
                pass
        t0 = time.monotonic()
        try:
            fn(self.disp.get(chi) or d, ris)
        except Exception as e:
            ris["problemi"].append(f"si è fermato: {type(e).__name__}: {str(e)[:400]}")
            x = self.disp.get(chi)
            if x:
                try:
                    os.makedirs(os.path.join(self.cartella, "_ko"), exist_ok=True)
                    x.page.screenshot(path=os.path.join(self.cartella, "_ko", f"ko_{n:02d}.png"))
                except Exception:
                    pass
        ris["ms"] = round((time.monotonic() - t0) * 1000)
        ris["dialogo"] = self.dialogo[d0:]
        for k, x in self.disp.items():
            ris["problemi"] += x.errori[js0.get(k, 0):]
        nuove = self.prova.registro.richieste[r0:]
        ris["richieste"] = len(nuove)
        for q in nuove:
            if q["stato"] >= 500:
                ris["problemi"].append(f"risposta {q['stato']} da {q['metodo']} {q['path']}")
            lim = LIMITE_MS["chiedi"] if q["path"] in ("/api/studio/chiedi",) or "/azioni/" in q["path"] else LIMITE_MS["api"]
            if q["ms"] > lim and not q["path"].startswith("/api/studio/browser/attendi"):
                ris["problemi"].append(f"lenta: {q['metodo']} {q['path']} {q['ms']} ms")
        ris["lente"] = sorted(({"path": q["path"], "ms": q["ms"]} for q in nuove), key=lambda x: -x["ms"])[:3]
        ris["problemi"] += [f"server: {x}" for x in self.prova.registro.errori[e0:]]
        for k, x in self.disp.items():
            try:
                s = x.scorre()
                if s > 1:
                    ris["problemi"].append(f"{k}: la pagina scorre di lato di {s}px")
                s = x.scorre_dlg()
                if s > 1:
                    ris["problemi"].append(f"{k}: la finestra scorre di lato di {s}px")
            except Exception:
                pass
        ris["ok"] = not ris["problemi"]
        self.passi.append(ris)
        return ris

    def nuovo(self, chi, tipo, mem=None, video=False):
        d = Dispositivo(self, chi, tipo, mem, self.video_dir if video else None)
        self.disp[chi] = d
        return d


def _oggi_mem():
    return OROLOGIO().date().isoformat()


def _vero(ris, cond, msg):
    if not cond:
        ris["problemi"].append(msg)


def _contiene(ris, testo, *attesi, dove="risposta"):
    t = (testo or "").lower()
    for a in attesi:
        if a.lower() not in t:
            ris["problemi"].append(f"nella {dove} manca «{a}»: {testo[:200]!r}")


def _file(percorso, nome, dati):
    p = os.path.join(percorso, nome)
    with open(p, "wb") as f:
        f.write(dati)
    return p


# ================================================================== la giornata
def gioca(prova: Prova, cartella: str, fino: int = 99, video: bool = True) -> dict:
    from playwright.sync_api import sync_playwright
    os.makedirs(cartella, exist_ok=True)
    tmp = os.path.join(cartella, "_file")
    os.makedirs(tmp, exist_ok=True)
    ids = prova.ids
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        g = Giornata(prova, cartella, br, video)
        try:
            _giornata(g, ids, tmp, fino)
        finally:
            filmato = None
            for d in g.disp.values():
                try:
                    v = d.page.video
                    d.ctx.close()
                    if v and not filmato:
                        filmato = v.path()
                except Exception:
                    pass
            br.close()
    out = {"passi": g.passi, "screenshot": g.screenshot, "sconosciute": prova.cervello.sconosciute,
           "frasi": prova.cervello.frasi, "risultati": prova.cervello.risultati, "errori_server": prova.registro.errori,
           "rete": prova.registro.rete, "fuori": g.fuori, "fogli": g.fogli,
           "non_viste": g.non_viste}
    if filmato and os.path.exists(filmato):
        out["video"] = _video_breve(filmato, os.path.join(cartella, "giornata_video.mp4"))
    return out


def _video_breve(webm, mp4):
    """Il video del telefono del titolare, accelerato x3 e al massimo 90 secondi (se c'è ffmpeg)."""
    if not shutil.which("ffmpeg"):
        return webm
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", webm, "-filter:v", "setpts=PTS/3,fps=15,scale=390:-2",
                        "-an", "-t", "90", "-pix_fmt", "yuv420p", mp4], capture_output=True, timeout=300)
    return mp4 if r.returncode == 0 and os.path.exists(mp4) else webm


def _giornata(g: Giornata, ids: dict, tmp: str, fino: int):
    P = g.passo
    golf_scheda = ids["schede"]["Golf"]

    # ---------------------------------------------------------------- 1. 08:00 buongiorno sul telefono del titolare
    def buongiorno(d, ris):
        d = g.nuovo("titolare_tel", TEL, video=True)
        ris["tempi"]["apertura"] = d.apri()
        # all'ingresso si vede subito «Oggi» col saluto di Jarvis (niente schermata «Tocca ovunque per iniziare»);
        # la giornata la si chiede con «buongiorno», come prima a voce o scritto
        _vero(ris, not d.visibile("#st-porta"), "all'ingresso deve vedersi Oggi, non «Tocca ovunque per iniziare»")
        _contiene(ris, d.testo(".nxj-saluto"), "Buongiorno", dove="ingresso")
        d.foto("01_ingresso_oggi")
        d.page.fill("#nxj-testo-oggi", "Buongiorno")
        d.tocca("#nxj-eroe .nxj-invia", 300)
        d.page.wait_for_selector("#st-gio:not([hidden]) .st-gio-el", timeout=10000)
        d.page.wait_for_timeout(1500)
        _contiene(ris, d.testo("#st-gio-saluto"), "Buongiorno", dove="giornata")
        d.foto("02_buongiorno_giornata")
        d.page.wait_for_function("() => document.querySelector('#st-gio-frase') && !document.querySelector('#st-gio-frase').textContent",
                                 timeout=60000)
        tutto = d.testo("#st-gio")
        ris["giornata"] = tutto[:1500]
        # 20/12 priorità: prima i soldi e le urgenze; l'agenda (non detta a voce) compare sullo schermo dopo, coi riquadri
        _contiene(ris, tutto, "appuntament", "Tagliando Punto", dove="giornata")
        for a in ("Pronte da riconsegnare", "Ferme da più di 60 giorni"):
            _contiene(ris, tutto, a, dove="giornata")
        d.tocca('#st-gio footer [data-gio="chiudi"]', 300)
        _vero(ris, not d.visibile("#st-gio"), "la giornata non si chiude con «Ho capito»")
    P(1, "08:00", "Buongiorno: la giornata detta e mostrata (telefono)", "titolare_tel", buongiorno)

    # ---------------------------------------------------------------- 2. 08:05 il PC del titolare: Oggi coerente
    def pc_oggi(d, ris):
        d = g.nuovo("titolare_pc", PC, {"studio.giornata": _oggi_mem(), "studio.ascolto": "tocco"})
        ris["tempi"]["apertura"] = d.apri()
        num = d.numeri_oggi()
        ris["oggi"] = num
        in_vendita = g.uno("SELECT count(*) AS n FROM gestionale_auto WHERE dealer_id=1 AND stato='in_vendita'")["n"]
        aperti = g.uno("SELECT count(*) AS n FROM studio_lavori WHERE dealer_id=1 AND stato NOT IN ('consegnato','fatturato','annullato')")["n"]
        _vero(ris, num.get("auto in vendita") == in_vendita, f"Oggi dice {num.get('auto in vendita')} auto in vendita, nel database {in_vendita}")
        _vero(ris, num.get("lavori aperti") == aperti, f"Oggi dice {num.get('lavori aperti')} lavori aperti, nel database {aperti}")
        _vero(ris, num.get("appuntamenti") == 4, f"Oggi dice {num.get('appuntamenti')} appuntamenti (sono 4)")
        d.foto("03_pc_oggi")
        d.tab("stock")
        righe = d.page.locator("#st-pannello .nx-auto[data-pg-auto]:visible").count()
        _vero(ris, righe >= in_vendita, f"la sezione Stock mostra {righe} auto, in vendita sono {in_vendita}")
        d.tab("officina")
        txt = d.testo("#st-pannello")
        for modello in ("Punto", "Polo", "Fiesta", "Corsa", "Mito", "Golf"):
            _contiene(ris, txt, modello, dove="sezione Officina")
    P(2, "08:05", "PC del titolare: Oggi, Stock e Officina coerenti", "titolare_pc", pc_oggi)

    # ---------------------------------------------------------------- 3. 08:15 il meccanico inizia (premi e parla)
    def meccanico_inizia(d, ris):
        d = g.nuovo("meccanico_tel", TEL, {"studio.giornata": _oggi_mem(), "studio.ascolto": "tocco"})
        ris["tempi"]["apertura"] = d.apri()
        r, ms = d.tieni_e_parla("Sono Luca, inizio a lavorare sulla Golf della signora Russo")
        ris["tempi"]["risposta"] = ms
        _contiene(ris, r, "Luca", "Golf")
        o = g.uno("SELECT operatore FROM studio_ore WHERE lavoro_id=%s AND fine IS NULL", golf_scheda)
        _vero(ris, o and o["operatore"] == "Luca", f"ore di Luca sulla Golf non partite: {o}")
        _contiene(ris, d.testo("#st-sentito"), "inizio a lavorare", dove="frase capita mostrata")
        d.foto("04_meccanico_premi_e_parla")
    P(3, "08:15", "Meccanico: «inizio sulla Golf» tenendo premuto", "meccanico_tel", meccanico_inizia)
    if fino <= 3:
        return

    # ---------------------------------------------------------------- 4. 08:30 accettazione da libretto
    def accettazione(d, ris):
        d.tab("oggi")
        d.tocca('.pg-subito [data-az="accetta"]', 300)
        d.page.set_input_files("#st-libretto", _file(tmp, "libretto.jpg", libretto_jpeg()))
        d.page.wait_for_function("() => /Dati letti|già in rubrica/.test((document.getElementById('st-acc-out')||{}).textContent||'')", timeout=15000)
        f = d.page.locator("#st-acc-form")
        _vero(ris, f.locator("[name=targa]").input_value() == "GF482TL", "targa non letta dal libretto")
        _vero(ris, f.locator("[name=intestatario]").input_value() == "Giorgio Ferrari", "intestatario non letto")
        f.locator("[name=telefono]").fill("3471234567")
        f.locator("[name=km]").fill("84500")
        f.locator("[name=descrizione]").fill("Tagliando e controllo freni")
        d.foto("05_accettazione_libretto")
        d.tocca(f.locator("button[type=submit]"), 600)
        d.page.wait_for_timeout(800)
        l = g.uno("SELECT l.numero, l.stato, v.targa, c.nome FROM studio_lavori l JOIN studio_veicoli v ON v.id=l.veicolo_id "
                  "LEFT JOIN studio_clienti c ON c.id=l.cliente_id WHERE l.dealer_id=1 ORDER BY l.id DESC LIMIT 1")
        _vero(ris, l and l["targa"] == "GF482TL" and l["nome"] == "Giorgio Ferrari", f"scheda dal libretto non aperta bene: {l}")
        ris["scheda"] = l
        d.foto("06_accettazione_fatta")
    P(4, "08:30", "Accettazione da libretto (foto -> scheda)", "meccanico_tel", accettazione)

    # ---------------------------------------------------------------- 5. 09:00 cliente in salone (venditore al PC)
    def cliente_salone(d, ris):
        d = g.nuovo("venditore_pc", PC, {"studio.giornata": _oggi_mem(), "studio.ascolto": "tocco"})
        ris["tempi"]["apertura"] = d.apri()
        r, ms = d.scrivi("È entrato un nuovo cliente, Roberto Sala, 340 555 6677: gli piace la Golf")
        ris["tempi"]["risposta"] = ms
        _contiene(ris, r, "Roberto Sala")
        t = g.uno("SELECT t.stato, c.nome FROM studio_trattative t JOIN studio_clienti c ON c.id=t.cliente_id "
                  "WHERE t.dealer_id=1 AND c.nome='Roberto Sala'")
        _vero(ris, t, "trattativa di Roberto Sala non creata")
        d.tab("crm")
        _contiene(ris, d.testo("#st-pannello"), "Roberto Sala", dove="sezione Clienti")
        d.foto("07_venditore_cliente_in_salone")
    P(5, "09:00", "Venditore: cliente in salone -> CRM", "venditore_pc", cliente_salone)

    # ---------------------------------------------------------------- 6. 09:30 ricambi arrivati (meccanico)
    def ricambi(d, ris):
        r, ms = d.tieni_e_parla("Sono arrivati i ricambi della Polo")
        ris["tempi"]["risposta"] = ms
        o = g.uno("SELECT stato FROM studio_ordini WHERE id=%s", ids["ordine_polo"])
        _vero(ris, o and o["stato"] == "arrivato", f"ordine della Polo non segnato arrivato: {o}")
        m = g.uno("SELECT quantita FROM studio_ricambi WHERE dealer_id=1 AND codice='PA-77'")
        ris["pastiglie_magazzino"] = m and m["quantita"]
        s = g.uno("SELECT stato FROM studio_lavori WHERE id=%s", ids["schede"]["Polo"])
        _vero(ris, s and s["stato"] != "attesa_ricambi", f"la Polo resta in attesa ricambi: {s}")
        _contiene(ris, r, "Polo")
        d.foto("08_ricambi_arrivati")
    P(6, "09:30", "Meccanico: «sono arrivati i ricambi della Polo»", "meccanico_tel", ricambi)
    if fino <= 6:
        return

    # ---------------------------------------------------------------- 7. 10:00 piano prezzi
    def piano(d, ris):
        prima = {r["id"]: r["prezzo"] for r in g.tutti("SELECT id, prezzo FROM gestionale_auto WHERE dealer_id=1 AND stato='in_vendita'")}
        r, ms = d.scrivi("Fammi un piano prezzi per le auto ferme da più di 60 giorni")
        ris["tempi"]["piano"] = ms
        _contiene(ris, r, "piano")
        dopo = {r["id"]: r["prezzo"] for r in g.tutti("SELECT id, prezzo FROM gestionale_auto WHERE dealer_id=1 AND stato='in_vendita'")}
        _vero(ris, prima == dopo, "il piano ha cambiato dei prezzi senza il sì")
        d.foto("09_piano_prezzi")
        r, ms = d.scrivi("Applicalo")
        ris["tempi"]["applica"] = ms
        _vero(ris, d.chiede_si(), "manca il «Confermi?» con Sì/No")
        # intanto in officina il meccanico dice «sì» (a una sua domanda): non deve confermare il piano del titolare
        m = g.disp["meccanico_tel"]
        rm, _ms = m.tieni_e_parla("Sì")
        ris["si_del_meccanico"] = rm[:200]
        dopo = {r["id"]: r["prezzo"] for r in g.tutti("SELECT id, prezzo FROM gestionale_auto WHERE dealer_id=1 AND stato='in_vendita'")}
        _vero(ris, prima == dopo, "il «sì» detto dal meccanico sul suo telefono ha applicato il piano prezzi del titolare")
        r, ms = d.conferma()
        ris["tempi"]["conferma"] = ms
        dopo = {r["id"]: r["prezzo"] for r in g.tutti("SELECT id, prezzo FROM gestionale_auto WHERE dealer_id=1 AND stato='in_vendita'")}
        cambiate = {k: (prima[k], dopo[k]) for k in prima if dopo.get(k) != prima[k]}
        ris["cambiate"] = cambiate
        _vero(ris, cambiate, "dopo il sì nessun prezzo è cambiato")
        ferme = {r["id"] for r in g.tutti("SELECT id FROM gestionale_auto WHERE dealer_id=1 AND in_stock_dal <= CURRENT_DATE - 60")}
        _vero(ris, set(cambiate) <= ferme, f"cambiate auto non ferme da 60 giorni: {set(cambiate) - ferme}")
        _vero(ris, all(b < a for a, b in cambiate.values()), f"un prezzo è salito: {cambiate}")
        d.tab("stock")
        txt = d.testo("#st-pannello")
        for k, (a, b) in list(cambiate.items())[:3]:
            _contiene(ris, txt, f"{b:,}".replace(",", "."), dove="sezione Stock (prezzo nuovo)")
    P(7, "10:00", "Titolare PC: piano prezzi, «applicalo», sì", "titolare_pc", piano)

    # ---------------------------------------------------------------- 8. 10:30 Occasioni + avvisami + comprata
    def occasioni(d, ris):
        r, ms = d.scrivi("Cercami una Golf diesel sotto i 15.000")
        ris["tempi"]["cerca"] = ms
        _contiene(ris, r, "Golf")
        d.page.wait_for_timeout(600)
        d.foto("10_occasioni_golf")
        n0 = g.uno("SELECT count(*) AS n FROM ricerche_salvate WHERE dealer_id=1")["n"]
        r, ms = d.scrivi("Avvisami quando esce una Golf così")
        n1 = g.uno("SELECT count(*) AS n FROM ricerche_salvate WHERE dealer_id=1")["n"]
        # «Golf diesel fino a 15.000» ce l'ha già tra le ricerche salvate (stessi filtri): si riusa, mai una doppia
        gia = g.tutti("SELECT attiva FROM ricerche_salvate WHERE dealer_id=1 AND filtri->>'modello' ILIKE 'golf' AND filtri->'carb' ? 'diesel'")
        _vero(ris, n1 == n0 and len(gia) == 1 and gia[0]["attiva"], f"ricerca salvata doppia o spenta ({n0} -> {n1}): {gia}")
        _contiene(ris, r, "avviso")
        s0 = g.uno("SELECT count(*) AS n FROM gestionale_auto WHERE dealer_id=1")["n"]
        r, ms = d.scrivi("L'ho comprata la seconda a 13.400")
        _vero(ris, d.chiede_si(), f"manca il «Confermi?» per la comprata: {r[:200]}")
        r, ms = d.conferma()
        s1 = g.uno("SELECT count(*) AS n FROM gestionale_auto WHERE dealer_id=1")["n"]
        _vero(ris, s1 == s0 + 1, f"la comprata non è entrata nello stock ({s0} -> {s1})")
        a = g.uno("SELECT marca, modello, stato, comprata_a FROM gestionale_auto WHERE dealer_id=1 ORDER BY id DESC LIMIT 1")
        ris["comprata"] = a
        _vero(ris, a and a["modello"].lower().startswith("golf") and int(a["comprata_a"] or 0) == 13400, f"auto comprata sbagliata: {a}")
        d.foto("11_comprata")
    P(8, "10:30", "Titolare telefono: Occasioni, avvisami, comprata", "titolare_tel", occasioni)
    if fino <= 8:
        return

    # ---------------------------------------------------------------- 9. 11:00 permuta con foto e voce
    def permuta(d, ris):
        d.tab("oggi")
        d.page.wait_for_selector(".pm-subito", timeout=8000)
        d.tocca(".pm-subito", 600)
        d.page.wait_for_selector("#pm-file", state="attached", timeout=8000)
        files = [_file(tmp, f"permuta{i}.jpg", jpeg((80 + 30 * i, 90, 120), f"Passat {i}", danno=i == 1)) for i in range(3)]
        d.page.set_input_files("#pm-file", files)
        d.page.wait_for_function("() => document.querySelectorAll('.pm-foto figure').length >= 3", timeout=20000)
        g.di("Targa EX918KD, 134.000 km, del 2016, diesel, la frizione slitta, tagliandi fatti")
        d.page.locator("#pm-mic").scroll_into_view_if_needed()
        b = d.page.locator("#pm-mic").bounding_box()
        d.page.evaluate("([x, y]) => document.getElementById('pm-mic').dispatchEvent(new PointerEvent('pointerdown', {bubbles: true, pointerId: 2, pointerType: 'touch', isPrimary: true, clientX: x, clientY: y}))",
                        [b["x"] + 10, b["y"] + 10])
        d.page.wait_for_timeout(1000)
        d.page.evaluate("() => document.getElementById('pm-mic').dispatchEvent(new PointerEvent('pointerup', {bubbles: true, pointerId: 2, pointerType: 'touch', isPrimary: true}))")
        d.page.wait_for_function("() => /134\\.000|EX918KD/.test(document.querySelector('.pm-scheda') ? document.querySelector('.pm-scheda').textContent : '')", timeout=15000)
        d.tocca("[data-pm-valuta]", 300)
        d.page.wait_for_selector(".pm-esito", timeout=20000)
        txt = d.testo(".pm-scheda")
        _contiene(ris, txt, "Prezzo massimo di ritiro", "Offerta di partenza", "frizione", dove="permuta")
        p = g.uno("SELECT targa, prezzo_max, offerta FROM studio_permute WHERE dealer_id=1 ORDER BY id DESC LIMIT 1")
        ris["permuta"] = p
        _vero(ris, p and p["targa"] == "EX918KD" and (p["offerta"] or 0) <= (p["prezzo_max"] or 0), f"permuta non salvata bene: {p}")
        d.foto("12_permuta_foto_e_voce")
        d.page.keyboard.press("Escape")
    P(9, "11:00", "Titolare telefono: permuta con 3 foto e voce", "titolare_tel", permuta)

    # ---------------------------------------------------------------- 10. 11:30 vendita a commercianti
    def b2b(d, ris):
        r, ms = d.scrivi("Proponi la Giulietta ai commercianti della zona")
        ris["tempi"]["proponi"] = ms
        _contiene(ris, r, "commercianti")
        d.page.wait_for_timeout(500)
        d.foto("13_proposta_commercianti")
        r, ms = d.scrivi("Mandala")
        _vero(ris, d.chiede_si(), f"manca il «Confermi?» per mandare la proposta: {r[:200]}")
        n0 = len(g.prova.inviate)
        r, ms = d.conferma()
        _vero(ris, len(g.prova.inviate) > n0, "nessuna email partita ai commercianti dopo il sì")
        ris["email"] = len(g.prova.inviate) - n0
    P(10, "11:30", "Titolare PC: Giulietta ai commercianti", "titolare_pc", b2b)

    # ---------------------------------------------------------------- 11. 12:00 tre cose in una frase sulla Yaris
    def yaris(d, ris):
        y = ids["auto"]["Toyota Yaris"]
        foto0 = [x["id"] for x in g.tutti("SELECT id FROM gestionale_foto WHERE auto_id=%s ORDER BY posizione, id", y)]
        r, ms = d.scrivi("Sulla Yaris metti come copertina la terza foto, abbassala a 16.900 e mettila online")
        ris["tempi"]["prepara"] = ms
        _vero(ris, d.chiede_si() and d.page.locator("#palco .nxp-da ol li:visible, #st-jarvis.aperto .st-azione .st-piano li").count() == 3, "il piano non mostra le 3 cose da fare")
        d.foto("14_yaris_tre_cose_un_si")
        r, ms = d.conferma()
        ris["tempi"]["conferma"] = ms
        a = g.uno("SELECT prezzo FROM gestionale_auto WHERE id=%s", y)
        _vero(ris, a["prezzo"] == 16900, f"prezzo della Yaris non cambiato: {a}")
        foto1 = [x["id"] for x in g.tutti("SELECT id FROM gestionale_foto WHERE auto_id=%s ORDER BY posizione, id", y)]
        _vero(ris, foto1 and foto1[0] == foto0[2], f"copertina della Yaris non cambiata: {foto0} -> {foto1}")
        _contiene(ris, r, "Yaris")
    P(11, "12:00", "Titolare telefono: copertina + prezzo + online in una frase", "titolare_tel", yaris)
    if fino <= 11:
        return

    # ---------------------------------------------------------------- 12. 14:00 il meccanico ha finito la Fiesta
    def finita(d, ris):
        r, ms = d.tieni_e_parla("Ho finito la frizione della Fiesta")
        ris["tempi"]["risposta"] = ms
        s = g.uno("SELECT stato FROM studio_lavori WHERE id=%s", ids["schede"]["Fiesta"])
        _vero(ris, s["stato"] == "pronto", f"la Fiesta non è pronta: {s}")
        o = g.uno("SELECT count(*) AS n FROM studio_ore WHERE lavoro_id=%s AND fine IS NULL", ids["schede"]["Fiesta"])
        _vero(ris, o["n"] == 0, "le ore della Fiesta restano aperte")
        d.foto("15_meccanico_finito")
    P(12, "14:00", "Meccanico: «ho finito la Fiesta»", "meccanico_tel", finita)

    # ---------------------------------------------------------------- 13. 14:15 fattura con i dati fiscali che mancano
    def fattura(d, ris):
        r, ms = d.scrivi("Fai la fattura della Fiesta di Verdi")
        ris["risposta"] = r[:300]
        d.page.wait_for_timeout(500)
        d.foto("16_fattura_dati_mancanti")
        _contiene(ris, r, "codice fiscale", "Luca Verdi")
        _vero(ris, not d.chiede_si(1500), "chiede il sì per una fattura che non si può fare")
        r, ms = d.scrivi("Codice fiscale VRDLCU80A01F205J, via Manzoni 3, 20099 Sesto San Giovanni, Milano")
        _vero(ris, d.chiede_si(), f"dopo i dati manca il «Confermi?» della fattura: {r[:200]}")
        r, ms = d.conferma()
        ris["tempi"]["fattura"] = ms
        f = g.uno("SELECT stato, fattura_numero FROM studio_lavori WHERE id=%s", ids["schede"]["Fiesta"])
        ris["fattura"] = f
        _vero(ris, f and f["fattura_numero"], f"fattura della Fiesta non emessa: {f} / {r[:200]}")
        _contiene(ris, r, "fattura")
        d.foto("17_fattura_emessa")
    P(13, "14:15", "Titolare PC: fattura con dati fiscali mancanti", "titolare_pc", fattura)
    if fino <= 13:
        return
    _pomeriggio(g, ids, tmp, fino)


def _pomeriggio(g: Giornata, ids: dict, tmp: str, fino: int):
    P = g.passo

    # ---------------------------------------------------------------- 14. 15:00 «come vado?» e i Conti
    def come_vado(d, ris):
        r, ms = d.scrivi("Come vado questo mese?")
        ris["tempi"]["risposta"] = ms
        _contiene(ris, r, "utile")
        d.page.wait_for_timeout(400)
        d.foto("18_come_vado")
        vendute = g.uno("SELECT count(*) AS n, coalesce(sum(venduta_a),0) AS incasso FROM gestionale_auto WHERE dealer_id=1 "
                        "AND stato='venduta' AND venduta_il >= date_trunc('month', now())")
        ris["vendute_mese"] = vendute
        d.tab("conti")
        # la T-Roc è venduta 11 giorni fa: nei primi giorni del mese sta in «Mese scorso»
        if not g.uno("SELECT 1 AS si FROM gestionale_auto WHERE dealer_id=1 AND modello='T-Roc' AND venduta_il >= date_trunc('month', now())"):
            d.page.locator("[data-periodo='mese_scorso']").first.click()
            d.page.wait_for_selector("[data-periodo='mese_scorso'][aria-pressed='true']", timeout=10000)
        txt = d.testo("#st-pannello")
        _contiene(ris, txt, "T-Roc", dove="sezione Conti (auto vendute del mese)")
    P(14, "15:00", "Titolare telefono: «come vado?» e sezione Conti", "titolare_tel", come_vado)

    # ---------------------------------------------------------------- 15. 15:20 un cliente chiede il tagliando dal sito
    def dal_sito(d, ris):
        c = g.nuovo("cliente_sito", TEL)
        c.apri("/salone/wrc-auto/officina")
        _contiene(ris, c.testo("main"), "Prenota il tagliando", dove="pagina Officina del sito")
        c.foto("19_sito_cliente_prenota")
        domani = (OROLOGIO().date() + timedelta(days=1)).isoformat()
        f = c.page.locator("form.mo").first
        for nome, val in (("nome", "Alessia Fumagalli"), ("telefono", "347 998 1122"), ("auto", "Fiat 500"), ("targa", "FN321ZZ")):
            if f.locator(f"[name={nome}]").count():
                f.locator(f"[name={nome}]").fill(val)
        if f.locator("[name=giorno]").count():
            try:
                f.locator("[name=giorno]").fill(domani)
            except Exception:
                f.locator("[name=giorno]").select_option(index=1)
        if f.locator("[name=ora]").count():
            try:
                f.locator("[name=ora]").select_option(index=1)
            except Exception:
                f.locator("[name=ora]").fill("09:00")
        if f.locator("[name=consenso]").count():
            f.locator("[name=consenso]").check()
        c.tocca(f.locator("button[type=submit]"), 800)
        _contiene(ris, c.testo("body"), "conferm", dove="risposta del sito al cliente")
        rq = g.uno("SELECT id, tipo, nome FROM gestionale_richieste WHERE dealer_id=1 ORDER BY id DESC LIMIT 1")
        _vero(ris, rq and rq["tipo"] == "tagliando", f"richiesta di tagliando non arrivata: {rq}")
        # il titolare, al PC: la vede (avviso) e la conferma a voce
        d.page.reload(wait_until="domcontentloaded")
        d.page.wait_for_function("() => !document.querySelector('.st-wait')", timeout=15000)
        n = d.testo("#st-avvisi-n") if d.visibile("#st-avvisi-n") else "0"          # il numero sulla campanella
        ris["avvisi"] = n
        _vero(ris, n not in ("", "0"), "nessun avviso per la richiesta dal sito")
        d.tab("sito")
        _contiene(ris, d.testo("#st-pannello"), "Alessia Fumagalli", dove="sezione Il tuo sito")
        a0 = g.uno("SELECT count(*) AS n FROM studio_agenda WHERE dealer_id=1")["n"]
        r, ms = d.scrivi("Confermagli il tagliando di domani")
        # unione ondata 4 (sicurezza, parte 1): la richiesta è scritta dal cliente sul sito (testo di fuori), quindi
        # confermarla chiede il sì al titolare
        if d.chiede_si():
            r, ms = d.conferma()
        a1 = g.uno("SELECT count(*) AS n FROM studio_agenda WHERE dealer_id=1")["n"]
        _vero(ris, a1 == a0 + 1, f"appuntamento non messo in agenda ({a0} -> {a1}): {r[:200]}")
        d.foto("20_sito_richiesta_confermata")
    P(15, "15:20", "Cliente dal sito: tagliando -> titolare conferma", "titolare_pc", dal_sito)

    # ---------------------------------------------------------------- 16. 16:00 reel su Instagram
    def social(d, ris):
        r, ms = d.scrivi("Pubblica il reel della Golf su Instagram stasera alle 19")
        ris["tempi"]["prepara"] = ms
        _vero(ris, d.page.evaluate(d.IN_VISTA, ["#palco video, #st-chat .st-azione video", ""]), "manca l'anteprima del video prima del sì")
        _vero(ris, d.chiede_si(), f"manca il «Confermi?» del post: {r[:200]}")
        d.foto("21_reel_anteprima")
        r, ms = d.conferma()
        p = g.uno("SELECT stato, confermato_il, quando FROM studio_social_post WHERE dealer_id=1 ORDER BY id DESC LIMIT 1")
        ris["post"] = p
        _vero(ris, p and p["confermato_il"], f"post non confermato: {p}")
    P(16, "16:00", "Titolare telefono: reel della Golf su Instagram", "titolare_tel", social)

    # ---------------------------------------------------------------- 17. 16:30 il browser del salone: carrello
    def carrello(d, ris):
        import urllib.request
        from dealfinder.web import gestionale_canali as GCA
        k = GCA.chiave_estensione(1)

        def http(metodo, percorso, corpo=None):
            q = urllib.request.Request(g.url + percorso, method=metodo, data=json.dumps(corpo).encode() if corpo is not None else None,
                                       headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(q, timeout=20) as x:
                return json.loads(x.read() or b"{}")
        http("GET", f"/api/studio/browser/attendi?k={k}&v=1.3.0&t=0")          # l'estensione del PC del salone è accesa
        r, ms = d.scrivi("Mettimi nel carrello le pastiglie anteriori della Polo su ricambi-rossi.it")
        _contiene(ris, r, "carrello", "il pagamento")
        d.page.wait_for_selector("#stb:not([hidden])", timeout=10000)
        d.foto("22a_browser_al_lavoro")
        # l'estensione prende il compito e fa i passi (il cervello del browser è il modello finto)
        pacco = http("GET", f"/api/studio/browser/attendi?k={k}&v=1.3.0&t=0").get("compito")
        _vero(ris, pacco, "l'estensione non riceve il compito")
        invio, fine = {}, None
        for _ in range(8):
            if not pacco:
                break
            out = http("POST", "/api/studio/browser/passo", {"id": pacco["id"], "firma": pacco["firma"], **invio})
            if "fine" in out:
                fine = out["fine"]
                break
            cmd = out.get("comando") or {}
            invio = {"risultato": {"testo": "Pagina aperta: 3 risultati per pastiglie anteriori Polo.",
                                   "url": cmd.get("url") or "https://ricambi-rossi.it/carrello", "titolo": "Ricambi Rossi"}}
        ris["browser_fine"] = fine
        _vero(ris, fine and fine.get("stato") == "finito", f"il lavoro nel browser non finisce: {fine}")
        # il pannello (si rilegge da solo ogni pochi secondi) dice che ha finito e cosa ha fatto
        d.page.wait_for_function("() => /Ho messo nel carrello/i.test((document.getElementById('stb')||{}).textContent || '')", timeout=20000)
        _contiene(ris, d.testo("#stb"), "finito", "Ho messo nel carrello", dove="pannello del browser")
        d.foto("22b_browser_carrello_fatto")
    P(17, "16:30", "Titolare PC: browser del salone, carrello", "titolare_pc", carrello)

    # ---------------------------------------------------------------- 18. 17:00 su misura
    def su_misura(d, ris):
        d.tab("oggi")
        # unione ondata 4: Fai subito ha 6 tasti scelti (comodita-finale), «Auto nuova» di base non c'è più
        tasto = '.pg-subito [data-az="nuovo-app"]'
        _vero(ris, d.visibile(tasto), "manca il tasto «Appuntamento» prima di toglierlo")
        r, ms = d.scrivi("Togli il tasto Appuntamento, non lo uso mai")
        _vero(ris, d.chiede_si(), f"manca il «Confermi?» per togliere il tasto: {r[:200]}")
        r, ms = d.conferma()
        d.chiudi_foglio()
        d.page.wait_for_timeout(600)
        _vero(ris, not d.visibile(tasto), "il tasto «Appuntamento» è ancora lì")
        r, ms = d.scrivi("Fammi le stime più basse, più prudenti")
        _vero(ris, d.chiede_si(), f"manca il «Confermi?» per le stime: {r[:200]}")
        r, ms = d.conferma()
        _contiene(ris, r, "più basse")
        d.foto("23_su_misura")
    P(18, "17:00", "Titolare telefono: togli un tasto, stime più prudenti", "titolare_tel", su_misura)

    # ---------------------------------------------------------------- 19. 17:30 promemoria, e alle 18 arriva
    def promemoria(d, ris):
        r, ms = d.scrivi("Ricordami alle 18 di chiamare Roberto Sala per la prova della Golf")
        _contiene(ris, r, "18")
        p = g.uno("SELECT testo, quando FROM studio_promemoria WHERE dealer_id=1 ORDER BY id DESC LIMIT 1")
        ris["promemoria"] = p
        _vero(ris, p and "Roberto Sala" in p["testo"], f"promemoria non salvato: {p}")
    P(19, "17:30", "Titolare telefono: promemoria per le 18", "titolare_tel", promemoria)

    # ---------------------------------------------------------------- 20. 18:00 il promemoria suona
    def suona(d, ris):
        _vero(ris, (ris["giro"].get("notifiche") or {}).get("promemoria") == 1, f"il promemoria delle 18 non è partito: {ris['giro']}")
        # la pagina rilegge gli avvisi ogni minuto (orologio vero): l'avviso arriva in chat con 🔔 e il campanello lo conta
        d.page.wait_for_function("() => [...document.querySelectorAll('#st-chat .st-msg.avviso')].some(x => /Roberto Sala/.test(x.textContent))",
                                 timeout=75000)
        ris["campanello"] = d.page.locator("#st-avvisi-n").inner_text()
        av = [x for x in d.page.locator("#st-chat .st-msg.avviso").all_inner_texts() if "Roberto Sala" in x]
        _contiene(ris, av[-1] if av else "", "🔔", "Promemoria", dove="avviso del promemoria")
        detto = " | ".join(g.prova.parlate[-5:]) + " | " + (d.page.evaluate("() => window.__g.detto.join(' | ')") or "")
        _vero(ris, "Promemoria" in detto, f"il promemoria urgente non è stato detto a voce: {detto[-200:]}")
        d.foto("24_promemoria_delle_18")
    P(20, "18:00", "Le 18: il promemoria arriva sul telefono", "titolare_tel", suona)

    # ---------------------------------------------------------------- 21. 18:45 cosa mi sono perso
    def perso(d, ris):
        r, ms = d.scrivi("Cosa mi sono perso?")
        ris["tempi"]["risposta"] = ms
        _contiene(ris, r, "Roberto Sala")
        d.foto("25_cosa_mi_sono_perso")
    P(21, "18:45", "Titolare telefono: cosa mi sono perso", "titolare_tel", perso)

    # ---------------------------------------------------------------- 21. 19:00 fine giornata: tutto torna?
    def fine(d, ris):
        d.page.reload(wait_until="domcontentloaded")
        d.page.wait_for_function("() => !document.querySelector('.st-wait')", timeout=15000)
        d.tab("oggi")
        num = d.numeri_oggi()
        ris["oggi"] = num
        in_vendita = g.uno("SELECT count(*) AS n FROM gestionale_auto WHERE dealer_id=1 AND stato='in_vendita'")["n"]
        aperti = g.uno("SELECT count(*) AS n FROM studio_lavori WHERE dealer_id=1 AND stato NOT IN ('consegnato','fatturato','annullato')")["n"]
        _vero(ris, num.get("auto in vendita") == in_vendita, f"fine giornata: Oggi {num.get('auto in vendita')} auto, database {in_vendita}")
        _vero(ris, num.get("lavori aperti") == aperti, f"fine giornata: Oggi {num.get('lavori aperti')} lavori aperti, database {aperti}")
        d.foto("26_fine_giornata_pc")
        d.tab("agenda")
        _contiene(ris, d.testo("#st-pannello"), "Tagliando", dove="Agenda")
        d.tab("stock")
        _contiene(ris, d.testo("#st-pannello"), "16.900", dove="Stock (prezzo nuovo della Yaris)")
        d.tab("officina")
        txt = d.testo("#st-pannello")
        _contiene(ris, txt, "GF482TL", dove="Officina (scheda del libretto)")
    P(22, "19:00", "Fine giornata al PC: le sezioni tornano col database", "titolare_pc", fine)

    # ---------------------------------------------------------------- 23. 19:05 entra un quinto apparecchio
    def quinto(d, ris):
        """Al massimo 4 apparecchi insieme (MAX_DISPOSITIVI): entra il telefono di Gianni e chi non usava Studio da più
        tempo (il PC del venditore, fermo dalle 9) esce. Deve capire perché, non solo «Entra in Studio»."""
        from dealfinder.web import auth
        g.prova.token_nuovo("gianni")
        usciti = {r["id"] for r in g.tutti("SELECT id FROM dealer_sessions WHERE dealer_id=1 AND revoked_why='altro_dispositivo'")}
        chi = [k for k, x in g.disp.items() if x.token and auth.read_token(x.token)["sid"] in usciti]
        ris["uscito"] = chi
        _vero(ris, len(chi) == 1, f"doveva uscire un solo apparecchio, usciti: {chi}")
        if not chi:
            return
        v = g.disp[chi[0]]
        v.page.reload(wait_until="domcontentloaded")
        v.page.wait_for_selector(".st-login", timeout=10000)
        _contiene(ris, v.testo(".st-login"), "altro dispositivo", "Entra in Studio", dove="pagina di chi è uscito")
        v.foto("27_uscito_per_un_altro_apparecchio")
        for k, x in g.disp.items():
            if k not in chi and x.token:
                _vero(ris, not x.visibile(".st-login"), f"{k} è stato buttato fuori")
    P(23, "19:05", "Un quinto telefono entra: chi esce capisce perché", "titolare_pc", quinto)


def main(cartella: str, fino: int = 99) -> dict:
    p = Prova()
    if not p.avvia():
        return {"saltato": "Postgres non disponibile"}
    try:
        return gioca(p, cartella, fino)
    finally:
        p.ferma()


if __name__ == "__main__":
    out = main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/giornata", int(sys.argv[2]) if len(sys.argv) > 2 else 99)
    print(json.dumps(out, ensure_ascii=False, default=str, indent=1))
