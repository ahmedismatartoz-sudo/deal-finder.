"""Skovo Studio, comodità "primo uso": la prima volta con tutto vuoto.

- Oggi vuoto: niente sei "0", ma benvenuto, frasi d'esempio da toccare, "Da dove parto?" e la lista "Da completare";
- guida di 3 passi, saltabile, che non torna (e non si rompe se la memoria del browser non funziona);
- stati vuoti di ogni sezione con cosa fare; errori del server in parole semplici (mai "Errore 500");
- /api/studio/info dice se l'estensione Chrome è attiva (Postgres vero, database vuoto).
Il browser (Playwright + Chromium) e Postgres si saltano se non ci sono."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from dealfinder.web import studio_api

RADICE = Path(__file__).resolve().parent.parent
STATICO = RADICE / "dealfinder/web/static/scovo"
JS = (STATICO / "studio.js").read_text()
CSS = (STATICO / "studio.css").read_text()


# ------------------------------------------------------------------ senza browser
def test_frasi_esempio_e_suggerimenti():
    for f in ("Ricordami alle 17 l'appuntamento", "Mi sono arrivati i ricambi della Panda",
              "Abbassa le auto ferme da 60 giorni", "Cercami una Golf in Germania sotto 15.000"):
        assert JS.count(f) >= 2, f                       # nei suggerimenti dell'assistente e negli esempi della prima volta
    assert '"Lavori aperti"' in JS                       # il chip usato dagli altri test resta


def test_guida_breve_e_memoria_sicura():
    guida = JS[JS.index("const GUIDA = ["):JS.index("function guidaAttiva")]
    assert guida.count('["') == 3                        # massimo 3 passi
    assert 'mem.set("studio.benvenuto", 1)' in JS and "S.guidaVista = true" in JS
    m = re.search(r"const mem = \{(.*?)\n\};", JS, re.S).group(1)
    assert m.count("try {") == 2 and m.count("catch (e)") == 2   # leggere e scrivere la memoria non rompe mai la pagina
    assert "Salta la guida" in JS


def test_niente_codici_di_errore():
    assert '"Errore " + res.status' not in JS
    assert "toast(err.message)" not in JS                # nei gestori principali passa da umano()
    corpo = JS[JS.index("const TECNICO"):JS.index("const umano")]
    node = shutil.which("node")
    if not node:
        return
    prova = corpo + """
const casi = [[500, "Internal Server Error"], [502, null], [404, "Not Found"], [400, "foto non valida (JPEG, PNG o WebP)"],
              [418, "Traceback (most recent call last): KeyError"], [400, "{\\"detail\\": 1}"], [503, "Trascrizione non configurata"],
              [400, "Errore 422 nel campo x"], [409, null], [400, ""]];
console.log(JSON.stringify(casi.map(([s, m]) => msgErrore(s, m))));"""
    out = json.loads(subprocess.run([node, "-e", prova], capture_output=True, text=True, timeout=30).stdout)
    assert out[3] == "foto non valida (JPEG, PNG o WebP)" and out[6] == "Trascrizione non configurata"
    for x in out:
        assert x and not re.search(r"\d{3}|Internal|Traceback|Not Found|Gateway|[{}]", x), x


def test_css_in_blocco_proprio():
    assert "/* comodo-primo-uso:" in CSS and "/* fine comodo-primo-uso */" in CSS
    blocco = CSS[CSS.index("/* comodo-primo-uso:"):]
    for cl in (".st-benv", ".st-esempio", ".st-inizio", ".st-guida", ".st-lista", ".st-vuoto-box"):
        assert cl in blocco, cl


# ------------------------------------------------------------------ Postgres vero: info con database vuoto
def test_info_estensione_database_vuoto():
    from tests import pg_vero
    db = pg_vero.nuovo_db("studio_primo_uso")
    if db is None:
        return
    from dealfinder.web import studio_api as SA
    db.execute("CREATE TABLE dealers (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT, permessi TEXT[] DEFAULT '{auto}')")
    db.execute("INSERT INTO dealers (name, email) VALUES ('WRC Auto', 'wrc@example.it')")
    pg_vero.migra_studio(db)
    out = SA._info(db, 1, {})
    assert out["salone"] == "WRC Auto" and out["estensione"] is False
    assert SA._estensione(None, 1) is False              # niente connessione: niente errore, solo "non attiva"


# ------------------------------------------------------------------ nel browser, con API finte e tutto vuoto
def _playwright():
    try:
        from playwright.sync_api import sync_playwright
        return sync_playwright
    except Exception:
        return None


VUOTO = {
    "/api/studio/info": {"salone": "WRC Auto", "voce": False, "ai": True, "impostazioni": {}, "estensione": False},
    "/api/studio/avvisi": {"avvisi": []}, "/api/studio/briefing": {"risposta": "Buongiorno."},
    "/api/studio/riepilogo": {"data": "12/12/2026", "appuntamenti_oggi": [], "lavori_aperti": 0, "lavori_pronti_da_avvisare": [],
                              "ricambi_sotto_scorta": 0, "auto_in_vendita": 0, "auto_ferme_oltre_60": 0},
    "/api/studio/agenda": {"appuntamenti": []}, "/api/studio/lavori": {"lavori": []},
    "/api/studio/magazzino": {"ricambi": [], "valore": 0, "sotto_scorta": 0}, "/api/studio/ordini": {"ordini": []},
    "/api/studio/stock": {"auto": [], "totale": 0, "valore_vendita": 0, "ferme_oltre_60": 0},
    "/api/studio/conti": {"periodo": "dicembre 2026"},
    "/api/studio/chiedi": {"risposta": "Va bene, te lo ricordo alle 17.", "link": [], "aggiorna": []},
}


def _apri(b, vp, init="", over=None, moduli=(), tocca=True):
    ctx = b.new_context(viewport=vp, locale="it-IT", is_mobile=vp["width"] < 500, has_touch=vp["width"] < 500)
    ctx.add_init_script("try { localStorage.setItem('scovo.token', JSON.stringify('t')); } catch (e) {}" + init)
    dati = {**VUOTO, **(over or {})}
    chieste = []

    def rotta(route):
        u = route.request.url.split("://", 1)[1].split("/", 1)[1]
        path = "/" + u.split("?", 1)[0]
        if path == "/studio":
            tag = "".join(f'<script src="/static/scovo/{m}" defer></script>' for m in moduli)
            html = (STATICO / "studio.html").read_text().replace("__V__", "t").replace("</head>", tag + "</head>", 1)
            html = studio_api.aspetto_nuovo(html)        # 25/12: la pagina che vede il titolare
            return route.fulfill(status=200, content_type="text/html", body=html)
        if path.startswith("/static/scovo/"):
            f = STATICO / Path(path).name
            tipo = "text/css" if f.suffix == ".css" else "application/javascript"
            return route.fulfill(status=200 if f.exists() else 404, content_type=tipo, body=f.read_bytes() if f.exists() else b"")
        if path.startswith("/api/"):
            chieste.append(path)
            x = dati.get(path)
            if isinstance(x, tuple):
                return route.fulfill(status=x[0], content_type="text/html", body=x[1])
            if x is None:
                return route.fulfill(status=404, content_type="application/json", body='{"error": "Not Found"}')
            return route.fulfill(status=200, content_type="application/json", body=json.dumps(x))
        return route.fulfill(status=204, body="")
    ctx.route("**/*", rotta)
    pg = ctx.new_page()
    err = []
    pg.on("pageerror", lambda e: err.append(str(e)))
    pg.goto("http://studio.test/studio")
    pg.wait_for_timeout(700)
    # unione 12/12 (jarvis-presente): alla prima apertura c'è «Tocca ovunque per iniziare» (audio e microfono vogliono
    # un tocco): si tocca come farebbe il titolare; sotto restano benvenuto e guida (il primo giorno niente giornata)
    if tocca and pg.locator("#st-porta").is_visible():
        pg.locator("#st-porta").click()
        pg.wait_for_timeout(400)
    return ctx, pg, err, chieste


TEL, PC = {"width": 390, "height": 844}, {"width": 1366, "height": 800}


def test_tocca_ovunque_poi_benvenuto_e_guida(browser):
    """Unione 12/12: la schermata «Tocca ovunque» convive con il primo uso: dopo il tocco sparisce, sotto ci sono il
    benvenuto e la guida, la giornata non parte da sola il primo giorno e la barra in basso resta libera."""
    ctx, pg, err, _ = _apri(browser, TEL, tocca=False)
    pg.wait_for_timeout(300)
    porta = pg.locator("#st-porta")
    if porta.is_visible():                                    # dipende dal permesso del microfono del browser di prova
        assert "Tocca ovunque" in porta.inner_text() and "Ti dico cosa c'è oggi" not in porta.inner_text()
        porta.click()
        pg.wait_for_timeout(500)
    assert not porta.is_visible() and pg.locator("#st-gio").is_hidden()
    assert pg.locator(".st-benv").is_visible() and pg.locator(".st-guida").is_visible()
    assert pg.locator("#st-tabs").is_visible() and not err, err
    ctx.close()


@pytest.fixture(scope="module")
def browser():
    sp = _playwright()
    if not sp:
        pytest.skip("playwright non disponibile")
    with sp() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:
            pytest.skip(f"chromium non disponibile: {e}")
        yield b
        b.close()


def test_oggi_vuoto_e_guida(browser):
    ctx, pg, err, chieste = _apri(browser, TEL)
    try:
        assert pg.locator(".st-guida").count() == 1 and "1 di 3" in pg.inner_text(".st-guida")
        assert pg.locator("#st-pannello .st-num").count() == 0              # niente "0" il primo giorno
        assert pg.locator(".st-esempio").count() == 4 and pg.locator(".st-inizio").count() == 3
        pg.click("[data-guida=avanti]"); pg.click("[data-guida=avanti]")
        assert "3 di 3" in pg.inner_text(".st-guida")
        pg.click("[data-guida=fine]")
        assert pg.locator(".st-guida").count() == 0
        pg.reload(); pg.wait_for_timeout(600)
        assert pg.locator(".st-guida").count() == 0                         # non riappare
        pg.click(".st-esempio >> nth=0"); pg.wait_for_timeout(500)
        assert "/api/studio/chiedi" in chieste and "ricordo alle 17" in pg.evaluate("document.getElementById('st-chat').textContent")
        assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not err, err
    finally:
        ctx.close()


def test_stati_vuoti_di_ogni_sezione(browser):
    ctx, pg, err, _ = _apri(browser, PC, "localStorage.setItem('scovo.studio.benvenuto', '1');")
    try:
        attese = {"officina": "Accettazione da libretto", "agenda": "0 appuntamenti nei prossimi 7 giorni", "magazzino": "Mi sono arrivati 4 filtri olio",
                  "stock": "Carica un'auto nel gestionale", "germania": "Cercami una Golf", "conti": "I conti si fanno da soli"}
        for tab, testo in attese.items():
            pg.click(f"[data-tab={tab}]"); pg.wait_for_timeout(250)
            t = pg.inner_text("#st-pannello")
            assert testo in t, (tab, t[:300])
            assert not re.search(r"^Nessun\w* \w+\.$", t, re.M), (tab, t)  # mai solo "Nessun dato."
        pg.click("[data-tab=magazzino]"); pg.wait_for_timeout(250)
        assert "Valore a costo" not in pg.inner_text("#st-pannello")
        assert not err, err
    finally:
        ctx.close()


def test_memoria_del_browser_rotta(browser):
    rotta = ("Storage.prototype.getItem = function (k) { if (k === 'scovo.token') return JSON.stringify('t'); throw new Error('no'); };"
             "Storage.prototype.setItem = function () { throw new Error('pieno'); };")
    ctx, pg, err, _ = _apri(browser, TEL, rotta)
    try:
        assert pg.locator(".st-guida").count() == 1
        pg.click("text=Salta la guida")
        pg.click("[data-tab=officina]"); pg.wait_for_timeout(200); pg.click("[data-tab=oggi]"); pg.wait_for_timeout(300)
        assert pg.locator(".st-guida").count() == 0                         # in questa visita non torna
        assert not err, err
    finally:
        ctx.close()


def test_errori_in_parole_semplici(browser):
    ctx, pg, err, _ = _apri(browser, PC, "localStorage.setItem('scovo.studio.benvenuto', '1');",
                            {"/api/studio/magazzino": (500, "<h1>Internal Server Error</h1>"), "/api/studio/stock": (502, "Bad Gateway")})
    try:
        for tab in ("magazzino", "stock"):
            pg.click(f"[data-tab={tab}]"); pg.wait_for_timeout(250)
            t = pg.inner_text("#st-pannello")
            assert "riprova" in t.lower() and not re.search(r"\d{3}|Internal|Gateway|Errore", t), t
            assert pg.locator("[data-riprova]").count() == 1
        assert not err, err
    finally:
        ctx.close()


def test_lista_da_completare(browser):
    over = {"/api/studio/posta/collegamenti": {"gmail": None, "whatsapp": {"indirizzo": "+39333"}, "inoltro": None, "gmail_disponibile": True},
            "/api/studio/notifiche": {"configurate": True, "telefoni": []}}
    ctx, pg, err, _ = _apri(browser, TEL, "localStorage.setItem('scovo.studio.benvenuto', '1');", over,
                            ("studio_posta.js", "studio_notifiche.js"))
    try:
        pg.wait_for_timeout(400)
        t = pg.inner_text(".st-lista")
        assert "Da completare" in t and "1 di 4 fatti" in t, t
        assert pg.locator(".st-lista .fatto").count() == 1                 # WhatsApp collegato
        assert pg.locator(".st-lista [data-posta-gmail]").count() == 1
        pg.click("[data-checklist-via]"); pg.wait_for_timeout(300)
        assert pg.locator(".st-lista").count() == 0
        pg.reload(); pg.wait_for_timeout(600)
        assert pg.locator(".st-lista").count() == 0
        assert not err, err
    finally:
        ctx.close()
