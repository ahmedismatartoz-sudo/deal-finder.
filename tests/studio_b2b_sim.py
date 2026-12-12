"""Prova dal vivo della scheda "Commercianti" (modulo b2b): app vera (rotte di Studio), Postgres vero temporaneo
(tests/pg_vero), dati finti realistici, Playwright a 390x844 (telefono) e 1366x800 (PC). Le email non partono
davvero (B2B.INVIA finto). Uso:  python tests/studio_b2b_sim.py <cartella_screenshot>   -> stampa JSON {ok, errori}."""
from __future__ import annotations

import io
import json
import os
import socket
import sys
import threading
import time

os.environ.setdefault("SECRET_KEY", "prova-b2b-sim")
os.environ["PUBLIC_URL"] = "http://127.0.0.1:8765"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from starlette.applications import Starlette          # noqa: E402
from starlette.routing import Mount, Route             # noqa: E402
from starlette.staticfiles import StaticFiles          # noqa: E402

from dealfinder.web import app as A                    # noqa: E402
from dealfinder.web import gestionale as G             # noqa: E402
from dealfinder.web import studio_api as SA            # noqa: E402
from dealfinder.web import studio_b2b as B             # noqa: E402
from tests import test_studio_comodo_b2b as T          # noqa: E402

PORTA = 8765


def _jpeg(colore) -> bytes:
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (640, 480), colore)
    d = ImageDraw.Draw(im)
    d.rectangle((120, 220, 520, 330), fill=(40, 40, 48))
    d.ellipse((160, 300, 240, 380), fill=(20, 20, 20))
    d.ellipse((400, 300, 480, 380), fill=(20, 20, 20))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=70)
    return b.getvalue()


def _apri_commercianti(pg):
    """Unione 12/12: sul telefono la sezione sta sotto «Altro» (le sezioni sono più di 20)."""
    tab = pg.locator('#st-tabs [data-tab="commercianti"]').first
    if tab.is_visible():
        tab.click()
    else:
        pg.locator("#st-tabs [data-altro]").click()
        pg.locator('#st-altro [data-tab="commercianti"]').click()


def dati(db):
    T._pulisci(db)
    db.execute("INSERT INTO gestionale_saloni (dealer_id, slug, nome, indirizzo, comune, provincia, telefono) VALUES "
               "(1,'wrc-auto','WRC Auto','Viale Italia 100','Sesto San Giovanni','MI','02 1234567') ON CONFLICT DO NOTHING")
    golf = T._auto(db, prezzo=13900, comprata=11000, giorni=72)
    panda = T._auto(db, marca="Fiat", modello="Panda", prezzo=7400, comprata=5600, giorni=64)
    T._auto(db, marca="Toyota", modello="Yaris", prezzo=11900, comprata=9000, giorni=12)
    for aid, col in ((golf, (90, 110, 140)), (panda, (170, 60, 50))):
        db.execute("DELETE FROM gestionale_foto WHERE auto_id=%s", (aid,))
        for i in range(3):
            db.execute("INSERT INTO gestionale_foto (auto_id, posizione, contenuto) VALUES (%s,%s,%s)",
                       (aid, i, _jpeg(tuple(min(255, c + 25 * i) for c in col))))
    T._commercianti(db, 4)
    nomi = ["Autosalone Brianza", "Usato Sicuro Monza", "Car Point Cinisello", "Auto Martesana"]
    for i, n in enumerate(nomi):
        db.execute("UPDATE lead_contatti SET nome=%s WHERE dominio=%s", (n, f"auto{i}.it"))
    return golf, panda


def server(db):
    A.connect = lambda: db
    A.richiede = lambda request, permesso: {"id": 1, "role": "commerciante", "email": "titolare@wrcauto.it"}
    rotte = list(SA.ROTTE) + [Route("/salone-foto/{id:int}.jpg", G.foto_pubblica),
                              Mount("/static", StaticFiles(directory=str(A.STATIC)))]
    app = Starlette(routes=rotte, exception_handlers={A.HTTPError: A.http_error})
    import uvicorn
    cfg = uvicorn.Config(app, host="127.0.0.1", port=PORTA, log_level="warning")
    s = uvicorn.Server(cfg)
    threading.Thread(target=s.run, daemon=True).start()
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", PORTA), 0.2).close()
            return s
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("server non partito")


def prova(cartella: str) -> dict:
    os.makedirs(cartella, exist_ok=True)
    db = T._db()
    if db is None:
        return {"ok": True, "saltato": "niente Postgres"}
    golf, _panda = dati(db)
    inviate = []
    B.INVIA = lambda a, ogg, h, t, stop, rt, nome: inviate.append(a) or True
    prima = __import__("dealfinder.web.studio_dati", fromlist=["ora"])
    from datetime import datetime
    prima.ora = lambda: datetime(2026, 12, 14, 10, 0, tzinfo=prima.ROMA)        # di giorno: le email possono partire
    s = server(db)
    errori = []
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        for nome, vp in (("pc", {"width": 1366, "height": 800}), ("telefono", {"width": 390, "height": 844})):
            ctx = br.new_context(viewport=vp, locale="it-IT", is_mobile=nome == "telefono", has_touch=nome == "telefono")
            ctx.add_init_script("try{localStorage.setItem('scovo.token', JSON.stringify('t'));"
                               # unione 12/12: niente «Tocca ovunque» né giornata (jarvis-presente) in questa prova
                               "localStorage.setItem('scovo.studio.ascolto', JSON.stringify('tocco'));"
                               "const d = new Date(); localStorage.setItem('scovo.studio.giornata', JSON.stringify(d.getFullYear() + '-' + "
                               "String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0')))}catch(e){}")
            pg = ctx.new_page()
            pg.on("pageerror", lambda e, n=nome: errori.append(f"{n}: errore js {e}"))
            pg.goto(f"http://127.0.0.1:{PORTA}/studio", wait_until="domcontentloaded")
            pg.wait_for_timeout(1200)
            tab = pg.locator('#st-tabs [data-tab="commercianti"]')
            if not tab.count():
                errori.append(f"{nome}: manca la scheda Commercianti")
                continue
            _apri_commercianti(pg)
            pg.wait_for_selector("[data-b2b-proponi]", timeout=8000)
            larg = pg.evaluate("document.documentElement.scrollWidth - innerWidth")
            if larg > 1:
                errori.append(f"{nome}: scorre di lato di {larg}px")
            pg.screenshot(path=f"{cartella}/b2b_{nome}_1_ferme.png", full_page=False)
            pg.locator(".st-riga", has_text="Golf").locator("[data-b2b-proponi]").first.click()
            pg.wait_for_selector(".b2b-prop", timeout=15000)
            pg.locator(".b2b-prop").scroll_into_view_if_needed()
            pg.wait_for_timeout(400)
            pg.screenshot(path=f"{cartella}/b2b_{nome}_2_proposta.png", full_page=False)
            testo = pg.locator(".b2b-prop").inner_text()
            for atteso in ("12.500", "1.500", "Auto Rossi", "cerca Volkswagen Golf", "km"):
                if atteso not in testo:
                    errori.append(f"{nome}: nella proposta manca «{atteso}»")
            if inviate:
                errori.append(f"{nome}: email partite prima del sì")
            if nome == "telefono":
                pg.locator("[data-b2b-manda]").click()
                pg.wait_for_selector("[data-b2b-si]", timeout=8000)
                pg.locator(".st-azione").scroll_into_view_if_needed()
                pg.screenshot(path=f"{cartella}/b2b_{nome}_3_conferma.png", full_page=False)
                if inviate:
                    errori.append("email partite prima del sì (conferma mostrata)")
                pg.locator("[data-b2b-si]").click()
                pg.wait_for_timeout(1500)
                if len(inviate) < 5:
                    errori.append(f"dopo il sì partite solo {len(inviate)} email")
                pg.screenshot(path=f"{cartella}/b2b_{nome}_4_fatto.png", full_page=False)
                # il commerciante apre la scheda riservata e preme "Mi interessa" con un'offerta
                d = db.execute("SELECT d.id, p.chiave FROM studio_b2b_destinatari d JOIN studio_b2b_proposte p ON "
                               "p.id=d.proposta_id WHERE d.nome='Auto Rossi' AND d.stato='inviata' ORDER BY d.id DESC").fetchone()
                pub = ctx.new_page()
                pub.goto(f"http://127.0.0.1:{PORTA}/studio/b2b/{B.token(d['id'], d['chiave'])}")
                pub.wait_for_timeout(500)
                pub.screenshot(path=f"{cartella}/b2b_{nome}_5_scheda_commerciante.png", full_page=True)
                pub.fill("input[name=offerta]", "12000")
                pub.click("button[type=submit]")
                pub.wait_for_timeout(600)
                if "Offerta ricevuta" not in pub.content():
                    errori.append("la scheda riservata non conferma l'offerta")
                if not db.execute("SELECT count(*) AS n FROM studio_trattative").fetchone()["n"]:
                    errori.append("nessuna trattativa nel CRM dopo Mi interessa")
                pg.reload(wait_until="domcontentloaded")
                pg.wait_for_timeout(1000)
                _apri_commercianti(pg)
                pg.wait_for_selector("[data-b2b-vendi]", timeout=8000)
                pg.locator("[data-b2b-vendi]").first.scroll_into_view_if_needed()
                pg.screenshot(path=f"{cartella}/b2b_{nome}_6_risposte.png", full_page=False)
            ctx.close()
        br.close()
    s.should_exit = True
    time.sleep(1.5)                       # il server si ferma prima di Postgres (atexit di pg_vero)
    return {"ok": not errori, "errori": errori, "email_finte": len(inviate)}


if __name__ == "__main__":
    print(json.dumps(prova(sys.argv[1] if len(sys.argv) > 1 else "/tmp/b2b_sim"), ensure_ascii=False))
