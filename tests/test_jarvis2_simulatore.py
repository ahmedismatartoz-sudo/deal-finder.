"""27/12 Simulatore di Jarvis per i video: chi entra, niente modelli né dati né invii, i tre modi, l'interruzione, la ripresa, esporta e importa,
il file autonomo. Il riconoscimento e il microfono sono finti; suono, sfera e memoria del browser sono veri."""
import importlib.util
import io
import json
import math
import re
import struct
import wave
from pathlib import Path
from urllib.parse import urlparse

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

from dealfinder.ai import client as AI
from dealfinder.web import app as A
from dealfinder.web import jarvis2 as J
from dealfinder.web import jarvis2_simulatore as SIM
from dealfinder.web import studio_api as SA

QUI = Path(__file__).resolve().parent.parent
SITO = QUI / "dealfinder/web/static/scovo"
NOSTRE = {"/studio/jarvis/simulatore", "/studio/jarvis/simulatore/oggi", "/api/studio/j2/simulatore", "/api/studio/j2/voce"}


# ------------------------------------------------------------------ il server
@pytest.fixture
def web(monkeypatch):
    def vietato(*a, **k):
        raise AssertionError("il simulatore non deve toccare database o modelli")
    monkeypatch.setattr(A, "connect", vietato)
    monkeypatch.setattr(AI, "client", vietato)
    chi = {"u": {"id": 1, "role": "admin", "sid": "x"}}
    vero = SA._utente
    monkeypatch.setattr(SA, "_utente", lambda r: chi["u"] or vero(r))
    monkeypatch.delenv("VOCE_LIVE_SALONI", raising=False)
    c = TestClient(Starlette(routes=list(J.ROTTE), exception_handlers={A.HTTPError: A.http_error}))
    c.chi = chi
    return c


def test_accesso_solo_a_chi_ha_jarvis(web, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_TTS_KEY", raising=False)
    assert web.get("/api/studio/j2/simulatore").json() == {"ok": True, "voce": False}
    monkeypatch.setenv("OPENAI_API_KEY", "finta")
    assert web.get("/api/studio/j2/simulatore").json()["voce"] is True
    web.chi["u"] = {"id": 7, "role": "commerciante", "sid": "y"}
    assert web.get("/api/studio/j2/simulatore").status_code == 403
    web.chi["u"] = None
    assert web.get("/api/studio/j2/simulatore").status_code == 401


def test_la_schermata_oggi_ha_solo_dati_finti_e_sta_solo_in_un_riquadro_nostro(web):
    r = web.get("/studio/jarvis/simulatore/oggi")
    primi = re.findall(r'<script src="/static/scovo/([\w.]+)', r.text)
    assert r.status_code == 200 and "noindex" in r.headers["x-robots-tag"]
    assert primi[:2] == ["jarvis2_sim_dati.js", "jarvis2_sim_oggi.js"] and r.text.index("jarvis2_sim_oggi.js") < r.text.index("pacco.js")
    chiuse = TestClient(A.SecurityMiddleware(Starlette(routes=list(J.ROTTE))))
    h = chiuse.get("/studio/jarvis/simulatore/oggi").headers
    assert "frame-ancestors 'self'" in h["content-security-policy"] and h["x-frame-options"] == "SAMEORIGIN"
    altre = chiuse.get("/studio/jarvis/simulatore").headers
    assert "frame-ancestors 'none'" in altre["content-security-policy"] and altre["x-frame-options"] == "DENY"
    copia, vero = (SITO / "jarvis2_sim_dati.js").read_text(encoding="utf-8"), (QUI / "docs/anteprima_nuovo/dati.js").read_text(encoding="utf-8")
    assert copia.split("*/\n", 1)[1] == vero.replace("Marco Villa", "Paolo Villa").replace("Marco", "Davide")      # se cambia di là si ricopia


def test_pagina_noindex_e_uguale_a_quella_vera(web):
    r = web.get("/studio/jarvis/simulatore")
    vera = (SITO / "jarvis2.html").read_text(encoding="utf-8")
    assert r.status_code == 200 and "noindex" in r.headers["x-robots-tag"] and "__V__" not in r.text
    assert re.search(r"<main.*</main>", vera, re.S)[0] in r.text                       # la schermata è la stessa, non una copia
    ordine = re.findall(r'<script src="/static/scovo/([\w.]+)\?v=\w+" defer>', r.text)
    assert ordine == [*SIM.PRIMA, "studio_nuovo_sfera.js", "jarvis2.js", *SIM.DOPO]
    assert "jarvis2_sim" not in vera and {x.path for x in SIM.ROTTE} <= {x.path for x in SA.ROTTE}


def test_nessuna_altra_rotta_nel_codice():
    testo = "".join((SITO / f).read_text(encoding="utf-8") for f in (*SIM.PRIMA, *SIM.DOPO))
    assert set(re.findall(r"/api/[\w/-]+", testo)) == {"/api/studio/j2/simulatore", "/api/studio/j2/voce"} and testo.count("fetch(") == 2
    assert "innerHTML" not in testo and "XMLHttpRequest" not in testo and "WebSocket" not in testo and "sendBeacon" not in testo


# ------------------------------------------------------------------ il browser
pw = pytest.importorskip("playwright.sync_api")
TIPI = {".js": "application/javascript", ".mp3": "audio/mpeg", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png"}
CSP = A.CSP.replace("script-src 'self'", "script-src 'self' 'unsafe-eval'")             # quella vera; eval serve solo a Playwright
FINTO = r"""
window.webkitSpeechRecognition = window.SpeechRecognition = class { start() { window.R = this; window.accesi = (window.accesi || 0) + 1; } abort() { if (window.R === this) window.R = null; } stop() {} };
window.dici = (t, fine = true) => { const v = R.v = R.v || []; if (v.length && !v[v.length - 1].isFinal) v.pop(); v.push(Object.assign([{transcript: t}], {isFinal: fine})); R.onresult({results: v}); };      /* come Chrome: i risultati si accumulano, quello provvisorio si riscrive */
Object.defineProperty(navigator, "mediaDevices", {configurable: true, value: {getUserMedia: async () => { const c = window.micCtx = new AudioContext(), o = c.createOscillator(), g = window.micG = c.createGain(), d = c.createMediaStreamDestination(); g.gain.value = 0; o.frequency.value = 220; o.connect(g); g.connect(d); o.start(); return d.stream; }}});
window.parlo = ms => { const t = micCtx.currentTime + .02; micG.gain.setValueAtTime(.3, t); micG.gain.setValueAtTime(0, t + ms / 1000); };
try { localStorage.setItem("scovo.token", '"demo"'); } catch (e) {}
"""
BATTUTE = [{"frasi": ["Cercami una compatta sotto i quindicimila euro"], "dice": "Ne ho trovate tre. La prima è a Bergamo.", "passaggi": [{"testo": "Cerco in Germania…", "s": 0.4}], "pausa": 0.1,
            "schede": [{"tipo": "lista", "quando": "inizio", "titolo": "Auto", "righe": [{"testo": "Prova", "valore": "12.900 €", "foto": "esempio-blu"}]}, {"tipo": "testo", "quando": "secondo", "s": 1.4, "titolo": "Al secondo", "testo": "x"},
                       {"tipo": "numeri", "quando": "fine", "titolo": "Alla fine", "righe": [{"testo": "Margine", "valore": "2.400 €"}]}]},
           {"frasi": ["Prepara il contratto"], "dice": "È pronto.", "pausa": 0, "schede": [{"tipo": "documento", "titolo": "Contratto", "firma": "Venditore Prova"}]},
           {"frasi": ["Com'è andata oggi?"], "dice": "Bene, due auto vendute. " * 5, "pausa": 0, "schede": []}]


def suono(sec):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"".join(struct.pack("<h", int(9000 * math.sin(i / 8000 * 1130))) for i in range(int(sec * 8000))))
    return b.getvalue()


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


class Pagina:
    def __init__(self, browser, schermo=(1440, 900), stato=200, indirizzo="http://studio.test/studio/jarvis/simulatore?regia=1", **scelte):
        self.c = browser.new_context(viewport={"width": schermo[0], "height": schermo[1]}, is_mobile=schermo[0] < 900, has_touch=schermo[0] < 900, locale="it-IT", accept_downloads=True)
        self.c.set_default_timeout(15000)
        self.c.add_init_script(FINTO)
        self.p, self.err, self.req, self.stato = self.c.new_page(), [], [], stato
        self.p.on("pageerror", lambda e: self.err.append(str(e)))
        self.p.on("request", lambda r: self.req.append(r.url))
        self.c.route("http*://**/*", self.rotta)
        self.p.goto(indirizzo)
        if stato == 200:
            self.p.wait_for_function("window.Simu && Simu.pronto")
            self.js("([b, s]) => { Object.assign(Simu.motore.c, {conto: false, voce: 'muta', partenza: 'ascolta'}, s, {battute: b.map(Simu.memoria.battuta)}); }", [BATTUTE, scelte])

    def rotta(self, r):
        u = urlparse(r.request.url)
        if u.path == "/studio/jarvis/simulatore":
            return r.fulfill(content_type="text/html; charset=utf-8", body=SIM.compone(SITO), headers={"content-security-policy": CSP})
        if u.path.startswith("/static/scovo/"):
            f = SITO / u.path[14:]
            return r.fulfill(content_type=TIPI[f.suffix], body=f.read_bytes())
        if u.path == "/api/studio/j2/simulatore":
            return r.fulfill(status=self.stato, json={"ok": True, "voce": True})
        if u.path == "/api/studio/j2/voce":
            return r.fulfill(content_type="audio/wav", body=suono(1.2 * max(1, sum(r.request.post_data_json["testo"].count(x) for x in ".?!"))))
        return r.fulfill(status=404, body="")

    def js(self, x, a=None):
        return self.p.evaluate(x, a)

    def fino(self, x, ms=15000):
        try:
            self.p.wait_for_function(x, timeout=ms)
        except pw.TimeoutError:
            raise AssertionError(f"mai: {x}; {self.js('[Jarvis2.S.stato, Jarvis2.S.frase, Simu.motore.prossima, Simu.motore.corre]')}") from None

    def gira(self, tasto="● Ripresa"):
        self.p.click(f"text={tasto}")
        self.fino("Simu.motore.viva && !Simu.motore.corre")

    def titolo(self):
        return self.js("(document.querySelector('#j2-carta h1') || {}).textContent || ''")

    def chiude(self):
        fuori = {urlparse(u).path for u in self.req if u.startswith("http") and "/static/" not in u} - NOSTRE
        assert not self.err and not fuori and not self.js("Jarvis2.rifiutati")
        self.c.close()


def test_chi_non_ha_jarvis_vede_solo_il_no(browser):
    for stato, testo in ((403, "solo per chi ha Jarvis"), (401, "Entra nel gestionale")):
        s = Pagina(browser, stato=stato)
        s.p.wait_for_selector(f"text={testo}")
        assert s.js("getComputedStyle(document.getElementById('sim-scena')).visibility") == "hidden" and not s.js("!!Simu.pronto")
        s.c.close()


def test_quale_copione_si_apre(browser):
    """il nuovo si apre anche a chi ha già salvato quello di Marco; ?copione= vale per quella volta sola; parole, tempi, schede e audio tornano"""
    s = Pagina(browser)
    def apre(q=""):
        s.p.goto("http://studio.test/studio/jarvis/simulatore" + q)
        s.fino("window.Simu && Simu.pronto")
        return s.js("Simu.motore.c.id")
    s.js("""() => new Promise(ok => { const r = indexedDB.open("jarvis-simulatore", 1); r.onsuccess = () => { const t = r.result.transaction("copioni", "readwrite"), c = t.objectStore("copioni"); c.clear(); c.put(Simu.memoria.copione(Simu.MARCO), "marco4");
      t.oncomplete = () => { localStorage.setItem("jarvis.sim.ultimo", "marco4"); r.result.close(); ok(); }; }; })""")
    assert [apre(), apre("?copione=marco"), apre(), apre("?copione=cosafai"), apre("?copione=boh")] == ["cosafai1", "marco4", "cosafai1", "cosafai1", "cosafai1"]
    for c in s.js("[Simu.COSAFAI, Simu.MARCO].map(c => { const b = c.battute[0]; return {parole: Simu.motore.frasiDi(b.dice).join(' ').split(' ').length, dice: b.dice, tempi: b.tempi, agganci: b.schede.map(x => x.parola), foto: b.schede.flatMap(x => [].concat(x.foto || [], (x.righe || []).map(r => r.foto))).filter(f => f && !J2SIM.foto(f)), audio: Simu.AUDIO[b.audio]}; })"):
        assert c["parole"] == len(c["tempi"]) == len(c["dice"].split()) and c["tempi"] == sorted(c["tempi"]) and not c["foto"]
        posti = [c["dice"].lower().find(x.lower()) for x in c["agganci"]]
        assert -1 not in posti and posti == sorted(posti) and (SITO / c["audio"].rsplit("/", 1)[1]).stat().st_size > 100_000
    s.c.close()


def test_a_frase(browser):
    """parte solo la battuta giusta, dice solo il testo scritto, le schede al loro momento; una frase mai insegnata non fa niente"""
    s = Pagina(browser, modo="frase", voce="jarvis")
    s.p.click("text=Prepara le voci")
    s.fino("/pront[ae]:/.test(document.getElementById('sim-voci').textContent)")
    chieste = [u for u in s.req if u.endswith("/j2/voce")]
    assert len(chieste) == 3                                # un discorso per battuta, una volta sola anche se si ripete
    s.gira()
    s.fino("Jarvis2.S.stato === 'ascolta' && window.R")
    s.js("dici('raccontami una barzelletta')")
    s.p.wait_for_timeout(1700)
    assert s.js("[Jarvis2.S.stato, Jarvis2.S.carta, Simu.motore.ultima]") == ["ascolta", None, -1]
    s.js("""() => { window.visti = []; setInterval(() => { const x = [Jarvis2.S.stato, Jarvis2.S.frase, (document.querySelector('#j2-carta h1') || {}).textContent || ''].join('|'); if (visti[visti.length - 1] !== x) visti.push(x); }, 15); }""")
    s.js("dici('compatta sotto', false)")
    s.fino("Jarvis2.S.luiParla")
    s.js("dici('compatta sotto 15.000 euro cercami')")
    s.fino("Simu.motore.ultima === 0 && !Simu.motore.corre")
    s.fino("visti[visti.length - 1].endsWith('|Alla fine')")            # l'ultima scheda entra un attimo dopo la fine della voce
    v = s.js("visti")
    dopo = [x for x in v if x.startswith(("pensa", "parla"))]
    assert dopo[0].startswith("pensa|«Cercami una compatta") and any(x.startswith("pensa|Cerco in Germania…") for x in dopo)
    detto = [x.split("|")[1] for x in dopo if x.startswith("parla")]
    assert list(dict.fromkeys(detto)) == ["Ne ho trovate tre.", "La prima è a Bergamo."]
    assert [t for t in dict.fromkeys(x.split("|")[2] for x in v) if t] == ["Auto", "Al secondo", "Alla fine"]
    assert [u for u in s.req if u.endswith("/j2/voce")] == chieste      # in ripresa nessuna richiesta
    s.fino("window.R")                                                  # e torna ad ascoltare
    s.js("Simu.motore.c.nonCapita = 'Non ho capito.'; dici('che ore sono a Tokyo')")
    s.fino("Jarvis2.S.stato === 'parla' && Jarvis2.S.frase === 'Non ho capito.'")
    s.chiude()


def test_in_fila_qualsiasi_cosa_dica(browser):
    s = Pagina(browser, modo="fila", silenzio=0.4)
    s.gira()
    s.fino("Simu.motore.O.an && Jarvis2.S.stato === 'ascolta'")
    s.js("parlo(90)")                                       # un colpo secco non basta
    s.p.wait_for_timeout(900)
    assert s.js("Simu.motore.ultima") == -1
    for n in (0, 1):
        s.js("parlo(700)")
        s.fino("Jarvis2.S.luiParla")
        s.fino(f"Simu.motore.ultima === {n} && !Simu.motore.corre")
        s.p.wait_for_timeout(500)
    assert s.titolo() == "Contratto" and not s.js("window.accesi || 0")
    s.chiude()


def test_a_mano_interrompi_ripeti_da_capo(browser):
    s = Pagina(browser, modo="mano")
    s.gira()
    s.p.keyboard.press("Space")
    s.fino("Jarvis2.S.stato === 'parla'")
    s.js("document.getElementById('j2-sfera').click()")                                # mentre parla: zitto subito, e le schede dopo non arrivano più
    assert s.js("[Jarvis2.S.stato, Simu.motore.corre]") == ["ascolta", False]
    s.p.wait_for_timeout(1700)
    assert s.titolo() == "Auto" and s.js("Jarvis2.S.stato") == "ascolta"
    s.p.keyboard.press("PageDown")
    s.fino("Simu.motore.ultima === 1 && !Simu.motore.corre")
    s.p.keyboard.press("ArrowLeft")
    s.fino("Simu.motore.ultima === 1 && Simu.motore.corre")
    s.p.keyboard.press("3")
    s.fino("Simu.motore.ultima === 2 && Jarvis2.S.stato === 'parla'")
    s.p.keyboard.press("Home")
    assert s.js("[Simu.motore.prossima, Jarvis2.S.carta, Simu.motore.corre]") == [0, None, False]
    s.p.click("#j2-mic")
    s.fino("Simu.motore.ultima === 0")
    assert not s.js("window.R || window.micCtx || null")      # a mano il microfono non si apre
    s.chiude()


def test_ripresa_pulita_e_si_esce(browser):
    s = Pagina(browser, (393, 852), modo="mano", conto=True)
    s.p.tap("text=● Ripresa")
    s.p.wait_for_selector("#sim-conto:not([hidden])")
    assert s.js("document.getElementById('sim-conto').textContent") in ("3", "2")
    s.fino("Simu.motore.viva && !Simu.motore.corre && document.getElementById('sim-conto').hidden")
    assert s.js("[...document.querySelectorAll('.sim-regia,.sim-torna,.sim-avviso')].every(e => !e.offsetWidth)") and s.js("getComputedStyle(document.querySelector('.j2')).cursor") == "none"
    assert s.js("[!!document.fullscreenElement, document.getElementById('sim-dati').offsetWidth > 0]") == [True, True]
    q = s.js("(() => { const r = document.getElementById('sim-scena').getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; })()")
    assert q == [0, 0, 393, 852]
    s.p.click(".j2-x")                                      # «Gestionale» non porta via
    assert s.p.url.endswith("/simulatore?regia=1") and s.js("Simu.motore.viva")
    s.p.mouse.move(380, 12)
    s.p.mouse.down()
    s.fino("!Simu.motore.viva")
    s.p.mouse.up()
    assert s.js("document.getElementById('sim-regia').offsetWidth") == 393
    s.chiude()


@pytest.mark.parametrize("formato,misura", [("9:16", (506, 900)), ("16:9", (1440, 810)), ("1:1", (900, 900))])
def test_formati(browser, formato, misura):
    s = Pagina(browser, modo="mano", formato=formato, sfondo="scuro", esempio=False)
    s.gira()
    r = s.js("(() => { const r = document.getElementById('sim-scena').getBoundingClientRect(); return [r.width, r.height]; })()")
    assert abs(r[0] - misura[0]) < 2 and abs(r[1] - misura[1]) < 2
    assert s.js("getComputedStyle(document.getElementById('sim-scena')).backgroundColor") == "rgb(0, 0, 0)" and not s.js("document.getElementById('sim-dati').offsetWidth")
    s.p.keyboard.press("Escape")
    s.fino("!Simu.motore.viva")
    s.chiude()


def test_scrivi_salva_esporta_importa(browser, tmp_path):
    s = Pagina(browser)
    s.p.click("button:text-is('Nuovo')")
    s.p.fill("label:text-is('Nome') + input", "Video di prova")
    s.p.click(".simr-b-t")
    s.p.fill("label:text-is('Tu dici') + textarea", "Quanto costa?")
    s.p.fill("label:text-is('Jarvis dice, parola per parola') + textarea", "Dodicimila euro.")
    (tmp_path / "a.wav").write_bytes(suono(0.5))
    with s.p.expect_file_chooser() as f:
        s.p.click("text=Carica un tuo audio")
    f.value.set_files(tmp_path / "a.wav")
    s.p.wait_for_selector("text=a.wav · 0,5 s")
    s.p.click("text=+ Aggiungi una scheda")
    s.p.fill("label:text-is(\"Nome dell'auto\") + input", "<img src=x onerror=window.rotto=1>")
    with s.p.expect_file_chooser() as f:
        s.p.click("text=Carica la foto")
    f.value.set_files(SITO / "apple-touch-icon.png")
    s.p.wait_for_selector(".simr-foto img")
    s.p.wait_for_timeout(500)
    s.p.reload()                                            # si è salvato da solo
    s.p.wait_for_function("window.Simu && Simu.pronto")
    c = s.js("Simu.motore.c")
    assert c["nome"] == "Video di prova" and c["battute"][0]["dice"] == "Dodicimila euro." and c["battute"][0]["audio"] and c["battute"][0]["schede"][0]["foto"]
    with s.p.expect_download() as d:
        s.p.click("button:text-is('Esporta')")
    file = tmp_path / "copione.json"
    d.value.save_as(file)
    dati = json.loads(file.read_text(encoding="utf-8"))
    assert len(dati["media"]) == 2 and d.value.suggested_filename == "Copione - Video di prova.json"
    altro = Pagina(browser)                                 # un altro computer
    altro.p.set_input_files("input[accept*='json']", file)
    altro.fino("Simu.motore.c.nome === 'Video di prova'")
    altro.js("Simu.motore.c.modo = 'mano'; Simu.motore.c.conto = false")
    altro.gira()
    altro.p.keyboard.press("Space")
    altro.fino("Jarvis2.S.stato === 'parla' && Simu.motore.B.fonti.size === 1")      # suona l'audio caricato, non la voce del browser
    altro.fino("!Simu.motore.corre")
    assert altro.js("document.querySelector('#j2-carta .j2-foto').naturalWidth") > 0 and not altro.js("window.rotto || 0") and "<img" in altro.titolo()
    altro.p.keyboard.press("Escape")
    file.write_text('{"ciao": 1}', encoding="utf-8")
    altro.p.set_input_files("input[accept*='json']", file)
    altro.p.wait_for_selector("text=non è un copione")
    altro.chiude()
    s.chiude()


def test_file_autonomo(browser, tmp_path):
    spec = importlib.util.spec_from_file_location("simulatore_jarvis", QUI / "scripts/simulatore_jarvis.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    html = m.produci()
    f = tmp_path / "Simulatore Jarvis.html"
    f.write_text(html.replace("script-src 'unsafe-inline'", "script-src 'unsafe-inline' 'unsafe-eval'"), encoding="utf-8")
    assert "connect-src 'none'" in html and "sk-" not in re.sub(r"[\w-]*(?:mask|task|risk|desk|disk)-", "", html)
    s = Pagina(browser, (393, 852), indirizzo=f.as_uri(), modo="mano")
    s.gira()
    s.p.keyboard.press("Space")
    s.fino("Jarvis2.S.stato === 'parla'")
    s.fino("Simu.motore.ultima === 0 && !Simu.motore.corre")
    assert s.titolo() == "Alla fine" and not [u for u in s.req if u.startswith("http")] and s.js("Jarvis2.S.nome") == "Skovo"
    s.chiude()


def test_il_jarvis_vero_non_cambia():
    """senza window.J2SIM gli agganci sono spenti"""
    js = (SITO / "jarvis2.js").read_text(encoding="utf-8")
    assert js.count("window.J2SIM") == 1 and "const SIM = window.J2SIM || null;" in js and "J2SIM" not in (SITO / "jarvis2.html").read_text(encoding="utf-8")
