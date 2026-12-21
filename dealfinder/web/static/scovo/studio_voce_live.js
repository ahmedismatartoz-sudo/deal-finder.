/* 20/12 voce dal vivo di Jarvis (studio_voce_live.py): il telefono parla con OpenAI Realtime (WebRTC) con una chiave
   usa-e-getta del server; la voce fa solo «bocca e orecchie»: il lavoro lo fa /api/studio/chiedi (il cervello di sempre).
   Le azioni si confermano solo se l'ultima frase del titolare è un sì (o con il tasto), poi decide il server.
   21/12, riordino: dentro Studio questa è LA voce di chi ce l'ha. Non si ruba più i tocchi del cerchio: si presenta a
   Voce (studio_jarvis_stato.js), che la sceglie in Voce.tocca(); lo stato sullo schermo passa da Jarvis.vai(); la
   risposta, le conferme e il file da scaricare li disegna Studio.mostraRisposta, come per le domande scritte.
   La stessa conversazione gira anche da sola nella pagina /studio/voce (scelta della voce), con i suoi fumetti. */
(() => {
"use strict";
const $ = id => document.getElementById(id);
const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const IN_STUDIO = !$("vl-impostazioni") && !!$("st-orb");
const ST = () => window.Studio || {};
const Jv = window.Jarvis, token = (() => { try { return JSON.parse(localStorage.getItem("scovo.token")); } catch (e) { return null; } })();
const V = {stato: null, pc: null, dc: null, mic: null, audio: null, ultimaFrase: "", azione: null, lavori: 0};

/* la rete: dentro Studio è quella di Studio (accesso scaduto, connessione lenta, schede animate); le domande della voce
   portano X-Voce-Live, così le cose da fare vanno sempre al cervello forte. Nella pagina /studio/voce, che non carica
   studio.js, una chiamata semplice con lo stesso token. */
async function apiPagina(path, opts = {}) {
  const headers = {"Content-Type": "application/json", ...(opts.intestazioni || {})};
  if (token) headers.Authorization = "Bearer " + token;
  const res = await fetch(path, {method: opts.method || (opts.body ? "POST" : "GET"), headers,
                                 body: opts.body ? JSON.stringify(opts.body) : undefined});
  if (opts.blob && res.ok) return res.blob();
  let d = null; try { d = await res.json(); } catch (e) {}
  if (!res.ok) { const x = new Error((d && (d.errore || d.error)) || "Il server non risponde, riprova"); x.status = res.status; throw x; }
  return d;
}
const api = (path, opts = {}) => (IN_STUDIO && ST().api ? ST().api : apiPagina)(path,
  path === "/api/studio/chiedi" ? {...opts, intestazioni: {"X-Voce-Live": "1"}} : opts);
function avviso(t) { if (IN_STUDIO) { if (t && ST().toast) ST().toast(t); return; }
  const a = $("vl-avviso"); if (a) { a.textContent = t || ""; a.hidden = !t; } }
/* lo stato sullo schermo: in Studio lo tiene Jarvis (ascolta -> ascolto, pensa, parla, "" -> riposo) */
const STATI_ST = {ascolta: "ascolto", parla: "parla", pensa: "pensa"};
function stato(s, t, opz) {
  if (IN_STUDIO) { Jv.vai(STATI_ST[s] || "riposo", {testo: t, ...(opz || {})}); return; }
  if ($("vl-parla")) $("vl-parla").dataset.stato = s || ""; if (t != null && $("vl-stato")) $("vl-stato").textContent = t; }
/* i fumetti delle frasi dette ci sono solo nella pagina /studio/voce: in Studio sullo schermo va la risposta di Jarvis */
function bolla(t, chi) { if (!t || IN_STUDIO) return;
  const b = document.createElement("div"); b.className = "vl-bolla " + chi; b.textContent = t;
  const c = $("vl-chat"); if (!c) return; c.prepend(b); while (c.children.length > 30) c.lastChild.remove(); }
function tasto(on) { const t = $("vl-tasto"); if (!t) return; t.setAttribute("aria-pressed", on ? "true" : "false");
  $("vl-tasto-testo").textContent = on ? "Basta così" : "Parla con Jarvis"; }
function mostraAzione(az) {
  if (IN_STUDIO) return;            /* in Studio la scheda «Confermi?» la disegna già mostraRisposta, con i suoi tasti */
  if (!$("vl-azione")) return;
  if (!az) { $("vl-azione").hidden = true; return; }
  $("vl-azione-testo").textContent = "Confermi? " + (az.riassunto || (az.passi || []).join(" · ")); $("vl-azione").hidden = false; }

/* 20/12 sera (titolare: «prezzi sballati, dice le cose disordinate»): alla voce i numeri arrivano già in parole
   (14.000 € -> quattordicimila euro), come fa voce.py sul server, così non li legge storti */
const UNITA = ["zero", "uno", "due", "tre", "quattro", "cinque", "sei", "sette", "otto", "nove", "dieci", "undici", "dodici", "tredici",
               "quattordici", "quindici", "sedici", "diciassette", "diciotto", "diciannove"];
const DECINE = ["", "", "venti", "trenta", "quaranta", "cinquanta", "sessanta", "settanta", "ottanta", "novanta"];
function sottoMille(n) {
  if (n < 20) return UNITA[n];
  if (n < 100) { const d = Math.floor(n / 10), u = n % 10; let p = DECINE[d]; if (u === 1 || u === 8) p = p.slice(0, -1); return p + (u ? UNITA[u] : ""); }
  const c = Math.floor(n / 100), r = n % 100;
  return (c === 1 ? "cento" : UNITA[c] + "cento") + (r ? sottoMille(r) : "");
}
function inParole(n) {
  if (n < 1000) return sottoMille(n);
  if (n < 1e6) { const m = Math.floor(n / 1000), r = n % 1000; let mm = sottoMille(m); if (m > 20 && m % 10 === 1) mm = mm.slice(0, -1);
    return (m === 1 ? "mille" : mm + "mila") + (r ? sottoMille(r) : ""); }
  if (n < 1e9) { const m = Math.floor(n / 1e6), r = n % 1e6; return (m === 1 ? "un milione" : sottoMille(m) + " milioni") + (r ? " " + inParole(r) : ""); }
  return String(n);
}
function perLaVoce(t) {
  t = String(t || "").replace(/https?:\/\/\S+/g, "").replace(/[*_#`|]/g, " ").replace(/€/g, " euro");
  t = t.replace(/\b(\d{1,2})[:.](\d{2})\b(?!\d)/g, (m, h, mi) => (+h < 24 && +mi < 60) ? inParole(+h) + (mi === "00" ? "" : " e " + inParole(+mi)) : m);
  t = t.replace(/(?<![\w.,])(\d{1,3}(?:[.\u00a0 ]\d{3})+|\d+)(,\d{1,2})?(?!\w)/g, (m, i, d) => {
    const n = parseInt(i.replace(/[.\u00a0 ]/g, ""), 10); if (!isFinite(n)) return m;
    return inParole(n) + (d && +d.slice(1) > 0 ? " virgola " + inParole(+d.slice(1)) : ""); });
  return t.replace(/\s+/g, " ").trim().slice(0, 2500);
}

/* ---------- impostazioni ---------- */
async function carica() {
  if (!token) { avviso("Apri questa pagina da Skovo Studio (tasto «🎙️ Parla dal vivo» sotto il cerchio di Jarvis)."); return; }
  try { V.stato = await api("/api/studio/voce-live/stato"); }
  catch (e) { avviso(e.status === 401 ? "Apri questa pagina da Skovo Studio (tasto «🎙️ Parla dal vivo» sotto il cerchio di Jarvis): da qui non risulti collegato." : e.message); return; }
  if (!V.stato.permesso) { avviso("La voce dal vivo non è ancora attiva per questo account."); return; }
  if (!V.stato.chiave) avviso("Manca la chiave di OpenAI sul server: senza, la voce dal vivo non parte.");
  $("vl-impostazioni").hidden = false;
  disegna();
}
function disegna() {
  const s = V.stato;
  $("vl-attiva").checked = !!s.attiva;
  $("vl-parla").hidden = false;
  $("vl-voci").innerHTML = s.voci.map(v => `<li class="vl-voce${v.id === s.voce ? " scelta" : ""}">
      <button type="button" class="vl-btn vl-play" data-ascolta="${esc(v.id)}" aria-label="Ascolta ${esc(v.id)}">▶</button>
      <span><b>${esc(v.id)}</b><small>${esc(v.descrizione)}</small></span>
      ${v.id === s.voce ? `<span class="vl-nota">In uso</span>` : `<button type="button" class="vl-btn usa" data-usa="${esc(v.id)}">Usa questa</button>`}</li>`).join("");
  $("vl-velocita").value = s.velocita; $("vl-velocita-n").textContent = "×" + Number(s.velocita).toFixed(2);
  $("vl-toni").innerHTML = s.toni.map(t => `<button type="button" class="vl-btn" data-tono="${esc(t.id)}" aria-pressed="${t.id === s.tono}">${esc(t.nome)}</button>`).join("");
}
async function salva(cambi) {
  try { const r = await api("/api/studio/voce-live/impostazioni", {body: cambi}); Object.assign(V.stato, r); disegna();
        if (V.pc && ("voce" in cambi || "velocita" in cambi || "tono" in cambi)) bolla("La voce nuova vale dalla prossima conversazione.", "nota"); }
  catch (e) { avviso(e.message); }
}
let campione = null;
async function ascolta(voce, btn) {
  try { if (campione) campione.pause(); btn.disabled = true;
        const blob = await api("/api/studio/voce-live/campione?voce=" + encodeURIComponent(voce), {blob: true});
        campione = new Audio(URL.createObjectURL(blob)); await campione.play(); }
  catch (e) { avviso(e.message); } finally { btn.disabled = false; }
}
document.addEventListener("click", e => {
  const b = e.target.closest("button"); if (!b) return;
  if (b.dataset.ascolta) ascolta(b.dataset.ascolta, b);
  else if (b.dataset.usa) salva({voce: b.dataset.usa});
  else if (b.dataset.tono) salva({tono: b.dataset.tono});
  else if (b.dataset.decidi) decidiTasto(b.dataset.decidi === "si");
  else if (b.id === "vl-tasto") V.pc ? ferma() : parti();
});
document.addEventListener("change", e => {
  if (e.target.id === "vl-attiva") { if (!e.target.checked && V.pc) ferma(); salva({attiva: e.target.checked}); }
  if (e.target.id === "vl-velocita") salva({velocita: Number(e.target.value)});
});
document.addEventListener("input", e => { if (e.target.id === "vl-velocita") $("vl-velocita-n").textContent = "×" + Number(e.target.value).toFixed(2); });

/* ---------- conversazione ---------- */
/* 20/12: l'errore vero di OpenAI va nei log del server (VOCELIVE errore), così si capisce cosa non va */
function segnala(testo) { api("/api/studio/voce-live/errore", {body: {testo: String(testo || "").slice(0, 500)}}).catch(() => {}); }
function manda(ev) { if (V.dc && V.dc.readyState === "open") V.dc.send(JSON.stringify(ev)); }
function risultato(callId, dati) {
  manda({type: "conversation.item.create", item: {type: "function_call_output", call_id: callId, output: JSON.stringify(dati)}});
  manda({type: "response.create"});
}
async function parti() {
  avviso(""); stato("pensa", "Mi collego…"); tasto(true);
  try {
    V.mic = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true}});
    const s = await api("/api/studio/voce-live/sessione", {method: "POST", body: {}});
    const pc = new RTCPeerConnection(); V.pc = pc;
    V.audio = new Audio(); V.audio.autoplay = true;
    pc.ontrack = ev => { V.audio.srcObject = ev.streams[0]; };
    V.mic.getTracks().forEach(t => pc.addTrack(t, V.mic));
    V.dc = pc.createDataChannel("oai-events");
    V.dc.onmessage = ev => { try { evento(JSON.parse(ev.data)); } catch (e) {} };
    V.dc.onopen = () => stato("ascolta", "Ti ascolto…");
    pc.onconnectionstatechange = () => { if (["failed", "disconnected"].includes(pc.connectionState) && V.pc === pc) { ferma(); avviso("La connessione si è interrotta: tocca di nuovo per riprendere."); } };
    const offerta = await pc.createOffer(); await pc.setLocalDescription(offerta);
    let r;
    try { r = await fetch("https://api.openai.com/v1/realtime/calls?model=" + encodeURIComponent(s.modello || "gpt-realtime"),
      {method: "POST", body: offerta.sdp, headers: {Authorization: "Bearer " + s.chiave, "Content-Type": "application/sdp"}}); }
    catch (e) { segnala("rete: " + (e && e.message)); throw new Error("Non riesco a raggiungere la voce dal vivo (rete)"); }
    if (!r.ok) { let t = ""; try { t = await r.text(); } catch (e) {}
      segnala("calls " + r.status + ": " + t.slice(0, 400));
      throw new Error("La voce dal vivo non risponde (" + r.status + "): riprova tra poco"); }
    await pc.setRemoteDescription({type: "answer", sdp: await r.text()});
  } catch (e) {
    ferma();
    avviso(e && e.name === "NotAllowedError" ? "Serve il permesso del microfono: consentilo e riprova." : (e.message || "Non sono riuscito a partire"));
  }
}
function ferma() {
  try { if (V.dc) V.dc.close(); } catch (e) {}
  try { if (V.pc) V.pc.close(); } catch (e) {}
  if (V.mic) V.mic.getTracks().forEach(t => t.stop());
  if (V.audio) { V.audio.srcObject = null; }
  V.pc = V.dc = V.mic = null;
  tasto(false);
  stato("", IN_STUDIO ? "Tocca il cerchio e parla" : "Tocca e parla");
}
function evento(m) {
  switch (m.type) {
    case "input_audio_buffer.speech_started": V.fresca = false; stato("ascolta", "Ti ascolto…"); break;
    case "conversation.item.input_audio_transcription.completed":
      V.ultimaFrase = String(m.transcript || "").trim(); V.fresca = true; bolla(V.ultimaFrase, "io");
      if (palco() && !V.azione && !V.detta) palco().anticipa(V.ultimaFrase); break;      /* si muove appena ha capito, senza aspettare la risposta */
    case "output_audio_buffer.started": stato("parla", "Jarvis parla… puoi interromperlo"); break;
    case "output_audio_buffer.stopped": if (!V.lavori) stato("ascolta", "Ti ascolto…"); break;
    case "response.output_audio_transcript.done": case "response.audio_transcript.done":
      V.detta = String(m.transcript || "").trim(); bolla(m.transcript, "lui"); break;
    case "response.done": { const f = ((m.response && m.response.output) || []).filter(o => o.type === "function_call"), detta = V.detta; V.detta = ""; f.forEach(strumento); if (!f.length && detta && !V.lavori) daSola(detta); break; }
    case "error": if (m.error && m.error.message) { bolla("Errore della voce: " + m.error.message, "nota"); segnala("evento: " + m.error.message); } break;
  }
}
/* ha risposto da sola, senza passare dal cervello. Se era una cosa da FARE non è successo niente: la si manda al cervello per forza
   (mai un «fatto» finto). Se era una domanda coi dati che ha già, la scena parte lo stesso. */
const palco = () => IN_STUDIO && window.StudioPalco && window.StudioPalco.daVoce ? window.StudioPalco : null;
const DA_FARE = /\b(?:ricorda(?:mi|rmi)|promemoria|fissa(?:mi|re)?|segna(?:mi|re)?|aggiungi|metti(?:mi)?|manda(?:gli|le|mi|re)?|invia(?:gli|le|re)?|scrivi(?:gli|le)?|pubblica(?:re)?|abbassa(?:re)?|alza(?:re)?|ribassa|cambia(?:re)?|togli(?:ere)?|elimina(?:re)?|cancella(?:re)?|sposta(?:re)?|crea(?:re)?|prepara(?:mi|re)?|controlla la targa)\b/i;
const DICE_FATTO = /\b(?:fatto|messo|messa|segnat[oa]|fissat[oa]|aggiunt[oa]|inviat[oa]|mandat[oa]|preparat[oa]|pubblicat[oa]|spostat[oa]|cambiat[oa]|abbassat[oa]|alzat[oa]|tolt[oa]|eliminat[oa]|te lo ricordo|ti ricord(?:o|er[òo])|ci penso|lo faccio|provvedo|va bene|certo|subito|un attimo|vediamo)\b/i;
async function daSola(detta) {
  for (let i = 0; i < 12 && !V.fresca; i++) await new Promise(r => setTimeout(r, 120));      /* la trascrizione di chi parla può arrivare dopo */
  const frase = V.fresca ? V.ultimaFrase : ""; if (!frase) return;
  if (DA_FARE.test(frase) && DICE_FATTO.test(detta) && !/\?/.test(detta) && !V.azione && V.forzata !== frase) { V.forzata = frase;
    return manda({type: "response.create", response: {tool_choice: {type: "function", name: "chiedi_a_jarvis"}}}); }
  if (palco()) palco().daVoce(frase, detta);
}
async function strumento(o) {
  let a = {}; try { a = JSON.parse(o.arguments || "{}"); } catch (e) {}
  if (o.name === "chiedi_a_jarvis") {
    const domanda = String(a.richiesta || V.ultimaFrase || "").slice(0, 2000);
    V.lavori++; stato("pensa", "Jarvis ci pensa…", {da: "voce", perche: "domanda a voce"});
    const turno = IN_STUDIO ? Jv.scena.turno() : undefined;      /* la scheda animata di prima si chiude (solo con ?jarvis=1) */
    let out;
    try { out = (await api("/api/studio/chiedi", {body: {testo: domanda}})) || {}; }
    catch (e) { out = {risposta: "Non riesco a raggiungere Jarvis: " + e.message}; }
    finally { V.lavori--; }
    if (out.azione) { V.azione = out.azione; mostraAzione(out.azione); }
    const file = out.schermo && out.schermo.file;
    /* in Studio la risposta, il «Confermi?» e la scheda del file li disegna Studio, come per le domande scritte */
    if (IN_STUDIO && ST().mostraRisposta) { try { ST().mostraRisposta(out, {turno, domanda}); } catch (e) { Jv.scena.chiudi(); } }
    else if (file) bolla("📄 " + (file.nome || "File pronto") + ": lo trovi in Studio, nella chat «File preparati da Jarvis».", "nota");
    risultato(o.call_id, {risposta: perLaVoce(out.risposta) || "(nessuna risposta)",
                          file_pronto: file ? "Il file «" + (file.nome || "") + "» è pronto: è comparso sullo schermo con il tasto Scarica, ed è anche nella chat «File preparati da Jarvis». Dillo così." : null,
                          come_dirlo: "I numeri sono già scritti in parole: dilli identici. Se è un elenco (auto, clienti, lavori) di' quante sono, poi le prime tre in ordine, una frase ciascuna (modello, anno, chilometri, prezzo), e chiedi se vuole sentire le altre: sono tutte sullo schermo.",
                          azione_da_confermare: out.azione ? (out.azione.riassunto || (out.azione.passi || []).join("; ")) : null});
    if (!V.lavori && V.pc) stato("ascolta", "Ti ascolto…");       /* la risposta è sullo schermo: niente «ci pensa» rimasto acceso */
  } else if (o.name === "decidi_azione") {
    if (!V.azione) return risultato(o.call_id, {esito: "Non c'è nessuna azione in attesa."});
    if (a.si && !Jv.frasi.siLargo(V.ultimaFrase)) return risultato(o.call_id, {esito: "Non ho sentito un sì chiaro: chiedi solo «confermi?» e aspetta la risposta. Non ripetere la spiegazione."});
    risultato(o.call_id, {esito: await decidi(!!a.si)});
  } else {
    risultato(o.call_id, {esito: "Strumento sconosciuto."});
  }
}
async function decidi(si) {
  const az = V.azione; if (!az) return "Niente da decidere.";
  V.azione = null; mostraAzione(null);
  try { const r = await api(`/api/studio/azioni/${encodeURIComponent(az.id)}/${si ? "conferma" : "annulla"}`, {method: "POST", body: {}});
        if (IN_STUDIO && ST().mostraRisposta) { try { ST().mostraRisposta(r, {turno: Jv.scena.turno()}); } catch (e) {} }
        return (r && r.risposta) || (si ? "Fatto." : "Annullato."); }
  catch (e) { return "Non è andata: " + e.message; }
}
async function decidiTasto(si) {
  const esito = await decidi(si);
  bolla(esito, "nota");
  manda({type: "conversation.item.create", item: {type: "message", role: "user",
         content: [{type: "input_text", text: `(Ho premuto «${si ? "Conferma" : "Annulla"}». Esito di Jarvis: ${esito})`}]}});
  manda({type: "response.create"});
}
/* 20/12: fuori dall'app (schermo spento, altra app) la conversazione si chiude e il microfono si spegne davvero */
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden" && V.pc) ferma(); });
addEventListener("pagehide", () => { if (V.pc) ferma(); });
if (!IN_STUDIO) { carica(); return; }
/* dentro Studio: chi ha la voce dal vivo usa sempre quella (la voce di prima non torna). Il server è chi decide; chi
   l'aveva all'ultima visita trova già il tasto al suo posto e la voce classica ferma, in attesa della risposta. */
const RICORDO = "scovo.vocelive.permesso";
const ricordata = () => { try { return !!token && localStorage.getItem(RICORDO) === "1"; } catch (e) { return false; } };
const eraRicordata = ricordata();
const usa = () => !!(V.stato && V.stato.permesso && V.stato.chiave);
const tastoVoce = on => { const t = $("st-voce-live"); if (t) t.hidden = !on; try { on ? localStorage.setItem(RICORDO, "1") : localStorage.removeItem(RICORDO); } catch (e) {} };
if (ricordata() && $("st-voce-live")) $("st-voce-live").hidden = false;
let primaLettura = true;
const leggiStato = () => api("/api/studio/voce-live/stato").then(v => { V.stato = v;
  tastoVoce(!!(v && v.permesso));
  if (usa()) { window.Voce.spegni(); stato("", "Tocca il cerchio e parla"); }          /* via l'ascolto della voce classica */
  else if (primaLettura && eraRicordata) window.Voce.classica("presenza");            /* non ce l'ha più: riparte la classica */
  primaLettura = false;
}).catch(() => {});
leggiStato();
addEventListener("pageshow", e => { if (e.persisted) leggiStato(); });            /* tornando dalla pagina delle voci */
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && !V.pc) leggiStato(); });
/* a giro finito lo schermo torna a quello che la conversazione sta facendo davvero */
const riposa = () => { if (V.pc) stato(V.lavori ? "pensa" : "ascolta", V.lavori ? "Jarvis ci pensa…" : "Ti ascolto…"); };
window.Voce.registra("live", {usa, attiva: () => !!V.pc, parti, ferma, ricordata, riposa});
window.VoceLive = {parti, ferma, usa, attiva: () => !!V.pc};
})();
