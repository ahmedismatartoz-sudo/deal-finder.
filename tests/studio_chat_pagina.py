"""La Chat di Jarvis nel browser vero (Playwright + Chromium) sull'app vera (tests/ondata4_giornata_wrc.Prova: uvicorn +
Postgres + dati di WRC Auto) con il modello finto a parole (tests/studio_chat_finto.ModelloParole, risposte a pezzi).

Telefono 390x844 (titolare) e PC 1366x800 (con un ALTRO accesso: conversazioni sue). Ogni scena controlla: nessun errore
JavaScript, nessuna risposta 500, niente scorrimento di lato, niente HTML iniettato; screenshot in <cartella>/chat_*.png.

Uso:  python -m tests.studio_chat_pagina <cartella>     -> stampa il JSON dei risultati
"""
from __future__ import annotations

import io
import json
import os
import sys
import time

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RADICE not in sys.path:
    sys.path.insert(0, RADICE)

from tests.ondata4_giornata_sim import PC, TEL, Giornata  # noqa: E402
from tests.ondata4_giornata_wrc import OROLOGIO, Prova, jpeg, libretto_jpeg  # noqa: E402


def _xlsx() -> bytes:
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Listino"
    for r in [["Codice", "Descrizione", "Prezzo", "Costo"], ["FO-123", "Filtro olio", 14.0, 5], ["PA-77", "Pastiglie anteriori", 70, 30],
              ["OL-530", "Olio 5W30 1L", 11, 6], ["XX-9", "Tergicristallo", 18, 7]]:
        ws.append(r)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def _fattura() -> bytes:
    from tests.test_studio_crm import corpo, fattura_xml
    return fattura_xml(corpo(numero="GS/2026/881", data_="2026-12-10"), fornitore="Gomme Sud S.r.l.", piva="02345678906").encode()


def _pezzo_jpeg() -> bytes:
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (800, 600), (120, 120, 125))
    d = ImageDraw.Draw(im)
    d.ellipse((150, 100, 650, 550), fill=(80, 80, 85))
    d.ellipse((330, 280, 470, 420), fill=(40, 40, 40))
    d.rectangle((560, 200, 640, 420), fill=(170, 60, 40))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=80)
    return b.getvalue()


class Scena:
    def __init__(self, g: Giornata, d, nome: str):
        self.g, self.d, self.nome = g, d, nome
        self.r = {"scena": nome, "problemi": [], "controlli": {}}
        self.js0 = len(d.errori)
        self.req0 = len(g.prova.registro.richieste)

    def vero(self, cond, msg):
        if not cond:
            self.r["problemi"].append(msg)

    def chiudi(self, foto=None):
        p = self.d.page
        try:
            s = p.evaluate("() => Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - window.innerWidth")
            if s > 1:
                self.r["problemi"].append(f"la pagina scorre di lato di {s}px")
            s2 = p.evaluate("() => { const m = document.getElementById('ch-msgs'); return m ? m.scrollWidth - m.clientWidth : 0; }")
            if s2 > 1:
                self.r["problemi"].append(f"i messaggi scorrono di lato di {s2}px")
            if p.evaluate("() => !!window.__xss"):
                self.r["problemi"].append("XSS: è partito un codice iniettato")
        except Exception as e:
            self.r["problemi"].append(f"controllo finale: {e}")
        self.r["problemi"] += self.d.errori[self.js0:]
        for q in self.g.prova.registro.richieste[self.req0:]:
            if q["stato"] >= 500:
                self.r["problemi"].append(f"risposta {q['stato']} da {q['metodo']} {q['path']}")
        self.r["problemi"] += [f"server: {x}" for x in self.g.prova.registro.errori]
        self.g.prova.registro.errori.clear()
        if foto:
            path = os.path.join(self.g.cartella, foto)
            self.d.page.screenshot(path=path)
            self.r["foto"] = path
        self.r["ok"] = not self.r["problemi"]
        return self.r


def esegui(g, d, nome, fn):
    """Una scena: se si ferma a metà resta il motivo e la foto (_ko_*.png) e si va avanti con la prossima."""
    sc = Scena(g, d, nome)
    foto = None
    try:
        foto = fn(sc)
    except Exception as e:
        sc.r["problemi"].append(f"si è fermata: {type(e).__name__}: {str(e).splitlines()[0][:300]}")
        try:
            d.page.screenshot(path=os.path.join(g.cartella, "_ko_" + str(abs(hash(nome)) % 10000) + ".png"))
        except Exception:
            pass
    return sc.chiudi(foto)


def _attendi_fine(d, n_prima: int, ms: int = 20000):
    d.page.wait_for_function(f"() => document.querySelectorAll('#ch-col .ch-m.assistant:not(#ch-vivo)').length > {n_prima} "
                             "&& !document.getElementById('ch-vivo')", timeout=ms)


def _n_risposte(d) -> int:
    return d.page.evaluate("() => document.querySelectorAll('#ch-col .ch-m.assistant:not(#ch-vivo)').length")


def _ultima(d) -> str:
    return d.page.evaluate("() => { const x = [...document.querySelectorAll('#ch-col .ch-m.assistant')].pop(); return x ? x.innerText : ''; }")


def _allega(d, cartella, files: list[tuple[str, bytes]]):
    percorsi = []
    for nome, dati in files:
        p = os.path.join(cartella, "_file", nome)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(dati)
        percorsi.append(p)
    d.page.set_input_files("#ch-file", percorsi)
    d.page.wait_for_function(f"() => document.querySelectorAll('#ch-pend .ch-pf[data-stato=\"ok\"]').length >= {len(files)}", timeout=15000)


def _scrivi_e_manda(d, testo):
    d.page.fill("#ch-testo", testo)
    n = _n_risposte(d)
    d.tocca("#ch-invia", 50)
    _attendi_fine(d, n)


def gioca(prova: Prova, cartella: str) -> dict:
    from playwright.sync_api import sync_playwright
    from dealfinder.web import studio_chat as S
    from tests.studio_chat_finto import ModelloParole
    os.makedirs(cartella, exist_ok=True)
    S.CREA = ModelloParole()
    scene = []
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        g = Giornata(prova, cartella, br, video=False)
        mem = {"studio.giornata": OROLOGIO().date().isoformat(), "studio.ascolto": "tocco"}
        try:
            # ------------------------------------------------------------------ telefono
            t = g.nuovo("titolare_tel", TEL, mem)
            t.ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=g.url)
            t.apri()
            def _s1(sc, t=t):
                # tema Argento: niente più gruppi/sezioni vicine (#st-fratelli) né ricerca nella barra; la Chat ha il suo tasto
                # in alto accanto alla lente (anche sul telefono) e la voce «Chat» in Altro
                sc.vero(t.visibile(".sx-account #ch-tasto"), "sul telefono manca il tasto Chat in alto accanto alla ricerca")
                sc.vero(t.page.locator("#ch-da-voce").count() == 1, "manca il tasto della chat nel foglio della voce")
                t.tocca(".sx-nav > button:last-child", 300)
                sc.vero(t.page.locator(".sx-pop button", has_text="Chat").count() >= 1, "manca «Chat» in Altro")
                t.page.keyboard.press("Escape")
                t.tocca("#ch-tasto", 600)
                box = t.page.evaluate("() => { const r = document.getElementById('ch').getBoundingClientRect(); return [r.width, r.height]; }")
                sc.vero(box == [390, 844], f"la chat non è a tutto schermo: {box}")
                sc.vero(t.page.locator(".ch-esempi button").count() == 4, "mancano i 4 esempi")
                sc.vero(t.page.evaluate("() => document.querySelector('.ch-lato').getBoundingClientRect().right") <= 1,
                        "sul telefono l'elenco deve stare nel foglio, non sempre aperto")
                sc.vero(t.page.evaluate("() => location.hash") == "#chat", "manca #chat (tasto indietro del telefono)")
                return "chat_tel_vuota.png"

            scene.append(esegui(g, t, "telefono: si apre a tutto schermo con gli esempi", _s1))
            def _s2(sc, t=t):
                _allega(t, cartella, [("pezzo.jpg", _pezzo_jpeg())])
                sc.vero(t.page.locator("#ch-pend img").count() == 1, "manca l'anteprima della foto nel campo")
                t.page.fill("#ch-testo", "cos'è e cosa devo fare?")
                n = _n_risposte(t)
                t.tocca("#ch-invia", 0)
                visto_vivo = t.page.wait_for_selector("#ch-vivo", timeout=5000) is not None
                _attendi_fine(t, n)
                testo = _ultima(t)
                sc.vero(visto_vivo, "non si è visto Jarvis che scrive")
                sc.vero("Cosa può essere" in testo and "Urgenza" in testo, "manca la struttura del consiglio")
                sc.vero("Per sicurezza" in testo and "non guidarla" in testo, "manca la frase di sicurezza sui freni")
                sc.vero(t.page.locator("#ch-col .ch-m.assistant .ch-tab table").count() >= 1, "la tabella dei costi non è una tabella")
                sc.vero(t.page.locator("#ch-col .ch-m.user .ch-foto img[src^='blob:']").count() == 1, "la foto mandata non si vede nel messaggio")
                sc.r["controlli"]["titolo"] = t.page.inner_text("#ch-titolo")
                sc.vero(sc.r["controlli"]["titolo"].startswith("Cos'è e cosa devo fare"), "titolo automatico sbagliato")
                t.page.evaluate("() => document.getElementById('ch-msgs').scrollTop = 0")
                t.page.wait_for_timeout(150)
                return "chat_tel_meccanico.png"

            scene.append(esegui(g, t, "telefono: foto di un pezzo, consiglio meccanico prudente in streaming", _s2))
            def _s3(sc, t=t):
                t.tocca('#ch-col .ch-m.assistant:last-child [data-ch="copia"]', 300)
                sc.vero("Copiato" in (t.page.inner_text("#st-toast") or ""), "copia: manca «Copiato»")
                n = _n_risposte(t)
                t.tocca('#ch-col [data-ch="rigenera"]', 50)
                _attendi_fine(t, n - 1)
                sc.vero(_n_risposte(t) == n, "rigenera: le risposte devono restare lo stesso numero")
                return None

            scene.append(esegui(g, t, "telefono: copia e rigenera", _s3))

            def _voce(sc, t=t):
                g.prova.dette.append("quanto costa cambiare i dischi della Panda")
                t.tocca('[data-ch="mic"]', 400)
                sc.vero(t.page.locator('[data-ch="mic"][data-rec]').count() == 1, "il microfono non si accende")
                t.tocca('[data-ch="mic"]', 50)
                t.page.wait_for_function("() => document.getElementById('ch-testo').value.length > 5", timeout=10000)
                sc.vero(t.page.input_value("#ch-testo") == "quanto costa cambiare i dischi della Panda", "dettatura: testo sbagliato")
                sc.vero(not t.page.is_disabled("#ch-invia"), "dopo la dettatura il tasto Manda deve essere pronto")
                t.page.fill("#ch-testo", "")
                return None
            scene.append(esegui(g, t, "telefono: detta con la voce nel campo", _voce))
            def _s4(sc, t=t):
                t.tocca('.ch-top [data-ch="nuova"]', 300)
                _allega(t, cartella, [("davanti.jpg", jpeg((90, 110, 140))), ("lato.jpg", jpeg((95, 105, 135), danno=True)),
                                       ("cruscotto.jpg", jpeg((40, 40, 40), testo="134.000 km"))])
                _scrivi_e_manda(t, "valutamela in permuta, ha 134.000 km e la frizione è un po' dura")
                testo = _ultima(t)
                sc.vero("Prezzo massimo di ritiro" in testo and "Offerta di partenza" in testo, f"permuta: risposta strana: {testo[:200]}")
                sc.vero(t.visibile('#ch-col [data-ch="permuta"]'), "manca il tasto per aprire la scheda della permuta")
                n_perm = g.uno("SELECT count(*) AS n FROM studio_permute_foto f JOIN studio_permute p ON p.id=f.permuta_id WHERE p.dealer_id=1 "
                               "AND p.id=(SELECT max(id) FROM studio_permute WHERE dealer_id=1)")["n"]
                sc.vero(n_perm == 3, f"la permuta ha {n_perm} foto invece di 3")
                return "chat_tel_permuta.png"

            scene.append(esegui(g, t, "telefono: permuta dalle foto della chat", _s4))
            def _s5(sc, t=t):
                t.tocca('.ch-top [data-ch="nuova"]', 300)
                _allega(t, cartella, [("listino.xlsx", _xlsx())])
                _scrivi_e_manda(t, "rifammi questo excel ordinato per prezzo con una colonna margine")
                sc.vero(t.page.locator("#ch-col .ch-nuovo").count() == 1, "manca il file nuovo")
                sc.vero("listino (v2).xlsx" in _ultima(t) and "Margine" in _ultima(t), "il file nuovo non ha nome/anteprima giusti")
                with t.page.expect_download(timeout=10000) as dl:
                    t.tocca("#ch-col .ch-nuovo .ch-scarica", 100)
                p = os.path.join(cartella, "_file", "scaricato.xlsx")
                dl.value.save_as(p)
                import openpyxl
                ws = openpyxl.load_workbook(p, data_only=True).active
                sc.vero([c.value for c in ws[1]] == ["Codice", "Descrizione", "Prezzo", "Costo", "Margine"], "Excel scaricato: colonne sbagliate")
                sc.vero(ws["C2"].value == 70 and ws["E2"].value == 40, "Excel scaricato: non ordinato o margine sbagliato")
                sc.r["controlli"]["scaricato"] = dl.value.suggested_filename
                return "chat_tel_excel.png"

            scene.append(esegui(g, t, "telefono: Excel rifatto (nuova versione) e scaricato", _s5))
            def _s6(sc, t=t):
                t.tocca('.ch-top [data-ch="nuova"]', 300)
                _allega(t, cartella, [("libretto.jpg", libretto_jpeg())])
                prima = g.uno("SELECT count(*) AS n FROM studio_lavori WHERE dealer_id=1")["n"]
                _scrivi_e_manda(t, "aprimi una scheda per il tagliando con questo libretto")
                sc.vero(t.visibile("#ch-col .ch-conf"), "manca il «Confermi?»")
                sc.vero(g.uno("SELECT count(*) AS n FROM studio_lavori WHERE dealer_id=1")["n"] == prima, "la scheda è partita senza il sì")
                t.page.screenshot(path=os.path.join(cartella, "chat_tel_conferma.png"))
                n = _n_risposte(t)
                t.tocca("#ch-col .ch-conf .si", 50)
                _attendi_fine(t, n)
                sc.vero(g.uno("SELECT count(*) AS n FROM studio_lavori WHERE dealer_id=1")["n"] == prima + 1, "dopo il sì la scheda non c'è")
                return None

            scene.append(esegui(g, t, "telefono: libretto -> scheda solo dopo il sì", _s6))
            def _s7(sc, t=t):
                _scrivi_e_manda(t, 'ripeti: <img src=x onerror="window.__xss=1"> **grassetto** [x](javascript:window.__xss=1)')
                sc.vero(t.page.locator("#ch-col .ch-b img").count() == 0, "un <img> del testo è finito nella pagina")
                sc.vero(t.page.locator("#ch-col .ch-b a[href^='javascript']").count() == 0, "link javascript nella pagina")
                return None

            scene.append(esegui(g, t, "telefono: niente HTML iniettato", _s7))
            def _s8(sc, t=t):
                t.tocca('[data-ch="storia"]', 400)
                t.page.wait_for_timeout(300)
                sc.vero(t.page.evaluate("() => document.querySelector('.ch-lato').getBoundingClientRect().left") >= -1,
                        "il foglio delle conversazioni non si apre")
                titoli = t.page.locator("#ch-elenco .ch-apri b").all_inner_texts()
                sc.r["controlli"]["conversazioni"] = titoli
                sc.vero(len(titoli) == 4, f"conversazioni: {titoli}")
                t.page.screenshot(path=os.path.join(cartella, "chat_tel_elenco.png"))
                t.page.fill("#ch-cerca", "excel")
                t.page.wait_for_timeout(700)
                sc.vero(t.page.locator("#ch-elenco .ch-apri").count() == 1, "la ricerca non filtra")
                t.tocca("#ch-elenco .ch-apri", 600)
                sc.vero(not t.page.evaluate("() => document.getElementById('ch').classList.contains('storia')"), "il foglio non si chiude")
                sc.vero(t.page.locator("#ch-col .ch-nuovo").count() == 1, "riaperta: manca il file nuovo")
                return None

            scene.append(esegui(g, t, "telefono: elenco delle conversazioni nel foglio, cerca", _s8))
            def _s9(sc, t=t):
                t.tocca('[data-ch="chiudi"]', 400)
                sc.vero(not t.visibile("#ch"), "la chat non si chiude")
                sc.vero(t.page.evaluate("() => location.hash") == "", "#chat rimasto nell'indirizzo")
                t.tocca("#ch-tasto", 600)
                sc.vero(t.visibile("#ch") and t.page.locator("#ch-col .ch-m").count() >= 2, "riaperta: non torna all'ultima conversazione")
                t.page.go_back()
                t.page.wait_for_timeout(400)
                sc.vero(not t.visibile("#ch"), "il tasto indietro del telefono non chiude la chat")
                sc.vero(t.visibile("#st-pannello"), "Studio non è tornato")
                return None

            scene.append(esegui(g, t, "telefono: chiudi e torna a Studio", _s9))
            # ------------------------------------------------------------------ PC (un altro accesso)
            c = g.nuovo("titolare_pc", PC, mem)
            c.apri()
            def _s10(sc, c=c):
                c.tocca("#ch-tasto", 400)
                sc.vero(c.visibile(".ch-lato") and c.visibile("#ch-cerca"), "sul PC l'elenco a sinistra deve vedersi")
                sc.vero(c.page.locator("#ch-elenco .ch-apri").count() == 0, "il PC vede le conversazioni del telefono")
                return "chat_pc_vuota.png"

            scene.append(esegui(g, c, "PC: elenco a sinistra, conversazioni solo di questo apparecchio", _s10))
            def _s11(sc, c=c):
                percorso = os.path.join(cartella, "_file", "listino_pc.xlsx")
                with open(percorso, "wb") as f:
                    f.write(_xlsx())
                dati = list(_xlsx())
                c.page.evaluate("""(b) => { const dt = new DataTransfer();
                    dt.items.add(new File([new Uint8Array(b)], 'listino_fornitore.xlsx', {type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}));
                    const m = document.getElementById('ch-main');
                    m.dispatchEvent(new DragEvent('dragenter', {dataTransfer: dt, bubbles: true}));
                    m.dispatchEvent(new DragEvent('drop', {dataTransfer: dt, bubbles: true})); }""", dati)
                c.page.wait_for_function("() => document.querySelectorAll('#ch-pend .ch-pf[data-stato=\"ok\"]').length === 1", timeout=15000)
                _scrivi_e_manda(c, "confronta questo listino col magazzino")
                testo = _ultima(c)
                sc.vero("diverse" in testo and c.page.locator("#ch-col .ch-m.assistant .ch-tab table").count() >= 1,
                        f"confronto: risposta strana {testo[:200]}")
                return "chat_pc_listino.png"

            scene.append(esegui(g, c, "PC: trascina il listino, confronto col magazzino", _s11))
            def _s12(sc, c=c):
                _allega(c, cartella, [("IT01234567897_00A1B.xml", _fattura())])
                _scrivi_e_manda(c, "registrami questa fattura")
                sc.vero(c.visibile("#ch-col .ch-conf"), "manca il «Confermi?» della fattura")
                n = _n_risposte(c)
                c.tocca("#ch-col .ch-conf .si", 50)
                _attendi_fine(c, n)
                sc.vero(g.uno("SELECT count(*) AS n FROM studio_fatture WHERE dealer_id=1 AND controparte LIKE 'Gomme Sud%%'")["n"] == 1,
                        "la fattura non è registrata")
                sc.vero("registrata" in _ultima(c) and "Gomme Sud" in _ultima(c), "manca «registrata» con il fornitore")
                return "chat_pc_fattura.png"

            scene.append(esegui(g, c, "PC: fattura XML registrata col sì", _s12))
            def _s13(sc, c=c):
                c.tocca("#ch-titolo", 300)
                c.page.fill("#ch-nome", "Ricambi Nord: listino e fattura")
                c.tocca("#ch-nome-ok", 600)
                sc.vero(c.page.inner_text("#ch-titolo") == "Ricambi Nord: listino e fattura", "il titolo non è cambiato")
                sc.vero("Ricambi Nord: listino e fattura" in c.page.locator("#ch-elenco").inner_text(), "l'elenco non ha il nome nuovo")
                c.tocca('.ch-top [data-ch="nuova"]', 300)
                sc.vero(c.page.locator(".ch-esempi button").count() == 4, "nuova conversazione: mancano gli esempi")
                return None
            scene.append(esegui(g, c, "PC: rinomina dal titolo e nuova conversazione", _s13))

            def _incolla(sc, c=c):
                c.page.evaluate("""() => { const dt = new DataTransfer();
                    dt.items.add(new File(['Nota del cliente: richiamare lunedì'], 'nota.txt', {type: 'text/plain'}));
                    document.getElementById('ch-testo').dispatchEvent(new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true})); }""")
                c.page.wait_for_function("() => document.querySelectorAll('#ch-pend .ch-pf[data-stato=\"ok\"]').length === 1", timeout=10000)
                c.tocca("#ch-pend .via", 200)
                sc.vero(c.page.locator("#ch-pend .ch-pf").count() == 0, "il file incollato non si toglie")
                sc.vero(c.page.is_disabled("#ch-invia"), "senza testo né file Manda deve essere spento")
                return None
            scene.append(esegui(g, c, "PC: incolla un file e toglilo", _incolla))

            def _scaduto(sc, c=c):
                _allega(c, cartella, [("vecchio.csv", b"Nome;Prezzo\nA;1\n")])
                g.db.execute("UPDATE studio_chat_file SET scade = now() - interval '1 minute' WHERE id = (SELECT max(id) FROM studio_chat_file)")
                c.page.fill("#ch-testo", "leggimi questo csv")
                c.tocca("#ch-invia", 50)
                c.page.wait_for_function("() => !document.getElementById('ch-vivo') && document.getElementById('ch-testo').value", timeout=10000)
                sc.vero(c.page.input_value("#ch-testo") == "leggimi questo csv", "il testo non è tornato nel campo")
                sc.vero(c.page.locator("#ch-pend .ch-pf").count() == 1, "il file non è tornato tra quelli da mandare")
                sc.vero("non c'è più" in c.page.inner_text("#st-toast"), "manca la frase del file scaduto")
                sc.vero(c.page.locator('#ch-col [data-mid="nuovo"]').count() == 0, "è rimasto il messaggio non partito")
                c.tocca("#ch-pend .via", 100)
                c.page.fill("#ch-testo", "")
                return None
            scene.append(esegui(g, c, "PC: file scaduto, il messaggio torna nel campo", _scaduto))
            def _s14(sc, c=c):
                _scrivi_e_manda(c, "fammi vedere lo stock")
                sc.vero(c.page.locator("#ch-col .ch-m.assistant .ch-tab table tr").count() >= 3, "lo stock non è in tabella")
                return "chat_pc_stock.png"

            scene.append(esegui(g, c, "PC: stock in tabella", _s14))
        finally:
            S.CREA = None
            for x in g.disp.values():
                try:
                    x.ctx.close()
                except Exception:
                    pass
            br.close()
    return {"scene": scene, "fuori": g.fuori, "ok": all(s["ok"] for s in scene)}


def main():
    cartella = sys.argv[1] if len(sys.argv) > 1 else "/tmp/chat_pagina"
    p = Prova()
    if not p.avvia():
        print(json.dumps({"saltato": "Postgres non disponibile"}))
        return
    t0 = time.monotonic()
    try:
        out = gioca(p, cartella)
    finally:
        p.ferma()
    out["secondi"] = round(time.monotonic() - t0, 1)
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
