/* Skovo Studio, ondata 3 "animazioni": la pagina /studio nel browser (Playwright + Chromium) con API finte.
   Uso: node tests/studio_ondata3_animazioni_sim.js [cartella_foto]  -> stampa un JSON {controlli: [{nome, ok, dettaglio}]}.
   Con una cartella salva anche screenshot, sequenze di fotogrammi (animazioni rallentate 5 volte) e video (webm).
   Controlla: transizioni tra sezioni (direzione, durata 150-250 ms, solo transform/opacity), finestre e fogli con la
   molla e chiusura trascinando, copie mute che escono (senza id, intoccabili, tolte dopo), cerchio vivo (ascolto,
   onda che segue la voce, pensa, parla), giornata a cascata, piano con i passi che si spuntano uno a uno, tasti,
   contatori, avvisi, sagome, Occasioni (auto nuove dall'alto, prezzi che lampeggiano), vibrazione, annunci per il
   lettore dello schermo, «riduci movimento», CLS, fotogrammi, input mai bloccato, tema scuro, telefono e PC. */
"use strict";
const fs = require("fs");
const path = require("path");
const {chromium} = require("playwright");

const RADICE = path.resolve(__dirname, "..");
const STATICO = path.join(RADICE, "dealfinder/web/static/scovo");
const FOTO = process.argv[2] || "";
const BASE = "http://studio.test";
const TIPI = {".js": "application/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png", ".html": "text/html"};
const oggi = (d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`)(new Date());
const VP = {tel: {viewport: {width: 390, height: 844}, isMobile: true, hasTouch: true, deviceScaleFactor: 2}, pc: {viewport: {width: 1366, height: 800}}};

function auto(id, modello, prezzo, x = {}) {
  return Object.assign({id, nome: "Volkswagen " + modello + " 1.6 TDI", marca: "Volkswagen", modello, anno: 2018, km: 98000, carb: "diesel", zona: "Monza (MB)",
    prezzo, mercato: prezzo + 3000, rip_lo: 0, rip_hi: 0, danno: "nessuno", pv: {margine: 1800}, gain: 1800, guadagno: "+1.800 €", foto: "",
    nuova: false, distanza: 14, telefono: true, voto: 7, giorni_vendita: 20}, x);
}
function passoGio(chiave, frase, el = []) { return {chiave, frase, elementi: el.map(e => ({...e, ancora: 0}))}; }
const GIORNATA = {saluto: "Buongiorno", nome: "Marco", giorno: oggi, data: "sabato 12 dicembre", silenzio: false,
  passi: [passoGio("saluto", "Buongiorno Marco! Ecco la tua giornata, con tutte le cose che ci sono da fare oggi in officina e in salone."),
    passoGio("agenda", "Oggi hai 4 appuntamenti.", [1, 2, 3, 4].map(i => ({tipo: "appuntamento", titolo: `1${i}:00 · Tagliando ${i}`, sotto: "Cliente " + i}))),
    passoGio("ferme", "Hai 2 auto ferme.", [{tipo: "auto", titolo: "Fiat 500", valore: "9.900 €"}, {tipo: "auto", titolo: "Fiat Punto", valore: "5.900 €"}])],
  domanda: null};
GIORNATA.risposta = GIORNATA.passi.map(p => p.frase).join(" ");

function nuovoServer() {
  const st = {req: [], over: {}, ritardoConferma: 0,
    riepilogo: {data: "12/12/2026", appuntamenti_oggi: [{}], lavori_aperti: 4, lavori_pronti_da_avvisare: [2], ricambi_sotto_scorta: 1, auto_in_vendita: 9, auto_ferme_oltre_60: 0},
    avvisi: [{id: 1, titolo: "Golf pronta", testo: "Freni fatti", urgente: false, dati: {}}],
    auto: [auto(101, "Golf", 12900), auto(102, "Polo", 9400), auto(103, "Passat", 15900, {nuova: true})],
    chiedi: null};
  st.rispondi = (metodo, p, q, corpo) => {
    const ov = st.over[p]; if (ov) return typeof ov === "function" ? ov(corpo, q) : ov;
    let m;
    if (p === "/api/studio/info") return {json: {salone: "WRC Auto", voce: false, ai: true, impostazioni: {operatori: ["Luca"]}}};
    if (p === "/api/studio/avvisi") return {json: {avvisi: st.avvisi, azione: null, silenzio: false}};
    if (p === "/api/studio/riepilogo") return {json: st.riepilogo};
    if (p === "/api/studio/agenda") return {json: {appuntamenti: [{id: 3, titolo: "Tagliando", inizio: oggi + "T09:30", cliente: "Mario", tipo: "officina", fonte: "studio"}]}};
    if (p === "/api/studio/lavori") return {json: {lavori: [{id: 1, numero: 1, marca: "Fiat", modello: "Panda", targa: "AB123CD", cliente: "Mario", descrizione: "Tagliando", stato: "aperto", totale: 120},
      {id: 2, numero: 2, marca: "VW", modello: "Golf", cliente: "Anna", stato: "pronto", totale: 380}]}};
    if ((m = p.match(/^\/api\/studio\/lavori\/(\d+)$/))) return {json: {lavoro: {id: Number(m[1]), numero: Number(m[1]), descrizione: "Tagliando", stato: "aperto"},
      veicolo: {marca: "Fiat", modello: "Panda", targa: "AB123CD"}, cliente: {nome: "Mario"}, righe: [{id: 5, descrizione: "Olio", quantita: 4, prezzo_unit: 12}], imponibile: 48, aliquota_iva: 22, iva: 10.56, totale: 58.56}};
    if (p === "/api/studio/magazzino") return {json: {ricambi: [{id: 1, descrizione: "Filtro olio", quantita: 1, scorta_min: 4, costo: 8, prezzo: 11}], valore: 8, sotto_scorta: 1}};
    if (p === "/api/studio/ordini") return {json: {ordini: []}};
    if (p === "/api/studio/stock") return {json: {totale: 2, valore_vendita: 21800, ferme_oltre_60: 1, auto: [{id: 1, marca: "Fiat", modello: "500", anno: 2019, km: 40000, giorni: 75, prezzo: 9900, margine_previsto: 1500}]}};
    if (p === "/api/studio/conti") return {json: {periodo: "dicembre", auto_vendute: 2, incasso_auto: 21000, margine_auto: 3000, stock_in_vendita: 9, valore_stock: 90000}};
    if (p === "/api/studio/giornata") return {json: GIORNATA};
    if (p === "/api/studio/auto/novita") return {json: {da_dire: [], silenzio: true}};
    if (p === "/api/studio/auto") return {json: {totale: st.auto.length, auto: st.auto, altre: 0, nome: "Tutte le auto", ordina: "margine", filtri: {}, aggiornato: new Date().toISOString()}};
    if (p === "/api/studio/chiedi") return {json: Object.assign({risposta: "Fatto.", auto: [], germania: [], link: [], azione: null, passi: [], aggiorna: []},
      typeof st.chiedi === "function" ? st.chiedi(corpo) : st.chiedi || {})};
    if ((m = p.match(/^\/api\/studio\/azioni\/(\d+)\/(conferma|annulla)$/))) return st.conferma ? st.conferma(m) : {json: {risposta: "Fatto 2 su 3.", ok: false, azioni_chiuse: [Number(m[1])],
      esito: {passi: [{passo: 1, ok: true}, {passo: 2, ok: true}, {passo: 3, ok: false}]}, aggiorna: []}};
    return {status: 404, json: {error: "Non trovato"}};
  };
  return st;
}

function init(cfg) {
  window.__v = [];
  try {
    localStorage.setItem("scovo.token", JSON.stringify("tok"));
    localStorage.setItem("scovo.studio.ascolto", JSON.stringify("tocco"));
    localStorage.setItem("scovo.studio.giornata", JSON.stringify((d => d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"))(new Date())));
    localStorage.setItem("scovo.studio.benvenuto", "1");
    localStorage.setItem("scovo.studio.checklist_via", "1");
    localStorage.setItem("scovo.studio.tab", JSON.stringify(cfg.tab || "oggi"));
    localStorage.setItem("scovo.user", JSON.stringify({name: "Mario", permessi: ["auto", "studio"]}));
  } catch (e) {}
  navigator.vibrate = p => { window.__v.push(p); return true; };
  const finta = {speak(u) { setTimeout(() => u.onstart && u.onstart(), 5); window.__parla = u; }, cancel() { const u = window.__parla; window.__parla = null; if (u && u.onend) u.onend(); },
    getVoices() { return []; }, speaking: false, pending: false, paused: false, addEventListener() {}, removeEventListener() {}};
  Object.defineProperty(window, "speechSynthesis", {value: finta, configurable: true});
  /* misure: CLS (con e senza input recente) e durata dei fotogrammi */
  window.__cls = {tutto: 0, senzaInput: 0, n: 0};
  try { new PerformanceObserver(l => { for (const e of l.getEntries()) { window.__cls.tutto += e.value; window.__cls.n++; if (!e.hadRecentInput) window.__cls.senzaInput += e.value; } })
    .observe({type: "layout-shift", buffered: true}); } catch (e) {}
  window.__loaf = [];
  try { new PerformanceObserver(l => { for (const e of l.getEntries()) window.__loaf.push(e.duration); }).observe({type: "long-animation-frame", buffered: true}); } catch (e) {}
  window.__frame = ms => new Promise(res => { const t = []; const f = x => { t.push(x); if (x - t[0] < ms) requestAnimationFrame(f); else res(t.slice(1).map((v, i) => v - t[i])); }; requestAnimationFrame(f); });
}

async function apri(browser, opt = {}) {
  const ctx = await browser.newContext({...VP[opt.vp || "tel"], colorScheme: opt.tema || "light", reducedMotion: opt.riduci ? "reduce" : "no-preference", locale: "it-IT",
    ...(opt.video && FOTO ? {recordVideo: {dir: FOTO, size: VP[opt.vp || "tel"].viewport}} : {})});
  const srv = nuovoServer();
  if (opt.over) Object.assign(srv.over, opt.over);
  await ctx.addInitScript(init, {tab: opt.tab});
  const errori = [];
  await ctx.route("**/*", async route => {
    const req = route.request(), u = new URL(req.url());
    if (u.host !== "studio.test") return route.fulfill({status: 204, body: ""});
    if (u.pathname === "/studio") return route.fulfill({status: 200, contentType: "text/html; charset=utf-8",
      body: fs.readFileSync(path.join(STATICO, "studio.html"), "utf8").replace(/__V__/g, "t").replace("</head>", '<script src="/static/scovo/studio_auto.js?v=t" defer></script></head>')});
    if (u.pathname.startsWith("/static/scovo/")) {
      const f = path.join(STATICO, path.basename(u.pathname));
      const att = (opt.lentoFile || {})[path.basename(u.pathname)]; if (att) await new Promise(x => setTimeout(x, att));
      return fs.existsSync(f) ? route.fulfill({status: 200, contentType: TIPI[path.extname(f)] || "text/plain", body: fs.readFileSync(f)}) : route.fulfill({status: 404, body: ""});
    }
    if (u.pathname.startsWith("/api/")) {
      let corpo = {}; try { corpo = JSON.parse(req.postData() || "{}"); } catch (e) {}
      srv.req.push({metodo: req.method(), path: u.pathname, corpo, t: Date.now()});
      const r = srv.rispondi(req.method(), u.pathname, u.searchParams, corpo) || {};
      const lento = (opt.lento || {})[u.pathname] || (/conferma$/.test(u.pathname) ? srv.ritardoConferma : 0) || 40;
      await new Promise(x => setTimeout(x, lento));
      return route.fulfill({status: r.status || 200, contentType: "application/json", body: JSON.stringify(r.json === undefined ? {} : r.json)}).catch(() => {});
    }
    return route.fulfill({status: 404, body: ""});
  });
  const page = await ctx.newPage();
  page.on("pageerror", e => errori.push(String(e.message || e)));
  page.on("console", m => { if (m.type() === "error" && !/Failed to load resource|404/.test(m.text())) errori.push("console: " + m.text()); });
  await page.goto(BASE + "/studio", {waitUntil: "domcontentloaded"});
  await page.waitForFunction(() => { const p = document.getElementById("st-pannello"); return p && p.dataset.tab && !p.hasAttribute("aria-busy"); }, null, {timeout: 10000});
  return {page, ctx, srv, errori, tel: (opt.vp || "tel") === "tel"};
}
/* tema Argento (in produzione): le sezioni si scelgono dalla navigazione in alto (Oggi, Officina, Agenda, Stock, Clienti)
   o dal menu «Altro»; Studio entra sempre da «Oggi» */
async function vai(p, t, tocca) {
  const premi = l => tocca ? l.tap() : l.click();
  const dir = p.locator(`.sx-nav [data-sx="${t}"]`);
  if (await dir.isVisible()) return premi(dir);
  const nome = await p.evaluate(t => document.querySelector(`#st-tabs [data-tab="${t}"]`).textContent.trim(), t);
  await premi(p.locator(".sx-nav button").filter({hasText: /^Altro$/}));
  await premi(p.locator(".sx-pop button").filter({hasText: new RegExp(`^${nome}$`)}));
}
const sezione = (p, tab) => p.waitForFunction(t => { const x = document.getElementById("st-pannello"); return x.dataset.tab === t && !x.hasAttribute("aria-busy"); }, tab, {timeout: 8000});
/* le animazioni CSS su un elemento: nome, durata, ritardo, curva, riempimento, proprietà animate */
const ANIM = `(el, pseudo) => { if (!el) return []; return el.getAnimations({subtree: false}).filter(a => !pseudo || (a.effect && a.effect.pseudoElement === pseudo)).map(a => { const t = a.effect.getComputedTiming(), k = a.effect.getKeyframes();
  return {nome: a.animationName || a.transitionProperty || "", dur: t.duration, delay: t.delay, easing: (k[0] && k[0].easing) || t.easing, fill: t.fill, prop: [...new Set(k.flatMap(f => Object.keys(f).filter(x => !["offset", "easing", "composite", "computedOffset"].includes(x))))]}; }); }`;
const anim = (p, sel, pseudo) => p.evaluate(([s, ps, f]) => { const fn = eval(f); const el = document.querySelector(s);
  if (!el) return []; if (ps) return document.getAnimations().filter(a => a.effect && a.effect.target === el && a.effect.pseudoElement === ps).map(a => ({nome: a.animationName, dur: a.effect.getComputedTiming().duration, delay: a.effect.getComputedTiming().delay}));
  return fn(el); }, [sel, pseudo || "", ANIM]);
/* animazioni di un elemento nel momento in cui cambia (attributo o figli): così una durata breve non sfugge */
const spia = (p, sel, attr, misura) => p.evaluate(eval(`([s, at, mi]) => { const el = document.querySelector(s); window.__spia = window.__spia || {}; const k = mi || s; window.__spia[k] = null;
  const o = new MutationObserver(() => { if (window.__spia[k]) return; const x = mi ? document.querySelector(mi) : el; if (!x) return; window.__spia[k] = (${ANIM})(x); o.disconnect(); });
  o.observe(el, at ? {attributes: true, attributeFilter: [at]} : {childList: true, subtree: true}); }`), [sel, attr || "", misura || ""]);
const spiato = (p, sel) => p.waitForFunction(s => window.__spia && window.__spia[s], sel, {timeout: 5000}).then(() => p.evaluate(s => window.__spia[s], sel));
async function cattura(h, nome, n = 8, passo = 40, sel) {
  if (!FOTO) return;
  for (let i = 0; i < n; i++) { await h.page.screenshot({path: path.join(FOTO, `anim_${nome}_${String(i).padStart(2, "0")}.png`), ...(sel ? {clip: sel} : {})}); await h.page.waitForTimeout(passo); }
}
async function rallenta(h, x) { try { const c = await h.ctx.newCDPSession(h.page); await c.send("Animation.enable"); await c.send("Animation.setPlaybackRate", {playbackRate: x}); return c; } catch (e) { return null; } }
function tocco(p, sel, punti) {
  return p.evaluate(([s, pts, passo]) => {
    const el = document.querySelector(s); const r = el.getBoundingClientRect(); const x = r.left + 40, y0 = r.top + 20;
    const tc = y => [new Touch({identifier: 7, target: el, clientX: x, clientY: y})];
    el.dispatchEvent(new TouchEvent("touchstart", {bubbles: true, touches: tc(y0), changedTouches: tc(y0)}));
    let i = 0;
    if (!passo) {                                                 /* uno scatto: tutti i movimenti nello stesso istante */
      for (const d of pts) el.dispatchEvent(new TouchEvent("touchmove", {bubbles: true, touches: tc(y0 + d), changedTouches: tc(y0 + d)}));
      el.dispatchEvent(new TouchEvent("touchend", {bubbles: true, touches: [], changedTouches: tc(y0 + pts[pts.length - 1])})); return;
    }
    return new Promise(res => { const giro = () => { if (i < pts.length - 1) { const y = y0 + pts[i++]; el.dispatchEvent(new TouchEvent("touchmove", {bubbles: true, touches: tc(y), changedTouches: tc(y)})); setTimeout(giro, passo || 16); }
      else { const y = y0 + pts[pts.length - 1]; el.dispatchEvent(new TouchEvent("touchend", {bubbles: true, touches: [], changedTouches: tc(y)})); res(); } }; giro(); });
  }, [sel, [...punti], punti.passo == null ? 16 : punti.passo]);
}
const p95 = a => { const s = a.slice().sort((x, y) => x - y); return s[Math.floor(s.length * .95)] || 0; };

(async () => {
  const browser = await chromium.launch();
  const C = [];
  const metti = (nome, ok, dettaglio = "") => C.push({nome, ok: !!ok, dettaglio: String(typeof dettaglio === "string" ? dettaglio : JSON.stringify(dettaglio)).slice(0, 500)});
  const prova = async (nome, fn) => { try { await fn(); } catch (e) { metti(nome, false, e.stack || e); } };
  if (FOTO) fs.mkdirSync(FOTO, {recursive: true});

  /* ------------------------------------------------------------ A. sezioni (telefono) */
  await prova("sezioni", async () => {
    const h = await apri(browser, {});
    const p = h.page;
    const primo = await p.evaluate(() => ({cl: document.getElementById("st-pannello").className, dir: document.getElementById("st-pannello").dataset.st3Dir}));
    metti("prima resa: la sezione entra dal basso", primo.dir === "su", primo);
    await p.waitForTimeout(500);
    metti("finita l'entrata la classe st3-entra si toglie", !(await p.evaluate(() => document.getElementById("st-pannello").classList.contains("st3-entra"))));
    await p.evaluate(eval(`() => { window.__sez = null; const x = document.getElementById("st-pannello"); new MutationObserver((ms, o) => { if (x.dataset.tab !== "officina") return; o.disconnect();
      window.__sez = {cl: x.classList.contains("st3-entra"), dir: x.dataset.st3Dir, sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,
        primo: (${ANIM})(x.firstElementChild), tutte: [...x.children].flatMap(el => (${ANIM})(el))}; }).observe(x, {childList: true}); }`));
    await vai(p, "officina", true); await sezione(p, "officina");
    const a = await p.evaluate(() => window.__sez);
    metti("verso una sezione più a destra entra da destra (avanti)", a.cl && a.dir === "avanti", a);
    metti("niente scorrimento orizzontale durante l'entrata", a.sw <= a.cw + 1, a);
    const an = a.primo;
    const x = an.find(z => /st3-sez/.test(z.nome)) || {};
    metti("durata dell'entrata tra 150 e 250 ms", x.dur >= 150 && x.dur <= 250 && x.dur + x.delay <= 250, an);
    metti("l'entrata anima solo transform e opacity", x.prop && x.prop.length && x.prop.every(k => k === "transform" || k === "opacity"), an);
    metti("riempimento backwards: finita l'animazione non resta niente", x.fill === "backwards", an);
    const tutte = a.tutte;
    metti("i riquadri entrano in leggera cascata (ritardo massimo 50 ms)", tutte.length >= 1 && Math.max(...tutte.map(z => z.delay)) <= 50 && tutte.every(z => z.dur + z.delay <= 250), tutte);
    /* Argento: la sezione scelta è segnata nella navigazione in alto (sul telefono si vede solo «Altro») */
    const scelto = await p.evaluate(() => document.querySelector('#st-tabs [data-tab="officina"]').getAttribute("aria-current") === "true");
    metti("la sezione scelta è segnata nella navigazione in alto", scelto);
    const alt = [];
    for (let i = 0; i < 6; i++) { alt.push(await p.evaluate(() => [...document.querySelectorAll(".sx-nav button")].filter(b => b.offsetWidth).map(b => b.getBoundingClientRect().height))); await p.waitForTimeout(40); }
    metti("i tasti della navigazione in alto non scendono mai sotto i 44 px", alt.flat().length && alt.flat().every(x => x >= 44), alt);
    await p.waitForTimeout(450);
    await vai(p, "oggi", true); await sezione(p, "oggi");
    metti("tornando indietro entra da sinistra", (await p.evaluate(() => document.getElementById("st-pannello").dataset.st3Dir)) === "indietro");
    await p.waitForTimeout(450);
    await p.evaluate(() => Studio.rendiTab()); await sezione(p, "oggi");
    metti("aggiornare la stessa sezione non la fa rientrare", !(await p.evaluate(() => document.getElementById("st-pannello").classList.contains("st3-entra"))));
    /* tocchi veloci durante l'animazione: vince l'ultimo, niente blocchi */
    await vai(p, "officina", true); await p.waitForTimeout(30);
    await p.evaluate(() => document.querySelector('#st-tabs [data-tab="stock"]').click());
    await sezione(p, "stock");
    const fin = await p.evaluate(() => ({tab: document.getElementById("st-pannello").dataset.tab, cur: (document.querySelector('.sx-nav [aria-current="true"]') || {dataset: {}}).dataset.sx}));
    metti("tocchi veloci durante l'animazione: vince l'ultima sezione", fin.tab === "stock" && fin.cur === "stock", fin);
    const v = await p.evaluate(() => window.__v.slice());
    metti("vibrazione leggera (10 ms) al cambio di sezione toccato", v.some(x => x === 10), v);
    const cls = await p.evaluate(() => window.__cls);
    /* Argento: da «Oggi» (quadrante e riquadri) a una sezione l'impaginazione cambia subito dopo il tocco: conta il CLS
       vero (senza gli spostamenti voluti da un tocco appena fatto) */
    metti("CLS ~0 su telefono (avvio e cambi di sezione)", cls.senzaInput < 0.02, cls);
    /* fotogrammi durante una transizione */
    await p.waitForTimeout(300); await p.evaluate(() => { window.__loaf.length = 0; });
    const [dt] = await Promise.all([p.evaluate(() => window.__frame(600)), p.evaluate(() => document.querySelector('#st-tabs [data-tab="officina"]').click())]);
    metti("60 fps durante la transizione (p95 del fotogramma < 34 ms)", p95(dt) < 34, {p95: p95(dt), max: Math.max(...dt), n: dt.length});
    const loaf = await p.evaluate(() => window.__loaf.filter(d => d > 120));
    metti("nessun fotogramma lungo (> 120 ms) con le animazioni", !loaf.length, loaf);
    if (FOTO) {
      await p.waitForTimeout(400); const c = await rallenta(h, 0.2);
      await p.evaluate(() => document.querySelector('#st-tabs [data-tab="agenda"]').click());
      await cattura(h, "sezione_tel", 8, 60);
      if (c) await c.send("Animation.setPlaybackRate", {playbackRate: 1});
    }
    metti("nessun errore JavaScript (sezioni)", !h.errori.length, h.errori);
    await h.ctx.close();
  });

  /* ------------------------------------------------------------ B. finestre e fogli (telefono) */
  await prova("finestre", async () => {
    const h = await apri(browser, {});
    const p = h.page;
    await vai(p, "officina", true); await sezione(p, "officina");
    await p.waitForTimeout(300);
    await spia(p, "#st-dlg", "open");
    await p.evaluate(() => document.querySelector('[data-lavoro="1"]').click());
    await p.waitForSelector("#st-dlg[open]");
    const a = await spiato(p, "#st-dlg");
    const f = a.find(z => z.nome === "st3-foglio") || {};
    metti("la finestra sale dal basso con la molla (st3-foglio)", f.nome === "st3-foglio" && /linear\(/.test(f.easing), a);
    metti("la molla della finestra dura al massimo 260 ms", f.dur > 0 && f.dur <= 260, a);
    metti("la finestra anima solo transform", f.prop && f.prop.every(k => k === "transform"), a);
    await p.waitForTimeout(300);
    const r = await p.evaluate(() => { const b = document.getElementById("st-dlg").getBoundingClientRect(); return {b: Math.round(b.bottom), H: innerHeight}; });
    metti("dopo 300 ms la finestra è già appoggiata in basso", Math.abs(r.b - r.H) <= 1, r);
    /* trascinare poco e piano: segue il dito e torna su */
    let mid = null;
    const prom = tocco(p, "#st-dlg header", Object.assign([10, 20, 30, 40, 40], {passo: 30}));
    await p.waitForTimeout(110);
    mid = await p.evaluate(() => getComputedStyle(document.getElementById("st-dlg")).transform);
    await prom;
    metti("trascinando, la finestra segue il dito", /matrix\(1, 0, 0, 1, 0, (2\d|3\d|40)/.test(mid || ""), mid);
    metti("lasciata dopo poco resta aperta", await p.evaluate(() => document.getElementById("st-dlg").open));
    await p.waitForTimeout(420);
    const tr = await p.evaluate(() => getComputedStyle(document.getElementById("st-dlg")).transform);
    metti("e torna su con la molla", tr === "none" || /matrix\(1, 0, 0, 1, 0, 0\)/.test(tr), tr);
    /* chiusa col tasto X: si chiude subito, la copia muta scende */
    await p.evaluate(() => document.querySelector("#st-dlg [data-chiudi]").click());
    const g = await p.evaluate(() => { const f = [...document.querySelectorAll(".st3-fantasma:not(.st3-velo)")]; const x = f[0];
      if (!x) return null; const r = x.getBoundingClientRect(); const sotto = document.elementFromPoint(r.left + r.width / 2, Math.min(innerHeight - 2, r.top + 30));
      return {open: document.getElementById("st-dlg").open, n: f.length, aria: x.getAttribute("aria-hidden"), inert: x.inert, ids: x.querySelectorAll("[id]").length + (x.id ? 1 : 0),
              dati: [x, ...x.querySelectorAll("*")].filter(e => [...e.attributes].some(a => a.name.startsWith("data-"))).length, pe: getComputedStyle(x).pointerEvents,
              sotto: sotto ? (sotto.closest(".st3-fantasma") ? "fantasma" : "pagina") : "niente", velo: !!document.querySelector(".st3-velo"), roles: x.querySelectorAll("[role],[aria-live]").length,
              anim: x.getAnimations().map(a => a.effect.getKeyframes().map(k => k.transform || k.opacity).join(">"))}; });
    metti("chiusa col tasto: la finestra vera è chiusa subito", g && g.open === false, g);
    metti("una copia muta scende al suo posto", g && g.n === 1 && g.anim.length === 1 && /translate/.test(g.anim[0]), g);
    metti("la copia è nascosta al lettore dello schermo e inerte", g && g.aria === "true" && g.inert === true && g.roles === 0, g);
    metti("la copia non ha id né data-* (nessun doppione per il codice)", g && g.ids === 0 && g.dati === 0, g);
    metti("la copia non si tocca: i tocchi passano alla pagina", g && g.pe === "none" && g.sotto === "pagina", g);
    metti("anche lo sfondo velato sfuma via", g && g.velo, g);
    await p.waitForTimeout(600);
    metti("la copia sparisce da sola dopo l'uscita", (await p.evaluate(() => document.querySelectorAll(".st3-fantasma").length)) === 0);
    /* riaprire subito dopo aver chiuso: niente blocchi */
    await p.evaluate(() => { document.querySelector('[data-lavoro="1"]').click(); });
    await p.waitForSelector("#st-dlg[open]");
    await p.evaluate(() => document.querySelector("#st-dlg [data-chiudi]").click());
    await p.evaluate(() => document.querySelector('[data-lavoro="2"]').click());
    await p.waitForFunction(() => document.getElementById("st-dlg").open && /#2/.test(document.querySelector("#st-dlg h2").textContent), null, {timeout: 4000});
    metti("chiusa e riaperta subito: la finestra nuova è pronta", true);
    /* scrivere mentre la finestra sta ancora salendo */
    await p.evaluate(() => Studio.finestraAccetta());
    await p.waitForTimeout(40);
    await p.locator('#st-dlg input[name="targa"]').fill("AB123CD");
    metti("si scrive nei campi mentre la finestra sale", (await p.locator('#st-dlg input[name="targa"]').inputValue()) === "AB123CD");
    await p.waitForTimeout(300);
    /* trascinata oltre 70 px: si chiude, vibrazione leggera */
    await p.evaluate(() => { window.__v.length = 0; });
    await tocco(p, "#st-dlg header", Object.assign([20, 50, 90, 140, 160], {passo: 30}));
    const d2 = await p.evaluate(() => ({open: document.getElementById("st-dlg").open, f: document.querySelectorAll(".st3-fantasma:not(.st3-velo)").length, v: window.__v.slice()}));
    metti("trascinata giù oltre 70 px si chiude e la copia continua da lì", !d2.open && d2.f === 1, d2);
    metti("chiusura trascinando: vibrazione leggera", d2.v.includes(10), d2);
    await p.waitForTimeout(600);
    /* scatto veloce (40 px in fretta): si chiude lo stesso */
    await p.evaluate(() => Studio.finestraAccetta()); await p.waitForTimeout(320);
    await tocco(p, "#st-dlg header", Object.assign([12, 26, 40], {passo: 0}));
    metti("uno scatto veloce verso il basso chiude la finestra", !(await p.evaluate(() => document.getElementById("st-dlg").open)));
    await p.evaluate(() => Studio.chiudi());
    await p.waitForTimeout(500);
    metti("dopo i trascinamenti nessuno stile rimasto sulla finestra", await p.evaluate(() => { const d = document.getElementById("st-dlg"); return !d.style.transform && !d.classList.contains("st3-trascina"); }));
    /* foglio dell'assistente */
    await p.tap("#st-fab"); await p.waitForTimeout(40);
    const j = await p.evaluate(() => { const s = getComputedStyle(document.getElementById("st-jarvis")); return {aperto: document.getElementById("st-jarvis").classList.contains("aperto"), d: s.transitionDuration, e: s.transitionTimingFunction}; });
    metti("il foglio dell'assistente sale con la molla (380 ms)", j.aperto && /0\.38s/.test(j.d) && /linear\(/.test(j.e), j);
    await p.waitForTimeout(450);
    const prom2 = tocco(p, "#st-jarvis", Object.assign([10, 25, 45, 45], {passo: 40}));
    await p.waitForTimeout(110);
    const jm = await p.evaluate(() => ({t: getComputedStyle(document.getElementById("st-jarvis")).transform, c: document.getElementById("st-jarvis").classList.contains("st3-trascina")}));
    await prom2;
    metti("trascinando, il foglio dell'assistente segue il dito", jm.c && /matrix\(1, 0, 0, 1, 0, [1-4]\d/.test(jm.t), jm);
    await p.waitForTimeout(450);
    metti("lasciato dopo poco, resta aperto e torna su", await p.evaluate(() => { const j = document.getElementById("st-jarvis"); return j.classList.contains("aperto") && !j.style.transform && getComputedStyle(j).transform.endsWith(" 0)") || getComputedStyle(document.getElementById("st-jarvis")).transform === "none"; }));
    await tocco(p, "#st-jarvis", Object.assign([30, 70, 120, 150], {passo: 30}));
    const jc = await p.evaluate(() => { const j = document.getElementById("st-jarvis"), s = getComputedStyle(j); return {aperto: j.classList.contains("aperto"), inline: j.style.transform, d: s.transitionDuration}; });
    metti("trascinato giù, il foglio si chiude e scende veloce (240 ms)", !jc.aperto && !jc.inline && /0\.24s/.test(jc.d), jc);
    await p.waitForTimeout(400);
    /* menu «Altro» (Argento: si apre sotto la barra in alto, senza molla) */
    const altro = p.locator(".sx-nav button").filter({hasText: /^Altro$/});
    await altro.tap(); await p.waitForTimeout(30);
    const al = await p.evaluate(() => { const f = document.querySelector(".sx-pop"), r = f.getBoundingClientRect(), top = document.querySelector(".st-top").getBoundingClientRect();
      return {vis: !f.hidden, n: f.querySelectorAll("button").length, sotto: r.top >= top.top, dentro: r.left >= -1 && r.right <= innerWidth + 1 && r.bottom <= innerHeight + 1}; });
    metti("il menu «Altro» si apre subito sotto la barra in alto", al.vis && al.n >= 5 && al.sotto && al.dentro, al);
    await p.keyboard.press("Escape");
    const ag = await p.evaluate(() => ({h: document.querySelector(".sx-pop").hidden,
      f: [...document.querySelectorAll(".st3-fantasma")].filter(f => f.classList.contains("sx-pop") || f.querySelector(".sx-pop, .sx-nav")).length}));
    metti("«Altro» chiuso con Esc: sparisce subito e non lascia copie", ag.h && ag.f === 0, ag);
    await altro.tap(); await p.waitForTimeout(20);
    const sec = await p.evaluate(() => { const b = [...document.querySelectorAll(".sx-pop button")].find(x => x.textContent.trim() === "Magazzino"); b.click(); return "magazzino"; });
    await sezione(p, sec);
    metti("una sezione del menu si apre subito", (await p.evaluate(() => document.getElementById("st-pannello").dataset.tab)) === sec, sec);
    metti("nessun errore JavaScript (finestre)", !h.errori.length, h.errori);
    await h.ctx.close();
  });

  /* ------------------------------------------------------------ C. il cerchio vivo */
  await prova("cerchio", async () => {
    const h = await apri(browser, {vp: "pc"});
    const p = h.page;
    const n = await p.evaluate(() => ({orb: document.querySelectorAll("#st-orb .st3-onda").length, fab: document.querySelectorAll("#st-fab .st3-onda").length,
      aria: [...document.querySelectorAll(".st3-onda")].every(o => o.getAttribute("aria-hidden") === "true"), pe: getComputedStyle(document.querySelector(".st3-onda")).pointerEvents}));
    metti("un solo strato d'onda nel cerchio e nel tasto del telefono", n.orb === 1 && n.fab === 1, n);
    metti("l'onda è nascosta al lettore e non prende i tocchi", n.aria && n.pe === "none", n);
    /* Argento: il cerchio è il quadrante disegnato su canvas (le onde CSS restano sotto, nascoste): in ogni stato si muove */
    const muove = async stato => { const voce = await p.evaluate(s => { Studio.statoVoce(s, "…"); return document.getElementById("st").dataset.voce; }, stato); await p.waitForTimeout(150);
      const foto = () => p.evaluate(() => { const c = document.querySelector("#st-orb canvas"); return c ? c.toDataURL() : ""; });
      const x = await foto(); await p.waitForTimeout(180); const y = await foto();
      return {canvas: !!x, cambia: !!x && x !== y, voce}; };
    const m1 = await muove("ascolto");
    metti("ascolta: il quadrante di Jarvis si muove", m1.canvas && m1.cambia && m1.voce === "ascolto", m1);
    const m2 = await muove("penso");
    metti("pensa: il quadrante di Jarvis gira", m2.canvas && m2.cambia && m2.voce === "penso", m2);
    const m3 = await muove("parlo");
    metti("parla: il quadrante di Jarvis segue la voce", m3.canvas && m3.cambia && m3.voce === "parlo", m3);
    /* con l'analizzatore del microfono: l'onda segue la voce */
    await p.evaluate(() => { window.__liv = 0; VoceClassica.V.an = {fftSize: 256, getFloatTimeDomainData(b) { for (let i = 0; i < b.length; i++) b[i] = (i % 2 ? 1 : -1) * window.__liv; }}; Studio.statoVoce("ascolto", "Ti ascolto…"); });
    await p.waitForTimeout(150);
    const s0 = await p.evaluate(() => ({vivo: document.querySelector("#st-orb .st3-onda").classList.contains("st3-vivo"), t: document.querySelector("#st-orb .st3-onda").style.transform}));
    await p.evaluate(() => { window.__liv = 0.2; }); await p.waitForTimeout(300);
    const s1 = await p.evaluate(() => document.querySelector("#st-orb .st3-onda").style.transform);
    const sc = t => Number((String(t).match(/scale\(([\d.]+)\)/) || [])[1] || 1);
    metti("con l'analizzatore l'onda segue la voce (st3-vivo)", s0.vivo, s0);
    metti("voce forte = onda più grande", sc(s1) > 1.2 && sc(s1) > sc(s0.t), {prima: s0.t, dopo: s1});
    const a4 = await anim(p, "#st-orb .st3-onda");
    metti("guidata dalla voce, l'animazione CSS si ferma (niente due movimenti insieme)", !a4.some(z => z.nome === "st3-ascolta"), a4);
    await p.evaluate(() => { window.__liv = 0; }); await p.waitForTimeout(500);
    const s2 = await p.evaluate(() => document.querySelector("#st-orb .st3-onda").style.transform);
    metti("silenzio = l'onda torna piccola", sc(s2) < sc(s1), {forte: s1, silenzio: s2});
    await p.evaluate(() => Studio.statoVoce("", "Tocca e parla"));
    await p.waitForTimeout(60);
    const s3 = await p.evaluate(() => { const o = document.querySelector("#st-orb .st3-onda"); return {vivo: o.classList.contains("st3-vivo"), t: o.style.transform, op: getComputedStyle(o).opacity}; });
    metti("finito l'ascolto l'onda si spegne e non resta niente in linea", !s3.vivo && !s3.t, s3);
    /* il cerchio si tocca ancora (l'onda non lo copre) */
    const sotto = await p.evaluate(() => { const r = document.getElementById("st-orb").getBoundingClientRect(); const e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!(e && e.closest("#st-orb")); });
    metti("il cerchio resta toccabile", sotto);
    metti("nessun errore JavaScript (cerchio)", !h.errori.length, h.errori);
    if (FOTO) { await p.evaluate(() => { window.__liv = 0.25; Studio.statoVoce("ascolto", "Ti ascolto…"); }); await p.waitForTimeout(250);
      await p.screenshot({path: path.join(FOTO, "anim_cerchio_ascolto_pc.png"), clip: {x: 0, y: 60, width: 460, height: 330}});
      await p.evaluate(() => Studio.statoVoce("parlo", "Parlo…")); await p.waitForTimeout(500);
      await p.screenshot({path: path.join(FOTO, "anim_cerchio_parla_pc.png"), clip: {x: 0, y: 60, width: 460, height: 330}});
      await p.evaluate(() => Studio.statoVoce("penso", "Ci penso…")); await p.waitForTimeout(300);
      await p.screenshot({path: path.join(FOTO, "anim_cerchio_pensa_pc.png"), clip: {x: 0, y: 60, width: 460, height: 330}}); }
    await h.ctx.close();
  });

  /* ------------------------------------------------------------ D. giornata a cascata */
  await prova("giornata", async () => {
    const h = await apri(browser, {vp: "pc"});
    const p = h.page;
    await p.evaluate(() => Studio.chiedi("buongiorno"));
    await p.waitForFunction(() => !document.getElementById("st-gio").hidden && document.querySelector(".st-gio-gruppo"), null, {timeout: 6000}).catch(() => {});
    await p.waitForTimeout(150);
    await p.evaluate(() => document.querySelector('[data-gio="basta"]').click());   /* interrotta: il resto compare insieme */
    await p.waitForTimeout(30);
    const r = await p.evaluate(() => [...document.querySelectorAll("#st-gio-lista .st-gio-el")].map(e => parseFloat(getComputedStyle(e).animationDelay) * 1000));
    const sal = r.slice(-6);
    metti("comparse insieme, le cose entrano in cascata (70 ms l'una)", r.length >= 6 && sal.some(x => x >= 70) && sal.every((x, i) => i === 0 || x >= sal[i - 1] || x === 0), r);
    metti("la cascata non supera mezzo secondo", Math.max(...r) <= 560, r);
    const h3 = await anim(p, ".st-gio-gruppo h3");
    metti("i titoli dei gruppi sfumano dentro", h3.some(z => z.nome === "st3-dissolvi"), h3);
    await p.waitForTimeout(400);
    if (FOTO) await p.screenshot({path: path.join(FOTO, "anim_giornata_pc.png")});
    await p.evaluate(() => document.querySelector('.st-gio footer [data-gio="chiudi"]').click());
    const c = await p.evaluate(() => ({h: document.getElementById("st-gio").hidden, f: document.querySelectorAll(".st3-fantasma").length, su: document.body.classList.contains("st-gio-su")}));
    metti("giornata chiusa: sparisce subito e sfuma via", c.h && !c.su && c.f === 1, c);
    await p.waitForTimeout(900);
    metti("dopo la giornata nessuna copia resta", (await p.evaluate(() => document.querySelectorAll(".st3-fantasma").length)) === 0);
    metti("nessun errore JavaScript (giornata)", !h.errori.length, h.errori);
    await h.ctx.close();
  });

  /* ------------------------------------------------------------ E. il piano con un solo sì */
  const PIANO = {risposta: "Confermi?", azione: {id: 77, riassunto: "3 cose", passi: ["Abbasso la Golf a 12.400 €", "Pubblico su Subito", "Scrivo ad Anna"]}};
  await prova("piano", async () => {
    const h = await apri(browser, {vp: "pc"});
    const p = h.page;
    h.srv.chiedi = PIANO; h.srv.ritardoConferma = 700;
    await p.evaluate(() => { window.__entrata = null; new MutationObserver((ms, o) => ms.forEach(m => m.addedNodes.forEach(n => { if (n.nodeType === 1 && n.classList.contains("st-azione")) {
      window.__entrata = n.getAnimations().map(a => ({nome: a.animationName, dur: a.effect.getComputedTiming().duration})); o.disconnect(); } }))).observe(document.getElementById("st-chat"), {childList: true}); });
    await p.evaluate(() => Studio.chiedi("abbassa la golf, pubblicala e scrivi ad anna"));
    await p.waitForSelector('.st-azione[data-azione="77"] .st-piano li');
    const az = await p.evaluate(() => window.__entrata || []);
    metti("la conferma entra in chat morbida", az.some(z => z.nome === "st3-bolla"), az);
    await p.evaluate(() => { window.__tempi = []; const t0 = performance.now();
      new MutationObserver(ms => ms.forEach(m => { if (m.type === "attributes" && m.target.classList && m.target.classList.contains("st3-passo") && /attesa/.test(m.oldValue || "") && /\b(ok|ko|saltato)\b/.test(m.target.className)) window.__tempi.push([m.target.className, Math.round(performance.now() - t0)]);
        if (m.type === "childList") m.addedNodes.forEach(n => { if (n.nodeType === 1 && n.classList.contains("st-msg") && /Fatto 2/.test(n.textContent)) window.__tempi.push(["risposta", Math.round(performance.now() - t0)]); }); }))
        .observe(document.getElementById("st-chat"), {subtree: true, attributes: true, attributeFilter: ["class"], attributeOldValue: true, childList: true}); });
    await p.click('[data-conferma="77"]');
    const subito = await p.evaluate(() => { const b = document.querySelector(".st3-piano-corso"); if (!b) return null;
      return {li: b.querySelectorAll(".st3-passo.attesa").length, stato: b.querySelector(".st3-piano-stato").textContent, busy: b.getAttribute("aria-busy"), vecchio: !!document.querySelector('.st-azione[data-azione="77"]'),
              inChat: !!b.closest("#st-chat"), live: document.getElementById("st-chat").getAttribute("aria-live"),
              gira: document.getAnimations().some(a => a.animationName === "st-gira" && a.effect.target.classList.contains("st3-segno"))}; });
    metti("dopo il sì la lista resta con la rotellina finché il server lavora", subito && subito.li === 3 && /Lo faccio/.test(subito.stato) && subito.busy === "true" && subito.gira, subito);
    metti("il riquadro Sì/No sparisce subito (niente doppio sì)", subito && !subito.vecchio, subito);
    metti("l'avanzamento sta nella chat che il lettore annuncia (aria-live)", subito && subito.inChat && subito.live === "polite", subito);
    await p.waitForFunction(() => /Fatto 2 su 3/.test((document.querySelector(".st3-piano-stato") || {}).textContent || ""), null, {timeout: 5000});
    const t = await p.evaluate(() => window.__tempi.slice());
    const sp = t.filter(x => x[0] !== "risposta"), risp = t.find(x => x[0] === "risposta");
    metti("i passi si spuntano uno a uno (circa 140 ms l'uno)", sp.length === 3 && sp[1][1] - sp[0][1] >= 90 && sp[2][1] - sp[1][1] >= 90, t);
    metti("la risposta compare subito, non aspetta le spunte", risp && risp[1] <= sp[0][1] + 30, t);
    const fin = await p.evaluate(() => [...document.querySelectorAll(".st3-passo")].map(x => ({c: x.className.replace("st3-passo", "").trim(), sr: x.querySelector(".st-sr").textContent})));
    metti("esiti giusti: ✓ ✓ ✕", fin.map(x => x.c).join(",") === "ok,ok,ko", fin);
    metti("il lettore dello schermo sente fatto / non riuscito per ogni passo", /fatto/.test(fin[0].sr) && /non riuscito/.test(fin[2].sr), fin);
    const spunta = await p.evaluate(() => { const s = getComputedStyle(document.querySelector(".st3-passo.ok .st3-segno"), "::after"); return {c: s.content, t: s.transitionDuration, e: s.transitionTimingFunction}; });
    metti("la spunta si disegna con una molla viva", /✓/.test(spunta.c) && spunta.t === "0.42s" && /linear\(/.test(spunta.e), spunta);
    if (FOTO) await p.screenshot({path: path.join(FOTO, "anim_piano_pc.png"), clip: {x: 0, y: 60, width: 460, height: 740}});
    metti("finito: niente più rotellina e aria-busy tolto", await p.evaluate(() => !document.querySelector(".st3-passo.attesa") && !document.querySelector(".st3-piano-corso").hasAttribute("aria-busy")));
    metti("esito misto: vibrazione d'errore", (await p.evaluate(() => window.__v.slice())).some(x => Array.isArray(x) && x.join() === "30,50,30"));
    /* una conferma nuova dopo non cancella il resoconto */
    h.srv.chiedi = {risposta: "Confermi?", azione: {id: 78, riassunto: "Abbasso la Polo"}};
    await p.evaluate(() => Studio.chiedi("abbassa la polo"));
    await p.waitForSelector('.st-azione[data-azione="78"]');
    metti("una conferma nuova non cancella la lista fatta", (await p.evaluate(() => document.querySelectorAll(".st3-piano-corso").length)) === 1);
    /* «sì» detto a voce: arriva l'esito e la lista si spunta lo stesso */
    h.srv.chiedi = {risposta: "Confermi?", azione: {id: 79, riassunto: "2 cose", passi: ["Abbasso la Passat", "Pubblico su AutoScout"]}};
    await p.evaluate(() => Studio.chiedi("abbassa la passat e pubblicala"));
    await p.waitForSelector('.st-azione[data-azione="79"] .st-piano');
    h.srv.chiedi = {risposta: "Fatto tutto.", ok: true, azioni_chiuse: [79], esito: {passi: [{passo: 1, ok: true}, {passo: 2, ok: true}]}};
    await p.evaluate(() => { window.__v.length = 0; Studio.chiedi("sì"); });
    await p.waitForFunction(() => [...document.querySelectorAll(".st3-piano-stato")].some(x => x.textContent === "Fatto tutto"), null, {timeout: 4000});
    const voce = await p.evaluate(() => ({n: document.querySelectorAll(".st3-piano-corso").length, vecchio: !!document.querySelector('.st-azione[data-azione="79"]'), v: window.__v.slice()}));
    metti("«sì» a voce: la lista si spunta lo stesso", voce.n === 2 && !voce.vecchio, voce);
    metti("tutto fatto: vibrazione di conferma", voce.v.some(x => Array.isArray(x) && x.join() === "12,40,12"), voce);
    metti("nessun errore JavaScript (piano)", !h.errori.length, h.errori);
    await h.ctx.close();
  });
  await prova("piano errore", async () => {
    const h = await apri(browser, {vp: "tel"});
    const p = h.page;
    h.srv.chiedi = PIANO; h.srv.conferma = () => ({status: 500, json: {}});
    await p.evaluate(() => { document.getElementById("st-jarvis").classList.add("aperto"); Studio.chiedi("piano"); });
    await p.waitForSelector('[data-conferma="77"]');
    await p.evaluate(() => document.querySelector('[data-conferma="77"]').click());
    await p.waitForFunction(() => /Non è partito/.test((document.querySelector(".st3-piano-stato") || {}).textContent || ""), null, {timeout: 4000});
    const r = await p.evaluate(() => ({attesa: document.querySelectorAll(".st3-passo.attesa").length, ok: document.querySelectorAll(".st3-passo.ok").length}));
    metti("server in errore: «Non è partito: riprova», niente spunte finte", r.attesa === 0 && r.ok === 0, r);
    metti("nessun errore JavaScript (piano in errore)", !h.errori.length, h.errori);
    await h.ctx.close();
  });

  /* ------------------------------------------------------------ F. microinterazioni */
  await prova("micro", async () => {
    const h = await apri(browser, {vp: "pc"});
    const p = h.page;
    /* tasto premuto: si abbassa subito */
    await p.locator('.st-num-oggi button[data-tab="officina"]').first().scrollIntoViewIfNeeded(); await p.waitForTimeout(150);   /* Argento: sotto il quadrante */
    const b = await p.locator('.st-num-oggi button[data-tab="officina"]').first().boundingBox();
    await p.mouse.move(b.x + 20, b.y + 20); await p.mouse.down(); await p.waitForTimeout(140);
    const giu = await p.evaluate(() => getComputedStyle(document.querySelector('.st-num-oggi button[data-tab="officina"]')).transform);
    await p.mouse.move(b.x + 400, b.y + 400); await p.mouse.up();
    /* Argento: il tasto premuto si abbassa appena (scala 0,98) e torna su con una transizione breve */
    const sc = Number((giu.match(/matrix\(([\d.]+)/) || [])[1] || 1);
    metti("il tasto premuto si abbassa (scala tra 0,95 e 0,99)", sc >= 0.95 && sc <= 0.99, giu);
    const tr = await p.evaluate(() => { const s = getComputedStyle(document.querySelector(".st-btn")); return {d: s.transitionDuration, p: s.transitionProperty}; });
    metti("lasciato, torna su in fretta (transform, al massimo 0,2 s)", /transform/.test(tr.p) && tr.d.split(",").every(x => parseFloat(x) <= 0.2), tr);
    /* contatori */
    const prima = await p.evaluate(() => [...document.querySelectorAll(".st-num b")].filter(b => /st3-conta/.test(b.className)).length);
    metti("prima resa: i numeri non scorrono", prima === 0, prima);
    h.srv.riepilogo = Object.assign({}, h.srv.riepilogo, {lavori_aperti: 7, auto_in_vendita: 6});
    await spia(p, "#st-pannello", "", '.st-num-oggi button[data-tab="officina"] b.st3-conta-su');
    await p.evaluate(() => Studio.rendiTab()); await sezione(p, "oggi");
    const ca = await spiato(p, '.st-num-oggi button[data-tab="officina"] b.st3-conta-su');
    const c = await p.evaluate(() => Object.fromEntries([...document.querySelectorAll(".st-num-oggi button")].map(b => [b.querySelector("small").textContent, b.querySelector("b").className])));
    metti("numero cresciuto: scorre verso l'alto", /st3-conta-su/.test(c["lavori aperti"]), c);
    metti("numero calato: scorre verso il basso", /st3-conta-giu/.test(c["auto in vendita"]), c);
    metti("numeri uguali: fermi", !/st3-conta/.test(c["appuntamenti"]), c);
    metti("il numero scorre con transform/opacity in circa 340 ms", ca.some(z => z.nome === "st3-conta-su" && z.dur === 340 && z.prop.every(k => k === "transform" || k === "opacity")), ca);
    /* pallino degli avvisi */
    h.srv.avvisi = h.srv.avvisi.concat([{id: 2, titolo: "Ricambi arrivati", testo: "", dati: {}}]);
    await p.evaluate(() => Studio.rendiTab && window.__rileggi !== 1);
    await p.evaluate(async () => { await new Promise(r => setTimeout(r, 0)); });
    await p.evaluate(() => { const i = document.getElementById("st-avvisi-n"); i.textContent = "2"; });
    await p.waitForTimeout(20);
    metti("il pallino degli avvisi fa un saltello quando cambia", await p.evaluate(() => document.getElementById("st-avvisi-n").classList.contains("st3-pop")));
    /* avvisi a comparsa */
    await p.evaluate(() => Studio.toast("Caricato", "ok"));
    const t1 = await anim(p, "#st-toast");
    metti("l'avviso entra con la molla", t1.some(z => z.nome === "st3-toast-su" && /linear\(/.test(z.easing)), t1);
    const sp = await anim(p, "#st-toast", "::before");
    metti("la spunta dell'avviso si disegna", sp.some(z => z.nome === "st3-spunta"), sp);
    await p.waitForTimeout(400);
    await p.evaluate(() => Studio.toast("Salvato", "ok"));
    metti("un altro avviso mentre si vede: un colpetto", await p.evaluate(() => document.getElementById("st-toast").classList.contains("st3-di-nuovo")));
    await p.waitForTimeout(300);
    await p.click("#st-toast");
    const tg = await p.evaluate(() => { const g = document.querySelector(".st3-fantasma"); return {h: document.getElementById("st-toast").hidden, g: !!g, txt: g && g.textContent, role: g && g.getAttribute("role"), aria: g && g.getAttribute("aria-hidden")}; });
    metti("avviso chiuso: sparisce subito e la copia sfuma", tg.h && tg.g && tg.txt === "Salvato", tg);
    metti("la copia dell'avviso non è una regione annunciata", tg.role === null && tg.aria === "true", tg);
    await p.waitForTimeout(500);
    metti("la copia dell'avviso se ne va", (await p.evaluate(() => document.querySelectorAll(".st3-fantasma").length)) === 0);
    await p.evaluate(() => { window.__v.length = 0; Studio.toast("Il server non risponde", "errore"); });
    metti("avviso d'errore: vibrazione d'errore", (await p.evaluate(() => window.__v.slice())).some(x => Array.isArray(x) && x.join() === "30,50,30"));
    /* sagome di caricamento */
    const sk = await p.evaluate(() => { const d = document.createElement("div"); d.innerHTML = '<div class="st-card st-scheletro"><i></i></div>'; document.getElementById("st-pannello").appendChild(d);
      const i = d.querySelector("i"); const r = {base: getComputedStyle(i).animationName, after: getComputedStyle(i, "::after").animationName, bg: getComputedStyle(i).backgroundImage}; d.remove(); return r; });
    metti("sagome: il riflesso scorre con transform (non con lo sfondo)", sk.after === "st3-riflesso" && sk.base === "none" && sk.bg === "none", sk);
    /* chat */
    await p.evaluate(() => Studio.bolla("Ciao", "lui"));
    const ch = await anim(p, "#st-chat .st-msg:last-child");
    /* Argento: i messaggi entrano scorrendo (sj-show, 380 ms) solo con transform e opacity */
    metti("i messaggi entrano in chat morbidi (al massimo 400 ms, transform/opacity)", ch.length && ch.every(z => z.dur <= 400 && z.prop.every(k => k === "transform" || k === "opacity")), ch);
    /* annunci */
    metti("c'è una regione di annunci per il lettore dello schermo", await p.evaluate(() => { const a = document.getElementById("st3-annuncio"); return !!a && a.getAttribute("aria-live") === "polite" && a.getAttribute("role") === "status" && a.classList.contains("st-sr"); }));
    metti("nessun errore JavaScript (micro)", !h.errori.length, h.errori);
    await h.ctx.close();
  });

  /* ------------------------------------------------------------ G. Occasioni */
  await prova("occasioni", async () => {
    const h = await apri(browser, {vp: "tel"});
    const p = h.page;
    await vai(p, "auto", true);
    await p.waitForFunction(() => document.querySelectorAll(".sa-card").length >= 3, null, {timeout: 8000});
    await p.waitForTimeout(50);
    const r1 = await p.evaluate(() => [...document.querySelectorAll(".sa-card")].map(c => ({id: c.dataset.saCard, arr: c.classList.contains("st3-arriva")})));
    metti("l'auto segnata nuova entra dall'alto", r1.find(x => x.id === "103").arr && r1.filter(x => x.arr).length === 1, r1);
    const ev = await p.evaluate(() => { const c = document.querySelector('.sa-card[data-sa-card="103"]'); return document.getAnimations().filter(a => a.effect && a.effect.target === c).map(a => ({n: a.animationName, ps: a.effect.pseudoElement})); });
    metti("e si illumina per un attimo (alone)", ev.some(z => z.n === "st3-arriva") && ev.some(z => z.n === "st3-evidenzia" && z.ps === "::after"), ev);
    /* il microfono galleggiante non copre i tasti delle schede (prima: copriva a metà «Avvisami» della prima auto) */
    /* Argento: niente barra in basso; il microfono (e «Jarvis · Guidami» accanto) stanno nello schermo e non coprono i tasti */
    const copre = () => p.evaluate(() => { const f = document.getElementById("st-fab").getBoundingClientRect(), g = document.querySelector(".sx-assist");
      const rg = g && g.offsetWidth ? g.getBoundingClientRect() : null;
      const sotto = [[f, "microfono"], [rg, "Guidami"]].filter(x => x[0]).flatMap(([f, chi]) => { const c = {l: f.left + 6, r: f.right - 6, t: f.top + 6, b: f.bottom - 6};
        return [...document.querySelectorAll("#st-pannello button, #st-pannello a[href], #st-pannello select, #st-pannello input")].filter(e => { const x = e.getBoundingClientRect();
          return x.width && x.height <= 90 && x.left < c.r && x.right > c.l && x.top < c.b && x.bottom > c.t; }).map(e => chi + ": " + e.textContent.trim().slice(0, 20)); });
      const e = document.elementFromPoint(f.left + f.width / 2, f.top + f.height / 2);
      return {sotto, sopraBarra: f.bottom <= innerHeight && f.top >= 0, tocca: !!(e && e.closest("#st-fab")), tr: document.getElementById("st-fab").style.translate}; });
    await p.waitForTimeout(400);
    const f0 = await copre();
    metti("telefono: il microfono non copre «Avvisami» della prima auto", !f0.sotto.length, f0);
    metti("il microfono scansato resta nello schermo e si tocca", f0.sopraBarra && f0.tocca, f0);
    const pos = [];
    /* ondata4-suite: si aspetta che il cerchio sia FERMO (niente molla in corso, stessa posizione per 3 controlli di
       fila) invece di 520 ms fissi: con la macchina carica la misura cadeva a metà corsa e il test passava a volte sì
       a volte no */
    const fermo = () => p.evaluate(() => new Promise(ok => { const fab = document.getElementById("st-fab"); let prima = null, uguali = 0; const t0 = performance.now();
      const giro = () => { const y = fab.getBoundingClientRect().top + "|" + fab.style.translate, corre = fab.getAnimations().some(a => a.playState === "running");
        uguali = (!corre && y === prima) ? uguali + 1 : 0; prima = y;
        if ((uguali >= 3 && performance.now() - t0 > 250) || performance.now() - t0 > 4000) ok(); else setTimeout(giro, 60); };
      setTimeout(giro, 60); }));
    for (const y of [120, 260, 420, 600, 900, 1300]) { await p.evaluate(y => scrollTo(0, y), y); await fermo(); pos.push(await copre()); }
    metti("a pagina ferma il microfono non copre nessun tasto (6 posizioni)", pos.every(x => !x.sotto.length), pos);
    metti("il microfono si scansa solo con translate", pos.some(x => x.tr) && pos.every(x => !x.tr || /^0px -\d+px$/.test(x.tr)), pos.map(x => x.tr));
    await p.evaluate(() => scrollTo(0, 0)); await p.waitForTimeout(500);
    await p.waitForTimeout(700);
    /* tempo reale: auto nuova e prezzo cambiato */
    h.srv.auto = [auto(104, "Tiguan", 18900)].concat(h.srv.auto.map(a => a.id === 101 ? Object.assign({}, a, {prezzo: 12400}) : a));
    await p.evaluate(() => { const ora = Date.now.bind(Date); Date.now = () => ora() + 120000; document.dispatchEvent(new Event("visibilitychange")); });
    await p.waitForFunction(() => document.querySelector('.sa-card[data-sa-card="104"]'), null, {timeout: 6000});
    await p.waitForTimeout(30);
    const r2 = await p.evaluate(() => ({arr: [...document.querySelectorAll(".sa-card.st3-arriva")].map(c => c.dataset.saCard), lampo: [...document.querySelectorAll(".k5-p.st3-lampo")].map(x => x.closest(".sa-card").dataset.saCard),
      primo: document.querySelector(".sa-card").dataset.saCard}));
    metti("in tempo reale l'auto nuova arriva in cima dall'alto", r2.arr.includes("104") && r2.primo === "104", r2);
    metti("le auto già viste non rientrano", !r2.arr.includes("103") && !r2.arr.includes("102"), r2);
    metti("il prezzo cambiato lampeggia", r2.lampo.length === 1 && r2.lampo[0] === "101", r2);
    const lp = await p.evaluate(() => { const k = document.querySelector(".k5-p.st3-lampo"); return document.getAnimations().filter(a => a.effect && (a.effect.target === k || a.effect.target === k.querySelector("b"))).map(a => ({n: a.animationName, ps: a.effect.pseudoElement, p: a.effect.getKeyframes().flatMap(f => Object.keys(f).filter(x => !["offset", "easing", "composite", "computedOffset"].includes(x)))})); });
    metti("il lampo usa solo opacity/transform", lp.length >= 2 && lp.every(z => z.p.every(k => k === "opacity" || k === "transform")), lp);
    await p.waitForTimeout(80);
    const ann = await p.evaluate(() => document.getElementById("st3-annuncio").textContent);
    metti("il lettore dello schermo annuncia auto nuova e prezzo cambiato", /Auto nuova/.test(ann) && /Prezzo cambiato/.test(ann), ann);
    await p.evaluate(() => Studio.rendiTab()); await p.waitForTimeout(60);
    const r3 = await p.evaluate(() => ({arr: document.querySelectorAll(".sa-card.st3-arriva").length, lampo: document.querySelectorAll(".k5-p.st3-lampo").length}));
    metti("ridisegnando l'elenco niente si rianima", r3.arr === 0 && r3.lampo === 0, r3);
    const cls = await p.evaluate(() => window.__cls);
    metti("Occasioni: CLS ~0 (senza tocchi)", cls.senzaInput < 0.05, cls);
    if (FOTO) { h.srv.auto = [auto(105, "T-Roc", 21900)].concat(h.srv.auto); const c = await rallenta(h, 0.25);
      await p.evaluate(() => { const ora = Date.now.bind(Date); Date.now = () => ora() + 240000; document.dispatchEvent(new Event("visibilitychange")); });
      await p.waitForFunction(() => document.querySelector('.sa-card[data-sa-card="105"]'), null, {timeout: 6000});
      await cattura(h, "occasioni_tel", 8, 80); if (c) await c.send("Animation.setPlaybackRate", {playbackRate: 1}); }
    metti("nessun errore JavaScript (Occasioni)", !h.errori.length, h.errori);
    await h.ctx.close();
  });

  /* ------------------------------------------------------------ H. riduci movimento */
  await prova("riduci", async () => {
    const h = await apri(browser, {vp: "tel", riduci: true});
    const p = h.page;
    await spia(p, "#st-pannello", "", "#st-pannello.st3-entra > :first-child");
    await vai(p, "officina", true); await sezione(p, "officina");
    const a = await spiato(p, "#st-pannello.st3-entra > :first-child");
    metti("riduci movimento: la sezione solo sfuma (150 ms, nessun ritardo)", a.length && a.every(z => z.nome === "st3-dissolvi" && z.dur === 150 && z.delay === 0 && z.prop.join() === "opacity"), a);
    metti("riduci movimento: il tasto della barra non salta", (await p.evaluate(() => [...document.querySelectorAll(".sx-nav button")].flatMap(b => b.getAnimations().map(a => a.animationName)))).every(z => !/st3-pop/.test(z)));
    await p.waitForTimeout(250);
    await spia(p, "#st-dlg", "open");
    await p.evaluate(() => document.querySelector('[data-lavoro="1"]').click()); await p.waitForSelector("#st-dlg[open]");
    const d = await spiato(p, "#st-dlg");
    metti("riduci movimento: la finestra appare sfumando", d.length && d.every(z => z.nome === "st3-dissolvi" && z.prop.join() === "opacity"), d);
    await p.waitForTimeout(200);
    await p.evaluate(() => document.querySelector("#st-dlg [data-chiudi]").click());
    const g = await p.evaluate(() => { const x = document.querySelector(".st3-fantasma:not(.st3-velo)"); return x ? x.getAnimations().map(a => ({k: a.effect.getKeyframes().map(f => Object.keys(f).filter(k => !["offset", "easing", "composite", "computedOffset"].includes(k)).join("+")), d: a.effect.getComputedTiming().duration})) : null; });
    metti("riduci movimento: la copia che esce solo sfuma (120 ms)", g && g.length === 1 && g[0].k.every(k => k === "opacity") && g[0].d === 120, g);
    await p.tap("#st-fab"); await p.waitForTimeout(20);
    const j = await p.evaluate(() => getComputedStyle(document.getElementById("st-jarvis")).transitionDuration);
    metti("riduci movimento: il foglio dell'assistente compare senza scorrere", /^0s/.test(j), j);
    await p.evaluate(() => { VoceClassica.V.an = {fftSize: 64, getFloatTimeDomainData(b) { b.fill(0.3); }}; Studio.statoVoce("ascolto", "Ti ascolto…"); });
    await p.waitForTimeout(120);
    const o = await p.evaluate(() => { const x = document.querySelector("#st-orb .st3-onda"); return {vivo: x.classList.contains("st3-vivo"), t: x.style.transform, a: x.getAnimations().length}; });
    metti("riduci movimento: il cerchio non si muove (niente onda né respiro)", !o.vivo && !o.t && o.a === 0, o);
    await p.evaluate(() => Studio.statoVoce("parlo", "Parlo")); await p.waitForTimeout(30);
    metti("riduci movimento: niente onde mentre parla", await p.evaluate(() => document.getAnimations().filter(a => a.effect && a.effect.target && a.effect.target.classList && a.effect.target.classList.contains("st3-onda")).length === 0));
    await p.evaluate(() => Studio.statoVoce("", ""));
    const sk = await p.evaluate(() => { const d = document.createElement("div"); d.innerHTML = '<div class="st-card st-scheletro"><i></i></div>'; document.body.appendChild(d); const r = getComputedStyle(d.querySelector("i"), "::after").animationName; d.remove(); return r; });
    metti("riduci movimento: sagome ferme", sk === "none", sk);
    await p.evaluate(() => Studio.toast("Ok", "ok"));
    const t = await anim(p, "#st-toast");
    metti("riduci movimento: l'avviso solo sfuma", t.every(z => z.nome === "st3-dissolvi"), t);
    const btn = await p.evaluate(() => { const s = [...document.styleSheets].flatMap(x => { try { return [...x.cssRules]; } catch (e) { return []; } }); return s.filter(r => r.media && /reduce/.test(r.media.mediaText)).some(r => /\.st-btn:active/.test(r.cssText) && /transform: none/.test(r.cssText)); });
    metti("riduci movimento: i tasti premuti non si rimpiccioliscono", btn);
    h.srv.chiedi = PIANO; h.srv.ritardoConferma = 50;
    await p.evaluate(() => Studio.chiedi("piano"));
    await p.waitForSelector('[data-conferma="77"]');
    await p.evaluate(() => document.querySelector('[data-conferma="77"]').click());
    await p.waitForFunction(() => /Fatto/.test((document.querySelector(".st3-piano-stato") || {}).textContent || ""), null, {timeout: 4000});
    metti("riduci movimento: i passi si spuntano tutti insieme", (await p.evaluate(() => document.querySelectorAll(".st3-passo.attesa").length)) === 0);
    h.srv.riepilogo = Object.assign({}, h.srv.riepilogo, {lavori_aperti: 9});
    await spia(p, "#st-pannello", "", '.st-num-oggi button[data-tab="officina"] b.st3-conta-su');
    await p.evaluate(() => { document.getElementById("st-jarvis").classList.remove("aperto"); document.querySelector('#st-tabs [data-tab="oggi"]').click(); }); await sezione(p, "oggi");
    const cn = await spiato(p, '.st-num-oggi button[data-tab="officina"] b.st3-conta-su');
    metti("riduci movimento: i numeri nuovi sfumano soltanto", cn.length && cn.every(z => z.nome === "st3-dissolvi"), cn);
    metti("nessun errore JavaScript (riduci movimento)", !h.errori.length, h.errori);
    await h.ctx.close();
  });

  /* ------------------------------------------------------------ I. PC, tema scuro */
  for (const tema of ["light", "dark"]) await prova("pc " + tema, async () => {
    const h = await apri(browser, {vp: "pc", tema});
    const p = h.page;
    for (const t of ["officina", "agenda", "magazzino", "stock", "conti", "oggi"]) { await vai(p, t); await sezione(p, t); await p.waitForTimeout(80); }
    const sw = await p.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    metti(`PC ${tema}: niente scorrimento orizzontale tra le sezioni`, sw <= 0, sw);
    const cls = await p.evaluate(() => window.__cls);
    metti(`PC ${tema}: CLS ~0`, cls.senzaInput < 0.02, cls);          /* come sul telefono: senza gli spostamenti dopo un clic */
    await vai(p, "officina"); await sezione(p, "officina"); await p.waitForTimeout(300);
    await spia(p, "#st-dlg", "open");
    await p.click('[data-lavoro="1"]'); await p.waitForSelector("#st-dlg[open]");
    const d = await spiato(p, "#st-dlg");
    if (tema === "light") metti("PC: la finestra appare morbida (200 ms, transform+opacity)", d.some(z => z.nome === "st3-finestra-pc" && z.dur === 200), d);
    await p.waitForTimeout(250);
    if (FOTO) await p.screenshot({path: path.join(FOTO, `anim_finestra_pc_${tema}.png`)});
    await p.keyboard.press("Escape"); await p.waitForTimeout(20);
    const g = await p.evaluate(() => { const x = document.querySelector(".st3-fantasma:not(.st3-velo)"); return {open: document.getElementById("st-dlg").open, g: !!x, k: x ? x.getAnimations().map(a => a.effect.getKeyframes().map(f => f.opacity).join(">")) : []}; });
    metti(`PC ${tema}: Esc chiude subito e la finestra sfuma via`, !g.open && g.g && g.k.some(s => /1>0/.test(s)), g);
    if (tema === "dark") {
      /* tema Argento: Studio resta chiaro anche col sistema scuro, quindi le sagome usano il riflesso chiaro */
      const r = await p.evaluate(() => ({tema: document.documentElement.dataset.theme, rifl: getComputedStyle(document.documentElement).getPropertyValue("--st3-riflesso").trim(),
        sfondo: getComputedStyle(document.body).backgroundColor}));
      metti("tema scuro: Argento resta chiaro e le sagome si vedono", r.tema === "light" && /255, ?255, ?255/.test(r.rifl) && /255, 255, 255/.test(r.sfondo), r);
    }
    metti(`nessun errore JavaScript (PC ${tema})`, !h.errori.length, h.errori);
    await h.ctx.close();
  });
  await prova("rete lenta", async () => {
    const h = await apri(browser, {vp: "tel", lentoFile: {"studio.js": 700}});
    const p = h.page;
    await p.waitForTimeout(300);
    const cls = await p.evaluate(() => window.__cls);
    metti("rete lenta: la barra delle sezioni non fa saltare la pagina (CLS ~0)", cls.tutto < 0.0005, cls);
    /* Argento: la barra in alto ha la sua altezza (64 px) e la parte centrale compare già impaginata */
    const hb = await p.evaluate(() => ({top: document.querySelector(".st-top").getBoundingClientRect().height, pronto: document.getElementById("st").classList.contains("sx-pronto")}));
    metti("la barra in alto è già alta come i suoi tasti e l'ingresso è impaginato", hb.top >= 60 && hb.top <= 72 && hb.pronto, hb);
    await h.ctx.close();
  });
  await prova("telefono scuro", async () => {
    const h = await apri(browser, {vp: "tel", tema: "dark"});
    const p = h.page;
    await p.tap("#st-orb"); await p.waitForTimeout(450);          /* Argento: su «Oggi» si parla dal quadrante */
    if (FOTO) await p.screenshot({path: path.join(FOTO, "anim_assistente_tel_dark.png")});
    await p.evaluate(() => document.getElementById("st-jarvis").classList.remove("aperto")); await p.waitForTimeout(300);
    await vai(p, "officina", true); await sezione(p, "officina");
    const cls = await p.evaluate(() => window.__cls);
    metti("telefono scuro: CLS ~0", cls.senzaInput < 0.02, cls);      /* Argento: da «Oggi» a una sezione l'impaginazione cambia dopo il tocco */
    metti("nessun errore JavaScript (telefono scuro)", !h.errori.length, h.errori);
    await h.ctx.close();
  });

  /* ------------------------------------------------------------ registrazioni (solo con la cartella delle foto) */
  if (FOTO) await prova("registrazioni", async () => {
    const tel = await apri(browser, {video: true});
    const p = tel.page;
    await p.waitForTimeout(600);
    for (const t of ["officina", "stock", "oggi"]) { await vai(p, t, true); await p.waitForTimeout(700); }
    await p.locator(".sx-nav button").filter({hasText: /^Altro$/}).tap(); await p.waitForTimeout(800); await p.keyboard.press("Escape"); await p.waitForTimeout(600);
    await p.evaluate(() => Studio.apriLavoro(1)); await p.waitForTimeout(900);
    await tocco(p, "#st-dlg header", Object.assign([15, 35, 60, 90, 130, 180, 220], {passo: 35})); await p.waitForTimeout(800);
    await p.tap("#st-fab"); await p.waitForTimeout(500);
    await p.evaluate(() => Studio.statoVoce("ascolto", "Ti ascolto…")); await p.waitForTimeout(1600);
    await p.evaluate(() => Studio.statoVoce("penso", "Ci penso…")); await p.waitForTimeout(1300);
    await p.evaluate(() => Studio.statoVoce("parlo", "Parlo…")); await p.waitForTimeout(1800);
    await p.evaluate(() => Studio.statoVoce("", "Tocca e parla")); await p.evaluate(() => Studio.toast("Caricato", "ok")); await p.waitForTimeout(900);
    await tocco(p, "#st-jarvis", Object.assign([20, 50, 90, 140, 200], {passo: 35})); await p.waitForTimeout(900);
    const v1 = p.video(); await tel.ctx.close(); if (v1) await v1.saveAs(path.join(FOTO, "anim_telefono.webm"));
    const pc = await apri(browser, {vp: "pc", video: true});
    pc.srv.chiedi = PIANO; pc.srv.ritardoConferma = 1200;
    await pc.page.evaluate(() => Studio.chiedi("abbassa la golf, pubblicala e scrivi ad anna")); await pc.page.waitForTimeout(1200);
    await pc.page.click('[data-conferma="77"]'); await pc.page.waitForTimeout(2600);
    pc.srv.riepilogo = Object.assign({}, pc.srv.riepilogo, {lavori_aperti: 8, auto_in_vendita: 5});
    await pc.page.evaluate(() => Studio.rendiTab()); await pc.page.waitForTimeout(1200);
    await vai(pc.page, "auto"); await pc.page.waitForTimeout(1500);
    pc.srv.auto = [auto(104, "Tiguan", 18900)].concat(pc.srv.auto.map(a => a.id === 101 ? Object.assign({}, a, {prezzo: 12400}) : a));
    await pc.page.evaluate(() => { const ora = Date.now.bind(Date); Date.now = () => ora() + 120000; document.dispatchEvent(new Event("visibilitychange")); });
    await pc.page.waitForTimeout(2800);
    const v2 = pc.page.video(); await pc.ctx.close(); if (v2) await v2.saveAs(path.join(FOTO, "anim_pc.webm"));
    metti("registrazioni salvate", true);
  });

  await browser.close();
  process.stdout.write(JSON.stringify({controlli: C}));
})().catch(e => { console.error(e); process.exit(1); });
