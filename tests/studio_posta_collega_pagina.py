"""«Collega» di Gmail e WhatsApp nel browser vero (Playwright + Chromium) sull'app vera col tema Argento
(tests/ondata4_giornata_wrc.Prova: uvicorn + Postgres + dati di WRC Auto).

Bug di produzione (13/12): toccando «Collega» di Gmail o WhatsApp compariva subito un errore generico. Gmail: il server
rispondeva con una frase che conteneva il nome della variabile (POSTA_CHIAVE) e la pagina, che mostra solo frasi
normali, la sostituiva con «Manca qualcosa o c'è un dato da correggere». WhatsApp: il numero si chiedeva con prompt()
del browser (su alcuni telefoni non compare). Qui: da Oggi («Da completare») e dentro Posta, telefono e PC.

Uso:  python -m tests.studio_posta_collega_pagina <cartella>     -> stampa il JSON dei risultati
"""
from __future__ import annotations

import json
import os
import sys

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RADICE not in sys.path:
    sys.path.insert(0, RADICE)

from tests.ondata4_giornata_sim import PC, TEL, Giornata  # noqa: E402
from tests.ondata4_giornata_wrc import OROLOGIO, Prova  # noqa: E402


def gioca(prova: Prova, cartella: str) -> dict:
    from playwright.sync_api import sync_playwright
    os.makedirs(cartella, exist_ok=True)
    out = {"problemi": [], "controlli": []}

    def vero(cond, msg):
        out["controlli"].append(msg)
        if not cond:
            out["problemi"].append(msg)

    with sync_playwright() as pw:
        br = pw.chromium.launch()
        g = Giornata(prova, cartella, br, video=False)
        mem = {"studio.giornata": OROLOGIO().date().isoformat(), "studio.ascolto": "tocco"}
        for nome, tipo in (("tel", TEL), ("pc", PC)):
          try:
            g.db.execute("DELETE FROM studio_posta_collegamenti WHERE tipo = 'whatsapp'")   # ogni apparecchio parte da zero
            d = g.nuovo("titolare_" + nome, tipo, mem)
            risposte, finestre = [], []
            d.page.on("response", lambda r, risposte=risposte: risposte.append((r.request.method, r.url, r.status)))
            d.page.on("dialog", lambda x, finestre=finestre: (finestre.append(x.message), x.dismiss()))
            # Google non si raggiunge mai: basta vedere che la pagina ci prova
            d.page.route("https://accounts.google.com/**", lambda r: r.fulfill(status=200, body="google finto"))
            api = lambda frammento, risposte=risposte: [x for x in risposte if frammento in x[1]]  # noqa: E731
            pann = lambda d=d: d.page.evaluate("() => document.getElementById('st-pannello').dataset.tab")  # noqa: E731

            # ---- Gmail da Oggi, con Skovo non ancora configurato (manca la chiave della posta)
            os.environ.pop("POSTA_CHIAVE", None)
            d.apri()
            d.page.wait_for_timeout(1000)
            e0 = len(d.errori)
            tasto = d.page.locator('.st-coll[data-coll="gmail"] [data-posta-gmail]')
            vero(tasto.count() == 1, f"{nome}: in Oggi manca «Collega» di Gmail")
            if tasto.count():
                tasto.scroll_into_view_if_needed()
                tasto.click()
                d.page.wait_for_timeout(1500)
                vero(pann() == "posta", f"{nome}: Gmail da Oggi non apre la sezione Posta")
                vero(any(r[2] == 400 for r in api("/api/studio/posta/gmail/collega")), f"{nome}: Gmail non chiama il server")
                testo = d.page.evaluate("() => { const x = document.getElementById('st-dlg'); return x && x.open ? x.textContent : ''; }")
                vero("Gmail non è ancora attivo" in testo and "Collegamenti" in testo and "_" not in testo,
                     f"{nome}: messaggio poco chiaro se Gmail non è configurato: {testo[:200]!r}")
                d.page.screenshot(path=os.path.join(cartella, f"{nome}_gmail_non_pronto.png"))
                d.page.keyboard.press("Escape")
            # ---- Gmail dentro Posta, configurato: si va da Google
            os.environ["POSTA_CHIAVE"] = "chiave-di-prova-lunga-abbastanza"
            risposte.clear()
            d.page.locator("#st-pannello [data-posta-gmail]").first.click()
            d.page.wait_for_timeout(1500)
            vero(any(r[2] == 200 for r in api("/api/studio/posta/gmail/collega")), f"{nome}: Gmail configurato non parte")
            vero(d.page.url.startswith("https://accounts.google.com/"), f"{nome}: non va alla pagina di Google: {d.page.url}")

            # ---- WhatsApp da Oggi: si apre Posta e il campo del numero (niente prompt del browser)
            d.apri()
            d.page.wait_for_timeout(1000)
            risposte.clear()
            tasto = d.page.locator('.st-coll[data-coll="whatsapp"] [data-posta-wa]')
            vero(tasto.count() == 1, f"{nome}: in Oggi manca «Collega» di WhatsApp")
            if tasto.count():
                tasto.scroll_into_view_if_needed()
                tasto.click()
                d.page.wait_for_timeout(1200)
                vero(pann() == "posta", f"{nome}: WhatsApp da Oggi non apre la sezione Posta")
                vero(d.visibile("#posta-wa-num"), f"{nome}: non compare il campo del numero WhatsApp")
                d.page.screenshot(path=os.path.join(cartella, f"{nome}_whatsapp_numero.png"))
                d.tocca("[data-posta-wa-ok]", 500)
                vero("9 cifre" in d.page.inner_text("#posta-wa-err"), f"{nome}: numero vuoto senza spiegazione")
                vero(not api("/api/studio/posta/whatsapp"), f"{nome}: numero vuoto mandato al server")
                numero = "333 123 4567" if nome == "tel" else "333 765 4321"
                d.page.fill("#posta-wa-num", numero)
                d.tocca("[data-posta-wa-ok]", 1200)
                vero(any(r[0] == "POST" and r[2] == 200 for r in api("/api/studio/posta/whatsapp")), f"{nome}: il numero non parte")
                vero(not d.visibile("#posta-wa-num"), f"{nome}: il modulo del numero non si chiude")
                vero("Numero collegato" in d.page.inner_text("#st-toast"), f"{nome}: manca la conferma «Numero collegato»")
            # ---- WhatsApp dentro Posta («Cambia»): stesso modulo, Invio manda
            risposte.clear()
            vero(pann() == "posta", f"{nome}: dopo il collegamento non resta in Posta")
            d.page.locator("#st-pannello [data-posta-wa]").first.click(timeout=8000)
            d.page.wait_for_timeout(600)
            vero(d.visibile("#posta-wa-num"), f"{nome}: dentro Posta non compare il campo del numero")
            d.page.fill("#posta-wa-num", "333 000 1111" if nome == "tel" else "333 000 2222")
            d.page.press("#posta-wa-num", "Enter")
            d.page.wait_for_timeout(1200)
            vero(any(r[0] == "POST" and r[2] == 200 for r in api("/api/studio/posta/whatsapp")), f"{nome}: Invio non manda il numero")
            vero(finestre == [], f"{nome}: finestre del browser (prompt/confirm) aperte: {finestre}")
            vero(d.errori[e0:] == [], f"{nome}: errori JavaScript: {d.errori[e0:]}")
            vero(d.page.evaluate("() => document.documentElement.scrollWidth <= innerWidth"), f"{nome}: scorrimento di lato")
          except Exception as e:                                        # la prova si ferma ma dice dove
            vero(False, f"{nome}: la prova non arriva in fondo: {str(e)[:300]}")
            try:
                d.page.screenshot(path=os.path.join(cartella, f"{nome}_errore.png"))
            except Exception:
                pass
        br.close()
    os.environ.pop("POSTA_CHIAVE", None)
    out["ok"] = not out["problemi"]
    return out


def main():
    cartella = sys.argv[1] if len(sys.argv) > 1 else "/tmp/posta_collega"
    os.environ.setdefault("GOOGLE_CLIENT_ID", "id-cliente.apps.googleusercontent.com")
    os.environ.setdefault("GOOGLE_CLIENT_SECRET", "segreto-di-prova")
    p = Prova()
    if not p.avvia():
        print(json.dumps({"saltato": "Postgres non disponibile"}))
        return
    try:
        out = gioca(p, cartella)
    finally:
        p.ferma()
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
