/* Prova di tutto il flusso con l'estensione vera caricata in Chromium (Playwright), il gestionale vero e i portali
   finti (server_prova.py già avviato):
     gestionale → "Pubblica" → finestra dei 7 canali (controllo dati) → l'estensione apre 6 schede e compila →
     nessun clic su Pubblica (anche un clic finto viene bloccato) → "Impara" su un campo senza etichetta →
     il commerciante preme Pubblica → link salvati nel gestionale → prezzo cambiato = "Da aggiornare" →
     "Venduta / Togli ovunque" → annunci tolti dai portali finti → seconda auto tolta a mano su un portale →
     "Venduta?" + coda → dopo i 10 minuti l'estensione la toglie dagli altri.
   Uso:  NODE_PATH=$(npm root -g) node estensione_chrome/prove/prova_estensione.js <cartella_screenshot>
   Esce con codice 1 al primo controllo che non torna. */
"use strict";
const {chromium} = require("playwright");
const path = require("path");
const fs = require("fs");

const EXT = path.resolve(__dirname, "..");
const SHOTS = path.resolve(process.argv[2] || path.join(__dirname, "shots"));
const SKOVO = "http://localhost:8811", PORTALI = "http://127.0.0.1:8822";
const NOMI = ["subito", "autoscout24", "facebook", "automobile", "autosupermarket", "mobilede"];
const URL_FINTI = Object.fromEntries(NOMI.map(p => [p, p === "facebook" ? `${PORTALI}/finto/facebook/marketplace/create/vehicle` : `${PORTALI}/finto/${p}/inserisci`]));
fs.mkdirSync(SHOTS, {recursive: true});

let passi = 0;
function ok(cond, msg) {
  if (!cond) { console.error("NO  " + msg); throw new Error(msg); }
  passi++; console.log("OK  " + msg);
}
const pausa = ms => new Promise(r => setTimeout(r, ms));
async function attendi(fn, ms = 20000, ogni = 400) {
  const fine = Date.now() + ms;
  while (Date.now() < fine) { const v = await fn(); if (v) return v; await pausa(ogni); }
  return null;
}
const json = async (pagina, url, opt) => pagina.evaluate(async ([u, o]) => (await fetch(u, o)).json(), [url, opt || {}]);
const pannello = (p, sel) => p.evaluate(s => { const h = document.querySelector("skovo-pannello"); const el = h && h.shadowRoot.querySelector(s); return el ? el.textContent : null; }, sel);

(async () => {
  const ctx = await chromium.launchPersistentContext(path.join(require("os").tmpdir(), "skovo-profilo-" + Date.now()), {
    headless: true, channel: "chromium", viewport: {width: 1280, height: 860}, deviceScaleFactor: 2,
    args: [`--disable-extensions-except=${EXT}`, `--load-extension=${EXT}`, "--no-proxy-server"]});
  /* ondata4-suite: niente internet nelle prove. Ogni richiesta che non va ai due server finti (localhost:8811 e
     127.0.0.1:8822) o all'estensione si blocca e si annota: alla fine dev'essere zero (prima una richiesta andava al
     vero www.autoscout24.it). */
  const fuori = [];
  await ctx.route("**/*", route => {
    const u = new URL(route.request().url());
    if (/^(localhost|127\.0\.0\.1)$/.test(u.hostname) || !/^https?:$/.test(u.protocol)) return route.continue();
    fuori.push(route.request().url().slice(0, 120));
    return route.abort("blockedbyclient");
  });
  const sw = ctx.serviceWorkers()[0] || await ctx.waitForEvent("serviceworker");
  const extId = sw.url().split("/")[2];
  await sw.evaluate(u => chrome.storage.local.set({url_inserimento: u}), URL_FINTI);
  ctx.on("dialog", d => d.accept().catch(() => {}));        // conferme del gestionale ("Segno come venduta?")

  /* ---------- 1. gestionale ---------- */
  const g = await ctx.newPage();
  await g.addInitScript(() => { try { localStorage.setItem("scovo.token", '"prova"'); } catch (e) {} });
  await g.goto(SKOVO + "/gestionale");
  await g.waitForSelector("[data-act=gsc-pubblica]");
  ok(await attendi(() => g.evaluate(() => !!(window.GSC && GSC.stato.ext))), "il gestionale vede l'estensione (ponte postMessage)");
  ok((await g.locator("[data-act=gsc-pubblica]").count()) === 2, "un solo pulsante Pubblica per auto");
  await g.screenshot({path: path.join(SHOTS, "01-gestionale-pulsante-pubblica.png")});

  /* ---------- 2. controllo prima: la Panda ha 2 foto ---------- */
  await g.locator("[data-act=gsc-pubblica]").nth(1).click();
  await g.waitForSelector("#gsc-f");
  ok((await g.locator("#gsc-f [data-canale]").count()) === 7, "finestra Pubblica con 7 canali");
  ok(/almeno 3 foto/.test(await g.locator("#gsc-manca").textContent()) && await g.locator("#gsc-via").isDisabled(),
     "controllo prima: senza 3 foto non si aprono i portali");
  await g.screenshot({path: path.join(SHOTS, "02-pubblica-controllo-dati.png")});
  await g.locator("#gsc-f [data-act=chiudi]").first().click();

  /* ---------- 3. Golf: tutti i portali ---------- */
  await g.locator("[data-act=gsc-pubblica]").first().click();
  await g.waitForSelector("#gsc-f");
  for (const p of NOMI) await g.locator(`#gsc-f input[value=${p}]`).check();
  ok(!(await g.locator("#gsc-via").isDisabled()), "Golf: dati completi, si può pubblicare");
  await g.screenshot({path: path.join(SHOTS, "03-finestra-pubblica.png")});
  const prima = ctx.pages().length;
  await g.locator("#gsc-via").click();
  const schede = await attendi(async () => {
    const pp = ctx.pages().filter(p => p.url().startsWith(PORTALI));
    return pp.length >= 6 ? pp : null;
  }, 60000 * 5, 1000);
  ok(schede && ctx.pages().length - prima >= 6, "l'estensione apre una scheda per portale, una dopo l'altra (6)");
  const perPortale = {};
  for (const p of schede) perPortale[NOMI.find(n => p.url().includes(`/finto/${n}/`))] = p;
  for (const n of NOMI) {
    const p = perPortale[n];
    ok(await attendi(async () => { const t = await pannello(p, "[data-skovo=avviso]"); return t && !/Compilo/.test(t); }, 60000), `${n}: pannello finale in pagina`);
  }
  await perPortale.subito.bringToFront();
  await perPortale.subito.screenshot({path: path.join(SHOTS, "04-pannello-subito.png"), fullPage: true});
  await perPortale.mobilede.screenshot({path: path.join(SHOTS, "04b-pannello-mobilede.png"), fullPage: true});

  /* ---------- 4. campi compilati, foto caricate, nessuna pubblicazione ---------- */
  const attesi = {
    subito: {categoria: "auto", marca: "volkswagen", modello: "golf", anno: "2019", mese: "marzo", carburante: "Diesel", cambio: "Manuale", prezzo: "14900", comune: "Monza"},
    autoscout24: {marca: "Volkswagen", modello: "Golf", anno: "2019", mese: "03", km: "80000", carburante: "diesel", cambio: "manuale", potenza: "85", prezzo: "14900"},
    facebook: {luogo: "Monza", anno: "2019", marca: "Volkswagen", modello: "Golf", km: "80000", prezzo: "14900", carburante: "Diesel"},
    automobile: {marca: "volkswagen", modello: "golf", anno: "2019", km: "80000", carburante: "diesel", cambio: "manuale", prezzo: "14900"},
    autosupermarket: {marca: "volkswagen", modello: "golf", anno: "2019", km: "80000", carburante: "Diesel", cambio: "Manuale", prezzo: "14900"},
    mobilede: {marca: "volkswagen", modello: "golf", mese: "m-rz", anno: "2019", km: "80000", carburante: "diesel", cambio: "schaltgetriebe", potenza: "85", prezzo: "14900"}};
  for (const n of NOMI) {
    const st = await perPortale[n].evaluate(() => window.__stato);
    const sbagliati = Object.entries(attesi[n]).filter(([k, v]) => String(st[k] || "") !== v).map(([k, v]) => `${k}=${st[k]} (atteso ${v})`);
    ok(!sbagliati.length, `${n}: campi compilati ${sbagliati.join(", ")}`);
    ok((st.foto || []).length === 4 && st.foto.every(f => /image\/jpeg/.test(f)), `${n}: 4 foto caricate nel campo file`);
    ok(/Unico proprietario/.test(st.descrizione || "") || n === "mobilede", `${n}: descrizione`);
    ok(!/FZ123AB|FZ 123 AB/i.test(JSON.stringify(st)), `${n}: nessuna targa nel modulo`);
  }
  const de = (await perPortale.mobilede.evaluate(() => window.__stato)).descrizione || "";
  ok(/Erstzulassung|Ausstattung/.test(de), "mobile.de: descrizione in tedesco");
  ok(Object.keys(await json(g, PORTALI + "/finto/stato")).length === 0, "nessun annuncio pubblicato da solo");
  ok((await perPortale.subito.evaluate(() => window.__clic_pubblica)) === 0, "nessun clic su Pubblica durante la compilazione");

  /* un clic finto (script) su Pubblica viene bloccato */
  await perPortale.automobile.evaluate(() => document.getElementById("pubblica").click());
  await pausa(800);
  ok((await perPortale.automobile.evaluate(() => window.__clic_pubblica)) === 1 && Object.keys(await json(g, PORTALI + "/finto/stato")).length === 0,
     "clic sintetico su Pubblica bloccato dall'estensione");

  /* ---------- 5. Impara: Subito ha i km senza etichetta ---------- */
  const s = perPortale.subito;
  ok(/✗/.test(await pannello(s, "ul") || "") && !(await s.evaluate(() => window.__stato.km)), "Subito: km non trovato (✗)");
  await s.evaluate(() => document.querySelector("skovo-pannello").shadowRoot.querySelector('[data-a=impara][data-k=km]').click());
  await s.waitForFunction(() => { const v = document.querySelector("skovo-impara"); return v && v.shadowRoot.querySelector("[data-skovo=impara]"); });
  await s.screenshot({path: path.join(SHOTS, "05-impara.png")});
  await s.locator("#c-km").click();
  ok(await attendi(() => s.evaluate(() => window.__stato.km === "80000")), "Impara: clic sul campo giusto, km compilato");
  const imp = await sw.evaluate(() => chrome.storage.local.get("imparati"));
  ok(imp.imparati && imp.imparati.subito && imp.imparati.subito.km === "#c-km", "Impara: selettore ricordato (chrome.storage.local)");

  /* ---------- 6. il commerciante preme Pubblica in ogni scheda ---------- */
  for (const n of NOMI) {
    const p = perPortale[n];
    await p.bringToFront();
    await p.locator("#pubblica").click();                 // clic vero (della persona): passa
  }
  const pubblicati = await attendi(async () => {
    const d = await json(g, SKOVO + "/api/gestionale");
    const a = d.auto.find(x => x.marca === "Volkswagen");
    return NOMI.every(n => a.canali[n].stato === "pubblicato" && a.canali[n].url) ? a : null;
  }, 60000);
  ok(pubblicati, "dopo il clic del commerciante: pagina di conferma riconosciuta, 6 link salvati nel gestionale");
  ok(pubblicati.canali.google.stato === "automatico", "Google: automatico (feed)");
  ok(Object.values(await json(g, PORTALI + "/finto/stato")).filter(a => a.stato === "online").length === 6, "6 annunci online sui portali finti");
  await perPortale.subito.screenshot({path: path.join(SHOTS, "06-pubblicato-subito.png")});

  /* ---------- 7. pagina Canali, stati nella riga, prezzo cambiato ---------- */
  await g.bringToFront();
  await g.reload();
  await g.waitForSelector("[data-act=gsc-pubblica]");
  await attendi(() => g.evaluate(() => !!(window.GSC && GSC.stato.ext)));
  await g.locator("[data-act=tab][data-v=canali]").click();
  await g.waitForSelector(".gsc-tab");
  ok(/6 pubblicate|1 pubblicate/.test(await g.locator(".gsc-tab").textContent()), "pagina Canali con le auto pubblicate");
  await g.screenshot({path: path.join(SHOTS, "07-pagina-canali.png"), fullPage: true});
  await g.locator("[data-act=tab][data-v=stock]").click();
  const golf = pubblicati.id;
  await json(g, `${SKOVO}/api/gestionale/auto/${golf}`, {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({prezzo: 14500})});
  await g.reload();
  await g.waitForSelector("[data-act=gsc-pubblica]");
  ok(/da aggiornare/i.test(await g.locator(".gsc-riga").first().textContent()), "prezzo cambiato: Da aggiornare con i link");
  await g.screenshot({path: path.join(SHOTS, "08-da-aggiornare.png")});

  /* ---------- 8. Venduta / Togli ovunque ---------- */
  await attendi(() => g.evaluate(() => !!(window.GSC && GSC.stato.ext)));
  await g.locator(`[data-act=gsc-togli][data-id="${golf}"]`).first().click();
  const tolti = await attendi(async () => {
    const d = await json(g, SKOVO + "/api/gestionale");
    const a = d.auto.find(x => x.id === golf);
    return NOMI.every(n => a.canali[n].stato === "tolto") ? a : null;
  }, 180000, 2000);
  const finti = Object.values(await json(g, PORTALI + "/finto/stato"));
  ok(tolti && tolti.stato === "venduta", "Togli ovunque: 6 annunci tolti, stato Tolto nel gestionale, auto venduta");
  ok(finti.filter(a => a.stato === "eliminato" && a.motivo === "venduto").length === 6, "sui portali finti: eliminati con motivo venduto");
  await g.reload();
  await g.waitForSelector(".gs-list");
  await g.locator("[data-act=filtro][data-v=vendute]").click();
  await g.screenshot({path: path.join(SHOTS, "09-tolta-ovunque.png")});

  /* ---------- 9. tolto a mano su UN portale = "Venduta?" e coda per gli altri ---------- */
  const panda = (await json(g, SKOVO + "/api/gestionale")).auto.find(x => x.marca === "Fiat");
  const rit = (await json(g, `${SKOVO}/api/gestionale/auto/${panda.id}/scheda_portale?portali=subito,facebook,autoscout24`)).scheda.ritorno;
  for (const n of ["subito", "facebook", "autoscout24"]) {        // pubblicata (scorciatoia: come dopo il clic del commerciante)
    const r = await json(g, `${PORTALI}/finto/${n === "facebook" ? "facebook/marketplace/create" : n}/pubblica`, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({marca: "Fiat", modello: "Panda", prezzo: "7900"})});
    const link = n === "facebook" ? `${PORTALI}/finto/facebook/marketplace/item/${r.id}` : `${PORTALI}/finto/${n}/annuncio/${r.id}.htm`;
    await json(g, rit.url, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({portale: n, stato: "pubblicato", url: link, firma: rit.firme[n], scade: rit.scade})});
  }
  await g.reload();                                    // il gestionale passa all'estensione gli annunci pubblicati
  await g.waitForSelector("[data-act=gsc-pubblica]");
  await attendi(() => sw.evaluate(async () => Object.keys((await chrome.storage.local.get("annunci")).annunci || {}).length >= 3));
  const fbLink = (await json(g, SKOVO + "/api/gestionale")).auto.find(x => x.id === panda.id).canali.facebook.url;
  const fb = await ctx.newPage();
  await fb.goto(fbLink);
  await pausa(1500);
  await fb.locator("#via").click();                    // il commerciante la segna venduta su Facebook, a mano
  await fb.locator("input[value=venduto]").check();
  await fb.locator("#si").click();
  const inCoda = await attendi(async () => (await json(g, SKOVO + "/api/gestionale")).auto.find(x => x.id === panda.id).togli_in_coda, 20000);
  ok(inCoda, "tolta a mano da Facebook: l'estensione lo vede e il gestionale mette l'auto in coda");
  await g.reload();
  await g.waitForSelector("[data-gsc=coda]");
  ok(/Non era venduta/.test(await g.locator("[data-gsc=coda]").textContent()), "nel gestionale: la tolgo dagli altri tra 10 minuti · Non era venduta");
  await g.screenshot({path: path.join(SHOTS, "10-venduta-coda-10-minuti.png")});
  ok((await json(g, `${SKOVO}/api/gestionale/estensione/coda?k=${encodeURIComponent((await json(g, SKOVO + "/api/gestionale")).estensione.chiave)}`)).annunci.length === 0,
     "prima dei 10 minuti la coda è vuota");
  await json(g, SKOVO + "/prova/anticipa", {method: "POST"});
  await sw.evaluate(() => guardaCoda());              // come chrome.alarms ogni 5 minuti
  const tuttiTolti = await attendi(async () => {
    const a = (await json(g, SKOVO + "/api/gestionale")).auto.find(x => x.id === panda.id);
    return a.canali.subito.stato === "tolto" && a.canali.autoscout24.stato === "tolto" ? a : null;
  }, 120000, 2000);
  ok(tuttiTolti && tuttiTolti.stato === "venduta" && !tuttiTolti.togli_in_coda, "dopo 10 minuti l'estensione la toglie da Subito e AutoScout24: venduta");

  /* ---------- 10. popup ---------- */
  const pop = await ctx.newPage();
  await pop.setViewportSize({width: 392, height: 640});
  await pop.goto(`chrome-extension://${extId}/popup.html`);
  await pop.waitForSelector("#storico li b");
  ok(/Collegata al gestionale: sì/.test(await pop.locator("#stato").textContent()), "popup: collegata al gestionale");
  await pop.screenshot({path: path.join(SHOTS, "11-popup.png"), fullPage: true});

  ok(!fuori.length, "nessuna richiesta verso internet vero" + (fuori.length ? ": " + [...new Set(fuori)].join(", ") : ""));
  console.log(`\nTUTTO OK: ${passi} controlli`);
  await ctx.close();
})().catch(async e => { console.error("ERRORE", e && e.stack || e); process.exit(1); });
