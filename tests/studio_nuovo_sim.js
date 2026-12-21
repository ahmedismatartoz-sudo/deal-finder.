/* Skovo Studio, aspetto nuovo: giro automatico in Chromium (Playwright) con i dati finti di docs/anteprima_nuovo/dati.js.
   Uso: node tests/studio_nuovo_sim.js [risultati.json]    (--elenco: solo i nomi; NX_SOLO=parte-del-nome: solo quelli)
   Ogni controllo apre la pagina in un contesto nuovo e alla fine guarda sempre: nessun errore JavaScript, nessuno
   scorrimento orizzontale, nessun HTML iniettato. Dentro ci sono i guasti trovati il 21/12: se tornano, qui diventa rosso. */
"use strict";
const fs = require("fs"), path = require("path");
const W = path.resolve(__dirname, ".."), ST = W + "/dealfinder/web/static/scovo", BASE = "http://studio.test";
const Dati = require(W + "/docs/anteprima_nuovo/dati.js");
const MOD = ["studio_prezzi", "studio_posta", "studio_notifiche", "studio_crm", "studio_video", "studio_officina", "studio_passaggi", "studio_auto", "studio_portali", "studio_browser", "studio_conti", "studio_su_misura", "studio_tutto", "studio_social", "studio_sito", "studio_permuta", "studio_b2b", "studio_chat", "studio_proattivo", "studio_assistente", "studio_planner", "studio_inbox"];
const NUOVI = ["studio_nuovo_sfera", "studio_nuovo", "studio_nuovo_jarvis", "studio_nuovo_sezioni", "studio_nuovo_comodo", "studio_nuovo_moto", "studio_nuovo_palco", "studio_nuovo_guscio", "studio_scene_officina", "studio_scene_auto", "studio_scene_clienti", "studio_scene_vetrina"];
const TIPI = {".js": "application/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png", ".woff2": "font/woff2"};
const XSS = '<img src=x onerror="window.__xss=1"><script>window.__xss=1</script>', LUNGO = "Sostituzione-completa-della-frizione-e-del-volano-bimassa " + "con revisione generale ".repeat(12);
const VP = {pc: {viewport: {width: 1440, height: 900}}, pc1024: {viewport: {width: 1024, height: 768}}, tel: {viewport: {width: 390, height: 844}, isMobile: true, hasTouch: true}, tel360: {viewport: {width: 360, height: 740}, isMobile: true, hasTouch: true}};
let browser = null;

/* o: vp, classico, mem (localStorage), dati(m, p, q, corpo) -> undefined = quelli finti, {stato, corpo, attesa} = risposta scelta,
   ora: "HH:MM" (di base 10:24), via: niente memoria di base, riduci, ua */
async function apri(o = {}) {
  if (!browser || !browser.isConnected()) browser = await require("playwright").chromium.launch();
  const c = await browser.newContext({...VP[o.vp || "pc"], locale: "it-IT", timezoneId: "Europe/Rome", reducedMotion: o.riduci ? "reduce" : "no-preference", ...(o.ua ? {userAgent: o.ua} : {})});
  c.setDefaultTimeout(12000); const p = await c.newPage(), err = [], req = [];
  p.on("pageerror", e => err.push(e.message + " " + (e.stack || "").split("\n")[1]));
  const d = new Date(), [h, m] = (o.ora || "10:24").split(":"); d.setHours(h, m, 0);
  if (o.orologio) { await p.clock.install({time: d}); } else await p.clock.setFixedTime(d);
  await c.addInitScript(mem => { try { for (const [k, v] of Object.entries(mem)) if (localStorage.getItem("scovo." + k) == null) localStorage.setItem("scovo." + k, JSON.stringify(v)); } catch (e) {} },
    {token: "demo", "studio.ascolto": "tocco", ...(o.via ? {} : {"studio.benvenuto": 1, "studio.jarvis.chiuso": true}), "studio.briefing": giorno(d), "studio.giornata": giorno(d), ...(o.mem || {})});
  await c.route("**/*", async r => {
    const u = new URL(r.request().url()); if (u.host !== "studio.test") return r.fulfill({status: 204, body: ""});
    if (u.pathname === "/studio") return r.fulfill({contentType: "text/html; charset=utf-8", body: pagina(o.classico)});
    if (u.pathname.startsWith("/static/scovo/")) { const f = ST + "/" + u.pathname.slice(14); return fs.existsSync(f) ? r.fulfill({contentType: TIPI[path.extname(f)] || "application/octet-stream", body: fs.readFileSync(f)}) : r.fulfill({status: 404, body: ""}); }
    const met = r.request().method(), pp = u.pathname.replace("/api/studio", ""), corpo = r.request().postData(); req.push(met + " " + pp + u.search + (corpo ? " " + corpo : ""));
    let x = o.dati ? await o.dati(met, pp, u.searchParams, corpo) : undefined, stato = 200;
    if (x && x.stato !== undefined && x.risposta) { if (x.attesa) await new Promise(s => setTimeout(s, x.attesa)); stato = x.stato; x = x.corpo; }
    else if (x === undefined) { x = Dati(met, u.pathname, u.searchParams, corpo); if (x == null) { stato = 404; x = {error: "non disponibile"}; } }
    return r.fulfill({status: stato, contentType: "application/json", body: x === undefined ? "" : JSON.stringify(x)}).catch(() => {});
  });
  await p.goto(BASE + "/studio"); if (!o.orologio) await pronta(p); await p.waitForTimeout(o.att || 700);
  return {c, p, err, req};
}
const risposta = (stato, corpo, attesa) => ({risposta: true, stato, corpo, attesa});
const giorno = d => d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
function pagina(classico) {
  let h = fs.readFileSync(ST + "/studio.html", "utf8").replace(/__V__/g, "x").replace("</head>", MOD.map(m => `<script src="/static/scovo/${m}.js" defer></script>`).join("") + "</head>");
  if (classico) return h;
  return h.replace("<html ", '<html class="nx" ').replace(/<link[^>]*studio_argento\.css[^>]*>/, m => NUOVI.map(n => m.replace("studio_argento", n)).join(""))
    .replace(/<script[^>]*studio_argento\.js[^>]*><\/script>/, m => NUOVI.map(n => m.replace("studio_argento", n)).join(""));
}
/* la macchina può essere carica: si aspetta la sezione disegnata, poi il tempo chiesto */
const pronta = p => p.waitForFunction(() => { const x = document.getElementById("st-pannello"); return !x || (x.dataset.tab && !x.hasAttribute("aria-busy")); }, null, {timeout: 8000, polling: 50}).catch(() => {});
const vai = async (p, tab, ms = 500) => { await p.evaluate(t => document.querySelector(`#st-tabs [data-tab="${t}"]`).click(), tab); if (ms > 200) await pronta(p); await p.waitForTimeout(ms); };

/* ---------- i controlli: [nome, opzioni di apri, funzione] ---------- */
const PROVE = [], prova = (nome, o, fn) => PROVE.push([nome, o, fn]);
const deve = (ok, cosa) => { if (!ok) throw new Error(cosa); };
const visti = (p, sel) => p.evaluate(s => [...document.querySelectorAll(s)].filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== "hidden"; }).length, sel);
const testo = (p, sel) => p.evaluate(s => (document.querySelector(s) || {}).textContent || "", sel);
const dato = (p, extra) => (m, pp, q, c) => pp === p ? extra : undefined;
const finto = (p, q = "") => Dati("GET", "/api/studio" + p, new URLSearchParams(q), "");
const scrivi = JSON.stringify;
/* ogni testo delle risposte sporcato (HTML o lunghissimo), tranne date, stati, chiavi e link */
const FERMI = /^(id|stato|tipo|chiave|inizio|data|scadenza|consegna_il|giorno|link|whatsapp|url|foto|ora|quando|creato|ricevuto|prossimo_il|direzione|rete|reti|canale|periodo|sel|gruppo|titolo_|vietato|testo_|indirizzo|dove|carb|cambio|formato|visto_dal|entrata|come|fonte|punti|interfaccia|token|area|aggiornato|aggiornato_al|esito|servizio|ruolo|livello|rischio|chi_ultimo|da|stato_testo|stato_nome|stato_frase|tipo_testo)$/;
const sporca = (x, s, k = "") => Array.isArray(x) ? (FERMI.test(k) ? x : x.map(y => sporca(y, s, k))) : x && typeof x === "object" ? Object.fromEntries(Object.entries(x).map(([a, b]) => [a, FERMI.test(a) ? b : sporca(b, s, a)])) : typeof x === "string" && !FERMI.test(k) ? x + " " + s : x;
const tutteSezioni = p => p.evaluate(() => [...document.querySelectorAll("#st-tabs [data-tab]")].map(b => b.dataset.tab));
const PRIME = ["oggi", "officina", "agenda", "stock", "crm"];
const TUTTO_VUOTO = (m, p) => m !== "GET" ? undefined : ({"/avvisi": {avvisi: []}, "/riepilogo": {data: "21/12/2026", appuntamenti_oggi: [], lavori_aperti: 0, auto_in_vendita: 0}, "/agenda": {appuntamenti: []}, "/lavori": {lavori: []}, "/stock": {auto: []}, "/crm/trattative": {trattative: [], conteggi: {}}})[p];
const trascina = (p, da, a) => p.evaluate(([x, y]) => { const s = document.querySelector(x), c = document.querySelector(y), d = new DataTransfer(), e = (t, n) => n.dispatchEvent(new DragEvent(t, {bubbles: true, cancelable: true, dataTransfer: d})); e("dragstart", s); e("dragover", c); e("drop", c); e("dragend", s); }, [da, a]);

/* --- niente funzioni perse rispetto alla pagina classica --- */
for (const vp of ["pc", "tel"]) prova("oggi: tutto quello che c'era (" + vp + ")", {vp}, async ({p}) => {
  for (const s of ['[data-az="briefing"]', ".pg-subito [data-az=accetta]", ".pg-subito [data-pm-nuova]", ".pg-subito [data-pg-prom]", '#st-pannello [data-tab="magazzino"]', ".pg-consegne [data-lavoro]", '.pg-consegne [data-tab="consegne"]', "[data-letto]", "[data-pg-tutti]", "[data-app-fatto]", 'a[href^="https://wa.me"]', "#nx-m-stk", "#nx-m-inc"]) await p.locator(s).first().waitFor({state: "visible", timeout: 5000}).catch(() => deve(false, "manca " + s));
  deve((await testo(p, "#nx-m-inc")).includes("1.270 €"), "da incassare non riempito");
  deve(/Fiat Panda/.test(await testo(p, ".nx-app small")), "manca il veicolo sull'appuntamento");
});
prova("oggi: «Riepilogo a voce» fa partire la giornata", {}, async ({p, req}) => { await p.click(".nx-riep"); await p.waitForTimeout(500); deve(req.some(r => /giornata/.test(r)), "nessuna richiesta della giornata"); });
prova("oggi: la campanella porta a «Da fare»", {vp: "tel"}, async ({p}) => { await vai(p, "conti", 900); await p.evaluate(() => scrollTo(0, 600)); await p.click("#st-avvisi-btn"); await p.waitForTimeout(1500);
  const y = await p.evaluate(() => { const a = document.querySelector(".nx-dafare"); return a ? a.getBoundingClientRect().top : -1; }); deve(y >= 40 && y < 600, "avvisi fuori vista: " + y); });
prova("oggi: «Fai subito» non salta quando la sezione si ridisegna", {}, async ({p}) => {
  await p.waitForSelector(".pg-subito"); await p.waitForTimeout(400); await p.evaluate(() => { window.__salti = []; const p = document.getElementById("st-pannello"); new MutationObserver(() => { const v = p.querySelector(".nx-vista"); if (v) window.__salti.push(!!p.querySelector(".pg-subito")); }).observe(p, {childList: true}); });
  await p.evaluate(() => window.Studio.rendiTab()); await p.waitForTimeout(500); const s = await p.evaluate(() => window.__salti); deve(s.length && s.every(Boolean), "la fila sparisce per un attimo: " + s);
  deve(await p.evaluate(() => document.querySelectorAll(".pg-subito").length) === 1, "fila doppia"); deve(!(await visti(p, ".pm-grande")), "tastone in più"); });
prova("stock: Jarvis riempie la ricerca, che resta dopo un ridisegno", {}, async ({p}) => {
  await p.evaluate(() => window.Studio.vaiA("stock", "golf")); await p.waitForTimeout(1200); deve(await visti(p, ".nx-auto") === 1, "la ricerca di Jarvis non filtra");
  await p.evaluate(() => window.Studio.rendiTab()); await p.waitForTimeout(400); deve(await visti(p, ".nx-auto") === 1 && await p.inputValue("#pg-stock-q") === "golf", "la ricerca si perde");
  await p.fill("#pg-stock-q", "zzz"); deve(await visti(p, ".nx-niente") === 1, "nessun avviso se non si trova niente"); });
prova("stock: cambio prezzo e vendita sotto la riga", {}, async ({p}) => { await vai(p, "stock"); await p.click(".nx-auto [data-pg-apri=prezzo]"); deve(await visti(p, ".pg-form input"), "niente modulo prezzo"); deve(await visti(p, 'a[href="/gestionale"]'), "manca il gestionale"); });
prova("stock: finite le bozze l'elenco torna intero", {mem: {"nx.stock": "bozze"}}, async ({p}) => { await vai(p, "stock"); deve(await visti(p, ".nx-auto") === 9, "elenco vuoto senza un tasto acceso"); });
prova("clienti: filtri e ricerca in elenco", {}, async ({p, req}) => { await vai(p, "crm"); await p.click('[data-nx-seg=clienti] [data-v=elenco]'); await p.waitForTimeout(500);
  for (const k of ["aperte", "da_richiamare", "scadute", "vinto", "perso", "tutte"]) deve(await visti(p, `[data-crm-filtro=${k}]`), "manca il filtro " + k);
  await p.fill("#crm-cerca input", "villa"); await p.press("#crm-cerca input", "Enter"); await p.waitForTimeout(400); deve(req.some(r => /testo=villa/.test(r)), "la ricerca non parte"); });
prova("clienti: più di 30 in una colonna restano raggiungibili", {dati: (m, p) => p === "/crm/trattative" ? {conteggi: {nuovo: 70}, trattative: Array.from({length: 70}, (_, i) => ({id: i, cliente_id: i, cliente: "Cliente " + i, stato: "nuovo", valore: 100}))} : undefined}, async ({p}) => {
  await vai(p, "crm"); deve(await visti(p, ".nx-tr") === 30, "colonna troppo lunga"); await p.click("[data-nx-tutte]"); await p.waitForTimeout(500); deve(await visti(p, "[data-crm-cliente]") === 70, "gli altri non si vedono"); });
prova("agenda: senza ora, con lo spazio al posto della T e fuori dai 7 giorni si vedono tutti", {dati: (m, p) => { const g = giorno(new Date()); return p === "/agenda" ? {appuntamenti: [{id: 1, titolo: "Con spazio", inizio: g + " 10:00:00", fonte: "studio"}, {id: 2, titolo: "Tutto il giorno", inizio: g, fonte: "studio"}, {id: 3, titolo: "Da fissare", fonte: "studio"}, {id: 4, titolo: "Molto lontano", inizio: "2031-01-02T09:00:00", fonte: "studio"}]} : undefined; }}, async ({p}) => {
  await vai(p, "agenda"); const t = await testo(p, "#st-pannello"); for (const x of ["Con spazio", "Tutto il giorno", "Da fissare", "Molto lontano"]) deve(t.includes(x), "sparito: " + x); deve(await visti(p, ".nx-ev") === 1, "ora con lo spazio non capita"); });
prova("telefono: Occasioni accende «Altro»", {vp: "tel"}, async ({p}) => { await vai(p, "auto"); deve(await p.evaluate(() => document.querySelector("[data-altro]").classList.contains("qui")), "nessun tasto acceso"); });
for (const vp of ["pc", "tel"]) prova("primo giorno, account vuoto (" + vp + ")", {vp, via: true, dati: TUTTO_VUOTO}, async ({p}) => {
  for (const s of [".st-guida", ".st-benv", ".st-inizia [data-az=accetta]", ".pg-subito"]) deve(await visti(p, s), "manca " + s);
  const t = await testo(p, "#st-pannello"); deve(!/basso a destra|a sinistra/.test(t), "istruzioni della pagina vecchia"); await p.click("[data-guida=avanti]"); await p.waitForTimeout(100); deve(!/Stock e Occasioni/.test(await testo(p, ".st-guida")), "barra descritta male");
  for (const s of PRIME) { await vai(p, s); deve(await visti(p, "#st-pannello .st-card"), "sezione vuota senza niente: " + s); } });

/* --- Su misura --- */
const conMisura = i => (m, p) => p === "/su_misura" ? {...finto("/su_misura"), interfaccia: i} : undefined;
prova("su misura: riquadri e tasti di Oggi tolti e rinominati", {dati: conMisura({nascosti: ["oggi.agenda", "oggi.numeri", "oggi.riepilogo_voce", "scheda.agenda"], etichette: {"oggi.avvisi": "Cose urgenti", "scheda.officina": "🔧 Meccanica"}})}, async ({p}) => {
  deve(!(await visti(p, "[data-sm-punto='oggi.agenda']")) && !(await visti(p, ".nx-strip")) && !(await visti(p, ".nx-riep")), "tolto ma si vede"); deve(await testo(p, ".nx-dafare h2") === "Cose urgenti", "non rinominato");
  deve(!(await visti(p, '#st-tabs [data-tab="agenda"]')), "sezione tolta ma c'è"); await vai(p, "officina"); deve((await testo(p, ".nx-testa h1")).includes("Meccanica"), "titolo della sezione col nome vecchio");
  const n = await p.evaluate(async () => { let n = 0; const o = new MutationObserver(r => n += r.length); o.observe(document.body, {childList: true, subtree: true}); await new Promise(s => setTimeout(s, 800)); return n; }); deve(n < 30, "giro senza fine tra nomi e icone: " + n); });
prova("su misura: «Modifica la pagina» sceglie i riquadri nuovi", {}, async ({p}) => { await p.click(".nxg-fondo"); await p.click("[data-sm-punto='oggi.avvisi'] h2"); await p.waitForTimeout(200); deve(/Avvisi/.test(await testo(p, "#sm-barra")), "il riquadro non si sceglie"); deve(await visti(p, "[data-sm-az=nascondi]"), "manca Togli"); });
prova("su misura: dal telefono si modifica anche Oggi (da «Altro»)", {vp: "tel"}, async ({p}) => { await p.click("#st-tabs [data-altro]"); await p.waitForTimeout(300); await p.click(".nx-modp"); await p.waitForTimeout(300); deve(await visti(p, "#sm-barra") && !(await visti(p, "#st-altro")), "modifica non parte"); await p.click(".nx-dafare h2"); await p.waitForTimeout(200); deve(/Avvisi/.test(await testo(p, "#sm-barra")), "il riquadro non si sceglie"); await p.click("#sm-barra [data-sm=fine]"); });
prova("colonna: la pillola segue la sezione anche se sopra se ne toglie una", {}, async ({p}) => { await vai(p, "stock", 700); const d = () => p.evaluate(() => { const a = document.querySelector(".nxg-palla").getBoundingClientRect(), b = document.querySelector('.nxg-voci button[aria-current="true"]').getBoundingClientRect(); return Math.abs(a.top - b.top); }), fino = async () => { let x = 99; for (let i = 0; i < 20 && x >= 2; i++) { await p.waitForTimeout(120); x = await d(); } return x; };
  deve(await fino() < 2, "pillola fuori posto"); await p.evaluate(() => document.querySelectorAll("#st-tabs button[data-tab]").forEach(b => window.Studio.gruppoDi(b.dataset.tab) === "officina" && b.classList.add("sm-via"))); deve(await fino() < 2, "pillola rimasta indietro"); });

/* --- il palco: accanto a Jarvis, sulla stessa pagina, mai una schermata sopra --- */
const RICORDA = {risposta: "Va bene, te lo ricordo domani alle 17.", auto: [], germania: [], link: [], azione: null, passi: ["promemoria"], aggiorna: [], scene: [{tipo: "promemoria", id: 7, testo: "Chiamare Marco Villa", quando: "22/12 17:00", quando_frase: "domani alle 17:00"}]};
for (const vp of ["pc", "tel"]) for (const sez of ["oggi", "stock"]) prova(`palco: la voce dal vivo fa partire la scena accanto a Jarvis (${sez}, ${vp})`, {vp}, async ({p}) => { if (sez !== "oggi") await vai(p, sez, 700);
  await p.evaluate(() => { window.Jarvis.vai("ascolto", {da: "voce"}); window.Jarvis.vai("pensa", {da: "voce", perche: "domanda a voce"}); }); await p.waitForTimeout(300); deve(await p.evaluate(() => document.getElementById("palco").hidden), "si apre già mentre ci pensa");
  await p.evaluate(r => { window.Jarvis.vai("riposo"); window.Studio.mostraRisposta(r, {domanda: "ricordami di chiamare Marco domani alle 17"}); }, RICORDA); await p.waitForTimeout(4200);
  const x = await p.evaluate(() => { const d = document.getElementById("palco"), q = d.getBoundingClientRect(); return {su: !d.hidden, testo: d.querySelector(".nxp-scena").textContent, casa: d.classList.contains("casa"), parte: q.width * q.height / (innerWidth * innerHeight), foglio: window.Jarvis.foglio, tab: S.tab}; });
  deve(x.su && /22 dicembre|17:/.test(x.testo), "la scena non si vede"); deve(x.casa === (sez === "oggi"), "è nel posto sbagliato"); deve(x.parte < .62, "copre la pagina"); deve(!x.foglio, "si è aperta la conversazione"); deve(x.tab === sez, "ha cambiato sezione");
  await p.waitForTimeout(8000); deve(await p.evaluate(() => document.getElementById("palco").hidden && !document.querySelector(".recita")), "non torna al suo posto"); });
prova("palco: scritto dal campo di Oggi, la conversazione non si apre; il suo tasto la apre", {vp: "tel"}, async ({p}) => { await p.fill("#nxj-testo-oggi", "mostrami tre auto"); await p.keyboard.press("Enter"); await p.waitForTimeout(1800); deve(await p.evaluate(() => !document.getElementById("palco").hidden && !window.Jarvis.foglio && S.tab === "oggi" && document.querySelectorAll(".nxp-carta").length === 3), "le auto non sono accanto a lui");
  await p.click(".nxp-x"); await p.waitForTimeout(900); deve(await p.evaluate(() => document.getElementById("palco").hidden), "la X non chiude"); await p.click(".nxj-centro .nxj-invia"); await p.waitForTimeout(500); deve(await p.evaluate(() => window.Jarvis.foglio), "la conversazione non si apre dal suo tasto"); });

/* --- una conversazione a voce intera: collegamento finto, eventi come quelli di OpenAI Realtime --- */
const VOCE_LIVE = (m, p) => p === "/voce-live/stato" ? {permesso: true, chiave: true, attiva: true, voce: "marin", velocita: 1, tono: "normale", voci: [], toni: []} : p === "/voce-live/sessione" ? {chiave: "finta", modello: "gpt-realtime"} : undefined;
async function parla(p) {
  await p.evaluate(() => { window.SPEDITI = []; Object.defineProperty(navigator, "mediaDevices", {value: {getUserMedia: async () => ({getTracks: () => [{stop() {}}]})}, configurable: true});
    window.RTCPeerConnection = class { constructor() { this.connectionState = "connected"; } addTrack() {} close() {} createDataChannel() { return window.CANALE = {readyState: "open", send: x => window.SPEDITI.push(JSON.parse(x)), close() {}}; } async createOffer() { return {sdp: "x"}; } async setLocalDescription() {} async setRemoteDescription() { window.CANALE.onopen(); } };
    return window.VoceLive.parti(); });
  return {ev: (...e) => p.evaluate(e => e.forEach(x => window.CANALE.onmessage({data: JSON.stringify(x)})), e),
    dice: async (io, lui, chiama) => { await p.evaluate(([io, lui, chiama]) => { const m = x => window.CANALE.onmessage({data: JSON.stringify(x)}); m({type: "input_audio_buffer.speech_started"}); m({type: "conversation.item.input_audio_transcription.completed", transcript: io}); if (lui) m({type: "response.output_audio_transcript.done", transcript: lui});
      m({type: "response.done", response: {output: chiama ? [{type: "function_call", name: "chiedi_a_jarvis", call_id: "c1", arguments: JSON.stringify({richiesta: io})}] : []}}); }, [io, lui, chiama]); }};
}
const vistaP = p => p.evaluate(() => { const d = document.getElementById("palco"); return {su: !d.hidden, attesa: !!d.querySelector(".nxp-attesa"), carte: [...d.querySelectorAll(".nxp-carta h3")].map(x => x.textContent), testo: d.querySelector(".nxp-scena").textContent, dice: d.querySelector(".nxp-dice").textContent, casa: d.classList.contains("casa"), tab: S.tab, foglio: window.Jarvis.foglio}; });
for (const vp of ["pc", "tel"]) prova(`voce dal vivo: le auto e l'agenda che sa già da sola fanno partire la scena (${vp})`, {vp, dati: VOCE_LIVE}, async ({p, req}) => { const v = await parla(p);
  await v.dice("mostrami tre auto", "Allora, hai la Golf, la 500 e la Yaris."); await p.waitForTimeout(1900); let x = await vistaP(p); deve(x.su && x.casa && x.carte.length === 3 && /Golf/.test(x.carte.join()), "le auto non escono: " + JSON.stringify(x)); deve(!req.some(r => /\/chiedi/.test(r)), "non doveva servire il cervello");
  await v.dice("cosa ho in agenda oggi?", "Oggi hai quattro appuntamenti."); await p.waitForTimeout(3200); x = await vistaP(p); deve(x.su && !x.carte.length && /11:00/.test(x.testo), "l'agenda non esce: " + JSON.stringify(x)); });
prova("voce dal vivo: si muove subito, poi arriva la scena vera", {vp: "tel", dati: async (m, p) => { if (p === "/chiedi") await new Promise(r => setTimeout(r, 1500)); return VOCE_LIVE(m, p); }}, async ({p}) => { const v = await parla(p); await v.dice("ricordami domani di chiamare l'assicurazione", "Un attimo.", true); await p.waitForTimeout(700); let x = await vistaP(p); deve(x.su && x.attesa && x.casa, "non si muove mentre ci pensa"); await p.waitForTimeout(5200); x = await vistaP(p); deve(x.su && !x.attesa && /assicurazione/i.test(x.testo), "la scena vera non arriva: " + JSON.stringify(x)); });
prova("voce dal vivo: se dice «fatto» senza aver fatto niente, lo si manda al cervello", {dati: VOCE_LIVE}, async ({p}) => { const v = await parla(p); await v.dice("ricordami domani alle dieci di chiamare Marco", "Va bene, te lo ricordo domani alle dieci."); await p.waitForTimeout(600);
  deve(await p.evaluate(() => window.SPEDITI.some(x => x.type === "response.create" && x.response && x.response.tool_choice.name === "chiedi_a_jarvis")), "non lo rimanda"); deve(!/22 dicembre/.test((await vistaP(p)).testo), "mostra come fatta una cosa non fatta"); await v.dice("ricordami una cosa", "Certo, cosa ti ricordo?"); await p.waitForTimeout(300); deve(await p.evaluate(() => window.SPEDITI.filter(x => x.response).length === 1), "insiste anche quando sta chiedendo"); });
prova("voce dal vivo: ciao e grazie non aprono niente nelle altre sezioni", {dati: VOCE_LIVE}, async ({p}) => { await vai(p, "stock", 700); const v = await parla(p); await v.dice("ciao Jarvis", "Ciao Marco, dimmi tutto."); await p.waitForTimeout(700); deve(!(await vistaP(p)).su, "si apre per un saluto"); });

/* --- casi cattivi --- */
for (const vp of ["pc", "tel360"]) for (const [nome, s] of [["HTML nei dati", XSS], ["testi lunghissimi", LUNGO]]) prova(`${nome} in tutte le sezioni (${vp})`, {vp, dati: (m, p, q, c) => { const x = Dati(m, "/api/studio" + p, q, c); return x == null ? undefined : p === "/su_misura" ? x : sporca(x, s); }}, async ({p}) => {
  for (const t of await tutteSezioni(p)) { await vai(p, t, 260); const w = await p.evaluate(() => [document.documentElement.scrollWidth - innerWidth, !!window.__xss]); deve(!w[1], "HTML eseguito in " + t); deve(w[0] <= 1, `${t}: la pagina scorre di lato di ${w[0]} px`); } });
for (const [nome, r] of [["500", () => risposta(500, {error: "Traceback KeyError"})], ["vuoto", () => risposta(200, undefined)], ["null", () => risposta(200, null)], ["elenchi null e voci null", null]]) prova("server che risponde " + nome, {dati: (m, p, q, c) => p === "/info" ? undefined : r ? r() : p === "/lavori" ? {lavori: [null, {id: 1}]} : p === "/stock" ? {auto: [null, {id: 1, foto: null}]} : p === "/agenda" ? {appuntamenti: [null, {id: 4}]} : p === "/avvisi" ? {avvisi: [null, {id: 3}]} : p === "/crm/trattative" ? {trattative: [null, {id: 1}], conteggi: {nuovo: 1}} : p === "/riepilogo" ? {lavori_aperti: 1} : undefined}, async ({p}) => {
  for (const s of PRIME) { await vai(p, s, 350); const t = await testo(p, "#st-pannello"); deve(t.trim(), "sezione bianca: " + s); deve(!/undefined|NaN|\[object|Traceback/.test(t), s + ": " + t.slice(0, 200)); if (!r) deve(!(await visti(p, ".st-errore")), "errore per una voce vuota in " + s); } });
prova("server lento: vince l'ultima sezione scelta", {dati: async (m, p) => { if (p === "/lavori") await new Promise(s => setTimeout(s, 900)); return undefined; }, att: 2200}, async ({p}) => { await p.evaluate(() => { for (const t of ["officina", "agenda", "officina", "stock"]) document.querySelector(`#st-tabs [data-tab="${t}"]`).click(); }); await p.waitForTimeout(1500); deve(await visti(p, ".nx-stock") && !(await visti(p, ".nx-officina")), "è rimasta la sezione sbagliata"); deve(await testo(p, ".nx-testa h1") === "Stock", "titolo sbagliato"); });
prova("200 auto e 60 schede", {dati: (m, p) => p === "/stock" ? {auto: Array.from({length: 200}, (_, i) => ({id: i, marca: "Fiat", modello: "Panda " + i, giorni: i, prezzo: 1000 + i, margine_previsto: i, targa: "AA" + i + "BB"})), totale: 200} : p === "/lavori" ? {lavori: Array.from({length: 60}, (_, i) => ({id: i + 1, numero: i, marca: "Fiat", modello: "Panda", stato: ["aperto", "in_lavorazione", "attesa_ricambi", "pronto"][i % 4], totale: 10}))} : undefined}, async ({p}) => {
  const t0 = Date.now(); await vai(p, "stock", 0); await p.waitForSelector(".nx-auto:nth-of-type(200)", {state: "attached"}).catch(() => {}); await p.waitForTimeout(300); deve(await visti(p, ".nx-auto") === 200, "auto mancanti"); await vai(p, "officina", 600); deve(await visti(p, ".nx-sch") === 60, "schede mancanti"); deve(Date.now() - t0 < 6000, "troppo lento"); });
prova("bacheca: il server dice di no, la scheda torna al suo posto", {dati: (m, p) => m === "POST" && /\/lavori\/1\/stato/.test(p) ? {ok: false, motivo: "Prima chiudi le ore"} : undefined}, async ({p}) => { await vai(p, "officina"); await trascina(p, '.nx-sch[data-lavoro="1"]', '.nx-colonna[data-stato=pronto]'); await p.waitForTimeout(500);
  deve(await visti(p, '.nx-colonna[data-stato=in_lavorazione] .nx-sch[data-lavoro="1"]'), "scheda rimasta nella colonna sbagliata"); deve(/Prima chiudi/.test(await testo(p, "#st-toast")), "motivo non detto"); });
prova("bacheca: spostata, cambia stato e tasti", {}, async ({p, req}) => { await vai(p, "officina"); await trascina(p, '.nx-sch[data-lavoro="1"]', '.nx-colonna[data-stato=pronto]'); await p.waitForTimeout(500);
  deve(req.some(r => r.includes('/lavori/1/stato {"stato":"pronto"}')), "niente richiesta"); deve(await visti(p, '.nx-colonna[data-stato=pronto] .nx-sch[data-lavoro="1"] [data-pg-avvisa]'), "tasti vecchi"); });
prova("bacheca: il tasto «Pronta» porta la scheda in Pronte", {}, async ({p}) => { await vai(p, "officina"); await p.click('.nx-sch[data-lavoro="1"] [data-pg-pronta]'); await p.waitForTimeout(500); deve(await visti(p, '.nx-colonna[data-stato=pronto] .nx-sch[data-lavoro="1"]'), "la scheda resta in lavorazione"); deve(await testo(p, ".nx-colonna[data-stato=pronto] h3 span") === "3", "conteggio vecchio"); });
prova("clienti: trascinare una trattativa non tocca l'officina", {}, async ({p, req}) => { await vai(p, "crm"); await trascina(p, ".nx-tr", ".nx-colonna:last-of-type"); await p.waitForTimeout(300); deve(!req.some(r => /\/lavori\/.*stato/.test(r)), "cambiato lo stato di una scheda di officina"); });
prova("doppio clic su «fatto»: niente errori", {}, async ({p}) => { await p.dblclick("[data-app-fatto]"); await p.waitForTimeout(500); deve(await visti(p, ".nx-oggi"), "Oggi sparita"); });
for (const vp of ["pc", "tel"]) prova("usciti dall'account: solo «Entra» (" + vp + ")", {vp, dati: dato("/stock", risposta(401, {error: "Sei entrato da un altro dispositivo"}))}, async ({p}) => { await vai(p, "stock", 700); deve(await visti(p, ".st-login a.st-btn"), "manca Entra"); deve(/altro dispositivo/.test(await testo(p, ".st-login")), "manca il perché"); for (const s of ["#nx-jarvis", ".st-tabs", ".st-fab", ".st-jarvis"]) deve(!(await visti(p, s)), "resta " + s); });
prova("parole dei clienti: le faccine restano", {dati: dato("/inbox", {conversazioni: [{id: 1, nome: "Anna", canale: "WhatsApp", ultimo: "👍", quando: "ieri", chi_ultimo: "cliente"}], canali: [], non_letti: 0})}, async ({p}) => { await vai(p, "inbox"); deve((await testo(p, ".ib-t small")).includes("👍"), "messaggio svuotato"); });

/* --- tempo, rotazione, movimento --- */
prova("pagina aperta a mezzanotte: Oggi cambia giorno", {orologio: true, ora: "23:58"}, async ({p, req}) => { const prima = await testo(p, ".nx-testa p"), n = req.filter(r => /riepilogo/.test(r)).length; await p.clock.runFor(4 * 60000); await p.waitForTimeout(500); await p.clock.runFor(1000); deve(await testo(p, ".nx-testa p") !== prima, "data di ieri"); deve(req.filter(r => /riepilogo/.test(r)).length > n, "dati di ieri"); });
prova("tornati dopo un po': si rilegge, ma non mentre si scrive", {orologio: true}, async ({p, req}) => { const sfondo = async min => { await p.evaluate(() => { Object.defineProperty(document, "hidden", {value: true, configurable: true}); document.dispatchEvent(new Event("visibilitychange")); }); await p.clock.runFor(min * 60000); await p.evaluate(() => { delete document.hidden; document.dispatchEvent(new Event("visibilitychange")); }); await p.clock.runFor(1500); await p.waitForTimeout(300); };
  const n = () => req.filter(r => r === "GET /stock").length; await vai(p, "stock", 100); await p.clock.runFor(800); await p.waitForTimeout(300); const a = n(); await sfondo(5); deve(n() > a, "dati vecchi"); await p.click(".nx-auto [data-pg-apri=prezzo]"); const b = n(); await sfondo(5); deve(n() === b && await visti(p, ".pg-form input"), "il modulo del prezzo si è chiuso da solo"); });
prova("telefono girato e finestra stretta", {vp: "tel"}, async ({p}) => { await vai(p, "officina"); await p.setViewportSize({width: 844, height: 390}); await p.waitForTimeout(400); deve(await visti(p, ".st-fab") && await visti(p, '#st-tabs [data-tab="oggi"]'), "barra persa di lato"); await p.setViewportSize({width: 1100, height: 800}); await p.waitForTimeout(700); deve(await visti(p, ".nx-bacheca") && await visti(p, ".nxg-palla"), "da largo resta la vista del telefono"); await p.setViewportSize({width: 390, height: 844}); await p.waitForTimeout(600); deve(!(await visti(p, ".nx-bacheca")), "bacheca sul telefono"); });
prova("iPhone: campi da almeno 16 px, sfondo e altezza", {vp: "tel", ua: "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Version/17.0 Mobile/15E148 Safari/604.1"}, async ({p}) => {
  for (const t of await tutteSezioni(p)) { await vai(p, t, 250); const x = await p.evaluate(() => [...document.querySelectorAll("input:not([type=checkbox]):not([type=radio]):not([type=range]):not([type=file]):not([type=hidden]),select,textarea")].filter(e => e.offsetWidth && parseFloat(getComputedStyle(e).fontSize) < 16).map(e => e.name || e.id || e.className)); deve(!x.length, `${t}: la pagina si ingrandisce toccando ${x}`); }
  deve(await p.evaluate(() => getComputedStyle(document.documentElement).backgroundColor === "rgb(240, 240, 243)" && getComputedStyle(document.body).backgroundColor === "rgb(240, 240, 243)"), "sfondo bianco dietro la pagina"); });
prova("disegno di Jarvis: fermo se non si vede, lento a riposo", {}, async ({p}) => { await vai(p, "stock", 1500); const n = await p.evaluate(async () => { let n = 0; const q = CanvasRenderingContext2D.prototype, v = q.clearRect; q.clearRect = function () { n++; return v.apply(this, arguments); }; await new Promise(s => setTimeout(s, 1000)); q.clearRect = v; return n; }); deve(n <= 40, "a riposo disegna " + n + " volte al secondo");
  await p.evaluate(() => { Object.defineProperty(document, "hidden", {value: true, configurable: true}); document.dispatchEvent(new Event("visibilitychange")); }); await p.waitForTimeout(400); const f = await p.evaluate(async () => { let n = 0; const q = CanvasRenderingContext2D.prototype, v = q.clearRect; q.clearRect = function () { n++; return v.apply(this, arguments); }; await new Promise(s => setTimeout(s, 600)); q.clearRect = v; return n; }); deve(!f, "disegna anche a pagina nascosta"); });
prova("«riduci movimento»: il volto si vede anche aprendo il pannello dopo", {riduci: true}, async ({p}) => { await p.evaluate(() => window.Jarvis.vai("chat", {foglio: true})); await p.waitForTimeout(500); deve(await p.evaluate(() => { const c = document.querySelector("#st-orb canvas"); return !c || c.getContext("2d").getImageData(0, 0, c.width, c.height).data.some(x => x); }), "cerchio vuoto"); });
prova("numeri che salgono: arrivano giusti e non svegliano gli altri moduli", {}, async ({p}) => { await vai(p, "stock", 0); const n = await p.evaluate(async () => { let n = 0; const o = new MutationObserver(r => n += r.length); await new Promise(s => setTimeout(s, 250)); o.observe(document.getElementById("st-pannello"), {childList: true, subtree: true}); await new Promise(s => setTimeout(s, 900)); return n; }); deve(n < 15, n + " cambi in un secondo"); deve((await testo(p, ".nx-stock .nx-strip")).replace(/\s+/g, " ").includes("160.400 €"), "cifra finale sbagliata"); });
prova("a riposo la pagina non lavora", {}, async ({p}) => { for (const s of ["oggi", "officina", "stock"]) { await vai(p, s, 1500); const n = await p.evaluate(async () => { let n = 0; const o = new MutationObserver(r => n += r.length); o.observe(document.documentElement, {childList: true, subtree: true, attributes: true, characterData: true}); await new Promise(s => setTimeout(s, 1000)); return n; }); deve(n < 12, `${s}: ${n} cambi al secondo senza motivo`); } });

async function gira() {
  const solo = process.env.NX_SOLO || "", out = process.argv[2], lista = PROVE.filter(([n]) => n.includes(solo));
  if (out === "--elenco") return console.log(scrivi(lista.map(x => x[0])));
  const ris = [];
  for (const [nome, o, fn] of lista) {
    let x = null, e = "";
    try { x = await apri(o); await fn(x);
      const f = await x.p.evaluate(() => [document.documentElement.scrollWidth - innerWidth, !!window.__xss]); if (f[0] > 1) e = "scorre di lato di " + f[0] + " px"; if (f[1]) e = "HTML eseguito"; if (x.err.length) e = "errore JavaScript: " + x.err[0]; }
    catch (y) { e = String(y.message || y).split("\n")[0]; if (x && x.err.length) e += " | JavaScript: " + x.err[0]; }
    if (x) await x.c.close().catch(() => {});
    ris.push({nome, ok: !e, errore: e}); console.log((e ? "NO  " : "ok  ") + nome + (e ? "  →  " + e : ""));
  }
  if (out) fs.writeFileSync(out, scrivi({scenari: ris}, null, 1));
  await browser?.close(); console.log(`${ris.filter(x => x.ok).length} su ${ris.length}`); process.exitCode = ris.every(x => x.ok) ? 0 : 1;
}
module.exports = {apri, vai, giorno, risposta, Dati, XSS, LUNGO, chiudi: () => browser && browser.close()};
if (require.main === module) gira();
