/* Skovo Studio: assistente a voce (stile Jarvis) + officina, agenda, magazzino, stock, Germania, conti.
   Accesso con lo stesso token del sito (localStorage "scovo.token"). Voce: registrazione -> /api/studio/trascrivi,
   risposta letta con /api/studio/voce (Cartesia); se il server non ha la voce, riconoscimento e voce del telefono.
   Mani libere: ascolta sempre (rilevamento della voce col microfono), si può interrompere mentre parla. */
"use strict";

const mem = {
  get(k) { try { const v = localStorage.getItem("scovo." + k); return v == null ? null : JSON.parse(v); } catch (e) { return null; } },
  set(k, v) { try { localStorage.setItem("scovo." + k, JSON.stringify(v)); } catch (e) {} }
};
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
/* 12/12 q7: solo link http(s), mailto, wa.me o del sito (mai "javascript:" da un annuncio esterno o da un avviso) */
const sicuro = u => { const t = String(u ?? "").trim(); return /^(https?:\/\/|mailto:|\/(?!\/))/i.test(t) ? esc(t) : "#"; };
const num = n => n == null || isNaN(n) ? "–" : String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
const eur = n => n == null ? "–" : num(n) + " €";
const eur2 = n => n == null ? "–" : Number(n).toFixed(2).replace(".", ",") + " €";
const S = {token: mem.get("token"), tab: mem.get("studio.tab") || "oggi", info: null, avvisi: [], azione: null, occupato: false,
           voceServer: true, libere: false, parola: !!mem.get("studio.parola"), audio: null, dati: {}};
const TABS = [["oggi", "Oggi"], ["officina", "Officina"], ["agenda", "Agenda"], ["magazzino", "Magazzino"], ["stock", "Stock"],
              ["germania", "Germania"], ["conti", "Conti"]];
const STATI = {aperto: "Aperto", in_lavorazione: "In lavorazione", attesa_ricambi: "Attesa ricambi", pronto: "Pronto",
               consegnato: "Consegnato", fatturato: "Fatturato", annullato: "Annullato"};
const SUGG = ["Cosa ho oggi?", "Lavori aperti", "Cerca Golf diesel in Germania sotto 18.000", "Auto ferme da più di 60 giorni",
              "Com'è andato il mese?", "Ricambi sotto scorta"];

/* ---------- rete ---------- */
async function api(path, opts = {}) {
  const headers = {};
  if (!opts.raw) headers["Content-Type"] = "application/json";
  if (S.token) headers.Authorization = "Bearer " + S.token;
  let res;
  try {
    res = await fetch(path, {method: opts.method || (opts.body ? "POST" : "GET"), headers,
                             body: opts.raw ? opts.raw : (opts.body ? JSON.stringify(opts.body) : undefined)});
  } catch (e) { throw new Error(navigator.onLine ? "Il server non risponde, riprova" : "Sei senza connessione"); }
  const nuovo = res.headers.get("X-Scovo-Token");
  if (nuovo && S.token) { S.token = nuovo; mem.set("token", nuovo); }
  if (opts.blob && res.ok) return res.blob();
  let data = null;
  try { data = await res.json(); } catch (e) {}
  if (res.status === 401) { S.token = null; mostraLogin(); throw new Error("Accesso scaduto: entra di nuovo"); }
  if (!res.ok) { const e = new Error((data && (data.error || data.errore)) || "Errore " + res.status); e.status = res.status; throw e; }
  return data;
}
let toastT;
function toast(msg) { const el = $("st-toast"); el.textContent = msg; el.hidden = false; clearTimeout(toastT); toastT = setTimeout(() => el.hidden = true, 3500); }
async function scarica(path, nome) {
  try {
    const blob = await api(path, {blob: true});
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = nome;
    document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  } catch (e) { toast(e.message); }
}

function mostraLogin() {
  document.querySelector(".st-main").innerHTML = `<div class="st-card st-login"><h2>Entra in Studio</h2>
    <p>Accedi dal sito con il tuo account e poi torna qui.</p><a class="st-btn" href="/">Vai al sito</a></div>`;
}

/* ---------- chat ---------- */
function bolla(testo, chi) {
  const d = document.createElement("div");
  d.className = "st-msg " + chi; d.textContent = testo;
  $("st-chat").appendChild(d); $("st-chat").scrollTop = $("st-chat").scrollHeight;
  return d;
}
function linkHtml(links) {
  if (!links || !links.length) return "";
  return `<div class="st-links">${links.map(l => l.tipo === "scarica"
    ? `<button class="st-btn pic leggero" data-scarica="${sicuro(l.url)}">Scarica fattura</button>`
    : `<a class="st-btn pic ${l.tipo === "whatsapp" ? "wa" : "leggero"}" href="${sicuro(l.url)}" target="_blank" rel="noopener">${l.tipo === "whatsapp" ? "Manda su WhatsApp" : "Manda email"}</a>`).join("")}</div>`;
}
function mostraRisposta(out) {
  const d = bolla(out.risposta || "", "lui");
  if (out.link && out.link.length) d.insertAdjacentHTML("beforeend", linkHtml(out.link));
  // azioni chiuse (confermate a voce, annullate o scadute): via i tasti "Sì, fallo" rimasti sullo schermo
  (out.azioni_chiuse || []).forEach(id => { document.querySelectorAll(`[data-azione="${id}"]`).forEach(x => x.remove()); if (S.azione && S.azione.id === id) S.azione = null; });
  if (out.azione) { document.querySelectorAll(".st-azione").forEach(x => x.remove()); mostraAzione(out.azione); }
  if (out.germania && out.germania.length) { S.dati.germania = {auto: out.germania}; if (S.tab === "germania") rendiTab(); else toast("Auto tedesche nella sezione Germania"); }
  if (out.auto && out.auto.length) mostraAutoItalia(out.auto);
  (out.aggiorna || []).forEach(s => { delete S.dati[s]; });
  if ((out.aggiorna || []).includes(S.tab) || S.tab === "oggi") rendiTab();
}
function mostraAzione(az) {
  S.azione = az; $("st-jarvis").classList.add("aperto");
  const box = document.createElement("div");
  box.className = "st-azione"; box.dataset.azione = az.id;
  box.innerHTML = `<p>Confermi? ${esc(az.riassunto)}</p><div><button class="st-btn ok" data-conferma="${esc(az.id)}">Sì, fallo</button>
    <button class="st-btn leggero" data-annulla="${esc(az.id)}">No</button></div>`;
  $("st-chat").appendChild(box); $("st-chat").scrollTop = $("st-chat").scrollHeight;
}
async function decidi(id, si) {
  document.querySelectorAll(`[data-azione="${id}"]`).forEach(x => x.remove());
  S.azione = null;
  try {
    const out = await api(`/api/studio/azioni/${id}/${si ? "conferma" : "annulla"}`, {method: "POST"});
    mostraRisposta(out); parla(out.risposta);
  } catch (e) { toast(e.message); }
}
function mostraAutoItalia(auto) {
  const html = auto.slice(0, 6).map(a => `<div class="st-riga"><div class="t"><b>${esc(a.nome)}</b><small>${esc(a.anno || "")} · ${num(a.km)} km · ${esc(a.zona || "")}</small></div>
    <div class="n">${eur(a.prezzo)}<br><small class="st-tag verde">+${num(a.guadagno_da)} €</small></div></div>`).join("");
  const d = document.createElement("div");
  d.className = "st-msg lui"; d.innerHTML = html + `<a class="st-btn pic leggero" href="/" target="_blank" rel="noopener">Apri sul sito</a>`;
  $("st-chat").appendChild(d); $("st-chat").scrollTop = $("st-chat").scrollHeight;
}

async function chiedi(testo) {
  testo = String(testo || "").trim();
  if (!testo || S.occupato) return;
  bolla(testo, "io");
  S.occupato = true; statoVoce("penso", "Ci penso…");
  try {
    const out = await api("/api/studio/chiedi", {body: {testo}});
    mostraRisposta(out);
    await parla(out.risposta);
  } catch (e) { bolla(e.message, "lui"); statoVoce("", "Tocca e parla"); }
  finally { S.occupato = false; if (!S.audio) statoVoce("", S.libere ? "Ti ascolto…" : "Tocca e parla"); }
}

/* ---------- voce: parlare ---------- */
function statoVoce(stato, testo) { $("st").dataset.voce = stato || ""; if (testo != null) $("st-stato").textContent = testo; }
async function parla(testo) {
  if (!testo) return;
  fermaParlato();
  statoVoce("parlo", "Parlo… (tocca per interrompere)");
  if (S.voceServer) {
    try {
      const blob = await api("/api/studio/voce", {body: {testo}, blob: true});
      const url = URL.createObjectURL(blob);
      const au = new Audio(url); S.audio = au;
      await new Promise(res => { au.onended = au.onerror = res; au.play().catch(res); });
      URL.revokeObjectURL(url);
      if (S.audio === au) S.audio = null;
      statoVoce("", S.libere ? "Ti ascolto…" : "Tocca e parla");
      return;
    } catch (e) { if (e.status === 503) S.voceServer = false; }
  }
  if ("speechSynthesis" in window) {
    await new Promise(res => {
      const u = new SpeechSynthesisUtterance(testo); u.lang = "it-IT"; u.rate = 1.05;
      const it = speechSynthesis.getVoices().find(v => v.lang && v.lang.startsWith("it")); if (it) u.voice = it;
      u.onend = u.onerror = res; S.audio = {pause: () => speechSynthesis.cancel()}; speechSynthesis.speak(u);
    });
    S.audio = null;
  }
  statoVoce("", S.libere ? "Ti ascolto…" : "Tocca e parla");
}
function fermaParlato() { if (S.audio) { try { S.audio.pause(); } catch (e) {} S.audio = null; } if ("speechSynthesis" in window) speechSynthesis.cancel(); }

/* ---------- voce: ascoltare ---------- */
const V = {stream: null, ctx: null, an: null, rec: null, pezzi: [], parlando: false, silenzioDa: 0, inizio: 0, sopra: 0, timer: null};
async function microfono() {
  if (V.stream) return true;
  try {
    V.stream = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true}});
    V.ctx = new (window.AudioContext || window.webkitAudioContext)();
    const src = V.ctx.createMediaStreamSource(V.stream);
    V.an = V.ctx.createAnalyser(); V.an.fftSize = 1024; src.connect(V.an);
    return true;
  } catch (e) { toast("Serve il permesso del microfono"); return false; }
}
function livello() {
  const buf = new Float32Array(V.an.fftSize); V.an.getFloatTimeDomainData(buf);
  let s = 0; for (const x of buf) s += x * x; return Math.sqrt(s / buf.length);
}
function tipoAudio() {
  for (const t of ["audio/webm;codecs=opus", "audio/mp4", "audio/webm", "audio/ogg"]) if (window.MediaRecorder && MediaRecorder.isTypeSupported(t)) return t;
  return "";
}
function iniziaRegistrazione() {
  V.pezzi = []; const t = tipoAudio();
  try { V.rec = new MediaRecorder(V.stream, t ? {mimeType: t} : undefined); } catch (e) { V.rec = new MediaRecorder(V.stream); }
  V.rec.ondataavailable = e => { if (e.data && e.data.size) V.pezzi.push(e.data); };
  V.rec.start(250); V.inizio = Date.now(); V.parlando = true; V.silenzioDa = 0;
  statoVoce("ascolto", "Ti ascolto…");
}
function fineRegistrazione() {
  return new Promise(res => {
    if (!V.rec || V.rec.state === "inactive") return res(null);
    V.rec.onstop = () => res(new Blob(V.pezzi, {type: V.rec.mimeType || "audio/webm"}));
    V.rec.stop(); V.parlando = false;
  });
}
async function trascrivi(blob) {
  if (!blob || blob.size < 2500) return "";
  statoVoce("penso", "Capisco…");
  try {
    const out = await api("/api/studio/trascrivi", {raw: blob, method: "POST"});
    return out.testo || "";
  } catch (e) { if (e.status === 503) S.voceServer = false; toast(e.message); return ""; }
}
function filtraParola(t) {
  if (!S.parola) return t;
  const m = t.match(/^\s*(?:ehi\s+|ok\s+)?(jarvis|giarvis|jarvi)[\s,.:!]*(.*)$/i);
  return m ? m[2] : "";
}

/* tocca e parla: tocco = inizia, si ferma da solo al silenzio (o con un altro tocco) */
async function tocco() {
  if (S.audio) { fermaParlato(); statoVoce("", "Tocca e parla"); if (!S.libere) return; }
  if (S.occupato) return;
  if (!S.voceServer && riconoscitore()) return ascoltaTelefono();
  if (!await microfono()) return;
  if (V.parlando) { clearInterval(V.timer); const b = await fineRegistrazione(); const t = await trascrivi(b); statoVoce("", "Tocca e parla"); if (t) chiedi(t); return; }
  if (V.ctx.state === "suspended") await V.ctx.resume();
  iniziaRegistrazione();
  const soglia = calibra();
  clearInterval(V.timer);
  V.timer = setInterval(async () => {
    const l = livello(), ora = Date.now();
    if (l > soglia) V.silenzioDa = 0; else if (!V.silenzioDa) V.silenzioDa = ora;
    if ((V.silenzioDa && ora - V.silenzioDa > 1100 && ora - V.inizio > 1200) || ora - V.inizio > 20000) {
      clearInterval(V.timer);
      const b = await fineRegistrazione(); const t = await trascrivi(b);
      statoVoce("", "Tocca e parla");
      if (t) chiedi(t);
    }
  }, 80);
}
let rumore = 0.01;
function calibra() { return Math.max(0.018, rumore * 2.6); }

/* mani libere: ascolto continuo con rilevamento della voce; interruzione mentre parla */
async function maniLibere(on) {
  S.libere = on; mem.set("studio.libere", on);
  clearInterval(V.timer);
  if (!on) { if (V.parlando) await fineRegistrazione(); statoVoce("", "Tocca e parla"); return; }
  if (!S.voceServer && riconoscitore()) return ascoltaTelefono(true);
  if (!await microfono()) { $("st-libere").checked = false; S.libere = false; return; }
  if (V.ctx.state === "suspended") await V.ctx.resume();
  statoVoce("", "Ti ascolto…");
  let campioni = [];
  V.timer = setInterval(async () => {
    const l = livello(), ora = Date.now();
    if (!V.parlando && !S.occupato) {
      if (campioni.length < 40) { campioni.push(l); rumore = campioni.reduce((a, b) => a + b, 0) / campioni.length; }
      const soglia = calibra() * (S.audio ? 2.2 : 1);           /* mentre parla serve una voce più forte (eco) */
      if (l > soglia) V.sopra += 1; else V.sopra = 0;
      if (V.sopra >= (S.audio ? 4 : 2)) {                         /* ~160-320 ms di voce: si registra */
        V.sopra = 0;
        if (S.audio) fermaParlato();                              /* interruzione */
        iniziaRegistrazione();
      }
    } else if (V.parlando) {
      if (l > calibra()) V.silenzioDa = 0; else if (!V.silenzioDa) V.silenzioDa = ora;
      if ((V.silenzioDa && ora - V.silenzioDa > 900) || ora - V.inizio > 20000) {
        const b = await fineRegistrazione();
        if (ora - V.inizio < 700) { statoVoce("", "Ti ascolto…"); return; }
        let t = await trascrivi(b);
        t = filtraParola(t);
        statoVoce("", "Ti ascolto…");
        if (t && t.split(/\s+/).length >= 2) chiedi(t);
      }
    }
  }, 80);
}

/* ripiego: riconoscimento del telefono (Chrome/Safari) */
function riconoscitore() { return window.SpeechRecognition || window.webkitSpeechRecognition; }
function ascoltaTelefono(continuo) {
  const R = riconoscitore(); if (!R) { toast("Il riconoscimento vocale non è disponibile qui: scrivi"); return; }
  const r = new R(); r.lang = "it-IT"; r.interimResults = false; r.continuous = !!continuo;
  statoVoce("ascolto", "Ti ascolto…");
  r.onresult = e => { const t = filtraParola(e.results[e.results.length - 1][0].transcript); if (t) chiedi(t); };
  r.onend = () => { if (S.libere && continuo) setTimeout(() => { try { r.start(); } catch (e) {} }, 400); else statoVoce("", "Tocca e parla"); };
  r.onerror = () => statoVoce("", "Tocca e parla");
  try { r.start(); } catch (e) {}
}

/* ---------- avvisi proattivi ---------- */
async function leggiAvvisi(primo) {
  try {
    const out = await api("/api/studio/avvisi");
    const vecchi = new Set(S.avvisi.map(a => a.id));
    S.avvisi = out.avvisi || [];
    $("st-avvisi-n").hidden = !S.avvisi.length; $("st-avvisi-n").textContent = S.avvisi.length;
    const nuovi = S.avvisi.filter(a => !vecchi.has(a.id));
    if (!primo) for (const a of nuovi.slice(0, 3)) {
      const d = bolla("🔔 " + a.titolo + (a.testo ? " — " + a.testo : ""), "avviso");
      if (a.dati && a.dati.whatsapp) d.insertAdjacentHTML("beforeend", linkHtml([{tipo: "whatsapp", url: a.dati.whatsapp}]));
      /* q9: dalle 22 alle 8 (regola del cliente) la voce non legge gli avvisi da sola: il server dice "silenzio" */
      if (a.urgente && !out.silenzio && (S.libere || document.visibilityState === "visible") && !S.occupato && !S.audio) parla(a.titolo);
    }
    if (out.azione && !S.azione) mostraAzione(out.azione);
    if (S.tab === "oggi" && nuovi.length) rendiTab();
  } catch (e) {}
}
async function segnaLetti(ids) { try { await api("/api/studio/avvisi", {body: {letti: ids}}); } catch (e) {} leggiAvvisi(true); }
async function briefing(voce) {
  try { const out = await api("/api/studio/briefing"); bolla(out.risposta, "lui"); if (voce) await parla(out.risposta); } catch (e) { toast(e.message); }
}

/* ---------- pannelli ---------- */
function rendiTabs() {
  $("st-tabs").innerHTML = TABS.map(([k, l]) => `<button data-tab="${k}" aria-current="${S.tab === k}">${l}</button>`).join("");
}
async function prendi(chiave, path) {
  if (!S.dati[chiave]) S.dati[chiave] = await api(path);
  return S.dati[chiave];
}
async function rendiTab() {
  rendiTabs();
  const p = $("st-pannello");
  try {
    const f = {oggi: tabOggi, officina: tabOfficina, agenda: tabAgenda, magazzino: tabMagazzino, stock: tabStock, germania: tabGermania, conti: tabConti}[S.tab];
    p.innerHTML = await f();
  } catch (e) { p.innerHTML = `<div class="st-card"><p>${esc(e.message)}</p></div>`; }
}
function rigaLavoro(l) {
  return `<div class="st-riga st-click" data-lavoro="${esc(l.id)}"><div class="t"><b>#${esc(l.numero)} · ${esc([l.marca, l.modello].filter(Boolean).join(" ") || "Veicolo")} ${esc(l.targa || "")}</b>
    <small>${esc(l.cliente || "")} · ${esc(l.descrizione || "")}</small></div>
    <div class="n"><span class="st-tag ${esc(l.stato)}">${esc(STATI[l.stato] || l.stato)}</span>${l.ore_in_corso ? ' <span class="st-tag urg">⏱</span>' : ""}<br><small>${eur2(l.totale)}</small></div></div>`;
}
async function tabOggi() {
  const [r, ag] = await Promise.all([api("/api/studio/riepilogo"), api("/api/studio/agenda?giorno=oggi")]);
  const av = S.avvisi;
  return `<div class="st-card"><h2>Oggi, ${esc(r.data)}</h2><div class="st-num">
      <div><b>${num(r.appuntamenti_oggi.length)}</b><small>appuntamenti</small></div>
      <div><b>${num(r.lavori_aperti)}</b><small>lavori aperti</small></div>
      <div><b>${num(r.lavori_pronti_da_avvisare.length)}</b><small>pronti da consegnare</small></div>
      <div><b>${num(r.ricambi_sotto_scorta)}</b><small>ricambi sotto scorta</small></div>
      <div><b>${num(r.auto_in_vendita)}</b><small>auto in vendita</small></div>
      <div><b>${num(r.auto_ferme_oltre_60)}</b><small>ferme da 60+ giorni</small></div></div>
      <div class="st-azioni"><button class="st-btn" data-az="briefing">🔊 Riepilogo a voce</button><button class="st-btn leggero" data-az="accetta">+ Accettazione</button></div></div>
    <div class="st-card"><h2>Agenda di oggi</h2>${ag.appuntamenti.length ? ag.appuntamenti.map(rigaApp).join("") : '<p class="st-vuoto">Niente in agenda oggi.</p>'}</div>
    <div class="st-card"><h2>Avvisi</h2>${av.length ? av.map(a => `<div class="st-riga"><div class="t"><b>${esc(a.titolo)}</b><small>${esc(a.testo || "")}</small></div>
      <div class="n">${a.dati && a.dati.whatsapp ? `<a class="st-btn pic wa" href="${sicuro(a.dati.whatsapp)}" target="_blank" rel="noopener">WhatsApp</a>` : ""}
      ${a.dati && a.dati.link ? `<a class="st-btn pic leggero" href="${sicuro(a.dati.link)}" target="_blank" rel="noopener">Apri</a>` : ""}
      <button class="st-btn pic leggero" data-letto="${esc(a.id)}">Visto</button></div></div>`).join("") : '<p class="st-vuoto">Nessun avviso nuovo.</p>'}</div>`;
}
function rigaApp(a) {
  const ora = String(a.inizio || "").slice(11, 16);
  return `<div class="st-riga"><div class="t"><b>${esc(ora)} · ${esc(a.titolo)}</b><small>${esc([a.cliente, [a.marca, a.modello, a.targa].filter(Boolean).join(" ")].filter(Boolean).join(" · "))}</small></div>
    <div class="n"><span class="st-tag">${esc(a.tipo)}</span>${a.fonte === "studio" ? ` <button class="st-btn pic leggero" data-app-fatto="${esc(a.id)}">Fatto</button>` : ""}</div></div>`;
}
async function tabOfficina() {
  const d = await prendi("officina", "/api/studio/lavori");
  return `<div class="st-card"><h2>Officina</h2><div class="st-azioni"><button class="st-btn" data-az="accetta">📷 Accettazione da libretto</button>
      <button class="st-btn leggero" data-az="nuovo-lavoro">+ Scheda</button></div>
      ${d.lavori.length ? d.lavori.map(rigaLavoro).join("") : '<p class="st-vuoto">Nessun lavoro aperto.</p>'}</div>`;
}
async function tabAgenda() {
  const d = await prendi("agenda", "/api/studio/agenda?giorno=oggi&giorni=7");
  const gruppi = {};
  d.appuntamenti.forEach(a => (gruppi[String(a.inizio).slice(0, 10)] ||= []).push(a));
  const giorni = Object.keys(gruppi).sort();
  return `<div class="st-card"><h2>Prossimi 7 giorni</h2><div class="st-azioni"><button class="st-btn" data-az="nuovo-app">+ Appuntamento</button></div>
    ${giorni.length ? giorni.map(g => `<h3>${new Date(g + "T12:00").toLocaleDateString("it-IT", {weekday: "long", day: "numeric", month: "long"})}</h3>${gruppi[g].map(rigaApp).join("")}`).join("")
      : '<p class="st-vuoto">Agenda libera.</p>'}</div>`;
}
async function tabMagazzino() {
  const [m, o] = await Promise.all([prendi("magazzino", "/api/studio/magazzino"), api("/api/studio/ordini")]);
  return `<div class="st-card"><h2>Magazzino</h2><p class="st-vuoto">Valore a costo ${eur(m.valore)} · ${num(m.sotto_scorta)} sotto scorta</p>
      <div class="st-azioni"><button class="st-btn" data-az="carica">+ Carica ricambi</button><button class="st-btn leggero" data-az="ordine-scorta">Ordina quelli sotto scorta</button>
      <button class="st-btn leggero" data-az="ordine-schede">Ordina i ricambi delle schede</button></div>
      <table class="st-tab"><tr><th>Ricambio</th><th class="n">Q.tà</th><th class="n">Costo</th><th class="n">Prezzo</th></tr>
      ${m.ricambi.map(r => `<tr><td>${esc(r.descrizione)}<br><small>${esc([r.codice, r.fornitore, r.ubicazione].filter(Boolean).join(" · "))}</small></td>
        <td class="n">${num(r.quantita)}${r.quantita <= r.scorta_min && r.scorta_min > 0 ? ' <span class="st-tag urg">!</span>' : ""}</td><td class="n">${eur2(r.costo)}</td><td class="n">${eur2(r.prezzo)}</td></tr>`).join("")}</table></div>
    <div class="st-card"><h2>Ordini</h2>${o.ordini.length ? o.ordini.map(x => `<div class="st-riga"><div class="t"><b>Ordine ${esc(x.id)} · ${esc(x.fornitore || "fornitore da scegliere")}</b>
      <small>${(x.righe || []).map(r => `${num(r.quantita)}× ${esc(r.descrizione)}`).join(", ")}</small></div>
      <div class="n"><span class="st-tag">${esc(x.stato)}</span> ${x.stato === "bozza" ? `<button class="st-btn pic" data-ord-invia="${esc(x.id)}">Invia</button>` : ""}
      ${x.stato === "inviato" ? `<button class="st-btn pic ok" data-ord-arr="${esc(x.id)}">Arrivato</button>` : ""}</div></div>`).join("") : '<p class="st-vuoto">Nessun ordine.</p>'}</div>`;
}
async function tabStock() {
  const d = await prendi("stock", "/api/studio/stock");
  return `<div class="st-card"><h2>Stock</h2><div class="st-num"><div><b>${num(d.totale)}</b><small>auto in vendita</small></div>
      <div><b>${eur(d.valore_vendita)}</b><small>valore a listino</small></div><div><b>${num(d.ferme_oltre_60)}</b><small>ferme da 60+ giorni</small></div></div>
    <table class="st-tab"><tr><th>Auto</th><th class="n">Giorni</th><th class="n">Prezzo</th><th class="n">Margine</th></tr>
    ${d.auto.map(a => `<tr><td>${esc(a.marca)} ${esc(a.modello)} <small>${esc(a.anno || "")} · ${num(a.km)} km</small></td>
      <td class="n">${a.giorni > 60 ? `<span class="st-tag urg">${num(a.giorni)}</span>` : num(a.giorni)}</td><td class="n">${eur(a.prezzo)}</td>
      <td class="n">${a.margine_previsto != null ? eur(a.margine_previsto) : "–"}</td></tr>`).join("")}</table>
    <p class="st-vuoto">Per cambiare un prezzo o segnare venduta un'auto, dillo all'assistente (ti chiede conferma) o usa il <a href="/gestionale">gestionale</a>.</p></div>`;
}
async function tabGermania() {
  const d = S.dati.germania || {auto: []};
  const f = mem.get("studio.de") || {};
  return `<div class="st-card"><h2>Germania</h2><form class="st-form" id="st-de-form">
      ${campo("marca", "Marca", f.marca)}${campo("modello", "Modello", f.modello)}${campo("anno_min", "Anno da", f.anno_min, "number")}
      ${campo("km_max", "Km max", f.km_max, "number")}${campo("prezzo_max", "Prezzo max €", f.prezzo_max, "number")}
      <label class="st-campo">Carburante<select name="carburante"><option value="">tutti</option>${["benzina", "diesel", "ibrida", "elettrica", "gpl", "metano"].map(c => `<option ${f.carburante === c ? "selected" : ""}>${c}</option>`).join("")}</select></label>
      <label class="st-campo">Cambio<select name="cambio"><option value="">tutti</option><option ${f.cambio === "manuale" ? "selected" : ""}>manuale</option><option ${f.cambio === "automatico" ? "selected" : ""}>automatico</option></select></label>
      <label class="st-campo">Venditori<select name="venditori"><option value="">tutti</option><option value="P">privati</option><option value="D">commercianti</option></select></label>
      <div class="st-campo largo" style="flex-direction:row;gap:8px"><button class="st-btn" type="submit">Cerca in Germania</button><button class="st-btn leggero" type="button" data-az="caccia-de">Avvisami quando esce</button></div></form></div>
    <div class="st-de">${d.auto.map(a => `<article>${a.foto ? `<img src="${sicuro(a.foto)}" alt="" loading="lazy">` : ""}<div class="c">
      <b>${esc(a.titolo)}</b><small>${esc(a.anno || "")} · ${num(a.km)} km · ${esc(a.citta || "")} · ${esc(a.venditore)}</small>
      <span>In Germania <b>${eur(a.prezzo_germania)}</b> + import ${eur(a.costi_import.totale)}</span>
      <span>In Italia vale ${eur(a.prezzo_italia)}</span>
      ${a.guadagno != null ? `<span class="g ${a.guadagno < 0 ? "neg" : ""}">${a.guadagno >= 0 ? "+" : ""}${eur(a.guadagno)}</span>` : "<small>Valore in Italia non calcolabile</small>"}
      ${a.iva_esposta ? '<small class="st-tag">IVA esposta: per un salone si compra netto</small>' : ""}
      <a class="st-btn pic leggero" href="${sicuro(a.link)}" target="_blank" rel="noopener">Apri l'annuncio</a></div></article>`).join("") || '<p class="st-vuoto">Cerca un modello: ti faccio il conto dell\'import.</p>'}</div>`;
}
function campo(nome, et, val, tipo = "text", largo) {
  return `<label class="st-campo ${largo ? "largo" : ""}">${et}<input name="${nome}" type="${tipo}" value="${esc(val ?? "")}" ${tipo === "number" ? 'inputmode="numeric"' : ""}></label>`;
}
async function tabConti() {
  const per = mem.get("studio.periodo") || "mese";
  const c = await api("/api/studio/conti?periodo=" + per);
  return `<div class="st-card"><h2>Conti ${esc(c.periodo)}</h2><div class="st-azioni">${[["oggi", "Oggi"], ["settimana", "Settimana"], ["mese", "Mese"], ["mese_scorso", "Mese scorso"], ["anno", "Anno"]]
      .map(([k, l]) => `<button class="st-chip" data-periodo="${k}" ${k === per ? 'style="background:var(--cta);color:var(--cta-ink)"' : ""}>${l}</button>`).join("")}</div>
    <h3>Auto</h3><div class="st-num"><div><b>${num(c.auto_vendute)}</b><small>vendute</small></div><div><b>${eur(c.incasso_auto)}</b><small>incasso</small></div>
      <div><b>${eur(c.margine_auto)}</b><small>margine${c.auto_senza_prezzo_acquisto ? ` (${num(c.auto_senza_prezzo_acquisto)} senza prezzo d'acquisto)` : ""}</small></div>
      <div><b>${num(c.stock_in_vendita)}</b><small>in stock · ${eur(c.valore_stock)}</small></div></div>
    <h3>Officina</h3><div class="st-num"><div><b>${num(c.officina_lavori_chiusi)}</b><small>lavori chiusi</small></div><div><b>${eur(c.officina_imponibile)}</b><small>fatturato (IVA escl.)</small></div>
      <div><b>${eur(c.officina_margine)}</b><small>margine su ricambi</small></div><div><b>${num(c.ore_lavorate)} h</b><small>ore lavorate</small></div>
      <div><b>${num(c.lavori_aperti)}</b><small>aperti · ${eur(c.valore_lavori_aperti)}</small></div></div></div>`;
}

/* ---------- finestre ---------- */
function finestra(titolo, corpo, piede) {
  const d = $("st-dlg");
  d.innerHTML = `<div class="in"><header><h2>${esc(titolo)}</h2><button class="st-ico" data-chiudi aria-label="Chiudi">✕</button></header>
    <div class="body">${corpo}</div>${piede ? `<footer>${piede}</footer>` : ""}</div>`;
  if (!d.open) d.showModal();
  return d;
}
const chiudi = () => { const d = $("st-dlg"); if (d.open) d.close(); };
function datiForm(form) {
  const o = {}; new FormData(form).forEach((v, k) => { if (String(v).trim() !== "") o[k] = String(v).trim(); }); return o;
}
async function apriLavoro(id) {
  const d = await api("/api/studio/lavori/" + id);
  const l = d.lavoro, v = d.veicolo || {}, c = d.cliente || {};
  const ops = (S.info && S.info.impostazioni.operatori) || [];
  const corpo = `<p><b>${esc([v.marca, v.modello].filter(Boolean).join(" "))} ${esc(v.targa || "")}</b> · ${esc(c.nome || "")} ${c.telefono ? "· ✆" : ""}<br>
      ${esc(l.descrizione)}<br><span class="st-tag ${esc(l.stato)}">${esc(STATI[l.stato] || l.stato)}</span> · ore ${esc(String(d.ore).replace(".", ","))}</p>
    <table class="st-tab"><tr><th>Riga</th><th class="n">Q.tà</th><th class="n">Prezzo</th><th></th></tr>
      ${d.righe.map(r => `<tr><td>${esc(r.descrizione)}${r.stato !== "ok" ? ` <span class="st-tag urg">${esc(r.stato.replace("_", " "))}</span>` : ""}</td>
        <td class="n">${esc(String(r.quantita).replace(".", ","))}</td><td class="n">${eur2(r.prezzo_unit)}</td><td class="n">${r.id && l.stato !== "fatturato" ? `<button class="st-btn pic leggero" data-riga-via="${esc(r.id)}" data-lav="${esc(l.id)}">✕</button>` : ""}</td></tr>`).join("")}
      <tr><td colspan="2"><b>Imponibile</b></td><td class="n">${eur2(d.imponibile)}</td><td></td></tr>
      <tr><td colspan="2">IVA ${num(d.aliquota_iva)}%</td><td class="n">${eur2(d.iva)}</td><td></td></tr>
      <tr><td colspan="2"><b>Totale</b></td><td class="n"><b>${eur2(d.totale)}</b></td><td></td></tr></table>
    ${l.stato !== "fatturato" ? `<form class="st-form" id="st-riga-form" data-lav="${esc(l.id)}">
      <label class="st-campo">Tipo<select name="tipo"><option value="ricambio">Ricambio</option><option value="manodopera">Manodopera (ore)</option><option value="altro">Altro</option></select></label>
      ${campo("descrizione", "Descrizione")}${campo("codice", "Codice")}${campo("quantita", "Quantità", 1, "number")}${campo("prezzo", "Prezzo € (IVA escl.)", "", "number")}
      ${campo("costo", "Costo €", "", "number")}<div class="st-campo"><span>&nbsp;</span><button class="st-btn" type="submit">Aggiungi</button></div></form>` : ""}
    <div class="st-azioni">
      ${l.stato !== "fatturato" ? `<select id="st-op" class="st-chip">${["", ...ops.map(o => o.nome || o)].map(o => `<option value="${esc(o)}">${o ? esc(o) : "Operatore"}</option>`).join("")}</select>
      <button class="st-btn leggero" data-ore="inizia" data-lav="${esc(l.id)}">▶ Inizia ore</button><button class="st-btn leggero" data-ore="ferma" data-lav="${esc(l.id)}">■ Ferma ore</button>` : ""}
      ${["in_lavorazione", "attesa_ricambi", "pronto", "consegnato"].filter(s => s !== l.stato && l.stato !== "fatturato").map(s => `<button class="st-btn leggero" data-stato="${s}" data-lav="${esc(l.id)}">${STATI[s]}</button>`).join("")}
      <button class="st-btn leggero" data-msg="${esc(l.id)}">Messaggio al cliente</button>
      ${l.stato === "fatturato" ? `<button class="st-btn" data-scarica="/api/studio/lavori/${esc(l.id)}/fattura.xml">Scarica fattura ${esc(l.fattura_numero)}/${esc(l.fattura_anno)}</button>`
        : `<button class="st-btn" data-fattura="${esc(l.id)}">Fattura</button>`}</div><div id="st-lav-out"></div>`;
  finestra(`Scheda #${l.numero}`, corpo);   /* finestra() fa esc del titolo */
}
function finestraAccetta() {
  finestra("Accettazione", `<p>Fai una foto al libretto (o alla targa): leggo io i dati.</p>
    <div class="st-azioni"><label class="st-btn">📷 Foto del libretto<input type="file" accept="image/*" capture="environment" id="st-libretto" hidden></label></div>
    <form class="st-form" id="st-acc-form">${campo("targa", "Targa")}${campo("marca", "Marca")}${campo("modello", "Modello")}${campo("anno", "Anno", "", "number")}
      ${campo("intestatario", "Cliente")}${campo("telefono", "Telefono", "", "tel")}${campo("km", "Km", "", "number")}
      ${campo("descrizione", "Lavoro da fare", "", "text", true)}${campo("quando", "Appuntamento (facoltativo)", "", "datetime-local")}
      <div class="st-campo largo"><button class="st-btn" type="submit">Apri la scheda</button></div></form><div id="st-acc-out"></div>`);
}
async function leggiLibretto(file) {
  const out = $("st-acc-out"); out.textContent = "Leggo il libretto…";
  const dataUrl = await new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = rej; r.readAsDataURL(file); });
  try {
    const d = (await api("/api/studio/libretto", {body: {foto: dataUrl}})).dati || {};
    S.libretto = d;
    const f = $("st-acc-form");
    for (const k of ["targa", "marca", "modello", "anno", "intestatario", "km"]) if (d[k] && f.elements[k]) f.elements[k].value = d[k];
    out.textContent = d.gia_cliente ? `Veicolo già in rubrica: ${d.gia_cliente}.` : "Dati letti: controlla e completa.";
  } catch (e) { out.textContent = e.message; }
}
function finestraAppuntamento() {
  finestra("Nuovo appuntamento", `<form class="st-form" id="st-app-form">${campo("quando", "Quando", "", "datetime-local")}
    <label class="st-campo">Tipo<select name="tipo"><option>officina</option><option>vendita</option><option>acquisto</option><option>altro</option></select></label>
    ${campo("titolo", "Cosa")}${campo("cliente", "Cliente")}${campo("telefono", "Telefono", "", "tel")}${campo("targa", "Targa")}${campo("durata_min", "Durata (min)", 60, "number")}
    <div class="st-campo largo"><button class="st-btn" type="submit">Fissa</button></div></form><div id="st-app-out"></div>`);
}
function finestraCarica() {
  finestra("Carica ricambi", `<form class="st-form" id="st-car-form">${campo("descrizione", "Descrizione")}${campo("codice", "Codice")}${campo("quantita", "Quantità", 1, "number")}
    ${campo("costo", "Costo €", "", "number")}${campo("prezzo", "Prezzo € (vuoto = ricarico)", "", "number")}${campo("fornitore", "Fornitore")}${campo("scorta_min", "Scorta minima", "", "number")}${campo("ubicazione", "Ubicazione")}
    <div class="st-campo largo"><button class="st-btn" type="submit">Carica</button></div></form>`);
}
function mostraLinks(el, out) {
  const links = [];
  (function visita(x) { if (x && typeof x === "object") for (const [k, v] of Object.entries(x)) {
    if ((k === "whatsapp" || k === "email") && typeof v === "string" && v) links.push({tipo: k, url: v}); else visita(v); } })(out);
  el.innerHTML = (out.attenzione ? `<p class="st-tag urg">${esc(out.attenzione)}</p>` : "") + (out.motivo ? `<p>${esc(out.motivo)}</p>` : "") + linkHtml(links);
}

/* ---------- eventi ---------- */
document.addEventListener("click", async e => {
  const t = e.target.closest("button, [data-lavoro], [data-tab]");
  if (!t) return;
  const ds = t.dataset;
  try {
    if (ds.tab) { S.tab = ds.tab; mem.set("studio.tab", S.tab); return rendiTab(); }
    if ("chiudi" in ds) return chiudi();
    if (ds.conferma) return decidi(ds.conferma, true);
    if (ds.annulla) return decidi(ds.annulla, false);
    if (ds.scarica) return scarica(ds.scarica, "fattura.xml");
    if (ds.sugg) return chiedi(ds.sugg);
    if (ds.lavoro) return apriLavoro(ds.lavoro);
    if (ds.letto) return segnaLetti([Number(ds.letto)]);
    if (ds.periodo) { mem.set("studio.periodo", ds.periodo); return rendiTab(); }
    if (ds.appFatto) { await api("/api/studio/agenda", {body: {id: Number(ds.appFatto), fatto: true}}); delete S.dati.agenda; return rendiTab(); }
    if (ds.ordInvia) { const o = await api(`/api/studio/ordini/${encodeURIComponent(ds.ordInvia)}/invia`, {method: "POST", body: {}});
      if (o.ok === false) { toast(o.motivo || "Ordine non inviato"); delete S.dati.magazzino; return rendiTab(); }
      finestra("Ordine pronto", `<p style="white-space:pre-wrap">${esc(o.testo)}</p>${o.whatsapp || o.email ? linkHtml([o.whatsapp && {tipo: "whatsapp", url: o.whatsapp}, o.email && {tipo: "email", url: o.email}].filter(Boolean))
        : "<p>Il fornitore non ha telefono o email nelle impostazioni: copia il testo.</p>"}`); delete S.dati.magazzino; return rendiTab(); }
    if (ds.ordArr) { const o = await api(`/api/studio/ordini/${encodeURIComponent(ds.ordArr)}/arrivato`, {method: "POST", body: {}});
      toast(o.ok === false ? (o.motivo || "Già arrivato") : (o.schede_sbloccate || []).length ? `Arrivato: sbloccate le schede ${o.schede_sbloccate.join(", ")}` : "Arrivato e caricato"); S.dati = {}; return rendiTab(); }
    if (ds.rigaVia) { await api("/api/studio/righe/" + ds.rigaVia, {method: "DELETE"}); return apriLavoro(ds.lav); }
    if (ds.ore) { const op = ($("st-op") || {}).value || ""; const o = await api(`/api/studio/lavori/${ds.lav}/ore/${ds.ore}`, {body: {operatore: op}});
      toast(ds.ore === "inizia" ? "Ore partite" : (o.ok ? `Fermate: ${String(o.ore).replace(".", ",")} h` : "Nessun lavoro in corso")); delete S.dati.officina; return apriLavoro(ds.lav); }
    if (ds.stato) { const o = await api(`/api/studio/lavori/${ds.lav}/stato`, {body: {stato: ds.stato}}); delete S.dati.officina; await apriLavoro(ds.lav);
      if (o.messaggio_cliente) mostraLinks($("st-lav-out"), o.messaggio_cliente); rendiTab(); return; }
    if (ds.msg) { const o = await api(`/api/studio/lavori/${ds.msg}/messaggio`, {body: {}}); return mostraLinks($("st-lav-out"), o); }
    if (ds.fattura) {
      const box = $("st-lav-out");
      if (!box.dataset.chiesto) { box.dataset.chiesto = "1"; box.innerHTML = `<p>Emetto la fattura elettronica? <button class="st-btn ok pic" data-fattura="${esc(ds.fattura)}">Sì, emetti</button></p>`; return; }
      const o = await api(`/api/studio/lavori/${ds.fattura}/fattura`, {body: {}});
      if (!o.ok) { box.innerHTML = `<p>${esc(o.motivo)}</p>`; return; }
      toast(`Fattura ${o.numero} emessa`); delete S.dati.officina; return apriLavoro(ds.fattura);
    }
    if (ds.az === "briefing") return briefing(true);
    if (ds.az === "accetta") return finestraAccetta();
    if (ds.az === "nuovo-lavoro") return finestraAccetta();
    if (ds.az === "nuovo-app") return finestraAppuntamento();
    if (ds.az === "carica") return finestraCarica();
    if (ds.az === "ordine-scorta" || ds.az === "ordine-schede") {
      const o = await api("/api/studio/ordini", {body: ds.az === "ordine-scorta" ? {sotto_scorta: true} : {}});
      toast(o.ok ? `Bozza d'ordine ${o.ordine_id} pronta` : o.motivo); delete S.dati.magazzino; return rendiTab();
    }
    if (ds.az === "caccia-de") { const f = datiForm($("st-de-form")); if (!f.marca) return toast("Scrivi almeno la marca");
      const o = await api("/api/studio/cacce", {body: {...f, paese: "DE"}}); return toast(o.ok ? "Ti avviso quando esce" : (o.errore || "Non salvata")); }
    if (t.id === "st-avvisi-btn") { S.tab = "oggi"; return rendiTab(); }
  } catch (err) { toast(err.message); }
});
document.addEventListener("submit", async e => {
  const f = e.target; e.preventDefault();
  try {
    if (f.id === "st-scrivi") { const v = $("st-testo").value; $("st-testo").value = ""; return chiedi(v); }
    if (f.id === "st-de-form") {
      const a = datiForm(f); mem.set("studio.de", a);
      if (a.venditori === "") delete a.venditori;
      $("st-pannello").querySelector(".st-de").innerHTML = '<p class="st-vuoto">Cerco in Germania e faccio i conti…</p>';
      S.dati.germania = await api("/api/studio/germania", {body: {...a, limite: 24}}); return rendiTab();
    }
    if (f.id === "st-riga-form") { await api(`/api/studio/lavori/${f.dataset.lav}/righe`, {body: datiForm(f)}); delete S.dati.officina; return apriLavoro(f.dataset.lav); }
    if (f.id === "st-acc-form") {
      const a = datiForm(f); const d = {...(S.libretto || {}), ...a};
      const o = await api("/api/studio/accetta", {body: {dati: d, cliente: a.intestatario, telefono: a.telefono, km: a.km, descrizione: a.descrizione,
                                                           quando: a.quando ? a.quando.replace("T", " ") : undefined}});
      S.libretto = null; S.dati = {};
      if (o.lavoro) { await apriLavoro(o.lavoro.id); if (o.appuntamento) mostraLinks($("st-lav-out"), o.appuntamento); } else chiudi();
      toast("Scheda aperta"); return rendiTab();
    }
    if (f.id === "st-app-form") { const a = datiForm(f); if (a.quando) a.quando = a.quando.replace("T", " ");
      const o = await api("/api/studio/agenda", {body: a}); mostraLinks($("st-app-out"), o); delete S.dati.agenda; rendiTab(); return toast("Appuntamento fissato"); }
    if (f.id === "st-car-form") { await api("/api/studio/magazzino", {body: datiForm(f)}); chiudi(); delete S.dati.magazzino; toast("Caricato"); return rendiTab(); }
  } catch (err) { toast(err.message); }
});
document.addEventListener("change", e => {
  if (e.target.id === "st-libretto" && e.target.files[0]) leggiLibretto(e.target.files[0]);
  if (e.target.id === "st-libere") maniLibere(e.target.checked);
  if (e.target.id === "st-parola") { S.parola = e.target.checked; mem.set("studio.parola", S.parola); }
});

/* ---------- avvio ---------- */
async function avvio() {
  if (!S.token) return mostraLogin();
  $("st-orb").addEventListener("click", tocco);
  $("st-fab").addEventListener("click", () => { $("st-jarvis").classList.add("aperto"); tocco(); });
  $("st-jarvis-chiudi").addEventListener("click", () => $("st-jarvis").classList.remove("aperto"));
  $("st-sugg").innerHTML = SUGG.map(s => `<button class="st-chip" data-sugg="${esc(s)}">${esc(s)}</button>`).join("");
  $("st-parola").checked = S.parola;
  try { S.info = await api("/api/studio/info"); }
  catch (e) {
    document.querySelector(".st-main").innerHTML = `<div class="st-card st-login"><h2>Studio</h2><p>${esc(e.message)}</p><a class="st-btn" href="/">Torna al sito</a></div>`;
    return;
  }
  $("st-salone").textContent = S.info.salone || "";
  S.voceServer = S.info.voce;
  if (!S.info.ai) bolla("L'assistente non è ancora attivo: le sezioni funzionano già.", "lui");
  rendiTab();
  await leggiAvvisi(true);
  const oggi = new Date().toISOString().slice(0, 10);
  if (mem.get("studio.briefing") !== oggi && new Date().getHours() >= 7) { mem.set("studio.briefing", oggi); briefing(false); }
  setInterval(() => leggiAvvisi(false), 60000);
  document.addEventListener("keydown", e => { if (e.code === "Space" && e.target === document.body) { e.preventDefault(); tocco(); } });
}
avvio();
