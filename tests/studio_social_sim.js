/* Skovo Studio, scheda Social (studio_social.js) nel browser vero con API finte.
   Uso: node tests/studio_social_sim.js <risultati.json> [cartella_screenshot]
   Scenari: telefono 390x844 e computer 1366x800; profili, video pronti, calendario, finestra "Pubblica", controllo,
   conferma ("Sì, pubblica" -> /api/studio/azioni/<id>/conferma), anteprima nella conferma di Jarvis, testi con HTML. */
"use strict";
const fs = require("fs");
const path = require("path");
const {chromium} = require("playwright");

const STATICO = path.resolve(__dirname, "../dealfinder/web/static/scovo");
const OUT = process.argv[2] || "-";
const FOTO = process.argv[3] || "";
const BASE = "http://studio.test";
const XSS = '<img src=x onerror="window.__xss=1">';
const TIPI = {".js": "application/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png", ".html": "text/html"};

function dati(modo) {
  const s = v => modo === "xss" ? v + " " + XSS : v;
  return {
    reti: [
      {rete: "instagram", nome: "Instagram", fornitore: "meta", collegato: {nome: "@wrcauto", stato: "attivo"}, disponibile: true, approvata: true},
      {rete: "facebook", nome: "Facebook", fornitore: "meta", collegato: {nome: s("WRC Auto Sesto"), stato: "attivo"}, disponibile: true, approvata: true},
      {rete: "tiktok", nome: "TikTok", fornitore: "tiktok", collegato: null, disponibile: true, approvata: false},
      {rete: "youtube", nome: "YouTube", fornitore: "google", collegato: null, disponibile: false, approvata: false}],
    servizi: [{nome: "creatomate", etichetta: "Creatomate", fa: ["montaggio"], attivo: true, prezzo: "da 45 $/mese"},
              {nome: "submagic", etichetta: "Submagic", fa: ["sottotitoli"], attivo: false, prezzo: "da 41 $/mese"},
              {nome: "heygen", etichetta: "HeyGen", fa: ["avatar"], attivo: false, prezzo: "~2,31 $/min"}],
    video: [1, 2, 3].map(i => ({id: i, stato: "pronto", titolo: s(["Volkswagen Golf", "Fiat Panda", "Le novità della settimana"][i - 1]),
      uscite: [{id: 10 + i, formato: "9:16", durata: 24, url: `/api/studio/video/file/${10 + i}?e=1&f=x`}], anteprima: `/api/studio/video/file/${20 + i}?e=1&f=x`})),
    post: [
      {id: 5, lavoro_id: 1, titolo: s("Volkswagen Golf"), stato: "programmato", reti: ["instagram", "facebook"], quando_frase: "stasera alle 19:00", esiti: {}, statistiche: {}},
      {id: 4, lavoro_id: 2, titolo: "Fiat Panda", stato: "pubblicato", reti: ["instagram"], quando_frase: "ieri alle 12:30",
       esiti: {Instagram: {stato: "pubblicato", url: "https://www.instagram.com/reel/abc/"}}, statistiche: {instagram: {visualizzazioni: 1240, mi_piace: 85, commenti: 6}}},
      {id: 3, lavoro_id: 3, titolo: "Le novità della settimana", stato: "errore", reti: ["facebook"], quando_frase: "lunedì 7/12 alle 18:00",
       esiti: {Facebook: {stato: "errore", errore: s("Facebook non ha accettato il video")}}, statistiche: {}, didascalia: "Novità!"}],
    regole: {notte_da: 22, notte_a: 8}};
}

async function scenario(browser, nome, vp, modo, fn) {
  const ctx = await browser.newContext({viewport: vp, isMobile: vp.width < 500, hasTouch: vp.width < 500, deviceScaleFactor: vp.width < 500 ? 2 : 1, locale: "it-IT"});
  const errori = [], richieste = [];
  const D = dati(modo);
  await ctx.addInitScript(() => { localStorage.setItem("scovo.token", JSON.stringify("x")); localStorage.setItem("scovo.studio.tab", JSON.stringify("social"));
    localStorage.setItem("scovo.studio.ascolto", JSON.stringify("tocco")); localStorage.setItem("scovo.studio.giornata", JSON.stringify((d => d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"))(new Date())));  /* unione 12/12: niente «Tocca ovunque» né giornata (jarvis-presente) in questo scenario */
    localStorage.setItem("scovo.studio.briefing", JSON.stringify(new Date().toISOString().slice(0, 10))); });
  await ctx.route("**/*", async route => {
    const req = route.request(), u = new URL(req.url());
    if (u.host !== "studio.test") return route.fulfill({status: 204, body: ""});
    if (u.pathname === "/studio") {
      const html = fs.readFileSync(path.join(STATICO, "studio.html"), "utf8").replace(/__V__/g, "sim")
        .replace("</head>", '<script src="/static/scovo/studio_social.js?v=sim" defer></script></head>');
      return route.fulfill({status: 200, contentType: "text/html; charset=utf-8", body: html});
    }
    if (u.pathname.startsWith("/static/scovo/")) {
      const f = path.join(STATICO, path.basename(u.pathname));
      if (!fs.existsSync(f)) return route.fulfill({status: 404, body: ""});
      return route.fulfill({status: 200, contentType: TIPI[path.extname(f)] || "application/octet-stream", body: fs.readFileSync(f)});
    }
    if (u.pathname.startsWith("/api/studio/video/file/")) return route.fulfill({status: 404, body: ""});
    if (u.pathname.startsWith("/api/")) {
      let corpo = {}; try { corpo = JSON.parse(req.postData() || "{}"); } catch (e) {}
      richieste.push({metodo: req.method(), path: u.pathname, corpo});
      const J = x => route.fulfill({status: 200, contentType: "application/json", body: JSON.stringify(x)});
      const p = u.pathname;
      if (p === "/api/studio/info") return J({salone: "WRC Auto", voce: false, ai: true, impostazioni: {}});
      if (p === "/api/studio/social") return J(D);
      if (p === "/api/studio/social/didascalia") return J({didascalia: "🚗 Volkswagen Golf del 2019: vieni a vederla!\nVolkswagen Golf 1.6 TDI · 2019 · 85.000 km · Diesel · 14.900 €\n\nWRC Auto · 📞 348 242 5633\n👉 https://scovo.example.it/salone/wrc/auto/7\n\n#autousate #sestosangiovanni #volkswagengolf"});
      if (p === "/api/studio/social/prepara") return J({ok: true, azione: {id: 77, riassunto: `pubblico il video «Volkswagen Golf» su ${corpo.reti.map(r => r[0].toUpperCase() + r.slice(1)).join(" e ")} ${corpo.quando === "subito" ? "subito" : "domani alle 12:30"} con la didascalia: «🚗 Volkswagen Golf del 2019…»`,
        mostra: {tipo: "social", post_id: 9, video: "/api/studio/video/file/11?e=1&f=x", reti: ["Instagram"], quando: "domani alle 12:30", didascalia: corpo.didascalia, note: []}}});
      if (p === "/api/studio/azioni/77/conferma") return J({ok: true, risposta: "Fatto: lo pubblico domani alle 12:30 su Instagram e Facebook. Ti avviso quando è online."});
      if (p === "/api/studio/chiedi") return J({risposta: "Ecco l'anteprima. Pubblico il video «Volkswagen Golf» su Instagram stasera alle 19:00: confermi?",
        azione: {id: 78, riassunto: "pubblico il video «Volkswagen Golf» su Instagram stasera alle 19:00", mostra: {tipo: "social", video: "/api/studio/video/file/11?e=1&f=x",
          anteprima: "/api/studio/video/file/21?e=1&f=x", reti: ["Instagram", "Facebook"], quando: "stasera alle 19:00", didascalia: dati(modo).post[2].didascalia + "\n" + (modo === "xss" ? XSS : "#autousate"), note: ["su TikTok esce come privato"]}},
        link: [], aggiorna: []});
      if (p === "/api/studio/avvisi") return J({avvisi: []});
      return J({});
    }
    return route.fulfill({status: 404, body: ""});
  });
  const page = await ctx.newPage();
  page.on("pageerror", e => errori.push(String(e.message || e)));
  page.on("dialog", d => d.dismiss().catch(() => {}));
  let errore = "";
  try {
    await page.goto(BASE + "/studio", {waitUntil: "domcontentloaded"});
    /* 14/12: Studio entra sempre da «Oggi» (tema Argento): la sezione Social si apre come la apre il titolare
       (navigazione in alto, «Altro» -> Social), non più dalla scheda ricordata */
    await page.waitForSelector(".sx-nav", {timeout: 10000});
    const premi = async l => { if (vp.width < 500) await l.tap(); else await l.click(); };
    const dir = page.locator('.sx-nav [data-sx="social"]');
    if (await dir.isVisible().catch(() => false)) await premi(dir);
    else {
      await premi(page.locator(".sx-nav button").filter({hasText: /^Altro$/}));
      await premi(page.locator(".sx-pop button").filter({hasText: /^\s*Social\s*$/}));
    }
    await page.waitForSelector(".ss h2", {timeout: 10000});
    await fn(page, richieste);
  } catch (e) { errore = String(e).slice(0, 400); }
  const w = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth).catch(() => 0);
  if (w > 1) errore += ` scorrimento orizzontale ${w}px`;
  if (await page.evaluate(() => window.__xss).catch(() => 0)) errore += " HTML iniettato";
  if (errori.length) errore += " errori JS: " + errori.join(" | ");
  await ctx.close();
  return {nome, errore};
}

const ok = (c, m) => { if (!c) throw new Error("controllo: " + m); };
const foto = async (page, nome) => { if (FOTO) await page.screenshot({path: path.join(FOTO, nome), fullPage: false}); };

(async () => {
  const br = await chromium.launch();
  const ris = [];
  for (const [vpNome, vp] of [["tel", {width: 390, height: 844}], ["pc", {width: 1366, height: 800}]]) {
    ris.push(await scenario(br, `${vpNome} scheda`, vp, "normale", async page => {
      ok(await page.locator("[data-ss-pubblica]").count() === 3, "3 video pronti");
      ok(/Collegato/.test(await page.locator(".ss").first().textContent()), "profili collegati");
      ok(await page.locator("[data-ss-collega=tiktok]").count() === 1, "TikTok da collegare");
      ok(/Non ancora attivo/.test(await page.locator(".ss").first().textContent()), "YouTube non attivo");
      ok(/1\.240 visualizzazioni/.test(await page.locator("#ss-cal").textContent()), "numeri del post");
      ok(await page.locator("[data-ss-annulla='5']").count() === 1 && await page.locator("[data-ss-riprova='3']").count() === 1, "annulla e riprova");
      await foto(page, `video_social_${vpNome}.png`);
    }));
    ris.push(await scenario(br, `${vpNome} pubblica con conferma`, vp, "normale", async (page, req) => {
      await page.locator("[data-ss-pubblica='1']").click();
      await page.waitForSelector("#ss-form textarea");
      ok(/14\.900 €/.test(await page.inputValue("#ss-form textarea")), "didascalia con il prezzo");
      ok(await page.locator("#ss-form input[name=rete]:checked").count() === 2, "reti collegate già scelte");
      await page.locator("[data-ss-quando]").nth(2).click();
      await page.locator("#ss-form button[type=submit]").click();
      await page.waitForSelector("[data-ss-si]");
      ok(!req.some(r => /conferma/.test(r.path)), "niente conferma prima del sì");
      await foto(page, `video_pubblica_${vpNome}.png`);
      const prep = req.find(r => r.path === "/api/studio/social/prepara");
      ok(prep && prep.corpo.reti.length === 2 && prep.corpo.lavoro_id === "1" && /\d{4}-\d\d-\d\d \d\d:\d\d/.test(prep.corpo.quando), "prepara con reti e ora: " + JSON.stringify(prep && prep.corpo));
      await page.locator("[data-ss-si]").click();
      await page.waitForFunction(() => /Ti avviso quando è online/.test(document.getElementById("st-toast").textContent));
      ok(req.some(r => r.path === "/api/studio/azioni/77/conferma"), "conferma mandata");
    }));
  }
  ris.push(await scenario(br, "tel jarvis anteprima nella conferma (testi con HTML)", {width: 390, height: 844}, "xss", async page => {
    await page.evaluate(() => window.Studio.chiedi("pubblicalo su Instagram stasera alle 19"));
    await page.waitForSelector(".st-azione .ss-prima video");
    ok(/Sì, pubblica/.test(await page.locator(".st-azione").textContent()), "tasto Sì, pubblica");
    ok(/Instagram · Facebook/.test(await page.locator(".ss-prima").textContent()), "dove");
    await foto(page, "video_jarvis_conferma.png");
  }));
  /* unione ondata 3: «Ripubblica» su un post già uscito: post NUOVO dello stesso video con di_nuovo, e serve il sì */
  ris.push(await scenario(br, "tel ripubblica con conferma", {width: 390, height: 844}, "normale", async (page, req) => {
    ok(await page.locator("[data-ss-ripubblica]").count() === 1 && await page.locator("[data-ss-ripubblica='4']").count() === 1,
       "Ripubblica solo sul post pubblicato");
    await page.locator("[data-ss-ripubblica='4']").click();
    await page.waitForSelector("#ss-form textarea");
    ok(await page.locator("#ss-di-nuovo").count() === 1, "la finestra dice che è già uscito");
    ok(await page.locator("#ss-form input[name=rete]:checked").count() === 1, "le reti del post");
    await page.locator("#ss-form button[type=submit]").click();
    await page.waitForSelector("[data-ss-si]");
    const prep = req.find(r => r.path === "/api/studio/social/prepara");
    ok(prep && prep.corpo.di_nuovo === true && prep.corpo.post_id === null && prep.corpo.lavoro_id === "2", "prepara con di_nuovo: " + JSON.stringify(prep && prep.corpo));
    ok(/Sì, ripubblica/.test(await page.locator("[data-ss-si]").textContent()), "tasto Sì, ripubblica");
    ok(!req.some(r => /conferma/.test(r.path)), "niente conferma prima del sì");
    await page.locator("[data-ss-si]").click();
    await page.waitForFunction(() => /Ti avviso quando è online/.test(document.getElementById("st-toast").textContent));
    ok(req.some(r => r.path === "/api/studio/azioni/77/conferma"), "conferma mandata");
  }));
  ris.push(await scenario(br, "tel finestra pubblica (testi con HTML)", {width: 390, height: 844}, "xss", async page => {
    await page.locator("[data-ss-riprova='3']").click();
    await page.waitForSelector("#ss-form textarea");      /* prima: data-lavoro apriva la scheda dell'officina */
    ok(await page.inputValue("#ss-form textarea") === "Novità!", "didascalia del post da riprovare");
  }));
  await br.close();
  const out = JSON.stringify(ris, null, 1);
  if (OUT === "-") console.log(out); else fs.writeFileSync(OUT, out);
})();
