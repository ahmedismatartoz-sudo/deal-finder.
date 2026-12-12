/* Studio col pollice (comodo-telefono): la pagina /studio a 390x844, 360x740 e in orizzontale, con API finte minime.
   Uso: node tests/studio_comodo_telefono.js   -> stampa JSON {ok, errori:[...]} */
"use strict";
const fs = require("fs");
const path = require("path");
const {chromium} = require("playwright");
const STATICO = path.resolve(__dirname, "../dealfinder/web/static/scovo");
const TIPI = {".js": "application/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png"};
const oggi = new Date().toISOString().slice(0, 10);
const API = {
  "/api/studio/info": {salone: "WRC Auto", voce: false, ai: true, impostazioni: {operatori: ["Luca"]}},
  "/api/studio/avvisi": {avvisi: []},
  "/api/studio/briefing": {risposta: "Buongiorno."},
  "/api/studio/riepilogo": {data: "12/12/2026", appuntamenti_oggi: [], lavori_aperti: 3, lavori_pronti_da_avvisare: [], lavori_in_attesa_ricambi: [],
                            auto_in_vendita: 4, auto_ferme_oltre_60: 1, ricambi_sotto_scorta: 2, avvisi: []},
  "/api/studio/lavori": {lavori: [{id: 1, numero: 1, marca: "Fiat", modello: "Panda", targa: "AB123CD", cliente: "Mario Rossi", descrizione: "Tagliando", stato: "aperto", totale: 100}]},
  "/api/studio/lavori/1": {lavoro: {id: 1, numero: 1, descrizione: "Tagliando", stato: "aperto"}, veicolo: {marca: "Fiat", modello: "Panda", targa: "AB123CD"},
                           cliente: {nome: "Mario Rossi", telefono: "+393331112222"}, ore: [],
                           righe: [{id: 31, tipo: "ricambio", descrizione: "Filtro olio", quantita: 1, prezzo_unit: 12.5, stato: "ok"}],
                           imponibile: 12.5, aliquota_iva: 22, iva: 2.75, totale: 15.25},
  "/api/studio/agenda": {appuntamenti: [{id: 2, tipo: "officina", titolo: "Tagliando", inizio: oggi + "T15:00+01:00", durata_min: 60, fonte: "studio"}]},
  "/api/studio/magazzino": {ricambi: [], valore: 0, sotto_scorta: 0},
  "/api/studio/ordini": {ordini: []},
  "/api/studio/stock": {auto: [], totale: 0},
  "/api/studio/conti": {periodo: "dicembre"},
  "/api/studio/germania": {trovate: 0, auto: []},
};
const VP = {
  t390: {viewport: {width: 390, height: 844}, isMobile: true, hasTouch: true, deviceScaleFactor: 1},
  t360: {viewport: {width: 360, height: 740}, isMobile: true, hasTouch: true, deviceScaleFactor: 1},
  oriz: {viewport: {width: 844, height: 390}, isMobile: true, hasTouch: true, deviceScaleFactor: 1},
};

(async () => {
  const browser = await chromium.launch();
  const errori = [];
  for (const [vk, vp] of Object.entries(VP)) {
    const ctx = await browser.newContext({...vp, locale: "it-IT"});
    await ctx.addInitScript(() => { try { localStorage.setItem("scovo.token", JSON.stringify("t")); } catch (e) {} try { localStorage.setItem("scovo.studio.ascolto", JSON.stringify("tocco")); localStorage.setItem("scovo.studio.giornata", JSON.stringify((d => d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"))(new Date()))); } catch (e) {}  /* unione 12/12: niente «Tocca ovunque» né giornata (jarvis-presente) */ });
    await ctx.route("**/*", route => {
      const u = new URL(route.request().url());
      if (u.pathname === "/studio") return route.fulfill({status: 200, contentType: "text/html", body: fs.readFileSync(path.join(STATICO, "studio.html"), "utf8").replace(/__V__/g, "t")});
      if (u.pathname.startsWith("/static/scovo/")) {
        const f = path.join(STATICO, path.basename(u.pathname));
        return fs.existsSync(f) ? route.fulfill({status: 200, contentType: TIPI[path.extname(f)] || "text/plain", body: fs.readFileSync(f)}) : route.fulfill({status: 404, body: ""});
      }
      if (API[u.pathname]) return route.fulfill({status: 200, contentType: "application/json", body: JSON.stringify(API[u.pathname])});
      return route.fulfill({status: u.pathname.startsWith("/api/") ? 200 : 204, contentType: "application/json", body: "{}"});
    });
    const page = await ctx.newPage();
    const e = m => errori.push(`${vk}: ${m}`);
    page.on("pageerror", x => e("errore js " + x.message));
    await page.goto("http://studio.test/studio", {waitUntil: "domcontentloaded"});
    await page.waitForTimeout(700);
    for (const t of ["oggi", "officina", "agenda", "magazzino", "stock", "conti"]) {
      // unione 12/12: sul telefono le sezioni meno usate stanno sotto «Altro» (prima erano tutte in fila nella barra)
      if (await page.locator(`#st-tabs [data-tab="${t}"]`).isVisible()) await page.locator(`#st-tabs [data-tab="${t}"]`).tap();
      else { await page.locator("#st-tabs [data-altro]").tap(); await page.locator(`#st-altro [data-tab="${t}"]`).tap(); }
      await page.waitForTimeout(250);
      const m = await page.evaluate(() => {
        const de = document.documentElement, H = innerHeight;
        const vis = x => x.offsetParent !== null && !x.closest(".st-jarvis:not(.aperto)");
        const bar = document.getElementById("st-tabs").getBoundingClientRect();
        const cur = document.querySelector('#st-tabs [aria-current="true"]:not(.st-sec), #st-tabs .st-altro-b.qui').getBoundingClientRect();   /* unione 12/12: o «Altro» col nome */
        const piccoli = [...document.querySelectorAll("#st-pannello button, #st-pannello a.st-btn, #st-tabs button, #st-avvisi-btn")].filter(vis)
          .filter(b => b.getBoundingClientRect().height < 44).map(b => b.textContent.trim());
        const campi = [...document.querySelectorAll("#st-pannello input:not([type=checkbox]), #st-pannello select, #st-pannello textarea")].filter(vis)
          .filter(i => parseFloat(getComputedStyle(i).fontSize) < 16).map(i => i.name);
        return {sw: de.scrollWidth, cw: de.clientWidth, barBottom: Math.round(bar.bottom), barTop: Math.round(bar.top), H,
                curIn: cur.left >= bar.left - 1 && cur.right <= bar.right + 1, piccoli, campi};
      });
      if (m.sw > m.cw + 1) e(`${t}: scorre in orizzontale ${m.sw}>${m.cw}`);
      if (Math.abs(m.barBottom - m.H) > 1 || m.barTop < m.H / 2) e(`${t}: la barra delle sezioni non è in basso (${m.barTop}..${m.barBottom} su ${m.H})`);
      if (!m.curIn) e(`${t}: la sezione scelta non si vede nella barra`);
      if (m.piccoli.length) e(`${t}: tasti sotto i 44 px: ${m.piccoli.join(", ")}`);
      if (m.campi.length) e(`${t}: campi sotto i 16 px (iOS ingrandisce): ${m.campi.join(", ")}`);
    }
    // cerchio sopra la barra, non coperto
    const fab = await page.evaluate(() => { const f = document.getElementById("st-fab").getBoundingClientRect(), b = document.getElementById("st-tabs").getBoundingClientRect();
      const el = document.elementFromPoint(f.left + f.width / 2, f.top + f.height / 2); return {sopra: f.bottom <= b.top + 1, ok: !!el && el.closest("#st-fab") !== null}; });
    if (!fab.sopra || !fab.ok) e("il cerchio dell'assistente è coperto o sotto la barra");
    // accettazione: tastiere giuste e finestra appoggiata in basso
    await page.locator('#st-tabs [data-tab="oggi"]').tap(); await page.waitForTimeout(250);
    await page.evaluate(() => { const b = document.querySelector('[data-az="accetta"], [data-az="nuovo-lavoro"]'); b && b.click(); });
    await page.waitForTimeout(300);
    const d = await page.evaluate(() => {
      const dlg = document.getElementById("st-dlg"); if (!dlg.open) return null;
      const q = n => dlg.querySelector(`input[name="${n}"]`);
      const r = dlg.getBoundingClientRect(), x = dlg.querySelector("[data-chiudi]").getBoundingClientRect();
      return {tel: q("telefono") && q("telefono").type, km: q("km") && q("km").getAttribute("inputmode"), anno: q("anno") && q("anno").getAttribute("inputmode"),
              targa: q("targa") && q("targa").getAttribute("autocapitalize"), bottom: Math.round(r.bottom), w: Math.round(r.width), H: innerHeight, W: innerWidth, x: Math.round(x.height),
              piccoli: [...dlg.querySelectorAll("input:not([type=checkbox]):not([type=file]), select")].filter(i => parseFloat(getComputedStyle(i).fontSize) < 16).map(i => i.name)};
    });
    if (!d) e("accettazione: la finestra non si apre");
    else {
      if (d.tel !== "tel") e("telefono senza tastiera numerica: " + d.tel);
      if (d.km !== "numeric" || d.anno !== "numeric") e(`km/anno senza tastiera dei numeri: ${d.km} ${d.anno}`);
      if (d.targa !== "characters") e("targa: non scrive in maiuscolo");
      if (Math.abs(d.bottom - d.H) > 1 || d.w < d.W - 1) e(`la finestra non è appoggiata in basso a tutta larghezza (${d.bottom}/${d.H}, ${d.w}/${d.W})`);
      if (d.x < 44) e("X della finestra troppo piccola: " + d.x);
      if (d.piccoli.length) e("campi della finestra sotto i 16 px: " + d.piccoli.join(", "));
      // trascinando giù dall'intestazione la finestra si chiude
      const h = await page.locator("#st-dlg header").boundingBox();
      await page.evaluate(([x, y]) => {
        const hd = document.querySelector("#st-dlg header");
        const tc = yy => [new Touch({identifier: 1, target: hd, clientX: x, clientY: yy})];
        hd.dispatchEvent(new TouchEvent("touchstart", {bubbles: true, touches: tc(y), changedTouches: tc(y)}));
        hd.dispatchEvent(new TouchEvent("touchend", {bubbles: true, touches: [], changedTouches: tc(y + 160)}));
      }, [h.x + 40, h.y + 20]);
      await page.waitForTimeout(150);
      if (await page.evaluate(() => document.getElementById("st-dlg").open)) e("trascinando giù la finestra non si chiude");
    }
    await ctx.close();
  }
  await browser.close();
  process.stdout.write(JSON.stringify({ok: !errori.length, errori}));
})().catch(x => { process.stdout.write(JSON.stringify({ok: false, errori: ["eccezione: " + (x && x.message || x)]})); });
