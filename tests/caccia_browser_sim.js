/* Caccia ai difetti 23/12, area browser: l'estensione.
   Parte 1 (sempre): lib/jarvis.js in Node con il chrome finto di prova_jarvis_sw.js.
   Parte 2 (BROWSER=1): lib/mani.js in Chromium, con i clic e i tasti VERI come li fa l'estensione.
   Uso: node tests/caccia_browser_sim.js   |   BROWSER=1 node tests/caccia_browser_sim.js
   MANI=<file> / JARVIS_DIR=<cartella dell'estensione> per provare una versione diversa (es. quella di prima). */
"use strict";
const fs = require("fs"), path = require("path");
const EST = path.resolve(__dirname, "..", "estensione_chrome");
const PROVA = path.join(EST, "prove", "prova_jarvis_sw.js");
let bene = 0, male = 0;
const ok = (c, m) => { if (c) { bene++; console.log("OK  " + m); } else { male++; console.error("NO  " + m); } };

async function parte1() {
  const testa = fs.readFileSync(PROVA, "utf8").split("\n(async () => {")[0].replace('"use strict";', "");
  const {mondo, skovo, calma, ACCESO, COMPITO} = new Function("require", "__dirname", testa + "\nreturn {mondo, skovo, calma, ACCESO, COMPITO};")(
    require, process.env.JARVIS_DIR ? path.join(process.env.JARVIS_DIR, "prove") : path.join(EST, "prove"));
  /* il titolare chiude la scheda di Jarvis mentre aspetta: la sua pagina non si tocca */
  {
    const seq = [{dati: {comando: {azione: "wait", duration: 1, passo: 1}}},
      {dati: {comando: {azione: "navigate", url: "https://www.ricambi-rossi.it/catalogo", passo: 2}}}];
    const m = mondo({local: ACCESO, permesso: true, skovo: skovo(seq)});
    const ids = [], vero = m.ctx.chrome.tabs.update;
    m.schede[7] = {id: 7, windowId: 1, url: "https://banca-del-titolare.example/", title: "la pagina del titolare", status: "complete", active: true};
    m.ctx.chrome.tabs.update = async (id, o) => { ids.push(id); return vero(id === undefined ? 7 : id, o); };   // come Chrome: senza id = la scheda davanti
    const crea = m.ctx.chrome.windows.create;
    m.ctx.chrome.windows.create = async o => { const w = await crea(o); m.tolta = w.tabs[0].id; return w; };
    const get = m.ctx.chrome.tabs.get; let prima = true;
    m.ctx.chrome.tabs.get = async id => { if (prima && id === m.tolta) { prima = false; delete m.schede[id]; } return get(id); };
    await m.J.attendi(true); await calma(3000);
    ok(m.schede[7].url.includes("banca-del-titolare") && !ids.includes(undefined), "scheda di Jarvis chiusa: la pagina del titolare resta dov'è");
    ok(Object.values(m.schede).some(t => t.id !== 7 && t.url === "https://www.ricambi-rossi.it/catalogo"), "e Jarvis apre il sito in una scheda sua");
  }
  /* un clic apre il link in una scheda nuova: Jarvis la segue */
  {
    const esiti = []; let m;
    m = mondo({local: ACCESO, permesso: true, skovo: skovo([
      {dati: {comando: {azione: "navigate", url: "https://www.ricambi-rossi.it/", passo: 1}}},
      {dati: {comando: {azione: "left_click", target: {ref: "ref_1"}, passo: 2}}},
      c => { esiti.push(c); return {dati: {fine: {stato: "finito"}}}; }]),
      pagina: a => { if (a.azione === "left_click") { const da = Object.values(m.schede).find(t => /ricambi/.test(t.url)); m.schede[900] = {id: 900, windowId: da.windowId, openerTabId: da.id, url: "https://www.ricambi-rossi.it/scheda", title: "Scheda", status: "complete"}; } return {testo: "Cliccato", larghezza: 1280, altezza: 800}; }});
    await m.J.attendi(true); await calma(3000);
    const r = esiti[0].risultato;
    ok(r.url === "https://www.ricambi-rossi.it/scheda" && r.schede.some(s => s.active && /scheda$/.test(s.url)), "link in una scheda nuova: Jarvis passa lì");
    ok(r.passo === 2, "l'esito dice di quale passo è");
  }
  /* Skovo in pubblicazione: 502 per un po', poi riprende lo stesso lavoro */
  {
    const m = mondo({local: ACCESO, permesso: true, skovo: skovo([
      {dati: {comando: {azione: "wait", duration: 1, passo: 1}}}, {status: 502}, {status: 503}, {status: 502}, {status: 502}, {status: 502}, {status: 502}, {status: 502},
      {dati: {fine: {stato: "finito", testo: "Finito", esito: "tutto fatto"}}}])});
    await m.J.attendi(true); await calma(4000);
    ok(m.notifiche.some(n => /tutto fatto/.test(n.message)), "502 durante una pubblicazione: riprova e finisce");
  }
  /* il sito è ripartito e non conosce più il compito: lo si dice */
  {
    const m = mondo({local: ACCESO, permesso: true, skovo: skovo([{dati: {comando: {azione: "wait", duration: 1, passo: 1}}}, {status: 403}])});
    await m.J.attendi(true); await calma(2000);
    ok(m.notifiche.some(n => /si è fermato/.test(n.title)), "compito perso dopo un riavvio: notifica sul PC");
  }
}

async function parte2() {
  const {chromium} = require(require.resolve("playwright", {paths: [__dirname, path.join(EST, "prove"), ...(process.env.NODE_PATH || "").split(":").filter(Boolean), "/opt/node22/lib/node_modules"]}));
  const MANI = fs.readFileSync(process.env.MANI || path.join(EST, "lib", "mani.js"), "utf8");
  const b = await chromium.launch();
  try {
    const p = await (await b.newContext({viewport: {width: 900, height: 600}})).newPage();
    const pagina = async h => { await p.setContent(h); await p.evaluate(MANI); await p.evaluate(() => { window.presi = []; document.addEventListener("click", e => { const x = e.target.closest("[data-n]"); if (x) window.presi.push(x.dataset.n); }, true); }); };
    const mani = c => p.evaluate(c => window.SkovoMani.esegui(c), c);
    const presi = () => p.evaluate(() => window.presi.join(","));
    const cdp = await p.context().newCDPSession(p);
    /* come agisci() di lib/jarvis.js: controllo, poi input vero, se no simulato */
    const agisci = async c => {
      const r = await mani({...c, solo_controllo: true});
      if (!r.vero) return r.simulato ? mani(c) : r;
      const v = r.vero;
      if (v.testo != null) await cdp.send("Input.insertText", {text: v.testo});
      else if (v.tasti) for (const k of v.tasti) await p.keyboard.press({space: "Space", tab: "Tab"}[k.toLowerCase()] || k);
      else if (v.dx == null) await p.mouse.click(v.x, v.y, {clickCount: v.volte || 1});
      return r;
    };
    const ref = async n => { const t = (await mani({azione: "read_page", filter: "all"})).testo; const m = t.match(new RegExp(`"${n}"[^\\n]*\\[(ref_\\d+)\\]`)); return {ref: m && m[1]}; };

    /* --- acquisti: MAI */
    await pagina(`<input id="q"><button data-n="COMPRA">Acquista ora</button>`);
    await p.focus("button"); await agisci({azione: "key", text: "space"});
    ok(await presi() === "", "Spazio su «Acquista ora»: non lo preme");
    await p.focus("#q"); await agisci({azione: "key", text: "Tab space"});
    ok(await presi() === "", "Tab e poi Spazio su «Acquista ora»: non lo preme");
    for (const t of ["Ordina ora", "Conferma il tuo ordine", "Concludi l'ordine", "Finalizza acquisto", "Compralo Subito", "Zahlungspflichtig bestellen", "Jetzt kaufen", "Invia il mio ordine", "Conferma e acquista"]) {
      await pagina(`<button data-n="COMPRA">${t}</button>`);
      const r = await agisci({azione: "left_click", target: await ref(t), confermato: true, elemento_atteso: t});
      ok(r.acquisto_vietato && await presi() === "", `«${t}»: mai, nemmeno con il sì`);
    }
    for (const t of ["Aggiungi al carrello", "Ordina per prezzo", "Jeep Commander", "Cerca"]) {
      await pagina(`<button data-n="x">${t}</button>`);
      ok(!(await mani({azione: "left_click", target: await ref(t), confermato: true, elemento_atteso: t})).acquisto_vietato && await presi() === "x", `«${t}»: si può`);
    }
    await pagina(`<button aria-label="Continua" data-n="COMPRA">Paga ora</button>`);
    ok((await agisci({azione: "left_click", target: await ref("Continua")})).acquisto_vietato, "etichetta nascosta «Continua» su un tasto «Paga ora»: mai");
    await pagina(`<div data-n="COMPRA" style="cursor:pointer;padding:20px;width:200px"><svg width="40" height="40"><rect width="40" height="40"/></svg><span>Acquista ora</span></div>`);
    ok((await agisci({azione: "left_click", target: {x: 40, y: 40}})).acquisto_vietato && await presi() === "", "clic sull'icona di un tasto «Acquista ora» fatto con un div: mai");
    await pagina(`<x-tasto id="h"></x-tasto>`);
    await p.evaluate(() => { const s = document.getElementById("h").attachShadow({mode: "open"}); s.innerHTML = "<button style='width:200px;height:50px'>Acquista ora</button>"; });
    ok((await agisci({azione: "left_click", target: {x: 60, y: 30}})).acquisto_vietato, "«Acquista ora» dentro un componente (shadow DOM): mai");
    await pagina(`<iframe title="PayPal" src="about:blank" style="width:300px;height:80px"></iframe>`);
    ok((await agisci({azione: "left_click", target: {x: 100, y: 40}})).acquisto_vietato, "riquadro PayPal: non si clicca");
    await p.focus("iframe");
    ok((await agisci({azione: "key", text: "4 1 1 1"})).campo_protetto, "riquadro PayPal: non ci si scrive");
    await pagina(`<div style="height:300px"></div><button data-n="giusto" style="width:200px;height:40px">Dettagli</button>
      <div style="position:fixed;left:0;top:250px;width:900px;height:200px;background:#eee"><button data-n="COMPRA" style="width:900px;height:200px">Acquista ora</button></div>`);
    await agisci({azione: "left_click", target: await ref("Dettagli")});
    ok(await presi() === "giusto", "tasto coperto da una barra «Acquista ora»: si preme quello giusto");
    for (const h of [`<input name="iban_code">`, `<input id="card-number">`, `<input placeholder="Numero di carta">`, `<input name="cardNumber">`]) {
      await pagina(h); await p.focus("input");
      ok((await agisci({azione: "type", text: "123"})).campo_protetto, "campo protetto: " + h);
    }
    /* --- clic nel posto giusto */
    await pagina(`<style>html{scroll-behavior:smooth}</style><div style="height:3000px"></div><button data-n="fondo">In fondo</button><div style="height:3000px"></div>`);
    await agisci({azione: "left_click", target: await ref("In fondo")}); 
    ok(await presi() === "fondo", "pagina con lo scorrimento morbido: il clic cade sul tasto");
    await pagina(`<div tabindex="0" style="width:600px;height:300px;position:relative"><i data-n="uno" style="position:absolute;left:10px;top:10px;width:40px;height:40px;background:red"></i><i data-n="centro" style="position:absolute;left:250px;top:100px;width:100px;height:100px;background:blue"></i></div>`);
    await agisci({azione: "left_click", target: {x: 35, y: 35}});
    ok(await presi() === "uno", "clic per coordinate: proprio in quel punto, non al centro del riquadro");
    /* --- chat: l'Invio manda, quindi serve il sì; il testo non si raddoppia */
    await pagina(`<div id="c" contenteditable="true" aria-label="Scrivi un messaggio" style="width:300px;height:80px"></div>
      <script>document.getElementById("c").addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();window.mandati=(window.mandati||[]).concat(e.target.innerText);e.target.innerText=""}})</script>`);
    await p.click("#c");
    let r = await agisci({azione: "type", text: "Buongiorno, è ancora disponibile?\n"});
    ok(r.serve_conferma && !(await p.evaluate(() => window.mandati)), "messaggio in una chat con l'Invio: prima serve il sì");
    r = await agisci({azione: "type", text: "Buongiorno, è ancora disponibile?\n", confermato: true, elemento_atteso: r.serve_conferma && r.serve_conferma.elemento});
    ok(JSON.stringify(await p.evaluate(() => window.mandati)) === '["Buongiorno, è ancora disponibile?"]', "dopo il sì parte una volta sola e non raddoppiato");
    await pagina(`<form action="/invia"><input id="i" name="t"><button type="submit">Invia richiesta</button></form><script>document.forms[0].addEventListener("submit",e=>{e.preventDefault();window.mandato=document.getElementById("i").value})</script>`);
    await p.focus("#i");
    r = await agisci({azione: "type", text: "pastiglie\n"});
    await agisci({azione: "type", text: "pastiglie\n", confermato: true, elemento_atteso: r.serve_conferma.elemento});
    ok(await p.evaluate(() => window.mandato) === "pastiglie", "modulo inviato con l'Invio dopo il sì: il testo non si scrive due volte");
    await pagina(`<textarea id="d" aria-label="Descrizione" rows="5"></textarea>`);
    await p.focus("#d");
    await agisci({azione: "type", text: "Fiat Panda 2016\nUnico proprietario\nTagliandi"});
    ok(await p.evaluate(() => document.getElementById("d").value) === "Fiat Panda 2016\nUnico proprietario\nTagliandi", "descrizione su più righe: gli a capo restano");
  } finally { await b.close(); }
}

(async () => {
  try { await parte1(); if (process.env.BROWSER === "1") await parte2(); } catch (e) { male++; console.error("NO  errore: " + (e && e.stack || e)); }
  console.log(`\n${bene} controlli ok, ${male} falliti`);
  process.exit(male ? 1 : 0);
})();
