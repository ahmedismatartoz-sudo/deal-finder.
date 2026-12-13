/* Skovo Studio, ondata 3 "manuale": la pagina con studio_base.css (la parte di app.css che serve a Studio) deve
   sembrare IDENTICA a quella con app.css intero.
   Uso: node tests/studio_ondata3_stile_sim.js <risultati.json> [cartella_screenshot]
   Per ogni stato (sezioni, scheda di lavoro, «Altro», assistente aperto, mini-modulo dei dati fiscali; telefono e PC;
   tema chiaro e scuro) apre la pagina due volte (A = app.css, B = studio_base.css) e confronta lo stile calcolato di
   OGNI elemento (anche ::before e ::after) e lo screenshot. Poi misura byte di CSS e tempo al primo disegno (FCP) con
   rete lenta simulata, su un piccolo server HTTP vero. Nessuna rete esterna. */
"use strict";
const fs = require("fs");
const path = require("path");
const http = require("http");
const {chromium} = require("playwright");
const Q8 = require("./studio_q8_sim.js");

const OUT = process.argv[2] || "-";
const FOTO = process.argv[3] || "";
const STATICO = Q8.STATICO;
const MODULI = fs.readdirSync(STATICO).filter(f => /^studio_.+\.js$/.test(f) && f !== "studio_sw.js").sort();

const LINK = /<link rel="stylesheet" href="\/static\/scovo\/(?:app|studio_base)\.css\?v=[^"]*">/;
const conStile = (html, quale) => html.replace(LINK, `<link rel="stylesheet" href="/static/scovo/${quale}.css?v=q8">`)
  .replace("</head>", MODULI.map(m => `<script src="/static/scovo/${m}?v=q8" defer></script>`).join("") + "</head>");

/* lo stile calcolato di tutta la pagina: per ogni elemento visibile nel DOM, tutte le proprietà (e dei ::before/::after) */
function fotografaStile() {
  const props = s => { const o = {}; for (let i = 0; i < s.length; i++) { const k = s[i]; o[k] = s.getPropertyValue(k); } return o; };
  const via = new Set(["transition", "transition-duration", "transition-delay", "animation-play-state"]);
  const out = {};
  const els = [document.documentElement, ...document.querySelectorAll("body, body *")];
  const visti = {};                       /* chiave per firma (tag#id.classi + n-esima), non per posizione: un modulo
                                             può inserire il suo nodo un attimo prima o dopo, lo stile è quello che conta */
  els.forEach(e => {
    const firma = e.tagName + (e.id ? "#" + e.id : "") + (typeof e.className === "string" && e.className ? "." + e.className.trim().split(/\s+/).join(".") : "");
    visti[firma] = (visti[firma] || 0) + 1;
    const id = firma + "#" + visti[firma];
    const p = props(getComputedStyle(e));
    for (const k of via) delete p[k];
    out[id] = p;
    for (const ps of ["::before", "::after"]) {
      const s = getComputedStyle(e, ps);
      if (s.content && s.content !== "none" && s.content !== "normal") out[id + ps] = props(s);
    }
  });
  return out;
}

const STATI = [];
const stato = (nome, opt, fn) => STATI.push({nome, opt, fn});
const TABS = ["oggi", "officina", "agenda", "magazzino", "stock", "germania", "conti"];
for (const vp of ["tel", "pc"]) for (const tema of ["light", "dark"]) {
  for (const t of TABS) stato(`${t}-${vp}-${tema}`, {vp, tema}, async h => { await Q8.tab(h, t); });
  stato(`scheda-${vp}-${tema}`, {vp, tema}, async h => { await Q8.tab(h, "officina"); await Q8.tocca(h, '[data-lavoro="1"]', {dopo: 400}); });
  stato(`fiscali-${vp}-${tema}`, {vp, tema, over: {"/api/studio/lavori/1/fattura": {json: {ok: false, motivo: "per la fattura mancano: codice fiscale o partita IVA, CAP",
      campi: ["codice_fiscale", "cap"], cliente_id: 5, cliente: "Mario Rossi"}}}}, async h => {
    await Q8.tab(h, "officina"); await Q8.tocca(h, '[data-lavoro="1"]', {dopo: 300});
    await Q8.tocca(h, "#st-dlg [data-fattura]"); await Q8.tocca(h, "#st-lav-out [data-fattura-si]", {dopo: 400});
  });
}
stato("scheda-altro-tel-light", {vp: "tel"}, async h => { await Q8.tab(h, "officina"); await Q8.tocca(h, '[data-lavoro="1"]', {dopo: 300}); await Q8.tocca(h, "#st-dlg [data-lav-altro]", {dopo: 300}); });
stato("assistente-tel-light", {vp: "tel"}, async h => { await h.page.evaluate(() => document.getElementById("st-jarvis").classList.add("aperto")); await h.page.waitForTimeout(400); });
stato("assistente-tel-dark", {vp: "tel", tema: "dark"}, async h => { await h.page.evaluate(() => document.getElementById("st-jarvis").classList.add("aperto")); await h.page.waitForTimeout(400); });
stato("altro-sezioni-tel-light", {vp: "tel"}, async h => { await Q8.tocca(h, "#st-tabs [data-altro]", {dopo: 400}); });
stato("pc1024-oggi-light", {vp: "pc1024"}, async () => {});
stato("tel360-oggi-light", {vp: "tel360"}, async () => {});

async function fotografa(browser, s, quale) {
  const h = await Q8.apri(browser, {...s.opt, html: x => conStile(x, quale)});
  await h.page.waitForTimeout(300);
  await s.fn(h);
  await h.page.waitForTimeout(500);                         /* animazioni d'entrata finite */
  /* animazioni: quelle che finiscono si portano alla fine, quelle infinite (il cerchio che respira) ferme all'inizio */
  await h.page.evaluate(() => document.getAnimations({subtree: true}).forEach(a => {
    try { if (a.effect && a.effect.getComputedTiming().endTime === Infinity) { a.pause(); a.currentTime = 0; } else a.finish(); } catch (e) {} }));
  await h.page.waitForTimeout(60);
  const st = await h.page.evaluate(fotografaStile);
  const png = await h.page.screenshot({animations: "disabled", caret: "hide"});
  await h.ctx.close();
  return {st, png};
}

/* unione ondata 4 parte 2: sul PC le frasi d'esempio stanno in una riga che scorre (ondata4-giornata) e Chromium
   disegna quel riquadro che scorre (e la riga del campo sotto) con un'anti-scalettatura che varia da un caricamento
   all'altro: qualche decina di pixel sui bordi tondi, fino a ~25 livelli, a caso, sia con app.css sia con
   studio_base.css (provato: senza la riga che scorre gli screenshot tornano identici). Lo stile calcolato resta
   confrontato tutto, proprietà per proprietà. Uguali = al massimo 200 pixel diversi e di non più di 40 livelli: un
   cambio di stile vero sposta o ricolora ben di più. */
async function quasiUguali(browser, a, b) {
  const page = await browser.newPage();
  try {
    return await page.evaluate(async ([x, y]) => {
      const leggi = async s => { const i = new Image(); i.src = "data:image/png;base64," + s; await i.decode();
        const c = document.createElement("canvas"); c.width = i.width; c.height = i.height;
        const g = c.getContext("2d", {willReadFrequently: true}); g.drawImage(i, 0, 0);
        return {w: i.width, h: i.height, d: g.getImageData(0, 0, i.width, i.height).data}; };
      const A = await leggi(x), B = await leggi(y);
      if (A.w !== B.w || A.h !== B.h) return false;
      let n = 0;
      for (let k = 0; k < A.d.length; k += 4) {
        const m = Math.max(Math.abs(A.d[k] - B.d[k]), Math.abs(A.d[k + 1] - B.d[k + 1]), Math.abs(A.d[k + 2] - B.d[k + 2]));
        if (m > 40) return false;
        if (m && ++n > 200) return false;
      }
      return true;
    }, [a.toString("base64"), b.toString("base64")]);
  } finally { await page.close(); }
}

function confronta(a, b) {
  const diff = [];
  const chiavi = new Set([...Object.keys(a), ...Object.keys(b)]);
  for (const k of chiavi) {
    if (!a[k] || !b[k]) { diff.push(`${k}: ${a[k] ? "solo con app.css" : "solo con studio_base.css"}`); continue; }
    for (const p of new Set([...Object.keys(a[k]), ...Object.keys(b[k])]))
      if (a[k][p] !== b[k][p]) diff.push(`${k} ${p}: «${a[k][p]}» -> «${b[k][p]}»`);
  }
  return diff;
}

/* ---------------------------------------------------------------- misura: byte e primo disegno su rete lenta */
function server() {
  return new Promise(res => {
    const srv = http.createServer((req, r) => {
      const u = new URL(req.url, "http://x");
      if (u.pathname.startsWith("/studio-")) {
        const quale = u.pathname.slice(8);
        const html = conStile(fs.readFileSync(path.join(STATICO, "studio.html"), "utf8").replace(/__V__/g, "m"), quale)
          .replace(/<script src="\/static\/scovo\/studio_[^"]+" defer><\/script>/g, "");
        r.writeHead(200, {"content-type": "text/html; charset=utf-8"}); return r.end(html);
      }
      if (u.pathname.startsWith("/static/scovo/")) {
        const f = path.join(STATICO, path.basename(u.pathname));
        if (!fs.existsSync(f)) { r.writeHead(404); return r.end(); }
        r.writeHead(200, {"content-type": f.endsWith(".css") ? "text/css" : f.endsWith(".js") ? "application/javascript" : "application/octet-stream"});
        return r.end(fs.readFileSync(f));
      }
      r.writeHead(200, {"content-type": "application/json"}); r.end("{}");
    });
    srv.listen(0, "127.0.0.1", () => res(srv));
  });
}
async function misura(browser, porta, quale, giri = 5) {
  const fcp = [], css = [];
  for (let i = 0; i < giri; i++) {
    const ctx = await browser.newContext({viewport: {width: 390, height: 844}, isMobile: true, hasTouch: true});
    const page = await ctx.newPage();
    const cdp = await ctx.newCDPSession(page);
    await cdp.send("Network.enable");
    await cdp.send("Network.setCacheDisabled", {cacheDisabled: true});
    /* telefono in officina con poco campo: 4G scarso (400 ms, 1,6 Mbit/s) */
    await cdp.send("Network.emulateNetworkConditions", {offline: false, latency: 400, downloadThroughput: 1.6e6 / 8, uploadThroughput: 750e3 / 8});
    let byte = 0;
    const tipi = {};
    cdp.on("Network.responseReceived", e => { tipi[e.requestId] = e.type; });
    cdp.on("Network.loadingFinished", e => { if (tipi[e.requestId] === "Stylesheet") byte += e.encodedDataLength; });
    await page.goto(`http://127.0.0.1:${porta}/studio-${quale}`, {waitUntil: "load"});
    await page.waitForTimeout(200);
    const v = await page.evaluate(() => (performance.getEntriesByName("first-contentful-paint")[0] || {}).startTime || 0);
    fcp.push(v); css.push(byte);
    await ctx.close();
  }
  fcp.sort((a, b) => a - b);
  return {fcp_mediana_ms: Math.round(fcp[Math.floor(fcp.length / 2)]), fcp_ms: fcp.map(Math.round), css_byte: css[0]};
}

(async () => {
  const browser = await chromium.launch();
  const risultati = [];
  for (const s of STATI) {
    let err = [], pixel = null;
    try {
      const a = await fotografa(browser, s, "app");
      const b = await fotografa(browser, s, "studio_base");
      err = confronta(a.st, b.st);
      pixel = a.png.equals(b.png) || await quasiUguali(browser, a.png, b.png);
      if (FOTO && /^(oggi-tel-light|scheda-tel-light|fiscali-tel-light|oggi-pc-light|scheda-pc-dark)$/.test(s.nome)) {
        fs.writeFileSync(path.join(FOTO, `stile_${s.nome}_prima.png`), a.png);
        fs.writeFileSync(path.join(FOTO, `stile_${s.nome}_dopo.png`), b.png);
      }
      if (!pixel && !err.length) err.push("screenshot diverso con lo stesso stile calcolato");
    } catch (e) { err.push(String(e && e.message || e).split("\n")[0]); }
    risultati.push({nome: s.nome, ok: !err.length, pixel_uguali: pixel, errori: err.slice(0, 12), n_diff: err.length});
  }
  const srv = await server();
  const porta = srv.address().port;
  let misure = null;
  try {
    const prima = await misura(browser, porta, "app"), dopo = await misura(browser, porta, "studio_base");
    misure = {prima, dopo, app_css_byte: fs.statSync(path.join(STATICO, "app.css")).size, base_css_byte: fs.statSync(path.join(STATICO, "studio_base.css")).size};
  } catch (e) { misure = {errore: String(e && e.message || e)}; }
  srv.close();
  await browser.close();
  const testo = JSON.stringify({stati: risultati, misure}, null, 1);
  if (OUT === "-") process.stdout.write(testo); else fs.writeFileSync(OUT, testo);
  const ko = risultati.filter(r => !r.ok);
  process.stderr.write(`stati ${risultati.length}, diversi ${ko.length}\n` + ko.map(r => ` - ${r.nome}: ${r.errori.slice(0, 4).join(" ; ")}`).join("\n")
    + "\nmisure: " + JSON.stringify(misure) + "\n");
})().catch(e => { process.stderr.write("ERRORE " + (e.stack || e) + "\n"); process.exit(2); });
