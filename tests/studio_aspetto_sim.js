/* Skovo Studio, comodità "aspetto": la pagina /studio nel browser (Playwright + Chromium) con API finte e un po' di
   attesa di rete. Uso: node tests/studio_aspetto_sim.js  -> stampa un JSON {controlli: [{nome, ok, dettaglio}]}.
   Controlla: sagoma al posto della pagina vuota, chiamate all'avvio (una volta sola, in parallelo), niente riquadro
   di app.css sulla pagina, numeri di "Oggi" due per riga e cliccabili, stati con un segno oltre al colore, avvisi
   a comparsa ok/errore, tasto che mostra subito che lavora, contrasto WCAG AA in chiaro e scuro, niente scorrimento
   orizzontale. */
"use strict";
const fs = require("fs");
const path = require("path");
const {chromium} = require("playwright");

const STATICO = path.join(path.resolve(__dirname, ".."), "dealfinder/web/static/scovo");
const BASE = "http://studio.test";
const RITARDO = 250;
const TIPI = {".js": "application/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png", ".html": "text/html"};
const oggi = new Date().toISOString().slice(0, 10);
const DATI = {
  "/api/studio/info": {salone: "WRC Auto", voce: false, ai: true, impostazioni: {operatori: ["Luca"]}},
  "/api/studio/avvisi": {avvisi: [{id: 1, titolo: "Golf pronta: avvisa Anna", testo: "Freni fatti", urgente: false, dati: {}}]},
  "/api/studio/riepilogo": {data: "12/12/2026", appuntamenti_oggi: [{}], lavori_aperti: 4, lavori_pronti_da_avvisare: [2], ricambi_sotto_scorta: 2,
                            auto_in_vendita: 9, auto_ferme_oltre_60: 0},
  "/api/studio/agenda": {appuntamenti: [{id: 3, titolo: "Tagliando", inizio: oggi + "T09:30", cliente: "Mario", tipo: "officina", fonte: "studio"}]},
  "/api/studio/lavori": {lavori: [
    {id: 1, numero: 1, marca: "Fiat", modello: "Panda", targa: "AB123CD", cliente: "Mario", descrizione: "Tagliando", stato: "aperto", totale: 120},
    {id: 2, numero: 2, marca: "VW", modello: "Golf", targa: "CD456EF", cliente: "Anna", descrizione: "Freni", stato: "pronto", totale: 380},
    {id: 3, numero: 3, marca: "Peugeot", modello: "208", cliente: "Pino", stato: "in_lavorazione", ore_in_corso: 1, totale: 50},
    {id: 4, numero: 4, marca: "VW", modello: "Golf", cliente: "Lucia", stato: "attesa_ricambi", totale: 300}]},
  "/api/studio/magazzino": {ricambi: [{id: 1, descrizione: "Filtro olio", codice: "OC90", quantita: 1, scorta_min: 4, costo: 8, prezzo: 11}], valore: 8, sotto_scorta: 1},
  "/api/studio/ordini": {ordini: []},
};

async function apri(browser, opt) {
  const ctx = await browser.newContext({...(opt.tel ? {viewport: {width: 390, height: 844}, isMobile: true, hasTouch: true} : {viewport: {width: 1366, height: 800}}),
                                       colorScheme: opt.tema || "light", locale: "it-IT"});
  await ctx.addInitScript(() => {
    localStorage.setItem("scovo.token", JSON.stringify("tok")); localStorage.setItem("scovo.studio.ascolto", JSON.stringify("tocco")); localStorage.setItem("scovo.studio.giornata", JSON.stringify((d => d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"))(new Date())));  /* unione 12/12: niente «Tocca ovunque» né giornata (jarvis-presente) in questo scenario */
    localStorage.setItem("scovo.studio.briefing", JSON.stringify(new Date().toISOString().slice(0, 10)));
  });
  const reg = [], errori = [];
  await ctx.route("**/*", async route => {
    const u = new URL(route.request().url());
    if (u.host !== "studio.test") return route.fulfill({status: 204, body: ""});
    if (u.pathname === "/studio") return route.fulfill({status: 200, contentType: "text/html; charset=utf-8",
      body: fs.readFileSync(path.join(STATICO, "studio.html"), "utf8").replace(/__V__/g, "t")});
    if (u.pathname.startsWith("/static/scovo/")) {
      const f = path.join(STATICO, path.basename(u.pathname));
      return fs.existsSync(f) ? route.fulfill({status: 200, contentType: TIPI[path.extname(f)] || "text/plain", body: fs.readFileSync(f)}) : route.fulfill({status: 404, body: ""});
    }
    if (u.pathname.startsWith("/api/studio/")) {
      const r = {path: u.pathname + u.search, inizio: Date.now()};
      reg.push(r);
      const lento = (opt.lento || {})[u.pathname] || 0;
      await new Promise(x => setTimeout(x, RITARDO + lento));
      r.fine = Date.now();
      const ov = (opt.over || {})[u.pathname];
      if (ov) return route.fulfill({status: ov.status || 200, contentType: "application/json", body: JSON.stringify(ov.json || {})});
      const d = DATI[u.pathname];
      return route.fulfill({status: d ? 200 : 404, contentType: "application/json", body: JSON.stringify(d || {error: "Non trovato"})});
    }
    return route.fulfill({status: 404, body: ""});
  });
  const page = await ctx.newPage();
  page.on("pageerror", e => errori.push(String(e)));
  await page.goto(BASE + "/studio", {waitUntil: "domcontentloaded"});
  return {ctx, page, reg, errori};
}
const pronta = p => p.waitForFunction(() => !document.querySelector(".st-wait") && document.querySelector("#st-pannello .st-card"), null, {timeout: 10000});
const sezione = (p, tab) => p.waitForFunction(t => { const x = document.getElementById("st-pannello"); return x.dataset.tab === t && !x.hasAttribute("aria-busy"); }, tab, {timeout: 10000});

function contrasto() {
  const parse = s => { const m = String(s).match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[,\s/]+/).filter(Boolean).map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const lum = ([r, g, b]) => { const f = v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }; return .2126 * f(r) + .7152 * f(g) + .0722 * f(b); };
  const mix = (a, b) => [a[0] * a[3] + b[0] * (1 - a[3]), a[1] * a[3] + b[1] * (1 - a[3]), a[2] * a[3] + b[2] * (1 - a[3]), 1];
  const sfondo = el => { const s = []; for (let e = el; e; e = e.parentElement) { const b = parse(getComputedStyle(e).backgroundColor); if (b && b[3] > 0) { s.push(b); if (b[3] >= 1) break; } }
    let c = parse(getComputedStyle(document.documentElement).backgroundColor) || [255, 255, 255, 1]; if (c[3] < 1) c = [255, 255, 255, 1];
    for (let i = s.length - 1; i >= 0; i--) c = mix(s[i], c); return c; };
  const out = [], w = document.createTreeWalker(document.querySelector("#st-pannello"), NodeFilter.SHOW_TEXT);
  while (w.nextNode()) {
    const el = w.currentNode.parentElement; if (!w.currentNode.textContent.trim() || !el.getBoundingClientRect().width) continue;
    const c = getComputedStyle(el), bg = sfondo(el), fg = mix(parse(c.color), bg);
    const L1 = lum(fg), L2 = lum(bg), cr = (Math.max(L1, L2) + .05) / (Math.min(L1, L2) + .05);
    const min = parseFloat(c.fontSize) >= 24 || (+c.fontWeight >= 600 && parseFloat(c.fontSize) >= 18.66) ? 3 : 4.5;
    if (cr < min) out.push(`${cr.toFixed(2)} "${w.currentNode.textContent.trim().slice(0, 24)}"`);
  }
  return out;
}

(async () => {
  const browser = await chromium.launch();
  const C = [];
  const metti = (nome, ok, dettaglio = "") => C.push({nome, ok: !!ok, dettaglio: String(dettaglio).slice(0, 400)});
  const prova = async (nome, fn) => { try { await fn(); } catch (e) { metti(nome, false, e.stack || e); } };

  await prova("avvio", async () => {
    const h = await apri(browser, {tel: true});
    const p = h.page;
    await p.waitForTimeout(60);
    const subito = await p.evaluate(() => ({sagoma: !!document.querySelector("#st-pannello .st-scheletro"),
      tabs: document.querySelectorAll("#st-tabs button").length}));
    metti("sagoma al posto della pagina vuota", subito.sagoma, JSON.stringify(subito));
    metti("sezioni visibili subito (niente salto)", subito.tabs >= 7, subito.tabs);
    await pronta(p); await p.waitForTimeout(600);
    const conta = {}; h.reg.forEach(r => { const k = r.path.split("?")[0]; conta[k] = (conta[k] || 0) + 1; });
    metti("una chiamata sola per info, riepilogo, agenda, avvisi",
          ["/api/studio/info", "/api/studio/riepilogo", "/api/studio/agenda", "/api/studio/avvisi"].every(k => conta[k] === 1), JSON.stringify(conta));
    const info = h.reg.find(r => r.path === "/api/studio/info"), rie = h.reg.find(r => r.path.startsWith("/api/studio/riepilogo"));
    metti("i dati di Oggi partono insieme a /info", info && rie && rie.inizio < info.fine, info && rie ? `${rie.inizio - info.fine}` : "mancano");
    const v = await p.evaluate(() => {
      const st = getComputedStyle(document.getElementById("st"));
      const t = [...document.querySelectorAll(".st-num-oggi button")].map(b => ({top: Math.round(b.getBoundingClientRect().top), cl: b.className, tab: b.dataset.tab}));
      const tag = s => { const e = document.querySelector(s); return e ? getComputedStyle(e, "::before").content : "none"; };
      return {raggio: st.borderTopLeftRadius, pad: st.paddingTop, bg: st.backgroundImage, t, avvisi: document.getElementById("st-pannello").innerText.includes("Golf pronta"),
              sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth};
    });
    metti("la pagina non prende il riquadro .st di app.css", v.raggio === "0px" && v.pad === "0px" && v.bg === "none", JSON.stringify(v));
    metti("numeri di Oggi due per riga sul telefono", v.t.length === 6 && v.t[0].top === v.t[1].top && v.t[1].top < v.t[2].top, JSON.stringify(v.t));
    metti("numeri da fare evidenziati, zeri spenti", /att/.test(v.t[2].cl) && /att/.test(v.t[3].cl) && /zero/.test(v.t[5].cl) && !/att/.test(v.t[1].cl), JSON.stringify(v.t));
    metti("avvisi già nella prima resa di Oggi", v.avvisi);
    metti("niente scorrimento orizzontale", v.sw <= v.cw + 1, `${v.sw}>${v.cw}`);
    await p.tap('.st-num-oggi button[data-tab="magazzino"]');
    await p.waitForFunction(() => document.querySelector('#st-tabs [aria-current="true"]').dataset.tab === "magazzino", null, {timeout: 3000});
    const subitoMag = await p.evaluate(() => !!document.querySelector('#st-pannello[aria-busy="true"]'));
    metti("il numero porta alla sezione e il pannello segnala che carica", subitoMag);
    await sezione(p, "magazzino");
    const mag = await p.evaluate(() => { const r = document.querySelector("tr.st-poco"); return r ? r.cells[0].innerText : ""; });
    metti("sotto scorta scritto per esteso sotto il nome", /sotto scorta/.test(mag), mag);
    metti("nessun errore JavaScript (avvio)", !h.errori.length, h.errori.join(" | "));
    await h.ctx.close();
  });

  await prova("stati e tasti", async () => {
    const h = await apri(browser, {tel: false, lento: {"/api/studio/lavori/1": 900}, over: {"/api/studio/lavori/1": {json: {lavoro: {id: 1, numero: 1, stato: "aperto"}, righe: [], imponibile: 0, iva: 0, totale: 0}}}});
    const p = h.page;
    await pronta(p);
    await p.click('#st-tabs [data-tab="officina"]'); await sezione(p, "officina");
    const segni = await p.evaluate(() => ["aperto", "pronto", "in_lavorazione", "attesa_ricambi"].map(s => {
      const e = document.querySelector(`#st-pannello .st-tag.${s}`); return e ? getComputedStyle(e, "::before").content : "none"; }));
    metti("ogni stato ha un segno oltre al colore", segni.every(c => c && c !== "none" && c !== "normal" && c !== '""'), JSON.stringify(segni));
    const urg = await p.evaluate(() => { const e = document.querySelector("#st-pannello .st-tag.urg"); return e ? getComputedStyle(e).boxShadow : ""; });
    metti("i segni urgenti hanno il bordo", /inset/.test(urg), urg);
    await p.click("#st-pannello [data-lavoro]");
    await p.waitForSelector("#st-dlg[open]");
    const btn = p.locator('#st-dlg button[data-stato="pronto"]');
    await btn.click({noWaitAfter: true});
    const busy = await btn.getAttribute("aria-busy");
    metti("il tasto mostra subito che lavora", busy === "true", busy);
    await p.evaluate(() => Studio.toast("Il server non risponde", "errore"));
    const t = await p.evaluate(() => { const e = document.getElementById("st-toast"); return {tipo: e.dataset.tipo, role: e.getAttribute("role"), segno: getComputedStyle(e, "::before").content, hidden: e.hidden}; });
    metti("avviso di errore riconoscibile (✕, ruolo alert)", t.tipo === "errore" && t.role === "alert" && /✕/.test(t.segno) && !t.hidden, JSON.stringify(t));
    await p.evaluate(() => Studio.toast("Fatto", "ok"));
    const t2 = await p.evaluate(() => getComputedStyle(document.getElementById("st-toast"), "::before").content);
    metti("avviso ok con ✓", /✓/.test(t2), t2);
    await p.evaluate(() => Studio.toast("Neutro"));
    const t3 = await p.evaluate(() => { const e = document.getElementById("st-toast"); return e.dataset.tipo + "|" + getComputedStyle(e, "::before").content; });
    metti("avviso normale senza segno", t3 === "|none", t3);
    metti("nessun errore JavaScript (stati)", !h.errori.length, h.errori.join(" | "));
    await h.ctx.close();
  });

  await prova("toast sul telefono", async () => {
    const h = await apri(browser, {tel: true});
    await pronta(h.page);
    await h.page.evaluate(() => Studio.toast("Caricato", "ok"));
    const r = await h.page.evaluate(() => { const t = document.getElementById("st-toast").getBoundingClientRect(), f = document.getElementById("st-fab").getBoundingClientRect();
      return {top: Math.round(t.top), sopraFab: t.bottom < f.top}; });
    metti("sul telefono l'avviso sta in alto e non copre il cerchio", r.top < 100 && r.sopraFab, JSON.stringify(r));
    await h.page.click("#st-toast");
    metti("l'avviso si chiude toccandolo", await h.page.evaluate(() => document.getElementById("st-toast").hidden));
    await h.ctx.close();
  });

  await prova("errore della sezione", async () => {
    const h = await apri(browser, {tel: true, over: {"/api/studio/lavori": {status: 500, json: {}}}});
    await pronta(h.page);
    await h.page.tap('#st-tabs [data-tab="officina"]'); await sezione(h.page, "officina");
    const r = await h.page.evaluate(() => ({t: document.getElementById("st-pannello").innerText, riprova: !!document.querySelector('#st-pannello .st-errore [data-tab="officina"]')}));
    metti("sezione non caricata: frase chiara e tasto Riprova", r.riprova && /problema/.test(r.t), JSON.stringify(r));
    await h.ctx.close();
  });

  for (const tema of ["light", "dark"]) for (const tel of [true, false]) await prova(`contrasto ${tema}`, async () => {
    const h = await apri(browser, {tel, tema});
    await pronta(h.page);
    const a = await h.page.evaluate(contrasto);
    await h.page.click('#st-tabs [data-tab="officina"]'); await sezione(h.page, "officina");
    const b = await h.page.evaluate(contrasto);
    metti(`contrasto AA ${tema} ${tel ? "telefono" : "computer"} (Oggi, Officina)`, !a.length && !b.length, [...a, ...b].join(" ; "));
    await h.ctx.close();
  });

  await browser.close();
  process.stdout.write(JSON.stringify({controlli: C}));
})().catch(e => { console.error(e); process.exit(1); });
