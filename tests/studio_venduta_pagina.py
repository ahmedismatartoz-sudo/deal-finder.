"""02/01/2027: la finestra «Venduta» nella pagina vera (Studio e gestionale), a 390, 768 e 1440 px, con Carmove finto. Nomi e prezzi inventati.
Uso: python -m tests.studio_venduta_pagina <cartella delle foto>"""
import sys
from types import SimpleNamespace

from playwright.sync_api import sync_playwright

from dealfinder.web import contratto_voci as CV
from dealfinder.web import studio_browser as B
from dealfinder.web import studio_collegato as CO
from dealfinder.web import studio_dati as D
from tests.ondata4_giornata_sim import Giornata
from tests.ondata4_giornata_wrc import OROLOGIO, Prova

CARTELLA = sys.argv[1] if len(sys.argv) > 1 else "/tmp"
LISTINO = "Messa su strada 111\nGaranzia 12 mesi 210 €\nGaranzia 24 mesi 330\nGaranzia 36 mesi 440,50\nGaranzia 60 mesi: € 1.190\nCambio automatico 55\n4x4 44\nsolo testo"
TAGLIE = {"390": {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True, "device_scale_factor": 2}, "768": {"viewport": {"width": 768, "height": 1024}},
          "1440": {"viewport": {"width": 1440, "height": 900}}}
ris, lavori = [], []


def ok(n, c, x=""):
    ris.append(bool(c))
    print("OK " if c else "NO ", n, "" if c else str(x)[:600], flush=True)


def parti(conn, did, obiettivo, sito, automatico, richiesto=None, preautorizzato=False, **k):
    c = SimpleNamespace(id=f"p{len(lavori) + 1}", dealer_id=did, stato="in_corso", adesso_fa="Cerco l'auto nell'elenco", toccato=False, cliccati=0, premuti=0, domanda=None, conferma=None, esito="", motivo="", carmove=None)
    c.finito = lambda: c.stato in ("finito", "fermato")
    lavori.append(c)
    return c, "", ""


# quello che non deve succedere in una finestra: testo che esce, tasti piccoli, scorrimento di lato
MISURE = """() => { const d = document.querySelector('dialog.sv'), r = d.getBoundingClientRect(), out = [];
  if (r.left < -1 || r.right > innerWidth + 1 || r.top < -1 || r.bottom > innerHeight + 1) out.push('finestra fuori: ' + [r.left, r.top, r.right, r.bottom].map(Math.round));
  const b = d.querySelector('.sv-body'); if (b.scrollWidth > b.clientWidth + 1) out.push('scorre di lato');
  for (const x of d.querySelectorAll('button,input,select')) { const q = x.getBoundingClientRect(); if (q.width && (q.height < 43.5 || q.width < 43.5)) out.push('piccolo: ' + (x.textContent || x.dataset.campo || x.id).trim().slice(0, 30) + ' ' + Math.round(q.width) + 'x' + Math.round(q.height)); if (q.width && x.scrollWidth > x.clientWidth + 2 && x.tagName === 'BUTTON') out.push('testo tagliato: ' + x.textContent.trim().slice(0, 30)); }
  return out; }"""

p = Prova()
assert p.avvia()
try:
    db = p.conn.una()
    B._parti, B.prontezza, B.compito = parti, lambda c, d: {"stato": "pronta"}, lambda i: next((x for x in lavori if x.id == i), None)
    B.ferma = lambda did, cid=None, da="": setattr(B.compito(cid), "stato", "fermato") or {"ok": True}
    CO._salva(db, 1, {"carmove": True, "dal": "2026-01-01T00:00:00+01:00"})
    D.cliente(db, 1, "Franco Colombo Prova", "3331112223")
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path="/usr/bin/google-chrome")
        g = Giornata(p, CARTELLA, br, video=False)
        for nome, tipo in [(k, v) for k, v in TAGLIE.items() if len(sys.argv) < 3 or k in sys.argv[2:]]:
            d = g.nuovo("t" + nome, tipo, {"studio.giornata": OROLOGIO().date().isoformat(), "studio.ascolto": "tocco"})
            pg = d.page
            foto = lambda x, pg=pg, nome=nome: pg.screenshot(path=f"{CARTELLA}/{nome}_{x}.png")      # noqa: E731
            misura = lambda x, pg=pg, nome=nome: ok(f"{nome} {x}: niente fuori posto", not pg.evaluate(MISURE), pg.evaluate(MISURE))      # noqa: E731
            premi = lambda s, pg=pg, d=d: (pg.locator(s).first.scroll_into_view_if_needed(), pg.locator(s).first.tap() if d.ctx.pages and nome == "390" else pg.locator(s).first.click())      # noqa: E731
            db.execute("UPDATE studio_impostazioni SET contratto_voci=NULL, collegamento=NULL WHERE dealer_id=1")
            a = dict(db.execute("SELECT id, modello, prezzo FROM gestionale_auto WHERE dealer_id=1 AND stato='in_vendita' ORDER BY id DESC LIMIT 1").fetchone())
            d.apri()
            pg.evaluate("() => vaiA('stock')")
            pg.wait_for_selector(f'[data-pg-auto="{a["id"]}"]')
            pg.wait_for_timeout(700)
            pg.locator(f'[data-pg-auto="{a["id"]}"] [data-pg-apri="venduta"]').first.evaluate("b => b.click()")
            pg.wait_for_selector("dialog.sv[open] #sv-totale")
            pg.wait_for_timeout(400)
            foto("1_listino_vuoto"), misura("prima volta")
            ok(nome + ": dice che il listino è vuoto", "Si fa una volta sola" in pg.inner_text("dialog.sv"))
            ok(nome + ": Carmove non collegato si vede prima di confermare", "non lo apro" in pg.inner_text("#sv-carmove"))
            pg.locator("#sv-carmove").scroll_into_view_if_needed()
            foto("1b_collega"), misura("collega Carmove")
            premi('#sv-carmove [data-sv="c-collega"]')
            pg.wait_for_function("() => document.querySelector('#sv-carmove').textContent.includes('Alla conferma apro Carmove')", timeout=5000)
            ok(nome + ": collegato dal tasto", CO.leggi(db, 1).get("carmove") is True)
            premi('[data-sv="listino"]')
            pg.fill("#sv-inc", LISTINO)
            premi('[data-sv="l-leggi"]')
            pg.wait_for_selector('[data-sv="l-salva"]')
            ok(nome + ": righe lette e non salvate", "solo testo" in pg.inner_text("#sv-letto") and not CV.leggi(db, 1)["voci"])
            premi('[data-sv="l-lettosempre"]')
            pg.wait_for_timeout(200)
            foto("2_incolla"), misura("incolla")
            premi('[data-sv="l-salva"]')
            pg.wait_for_selector(".sv-riga[data-i]")
            pg.wait_for_timeout(200)
            foto("3_listino"), misura("listino")
            ok(nome + ": listino salvato", len(CV.leggi(db, 1)["voci"]) == 7 and CV.leggi(db, 1)["voci"][0].get("sempre"))
            premi('[data-sv="indietro"]')
            pg.wait_for_selector("#sv-gar")
            tot = lambda pg=pg: pg.inner_text("#sv-totale")                                # noqa: E731
            pg.fill('[data-campo="prezzo"]', "9800")
            premi('[data-sv="garanzia"][data-nome="Garanzia 36 mesi"]')
            pg.wait_for_function("() => document.querySelector('#sv-totale').textContent.includes('10.351,50')", timeout=5000)
            premi('[data-sv="opzione"][data-nome="4x4"]')
            pg.fill('[data-campo="caparra"]', "500")
            pg.wait_for_function("() => document.querySelector('#sv-saldo').textContent.includes('9.895,50')", timeout=5000)
            ok(nome + ": totale con garanzia, 4x4 e messa su strada", "10.395,50" in tot(), tot())
            pg.fill('[data-campo="sconto"]', "99999")
            pg.wait_for_function("() => document.querySelector('.sv-male').textContent.includes('sconto')", timeout=5000)
            ok(nome + ": conti che non tornano fermano la conferma", pg.locator('[data-sv="conferma"]').is_disabled())
            foto("4_errore")
            pg.fill('[data-campo="sconto"]', "")
            pg.wait_for_function("() => !document.querySelector('.sv-male').textContent && !document.querySelector('.sv-conta')", timeout=5000)
            premi('[data-sv="conferma"]')
            pg.wait_for_timeout(300)
            ok(nome + ": senza cliente lo chiede", "a chi la vendi" in pg.inner_text(".sv-male") and db.execute("SELECT stato FROM gestionale_auto WHERE id=%s", (a["id"],)).fetchone()["stato"] == "in_vendita")
            pg.fill("#sv-q", "Colombo Prova")
            pg.wait_for_selector('[data-sv="cliente"]')
            foto("5_cliente")
            premi('[data-sv="cliente"]')
            pg.wait_for_selector(".sv-chi")
            pg.wait_for_function("() => !document.querySelector('.sv-conta')", timeout=5000)
            ok(nome + ": cambiando cliente restano prezzo, garanzia e caparra", "10.395,50" in tot() and pg.input_value('[data-campo="caparra"]') == "500", tot())
            pg.evaluate("() => { document.querySelector('.sv-body').scrollTop = 0; }")
            pg.wait_for_timeout(250)
            foto("6_pronta"), misura("pronta")
            pg.evaluate("() => { const b = document.querySelector('.sv-body'); b.scrollTop = b.scrollHeight; }")
            pg.wait_for_timeout(250)
            foto("7_in_fondo")
            n = len(lavori)
            premi('[data-sv="conferma"]')
            pg.wait_for_selector(".sv-foglio")
            pg.wait_for_timeout(300)
            r = dict(db.execute("SELECT stato, venduta_a FROM gestionale_auto WHERE id=%s", (a["id"],)).fetchone())
            t = pg.inner_text("dialog.sv")
            ok(nome + ": venduta, contratto aperto, Carmove partito", r == {"stato": "venduta", "venduta_a": 10396} and len(lavori) == n + 1 and "Franco Colombo Prova" in t and "Sono su Carmove" in t and "€ 10.395,50" in t, (r, len(lavori) - n, t[:300]))
            foto("8_passi"), misura("passi")
            lavori[-1].stato = "attesa_utente"
            lavori[-1].domanda = {"domanda": "Entra su Carmove nella scheda «Jarvis» del tuo Chrome."}
            pg.wait_for_function("() => document.querySelector('.sv-passi').textContent.includes('bisogno di te')", timeout=12000)
            lavori[-1].toccato = True
            premi('[data-sv="sbagliato"]')
            pg.wait_for_timeout(150)
            premi("[data-conferma-sbaglio]")
            pg.wait_for_function("() => document.querySelector('dialog.sv').textContent.includes('ancora venduta')", timeout=8000)
            pg.wait_for_timeout(250)
            foto("9_sbagliato"), misura("sbagliato")
            ok(nome + ": annullata, e propone Carmove", db.execute("SELECT stato FROM gestionale_auto WHERE id=%s", (a["id"],)).fetchone()["stato"] == "in_vendita" and pg.locator('[data-sv="c-rimetti"]').is_visible())
            premi('[data-sv="c-rimetti"]')
            pg.wait_for_function("() => /Sono su Carmove/.test(document.querySelector('.sv-passi').textContent)", timeout=8000)
            premi('[data-sv="chiudi"]')
            db.execute("UPDATE gestionale_auto SET carmove=NULL WHERE id=%s", (a["id"],))
            # prezzo: dal modulo di sempre, poi i passi
            pg.wait_for_selector(f'[data-pg-auto="{a["id"]}"]')
            pg.wait_for_timeout(600)
            pg.locator(f'[data-pg-auto="{a["id"]}"] [data-pg-apri="prezzo"]').first.evaluate("b => b.click()")
            pg.fill(".pg-form input", str(int(a["prezzo"]) + 100))
            pg.locator(".pg-form button[type=submit]").evaluate("b => b.click()")
            pg.wait_for_selector("dialog.sv[open] .sv-passi", timeout=10000)
            pg.wait_for_timeout(300)
            ok(nome + ": prezzo cambiato, passi di Carmove", "prezzo cambiato" in pg.inner_text("dialog.sv").lower() and "Sono su Carmove" in pg.inner_text("dialog.sv"))
            foto("10_prezzo"), misura("prezzo")
            premi('[data-sv="chiudi"]')
            db.execute("UPDATE gestionale_auto SET carmove_prezzo=NULL WHERE id=%s", (a["id"],))
            # la stessa finestra dal gestionale
            pg.goto(g.url + "/gestionale")
            pg.wait_for_selector(f'#gs-auto-{a["id"]}')
            b = pg.locator(f'#gs-auto-{a["id"]} [data-act="venduta"], #gs-auto-{a["id"]} [data-act="gsc-togli"]').first
            pg.wait_for_timeout(1500)                                                      # la pagina rifà l'elenco mentre arrivano i prezzi di mercato
            b.scroll_into_view_if_needed()
            b.tap() if nome == "390" else b.click()                                        # un tocco vero
            try:
                pg.wait_for_selector("dialog.sv[open] #sv-totale", timeout=8000)
            except Exception:
                print(pg.evaluate("() => [typeof SkovoVenduta, document.getElementById('gs-toast').textContent, document.querySelector('dialog.sv') && document.querySelector('dialog.sv').outerHTML.slice(0, 400)]"), b.get_attribute("data-act"), d.errori, flush=True)
                raise
            pg.wait_for_timeout(400)
            foto("11_gestionale"), misura("gestionale")
            pg.fill('[data-campo="prezzo"]', "7000")
            pg.wait_for_function("() => document.querySelector('#sv-totale').textContent.includes('7.111')", timeout=5000)
            premi('[data-sv="senza"]')
            pg.wait_for_selector(".sv-passi")
            r = dict(db.execute("SELECT stato, venduta_a FROM gestionale_auto WHERE id=%s", (a["id"],)).fetchone())
            ok(nome + ": dal gestionale, senza contratto con un tocco", r == {"stato": "venduta", "venduta_a": 7000}, r)
            foto("12_senza")
            ok(nome + ": nessun errore di pagina", not d.errori, d.errori)
            db.execute("UPDATE gestionale_auto SET carmove=NULL WHERE id=%s", (a["id"],))
            d.ctx.close()
        br.close()
finally:
    p.ferma()
print(f"{sum(ris)}/{len(ris)}")
sys.exit(0 if all(ris) else 1)
