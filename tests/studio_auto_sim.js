/* Skovo Studio, area auto-come-skovo: la scheda "Occasioni" nel browser (Playwright + Chromium) con API finte.
   Uso: node tests/studio_auto_sim.js <risultati.json> [cartella_screenshot]   (--elenco: solo i nomi degli scenari)
   La pagina /studio si costruisce come fa il server (studio_api.pagina): studio.html + lo script del modulo.
   Dopo ogni scenario: nessun errore JavaScript, nessuno scorrimento orizzontale, nessun HTML iniettato, mai il
   numero del privato nel testo della pagina. Con una cartella di screenshot fa anche la pagina Skovo originale
   (index.html + app.js con le stesse auto) per il confronto. */
"use strict";
const fs = require("fs");
const path = require("path");
const {chromium} = require("playwright");

const RADICE = path.resolve(__dirname, "..");
const STATICO = path.join(RADICE, "dealfinder/web/static/scovo");
const OUT = process.argv[2] || "-";
const FOTO = process.argv[3] || "";
const BASE = "http://studio.test";
const TEL = "333 765 4321";
const XSS = '<img src=x onerror="window.__xss=1"><script>window.__xss=1</script>';
const VP = {
  tel: {viewport: {width: 390, height: 844}, isMobile: true, hasTouch: true, deviceScaleFactor: 2},
  pc: {viewport: {width: 1366, height: 800}},
};
const ADESSO = Date.now();
const iso = ms => new Date(ms).toISOString();

/* ---------------------------------------------------------------- auto finte (come le dà /api/studio/auto) */
const COLORI = {101: ["#3d4f63", "#9fb4c8"], 102: ["#7a1f1f", "#d97b6c"], 103: ["#1f3b2c", "#7fb79a"], 104: ["#2b2b2b", "#a5a5a5"],
                105: ["#e8e2d6", "#b9ad97"], 106: ["#0f2a52", "#6c93cf"], 108: ["#5a4a1e", "#d8bd6b"]};
function auto(id, marca, modello, versione, prezzo, gain, x = {}) {
  return Object.assign({id, nome: `${marca} ${modello} ${versione}`, marca, modello, anno: 2018, km: 98000, carb: "diesel", cambio: "manuale",
    zona: "Monza (MB)", area: "milano", fonte: "Subito", prezzo, mercato: prezzo + gain + 1500, rip_lo: 0, rip_hi: 0, danno: "nessuno",
    incidentata: false, pv: {margine: gain, M: prezzo + gain + 1500, R: prezzo + gain + 900, categoria: "opportunita", etichetta: "Sotto il prezzo di mercato"},
    riv: prezzo + gain + 900, gain, gainMax: gain, guadagno: "+" + String(gain).replace(/\B(?=(\d{3})+(?!\d))/g, ".") + " €",
    foto: `/api/foto/${id}/0`, n_foto: 4, visto_dal: iso(ADESSO - 3 * 864e5), entrata: iso(ADESSO - 3 * 864e5), nuova: false,
    distanza: 14, telefono: true, venditore: "privato", voto: 7, giorni_vendita: 21, giorni_veloci: 9, velocita: "veloce"}, x);
}
function elenco(modo) {
  const s = v => modo === "xss" ? v + " " + XSS : v;
  return [
    auto(102, "Volkswagen", "Golf", s("2.0 TDI 150 CV Highline"), 14500, 1900, {anno: 2019, km: 80000, voto: 9, giorni_vendita: 12, nuova: true, entrata: iso(ADESSO - 36e5)}),
    auto(101, "Volkswagen", "Golf", "1.6 TDI Business BlueMotion", 12900, 2200, {km: 121000}),
    auto(106, "BMW", "Serie 1", "116d 5p. Advantage", 13900, 2600, {km: 110000, telefono: false, chat_subito: true, voto: 6, giorni_vendita: 28, zona: "Bergamo (BG)", distanza: 41}),
    auto(105, "Fiat", "Panda", "1.2 Lounge", 6900, 1700, {km: 70000, carb: "benzina", avviso_verifica: true, voto: 8, giorni_vendita: 15, zona: "Milano (MI)", distanza: 9}),
    auto(104, "Volkswagen", "Polo", "1.0 TSI Comfortline", 9400, 1600, {carb: "benzina", voto: 4, giorni_vendita: 47, rip_lo: 300, rip_hi: 650, danno: "leggero"}),
  ];
}
function dettaglio(id, modo) {
  const c = elenco(modo).find(x => x.id === id) || elenco(modo)[0];
  return Object.assign({}, c, {foto_tutte: [0, 1, 2, 3].map(i => `/api/foto/${id}/${i}`), descrizione: "Tagliandata, unico proprietario.",
    tel: c.telefono, privato: true, controlli: c.avviso_verifica ? ["Chilometraggio da verificare col libretto"] : [],
    valutazione: {M: c.mercato, n: 11, totale_costi: 590},
    trattativa: {voto: 7, giorni_in_vendita: 34, ribassi: 2, sceso_euro: 800, prezzo_iniziale: c.prezzo + 800,
      comportamento: {voto: 7, tono: "good", sintesi: "Si può trattare bene", righe: [{k: "In vendita da", v: "34 giorni", tono: "good"}, {k: "Prezzo", v: "abbassato 2 volte · −800 €", tono: "good"}],
                      attesa: "Ha già ceduto 800 € in 34 giorni: vuole chiudere."},
      mercato: {medio: c.mercato, in_vendita: 8, giorni_vendita: c.giorni_vendita, giorni_veloci: 6, concorrenza: "poca"},
      prezzi: {apertura: c.prezzo - 900},
      messaggio: "Buongiorno, ho visto la sua Golf su Subito. È ancora disponibile?",
      storico: [{data: "2026-11-08", prezzo: c.prezzo + 800, variazione: null}, {data: "2026-11-21", prezzo: c.prezzo + 400, variazione: -400}, {data: "2026-12-03", prezzo: c.prezzo, variazione: -400}]},
    perizia: {giudizio: "Buon affare", prezzo_vendita: c.prezzo + 2900}});
}
function fotoSvg(id, pos) {
  const [a, b] = COLORI[id] || ["#444", "#999"];
  const sh = [0, 14, -10, 6][pos % 4];
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 500"><defs><linearGradient id="c" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#dfe7ef"/><stop offset=".62" stop-color="#f3f1ec"/><stop offset=".63" stop-color="#9c9a94"/><stop offset="1" stop-color="#6f6d68"/></linearGradient>
  <linearGradient id="k" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${b}"/><stop offset="1" stop-color="${a}"/></linearGradient></defs>
  <rect width="800" height="500" fill="url(#c)"/><g transform="translate(${80 + sh},120)">
  <ellipse cx="320" cy="300" rx="330" ry="26" fill="#000" opacity=".22"/>
  <path d="M30 230 Q30 190 80 180 L190 160 Q260 80 360 76 L470 76 Q540 80 600 160 L640 176 Q680 186 680 224 L680 262 Q680 280 660 280 L40 280 Q30 280 30 262 Z" fill="url(#k)"/>
  <path d="M215 160 Q270 100 355 96 L450 96 Q510 100 560 160 Z" fill="#cfe0ee" opacity=".85"/><path d="M385 96 L385 160" stroke="${a}" stroke-width="8"/>
  <circle cx="160" cy="282" r="54" fill="#1b1b1b"/><circle cx="160" cy="282" r="26" fill="#bdbdbd"/><circle cx="530" cy="282" r="54" fill="#1b1b1b"/><circle cx="530" cy="282" r="26" fill="#bdbdbd"/>
  <rect x="610" y="196" width="50" height="14" rx="6" fill="#fff6cc"/></g></svg>`;
}

/* ---------------------------------------------------------------- server finto */
function nuovoServer(modo) {
  const st = {req: [], over: {}, giro: 0, auto: elenco(modo)};
  function rispondi(metodo, p, q, corpo) {
    const k = metodo + " " + p;
    const ov = st.over[k] || st.over[p];
    if (ov) return typeof ov === "function" ? ov(corpo, q) : ov;
    let m;
    if (p === "/api/studio/info") return {json: {salone: "WRC Auto", voce: false, ai: true, impostazioni: {operatori: ["Marco"]}}};
    if (p === "/api/studio/avvisi") return {json: {avvisi: [], azione: null}};
    if (p === "/api/studio/briefing") return {json: {risposta: "Buongiorno."}};
    if (p === "/api/studio/riepilogo") return {json: {data: "12/12/2026", appuntamenti_oggi: [], lavori_aperti: 2, lavori_pronti_da_avvisare: [], auto_in_vendita: 14}};
    if (p === "/api/studio/agenda") return {json: {appuntamenti: []}};
    if (p === "/api/studio/auto/novita") return {json: st.novita || {da_dire: [], silenzio: false}};
    if (p === "/api/studio/auto") {
      let a = st.auto;
      if (q.get("ids")) { const ids = q.get("ids").split(",").map(Number); a = ids.map(i => a.find(x => x.id === i) || elenco(modo).find(x => x.id === i)).filter(Boolean); }
      else {
        const mod = (q.get("modello") || "").toLowerCase(), mar = (q.get("marca") || "").toLowerCase();
        if (mod) a = a.filter(x => x.modello.toLowerCase() === mod);
        if (mar && mar !== "volkswagen" && mar !== "bmw" && mar !== "fiat") a = a.filter(x => x.modello.toLowerCase() === mar);
        else if (mar) a = a.filter(x => x.marca.toLowerCase() === mar);
        if (q.get("prezzo_max")) a = a.filter(x => x.prezzo <= Number(q.get("prezzo_max")));
        if (q.get("carburante")) a = a.filter(x => x.carb === q.get("carburante"));
        if (q.get("nuove_ore")) a = a.filter(x => x.nuova);
      }
      const o = q.get("ordina");
      a = a.slice().sort((x, y) => o === "voto" ? y.voto - x.voto : o === "prezzo" ? x.prezzo - y.prezzo : o === "km" ? x.km - y.km : y.gain - x.gain);
      return {json: {totale: a.length, auto: a, altre: 0, nome: q.get("modello") ? "Golf diesel sotto 15.000 €" : "Tutte le auto", ordina: o || "margine",
                     filtri: {marche: q.get("marca") ? ["Volkswagen"] : [], modello: q.get("modello") || "", max: Number(q.get("prezzo_max")) || null, carb: q.get("carburante") ? [q.get("carburante")] : []},
                     aggiornato: iso(Date.now())}};
    }
    if ((m = p.match(/^\/api\/affari\/(\d+)$/))) return {json: dettaglio(Number(m[1]), modo)};
    if ((m = p.match(/^\/api\/affari\/(\d+)\/contatto$/))) return {json: {url: `https://www.subito.it/auto/annuncio-${m[1]}.htm`, tel: Number(m[1]) === 106 ? null : TEL}};
    if ((m = p.match(/^\/api\/affari\/(\d+)\/appuntamento$/))) return {json: {ok: true, id: 55, scartate: []}};
    if (p === "/api/ricerche") return {status: 201, json: {id: 9, nome: "Golf 2018-2020 diesel sotto 14.800 €", filtri: corpo.filtri, frequenza: "subito", attiva: true}};
    if ((m = p.match(/^\/api\/gestionale\/da_sito\/(\d+)$/))) return {status: 201, json: {auto_id: 77, gia: false, link: "/gestionale#auto=77"}};
    if (p === "/api/studio/chiedi") return {json: st.chiedi || {risposta: "Fatto.", auto: [], germania: [], link: [], azione: null, passi: [], aggiorna: []}};
    return {status: 404, json: {error: "Non trovato"}};
  }
  st.rispondi = rispondi;
  return st;
}
const TIPI = {".js": "application/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png", ".html": "text/html"};

function init(cfg) {
  window.__sa = {detto: []};
  try {
    localStorage.setItem("scovo.token", JSON.stringify("tok-prova")); localStorage.setItem("scovo.studio.ascolto", JSON.stringify("tocco")); localStorage.setItem("scovo.studio.giornata", JSON.stringify((d => d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"))(new Date())));  /* unione 12/12: niente «Tocca ovunque» né giornata (jarvis-presente) in questo scenario */
    localStorage.setItem("scovo.studio.tab", JSON.stringify(cfg.tab || "oggi"));
    localStorage.setItem("scovo.studio.briefing", JSON.stringify(new Date().toISOString().slice(0, 10)));
    localStorage.setItem("scovo.user", JSON.stringify({name: "Mario Rossi", email: "m@example.it", role: "commerciante", permessi: ["auto", "studio"]}));
    localStorage.setItem("scovo.posChiesta", "true");
    localStorage.setItem("scovo.pos", JSON.stringify({fonte: "milano"}));
  } catch (e) {}
  const finta = {speak(u) { window.__sa.detto.push(u.text); setTimeout(() => u.onend && u.onend(), 30); }, cancel() {}, getVoices() { return []; },
                 speaking: false, pending: false, paused: false, addEventListener() {}, removeEventListener() {}};
  Object.defineProperty(window, "speechSynthesis", {value: finta, configurable: true});
}

async function apri(browser, opt) {
  const ctx = await browser.newContext({...VP[opt.vp || "tel"], colorScheme: opt.tema || "light", locale: "it-IT"});
  const srv = nuovoServer(opt.modo || "normale");
  if (opt.over) Object.assign(srv.over, opt.over);
  const errori = [], console_ = [];
  await ctx.addInitScript(init, {tab: opt.tab});
  await ctx.route("**/*", async route => {
    const req = route.request(), u = new URL(req.url());
    if (u.host !== "studio.test") return route.fulfill({status: 204, body: ""});
    if (u.pathname === "/studio") {
      /* come studio_api.pagina: gli script dei moduli prima di </head> */
      const html = fs.readFileSync(path.join(STATICO, "studio.html"), "utf8").replace(/__V__/g, "sa")
        .replace("</head>", '<script src="/static/scovo/studio_auto.js?v=sa" defer></script></head>');
      return route.fulfill({status: 200, contentType: "text/html; charset=utf-8", body: html});
    }
    if (u.pathname === "/skovo") {
      const html = fs.readFileSync(path.join(STATICO, "index.html"), "utf8").replace(/__V__/g, "sa");
      return route.fulfill({status: 200, contentType: "text/html; charset=utf-8", body: html});
    }
    if (u.pathname.startsWith("/static/scovo/")) {
      const f = path.join(STATICO, path.basename(u.pathname));
      if (!fs.existsSync(f)) return route.fulfill({status: 404, body: ""});
      return route.fulfill({status: 200, contentType: TIPI[path.extname(f)] || "application/octet-stream", body: fs.readFileSync(f)});
    }
    const mf = u.pathname.match(/^\/api\/foto\/(\d+)\/(\d+)$/);
    if (mf) return route.fulfill({status: 200, contentType: "image/svg+xml", body: fotoSvg(Number(mf[1]), Number(mf[2]))});
    if (u.pathname.startsWith("/api/")) {
      let corpo = {};
      const raw = req.postData();
      if (raw) { try { corpo = JSON.parse(raw); } catch (e) {} }
      srv.req.push({metodo: req.method(), path: u.pathname, q: u.search, corpo});
      /* pagina Skovo originale: le sue API di avvio */
      if (u.pathname === "/api/auth/metodi") return route.fulfill({status: 200, contentType: "application/json", body: "{}"});
      if (u.pathname === "/api/me") return route.fulfill({status: 200, contentType: "application/json", body: JSON.stringify({name: "Mario Rossi", email: "m@example.it", role: "commerciante", permessi: ["auto", "studio"], pos_fonte: "milano"})});
      if (u.pathname === "/api/affari") return route.fulfill({status: 200, contentType: "application/json", body: JSON.stringify({items: srv.auto.map(x => Object.assign({}, x, {pv: x.pv})), soglie: [[5000, 1500], [8000, 2000], [12000, 1500], [null, 1500]], costi_fissi: {tagliando_pulizia: 200}, oltre_raggio: false})});
      const r = srv.rispondi(req.method(), u.pathname, u.searchParams, corpo) || {};
      if (u.pathname === "/api/studio/chiedi" && srv.ritardo) await new Promise(x => setTimeout(x, srv.ritardo));
      return route.fulfill({status: r.status || 200, contentType: "application/json", body: r.json === undefined ? "" : JSON.stringify(r.json)});
    }
    if (u.pathname === "/" || u.pathname === "/gestionale") return route.fulfill({status: 200, contentType: "text/html", body: "<p>sito</p>"});
    return route.fulfill({status: 404, body: ""});
  });
  const page = await ctx.newPage();
  page.on("pageerror", e => errori.push("pageerror: " + String(e.stack || e.message || e).split("\n").slice(0, 3).join(" | ")));
  page.on("console", m => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) console_.push(m.text()); });
  page.on("dialog", d => d.dismiss().catch(() => {}));
  const h = {page, ctx, srv, errori, console_, opt, phone: (opt.vp || "tel") === "tel"};
  await page.goto(BASE + (opt.url || "/studio"), {waitUntil: "domcontentloaded"});
  await page.waitForTimeout(400);
  /* tema Argento: Studio entra sempre da «Oggi»; la sezione chiesta si apre dalla navigazione in alto (come una persona) */
  if (opt.tab && opt.tab !== "oggi" && !opt.url) await vaiSezione(h, opt.tab);
  return h;
}
async function vaiSezione(h, k) {
  await h.page.waitForSelector(".sx-nav", {timeout: 8000});
  const premi = async l => { if (h.phone) await l.tap(); else await l.click(); };
  const dir = h.page.locator(`.sx-nav [data-sx="${k}"]`);
  if (await dir.isVisible().catch(() => false)) await premi(dir);
  else {
    const nome = await h.page.evaluate(k => document.querySelector(`#st-tabs [data-tab="${k}"]`).textContent.trim(), k);
    await premi(h.page.locator(".sx-nav button").filter({hasText: /^Altro$/}));
    await premi(h.page.locator(".sx-pop button").filter({hasText: new RegExp(`^${nome}$`)}));
  }
  await h.page.waitForFunction(k => document.getElementById("st-pannello").dataset.tab === k, k, {timeout: 8000});
}
const vero = (c, msg) => { if (!c) throw new Error(msg); };
async function attendi(cond, msg, ms = 6000) {
  const fine = Date.now() + ms;
  for (;;) { let ok = false; try { ok = await cond(); } catch (e) {} if (ok) return; if (Date.now() > fine) throw new Error(typeof msg === "function" ? await msg() : msg); await new Promise(r => setTimeout(r, 120)); }
}
async function tocca(h, sel) {
  const loc = h.page.locator(sel).first();
  await loc.waitFor({state: "visible", timeout: 8000});
  if (h.phone) await loc.tap(); else await loc.click();
  await h.page.waitForTimeout(250);
}
const pannello = h => h.page.locator("#st-pannello").innerText();
const reqs = (h, re, metodo) => h.srv.req.filter(r => re.test(r.path) && (!metodo || r.metodo === metodo));
async function occasioni(h) {
  /* Argento: niente #st-tabs; si va alla sezione dalla navigazione in alto («Altro» → Occasioni) */
  await vaiSezione(h, "auto");
  await attendi(async () => (await h.page.locator(".sa-card").count()) > 0, "nessuna scheda auto");
}
async function foto(h, nome, pieno) {
  if (!FOTO) return;
  await h.page.waitForTimeout(300);
  await h.page.screenshot({path: path.join(FOTO, nome + ".png"), fullPage: !!pieno});
}
async function controlli(h) {
  const c = await h.page.evaluate(tel => {
    const de = document.documentElement;
    const larghi = [...document.querySelectorAll("body *")].filter(e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
      if (!r.width || s.position === "fixed" || e.closest(".st-tabs,.st-chat,dialog,.st-jarvis:not(.aperto),.sa-gal")) return false; return r.right > de.clientWidth + 1; })
      .slice(0, 3).map(e => e.tagName + "." + e.className);
    const testo = document.body.innerText.replace(/\s/g, "");
    return {sw: de.scrollWidth, cw: de.clientWidth, larghi, xss: !!window.__xss, iniettati: document.querySelectorAll('img[src="x"],[onerror]').length,
            numero: testo.includes(tel.replace(/\s/g, ""))};
  }, TEL);
  const e = [];
  if (c.sw > c.cw + 1) e.push(`scorrimento orizzontale ${c.sw}>${c.cw} ${c.larghi.join(", ")}`);
  if (c.xss || c.iniettati) e.push("XSS");
  if (c.numero) e.push("numero del privato in chiaro nella pagina");
  e.push(...h.errori.slice(0, 3));
  if (h.console_.length) e.push("console: " + h.console_.slice(0, 2).join(" | "));
  return e;
}

/* ---------------------------------------------------------------- scenari */
const SC = [];
const sc = (nome, opt, fn) => SC.push({nome, opt, fn});

for (const vp of ["tel", "pc"]) for (const tema of ["light", "dark"]) {
  sc(`elenco-${vp}-${tema}`, {vp, tema}, async h => {
    await occasioni(h);
    const n = await h.page.locator(".sa-card").count();
    vero(n === 5, "schede: " + n);
    const t = await pannello(h);
    vero(/Voto 9\/10/.test(t) && /Si vende in ~12 gg/.test(t) && /Numero: sì/.test(t) && /Chat Subito/.test(t), "voto/vendita/contatto mancanti: " + t.slice(0, 300));
    vero(/\+1\.900 €/.test(t) && /margine prudente/.test(t) && /Verificare prima di pagare/.test(t), "margine o antifrode mancanti");
    vero(/In tempo reale/.test(t) && /Nuova/.test(t), "segnale tempo reale o nuova mancante");
    vero(await h.page.locator(".sa-card").first().locator(".sa-tasti button").count() === 4, "4 tasti per scheda");
    vero(await h.page.locator(".card.k5 .k5-soldi").count() === 5, "card non in stile Skovo (k5)");
    const tasti = await h.page.$$eval(".sa-tasti .st-btn", b => b.map(x => x.getBoundingClientRect().height));
    vero(tasti.every(x => x >= 40), "tasti troppo piccoli per le dita");
    await foto(h, `auto_occasioni_${vp}_${tema}`, vp === "pc");
  });
}
sc("jarvis-cerca-mostra-schede", {vp: "tel"}, async h => {
  h.srv.chiedi = {risposta: "Ne ho trovate 2: la migliore è la Golf del 2019 a 14.500 € con 1.900 € di margine e voto 9.", auto: [{id: 102, nome: "Volkswagen Golf"}, {id: 101, nome: "Volkswagen Golf"}],
                  germania: [], link: [], azione: null, passi: ["cerca_affari"], aggiorna: ["auto"],
                  schermo: {auto: {filtri: {marche: ["Volkswagen"], modello: "Golf", max: 15000, carb: ["diesel"]}, ordina: "margine", titolo: "Golf diesel sotto 15.000 €", totale: 2}}};
  await h.page.evaluate(() => document.getElementById("st-jarvis").classList.add("aperto"));
  await h.page.fill("#st-testo", "cercami una Golf diesel sotto 15.000");
  await tocca(h, "#st-scrivi button[type=submit]");
  await attendi(async () => (await h.page.locator(".sa-card").count()) === 2, async () => "schede dopo la voce: " + await h.page.locator(".sa-card").count());
  const r = reqs(h, /^\/api\/studio\/auto$/).pop();
  vero(/marca=Volkswagen/.test(r.q) && /modello=Golf/.test(r.q) && /prezzo_max=15000/.test(r.q) && /carburante=diesel/.test(r.q), "filtri della voce non passati: " + r.q);
  vero(await h.page.evaluate(() => window.Studio.S.tab) === "auto", "non è passato alla sezione Occasioni");
  vero(!(await h.page.locator("#st-jarvis").getAttribute("class")).includes("aperto"), "il foglio dell'assistente copre le schede");
  vero(/sezione Occasioni/.test(await h.page.locator("#st-chat").innerText()), "manca il rimando in chat");
  vero(/Golf diesel sotto 15\.000/.test(await pannello(h)), "titolo della ricerca");
  await attendi(async () => (await h.page.evaluate(() => window.__sa.detto.join(" "))).includes("Golf del 2019"), "Jarvis non ha detto le migliori");
  await foto(h, "auto_jarvis_cerca_tel");
});
sc("jarvis-cerca-pc", {vp: "pc"}, async h => {
  h.srv.chiedi = {risposta: "Ne ho trovate 2: la migliore è la Golf del 2019 a 14.500 €.", auto: [{id: 102}], germania: [], link: [], azione: null, passi: ["cerca_affari"], aggiorna: ["auto"],
                  schermo: {auto: {filtri: {marche: ["Volkswagen"], modello: "Golf", max: 15000, carb: ["diesel"]}, ordina: "margine", titolo: "Golf diesel sotto 15.000 €", totale: 2}}};
  await h.page.fill("#st-testo", "cercami una Golf diesel sotto 15.000");
  await tocca(h, "#st-scrivi button[type=submit]");
  await attendi(async () => (await h.page.locator(".sa-card").count()) === 2, "schede dopo la voce (pc)");
  await foto(h, "auto_jarvis_cerca_pc");
});
sc("jarvis-apre-scheda", {vp: "tel"}, async h => {
  h.srv.chiedi = {risposta: "È un buon affare: margine 1.900 €, si vende in 12 giorni.", auto: [], germania: [], link: [], azione: null, passi: ["dettaglio_auto"], aggiorna: ["auto"], schermo: {auto_aperta: 102}};
  await h.page.evaluate(() => document.getElementById("st-jarvis").classList.add("aperto"));
  await h.page.fill("#st-testo", "dimmi tutto della prima");
  await tocca(h, "#st-scrivi button[type=submit]");
  await attendi(async () => /Storico del prezzo/.test(await pannello(h)), "la scheda non si è aperta");
});
sc("dettaglio-come-skovo", {vp: "tel", tab: "auto"}, async h => {
  await attendi(async () => (await h.page.locator(".sa-card").count()) > 0, "elenco");
  await tocca(h, '[data-sa-apri="102"]');
  await attendi(async () => /Storico del prezzo/.test(await pannello(h)), "scheda");
  const t = await pannello(h);
  for (const x of ["Prezzo e guadagno", "Quanto si vende", "In media in 12 giorni", "Disponibilità a trattare", "Si può trattare bene", "Offerta d'apertura", "Prezzo di mercato", "Controlli e avvisi", "Numero nell'annuncio"])
    vero(t.includes(x), "manca nella scheda: " + x);
  vero(await h.page.locator(".sa-gal img").count() === 4, "foto della galleria");
  await foto(h, "auto_scheda_tel");
  await h.page.evaluate(() => window.scrollTo(0, 900));
  await foto(h, "auto_scheda_tel_sotto");
  await tocca(h, "[data-sa-indietro]");
  await attendi(async () => (await h.page.locator(".sa-card").count()) === 5, "indietro");
});
sc("dettaglio-pc", {vp: "pc", tab: "auto"}, async h => {
  await attendi(async () => (await h.page.locator(".sa-card").count()) > 0, "elenco");
  await tocca(h, '[data-sa-apri="105"]');
  await attendi(async () => /Verificare prima di pagare/.test(await pannello(h)) && /Chilometraggio da verificare/.test(await pannello(h)), "antifrode nella scheda");
  await foto(h, "auto_scheda_pc");
});
sc("contatta-prepara-link", {vp: "tel", tab: "auto"}, async h => {
  await attendi(async () => (await h.page.locator(".sa-card").count()) > 0, "elenco");
  /* 13/12: «Contatta» dà il compito a Jarvis e mostra il numero in chat (niente finestra, niente annuncio) */
  await tocca(h, '[data-sa-contatta="102"]');
  await attendi(async () => reqs(h, /^\/api\/studio\/chiedi$/, "POST").length >= 1, "compito a Jarvis");
  vero(reqs(h, /\/api\/affari\/102\/contatto$/, "POST").length === 1, "contatto 102 non registrato");
  vero(/Numero del venditore|non mostra il numero|non c'è il numero/.test(await h.page.locator("#st-chat").innerText()), "numero o canale non detto in chat");
  vero(!(await h.page.evaluate(() => document.getElementById("st-dlg").open)), "non deve aprire la finestra");
  /* Jarvis occupato o annuncio da verificare: resta la finestra con i link pronti */
  await h.page.evaluate(() => { window.Studio.S.occupato = true; });
  await tocca(h, '[data-sa-contatta="101"]');
  await h.page.evaluate(() => { window.Studio.S.occupato = false; });
  await attendi(async () => h.page.evaluate(() => document.getElementById("st-dlg").open), "finestra contatto");
  vero(reqs(h, /\/api\/affari\/101\/contatto$/, "POST").length === 1, "contatto non registrato come sul sito");
  const hrefs = await h.page.$$eval("#st-dlg a", a => a.map(x => x.getAttribute("href")));
  vero(hrefs.some(x => x === "tel:3337654321"), "tasto chiama: " + hrefs);
  vero(hrefs.some(x => /^https:\/\/wa\.me\/393337654321\?text=Buongiorno/.test(x)), "WhatsApp pronto: " + hrefs);
  vero(hrefs.some(x => /subito\.it/.test(x)), "annuncio originale");
  await foto(h, "auto_contatta_tel");
  await h.page.evaluate(() => document.getElementById("st-dlg").close());
  await h.page.evaluate(() => { window.Studio.S.occupato = true; });
  await tocca(h, '[data-sa-contatta="106"]');                      /* senza numero: solo annuncio (chat Subito) */
  await h.page.evaluate(() => { window.Studio.S.occupato = false; });
  const h2 = await h.page.$$eval("#st-dlg a", a => a.map(x => x.getAttribute("href")));
  vero(!h2.some(x => /^tel:|wa\.me/.test(x)) && h2.some(x => /subito/.test(x)), "senza numero: " + h2);
});
sc("avvisami-scheda-e-filtri", {vp: "tel", tab: "auto"}, async h => {
  await attendi(async () => (await h.page.locator(".sa-card").count()) > 0, "elenco");
  await tocca(h, '[data-sa-avvisa="102"]');
  const r = reqs(h, /^\/api\/ricerche$/, "POST").pop();
  vero(r && r.corpo.filtri.marche[0] === "Volkswagen" && r.corpo.filtri.modello === "Golf" && r.corpo.filtri.annoMin === 2018, "ricerca salvata: " + JSON.stringify(r && r.corpo));
  await attendi(async () => /ti avviso quando esce/i.test(await h.page.locator("#st-toast").innerText()), "conferma");
  await tocca(h, "[data-sa-avvisa-filtri]");
  vero(reqs(h, /^\/api\/ricerche$/, "POST").length === 2, "avvisami dei filtri");
});
sc("comprata-con-conferma", {vp: "tel", tab: "auto"}, async h => {
  await attendi(async () => (await h.page.locator(".sa-card").count()) > 0, "elenco");
  await tocca(h, '[data-sa-comprata="101"]');
  vero(reqs(h, /da_sito/).length === 0, "comprata senza conferma");
  await h.page.fill("#sa-compra input[name=comprata_a]", "12300");
  await tocca(h, "#sa-compra button[type=submit]");
  const r = reqs(h, /\/api\/gestionale\/da_sito\/101$/, "POST").pop();
  vero(r && r.corpo.comprata_a === 12300, "comprata: " + JSON.stringify(r));
  await attendi(async () => (await h.page.locator('#sa-compra-out a[href="/gestionale#auto=77"]').count()) === 1, "link al gestionale");
});
sc("appuntamento-dalla-scheda", {vp: "pc", tab: "auto"}, async h => {
  await attendi(async () => (await h.page.locator(".sa-card").count()) > 0, "elenco");
  await tocca(h, '[data-sa-apri="101"]');
  await attendi(async () => (await h.page.locator("[data-sa-app]").count()) > 0, "scheda");
  await tocca(h, "[data-sa-app]");
  await tocca(h, "#sa-app button[type=submit]");
  const r = reqs(h, /\/api\/affari\/101\/appuntamento$/, "POST").pop();
  vero(r && r.corpo.proposte[0].ora === "10:00" && /^\d{4}-\d\d-\d\d$/.test(r.corpo.proposte[0].giorno), "appuntamento: " + JSON.stringify(r && r.corpo));
  await attendi(async () => /richiesta mandata/.test(await h.page.locator("#sa-app-out").innerText()), "conferma appuntamento");
});
sc("filtri-e-ordine", {vp: "tel", tab: "auto"}, async h => {
  await attendi(async () => (await h.page.locator(".sa-card").count()) > 0, "elenco");
  await h.page.fill("#sa-filtri input[name=testo]", "golf");
  await h.page.press("#sa-filtri input[name=testo]", "Enter");
  await attendi(async () => (await h.page.locator(".sa-card").count()) === 2, "filtro golf");
  vero(/marca=golf/.test(reqs(h, /^\/api\/studio\/auto$/).pop().q), "casella unica");
  await h.page.selectOption("#sa-filtri select[name=ordina]", "voto");
  await attendi(async () => /ordina=voto/.test(reqs(h, /^\/api\/studio\/auto$/).pop().q), "ordine per voto");
  /* 13/12: tutti i filtri di Skovo nella riga (marca, modello, prezzo da/a, km da/a, anno, alimentazione, cambio, distanza, zona, stato) */
  for (const n of ["marca", "modello", "prezzo_min", "prezzo_max", "km_min", "km_max", "anno_min", "anno_max", "carburante", "cambio", "raggio", "zona", "stato"])
    vero(await h.page.locator(`#sa-filtri select[name=${n}]`).count() === 1, "manca il filtro " + n);
  await h.page.selectOption("#sa-filtri select[name=anno_min]", "2015");
  await attendi(async () => /anno_min=2015/.test(reqs(h, /^\/api\/studio\/auto$/).pop().q), "anno dal");
  await h.page.selectOption("#sa-filtri select[name=zona]", "roma");
  await attendi(async () => /zona=roma/.test(reqs(h, /^\/api\/studio\/auto$/).pop().q) && /anno_min=2015/.test(reqs(h, /^\/api\/studio\/auto$/).pop().q), "zona roma con anno");
  await h.page.selectOption("#sa-filtri select[name=stato]", "danni");
  await attendi(async () => /stato=danni/.test(reqs(h, /^\/api\/studio\/auto$/).pop().q), "stato con danni");
  await h.page.screenshot({path: (process.env.SA_FOTO || "/tmp") + "/occasioni_filtri_tel.png"});
  await tocca(h, '[data-sa-rapido="nuove_ore"]');
  await attendi(async () => /nuove_ore=24/.test(reqs(h, /^\/api\/studio\/auto$/).pop().q), "chip nuove di oggi");
  await tocca(h, "[data-sa-azzera]");
  await attendi(async () => (await h.page.locator(".sa-card").count()) === 5, "togli filtri");
});
sc("tempo-reale", {vp: "tel", tab: "auto"}, async h => {
  await attendi(async () => (await h.page.locator(".sa-card").count()) === 5, "elenco");
  /* il deal finder trova un'auto nuova, cambia un prezzo, una sparisce; e c'è una ricerca salvata che corrisponde */
  const nuova = auto(108, "Audi", "A3", "Sportback 1.6 TDI", 13200, 2400, {voto: 8, giorni_vendita: 14, nuova: true});
  h.srv.auto = [nuova].concat(h.srv.auto.filter(x => x.id !== 104).map(x => x.id === 101 ? Object.assign({}, x, {prezzo: 12400}) : x));
  h.srv.novita = {da_dire: [{auto_id: 108, titolo: "È uscita: Audi A3 Sportback a 13.200 €, guadagno +2.400 €", testo: "Corrisponde alla tua ricerca «Audi A3»"}], silenzio: false};
  const prima = reqs(h, /^\/api\/studio\/auto$/).length;
  await h.page.evaluate(() => window.StudioAuto.giro());
  await attendi(async () => (await h.page.locator('[data-sa-card="108"].sa-nuova').count()) === 1, "auto nuova non comparsa da sola");
  vero(reqs(h, /^\/api\/studio\/auto$/).length === prima + 1, "un solo giro");
  const t = await pannello(h);
  vero(/Prezzo cambiato: era 12\.900 €/.test(t), "prezzo cambiato");
  vero(await h.page.locator('[data-sa-card="104"].sa-via').count() === 1 && /Non più disponibile/.test(t), "venduta/sparita");
  vero(/È uscita: Audi A3/.test(await h.page.locator("#st-chat").innerText()), "avviso in chat");
  await attendi(async () => (await h.page.evaluate(() => window.__sa.detto.join(" "))).includes("Audi A3"), "Jarvis non l'ha detto");
  await foto(h, "auto_tempo_reale_tel");
});
sc("tempo-reale-di-notte-zitto", {vp: "tel", tab: "auto"}, async h => {
  await attendi(async () => (await h.page.locator(".sa-card").count()) === 5, "elenco");
  h.srv.novita = {da_dire: [{auto_id: 101, titolo: "È uscita: Golf", testo: ""}], silenzio: true};
  await h.page.evaluate(() => window.StudioAuto.giro());
  await h.page.waitForTimeout(400);
  vero(!(await h.page.evaluate(() => window.__sa.detto.join(" "))).includes("Golf"), "ha parlato di notte");
});
sc("pagina-nascosta-niente-giro", {vp: "tel", tab: "auto"}, async h => {
  await attendi(async () => (await h.page.locator(".sa-card").count()) === 5, "elenco");
  await h.page.evaluate(() => Object.defineProperty(document, "visibilityState", {value: "hidden", configurable: true}));
  const n = h.srv.req.length;
  await h.page.evaluate(() => window.StudioAuto.giro());
  vero(h.srv.req.length === n, "con la pagina nascosta non deve chiedere niente");
});
sc("xss-nei-dati", {vp: "pc", tab: "auto", modo: "xss"}, async h => {
  await attendi(async () => (await h.page.locator(".sa-card").count()) > 0, "elenco");
  await tocca(h, '[data-sa-apri="102"]');
  await attendi(async () => /Storico del prezzo/.test(await pannello(h)), "scheda");
});
sc("senza-accesso-auto", {vp: "tel", tab: "auto", over: {"/api/studio/auto": {status: 400, json: {errore: "per le auto del deal finder serve l'accesso alle auto di Skovo: chiedilo all'assistenza"}}}}, async h => {
  await attendi(async () => /accesso alle auto di Skovo/.test(await pannello(h)), "messaggio chiaro");
  vero((await h.page.locator("[data-sa-ricarica]").count()) === 1, "tasto riprova");
});
sc("vuoto", {vp: "tel", tab: "auto", over: {"/api/studio/auto": {json: {totale: 0, auto: [], filtri: {}, nome: "Tutte le auto"}}}}, async h => {
  await attendi(async () => /Nessuna auto con questi filtri/.test(await pannello(h)), "vuoto");
});
if (FOTO) for (const vp of ["tel", "pc"]) sc(`skovo-originale-${vp}`, {vp, url: "/skovo"}, async h => {
  await h.page.waitForTimeout(1500);
  await h.page.evaluate(() => { const s = document.querySelector(".sheet-wrap [data-act=close]"); if (s) s.click(); });
  await attendi(async () => (await h.page.locator(".card.k5").count()) > 0, "pagina Skovo: nessuna card", 8000);
  await h.page.evaluate(() => window.scrollTo(0, document.querySelector(".card.k5").getBoundingClientRect().top + scrollY - 80));
  await foto(h, `auto_skovo_originale_${vp}`);
});

/* ---------------------------------------------------------------- avvio */
(async () => {
  if (process.argv.includes("--elenco")) { console.log(JSON.stringify(SC.map(s => s.nome))); return; }
  if (FOTO) fs.mkdirSync(FOTO, {recursive: true});
  const browser = await chromium.launch();
  const out = [];
  for (const s of SC) {
    let h, errori = [];
    try { h = await apri(browser, s.opt); await s.fn(h); if (!/^skovo-/.test(s.nome)) errori = await controlli(h); else errori = h.errori.slice(0, 2); }
    catch (e) { errori.push(String(e.message || e).slice(0, 400)); if (h) errori.push(...h.errori.slice(0, 2)); }
    if (h) await h.ctx.close().catch(() => {});
    out.push({nome: s.nome, ok: !errori.length, errori});
    process.stderr.write(`${errori.length ? "KO" : "ok"} ${s.nome}${errori.length ? ": " + errori.join(" ; ") : ""}\n`);
  }
  await browser.close();
  const json = JSON.stringify({scenari: out}, null, 1);
  if (OUT === "-") console.log(json); else fs.writeFileSync(OUT, json);
})();
