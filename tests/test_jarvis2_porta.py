"""26/12: la faccia di Jarvis nel gestionale apre /studio/jarvis, e il Jarvis di prima non parte."""
import json
import os
import re
from pathlib import Path
from urllib.parse import urlparse

import pytest

pw = pytest.importorskip("playwright.sync_api")
JS = Path(__file__).resolve().parent.parent / "dealfinder/web/static/scovo/studio_jarvis2_porta.js"
PAGINA = """<!doctype html><body><button id="st-fab">faccia</button><button class="nxj-volto">volto</button>
<form class="nxj-campo"><input id="campo"><button type="submit">invia</button></form><button id="altro">altro</button>
<script>window.vecchio=0;for(const t of ["pointerdown","mousedown","click","touchstart"])for(const x of document.querySelectorAll("#st-fab,.nxj-volto,.nxj-campo"))x.addEventListener(t,()=>{window.name=String(+(window.name||0)+1)});
document.getElementById("altro").onclick=()=>{document.title="toccato"}</script><script src="/porta.js"></script>"""


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.mark.parametrize("tocca,dove", [("#st-fab", "/studio/jarvis"), (".nxj-volto", "/studio/jarvis"), ("#campo", "/studio/jarvis#scrivi")])
@pytest.mark.parametrize("nuovo", [True, False])
def test_porta(browser, tocca, dove, nuovo):
    c = browser.new_context(viewport={"width": 393, "height": 740}, has_touch=True, is_mobile=True)
    p = c.new_page()

    def risponde(r):
        u = r.request.url
        if u.endswith("/porta.js"):
            return r.fulfill(body=JS.read_text(encoding="utf-8"), content_type="application/javascript")
        if u.endswith("/stato"):
            return r.fulfill(body=json.dumps({"permesso": True, "jarvis2": nuovo}), content_type="application/json")
        return r.fulfill(body="<p>nuovo</p>" if "/jarvis" in u else PAGINA, content_type="text/html")
    p.route("**/*", risponde)
    p.goto("http://studio.test/studio")
    p.wait_for_timeout(150)
    p.tap("#altro")
    assert p.title() == "toccato"
    p.tap(tocca)
    p.wait_for_timeout(200)
    vecchio = p.evaluate("window.name")
    if nuovo and tocca == "#st-fab":                       # anche gli esempi passano di qui, con la frase che viaggia fuori dall'indirizzo
        p.goto("http://studio.test/studio")
        p.wait_for_timeout(150)
        assert p.evaluate("StudioJarvis2.apri('Cosa ho oggi?')") is True
        p.wait_for_timeout(200)
        assert "oggi" in p.evaluate("sessionStorage.getItem('j2.testo')")
    if nuovo:
        assert p.url == "http://studio.test" + dove and not vecchio
    else:
        assert p.url == "http://studio.test/studio" and vecchio
    c.close()


# ---------- la pagina vera del gestionale, con dati finti: nessun ingresso fa ripartire il Jarvis di prima ----------
SITO = JS.parent
NUOVI = re.findall(r"studio_\w+", re.search(r"NUOVI = \(([^)]*)\)", (SITO.parent.parent / "studio_api.py").read_text(encoding="utf-8"))[1])
FOTO = os.environ.get("FOTO", "")
API = {"info": {"salone": "Autosalone Prova", "voce": True, "ai": True, "impostazioni": {}}, "avvisi": {"avvisi": []}, "lavori": {"lavori": []}, "agenda": {"appuntamenti": []},
       "riepilogo": {"data": "26/12/2026", "appuntamenti_oggi": [], "lavori_aperti": 3, "auto_in_vendita": 4, "avvisi": []}, "chiedi": {"risposta": "Fatto."},
       "giornata": {"passi": [{"dici": "Buongiorno.", "titolo": "Oggi", "righe": []}]}, "notifiche": {"configurate": False, "tipi": {}, "nomi_tipi": {}, "telefoni": []}}
MIC = """window.F = {mic: 0, voce: 0}; Object.defineProperty(navigator, "mediaDevices", {configurable: true, value: {getUserMedia: async () => { F.mic++; throw new Error("no"); }}});
window.SpeechRecognition = window.webkitSpeechRecognition = class { start() { F.mic++; } stop() {} abort() {} };
localStorage.setItem("scovo.token", '"demo"'); localStorage.setItem("scovo.studio.benvenuto", "1"); localStorage.setItem("scovo.studio.checklist_via", "1");"""


class Gestionale:
    def __init__(self, browser, nuovo, coda="", schermo=(393, 659)):
        self.nuovo, self.chieste, self.err = nuovo, [], []
        self.c = browser.new_context(viewport={"width": schermo[0], "height": schermo[1]}, has_touch=schermo[0] < 900, is_mobile=schermo[0] < 900, locale="it-IT", service_workers="block")
        self.c.add_init_script("if (location.pathname === '/studio') {" + MIC + "}")
        self.p = self.c.new_page()
        self.p.on("pageerror", lambda e: self.err.append(str(e)))
        self.c.route("**/*", self.rotta)
        self.apri(coda)

    def apri(self, coda=""):
        self.p.goto("http://studio.test/studio" + coda)
        if "parla=1" not in coda or not self.nuovo:
            self.p.wait_for_function("window.Studio && document.querySelectorAll('#st-tabs [data-tab]').length > 5 && document.querySelector('.nxj-volto')")
            self.p.wait_for_timeout(700)

    def rotta(self, r):
        u = urlparse(r.request.url)
        if u.path == "/studio":
            h = (SITO / "studio.html").read_text(encoding="utf-8").replace("<html ", '<html class="nx" ')
            for x in (r"<link[^>]*studio_argento\.css[^>]*>", r"<script[^>]*studio_argento\.js[^>]*></script>"):
                h = re.sub(x, lambda m: "".join(m[0].replace("studio_argento", n) for n in NUOVI), h)
            h = h.replace("</head>", "".join(f'<script src="/static/scovo/{m}.js" defer></script>' for m in ("studio_notifiche", "studio_chat")) + "</head>")
            return r.fulfill(body=h, content_type="text/html; charset=utf-8")
        if u.path == "/studio/jarvis":
            return r.fulfill(body="<p>nuovo</p>", content_type="text/html")
        if u.path.startswith("/static/scovo/") and (SITO / u.path[14:]).is_file():
            return r.fulfill(path=str(SITO / u.path[14:]))
        if u.path == "/api/studio/voce-live/stato":
            return r.fulfill(json={"permesso": self.nuovo, "jarvis2": self.nuovo, "chiave": self.nuovo})
        if u.path == "/api/studio/chiedi":
            self.chieste.append(r.request.post_data)
        return r.fulfill(json=API[u.path[12:]]) if u.path[12:] in API else r.fulfill(status=404, json={"errore": "no"})

    def dove(self):
        self.p.wait_for_timeout(400)
        return urlparse(self.p.url).path

    def frase(self):
        return json.loads(self.p.evaluate("sessionStorage.getItem('j2.testo')") or "{}").get("testo")


INGRESSI = {"chiedi": ("Studio.chiedi('Quali auto sono ferme?')", "Quali auto sono ferme?"), "parola Jarvis": ("Voce.classica('sentita', 'Jarvis quali auto sono ferme')", None),
            "campo con la tastiera": ("(() => { const i = document.getElementById('nxj-testo-oggi'); i.value = 'Chi devo richiamare?'; i.form.requestSubmit(); })()", "Chi devo richiamare?"),
            "microfono": ("Voce.tocca({clic: true})", None), "barra spaziatrice": ("Voce.barra(true), Voce.barra(false)", None), "Ctrl J": ("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'j', ctrlKey: true, bubbles: true}))", None),
            "buongiorno": ("Studio.chiedi('buongiorno')", "buongiorno")}


@pytest.mark.parametrize("nome", INGRESSI)
def test_ogni_ingresso_va_dal_nuovo(browser, nome):
    g = Gestionale(browser, True)
    assert g.dove() == "/studio" and g.p.evaluate("F.mic") == 0 and g.p.evaluate("!Jarvis.foglio && Voce.live"), "all'apertura non parte niente da solo"
    js, frase = INGRESSI[nome]
    g.p.evaluate(js)
    if nome == "parola Jarvis":                             # la voce classica è ferma: non sente e non risponde
        assert g.dove() == "/studio" and not g.chieste
    else:
        assert g.dove() == "/studio/jarvis" and g.frase() == frase and not g.chieste
    assert not g.err
    g.c.close()


def test_agli_altri_saloni_non_cambia_niente(browser):
    g = Gestionale(browser, False, "?vai=agenda&parla=1")
    assert g.dove() == "/studio" and not g.p.evaluate("Voce.live")
    g.p.evaluate("Studio.chiedi('Quali auto sono ferme?')")
    assert g.dove() == "/studio" and len(g.chieste) == 1 and g.p.evaluate("sessionStorage.getItem('j2.testo')") is None
    g.p.evaluate("Voce.classica('sentita', 'Jarvis quali auto sono in vendita')")
    assert g.dove() == "/studio" and len(g.chieste) == 2 and not g.err
    g.c.close()


def test_notifica_conferma_aperta_e_chat(browser):
    g = Gestionale(browser, True)
    g.p.evaluate("Studio.S.azione = {id: 7}; Studio.chiedi('sì')")
    assert g.dove() == "/studio" and len(g.chieste) == 1, "la conferma aperta nel gestionale si chiude lì"
    g.p.evaluate("Studio.S.azione = null; Studio.chiedi('guarda il file', false, {file: 1})")
    assert g.dove() == "/studio" and len(g.chieste) == 2
    g.p.evaluate("document.querySelector('#st-tabs [data-tab=chat]').click()")
    assert g.dove() == "/studio" and g.p.evaluate("Studio.S.tab === 'chat' || location.hash === '#chat'"), "la Chat resta"
    g.apri("?vai=oggi&avviso=3")                            # una notifica normale apre il gestionale
    assert g.dove() == "/studio"
    g.apri("?vai=oggi&avviso=3&parla=1")                    # «Il punto di Jarvis»
    assert g.dove() == "/studio/jarvis" and "oggi" in g.frase() and not g.err
    g.c.close()


@pytest.mark.parametrize("schermo", [(393, 659), (1440, 900)])
def test_foto_gestionale(browser, schermo):
    g = Gestionale(browser, True, schermo=schermo)
    assert g.p.evaluate("document.documentElement.scrollWidth <= innerWidth + 1") and not g.p.evaluate("Jarvis.foglio")
    a = g.p.evaluate("(() => { const r = document.getElementById('st-jarvis').getBoundingClientRect(); return document.elementFromPoint(innerWidth / 2, innerHeight - 90).closest('#st-jarvis') || (r.top < innerHeight - 1 && r.left < innerWidth - 1 && getComputedStyle(document.getElementById('st-jarvis')).visibility === 'visible' ? JSON.stringify(r) : ''); })()")
    assert not a, "il pannello di prima resta chiuso: " + str(a)
    if FOTO:
        g.p.screenshot(path=f"{FOTO}/gestionale_{schermo[0]}.png")
    g.c.close()


@pytest.mark.parametrize("dove,parla,atteso", [
    ("/studio/jarvis", False, ["navigate /studio?vai=inbox"]), ("/studio/jarvis", True, ["messaggio /studio?vai=inbox&parla=1"]),
    ("/studio", False, ["messaggio /studio?vai=inbox"]), ("/studio", True, ["messaggio /studio?vai=inbox&parla=1"]), ("", True, ["apre /studio?vai=inbox&parla=1"])])
def test_tocco_sulla_notifica(browser, dove, parla, atteso):
    p = browser.new_page()
    fatto = p.evaluate("""async ([codice, dove, parla]) => { const f = [], asc = {}, data = [];
      const finestra = {url: "http://studio.test" + dove, focus: async () => {}, navigate: async u => { f.push("navigate " + u); }, postMessage: m => f.push("messaggio " + m.url)};
      const self = {addEventListener: (t, g) => { asc[t] = g; }, registration: {showNotification: async (t, o) => { data.push(o.data); }}, clients: {matchAll: async () => dove ? [finestra] : [], openWindow: async u => { f.push("apre " + u); }}};
      new Function("self", codice)(self);
      const giro = async (t, e) => { let x; asc[t]({...e, waitUntil: y => { x = y; }}); await x; };
      await giro("push", {data: {json: () => ({titolo: "x", url: "/studio?vai=inbox", ...(parla ? {azioni: ["parla", "dopo"]} : {})})}});
      await giro("notificationclick", {action: "", notification: {close() {}, data: data[0]}}); return f; }""", [(SITO / "studio_sw.js").read_text(encoding="utf-8"), dove, parla])
    p.close()
    assert fatto == atteso
