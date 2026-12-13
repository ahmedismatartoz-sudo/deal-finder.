/* Prova di lib/prezzo.js ("aggiorna prezzo sui portali", 12/12) sulle pagine FINTE dei 6 portali (pagine_prezzi/),
   in Chromium con Playwright, senza rete esterna.
   Il service worker è simulato qui: risponde a "lavoro" (portale, prezzo nuovo e di prima, passo), tiene il passo tra
   una pagina e l'altra ("modifica" premuto, "salvato") e raccoglie l'esito. A ogni caricamento della scheda si
   iniettano config.js, lib/ritmo.js, lib/motore.js, lib/prezzo.js come fa background.js (chrome.tabs.onUpdated).
   Si controlla: campo prezzo trovato, prezzo cambiato (stato "alla React" del portale finto), salvataggio verificato,
   nessun clic su Pubblica / Elimina / pulsanti a pagamento, stop con captcha / accesso / annuncio sbagliato / errore.
   Uso: node estensione_chrome/prove/prova_prezzi.js    (esce con 1 se un controllo non torna) */
"use strict";
const {chromium} = require("playwright");
const http = require("http");
const fs = require("fs");
const path = require("path");

const EXT = path.resolve(__dirname, "..");
const PAGINE = path.join(__dirname, "pagine_prezzi");
const SCRIPT = ["config.js", "lib/ritmo.js", "lib/motore.js", "lib/prezzo.js"].map(f => fs.readFileSync(path.join(EXT, f), "utf8"));
/* ondata4-suite: nella pagina la pausa breve è sempre la minima vera (500 ms, caso = 0) invece di 500-1600 ms a caso:
   stesso percorso a ogni giro (niente Math.random) e la prova dura meno. Il ritmo vero si controlla a parte in
   provaRitmo() ("pausa breve nella pagina" tra 500 e 1600). */
SCRIPT.splice(2, 0, "SkovoRitmo.pausaBreve = (function (vera) { return function () { return vera(function () { return 0; }); }; })(SkovoRitmo.pausaBreve);");

const ROTTE = [
  [/^\/finto\/_finto\.js$/, "finto.js"],
  [/^\/finto\/autoscout24\/annunci\//, "autoscout24/annuncio.html"],
  [/^\/finto\/autoscout24\/modifica$/, "autoscout24/modifica.html"],
  [/^\/finto\/subito\/auto\//, "subito/annuncio.html"],
  [/^\/finto\/subito\/gestione\/modifica\//, "subito/modifica.html"],
  [/^\/finto\/subito\/login$/, "subito/login.html"],
  [/^\/finto\/facebook\/marketplace\/item\//, "facebook/annuncio.html"],
  [/^\/finto\/mobilede\/fahrzeuge\//, "mobilede/annuncio.html"],
  [/^\/finto\/mobilede\/inserat\/bearbeiten$/, "mobilede/modifica.html"],
  [/^\/finto\/mobilede\/meine-inserate$/, "mobilede/elenco.html"],
  [/^\/finto\/automobile\/annuncio\//, "automobile/annuncio.html"],
  [/^\/finto\/automobile\/area-privata\/annuncio\/\d+\/modifica$/, "automobile/modifica.html"],
  [/^\/finto\/autosupermarket\/annuncio\//, "autosupermarket/annuncio.html"],
  [/^\/finto\/autosupermarket\/area-riservata\/modifica$/, "autosupermarket/modifica.html"],
];
const server = http.createServer((req, res) => {
  const u = new URL(req.url, "http://127.0.0.1");
  const r = ROTTE.find(([re]) => re.test(u.pathname));
  if (!r) { res.writeHead(404); return res.end("non trovato"); }
  res.writeHead(200, {"Content-Type": r[1].endsWith(".js") ? "text/javascript; charset=utf-8" : "text/html; charset=utf-8"});
  res.end(fs.readFileSync(path.join(PAGINE, r[1])));
});

const ANNUNCI = {
  subito: "/finto/subito/auto/volkswagen-golf-2-0-tdi-monza-123.htm",
  autoscout24: "/finto/autoscout24/annunci/volkswagen-golf-2-0-tdi-123",
  facebook: "/finto/facebook/marketplace/item/123/",
  mobilede: "/finto/mobilede/fahrzeuge/details.html?id=123",
  automobile: "/finto/automobile/annuncio/volkswagen-golf-123",
  autosupermarket: "/finto/autosupermarket/annuncio/volkswagen-golf-123",
};
/* scenari: portale, da dove si parte, prezzo nuovo e di prima, variante della pagina finta, esito atteso */
const CASI = [
  ...Object.keys(ANNUNCI).map(p => ({nome: `${p}: prezzo cambiato`, portale: p, prezzo: 12500, prima: 14000, esito: "aggiornato", finale: 12500})),
  {nome: "autoscout24: si parte dalla pagina di modifica", portale: "autoscout24", url: "/finto/autoscout24/modifica?id=123", prezzo: 13250, prima: 14000, esito: "aggiornato", finale: 13250},
  {nome: "automobile: prezzo che sale", portale: "automobile", prezzo: 15900, prima: 14000, esito: "aggiornato", finale: 15900},
  {nome: "autoscout24: modulo lento", portale: "autoscout24", variante: "lento", prezzo: 12500, prima: 14000, esito: "aggiornato", finale: 12500},
  {nome: "autoscout24: pulsante a pagamento accanto a Salva", portale: "autoscout24", variante: "evidenza", prezzo: 12500, prima: 14000, esito: "aggiornato", finale: 12500},
  {nome: "subito: annuncio già al prezzo nuovo", portale: "subito", p0: 12500, prezzo: 12500, prima: 14000, esito: "aggiornato", finale: 12500},
  {nome: "autoscout24: captcha", portale: "autoscout24", variante: "captcha", prezzo: 12500, prima: 14000, esito: "intervento", motivo: /captcha|robot/i, finale: 14000},
  {nome: "subito: accesso scaduto", portale: "subito", variante: "login", prezzo: 12500, prima: 14000, esito: "intervento", motivo: /entra/i, finale: 14000},
  {nome: "autoscout24: annuncio sbagliato (prezzo diverso nel campo)", portale: "autoscout24", variante: "altro", prezzo: 12500, prima: 14000, esito: "intervento", motivo: /mi aspettavo 14\.000/, finale: 14000},
  {nome: "subito: annuncio sbagliato", portale: "subito", variante: "altro", prezzo: 12500, prima: 14000, esito: "intervento", motivo: /9\.900/, finale: 14000},
  {nome: "autoscout24: il portale non salva", portale: "autoscout24", variante: "errore", prezzo: 12500, prima: 14000, esito: "errore", motivo: /errore/i, finale: 14000},
  {nome: "subito: il portale non salva", portale: "subito", variante: "errore", prezzo: 12500, prima: 14000, esito: "errore", motivo: /errore/i, finale: 14000},
  {nome: "subito: solo «Pubblica», niente «Salva»", portale: "subito", variante: "solo_pubblica", prezzo: 12500, prima: 14000, esito: "intervento", motivo: /Salva/, finale: 14000},
];

let passi = 0, falliti = 0;
function ok(cond, msg) {
  if (cond) { passi++; console.log("OK  " + msg); } else { falliti++; console.error("NO  " + msg); }
}

async function prova(browser, base, caso) {
  const ctx = await browser.newContext();
  const page = await ctx.newPage();
  const sw = {fase: "apri", passi: 0, esiti: [], lavori: 0, modifiche: 0};
  await page.exposeFunction("__skovoSw", msg => {
    if (msg.tipo === "lavoro") {
      sw.lavori++;
      return {ok: true, tipo: "prezzo", portale: caso.portale, url: base + ANNUNCI[caso.portale], prezzo: caso.prezzo,
              prezzo_prima: caso.prima, fase: sw.fase, passi: sw.passi, imparato: null};
    }
    if (msg.tipo === "prezzo_passo") { if (msg.fase === "modifica") sw.passi++; if (msg.fase === "salvato") sw.fase = "salvato"; return {ok: true}; }
    if (msg.tipo === "prezzo_esito") { sw.esiti.push(msg); return {ok: true}; }
    return {ok: false};
  });
  await page.addInitScript(() => {
    window.chrome = {runtime: {lastError: undefined, sendMessage(msg, cb) { window.__skovoSw(msg).then(r => cb && cb(r)); }}};
  });
  // come chrome.tabs.onUpdated (status complete) in background.js: script iniettati a ogni pagina caricata
  page.on("load", async () => {
    try { for (const s of SCRIPT) await page.addScriptTag({content: s}); } catch (e) { /* pagina già cambiata */ }
  });
  const q = new URLSearchParams({p0: String(caso.p0 || caso.prima)});
  if (caso.variante) q.set("v", caso.variante);
  const inizio = caso.url || ANNUNCI[caso.portale];
  await page.goto(base + inizio + (inizio.includes("?") ? "&" : "?") + q);
  const fine = Date.now() + 45000;
  while (!sw.esiti.length && Date.now() < fine) await new Promise(r => setTimeout(r, 200));
  await new Promise(r => setTimeout(r, 1500));          // nessun secondo esito, nessun altro clic dopo
  const e = sw.esiti[0] || {};
  ok(sw.esiti.length === 1, `${caso.nome}: un esito solo (${sw.esiti.length})`);
  ok(e.esito === caso.esito, `${caso.nome}: esito ${caso.esito} (avuto ${e.esito}${e.motivo ? ": " + e.motivo : ""})`);
  if (caso.motivo) ok(caso.motivo.test(e.motivo || ""), `${caso.nome}: motivo chiaro («${e.motivo}»)`);
  if (caso.esito === "aggiornato") ok(e.visto === caso.prezzo, `${caso.nome}: prezzo visto dopo il salvataggio = ${caso.prezzo} (${e.visto})`);
  const st = await page.evaluate(p => ({prezzo: Number(localStorage.getItem("prezzo_" + p)), vietati: Number(localStorage.getItem("vietati") || 0)}), caso.portale);
  ok(st.prezzo === caso.finale, `${caso.nome}: prezzo salvato sul portale finto ${caso.finale} (${st.prezzo})`);
  ok(st.vietati === 0, `${caso.nome}: nessun clic su Pubblica / Elimina / pulsanti a pagamento (${st.vietati})`);
  await ctx.close();
}

/* parti senza pagina: ritmi e lettura dei prezzi (lib/ritmo.js) */
function provaRitmo() {
  const R = require(path.join(EXT, "lib", "ritmo.js"));
  const casi = [["€ 12.500", 12500], ["12.500,00 €", 12500], ["12 500 EUR", 12500], ["12,500", 12500], ["EUR 9.990,-", 9990],
                ["14000", 14000], ["€ 12.500,-", 12500], ["abc", null], ["", null], [null, null], [15900, 15900]];
  for (const [t, n] of casi) ok(R.numeroDa(t) === n, `numeroDa(${JSON.stringify(t)}) = ${n}`);
  ok(JSON.stringify(R.prezziIn("Prezzo precedente 14.000 € ora 12.500 € (3 rate da 99)")) === "[14000,12500]", "prezziIn: due prezzi, niente rate");
  const ore = [["2026-12-12T06:59:00Z", false], ["2026-12-12T07:00:00Z", true], ["2026-12-12T20:59:00Z", true], ["2026-12-12T21:00:00Z", false],
               ["2026-07-12T05:59:00Z", false], ["2026-07-12T06:00:00Z", true], ["2026-07-12T19:59:00Z", true], ["2026-07-12T20:00:00Z", false],
               ["2026-12-12T01:00:00Z", false]];
  for (const [t, si] of ore) ok(R.oraAmmessa(new Date(t)) === si, `oraAmmessa ${t} (ora di Roma) = ${si}`);
  const d = new Date("2026-12-12T10:00:00Z");
  let c = null;
  for (let i = 0; i < 3; i++) c = R.conta(c, "subito", d);
  ok(R.fattiOggi(c, "subito", d) === 3 && !R.tettoRaggiunto(c, "subito", d, 4) && R.tettoRaggiunto(c, "subito", d, 3), "tetto al giorno per portale");
  ok(R.fattiOggi(c, "subito", new Date("2026-12-13T10:00:00Z")) === 0, "il giorno dopo il conto riparte");
  ok(R.fattiOggi(c, "autoscout24", d) === 0, "conti separati per portale");
  ok([0, 0.5, 1].every(x => { const p = R.pausaUmana(() => x); return p >= 45000 && p <= 120000; }), "pausa umana tra 45 e 120 secondi");
  ok([0, 1].every(x => { const p = R.pausaBreve(() => x); return p >= 500 && p <= 1600; }), "pausa breve nella pagina");
  global.self = global;
  eval(fs.readFileSync(path.join(EXT, "config.js"), "utf8"));             // SKOVO
  const S = global.SKOVO;
  ok(R.urlModifica(S.portali.facebook.prezzo, "https://www.facebook.com/marketplace/item/12345/?ref=share") === "https://www.facebook.com/marketplace/edit/?listing_id=12345",
     "Facebook: pagina di modifica dall'id dell'annuncio");
  ok(S.portaleDi(R.urlModifica(S.portali.facebook.prezzo, "https://www.facebook.com/marketplace/item/1/")) === "facebook", "la pagina di modifica resta su Marketplace");
  ok(R.urlModifica(S.portali.subito.prezzo, "https://www.subito.it/auto/golf-1.htm") === null, "Subito: si passa da «Modifica» nell'annuncio");
  ok(Object.values(S.portali).every(p => p.prezzo && p.prezzo.tetto > 0 && p.prezzo.salva.length && p.prezzo.etichette.length), "ogni portale ha le istruzioni per il prezzo");
  ok(Object.values(S.portali).every(p => !p.prezzo.salva.some(w => /pubblica|elimina|paga|evidenza/i.test(w))), "mai «Pubblica», «Elimina» o pagamenti tra le parole per salvare");
}

(async () => {
  provaRitmo();
  await new Promise(r => server.listen(0, "127.0.0.1", r));
  const base = "http://127.0.0.1:" + server.address().port;
  const browser = await chromium.launch();
  try {
    for (const caso of CASI) {
      try { await prova(browser, base, caso); } catch (e) { ok(false, `${caso.nome}: ${e.message}`); }
    }
  } finally {
    await browser.close();
    server.close();
  }
  console.log(`\n${passi} controlli ok, ${falliti} non tornano`);
  process.exit(falliti ? 1 : 0);
})();
