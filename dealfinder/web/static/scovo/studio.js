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
const num = n => n == null || n === "" || isNaN(n) ? "–" : String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
const eur = n => n == null || n === "" || isNaN(n) ? "–" : num(n) + " €";
const eur2 = n => n == null || n === "" || isNaN(n) ? "–" : Number(n).toFixed(2).replace(".", ",") + " €";
const dec = n => n == null || n === "" || isNaN(n) ? "–" : String(Number(n)).replace(".", ",");
const L = x => Array.isArray(x) ? x : [];
/* solo link web, email, telefono o del sito: mai "javascript:" o simili da dati esterni (q7 + q8).
   linkOk dice se un link si può mostrare; sicuro() dà il valore già pronto per href/src (escapato, o "#") */
const linkOk = u => /^(https?:\/\/|mailto:|tel:|\/(?!\/))/i.test(String(u ?? "").trim());
const sicuro = u => { const t = String(u ?? "").trim(); return /^(https?:\/\/|mailto:|tel:|\/(?!\/))/i.test(t) ? esc(t) : "#"; };
const TABS = [["oggi", "Oggi"], ["officina", "Officina"], ["agenda", "Agenda"], ["magazzino", "Magazzino"], ["stock", "Stock"],
              ["germania", "Germania"], ["conti", "Conti"]];
const tabValida = t => TABS.some(([k]) => k === t) ? t : "oggi";
/* moduli aggiuntivi (studio_moduli.py -> JS): Studio.registraTab("crm", "Clienti", async () => html) */
const EXTRA = {};
function registraTab(k, etichetta, render) {
  if (!TABS.some(([x]) => x === k)) TABS.push([k, etichetta]);
  EXTRA[k] = render;
}
const S = {token: mem.get("token"), tab: tabValida(mem.get("studio.tab")), info: null, avvisi: [], azione: null, occupato: false,
           voceServer: true, libere: false, parola: !!mem.get("studio.parola"), audio: null, dati: {}, fuori: false};
const attesa = () => S.libere ? "Ti ascolto…" : "Tocca e parla";
const STATI = {aperto: "Aperto", in_lavorazione: "In lavorazione", attesa_ricambi: "Attesa ricambi", pronto: "Pronto",
               consegnato: "Consegnato", fatturato: "Fatturato", annullato: "Annullato"};
const SUGG = ["Cosa ho oggi?", "Lavori aperti", "Ricordami alle 17 l'appuntamento", "Mi sono arrivati i ricambi della Panda",
              "Abbassa le auto ferme da 60 giorni", "Cercami una Golf in Germania sotto 15.000", "Com'è andato il mese?"];
/* comodo-primo-uso: le frasi d'esempio della prima volta (si toccano e partono, l'assistente chiede conferma se serve) */
const ESEMPI = [["⏰", "Ricordami alle 17 l'appuntamento"], ["📦", "Mi sono arrivati i ricambi della Panda"],
                ["🏷️", "Abbassa le auto ferme da 60 giorni"], ["🇩🇪", "Cercami una Golf in Germania sotto 15.000"]];

/* ---------- rete ---------- */
async function api(path, opts = {}) {
  const headers = {};
  if (!opts.raw) headers["Content-Type"] = "application/json";
  if (S.token) headers.Authorization = "Bearer " + S.token;
  let res;
  try {
    res = await fetch(path, {method: opts.method || (opts.body ? "POST" : "GET"), headers,
                             body: opts.raw ? opts.raw : (opts.body ? JSON.stringify(opts.body) : undefined)});
  } catch (e) { const x = new Error(navigator.onLine ? "Il server non risponde, riprova" : "Sei senza connessione"); x.umano = true; throw x; }
  const nuovo = res.headers.get("X-Scovo-Token");
  if (nuovo && S.token) { S.token = nuovo; mem.set("token", nuovo); }
  if (opts.blob && res.ok) return res.blob();
  let data = null;
  try { data = await res.json(); } catch (e) {}
  if (res.status === 401) { mostraLogin(); const e = new Error("Accesso scaduto: entra di nuovo"); e.status = 401; e.umano = true; throw e; }
  if (!res.ok) {
    const e = new Error(msgErrore(res.status, data && (data.error || data.errore))); e.status = res.status; e.umano = true; throw e;
  }
  return data;
}
/* comodo-primo-uso: mai "Errore 500" o testi da programmatori; il messaggio del server solo se è una frase normale */
const TECNICO = /traceback|exception|errno|internal server|gateway|not found|undefined|null|\b(errore|error|http|status|codice)\s*[1-5]\d\d\b|[{}<>_]|^\s*$/i;
function msgErrore(stato, dalServer) {
  const s = typeof dalServer === "string" ? dalServer.trim() : "";
  if (s && s.length <= 200 && !TECNICO.test(s)) return s;
  return {400: "Manca qualcosa o c'è un dato da correggere: controlla e riprova", 403: "Non hai il permesso per usare Studio",
    404: "Non l'ho trovato: forse è già stato tolto", 408: "Ci sta mettendo troppo: riprova", 409: "Qualcuno l'ha appena cambiato: riprova",
    413: "File troppo grande", 429: "Troppe richieste: aspetta un momento e riprova"}[stato]
    || (stato >= 500 ? "Il server ha avuto un problema: riprova tra poco" : "Qualcosa non ha funzionato: riprova");
}
/* un errore del codice (non della rete o del server) non si mostra com'è: frase semplice */
const umano = err => err && err.umano ? err.message : "Qualcosa non ha funzionato: riprova";
let toastT;
function toast(msg) { const el = $("st-toast"); el.textContent = msg; el.hidden = false; clearTimeout(toastT); toastT = setTimeout(() => el.hidden = true, 4500); }
async function scarica(path, nome) {
  try {
    const blob = await api(path, {blob: true});
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = nome;
    document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  } catch (e) { toast(e.message); }
}

function mostraLogin() {
  S.token = null; S.fuori = true;
  clearInterval(S.giro); clearInterval(V.timer); fermaParlato(); chiudi();
  if ($("st-fab")) $("st-fab").hidden = true;
  const m = document.querySelector(".st-main");
  if (m) m.innerHTML = `<div class="st-card st-login"><h2>Entra in Studio</h2>
    <p>Accedi dal sito con il tuo account e poi torna qui.</p><a class="st-btn" href="/">Vai al sito</a></div>`;
}

/* ---------- chat ---------- */
function inChat(el) { const c = $("st-chat"); if (c) { c.appendChild(el); c.scrollTop = c.scrollHeight; } return el; }
function bolla(testo, chi) {
  const d = document.createElement("div");
  d.className = "st-msg " + chi; d.textContent = testo ?? "";
  return inChat(d);
}
function linkHtml(links) {
  links = L(links).filter(l => l && linkOk(l.url));
  if (!links.length) return "";
  return `<div class="st-links">${links.map(l => l.tipo === "scarica"
    ? `<button class="st-btn pic leggero" data-scarica="${sicuro(l.url)}">Scarica fattura</button>`
    : `<a class="st-btn pic ${l.tipo === "whatsapp" ? "wa" : "leggero"}" href="${sicuro(l.url)}" target="_blank" rel="noopener">${l.tipo === "whatsapp" ? "Manda su WhatsApp" : l.tipo === "apri" ? `Aggiorna a mano su ${esc(l.testo || "portale")}` : "Manda email"}</a>`).join("")}</div>`;
}
function mostraRisposta(out) {
  out = out || {};
  const d = bolla(out.risposta || "", "lui");
  if (L(out.link).length) d.insertAdjacentHTML("beforeend", linkHtml(out.link));
  // azioni chiuse (confermate a voce, annullate o scadute): via i tasti "Sì, fallo" rimasti sullo schermo (q6)
  L(out.azioni_chiuse).forEach(id => { document.querySelectorAll(`[data-azione="${id}"]`).forEach(x => x.remove()); if (S.azione && S.azione.id === id) S.azione = null; });
  if (out.azione) { document.querySelectorAll(".st-azione").forEach(x => x.remove()); mostraAzione(out.azione); }
  if (L(out.germania).length) { S.dati.germania = {auto: out.germania}; if (S.tab === "germania") rendiTab(); else toast("Auto tedesche nella sezione Germania"); }
  if (L(out.auto).length) mostraAutoItalia(out.auto);
  L(out.aggiorna).forEach(s => { delete S.dati[s]; });
  if (L(out.aggiorna).includes(S.tab) || S.tab === "oggi") rendiTab();
}
function mostraAzione(az) {
  S.azione = az; if ($("st-jarvis")) $("st-jarvis").classList.add("aperto");
  const box = document.createElement("div");
  box.className = "st-azione"; box.dataset.azione = az.id;
  box.innerHTML = `<p>Confermi? ${esc(az.riassunto)}</p><div><button class="st-btn ok" data-conferma="${esc(az.id)}">Sì, fallo</button>
    <button class="st-btn leggero" data-annulla="${esc(az.id)}">No</button></div>`;
  inChat(box);
}
async function decidi(id, si) {
  document.querySelectorAll(`[data-azione="${CSS.escape(id)}"]`).forEach(x => x.remove());
  S.azione = null;
  try {
    const out = await api(`/api/studio/azioni/${encodeURIComponent(id)}/${si ? "conferma" : "annulla"}`, {method: "POST"});
    mostraRisposta(out); parla(out && out.risposta);
  } catch (e) { toast(e.message); }
}
function mostraAutoItalia(auto) {
  const html = auto.slice(0, 6).map(a => `<div class="st-riga"><div class="t"><b>${esc(a.nome)}</b><small>${esc(a.anno || "")} · ${num(a.km)} km · ${esc(a.zona || "")}</small></div>
    <div class="n">${eur(a.prezzo)}<br><small class="st-tag verde">+${num(a.guadagno_da)} €</small></div></div>`).join("");
  const d = document.createElement("div");
  d.className = "st-msg lui"; d.innerHTML = html + `<a class="st-btn pic leggero" href="/" target="_blank" rel="noopener">Apri sul sito</a>`;
  inChat(d);
}

/* la domanda: mentre aspetta il server non ne parte un'altra; mentre parla sì (la nuova interrompe la voce) */
async function chiedi(testo) {
  testo = String(testo || "").trim();
  if (!testo || S.occupato || S.fuori) return;
  fermaParlato();
  bolla(testo, "io");
  S.occupato = true; statoVoce("penso", "Ci penso…");
  let out;
  try { out = (await api("/api/studio/chiedi", {body: {testo}})) || {}; }
  catch (e) { bolla(e.message, "lui"); statoVoce("", attesa()); return; }
  finally { S.occupato = false; }
  mostraRisposta(out);
  if (out.risposta) await parla(out.risposta); else statoVoce("", attesa());
}

/* ---------- voce: parlare ---------- */
function statoVoce(stato, testo) { if ($("st")) $("st").dataset.voce = stato || ""; if (testo != null && $("st-stato")) $("st-stato").textContent = testo; }
let turnoVoce = 0;
async function parla(testo) {
  if (!testo || S.fuori) return;
  fermaParlato();
  const mio = ++turnoVoce;
  const fine = () => { if (mio === turnoVoce) { S.audio = null; statoVoce("", attesa()); } };
  statoVoce("parlo", "Parlo… (tocca per interrompere)");
  if (S.voceServer) {
    S.audio = {pause() {}};                                     /* si può interrompere anche mentre arriva l'audio */
    try {
      const blob = await api("/api/studio/voce", {body: {testo}, blob: true});
      if (mio !== turnoVoce) return;
      const url = URL.createObjectURL(blob);
      const au = new Audio(url); S.audio = au;
      await new Promise(res => { au.onended = au.onerror = au.onpause = res; au.play().catch(res); });
      URL.revokeObjectURL(url);
      return fine();
    } catch (e) {
      if (mio !== turnoVoce) return;
      if (e.status === 503) S.voceServer = false;
    }
  }
  const sy = window.speechSynthesis;
  if (sy && window.SpeechSynthesisUtterance) {
    await new Promise(res => {
      const u = new SpeechSynthesisUtterance(testo); u.lang = "it-IT"; u.rate = 1.05;
      const it = (sy.getVoices() || []).find(v => v.lang && v.lang.startsWith("it")); if (it) try { u.voice = it; } catch (e) {}
      u.onend = u.onerror = res;
      S.audio = {pause() { sy.cancel(); res(); }};
      setTimeout(res, 5000 + testo.length * 120);                /* certi telefoni non avvisano mai la fine */
      try { sy.speak(u); } catch (e) { res(); }
    });
  }
  fine();
}
function fermaParlato() {
  turnoVoce++;                                                  /* la voce interrotta non tocca più lo stato */
  if (S.audio) { const a = S.audio; S.audio = null; try { a.pause(); } catch (e) {} }
  try { if (window.speechSynthesis) window.speechSynthesis.cancel(); } catch (e) {}
}

/* ---------- voce: ascoltare ---------- */
const V = {stream: null, ctx: null, an: null, rec: null, pezzi: [], parlando: false, silenzioDa: 0, inizio: 0, sopra: 0, timer: null};
/* si può registrare qui? (microfono + registratore del browser) */
const puoRegistrare = () => !!(window.MediaRecorder && navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
async function microfono() {
  if (V.stream) return true;
  try {
    V.stream = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true}});
    V.ctx = new (window.AudioContext || window.webkitAudioContext)();
    const src = V.ctx.createMediaStreamSource(V.stream);
    V.an = V.ctx.createAnalyser(); V.an.fftSize = 1024; src.connect(V.an);
    return true;
  } catch (e) {
    V.stream = null; statoVoce("", attesa());
    toast(e && e.name === "NotAllowedError" ? "Serve il permesso del microfono" : "Microfono non disponibile: scrivi la domanda");
    return false;
  }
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
  if (S.fuori) return;
  if (S.audio) { fermaParlato(); statoVoce("", attesa()); if (!S.libere) return; }
  if (S.occupato) return;
  if ((!S.voceServer || !puoRegistrare()) && riconoscitore()) return ascoltaTelefono();
  if (!S.voceServer || !puoRegistrare()) return toast("Qui il telefono non registra la voce: scrivi la domanda");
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
  if (!on) {
    if (V.riconosce) { const r = V.riconosce; V.riconosce = null; try { r.stop(); } catch (e) {} }
    if (V.parlando) await fineRegistrazione(); statoVoce("", "Tocca e parla"); return;
  }
  if ((!S.voceServer || !puoRegistrare()) && riconoscitore()) return ascoltaTelefono(true);
  const spegni = () => { $("st-libere").checked = false; S.libere = false; statoVoce("", attesa()); };
  if (!S.voceServer || !puoRegistrare()) { spegni(); return toast("Qui il telefono non registra la voce: scrivi la domanda"); }
  if (!await microfono()) return spegni();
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
  if (continuo) V.riconosce = r;
  statoVoce("ascolto", "Ti ascolto…");
  r.onresult = e => { const t = filtraParola(e.results[e.results.length - 1][0].transcript); if (t) chiedi(t); };
  r.onend = () => { if (S.libere && continuo && V.riconosce === r) setTimeout(() => { try { r.start(); } catch (e) {} }, 400);
                    else if (!S.occupato && !S.audio) statoVoce("", attesa()); };
  r.onerror = () => { if (!S.occupato && !S.audio) statoVoce("", attesa()); };
  try { r.start(); } catch (e) {}
}

/* ---------- avvisi proattivi ---------- */
async function leggiAvvisi(primo) {
  if (S.fuori) return;
  try {
    const out = (await api("/api/studio/avvisi")) || {};
    const vecchi = new Set(S.avvisi.map(a => a.id));
    S.avvisi = L(out.avvisi).filter(a => a && typeof a === "object");
    $("st-avvisi-n").hidden = !S.avvisi.length; $("st-avvisi-n").textContent = S.avvisi.length;
    const nuovi = S.avvisi.filter(a => !vecchi.has(a.id));
    if (!primo) for (const a of nuovi.slice(0, 3)) {
      const d = bolla("🔔 " + (a.titolo || "") + (a.testo ? " — " + a.testo : ""), "avviso");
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
  try { const out = (await api("/api/studio/briefing")) || {}; bolla(out.risposta, "lui"); if (voce) await parla(out.risposta); } catch (e) { toast(e.message); }
}

/* ---------- pannelli ---------- */
function rendiTabs() {
  const n = $("st-tabs"); if (!n) return;
  n.innerHTML = TABS.map(([k, l]) => `<button data-tab="${k}" aria-current="${S.tab === k}">${l}</button>`).join("");
  const b = n.querySelector('[aria-current="true"]');                  /* sul telefono la sezione scelta resta in vista */
  if (b) { const rn = n.getBoundingClientRect(), rb = b.getBoundingClientRect(); if (rb.right > rn.right || rb.left < rn.left) n.scrollLeft += rb.left - rn.left - 16; }
}
async function prendi(chiave, path) {
  if (!S.dati[chiave]) S.dati[chiave] = (await api(path)) || {};
  return S.dati[chiave];
}
let giroTab = 0;
async function rendiTab() {
  S.tab = tabValida(S.tab);
  rendiTabs();
  document.body.classList.remove("st-guida-orb");
  if (!$("st-pannello")) return;
  const mio = ++giroTab;                                               /* tocchi veloci: vince l'ultima sezione scelta */
  let html;
  try {
    const base = {oggi: tabOggi, officina: tabOfficina, agenda: tabAgenda, magazzino: tabMagazzino, stock: tabStock, germania: tabGermania, conti: tabConti};
    html = await (base[S.tab] || EXTRA[S.tab] || tabOggi)();
  } catch (e) { html = `<div class="st-card st-vuoto-box"><p>${esc(umano(e))}</p><div class="st-azioni"><button class="st-btn" data-riprova>Riprova</button></div></div>`; }
  const p = $("st-pannello");
  if (p && mio === giroTab) p.innerHTML = html;
}
function rigaLavoro(l) {
  return `<div class="st-riga st-click" data-lavoro="${esc(l.id)}"><div class="t"><b>#${esc(l.numero)} · ${esc([l.marca, l.modello].filter(Boolean).join(" ") || "Veicolo")} ${esc(l.targa || "")}</b>
    <small>${esc([l.cliente, l.descrizione].filter(Boolean).join(" · "))}</small></div>
    <div class="n"><span class="st-tag ${esc(l.stato)}">${esc(STATI[l.stato] || l.stato || "")}</span>${l.ore_in_corso ? ' <span class="st-tag urg">⏱</span>' : ""}<br><small>${eur2(l.totale)}</small></div></div>`;
}
async function tabOggi() {
  const [r, ag] = (await Promise.all([api("/api/studio/riepilogo"), api("/api/studio/agenda?giorno=oggi")])).map(x => x || {});
  const av = S.avvisi, app = L(ag.appuntamenti);
  /* comodo-primo-uso: tutto vuoto (primo giorno) = niente sei "0", ma cosa si può fare e da dove partire */
  const vuoto = !Number(r.lavori_aperti) && !Number(r.auto_in_vendita) && !L(r.appuntamenti_oggi).length && !app.length && !av.length;
  const lista = await daCompletare();
  const testa = guidaHtml();
  if (vuoto) return testa + benvenutoHtml(r) + lista;
  return testa + `<div class="st-card"><h2>Oggi${r.data ? ", " + esc(r.data) : ""}</h2><div class="st-num">
      <div><b>${L(r.appuntamenti_oggi).length}</b><small>appuntamenti</small></div>
      <div><b>${num(r.lavori_aperti)}</b><small>lavori aperti</small></div>
      <div><b>${L(r.lavori_pronti_da_avvisare).length}</b><small>pronti da consegnare</small></div>
      <div><b>${num(r.ricambi_sotto_scorta)}</b><small>ricambi sotto scorta</small></div>
      <div><b>${num(r.auto_in_vendita)}</b><small>auto in vendita</small></div>
      <div><b>${num(r.auto_ferme_oltre_60)}</b><small>ferme da 60+ giorni</small></div></div>
      <div class="st-azioni"><button class="st-btn" data-az="briefing">🔊 Riepilogo a voce</button><button class="st-btn leggero" data-az="accetta">+ Accettazione</button></div></div>
    <div class="st-card"><h2>Agenda di oggi</h2>${app.length ? app.map(rigaApp).join("")
      : vuotoBox("Niente in agenda oggi. Per fissare un appuntamento di' «Tagliando per Rossi domani alle 9», oppure:",
                 '<button class="st-btn leggero" data-az="nuovo-app">+ Appuntamento</button>')}</div>
    <div class="st-card"><h2>Avvisi</h2>${av.length ? av.map(a => { const x = a.dati || {}; return `<div class="st-riga"><div class="t"><b>${esc(a.titolo)}</b><small>${esc(a.testo || "")}</small></div>
      <div class="n">${linkOk(x.whatsapp) ? `<a class="st-btn pic wa" href="${sicuro(x.whatsapp)}" target="_blank" rel="noopener">WhatsApp</a>` : ""}
      ${linkOk(x.link) ? `<a class="st-btn pic leggero" href="${sicuro(x.link)}" target="_blank" rel="noopener">Apri</a>` : ""}
      <button class="st-btn pic leggero" data-letto="${esc(a.id)}">Visto</button></div></div>`; }).join("")
      : vuotoBox("Nessun avviso nuovo. Qui ti segnalo io promemoria, ricambi arrivati, clienti da richiamare e auto da guardare.")}</div>` + lista;
}

/* ---------- comodo-primo-uso: prima volta, guida breve, cose da collegare ---------- */
const telefono = () => !!(window.matchMedia && matchMedia("(max-width: 979px)").matches);
function vuotoBox(testo, bottoni) {
  return `<div class="st-vuoto-box"><p class="st-vuoto">${esc(testo)}</p>${bottoni ? `<div class="st-azioni">${bottoni}</div>` : ""}</div>`;
}
function benvenutoHtml(r) {
  const dove = telefono() ? "il cerchio in basso a destra" : "il cerchio qui a sinistra";
  return `<div class="st-card st-benv"><h2>Ciao${S.info && S.info.salone ? ", " + esc(S.info.salone) : ""}! Sono il tuo assistente</h2>
      <p>Parlami come a un collega: tocca ${dove} e di' cosa ti serve, oppure scrivilo. Prima di fare cose importanti ti chiedo sempre «Confermi?».</p>
      <p class="st-benv-sotto">Prova a toccare una frase:</p>
      <div class="st-esempi">${ESEMPI.map(([ic, f]) => `<button class="st-esempio" data-sugg="${esc(f)}"><span aria-hidden="true">${ic}</span>«${esc(f)}»</button>`).join("")}</div></div>
    <div class="st-card"><h2>Da dove parto?</h2>
      <div class="st-inizia">
        <button class="st-inizio" data-az="accetta"><span aria-hidden="true">📷</span><b>Arriva un'auto in officina</b><small>Foto al libretto: la scheda la compilo io</small></button>
        <button class="st-inizio" data-az="nuovo-app"><span aria-hidden="true">📅</span><b>Fisso un appuntamento</b><small>Ti ricordo io l'ora e scrivo al cliente</small></button>
        <button class="st-inizio" data-az="carica"><span aria-hidden="true">📦</span><b>Carico un ricambio</b><small>Ti avviso quando sta per finire</small></button>
      </div>${r && r.data ? `<p class="st-vuoto">Oggi è ${esc(r.data)}: niente in agenda e nessun avviso.</p>` : ""}</div>`;
}
/* guida: al massimo 3 passi, si salta, non torna più (memoria del browser; se non si può salvare, vale per questa visita) */
const GUIDA = [
  ["🎙️", "Parla o scrivi", () => `Tocca ${telefono() ? "il cerchio in basso a destra" : "il cerchio a sinistra"} e parla come con un collega. Se hai le mani sporche, attiva «Mani libere».`],
  ["🗂️", "Le sezioni", () => `In alto trovi Officina, Agenda, Magazzino, Stock e le altre${telefono() ? ": scorri col dito per vederle tutte" : ""}. Ogni sezione ti dice cosa fare quando è vuota.`],
  ["🔗", "Collega i tuoi strumenti", () => "WhatsApp, Gmail e le notifiche: li trovi qui sotto in «Da completare». Bastano pochi minuti, una volta sola."],
];
function guidaAttiva() { return !S.guidaVista && !mem.get("studio.benvenuto"); }
function guidaHtml() {
  document.body.classList.toggle("st-guida-orb", guidaAttiva() && !(S.guida > 0));
  if (!guidaAttiva()) return "";
  const i = Math.min(S.guida || 0, GUIDA.length - 1), [ic, tit, testo] = GUIDA[i], ultimo = i === GUIDA.length - 1;
  return `<div class="st-card st-guida" role="region" aria-label="Guida"><div class="st-guida-ic" aria-hidden="true">${ic}</div>
      <div class="st-guida-t"><small>Benvenuto in Studio · ${num(i + 1)} di ${num(GUIDA.length)}</small><h2>${esc(tit)}</h2><p>${esc(testo())}</p>
      <div class="st-azioni"><button class="st-btn" data-guida="${ultimo ? "fine" : "avanti"}">${ultimo ? "Ho capito" : "Avanti"}</button>
        ${ultimo ? "" : '<button class="st-btn leggero" data-guida="fine">Salta la guida</button>'}
        <span class="st-punti" aria-hidden="true">${GUIDA.map((_, k) => `<i class="${k === i ? "si" : ""}"></i>`).join("")}</span></div></div></div>`;
}
function passoGuida(cosa) {
  if (cosa === "avanti" && (S.guida || 0) < GUIDA.length - 1) S.guida = (S.guida || 0) + 1;
  else { S.guidaVista = true; mem.set("studio.benvenuto", 1); }
  const g = document.querySelector(".st-guida");                      /* subito, senza ricaricare la sezione */
  if (g) g.outerHTML = guidaHtml(); else return rendiTab();
  const nuovo = document.querySelector(".st-guida [data-guida]"); if (nuovo) nuovo.focus();
}
/* da completare: WhatsApp, Gmail, notifiche, estensione; stato preso dai moduli (se un modulo manca, la riga non c'è) */
async function daCompletare() {
  if (S.checklistVia || mem.get("studio.checklist_via")) return "";
  const c = S.collegamenti && Date.now() - S.collegamenti.t < 60000 ? S.collegamenti : null;
  const [posta, notif] = c ? [c.posta, c.notif] : await Promise.all([
    TABS.some(([k]) => k === "posta") ? api("/api/studio/posta/collegamenti").catch(() => null) : null,
    TABS.some(([k]) => k === "notifiche") ? api("/api/studio/notifiche").catch(() => null) : null]);
  if (!c) S.collegamenti = {t: Date.now(), posta, notif};
  const righe = [];
  if (posta) {
    righe.push({ic: "💬", nome: "WhatsApp aziendale", cosa: "I messaggi dei clienti arrivano qui, già letti e con la risposta pronta.",
                fatto: !!posta.whatsapp, tasto: '<button class="st-btn pic" data-vai="posta">Collega</button>'});
    if (posta.gmail_disponibile || posta.gmail)
      righe.push({ic: "✉️", nome: "Gmail", cosa: "Leggo io le email: preventivi, ricambi, appuntamenti.",
                  fatto: !!posta.gmail && posta.gmail.stato !== "errore", nota: posta.gmail && posta.gmail.stato === "errore" ? "Da ricollegare" : "",
                  tasto: `<button class="st-btn pic" data-posta-gmail>${posta.gmail ? "Ricollega" : "Collega"}</button>`});
  }
  if (notif && notif.configurate) {
    const qui = typeof Notification !== "undefined" && Notification.permission === "granted";
    righe.push({ic: "🔔", nome: "Notifiche sul telefono", cosa: "Promemoria e avvisi all'ora giusta, anche a schermo spento.",
                fatto: qui && L(notif.telefoni).length > 0, tasto: '<button class="st-btn pic" data-vai="notifiche">Attiva</button>'});
  }
  if (S.info && typeof S.info.estensione === "boolean")
    righe.push({ic: "🧩", nome: "Estensione per Chrome (sul computer)", cosa: "Aggiorna da sola i prezzi sui portali quando li cambi.",
                fatto: S.info.estensione, tasto: '<a class="st-btn pic" href="/gestionale" target="_blank" rel="noopener">Come si installa</a>'});
  if (!righe.length || righe.every(x => x.fatto)) return "";
  const fatti = righe.filter(x => x.fatto).length;
  return `<div class="st-card st-lista"><h2>Da completare <small>${num(fatti)} di ${num(righe.length)} fatti</small></h2>
    ${righe.map(x => `<div class="st-riga${x.fatto ? " fatto" : ""}"><span class="st-lista-ic" aria-hidden="true">${x.fatto ? "✓" : x.ic}</span>
      <div class="t"><b>${esc(x.nome)}</b><small>${esc(x.cosa)}</small></div>
      <div class="n">${x.fatto ? '<span class="st-tag verde">Fatto</span>' : (x.nota ? `<span class="st-tag urg">${esc(x.nota)}</span> ` : "") + x.tasto}</div></div>`).join("")}
    <div class="st-azioni"><button class="st-btn pic leggero" data-checklist-via>Lo faccio dopo: nascondi</button></div></div>`;
}
function rigaApp(a) {
  const ora = String(a.inizio || "").slice(11, 16);
  return `<div class="st-riga"><div class="t"><b>${ora ? esc(ora) + " · " : ""}${esc(a.titolo)}</b><small>${esc([a.cliente, [a.marca, a.modello, a.targa].filter(Boolean).join(" ")].filter(Boolean).join(" · "))}</small></div>
    <div class="n">${a.tipo ? `<span class="st-tag">${esc(a.tipo)}</span>` : ""}${a.fonte === "studio" ? ` <button class="st-btn pic leggero" data-app-fatto="${esc(a.id)}">Fatto</button>` : ""}</div></div>`;
}
async function tabOfficina() {
  const lav = L((await prendi("officina", "/api/studio/lavori")).lavori);
  return `<div class="st-card"><h2>Officina</h2><div class="st-azioni"><button class="st-btn" data-az="accetta">📷 Accettazione da libretto</button>
      <button class="st-btn leggero" data-az="nuovo-lavoro">+ Scheda</button></div>
      ${lav.length ? lav.map(rigaLavoro).join("") : vuotoBox("Nessun lavoro aperto. Quando arriva un'auto, tocca «Accettazione da libretto» e fai una foto al libretto: la scheda la compilo io. Oppure di' «Apri una scheda per la Panda di Rossi: tagliando».")}</div>`;
}
async function tabAgenda() {
  const d = await prendi("agenda", "/api/studio/agenda?giorno=oggi&giorni=7");
  const gruppi = {};
  L(d.appuntamenti).forEach(a => (gruppi[a.inizio ? String(a.inizio).slice(0, 10) : ""] ||= []).push(a));
  const giorni = Object.keys(gruppi).sort();
  const nome = g => { const x = new Date(g + "T12:00"); return isNaN(x) ? "Senza data" : x.toLocaleDateString("it-IT", {weekday: "long", day: "numeric", month: "long"}); };
  return `<div class="st-card"><h2>Prossimi 7 giorni</h2><div class="st-azioni"><button class="st-btn" data-az="nuovo-app">+ Appuntamento</button></div>
    ${giorni.length ? giorni.map(g => `<h3>${esc(nome(g))}</h3>${gruppi[g].map(rigaApp).join("")}`).join("")
      : vuotoBox("Agenda libera per 7 giorni. Tocca «+ Appuntamento» o di' «Fissa il tagliando di Rossi giovedì alle 9»: ti ricordo io l'ora e preparo il messaggio per il cliente.")}</div>`;
}
async function tabMagazzino() {
  const [m, o] = await Promise.all([prendi("magazzino", "/api/studio/magazzino"), api("/api/studio/ordini").then(x => x || {})]);
  const ric = L(m.ricambi), ord = L(o.ordini);
  return `<div class="st-card"><h2>Magazzino</h2>${ric.length ? `<p class="st-vuoto">Valore a costo ${eur(m.valore)} · ${num(m.sotto_scorta)} sotto scorta</p>` : ""}
      <div class="st-azioni"><button class="st-btn" data-az="carica">+ Carica ricambi</button>${ric.length ? `<button class="st-btn leggero" data-az="ordine-scorta">Ordina quelli sotto scorta</button>` : ""}
      <button class="st-btn leggero" data-az="ordine-schede">Ordina i ricambi delle schede</button></div>
      ${ric.length ? `<table class="st-tab"><tr><th>Ricambio</th><th class="n">Q.tà</th><th class="n">Costo</th><th class="n">Prezzo</th></tr>
      ${ric.map(r => `<tr><td>${esc(r.descrizione)}<br><small>${esc([r.codice, r.fornitore, r.ubicazione].filter(Boolean).join(" · "))}</small></td>
        <td class="n">${num(r.quantita)}${r.quantita <= r.scorta_min && r.scorta_min > 0 ? ' <span class="st-tag urg">!</span>' : ""}</td><td class="n">${eur2(r.costo)}</td><td class="n">${eur2(r.prezzo)}</td></tr>`).join("")}</table>`
        : vuotoBox("Nessun ricambio in magazzino. Tocca «+ Carica ricambi», oppure quando arrivano di' «Mi sono arrivati 4 filtri olio». Se metti la scorta minima, ti avviso io quando stanno per finire.")}</div>
    <div class="st-card"><h2>Ordini</h2>${ord.length ? ord.map(x => `<div class="st-riga"><div class="t"><b>Ordine ${esc(x.id)} · ${esc(x.fornitore || "fornitore da scegliere")}</b>
      <small>${L(x.righe).map(r => `${num(r.quantita)}× ${esc(r.descrizione)}`).join(", ")}</small></div>
      <div class="n"><span class="st-tag">${esc(x.stato)}</span> ${x.stato === "bozza" ? `<button class="st-btn pic" data-ord-invia="${esc(x.id)}">Invia</button>` : ""}
      ${x.stato === "inviato" ? `<button class="st-btn pic ok" data-ord-arr="${esc(x.id)}">Arrivato</button>` : ""}</div></div>`).join("")
      : vuotoBox("Nessun ordine. Quando un ricambio sta per finire o serve a una scheda, preparo io l'ordine: tu lo mandi al fornitore con un tocco su WhatsApp o email.")}</div>`;
}
/* 12/12: prezzo sui portali dopo un cambio: "aggiornato da solo" / "si aggiorna da solo" / "da fare a mano" con il link */
function portaliPrezzo(lista) {
  lista = L(lista);
  if (!lista.length) return "";
  return `<div class="st-portali">${lista.map(p => p.stato === "a_mano" && linkOk(p.apri)
    ? `<a class="st-tag urg" href="${sicuro(p.apri)}" target="_blank" rel="noopener" title="${esc(p.testo)}">${esc(p.nome)}: a mano</a>`
    : `<span class="st-tag" title="${esc(p.testo)}">${esc(p.nome)}: ${p.stato === "aggiornato" ? "aggiornato da solo" : p.stato === "manuale" ? "aggiornato a mano" : "si aggiorna da solo"}</span>`).join(" ")}</div>`;
}
async function tabStock() {
  const d = await prendi("stock", "/api/studio/stock");
  const auto = L(d.auto);
  if (!auto.length && !Number(d.totale)) return `<div class="st-card"><h2>Stock</h2>${vuotoBox("Nessuna auto in vendita. Le auto si caricano dal gestionale (foto, prezzo, annunci sui portali): qui poi le vedi con i giorni in stock e il margine, e puoi dire «Abbassa le auto ferme da 60 giorni».",
      '<a class="st-btn" href="/gestionale" target="_blank" rel="noopener">+ Carica un\'auto nel gestionale</a>')}</div>`;
  return `<div class="st-card"><h2>Stock</h2><div class="st-num"><div><b>${num(d.totale ?? auto.length)}</b><small>auto in vendita</small></div>
      <div><b>${eur(d.valore_vendita)}</b><small>valore a listino</small></div><div><b>${num(d.ferme_oltre_60)}</b><small>ferme da 60+ giorni</small></div></div>
    ${auto.length ? `<table class="st-tab"><tr><th>Auto</th><th class="n">Giorni</th><th class="n">Prezzo</th><th class="n">Margine</th></tr>
    ${auto.map(a => `<tr><td>${esc(a.marca)} ${esc(a.modello)} <small>${esc(a.anno || "")} · ${num(a.km)} km</small>${portaliPrezzo(a.portali)}</td>
      <td class="n">${a.giorni > 60 ? `<span class="st-tag urg">${num(a.giorni)}</span>` : num(a.giorni)}</td><td class="n">${eur(a.prezzo)}</td>
      <td class="n">${eur(a.margine_previsto)}</td></tr>`).join("")}</table>` : '<p class="st-vuoto">Nessuna auto in vendita.</p>'}
    <p class="st-vuoto">Per cambiare un prezzo o segnare venduta un'auto, dillo all'assistente (ti chiede conferma) o usa il <a href="/gestionale">gestionale</a>.</p></div>`;
}
async function tabGermania() {
  const d = S.dati.germania || {};
  const auto = L(d.auto);
  const f = mem.get("studio.de") || {};
  const sel = (nome, et, ops) => `<label class="st-campo">${et}<select name="${nome}"><option value="">tutti</option>${ops.map(([v, t]) =>
    `<option value="${v}" ${f[nome] === v ? "selected" : ""}>${t}</option>`).join("")}</select></label>`;
  return `<div class="st-card"><h2>Germania</h2><form class="st-form" id="st-de-form">
      ${campo("marca", "Marca", f.marca)}${campo("modello", "Modello", f.modello)}${campo("anno_min", "Anno da", f.anno_min, "number")}
      ${campo("km_max", "Km max", f.km_max, "number")}${campo("prezzo_max", "Prezzo max €", f.prezzo_max, "number")}
      ${sel("carburante", "Carburante", ["benzina", "diesel", "ibrida", "elettrica", "gpl", "metano"].map(c => [c, c]))}
      ${sel("cambio", "Cambio", [["manuale", "manuale"], ["automatico", "automatico"]])}
      ${sel("venditori", "Venditori", [["P", "privati"], ["D", "commercianti"]])}
      <div class="st-campo largo st-tasti"><button class="st-btn" type="submit">Cerca in Germania</button><button class="st-btn leggero" type="button" data-az="caccia-de">Avvisami quando esce</button></div></form>
      ${d.errore ? `<p class="st-tag urg">${esc(d.errore)}</p>` : ""}</div>
    <div class="st-de">${auto.map(a => `<article>${a.foto && linkOk(a.foto) ? `<img src="${sicuro(a.foto)}" alt="" loading="lazy">` : ""}<div class="c">
      <b>${esc(a.titolo)}</b><small>${esc([a.anno, a.km != null ? num(a.km) + " km" : "", a.citta, a.venditore].filter(Boolean).join(" · "))}</small>
      <span>In Germania <b>${eur(a.prezzo_germania)}</b> + import ${eur((a.costi_import || {}).totale)}</span>
      <span>In Italia vale ${eur(a.prezzo_italia)}</span>
      ${a.guadagno != null ? `<span class="g ${a.guadagno < 0 ? "neg" : ""}">${a.guadagno >= 0 ? "+" : ""}${eur(a.guadagno)}</span>` : "<small>Valore in Italia non calcolabile</small>"}
      ${a.iva_esposta ? '<small class="st-tag">IVA esposta: per un salone si compra netto</small>' : ""}
      ${linkOk(a.link) ? `<a class="st-btn pic leggero" href="${sicuro(a.link)}" target="_blank" rel="noopener">Apri l'annuncio</a>` : ""}</div></article>`).join("")
      || (d.trovate === 0 ? vuotoBox("Nessuna auto trovata con questi filtri: prova ad alzare il prezzo o i km, o togli il modello.")
        : vuotoBox("Scrivi marca e modello e tocca «Cerca in Germania»: per ogni auto ti faccio il conto dell'import e di quanto ci guadagni in Italia. Oppure di' «Cercami una Golf in Germania sotto 15.000»."))}</div>`;
}
function campo(nome, et, val, tipo = "text", largo) {
  return `<label class="st-campo ${largo ? "largo" : ""}">${et}<input name="${nome}" type="${tipo}" value="${esc(val ?? "")}" ${tipo === "number" ? 'inputmode="decimal" step="any"' : ""}></label>`;
}
async function tabConti() {
  const per = mem.get("studio.periodo") || "mese";
  const c = (await api("/api/studio/conti?periodo=" + encodeURIComponent(per))) || {};
  const chip = `<div class="st-azioni">${[["oggi", "Oggi"], ["settimana", "Settimana"], ["mese", "Mese"], ["mese_scorso", "Mese scorso"], ["anno", "Anno"]]
      .map(([k, l]) => `<button class="st-chip" data-periodo="${k}" aria-pressed="${k === per}">${l}</button>`).join("")}</div>`;
  /* comodo-primo-uso: niente da contare = una frase che spiega, non dieci "0 €" */
  if (!Number(c.auto_vendute) && !Number(c.officina_lavori_chiusi) && !Number(c.lavori_aperti) && !Number(c.stock_in_vendita)
      && !Number(c.incasso_auto) && !Number(c.officina_imponibile) && !Number(c.ore_lavorate))
    return `<div class="st-card"><h2>Conti ${esc(c.periodo || "")}</h2>${chip}${vuotoBox("Ancora niente da contare in questo periodo. I conti si fanno da soli: quando vendi un'auto o chiudi un lavoro in officina, li trovi qui. Puoi anche chiedere «Com'è andato il mese?».")}</div>`;
  return `<div class="st-card"><h2>Conti ${esc(c.periodo || "")}</h2>${chip}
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
  const d = (await api("/api/studio/lavori/" + encodeURIComponent(id))) || {};
  const l = d.lavoro || {}, v = d.veicolo || {}, c = d.cliente || {}, lid = esc(l.id ?? id);
  const ops = L(((S.info || {}).impostazioni || {}).operatori).map(o => typeof o === "string" ? o : (o && o.nome) || "").filter(Boolean);
  const corpo = `<p><b>${esc([v.marca, v.modello, v.targa].filter(Boolean).join(" ") || "Veicolo")}</b>${c.nome ? " · " + esc(c.nome) : ""} ${c.telefono ? "· ✆" : ""}<br>
      ${esc(l.descrizione || "")}<br><span class="st-tag ${esc(l.stato)}">${esc(STATI[l.stato] || l.stato || "")}</span> · ore ${dec(d.ore ?? 0)}</p>
    <table class="st-tab"><tr><th>Riga</th><th class="n">Q.tà</th><th class="n">Prezzo</th><th></th></tr>
      ${L(d.righe).map(r => `<tr><td>${esc(r.descrizione)}${r.stato && r.stato !== "ok" ? ` <span class="st-tag urg">${esc(String(r.stato).replace("_", " "))}</span>` : ""}</td>
        <td class="n">${dec(r.quantita)}</td><td class="n">${eur2(r.prezzo_unit)}</td><td class="n">${r.id && l.stato !== "fatturato" ? `<button class="st-btn pic leggero" data-riga-via="${esc(r.id)}" data-lav="${lid}" aria-label="Togli la riga">✕</button>` : ""}</td></tr>`).join("")}
      <tr><td colspan="2"><b>Imponibile</b></td><td class="n">${eur2(d.imponibile)}</td><td></td></tr>
      <tr><td colspan="2">IVA ${num(d.aliquota_iva)}%</td><td class="n">${eur2(d.iva)}</td><td></td></tr>
      <tr><td colspan="2"><b>Totale</b></td><td class="n"><b>${eur2(d.totale)}</b></td><td></td></tr></table>
    ${l.stato !== "fatturato" ? `<form class="st-form" id="st-riga-form" data-lav="${lid}">
      <label class="st-campo">Tipo<select name="tipo"><option value="ricambio">Ricambio</option><option value="manodopera">Manodopera (ore)</option><option value="altro">Altro</option></select></label>
      ${campo("descrizione", "Descrizione")}${campo("codice", "Codice")}${campo("quantita", "Quantità", 1, "number")}${campo("prezzo", "Prezzo € (IVA escl.)", "", "number")}
      ${campo("costo", "Costo €", "", "number")}<div class="st-campo"><span>&nbsp;</span><button class="st-btn" type="submit">Aggiungi</button></div></form>` : ""}
    <div class="st-azioni">
      ${l.stato !== "fatturato" ? `<select id="st-op" class="st-chip" aria-label="Operatore">${["", ...ops].map(o => `<option value="${esc(o)}">${o ? esc(o) : "Operatore"}</option>`).join("")}</select>
      <button class="st-btn leggero" data-ore="inizia" data-lav="${lid}">▶ Inizia ore</button><button class="st-btn leggero" data-ore="ferma" data-lav="${lid}">■ Ferma ore</button>` : ""}
      ${["in_lavorazione", "attesa_ricambi", "pronto", "consegnato"].filter(s => s !== l.stato && l.stato !== "fatturato").map(s => `<button class="st-btn leggero" data-stato="${s}" data-lav="${lid}">${STATI[s]}</button>`).join("")}
      <button class="st-btn leggero" data-msg="${lid}">Messaggio al cliente</button>
      ${l.stato === "fatturato" ? `<button class="st-btn" data-scarica="/api/studio/lavori/${encodeURIComponent(l.id)}/fattura.xml">Scarica fattura ${esc(l.fattura_numero)}/${esc(l.fattura_anno)}</button>`
        : `<button class="st-btn" data-fattura="${lid}">Fattura</button>`}</div><div id="st-lav-out" role="status"></div>`;
  finestra(`Scheda #${l.numero ?? ""}`, corpo);
}
function finestraAccetta() {
  finestra("Accettazione", `<p>Fai una foto al libretto (o alla targa): leggo io i dati.</p>
    <div class="st-azioni"><label class="st-btn">📷 Foto del libretto<input type="file" accept="image/*" capture="environment" id="st-libretto" hidden></label></div>
    <form class="st-form" id="st-acc-form">${campo("targa", "Targa")}${campo("marca", "Marca")}${campo("modello", "Modello")}${campo("anno", "Anno", "", "number")}
      ${campo("intestatario", "Cliente")}${campo("telefono", "Telefono", "", "tel")}${campo("km", "Km", "", "number")}
      ${campo("descrizione", "Lavoro da fare", "", "text", true)}${campo("quando", "Appuntamento (facoltativo)", "", "datetime-local")}
      <div class="st-campo largo"><button class="st-btn" type="submit">Apri la scheda</button></div></form><div id="st-acc-out"></div>`);
}
/* foto del telefono (anche 10 MB) -> JPEG di 1600 px: parte in fretta anche con poco campo */
async function fotoLeggera(file) {
  try {
    const img = await createImageBitmap(file);
    const k = Math.min(1, 1600 / Math.max(img.width, img.height));
    const c = document.createElement("canvas"); c.width = Math.max(1, Math.round(img.width * k)); c.height = Math.max(1, Math.round(img.height * k));
    c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
    const u = c.toDataURL("image/jpeg", 0.85);
    if (u.startsWith("data:image/jpeg")) return u;
  } catch (e) {}
  return new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = rej; r.readAsDataURL(file); });
}
async function leggiLibretto(file) {
  const out = $("st-acc-out"); if (!out) return;
  out.textContent = "Leggo il libretto…";
  try {
    const dataUrl = await fotoLeggera(file);
    const d = ((await api("/api/studio/libretto", {body: {foto: dataUrl}})) || {}).dati || {};
    S.libretto = d;
    const f = $("st-acc-form");
    if (f) for (const k of ["targa", "marca", "modello", "anno", "intestatario", "km"]) if (d[k] != null && d[k] !== "" && f.elements[k]) f.elements[k].value = d[k];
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
/* link pronti per il cliente o il fornitore; "messaggio_cliente" può essere già il link WhatsApp (appuntamenti) */
function mostraLinks(el, out) {
  if (!el || !out) return;
  const links = [], avvisi = [];
  (function visita(x) { if (x && typeof x === "object") for (const [k, v] of Object.entries(x)) {
    if ((k === "whatsapp" || k === "email" || k === "messaggio_cliente") && typeof v === "string" && v)
      links.push({tipo: k === "email" || /^mailto:/i.test(v) ? "email" : "whatsapp", url: v});
    else if (k === "manca" && typeof v === "string" && v) avvisi.push(v);
    else visita(v); } })(out);
  el.innerHTML = (out.attenzione ? `<p class="st-tag urg">${esc(out.attenzione)}</p>` : "") + (out.motivo ? `<p>${esc(out.motivo)}</p>` : "")
    + avvisi.map(m => `<p class="st-vuoto">${esc(m.charAt(0).toUpperCase() + m.slice(1))}.</p>`).join("") + linkHtml(links);
}

/* ---------- eventi ---------- */
document.addEventListener("click", async e => {
  if (e.target.id === "st-dlg") return chiudi();                      /* tocco fuori dalla finestra */
  const t = e.target.closest("button, [data-lavoro], [data-tab]");
  if (!t) return;
  /* un tasto alla volta: con i guanti o le mani sporche il doppio tocco è facile (due fatture, due ordini…) */
  const blocca = t.tagName === "BUTTON" && !(t.type === "submit" && t.form) && !t.dataset.tab && !("chiudi" in t.dataset);
  if (blocca) t.disabled = true;
  try { await clic(t); } catch (err) { toast(umano(err)); }
  finally { if (blocca) t.disabled = false; }
});
async function clic(t) {
  const ds = t.dataset;
  if (ds.tab) { S.tab = ds.tab; mem.set("studio.tab", S.tab); return rendiTab(); }
  if ("chiudi" in ds) return chiudi();
  if (ds.conferma) return decidi(ds.conferma, true);
  if (ds.annulla) return decidi(ds.annulla, false);
  if (ds.scarica) return scarica(ds.scarica, "fattura.xml");
  if (ds.sugg) { if ($("st-jarvis")) $("st-jarvis").classList.add("aperto"); return chiedi(ds.sugg); }
  if ("riprova" in ds) return rendiTab();
  if (ds.guida) return passoGuida(ds.guida);
  if (ds.vai) { S.tab = tabValida(ds.vai); mem.set("studio.tab", S.tab); window.scrollTo(0, 0); return rendiTab(); }
  if ("checklistVia" in ds) { mem.set("studio.checklist_via", 1); S.checklistVia = true; return rendiTab(); }
  if (ds.lavoro) return apriLavoro(ds.lavoro);
  if (ds.letto) return segnaLetti([Number(ds.letto)]);
  if (ds.periodo) { mem.set("studio.periodo", ds.periodo); return rendiTab(); }
  const id = x => encodeURIComponent(x);
  if (ds.appFatto) { await api("/api/studio/agenda", {body: {id: Number(ds.appFatto), fatto: true}}); delete S.dati.agenda; return rendiTab(); }
  if (ds.ordInvia) { const o = (await api(`/api/studio/ordini/${id(ds.ordInvia)}/invia`, {method: "POST", body: {}})) || {};
    if (o.ok === false) { toast(o.motivo || "Ordine non inviato"); delete S.dati.magazzino; return rendiTab(); }   /* q7/q3 */
    const ln = linkHtml([{tipo: "whatsapp", url: o.whatsapp}, {tipo: "email", url: o.email}]);
    finestra("Ordine pronto", `<p style="white-space:pre-wrap;overflow-wrap:anywhere">${esc(o.testo)}</p>${ln || "<p>Il fornitore non ha telefono o email nelle impostazioni: copia il testo.</p>"}`);
    delete S.dati.magazzino; return rendiTab(); }
  if (ds.ordArr) { const o = (await api(`/api/studio/ordini/${id(ds.ordArr)}/arrivato`, {method: "POST", body: {}})) || {};
    const sb = L(o.schede_sbloccate);
    toast(o.ok === false ? (o.motivo || "Già arrivato") : sb.length ? `Arrivato: sbloccate le schede ${sb.join(", ")}` : "Arrivato e caricato"); S.dati = {}; return rendiTab(); }
  if (ds.rigaVia) { await api("/api/studio/righe/" + id(ds.rigaVia), {method: "DELETE"}); delete S.dati.officina; return apriLavoro(ds.lav); }
  if (ds.ore) { const op = ($("st-op") || {}).value || ""; const o = (await api(`/api/studio/lavori/${id(ds.lav)}/ore/${ds.ore}`, {body: {operatore: op}})) || {};
    toast(ds.ore === "inizia" ? "Ore partite" : (o.ok ? `Fermate: ${dec(o.ore)} h` : "Nessun lavoro in corso")); delete S.dati.officina; return apriLavoro(ds.lav); }
  if (ds.stato) { const o = (await api(`/api/studio/lavori/${id(ds.lav)}/stato`, {body: {stato: ds.stato}})) || {}; delete S.dati.officina; await apriLavoro(ds.lav);
    if (o.messaggio_cliente) mostraLinks($("st-lav-out"), o.messaggio_cliente); rendiTab(); return; }
  if (ds.msg) { const o = await api(`/api/studio/lavori/${id(ds.msg)}/messaggio`, {body: {}}); return mostraLinks($("st-lav-out"), o); }
  /* fattura: il tasto chiede e basta; emette solo "Sì, emetti" (un doppio tocco non fattura per sbaglio) */
  if (ds.fattura) { const box = $("st-lav-out");
    if (box) box.innerHTML = `<p>Emetto la fattura elettronica? <button class="st-btn ok pic" data-fattura-si="${esc(ds.fattura)}">Sì, emetti</button></p>`; return; }
  if (ds.fatturaSi) {
    const box = $("st-lav-out");
    let o;
    try { o = (await api(`/api/studio/lavori/${id(ds.fatturaSi)}/fattura`, {body: {}})) || {}; }
    catch (err) { if (box) box.innerHTML = `<p>${esc(err.message)}</p>`; throw err; }
    if (!o.ok) { if (box) box.innerHTML = `<p>${esc(o.motivo || "Fattura non emessa")}</p>`; return; }
    toast(`Fattura ${o.numero || ""} emessa`); delete S.dati.officina; return apriLavoro(ds.fatturaSi);
  }
  if (ds.az === "briefing") return briefing(true);
  if (ds.az === "accetta" || ds.az === "nuovo-lavoro") return finestraAccetta();
  if (ds.az === "nuovo-app") return finestraAppuntamento();
  if (ds.az === "carica") return finestraCarica();
  if (ds.az === "ordine-scorta" || ds.az === "ordine-schede") {
    const o = (await api("/api/studio/ordini", {body: ds.az === "ordine-scorta" ? {sotto_scorta: true} : {}})) || {};
    toast(o.ok ? `Bozza d'ordine ${o.ordine_id} pronta` : (o.motivo || "Ordine non preparato")); delete S.dati.magazzino; return rendiTab();
  }
  if (ds.az === "caccia-de") { const f = datiForm($("st-de-form")); if (!f.marca) return toast("Scrivi almeno la marca");
    const o = (await api("/api/studio/cacce", {body: {...f, paese: "DE"}})) || {}; return toast(o.ok ? "Ti avviso quando esce" : (o.errore || "Non salvata")); }
  if (t.id === "st-avvisi-btn") { S.tab = "oggi"; mem.set("studio.tab", S.tab); return rendiTab(); }
}
document.addEventListener("submit", async e => {
  const f = e.target; e.preventDefault();
  if (f.id === "st-scrivi") {
    if (S.occupato) return toast("Aspetta la risposta di prima");
    const v = $("st-testo").value; $("st-testo").value = ""; return chiedi(v);
  }
  if (f.dataset.invio) return;                                        /* già in viaggio: niente doppioni */
  const tasti = [...f.querySelectorAll("button[type=submit]")];
  f.dataset.invio = "1"; tasti.forEach(b => b.disabled = true);
  try { await invia(f); } catch (err) { toast(umano(err)); }
  finally { delete f.dataset.invio; tasti.forEach(b => b.disabled = false); }
});
async function invia(f) {
  if (f.id === "st-de-form") {
    const a = datiForm(f); mem.set("studio.de", a);
    const box = $("st-pannello") && $("st-pannello").querySelector(".st-de");
    if (box) box.innerHTML = '<p class="st-vuoto">Cerco in Germania e faccio i conti…</p>';
    try { S.dati.germania = (await api("/api/studio/germania", {body: {...a, limite: 24}})) || {}; }
    catch (err) { S.dati.germania = {errore: err.message}; }
    return rendiTab();
  }
  if (f.id === "st-riga-form") { await api(`/api/studio/lavori/${encodeURIComponent(f.dataset.lav)}/righe`, {body: datiForm(f)}); delete S.dati.officina; return apriLavoro(f.dataset.lav); }
  if (f.id === "st-acc-form") {
    const a = datiForm(f); const d = {...(S.libretto || {}), ...a};
    const o = (await api("/api/studio/accetta", {body: {dati: d, cliente: a.intestatario, telefono: a.telefono, km: a.km, descrizione: a.descrizione,
                                                         quando: a.quando ? a.quando.replace("T", " ") : undefined}})) || {};
    S.libretto = null; S.dati = {};
    if (o.lavoro && o.lavoro.id != null) { await apriLavoro(o.lavoro.id); if (o.appuntamento) mostraLinks($("st-lav-out"), o.appuntamento); } else chiudi();
    toast(o.lavoro ? "Scheda aperta" : "Cliente e veicolo salvati"); return rendiTab();
  }
  if (f.id === "st-app-form") { const a = datiForm(f); if (a.quando) a.quando = a.quando.replace("T", " ");
    const o = (await api("/api/studio/agenda", {body: a})) || {}; mostraLinks($("st-app-out"), o); delete S.dati.agenda; rendiTab(); return toast("Appuntamento fissato"); }
  if (f.id === "st-car-form") { await api("/api/studio/magazzino", {body: datiForm(f)}); chiudi(); delete S.dati.magazzino; toast("Caricato"); return rendiTab(); }
}
document.addEventListener("change", e => {
  if (e.target.id === "st-libretto" && e.target.files[0]) { leggiLibretto(e.target.files[0]); e.target.value = ""; }
  if (e.target.id === "st-libere") maniLibere(e.target.checked);
  if (e.target.id === "st-parola") { S.parola = e.target.checked; mem.set("studio.parola", S.parola); }
});

/* ---------- avvio ---------- */
async function avvio() {
  if (!S.token) return mostraLogin();
  $("st-orb").addEventListener("click", tocco);
  $("st-fab").addEventListener("click", () => { if ($("st-jarvis")) $("st-jarvis").classList.add("aperto"); tocco(); });
  $("st-jarvis-chiudi").addEventListener("click", () => $("st-jarvis").classList.remove("aperto"));
  $("st-sugg").innerHTML = SUGG.map(s => `<button class="st-chip" data-sugg="${esc(s)}">${esc(s)}</button>`).join("");
  $("st-parola").checked = S.parola;
  try { S.info = (await api("/api/studio/info")) || {}; }
  catch (e) {
    if (S.fuori) return;
    const m = document.querySelector(".st-main"); if ($("st-fab")) $("st-fab").hidden = true;
    if (m) m.innerHTML = `<div class="st-card st-login"><h2>Studio</h2><p>${esc(e.message)}</p><a class="st-btn" href="/">Torna al sito</a></div>`;
    return;
  }
  $("st-salone").textContent = S.info.salone || "";
  S.tab = tabValida(mem.get("studio.tab"));                            /* ora ci sono anche le schede dei moduli */
  S.voceServer = !!S.info.voce;
  if (!S.info.ai) bolla("L'assistente non è ancora attivo: le sezioni funzionano già.", "lui");
  rendiTab();
  await leggiAvvisi(true);
  const oggi = new Date().toISOString().slice(0, 10);
  if (mem.get("studio.briefing") !== oggi && new Date().getHours() >= 7) { mem.set("studio.briefing", oggi); briefing(false); }
  S.giro = setInterval(() => leggiAvvisi(false), 60000);
  document.addEventListener("keydown", e => { if (e.code === "Space" && e.target === document.body) { e.preventDefault(); tocco(); } });
}
window.Studio = {api, esc, eur, eur2, num, toast, finestra, chiudi, bolla, parla, chiedi, rendiTab, registraTab, linkHtml, mem, S, $};
avvio();
