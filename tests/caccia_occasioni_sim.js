/* Caccia ai difetti del 23/12, area Occasioni, nel browser (disegno nuovo, dati finti, nessun servizio vero).
   Uso: node tests/caccia_occasioni_sim.js   (CO_JS=altro studio_auto.js: la stessa prova sulla pagina di prima)
   Ogni prova è un caso del titolare che prima andava storto. */
"use strict";
const fs = require("fs"), path = require("path");
const W = path.resolve(__dirname, ".."), ST = W + "/dealfinder/web/static/scovo", BASE = "http://studio.test";
const Dati = require(W + "/docs/anteprima_nuovo/dati.js");
const src = fs.readFileSync(__dirname + "/studio_nuovo_sim.js", "utf8");             /* gli stessi moduli della prova grande */
const lista = n => eval(src.match(new RegExp("const " + n + " = (\\[[\\s\\S]*?\\]);"))[1]);
const MOD = lista("MOD"), NUOVI = lista("NUOVI");
const TIPI = {".js": "application/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png", ".woff2": "font/woff2"};
const auto = (id, x = {}) => Object.assign({id, nome: "Volkswagen Golf 1.6 TDI", marca: "Volkswagen", modello: "Golf", anno: 2018, km: 90000, carb: "diesel", cambio: "manuale",
  zona: "Monza (MB)", fonte: "Subito", prezzo: 9000 + id, rip_lo: 0, rip_hi: 0, danno: "nessuno", incidentata: false, gain: 2000, gainMax: 2000, guadagno: "+2.000 €",
  pv: {margine: 2000}, telefono: true, venditore: "privato", voto: 7, distanza: 10}, x);

function pagina() {
  return fs.readFileSync(ST + "/studio.html", "utf8").replace(/__V__/g, "x").replace("</head>", MOD.map(m => `<script src="/static/scovo/${m}.js" defer></script>`).join("") + "</head>")
    .replace("<html ", '<html class="nx" ').replace(/<link[^>]*studio_argento\.css[^>]*>/, m => NUOVI.map(n => m.replace("studio_argento", n)).join(""))
    .replace(/<script[^>]*studio_argento\.js[^>]*><\/script>/, m => NUOVI.map(n => m.replace("studio_argento", n)).join(""));
}
async function apri(browser, srv, mem = {}) {
  const c = await browser.newContext({viewport: {width: 1440, height: 900}, locale: "it-IT", timezoneId: "Europe/Rome"});
  c.setDefaultTimeout(12000);
  const p = await c.newPage(), err = [], req = [], d = new Date(), g = d.toLocaleDateString("sv-SE", {timeZone: "Europe/Rome"});
  p.on("pageerror", e => err.push(e.message));
  await c.addInitScript(m => { window.__aperti = []; window.open = u => { window.__aperti.push(u); return null; };
    try { for (const [k, v] of Object.entries(m)) if (localStorage.getItem("scovo." + k) == null) localStorage.setItem("scovo." + k, JSON.stringify(v)); } catch (e) {} },
    {token: "demo", "studio.ascolto": "tocco", "studio.benvenuto": 1, "studio.jarvis.chiuso": true, "studio.briefing": g, "studio.giornata": g, ...mem});
  await c.route("**/*", async r => {
    const u = new URL(r.request().url()); if (u.host !== "studio.test") return r.fulfill({status: 204, body: ""});
    if (u.pathname === "/studio") return r.fulfill({contentType: "text/html; charset=utf-8", body: pagina()});
    if (u.pathname.startsWith("/static/scovo/")) { const f = process.env.CO_JS && u.pathname.endsWith("/studio_auto.js") ? process.env.CO_JS : ST + "/" + u.pathname.slice(14); return fs.existsSync(f) ? r.fulfill({contentType: TIPI[path.extname(f)] || "application/octet-stream", body: fs.readFileSync(f)}) : r.fulfill({status: 404, body: ""}); }
    const m = r.request().method(), corpo = r.request().postData(); req.push({m, p: u.pathname, q: u.searchParams, corpo});
    let x = await srv(m, u.pathname, u.searchParams, corpo), stato = 200;
    if (x && x.__stato) { stato = x.__stato; x = {error: x.error, errore: x.error}; }
    if (x === undefined) x = Dati(m, u.pathname, u.searchParams, corpo);
    if (x == null) { stato = 404; x = {error: "non disponibile"}; }
    return r.fulfill({status: stato, contentType: "application/json", body: JSON.stringify(x)}).catch(() => {});
  });
  await p.goto(BASE + "/studio");
  await p.waitForFunction(() => window.Studio && window.StudioAuto && document.getElementById("st-pannello").dataset.tab);
  await p.waitForTimeout(500);
  return {c, p, err, req, elenchi: () => req.filter(x => x.p === "/api/studio/auto")};
}
const el = (lista, x = {}) => ({totale: lista.length, auto: lista, altre: 0, nome: "Tutte le auto", ordina: "margine", filtri: {marche: []}, ...x});
const deve = (ok, cosa) => { if (!ok) throw new Error(cosa); };
const schermo = (p, a) => p.evaluate(x => window.StudioAuto.schermo({auto: x}), a);
const scegli = (p, nome, v) => p.evaluate(([n, v]) => { const s = document.querySelector(`#sa-filtri select[name=${n}]`); s.value = v; s.dispatchEvent(new Event("change", {bubbles: true})); }, [nome, v]);
const cerca = (p, t) => p.evaluate(v => { const f = document.getElementById("sa-filtri"); f.elements.testo.value = v; f.requestSubmit(); }, t);
const PROVE = [], prova = (n, fn) => PROVE.push([n, fn]);

prova("filtri detti a voce restano quando ne tocchi un altro", async apriCon => {
  const h = await apriCon((m, p) => p === "/api/studio/auto" ? el([auto(1)]) : undefined);
  await schermo(h.p, {filtri: {marche: ["Volkswagen"], modello: "Golf", versione: "GTI", max: 18000, kmMax: 120000, raggio: 30, zona: "ravenna", guadagno_min: 1700}, ordina: "margine", titolo: "Golf GTI", totale: 1});
  await scegli(h.p, "cambio", "automatico"); await h.p.waitForTimeout(400);
  const q = h.elenchi().pop().q;
  for (const [k, v] of [["marca", "Volkswagen"], ["modello", "Golf"], ["versione", "GTI"], ["prezzo_max", "18000"], ["km_max", "120000"], ["raggio", "30"], ["zona", "ravenna"], ["guadagno_min", "1700"], ["cambio", "automatico"]])
    deve(q.get(k) === v, `${k}: ${q.get(k)} invece di ${v}`);
});
prova("casella: marche di due parole intere al server, e svuotata toglie il filtro", async apriCon => {
  const h = await apriCon((m, p, q) => p === "/api/studio/auto" ? el([auto(1)], q.get("marca") ? {scelte: {marche: [["Alfa Romeo", 1]], modelli: [["Giulietta", 1]], marca: "Alfa Romeo", modello: "Giulietta"}} : {}) : undefined);
  await h.p.evaluate(() => window.Studio.vaiA("auto")); await h.p.waitForSelector("#sa-filtri");
  await cerca(h.p, "Alfa Romeo Giulietta"); await h.p.waitForTimeout(400);
  let q = h.elenchi().pop().q; deve(q.get("marca") === "Alfa Romeo Giulietta" && !q.get("modello"), "diviso dalla pagina: " + q);
  deve(q.get("vista") === "1", "Jarvis non sa che elenco c'è davanti");
  await scegli(h.p, "carburante", "diesel"); await h.p.waitForTimeout(400);
  q = h.elenchi().pop().q; deve(q.get("marca") === "Alfa Romeo Giulietta" && q.get("carburante") === "diesel", "perso toccando il carburante: " + q);
  await cerca(h.p, ""); await h.p.waitForTimeout(400);
  q = h.elenchi().pop().q; deve(!q.get("marca") && !q.get("modello") && q.get("carburante") === "diesel", "casella vuota ma filtro rimasto: " + q);
});
prova("due marche insieme", async apriCon => {
  const h = await apriCon((m, p) => p === "/api/studio/auto" ? el([auto(1)]) : undefined);
  await schermo(h.p, {filtri: {marche: ["BMW", "Audi"]}, ordina: "margine", titolo: "BMW e Audi", totale: 1});
  deve(h.elenchi().pop().q.get("marca") === "BMW, Audi", "una marca persa");
});
prova("«non più disponibile» solo se è vero, e mai nell'elenco dopo", async apriCon => {
  let l = [auto(1), auto(2), auto(3)], altre = 0;
  const h = await apriCon((m, p) => p === "/api/studio/auto" ? el(l, {altre}) : undefined);
  await h.p.evaluate(() => window.Studio.vaiA("auto")); await h.p.waitForSelector(".sa-card");
  const via = () => h.p.evaluate(() => [...document.querySelectorAll(".sa-via")].map(x => x.dataset.saCard));
  l = [auto(1), auto(2)]; await h.p.evaluate(() => window.StudioAuto.giro()); await h.p.waitForTimeout(300);
  deve((await via()).join() === "3", "sparita davvero, non segnata: " + await via());
  l = [auto(7, {marca: "Fiat", modello: "Panda", nome: "Fiat Panda"})]; await cerca(h.p, "panda"); await h.p.waitForTimeout(400);
  deve(!(await via()).length, "la Golf sparita resta nell'elenco delle Panda");
  altre = 50; l = [auto(1), auto(2)]; await cerca(h.p, "golf"); await h.p.waitForTimeout(300);
  l = [auto(4), auto(1)]; await h.p.evaluate(() => window.StudioAuto.giro()); await h.p.waitForTimeout(300);
  deve(!(await via()).length, "elenco tagliato a 200: un'auto ancora in vendita detta «non più disponibile»");
});
prova("scheda: un errore di rete non la chiude per sempre", async apriCon => {
  let rotto = true;
  const h = await apriCon((m, p, q) => p === "/api/studio/auto" ? (rotto && q.get("ids") ? {__stato: 500, error: "rete"} : el([auto(9)])) : p === "/api/affari/9" ? (rotto ? {__stato: 500, error: "rete"} : auto(9)) : undefined);
  await h.p.evaluate(() => window.StudioAuto.apri(9)); await h.p.waitForTimeout(400);
  deve(!(await h.p.locator(".sa-det").count()), "doveva dire l'errore");
  rotto = false; await h.p.evaluate(() => window.StudioAuto.apri(9)); await h.p.waitForTimeout(500);
  deve(await h.p.locator(".sa-det").count() === 1, "la scheda resta sull'errore di prima");
});
prova("Contatta: un tocco solo, subito un segno, e poi «Già contattata»", async apriCon => {
  const h = await apriCon(async (m, p) => {
    if (p === "/api/studio/auto") return el([auto(1, {rip_hi: 400, rip_lo: 100, danno: "leggero"})]);
    if (p === "/api/studio/auto/1/contatta") { await new Promise(r => setTimeout(r, 700)); return {ok: true, auto_id: 1, via: "unipile", mandato: true, frase: "Ho scritto al venditore su WhatsApp"}; }
  });
  await h.p.evaluate(() => window.Studio.vaiA("auto")); await h.p.waitForSelector(".sa-card");
  await h.p.evaluate(() => { const b = document.querySelector("[data-sa-contatta]"); b.click(); b.disabled = false; b.click(); });
  await h.p.waitForTimeout(200);
  deve(/Un attimo/.test(await h.p.locator("[data-sa-contatta]").first().textContent()), "nessun segno mentre lavora");
  await h.p.waitForTimeout(1000);
  deve(h.req.filter(x => /contatta$/.test(x.p)).length === 1, "due richieste");
  deve(/Già contattata/.test(await h.p.locator(".sa-card").first().textContent()), "non segnata come contattata");
  deve(/^Contatta$/.test((await h.p.locator("[data-sa-contatta]").first().textContent()).trim()), "tasto rimasto su «Un attimo»");
});
prova("numero fisso: niente tasto WhatsApp; cellulare: link giusto", async apriCon => {
  let tel = "+39 02 1234567";
  const h = await apriCon((m, p) => p === "/api/studio/auto" ? el([auto(1)]) : /contatto$/.test(p) ? {url: "https://www.subito.it/x-1.htm", tel} : undefined);
  await h.p.evaluate(() => window.Studio.vaiA("auto")); await h.p.waitForSelector(".sa-card");
  const link = async () => { await h.p.evaluate(() => document.querySelector("[data-sa-numero]").click()); await h.p.waitForTimeout(400); return h.p.evaluate(() => (document.querySelector("dialog[open] a.wa") || {}).href || ""); };
  deve(await link() === "", "WhatsApp proposto per un numero fisso");
  await h.p.evaluate(() => document.querySelector("dialog[open]").close());
  tel = "0039 345 000 0001"; const l = await link(); deve(l.startsWith("https://wa.me/393450000001?text="), "link sbagliato: " + l);
});
prova("auto scelte: «Avvisami» non salva un avviso per ogni auto", async apriCon => {
  const h = await apriCon((m, p) => p === "/api/studio/auto" ? el([auto(1)]) : undefined);
  await schermo(h.p, {ids: [1], titolo: "Nuove dalle tue ricerche", totale: 1});
  await h.p.evaluate(() => document.querySelector("[data-sa-avvisa-filtri]").click()); await h.p.waitForTimeout(300);
  deve(!h.req.some(x => x.p === "/api/ricerche" && x.m === "POST"), "salvata una ricerca senza filtri");
});

(async () => {
  const browser = await require("playwright").chromium.launch(); let ko = 0;
  try {
    for (const [nome, fn] of PROVE) {
      if (process.env.CO_SOLO && !nome.includes(process.env.CO_SOLO)) continue;
      let h; const apriCon = async (srv, mem) => h = await apri(browser, srv, mem);
      try { await fn(apriCon); if (h.err.length) throw new Error("errore JavaScript: " + h.err[0]); console.log("ok " + nome); }
      catch (e) { ko++; console.log("KO " + nome + ": " + String(e.message).slice(0, 300)); }
      if (h) await h.c.close().catch(() => {});
    }
  } finally { await browser.close(); }
  console.log(ko ? ko + " KO" : "tutte ok"); process.exitCode = ko ? 1 : 0;
})();
