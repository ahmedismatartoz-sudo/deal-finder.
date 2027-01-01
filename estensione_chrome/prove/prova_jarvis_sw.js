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
  const eventi = [], schede = {}, finestre = {}, aperte = [], iniettati = [], aggiornati = [], richieste = [], notifiche = [], badge = [], cdp = [];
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
    ...(opz.debugger ? {debugger: {
      async attach(t) { if (opz.debugger === "no") throw new Error("Another debugger is already attached"); cdp.push({attach: t.tabId}); },
      async detach(t) { cdp.push({detach: t.tabId}); },
      async sendCommand(t, metodo, p) { cdp.push({metodo, p}); return {}; },
      onDetach: {addListener() {}}, onEvent: {addListener: f => eventi.push(f), removeListener() {}}}} : {}),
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
      return {ok: (r.status || 200) === 200, status: r.status || 200, json: async () => r.dati || {},
              arrayBuffer: async () => (r.byte || new Uint8Array(0)).buffer};
    }
  };
  ctx.self = ctx;
  vm.createContext(ctx);
  for (const f of ["config.js", "lib/ritmo.js", "lib/jarvis.js"]) vm.runInContext(fs.readFileSync(path.join(EXT, f), "utf8"), ctx, {filename: f});
  // base64() sta in background.js: qui la stessa
  vm.runInContext("function base64(buf){const b=new Uint8Array(buf);let s='';for(let i=0;i<b.length;i++)s+=String.fromCharCode(b[i]);return btoa(s);}", ctx);
  return {ctx, cdp, eventi, J: ctx.SkovoJarvis, negozio, schede, aperte, iniettati, aggiornati, richieste, notifiche, badge, orologio};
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
  /* 1.4.0: spento / senza permesso: solo un battito (j=0 / p=0, attesa 0), MAI un compito (anche se Skovo ne offrisse uno) */
  for (const [nome, opz, q] of [["spento", {local: {...ACCESO, jarvis_acceso: false}, permesso: true}, "&j=0&p=1"],
                                ["senza permesso", {local: ACCESO, permesso: false}, "&j=1&p=0"]]) {
    const m = mondo({...opz, skovo: skovo([])});
    const r = await m.J.attendi(false);
    await calma(200);
    ok(!r.ok && m.richieste.length === 1 && m.richieste[0].url.includes("&t=0" + q), `${nome}: solo il battito a Skovo (${q})`);
    ok(m.aperte.length === 0 && !m.richieste.some(x => x.url.endsWith("/passo")), `${nome}: nessun compito preso, nessuna finestra`);
    const r2 = await m.J.attendi(false);
    ok(!r2.ok && m.richieste.length === 1, `${nome}: il battito al massimo ogni 2 minuti`);
    ok(nome === "spento" ? /non è acceso/.test(r.errore) && r.permesso === true : r.permesso === false && /Consenti/.test(r.errore), `${nome}: dice cosa manca`);
  }
  /* 1.4.0: acceso DI DEFAULT (nessuna impostazione salvata) */
  {
    const m = mondo({local: {chiave: ACCESO.chiave}, permesso: true, skovo: skovo([])});
    const r = await m.J.attendi(false);
    ok(r.ok && m.richieste[0].url.includes("&j=1&p=1"), "acceso di default: chiede i compiti senza che nessuno lo accenda");
  }
  /* 1.4.0: senza chiave (mai entrati in Skovo in questo Chrome): nessuna richiesta, frase giusta */
  {
    const m = mondo({local: {}, permesso: true, skovo: skovo([])});
    const r = await m.J.attendi(false);
    ok(!r.ok && m.richieste.length === 0 && /Entra in Skovo/.test(r.errore), "senza chiave: nessuna richiesta, «Entra in Skovo»");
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
    ok(m.richieste[0].url.startsWith(ORIGINE + "/api/studio/browser/attendi?k=") && m.richieste[0].url.includes("&v=" + m.ctx.SKOVO.versione) && m.richieste[0].url.includes("&j=1&p=1"), "chiede con la chiave e la versione");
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

  /* 1.4.3: file_upload: il file si scarica SOLO da Skovo (indirizzo firmato del compito) e arriva alla pagina a pezzi;
     un indirizzo diverso non si scarica; la pausa tra due messaggi non chiede niente al titolare */
  {
    const esiti = [];
    const DOC = "/api/studio/browser/documento/abc123def456/doc_1?f=" + "a".repeat(40);
    const COMP = {...COMPITO, siti: ["*"]};
    const seq = [
      {dati: {comando: {azione: "navigate", url: "https://www.instagram.com/", passo: 1}}},
      c => { esiti.push(c); return {dati: {comando: {azione: "file_upload", target: {ref: "ref_4"}, passo: 2,
                                                     file: [{url: DOC, nome: "golf.mp4", tipo: "video/mp4", byte: 5}]}}}; },
      c => { esiti.push(c); return {dati: {comando: {azione: "file_upload", target: {ref: "ref_4"}, passo: 3,
                                                     file: [{url: "https://evil.example/x.mp4", nome: "x.mp4"}]}}}; },
      c => { esiti.push(c); return {dati: {attesa: "occupato", pausa: 30}}; },
      c => { esiti.push(c); return {dati: {fine: {stato: "finito", testo: "Finito", esito: "Reel pubblicato"}}}; },
    ];
    const sk = skovo(seq, COMP);
    const m = mondo({local: ACCESO, permesso: true, pagina: a => ({testo: "caricato " + (a.file || []).map(f => f.nome + ":" + f.pezzi).join(","), larghezza: 1280, altezza: 800}),
                     skovo: async (url, corpo, req) => url.startsWith(ORIGINE + "/api/studio/browser/documento/") ? {byte: new Uint8Array([1, 2, 3, 4, 5])} : sk(url, corpo, req)});
    await m.J.attendi(true);
    await calma(3000);
    ok(m.richieste.some(x => x.url === ORIGINE + DOC), "file_upload: il file si scarica da Skovo (indirizzo firmato, stessa origine)");
    const pezzi = m.iniettati.filter(x => x.func && String(x.func).includes("pezzo"));
    ok(pezzi.length === 1 && pezzi[0].args[0] === "c2_0" && pezzi[0].args[1] === 0 && pezzi[0].args[2] === Buffer.from([1, 2, 3, 4, 5]).toString("base64"),
       "file_upload: il file arriva alla pagina in pezzi base64");
    ok(/caricato golf\.mp4:1/.test(esiti[1].risultato.testo || ""), "file_upload: la pagina riceve il comando con il file pronto");
    ok(esiti[2].risultato.errore && !m.richieste.some(x => x.url.includes("evil.example")), "file_upload: un indirizzo che non è di Skovo non si scarica");
    ok(!m.notifiche.some(n => /bisogno di te|aspetta il tuo sì/.test(n.title)), "pausa tra due messaggi: nessuna notifica al titolare");
    ok(m.negozio.local.jarvis_stato === null && m.notifiche.some(n => /Reel pubblicato/.test(n.message)), "fine dopo la pausa");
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
    const ordine = m.richieste.map(x => x.url.includes("/attendi") ? "a" : "p").join("");
    ok(/^p+a/.test(ordine), "ripresa: prima finisce il suo, poi chiede subito il prossimo (1.4.8); non prende un compito nuovo");
  }

  /* 1.4.0: clic e tasti VERI con chrome.debugger, dopo i controlli di mani.js */
  {
    const esiti = [];
    const pagina = c => {
      if (!c.solo_controllo) return {testo: "simulato", larghezza: 1280, altezza: 800};
      if (c.target && c.target.ref === "ref_buy") return {acquisto_vietato: {elemento: "Acquista ora"}};
      if (c.target && c.target.ref === "ref_inv") return {serve_conferma: {elemento: "Invia ordine"}};
      if (c.azione === "type") return {vero: {testo: c.text}, testo: "Scritto"};
      if (c.azione === "key") return {vero: {tasti: [c.text], volte: 1}, testo: "Premuto"};
      if (c.azione === "scroll") return {vero: {x: 640, y: 400, dx: 0, dy: 360}, testo: "Scorsa"};
      return {vero: {x: 100, y: 200, volte: c.azione === "double_click" ? 2 : 1}, testo: "Cliccato"};
    };
    const seq = [
      {dati: {comando: {azione: "navigate", url: "https://www.ricambi-rossi.it/catalogo", passo: 1}}},
      c => { esiti.push(c); return {dati: {comando: {azione: "left_click", target: {ref: "ref_1"}, passo: 2}}}; },
      c => { esiti.push(c); return {dati: {comando: {azione: "left_click", target: {ref: "ref_buy"}, passo: 3}}}; },
      c => { esiti.push(c); return {dati: {comando: {azione: "left_click", target: {ref: "ref_inv"}, passo: 4}}}; },
      c => { esiti.push(c); return {dati: {comando: {azione: "type", text: "pastiglie panda", passo: 5}}}; },
      c => { esiti.push(c); return {dati: {comando: {azione: "key", text: "Tab", passo: 6}}}; },
      c => { esiti.push(c); return {dati: {comando: {azione: "scroll", direzione: "down", passo: 7}}}; },
      c => { esiti.push(c); return {dati: {fine: {stato: "finito", testo: "Finito"}}}; }];
    const m = mondo({local: ACCESO, permesso: true, debugger: "ok", pagina, skovo: skovo(seq)});
    await m.J.attendi(true);
    await calma(3000);
    const metodi = m.cdp.filter(x => x.metodo).map(x => x.metodo + ":" + (x.p.type || ""));
    ok(m.cdp.some(x => x.attach) && esiti[1].risultato.clic_veri === true, "clic veri: chrome.debugger attaccato alla scheda di Jarvis");
    ok(metodi.includes("Input.dispatchMouseEvent:mousePressed") && metodi.includes("Input.dispatchMouseEvent:mouseReleased"), "clic: mousePressed/mouseReleased di Chrome (isTrusted)");
    const press = m.cdp.filter(x => x.metodo === "Input.dispatchMouseEvent" && x.p.type === "mousePressed");
    ok(press.length === 1 && press[0].p.x === 100 && press[0].p.y === 200, "un solo clic vero, nel punto trovato da mani.js");
    ok(esiti[2].risultato.acquisto_vietato && esiti[3].risultato.serve_conferma, "acquisto: vietato; invio ordine: chiede il sì");
    ok(press.length === 1, "acquisto vietato o conferma: Chrome non riceve NESSUN clic");
    ok(m.cdp.some(x => x.metodo === "Input.insertText" && x.p.text === "pastiglie panda"), "testo scritto da Chrome (insertText)");
    ok(m.cdp.some(x => x.metodo === "Input.dispatchKeyEvent" && x.p.key === "Tab"), "tasto vero (dispatchKeyEvent)");
    ok(m.cdp.some(x => x.metodo === "Input.dispatchMouseEvent" && x.p.type === "mouseWheel" && x.p.deltaY === 360), "scorrimento vero (mouseWheel)");
    ok(m.cdp.some(x => x.detach), "fine compito: debugger staccato");
    ok(!m.iniettati.some(x => x.args && !x.args[0].solo_controllo && ["left_click", "type", "key", "scroll"].includes(x.args[0].azione)), "con i clic veri niente eventi simulati");
  }
  /* 1.4.0: attacco non riuscito (altro debugger): si ripiega sugli eventi simulati di mani.js */
  {
    const esiti = [];
    const m = mondo({local: ACCESO, permesso: true, debugger: "no", skovo: skovo([
      {dati: {comando: {azione: "navigate", url: "https://www.ricambi-rossi.it/catalogo", passo: 1}}},
      c => { esiti.push(c); return {dati: {comando: {azione: "left_click", target: {ref: "ref_1"}, passo: 2}}}; },
      c => { esiti.push(c); return {dati: {fine: {stato: "finito"}}}; }])});
    await m.J.attendi(true);
    await calma(2000);
    ok(esiti[1].risultato.testo === "fatto nella pagina" && !esiti[1].risultato.clic_veri && !m.cdp.some(x => x.metodo), "debugger non disponibile: clic simulato come prima");
  }
  /* 1.4.8: le finestrelle del sito non fermano Jarvis: avviso chiuso e riferito, domanda con «OK» solo dopo il sì, mai se parla di soldi */
  {
    const esiti = [], clic = (passo, piu) => c => { if (c.risultato) esiti.push(c.risultato); return {dati: {comando: {azione: "left_click", target: {ref: "ref_1"}, passo, ...(piu || {})}}}; };
    const dialoghi = [["alert", "Ricordati il bollo"], ["confirm", "Archiviare la scheda?"], ["confirm", "Archiviare la scheda?"], ["confirm", "Confermi l'acquisto?"]];
    let n = 0, m;
    const pagina = c => {
      if (!c.solo_controllo) return {testo: "", larghezza: 1280, altezza: 800};
      const [type, message] = dialoghi[n++];
      m.eventi.forEach(f => f({tabId: m.cdp.find(x => x.attach).attach}, "Page.javascriptDialogOpening", {type, message}));
      return {vero: {x: 1, y: 1, volte: 1}, testo: "Cliccato."};
    };
    m = mondo({local: ACCESO, permesso: true, debugger: "ok", pagina, skovo: skovo([
      {dati: {comando: {azione: "navigate", url: "https://www.ricambi-rossi.it/", passo: 1}}}, clic(2), clic(3), clic(4, {confermato: true, elemento_atteso: "x"}), clic(5, {confermato: true, elemento_atteso: "x"}),
      c => { esiti.push(c.risultato); return {dati: {fine: {stato: "finito"}}}; }])});
    await m.J.attendi(true);
    await calma(3000);
    const risposte = m.cdp.filter(x => x.metodo === "Page.handleJavaScriptDialog").map(x => x.p.accept).join();
    ok(risposte === "true,false,true,false", "finestre del sito: avviso chiuso, domanda «no» senza sì, «OK» con il sì, mai sull'acquisto (" + risposte + ")");
    ok(/Ricordati il bollo/.test(esiti[1].testo), "l'avviso del sito arriva a Jarvis");
    ok(esiti[2].serve_conferma.finestra && /Archiviare la scheda/.test(esiti[2].serve_conferma.elemento) && /ho detto OK/.test(esiti[3].testo) && esiti[4].acquisto_vietato, "domanda del sito: si chiede al titolare; acquisto: vietato anche con il sì");
  }
  /* 1.4.0: STOP stacca il debugger */
  {
    let ref;
    const m = mondo({local: ACCESO, permesso: true, debugger: "ok", pagina: c => c.solo_controllo ? {vero: {x: 1, y: 1, volte: 1}} : {testo: "x"},
      skovo: skovo([{dati: {comando: {azione: "navigate", url: "https://www.ricambi-rossi.it/", passo: 1}}},
                    () => ({dati: {comando: {azione: "left_click", target: {ref: "ref_1"}, passo: 2}}}),
                    () => { ref.J.ferma("popup"); return {dati: {comando: {azione: "wait", duration: 1}}}; }])});
    ref = m;
    await m.J.attendi(true);
    await calma(2000);
    ok(m.cdp.some(x => x.detach) && m.J._attaccate.size === 0, "STOP: debugger staccato subito");
  }

  /* regole dei siti (stesse del server) */
  {
    const m = mondo({local: ACCESO, permesso: true, skovo: skovo([])});
    const A = m.J.ammesso;
    ok(A("https://shop.ricambi-rossi.it/x", ["ricambi-rossi.it"]) && !A("https://ricambi-rossi.it.evil.com", ["ricambi-rossi.it"]), "sottodomini sì, domini finti no");
    ok(!A("javascript:alert(1)", ["ricambi-rossi.it"]) && !A("file:///etc/passwd", ["ricambi-rossi.it"]), "solo http e https");
    ok(!A("https://www.paypal.com", ["paypal.com"]) && !A("https://ing.it", ["ing.it"]) && A("https://ing-ricambi.it", ["ing-ricambi.it"]), "banche e pagamenti mai");
    ok(A("https://www.amazon.it/x", ["*"]) && A("https://ricambi.example/", ["*"]), "«tutti i siti» (*): qualsiasi sito normale");
    ok(!A("https://www.paypal.com", ["*"]) && !A("https://www.intesasanpaolo.com", ["*"]) && !A("https://ing.it", ["*"]), "«tutti i siti» (*): banche e pagamenti mai");
    ok(!A("javascript:alert(1)", ["*"]) && !A("http://localhost/x", ["*"]) && !A("chrome://settings", ["*"]), "«tutti i siti» (*): solo http/https, mai localhost");
  }
  console.log(`\n${passi} controlli ok, ${falliti} falliti`);
  process.exit(falliti ? 1 : 0);
})().catch(e => { console.error("NO  errore: " + (e && e.stack || e)); process.exit(1); });
