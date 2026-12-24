/* Caccia ai difetti della voce (23/12): la pagina vera in Chromium con un OpenAI Realtime finto, comandato passo per passo.
   Uso: node tests/caccia_voce_sim.js    (NX_SOLO=parte-del-nome) */
"use strict";
const {apri, risposta, Dati, chiudi} = require("./studio_nuovo_sim.js");
const PROVE = [], prova = (nome, o, fn) => PROVE.push([nome, o, fn]);
const deve = (ok, cosa) => { if (!ok) throw new Error(cosa); };
const pausa = ms => new Promise(r => setTimeout(r, ms));
const fino = async (fn, cosa, ms = 6000) => { for (const t0 = Date.now(); Date.now() - t0 < ms;) { if (await fn()) return; await pausa(50); } deve(false, cosa); };
const LIVE = (m, p) => p === "/voce-live/stato" ? {permesso: true, chiave: true, attiva: true, voce: "marin", velocita: 1, tono: "normale", voci: [], toni: []}
  : p === "/voce-live/sessione" ? {chiave: "finta", modello: "gpt-realtime"} : p.startsWith("/voce-live/") ? {ok: true} : undefined;
const dice = (risposta, altro) => ({risposta, auto: [], germania: [], link: [], azione: null, passi: [], aggiorna: [], scene: [], ...altro});
const AZ = {id: 9, riassunto: "messaggio WhatsApp a Marco: la Golf è pronta"};
const PROPOSTA = dice("Lo mando a Marco?", {azione: AZ});
/* cervello finto: f(testo) per le domande; az(percorso) per i sì */
const con = (f, az) => (m, p, q, c) => p === "/chiedi" ? f(JSON.parse(c).testo) : p.startsWith("/azioni/") ? (az ? az(p) : dice("Mandato.", {azioni_chiuse: [9]})) : LIVE(m, p);
const chieste = req => req.filter(r => r.startsWith("POST /chiedi")).map(r => JSON.parse(r.slice(r.indexOf("{"))).testo);
const decisi = req => req.filter(r => /^POST \/azioni\//.test(r)).map(r => r.split(" ")[1]);
const avviso = p => p.evaluate(() => document.getElementById("st-toast").textContent);

/* FINTA: dura = ms di voce per risposta; muta = non risponde; strumento = {name, args} chiamato alle risposte «libere»; dettoDa = cosa dice */
async function collega(p, finta = {}) {
  await p.evaluate(f => { window.FINTA = {dura: 150, dettoDa: "Va bene.", ...f}; window.SPEDITI = []; window.PC = []; window.TRACCE = []; window.CANALI = [];
    Object.defineProperty(navigator, "mediaDevices", {value: {getUserMedia: async () => { const t = {readyState: "live", enabled: true, muted: false, stop() { t.readyState = "ended"; }}; window.TRACCE.push(t); return {getTracks: () => [t]}; }}, configurable: true});
    window.RTCPeerConnection = class { constructor() { this.connectionState = "connected"; window.PC.push(this); } addTrack() {} close() { this.connectionState = "closed"; } async getStats() { return new Map([["a", {type: "outbound-rtp", bytesSent: 5000}]]); }
      createDataChannel() { const c = {readyState: "connecting", suona: 0, close() { c.readyState = "closed"; }, send: x => { const m = JSON.parse(x); m._c = window.CANALI.indexOf(c); window.SPEDITI.push(m); if (m.type === "response.create" && !window.FINTA.muta) setTimeout(() => rispondi(c, m), 20); }}; window.CANALI.push(c); this.c = c; return window.CANALE = c; }
      async createOffer() { return {sdp: "x"}; } async setLocalDescription() {} async setRemoteDescription() { await new Promise(r => setTimeout(r, window.FINTA.lento || 0)); this.c.readyState = "open"; this.c.onopen(); } };
    window.EV = (...l) => l.forEach(x => window.CANALE.readyState === "open" && window.CANALE.onmessage({data: JSON.stringify(x)}));
    const rispondi = (c, m) => { const e = x => c.readyState === "open" && c.onmessage({data: JSON.stringify(x)}), F = window.FINTA, s = !m.response && F.strumento;
      e({type: "response.created", response: {}});
      if (s) return e({type: "response.done", response: {status: "completed", output: [{type: "function_call", name: s.name, call_id: "c1", arguments: JSON.stringify(s.args)}]}});
      e({type: "output_audio_buffer.started"}); e({type: "response.output_audio_transcript.done", transcript: F.dettoDa}); e({type: "response.done", response: {status: "completed", output: []}});
      c.suona = setTimeout(() => { c.suona = 0; e({type: "output_audio_buffer.stopped"}); }, F.dura); };
    /* il titolare comincia a parlare: se Jarvis sta parlando OpenAI gli taglia la voce */
    window.INIZIA = id => { window.EV({type: "input_audio_buffer.speech_started", item_id: id}); if (window.CANALE.suona) { clearTimeout(window.CANALE.suona); window.CANALE.suona = 0; window.EV({type: "output_audio_buffer.cleared"}); } };
    window.FINISCE = id => window.EV({type: "input_audio_buffer.speech_stopped", item_id: id}, {type: "input_audio_buffer.committed", item_id: id});
    window.SCRITTA = (id, t) => window.EV({type: "conversation.item.input_audio_transcription.completed", item_id: id, transcript: t}); }, finta);
  await p.evaluate(() => window.VoceLive.parti()); await fino(() => p.evaluate(() => window.CANALE && window.CANALE.readyState === "open"), "non si collega");
  let n = 0; const v = {
    inizia: async () => { const id = "i" + (++n); await p.evaluate(i => window.INIZIA(i), id); return id; }, finisce: id => p.evaluate(i => window.FINISCE(i), id), scritta: (id, t) => p.evaluate(([i, t]) => window.SCRITTA(i, t), [id, t]),
    dice: async t => { const id = await v.inizia(); await v.finisce(id); await v.scritta(id, t); return id; },
    /* cosa è stato consegnato alla voce da dire */
    dette: () => p.evaluate(() => window.SPEDITI.filter(x => x.type === "conversation.item.create").map(x => x._c + ":" + JSON.stringify(x.item))),
    zitto: () => fino(() => p.evaluate(() => !window.CANALE.suona && window.Jarvis.voce === "ascolto"), "non torna in ascolto")};
  return v;
}
const MSG = /messaggio a Marco/;

/* ---------- un sì detto per altro ---------- */
prova("«perfetto» detto allo stock appena aperto non manda il messaggio in attesa; poi il sì vale", {dati: con(t => MSG.test(t) ? PROPOSTA : dice("Ecco lo stock."))}, async ({p, req}) => { const v = await collega(p);
  await v.dice("manda un messaggio a Marco"); await fino(() => p.evaluate(() => !!S.azione), "niente azione"); await v.zitto(); await v.dice("apri lo stock"); await fino(() => chieste(req).length === 2, "ordine perso"); await v.zitto();
  await v.dice("Perfetto."); await pausa(500); deve(!decisi(req).length, "messaggio mandato con un «perfetto» detto per altro"); await fino(async () => (await v.dette()).some(x => /confermi/i.test(x) && /Golf/.test(x)), "non richiede la conferma"); await v.zitto();
  await v.dice("Sì."); await fino(() => decisi(req).join() === "/azioni/9/conferma", "il sì non vale: " + decisi(req)); });
for (const f of ["Ok, grazie mille", "Giusto."]) prova(`«${f}» detto per altro non conferma`, {dati: con(t => MSG.test(t) ? PROPOSTA : dice("Ecco lo stock."))}, async ({p, req}) => { const v = await collega(p);
  await v.dice("manda un messaggio a Marco"); await fino(() => p.evaluate(() => !!S.azione), "niente azione"); await v.zitto(); await v.dice("apri lo stock"); await fino(() => chieste(req).length === 2, "ordine perso"); await v.zitto(); await v.dice(f); await pausa(600); deve(!decisi(req).length && chieste(req).length === 2, "arriva al server, che lo prende per un sì"); });
prova("«ok» cominciato prima che la domanda sia stata fatta non conferma", {dati: con(async t => { await pausa(500); return PROPOSTA; })}, async ({p, req}) => { const v = await collega(p);
  await v.dice("manda un messaggio a Marco"); await pausa(200); const id = await v.inizia(); await fino(() => p.evaluate(() => !!S.azione), "niente azione"); await v.finisce(id); await v.scritta(id, "ok"); await pausa(500); deve(!decisi(req).length, "confermato senza aver sentito la domanda"); });
for (const f of ["Sì ma a dodicimila", "Sì, mandalo a Luca", "Ok mostrami le auto", "Ok ma prima fammelo leggere"]) prova(`«${f}» non è un sì, nemmeno se il modello lo prende per tale`, {dati: con(t => MSG.test(t) ? PROPOSTA : dice("Va bene."))}, async ({p, req}) => { const v = await collega(p, {strumento: {name: "decidi_azione", args: {si: true}}});
  await v.dice("manda un messaggio a Marco"); await fino(() => p.evaluate(() => !!S.azione), "niente azione"); await v.zitto(); await v.dice(f); await fino(() => chieste(req).includes(f) || decisi(req).length, "frase persa"); await pausa(300); deve(!decisi(req).length, "azione confermata"); });
for (const f of ["Sì", "Ok, vai", "Sì, mandalo subito a Marco", "sì sì, manda pure il messaggio"]) prova(`«${f}» conferma`, {dati: con(t => MSG.test(t) ? PROPOSTA : dice("Va bene."))}, async ({p, req}) => { const v = await collega(p, {strumento: {name: "decidi_azione", args: {si: true}}});
  await v.dice("manda un messaggio a Marco"); await fino(() => p.evaluate(() => !!S.azione), "niente azione"); await v.zitto(); await v.dice(f); await fino(() => decisi(req).join() === "/azioni/9/conferma", "non conferma: " + decisi(req) + " " + chieste(req)); });
let giu = 0; prova("cade la rete sul sì: l'azione resta e il secondo sì vale", {dati: con(() => PROPOSTA, () => giu++ ? dice("Mandato.", {azioni_chiuse: [9]}) : risposta(503, {error: "x"}))}, async ({p, req}) => { giu = 0; const v = await collega(p);
  await v.dice("manda un messaggio a Marco"); await fino(() => p.evaluate(() => !!S.azione), "niente azione"); await v.zitto(); await v.dice("Sì"); await fino(() => decisi(req).length === 1, "non parte"); await pausa(500); await v.zitto(); deve(await p.evaluate(() => !!S.azione), "l'azione è sparita"); await v.dice("Sì"); await fino(() => decisi(req).length === 2, "il secondo sì va a vuoto"); await fino(() => p.evaluate(() => !S.azione), "resta in attesa"); });
prova("domanda nata da una frase scritta: il «sì» detto a voce arriva al cervello", {dati: con(t => /Rossi/.test(t) ? dice("Intendi Mario Rossi?") : dice("Fatto."))}, async ({p, req}) => { await p.evaluate(() => Studio.chiedi("prepara il preventivo per Rossi")); await pausa(300); const v = await collega(p); await v.dice("Sì."); await fino(() => chieste(req).at(-1) === "Sì.", "il sì si perde"); });

/* ---------- rumore, eco ---------- */
prova("un rumore taglia la risposta: Jarvis la finisce, e non all'infinito", {dati: con(() => dice("Hai incassato dodicimila euro."))}, async ({p}) => { const v = await collega(p, {dura: 2500}); const n = () => p.evaluate(() => window.SPEDITI.filter(x => x.type === "response.create").length);
  await v.dice("quanto ho incassato"); await fino(() => p.evaluate(() => !!window.CANALE.suona), "non parla"); let x = await n(); for (let i = 0; i < 3; i++) { await v.dice(""); await fino(async () => await n() === x + 1, "resta muto a metà"); x++; await fino(() => p.evaluate(() => !!window.CANALE.suona), "non riparte"); }
  await v.dice(""); await pausa(500); deve(await n() === x, "ricomincia all'infinito"); });
prova("la sua voce che torna dal microfono non è un ordine; una frase vera detta sopra sì", {dati: con(() => dice("Hai tre auto."))}, async ({p, req}) => { const v = await collega(p, {dura: 3000, dettoDa: "Hai tre auto ferme da più di sessanta giorni, la prima è la Golf grigia del duemilaquindici."});
  await v.dice("quali auto sono ferme"); await fino(() => p.evaluate(() => !!window.CANALE.suona), "non parla"); await v.dice("Tre auto ferme da più di sessanta giorni, la prima è la Golf"); await pausa(400); deve(chieste(req).length === 1, "si è risposto da solo: " + chieste(req)); await fino(() => p.evaluate(() => !!window.CANALE.suona), "non riprende");
  await v.dice("abbassa la Golf grigia di trecento euro"); await fino(() => chieste(req).length === 2, "ordine vero scartato"); });
prova("frasi inventate dalla trascrizione non sono ordini", {dati: con(() => dice("Fatto."))}, async ({p, req}) => { const v = await collega(p); for (const f of ["Auto usate, preventivo, tagliando, permuta, appuntamento, Golf, Audi, Panda, Jarvis.", "Preventivo, tagliando, permuta.", "Grazie per l'attenzione!"]) { await v.dice(f); await pausa(150); } deve(!chieste(req).length, "al cervello: " + chieste(req)); await v.dice("preventivo per la Panda"); await fino(() => chieste(req).length === 1, "ordine vero scartato"); });

/* ---------- niente si perde ---------- */
prova("tocca per chiudere appena ha parlato: l'ordine parte lo stesso e il microfono è già spento", {dati: con(() => dice("Preparato."))}, async ({p, req}) => { const v = await collega(p); const id = await v.inizia(); await v.finisce(id); await p.evaluate(() => window.VoceLive.tocca()); deve(await p.evaluate(() => window.TRACCE.every(t => t.readyState === "ended")), "microfono acceso"); await pausa(300); await v.scritta(id, "manda un messaggio a Marco");
  await fino(() => chieste(req).join() === "manda un messaggio a Marco", "ordine perso"); deve(!(await p.evaluate(() => window.VoceLive.attiva())), "la conversazione resta aperta"); });
prova("tocca mentre la frase non arriva: si chiude e lo dice", {dati: con(() => dice("x"))}, async ({p}) => { const v = await collega(p); await v.inizia(); await p.evaluate(() => window.VoceLive.tocca()); await fino(() => p.evaluate(() => !window.VoceLive.attiva()), "non si chiude"); deve(/ripetila/.test(await avviso(p)), "non lo dice: " + await avviso(p)); });
prova("si ricollega mentre Jarvis lavora: la risposta si sente nel collegamento nuovo", {dati: con(async () => { await pausa(1500); return dice("Hai incassato dodicimila euro."); })}, async ({p, req}) => { const v = await collega(p); await v.dice("quanto ho incassato"); await pausa(300); await p.evaluate(() => { const c = window.PC.at(-1); c.connectionState = "failed"; c.onconnectionstatechange(); });
  await fino(() => p.evaluate(() => window.PC.length === 2), "non si ricollega"); await fino(async () => (await v.dette()).some(x => x.startsWith("1:") && /dodicimila/.test(x)), "la risposta non si sente"); deve(chieste(req).length === 1, "ordine rifatto"); });
prova("quello detto a voce resta scritto nella conversazione", {dati: con(() => dice("Hai due impegni."))}, async ({p}) => { const v = await collega(p); await v.dice("che appuntamenti ho domani"); await fino(() => p.evaluate(() => [...document.querySelectorAll("#st-chat .st-msg.lui")].some(x => /due impegni/.test(x.textContent))), "niente risposta"); const io = await p.evaluate(() => [...document.querySelectorAll("#st-chat .st-msg.io")].map(x => x.textContent)); deve(io.join() === "che appuntamenti ho domani", "nella conversazione manca la domanda: " + io); });

/* ---------- collegamento e microfono ---------- */
prova("OpenAI chiude il canale: si ricollega, la seconda volta lo dice", {dati: con(() => dice("x"))}, async ({p}) => { await collega(p); const cade = () => p.evaluate(() => { const c = window.CANALE; c.readyState = "closed"; if (c.onclose) c.onclose(); }); await cade(); await fino(() => p.evaluate(() => window.PC.length === 2 && window.CANALE.readyState === "open"), "resta «Ti ascolto» ma è morto"); await cade(); await fino(async () => /tocca di nuovo/.test(await avviso(p)), "non lo dice"); deve(!(await p.evaluate(() => window.VoceLive.attiva())), "resta acceso"); });
prova("il telefono ammutolisce il microfono (telefonata): se ne accorge", {dati: con(() => dice("x"))}, async ({p}) => { await collega(p); await p.evaluate(() => { const t = window.TRACCE.at(-1); t.muted = true; if (t.onmute) t.onmute(); }); await fino(() => p.evaluate(() => window.PC.length === 2), "microfono morto senza dirlo", 7500); });
prova("la voce di riserva tace al tocco e non parla insieme all'altra", {dati: con(t => dice("Risposta a " + t))}, async ({p}) => { const v = await collega(p, {muta: true}); await p.evaluate(() => { window.DETTE = []; window.ZITTA = 0; let via; window.Voce.ripiego = t => { window.DETTE.push(t); return new Promise(r => { via = r; }); }; const z = window.Voce.zitto; window.Voce.zitto = function () { window.ZITTA++; if (via) via(); return z.apply(this, arguments); }; });
  await v.dice("che appuntamenti ho domani"); await fino(() => p.evaluate(() => window.DETTE.length === 1), "resta muto", 11000); deve(await p.evaluate(() => window.SPEDITI.some(x => x.type === "response.cancel")), "la risposta in ritardo si sentirebbe sopra"); await p.evaluate(() => window.VoceLive.tocca()); await pausa(200); deve(await p.evaluate(() => window.ZITTA > 0 && !window.VoceLive.attiva()), "continua a parlare dopo il tocco"); });

/* ---------- quello che si vede ---------- */
prova("«ciao» scritto: risponde, e la schermata della giornata non parte; «buongiorno» sì", {dati: LIVE}, async ({p, req}) => { await p.evaluate(() => Studio.chiedi("ciao")); await pausa(700); deve(!req.some(r => /giornata/.test(r)), "parte la giornata"); deve(await p.evaluate(() => [...document.querySelectorAll("#st-chat .st-msg.lui")].some(x => /Dimmi pure/.test(x.textContent))), "non risponde niente"); await p.evaluate(() => Studio.chiedi("buongiorno")); await fino(() => req.some(r => /giornata/.test(r)), "«buongiorno» non fa la giornata"); });

(async () => {
  const solo = process.env.NX_SOLO || ""; let no = 0, tot = 0;
  for (const [nome, o, fn] of PROVE.filter(([n]) => n.includes(solo))) { let x, e = ""; tot++;
    try { x = await apri(o); await fn(x); if (x.err.length) e = "errore JavaScript: " + x.err[0]; } catch (y) { e = String(y.message || y).split("\n")[0]; if (x && x.err.length) e += " | " + x.err[0]; }
    if (x) await x.c.close().catch(() => {}); if (e) no++; console.log((e ? "NO  " : "ok  ") + nome + (e ? "  →  " + e : "")); }
  await chiudi(); console.log(`${tot - no} su ${tot}`); process.exitCode = no ? 1 : 0;
})();
