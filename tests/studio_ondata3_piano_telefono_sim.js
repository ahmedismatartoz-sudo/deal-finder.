/* Unione ondata 3 (correzione c): sul telefono il riquadro di conferma di un piano con 3+ passi sta nella chat: titolo
   in vista in alto, elenco dei passi scorrevole, tasti Sì/No sempre visibili; dopo il sì le spunte animate del piano
   (ondata3-animazioni) arrivano tutte. Uso: node tests/studio_ondata3_piano_telefono_sim.js [cartella_screenshot]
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
  "emetto la fattura della scheda 12 (tagliando Fiat Punto, 245,00 €)"];
(async () => {
  const br = await chromium.launch();
  const ris = [];
  for (const [w, h, n] of [[390, 844, 3], [390, 844, 5], [360, 740, 3], [360, 740, 5]]) {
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
    const errori = []; page.on("pageerror", e => errori.push(String(e.message)));
    await page.goto("http://studio.test/studio", {waitUntil: "domcontentloaded"});
    await page.waitForTimeout(800);
    await page.evaluate(() => window.Studio.chiedi("abbassa la golf, pubblicala, avvisa rossi e fai la fattura"));
    await page.waitForSelector(".st-azione [data-conferma]");
    await page.waitForTimeout(900);
    const m = await page.evaluate(() => {
      const r = el => { if (!el) return null; const b = el.getBoundingClientRect(); return {top: Math.round(b.top), bottom: Math.round(b.bottom), h: Math.round(b.height)}; };
      const az = document.querySelector(".st-azione"), si = az.querySelector("[data-conferma]"), no = az.querySelector("[data-annulla]");
      const tit = az.querySelector("p"), ol = az.querySelector(".st-piano"), chat = document.getElementById("st-chat"), jv = document.getElementById("st-jarvis");
      const vis = el => { const b = el.getBoundingClientRect(); const x = b.left + b.width / 2, y = b.top + b.height / 2; const t = document.elementFromPoint(x, y); return !!t && (t === el || el.contains(t)) && b.top >= 0 && b.bottom <= innerHeight; };
      return {az: r(az), tit: r(tit), ol: r(ol), olScroll: ol ? [ol.scrollHeight, ol.clientHeight] : null, chat: r(chat), jv: r(jv), si: r(si), no: r(no),
        siVisibile: vis(si), noVisibile: vis(no), titVisibile: vis(tit), vh: innerHeight, scrollW: document.documentElement.scrollWidth - innerWidth};
    });
    if (OUT) await page.screenshot({path: path.join(OUT, `piano_${w}x${h}_${n}.png`)});
    await page.locator(".st-azione [data-conferma]").click();
    await page.waitForTimeout(1500);
    m.spunte = await page.evaluate(() => [...document.querySelectorAll(".st3-passo.ok")].length);
    m.corso = await page.evaluate(() => { const b = document.querySelector(".st3-piano-corso"), c = document.getElementById("st-chat");
      if (!b) return null; const s = b.querySelector(".st3-piano-stato").getBoundingClientRect(), r = c.getBoundingClientRect();
      return {statoVisibile: s.top >= r.top - 1 && s.bottom <= r.bottom + 1, stato: b.querySelector(".st3-piano-stato").textContent}; });
    if (OUT) await page.screenshot({path: path.join(OUT, `piano_${w}x${h}_${n}_fatto.png`)});
    ris.push({vp: `${w}x${h}`, n, ...m, errori});
    await ctx.close();
  }
  await br.close();
  console.log(JSON.stringify(ris, null, 1));
})();
