"""26/12: i difetti visti dal vivo sul telefono del titolare, rifatti sulla pagina vera (server e Postgres veri, 200 auto):
«indietro» che saltava le sezioni o usciva da Studio, notifiche che da pagina chiusa finivano su Oggi, sezioni che si aprivano sotto la
finestra o la chat, barra «Contatta» sopra il nome dell'auto, tasto + sopra prezzi e tasti, tocchi sotto i 44 px, rete lenta senza una parola
né un tasto, doppi salvataggi, bozze rimesse coi valori di partenza, blocchi per misure inutili."""
from __future__ import annotations

import re
import socket
import threading
import time

import pytest
from starlette.testclient import TestClient

from tests import test_ondata4_comodita_finale as V

SCHERMI = {"tel": dict(viewport={"width": 393, "height": 659}, is_mobile=True, has_touch=True),
           "se": dict(viewport={"width": 375, "height": 553}, is_mobile=True, has_touch=True),
           "pc": dict(viewport={"width": 1440, "height": 900})}
SEZIONI = ["oggi", "agenda", "notifiche", "officina", "consegne", "magazzino", "stock", "auto", "permuta", "prezzi", "commercianti", "portali",
           "germania", "inbox", "assistente", "crm", "posta", "fatture", "conti", "planner", "social", "video", "sito", "collegamenti",
           "su_misura", "memoria", "browser"]
INIZIO = ("localStorage.setItem('scovo.token', JSON.stringify('x'));localStorage.setItem('scovo.studio.ascolto', JSON.stringify('tocco'));"
          "localStorage.setItem('scovo.studio.benvenuto','1');localStorage.setItem('scovo.studio.checklist_via','1');localStorage.setItem('scovo.nxc.detto','1');"
          "window.__mis=0;{const g=Element.prototype.getBoundingClientRect;Element.prototype.getBoundingClientRect=function(){window.__mis++;return g.call(this)}}")
FOTO = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 500"><rect width="800" height="500" fill="#789"/></svg>'


def _auto(i: int) -> dict:
    ma, mo = [("Volkswagen", "Golf"), ("BMW", "Serie 1"), ("Fiat", "Panda"), ("Audi", "A3")][i % 4]
    p, g = 6000 + i * 90, 900 + (i * 37) % 2500
    return {"id": 1000 + i, "nome": f"{ma} {mo} 2.0 TDI {i} Highline", "marca": ma, "modello": mo, "anno": 2018, "km": 98000, "carb": "diesel",
            "cambio": "manuale", "zona": "Monza (MB)", "area": "milano", "fonte": "Subito", "prezzo": p, "mercato": p + g + 1500, "rip_lo": 0,
            "rip_hi": 0, "danno": "nessuno", "incidentata": False, "pv": {"margine": g, "M": p + g + 1500, "R": p + g + 900}, "riv": p + g + 900,
            "gain": g, "gainMax": g, "guadagno": f"+{g} €", "foto": f"/api/foto/{1000 + i}/0", "n_foto": 2, "nuova": False, "distanza": 14,
            "telefono": True, "venditore": "privato", "voto": 7, "giorni_vendita": 21, "velocita": "veloce"}


def _mercato(r):
    u = r.request.url
    if "/api/foto/" in u:
        return r.fulfill(body=FOTO, content_type="image/svg+xml")
    if "/novita" in u:
        return r.fulfill(json={"da_dire": [], "silenzio": False})
    m = re.search(r"/api/affari/(\d+)$", u)
    if m:
        return r.fulfill(json={**_auto(int(m[1]) - 1000), "foto_tutte": [f"/api/foto/{m[1]}/{k}" for k in range(2)], "tel": True, "privato": True,
                               "controlli": [], "valutazione": {"M": 9000, "n": 11, "totale_costi": 590}})
    if re.search(r"/api/studio/auto(\?|$)", u):
        ids = re.search(r"ids=(\d+)", u)
        a = [_auto(int(ids[1]) - 1000)] if ids else [_auto(i) for i in range(200)]
        return r.fulfill(json={"totale": len(a), "auto": a, "altre": 0, "nome": "Tutte le auto", "ordina": "margine", "filtri": {}})
    return r.fallback()


@pytest.fixture(scope="module")
def base():
    pw = pytest.importorskip("playwright.sync_api")
    db = V._db()
    if db is None:
        pytest.skip("Postgres vero non disponibile (tests/pg_vero)")
    import uvicorn
    prima = (V.A.connect, V.A.richiede)
    app = V._app(db)
    V._semina(db, TestClient(app))
    db.execute("DELETE FROM studio_su_misura WHERE dealer_id=1")
    db.execute("INSERT INTO gestionale_auto (dealer_id, marca, modello, versione, anno, km, prezzo, comprata_a, targa, in_stock_dal, carburante) VALUES "
               + ",".join(f"(1,'Fiat','Panda','1.{i % 9} versione {i}',{2012 + i % 12},{20000 + i * 700},{5000 + i * 73},{4000 + i * 60},'AA{i:03d}BB',"
                          f"CURRENT_DATE - {i % 200},'diesel')" for i in range(200)))
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    porta = s.getsockname()[1]
    s.close()
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=porta, log_level="error"))
    th = threading.Thread(target=srv.run, daemon=True)
    th.start()
    try:
        for _ in range(200):
            if srv.started:
                break
            time.sleep(0.1)
        with pw.sync_playwright() as p:
            try:
                br = p.chromium.launch()
            except Exception as e:
                pytest.skip(f"Chromium non disponibile: {e}")
            yield br, f"http://127.0.0.1:{porta}"
            br.close()
    finally:
        srv.should_exit = True
        th.join(timeout=10)
        V.A.connect, V.A.richiede = prima


class Pagina:
    def __init__(self, br, url, schermo, indirizzo, strade):
        self.c = br.new_context(**SCHERMI[schermo], locale="it-IT", service_workers="block")
        self.c.add_init_script(INIZIO)
        for u in ("**/api/studio/auto**", "**/api/foto/**", "**/api/affari/**"):
            self.c.route(u, _mercato)
        self.c.route("**/api/studio/voce-live/stato", lambda r: r.fulfill(json={"permesso": True, "jarvis2": True, "attiva": False}))
        self.p, self.errori = self.c.new_page(), []
        self.p.on("pageerror", lambda e: self.errori.append(str(e)[:200]))
        for u, f in strade.items():
            self.p.route(u, f)
        self.p.goto(url + indirizzo, wait_until="commit" if strade else "load")

    def pronta(self):
        self.p.wait_for_function("() => document.querySelectorAll('#st-tabs [data-tab]').length > 10 && window.Studio && window.StudioNuovo && "
                                 "document.getElementById('st-pannello').dataset.tab", timeout=60000)
        self.ferma()
        self.p.wait_for_timeout(700)
        return self

    def ferma(self):
        self.p.wait_for_function("() => { const P = document.getElementById('st-pannello'); return P.dataset.tab === Studio.S.tab && !P.hasAttribute('aria-busy'); }", timeout=60000)

    def tocca(self, t):
        self.p.evaluate("t => document.querySelector(`#st-tabs [data-tab=\"${t}\"]`).click()", t)

    def apri(self, t, attesa=500):
        self.tocca(t)
        self.ferma()
        self.p.wait_for_timeout(attesa)

    def indietro(self):
        self.p.evaluate("() => { setTimeout(() => history.back(), 0); }")
        self.p.wait_for_timeout(700)
        self.ferma()
        self.p.wait_for_timeout(150)

    def dove(self):
        return self.p.evaluate("() => document.getElementById('st-pannello').dataset.tab + (document.querySelector('#st-pannello .sa-det') ? ':scheda' : '')")

    def notifica(self, url):
        self.p.evaluate("u => navigator.serviceWorker.dispatchEvent(new MessageEvent('message', {data: {studio: 'apri', url: u}}))", url)
        self.p.wait_for_timeout(500)
        self.ferma()
        self.p.wait_for_timeout(400)

    def finestra(self, attr):
        self.p.evaluate("a => { const b = document.createElement('button'); b.hidden = true; b.setAttribute(a[0], a[1]); document.body.append(b); b.click(); b.remove(); }", attr)
        self.p.wait_for_function("() => document.getElementById('st-dlg').open")
        self.p.wait_for_timeout(300)


@pytest.fixture
def studio(base):
    aperte = []

    def f(schermo="tel", indirizzo="/studio", strade=None, attendi=True):
        x = Pagina(*base, schermo, indirizzo, strade or {})
        aperte.append(x)
        return x.pronta() if attendi else x
    yield f
    errori = [e for x in aperte for e in x.errori]
    for x in aperte:
        x.c.close()
    assert not errori


# ------------------------------------------------------------------ notifiche e scorciatoie
@pytest.mark.parametrize("sezione", ["agenda", "crm", "inbox"])
def test_notifica_da_pagina_chiusa_apre_la_sua_sezione(studio, sezione):
    x = studio(indirizzo=f"/studio?vai={sezione}&avviso=1")
    assert x.dove() == sezione
    assert x.p.evaluate("() => location.search") == ""


def test_notifica_con_una_sezione_inventata_apre_oggi(studio):
    assert studio(indirizzo="/studio?vai=inesistente").dove() == "oggi"


def test_notifica_a_pagina_aperta_non_resta_sotto_chat_o_finestra(studio):
    x = studio()
    x.apri("stock")
    x.apri("chat")
    x.notifica("/studio?vai=agenda")
    assert x.dove() == "agenda" and x.p.evaluate("() => !document.body.classList.contains('ch-su')")
    x.indietro()
    assert x.dove() == "stock"
    x.finestra(["data-az", "nuovo-app"])
    x.notifica("/studio?vai=officina")
    assert x.dove() == "officina" and x.p.evaluate("() => !document.getElementById('st-dlg').open")


# ------------------------------------------------------------------ indietro
def test_indietro_non_salta_le_sezioni_toccate_in_fretta(studio):
    x = studio()
    for t in ("stock", "auto", "crm", "officina"):
        x.tocca(t)
        x.p.wait_for_timeout(40)
    x.ferma()
    x.p.wait_for_timeout(400)
    visti = []
    for _ in range(4):
        x.indietro()
        visti.append(x.dove())
    assert visti == ["crm", "auto", "stock", "oggi"]


def test_ricaricata_a_meta_indietro_resta_in_studio(studio):
    x = studio()
    x.tocca("officina")
    x.p.wait_for_timeout(30)
    x.p.reload()
    x.pronta()
    assert x.dove() == "officina" and x.p.locator(".nxc-indietro").is_visible()
    x.indietro()
    assert x.dove() == "oggi"


def test_scheda_auto_avanti_indietro_e_ricarica(studio):
    x = studio()
    x.apri("auto")
    x.p.locator(".sa-apri").first.click()
    x.p.wait_for_selector(".sa-det .d-head")
    x.p.wait_for_timeout(500)
    x.p.reload()
    x.pronta()
    x.p.wait_for_selector(".sa-det .d-head")
    x.indietro()
    assert x.dove() == "auto"
    x.indietro()
    assert x.dove() == "oggi"


def test_indietro_chiude_solo_quello_che_sta_sopra(studio):
    x = studio()
    x.apri("officina")
    for apri, su in (("#st-tabs [data-altro]", "#st-altro"), ("#nxc-nuovo-tel", "#nxc-menu")):
        x.p.evaluate("s => document.querySelector(s).click()", apri)
        x.p.wait_for_selector(su)
        x.p.wait_for_timeout(250)
        x.indietro()
        assert x.dove() == "officina" and not x.p.locator(su).is_visible()
    x.finestra(["data-az", "nuovo-app"])
    x.indietro()
    assert x.dove() == "officina" and not x.p.evaluate("() => document.getElementById('st-dlg').open")


@pytest.mark.parametrize("schermo,cosa", [("tel", "#st-fab"), ("tel", ".nxj-campo"), ("tel", ".nxj-volto"), ("pc", ".nxj-campo")])
def test_faccia_e_chiedi_a_jarvis_aprono_il_jarvis_nuovo(studio, schermo, cosa):
    x = studio(schermo)
    x.c.route("**/studio/jarvis", lambda r: r.fulfill(body="<p>Jarvis", content_type="text/html"))
    x.p.locator(cosa).locator("visible=true").first.click()
    x.p.wait_for_url("**/studio/jarvis*")


# ------------------------------------------------------------------ niente sopra, niente piccolo
@pytest.mark.parametrize("schermo", ["tel", "se"])
def test_scheda_auto_la_barra_non_copre_nome_e_dati(studio, schermo):
    x = studio(schermo)
    x.apri("auto")
    x.p.locator(".sa-apri").first.click()
    x.p.wait_for_selector(".sa-det .d-head")
    x.p.wait_for_timeout(900)
    for y in range(0, 700, 35):
        x.p.evaluate("y => scrollTo(0, y)", y)
        x.p.wait_for_timeout(260)
        r = x.p.evaluate("""() => { const q = s => document.querySelector('.sa-det ' + s), a = q('.d-head').getBoundingClientRect(), b = q('.sa-dock'), c = b.getBoundingClientRect(), s = getComputedStyle(b);
          return [s.visibility !== 'hidden' && +s.opacity > .1 && a.top < c.bottom && a.bottom > c.top, a.top, c.top]; }""")
        assert not r[0], (y, r)
    x.p.evaluate("() => scrollTo(0, 500)")
    x.p.wait_for_timeout(400)
    assert x.p.locator(".sa-dock [data-sa-contatta]").is_visible()          # poi la barra c'è
    if schermo == "tel":
        x.p.evaluate("() => scrollTo(0, 0)")
        x.p.wait_for_timeout(400)
        assert x.p.locator(".sa-dock [data-sa-contatta]").is_visible() and x.p.locator(".sa-det .d-loc").is_visible()


SOPRA = """() => { const n = document.getElementById('nxc-nuovo-tel'), r = n.getBoundingClientRect(), s = getComputedStyle(n), P = document.getElementById('st-pannello');
  if (!r.width || s.visibility === 'hidden' || +s.opacity < .1) return [];
  const c = {x: r.left + r.width / 2, y: r.top + r.height / 2, r: r.width / 2 - 2}, tocca = b => { const x = Math.max(b.left, Math.min(c.x, b.right)), y = Math.max(b.top, Math.min(c.y, b.bottom)); return Math.hypot(x - c.x, y - c.y) < c.r; }, out = [];
  const w = document.createTreeWalker(document.querySelector('.st-main'), NodeFilter.SHOW_TEXT); let t;
  while ((t = w.nextNode())) { if (!t.data.trim() || t.parentElement.closest('.st-jarvis,option,script,style') || !t.parentElement.checkVisibility()) continue; const z = document.createRange(); z.selectNodeContents(t); if ([...z.getClientRects()].some(b => b.width && tocca(b))) out.push(t.data.trim().slice(0, 40)); }
  for (const b of P.querySelectorAll('button,a[href],input,select,textarea')) { const q = b.getBoundingClientRect(); if (q.width && q.height < 90 && getComputedStyle(b).visibility !== 'hidden' && tocca(q)) out.push('tasto ' + (b.textContent.trim() || b.name || b.type).slice(0, 30)); }
  return out; }"""


@pytest.mark.parametrize("schermo", ["tel", "se"])
def test_il_piu_non_sta_sopra_scritte_e_tasti(studio, schermo):
    x, male = studio(schermo), {}
    for t in SEZIONI:
        x.apri(t, 1500)
        r = x.p.evaluate(SOPRA)
        if r:
            male[t] = r
    assert not male


def test_ogni_tocco_almeno_44(studio):
    x, male = studio(), {}
    x.p.add_style_tag(content="*{scroll-behavior:auto!important}#st-tabs,#st-fab,#nxc-nuovo-tel{display:none!important}")
    for t in SEZIONI:
        x.apri(t, 500)
        r = x.p.evaluate("""() => { const out = []; for (const e of document.querySelectorAll('.st-top :is(button,input), .st-main :is(button,a[href],input:not([type=hidden],[type=file],[type=checkbox],[type=radio]),select,textarea,summary)')) {
          if (e.closest('.st-jarvis') || e.disabled) continue; const c = getComputedStyle(e); let r = e.getBoundingClientRect(); if (r.width < 2 || c.visibility === 'hidden' || (e.tagName === 'A' && c.display === 'inline')) continue;
          if (r.height >= 43.5 && r.width >= 43.5) continue; e.scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'}); r = e.getBoundingClientRect();
          const x = r.left + r.width / 2, y = r.top + r.height / 2, t = (a, b) => { const q = document.elementFromPoint(a, b); return !!q && (q === e || e.contains(q)); };
          if ((r.height < 43.5 && !(t(x, y - 21) && t(x, y + 21))) || (r.width < 43.5 && !(t(x - 21, y) && t(x + 21, y)))) out.push(e.textContent.trim().slice(0, 25) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height)); }
          return out; }""")
        if r:
            male[t] = r[:6]
    assert not male


def test_scritte_intere_sul_telefono(studio):
    x = studio("se")
    x.apri("stock", 1200)
    assert x.p.evaluate("() => [...document.querySelectorAll('.nx-stock .nx-metrica b')].every(b => b.getBoundingClientRect().height < 45 && b.scrollWidth <= b.clientWidth + 1)")
    x.apri("planner")
    assert x.p.evaluate("() => [...document.querySelectorAll('#st-pannello p.st-tag')].every(b => b.getBoundingClientRect().right <= innerWidth - 16 && b.scrollWidth <= b.clientWidth + 1)")
    x.apri("inbox")
    assert x.p.evaluate("() => [...document.querySelectorAll('.ib p.st-vuoto')].every(b => parseFloat(getComputedStyle(b).paddingLeft) >= 10)")
    x.apri("prezzi")
    assert "e altre" in x.p.inner_text("#st-pannello") and x.p.inner_text("#st-pannello").count(" 0 foto") <= 10


# ------------------------------------------------------------------ rete lenta, errori
def test_sezione_ferma_dice_cosa_succede_e_si_riprova(studio):
    x = studio()
    x.p.route("**/api/studio/magazzino", lambda r: None)
    x.tocca("magazzino")
    x.p.wait_for_selector("#st-pannello .st-lenta button", timeout=11000)
    assert "lenta" in x.p.inner_text("#st-pannello .st-lenta")
    x.p.unroute("**/api/studio/magazzino")
    x.p.locator("#st-pannello .st-lenta button").click()
    x.ferma()
    assert x.dove() == "magazzino" and "Filtro olio" in x.p.inner_text("#st-pannello")


def test_partenza_ferma_ha_un_tasto(studio):
    x = studio(strade={"**/api/studio/info": lambda r: None}, attendi=False)
    x.p.wait_for_selector("#st-pannello .st-lenta [data-st4-aggiorna]", timeout=20000)


def test_pagina_al_posto_dei_dati_e_un_errore_non_un_salone_vuoto(studio):
    x = studio()
    x.p.route("**/api/studio/magazzino", lambda r: r.fulfill(status=200, body="<html>wifi</html>", content_type="text/html"))
    x.apri("magazzino")
    assert x.p.locator("#st-pannello .st-errore [data-riprova]").is_visible()


# ------------------------------------------------------------------ moduli
def test_promemoria_un_invio_solo_e_niente_perso(studio):
    x, posti = studio(), []

    def risposta(r):
        if r.request.method != "POST":
            return r.fallback()
        posti.append(1)
        time.sleep(0.3)
        r.fulfill(status=500, body="x")
    x.p.route("**/api/studio/notifiche/promemoria", risposta)
    x.finestra(["data-pg-prom", ""])
    x.p.fill("#pg-prom [name=testo]", "Chiamare il gommista")
    x.p.fill("#pg-prom [name=quando]", "domani alle 10")
    x.p.evaluate("() => { const b = document.querySelector('#pg-prom [type=submit]'); b.click(); b.click(); setTimeout(() => b.click(), 60); }")
    x.p.wait_for_timeout(1500)
    assert len(posti) == 1
    assert "problema" in x.p.inner_text("#pg-prom-out")
    x.indietro()
    x.finestra(["data-pg-prom", ""])
    assert x.p.input_value("#pg-prom [name=testo]") == "Chiamare il gommista"


def test_bozza_rimette_anche_i_campi_gia_scritti(studio):
    x = studio()
    x.finestra(["data-az", "carica"])
    x.p.fill("#st-car-form [name=descrizione]", "Pastiglie")
    assert x.p.input_value("#st-car-form [name=quantita]") == "1"
    x.p.fill("#st-car-form [name=quantita]", "12")
    x.indietro()
    x.finestra(["data-az", "carica"])
    assert x.p.input_value("#st-car-form [name=descrizione]") == "Pastiglie"
    assert x.p.input_value("#st-car-form [name=quantita]") == "12"          # prima tornava 1 e si caricava 1


def test_una_parola_scritta_fuori_dal_campo_non_apre_niente(studio):
    x = studio("pc")
    x.apri("stock")
    x.p.keyboard.type("aspetta un attimo", delay=60)
    x.p.wait_for_timeout(500)
    assert x.p.url.endswith("/studio")
    assert not x.p.evaluate("() => document.getElementById('st-dlg').open")
    x.p.wait_for_timeout(500)
    x.p.keyboard.press("a")
    x.p.wait_for_function("() => document.getElementById('st-app-form')", timeout=3000)


# ------------------------------------------------------------------ velocità
def test_la_stessa_lettura_insieme_e_una_richiesta_sola(studio):
    x, n = studio(), []
    x.p.route("**/api/studio/magazzino", lambda r: (n.append(1), time.sleep(0.2), r.fulfill(json={"ricambi": [{"id": 1}]})))
    r = x.p.evaluate("""async () => { const u = '/api/studio/magazzino', [a, b] = await Promise.all([Studio.api(u), Studio.api(u)]); a.ricambi.push(2); return [a.ricambi.length, b.ricambi.length]; }""")
    assert len(n) == 1 and r == [2, 1]                                     # e chi la riceve non tocca i dati dell'altro
    x.p.evaluate("async () => { await Studio.api('/api/studio/magazzino'); }")
    assert len(n) == 2


def test_stock_e_occasioni_con_200_auto_non_misurano_tutto(studio):
    x, quante = studio(), {}
    x.p.wait_for_timeout(1500)
    for t in ("stock", "auto"):
        x.p.evaluate("() => { window.__mis = 0; }")
        x.apri(t, 1800)
        quante[t] = x.p.evaluate("() => window.__mis")
    assert max(quante.values()) < 400, quante                              # prima: più di mille misure a ogni disegno e a ogni scorrimento
    assert x.p.evaluate("() => document.querySelectorAll('.sa-card').length") <= 24          # 28/12: a gruppi, non più content-visibility (vuoti su iPhone)
