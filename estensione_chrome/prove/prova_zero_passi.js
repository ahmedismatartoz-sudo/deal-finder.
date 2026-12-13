/* Prova della 1.4.0 «zero passi»: dopo l'installazione il salone non deve fare niente.
   Parte 1 (Node, chrome finto, background.js vero con config.js, lib/ritmo.js e lib/jarvis.js):
   - installazione: il ponte entra nelle schede di Skovo già aperte; se si collega da solo non si apre niente; se no si apre
     UNA volta benvenuto.html («Entra in Skovo»);
   - Chrome ha tolto l'accesso ai siti: badge rosso «!» e benvenuto.html con «Consenti» (all'installazione, poi al massimo
     ogni 12 ore); permesso ridato: badge via;
   - «ciao» con la chiave dal ponte: chiave salvata, notifica «Estensione collegata ✓» una volta sola, risposta con
     collegata/salone/permessi/jarvis; sito non di Skovo: rifiutato;
   - Studio (per ID, externally_connectable) può chiedere «apri_consenti»; un sito estraneo no;
   - il «ricontrolla» arriva solo dalle pagine dell'estensione (non dalle pagine dei portali).
   Parte 2 (Chromium con Playwright, pagina di Skovo finta, ponte.js vero con chrome.runtime finto):
   - entrato in Skovo (scovo.token): il ponte chiede /api/studio/browser/collega alla stessa origine con l'accesso e passa
     all'estensione SOLO la chiave e il nome del salone; la pagina riceve «pronta» con collegata;
   - non entrato: nessuna richiesta; appena entra (token scritto), si collega da solo entro pochi secondi;
   - accesso scaduto (401): nessuna chiave; ponte iniettato due volte: risponde una volta sola.
   Uso: node estensione_chrome/prove/prova_zero_passi.js   (esce con 1 se un controllo non torna) */
"use strict";
const vm = require("vm");
const fs = require("fs");
const path = require("path");
const http = require("http");
const EXT = path.resolve(__dirname, "..");

let passi = 0, falliti = 0;
function ok(cond, msg) { if (cond) { passi++; console.log("OK  " + msg); } else { falliti++; console.error("NO  " + msg); } }
const ORIGINE = "https://scovo.onrender.com";
const CHIAVE = "7.1999999999." + "b".repeat(32);

/* ------------------------------------------------------------------ parte 1: service worker */
function mondo(opz) {
  const orologio = {t: Date.parse("2026-12-13T10:00:00Z")};
  const negozio = {local: {...(opz.local || {})}, session: {}};
  const ev = {};
  const on = nome => ({addListener: f => { (ev[nome] = ev[nome] || []).push(f); }, removeListener() {}});
  const schede = {...(opz.schede || {})}, create = [], iniettati = [], notifiche = [], badge = [], richieste = [], aggiornate = [];
  let prossimo = 900;
  const area = nome => ({
    async get(k) { const ks = Array.isArray(k) ? k : [k]; const o = {}; for (const x of ks) if (x in negozio[nome]) o[x] = JSON.parse(JSON.stringify(negozio[nome][x])); return o; },
    async set(o) { Object.assign(negozio[nome], JSON.parse(JSON.stringify(o))); }
  });
  const perm = {skovo: opz.skovo !== false, tutti: opz.tutti !== false};
  const chrome = {
    storage: {local: area("local"), session: area("session")},
    permissions: {
      async contains(o) { return (o.origins || []).includes("<all_urls>") ? perm.tutti : perm.skovo; },
      onAdded: on("permAdded"), onRemoved: on("permRemoved")
    },
    runtime: {id: "skovo", getURL: p => "chrome-extension://skovo/" + p, onMessage: on("msg"), onMessageExternal: on("ext"),
              onStartup: on("startup"), onInstalled: on("installed"), sendMessage() {}},
    action: {setBadgeText(o) { badge.push(o.text); }, setBadgeBackgroundColor() {}, async getBadgeText() { return badge[badge.length - 1] || ""; }},
    notifications: {create(id, o) { notifiche.push(o); }},
    alarms: {create() {}, onAlarm: on("alarm")},
    windows: {async create() { return {id: 1, tabs: [{id: 1}]}; }, async get() { return {}; }},
    tabs: {
      async query(q) {
        const tutte = Object.values(schede);
        if (q.url && typeof q.url === "string") return tutte.filter(t => t.url === q.url);
        if (Array.isArray(q.url)) return tutte.filter(t => q.url.some(u => t.url.startsWith(u.replace("/*", "/"))));
        return tutte;
      },
      async create(o) { const id = prossimo++; schede[id] = {id, url: o.url}; create.push(o.url); return schede[id]; },
      async update(id, o) { aggiornate.push(id); return schede[id]; },
      async get(id) { return schede[id]; }, async remove(id) { delete schede[id]; },
      onUpdated: on("tabUpd"), onRemoved: on("tabRem")
    },
    scripting: {async executeScript(x) { iniettati.push(x); if (opz.dopoPonte && x.files && x.files.includes("ponte.js")) await opz.dopoPonte(negozio); return []; }}
  };
  const VeroDate = Date;
  class DataFinta extends VeroDate { constructor(...a) { if (a.length) super(...a); else super(orologio.t); } static now() { return orologio.t; } }
  const ctx = {
    chrome, console, URL, URLSearchParams, Intl, JSON, Math, Number, String, Array, Object, Promise, Error, RegExp, Set, Map,
    encodeURIComponent, Date: DataFinta, Uint8Array, btoa: s => Buffer.from(s, "binary").toString("base64"),
    setTimeout: (fn, ms) => { orologio.t += ms || 0; setImmediate(fn); return 1; }, clearTimeout() {},
    async fetch(url) { richieste.push(String(url)); return {ok: true, status: 200, json: async () => ({compito: null, annunci: []})}; }
  };
  ctx.self = ctx;
  ctx.importScripts = (...f) => { for (const x of f) vm.runInContext(fs.readFileSync(path.join(EXT, x), "utf8"), ctx, {filename: x}); };
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(EXT, "background.js"), "utf8"), ctx, {filename: "background.js"});
  const manda = (nome, ...a) => (ev[nome] || []).map(f => f(...a));
  const messaggio = (nome, msg, sender) => new Promise(r => { const out = (ev[nome] || [])[0](msg, sender, r); if (out !== true) r(undefined); });
  return {ctx, negozio, schede, create, iniettati, notifiche, badge, richieste, orologio, perm, manda, messaggio};
}
const calma = async (n = 600) => { for (let i = 0; i < n; i++) await new Promise(r => setImmediate(r)); };
const BENV = "chrome-extension://skovo/benvenuto.html";

async function parte1() {
  /* installazione, nessuna scheda di Skovo, mai entrati: si apre UNA volta «Entra in Skovo» */
  {
    const m = mondo({});
    m.manda("installed", {reason: "install"});
    await calma();
    ok(m.create.filter(u => u === BENV).length === 1, "installazione senza collegamento: si apre una volta la pagina «Entra in Skovo»");
    ok(!m.badge.includes("!"), "con il permesso: niente badge rosso");
    m.manda("alarm", {name: "skovo-coda"});
    await calma();
    ok(m.create.filter(u => u === BENV).length === 1, "al giro dopo non si riapre (una volta sola)");
  }
  /* installazione con Studio già aperto: il ponte entra nella scheda e si collega, nessuna pagina da guardare */
  {
    const m = mondo({schede: {5: {id: 5, url: ORIGINE + "/studio"}, 6: {id: 6, url: "https://www.subito.it/"}},
                     dopoPonte: async neg => { neg.local.chiave = {origine: ORIGINE, k: CHIAVE, salone: "WRC Auto"}; }});
    m.manda("installed", {reason: "install"});
    await calma();
    const ponti = m.iniettati.filter(x => x.files && x.files.includes("ponte.js"));
    ok(ponti.length === 1 && ponti[0].target.tabId === 5, "il ponte entra subito nella scheda di Skovo già aperta (non nelle altre)");
    ok(!m.create.includes(BENV), "collegata da sola: nessuna pagina aperta, niente da fare");
  }
  /* Chrome ha tolto l'accesso ai siti */
  {
    const m = mondo({skovo: false, tutti: false, local: {chiave: {origine: ORIGINE, k: CHIAVE}}});
    m.manda("installed", {reason: "update"});
    await calma();
    ok(m.badge.includes("!"), "senza permesso: badge rosso «!»");
    ok(m.create.filter(u => u === BENV).length === 1, "senza permesso: si apre la pagina con UN tasto «Consenti»");
    ok(!m.iniettati.some(x => x.files && x.files.includes("ponte.js")), "senza permesso: nessuna iniezione tentata");
    ok(m.negozio.local.permessi && m.negozio.local.permessi.tutti === false, "lo stato dei permessi resta per il popup");
    m.manda("alarm", {name: "skovo-coda"}); await calma();
    ok(m.create.filter(u => u === BENV).length === 1, "entro 12 ore non si riapre a ogni giro");
    for (const [id, t] of Object.entries(m.schede)) if (t.url === BENV) delete m.schede[id];      // il salone l'ha chiusa
    m.orologio.t += 13 * 3600e3;
    m.manda("alarm", {name: "skovo-coda"}); await calma();
    ok(m.create.filter(u => u === BENV).length === 2, "dopo 12 ore, se manca ancora, si ricorda (una volta)");
    ok(m.richieste.some(u => u.includes("/api/studio/browser/attendi?") && u.includes("&p=0")), "battito a Skovo con p=0: Jarvis sa dire «tocca Consenti»");
    m.perm.skovo = m.perm.tutti = true;
    m.manda("permAdded"); await calma();
    ok(m.badge[m.badge.length - 1] === "", "permesso ridato: badge via");
  }
  /* aggiornamento con tutto a posto: nessuna pagina */
  {
    const m = mondo({local: {chiave: {origine: ORIGINE, k: CHIAVE}}});
    m.manda("installed", {reason: "update"}); await calma();
    ok(!m.create.length, "aggiornamento con tutto a posto: non si apre niente");
  }
  /* «ciao» con la chiave dal ponte */
  {
    const m = mondo({});
    const da = {id: "skovo", tab: {id: 5, url: ORIGINE + "/studio"}, origin: ORIGINE, url: ORIGINE + "/studio"};
    const r = await m.messaggio("msg", {tipo: "ciao", da: "ponte", chiave: CHIAVE, salone: "WRC Auto"}, da);
    await calma();
    ok(r && r.ok && r.collegata === true && r.salone === "WRC Auto" && r.permessi === true && r.jarvis === true, "ciao: collegata a WRC Auto, permesso sì, Jarvis acceso");
    ok(m.negozio.local.chiave.k === CHIAVE && m.negozio.local.chiave.salone === "WRC Auto", "chiave e nome del salone salvati");
    ok(m.notifiche.filter(n => /collegata/.test(n.title)).length === 1, "notifica «Estensione collegata ✓»");
    ok(m.richieste.some(u => u.includes("/api/studio/browser/attendi?k=" + encodeURIComponent(CHIAVE))), "primo battito subito: Studio la vede collegata");
    await m.messaggio("msg", {tipo: "ciao", da: "ponte", chiave: CHIAVE}, da);
    await calma();
    ok(m.notifiche.filter(n => /collegata/.test(n.title)).length === 1 && m.negozio.local.chiave.salone === "WRC Auto", "secondo ciao: nessuna notifica in più, il nome resta");
    const r2 = await m.messaggio("msg", {tipo: "ciao", da: "ponte", chiave: "1.1999999999." + "c".repeat(32)},
                                 {id: "skovo", tab: {id: 9, url: "https://evil.example/"}, origin: "https://evil.example", url: "https://evil.example/"});
    ok(r2 && r2.ok === false && m.negozio.local.chiave.k === CHIAVE, "un sito non di Skovo non cambia la chiave");
    const r3 = await m.messaggio("msg", {tipo: "ciao", da: "ponte", chiave: "non-valida"}, da);
    ok(r3 && r3.ok && m.negozio.local.chiave.k === CHIAVE, "chiave scritta male: ignorata");
  }
  /* Studio per ID: «apri_consenti»; un sito estraneo no */
  {
    const m = mondo({});
    const r = await m.messaggio("ext", {tipo: "apri_consenti"}, {origin: ORIGINE, url: ORIGINE + "/studio"});
    await calma();
    ok(r && r.ok && m.create.includes(BENV), "Studio (per ID) apre la pagina «Consenti» dell'estensione");
    const m2 = mondo({});
    const r2 = await m2.messaggio("ext", {tipo: "apri_consenti"}, {origin: "https://evil.example", url: "https://evil.example/"});
    await calma();
    ok(r2 && r2.ok === false && !m2.create.length, "un sito estraneo non può aprire niente");
    const m3 = mondo({});
    const r3 = await m3.messaggio("ext", {tipo: "ciao"}, {origin: ORIGINE, url: ORIGINE + "/estensione"});
    ok(r3 && r3.ok && r3.versione === m3.ctx.SKOVO.versione && r3.collegata === false, "la pagina /estensione la trova per ID anche senza ponte (non ancora collegata)");
  }
  /* «ricontrolla»: solo dalle pagine dell'estensione */
  {
    const m = mondo({});
    const r = await m.messaggio("msg", {tipo: "ricontrolla"}, {id: "skovo", tab: {id: 3, url: "https://www.subito.it/x"}});
    ok(!(r && r.permessi), "ricontrolla da una pagina di un portale: ignorato");
    const r2 = await m.messaggio("msg", {tipo: "ricontrolla"}, {id: "skovo", tab: {id: 4, url: BENV}});
    ok(r2 && r2.ok && r2.permessi && r2.permessi.tutti === true, "ricontrolla dalla pagina «Consenti»: stato aggiornato");
  }
}

/* ------------------------------------------------------------------ parte 2: ponte.js in Chromium */
async function parte2() {
  let chromium;
  try { ({chromium} = require("playwright")); } catch (e) { console.log("(playwright non c'è: salto la parte nel browser)"); return; }
  const PONTE = fs.readFileSync(path.join(EXT, "ponte.js"), "utf8");
  const chiamate = [];
  let risposta = 200;
  const server = http.createServer((req, res) => {
    if (req.url.startsWith("/api/studio/browser/collega")) {
      chiamate.push({auth: req.headers.authorization || "", cookie: req.headers.cookie || ""});
      if (risposta !== 200) { res.writeHead(risposta, {"Content-Type": "application/json"}); return res.end('{"error":"no"}'); }
      res.writeHead(200, {"Content-Type": "application/json"});
      return res.end(JSON.stringify({ok: true, chiave: CHIAVE, salone: "WRC Auto"}));
    }
    res.writeHead(200, {"Content-Type": "text/html; charset=utf-8"});
    res.end("<!doctype html><title>Skovo finto</title><h1>Studio</h1>");
  });
  await new Promise(r => server.listen(0, "127.0.0.1", r));
  const BASE = `http://127.0.0.1:${server.address().port}`;
  let browser;
  try { browser = await chromium.launch(); } catch (e) { console.log("(chromium non avviabile: salto)"); server.close(); return; }
  /* chrome.runtime finto: registra quello che arriva all'estensione e risponde come background.js */
  const FINTO = `window.__inviati = []; window.__pronte = [];
    window.chrome = {runtime: {lastError: null, sendMessage(m, cb) { window.__inviati.push(m);
      setTimeout(() => cb({ok: true, versione: "1.4.0", portali: [], accessi: {}, collegata: !!m.chiave, salone: m.salone || "", permessi: true, jarvis: true}), 5); }}};
    window.addEventListener("message", e => { if (e.data && e.data.skovo === "skovo-estensione" && e.data.tipo === "pronta") window.__pronte.push(e.data); });`;
  try {
    /* entrato in Skovo */
    {
      const ctx = await browser.newContext();
      await ctx.addInitScript(FINTO);
      await ctx.addInitScript(`localStorage.setItem("scovo.token", JSON.stringify("tok-segreto-1234567890"));`);
      await ctx.addInitScript(PONTE);
      const page = await ctx.newPage();
      await page.goto(BASE + "/studio");
      await page.waitForFunction(() => window.__pronte.some(p => p.collegata), null, {timeout: 5000}).catch(() => {});
      const inv = await page.evaluate(() => window.__inviati);
      const conChiave = inv.filter(m => m.chiave);
      ok(chiamate.length >= 1 && chiamate[0].auth === "Bearer tok-segreto-1234567890" && !chiamate[0].cookie, "entrato: chiede la chiave al sito, stessa origine, con l'accesso della pagina (niente cookie)");
      ok(conChiave.length === 1 && conChiave[0].chiave === CHIAVE && conChiave[0].salone === "WRC Auto" && conChiave[0].tipo === "ciao", "all'estensione arriva la chiave con il nome del salone");
      ok(!JSON.stringify(inv).includes("tok-segreto"), "l'accesso del salone NON va all'estensione");
      ok(await page.evaluate(() => window.__pronte.some(p => p.collegata && p.salone === "WRC Auto")), "la pagina riceve «pronta» con collegata ✓");
      /* ponte iniettato una seconda volta (schede già aperte all'installazione): risponde una volta sola */
      await page.evaluate(PONTE);
      const prima = await page.evaluate(() => window.__pronte.length);
      await page.evaluate(() => window.postMessage({skovo: "skovo-gestionale", tipo: "ciao"}, location.origin));
      await page.waitForTimeout(300);
      ok(await page.evaluate(n => window.__pronte.length - n, prima) === 1, "ponte iniettato due volte: una risposta sola");
      await ctx.close();
    }
    /* non entrato: niente; poi entra -> si collega da solo */
    {
      chiamate.length = 0;
      const ctx = await browser.newContext();
      await ctx.addInitScript(FINTO);
      await ctx.addInitScript(PONTE);
      const page = await ctx.newPage();
      await page.goto(BASE + "/studio");
      await page.waitForTimeout(800);
      ok(chiamate.length === 0 && !(await page.evaluate(() => window.__inviati.some(m => m.chiave))), "non entrato: nessuna richiesta, nessuna chiave");
      ok(await page.evaluate(() => window.__inviati.some(m => m.tipo === "ciao")), "non entrato: l'estensione si annuncia lo stesso (pagina /estensione la vede)");
      await page.evaluate(() => localStorage.setItem("scovo.token", JSON.stringify("tok-dopo-il-login-123")));
      await page.waitForFunction(() => window.__inviati.some(m => m.chiave), null, {timeout: 8000}).catch(() => {});
      ok(chiamate.length >= 1 && (await page.evaluate(() => window.__inviati.some(m => m.chiave))), "appena entra in Skovo si collega da solo (senza ricaricare)");
      await ctx.close();
    }
    /* accesso scaduto */
    {
      chiamate.length = 0; risposta = 401;
      const ctx = await browser.newContext();
      await ctx.addInitScript(FINTO);
      await ctx.addInitScript(`localStorage.setItem("scovo.token", JSON.stringify("tok-scaduto-1234567"));`);
      await ctx.addInitScript(PONTE);
      const page = await ctx.newPage();
      await page.goto(BASE + "/studio");
      await page.waitForTimeout(800);
      ok(chiamate.length >= 1 && !(await page.evaluate(() => window.__inviati.some(m => m.chiave))), "accesso scaduto (401): nessuna chiave inventata");
      await ctx.close();
    }
  } finally { await browser.close(); server.close(); }
}

(async () => {
  await parte1();
  await parte2();
  console.log(`\n${passi} controlli ok, ${falliti} falliti`);
  process.exit(falliti ? 1 : 0);
})().catch(e => { console.error("NO  errore: " + (e && e.stack || e)); process.exit(1); });
