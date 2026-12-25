/* Unione ondata 3 (correzione c): sul telefono il riquadro di conferma di un piano con 3+ passi sta nel foglio di
   Oggi (25/12): titolo in vista, elenco dei passi che scorre dentro, tasti Sì/No SEMPRE liberi da toccare, un sì solo parte. Uso: node tests/studio_ondata3_piano_telefono_sim.js [cartella_screenshot]
   Stampa un JSON con le misure (lo controlla tests/test_ondata3_piano_telefono.py). */
"use strict";
const {nuova} = require("./pagina_nuova.js");
const fs = require("fs"), path = require("path");
const {chromium} = require("playwright");
const STATICO = path.resolve(__dirname, "../dealfinder/web/static/scovo");
const OUT = process.argv[2] || "";
const TIPI = {".js": "application/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png"};
const PASSI = ["abbasso la Volkswagen Golf 1.6 TDI del 2019 da 14.900 € a 14.500 €", "la pubblico su Subito e AutoScout24 con le foto nuove",
  "mando a Mario Rossi il messaggio WhatsApp che la Golf è pronta per la consegna di domani alle 9", "preparo l'ordine delle pastiglie freno anteriori Fiat Panda da Ricambi Rossi",
  "emetto la fattura della scheda 12 (tagliando Fiat Punto, 245,00 €)", "fisso la revisione della Panda per giovedì alle 10", "scrivo a Bianchi che i ricambi sono arrivati", "tolgo la Clio dai portali perché è venduta", "preparo il contratto della Clio per Lucia Verdi"];
(async () => {
  const br = await chromium.launch();
  const ris = [];
  for (const [w, h, n] of [[390, 844, 1], [390, 844, 3], [390, 844, 5], [390, 844, 9], [360, 740, 3], [360, 740, 5], [320, 568, 5], [820, 1180, 9], [1366, 800, 9]]) {
    const ctx = await br.newContext({viewport: {width: w, height: h}, isMobile: true, hasTouch: true, deviceScaleFactor: 2, locale: "it-IT"});
    await ctx.addInitScript(() => { localStorage.setItem("scovo.token", JSON.stringify("x")); localStorage.setItem("scovo.studio.ascolto", JSON.stringify("tocco"));
      localStorage.setItem("scovo.studio.giornata", JSON.stringify((d => d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"))(new Date())));
      localStorage.setItem("scovo.studio.briefing", JSON.stringify(new Date().toISOString().slice(0, 10))); });
    await ctx.route("**/*", async route => {
      const u = new URL(route.request().url());
      if (u.host !== "studio.test") return route.fulfill({status: 204, body: ""});
      if (u.pathname === "/studio") return route.fulfill({status: 200, contentType: "text/html; charset=utf-8", body: nuova(fs.readFileSync(path.join(STATICO, "studio.html"), "utf8").replace(/__V__/g, "sim"))});
      if (u.pathname.startsWith("/static/scovo/")) { const f = path.join(STATICO, path.basename(u.pathname)); if (!fs.existsSync(f)) return route.fulfill({status: 404, body: ""});
        return route.fulfill({status: 200, contentType: TIPI[path.extname(f)] || "application/octet-stream", body: fs.readFileSync(f)}); }
      const J = x => route.fulfill({status: 200, contentType: "application/json", body: JSON.stringify(x)});
      if (u.pathname === "/api/studio/info") return J({salone: "WRC Auto", voce: false, ai: true, impostazioni: {}});
      if (u.pathname === "/api/studio/chiedi") return J({risposta: "Ecco cosa faccio, confermi?", azione: {id: 91, riassunto: "piano", passi: PASSI.slice(0, n)}, link: [], aggiorna: []});
      if (u.pathname === "/api/studio/azioni/91/conferma") return J({ok: true, risposta: "Fatto tutto.", esito: {passi: PASSI.slice(0, n).map((_, k) => ({passo: k + 1, ok: true}))}});
      return J({});
    });
    const page = await ctx.newPage();
    let confermati = 0; page.on("request", r => { if (/azioni\/91\/conferma/.test(r.url())) confermati++; });
    const errori = []; page.on("pageerror", e => errori.push(String(e.message)));
    await page.goto("http://studio.test/studio", {waitUntil: "domcontentloaded"});
    await page.waitForTimeout(800);
    await page.evaluate(() => window.Studio.chiedi("abbassa la golf, pubblicala, avvisa rossi e fai la fattura"));
        await page.waitForSelector(".nxp-tasti [data-conferma]", {timeout: 15000}); await page.waitForTimeout(1500);
    const m = await page.evaluate(() => {
      const r = el => { if (!el) return null; const b = el.getBoundingClientRect(); return {top: Math.round(b.top), bottom: Math.round(b.bottom), h: Math.round(b.height)}; };
      const f = document.querySelector(".nxp-da"), ol = f.querySelector("ol"), si = document.querySelector(".nxp-tasti [data-conferma]"), no = document.querySelector(".nxp-tasti [data-annulla]");
      const vis = el => { const b = el.getBoundingClientRect(), t = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); return !!t && (t === el || el.contains(t)) && b.top >= 0 && b.bottom <= innerHeight; };
      const tutti = ol.querySelectorAll("li").length, prima = ol.querySelector("li").getBoundingClientRect(), o = ol.getBoundingClientRect();
      ol.scrollTop = ol.scrollHeight; const ult = [...ol.querySelectorAll("li")].pop().getBoundingClientRect();
      return {foglio: r(f), si: r(si), no: r(no), siVisibile: vis(si), noVisibile: vis(no), titVisibile: vis(f.querySelector("header span")), passi: tutti, primoInVista: prima.top >= o.top - 1,
        ultimoSiLegge: ult.bottom <= o.bottom + 2, scorre: ol.scrollHeight > ol.clientHeight + 2, scrollW: document.documentElement.scrollWidth - innerWidth};
    });
    if (OUT) await page.screenshot({path: path.join(OUT, `piano_${w}x${h}_${n}.png`)});
    await page.locator(".nxp-tasti [data-conferma]").tap();
    await page.waitForTimeout(1500);
    m.confermato = confermati;
    if (OUT) await page.screenshot({path: path.join(OUT, `piano_${w}x${h}_${n}_fatto.png`)});
    ris.push({vp: `${w}x${h}`, n, ...m, errori});
    await ctx.close();
  }
  await br.close();
  console.log(JSON.stringify(ris, null, 1));
})();
