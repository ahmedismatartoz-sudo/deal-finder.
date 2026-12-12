/* Skovo Studio "Portali": la sezione nel browser (Playwright + Chromium) con API finte.
   Uso: node tests/studio_portali_sim.js <esito.json> [cartella_screenshot]
   Ogni scenario: pagina nuova (telefono 390x844 o computer 1366x800), tocchi, e sempre: nessun errore JavaScript,
   nessuno scorrimento orizzontale, nessun HTML iniettato (XSS), nessun link javascript:. */
"use strict";
const fs = require("fs");
const path = require("path");
const {chromium} = require("playwright");

const RADICE = path.resolve(__dirname, "..");
const STATICO = path.join(RADICE, "dealfinder/web/static/scovo");
const OUT = process.argv[2] || "-";
const FOTO = process.argv[3] || "";
const BASE = "http://studio.test";
const VP = {tel: {viewport: {width: 390, height: 844}, isMobile: true, hasTouch: true, deviceScaleFactor: 2},
            pc: {viewport: {width: 1366, height: 800}}};
const XSS = '<img src=x onerror="window.__xss=1"><script>window.__xss=1</script>';

const PASSI_EST = ["Sul computer apri Chrome con l'estensione Skovo (non ce l'hai? tocca «Scarica l'estensione»).",
  "Apri {n} ed entra nel tuo account come fai sempre: la password la metti solo tu, sul sito di {n}.",
  "Fatto: me ne accorgo da solo. Quando mi dici «metti la Golf su {n}» preparo l'annuncio e tu premi Pubblica."];
function dati(modo) {
  const s = v => modo === "xss" ? v + " " + XSS : v;
  const est = (id, nome, extra) => ({id, nome: s(nome), modo: "estensione", collegato: false, testo: "da collegare",
    passi: PASSI_EST.map(x => x.replace(/\{n\}/g, nome)), pubblicate: 0, in_coda: 0, in_uscita: 0, ...extra});
  return {
    estensione: {stato: "spenta", accesa: false, min: 125, testo: s("Spenta da 2 ore: accendi il computer con Chrome"), scarica: "/gestionale/estensione.zip"},
    chiave: "1.1999999999." + "a".repeat(32),
    portali: [
      {id: "sito", nome: "mini-sito", modo: "automatico", collegato: true, pubblicate: 14, testo: "ogni auto in vendita c'è già",
       passi: ["È già acceso: ogni auto in vendita ci va da sola."]},
      {id: "google", nome: "Google", modo: "feed", collegato: true, pubblicate: 11, testo: "11 auto su 14",
       passi: ["Apri Google Merchant Center e scegli «Annunci di veicoli».", "Aggiungi un feed «da link» e incolla il link «Google» qui sotto.", "Nella scheda Salone metti il codice negozio del tuo Profilo Google."]},
      {id: "meta", nome: "Facebook e Instagram (pubblicità)", modo: "feed", collegato: false, pubblicate: 0, testo: "0 auto su 14",
       passi: ["Apri Meta Commerce Manager e crea un catalogo «Veicoli».", "Aggiungi un feed programmato.", "Fatto."]},
      est("subito", "Subito", {collegato: true, testo: s("sei entrato (visto 2 ore fa)"), pubblicate: 9, in_coda: 2}),
      est("autoscout24", "AutoScout24", {collegato: true, testo: "non sei entrato: apri AutoScout24 in Chrome", pubblicate: 12, in_coda: 1,
        avviso: "1 auto in attesa da più di 3 giorni: accendi il computer con Chrome e l'estensione",
        ufficiale: ["AutoScout24 apre l'inserimento automatico solo ai suoi fornitori dati: chiedi al tuo commerciale.", "Se dice sì, dagli il link «Feed dello stock» qui sotto.", "Intanto pubblichiamo con l'estensione: funziona già."]}),
      est("facebook", "Facebook Marketplace"),
      est("automobile", "Automobile.it"),
      est("autosupermarket", "Autosupermarket"),
      est("mobilede", "mobile.de", {ufficiale: ["Scrivi a mobile.de e chiedi la «Seller-API».", "Ti mandano utente e password SOLO per l'API.", "Incollali qui."]}),
    ],
    link: {google: "https://skovo.app/feed/google/wrc-auto.xml", meta: "https://skovo.app/feed/meta/wrc-auto.xml", sito: "https://skovo.app/salone/wrc-auto",
           stock_xml: modo === "senza_feed" ? null : "https://skovo.app/api/studio/portali/feed/abcdefghijklmnopqrstuvwx.xml",
           stock_csv: modo === "senza_feed" ? null : "https://skovo.app/api/studio/portali/feed/abcdefghijklmnopqrstuvwx.csv"},
    auto: [
      {id: 61, titolo: s("Volkswagen Golf 2019"), prezzo: 14900, dove: [
        {portale: "sito", nome: "mini-sito", stato: "pubblicato", testo: "pubblicata (da sola)"},
        {portale: "google", nome: "Google", stato: "fuori", testo: "fuori: manca telaio (VIN)"},
        {portale: "subito", nome: "Subito", stato: "pubblicato", testo: "pubblicata", url: modo === "xss" ? "javascript:window.__xss=1" : "https://www.subito.it/auto/golf-61.htm"},
        {portale: "autoscout24", nome: "AutoScout24", stato: "richiesto", testo: "in coda per l'estensione"}]},
      {id: 62, titolo: "Fiat Panda 1.2 Easy 2018 con un titolo davvero molto lungo per vedere come va a capo sul telefono", prezzo: 7900, dove: [
        {portale: "sito", nome: "mini-sito", stato: "pubblicato", testo: "pubblicata (da sola)"},
        {portale: "autoscout24", nome: "AutoScout24", stato: "da_togliere", testo: "ancora lì: toglila a mano", url: "https://www.autoscout24.it/annunci/panda", apri: "https://www.autoscout24.it/annunci/panda"}]},
    ],
  };
}

function server(modo) {
  const st = {req: []};
  st.rispondi = (metodo, p, corpo) => {
    if (p === "/api/studio/info") return {json: {salone: "WRC Auto", voce: false, ai: true, impostazioni: {operatori: []}}};
    if (p === "/api/studio/avvisi") return {json: {avvisi: [], azione: null}};
    if (p === "/api/studio/briefing") return {json: {risposta: "Buongiorno."}};
    if (p === "/api/studio/riepilogo") return {json: {data: "12/12/2026", appuntamenti_oggi: [], avvisi: []}};
    if (p === "/api/studio/agenda") return {json: {appuntamenti: []}};
    if (p === "/api/studio/portali") return {json: dati(modo)};
    if (p === "/api/studio/portali/usa" || p === "/api/studio/portali/scollega") return {json: {ok: true}};
    if (p === "/api/studio/portali/feed") return {json: {ok: true, stock_xml: "https://skovo.app/x.xml"}};
    if (p === "/api/studio/portali/chiave") return corpo.password === "giusta"
      ? {json: {ok: true, frase: "Collegato: da adesso su mobile.de pubblico e tolgo da solo."}}
      : {status: 400, json: {errore: "mobile.de non accetta la chiave: controlla utente e password dell'API", ok: false}};
    return {status: 404, json: {error: "Non trovato"}};
  };
  return st;
}

async function apri(browser, opt) {
  const ctx = await browser.newContext({...VP[opt.vp || "tel"], colorScheme: opt.tema || "light", locale: "it-IT"});
  const srv = server(opt.modo || "normale");
  const errori = [];
  await ctx.addInitScript(([conEst]) => {
    try { localStorage.setItem("scovo.token", JSON.stringify("tok-prova")); } catch (e) {} try { localStorage.setItem("scovo.studio.ascolto", JSON.stringify("tocco")); localStorage.setItem("scovo.studio.giornata", JSON.stringify((d => d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"))(new Date()))); } catch (e) {}  /* unione 12/12: niente «Tocca ovunque» né giornata (jarvis-presente) */
    window.__ciao = [];
    if (conEst) {     // come ponte.js: alla "ciao" della pagina risponde "pronta" con versione e accessi
      window.addEventListener("message", e => {
        if (e.data && e.data.skovo === "skovo-gestionale" && e.data.tipo === "ciao") {
          window.__ciao.push(e.data.chiave || null);
          window.postMessage({skovo: "skovo-estensione", tipo: "pronta", versione: "1.1.0",
                              accessi: {subito: {loggato: true}, autoscout24: {loggato: false}, ebay: {loggato: true}}}, location.origin);
        }
      });
    }
  }, [!!opt.estensione]);
  await ctx.route("**/*", async route => {
    const req = route.request();
    const u = new URL(req.url());
    if (u.host !== "studio.test") return route.fulfill({status: 204, body: ""});
    if (u.pathname === "/studio") {
      const html = fs.readFileSync(path.join(STATICO, "studio.html"), "utf8").replace(/__V__/g, "p")
        .replace("</head>", '<script src="/static/scovo/studio_portali.js?v=p" defer></script></head>');
      return route.fulfill({status: 200, contentType: "text/html; charset=utf-8", body: html});
    }
    if (u.pathname.startsWith("/static/scovo/")) {
      const f = path.join(STATICO, path.basename(u.pathname));
      if (!fs.existsSync(f)) return route.fulfill({status: 404, body: ""});
      const tipo = {".js": "application/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png"}[path.extname(f)] || "application/octet-stream";
      return route.fulfill({status: 200, contentType: tipo, body: fs.readFileSync(f)});
    }
    if (u.pathname.startsWith("/api/studio/")) {
      let corpo = {};
      try { corpo = JSON.parse(req.postData() || "{}"); } catch (e) {}
      srv.req.push({metodo: req.method(), path: u.pathname, corpo});
      const r = srv.rispondi(req.method(), u.pathname, corpo);
      return route.fulfill({status: r.status || 200, contentType: "application/json", body: JSON.stringify(r.json)});
    }
    return route.fulfill({status: 404, body: ""});
  });
  const page = await ctx.newPage();
  page.on("pageerror", e => errori.push("pageerror: " + (e.message || e)));
  page.on("dialog", d => d.dismiss().catch(() => {}));
  await page.goto(BASE + "/studio", {waitUntil: "domcontentloaded"});
  const t = page.locator('#st-tabs [data-tab="portali"]');
  await t.waitFor({state: "attached", timeout: 15000});
  const tocca = async l => { if ((opt.vp || "tel") === "tel") await l.tap(); else await l.click(); };
  /* unione 12/12: sul telefono Portali sta sotto «Altro» (le sezioni sono più di 20) */
  if (await t.isVisible()) await tocca(t);
  else { await tocca(page.locator("#st-tabs [data-altro]")); await tocca(page.locator('#st-altro [data-tab="portali"]')); }
  await page.waitForSelector(".stp-griglia", {timeout: 15000});
  await page.waitForTimeout(250);
  return {page, ctx, srv, errori, phone: (opt.vp || "tel") === "tel"};
}

async function tocca(h, sel) {
  const loc = h.page.locator(sel).first();
  await loc.scrollIntoViewIfNeeded();
  if (h.phone) await loc.tap(); else await loc.click();
  await h.page.waitForTimeout(200);
}
const vero = (c, msg) => { if (!c) throw new Error(msg); };

async function controlli(h) {
  const c = await h.page.evaluate(() => ({
    largo: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    xss: !!window.__xss, iniettati: document.querySelectorAll('img[src="x"], [onerror]').length,
    js: [...document.querySelectorAll("a[href]")].filter(a => /^\s*javascript:/i.test(a.getAttribute("href"))).length}));
  vero(!h.errori.length, "errori JS: " + h.errori.join(" / "));
  vero(c.largo <= 1, "scorrimento orizzontale: " + c.largo);
  vero(!c.xss && !c.iniettati, "HTML iniettato");
  vero(!c.js, "link javascript:");
}
async function foto(h, nome, pagina = true) {
  if (!FOTO) return;
  fs.mkdirSync(FOTO, {recursive: true});
  await h.page.screenshot({path: path.join(FOTO, `portali_${nome}.png`), fullPage: pagina});
}

const SCENARI = [];
const sc = (nome, opt, fn) => SCENARI.push({nome, opt, fn});

sc("telefono-elenco", {vp: "tel"}, async h => {
  vero(await h.page.locator(".stp-tess").count() === 9, "9 tessere");
  vero(await h.page.locator('#st-tabs [data-tab="portali"][aria-current="true"]').count() === 1, "scheda Portali attiva");
  const t = await h.page.locator(".st-card h2").allTextContents();
  vero(t.some(x => /Portali · 4 di 9 collegati/.test(x)), "titolo con i collegati: " + t.join("|"));
  vero(/Spenta da 2 ore/.test(await h.page.locator(".stp-est").innerText()), "estensione spenta");
  vero(/dal telefono è normale/.test(await h.page.locator("#stp-qui").innerText()), "senza estensione qui");
  await foto(h, "telefono");
  const alt = await h.page.locator('[data-stp-collega="subito"]').boundingBox();
  vero(alt && alt.height >= 44, "tasto Collega grande per le dita: " + JSON.stringify(alt));
});
sc("computer-elenco-scuro", {vp: "pc", tema: "dark"}, async h => {
  const box = await h.page.locator(".stp-tess").first().boundingBox();
  vero(box && box.width >= 220, "tessere larghe");
  await foto(h, "computer_scuro");
});
sc("computer-con-estensione", {vp: "pc", estensione: true}, async h => {
  await h.page.waitForFunction(() => /estensione è attiva/.test(document.getElementById("stp-qui").innerText), null, {timeout: 5000});
  const q = await h.page.locator("#stp-qui").innerText();
  vero(/Subito: sei entrato/.test(q) && /AutoScout24: non sei entrato/.test(q) && !/ebay/i.test(q), "accessi: " + q);
  const ciao = await h.page.evaluate(() => window.__ciao);
  vero(ciao.length >= 1 && ciao[0] === "1.1999999999." + "a".repeat(32), "chiave data all'estensione: " + JSON.stringify(ciao));
  await foto(h, "computer");
});
sc("collega-subito", {vp: "tel"}, async h => {
  await tocca(h, '[data-stp-collega="facebook"]');
  const dlg = h.page.locator("#st-dlg");
  vero(await dlg.isVisible(), "finestra aperta");
  vero(await dlg.locator(".stp-passi li").count() === 3, "3 passi");
  vero(await dlg.locator('a[href="https://www.facebook.com/marketplace/"]').count() === 1, "apri il portale");
  await foto(h, "collega", false);
  await tocca(h, '[data-stp-usa="facebook"]');
  vero(h.srv.req.some(r => r.path === "/api/studio/portali/usa" && r.corpo.portale === "facebook"), "usa mandato");
});
sc("collega-mobilede-chiave", {vp: "tel"}, async h => {
  await tocca(h, '[data-stp-collega="mobilede"]');
  const f = h.page.locator("#stp-chiave");
  vero(await f.locator('input[type="password"]').count() === 1, "password dell'API nascosta");
  await f.locator('[name="cliente"]').fill("123456");
  await f.locator('[name="utente"]').fill("wrc-api");
  await f.locator('[name="password"]').fill("sbagliata");
  await tocca(h, '#stp-chiave button[type="submit"]');
  await h.page.waitForFunction(() => /non accetta la chiave/.test(document.getElementById("stp-chiave-out").innerText), null, {timeout: 5000});
  await f.locator('[name="password"]').fill("giusta");
  await tocca(h, '#stp-chiave button[type="submit"]');
  await h.page.waitForTimeout(300);
  vero(!(await h.page.locator("#st-dlg").isVisible()), "finestra chiusa dopo il collegamento");
  const ch = h.srv.req.filter(r => r.path === "/api/studio/portali/chiave");
  vero(ch.length === 2 && ch[1].corpo.cliente === "123456" && ch[1].corpo.portale === "mobilede", "chiave mandata");
});
sc("autoscout-ufficiale-e-feed", {vp: "pc"}, async h => {
  await tocca(h, '[data-stp-collega="autoscout24"]');
  const t = await h.page.locator("#st-dlg").innerText();
  vero(/fornitori dati/.test(t) && /Collegamento ufficiale/.test(t), "spiega l'accesso ufficiale");
  vero(await h.page.locator('#st-dlg [data-stp-copia*="/api/studio/portali/feed/"]').count() === 1, "link del feed da copiare");
});
sc("crea-feed", {vp: "tel", modo: "senza_feed"}, async h => {
  await tocca(h, "[data-stp-feed]");
  vero(h.srv.req.some(r => r.path === "/api/studio/portali/feed" && r.metodo === "POST"), "feed creato");
});
sc("xss", {vp: "tel", modo: "xss"}, async h => {
  vero(await h.page.locator(".stp-auto").count() === 2, "auto mostrate");
  await tocca(h, '[data-stp-collega="subito"]');
});

(async () => {
  const browser = await chromium.launch();
  const esito = {};
  for (const s of SCENARI) {
    let h;
    try {
      h = await apri(browser, s.opt);
      await s.fn(h);
      await controlli(h);
      esito[s.nome] = "ok";
    } catch (e) {
      esito[s.nome] = String(e && e.message || e).slice(0, 500);
    } finally {
      if (h) await h.ctx.close();
    }
  }
  await browser.close();
  const txt = JSON.stringify(esito, null, 1);
  if (OUT === "-") console.log(txt); else fs.writeFileSync(OUT, txt);
  console.log(Object.values(esito).filter(v => v === "ok").length + "/" + SCENARI.length + " ok");
})();
