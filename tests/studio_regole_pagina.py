"""01/01: regole dei tasti, soldi nello Stock e ritorno dalla banca nella pagina vera, computer e telefono. Uso: python -m tests.studio_regole_pagina <cartella>"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.ondata4_giornata_sim import PC, TEL, Giornata
from tests.ondata4_giornata_wrc import OROLOGIO, Prova
from dealfinder.web import studio_regole as R, studio_incassi as I
from playwright.sync_api import sync_playwright
p = Prova(); assert p.avvia()
CARTELLA = sys.argv[1] if len(sys.argv) > 1 else "/tmp"
ris = []
def ok(n, c, x=""): ris.append((n, bool(c), str(x)[:160])); print("OK " if c else "NO ", n, (len(x) if hasattr(x,"__len__") else "", str(x)[:700]) if not c else "", flush=True)
try:
    db = p.conn.una(); U = {"id": 1}
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path="/usr/bin/google-chrome"); g = Giornata(p, CARTELLA, br, video=False)
        for nome, tipo in (("pc", PC), ("tel", TEL)):
            d = g.nuovo("titolare_" + nome, tipo, {"studio.giornata": OROLOGIO().date().isoformat(), "studio.ascolto": "tocco"}); pg = d.page
            posta = []; pg.on("request", lambda r, posta=posta: posta.append((r.url.split("/api")[-1], r.post_data or "")) if r.method == "POST" else None)
            detti = lambda posta=posta: [x for x in posta if "Ho premuto" in x[1]]
            err = []; pg.on("pageerror", lambda e, err=err: err.append(str(e)))
            tocca = lambda l: l.tap() if nome == "tel" else l.click()
            auto = dict(db.execute("SELECT id, marca, modello FROM gestionale_auto WHERE dealer_id=1 AND stato='in_vendita' ORDER BY id DESC LIMIT 1").fetchone())
            db.execute("DELETE FROM studio_regole_tasti")
            I.pagamenti_auto(db, U, {"azione": "segna", "id": auto["id"], "importo": 1000, "da": "Rossi"})
            R.regole_tasti(db, U, {"azione": "aggiungi", "tasto": "Venduta", "cosa": "Avvisa Simone", "al_posto": False})
            R.regole_tasti(db, U, {"azione": "aggiungi", "tasto": "Prezzo", "cosa": "Guarda AutoScout24 prima", "al_posto": True})
            d.apri(); d.tab("stock"); pg.wait_for_timeout(900)
            riga = pg.locator(f'[data-pg-auto="{auto["id"]}"]').first; riga.scroll_into_view_if_needed()
            ok(nome + ": incassati si vede nello Stock", "incassati 1.000" in riga.inner_text().lower().replace("\xa0", " "), riga.inner_text())
            pb = riga.locator('[data-pg-apri="prezzo"]'); vb = riga.locator('[data-pg-apri="venduta"]')
            visibili = pb.is_visible()
            premi = lambda b: tocca(b) if b.is_visible() else b.evaluate("b => b.click()")
            pb.evaluate("b => { b.click(); b.click(); }")
            pg.wait_for_timeout(1800)
            ok(nome + ": Prezzo con regola al posto, il modulo normale non si apre", pg.locator(".pg-form-box").count() == 0)
            ok(nome + ": Prezzo con regola al posto, doppio tocco = una richiesta", len(detti()) == 1 and "Guarda AutoScout24" in detti()[0][1] and f"pgAuto={auto['id']}" in detti()[0][1], detti())
            R.regole_tasti(db, U, {"azione": "togli", "tasto": "Prezzo"}); pg.wait_for_timeout(1600)
            d.apri(); d.tab("stock"); pg.wait_for_timeout(700)
            R.regole_tasti(db, U, {"azione": "aggiungi", "tasto": "Prezzo", "cosa": "Guarda AutoScout24 prima"}); pg.evaluate("() => dispatchEvent(new Event('x'))"); d.apri(); d.tab("stock"); pg.wait_for_timeout(700)
            R.regole_tasti(db, U, {"azione": "togli", "tasto": "Prezzo"}); n = len(detti())
            riga = pg.locator(f'[data-pg-auto="{auto["id"]}"]').first; riga.scroll_into_view_if_needed(); premi(riga.locator('[data-pg-apri="prezzo"]')); pg.wait_for_timeout(1200)
            ok(nome + ": regola appena tolta, il tasto torna normale", len(detti()) == n and pg.evaluate("() => [...document.querySelectorAll('form')].some(f => f.offsetParent && /prezzo/i.test(f.innerText + f.outerHTML))"), detti()[n:])
            pg.keyboard.press("Escape"); d.apri(); d.tab("stock"); pg.wait_for_timeout(700)
            riga = pg.locator(f'[data-pg-auto="{auto["id"]}"]').first; riga.scroll_into_view_if_needed(); n = len(detti()); premi(riga.locator('[data-pg-apri="venduta"]')); pg.wait_for_timeout(2200)
            ok(nome + ": Venduta che si aggiunge, prima si compila", len(detti()) == n, detti()[n:])
            pg.screenshot(path=f"{CARTELLA}/{nome}_venduta.png")
            f = pg.evaluate_handle("() => [...document.querySelectorAll('form')].filter(f => f.offsetParent && /vend/i.test(f.innerText))[0]")
            inp = f.as_element().query_selector("input[type=number],input[inputmode]") if f.as_element() else None
            if inp: inp.fill("5000")
            s = f.as_element().query_selector("button[type=submit],button.ok,button:not([type=button])") if f.as_element() else None
            (s.tap() if nome == "tel" else s.click()) if s else None
            pg.wait_for_timeout(900)
            for b in ("Sì", "Conferma", "Segna venduta"):
                x = pg.get_by_role("button", name=b, exact=False)
                if db.execute("SELECT stato FROM gestionale_auto WHERE id=%s", (auto["id"],)).fetchone()["stato"] != "venduta" and x.count() and x.last.is_visible(): tocca(x.last); pg.wait_for_timeout(700)
            pg.wait_for_timeout(2500)
            st = db.execute("SELECT stato FROM gestionale_auto WHERE id=%s", (auto["id"],)).fetchone()["stato"]
            ok(nome + ": venduta salvata e poi Jarvis avvisa", st == "venduta" and len(detti()) == n + 1, (st, detti()[n:]))
            # ritorno dalla banca
            pg.goto(g.url + "/studio?vai=conti&conti=collegato"); pg.wait_for_function("() => !document.querySelector('.st-wait')", timeout=15000); pg.wait_for_timeout(1200)
            ok(nome + ": dopo la banca si apre Conti", pg.evaluate("() => document.getElementById('st-pannello').dataset.tab") == "conti" and "conti=" not in pg.url, pg.url)
            ok(nome + ": nessun errore di pagina", not err, err)
        br.close()
finally: p.ferma()
