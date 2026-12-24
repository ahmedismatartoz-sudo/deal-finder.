/* programma.cjs · apre il VERO Skovo Studio (i file di dealfinder/web/static/scovo, letti adesso) con dati dimostrativi e l'orologio in mano nostra.
   Nessun collegamento con clienti o server veri: ogni richiesta riceve una risposta finta da dati.cjs. Se il gestionale cambia, cambiano da sole anche le animazioni. */
"use strict";
const fs = require("fs"), path = require("path"), {chromium} = require("playwright");
const W = path.resolve(__dirname, "../.."), ST = W + "/dealfinder/web/static/scovo", BASE = "http://studio.test";
const Dati = require("./dati.cjs");
const MOD = ["studio_prezzi", "studio_posta", "studio_notifiche", "studio_crm", "studio_video", "studio_officina", "studio_passaggi", "studio_auto", "studio_portali", "studio_browser", "studio_conti", "studio_su_misura", "studio_tutto", "studio_social", "studio_sito", "studio_permuta", "studio_b2b", "studio_chat", "studio_proattivo", "studio_assistente", "studio_planner", "studio_inbox"];
const NUOVI = ["studio_nuovo_sfera", "studio_nuovo", "studio_nuovo_jarvis", "studio_nuovo_sezioni", "studio_nuovo_comodo", "studio_nuovo_moto", "studio_nuovo_palco", "studio_nuovo_guscio", "studio_scene_officina", "studio_scene_auto", "studio_scene_clienti", "studio_scene_vetrina"];
const TIPI = {".js": "application/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png", ".webp": "image/webp", ".jpg": "image/jpeg", ".woff2": "font/woff2", ".woff": "font/woff"};
const FORMATI = {telefono: {viewport: {width: 390, height: 844}, isMobile: true, hasTouch: true, deviceScaleFactor: 2.77}, computer: {viewport: {width: 1120, height: 630}, deviceScaleFactor: 1.72}, tablet: {viewport: {width: 820, height: 1100}, deviceScaleFactor: 1.6}};
function pagina() {
  const h = fs.readFileSync(ST + "/studio.html", "utf8").replace(/__V__/g, "x").replace("</head>", MOD.map(m => `<script src="/static/scovo/${m}.js" defer></script>`).join("") + "</head>");
  return h.replace("<html ", '<html class="nx" ').replace(/<link[^>]*studio_argento\.css[^>]*>/, m => NUOVI.map(n => m.replace("studio_argento", n)).join("")).replace(/<script[^>]*studio_argento\.js[^>]*><\/script>/, m => NUOVI.map(n => m.replace("studio_argento", n)).join(""));
}
const giorno = d => d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
let browser = null;
async function apri({formato = "telefono", ora = "10:24", par = {}, scuro = false, sito = null} = {}) {
  browser = browser && browser.isConnected() ? browser : await chromium.launch({args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]});
  const c = await browser.newContext({...FORMATI[formato], locale: "it-IT", timezoneId: "Europe/Rome", colorScheme: scuro ? "dark" : "light"}); c.setDefaultTimeout(20000);
  const p = await c.newPage(), errori = [], d = new Date(); d.setHours(...ora.split(":").map(Number), 0, 0);
  p.on("pageerror", e => errori.push(e.message)); await p.clock.install({time: d});
  await c.addInitScript(mem => { try { for (const [k, v] of Object.entries(mem)) localStorage.setItem("scovo." + k, JSON.stringify(v)); } catch (e) {} },
    {token: "demo", "nxc.detto": 1, "studio.ascolto": "tocco", "studio.benvenuto": 1, "studio.jarvis.chiuso": true, "studio.briefing": giorno(d), "studio.giornata": giorno(d)});
  await c.route("**/*", async r => {
    const u = new URL(r.request().url()); if (u.host !== "studio.test") return r.fulfill({status: 204, body: ""});
    if (u.pathname.startsWith("/siti/") || u.pathname === "/sito") { const f = path.join(__dirname, "..", u.pathname === "/sito" ? "siti/index.html" : path.normalize(u.pathname)); return fs.existsSync(f) ? r.fulfill({contentType: {".html": "text/html; charset=utf-8", ".glb": "model/gltf-binary"}[path.extname(f)] || TIPI[path.extname(f)], body: fs.readFileSync(f)}) : r.fulfill({status: 404, body: ""}); }
    if (u.pathname === "/studio") return r.fulfill({contentType: "text/html; charset=utf-8", body: pagina()});
    if (/^\/(mezzi|salone-foto)\//.test(u.pathname)) { const f = path.join(__dirname, "mezzi", path.basename(u.pathname)); return fs.existsSync(f) ? r.fulfill({contentType: TIPI[path.extname(f)], body: fs.readFileSync(f)}) : r.fulfill({status: 404, body: ""}); }
    if (u.pathname.startsWith("/static/scovo/")) { const f = ST + "/" + u.pathname.slice(14); return fs.existsSync(f) ? r.fulfill({contentType: TIPI[path.extname(f)] || "application/octet-stream", body: fs.readFileSync(f)}) : r.fulfill({status: 404, body: ""}); }
    const x = Dati(r.request().method(), u.pathname, u.searchParams, r.request().postData(), par);
    return r.fulfill({status: x == null ? 404 : 200, contentType: "application/json", body: JSON.stringify(x == null ? {error: "non disponibile"} : x)}).catch(() => {});
  });
  if (sito) { await c.addInitScript(() => { window.FERMO = 1; }); await p.goto(BASE + "/sito?b=" + sito.replace("+vecchio", "&v=1")); for (let i = 0; i < 120 && !(await p.evaluate(() => window.PRONTO)); i++) { await p.clock.runFor(50); await new Promise(r => setTimeout(r, 250)); } return {c, p, errori, formato}; }
  await p.goto(BASE + "/studio"); await avanti(p, 1500); await p.waitForFunction(() => window.Studio && document.querySelector("#st-pannello") && document.querySelector("#st-pannello").children.length, null, {timeout: 20000, polling: 100}).catch(() => {}); await avanti(p, 1500);
  return {c, p, errori, formato};
}
/* avanti di ms: orologio della pagina a passi di 16 ms, e animazioni CSS portate a mano allo stesso punto */
async function passo(p, ms, cieco) {
  await p.clock.runFor(ms);
  await p.evaluate(([ms, cieco]) => { if (window.disegna && !cieco) window.disegna(); for (const a of document.getAnimations()) { if (a.__t == null) { a.__t = 0; a.pause(); } a.__t += ms; const q = a.effect && a.effect.getComputedTiming(), f = q ? q.endTime : 0; if (f !== Infinity && a.__t >= f) { try { a.finish(); } catch (e) {} } else a.currentTime = a.__t; } }, [ms, !!cieco]);
}
async function avanti(p, ms) { for (let t = 0; t < ms; t += 100) { await passo(p, 100, t + 100 < ms); await new Promise(r => setTimeout(r, 12)); } }
module.exports = {apri, passo, avanti, chiudi: () => browser && browser.close(), FORMATI, TIPI};
if (require.main === module) (async () => {        // node programma.cjs uscita/ [formato] : una foto per ogni sezione, per controllare che tutto si apra
  const out = process.argv[2], f = process.argv[3] || "telefono"; fs.mkdirSync(out, {recursive: true}); const {p, errori} = await apri({formato: f});
  const T = await p.evaluate(() => [...document.querySelectorAll("#st-tabs [data-tab]")].map(b => b.dataset.tab)); console.log(T.join(" "));
  for (const t of T) { errori.length = 0; await p.evaluate(t => { window.Studio.vaiA(t); scrollTo(0, 0); }, t); await avanti(p, 1600); await p.screenshot({path: `${out}/${f}_${t}.jpg`, type: "jpeg", quality: 80}); if (errori.length) console.log("ERR", t, errori[0].slice(0, 160)); }
  await browser.close();
})();
