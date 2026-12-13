/* Immagini per il Chrome Web Store e per la pagina /estensione (area "semplice", 13/12). Non va nello zip (store/).
   Uso (dalla radice del repo):  node estensione_chrome/store/genera_immagini.js
   Crea, con Playwright e Chromium:
   - estensione_chrome/store/screenshot_1..4.png  (1280x800: pagine VERE dell'estensione caricata in Chromium, con dati
     finti: popup, impostazioni con Jarvis, guida, pannello su un modulo di prova) dentro una cornice con la didascalia;
   - estensione_chrome/store/promo_440x280.png (riquadro piccolo, obbligatorio) e promo_1400x560.png (facoltativo);
   - dealfinder/web/static/estensione/passo1..4.png e jarvis.png: i passi illustrati dell'installazione a mano.
   Niente internet: ogni richiesta fuori dall'estensione e dalle pagine locali viene bloccata. */
"use strict";
const {chromium} = require("playwright");
const path = require("path");
const fs = require("fs");
const os = require("os");

const EXT = path.resolve(__dirname, "..");
const QUI = __dirname;
const STATICO = path.resolve(__dirname, "../../dealfinder/web/static/estensione");
fs.mkdirSync(STATICO, {recursive: true});
const BLU = "#1F3FA6", ASFALTO = "#262A2E";
const FONT = `font-family: "Segoe UI", system-ui, -apple-system, Roboto, Arial, sans-serif;`;
const dataUrl = f => "data:image/png;base64," + fs.readFileSync(f).toString("base64");

async function foto(browser, html, file, w, h, scala = 1) {
  const p = await browser.newPage({viewport: {width: w, height: h}, deviceScaleFactor: scala});
  await p.route("**/*", r => r.request().url().startsWith("data:") || r.request().url() === "about:blank" ? r.continue() : r.abort());
  await p.setContent(`<!doctype html><html><head><meta charset="utf-8"><style>*{box-sizing:border-box}html,body{margin:0;width:${w}px;height:${h}px;overflow:hidden;${FONT}}</style></head><body>${html}</body></html>`);
  await p.waitForTimeout(150);
  await p.screenshot({path: file, type: "png"});
  await p.close();
  console.log("ok", path.relative(process.cwd(), file));
}

function cornice(titolo, sotto, img) {
  return `<div style="width:1280px;height:800px;background:linear-gradient(135deg,#EEF1F3,#DDE4F4);display:flex;align-items:center;gap:40px;padding:0 56px">
    <div style="width:360px;flex:none"><div style="display:inline-block;background:${BLU};color:#fff;font-weight:700;border-radius:8px;padding:6px 12px;font-size:20px">Skovo</div>
      <h1 style="font-size:46px;line-height:1.08;color:${ASFALTO};margin:22px 0 14px">${titolo}</h1>
      <p style="font-size:23px;line-height:1.35;color:#4A525A;margin:0">${sotto}</p></div>
    <div style="flex:1;height:690px;display:flex;align-items:center;justify-content:center">
      <img src="${img}" style="max-width:100%;max-height:690px;border-radius:14px;box-shadow:0 18px 50px rgba(20,30,60,.25);background:#fff"></div></div>`;
}

/* ---------- passi illustrati per /estensione (mockup semplici, parole vere dei browser) ---------- */
const barra = (url, extra = "") => `<div style="background:#DEE1E6;padding:10px 14px 0"><div style="display:flex;gap:8px;align-items:center">
  <span style="width:12px;height:12px;border-radius:50%;background:#FF5F57"></span><span style="width:12px;height:12px;border-radius:50%;background:#FEBC2E"></span><span style="width:12px;height:12px;border-radius:50%;background:#28C840"></span>
  <div style="background:#fff;border-radius:10px 10px 0 0;padding:8px 16px;margin-left:12px;font-size:15px">${extra || "Skovo"}</div></div></div>
  <div style="background:#fff;padding:10px 14px;border-bottom:1px solid #ddd"><div style="background:#F1F3F4;border-radius:20px;padding:9px 18px;font-size:17px;color:#202124">${url}</div></div>`;
const evid = `outline:4px solid #E8710A;outline-offset:4px;border-radius:8px`;
const freccia = (testo, stile) => `<div style="position:absolute;${stile};background:#E8710A;color:#fff;font-weight:700;font-size:20px;padding:8px 14px;border-radius:10px;box-shadow:0 4px 12px rgba(0,0,0,.2)">${testo}</div>`;

const PASSI = [
  ["passo1", `<div style="width:720px;height:420px;background:#fff;position:relative">${barra("skovo.app/estensione")}
    <div style="padding:30px 40px"><div style="font-size:26px;font-weight:700;color:${ASFALTO}">Installa l'estensione Skovo</div>
    <div style="margin-top:22px;display:inline-block;background:${BLU};color:#fff;font-size:22px;font-weight:700;padding:16px 26px;border-radius:12px;${evid}">⬇ Scarica l'estensione</div></div>
    <div style="position:absolute;right:20px;top:96px;width:300px;background:#fff;border-radius:12px;box-shadow:0 8px 30px rgba(0,0,0,.25);padding:16px">
      <div style="font-size:15px;color:#5F6368;margin-bottom:8px">Download recenti</div>
      <div style="display:flex;gap:10px;align-items:center"><div style="width:38px;height:44px;background:#FCE8B2;border-radius:6px;display:grid;place-items:center">🗜️</div>
      <div><div style="font-weight:600">estensione_chrome.zip</div><div style="font-size:13px;color:#5F6368">340 KB · Completato</div></div></div></div>
    ${freccia("1. Premi «Scarica»", "left:40px;bottom:40px")}</div>`],
  ["passo2", `<div style="width:720px;height:420px;background:#F3F3F3;position:relative;padding:24px">
    <div style="background:#fff;border-radius:10px;box-shadow:0 4px 20px rgba(0,0,0,.12);height:100%;padding:18px">
      <div style="font-size:16px;color:#555;margin-bottom:14px">📁 Download</div>
      <div style="display:flex;gap:12px;align-items:center;padding:10px;background:#CCE8FF;border-radius:6px;width:300px"><span style="font-size:28px">🗜️</span><b>estensione_chrome.zip</b></div>
      <div style="position:absolute;left:250px;top:110px;width:260px;background:#fff;border:1px solid #ccc;border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.2);padding:6px 0;font-size:17px">
        <div style="padding:9px 16px">Apri</div><div style="padding:9px 16px;background:#FFF1E6;font-weight:700;${evid}">Estrai tutto…</div><div style="padding:9px 16px">Copia</div><div style="padding:9px 16px">Elimina</div></div>
      <div style="position:absolute;left:44px;bottom:44px;display:flex;gap:12px;align-items:center"><span style="font-size:28px">📂</span><b>estensione_chrome</b> <span style="color:#555">(la cartella che esce)</span></div></div>
    ${freccia("2. Tasto destro → «Estrai tutto»", "right:30px;top:40px")}</div>`],
  ["passo3", `<div style="width:720px;height:420px;background:#fff;position:relative">${barra("chrome://extensions", "Estensioni")}
    <div style="display:flex;justify-content:space-between;align-items:center;padding:18px 30px;border-bottom:1px solid #eee">
      <div style="font-size:24px">≡ &nbsp;Estensioni</div>
      <div style="display:flex;gap:10px;align-items:center;font-size:17px;${evid};padding:6px 10px">Modalità sviluppatore
        <span style="width:46px;height:24px;background:#1A73E8;border-radius:12px;position:relative;display:inline-block"><span style="position:absolute;right:3px;top:3px;width:18px;height:18px;border-radius:50%;background:#fff"></span></span></div></div>
    ${freccia("3. Scrivi chrome://extensions e accendi qui", "left:30px;bottom:60px")}</div>`],
  ["passo4", `<div style="width:720px;height:420px;background:#fff;position:relative">${barra("chrome://extensions", "Estensioni")}
    <div style="display:flex;gap:12px;padding:16px 30px;border-bottom:1px solid #eee;font-size:16px">
      <span style="border:1px solid #1A73E8;color:#1A73E8;border-radius:6px;padding:9px 14px;${evid}">Carica estensione non pacchettizzata</span>
      <span style="border:1px solid #ccc;color:#555;border-radius:6px;padding:9px 14px">Crea pacchetto</span></div>
    <div style="margin:24px 30px;border:1px solid #ddd;border-radius:10px;padding:16px;width:380px;display:flex;gap:14px;align-items:center">
      <img src="${dataUrl(path.join(EXT, "icone/48.png"))}" width="48" height="48"><div><b>Skovo - compila annunci</b><div style="color:#5F6368;font-size:14px">1.3.0 · Attiva ✓</div></div></div>
    ${freccia("4. Scegli la cartella estensione_chrome", "right:24px;bottom:40px")}</div>`],
  ["jarvis", `<div style="width:720px;height:420px;background:#fff;position:relative">${barra("Impostazioni di Skovo", "Skovo")}
    <div style="padding:26px 30px;font-size:18px"><div style="font-size:24px;font-weight:700;margin-bottom:18px">Impostazioni</div>
    <div style="border:1px solid #ddd;border-radius:10px;padding:16px;display:flex;gap:12px;align-items:center;${evid}"><span style="width:22px;height:22px;border:2px solid ${BLU};background:${BLU};color:#fff;border-radius:4px;display:grid;place-items:center;font-size:15px">✓</span>Jarvis può usare il browser</div>
    <div style="margin-top:16px;color:#5F6368">Chrome chiede «Consentire?» → premi <b>Consenti</b></div></div>
    ${freccia("Spunta e premi «Consenti»", "right:24px;bottom:34px")}</div>`],
];

(async () => {
  const browser = await chromium.launch();
  for (const [nome, html] of PASSI) await foto(browser, html, path.join(STATICO, nome + ".png"), 720, 420, 1);

  /* ---------- promo ---------- */
  const icona = dataUrl(path.join(EXT, "icone/128.png"));
  await foto(browser, `<div style="width:440px;height:280px;background:${BLU};color:#fff;display:flex;flex-direction:column;justify-content:center;padding:28px">
      <div style="display:flex;gap:14px;align-items:center"><img src="${icona}" width="64" height="64" style="background:#fff;border-radius:14px;padding:6px"><div style="font-size:34px;font-weight:800">Skovo</div></div>
      <div style="font-size:24px;font-weight:700;margin-top:18px;line-height:1.2">Gli annunci delle tue auto, compilati da soli</div>
      <div style="font-size:16px;margin-top:10px;opacity:.9">Subito · AutoScout24 · mobile.de · Facebook</div></div>`, path.join(QUI, "promo_440x280.png"), 440, 280);
  await foto(browser, `<div style="width:1400px;height:560px;background:linear-gradient(120deg,${BLU},#14296E);color:#fff;display:flex;align-items:center;gap:60px;padding:0 90px">
      <img src="${icona}" width="200" height="200" style="background:#fff;border-radius:40px;padding:20px">
      <div><div style="font-size:72px;font-weight:800">Skovo</div><div style="font-size:40px;font-weight:700;margin-top:10px">Pubblica le tue auto su tutti i portali.<br>Il clic su «Pubblica» lo fai sempre tu.</div></div></div>`,
    path.join(QUI, "promo_1400x560.png"), 1400, 560);

  /* ---------- schermate VERE dell'estensione (caricata in Chromium) ---------- */
  const ctx = await chromium.launchPersistentContext(fs.mkdtempSync(path.join(os.tmpdir(), "skovo-store-")), {
    headless: true, channel: "chromium", viewport: {width: 900, height: 690}, deviceScaleFactor: 1,
    args: [`--disable-extensions-except=${EXT}`, `--load-extension=${EXT}`, "--no-proxy-server"]});
  await ctx.route("**/*", r => /^(chrome-extension|data|about):/.test(r.request().url()) ? r.continue() : r.abort());
  const sw = ctx.serviceWorkers()[0] || await ctx.waitForEvent("serviceworker");
  const id = sw.url().split("/")[2];
  const ora = Date.now();
  await sw.evaluate(o => chrome.storage.local.set({
    collegamento: {origine: "https://skovo.app", quando: o - 60e3},
    accessi: {subito: {loggato: true, quando: o - 3600e3}, autoscout24: {loggato: true, quando: o - 7200e3}, mobilede: {loggato: false, quando: o - 86400e3}},
    storico: [
      {titolo: "Volkswagen Golf 1.6 TDI 2019", portale: "subito", stato: "pubblicato", compilati: 18, totale: 18, quando: o - 600e3},
      {titolo: "Volkswagen Golf 1.6 TDI 2019", portale: "autoscout24", stato: "compilato", compilati: 21, totale: 23, mancanti: ["Colore interni"], quando: o - 560e3},
      {titolo: "Fiat Panda 1.2 2020", portale: "subito", stato: "prezzo_aggiornato", quando: o - 3 * 3600e3},
      {titolo: "BMW Serie 3 320d 2018", portale: "mobilede", stato: "tolto", quando: o - 26 * 3600e3}],
    jarvis_acceso: false}), ora);
  const scatti = [
    ["popup.html", 420, 690, "Tutto sotto controllo", "Vedi a colpo d'occhio a quali portali sei collegato e cosa è stato compilato."],
    ["guida.html", 900, 690, "Il clic su «Pubblica» lo fai tu", "L'estensione compila il modulo con i dati del gestionale: tu controlli e pubblichi."],
    ["opzioni.html", 900, 690, "Prezzi aggiornati da soli", "Cambi il prezzo nel gestionale e l'estensione lo aggiorna sui tuoi annunci."],
  ];
  let n = 0;
  for (const [pag, w, h, tit, sotto] of scatti) {
    const p = await ctx.newPage();
    await p.setViewportSize({width: w, height: h});
    await p.goto(`chrome-extension://${id}/${pag}`);
    await p.waitForTimeout(700);
    const f = path.join(os.tmpdir(), `skovo-store-${pag}.png`);
    await p.screenshot({path: f});
    await p.close();
    n++;
    await foto(browser, cornice(tit, sotto, dataUrl(f)), path.join(QUI, `screenshot_${n}.png`), 1280, 800);
  }
  n++;
  await foto(browser, cornice("Su Subito, AutoScout24 e gli altri", "Un pannello sul modulo del portale ti dice cosa è compilato e cosa resta da fare a mano.",
    dataUrl(path.join(EXT, "guida/pannello.png"))), path.join(QUI, `screenshot_${n}.png`), 1280, 800);
  await ctx.close();
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
