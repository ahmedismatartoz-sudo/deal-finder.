/* Skovo Studio, comodità "jarvis-presente": la pagina /studio nel browser (Playwright + Chromium) con le API finte di
   studio_q8_sim.js. Riconoscimento vocale continuo FINTO (si "dice" una frase con __j.dici), sintesi vocale FINTA con
   gli eventi di inizio, parola (onboundary) e fine, permessi del microfono e blocco dell'audio senza tocco simulati.
   Uso: node tests/studio_comodo_jarvis_sim.js <risultati.json> [cartella_screenshot]   (--elenco: solo i nomi)
   Prova: apertura -> ascolta senza toccare niente; «buongiorno» -> la giornata detta e gli elementi che compaiono uno
   alla volta mentre li nomina; interruzione («basta» o tocco); non sente se stesso; riavvio automatico dell'ascolto;
   saluto da solo la prima volta del giorno e non a ogni ricarica; notte; schermata "tocca ovunque" se l'audio è
   bloccato; microfono negato -> tastiera; premi-e-parla come riserva. */
"use strict";
const fs = require("fs");
const path = require("path");
const Module = require("module");

/* il motore (server finto, finti microfono/sintesi, controlli finali) è quello di studio_q8_sim.js, senza la sua esecuzione */
const Q8 = path.join(__dirname, "studio_q8_sim.js");
const sorgente = fs.readFileSync(Q8, "utf8").split("/* ---------------------------------------------------------------- esecuzione */")[0]
  + "\nmodule.exports = {apri, calma, tocca, vero2, reqs, voce, testoChat, testoToast, apriFoglio, scrivi, controlliFinali, BASE};\n";
const mq = new Module(Q8, module); mq.filename = Q8; mq.paths = Module._nodeModulePaths(__dirname);
const argv = process.argv; process.argv = [argv[0], Q8, "--modulo"];
mq._compile(sorgente, Q8);
process.argv = argv;
const {apri, calma, tocca, vero2, reqs, voce, testoChat, apriFoglio, scrivi, controlliFinali, BASE} = mq.exports;
const {chromium} = require("playwright");

const OUT = process.argv[2] || "-";
const FOTO = process.argv[3] || "";
const SOLO = process.env.JARVIS_SOLO || "";
const oggi = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };

/* ---------------------------------------------------------------- la giornata finta (come la costruisce studio_cervello.giornata) */
function passo(chiave, frase, elementi = []) {
  return {chiave, frase, elementi: elementi.map(([dove, e]) => ({...e, ancora: dove == null ? frase.length - 1 : Math.max(0, frase.indexOf(dove))}))};
}
const GIORNATA = {
  saluto: "Buongiorno", nome: "Marco", giorno: oggi(), data: "sabato 12 dicembre", silenzio: false,
  passi: [
    passo("saluto", "Buongiorno Marco! Ecco la tua giornata."),
    passo("agenda", "Oggi hai 3 appuntamenti: alle 10 con Mario, alle 11:30 con Luca e alle 15 con Sara.", [
      ["alle 10", {tipo: "appuntamento", titolo: "10:00 · Tagliando Panda", sotto: "Mario Rossi · Fiat Panda AB123CD"}],
      [", alle 11:30", {tipo: "appuntamento", titolo: "11:30 · Freni Clio", sotto: "Luca Verdi · Renault Clio EF789GH"}],
      [" e alle 15", {tipo: "appuntamento", titolo: "15:00 · Cambio gomme", sotto: "Sara Neri · Toyota Yaris"}]]),
    passo("pronte", "La Golf di Anna è pronta da riconsegnare.", [
      ["La Golf", {tipo: "lavoro", titolo: "Volkswagen Golf", sotto: "Anna Bianchi · CD456EF · scheda 102", valore: "380,00 €", stato: "pronto", evidenza: true, lavoro: 2}]]),
    passo("arrivati", "Sono arrivati i ricambi per l'auto di Luca.", [
      ["Sono arrivati", {tipo: "ricambio", titolo: "Kit pastiglie anteriori", sotto: "Ricambi Nord · scheda 103 · Luca Verdi", valore: "1×"}]]),
    passo("ferme", "Hai 2 auto ferme da più di 60 giorni: la 500 e la Punto.", [
      ["la 500", {tipo: "auto", titolo: "Fiat 500 2019", sotto: "75 giorni in vendita", valore: "9.900 €", evidenza: true}],
      [" e la Punto", {tipo: "auto", titolo: "Fiat Punto 2017", sotto: "64 giorni in vendita", valore: "5.900 €", evidenza: true}]]),
    passo("fatture", "Hai 2 fatture da incassare, in tutto 1.230 euro.", [
      ["Hai 2 fatture", {tipo: "fattura", titolo: "Fattura 41/2026", sotto: "Mario Rossi", valore: "850,00 €"}],
      [null, {tipo: "fattura", titolo: "Fattura 44/2026", sotto: "Carrozzeria Lodi srl", valore: "380,00 €"}]]),
    passo("occasioni", "Ho trovato un'occasione sotto mercato.", [
      ["Ho trovato", {tipo: "occasione", titolo: "Golf 2.0 TDI 2019 a Monaco", sotto: "In Germania 14.000 € + import 1.500 €", valore: "+2.500 €", evidenza: true}]]),
    passo("domanda", "Vuoi che chiamiamo Anna per la Golf?")],
  domanda: {frase: "Vuoi che chiamiamo Anna per la Golf?", si: "Prepara il messaggio per Anna Bianchi: la Golf della scheda 102 è pronta",
            tasti: [{testo: "📞 Chiama Anna", link: "tel:+393481112222", principale: true},
                    {testo: "WhatsApp", link: "https://wa.me/393481112222?text=Ciao%20Anna"}], chiama: true},
};
GIORNATA.risposta = GIORNATA.passi.map(p => p.frase).join(" ");

/* ---------------------------------------------------------------- finti: riconoscimento continuo, sintesi, permessi, autoplay */
function initJarvis(cfg) {
  window.__j = {istanze: [], avvii: 0, stop: 0, abort: 0, linea: [], comparsi: [], cancellate: 0, attivo: null};
  if (cfg.predefinito) try { localStorage.removeItem("scovo.studio.ascolto"); } catch (e) {}
  /* "ha già toccato la pagina": Chromium senza finestra lo dà per vero già all'apertura, qui contano solo i tocchi veri */
  window.__j.tocchi = 0;
  for (const ev of ["click", "pointerup", "keydown", "touchend"]) addEventListener(ev, e => { if (e.isTrusted) window.__j.tocchi++; }, true);
  const attivato = () => window.__j.tocchi > 0;
  /* audio: senza autoplay il browser rifiuta play() finché non si tocca la pagina */
  const play0 = HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play = function () {
    if (!cfg.autoplay && !attivato()) return Promise.reject(new DOMException("play() senza un tocco", "NotAllowedError"));
    return play0.call(this);
  };
  /* permesso del microfono come lo dice il browser */
  const stato = cfg.permesso || "granted";
  Object.defineProperty(Navigator.prototype, "permissions", {configurable: true, get: () => ({query: async d => ({state: d && d.name === "microphone" ? stato : "prompt"})})});
  /* sintesi: parla a cfg.msLettera ms per lettera, con onstart, onboundary a ogni parola e onend; senza tocco e senza autoplay: not-allowed */
  let cur = null;
  const ms = cfg.msLettera || 12;
  const sy = {
    speak(u) {
      if (!cfg.autoplay && !attivato()) { setTimeout(() => u.onerror && u.onerror({error: "not-allowed"}), 5); return; }
      window.__j.bordo = -1;
      window.__q8.detto.push(u.text); window.__j.linea.push({t: performance.now(), frase: u.text}); cur = u;
      setTimeout(() => {
        if (cur !== u) return;
        u.onstart && u.onstart({});
        for (const m of u.text.matchAll(/\S+/g)) setTimeout(() => { if (cur === u && u.onboundary) { window.__j.bordo = m.index; u.onboundary({name: "word", charIndex: m.index}); } }, m.index * ms);
        setTimeout(() => { if (cur === u) { cur = null; window.__j.linea.push({t: performance.now(), fine: u.text}); u.onend && u.onend({}); } }, u.text.length * ms + 30);
      }, 10);
    },
    cancel() { const u = cur; cur = null; if (u) { window.__j.cancellate++; u.onerror && u.onerror({error: "interrupted"}); } },
    getVoices() { return []; }, speaking: false, pending: false, paused: false, addEventListener() {}, removeEventListener() {}};
  Object.defineProperty(window, "speechSynthesis", {value: sy, configurable: true});
  /* riconoscimento: resta acceso finché non lo si ferma; __j.dici(frase) = l'utente parla; __j.fine() = il browser lo spegne */
  if (cfg.riconoscimento !== false) {
    class R {
      constructor() { window.__j.istanze.push(this); }
      start() {
        if (this.__on) throw new DOMException("già acceso", "InvalidStateError");
        window.__j.avvii++;
        if (cfg.ricNegato) { setTimeout(() => { this.onerror && this.onerror({error: "not-allowed"}); this.onend && this.onend(); }, 20); return; }
        this.__on = true; window.__j.attivo = this; setTimeout(() => this.onstart && this.onstart(), 5);
      }
      stop() { if (!this.__on) return; this.__on = false; window.__j.stop++; setTimeout(() => this.onend && this.onend(), 10); }
      abort() { if (!this.__on) return; this.__on = false; window.__j.abort++; setTimeout(() => { this.onerror && this.onerror({error: "aborted"}); this.onend && this.onend(); }, 10); }
    }
    window.SpeechRecognition = R; window.webkitSpeechRecognition = R;
    window.__j.dici = (t, parziale) => {
      const r = window.__j.attivo; if (!r || !r.__on) return false;
      r.onresult && r.onresult({resultIndex: 0, results: [Object.assign([{transcript: t}], {isFinal: !parziale})]}); return true;
    };
    window.__j.fine = () => { const r = window.__j.attivo; if (r && r.__on) { r.__on = false; r.onend && r.onend(); } };
  } else { window.SpeechRecognition = undefined; window.webkitSpeechRecognition = undefined; }
  /* quando compare ogni elemento della giornata, e quale frase stava dicendo */
  document.addEventListener("DOMContentLoaded", () => {
    const l = document.getElementById("st-gio-lista"); if (!l) return;
    new MutationObserver(ms_ => { for (const m of ms_) for (const n of m.addedNodes) if (n.classList && n.classList.contains("st-gio-el"))
      window.__j.comparsi.push({t: performance.now(), titolo: n.querySelector("b").textContent, frase: window.__q8.detto.length - 1, bordo: window.__j.bordo}); })
      .observe(l, {childList: true, subtree: true});
  });
}

async function apriJ(browser, opt) {
  const over = {"/api/studio/giornata": {json: GIORNATA},
                "/api/studio/info": {json: {salone: "WRC Auto", voce: !!opt.voceServer, ai: true, impostazioni: {}, nome: "Marco"}},
                ...(opt.notte ? {"/api/studio/avvisi": {json: {avvisi: [], azione: null, silenzio: true}}} : {}), ...(opt.over || {})};
  const mem = {"studio.ascolto": "sempre", ...(opt.giaFatta ? {"studio.giornata": oggi()} : {}), ...(opt.mem || {})};
  const h = await apri(browser, {...opt, over, mem, nonAprire: true});
  await h.ctx.addInitScript(initJarvis, {predefinito: opt.predefinito !== false, autoplay: opt.autoplay !== false, permesso: opt.permesso,
                                         msLettera: opt.msLettera, riconoscimento: opt.riconoscimento, ricNegato: opt.ricNegato});
  await h.page.goto(BASE + "/studio", {waitUntil: "domcontentloaded"});
  await calma(h, 300);
  h.phone = (opt.vp || "tel").startsWith("tel");
  return h;
}
const J = h => h.page.evaluate(() => ({avvii: __j.avvii, abort: __j.abort, detto: __q8.detto.slice(), comparsi: __j.comparsi.slice(), cancellate: __j.cancellate,
                                       linea: __j.linea.slice(), attivo: !!(__j.attivo && __j.attivo.__on)}));
const dici = (h, t, parz) => h.page.evaluate(([t, p]) => window.__j.dici(t, p), [t, !!parz]);
const presente = h => h.page.evaluate(() => document.getElementById("st").dataset.presente === "si");
const palcoAperto = h => h.page.evaluate(() => !document.getElementById("st-gio").hidden);
const stato = h => h.page.locator("#st-stato").innerText();
const nGio = h => reqs(h, /\/giornata$/).length;
const finita = async h => vero2(async () => (await h.page.evaluate(() => !G.attiva && !document.getElementById("st-gio-domanda").hidden)), async () => "la giornata non finisce", 20000);
function vero(c, m) { if (!c) throw new Error(m); }

const SC = [];
const sc = (nome, opt, fn) => SC.push({nome, opt, fn});

/* 1) apertura: ascolta già, senza toccare niente */
for (const vp of ["tel", "pc"]) {
  sc(`apertura-ascolta-senza-toccare-${vp}`, {vp, giaFatta: true}, async h => {
    await vero2(async () => (await J(h)).attivo, async () => "il riconoscimento non parte da solo");
    await vero2(async () => presente(h), async () => "manca il segno 'ti ascolto sempre'");
    vero(!(await h.page.isVisible("#st-porta")), "schermata d'ingresso con audio e microfono già permessi");
    vero(await h.page.evaluate(() => document.getElementById("st-libere").checked), "«Ti ascolto sempre» non è acceso di base");
    vero(/ascolto/i.test(await stato(h)), "lo stato non dice che ascolta: " + await stato(h));
    vero((await h.page.evaluate(() => __j.tocchi)) === 0, "il test ha toccato la pagina");
    vero(nGio(h) === 0, "giornata ripetuta nello stesso giorno");
    if (FOTO && vp === "tel") await h.page.screenshot({path: path.join(FOTO, "jarvis_ascolto_tel.png")});
  });
}

/* 2) «buongiorno» -> la giornata: frasi una alla volta, elementi che entrano mentre li nomina */
for (const vp of ["tel", "pc"]) {
  sc(`buongiorno-giornata-in-ordine-${vp}`, {vp, giaFatta: true, msLettera: 14}, async h => {
    await vero2(async () => (await J(h)).attivo, async () => "non ascolta");
    await dici(h, "Buongiorno Jarvis");
    await vero2(async () => palcoAperto(h), async () => "«buongiorno» non apre la giornata");
    await finita(h);
    const j = await J(h);
    const frasi = GIORNATA.passi.map(p => p.frase);
    vero(JSON.stringify(j.detto) === JSON.stringify(frasi), "frasi dette diverse: " + JSON.stringify(j.detto));
    /* ogni elemento compare mentre dice la sua frase, nell'ordine */
    const attesi = GIORNATA.passi.flatMap((p, k) => p.elementi.map(e => ({titolo: e.titolo, frase: k})));
    vero(j.comparsi.length === attesi.length, `elementi comparsi ${j.comparsi.length} invece di ${attesi.length}`);
    attesi.forEach((a, i) => { vero(j.comparsi[i].titolo === a.titolo, `ordine sbagliato: ${j.comparsi[i].titolo} al posto di ${a.titolo}`);
      vero(j.comparsi[i].frase === a.frase, `«${a.titolo}» compare durante la frase ${j.comparsi[i].frase} invece della ${a.frase}`); });
    /* uno a uno: ogni appuntamento entra quando la voce arriva alla parola che lo nomina (non tutti insieme, non prima) */
    const app = j.comparsi.filter(c => /^\d\d:\d\d/.test(c.titolo));
    const anc = GIORNATA.passi[1].elementi.map(e => e.ancora);
    vero(app.every((c, k) => c.bordo >= anc[k] - 2 && (k === 0 || c.bordo > app[k - 1].bordo)),
         "gli appuntamenti non entrano parola per parola: " + JSON.stringify(app.map(c => c.bordo)) + " ancore " + JSON.stringify(anc));
    vero(app[2].t - app[0].t > 150, "gli appuntamenti compaiono tutti insieme");
    /* e mentre la voce li nomina: dopo l'inizio della frase, prima della fine */
    const ini = j.linea.find(x => x.frase === frasi[1]).t, fin = j.linea.find(x => x.fine === frasi[1]).t;
    vero(app.every(c => c.t >= ini && c.t <= fin + 60), "gli appuntamenti non compaiono mentre li dice");
    vero(await h.page.locator("#st-gio .st-gio-el.evidenza").count() >= 1, "la Golf pronta non è evidenziata");
    vero(await h.page.locator('#st-gio-domanda a[href^="tel:"]').count() === 1, "manca il tasto per chiamare Anna");
    vero(/Vuoi che chiamiamo Anna/.test(await h.page.locator("#st-gio-domanda").innerText()), "manca la domanda finale");
    vero(/Buongiorno Marco/.test(await testoChat(h)), "la giornata non resta nella chat");
    if (FOTO) await h.page.screenshot({path: path.join(FOTO, `jarvis_finale_${vp}.png`)});
  });
}
/* le foto della giornata che compare (telefono, voce un po' più lenta) */
if (FOTO) {
  sc("foto-sequenza-giornata-tel", {vp: "tel", giaFatta: true, msLettera: 45}, async h => {
    await vero2(async () => (await J(h)).attivo, async () => "non ascolta");
    await dici(h, "buongiorno");
    const scatta = async (n, cond) => { await vero2(cond, async () => "fotogramma " + n + " non raggiunto", 30000);
      await h.page.waitForTimeout(260); await h.page.screenshot({path: path.join(FOTO, `jarvis_briefing_${n}_tel.png`)}); };
    const n = async () => (await J(h)).comparsi.length;
    await scatta(1, async () => (await n()) >= 1);
    await scatta(2, async () => (await n()) >= 3);
    await scatta(3, async () => (await n()) >= 5);
    await scatta(4, async () => (await n()) >= 8);
  });
  sc("foto-giornata-scuro-pc", {vp: "pc", giaFatta: true, tema: "dark"}, async h => {
    await vero2(async () => (await J(h)).attivo, async () => "non ascolta");
    await dici(h, "cosa c'è oggi?"); await finita(h);
    await h.page.setViewportSize({width: 1366, height: 800}); await h.page.waitForTimeout(300);
    await h.page.screenshot({path: path.join(FOTO, "jarvis_giornata_scuro_pc.png")});
  });
}
sc("varianti-del-saluto", {vp: "pc", giaFatta: true, msLettera: 2}, async h => {
  for (const f of ["ciao", "buonasera", "eccomi", "cosa c'è oggi?", "Jarvis"]) {
    await h.page.evaluate(() => { G.giornataIl = 0; VoceClassica.J.finestra = 0; });
    const prima = nGio(h);
    await vero2(async () => (await J(h)).attivo && await dici(h, f), async () => "non ascolta prima di: " + f);
    await vero2(async () => nGio(h) === prima + 1, async () => `«${f}» non fa partire la giornata`);
    /* unione 12/12: la richiesta è partita ma la risposta può non essere ancora arrivata: senza aspettare che il palco
       si apra, finita() vedeva la domanda del giro prima e la frase dopo arrivava mentre parlava (prova instabile) */
    await vero2(async () => palcoAperto(h), async () => `«${f}»: la giornata non si apre`);
    await finita(h);
    await h.page.evaluate(() => chiudiPalco());
  }
  vero(reqs(h, /\/chiedi$/).length === 0, "un saluto è andato all'assistente");
});
sc("saluto-di-nuovo-subito-dopo-dimmi", {vp: "pc", giaFatta: true, msLettera: 2}, async h => {
  await dici(h, "buongiorno"); await finita(h);
  await dici(h, "ciao"); await h.page.waitForTimeout(400);
  vero(nGio(h) === 1, "rifà tutta la giornata a ogni ciao");
  await vero2(async () => ((await J(h)).detto.slice(-1)[0] === "Ciao! Dimmi pure."), async () => "non risponde al secondo saluto");
  await dici(h, "cosa c'è oggi"); await vero2(async () => nGio(h) === 2, async () => "«cosa c'è oggi» non rifà la giornata");
});
sc("scritto-buongiorno-anche-senza-ascolto", {vp: "pc", giaFatta: true, predefinito: false, mem: {"studio.ascolto": "tocco"}, msLettera: 2}, async h => {
  vero(!(await J(h)).attivo, "con il premi-e-parla ascolta lo stesso");
  await scrivi(h, "Buongiorno"); await finita(h);
  vero(reqs(h, /\/chiedi$/).length === 0, "il saluto scritto è andato all'assistente");
});

/* 3) saluto da solo la prima volta del giorno, non a ogni ricarica; di notte niente voce */
sc("saluto-automatico-una-volta-al-giorno", {vp: "tel", msLettera: 3}, async h => {
  await vero2(async () => nGio(h) === 1, async () => "la giornata non parte da sola all'apertura");
  await finita(h);
  vero((await J(h)).detto[0] === GIORNATA.passi[0].frase, "non la dice a voce");
  vero((await h.page.evaluate(() => __j.tocchi)) === 0, "il test ha toccato la pagina");
  await h.page.reload(); await calma(h, 600);
  vero(nGio(h) === 1, "ricaricando la pagina la ripete");
  await vero2(async () => (await J(h)).attivo, async () => "dopo la ricarica non ascolta");
});
sc("notte-niente-voce-da-sola", {vp: "tel", notte: true}, async h => {
  await h.page.waitForTimeout(800);
  vero(nGio(h) === 0, "di notte la giornata parte da sola");
  vero((await J(h)).detto.length === 0, "di notte parla da solo");
  vero(!(await h.page.isVisible("#st-porta")), "di notte la schermata d'ingresso per l'audio");
  await vero2(async () => (await J(h)).attivo, async () => "di notte non ascolta (se gli parli deve sentirti)");
});
sc("storage-bloccato-non-rompe", {vp: "pc"}, async h => {
  await h.page.addInitScript(() => { for (const k of ["localStorage", "sessionStorage"]) Object.defineProperty(window, k, {get() { throw new DOMException("bloccato", "SecurityError"); }}); });
  await h.page.reload(); await calma(h, 600);
  vero(/Entra in Studio/.test(await h.page.locator("body").innerText()), "senza memoria del browser la pagina si rompe invece di chiedere l'accesso");
});

/* 4) audio bloccato (iPhone, Chrome la prima volta): schermata "Tocca ovunque", una volta per sessione */
sc("audio-bloccato-schermata-ingresso", {vp: "tel", autoplay: false, permesso: "prompt", msLettera: 3}, async h => {
  await vero2(async () => h.page.isVisible("#st-porta"), async () => "manca la schermata d'ingresso");
  const t = await h.page.locator("#st-porta").innerText();
  vero(/Buongiorno Marco|Buon pomeriggio Marco|Buonasera Marco/.test(t) && /Tocca ovunque per iniziare/.test(t), "testo d'ingresso: " + t);
  vero(/Consenti/.test(t), "non spiega il permesso del microfono: " + t);
  vero(nGio(h) === 0 && !(await J(h)).attivo, "parte prima del tocco");
  if (FOTO) await h.page.screenshot({path: path.join(FOTO, "jarvis_porta_tel.png")});
  await h.page.locator("#st-porta").tap({position: {x: 60, y: 700}});
  await vero2(async () => !(await h.page.isVisible("#st-porta")), async () => "la schermata non sparisce al tocco");
  await vero2(async () => (await J(h)).attivo, async () => "dopo il tocco non ascolta");
  await finita(h);
  vero((await J(h)).detto.length === GIORNATA.passi.length, "dopo il tocco non dice la giornata");
  await h.page.reload(); await calma(h, 600);
  vero(!(await h.page.isVisible("#st-porta")), "la schermata d'ingresso ricompare nella stessa sessione");
});
sc("audio-bloccato-giornata-al-primo-tocco", {vp: "pc", autoplay: false, permesso: "granted", msLettera: 3,
    mem: {}, over: {}}, async h => {
  /* già vista in questa sessione: niente schermata, la giornata aspetta il primo tocco (l'ascolto parte subito) */
  await h.page.evaluate(() => sessionStorage.setItem("scovo.porta", "1"));
  await h.page.reload(); await calma(h, 600);
  vero(!(await h.page.isVisible("#st-porta")), "schermata ripetuta");
  await vero2(async () => (await J(h)).attivo, async () => "non ascolta");
  vero(nGio(h) === 0, "parla senza poter suonare");
  await tocca(h, ".st-brand", {dopo: 300});
  await vero2(async () => nGio(h) === 1, async () => "al primo tocco la giornata non parte");
});

/* 5) interruzioni, eco, riavvio */
sc("interrompi-con-basta", {vp: "tel", giaFatta: true, msLettera: 40}, async h => {
  await dici(h, "buongiorno");
  await vero2(async () => (await J(h)).detto.length >= 2, async () => "non parla");
  await dici(h, "basta");
  await vero2(async () => (await voce(h)) !== "parlo", async () => "«basta» non lo ferma");
  const n = (await J(h)).detto.length;
  await h.page.waitForTimeout(900);
  vero((await J(h)).detto.length === n, "dopo «basta» continua a parlare");
  const tutti = GIORNATA.passi.reduce((a, p) => a + p.elementi.length, 0);
  await vero2(async () => (await h.page.locator("#st-gio .st-gio-el").count()) === tutti, async () => "interrotta: il resto non compare");
  vero(await palcoAperto(h), "interrotta: la giornata sparisce");
  vero(reqs(h, /\/chiedi$/).length === 0, "«basta» è andato all'assistente");
});
for (const p of ["aspetta", "ok"]) {
  sc(`interrompi-con-${p}`, {vp: "pc", giaFatta: true, msLettera: 40}, async h => {
    await dici(h, "buongiorno"); await vero2(async () => (await J(h)).detto.length >= 2, async () => "non parla");
    await dici(h, p, true);                                          /* basta il parziale: si ferma subito */
    if (p === "ok") await dici(h, p);
    await vero2(async () => (await h.page.evaluate(() => G.attiva)) === false, async () => `«${p}» non lo ferma`);
  });
}
sc("interrompi-col-tocco", {vp: "tel", giaFatta: true, msLettera: 40}, async h => {
  await dici(h, "buongiorno"); await vero2(async () => (await J(h)).detto.length >= 2, async () => "non parla");
  await tocca(h, "#st-gio .st-gio-orb", {dopo: 300});
  await vero2(async () => (await h.page.evaluate(() => G.attiva)) === false && (await voce(h)) !== "parlo", async () => "il tocco non lo ferma");
});
sc("non-sente-se-stesso", {vp: "pc", giaFatta: true, msLettera: 40}, async h => {
  await dici(h, "buongiorno"); await vero2(async () => (await J(h)).detto.length >= 2, async () => "non parla");
  const ora = (await J(h)).detto.slice(-1)[0];
  await dici(h, ora); await dici(h, "quanti lavori aperti ho");      /* la sua voce e una frase qualsiasi mentre parla */
  await h.page.waitForTimeout(300);
  vero(await h.page.evaluate(() => G.attiva), "la sua stessa voce lo interrompe");
  vero(reqs(h, /\/chiedi$/).length === 0, "mentre parla manda all'assistente quello che sente");
  await finita(h);
  await dici(h, GIORNATA.domanda.frase); await h.page.waitForTimeout(300);   /* l'eco della domanda appena finita */
  vero(reqs(h, /\/chiedi$/).length === 0, "l'eco della domanda finale va all'assistente");
});
sc("riavvio-automatico-ascolto", {vp: "tel", giaFatta: true}, async h => {
  await vero2(async () => (await J(h)).attivo, async () => "non ascolta");
  for (let i = 0; i < 3; i++) {
    const a = (await J(h)).avvii;
    await h.page.evaluate(() => __j.fine());                         /* Chrome lo spegne dopo il silenzio */
    await vero2(async () => (await J(h)).avvii === a + 1 && (await J(h)).attivo, async () => "non si riavvia da solo (giro " + i + ")");
  }
  await h.page.evaluate(() => { Object.defineProperty(document, "visibilityState", {configurable: true, get: () => "hidden"}); document.dispatchEvent(new Event("visibilitychange")); });
  await vero2(async () => !(await J(h)).attivo, async () => "con la pagina nascosta il microfono resta acceso");
  await h.page.evaluate(() => { Object.defineProperty(document, "visibilityState", {configurable: true, get: () => "visible"}); document.dispatchEvent(new Event("visibilitychange")); });
  /* 20/12: rientrando non riascolta da solo (niente «ti ascolto» a sorpresa): si tocca il cerchio */
  await h.page.waitForTimeout(600);
  vero(!(await J(h)).attivo, "tornando sulla pagina riaccende il microfono da solo");
  await h.page.locator("#st-orb").click();
  await vero2(async () => (await J(h)).attivo, async () => "toccando il cerchio dopo il rientro non riascolta");
});
sc("pausa-mentre-parla-su-iphone", {vp: "tel", giaFatta: true, msLettera: 20}, async h => {
  await h.page.evaluate(() => { window.__iosPrima = IOS; });
  /* sull'iPhone il riconoscimento si spegne mentre parla e riparte subito dopo */
  await h.page.addInitScript(() => Object.defineProperty(Navigator.prototype, "userAgent", {get: () => "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Version/17.0 Mobile/15E148 Safari/604.1"}));
  await h.page.reload(); await calma(h, 400);
  vero(await h.page.evaluate(() => IOS), "non riconosce l'iPhone");
  /* 20/12: su iPhone il microfono parte solo dopo un tocco */
  await h.page.waitForTimeout(400);
  vero(!(await J(h)).attivo, "sull'iPhone il microfono parte da solo all'apertura");
  await h.page.locator("#st-orb").click();
  await vero2(async () => (await J(h)).attivo, async () => "non ascolta");
  await scrivi(h, "Lavori aperti");
  await vero2(async () => (await voce(h)) === "parlo", async () => "non parla");
  await vero2(async () => !(await J(h)).attivo, async () => "mentre parla l'ascolto resta acceso sull'iPhone");
  await vero2(async () => (await voce(h)) !== "parlo" && (await J(h)).attivo, async () => "dopo aver parlato non riascolta");
});

/* 6) conversazione: dopo che ha parlato si risponde senza «Jarvis»; fuori dalla finestra serve il nome */
sc("finestra-conversazione-e-nome", {vp: "pc", giaFatta: true, msLettera: 2}, async h => {
  await dici(h, "buongiorno"); await finita(h);
  await dici(h, "quanti lavori aperti ho");
  await vero2(async () => reqs(h, /\/chiedi$/).some(r => r.corpo.testo === "quanti lavori aperti ho"), async () => "subito dopo la giornata non risponde");
  await h.page.waitForTimeout(300);
  await h.page.evaluate(() => { VoceClassica.J.finestra = 0; VoceClassica.J.dettoFine = 1; });
  await dici(h, "passami la chiave del dieci"); await h.page.waitForTimeout(300);
  vero(!reqs(h, /\/chiedi$/).some(r => /chiave/.test(r.corpo.testo)), "le chiacchiere dell'officina vanno all'assistente");
  await dici(h, "Jarvis, cerca una Golf diesel");
  await vero2(async () => reqs(h, /\/chiedi$/).some(r => r.corpo.testo === "cerca una Golf diesel"), async () => "«Jarvis, ...» non arriva");
});
sc("si-alla-domanda-finale", {vp: "tel", giaFatta: true, msLettera: 2}, async h => {
  await dici(h, "buongiorno"); await finita(h);
  await dici(h, "sì");
  await vero2(async () => (await h.page.locator("#st-gio-domanda .st-btn.ok.lampeggia").count()) === 1, async () => "il tasto per chiamare non si accende");
  await vero2(async () => /tasto verde/.test((await J(h)).detto.slice(-1)[0] || ""), async () => "non dice di toccare il tasto");
  vero(reqs(h, /\/chiedi$/).length === 0, "il sì è andato all'assistente");
});
sc("no-alla-domanda-finale", {vp: "pc", giaFatta: true, msLettera: 2}, async h => {
  await dici(h, "buongiorno"); await finita(h);
  await dici(h, "no grazie");
  await vero2(async () => ((await J(h)).detto.slice(-1)[0] === "Va bene."), async () => "il no non chiude la proposta");
  await tocca(h, '#st-gio [data-gio="chiudi"]', {dopo: 300});
  vero(!(await palcoAperto(h)), "«Ho capito» non chiude");
});

/* 7) microfono negato -> tastiera; premi e parla come riserva */
sc("microfono-negato-tastiera-pc", {vp: "pc", giaFatta: true, permesso: "denied"}, async h => {
  await vero2(async () => (/microfono è bloccato/i.test(await testoChat(h))), async () => "non spiega il microfono bloccato: " + await testoChat(h));
  await vero2(async () => (await h.page.evaluate(() => document.activeElement && document.activeElement.id)) === "st-testo", async () => "la tastiera non è pronta");
  vero((await J(h)).avvii === 0, "prova ad ascoltare col microfono negato");
  vero(!(await h.page.isChecked("#st-libere")), "«Ti ascolto sempre» resta acceso");
  await scrivi(h, "Lavori aperti");
  await vero2(async () => reqs(h, /\/chiedi$/).length === 1, async () => "scrivendo non risponde");
});
sc("microfono-negato-al-primo-ascolto-tel", {vp: "tel", giaFatta: true, permesso: "prompt", ricNegato: true}, async h => {
  await vero2(async () => h.page.isVisible("#st-porta"), async () => "manca la schermata d'ingresso");
  await h.page.locator("#st-porta").tap();
  await vero2(async () => (/microfono è bloccato/i.test(await testoChat(h))), async () => "non spiega il microfono bloccato");
  await vero2(async () => (await h.page.evaluate(() => document.getElementById("st").dataset.mic)) === "no", async () => "il cerchio non mostra che non sente");
  const n = (await J(h)).avvii; await h.page.waitForTimeout(800);
  vero((await J(h)).avvii === n, "continua a riprovare col microfono negato");
  if (FOTO) { await apriFoglio(h); await h.page.screenshot({path: path.join(FOTO, "jarvis_microfono_negato_tel.png")}); }
});
sc("riserva-premi-e-parla", {vp: "pc", giaFatta: true}, async h => {
  await vero2(async () => (await J(h)).attivo, async () => "non ascolta");
  await h.page.uncheck("#st-libere"); await h.page.waitForTimeout(200);
  await vero2(async () => !(await J(h)).attivo, async () => "togliendo «Ti ascolto sempre» resta acceso");
  vero(/Tocca/.test(await stato(h)), "non torna a 'Tocca e parla': " + await stato(h));
  vero(await h.page.evaluate(() => JSON.parse(localStorage.getItem("scovo.studio.ascolto"))) === "tocco", "la scelta non è ricordata");
  await tocca(h, "#st-orb", {dopo: 200});                           /* tocca e parla: ascolta una frase */
  await vero2(async () => (await voce(h)) === "ascolto", async () => "il tocco non ascolta");
  await dici(h, "lavori aperti"); await h.page.evaluate(() => __j.fine());
  await vero2(async () => reqs(h, /\/chiedi$/).some(r => r.corpo.testo === "lavori aperti"), async () => "il tocca e parla non va");
});
sc("tocco-apre-la-conversazione", {vp: "tel", giaFatta: true}, async h => {
  await vero2(async () => (await J(h)).attivo, async () => "non ascolta");
  await h.page.locator("#st-fab").tap(); await h.page.waitForTimeout(200);
  vero((await voce(h)) === "ascolto", "toccando non dice che ascolta");
  vero((await J(h)).avvii === 1, "toccando parte un secondo riconoscimento");
  await dici(h, "lavori aperti");
  await vero2(async () => reqs(h, /\/chiedi$/).some(r => r.corpo.testo === "lavori aperti"), async () => "dopo il tocco non manda la domanda");
});
sc("senza-riconoscimento-rilevamento-voce", {vp: "pc", giaFatta: true, riconoscimento: false, voceServer: true}, async h => {
  await vero2(async () => presente(h), async () => "senza riconoscimento del browser non ascolta (rilevamento della voce)");
  vero(/ascolto/i.test(await stato(h)), "stato: " + await stato(h));
});

/* 8) ondata3-jarvis: conferme a voce mentre parla, e il "sì" alla proposta fatto solo di parole da sì */
const PIANO = {risposta: "Faccio tre cose: abbasso la Golf a 15.900, la metto in vetrina e mando l'ordine dei filtri. Confermi?",
  azione: {id: 91, riassunto: "faccio: 1) cambio il prezzo della Volkswagen Golf da 16.500 € a 15.900 €; 2) metto la Volkswagen Golf in vetrina sul mini-sito e su Google; 3) mando l'ordine 12 (2 ricambi) a Ricambi Nord",
           passi: ["cambio il prezzo della Volkswagen Golf da 16.500 € a 15.900 €", "metto la Volkswagen Golf in vetrina sul mini-sito e su Google",
                   "mando l'ordine 12 (2 ricambi) a Ricambi Nord"]}, link: [], aggiorna: []};
const conPiano = {"/api/studio/chiedi": corpo => /golf/i.test(String(corpo.testo || "")) ? {json: PIANO}
  : {json: {risposta: "Fatto tutto. Se ci ripensi, dimmi annulla entro 10 minuti.", ok: true, link: [], aggiorna: [], azioni_chiuse: [91]}}};
const parlaConferma = async h => {
  await vero2(async () => (await J(h)).attivo, async () => "non ascolta");
  await dici(h, "Jarvis, golf a quindicimilanove, in vetrina e manda l'ordine");
  await vero2(async () => (await h.page.locator(".st-azione").count()) === 1, async () => "manca il riquadro «Confermi?»");
  await vero2(async () => h.page.evaluate(() => !!S.audio), async () => "non sta leggendo la conferma");
};
sc("ondata3-si-vai-mentre-legge-la-conferma", {vp: "pc", giaFatta: true, msLettera: 40, over: conPiano}, async h => {
  await parlaConferma(h);
  await dici(h, "sì vai");                                             /* prima: due parole = ignorate mentre parlava */
  await vero2(async () => reqs(h, /\/chiedi$/).some(r => r.corpo.testo === "sì vai"), async () => "«sì vai» detto mentre parla si perde");
  await vero2(async () => (await h.page.locator(".st-azione").count()) === 0, async () => "il riquadro della conferma resta");
});
sc("ondata3-grazie-mentre-parla-non-chiude-la-conferma", {vp: "pc", giaFatta: true, msLettera: 40, over: conPiano}, async h => {
  await parlaConferma(h);
  await dici(h, "grazie");
  await h.page.waitForTimeout(400);
  vero(!reqs(h, /\/chiedi$/).some(r => r.corpo.testo === "grazie"), "«grazie» mentre chiede conferma va al server (e chiuderebbe la conferma)");
  vero((await h.page.locator(".st-azione").count()) === 1, "la conferma sparisce con un grazie");
  vero(!(await h.page.evaluate(() => !!S.audio)), "«grazie» non la ferma");
});
sc("ondata3-si-e-rotto-non-e-un-si-alla-proposta", {vp: "tel", giaFatta: true, msLettera: 2}, async h => {
  await dici(h, "buongiorno"); await finita(h);
  await dici(h, "si è rotto tutto");
  await h.page.waitForTimeout(400);
  vero((await h.page.locator("#st-gio-domanda .st-btn.ok.lampeggia").count()) === 0, "«si è rotto tutto» vale come sì alla proposta");
  await vero2(async () => reqs(h, /\/chiedi$/).some(r => r.corpo.testo === "si è rotto tutto"), async () => "la frase non arriva all'assistente");
});
for (const vp of ["tel", "pc"]) {
  if (!FOTO) break;
  sc(`ondata3-foto-piano-un-solo-si-${vp}`, {vp, giaFatta: true, msLettera: 2, over: conPiano}, async h => {
    await vero2(async () => (await J(h)).attivo, async () => "non ascolta");
    await dici(h, "Jarvis, golf a quindicimilanove, in vetrina e manda l'ordine");
    await vero2(async () => (await h.page.locator(".st-azione .st-piano li").count()) === 3, async () => "il piano non ha 3 passi");
    await h.page.waitForTimeout(500);
    await h.page.locator(".st-azione").scrollIntoViewIfNeeded();
    await h.page.screenshot({path: path.join(FOTO, `jarvis_piano_${vp}.png`)});
  });
}

if (process.argv[2] === "--elenco") { process.stdout.write(JSON.stringify(SC.map(s => s.nome))); process.exit(0); }
(async () => {
  const browser = await chromium.launch();
  const risultati = [];
  for (const s of SC.filter(s => !SOLO || s.nome.includes(SOLO))) {
    let h = null; const err = [];
    try { h = await apriJ(browser, s.opt); await s.fn(h); await h.page.waitForTimeout(80); }
    catch (e) { err.push(String(e && e.message || e).split("\n")[0]); }
    try { if (h && s.nome !== "storage-bloccato-non-rompe") err.push(...await controlliFinali(h)); } catch (e) { err.push("controlli: " + e.message); }
    try { if (h) await h.ctx.close(); } catch (e) {}
    risultati.push({nome: s.nome, ok: !err.length, errori: [...new Set(err)]});
  }
  await browser.close();
  const testo = JSON.stringify({scenari: risultati}, null, 1);
  if (OUT === "-") process.stdout.write(testo); else fs.writeFileSync(OUT, testo);
  const ko = risultati.filter(r => !r.ok);
  process.stderr.write(`scenari ${risultati.length}, falliti ${ko.length}\n` + ko.map(r => ` - ${r.nome}: ${r.errori.join(" ; ")}`).join("\n") + "\n");
})().catch(e => { process.stderr.write("ERRORE " + (e.stack || e) + "\n"); process.exit(2); });
