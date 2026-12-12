/* Skovo Studio, "Valuta permuta" nella pagina vera (Postgres vero, AI e visura finte nel server di prova).
   Uso: node tests/studio_permuta_sim.js <porta> <risultati.json> <cartella screenshot> <foto1> <foto2> ...
   Telefono 390x844: tasto in "Fai subito" -> foto -> microfono (voce finta) -> Valuta -> Ritirata con un sì.
   Poi PC 1366x800: scheda "Permute". Il microfono è finto: MediaRecorder/SpeechRecognition sostituiti e la
   trascrizione (/api/studio/trascrivi) risponde con una frase fissa. */
"use strict";
const fs = require("fs");
const path = require("path");
const {chromium} = require("playwright");
const [porta, OUT, SHOTS, ...FOTO] = process.argv.slice(2);
const BASE = "http://127.0.0.1:" + porta;
const DETTO = "questa è la targa FZ123AB, ha 140.000 km, graffio sulla portiera destra, frizione che slitta, tagliandi fatti";
const passi = [], errori = [];
const ok = (c, m) => { if (!c) throw new Error("controllo: " + m); };
(async () => {
  fs.mkdirSync(SHOTS, {recursive: true});
  const br = await chromium.launch();
  const init = () => {
    localStorage.setItem("scovo.token", JSON.stringify("x")); localStorage.setItem("scovo.studio.tab", JSON.stringify("oggi"));
    localStorage.setItem("scovo.studio.benvenuto", "1"); localStorage.setItem("scovo.studio.checklist_via", "1");
    localStorage.setItem("scovo.studio.ascolto", JSON.stringify("tocco")); localStorage.setItem("scovo.studio.giornata", JSON.stringify((d => d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"))(new Date())));  /* unione 12/12: niente «Tocca ovunque» né giornata (jarvis-presente) in questo scenario */
    localStorage.setItem("scovo.studio.briefing", JSON.stringify(new Date().toISOString().slice(0, 10)));
    const DETTO = "questa è la targa FZ123AB, ha 140.000 km, graffio sulla portiera destra, frizione che slitta, tagliandi fatti";
    class FintoRec { constructor() { this.state = "inactive"; this.mimeType = "audio/webm"; }
      start() { this.state = "recording"; } stop() { this.state = "inactive"; if (this.ondataavailable) this.ondataavailable({data: new Blob(["x"], {type: "audio/webm"})}); if (this.onstop) this.onstop(); } }
    FintoRec.isTypeSupported = () => true;
    window.MediaRecorder = FintoRec;
    try { Object.defineProperty(navigator, "mediaDevices", {value: {getUserMedia: async () => ({getTracks: () => [{stop() {}}]})}}); } catch (e) {}
    class FintoSR { start() { setTimeout(() => { if (this.onresult) this.onresult({results: [[{transcript: DETTO}]]}); if (this.onend) this.onend(); }, 50); } stop() {} }
    window.SpeechRecognition = window.webkitSpeechRecognition = FintoSR;
    window.speechSynthesis && (window.speechSynthesis.speak = () => {});
  };
  const passo = async (nome, fn) => { let errore = ""; try { await fn(); } catch (e) { errore = String(e).slice(0, 400); } passi.push({nome, errore}); };
  const ctx = await br.newContext({viewport: {width: 390, height: 844}, isMobile: true, hasTouch: true, deviceScaleFactor: 2});
  await ctx.addInitScript(init);
  await ctx.route("**/api/studio/trascrivi", r => r.fulfill({status: 200, contentType: "application/json", body: JSON.stringify({testo: DETTO})}));
  await ctx.route("**/api/studio/voce", r => r.fulfill({status: 503, contentType: "application/json", body: "{}"}));
  const p = await ctx.newPage();
  p.on("pageerror", e => errori.push(String(e)));
  const largo = async () => p.evaluate(() => Math.max(document.documentElement.scrollWidth - innerWidth,
    ...[...document.querySelectorAll("#st-dlg .body")].map(b => b.scrollWidth - b.clientWidth)));
  await passo("tasto in Fai subito", async () => {
    await p.goto(BASE + "/studio"); await p.waitForSelector(".pm-subito", {timeout: 20000});
    await p.screenshot({path: path.join(SHOTS, "permuta_1_fai_subito.png")});
  });
  await passo("foto", async () => {
    await p.locator(".pm-subito").first().click();
    await p.waitForSelector("#st-dlg[open] .pm-scheda");
    await p.setInputFiles("#pm-file", FOTO);
    await p.waitForFunction(n => document.querySelectorAll(".pm-foto figure img").length === n, FOTO.length, {timeout: 20000});
  });
  await passo("voce", async () => {
    await p.locator("#pm-mic").click(); await p.waitForTimeout(300);
    if (await p.locator("#pm-mic[aria-pressed=true]").count()) await p.locator("#pm-mic").click();
    await p.waitForSelector(".pm-note p", {timeout: 20000});
    ok(/FZ123AB/.test(await p.textContent(".pm-scheda")), "targa capita a voce");
    await p.screenshot({path: path.join(SHOTS, "permuta_2_foto_e_voce.png")});
  });
  await passo("valuta", async () => {
    await p.locator("[data-pm-valuta]").click();
    await p.waitForSelector(".pm-max b", {timeout: 30000});
    const max = await p.textContent(".pm-max b"), off = await p.textContent(".pm-off b");
    ok(/€/.test(max) && /€/.test(off), "numeri");
    ok((await largo()) <= 1, "niente scorrimento orizzontale");
    await p.locator(".pm-esito").scrollIntoViewIfNeeded();
    await p.screenshot({path: path.join(SHOTS, "permuta_3_valutata_telefono.png")});
  });
  await passo("ritirata con un sì", async () => {
    await p.fill("#pm-ritira [name=prezzo]", "7000"); await p.locator("#pm-ritira button[type=submit]").click();
    await p.waitForSelector("[data-pm-si]"); ok(/7\.000/.test(await p.textContent(".pm-scheda .st-azione")), "riassunto col prezzo");
    await p.locator("[data-pm-si]").click();
    await p.waitForFunction(() => /Ritirata a 7\.000/.test(document.querySelector(".pm-scheda").textContent), null, {timeout: 20000});
  });
  const pc = await br.newContext({viewport: {width: 1366, height: 800}});
  await pc.addInitScript(init);
  const q = await pc.newPage();
  q.on("pageerror", e => errori.push(String(e)));
  await passo("PC: scheda Permute", async () => {
    await q.goto(BASE + "/studio"); await q.waitForSelector("#st-tabs [data-tab=permuta]");
    await q.locator("#st-tabs [data-tab=permuta]").click();
    await q.waitForSelector("[data-pm-apri]");
    await q.locator("[data-pm-apri]").first().click();
    await q.waitForSelector("#st-dlg[open] .pm-scheda");
    await q.screenshot({path: path.join(SHOTS, "permuta_4_pc.png")});
  });
  await br.close();
  fs.writeFileSync(OUT, JSON.stringify({passi, errori}, null, 1));
})().catch(e => { fs.writeFileSync(OUT, JSON.stringify({passi, errori: [...errori, String(e)]})); process.exit(1); });
