"""25/12: ogni sezione di Studio, sulla pagina che vede il titolare (server vero, Postgres vero, dati di prova), su telefoni,
tablet e computer. In ogni sezione: nessun errore JavaScript, nessuna risposta 500, niente scorrimento di lato, niente
«undefined»/«NaN» scritti, testo leggibile (contrasto AA), tasti abbastanza grandi per le dita, la sezione non resta vuota.
Sostituisce i giri nel browser scritti per il design vecchio (studio_argento), che dal 23/12 non apre più nessuno."""
from __future__ import annotations

import socket
import threading
import time

import pytest
from starlette.testclient import TestClient

from tests import test_ondata4_comodita_finale as V

SCHERMI = {"tel_320": {"viewport": {"width": 320, "height": 640}, "is_mobile": True, "has_touch": True},
           "tel_390": {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True},
           "tel_scuro": {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True, "color_scheme": "dark"},
           "tablet": {"viewport": {"width": 820, "height": 1180}, "is_mobile": True, "has_touch": True},
           "pc": {"viewport": {"width": 1366, "height": 800}},
           "pc_grande": {"viewport": {"width": 1920, "height": 1080}}}

# il menu a sinistra del computer è scuro grazie a uno sfondo sfumato che la misura del contrasto non legge: si guarda la sezione
CONTRASTO = V.CONTRASTO.replace(", #st-tabs *, #st-fratelli *", "")

GUARDA = r"""
() => {
  const p = document.getElementById("st-pannello"), de = document.documentElement, vis = e => !!(e.offsetWidth || e.offsetHeight) && getComputedStyle(e).visibility !== "hidden";
  const testo = p.innerText.trim(), W = de.clientWidth;
  const dentroScorrevole = e => { for (let x = e.parentElement; x && x !== document.body; x = x.parentElement) if (/(auto|scroll|hidden|clip)/.test(getComputedStyle(x).overflowX)) return true; return false; };
  return {sw: de.scrollWidth - W, testo: testo.length,
    brutti: (testo.match(/undefined|\bNaN\b|\[object Object\]|\bnull\b|Infinity/g) || []),
    guasto: /non si carica|problema tecnico|qualcosa è andato storto/i.test(testo) ? testo.slice(0, 200) : "",
    piccoli: [...p.querySelectorAll("button, a.st-btn, select, input:not([type=checkbox]):not([type=radio]):not([type=hidden]):not([type=file])")].filter(vis)
      .filter(b => { const r = b.getBoundingClientRect(); return r.height < 36 && !b.closest("[aria-hidden=true]"); })
      .map(b => (b.textContent.trim() || b.getAttribute("aria-label") || b.name || b.id).slice(0, 30) + " " + Math.round(b.getBoundingClientRect().height)),
    fuori: [...p.querySelectorAll("button, input, select, h2, h3")].filter(vis).filter(b => { const r = b.getBoundingClientRect(); return (r.right > W + 1 || r.left < -1) && !dentroScorrevole(b); })
      .map(b => (b.textContent.trim() || b.name || b.id).slice(0, 30))};
}
"""


@pytest.fixture(scope="module")
def giro():
    pw = pytest.importorskip("playwright.sync_api")
    db = V._db()
    if db is None:
        pytest.skip("Postgres vero non disponibile (tests/pg_vero)")
    import uvicorn
    prima = (V.A.connect, V.A.richiede)
    app = V._app(db)
    V._semina(db, TestClient(app))
    db.execute("DELETE FROM studio_su_misura WHERE dealer_id=1")
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    porta = s.getsockname()[1]
    s.close()
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=porta, log_level="error"))
    th = threading.Thread(target=srv.run, daemon=True)
    th.start()
    out = {}
    try:
        for _ in range(100):
            if srv.started:
                break
            time.sleep(0.1)
        with pw.sync_playwright() as p:
            try:
                br = p.chromium.launch()
            except Exception as e:
                pytest.skip(f"Chromium non disponibile: {e}")
            for nome, opz in SCHERMI.items():
                ctx = br.new_context(**opz, locale="it-IT")
                ctx.add_init_script("localStorage.setItem('scovo.token', JSON.stringify('x'));localStorage.setItem('scovo.studio.ascolto', JSON.stringify('tocco'));"
                                    "localStorage.setItem('scovo.studio.benvenuto', '1');localStorage.setItem('scovo.studio.checklist_via', '1');")
                pg = ctx.new_page()
                err, cinquecento = [], []
                pg.on("pageerror", lambda e, err=err: err.append(str(e)[:200]))
                pg.on("response", lambda r, c=cinquecento: c.append(f"{r.status} {r.url.split('/', 3)[-1][:90]}") if r.status >= 500 else None)
                if nome == "tel_390":                     # rete lenta: chi tocca Conti mentre la pagina parte deve restarci
                    pg.route("**/api/studio/info", lambda r: (time.sleep(1.5), r.continue_())[1])
                    pg.goto(f"http://127.0.0.1:{porta}/studio")
                    pg.wait_for_function("() => document.querySelector('#st-tabs [data-tab=conti]')", timeout=30000)
                    pg.evaluate("() => document.querySelector('#st-tabs [data-tab=conti]').click()")
                    pg.wait_for_timeout(5000)
                    out["tocco_presto"] = pg.evaluate("() => document.getElementById('st-pannello').dataset.tab")
                    pg.unroute("**/api/studio/info")
                pg.goto(f"http://127.0.0.1:{porta}/studio")
                pg.wait_for_function("() => document.querySelectorAll('#st-tabs [data-tab]').length > 10 && window.Studio", timeout=30000)
                pg.wait_for_timeout(1200)
                sezioni = pg.evaluate("() => [...new Set([...document.querySelectorAll('#st-tabs [data-tab]')].map(b => b.dataset.tab))]")
                r = {}
                for t in sezioni:
                    err.clear()
                    cinquecento.clear()
                    x = {"aperta": True}
                    try:
                        pg.evaluate("t => document.querySelector(`#st-tabs [data-tab=\"${t}\"]`).click()", t)
                        pg.wait_for_function("t => { const p = document.getElementById('st-pannello'); return p.dataset.tab === t && !p.hasAttribute('aria-busy'); }", arg=t, timeout=20000)
                        pg.wait_for_timeout(700)
                    except Exception as e:
                        x["aperta"] = str(e)[:200]
                    x.update(pg.evaluate(GUARDA), contrasto=pg.evaluate(CONTRASTO), errori=list(err), cinquecento=list(cinquecento))
                    r[t] = x
                out[nome] = r
                ctx.close()
            br.close()
    finally:
        srv.should_exit = True
        th.join(timeout=10)
        V.A.connect, V.A.richiede = prima
    return out


def _male(giro, schermo, prendi):
    return {t: prendi(x) for t, x in giro[schermo].items() if prendi(x)}


@pytest.mark.parametrize("schermo", list(SCHERMI))
def test_ogni_sezione_si_apre_senza_errori(giro, schermo):
    assert len(giro[schermo]) >= 20, list(giro[schermo])
    assert not _male(giro, schermo, lambda x: x["aperta"] is not True and x["aperta"])
    assert not _male(giro, schermo, lambda x: x["errori"] + x["cinquecento"])
    assert not _male(giro, schermo, lambda x: x["guasto"])
    assert not _male(giro, schermo, lambda x: x["testo"] < 20 and x["testo"] + 1)


@pytest.mark.parametrize("schermo", list(SCHERMI))
def test_niente_parole_rotte(giro, schermo):
    assert not _male(giro, schermo, lambda x: x["brutti"])


@pytest.mark.parametrize("schermo", list(SCHERMI))
def test_niente_fuori_dallo_schermo(giro, schermo):
    assert not _male(giro, schermo, lambda x: x["fuori"] or (x["sw"] > 0 and x["sw"]))


@pytest.mark.parametrize("schermo", list(SCHERMI))
def test_testo_leggibile(giro, schermo):
    assert not _male(giro, schermo, lambda x: x["contrasto"][:6])


@pytest.mark.parametrize("schermo", ["tel_320", "tel_390", "tablet"])
def test_tasti_per_le_dita(giro, schermo):
    assert not _male(giro, schermo, lambda x: x["piccoli"][:8])


def test_tocco_mentre_la_pagina_parte_non_si_perde(giro):
    assert giro["tocco_presto"] == "conti"
