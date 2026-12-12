/* Prova di lib/jarvis.js (Jarvis nel browser, 1.2.0) nel service worker, in Node con un chrome finto e uno Skovo finto
   (fetch), senza browser e senza rete:
   - spento (Impostazioni) o senza il permesso facoltativo: non chiede compiti a Skovo;
   - acceso: chiede il compito con la chiave, apre una finestra SUA, esegue i comandi e manda gli esiti a /passo;
   - siti: fuori lista o banca = non apre (anche se Skovo sbagliasse), azioni nella pagina solo su siti consentiti,
     indirizzi "delicati" solo dopo il sì;
   - attesa (conferma) = aspetta e richiede, senza eseguire niente; fine = notifica e badge spento;
   - STOP (popup) = avvisa Skovo e al giro dopo manda "fermato"; compito automatico di notte = "fermato";
   - service worker riavviato a metà: riprende con "ripreso" (Skovo non rifà l'ultima azione).
   Uso: node estensione_chrome/prove/prova_jarvis_sw.js */
"use strict";
const vm = require("vm");
const fs = require("fs");
const path = require("path");
const EXT = path.resolve(__dirname, "..");

let passi = 0, falliti = 0;
function ok(cond, msg) { if (cond) { passi++; console.log("OK  " + msg); } else { falliti++; console.error("NO  " + msg); } }
const ORIGINE = "https://scovo.onrender.com";

function mondo(opz) {
  const t0 = Date.parse(opz.ora || "2026-12-12T10:00:00Z");
  const orologio = {t: t0};
  const negozio = {local: {...(opz.local || {})}, session: {}};
  const schede = {}, finestre = {}, aperte = [], iniettati = [], aggiornati = [], richieste = [], notifiche = [], badge = [];
  let prossimo = 500, prossimaFin = 50;
  const area = nome => ({
    async get(k) { const ks = Array.isArray(k) ? k : [k]; const o = {}; for (const x of ks) if (x in negozio[nome]) o[x] = JSON.parse(JSON.stringify(negozio[nome][x])); return o; },
    async set(o) { Object.assign(negozio[nome], JSON.parse(JSON.stringify(o))); }
  });
  const ascoltaUpd = [];
  const chrome = {
    storage: {local: area("local"), session: area("session")},
    permissions: {async contains() { return !!opz.permesso; }},
    runtime: {getURL: p => "chrome-extension://skovo/" + p, sendMessage() {}},
    action: {setBadgeText(o) { badge.push(o.text); }, setBadgeBackgroundColor() {}},
    notifications: {create(id, o) { notifiche.push(o); }},
    windows: {
      async create(o) { aperte.push(o); const w = prossimaFin++; const id = prossimo++; schede[id] = {id, windowId: w, url: o.url, title: "Jarvis", status: "complete", active: true}; finestre[w] = true; return {id: w, tabs: [schede[id]]}; },
      async get(id) { if (!finestre[id]) throw new Error("no"); return {id}; }
    },
    tabs: {
      async get(id) { if (!schede[id]) throw new Error("no tab"); return {...schede[id]}; },
      async update(id, o) { if (o.url) { aggiornati.push(o.url); schede[id].url = o.url; schede[id].title = "Pagina " + o.url; } if (o.active) schede[id].active = true; return schede[id]; },
      async create(o) { const id = prossimo++; schede[id] = {id, windowId: o.windowId, url: o.url, title: "nuova", status: "complete", active: true}; return schede[id]; },
      async remove(id) { delete schede[id]; },
      async query() { return Object.values(schede); },
      async goBack() {}, async goForward() {}, async reload() {},
      async captureVisibleTab() { return "data:image/jpeg;base64,/9j/AAAA"; },
      onUpdated: {addListener: f => ascoltaUpd.push(f), removeListener() {}}
    },
    scripting: {
      async executeScript(x) {
        iniettati.push(x);
        if (x.files) return [];
        if (x.args) return [{result: opz.pagina ? opz.pagina(x.args[0]) : {testo: "fatto nella pagina", larghezza: 1280, altezza: 800}}];
        return [{result: undefined}];
      }
    }
  };
  const VeroDate = Date;
  class DataFinta extends VeroDate {
    constructor(...a) { if (a.length) super(...a); else super(orologio.t); }
    static now() { return orologio.t; }
  }
  const ctx = {
    chrome, console, URL, URLSearchParams, Intl, JSON, Math, Number, String, Array, Object, Promise, Error, RegExp, Set, Map,
    encodeURIComponent, Date: DataFinta, Uint8Array,
    btoa: s => Buffer.from(s, "binary").toString("base64"),
    setTimeout: (fn, ms) => { orologio.t += ms || 0; setImmediate(fn); return 1; },
    clearTimeout() {},
    createImageBitmap: async () => ({width: 1280, height: 800}),
    OffscreenCanvas: class { constructor(w, h) { this.w = w; this.h = h; } getContext() { return {drawImage() {}}; } async convertToBlob() { return {arrayBuffer: async () => new Uint8Array([0xff, 0xd8, 0xff]).buffer}; } },
    async fetch(url, o) {
      if (String(url).startsWith("data:")) return {blob: async () => ({})};
      const corpo = o && o.body ? JSON.parse(o.body) : null;
      richieste.push({url, corpo});
      const r = await opz.skovo(url, corpo, richieste);
      return {ok: (r.status || 200) === 200, status: r.status || 200, json: async () => r.dati || {}};
    }
  };
  ctx.self = ctx;
  vm.createContext(ctx);
  for (const f of ["config.js", "lib/ritmo.js", "lib/jarvis.js"]) vm.runInContext(fs.readFileSync(path.join(EXT, f), "utf8"), ctx, {filename: f});
  // base64() sta in background.js: qui la stessa
  vm.runInContext("function base64(buf){const b=new Uint8Array(buf);let s='';for(let i=0;i<b.length;i++)s+=String.fromCharCode(b[i]);return btoa(s);}", ctx);
  return {ctx, J: ctx.SkovoJarvis, negozio, schede, aperte, iniettati, aggiornati, richieste, notifiche, badge, orologio};
}
const calma = async (n = 400) => { for (let i = 0; i < n; i++) await new Promise(r => setImmediate(r)); };
const ACCESO = {jarvis_acceso: true, chiave: {origine: ORIGINE, k: "1.1999999999." + "a".repeat(32)}};
const COMPITO = {id: "abc123def456", firma: "f".repeat(40), obiettivo: "Ordina le pastiglie", siti: ["ricambi-rossi.it"], automatico: false};

/* Skovo finto: dà il compito una volta, poi una sequenza di risposte a /passo */
function skovo(sequenza, compito) {
  let dato = false, i = 0;
  return async (url, corpo) => {
    if (url.includes("/attendi?")) { if (dato) return {dati: {compito: null}}; dato = true; return {dati: {compito: compito || COMPITO}}; }
    if (url.endsWith("/api/studio/browser/stop")) return {dati: {ok: true, fermati: 1}};
    if (url.endsWith("/api/studio/browser/passo")) {
      if (corpo.fermato) return {dati: {fine: {stato: "fermato", testo: "Fermato", motivo: "STOP"}}};
      const r = sequenza[i++];
      return r ? (typeof r === "function" ? r(corpo) : r) : {dati: {fine: {stato: "finito", testo: "Finito", esito: "fatto"}}};
    }
    return {status: 404};
  };
}

(async () => {
  /* spento / senza permesso: non chiede niente */
  for (const [nome, opz] of [["spento", {local: {...ACCESO, jarvis_acceso: false}, permesso: true}], ["senza permesso", {local: ACCESO, permesso: false}]]) {
    const m = mondo({...opz, skovo: skovo([])});
    const r = await m.J.attendi(false);
    ok(!r.ok && m.richieste.length === 0, `${nome}: nessuna richiesta a Skovo`);
  }

  /* giro completo: comandi, siti, banca, delicato, attesa, fine */
  {
    const esiti = [];
    const seq = [
      {dati: {comando: {azione: "navigate", url: "https://www.ricambi-rossi.it/catalogo", passo: 1}}},
      c => { esiti.push(c); return {dati: {comando: {azione: "navigate", url: "https://evil.example/ruba", passo: 2}}}; },
      c => { esiti.push(c); return {dati: {comando: {azione: "navigate", url: "https://www.intesasanpaolo.com/", passo: 3}}}; },
      c => { esiti.push(c); return {dati: {comando: {azione: "navigate", url: "https://www.ricambi-rossi.it/checkout/pay", delicato: true, passo: 4}}}; },
      c => { esiti.push(c); return {dati: {comando: {azione: "read_page", filter: "interactive", passo: 5}}}; },
      c => { esiti.push(c); return {dati: {attesa: "conferma", riassunto: "Sto per cliccare «Invia ordine»"}}; },
      c => { esiti.push(c); return {dati: {attesa: "conferma", riassunto: "Sto per cliccare «Invia ordine»"}}; },
      c => { esiti.push(c); return {dati: {comando: {azione: "left_click", target: {ref: "ref_3"}, confermato: true, elemento_atteso: "Invia ordine", passo: 6}}}; },
      c => { esiti.push(c); return {dati: {comando: {azione: "screenshot", passo: 7}}}; },
      c => { esiti.push(c); return {dati: {fine: {stato: "finito", testo: "Finito", esito: "Ordine n. 4512 inviato"}}}; },
    ];
    const m = mondo({local: ACCESO, permesso: true, skovo: skovo(seq)});
    const r = await m.J.attendi(true);
    await calma(3000);
    ok(r.ok && r.preso, "acceso: prende il compito");
    ok(m.richieste[0].url.startsWith(ORIGINE + "/api/studio/browser/attendi?k=") && m.richieste[0].url.includes("&v=1.2.0"), "chiede con la chiave e la versione");
    ok(m.aperte.length === 1 && m.aperte[0].url === "chrome-extension://skovo/jarvis.html" && m.aperte[0].focused === false, "apre una finestra sua (senza rubare il fuoco) con la pagina di Jarvis");
    const passiReq = m.richieste.filter(x => x.url.endsWith("/passo"));
    ok(passiReq.every(x => x.corpo.id === COMPITO.id && x.corpo.firma === COMPITO.firma), "ogni passo con la ricevuta del compito");
    ok(m.aggiornati[0] === "https://www.ricambi-rossi.it/catalogo" && esiti[0].risultato.testo === "Pagina aperta.", "navigate su un sito consentito: aperto");
    ok(esiti[0].risultato.schede[0].tab_id === "tab-1" && esiti[0].risultato.schede[0].active === true, "esito con le schede (tab-1 attiva)");
    ok(typeof esiti[0].risultato.mini === "string", "esito con la schermata ridotta per il registro");
    ok(esiti[1].risultato.sito_vietato === true && !m.aggiornati.includes("https://evil.example/ruba"), "sito non consentito: non aperto");
    ok(esiti[2].risultato.sito_vietato === true && !m.aggiornati.some(u => u.includes("intesasanpaolo")), "banca: mai aperta");
    ok(esiti[3].risultato.serve_conferma && !m.aggiornati.some(u => u.includes("checkout")), "indirizzo delicato senza sì: non aperto, chiede conferma");
    ok(esiti[4].risultato.testo === "fatto nella pagina", "read_page eseguito nella pagina (lib/mani.js)");
    ok(m.iniettati.some(x => x.files && x.files.includes("lib/mani.js")), "lib/mani.js iniettato nella scheda di Jarvis");
    ok(m.iniettati.some(x => x.func && String(x.func).includes("FERMA JARVIS")), "riquadro FERMA JARVIS nella pagina");
    ok(Object.keys(esiti[5]).filter(k => !["id", "firma"].includes(k)).length === 0 && Object.keys(esiti[6]).filter(k => !["id", "firma"].includes(k)).length === 0,
       "durante l'attesa della conferma richiede senza eseguire niente");
    const clic = m.iniettati.filter(x => x.args && x.args[0].azione === "left_click");
    ok(clic.length === 1 && clic[0].args[0].confermato === true && clic[0].args[0].elemento_atteso === "Invia ordine", "dopo il sì il clic arriva alla pagina con l'elemento atteso");
    ok(typeof esiti[8].risultato.immagine === "string" && /Schermata 1280x800/.test(esiti[8].risultato.testo), "screenshot alla misura della pagina");
    ok(m.notifiche.some(n => /Jarvis/.test(n.title) && /4512/.test(n.message)), "fine: notifica con l'esito");
    ok(m.notifiche.some(n => /aspetta il tuo sì/.test(n.title)), "attesa conferma: notifica una volta");
    ok(m.badge[m.badge.length - 1] === "" && m.badge.includes("J") && m.badge.includes("?"), "badge J mentre lavora, ? in attesa, spento alla fine");
    ok(m.negozio.local.jarvis_lavoro === null && m.negozio.local.jarvis_stato === null, "lavoro chiuso nella memoria");
    ok((m.negozio.local.jarvis_registro || []).length >= 2, "registro per il popup");
  }

  /* pagina di un sito non consentito: niente azioni nella pagina */
  {
    const esiti = [];
    const m = mondo({local: ACCESO, permesso: true, skovo: skovo([
      {dati: {comando: {azione: "left_click", target: {ref: "ref_1"}}}},
      c => { esiti.push(c); return {dati: {fine: {stato: "finito"}}}; }])});
    await m.J.attendi(true);
    await calma(1500);
    ok(esiti[0].risultato.errore && !m.iniettati.some(x => x.args), "finestra vuota (non un sito consentito): nessuna azione nella pagina");
  }

  /* STOP dal popup */
  {
    let mondoRef;
    const seq = [{dati: {comando: {azione: "wait", duration: 1}}},
                 c => { mondoRef.J.ferma("popup"); return {dati: {comando: {azione: "wait", duration: 1}}}; }];
    const m = mondo({local: ACCESO, permesso: true, skovo: skovo(seq)});
    mondoRef = m;
    await m.J.attendi(true);
    await calma(1500);
    ok(m.richieste.some(x => x.url.endsWith("/stop") && x.corpo.id === COMPITO.id), "STOP: Skovo avvisato subito");
    ok(m.richieste.some(x => x.url.endsWith("/passo") && x.corpo.fermato === true), "STOP: al giro dopo manda «fermato»");
    ok(m.negozio.local.jarvis_lavoro === null, "STOP: lavoro chiuso");
  }

  /* compito automatico di notte */
  {
    const m = mondo({local: ACCESO, permesso: true, ora: "2026-12-12T22:30:00Z", skovo: skovo([{dati: {comando: {azione: "wait"}}}], {...COMPITO, automatico: true})});
    await m.J.attendi(true);
    await calma(800);
    const p = m.richieste.filter(x => x.url.endsWith("/passo"));
    ok(p.length && p[0].corpo.fermato === true, "compito automatico dalle 22 alle 8: fermato subito");
  }

  /* service worker riavviato a metà */
  {
    const m = mondo({local: {...ACCESO, jarvis_lavoro: {c: {...COMPITO, ritorno: "/api/studio/browser/passo"}, origine: ORIGINE, finestra: 7, schede: {"tab-1": 9}, quando: Date.parse("2026-12-12T09:58:00Z")}},
                     permesso: true, skovo: skovo([])});
    const r = await m.J.attendi(false);
    await calma(800);
    ok(r.ripreso === true && m.richieste.find(x => x.url.endsWith("/passo")).corpo.ripreso === true, "ripresa dopo un riavvio: «ripreso», niente azione rifatta");
    ok(!m.richieste.some(x => x.url.includes("/attendi")), "ripresa: non prende un compito nuovo");
  }

  /* regole dei siti (stesse del server) */
  {
    const m = mondo({local: ACCESO, permesso: true, skovo: skovo([])});
    const A = m.J.ammesso;
    ok(A("https://shop.ricambi-rossi.it/x", ["ricambi-rossi.it"]) && !A("https://ricambi-rossi.it.evil.com", ["ricambi-rossi.it"]), "sottodomini sì, domini finti no");
    ok(!A("javascript:alert(1)", ["ricambi-rossi.it"]) && !A("file:///etc/passwd", ["ricambi-rossi.it"]), "solo http e https");
    ok(!A("https://www.paypal.com", ["paypal.com"]) && !A("https://ing.it", ["ing.it"]) && A("https://ing-ricambi.it", ["ing-ricambi.it"]), "banche e pagamenti mai");
  }
  console.log(`\n${passi} controlli ok, ${falliti} falliti`);
  process.exit(falliti ? 1 : 0);
})().catch(e => { console.error("NO  errore: " + (e && e.stack || e)); process.exit(1); });
