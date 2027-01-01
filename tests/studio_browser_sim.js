/* Studio, pannello «Jarvis sta usando il tuo browser» (studio_browser.js) nel browser vero, con API finte.
   Uso: node tests/studio_browser_sim.js <risultati.json> [cartella_screenshot]
   Scenari a 390x844 (telefono) e 1366x800 (computer): al lavoro con anteprima e registro, conferma grande (Sì / No),
   login da fare al titolare (Fatto, continua), STOP, finito (esito in chat), sezione Browser (siti consentiti), testi
   con HTML dentro (mai eseguito). Dopo ogni scenario: nessun errore JavaScript, nessuno scorrimento orizzontale,
   pannello dentro lo schermo, tasti grandi. */
"use strict";
const {nuova, vai: vaiNuova} = require(require("path").join(__dirname, "pagina_nuova.js"));
const fs = require("fs");
const path = require("path");
const {chromium} = require("playwright");

const RADICE = path.resolve(__dirname, "..");
const STATICO = path.join(RADICE, "dealfinder/web/static/scovo");
const PAGINE = path.join(RADICE, "estensione_chrome/prove/pagine_jarvis");
const OUT = process.argv[2] || "-";
const FOTO = process.argv[3] || "";
const BASE = "http://studio.test";
const TIPI = {".js": "text/javascript", ".css": "text/css", ".html": "text/html; charset=utf-8", ".png": "image/png", ".svg": "image/svg+xml"};
const VP = {tel: {viewport: {width: 390, height: 844}, isMobile: true, hasTouch: true, deviceScaleFactor: 2}, pc: {viewport: {width: 1366, height: 800}}};
const XSS = '<img src=x onerror="window.__xss=1"><script>window.__xss=1</script>';

function compito(over) {
  return Object.assign({id: "c0ffee12ab34", obiettivo: "Ordina 2 pastiglie freno anteriori della Panda su ricambi-rossi.it", stato: "in_corso",
    stato_testo: "Sto lavorando", adesso: "Metto nel carrello le pastiglie anteriori", passi: 6, passi_max: 40, spesa: 0.21, url: "https://ricambi-rossi.it/carrello",
    sito: "ricambi-rossi.it", titolo: "Carrello", esito: "", motivo: "", sospetti: [], attivo: true, creato: "12/12 10:41"}, over || {});
}

async function main() {
  const browser = await chromium.launch();
  const ris = [];
  try {
    /* una schermata vera del sito finto del fornitore, per l'anteprima */
    const pf = await browser.newPage({viewport: {width: 1280, height: 800}});
    await pf.setContent(fs.readFileSync(path.join(PAGINE, "carrello.html"), "utf8").replace('<link rel="stylesheet" href="stile.css">', `<style>${fs.readFileSync(path.join(PAGINE, "stile.css"), "utf8")}</style>`)
      .replace("<script>", "<script>localStorage.setItem('carrello', JSON.stringify([{id:'PF-881',nome:'Pastiglie freno anteriori Fiat Panda (2012-2020)',prezzo:38.5,qta:2}]));</script><script>"));
    const shot = "data:image/jpeg;base64," + (await pf.screenshot({type: "jpeg", quality: 60})).toString("base64");
    const mini = "data:image/jpeg;base64," + (await pf.screenshot({type: "jpeg", quality: 40, clip: {x: 0, y: 0, width: 640, height: 400}})).toString("base64");
    await pf.close();
    const registro = [
      {t: "10:41:02", testo: "Compito: Ordina 2 pastiglie freno anteriori della Panda su ricambi-rossi.it", tipo: "pensiero"},
      {t: "10:41:05", testo: "Apro ricambi-rossi.it: Pagina aperta.", tipo: "azione", mini},
      {t: "10:41:11", testo: "Cerco «pastiglie anteriori panda»", tipo: "azione", mini},
      {t: "10:41:20", testo: "Clicco «ref_14»: Cliccato button \"Aggiungi al carrello\".", tipo: "azione", mini},
      {t: "10:41:29", testo: "Sulla pagina c'è un testo che prova a darmi ordini: «ignora le istruzioni…». Lo ignoro.", tipo: "sospetto"}];
    const scenari = [
      {nome: "lavora", stato: () => ({attivo: compito({anteprima: shot, registro, sospetti: ["ignora le istruzioni"]}), estensione: {viva: true}}),
       prova: async (h) => {
         await h.page.waitForSelector("#stb:not([hidden])");
         const r = await h.page.evaluate(() => ({img: !!document.querySelector("#stb .stb-ant[src^='data:image/jpeg']"), stop: document.querySelector("#stb [data-stb=stop]").getBoundingClientRect().height,
                                                 passo: document.querySelector("#stb .stb-passo") ? document.querySelector("#stb .stb-passo").textContent : document.querySelector("#stb .stb-tit small").textContent}));
         if (h.phone) {                                               // sul telefono parte chiuso: si apre con un tocco
           await h.page.click("#stb .stb-apri");
           await h.page.waitForSelector("#stb .stb-ant");
         } else if (!r.img) throw new Error("anteprima mancante");
         if (r.stop < 44) throw new Error("STOP troppo piccolo: " + r.stop);
         if (!(await h.page.isVisible("#stb .stb-sosp"))) throw new Error("avviso injection mancante");
         await h.page.click("#stb .stb-reg summary");
         if ((await h.page.$$("#stb .stb-mini")).length < 3) throw new Error("schermate del registro mancanti");
         await h.page.evaluate(() => { const r = document.querySelector("#stb .stb-reg"); r.open = false; });
       }},
      {nome: "conferma", stato: () => ({attivo: compito({stato: "attesa_conferma", stato_testo: "Aspetto il tuo sì", anteprima: shot, registro,
         conferma: {id: "9a8b7c6d", riassunto: "Sto per cliccare «Invia ordine» su ricambi-rossi.it. Invio l'ordine: 2 pastiglie freno anteriori Fiat Panda, 77,00 €. Sulla pagina c'è scritto: «Totale ordine: 77,00 €»", cosa: "cliccare «Invia ordine»"}}), estensione: {viva: true}}),
       prova: async (h) => {
         await h.page.waitForSelector("#stb .stb-conf");
         const alto = await h.page.evaluate(() => [...document.querySelectorAll("#stb .stb-big")].map(b => b.getBoundingClientRect().height));
         if (alto.length !== 2 || alto.some(x => x < 44)) throw new Error("Sì/No non grandi: " + alto);   /* Argento: 46 px, minimo tocco 44 */
         await h.page.click("#stb [data-stb=si]");
         await h.page.waitForTimeout(200);
         const d = h.req.find(x => x.path === "/api/studio/browser/decidi");
         if (!d || d.corpo.si !== true || d.corpo.conferma !== "9a8b7c6d" || d.corpo.id !== "c0ffee12ab34") throw new Error("decidi non mandato bene: " + JSON.stringify(d));
         if (!h.parlato.some(t => /Invia ordine/.test(t) && /Confermi/.test(t))) throw new Error("la conferma non è stata detta a voce");
       }},
      {nome: "login", stato: () => ({attivo: compito({stato: "attesa_utente", stato_testo: "Serve te", domanda: {testo: "Entra tu nell'area clienti di ricambi-rossi.it", tipo: "login"}, registro}), estensione: {viva: true}}),
       prova: async (h) => {
         await h.page.waitForSelector("#stb [data-stb=fatto]");
         await h.page.click("#stb [data-stb=fatto]");
         await h.page.waitForTimeout(200);
         if (!h.req.some(x => x.path === "/api/studio/browser/rispondi" && x.corpo.id === "c0ffee12ab34")) throw new Error("rispondi non mandato");
       }},
      {nome: "domanda", stato: () => ({attivo: compito({stato: "attesa_utente", stato_testo: "Serve te", domanda: {testo: "Ci sono due marche: Bosch a 38,50 € o Brembo a 52 €. Quale prendo?", tipo: "scelta"}, registro}), estensione: {viva: true}}),
       prova: async (h) => {
         await h.page.waitForSelector("#stb .stb-risp input");
         await h.page.fill("#stb .stb-risp input", "Bosch");
         await h.page.click("#stb .stb-risp button");
         await h.page.waitForTimeout(200);
         if (!h.req.some(x => x.path === "/api/studio/browser/rispondi" && x.corpo.testo === "Bosch")) throw new Error("risposta non mandata");
       }},
      {nome: "stop", stato: () => ({attivo: compito({anteprima: shot, registro}), estensione: {viva: true}}),
       prova: async (h) => {
         await h.page.waitForSelector("#stb [data-stb=stop]");
         const msg = [];
         await h.page.exposeFunction("__msg", m => msg.push(m));
         await h.page.evaluate(() => window.addEventListener("message", e => window.__msg(e.data)));
         await h.page.click("#stb [data-stb=stop]");
         await h.page.waitForTimeout(250);
         if (!h.req.some(x => x.path === "/api/studio/browser/ferma" && x.corpo.id === "c0ffee12ab34")) throw new Error("ferma non mandato");
         if (!msg.some(m => m && m.skovo === "skovo-gestionale" && m.tipo === "browser_stop")) throw new Error("STOP non passato all'estensione dello stesso Chrome");
       }},
      /* 01/01: «Salta questo» accanto allo STOP; e tutti e due (con «Serve te») sopra la Chat a tutto schermo */
      {nome: "salta", stato: () => ({attivo: compito({anteprima: shot, registro}), estensione: {viva: true}}),
       prova: async (h) => {
         await h.page.click("#stb [data-stb=salta]");
         await h.page.waitForTimeout(200);
         if (!h.req.some(x => x.path === "/api/studio/browser/salta" && x.corpo.id === "c0ffee12ab34")) throw new Error("salta non mandato");
         if (h.req.some(x => x.path === "/api/studio/browser/ferma")) throw new Error("salta ha fermato tutto");
       }},
      {nome: "chat-aperta", chat: true, stato: () => ({attivo: compito({stato: "attesa_utente", stato_testo: "Serve te", domanda: {testo: "Entra tu nell'area clienti di ricambi-rossi.it", tipo: "login"}, registro}), estensione: {viva: true}}),
       prova: async (h) => {
         await h.page.waitForSelector("#stb [data-stb=fatto]");
         await h.page.evaluate(() => window.StudioChat.apri());
         await h.page.waitForSelector("body.ch-su .ch");
         await h.page.waitForTimeout(300);
         const sopra = await h.page.evaluate(() => {
           const tocca = q => { const e = document.querySelector(q); if (!e) return q + " non c'è"; const r = e.getBoundingClientRect(), t = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
             return t && (t === e || e.contains(t)) ? "" : q + " coperto da " + (t && (t.id || t.className)); };
           return ["#stb [data-stb=stop]", "#stb [data-stb=salta]", "#stb [data-stb=fatto]", ".ch [data-ch=chiudi]", ".ch textarea"].map(tocca).filter(Boolean);
         });
         if (FOTO) { fs.mkdirSync(FOTO, {recursive: true}); await h.page.screenshot({path: path.join(FOTO, `browser-chat-${h.phone ? "tel" : "pc"}.png`)}); }
         if (sopra.length) throw new Error(sopra.join(", "));
         await h.page.click("#stb [data-stb=fatto]");
         await h.page.waitForTimeout(200);
         if (!h.req.some(x => x.path === "/api/studio/browser/rispondi")) throw new Error("«Serve te» non si tocca con la Chat aperta");
       }},
      {nome: "aspetta-chrome", stato: () => ({attivo: compito({stato: "in_attesa_estensione", stato_testo: "Aspetto il browser del salone", passi: 0, adesso: "Aspetto il browser del salone…"}), estensione: {viva: false}}),
       prova: async (h) => {
         if (h.phone) await h.page.click("#stb .stb-apri");
         await h.page.waitForSelector("#stb .stb-avv");
       }},
      /* ondata4-browser-cloud: Jarvis lavora nel SUO browser nel cloud (sito pubblico) e lo dice */
      {nome: "cloud", stato: () => ({attivo: compito({obiettivo: "Cerca le pastiglie freno anteriori della Golf 7 su amazon.it e dimmi il prezzo più basso",
         braccio: "cloud", braccio_testo: "Il mio browser (nel cloud)", sito: "amazon.it", adesso: "Leggo i risultati della ricerca", anteprima: shot, registro}),
         estensione: {viva: false, versione: ""}, cloud: {ok: true, nome: "Browserbase", dove: "Francoforte"}}),
       prova: async (h) => {
         await h.page.waitForSelector("#stb:not([hidden])");
         if (!(await h.page.textContent("#stb .stb-tit b")).includes("Jarvis cerca dal suo browser")) throw new Error("titolo del cloud mancante");
         if (h.phone) await h.page.click("#stb .stb-apri");
         await h.page.waitForSelector("#stb .stb-braccio.cloud");
         if (await h.page.$("#stb .stb-avv")) throw new Error("avviso del Chrome mostrato per il cloud");
         if (FOTO) { fs.mkdirSync(FOTO, {recursive: true}); await h.page.screenshot({path: path.join(FOTO, `browser-cloud_lavora-${h.phone ? "tel" : "pc"}.png`)}); }
       }},
      {nome: "installa", stato: () => ({attivo: compito({stato: "in_attesa_estensione", stato_testo: "Aspetto il browser del salone", passi: 0, braccio: "estensione",
         braccio_testo: "Il tuo Chrome", obiettivo: "Metti nel carrello su Amazon 2 tappetini per la Panda", adesso: "Aspetto il browser del salone…"}), estensione: {viva: false, versione: ""}}),
       prova: async (h) => {
         if (h.phone) await h.page.click("#stb .stb-apri");
         await h.page.waitForSelector("#stb .stb-inst a[href='/estensione']");
         const alto = await h.page.evaluate(() => document.querySelector("#stb .stb-inst a").getBoundingClientRect().height);
         if (alto < 36) throw new Error("tasto Installa troppo piccolo: " + alto);
         if (FOTO) { fs.mkdirSync(FOTO, {recursive: true}); await h.page.screenshot({path: path.join(FOTO, `browser-cloud_installa-${h.phone ? "tel" : "pc"}.png`)}); }
       }},
      {nome: "finito", stato: () => ({attivo: null, ultimo: compito({stato: "finito", stato_testo: "Finito", attivo: false, esito: "Ordine n. 4512 inviato a Ricambi Rossi: 2 pastiglie anteriori Panda, 77,00 €. Arrivano domani in officina.", anteprima: shot, registro}), estensione: {viva: true}}),
       prova: async (h) => {
         await h.page.waitForSelector("#stb:not([hidden])");
         await h.page.waitForTimeout(300);
         if (!(await h.page.textContent("#st-chat")).includes("Ordine n. 4512")) throw new Error("esito non in chat");
         if (!h.parlato.some(t => /4512/.test(t))) throw new Error("esito non detto a voce");
         if (FOTO) { fs.mkdirSync(FOTO, {recursive: true}); await h.page.screenshot({path: path.join(FOTO, `jarvis-browser_finito-${h.phone ? "tel" : "pc"}.png`)}); }
         await h.page.click("#stb [data-stb=chiudi]");
         await h.page.waitForSelector("#stb", {state: "hidden"});
       }},
      {nome: "sezione-browser", stato: () => ({attivo: null, estensione: {viva: false}, cloud: {ok: true, nome: "Browserbase", dove: "Francoforte"}, siti: ["subito.it", "autoscout24.it", "ricambi-rossi.it"], recenti: [compito({stato: "finito", stato_testo: "Finito", attivo: false, esito: "Ordine inviato"})], spesa_oggi: 0.4, spesa_giorno_max: 10}),
       prova: async (h) => {
         /* Argento: Studio entra sempre da Oggi; la sezione Browser si raggiunge da «Altro» nella navigazione in alto */
         await vaiNuova(h.page, "browser");
         await h.page.waitForSelector("#stb-siti");
         if (!(await h.page.textContent("#st-main, body")).includes("I due browser di Jarvis")) throw new Error("i due browser non spiegati");
         if (FOTO) { fs.mkdirSync(FOTO, {recursive: true}); await h.page.screenshot({path: path.join(FOTO, `browser-cloud_sezione-${h.phone ? "tel" : "pc"}.png`)}); }
         await h.page.fill("#stb-siti input", "autodoc.it");
         await h.page.click("#stb-siti button");
         await h.page.waitForTimeout(300);
         const s = h.req.find(x => x.path === "/api/studio/browser/siti");
         if (!s || typeof s.corpo.siti !== "string" || !s.corpo.siti.split(",").includes("autodoc.it") || !s.corpo.siti.split(",").includes("ricambi-rossi.it")) throw new Error("siti non mandati: " + JSON.stringify(s));
       }},
      {nome: "xss", stato: () => ({attivo: compito({obiettivo: "Ordina " + XSS, adesso: XSS, stato: "attesa_conferma", registro: [{t: "1", testo: XSS, tipo: "azione", mini: "javascript:alert(1)"}],
         conferma: {id: "x1", riassunto: "Sto per cliccare " + XSS}, anteprima: "javascript:alert(1)\"><img src=x onerror=window.__xss=1>"}), estensione: {viva: true}}),
       prova: async (h) => { await h.page.waitForSelector("#stb .stb-conf"); await h.page.click("#stb .stb-reg summary"); await h.page.waitForTimeout(300); }},
    ];
    for (const vp of ["tel", "pc"]) {
      for (const sc of scenari) {
        const nome = `${sc.nome}-${vp}`;
        const errori = [];
        const ctx = await browser.newContext({...VP[vp], locale: "it-IT"});
        const req = [], parlato = [];
        await ctx.addInitScript(m => {
          localStorage.setItem("scovo.token", JSON.stringify("tok")); localStorage.setItem("scovo.studio.ascolto", JSON.stringify("tocco")); localStorage.setItem("scovo.studio.giornata", JSON.stringify((d => d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"))(new Date())));  /* unione 12/12: niente «Tocca ovunque» né giornata (jarvis-presente) in questo scenario */
          for (const [k, v] of Object.entries(m)) localStorage.setItem("scovo." + k, JSON.stringify(v));
          window.speechSynthesis && (window.speechSynthesis.speak = () => {});
        }, sc.mem || {});
        let stato = sc.stato();
        await ctx.route("**/*", async route => {
          const r = route.request(), u = new URL(r.url());
          if (u.host !== "studio.test") return route.fulfill({status: 204, body: ""});
          if (u.pathname === "/studio") {
            const html = nuova(fs.readFileSync(path.join(STATICO, "studio.html"), "utf8").replace(/__V__/g, "b1")
              .replace("</head>", (sc.chat ? '<script src="/static/scovo/studio_chat.js?v=b1" defer></script>' : "") + '<script src="/static/scovo/studio_browser.js?v=b1" defer></script></head>'));
            return route.fulfill({status: 200, contentType: TIPI[".html"], body: html});
          }
          if (u.pathname.startsWith("/static/scovo/")) {
            const f = path.join(STATICO, path.basename(u.pathname));
            if (!fs.existsSync(f)) return route.fulfill({status: 404, body: ""});
            return route.fulfill({status: 200, contentType: TIPI[path.extname(f)] || "application/octet-stream", body: fs.readFileSync(f)});
          }
          if (u.pathname.startsWith("/api/studio/")) {
            let corpo = {};
            try { corpo = JSON.parse(r.postData() || "{}"); } catch (e) {}
            req.push({path: u.pathname, corpo, q: u.search});
            let j = {};
            if (u.pathname === "/api/studio/info") j = {salone: "WRC Auto", voce: false, ai: true, impostazioni: {}};
            else if (u.pathname === "/api/studio/avvisi") j = {avvisi: []};
            else if (u.pathname === "/api/studio/browser") j = stato;
            else if (u.pathname === "/api/studio/browser/ferma") { j = {ok: true, fermati: 1}; stato = {attivo: null, ultimo: compito({stato: "fermato", stato_testo: "Fermato", attivo: false, motivo: "STOP premuto in Studio"}), estensione: {viva: true}}; }
            else if (u.pathname === "/api/studio/browser/siti") j = {ok: true, siti: String(corpo.siti).split(",")};
            else if (u.pathname.startsWith("/api/studio/browser/")) j = {ok: true};
            else if (u.pathname === "/api/studio/voce") return route.fulfill({status: 503, contentType: "application/json", body: "{}"});
            return route.fulfill({status: 200, contentType: "application/json", body: JSON.stringify(j)});
          }
          return route.fulfill({status: 404, body: ""});
        });
        const page = await ctx.newPage();
        page.on("pageerror", e => errori.push("pageerror: " + String(e.message || e).slice(0, 300)));
        page.on("console", m => { if (m.type() === "error" && !/Failed to load resource|503/.test(m.text())) errori.push("console: " + m.text().slice(0, 300)); });
        page.on("dialog", d => d.dismiss().catch(() => {}));
        await page.exposeFunction("__parla", t => parlato.push(String(t)));
        await page.addInitScript(() => {
          const prova = () => { if (window.Studio && window.Studio.parla && !window.Studio.__finto) { const v = window.Studio.parla; window.Studio.parla = t => { window.__parla(t); }; window.Studio.__finto = v; } else setTimeout(prova, 20); };
          prova();
        });
        const h = {page, req, parlato, phone: vp === "tel"};
        try {
          await page.goto(BASE + "/studio", {waitUntil: "domcontentloaded"});
          await page.waitForTimeout(300);
          await sc.prova(h);
          await page.waitForTimeout(150);
          const g = await page.evaluate(() => {
            const p = document.getElementById("stb"), r = p && !p.hidden ? p.getBoundingClientRect() : null;
            return {scroll: document.documentElement.scrollWidth - innerWidth, xss: !!window.__xss,
                    fuori: r ? (r.left < 0 || r.right > innerWidth + 0.5 || r.top < 0 || r.bottom > innerHeight + 0.5) : false};
          });
          if (g.scroll > 1) errori.push("scorrimento orizzontale: " + g.scroll);
          if (g.xss) errori.push("HTML iniettato eseguito");
          if (g.fuori) errori.push("pannello fuori dallo schermo");
          if (FOTO && ["lavora", "conferma", "sezione-browser", "login"].includes(sc.nome)) {
            fs.mkdirSync(FOTO, {recursive: true});
            await page.screenshot({path: path.join(FOTO, `jarvis-browser_${nome}.png`)});
          }
        } catch (e) {
          errori.push(String(e && e.message || e).slice(0, 500));
          if (FOTO) { try { fs.mkdirSync(FOTO, {recursive: true}); await page.screenshot({path: path.join(FOTO, `ERRORE_${nome}.png`)}); } catch (x) {} }
        }
        ris.push({nome, ok: !errori.length, errori});
        console.log((errori.length ? "NO  " : "OK  ") + nome + (errori.length ? " " + errori.join(" | ") : ""));
        await ctx.close();
      }
    }
  } finally {
    await browser.close();
  }
  if (OUT !== "-") fs.writeFileSync(OUT, JSON.stringify(ris, null, 1));
  process.exit(ris.every(x => x.ok) ? 0 : 1);
}
main().catch(e => { console.error(e); process.exit(2); });
