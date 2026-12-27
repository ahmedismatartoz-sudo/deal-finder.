"""Jarvis 2, la pagina (static/scovo/jarvis2.html|js|css) nel browser, con il server del contratto (docs/jarvis2.md) e OpenAI Realtime finti.

Si prova: la macchina a stati, una voce per volta, l'interruzione, il microfono chiuso mentre parla, gli errori, lo scritto, i lavori lunghi,
e su ogni telefono che niente si sovrapponga, esca dallo schermo o resti vuoto. FOTO=cartella salva le immagini."""
import json
import os
from pathlib import Path
from urllib.parse import urlparse

import pytest

pw = pytest.importorskip("playwright.sync_api")
SITO = Path(__file__).resolve().parent.parent / "dealfinder/web/static/scovo"
TIPI = {".js": "application/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png", ".html": "text/html; charset=utf-8"}
BASE = "http://studio.test"
SCHERMI = {"se": (375, 667, 1), "se_safari": (375, 553, 1), "15pro": (393, 852, 1), "15pro_safari": (393, 659, 1), "android": (412, 839, 1), "android_piccolo": (360, 640, 1), "traverso": (844, 390, 1), "pc": (1440, 900, 0)}
FOTO = os.environ.get("FOTO", "")

FINTO = r"""
(() => {
  const F = window.F = {spediti: [], pc: [], mic: [], tracce: [], attivo: null, suona: null, doppie: 0, n: 0, durata: 250, attesa: {}, liv: 0, luci: 0, giu: null, apri: true, nega: "", audio: [], tagli: [], fermate: 0, fonte: null, unico: false, chiuse: 0};
  const T = (id, madre) => { const t = {id, enabled: true, muted: false, readyState: "live", kind: "audio", stop() { t.readyState = "ended"; }, clone() { return T(id + "-copia", t); }}; F.tracce.push(t); return t; };
  window.MediaStream = class { constructor(t) { this.t = t || []; } getTracks() { return this.t; } getAudioTracks() { return this.t; } };
  Object.defineProperty(navigator, "mediaDevices", {configurable: true, value: {getUserMedia: async v => { F.mic.push(v); await new Promise(r => setTimeout(r, F.attesa.mic || 5)); if (F.nega) throw Object.assign(new Error("x"), {name: F.nega}); return new MediaStream([T("mic" + F.mic.length)]); }}});
  Object.defineProperty(navigator, "wakeLock", {configurable: true, value: {request: async () => { F.luci++; return {addEventListener() {}, release: async () => { F.luci--; }}; }}});
  window.AudioContext = class { constructor() { this.state = "suspended"; this.sampleRate = 48000; } async resume() { this.state = "running"; } async suspend() { this.state = "suspended"; } createMediaStreamSource() { return {connect() {}}; } createGain() { return {connect() {}}; } createMediaStreamDestination() { return {stream: new MediaStream([])}; }
    async decodeAudioData(a) { if (a.byteLength < 10) throw new Error("x"); const d = Float32Array.from({length: 24000}, (_, i) => i > 4800 && i < 19200 ? .3 : 0); return {duration: d.length / 48000, sampleRate: 48000, getChannelData: () => d}; }
    createBufferSource() { const n = {connect() {}, start(q, da, dura) { F.tagli.push([da, dura]); if (F.fonte) F.doppie++; F.fonte = n; n.t = setTimeout(() => { F.fonte = null; n.onended && n.onended(); }, F.durata); }, stop() { clearTimeout(n.t); if (F.fonte === n) F.fonte = null; F.fermate++; }}; return n; }
    createAnalyser() { return {fftSize: 1024, frequencyBinCount: 512, getByteFrequencyData(a) { a.fill(0); }, getByteTimeDomainData(a) { for (let i = 0; i < a.length; i++) a[i] = 128 + Math.round(128 * F.liv * (i % 2 ? 1 : -1)); }}; } };
  /* quanti osservatori mette la pagina (quella vecchia ne aveva una cinquantina a catena) */
  const MO = window.MutationObserver; F.osservatori = 0; window.MutationObserver = class extends MO { constructor(f) { super(f); if (/static\/scovo/.test(new Error().stack)) F.osservatori++; } };
  /* <audio>: srcObject accetta il flusso finto */
  Object.defineProperty(HTMLMediaElement.prototype, "srcObject", {configurable: true, get() { return this._s || null; }, set(v) { this._s = v; }});
  HTMLMediaElement.prototype.play = function () { F.audio.push(this.srcObject ? "flusso" : "silenzio"); return Promise.resolve(); };
  const e = F.ev = x => F.canale && F.canale.readyState === "open" && F.canale.onmessage({data: JSON.stringify(x)});
  const dopo = (ms, f) => setTimeout(f, ms);
  F.rispondi = (o = {}) => { const id = "r" + (++F.n), r = F.attivo = {id}; e({type: "response.created", response: {id, metadata: o.metadata}});
    dopo(o.dopo ?? 20, () => { if (F.attivo !== r) return; const out = [];
      if (o.testo) { out.push({type: "message", content: [{type: "output_audio"}]}); e({type: "response.output_audio_transcript.delta", response_id: id, delta: o.testo}); F.suona = id; e({type: "output_audio_buffer.started", response_id: id}); }
      for (const c of o.chiama || []) { const i = {type: "function_call", name: c[0], call_id: "c" + (++F.n), arguments: JSON.stringify(c[1] || {})}; out.push(i); e({type: "response.output_item.done", response_id: id, item: i}); }
      F.attivo = null; e({type: "response.done", response: {id, status: o.stato || "completed", status_details: o.dettagli, output: out}});
      if (o.testo) dopo(F.durata, () => { if (F.suona === id) { F.suona = null; e({type: "output_audio_buffer.stopped", response_id: id}); } }); }); return id; };
  const riceve = m => { F.spediti.push(m);
    if (m.type === "response.create") { if (F.attivo || F.suona) { F.doppie++; return e({type: "error", error: {code: "conversation_already_has_active_response"}}); } if (F.sordo) return; const d = /«(.*)»$/s.exec((m.response || {}).instructions || ""); F.rispondi({testo: d ? d[1] : "Va bene.", metadata: (m.response || {}).metadata, ...F.bocca}); }
    if (m.type === "response.cancel") { const r = F.attivo; F.attivo = null; r ? e({type: "response.done", response: {id: r.id, status: "cancelled", output: []}}) : e({type: "error", error: {code: "response_cancel_not_active"}}); }
    if (m.type === "output_audio_buffer.clear" && F.suona) { const id = F.suona; F.suona = null; e({type: "output_audio_buffer.cleared", response_id: id}); } };
  /* il titolare dice una frase; come risponde da solo il modello: chiama uno strumento o parla. trascrizione: ms di ritardo, null = mai */
  F.inizia = () => { F.item = "i" + (++F.n); e({type: "input_audio_buffer.speech_started", item_id: F.item}); if (F.attivo) { const r = F.attivo; F.attivo = null; e({type: "response.done", response: {id: r.id, status: "cancelled", output: []}}); } };
  F.finisce = (testo, o = {}) => { const item = F.item; e({type: "input_audio_buffer.speech_stopped", item_id: item}); const tr = () => e({type: "conversation.item.input_audio_transcription.completed", item_id: item, transcript: testo}); o.trascrizione === undefined ? tr() : o.trascrizione === null || dopo(o.trascrizione, tr); if (!o.zitto && F.unico) F.rispondi(o); };
  F.dice = (testo, o) => { F.inizia(); F.finisce(testo, o); };
  window.RTCPeerConnection = class { constructor() { this.connectionState = "new"; F.pc.push(this); this.tracce = []; } addTrack(t) { this.tracce.push(t); } close() { this.connectionState = "closed"; }
    createDataChannel() { const c = F.canale = {readyState: "connecting", send: x => riceve(JSON.parse(x)), close() { c.readyState = "closed"; }}; return c; }
    async createOffer() { return {sdp: "v=0"}; } async setLocalDescription() {}
    async setRemoteDescription() { if (!F.apri) return; this.connectionState = "connected"; this.ontrack && this.ontrack({streams: [new MediaStream([])], track: {}}); F.canale.readyState = "open"; F.canale.onopen(); } };
  const vera = window.fetch; window.fetch = async (u, o) => { for (const k in F.attesa) if (String(u).includes(k)) await new Promise((r, no) => { setTimeout(r, F.attesa[k]); o && o.signal && o.signal.addEventListener("abort", () => no(new DOMException("x", "AbortError"))); }); if (F.giu && String(u).includes(F.giu)) throw new TypeError("rete"); const r = await vera(u, o); if (r.headers.get("x-eventi")) return scorre(await r.json(), o); return r; };
  /* la risposta a eventi arriva davvero un pezzo per volta, coi tempi decisi dalla prova; null = la connessione cade lì */
  const scorre = (ev, o) => { const t = new TextEncoder(); let ferma = false; o.signal.addEventListener("abort", () => { ferma = true; F.chiuse++; });
    return new Response(new ReadableStream({async start(c) { c.enqueue(t.encode(": vivo\n\n")); for (const [ms, tipo, d] of ev) { await new Promise(r => setTimeout(r, ms * (F.lento || 1))); if (ferma) return c.error(new DOMException("x", "AbortError")); if (!tipo) return c.error(new TypeError("rete"));
      const x = t.encode("event: " + tipo + "\ndata: " + JSON.stringify(d) + "\n\n"), m = x.length >> 1; c.enqueue(x.slice(0, m)); c.enqueue(x.slice(m)); } c.close(); }}), {headers: {"Content-Type": "text/event-stream; charset=utf-8"}}); };
  try { localStorage.setItem("scovo.token", JSON.stringify("demo")); } catch (x) {}
})();
"""
CONTROLLO = r"""
() => {
  const q = s => document.querySelector(s), r = e => { const x = e.getBoundingClientRect(); return {n: e.id || e.className, a: x.top, b: x.bottom, s: x.left, d: x.right, w: x.width, h: x.height}; }, guai = [], alt = innerHeight, R = document.getElementById("j2"), st = Jarvis2.S;
  const pezzi = [".j2-testa", "#j2-sfera", "#j2-frase", "#j2-carta", ".j2-piede"].map(q).filter(e => e.offsetWidth).map(r);
  for (const p of pezzi) if (p.a < -1 || p.b > alt + 1 || p.s < -1 || p.d > innerWidth + 1) guai.push("fuori schermo: " + JSON.stringify(p));
  for (let i = 0; i < pezzi.length; i++) for (let k = i + 1; k < pezzi.length; k++) { const a = pezzi[i], b = pezzi[k]; if (a.b > b.a + 1 && b.b > a.a + 1 && a.d > b.s + 1 && b.d > a.s + 1) guai.push(a.n + " sopra " + b.n); }
  if (document.documentElement.scrollWidth > innerWidth + 1 || document.documentElement.scrollHeight > alt + 1) guai.push("la pagina scorre");
  const pi = r(q(".j2-piede")), casa = r(R); if (Math.abs(pi.b - casa.b) > 2) guai.push("il microfono non è in basso: " + pi.b);
  const sf = r(q("#j2-sfera")); if (sf.w < 60 || sf.h < 60) guai.push("sfera piccola o sparita " + sf.w + "x" + sf.h);
  const t = q("#j2-tela"), d = t.getContext("2d").getImageData(t.width / 2 - 20, t.height / 2 - 20, 40, 40).data; let pieni = 0; for (let i = 3; i < d.length; i += 4) pieni += d[i] > 200; if (pieni < 1200) guai.push("sfera non disegnata " + pieni);
  const f = q("#j2-frase"), fs = q("#j2-frase span"), cs = getComputedStyle(f); if (!f.textContent.trim()) guai.push("frase vuota"); if (fs.getBoundingClientRect().height > parseFloat(cs.lineHeight) * 2 + 2) guai.push("frase oltre due righe"); if (cs.opacity !== "1") guai.push("frase sbiadita");
  const tasto = st.scrivo ? q("#j2-invia") : q("#j2-mic"), tr = r(tasto); if (tr.w < (st.scrivo ? 44 : 72) || tr.h < (st.scrivo ? 44 : 72)) guai.push("tasto piccolo o assente " + JSON.stringify(tr));
  if (document.elementFromPoint((tr.s + tr.d) / 2, (tr.a + tr.b) / 2)?.closest("button") !== tasto) guai.push("tasto coperto");
  if (!st.scrivo && !q("#j2-etichetta").textContent) guai.push("etichetta vuota");
  const c = q("#j2-carta"); if (st.carta && !c.offsetWidth) guai.push("scheda non mostrata");
  if (c.offsetWidth) { const k = r(c), scorre = st.basso; for (const b of c.querySelectorAll(".j2-tasti button")) { const x = r(b); if (x.h < 48) guai.push("tasto della scheda basso"); if (!scorre && (x.b > k.b + 1 || x.a < k.a - 1)) guai.push("tasto della scheda tagliato"); if (x.s < k.s || x.d > k.d + 1) guai.push("tasto della scheda di lato"); }
    for (const e of c.querySelectorAll(".j2-t,.j2-v,h1")) { const x = r(e); if (x.s < k.s - 1 || x.d > k.d + 1) guai.push("testo della scheda fuori: " + e.textContent.slice(0, 30)); }
    const su = r(c.querySelector(".j2-c-testa")).b, giu = c.querySelector(".j2-tasti") ? r(c.querySelector(".j2-tasti")).a : k.b; if (!scorre && giu - su < 48) guai.push("contenuto della scheda schiacciato " + (giu - su)); }
  if (innerHeight > 560 && !st.basso) { const q1 = sf.h / innerHeight, vuole = st.carta ? .22 : .40; if (Math.abs(q1 - vuole) > .035) guai.push("sfera al " + Math.round(q1 * 100) + "%"); }
  if (!["riposo", "collego", "ascolta", "pensa", "parla", "errore"].includes(R.dataset.stato) || R.dataset.stato !== st.stato) guai.push("stato non mostrato");
  return guai;
}
"""
LUNGO = "Sostituzione completa della frizione e del volano bimassa con revisione generale " * 4
LISTA = {"tipo": "lista", "titolo": "Golf in vendita", "righe": [{"testo": f"Volkswagen Golf {n}.0 TDI Highline", "sotto": "2019 · 84.000 km · diesel", "valore": f"{12 + n}.900 €", "link": "/studio?auto=%d" % n} for n in range(1, 13)], "tasti": [{"testo": "Mostra solo le ferme", "nome": "cerca_auto", "argomenti": {"ferme": True}}]}
CONFERMA = {"ok": True, "dillo": "Lo mando a Marco?", "carta": {"tipo": "messaggio", "titolo": "Messaggio per Marco Villa", "righe": [{"testo": "Ciao Marco, la tua Golf è pronta: puoi passare da oggi alle 15."}]}, "conferma": {"id": "77", "cosa": "Messaggio a Marco Villa"}}
RISPOSTE = {"cerca_auto": {"ok": True, "dillo": "Hai dodici Golf, la più ferma da novanta giorni.", "carta": LISTA, "dati": {"n": 12}}, "scrivi_messaggio": CONFERMA,
            "conferma": {"ok": True, "dillo": "Mandato a Marco.", "carta": {"tipo": "messaggio", "titolo": "Mandato", "righe": [{"testo": "A Marco Villa", "sotto": "adesso, su WhatsApp"}]}},
            "numeri": {"ok": True, "dillo": "Questo mese novemila e duecento.", "carta": {"tipo": "numeri", "titolo": "Dicembre", "righe": [{"testo": "Guadagno", "valore": "9.200 €"}, {"testo": "Da incassare", "sotto": "890 € già scaduti", "valore": "1.270 €"}, {"testo": "Auto vendute", "valore": "6"}]}},
            "lungo": {"ok": True, "dillo": LUNGO, "carta": {"tipo": "documento", "titolo": LUNGO, "righe": [{"testo": LUNGO, "sotto": LUNGO, "valore": "1.234.567,89 €"}, {"testo": "x" * 160, "sotto": "", "valore": "y" * 60}] * 6, "tasti": [{"testo": LUNGO[:70], "nome": "a"}, {"testo": "Apri", "nome": "b"}, {"testo": "Manda", "nome": "c"}]}},
            "incarico": {"ok": True, "dillo": "Ci lavoro, ti avviso.", "lavoro": {"id": "L1"}}, "cattivo": {"ok": True, "dillo": "<img src=x onerror=window.__x=1>", "carta": {"tipo": "lista", "titolo": "<b>ciao</b>", "righe": [{"testo": "<script>window.__x=1</script>", "link": "javascript:window.__x=1", "foto": "javascript:1"}]}}}


def eventi(r, fermo=False):
    """Una risposta di Claude come eventi: strumento, carta, una frase per volta, fine."""
    e = [[40, "strumento", {"nome": "cerca", "testo": "Guardo lo stock"}]] if r.get("carta") else []
    e += [[80, "carta", {k: r[k] for k in ("carta", "conferma", "lavoro") if r.get(k)}]] if r.get("carta") else []
    frasi = [x + "." if not x.endswith((".", "?", "!")) else x for x in __import__("re").split(r"(?<=[.?!])\s+", r.get("dillo") or "") if x]
    return e + [[60, "testo", {"frase": f, "n": n}] for n, f in enumerate(frasi)] + ([] if fermo else [[60, "fine", r]])


class Pagina:
    def __init__(self, browser, schermo="15pro", fermo=True, sessione=None, risposte=None, scritto=None, senza_gl=False, senza_sfera=False, orologio=False, modo="trascrizione"):
        self.modo, self.frasi, self.voce = modo, {}, b"ID3" + b"0" * 500
        w, h, tel = SCHERMI[schermo]
        self.c = browser.new_context(viewport={"width": w, "height": h}, is_mobile=bool(tel), has_touch=bool(tel), locale="it-IT", reduced_motion="reduce" if fermo else "no-preference")
        self.c.set_default_timeout(20000)
        self.p, self.req, self.err = self.c.new_page(), [], []
        self.sessione, self.risposte, self.scritto = sessione or {"ok": True, "segreto": "ek_1", "modello": "gpt-realtime", "tipo": modo, "scade": 1, "saluto": ""}, {**RISPOSTE, **(risposte or {})}, scritto or RISPOSTE["cerca_auto"]
        self.lavori = [{"lavori": [{"id": "L1", "stato": "in_corso"}]}, {"lavori": [{"id": "L1", "stato": "fatto", "dillo": "Il preventivo è pronto.", "carta": {"tipo": "documento", "titolo": "Preventivo Rossi", "righe": [{"testo": "Preventivo.pdf", "link": "/x.pdf"}]}}]}]
        self.p.on("pageerror", lambda e: self.err.append(str(e)))
        if orologio:
            self.p.clock.install()
        self.c.add_init_script(FINTO)
        if senza_gl:
            self.c.add_init_script("{const g = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function (t, ...a) { return /webgl/.test(t) ? null : g.call(this, t, ...a); }}")
        self.senza_sfera = senza_sfera
        self.c.route("**/*", self.rotta)
        self.p.goto(BASE + "/studio/jarvis", timeout=60000)
        self.p.evaluate("u => { F.unico = u; }", modo == "unico")
        self.p.wait_for_function("window.Jarvis2 && document.getElementById('j2-nome').textContent === 'Autosalone Prova'")

    def rotta(self, r):
        u, corpo = urlparse(r.request.url), r.request.post_data
        if u.netloc == "api.openai.com":
            return r.fulfill(status=200, body="v=0", headers={"access-control-allow-origin": "*", "access-control-allow-headers": "*"})
        if u.path == "/studio/jarvis":
            return r.fulfill(content_type=TIPI[".html"], body=(SITO / "jarvis2.html").read_text())
        if u.path.startswith("/static/scovo/"):
            f = SITO / u.path[14:]
            if self.senza_sfera and "sfera" in f.name or not f.exists():
                return r.fulfill(status=404, body="")
            return r.fulfill(content_type=TIPI.get(f.suffix, "application/octet-stream"), body=f.read_bytes())
        if u.path == "/api/studio/info":
            return r.fulfill(json={"salone": "Autosalone Prova"})
        nome = u.path.replace("/api/studio/j2/", "")
        try:
            d = json.loads(corpo or "{}")
        except ValueError:
            d = {}
        if u.path.startswith("/api/studio/j2/"):
            self.req.append((nome, d))
        x = {"sessione": lambda: self.sessione, "azione": lambda: self.risposte.get(d.get("nome"), {"ok": True, "dillo": "Fatto."}), "scrivi": lambda: self.scritto,
             "lavori": lambda: self.lavori.pop(0) if len(self.lavori) > 1 else self.lavori[0], "tempo": lambda: {"ok": True}}.get(nome)
        if nome == "voce":
            return r.fulfill(status=503, json={"error": "x"}) if self.voce is None else r.fulfill(content_type="audio/mpeg", body=self.voce)
        x = x and x()
        if nome == "scrivi":
            x = self.frasi.get(d.get("testo"), x)
            x = x.pop(0) if isinstance(x, list) and x and isinstance(x[0], (dict, tuple)) else x
            if isinstance(x, (dict, tuple)) and "event-stream" in r.request.headers.get("accept", ""):
                return r.fulfill(json=eventi(x) if isinstance(x, dict) else list(x), headers={"x-eventi": "1"})
        if isinstance(x, int):
            return r.fulfill(status=x, json={"error": "Troppe richieste oggi."})
        return r.fulfill(json=x) if x is not None else r.fulfill(status=404, body="")

    def js(self, x, a=None):
        return self.p.evaluate(x, a)

    def stato(self, s, ms=15000):
        try:
            self.p.wait_for_function("s => Jarvis2.S.stato === s && !Jarvis2.S.luiParla", arg=s, timeout=ms)
        except pw.TimeoutError:
            raise AssertionError(f"aspettavo {s}, è {self.js('Jarvis2.S.stato')}: {self.passaggi()}") from None

    def fino(self, cond, cosa):
        try:
            self.p.wait_for_function(cond, timeout=15000)
        except pw.TimeoutError:
            raise AssertionError(f"{cosa}: {self.passaggi()}") from None

    def passaggi(self):
        return [x["a"] + ("" if not x["perche"] else f" ({x['perche']})") for x in self.js("Jarvis2.storia")]

    def parla(self):
        self.p.click("#j2-mic")
        self.stato("ascolta")

    def dice(self, _detto, **o):
        self.js("([t, o]) => F.dice(t, o)", [_detto, o])

    def chiama(self, nome, detto=None, **arg):
        """una frase detta che porta al risultato RISPOSTE[nome], con la voce di adesso o con quella tutto-in-uno"""
        detto = detto or "fammi " + nome
        self.frasi[detto] = self.risposte[nome]
        self.dice(detto, chiama=[[nome, arg]])

    def frase(self):
        return self.js("document.getElementById('j2-frase').textContent")

    def titolo(self):
        return self.js("(document.querySelector('#j2-carta h1') || {}).textContent || ''")

    def fatte(self, nome):
        return [d for n, d in self.req if n == nome]

    def sana(self, dove=""):
        self.p.wait_for_timeout(120)
        guai = self.js(CONTROLLO)
        assert not guai, f"{dove}: {guai}"

    def foto(self, nome):
        if FOTO:
            self.p.screenshot(path=f"{FOTO}/{nome}.png")

    def chiudi(self):
        """alla fine di ogni prova: nessun errore JavaScript, mai due risposte insieme, nessun passaggio di stato rifiutato"""
        try:
            fine = self.js("[F.doppie, Jarvis2.rifiutati, !!window.__x]")
        finally:
            self.c.close()
        assert not self.err, self.err
        assert fine == [0, [], False], fine


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        try:
            b = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"], timeout=120000)
        except pw.Error as e:
            pytest.skip("Chromium per playwright non installato: " + str(e)[:80])
        yield b
        b.close()


@pytest.fixture
def apri(browser):
    aperte = []

    def _apri(*a, **k):
        x = Pagina(browser, *a, **k)
        aperte.append(x)
        return x
    yield _apri
    for x in aperte:
        x.chiudi()


# ---------- tutto si vede, su ogni schermo, in ogni stato ----------
@pytest.mark.parametrize("schermo", list(SCHERMI))
def test_ogni_stato_su_ogni_schermo(apri, schermo):
    p = apri(schermo)
    f = lambda n: (p.sana(f"{schermo} {n}"), p.foto(f"{schermo}_{n}"))
    f("1riposo")
    p.js("F.attesa.sessione = 700; F.durata = 100000")
    p.p.click("#j2-mic"), p.stato("collego"), f("2collego"), p.stato("ascolta"), f("3ascolta")
    p.js("F.inizia()"), f("4ti_sento")
    p.js("F.attesa.scrivi = 900"), p.js("F.finisce('mostrami tutte le Golf che abbiamo in vendita')")
    p.stato("pensa"), f("5pensa")
    p.stato("parla"), f("6parla_lista")
    p.js("F.attesa = {}"), p.p.click("#j2-mic"), p.stato("ascolta")
    p.chiama("scrivi_messaggio", "scrivi a Marco che la Golf è pronta"), p.stato("parla"), f("7conferma")
    p.js("Jarvis2.S.tocco = -1e9"), p.p.click("#j2-sfera"), p.stato("ascolta")
    p.chiama("lungo", LUNGO), p.stato("parla"), f("8lunghissimo")
    p.js("F.canale.onclose()"), p.stato("riposo"), f("9caduta")
    p.js("Jarvis2.S.tocco = -1e9; F.nega = 'NotAllowedError'"), p.p.click("#j2-mic"), p.stato("errore"), f("errore_con_scheda")
    p.p.click(".j2-c-x"), f("errore")
    p.p.click("#j2-scrivi"), f("scrivi")


@pytest.mark.parametrize("schermo,alta", [("se", 330), ("15pro", 420), ("android_piccolo", 300)])
def test_tastiera_aperta(apri, schermo, alta):
    """La tastiera copre: resta visibile tutto (sfera, frase, campo) nella parte che si vede."""
    p = apri(schermo)
    w = SCHERMI[schermo][0]
    p.p.click("#j2-scrivi")
    assert p.js("document.activeElement.id") == "j2-testo"
    p.p.set_viewport_size({"width": w, "height": alta}), p.p.wait_for_timeout(200), p.sana("tastiera"), p.foto(f"tastiera_{schermo}")
    p.p.fill("#j2-testo", "mostrami le Golf"), p.p.press("#j2-testo", "Enter")
    p.stato("riposo"), p.sana("tastiera con la scheda")
    p.p.set_viewport_size({"width": w, "height": SCHERMI[schermo][1]}), p.p.wait_for_timeout(200), p.sana("tastiera chiusa")
    assert p.titolo() == "Golf in vendita"


def test_tastiera_iphone_che_copre_senza_accorciare(apri):
    """iPhone: innerHeight non cambia, lo dice solo visualViewport. La schermata sta nella parte scoperta."""
    p = apri("15pro")
    p.p.click("#j2-scrivi")
    p.js("""() => { const v = {height: 430, offsetTop: 60, scale: 1}; for (const k in v) Object.defineProperty(visualViewport, k, {configurable: true, get: () => v[k]}); visualViewport.dispatchEvent(new Event("resize")); }""")
    r = p.js("(() => { const x = document.getElementById('j2').getBoundingClientRect(), i = document.getElementById('j2-testo').getBoundingClientRect(); return [x.top, x.height, i.bottom]; })()")
    assert r[0] == 60 and r[1] == 430 and r[2] <= 490, r


def test_senza_webgl_c_e_il_viso(apri):
    p = apri(senza_gl=True)
    assert p.js("StudioSfera.dentro().webgl") is False
    p.sana("senza WebGL"), p.foto("senza_webgl")


def test_senza_il_file_della_sfera_resta_il_viso_della_pagina(apri):
    p = apri(senza_sfera=True)
    assert p.js("document.getElementById('j2-viso').getBoundingClientRect().width") > 150
    p.parla(), p.chiama("cerca_auto"), p.stato("parla")
    assert p.titolo() == "Golf in vendita"


# ---------- il giro a voce ----------
def test_unico_giro_completo_scheda_prima_della_voce(apri):
    p = apri(modo="unico", fermo=False)
    assert not p.js("F.mic.length"), "microfono aperto prima del tocco"
    p.parla()
    v = p.js("F.mic[0].audio")
    assert v == {"echoCancellation": True, "noiseSuppression": True, "autoGainControl": True}
    p.js("() => { window.VISTA = null; const v = Jarvis2.V, w = setInterval(() => { if (Jarvis2.S.carta && VISTA === null) { VISTA = Jarvis2.S.stato; clearInterval(w); } }, 1); }")
    p.js("F.durata = 900"), p.chiama("cerca_auto", "mostrami le Golf", testo="golf"), p.stato("parla")
    assert p.js("VISTA") == "pensa", "la scheda deve comparire prima che parli"
    assert p.titolo() == "Golf in vendita" and p.frase() == RISPOSTE["cerca_auto"]["dillo"]
    assert p.js("Jarvis2.V.traccia.enabled") is False, "mentre parla sente se stesso"
    p.stato("ascolta"), p.fino("Jarvis2.V.traccia.enabled", "il microfono non si riapre")
    a = p.fatte("azione")
    assert len(a) == 1 and a[0]["nome"] == "cerca_auto" and a[0]["argomenti"] == {"testo": "golf"} and a[0]["detto"] == "mostrami le Golf" and a[0]["giro"]
    s = p.js("F.spediti")
    out = [x for x in s if x["type"] == "conversation.item.create"]
    assert len(out) == 1 and json.loads(out[0]["item"]["output"])["dati"] == {"n": 12} and out[0]["item"]["call_id"] == a[0]["giro"]
    c = [x for x in s if x["type"] == "response.create"]
    assert len(c) == 1 and c[0]["response"]["tool_choice"] == "none" and RISPOSTE["cerca_auto"]["dillo"] in c[0]["response"]["instructions"]
    assert p.passaggi()[:2] == ["collego (tocco)", "collego (microfono)"] and p.js("Jarvis2.storia.map(x => x.a).slice(2).join()") == "ascolta,ascolta,pensa,parla,ascolta"
    p.fino("F.luci === 1", "lo schermo può spegnersi")


def test_unico_tempi_mandati_senza_testo(apri):
    p = apri(modo="unico")
    p.parla(), p.chiama("cerca_auto", "mostrami le Golf segrete"), p.stato("parla"), p.stato("ascolta"), p.p.wait_for_timeout(200)
    t = p.fatte("tempo")
    assert len(t) == 1 and set(t[0]) == {"fine_frase_ms", "primo_suono_ms", "parla_ms", "strumento", "interrotto"}
    assert t[0]["strumento"] == "cerca_auto" and 0 <= t[0]["primo_suono_ms"] - t[0]["fine_frase_ms"] < 15000 and t[0]["parla_ms"] > 0 and t[0]["interrotto"] is False


def test_unico_il_modello_risponde_da_solo_senza_strumenti(apri):
    p = apri(modo="unico")
    p.parla(), p.dice("ciao Jarvis", testo="Ciao, dimmi."), p.stato("parla")
    assert p.frase() == "Ciao, dimmi."
    p.stato("ascolta")
    assert not p.fatte("azione") and not [x for x in p.js("F.spediti") if x["type"] == "response.create"]


def test_unico_due_strumenti_insieme_una_frase_sola(apri):
    p = apri(modo="unico")
    p.parla(), p.dice("golf e conti", chiama=[["cerca_auto", {}], ["numeri", {}]]), p.stato("parla")
    assert len([x for x in p.js("F.spediti") if x["type"] == "response.create"]) == 1 and len(p.fatte("azione")) == 2
    p.stato("ascolta")


MODI = pytest.mark.parametrize("modo", ["trascrizione", "unico"])


@MODI
@pytest.mark.parametrize("come", ["#j2-mic", "#j2-sfera"])
def test_il_tocco_interrompe_subito(apri, come, modo):
    p = apri(modo=modo)
    p.parla(), p.js("F.durata = 60000"), p.chiama("cerca_auto"), p.stato("parla")
    assert p.js("Jarvis2.V.traccia.enabled") is False, "mentre parla sente se stesso"
    p.js("Jarvis2.S.tocco = -1e9")
    zitto = "F.fonte === null" if modo == "trascrizione" else "document.getElementById('j2-audio').muted"
    assert p.js("s => { document.querySelector(s).click(); return [Jarvis2.S.stato, Jarvis2.V.traccia.enabled, " + zitto + "]; }", come) == ["ascolta", True, True]
    p.p.wait_for_timeout(200)
    assert p.js("Jarvis2.S.stato") == "ascolta" and p.fatte("tempo")[-1]["interrotto"] is True
    p.js("F.durata = 200"), p.chiama("numeri"), p.stato("parla")
    assert p.js("document.getElementById('j2-audio').muted") is False, "dopo l'interruzione resta muto"


@MODI
def test_la_voce_forte_interrompe_quella_debole_e_i_colpi_no(apri, modo):
    p = apri(modo=modo)
    p.parla(), p.js("F.durata = 60000; F.liv = .03"), p.chiama("cerca_auto"), p.stato("parla"), p.p.wait_for_timeout(1200)
    assert p.js("Jarvis2.S.stato") == "parla", "si ferma con la sua stessa eco"
    # un colpo di 200 ms, misurato a mano (la macchina di prova può essere lenta), poi 400 ms di voce vera
    p.js("() => { for (let i = 0; i < 4; i++) Jarvis2.sente(.3, 50); }")
    assert p.js("Jarvis2.S.stato") == "parla", "basta un colpo a fermarlo"
    p.js("F.liv = .35"), p.stato("ascolta")
    assert "interrotto: voce" in p.passaggi()[-1] and p.js("Jarvis2.V.traccia.enabled") is True


# ---------- Claude in streaming: la scheda subito, poi le frasi una per volta ----------
DUE = {"ok": True, "dillo": "Hai dodici Golf. La più ferma è lì da novanta giorni.", "carta": LISTA, "dati": {"totale": 12}}


def test_giro_in_streaming_scheda_subito_e_frasi_lette_in_fila(apri):
    p = apri(fermo=False)
    assert not p.js("F.mic.length"), "microfono aperto prima del tocco"
    p.parla()
    assert p.js("F.mic[0].audio") == {"echoCancellation": True, "noiseSuppression": True, "autoGainControl": True}
    p.frasi["mostrami le Golf"] = DUE
    p.js("() => { F.durata = 700; F.vista = null; F.lette = []; const w = () => { if (Jarvis2.S.carta && !F.vista) F.vista = Jarvis2.S.stato; const f = Jarvis2.S.stato + ':' + Jarvis2.S.frase; if (F.lette.at(-1) !== f) F.lette.push(f); requestAnimationFrame(w); }; w(); }")
    p.dice("mostrami le Golf"), p.stato("parla")
    assert p.js("F.vista") == "pensa" and p.titolo() == "Golf in vendita", "la scheda deve comparire prima che parli"
    p.p.wait_for_timeout(250)
    assert [x["testo"] for x in p.fatte("voce")] == ["Hai dodici Golf.", "La più ferma è lì da novanta giorni."], "la seconda frase si scarica mentre legge la prima; niente si rilegge"
    p.stato("ascolta"), p.fino("Jarvis2.V.traccia.enabled", "il microfono non si riapre")
    lette = p.js("F.lette")
    assert "pensa:Guardo lo stock" in lette and [x for x in lette if x.startswith("parla:")] == ["parla:Hai dodici Golf.", "parla:La più ferma è lì da novanta giorni."]
    assert p.js("F.tagli.length === 2 && F.tagli.every(([da, dura]) => da > .06 && dura < .45)"), "restano i silenzi dei file"
    a = p.fatte("scrivi")
    assert len(a) == 1 and a[0]["testo"] == "mostrami le Golf" and a[0]["giro"] and not p.fatte("azione") and not p.js("F.spediti.length")
    t = p.fatte("tempo")
    assert len(t) == 1 and set(t[0]) == {"fine_frase_ms", "primo_suono_ms", "parla_ms", "strumento", "interrotto"} and t[0]["strumento"] == "cerca" and 0 <= t[0]["primo_suono_ms"] - t[0]["fine_frase_ms"] < 15000


def test_il_dato_grande_si_aggiorna_con_i_numeri_di_fine(apri):
    p = apri(scritto={**DUE, "dati": {"totale": 47}})
    p.js("Jarvis2.invia('golf')"), p.stato("riposo")
    assert p.js("document.querySelector('.j2-g strong').textContent") == "47" and not p.fatte("voce"), "chi scrive legge, non sente"


def test_interrompere_ferma_audio_e_richiesta(apri):
    p = apri()
    p.frasi["golf"] = (*eventi(DUE, fermo=True), [60000, "fine", DUE])
    p.parla(), p.js("F.durata = 60000"), p.dice("golf"), p.stato("parla"), p.js("Jarvis2.S.tocco = -1e9"), p.p.click("#j2-mic"), p.stato("ascolta")
    assert p.js("[F.fonte, F.chiuse, Jarvis2.S.scritto, Jarvis2.B.attesa]") == [None, 1, "", 0]
    p.js("F.durata = 200"), p.chiama("numeri", "i conti"), p.stato("parla")
    assert p.titolo() == "Dicembre"


def test_mentre_continua_a_lavorare_dopo_una_frase_torna_a_pensare(apri):
    p = apri()
    p.frasi["golf"] = ([20, "testo", {"frase": "Trovata.", "n": 0}], [900, "strumento", {"nome": "b", "testo": "Preparo il file"}], [300, "testo", {"frase": "Fatto.", "n": 1}], [20, "fine", {"ok": True, "dillo": "Trovata. Fatto."}])
    p.parla(), p.dice("golf"), p.stato("parla"), p.stato("pensa"), p.stato("parla"), p.stato("ascolta")
    assert [x["testo"] for x in p.fatte("voce")] == ["Trovata.", "Fatto."]


def test_frase_nuova_ferma_quella_vecchia(apri):
    p = apri()
    p.frasi["le Golf"] = ([1500, "carta", {"carta": LISTA}], [10, "testo", {"frase": "Vecchia.", "n": 0}], [10, "fine", DUE])
    p.frasi["le Golf anzi i conti"] = RISPOSTE["numeri"]      # ha ripreso subito: il server riceve la frase intera
    p.parla(), p.dice("le Golf"), p.p.wait_for_timeout(300), p.chiama("numeri", "anzi i conti"), p.stato("parla"), p.stato("ascolta"), p.p.wait_for_timeout(1500)
    assert p.titolo() == "Dicembre" and [x["testo"] for x in p.fatte("voce")] == [RISPOSTE["numeri"]["dillo"]] and p.js("F.chiuse") == 1


def test_un_colpo_di_tosse_non_butta_via_la_risposta(apri):
    p = apri()
    p.frasi["le Golf"] = ([500, "carta", {"carta": LISTA}], [10, "testo", {"frase": "Eccole.", "n": 0}], [10, "fine", {**DUE, "dillo": "Eccole."}])
    p.parla(), p.dice("le Golf"), p.p.wait_for_timeout(150), p.js("F.inizia()"), p.p.wait_for_timeout(900)
    assert p.js("[Jarvis2.S.luiParla, F.tagli.length]") == [True, 0], "parla sopra di lui"
    p.js("F.finisce('...')"), p.stato("parla")
    assert p.frase() == "Eccole." and p.js("F.chiuse") == 0
    p.stato("ascolta")


def test_una_pausa_in_mezzo_e_una_frase_sola(apri):
    p = apri()
    p.parla(), p.js("() => { F.inizia(); const a = F.item; F.ev({type: 'input_audio_buffer.speech_stopped', item_id: a}); F.inizia(); F.ev({type: 'conversation.item.input_audio_transcription.completed', item_id: a, transcript: 'mostrami le Golf'}); F.finisce('sotto i diecimila'); }"), p.stato("parla")
    assert [x["testo"] for x in p.fatte("scrivi")] == ["mostrami le Golf sotto i diecimila"]


def test_connessione_caduta_a_meta_stesso_giro_e_niente_si_rilegge(apri):
    p = apri()
    p.frasi["golf"] = [(*eventi(DUE, fermo=True), [10, None, None]), ([10, "fine", {**DUE, "ripetuta": True}],)]
    p.parla(), p.dice("golf"), p.stato("parla"), p.stato("ascolta"), p.p.wait_for_timeout(200)
    a = p.fatte("scrivi")
    assert len(a) == 2 and a[0] == a[1] and len(p.fatte("voce")) == 2
    p.frasi["due"] = [([10, None, None],), ([10, None, None],)]
    p.dice("due"), p.fino("/server/.test(Jarvis2.S.frase) && Jarvis2.S.stato === 'ascolta'", "non lo dice"), p.sana("rete caduta due volte")


@pytest.mark.parametrize("voce", [None, b"x"])
def test_voce_che_non_arriva_la_frase_resta_scritta(apri, voce):
    p = apri()
    p.voce = voce
    p.parla(), p.chiama("cerca_auto"), p.fino("Jarvis2.S.carta && Jarvis2.S.stato === 'ascolta' && !Jarvis2.S.scritto", "resta appeso"), p.sana("senza voce")
    assert p.frase() == RISPOSTE["cerca_auto"]["dillo"]
    p.voce = b"ID3" + b"0" * 500
    p.chiama("numeri"), p.stato("parla")


def test_si_detto_a_voce_passa_da_claude(apri):
    p = apri()
    p.parla(), p.chiama("scrivi_messaggio", "scrivi a Marco"), p.stato("parla"), p.stato("ascolta")
    assert p.js("[...document.querySelectorAll('.j2-tasti button')].map(b => b.textContent).join()") == "Sì,No"
    p.chiama("conferma", "sì mandalo"), p.stato("parla")
    assert not p.fatte("azione") and p.fatte("scrivi")[-1]["testo"] == "sì mandalo" and p.titolo() == "Mandato" and p.js("Jarvis2.S.conferma") is None


def test_rumore_non_e_una_frase_e_trascrizione_mancata_lo_dice(apri):
    p = apri()
    p.parla(), p.dice("Sottotitoli creati dalla comunità Amara.org"), p.stato("ascolta"), p.p.wait_for_timeout(200)
    assert not p.fatte("scrivi")
    p.js("() => { F.inizia(); F.ev({type: 'input_audio_buffer.speech_stopped', item_id: F.item}); F.ev({type: 'conversation.item.input_audio_transcription.failed', item_id: F.item, error: {}}); }"), p.stato("ascolta")
    assert "ripeti" in p.frase()


def test_unico_frase_nuova_annulla_quella_vecchia(apri):
    p = apri(modo="unico")
    p.parla(), p.js("F.attesa.azione = 700"), p.chiama("cerca_auto", "mostrami le Golf"), p.stato("pensa"), p.p.wait_for_timeout(150)
    p.js("F.attesa = {}"), p.chiama("numeri", "anzi dimmi i conti"), p.stato("parla")
    assert p.titolo() == "Dicembre"
    p.stato("ascolta"), p.p.wait_for_timeout(900)
    assert p.titolo() == "Dicembre", "la risposta vecchia ha preso il posto di quella nuova"
    dette = [x["response"]["instructions"] for x in p.js("F.spediti") if x["type"] == "response.create"]
    assert len(dette) == 1 and "novemila" in dette[0]
    assert len([x for x in p.js("F.spediti") if x["type"] == "conversation.item.create"]) == 2, "il modello deve sapere com'è finita anche quella vecchia"


def test_unico_frase_nuova_mentre_la_risposta_e_gia_chiesta(apri):
    p = apri(modo="unico")
    p.parla(), p.js("F.sordo = true"), p.chiama("cerca_auto"), p.fino("Jarvis2.V.risp === 'chiesta'", "non chiede di parlare")
    p.js("F.sordo = false"), p.js("F.inizia()")
    p.js("() => { F.ev({type: 'response.created', response: {id: 'tardi'}}); F.ev({type: 'output_audio_buffer.started', response_id: 'tardi'}); }")
    assert p.js("Jarvis2.S.stato") == "ascolta", "dice la risposta vecchia sopra la frase nuova"
    p.js("F.finisce('i conti', {chiama: [['numeri', {}]]})"), p.stato("parla")
    assert p.frase() == RISPOSTE["numeri"]["dillo"]


def test_unico_rumore_trascritto_non_fa_parlare(apri):
    p = apri(modo="unico")
    p.parla(), p.dice("Sottotitoli creati dalla comunità Amara.org", testo="Non ho capito", dopo=300), p.stato("ascolta"), p.p.wait_for_timeout(500)
    assert "parla" not in p.js("Jarvis2.storia.map(x => x.a)")
    p.chiama("numeri", "i conti"), p.stato("parla")


# ---------- conferme ----------
def test_unico_si_a_voce_aspetta_la_trascrizione(apri):
    p = apri(modo="unico")
    p.parla(), p.chiama("scrivi_messaggio", "scrivi a Marco"), p.stato("parla"), p.stato("ascolta")
    assert p.js("[...document.querySelectorAll('.j2-tasti button')].map(b => b.textContent).join()") == "Sì,No" and not p.js("!!document.querySelector('.j2-c-x')")
    p.dice("sì mandalo", chiama=[["conferma", {"id": "77", "si": True}]], trascrizione=400), p.stato("parla")
    assert p.fatte("azione")[-1]["detto"] == "sì mandalo" and p.titolo() == "Mandato" and p.js("Jarvis2.S.conferma") is None


@pytest.mark.parametrize("tasto,si", [("Sì", True), ("No", False)])
def test_si_e_no_toccati_due_volte_partono_una_volta(apri, tasto, si):
    p = apri(scritto=CONFERMA)
    p.p.click("#j2-scrivi"), p.p.fill("#j2-testo", "scrivi a Marco"), p.p.press("#j2-testo", "Enter"), p.stato("riposo")
    p.js("F.attesa.azione = 300"), p.js("t => { const b = [...document.querySelectorAll('.j2-tasti button')].find(x => x.textContent === t); b.click(); b.click(); }", tasto)
    p.stato("pensa"), p.sana("conferma in corso"), p.stato("riposo")
    a = p.fatte("azione")
    assert len(a) == 1 and a[0]["nome"] == "conferma" and a[0]["argomenti"] == {"id": "77", "si": si} and a[0]["detto"] == tasto.lower()
    assert p.titolo() == "Mandato"


def test_rete_caduta_sul_si_la_scheda_resta_e_si_riprova(apri):
    p = apri(scritto=CONFERMA)
    p.js("Jarvis2.invia('scrivi a Marco')"), p.stato("riposo"), p.js("F.giu = 'azione'")
    p.p.click(".j2-tasti .si"), p.stato("errore"), p.sana("sì non riuscito")
    assert p.titolo() == "Messaggio per Marco Villa"
    p.js("F.giu = null"), p.p.click(".j2-tasti .si"), p.stato("riposo")
    assert p.titolo() == "Mandato" and len(p.fatte("azione")) == 1


# ---------- quando qualcosa va storto ----------
def test_doppio_tocco_veloce_una_conversazione_sola(apri):
    p = apri()
    p.js("() => { const b = document.getElementById('j2-mic'); b.click(); b.click(); document.getElementById('j2-sfera').click(); }"), p.stato("ascolta")
    assert p.js("[F.mic.length, F.pc.length]") == [1, 1] and len(p.fatte("sessione")) == 1


def test_annullato_mentre_si_collega_il_microfono_si_spegne(apri):
    p = apri()
    p.js("F.attesa.sessione = 600"), p.p.click("#j2-mic"), p.p.wait_for_timeout(100), p.js("Jarvis2.S.tocco = -1e9"), p.p.click("#j2-mic"), p.stato("riposo"), p.p.wait_for_timeout(900)
    assert p.js("[Jarvis2.S.stato, F.pc.length, F.tracce.every(t => t.readyState === 'ended')]") == ["riposo", 0, True]


@pytest.mark.parametrize("guasto,stato", [("F.nega = 'NotAllowedError'", "errore"), ("F.giu = 'sessione'", "errore"), ("F.giu = 'realtime/calls'", "errore")])
def test_partenza_non_riuscita(apri, guasto, stato):
    p = apri()
    p.js(guasto), p.p.click("#j2-mic"), p.stato(stato), p.sana(guasto)
    assert len(p.frase()) > 15 and p.js("F.tracce.every(t => t.readyState === 'ended')"), "microfono rimasto acceso"
    p.js("F.nega = ''; F.giu = null; Jarvis2.S.tocco = -1e9"), p.p.click("#j2-mic"), p.stato("ascolta")


def test_senza_chiave_si_scrive(apri):
    p = apri(sessione={"ok": False, "motivo": "La voce non è ancora attiva: scrivimi.", "scritto": True})
    p.p.click("#j2-mic"), p.stato("riposo"), p.sana("solo scritto")
    assert p.js("Jarvis2.S.scrivo") and "scrivimi" in p.frase() and p.js("F.tracce.every(t => t.readyState === 'ended')")
    p.p.fill("#j2-testo", "mostrami le Golf"), p.p.click("#j2-invia"), p.stato("riposo")
    assert p.titolo() == "Golf in vendita" and p.fatte("scrivi")[0]["testo"] == "mostrami le Golf"


def test_connessione_caduta_torna_a_riposo_con_frase_e_tasto(apri):
    p = apri()
    p.parla(), p.js("() => { const c = F.pc[0]; c.connectionState = 'failed'; c.onconnectionstatechange(); }"), p.stato("riposo"), p.sana("caduta")
    assert "caduta" in p.frase() and p.js("F.tracce.every(t => t.readyState === 'ended')")
    p.js("Jarvis2.S.tocco = -1e9"), p.parla()


def test_unico_strumento_senza_rete_scheda_con_riprova(apri):
    p = apri(modo="unico")
    p.parla(), p.js("F.giu = 'azione'"), p.chiama("cerca_auto", marca="VW"), p.stato("parla"), p.sana("errore")
    assert p.titolo() == "Non ci sono riuscito"
    p.stato("ascolta"), p.js("F.giu = null"), p.p.click(".j2-tasti button"), p.fino("Jarvis2.S.carta && Jarvis2.S.carta.titolo === 'Golf in vendita'", "riprova non va")
    assert p.fatte("azione")[-1]["argomenti"] == {"marca": "VW"}


def test_scritto_senza_rete_non_perde_il_testo(apri):
    p = apri()
    p.p.click("#j2-scrivi"), p.js("F.giu = 'scrivi'"), p.p.fill("#j2-testo", "prenota Rossi domani alle nove"), p.p.click("#j2-invia"), p.stato("errore"), p.sana("scritto senza rete")
    assert p.p.input_value("#j2-testo") == "prenota Rossi domani alle nove"
    p.js("F.giu = null"), p.p.click("#j2-invia"), p.stato("riposo")


def test_unico_risposta_della_voce_fallita_non_resta_appesa(apri):
    p = apri(modo="unico")
    p.parla(), p.dice("ciao", stato="failed", dettagli={"error": {"type": "insufficient_quota", "code": "insufficient_quota"}}), p.stato("ascolta")
    assert "credito" in p.frase()


def test_silenzio_e_scadenze(apri):
    """25 secondi zitti: riposo e microfono spento. Nessuna risposta: torna in ascolto e lo dice. Il lavoro lungo si chiede solo finché è aperto."""
    p = apri(orologio=True)
    passa = lambda s: [p.p.clock.run_for(1000) or p.p.wait_for_timeout(15) for _ in range(s)]
    p.p.click("#j2-mic"), passa(2)
    assert p.js("Jarvis2.S.stato") == "ascolta"
    p.dice("mi senti", trascrizione=None)
    assert p.js("Jarvis2.S.stato") == "pensa"
    passa(21)
    assert p.js("Jarvis2.S.stato") == "ascolta" and "ripeti" in p.frase()
    passa(23)
    assert p.js("Jarvis2.S.stato") == "ascolta"
    passa(3)
    assert p.js("Jarvis2.S.stato") == "riposo" and p.js("F.tracce.every(t => t.readyState === 'ended') && F.luci === 0")
    p.scritto = RISPOSTE["incarico"]
    p.js("Jarvis2.invia('prepara il preventivo')"), passa(4)
    assert len(p.fatte("lavori")) == 1 and p.titolo() == ""
    passa(4)
    assert p.titolo() == "Preventivo Rossi" and p.frase() == "Il preventivo è pronto."
    n = len(p.fatte("lavori"))
    passa(15)
    assert n == 2 and len(p.fatte("lavori")) == n, "continua a chiedere senza lavori aperti"


def test_lavoro_finito_non_copre_un_si_da_dare(apri):
    p = apri(scritto=CONFERMA)
    p.js("Jarvis2.invia('scrivi a Marco')"), p.stato("riposo")
    p.js("() => { Jarvis2.S.pronti.push({id: 'L9', stato: 'fatto', dillo: 'Pronto.', carta: {tipo: 'documento', titolo: 'PDF', righe: []}}); Jarvis2.vai('riposo'); }"), p.p.wait_for_timeout(100)
    assert p.titolo() == "Messaggio per Marco Villa"
    p.p.click(".j2-tasti .si"), p.fino("Jarvis2.S.carta && Jarvis2.S.carta.titolo === 'PDF'", "il lavoro finito non compare più")


def test_lavoro_finito_durante_la_conversazione_lo_dice(apri):
    p = apri()
    p.parla(), p.js("() => { Jarvis2.S.pronti.push({id: 'L9', stato: 'fatto', dillo: 'Il PDF è pronto.', carta: {tipo: 'documento', titolo: 'PDF', righe: []}}); Jarvis2.vai('ascolta'); }"), p.stato("parla")
    assert p.titolo() == "PDF" and p.frase() == "Il PDF è pronto."


def _nascondi(p, si):
    p.js("si => { Object.defineProperty(document, 'hidden', {configurable: true, get: () => si}); Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => si ? 'hidden' : 'visible'}); document.dispatchEvent(new Event('visibilitychange')); }", si)


def test_cambio_app_e_ritorno(apri):
    p = apri()
    p.parla(), _nascondi(p, True)
    assert p.js("[Jarvis2.S.stato, F.tracce.every(t => t.readyState === 'ended'), F.pc[0].connectionState]") == ["riposo", True, "closed"], "fuori dalla pagina il microfono resta acceso"
    _nascondi(p, False), p.stato("ascolta")
    assert p.js("F.pc.length") == 2
    _nascondi(p, True), p.js("F.nega = 'NotAllowedError'"), _nascondi(p, False), p.fino("Jarvis2.S.stato === 'riposo' && F.mic.length === 3", "ripresa"), p.sana("ripresa non permessa")
    assert p.frase() == "Tocca per riprendere."


def test_a_riposo_il_ritorno_non_apre_il_microfono(apri):
    p = apri()
    _nascondi(p, True), _nascondi(p, False), p.p.wait_for_timeout(200)
    assert p.js("[Jarvis2.S.stato, F.mic.length]") == ["riposo", 0]


def test_risultato_arrivato_mentre_era_in_un_altra_app(apri):
    p = apri()
    p.parla(), p.js("F.attesa.scrivi = 500"), p.chiama("cerca_auto"), p.stato("pensa"), p.p.wait_for_timeout(100), _nascondi(p, True), p.p.wait_for_timeout(700)
    assert p.titolo() == "Golf in vendita" and p.frase() == RISPOSTE["cerca_auto"]["dillo"]


def test_telefonata_microfono_ammutolito(apri):
    p = apri()
    p.parla(), p.js("Jarvis2.V.traccia.onmute()"), p.sana("telefonata")
    assert "microfono" in p.frase() and p.js("document.getElementById('j2-etichetta').textContent") == "Microfono occupato"
    p.js("Jarvis2.V.traccia.onunmute()")
    assert p.js("document.getElementById('j2-etichetta').textContent") == "Ti ascolto"


def test_scrivere_chiude_la_voce(apri):
    p = apri()
    p.parla(), p.p.click("#j2-scrivi"), p.sana("scrivi")
    assert p.js("[Jarvis2.S.stato, F.tracce.every(t => t.readyState === 'ended')]") == ["riposo", True]
    p.p.click("#j2-voce"), p.stato("ascolta")


def test_scritti_due_vale_l_ultimo(apri):
    p = apri()
    p.js("F.attesa.scrivi = 300"), p.js("() => { Jarvis2.invia('uno'); Jarvis2.invia('due'); }"), p.stato("riposo")
    assert [x["testo"] for x in p.fatte("scrivi")] == ["due"] and p.titolo() == "Golf in vendita"


def test_testi_del_server_mai_eseguiti(apri):
    p = apri(risposte={})
    p.voce = None
    p.parla(), p.chiama("cattivo"), p.fino("Jarvis2.S.carta", "niente scheda"), p.stato("ascolta"), p.sana("html")
    assert p.titolo() == "<b>ciao</b>" and p.js("document.querySelectorAll('#j2-carta a, #j2-carta img, #j2-carta script, #j2-frase img').length") == 0


def test_accesso_scaduto_lo_dice(apri):
    p = apri(sessione=401)
    p.p.click("#j2-mic"), p.stato("errore")
    assert "Accesso scaduto" in p.frase()


def test_passaggi_non_previsti_rifiutati(apri):
    p = apri()
    assert p.js("(() => { const r = [Jarvis2.vai('parla'), Jarvis2.vai('ascolta'), Jarvis2.vai('boh'), Jarvis2.S.stato, Jarvis2.rifiutati.length]; Jarvis2.rifiutati.length = 0; return r; })()") == [False, False, False, "riposo", 3]


# ---------- prova dal vivo del 26/12 (docs/jarvis2.md, punti 1-6) ----------
AGENDA = {"ok": True, "dillo": "Domani due appuntamenti, il primo alle nove.", "schermo": {"tab": "agenda"}, "carta": {"tipo": "agenda", "titolo": "Domani", "righe": [{"testo": "Mario Rossi", "sotto": "Tagliando Panda", "valore": "9:00"}, {"testo": "Anna Bianchi", "sotto": "Prova Golf", "valore": "15:30"}]}}
CLIENTE = {"ok": True, "dillo": "Mario Rossi, ha una Panda.", "vai": "/studio#crm", "carta": {"tipo": "cliente", "titolo": "Mario Rossi", "righe": [{"testo": "Panda 1.2", "sotto": "in officina"}]}}
AUDI = {"ok": True, "dillo": "Ho trovato tre Audi.", "schermo": {"tab": "auto", "auto": {"filtri": {"marche": ["Audi"]}}}, "carta": {"tipo": "auto", "titolo": "Audi", "righe": [{"testo": f"Audi A{n}", "sotto": "2020", "valore": f"{n}0.000 €", "link": f"/#/auto/{n}"} for n in (1, 3, 4)], "tasti": [{"testo": "Solo sotto i 15.000", "nome": "cerca_auto_da_comprare", "argomenti": {"prezzo_max": 15000}}]}}


@pytest.mark.parametrize("schermo", ["15pro", "pc"])
@pytest.mark.parametrize("a_voce", [True, False])
def test_1_2_risultati_nella_scheda_e_la_pagina_non_cambia_mai_da_sola(apri, schermo, a_voce):
    """Auto, agenda e cliente: prima cosa sotto la frase, dentro la scheda, anche se il server prova a mandare altrove."""
    p = apri(schermo, risposte={"a": AUDI, "b": AGENDA, "c": CLIENTE})
    p.js("window.STESSA = 1")
    if a_voce:
        p.parla()
    for nome, r in (("a", AUDI), ("b", AGENDA), ("c", CLIENTE)):
        if a_voce:
            p.chiama(nome), p.stato("parla"), p.sana(nome), p.stato("ascolta")
        else:
            p.scritto = r
            p.p.click("#j2-scrivi") if not p.js("Jarvis2.S.scrivo") else None
            p.p.fill("#j2-testo", "mostrami " + nome), p.p.press("#j2-testo", "Enter"), p.fino(f"Jarvis2.S.stato === 'riposo' && Jarvis2.S.carta && Jarvis2.S.carta.titolo === '{r['carta']['titolo']}'", nome), p.sana(nome)
        assert p.titolo() == r["carta"]["titolo"] and p.frase() == r["dillo"]
        assert all(x["testo"] in p.js("document.getElementById('j2-carta').textContent") for x in r["carta"]["righe"])
        prima = p.js("[...document.querySelectorAll('.j2-g, .j2-riga')].slice(0, 2).every(e => { const x = e.getBoundingClientRect(); return x.top > 0 && x.bottom < innerHeight; })")
        assert prima, "il primo risultato non si vede senza scorrere"
        assert p.js("[location.pathname, window.STESSA]") == ["/studio/jarvis", 1], "la pagina è cambiata da sola"


def test_2_scrivendo_di_seguito_il_campo_resta_e_i_messaggi_vanno_li(apri):
    p = apri()
    p.p.click("#j2-scrivi")
    for t in ("uno", "due", "tre"):
        p.p.fill("#j2-testo", t), p.p.press("#j2-testo", "Enter"), p.stato("riposo")
        assert p.js("Jarvis2.S.scrivo") and p.p.is_visible("#j2-testo") and p.p.input_value("#j2-testo") == ""
    assert [x["testo"] for x in p.fatte("scrivi")] == ["uno", "due", "tre"]


def test_2_i_collegamenti_si_aprono_a_parte_solo_col_tocco(apri):
    p = apri(risposte={"a": AUDI})
    p.parla(), p.chiama("a"), p.stato("parla"), p.stato("ascolta")
    assert len(p.c.pages) == 1
    with p.c.expect_page() as nuova:
        p.p.click(".j2-riga a")
    assert nuova.value.url.endswith("/#/auto/1") and p.titolo() == "Audi" and p.js("location.pathname") == "/studio/jarvis"


def test_3_indietro_chiude_una_cosa_sola_la_piu_in_alto(apri):
    p = apri()
    n0 = p.js("history.length")
    p.js("Jarvis2.invia('golf')"), p.stato("riposo"), p.p.click("#j2-scrivi")
    vede = "[Jarvis2.S.scrivo, !!Jarvis2.S.carta, location.pathname]"
    assert p.js(vede) == [True, True, "/studio/jarvis"]
    p.js("history.back()"), p.fino("!Jarvis2.S.scrivo", "indietro non chiude il campo"), p.sana("dopo il primo indietro")
    assert p.js(vede) == [False, True, "/studio/jarvis"], "ha chiuso più di una cosa"
    p.js("history.back()"), p.fino("!Jarvis2.S.carta", "indietro non chiude la scheda"), p.sana("dopo il secondo indietro")
    assert p.js(vede) == [False, False, "/studio/jarvis"] and p.js("document.querySelectorAll('canvas').length") == 1
    # chiusa con la ✕ non resta un passo a vuoto: il prossimo indietro esce davvero, e la scheda vecchia non torna
    p.js("Jarvis2.invia('golf')"), p.stato("riposo"), p.p.click(".j2-c-x"), p.fino("!history.state", "resta un passo a vuoto")
    assert p.js("history.length") <= n0 + 1
    p.p.go_back(wait_until="commit")
    assert p.p.url == "about:blank", "indietro va a vuoto"
    p.p.go_forward(), p.p.wait_for_function("window.Jarvis2"), p.sana("tornando")
    assert p.titolo() == "" and p.js("Jarvis2.S.stato") == "riposo"


def test_3_indietro_e_nuove_schede_in_fretta(apri):
    """Scheda chiusa e subito un'altra: i passi della cronologia non si accavallano e la scheda nuova non sparisce."""
    p = apri()
    for _ in range(3):
        p.js("Jarvis2.invia('golf')"), p.stato("riposo"), p.js("document.querySelector('.j2-c-x').click()")
    p.js("Jarvis2.invia('golf')"), p.stato("riposo"), p.p.wait_for_timeout(300)
    assert p.titolo() == "Golf in vendita" and p.js("!!history.state") is True
    p.js("history.back()"), p.fino("!Jarvis2.S.carta", "indietro non chiude"), p.p.wait_for_timeout(150)
    assert p.js("[location.pathname, !!history.state]") == ["/studio/jarvis", False]


@pytest.mark.parametrize("schermo", ["se_safari", "15pro", "pc"])
def test_4_testo_leggibile_mai_coperto_e_una_sfera_sola(apri, schermo):
    p = apri(schermo, scritto=CONFERMA)
    p.p.click("#j2-scrivi"), p.js("F.attesa.scrivi = 500"), p.p.fill("#j2-testo", "scrivi a Marco"), p.p.press("#j2-testo", "Enter"), p.stato("pensa"), p.sana("un attimo")
    p.stato("riposo"), p.sana("conferma scritta")
    x = p.js("""() => { const c = document.getElementById("j2-carta"), min = Math.min(...[...document.querySelectorAll("#j2 *")].filter(e => e.offsetWidth && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())).map(e => parseFloat(getComputedStyle(e).fontSize)));
      const u = c.querySelector(".j2-righe"), f = document.querySelector("#j2-frase span").getBoundingClientRect(), sopra = document.elementFromPoint(f.left + f.width / 2, f.top + f.height / 2);
      return {min, sfere: [...document.querySelectorAll("canvas")].filter(e => e.offsetWidth).length, taglio: innerHeight > 600 ? c.scrollHeight - c.clientHeight : 0, vuoto: c.offsetHeight - [...c.children].reduce((a, e) => a + e.offsetHeight, 0), frase: !!sopra.closest("#j2-frase")}; }""")
    assert x["min"] >= 15 and x["sfere"] == 1 and x["taglio"] <= 1 and x["vuoto"] <= 2 and x["frase"], x


def test_5_nessun_blocco_nemmeno_con_un_elenco_enorme(apri):
    p = apri()
    assert p.js("F.osservatori") <= 1, "un osservatore solo, quello dentro la sfera"
    ms = p.js("""() => { const righe = [...Array(400)].map((_, i) => ({testo: "Auto " + i, sotto: "2019 · diesel", valore: i + " €", link: "/a" + i})); Jarvis2.S.carta = {id: "x", tipo: "lista", titolo: "Tante", righe, tasti: [], tutte: true};
      const t = performance.now(); Jarvis2.vai("riposo", {frase: "Quattrocento auto."}); document.body.offsetHeight; return performance.now() - t; }""")
    assert ms < 1500, f"{ms} ms per una scheda"
    ms = p.js("() => { const t = performance.now(); for (let i = 0; i < 100; i++) Jarvis2.vai('riposo', {frase: 'n ' + i}); document.body.offsetHeight; return performance.now() - t; }")
    assert ms < 1500, f"{ms} ms per cento cambi di stato"
    p.sana("elenco enorme"), p.js("() => { Jarvis2.storia.length = 0; }")


def test_6_le_lettere_fuori_dal_campo_non_fanno_niente_e_il_link_apre_il_campo(apri):
    p = apri("pc")
    prima = p.js("document.getElementById('j2').outerHTML")
    p.p.keyboard.type("nuovo appuntamento /?"), p.p.wait_for_timeout(150)
    assert p.js("document.getElementById('j2').outerHTML") == prima and p.js("Jarvis2.storia.length") == 0
    p.p.goto(BASE + "/studio/jarvis#scrivi"), p.p.reload(), p.p.wait_for_function("window.Jarvis2")
    assert p.js("Jarvis2.S.scrivo") and p.p.is_visible("#j2-testo")


def test_6_la_frase_toccata_nel_gestionale_parte_da_sola_una_volta_e_solo_se_e_di_adesso(apri):
    p = apri("15pro_safari")
    metti = lambda fa: p.js("fa => sessionStorage.setItem('j2.testo', JSON.stringify({testo: 'Quali auto sono ferme?', quando: Date.now() - fa}))", fa)
    ricarica = lambda: (p.req.clear(), p.p.reload(), p.p.wait_for_function("window.Jarvis2"), p.p.wait_for_timeout(500))
    mandate = lambda: [x for x in p.req if "Quali auto sono ferme?" in json.dumps(x, ensure_ascii=False)]
    metti(0), ricarica()
    assert len(mandate()) == 1 and p.js("sessionStorage.getItem('j2.testo')") is None
    ricarica()
    assert not mandate(), "ricaricando non riparte"
    metti(31000), ricarica()
    assert not mandate() and p.js("sessionStorage.getItem('j2.testo')") is None, "vecchia: si butta"
    p.js("() => sessionStorage.setItem('j2.testo', 'rotto{')"), ricarica()
    assert not mandate() and not p.err
    avviso = lambda url: (p.req.clear(), p.js("u => navigator.serviceWorker.dispatchEvent(new MessageEvent('message', {data: {studio: 'apri', url: u}}))", url), p.p.wait_for_timeout(300), len(p.fatte("scrivi")))[-1]
    if p.js("!!navigator.serviceWorker"):                  # «Il punto di Jarvis» toccato con la pagina aperta: lo dice qui
        assert avviso("/studio?vai=inbox") == 0 and avviso("/studio?vai=oggi&parla=1") == 1


# ---------- livello da raggiungere (docs/jarvis2.md): un dato enorme, tre righe, un tasto ----------
def _c(tipo, titolo, righe, tasti=(), **dati):
    return {"ok": True, "dillo": "Fatto.", "dati": dati, "carta": {"tipo": tipo, "titolo": titolo, "righe": [dict(zip(("testo", "sotto", "valore", "link"), x)) for x in righe], "tasti": [{"testo": t, "nome": "x", "argomenti": {}} for t in tasti]}}


DIECI = {
    "1_oggi": (_c("agenda", "Oggi", [("Tagliando Panda", "Mario Rossi", "9:00"), ("Consegna Golf", "Anna Bianchi", "15:30"), ("Clienti che aspettano te", "", "2"), ("Auto in vendita", "3 ferme", "9")]), "ora", "9:00"),
    "2_auto_da_comprare": (_c("lista", "Audi A3", [(f"Audi A3 {n}", "2019 · 84.000 km", f"{n}.900 euro", f"/#/auto/{n}") for n in range(10, 16)], totale=12), "numero", "12"),
    "3_appuntamento": (_c("agenda", "In agenda", [("Prova Golf", "Marco Villa", "domani alle 9 e 30")]), "ora", "9:30"),
    "3_tolto": (_c("agenda", "Tolto dall'agenda", [("Prova Golf di Marco Villa",)]), "spunta", "Prova Golf di Marco Villa"),
    "4_ricordami": (_c("lista", "Promemoria", [("Chiama l'assicurazione", "", "oggi alle 16 e 38")]), "ora", "16:38"),
    "5_prezzo": (_c("auto", "Golf 7 GTD", [("Prezzo nuovo", "prima 14.900 euro", "13.900 euro")]), "numero", "13.900 €"),
    "6_in_stock": (_c("auto", "Golf 7 GTD", [("Volkswagen Golf GTD", "2018 · 92.000 km · 47 giorni · margine 1.800 euro", "13.900 euro")], ["Cambia prezzo"]), "numero", "13.900 €"),
    "7_risposta": (_c("messaggio", "A Marco Villa", [("Ciao Marco, la Golf è pronta.", "mandato su WhatsApp")]), "spunta", "Ciao Marco, la Golf è pronta."),
    "8_tienimi_d_occhio": (_c("lista", "Ti avviso io", [("Audi A3", "prezzo max 15.000 · 30 giorni")], ["Cambia", "Togli"]), "spunta", "Audi A3"),
    "9_preventivo": (_c("documento", "Preventivo Golf 7", [("Auto", "", "13.900 euro"), ("Passaggio", "", "450 euro"), ("Totale", "Luca Neri", "14.350 euro"), ("Apri il preventivo", "PDF", "", "/x.pdf")]), "numero", "14.350 €"),
    "10_cosa_hai_fatto": (_c("lista", "Oggi ho fatto", [("Mandato a Marco", "9:12"), ("Prezzo Golf cambiato", "10:40")], totale=2), "numero", "2")}


@pytest.mark.parametrize("schermo", ["15pro_safari", "se_safari", "pc"])
def test_dieci_comandi_scheda_grande(apri, schermo):
    p = apri(schermo, fermo=False)
    for nome, (r, tipo, valore) in DIECI.items():
        p.scritto = r
        p.js("Jarvis2.invia('x')"), p.stato("riposo"), p.fino(f"document.querySelector('.j2-g strong').textContent === {json.dumps(valore)}", nome), p.p.wait_for_timeout(500)
        p.sana(nome), p.foto(f"g_{schermo}_{nome}")
        x = p.js("""() => { const px = e => parseFloat(getComputedStyle(e).fontSize), v = document.querySelector(".j2-g strong"); return {tipo: document.querySelector(".j2-g").dataset.g, n: document.querySelectorAll(".j2-g").length, px: px(v), altri: Math.max(...[...document.querySelectorAll(".j2-carta b, .j2-carta .j2-v, .j2-carta h1, .j2-carta small")].map(px)),
          righe: document.querySelectorAll(".j2-riga:not(:has(.j2-altre))").length, primi: document.querySelectorAll(".j2-tasti .primo").length, tasti: document.querySelectorAll(".j2-tasti button").length}; }""")
        assert x["tipo"] == tipo and x["n"] == 1 and x["righe"] <= 4 and x["primi"] == (1 if x["tasti"] else 0), (nome, x)
        assert x["px"] >= (26 if tipo == "spunta" else 42) and x["px"] > x["altri"] * 1.4, (nome, x)


def test_il_prezzo_scende_da_quello_vecchio_e_le_altre_righe_si_aprono(apri):
    p = apri(fermo=False, scritto=DIECI["5_prezzo"][0])
    p.js("() => { window.VISTI = new Set(); const f = () => { const e = document.querySelector('.j2-g strong'); if (e) VISTI.add(e.textContent); requestAnimationFrame(f); }; f(); Jarvis2.invia('x'); }"), p.fino("window.VISTI.size > 3 && VISTI.has('13.900 €')", "il numero non si muove")
    n = p.js("[...VISTI].map(x => Number(x.replace(/[^0-9]/g, '')))")
    assert n == sorted(n, reverse=True) and n[0] > 13900 and max(n) <= 14900
    p.scritto = DIECI["2_auto_da_comprare"][0]
    p.js("Jarvis2.invia('y')"), p.fino("document.querySelector('.j2-altre')", "manca «Mostra le altre»")
    assert p.js("document.querySelectorAll('.j2-riga a').length") == 3
    p.p.click(".j2-altre"), p.sana("tutte")
    assert p.js("document.querySelectorAll('.j2-riga a').length") == 6


def test_scelte_alla_pari_e_dato_deciso_dal_server(apri):
    p = apri(scritto=_c("auto", "Quale?", [("Golf 7", "", "13.900 euro"), ("Golf 6", "", "7.900 euro")], ["Golf 7", "Golf 6"]))
    p.js("Jarvis2.invia('x')"), p.stato("riposo"), p.sana("scelta")
    assert p.js("[document.querySelectorAll('.j2-g').length, document.querySelectorAll('.primo').length]") == [0, 0]
    r = _c("lista", "Officina", [("Panda",)])
    r["carta"]["grande"] = {"tipo": "ora", "valore": "domani alle 8", "sotto": "consegna"}
    p.scritto = r
    p.js("Jarvis2.invia('y')"), p.fino("document.querySelector('.j2-g strong') && document.querySelector('.j2-g strong').textContent === '8:00'", "il server non decide"), p.sana("dal server")


def test_regole_del_progetto():
    """Niente osservatori, niente eredità del design vecchio, niente !important, un solo punto che cambia lo stato."""
    js, css, html = ((SITO / f"jarvis2.{x}").read_text() for x in ("js", "css", "html"))
    assert "location.href =" not in js and "location.assign" not in js
    assert "MutationObserver" not in js and "!important" not in css and "innerHTML" not in js
    assert js.count("S.stato = ") == 1 and js.count("fetch(") == 2 and [x for x in __import__("re").findall(r"scovo/(\w+\.(?:js|css))\?v=__V__", html)] == ["jarvis2.css", "studio_nuovo_sfera.js", "jarvis2.js"]
