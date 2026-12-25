/* Skovo Studio, comodità "voce": la pagina /studio nel browser (Playwright + Chromium) con le API finte di studio_q8_sim.js.
   Uso: node tests/studio_comodo_voce_sim.js <risultati.json> [cartella_screenshot]   (--elenco: solo i nomi)
   Prova: premi-e-parla (tieni premuto), stati con colore e vibrazione, interruzione, microfono negato/assente con
   ripiego sulla tastiera, conferme Sì/No grandi e dette a voce, risposte lunghe riassunte a voce, "ripeti",
   testo riconosciuto mostrato subito. Il riconoscimento vocale del telefono è finto (SpeechRecognition simulato). */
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
const {apri, calma, tocca, vero2, reqs, voce, testoChat, testoToast, apriFoglio, scrivi, controlliFinali, BASE} = mq.exports;
const {chromium} = require("playwright");

const OUT = process.argv[2] || "-";
const FOTO = process.argv[3] || "";
const SOLO = process.env.VOCE_SOLO || "";

/* riconoscimento finto più vero: risultati parziali poi finali, resta acceso finché non si chiama stop() se continuo;
   vibrazioni registrate */
function initExtra(cfg) {
  window.__v = {vibra: [], parziali: 0};
  try { Object.defineProperty(Navigator.prototype, "vibrate", {configurable: true, value: function (p) { window.__v.vibra.push(p); return true; }}); } catch (e) {}
  if (cfg.riconoscimentoVero) {
    class R {
      start() {
        window.__q8.riconosciAvviato = (window.__q8.riconosciAvviato || 0) + 1; window.__v.attivo = this;
        const parole = String(window.__q8.riconosci).split(" ");
        const parz = parole.slice(0, Math.max(1, parole.length - 1)).join(" ");
        this.__t1 = setTimeout(() => { if (this.interimResults) { window.__v.parziali++;
          this.onresult && this.onresult({resultIndex: 0, results: [Object.assign([{transcript: parz}], {isFinal: false})]}); } }, 60);
        this.__t2 = setTimeout(() => { this.onresult && this.onresult({resultIndex: 0, results: [Object.assign([{transcript: window.__q8.riconosci}], {isFinal: true})]});
          if (!this.continuous) this.stop(); }, cfg.ritardoFinale || 200);
      }
      stop() { clearTimeout(this.__t1); if (this.__finito) return; this.__finito = true; setTimeout(() => this.onend && this.onend(), 20); }
      abort() { clearTimeout(this.__t1); clearTimeout(this.__t2); this.stop(); }
    }
    window.SpeechRecognition = R; window.webkitSpeechRecognition = R;
  }
}

async function apriV(browser, opt) {
  const h = await apri(browser, {...opt, nonAprire: true});
  await h.ctx.addInitScript(initExtra, {riconoscimentoVero: !!opt.riconoscimentoVero, ritardoFinale: opt.ritardoFinale});
  await h.page.goto(BASE + "/studio", {waitUntil: "domcontentloaded"});
  await calma(h);
  h.phone = (opt.vp || "tel").startsWith("tel");
  return h;
}
const vibra = h => h.page.evaluate(() => window.__v.vibra.length);
const sentito = h => h.page.evaluate(() => { const e = document.getElementById("st-sentito"); return e && !e.hidden ? e.textContent : ""; });
/* 25/12: su Oggi lo dice il riquadro grande di Jarvis, col pannello aperto lo dice lui */
const stato = async h => await h.page.locator("#st-stato").innerText() || await h.page.evaluate(() => (document.querySelector(".nxj-frase") || {}).textContent || "");
const detto = h => h.page.evaluate(() => window.__q8.detto);
/* tieni premuto il cerchio (o il tasto in basso) per ms millisecondi */
async function tieni(h, sel, ms) {
  const b = await h.page.locator(sel).boundingBox();
  const x = b.x + b.width / 2, y = b.y + b.height / 2;
  await h.page.evaluate(([s, x, y]) => { const e = document.querySelector(s);
    e.dispatchEvent(new PointerEvent("pointerdown", {bubbles: true, pointerId: 1, pointerType: "touch", isPrimary: true, clientX: x, clientY: y, button: 0})); }, [sel, x, y]);
  await h.page.waitForTimeout(ms);
  await h.page.evaluate(([s, x, y]) => { const e = document.querySelector(s);
    e.dispatchEvent(new PointerEvent("pointerup", {bubbles: true, pointerId: 1, pointerType: "touch", isPrimary: true, clientX: x, clientY: y, button: 0}));
    e.dispatchEvent(new MouseEvent("click", {bubbles: true, clientX: x, clientY: y})); }, [sel, x, y]);
}

/* 21/12: su «Oggi» (tema Argento) il tasto piccolo in basso c'è solo quando il cerchio grande non si vede: si tocca il
   tasto della voce che c'è sullo schermo, come fa il titolare (prima queste prove cercavano sempre #st-fab e scadevano) */
async function toccaVoce(h) {
  const fab = h.page.locator("#st-fab");
  /* 25/12: col pannello di Jarvis aperto il tasto in basso resta dietro: si tocca il cerchio del pannello */
  if (!(await h.page.evaluate(() => document.getElementById("st-jarvis").classList.contains("aperto"))) && await fab.isVisible().catch(() => false)) return fab.tap();
  await h.page.evaluate(() => document.getElementById("st-orb").scrollIntoView({block: "center"}));
  return h.page.locator("#st-orb").tap();
}
const SC = [];
const sc = (nome, opt, fn) => SC.push({nome, opt, fn});
const LUNGA = "Hai tre lavori aperti: la Panda di Rossi è in lavorazione da ieri, la Golf di Bianchi è pronta e va avvisata, " +
  "la terza scheda aspetta le pastiglie che arrivano domani mattina. In magazzino mancano due filtri olio e una batteria, " +
  "e la 500 in vendita è ferma da 75 giorni: ti conviene abbassarla un po'. Oggi alle 15 hai il tagliando della Panda.";

/* 1) premi e parla */
for (const vp of ["tel", "pc"]) {
  sc(`tieni-premuto-registra-e-manda-${vp}`, {vp}, async h => {
    const sel = h.phone ? "#st-fab" : "#st-orb";
    await h.page.locator("#st-brand:visible, .st-brand:visible, main:visible, body").first().click({position: {x: 5, y: 5}});       /* un tocco vero prima: senza, Chrome non lascia vibrare (come sul telefono) */
    const b = await h.page.locator(sel).boundingBox();
    await h.page.evaluate(([s, x, y]) => document.querySelector(s).dispatchEvent(new PointerEvent("pointerdown", {bubbles: true, pointerId: 1, pointerType: "touch", isPrimary: true, clientX: x, clientY: y})), [sel, b.x + 30, b.y + 30]);
    await h.page.waitForTimeout(900);
    await vero2(async () => (await voce(h) === "ascolto"), async () => "tenendo premuto non ascolta: " + await voce(h));
    await vero2(async () => (/lascia/i.test(await stato(h))), async () => "non dice di lasciare quando ha finito: " + await stato(h));
    await vero2(async () => (await vibra(h) >= 1), async () => "non vibra all'inizio");
    if (FOTO && h.phone) await h.page.screenshot({path: path.join(FOTO, "voce_tieni_premuto_tel.png")});
    await h.page.waitForTimeout(1600);                                         /* il silenzio NON ferma: decide il dito */
    if (reqs(h, /\/trascrivi$/).length) throw new Error("con il dito giù si è fermato da solo al silenzio");
    await h.page.evaluate(s => { const e = document.querySelector(s);
      e.dispatchEvent(new PointerEvent("pointerup", {bubbles: true, pointerId: 1, pointerType: "touch", isPrimary: true}));
      e.dispatchEvent(new MouseEvent("click", {bubbles: true})); }, sel);
    await vero2(async () => (reqs(h, /\/trascrivi$/).length === 1), async () => "lasciando non manda l'audio");
    await vero2(async () => (reqs(h, /\/chiedi$/).some(r => r.corpo.testo === "Lavori aperti oggi")), async () => "domanda non mandata");
    await vero2(async () => (/Lavori aperti oggi/.test(await sentito(h))), async () => "testo capito non mostrato: " + await sentito(h));
    await vero2(async () => (reqs(h, /\/trascrivi$/).length === 1 && await h.page.evaluate(() => window.__q8.rec) === 1), async () => "il clic dopo il rilascio fa ripartire l'ascolto");
  });
}
sc("tocco-breve-resta-tocca-e-parla", {vp: "pc"}, async h => {
  await tocca(h, "#st-orb", {dopo: 200});
  await vero2(async () => (await voce(h) === "ascolto"), async () => "non ascolta");
  await vero2(async () => (/tocca/i.test(await stato(h))), async () => "non spiega come finire: " + await stato(h));
  await tocca(h, "#st-orb", {dopo: 600});
  await vero2(async () => (reqs(h, /\/chiedi$/).some(r => r.corpo.testo === "Lavori aperti oggi")), async () => "trascrizione non chiesta");
  await vero2(async () => (await vibra(h) >= 2), async () => "non vibra a inizio e fine ascolto: " + await vibra(h));
});
sc("tieni-premuto-riconoscimento-telefono", {vp: "tel", riconoscimentoVero: true, ritardoFinale: 300,
    over: {"/api/studio/info": {json: {salone: "WRC", voce: false, ai: true, impostazioni: {}}}}}, async h => {
  await tieni(h, "#st-fab", 1200);
  await vero2(async () => (reqs(h, /\/chiedi$/).some(r => r.corpo.testo === "Lavori aperti")), async () => "riconoscimento tenendo premuto: domanda non mandata");
  await vero2(async () => (await h.page.evaluate(() => window.__q8.riconosciAvviato)) === 1, async () => "riconoscimento avviato due volte");
});
sc("parziali-mostrati-subito", {vp: "tel", riconoscimentoVero: true, ritardoFinale: 700, riconosci: "Quanti lavori aperti ho",
    over: {"/api/studio/info": {json: {salone: "WRC", voce: false, ai: true, impostazioni: {}}}}}, async h => {
  await toccaVoce(h); await h.page.waitForTimeout(250);
  await vero2(async () => (/Quanti lavori aperti/.test(await sentito(h))), async () => "il testo parziale non si vede mentre parlo: " + await sentito(h), 2000);
  if (FOTO) await h.page.screenshot({path: path.join(FOTO, "voce_parziale_tel.png")});
  await vero2(async () => (reqs(h, /\/chiedi$/).some(r => r.corpo.testo === "Quanti lavori aperti ho")), async () => "domanda non mandata");
});

/* 2) stati chiari */
sc("stati-colore-e-testo", {vp: "tel", durataAudio: 2500}, async h => {
  await apriFoglio(h);
  const colore = () => h.page.evaluate(() => getComputedStyle(document.querySelector("#st-orb .st-orb-core")).backgroundImage + "|" + getComputedStyle(document.getElementById("st-stato")).backgroundColor);
  const c0 = await colore();
  await tocca(h, "#st-orb", {dopo: 200});
  const c1 = await colore();
  vero(c0 !== c1, "in ascolto il cerchio non cambia colore");
  await tocca(h, "#st-orb", {dopo: 50});
  await vero2(async () => (await voce(h) === "parlo"), async () => "non parla");
  const c2 = await colore();
  vero(c2 !== c1 && c2 !== c0, "parlando il colore non cambia");
  await vero2(async () => (/ferm|tocca/i.test(await stato(h))), async () => "parlando non dice come interrompere: " + await stato(h));
  if (FOTO) await h.page.screenshot({path: path.join(FOTO, "voce_parlo_tel.png")});
});
function vero(c, m) { if (!c) throw new Error(m); }
sc("interrompi-dal-tasto-in-basso", {vp: "tel", durataAudio: 60000}, async h => {
  await scrivi(h, "Lavori aperti"); await h.page.waitForTimeout(300);
  await vero2(async () => (await voce(h) === "parlo"), async () => "non parla");
  await toccaVoce(h); await h.page.waitForTimeout(300);
  await vero2(async () => (await voce(h) !== "parlo"), async () => "il tasto in basso non zittisce");
  await vero2(async () => (await h.page.evaluate(() => window.__q8.rec)) === 0, async () => "zittendo è partito anche l'ascolto");
});
sc("zitto-tasto-dedicato", {vp: "pc", durataAudio: 60000}, async h => {
  await scrivi(h, "Lavori aperti"); await h.page.waitForTimeout(300);
  await vero2(async () => (await h.page.locator("#st-zitto").isVisible()), async () => "manca il tasto per farlo stare zitto");
  await tocca(h, "#st-zitto", {dopo: 200});
  await vero2(async () => (await voce(h) !== "parlo"), async () => "non si ferma");
});

/* 3) microfono negato o assente: messaggio chiaro e tastiera pronta */
sc("microfono-negato-tastiera", {vp: "tel", mic: "negato"}, async h => {
  await toccaVoce(h); await h.page.waitForTimeout(600);
  await vero2(async () => (/microfono/i.test(await testoChat(h)) && /scriv/i.test(await testoChat(h))), async () => "spiegazione non in chat: " + await testoChat(h));
  await vero2(async () => (await h.page.evaluate(() => document.activeElement && document.activeElement.id)) === "st-testo", async () => "la tastiera non è pronta");
  await vero2(async () => (await voce(h)) === "", async () => "stato sporco");
  if (FOTO) await h.page.screenshot({path: path.join(FOTO, "voce_microfono_negato_tel.png")});
  await toccaVoce(h).catch(() => {}); await h.page.waitForTimeout(400);
  await vero2(async () => ((await testoChat(h)).match(/è bloccato/gi) || []).length === 1, async () => "spiegazione ripetuta a ogni tocco");
});
sc("microfono-assente-niente-riconoscimento", {vp: "pc", mic: "assente"}, async h => {
  await tocca(h, "#st-orb", {dopo: 400});
  await vero2(async () => (/scriv/i.test(await testoChat(h))), async () => "nessuna alternativa: " + await testoChat(h));
  await vero2(async () => (await h.page.evaluate(() => document.activeElement && document.activeElement.id)) === "st-testo", async () => "campo non pronto");
});

/* 4) conferme: Sì/No grandi, detti a voce */
sc("conferma-tasti-grandi", {vp: "tel"}, async h => {
  await scrivi(h, "Abbassa il prezzo della 500"); await h.page.waitForTimeout(300);
  const alt = await h.page.evaluate(() => [...document.querySelectorAll("#st-chat .st-azione button")].map(b => Math.round(b.getBoundingClientRect().height)));
  vero(alt.length === 2 && alt.every(x => x >= 56), "tasti Sì/No piccoli: " + alt);
  const larg = await h.page.evaluate(() => [...document.querySelectorAll("#st-chat .st-azione button")].map(b => Math.round(b.getBoundingClientRect().width)));
  vero(larg.every(x => x >= 120), "tasti Sì/No stretti: " + larg);
  await vero2(async () => (/sì|no/i.test(await h.page.locator("#st-chat .st-azione").innerText())), async () => "non dice che si può rispondere a voce");
  await vero2(async () => (await vibra(h) >= 1), async () => "non vibra per la conferma");
  if (FOTO) await h.page.screenshot({path: path.join(FOTO, "voce_conferma_tel.png")});
});
sc("conferma-detta-a-voce-va-al-server", {vp: "tel", riconoscimento: true, riconosci: "sì",
    over: {"/api/studio/info": {json: {salone: "WRC", voce: false, ai: true, impostazioni: {}}},
           "/api/studio/chiedi": c => /^sì$/i.test(c.testo) ? {json: {risposta: "Fatto: prezzo aggiornato.", azioni_chiuse: [77], aggiorna: ["stock"]}}
             : {json: {risposta: "Abbasso la 500 a 9.500 €?", azione: {id: 77, riassunto: "Prezzo della Fiat 500: da 9.900 a 9.500 €"}}}}}, async h => {
  await scrivi(h, "Abbassa il prezzo"); await h.page.waitForTimeout(300);
  await h.page.locator("#st-orb").tap(); await h.page.waitForTimeout(500);
  await vero2(async () => (reqs(h, /\/chiedi$/).some(r => r.corpo.testo === "sì")), async () => "il sì detto non va al server");
  await vero2(async () => (reqs(h, /\/azioni\//).length === 0), async () => "il client ha confermato da solo");
  await vero2(async () => (await h.page.locator("#st-chat .st-azione").count()) === 0, async () => "tasti Sì/No rimasti");
});
sc("conferma-ascolta-da-sola-dopo-domanda-a-voce", {vp: "tel", riconoscimento: true, riconosci: "abbassa il prezzo della 500",
    over: {"/api/studio/info": {json: {salone: "WRC", voce: false, ai: true, impostazioni: {}}}}}, async h => {
  await toccaVoce(h); await h.page.waitForTimeout(300);
  await vero2(async () => (await h.page.locator('#st-chat [data-conferma="77"]').count()) === 1, async () => "manca la conferma");
  await vero2(async () => (await h.page.evaluate(() => window.__q8.riconosciAvviato)) >= 2, async () => "dopo la domanda di conferma non si mette in ascolto del sì/no");
});

/* 5) risposte lunghe: 20/12 a voce tutta (fino a ~650 caratteri), mai «il resto è sullo schermo» */
sc("risposta-lunga-riassunta-a-voce", {vp: "pc", over: {"/api/studio/voce": {status: 503, json: {}}, "/api/studio/chiedi": {json: {risposta: LUNGA}}}}, async h => {
  await scrivi(h, "Com'è la situazione?"); await h.page.waitForTimeout(500);
  await vero2(async () => ((await testoChat(h)).includes("tagliando della Panda")), async () => "la risposta intera non è sullo schermo");
  await vero2(async () => ((await detto(h)).length >= 1), async () => "non parla");
  const d = (await detto(h))[0];
  vero(d.length <= 660, "a voce oltre il limite (" + d.length + " caratteri): " + d);
  vero(!/resto è sullo schermo/i.test(d), "dice ancora che il resto è sullo schermo: " + d);
});
sc("risposta-breve-letta-intera", {vp: "pc", over: {"/api/studio/voce": {status: 503, json: {}}}}, async h => {
  await scrivi(h, "Lavori aperti"); await h.page.waitForTimeout(400);
  await vero2(async () => ((await detto(h))[0] === "Hai 3 lavori aperti."), async () => "risposta breve cambiata: " + (await detto(h))[0]);
});

/* 6) ripeti */
sc("ripeti-tasto", {vp: "pc", over: {"/api/studio/voce": {status: 503, json: {}}}}, async h => {
  await scrivi(h, "Lavori aperti"); await h.page.waitForTimeout(400);
  await vero2(async () => (await h.page.locator("#st-ripeti").isVisible()), async () => "manca 'Ripeti'");
  await tocca(h, "#st-ripeti", {dopo: 300});
  await vero2(async () => ((await detto(h)).length === 2 && (await detto(h))[1] === "Hai 3 lavori aperti."), async () => "non ripete: " + JSON.stringify(await detto(h)));
  vero(reqs(h, /\/chiedi$/).length === 1, "ripetere ha richiesto al server");
});
sc("ripeti-a-voce-non-annulla-la-conferma", {vp: "pc", over: {"/api/studio/voce": {status: 503, json: {}}}}, async h => {
  await scrivi(h, "Abbassa il prezzo della 500"); await h.page.waitForTimeout(400);
  await scrivi(h, "ripeti"); await h.page.waitForTimeout(300);
  vero(reqs(h, /\/chiedi$/).length === 1, "'ripeti' è andato al server (e la conferma in attesa si sarebbe annullata)");
  await vero2(async () => ((await detto(h)).length === 2), async () => "non ripete");
  await vero2(async () => (await h.page.locator('#st-chat [data-conferma="77"]').count()) === 1, async () => "la conferma è sparita");
});

/* 7) testo riconosciuto: si vede subito e si corregge */
sc("sentito-e-correggi", {vp: "pc"}, async h => {
  await tocca(h, "#st-orb", {dopo: 150}); await tocca(h, "#st-orb", {dopo: 600});
  await vero2(async () => (/Lavori aperti oggi/.test(await sentito(h))), async () => "testo capito non mostrato");
  /* 14/12: a voce la chat non si apre da sola: si riapre col tasto e si tocca la frase per correggerla */
  if (await h.page.locator(".sj-back").isVisible()) { await h.page.click(".sj-back"); await h.page.waitForTimeout(200); }
  await tocca(h, "#st-chat .st-msg.io", {dopo: 150});
  await vero2(async () => (await h.page.inputValue("#st-testo")) === "Lavori aperti oggi", async () => "toccando la mia frase non la posso correggere");
});
sc("niente-sentito-lo-dice", {vp: "pc", over: {"/api/studio/trascrivi": {json: {testo: ""}}}}, async h => {
  await tocca(h, "#st-orb", {dopo: 150}); await tocca(h, "#st-orb", {dopo: 600});
  await vero2(async () => (/non ho sentito|non ho capito/i.test(await stato(h) + await sentito(h))), async () => "se non capisce non lo dice: " + await stato(h));
  vero(reqs(h, /\/chiedi$/).length === 0, "domanda vuota mandata");
});

/* 8) foto finali */
if (FOTO) {
  sc("foto-foglio-tel", {vp: "tel"}, async h => {
    await scrivi(h, "Lavori aperti"); await h.page.waitForTimeout(600);
    await h.page.screenshot({path: path.join(FOTO, "voce_foglio_tel.png")});
  });
  sc("foto-scuro-tel", {vp: "tel", tema: "dark", over: {"/api/studio/voce": {status: 503, json: {}}}}, async h => {
    await scrivi(h, "Abbassa il prezzo della 500"); await h.page.waitForTimeout(500);
    await h.page.screenshot({path: path.join(FOTO, "voce_conferma_scuro_tel.png")});
  });
  sc("foto-chiuso-tel", {vp: "tel"}, async h => { await h.page.screenshot({path: path.join(FOTO, "voce_chiuso_tel.png")}); });
  sc("foto-pc", {vp: "pc", over: {"/api/studio/voce": {status: 503, json: {}}}}, async h => {
    await scrivi(h, "Abbassa il prezzo della 500"); await h.page.waitForTimeout(500);
    await h.page.setViewportSize({width: 1366, height: 800}); await h.page.waitForTimeout(200);
    await h.page.screenshot({path: path.join(FOTO, "voce_pc.png")});
  });
}

if (process.argv[2] === "--elenco") { process.stdout.write(JSON.stringify(SC.map(s => s.nome))); process.exit(0); }
(async () => {
  const browser = await chromium.launch();
  const risultati = [];
  for (const s of SC.filter(s => !SOLO || s.nome.includes(SOLO))) {
    let h = null; const err = [];
    try { h = await apriV(browser, s.opt); await s.fn(h); await h.page.waitForTimeout(80); }
    catch (e) { err.push(String(e && e.message || e).split("\n")[0]); }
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
