/* Prova della versione 1.3.0 dell'estensione (ondata 3): numero di versione uguale ovunque, file del manifest presenti,
   e i paletti nuovi di lib/mani.js nella pagina vera (Chromium con Playwright, pagina scritta qui, niente rete):
   - comprare e pagare MAI, nemmeno con il sì (acquisto_vietato), con tante etichette diverse e anche per coordinate,
     con Invio in un modulo d'acquisto e con il pulsante dentro un link;
   - «Aggiungi al carrello» si preme senza conferma (il carrello sì);
   - «Invia ordine» (sul sito del fornitore) MAI nemmeno lui (unione ondata 3: l'ordine lo manda il titolare);
     «Invia richiesta» resta una conferma normale (non un acquisto vietato).
   Uso: node estensione_chrome/prove/prova_versione_130.js   (esce con 1 se un controllo non torna) */
"use strict";
const fs = require("fs");
const path = require("path");

const EST = path.resolve(__dirname, "..");
let passi = 0, falliti = 0;
function ok(cond, msg) { if (cond) { passi++; console.log("OK  " + msg); } else { falliti++; console.error("NO  " + msg); } }

/* ---------------------------------------------------------------- versione e file (senza browser) */
const man = JSON.parse(fs.readFileSync(path.join(EST, "manifest.json"), "utf8"));
const cfg = fs.readFileSync(path.join(EST, "config.js"), "utf8");
const readme = fs.readFileSync(path.join(EST, "README.md"), "utf8");
/* 1.4.0 (zero passi): la versione sale, i paletti della 1.3.0 restano tutti */
ok(man.version === "1.4.4", "manifest: versione 1.4.4");
ok(/versione:\s*"1\.4\.4"/.test(cfg), "config.js: versione 1.4.4 (è quella che l'estensione dice a Skovo)");
ok(/### Versione 1\.3\.0: cosa cambia per il salone/.test(readme), "README: cosa cambia per il salone con la 1.3.0");
ok(/acquisto_vietato/.test(readme) && /carrello/.test(readme), "README: spiega acquisti mai e carrello sì");
const citati = [man.background.service_worker, man.options_page, man.action.default_popup,
  ...Object.values(man.icons), ...man.content_scripts.flatMap(c => c.js)];
const mancanti = citati.filter(f => !fs.existsSync(path.join(EST, f)));
ok(!mancanti.length, "tutti i file citati dal manifest ci sono" + (mancanti.length ? ": mancano " + mancanti.join(", ") : ""));
ok(JSON.stringify(man.permissions.slice().sort()) === JSON.stringify(["alarms", "debugger", "notifications", "scripting", "storage", "tabGroups"]), "1.4.2: «debugger» (clic veri) e «tabGroups» (gruppo Jarvis)");
ok(man.host_permissions.includes("<all_urls>") && !man.optional_host_permissions, "1.4.0: <all_urls> obbligatorio (chiesto all'installazione, niente interruttore dopo)");
const bg = fs.readFileSync(path.join(EST, "background.js"), "utf8");
ok(/guardaPortali\(\)/.test(bg) && /\/api\/studio\/portali\/coda/.test(bg), "portali da Studio inclusi (guardaPortali)");
const jv = fs.readFileSync(path.join(EST, "lib", "jarvis.js"), "utf8");
ok(/!r\.acquisto_vietato/.test(jv), "jarvis.js: dopo un acquisto vietato non aspetta un caricamento di pagina");
const MANI = fs.readFileSync(path.join(EST, "lib", "mani.js"), "utf8");
ok(/acquisto_vietato/.test(MANI) && /CARRELLO/.test(MANI), "mani.js: acquisto_vietato e carrello");

/* ---------------------------------------------------------------- mani.js nella pagina */
let chromium = null;
try { ({chromium} = require("playwright")); } catch (e) { console.log("(playwright non c'è: salto la parte nel browser)"); }

const PAGINA = `<!doctype html><meta charset="utf-8"><title>Ricambi finti</title>
<main><h1>Carrello</h1><p>Totale: 38,50 €</p>
<button id="carr" onclick="localStorage.setItem('carrello','1')">Aggiungi al carrello</button>
<button id="buy" onclick="localStorage.setItem('comprato','1')">Acquista ora</button>
<form id="cassa" action="/checkout/paga" onsubmit="localStorage.setItem('comprato','form');return false"><label>Note <input id="note"></label><button type="button">Torna</button></form>
<a href="#" id="lnk" onclick="localStorage.setItem('comprato','link');return false"><span>Vai alla cassa</span></a>
<button id="inv" onclick="localStorage.setItem('inviato','1')">Invia ordine</button>
<button id="ric" onclick="localStorage.setItem('richiesta','1')">Invia richiesta</button></main>`;

const ACQUISTI = ["Acquista ora", "Acquista", "Compra subito", "Paga ora", "Paga", "Procedi al pagamento", "Procedi all'ordine",
  "Procedi al checkout", "Buy now", "Pay now", "Place your order", "Vai alla cassa", "Conferma e paga", "Completa l'ordine",
  "Conferma l'acquisto", "Acquista con 1-Click", "Checkout", "Proceed to checkout", "Pagamento"];

(async () => {
  if (!chromium) return fine();
  let browser;
  try { browser = await chromium.launch(); } catch (e) { console.log("(chromium non avviabile: salto)"); return fine(); }
  try {
    const page = await (await browser.newContext({viewport: {width: 1100, height: 800}})).newPage();
    await page.route("**/*", r => r.fulfill({status: 200, contentType: "text/html; charset=utf-8", body: PAGINA}));
    await page.goto("http://ricambi.test/carrello");
    const mani = async cmd => {
      if (!(await page.evaluate(() => !!window.SkovoMani))) await page.addScriptTag({content: MANI});
      return page.evaluate(c => window.SkovoMani.esegui(c), cmd);
    };
    const rp = await mani({azione: "read_page", filter: "interactive"});
    const ref = et => { const m = rp.testo.match(new RegExp(`"[^"\\n]*${et}[^"\\n]*"[^\\n]*?\\[(ref_\\d+)\\]`)); return m && m[1]; };
    let r = await mani({azione: "left_click", target: {ref: ref("Aggiungi al carrello")}});
    ok(!r.serve_conferma && !r.acquisto_vietato && await page.evaluate(() => localStorage.getItem("carrello")) === "1", "Aggiungi al carrello: premuto senza chiedere");
    r = await mani({azione: "left_click", target: {ref: ref("Acquista ora")}, confermato: true, elemento_atteso: "Acquista ora"});
    ok(!!r.acquisto_vietato && await page.evaluate(() => localStorage.getItem("comprato")) === null, "Acquista ora: mai, nemmeno con il sì");
    const b = await page.locator("#buy").boundingBox();
    r = await mani({azione: "left_click", target: {x: Math.round(b.x + 4), y: Math.round(b.y + 4)}, confermato: true});
    ok(!!r.acquisto_vietato && await page.evaluate(() => localStorage.getItem("comprato")) === null, "Acquista ora per coordinate: mai");
    r = await mani({azione: "left_click", target: {ref: ref("Vai alla cassa")}, confermato: true, elemento_atteso: "Vai alla cassa"});
    ok(!!r.acquisto_vietato && await page.evaluate(() => localStorage.getItem("comprato")) === null, "link «Vai alla cassa»: mai");
    await page.focus("#note");
    r = await mani({azione: "key", text: "Enter", confermato: true});
    ok(!!r.acquisto_vietato && await page.evaluate(() => localStorage.getItem("comprato")) === null, "Invio nel modulo d'acquisto (/checkout): mai, e lo dice (prima: «Premuto Enter.»)");
    await page.focus("#buy");
    r = await mani({azione: "key", text: "Enter", confermato: true, elemento_atteso: "Acquista ora"});
    ok(!!r.acquisto_vietato && await page.evaluate(() => localStorage.getItem("comprato")) === null, "Invio sul pulsante «Acquista ora»: mai, e lo dice");
    r = await mani({azione: "left_click", target: {ref: ref("Invia ordine")}, confermato: true, elemento_atteso: "Invia ordine"});
    ok(!!r.acquisto_vietato && await page.evaluate(() => localStorage.getItem("inviato")) === null, "Invia ordine: mai, nemmeno con il sì (l'ordine lo manda il titolare)");
    r = await mani({azione: "left_click", target: {ref: ref("Invia richiesta")}});
    ok(!!r.serve_conferma && !r.acquisto_vietato && await page.evaluate(() => localStorage.getItem("richiesta")) === null, "Invia richiesta: chiede il sì (non è un acquisto vietato)");
    /* 1.4.0 clic veri: mani.js controlla (solo_controllo) e NON tocca niente; il clic lo fa Chrome (CDP, come chrome.debugger) */
    await page.evaluate(() => { localStorage.clear(); document.getElementById("carr").addEventListener("click", e => localStorage.setItem("fidato", String(e.isTrusted))); });
    const cdp = await page.context().newCDPSession(page);
    r = await mani({azione: "left_click", target: {ref: ref("Aggiungi al carrello")}, solo_controllo: true});
    ok(r.vero && Number.isFinite(r.vero.x) && await page.evaluate(() => localStorage.getItem("carrello")) === null, "solo_controllo: dà il punto e non clicca");
    for (const t of ["mousePressed", "mouseReleased"]) await cdp.send("Input.dispatchMouseEvent", {type: t, x: r.vero.x, y: r.vero.y, button: "left", clickCount: 1});
    ok(await page.evaluate(() => localStorage.getItem("fidato")) === "true" && await page.evaluate(() => localStorage.getItem("carrello")) === "1", "clic vero: evento fidato (isTrusted) come una persona");
    r = await mani({azione: "left_click", target: {ref: ref("Acquista ora")}, solo_controllo: true, confermato: true, elemento_atteso: "Acquista ora"});
    ok(r.acquisto_vietato && !r.vero, "solo_controllo su «Acquista ora»: vietato, nessun punto da cliccare");
    r = await mani({azione: "left_click", target: {ref: ref("Invia richiesta")}, solo_controllo: true});
    ok(r.serve_conferma && !r.vero, "solo_controllo su «Invia richiesta»: prima il sì");
    await page.focus("#note");
    r = await mani({azione: "key", text: "Enter", solo_controllo: true, confermato: true});
    ok(r.simulato && !r.vero, "Invio: resta ai controlli di mani.js (mai tasto vero)");
    r = await mani({azione: "type", text: "freni", solo_controllo: true});
    await cdp.send("Input.insertText", {text: r.vero.testo});
    ok(await page.inputValue("#note") === "freni", "testo vero (insertText) nel campo giusto");
    await page.evaluate(() => { const i = document.createElement("input"); i.type = "password"; i.id = "pw"; document.body.appendChild(i); });
    await page.focus("#pw");
    ok((await mani({azione: "type", text: "segreta", solo_controllo: true})).campo_protetto && (await mani({azione: "key", text: "a", solo_controllo: true})).campo_protetto,
       "password: né testo né tasti veri");
    for (const et of ACQUISTI) {
      await page.evaluate(t => { document.getElementById("buy").textContent = t; }, et);
      const rp2 = await mani({azione: "read_page", filter: "interactive"});
      const m = rp2.testo.match(/\[(ref_\d+)\]/g) || [];
      const id = await page.evaluate(() => { const e = document.getElementById("buy"); return e.getBoundingClientRect(); });
      r = await mani({azione: "left_click", target: {x: Math.round(id.x + 4), y: Math.round(id.y + 4)}, confermato: true, elemento_atteso: et});
      ok(!!r.acquisto_vietato && await page.evaluate(() => localStorage.getItem("comprato")) === null && m.length > 0, `«${et}»: mai premuto`);
    }
  } catch (e) {
    ok(false, "errore nella prova: " + (e && e.message || e));
  } finally {
    await browser.close();
  }
  fine();
})();

function fine() {
  console.log(`\n${passi} controlli giusti, ${falliti} sbagliati`);
  process.exit(falliti ? 1 : 0);
}
