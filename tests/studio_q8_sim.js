/* Skovo Studio q8: simulazione nel browser (Playwright + Chromium) della pagina /studio con API finte.
   Uso: node tests/studio_q8_sim.js <risultati.json> [cartella_screenshot]   (--elenco: solo i nomi degli scenari)
   Q8_SOLO=parte-del-nome fa girare solo quegli scenari; Q8_PARTE=k/n solo la parte k di n; Q8_PARALLELI=n pagine insieme (2).
   Ogni scenario apre la pagina in un contesto nuovo (telefono o computer, tema chiaro o scuro), fa i suoi tocchi e
   alla fine controlla sempre: nessun errore JavaScript, nessuno scorrimento orizzontale, nessun HTML iniettato (XSS). */
"use strict";
const fs = require("fs");
const path = require("path");
const {chromium} = require("playwright");

const RADICE = path.resolve(__dirname, "..");
const STATICO = path.join(RADICE, "dealfinder/web/static/scovo");
const OUT = process.argv[2] || "-";
const FOTO = process.argv[3] || "";
const SOLO = process.env.Q8_SOLO || "";
const BASE = "http://studio.test";

const VP = {
  tel: {viewport: {width: 390, height: 844}, isMobile: true, hasTouch: true, deviceScaleFactor: 2},
  tel360: {viewport: {width: 360, height: 740}, isMobile: true, hasTouch: true, deviceScaleFactor: 2},
  pc: {viewport: {width: 1440, height: 900}},
  pc1024: {viewport: {width: 1024, height: 768}},
};
const XSS = '<img src=x onerror="window.__xss=1"><script>window.__xss=1</script>';
const LUNGO = "Sostituzione-completa-della-frizione-e-del-volano-bimassa-con-controllo-del-cambio-" + "e revisione generale ".repeat(12);
const WAV = Buffer.from("UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YQAAAAA=", "base64");
const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==", "base64");

/* ---------------------------------------------------------------- dati finti */
function datiFinti(modo) {
  const s = v => modo === "xss" ? v + " " + XSS : modo === "lungo" ? v + " " + LUNGO : v;
  const oggi = new Date().toISOString().slice(0, 10);
  return {
    info: {salone: s("WRC Auto"), voce: true, ai: true, impostazioni: {operatori: ["Marco", {nome: s("Luca")}], tariffa_oraria: 45, aliquota_iva: 22}},
    avvisi: [{id: 11, tipo: "agenda", titolo: s("Alle 15:00: tagliando Panda"), testo: s("con Mario Rossi"), urgente: true,
              dati: {whatsapp: "https://wa.me/393331112222?text=ciao"}},
             {id: 12, tipo: "ricambi", titolo: s("3 ricambi sotto scorta"), testo: "", urgente: false, dati: {link: "/gestionale"}}],
    riepilogo: {data: "12/12/2026", appuntamenti_oggi: [{ora: "15:00", titolo: s("Tagliando"), cliente: "Mario"}], lavori_aperti: 3,
                lavori_pronti_da_avvisare: [2], lavori_in_attesa_ricambi: [3], auto_in_vendita: 14, auto_ferme_oltre_60: 2,
                ricambi_sotto_scorta: 3, avvisi: []},
    agenda: {appuntamenti: [
      {id: 21, tipo: "officina", titolo: s("Tagliando Panda"), inizio: oggi + "T15:00+01:00", durata_min: 60, cliente: s("Mario Rossi"),
       marca: "Fiat", modello: "Panda", targa: "AB123CD", fonte: "studio"},
      {id: "p5", tipo: "acquisto", titolo: s("Visita al privato: Golf"), inizio: oggi + "T17:30", fonte: "sito"}]},
    lavori: [
      {id: 1, numero: 101, marca: "Fiat", modello: s("Panda"), targa: "AB123CD", cliente: s("Mario Rossi"), descrizione: s("Tagliando"),
       stato: "in_lavorazione", ore_in_corso: 1, totale: 244.5},
      {id: 2, numero: 102, marca: "VW", modello: "Golf", targa: "CD456EF", cliente: "Anna Bianchi", descrizione: s("Freni"), stato: "pronto", totale: 380},
      {id: 3, numero: 103, marca: null, modello: null, targa: null, cliente: null, descrizione: null, stato: "attesa_ricambi", totale: null}],
    lavoro: id => ({
      lavoro: {id, numero: 100 + id, descrizione: s("Tagliando completo"), stato: "in_lavorazione", fattura_numero: null, fattura_anno: null},
      veicolo: {marca: "Fiat", modello: s("Panda"), targa: "AB123CD"}, cliente: {nome: s("Mario Rossi"), telefono: "+393331112222"},
      ore: [], righe: [
        {id: 31, tipo: "ricambio", descrizione: s("Filtro olio"), quantita: 1, prezzo_unit: 12.5, stato: "ok"},
        {id: 32, tipo: "ricambio", descrizione: s("Pastiglie"), quantita: 2, prezzo_unit: 40, stato: "da_ordinare"},
        {id: null, tipo: "manodopera", descrizione: "Manodopera (1,50 h)", quantita: 1.5, prezzo_unit: 45, stato: "ok", da_ore: true}],
      imponibile: 160, aliquota_iva: 22, iva: 35.2, totale: 195.2}),
    magazzino: {ricambi: [
      {id: 41, descrizione: s("Filtro olio"), codice: s("FO-123"), fornitore: "Ricambi Rossi", ubicazione: "A1", quantita: 1, scorta_min: 4, costo: 5, prezzo: 12.5},
      {id: 42, descrizione: s("Olio 5W30 1L"), codice: null, fornitore: null, ubicazione: null, quantita: 20, scorta_min: 0, costo: null, prezzo: null}],
      valore: 105, sotto_scorta: 1},
    ordini: [{id: 51, fornitore: s("Ricambi Rossi"), stato: "bozza", righe: [{quantita: 2, descrizione: s("Pastiglie")}]},
             {id: 52, fornitore: null, stato: "inviato", righe: null}, {id: 53, fornitore: "X", stato: "arrivato", righe: []}],
    stock: {auto: [{id: 61, marca: "Fiat", modello: s("500"), anno: 2019, km: 54000, giorni: 75, prezzo: 9900, margine_previsto: 1200, stato: "in_vendita"},
                   {id: 62, marca: "BMW", modello: "320d", anno: null, km: null, giorni: 10, prezzo: null, margine_previsto: null, stato: "in_vendita"}],
            totale: 2, valore_vendita: 9900, ferme_oltre_60: 1},
    conti: {periodo: s("dicembre 2026"), auto_vendute: 3, incasso_auto: 45000, margine_auto: 6000, auto_senza_prezzo_acquisto: 1,
            stock_in_vendita: 14, valore_stock: 150000, officina_lavori_chiusi: 12, officina_imponibile: 5400.5, officina_margine: 2100,
            ore_lavorate: 88.5, lavori_aperti: 3, valore_lavori_aperti: 800},
    germania: {trovate: 2, auto: [
      {id: "de1", titolo: s("VW Golf 2.0 TDI"), anno: 2019, km: 80000, citta: s("München"), venditore: "commerciante", link: "https://www.autoscout24.de/x",
       foto: "https://img.test/1.jpg", iva_esposta: true, prezzo_germania: 14000, costi_import: {totale: 1500}, prezzo_italia: 18000, guadagno: 2500},
      {id: "de2", titolo: "VW Golf", anno: null, km: null, citta: null, venditore: null, link: modo === "xss" ? "javascript:window.__xss=1" : "https://x.test",
       foto: null, prezzo_germania: 16000, costi_import: null, prezzo_italia: null, guadagno: null}]},
  };
}

/* ---------------------------------------------------------------- server finto */
function nuovoServer(modo) {
  const D = datiFinti(modo);
  const st = {req: [], over: {}, ritardo: {}, stati: {}, fatture: 0, ordini: D.ordini.map(o => ({...o}))};
  st.D = D;
  function rispondi(metodo, p, q, corpo) {
    const k = metodo + " " + p;
    const ov = st.over[k] || st.over[p];
    if (ov) return typeof ov === "function" ? ov(corpo, q) : ov;
    let m;
    if (p === "/api/studio/info") return {json: D.info};
    if (p === "/api/studio/avvisi") return {json: {avvisi: D.avvisi, azione: null}};
    if (p === "/api/studio/briefing") return {json: {risposta: "Buongiorno: oggi hai un appuntamento."}};
    if (p === "/api/studio/riepilogo") return {json: D.riepilogo};
    if (p === "/api/studio/agenda" && metodo === "GET") return {json: D.agenda};
    if (p === "/api/studio/agenda") return {json: corpo && corpo.fatto ? {ok: true, fatto: "x"}
      : {ok: true, id: 99, titolo: corpo.titolo || "Officina", quando: "14/12 15:30", messaggio_cliente: "https://wa.me/393331112222?text=promemoria",
         attenzione: "si sovrappone con: Tagliando (14/12 15:00)"}};
    if (p === "/api/studio/lavori") return {json: {lavori: D.lavori}};
    if ((m = p.match(/^\/api\/studio\/lavori\/(\d+)$/))) {
      const l = D.lavoro(Number(m[1]));
      if (st.stati[m[1]]) l.lavoro.stato = st.stati[m[1]];
      if (l.lavoro.stato === "fatturato") Object.assign(l.lavoro, {fattura_numero: 12, fattura_anno: 2026});
      return {json: l};
    }
    if ((m = p.match(/^\/api\/studio\/lavori\/(\d+)\/righe$/))) return {json: {ok: true}};
    if ((m = p.match(/^\/api\/studio\/righe\/(\d+)$/))) return {json: {ok: true}};
    if ((m = p.match(/^\/api\/studio\/lavori\/(\d+)\/stato$/))) {
      st.stati[m[1]] = corpo.stato;
      return {json: {ok: true, scheda: 101, stato: corpo.stato, messaggio_cliente: corpo.stato === "pronto"
        ? {cliente: "Mario", testo: "La sua auto è pronta", whatsapp: "https://wa.me/393331112222?text=pronta", email: null, manca: null} : undefined}};
    }
    if ((m = p.match(/^\/api\/studio\/lavori\/(\d+)\/ore\/(inizia|ferma)$/))) return {json: m[2] === "inizia" ? {ok: true} : {ok: true, fermati: 1, ore: 1.25}};
    if ((m = p.match(/^\/api\/studio\/lavori\/(\d+)\/fattura$/))) { st.fatture += 1; st.stati[m[1]] = "fatturato";
      return {json: {ok: true, numero: "12/2026", totale: 195.2, scarica: `/api/studio/lavori/${m[1]}/fattura.xml`}}; }
    if ((m = p.match(/^\/api\/studio\/lavori\/(\d+)\/fattura\.xml$/))) return {body: "<FatturaElettronica/>", tipo: "application/xml"};
    if ((m = p.match(/^\/api\/studio\/lavori\/(\d+)\/messaggio$/))) return {json: {cliente: "Mario", testo: "Ciao", whatsapp: "https://wa.me/393331112222?text=ciao",
                                                                               email: "mailto:mario@example.it?subject=Officina", manca: null}};
    if (p === "/api/studio/magazzino" && metodo === "GET") return {json: D.magazzino};
    if (p === "/api/studio/magazzino") return {json: {ok: true, ricambio: corpo}};
    if (p === "/api/studio/ordini" && metodo === "GET") return {json: {ordini: st.ordini}};
    if (p === "/api/studio/ordini") return {json: corpo.sotto_scorta ? {ok: true, ordine_id: 54} : {ok: false, motivo: "non c'è niente da ordinare"}};
    if ((m = p.match(/^\/api\/studio\/ordini\/(\d+)\/invia$/))) {
      st.ordini = st.ordini.map(o => o.id === Number(m[1]) ? {...o, stato: "inviato"} : o);
      return {json: {ok: true, ordine_id: Number(m[1]), testo: "Buongiorno, da WRC Auto vi chiediamo:\n- 2 x Pastiglie", whatsapp: "https://wa.me/39333?text=ordine", email: null}};
    }
    if ((m = p.match(/^\/api\/studio\/ordini\/(\d+)\/arrivato$/))) {
      st.ordini = st.ordini.map(o => o.id === Number(m[1]) ? {...o, stato: "arrivato"} : o);
      return {json: {ok: true, ordine_id: Number(m[1]), schede_sbloccate: [103]}};
    }
    if (p === "/api/studio/stock") return {json: D.stock};
    if (p === "/api/studio/conti") return {json: {...D.conti, periodo: (q.get("periodo") || "mese")}};
    if (p === "/api/studio/germania") return {json: D.germania};
    if (p === "/api/studio/cacce") return {json: {ok: true, id: 1}};
    if (p === "/api/studio/libretto") return {json: {dati: {targa: "AB123CD", marca: "Fiat", modello: "Panda", anno: 2018, intestatario: "Mario Rossi", km: null,
                                                            gia_cliente: modo === "xss" ? XSS : null}}};
    if (p === "/api/studio/accetta") return {json: {cliente: "Mario Rossi", veicolo: "Fiat Panda", lavoro: corpo.descrizione ? {ok: true, id: 7, numero: 107} : undefined,
                                                    appuntamento: corpo.quando ? {ok: true, id: 98, messaggio_cliente: "https://wa.me/393331112222?text=appuntamento"} : undefined}};
    if (p === "/api/studio/chiedi") {
      const t = String(corpo.testo || "");
      if (/prezzo/i.test(t)) return {json: {risposta: "Abbasso la 500 a 9.500 €?", azione: {id: 77, riassunto: "Prezzo della Fiat 500: da 9.900 a 9.500 €" + (modo === "xss" ? XSS : "")}, link: [], aggiorna: []}};
      if (/germania/i.test(t)) return {json: {risposta: "Ho trovato 2 Golf in Germania.", germania: D.germania.auto, link: [], aggiorna: []}};
      if (/whatsapp|cliente/i.test(t)) return {json: {risposta: "Ecco il messaggio per Mario.", link: [{tipo: "whatsapp", url: "https://wa.me/393331112222?text=ciao"},
        {tipo: "email", url: "mailto:a@b.it"}, {tipo: "scarica", url: "/api/studio/lavori/1/fattura.xml"}, {tipo: "whatsapp", url: "javascript:window.__xss=1"}], aggiorna: ["officina"]}};
      if (/affari/i.test(t)) return {json: {risposta: "Due affari.", auto: [{nome: "Fiat Panda" + (modo === "xss" ? XSS : ""), anno: 2018, km: 60000, zona: "Milano", prezzo: 7000, guadagno_da: 900},
        {nome: null, anno: null, km: null, zona: null, prezzo: null, guadagno_da: null}], aggiorna: []}};
      return {json: {risposta: "Hai 3 lavori aperti." + (modo === "xss" ? XSS : ""), link: [], aggiorna: []}};
    }
    if ((m = p.match(/^\/api\/studio\/azioni\/(\d+)\/(conferma|annulla)$/))) return {json: {risposta: m[2] === "conferma" ? "Fatto: prezzo aggiornato." : "Va bene, lascio stare.",
                                                                                             ok: true, link: [], aggiorna: m[2] === "conferma" ? ["stock"] : []}};
    if (p === "/api/studio/voce") return {body: WAV, tipo: "audio/wav"};
    if (p === "/api/studio/trascrivi") return {json: {testo: "Lavori aperti oggi"}};
    return {status: 404, json: {error: "Non trovato"}};
  }
  st.rispondi = rispondi;
  return st;
}

const TIPI = {".js": "application/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png", ".webmanifest": "application/manifest+json", ".html": "text/html"};

/* ---------------------------------------------------------------- finti per voce, microfono e sintesi */
function initVoce(cfg) {
  window.__q8 = {detto: [], riconosci: cfg.riconosci || "Lavori aperti", rec: 0, cfg};
  try { localStorage.setItem("scovo.token", JSON.stringify("tok-prova")); } catch (e) {}
  /* comodo-jarvis-presente: di base ascolta sempre; questi scenari provano il tocca/tieni premuto (la riserva) */
  if (!("studio.ascolto" in (cfg.mem || {}))) try { localStorage.setItem("scovo.studio.ascolto", JSON.stringify("tocco")); } catch (e) {}
  for (const [k, v] of Object.entries(cfg.mem || {})) try { localStorage.setItem("scovo." + k, JSON.stringify(v)); } catch (e) {}
  const play = HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play = function () {
    const el = this; window.__q8.suona = (window.__q8.suona || 0) + 1;
    el.__t = setTimeout(() => el.dispatchEvent(new Event("ended")), cfg.durataAudio || 80);
    const pausa = el.pause.bind(el);
    el.pause = () => { clearTimeout(el.__t); pausa(); el.dispatchEvent(new Event("pause")); };
    return Promise.resolve();
  };
  void play;
  if (cfg.sintesi === false) { try { delete window.speechSynthesis; } catch (e) {} Object.defineProperty(window, "speechSynthesis", {value: undefined, configurable: true});
    try { delete window.SpeechSynthesisUtterance; } catch (e) {} }
  else {
    let corrente = null;
    const finta = {speak(u) { window.__q8.detto.push(u.text); corrente = u; setTimeout(() => { if (corrente === u) { corrente = null; u.onend && u.onend(); } }, cfg.durataSintesi || 40); },
                   cancel() { const u = corrente; corrente = null; if (u && u.onerror) u.onerror({error: "interrupted"}); }, getVoices() { return []; },
                   speaking: false, pending: false, paused: false, addEventListener() {}, removeEventListener() {}};
    Object.defineProperty(window, "speechSynthesis", {value: finta, configurable: true});
  }
  if (cfg.riconoscimento) {
    class R { start() { window.__q8.riconosciAvviato = (window.__q8.riconosciAvviato || 0) + 1;
      setTimeout(() => { this.onresult && this.onresult({results: [[{transcript: window.__q8.riconosci}]]}); this.onend && this.onend(); }, 60); }
      stop() { this.onend && this.onend(); } abort() {} }
    window.SpeechRecognition = R; window.webkitSpeechRecognition = R;
  } else { window.SpeechRecognition = undefined; window.webkitSpeechRecognition = undefined; }
  const mic = cfg.mic || "ok";
  if (mic === "assente") Object.defineProperty(Navigator.prototype, "mediaDevices", {get: () => undefined, configurable: true});
  else Object.defineProperty(Navigator.prototype, "mediaDevices", {configurable: true, get: () => ({
    getUserMedia: async () => {
      if (mic === "negato") throw new DOMException("Permission denied", "NotAllowedError");
      const ctx = new AudioContext(); const dest = ctx.createMediaStreamDestination(); return dest.stream;
    }})});
  if (cfg.recorder === false || mic === "assente") window.MediaRecorder = undefined;
  else {
    class MR {
      constructor(stream, o) { this.stream = stream; this.mimeType = (o && o.mimeType) || "audio/webm"; this.state = "inactive"; }
      static isTypeSupported(t) { return /webm/.test(t); }
      start() { this.state = "recording"; window.__q8.rec += 1; }
      stop() { this.state = "inactive"; setTimeout(() => { this.ondataavailable && this.ondataavailable({data: new Blob([new Uint8Array(6000)])}); this.onstop && this.onstop(); }, 10); }
    }
    window.MediaRecorder = MR;
  }
}

/* ---------------------------------------------------------------- motore */
async function apri(browser, opt) {
  const vp = VP[opt.vp || "tel"];
  const ctx = await browser.newContext({...vp, colorScheme: opt.tema || "light", locale: "it-IT", acceptDownloads: true});
  const srv = nuovoServer(opt.modo || "normale");
  if (opt.over) Object.assign(srv.over, opt.over);
  const errori = [], console_ = [];
  await ctx.addInitScript(initVoce, {mic: opt.mic, recorder: opt.recorder, sintesi: opt.sintesi, riconoscimento: opt.riconoscimento,
                                     durataAudio: opt.durataAudio, durataSintesi: opt.durataSintesi, mem: opt.mem || {}, riconosci: opt.riconosci});
  await ctx.route("**/*", async route => {
    const req = route.request();
    const u = new URL(req.url());
    if (u.host !== "studio.test") return route.fulfill({status: 204, body: ""});
    if (u.pathname === "/studio") {
      let html = fs.readFileSync(path.join(STATICO, "studio.html"), "utf8").replace(/__V__/g, "q8");
      if (opt.html) html = opt.html(html);                 /* ondata 3 manuale: varianti della pagina (stile, moduli) */
      return route.fulfill({status: 200, contentType: "text/html; charset=utf-8", body: html});
    }
    if (u.pathname.startsWith("/static/scovo/")) {
      const f = path.join(STATICO, path.basename(u.pathname));
      if (!fs.existsSync(f)) return route.fulfill({status: 404, body: ""});
      return route.fulfill({status: 200, contentType: TIPI[path.extname(f)] || "application/octet-stream", body: fs.readFileSync(f)});
    }
    if (u.pathname.startsWith("/api/studio/")) {
      let corpo = {};
      const raw = req.postData();
      if (raw && (req.headers()["content-type"] || "").includes("json")) { try { corpo = JSON.parse(raw); } catch (e) {} }
      srv.req.push({metodo: req.method(), path: u.pathname, q: u.search, corpo, auth: req.headers()["authorization"] || ""});
      const r = srv.rispondi(req.method(), u.pathname, u.searchParams, corpo) || {};
      const rit = srv.ritardo[u.pathname]; if (rit) await new Promise(res => setTimeout(res, rit));
      if (r.abort) return route.abort("failed");
      if (r.body != null) return route.fulfill({status: r.status || 200, contentType: r.tipo || "text/plain", body: r.body});
      return route.fulfill({status: r.status || 200, contentType: "application/json", body: r.json === undefined ? "" : JSON.stringify(r.json)});
    }
    if (u.pathname === "/" || u.pathname === "/gestionale") return route.fulfill({status: 200, contentType: "text/html", body: "<p>sito</p>"});
    return route.fulfill({status: 404, body: ""});
  });
  const page = await ctx.newPage();
  page.on("pageerror", e => errori.push("pageerror: " + (e.stack || e.message || e).toString().split("\n").slice(0, 3).join(" | ")));
  page.on("console", m => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) console_.push(m.text()); });
  page.on("dialog", d => d.dismiss().catch(() => {}));
  const h = {page, ctx, srv, errori, console_, opt, phone: (opt.vp || "tel").startsWith("tel")};
  if (opt.nonAprire) return h;
  await page.goto(BASE + "/studio", {waitUntil: "domcontentloaded"});
  if (opt.attesa !== false) await calma(h);
  return h;
}
async function calma(h, ms = 120) {
  await h.page.waitForLoadState("domcontentloaded");
  await h.page.waitForTimeout(ms);
  await h.page.waitForFunction(() => !document.querySelector(".st-wait"), null, {timeout: 10000}).catch(() => {});
}
const vero = (c, msg) => { if (!c) throw new Error(msg); };
/* sotto carico la pagina può essere lenta: la condizione si riprova fino a 6 secondi prima di dare errore */
async function vero2(cond, msg, ms = 6000) {
  const fine = Date.now() + ms;
  for (;;) {
    let ok = false; try { ok = await cond(); } catch (e) {}
    if (ok) return;
    if (Date.now() > fine) throw new Error(await msg());
    await new Promise(r => setTimeout(r, 150));
  }
}

async function tocca(h, sel, opz = {}) {
  const loc = typeof sel === "string" ? h.page.locator(sel).first() : sel;
  /* ondata 3 manuale: nella scheda di lavoro sul telefono le azioni non principali stanno in «Altro» */
  if (await loc.count() && !(await loc.isVisible()) && await h.page.locator("#st-dlg [data-lav-altro]").isVisible().catch(() => false)
      && await loc.evaluate(e => !!e.closest("#st-lav-altro")).catch(() => false)) {
    await h.page.locator("#st-dlg [data-lav-altro]").tap(); await h.page.waitForTimeout(80);
  }
  await loc.waitFor({state: "visible", timeout: 10000});
  if (h.phone && !opz.click) await loc.tap({timeout: 10000}); else await loc.click({timeout: 10000});
  await h.page.waitForTimeout(opz.dopo ?? 120);
}
async function tab(h, nome) {
  /* tema Argento: le sezioni si scelgono dalla navigazione in alto (Oggi, Officina, Agenda, Stock, Clienti) o dal menu
     «Altro», che le ha tutte (sul telefono in alto c'è solo «Altro») */
  const dir = h.page.locator(`.sx-nav [data-sx="${nome}"]`);
  if (await dir.isVisible().catch(() => false)) await tocca(h, dir);
  else {
    const etichetta = await h.page.evaluate(k => document.querySelector(`#st-tabs [data-tab="${k}"]`).textContent.trim(), nome);
    await tocca(h, h.page.locator(".sx-nav button").filter({hasText: /^Altro$/}));
    await tocca(h, h.page.locator(".sx-pop button").filter({hasText: new RegExp(`^${etichetta}$`)}));
  }
  await calma(h, 80);
}
/* tema Argento: su «Oggi» si parla dal quadrante (#st-orb); nelle sezioni c'è il cerchio in basso (#st-fab) */
async function microfono(h) {
  const fab = h.page.locator("#st-fab");
  await ((await fab.isVisible().catch(() => false)) ? fab : h.page.locator("#st-orb")).tap();
}
/* tema Argento: le opzioni della voce stanno nel menu del salone («Opzioni voce») */
async function opzioniVoce(h) {
  if (await h.page.locator("#st-libere").isVisible().catch(() => false)) return;
  await tocca(h, ".sx-account button[aria-label^='Salone']", {click: true});
  await tocca(h, h.page.locator(".sx-pop button").filter({hasText: /^Opzioni voce$/}), {click: true});
}
async function apriFoglio(h) {
  if (!h.phone) return;
  await h.page.evaluate(() => document.getElementById("st-jarvis").classList.add("aperto"));
  await h.page.waitForTimeout(350);
}
async function scrivi(h, testo) {
  await apriFoglio(h);
  await h.page.fill("#st-testo", testo);
  await tocca(h, "#st-scrivi button[type=submit]", {dopo: 250});
}
const voce = async h => (await h.page.getAttribute("#st", "data-voce")) || "";
const testoPannello = h => h.page.locator("#st-pannello").innerText();
const testoChat = h => h.page.locator("#st-chat").innerText();
const testoToast = h => h.page.evaluate(() => { const t = document.getElementById("st-toast"); return t && !t.hidden ? t.textContent : ""; });
const dialogAperto = h => h.page.evaluate(() => !!document.getElementById("st-dlg").open);
async function prima(h, re, metodo) {
  for (let i = 0; i < 40; i++) { const r = reqs(h, re, metodo)[0]; if (r) return r; await new Promise(x => setTimeout(x, 150)); }
  return undefined;
}
const reqs = (h, re, metodo) => h.srv.req.filter(r => re.test(r.path) && (!metodo || r.metodo === metodo));

async function controlliFinali(h) {
  const p = h.page;
  const c = await p.evaluate(() => {
    const de = document.documentElement;
    const larghi = [...document.querySelectorAll("body *")].filter(e => {
      const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
      if (!r.width || s.position === "fixed" || e.closest(".st-tabs,.st-chat,dialog,.st-jarvis:not(.aperto)")) return false;
      return r.right > de.clientWidth + 1;
    }).slice(0, 3).map(e => e.tagName + "." + e.className + " " + Math.round(e.getBoundingClientRect().right));
    const js = [...document.querySelectorAll("a[href]")].filter(a => /^\s*javascript:/i.test(a.getAttribute("href"))).length;
    return {sw: de.scrollWidth, cw: de.clientWidth, larghi, xss: !!window.__xss,
            iniettati: document.querySelectorAll('img[src="x"], body script:not([src]), [onerror]').length, js};
  });
  const err = [];
  if (c.sw > c.cw + 1) err.push(`scorrimento orizzontale ${c.sw}>${c.cw} ${c.larghi.join(", ")}`);
  if (c.xss || c.iniettati) err.push(`XSS: html iniettato (${c.iniettati})`);
  if (c.js) err.push(`link javascript: (${c.js})`);
  if (h.errori.length) err.push(...h.errori.slice(0, 3));
  if (h.console_.length) err.push("console: " + h.console_.slice(0, 2).join(" | "));
  return err;
}

/* ---------------------------------------------------------------- scenari */
const SC = [];
const sc = (nome, opt, fn) => SC.push({nome, opt, fn});
const TABS = ["oggi", "officina", "agenda", "magazzino", "stock", "germania", "conti"];

/* 1) impaginazione: ogni sezione su 4 schermi x 2 temi (scuro con testi lunghissimi e <script>) */
for (const vp of Object.keys(VP)) for (const tema of ["light", "dark"]) for (const t of TABS) {
  sc(`layout-${t}-${vp}-${tema}`, {vp, tema, modo: tema === "dark" ? (t === "germania" || t === "conti" ? "xss" : "lungo") : "normale"}, async h => {
    await tab(h, t);
    if (t === "germania") { await tocca(h, "#st-de-form button[type=submit]", {dopo: 300}); }
    await vero2(async () => (/./.test(await testoPannello(h))), async () => "pannello vuoto");
    await vero2(async () => (!/TypeError|undefined|NaN|Invalid Date|\[object/.test(await testoPannello(h))), async () => "testo rotto nel pannello: " + (await testoPannello(h)).match(/TypeError.*|undefined|NaN|Invalid Date|\[object[^\]]*\]/));
    const cur = await h.page.getAttribute(`#st-tabs [data-tab="${t}"]`, "aria-current");
    vero(cur === "true", "tab non segnata");
    if (h.phone) {
      const piccoli = await h.page.evaluate(() => [...document.querySelectorAll("#st-pannello button, #st-pannello a.st-btn")]
        .filter(b => b.offsetParent && b.getBoundingClientRect().height < 40).map(b => b.textContent.trim()).slice(0, 3));
      vero(!piccoli.length, "tasti troppo piccoli per le dita: " + piccoli.join(", "));
    }
    if (FOTO && (t === "oggi" || t === "officina" || t === "germania")) await h.page.screenshot({path: path.join(FOTO, `${t}-${vp}-${tema}.png`), fullPage: false});
  });
}

/* 2) telefono: cerchio in basso e foglio dell'assistente raggiungibili */
for (const vp of ["tel", "tel360"]) for (const tema of ["light", "dark"]) {
  sc(`foglio-raggiungibile-${vp}-${tema}`, {vp, tema}, async h => {
    const vede = async sel => h.page.evaluate(s => { const e = document.querySelector(s); if (!e) return "manca";
      const r = e.getBoundingClientRect(); const x = r.left + r.width / 2, y = r.top + r.height / 2;
      if (r.bottom > innerHeight + 1 || r.top < 0 || r.right > innerWidth + 1 || r.left < 0) return "fuori schermo " + JSON.stringify(r);
      const t = document.elementFromPoint(x, y); return t && (t === e || e.contains(t)) ? "ok" : "coperto da " + (t && t.className); }, sel);
    /* tema Argento: su «Oggi» l'assistente sta nella pagina (quadrante, campo, invio) */
    for (const s of ["#st-orb", "#st-testo", "#st-scrivi button[type=submit]"]) {    /* sui telefoni bassi si arriva scorrendo */
      await h.page.locator(s).scrollIntoViewIfNeeded(); await h.page.waitForTimeout(150); const v = await vede(s); vero(v === "ok", "Oggi, " + s + ": " + v); }
    await h.page.evaluate(() => scrollTo(0, 0));
    /* in una sezione: il cerchio in basso apre il foglio dell'assistente */
    await tab(h, "officina");
    await vero2(async () => (await vede("#st-fab") === "ok"), async () => "cerchio in basso: " + await vede("#st-fab"));
    await microfono(h); await h.page.waitForTimeout(500);
    for (const s of ["#st-testo", "#st-scrivi button[type=submit]", "#st-jarvis-chiudi", "#st-orb"]) {
      const v = await vede(s); vero(v === "ok", s + ": " + v);
    }
    if (FOTO) await h.page.screenshot({path: path.join(FOTO, `foglio-${vp}-${tema}.png`)});
    await h.page.locator("#st-jarvis-chiudi").tap(); await h.page.waitForTimeout(450);
    await vero2(async () => (!(await h.page.evaluate(() => document.getElementById("st-jarvis").classList.contains("aperto")))), async () => "il foglio non si chiude");
  });
}

/* 3) officina: scheda di lavoro */
for (const vp of ["tel", "pc"]) {
  sc(`scheda-apri-${vp}`, {vp}, async h => {
    await tab(h, "officina"); await tocca(h, '[data-lavoro="1"]', {dopo: 250});
    await vero2(async () => (await dialogAperto(h)), async () => "scheda non aperta");
    const t = await h.page.locator("#st-dlg").innerText();
    vero(/Scheda #101/.test(t) && /Filtro olio/.test(t) && /195,20/.test(t), "scheda incompleta");
    if (FOTO) await h.page.screenshot({path: path.join(FOTO, `scheda-${vp}.png`)});
    await tocca(h, "#st-dlg [data-chiudi]"); await vero2(async () => (!(await dialogAperto(h))), async () => "dialog non si chiude");
  });
  sc(`scheda-aggiungi-riga-${vp}`, {vp}, async h => {
    await tab(h, "officina"); await tocca(h, '[data-lavoro="1"]', {dopo: 250});
    await h.page.selectOption('#st-riga-form select[name="tipo"]', "manodopera");
    await h.page.fill('#st-riga-form input[name="descrizione"]', "Smontaggio paraurti");
    await h.page.fill('#st-riga-form input[name="quantita"]', "2");
    await h.page.fill('#st-riga-form input[name="prezzo"]', "45");
    await tocca(h, '#st-riga-form button[type="submit"]', {dopo: 300});
    await prima(h, /\/lavori\/1\/righe$/, "POST"); const r = reqs(h, /\/lavori\/1\/righe$/, "POST");
    vero(r.length === 1, "righe inviate: " + r.length);
    vero(r[0].corpo.tipo === "manodopera" && r[0].corpo.quantita === "2" && r[0].corpo.descrizione === "Smontaggio paraurti", "corpo riga " + JSON.stringify(r[0].corpo));
    await vero2(async () => (await dialogAperto(h)), async () => "la scheda si è chiusa");
  });
}
sc("scheda-togli-riga", {vp: "tel"}, async h => {
  await tab(h, "officina"); await tocca(h, '[data-lavoro="1"]', {dopo: 250});
  await tocca(h, '#st-dlg [data-riga-via="31"]', {dopo: 300});
  await vero2(async () => (reqs(h, /\/righe\/31$/, "DELETE").length === 1), async () => "riga non tolta");
  await vero2(async () => (await dialogAperto(h)), async () => "scheda chiusa");
});
sc("scheda-ore-inizia-ferma", {vp: "tel"}, async h => {
  await tab(h, "officina"); await tocca(h, '[data-lavoro="1"]', {dopo: 250});
  if (await h.page.locator("#st-dlg [data-lav-altro]").isVisible()) await tocca(h, "#st-dlg [data-lav-altro]");   /* ondata 3: «Altro» */
  await h.page.selectOption("#st-op", "Marco");
  await tocca(h, '#st-dlg [data-ore="inizia"]', {dopo: 300});
  await vero2(async () => (/Ore partite/.test(await testoToast(h))), async () => "toast ore partite");
  const r = await prima(h, /\/ore\/inizia$/); vero(r && r.corpo.operatore === "Marco", "operatore non mandato");
  await tocca(h, '#st-dlg [data-ore="ferma"]', {dopo: 300});
  await vero2(async () => (/1,25 h/.test(await testoToast(h))), async () => "toast ore fermate: " + await testoToast(h));
});
sc("scheda-operatore-oggetto", {vp: "pc"}, async h => {
  await tab(h, "officina"); await tocca(h, '[data-lavoro="1"]', {dopo: 250});
  const ops = await h.page.locator("#st-op option").allInnerTexts();
  vero(ops.includes("Luca") && !ops.some(o => /object/.test(o)), "operatori: " + ops.join(","));
});
for (const s of ["in_lavorazione", "attesa_ricambi", "pronto", "consegnato"]) {
  sc(`scheda-stato-${s}`, {vp: "tel"}, async h => {
    await tab(h, "officina"); await tocca(h, '[data-lavoro="2"]', {dopo: 250});
    const b = h.page.locator(`#st-dlg [data-stato="${s}"]`);
    if (s === "in_lavorazione") { await vero2(async () => (await b.count() === 0), async () => "tasto dello stato attuale presente"); return; }
    await tocca(h, b, {dopo: 350});
    await vero2(async () => (reqs(h, /\/lavori\/2\/stato$/).some(r => r.corpo.stato === s)), async () => "stato non mandato");
    await vero2(async () => (await dialogAperto(h)), async () => "scheda chiusa");
    if (s === "pronto") await vero2(async () => (await h.page.locator('#st-lav-out a[href^="https://wa.me/"]').count() === 1), async () => "manca il link WhatsApp per il cliente");
  });
}
sc("fattura-doppio-tocco", {vp: "tel"}, async h => {
  await tab(h, "officina"); await tocca(h, '[data-lavoro="1"]', {dopo: 250});
  await tocca(h, '#st-dlg button[data-fattura]:not(.ok)', {dopo: 200});
  await vero2(async () => (h.srv.fatture === 0), async () => "fattura emessa senza conferma");
  await vero2(async () => (/Emetto la fattura/.test(await h.page.locator("#st-lav-out").innerText())), async () => "manca la domanda di conferma");
  await tocca(h, '#st-lav-out button[data-fattura-si]', {dopo: 400});
  await vero2(async () => (h.srv.fatture === 1), async () => "fatture emesse: " + h.srv.fatture);
  await vero2(async () => (await h.page.locator('#st-dlg [data-scarica]').count() >= 1), async () => "manca 'Scarica fattura'");
});
sc("fattura-tocchi-ripetuti-una-sola", {vp: "tel"}, async h => {
  h.srv.ritardo["/api/studio/lavori/1/fattura"] = 400;
  await tab(h, "officina"); await tocca(h, '[data-lavoro="1"]', {dopo: 250});
  await tocca(h, '#st-dlg button[data-fattura]:not(.ok)', {dopo: 150});
  const si = h.page.locator('#st-lav-out button[data-fattura-si]');
  await si.click(); await si.click({force: true, timeout: 500}).catch(() => {}); await si.click({force: true, timeout: 500}).catch(() => {});
  await h.page.waitForTimeout(900);
  await vero2(async () => (h.srv.fatture === 1), async () => "con tre tocchi veloci fatture emesse: " + h.srv.fatture);
});
sc("fattura-rifiutata-richiede-conferma", {vp: "pc", over: {"/api/studio/lavori/1/fattura": {json: {ok: false, motivo: "per la fattura mancano: codice fiscale"}}}}, async h => {
  await tab(h, "officina"); await tocca(h, '[data-lavoro="1"]', {dopo: 250});
  await tocca(h, '#st-dlg button[data-fattura]:not(.ok)'); await tocca(h, '#st-lav-out button[data-fattura-si]', {dopo: 300});
  await vero2(async () => (/codice fiscale/.test(await h.page.locator("#st-lav-out").innerText())), async () => "motivo non mostrato");
  await tocca(h, '#st-dlg button[data-fattura]:not(.ok)', {dopo: 300});
  await vero2(async () => (reqs(h, /\/fattura$/).length === 1), async () => "al tocco successivo è ripartita senza conferma");
});
sc("fattura-errore-500", {vp: "tel", over: {"/api/studio/lavori/1/fattura": {status: 500, body: "Internal Server Error"}}}, async h => {
  await tab(h, "officina"); await tocca(h, '[data-lavoro="1"]', {dopo: 250});
  await tocca(h, '#st-dlg button[data-fattura]:not(.ok)'); await tocca(h, '#st-lav-out button[data-fattura-si]', {dopo: 300});
  await vero2(async () => (/server|500/i.test(await testoToast(h))), async () => "errore non mostrato: " + await testoToast(h));
  await tocca(h, '#st-dlg button[data-fattura]:not(.ok)', {dopo: 300});
  await vero2(async () => (reqs(h, /\/fattura$/).length === 1), async () => "dopo l'errore riparte senza conferma");
});
sc("fattura-scarica", {vp: "pc"}, async h => {
  h.srv.stati["1"] = "fatturato";
  await tab(h, "officina"); await tocca(h, '[data-lavoro="1"]', {dopo: 250});
  await vero2(async () => (await h.page.locator("#st-riga-form").count() === 0), async () => "form righe su scheda fatturata");
  const [dl] = await Promise.all([h.page.waitForEvent("download", {timeout: 3000}), tocca(h, '#st-dlg [data-scarica]')]);
  vero(dl.suggestedFilename() === "fattura.xml" || /\.xml$/.test(dl.suggestedFilename()), "nome file " + dl.suggestedFilename());
});
sc("messaggio-cliente-whatsapp-email", {vp: "tel"}, async h => {
  await tab(h, "officina"); await tocca(h, '[data-lavoro="1"]', {dopo: 250});
  await tocca(h, "#st-dlg [data-msg]", {dopo: 300});
  await vero2(async () => (await h.page.locator('#st-lav-out a[href^="https://wa.me/"][target=_blank]').count() === 1), async () => "manca WhatsApp");
  await vero2(async () => (await h.page.locator('#st-lav-out a[href^="mailto:"]').count() === 1), async () => "manca email");
});
sc("messaggio-cliente-senza-contatti", {vp: "tel", over: {"/api/studio/lavori/1/messaggio": {json: {cliente: "Mario", testo: "Ciao", whatsapp: null, email: null, manca: "il cliente non ha telefono né email"}}}}, async h => {
  await tab(h, "officina"); await tocca(h, '[data-lavoro="1"]', {dopo: 250});
  await tocca(h, "#st-dlg [data-msg]", {dopo: 300});
  await vero2(async () => (/telefono né email/.test(await h.page.locator("#st-lav-out").innerText())), async () => "non dice che mancano i contatti");
});
sc("scheda-dati-null", {vp: "tel", over: {"GET /api/studio/lavori/3": {json: {lavoro: {id: 3, numero: 103, descrizione: null, stato: "boh"}, veicolo: null, cliente: null, righe: null, ore: null,
                                                                       imponibile: null, iva: null, totale: null, aliquota_iva: null}},
                                         "/api/studio/info": {json: {salone: null, voce: false, ai: false, impostazioni: null}}}}, async h => {
  await tab(h, "officina"); await tocca(h, '[data-lavoro="3"]', {dopo: 300});
  await vero2(async () => (await dialogAperto(h)), async () => "scheda con campi vuoti non si apre: " + await testoToast(h));
  await vero2(async () => (!/undefined|null|NaN/.test(await h.page.locator("#st-dlg").innerText())), async () => "testo rotto: " + (await h.page.locator("#st-dlg").innerText()).slice(0, 200));
});
sc("scheda-404", {vp: "pc", over: {"GET /api/studio/lavori/2": {status: 404, json: {error: "Scheda non trovata"}}}}, async h => {
  await tab(h, "officina"); await tocca(h, '[data-lavoro="2"]', {dopo: 300});
  await vero2(async () => (/non trovata/.test(await testoToast(h))), async () => "errore non mostrato");
});
sc("dialog-esc-e-sfondo", {vp: "pc"}, async h => {
  await tab(h, "officina"); await tocca(h, '[data-lavoro="1"]', {dopo: 250});
  await h.page.keyboard.press("Escape"); await h.page.waitForTimeout(150);
  await vero2(async () => (!(await dialogAperto(h))), async () => "Esc non chiude");
  await tocca(h, '[data-lavoro="1"]', {dopo: 250});
  await h.page.mouse.click(5, 5); await h.page.waitForTimeout(150);
  await vero2(async () => (!(await dialogAperto(h))), async () => "tocco fuori non chiude");
});
sc("dialog-telefono-dentro-schermo", {vp: "tel360"}, async h => {
  await tab(h, "officina"); await tocca(h, '[data-lavoro="1"]', {dopo: 300});
  const r = await h.page.evaluate(() => { const b = document.querySelector("#st-dlg").getBoundingClientRect(); return {l: b.left, r: b.right, t: b.top, b: b.bottom, w: innerWidth, h: innerHeight}; });
  vero(r.l >= 0 && r.r <= r.w && r.t >= 0 && r.b <= r.h, "dialog fuori schermo " + JSON.stringify(r));
  const x = await h.page.evaluate(() => { const b = document.querySelector("#st-dlg .body"); return b.scrollWidth - b.clientWidth; });
  vero(x <= 1, "la scheda scorre di lato di " + x + "px");
});

/* 4) accettazione con foto del libretto */
for (const vp of ["tel", "pc"]) {
  sc(`accettazione-libretto-${vp}`, {vp}, async h => {
    await tab(h, "officina"); await tocca(h, '[data-az="accetta"]', {dopo: 200});
    await vero2(async () => (await dialogAperto(h)), async () => "accettazione non aperta");
    await h.page.setInputFiles("#st-libretto", {name: "libretto.png", mimeType: "image/png", buffer: PNG});
    await h.page.waitForFunction(() => /controlla|rubrica/.test(document.getElementById("st-acc-out").textContent), null, {timeout: 10000});
    await vero2(async () => (await h.page.inputValue('#st-acc-form [name="targa"]') === "AB123CD"), async () => "targa non riempita");
    await vero2(async () => (await h.page.inputValue('#st-acc-form [name="intestatario"]') === "Mario Rossi"), async () => "cliente non riempito");
    const f = await prima(h, /\/libretto$/); vero(f && /^data:image\/(jpeg|png|webp);base64,/.test(f.corpo.foto), "foto non mandata come data URL");
    await h.page.fill('#st-acc-form [name="telefono"]', "3331112222");
    await h.page.fill('#st-acc-form [name="descrizione"]', "Tagliando");
    await h.page.fill('#st-acc-form [name="quando"]', "2026-12-14T15:30");
    await tocca(h, '#st-acc-form button[type="submit"]', {dopo: 400});
    const a = await prima(h, /\/accetta$/);
    vero(a && a.corpo.dati.targa === "AB123CD" && a.corpo.quando === "2026-12-14 15:30" && a.corpo.cliente === "Mario Rossi", "accetta " + JSON.stringify(a && a.corpo));
    await vero2(async () => (/Scheda #107/.test(await h.page.locator("#st-dlg h2").innerText())), async () => "non apre la scheda nuova");
    await vero2(async () => (await h.page.locator('#st-lav-out a[href*="appuntamento"]').count() === 1), async () => "manca il WhatsApp dell'appuntamento");
  });
}
sc("accettazione-solo-cliente", {vp: "tel"}, async h => {
  await tab(h, "oggi"); await tocca(h, '[data-az="accetta"]', {dopo: 200});
  await h.page.fill('#st-acc-form [name="targa"]', "ab123cd"); await h.page.fill('#st-acc-form [name="intestatario"]', "Mario");
  await tocca(h, '#st-acc-form button[type="submit"]', {dopo: 300});
  await vero2(async () => (!(await dialogAperto(h))), async () => "resta aperta");
  await vero2(async () => (!/Scheda aperta/.test(await testoToast(h))), async () => "dice 'Scheda aperta' senza scheda");
});
sc("accettazione-libretto-errore", {vp: "tel", over: {"/api/studio/libretto": {status: 400, json: {errore: "foto non valida (JPEG, PNG o WebP)"}}}}, async h => {
  await tab(h, "officina"); await tocca(h, '[data-az="accetta"]', {dopo: 200});
  await h.page.setInputFiles("#st-libretto", {name: "x.png", mimeType: "image/png", buffer: PNG});
  await h.page.waitForTimeout(500);
  await vero2(async () => (/foto non valida/.test(await h.page.locator("#st-acc-out").innerText())), async () => "errore del libretto non mostrato");
});
sc("accettazione-libretto-xss", {vp: "pc", modo: "xss"}, async h => {
  await tab(h, "officina"); await tocca(h, '[data-az="accetta"]', {dopo: 200});
  await h.page.setInputFiles("#st-libretto", {name: "x.png", mimeType: "image/png", buffer: PNG});
  await h.page.waitForTimeout(500);
});
sc("nuova-scheda-tasto", {vp: "tel"}, async h => {
  await tab(h, "officina"); await tocca(h, '[data-az="nuovo-lavoro"]', {dopo: 200});
  await vero2(async () => (await h.page.locator("#st-acc-form").count() === 1), async () => "tasto + Scheda non apre il modulo");
});

/* 5) agenda */
for (const vp of ["tel", "pc"]) sc(`appuntamento-nuovo-${vp}`, {vp}, async h => {
  await tab(h, "agenda"); await tocca(h, '[data-az="nuovo-app"]', {dopo: 200});
  await h.page.fill('#st-app-form [name="quando"]', "2026-12-14T15:30");
  await h.page.selectOption('#st-app-form [name="tipo"]', "vendita");
  await h.page.fill('#st-app-form [name="titolo"]', "Prova Golf"); await h.page.fill('#st-app-form [name="cliente"]', "Anna");
  await h.page.fill('#st-app-form [name="telefono"]', "3331112222");
  await tocca(h, '#st-app-form button[type="submit"]', {dopo: 400});
  const r = await prima(h, /\/agenda$/, "POST");
  vero(r && r.corpo.quando === "2026-12-14 15:30" && r.corpo.tipo === "vendita", "appuntamento " + JSON.stringify(r && r.corpo));
  await vero2(async () => (/sovrappone/.test(await h.page.locator("#st-app-out").innerText())), async () => "avviso di sovrapposizione non mostrato");
  await vero2(async () => (await h.page.locator('#st-app-out a[href^="https://wa.me/"]').count() === 1), async () => "manca il WhatsApp di promemoria");
});
sc("appuntamento-doppio-invio", {vp: "tel"}, async h => {
  h.srv.ritardo["/api/studio/agenda"] = 400;
  await tab(h, "agenda"); await tocca(h, '[data-az="nuovo-app"]', {dopo: 200});
  await h.page.fill('#st-app-form [name="titolo"]', "Prova"); await h.page.fill('#st-app-form [name="quando"]', "2026-12-14T15:30");
  const b = h.page.locator('#st-app-form button[type="submit"]');
  await b.click(); await b.click({force: true, timeout: 500}).catch(() => {});
  await h.page.waitForTimeout(1200);
  const n = reqs(h, /\/agenda$/, "POST").length;
  vero(n === 1, "doppio tocco = due appuntamenti: " + n);
});
sc("appuntamento-fatto", {vp: "tel"}, async h => {
  await tab(h, "agenda"); await tocca(h, '[data-app-fatto="21"]', {dopo: 300});
  await vero2(async () => (reqs(h, /\/agenda$/, "POST").some(r => r.corpo.fatto === true && r.corpo.id === 21)), async () => "fatto non mandato");
  await vero2(async () => (await h.page.locator('[data-app-fatto="p5"]').count() === 0), async () => "visita del sito segnabile");
});
sc("agenda-vuota-e-date-null", {vp: "tel", over: {"GET /api/studio/agenda": (c, q) => ({json: q.get("giorni") ? {appuntamenti: [{id: 1, titolo: "Senza ora", inizio: null, tipo: null, fonte: "studio"}]} : {}})}}, async h => {
  await tab(h, "oggi");
  await vero2(async () => (/Niente in agenda/.test(await testoPannello(h))), async () => "agenda vuota non gestita: " + (await testoPannello(h)).slice(0, 120));
  await tab(h, "agenda");
  await vero2(async () => (/Senza ora/.test(await testoPannello(h))), async () => "appuntamento senza data sparito");
});

/* 6) magazzino e ordini */
for (const vp of ["tel", "pc"]) sc(`carica-ricambi-${vp}`, {vp}, async h => {
  await tab(h, "magazzino"); await tocca(h, '[data-az="carica"]', {dopo: 200});
  await h.page.fill('#st-car-form [name="descrizione"]', "Filtro aria"); await h.page.fill('#st-car-form [name="quantita"]', "5");
  await h.page.fill('#st-car-form [name="costo"]', "7.5");
  await tocca(h, '#st-car-form button[type="submit"]', {dopo: 300});
  const r = await prima(h, /\/magazzino$/, "POST");
  vero(r && r.corpo.descrizione === "Filtro aria" && r.corpo.quantita === "5", "carico " + JSON.stringify(r && r.corpo));
  await vero2(async () => (!(await dialogAperto(h))), async () => "finestra non chiusa");
});
sc("ordine-invia", {vp: "tel"}, async h => {
  await tab(h, "magazzino"); await tocca(h, '[data-ord-invia="51"]', {dopo: 350});
  await vero2(async () => (await dialogAperto(h)), async () => "ordine non mostrato");
  await vero2(async () => (/Pastiglie/.test(await h.page.locator("#st-dlg").innerText())), async () => "testo ordine");
  await vero2(async () => (await h.page.locator('#st-dlg a[href^="https://wa.me/"]').count() === 1), async () => "manca WhatsApp al fornitore");
  await vero2(async () => (await h.page.locator('#st-pannello [data-ord-arr="51"]').count() === 1), async () => "il pannello non mostra 'Arrivato'");
});
sc("ordine-arrivato", {vp: "tel"}, async h => {
  await tab(h, "magazzino"); await tocca(h, '[data-ord-arr="52"]', {dopo: 350});
  await vero2(async () => (/sbloccate le schede 103/.test(await testoToast(h))), async () => "toast: " + await testoToast(h));
});
sc("ordine-arrivato-senza-schede", {vp: "pc", over: {"/api/studio/ordini/52/arrivato": {json: {ok: true}}}}, async h => {
  await tab(h, "magazzino"); await tocca(h, '[data-ord-arr="52"]', {dopo: 350});
  await vero2(async () => (/Arrivato/.test(await testoToast(h))), async () => "toast: " + await testoToast(h));
});
sc("ordine-sotto-scorta", {vp: "tel"}, async h => {
  await tab(h, "magazzino"); await tocca(h, '[data-az="ordine-scorta"]', {dopo: 300});
  await vero2(async () => (/Bozza d'ordine 54/.test(await testoToast(h))), async () => "toast " + await testoToast(h));
});
sc("ordine-schede-niente", {vp: "tel"}, async h => {
  await tab(h, "magazzino"); await tocca(h, '[data-az="ordine-schede"]', {dopo: 300});
  await vero2(async () => (/niente da ordinare/.test(await testoToast(h))), async () => "toast " + await testoToast(h));
});
sc("magazzino-vuoto", {vp: "tel360", over: {"GET /api/studio/magazzino": {json: {}}, "GET /api/studio/ordini": {json: {}}}}, async h => {
  await tab(h, "magazzino");
  await vero2(async () => (/Carica ricambi/.test(await testoPannello(h))), async () => "magazzino vuoto rotto: " + (await testoPannello(h)).slice(0, 100));
});

/* 7) stock, conti */
sc("stock-vuoto", {vp: "tel", over: {"/api/studio/stock": {json: {auto: [], totale: 0}}}}, async h => {
  await tab(h, "stock"); await vero2(async () => (/gestionale/.test(await testoPannello(h))), async () => "stock vuoto");
});
sc("conti-periodi-ricordati", {vp: "tel"}, async h => {
  await tab(h, "conti");
  for (const p of ["oggi", "settimana", "anno", "mese_scorso"]) { await tocca(h, `[data-periodo="${p}"]`, {dopo: 200}); vero(/periodo=/.test(reqs(h, /\/conti$/).pop().q), "conti"); }
  await vero2(async () => (reqs(h, /\/conti$/).pop().q === "?periodo=mese_scorso"), async () => "periodo " + reqs(h, /\/conti$/).pop().q);
  await h.page.reload(); await calma(h);
  await vero2(async () => (reqs(h, /\/conti$/).pop().q === "?periodo=mese_scorso"), async () => "periodo non ricordato");
});
sc("conti-null", {vp: "pc", over: {"/api/studio/conti": {json: {periodo: null}}}}, async h => {
  await tab(h, "conti");
  await vero2(async () => (!/undefined|NaN/.test(await testoPannello(h))), async () => "conti vuoti: " + (await testoPannello(h)).slice(0, 200));
});

/* 8) Germania */
for (const vp of ["tel", "pc"]) sc(`germania-cerca-${vp}`, {vp}, async h => {
  await tab(h, "germania");
  await h.page.fill('#st-de-form [name="marca"]', "Volkswagen"); await h.page.fill('#st-de-form [name="modello"]', "Golf");
  await h.page.fill('#st-de-form [name="prezzo_max"]', "18000"); await h.page.selectOption('#st-de-form [name="carburante"]', "diesel");
  await h.page.selectOption('#st-de-form [name="venditori"]', "D");
  await tocca(h, '#st-de-form button[type="submit"]', {dopo: 400});
  const r = await prima(h, /\/germania$/);
  vero(r && r.corpo.marca === "Volkswagen" && r.corpo.carburante === "diesel" && r.corpo.venditori === "D" && r.corpo.limite === 24, "ricerca " + JSON.stringify(r && r.corpo));
  await vero2(async () => (await h.page.locator(".st-de article").count() === 2), async () => "risultati");
  await vero2(async () => (/\+2\.500 €/.test(await testoPannello(h))), async () => "guadagno");
  await h.page.reload(); await calma(h); await tab(h, "germania");      /* tema Argento: ricaricando si entra da «Oggi» */
  await vero2(async () => (await h.page.inputValue('#st-de-form [name="marca"]') === "Volkswagen"), async () => "marca non ricordata");
  await vero2(async () => (await h.page.inputValue('#st-de-form [name="venditori"]') === "D"), async () => "venditori non ricordato");
});
sc("germania-errore-server", {vp: "tel", over: {"/api/studio/germania": {status: 500, body: "boom"}}}, async h => {
  await tab(h, "germania"); await h.page.fill('#st-de-form [name="marca"]', "BMW");
  await tocca(h, '#st-de-form button[type="submit"]', {dopo: 400});
  await vero2(async () => (!/Cerco in Germania/.test(await testoPannello(h))), async () => "resta 'Cerco in Germania…' per sempre");
});
sc("germania-errore-200", {vp: "tel", over: {"/api/studio/germania": {json: {errore: "dimmi almeno la marca"}}}}, async h => {
  await tab(h, "germania"); await tocca(h, '#st-de-form button[type="submit"]', {dopo: 400});
  await vero2(async () => (await h.page.locator("#st-de-form").count() === 1), async () => "il modulo sparisce");
  await vero2(async () => (/almeno la marca/.test(await testoPannello(h) + await testoToast(h))), async () => "errore non mostrato");
});
sc("germania-caccia", {vp: "tel"}, async h => {
  await tab(h, "germania"); await tocca(h, '[data-az="caccia-de"]', {dopo: 200});
  await vero2(async () => (/almeno la marca/.test(await testoToast(h))), async () => "senza marca");
  await h.page.fill('#st-de-form [name="marca"]', "Audi"); await tocca(h, '[data-az="caccia-de"]', {dopo: 300});
  await vero2(async () => (/Ti avviso/.test(await testoToast(h)) && reqs(h, /\/cacce$/)[0].corpo.paese === "DE"), async () => "caccia");
});
sc("germania-link-sicuri", {vp: "pc", modo: "xss"}, async h => {
  await tab(h, "germania"); await tocca(h, '#st-de-form button[type="submit"]', {dopo: 400});
});

/* 9) assistente: domande, conferme, link */
for (const vp of ["tel", "pc"]) {
  sc(`chiedi-risposta-${vp}`, {vp}, async h => {
    await scrivi(h, "Lavori aperti");
    await h.page.waitForTimeout(200);
    await vero2(async () => (/Hai 3 lavori aperti/.test(await testoChat(h))), async () => "risposta");
    await vero2(async () => (await h.page.inputValue("#st-testo") === ""), async () => "campo non svuotato");
    await vero2(async () => (h.srv.req.some(r => r.path === "/api/studio/voce")), async () => "non ha chiesto la voce");
  });
  sc(`conferma-azione-${vp}`, {vp}, async h => {
    await scrivi(h, "Abbassa il prezzo della 500"); await h.page.waitForTimeout(200);
    await vero2(async () => (await h.page.locator('#st-chat [data-conferma="77"]').count() === 1), async () => "manca la conferma");
    await tocca(h, '#st-chat [data-conferma="77"]', {dopo: 300});
    await vero2(async () => (reqs(h, /\/azioni\/77\/conferma$/).length === 1), async () => "conferma non mandata");
    await vero2(async () => (await h.page.locator('#st-chat [data-azione="77"]').count() === 0), async () => "box conferma ancora lì");
    await vero2(async () => (/prezzo aggiornato/.test(await testoChat(h))), async () => "esito");
  });
  sc(`annulla-azione-${vp}`, {vp}, async h => {
    await scrivi(h, "Abbassa il prezzo"); await h.page.waitForTimeout(200);
    await tocca(h, '#st-chat [data-annulla="77"]', {dopo: 300});
    await vero2(async () => (reqs(h, /\/azioni\/77\/annulla$/).length === 1 && /lascio stare/.test(await testoChat(h))), async () => "annulla");
  });
}
sc("conferma-xss-e-id-strano", {vp: "tel", modo: "xss", over: {"/api/studio/avvisi": {json: {avvisi: [], azione: {id: '7"]x', riassunto: XSS}}}}}, async h => {
  await apriFoglio(h);
  await vero2(async () => (await h.page.locator("#st-chat .st-azione").count() === 1), async () => "azione in attesa non mostrata");
  await tocca(h, "#st-chat .st-azione [data-annulla]", {dopo: 300});
});
sc("risposta-link-whatsapp", {vp: "tel"}, async h => {
  await scrivi(h, "Manda whatsapp al cliente"); await h.page.waitForTimeout(250);
  await vero2(async () => (await h.page.locator('#st-chat a.wa[href^="https://wa.me/"][rel~=noopener]').count() === 1), async () => "manca il link WhatsApp sicuro");
  await vero2(async () => (await h.page.locator('#st-chat a[href^="mailto:"]').count() === 1), async () => "manca email");
  await vero2(async () => (await h.page.locator('#st-chat [data-scarica]').count() === 1), async () => "manca scarica");
});
sc("risposta-affari-italia", {vp: "pc", modo: "xss"}, async h => {
  await scrivi(h, "Cerca affari"); await h.page.waitForTimeout(250);
  await vero2(async () => (/Fiat Panda/.test(await testoChat(h))), async () => "auto italiane");
  await vero2(async () => (!/NaN|undefined|null/.test(await testoChat(h))), async () => "testo rotto: " + await testoChat(h));
});
sc("risposta-germania-da-voce", {vp: "tel"}, async h => {
  await tab(h, "germania"); await scrivi(h, "Golf in Germania"); await h.page.waitForTimeout(300);
  await vero2(async () => (await h.page.locator(".st-de article").count() === 2), async () => "risultati non mostrati in Germania");
});
sc("suggerimento-chip", {vp: "pc"}, async h => {
  await tab(h, "officina");                 /* tema Argento: su «Oggi» i suggerimenti compaiono con la risposta; nelle sezioni ci sono */
  await tocca(h, '#st-sugg [data-sugg="Lavori aperti"]', {dopo: 300});
  await vero2(async () => (reqs(h, /\/chiedi$/).some(r => r.corpo.testo === "Lavori aperti")), async () => "chip non manda la domanda");
});
sc("chiedi-vuoto-non-parte", {vp: "tel"}, async h => {
  await scrivi(h, "   "); await vero2(async () => (reqs(h, /\/chiedi$/).length === 0), async () => "domanda vuota mandata");
});
sc("chiedi-testo-lunghissimo", {vp: "tel360"}, async h => {
  await scrivi(h, LUNGO + LUNGO); await h.page.waitForTimeout(200);
  const x = await h.page.evaluate(() => { const c = document.getElementById("st-chat"); return c.scrollWidth - c.clientWidth; });
  vero(x <= 1, "la chat scorre di lato: " + x);
});
sc("chiedi-mentre-parla-non-perde-la-domanda", {vp: "pc", durataAudio: 60000}, async h => {
  await scrivi(h, "Lavori aperti"); await h.page.waitForTimeout(300);
  await scrivi(h, "Cerca affari"); await h.page.waitForTimeout(400);
  await vero2(async () => (reqs(h, /\/chiedi$/).length === 2), async () => "seconda domanda persa mentre parlava: " + reqs(h, /\/chiedi$/).length);
});
sc("interrompi-e-richiedi", {vp: "pc", durataAudio: 60000}, async h => {
  await scrivi(h, "Lavori aperti"); await h.page.waitForTimeout(300);
  await vero2(async () => (await voce(h) === "parlo"), async () => "non parla");
  await tocca(h, "#st-orb", {dopo: 200});
  await vero2(async () => (await voce(h) !== "parlo"), async () => "non si interrompe");
  await scrivi(h, "Cerca affari"); await h.page.waitForTimeout(300);
  await vero2(async () => (reqs(h, /\/chiedi$/).length === 2 && /Due affari/.test(await testoChat(h))), async () => "dopo l'interruzione l'assistente non risponde più");
});
for (const [st, re] of [[400, /Dimmi qualcosa/], [403, /permesso/i], [429, /moltissime/], [500, /server/i]]) {
  sc(`chiedi-errore-${st}`, {vp: "tel", over: {"/api/studio/chiedi": st === 500 ? {status: 500, body: "<html>Internal Server Error</html>", tipo: "text/html"}
                                                 : st === 403 ? {status: 403, json: {}} : {status: st, json: {error: st === 400 ? "Dimmi qualcosa" : "Hai fatto moltissime richieste oggi: riprova domani"}}}}, async h => {
    await scrivi(h, "Lavori aperti"); await h.page.waitForTimeout(200);
    await vero2(async () => (re.test(await testoChat(h))), async () => `errore ${st} non spiegato: ` + await testoChat(h));
    await vero2(async () => (await voce(h) === ""), async () => "resta in 'penso'");
    await scrivi(h, "Ancora"); await vero2(async () => (reqs(h, /\/chiedi$/).length === 2), async () => "bloccato dopo l'errore");
  });
}
sc("chiedi-rete-giu", {vp: "tel", over: {"/api/studio/chiedi": {abort: true}}}, async h => {
  await scrivi(h, "Lavori aperti"); await h.page.waitForTimeout(200);
  await vero2(async () => (/server non risponde|connessione/.test(await testoChat(h))), async () => "rete giù non spiegata");
});
sc("accesso-scaduto-401", {vp: "tel", over: {"/api/studio/chiedi": {status: 401, json: {error: "Accedi"}}}}, async h => {
  await scrivi(h, "Lavori aperti"); await h.page.waitForTimeout(300);
  await vero2(async () => (/Entra in Studio/.test(await h.page.locator(".st-main").innerText())), async () => "schermata di accesso non mostrata");
  await vero2(async () => (!(await h.page.locator("#st-fab").isVisible())), async () => "il cerchio resta sulla schermata di accesso");
  await h.page.keyboard.press("Space"); await h.page.waitForTimeout(100);
});
sc("accesso-scaduto-401-con-dialog", {vp: "pc"}, async h => {
  await tab(h, "officina"); await tocca(h, '[data-lavoro="1"]', {dopo: 250});
  h.srv.over["/api/studio/lavori/1/righe"] = {status: 401, json: {error: "Accedi"}};
  await h.page.fill('#st-riga-form input[name="descrizione"]', "x");
  await tocca(h, '#st-riga-form button[type="submit"]', {dopo: 300});
  await vero2(async () => (!(await dialogAperto(h))), async () => "la scheda resta aperta sopra l'accesso");
  await h.page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
  await tab(h, "stock").catch(() => {});
});
sc("senza-token", {vp: "tel", mem: {token: null}}, async h => {
  await vero2(async () => (/Entra in Studio/.test(await h.page.locator(".st-main").innerText())), async () => "senza token non chiede l'accesso");
  await vero2(async () => (h.srv.req.length === 0), async () => "chiamate senza token");
});
for (const st of [403, 500]) sc(`avvio-info-${st}`, {vp: "tel", over: {"/api/studio/info": {status: st, json: st === 403 ? {error: "Non hai il permesso Studio"} : null}}}, async h => {
  await vero2(async () => (/permesso|server/i.test(await h.page.locator(".st-main").innerText())), async () => "errore di avvio: " + await h.page.locator(".st-main").innerText());
});
sc("avvio-info-null", {vp: "pc", over: {"/api/studio/info": {json: null}}}, async h => {
  await vero2(async () => (await h.page.locator("#st-pannello").count() === 1), async () => "pagina rotta con info vuota");
});
/* tema Argento: Studio entra sempre da «Oggi» (anche ricaricando); l'ultima sezione si riapre dalla navigazione */
sc("tab-ricordata", {vp: "tel"}, async h => {
  await tab(h, "stock"); await h.page.reload(); await calma(h);
  await vero2(async () => (await h.page.getAttribute("#st-pannello", "data-tab") === "oggi"), async () => "ricaricando non entra da Oggi");
  await tab(h, "stock");
  await vero2(async () => (/Stock/.test(await testoPannello(h))), async () => "pannello sbagliato");
});
sc("tab-ricordata-non-valida", {vp: "tel", mem: {"studio.tab": "boh"}}, async h => {
  await vero2(async () => (await h.page.getAttribute('#st-tabs [data-tab="oggi"]', "aria-current") === "true"), async () => "tab non valida non torna a Oggi");
  await vero2(async () => (!/is not a function|TypeError/.test(await testoPannello(h))), async () => "errore in pagina");
});
sc("tab-veloci-ultima-vince", {vp: "pc"}, async h => {
  h.srv.ritardo["/api/studio/stock"] = 600;
  await h.page.click('.sx-nav [data-sx="stock"]'); await h.page.click(".sx-nav button:text-is('Altro')"); await h.page.click(".sx-pop button:text-is('Conti')");
  await h.page.waitForTimeout(1000);
  await vero2(async () => (/Conti/.test(await h.page.locator("#st-pannello h2").first().innerText())), async () => "la sezione lenta ha sovrascritto quella scelta");
});
sc("tab-selezionata-visibile-telefono", {vp: "tel360"}, async h => {
  /* tema Argento: dalla sezione aperta «Altro» resta in vista e riporta a ogni altra sezione */
  await tab(h, "conti");
  const r = await h.page.evaluate(() => { const b = [...document.querySelectorAll(".sx-nav button")].find(x => x.textContent.trim() === "Altro").getBoundingClientRect(); return b.right <= innerWidth && b.left >= 0 && b.top >= 0; });
  vero(r, "«Altro» fuori schermo dalla sezione aperta");
  await tab(h, "oggi");
  await vero2(async () => (await h.page.getAttribute("#st-pannello", "data-tab") === "oggi"), async () => "da Conti non si torna a Oggi");
});
sc("tutte-le-tab-in-fila", {vp: "tel"}, async h => {
  for (const t of TABS) { await tab(h, t); await vero2(async () => (await h.page.getAttribute(`#st-tabs [data-tab="${t}"]`, "aria-current") === "true"), async () => t); }
});

/* 10) avvisi */
sc("avvisi-badge-e-visto", {vp: "tel"}, async h => {
  await vero2(async () => (await h.page.locator(".sx-account .sx-badge").isVisible() && await h.page.locator(".sx-account .sx-badge").innerText() === "2"), async () => "badge");   /* Argento: sul tasto del salone */
  await tocca(h, '[data-letto="11"]', {dopo: 300});
  const r = await prima(h, /\/avvisi$/, "POST");
  vero(r && JSON.stringify(r.corpo.letti) === "[11]", "letti " + JSON.stringify(r && r.corpo));
});
sc("avvisi-bottone-porta-a-oggi", {vp: "pc"}, async h => {
  /* tema Argento: il campanello è nel menu del salone («Avvisi (n)») */
  await tab(h, "stock"); await tocca(h, ".sx-account button[aria-label^='Salone']"); await tocca(h, h.page.locator(".sx-pop button").filter({hasText: /^Avvisi/}), {dopo: 600});
  await vero2(async () => (await h.page.getAttribute('#st-tabs [data-tab="oggi"]', "aria-current") === "true"), async () => "non porta a Oggi");
  await h.page.reload(); await calma(h);
  await vero2(async () => (await h.page.getAttribute('#st-tabs [data-tab="oggi"]', "aria-current") === "true"), async () => "Oggi non ricordata dopo il campanello");
});
sc("avvisi-nuovi-in-chat-e-voce", {vp: "pc"}, async h => {
  h.srv.D.avvisi = h.srv.D.avvisi.concat([{id: 13, titolo: "Alle 16: cliente " + XSS, testo: "Mario", urgente: true, dati: {whatsapp: "https://wa.me/39?text=x"}}]);
  await h.page.evaluate(() => leggiAvvisi(false)); await h.page.waitForTimeout(300);
  await vero2(async () => (/Alle 16/.test(await testoChat(h))), async () => "avviso nuovo non in chat");
  await vero2(async () => (await h.page.locator('#st-chat .avviso a[href^="https://wa.me/"]').count() === 1), async () => "WhatsApp nell'avviso");
  await vero2(async () => (h.srv.req.some(r => r.path === "/api/studio/voce")), async () => "avviso urgente non letto a voce");
});
sc("avvisi-vuoti-e-errore", {vp: "tel", over: {"/api/studio/avvisi": {status: 500, body: "x"}}}, async h => {
  await vero2(async () => (await h.page.locator("#st-avvisi-n").isHidden()), async () => "badge con errore");
  await vero2(async () => (/Nessun avviso/.test(await testoPannello(h))), async () => "Oggi senza avvisi");
});
sc("avvisi-link-javascript", {vp: "tel", over: {"/api/studio/avvisi": {json: {avvisi: [{id: 1, titolo: "x", dati: {whatsapp: "javascript:window.__xss=1", link: "javascript:window.__xss=1"}}]}}}}, async h => {
  await h.page.evaluate(() => leggiAvvisi(false));
});
sc("briefing-a-voce", {vp: "tel"}, async h => {
  await tocca(h, '[data-az="briefing"]', {dopo: 400});
  await vero2(async () => (/Buongiorno/.test(await testoChat(h))), async () => "briefing");
});
sc("briefing-errore-429", {vp: "pc", over: {"/api/studio/briefing": {status: 429, json: {error: "Troppe richieste"}}}}, async h => {
  await tocca(h, '[data-az="briefing"]', {dopo: 300});
  await vero2(async () => (/Troppe/.test(await testoToast(h))), async () => "429 non mostrato");
});

/* 11) voce */
sc("voce-tocca-registra-trascrive", {vp: "pc"}, async h => {
  await tocca(h, "#st-orb", {dopo: 200});
  await vero2(async () => (await voce(h) === "ascolto"), async () => "non ascolta");
  await tocca(h, "#st-orb", {dopo: 600});
  await vero2(async () => (reqs(h, /\/trascrivi$/).length === 1), async () => "audio non mandato");
  await vero2(async () => (reqs(h, /\/chiedi$/).some(r => r.corpo.testo === "Lavori aperti oggi")), async () => "trascrizione non chiesta");
});
sc("voce-silenzio-si-ferma-da-sola", {vp: "pc"}, async h => {
  await tocca(h, "#st-orb", {dopo: 2200});
  await vero2(async () => (reqs(h, /\/trascrivi$/).length === 1), async () => "non si ferma al silenzio");
});
sc("voce-fab-telefono", {vp: "tel"}, async h => {
  await microfono(h); await h.page.waitForTimeout(400);
  /* tema Argento: su «Oggi» l'assistente è già nella pagina */
  await vero2(async () => (await h.page.evaluate(() => document.getElementById("st-jarvis").classList.contains("aperto") || !!document.querySelector(".st-main.sj-home"))), async () => "foglio non aperto");
  await vero2(async () => (await voce(h) === "ascolto"), async () => "non ascolta");
});
sc("voce-microfono-assente", {vp: "tel", mic: "assente"}, async h => {
  await microfono(h); await h.page.waitForTimeout(400);
  await vero2(async () => (/microfono|scrivi/i.test(await testoToast(h))), async () => "nessun messaggio: " + await testoToast(h));
});
sc("voce-microfono-assente-ripiego-telefono", {vp: "tel", mic: "assente", riconoscimento: true}, async h => {
  await microfono(h); await h.page.waitForTimeout(500);
  await vero2(async () => (reqs(h, /\/chiedi$/).some(r => r.corpo.testo === "Lavori aperti")), async () => "senza microfono non usa il riconoscimento del telefono");
});
sc("voce-microfono-negato", {vp: "pc", mic: "negato"}, async h => {
  await tocca(h, "#st-orb", {dopo: 300});
  await vero2(async () => (/microfono/i.test(await testoToast(h))), async () => "permesso negato non spiegato");
  await vero2(async () => (await voce(h) === ""), async () => "stato voce sporco");
});
sc("voce-senza-mediarecorder", {vp: "pc", recorder: false}, async h => {
  await tocca(h, "#st-orb", {dopo: 300});
  await vero2(async () => (/scrivi|registra/i.test(await testoToast(h))), async () => "senza MediaRecorder nessun messaggio: " + await testoToast(h));
});
sc("voce-senza-mediarecorder-mani-libere", {vp: "pc", recorder: false}, async h => {
  await opzioniVoce(h); await h.page.click("#st-libere"); await h.page.waitForTimeout(600);
  await vero2(async () => (!(await h.page.isChecked("#st-libere"))), async () => "mani libere resta acceso senza registratore");
});
sc("voce-server-503-ripiego-sintesi", {vp: "pc", over: {"/api/studio/voce": {status: 503, json: {error: "Voce non configurata"}}}}, async h => {
  await scrivi(h, "Lavori aperti"); await h.page.waitForTimeout(400);
  await vero2(async () => ((await h.page.evaluate(() => window.__q8.detto)).some(t => /lavori aperti/.test(t))), async () => "non usa la voce del telefono");
  await scrivi(h, "Ancora"); await h.page.waitForTimeout(300);
  await vero2(async () => (reqs(h, /\/voce$/).length === 1), async () => "richiede ancora la voce al server dopo il 503");
});
sc("voce-info-senza-voce-riconoscimento", {vp: "tel", riconoscimento: true, over: {"/api/studio/info": {json: {salone: "WRC", voce: false, ai: true, impostazioni: {}}}}}, async h => {
  await microfono(h); await h.page.waitForTimeout(500);
  await vero2(async () => ((await h.page.evaluate(() => window.__q8.riconosciAvviato)) === 1), async () => "non usa il riconoscimento del telefono");
  await vero2(async () => (reqs(h, /\/chiedi$/).length === 1), async () => "domanda non mandata");
  await vero2(async () => (reqs(h, /\/voce$/).length === 0), async () => "chiede la voce al server che non ce l'ha");
});
sc("voce-trascrivi-503", {vp: "pc", over: {"/api/studio/trascrivi": {status: 503, json: {error: "Trascrizione non configurata"}}}}, async h => {
  await tocca(h, "#st-orb", {dopo: 150}); await tocca(h, "#st-orb", {dopo: 400});
  await vero2(async () => (/Trascrizione/.test(await testoToast(h))), async () => "503 non spiegato");
  await vero2(async () => (await voce(h) === ""), async () => "stato sporco");
});
sc("voce-niente-sintesi-niente-server", {vp: "tel", sintesi: false, over: {"/api/studio/voce": {status: 503, json: {}}}}, async h => {
  await scrivi(h, "Lavori aperti"); await h.page.waitForTimeout(300);
  await vero2(async () => (await voce(h) === ""), async () => "resta in 'parlo'");
});
sc("voce-sintesi-bloccata", {vp: "pc", durataSintesi: 999999, over: {"/api/studio/voce": {status: 503, json: {}}}}, async h => {
  await scrivi(h, "Lavori aperti"); await h.page.waitForTimeout(300);
  await scrivi(h, "Cerca affari"); await h.page.waitForTimeout(300);
  await vero2(async () => (reqs(h, /\/chiedi$/).length === 2), async () => "con la voce del telefono bloccata non si può più chiedere");
});
sc("voce-mani-libere-on-off", {vp: "pc"}, async h => {
  await opzioniVoce(h); await h.page.check("#st-libere"); await h.page.waitForTimeout(400);
  await vero2(async () => (/ascolto/i.test(await h.page.locator("#st-stato").innerText())), async () => "mani libere non ascolta");
  await h.page.uncheck("#st-libere"); await h.page.waitForTimeout(200);
  await vero2(async () => (/Tocca/.test(await h.page.locator("#st-stato").innerText())), async () => "spento non torna a 'Tocca e parla'");
});
sc("voce-mani-libere-negato", {vp: "tel", mic: "negato"}, async h => {
  await apriFoglio(h); await opzioniVoce(h); await h.page.locator("#st-libere").click(); await h.page.waitForTimeout(300);
  await vero2(async () => (!(await h.page.isChecked("#st-libere"))), async () => "mani libere resta acceso");
});
sc("voce-parola-jarvis-ricordata", {vp: "tel"}, async h => {
  await apriFoglio(h); await opzioniVoce(h); await h.page.locator("#st-parola").check(); await h.page.reload(); await calma(h);
  await vero2(async () => (await h.page.isChecked("#st-parola")), async () => "opzione 'Jarvis' non ricordata");
});
sc("voce-spazio-tastiera", {vp: "pc"}, async h => {
  await h.page.locator("body").click({position: {x: 1430, y: 890}}).catch(() => {});
  await h.page.keyboard.press("Space"); await h.page.waitForTimeout(200);
  await vero2(async () => (await voce(h) === "ascolto"), async () => "barra spaziatrice non avvia l'ascolto");
});

/* ---------------------------------------------------------------- esecuzione */
/* ondata 3 manuale: richiesto da un'altra simulazione, dà il suo motore e non fa girare i suoi scenari */
if (require.main !== module) module.exports = {apri, calma, tocca, tab, controlliFinali, reqs, prima, vero, vero2, dialogAperto, testoToast, VP, STATICO, BASE};
else {
if (process.argv[2] === "--elenco") { process.stdout.write(JSON.stringify(SC.map(s => s.nome))); process.exit(0); }
/* sotto carico (memoria scarsa) Chromium può cadere: si rilancia e lo scenario si ripete una volta */
process.on("uncaughtException", e => process.stderr.write("eccezione playwright: " + String(e && e.message || e).split("\n")[0] + "\n"));
(async () => {
  let browser = await chromium.launch();
  const vivo = async () => { if (!browser.isConnected()) { try { await browser.close(); } catch (e) {} browser = await chromium.launch(); } return browser; };
  const [k, n] = (process.env.Q8_PARTE || "0/1").split("/").map(Number);
  const lista = SC.filter((s, i) => (!SOLO || s.nome.includes(SOLO)) && i % n === k);
  const risultati = [];
  let i = 0;
  async function lavoratore() {
    while (i < lista.length) {
      const s = lista[i++];
      let h = null, err = [];
      for (let prova = 0; prova < 3; prova++) {
        h = null; err = [];
        try {
          h = await apri(await vivo(), s.opt);
          await s.fn(h);
          await h.page.waitForTimeout(80);
        } catch (e) { err.push(String(e && e.message || e).split("\n")[0]); }
        try { if (h) err.push(...await controlliFinali(h)); } catch (e) { err.push("controlli: " + e.message); }
        try { if (h) await h.ctx.close(); } catch (e) {}
        /* si ripete solo per guasti della macchina (pagina caduta per memoria, attese scadute sotto carico) */
        if (browser.isConnected() && !err.some(x => /crash|Timeout .*exceeded|closed/i.test(x))) break;
      }
      risultati.push({nome: s.nome, ok: !err.length, errori: [...new Set(err)]});
    }
  }
  await Promise.all(Array.from({length: Number(process.env.Q8_PARALLELI || 2)}, lavoratore));
  await browser.close();
  risultati.sort((a, b) => a.nome.localeCompare(b.nome));
  const testo = JSON.stringify({scenari: risultati}, null, 1);
  if (OUT === "-") process.stdout.write(testo); else fs.writeFileSync(OUT, testo);
  const ko = risultati.filter(r => !r.ok);
  process.stderr.write(`scenari ${risultati.length}, falliti ${ko.length}\n` + ko.map(r => ` - ${r.nome}: ${r.errori.join(" ; ")}`).join("\n") + "\n");
})().catch(e => { process.stderr.write("ERRORE " + (e.stack || e) + "\n"); process.exit(2); });
}
