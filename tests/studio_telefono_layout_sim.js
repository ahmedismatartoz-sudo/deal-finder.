/* Skovo Studio sul telefono (iPhone 390x844): il giro che fa il titolare, con le API finte di studio_q8_sim.js.
   Uso: node tests/studio_telefono_layout_sim.js <risultati.json> [cartella_screenshot]   (--elenco: solo i nomi)
   Giro: Oggi -> domanda a voce (voce dal vivo finta) -> risposta -> chat -> messaggio scritto -> su e giù ->
   scheda nascosta e di nuovo visibile -> ricarica. A ogni passo: niente sopra l'intestazione, le schede «Fai subito»
   si toccano, nessun velo rimasto sullo schermo, pagina non vuota, niente scorrimento di lato. */
"use strict";
const fs = require("fs");
const path = require("path");
const Module = require("module");

const Q8 = path.join(__dirname, "studio_q8_sim.js");
const sorgente = fs.readFileSync(Q8, "utf8").split("/* ---------------------------------------------------------------- esecuzione */")[0]
  + "\nmodule.exports = {apri, calma, vero2, reqs, controlliFinali, VP, BASE, STATICO};\n";
const mq = new Module(Q8, module); mq.filename = Q8; mq.paths = Module._nodeModulePaths(__dirname);
const argv = process.argv; process.argv = [argv[0], Q8, "--modulo"];
mq._compile(sorgente, Q8);
process.argv = argv;
const {apri, calma, vero2, reqs, controlliFinali, VP, BASE, STATICO} = mq.exports;
const pw = require("playwright");
/* TEL_BROWSER=webkit: lo stesso giro nel motore di Safari (il telefono del titolare è un iPhone) */
const MOTORE = pw[process.env.TEL_BROWSER || "chromium"] || pw.chromium;

const OUT = process.argv[2] || "-";
const FOTO = process.argv[3] || "";
const SOLO = process.env.TEL_SOLO || "";
/* schermo dell'iPhone 13/14 (390x844) e un computer; un pixel per punto: gli screenshot restano leggibili */
const UA_IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1";
VP.iphone = {viewport: {width: 390, height: 844}, isMobile: true, hasTouch: true, deviceScaleFactor: 1, userAgent: UA_IPHONE};
VP.pc1280 = {viewport: {width: 1280, height: 800}, deviceScaleFactor: 1};
/* i moduli che il server vero aggiunge alla pagina (studio_moduli.script()) */
const MODULI = ["studio_prezzi.js", "studio_posta.js", "studio_notifiche.js", "studio_crm.js", "studio_video.js", "studio_officina.js",
  "studio_passaggi.js", "studio_auto.js", "studio_portali.js", "studio_browser.js", "studio_conti.js", "studio_su_misura.js",
  "studio_tutto.js", "studio_social.js", "studio_sito.js", "studio_permuta.js", "studio_b2b.js", "studio_chat.js",
  "studio_proattivo.js", "studio_assistente.js", "studio_planner.js", "studio_inbox.js"].filter(m => fs.existsSync(path.join(STATICO, m)));
const conModuli = html => html.replace("</head>", MODULI.map(m => `<script src="/static/scovo/${m}?v=q8" defer></script>`).join("") + "</head>");
const LUNGA = "Hai tre lavori aperti: la Panda di Rossi è in lavorazione da ieri, la Golf di Bianchi è pronta e va avvisata, " +
  "la terza scheda aspetta le pastiglie che arrivano domani mattina. In magazzino mancano due filtri olio e una batteria, " +
  "e la 500 in vendita è ferma da 75 giorni: ti conviene abbassarla un po'. Oggi alle 15 hai il tagliando della Panda.";
const OVER = {
  "/api/studio/voce-live/stato": {json: {permesso: true, chiave: true, attiva: true, voce: "marin", velocita: 1, tono: "amico", voci: [], toni: []}},
  "/api/studio/chat": {json: {conversazioni: []}},
};
OVER["/api/studio/voce-live/sessione"] = {json: {chiave: "ek_prova", modello: "gpt-realtime"}};

/* la voce dal vivo senza OpenAI: connessione finta, gli eventi li manda la prova (come farebbe il modello) */
function initVoceLive() {
  class PC {
    constructor() { window.__pc = this; this.connectionState = "connected"; }
    addTrack() {}
    createDataChannel() { const dc = {readyState: "open", inviati: [], send(m) { this.inviati.push(JSON.parse(m)); }, close() { this.readyState = "closed"; }};
      this.dc = dc; setTimeout(() => dc.onopen && dc.onopen(), 10); return dc; }
    async createOffer() { return {type: "offer", sdp: "v=0"}; }
    async setLocalDescription() {}
    async setRemoteDescription() {}
    close() { this.connectionState = "closed"; }
  }
  window.RTCPeerConnection = PC;
}

async function apriT(browser, opt) {
  const h = await apri(browser, {vp: "iphone", html: conModuli, ...opt, over: {...OVER, ...(opt.over || {})}, nonAprire: true});
  await h.ctx.addInitScript(initVoceLive);
  h.phone = (opt.vp || "iphone") === "iphone";
  h.query = opt.query || "";
  await h.page.goto(BASE + "/studio" + h.query, {waitUntil: "domcontentloaded"});
  await calma(h); await h.page.waitForTimeout(300);
  h.n = 0;
  return h;
}
const vero = (c, m) => { if (!c) throw new Error(m); };
async function foto(h, nome) {
  if (!FOTO) return;
  h.n++; await h.page.waitForTimeout(350);
  await h.page.screenshot({path: path.join(FOTO, `${h.nomeScenario}_${String(h.n).padStart(2, "0")}_${nome}.png`)});
}
/* una domanda detta alla voce dal vivo: il modello «sente», chiama chiedi_a_jarvis, Studio mostra la risposta */
async function dici(h, frase) {
  if (!await h.page.evaluate(() => window.VoceLive.attiva())) {
    await h.page.evaluate(() => { const o = document.getElementById("st-orb"); o.scrollIntoView({block: "center"}); });
    await h.page.locator("#st-orb").tap();
    await vero2(() => h.page.evaluate(() => window.VoceLive.attiva() && !!window.__pc && !!window.__pc.dc), async () => "la voce dal vivo non parte toccando il cerchio");
  }
  const prima = reqs(h, /\/chiedi$/).length;
  await h.page.evaluate(f => { const dc = window.__pc.dc, ev = m => dc.onmessage({data: JSON.stringify(m)});
    ev({type: "input_audio_buffer.speech_started"});
    ev({type: "conversation.item.input_audio_transcription.completed", transcript: f});
    ev({type: "response.done", response: {output: [{type: "function_call", name: "chiedi_a_jarvis", call_id: "c" + Date.now(), arguments: JSON.stringify({richiesta: f})}]}}); }, frase);
  await vero2(async () => reqs(h, /\/chiedi$/).length > prima, async () => "la domanda a voce non arriva a Jarvis");
  await vero2(() => h.page.evaluate(() => (window.__pc.dc.inviati || []).some(m => m.type === "conversation.item.create" && m.item && m.item.type === "function_call_output")),
    async () => "la risposta di Jarvis non torna alla voce");
  await h.page.waitForTimeout(900);            /* disegno della risposta e chiusura di una scena rimasta in attesa (600 ms) */
}
const zitto = h => h.page.evaluate(() => { if (window.VoceLive.attiva()) window.VoceLive.ferma(); });

/* i controlli di ogni passo: quello che il titolare ha visto rompersi sul telefono */
async function passo(h, nome, opt = {}) {
  await h.page.waitForTimeout(opt.attesa ?? 450);
  await foto(h, nome);
  const c = await h.page.evaluate(() => {
    const de = document.documentElement, top = document.querySelector(".st-top"), main = document.querySelector(".st-main");
    const r = e => e.getBoundingClientRect();
    const vede = e => { const s = getComputedStyle(e), b = r(e); return s.display !== "none" && s.visibility !== "hidden" && b.width > 1 && b.height > 1; };
    const tb = r(top), ch = document.getElementById("ch"), chSu = !!ch && !ch.hidden, dlg = !!document.querySelector("dialog[open]");
    /* intestazione: una riga sola, piena (niente che si veda attraverso), niente sopra */
    const pezzi = [...top.children].filter(e => vede(e) && !e.matches("#pg-cerca,.sx-pop,.pg-esiti")).map(e => ({n: e.id || e.className, t: Math.round(r(e).top), b: Math.round(r(e).bottom)}));
    const sopra = new Set();
    if (!dlg && !chSu) for (let x = 6; x < innerWidth; x += 24) for (let y = 4; y < tb.bottom - 2; y += 10) {
      const e = document.elementFromPoint(x, y); if (e && !top.contains(e)) sopra.add(e.id || String(e.className).slice(0, 40) || e.tagName); }
    const st = getComputedStyle(top), m = /rgba?\(([^)]+)\)/.exec(st.backgroundColor), parti = m ? m[1].split(/[,\s/]+/).filter(Boolean) : [];
    const alfa = parti.length > 3 ? parseFloat(parti[3]) : 1, sfoca = (st.backdropFilter || st.webkitBackdropFilter || "none") !== "none";
    /* veli: qualcosa di fisso, grande quanto lo schermo, che prende i tocchi */
    const veli = [...document.querySelectorAll("body *")].filter(e => { if (e.closest("dialog[open]") || (chSu && ch.contains(e))) return false;
      const s = getComputedStyle(e); if (s.position !== "fixed" || s.pointerEvents === "none" || !vede(e)) return false;
      const b = r(e), w = Math.min(b.right, innerWidth) - Math.max(b.left, 0), a = Math.min(b.bottom, innerHeight) - Math.max(b.top, 0);   /* la parte che sta nello schermo */
      return w >= innerWidth * .9 && a >= innerHeight * .8 && !e.matches("#st-jarvis.aperto"); }).map(e => e.id || String(e.className));
    const fondo = dlg ? getComputedStyle(document.querySelector("dialog[open]"), "::backdrop") : null;
    /* pagina non vuota, e non «tagliata»: sotto l'ultima cosa che si vede non restano schermate vuote da scorrere */
    const visibili = [...document.querySelectorAll("#st .st-main *")].filter(e => !e.children.length && vede(e) && (e.textContent.trim() || e.matches("img,svg,canvas,input,.st-scheletro *")));
    const basso = Math.max(0, ...visibili.map(e => r(e).bottom + scrollY));
    return {topH: Math.round(tb.height), pezzi, sopra: [...sopra], alfa, sfoca, veli, dlg, fondoSfoca: fondo ? (fondo.backdropFilter || "none") : "none",
      mainVis: getComputedStyle(main).visibility, nVis: visibili.length, basso: Math.round(basso), docH: de.scrollHeight, vh: innerHeight, sw: de.scrollWidth, cw: de.clientWidth,
      gio: !!document.getElementById("st-gio") && !document.getElementById("st-gio").hidden, porta: !!document.getElementById("st-porta") && !document.getElementById("st-porta").hidden,
      scena: document.getElementById("st").dataset.scena || "", toccoNessuno: getComputedStyle(document.body).pointerEvents === "none",
      /* 21/12 riordino: quello che c'è nella pagina deve essere quello che dice lo stato (un solo padrone) */
      padrone: (() => { const J = window.Jarvis, st = document.getElementById("st"), jar = document.getElementById("st-jarvis"), pane = document.getElementById("studio-scena");
        if (!J || !jar) return [];
        const k = [], css = {ascolto: "ascolto", pensa: "penso", parla: "parlo"};
        if ((st.dataset.voce || "") !== (css[J.voce] || "")) k.push(`data-voce=${st.dataset.voce} ma voce=${J.voce}`);
        if (main.classList.contains("sj-answer") !== (J.oggi && J.vista !== "home")) k.push(`sj-answer ${main.classList.contains("sj-answer")} ma vista=${J.vista} oggi=${J.oggi}`);
        if (main.classList.contains("sj-home") !== J.oggi) k.push("sj-home diverso da Jarvis.oggi");
        if (jar.classList.contains("aperto") !== J.foglio) k.push("«aperto» diverso da Jarvis.foglio");
        if ((st.dataset.scena === "attiva") !== J.scena.attiva) k.push("data-scena diverso da Jarvis.scena.attiva");
        if (pane && (pane.hidden === J.scena.attiva)) k.push("riquadro della scheda " + (pane.hidden ? "nascosto con la scena accesa" : "in vista con la scena spenta"));
        if (pane && pane.hidden && pane.children.length) k.push("riquadro della scheda nascosto ma pieno");
        if (!J.STATI.includes(J.stato)) k.push("stato sconosciuto " + J.stato);
        const rif = J.rifiutati.filter(r => r.perche !== "pagina nascosta").map(r => r.stato + ": " + r.perche);
        if (rif.length) k.push("passaggi rifiutati: " + rif.join(", "));
        return k; })(),
      stato: window.Jarvis ? window.Jarvis.stato : ""};
  });
  const e = [], tel = h.phone;
  const riga = c.pezzi.length ? Math.max(...c.pezzi.map(p => p.b)) - Math.min(...c.pezzi.map(p => p.t)) : 0;
  if (c.topH > (tel ? 72 : 100) || riga > (tel ? 60 : 90)) e.push(`intestazione su più righe (alta ${c.topH}px): ${c.pezzi.map(p => `${String(p.n).slice(0, 14)} ${p.t}-${p.b}`).join(", ")}`);
  if (c.sopra.length) e.push("sopra l'intestazione c'è: " + c.sopra.join(", "));
  if (tel && c.alfa < .99 && !c.sfoca) e.push(`intestazione trasparente (${c.alfa}) senza sfocatura: quello che scorre sotto si vede attraverso`);
  if (c.veli.length) e.push("velo fisso sopra la pagina: " + c.veli.join(", "));
  if (!opt.finestra && c.dlg) e.push("una finestra è rimasta aperta");
  if (tel && c.fondoSfoca !== "none") e.push("la finestra sfoca tutto lo schermo: " + c.fondoSfoca);
  if (c.gio || c.porta) e.push("schermata a tutto schermo rimasta aperta (" + (c.gio ? "giornata" : "ingresso") + ")");
  if (c.toccoNessuno) e.push("la pagina non prende i tocchi");
  if (c.mainVis !== "visible" || c.nVis < 3) e.push(`pagina vuota (parte centrale ${c.mainVis}, ${c.nVis} cose visibili)`);
  if (c.docH - Math.max(c.basso, c.vh) > 160) e.push(`design tagliato: sotto l'ultima cosa visibile restano ${c.docH - Math.max(c.basso, c.vh)}px vuoti da scorrere`);
  if (c.sw > c.cw + 1) e.push(`scorrimento di lato ${c.sw}>${c.cw}`);
  if (opt.scena === false && c.scena) e.push("scena rimasta accesa");
  if (c.padrone.length) e.push("stato e pagina non coincidono: " + c.padrone.join(" ; "));
  if (opt.stato && c.stato !== opt.stato) e.push(`stato «${c.stato}» invece di «${opt.stato}»`);
  vero(!e.length, `[${nome}] ` + e.join(" ; "));
  return c;
}
/* una scheda «Fai subito» di Oggi: sotto il dito c'è proprio lei, e toccandola si apre la sua finestra */
async function faiSubito(h, nome) {
  const stato = await h.page.evaluate(async () => {
    const b = [...document.querySelectorAll("#st-pannello button")].find(x => /Nuova scheda/.test(x.textContent));
    if (!b) return "manca il tasto «Nuova scheda»";
    b.scrollIntoView({block: "center"}); await new Promise(r => setTimeout(r, 350));
    const q = b.getBoundingClientRect(), e = document.elementFromPoint(q.x + q.width / 2, q.y + q.height / 2);
    b.dataset.provaTel = "1";
    return e === b || b.contains(e) ? "" : "«Nuova scheda» è coperta da " + (e ? e.id || e.className || e.tagName : "niente") + (getComputedStyle(b).visibility !== "visible" ? " (invisibile)" : "");
  });
  vero(!stato, `[${nome}] ${stato}`);
  await foto(h, nome + "_fai_subito");
  await h.page.locator("#st-pannello [data-prova-tel]").tap();
  await vero2(() => h.page.evaluate(() => document.getElementById("st-dlg").open), async () => `[${nome}] toccando «Nuova scheda» non si apre niente`);
  await passo(h, nome + "_finestra", {finestra: true});
  await h.page.locator("#st-dlg [data-chiudi]").tap();
  await vero2(() => h.page.evaluate(() => !document.getElementById("st-dlg").open), async () => `[${nome}] la finestra non si chiude`);
  await h.page.evaluate(() => document.querySelector("#st-pannello [data-prova-tel]").removeAttribute("data-prova-tel"));
}
const su = (h, y) => h.page.evaluate(y => window.scrollTo(0, y), y);
const classi = h => h.page.evaluate(() => document.querySelector(".st-main").className);
/* scritta e mandata: la chat si apre subito e resta (prima: due secondi di schermata iniziale e poi di nuovo la chat) */
async function scriviEControlla(h, testo) {
  await h.page.evaluate(() => document.getElementById("st-testo").scrollIntoView({block: "center"}));
  await h.page.fill("#st-testo", testo);
  await h.page.locator("#st-scrivi button[type=submit]").tap();
  const visti = [];
  for (let i = 0; i < 26; i++) { await h.page.waitForTimeout(100);
    visti.push(await h.page.evaluate(() => { const m = document.querySelector(".st-main"), j = document.getElementById("st-jarvis"), c = document.getElementById("st-chat");
      const b = c.getBoundingClientRect(); return (m.classList.contains("sj-answer") || (!m.classList.contains("sj-home") && j.dataset.view === "chat")) && b.height > 40 && !document.getElementById("st").dataset.scena; })); }
  const primo = visti.indexOf(true);
  vero(primo >= 0 && primo <= 5, "scrivendo, la chat non si apre subito (dopo " + (primo < 0 ? "mai" : primo * 100 + " ms") + ")");
  vero(visti.slice(primo).every(Boolean), "scrivendo, la chat sparisce e torna (salto alla schermata iniziale): " + visti.map(v => v ? "c" : "-").join(""));
  await vero2(async () => (await h.page.locator("#st-chat").innerText()).includes(testo), async () => "il messaggio scritto non è in chat");
}
async function nascondiEMostra(h) {
  const stato = v => h.page.evaluate(v => { Object.defineProperty(document, "visibilityState", {configurable: true, get: () => v});
    Object.defineProperty(document, "hidden", {configurable: true, get: () => v === "hidden"}); document.dispatchEvent(new Event("visibilitychange")); }, v);
  await stato("hidden"); await h.page.waitForTimeout(250); await stato("visible"); await h.page.waitForTimeout(400);
}
async function sezione(h, chiave) {
  const dir = h.page.locator(`.sx-nav [data-sx="${chiave}"]`);
  if (await dir.isVisible().catch(() => false)) await (h.phone ? dir.tap() : dir.click());
  else { const altro = h.page.locator(".sx-nav button").filter({hasText: /^Altro$/}); await (h.phone ? altro.tap() : altro.click());
    const v = h.page.locator(`.sx-pop button[data-key="${chiave}"]`); await v.waitFor({state: "visible", timeout: 8000}); await (h.phone ? v.tap() : v.click()); }
  await calma(h, 80);
  await vero2(async () => (await h.page.getAttribute("#st-pannello", "data-tab")) === chiave, async () => "la sezione " + chiave + " non si apre");
}
const AFFARI = {json: {risposta: "Due affari.", auto: [{id: 61, nome: "Fiat Panda", anno: 2018, km: 60000, zona: "Milano", prezzo: 7000, guadagno_da: 900},
  {id: 62, nome: "BMW 320d", anno: 2019, km: 90000, zona: "Roma", prezzo: 17000, guadagno_da: 1900}], link: [], aggiorna: []}};
const chiediFinto = (corpo) => { const t = String(corpo.testo || "");
  if (/affari/i.test(t)) return AFFARI;
  if (/prezzo/i.test(t)) return {json: {risposta: "Abbasso la 500 a 9.500 €?", azione: {id: 77, riassunto: "Prezzo della Fiat 500: da 9.900 a 9.500 €"}, link: [], aggiorna: []}};
  if (/lavori/i.test(t)) return {json: {risposta: LUNGA, passi: ["lavori"], link: [], aggiorna: []}};
  return {json: {risposta: "Hai 3 lavori aperti.", link: [], aggiorna: []}}; };

const SC = [];
const sc = (nome, opt, fn) => SC.push({nome, opt, fn});

/* 1) il giro del titolare, con e senza le schede animate (?jarvis=1) */
for (const [nome, query] of [["giro-telefono", ""], ["giro-telefono-schede-animate", "?jarvis=1"]]) {
  sc(nome, {query, over: {"/api/studio/chiedi": chiediFinto}}, async h => {
    const scene = !!query;
    await passo(h, "oggi");
    await faiSubito(h, "oggi");
    /* una domanda a voce: risposta di sole parole */
    await su(h, 0); await dici(h, "che lavori ho oggi");
    const c1 = await passo(h, "voce_risposta");
    if (scene) { vero(c1.scena === "attiva", "con ?jarvis=1 la scheda animata non compare");
      vero(await h.page.evaluate(() => { const p = document.getElementById("studio-scena").getBoundingClientRect(), t = document.querySelector(".st-top").getBoundingClientRect();
        return p.top >= t.bottom && p.bottom <= innerHeight + 1; }), "la scheda animata esce dallo schermo o va sopra l'intestazione"); }
    else vero(!/sj-answer/.test(await classi(h)), "dopo una risposta a voce di sole parole la schermata iniziale non resta com'è");
    /* su e giù: niente uno sopra l'altro, niente schermate vuote */
    for (const y of [250, 700, 1400, 0]) { await su(h, y); await passo(h, "voce_scorro_" + y, {attesa: 250}); }
    if (scene) {
      const coperto = await h.page.evaluate(() => { const b = document.querySelector(".sj-back"); if (!b || b.hidden) return "";
        const q = b.getBoundingClientRect(), e = document.elementFromPoint(q.x + q.width / 2, q.y + q.height / 2); return e === b || b.contains(e) ? "" : (e.id || e.className); });
      vero(!coperto, "«Riapri conversazione» è coperto da " + coperto);
      await dici(h, "trovami due affari"); await passo(h, "voce_schede");
      await su(h, 600); await passo(h, "voce_schede_scorro", {attesa: 250});
      await h.page.locator("#studio-scena header button").tap();                    /* la ✕ della scheda */
      await passo(h, "scheda_chiusa", {scena: false});
    }
    await faiSubito(h, "dopo_voce");
    /* una domanda a voce che chiede conferma: la chat si apre con i tasti Sì/No */
    await su(h, 0); await dici(h, "abbassa il prezzo della 500");
    if (scene) { await passo(h, "voce_conferma_scheda"); await h.page.locator("#studio-scena .jv-review").tap(); await h.page.waitForTimeout(300); }
    await vero2(async () => /sj-answer/.test(await classi(h)) && await h.page.locator("#st-chat [data-conferma]").isVisible(), async () => "la conferma (Sì/No) non si vede");
    await passo(h, "voce_conferma", {scena: false});
    for (const y of [250, 600, 0]) { await su(h, y); await passo(h, "conferma_scorro_" + y, {attesa: 250}); }
    await faiSubito(h, "con_chat");
    await zitto(h);
    /* scrivo in chat e mando */
    await su(h, 0); await scriviEControlla(h, "Quanti lavori aperti ho?");
    await passo(h, "scritto", {scena: false});
    for (const y of [300, 900, 0]) { await su(h, y); await passo(h, "scritto_scorro_" + y, {attesa: 250}); }
    if (scene) {                                 /* scritto mentre una scheda è aperta: la scheda si chiude, la chat si vede */
      await dici(h, "trovami due affari"); await zitto(h); await passo(h, "scheda_prima_di_scrivere");
      await scriviEControlla(h, "E domani?"); await passo(h, "scritto_dopo_scheda", {scena: false});
    }
    /* esco dalla scheda del browser e rientro */
    await nascondiEMostra(h); await passo(h, "rientro");
    await faiSubito(h, "rientro");
    /* ricarico */
    await h.page.reload({waitUntil: "domcontentloaded"}); await calma(h); await passo(h, "ricarica");
    await faiSubito(h, "ricarica");
  });
}

/* 2) intestazione su una riga anche con «Indietro» (prima: logo, Oggi/Altro e icone su due righe) */
for (const vp of ["iphone", "pc1280"]) {
  sc(`intestazione-una-riga-con-indietro-${vp}`, {vp}, async h => {
    await sezione(h, "officina"); await passo(h, "officina");
    await sezione(h, "stock"); const c = await passo(h, "stock");
    const ind = h.page.locator(".st-top .sx-indietro");
    vero(await ind.isVisible(), "«Indietro» non si vede dopo due sezioni");
    vero(c.topH <= (h.phone ? 72 : 100), "intestazione alta " + c.topH);
    if (h.phone) { await h.page.evaluate(() => window.Studio.bolla("Risposta di prova", "lui")); await h.page.waitForTimeout(300);
      for (const y of [300, 0]) { await su(h, y); await passo(h, "stock_jarvis_scorro_" + y, {attesa: 250}); }
      await h.page.evaluate(() => document.getElementById("st-jarvis").classList.remove("aperto")); await h.page.waitForTimeout(350); }
    await (h.phone ? ind.tap() : ind.click()); await calma(h, 80);
    await vero2(async () => (await h.page.getAttribute("#st-pannello", "data-tab")) === "officina", async () => "«Indietro» non torna alla sezione di prima");
    await passo(h, "tornato");
    await sezione(h, "oggi"); await passo(h, "oggi_con_indietro");
    /* una finestra aperta non cambia l'intestazione che sta sotto */
    const prima = await h.page.evaluate(() => Math.round(document.querySelector(".st-top").getBoundingClientRect().height));
    await h.page.evaluate(() => window.Studio.finestra("Prova", "<p>Ciao</p>")); await passo(h, "finestra", {finestra: true});
    vero(prima === await h.page.evaluate(() => Math.round(document.querySelector(".st-top").getBoundingClientRect().height)), "aprendo una finestra l'intestazione cambia altezza");
    await h.page.evaluate(() => window.Studio.chiudi());
  });
}

/* 2b) la conversazione con Jarvis su Oggi ha «Indietro» in alto a sinistra (prima solo «Torna alle priorità» in fondo) e,
   vuota, dice cosa fare e mostra gli esempi invece di uno schermo bianco */
sc("conversazione-jarvis-indietro-e-vuota-con-esempi", {}, async h => {
  const ind = h.page.locator(".st-top .sx-indietro");
  vero(!await ind.isVisible(), "«Indietro» c'è già sulla schermata iniziale appena aperta");
  await h.page.evaluate(() => document.dispatchEvent(new CustomEvent("studio:conferma-visibile"))); await h.page.waitForTimeout(500);
  await passo(h, "vuota");
  const v = await h.page.evaluate(() => { const c = document.getElementById("st-chat"), s = document.getElementById("st-sugg"), b = document.querySelector(".st-top .sx-indietro").getBoundingClientRect();
    return {frase: getComputedStyle(c, "::before").content, alta: Math.round(c.getBoundingClientRect().height), esempi: [...s.querySelectorAll("button")].filter(x => x.getBoundingClientRect().height > 20 && x.getBoundingClientRect().top < innerHeight - 20).length,
            x: Math.round(b.left), y: Math.round(b.top), parola: document.querySelector(".sx-indietro-t").getBoundingClientRect().width > 20}; });
  vero(/Dimmi o scrivi/.test(v.frase) && v.alta > 100, "conversazione vuota senza la frase su cosa fare: " + JSON.stringify(v));
  vero(v.esempi >= 2, "conversazione vuota senza esempi da toccare: " + v.esempi);
  vero(await ind.isVisible() && v.x < 40 && v.y < 40 && v.parola, "«Indietro» non è in alto a sinistra con la sua parola: " + JSON.stringify(v));
  await h.page.evaluate(() => { window.Studio.bolla("che lavori ho", "io"); window.Studio.bolla("Hai 3 lavori aperti.", "lui"); });
  await passo(h, "con_messaggi");
  vero(await ind.isVisible(), "con i messaggi «Indietro» sparisce");
  await ind.tap(); await h.page.waitForTimeout(400);
  vero(!/sj-answer/.test(await classi(h)), "«Indietro» non riporta alle priorità di Oggi");
  await passo(h, "tornato");
  vero(!await ind.isVisible(), "tornati su Oggi «Indietro» resta");
  await faiSubito(h, "tornato");
});

/* 3) rientro con la rete lenta: la pagina non resta vuota (solo lo sfondo) mentre il server risponde */
sc("ricarica-con-rete-lenta-non-vuota", {}, async h => {
  h.srv.ritardo["/api/studio/info"] = 5000; h.srv.ritardo["/api/studio/riepilogo"] = 5000;
  await h.page.reload({waitUntil: "domcontentloaded"}); await h.page.waitForTimeout(1200);
  const c = await passo(h, "dopo_un_secondo", {attesa: 0});
  vero(await h.page.locator("#st-orb").isVisible(), "dopo un secondo il cerchio di Jarvis non si vede ancora");
  vero(c.nVis >= 6, "dopo un secondo la pagina è quasi vuota");
  h.srv.ritardo = {};
  await vero2(() => h.page.evaluate(() => !document.querySelector(".st-wait") && !!document.getElementById("st-pannello").dataset.tab), async () => "la pagina non finisce di caricarsi", 9000);
  await passo(h, "caricata");
});

/* 4) il computer resta com'era */
sc("giro-computer", {vp: "pc1280", over: {"/api/studio/chiedi": chiediFinto}}, async h => {
  await passo(h, "oggi");
  await h.page.fill("#st-testo", "Quanti lavori aperti ho?"); await h.page.keyboard.press("Enter"); await h.page.waitForTimeout(900);
  await passo(h, "scritto");
  for (const y of [500, 0]) { await su(h, y); await passo(h, "scorro_" + y, {attesa: 250}); }
  await sezione(h, "stock"); await passo(h, "stock");
  await h.page.reload({waitUntil: "domcontentloaded"}); await calma(h); await passo(h, "ricarica");
});

/* 5) 21/12 riordino: la macchina degli stati, passaggio per passaggio, con la voce dal vivo (finta):
      home -> ascolto -> pensa -> parla -> ascolto -> (conferma) -> risposta scritta -> home; a ogni passo i controlli
      del telefono e «stato e pagina coincidono». Con e senza schede animate. La voce di prima non parla mai. */
const evento = (h, m) => h.page.evaluate(m => window.__pc.dc.onmessage({data: JSON.stringify(m)}), m);
const statoJ = h => h.page.evaluate(() => window.Jarvis.stato);
const FILE = {id: 9, nome: "Preventivo Panda.pdf", url: "/api/studio/chat/file/9", chat_id: 4};
const chiediStati = corpo => { const t = String(corpo.testo || "");
  if (/preventivo/i.test(t)) return {json: {risposta: "Ho preparato il preventivo.", schermo: {file: FILE}, link: [], aggiorna: []}};
  return chiediFinto(corpo); };
const OVER_STATI = {"/api/studio/chiedi": chiediStati, "/api/studio/chat/file/9": {body: "%PDF-1.4 prova", tipo: "application/pdf"}};
for (const [nome, query] of [["stati-voce-dal-vivo", ""], ["stati-voce-dal-vivo-schede-animate", "?jarvis=1"]]) {
  sc(nome, {query, over: OVER_STATI}, async h => {
    const scene = !!query;
    await passo(h, "home", {stato: "home"});
    /* tocco sul cerchio: un tocco solo, parte la voce dal vivo (niente voce classica: nessuna registrazione) */
    await h.page.locator("#st-orb").tap();
    await vero2(() => h.page.evaluate(() => window.VoceLive.attiva() && !!window.__pc.dc), async () => "il tocco sul cerchio non fa partire la voce dal vivo");
    await vero2(async () => await statoJ(h) === "ascolto", async () => "dopo il tocco lo stato non è «ascolto» ma " + await statoJ(h));
    vero(await h.page.evaluate(() => window.__q8.rec) === 0, "con la voce dal vivo è partita anche la registrazione della voce classica");
    await passo(h, "ascolto", {stato: "ascolto"});
    /* la domanda: mentre Jarvis lavora lo stato è «pensa» */
    h.srv.ritardo["/api/studio/chiedi"] = 3000;
    await evento(h, {type: "input_audio_buffer.speech_started"});
    await evento(h, {type: "conversation.item.input_audio_transcription.completed", transcript: "che lavori ho oggi"});
    await evento(h, {type: "response.done", response: {output: [{type: "function_call", name: "chiedi_a_jarvis", call_id: "s1", arguments: JSON.stringify({richiesta: "che lavori ho oggi"})}]}});
    await vero2(async () => await statoJ(h) === "pensa", async () => "a domanda partita lo stato non è «pensa» ma " + await statoJ(h), 2000);
    await passo(h, "pensa", {stato: "pensa", attesa: 150});
    await vero2(() => h.page.evaluate(() => window.__pc.dc.inviati.some(m => m.item && m.item.type === "function_call_output")), async () => "la risposta non torna alla voce");
    h.srv.ritardo = {};
    /* arrivata la risposta non resta «ci pensa»: ascolta; poi la voce parla e torna ad ascoltare */
    await vero2(async () => await statoJ(h) === "ascolto", async () => "a risposta arrivata lo stato resta " + await statoJ(h));
    await evento(h, {type: "output_audio_buffer.started"});
    await passo(h, "parla", {stato: "parla", attesa: 200});
    await evento(h, {type: "output_audio_buffer.stopped"});
    await passo(h, "ascolto_di_nuovo", {stato: "ascolto", attesa: 200});
    vero(!/sj-answer/.test(await classi(h)), "una risposta a voce di sole parole ha aperto la conversazione");
    /* una domanda che chiede conferma: vista «conferma», Sì/No da toccare; il sì toccato passa dal server */
    await dici(h, "abbassa il prezzo della 500");
    if (scene) { await passo(h, "conferma_nella_scheda"); await h.page.locator("#studio-scena .jv-review").tap(); await h.page.waitForTimeout(300); }
    await vero2(() => h.page.locator("#st-chat [data-conferma]").isVisible(), async () => "il «Confermi?» non si vede");
    vero(await h.page.evaluate(() => window.Jarvis.vista) === "conferma", "con il «Confermi?» la vista non è «conferma»");
    await passo(h, "conferma", {scena: false});
    await h.page.locator("#st-chat [data-conferma]").tap();
    await vero2(async () => reqs(h, /\/azioni\/77\/conferma$/).length === 1, async () => "il sì toccato non arriva al server");
    await vero2(async () => (await h.page.locator("#st-chat").innerText()).includes("Fatto: prezzo aggiornato"), async () => "l'esito della conferma non si vede");
    await passo(h, "confermato");
    /* il file preparato a voce: la scheda nella conversazione, si scarica con l'accesso di Studio, c'è la chat dei file */
    await dici(h, "preparami il preventivo della Panda");
    const scheda = h.page.locator("#st-chat .st-file").last();
    await vero2(() => scheda.isVisible(), async () => "a voce la scheda del file non compare");
    await passo(h, "file_a_voce", {scena: false});
    vero(await h.page.locator("#vl-file").count() === 0, "c'è ancora la vecchia scheda fissa del file");
    const coperto = await scheda.locator("[data-file-scarica]").evaluate(b => { b.scrollIntoView({block: "center"}); const q = b.getBoundingClientRect(), e = document.elementFromPoint(q.x + q.width / 2, q.y + q.height / 2); return e === b || b.contains(e) ? "" : (e && (e.id || e.className)) || "niente"; });
    vero(!coperto, "«Scarica» è coperto da " + coperto);
    const [dl] = await Promise.all([h.page.waitForEvent("download", {timeout: 8000}), scheda.locator("[data-file-scarica]").tap()]);
    vero(dl.suggestedFilename() === FILE.nome, "il file scaricato si chiama " + dl.suggestedFilename());
    vero(reqs(h, /\/chat\/file\/9$/).some(r => /^Bearer /.test(r.auth)), "il file non è stato chiesto con l'accesso di Studio");
    vero(await scheda.locator("[data-file-chat]").isVisible() && /File preparati da Jarvis/.test(await scheda.innerText()), "manca il tasto per la chat «File preparati da Jarvis»");
    await zitto(h);
    await vero2(async () => await statoJ(h) !== "ascolto", async () => "chiusa la voce lo stato resta «ascolto»");
    /* lo stesso file chiesto per iscritto: stessa scheda */
    const prima = await h.page.locator("#st-chat .st-file").count();
    await su(h, 0); await scriviEControlla(h, "Fammi il preventivo della Panda");
    await vero2(async () => await h.page.locator("#st-chat .st-file").count() === prima + 1, async () => "scritto, la scheda del file non compare");
    await passo(h, "file_scritto", {scena: false});
    vero(["risposta", "chat", "conferma"].includes(await statoJ(h)), "scritto in chat lo stato non è una conversazione: " + await statoJ(h));
    /* «Indietro»: di nuovo le priorità */
    await h.page.locator(".st-top .sx-indietro").tap(); await h.page.waitForTimeout(400);
    await passo(h, "di_nuovo_home", {stato: "home"});
    await faiSubito(h, "di_nuovo_home");
    /* in tutto il giro la voce di prima non ha mai parlato (né audio del server, né voce del telefono) */
    vero(!reqs(h, /\/api\/studio\/(voce|trascrivi)$/).length, "con la voce dal vivo è stata chiesta la voce di prima: " + reqs(h, /\/api\/studio\/(voce|trascrivi)$/).map(r => r.path).join(","));
    vero(!(await h.page.evaluate(() => window.__q8.detto.filter(t => String(t).trim()).length)), "con la voce dal vivo ha parlato la voce robotica del telefono");
    const storia = await h.page.evaluate(() => window.Jarvis.storia.flatMap(x => [x.a, x.vista]));
    for (const st of ["ascolto", "pensa", "parla", "conferma", "risposta", "home"]) vero(storia.includes(st), "nel giro non si è mai passati da «" + st + "»: " + storia.join(">"));
  });
}

/* 6) fuori dall'app mentre ascolta: il microfono si spegne davvero, al rientro NON riparte da solo; ricaricando si
      riparte da «home». Con la voce dal vivo e con la voce classica (account senza voce dal vivo). */
sc("nascosta-mentre-ascolta-voce-dal-vivo", {}, async h => {
  await h.page.addInitScript(() => { const gum = navigator.mediaDevices.getUserMedia; window.__tracce = [];
    Object.defineProperty(Navigator.prototype, "mediaDevices", {configurable: true, get: () => ({getUserMedia: async c => { const s = await gum(c); window.__tracce.push(...s.getTracks()); return s; }})}); });
  await h.page.reload({waitUntil: "domcontentloaded"}); await calma(h); await h.page.waitForTimeout(300);
  await h.page.locator("#st-orb").tap();
  await vero2(async () => await statoJ(h) === "ascolto", async () => "non ascolta");
  await passo(h, "ascolta", {stato: "ascolto"});
  const stato = v => h.page.evaluate(v => { Object.defineProperty(document, "visibilityState", {configurable: true, get: () => v});
    Object.defineProperty(document, "hidden", {configurable: true, get: () => v === "hidden"}); document.dispatchEvent(new Event("visibilitychange")); }, v);
  await stato("hidden"); await h.page.waitForTimeout(250);
  const n = await h.page.evaluate(() => ({attiva: window.VoceLive.attiva(), stato: window.Jarvis.stato, pc: window.__pc.connectionState, vive: window.__tracce.filter(t => t.readyState === "live").length, tracce: window.__tracce.length}));
  vero(!n.attiva && n.pc === "closed" && n.stato !== "ascolto", "a pagina nascosta la voce resta aperta: " + JSON.stringify(n));
  vero(n.tracce > 0 && n.vive === 0, "a pagina nascosta il microfono resta acceso: " + JSON.stringify(n));
  /* nascosta, un tentativo di ascolto viene rifiutato dallo stato */
  vero(await h.page.evaluate(() => window.Jarvis.vai("ascolto") === false && window.Jarvis.stato !== "ascolto"), "a pagina nascosta lo stato accetta «ascolto»");
  await stato("visible"); await h.page.waitForTimeout(700);
  const r = await h.page.evaluate(() => ({attiva: window.VoceLive.attiva(), stato: window.Jarvis.stato, frase: document.getElementById("st-stato").textContent}));
  vero(!r.attiva && r.stato === "home", "al rientro si rimette in ascolto da solo: " + JSON.stringify(r));
  vero(/Tocca/.test(r.frase), "al rientro la frase sotto il cerchio è «" + r.frase + "»");
  await passo(h, "rientro", {stato: "home"});
  await faiSubito(h, "rientro");
  /* un tocco e riparte */
  await h.page.evaluate(() => document.getElementById("st-orb").scrollIntoView({block: "center"}));
  await h.page.locator("#st-orb").tap();
  await vero2(async () => await statoJ(h) === "ascolto", async () => "dopo il rientro un tocco non fa ripartire la voce");
  await h.page.reload({waitUntil: "domcontentloaded"}); await calma(h); await h.page.waitForTimeout(400);
  await passo(h, "ricarica", {stato: "home"});
  vero(!(await h.page.evaluate(() => window.VoceLive.attiva())), "dopo la ricarica la voce parte da sola");
});
sc("voce-classica-per-chi-non-ha-la-voce-dal-vivo", {over: {"/api/studio/voce-live/stato": {json: {permesso: false}}, "/api/studio/chiedi": chiediFinto}, durataAudio: 8000}, async h => {
  vero(!(await h.page.evaluate(() => window.Voce.live)), "senza permesso la voce dal vivo risulta in uso");
  await passo(h, "home", {stato: "home"});
  await h.page.locator("#st-orb").tap();
  await vero2(async () => await statoJ(h) === "ascolto", async () => "voce classica: dopo il tocco non ascolta (" + await statoJ(h) + ")");
  vero(!(await h.page.evaluate(() => window.VoceLive.attiva())), "senza permesso è partita la voce dal vivo");
  await passo(h, "classica_ascolto", {stato: "ascolto"});
  /* secondo tocco: manda; lo stato passa da pensa e parla (voce letta dal server) e torna a riposo */
  await h.page.locator("#st-orb").tap();
  await vero2(async () => reqs(h, /\/trascrivi$/).length === 1 && reqs(h, /\/chiedi$/).length === 1, async () => "voce classica: la frase registrata non arriva a Jarvis");
  await vero2(async () => await statoJ(h) === "parla", async () => "voce classica: non parla (" + await statoJ(h) + ")");
  await passo(h, "classica_parla", {stato: "parla", attesa: 100});
  vero(reqs(h, /\/api\/studio\/voce$/).length === 1, "voce classica: la risposta non è stata letta dal server");
  /* fuori dall'app: zitta e microfono spento; al rientro non ascolta da sola */
  await nascondiEMostra(h);
  const r = await h.page.evaluate(() => ({stato: window.Jarvis.stato, mic: !!window.VoceClassica.V.stream, parla: !!window.Studio.S.audio}));
  vero(r.stato === "home" && !r.mic && !r.parla, "voce classica: al rientro non è a riposo col microfono spento: " + JSON.stringify(r));
  await passo(h, "classica_rientro", {stato: "home"});
  const storia = await h.page.evaluate(() => window.Jarvis.storia.flatMap(x => [x.a, x.vista]));
  for (const st of ["ascolto", "pensa", "parla"]) vero(storia.includes(st), "voce classica: mai passati da «" + st + "»: " + storia.join(">"));
});

/* 7) 21/12 (titolare, iPhone: «le foto non caricano bene», «Jarvis» e il cerchio sopra le etichette e «Contatta»):
      le schede auto di Occasioni. A ogni scorrimento: la foto di ogni scheda in vista è dipinta per intero (carica,
      opaca, grande quanto il suo riquadro 16:10 anche se è una foto in verticale, niente sopra) e nessun elemento fisso
      (tasto «Jarvis», cerchio) sta sopra un tasto o un'etichetta della scheda. */
const AUTO_PROVA = [["Mercedes-Benz", "CLA", 19500, 3517, 4], ["Volkswagen", "Golf", 12900, 2200, 7], ["BMW", "Serie 1", 13900, 2600, 6], ["Fiat", "Panda", 6900, 1700, 8]].map(([marca, modello, prezzo, gain, voto], i) =>
  ({id: 201 + i, nome: `${marca} ${modello}`, marca, modello, anno: 2021, km: 101000, carb: "diesel", cambio: "manuale", zona: "Milano (MI)", area: "milano", fonte: "Subito", prezzo,
    mercato: prezzo + gain + 1500, rip_lo: 0, rip_hi: 0, danno: "nessuno", incidentata: false, pv: {margine: gain, M: prezzo + gain + 1500, R: prezzo + gain + 900, categoria: "opportunita", etichetta: "Sotto il prezzo di mercato"},
    riv: prezzo + gain + 900, gain, gainMax: gain, guadagno: "+" + gain + " €", foto: `/api/studio/prova-foto/${201 + i}`, n_foto: 4, visto_dal: new Date(Date.now() - 3 * 864e5).toISOString(),
    entrata: new Date(Date.now() - 3 * 864e5).toISOString(), nuova: false, distanza: 3, telefono: true, venditore: "privato", voto, giorni_vendita: 20, giorni_veloci: 9, velocita: "veloce"}));
/* una foto in verticale (come quelle fatte col telefono dentro l'auto): deve riempire il riquadro, non allungarlo */
const FOTO_VERTICALE = `<svg xmlns="http://www.w3.org/2000/svg" width="900" height="1600" viewBox="0 0 900 1600"><rect width="900" height="1600" fill="#3d4f63"/><rect y="700" width="900" height="900" fill="#9fb4c8"/><circle cx="450" cy="800" r="260" fill="#d8bd6b"/></svg>`;
const OVER_AUTO = {"/api/studio/auto": {json: {totale: AUTO_PROVA.length, auto: AUTO_PROVA, altre: 0, nome: "Tutte le auto", ordina: "margine", filtri: {marche: [], modello: "", max: null, carb: []}, aggiornato: new Date().toISOString()}},
  "/api/studio/auto/novita": {json: {da_dire: [], silenzio: false}}};
for (const a of AUTO_PROVA) OVER_AUTO[a.foto] = {body: FOTO_VERTICALE, tipo: "image/svg+xml"};
sc("schede-auto-foto-intere-e-tasti-liberi", {over: OVER_AUTO}, async h => {
  await sezione(h, "auto");
  await vero2(async () => await h.page.locator(".sa-card").count() === AUTO_PROVA.length, async () => "le schede auto non compaiono");
  await vero2(() => h.page.evaluate(() => [...document.querySelectorAll(".sa-card .photo img")].slice(0, 3).every(i => i.complete && i.naturalWidth > 0)), async () => "le prime foto non si caricano");
  /* il fondo della pagina sta sulla radice, il corpo è trasparente: sull'iPhone il fondo pieno del corpo (alto uno
     schermo) finiva sopra le schede e la foto restava una striscia in basso (taglio dritto, colore del corpo sopra) */
  const fondo = await h.page.evaluate(() => ({corpo: getComputedStyle(document.body).backgroundColor, radice: getComputedStyle(document.documentElement).backgroundColor}));
  vero(/^rgba\(\d+, \d+, \d+, 0\)$|^transparent$/.test(fondo.corpo), "il corpo della pagina ha un fondo pieno (" + fondo.corpo + "): sull'iPhone copre le schede");
  vero(!/, 0\)$|^transparent$/.test(fondo.radice), "la radice della pagina non ha il fondo (" + fondo.radice + ")");
  const alta = await h.page.evaluate(() => document.documentElement.scrollHeight);
  let viste = 0;
  for (let y = 0; y < alta - 400; y += 170) {
    await su(h, y); await h.page.waitForTimeout(520);                 /* il tempo che il cerchio ci mette a scansarsi (.32 s) */
    const c = await h.page.evaluate(() => {
      const r = e => e.getBoundingClientRect(), sotto = document.querySelector(".st-top").getBoundingClientRect().bottom, out = {foto: [], coperti: [], n: 0};
      for (const p of document.querySelectorAll(".sa-card .photo")) {
        const b = r(p); if (b.bottom < sotto + 30 || b.top > innerHeight - 30) continue;                  /* in vista (almeno un pezzo) */
        const img = p.querySelector("img"), nome = p.closest(".sa-card").querySelector("h3, .k5-nome, b")?.textContent || "?";
        if (!img) { out.foto.push(nome + ": manca la foto"); continue; }
        const q = r(img), s = getComputedStyle(img);
        out.n++;
        if (!img.complete || !img.naturalWidth) { out.foto.push(nome + ": foto non caricata"); continue; }
        if (Math.abs(b.width / b.height - 1.6) > .05) out.foto.push(`${nome}: riquadro ${Math.round(b.width)}x${Math.round(b.height)} (non 16:10)`);
        if (Math.abs(q.width - b.width) > 2 || Math.abs(q.height - b.height) > 2 || Math.abs(q.top - b.top) > 2) out.foto.push(`${nome}: foto ${Math.round(q.width)}x${Math.round(q.height)} in un riquadro ${Math.round(b.width)}x${Math.round(b.height)}`);
        if (parseFloat(s.opacity) < .99 || s.visibility !== "visible" || s.display === "none") out.foto.push(`${nome}: foto invisibile (opacità ${s.opacity})`);
        /* tutta la parte della foto che sta nello schermo è davvero lei: niente sopra (veli, barre, pezzi fissi) */
        for (const fx of [.12, .5, .88]) for (const fy of [.08, .3, .5, .7, .92]) {
          const x = b.left + b.width * fx, yy = b.top + b.height * fy; if (yy < sotto + 2 || yy > innerHeight - 2) continue;
          const e = document.elementFromPoint(x, yy); if (e && !p.contains(e) && !e.closest(".sa-nuova-tag,.sa-via-tag,#st-fab,.sx-assist"))   /* il cerchio di Jarvis che si è scansato può passarci sopra: è piccolo e se ne va scorrendo */ { out.foto.push(`${nome}: sopra la foto c'è ${e.id || String(e.className).slice(0, 30) || e.tagName}`); break; } }
      }
      const fissi = [...document.querySelectorAll("#st-fab, .sx-assist")].filter(e => { const s = getComputedStyle(e), b = r(e); return s.display !== "none" && s.visibility !== "hidden" && b.width > 1 && b.top < innerHeight - 4; });
      for (const t of document.querySelectorAll(".sa-card .sa-tasti button, .sa-card .sa-tasti a, .sa-card .sa-chip, .sa-card .k5-soldi")) {
        const b = r(t); if (!b.width || b.bottom < sotto || b.top > innerHeight) continue;
        for (const f of fissi) { const q = r(f); if (q.left < b.right - 4 && q.right > b.left + 4 && q.top < b.bottom - 4 && q.bottom > b.top + 4) out.coperti.push(`«${t.textContent.trim().slice(0, 18)}» sotto ${f.id || f.className}`); }
      }
      return out; });
    viste += c.n;
    vero(!c.foto.length, `[auto a ${y}px] ` + c.foto.join(" ; "));
    vero(!c.coperti.length, `[auto a ${y}px] un pezzo fisso copre la scheda: ` + [...new Set(c.coperti)].join(" ; "));
    await passo(h, "auto_" + y, {attesa: 0});
  }
  vero(viste >= AUTO_PROVA.length, "foto controllate: " + viste);
  /* i tasti si toccano davvero: sotto il dito c'è «Contatta», non il cerchio */
  const sopra = await h.page.evaluate(async () => { const b = document.querySelectorAll(".sa-card .sa-tasti button")[0]; b.scrollIntoView({block: "end"}); await new Promise(r => setTimeout(r, 700));
    const q = b.getBoundingClientRect(), fuori = []; for (const fx of [.1, .5, .9]) { const e = document.elementFromPoint(q.left + q.width * fx, q.top + q.height / 2); if (e !== b && !b.contains(e)) fuori.push(e ? e.id || String(e.className).slice(0, 30) : "niente"); } return fuori; });
  vero(!sopra.length, "sopra «Contatta» c'è " + sopra.join(", "));
  await passo(h, "auto_contatta_in_fondo", {attesa: 0});
  /* tornando su, dove non c'è niente da coprire, il cerchio di Jarvis c'è di nuovo */
  await su(h, 0); await h.page.waitForTimeout(700);
  vero(await h.page.evaluate(() => { const f = document.getElementById("st-fab"), b = f.getBoundingClientRect(); return !f.hidden && b.top < innerHeight - 20; }), "in cima alla pagina il cerchio di Jarvis non torna");
});

if (process.argv[2] === "--elenco") { process.stdout.write(JSON.stringify(SC.map(s => s.nome))); process.exit(0); }
(async () => {
  if (FOTO) fs.mkdirSync(FOTO, {recursive: true});
  const browser = await MOTORE.launch();
  const risultati = [];
  for (const s of SC.filter(s => !SOLO || s.nome.includes(SOLO))) {
    let h = null; const err = [];
    try { h = await apriT(browser, s.opt); h.nomeScenario = s.nome; await s.fn(h); await h.page.waitForTimeout(80); }
    catch (e) { err.push(String(e && e.message || e).split("\n")[0]); try { if (h) await foto(h, "ERRORE"); } catch (x) {} }
    try { if (h) err.push(...await controlliFinali(h)); } catch (e) { err.push("controlli: " + e.message); }
    try { if (h) await h.ctx.close(); } catch (e) {}
    risultati.push({nome: s.nome, ok: !err.length, errori: [...new Set(err)]});
  }
  await browser.close();
  const testo = JSON.stringify({scenari: risultati}, null, 1);
  if (OUT === "-") process.stdout.write(testo); else fs.writeFileSync(OUT, testo);
  const ko = risultati.filter(r => !r.ok);
  process.stderr.write(`scenari ${risultati.length}, falliti ${ko.length}\n` + ko.map(r => ` - ${r.nome}: ${r.errori.join(" ; ")}`).join("\n") + "\n");
})().catch(e => { process.stderr.write("ERRORE " + (e.stack || e) + "\n"); process.exit(2); });
