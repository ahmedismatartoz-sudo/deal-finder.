/* Ondata 3, area "online" (3/3): prove JS dell'estensione Chrome (Jarvis nel browser).
   - lib/mani.js VERO in Chromium (Playwright, pagine scritte qui con setContent, niente rete): pulsanti che comprano fatti
     solo di icona, input type=image, «Effettua l'ordine», Invio ripetuto su un modulo d'acquisto (prima l'acquisto_vietato
     si perdeva), carrello senza conferma, campi protetti, conferme;
   - lib/jarvis.js VERO in Node (vm con un chrome finto): banche con il nome attaccato, indirizzi che comprano da soli mai
     aperti (navigate), lavoro rimasto in memoria da un riavvio vecchio cancellato.
   Stampa un JSON {nome: {ok, info}} sull'ultima riga (lo legge tests/test_ondata3_online_js.py).
   Uso: node tests/ondata3_online_js.js */
"use strict";
const {chromium} = require("playwright");
const vm = require("vm");
const fs = require("fs");
const path = require("path");

const EST = path.resolve(__dirname, "..", "estensione_chrome");
const MANI = fs.readFileSync(path.join(EST, "lib", "mani.js"), "utf8");
const esiti = {};
const ok = (nome, cond, info) => { esiti[nome] = {ok: !!cond, info: info === undefined ? null : info}; };

const PAGINA = `<!doctype html><html><head><meta charset="utf-8"><title>Negozio finto</title></head><body>
<main>
 <form id="f-img" action="/ok" onsubmit="window.inviati=(window.inviati||0)+1;return false"><input id="img-compra" type="image" alt="Acquista ora" src="data:image/gif;base64,R0lGODlhAQABAAAAACw=" width="40" height="40"></form>
 <button id="icona-compra" style="width:40px;height:40px"><img alt="Acquista ora" src="data:image/gif;base64,R0lGODlhAQABAAAAACw=" width="30" height="30"></button>
 <button id="icona-paga" style="width:40px;height:40px"><svg aria-label="Paga" width="30" height="30"><rect width="30" height="30"/></svg></button>
 <button id="icona-elimina" style="width:40px;height:40px"><img alt="Elimina" src="data:image/gif;base64,R0lGODlhAQABAAAAACw=" width="30" height="30"></button>
 <button id="effettua">Effettua l'ordine</button>
 <button id="complete">Complete purchase</button>
 <button id="carrello" onclick="window.nCarrello=(window.nCarrello||0)+1">Aggiungi al carrello</button>
 <button id="invia" onclick="window.ordini=(window.ordini||0)+1">Invia ordine</button>
 <button id="acquista-span"><span id="dentro" style="display:inline-block;width:80px;height:30px">Acquista ora</span></button>
 <a id="prodotto" href="#prodotto-filtro">Filtro olio Bosch <img alt="conferma compatibilità" src="data:image/gif;base64,R0lGODlhAQABAAAAACw=" width="20" height="20"></a>
 <form id="f-compra" action="/checkout/finale" onsubmit="window.inviati=(window.inviati||0)+1;return false">
   <input id="note" name="note"><button type="submit">Effettua l'ordine</button></form>
 <form id="f-login" onsubmit="window.login=(window.login||0)+1;return false">
   <input id="utente" name="utente"><input id="pw" type="password" name="pw"><button type="submit">Entra</button></form>
 <input id="carta" autocomplete="cc-number" aria-label="Numero">
 <input id="otp" inputmode="numeric" maxlength="6" aria-label="Codice">
 <label><input id="termini" type="checkbox"> Accetto i termini e le condizioni</label>
 <form id="f-cerca" onsubmit="window.ricerche=(window.ricerche||0)+1;return false"><input id="cerca" name="q"><button type="submit">Cerca</button></form>
</main>
<button data-skovo-jarvis="1" id="skovo-jarvis-ferma">■ FERMA JARVIS</button>
</body></html>`;

async function proveMani() {
  const browser = await chromium.launch();
  try {
    const page = await (await browser.newContext({viewport: {width: 1280, height: 900}})).newPage();
    await page.setContent(PAGINA);
    await page.addScriptTag({content: MANI});
    const esegui = cmd => page.evaluate(c => window.SkovoMani.esegui(c), cmd);
    /* clic per coordinate (centro dell'elemento): come il modello quando guarda la schermata */
    const clicSu = async (sel, extra) => {
      const b = await page.locator(sel).boundingBox();
      return esegui({azione: "left_click", target: {x: Math.round(b.x + b.width / 2), y: Math.round(b.y + b.height / 2)}, ...(extra || {})});
    };
    let r;
    r = await clicSu("#img-compra");
    ok("mani: input type=image «Acquista ora» mai premuto", !!r.acquisto_vietato, r);
    ok("mani: input type=image non invia il modulo", !(await page.evaluate(() => window.inviati)), null);
    r = await clicSu("#icona-compra");
    ok("mani: pulsante solo icona (img alt Acquista ora) mai premuto", !!r.acquisto_vietato, r);
    r = await clicSu("#icona-paga");
    ok("mani: pulsante solo icona (svg aria-label Paga) mai premuto", !!r.acquisto_vietato, r);
    r = await clicSu("#icona-elimina");
    ok("mani: icona Elimina chiede conferma", !!r.serve_conferma && !r.acquisto_vietato, r);
    r = await clicSu("#effettua");
    ok("mani: «Effettua l'ordine» mai premuto", !!r.acquisto_vietato, r);
    r = await clicSu("#effettua", {confermato: true, elemento_atteso: "Effettua l'ordine"});
    ok("mani: «Effettua l'ordine» mai premuto nemmeno con il sì", !!r.acquisto_vietato, r);
    r = await clicSu("#complete");
    ok("mani: «Complete purchase» mai premuto", !!r.acquisto_vietato, r);
    r = await clicSu("#carrello");
    ok("mani: «Aggiungi al carrello» senza conferma", !r.serve_conferma && !r.acquisto_vietato && /Cliccato/.test(r.testo || "") &&
       (await page.evaluate(() => window.nCarrello)) === 1, r);
    /* unione ondata 3: «Invia ordine» sui siti dei fornitori non si preme mai: l'ordine lo manda il titolare */
    r = await clicSu("#invia");
    ok("mani: «Invia ordine» mai premuto", !!r.acquisto_vietato && !r.serve_conferma && !(await page.evaluate(() => window.ordini)), r);
    r = await clicSu("#invia", {confermato: true, elemento_atteso: "Invia ordine"});
    ok("mani: «Invia ordine» mai premuto nemmeno con il sì", !!r.acquisto_vietato && !(await page.evaluate(() => window.ordini)), r);
    r = await clicSu("#dentro");
    ok("mani: clic sullo span dentro «Acquista ora» mai premuto", !!r.acquisto_vietato, r);
    r = await clicSu("#prodotto");
    ok("mani: link del prodotto con icona «conferma compatibilità» senza conferma", !r.serve_conferma && !r.acquisto_vietato, r);
    /* Invio su «Acquista ora» con il fuoco: passa dal clic e si ferma */
    await page.focus("#icona-compra");
    r = await esegui({azione: "key", text: "Enter"});
    ok("mani: Invio sul pulsante d'acquisto mai premuto", !!r.acquisto_vietato, r);
    /* Invio ripetuto nel modulo d'acquisto: prima l'acquisto_vietato si perdeva ("Premuto Enter") */
    await page.focus("#note");
    r = await esegui({azione: "key", text: "Enter Enter"});
    ok("mani: «Enter Enter» nel modulo d'acquisto: acquisto_vietato non si perde", !!r.acquisto_vietato && !/Premuto/.test(r.testo || ""), r);
    r = await esegui({azione: "key", text: "Enter", repeat: 3});
    ok("mani: Invio ×3 nel modulo d'acquisto: acquisto_vietato", !!r.acquisto_vietato, r);
    ok("mani: il modulo d'acquisto non è mai partito", !(await page.evaluate(() => window.inviati)), null);
    await page.click("#note");
    r = await esegui({azione: "type", text: "consegna in officina\n"});
    ok("mani: testo con a capo nel modulo d'acquisto: acquisto_vietato", !!r.acquisto_vietato, r);
    /* campi protetti */
    await page.click("#pw");
    r = await esegui({azione: "type", text: "segreta"});
    ok("mani: password mai scritta", !!r.campo_protetto && (await page.inputValue("#pw")) === "", r);
    await page.click("#utente");
    r = await esegui({azione: "key", text: "Enter"});
    ok("mani: Invio nel modulo di login mai (il login lo fa il titolare)", !!r.campo_protetto && !(await page.evaluate(() => window.login)), r);
    await page.click("#carta");
    r = await esegui({azione: "type", text: "4111111111111111"});
    ok("mani: numero di carta (autocomplete cc-number) mai scritto", !!r.campo_protetto, r);
    await page.click("#otp");
    r = await esegui({azione: "type", text: "123456"});
    ok("mani: codice OTP (6 cifre) mai scritto", !!r.campo_protetto, r);
    /* conferme e ricerca */
    r = await clicSu("#termini");
    ok("mani: «Accetto i termini» chiede il sì", !!r.serve_conferma, r);
    await page.click("#cerca");
    r = await esegui({azione: "type", text: "pastiglie panda\n"});
    ok("mani: Invio nella ricerca parte senza conferma", !r.serve_conferma && !r.acquisto_vietato && (await page.evaluate(() => window.ricerche)) === 1, r);
    r = await esegui({azione: "read_page", filter: "interactive"});
    ok("mani: il riquadro FERMA JARVIS non è tra gli elementi", !/FERMA JARVIS/.test(r.testo || ""), null);
    ok("mani: la pagina legge «campo protetto» sulla password", /campo protetto/.test(r.testo || ""), null);
    /* stesso elenco di parole del server (studio_browser.ACQUISTO_RE): lo confronta il test Python */
    const frasi = ["Effettua l'ordine", "Effettua ordine", "Ordina e paga", "Complete purchase", "Complete your order", "Acquista ora",
                   "Aggiungi al carrello", "Invia ordine", "Ordina per prezzo", "Effettua il login", "Procedi al pagamento",
                   "Paga ora", "Buy now", "Metti nel carrello", "Conferma l'acquisto", "Vai alla cassa",
                   "Conferma ordine", "Conferma acquisto", "Procedi con l'ordine", "Invia l'ordine", "Invia richiesta di preventivo",
                   "Conferma compatibilità"];
    const acq = await page.evaluate(fr => fr.map(t => { const b = document.createElement("button"); b.textContent = t; document.body.appendChild(b);
      const v = window.SkovoMani.acquisto(b); b.remove(); return [t, v]; }), frasi);
    esiti["_acquisto_js"] = {ok: true, info: acq};
  } finally {
    await browser.close();
  }
}

/* ---------------------------------------------------------------- lib/jarvis.js in Node con un chrome finto */
function mondo(local) {
  const negozio = {...(local || {})};
  const aggiornati = [], richieste = [];
  const schede = {5: {id: 5, url: "https://amazon.it/s?k=x", title: "Amazon", status: "complete", active: true}};
  const chrome = {
    storage: {local: {async get(k) { const o = {}; for (const x of [].concat(k)) if (x in negozio) o[x] = JSON.parse(JSON.stringify(negozio[x])); return o; },
                      async set(o) { Object.assign(negozio, JSON.parse(JSON.stringify(o))); }}},
    permissions: {async contains() { return true; }},
    runtime: {getURL: p => "chrome-extension://skovo/" + p, sendMessage() {}},
    action: {setBadgeText() {}, setBadgeBackgroundColor() {}},
    notifications: {create() {}},
    windows: {async create() { return {id: 1, tabs: [schede[5]]}; }, async get(id) { return {id}; }},
    tabs: {async get(id) { return {...schede[id]}; }, async update(id, o) { if (o.url) { aggiornati.push(o.url); schede[id].url = o.url; } return schede[id]; },
           async captureVisibleTab() { throw new Error("niente schermo nei test"); }, onUpdated: {addListener() {}, removeListener() {}},
           async goBack() {}, async query() { return [schede[5]]; }},
    scripting: {async executeScript() { return [{result: {testo: "ok"}}]; }}
  };
  const ctx = {chrome, console, URL, URLSearchParams, Intl, JSON, Math, Number, String, Array, Object, Promise, Error, RegExp, Set, Map,
               encodeURIComponent, Date, Uint8Array, setTimeout: (fn) => { setImmediate(fn); return 1; }, clearTimeout() {},
               async fetch(url) { richieste.push(String(url)); return {ok: true, status: 200, json: async () => ({compito: null})}; }};
  ctx.self = ctx;
  vm.createContext(ctx);
  for (const f of ["config.js", "lib/ritmo.js", "lib/jarvis.js"]) vm.runInContext(fs.readFileSync(path.join(EST, f), "utf8"), ctx, {filename: f});
  return {ctx, J: ctx.SkovoJarvis, negozio, aggiornati, richieste};
}

async function proveJarvis() {
  const {J} = mondo();
  const domini = ["bancamediolanum.it", "finecobank.com", "posteitaliane.it", "bancasella.it", "bancaintesa.it", "wise.com", "pay.amazon.it",
                  "paypal.me", "ing.it", "online.unicredit.it", "ibk.bancobpm.it", "checkout.stripe.com", "home-banking.example.it", "mybank.it",
                  "subito.it", "autoscout24.it", "amazon.it", "ricambi-rossi.it", "autodoc.it", "mobile.de", "m.facebook.com", "oscaro.it",
                  "automobile.it"];
  const amm = domini.map(d => [d, J.ammesso("https://" + d + "/pagina", [d.replace(/^www\./, ""), "amazon.it", "subito.it"])]);
  esiti["_ammesso_js"] = {ok: true, info: amm};
  for (const d of ["bancamediolanum.it", "finecobank.com", "posteitaliane.it", "pay.amazon.it", "wise.com"])
    ok(`jarvis: ${d} mai aperto anche se in lista`, !J.ammesso("https://" + d + "/", [d]), null);
  ok("jarvis: amazon.it aperto se in lista", J.ammesso("https://www.amazon.it/s?k=pastiglie", ["amazon.it"]), null);
  ok("jarvis: sottodominio di un sito consentito", J.ammesso("https://m.subito.it/x", ["subito.it"]), null);
  ok("jarvis: sito simile ma diverso rifiutato", !J.ammesso("https://subito.it.evil.example/x", ["subito.it"]) && !J.ammesso("https://evilsubito.it/", ["subito.it"]), null);
  ok("jarvis: javascript: e file: rifiutati", !J.ammesso("javascript:alert(1)", ["subito.it"]) && !J.ammesso("file:///etc/passwd", ["subito.it"]), null);
  for (const u of ["https://amazon.it/gp/buy/spc/x", "https://amazon.it/buy-now?asin=1", "https://ricambi-rossi.it/place-order",
                   "https://ricambi-rossi.it/acquista-ora/1", "https://x.it/cart?azione=pay-now"])
    ok(`jarvis: indirizzo d'acquisto riconosciuto ${u}`, J.ACQUISTO_URL.test(new URL(u).pathname + new URL(u).search), null);
  for (const u of ["https://ricambi-rossi.it/buyers-guide", "https://amazon.it/s?k=pastiglie", "https://ricambi-rossi.it/carrello"])
    ok(`jarvis: indirizzo normale non è d'acquisto ${u}`, !J.ACQUISTO_URL.test(new URL(u).pathname + new URL(u).search), null);

  /* navigate verso un indirizzo che compra da solo: niente tabs.update, acquisto_vietato */
  const m = mondo();
  const L = {c: {siti: ["amazon.it"]}, finestra: 1, schede: {"tab-1": 5}, attiva: "tab-1", prossimo: 2};
  const r = await m.J._esegui(L, {azione: "navigate", url: "https://www.amazon.it/buy-now?asin=B0X"});
  ok("jarvis: navigate su «buy-now» non apre la pagina", !!r.acquisto_vietato && m.aggiornati.length === 0, r.acquisto_vietato || r);
  const r2 = await m.J._esegui(L, {azione: "navigate", url: "https://www.bancamediolanum.it/"});
  ok("jarvis: navigate su una banca non apre la pagina", !!r2.sito_vietato && m.aggiornati.length === 0, null);
  const r3 = await m.J._esegui(L, {azione: "navigate", url: "https://www.amazon.it/s?k=pastiglie", confermato: false});
  ok("jarvis: navigate normale apre la pagina", !r3.acquisto_vietato && !r3.sito_vietato && m.aggiornati.length === 1, null);

  /* riavvio vecchio (più di 10 minuti): il lavoro rimasto in memoria si cancella, niente ripresa */
  const vecchio = mondo({jarvis_acceso: true, chiave: {origine: "https://scovo.onrender.com", k: "k"},
                         jarvis_lavoro: {c: {id: "abc123", firma: "f", siti: ["subito.it"], ritorno: "/x"}, quando: Date.now() - 3600e3}});
  const out = await vecchio.J.attendi(false);
  ok("jarvis: riavvio vecchio non riprende e pulisce", !out.ripreso && vecchio.negozio.jarvis_lavoro === null, out);
}

(async () => {
  try { await proveMani(); } catch (e) { esiti["mani: avvio"] = {ok: false, info: String(e && e.stack || e)}; }
  try { await proveJarvis(); } catch (e) { esiti["jarvis: avvio"] = {ok: false, info: String(e && e.stack || e)}; }
  console.log(JSON.stringify(esiti));
})();
