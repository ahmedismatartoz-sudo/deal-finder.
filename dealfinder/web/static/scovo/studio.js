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
const linkOk = u => /^(https?:\/\/|mailto:|tel:|\/(?![\/\\]))/i.test(String(u ?? "").trim());  /* ondata4-sicurezza: anche "/\\sito.it" (il browser lo apre come //sito.it) */
const sicuro = u => { const t = String(u ?? "").trim(); return /^(https?:\/\/|mailto:|tel:|\/(?![\/\\]))/i.test(t) ? esc(t) : "#"; };  /* ondata4-sicurezza: anche "/\\sito.it" (il browser lo apre come //sito.it) */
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
           voceServer: true, libere: mem.get("studio.ascolto") !== "tocco", parola: !!mem.get("studio.parola"), audio: null, dati: {}, fuori: false};
/* comodo-jarvis-presente: c'è sempre, come una persona. Ascolto sempre acceso appena si apre (il premi-e-parla resta come
   riserva, togliendo «Ti ascolto sempre»); "finestra" = per un po' dopo che ha parlato (o dopo un saluto o un tocco)
   ogni frase è per lui; fuori dalla finestra serve «Jarvis» (o un saluto), così le chiacchiere dell'officina non partono. */
const J = {attivo: false, finestra: 0, detto: "", dettoFine: 0, pausaVoce: false, fermatoPerVoce: false, sordo: false, errori: 0,
           audioOk: null, audioBloccato: false, au: null, proposta: null, giornataIl: 0, giornataAlTocco: false, partito: false};
const IOS = /iP(hone|ad|od)/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
const aperta = () => Date.now() < J.finestra;
const attesa = () => !S.libere ? "Tocca o tieni premuto e parla"
  : !J.attivo ? (J.sordo ? "Tocca il cerchio e parla" : "Tocca o tieni premuto e parla")
  : aperta() ? "Ti ascolto…" : "Ti ascolto sempre · di' «Jarvis» o «buongiorno»";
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
  if (window.StudioScene && (path === "/api/studio/chiedi" || path.startsWith("/api/studio/azioni/"))) headers["X-Studio-Scene"] = "1";
  if (!opts.raw) headers["Content-Type"] = "application/json";
  if (S.token) headers.Authorization = "Bearer " + S.token;
  let res;
  /* ondata4-telefoni: con la rete lenta (officina, cantina, 2G) la richiesta non resta appesa per sempre: dopo un tempo
     largo si ferma e lo dice («La connessione è lenta»); x.rete = errore di rete (quello scritto non va perso) */
  const ctrl = typeof AbortController === "function" ? new AbortController() : null;
  /* letture 1 minuto; invii (foto, voce, assistente, ricerche lunghe) 3 minuti: l'IA del server può metterci un po' */
  const lim = opts.tempo || (opts.raw || opts.body || (opts.method && opts.method !== "GET") || /^\/api\/studio\/(chiedi|germania|trascrivi)/.test(path) ? 180000 : 60000);
  const tLim = ctrl ? setTimeout(() => ctrl.abort(), lim) : 0;
  try {
    res = await fetch(path, {method: opts.method || (opts.body ? "POST" : "GET"), headers, signal: ctrl ? ctrl.signal : undefined,
                             body: opts.raw ? opts.raw : (opts.body ? JSON.stringify(opts.body) : undefined)});
  } catch (e) {
    const x = new Error(e && e.name === "AbortError" ? "La connessione è lenta: riprova tra poco"
      : navigator.onLine === false ? "Sei senza connessione: riprova quando torna la rete" : "Il server non risponde, riprova");
    x.umano = true; x.rete = true; throw x;
  } finally { clearTimeout(tLim); }
  const nuovo = res.headers.get("X-Scovo-Token");
  if (nuovo && S.token) { S.token = nuovo; mem.set("token", nuovo); }
  if (opts.blob && res.ok) return res.blob();
  let data = null;
  try { data = await res.json(); } catch (e) {}
  if (res.status === 401) { mostraLogin(data && (data.error || data.errore)); const e = new Error("Accesso scaduto: entra di nuovo"); e.status = 401; e.umano = true; throw e; }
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
/* comodo-aspetto: tipo "errore" (rosso, con ✕) o "ok" (verde, con ✓): si capisce anche senza leggere; si chiude toccandolo */
function toast(msg, tipo) {
  const el = $("st-toast"); el.textContent = msg; el.dataset.tipo = tipo || ""; el.hidden = false;
  el.setAttribute("role", tipo === "errore" ? "alert" : "status");
  clearTimeout(toastT); toastT = setTimeout(() => el.hidden = true, tipo === "errore" ? 6500 : 4500);
}
async function scarica(path, nome) {
  try {
    const blob = await api(path, {blob: true});
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = nome;
    document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  } catch (e) { toast(umano(e), "errore"); }
}

/* ondata4-giornata: il perché arriva dal server («Sei entrato da un altro dispositivo...»): prima il meccanico che entrava
   sul suo telefono buttava fuori il titolare con un generico «Entra in Studio», senza capire cos'era successo */
function mostraLogin(perche) {
  window.StudioScene?.close();
  S.token = null; S.fuori = true;
  clearInterval(S.giro); clearInterval(V.timer); fermaParlato(); chiudi();
  if ($("st-fab")) $("st-fab").hidden = true;
  /* unione ondata 4: alla riapertura partono più richieste insieme; la prima dice il perché vero («Sei entrato da un
     altro dispositivo...»), le altre (già senza accesso) solo «Accesso richiesto»: il perché vero resta, il generico no */
  const q = typeof perche === "string" && perche.trim().length <= 200 && !TECNICO.test(perche) && !/^accesso (richiesto|scaduto)\b/i.test(perche.trim()) ? perche.trim() : "";
  const p = q || S.perche || "";
  S.perche = p;
  const m = document.querySelector(".st-main");
  /* ondata4-telefoni: dopo l'accesso il sito riporta qui da solo (anche nell'app sulla schermata Home, dove non c'è la
     barra dell'indirizzo); quello che si stava scrivendo resta salvato nel telefono (bozze) */
  try { localStorage.setItem("scovo.torna", JSON.stringify({u: "/studio", t: Date.now()})); } catch (e) {}
  if (m) m.innerHTML = `<div class="st-card st-login"><h2>Entra in Studio</h2>
    ${p ? `<p class="st-login-perche"><b>${esc(p)}</b></p>` : ""}<p>Accedi con il tuo account: poi ti riporto qui da solo. Quello che stavi scrivendo resta salvato.</p><a class="st-btn" href="/#/entra">Entra</a></div>`;
}

/* ---------- chat ---------- */
function inChat(el) { const c = $("st-chat"); if (c) { c.appendChild(el); c.scrollTop = c.scrollHeight; } return el; }
function bolla(testo, chi) {
  const d = document.createElement("div");
  d.className = "st-msg " + chi; d.textContent = testo ?? "";
  return inChat(d);
}
function linkHtml(links) {
  links = L(links).filter(l => l && l.tipo !== "foto" && linkOk(l.url));   /* 14/12: le foto le mostra la chat grande */
  if (!links.length) return "";
  return `<div class="st-links">${links.map(l => l.tipo === "scarica"
    ? `<button class="st-btn pic leggero" data-scarica="${sicuro(l.url)}">Scarica fattura</button>`
    : `<a class="st-btn pic ${l.tipo === "whatsapp" ? "wa" : "leggero"}" href="${sicuro(l.url)}" target="_blank" rel="noopener">${l.tipo === "whatsapp" ? "Manda su WhatsApp" : l.tipo === "apri" ? `Aggiorna a mano su ${esc(l.testo || "portale")}` : l.tipo === "vai" ? esc(l.testo || "Apri") : "Manda email"}</a>`).join("")}</div>`;
}
function mostraRisposta(out, token) {
  out = out || {};
  let scena = null;
  if (token != null && window.StudioScene) {
    try { scena = window.StudioScene.present(out, token, perVoce(out.risposta), linkHtml(out.link)); }
    catch (e) { window.StudioScene.close(); }
  }
  const d = bolla(out.risposta || "", "lui");
  if (L(out.link).length) d.insertAdjacentHTML("beforeend", linkHtml(out.link));
  // azioni chiuse (confermate a voce, annullate o scadute): via i tasti "Sì, fallo" rimasti sullo schermo (q6)
  if (out.esito && L(out.esito.passi).length) L(out.azioni_chiuse).forEach(id => { const c = st3Piano(id); if (c) c.fine(out); });   /* ondata3: «sì» detto a voce */
  L(out.azioni_chiuse).forEach(id => { document.querySelectorAll(`[data-azione="${id}"]`).forEach(x => x.remove()); if (S.azione && S.azione.id === id) S.azione = null; });
  if (L(out.azioni_chiuse).length) document.dispatchEvent(new CustomEvent("studio-azioni-chiuse", {detail: out.azioni_chiuse}));
  if (out.azione) { document.querySelectorAll(".st-azione").forEach(x => x.remove()); mostraAzione(out.azione); }
  if (L(out.germania).length) { S.dati.germania = {auto: out.germania}; if (S.tab === "germania") rendiTab(); else toast("Auto tedesche nella sezione Germania"); }
  const sch = {...out.schermo};
  if (scena?.handledCars) { delete sch.auto; delete sch.auto_aperta; }
  if (scena?.handledTrade) delete sch.permuta;
  if (scena?.handledReports) delete sch.riquadri;
  if (!scena?.stale) mostraSchermo(sch);                                        /* unione 12/12: un solo canale per lo schermo */
  if (!scena?.handledCars && L(out.auto).length && !(window.StudioAuto && window.StudioAuto.mostra(out))) mostraAutoItalia(out.auto);
  L(out.aggiorna).forEach(s => { delete S.dati[s]; });
  datiVecchi(out);                                                   /* ondata4-giornata: tutte le sezioni, non solo una */
  // Una risposta laterale non deve ricreare il modulo che il titolare sta compilando.
  const modifica = $("st-pannello")?.querySelector("input:focus,textarea:focus,select:focus,[contenteditable=true]:focus");
  if (!(scena && modifica) && (L(out.aggiorna).includes(S.tab) || S.tab === "oggi" ||
      (!scena && ["stock", "officina", "agenda", "magazzino"].includes(S.tab) && !S.dati[S.tab]))) rendiTab();
  if (L(out.seguiti).length) seguitiMostra(out.seguiti);
  return scena;
}
function mostraAzione(az) {
  S.azione = az; if ($("st-jarvis")) $("st-jarvis").classList.add("aperto");
  const box = document.createElement("div");
  box.className = "st-azione"; box.dataset.azione = az.id;
  /* comodo-voce: tasti grandi (mani sporche) e si può rispondere a voce: il "sì/no" detto va al server come sempre.
     12/12 "tutto": un piano di più azioni (un solo sì) si legge come elenco numerato.
     comodo-video-social / b2b (unione 12/12): l'anteprima speciale (il video del post, i commercianti a cui va la
     proposta) resta sopra il "Confermi?" anche quando l'azione è un passo di un piano */
  const piano = L(az.passi).length > 1;
  const mostre = L(az.mostra_tutti).length ? L(az.mostra_tutti) : (az.mostra ? [az.mostra] : []);
  const prima = mostre.map(anteprimaAzione).join("");
  const soloSocial = !piano && mostre.length === 1 && mostre[0].tipo === "social";
  box.innerHTML = `${prima}${piano ? `<p>Confermi? Faccio:</p><ol class="st-piano">${L(az.passi).map(p => `<li>${esc(p)}</li>`).join("")}</ol>` : `<p>Confermi? ${esc(az.riassunto)}</p>`}<div class="st-sino"><button class="st-btn ok" data-conferma="${esc(az.id)}">✓ Sì, ${piano ? "fai tutto" : soloSocial ? "pubblica" : "fallo"}</button>
    <button class="st-btn leggero" data-annulla="${esc(az.id)}">✕ No, lascia stare</button></div><small class="st-sino-voce">Puoi anche dirlo: «sì» o «no».</small>`;
  inChat(box); vibra([60, 80, 60]);
  /* unione ondata 3: sul telefono con un piano la chat si allarga e il cerchio si rimpicciolisce (studio.css): a disegno
     fatto si riscende in fondo, così titolo, elenco e tasti Sì/No si vedono tutti */
  if (piano) { const giu = () => { const c = $("st-chat"); if (c && box.isConnected) c.scrollTop = c.scrollHeight; };
    requestAnimationFrame(giu); setTimeout(giu, 350); }
}
/* anteprime accanto al "Confermi?": "social" qui (il video si vede prima di pubblicare); gli altri tipi li registrano
   i moduli in window.StudioAnteprime[tipo] = m => html (b2b: i commercianti a cui va la proposta) */
window.StudioAnteprime = window.StudioAnteprime || {};
function anteprimaAzione(m) {
  if (!m || typeof m !== "object") return "";
  if (m.tipo === "social") return `<div class="ss-prima"><video controls playsinline preload="metadata" src="${sicuro(m.video)}" ${m.anteprima ? `poster="${sicuro(m.anteprima)}"` : ""}></video>
    <div><p><b>${esc(L(m.reti).join(" · "))}</b><br>${esc(m.quando || "")}</p><p class="ss-testo">${esc(m.didascalia || "")}</p>
    ${L(m.note).length ? `<small>${L(m.note).map(esc).join(" · ")}</small>` : ""}</div></div>`;
  const f = window.StudioAnteprime[m.tipo];
  try { return f ? String(f(m) || "") : ""; } catch (e) { return ""; }
}
async function decidi(id, si) {
  const token = window.StudioScene?.begin();
  const corso = si ? st3Piano(id) : null;                       /* ondata3-animazioni: i passi del piano si spuntano uno a uno */
  document.querySelectorAll(`[data-azione="${CSS.escape(id)}"]`).forEach(x => x.remove());
  S.azione = null;
  try {
    const out = await api(`/api/studio/azioni/${encodeURIComponent(id)}/${si ? "conferma" : "annulla"}`, {method: "POST"});
    if (corso) corso.fine(out);
    const scena = mostraRisposta(out, token); parla(out && out.risposta, scena || {});
  } catch (e) { window.StudioScene?.close(); if (corso) corso.fine(null); toast(e.message); }
}
/* unione 12/12: un solo canale per lo schermo. Il server manda {comandi del pannello..., riquadri: [...]}:
   i comandi li esegue chi li conosce (Occasioni: auto, auto_aperta, comprata...), i riquadri (conti, fatture) vanno in chat
   disegnati dal modulo che ha registrato Studio.schermo. Mai al modello: arriva solo qui. */
/* 15/12 velocità: i comandi diretti («apri lo stock», «cerca la Golf nello stock») arrivano come schermo {tab, cerca}:
   la sezione si apre subito (anche dalla Chat grande, che si chiude) e la ricerca dello stock si riempie da sola. */
function vaiA(tab, cerca) {
  if (typeof tab !== "string" || !TABS.some(([k]) => k === tab)) return false;
  const ch = window.StudioChat;
  if (tab !== "chat" && ch && ch.stato && ch.stato.aperta && typeof ch.chiudi === "function") { try { ch.chiudi(); } catch (e) {} }
  try { chiudiAltro(); } catch (e) {}
  S.tab = tab; mem.set("studio.tab", tab); try { window.scrollTo(0, 0); } catch (e) {}
  const fatto = Promise.resolve(rendiTab()).catch(() => {});
  if (tab === "stock" && typeof cerca === "string" && cerca.trim()) {
    let giri = 0;
    const metti = () => { const q = $("pg-stock-q");
      if (q) { q.value = cerca.trim().slice(0, 60); q.dispatchEvent(new Event("input", {bubbles: true})); }
      else if (++giri < 12) setTimeout(metti, 150); };
    fatto.then(metti);
  }
  return true;
}
function mostraSchermo(sch) {
  if (!sch || typeof sch !== "object" || Array.isArray(sch)) return;
  const {riquadri, tab: vaiTab, cerca: vaiCerca, ...comandi} = sch;
  if (vaiTab) vaiA(vaiTab, vaiCerca);
  if (Object.keys(comandi).length && window.StudioAuto) { try { window.StudioAuto.schermo(comandi); } catch (e) {} }
  /* unione 12/12: gli altri moduli ricevono il loro comando dallo stesso canale: window.StudioSchermi[chiave] = valore => ...
     (permuta: {"permuta": id} apre la scheda della permuta) */
  const altri = window.StudioSchermi || {};
  Object.keys(comandi).forEach(k => { if (typeof altri[k] === "function") { try { altri[k](comandi[k]); } catch (e) {} } });
  const dis = window.Studio && window.Studio.schermo;
  if (typeof dis === "function") L(riquadri).forEach(r => { const d = document.createElement("div");
    d.className = "st-msg lui st-schermo"; try { d.innerHTML = dis(r); if (d.innerHTML) inChat(d); } catch (e) {} });
}
function mostraAutoItalia(auto) {
  const html = auto.slice(0, 6).map(a => `<div class="st-riga"><div class="t"><b>${esc(a.nome)}</b><small>${esc(a.anno || "")} · ${num(a.km)} km · ${esc(a.zona || "")}</small></div>
    <div class="n">${eur(a.prezzo)}<br><small class="st-tag verde">+${num(a.guadagno_da)} €</small></div></div>`).join("");
  const d = document.createElement("div");
  d.className = "st-msg lui"; d.innerHTML = html + `<a class="st-btn pic leggero" href="/" target="_blank" rel="noopener">Apri sul sito</a>`;
  inChat(d);
}

/* ---------- seguiti (15/12): lavori lunghi partiti dal pannello o a voce ----------
   Titolare: «se sta lavorando ci deve essere la rotellina e quando finisce mi deve avvisare completamente da solo».
   Il server manda `seguiti` con la risposta (la riga «Sto lavorando: …» con la rotellina compare subito) e
   /api/studio/seguiti dice come va: si rilegge ogni 3 s nel primo minuto, poi ogni 6, e ci si ferma quando non c'è più
   niente in corso. All'esito la riga diventa il testo finale (con i link), parte un segnale discreto (o la voce, se è
   attiva e libera) e il server segna «visto»: lo stesso esito non torna due volte. Lo stato è nel database: vale anche
   dopo aver ricaricato la pagina. */
const SG = {el: new Map(), t: 0, da: 0, titolo: null};
const seguitoVivo = d => d.classList.contains("st-seguito");
function seguitiMostra(lista, tutti, zitto) {
  const finiti = [], letti = new Set();
  L(lista).forEach(s => {
    if (!s || s.id == null || typeof s.stato !== "string") return;
    const id = String(s.id); letti.add(id);
    let d = SG.el.get(id);
    if (d && !seguitoVivo(d)) return;                                /* già finito: una lettura vecchia non riaccende la rotellina */
    if (!d) { d = bolla("", "lui"); d.classList.add("st-seguito"); d.setAttribute("role", "status"); SG.el.set(id, d); }
    if (s.stato === "finito") {
      d.classList.remove("st-seguito"); d.textContent = s.testo || "Ho finito.";
      d.insertAdjacentHTML("beforeend", linkHtml(L(s.link).map(l => l && l.testo && l.tipo !== "foto" ? {...l, tipo: "vai"} : l)));
      finiti.push(s);
    } else {
      const t = "Sto lavorando: " + (s.titolo || "un lavoro") + (s.avanzamento ? " · " + s.avanzamento : "") + "…";
      if (d.textContent !== t) d.textContent = t;
    }
  });
  /* una lettura intera senza una riga che qui gira ancora (già vista da un'altra scheda): alla seconda volta si toglie */
  if (tutti) SG.el.forEach((d, id) => { if (!seguitoVivo(d)) return;
    if (letti.has(id)) delete d.dataset.via; else if (d.dataset.via) { d.remove(); SG.el.delete(id); } else d.dataset.via = "1"; });
  if (finiti.length) {
    api("/api/studio/seguiti/visto", {body: {letti: finiti.map(s => s.id)}}).catch(() => {});
    const c = $("st-chat"); if (c) c.scrollTop = c.scrollHeight;
    seguitoSegnala(finiti[finiti.length - 1], zitto);
  }
  if (![...SG.el.values()].some(seguitoVivo)) { SG.da = 0; clearTimeout(SG.t); return; }
  if (!SG.da) SG.da = Date.now();
  seguitiGiro(Date.now() - SG.da < 60000 ? 3000 : 6000);
}
function seguitiGiro(ms, zitto) {
  clearTimeout(SG.t);
  SG.t = setTimeout(async () => {
    if (S.fuori) return;
    let out;
    /* rete giù o server occupato: si riprova da soli, senza avvisi a comparsa (finché c'è qualcosa che gira) */
    try { out = await api("/api/studio/seguiti"); }
    catch (e) { if (SG.da && Date.now() - SG.da < 30 * 60000) seguitiGiro(6000); return; }
    seguitiMostra(out && out.seguiti, true, zitto);
  }, ms);
}
/* l'esito è arrivato da solo: a voce se la voce è attiva adesso e Jarvis è libero (non parla, non ascolta, non pensa,
   nessun «Confermi?» aperto, non di notte); altrimenti un segnale discreto, come nella Chat grande. Un avviso solo. */
function seguitoSegnala(s, zitto) {
  const frase = String(s.testo || "Ho finito il lavoro.").replace(/\s+/g, " ").trim();
  toast("Jarvis: " + (frase.length > 110 ? frase.slice(0, 110) + "…" : frase));
  if (document.hidden && SG.titolo == null) { SG.titolo = document.title; document.title = "● Jarvis ha finito · " + SG.titolo; }
  if (zitto) return;
  const st = $("st");
  if ((S.libere || (st && st.dataset.da === "voce")) && st && !st.dataset.voce && !S.silenzio && !document.hidden
      && !S.occupato && !S.audio && !V.parlando && !G.attiva && !S.azione) parla(frase);
  else vibra([60, 80, 60]);
}
document.addEventListener("visibilitychange", () => {
  if (document.hidden) return;
  if (SG.titolo != null) { document.title = SG.titolo; SG.titolo = null; }
  if (SG.da) seguitiGiro(300);                                       /* in secondo piano i timer rallentano: si rilegge subito */
});

/* la domanda: mentre aspetta il server non ne parte un'altra; mentre parla sì (la nuova interrompe la voce).
   daVoce: la domanda è arrivata dal microfono (serve per mettersi in ascolto del "sì/no" dopo una richiesta di conferma) */
const RIPETI = /^\s*(?:ripeti|ripetilo|ripetimelo|ripetimi|ridillo|ridimmelo|puoi ripetere|come hai detto|cosa hai detto|che hai detto|non ho sentito|come)\s*[?!.]*\s*$/i;
async function chiedi(testo, daVoce) {
  testo = String(testo || "").trim();
  if (!testo || S.fuori) return;
  if (S.occupato) {
    // Una correzione non deve diventare un nuovo ordine dopo un cambio di contesto.
    if (SINO.test(testo)) return toast("Attendi la risposta prima di confermare.");
    const b = bolla("Richiesta in sospeso. Controllala prima di inviarla.", "lui");
    b.insertAdjacentHTML("beforeend", `<div class="st-links st4-riprova"><button type="button" class="st-btn pic leggero" data-st4-richiedi="${esc(testo)}">Invia «${esc(testo)}»</button></div>`);
    toast("Sto finendo la richiesta precedente. Trovi la nuova frase nella chat di Jarvis.");
    return;
  }
  if (window.StudioSuMisura && window.StudioSuMisura.prendi(testo, daVoce)) return;   /* su misura: frase su un tasto toccato */
  if (!daVoce) sentito("");
  /* comodo-voce: "ripeti" lo fa il telefono, senza server (e senza annullare una conferma in attesa) */
  if (RIPETI.test(testo) && S.ultimaVoce) { bolla(testo, "io"); parla(S.ultimaVoce); return; }
  /* comodo-jarvis-presente: «buongiorno», «cosa c'è oggi»... -> la giornata detta e mostrata (anche scritto o col tocco) */
  if (SALUTO.test(testo) || GIORNATA.test(testo)) { bolla(testo, "io"); saluta(GIORNATA.test(testo)); return; }
  if (J.proposta && !S.azione && (SI.test(testo) || NO.test(testo)) && testo.split(/\s+/).length <= 4) { bolla(testo, "io"); rispostaProposta(!NO.test(testo)); return; }
  fermaParlato();
  if ($("st")) $("st").dataset.da = daVoce ? "voce" : "testo";   /* 14/12: a voce, in Oggi, la chat non si apre (studio_argento) */
  /* 20/12 sera: scrivendo in chat la scena non parte (portava per due secondi alla schermata iniziale e poi di nuovo in chat).
     21/12: e una scena rimasta aperta da prima si chiude, se no la chat con la risposta scritta resta nascosta dietro */
  const token = daVoce ? window.StudioScene?.begin(testo) : (window.StudioScene?.close(), undefined);
  bolla(testo, "io");
  S.occupato = true; statoVoce("penso", "Ci penso…");
  let out;
  try { out = (await api("/api/studio/chiedi", {body: {testo}})) || {}; }
  catch (e) {
    window.StudioScene?.close();
    const b = bolla(e.message, "lui"); statoVoce("", attesa()); vibra(200);
    /* ondata4-telefoni: senza rete la domanda non si perde: torna nel campo (se era scritta) e c'è «Riprova» */
    if (e.rete) { b.insertAdjacentHTML("beforeend", `<div class="st-links st4-riprova"><button type="button" class="st-btn pic leggero" data-st4-richiedi="${esc(testo)}">↻ Riprova</button></div>`);
      const i = $("st-testo"); if (!daVoce && i && !i.value) i.value = testo; }
    return;
  }
  finally { S.occupato = false; }
  const scena = mostraRisposta(out, token);
  const finita = out.risposta ? await parla(out.risposta, scena || {}) : (statoVoce("", attesa()), true);
  /* conferma chiesta a voce: finita la domanda, ascolta una volta il "sì" o il "no" (il server decide, come sempre) */
  const az = out.azione;
  if (daVoce && finita && az && S.azione && S.azione.id === az.id && S.ascoltatoPer !== az.id && !S.libere && !S.audio && !S.occupato && !S.fuori) {
    S.ascoltatoPer = az.id;
    tocco("Ti ascolto… di' «sì» o «no»");
  }
}

/* ---------- voce: parlare ---------- */
function statoVoce(stato, testo) { if ($("st")) $("st").dataset.voce = stato || ""; if (testo != null && $("st-stato")) $("st-stato").textContent = testo; }
/* comodo-voce: vibrazione (dove c'è), testo capito, risposte lunghe riassunte a voce */
/* vibra solo dopo un tocco vero: prima Chrome blocca la chiamata e scrive un avviso in console (comodo-jarvis-presente) */
const vibra = p => { try { if (navigator.userActivation && !navigator.userActivation.hasBeenActive) return; if (navigator.vibrate) navigator.vibrate(p); } catch (e) {} };
function sentito(testo, parziale) {
  const e = $("st-sentito"); if (!e) return;
  e.hidden = !testo; e.textContent = testo ? "«" + testo + "»" : ""; e.classList.toggle("parziale", !!parziale);
}
/* a voce: 20/12 (titolare: «non dire mai il resto è sullo schermo») tutta, fino a ~650 caratteri tagliati a fine frase */
function perVoce(testo) {
  let t = String(testo || "").replace(/https?:\/\/\S+/g, "").replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\u{FE0F}]/gu, "").replace(/\s+/g, " ").trim();
  if (t.length <= 650) return t;
  { const fr = (t.match(/[^.!?…]+[.!?…]+["»)]?(?=\s|$)|[^.!?…]+$/g) || [t]).map(f => f.trim()).filter(Boolean);
    let out = "";
    for (const f of fr) { if ((out + " " + f).length > 650) break; out = (out ? out + " " : "") + f; }
    return out || t.slice(0, 640).replace(/\s+\S*$/, "") + "."; }
}
/* 15/12 velocità: prima frase + resto (solo se tutti e due hanno senso da soli), se no un pezzo unico */
function pezziVoce(testo) {
  const m = String(testo || "").match(/^(.{12,160}?[.!?…]["»)]?)\s+(\S.{24,})$/s);
  return m ? [m[1], m[2]] : [testo];
}
const VOCE_A_PEZZI = false;
let turnoVoce = 0;
/* torna true se ha finito di parlare, false se è stata interrotta.
   comodo-jarvis-presente: opz.progresso(0..1) mentre parla (per far comparire le cose nel momento in cui le nomina),
   opz.blob = audio già chiesto al server (la giornata lo chiede in anticipo); mentre parla l'ascolto non lo sente */
async function parla(testo, opz = {}) {
  /* 20/12 sera (titolare: «elimina del tutto la voce robotica»): chi ha la voce dal vivo non sente mai la voce di prima;
     le risposte scritte restano scritte, a voce parla solo la voce dal vivo */
  if (window.VoceLive && window.VoceLive.usa()) { statoVoce("", "Tocca il cerchio e parla"); return true; }
  testo = opz.intero ? String(testo || "").trim() : perVoce(testo);
  if (!testo || S.fuori) return false;
  fermaParlato();
  S.ultimaVoce = testo; if ($("st-ripeti")) $("st-ripeti").hidden = false;
  const mio = ++turnoVoce;
  const prog = typeof opz.progresso === "function" ? opz.progresso : null;
  J.detto = testo; J.dettoFine = 0; pausaPerVoce(true);
  const fine = () => { if (mio !== turnoVoce) return false; S.audio = null; J.dettoFine = Date.now(); pausaPerVoce(false);
    if (S.libere) apriFinestra(); statoVoce("", attesa()); return true; };
  statoVoce("parlo", S.libere && J.attivo ? "Parlo… di' «basta» o tocca per fermarmi" : "Parlo… tocca il cerchio per fermarmi");
  if (S.voceServer) {
    S.audio = {pause() {}};                                     /* si può interrompere anche mentre arriva l'audio */
    /* un pezzo di audio: true se è arrivato in fondo, false se interrotto o non partito */
    const suona = (blob, detto) => new Promise(res => {
      const url = URL.createObjectURL(blob);
      const au = J.au || new Audio();
      au.ontimeupdate = au.onended = au.onerror = au.onpause = null;
      au.volume = 1; au.src = url; S.audio = au; J.audioBloccato = false;   /* J.au: sbloccato dal primo tocco (iPhone) */
      au.ontimeupdate = () => { if (prog && au.duration > 0 && isFinite(au.duration)) prog(Math.min(1, au.currentTime / au.duration)); };
      let chiuso = false;
      const termina = ok => {
        if (chiuso) return;
        chiuso = true; clearTimeout(timer);
        au.ontimeupdate = au.onended = au.onerror = au.onpause = null;
        URL.revokeObjectURL(url); res(ok);
      };
      const timer = setTimeout(() => { termina(false); try { au.pause(); } catch (_) {} }, 10000 + detto.length * 150);
      au.onended = () => termina(true);
      au.onerror = () => termina(false);
      /* 15/12: su iPhone, cambiando audio per il secondo pezzo, arriva una «pausa» che non è un'interruzione: prima
         faceva ripartire tutta la frase con la voce robotica del telefono. Interrotta = solo se l'ha fermata qualcuno
         (fermaParlato cambia turnoVoce); una pausa a fine audio vale «finito»; le altre non contano. */
      au.onpause = () => {
        if (mio !== turnoVoce) return termina(false);
        if (au.ended || (au.duration > 0 && isFinite(au.duration) && au.currentTime >= au.duration - 0.3)) termina(true);
      };
      try {
        Promise.resolve(au.play()).then(() => { if (!chiuso && prog) prog(0); }, e => {
          if (!chiuso && e && e.name === "NotAllowedError") J.audioBloccato = true;
          termina(false);
        });
      } catch (_) { termina(false); }
    });
    try {
      /* 15/12 velocità: la prima frase si chiede da sola (audio corto = arriva prima) e parte appena è pronta; il resto,
         chiesto insieme, la segue. Con l'audio già pronto (giornata) o il progresso, un pezzo solo come prima. */
      /* 15/12 (titolare: «la voce è diventata robotica», su telefono e computer): la voce a pezzi è SPENTA, un audio
         solo come prima: il secondo pezzo non partiva bene e tutta la frase ripartiva con la voce robotica del
         telefono. VOCE_A_PEZZI resta per riprovarla solo dopo averla provata sui telefoni veri. */
      const pezzi = (opz.blob || prog || !VOCE_A_PEZZI) ? [testo] : pezziVoce(testo);
      const audio = pezzi.map((p, k) => (k === 0 && opz.blob) || api("/api/studio/voce", {body: {testo: p}, blob: true, tempo: 9000}));
      audio.slice(1).forEach(a => { if (a && a.catch) a.catch(() => {}); });
      let concluso = true;
      for (let k = 0; k < pezzi.length && concluso; k++) {
        let blob;
        try { blob = await audio[k]; }
        catch (e) { if (k === 0) throw e; break; }               /* il seguito non è arrivato: resta scritto sullo schermo */
        if (mio !== turnoVoce) return false;
        const ok = await suona(blob, pezzi[k]);
        if (mio !== turnoVoce) return false;
        if (!ok) { if (k === 0) concluso = false; break; }        /* il seguito non parte: resta scritto, mai la voce del telefono a metà frase */
      }
      if (concluso) return fine();
    } catch (e) {
      if (mio !== turnoVoce) return false;
      if (e.status === 503) S.voceServer = false;
    }
  }
  let riuscito = false;
  const sy = window.speechSynthesis;
  if (sy && window.SpeechSynthesisUtterance) {
    await new Promise(res => {
      const u = new SpeechSynthesisUtterance(testo); u.lang = "it-IT"; u.rate = 1.05;
      const it = (sy.getVoices() || []).find(v => v.lang && v.lang.startsWith("it")); if (it) try { u.voice = it; } catch (e) {}
      u.onend = () => { riuscito = true; res(); };
      u.onerror = e => { if (e && e.error === "not-allowed") J.audioBloccato = true; res(); };
      u.onstart = () => { J.audioBloccato = false; if (prog) prog(0); };
      u.onboundary = e => { if (prog && e && e.charIndex != null) prog(Math.min(1, e.charIndex / testo.length)); };
      S.audio = {pause() { sy.cancel(); res(); }};
      setTimeout(res, 5000 + testo.length * 120);                /* certi telefoni non avvisano mai la fine */
      try { sy.speak(u); } catch (e) { res(); }
    });
  }
  if (mio !== turnoVoce) return false;
  fine();
  if (!riuscito) toast("Audio non disponibile. Leggi la risposta o tocca Ripeti.");
  return riuscito;
}
function fermaParlato() {
  turnoVoce++;                                                  /* la voce interrotta non tocca più lo stato */
  if (S.audio) { const a = S.audio; S.audio = null; try { a.pause(); } catch (e) {} }
  try { if (window.speechSynthesis) window.speechSynthesis.cancel(); } catch (e) {}
  if (!J.dettoFine) J.dettoFine = Date.now();
  pausaPerVoce(false);
}

/* ---------- voce: ascoltare ---------- */
const V = {stream: null, ctx: null, an: null, rec: null, pezzi: [], parlando: false, silenzioDa: 0, inizio: 0, sopra: 0, timer: null};
/* si può registrare qui? (microfono + registratore del browser) */
const puoRegistrare = () => !!(window.MediaRecorder && navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
/* comodo-voce: microfono negato o assente: lo dice chiaro (una volta in chat), apre la tastiera */
/* quieto (all'apertura, ascolto sempre acceso): niente avviso a comparsa e niente tastiera che salta su sul telefono */
function senzaVoce(perche, quieto) {
  if (!quieto) toast(perche === "negato" ? "Serve il permesso del microfono" : "Qui il telefono non registra la voce: scrivi la domanda");
  if (!quieto && !S.avvisoMic) {
    S.avvisoMic = true;
    bolla(perche === "negato"
      ? `Il microfono è bloccato. Per parlarmi: ${comeSbloccareMic()}. Intanto scrivi qui sotto: ti rispondo lo stesso.`
      : "Su questo telefono non riesco a sentirti. Scrivi qui sotto: ti rispondo lo stesso.", "lui");
  }
  if ($("st")) $("st").dataset.mic = "no";
  statoVoce("", perche === "negato" ? "Microfono bloccato · Scrivimi qui sotto" : "Scrivimi qui sotto");
  if (quieto) return;
  if ($("st-jarvis")) $("st-jarvis").classList.add("aperto");
  const i = $("st-testo"); if (i) try { i.focus({preventScroll: true}); } catch (e) {}
}
async function microfono(quieto) {
  /* ondata4-telefoni: tornando dopo ore (o dopo una telefonata) l'iPhone spegne il microfono della pagina: si riprende */
  if (V.stream && !V.stream.getAudioTracks().some(t => t.readyState === "live")) {
    try { V.stream.getTracks().forEach(t => t.stop()); } catch (e) {}
    try { if (V.ctx) V.ctx.close(); } catch (e) {}
    V.stream = null; V.ctx = null; V.an = null;
  }
  if (V.stream) { if (V.ctx && V.ctx.state !== "running") try { V.ctx.resume().catch(() => {}); } catch (e) {} return true; }
  try {
    V.stream = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true}});
    V.ctx = new (window.AudioContext || window.webkitAudioContext)();
    const src = V.ctx.createMediaStreamSource(V.stream);
    V.an = V.ctx.createAnalyser(); V.an.fftSize = 1024; src.connect(V.an);
    if ($("st")) delete $("st").dataset.mic;
    return true;
  } catch (e) {
    V.stream = null; statoVoce("", attesa());
    senzaVoce(e && (e.name === "NotAllowedError" || e.name === "SecurityError") ? "negato" : "assente", quieto);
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
function iniziaRegistrazione(testo) {
  V.pezzi = []; const t = tipoAudio();
  try { V.rec = new MediaRecorder(V.stream, t ? {mimeType: t} : undefined); } catch (e) { V.rec = new MediaRecorder(V.stream); }
  V.rec.ondataavailable = e => { if (e.data && e.data.size) V.pezzi.push(e.data); };
  V.rec.start(250); V.inizio = Date.now(); V.parlando = true; V.silenzioDa = 0;
  statoVoce("ascolto", testo || "Ti ascolto…"); sentito(""); vibra(35);
}
function fineRegistrazione() {
  return new Promise(res => {
    if (!V.rec || V.rec.state === "inactive") return res(null);
    V.rec.onstop = () => res(new Blob(V.pezzi, {type: V.rec.mimeType || "audio/webm"}));
    V.rec.stop(); V.parlando = false;
  });
}
/* 14/12: frasi che la trascrizione «inventa» sul silenzio o sul rumore (non sono il titolare che parla) */
const FANTASMA = /^\s*(?:grazie(?:\s+a\s+tutti|\s+per\s+(?:la\s+visione|l'attenzione|aver\s+guardato))?|sottotitoli.*|amara\.org.*|buona\s+visione|ciao|\.+|…)\s*[.!…]*\s*$/i;
/* "" = non ha sentito niente; null = errore (già spiegato) */
async function trascrivi(blob) {
  if (!blob || blob.size < 2500) return "";
  statoVoce("penso", "Capisco…");
  try {
    const out = await api("/api/studio/trascrivi", {raw: blob, method: "POST"});
    return FANTASMA.test(out.testo || "") ? "" : (out.testo || "");
  } catch (e) { if (e.status === 503) S.voceServer = false; toast(e.message); return null; }
}
/* ondata3-jarvis: anche "sì sì", "sì vai", "sí", "si'", "vabbè", "no no", "no grazie": prima solo una parola, e un "sì vai"
   detto mentre parlava si perdeva (il server decide comunque: SI_RE/NO_RE di studio_cervello) */
const SINO_PAROLA = "(?:s[iìí]+'?|no+|nono|ok|okay|va\\s*bene|vabb?[eèé]'?|confermo|conferma|certo|esatto|fallo|falla|vai|procedi|annulla|lascia stare|lascia perdere|avanti|perfetto|non farlo|non lo fare)";
const SINO = new RegExp(`^\\s*(?:(?:dai|pure|grazie|jarvis|allora|ok)[\\s.!,]+)*${SINO_PAROLA}(?:[\\s.!,]+(?:${SINO_PAROLA}|dai|pure|grazie|jarvis|tutto)){0,4}[\\s.!,]*$`, "i");
function filtraParola(t) {
  if (!S.parola) return t;
  if (S.azione && SINO.test(t)) return t;                       /* il "sì/no" a una conferma non ha bisogno di «Jarvis» */
  const m = t.match(/^\s*(?:ehi\s+|ok\s+)?(jarvis|giarvis|jarvi)[\s,.:!]*(.*)$/i);
  return m ? m[2] : "";
}
/* comodo-voce: fine ascolto (tocco o dito alzato): mostra subito cosa ha capito e chiede; se non ha sentito lo dice */
let sentitoT;
function consegna(t) {
  if (t == null) { statoVoce("", attesa()); return; }
  t = String(t).trim();
  if (!t) {
    sentito(""); vibra([40, 60, 40]); statoVoce("", "Non ho sentito bene: riprova");
    clearTimeout(sentitoT); sentitoT = setTimeout(() => { if (!$("st").dataset.voce && /Non ho sentito/.test($("st-stato").textContent)) statoVoce("", attesa()); }, 4000);
    return;
  }
  sentito(t); statoVoce("", attesa());
  chiedi(t, true);
}
async function chiudiRegistrazione() {
  clearInterval(V.timer); V.tieni = false;
  const b = await fineRegistrazione(); vibra(20);
  consegna(await trascrivi(b));
}

/* tocca e parla: tocco = inizia, si ferma da solo al silenzio (o con un altro tocco) */
async function tocco(testoAscolto) {
  if (window.VoceLive && window.VoceLive.usa()) { window.VoceLive.attiva() ? window.VoceLive.ferma() : window.VoceLive.parti(); return; }   /* barra spaziatrice, microfono della barra */
  if (S.fuori) return;
  if (typeof testoAscolto !== "string") testoAscolto = "";
  /* comodo-jarvis-presente: ascolta già sempre. Il tocco lo ferma se parla, altrimenti apre la conversazione ("parla pure") */
  if (S.libere && (J.attivo || J.sordo) && !testoAscolto) {
    if (S.audio || G.attiva) { interrompi(); return; }
    if (J.sordo) { J.sordo = false; if (V.riconosce) { J.attivo = true; segnaPresente(); avviaRic(V.riconosce); } else maniLibere(true); }
    apriFinestra(); vibra(35); statoVoce("ascolto", "Ti ascolto… parla pure");
    clearTimeout(J.tTocco); J.tTocco = setTimeout(() => { if ($("st").dataset.voce === "ascolto" && !S.occupato && !V.parlando) statoVoce("", attesa()); }, 7000);
    return;
  }
  if (S.audio || G.attiva) { interrompi(); if (!S.libere) return; }
  if (S.occupato) return toast("Sto finendo la richiesta precedente.");
  /* 20/12: ascolto sempre scelto ma spento (iPhone all'apertura, o rientrando nell'app): il tocco lo riaccende per
     la conversazione, invece di un ascolto singolo */
  if (S.libere && !J.attivo && !testoAscolto && haAscolto()) {
    await maniLibere(true);
    if (J.attivo) { apriFinestra(); vibra(35); statoVoce("ascolto", "Ti ascolto… parla pure"); }
    return;
  }
  if ((!S.voceServer || !puoRegistrare()) && riconoscitore()) return ascoltaTelefono(false, false, testoAscolto);
  if (!S.voceServer || !puoRegistrare()) return senzaVoce("assente");
  if (!await microfono()) return;
  if (V.parlando) return chiudiRegistrazione();
  if (V.ctx.state === "suspended") await V.ctx.resume();
  iniziaRegistrazione(testoAscolto || "Ti ascolto… tocca di nuovo quando hai finito");
  /* 14/12: la soglia non sale oltre una voce normale (il rumore misurato mentre Jarvis parlava la alzava troppo e
     l'ascolto si chiudeva dopo un secondo, prima che il titolare parlasse: al server arrivava silenzio e tornava «Grazie.»).
     Il silenzio chiude solo DOPO aver sentito la voce; se in 8 secondi non sente niente si ferma e lo dice. */
  const soglia = Math.min(calibra(), 0.045);
  let voce = false;
  clearInterval(V.timer);
  V.timer = setInterval(async () => {
    const l = livello(), ora = Date.now();
    if (l > soglia) { V.silenzioDa = 0; voce = true; } else if (!V.silenzioDa) V.silenzioDa = ora;
    if (voce && V.silenzioDa && ora - V.silenzioDa > 850 && ora - V.inizio > 1000) chiudiRegistrazione();
    else if (!voce && ora - V.inizio > 8000) { clearInterval(V.timer); await fineRegistrazione(); consegna(""); }
    else if (ora - V.inizio > 20000) chiudiRegistrazione();
  }, 80);
}
let rumore = 0.01;
function calibra() { return Math.max(0.018, rumore * 2.6); }

/* comodo-voce: premi e parla. Dito giù più di un attimo = ascolta finché il dito resta giù (niente stop al silenzio:
   in officina c'è rumore); dito su = manda. Il tocco breve resta "tocca e parla". */
const P = {t: null, tieni: false, salta: 0, avvio: null};
function premi(e, daFab) {
  if ((e.button || 0) > 0 || S.fuori) return;
  try { e.currentTarget.setPointerCapture(e.pointerId); } catch (x) {}
  clearTimeout(P.t); P.tieni = false;
  P.t = setTimeout(() => { P.tieni = true; P.avvio = iniziaTieni(daFab); }, 380);
}
async function rilascia() {
  clearTimeout(P.t);
  if (!P.tieni) return;
  P.tieni = false; P.salta = Date.now();
  const modo = await P.avvio; P.avvio = null;
  if (modo === "rec" && V.parlando && V.tieni) await chiudiRegistrazione();
  else if (modo === "tel" && V.tienePremuto) { const r = V.tienePremuto; try { r.stop(); } catch (x) {} }
}
async function iniziaTieni(daFab) {
  if (daFab && $("st-jarvis")) $("st-jarvis").classList.add("aperto");
  if (S.audio || G.attiva) interrompi();
  if (S.occupato || S.libere || S.fuori) return false;
  const testo = "Ti ascolto… lascia quando hai finito";
  if (V.parlando) { clearInterval(V.timer); V.tieni = true; statoVoce("ascolto", testo); return "rec"; }
  const usaRec = S.voceServer && puoRegistrare();
  if (!usaRec && riconoscitore()) { ascoltaTelefono(false, true, testo); return "tel"; }
  if (!usaRec) { senzaVoce("assente"); return false; }
  if (!await microfono()) return false;
  if (V.ctx.state === "suspended") await V.ctx.resume();
  iniziaRegistrazione(testo); V.tieni = true;
  clearInterval(V.timer);
  V.timer = setInterval(() => { if (Date.now() - V.inizio > 30000) chiudiRegistrazione(); }, 500);   /* al massimo 30 secondi */
  return "rec";
}
function clicVoce(daFab) {
  if (Date.now() - P.salta < 700) return;                       /* il clic che segue il dito alzato non riparte */
  if (daFab && $("st-jarvis")) $("st-jarvis").classList.add("aperto");
  tocco();
}
function legaVoce(el, daFab) {
  if (!el) return;
  el.addEventListener("pointerdown", e => premi(e, daFab));
  for (const ev of ["pointerup", "pointercancel"]) el.addEventListener(ev, rilascia);
  el.addEventListener("contextmenu", e => e.preventDefault());  /* niente menu del telefono tenendo premuto */
  el.addEventListener("click", () => clicVoce(daFab));
}

/* mani libere = «Ti ascolto sempre» (comodo-jarvis-presente: acceso di base). Con il riconoscimento del telefono/computer
   (Chrome, Safari) ascolta di continuo, gratis, e si riavvia da solo quando si ferma; senza, rilevamento della voce col
   microfono e trascrizione sul server. Mentre parla non sente se stesso: accetta solo «basta», «aspetta», «ok»... */
async function maniLibere(on) {
  /* 20/12 sera: con la voce dal vivo accesa l'ascolto continuo di prima resta spento (se no risponde la voce vecchia) */
  if (on && window.VoceLive && window.VoceLive.usa()) { J.attivo = false; segnaPresente(); statoVoce("", "Tocca il cerchio e parla"); return; }
  S.libere = on; mem.set("studio.ascolto", on ? "sempre" : "tocco");
  if ($("st-libere")) $("st-libere").checked = on;
  clearInterval(V.timer); clearTimeout(J.tRip);
  if (!on) {
    J.attivo = false; segnaPresente();
    if (V.riconosce) { const r = V.riconosce; V.riconosce = null; try { r.abort(); } catch (e) {} }
    if (V.parlando) await fineRegistrazione(); statoVoce("", attesa()); return;
  }
  if (document.visibilityState === "hidden") return;            /* riparte quando si torna sulla pagina */
  /* 17/12 (titolare: «non mi sente, non capisce, non si ferma», su iPhone, Android e Chrome): l'ascolto sempre acceso
     usa la registrazione col server (stessa trascrizione per tutti, si ferma quando parli sopra) invece del riconoscimento
     del browser, che si spegne da solo e sente male. Il riconoscimento del browser resta solo se il server non trascrive
     (o se lo si sceglie: localStorage studio.ricbrowser = "1"). */
  if (riconoscitore() && (!S.voceServer || !puoRegistrare() || mem.get("studio.ricbrowser") === "1")) return ascoltaTelefono(true);
  /* qui non può ascoltare sempre: per questa visita si torna a tocca e parla (la scelta salvata non cambia) */
  const spegni = () => { J.attivo = false; S.libere = false; if ($("st-libere")) $("st-libere").checked = false; segnaPresente(); statoVoce("", attesa()); };
  if (!S.voceServer || !puoRegistrare()) { spegni(); return senzaVoce("assente", true); }
  if (!await microfono(true)) return spegni();
  /* senza un tocco il browser può tenere l'audio fermo: niente attesa (riparte al primo tocco, vedi sbloccaAudio) */
  if (V.ctx.state === "suspended") try { V.ctx.resume().catch(() => {}); } catch (e) {}
  J.attivo = true; segnaPresente(); statoVoce("", attesa());
  let campioni = [];
  V.timer = setInterval(async () => {
    const l = livello(), ora = Date.now();
    if (V.trascrivendo) return;
    if (!V.parlando && !S.occupato) {
      if (campioni.length < 40) { campioni.push(l); rumore = campioni.reduce((a, b) => a + b, 0) / campioni.length; }
      const parlo = S.audio || G.attiva;
      const soglia = calibra() * (parlo ? 2.2 : 1);              /* mentre parla serve una voce più forte (eco) */
      if (l > soglia) V.sopra += 1; else V.sopra = 0;
      if (V.sopra >= (parlo ? 4 : 2)) {                           /* ~160-320 ms di voce: si registra */
        V.sopra = 0;
        /* 17/12 (titolare: «quando dico basta si ferma, altrimenti deve continuare a parlare»): mentre parla non si
           ferma più per un rumore; ascolta e si ferma solo se senti «basta / stop / fermati» (gestisciSentito) */
        iniziaRegistrazione();
      }
    } else if (V.parlando) {
      if (l > calibra()) V.silenzioDa = 0; else if (!V.silenzioDa) V.silenzioDa = ora;
      if ((V.silenzioDa && ora - V.silenzioDa > 900) || ora - V.inizio > 20000) {
        const sessione = V.timer;
        V.trascrivendo = true;
        try {
          const b = await fineRegistrazione();
          if (!S.libere || sessione !== V.timer) return;
          const t = ora - V.inizio < 700 ? "" : await trascrivi(b);
          if (!S.libere || sessione !== V.timer) return;
          statoVoce("", attesa());
          if (t) gestisciSentito(t);
        } finally { V.trascrivendo = false; }
      }
    }
  }, 80);
}
function segnaPresente() { if ($("st")) { if (S.libere && J.attivo) $("st").dataset.presente = "si"; else delete $("st").dataset.presente; } }
/* la "finestra" della conversazione: per un po' ogni frase è per lui, senza dire «Jarvis» */
let finestraT;
function apriFinestra(ms = 30000) {
  J.finestra = Date.now() + ms;
  clearTimeout(finestraT);
  finestraT = setTimeout(() => { if (!S.audio && !S.occupato && !G.attiva && !$("st").dataset.voce) statoVoce("", attesa()); }, ms + 50);
}
/* mentre parla: sull'iPhone il riconoscimento si spegne (l'audio del telefono non regge le due cose insieme) e riparte
   subito dopo; altrove resta acceso ma sente solo le parole per fermarlo (gestisciSentito) */
function pausaPerVoce(on) {
  J.pausaVoce = on;
  if (!IOS || !V.riconosce) return;
  const r = V.riconosce;
  if (on) { if (!J.fermatoPerVoce) { J.fermatoPerVoce = true; try { r.abort(); } catch (e) {} } return; }
  if (!J.fermatoPerVoce) return;
  J.fermatoPerVoce = false; clearTimeout(J.tRip);
  J.tRip = setTimeout(() => { if (!J.pausaVoce && V.riconosce === r && S.libere) avviaRic(r); }, 250);
}
const parole = t => String(t || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9 ]+/g, " ").split(/\s+/).filter(Boolean);
/* è la sua voce che torna nel microfono? (gran parte delle parole sono quelle che sta dicendo o ha appena detto) */
function eco(t) {
  if (!J.detto || (J.dettoFine && Date.now() - J.dettoFine > 2500)) return false;
  const p = parole(t).filter(w => w.length >= 3); if (p.length < 2) return false;
  const d = new Set(parole(J.detto));
  return p.filter(w => d.has(w)).length / p.length >= 0.6;
}
const STOP = /^\s*(?:basta|aspetta|aspett[ao] un attimo|un attimo|un momento|stop|fermo|fermati|ferma|zitto|zitta|silenzio|ok|okay|va bene|grazie|ho capito|capito|perfetto)\b[\s,.!]*(?:grazie|così|cosi|jarvis)?[\s.!]*$/i;
const SALUTO = /^\s*(?:(?:buon\s*giorno|buon\s*pomeriggio|buona\s*sera|buonasera|ciao|salve|eccomi|ehi|hey|hei|eccoci|sono qui|sono arrivato)(?:\s+(?:jarvis|giarvis|a tutti|ragazzi))?|jarvis|giarvis)\s*[?!.,]*\s*$/i;
const GIORNATA = /^\s*(?:allora\s+|e\s+)?(?:(?:cosa|che|che cosa)\s+(?:c'è|c è|ce|c'e|abbiamo|ho)\s+(?:di bello\s+|di nuovo\s+|da fare\s+)?oggi|com'è\s+(?:la\s+)?giornata|com'è\s+messa\s+la\s+giornata|(?:fammi|facciamo)\s+il\s+punto|riepilogo(?:\s+di\s+oggi)?|la\s+giornata|novità(?:\s+di\s+oggi)?)\s*[?!.]*\s*$/i;
/* ondata3-jarvis: un sì alla proposta è fatto SOLO di parole da sì ("sì", "sì dai chiamala"): prima "si è rotto" (3 parole)
   valeva come sì e partiva la proposta */
const SI_PAROLA = "(?:s[iìí]+'?|certo|ok|okay|va\\s*bene|vabb?[eèé]'?|vai|fallo|chiamal[aoi]|chiama|volentieri|perfetto|prepara(?:lo|la)?)";
const SI = new RegExp(`^\\s*(?:(?:dai|pure|grazie|jarvis|allora)[\\s.!,]+)*${SI_PAROLA}(?:[\\s.!,]+(?:${SI_PAROLA}|dai|pure|grazie|jarvis)){0,5}[\\s.!,]*$`, "i");
const NO = /^\s*(?:no|lascia|annulla|dopo|più tardi|non ora|niente)(?![a-zà-ù])/i;
/* tutto quello che sente passa di qui (riconoscimento continuo o trascrizione): decide se è per lui */
function gestisciSentito(t) {
  t = String(t || "").trim(); if (!t || S.fuori) return;
  if (S.audio || G.attiva) {                                     /* sta parlando: non sente se stesso */
    if (eco(t)) return;
    if (S.azione && SINO.test(t)) { interrompi(); sentito(t); chiedi(t, true); return; }
    const ordine = t.match(/^\s*(?:(?:ehi|ok|ciao)\s+)?(?:jarvis|giarvis|jarvi|gervis)\b[\s,.:!?]*(.+)$/i);
    if (ordine && ordine[1].trim() && !STOP.test(ordine[1])) {
      interrompi(); sentito(ordine[1]); chiedi(ordine[1].trim(), true);
    } else if (ordine || STOP.test(t) || /^\s*(?:basta|aspetta|stop|fermati|zitto)\b/i.test(t)) interrompi();
    return;
  }
  if (eco(t)) return;
  const m = t.match(/^\s*(?:ehi\s+|ok\s+|ciao\s+)?(?:jarvis|giarvis|jarvi|gervis)\b[\s,.:!?]*(.*)$/i);
  const chiamato = !!m, resto = m ? m[1].trim() : t;
  if (!resto || SALUTO.test(resto)) { sentito(t); return saluta(false); }
  if (GIORNATA.test(resto)) { sentito(resto); return saluta(true); }
  const sino = !!(S.azione && SINO.test(resto));
  if (!sino && J.proposta && (SI.test(resto) || NO.test(resto)) && resto.split(/\s+/).length <= 4) { sentito(resto); bolla(resto, "io"); return rispostaProposta(!NO.test(resto)); }
  if (!sino && STOP.test(resto)) { J.finestra = 0; J.proposta = null; chiudiPalco(); statoVoce("", attesa()); return; }
  if (S.parola && !chiamato && !sino) return;
  if (!chiamato && !aperta() && !sino && !RIPETI.test(resto)) return;   /* chiacchiere dell'officina: non è per me */
  if (!chiamato && resto.split(/\s+/).length < 2 && !sino && !RIPETI.test(resto)) return;
  sentito(resto); apriFinestra(); chiedi(resto, true);
}
/* «basta», un tocco o (col rilevamento della voce) una voce forte: smette di parlare; la giornata mostra subito il resto */
function interrompi() {
  const g = G.attiva; G.giro++; fermaParlato();
  if (g) G.attiva = false;
  vibra(25); apriFinestra(); statoVoce("", attesa());
}
/* un saluto: la giornata (la prima volta, o se l'ha chiesta); appena sentita da poco basta un "dimmi" */
function saluta(chiesta) {
  if (!chiesta && J.giornataIl && Date.now() - J.giornataIl < 20 * 60000) { apriFinestra(); parla("Ciao! Dimmi pure."); return; }
  giornata({});
}
/* "Vuoi che chiamiamo Anna?" -> sì / no a voce (o con i tasti) */
function rispostaProposta(si) {
  const p = J.proposta; J.proposta = null;
  if (!p) return;
  if (!si) { apriFinestra(); parla("Va bene."); return; }
  if (p.chiama) {                                               /* la chiamata parte solo da un tocco: il tasto verde lampeggia */
    const b = document.querySelector("#st-gio-domanda .st-btn.ok"); if (b) { b.classList.add("lampeggia"); try { b.focus({preventScroll: true}); } catch (e) {} }
    apriFinestra(); parla("Tocca il tasto verde e parte la chiamata.");
    return;
  }
  if (p.si) { chiudiPalco(); if ($("st-jarvis")) $("st-jarvis").classList.add("aperto"); chiedi(p.si, true); }
}

/* riconoscimento del telefono (Chrome/Safari). continuo = ascolto sempre acceso; tieni = premi e parla.
   I risultati parziali si vedono subito sotto il cerchio. */
function riconoscitore() { return S.noRic ? null : (window.SpeechRecognition || window.webkitSpeechRecognition); }   /* ondata4-telefoni: S.noRic = il servizio del telefono non va */
function avviaRic(r) { try { r.start(); } catch (e) { /* già acceso */ } }
function ascoltaTelefono(continuo, tieni, testo) {
  const R = riconoscitore(); if (!R) { senzaVoce("assente"); return; }
  if (continuo && V.riconosce) { const v = V.riconosce; V.riconosce = null; try { v.abort(); } catch (e) {} }
  const r = new R(); r.lang = "it-IT"; r.interimResults = true; r.continuous = !!(continuo || tieni);
  if (continuo) { V.riconosce = r; J.attivo = true; J.sordo = false; segnaPresente(); }
  if (tieni) V.tienePremuto = r;
  let finale = "", errore = false;
  if (continuo) statoVoce("", attesa()); else { statoVoce("ascolto", testo || "Ti ascolto… parla pure"); sentito(""); vibra(35); }
  r.onstart = () => { if (continuo) { J.partito = true; } };
  r.onresult = e => {
    let parz = "";
    for (let i = e.resultIndex || 0; i < e.results.length; i++) {
      const x = e.results[i], t = String((x[0] || {}).transcript || "").trim();
      if (!t) continue;
      if (x.isFinal === false) parz += (parz ? " " : "") + t;
      else if (continuo) { J.errori = 0; gestisciSentito(t); }
      else finale += (finale ? " " : "") + t;
    }
    if (continuo && parz) {
      if (S.audio || G.attiva) { if (/^\s*(?:basta|aspetta|stop|fermati|zitto)\b/i.test(parz) && !eco(parz)) interrompi(); }
      else if ((aperta() || /^\s*(?:ehi\s+|ok\s+)?(?:jarvis|giarvis)\b/i.test(parz)) && !eco(parz) && !S.occupato) { sentito(parz, true); statoVoce("ascolto", "Ti ascolto…"); }
    }
    if (!continuo && (parz || finale)) sentito((finale + " " + parz).trim(), !!parz);
  };
  r.onend = () => {
    if (V.tienePremuto === r) V.tienePremuto = null;
    if (continuo) {
      if (V.riconosce !== r) return;
      if ($("st").dataset.voce === "ascolto") statoVoce("", attesa());
      /* si ferma da solo (silenzio, un minuto, rete): riparte subito, se si è ancora sulla pagina */
      if (S.libere && !J.sordo && !(IOS && J.pausaVoce) && document.visibilityState !== "hidden") {
        clearTimeout(J.tRip);
        J.tRip = setTimeout(() => { if (V.riconosce === r && S.libere && !(IOS && J.pausaVoce)) avviaRic(r); }, J.errori ? Math.min(15000, 600 * 2 ** J.errori) : 250);
      }
      return;
    }
    vibra(20);
    if (errore) return;
    consegna(finale);
  };
  r.onerror = e => {
    const tipo = e && e.error;
    /* ondata4-telefoni: «service-not-allowed» / lingua assente = il riconoscimento del telefono non c'è (Safari dalla schermata
       Home, telefoni senza servizi Google), il microfono può andare: si passa alla registrazione col server, se c'è */
    if ((tipo === "service-not-allowed" || tipo === "language-not-supported") && !(continuo && J.partito) && S.voceServer && puoRegistrare()) {
      errore = true; S.noRic = true;
      if (V.riconosce === r) V.riconosce = null;
      if (V.tienePremuto === r) V.tienePremuto = null;
      J.attivo = false; segnaPresente();
      if (continuo) maniLibere(true); else statoVoce("", "Tocca il cerchio e parla");
      return;
    }
    if (tipo === "not-allowed" || tipo === "service-not-allowed") {
      errore = true;
      if (continuo && J.partito && V.riconosce === r) {         /* era già partito: il browser vuole un tocco per ripartire */
        J.sordo = true; J.attivo = false; segnaPresente(); statoVoce("", attesa()); return;
      }
      if (continuo) { V.riconosce = null; J.attivo = false; S.libere = false; if ($("st-libere")) $("st-libere").checked = false; segnaPresente(); }
      senzaVoce("negato", continuo); return;
    }
    if (tipo === "audio-capture" && continuo) { errore = true; V.riconosce = null; J.attivo = false; S.libere = false; if ($("st-libere")) $("st-libere").checked = false; segnaPresente(); senzaVoce("assente", true); return; }
    if (tipo === "network") J.errori++;
    if (tipo === "aborted") { errore = true; }
    if (!continuo && !S.occupato && !S.audio) statoVoce("", attesa());
  };
  avviaRic(r);
}

/* ---------- avvisi proattivi ---------- */
async function leggiAvvisi(primo) {
  if (S.fuori) return;
  try {
    const out = (await api("/api/studio/avvisi")) || {};
    const vecchi = new Set(S.avvisi.map(a => a.id));
    S.avvisi = L(out.avvisi).filter(a => a && typeof a === "object");
    S.silenzio = !!out.silenzio;                                       /* dalle 22 alle 8 niente voce da sola */
    $("st-avvisi-n").hidden = !S.avvisi.length; $("st-avvisi-n").textContent = S.avvisi.length;
    const nuovi = S.avvisi.filter(a => !vecchi.has(a.id));
    if (!primo) for (const a of nuovi.slice(0, 3)) {
      const d = bolla("🔔 " + (a.titolo || "") + (a.testo ? " — " + a.testo : ""), "avviso");
      if (a.dati && a.dati.whatsapp) d.insertAdjacentHTML("beforeend", linkHtml([{tipo: "whatsapp", url: a.dati.whatsapp}]));
      /* 13/12 proattivo: la ricerca che Jarvis ha salvato da solo si toglie con un tocco (studio_proattivo.js) */
      if (a.dati && a.dati.ricerca_auto) d.insertAdjacentHTML("beforeend", ` <button class="st-btn pic leggero" data-pro-via="${esc(a.dati.ricerca_auto)}" data-pro-avviso="${esc(a.id)}">Non mi serve</button>`);
      /* q9: dalle 22 alle 8 (regola del cliente) la voce non legge gli avvisi da sola: il server dice "silenzio" */
      if (a.urgente && !out.silenzio && (S.libere || document.visibilityState === "visible") && !S.occupato && !S.audio) parla(a.titolo);
    }
    if (out.azione && !S.azione) mostraAzione(out.azione);
    if (primo !== "avvio" && S.tab === "oggi" && (nuovi.length || S.avvisi.length !== vecchi.size)) rendiTab();   /* comodo-aspetto */
  } catch (e) {}
}
async function segnaLetti(ids) { try { await api("/api/studio/avvisi", {body: {letti: ids}}); } catch (e) {} leggiAvvisi(true); }
async function briefing(voce) {
  try { const out = (await api("/api/studio/briefing")) || {}; bolla(out.risposta, "lui"); if (voce) await parla(out.risposta, {intero: true}); } catch (e) { toast(e.message); }
}

/* ---------- comodo-jarvis-presente: la giornata, detta e mostrata insieme ---------- */
const G = {giro: 0, attiva: false};
const attendi = ms => new Promise(r => setTimeout(r, Math.max(0, ms)));
const oggiQui = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
const TITOLI_GIO = {agenda: "Appuntamenti di oggi", pronte: "Pronte da riconsegnare", rischio: "Consegne a rischio", arrivati: "Ricambi arrivati",
  ferme: "Ferme da più di 60 giorni", fatture: "Da incassare", posta: "Posta", occasioni: "Occasioni sotto mercato", promemoria: "Promemoria",
  scorta: "Sotto scorta", sito: "Dal tuo sito", b2b: "Vendita ai commercianti", permute: "Permute da chiudere",   /* unione 12/12: moduli */
  assistente: "Fatto dall'assistente", diario: "Mentre eri fuori", decidere: "Aspettano te"};                                                  /* 20/12 priorità */
const ICONE_GIO = {appuntamento: "🗓️", lavoro: "🔧", rischio: "⚠️", ricambio: "📦", auto: "🚗", fattura: "💶", posta: "✉️", occasione: "🔥",
  promemoria: "⏰", scorta: "📉", sito: "🌐", b2b: "🤝", permuta: "🔁", assistente: "🤖", decidere: "✋"};
function apriPalco(d) {
  const g = $("st-gio"); if (!g) return;
  $("st-gio-saluto").textContent = (d.saluto || "Ciao") + (d.nome ? " " + d.nome : "");
  $("st-gio-data").textContent = d.data || "";
  $("st-gio-frase").textContent = "";
  $("st-gio-lista").innerHTML = "";
  const q = $("st-gio-domanda"); q.hidden = true; q.innerHTML = "";
  g.hidden = false; g.classList.add("aperto"); document.body.classList.add("st-gio-su");
}
function chiudiPalco() {
  const g = $("st-gio"); if (!g || g.hidden) return;
  if (G.attiva) interrompi();
  g.classList.remove("aperto"); g.hidden = true; document.body.classList.remove("st-gio-su");
}
function mostraFrase(t) {
  const f = $("st-gio-frase"); if (!f) return;
  f.textContent = t; f.classList.remove("entra"); void f.offsetWidth; f.classList.add("entra");
}
function gruppoGio(p) {
  if (!L(p.elementi).length) return null;
  const grp = document.createElement("div"); grp.className = "st-gio-gruppo"; grp.dataset.passo = p.chiave || "";
  grp.innerHTML = `<h3>${esc(TITOLI_GIO[p.chiave] || "")}</h3>`;
  $("st-gio-lista").appendChild(grp);
  return grp;
}
function elementoGio(grp, e) {
  if (!grp || !e) return;
  const link = e.link && linkOk(e.link);
  const d = document.createElement(link ? "a" : "div");
  d.className = `st-gio-el tipo-${String(e.tipo || "").replace(/[^a-z]/g, "")}${e.evidenza ? " evidenza" : ""}${e.lavoro ? " st-click" : ""}`;
  if (link) { d.href = e.link; d.target = "_blank"; d.rel = "noopener"; }
  if (e.lavoro != null && /^\d+$/.test(String(e.lavoro))) d.dataset.lavoro = e.lavoro;
  if (e.permuta != null && /^\d+$/.test(String(e.permuta)) && !link) { d.dataset.pmApri = e.permuta; d.classList.add("st-click"); }   /* apre la permuta */
  d.innerHTML = `<span class="i" aria-hidden="true">${ICONE_GIO[e.tipo] || "•"}</span><span class="t"><b>${esc(e.titolo)}</b>${e.sotto ? `<small>${esc(e.sotto)}</small>` : ""}</span>`
    + (e.valore ? `<span class="v">${esc(e.valore)}</span>` : "");
  grp.appendChild(d);
  try { d.scrollIntoView({block: "nearest", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth"}); } catch (x) {}
}
function domandaGio(dom) {
  const q = $("st-gio-domanda"); if (!q || !dom || !dom.frase) return;
  const tasti = L(dom.tasti).filter(t => t && linkOk(t.link));
  q.innerHTML = `<p>${esc(dom.frase)}</p><div class="st-gio-tasti">${tasti.map(t => `<a class="st-btn ${t.principale ? "ok chiama" : /wa\.me/.test(t.link) ? "wa" : "leggero"}" href="${sicuro(t.link)}" ${/^tel:/i.test(t.link) ? "" : 'target="_blank" rel="noopener"'}>${esc(t.testo)}</a>`).join("")}
    ${dom.si && !dom.chiama ? '<button class="st-btn ok" data-gio="si">✓ Sì</button>' : ""}${dom.si || tasti.length ? '<button class="st-btn leggero" data-gio="no">No, grazie</button>' : ""}</div>
    ${dom.si || tasti.length ? '<small>Puoi anche dirlo: «sì» o «no».</small>' : ""}`;
  q.hidden = false;
}
/* opz.auto: partita da sola (all'apertura): di notte niente voce; opz.muta: solo sullo schermo */
async function giornata(opz = {}) {
  const mio = ++G.giro;
  let d;
  try { d = (await api("/api/studio/giornata")) || {}; }
  catch (e) { if (e.status === 404) briefing(!opz.auto && !opz.muta); else if (!opz.auto) toast(e.message); return false; }   /* server vecchio: il riepilogo di prima */
  if (mio !== G.giro || S.fuori || !L(d.passi).length) return false;
  mem.set("studio.giornata", oggiQui()); J.giornataIl = Date.now(); J.giornataAlTocco = false;
  const voce = !opz.muta && !(opz.auto && d.silenzio);
  fermaParlato(); G.giro = mio;
  apriPalco(d); G.attiva = true;
  J.proposta = d.domanda && (d.domanda.si || d.domanda.chiama) ? d.domanda : null;
  /* l'audio della frase dopo si chiede mentre dice quella prima: tra una frase e l'altra niente attese */
  /* 20/12 priorità: i passi con detta=false non si dicono: i loro riquadri compaiono e basta (il dettaglio sullo schermo) */
  const audio = i => (voce && S.voceServer && d.passi[i] && d.passi[i].detta !== false) ? (d.passi[i].__a ||= api("/api/studio/voce", {body: {testo: d.passi[i].frase}, blob: true})) : null;
  let muto = !voce, i = 0;
  for (; i < d.passi.length; i++) {
    if (mio !== G.giro) break;
    const p = d.passi[i], els = L(p.elementi), visti = new Set();
    if (p.detta === false) { const g0 = gruppoGio(p); els.forEach(e => elementoGio(g0, e)); continue; }
    mostraFrase(p.frase);
    const grp = gruppoGio(p);
    const rivela = frac => { const pos = frac * String(p.frase).length; els.forEach((e, k) => { if (!visti.has(k) && (Number(e.ancora) || 0) <= pos + 2) { visti.add(k); elementoGio(grp, e); } }); };
    const stima = 700 + String(p.frase).length * 62;             /* ~16 lettere al secondo, come la voce */
    let t0 = null, eventi = false;
    const tim = setInterval(() => { if (t0 != null && !eventi) rivela(Math.min(1, (Date.now() - t0) / stima)); }, 100);
    if (!muto) {
      const a = audio(i); if (a) a.catch(() => {}); audio(i + 1)?.catch(() => {});
      await parla(p.frase, {intero: true, blob: a || undefined, progresso: f => { if (t0 == null) t0 = Date.now(); else if (f > 0) eventi = true; rivela(f); }});
      if (mio !== G.giro) { clearInterval(tim); break; }
      if (t0 == null || (!eventi && Date.now() - t0 < 300)) muto = true;   /* audio bloccato: si continua solo sullo schermo */
    }
    if (muto) { if (t0 == null) t0 = Date.now(); await attendi(stima - (Date.now() - t0)); }
    clearInterval(tim);
    if (mio !== G.giro) break;
    rivela(1);
    if (i < d.passi.length - 1) await attendi(220);
  }
  if (mio !== G.giro && G.attiva) return false;                /* ne è partita un'altra */
  /* interrotta: niente si perde, il resto compare tutto insieme */
  for (let k = i; k < d.passi.length; k++) { const p = d.passi[k]; if (p.detta === false && k > i) { const g0 = gruppoGio(p); L(p.elementi).forEach(e => elementoGio(g0, e)); continue; } const grp = k === i ? $("st-gio-lista").querySelector(`[data-passo="${CSS.escape(p.chiave || "")}"]`) || gruppoGio(p) : gruppoGio(p);
    const gia = grp ? grp.querySelectorAll(".st-gio-el").length : 0; L(p.elementi).slice(gia).forEach(e => elementoGio(grp, e)); }
  G.attiva = false; domandaGio(d.domanda); mostraFrase("");          /* la domanda resta nel riquadro con i tasti */
  bolla(d.risposta || L(d.passi).map(p => p.frase).join(" "), "lui");
  if (S.libere) apriFinestra(45000);
  statoVoce(S.audio ? "parlo" : "", S.audio ? null : attesa());
  return true;
}
const giornataDovuta = () => !S.silenzio && mem.get("studio.giornata") !== oggiQui() && !primoUso();

/* ---------- comodo-jarvis-presente: apertura. Se l'audio e il microfono sono già permessi parte da solo; se no una
   schermata "Tocca ovunque per iniziare" (una volta per sessione) sblocca audio e microfono con un tocco. ---------- */
function wavSilenzio() {
  const n = 800, b = new ArrayBuffer(44 + n * 2), v = new DataView(b);
  const w = (o, t) => [...t].forEach((c, i) => v.setUint8(o + i, c.charCodeAt(0)));
  w(0, "RIFF"); v.setUint32(4, 36 + n * 2, true); w(8, "WAVEfmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, 8000, true); v.setUint32(28, 16000, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); w(36, "data"); v.setUint32(40, n * 2, true);
  return URL.createObjectURL(new Blob([b], {type: "audio/wav"}));
}
/* il browser lascia partire l'audio senza un tocco? (Chrome: app installata o sito usato spesso; iPhone: mai) */
async function provaAudio() {
  try {
    const a = new Audio(wavSilenzio()); a.volume = 0;
    return await Promise.race([a.play().then(() => { try { a.pause(); } catch (e) {} return true; }, e => !(e && e.name === "NotAllowedError")), attendi(600).then(() => false)]);
  } catch (e) { return false; }
}
async function statoMic() {
  try { const p = await navigator.permissions.query({name: "microphone"}); return p.state; } catch (e) { return "?"; }
}
/* dentro un tocco: l'audio resta sbloccato per tutta la visita (sull'iPhone serve lo stesso elemento audio e una frase vuota) */
function sbloccaAudio() {
  if (J.sbloccato) return;
  J.sbloccato = true; J.audioBloccato = false;
  try { const a = new Audio(wavSilenzio()); a.volume = 0; const p = a.play(); if (p) p.then(() => a.pause(), () => {}); J.au = a; } catch (e) {}
  if (IOS) try { const u = new SpeechSynthesisUtterance(" "); u.volume = 0; window.speechSynthesis.speak(u); } catch (e) {}
  try { if (V.ctx && V.ctx.state === "suspended") V.ctx.resume(); } catch (e) {}
}
const sessione = {get(k) { try { return sessionStorage.getItem("scovo." + k); } catch (e) { return null; } },
                  set(k, v) { try { sessionStorage.setItem("scovo." + k, v); } catch (e) {} }};
function mostraPorta(mic) {
  const p = $("st-porta"); if (!p) return false;
  const h = new Date().getHours();
  $("st-porta-t").textContent = `${h >= 5 && h < 13 ? "Buongiorno" : h < 18 && h >= 13 ? "Buon pomeriggio" : "Buonasera"}${S.info && S.info.nome ? " " + S.info.nome : ""} 👋`;
  const giorno = giornataDovuta() ? "Ti dico cosa c'è oggi" : "";
  $("st-porta-info").textContent = !S.libere || !haAscolto() ? (giorno || "Eccomi") + "."
    : (giorno ? giorno + ", poi ti ascolto sempre" : "Ti ascolto sempre") + (mic === "granted" ? ": parlami quando vuoi."
      : ". Il telefono ti chiederà il microfono: tocca «Consenti».");
  p.hidden = false; sessione.set("porta", "1");
  const via = () => {
    p.removeEventListener("click", via); p.removeEventListener("keydown", via);
    sbloccaAudio(); p.classList.add("via"); setTimeout(() => { p.hidden = true; p.classList.remove("via"); }, 260);
    avviaPresenza(true);
  };
  p.addEventListener("click", via); p.addEventListener("keydown", via);
  try { p.focus({preventScroll: true}); } catch (e) {}
  return true;
}
const haAscolto = () => !!(riconoscitore() || (S.voceServer && puoRegistrare()));
async function presenza() {
  const [audioOk, mic] = await Promise.all([provaAudio(), statoMic(), Promise.resolve(S.primoGiro).catch(() => {})]);
  if (S.fuori) return;
  J.audioOk = audioOk;
  if (S.libere && mic === "denied") { S.libere = false; J.attivo = false; if ($("st-libere")) $("st-libere").checked = false; senzaVoce("negato", true); }
  const serveTocco = (S.libere && haAscolto() && mic !== "granted" && mic !== "denied") || (giornataDovuta() && !audioOk);
  if (S.tab === "oggi") {
    // At entry leave the dashboard visible. Ask for microphone permission only on a voice gesture.
    if (S.libere && haAscolto() && mic === "granted" && !IOS) maniLibere(true);   /* 20/12: su iPhone solo dopo un tocco */
    else if (mic !== "denied") statoVoce("", "Tocca per parlare");
    return;
  }
  if (serveTocco && !sessione.get("porta") && mostraPorta(mic)) return;
  avviaPresenza(false);
}
/* unione 12/12: il primo giorno (Oggi vuoto, guida del primo uso non ancora vista) la presentazione la fanno il
   benvenuto e la guida: la giornata non parte da sola (la si chiede con «buongiorno»); l'ascolto sì */
const primoUso = () => !!S.oggiVuoto && guidaAttiva();
async function avviaPresenza(daTocco) {
  if (S.libere && (daTocco || !IOS)) maniLibere(true);          /* 20/12: su iPhone il microfono parte solo dopo un tocco */
  try { await S.primoGiro; } catch (e) {}
  if (!giornataDovuta() || primoUso()) { if (S.libere) statoVoce("", attesa()); return; }
  if (daTocco || J.audioOk) giornata({auto: true});
  else J.giornataAlTocco = true;                                 /* la farà al primo tocco (o al primo «buongiorno») */
}
/* primo tocco della visita: sblocca l'audio; se la giornata aspettava, parte */
function primoTocco(e) {
  if (S.fuori) return;
  sbloccaAudio();
  if (J.giornataAlTocco && giornataDovuta() && !(e && e.target && e.target.closest && e.target.closest("input, textarea, select, dialog, #st-scrivi"))) giornata({auto: true});
  J.giornataAlTocco = false;
  document.removeEventListener("click", primoTocco, true); document.removeEventListener("keydown", primoTocco, true);
}

/* ---------- pannelli ---------- */
/* unione 12/12: le sezioni sono più di 20. Sul telefono la barra in basso tiene Oggi, Officina, Occasioni, Stock (e la
   sezione aperta, se è un'altra) più «Altro», che apre il foglio con tutte le altre; su PC restano tutte in fila.
   Le sezioni tolte o rinominate «su misura» valgono anche nel foglio (si copiano i tasti della barra così come sono). */
const PRINCIPALI = ["oggi", "officina", "auto", "stock"];
const conAltro = () => telefono() && TABS.length > PRINCIPALI.length + 2;
/* ondata4-comodita-finale: con tutti i moduli le sezioni sono 23. Si dividono in 6 gruppi di argomento, uguali su
   telefono e PC: sul PC la barra diventa una colonna a sinistra con i gruppi (niente più fila che scorre di lato), sul
   telefono la barra in basso resta di 5 tasti e «Altro» apre il foglio con le sezioni divise per gruppo; in cima alla
   sezione aperta ci sono le sezioni sorelle (stesso gruppo) a un tocco. I tasti veri restano in #st-tabs, uno per
   sezione: Su misura li toglie, rinomina e riordina come prima (dentro il gruppo vale il suo ordine), e tutto il resto
   (foglio, sorelle) copia i tasti della barra così come sono. Una sezione di un modulo nuovo va in «Altro». */
/* chat-jarvis: la Chat (modulo studio_chat) sta nel gruppo Oggi, subito dopo Oggi */
const GRUPPI = [["oggi", "Oggi", "☀️", ["oggi", "chat", "agenda", "notifiche"]],
                ["officina", "Officina", "🔧", ["officina", "consegne", "magazzino"]],
                ["auto", "Auto", "🚗", ["stock", "auto", "permuta", "prezzi", "commercianti", "portali", "germania"]],
                ["clienti", "Clienti", "🙋", ["inbox", "assistente", "crm", "posta", "fatture", "conti"]],
                ["marketing", "Marketing", "📣", ["planner", "social", "video", "sito"]],
                ["altro", "Altro", "⚙️", ["su_misura", "memoria", "browser"]]];
const gruppoDi = k => GRUPPI.find(g => g[3].includes(k)) || GRUPPI[GRUPPI.length - 1];
const posTab = k => { const g = gruppoDi(k), i = g[3].indexOf(k); return GRUPPI.indexOf(g) * 100 + (i < 0 ? 50 : i); };
function rendiTabs() {
  const n = $("st-tabs"); if (!n) return;
  const altro = conAltro();
  n.classList.toggle("st-tabs-altro", altro);
  const qui = altro && !PRINCIPALI.includes(S.tab) ? (TABS.find(([k]) => k === S.tab) || [])[1] : null;
  /* l'ordine di base è quello dei gruppi; i titoli dei gruppi si vedono solo nella colonna del PC */
  const ord = TABS.map(([k, l], i) => [k, l, i]).sort((x, y) => posTab(x[0]) - posTab(y[0]) || x[2] - y[2]);
  const chiusi = gruppiChiusi();
  let h = "", gr = null;
  for (const [k, l] of ord) {
    const g = gruppoDi(k);
    if (g !== gr) { gr = g; h += `<button type="button" class="st-gr" data-gr="${esc(g[0])}" aria-expanded="${!chiusi.includes(g[0])}"><span aria-hidden="true">${esc(g[2])}</span>${esc(g[1])}</button>`; }
    const cl = !altro || PRINCIPALI.includes(k) ? "" : "st-sec";
    h += `<button data-tab="${k}" aria-current="${S.tab === k}"${cl ? ` class="${cl}"` : ""}>${l}</button>`;
  }
  n.innerHTML = h + (altro ? `<button type="button" class="st-altro-b${qui ? " qui" : ""}" data-altro aria-haspopup="dialog" aria-expanded="false" aria-controls="st-altro"${qui ? ` aria-label="Altro: ${esc(qui)}"` : ""}>Altro</button>` : "");
  chiudiAltro();
  sistemaGruppi();
  const b = n.querySelector('[aria-current="true"]');                  /* sul telefono la sezione scelta resta in vista */
  if (b && !telefono()) { if (b.offsetTop + b.offsetHeight > n.scrollTop + n.clientHeight || b.offsetTop < n.scrollTop) n.scrollTop = b.offsetTop - 40; }
  else if (b) { const rn = n.getBoundingClientRect(), rb = b.getBoundingClientRect(); if (rb.right > rn.right || rb.left < rn.left) n.scrollLeft += rb.left - rn.left - 16; }
}
/* i gruppi chiusi nella colonna del PC: scelti a mano (memoria) o, se la colonna non ci sta, chiusi da soli dal fondo
   (mai quello della sezione aperta) */
const gruppiChiusi = () => { const m = mem.get("studio.gruppi_chiusi"); return Array.isArray(m) ? m : (S.grAuto || []); };
function sistemaGruppi() {
  const n = $("st-tabs"); if (!n) return;
  /* l'ordine visto: gruppo per gruppo, e dentro il gruppo l'ordine dei tasti nella barra (anche quello di Su misura) */
  let i = 0;
  const pos = {}; GRUPPI.forEach((g, j) => { pos[g[0]] = j; });
  for (const el of n.children) {
    const k = el.dataset.tab, g = k ? gruppoDi(k)[0] : el.dataset.gr;
    const v = el.dataset.altro != null ? "9999" : String(pos[g] * 100 + (el.dataset.gr ? 0 : ++i));
    if (el.style.getPropertyValue("--st-o") !== v) el.style.setProperty("--st-o", v);
  }
  const att = gruppoDi(S.tab)[0], chiusi = gruppiChiusi();
  const vivi = {};
  n.querySelectorAll("button[data-tab]").forEach(b => { const g = gruppoDi(b.dataset.tab)[0]; if (!b.classList.contains("sm-via")) vivi[g] = (vivi[g] || 0) + 1;
    const via = g !== att && chiusi.includes(g);
    if (b.classList.contains("st-gr-via") !== via) b.classList.toggle("st-gr-via", via); });
  n.querySelectorAll("[data-gr]").forEach(t => { const g = t.dataset.gr, aperto = g === att || !chiusi.includes(g);
    if (t.getAttribute("aria-expanded") !== String(aperto)) t.setAttribute("aria-expanded", String(aperto));
    if (t.hidden !== !vivi[g]) t.hidden = !vivi[g]; });                  /* gruppo con tutte le sezioni tolte: niente titolo */
  /* misura stimata (righe da 30 px, titoli da 29, margini 24): uguale con o senza caratteri già caricati, niente salti */
  const stima = () => 24 + n.querySelectorAll(".st-gr:not([hidden])").length * 29 +
    [...n.querySelectorAll("button[data-tab]")].filter(b => !b.classList.contains("st-gr-via") && !b.classList.contains("sm-via")).length * 30;
  if (!telefono() && !Array.isArray(mem.get("studio.gruppi_chiusi")) && !S.grProvato && n.clientHeight > 100 && stima() > n.clientHeight) {
    S.grProvato = true;                                                   /* non ci sta: si chiudono Altro, poi Marketing */
    const auto = [];
    for (const g of ["altro", "marketing", "clienti"]) { if (g === att) continue; auto.push(g); S.grAuto = auto.slice(); sistemaGruppi(); if (stima() <= n.clientHeight) break; }
  }
  fratelli();
}
function apriGruppo(g) {
  const c = gruppiChiusi().slice(), i = c.indexOf(g);
  if (i >= 0) c.splice(i, 1); else c.push(g);
  mem.set("studio.gruppi_chiusi", c); S.grAuto = null; sistemaGruppi();
}
/* in cima alla sezione: le sezioni dello stesso gruppo (telefono), copiate dai tasti della barra (nomi e tolte di Su misura) */
function fratelli() {
  const m = document.querySelector(".st-main"), p = $("st-pannello"); if (!m || !p) return;
  let f = $("st-fratelli");
  const g = gruppoDi(S.tab);
  const tasti = [...document.querySelectorAll("#st-tabs button[data-tab]")].filter(b => gruppoDi(b.dataset.tab) === g && !b.classList.contains("sm-via"))
    .sort((a, b) => Number(a.style.getPropertyValue("--st-o")) - Number(b.style.getPropertyValue("--st-o")));
  const html = tasti.length < 2 ? "" : `<span class="st-fr-g" aria-hidden="true">${esc(g[2])} ${esc(g[1])}</span>` + tasti.map(b =>
    `<button type="button" data-tab="${esc(b.dataset.tab)}" aria-current="${S.tab === b.dataset.tab}"${b.dataset.suMisura ? ` data-su-misura="${esc(b.dataset.suMisura)}"` : ""}>${esc(b.textContent.trim())}</button>`).join("");
  if (!f) { f = document.createElement("nav"); f.id = "st-fratelli"; f.className = "st-fratelli"; m.insertBefore(f, p); }
  f.setAttribute("aria-label", "Sezioni di " + g[1]);
  if (f.innerHTML !== html) f.innerHTML = html;
  f.hidden = !html;
  const c = f.querySelector('[aria-current="true"]');
  if (c && f.scrollWidth > f.clientWidth) { const rf = f.getBoundingClientRect(), rc = c.getBoundingClientRect(); if (rc.right > rf.right || rc.left < rf.left) f.scrollLeft += rc.left - rf.left - 24; }
}
function apriAltro() {
  let f = $("st-altro");
  if (f && !f.hidden) return chiudiAltro();
  if (!f) { f = document.createElement("div"); f.id = "st-altro"; f.className = "st-altro"; f.setAttribute("role", "dialog");
    f.setAttribute("aria-label", "Altre sezioni"); document.body.appendChild(f); }
  const tasti = [...document.querySelectorAll("#st-tabs button[data-tab]")]
    .filter(b => !PRINCIPALI.includes(b.dataset.tab) && !b.classList.contains("sm-via"));
  /* ondata4-comodita-finale: divise per gruppo, con il titolo del gruppo; dentro, l'ordine della barra */
  f.innerHTML = `<div class="st-altro-in"><h2>Altre sezioni</h2>${GRUPPI.map(g => {
    const t = tasti.filter(b => gruppoDi(b.dataset.tab) === g);
    return t.length ? `<h3 class="st-altro-t"><span aria-hidden="true">${esc(g[2])}</span> ${esc(g[1])}</h3><div class="st-altro-g" role="group" aria-label="${esc(g[1])}">${t.map(b =>
      `<button type="button" data-tab="${esc(b.dataset.tab)}" aria-current="${S.tab === b.dataset.tab}">${esc(b.textContent.trim())}</button>`).join("")}</div>` : ""; }).join("")}</div>`;
  f.hidden = false; document.body.classList.add("st-altro-su");
  const b = document.querySelector("#st-tabs [data-altro]"); if (b) b.setAttribute("aria-expanded", "true");
}
function chiudiAltro() {
  const f = $("st-altro"); if (f) f.hidden = true; document.body.classList.remove("st-altro-su");
  const b = document.querySelector("#st-tabs [data-altro]"); if (b) b.setAttribute("aria-expanded", "false");
}
/* ondata4-giornata: i dati di una sezione valgono al massimo 30 secondi. Titolare (telefono e PC), meccanico e venditore
   cambiano le stesse cose da apparecchi diversi: prima Stock, Officina, Agenda e Magazzino restavano quelli della prima
   apertura fino a ricaricare la pagina (prezzi vecchi sul PC dopo il piano fatto dal telefono) */
const DATI_VALIDI_MS = 30000;
async function prendi(chiave, path) {
  S.datiAt = S.datiAt || {};
  if (!S.dati[chiave] || !(Date.now() - (S.datiAt[chiave] || 0) < DATI_VALIDI_MS)) {
    S.dati[chiave] = (await api(path)) || {}; S.datiAt[chiave] = Date.now();
  }
  return S.dati[chiave];
}
/* ondata4-giornata: dopo un'azione fatta (strumenti usati o un «sì») le sezioni già aperte si rileggono: un prezzo, una
   foto, un'auto comprata o una scheda cambiano più sezioni insieme (prima: solo quella dello strumento, es. «prezzi»,
   e lo Stock mostrava ancora i prezzi di prima). Le auto tedesche trovate in chat restano (non si rileggono). */
function datiVecchi(out) {
  if (!out || !(L(out.passi).length || out.esito || L(out.azioni_chiuse).length)) return;
  Object.keys(S.dati).forEach(k => { if (k !== "germania") delete S.dati[k]; });
}
let giroTab = 0;
/* comodo-aspetto: mentre arriva una sezione nuova si vede subito la sua "sagoma" (scheletro), mai una pagina vuota o
   quella di prima ferma; se si aggiorna la stessa sezione resta il contenuto, appena velato (aria-busy) */
const scheletro = () => `<div class="st-card st-scheletro st-wait" aria-hidden="true"><i class="h"></i><div class="st-num"><i></i><i></i><i></i></div>
  <i></i><i></i><i class="c"></i></div><div class="st-card st-scheletro st-wait" aria-hidden="true"><i class="h"></i><i></i><i class="c"></i></div>`;
async function rendiTab() {
  S.tab = tabValida(S.tab);
  rendiTabs();
  document.body.classList.remove("st-guida-orb");
  const p0 = $("st-pannello");
  if (!p0) return;
  const mio = ++giroTab;                                               /* tocchi veloci: vince l'ultima sezione scelta */
  const nuova = p0.dataset.tab !== S.tab;
  p0.setAttribute("aria-busy", "true");
  if (nuova && p0.dataset.tab && window.scrollY > 80) window.scrollTo({top: 0});
  const sagoma = nuova ? setTimeout(() => { if (mio === giroTab) p0.innerHTML = scheletro(); }, 180) : 0;
  let html;
  try {
    const base = {oggi: tabOggi, officina: tabOfficina, agenda: tabAgenda, magazzino: tabMagazzino, stock: tabStock, germania: tabGermania,
                  conti: EXTRA.conti || tabConti};                     /* 12/12: il modulo conti estende la scheda Conti */
    html = await (base[S.tab] || EXTRA[S.tab] || tabOggi)();
  } catch (e) {    /* comodo-aspetto + comodo-primo-uso: riquadro d'errore riconoscibile, frase semplice, un tasto Riprova */
    html = `<div class="st-card st-errore st-vuoto-box" role="alert"><p>${esc(umano(e))}</p><div class="st-azioni"><button class="st-btn" data-riprova data-tab="${esc(S.tab)}">Riprova</button></div></div>`;
  }
  clearTimeout(sagoma);
  const p = $("st-pannello");
  if (p && mio === giroTab) { const da = p.dataset.tab; p.innerHTML = html; p.dataset.tab = S.tab; p.removeAttribute("aria-busy");
    if (nuova) st3Entra(p, da, S.tab); }                              /* ondata3-animazioni: la sezione nuova entra morbida */
}
function rigaLavoro(l) {
  return `<div class="st-riga st-click" data-lavoro="${esc(l.id)}"><div class="t"><b>#${esc(l.numero)} · ${esc([l.marca, l.modello].filter(Boolean).join(" ") || "Veicolo")} ${esc(l.targa || "")}</b>
    <small>${esc([l.cliente, l.descrizione].filter(Boolean).join(" · "))}</small></div>
    <div class="n"><span class="st-tag ${esc(l.stato)}">${esc(STATI[l.stato] || l.stato || "")}</span>${l.ore_in_corso ? ' <span class="st-tag urg" title="Ore in corso">⏱ ore</span>' : ""}<br><small>${eur2(l.totale)}</small></div></div>`;
}
/* comodo-aspetto: i numeri di "Oggi" sono tasti che portano alla sezione; quelli che chiedono di fare qualcosa
   (pronti, sotto scorta, ferme) quando non sono zero hanno il bordo e "!" (si vedono anche senza colori) */
function tessera(n, testo, tab, attenzione) {
  const v = Number(n) || 0;
  return `<button type="button" class="${v ? (attenzione ? "att" : "") : "zero"}" data-tab="${tab}"><b>${num(v)}</b><small>${testo}</small></button>`;
}
const datoOk = x => { if (x instanceof Error) throw x; return x || {}; };
async function tabOggi() {
  const pre = S.pre; S.pre = null;                                     /* comodo-aspetto: all'avvio i dati partono insieme a /info */
  const [r, ag] = (await Promise.all(pre ? [pre.r, pre.ag] : [api("/api/studio/riepilogo"), api("/api/studio/agenda?giorno=oggi")])).map(datoOk);
  if (S.avvisiPronti) { const a = S.avvisiPronti; S.avvisiPronti = null; await a; }
  const av = S.avvisi, app = L(ag.appuntamenti);
  /* comodo-primo-uso: tutto vuoto (primo giorno) = niente sei "0", ma cosa si può fare e da dove partire */
  const vuoto = !Number(r.lavori_aperti) && !Number(r.auto_in_vendita) && !L(r.appuntamenti_oggi).length && !app.length && !av.length;
  S.oggiVuoto = vuoto;
  const lista = await daCompletare();
  const testa = guidaHtml();
  window.dispatchEvent(new CustomEvent("studio:today", {detail:r}));
  if (vuoto) return testa + benvenutoHtml(r) + lista;
  /* comodo-aspetto: con dei dati i numeri sono riquadri cliccabili che portano alla sezione */
  return testa + `<div class="st-card"><h2>Oggi${r.data ? ", " + esc(r.data) : ""}</h2><div class="st-num st-num-oggi">
      ${tessera(L(r.appuntamenti_oggi).length, "appuntamenti", "agenda")}
      ${tessera(r.lavori_aperti, "lavori aperti", "officina")}
      ${tessera(L(r.lavori_pronti_da_avvisare).length, "pronti da consegnare", "officina", true)}
      ${tessera(r.ricambi_sotto_scorta, "ricambi sotto scorta", "magazzino", true)}
      ${tessera(r.auto_in_vendita, "auto in vendita", "stock")}
      ${tessera(r.auto_ferme_oltre_60, "ferme da 60+ giorni", "stock", true)}</div>
      <div class="st-azioni"><button class="st-btn" data-az="briefing">🔊 Riepilogo a voce</button><button class="st-btn leggero" data-az="accetta">+ Accettazione</button></div></div>
    <div class="st-card"><h2>Agenda di oggi</h2>${app.length ? app.map(rigaApp).join("")
      : vuotoBox("Niente in agenda oggi. Per fissare un appuntamento di' «Tagliando per Rossi domani alle 9», oppure:",
                 '<button class="st-btn leggero" data-az="nuovo-app">+ Appuntamento</button>')}</div>
    <div class="st-card"><h2>Avvisi</h2>${av.length ? av.map(a => { const x = a.dati || {}; return `<div class="st-riga"><div class="t"><b>${esc(a.titolo)}</b><small>${esc(a.testo || "")}</small></div>
      <div class="n">${linkOk(x.whatsapp) ? `<a class="st-btn pic wa" href="${sicuro(x.whatsapp)}" target="_blank" rel="noopener">WhatsApp</a>` : ""}
      ${linkOk(x.link) ? `<a class="st-btn pic leggero" href="${sicuro(x.link)}" target="_blank" rel="noopener">Apri</a>` : ""}
      ${x.ricerca_auto ? `<button class="st-btn pic leggero" data-pro-via="${esc(x.ricerca_auto)}" data-pro-avviso="${esc(a.id)}">Non mi serve</button>` : ""}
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
      <p>Parlami come a un collega: ${S.libere ? "ti ascolto sempre, di' «Jarvis» e cosa ti serve (o tocca " + dove + ")" : "tocca " + dove + " e di' cosa ti serve"}, oppure scrivilo. Prima di fare cose importanti ti chiedo sempre «Confermi?».</p>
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
  /* unione jarvis-presente: l'ascolto è sempre acceso (puntino verde sul cerchio); il tocco resta come riserva */
  ["🎙️", "Parla o scrivi", () => S.libere ? `Ti ascolto sempre (il puntino verde sul cerchio): di' «Jarvis» e parla come con un collega. In officina con troppo rumore tocca ${telefono() ? "il cerchio in basso a destra" : "il cerchio a sinistra"} e parla.`
    : `Tocca ${telefono() ? "il cerchio in basso a destra" : "il cerchio a sinistra"} e parla come con un collega. Se hai le mani sporche, attiva «Ti ascolto sempre».`],
  /* ondata4-comodita-finale: le sezioni sono divise in gruppi (Oggi, Officina, Auto, Clienti, Marketing, Altro) */
  ["🗂️", "Le sezioni", () => telefono() ? "Nella barra in basso trovi Oggi, Officina, Stock e Occasioni; tutte le altre sono in «Altro», divise per argomento. In cima a ogni sezione trovi quelle vicine, a un tocco."
    : "A sinistra trovi tutte le sezioni, divise per argomento: Oggi, Officina, Auto, Clienti, Marketing e Altro. Ogni sezione ti dice cosa fare quando è vuota."],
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
/* ondata4-collegamenti: TUTTI i collegamenti del salone (WhatsApp, Gmail, notifiche, banca, social, dominio, Search Console,
   estensione, portali, codice del titolare) da /api/studio/collegamenti, con i passi «Come si fa» e «Chiedilo a Jarvis».
   Se il server non ha il modulo (o non risponde) resta la lista di prima, qui sotto. */
function listaCollegamenti(d) {
  const righe = L(d.righe), fatti = righe.filter(x => x.fatto), manca = righe.filter(x => !x.fatto);
  if (!righe.length || !manca.length) return "";
  const conPosta = TABS.some(([k]) => k === "posta");
  const tasto = x => x.chiave === "email" && conPosta ? `<button class="st-btn pic" data-posta-email>${x.nota ? "Ricollega" : "Collega email"}</button>`   /* 13/12 Unipile */
    : x.chiave === "gmail" && conPosta ? `<button class="st-btn pic" data-posta-gmail>${x.nota ? "Ricollega" : "Collega"}</button>`
    : x.chiave === "whatsapp" && conPosta ? `<button class="st-btn pic" data-posta-wa>${x.nota ? "Sistema" : "Collega"}</button>`
    : x.link ? `<a class="st-btn pic" href="${sicuro(x.link)}" target="_blank" rel="noopener">${x.chiave === "estensione" ? "Installa l'estensione" : "Come si installa"}</a>`   /* semplice: /estensione */
    : x.dove ? `<button class="st-btn pic" data-vai="${esc(x.dove)}">${x.nota ? "Sistema" : "Collega"}</button>` : "";
  const pct = Math.round(100 * fatti.length / righe.length);
  return `<div class="st-card st-lista st-coll-lista"><h2>Da completare <small>${num(fatti.length)} di ${num(righe.length)} fatti</small></h2>
    <div class="st-coll-barra" role="progressbar" aria-label="Collegamenti fatti" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${esc(pct)}"><i style="width:${esc(pct)}%"></i></div>
    ${manca.map(x => `<div class="st-riga st-coll" data-coll="${esc(x.chiave)}"><span class="st-lista-ic" aria-hidden="true">${esc(x.ic)}</span>
      <div class="t"><b>${esc(x.nome)}</b><small>${esc(x.cosa)}</small>${x.permessi ? `<small class="st-coll-perm">🔒 ${esc(x.permessi)}</small>` : ""}
        <details class="st-coll-passi"${S.collAperti && S.collAperti.has(x.chiave) ? " open" : ""}><summary>Come si fa (${num(L(x.passi).length)} passi)</summary>
          <ol>${L(x.passi).map(p => `<li>${esc(p)}</li>`).join("")}</ol>
          <button class="st-btn pic leggero" data-sugg="${esc(x.chiedi)}">🎙️ Guidami tu, un passo alla volta</button></details></div>
      <div class="n">${x.nota ? `<span class="st-tag urg">${esc(x.nota)}</span> ` : ""}${tasto(x)}</div></div>`).join("")}
    ${fatti.length ? `<p class="st-coll-fatti"><span aria-hidden="true">✓</span> Già fatti: ${esc(fatti.map(x => x.nome).join(", "))}</p>` : ""}
    ${L(d.in_preparazione).length ? `<p class="st-vuoto">Li sta preparando Skovo: ${esc(L(d.in_preparazione).map(x => x.nome).join(", "))}.</p>` : ""}
    <div class="st-azioni"><button class="st-btn pic leggero" data-sugg="Cosa manca da collegare?">Chiedi a Jarvis cosa manca</button>
      <button class="st-btn pic leggero" data-checklist-via>Lo faccio dopo: nascondi</button></div></div>`;
}
/* la sezione Oggi si ridisegna da sola (giornata, avvisi): «Come si fa» aperto resta aperto */
document.addEventListener("toggle", e => {
  const d = e.target, r = d && d.classList && d.classList.contains("st-coll-passi") ? d.closest("[data-coll]") : null;
  if (!r) return;
  S.collAperti = S.collAperti || new Set();
  if (d.open) S.collAperti.add(r.dataset.coll); else S.collAperti.delete(r.dataset.coll);
}, true);
async function daCompletare() {
  if (S.checklistVia || mem.get("studio.checklist_via")) return "";
  const ct = S.collTutti && Date.now() - S.collTutti.t < 60000 ? S.collTutti : null;        /* ondata4-collegamenti */
  const tutti = ct ? ct.d : await api("/api/studio/collegamenti").catch(() => null);
  if (tutti && Array.isArray(tutti.righe)) { if (!ct) S.collTutti = {t: Date.now(), d: tutti}; return listaCollegamenti(tutti); }
  const c = S.collegamenti && Date.now() - S.collegamenti.t < 60000 ? S.collegamenti : null;
  const [posta, notif] = c ? [c.posta, c.notif] : await Promise.all([
    TABS.some(([k]) => k === "posta") ? api("/api/studio/posta/collegamenti").catch(() => null) : null,
    TABS.some(([k]) => k === "notifiche") ? api("/api/studio/notifiche").catch(() => null) : null]);
  if (!c) S.collegamenti = {t: Date.now(), posta, notif};
  const righe = [];
  if (posta) {
    righe.push({ic: "💬", nome: "WhatsApp aziendale", cosa: "I messaggi dei clienti arrivano qui, già letti e con la risposta pronta.",
                fatto: !!posta.whatsapp, tasto: '<button class="st-btn pic" data-posta-wa>Collega</button>'});
    if (posta.unipile_disponibile || posta.unipile)
      righe.push({ic: "📧", nome: "Email del salone", cosa: "Leggo le email e preparo le risposte: partono dalla tua casella quando tocchi «Invia».",
                  fatto: !!posta.unipile && posta.unipile.stato !== "errore", nota: posta.unipile && posta.unipile.stato === "errore" ? "Da ricollegare" : "",
                  tasto: `<button class="st-btn pic" data-posta-email>${posta.unipile ? "Ricollega" : "Collega email"}</button>`});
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
      <div class="t"><b>${esc(x.nome)}</b><small>${esc(x.cosa)}</small>${x.permessi ? `<small class="st-coll-perm">🔒 ${esc(x.permessi)}</small>` : ""}</div>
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
      ${ric.map(r => { const poco = r.quantita <= r.scorta_min && r.scorta_min > 0;      /* comodo-aspetto: "sotto scorta" sotto il nome */
        return `<tr${poco ? ' class="st-poco"' : ""}><td>${esc(r.descrizione)}${poco ? ' <span class="st-tag urg">sotto scorta</span>' : ""}<br><small>${esc([r.codice, r.fornitore, r.ubicazione].filter(Boolean).join(" · "))}</small></td>
        <td class="n">${num(r.quantita)}</td><td class="n">${eur2(r.costo)}</td><td class="n">${eur2(r.prezzo)}</td></tr>`; }).join("")}</table>`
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
    ${auto.map(a => `<tr data-pg-auto="${esc(a.id)}" data-pg-prezzo="${esc(a.prezzo ?? "")}" data-pg-nome="${esc([a.marca, a.modello].filter(Boolean).join(" "))}" data-pg-targa="${esc(a.targa || "")}"><td><div class="st-stock-riga">${L(a.foto).length && /^\/salone-foto\//.test(a.foto[0]) ? `<button type="button" class="st-stock-foto" data-stock-foto="${esc(a.id)}" title="Vedi le ${esc(L(a.foto).length)} foto"><img src="${sicuro(a.foto[0])}" alt="Foto di ${esc(a.marca)} ${esc(a.modello)}" loading="lazy"><small>${esc(L(a.foto).length)} foto</small></button>` : '<span class="st-stock-foto vuota" title="Questa auto non ha ancora foto">nessuna foto</span>'}<div class="st-stock-nome"><b>${esc(a.marca)} ${esc(a.modello)}</b> ${a.stato === "bozza" ? '<span class="st-tag urg" title="Salvata ma non ancora in vendita: completala e mettila in vendita">bozza</span> ' : ""}<small>${esc(a.anno || "")} · ${num(a.km)} km</small></div></div>${portaliPrezzo(a.portali)}</td>
      <td class="n">${a.giorni > 60 ? `<span class="st-tag urg" title="Ferma da più di 60 giorni">${num(a.giorni)} gg</span>` : num(a.giorni)}</td><td class="n">${eur(a.prezzo)}</td>
      <td class="n">${eur(a.margine_previsto)}</td></tr>`).join("")}</table>` : '<p class="st-vuoto">Nessuna auto in vendita.</p>'}
    <p class="st-vuoto">Prezzo o venduta: tocca il tasto sotto l'auto (ti chiedo un sì), dillo all'assistente o usa il <a href="/gestionale">gestionale</a>.</p></div>`;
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
/* ondata 3 manuale: nella scheda UNA azione principale, fissa in basso a portata di pollice, secondo lo stato
   (Inizia, Pronta, Fattura, Consegna); le altre stanno in «Altro» (sul telefono si apre con un tocco, sul PC sono in fila).
   Fatturata = stato "fatturato" O numero di fattura (consegnata dopo la fattura): mai più righe, stati o un'altra fattura. */
const fatturataL = l => l.stato === "fatturato" || !!l.fattura_numero;
function azionePrimaria(l, lid) {
  if (l.stato === "annullato") return null;
  if (fatturataL(l)) return l.stato === "consegnato"
    ? {k: "scarica", html: `<button class="st-btn st-lav-primo" data-scarica="/api/studio/lavori/${encodeURIComponent(l.id)}/fattura.xml">⬇ Scarica fattura ${esc(l.fattura_numero)}/${esc(l.fattura_anno)}</button>`}
    : {k: "consegna", html: `<button class="st-btn st-lav-primo" data-stato="consegnato" data-lav="${lid}">✓ Consegna</button>`};
  if (l.stato === "aperto") return {k: "inizia", html: `<button class="st-btn st-lav-primo" data-ore="inizia" data-lav="${lid}">▶ Inizia</button>`};
  if (l.stato === "in_lavorazione" || l.stato === "attesa_ricambi") return {k: "pronto", html: `<button class="st-btn st-lav-primo" data-stato="pronto" data-lav="${lid}">✓ Pronta</button>`};
  return {k: "fattura", html: `<button class="st-btn st-lav-primo" data-fattura="${lid}">€ Fattura</button>`};
}
async function apriLavoro(id) {
  const d = (await api("/api/studio/lavori/" + encodeURIComponent(id))) || {};
  const l = d.lavoro || {}, v = d.veicolo || {}, c = d.cliente || {}, lid = esc(l.id ?? id);
  const fatt = fatturataL(l);
  const ops = L(((S.info || {}).impostazioni || {}).operatori).map(o => typeof o === "string" ? o : (o && o.nome) || "").filter(Boolean);
  const corpo = `<p><b>${esc([v.marca, v.modello, v.targa].filter(Boolean).join(" ") || "Veicolo")}</b>${c.nome ? " · " + esc(c.nome) : ""} ${c.telefono ? "· ✆" : ""}<br>
      ${esc(l.descrizione || "")}<br><span class="st-tag ${esc(l.stato)}">${esc(STATI[l.stato] || l.stato || "")}</span> · ore ${dec(d.ore ?? 0)}</p>
    <table class="st-tab"><tr><th>Riga</th><th class="n">Q.tà</th><th class="n">Prezzo</th><th></th></tr>
      ${L(d.righe).map(r => `<tr><td>${esc(r.descrizione)}${r.stato && r.stato !== "ok" ? ` <span class="st-tag urg">${esc(String(r.stato).replace("_", " "))}</span>` : ""}</td>
        <td class="n">${dec(r.quantita)}</td><td class="n">${eur2(r.prezzo_unit)}</td><td class="n">${r.id && !fatt ? `<button class="st-btn pic leggero" data-riga-via="${esc(r.id)}" data-lav="${lid}" aria-label="Togli la riga">✕</button>` : ""}</td></tr>`).join("")}
      <tr><td colspan="2"><b>Imponibile</b></td><td class="n">${eur2(d.imponibile)}</td><td></td></tr>
      <tr><td colspan="2">IVA ${num(d.aliquota_iva)}%</td><td class="n">${eur2(d.iva)}</td><td></td></tr>
      <tr class="st-totale"><td colspan="2"><b>Totale</b></td><td class="n"><b>${eur2(d.totale)}</b></td><td></td></tr></table>
    ${!fatt && l.stato !== "annullato" ? `<form class="st-form" id="st-riga-form" data-lav="${lid}">
      <label class="st-campo">Tipo<select name="tipo"><option value="ricambio">Ricambio</option><option value="manodopera">Manodopera (ore)</option><option value="altro">Altro</option></select></label>
      ${campo("descrizione", "Descrizione")}${campo("codice", "Codice")}${campo("quantita", "Quantità", 1, "number")}${campo("prezzo", "Prezzo € (IVA escl.)", "", "number")}
      ${campo("costo", "Costo €", "", "number")}<div class="st-campo"><span>&nbsp;</span><button class="st-btn" type="submit">Aggiungi</button></div></form>` : ""}`;
  const primo = azionePrimaria(l, lid);
  const k = primo ? primo.k : "";
  const sel = !fatt && l.stato !== "annullato" ? `<select id="st-op" class="st-chip" aria-label="Operatore">${["", ...ops].map(o => `<option value="${esc(o)}">${o ? esc(o) : "Operatore"}</option>`).join("")}</select>` : "";
  const altro = [
    k !== "inizia" ? sel : "",
    !fatt && l.stato !== "annullato" ? (k !== "inizia" ? `<button class="st-btn leggero" data-ore="inizia" data-lav="${lid}">▶ Inizia ore</button>` : "")
      + `<button class="st-btn leggero" data-ore="ferma" data-lav="${lid}">■ Ferma ore</button>` : "",
    ...(fatt ? [] : ["in_lavorazione", "attesa_ricambi", "pronto", "consegnato"].filter(s => s !== l.stato && !(k === "pronto" && s === "pronto"))
      .map(s => `<button class="st-btn leggero" data-stato="${s}" data-lav="${lid}">${STATI[s]}</button>`)),
    `<button class="st-btn leggero" data-msg="${lid}">Messaggio al cliente</button>`,
    fatt ? (k !== "scarica" ? `<button class="st-btn leggero" data-scarica="/api/studio/lavori/${encodeURIComponent(l.id)}/fattura.xml">Scarica fattura ${esc(l.fattura_numero)}/${esc(l.fattura_anno)}</button>` : "")
      : (k !== "fattura" && l.stato !== "annullato" ? `<button class="st-btn leggero" data-fattura="${lid}">€ Fattura</button>` : "")].filter(Boolean).join("");
  const piede = `<div id="st-lav-out" class="st-lav-out" role="status"></div>
    <div class="st-lav-altro" id="st-lav-altro" role="group" aria-label="Altre azioni">${altro}</div>
    <div class="st-lav-barra">${k === "inizia" ? sel : ""}${primo ? primo.html : ""}
      <button type="button" class="st-btn leggero st-lav-altro-b" data-lav-altro aria-expanded="false" aria-controls="st-lav-altro">Altro ▾</button></div>`;
  const dlg = finestra(`Scheda #${l.numero ?? ""}`, corpo, piede);
  dlg.classList.add("st-dlg-lav"); dlg.dataset.stato = l.stato || "";
  return dlg;
}
/* ondata 3 manuale: fattura bloccata per i dati del cliente -> subito un mini-modulo con SOLO i campi che mancano
   (controllo del codice fiscale e della partita IVA come lo SDI); salvati i dati, la fattura riparte da sola
   (il «Sì, emetti» è già stato detto). */
const CF_DISP = Object.fromEntries([..."0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"].map((ch, i) =>
  [ch, [1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 2, 4, 18, 20, 11, 3, 6, 8, 12, 14, 16, 10, 22, 25, 24, 23][i]]));
function pivaOk(p) {
  p = String(p || "").replace(/[\s.-]/g, "").toUpperCase().replace(/^IT(?=\d{11}$)/, "");
  if (!/^\d{11}$/.test(p) || p === "00000000000") return false;
  let s = 0; for (let i = 0; i < 10; i++) { let n = +p[i]; if (i % 2) { n *= 2; if (n > 9) n -= 9; } s += n; }
  return (10 - s % 10) % 10 === +p[10];
}
function cfOk(c) {
  c = String(c || "").replace(/[\s.-]/g, "").toUpperCase();
  if (/^\d{11}$/.test(c)) return pivaOk(c);
  if (!/^[A-Z]{6}[0-9LMNPQRSTUV]{2}[A-EHLMPRST][0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{3}[A-Z]$/.test(c)) return false;
  let s = 0; for (let i = 0; i < 15; i++) { const ch = c[i]; s += i % 2 === 0 ? CF_DISP[ch] : (/\d/.test(ch) ? +ch : ch.charCodeAt(0) - 65); }
  return String.fromCharCode(65 + s % 26) === c[15];
}
/* il campo "codice fiscale o partita IVA": 16 caratteri = persona, 11 cifre (anche con IT davanti) = azienda */
function erroreFiscale(nome, v) {
  v = String(v || "").trim();
  if (!v) return "scrivilo qui";
  const x = v.replace(/[\s.-]/g, "").toUpperCase();
  if (nome === "cf_piva" || nome === "codice_fiscale" || nome === "piva") {
    if (/^(IT)?\d+$/.test(x)) return pivaOk(x) ? "" : (x.replace(/^IT/, "").length !== 11 ? "la partita IVA ha 11 cifre" : "la partita IVA non torna: ricontrolla le cifre");
    if (nome === "piva") return "la partita IVA ha 11 cifre";
    return x.length !== 16 ? "il codice fiscale ha 16 caratteri" : (cfOk(x) ? "" : "il codice fiscale non torna: ricontrolla una lettera");
  }
  if (nome === "cap") return /^\d{5}$/.test(x) ? "" : "il CAP ha 5 cifre";
  if (nome === "provincia") return /^[A-Za-zÀ-ú' -]{2,}$/.test(v) ? "" : "la sigla, per esempio MI";
  return "";
}
const ETI_FISC = {codice_fiscale: ["Codice fiscale o partita IVA", "cf_piva", 'autocapitalize="characters" autocomplete="off" spellcheck="false" maxlength="20"'],
  piva: ["Partita IVA", "cf_piva", 'inputmode="numeric" autocomplete="off" maxlength="16"'],
  indirizzo: ["Via e numero", "indirizzo", 'autocomplete="street-address" maxlength="200"'],
  cap: ["CAP", "cap", 'inputmode="numeric" autocomplete="postal-code" maxlength="5"'],
  comune: ["Comune", "comune", 'autocomplete="address-level2" maxlength="120"'],
  provincia: ["Provincia (sigla)", "provincia", 'autocapitalize="characters" autocomplete="address-level1" maxlength="30"']};
function moduloFiscale(lid, o) {
  const box = $("st-lav-out");
  const campi = L(o.campi).filter(k => ETI_FISC[k]);
  if (!box || !campi.length || o.cliente_id == null) return false;
  const visti = new Set();
  const righe = campi.map(k => ETI_FISC[k]).filter(([, n]) => !visti.has(n) && visti.add(n)).map(([et, n, extra]) =>
    `<label class="st-campo${n === "indirizzo" || n === "cf_piva" ? " largo" : ""}">${esc(et)}<input name="${n}" ${extra} aria-describedby="st-fisc-e-${n}"><small class="st-fisc-err" id="st-fisc-e-${n}" aria-live="polite"></small></label>`).join("");
  box.innerHTML = `<form class="st-form st-fisc" id="st-fisc-form" data-cliente="${esc(o.cliente_id)}" data-lav="${esc(lid)}" novalidate>
    <p class="st-campo largo st-fisc-t">${o.sbagliati ? "Questi dati" : "Mi mancano questi dati"} di <b>${esc(o.cliente || "questo cliente")}</b>${o.sbagliati ? " non tornano" : ""}: li scrivi qui e faccio la fattura.</p>
    ${righe}<div class="st-campo largo"><button class="st-btn ok" type="submit">Salva e fai la fattura</button></div></form>`;
  const f = $("st-fisc-form"); const primo = f && f.querySelector("input");
  if (primo) try { primo.focus({preventScroll: true}); } catch (e) {}
  return true;
}
async function emettiFattura(lid, zero) {
  const box = $("st-lav-out");
  let o;
  try { o = (await api(`/api/studio/lavori/${encodeURIComponent(lid)}/fattura`, {body: zero ? {righe_a_zero: true} : {}})) || {}; }
  catch (err) { if (box) box.innerHTML = `<p>${esc(err.message)}</p>`; throw err; }
  if (!o.ok) {
    if (moduloFiscale(lid, o)) return;
    /* comodo-officina-conti (ondata 3): ricambi a 0 € -> si sistema il prezzo o si conferma con un tocco */
    if (box) box.innerHTML = `<p>${esc(o.motivo || "Fattura non emessa")}</p>` + (o.senza_prezzo && !zero
      ? `<p><button class="st-btn pic" data-fattura-zero="${esc(lid)}">Sì, vanno a 0 €: emetti</button></p>` : ""); return;
  }
  toast(`Fattura ${o.numero || ""} emessa`, "ok"); delete S.dati.officina; return apriLavoro(lid);
}
async function salvaFiscali(f) {
  const dati = {}; let errati = 0;
  for (const el of f.querySelectorAll("input[name]")) {
    const e = erroreFiscale(el.name, el.value);
    const out = $("st-fisc-e-" + el.name); if (out) out.textContent = e;
    el.setAttribute("aria-invalid", e ? "true" : "false");
    if (e) { if (!errati) try { el.focus(); } catch (x) {} errati++; continue; }
    const v = el.value.trim();
    if (el.name === "cf_piva") dati[/^(IT)?\d{11}$/i.test(v.replace(/[\s.-]/g, "")) ? "piva" : "codice_fiscale"] = v;
    else dati[el.name] = v;
  }
  if (errati) return;
  const o = (await api(`/api/studio/clienti/${encodeURIComponent(f.dataset.cliente)}/fiscali`, {body: dati})) || {};
  if (!o.ok) {
    for (const [k, msg] of Object.entries(o.errori || {})) {
      const n = k === "codice_fiscale" || k === "piva" ? "cf_piva" : k;
      const out = $("st-fisc-e-" + n); if (out) out.textContent = msg;
      const el = f.elements[n]; if (el) el.setAttribute("aria-invalid", "true");
    }
    if (!o.errori) toast(o.motivo || "Dati non salvati", "errore");
    return;
  }
  toast("Dati salvati: faccio la fattura", "ok");
  return emettiFattura(f.dataset.lav);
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
  /* comodo-voce: toccando la frase capita (o la mia domanda) la si corregge a mano */
  if (e.target.closest && e.target.closest(".st-gio-orb")) return tocco();   /* il cerchio della giornata: fermati / ti ascolto */
  const mia = e.target.closest && e.target.closest("#st-chat .st-msg.io, #st-sentito");
  if (mia && $("st-testo")) { $("st-testo").value = mia.textContent.replace(/^«|»$/g, ""); try { $("st-testo").focus(); } catch (x) {} return; }
  const t = e.target.closest("button, [data-lavoro], [data-tab]");
  /* 14/12: il pannello stesso porta data-tab (la scheda aperta): un tocco su un campo o sul testo NON deve ridisegnarlo,
     se no il campo perde il cursore e non si riesce a scrivere (riquadro «Cosa deve sapere», risposte, moduli) */
  if (!t || t.id === "st-pannello" || (t.tagName !== "BUTTON" && e.target.closest("input, textarea, select, label, [contenteditable]"))) return;
  /* un tasto alla volta: con i guanti o le mani sporche il doppio tocco è facile (due fatture, due ordini…) */
  const blocca = t.tagName === "BUTTON" && !(t.type === "submit" && t.form) && !t.dataset.tab && !("chiudi" in t.dataset);
  if (blocca) { t.disabled = true; t.setAttribute("aria-busy", "true"); }   /* comodo-aspetto: il tasto mostra subito che lavora */
  try { await clic(t); } catch (err) { toast(umano(err), "errore"); }      /* comodo-primo-uso: in parole semplici */
  finally { if (blocca) { t.disabled = false; t.removeAttribute("aria-busy"); } }
});
async function clic(t) {
  const ds = t.dataset;
  if ("altro" in ds) return apriAltro();
  if (ds.gr) return apriGruppo(ds.gr);                                   /* ondata4-comodita-finale: gruppo aperto/chiuso */
  if (ds.tab) { chiudiAltro(); S.tab = ds.tab; mem.set("studio.tab", S.tab); return rendiTab(); }
  if ("chiudi" in ds) return chiudi();
  if (ds.conferma) return decidi(ds.conferma, true);
  if (ds.annulla) return decidi(ds.annulla, false);
  if (ds.scarica) return scarica(ds.scarica, "fattura.xml");
  if (ds.stockFoto) {                                                    /* 14/12: le foto dell'annuncio, grandi */
    const a = L((S.dati.stock || {}).auto).find(x => String(x.id) === ds.stockFoto) || {};
    const ff = L(a.foto).filter(u => /^\/salone-foto\//.test(u));
    return finestra(`${esc(a.marca || "")} ${esc(a.modello || "")} · ${ff.length} foto`, `<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:10px">${ff.map((u, i) =>
      `<a href="${sicuro(u)}" target="_blank" rel="noopener"><img src="${sicuro(u)}" alt="Foto ${i + 1}" loading="lazy" style="width:100%;aspect-ratio:4/3;object-fit:cover;border-radius:10px;display:block"><small>${i === 0 ? "Copertina" : "Foto " + (i + 1)}</small></a>`).join("")}</div>`);
  }
  if (ds.sugg) { if ($("st-jarvis")) $("st-jarvis").classList.add("aperto"); return chiedi(ds.sugg); }
  if (ds.voceAz === "zitto") { if (G.attiva) return interrompi(); fermaParlato(); statoVoce("", attesa()); return; }
  if (ds.gio === "basta") return interrompi();
  if (ds.gio === "chiudi") return chiudiPalco();
  if (ds.gio === "si" || ds.gio === "no") return rispostaProposta(ds.gio === "si");
  if (ds.voceAz === "ripeti") { if (S.ultimaVoce) parla(S.ultimaVoce); return; }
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
    toast(ds.ore === "inizia" ? "Ore partite" : (o.ok ? `Fermate: ${dec(o.ore)} h` : "Nessun lavoro in corso"), ds.ore === "inizia" || o.ok ? "ok" : ""); delete S.dati.officina; return apriLavoro(ds.lav); }
  if (ds.stato) { const o = (await api(`/api/studio/lavori/${id(ds.lav)}/stato`, {body: {stato: ds.stato}})) || {}; delete S.dati.officina; await apriLavoro(ds.lav);
    if (o.messaggio_cliente) mostraLinks($("st-lav-out"), o.messaggio_cliente); rendiTab(); return; }
  if (ds.msg) { const o = await api(`/api/studio/lavori/${id(ds.msg)}/messaggio`, {body: {}}); return mostraLinks($("st-lav-out"), o); }
  /* fattura: il tasto chiede e basta; emette solo "Sì, emetti" (un doppio tocco non fattura per sbaglio) */
  if ("lavAltro" in ds) { const g = $("st-lav-altro"), on = !(g && g.classList.contains("aperto"));   /* ondata 3 manuale */
    if (g) g.classList.toggle("aperto", on); t.setAttribute("aria-expanded", on ? "true" : "false"); t.textContent = on ? "Chiudi ▴" : "Altro ▾"; return; }
  if (ds.fattura) { const box = $("st-lav-out"), g = $("st-lav-altro");
    if (g && g.classList.contains("aperto")) { g.classList.remove("aperto"); const b = document.querySelector("[data-lav-altro]"); if (b) { b.setAttribute("aria-expanded", "false"); b.textContent = "Altro ▾"; } }
    if (box) box.innerHTML = `<p>Emetto la fattura elettronica? <button class="st-btn ok pic" data-fattura-si="${esc(ds.fattura)}">Sì, emetti</button></p>`; return; }
  if (ds.fatturaSi || ds.fatturaZero) return emettiFattura(ds.fatturaSi || ds.fatturaZero, !!ds.fatturaZero);
  if (ds.az === "briefing") return giornata({});
  if (ds.az === "accetta" || ds.az === "nuovo-lavoro") return finestraAccetta();
  if (ds.az === "nuovo-app") return finestraAppuntamento();
  if (ds.az === "carica") return finestraCarica();
  if (ds.az === "ordine-scorta" || ds.az === "ordine-schede") {
    const o = (await api("/api/studio/ordini", {body: ds.az === "ordine-scorta" ? {sotto_scorta: true} : {}})) || {};
    toast(o.ok ? `Bozza d'ordine ${o.ordine_id} pronta` : (o.motivo || "Ordine non preparato"), o.ok ? "ok" : ""); delete S.dati.magazzino; return rendiTab();
  }
  if (ds.az === "caccia-de") { const f = datiForm($("st-de-form")); if (!f.marca) return toast("Scrivi almeno la marca");
    const o = (await api("/api/studio/cacce", {body: {...f, paese: "DE"}})) || {}; return toast(o.ok ? "Ti avviso quando esce" : (o.errore || "Non salvata"), o.ok ? "ok" : "errore"); }
  if (t.id === "st-avvisi-btn") { S.tab = "oggi"; mem.set("studio.tab", S.tab); return rendiTab(); }
}
/* ondata 3 manuale: il mini-modulo dei dati fiscali dice subito se un campo non torna (all'uscita dal campo) */
document.addEventListener("focusout", e => {
  const el = e.target; if (!el || !el.closest || !el.closest("#st-fisc-form") || !el.name || !el.value.trim()) return;
  const m = erroreFiscale(el.name, el.value), out = $("st-fisc-e-" + el.name);
  if (out) out.textContent = m; el.setAttribute("aria-invalid", m ? "true" : "false");
});
document.addEventListener("submit", async e => {
  const f = e.target; e.preventDefault();
  if (f.id === "st-scrivi") {
    if (S.occupato) return toast("Aspetta la risposta di prima");
    const v = $("st-testo").value; $("st-testo").value = ""; return chiedi(v);
  }
  if (f.dataset.invio) return;                                        /* già in viaggio: niente doppioni */
  const tasti = [...f.querySelectorAll("button[type=submit]")];
  f.dataset.invio = "1"; tasti.forEach(b => { b.disabled = true; b.setAttribute("aria-busy", "true"); });
  try { await invia(f); St4.bozzaVia(f); } catch (err) { toast(umano(err), "errore"); }   /* ondata4-telefoni: salvato, via la bozza */
  finally { delete f.dataset.invio; tasti.forEach(b => { b.disabled = false; b.removeAttribute("aria-busy"); }); }
});
async function invia(f) {
  if (f.id === "st-fisc-form") return salvaFiscali(f);                /* ondata 3 manuale */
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
    toast(o.lavoro ? "Scheda aperta" : "Cliente e veicolo salvati", "ok"); return rendiTab();
  }
  if (f.id === "st-app-form") { const a = datiForm(f); if (a.quando) a.quando = a.quando.replace("T", " ");
    const o = (await api("/api/studio/agenda", {body: a})) || {}; mostraLinks($("st-app-out"), o); delete S.dati.agenda; rendiTab(); return toast("Appuntamento fissato", "ok"); }
  if (f.id === "st-car-form") { await api("/api/studio/magazzino", {body: datiForm(f)}); chiudi(); delete S.dati.magazzino; toast("Caricato", "ok"); return rendiTab(); }
}
document.addEventListener("change", e => {
  if (e.target.id === "st-libretto" && e.target.files[0]) { leggiLibretto(e.target.files[0]); e.target.value = ""; }
  if (e.target.id === "st-libere") maniLibere(e.target.checked);
  if (e.target.id === "st-parola") { S.parola = e.target.checked; mem.set("studio.parola", S.parola); }
});

/* ---------- avvio ---------- */
async function avvio() {
  if (!S.token) return mostraLogin();
  legaVoce($("st-orb"), false); legaVoce($("st-fab"), true);                 /* tocco breve o premi e parla */
  $("st-jarvis-chiudi").addEventListener("click", () => $("st-jarvis").classList.remove("aperto"));
  $("st-sugg").innerHTML = SUGG.map(s => `<button class="st-chip" data-sugg="${esc(s)}">${esc(s)}</button>`).join("");
  $("st-parola").checked = S.parola;
  $("st-toast").addEventListener("click", () => { $("st-toast").hidden = true; });
  /* comodo-aspetto: le sezioni si vedono subito (niente salto quando arrivano) e i dati di "Oggi" e gli avvisi partono
     insieme a /info: un solo giro di attesa invece di due, e "Oggi" si disegna una volta sola */
  const salvata = "oggi";
  S.tab = typeof salvata === "string" && salvata ? salvata : "oggi"; rendiTabs();
  if (S.tab === "oggi") S.pre = {r: api("/api/studio/riepilogo").catch(e => e), ag: api("/api/studio/agenda?giorno=oggi").catch(e => e)};
  S.avvisiPronti = leggiAvvisi("avvio");
  /* 20/12: voce dal vivo (pagina /studio/voce, stessa app): il tasto compare solo a chi ce l'ha */
  try { S.info = (await api("/api/studio/info")) || {}; }
  catch (e) {
    if (S.fuori) return;
    const m = document.querySelector(".st-main"); if ($("st-fab")) $("st-fab").hidden = true;
    if (m) m.innerHTML = `<div class="st-card st-login"><h2>Studio</h2><p>${esc(e.message)}</p><a class="st-btn" href="/">Torna al sito</a></div>`;
    return;
  }
  $("st-salone").textContent = S.info.salone || "";
  S.tab = "oggi";                            /* ora ci sono anche le schede dei moduli */
  S.voceServer = !!S.info.voce;
  if (!S.info.ai) bolla("L'assistente non è ancora attivo: le sezioni funzionano già.", "lui");
  if (S.tab !== "oggi") S.pre = null;
  S.primoGiro = rendiTab();                                          /* unione 12/12: la presenza aspetta la prima Oggi */
  await S.avvisiPronti;
  /* comodo-jarvis-presente: il riepilogo del mattino ora è la giornata detta e mostrata (presenza, più sotto) */
  S.giro = setInterval(() => leggiAvvisi(false), 60000);
  seguitiGiro(2500, true);                   /* 15/12: lavori lunghi ancora in corso (o finiti mentre la pagina era chiusa) */
  /* comodo-jarvis-presente: ascolto sempre acceso e saluto della giornata (vedi presenza) */
  if ($("st-libere")) $("st-libere").checked = S.libere;
  document.addEventListener("click", primoTocco, true); document.addEventListener("keydown", primoTocco, true);
  /* 20/12 (titolare: «su iPhone resta in ascolto anche a schermata chiusa, e quando rientro dice ti ascolto»): fuori
     dall'app il microfono si spegne DAVVERO (riconoscimento, registrazione e flusso del microfono, così sparisce il
     pallino arancione) e la voce si ferma; al rientro non riparte da solo: si tocca il cerchio. */
  const spegniMicrofono = window.StudioSpegniMic = () => {
    clearTimeout(J.tRip); clearInterval(V.timer);
    if (V.riconosce) { const r = V.riconosce; V.riconosce = null; try { r.abort(); } catch (e) {} }
    try { if (V.rec && V.rec.state !== "inactive") V.rec.stop(); } catch (e) {}
    V.parlando = false;
    try { if (V.stream) V.stream.getTracks().forEach(t => t.stop()); } catch (e) {}
    try { if (V.ctx && V.ctx.close) V.ctx.close().catch(() => {}); } catch (e) {}
    V.stream = null; V.ctx = null; V.an = null;
    try { fermaParlato(); } catch (e) {}
    J.attivo = false; J.finestra = 0; segnaPresente();
  };
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") { spegniMicrofono(); return; }
    if (!S.fuori) statoVoce("", "Tocca il cerchio e parla");
  });
  addEventListener("pagehide", spegniMicrofono);
  document.addEventListener("keydown", e => { if (e.key === "Escape" && $("st-gio") && !$("st-gio").hidden && !$("st-dlg").open) chiudiPalco(); });
  presenza();
  /* barra spaziatrice: premuta e lasciata = tocco; tenuta giù = premi e parla */
  document.addEventListener("keydown", e => { if (e.code === "Space" && e.target === document.body) { e.preventDefault(); if (!e.repeat) premi({}); } });
  document.addEventListener("keyup", e => { if (e.code === "Space" && e.target === document.body) { e.preventDefault();
    if (P.tieni) rilascia(); else if (P.t) { clearTimeout(P.t); P.t = null; tocco(); } } });
}
window.Studio = {api, esc, eur, eur2, num, toast, finestra, chiudi, bolla, parla, chiedi, rendiTab, registraTab, linkHtml, mem, S, $, mostraRisposta, statoVoce, vaiA};
Object.assign(window.Studio, {finestraAccetta, apriLavoro});
window.Studio.gruppoDi = k => gruppoDi(k)[0];                          /* ondata4-comodita-finale: gruppo di una sezione */
/* ondata 3 manuale: la fattura bloccata dalla lista (Passaggi) apre la scheda con il mini-modulo dei dati che mancano */
Object.assign(window.Studio, {cfOk, pivaOk, erroreFiscale, fatturaBloccata: async (lid, o) => { await apriLavoro(lid); if (!moduloFiscale(lid, o || {})) { const b = $("st-lav-out"); if (b) b.textContent = (o && o.motivo) || "Fattura non emessa"; } }});      /* comodo-passaggi: scorciatoie e ricerca unica */
/* unione 12/12: un modulo propone una cosa ("Vuoi che ti ricordi di comprarli?"): il «sì» detto (o toccato) manda p.si a
   Jarvis, il «no» la lascia cadere. Stesso meccanismo delle proposte della giornata (rispostaProposta). */
/* chat-jarvis: con la Chat aperta l'ascolto sempre acceso si ferma (quello che si dice in officina non finisce nella
   conversazione a voce mentre si scrive); chiusa la Chat riparte com'era. Non tocca la scelta salvata («Ti ascolto sempre»). */
window.Studio.zittisci = on => {
  if (on) {
    if (J.zittito) return;
    J.zittito = {libere: S.libere}; S.libere = false;
    clearTimeout(J.tRip); if (V.riconosce) { const r = V.riconosce; V.riconosce = null; try { r.abort(); } catch (e) {} }
    clearInterval(V.timer); J.attivo = false; segnaPresente(); fermaParlato();
  } else if (J.zittito) {
    const prima = J.zittito; J.zittito = null; S.libere = prima.libere;
    if (S.libere && !S.fuori && !J.attivo && $("st") && $("st").dataset.mic !== "no") maniLibere(true);
  }
};
window.Studio.proponi = p => { if (p && p.si) { J.proposta = {si: String(p.si)}; if (S.libere) apriFinestra(45000); } };
avvio();

/* comodo-telefono: tastiera giusta per ogni campo (anche nei moduli), finestre sopra la tastiera, scheda scelta in vista */
(function telefono() {
  const NUMERI = /^(km|km_max|anno|anno_min|numero|scorta_min|durata_min|margine_min|max_ribasso_pct)$/i;
  function tastiere(root) {
    if (!root || !root.querySelectorAll) return;
    root.querySelectorAll("input").forEach(i => {
      const tipo = (i.getAttribute("type") || "text").toLowerCase(), n = i.name || "";
      if (tipo === "number" && (!i.hasAttribute("inputmode") || NUMERI.test(n) && i.getAttribute("inputmode") === "decimal")) {
        const st = i.getAttribute("step") || "";
        i.setAttribute("inputmode", NUMERI.test(n) || (!st && !/prezz|costo|import|totale|ore|quantit/i.test(n)) || /^\d+$/.test(st) ? "numeric" : "decimal");
      }
      if (tipo === "text" && /^(telefono|cellulare|tel)$/i.test(n)) { i.type = "tel"; i.setAttribute("inputmode", "tel"); }
      if (tipo === "text" && /^e?mail$/i.test(n)) i.type = "email";
      if (/^targa$/i.test(n) && !i.hasAttribute("autocapitalize")) { i.setAttribute("autocapitalize", "characters"); i.setAttribute("autocorrect", "off"); i.setAttribute("spellcheck", "false"); }
      if ((tipo === "tel" || tipo === "email") && !i.hasAttribute("autocorrect")) { i.setAttribute("autocorrect", "off"); i.setAttribute("autocapitalize", "off"); }
    });
  }
  tastiere(document);
  try {
    new MutationObserver(ms => { for (const m of ms) for (const n of m.addedNodes) if (n.nodeType === 1) tastiere(n); })
      .observe(document.body, {childList: true, subtree: true});
  } catch (e) {}
  /* tastiera aperta: la finestra sale sopra la tastiera e il campo toccato resta in vista */
  const vv = window.visualViewport;
  if (vv) {
    const su = () => { const kb = Math.max(0, Math.round(innerHeight - vv.height - vv.offsetTop));
      document.documentElement.style.setProperty("--st-kb", (kb > 80 ? kb : 0) + "px"); };
    vv.addEventListener("resize", su); vv.addEventListener("scroll", su);
  }
  document.addEventListener("focusin", e => {
    const t = e.target;
    if (!t.matches || !t.matches("input, textarea, select") || !t.closest("#st-dlg, #st-jarvis")) return;
    setTimeout(() => { try { t.scrollIntoView({block: "center", behavior: "smooth"}); } catch (x) {} }, 300);
  });
  /* la scheda scelta resta al centro della barra (sul telefono la barra è in basso e scorre) */
  const barra = document.getElementById("st-tabs");
  if (barra) {
    const centra = () => { const b = barra.querySelector('[aria-current="true"]'); if (!b || barra.scrollWidth <= barra.clientWidth) return;
      const rn = barra.getBoundingClientRect(), rb = b.getBoundingClientRect(); barra.scrollLeft += rb.left - rn.left - (rn.width - rb.width) / 2; };
    try { new MutationObserver(centra).observe(barra, {childList: true}); } catch (e) {}
  }
  /* finestra e foglio dell'assistente: si chiudono anche trascinando giù dall'alto (pollice), non solo con la X */
  let giu = null;
  document.addEventListener("touchstart", e => {
    const dlg = e.target.closest && e.target.closest("#st-dlg header"), j = e.target.closest && e.target.closest("#st-jarvis.aperto");
    const t = e.touches[0];
    if (dlg) giu = {y: t.clientY, x: t.clientX, chi: "dlg"};
    else if (j && j.scrollTop <= 0 && !e.target.closest("input, textarea, .st-chat") && t.clientY - j.getBoundingClientRect().top < 140) giu = {y: t.clientY, x: t.clientX, chi: "j"};
    else giu = null;
  }, {passive: true});
  document.addEventListener("touchend", e => {
    if (!giu) return; const t = e.changedTouches[0], dy = t.clientY - giu.y, dx = Math.abs(t.clientX - giu.x);
    if (dy > 70 && dy > dx * 1.5) { if (giu.chi === "dlg") chiudi(); else { const j = document.getElementById("st-jarvis"); if (j) j.classList.remove("aperto"); } }
    giu = null;
  }, {passive: true});
  /* foglio «Altro» (telefono): si chiude con Esc o toccando fuori; passando da telefono a PC (o al contrario) la barra si rifà */
  document.addEventListener("keydown", e => { if (e.key === "Escape") chiudiAltro(); });
  document.addEventListener("click", e => { const f = $("st-altro"); if (f && !f.hidden && e.target.closest && !e.target.closest("#st-altro, [data-altro]")) chiudiAltro(); }, true);
  try { matchMedia("(max-width: 979px)").addEventListener("change", () => rendiTabs()); } catch (e) {}
  /* ondata4-comodita-finale: Su misura toglie, rinomina o riordina un tasto della barra -> gruppi e sorelle si rifanno */
  if (barra) { let g = 0; try { new MutationObserver(() => { cancelAnimationFrame(g); g = requestAnimationFrame(sistemaGruppi); })
    .observe(barra, {childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ["class"]}); } catch (e) {} }
  addEventListener("resize", () => { if (!telefono()) sistemaGruppi(); }, {passive: true});
  /* il microfono che si scansa (ondata3) si rimisura quando i caratteri sono pronti: le righe possono cambiare altezza */
  const rimisura = () => setTimeout(() => { if (window.Studio && window.Studio.scansa) window.Studio.scansa(); }, 50);
  try { document.fonts.ready.then(rimisura); } catch (e) {}
  /* ...e a sezione entrata (finita la sua animazione): prima poteva misurare a metà strada */
  const pan = $("st-pannello");
  if (pan) try { new MutationObserver(ms => { if (ms.some(m => m.oldValue && /st3-entra/.test(m.oldValue) && !pan.classList.contains("st3-entra"))) rimisura(); })
    .observe(pan, {attributes: true, attributeFilter: ["class"], attributeOldValue: true}); } catch (e) {}
  /* foglio dell'assistente: si chiude anche col tasto indietro / Esc */
  document.addEventListener("keydown", e => { const j = document.getElementById("st-jarvis");
    if (e.key === "Escape" && j && j.classList.contains("aperto")) j.classList.remove("aperto"); });
})();

/* ---------- ondata3-animazioni: movimento morbido e vivo (CSS: blocco «ondata3-animazioni» in fondo a studio.css).
   Regole: solo transform/opacity; lo stato cambia SUBITO (sezione, finestra chiusa, tasto libero) e l'animazione lo
   accompagna, mai un'attesa finta. Ciò che si chiude (finestra, foglio «Altro», avviso, giornata) sparisce davvero
   all'istante (tocchi e focus liberi) e una sua copia muta, intoccabile e senza id («fantasma») scivola via.
   Con «riduci movimento»: dissolvenze brevi o niente. Vibrazione leggera e sempre uguale: tocco 10 ms, chiusura
   trascinando 10 ms, fatto [12,40,12], errore [30,50,30] (vibra() la fa solo dopo un tocco vero). ---------- */
const st3Riduci = () => { try { return matchMedia("(prefers-reduced-motion: reduce)").matches; } catch (e) { return false; } };
const ST3 = {nuove: new Set(), lampi: new Set(), numeri: new Map(), visti: new WeakSet(), raf: 0, liv: 0, ultimo: -1, buf: null, tab: null,
             gio: {t: 0, k: 0}, tEntra: 0, annunciT: 0};
const st3Aptica = tipo => vibra({tocco: 10, chiudi: 10, ok: [12, 40, 12], errore: [30, 50, 30]}[tipo] || 10);
/* annunci per chi usa il lettore dello schermo: una regione «polite» sempre presente (le auto nuove, i prezzi cambiati) */
function st3Annuncia(testo) {
  let a = $("st3-annuncio");
  if (!a && document.body) { a = document.createElement("div"); a.id = "st3-annuncio"; a.className = "st-sr"; a.setAttribute("role", "status");
    a.setAttribute("aria-live", "polite"); a.setAttribute("aria-atomic", "true"); document.body.appendChild(a); }
  if (!a || !testo) return;
  a.textContent = ""; clearTimeout(ST3.annunciT); ST3.annunciT = setTimeout(() => { a.textContent = testo; }, 40);
}
/* la sezione nuova entra: di lato verso dove si va nella barra, dal basso la prima volta */
function st3Entra(p, da, a) {
  if (!p) return;
  const i = k => TABS.findIndex(([x]) => x === k);
  p.dataset.st3Dir = !da ? "su" : i(a) >= i(da) ? "avanti" : "indietro";
  p.classList.add("st3-entra");
  clearTimeout(ST3.tEntra); ST3.tEntra = setTimeout(() => p.classList.remove("st3-entra"), 400);
}
/* fotografia di un elemento prima che sparisca: posizione e scorrimenti interni (per la copia che esce) */
function st3Foto(el) {
  const r = el.getBoundingClientRect(), sc = [];
  [el, ...el.querySelectorAll("*")].forEach((x, k) => { if (x.scrollTop > 0) sc.push([k, x.scrollTop]); });
  return {r, sc};
}
function st3Fantasma(el, foto, opz = {}) {
  const r = foto && foto.r;
  if (!el || !document.body || !r || r.width < 2 || r.height < 2 || r.bottom < 0 || r.top > innerHeight) return null;
  let g;
  if (el.tagName === "DIALOG") { g = document.createElement("div"); g.className = el.className; el.childNodes.forEach(n => g.appendChild(n.cloneNode(true))); }
  else g = el.cloneNode(true);
  const tutti = [g, ...g.querySelectorAll("*")];
  for (const x of tutti) {
    for (const at of [...x.attributes]) if (/^(id|role|tabindex|aria-live|aria-controls|aria-labelledby|aria-describedby|hidden|open|for|name|autofocus)$|^data-/.test(at.name)) x.removeAttribute(at.name);
    if (/^(VIDEO|AUDIO|IFRAME|SOURCE)$/.test(x.tagName)) x.removeAttribute("src");
  }
  g.classList.add("st3-fantasma"); g.setAttribute("aria-hidden", "true"); g.inert = true;
  const s = g.style;
  for (const [k, v] of [["position", "fixed"], ["left", r.left + "px"], ["top", r.top + "px"], ["width", r.width + "px"], ["height", r.height + "px"],
    ["right", "auto"], ["bottom", "auto"], ["margin", "0"], ["max-width", "none"], ["max-height", "none"], ["min-height", "0"], ["min-width", "0"],
    ["box-sizing", "border-box"], ["pointer-events", "none"], ["z-index", String(opz.z || 75)]]) s.setProperty(k, v, "important");
  s.transform = "none"; s.opacity = "1";
  if (opz.velo) { const v = document.createElement("div"); v.className = "st3-fantasma st3-velo"; v.setAttribute("aria-hidden", "true"); v.style.zIndex = String((opz.z || 75) - 1);
    document.body.appendChild(v); st3Via(v, [{opacity: 1}, {opacity: 0}], {duration: st3Riduci() ? 120 : 200, easing: "ease"}); }
  document.body.appendChild(g);
  (foto.sc || []).forEach(([k, top]) => { if (tutti[k]) tutti[k].scrollTop = top; });
  st3Via(g, st3Riduci() ? [{opacity: 1}, {opacity: 0}] : opz.frames || [{opacity: 1}, {opacity: 0}],
         {duration: st3Riduci() ? 120 : opz.durata || 180, easing: opz.easing || "cubic-bezier(.4,0,1,.6)"});
  return g;
}
function st3Via(el, frames, t) {
  const via = () => { if (el.isConnected) el.remove(); };
  try { const a = el.animate(frames, {...t, fill: "forwards"}); a.onfinish = via; a.oncancel = via; } catch (e) { via(); return; }
  setTimeout(via, (t.duration || 200) + 500);                     /* scheda in background: niente copie dimenticate */
}
/* chi si chiude col solo attributo hidden (avvisi, foglio «Altro», giornata): un attimo prima che sparisca se ne fa la
   copia (l'elemento si rimette visibile e si rinasconde nello stesso giro, senza disegnare: niente sfarfallio) */
function st3AlNascondere(el, uscita) {
  if (!el || el.st3Oss) return;
  const oss = new MutationObserver(ms => {
    if (!ms.some(m => m.oldValue === null && el.hidden)) return;
    el.hidden = false;
    try { const f = st3Foto(el); el.hidden = true; uscita(el, f); } finally { el.hidden = true; oss.takeRecords(); }
  });
  oss.observe(el, {attributes: true, attributeFilter: ["hidden"], attributeOldValue: true});
  el.st3Oss = oss;
}
/* piano con un solo sì: dopo il «sì» la sua lista resta in chat, con la rotellina finché il server lavora; poi ogni
   passo si spunta (✓, ✕ o – se saltato) uno dopo l'altro. La risposta e le sezioni arrivano subito, non aspettano. */
function st3Piano(id) {
  const vecchio = [...document.querySelectorAll(".st-azione[data-azione]")].find(x => x.dataset.azione === String(id));
  const voci = vecchio ? [...vecchio.querySelectorAll(".st-piano > li")] : [];
  if (voci.length < 2) return null;
  const box = document.createElement("div");
  box.className = "st3-piano-corso"; box.setAttribute("aria-busy", "true");
  box.innerHTML = `<p class="st3-piano-stato">Lo faccio…</p><ol class="st3-passi">${voci.map(li => `<li class="st3-passo attesa"><span class="st3-segno" aria-hidden="true"></span><span>${esc(li.textContent)}<span class="st-sr"></span></span></li>`).join("")}</ol>`;
  vecchio.before(box);
  return {box, fine(out) {
    const li = [...box.querySelectorAll(".st3-passo")], stato = box.querySelector(".st3-piano-stato");
    if (!out) {                                                   /* non è partito (rete, server): niente spunte */
      li.forEach(x => x.classList.remove("attesa")); stato.textContent = "Non è partito: riprova"; box.removeAttribute("aria-busy"); st3Aptica("errore"); return;
    }
    const es = L(out.esito && out.esito.passi);
    const esito = k => es[k] ? (es[k].saltato ? "saltato" : es[k].ok ? "ok" : "ko") : (out.ok !== false ? "ok" : "ko");
    const passo = st3Riduci() ? 0 : 140;
    li.forEach((x, k) => setTimeout(() => {
      const e = esito(k); x.classList.remove("attesa"); x.classList.add(e);
      const sr = x.querySelector(".st-sr"); if (sr) sr.textContent = e === "ok" ? " — fatto" : e === "saltato" ? " — saltato" : " — non riuscito";
      if (k === li.length - 1) {
        const n = li.filter((_, j) => esito(j) === "ok").length;
        stato.textContent = n === li.length ? "Fatto tutto" : n ? `Fatto ${n} su ${li.length}` : "Non sono riuscito a farlo";
        box.removeAttribute("aria-busy"); st3Aptica(n === li.length ? "ok" : "errore");
      }
    }, k * passo));
  }};
}

(function ondata3Animazioni() {
  const st = $("st"); if (!st) return;
  st3Annuncia("");                                                  /* la regione degli annunci c'è da subito */
  /* il cerchio (e quello del telefono) ha uno strato per le onde, dietro */
  const onde = ["st-orb", "st-fab"].map(id => $(id)).filter(Boolean).map(b => {
    let o = b.querySelector(".st3-onda"); if (!o) { b.insertAdjacentHTML("afterbegin", '<span class="st3-onda" aria-hidden="true"></span>'); o = b.querySelector(".st3-onda"); } return o; });
  /* mentre ascolta, se c'è l'analizzatore del microfono (V.an) l'onda segue la voce; altrimenti respira (CSS) */
  function spegni() { ST3.raf = 0; ST3.liv = 0; ST3.ultimo = -1; onde.forEach(o => { o.classList.remove("st3-vivo"); o.style.transform = ""; o.style.opacity = ""; }); }
  function passo() {
    if (st.dataset.voce !== "ascolto" || !V.an || st3Riduci()) return spegni();
    try {
      const n = V.an.fftSize || 1024; if (!ST3.buf || ST3.buf.length !== n) ST3.buf = new Float32Array(n);
      V.an.getFloatTimeDomainData(ST3.buf);
      let s = 0; for (let i = 0; i < n; i += 2) s += ST3.buf[i] * ST3.buf[i];
      const x = Math.max(0, Math.min(1, (Math.sqrt(s / (n / 2)) - rumore) / 0.09));
      ST3.liv += (x - ST3.liv) * (x > ST3.liv ? 0.45 : 0.1);
      if (Math.abs(ST3.liv - ST3.ultimo) > 0.008) {
        ST3.ultimo = ST3.liv;
        const t = `scale(${(1 + ST3.liv * 0.34).toFixed(3)})`, op = (0.4 + ST3.liv * 0.6).toFixed(2);
        onde.forEach(o => { o.style.transform = t; o.style.opacity = op; });
      }
    } catch (e) { return spegni(); }
    ST3.raf = requestAnimationFrame(passo);
  }
  const voce = () => { if (st.dataset.voce === "ascolto" && V.an && !st3Riduci() && !ST3.raf) { onde.forEach(o => o.classList.add("st3-vivo")); ST3.raf = requestAnimationFrame(passo); } };
  new MutationObserver(voce).observe(st, {attributes: true, attributeFilter: ["data-voce"]});

  /* la sezione scelta fa un piccolo saltello nella barra (e una vibrazione leggera se l'ha toccata la mano) */
  const barra = $("st-tabs");
  if (barra) new MutationObserver(() => {
    const b = barra.querySelector('[aria-current="true"]'); if (!b) return;
    if (ST3.tab != null && ST3.tab !== b.dataset.tab) {
      const vis = b.classList.contains("st-sec") ? barra.querySelector(".st-altro-b") : b; if (vis) vis.classList.add("st3-scelto");
      if (navigator.userActivation && navigator.userActivation.isActive) st3Aptica("tocco");
    }
    ST3.tab = b.dataset.tab;
  }).observe(barra, {childList: true});

  /* pannello: numeri che scorrono, auto nuove che scendono, prezzi cambiati che lampeggiano */
  const pannello = $("st-pannello");
  const valore = x => Number(String(x).replace(/[^\d,-]/g, "").replace(/\./g, "").replace(",", "."));
  function guardaPannello() {
    const tab = pannello.dataset.tab || "";
    pannello.querySelectorAll(".st-num b").forEach(b => {
      if (ST3.visti.has(b)) return; ST3.visti.add(b);
      const sm = b.nextElementSibling, k = tab + "|" + (sm ? sm.textContent.trim().slice(0, 40) : ""), v = b.textContent.trim();
      const prima = ST3.numeri.get(k); ST3.numeri.set(k, v);
      if (prima == null || prima === v) return;
      b.classList.add(valore(v) >= valore(prima) || isNaN(valore(v)) ? "st3-conta-su" : "st3-conta-giu");
    });
    const arrivate = [], cambiati = [];
    pannello.querySelectorAll(".sa-card[data-sa-card]").forEach(c => {
      if (ST3.visti.has(c)) return; ST3.visti.add(c);
      const id = c.dataset.saCard, nome = (c.querySelector(".k5-nome") || {}).textContent || "";
      if (c.classList.contains("sa-nuova") && !ST3.nuove.has(id)) {
        ST3.nuove.add(id);
        if (arrivate.length < 6) { c.style.animationDelay = arrivate.length * 70 + "ms"; c.classList.add("st3-arriva"); }
        arrivate.push(nome);
      }
      const pz = c.querySelector(".k5-p"), chip = c.querySelector(".sa-chip.cambio");
      if (pz && chip) { const k = id + "|" + pz.textContent.trim(); if (!ST3.lampi.has(k)) { ST3.lampi.add(k); pz.classList.add("st3-lampo"); cambiati.push(`${nome} ora ${(pz.querySelector("b") || pz).textContent.trim()}`); } }
    });
    if (arrivate.length || cambiati.length)
      st3Annuncia([arrivate.length ? (arrivate.length === 1 ? "Auto nuova: " + arrivate[0] : num(arrivate.length) + " auto nuove in cima") : "",
                   cambiati.length ? "Prezzo cambiato: " + cambiati.slice(0, 2).join(", ") : ""].filter(Boolean).join(". "));
  }
  if (pannello) new MutationObserver(() => { guardaPannello(); scansaPoi(); }).observe(pannello, {childList: true, subtree: true});

  /* telefono: il microfono galleggiante non copre mai un tasto (es. «Avvisami» della prima auto in Occasioni). A pagina
     ferma, se sotto il cerchio c'è un tasto della sezione, il cerchio sale appena sopra quella riga (al massimo 220 px;
     se non trova un posto libero resta dov'è). Solo «translate»: niente layout, niente salti. */
  const fab = $("st-fab");
  let scansaT = 0;
  function scansa() {
    if (!fab) return;
    /* tema Argento: accanto al microfono c'è «Jarvis · Guidami» (.sx-assist, fisso in basso): si scansano insieme */
    const guida = document.querySelector(".sx-assist");
    if (fab.hidden || !telefono() || !pannello) { fab.style.translate = ""; if (guida) guida.style.translate = ""; delete fab.dataset.st3Scansa; return; }
    /* unione ondata 3: mentre qualcosa entra o esce (fogli, sezioni) le posizioni cambiano: si misura subito e di nuovo
       a movimento finito, sennò lo scarto finale dipendeva dall'attimo (-61 o -62 px) */
    if (document.getAnimations && !scansa.attesa) {
      const corse = document.getAnimations().filter(a => a.playState === "running" && a.effect && a.effect.getComputedTiming &&
        Number.isFinite(a.effect.getComputedTiming().endTime));
      if (corse.length) { scansa.attesa = true;
        Promise.allSettled(corse.map(a => a.finished)).then(() => { scansa.attesa = false; scansaPoi(0); }); }
    }
    /* ondata4-suite + comodita-finale: lo scarto ATTUALE (anche a metà della molla di .32 s), non quello chiesto: prima,
       misurando mentre il cerchio scorreva, la base era sbagliata e il cerchio saliva e scendeva a scatti o si fermava
       sopra «Avvisami». Misurando da dove è davvero, il secondo giro trova lo stesso posto: si sposta una volta sola */
    const tc = getComputedStyle(fab).translate;
    const ty = parseFloat(String(tc && tc !== "none" ? tc : "0 0").split(" ")[1]) || 0;
    const r0 = fab.getBoundingClientRect(); if (!r0.width) return;
    const base = {l: r0.left + 6, r: r0.right - 6, t: r0.top - ty + 6, b: r0.bottom - ty - 6};
    const rg = guida && guida.offsetWidth ? guida.getBoundingClientRect() : null;
    if (rg) { const tgc = getComputedStyle(guida).translate, tg = parseFloat(String(tgc && tgc !== "none" ? tgc : "0 0").split(" ")[1]) || 0;
      base.l = Math.min(base.l, rg.left + 6); base.r = Math.max(base.r, rg.right - 6);
      base.t = Math.min(base.t, rg.top - tg + 6); base.b = Math.max(base.b, rg.bottom - tg - 6); }
    const tasti = [...pannello.querySelectorAll("button, a[href], input, select, textarea, [data-lavoro]")]
      .map(e => e.getBoundingClientRect()).filter(x => x.width && x.height && x.height <= 90 && x.bottom > 0 && x.top < innerHeight);   /* le schede intere (tutte toccabili) no */
    const sotto = dy => tasti.filter(x => x.left < base.r && x.right > base.l && x.top < base.b + dy && x.bottom > base.t + dy);
    let dy = 0;
    for (let i = 0; i < 5; i++) { const o = sotto(dy); if (!o.length) break; dy = Math.min(...o.map(x => x.top)) - 8 - base.b; }
    if (dy < -220 || sotto(dy).length) dy = 0;
    const nuovo = dy ? "0px " + Math.round(dy) + "px" : "";
    if (fab.style.translate !== nuovo) fab.style.translate = nuovo;
    if (guida && guida.style.translate !== (rg ? nuovo : "")) guida.style.translate = rg ? nuovo : "";
    if (dy) fab.dataset.st3Scansa = "1"; else delete fab.dataset.st3Scansa;
  }
  function scansaPoi(ms = 140) { clearTimeout(scansaT); scansaT = setTimeout(scansa, ms); }
  addEventListener("scroll", () => scansaPoi(), {passive: true});
  addEventListener("resize", () => scansaPoi(), {passive: true});
  window.Studio.scansa = scansa;

  /* pallino degli avvisi: saltello quando cambia il numero */
  const pallino = $("st-avvisi-n");
  if (pallino) { let prima = pallino.textContent;
    new MutationObserver(() => { const v = pallino.textContent; if (v === prima || pallino.hidden) { prima = v; return; } prima = v;
      pallino.classList.remove("st3-pop"); void pallino.offsetWidth; pallino.classList.add("st3-pop"); })
      .observe(pallino, {childList: true, characterData: true, subtree: true, attributes: true, attributeFilter: ["hidden"]}); }

  /* giornata: ciò che compare insieme (interruzione, fine frase) entra in cascata, 70 ms l'uno */
  const lista = $("st-gio-lista");
  if (lista) new MutationObserver(ms => {
    const ora = performance.now();
    for (const m of ms) for (const n of m.addedNodes) {
      if (n.nodeType !== 1 || !n.classList.contains("st-gio-el")) continue;
      ST3.gio.k = ora - ST3.gio.t < 90 ? ST3.gio.k + 1 : 0; ST3.gio.t = ora;
      if (ST3.gio.k && !st3Riduci()) n.style.animationDelay = Math.min(ST3.gio.k, 8) * 70 + "ms";
    }
  }).observe(lista, {childList: true, subtree: true});

  /* avvisi a comparsa: escono sfumando; se ne arriva un altro mentre si vede, un piccolo colpo; errore = vibrazione */
  const avviso = $("st-toast");
  if (avviso) {
    st3AlNascondere(avviso, (el, f) => st3Fantasma(el, f, {z: 61, durata: 180,
      frames: [{opacity: 1, transform: "none"}, {opacity: 0, transform: `translate3d(0,${telefono() ? -10 : 10}px,0) scale(.97)`}]}));
    new MutationObserver(ms => {
      if (avviso.hidden) return;
      const appena = ms.some(m => m.type === "attributes" && m.oldValue !== null);   /* era nascosto: entra con la sua molla */
      const nuovoTesto = ms.some(m => m.type !== "attributes");
      if (!appena && !nuovoTesto) return;
      if (avviso.dataset.tipo === "errore") st3Aptica("errore");
      avviso.classList.remove("st3-di-nuovo");
      if (!appena) { void avviso.offsetWidth; avviso.classList.add("st3-di-nuovo"); }    /* un altro mentre si vede: un colpetto */
    }).observe(avviso, {childList: true, characterData: true, subtree: true, attributes: true, attributeFilter: ["hidden"], attributeOldValue: true});
  }
  /* giornata: esce sfumando */
  const gio = $("st-gio");
  if (gio) st3AlNascondere(gio, (el, f) => st3Fantasma(el, f, {z: 46, durata: 200,
    frames: [{opacity: 1, transform: "none"}, {opacity: 0, transform: telefono() ? "translate3d(0,16px,0)" : "scale(.98)"}]}));
  /* foglio «Altro»: nasce la prima volta che si apre; quando c'è, esce scendendo un poco */
  const altroOss = () => { const f = $("st-altro"); if (f) st3AlNascondere(f, (el, foto) => st3Fantasma(el, foto, {z: 17, durata: 170,
    frames: [{opacity: 1, transform: "none"}, {opacity: 0, transform: "translate3d(0,18px,0) scale(.98)"}]})); };
  document.addEventListener("click", e => { if (e.target.closest && e.target.closest("[data-altro]")) { if (!$("st-altro") || $("st-altro").hidden) st3Aptica("tocco"); setTimeout(altroOss, 0); } }, true);
  setTimeout(altroOss, 0);

  /* finestre: chiuse dal codice (chiudi()), con Esc o trascinando: la finestra vera si chiude subito, la copia scende */
  const dlg = $("st-dlg");
  if (dlg && typeof HTMLDialogElement !== "undefined") {
    let ultima = 0;
    const esce = foto => {
      if (Date.now() - ultima < 60) return; ultima = Date.now();
      const r = foto.r, tel = telefono();
      st3Fantasma(dlg, foto, {z: 75, velo: true, durata: tel ? 220 : 160,
        frames: tel ? [{transform: "translate3d(0,0,0)"}, {transform: `translate3d(0,${Math.max(80, innerHeight - r.top)}px,0)`}]
                    : [{opacity: 1, transform: "none"}, {opacity: 0, transform: "translate3d(0,8px,0) scale(.97)"}]});
    };
    dlg.close = function (v) { if (this.open) esce(st3Foto(this)); return HTMLDialogElement.prototype.close.call(this, v); };
    /* Esc: il browser la chiude da sé (a volte senza «cancel»): la foto si fa sul tasto, la copia parte alla chiusura */
    let esc = null;
    document.addEventListener("keydown", e => { if (e.key === "Escape" && dlg.open) esc = {f: st3Foto(dlg), t: Date.now()}; }, true);
    dlg.addEventListener("close", () => { if (esc && Date.now() - esc.t < 500) esce(esc.f); esc = null; });
  }

  /* trascinare giù: la finestra (dall'intestazione) e il foglio dell'assistente (dall'alto) seguono il dito; lasciati
     oltre 70 px (o con uno scatto veloce) si chiudono, altrimenti tornano su con la molla. Le regole di quando si
     chiudono restano quelle di prima (blocco comodo-telefono): qui si aggiunge il movimento e lo scatto. */
  let tr = null;
  const pulisci = el => { el.classList.remove("st3-trascina"); el.style.transform = ""; el.style.willChange = ""; };
  document.addEventListener("touchstart", e => {
    tr = null;
    if (e.touches.length !== 1 || !e.target.closest) return;
    const t = e.touches[0], j = e.target.closest("#st-jarvis.aperto");
    let el = null;
    if (e.target.closest("#st-dlg header") && dlg && dlg.open) el = dlg;
    else if (j && j.scrollTop <= 0 && !e.target.closest("input, textarea, .st-chat") && t.clientY - j.getBoundingClientRect().top < 140) el = j;
    if (el) tr = {el, y0: t.clientY, x0: t.clientX, y: t.clientY, t: performance.now(), v: 0, dy: 0, va: false};
  }, {passive: true});
  document.addEventListener("touchmove", e => {
    if (!tr || !e.touches[0]) return;
    const t = e.touches[0], dy = t.clientY - tr.y0, dx = Math.abs(t.clientX - tr.x0), ora = performance.now();
    if (!tr.va) { if (dy > 6 && dy > dx * 1.2) { tr.va = true; tr.el.classList.add("st3-trascina"); tr.el.style.willChange = "transform"; } else if (dx > 12 || dy < -6) { tr = null; return; } else return; }
    tr.v = 0.7 * ((t.clientY - tr.y) / Math.max(16, ora - tr.t)) + 0.3 * tr.v;      /* px/ms, un fotogramma come minimo */
    tr.y = t.clientY; tr.t = ora; tr.dy = Math.max(0, dy);
    tr.el.style.transform = "translate3d(0," + Math.round(tr.dy) + "px,0)";
  }, {passive: true});
  const lascia = () => {
    const x = tr; tr = null;
    if (!x || !x.va) return;
    const el = x.el, aperto = () => el === dlg ? dlg.open : el.classList.contains("aperto");
    if (performance.now() - x.t > 120) x.v = 0;                   /* fermo prima di lasciare: non è uno scatto */
    if (aperto() && x.dy > 24 && x.v > 0.55) { if (el === dlg) chiudi(); else el.classList.remove("aperto"); }   /* scatto veloce */
    if (!aperto()) { st3Aptica("chiudi"); pulisci(el); return; }  /* chiuso: il foglio scende da dove l'ha lasciato il dito */
    el.classList.remove("st3-trascina");
    if (el === dlg && !st3Riduci()) {                             /* torna su con la molla */
      el.style.transition = "transform .3s var(--st3-molla)"; el.style.transform = "";
      setTimeout(() => { el.style.transition = ""; el.style.willChange = ""; }, 340);
    } else pulisci(el);
  };
  document.addEventListener("touchend", lascia, {passive: true});
  document.addEventListener("touchcancel", lascia, {passive: true});
})();

/* ---------- ondata4-telefoni: Studio sui telefoni veri (CSS: blocco «ondata4-telefoni» in fondo a studio.css).
   - rete assente: striscia in alto «Sei senza connessione», quello che si scrive resta; quando torna, la sezione si rifà;
   - bozze: i moduli dell'officina (accettazione, appuntamento, carico, riga, dati fiscali) e la domanda scritta restano
     salvati nel telefono finché non vanno a buon fine (rete che cade, accesso scaduto, pagina ricaricata, 24 ore);
   - ritorno in primo piano dopo un po' (telefono in tasca, ore dopo): dati e avvisi aggiornati, microfono e audio ripresi;
   - versione nuova sul server: se non si sta facendo niente la pagina si ricarica da sola, altrimenti la striscia
     «C'è una versione nuova» con «Aggiorna» (mai bloccati sulla vecchia, mai perso quello che si scrive);
   - microfono bloccato: i passi giusti per iPhone, Android e app sulla schermata Home. ---------- */
const installataApp = () => { try { return matchMedia("(display-mode: standalone)").matches || navigator.standalone === true; } catch (e) { return false; } };
function comeSbloccareMic() {
  const app = installataApp(), android = /Android/i.test(navigator.userAgent || "");
  if (IOS) return app ? "apri Impostazioni › Studio (o Impostazioni › Safari) › Microfono e consenti"
                      : "tocca «aA» nella barra di Safari › Impostazioni sito web › Microfono › Consenti";
  if (android) return app ? "tieni premuta l'icona di Studio › Info app › Autorizzazioni › Microfono › Consenti"
                          : "tocca il lucchetto accanto all'indirizzo › Autorizzazioni › Microfono › Consenti";
  return "tocca il lucchetto accanto all'indirizzo e consenti il microfono";
}
const St4 = (function () {
  const CHIAVE = "studio.bozze", CHAT = "studio.bozza_chat", FORM = /^st-(acc|app|car|riga|fisc)-form$/, DURATA = 864e5;
  const chiave = f => f && f.id && FORM.test(f.id) ? f.id + (f.dataset && f.dataset.lav ? ":" + f.dataset.lav : "") : null;
  const tutte = () => { const b = mem.get(CHIAVE); const o = b && typeof b === "object" && !Array.isArray(b) ? b : {};
    for (const k of Object.keys(o)) if (!o[k] || Date.now() - Number(o[k].t) > DURATA) delete o[k]; return o; };
  const campi = f => [...f.querySelectorAll("input[name], textarea[name], select[name]")]
    .filter(i => !/^(file|password|hidden|submit|button|checkbox|radio)$/i.test(i.type || ""));
  function salva(f) {
    const k = chiave(f); if (!k) return;
    const v = {}; let cambiato = false;
    for (const i of campi(f)) {
      if (!String(i.value).trim()) continue;
      v[i.name] = String(i.value).slice(0, 2000);
      if (i.tagName === "SELECT" ? !(i.selectedOptions[0] && i.selectedOptions[0].defaultSelected) : i.value !== i.defaultValue) cambiato = true;
    }
    const b = tutte();
    if (cambiato) b[k] = {v, t: Date.now()}; else delete b[k];
    mem.set(CHIAVE, b);
  }
  function rimetti(f) {
    const k = chiave(f); if (!k || f.dataset.st4Bozza) return;
    f.dataset.st4Bozza = "1";
    const d = tutte()[k]; if (!d || !d.v) return;
    let n = 0;
    for (const i of campi(f)) if (d.v[i.name] != null && !String(i.value).trim()) { i.value = d.v[i.name]; n++; }
    if (n) toast("Ho rimesso quello che avevi scritto", "ok");
  }
  function bozzaVia(f) { const k = chiave(f); if (!k) return; const b = tutte(); delete b[k]; mem.set(CHIAVE, b); }
  const chat = () => { const i = $("st-testo"); if (!i) return; if (i.value.trim()) mem.set(CHAT, {v: i.value.slice(0, 2000), t: Date.now()}); else chatVia(); };
  const chatVia = () => { try { localStorage.removeItem("scovo." + CHAT); } catch (e) {} };
  return {salva, rimetti, bozzaVia, chat, chatVia, tutte,
    avvia() {
      document.addEventListener("input", e => { const f = e.target && e.target.form; if (f && chiave(f)) salva(f); if (e.target && e.target.id === "st-testo") chat(); }, true);
      document.addEventListener("change", e => { const f = e.target && e.target.form; if (f && chiave(f)) salva(f); }, true);
      document.addEventListener("submit", e => { if (e.target && e.target.id === "st-scrivi") chatVia(); }, true);
      const guarda = n => { if (n.nodeType !== 1) return; if (n.tagName === "FORM") rimetti(n); else if (n.querySelectorAll) n.querySelectorAll("form[id]").forEach(rimetti); };
      try { new MutationObserver(ms => { for (const m of ms) m.addedNodes.forEach(guarda); }).observe(document.body, {childList: true, subtree: true}); } catch (e) {}
      document.querySelectorAll("form[id]").forEach(rimetti);
      const i = $("st-testo"), c = mem.get(CHAT);
      if (i && !i.value && c && c.v && Date.now() - Number(c.t) < DURATA) i.value = c.v;
    }};
})();

(function ondata4Telefoni() {
  if (!$("st")) return;
  St4.avvia();
  /* barra in basso che non ci sta (testo grande, telefono stretto): scorre e «Altro» prende uno sfondo pieno */
  const barra = $("st-tabs");
  const scorre = () => { if (barra) barra.classList.toggle("st4-scorre", barra.scrollWidth > barra.clientWidth + 1); };
  if (barra) { try { new MutationObserver(scorre).observe(barra, {childList: true}); } catch (e) {} addEventListener("resize", scorre, {passive: true}); scorre(); }
  /* rete */
  const striscia = (id, cl) => { let s = $(id); if (!s) { s = document.createElement("div"); s.id = id; s.className = "st4-striscia" + (cl ? " " + cl : "");
    s.setAttribute("role", "status"); s.hidden = true; document.body.appendChild(s); } return s; };
  function calmo() {
    const d = $("st-dlg"); if (d && d.open) return false;
    if (S.occupato || S.audio || V.parlando || G.attiva || S.azione) return false;
    const j = $("st-jarvis"); if (j && j.classList.contains("aperto")) return false;
    const t = $("st-testo"); if (t && t.value.trim()) return false;
    const a = document.activeElement; if (a && a.matches && a.matches("input, textarea, select")) return false;
    return !scrittoNelPannello();
  }
  const scrittoNelPannello = () => { const p = $("st-pannello");
    return !!p && [...p.querySelectorAll("input, textarea")].some(i => !/^(checkbox|radio|file|hidden)$/i.test(i.type || "") && i.value && i.value !== i.defaultValue); };
  /* rifà la sezione aperta e rilegge gli avvisi; non tocca un modulo che si sta compilando */
  function ricarica() {
    if (S.fuori || !S.token) return;
    const p = $("st-pannello"), a = document.activeElement;
    if (p && (p.querySelector(".st-errore") || (!scrittoNelPannello() && !(a && p.contains(a) && a.matches("input, textarea, select"))))) { S.dati = {}; rendiTab(); }
    leggiAvvisi(false);
  }
  function rete() {
    const s = striscia("st4-rete");
    if (navigator.onLine === false) {
      s.textContent = "📵 Sei senza connessione. Quello che scrivi resta qui: riprova quando torna la rete.";
      s.hidden = false; document.body.classList.add("st4-offline");
    } else if (!s.hidden) {
      s.hidden = true; document.body.classList.remove("st4-offline");
      toast("Connessione tornata", "ok"); ricarica(); controllaVersione();
    }
  }
  addEventListener("online", rete); addEventListener("offline", rete);
  if (navigator.onLine === false) rete();

  /* versione nuova sul server: la pagina /studio porta la versione dei file (studio.js?v=...) */
  const versioneMia = () => { const s = document.querySelector('script[src*="/studio.js?v="]'); const m = s && s.getAttribute("src").match(/[?&]v=([\w.-]+)/); return m ? m[1] : null; };
  let ultimoControllo = 0;
  async function controllaVersione() {
    const mia = versioneMia(); if (!mia || navigator.onLine === false || S.fuori) return false;
    ultimoControllo = Date.now();
    let html;
    try { const r = await fetch("/studio", {cache: "no-store", credentials: "same-origin"}); if (!r.ok) return false; html = await r.text(); } catch (e) { return false; }
    const m = String(html).match(/\/static\/scovo\/studio\.js\?v=([\w.-]+)/);
    if (!m || m[1] === mia) return false;
    swAggiorna();
    if (calmo()) { St4.chat(); location.reload(); return true; }
    nuova = true; mostraNuova();
    return true;
  }
  /* con una finestra aperta (che blocca il resto) la striscia aspetta che si chiuda: niente interruzioni a metà modulo */
  let nuova = false;
  function mostraNuova() {
    const d = $("st-dlg"); if (!nuova || (d && d.open)) return;
    const s = striscia("st4-nuova", "nuova");
    s.innerHTML = `<span>✨ C'è una versione nuova di Studio.</span><button type="button" class="st-btn" data-st4-aggiorna>Aggiorna</button>`;
    s.hidden = false;
  }
  if ($("st-dlg")) $("st-dlg").addEventListener("close", () => setTimeout(mostraNuova, 250));
  function swAggiorna() {
    try { if (navigator.serviceWorker) navigator.serviceWorker.getRegistration("/studio").then(r => r && r.update()).catch(() => {}); } catch (e) {}
  }
  /* ritorno in primo piano: dopo 5 minuti o più via, tutto aggiornato (e la sessione si verifica: se è scaduta, «Entra») */
  let nascostoDa = 0;
  function torna(via) {
    if (S.fuori || !S.token) return;
    try { if (V.ctx && V.ctx.state !== "running" && V.ctx.state !== "closed") V.ctx.resume().catch(() => {}); } catch (e) {}
    if (via >= 5 * 60000) { ricarica(); controllaVersione(); swAggiorna(); }
    else if (Date.now() - ultimoControllo > 30 * 60000) controllaVersione();
  }
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") { nascostoDa = Date.now(); St4.chat(); return; }
    const via = nascostoDa ? Date.now() - nascostoDa : 0; nascostoDa = 0; torna(via);
  });
  addEventListener("pageshow", e => { if (e.persisted) torna(5 * 60000); });       /* pagina ripresa dalla memoria del telefono */
  setInterval(() => { if (document.visibilityState === "visible" && Date.now() - ultimoControllo > 30 * 60000) controllaVersione(); }, 5 * 60000);
  document.addEventListener("click", e => {
    const b = e.target.closest && e.target.closest("[data-st4-richiedi], [data-st4-aggiorna]"); if (!b) return;
    if ("st4Aggiorna" in b.dataset) { St4.chat(); location.reload(); return; }
    if (S.occupato) return toast("Attendi la risposta prima di inviare.");
    const t = b.dataset.st4Richiedi || "", box = b.closest(".st4-riprova"); if (box) box.remove();
    const i = $("st-testo"); if (i && i.value.trim() === t.trim()) { i.value = ""; St4.chatVia(); }
    chiedi(t);
  });
  window.Studio.telefoni = {controllaVersione, ricarica, torna, calmo, comeSbloccareMic};
})();
