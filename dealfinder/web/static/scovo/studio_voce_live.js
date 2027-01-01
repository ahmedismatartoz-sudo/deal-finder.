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
const V = {stato: null, pc: null, dc: null, mic: null, audio: null, ultimaFrase: "", azione: null, lavori: 0, giro: 0, avvio: 0, tocco: 0,
  sentito: -1, parlando: false, audioPartito: false, haChiesto: false, riprovata: false, turno: null, prima: null, inCorso: null, coda: [], risposte: [], fila: Promise.resolve(), segnalati: new Set(),
  conv: 0, daDire: [], altro: null, detta: null, tagliata: null, ultima: null, detto: "", dettoPrima: "", suona: false, fineAudio: 0, finisco: false, ripiegando: null};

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
  else if (b.id === "vl-tasto") tocca();
});
document.addEventListener("change", e => {
  if (e.target.id === "vl-attiva") { if (!e.target.checked && V.pc) ferma(); salva({attiva: e.target.checked}); }
  if (e.target.id === "vl-velocita") salva({velocita: Number(e.target.value)});
});
document.addEventListener("input", e => { if (e.target.id === "vl-velocita") $("vl-velocita-n").textContent = "×" + Number(e.target.value).toFixed(2); });

/* ---------- conversazione ----------
   22/12 (titolare: «non prende ordini», «resta muto»): prima decideva il modello della voce se passare la frase al cervello, e un suo
   rifiuto (quota, limite) spariva in silenzio. Adesso OpenAI ascolta, trascrive e parla (turni con create_response:false): appena
   arriva la trascrizione è la PAGINA che manda la frase vera a /api/studio/chiedi. Il modello risponde da solo soltanto a saluti e
   chiacchiere, ai «sì» poco chiari con un'azione in attesa, e se la trascrizione non arriva. Ogni guasto si dice sullo schermo e va
   nei log; se la voce dal vivo non parla, la risposta si vede scritta e la dice la voce classica. */
const ATTESA_FRASE = 2500, ATTESA_MUTO = 12000, ATTESA_CANALE = 8000, ATTESA_RETE = 6000, ATTESA_RISPOSTA = 8000;
const pausa = ms => new Promise(r => setTimeout(r, ms));
/* l'errore vero va nei log del server (VOCELIVE errore), così si capisce cosa non va; lo stesso errore una volta sola per collegamento */
function segnala(testo) { testo = String(testo || "").slice(0, 500); if (V.segnalati.has(testo)) return; V.segnalati.add(testo);
  api("/api/studio/voce-live/errore", {body: {testo}}).catch(() => {}); }
/* una riga nei log per ogni passo (aperta, turno, chiusa) con lo stato di tutto: MAI il testo detto */
function registra(fase, extra) {
  api("/api/studio/voce-live/turno", {body: {fase, conn: (V.pc && V.pc.connectionState) || "", canale: (V.dc && V.dc.readyState) || "", parlato: V.sentito === V.giro, audio: V.audioPartito, ...extra}}).catch(() => {}); }
function chiudiTurno(T, strumento, esito) { if (!T || T.chiuso) return; T.chiuso = true; registra("turno", {trascritto: !!T.frase, strumento, stato: esito, ms: Date.now() - (T.fine || T.inizio)}); }
/* il palco (le scene) non deve mai fermare la voce, nemmeno se lancia un errore */
const palco = () => IN_STUDIO && window.StudioPalco && window.StudioPalco.anticipa ? window.StudioPalco : null;
function sicuro(cosa, fn) { const ko = e => { segnala("eccezione " + cosa + ": " + (e && e.message)); };
  try { const r = fn(); if (r && typeof r.catch === "function") r.catch(ko); return r; } catch (e) { ko(e); } }
function manda(ev) { if (!V.dc || V.dc.readyState !== "open") return false; V.dc.send(JSON.stringify(ev)); return true; }

/* --- collegarsi e chiudere --- */
const inUso = () => !!(V.pc || V.avvio);
/* il tocco: un doppio tocco vale uno; mentre si collega non apre una seconda conversazione */
function tocca() {
  const ora = Date.now(); if (ora - V.tocco < 700) return; V.tocco = ora;
  if (V.avvio && ora - V.avvio < 4000) return avviso("Mi sto collegando, un attimo…");
  if (inUso()) return appesa() && !V.finisco ? finisci() : ferma();
  V.riprovata = false; return parti();
}
/* 23/12: ha appena parlato (o sta parlando) e tocca per chiudere, o blocca il telefono: il microfono si spegne subito, ma la frase già detta si
   aspetta un attimo e parte lo stesso. Prima spariva senza dirlo */
const appesa = () => { const T = V.turno; return !!(T && !T.frase && !T.libera && !T.chiuso && V.dc && V.dc.readyState === "open" && (V.parlando || Date.now() - T.fine < ATTESA_FRASE)); };
function finisci() {
  V.finisco = true; clearTimeout(V.tFrase); clearTimeout(V.tMuto); stato("pensa", "Ho sentito, un attimo…");
  if (V.mic) V.mic.getTracks().forEach(t => { t.onended = t.onmute = null; t.stop(); });
  if (V.parlando) manda({type: "input_audio_buffer.commit"});
  V.tFinisco = setTimeout(() => { ferma(); avviso("Non ho fatto in tempo a capire l'ultima frase: ripetila."); }, 3000);
}
const chiudi = () => { if (V.finisco) return; if (appesa() && !(Stu() && Stu().fuori)) finisci(); else ferma(); };
/* iPhone: l'audio si crea e si sblocca DENTRO il tocco (un istante di silenzio), prima di ogni attesa; poi si riusa sempre lo stesso */
function preparaAudio() {
  if (!V.audio) { const a = V.audio = document.createElement("audio"); a.autoplay = true; a.setAttribute("playsinline", ""); a.hidden = true; document.body.append(a);
    a.addEventListener("playing", () => { if (a.srcObject) V.audioPartito = true; }); }
  try { if (navigator.audioSession) navigator.audioSession.type = "play-and-record"; } catch (e) {}
  try { const b = new Uint8Array(844), d = new DataView(b.buffer), w = (o, t) => [...t].forEach((c, i) => { b[o + i] = c.charCodeAt(0); });      /* 50 ms di silenzio (wav) */
    w(0, "RIFF"); d.setUint32(4, 836, true); w(8, "WAVEfmt "); d.setUint32(16, 16, true); d.setUint16(20, 1, true); d.setUint16(22, 1, true); d.setUint32(24, 8000, true); d.setUint32(28, 16000, true); d.setUint16(32, 2, true); d.setUint16(34, 16, true); w(36, "data"); d.setUint32(40, 800, true);
    V.audio.srcObject = null; V.audio.src = URL.createObjectURL(new Blob([b], {type: "audio/wav"})); const x = V.audio.play(); if (x) x.catch(() => {}); } catch (e) {}
}
function suona() { let x; try { x = V.audio.play(); } catch (e) {} if (!x) return;
  x.catch(e => { if (!e || e.name !== "NotAllowedError") return; segnala("audio bloccato dal telefono"); avviso("Tocca lo schermo per sentire la voce");
    document.addEventListener("pointerdown", () => { try { V.audio.play().catch(() => {}); } catch (x) {} }, {once: true, capture: true}); }); }
async function parti() {
  if (V.stato && V.stato.jarvis2) { location.assign("/studio/jarvis"); return; }            /* 26/12: la voce la tiene il Jarvis nuovo */
  if (inUso()) return;
  if (IN_STUDIO) window.Voce.spegni();      /* un microfono solo: la voce classica lascia il suo, se no su iPhone la nostra traccia resta muta */
  const giro = ++V.giro, vivo = () => giro === V.giro;      /* ferma() cambia il giro: un avvio annullato si ferma al primo passo */
  V.avvio = Date.now(); V.segnalati.clear(); V.audioPartito = false;
  avviso(""); stato("pensa", "Mi collego…"); tasto(true); preparaAudio();
  try {
    const prima = navigator.permissions && navigator.permissions.query ? navigator.permissions.query({name: "microphone"}).then(p => p.state, () => "?") : "?";
    const mic = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true}}); if (window.micSempre) window.micSempre(prima);
    if (!vivo()) return mic.getTracks().forEach(t => t.stop());
    V.mic = mic;
    const s = await api("/api/studio/voce-live/sessione", {method: "POST", body: {turni: "pagina"}, tempo: 15000}); if (!vivo()) return;
    const pc = new RTCPeerConnection(); V.pc = pc;
    V.tCanale = setTimeout(() => { if (vivo() && V.avvio) riparti("canale non aperto", "Non riesco a collegare la voce"); }, ATTESA_CANALE);
    pc.ontrack = ev => { if (!vivo()) return; V.audio.removeAttribute("src"); V.audio.srcObject = ev.streams[0]; suona(); if (window.StudioSfera && StudioSfera.voce) StudioSfera.voce({stream: ev.streams[0]}); };      /* la bocca di Jarvis segue la voce */
    mic.getTracks().forEach(t => { pc.addTrack(t, mic); t.onended = () => { if (vivo()) riparti("microfono chiuso dal telefono", "Il microfono si è spento"); };
      /* una telefonata o Siri lo ammutoliscono senza chiuderlo: lo schermo diceva «Ti ascolto» e non sentiva più niente */
      t.onmute = () => { clearTimeout(V.tMic); V.tMic = setTimeout(() => { if (vivo() && t.muted) riparti("microfono ammutolito dal telefono", "Il microfono si è spento"); }, 5000); }; });
    const dc = V.dc = pc.createDataChannel("oai-events");
    dc.onmessage = ev => { if (vivo()) sicuro("evento", () => evento(JSON.parse(ev.data))); };
    dc.onopen = () => { if (!vivo()) return; V.avvio = 0; clearTimeout(V.tCanale); stato("ascolta", "Ti ascolto…"); registra("aperta"); V.tMuto = setTimeout(silenzio, ATTESA_MUTO);
      V.daDire.splice(0).forEach(x => risultato(null, ...x)); };
    dc.onclose = () => { if (vivo()) riparti("canale chiuso", "La connessione si è interrotta"); };      /* OpenAI chiude da sola (sessione scaduta): la connessione può restare su, ma non sente più nessuno */
    /* «disconnected» sull'iPhone è spesso un attimo (cambio di rete): si aspetta, e si chiude solo se non torna */
    pc.onconnectionstatechange = () => { if (!vivo()) return; clearTimeout(V.tRete);
      if (pc.connectionState === "failed") riparti("connessione failed", "La connessione si è interrotta");
      else if (pc.connectionState === "disconnected") V.tRete = setTimeout(() => { if (vivo()) riparti("connessione disconnected", "La connessione si è interrotta"); }, ATTESA_RETE); };
    const offerta = await pc.createOffer(); await pc.setLocalDescription(offerta); if (!vivo()) return;
    let r;
    try { r = await fetch("https://api.openai.com/v1/realtime/calls?model=" + encodeURIComponent(s.modello || "gpt-realtime"),
      {method: "POST", body: offerta.sdp, headers: {Authorization: "Bearer " + s.chiave, "Content-Type": "application/sdp"}}); }
    catch (e) { throw new Error("Non riesco a raggiungere la voce dal vivo (rete)"); }
    if (!r.ok) { let t = ""; try { t = await r.text(); } catch (e) {}
      if (vivo()) segnala("calls " + r.status + ": " + t.slice(0, 400));
      throw new Error(QUOTA.test(t) ? CREDITO : "La voce dal vivo non risponde (" + r.status + "): riprova tra poco"); }
    const sdp = await r.text(); if (!vivo()) return;
    await pc.setRemoteDescription({type: "answer", sdp});
  } catch (e) {
    if (!vivo()) return;
    segnala("avvio: " + (e && (e.name + " " + e.message))); ferma();
    avviso(e && e.name === "NotAllowedError" ? "Serve il permesso del microfono: consentilo e riprova." : (e && e.message || "Non sono riuscito a partire"));
  }
}
function ferma(ricollego) {      /* ricollego === true: la conversazione continua in un collegamento nuovo (riparti) */
  if (V.pc) registra("chiusa");
  if (ricollego !== true) { V.conv++; V.daDire = []; }
  if (V.ripiegando === V.giro) window.Voce.zitto();      /* «basta»: tace anche la voce di riserva */
  V.finisco = false; V.altro = V.detta = V.tagliata = V.ultima = null; V.suona = false; V.detto = V.dettoPrima = "";
  V.giro++; V.avvio = 0; for (const k of ["tFrase", "tMuto", "tRete", "tCanale", "tBloccata", "tRisposta", "tMic", "tFinisco", "tFuori"]) clearTimeout(V[k]);
  try { if (V.dc) V.dc.close(); } catch (e) {}
  try { if (V.pc) V.pc.close(); } catch (e) {}
  if (V.mic) V.mic.getTracks().forEach(t => { t.onended = t.onmute = null; t.stop(); });
  if (V.audio) { try { V.audio.pause(); } catch (e) {} V.audio.srcObject = null; if (window.StudioSfera && StudioSfera.voce) StudioSfera.voce(null); }
  try { if (navigator.audioSession) navigator.audioSession.type = "auto"; } catch (e) {}
  V.pc = V.dc = V.mic = V.turno = V.prima = V.inCorso = null; V.parlando = false; V.coda = []; V.risposte = [];
  tasto(false);
  stato("", IN_STUDIO ? "Tocca il cerchio e parla" : "Tocca e parla");
}
/* com'è messo il collegamento, per i log */
async function diagnosi() {
  const t = V.mic && V.mic.getTracks()[0], d = {conn: V.pc && V.pc.connectionState, ice: V.pc && V.pc.iceConnectionState, canale: V.dc && V.dc.readyState, mic: t && t.readyState, muto: !!(t && t.muted), inviati: null};
  try { (await V.pc.getStats()).forEach(x => { if (x.type === "outbound-rtp") d.inviati = x.bytesSent; if (x.type === "media-source" && x.audioLevel != null) d.livello = Number(x.audioLevel).toFixed(3); }); } catch (e) {}
  return d;
}
/* qualcosa si è rotto: si riprova UNA volta da soli, poi si dice di toccare di nuovo */
async function riparti(motivo, frase) {
  if (V.finisco) return ferma();
  const giro = V.giro, d = await diagnosi(); if (giro !== V.giro) return;
  segnala(motivo + " " + JSON.stringify(d));
  if (V.riprovata || document.visibilityState === "hidden") { ferma(); return avviso(frase + ": tocca di nuovo, oppure scrivimi."); }
  V.daDire.push(...[V.inCorso, ...V.risposte].filter(r => r && r.tipo === "esito" && r.testo).map(r => [{risposta: perLaVoce(r.testo)}, r.testo, r.azione]));      /* risposte pronte e non ancora dette */
  ferma(true); V.riprovata = true; avviso(frase + ": mi ricollego…"); await parti(); if (inUso()) avviso(frase + ": mi sono ricollegato, ripeti pure.");
}
/* collegati, ma non si sente nessuno: o il titolare non ha ancora parlato, o il microfono è muto */
async function silenzio() {
  const giro = V.giro, d = await diagnosi(); if (giro !== V.giro || V.sentito === giro) return;
  if (d.muto || d.inviati === 0) return riparti("microfono muto", "Il microfono non mandava niente");
  segnala("nessuna voce sentita " + JSON.stringify(d)); avviso("Non ti sento: parla vicino al telefono, o tocca il cerchio e riprova.");
}

/* --- quello che arriva da OpenAI --- */
const nuovoTurno = item => ({item, inizio: Date.now(), fine: 0, frase: "", mandata: false, libera: false, risposto: false, chiuso: false});
function evento(m) {
  switch (m.type) {
    case "input_audio_buffer.speech_started":
      clearTimeout(V.tFrase); clearTimeout(V.tMuto); V.sentito = V.giro; V.parlando = true; V.prima = V.turno; V.turno = nuovoTurno(m.item_id);
      { const a = attesa(); V.turno.az = a && ![...V.risposte, V.suona ? null : V.inCorso].some(r => r && r.azione === String(a.id)) ? String(a.id) : null; V.turno.sopra = V.suona || Date.now() - V.fineAudio < 1500; }
      stato("ascolta", "Ti ascolto…"); break;
    case "input_audio_buffer.speech_stopped": case "input_audio_buffer.committed": finitoDiParlare(m.item_id); break;
    case "conversation.item.input_audio_transcription.completed": trascritta(m.item_id, m.transcript); break;
    case "conversation.item.input_audio_transcription.failed": {
      const e = m.error || {}, T = turnoDi(m.item_id); clearTimeout(V.tMuto); guasto("trascrizione", e);
      if (T === V.turno) { clearTimeout(V.tFrase); V.parlando = false; } if (!T.frase && !T.libera) libera(T); break; }
    case "output_audio_buffer.started": { V.suona = true; V.detta = V.ultima; stato("parla", "Jarvis parla… puoi interromperlo"); const giro = V.giro;
      setTimeout(() => { if (giro === V.giro && V.audio.paused) { segnala("la voce arriva ma l'audio del telefono è fermo"); suona(); } }, 600); break; }
    case "output_audio_buffer.stopped": case "output_audio_buffer.cleared": if (V.suona) { V.suona = false; V.fineAudio = Date.now(); }
      if (m.type === "output_audio_buffer.cleared" && V.detta) V.tagliata = V.detta; V.detta = null;
      if (!V.lavori && !V.parlando) stato("ascolta", "Ti ascolto…"); break;
    case "response.output_audio_transcript.done": case "response.audio_transcript.done": V.detto = String(m.transcript || ""); bolla(m.transcript, "lui"); break;
    case "response.output_audio_transcript.delta": case "response.audio_transcript.delta": V.detto += m.delta || ""; break;
    case "response.created": clearTimeout(V.tMuto); clearTimeout(V.tRisposta); if (!V.inCorso) V.inCorso = {tipo: "altro"}; V.ultima = V.inCorso; V.dettoPrima = V.detto; V.detto = ""; break;
    case "response.done": finita(m.response || {}); break;
    case "error": erroreEvento(m.error || {}); break;
  }
}
const turnoDi = item => [V.turno, V.prima].find(t => t && (!item || !t.item || t.item === item)) || nuovoTurno(item);
function finitoDiParlare(item) {
  const T = turnoDi(item); if (T !== V.turno || T.fine || V.finisco) return;
  T.fine = Date.now(); V.parlando = false; stato("pensa", "Ho sentito, un attimo…");
  clearTimeout(V.tFrase); clearTimeout(V.tMuto);
  V.tFrase = setTimeout(() => { const prima = V.coda.splice(0).join(" "); if (prima) smista(Object.assign(nuovoTurno(), {frase: prima})); libera(T); }, ATTESA_FRASE);
  V.tMuto = setTimeout(() => riparti("nessuna trascrizione e nessuna risposta", "Non mi è arrivata la tua frase"), ATTESA_MUTO);
}
/* con il silenzio la trascrizione a volte ripete il suggerimento che le abbiamo dato: non è una frase del titolare */
const ECO = /^conversazione in italiano in un autosalone/i;
/* 23/12: col silenzio, la radio o il rumore la trascrizione inventa queste frasi (come _FANTASMA_RE sul server): non sono ordini */
const RUMORE = /^\s*(?:grazie\s+(?:a\s+tutti\s+)?per\s+l'attenzione|sottotitoli\s+(?:creati|a\s+cura|e\s+revisione)(?![a-zàèéìòù]).*|.*amara\.org.*|grazie\s+(?:a\s+tutti\s+)?per\s+(?:la\s+visione|aver\s+guardato)(?:\s+il\s+video)?.*|buona\s+visione|iscriviti\s+al\s+canale.*|[\s.…,!?-]+)\s*[.!…]*\s*$/i;
/* anche un pezzo del suggerimento (uguale a quello di studio_voce_live.py): «preventivo, tagliando, permuta» diventava un ordine */
const semplici = t => String(t || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, " ").trim();
const SUGGERITO = " conversazione in italiano in un autosalone auto usate preventivo tagliando permuta appuntamento golf audi panda jarvis ";
const suggerito = t => { const s = semplici(t); return s.split(" ").length >= 3 && SUGGERITO.includes(" " + s + " "); };
/* la sua voce che torna dal microfono: una frase lunga, cominciata mentre parlava, quasi tutta uguale a quello che stava dicendo */
function eco(T, t) {
  const p = semplici(t).split(" "); if (!T.sopra || p.length < 6) return false;
  const suo = " " + semplici(V.dettoPrima + " " + V.detto) + " ", tre = p.slice(2).map((x, i) => ` ${p[i]} ${p[i + 1]} ${x} `); return tre.filter(x => suo.includes(x)).length / tre.length >= .8;
}
/* un rumore gli ha tagliato la risposta: la finisce (al massimo tre volte), se no restava muto a metà */
function riprendi() {
  const r = V.tagliata; V.tagliata = null; if (!r || !["esito", "ripresa"].includes(r.tipo) || (r.tagli || 0) >= 3) return false;
  chiediRisposta({tipo: "ripresa", tagli: (r.tagli || 0) + 1, azione: r.azione, corpo: {tool_choice: "none", instructions: "Parla in italiano. Un rumore ti ha interrotto mentre dicevi al titolare l'ultima risposta di Jarvis: finisci di dirla da dove eri arrivato, senza scusarti e senza ricominciare da capo. Numeri, prezzi e nomi identici."}});
  return true;
}
function trascritta(item, testo) {
  const T = turnoDi(item), t = String(testo || "").trim(), frase = ECO.test(t) || RUMORE.test(t) || suggerito(t) || eco(T, t) ? "" : t; clearTimeout(V.tMuto); if (T.frase) return;
  if (frase) V.tagliata = null;
  if (V.finisco) { T.frase = [...V.coda.splice(0), frase].filter(Boolean).join(" "); if (T.frase) { V.ultimaFrase = T.frase; bolla(T.frase, "io"); smista(T); } ferma(); if (T.mandata && V.lavori) avviso("Ho sentito: la risposta arriva qui sullo schermo."); return; }
  if (frase) V.riprovata = false;
  if (T.libera) { T.frase = frase; if (frase) V.ultimaFrase = frase; bolla(frase, "io"); if (T.risposto) recupera(T); return; }      /* in ritardo: sta già rispondendo il modello */
  if (T !== V.turno && V.parlando) { if (frase) V.coda.push(frase); return; }      /* ha ripreso a parlare: la frase si unisce a quella che sta dicendo */
  if (T === V.turno) { clearTimeout(V.tFrase); V.parlando = false; T.fine = T.fine || Date.now(); }
  T.frase = [...V.coda.splice(0), frase].filter(Boolean).join(" ");
  if (!T.frase) { chiudiTurno(T, "nessuno", "vuota"); if (!riprendi()) avviso("Non ho capito: ripeti pure."); if (!V.lavori) stato("ascolta", "Ti ascolto…"); return avanti(); }
  V.ultimaFrase = T.frase; bolla(T.frase, "io"); smista(T); avanti();
}

/* --- dove va la frase --- */
const CHIACCHIERE = new RegExp("^[\\s.,!?…]*(?:(?:ciao|salve|hey|ehi|buongiorno|buonasera|buonanotte|buona giornata|grazie(?: mille| tante)?|ok|okay|va bene|perfetto|bene|benissimo|ottimo|bravo|a posto|ho capito|capito|basta|cos[iì]|niente|nulla|come va|come stai|tutto bene|tutto|per ora|ripeti|puoi ripetere|ridimmelo|continua|vai|avanti|e poi|aha|ah|eh|mh+|jarvis|a dopo|arrivederci|ci sei|mi senti|prego|scusa|fermo|fermati|zitto|stop|un attimo|aspetta|s[iì]|certo|no|dai|pure|allora)(?![a-zàèéìòù])[\\s.,!?…]*){1,6}$", "i");
const SI_NO = /^[\s.,!]*(?:s[iì]|no|certo|ok|okay|va bene|dai|vai|perfetto|esatto)(?![a-zàèéìòù])/i;
/* un'azione parte solo con un sì fatto di sole parole da sì («ok mostrami le auto» non è un sì) */
const SI_CHIARO = Jv.frasi.siSecco("mandal[oaie]|mandagliel[oa]|inviala|invialo|invia|manda|fissal[oa]|pubblical[oa]|pubblica|fai tutto|fai|confermal[oa]");
const NO_CHIARO = /^[\s.,!]*(?:(?:no|annulla(?:l[oa])?|lascia(?:l[oa])?(?: stare| perdere)?|non ora|per ora)(?![a-zàèéìòù])[\s.,!]*(?:grazie[\s.,!]*)?(?:jarvis[\s.,!]*)?){1,4}$/i;
const Stu = () => IN_STUDIO ? ST().S : null;
const attesa = () => Stu() ? Stu().azione || null : V.azione;      /* in Studio l'azione in attesa la tiene Studio: vale anche se la tocca o la scrive */
/* 23/12: vale anche la domanda di una risposta a una frase SCRITTA (Studio.S.haChiesto, dieci minuti): «sì» detto dopo andava perso */
const haChiesto = () => Stu() ? Date.now() - (Stu().haChiesto || 0) < 600000 : V.haChiesto;
const ordine = f => !CHIACCHIERE.test(f) || (haChiesto() && SI_NO.test(f));      /* «sì» a una domanda del cervello è una risposta per lui */
/* 23/12: un sì vale per l'azione in attesa solo se risponde a QUELLA domanda. (1) ogni parola è da sì o sta nel riassunto: «sì ma a dodicimila», «ok
   mostrami le auto», «sì, mandalo a Luca» non sono un sì; (2) quando ha cominciato a parlare la domanda era già stata fatta; (3) dopo la domanda non
   si è parlato d'altro: «perfetto» detto allo stock appena aperto mandava il messaggio rimasto in attesa */
const DA_SI = /^(?:si+|certo|okay|ok|va|bene|vabbe|vai|fallo|falla|fai|perfetto|conferm\w*|procedi|esatto|dai|pure|grazie|jarvis|allora|subito|adesso|ora|cosi|tutto|mille|tante|d|accordo|sicuro|assolutamente|certamente|giusto|avanti|andiamo|parti|ottimo|benissimo|per|favore|mand[ai]\w*|invi[ai]\w*|fissal[oa]|pubblical[oa]|pubblica|a|al|lo|la|gli|le|il|lui|lei|messaggio)$/;
const riassunto = az => String(az.riassunto || (az.passi || []).join("; "));
const siAzione = (f, az) => { const sue = semplici(riassunto(az)).split(" "); return Jv.frasi.siLargo(f) && semplici(f).split(" ").every(p => DA_SI.test(p) || sue.includes(p)); };
const ESPLICITO = /\b(?:manda|invia|fissa|pubblica|conferm|procedi|fallo|falla|fai|annulla|lascia)/i;
const risponde = (T, az) => T.az === String(az.id) && (V.altro !== String(az.id) || ESPLICITO.test(T.frase));
/* un sì (o un no) che non risponde alla domanda dell'azione in attesa; anche i sì che riconosce solo il server («giusto», «ok grazie mille») */
function nonPerLei(T) {
  const f = T.frase, az = attesa(); if (!az || risponde(T, az)) return false;
  return SI_CHIARO.test(f) || NO_CHIARO.test(f) || siAzione(f, az) || (ordine(f) && semplici(f).split(" ").every(p => DA_SI.test(p)));
}
function richiedi(T, az) {
  T.mandata = true; V.altro = null; chiudiTurno(T, "nessuno", "si_non_chiaro"); const testo = "Aspetta: confermi questo? " + riassunto(az).slice(0, 300);
  avviso(testo); risultato(null, {risposta: perLaVoce(testo)}, testo, az.id); if (!V.lavori && !V.parlando) stato("ascolta", "Ti ascolto…");
}
function smista(T) {
  const f = T.frase, az = attesa();
  if (nonPerLei(T)) return richiedi(T, az);
  if (az && SI_CHIARO.test(f)) return decidiVoce(T, true);
  if (az && NO_CHIARO.test(f)) return decidiVoce(T, false);
  if (az && Jv.frasi.siLargo(f)) return siAzione(f, az) ? libera(T) : alCervello(T);
  return ordine(f) ? alCervello(T) : libera(T);
}
/* risponde il modello, con i suoi strumenti */
function libera(T) { T.libera = true; chiediRisposta({tipo: "libera", T}); }
/* il modello ha risposto senza passare l'ordine: lo si manda adesso (mai un «fatto» finto) */
function recupera(T) { if (T.mandata) return; if (T.frase && nonPerLei(T)) return richiedi(T, attesa()); if (T.frase && ordine(T.frase)) alCervello(T); else chiudiTurno(T, "nessuno", T.esito || "completed"); }

/* --- le risposte: una per volta (OpenAI ne rifiuta due insieme) e mai sopra il titolare che parla --- */
let numero = 0;
function chiediRisposta(r) {
  if (r.tipo === "riempi" && (V.inCorso || V.parlando || V.risposte.length)) return;
  const gia = r.tipo === "esito" && V.risposte.find(x => x.tipo === "esito"); if (gia) { gia.testo += " " + r.testo; gia.azione = r.azione || gia.azione; return; }      /* due risposte pronte: le dice insieme */
  V.risposte.push(r); avanti();
}
function avanti() {
  if (!V.risposte.length || V.parlando || V.ripiegando === V.giro) return;
  if (V.inCorso) { const c = V.inCorso; clearTimeout(V.tBloccata); V.tBloccata = setTimeout(() => { if (V.inCorso === c) { manda({type: "response.cancel"}); V.inCorso = null; avanti(); } }, 15000); return; }
  const r = V.risposte.shift(); r.id = "skovo_" + (++numero); V.inCorso = r;
  if (!manda({type: "response.create", event_id: r.id, ...(r.corpo ? {response: r.corpo} : {})})) { V.inCorso = null; return nonDetta(r, "canale_chiuso"); }
  clearTimeout(V.tRisposta); V.tRisposta = setTimeout(() => { if (V.inCorso !== r) return; V.inCorso = null; manda({type: "response.cancel"}); segnala("nessuna risposta dalla voce (" + r.tipo + ")"); nonDetta(r, "nessuna_risposta"); avanti(); }, ATTESA_RISPOSTA);
}
/* la voce dal vivo non ha parlato: l'ordine va al cervello lo stesso, e una risposta già pronta la dice la voce classica */
function nonDetta(r, esito) {
  if (r.T) { r.T.risposto = true; r.T.esito = esito; return recupera(r.T); }
  if (r.tipo === "esito" && r.testo) ripiego(r.testo);
}
async function ripiego(testo) {
  if (!IN_STUDIO || !window.Voce.ripiego) return;
  const giro = V.giro, tracce = V.mic ? V.mic.getTracks() : []; registra("ripiego");
  V.ripiegando = giro; tracce.forEach(t => { t.enabled = false; });      /* il microfono tace mentre parla, se no Jarvis sente se stesso */
  try { await window.Voce.ripiego(testo); } catch (e) { segnala("ripiego: " + (e && e.message)); }
  tracce.forEach(t => { t.enabled = true; }); if (giro !== V.giro) return; V.ripiegando = null;
  if (!V.lavori) stato("ascolta", "Ti ascolto…"); avanti();
}
function finita(risp) {
  const r = V.inCorso || {}, T = r.T, st = risp.status || "completed", det = risp.status_details || {}, chiamate = (risp.output || []).filter(o => o.type === "function_call");
  V.inCorso = null; clearTimeout(V.tMuto); clearTimeout(V.tRisposta); if (st === "cancelled" && ["esito", "ripresa"].includes(r.tipo)) V.tagliata = r;
  if (st === "failed" || st === "incomplete") guasto("risposta " + st, det.error || {code: det.reason});
  if (T && chiamate.length && st !== "cancelled") { T.risposto = true; T.esito = st; chiamate.forEach(o => { strumento(o, T).catch(e => segnala("strumento: " + (e && e.message))); }); }
  else if (T) { T.risposto = true; T.esito = st; if (st !== "cancelled" || T.frase) recupera(T); }
  else if (st === "failed") nonDetta(r, st);
  if (!V.lavori && !V.parlando && Jv.voce === "pensa") stato("ascolta", "Ti ascolto…");
  avanti();
}
const QUOTA = /quota|billing|credit/i, CREDITO = "OpenAI rifiuta la voce: il credito o il limite di spesa è finito. Gli ordini scritti funzionano.";
function guasto(cosa, e) {
  const c = [e.code, e.type, e.message].filter(Boolean).join(" ");
  segnala(cosa + ": " + (c || "senza motivo"));
  avviso(QUOTA.test(c) ? CREDITO : /rate.?limit/i.test(c) ? "OpenAI ha messo in pausa la voce per troppe richieste: aspetta un minuto, oppure scrivimi." : "La voce ha avuto un problema: se non mi senti, leggi qui o scrivimi.");
}
function erroreEvento(e) {
  const r = V.inCorso;
  if (e.code === "conversation_already_has_active_response") { if (r && r.tipo !== "altro") { clearTimeout(V.tRisposta); V.inCorso = {tipo: "altro"}; if (r.tipo !== "riempi") V.risposte.unshift(r); avanti(); } return; }
  if (e.code === "response_cancel_not_active") return;
  bolla("Errore della voce: " + (e.message || ""), "nota");
  if (r && e.event_id && e.event_id === r.id) { clearTimeout(V.tRisposta); V.inCorso = null; guasto("rifiutata", e); nonDetta(r, "failed"); return avanti(); }
  if (QUOTA.test(e.code + " " + e.type)) return guasto("evento", e);
  segnala("evento: " + (e.message || e.code));
}

/* --- il lavoro: sempre al cervello di sempre (/api/studio/chiedi), un ordine dopo l'altro --- */
async function strumento(o, T) {
  let a = {}; try { a = JSON.parse(o.arguments || "{}"); } catch (e) {}
  if (o.name === "chiedi_a_jarvis") {
    if (T.mandata) return risultato(o.call_id, {esito: "Già passata a Jarvis: la risposta arriva tra poco."});
    T.mandata = true; for (let i = 0; i < 10 && !T.frase; i++) await pausa(120);      /* meglio la frase vera di quella riscritta dal modello */
    if (!T.frase && !String(a.richiesta || "").trim()) { chiudiTurno(T, "chiedi_a_jarvis", "vuota"); return risultato(o.call_id, {esito: "Non ho sentito la richiesta: chiedi di ripetere."}); }
    return alCervello(T, String(a.richiesta || ""), o.call_id);
  }
  if (o.name === "decidi_azione") {
    if (!attesa()) { chiudiTurno(T, "decidi_azione", "niente_in_attesa"); return risultato(o.call_id, {esito: "Non c'è nessuna azione in attesa."}); }
    if (a.si && !(siAzione(T.frase, attesa()) && risponde(T, attesa()))) { V.altro = null; chiudiTurno(T, "decidi_azione", "si_non_chiaro"); return risultato(o.call_id, {esito: "Non ho sentito un sì chiaro: chiedi solo «confermi?» e aspetta la risposta. Non ripetere la spiegazione."}); }
    T.mandata = true; const esito = await decidi(!!a.si); chiudiTurno(T, "decidi_azione", "completed"); return risultato(o.call_id, {esito}, esito);
  }
  risultato(o.call_id, {esito: "Strumento sconosciuto."});
}
/* quello che la voce deve dire: come risultato dello strumento se l'ha chiamato il modello, se no come messaggio di sistema */
function risultato(callId, dati, testo, azione) {
  manda({type: "conversation.item.create", item: callId ? {type: "function_call_output", call_id: callId, output: JSON.stringify(dati)}
    : {type: "message", role: "system", content: [{type: "input_text", text: "RISPOSTA DI JARVIS da dire adesso al titolare: " + JSON.stringify(dati)}]}});
  chiediRisposta({tipo: "esito", testo: testo || "", azione: azione == null ? null : String(azione), corpo: {tool_choice: "none"}});
}
/* la risposta di un lavoro alla voce: anche se nel frattempo il collegamento è caduto e si è rifatto da solo. Conversazione chiusa: resta sullo schermo */
function consegna(da, callId, dati, testo, azione) {
  if (da.conv !== V.conv) { if (V.pc && !V.avvio && !V.lavori && !V.parlando && !V.suona) stato("ascolta", "Ti ascolto…"); return; }
  if (V.avvio || !V.dc) V.daDire.push([dati, testo, azione]); else risultato(da.giro === V.giro ? callId : null, dati, testo, azione);
  if (V.dc && !V.avvio && !V.lavori && !V.parlando) stato("ascolta", "Ti ascolto…");       /* la risposta è sullo schermo: niente «ci pensa» rimasto acceso */
}
/* quello che ha detto resta scritto nella conversazione, come quando scrive: prima c'erano solo le risposte */
const inConversazione = t => { if (IN_STUDIO && ST().bolla) sicuro("bolla", () => { ST().bolla(t, "io"); }); };
function alCervello(T, detta, callId) {
  const domanda = String(T.frase || detta || V.ultimaFrase || "").slice(0, 2000), giro = V.giro, conv = V.conv, az = attesa(); T.mandata = true;
  if (az) V.altro = String(az.id);      /* si parla d'altro: da qui un «ok» non vale più per quell'azione */
  inConversazione(domanda);
  V.lavori++; stato("pensa", "Jarvis ci pensa…", {da: "voce", perche: "domanda a voce"});
  if (palco()) sicuro("palco", () => palco().anticipa(domanda));      /* si muove appena ha capito, senza aspettare la risposta */
  const lavoro = Promise.race([V.fila, pausa(25000)]).then(() => chiama(T, domanda, callId, giro, conv));
  V.fila = lavoro.catch(e => segnala("ordine: " + (e && e.message))); return V.fila;
}
async function chiama(T, domanda, callId, giro, conv) {
  const turno = IN_STUDIO ? Jv.scena.turno() : undefined;      /* la scheda animata di prima si chiude (solo con ?jarvis=1) */
  const tRiempi = setTimeout(() => { if (giro === V.giro) chiediRisposta({tipo: "riempi", corpo: {tool_choice: "none", instructions: "Parla in italiano. Di' SOLO due o tre parole naturali per dire che stai controllando, come «un attimo che controllo». Nient'altro: la risposta arriva dopo."}}); }, 1500);
  let out, esito = "completed";
  try { out = (await api("/api/studio/chiedi", {body: {testo: domanda}})) || {}; }
  catch (e) { esito = "errore_server"; out = {risposta: "Non riesco a raggiungere Jarvis: " + e.message}; }
  finally { V.lavori--; clearTimeout(tRiempi); }
  V.haChiesto = /\?\s*$/.test(String(out.risposta || "")); if (/il tuo s[iì]/i.test(out.risposta)) V.altro = null;      /* l'ha ricordato lui: «aspetta ancora il tuo sì» */
  chiudiTurno(T, "chiedi_a_jarvis", esito);
  if (out.azione) { V.azione = out.azione; mostraAzione(out.azione); }
  const file = out.schermo && out.schermo.file;
  /* in Studio la risposta, il «Confermi?» e la scheda del file li disegna Studio, come per le domande scritte */
  if (IN_STUDIO && ST().mostraRisposta) { try { ST().mostraRisposta(out, {turno, domanda}); } catch (e) { segnala("eccezione risposta: " + e.message); if (out.azione && Stu()) Stu().azione = out.azione; Jv.scena.chiudi(); avviso(out.risposta); } }
  else if (file) bolla("📄 " + (file.nome || "File pronto") + ": lo trovi in Studio, nella chat «File preparati da Jarvis».", "nota");
  if (!String(out.risposta || "").trim() && !out.azione && !file) {      /* 23/12: niente da dire = zitto */
    if (callId && giro === V.giro) manda({type: "conversation.item.create", item: {type: "function_call_output", call_id: callId, output: "{}"}});
    if (V.dc && !V.avvio && !V.lavori && !V.parlando) stato("ascolta", "Ti ascolto…"); return;
  }
  consegna({giro, conv}, callId, {risposta: perLaVoce(out.risposta) || "(nessuna risposta)",
                     file_pronto: file ? "Il file «" + (file.nome || "") + "» è pronto: è comparso sullo schermo con il tasto Scarica, ed è anche nella chat «File preparati da Jarvis». Dillo così." : null,
                     come_dirlo: "I numeri sono già scritti in parole: dilli identici. Se è un elenco (auto, clienti, lavori) di' quante sono, poi le prime tre in ordine, una frase ciascuna (modello, anno, chilometri, prezzo), e chiedi se vuole sentire le altre: sono tutte sullo schermo.",
                     azione_da_confermare: out.azione ? (out.azione.riassunto || (out.azione.passi || []).join("; ")) : null}, out.risposta, out.azione && out.azione.id);
}
async function decidiVoce(T, si) {
  T.mandata = true; const giro = V.giro, conv = V.conv; V.lavori++; inConversazione(T.frase); stato("pensa", si ? "Lo faccio…" : "Annullo…");
  let esito; try { esito = await decidi(si); } finally { V.lavori--; }
  chiudiTurno(T, "decidi_azione", "completed"); consegna({giro, conv}, null, {esito}, esito);
}
async function decidi(si) {
  const az = attesa(); if (!az) return "Niente da decidere.";
  V.azione = null; if (Stu()) Stu().azione = null; mostraAzione(null); V.haChiesto = false; if (Stu()) Stu().haChiesto = 0;
  try { const r = await api(`/api/studio/azioni/${encodeURIComponent(az.id)}/${si ? "conferma" : "annulla"}`, {method: "POST", body: {}});
        if (IN_STUDIO) document.querySelectorAll(`[data-azione="${CSS.escape(String(az.id))}"]`).forEach(x => x.remove());
        if (IN_STUDIO && ST().mostraRisposta) sicuro("risposta", () => { ST().mostraRisposta(r, {turno: Jv.scena.turno()}); });
        return (r && r.risposta) || (si ? "Fatto." : "Annullato."); }
  catch (e) {      /* la rete è caduta sul sì: l'azione resta in attesa (se era già partita il server non la rifà). Prima spariva e il secondo sì andava a vuoto */
    if (e.status === 401) return "Non è andata: " + e.message;
    if (Stu()) { if (!Stu().azione) Stu().azione = az; } else if (!V.azione) { V.azione = az; mostraAzione(az); }
    return "Non so se è andata: " + e.message + ". Dimmi ancora sì e riprovo."; }
}
async function decidiTasto(si) {
  const esito = await decidi(si);
  bolla(esito, "nota"); risultato(null, {esito: `Il titolare ha premuto «${si ? "Conferma" : "Annulla"}». ${esito}`}, esito);
}
/* 20/12: fuori dall'app (schermo spento, altra app) la conversazione si chiude e il microfono si spegne davvero */
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden" && inUso() && !(IN_STUDIO && window.Voce.fisso)) chiudi(); });
addEventListener("pagehide", () => { if (inUso()) ferma(); });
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
const leggiStato = () => api("/api/studio/voce-live/stato").then(v => { V.stato = v; if (window.StudioJarvis2) window.StudioJarvis2.aggiorna(v);
  tastoVoce(!!(v && v.permesso));
  if (window.Voce.live) { if (!inUso()) { window.Voce.spegni(); stato("", "Tocca il cerchio e parla"); } }          /* via l'ascolto della voce classica, senza chiudere una conversazione appena aperta */
  else if (primaLettura && eraRicordata) window.Voce.classica("presenza");            /* non ce l'ha più: riparte la classica */
  primaLettura = false;
}).catch(() => {});
leggiStato();
addEventListener("pageshow", e => { if (e.persisted) leggiStato(); });            /* tornando dalla pagina delle voci */
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && !inUso()) leggiStato(); });
/* a giro finito lo schermo torna a quello che la conversazione sta facendo davvero */
const riposa = () => { if (V.pc) stato(V.lavori ? "pensa" : "ascolta", V.lavori ? "Jarvis ci pensa…" : "Ti ascolto…"); };
/* 01/01: finestra nascosta sul PC: microfono muto, collegamento aperto; dopo cinque minuti si chiude davvero */
const nascosta = via => { clearTimeout(V.tFuori); if (V.mic) V.mic.getTracks().forEach(t => { t.enabled = !via; }); if (via) { clearTimeout(V.tMuto); V.tFuori = setTimeout(chiudi, 5 * 60000); } else if (!V.suona) riposa(); };
window.Voce.registra("live", {usa, pausa: nascosta, attiva: inUso, tocca, parti, ferma: chiudi, ricordata, riposa});
window.VoceLive = {parti, ferma, tocca, usa, attiva: inUso};
})();
