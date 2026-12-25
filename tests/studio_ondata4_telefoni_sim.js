/* Ondata 4 telefoni: Studio sui profili dei telefoni veri di Playwright (iPhone 13/15/SE, Pixel 7, Galaxy, iPad), con
   tacca e barra in basso emulate (safe area), tema scuro, testo grande (zoom 200%), orizzontale, rete assente e lenta,
   bozze, ritorno dopo ore, versione nuova, service worker (pagina senza rete, aggiornamento), notifiche e microfono.
   Motore: WebKit di Playwright se è installato, altrimenti Chromium con user agent, schermo e tocco del telefono
   (il risultato dice quale: "motore").
   Uso: node tests/studio_ondata4_telefoni_sim.js [cartella_screenshot]  -> JSON {ok, motore, controlli:[{nome, ok, info}]} */
"use strict";
const {nuova} = require("./pagina_nuova.js");
const fs = require("fs");
const path = require("path");
const pw = require("playwright");
const STATICO = process.env.STATICO || path.resolve(__dirname, "../dealfinder/web/static/scovo");   /* STATICO=...: prova una copia (es. la versione di prima) */
const FOTO = process.argv[2] || "";
let BASE = "http://localhost:8765";                 /* localhost = contesto sicuro: service worker e notifiche ci sono */
const MODULI = ["studio_prezzi.js", "studio_posta.js", "studio_notifiche.js", "studio_crm.js", "studio_video.js", "studio_officina.js",
  "studio_passaggi.js", "studio_auto.js", "studio_portali.js", "studio_browser.js", "studio_conti.js", "studio_su_misura.js",
  "studio_tutto.js", "studio_social.js", "studio_sito.js", "studio_permuta.js", "studio_b2b.js"];
const TIPI = {".js": "application/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png", ".webmanifest": "application/manifest+json"};
const oggi = new Date().toISOString().slice(0, 10);
const DISPOSITIVI = ["iPhone 13", "iPhone 15", "iPhone SE", "iPhone SE (3rd gen)", "Pixel 7", "Galaxy S24", "Galaxy S9+", "iPad (gen 7)", "iPad Mini"];
/* tacca e barra di sistema (px CSS) come sui telefoni veri */
const BORDI = {"iPhone 13": [47, 34], "iPhone 15": [59, 34], "iPhone SE": [20, 0], "iPhone SE (3rd gen)": [20, 0], "Pixel 7": [32, 24],
  "Galaxy S24": [30, 20], "Galaxy S9+": [24, 0], "iPad (gen 7)": [20, 0], "iPad Mini": [24, 20]};

const R = [];
const ok = (nome, cond, info) => { R.push({nome, ok: !!cond, info: cond ? "" : String(info == null ? "" : typeof info === "string" ? info : JSON.stringify(info)).slice(0, 400)}); return !!cond; };
const attendi = ms => new Promise(r => setTimeout(r, ms));

function apiBase() {
  return {
    "/api/studio/info": {salone: "WRC Auto", voce: false, ai: true, impostazioni: {operatori: ["Luca"]}},
    "/api/studio/avvisi": {avvisi: []},
    "/api/studio/riepilogo": {data: "13/12/2026", appuntamenti_oggi: [{id: 2, titolo: "Tagliando Panda", inizio: oggi + "T15:00+01:00"}], lavori_aperti: 3,
      lavori_pronti_da_avvisare: [], lavori_in_attesa_ricambi: [], auto_in_vendita: 4, auto_ferme_oltre_60: 1, ricambi_sotto_scorta: 2, avvisi: []},
    "/api/studio/lavori": {lavori: [{id: 1, numero: 1, marca: "Fiat", modello: "Panda", targa: "AB123CD", cliente: "Mario Rossi", descrizione: "Tagliando", stato: "aperto", totale: 100}]},
    "/api/studio/agenda": {appuntamenti: [{id: 2, tipo: "officina", titolo: "Tagliando", inizio: oggi + "T15:00+01:00", durata_min: 60, fonte: "studio"}]},
    "/api/studio/notifiche": {configurate: false, chiave_pubblica: null, tipi: {}, nomi_tipi: {promemoria: "Promemoria"}, telefoni: []},
    "/api/studio/notifiche/promemoria": {promemoria: []},
    "/api/studio/chiedi": {risposta: "Fatto, ci penso io."},
    "/api/studio/accetta": {ok: true},
  };
}

/* il "server": pagina, file, API finte; st.offline = rete staccata; st.versione = versione dei file sulla pagina */
/* un server vero su localhost (porta libera): così anche il service worker e i suoi aggiornamenti passano di qui */
const http = require("http");
let ATTUALE = null;
function rispondi(req, res) {
  const st = ATTUALE || {}, u = new URL(req.url, BASE);
  const manda = (stato, tipo, corpo, h = {}) => { res.writeHead(stato, {"Content-Type": tipo, ...h}); res.end(corpo); };
  st.conta = st.conta || {}; st.conta[u.pathname] = (st.conta[u.pathname] || 0) + 1;
  const via = () => {
    if (u.pathname === "/studio") return manda(200, "text/html; charset=utf-8", nuova(fs.readFileSync(path.join(STATICO, "studio.html"), "utf8").replace(/__V__/g, st.versione))
      .replace("</head>", MODULI.map(m => `<script src="/static/scovo/${m}?v=${st.versione}" defer></script>`).join("") + "</head>"), {"Cache-Control": "no-cache"});
    if (u.pathname === "/studio-sw.js") return manda(200, "text/javascript", st.sw, {"Cache-Control": "no-cache", "Service-Worker-Allowed": "/studio"});
    if (u.pathname === "/studio.webmanifest") return manda(200, "application/manifest+json", fs.readFileSync(path.join(STATICO, "studio.webmanifest")));
    if (u.pathname.startsWith("/static/scovo/")) {
      const f = path.join(STATICO, path.basename(u.pathname));
      return fs.existsSync(f) ? manda(200, TIPI[path.extname(f)] || "text/plain", fs.readFileSync(f)) : manda(404, "text/plain", "");
    }
    if (st.stati && st.stati[u.pathname]) return manda(st.stati[u.pathname], "application/json", "{}");
    if (st.api && st.api[u.pathname]) return manda(200, "application/json", JSON.stringify(st.api[u.pathname]));
    return manda(u.pathname.startsWith("/api/") ? 200 : 204, "application/json", u.pathname.startsWith("/api/") ? "{}" : "");
  };
  const r = st.ritardo && st.ritardo[u.pathname];
  if (r) setTimeout(via, r); else via();
}
async function monta(ctx, st) {
  st.conta = {}; st.api = st.api || apiBase(); st.versione = st.versione || "v1"; st.sw = st.sw || fs.readFileSync(path.join(STATICO, "studio_sw.js"), "utf8");
  ATTUALE = st;
  /* fuori da localhost (caratteri, foto dei portali): niente rete */
  await ctx.route(u => !String(u).startsWith(BASE), r => r.fulfill({status: 204, body: ""}));
  /* rete staccata: anche le richieste già in coda falliscono */
  await ctx.route(u => String(u).startsWith(BASE), r => st.offline ? r.abort("internetdisconnected") : r.continue());
}
const conVoce = () => { const api = apiBase(); api["/api/studio/info"] = {...api["/api/studio/info"], voce: true}; return {api}; };
function iniziale(opz = {}) {
  return ({ascolto, benvenuto}) => {
    try {
      localStorage.setItem("scovo.token", JSON.stringify("t"));
      localStorage.setItem("scovo.studio.ascolto", JSON.stringify(ascolto || "tocco"));
      if (benvenuto !== false) localStorage.setItem("scovo.studio.benvenuto", "1");
      const d = new Date();
      localStorage.setItem("scovo.studio.giornata", JSON.stringify(d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0")));
    } catch (e) {}
  };
}
async function contesto(browser, motore, nome, opz = {}) {
  const d = {...pw.devices[nome]}; delete d.defaultBrowserType;
  if (opz.zoom) { d.viewport = {width: Math.round(d.viewport.width / opz.zoom), height: Math.round(d.viewport.height / opz.zoom)}; d.deviceScaleFactor *= opz.zoom; d.screen = undefined; }
  if (opz.oriz) d.viewport = {width: d.viewport.height, height: d.viewport.width};
  const ctx = await browser.newContext({...d, locale: "it-IT", colorScheme: opz.scuro ? "dark" : "light", serviceWorkers: opz.sw ? "allow" : "block", ...(opz.ctx || {})});
  await ctx.addInitScript(iniziale(), {ascolto: opz.ascolto, benvenuto: opz.benvenuto});
  if (opz.init) await ctx.addInitScript(opz.init.fn, opz.init.arg);
  const st = opz.st || {};
  await monta(ctx, st);
  const page = await ctx.newPage();
  page.errori = [];
  page.on("pageerror", x => page.errori.push(x.message));
  const bordi = opz.bordi || BORDI[nome] || [0, 0];
  if (motore === "chromium") {
    page.cdp = await ctx.newCDPSession(page);
    try { await page.cdp.send("Emulation.setSafeAreaInsetsOverride", {insets: {top: bordi[0], bottom: bordi[1], left: 0, right: 0}}); page.safe = true; } catch (e) { page.safe = false; }
  }
  return {ctx, page, st, bordi};
}
async function apri(page, q = "") { await page.goto(BASE + "/studio" + q, {waitUntil: "domcontentloaded"}); await page.waitForTimeout(1200); }
/* 25/12: la pagina che vede il titolare: barra in basso con «Altro» sul telefono, colonna a sinistra sugli schermi larghi (#st-tabs) */
const altroTasto = page => page.locator("#st-tabs [data-altro]");
async function vaiSezione(page, t) {
  const b = page.locator(`#st-tabs [data-tab="${t}"]`);
  if (await b.isVisible()) await b.tap();
  else { await altroTasto(page).tap(); await page.waitForTimeout(400); await page.locator(`#st-altro [data-tab="${t}"]`).tap(); }
  await page.waitForTimeout(500);
}
async function apriAccettazione(page) {
  await page.evaluate(() => Studio.finestraAccetta());
  await page.waitForTimeout(400);
}
const foto = async (page, nome) => { if (FOTO) { await page.waitForTimeout(250); await page.screenshot({path: path.join(FOTO, `telefoni_${nome}.png`)}); } };
const slug = s => s.replace(/[^A-Za-z0-9]+/g, "_").replace(/^_|_$/g, "");

/* ------------------------------------------------------------------ per ogni dispositivo */
async function dispositivo(browser, motore, nome) {
  const {ctx, page, bordi} = await contesto(browser, motore, nome);
  const n = slug(nome);
  await apri(page);
  const m = await page.evaluate(() => {
    const de = document.documentElement, H = innerHeight, W = innerWidth, vis = e => !!(e && (e.offsetWidth || e.offsetHeight));
    const top = document.querySelector(".st-top"), rt = top.getBoundingClientRect(), nav = document.querySelector("#st-tabs"), rn = nav.getBoundingClientRect();
    const tasti = [...document.querySelectorAll("#st-tabs button")].filter(vis);
    const altro = nav.querySelector("[data-altro]"), ra = altro && vis(altro) ? altro.getBoundingClientRect() : null;
    return {H, W, sw: de.scrollWidth, cw: de.clientWidth, topTop: Math.round(rt.top), topBottom: Math.round(rt.bottom), navTop: Math.round(rn.top), navBottom: Math.round(rn.bottom),
      topPad: parseFloat(getComputedStyle(top).paddingTop), vecchia: vis(document.querySelector(".sx-nav")),
      tagliati: tasti.filter(b => b.scrollWidth > b.clientWidth + 1).map(b => b.textContent.trim()),
      bassi: tasti.filter(b => b.getBoundingClientRect().height < 44).map(b => b.textContent.trim() || b.getAttribute("aria-label")),
      sovrapposti: tasti.some((b, i) => tasti.some((c, j) => { if (i >= j || b.contains(c) || c.contains(b)) return false;
        const x = b.getBoundingClientRect(), y = c.getBoundingClientRect(); return x.left < y.right - 1 && y.left < x.right - 1 && x.top < y.bottom - 1 && y.top < x.bottom - 1; })),
      altro: ra ? {l: Math.round(ra.left), r: Math.round(ra.right)} : null, telefono: matchMedia("(max-width: 979px)").matches,
      campiPiccoli: [...document.querySelectorAll("input:not([type=checkbox]):not([type=radio]), select, textarea")].filter(i => i.offsetParent)
        .filter(i => parseFloat(getComputedStyle(i).fontSize) < 16).map(i => i.name || i.id)};
  });
  ok(`${nome}: niente scorrimento di lato`, m.sw <= m.cw + 1, m);
  const basso = !!m.altro;                                                 /* telefono: barra in basso; tablet largo: colonna */
  ok(`${nome}: navigazione tutta dentro lo schermo`, !m.vecchia && m.navTop >= 0 && (!basso || (m.navTop > m.H / 2 && m.navBottom <= m.H - bordi[1] + 1)), m);
  ok(`${nome}: intestazione sotto la tacca (safe area in alto)`, m.topPad >= bordi[0], m);
  ok(`${nome}: nomi delle sezioni interi e non sovrapposti`, !m.tagliati.length && !m.sovrapposti, m);
  ok(`${nome}: tasti della barra da almeno 44 px`, !basso || !m.bassi.length, m.bassi);
  ok(`${nome}: «Altro» tutto in vista`, !basso || (m.altro.l >= 0 && m.altro.r <= m.W + 1), m.altro);
  ok(`${nome}: campi a 16 px (iOS non ingrandisce)`, !m.campiPiccoli.length, m.campiPiccoli);
  await foto(page, n);
  /* «Altro»: il foglio con tutte le altre sezioni, si chiude toccando fuori */
  let a = {vis: true, n: 99, bassi: 0, dentro: true}, chiuso = true;
  if (basso) {
    await altroTasto(page).tap(); await page.waitForTimeout(700);
    a = await page.evaluate(() => { const f = document.getElementById("st-altro"), r = f.getBoundingClientRect(), t = [...f.querySelectorAll("[data-tab]")];
      return {vis: !f.hidden, n: t.length, bassi: t.filter(x => x.getBoundingClientRect().height < 44).length, dentro: r.left >= -1 && r.right <= innerWidth + 1 && r.bottom <= innerHeight + 1 && r.top >= 0}; });
    await foto(page, n + "_altro");
    await page.touchscreen.tap(30, 20); await page.waitForTimeout(700);
    chiuso = await page.evaluate(() => { const f = document.getElementById("st-altro"); return f.hidden || !f.offsetHeight || f.getBoundingClientRect().top >= innerHeight - 1; });
  }
  ok(`${nome}: «Altro» apre le altre sezioni`, a.vis && a.n >= 20 && !a.bassi && a.dentro, a);
  ok(`${nome}: «Altro» si chiude toccando fuori`, chiuso);
  /* in una sezione: il microfono (e «Guidami») stanno sopra la barra di sistema e non coprono i tasti */
  await vaiSezione(page, "officina");
  const f = await page.evaluate(() => { const fab = document.getElementById("st-fab"), r = fab.getBoundingClientRect(), H = innerHeight;
    const sotto = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2), g = document.querySelector(".sx-assist"), rg = g && g.offsetWidth ? g.getBoundingClientRect() : null;
    const copre = (x, y) => x.left < y.right - 1 && y.left < x.right - 1 && x.top < y.bottom - 1 && y.top < x.bottom - 1;
    const tasti = [...document.querySelectorAll("#st-pannello button, #st-pannello a.st-btn")].filter(b => b.offsetWidth).map(b => b.getBoundingClientRect()).filter(b => b.bottom > 0 && b.top < H);
    return {H, bottom: Math.round(r.bottom), libero: !!sotto && !!sotto.closest("#st-fab"), assist: rg ? Math.round(rg.bottom) : null,
            accavallati: !!rg && copre(r, rg), coperti: tasti.filter(b => copre(r, b) || (rg && copre(rg, b))).length}; });
  ok(`${nome}: microfono sopra la barra di sistema (safe area in basso)`, f.bottom <= f.H - bordi[1] + 1 && (f.assist == null || f.assist <= f.H - bordi[1] + 1), f);
  ok(`${nome}: microfono si tocca e non copre «Guidami»`, f.libero && !f.accavallati, f);
  /* finestra dell'accettazione + tastiera che sale: il campo toccato resta in vista */
  await apriAccettazione(page);
  const d = await page.evaluate(() => { const g = document.getElementById("st-dlg"), r = g.getBoundingClientRect(), x = g.querySelector("[data-chiudi]").getBoundingClientRect();
    return {open: g.open, bottom: Math.round(r.bottom), top: Math.round(r.top), H: innerHeight, x: Math.min(x.width, x.height),
      piccoli: [...g.querySelectorAll("input:not([type=checkbox]):not([type=file]), select, textarea")].filter(i => parseFloat(getComputedStyle(i).fontSize) < 16).map(i => i.name)}; });
  ok(`${nome}: accettazione aperta, dentro lo schermo, X da 44 px`, d.open && d.top >= 0 && d.bottom <= d.H + 1 && d.x >= 44 && !d.piccoli.length, d);
  const vp = page.viewportSize();
  const tastiera = Math.round(vp.height * 0.42);
  await page.locator('#st-dlg input[name="telefono"]').tap();
  await page.setViewportSize({width: vp.width, height: vp.height - tastiera});         /* la tastiera ridimensiona la pagina */
  await page.waitForTimeout(800);
  const k = await page.evaluate(() => { const i = document.querySelector('#st-dlg input[name="telefono"]'), r = i.getBoundingClientRect(), g = document.getElementById("st-dlg").getBoundingClientRect();
    return {top: Math.round(r.top), bottom: Math.round(r.bottom), H: innerHeight, focus: document.activeElement === i, dlgTop: Math.round(g.top), dlgBottom: Math.round(g.bottom)}; });
  ok(`${nome}: con la tastiera su il campo toccato si vede`, k.focus && k.top >= 0 && k.bottom <= k.H && k.dlgBottom <= k.H + 1, k);
  await foto(page, n + "_tastiera");
  await page.setViewportSize(vp);
  await page.waitForTimeout(200);
  ok(`${nome}: nessun errore nella pagina`, !page.errori.length, page.errori);
  await ctx.close();
}

/* ------------------------------------------------------------------ prove una volta sola */
async function scuro(browser, motore) {
  const {ctx, page} = await contesto(browser, motore, "iPhone 15", {scuro: true});
  await apri(page);
  const s = await page.evaluate(() => {
    const lum = c => { const m = String(c).match(/[\d.]+/g).map(Number); const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
      return 0.2126 * f(m[0]) + 0.7152 * f(m[1]) + 0.0722 * f(m[2]); };
    const contrasto = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
    const bg = getComputedStyle(document.body).backgroundColor;
    const pm = document.querySelector(".pm-grande");
    const acc = getComputedStyle(document.documentElement);
    const hex = h => { h = h.trim().replace("#", ""); return `rgb(${parseInt(h.slice(0, 2), 16)},${parseInt(h.slice(2, 4), 16)},${parseInt(h.slice(4, 6), 16)})`; };
    const metas = [...document.querySelectorAll('meta[name="theme-color"]')].map(m => [m.media, m.content]);
    return {bgLum: lum(bg), pm: pm ? Math.min(contrasto(getComputedStyle(pm).color, hex(acc.getPropertyValue("--st-acc"))), contrasto(getComputedStyle(pm).color, hex(acc.getPropertyValue("--st-acc-2")))) : null,
            testo: contrasto(getComputedStyle(document.querySelector(".st-card h2") || document.body).color, getComputedStyle(document.querySelector(".st-card") || document.body).backgroundColor), metas};
  });
  /* la leggibilità col telefono scuro la misura tutte le sezioni in tests/test_studio_tutte_le_sezioni.py (tel_scuro) */
  ok("tema scuro: la pagina resta chiara e coerente (barra del telefono bianca)", s.metas.every(m => /#fff/i.test(m[1])), s);
  ok("tema scuro: «Valuta permuta» leggibile (contrasto ≥ 4.5)", s.pm == null || s.pm >= 4.5, s);
  ok("tema scuro: colore della barra del telefono chiaro e scuro", s.metas.some(m => /dark/.test(m[0])) && s.metas.some(m => /light/.test(m[0])), s.metas);
  await foto(page, "iPhone_15_scuro");
  await apriAccettazione(page);
  await foto(page, "iPhone_15_scuro_finestra");
  await ctx.close();
}
async function testoGrande(browser, motore) {
  for (const nome of ["iPhone 13", "Pixel 7", "iPhone SE (3rd gen)"]) {
    const {ctx, page} = await contesto(browser, motore, nome, {zoom: 2});
    await apri(page); if (nome === "iPhone 13") await foto(page, "testo200");
    const m = await page.evaluate(() => { const W = innerWidth, vis = e => !!(e && (e.offsetWidth || e.offsetHeight));
      const tasti = [...document.querySelectorAll("#st-tabs button")].filter(vis);
      const sovrapposti = tasti.some((b, i) => tasti.some((c, j) => { if (i >= j || b.contains(c) || c.contains(b)) return false;
        const x = b.getBoundingClientRect(), y = c.getBoundingClientRect(); return x.left < y.right - 1 && y.left < x.right - 1 && x.top < y.bottom - 1 && y.top < x.bottom - 1; }));
      const a = document.querySelector("#st-tabs [data-altro]").getBoundingClientRect();
      return {W, sw: document.documentElement.scrollWidth, tagliati: tasti.filter(b => b.scrollWidth > b.clientWidth + 1).map(b => b.textContent), sovrapposti,
              altro: [Math.round(a.left), Math.round(a.right)]}; });
    ok(`testo grande 200% (${nome}): niente scorrimento di lato`, m.sw <= m.W + 1, m);
    ok(`testo grande 200% (${nome}): sezioni intere e non sovrapposte`, !m.tagliati.length && !m.sovrapposti, m);
    ok(`testo grande 200% (${nome}): «Altro» sempre in vista`, m.altro[0] >= 0 && m.altro[1] <= m.W + 1, m);
    /* il menu «Altro» scorre col dito fino all'ultima sezione */
    await altroTasto(page).tap(); await page.waitForTimeout(300);
    const ultima = await page.evaluate(() => { const f = document.getElementById("st-altro"); for (const e of [f, ...f.querySelectorAll("*")]) if (e.scrollHeight > e.clientHeight + 2 && /auto|scroll/.test(getComputedStyle(e).overflowY)) e.scrollTop = e.scrollHeight;
      const t = [...f.querySelectorAll("button")].pop().getBoundingClientRect(), r = f.getBoundingClientRect();
      return {t: Math.round(t.top), b: Math.round(t.bottom), fb: Math.round(r.bottom), H: innerHeight}; });
    ok(`testo grande 200% (${nome}): scorrendo «Altro» si arriva all'ultima sezione`, ultima.b <= ultima.fb + 2 && ultima.b <= ultima.H + 1 && ultima.t >= 0, ultima);
    if (nome === "iPhone 13") await foto(page, "iPhone_13_testo_200");
    await ctx.close();
  }
}
async function orizzontale(browser, motore) {
  for (const nome of ["iPhone 13", "Pixel 7"]) {
    const {ctx, page} = await contesto(browser, motore, nome, {oriz: true, bordi: [0, 21]});
    await apri(page);
    const m = await page.evaluate(() => { const b = document.querySelector(".st-top").getBoundingClientRect(); return {sw: document.documentElement.scrollWidth, W: innerWidth, H: innerHeight, bt: Math.round(b.top), bh: Math.round(b.height)}; });
    ok(`orizzontale (${nome}): barra in alto, bassa, niente scorrimento di lato`, m.sw <= m.W + 1 && m.bt <= 0 && m.bh <= 90, m);
    await apriAccettazione(page);
    await page.locator('#st-dlg input[name="targa"]').fill("AB123CD");
    const d = await page.evaluate(() => { const r = document.getElementById("st-dlg").getBoundingClientRect(); return {t: Math.round(r.top), b: Math.round(r.bottom), H: innerHeight}; });
    ok(`orizzontale (${nome}): la finestra sta nello schermo`, d.t >= 0 && d.b <= d.H + 1, d);
    if (nome === "iPhone 13") await foto(page, "iPhone_13_orizzontale");
    const vp = page.viewportSize();
    await page.setViewportSize({width: vp.height, height: vp.width});              /* si gira il telefono con la finestra aperta */
    await page.waitForTimeout(400);
    const g = await page.evaluate(() => ({open: document.getElementById("st-dlg").open, targa: (document.querySelector('#st-dlg input[name="targa"]') || {}).value,
      sw: document.documentElement.scrollWidth, W: innerWidth}));
    ok(`girando il telefono (${nome}) la finestra e quello scritto restano`, g.open && g.targa === "AB123CD" && g.sw <= g.W + 1, g);
    await ctx.close();
  }
}
async function reteAssente(browser, motore) {
  const {ctx, page, st} = await contesto(browser, motore, "iPhone 13");
  await apri(page);
  st.offline = true; await ctx.setOffline(true); await page.waitForTimeout(300);
  const s1 = await page.evaluate(() => { const s = document.getElementById("st4-rete"); return s && !s.hidden ? s.textContent : ""; });
  ok("senza rete: striscia chiara in alto", /senza connessione/i.test(s1) && /resta/i.test(s1), s1);
  await foto(page, "iPhone_13_senza_rete");
  await page.evaluate(() => { document.getElementById("st-jarvis").classList.add("aperto"); document.getElementById("st-testo").value = "Lavori aperti oggi?"; });
  await page.evaluate(() => document.getElementById("st-scrivi").requestSubmit());
  await page.waitForTimeout(500);
  const c = await page.evaluate(() => { const m = [...document.querySelectorAll(".st-msg.lui")].pop();
    return {msg: m ? m.textContent : "", riprova: !!document.querySelector("[data-st4-richiedi]"), campo: document.getElementById("st-testo").value}; });
  ok("senza rete: la domanda scritta non si perde (torna nel campo)", c.campo === "Lavori aperti oggi?", c);
  ok("senza rete: messaggio chiaro e tasto «Riprova»", /senza connessione/i.test(c.msg) && c.riprova && !/error|fetch|failed/i.test(c.msg), c);
  await foto(page, "iPhone_13_senza_rete_chat");
  /* modulo compilato senza rete: resta aperto e pieno */
  await page.evaluate(() => document.getElementById("st-jarvis").classList.remove("aperto"));
  await apriAccettazione(page);
  await page.locator('#st-dlg input[name="targa"]').fill("ZZ999ZZ");
  await page.locator('#st-dlg input[name="intestatario"]').fill("Bianchi");
  await page.evaluate(() => document.getElementById("st-acc-form").requestSubmit());
  await page.waitForTimeout(500);
  const f = await page.evaluate(() => ({open: document.getElementById("st-dlg").open, targa: document.querySelector('#st-dlg input[name="targa"]').value,
    toast: document.getElementById("st-toast").textContent}));
  ok("senza rete: il modulo resta aperto con i dati e dice perché", f.open && f.targa === "ZZ999ZZ" && /connessione/i.test(f.toast), f);
  /* torna la rete */
  st.offline = false; await ctx.setOffline(false); await page.waitForTimeout(500);
  const t = await page.evaluate(() => ({striscia: !document.getElementById("st4-rete") || document.getElementById("st4-rete").hidden, toast: document.getElementById("st-toast").textContent}));
  ok("rete tornata: la striscia sparisce e lo dice", t.striscia && /tornata/i.test(t.toast), t);
  await page.evaluate(() => document.getElementById("st-acc-form").requestSubmit());
  await page.waitForTimeout(600);
  ok("rete tornata: il modulo si manda e la bozza sparisce", (st.conta["/api/studio/accetta"] || 0) >= 1 && await page.evaluate(() => !Object.keys(St4.tutte()).length), st.conta);
  await page.evaluate(() => Studio.chiudi());
  const prima = st.conta["/api/studio/chiedi"] || 0;
  await page.evaluate(() => { document.getElementById("st-jarvis").classList.add("aperto"); document.querySelector("[data-st4-richiedi]").click(); });
  await page.waitForTimeout(600);
  const r = await page.evaluate(() => ({ultima: ([...document.querySelectorAll(".st-msg.lui")].pop() || {}).textContent, campo: document.getElementById("st-testo").value}));
  ok("«Riprova» rimanda la domanda e svuota il campo", (st.conta["/api/studio/chiedi"] || 0) === prima + 1 && /ci penso io/.test(r.ultima) && r.campo === "", r);
  ok("rete: nessun errore nella pagina", !page.errori.length, page.errori);
  await ctx.close();
}
async function reteLenta(browser, motore) {
  const {ctx, page, st} = await contesto(browser, motore, "Pixel 7");
  await apri(page);
  st.ritardo = {"/api/studio/lento": 3000};
  const e = await page.evaluate(async () => { try { await Studio.api("/api/studio/lento", {tempo: 400}); return "nessun errore"; } catch (x) { return {m: x.message, rete: !!x.rete}; } });
  ok("rete lenta: dopo il tempo massimo si ferma e lo dice", e && /lenta/i.test(e.m) && e.rete, e);
  st.ritardo = {"/api/studio/riepilogo": 1500};
  const t0 = Date.now();
  await page.evaluate(() => { Studio.S.dati = {}; Studio.rendiTab(); });
  await page.waitForTimeout(400);
  const sag = await page.evaluate(() => !!document.querySelector("#st-pannello .st-scheletro, #st-pannello[aria-busy=true]"));
  ok("rete lenta: mentre aspetta si vede che carica (sagoma)", sag);
  await page.waitForTimeout(1600);
  ok("rete lenta: poi la sezione arriva", await page.evaluate(() => !document.getElementById("st-pannello").hasAttribute("aria-busy")) && Date.now() - t0 > 1400);
  /* errore del server sulla sezione: riquadro con «Riprova», poi funziona */
  st.ritardo = {}; st.stati = {"/api/studio/riepilogo": 502};
  await page.evaluate(() => { Studio.S.dati = {}; Studio.rendiTab(); }); await page.waitForTimeout(600);
  const er = await page.evaluate(() => { const b = document.querySelector("#st-pannello .st-errore"); return b ? b.textContent : ""; });
  ok("server giù: frase semplice e «Riprova», niente codici", /riprova/i.test(er) && !/502|error|gateway/i.test(er), er);
  st.stati = {};
  await page.locator("#st-pannello [data-riprova]").tap(); await page.waitForTimeout(700);
  ok("server giù: «Riprova» rimette la sezione", await page.evaluate(() => !document.querySelector("#st-pannello .st-errore") && !!document.querySelector("#st-pannello .st-card")));
  await ctx.close();
}
async function bozzeESessione(browser, motore) {
  const {ctx, page, st} = await contesto(browser, motore, "iPhone 15");
  await apri(page);
  await apriAccettazione(page);
  await page.locator('#st-dlg input[name="targa"]').fill("FG456HI");
  await page.locator('#st-dlg input[name="descrizione"]').fill("Rumore freni davanti");
  await page.evaluate(() => { document.getElementById("st-jarvis").classList.add("aperto"); const i = document.getElementById("st-testo"); i.value = "Chiama Rossi"; i.dispatchEvent(new Event("input", {bubbles: true})); });
  await page.reload({waitUntil: "domcontentloaded"}); await page.waitForTimeout(1200);          /* pagina ricaricata (o telefono che la butta via) */
  await apriAccettazione(page);
  const b = await page.evaluate(() => ({targa: document.querySelector('#st-dlg input[name="targa"]').value, desc: document.querySelector('#st-dlg input[name="descrizione"]').value,
    toast: document.getElementById("st-toast").textContent, chat: document.getElementById("st-testo").value}));
  ok("bozza: il modulo riapre con quello che era scritto", b.targa === "FG456HI" && b.desc === "Rumore freni davanti" && /rimesso/i.test(b.toast), b);
  ok("bozza: la domanda scritta all'assistente resta", b.chat === "Chiama Rossi", b);
  await page.evaluate(() => Studio.chiudi());
  /* accesso scaduto: «Entra», si torna qui dopo, la bozza resta */
  st.stati = {"/api/studio/magazzino": 401};
  await vaiSezione(page, "magazzino");
  await page.waitForTimeout(400);
  const l = await page.evaluate(() => { const a = document.querySelector(".st-login a"); let t = null; try { t = JSON.parse(localStorage.getItem("scovo.torna")); } catch (e) {}
    return {href: a && a.getAttribute("href"), testo: (document.querySelector(".st-login") || {}).textContent || "", torna: t, bozze: Object.keys(St4.tutte())}; });
  ok("accesso scaduto: «Entra» e poi si torna in Studio da soli", l.href === "/#/entra" && l.torna && l.torna.u === "/studio", l);
  ok("accesso scaduto: quello che si scriveva resta salvato", l.bozze.length === 1 && /salvato/.test(l.testo), l);
  await foto(page, "iPhone_15_accesso_scaduto");
  await ctx.close();
}
async function ritorno(browser, motore) {
  const {ctx, page, st} = await contesto(browser, motore, "iPhone 13");
  await apri(page);
  const vis = async (stato, avanti) => page.evaluate(([s, a]) => {
    Object.defineProperty(document, "visibilityState", {configurable: true, get: () => s});
    Object.defineProperty(document, "hidden", {configurable: true, get: () => s === "hidden"});
    if (a) { const vero = Date.now.bind(Date), da = vero(); Date.now = () => vero() + a; window.__avanti = a; }
    document.dispatchEvent(new Event("visibilitychange"));
  }, [stato, avanti || 0]);
  const r0 = st.conta["/api/studio/riepilogo"] || 0, a0 = st.conta["/api/studio/avvisi"] || 0, s0 = st.conta["/studio"] || 0;
  await vis("hidden"); await vis("visible", 50 * 1000); await page.waitForTimeout(500);
  ok("tornando dopo meno di un minuto: nessun ricaricamento inutile", (st.conta["/api/studio/riepilogo"] || 0) === r0, st.conta);
  await vis("hidden"); await vis("visible", 3 * 3600 * 1000); await page.waitForTimeout(800);
  ok("tornando dopo ore: la sezione e gli avvisi si aggiornano", (st.conta["/api/studio/riepilogo"] || 0) > r0 && (st.conta["/api/studio/avvisi"] || 0) > a0, st.conta);
  ok("tornando dopo ore: controlla se c'è una versione nuova", (st.conta["/studio"] || 0) > s0, st.conta);
  /* sessione scaduta mentre era in tasca: al ritorno «Entra», non una pagina rotta */
  st.stati = {"/api/studio/riepilogo": 401};
  await vis("hidden"); await vis("visible", 8 * 3600 * 1000); await page.waitForTimeout(800);
  ok("tornando dopo ore con l'accesso scaduto: «Entra»", await page.evaluate(() => !!document.querySelector(".st-login")), "");
  ok("ritorno: nessun errore nella pagina", !page.errori.length, page.errori);
  await ctx.close();
}
async function versione(browser, motore) {
  const {ctx, page, st} = await contesto(browser, motore, "Galaxy S24");
  await apri(page);
  await page.evaluate(() => { window.__resta = 1; });
  st.versione = "v2";
  /* qualcosa scritto nella finestra: niente ricarica, striscia con «Aggiorna» */
  await apriAccettazione(page);
  await page.locator('#st-dlg input[name="targa"]').fill("AA111AA");
  await page.evaluate(() => Studio.telefoni.controllaVersione()); await page.waitForTimeout(500);
  const s = await page.evaluate(() => ({resta: window.__resta === 1, striscia: !!document.getElementById("st4-nuova") && !document.getElementById("st4-nuova").hidden,
    targa: (document.querySelector('#st-dlg input[name="targa"]') || {}).value}));
  ok("versione nuova mentre si scrive: niente ricarica, la finestra resta com'è", s.resta && !s.striscia && s.targa === "AA111AA", s);
  await page.evaluate(() => Studio.chiudi()); await page.waitForTimeout(500);
  const s2 = await page.evaluate(() => ({resta: window.__resta === 1, striscia: !!document.getElementById("st4-nuova") && !document.getElementById("st4-nuova").hidden}));
  ok("versione nuova: chiusa la finestra compare «C'è una versione nuova · Aggiorna»", s2.resta && s2.striscia, s2);
  await foto(page, "Galaxy_S24_versione_nuova");
  await page.locator("[data-st4-aggiorna]").tap(); await page.waitForTimeout(1300);
  const dopo = await page.evaluate(() => ({resta: window.__resta === 1, v: (document.querySelector('script[src*="/studio.js?v="]') || {}).src}));
  ok("«Aggiorna» carica la versione nuova", !dopo.resta && /v=v2/.test(dopo.v), dopo);
  await apriAccettazione(page);
  ok("dopo l'aggiornamento il modulo ha ancora quello scritto", await page.evaluate(() => document.querySelector('#st-dlg input[name="targa"]').value) === "AA111AA");
  await page.evaluate(() => Studio.chiudi());
  /* niente in corso: si aggiorna da sola */
  st.versione = "v3"; await page.evaluate(() => { window.__resta = 1; document.activeElement && document.activeElement.blur && document.activeElement.blur(); });
  await page.evaluate(() => Studio.telefoni.controllaVersione()).catch(() => {}); await page.waitForTimeout(1300);
  ok("versione nuova a pagina ferma: si aggiorna da sola", await page.evaluate(() => window.__resta !== 1 && /v=v3/.test((document.querySelector('script[src*="/studio.js?v="]') || {}).src)));
  await ctx.close();
}
async function serviceWorker(browser, motore) {
  const {ctx, page, st} = await contesto(browser, motore, "Pixel 7", {sw: true});
  await apri(page);
  const r = await page.evaluate(async () => { const reg = await navigator.serviceWorker.getRegistration("/studio"); if (!reg) return null;
    await navigator.serviceWorker.ready; return {scope: reg.scope, attivo: !!reg.active}; });
  ok("service worker registrato sullo spazio di Studio", r && /\/studio$/.test(r.scope) && r.attivo, r);
  await page.reload({waitUntil: "domcontentloaded"}); await page.waitForTimeout(800);
  ok("service worker: guida la pagina", await page.evaluate(() => !!navigator.serviceWorker.controller));
  /* aperta dall'icona senza rete: la pagina «Sei senza connessione», non l'errore del telefono */
  st.offline = true; await ctx.setOffline(true);
  await page.goto(BASE + "/studio?app=1", {waitUntil: "domcontentloaded"}).catch(() => {});
  await page.waitForTimeout(500);
  const t = await page.evaluate(() => document.body ? document.body.innerText : "").catch(() => "");
  ok("aperta senza rete: pagina chiara con «Riprova»", /senza connessione/i.test(t) && /Riprova/.test(t), t.slice(0, 200));
  await foto(page, "Pixel_7_aperta_senza_rete");
  st.offline = false; await ctx.setOffline(false);
  await page.waitForFunction(() => !!document.getElementById("st-tabs"), null, {timeout: 9000}).catch(() => {});
  const torna = await page.evaluate(() => !!document.getElementById("st-tabs")).catch(() => false);
  ok("aperta senza rete: torna la rete e Studio riparte da solo", torna);
  /* service worker nuovo sul server: si attiva subito (niente attesa), la pagina non resta sulla vecchia */
  await page.waitForTimeout(500);
  st.sw = st.sw + "\n/* versione 2 */\n";
  const u = await page.evaluate(async () => {
    const reg = await navigator.serviceWorker.getRegistration("/studio"), prima = reg.active;
    const cambio = new Promise(r => { navigator.serviceWorker.addEventListener("controllerchange", () => r(true)); setTimeout(() => r(false), 4000); });
    await reg.update();
    const c = await cambio;
    return {cambio: c, waiting: !!reg.waiting, nuovo: reg.active !== prima};
  });
  ok("service worker nuovo: si attiva subito, nessuno resta sul vecchio", u.cambio && !u.waiting && u.nuovo, u);
  ok("service worker: niente salvato nella cache del telefono", await page.evaluate(async () => (await caches.keys()).length === 0));
  await ctx.close();
}
async function notifiche(browser, motore) {
  /* chiave del server (VAPID) mancante */
  let {ctx, page, st} = await contesto(browser, motore, "Pixel 7", {init: {fn: () => {
    /* Chromium senza finestra nega sempre le notifiche: qui il permesso lo decide la prova */
    window.__perm = "default"; Object.defineProperty(Notification, "permission", {configurable: true, get: () => window.__perm}); }}});
  await apri(page); await vaiSezione(page, "notifiche");
  const t1 = await page.evaluate(() => ({t: document.getElementById("st-pannello").innerText, tasto: !!document.querySelector('[data-notif="attiva"]')}));
  ok("notifiche senza chiave sul server: frase chiara, nessun tasto che non va", /non sono ancora accese/i.test(t1.t) && !/server/i.test(t1.t.split("Cosa ricevere")[0]) && /promemoria arrivano comunque/i.test(t1.t) && !t1.tasto, t1.t.slice(0, 200));
  await foto(page, "Pixel_7_notifiche");
  /* chiave c'è: permesso negato -> frase chiara */
  st.api["/api/studio/notifiche"] = {configurate: true, chiave_pubblica: "BEl62iUYgUivxIkv69yViEuiBIa-Ib9-SkvMeAtA3LFgDzkrxZJjSgSnfckjBJuBkr3qBUYIHBQFLXYp5Nksh8U", tipi: {}, nomi_tipi: {}, telefoni: []};
  await page.evaluate(() => { Studio.S.dati = {}; return Studio.rendiTab(); }); await page.waitForTimeout(500);
  await page.evaluate(() => { Notification.requestPermission = async () => (window.__perm = "denied"); });
  await page.locator('[data-notif="attiva"]').tap(); await page.waitForTimeout(400);
  await page.evaluate(() => { window.__perm = "default"; Studio.S.dati = {}; return Studio.rendiTab(); }); await page.waitForTimeout(400);
  const t2 = await page.evaluate(() => document.getElementById("st-toast").textContent);
  ok("notifiche: permesso negato, frase chiara con dove riattivarle", /bloccate/i.test(t2) && /impostazioni/i.test(t2), t2);
  /* permesso dato ma il telefono non riesce a iscriversi: niente testo tecnico */
  await page.evaluate(() => { Notification.requestPermission = async () => (window.__perm = "granted");
    navigator.serviceWorker.register = async () => ({pushManager: {getSubscription: async () => null, subscribe: async () => { throw new DOMException("Registration failed - push service error", "AbortError"); }}});
    Object.defineProperty(navigator.serviceWorker, "ready", {configurable: true, get: () => Promise.resolve({})}); });
  await page.locator('[data-notif="attiva"]').tap(); await page.waitForTimeout(500);
  const t3 = await page.evaluate(() => document.getElementById("st-toast").textContent);
  ok("notifiche: iscrizione fallita, frase semplice (niente «AbortError»)", /non è riuscito/i.test(t3) && !/abort|push service|registration/i.test(t3), t3);
  await ctx.close();
  /* iPhone in Safari (non sulla schermata Home): spiega di aggiungerla */
  ({ctx, page, st} = await contesto(browser, motore, "iPhone 13"));
  st.api["/api/studio/notifiche"] = {configurate: true, chiave_pubblica: "BEl62iUYgUivxIkv69yViEuiBIa-Ib9-SkvMeAtA3LFgDzkrxZJjSgSnfckjBJuBkr3qBUYIHBQFLXYp5Nksh8U", tipi: {}, nomi_tipi: {}, telefoni: []};
  await apri(page); await vaiSezione(page, "notifiche");
  const t4 = await page.evaluate(() => document.getElementById("st-pannello").innerText);
  ok("notifiche su iPhone da Safari: spiega «schermata Home» con i passi", /schermata Home/i.test(t4) && /Condividi/.test(t4), t4.slice(0, 200));
  await ctx.close();
}
async function microfono(browser, motore) {
  /* WebKit senza riconoscimento vocale e senza voce del server: lo dice e apre la scrittura */
  let {ctx, page} = await contesto(browser, motore, "iPhone 13", {init: {fn: () => { try { delete window.SpeechRecognition; delete window.webkitSpeechRecognition; } catch (e) {}
    window.SpeechRecognition = undefined; window.webkitSpeechRecognition = undefined; }}});
  await apri(page);
  await page.locator((await page.locator(".nxj-eroe .nxj-volto").first().isVisible()) ? ".nxj-eroe .nxj-volto" : "#st-fab").first().tap(); await page.waitForTimeout(500);      /* Argento: su «Oggi» si parla dal quadrante */
  const a = await page.evaluate(() => ({msg: [...document.querySelectorAll(".st-msg.lui")].map(m => m.textContent).join(" | "), aperto: document.getElementById("st-jarvis").classList.contains("aperto")}));
  ok("senza riconoscimento vocale: ripiego chiaro, si scrive", /scrivi/i.test(a.msg) && a.aperto, a);
  await foto(page, "iPhone_13_senza_voce");
  await ctx.close();
  /* microfono bloccato: i passi giusti per il telefono */
  for (const [nome, atteso] of [["iPhone 13", /aA/], ["Pixel 7", /lucchetto/]]) {
    ({ctx, page} = await contesto(browser, motore, nome, {init: {fn: () => {
      Object.defineProperty(navigator, "mediaDevices", {configurable: true, value: {getUserMedia: async () => { throw new DOMException("Permission denied", "NotAllowedError"); }}});
      window.MediaRecorder = window.MediaRecorder || function () {};
    }}, st: conVoce()}));
    await apri(page);
    await page.locator((await page.locator(".nxj-eroe .nxj-volto").first().isVisible()) ? ".nxj-eroe .nxj-volto" : "#st-fab").first().tap(); await page.waitForTimeout(500);      /* Argento: su «Oggi» si parla dal quadrante */
    const m = await page.evaluate(() => [...document.querySelectorAll(".st-msg.lui")].map(x => x.textContent).join(" | "));
    ok(`microfono bloccato (${nome}): dice come sbloccarlo su questo telefono`, /bloccato/i.test(m) && atteso.test(m), m);
    await ctx.close();
  }
  /* Safari dalla schermata Home: il riconoscimento del telefono non c'è (service-not-allowed) -> registrazione col server */
  ({ctx, page} = await contesto(browser, motore, "iPhone 15", {ascolto: "sempre", init: {fn: () => {
    window.__gum = 0;
    window.webkitSpeechRecognition = window.SpeechRecognition = class { start() { setTimeout(() => { this.onerror && this.onerror({error: "service-not-allowed"}); this.onend && this.onend(); }, 30); } abort() {} stop() {} };
    Object.defineProperty(navigator, "mediaDevices", {configurable: true, value: {getUserMedia: async () => { window.__gum++; const c = new AudioContext(); const o = c.createOscillator(), d = c.createMediaStreamDestination(); o.connect(d); o.start(); return d.stream; }}});
    navigator.permissions.query = async () => ({state: "granted"});
  }}, st: conVoce()}));
  await page.goto(BASE + "/studio", {waitUntil: "domcontentloaded"});
  await page.waitForTimeout(2200);
  await page.locator((await page.locator(".nxj-eroe .nxj-volto").first().isVisible()) ? ".nxj-eroe .nxj-volto" : "#st-fab").first().tap(); await page.waitForTimeout(800);   /* 20/12: su iPhone il microfono parte dopo un tocco */
  const f = await page.evaluate(() => ({noRic: !!S.noRic, attivo: VoceClassica.J.attivo, gum: window.__gum, presente: document.getElementById("st").dataset.presente}));
  /* 17/12: l'ascolto sempre acceso usa da subito la registrazione col server (il riconoscimento del telefono non viene
     nemmeno provato, quindi S.noRic resta com'è): conta che ascolti davvero col microfono */
  ok("riconoscimento del telefono assente: passa alla registrazione col server", f.attivo && f.gum >= 1 && f.presente === "si", f);
  /* tornando dopo ore il microfono spento dall'iPhone si riprende */
  const g = await page.evaluate(async () => { const {V, microfono} = VoceClassica; V.stream.getTracks().forEach(t => t.stop()); const prima = window.__gum; const okm = await microfono(true); return {ok: okm, prima, dopo: window.__gum, live: V.stream.getAudioTracks().some(t => t.readyState === "live")}; });
  ok("microfono spento dal telefono: si riprende da solo", g.ok && g.dopo === g.prima + 1 && g.live, g);
  /* audio sbloccato dal primo tocco (iPhone) */
  await page.locator(".st-brand").tap(); await page.waitForTimeout(200);
  ok("audio: il primo tocco lo sblocca", await page.evaluate(() => !!VoceClassica.J.sbloccato && !!VoceClassica.J.au));
  await ctx.close();
}
async function pwa(browser, motore) {
  const {ctx, page} = await contesto(browser, motore, "Pixel 7");
  await apri(page);
  const m = await page.evaluate(async () => {
    const l = document.querySelector('link[rel="manifest"]'); const r = await fetch(l.href); const j = await r.json();
    const icone = await Promise.all(j.icons.map(async i => { const b = await fetch(i.src); if (!b.ok) return null; const bmp = await createImageBitmap(await b.blob()); return [i.sizes, bmp.width + "x" + bmp.height, i.purpose]; }));
    const vp = document.querySelector('meta[name="viewport"]').content;
    return {j, icone, vp, apple: !!document.querySelector('link[rel="apple-touch-icon"]'), cap: !!document.querySelector('meta[name="apple-mobile-web-app-capable"]')};
  });
  ok("PWA: manifest a tutto schermo, dentro /studio", m.j.display === "standalone" && m.j.scope === "/studio" && m.j.start_url.startsWith("/studio") && m.j.id, m.j);
  ok("PWA: icone giuste (192, 512 e «maskable» per Android)", m.icone.every(i => i && i[0] === i[1]) && m.icone.some(i => i[2] === "maskable"), m.icone);
  ok("PWA: icona e app per iPhone (schermata Home)", m.apple && m.cap);
  ok("PWA: si gira (tablet in orizzontale in officina)", m.j.orientation === "any" || !m.j.orientation, m.j.orientation);
  ok("zoom: la pagina non blocca l'ingrandimento (accessibilità)", !/user-scalable\s*=\s*no|maximum-scale\s*=\s*1(\.0)?\b/.test(m.vp) && /viewport-fit=cover/.test(m.vp), m.vp);
  await ctx.close();
}

(async () => {
  const server = http.createServer(rispondi);
  await new Promise(r => server.listen(0, "127.0.0.1", r));
  BASE = "http://localhost:" + server.address().port;
  let motore = "webkit", browser;
  try { browser = await pw.webkit.launch(); } catch (e) { motore = "chromium"; browser = await pw.chromium.launch(); }
  const prove = [["dispositivi", async () => { for (const d of DISPOSITIVI) await dispositivo(browser, motore, d); }],
    ["scuro", () => scuro(browser, motore)], ["testo grande", () => testoGrande(browser, motore)], ["orizzontale", () => orizzontale(browser, motore)],
    ["rete assente", () => reteAssente(browser, motore)], ["rete lenta", () => reteLenta(browser, motore)], ["bozze", () => bozzeESessione(browser, motore)],
    ["ritorno", () => ritorno(browser, motore)], ["versione", () => versione(browser, motore)], ["service worker", () => serviceWorker(browser, motore)],
    ["notifiche", () => notifiche(browser, motore)], ["microfono", () => microfono(browser, motore)], ["pwa", () => pwa(browser, motore)]];
  const solo = process.env.SOLO ? process.env.SOLO.split(",") : null;
  for (const [nome, f] of prove) {
    if (solo && !solo.includes(nome)) continue;
    try { await f(); } catch (e) { ok(`${nome}: la prova arriva in fondo`, false, e && e.stack ? e.stack.split("\n").slice(0, 3).join(" ") : e); }
  }
  await browser.close();
  server.close();
  process.stdout.write(JSON.stringify({ok: R.every(x => x.ok), motore, controlli: R}));
})().catch(x => { process.stdout.write(JSON.stringify({ok: false, motore: "?", controlli: [...R, {nome: "eccezione", ok: false, info: String(x && x.message || x)}]})); });
