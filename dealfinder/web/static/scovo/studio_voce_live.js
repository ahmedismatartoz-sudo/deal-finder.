/* 20/12 voce dal vivo di Jarvis (studio_voce_live.py). Strada separata da studio.js: qui il telefono parla con OpenAI
   Realtime (WebRTC) con una chiave usa-e-getta del server; la voce fa solo «bocca e orecchie»: il lavoro lo fa
   /api/studio/chiedi (il cervello di sempre). Le azioni si confermano solo se l'ultima frase del titolare è un sì
   (o con il tasto), poi decide il server. I numeri detti dalla voce si controllano contro quelli dati da Jarvis. */
(() => {
"use strict";
const $ = id => document.getElementById(id);
const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const token = (() => { try { return JSON.parse(localStorage.getItem("scovo.token")); } catch (e) { return null; } })();
const SI_PAROLA = "(?:s[iìí]+'?|certo|ok|okay|va\\s*bene|vabb?[eèé]'?|vai|fallo|confermo|conferma|procedi|perfetto|esatto)";
/* 20/12 sera: «Sì, mandalo.» è un sì (prima valeva solo «sì» secco): inizia con un sì e non contiene un no/aspetta */
const SI = {test: t => { t = String(t || "").trim().toLowerCase();
  return new RegExp(`^(?:(?:dai|pure|grazie|jarvis|allora)[\\s.!,]+)*${SI_PAROLA}(?![a-zàèéìòù])`, "i").test(t)
    && !/\b(no|non|aspetta|ferma|annulla|lascia stare|anzi)\b/.test(t) && t.split(/\s+/).length <= 8; }};
const V = {stato: null, pc: null, dc: null, mic: null, audio: null, ultimaFrase: "", azione: null, numeri: new Set(), lavori: 0, corretto: 0};

async function api(path, opts = {}) {
  const headers = {"Content-Type": "application/json"};
  if (path === "/api/studio/chiedi") headers["X-Voce-Live"] = "1";      /* le cose da fare: sempre il cervello forte */
  if (window.StudioScene && (path === "/api/studio/chiedi" || path.startsWith("/api/studio/azioni/"))) headers["X-Studio-Scene"] = "1";
  if (token) headers.Authorization = "Bearer " + token;
  const res = await fetch(path, {method: opts.method || (opts.body ? "POST" : "GET"), headers,
                                 body: opts.body ? JSON.stringify(opts.body) : undefined});
  if (opts.blob && res.ok) return res.blob();
  let d = null; try { d = await res.json(); } catch (e) {}
  if (!res.ok) { const x = new Error((d && (d.errore || d.error)) || "Il server non risponde, riprova"); x.status = res.status; throw x; }
  return d;
}
/* 20/12 sera: la stessa voce dal vivo gira anche DENTRO Studio (il cerchio di Jarvis): lì UI = quella di Studio */
const IN_STUDIO = !$("vl-impostazioni") && !!$("st-orb");
const ST = () => window.Studio || {};
function avviso(t) { if (IN_STUDIO) { if (t && ST().toast) ST().toast(t); return; }
  const a = $("vl-avviso"); if (a) { a.textContent = t || ""; a.hidden = !t; } }
const STATI_ST = {ascolta: "ascolto", parla: "parla", pensa: "penso"};
function stato(s, t) {
  if (IN_STUDIO) { if (ST().statoVoce) ST().statoVoce(STATI_ST[s] || "", t); return; }
  if ($("vl-parla")) $("vl-parla").dataset.stato = s || ""; if (t != null && $("vl-stato")) $("vl-stato").textContent = t; }
/* 20/12 notte: in Studio la conversazione a voce segue lo stesso stato delle domande a voce di sempre (data-da="voce"):
   senza, i fumetti finivano sopra l'intestazione e coprivano le schede, che non si toccavano più */
function daVoce() { const st = $("st"); if (st) st.dataset.da = "voce"; }
function bolla(t, chi) { if (!t) return;
  if (IN_STUDIO) { return; }      /* in Studio niente fumetti delle frasi dette: sullo schermo va solo la risposta di Jarvis */      /* in Studio la risposta la mostra mostraRisposta */
  const b = document.createElement("div"); b.className = "vl-bolla " + chi; b.textContent = t;
  const c = $("vl-chat"); if (!c) return; c.prepend(b); while (c.children.length > 30) c.lastChild.remove(); }
function tasto(on) { const t = $("vl-tasto"); if (!t) return; t.setAttribute("aria-pressed", on ? "true" : "false");
  $("vl-tasto-testo").textContent = on ? "Basta così" : "Parla con Jarvis"; }
function mostraAzione(az) {
  if (IN_STUDIO) return;            /* in Studio la scheda «Confermi?» la disegna già mostraRisposta, con i suoi tasti */
  if (!$("vl-azione")) return;
  if (!az) { $("vl-azione").hidden = true; return; }
  $("vl-azione-testo").textContent = "Confermi? " + (az.riassunto || (az.passi || []).join(" · ")); $("vl-azione").hidden = false; }
/* numeri come li scrive la voce: «12.400», «12 400», «12400 €» -> "12400"; i decimali con la virgola restano */
function numeri(t) { return (String(t || "").match(/\d[\d.\s]*(?:,\d+)?/g) || []).map(n => n.replace(/[.\s]/g, "").replace(/,$/, "")).filter(n => n.length); }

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
  try { if (IN_STUDIO && window.StudioScene?.pending) window.StudioScene.close(); } catch (e) {}
  stato("", IN_STUDIO ? "Tocca il cerchio e parla" : "Tocca e parla");
}
function evento(m) {
  switch (m.type) {
    case "input_audio_buffer.speech_started": stato("ascolta", "Ti ascolto…"); break;
    case "conversation.item.input_audio_transcription.completed":
      V.ultimaFrase = String(m.transcript || "").trim(); bolla(V.ultimaFrase, "io");
      numeri(V.ultimaFrase).forEach(n => V.numeri.add(n)); break;
    case "output_audio_buffer.started": stato("parla", "Jarvis parla… puoi interromperlo"); break;
    case "output_audio_buffer.stopped": if (!V.lavori) stato("ascolta", "Ti ascolto…"); break;
    case "response.output_audio_transcript.done": case "response.audio_transcript.done":
      bolla(m.transcript, "lui"); controllaNumeri(m.transcript); break;
    case "response.done": ((m.response && m.response.output) || []).filter(o => o.type === "function_call").forEach(strumento); break;
    case "error": if (m.error && m.error.message) { bolla("Errore della voce: " + m.error.message, "nota"); segnala("evento: " + m.error.message); } break;
  }
}
/* la voce non deve inventare numeri: ogni numero detto deve venire da Jarvis o dal titolare (piccoli numeri a parte) */
function controllaNumeri(t) {
  return;   /* 20/12 sera: spento. I numeri arrivano già in parole e questo controllo faceva ripetere frasi a caso («scusa, correggo…») */
  const strani = numeri(t).filter(n => !V.numeri.has(n) && !(n.length <= 2 && Number(n) <= 31));
  if (!strani.length || V.corretto > 2) return;
  V.corretto++;
  manda({type: "response.create", response: {instructions: `Hai appena detto ${strani.join(", ")}, ma Jarvis non ha dato questo numero. ` +
    "Correggiti subito in una frase corta («scusa, correggo: …») usando solo i numeri della risposta di Jarvis."}});
}
/* 21/12: il file preparato da Jarvis a voce (preventivo PDF, Word, Excel) si vede SUBITO: una scheda fissa sopra la barra
   con «Scarica» (il file si legge con l'accesso di Studio, un link semplice non basterebbe) */
function schedaFile(f) {
  if (!f || !f.url) return;
  let box = $("vl-file"); if (box) box.remove();
  box = document.createElement("div"); box.id = "vl-file";
  box.setAttribute("style", "position:fixed;left:12px;right:12px;bottom:calc(96px + env(safe-area-inset-bottom));z-index:60;" +
    "background:#fff;color:#1b1d21;border-radius:18px;box-shadow:0 10px 30px rgba(20,30,60,.25);padding:12px 14px;" +
    "display:flex;gap:10px;align-items:center;font:600 15px/1.3 system-ui,-apple-system,sans-serif");
  const nome = document.createElement("span"); nome.style.flex = "1"; nome.style.minWidth = "0"; nome.style.overflowWrap = "anywhere";
  nome.textContent = "📄 " + (f.nome || "File pronto");
  const scarica = document.createElement("button"); scarica.type = "button"; scarica.textContent = "Scarica";
  scarica.setAttribute("style", "border:0;border-radius:12px;padding:10px 16px;min-height:44px;background:#0a6bdc;color:#fff;font:inherit;cursor:pointer");
  scarica.onclick = async () => {
    scarica.disabled = true; scarica.textContent = "Scarico…";
    try { const blob = await api(f.url, {blob: true}); const u = URL.createObjectURL(blob);
          const a = document.createElement("a"); a.href = u; a.download = f.nome || "file"; document.body.appendChild(a); a.click(); a.remove();
          setTimeout(() => URL.revokeObjectURL(u), 60000); scarica.textContent = "Scaricato ✓"; }
    catch (e) { scarica.textContent = "Riprova"; avviso(e.message); }
    finally { scarica.disabled = false; }
  };
  const chiudi = document.createElement("button"); chiudi.type = "button"; chiudi.textContent = "✕"; chiudi.setAttribute("aria-label", "Chiudi");
  chiudi.setAttribute("style", "border:0;background:#eef1f6;border-radius:50%;width:36px;height:36px;font:inherit;cursor:pointer");
  chiudi.onclick = () => box.remove();
  box.append(nome, scarica, chiudi); document.body.appendChild(box);
}
async function strumento(o) {
  let a = {}; try { a = JSON.parse(o.arguments || "{}"); } catch (e) {}
  if (o.name === "chiedi_a_jarvis") {
    V.lavori++; stato("pensa", "Jarvis ci pensa…");
    const token = IN_STUDIO ? window.StudioScene?.begin(a.richiesta || V.ultimaFrase) : undefined;
    let out;
    try { out = (await api("/api/studio/chiedi", {body: {testo: String(a.richiesta || V.ultimaFrase || "").slice(0, 2000)}})) || {}; }
    catch (e) { out = {risposta: "Non riesco a raggiungere Jarvis: " + e.message}; }
    finally { V.lavori--; }
    numeri(out.risposta).forEach(n => V.numeri.add(n));
    V.corretto = 0;
    if (out.azione) { V.azione = out.azione; mostraAzione(out.azione); }
    if (out.schermo && out.schermo.file) schedaFile(out.schermo.file);
    if (IN_STUDIO) daVoce();
    if (IN_STUDIO && ST().mostraRisposta) { try { ST().mostraRisposta(out, token); } catch (e) { try { window.StudioScene?.close(); } catch (x) {} } }
    /* 20/12 notte: una scena rimasta «in attesa» lasciava lo schermo sfocato e bloccato: dopo la risposta si chiude */
    setTimeout(() => { try { if (window.StudioScene?.pending) window.StudioScene.close(); } catch (e) {} }, 600);
    risultato(o.call_id, {risposta: perLaVoce(out.risposta) || "(nessuna risposta)",
                          file_pronto: out.schermo && out.schermo.file ? "Il file «" + (out.schermo.file.nome || "") + "» è pronto: è comparso sullo schermo in basso con il tasto Scarica, ed è anche nella chat «File preparati da Jarvis». Dillo così." : null,
                          come_dirlo: "I numeri sono già scritti in parole: dilli identici. Se è un elenco (auto, clienti, lavori) di' quante sono, poi le prime tre in ordine, una frase ciascuna (modello, anno, chilometri, prezzo), e chiedi se vuole sentire le altre: sono tutte sullo schermo.",
                          azione_da_confermare: out.azione ? (out.azione.riassunto || (out.azione.passi || []).join("; ")) : null});
  } else if (o.name === "decidi_azione") {
    if (!V.azione) return risultato(o.call_id, {esito: "Non c'è nessuna azione in attesa."});
    if (a.si && !SI.test(V.ultimaFrase)) return risultato(o.call_id, {esito: "Non ho sentito un sì chiaro: chiedi solo «confermi?» e aspetta la risposta. Non ripetere la spiegazione."});
    risultato(o.call_id, {esito: await decidi(!!a.si)});
  } else {
    risultato(o.call_id, {esito: "Strumento sconosciuto."});
  }
}
async function decidi(si) {
  const az = V.azione; if (!az) return "Niente da decidere.";
  V.azione = null; mostraAzione(null);
  try { const r = await api(`/api/studio/azioni/${encodeURIComponent(az.id)}/${si ? "conferma" : "annulla"}`, {method: "POST", body: {}});
        if (IN_STUDIO && window.StudioScene && ST().mostraRisposta) {
          try { ST().mostraRisposta(r, window.StudioScene?.begin()); } catch (e) {}
        }
        numeri(r && r.risposta).forEach(n => V.numeri.add(n));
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
/* dentro Studio: se la voce dal vivo è accesa, il cerchio di Jarvis usa lei (tocco = parti / basta così) */
/* 21/12: chi aveva già la voce dal vivo trova il tasto al suo posto da subito (prima compariva dopo la risposta del
   server e spingeva giù la barra e le schede); il server resta chi decide */
const RICORDO = "scovo.vocelive.permesso";
const tastoVoce = on => { const t = $("st-voce-live"); if (t) t.hidden = !on; try { on ? localStorage.setItem(RICORDO, "1") : localStorage.removeItem(RICORDO); } catch (e) {} };
try { if (token && localStorage.getItem(RICORDO) === "1" && $("st-voce-live")) $("st-voce-live").hidden = false; } catch (e) {}
const leggiStato = () => api("/api/studio/voce-live/stato").then(v => { V.stato = v;
  tastoVoce(!!(v && v.permesso));
  if (usa() && window.StudioSpegniMic) { try { window.StudioSpegniMic(); } catch (e) {} stato("", "Tocca il cerchio e parla"); }   /* via l'ascolto della voce vecchia */
}).catch(() => {});
leggiStato();
addEventListener("pageshow", e => { if (e.persisted) leggiStato(); });            /* tornando dalla pagina delle voci */
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && !V.pc) leggiStato(); });
/* 20/12 sera: chi ha la voce dal vivo usa sempre quella (l'interruttore «Accesa» non serve più: la voce di prima non torna) */
const usa = () => !!(V.stato && V.stato.permesso && V.stato.chiave);
const ferma1 = e => { if (!usa()) return; e.stopImmediatePropagation(); if (!/^touch/.test(e.type)) e.preventDefault(); };   /* sui touch niente preventDefault: toglierebbe il click */
/* il cerchio grande e il cerchio piccolo in basso (st-fab); il microfono della barra passa già da orb.click() */
["st-orb", "st-fab"].map($).filter(Boolean).forEach(el => {
  ["pointerdown", "pointerup", "touchstart", "touchend", "mousedown", "mouseup"].forEach(t => el.addEventListener(t, ferma1, true));
  el.addEventListener("click", e => { if (!usa()) return; e.stopImmediatePropagation(); e.preventDefault(); V.pc ? ferma() : parti(); }, true);
});
window.VoceLive = {parti, ferma, usa, attiva: () => !!V.pc};
})();
