"""26/12: la faccia di Jarvis nel gestionale apre /studio/jarvis, e il Jarvis di prima non parte."""
import json
from pathlib import Path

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
    if nuovo:
        assert p.url == "http://studio.test" + dove and not vecchio
    else:
        assert p.url == "http://studio.test/studio" and vecchio
    c.close()
